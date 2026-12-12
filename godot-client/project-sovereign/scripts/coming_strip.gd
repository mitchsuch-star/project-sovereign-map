extends PanelContainer

# Row FUN, Session FUN-4 "the turn diet" (December 8, 2026): the strip of what
# is coming (`docs/GAMEPLAY_REVIEW_2026_11_28.md` §5.1). One row of small chips
# on the main screen, each a clock the game keeps — a corps' march arriving, a
# priced letter's last turn, a league brewing, conquered land that rises unless
# held, a truce running out, the Congress deciding, the judgement — with the
# turns left on its face. Hover names it and when; a press opens where it is
# decided (`door_pressed` — the desk's own doors, `main._ic_open_door`).
#
# Every figure is the backend's (`coming.rows`, each read from the function the
# game ends it by); this script owns no rule. A sleeping system's rows never
# reach it (`main._fun4_take_the_turn` filters them by the reply's `wake`).
#
# FUN4-34 (M2's first blind reading, December 8): a chip says what it counts in
# words — the row's `face`, "History judges in 38 turns" — never a bare figure
# (the judgement's chip, a medal and "38", read as "the medal count"); the
# judgement wears the hourglass. The chips wrap where one line has no room
# (`main._fun4_fit_strip` gives the width: `natural_width`, `widest_chip`).

signal door_pressed(door: Dictionary)
# FUN4-51 (the press of December 8, at the player's 5120 x 1377 / 1.8): the
# chips have sorted — the caller fits the strip again (`main._fun4_fit_strip`).
# A flow container's minimum height is its LAST sort's, and the strip's
# `minimum_size_changed` fires only for a change against the minimum it last
# REPORTED: on turn 2 a fit read the height of a passing sort (the chips on
# two lines, for a moment narrower), the chips then sorted back onto one line,
# the minimum came back to the value it had last reported — no signal — and
# the strip stood twice as tall as its chips, an empty line under them, until
# something else fitted it. A fit after every sort reads the chips as they
# stand.
signal laid_out

const GLYPHS := {"letter": "letter", "march": "march", "rises": "stability", "league": "threat",
		"truce": "turn", "congress": "cabinet", "judged": "turn"}
const DOOR_WORDS := {
	"marshal": "Click — select him on the map",
	"envoys": "Click — the Envoys list",
	"court": "Click — this court in the Cabinet",
	"region": "Click — the province",
	# the truce's chip (review, Dec 8: it said "this war" of a truce)
	"war": "Click — this court in the Cabinet",
	"congress": "Click — the Congress of Paris",
	# the league's chip: who fears France, the threat figure's own door
	"balance": "Click — the Balance of Europe: which courts fear France",
}
const ICON_PX := 16

var _row: HFlowContainer
var _rows: Array = []
var _chips: Array = []


func _init() -> void:
	name = "ComingStrip"
	visible = false
	mouse_filter = Control.MOUSE_FILTER_STOP
	add_theme_stylebox_override("panel", Utils.leather_frame(Utils.FRAME_HUD, 5.0))
	_row = HFlowContainer.new()
	_row.name = "Chips"
	_row.add_theme_constant_override("h_separation", 4)
	_row.add_theme_constant_override("v_separation", 2)
	add_child(_row)
	_row.sort_children.connect(_on_chips_sorted)


func _on_chips_sorted() -> void:
	laid_out.emit()   # FUN4-51: the caller reads the strip as its chips now stand


func set_rows(rows: Array) -> void:
	"""The clocks to show, nearest first (the backend's order); [] hides the
	strip. A row the same as the one shown leaves its chip alone."""
	var kept: Array = []
	for row in rows:
		if row is Dictionary and str((row as Dictionary).get("line", "")) != "":
			kept.append((row as Dictionary).duplicate(true))
	if kept == _rows:
		return
	_rows = kept
	_rebuild()


func rows() -> Array:
	"""The rows shown now (read by the driven tests)."""
	return _rows.duplicate(true)


func natural_width() -> float:
	"""The strip's width with every chip on one line (its frame counted)."""
	var w := 0.0
	var n := 0
	for chip in _chips:
		if is_instance_valid(chip):
			w += (chip as Control).get_combined_minimum_size().x
			n += 1
	if n > 1:
		w += float(n - 1) * float(_row.get_theme_constant("h_separation"))
	return ceilf(w + _frame_width())


func widest_chip() -> float:
	"""The narrowest the strip can stand: its widest chip, in its frame."""
	var w := 0.0
	for chip in _chips:
		if is_instance_valid(chip):
			w = maxf(w, (chip as Control).get_combined_minimum_size().x)
	return ceilf(w + _frame_width())


func _frame_width() -> float:
	var box := get_theme_stylebox("panel")
	return 0.0 if box == null else box.get_margin(SIDE_LEFT) + box.get_margin(SIDE_RIGHT)


func chip_texts() -> Array:
	"""Each chip's face and hover, in order (read by the driven tests)."""
	var out: Array = []
	for chip in _chips:
		if is_instance_valid(chip):
			out.append({"text": (chip as Button).text, "tooltip": (chip as Button).tooltip_text})
	return out


func _rebuild() -> void:
	for chip in _chips:
		if is_instance_valid(chip):
			_row.remove_child(chip)
			(chip as Node).queue_free()
	_chips = []
	for i in range(_rows.size()):
		var row: Dictionary = _rows[i]
		var chip := Button.new()
		chip.name = "Clock%d" % i
		chip.flat = true
		chip.focus_mode = Control.FOCUS_NONE
		chip.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		var glyph := str(GLYPHS.get(str(row.get("kind", "")), "turn"))
		if ResourceLoader.exists(Utils.glyph(glyph)):
			chip.icon = load(Utils.glyph(glyph))
		chip.add_theme_constant_override("icon_max_width", ICON_PX)
		var turns := int(row.get("turns", 0))
		var face := str(row.get("face", ""))
		chip.text = face if face != "" else str(turns)
		var ink: Color = Utils.UI_WARNING if turns <= 1 else Utils.toned(Utils.UI_TEXT_DIM)
		for state in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
			chip.add_theme_color_override(state, ink if state == "font_color" else Utils.UI_GOLD_BRIGHT)
		for state in ["icon_normal_color", "icon_hover_color", "icon_pressed_color", "icon_focus_color"]:
			chip.add_theme_color_override(state, ink if state == "icon_normal_color" else Utils.UI_GOLD_BRIGHT)
		var door = row.get("door", {})
		var words := str(DOOR_WORDS.get(str(door.get("kind", "")) if door is Dictionary else "", ""))
		chip.tooltip_text = Utils.humanize_nation_keys_in_text(str(row.get("line", ""))) \
				+ ("\n" + words if words != "" else "")
		chip.pressed.connect(_on_chip_pressed.bind(i))
		_row.add_child(chip)
		_chips.append(chip)
	# FUN4-51: no `reset_size()` here — it shrank the strip to its widest chip
	# for a moment, and its chips sorted onto two lines in passing (the height
	# a fit then read). The strip's size is the caller's fit's, queued with
	# every refill (`main._fun4_apply_wake`).
	visible = not _rows.is_empty()


func _on_chip_pressed(i: int) -> void:
	if i < 0 or i >= _rows.size():
		return
	var door = (_rows[i] as Dictionary).get("door", {})
	if door is Dictionary and not (door as Dictionary).is_empty():
		door_pressed.emit((door as Dictionary).duplicate(true))
