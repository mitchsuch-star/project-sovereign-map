extends SceneTree
# Row FUN, Session FUN-B2 — "the order of battle and the hand": the battle
# window driven through a battle that WAITS for the player — its card, its
# rounds, its stops — from a REAL conversation with the game, and read back.
#
#   <godot> [--headless | --windowed --resolution WxH --position X,Y] \
#           --path godot-client/project-sovereign --script ../../tools/funb2_hand_probe.gd
#   with FUNB2_SPEC=<absolute path to a spec json>
#
# The spec: {"result": <abs path>, "window": [w, h], "jobs": [<job>, ...]}
# A job:    {"id": "...", "frames": <abs dir or "">, "scale": 1.0, "text_size": 1.0,
#            "time_scale": 4.0, "speed": "x1", "cap_s": 240, "skip_rounds": false,
#            "window": [w, h] (optional: this job's own window), "steps": [<step>, ...]}
# A step:   {"press": [[kind, ...], ...], "request": {...}, "answer": {...}}
#   the first step has no press: its answer is the order's own reply (the card).
#   press kinds: ["answer", "fight" | "leave" | "cancel" | "stand" | "break_off"]
#                · ["text", "Fight"] · ["seat", corps, place] · ["plan", weight, mode]
#                · ["guns", gun corps, "edge" | part] (FUN-B5: its place on the card)
#                · ["kind", word] · ["part", part] · ["field", part] (a click on that
#                third of the field) · ["key", "enter" | "escape" | "1".."9"]
#
# The conversation is recorded from the game by `tools/funb2_hand_walk.py`
# (the real attack road behind the real endpoint). Here each step PRESSES the
# panel's own buttons, checks that what the window sent (`hand_given`) is the
# recorded request, and hands the window the recorded answer the way `main.gd`
# does (`_on_battle_hand_result`): a reply with `battle_hand` is shown
# (`show_hand`; refused, its line is said), a reply with the battle is played
# on (`hand_final`), any other ends the hand and closes the window. An answer
# marked "unreached" never reached the game (`hand_unreached`): Esc then puts
# the window away.
#
# What it writes is read off the window itself, never a picture: the panel's
# face and buttons, the hour on the clock, where every block and every name
# stands, what can be pressed. A frame is saved at the card, in every hour, at
# every stop and at the end when a real window renders.

var _spec: Dictionary = {}
var _jobs: Array = []
var _ji := -1
var _job: Dictionary = {}
var _results: Array = []
var _node = null
var _clock := 0.0
var _record: Dictionary = {}
var _phase := "boot"
var _wait := 3
var _cap := 240.0
var _steps: Array = []
var _si := -1                # the step whose answer was last handed over
var _sent: Array = []        # what the window sent since the last press
var _hold := 0.0
var _hour_seen := -1
var _hour_shot_at := -1.0
var _late_shot_at := -1.0        # the hour of a charge: a second look, while the horse is in
var _hour_began_at := 0.0        # the probe's clock when the hour now shown began
var _late_until := -1.0          # FUN-B4 (FUNB4-22): the latest moment of that look (the charge's end)
var _slowed := false             # FUN-B4: the hour of a charge is played at 1x, then the job's own speed
var _dismissed := 0
var _frames_dir := ""
var _shot := 0
var _end_done := false
var _pressed_this_step := false
var _unreached_now := false      # an answer never reached the game: read at the next rest
var _unreached_held := false     # ... and Esc did not close the window before that


func _init():
	UiSettings._cfg = ConfigFile.new()
	var settings_class: Variant = UiSettings
	settings_class.set("_persist", false)
	var path := OS.get_environment("FUNB2_SPEC")
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		push_error("[FUNB2] no spec at FUNB2_SPEC=%s" % path)
		quit(2)
		return
	var parsed = JSON.parse_string(f.get_as_text())
	f.close()
	if not (parsed is Dictionary):
		push_error("[FUNB2] the spec did not parse")
		quit(2)
		return
	_spec = parsed
	var jobs = _spec.get("jobs")
	_jobs = jobs if jobs is Array else []
	process_frame.connect(_tick)


func _tick() -> void:
	match _phase:
		"boot":
			if _wait == 3:
				var want: Array = _spec.get("window", [1600, 900])
				if DisplayServer.get_name() != "headless":
					root.mode = Window.MODE_WINDOWED
					root.position = Vector2i(5200, 20)
				root.size = Vector2i(int(want[0]), int(want[1]))
			_wait -= 1
			if _wait <= 0:
				_next()
		"between":
			_wait -= 1
			if _wait <= 0:
				_open()
		"play":
			var dt := float(root.get_process_delta_time())
			_clock += dt
			_watch_hours()
			if _clock > _cap:
				_record["error"] = "the battle never came to its end in %d s (step %d, %s)" % [
						int(_cap), _si, _hand_state()]
				_finish()
				return
			if _resting():
				_hold += dt
				if _hold >= 0.7:
					_at_rest()
			else:
				_hold = 0.0
				if bool(_job.get("skip_rounds", false)) and _hand_state() == "round" \
						and int(_field().hour_shown()) >= 1:
					_record["skipped_round_at_hour"] = int(_field().hour_shown())
					_node._skip_to_final()


func _next() -> void:
	_ji += 1
	if _ji >= _jobs.size():
		_write()
		var failed := false
		for r in _results:
			if str((r as Dictionary).get("error", "")) != "":
				failed = true
		quit(1 if failed else 0)
		return
	_job = _jobs[_ji]
	_record = {"id": str(_job.get("id", str(_ji))), "rests": [], "hours": [], "sent": [], "error": "",
			"frames": []}
	_steps = _job.get("steps", [])
	_si = -1
	_sent = []
	_cap = float(_job.get("cap_s", 240.0))
	_clock = 0.0
	_hold = 0.0
	_hour_seen = -1
	_hour_shot_at = -1.0
	_late_shot_at = -1.0
	_late_until = -1.0
	_hour_began_at = 0.0
	_slowed = false
	_dismissed = 0
	_shot = 0
	_end_done = false
	_unreached_now = false
	_unreached_held = false
	_frames_dir = str(_job.get("frames", ""))
	# a job may ask for a window of its own (one walk, three shapes of window:
	# the panel stands BESIDE the field on a wide one, UNDER it on the others)
	var want = _job.get("window", _spec.get("window", [1600, 900]))
	if want is Array and (want as Array).size() == 2 \
			and root.size != Vector2i(int(want[0]), int(want[1])):
		root.size = Vector2i(int(want[0]), int(want[1]))
	_phase = "between"
	_wait = 4


func _open() -> void:
	Engine.time_scale = maxf(float(_job.get("time_scale", 1.0)), 0.1)
	var scale := float(_job.get("scale", 1.0))
	root.content_scale_factor = scale
	UiSettings._cfg.set_value("display", "ui_scale", scale)
	var consts: Dictionary = (UiSettings as Script).get_script_constant_map()
	UiSettings._cfg.set_value("display", "text_size",
			float(_job.get("text_size", float(consts.get("DEFAULT_TEXT_SIZE", 1.0)))))
	Utils.apply_text_size()
	UiSettings._cfg.set_value("display", "battle_scenes", "acts")
	UiSettings._cfg.set_value("display", "reduce_motion", false)
	UiSettings._cfg.set_value("display", "battle_speed", str(_job.get("speed", "x1")))
	var scene: PackedScene = load("res://scenes/battle_field.tscn")
	_node = scene.instantiate()
	root.add_child(_node)
	_node.dismissed.connect(func(): _dismissed += 1)
	_node.hand_given.connect(func(body): _sent.append(body))
	_record["view"] = [root.get_visible_rect().size.x, root.get_visible_rect().size.y]
	_phase = "play"
	_take_answer()           # the order's own reply: the card


func _field():
	return _node._field if _node != null else null


func _panel():
	var field = _field()
	return field.hand_panel() if field != null else null


func _hand_state() -> String:
	var field = _field()
	return str(field.hand_state()) if field != null else ""


func _resting() -> bool:
	"""Nothing is moving that the window will not wait on: the card stands, a
	stop stands, or the day has ended."""
	if _node == null:
		return true
	var field = _field()
	if field == null or not bool(_node._field_up):
		return not bool(_node.visible)
	if bool(field.is_playing()):
		return false
	var state := _hand_state()
	return state == "card" or state == "stop" or bool(field.has_ended())


func _esc() -> InputEventAction:
	var esc := InputEventAction.new()
	esc.action = "ui_cancel"
	esc.pressed = true
	return esc


func _at_rest() -> void:
	"""The window stands still: read it, then do the next thing."""
	_hold = 0.0
	if _unreached_now:
		# FUNB2-33: the panel has said for a beat that the answer never reached
		# the game — read it, keep its picture, and leave by Esc
		_unreached_now = false
		var told := _state("unreached")
		_shoot(told, "unreached")
		_node._unhandled_input(_esc())
		_record["unreached"] = {"esc_held_before": _unreached_held, "panel": told.get("panel", {}),
				"closed_after": not bool(_node.visible), "dismissed": _dismissed,
				"hand_open_after": bool(_node.is_hand_open())}
		_finish()
		return
	var field = _field()
	if field != null and bool(field.has_ended()):
		if not _end_done:
			_end_done = true
			var end := _state("end")
			_shoot(end, "end")
			(_record["rests"] as Array).append(end)
			_finish()
		return
	if not _pressed_this_step:
		var rest := _state(_hand_state())
		rest["step"] = _si
		_shoot(rest, "%s_%d" % [_hand_state(), _si])
		# the window does not close while the battle waits
		var shown: bool = bool(_node.visible)
		_node._on_close_pressed()
		rest["close_refused"] = shown and bool(_node.visible) and _dismissed == 0
		(_record["rests"] as Array).append(rest)
		_press_next()
		return
	# pressed, and the window stands still again without an answer taken: the
	# presses did not send what the game was sent
	if _sent.is_empty():
		_record["error"] = "step %d: the presses sent nothing (%s)" % [_si + 1, _hand_state()]
		_finish()
		return
	_check_and_answer()


func _press_next() -> void:
	var next := _si + 1
	if next >= _steps.size():
		_record["error"] = "the conversation ended at a %s with nothing left to press" % _hand_state()
		_finish()
		return
	var step: Dictionary = _steps[next]
	_sent = []
	_pressed_this_step = true
	var panel = _panel()
	for press in step.get("press", []):
		if not (press is Array) or (press as Array).is_empty():
			continue
		var ok := _press(panel, press as Array)
		if not ok:
			_record["error"] = "step %d: could not press %s (the panel reads %s)" % [
					next, str(press), JSON.stringify(_button_texts(panel))]
			_finish()
			return
	if not _sent.is_empty():
		_check_and_answer()


func _press(panel, press: Array) -> bool:
	var kind := str(press[0])
	match kind:
		"text":
			return bool(panel.press(str(press[1])))
		"seat":
			return _press_meta(panel, "seat", "%s|%s" % [str(press[1]), str(press[2])])
		"plan":
			return _press_meta(panel, "plan", "%s|%s" % [str(press[1]), str(press[2])])
		"guns":
			# FUN-B5: a gun corps' place on the card — next door ("edge"), or behind a part
			return _press_meta(panel, "guns", "%s|%s" % [str(press[1]), str(press[2])])
		"kind":
			return _press_meta(panel, "kind", str(press[1]))
		"answer":
			return _press_meta(panel, "answer", str(press[1]))
		"part":
			_wing_reads(panel)
			return _press_meta(panel, "part", str(press[1]))
		"field":
			var field = _field()
			var order: Array = field._screen_parts()
			var i: int = order.find(str(press[1]))
			var r: Rect2 = field._sheet_rect
			var ev := InputEventMouseButton.new()
			ev.button_index = MOUSE_BUTTON_LEFT
			ev.pressed = true
			ev.position = Vector2(r.position.x + r.size.x * (float(i) + 0.5) / 3.0, r.position.y + r.size.y * 0.5)
			field._gui_input(ev)
			return true
		"key":
			var key := InputEventKey.new()
			key.pressed = true
			var name := str(press[1])
			key.keycode = KEY_ENTER if name == "enter" else (KEY_ESCAPE if name == "escape" else (KEY_0 + int(name)))
			return bool(panel.key(key))
	return false


func _wing_reads(panel) -> void:
	"""FUN-B5 (December 6): a word waits for its part. Each part's button is
	focused in turn — what a player sees when he points at it — and the help
	line is read: does it show all the button says? (The help holds
	`max_lines_visible` lines; the rest is on the button's tooltip.) No picture
	is taken and nothing is pressed here."""
	var help = panel.get("_help")
	if help == null or not (help is Label):
		return
	var rows: Array = []
	for b in panel._all_buttons(panel):
		var btn: Button = b
		if str(btn.get_meta("part", "")) == "" or btn.disabled:
			continue
		btn.grab_focus()
		var label: Label = help
		rows.append({"part": str(btn.get_meta("part", "")), "says": str(btn.get_meta("says", "")),
				"lines": label.get_line_count(), "shown": label.max_lines_visible,
				"visible": label.visible, "width": label.size.x,
				"kind": str((panel.get("_kind") as Dictionary).get("word", "")) if panel.get("_kind") is Dictionary else ""})
	if not _record.has("wings"):
		_record["wings"] = []
	(_record["wings"] as Array).append({"step": _si + 1, "parts": rows})


func _press_meta(panel, meta: String, value: String) -> bool:
	for b in panel._all_buttons(panel):
		var btn: Button = b
		if str(btn.get_meta(meta, "")) == value and not btn.disabled:
			btn.pressed.emit()
			return true
	return false


func _button_texts(panel) -> Array:
	var out: Array = []
	if panel == null:
		return out
	for b in panel._all_buttons(panel):
		out.append([str((b as Button).text), not (b as Button).disabled])
	return out


func _check_and_answer() -> void:
	var next := _si + 1
	var step: Dictionary = _steps[next]
	var sent: Dictionary = _sent[_sent.size() - 1]
	(_record["sent"] as Array).append(sent)
	var want = step.get("request")
	if want is Dictionary and JSON.stringify(_sorted(sent)) != JSON.stringify(_sorted(want)):
		_record["error"] = "step %d: the window sent %s; the game was sent %s" % [
				next, JSON.stringify(_sorted(sent)), JSON.stringify(_sorted(want))]
		_finish()
		return
	if _sent.size() > 1:
		_record["error"] = "step %d: one press sent %d answers" % [next, _sent.size()]
		_finish()
		return
	# while its answer is on the way nothing can be pressed
	var panel = _panel()
	var busy := true
	for b in panel._all_buttons(panel):
		if bool((b as Button).get_meta("tool", false)):
			continue                 # the speed is no answer: it stays open
		if not (b as Button).disabled:
			busy = false
	(_record["rests"] as Array)[(_record["rests"] as Array).size() - 1]["busy_after_press"] = busy
	_take_answer()


func _sorted(value):
	"""A dictionary with its keys in order, all the way down (for comparing)."""
	if value is Dictionary:
		var keys: Array = (value as Dictionary).keys()
		keys.sort()
		var out := {}
		for k in keys:
			out[k] = _sorted((value as Dictionary)[k])
		return out
	if value is Array:
		var arr: Array = []
		for v in value:
			arr.append(_sorted(v))
		return arr
	if value is float and float(value) == floor(float(value)):
		return int(value)
	return value


func _take_answer() -> void:
	"""Hand the window the game's recorded answer, as `main.gd` does."""
	_si += 1
	_pressed_this_step = false
	_sent = []
	var step: Dictionary = _steps[_si]
	var answer = step.get("answer")
	if not (answer is Dictionary):
		_record["error"] = "step %d has no answer" % _si
		_finish()
		return
	if bool((answer as Dictionary).get("unreached", false)):
		# FUNB2-33: the answer never reached the game (`main.gd`
		# `_on_battle_hand_result`: no reply to read). Before it, Esc does not
		# close a battle that waits; after it the panel says so, can be pressed
		# again, and Esc puts the window away.
		_node._unhandled_input(_esc())
		_unreached_held = bool(_node.visible) and _dismissed == 0
		_node.hand_unreached(str((answer as Dictionary).get("message", "")))
		_unreached_now = true        # read at the next rest: the line has stood a beat by then
		return
	var block = (answer as Dictionary).get("battle_hand")
	if block is Dictionary:
		_node.show_hand(block)
		if not bool((answer as Dictionary).get("success", false)):
			_node.hand_refused(str((answer as Dictionary).get("message", "")))
		return
	# (FUN-B4: the battle of the turn his last word decided rides `battle_hand_done`
	# beside the turn's own reply — played on to its end first, as `main.gd` does)
	var tableau = (answer as Dictionary).get("battle_hand_done")
	if not (tableau is Dictionary) or (tableau as Dictionary).is_empty():
		tableau = (answer as Dictionary).get("battle_diorama")
	if bool((answer as Dictionary).get("success", false)) and tableau is Dictionary \
			and not (tableau as Dictionary).is_empty() and bool(_node.is_hand_open()):
		_node.hand_final(tableau)
		return
	# called off: the window goes
	_node.end_hand()
	_record["called_off"] = true
	_record["called_off_line"] = str((answer as Dictionary).get("message", ""))
	_node._on_close_pressed()
	_record["closed_after_call_off"] = not bool(_node.visible)
	_finish()


func _watch_hours() -> void:
	"""One row for each hour the clock reaches, and its picture a little into it."""
	var field = _field()
	if field == null or _node == null or not bool(_node._field_up):
		return
	var hour := int(field.hour_shown())
	if hour != _hour_seen and hour >= 1 and bool(field.is_playing()):
		if _late_shot_at >= 0.0:
			_take_the_charge_look()              # the hour ended first: the look as it stands
		_hour_seen = hour
		_hour_began_at = _clock
		_hour_shot_at = _clock + 1.9          # the hour's moves are made, its smoke hangs
		var row := _state("hour")
		(_record["hours"] as Array).append(row)
		# FUN-B4 (FUNB4-22): the hour of a charge is played at 1x from its first frame —
		# at the job's own speed a late frame under load could step past the charge
		# (0.66 to 0.98 of the hour) and the look found the squadrons back in line
		var fx0 = row.get("fx")
		if fx0 is Dictionary and not ((fx0 as Dictionary).get("charges", []) as Array).is_empty():
			Engine.time_scale = 1.0
			_slowed = true
			row["slowed"] = true
	if _hour_shot_at >= 0.0 and _clock >= _hour_shot_at:
		_hour_shot_at = -1.0
		var mid := _state("hour_mid")
		_shoot(mid, "hour_%02d" % _hour_seen)
		((_record["hours"] as Array)[(_record["hours"] as Array).size() - 1] as Dictionary)["mid"] = mid
		# the hour of a charge (the user's word, November 30, 2026): the horse goes in
		# in the hour's last third — a second look then: the first frame its squadrons
		# are out of the line, or, at the latest, as the charge ends (so the claim
		# that reads it can still fail — FUNB4-22)
		var fx = mid.get("fx")
		if fx is Dictionary and not ((fx as Dictionary).get("charges", []) as Array).is_empty():
			_late_shot_at = _clock
			_late_until = _hour_began_at + 2.9
	if _late_shot_at >= 0.0 and (_clock >= _late_until or _charging_out(field)):
		_take_the_charge_look()


func _charging_out(field) -> bool:
	"""Is a squadron of a block that charges this hour out of its line now?"""
	if not field.has_method("fx_now"):
		return false
	var fx: Dictionary = field.fx_now()
	var out: Dictionary = fx.get("out", {})
	for id in fx.get("charges", []):
		if int(out.get(id, 0)) > 0:
			return true
	return false


func _take_the_charge_look() -> void:
	_late_shot_at = -1.0
	_late_until = -1.0
	var late := _state("hour_late")
	_shoot(late, "hour_%02d_charge" % _hour_seen)
	((_record["hours"] as Array)[(_record["hours"] as Array).size() - 1] as Dictionary)["late"] = late
	if _slowed:
		_slowed = false
		Engine.time_scale = maxf(float(_job.get("time_scale", 1.0)), 0.1)


func _rect(c: Control) -> Array:
	var r := c.get_global_rect()
	return [snappedf(r.position.x, 0.1), snappedf(r.position.y, 0.1),
			snappedf(r.size.x, 0.1), snappedf(r.size.y, 0.1)]


func _state(what: String) -> Dictionary:
	"""What stands on screen now, read off the window itself."""
	var out := {"what": what, "t": snappedf(_clock, 0.01), "visible": bool(_node.visible),
			"field_up": bool(_node._field_up), "final": bool(_node._final),
			"hand_open": bool(_node.is_hand_open()), "hand": _hand_state()}
	var field = _field()
	if field == null or not bool(_node._field_up):
		return out
	out["hour"] = int(field.hour_shown())
	out["said"] = str(field._said.text)
	out["clock"] = str(field._clock.text)
	out["title"] = str(field._title.text)
	out["playing"] = bool(field.is_playing())
	out["ended"] = bool(field.has_ended())
	out["waiting"] = bool(field.is_waiting())
	out["close"] = bool(field._btn_close.visible)
	out["replay"] = bool(field._btn_replay.visible)
	out["skip_hint"] = bool(field._skip_hint.visible)
	out["speed_shown"] = bool(field._btn_speed.visible)      # the field's own (under it)
	out["banner"] = str(field._banner.text) if field._banner.visible else ""
	out["lost"] = [str(field._lost_low.text), str(field._lost_high.text)]
	out["low"] = str(field._low)
	out["sheet"] = [field._sheet_rect.position.x, field._sheet_rect.position.y,
			field._sheet_rect.size.x, field._sheet_rect.size.y]
	var blocks := {}
	for id in field._blocks:
		var b = field._blocks[id]
		blocks[id] = [snappedf(b.position.x, 0.1), snappedf(b.position.y, 0.1),
				snappedf(b.size.x, 0.1), snappedf(b.size.y, 0.1), int(b.mood),
				snappedf(b.modulate.a, 0.01), snappedf(b.rotation, 0.01)]
	out["blocks"] = blocks
	var labels := {}
	for key in field._tags:
		var tag: Dictionary = field._tags[key]
		var box: Control = tag["box"]
		labels[key] = [str((tag["label"] as Label).text), bool(box.visible), snappedf(box.position.x, 0.1),
				snappedf(box.position.y, 0.1), snappedf(box.size.x, 0.1), snappedf(box.size.y, 0.1)]
	out["labels"] = labels
	# FUN-B3: the marks that wait at the edges (their words and where they stand),
	# and the men figure by each flag
	var marks := {}
	for key in field._marks:
		var mark: Label = field._marks[key]
		marks[key] = [str(mark.text), snappedf(mark.position.x, 0.1), snappedf(mark.position.y, 0.1),
				snappedf(mark.size.x, 0.1), snappedf(mark.size.y, 0.1)]
	out["marks"] = marks
	out["men"] = [str(field._men_low.text), str(field._men_high.text)]
	# how the hour's fighting is drawn: who fires, which horse rides, which charges,
	# and how many squadrons of each block are out of its line now
	if field.has_method("fx_now"):
		out["fx"] = (field.fx_now() as Dictionary).duplicate(true)
	# FUN-B5: the guns as they are drawn now — every battery and its look, the gun
	# corps at the edges, the lines of fire, the words by a line under the guns
	if field.has_method("guns_now"):
		out["guns"] = (field.guns_now() as Dictionary).duplicate(true)
	out["rects"] = {"title": _rect(field._title), "clock": _rect(field._clock),
			"said": _rect(field._said), "speed": _rect(field._btn_speed),
			"close": _rect(field._btn_close), "skip_hint": _rect(field._skip_hint)}
	out["backdrop"] = _rect(field._backdrop)
	var panel = field.hand_panel()
	if panel != null:
		var shown: bool = bool(panel.visible)
		out["panel_shown"] = shown
		if shown:
			var read: Dictionary = panel.read()
			out["panel"] = read
			# does everything the panel holds fit in the room it was given?
			out["panel_fits"] = float(panel.wanted_height(float(panel.size.x))) <= float(panel.size.y) + 1.0
			out["panel_wants"] = [snappedf(float(panel.wanted_height(float(panel.size.x))), 0.1),
					snappedf(float(panel.size.y), 0.1)]      # (what it asks for, what it was given)
			panel.place(Rect2(panel.position, panel.size))
	if what == "card" or what == "stop" or what == "end":
		out["layouts"] = field.layouts()
	return out


func _shoot(state: Dictionary, tag: String) -> void:
	if _frames_dir == "" or DisplayServer.get_name() == "headless":
		return
	var path := "%s/%s__%02d_%s.png" % [_frames_dir, str(_record.get("id", "frame")), _shot, tag]
	_shot += 1
	var img: Image = root.get_texture().get_image()
	img.save_png(path)
	state["png"] = path
	(_record["frames"] as Array).append(path)


func _finish() -> void:
	if _node != null:
		if not _record.has("called_off") and not _record.has("unreached"):
			_record["last"] = _state("last")
			_record["dismissed_before_close"] = _dismissed
			_node._on_close_pressed()
			_record["closed"] = not bool(_node.visible)
			_record["dismissed"] = _dismissed
		_node.queue_free()
		_node = null
	_results.append(_record)
	_write()
	_next()


func _write() -> void:
	var f := FileAccess.open(str(_spec.get("result", "")), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify({"results": _results}))
		f.close()
