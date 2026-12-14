extends SceneTree
# Row FUN, Session FUN-5 (December 12, 2026) — FUN4-59, THE LOG NEVER STARTS
# MID-SENTENCE.
#
#   <godot> --headless --path godot-client/project-sovereign \
#           --script <abs path>/tools/fun5_log_probe.gd -- <out json> <setup> [shipped|line]
#
#   setup: "his"   — 5120 x 1377 at Interface Scale 1.8, text at the shipped
#                    115 % (the player's own screen);
#          "small" — 1600 x 900, a first launch's derived scale.
#
# M2's third reading (December 8): a blind reader gave a court's figures to a
# marshal — "One marshal's refusal cost him 10 loyalty (82 to 72)". The log
# behind the box began mid-sentence, "as a refusal: loyalty −10 (82 → 72);
# bond 0 → −20 (−1 a turn). Nothing is charged.": its subject, "Switzerland's
# petition for relief went unanswered and lapses", stood above the window's
# top edge. The log follows its newest line, and the pad under its text put
# the end of the scroll on the start of a LINE (UXR3-F3) — so the top edge
# could open any paragraph in the middle of its sentence.
#
# Boots the REAL main.tscn behind an API stub (the DD-B harness's, copied)
# and drives the shipped log: lines appended through `add_output` as every
# reply prints them, the wheel through `root.push_input`, the window resized
# through `_apply_terminal_size`, and a typed order's tall reply through
# `_execute_command`. After each it reads where the window's top edge stands
# against the label's own paragraphs. `shipped` (the default) measures the
# log as it ships; `line` re-applies the old pad after every line — the
# whole-LINE snap as it stood before FUN-5 — the arm that proves the probe
# still meets the fault. Pinned by
# `tests/test_fun5_the_log_never_starts_mid_sentence.py`.

const HARD_FRAME_LIMIT := 6000


class ApiStub extends Node:
	var calls: Array = []

	func _answer(method: String, cb):
		calls.append(method)
		if cb is Callable:
			cb.call({"success": false, "message": "fun5 stub"})

	func test_connection(cb = null): _answer("test_connection", cb)
	func get_map_topology(_cb = null): calls.append("get_map_topology")
	func get_march_quotes(r, _cb = null): calls.append("march_quotes:" + str(r))
	func get_ledger(cb = null): _answer("get_ledger", cb)
	func get_diplomatic_ledger(cb = null): _answer("get_diplomatic_ledger", cb)
	func get_marshal_overview(cb = null): _answer("get_marshal_overview", cb)
	func get_dispatch(cb = null): _answer("get_dispatch", cb)
	func get_gazette(cb = null): _answer("get_gazette", cb)
	func get_campaign_log(cb = null): _answer("get_campaign_log", cb)
	func get_mailbox(_cb = null): calls.append("get_mailbox")
	func get_pending_envoy(cb = null): _answer("get_pending_envoy", cb)
	func get_pending_redemption(_cb = null): calls.append("get_pending_redemption")
	func get_campaign_end(_cb = null): calls.append("get_campaign_end")
	func list_saves(_cb = null): calls.append("list_saves")
	func load_game(_f, _cb = null): calls.append("load_game")
	func save_game(_f, _cb = null): calls.append("save_game")
	func new_game(_cb = null, _scenario = ""): calls.append("new_game")
	func set_llm_key(_k, _cb = null): calls.append("set_llm_key")
	var held_sends: Array = []
	func send_command(c, cb = null, r = false):
		calls.append("send:" + str(c) + ("|relayed" if r else ""))
		held_sends.append([str(c), cb])
	func answer_send(payload) -> String:
		if held_sends.is_empty():
			return ""
		var entry: Array = held_sends.pop_front()
		if entry[1] is Callable:
			(entry[1] as Callable).call(payload)
		return str(entry[0])
	func send_structured_command(c, _d = null, _cb = null): calls.append("send_structured:" + str(c))
	func send_dialogue_response(_c, _cb = null, _id = -1): calls.append("send_dialogue_response")
	func send_dialogue_response_with_params(_c, _p = null, _cb = null, _id = -1): calls.append("send_dialogue_response_with_params")
	func send_capture_choice_response(_c, _cb = null, _id = -1): calls.append("send_capture_choice_response")
	func send_strategic_response(_m, _t = null, _c = null, _cb = null): calls.append("send_strategic_response")
	func send_objection_response(_c, _cb = null): calls.append("send_objection_response")
	func send_marshal_petition_response(_c, _cb = null): calls.append("send_marshal_petition_response")
	func send_glorious_charge_response(_c, _cb = null): calls.append("send_glorious_charge_response")
	func send_diplomatic_objection_response(_c, _cb = null): calls.append("send_diplomatic_objection_response")
	func send_redemption_response(_c, _cb = null): calls.append("send_redemption_response")
	func activate_mailbox_item(_i, _cb = null): calls.append("activate_mailbox_item")
	func respond_to_mailbox_item(_i, _c = null, _cb = null): calls.append("respond_to_mailbox_item")
	func cancel_strategic_order(m, _cb = null): calls.append("cancel:" + str(m))
	func dismiss_notification(_i, _cb = null): calls.append("dismiss_notification")
	func dismiss_all_notifications(_cb = null): calls.append("dismiss_all_notifications")
	func get_march_reach(m, _cb = null): calls.append("march_reach:" + str(m))
	func get_order_quote(m, kind, target, _cb = null):
		calls.append("order_quote:%s|%s|%s" % [str(m), str(kind), str(target)])
	func get_directive_quote(_line, _click, _cb = null): calls.append("directive_quote")
	func send_directive(_l, _m, _e, _c, _cb = null): calls.append("directive")


# The lines a turn prints, long and short — the lapsed petition among them, as
# M2's third reading met it. (Plain text: the log's own bbcode is the caller's.)
const LINES := [
	"Switzerland's petition for relief went unanswered and lapses as a refusal: Switzerland's loyalty −10 (82 → 72); its bond with us 0 → −20 (−1 a turn). Nothing is charged.",
	"Ney attacks Smola at Ulm.",
	"Ney leads the charge: being Bold adds 15% to his attack.",
	"The battle at Ulm: the French under Ney attacked the Austrians under Mack across the Iller and drove them from the field after six hours of fighting, losing 2,400 men to their 5,100.",
	"Mack holds exactly where he was ordered: being To the letter adds 15% to his defence.",
	"Turn 6 ends.",
	"Bavaria asks for the return of Tyrol, which Austria has held since the last peace; its court will remember whether you answered, and how, when it next weighs an alliance against you.",
	"Davout reaches Franconia.",
]

var _frames := 0
var _main = null
var _api = null
var _out_path := ""
var _setup := "small"
var _mode := "shipped"
var _out: Dictionary = {}
var _fatal := ""
var _done := false
var _h_full := 0.0   # FUN5-65: the window's height before the tall walk shortens it


func _init():
	var args := OS.get_cmdline_user_args()
	_out_path = args[0] if args.size() > 0 else ""
	_setup = args[1] if args.size() > 1 else "small"
	_mode = args[2] if args.size() > 2 else "shipped"
	UiSettings._cfg = ConfigFile.new()
	UiSettings._persist = false
	if _setup == "his":
		UiSettings._cfg.set_value("display", "ui_scale", 1.8)
		UiSettings._cfg.set_value("display", "ui_scale_auto", false)
		UiSettings._cfg.set_value("display", "scale_acknowledged", true)
	process_frame.connect(_tick)
	_boot.call_deferred()


func _tick():
	_frames += 1
	if _frames > HARD_FRAME_LIMIT and not _done:
		_fatal = "frame limit hit"
		_finish()


func _boot():
	if _out_path == "":
		_fatal = "no out path"
		_finish()
		return
	root.mode = Window.MODE_WINDOWED
	root.size = Vector2i(5120, 1377) if _setup == "his" else Vector2i(1600, 900)
	var packed: PackedScene = load("res://scenes/main.tscn")
	if packed == null:
		_fatal = "main.tscn did not load"
		_finish()
		return
	_main = packed.instantiate()
	_api = ApiStub.new()
	_api.name = "APIClient"
	var real = _main.get_node_or_null("APIClient")
	if real != null:
		_main.remove_child(real)
		real.queue_free()
	_main.add_child(_api)
	root.add_child(_main)
	if "api_client" in _main:
		_main.set("api_client", _api)
	_run.call_deferred()


func _wait(n: int) -> void:
	for _i in range(n):
		await process_frame


func _wheel(at: Vector2, down: bool) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_WHEEL_DOWN if down else MOUSE_BUTTON_WHEEL_UP
	ev.pressed = true
	ev.factor = 1.0
	ev.position = at
	ev.global_position = at
	root.push_input(ev)
	var up := ev.duplicate()
	up.pressed = false
	root.push_input(up)


func _scroll() -> ScrollContainer:
	return _main.get("output_scroll")


func _label() -> RichTextLabel:
	return _main.get("output_display")


func _old_line_snap() -> void:
	"""The `line` arm: the pad as UXR3-F3 set it before FUN-5 — the end of the
	scroll on the first LINE start at or below the top edge — and the end."""
	var scroll := _scroll()
	var label := _label()
	var pad: StyleBox = label.get_theme_stylebox("normal")
	if not (pad is StyleBoxEmpty):
		return
	pad.content_margin_bottom = 0.0
	label.update_minimum_size()
	scroll.update_minimum_size()
	scroll.get_combined_minimum_size()
	scroll.queue_sort()
	await _wait(2)
	var top := float(label.get_content_height()) - scroll.size.y
	var want := 0.0
	if top > 0.0:
		for i in range(label.get_line_count()):
			var at := float(label.get_line_offset(i))
			if at >= top - 0.5:
				want = at - top
				break
	pad.content_margin_bottom = want
	label.update_minimum_size()
	scroll.update_minimum_size()
	scroll.get_combined_minimum_size()
	scroll.queue_sort()
	await _wait(2)
	scroll.scroll_vertical = int(scroll.get_v_scroll_bar().max_value)
	await _wait(1)


func _top(tag: String) -> Dictionary:
	"""Where the window's top edge stands against the label's paragraphs."""
	var scroll := _scroll()
	var label := _label()
	var top := float(scroll.scroll_vertical)
	var view_h := scroll.size.y
	var text_h := float(label.get_content_height())
	var count := label.get_paragraph_count()
	var para := -1
	# FUN5-24: within a pixel, as `Utils.log_head_paragraph` reads it (the
	# scroll is whole pixels, a paragraph's offset is not)
	for p in range(count - 1, -1, -1):
		var at := float(label.get_paragraph_offset(p))
		if at >= text_h - 0.5:
			continue
		if at <= top + 1.0:
			para = p
			break
	var start := float(label.get_paragraph_offset(para)) if para >= 0 else 0.0
	var next_start := float(label.get_paragraph_offset(para + 1)) if para + 1 < count else text_h
	var parsed := label.get_parsed_text().split("\n")
	# the newest paragraph (the last with a line of its own) and its height
	var newest_start := 0.0
	for p in range(count - 1, -1, -1):
		var at := float(label.get_paragraph_offset(p))
		if at < text_h - 0.5:
			newest_start = at
			break
	return {
		"newest_tall": text_h - newest_start > view_h + 0.5,
		"tag": tag, "top": top, "view_h": view_h, "text_h": text_h,
		"width": label.size.x,
		"para": para,
		"at_start": para < 0 or absf(start - top) <= 1.0,
		"tall": next_start - start > view_h + 0.5,
		"text": (parsed[para] if para >= 0 and para < parsed.size() else "").substr(0, 90),
		"newest_shown": text_h <= top + view_h + 1.0,
		"lines": label.get_line_count(),
		# FUN5-24: the head over the top line — as computed, as last drawn, and
		# how much of the window it covers
		"head": str(_main.call("_output_head")),
		"head_drawn": str(_main.get("_output_head_text")),
		"head_px": Utils.log_head_px(label, top),
		"para_head": (parsed[para] if para >= 0 and para < parsed.size() else "").strip_edges(),
	}


func _run() -> void:
	await _wait(60)
	_out["desk_mode"] = str(_main.get("_desk_mode_now"))
	if str(_main.get("_desk_mode_now")) == "bar" and not bool(_main.get("_ui5_log_open")):
		_main.call("_ui5_open_log")
		await _wait(8)
	var scroll := _scroll()
	_out["view_h"] = scroll.size.y
	_out["line_px"] = float(_main.call("_output_line_px"))
	# A — the log follows its newest line: forty lines, each read
	var follow: Array = []
	for k in range(40):
		_main.add_output(LINES[k % LINES.size()])
		await _wait(5)
		if _mode == "line":
			await _old_line_snap()
		follow.append(_top("follow %d" % k))
	_out["follow"] = follow
	if _mode == "line":
		_finish()
		return
	# B — the wheel: six notches up, then down to the end
	var wheel: Array = []
	var centre := scroll.get_global_rect().get_center()
	for k in range(6):
		_wheel(centre, false)
		await _wait(3)
		wheel.append(_top("up %d" % k))
	for k in range(8):
		_wheel(centre, true)
		await _wait(3)
		wheel.append(_top("down %d" % k))
	_out["wheel"] = wheel
	# C — the window's height changed (the grip, the column): re-snapped
	var resized: Array = []
	var w0: float = float(_main.get("_terminal_width"))
	var h0: float = float(_main.get("_terminal_height"))
	_h_full = h0
	for h in [h0 + 37.0, h0 + 111.0, h0]:
		_main.call("_apply_terminal_size", w0, h)
		await _wait(10)
		resized.append(_top("height %d" % int(h)))
	_out["resized"] = resized
	# D — a typed order's tall reply opens on its FIRST line
	var lines := PackedStringArray()
	for i in range(40):
		lines.append("Line %d of the long reply, Sire." % (i + 1))
	var line: LineEdit = _main.get("command_input")
	_main.call("set_input_enabled", true)
	line.grab_focus()
	line.text = "help"
	_main.call("_execute_command")
	await _wait(2)
	_api.answer_send({"success": true, "message": "\n".join(lines)})
	await _wait(14)
	_out["reply"] = _top("reply")
	_out["reply_held"] = bool(_main.get("_reply_raised")) or bool(_main.get("_reply_held"))
	await _tall_walk()
	await _touch_walk()
	_finish()


func _wheel_by(at: Vector2, down: bool, factor: float) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_WHEEL_DOWN if down else MOUSE_BUTTON_WHEEL_UP
	ev.pressed = true
	ev.factor = factor
	ev.position = at
	ev.global_position = at
	root.push_input(ev)
	var up := ev.duplicate()
	up.pressed = false
	root.push_input(up)


func _touch_walk() -> void:
	"""FUN5-65 — G: a touchpad sends many small steps (a factor under 1, the
	fraction of a notch each one moves). The window back at its full height
	and the log on its end, twenty steps of a twentieth up — one notch in
	all — each top recorded, and where one notch from the same place stops."""
	var scroll := _scroll()
	var label := _label()
	var w0: float = float(_main.get("_terminal_width"))
	_main.call("_apply_terminal_size", w0, _h_full)
	await _wait(10)
	_main.add_output(LINES[2])
	await _wait(8)
	var line_px := float(_main.call("_output_line_px"))
	var at0 := float(scroll.scroll_vertical)
	var end_px := float(_main.call("_output_end_px"))
	var one := Utils.log_wheel_stop(label, at0, -line_px * 3.0, scroll.size.y, end_px)
	var centre := scroll.get_global_rect().get_center()
	var tops: Array = []
	for k in range(20):
		_wheel_by(centre, false, 0.05)
		await _wait(1)
		tops.append(float(scroll.scroll_vertical))
	_out["touch"] = {"from": at0, "one_notch": one, "tops": tops, "line_px": line_px}


func _tall_walk() -> void:
	"""FUN5-24 — E: a paragraph taller than the window, read up through with
	the wheel and down again, the window at its shortest; F: the wheel's
	reach as a function, walked over the whole log with a window three and a
	half lines tall (the press's 1600 x 900 log), each step's two stops and
	their heads recorded."""
	_main.call("_end_reply")
	await _wait(6)
	var scroll := _scroll()
	var label := _label()
	var line_px := float(_main.call("_output_line_px"))
	var w0: float = float(_main.get("_terminal_width"))
	_main.call("_apply_terminal_size", w0, 0.0)   # clamped to the shortest window
	await _wait(10)
	var view_h := scroll.size.y
	# a paragraph twice the window's lines and more, whatever the width
	var want := int(ceil(view_h / line_px * 2.0 + 3.0) * ceil(label.size.x / (line_px * 0.45)))
	var words := PackedStringArray()
	var n := 0
	while " ".join(words).length() < want:
		words.append(LINES[[0, 3, 6, 4][n % 4]])
		n += 1
	_main.add_output(" ".join(words))
	await _wait(6)
	_main.add_output(LINES[1])
	await _wait(8)
	var tall: Array = [_top("tall end")]
	var centre := scroll.get_global_rect().get_center()
	var start := float(label.get_paragraph_offset(maxi(0, label.get_paragraph_count() - 3)))
	for k in range(40):
		if float(scroll.scroll_vertical) <= start - 1.0:
			break
		_wheel(centre, false)
		await _wait(3)
		tall.append(_top("tall up %d" % k))
	for k in range(40):
		var was := scroll.scroll_vertical
		_wheel(centre, true)
		await _wait(3)
		tall.append(_top("tall down %d" % k))
		if scroll.scroll_vertical == was:
			break
	_out["tall"] = tall
	_out["tall_view_h"] = view_h
	# F — the reach, as a function
	var synth := line_px * 3.5
	var end_px := maxf(0.0, float(label.get_content_height()) - synth)
	var reach: Array = []
	var at := end_px
	for k in range(80):
		var s := Utils.log_wheel_stop(label, at, -line_px * 3.0, synth, end_px)
		reach.append({"at": at, "to": s, "head_at": Utils.log_head_px(label, at),
			"head_to": Utils.log_head_px(label, s), "view_h": synth,
			"inside": Utils.log_head_paragraph(label, s) >= 0})
		if s >= at:
			break
		at = s
	for k in range(80):
		var s := Utils.log_wheel_stop(label, at, line_px * 3.0, synth, end_px)
		reach.append({"at": at, "to": s, "head_at": Utils.log_head_px(label, at),
			"head_to": Utils.log_head_px(label, s), "view_h": synth,
			"inside": Utils.log_head_paragraph(label, s) >= 0})
		if s <= at:
			break
		at = s
	_out["reach"] = reach
	_out["reach_end"] = end_px
	# FUN5-27: the other side's rows named with their owner on Berthier's lines
	var labels := {}
	for row in ["Square formation (vs cavalry)", "Square formation (vs artillery)",
			"Artillery overwatch", "Bold nature", "Terrain (Hills)", "Square formation"]:
		labels[row] = Utils.battle_row_label(row, "Abdurrahman")
	_out["row_labels"] = labels


func _finish():
	if _done:
		return
	_done = true
	_out["done"] = _fatal == ""
	_out["fatal"] = _fatal
	_out["setup"] = _setup
	_out["mode"] = _mode
	var f := FileAccess.open(_out_path, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(_out))
		f.close()
	quit(0)
