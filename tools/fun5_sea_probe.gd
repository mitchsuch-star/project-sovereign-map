extends SceneTree
# Row FUN, Session FUN-5 (December 12, 2026) — THE SEA MADE PLAIN, the client.
#
#   <godot> --headless --path godot-client/project-sovereign \
#           --script <abs path>/tools/fun5_sea_probe.gd -- <spec json> <out json>
#
# Spec: {"topology": <GET /map_topology>, "game_state": <GET /test -> game_state>,
#        "old_overlay": <the same naval_overlay without the sea rows>,
#        "size": [w, h]}
#
# The REAL game map (scenes/map.gd, the Europe renderer) fed exactly as
# main.gd feeds it — `set_region_topology`, `update_all_regions`,
# `update_naval_overlay`, `update_court_fear` — and driven as the player
# drives it:
#   A  the M key's cycle (`cycle_map_fill_mode`, the call main.gd's KEY_M
#      makes) walks the modes to "Sea";
#   B  in the sea mode every strait's mark and every sea's plate is hovered
#      with a real mouse motion at its own screen point: the hover's key, its
#      row, and the tooltip's lines as the tooltip layer holds them;
#   C  in the political mode a strait's mark still stands; a press on it
#      shows the sea map, and in the sea map a press opens the crossing;
#   D  a world without the sea rows (an older server, or a world without the
#      sea rules): the sea mode leaves for the first mode, says so, and the
#      cycle skips it;
#   E  (FUN5-14) a voyage's dashed line hovered over its open water: its
#      tooltip's lines. Every hover records `fit` — the widest drawn line
#      against the box's inner width, measured with the font and size the
#      tooltip layer draws with — so a line that runs off its box is seen;
#   F  (FUN5-16) a panel laid over the Atlantic's plate (the UI rects main.gd
#      pushes for the map's names): where the plate stands then, its box
#      against the panel and the map, and its hover there;
#   H  (FUN5-18) every point of the Atlantic's plate covered but one, and that
#      one half: where the plate stands (its first point, never cut in two);
#   G  (FUN5-17) Murat moved to Constantinople, on the Bosphorus, in the sea
#      map and the political: where the strait's mark stands against his
#      piece, and what the cursor names on each;
#   J  (FUN5-28, FUN5-29, FUN5-30) the press's crowding at the whole sheet —
#      Murat in Rumelia, the city's garrison chip by the Bosphorus, the
#      Ottoman envoy's turn mark on the city — then a zoom in and back: the
#      marks' boxes the names dodge as they stand now, and every name, chip
#      and place name under a mark.
# Nothing here decides a verdict: the backend's rows are the words, and
# `tests/test_fun5_the_sea_map.py` reads the record.
#
# Safety rails (IQ-10's): UiSettings shimmed in memory, the tooltip delay
# "instant"; the record JSON is written on every exit path.

const FRAME_LIMIT := 9000
const MapTooltipLayer = preload("res://scenes/map_tooltip_layer.gd")

var _spec: Dictionary = {}
var _out_path := ""
var _map = null
var _out: Dictionary = {}
var _fatal := ""
var _done := false
var _frames := 0
var _modes_said: Array = []
var _crossings_pressed: Array = []


func _init():
	var args := OS.get_cmdline_user_args()
	var spec_path: String = args[0] if args.size() > 0 else ""
	_out_path = args[1] if args.size() > 1 else ""
	UiSettings._cfg = ConfigFile.new()
	UiSettings._persist = false
	UiSettings._cfg.set_value("display", "tooltip_delay", "instant")
	if spec_path != "":
		var parsed = JSON.parse_string(FileAccess.get_file_as_string(spec_path))
		if parsed is Dictionary:
			_spec = parsed
	process_frame.connect(_tick)
	_boot.call_deferred()


func _tick():
	_frames += 1
	if _frames > FRAME_LIMIT and not _done:
		_fatal = "frame limit hit"
		_finish()


func _boot():
	if _out_path == "" or _spec.is_empty():
		_fatal = "no spec or no out path"
		_finish()
		return
	root.mode = Window.MODE_WINDOWED
	var size = _spec.get("size", [1600, 900])
	root.size = Vector2i(int(size[0]), int(size[1]))
	var script = load("res://scenes/map.gd")
	if script == null:
		_fatal = "map.gd did not load"
		_finish()
		return
	_map = Control.new()
	_map.name = "MapArea"
	_map.set_script(script)
	_map.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(_map)
	_run.call_deferred()


func _wait(n: int) -> void:
	for _i in range(n):
		await process_frame


func _push_motion(at: Vector2) -> void:
	var ev := InputEventMouseMotion.new()
	ev.position = at
	ev.global_position = at
	root.push_input(ev, true)


func _push_left(at: Vector2, pressed: bool) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = pressed
	ev.button_mask = MOUSE_BUTTON_MASK_LEFT if pressed else 0
	ev.position = at
	ev.global_position = at
	root.push_input(ev, true)


func _layer_report() -> Dictionary:
	var rep: Dictionary = _map.order_layer.report()
	return {"straits": int(rep.get("straits", -1)), "sea_plates": int(rep.get("sea_plates", -1)),
		"sea_mode": bool(rep.get("sea_mode", false))}


func _world_point(key: String) -> Vector2:
	var is_strait := key.begins_with("s")
	var rows = _map.naval_overlay.get("straits" if is_strait else "seas", [])
	var i := int(key.substr(1))
	if not (rows is Array) or i < 0 or i >= rows.size():
		return Vector2(-1, -1)
	var p = rows[i].get("icon" if is_strait else "plate", [])
	if not (p is Array) or p.size() < 2:
		return Vector2(-1, -1)
	return Vector2(float(p[0]), float(p[1]))


func _tooltip_texts() -> Array:
	var out: Array = []
	var layer = _map.tooltip_layer
	if layer == null or not bool(layer._visible_tooltip):
		return out
	for line in layer._lines:
		if line is Dictionary and not bool(line.get("spacer", false)):
			out.append(str(line.get("text", "")))
	return out


func _hover(key: String) -> Dictionary:
	"""Bring `key`'s mark into the view's centre, move the mouse onto it, and
	read what the player is shown."""
	var world := _world_point(key)
	var rec := {"key": key, "world": [world.x, world.y]}
	if world.x < 0:
		rec["drawn"] = false
		return rec
	_map.focus_on_map_point(world)
	await _wait(3)
	var at: Vector2 = _map.sea_mark_screen_point(key)
	rec["screen"] = [at.x, at.y]
	rec["drawn"] = at.x >= 0.0
	if at.x < 0.0:
		return rec
	rec["inside"] = _map.get_global_rect().has_point(at)
	_push_motion(at + Vector2(1, 0))
	_push_motion(at)
	for _i in range(600):
		await process_frame
		if _tooltip_texts().size() > 0 and str(_map._tooltip_hover_key()) == "w:" + key:
			break
	rec["hover_key"] = str(_map._tooltip_hover_key())
	var row: Dictionary = _map.hovered_sea_mark
	rec["row"] = row.duplicate(true)
	rec["lines"] = _tooltip_texts()
	rec["fit"] = _fit()
	return rec


func _fit() -> Dictionary:
	"""The tooltip on screen: its widest drawn line against its box's inner
	width (the layer's own font, size and box) — FUN5-14."""
	var layer = _map.tooltip_layer
	if layer == null or not bool(layer._visible_tooltip):
		return {"widest": -1.0, "inner": -1.0}
	var font = ThemeDB.fallback_font
	var widest := 0.0
	for line in layer._lines:
		if line is Dictionary and not bool(line.get("spacer", false)):
			var px: int = MapTooltipLayer.line_px(int(line.get("size", MapTooltipLayer.BODY_DESIGN_PX)))
			if font != null:
				widest = maxf(widest, font.get_string_size(str(line.get("text", "")),
					HORIZONTAL_ALIGNMENT_LEFT, -1, px).x)
	return {"widest": widest,
		"inner": float(layer._width) * MapTooltipLayer.type_ratio() - 2.0 * MapTooltipLayer.PADDING}


func _plate_global_box(key: String, at: Vector2) -> Rect2:
	"""Plate `key`'s box (GLOBAL) were it centred at screen point `at`."""
	var layer = _map.order_layer
	for entry in layer._sea_plates:
		if "p" + str(int(entry.get("index", -1))) == key:
			var local_box: Rect2 = layer._plate_box(at - layer.global_position, str(entry.get("text", "")))
			return Rect2(local_box.position + layer.global_position, local_box.size)
	return Rect2()


func _dodge(key: String) -> Dictionary:
	"""A panel over plate `key` at its first point: where the plate stands
	then, its box, and its hover — and, the panel lifted, back at the first."""
	var rec := {"key": key}
	var world := _world_point(key)
	_map.focus_on_map_point(world)
	await _wait(3)
	var before: Vector2 = _map.sea_mark_screen_point(key)
	rec["before"] = [before.x, before.y]
	var panel := Rect2(before - Vector2(220.0, 70.0), Vector2(440.0, 140.0))
	rec["panel"] = [panel.position.x, panel.position.y, panel.size.x, panel.size.y]
	_map.set_ui_avoid_rects([panel])
	await _wait(3)
	var after: Vector2 = _map.sea_mark_screen_point(key)
	rec["after"] = [after.x, after.y]
	var box := _plate_global_box(key, after)
	rec["box"] = [box.position.x, box.position.y, box.size.x, box.size.y]
	rec["clear"] = box.size.x > 0.0 and not box.intersects(panel)
	rec["on_screen"] = _map.get_global_rect().encloses(box)
	_push_motion(after + Vector2(1, 0))
	_push_motion(after)
	for _i in range(600):
		await process_frame
		if _tooltip_texts().size() > 0 and str(_map._tooltip_hover_key()) == "w:" + key:
			break
	rec["hover_key"] = str(_map._tooltip_hover_key())
	_map.set_ui_avoid_rects([])
	await _wait(3)
	var back: Vector2 = _map.sea_mark_screen_point(key)
	rec["back"] = [back.x, back.y]
	return rec


func _half(key: String) -> Dictionary:
	"""H (FUN5-18, FUN5-19): every point of plate `key` covered but one, and
	that one only half (the top bar over the Baltic's at the player's setup;
	the desk card over all of it at 1600 x 900, zoomed out) — the plate is
	not drawn, nor hovered, never cut in two; and with its every point off
	the screen it stands at its first, as any name off the screen."""
	var rec := {"key": key}
	_map.focus_on_map_point(_world_point(key))
	await _wait(3)
	var layer = _map.order_layer
	var entry := {}
	for e in layer._sea_plates:
		if "p" + str(int(e.get("index", -1))) == key:
			entry = e
	var ats: Array = entry.get("ats", [])
	var xform: Transform2D = layer._projection()
	var origin: Vector2 = layer.global_position
	var view := Rect2(origin, layer.size)
	var text := str(entry.get("text", ""))
	var half_box := Rect2()
	for i in range(1, ats.size()):
		var box: Rect2 = layer._plate_box(xform * (ats[i] as Vector2), text)
		box.position += origin
		if view.encloses(box):
			half_box = box
			rec["half_point"] = i
			break
	if half_box.size.x <= 0.0:
		rec["fatal"] = "no second point of the plate on the screen"
		return rec
	var strip_l := half_box.position.x + half_box.size.x * 0.25
	var strip_r := half_box.end.x - half_box.size.x * 0.25
	_map.set_plate_extra_rects([
		Rect2(view.position, Vector2(strip_l - view.position.x, view.size.y)),
		Rect2(Vector2(strip_r, view.position.y), Vector2(view.end.x - strip_r, view.size.y))])
	await _wait(3)
	var stands: Vector2 = _map.sea_mark_screen_point(key)
	rec["stands"] = [stands.x, stands.y]
	rec["drawn"] = stands.x >= 0.0
	if rec["drawn"]:
		var box := _plate_global_box(key, stands)
		var left_panel := Rect2(view.position, Vector2(strip_l - view.position.x, view.size.y))
		var right_panel := Rect2(Vector2(strip_r, view.position.y), Vector2(view.end.x - strip_r, view.size.y))
		rec["off_view"] = not view.intersects(box)
		rec["touches_panel"] = (box.intersects(left_panel) or box.intersects(right_panel))
	var half_at: Vector2 = xform * (ats[int(rec["half_point"])] as Vector2)
	rec["hover_at_half"] = str(layer.sea_mark_at(half_at))
	var far: Vector2 = layer._plate_world(entry, Transform2D(0.0, Vector2(100000, 100000)) * xform)
	rec["far_at_first"] = far == (ats[0] as Vector2)
	_map.set_plate_extra_rects([])
	await _wait(3)
	return rec


func _apart() -> Dictionary:
	"""I (FUN5-20): at the widest view, in the sea mode, no strait's mark or
	name covers another's — at 1600 x 900, zoomed out, the Sound's name
	covered the Belt's mark (the two stand some sixty pixels apart there).
	`meet_where_they_stand`: the pairs that WOULD meet, drawn at their
	straits — the case this pins, there at this view."""
	var rec := {}
	_map.set_map_fill_mode("sea")
	_map._set_camera_zoom_level(_map.min_zoom)
	await _wait(8)
	var layer = _map.order_layer
	var xform: Transform2D = layer._projection()
	var r: float = float(layer._strait_r()) + 3.0
	var marks: Array = []
	var names: Array = []
	var natural: Array = []
	var labels: Array = []
	var texts: Array = []
	for s in layer._straits:
		var c: Vector2 = xform * layer._strait_world(s, xform)
		# FUN5-32: the drawn text — the name and, under it, open or closed and why
		var label: String = layer._strait_text(s)
		texts.append(label)
		labels.append(str(s.get("label", "")))
		marks.append(Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0))
		names.append(layer._strait_label_box(s, xform, c))
		var n: Vector2 = xform * (s["at"] as Vector2)
		natural.append([Rect2(n - Vector2(r, r), Vector2(r, r) * 2.0), layer._strait_name_box(n, label)])
	# FUN5-36: no strait's mark or label meets a sea's plate
	var plate_overlaps: Array = []
	var plates: Array = layer._plate_boxes(xform)
	rec["plates"] = plates.size()
	for i in range(marks.size()):
		for pb in plates:
			if (marks[i] as Rect2).intersects(pb as Rect2) or (names[i] as Rect2).intersects(pb as Rect2):
				plate_overlaps.append(labels[i])
	rec["plate_overlaps"] = plate_overlaps
	var hidden_wide: Array = []
	for s in layer._straits:
		if layer._strait_label_hidden(s, xform):
			hidden_wide.append(str(s.get("label", "")))
	rec["hidden"] = hidden_wide
	var overlaps: Array = []
	var meet: Array = []
	for i in range(marks.size()):
		for j in range(i + 1, marks.size()):
			var mine: Array = [marks[i], names[i]]
			var theirs: Array = [marks[j], names[j]]
			var hit := false
			for a in mine:
				for b in theirs:
					if (a as Rect2).size.x > 0.0 and (b as Rect2).size.x > 0.0 \
							and (a as Rect2).intersects(b as Rect2):
						hit = true
			if hit:
				overlaps.append(labels[i] + " / " + labels[j])
			var would := false
			for a in natural[i]:
				for b in natural[j]:
					if (a as Rect2).size.x > 0.0 and (b as Rect2).size.x > 0.0 \
							and (a as Rect2).intersects(b as Rect2):
						would = true
			if would:
				meet.append(labels[i] + " / " + labels[j])
	rec["overlaps"] = overlaps
	rec["meet_where_they_stand"] = meet
	rec["texts"] = texts
	# FUN5-34: no strait's mark or label under a panel (the war list, the
	# desk card, the command window, the top bar) — and the ones whose own
	# spot would put them there, the case this pins at this view
	var panels: Array = layer._local_ui_rects()
	var under_panel: Array = []
	var would_be_under: Array = []
	for i in range(marks.size()):
		for p in panels:
			if (marks[i] as Rect2).intersects(p as Rect2) or (names[i] as Rect2).intersects(p as Rect2):
				under_panel.append(labels[i])
				break
		for p in panels:
			if (natural[i][0] as Rect2).intersects(p as Rect2) or (natural[i][1] as Rect2).intersects(p as Rect2):
				would_be_under.append(labels[i])
				break
	rec["panels"] = panels.size()
	rec["under_panel"] = under_panel
	rec["would_be_under_panel"] = would_be_under
	rec["zoom"] = float(_map._zoom_level)
	return rec


func _apart_crowded() -> Dictionary:
	"""N (FUN5-36): the panels where the press at 1600 x 900 found them (the
	war list at the lower right, the desk card and its strip at the top, the
	map's controls at the foot; as shares of the map, at both setups), the
	widest view, the sea mode: every plate is drawn, and no strait's mark or
	name meets a plate or a panel. The press found the Bosphorus's name over
	the Black Sea's plate, and the Mediterranean's plate over Massena's name
	(a strait's name had taken its place)."""
	var rec := {}
	var layer = _map.order_layer
	_map.set_map_fill_mode("sea")
	_map._set_camera_zoom_level(_map.min_zoom)
	await _wait(4)
	var w: float = layer.size.x
	var h: float = layer.size.y
	var shares: Array = [
		Rect2(0.733 * w, 0.753 * h, 0.262 * w, 0.234 * h),   # the war list
		Rect2(0.006 * w, 0.055 * h, 0.300 * w, 0.056 * h),   # the desk card
		Rect2(0.311 * w, 0.055 * h, 0.162 * w, 0.056 * h),   # its strip
		Rect2(0.373 * w, 0.920 * h, 0.252 * w, 0.070 * h),   # the map's controls
	]
	var glob: Array = []
	for local in shares:
		glob.append(layer.get_global_transform() * (local as Rect2))
	_map.set_ui_avoid_rects(glob)
	await _wait(6)
	var xform: Transform2D = layer._projection()
	var panels: Array = layer._local_ui_rects()
	var plates: Array = layer._plate_boxes(xform)
	rec["panels"] = panels.size()
	rec["plates"] = plates.size()
	var r: float = float(layer._strait_r()) + 3.0
	var on_plate: Array = []
	var on_panel: Array = []
	var pushed: Array = []
	var hidden_names: Array = []
	for s in layer._straits:
		var c: Vector2 = xform * layer._strait_world(s, xform)
		var boxes: Array = [Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0), layer._strait_label_box(s, xform, c)]
		var name := str(s.get("label", ""))
		for b in boxes:
			for pb in plates:
				if (b as Rect2).intersects(pb as Rect2) and not on_plate.has(name):
					on_plate.append(name)
			for pn in panels:
				if (b as Rect2).intersects(pn as Rect2) and not on_panel.has(name):
					on_panel.append(name)
		if float(layer._strait_push_of(s, xform)) > 0.0:
			pushed.append(name)
		if layer._strait_label_hidden(s, xform):
			hidden_names.append(name)
	rec["strait_on_plate"] = on_plate
	rec["hidden"] = hidden_names
	rec["strait_on_panel"] = on_panel
	rec["pushed"] = pushed
	var plate_on_panel: Array = []
	for i in range(plates.size()):
		for pn in panels:
			if (plates[i] as Rect2).intersects(pn as Rect2):
				plate_on_panel.append(i)
	rec["plate_on_panel"] = plate_on_panel
	_map.set_ui_avoid_rects([])
	await _wait(4)
	return rec


func _label_sweep() -> Dictionary:
	"""O (FUN5-36): the sea mode at four zooms and nine places, the panels away
	and where the press found them (`_crowded_panels`): in every view every
	plate is drawn, and no strait's mark or name meets a plate. `pushed` and
	`stepped` count the views where a name stood off its mark and where a
	mark stood off its strait; `on_panel`, a mark or name a panel covers."""
	var rec := {}
	var layer = _map.order_layer
	_map.set_map_fill_mode("sea")
	var crowded: Array = _crowded_panels(layer)
	var views := 0
	var on_plate: Array = []
	var missing: Array = []
	var pushed := 0
	var stepped := 0
	var on_panel := 0
	var hidden: Array = []
	var on_strait: Array = []
	var b: Rect2 = _map.world_bounds
	for zf in [1.0, 1.25, 1.6, 2.0]:
		for fx in [0.25, 0.5, 0.75]:
			for fy in [0.3, 0.5, 0.7]:
				for set_name in ["none", "crowded"]:
					_map.set_ui_avoid_rects(crowded if set_name == "crowded" else [])
					_map._set_camera_zoom_level(_map.min_zoom * float(zf))
					_map._set_camera_position(b.position + Vector2(b.size.x * float(fx), b.size.y * float(fy)))
					await _wait(3)
					views += 1
					var xform: Transform2D = layer._projection()
					var plates: Array = layer._plate_boxes(xform)
					if plates.size() < layer._sea_plates.size():
						missing.append("%s z%s (%s,%s)" % [set_name, zf, fx, fy])
					var panels: Array = layer._local_ui_rects()
					var r: float = float(layer._strait_r()) + 3.0
					# no strait's name stands on another strait's mark on its strait
					for s in layer._straits:
						var sc: Vector2 = xform * layer._strait_world(s, xform)
						var sb: Rect2 = layer._strait_label_box(s, xform, sc)
						if sb.size.x <= 0.0:
							continue
						for o in layer._straits:
							if o == s:
								continue
							var oc: Vector2 = xform * (o["at"] as Vector2)
							if sb.intersects(Rect2(oc - Vector2(r, r), Vector2(r, r) * 2.0)):
								on_strait.append("%s on %s: %s z%s (%s,%s)" % [str(s.get("label", "")),
									str(o.get("label", "")), set_name, zf, fx, fy])
					for s in layer._straits:
						var w: Vector2 = layer._strait_world(s, xform)
						var c: Vector2 = xform * w
						var boxes: Array = [Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0),
							layer._strait_label_box(s, xform, c)]
						if float(layer._strait_push_of(s, xform)) > 0.0:
							pushed += 1
						# a name hidden in the open: its mark on the screen, no panel on it
						var in_open: bool = Rect2(Vector2.ZERO, layer.size).encloses(boxes[0] as Rect2)
						for pn in panels:
							if (boxes[0] as Rect2).intersects(pn as Rect2):
								in_open = false
						if in_open and layer._strait_label_hidden(s, xform):
							hidden.append("%s: %s z%s (%s,%s)" % [str(s.get("label", "")), set_name, zf, fx, fy])
						if w.distance_to(s["at"] as Vector2) > 0.01:
							stepped += 1
						var hit := false
						var under := false
						for bx in boxes:
							for pb in plates:
								if (bx as Rect2).intersects(pb as Rect2):
									hit = true
							for pn in panels:
								if (bx as Rect2).intersects(pn as Rect2):
									under = true
						if hit:
							on_plate.append("%s: %s z%s (%s,%s)" % [str(s.get("label", "")), set_name, zf, fx, fy])
						if under:
							on_panel += 1
	_map.set_ui_avoid_rects([])
	_map._set_camera_zoom_level(_map.min_zoom)
	await _wait(3)
	rec["views"] = views
	rec["hidden"] = hidden
	rec["on_strait"] = on_strait
	rec["on_plate"] = on_plate
	rec["missing_plates"] = missing
	rec["pushed"] = pushed
	rec["stepped"] = stepped
	rec["on_panel"] = on_panel
	return rec


func _crowded_panels(layer) -> Array:
	"""The panels where the press at 1600 x 900 found them, as shares of the
	map (the war list at the lower right, the desk card and its strip at the
	top, the map's controls at the foot), in GLOBAL px."""
	var w: float = layer.size.x
	var h: float = layer.size.y
	var shares: Array = [
		Rect2(0.733 * w, 0.753 * h, 0.262 * w, 0.234 * h),
		Rect2(0.006 * w, 0.055 * h, 0.300 * w, 0.056 * h),
		Rect2(0.311 * w, 0.055 * h, 0.162 * w, 0.056 * h),
		Rect2(0.373 * w, 0.920 * h, 0.252 * w, 0.070 * h),
	]
	var glob: Array = []
	for local in shares:
		glob.append(layer.get_global_transform() * (local as Rect2))
	return glob


func _plate_pieces(key: String) -> Dictionary:
	"""J (FUN5-21): a piece under a plate moves the plate to another of its
	points, clear of the piece; the piece gone, it is back — with the desk
	card put away at 1600 x 900 the Baltic's plate stood over a fleet's "10"
	and a marshal's name, then over Russia's "18"."""
	var rec := {"key": key}
	_map.set_map_fill_mode("sea")
	_map.focus_on_map_point(_world_point(key))
	await _wait(6)
	var layer = _map.order_layer
	var entry := {}
	for e in layer._sea_plates:
		if "p" + str(int(e.get("index", -1))) == key:
			entry = e
	var ats: Array = entry.get("ats", [])
	if ats.size() < 2:
		rec["fatal"] = "the plate has no second point"
		return rec
	var xform: Transform2D = layer._projection()
	var before: Vector2 = _map.sea_mark_screen_point(key)
	rec["before"] = [before.x, before.y]
	rec["before_drawn"] = before.x >= 0.0 and Rect2(layer.global_position, layer.size).has_point(before)
	var before_world: Vector2 = xform.affine_inverse() * (before - layer.global_position)
	var fake_world := Rect2(before_world - Vector2(12, 12), Vector2(24, 24))
	var fake := {"marshal": {"name": "FUN5-21 probe", "nation": "Britain"}, "rect": fake_world}
	_map.marshal_hitboxes.append(fake)
	_map.piece_layout_version += 1
	layer.queue_redraw()
	await _wait(3)
	var after: Vector2 = _map.sea_mark_screen_point(key)
	var fa: Vector2 = xform * fake_world.position + layer.global_position
	var fb: Vector2 = xform * fake_world.end + layer.global_position
	var fake_screen := Rect2(fa, fb - fa).abs()
	rec["after"] = [after.x, after.y]
	rec["moved"] = after.x >= 0.0 and after.distance_to(before) >= 0.5
	rec["clear_of_piece"] = after.x >= 0.0 and not _plate_global_box(key, after).intersects(fake_screen)
	_map.marshal_hitboxes.erase(fake)
	_map.piece_layout_version += 1
	layer.queue_redraw()
	await _wait(3)
	var back: Vector2 = _map.sea_mark_screen_point(key)
	rec["back"] = back.distance_to(before) < 0.5
	# every point covers a piece: pieces over the whole map but a hole a
	# little smaller than the plate's box where it stood clear just now —
	# every other point is wholly covered, that one at its rim only: the
	# plate stands where it covers the least
	if bool(rec["moved"]):
		var inv: Transform2D = xform.affine_inverse()
		var b: Rect2 = _plate_global_box(key, after)
		b.position -= layer.global_position
		var hole := b.grow(-minf(b.size.x, b.size.y) * 0.15)
		var h0: Vector2 = inv * hole.position
		var h1: Vector2 = inv * hole.end
		var lo := Vector2(-100000, -100000)
		var hi := Vector2(100000, 100000)
		var bands: Array = [
			Rect2(lo, Vector2(hi.x - lo.x, h0.y - lo.y)),
			Rect2(Vector2(lo.x, h1.y), Vector2(hi.x - lo.x, hi.y - h1.y)),
			Rect2(Vector2(lo.x, h0.y), Vector2(h0.x - lo.x, h1.y - h0.y)),
			Rect2(Vector2(h1.x, h0.y), Vector2(hi.x - h1.x, h1.y - h0.y))]
		var fakes: Array = []
		for band in bands:
			fakes.append({"marshal": {"name": "FUN5-21 probe", "nation": "Britain"}, "rect": band})
		_map.marshal_hitboxes.append_array(fakes)
		_map.piece_layout_version += 1
		layer.queue_redraw()
		await _wait(3)
		var least: Vector2 = _map.sea_mark_screen_point(key)
		rec["least"] = [least.x, least.y]
		rec["least_at_after"] = least.distance_to(after) < 0.5
		for f in fakes:
			_map.marshal_hitboxes.erase(f)
		_map.piece_layout_version += 1
		layer.queue_redraw()
		await _wait(3)
	# a fleet's count is a piece the plates and marks stand clear of
	var origin: Vector2 = (_map.world_bounds as Rect2).position
	var sails := 0
	var seen := 0
	for item in _map._sail_items.values():
		var node = item["nodes"][0]
		if node == null or not is_instance_valid(node):
			continue
		sails += 1
		var at_world: Vector2 = (item["base"][0] as Vector2) + origin
		var minimum: Vector2 = node.get_combined_minimum_size()
		var size := Vector2(maxf(node.size.x, minimum.x), maxf(node.size.y, minimum.y))
		var a: Vector2 = xform * at_world
		var b: Vector2 = xform * (at_world + size)
		var box := Rect2(a, b - a).abs()
		for r in layer._piece_rects_near(xform, box.get_center(), 2.0):
			if (r as Rect2).is_equal_approx(box):
				seen += 1
				break
	rec["sails"] = sails
	rec["sails_seen"] = seen
	return rec


func _under_panel() -> Dictionary:
	"""K — FUN5-22: the hover box never stands under a HUD panel (the press
	found the Bosphorus's box under the war list at 1600x900, its reason and
	its "Click" cut off). A panel laid where the box would usually stand: the
	box stands clear of it, whole on the screen and off the cursor; the panel
	lifted, it is back. Then the rule itself: every corner of the cursor
	covered and room below — the box slides out from under."""
	var rec := {}
	_map.set_ui_avoid_rects([])
	await _wait(3)
	var hov := await _hover("s0")
	rec["drawn"] = bool(hov.get("drawn", false)) and (hov.get("lines", []) as Array).size() > 0
	if not bool(rec["drawn"]):
		return rec
	var layer = _map.tooltip_layer
	var mouse: Vector2 = layer._mouse_position
	var size: Vector2 = layer._measure_tooltip(layer._lines, layer._width)
	var usual: Vector2 = layer._clamp_tooltip_pos(mouse + Vector2(15, 15), size)
	var g: Vector2 = layer.global_position
	var panel := Rect2(g + usual + Vector2(4, 4), size)
	rec["panel"] = [panel.position.x, panel.position.y, panel.size.x, panel.size.y]
	_map.set_ui_avoid_rects([panel])
	await _wait(3)
	var at: Vector2 = layer._clamp_tooltip_pos(mouse + Vector2(15, 15), size)
	var box := Rect2(g + at, size)
	rec["box"] = [box.position.x, box.position.y, box.size.x, box.size.y]
	rec["under_panel"] = box.intersects(panel)
	rec["on_cursor"] = box.has_point(g + mouse)
	rec["on_screen"] = Rect2(Vector2.ZERO, layer.get_viewport_rect().size).encloses(box)
	_map.set_ui_avoid_rects([])
	await _wait(3)
	var back: Vector2 = layer._clamp_tooltip_pos(mouse + Vector2(15, 15), size)
	rec["back"] = back.distance_to(usual) < 0.5
	# the rule itself, every corner covered: a panel right of the cursor and
	# a band left of it as tall as both left corners
	var view := Vector2(1600, 900)
	var bx := Vector2(400, 200)
	var m := Vector2(800, 450)
	var right := Rect2(Vector2(m.x + 5.0, 0.0), Vector2(view.x - m.x - 5.0, view.y))
	var band := Rect2(Vector2(0.0, m.y - 25.0 - bx.y), Vector2(m.x - 5.0, 2.0 * bx.y + 50.0))
	var spot: Vector2 = MapTooltipLayer.clear_of(Vector2(m.x + 15.0, m.y + 15.0), bx, m, view,
		40.0, 0.0, Rect2(), [right, band])
	var r := Rect2(spot, bx)
	rec["slid"] = [spot.x, spot.y]
	rec["slid_clear"] = not r.intersects(right) and not r.intersects(band) and not r.has_point(m)
	rec["slid_on_screen"] = Rect2(Vector2(0.0, 40.0), Vector2(view.x, view.y - 44.0)).encloses(r)
	return rec


func _strait_under_panel() -> Dictionary:
	"""L — FUN5-34: in the sea map a strait's mark and its two-line label
	stand clear of a HUD panel, as the seas' plates do (FUN5-16). The press at
	1600 x 900 found the war list over the second line of the Bosphorus's and
	the Dardanelles' labels. A panel laid from the middle of the Bosphorus's
	label to the screen's corner, as the war list stands: every strait's
	mark and label stand clear of it, the Bosphorus near its strait; the
	panel lifted, the Bosphorus stands where it stood."""
	var rec := {}
	_map.set_ui_avoid_rects([])
	_map.set_map_fill_mode("sea")
	_map._set_camera_zoom_level(_map.min_zoom)
	await _wait(8)
	var layer = _map.order_layer
	var xform: Transform2D = layer._projection()
	var entry := {}
	for s in layer._straits:
		if str(s.get("label", "")) == "The Bosphorus":
			entry = s
	if entry.is_empty():
		rec["error"] = "no Bosphorus"
		return rec
	var r: float = float(layer._strait_r()) + 3.0
	var c0: Vector2 = xform * layer._strait_world(entry, xform)
	var side0: String = layer._strait_side_of(entry, xform)
	var push0: float = layer._strait_push_of(entry, xform)
	var nb: Rect2 = layer._strait_label_box(entry, xform, c0)
	rec["side_before"] = side0
	rec["push_before"] = push0
	var local := Rect2(nb.get_center(), layer.size)
	var panel: Rect2 = layer.get_global_transform() * local
	_map.set_ui_avoid_rects([panel])
	await _wait(4)
	var seen: Rect2 = (layer._local_ui_rects()[0] as Rect2) if not layer._local_ui_rects().is_empty() else Rect2()
	rec["panel_seen"] = seen.size.x > 0.0
	rec["natural_under"] = nb.intersects(seen)
	xform = layer._projection()
	var under: Array = []
	for s in layer._straits:
		var c: Vector2 = xform * layer._strait_world(s, xform)
		var mark := Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0)
		var name_box: Rect2 = layer._strait_label_box(s, xform, c)
		if mark.intersects(seen) or name_box.intersects(seen):
			under.append(str(s.get("label", "")))
		if s == entry:
			rec["moved"] = snappedf(c.distance_to(c0), 0.1)
			rec["step"] = 2.0 * r + 2.0
			rec["side"] = layer._strait_side_of(s, xform)
			rec["push"] = layer._strait_push_of(s, xform)
	rec["under"] = under
	_map.set_ui_avoid_rects([])
	await _wait(4)
	xform = layer._projection()
	rec["back"] = (xform * layer._strait_world(entry, xform)).distance_to(c0) < 0.5 \
		and layer._strait_side_of(entry, xform) == side0 \
		and is_equal_approx(layer._strait_push_of(entry, xform), push0)
	return rec


func _cover(mode: String) -> Dictionary:
	"""G (FUN5-17): Murat stands in Constantinople, on the Bosphorus — the
	strait's mark stands beside his piece, not on it; the man under the
	cursor is the man, and the mark's hover is the strait's."""
	var rec := {"mode": mode}
	_map.set_map_fill_mode(mode)
	var md: Dictionary = (_spec.get("game_state", {}).get("map_data", {}) as Dictionary).duplicate(true)
	var moved := {}
	for region in md.keys():
		var row = md[region]
		if not (row is Dictionary):
			continue
		var keep: Array = []
		for m in row.get("marshals", []):
			if m is Dictionary and str(m.get("name", "")) == "Murat" and moved.is_empty():
				moved = m
			else:
				keep.append(m)
		row["marshals"] = keep
	if moved.is_empty():
		rec["fatal"] = "no Murat on the board"
		return rec
	moved["location"] = "Constantinople"
	var cons: Dictionary = md.get("Constantinople", {})
	cons["marshals"] = (cons.get("marshals", []) as Array) + [moved]
	# as the press found it: the city ours, its garrison's tag under him
	cons["controller"] = "France"
	cons["visibility_status"] = "full"
	cons["garrison_strength"] = 12000
	cons["fogged_forces"] = []
	md["Constantinople"] = cons
	_map.update_all_regions(md)
	var key := ""
	var straits: Array = _map.naval_overlay.get("straits", [])
	for i in range(straits.size()):
		if str(straits[i].get("name", "")).to_lower().contains("bosphorus"):
			key = "s%d" % i
	rec["key"] = key
	_map.focus_on_map_point(_world_point(key))
	await _wait(8)
	var mark: Vector2 = _map.sea_mark_screen_point(key)
	rec["mark"] = [mark.x, mark.y]
	var natural: Vector2 = _map.screen_point_of_world(_world_point(key))
	rec["moved_px"] = mark.distance_to(natural)
	var box := Rect2()
	for hb in _map.marshal_hitboxes:
		if hb["marshal"] is Dictionary and str(hb["marshal"].get("name", "")) == "Murat":
			var r: Rect2 = hb["rect"]
			var a: Vector2 = _map.screen_point_of_world(r.position)
			var b: Vector2 = _map.screen_point_of_world(r.end)
			box = Rect2(a, b - a).abs()
	rec["box"] = [box.position.x, box.position.y, box.size.x, box.size.y]
	var radius: float = float(_map.order_layer._strait_r()) + 3.0
	var ring := Rect2(mark - Vector2(radius, radius), Vector2(radius, radius) * 2.0)
	# did the mark, where it would stand, cover him? (the case this pins)
	rec["covered_at_strait"] = box.intersects(Rect2(natural - Vector2(radius, radius),
		Vector2(radius, radius) * 2.0))
	rec["clear"] = box.size.x > 0.0 and not box.intersects(ring)
	# ...and no name, tag or chip as it is drawn (after the names' layout)
	var covers: Array = []
	for item in _map._furniture_items:
		for node in item.get("nodes", []):
			var wr: Rect2 = _map._label_hit_rect(node)
			if wr.size.x <= 0.0:
				continue
			var a2: Vector2 = _map.screen_point_of_world(wr.position)
			var b2: Vector2 = _map.screen_point_of_world(wr.end)
			if Rect2(a2, b2 - a2).abs().intersects(ring):
				var words := str(node.get("text")) if node.get("text") != null else ""
				covers.append(str(item.get("kind", "")) + ":" + words)
	rec["covers"] = covers
	var piece := box.get_center()
	_push_motion(piece + Vector2(1, 0))
	_push_motion(piece)
	for _i in range(300):
		await process_frame
		if str(_map.hovered_marshal.get("name", "")) == "Murat":
			break
	rec["piece_hover"] = str(_map.hovered_marshal.get("name", ""))
	rec["piece_key"] = str(_map._tooltip_hover_key())
	_push_motion(mark + Vector2(1, 0))
	_push_motion(mark)
	for _i in range(300):
		await process_frame
		if str(_map._tooltip_hover_key()) == "w:" + key:
			break
	rec["mark_key"] = str(_map._tooltip_hover_key())
	_map.update_all_regions(_spec.get("game_state", {}).get("map_data", {}))
	await _wait(6)
	return rec


func _bosphorus_key() -> String:
	var straits: Array = _map.naval_overlay.get("straits", [])
	for i in range(straits.size()):
		if str(straits[i].get("name", "")).to_lower().contains("bosphorus"):
			return "s%d" % i
	return ""


func _settled_layout() -> void:
	# the label layer lays the names and chips out once the zoom has settled
	for _i in range(600):
		await process_frame
		if _map.is_zoom_settled() and bool(_map.map_label_layer.furniture_report().get("fresh", false)):
			break
	await _wait(4)


func _marks_clear(mode: String) -> Dictionary:
	"""J (FUN5-28, FUN5-29, FUN5-30): the press at the player's setup read
	"7k" for Constantinople's "17k" (the Bosphorus's mark on the chip),
	"M⊛T" for Murat (the Ottoman envoy's turn mark on his name), and "The
	Bosphorus" over "OTTOMAN EMPIRE" (the boxes the names dodge were the
	view's before the whole sheet). Its crowding, then a zoom in and back to
	the whole sheet: `stale` — the label layer holds other boxes than the
	marks' as they stand; `under` / `names_under` — a name, chip or place
	name drawn under a mark."""
	var rec := {"mode": mode}
	_map.set_map_fill_mode(mode)
	var md: Dictionary = (_spec.get("game_state", {}).get("map_data", {}) as Dictionary).duplicate(true)
	var moved := {}
	for region in md.keys():
		var row = md[region]
		if not (row is Dictionary):
			continue
		var keep: Array = []
		for m in row.get("marshals", []):
			if m is Dictionary and str(m.get("name", "")) == "Murat" and moved.is_empty():
				moved = m
			else:
				keep.append(m)
		row["marshals"] = keep
	if moved.is_empty() or not md.has("Rumelia") or not md.has("Constantinople"):
		rec["fatal"] = "no Murat, Rumelia or Constantinople on the board"
		return rec
	moved["location"] = "Rumelia"
	var rum: Dictionary = md["Rumelia"]
	rum["marshals"] = (rum.get("marshals", []) as Array) + [moved]
	var cons: Dictionary = md["Constantinople"]
	cons["visibility_status"] = "full"
	cons["garrison_strength"] = 17000
	md["Rumelia"] = rum
	md["Constantinople"] = cons
	_map.update_all_regions(md)
	# the marks' boxes sent at a view close in on the city, then the whole
	# sheet, where the pieces crowd the straits and the marks move — as the
	# press had it, no turn's marks yet (their own re-seat sends the boxes
	# again on every rebuild of the pieces)
	_map.set_turn_marks([])
	_map.fit_europe()
	await _settled_layout()
	_map.focus_on_map_point(_world_point(_bosphorus_key()))
	_map._set_camera_zoom_level(float(_map._zoom_level) * 3.0)
	await _settled_layout()
	_map._refresh_sea_marks()
	await _wait(6)
	var close_boxes: Array = _map.order_layer.mark_boxes()
	_map.fit_europe()
	await _settled_layout()
	var labels = _map.map_label_layer
	var sheet_boxes: Array = _map.order_layer.mark_boxes()
	# the case is exercised: a mark stands elsewhere at the whole sheet
	rec["marks_moved"] = close_boxes != sheet_boxes
	rec["stale"] = labels._mark_boxes != sheet_boxes
	# ...then the Ottoman envoy's mark on the city (FUN5-29)
	_map.set_turn_marks([{"region": "Constantinople", "kind": "envoy", "tone": "info"}])
	await _settled_layout()
	var boxes: Array = _map.order_layer.mark_boxes()
	rec["stale_with_the_envoy"] = labels._mark_boxes != boxes
	var xform: Transform2D = labels._projection()["xform"]
	var marks: Array = []
	for box in boxes:
		var at: Vector2 = xform * (box["at"] as Vector2)
		var r: Rect2 = box["rect"]
		marks.append(Rect2(at + r.position, r.size))
	rec["marks"] = marks.size()
	var under: Array = []
	for item in labels._furniture:
		var nodes: Array = item.get("nodes", [])
		if not labels._item_alive(nodes):
			continue
		var seen := false
		for n in nodes:
			if (n as CanvasItem).is_visible_in_tree():
				seen = true
		if not seen:
			continue
		var pr: Rect2 = labels._project_rect(xform, labels._item_world_rect(nodes))
		for m in marks:
			if pr.intersects(m):
				under.append("%s:%s" % [str(item.get("kind", "")), labels._item_text(nodes)])
				break
	rec["under"] = under
	var names_under: Array = []
	for d in labels.drawn_label_rects():
		for m in marks:
			if (d["rect"] as Rect2).intersects(m):
				names_under.append(str(d.get("text", "")))
				break
	rec["names_under"] = names_under
	var rep: Dictionary = labels.furniture_report()
	rec["hidden"] = rep.get("hidden", [])
	rec["fresh"] = bool(rep.get("fresh", false))
	_map.set_turn_marks([])
	_map.update_all_regions(_spec.get("game_state", {}).get("map_data", {}))
	await _wait(6)
	return rec


func _hover_voyage(a: String, b: String) -> Dictionary:
	"""A voyage's dashed line, hovered by a real mouse motion over its open
	water (land wins a hover, so a point on a province would read the
	province): the hover's key and the tooltip's lines."""
	var rec := {"a": a, "b": b, "drawn": false}
	var seg: Dictionary = {}
	for s in _map._sea_segments:
		if (str(s["a"]) == a and str(s["b"]) == b) or (str(s["a"]) == b and str(s["b"]) == a):
			seg = s
			break
	if seg.is_empty():
		return rec
	var start: Vector2 = seg["start"]
	var end: Vector2 = seg["end"]
	var water := Vector2(-1, -1)
	for k in range(1, 40):
		# from the middle outward: 0.5, 0.5 + 1/80, 0.5 - 1/80, ...
		var t := 0.5 + (float((k + 1) / 2) / 80.0) * (1.0 if k % 2 == 0 else -1.0)
		var p := start.lerp(end, t)
		if str(_map._lookup_region_from_color_map(p)) == "":
			water = p
			break
	if water.x < 0:
		return rec
	rec["world"] = [water.x, water.y]
	_map.focus_on_map_point(water)
	await _wait(3)
	var at: Vector2 = _map.screen_point_of_world(water)
	rec["screen"] = [at.x, at.y]
	rec["drawn"] = true
	_push_motion(at + Vector2(1, 0))
	_push_motion(at)
	for _i in range(600):
		await process_frame
		if _tooltip_texts().size() > 0 and str(_map._tooltip_hover_key()).begins_with("l:"):
			break
	rec["hover_key"] = str(_map._tooltip_hover_key())
	rec["lines"] = _tooltip_texts()
	rec["fit"] = _fit()
	return rec


func _fleet_centre(nation: String) -> Vector2:
	for h in _map.fleet_hitboxes:
		if str((h["fleet"] as Dictionary).get("nation", "")) == nation:
			return (h["rect"] as Rect2).get_center()
	return Vector2(-1, -1)


func _hover_fleet(nation: String) -> Dictionary:
	"""FUN5-37/38: a fleet's piece, hovered by a real mouse motion — the
	hover's key and the tooltip's lines as drawn (its fighting strength, the
	seas it counts in, an ally's four-fifths, what a blockade costs)."""
	var rec := {"nation": nation, "drawn": false}
	var centre := _fleet_centre(nation)
	if centre.x < 0:
		return rec
	_map.focus_on_map_point(centre)
	await _wait(3)
	centre = _fleet_centre(nation)   # the pieces are laid out again with the view
	var at: Vector2 = _map.screen_point_of_world(centre)
	rec["screen"] = [at.x, at.y]
	rec["drawn"] = true
	_push_motion(at + Vector2(1, 0))
	_push_motion(at)
	for _i in range(600):
		await process_frame
		if _tooltip_texts().size() > 0 and str(_map._tooltip_hover_key()) == "s:" + nation:
			break
	rec["hover_key"] = str(_map._tooltip_hover_key())
	rec["lines"] = _tooltip_texts()
	rec["fit"] = _fit()
	return rec


func _run() -> void:
	await _wait(3)
	var gs: Dictionary = _spec.get("game_state", {})
	_map.set_region_topology(_spec.get("topology", {}))
	_map.update_all_regions(gs.get("map_data", {}))
	_map.update_naval_overlay(gs.get("naval_overlay", {}))
	if _map.has_method("update_court_fear"):
		_map.update_court_fear(gs.get("court_fear", {}), int(gs.get("fear_line", 50)),
			gs.get("fear_house", []))
	_map.map_mode_changed.connect(func(m): _modes_said.append(str(m)))
	_map.sea_link_clicked.connect(func(a, b): _crossings_pressed.append([str(a), str(b)]))
	await _wait(40)
	if _map.order_layer == null:
		_fatal = "the map built no order layer"
		_finish()
		return
	_out["start_mode"] = str(_map._map_fill_mode)
	_out["layer_start"] = _layer_report()
	# A — the M key: the cycle walks to the sea
	var cycle: Array = [str(_map._map_fill_mode)]
	for _k in range(_map.MAP_FILL_MODE_ORDER.size()):
		cycle.append(str(_map.cycle_map_fill_mode()))
		await _wait(3)
		if cycle[-1] == "sea":
			break
	_out["cycle"] = cycle
	_out["sea_available"] = bool(_map.map_fill_mode_available("sea"))
	await _wait(6)
	_out["layer_sea"] = _layer_report()
	# B — every strait and every sea, hovered
	var straits: Array = []
	for i in range((_map.naval_overlay.get("straits", []) as Array).size()):
		straits.append(await _hover("s%d" % i))
	_out["straits"] = straits
	var seas: Array = []
	for i in range((_map.naval_overlay.get("seas", []) as Array).size()):
		seas.append(await _hover("p%d" % i))
	_out["seas"] = seas
	# E — a voyage hovered (FUN5-14): the Channel, closed while Britain holds
	# the Atlantic
	_out["voyage"] = await _hover_voyage("London", "Normandy")
	# E2 — two fleets hovered (FUN5-37/38): ours, blockaded, and an ally's
	_out["fleets"] = {"France": await _hover_fleet("France"), "Spain": await _hover_fleet("Spain")}
	# F — a panel over the Atlantic's plate (FUN5-16)
	_out["dodge"] = await _dodge("p0")
	# H — no point wholly clear: the plate stays at its own (FUN5-18)
	_out["half"] = await _half("p0")
	# G — Murat on the Bosphorus, in the sea map and the political (FUN5-17)
	_out["cover_sea"] = await _cover("sea")
	_out["cover_political"] = await _cover("political")
	# J — the press's crowding at the whole sheet (FUN5-28, FUN5-29, FUN5-30)
	_out["marks_clear_sea"] = await _marks_clear("sea")
	_out["marks_clear_political"] = await _marks_clear("political")
	_out["plate_pieces"] = await _plate_pieces("p0")
	_out["apart"] = await _apart()
	_out["apart_crowded"] = await _apart_crowded()
	_out["label_sweep"] = await _label_sweep()
	_out["under_panel"] = await _under_panel()
	# L — a strait's mark and label clear of a panel (FUN5-34)
	_out["strait_under_panel"] = await _strait_under_panel()
	# C — the political mode: the mark stands; a press shows the sea map; a
	# press in the sea map opens the crossing
	_map.set_map_fill_mode("political")
	await _wait(6)
	_out["layer_political"] = _layer_report()
	var said_before := _modes_said.size()
	var press := await _hover("s0")
	_out["press_hover"] = press
	if bool(press.get("drawn", false)):
		var at := Vector2(float(press["screen"][0]), float(press["screen"][1]))
		_push_left(at, true)
		_push_left(at, false)
		await _wait(6)
		_out["after_first_press"] = str(_map._map_fill_mode)
		_out["said_on_press"] = _modes_said.slice(said_before)
		var again := await _hover("s0")
		at = Vector2(float(again["screen"][0]), float(again["screen"][1]))
		_push_left(at, true)
		_push_left(at, false)
		await _wait(6)
		_out["crossings_pressed"] = _crossings_pressed.duplicate(true)
		_out["after_second_press"] = str(_map._map_fill_mode)
	# D — a world without the sea rows
	said_before = _modes_said.size()
	_map.update_naval_overlay(_spec.get("old_overlay", {}))
	await _wait(6)
	_out["old_mode"] = str(_map._map_fill_mode)
	_out["old_said"] = _modes_said.slice(said_before)
	_out["old_layer"] = _layer_report()
	var old_cycle: Array = [str(_map._map_fill_mode)]
	for _k in range(_map.MAP_FILL_MODE_ORDER.size() + 1):
		old_cycle.append(str(_map.cycle_map_fill_mode()))
		await _wait(2)
	_out["old_cycle"] = old_cycle
	_finish()


func _finish():
	if _done:
		return
	_done = true
	_out["done"] = _fatal == ""
	_out["fatal"] = _fatal
	var f := FileAccess.open(_out_path, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(_out))
		f.close()
	quit(0)
