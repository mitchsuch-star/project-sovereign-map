extends Control

var _visible_tooltip: bool = false
var _lines: Array = []
var _width: float = 0.0
var _panel_color: Color = Color(0.1, 0.1, 0.15, 0.95)
var _border_color: Color = Color.WHITE
var _mouse_position: Vector2 = Vector2.ZERO
# Row PW: a box on the map this one must not cover (the order's tag at the
# head of a ghost road) — LOCAL space; empty for none.
var _avoid: Rect2 = Rect2()
# Row FUN, FUN-5 (FUN5-22): the panels that draw OVER the map — the war list,
# the command window, the map's controls, the desk's card (GLOBAL; the
# renderer forwards the list the map's names and the seas' plates keep clear
# of). The box never stands under one.
var _panels_global: Array = []


func show_tooltip(lines: Array, width: float, panel_color: Color, border_color: Color,
		mouse_position: Vector2, avoid: Rect2 = Rect2()):
	_visible_tooltip = true
	# Row FUN, FUN-5 (FUN5-14): every line fits its box. A line wider than the
	# box — a strait between Constantinople and Anatolia, a voyage's reason
	# with its figures — is word-wrapped HERE, one place for every map
	# tooltip, where it ran off the box's right edge at the player's setup.
	_lines = fit_lines(lines.duplicate(true), width * type_ratio() - 2.0 * PADDING)
	_width = width
	_panel_color = panel_color
	_border_color = border_color
	_mouse_position = mouse_position
	_avoid = avoid
	queue_redraw()


func set_panels(global_rects: Array) -> void:
	"""Row FUN, FUN-5 (FUN5-22): the HUD panels' screen rects, pushed by the
	renderer on every layout pass."""
	if global_rects == _panels_global:
		return
	_panels_global = global_rects.duplicate()
	if _visible_tooltip:
		queue_redraw()


func _local_panels() -> Array:
	var out: Array = []
	var inv := get_global_transform().affine_inverse()
	for rect in _panels_global:
		if rect is Rect2 and (rect as Rect2).has_area():
			var a: Vector2 = inv * (rect as Rect2).position
			var b: Vector2 = inv * (rect as Rect2).end
			out.append(Rect2(a, b - a).abs())
	return out


func clear_tooltip():
	if not _visible_tooltip and _lines.is_empty():
		return
	_visible_tooltip = false
	_lines.clear()
	queue_redraw()


# UXR-X4 (Pre-Deploy S9b): the hover tooltip's two tiers read at the theme's
# sizes — the body at Caption (14), the title at Lead (18), both times Text
# size — where they were raw 11 / 14 px draw_string text (the body under the
# caption floor, and seen by no census, since a draw call is not a node). The
# callers keep asking for 11 (the body) or 14 (a title); the box widens with
# the type, and a line's height is the font's own.
const BODY_DESIGN_PX := 11
const TITLE_DESIGN_PX := 14
const BODY_PX := 14
const TITLE_PX := 18


static func line_px(design_size: int) -> int:
	return Utils.text_px(TITLE_PX if design_size >= TITLE_DESIGN_PX else BODY_PX)


static func type_ratio() -> float:
	"""How much wider the box draws than the width its caller authored for
	the 11-px body."""
	return float(line_px(BODY_DESIGN_PX)) / float(BODY_DESIGN_PX)


const PADDING := 10.0


static func line_width(text: String, design_size: int) -> float:
	"""The width a line draws at — the font and size `_draw` uses."""
	var font = ThemeDB.fallback_font
	if font == null:
		return float(text.length() * line_px(design_size)) * 0.55
	return font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, line_px(design_size)).x


static func fit_lines(lines: Array, inner: float) -> Array:
	"""`lines` with every line wider than `inner` split at its words into lines
	that fit (each keeps its colour and size); spacers and lines that fit pass
	through untouched. A single word wider than the box stands alone."""
	var out: Array = []
	for line in lines:
		if line.get("spacer", false):
			out.append(line)
			continue
		var text := str(line.get("text", ""))
		var size := int(line.get("size", BODY_DESIGN_PX))
		if inner <= 0.0 or line_width(text, size) <= inner:
			out.append(line)
			continue
		var cur := ""
		for word in text.split(" "):
			var trial: String = word if cur == "" else cur + " " + word
			if cur != "" and line_width(trial, size) > inner:
				var piece: Dictionary = line.duplicate()
				piece["text"] = cur
				out.append(piece)
				cur = word
			else:
				cur = trial
		if cur != "":
			var last: Dictionary = line.duplicate()
			last["text"] = cur
			out.append(last)
	return out


func _line_height(design_size: int) -> float:
	var font = ThemeDB.fallback_font
	var px := line_px(design_size)
	return (font.get_height(px) if font != null else float(px) * 1.3) + 2.0


func _draw():
	if not _visible_tooltip or _lines.is_empty():
		return

	var tooltip_size = _measure_tooltip(_lines, _width)
	var tooltip_pos = _clamp_tooltip_pos(_mouse_position + Vector2(15, 15), tooltip_size)
	var font = ThemeDB.fallback_font
	var padding = 10.0
	var text_x = tooltip_pos.x + padding
	var text_y = tooltip_pos.y + padding

	draw_rect(Rect2(tooltip_pos, tooltip_size), _panel_color)
	draw_rect(Rect2(tooltip_pos, tooltip_size), _border_color, false, 2.0)

	for line in _lines:
		if line.get("spacer", false):
			text_y += float(line.get("height", 8.0))
			continue

		var design_size = int(line.get("size", BODY_DESIGN_PX))
		var line_height = _line_height(design_size)
		draw_string(
			font,
			Vector2(text_x, text_y + line_height - 4.0),
			str(line.get("text", "")),
			HORIZONTAL_ALIGNMENT_LEFT,
			-1,
			line_px(design_size),
			line.get("color", Color.WHITE)
		)
		text_y += line_height


func _measure_tooltip(lines: Array, width: float) -> Vector2:
	var padding = 10.0
	var height = padding * 2.0
	for line in lines:
		if line.get("spacer", false):
			height += float(line.get("height", 8.0))
		else:
			height += _line_height(int(line.get("size", BODY_DESIGN_PX)))
	return Vector2(width * type_ratio(), height)


func _clamp_tooltip_pos(pos: Vector2, tooltip_size: Vector2) -> Vector2:
	var view: Vector2 = get_viewport_rect().size
	var top_floor: float = Utils.TOP_BAR_HEIGHT + Utils.top_bar_growth() + 4.0 - global_position.y
	var left_floor: float = -global_position.x
	var placed := clamp_box(pos, tooltip_size, _mouse_position, view, top_floor, left_floor)
	var panels := _local_panels()
	var usual := Rect2(placed, tooltip_size)
	if (_avoid.size == Vector2.ZERO or not usual.intersects(_avoid)) and under_none(usual, panels):
		return placed
	return clear_of(placed, tooltip_size, _mouse_position, view, top_floor, left_floor, _avoid, panels)


static func clear_of(placed: Vector2, box: Vector2, mouse: Vector2, view: Vector2,
		top_floor: float, left_floor: float, avoid: Rect2, panels: Array = []) -> Vector2:
	"""Row PW: the hover box's place when its usual one would cover `avoid`
	(the order's tag) — the cursor's other three corners in turn, each held on
	the screen; the first that leaves the tag whole wins, else the usual place
	(a view too small for both: the box is the older word).

	Row FUN, FUN-5 (FUN5-22): and `panels`, the HUD that draws OVER the map —
	the press found the Bosphorus's box under the war list at 1600x900, its
	reason and its "Click" cut off. A box under a panel is not read at all, so
	the panels come first: the first place clear of the panels and the tag
	wins; else the first clear of the panels (the tag covered, the box read
	whole); else a corner slid out from under the panel that covers it —
	above it, beside it or below it, held on the screen and off the cursor;
	else the usual place."""
	var gap := 15.0
	var spots: Array = [placed,
		Vector2(mouse.x - gap - box.x, mouse.y + gap),      # below, left
		Vector2(mouse.x + gap, mouse.y - gap - box.y),      # above, right
		Vector2(mouse.x - gap - box.x, mouse.y - gap - box.y),   # above, left
	]
	var held: Array = [placed]
	for i in range(1, spots.size()):
		held.append(_held(spots[i] as Vector2, box, view, top_floor, left_floor))
	var tagged := avoid.size != Vector2.ZERO
	for at in held:
		if not (tagged and Rect2(at, box).intersects(avoid)) and under_none(Rect2(at, box), panels):
			return at
	if panels.is_empty():
		return placed
	for at in held:
		for rect in panels:
			var r := rect as Rect2
			if not Rect2(at, box).intersects(r):
				continue
			for slid in [Vector2(at.x, r.position.y - box.y - 4.0), Vector2(r.position.x - box.x - 4.0, at.y),
					Vector2(r.end.x + 4.0, at.y), Vector2(at.x, r.end.y + 4.0)]:
				var s := _held(slid as Vector2, box, view, top_floor, left_floor)
				if under_none(Rect2(s, box), panels) and not Rect2(s, box).has_point(mouse):
					return s
	return placed


static func _held(at: Vector2, box: Vector2, view: Vector2, top_floor: float, left_floor: float) -> Vector2:
	"""A place held whole on the screen: never above the top bar's floor, never
	past the left edge, never off the right or the bottom."""
	at.x = clampf(at.x, left_floor, maxf(left_floor, view.x - box.x))
	at.y = clampf(at.y, top_floor, maxf(top_floor, view.y - box.y - 4.0))
	return at


static func under_none(box: Rect2, panels: Array) -> bool:
	"""Row FUN, FUN-5 (FUN5-22): the box stands under none of the panels."""
	for rect in panels:
		if rect is Rect2 and box.intersects(rect as Rect2):
			return false
	return true


static func clamp_box(pos: Vector2, box: Vector2, mouse: Vector2, view: Vector2,
		top_floor: float, left_floor: float = 0.0) -> Vector2:
	"""Row PW (November 18, 2026 — the first playtest, at 5120x1440 and Interface
	Scale 1.8: a view 800 units tall): where the hover box stands. Below-right
	of the cursor; flipped above it where it would pass the bottom edge — and
	then, the half the old rule lacked, held WHOLE on the screen: never above
	`top_floor` (the top bar's strip covered a marshal's name and half his
	figures on any hover in the middle band of a short view) and never past
	the left edge. A box taller than the room stands at the floor and runs
	off the bottom, the lines a reader starts with kept."""
	if pos.x + box.x > view.x:
		pos.x = view.x - box.x
	if pos.y + box.y > view.y:
		pos.y = mouse.y - box.y - 5.0
	if pos.y < top_floor:
		# No room above the cursor either: as low as the screen lets it stand
		# (beside the cursor, which the x-shift above already cleared).
		pos.y = maxf(top_floor, view.y - box.y - 4.0)
	pos.x = maxf(pos.x, left_floor)
	return pos
