extends VBoxContainer

# =============================================================================
# INK & IRON - The desk's three lines (row IC, November 19, 2026)
# =============================================================================
# THE PEACE, THE WAR, TO DECIDE - from the backend's one `desk` key
# (`backend/game_logic/today.py`): what the campaign is for, what each war is
# fought for, and the matters that want a word now.
#
#   full   the card at the map's top-left corner (the desk and the 32:9 column):
#          the two lines, then up to `shown` rows of TO DECIDE, each one sentence
#          and ONE door; "+n more" opens the rest. A small fold control puts the
#          card away to one line and brings it back.
#   line   the slim bar (the compact view), and the folded card: one line - how
#          many matters, and the first of them; its door is that row's.
#
# The control judges nothing and sends nothing: every press is the signal
# `door_pressed(door, row_id)` and the host (main.gd) opens the place. A row is
# a Button, so the keyboard reaches it (Tab / the arrows, Enter or Space); the
# small x beside it sets the row aside for the turn - on this client only (a
# saved key would close Take back). Text first: a matter that bites when the
# turn ends wears a word as well as a colour ("Urgent:").
# =============================================================================

signal door_pressed(door: Dictionary, row_id: String)
signal resized_by_content()
signal focus_released()   # the last row was set aside from the keyboard: the host takes the focus back

const BITES := 1          # the backend's tier for "bites when the turn ends"
# A word beside the colour (never colour alone). Row FUN, FUN-4 (December 8,
# 2026) — the user at play: "some items have ! in front of them". The blind
# readers had said it first ("the ! in front of a matter is not explained"),
# and a line under the rows that explained it (lever L2) did not do it: the
# row says it in plain words itself, here, on the End Turn list
# (`turn_end_list.gd` reads this one), and on the card's one line.
const MARK_BITES := "Urgent:"
const FOLD_FACE := "–"
const UNFOLD_FACE := "+"
const FOLD_TIP := "Put this card away (it stays one line)"
const UNFOLD_TIP := "Open the card: the peace, the war, and what wants your word"

var _mode := "full"
var _foldable := false
var _folded := false
var _desk: Dictionary = {}
var _turn := -1
var _aside := {}          # row id -> true, for `_turn` only
var _expanded := false
var _signature := ""

var _top: HBoxContainer = null
var _peace: Button = null
var _fold: Button = null
var _goal: Button = null       # row FUN, Session FUN-3: "NEXT GOAL — …" (the ladder's next rung)
var _score: Button = null      # row FUN, Session FUN-3: "IF JUDGED TODAY — …" (the turn-44 board)
var _war: Button = null
var _own: Button = null        # row IC, Session 3: "ON THEIR OWN — 1 of 2 · …"
var _envoys: Button = null     # row FUN, Session FUN-4: "ENVOYS (3) — Prussia … write. No answer is owed."
var _head: Button = null
var _rows_box: VBoxContainer = null
var _more: Button = null
var _line_row: HBoxContainer = null
var _line: Button = null
var _unfold: Button = null
var _row_buttons: Array = []   # [Button], the rows on show, in order


func _init() -> void:
	name = "DeskLines"
	add_theme_constant_override("separation", 1)
	visible = false
	_top = HBoxContainer.new()
	_top.name = "TopRow"
	_top.add_theme_constant_override("separation", 2)
	add_child(_top)
	_peace = _make_line("PeaceLine")
	_top.add_child(_peace)
	_fold = _make_corner("Fold", FOLD_FACE, FOLD_TIP)
	_fold.pressed.connect(_on_fold_pressed)
	_top.add_child(_fold)
	# Row FUN, Session FUN-3: the goal ladder's two lines under THE PEACE —
	# what to aim for next, and how the reign would be judged today. Each
	# rides `desk.peace.goal` / `desk.peace.score` (absent on a world with no
	# ladder: neither line shows, and the card is what it was).
	_goal = _make_line("GoalLine")
	_goal.visible = false
	_goal.pressed.connect(_on_goal_pressed)
	add_child(_goal)
	_score = _make_line("ScoreLine")
	_score.visible = false
	_score.focus_mode = Control.FOCUS_NONE
	add_child(_score)
	_war = _make_line("WarLine")
	add_child(_war)
	_own = _make_line("OwnLine")
	_own.focus_mode = Control.FOCUS_NONE
	_own.visible = false
	add_child(_own)
	# Row FUN, Session FUN-4 "the turn diet": the one Envoys line — the free
	# letters that wait in the Envoys list (`desk.envoys`; absent when none
	# waits). A letter that lapses with a price keeps its TO DECIDE row.
	_envoys = _make_line("EnvoysLine")
	_envoys.visible = false
	_envoys.pressed.connect(_on_line_pressed.bind("envoys"))
	add_child(_envoys)
	_head = _make_line("DecideHead")
	_head.focus_mode = Control.FOCUS_NONE
	_head.pressed.connect(_on_more_pressed)
	add_child(_head)
	_rows_box = VBoxContainer.new()
	_rows_box.name = "DecideRows"
	_rows_box.add_theme_constant_override("separation", 0)
	add_child(_rows_box)
	_more = _make_line("MoreRows")
	_more.pressed.connect(_on_more_pressed)
	add_child(_more)
	_line_row = HBoxContainer.new()
	_line_row.name = "LineRow"
	_line_row.add_theme_constant_override("separation", 2)
	add_child(_line_row)
	_line = _make_line("OneLine")
	_line.autowrap_mode = TextServer.AUTOWRAP_OFF
	_line.clip_text = true
	_line.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_line.pressed.connect(_on_one_line_pressed)
	_line_row.add_child(_line)
	_unfold = _make_corner("Unfold", UNFOLD_FACE, UNFOLD_TIP)
	_unfold.pressed.connect(_on_fold_pressed)
	_line_row.add_child(_unfold)
	_peace.pressed.connect(_on_line_pressed.bind("peace"))
	_war.pressed.connect(_on_line_pressed.bind("war"))


# ---------------------------------------------------------------- the API

func set_mode(mode: String) -> void:
	"""The desk's form: "line" on the slim bar, else "full"."""
	var want := "line" if mode == "line" else "full"
	if want == _mode:
		return
	_mode = want
	_rebuild()


func set_foldable(foldable: bool) -> void:
	"""The card may be put away to one line (never the slim bar's line: it is
	one line already)."""
	if foldable == _foldable:
		return
	_foldable = foldable
	if not foldable:
		_folded = false
	_rebuild()


func is_folded() -> bool:
	return _folded


func set_desk(desk, turn: int) -> void:
	"""The backend's `desk` payload for `turn` (null or {} hides the lines). A
	new turn lets every set-aside row back; a payload that changes nothing on
	show rebuilds nothing (no hover or focus lost to a refresh)."""
	var d: Dictionary = desk if desk is Dictionary else {}
	if turn != _turn:
		_turn = turn
		_aside.clear()
		_expanded = false
	var sig := JSON.stringify(d) + "|" + str(_turn)
	if sig == _signature:
		return
	_signature = sig
	_desk = d
	_rebuild()


func set_aside(row_id: String) -> void:
	"""Set one row aside for this turn (this client only)."""
	if row_id == "":
		return
	_aside[row_id] = true
	_rebuild()


func rows() -> Array:
	"""The TO DECIDE rows still standing (those set aside left out), in order."""
	var out: Array = []
	var all = _desk.get("decide", [])
	if not (all is Array):
		return out
	for r in all:
		if r is Dictionary and not _aside.has(str(r.get("id", ""))):
			out.append(r)
	return out


func shown_ids() -> Array:
	"""The ids of the rows on show now, in order (read by the driven tests)."""
	var out: Array = []
	for b in _row_buttons:
		if is_instance_valid(b) and b.visible:
			out.append(str(b.get_meta("row_id", "")))
	return out


func texts() -> Dictionary:
	"""What the lines say now (read by the driven tests)."""
	var shown: Array = []
	for b in _row_buttons:
		if is_instance_valid(b) and b.visible:
			shown.append(str(b.text))
	var one := _one_line()
	return {"peace": _peace.text if (not one and _peace.visible) else "", "war": _war.text if _war.visible else "",
			"goal": _goal.text if _goal.visible else "", "score": _score.text if _score.visible else "",
			"head": _head.text if _head.visible else "", "rows": shown,
			"more": _more.text if _more.visible else "", "line": _line.text if one else "",
			"mode": _mode, "folded": _folded,
			"own": _own.text if _own.visible else "",
			"envoys": _envoys.text if _envoys.visible else ""}


func first_row_button() -> Button:
	for b in _row_buttons:
		if is_instance_valid(b) and b.visible:
			return b
	return null


# ---------------------------------------------------------------- building

func _make_line(node_name: String) -> Button:
	var b := Button.new()
	b.name = node_name
	b.flat = true
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b.theme_type_variation = &"CaptionButton"
	b.focus_mode = Control.FOCUS_ALL
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.add_theme_color_override("font_color", Utils.toned(Utils.UI_TEXT_DIM))
	b.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
	b.add_theme_color_override("font_focus_color", Utils.UI_GOLD_BRIGHT)
	return b


func _make_corner(node_name: String, face: String, tip: String) -> Button:
	var b := Button.new()
	b.name = node_name
	b.flat = true
	b.text = face
	b.tooltip_text = tip
	b.focus_mode = Control.FOCUS_NONE
	b.theme_type_variation = &"CaptionButton"
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	b.add_theme_color_override("font_color", Utils.toned(Utils.UI_TEXT_DIM))
	b.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
	return b


# IC3-N1's sibling (row FR, Session FR-1, November 23, 2026 — the blind readers
# did not know the chips under the line were buttons that write): a row whose
# door WRITES an order on the command line (his renewed exact order, his own
# proposal — `main._ic_open_door`) says so before the press, as the chips do.
const PRESS_WORDS := "Press to go to it."
const PRESS_WRITES_WORDS := "Press to go to it — his order is written into your sentence on the line; nothing is sent until you press Enter."


static func press_words(door) -> String:
	if door is Dictionary and str((door as Dictionary).get("line", "")) != "" \
			and str((door as Dictionary).get("kind", "")) in ["line", "marshal"]:
		return PRESS_WRITES_WORDS
	return PRESS_WORDS


func _has_door(part) -> bool:
	if not (part is Dictionary):
		return false
	var door = (part as Dictionary).get("door", {})
	return door is Dictionary and not (door as Dictionary).is_empty()


func _door_face(b: Button, has_door: bool) -> void:
	"""A line with no door is a sentence, not a button: no hand, no stop for Tab."""
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND if has_door else Control.CURSOR_ARROW
	b.focus_mode = Control.FOCUS_ALL if has_door else Control.FOCUS_NONE


func _tone_color(tone: String) -> Color:
	match tone:
		"bad":
			return Color.html("#" + Utils.COLOR_ERROR)
		"good":
			return Color.html("#" + Utils.COLOR_SUCCESS)
	return Utils.toned(Utils.UI_TEXT_DIM)


func _one_line() -> bool:
	return _mode == "line" or _folded


func _rebuild() -> void:
	for b in _row_buttons:
		if is_instance_valid(b):
			var holder: Node = (b as Button).get_parent()
			if holder != null and holder.get_parent() == _rows_box:
				_rows_box.remove_child(holder)
				holder.queue_free()
	_row_buttons.clear()
	var peace = _desk.get("peace", {})
	var war = _desk.get("war", {})
	var peace_text := str(peace.get("text", "")) if peace is Dictionary else ""
	var war_text := str(war.get("text", "")) if war is Dictionary else ""
	var goal := _goal_part()
	var board := _score_part()
	var goal_text := str(goal.get("line", ""))
	var standing := rows()
	var envoys = _desk.get("envoys", {})
	var envoys_text := str(envoys.get("text", "")) if envoys is Dictionary else ""
	if _desk.is_empty() or (peace_text == "" and war_text == "" and goal_text == "" and standing.is_empty()
			and envoys_text == ""):
		visible = false
		_goal.visible = false
		_score.visible = false
		_envoys.visible = false
		resized_by_content.emit()
		return
	visible = true
	var one_line := _one_line()
	_top.visible = not one_line
	_peace.visible = peace_text != ""
	_fold.visible = _foldable
	_goal.visible = not one_line and goal_text != ""
	_score.visible = not one_line and str(board.get("line", "")) != ""
	_war.visible = not one_line and war_text != ""
	_head.visible = not one_line and not standing.is_empty()
	_rows_box.visible = not one_line and not standing.is_empty()
	_line_row.visible = one_line
	_unfold.visible = _foldable and _folded
	if one_line:
		_more.visible = false
		_own.visible = false    # the review, IC3-V: the one-line desk carries no own line
		_envoys.visible = false   # FUN-4: the top bar's Envoys (n) says it on the one-line desk
		_fill_one_line(peace_text, war_text, standing)
		resized_by_content.emit()
		return
	_peace.text = "THE PEACE — " + peace_text
	_peace.tooltip_text = str(peace.get("hint", "")) if peace is Dictionary else ""
	_peace.add_theme_color_override("font_color", _tone_color(str(peace.get("tone", "")) if peace is Dictionary else ""))
	_door_face(_peace, _has_door(peace))
	if _goal.visible:
		_goal.text = GOAL_HEAD + goal_text
		var goal_tip := str(goal.get("hint", ""))
		if _has_door(goal):
			goal_tip = (goal_tip + "\n" if goal_tip != "" else "") + press_words(goal.get("door", {}))
		_goal.tooltip_text = goal_tip
		_door_face(_goal, _has_door(goal))
	if _score.visible:
		_score.text = str(board.get("head", "IF JUDGED TODAY")) + " — " + str(board.get("line", ""))
		_score.tooltip_text = str(board.get("hint", ""))
		_door_face(_score, false)
	_war.text = "THE WAR — " + war_text
	_war.tooltip_text = str(war.get("hint", "")) if war is Dictionary else ""
	_door_face(_war, _has_door(war))
	_fill_own()
	_fill_envoys()
	var limit := int(_desk.get("shown", 3))
	var show_n := standing.size() if _expanded else mini(limit, standing.size())
	_head.text = "TO DECIDE — %s · press one to go to it" % Utils.plural(standing.size(), "matter")
	_head.tooltip_text = "What wants your word now, the most pressing first. Press a row to go to it."
	_head.add_theme_color_override("font_color", Utils.UI_GOLD)
	for i in show_n:
		_rows_box.add_child(_make_row(i, standing[i]))
	var hidden: int = standing.size() - show_n + int(_desk.get("more", 0))
	_more.visible = hidden > 0 or (_expanded and standing.size() > limit)
	if hidden > 0:
		_more.text = "    + %d more" % hidden
		_more.tooltip_text = "Show every matter"
	else:
		_more.text = "    show fewer"
		_more.tooltip_text = "Show the first %d only" % limit
	resized_by_content.emit()


func _fill_own() -> void:
	"""Row IC, Session 3 (§4): "ON THEIR OWN — 1 of 2" while a man is on his
	own. Row IC, Session 4b — the user's "He moves at turn start": the line
	says what each man DID as this turn opened ("this turn: Ney struck Mack at
	Swabia"), every man's on the hover — never what he will do."""
	var own = _desk.get("own", {})
	var done = own.get("this_turn", []) if own is Dictionary else []
	if not (own is Dictionary) or int(own.get("n", 0)) <= 0 or not (done is Array):
		_own.visible = false
		return
	var first := ""
	var all := PackedStringArray()
	for r in done:
		if r is Dictionary:
			all.append(str(r.get("line", "")))
			if first == "":
				first = str(r.get("line", "")).trim_prefix("This turn: ")
	var head := "ON THEIR OWN — %d of the %d you may have" % [int(own.get("n", 0)), int(own.get("of", 1))]
	# Row IC, Session 3b: an army's commander is counted ONCE — the line says
	# how many follow him.
	var army = own.get("army", {})
	if army is Dictionary and str(army.get("name", "")) != "":
		var behind := int(army.get("followers", 0))
		head += (" · the " + str(army.get("name", "")) + ", "
			+ ("nobody following yet" if behind == 0 else (
				"1 man following" if behind == 1 else (str(behind) + " men following"))))
	_own.text = (head + " · this turn: " + first) if first != "" else (head + " · they move as each turn opens")
	# (round 2 of the blind reading: "1 of 1" never said how to raise it)
	var said := "\n".join(all) if not all.is_empty() else "Each of them makes his move as the turn opens, before you give orders; the morning report says what he did."
	_own.tooltip_text = said + "\n\nThe laws raise the count: the Grand Quartier Général," + " then the Emperor's Aides-de-Camp, one more each."
	_own.visible = not _one_line()


func _fill_envoys() -> void:
	"""Row FUN, Session FUN-4: "ENVOYS (3) — Prussia, Austria and Portugal
	write. No answer is owed." — pressed, the Envoys list opens; the hover says
	what they ask and what leaving them costs."""
	var part = _desk.get("envoys", {})
	var text := str(part.get("text", "")) if part is Dictionary else ""
	if text == "" or _one_line():
		_envoys.visible = false
		return
	_envoys.text = "ENVOYS (%d) — %s" % [int(part.get("n", 0)), text]
	var tip := str(part.get("more", ""))
	if _has_door(part):
		tip = (tip + "\n" if tip != "" else "") + press_words(part.get("door", {}))
	_envoys.tooltip_text = tip
	_door_face(_envoys, _has_door(part))
	_envoys.visible = true


static func urgent_word(row) -> String:
	"""The word a matter that bites when the turn ends wears in front of its
	line ("Urgent: "), or nothing (FUN-4 — on the card, its one line, and the
	End Turn list: `turn_end_list.gd`)."""
	return (MARK_BITES + " ") if row is Dictionary and int((row as Dictionary).get("tier", 0)) == BITES else ""


func _make_row(index: int, row: Dictionary) -> Control:
	var holder := HBoxContainer.new()
	holder.name = "Row%d" % (index + 1)
	holder.add_theme_constant_override("separation", 2)
	var b := Button.new()
	b.name = "Matter"
	b.flat = true
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b.focus_mode = Control.FOCUS_ALL
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var bites := int(row.get("tier", 0)) == BITES
	b.text = "%d. %s%s" % [index + 1, urgent_word(row), str(row.get("text", ""))]
	var more := str(row.get("more", ""))
	# Row IC, Session 4 (IC-13): a letter-following man's own line rides the
	# hover, after the row's own words (the row's one line stays as it was)
	var voiced := VoiceLine.plain_text(str(row.get("speaker", "")), str(row.get("says", "")))
	if voiced != "":
		more = (more + "\n" if more != "" else "") + voiced
	b.tooltip_text = (more + "\n" if more != "" else "") + press_words(row.get("door", {}))
	var ink := Color.html("#" + Utils.COLOR_WARNING) if bites else Utils.toned(Utils.UI_TEXT_DIM)
	b.add_theme_color_override("font_color", ink)
	b.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
	b.add_theme_color_override("font_focus_color", Utils.UI_GOLD_BRIGHT)
	b.set_meta("row_id", str(row.get("id", "")))
	b.set_meta("door", row.get("door", {}))
	b.pressed.connect(_on_row_pressed.bind(b))
	b.gui_input.connect(_on_row_gui_input.bind(b))
	holder.add_child(b)
	# Row IC, Session 3 (§4): a row with more than one door (the jealous man's:
	# [Give him an order] [Set him on his own]) shows each as a small button.
	var doors = row.get("doors", [])
	if doors is Array:
		for d in doors:
			if not (d is Dictionary) or str(d.get("label", "")) == "":
				continue
			var extra := _make_corner("Door_" + str(d.get("label", "")).replace(" ", "_"),
				str(d.get("label", "")), str(d.get("label", "")))
			extra.pressed.connect(func(): door_pressed.emit(d.get("door", {}), str(row.get("id", ""))))
			holder.add_child(extra)
	var x := _make_corner("SetAside", "×", "Set this aside for the turn (Delete on the row)")
	x.pressed.connect(set_aside.bind(str(row.get("id", ""))))
	holder.add_child(x)
	_row_buttons.append(b)
	return holder


func _fill_one_line(peace_text: String, war_text: String, standing: Array) -> void:
	if standing.is_empty():
		# no matter stands: the next goal where the ladder is authored (row
		# FUN, Session FUN-3); else the aim — or, on a board with no Congress,
		# the war
		var goal := _goal_part()
		if str(goal.get("line", "")) != "":
			_line.text = GOAL_HEAD + str(goal.get("line", ""))
			# the review, lane 2: the folded line keeps the board and says the press
			var tip := str(goal.get("hint", ""))
			var board := _score_part()
			if str(board.get("line", "")) != "":
				tip += "\n\n" + str(board.get("head", "IF JUDGED TODAY")) + " — " + str(board.get("line", ""))
			if _has_door(goal):
				tip += "\n" + press_words(goal.get("door", {}))
			_line.tooltip_text = tip
			_line.set_meta("row", {})
			_line.set_meta("which", "goal")
			_line.add_theme_color_override("font_color", Utils.toned(Utils.UI_TEXT_DIM))
			return
		var which := "peace" if peace_text != "" else "war"
		_line.text = ("THE PEACE — " + peace_text) if which == "peace" else ("THE WAR — " + war_text)
		_line.tooltip_text = peace_text if which == "peace" else war_text
		_line.set_meta("row", {})
		_line.set_meta("which", which)
		_line.add_theme_color_override("font_color", Utils.toned(Utils.UI_TEXT_DIM))
		return
	var first: Dictionary = standing[0]
	# FUN-4 (December 8, 2026): the one line says a matter is urgent in words, as
	# the card's rows do — it was told by its colour alone
	_line.text = "TO DECIDE (%d) — %s" % [standing.size(), urgent_word(first) + str(first.get("text", ""))]
	var tip := PackedStringArray()
	for i in standing.size():
		tip.append("%d. %s" % [i + 1, urgent_word(standing[i]) + str((standing[i] as Dictionary).get("text", ""))])
		var said := VoiceLine.plain_text(str((standing[i] as Dictionary).get("speaker", "")),
				str((standing[i] as Dictionary).get("says", "")))
		if said != "":
			tip.append("    " + said)
	# Row FUN, Session FUN-3 (pressed at 1600×900, scale 2.0): the slim bar's one
	# line shows TO DECIDE while a matter stands, so its hover carries the next
	# goal and the board — they are never out of reach on a small window.
	var next_goal := _goal_part()
	if str(next_goal.get("line", "")) != "":
		tip.append("")
		tip.append(GOAL_HEAD + str(next_goal.get("line", "")))
		var next_board := _score_part()
		if str(next_board.get("line", "")) != "":
			tip.append(str(next_board.get("head", "IF JUDGED TODAY")) + " — " + str(next_board.get("line", "")))
	_line.tooltip_text = "\n".join(tip)
	_line.set_meta("row", first)
	var bites := int(first.get("tier", 0)) == BITES
	_line.add_theme_color_override("font_color",
			Color.html("#" + Utils.COLOR_WARNING) if bites else Utils.toned(Utils.UI_TEXT_DIM))


# ---------------------------------------------------------------- the presses

func _on_line_pressed(which: String) -> void:
	if which == "goal":
		_on_goal_pressed()
		return
	var part = _desk.get(which, {})
	if part is Dictionary and part.get("door", {}) is Dictionary and not (part.get("door", {}) as Dictionary).is_empty():
		door_pressed.emit(part.get("door", {}), which)


# ---------------------------------------------------------------- the goal ladder (row FUN, Session FUN-3)

const GOAL_HEAD := "NEXT GOAL — "


func _goal_part() -> Dictionary:
	"""`desk.peace.goal` — {} where no ladder is authored."""
	var peace = _desk.get("peace", {})
	var goal = peace.get("goal", {}) if peace is Dictionary else {}
	return goal if goal is Dictionary else {}


func _score_part() -> Dictionary:
	"""`desk.peace.score` — {} where no ladder is authored."""
	var peace = _desk.get("peace", {})
	var board = peace.get("score", {}) if peace is Dictionary else {}
	return board if board is Dictionary else {}


func _on_goal_pressed() -> void:
	var goal := _goal_part()
	var door = goal.get("door", {})
	if door is Dictionary and not (door as Dictionary).is_empty():
		door_pressed.emit(door, "goal")


func _on_row_pressed(b: Button) -> void:
	var door = b.get_meta("door", {})
	if door is Dictionary and not (door as Dictionary).is_empty():
		door_pressed.emit(door, str(b.get_meta("row_id", "")))


func _on_row_gui_input(event: InputEvent, b: Button) -> void:
	var key := event as InputEventKey
	if key != null and key.pressed and not key.echo and key.keycode == KEY_DELETE:
		accept_event()
		# The row goes and the keyboard must not go with it (the review: the
		# focus fell to nothing): the row that takes its place holds it, or
		# the last one, or - with none left - the host takes it back.
		var at: int = _row_buttons.find(b)
		set_aside(str(b.get_meta("row_id", "")))
		var next: Button = null
		for i in range(_row_buttons.size()):
			if is_instance_valid(_row_buttons[i]) and (next == null or i <= at):
				next = _row_buttons[i]
		if next != null and next.is_visible_in_tree():
			next.grab_focus()
		else:
			focus_released.emit()


func _on_one_line_pressed() -> void:
	var row = _line.get_meta("row", {})
	if row is Dictionary and (row as Dictionary).get("door", {}) is Dictionary \
			and not ((row as Dictionary).get("door", {}) as Dictionary).is_empty():
		door_pressed.emit((row as Dictionary).get("door", {}), str((row as Dictionary).get("id", "")))
	else:
		_on_line_pressed(str(_line.get_meta("which", "peace")))


func _on_more_pressed() -> void:
	_expanded = not _expanded
	_rebuild()


func _on_fold_pressed() -> void:
	_folded = not _folded
	_rebuild()
