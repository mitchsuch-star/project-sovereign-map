extends SceneTree
# Row FUN, Session FUN-B1 — "the field fights": the battle window with the field
# laid over it, played from REAL payloads and read back.
#
#   <godot> [--headless | --windowed --resolution WxH --position X,Y] \
#           --path godot-client/project-sovereign --script ../../tools/funb1_field_probe.gd
#   with FUNB1_SPEC=<absolute path to a spec json>
#
# The spec: {"result": <abs path>, "window": [w, h], "jobs": [<job>, ...]}
# A job:    {"id": "...", "payload": <abs path>, "frames": <abs dir or "">,
#            "scale": 1.0, "text_size": 1.0, "time_scale": 1.0, "cinematic": true,
#            "mode": "acts", "speed": "x1", "reduce_motion": false,
#            "shots": [seconds, ...], "skip_at": seconds or -1, "replay_at_end": false,
#            "close_at_end": true, "cap_s": 120}
#
# For each job it instantiates `res://scenes/battle_field.tscn` (the window the
# game registers), calls `show_diorama(payload, cinematic)`, and each frame
# reads the window's own state — never a picture: whether the field or the
# table stands, the hour on the clock, the hour's line, where each block is,
# its mood, the buttons. A frame is saved at each of `shots` when a real window
# renders (`tools/funb1_field_walk.py` drives it; the suite's pin runs it
# headless). One engine start plays every job in turn.

var _spec: Dictionary = {}
var _jobs: Array = []
var _ji := -1
var _job: Dictionary = {}
var _results: Array = []
var _node = null
var _clock := 0.0            # the scene's own seconds since the table was laid
var _shots: Array = []
var _si := 0
var _frames_dir := ""
var _record: Dictionary = {}
var _hour_seen := -1
var _after_seen := 0
var _phase := "boot"
var _wait := 3
var _skipped := false
var _replayed := false
var _dismissed := 0
var _cap := 120.0
var _end_hold := 0.0
var _end_shot := false


func _init():
	UiSettings._cfg = ConfigFile.new()
	var settings_class: Variant = UiSettings
	settings_class.set("_persist", false)
	var path := OS.get_environment("FUNB1_SPEC")
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		push_error("[FUNB1] no spec at FUNB1_SPEC=%s" % path)
		quit(2)
		return
	var parsed = JSON.parse_string(f.get_as_text())
	f.close()
	if not (parsed is Dictionary):
		push_error("[FUNB1] the spec did not parse")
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
				# the project opens maximized: the probe's window is its own size,
				# parked off the desktop (never over the user's screen)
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
			_clock += float(root.get_process_delta_time())
			_read()
			_shoot()
			var skip_at := float(_job.get("skip_at", -1.0))
			if skip_at >= 0.0 and not _skipped and _clock >= skip_at:
				_skipped = true
				_record["skipped_at_hour"] = _hour_on_clock()
				_node._skip_to_final()
				_record["after_skip"] = _state()
			if _settled():
				if not _record.has("settled_at"):
					_record["settled_at"] = snappedf(_clock, 0.01)
				_end_hold += float(root.get_process_delta_time())
				if bool(_job.get("replay_at_end", false)) and not _replayed and _end_hold > 0.4:
					_replayed = true
					_end_hold = 0.0
					_record["replayed"] = true
					_record["before_replay"] = _state()
					_record.erase("settled_at")
					_node._on_replay_pressed()
				elif _end_hold > 0.8 and not _end_shot and bool(_job.get("frame_at_end", false)):
					_end_shot = true
					_shoot_end()
				elif _end_hold > 1.2 and _si >= _shots.size():
					_finish()
			elif _clock > _cap:
				_record["error"] = "the battle never settled in %d s" % int(_cap)
				_finish()


func _next() -> void:
	"""The next job, or the end of the run."""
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
	_record = {"id": str(_job.get("id", str(_ji))), "hours": [], "pursuit": [], "frames": [], "error": ""}
	_shots = _job.get("shots", [])
	_si = 0
	_frames_dir = str(_job.get("frames", ""))
	_cap = float(_job.get("cap_s", 120.0))
	_clock = 0.0
	_hour_seen = -1
	_after_seen = 0
	_skipped = false
	_replayed = false
	_dismissed = 0
	_end_hold = 0.0
	_end_shot = false
	_phase = "between"
	_wait = 2


func _open() -> void:
	Engine.time_scale = maxf(float(_job.get("time_scale", 1.0)), 0.1)
	var scale := float(_job.get("scale", 1.0))
	root.content_scale_factor = scale
	UiSettings._cfg.set_value("display", "ui_scale", scale)
	var consts: Dictionary = (UiSettings as Script).get_script_constant_map()
	UiSettings._cfg.set_value("display", "text_size",
			float(_job.get("text_size", float(consts.get("DEFAULT_TEXT_SIZE", 1.0)))))
	Utils.apply_text_size()
	UiSettings._cfg.set_value("display", "battle_scenes", str(_job.get("mode", "acts")))
	UiSettings._cfg.set_value("display", "reduce_motion", bool(_job.get("reduce_motion", false)))
	UiSettings._cfg.set_value("display", "battle_speed", str(_job.get("speed", "x1")))
	var f := FileAccess.open(str(_job.get("payload", "")), FileAccess.READ)
	if f == null:
		_record["error"] = "payload missing"
		_finish()
		return
	var payload = JSON.parse_string(f.get_as_text())
	f.close()
	if not (payload is Dictionary):
		_record["error"] = "payload did not parse"
		_finish()
		return
	var scene: PackedScene = load("res://scenes/battle_field.tscn")
	_node = scene.instantiate()
	root.add_child(_node)
	_node.dismissed.connect(func(): _dismissed += 1)
	_node.show_diorama(payload, bool(_job.get("cinematic", true)))
	_record["view"] = [root.get_visible_rect().size.x, root.get_visible_rect().size.y]
	_record["opened_field"] = bool(_node._field_up)
	_record["opened_final"] = bool(_node._final)
	_record["opened"] = _state()
	# FUNB1-29: where every standing block and every name stands at each hour's
	# rest — the field's own layout, read with nothing on screen moved
	if bool(_node._field_up) and _field() != null:
		_record["layouts"] = _field().layouts()
	_phase = "play"


func _field():
	return _node._field if _node != null else null


func _hour_on_clock() -> int:
	var field = _field()
	return int(field.hour_shown()) if field != null and _node._field_up else -1


func _settled() -> bool:
	if _node == null:
		return true
	if not _node._field_up:
		return bool(_node._final)
	var field = _field()
	return field != null and bool(field.has_ended()) and not bool(field.is_playing())


func _rect(c: Control) -> Array:
	var r := c.get_global_rect()
	return [snappedf(r.position.x, 0.1), snappedf(r.position.y, 0.1),
			snappedf(r.size.x, 0.1), snappedf(r.size.y, 0.1)]


func _state() -> Dictionary:
	"""What stands on screen now, read off the window itself."""
	var out := {"t": snappedf(_clock, 0.01), "field_up": bool(_node._field_up),
			"tray_visible": bool(_node._tray.visible), "final": bool(_node._final),
			"visible": bool(_node.visible), "day_room": snappedf(float(_node._day_room), 0.1),
			"acts": _node._acts != null}
	var field = _field()
	if field == null or not _node._field_up:
		return out
	out["hour"] = int(field.hour_shown())
	out["after"] = int(field.after_shown())
	out["said"] = str(field._said.text)
	out["clock"] = str(field._clock.text)
	out["title"] = str(field._title.text)
	out["playing"] = bool(field.is_playing())
	out["ended"] = bool(field.has_ended())
	out["close"] = bool(field._btn_close.visible)
	out["replay"] = bool(field._btn_replay.visible)
	out["skip_hint"] = bool(field._skip_hint.visible)
	out["skip_words"] = str(field._skip_hint.text)
	out["banner"] = str(field._banner.text) if field._banner.visible else ""
	out["verdict"] = str(field._verdict.text) if field._verdict.visible else ""
	out["lost"] = [str(field._lost_low.text), str(field._lost_high.text)]
	out["sides"] = [str(field._side_low.text), str(field._side_high.text)]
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
		labels[key] = [str((tag["label"] as Label).text), bool(box.visible), box.position.x,
				box.position.y, box.size.x, box.size.y, bool(tag["dead"])]
	out["labels"] = labels
	out["absent"] = [str(field._absent_low.text), str(field._absent_high.text)]
	out["rolls"] = bool(field._roll_low.visible)
	out["track"] = [int(field._track.now), int(field._track.hours), int(field._track.ended_at)]
	var plate = field._sheet.tex
	out["plate"] = str(plate.resource_path) if plate != null else ""
	var words := {}
	for part in field._feature_labels:
		words[part] = str((field._feature_labels[part] as Label).text)
	out["ground_words"] = words
	out["rects"] = {"title": _rect(field._title), "clock": _rect(field._clock),
			"said": _rect(field._said), "verdict": _rect(field._verdict),
			"banner": _rect(field._banner), "close": _rect(field._btn_close),
			"replay": _rect(field._btn_replay), "speed": _rect(field._btn_speed),
			"lost_low": _rect(field._lost_low), "lost_high": _rect(field._lost_high),
			"side_low": _rect(field._side_low), "side_high": _rect(field._side_high),
			"skip_hint": _rect(field._skip_hint)}
	out["speed_words"] = str(field._btn_speed.text)
	# the desk under the sheet: what covers the game behind the field
	out["backdrop"] = _rect(field._backdrop)
	out["backdrop_alpha"] = snappedf(float(field._backdrop.color.a) * float(field._backdrop.modulate.a)
			* float(field.modulate.a), 0.01)
	out["backdrop_shown"] = bool(field._backdrop.is_visible_in_tree())
	# the day's end on a small window: where the banner stands, how many of the
	# end's lines the room held, and whether the last of them is cut
	out["banner_in_row"] = bool(field._banner_in_row)
	out["title_shown"] = bool(field._title.visible)
	out["tiers"] = [int(field._tiers_shown), int(field._tiers.size())]
	out["verdict_fits"] = float(field._verdict.get_content_height()) <= float(field._verdict.size.y) + 1.0
	return out


func _read() -> void:
	"""One row for each hour the clock reaches (its state at first sight), and
	one for each beat of the pursuit told after the last of them."""
	var hour := _hour_on_clock()
	if hour != _hour_seen and hour >= 0:
		_hour_seen = hour
		(_record["hours"] as Array).append(_state())
	var field = _field()
	if field == null or not _node._field_up:
		return
	var after := int(field.after_shown())
	if after < _after_seen:
		_after_seen = after                  # a replay: the pursuit is told again
	elif after > _after_seen and bool(field.is_playing()):
		_after_seen = after
		(_record["pursuit"] as Array).append(_state())


func _shoot() -> void:
	if _si >= _shots.size():
		return
	if _clock < float(_shots[_si]):
		return
	var state := _state()
	state["shot"] = _si
	if _frames_dir != "" and DisplayServer.get_name() != "headless":
		var path := "%s/%s_%02d.png" % [_frames_dir, str(_record.get("id", "frame")), _si]
		var img: Image = root.get_texture().get_image()
		img.save_png(path)
		state["png"] = path
	(_record["frames"] as Array).append(state)
	_si += 1


func _shoot_end() -> void:
	"""The frame of the day's end (a real window only)."""
	if _frames_dir == "" or DisplayServer.get_name() == "headless":
		return
	var path := "%s/%s__end.png" % [_frames_dir, str(_record.get("id", "frame"))]
	var img: Image = root.get_texture().get_image()
	img.save_png(path)
	_record["end_png"] = path


func _finish() -> void:
	if _node != null:
		_record["end"] = _state()
		_record["dismissed_before_close"] = _dismissed
		if bool(_job.get("close_at_end", true)):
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
