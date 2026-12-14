extends Control

# Row CC, CC-3 "Select, click, Enter" (Pre-Deploy S13c part 2, October 2026):
# the map's ORDER layer — what a selected corps would do, drawn over the map.
#
#   * the RING at the selected piece's feet (one per corps of a CC-5 group);
#   * the GHOST ROAD — the quote's own road, from his feet through every
#     province of it to its end, a pip where he stands at each turn's end,
#     the head an arrow, and the badge ("3 turns · 2 AP") beside it.
#
# CC-5 "The war table" (Pre-Deploy S13c part 3, October 2026) adds a second
# pass beneath them: the ORDER ARROWS — every standing order of ours, a
# dashed line along the road it has still to walk (the backend's
# `tactical_state.order_road`) with its clock on a badge: a march or a
# pursuit ends in an arrowhead, a hold in an anchor, a support or a follow on
# the friend's feet. A click on one is the owner's (`arrow_at`).
#
# SCREEN space, like the label layer (`map_label_layer.gd`): WORLD anchors
# are re-projected through the map camera on every draw, so the line and the
# badge stay crisp and the same width at every zoom, and the layer redraws
# whenever the projection moves (a pan, a zoom, Home). It owns no rule — the
# road, the turns and the price are the backend's, handed in by the renderer
# (`map_renderer_base.gd`, `GET /march_reach`, `GET /march_quotes`, the board).

const RING_COLOR := Color(1.0, 0.86, 0.42, 0.95)
const RING_SHADOW := Color(0.08, 0.06, 0.04, 0.75)
const GHOST_SHADOW := Color(0.08, 0.06, 0.04, 0.62)
const GHOST_COLORS := {
	"march": Color(1.0, 0.92, 0.66, 0.95),
	"move": Color(1.0, 0.96, 0.80, 0.98),      # row PW: the plain move, he arrives now
	"march_attack": Color(0.98, 0.52, 0.36, 0.95),
	"attack": Color(0.98, 0.42, 0.32, 0.95),
	"support": Color(0.62, 0.86, 1.0, 0.95),
	"follow": Color(0.62, 0.86, 1.0, 0.95),
	"refused": Color(0.86, 0.36, 0.32, 0.9),
	"drag": Color(1.0, 0.92, 0.66, 0.75),
}
const GHOST_WIDTH := 3.5
const GHOST_DASH := 10.0
const BADGE_FONT_PX := 14
const BADGE_PAD := Vector2(7, 4)
const BADGE_BG := Color(0.09, 0.08, 0.07, 0.88)

# CC-5: the standing orders' arrows — quieter than the ghost (a lighter line,
# a smaller badge), so a selection's road always reads first.
const ARROW_COLORS := {
	"march": Color(0.96, 0.84, 0.52, 0.88),
	"pursue": Color(0.95, 0.52, 0.38, 0.88),
	"hold": Color(0.74, 0.82, 0.92, 0.92),
	"support": Color(0.60, 0.84, 1.0, 0.88),
	"follow": Color(0.60, 0.84, 1.0, 0.88),
	"halted": Color(1.0, 0.64, 0.24, 0.95),
}
const ARROW_WIDTH := 2.5
const ARROW_DASH := 7.0
const ARROW_HOVER_WIDTH := 4.0
const ARROW_BADGE_PX := 12
const ARROW_DIM := 0.32          # the arrows step back while a corps is selected
const ARROW_HIT_PX := 7.0        # a click within this of the line is the arrow's

# The owning renderer — source of the camera projection.
var _renderer = null
# The rings: [{"at": WORLD feet, "r": WORLD radius}] — one for a selection,
# one a member for a group.
var _rings: Array = []
# Row PW: the piece of ours under the cursor ({} for none) — {"at", "r"}.
var _hover_ring: Dictionary = {}
const HOVER_RING_COLOR := Color(1.0, 0.95, 0.78, 0.85)
# The ghost: WORLD points (his feet first), its kind, the badge, and which
# points are a turn's end (indexes into the points).
var _ghost_world: Array = []
var _ghost_kind := ""
var _ghost_label := ""
var _ghost_pips: Array = []
# A drag's free end, in this layer's LOCAL space (the cursor) — used when the
# cursor stands where no road is quoted.
var _ghost_cursor_local := Vector2.ZERO
var _ghost_to_cursor := false
# Row FUN, FUN-1 (November 25, 2026): the road kept, dimmed, while the next one
# is read (never a blank between two targets that both have roads); and a tag
# with no road — "Select Davout", "Let Soult go", a refusal's reason — at a
# WORLD point (a piece's feet) or a LOCAL one (the cursor).
const GHOST_FADE := 0.35
var _ghost_faded := false
var _tag_text := ""
var _tag_point := Vector2.ZERO
var _tag_world := false
var _drawn_xform := Transform2D()
# CC-5: [{"marshal", "kind", "points" (WORLD, his feet first), "anchor",
# "label", "halted"}] — every standing order of ours.
var _arrows: Array = []
var _arrow_focus := ""           # the selected corps: his arrow stays bright
var _arrow_dimmed := false
var _arrow_hover := ""


func setup(renderer) -> void:
	_renderer = renderer


func set_ring(feet_world: Vector2, radius_world: float) -> void:
	_rings = [{"at": feet_world, "r": radius_world}]
	queue_redraw()


func set_rings(rings: Array) -> void:
	"""CC-5: a ring at every member's feet — [{"at", "r"}] in WORLD space."""
	_rings = rings.duplicate()
	queue_redraw()


func clear_ring() -> void:
	_rings = []
	queue_redraw()


func set_hover_ring(feet_world: Vector2, radius_world: float) -> void:
	"""Row PW (the first playtest: "its hard to click genral pieces"): a quiet
	ring at the feet of the piece of ours under the cursor — the one a click
	would pick — so the eye sees the target before the hand commits."""
	var ring := {"at": feet_world, "r": radius_world}
	if _hover_ring == ring:
		return
	_hover_ring = ring
	queue_redraw()


func clear_hover_ring() -> void:
	if _hover_ring.is_empty():
		return
	_hover_ring = {}
	queue_redraw()


func set_ghost(points_world: Array, kind: String, label: String, pips: Array = []) -> void:
	"""The road to draw: WORLD points from his feet to the road's end."""
	_ghost_world = points_world.duplicate()
	_ghost_kind = kind
	_ghost_label = label
	_ghost_pips = pips.duplicate()
	_ghost_to_cursor = false
	_ghost_faded = false   # row FUN, FUN-1: a road set is the live one
	queue_redraw()


func set_ghost_to_cursor(from_world: Vector2, cursor_local: Vector2) -> void:
	"""A drag over ground no road is quoted to: a plain line to the cursor."""
	_ghost_world = [from_world]
	_ghost_kind = "drag"
	_ghost_label = ""
	_ghost_pips = []
	_ghost_cursor_local = cursor_local
	_ghost_to_cursor = true
	_ghost_faded = false
	queue_redraw()


func ghost_badge_rect() -> Rect2:
	"""Row PW: where the ghost road's tag stands, in this layer's LOCAL space
	(empty with no tag) — the hover box stands clear of it, so the order's
	price and consequence are never covered by a second box."""
	if _renderer == null or _renderer.map_viewport == null \
			or _ghost_label == "" or _ghost_world.is_empty() or _ghost_faded:
		return Rect2()   # (the review, lane A: a faded road wears no badge — no box to keep clear)
	var xform := _projection()
	var pts := PackedVector2Array()
	for p in _ghost_world:
		pts.append(xform * (p as Vector2))
	if _ghost_to_cursor:
		pts.append(_ghost_cursor_local)
	if pts.size() < 2:
		return Rect2()
	# Row FUN, FUN-1: the tag's ONE side (`_ghost_west`), as `_draw` reads it.
	return _badge_rect(pts[pts.size() - 1], _ghost_label, _ghost_west(pts[pts.size() - 1], _ghost_label),
		BADGE_FONT_PX)


func clear_ghost() -> void:
	_ghost_world = []
	_ghost_kind = ""
	_ghost_label = ""
	_ghost_pips = []
	_ghost_to_cursor = false
	_ghost_faded = false
	queue_redraw()


func set_arrows(arrows: Array) -> void:
	"""CC-5: every standing order of ours to draw (the renderer builds them
	from the board on every refresh)."""
	_arrows = arrows.duplicate(true)
	if _arrow_hover != "" and not _arrows.any(func(a): return str(a.get("marshal", "")) == _arrow_hover):
		_arrow_hover = ""
	queue_redraw()


func set_arrow_focus(marshal: String, dimmed: bool) -> void:
	"""While a corps (or a group) is selected the arrows step back — all but
	the selected man's own, which shows what a new order would replace."""
	_arrow_focus = marshal
	_arrow_dimmed = dimmed
	queue_redraw()


func set_arrow_hover(marshal: String) -> void:
	if marshal == _arrow_hover:
		return
	_arrow_hover = marshal
	queue_redraw()


func arrow_hovered() -> String:
	return _arrow_hover


func screen_rect() -> Rect2:
	"""The rings and the ghost road's bounding box in this layer's LOCAL
	space (empty with neither) — the confirm card stands clear of it."""
	if _renderer == null or _renderer.map_viewport == null:
		return Rect2()
	var xform := _projection()
	var points: Array = []
	for ring in _rings:
		points.append(xform * (ring["at"] as Vector2))
	for p in _ghost_world:
		points.append(xform * (p as Vector2))
	if _ghost_to_cursor:
		points.append(_ghost_cursor_local)
	if points.is_empty():
		return Rect2()
	var box := Rect2(points[0], Vector2.ZERO)
	for p in points:
		box = box.expand(p)
	# The badge stands above the road's head, to either side.
	return box.grow_individual(140.0, 48.0, 140.0, 24.0)


func arrow_rect(marshal: String) -> Rect2:
	"""CC-5: one arrow's box in LOCAL space, its badge included (empty when
	he has none) — the arrow card stands clear of it."""
	for geo in _arrow_geometry():
		if str(geo["marshal"]) != marshal:
			continue
		var pts: PackedVector2Array = geo["pts"]
		var box := Rect2(pts[0], Vector2.ZERO) if pts.size() > 0 else Rect2()
		for p in pts:
			box = box.expand(p)
		return box.merge(geo["badge"]).grow(12.0)
	return Rect2()


func arrow_at(local_point: Vector2) -> String:
	"""CC-5: the corps whose arrow is under `local_point` — its badge, its
	head or anchor, or within `ARROW_HIT_PX` of its line — "" for none. The
	topmost (last drawn) wins."""
	var geometry := _arrow_geometry()
	for i in range(geometry.size() - 1, -1, -1):
		var geo: Dictionary = geometry[i]
		if (geo["badge"] as Rect2).grow(2.0).has_point(local_point):
			return str(geo["marshal"])
		var pts: PackedVector2Array = geo["pts"]
		if pts.is_empty():
			continue
		if pts[pts.size() - 1].distance_to(local_point) <= 11.0:
			return str(geo["marshal"])
		for k in range(pts.size() - 1):
			var near := Geometry2D.get_closest_point_to_segment(local_point, pts[k], pts[k + 1])
			if near.distance_to(local_point) <= ARROW_HIT_PX:
				return str(geo["marshal"])
	return ""


func report() -> Dictionary:
	"""What the layer holds — read by the capture harness."""
	return {
		"ring": not _rings.is_empty(),
		"rings": _rings.size(),
		"ghost_points": _ghost_world.size() + (1 if _ghost_to_cursor else 0),
		"ghost_kind": _ghost_kind,
		"ghost_label": _ghost_label,
		"ghost_faded": _ghost_faded,   # row FUN, FUN-1
		"tag": _tag_text,              # row FUN, FUN-1: the tag with no road
		"badge_west": _report_badge_west(),   # row FUN, FUN-1: the tag's one side
		"pips": _ghost_pips.size(),
		"arrows": arrows_report(),
		"arrow_hover": _arrow_hover,
		"arrows_dimmed": _arrow_dimmed,
		"goals": _goals.size(),          # row IC, directives: the war goals' gold rings
		"dangers": _dangers.size(),      # row IC: the provinces marked as in danger
		"turn_marks": _turn_marks.size(),   # row FUN, FUN-4: the turn told on the map
		"straits": _straits.size(),         # row FUN, FUN-5: the straits' marks
		"sea_plates": _sea_plates.size() if _sea_mode else 0,   # ... and the seas' plates (sea mode)
		"sea_mode": _sea_mode,
	}


func _report_badge_west() -> bool:
	"""Row FUN, FUN-1: whether the ghost's tag stands west of its head now
	(read by the probe — it should only where the east would leave the layer)."""
	if _renderer == null or _renderer.map_viewport == null or _ghost_label == "" \
			or _ghost_world.size() < 1:
		return false
	var head: Vector2 = _projection() * (_ghost_world[_ghost_world.size() - 1] as Vector2)
	return _ghost_west(head, _ghost_label)


func arrows_report() -> Array:
	var out: Array = []
	for a in _arrows:
		out.append({
			"marshal": str(a.get("marshal", "")),
			"kind": str(a.get("kind", "")),
			"points": (a.get("points", []) as Array).size(),
			"anchor": bool(a.get("anchor", false)),
			"label": str(a.get("label", "")),
			"halted": bool(a.get("halted", false)),
		})
	return out


func _projection() -> Transform2D:
	# The label layer's projection: canvas_transform maps world -> PHYSICAL
	# viewport px (UI-2 Part 2), this layer draws in LOGICAL px.
	var xform: Transform2D = _renderer.map_viewport.canvas_transform
	var vp_scale: float = 1.0
	if _renderer.has_method("_viewport_pixel_scale"):
		vp_scale = _renderer._viewport_pixel_scale()
	if not is_equal_approx(vp_scale, 1.0):
		xform = xform.scaled(Vector2(1.0 / vp_scale, 1.0 / vp_scale))
	return xform


# Row PW "Plain Words" (the first playtest: "it seemd liek things randfomly
# flipped back to enemy control"): the provinces that changed hands while the
# turn turned pulse on the map when the report is put away — what changed is
# seen where it changed. WORLD points; FLASH_SECONDS, then gone. With Reduce
# Motion on the rings stand still for the same time.
const FLASH_SECONDS := 3.5
const FLASH_COLOR := Color(1.0, 0.86, 0.42, 1.0)
var _flashes: Array = []
var _flash_from_msec := 0


func set_flashes(points_world: Array) -> void:
	_flashes = points_world.duplicate()
	_flash_from_msec = Time.get_ticks_msec()
	queue_redraw()


func flash_count() -> int:
	return _flashes.size()


# Row IC "the desk" (November 19, 2026): a province of ours that an enemy we
# can see could walk into next turn because nothing holds it (the backend's
# `desk.danger`, `threats.in_danger`). A standing mark, not a pulse: a red
# warning triangle with its "!" — a SHAPE as well as a colour — above the
# province's seat, for as long as the danger stands. WORLD points.
const DANGER_COLOR := Color(0.93, 0.36, 0.28, 0.98)
const DANGER_INK := Color(0.99, 0.95, 0.88, 1.0)
const DANGER_LIFT := 30.0        # px above the province's seat (clear of the pieces)
const DANGER_HALF := 11.0        # half the triangle's base
var _dangers: Array = []
var _danger_names: Array = []    # the province each mark stands for, in the points' order
# Row FUN, FUN-4 (December 8, 2026) — the user at play: "some items have ! in
# front of them"; the sign stood before a bare name, said nowhere on the map. Its
# plate says it in words beside the name (golden rule 11): "Rhineland in danger".
const DANGER_WORDS := " in danger"


func set_dangers(points_world: Array, names: Array = []) -> void:
	"""The provinces in danger, as WORLD points (the renderer resolves the
	names); [] clears every mark. `names` are the provinces' own, in the same
	order — lever L3 of the blind reading (reader 2: "Rhineland is named in
	the list, but the red triangle on the map has no name"): the mark wears
	the name the list and the card say."""
	if points_world == _dangers and names == _danger_names:
		return
	_dangers = points_world.duplicate()
	_danger_names = names.duplicate()
	queue_redraw()


func danger_count() -> int:
	return _dangers.size()


func danger_names() -> Array:
	"""The names the marks wear now (read by the driven tests)."""
	return _danger_names.duplicate()


func danger_plates() -> Array:
	"""What each mark's plate says, in the points' order (read by the driven tests)."""
	var out: Array = []
	for i in range(_dangers.size()):
		out.append(_danger_plate(i))
	return out


func _danger_plate(i: int) -> String:
	"""The words on mark `i`'s plate: its province's name and what the sign means."""
	var name_said: String = str(_danger_names[i]) if i < _danger_names.size() else ""
	return (name_said + DANGER_WORDS) if name_said != "" else ""


func danger_mark_boxes() -> Array:
	"""Each mark's box for the map's names to dodge (seen in the real client:
	the "Rhineland" plate stood over the name HESSE): [{at: the WORLD point,
	rect: the triangle and its name plate in px FROM the projected point}] —
	a fixed size on screen, whatever the zoom (`map_label_layer.set_mark_boxes`)."""
	var out: Array = []
	var font: Font = ThemeDB.fallback_font
	for i in range(_dangers.size()):
		var label: String = _danger_plate(i)
		var plate := Vector2.ZERO
		if font != null and label != "":
			plate = font.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, BADGE_FONT_PX) + BADGE_PAD * 2.0
			plate.x += 5.0
		var half_h: float = maxf(DANGER_HALF + 3.0, plate.y * 0.5)
		out.append({"at": _dangers[i], "rect": Rect2(-DANGER_HALF - 3.0, -DANGER_LIFT - half_h,
				DANGER_HALF * 2.0 + 6.0 + plate.x, half_h * 2.0)})
	return out


func _draw_dangers(xform: Transform2D) -> void:
	for i in range(_dangers.size()):
		var c: Vector2 = xform * (_dangers[i] as Vector2) + Vector2(0, -DANGER_LIFT)
		var tip := c + Vector2(0, -DANGER_HALF)
		var left := c + Vector2(-DANGER_HALF, DANGER_HALF * 0.8)
		var right := c + Vector2(DANGER_HALF, DANGER_HALF * 0.8)
		var grow := 3.0
		draw_colored_polygon(PackedVector2Array([tip + Vector2(0, -grow), left + Vector2(-grow, grow * 0.7),
			right + Vector2(grow, grow * 0.7)]), RING_SHADOW)
		draw_colored_polygon(PackedVector2Array([tip, left, right]), Utils.cv(DANGER_COLOR))
		# the "!" — a stem and a dot
		draw_line(c + Vector2(0, -5.0), c + Vector2(0, 2.5), DANGER_INK, 2.4, true)
		draw_circle(c + Vector2(0, 6.0), 1.5, DANGER_INK)
		# its province's name and what the sign means, on a small plate beside the mark
		# (the badge's own face)
		var label: String = _danger_plate(i)
		if label != "":
			var font: Font = ThemeDB.fallback_font
			if font != null:
				var text_size := font.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, BADGE_FONT_PX)
				var box := Rect2(c + Vector2(DANGER_HALF + 5.0, -text_size.y * 0.5 - BADGE_PAD.y),
						text_size + BADGE_PAD * 2.0)
				_draw_badge_in(box, label, Utils.cv(DANGER_COLOR), BADGE_FONT_PX, BADGE_BG, false)


# Row IC, directives (November 19, 2026): the war goal's gold ring. A province
# the player named as a war's goal (the backend's `desk.goals`) wears a gilt
# ring on its seat and a small name plate BELOW it — below, so a danger
# triangle and its plate (which stand above the province) are never hidden
# when both mark one province. Screen-fixed size. WORLD points.
const GOAL_COLOR := Color(0.96, 0.80, 0.36, 1.0)
const GOAL_SHADOW := Color(0.08, 0.06, 0.04, 0.78)
const GOAL_RX := 18.0            # the ring's half width, px
const GOAL_RY := 11.0            # its half height, px
const GOAL_PLATE_GAP := 4.0      # px between the ring's foot and the plate
var _goals: Array = []
var _goal_names: Array = []      # each ring's label, in the points' order


func set_goals(points_world: Array, labels: Array) -> void:
	"""The war goals' provinces as WORLD points (the renderer resolves the
	names), with each ring's label in the same order; empty arrays clear."""
	if points_world == _goals and labels == _goal_names:
		return
	_goals = points_world.duplicate()
	_goal_names = labels.duplicate()
	queue_redraw()


func goal_count() -> int:
	return _goals.size()


func goal_names() -> Array:
	"""The labels the rings wear now (read by the driven tests)."""
	return _goal_names.duplicate()


func _goal_plate_size(label: String) -> Vector2:
	var font: Font = ThemeDB.fallback_font
	if font == null or label == "":
		return Vector2.ZERO
	return font.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, BADGE_FONT_PX) + BADGE_PAD * 2.0


func goal_mark_boxes() -> Array:
	"""Each ring's box for the map's names to dodge: [{at: the WORLD point,
	rect: the ring and its plate in px FROM the projected point}]."""
	var out: Array = []
	for i in range(_goals.size()):
		var label: String = str(_goal_names[i]) if i < _goal_names.size() else ""
		var plate := _goal_plate_size(label)
		var half_w: float = maxf(GOAL_RX + 3.0, plate.x * 0.5)
		var bottom: float = GOAL_RY + 3.0
		if plate != Vector2.ZERO:
			bottom = GOAL_RY + GOAL_PLATE_GAP + plate.y
		out.append({"at": _goals[i], "rect": Rect2(-half_w, -GOAL_RY - 3.0,
				half_w * 2.0, bottom + GOAL_RY + 3.0)})
	return out


# Row FUN, FUN-4 "the turn diet" (December 8, 2026): the turn told on the map.
# The marks of the turn that just turned — a battle of his corps, a province
# that changed hands, a court that turned against him — and an envoy waiting
# at his court's capital, each a small roundel with its glyph, standing until
# the next End Turn (the backend's `turn_marks`). They sit up and to the LEFT
# of the province's seat — the danger triangle stands above it with its name
# plate to the right, the goal ring on it — and a second mark of one province
# stands beside the first. Screen-fixed size, WORLD points; the renderer
# resolves the names and asks `turn_mark_at` for the hover and the press.
const TURN_MARK_R := 11.0        # the roundel's radius, px
const TURN_MARK_DX := 26.0       # px left of the seat, the first mark's centre
const TURN_MARK_LIFT := 22.0     # px above the seat
const TURN_MARK_STEP := 26.0     # px between two marks of one province
const TURN_MARK_GLYPH := 14.0    # the glyph's side, px
const TURN_MARK_TONES := {
	"good": Color(0.52, 0.84, 0.50, 1.0),
	"bad": Color(0.93, 0.40, 0.32, 1.0),
	"warn": Color(0.96, 0.72, 0.30, 1.0),
	"info": Color(0.96, 0.84, 0.52, 1.0),
}
var _turn_marks: Array = []      # [{at: WORLD point, slot: int, glyph: String, tone: String, index: int}]
var _turn_mark_hover := -1       # the hovered entry's `index`, -1 for none
var _glyph_textures := {}        # glyph name -> Texture2D


func set_turn_marks(entries: Array) -> void:
	"""The marks as the renderer resolved them (a name the sheet does not carry
	is already skipped); [] clears every one."""
	if entries == _turn_marks:
		return
	_turn_marks = entries.duplicate(true)
	_turn_mark_hover = -1
	queue_redraw()


func turn_mark_count() -> int:
	return _turn_marks.size()


func turn_mark_tone(tone: String) -> Color:
	"""A mark's rim colour (the hover box's border wears the same)."""
	return Utils.cv(TURN_MARK_TONES.get(tone, TURN_MARK_TONES["info"]))


func set_turn_mark_hover(index: int) -> void:
	"""The mark under the cursor wears a thicker rim (-1 for none)."""
	if index == _turn_mark_hover:
		return
	_turn_mark_hover = index
	queue_redraw()


func _turn_mark_offset(entry: Dictionary) -> Vector2:
	return turn_mark_slot_offset(int(entry.get("slot", 0)))


func turn_mark_slot_offset(slot: int) -> Vector2:
	"""Where a province's `slot`-th mark stands, in px from its seat."""
	return Vector2(-TURN_MARK_DX - float(slot) * TURN_MARK_STEP, -TURN_MARK_LIFT)


func turn_mark_at(local_point: Vector2) -> int:
	"""The `index` of the mark under `local_point` (this layer's px), -1 for
	none. The last drawn wins."""
	if _renderer == null or _renderer.map_viewport == null:
		return -1
	var xform := _projection()
	for i in range(_turn_marks.size() - 1, -1, -1):
		var entry: Dictionary = _turn_marks[i]
		var c: Vector2 = xform * (entry["at"] as Vector2) + _turn_mark_offset(entry)
		if c.distance_to(local_point) <= TURN_MARK_R + 3.0:
			return int(entry.get("index", -1))
	return -1


func turn_mark_boxes() -> Array:
	"""Each mark's box for the map's names to dodge: [{at, rect}] as above."""
	var out: Array = []
	for entry in _turn_marks:
		var off := _turn_mark_offset(entry)
		var r := TURN_MARK_R + 3.0
		out.append({"at": entry["at"], "rect": Rect2(off.x - r, off.y - r, r * 2.0, r * 2.0)})
	return out


func _glyph_texture(glyph: String) -> Texture2D:
	if not _glyph_textures.has(glyph):
		var tex = load(Utils.glyph(glyph)) if ResourceLoader.exists(Utils.glyph(glyph)) else null
		_glyph_textures[glyph] = tex
	return _glyph_textures[glyph]


func _draw_turn_marks(xform: Transform2D) -> void:
	for entry in _turn_marks:
		var c: Vector2 = xform * (entry["at"] as Vector2) + _turn_mark_offset(entry)
		var tone: Color = Utils.cv(TURN_MARK_TONES.get(str(entry.get("tone", "info")), TURN_MARK_TONES["info"]))
		var hovered: bool = int(entry.get("index", -1)) == _turn_mark_hover
		var r := TURN_MARK_R + (2.0 if hovered else 0.0)
		draw_circle(c + Vector2(1.0, 1.5), r + 2.0, RING_SHADOW)
		draw_circle(c, r, BADGE_BG)
		draw_arc(c, r, 0.0, TAU, 28, tone, 3.0 if hovered else 2.0, true)
		var tex := _glyph_texture(str(entry.get("glyph", "turn")))
		if tex != null:
			var side := TURN_MARK_GLYPH + (2.0 if hovered else 0.0)
			draw_texture_rect(tex, Rect2(c - Vector2(side, side) * 0.5, Vector2(side, side)), false, tone)


func mark_boxes() -> Array:
	"""Every standing mark's box (the dangers', the goals' and the turn's
	marks, and row FUN, FUN-5: the straits' and the seas') — ONE list for the
	label layer."""
	return danger_mark_boxes() + goal_mark_boxes() + turn_mark_boxes() + sea_mark_boxes()


# Row FUN, FUN-5 "the sea made plain" (December 12, 2026): the straits and the
# seas. A strait wears a small mark on its narrows in every map mode — two
# shores and the road between them, its ring green while our armies may cross
# and red while an enemy fleet holds its sea; the road is then cut, so the mark
# reads without its colour. In the sea mode (M) the mark grows and wears its
# name, and each sea carries a plate: its name and who holds it against us.
# Screen-fixed sizes, WORLD points (the registry's); the renderer resolves them
# and asks `sea_mark_at` for the hover and the press.
const STRAIT_R := 10.0           # the mark's radius, px
const STRAIT_R_SEA := 14.0       # ... in the sea mode
const STRAIT_TONES := {
	"open": Color(0.52, 0.84, 0.50, 1.0),
	"closed": Color(0.93, 0.40, 0.32, 1.0),
}
const STRAIT_SHORE := Color(0.86, 0.80, 0.64, 1.0)
const STRAIT_NAME_PX := 12
const SEA_PLATE_PX := 14
const SEA_PLATE_BG := Color(0.06, 0.10, 0.16, 0.88)
const SEA_PLATE_RIM := Color(0.62, 0.74, 0.90, 0.95)
var _straits: Array = []         # [{at: WORLD point, label: String, open: bool, index: int}]
var _sea_plates: Array = []      # [{at: WORLD point, ats: [WORLD points], text: String, closed: bool, index: int}]
var _sea_mode := false
var _sea_hover := ""             # "s<index>" a strait, "p<index>" a sea's plate, "" none
# Row FUN, FUN-5 (FUN5-16): GLOBAL rects of the UI panels (the command window,
# the desk's card, the map controls, the war list...) — the renderer passes on
# what main.gd pushes for the map's names. A sea's plate stands at the first of
# its points (`ats`, ranked, each on its own water) whose box is on screen and
# clear of them and of the straits' marks; when none is clear, the least
# covered. The press found the Atlantic's plate half under the desk card at
# the player's setup, and under the command window at 1600 x 900.
var _ui_avoid_global: Array = []


func set_sea_marks(straits: Array, plates: Array, sea_mode: bool) -> void:
	"""The straits (every mode) and the seas' plates (drawn in the sea mode
	only), as the renderer resolved them; [] clears them."""
	if straits == _straits and plates == _sea_plates and sea_mode == _sea_mode:
		return
	_straits = straits.duplicate(true)
	_sea_plates = plates.duplicate(true)
	_sea_mode = sea_mode
	_sea_hover = ""
	_sea_marks_version += 1   # FUN5-17: where the marks stand is read again
	queue_redraw()


func set_ui_avoid_rects(global_rects: Array) -> void:
	"""The UI panels' GLOBAL rects a sea's plate must stand clear of (FUN5-16)."""
	if global_rects == _ui_avoid_global:
		return
	_ui_avoid_global = global_rects.duplicate()
	queue_redraw()


func _local_ui_rects() -> Array:
	var out: Array = []
	var inv := get_global_transform().affine_inverse()
	for rect in _ui_avoid_global:
		# FUN5-68 (the review of December 12): a hidden panel's empty rect is
		# no panel — the tooltip layer's own filter (`_local_panels`).
		if rect is Rect2 and (rect as Rect2).has_area():
			var a: Vector2 = inv * (rect as Rect2).position
			var b: Vector2 = inv * (rect as Rect2).end
			out.append(Rect2(a, b - a).abs())
	return out


const STRAIT_STEP_DIRS := [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1),
	Vector2(0.7071, 0.7071), Vector2(-0.7071, 0.7071), Vector2(0.7071, -0.7071), Vector2(-0.7071, -0.7071)]


var _sea_marks_version := 0
var _strait_spots := {}          # strait index -> WORLD point where its mark stands
var _strait_spots_key: Array = []
var _plate_spots := {}           # plate index -> WORLD point where it stands (FUN5-21)
var _plate_spots_key: Array = []


func _piece_rects_near(xform: Transform2D, c: Vector2, reach: float) -> Array:
	"""Row FUN, FUN-5 (FUN5-17): the boxes of the pieces on the map — a
	marshal's figure, a fleet's, and every piece's name, tag and chip — a
	fleet's count too (FUN5-21: the counts live apart, in `_sail_items`, and
	the Baltic's plate stood over Russia's "18") — where it is first placed
	(the names' later nudges clear the place names, which clear these marks:
	read where they settle, the two would chase) — within `reach` px of `c`,
	in this layer's px."""
	var out: Array = []
	if _renderer == null:
		return out
	var near := Rect2(c - Vector2(reach, reach), Vector2(reach, reach) * 2.0)
	var items: Array = []
	var furniture = _renderer.get("_furniture_items")
	if furniture is Array:
		items.append_array(furniture)
	var sails = _renderer.get("_sail_items")
	if sails is Dictionary:
		items.append_array(sails.values())
	var origin: Vector2 = (_renderer.get("world_bounds") as Rect2).position
	if not items.is_empty():
		for item in items:
			if not (item is Dictionary):
				continue
			var nodes: Array = item.get("nodes", [])
			var bases: Array = item.get("base", [])
			for j in range(mini(nodes.size(), bases.size())):
				var node = nodes[j]
				if node == null or not is_instance_valid(node) or not (node is Control):
					continue
				var at_world: Vector2 = (bases[j] as Vector2) + origin
				if (xform * at_world).distance_to(c) > reach + 400.0:
					continue
				var ctl: Control = node
				var minimum := ctl.get_combined_minimum_size()
				var r := Rect2(at_world, Vector2(maxf(ctl.size.x, minimum.x), maxf(ctl.size.y, minimum.y)))
				var a: Vector2 = xform * r.position
				var b: Vector2 = xform * r.end
				var box := Rect2(a, b - a).abs()
				if box.intersects(near):
					out.append(box)
	for list_name in ["marshal_hitboxes", "fleet_hitboxes"]:
		var rows = _renderer.get(list_name)
		if not (rows is Array):
			continue
		for hb in rows:
			if not (hb is Dictionary) or not (hb.get("rect", null) is Rect2):
				continue
			var r: Rect2 = hb["rect"]
			var a: Vector2 = xform * r.position
			var b: Vector2 = xform * r.end
			var box := Rect2(a, b - a).abs()
			if box.intersects(near):
				out.append(box)
	return out


# Row FUN, FUN-5 (FUN5-34): the sides a strait's label may stand on, in turn.
# Below first (as every label stood before); then above, right and left —
# FUN5-32 gave each label a second line, and at 1600 x 900 the war list then
# covered the Bosphorus's and the Dardanelles' second lines. The mark stays on
# its strait; its words step round it.
# FUN5-36: then the four corners — the sweep of views found the Bosphorus
# at 1600 x 900 with a fleet over its mark's head, the Dardanelles' mark
# under its feet and a panel at its right: its mark stepped off the strait.
const STRAIT_LABEL_SIDES := ["below", "above", "right", "left",
	"below-right", "below-left", "above-right", "above-left"]
# Row FUN, FUN-5 (FUN5-36): how far a strait's name may stand off its mark
# (px), nearest first; off it, a line joins the two. At 1600 x 900 the
# Bosphorus's mark had stepped off its strait into the Black Sea, its name
# over the Black Sea's plate: the name moves before the mark does.
const STRAIT_LABEL_PUSHES := [0.0, 14.0, 28.0, 42.0, 56.0]


func _strait_label_spot(c: Vector2, label: String, pieces: Array, pushes: Array = [0.0]) -> Dictionary:
	"""Where the label of the mark at `c` stands: the first side, nearest
	first (`pushes`, px off the mark), whose label stands clear of every box
	in `pieces` and inside this layer — {side, push}; {} when the mark itself
	meets a box, or no place is clear. Outside the sea mode a mark wears no
	label: below, whenever the mark is clear."""
	var r := _strait_r() + 3.0
	var mark := Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0)
	if not _box_clear(mark, pieces):
		return {}
	if not _sea_mode:
		return {"side": "below", "push": 0.0}
	var view := Rect2(Vector2.ZERO, size)
	for push in pushes:
		for side in STRAIT_LABEL_SIDES:
			var name_box := _strait_name_box(c, label, side, float(push))
			if name_box.size.x <= 0.0:
				return {"side": "below", "push": 0.0}
			if size.x > 0.0 and not view.encloses(name_box):
				continue
			if _box_clear(name_box, pieces):
				return {"side": side, "push": float(push)}
	return {}


var _spots_held := false   # FUN5-67: the spots stood still through a moving view


func _view_moving() -> bool:
	"""A pan held, or a zoom still easing."""
	if _renderer == null:
		return false
	if bool(_renderer.get("is_panning")):
		return true
	return _renderer.has_method("is_zoom_settled") and not _renderer.is_zoom_settled()


func _spots_key(xform: Transform2D, held: Array) -> Array:
	"""Row FUN, FUN-5 (FUN5-67, the review of December 12): the key the
	straits' marks and the seas' plates are placed under. Keyed on the view,
	a pan searched every mark's and plate's spots again sixty times a second;
	while the view moves (a pan, an easing zoom) the spots read last stand —
	they are WORLD points, so they move with the map — and once it settles
	they are read again (`_process` redraws then). A new board, mode or
	panel still reads them at once."""
	var view := xform
	if _view_moving() and held.size() > 1 and held[1] is Transform2D:
		view = held[1] as Transform2D
		_spots_held = _spots_held or view != xform
	return [int(_renderer.get("piece_layout_version")) if _renderer != null else 0,
		view, _sea_mode, _sea_marks_version, _ui_avoid_global, size, get_global_transform()]


func _strait_world(entry: Dictionary, xform: Transform2D) -> Vector2:
	"""Where a strait's mark stands (WORLD): at its strait — or, where a piece
	stands there, the nearest point beside it clear of every piece, on the
	water first. Row FUN, FUN-5 (FUN5-17): the mark is drawn over the map, so
	it took the click; at 1600 x 900 the Bosphorus's mark covered Murat in
	Constantinople and a click on him opened THE ADMIRALTY. Read once per
	board, view and mode — the drawing, the hover and the names all ask."""
	var key: Array = _spots_key(xform, _strait_spots_key)
	if key != _strait_spots_key:
		_strait_spots = {}
		_strait_spots_key = key
	var idx := int(entry.get("index", -1))
	if not _strait_spots.has(idx):
		_strait_spots[idx] = _strait_spot(entry, xform)
	return (_strait_spots[idx] as Dictionary)["w"] as Vector2


func _strait_side_of(entry: Dictionary, xform: Transform2D) -> String:
	"""Which side of its mark the strait's label stands on (FUN5-34)."""
	_strait_world(entry, xform)
	var spot = _strait_spots.get(int(entry.get("index", -1)), {})
	return str((spot as Dictionary).get("side", "below")) if spot is Dictionary else "below"


func _strait_push_of(entry: Dictionary, xform: Transform2D) -> float:
	"""How far the strait's label stands off its mark, px (FUN5-36)."""
	_strait_world(entry, xform)
	var spot = _strait_spots.get(int(entry.get("index", -1)), {})
	return float((spot as Dictionary).get("push", 0.0)) if spot is Dictionary else 0.0


func _strait_label_box(entry: Dictionary, xform: Transform2D, c: Vector2) -> Rect2:
	"""The strait's label as it is drawn round its mark at `c` (this layer's
	px): its side and how far out — ONE box for the drawing, the plates, the
	straits after it and the map's names; an empty box at `c` while it is
	not drawn (FUN5-36)."""
	if _strait_label_hidden(entry, xform):
		return Rect2(c, Vector2.ZERO)
	return _strait_name_box(c, _strait_text(entry), _strait_side_of(entry, xform),
		_strait_push_of(entry, xform))


func _strait_label_hidden(entry: Dictionary, xform: Transform2D) -> bool:
	"""The strait's name has no room at this view and is not drawn (FUN5-36)."""
	_strait_world(entry, xform)
	var spot = _strait_spots.get(int(entry.get("index", -1)), {})
	return bool((spot as Dictionary).get("hidden", false)) if spot is Dictionary else false


func _strait_leader(c: Vector2, box: Rect2, side: String) -> PackedVector2Array:
	"""The line from the mark at `c` to its label `box` standing off it
	(FUN5-36): from the mark's rim to the label's near edge."""
	var r := _strait_r()
	var k := r * 0.7071
	match side:
		"below-right":
			return PackedVector2Array([c + Vector2(k, k), box.position])
		"below-left":
			return PackedVector2Array([c + Vector2(-k, k), Vector2(box.end.x, box.position.y)])
		"above-right":
			return PackedVector2Array([c + Vector2(k, -k), Vector2(box.position.x, box.end.y)])
		"above-left":
			return PackedVector2Array([c + Vector2(-k, -k), box.end])
		"above":
			return PackedVector2Array([c - Vector2(0.0, r), Vector2(c.x, box.end.y)])
		"right":
			return PackedVector2Array([c + Vector2(r, 0.0), Vector2(box.position.x, c.y)])
		"left":
			return PackedVector2Array([c - Vector2(r, 0.0), Vector2(box.end.x, c.y)])
	return PackedVector2Array([c + Vector2(0.0, r), Vector2(c.x, box.position.y)])


func _plate_boxes(xform: Transform2D) -> Array:
	"""The seas' plates where they stand (the sea mode only; they stand
	before the straits' names, FUN5-36), in this layer's px."""
	var out: Array = []
	if not _sea_mode:
		return out
	for entry in _sea_plates:
		var at := _plate_world(entry, xform)
		if at != Vector2.INF:
			out.append(_plate_box(xform * at, str(entry.get("text", ""))))
	return out


func _earlier_strait_boxes(entry: Dictionary, xform: Transform2D) -> Array:
	"""Row FUN, FUN-5 (FUN5-20): the marks — and in the sea mode the names —
	of the straits placed before `entry`, in this layer's px. At 1600 x 900,
	zoomed out, the Sound's name covered the Belt's mark (the two stand some
	sixty pixels apart there): a strait steps aside from those before it as
	from a piece."""
	var out: Array = []
	var mine := int(entry.get("index", -1))
	var r := _strait_r() + 3.0
	for s in _straits:
		if int(s.get("index", -1)) >= mine:
			continue
		var c: Vector2 = xform * _strait_world(s, xform)
		out.append(Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0))
		if _sea_mode and not _strait_label_hidden(s, xform):
			var box := _strait_label_box(s, xform, c)
			out.append(box)
			if _strait_push_of(s, xform) > 0.0:
				var line := _strait_leader(c, box, _strait_side_of(s, xform))
				out.append(Rect2(line[0], line[1] - line[0]).abs().grow(2.0))
	return out


func _later_strait_marks(entry: Dictionary, xform: Transform2D) -> Array:
	"""The marks of the straits placed after `entry`, on their straits, in
	this layer's px (FUN5-36): no strait's name stands on another's mark."""
	var out: Array = []
	var mine := int(entry.get("index", -1))
	var r := _strait_r() + 3.0
	for s in _straits:
		if int(s.get("index", -1)) <= mine:
			continue
		var c: Vector2 = xform * (s["at"] as Vector2)
		out.append(Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0))
	return out


func _strait_spot(entry: Dictionary, xform: Transform2D) -> Dictionary:
	var at: Vector2 = entry["at"] as Vector2
	var c0: Vector2 = xform * at
	var label := _strait_text(entry)
	var step := 2.0 * (_strait_r() + 3.0) + 2.0
	var pieces := _piece_rects_near(xform, c0, 4.0 * step + 160.0)
	pieces.append_array(_earlier_strait_boxes(entry, xform))
	# FUN5-36: and the marks of the straits after it, on their straits — the
	# sweep of views found the Bosphorus's name over the Dardanelles' mark,
	# which then had nowhere to stand its own
	var later := _later_strait_marks(entry, xform)
	pieces.append_array(later)
	# Row FUN, FUN-5 (FUN5-34): and the panels, as the seas' plates do
	# (FUN5-16) — at 1600 x 900 the war list covered the second line of the
	# Bosphorus's and the Dardanelles' labels ("Open: no enemy fleet sails
	# the Black Sea" cut in half), once FUN5-32 gave each label its verdict.
	var panels: Array = _local_ui_rects()
	pieces.append_array(panels)
	# FUN5-36: and the seas' plates, which stand first — at 1600 x 900 the
	# Bosphorus's name stood over the Black Sea's plate (its fleets cut in
	# half), and the Strait of Bonifacio's name took the Mediterranean's
	# place, which then stood over Massena's name. The name moves before the
	# mark: round the mark, then further out with a line to it.
	var plates := _plate_boxes(xform)
	pieces.append_array(plates)
	var spot := _strait_label_spot(c0, label, pieces, STRAIT_LABEL_PUSHES)
	if not spot.is_empty():
		spot["w"] = at
		return spot
	var inv := xform.affine_inverse()
	var land := {}
	for k in [1, 2, 3, 4]:
		for d in STRAIT_STEP_DIRS:
			var c: Vector2 = c0 + (d as Vector2) * step * float(k) * 0.5
			spot = _strait_label_spot(c, label, pieces)
			if spot.is_empty():
				continue
			var w: Vector2 = inv * c
			spot["w"] = w
			if _renderer.has_method("_lookup_region_from_color_map") \
					and str(_renderer._lookup_region_from_color_map(w)) == "":
				return spot
			if land.is_empty():
				land = spot
	if not land.is_empty():
		return land
	# nowhere clear of everything: on its strait, its label at least clear of
	# the panels, the plates and the straits before it, where a place is (the
	# label layer moves the names and chips under it); else, FUN5-36, the name
	# is not drawn at this view, as the map's names hide where they have no
	# room — the mark and its hover say it all. The sweep of views found the
	# Sound, at the top of the screen between the Atlantic's plate and the
	# Baltic's, written over the Baltic's "The Royal Navy holds it".
	spot = _strait_label_spot(c0, label, panels + plates + _earlier_strait_boxes(entry, xform) + later,
		STRAIT_LABEL_PUSHES)
	if spot.is_empty():
		spot = {"side": "below", "push": 0.0, "hidden": true}
	spot["w"] = at
	return spot


func _plate_world(entry: Dictionary, xform: Transform2D) -> Vector2:
	"""Where a sea's plate stands (WORLD), read once per board, view, mode
	and panels — the drawing, the hover and the names all ask (FUN5-21: the
	pieces are read now)."""
	var key: Array = _spots_key(xform, _plate_spots_key)
	if key != _plate_spots_key:
		_plate_spots = {}
		_plate_spots_key = key
	var idx := int(entry.get("index", -1))
	if not _plate_spots.has(idx):
		_plate_spots[idx] = _plate_spot(entry, xform)
	return _plate_spots[idx] as Vector2


func _box_clear(box: Rect2, blocks: Array) -> bool:
	for b in blocks:
		if box.intersects(b as Rect2):
			return false
	return true


func _plate_spot(entry: Dictionary, xform: Transform2D) -> Vector2:
	"""The first of the plate's points whose box is wholly on screen and clear
	of the UI panels, the straits' marks on their straits (FUN5-36: a strait's
	name steps round the plates) and the pieces (FUN5-21) — else, of
	those clear of the panels and the marks (FUN5-16), the one that covers
	the least of the pieces — else the first whose box touches no panel, as
	any name off the screen — else Vector2.INF: the plate is not drawn. FUN5-18: "the least covered" put the Baltic's plate
	half under the top bar with the Belt's mark through it at the player's
	setup; a plate cut in two reads as broken, a plate off the screen as the
	sea's name up there. FUN5-19: at 1600 x 900, zoomed out, the desk card
	covers all of the Baltic but a strip, and "its first point" left "o our
	0" peeking from under the card — a plate cut by a panel is not drawn
	until the view clears it. FUN5-21: there, the card put away, the
	Baltic's plate stood over a fleet's "10" and a marshal's name — in the
	sea mode the fleets are what a player reads; and where every point
	covers some piece (Russia's "18" over the Gulf of Bothnia), the first
	point covered the most."""
	var points: Array = entry.get("ats", [])
	if points.is_empty():
		points = [entry["at"]]
	var text := str(entry.get("text", ""))
	var view := Rect2(Vector2.ZERO, size)
	var panels: Array = _local_ui_rects()
	var blocks: Array = panels.duplicate()
	var r := _strait_r() + 3.0
	# FUN5-36: the plates stand first, clear of each strait's mark on its
	# strait; the straits' names then step round the plates (a name had
	# taken the Mediterranean's place, and its plate stood over Massena)
	for s in _straits:
		var c: Vector2 = xform * (s["at"] as Vector2)
		blocks.append(Rect2(c - Vector2(r, r), Vector2(r, r) * 2.0))
	var fewest := Vector2.INF
	var fewest_cover := INF
	for p in points:
		var box := _plate_box(xform * (p as Vector2), text)
		if not (view.encloses(box) and _box_clear(box, blocks)):
			continue
		var cover := 0.0
		for piece in _piece_rects_near(xform, box.get_center(), maxf(box.size.x, box.size.y) * 0.5 + 8.0):
			cover += box.intersection(piece as Rect2).get_area()
		if cover <= 0.0:
			return p as Vector2
		if cover < fewest_cover:
			fewest_cover = cover
			fewest = p as Vector2
	if fewest != Vector2.INF:
		return fewest
	for p in points:
		var box := _plate_box(xform * (p as Vector2), text)
		var under := false
		for b in panels:
			if box.intersects(b as Rect2):
				under = true
				break
		if not under:
			return p as Vector2
	return Vector2.INF


func strait_tone(open: bool) -> Color:
	"""A strait's ring colour (the hover box's border wears the same)."""
	return Utils.cv(STRAIT_TONES["open" if open else "closed"])


func set_sea_mark_hover(key: String) -> void:
	"""The strait or plate under the cursor wears a thicker rim ("" for none)."""
	if key == _sea_hover:
		return
	_sea_hover = key
	queue_redraw()


func _strait_r() -> float:
	return STRAIT_R_SEA if _sea_mode else STRAIT_R


func _plate_box(c: Vector2, text: String) -> Rect2:
	"""A sea's plate, centred on its point: as wide as its widest line."""
	var font: Font = ThemeDB.fallback_font
	if font == null or text == "":
		return Rect2(c, Vector2.ZERO)
	var text_size := Vector2.ZERO
	for line in text.split("\n"):
		text_size.x = maxf(text_size.x, font.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, SEA_PLATE_PX).x)
		text_size.y += font.get_height(SEA_PLATE_PX)
	var box_size := text_size + BADGE_PAD * 2.0
	return Rect2(c - box_size * 0.5, box_size)


func _strait_text(entry: Dictionary) -> String:
	"""What the sea mode writes under a strait's mark: its name and, under
	it, open or closed and why (FUN5-32: M3's blind readers had only the
	ring's colour for a strait they could not hover, and no reason)."""
	var label := str(entry.get("label", ""))
	var short := str(entry.get("short", ""))
	return label + ("\n" + short if short != "" and label != "" else "")


func _strait_name_box(c: Vector2, label: String, side: String = "below", push: float = 0.0) -> Rect2:
	"""A strait's name beside its mark (the sea mode) — every line of it, as
	wide as the widest; under the mark unless `side` says above, right or
	left (FUN5-34) or a corner, `push` px further out than beside it
	(FUN5-36)."""
	var font: Font = ThemeDB.fallback_font
	if font == null or label == "":
		return Rect2(c, Vector2.ZERO)
	var text_size := Vector2.ZERO
	for line in label.split("\n"):
		text_size.x = maxf(text_size.x, font.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, STRAIT_NAME_PX).x)
		text_size.y += font.get_height(STRAIT_NAME_PX)
	var box_size := text_size + BADGE_PAD * 2.0
	var gap := _strait_r() + 4.0 + push
	var d := gap * 0.7071   # a corner: its near corner `gap` off the mark, aslant
	match side:
		"below-right":
			return Rect2(c + Vector2(d, d), box_size)
		"below-left":
			return Rect2(c + Vector2(-d - box_size.x, d), box_size)
		"above-right":
			return Rect2(c + Vector2(d, -d - box_size.y), box_size)
		"above-left":
			return Rect2(c + Vector2(-d - box_size.x, -d - box_size.y), box_size)
		"above":
			return Rect2(c + Vector2(-box_size.x * 0.5, -gap - box_size.y), box_size)
		"right":
			return Rect2(c + Vector2(gap, -box_size.y * 0.5), box_size)
		"left":
			return Rect2(c + Vector2(-gap - box_size.x, -box_size.y * 0.5), box_size)
	return Rect2(c + Vector2(-box_size.x * 0.5, gap), box_size)


func sea_mark_at(local_point: Vector2) -> String:
	"""The key of the strait or plate under `local_point` (this layer's px):
	"s<index>", "p<index>", or "" — a strait first (it is drawn over a plate)."""
	if _renderer == null or _renderer.map_viewport == null:
		return ""
	var xform := _projection()
	for entry in _straits:
		var c: Vector2 = xform * _strait_world(entry, xform)
		if c.distance_to(local_point) <= _strait_r() + 3.0:
			return "s" + str(int(entry.get("index", -1)))
	if _sea_mode:
		for entry in _sea_plates:
			var at := _plate_world(entry, xform)
			if at == Vector2.INF:
				continue
			var box := _plate_box(xform * at, str(entry.get("text", "")))
			if box.has_point(local_point):
				return "p" + str(int(entry.get("index", -1)))
	return ""


func sea_mark_point(key: String) -> Vector2:
	"""Where the strait or plate `key` stands in this layer's px (the driven
	tests hover it), or (-1, -1) when it is not drawn."""
	if _renderer == null or _renderer.map_viewport == null or key.length() < 2:
		return Vector2(-1, -1)
	var rows: Array = _straits if key.begins_with("s") else (_sea_plates if _sea_mode else [])
	var xform := _projection()
	for entry in rows:
		if "s" + str(int(entry.get("index", -1))) == key:
			return xform * _strait_world(entry, xform)
		if "p" + str(int(entry.get("index", -1))) == key:
			var at := _plate_world(entry, xform)
			return Vector2(-1, -1) if at == Vector2.INF else xform * at
	return Vector2(-1, -1)


func sea_mark_boxes() -> Array:
	"""The straits' marks (and in the sea mode their names and the seas'
	plates) for the map's names to dodge: [{at, rect}] as `turn_mark_boxes`."""
	var out: Array = []
	var r := _strait_r() + 3.0
	var xform := Transform2D()
	var projected := _renderer != null and _renderer.map_viewport != null
	if projected:
		xform = _projection()
	for entry in _straits:
		var rect := Rect2(-r, -r, r * 2.0, r * 2.0)
		if _sea_mode:
			if not projected:
				rect = rect.merge(_strait_name_box(Vector2.ZERO, _strait_text(entry)))
			elif not _strait_label_hidden(entry, xform):
				rect = rect.merge(_strait_label_box(entry, xform, Vector2.ZERO))
		out.append({"at": _strait_world(entry, xform) if projected else entry["at"], "rect": rect})
	if _sea_mode:
		for entry in _sea_plates:
			var at := _plate_world(entry, xform)
			if at == Vector2.INF:
				continue
			out.append({"at": at, "rect": _plate_box(Vector2.ZERO, str(entry.get("text", "")))})
	return out


static func draw_strait_mark(canvas: CanvasItem, c: Vector2, r: float, tone: Color, open: bool,
		strong: bool = false) -> void:
	"""The strait's mark (the map key draws the same): a dark disc, two shores
	and the road across the narrows between them — whole while the strait is
	open, cut in the middle while it is closed — ringed in `tone`."""
	canvas.draw_circle(c + Vector2(1.0, 1.5), r + 2.0, RING_SHADOW)
	canvas.draw_circle(c, r, BADGE_BG)
	var u := r * 0.62
	canvas.draw_colored_polygon(PackedVector2Array([
		c + Vector2(-u, -u * 0.86), c + Vector2(-u * 0.30, -u * 0.86), c + Vector2(-u * 0.12, -u * 0.30),
		c + Vector2(-u * 0.30, u * 0.30), c + Vector2(-u * 0.16, u * 0.86), c + Vector2(-u, u * 0.86)]),
		STRAIT_SHORE)
	canvas.draw_colored_polygon(PackedVector2Array([
		c + Vector2(u, -u * 0.86), c + Vector2(u, u * 0.86), c + Vector2(u * 0.30, u * 0.86),
		c + Vector2(u * 0.12, u * 0.30), c + Vector2(u * 0.30, -u * 0.30), c + Vector2(u * 0.16, -u * 0.86)]),
		STRAIT_SHORE)
	var w := maxf(2.0, r * 0.2)
	if open:
		canvas.draw_line(c + Vector2(-u * 0.80, 0.0), c + Vector2(u * 0.80, 0.0), tone, w, true)
	else:
		canvas.draw_line(c + Vector2(-u * 0.80, 0.0), c + Vector2(-u * 0.30, 0.0), tone, w, true)
		canvas.draw_line(c + Vector2(u * 0.30, 0.0), c + Vector2(u * 0.80, 0.0), tone, w, true)
	canvas.draw_arc(c, r, 0.0, TAU, 28, tone, 3.0 if strong else 2.0, true)


func _draw_sea_marks(xform: Transform2D) -> void:
	if _sea_mode:
		for entry in _sea_plates:
			var key := "p" + str(int(entry.get("index", -1)))
			var text := str(entry.get("text", ""))
			var rim: Color = Utils.cv(STRAIT_TONES["closed"]) if bool(entry.get("closed", false)) \
				else SEA_PLATE_RIM
			var at := _plate_world(entry, xform)
			if at == Vector2.INF:
				continue
			_draw_badge_in(_plate_box(xform * at, text), text, rim,
				SEA_PLATE_PX, SEA_PLATE_BG, key == _sea_hover)
	for entry in _straits:
		var key := "s" + str(int(entry.get("index", -1)))
		var c: Vector2 = xform * _strait_world(entry, xform)
		var open: bool = bool(entry.get("open", true))
		var hovered: bool = key == _sea_hover
		draw_strait_mark(self, c, _strait_r() + (2.0 if hovered else 0.0), strait_tone(open), open, hovered)
		if _sea_mode and not _strait_label_hidden(entry, xform):
			var label := _strait_text(entry)
			var box := _strait_label_box(entry, xform, c)
			if _strait_push_of(entry, xform) > 0.0:
				var line := _strait_leader(c, box, _strait_side_of(entry, xform))
				draw_line(line[0], line[1], RING_SHADOW, 4.0, true)
				draw_line(line[0], line[1], strait_tone(open), 2.0, true)
			_draw_badge_in(box, label, strait_tone(open), STRAIT_NAME_PX, BADGE_BG, false)
	_push_moved_mark_boxes()


# Row FUN, FUN-5 (FUN5-30): the boxes the map's names and chips dodge are sent
# again whenever a strait's mark or a sea's plate stands somewhere new — a
# zoom, the panels, the pieces move them. At the player's setup the label
# layer still held the boxes of the view before the whole sheet, and "The
# Bosphorus" stood over the top of "OTTOMAN EMPIRE", the Baltic's plate over
# "SWEDEN".
var _pushed_spots: Array = []


func _push_moved_mark_boxes() -> void:
	if _renderer == null:
		return
	var labels = _renderer.get("map_label_layer")
	if labels == null or not is_instance_valid(labels) or not labels.has_method("set_mark_boxes"):
		return
	var spots: Array = [_sea_mode, _strait_spots.keys(), _strait_spots.values(),
		_plate_spots.keys(), _plate_spots.values()]
	if spots == _pushed_spots:
		return
	_pushed_spots = spots
	labels.set_mark_boxes(mark_boxes())


func _draw_goals(xform: Transform2D) -> void:
	for i in range(_goals.size()):
		var c: Vector2 = xform * (_goals[i] as Vector2)
		_draw_ellipse(c, GOAL_RX, GOAL_RY, GOAL_SHADOW, 5.5)
		_draw_ellipse(c, GOAL_RX, GOAL_RY, GOAL_COLOR, 2.8)
		var label: String = str(_goal_names[i]) if i < _goal_names.size() else ""
		if label != "":
			var plate := _goal_plate_size(label)
			var box := Rect2(c + Vector2(-plate.x * 0.5, GOAL_RY + GOAL_PLATE_GAP), plate)
			_draw_badge_in(box, label, GOAL_COLOR, BADGE_FONT_PX, BADGE_BG, false)


func _draw_flashes(xform: Transform2D) -> void:
	if _flashes.is_empty():
		return
	var age: float = float(Time.get_ticks_msec() - _flash_from_msec) / 1000.0
	if age >= FLASH_SECONDS:
		return
	var still: bool = UiSettings.get_reduce_motion()
	var fade: float = clampf(1.0 - age / FLASH_SECONDS, 0.0, 1.0)
	var phase: float = 0.5 if still else fmod(age, 1.0)      # one pulse a second
	for p in _flashes:
		var c: Vector2 = xform * (p as Vector2)
		var r: float = 14.0 + 26.0 * phase
		var ring := Color(FLASH_COLOR, (0.95 if still else 1.0 - phase * 0.7) * fade)
		_draw_ellipse(c, r, r * 0.62, Color(RING_SHADOW, RING_SHADOW.a * fade), 6.0)
		_draw_ellipse(c, r, r * 0.62, ring, 3.0)


# Row PW part 3 (November 19, 2026): the trail a march leaves. A piece that
# walks is followed by a line in its nation's colour, drawn as he goes and
# kept a few seconds after he is set down — where he came from stays on the
# map after the motion is over (the enemy's moves most of all: several pieces
# walk at once, and the eye cannot follow them all). WORLD points.
const TRAIL_LINGER_S := 3.2
const TRAIL_WIDTH := 3.0
var _trails: Array = []          # {points, color, from_msec, march_s}


func add_trail(points_world: Array, color: Color, march_seconds: float) -> void:
	if points_world.size() < 2:
		return
	_trails.append({"points": points_world.duplicate(), "color": color,
		"from_msec": Time.get_ticks_msec(), "march_s": maxf(march_seconds, 0.05)})
	if _trails.size() > 48:
		_trails = _trails.slice(_trails.size() - 48)
	queue_redraw()


func trail_count() -> int:
	return _trails.size()


func clear_trails() -> void:
	_trails = []
	queue_redraw()


func _draw_trails(xform: Transform2D) -> void:
	var now := Time.get_ticks_msec()
	for t in _trails:
		var age: float = float(now - int(t["from_msec"])) / 1000.0
		var march_s: float = float(t["march_s"])
		if age >= march_s + TRAIL_LINGER_S:
			continue
		var pts := PackedVector2Array()
		for p in t["points"]:
			pts.append(xform * (p as Vector2))
		# how far the walker has come
		var shown := _trail_head(pts, clampf(age / march_s, 0.0, 1.0))
		if shown.size() < 2:
			continue
		var fade: float = 1.0 if age <= march_s else clampf(1.0 - (age - march_s) / TRAIL_LINGER_S, 0.0, 1.0)
		var tint: Color = (t["color"] as Color).lightened(0.35)
		draw_polyline(shown, Color(GHOST_SHADOW, GHOST_SHADOW.a * fade), TRAIL_WIDTH + 2.5, true)
		for i in range(shown.size() - 1):
			draw_dashed_line(shown[i], shown[i + 1], Color(tint, 0.95 * fade), TRAIL_WIDTH, 6.0, true, true)
		draw_circle(shown[0], 5.0, Color(GHOST_SHADOW, GHOST_SHADOW.a * fade))
		draw_circle(shown[0], 3.5, Color(tint, 0.95 * fade))
		if age > march_s:
			_draw_arrow_head(shown[shown.size() - 2], shown[shown.size() - 1], Color(tint, 0.95 * fade))


static func _trail_head(pts: PackedVector2Array, share: float) -> PackedVector2Array:
	"""The first `share` (0..1) of a road, by length."""
	var out := PackedVector2Array()
	if pts.size() < 2:
		return out
	var total := 0.0
	for i in range(pts.size() - 1):
		total += pts[i].distance_to(pts[i + 1])
	var want := total * share
	out.append(pts[0])
	for i in range(pts.size() - 1):
		var leg := pts[i].distance_to(pts[i + 1])
		if leg <= want:
			out.append(pts[i + 1])
			want -= leg
		else:
			if leg > 0.0 and want > 0.0:
				out.append(pts[i].lerp(pts[i + 1], want / leg))
			break
	return out


func _process(_delta: float) -> void:
	if _renderer == null or _renderer.map_viewport == null:
		return
	if not _flashes.is_empty():
		if float(Time.get_ticks_msec() - _flash_from_msec) / 1000.0 >= FLASH_SECONDS:
			_flashes = []
		queue_redraw()
	if not _trails.is_empty():
		var now := Time.get_ticks_msec()
		var kept: Array = []
		for t in _trails:
			if float(now - int(t["from_msec"])) / 1000.0 < float(t["march_s"]) + TRAIL_LINGER_S:
				kept.append(t)
		_trails = kept
		queue_redraw()
	if _rings.is_empty() and _ghost_world.is_empty() and _arrows.is_empty() \
			and _hover_ring.is_empty() and _dangers.is_empty() and _goals.is_empty() \
			and _turn_marks.is_empty() and _tag_text == "" \
			and _straits.is_empty() and _sea_plates.is_empty():
		return
	if _projection() != _drawn_xform:
		queue_redraw()
	# FUN5-67: the view has settled on spots read for an earlier one — read them again
	if _spots_held and not _view_moving():
		_spots_held = false
		queue_redraw()


func _draw() -> void:
	if _renderer == null or _renderer.map_viewport == null:
		return
	var xform := _projection()
	_drawn_xform = xform
	_draw_arrows()
	_draw_trails(xform)      # row PW part 3: where the marching pieces came from
	_draw_flashes(xform)     # row PW: the provinces that changed hands
	_draw_dangers(xform)     # row IC: the provinces an enemy in sight can walk into
	_draw_goals(xform)       # row IC, directives: the war goals' gold rings
	_draw_sea_marks(xform)   # row FUN, FUN-5: the straits, and in the sea mode the seas
	_draw_turn_marks(xform)  # row FUN, FUN-4: the turn told on the map
	var zoom: float = xform.get_scale().x
	if not _hover_ring.is_empty():
		# Row PW: under the selection's ring, thinner — "a click picks him".
		var hc: Vector2 = xform * (_hover_ring["at"] as Vector2)
		var hr: float = maxf(float(_hover_ring["r"]) * zoom, 11.0)
		_draw_ellipse(hc, hr, hr * 0.42, RING_SHADOW, 4.0)
		_draw_ellipse(hc, hr, hr * 0.42, HOVER_RING_COLOR, 1.8)
	for ring in _rings:
		var c: Vector2 = xform * (ring["at"] as Vector2)
		var r: float = maxf(float(ring["r"]) * zoom, 9.0)
		_draw_ellipse(c, r, r * 0.42, RING_SHADOW, 5.0)
		_draw_ellipse(c, r, r * 0.42, RING_COLOR, 2.5)
	_draw_lone_tag(xform)   # row FUN, FUN-1: a tag with no road (drawn whether or not a road stands)
	if _ghost_world.is_empty():
		return
	var pts := PackedVector2Array()
	for p in _ghost_world:
		pts.append(xform * (p as Vector2))
	if _ghost_to_cursor:
		pts.append(_ghost_cursor_local)
	if pts.size() < 2:
		return
	var color: Color = Utils.cv(GHOST_COLORS.get(_ghost_kind, GHOST_COLORS["march"]))
	var shadow := GHOST_SHADOW
	if _ghost_faded:
		# Row FUN, FUN-1: the last road, kept while the next is read — dimmed.
		color = Color(color, color.a * GHOST_FADE)
		shadow = Color(shadow, shadow.a * GHOST_FADE)
	draw_polyline(pts, shadow, GHOST_WIDTH + 3.0, true)
	for i in range(pts.size() - 1):
		draw_dashed_line(pts[i], pts[i + 1], color, GHOST_WIDTH, GHOST_DASH, true, true)
	for idx in _ghost_pips:
		var k := int(idx)
		if k > 0 and k < pts.size() - 1:
			draw_circle(pts[k], 5.0, GHOST_SHADOW)
			draw_circle(pts[k], 3.5, color)
	_draw_arrow_head(pts[pts.size() - 2], pts[pts.size() - 1], color)
	if _ghost_label != "" and not _ghost_faded:
		# Row FUN, FUN-1 (November 25, 2026): ONE side — right of the road's
		# head, the left only where the right would leave the screen. It used
		# to follow the last leg's direction and jumped from side to side as
		# the cursor crossed provinces. A faded road (the next one is being
		# read) wears no badge: the tag by the cursor names the new target.
		_draw_badge(pts[pts.size() - 1], _ghost_label, color, _ghost_west(pts[pts.size() - 1], _ghost_label))


# ── CC-5: the order arrows ─────────────────────────────────────────────────

func _arrow_geometry() -> Array:
	"""Every arrow projected to LOCAL space: its points, its badge's box and
	the side the badge stands on — ONE reading for the draw and the click."""
	var out: Array = []
	if _renderer == null or _renderer.map_viewport == null:
		return out
	var xform := _projection()
	var placed: Array = []
	for a in _arrows:
		var pts := PackedVector2Array()
		for p in a.get("points", []):
			pts.append(xform * (p as Vector2))
		if pts.is_empty():
			continue
		if pts.size() == 1:
			# An order with no road left (a hold where he stands, a pursuit
			# whose road is spent): its mark stands just below his feet, never
			# on his piece.
			pts[0] += Vector2(0, 21)
		var end: Vector2 = pts[pts.size() - 1]
		var westward: bool = pts.size() > 1 and end.x < pts[pts.size() - 2].x
		var label := str(a.get("label", ""))
		var badge := _badge_rect(end, label, westward, ARROW_BADGE_PX) if label != "" else Rect2(end, Vector2.ZERO)
		if badge.size != Vector2.ZERO and pts.size() == 1:
			# Row IC, Session 2b (three blind readers read "…olds Franconia" and
			# "narches on Bohemia"): a selected man's ring stands at his feet
			# and the badge of an order with no road began under it.
			badge = _clear_of_rings(badge, xform)
		if badge.size != Vector2.ZERO:
			# Two orders bound for one province would print their badges on
			# one spot: a later badge steps down beneath those placed.
			var steps := 0
			while steps < 8 and _overlaps_any(badge, placed):
				badge.position.y += badge.size.y + 3.0
				steps += 1
			placed.append(badge)
		out.append({"marshal": str(a.get("marshal", "")), "pts": pts, "badge": badge,
			"westward": westward, "arrow": a})
	return out


func _clear_of_rings(badge: Rect2, xform: Transform2D) -> Rect2:
	"""`badge` moved clear of any selection ring it would begin under (the
	ring as `_draw` draws it: an ellipse at the feet, 0.42 as tall) - to the
	ring's right, or to its left where the layer has no room on the right
	(the review: the shifted badge was not kept on the layer). Two passes, so
	that clearing one ring of a group does not leave it under the next."""
	var zoom: float = xform.get_scale().x
	for _pass in range(2):
		var moved := false
		for ring in _rings:
			var c: Vector2 = xform * (ring["at"] as Vector2)
			var r: float = maxf(float(ring["r"]) * zoom, 9.0)
			var box := Rect2(c - Vector2(r, r * 0.42), Vector2(r * 2.0, r * 0.84)).grow(3.0)
			if not box.intersects(badge):
				continue
			moved = true
			if size.x > 0.0 and box.end.x + 2.0 + badge.size.x > size.x:
				badge.position.x = maxf(0.0, box.position.x - 2.0 - badge.size.x)
			else:
				badge.position.x = box.end.x + 2.0
		if not moved:
			break
	return badge


static func _overlaps_any(box: Rect2, placed: Array) -> bool:
	for r in placed:
		if (r as Rect2).intersects(box):
			return true
	return false


func _draw_arrows() -> void:
	for geo in _arrow_geometry():
		var a: Dictionary = geo["arrow"]
		var pts: PackedVector2Array = geo["pts"]
		var kind := "halted" if bool(a.get("halted", false)) else str(a.get("kind", "march"))
		var color: Color = Utils.cv(ARROW_COLORS.get(kind, ARROW_COLORS["march"]))
		var marshal := str(geo["marshal"])
		if _arrow_dimmed and marshal != _arrow_focus:
			color.a *= ARROW_DIM
		var hovered := marshal == _arrow_hover
		var width := ARROW_HOVER_WIDTH if hovered else ARROW_WIDTH
		var shadow := Color(GHOST_SHADOW, GHOST_SHADOW.a * color.a)
		if pts.size() >= 2:
			draw_polyline(pts, shadow, width + 2.5, true)
			for i in range(pts.size() - 1):
				draw_dashed_line(pts[i], pts[i + 1], color, width, ARROW_DASH, true, true)
		var end: Vector2 = pts[pts.size() - 1]
		if bool(a.get("anchor", false)):
			_draw_anchor(end, color, shadow)
		elif pts.size() >= 2:
			_draw_arrow_head(pts[pts.size() - 2], end, color)
		var label := str(a.get("label", ""))
		if label != "":
			_draw_badge_in(geo["badge"], label, color, ARROW_BADGE_PX,
				Color(BADGE_BG, BADGE_BG.a * (1.0 if color.a > 0.5 else 0.5)), hovered)


func _draw_anchor(at: Vector2, color: Color, shadow: Color) -> void:
	"""A hold's mark: an anchor standing on the province it holds."""
	var top := at + Vector2(0, -15)
	var bottom := at + Vector2(0, -2)
	for pass_i in range(2):
		var c: Color = shadow if pass_i == 0 else color
		var w: float = 4.5 if pass_i == 0 else 2.2
		draw_arc(top + Vector2(0, -2.5), 2.6, 0.0, TAU, 14, c, w * 0.6, true)
		draw_line(top, bottom, c, w, true)
		draw_line(top + Vector2(-5, 3), top + Vector2(5, 3), c, w, true)
		draw_arc(bottom + Vector2(0, -6), 6.5, deg_to_rad(20), deg_to_rad(160), 12, c, w, true)


func _draw_ellipse(center: Vector2, rx: float, ry: float, color: Color, width: float) -> void:
	var pts := PackedVector2Array()
	var steps := 40
	for i in range(steps + 1):
		var a := TAU * float(i) / float(steps)
		pts.append(center + Vector2(cos(a) * rx, sin(a) * ry))
	draw_polyline(pts, color, width, true)


func _draw_arrow_head(from: Vector2, to: Vector2, color: Color) -> void:
	var dir := to - from
	if dir.length() < 0.5:
		return
	dir = dir.normalized()
	var side := Vector2(-dir.y, dir.x)
	var head_len := 11.0
	var tip := to
	var base := to - dir * head_len
	var head := PackedVector2Array([tip, base + side * head_len * 0.55, base - side * head_len * 0.55])
	draw_colored_polygon(PackedVector2Array([tip + dir * 1.5, base + side * head_len * 0.75 - dir, base - side * head_len * 0.75 - dir]), Color(GHOST_SHADOW, GHOST_SHADOW.a * color.a))
	draw_colored_polygon(head, color)


func _ghost_west(head: Vector2, label: String) -> bool:
	"""Row FUN, FUN-1: the ONE side of the ghost's tag — right of the road's
	head, the left only where the right would cross the layer's right edge
	(read where a right-hand badge, kept on the layer, would be pushed back
	over the head). `_draw` and `ghost_badge_rect` both read this."""
	var east := _badge_rect(head, label, false, BADGE_FONT_PX)
	return east.size != Vector2.ZERO and east.position.x < head.x + 11.0


func set_ghost_faded(on: bool) -> void:
	"""Row FUN, FUN-1: keep the drawn road, dimmed, while the next is read."""
	if _ghost_faded == on:
		return
	_ghost_faded = on
	queue_redraw()


func set_tag(text: String, point: Vector2, world: bool) -> void:
	"""Row FUN, FUN-1: a tag with no road — at a WORLD point (a piece's feet,
	re-projected on every draw) or at a LOCAL one (the cursor)."""
	if _tag_text == text and _tag_point == point and _tag_world == world:
		return
	_tag_text = text
	_tag_point = point
	_tag_world = world
	queue_redraw()


func clear_tag() -> void:
	if _tag_text == "":
		return
	_tag_text = ""
	queue_redraw()


func follow_cursor(cursor_local: Vector2) -> void:
	"""The review (FUN-1, lane A): a tag standing by the cursor (LOCAL) moves
	with it; a tag at a piece's feet (WORLD) stays where it belongs."""
	if _tag_text == "" or _tag_world or _tag_point == cursor_local:
		return
	_tag_point = cursor_local
	queue_redraw()


func tag_rect(xform: Transform2D) -> Rect2:
	"""Where the lone tag stands, in LOCAL space (empty with none)."""
	if _tag_text == "":
		return Rect2()
	var at: Vector2 = (xform * _tag_point) if _tag_world else _tag_point
	return _badge_rect(at, _tag_text, _ghost_west(at, _tag_text), BADGE_FONT_PX)


func _draw_lone_tag(xform: Transform2D) -> void:
	var box := tag_rect(xform)
	if box.size == Vector2.ZERO:
		return
	_draw_badge_in(box, _tag_text, Utils.cv(GHOST_COLORS["move"]), BADGE_FONT_PX, BADGE_BG, false)


func _badge_rect(anchor: Vector2, text: String, westward: bool, font_px: int) -> Rect2:
	"""Where a badge for `anchor` stands — beside the road's head, on the
	side it travels, kept on the layer."""
	var font: Font = ThemeDB.fallback_font
	if font == null:
		return Rect2(anchor, Vector2.ZERO)
	# Row PW: a badge may run to several lines (the order's tag: its price and
	# clock, then what it does to the province) — as wide as its widest line.
	var text_size := Vector2.ZERO
	for line in text.split("\n"):
		var line_size := font.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, font_px)
		text_size.x = maxf(text_size.x, line_size.x)
		text_size.y += line_size.y
	var box_size := text_size + BADGE_PAD * 2.0
	var at := anchor + Vector2(12, -text_size.y - 14)
	if westward:
		at.x = anchor.x - 12.0 - box_size.x
	var box := Rect2(at, box_size)
	# Keep the badge on the layer (a road ending at the screen's edge).
	var room := Rect2(Vector2.ZERO, size)
	if room.size.x > 0.0 and room.size.y > 0.0:
		box.position.x = clampf(box.position.x, 0.0, maxf(0.0, room.size.x - box.size.x))
		box.position.y = clampf(box.position.y, 0.0, maxf(0.0, room.size.y - box.size.y))
	return box


func _draw_badge(anchor: Vector2, text: String, accent: Color, westward: bool = false) -> void:
	_draw_badge_in(_badge_rect(anchor, text, westward, BADGE_FONT_PX), text, accent, BADGE_FONT_PX, BADGE_BG, false)


func _draw_badge_in(box: Rect2, text: String, accent: Color, font_px: int, bg: Color, strong: bool) -> void:
	var font: Font = ThemeDB.fallback_font
	if font == null or box.size == Vector2.ZERO:
		return
	draw_rect(box, bg, true)
	draw_rect(box, accent, false, 2.0 if strong else 1.5)
	var baseline := box.position + Vector2(BADGE_PAD.x, BADGE_PAD.y + font.get_ascent(font_px))
	var ink := Color(0.98, 0.95, 0.88, clampf(accent.a + 0.1, 0.0, 1.0))
	var line_h: float = font.get_height(font_px)
	var lines := text.split("\n")
	for i in range(lines.size()):
		# the first line is the order; the lines under it (what it does) a shade quieter
		var line_ink := ink if i == 0 else Color(ink, ink.a * 0.86)
		draw_string(font, baseline + Vector2(0, line_h * float(i)), lines[i],
			HORIZONTAL_ALIGNMENT_LEFT, -1, font_px, line_ink)
