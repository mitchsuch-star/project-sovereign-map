extends Control
# Row FUN, Session FUN-B2 — "the order of battle and the hand": the panel that
# stands under the field while a key battle waits for the player.
#
# Three faces. THE CARD, before the first hour: each corps on one line with its
# four places (left, centre, right, reserve), the plan, the staff's warnings,
# and Fight · Leave it to <lead> · Call it off. The card EXCHANGES PLACES: the
# places are the ones the army was deployed in, and a corps given a place
# changes with the corps that holds it; the Guard stays held back; a place no
# corps holds cannot be taken (the game's own rule — `battle_field._seat`).
# A STOP, after the third and the sixth hour: the battle's words as buttons
# (a word that needs a wing asks for the wing next — a button, or a click on
# that third of the field), the words already given there, then Break off ·
# Leave the rest to <lead> · Go on. A ROUND, while hours play: the order of
# battle as it stands (each corps, where it is, what its commander does).
#
# A VIEW ONLY. It shows what the game sent (`battle_hand`) and says what was
# pressed (`act`); it asks the game nothing itself — the window's owner sends.
# Every button says what it will do before it is pressed: on its hover and its
# focus the line under the buttons reads it out (golden rule 11).

signal act(body: Dictionary)
signal speed_asked            # the battle's speed button, when it stands on this panel (a small window)

const PLACES := ["left", "centre", "right", "reserve"]
const PLACE_WORDS := {"left": "Left", "centre": "Centre", "right": "Right", "reserve": "Reserve"}
const BUTTON_H := 30.0
const NAME_W := 240.0
const NARROW_W := 900.0       # under this width the rows narrow: shorter names, no line beside the places
const NAME_W_NARROW := 150.0
const PLACE_W := 76.0         # a place's button on a panel that is not narrow
# FUN-B5: what the few guns each corps brings do (the gun corps' rows say their own)
const OWN_GUNS_SAY := "they fire at the enemy in front of them and shake him."
# FUN-B5: a card too full for its room stands CLOSE — this much room above and
# below the words of each of its rows' buttons (the faces' own is three times it)
const CLOSE_PAD := 2.0
const WARNING_GAP := 28       # ... and its warnings stand two to a line, this far apart
# The word in front of each of the staff's warnings — a word beside the colour
# (never colour alone). Row FUN, FUN-4 (December 8, 2026), the user at play:
# "some items have ! in front of them" — the mark was a bare "!".
const WARNING_WORD := "Warning:"

var _block: Dictionary = {}
var _state := ""              # "card", "stop", "wing" (a word asks which wing) or "round"
var _busy := false
var _seats: Dictionary = {}   # corps -> place: the card as the player has it now
var _guns: Dictionary = {}    # FUN-B5: gun corps -> place (a part, or "edge": next door), where the card asks
var _weight := ""
var _mode := ""
var _kind: Dictionary = {}    # the word whose wing is being asked
var _narrow := false          # the panel is narrow: its rows are laid for it
var _tight := false           # the room is short: the help takes one line
var _close := false           # FUN-B5: the card is too full for its room even so: its rows stand close
var _first := false           # FUNB6-27: ... and too full even close: its rows scroll, the staff's warnings first
var _close_for := ""          # ... the card, the width and the room that was decided for
var _card_no := 0             # ... (a count of the cards the game has sent)
var _low_faces: Dictionary = {}   # ... a button's face -> the same face with less room above and below
var _fit_w := 0.0             # the width the rows were last laid for
var _status_line := ""
var _status_rows: Array = []
var _speed_words := ""        # the battle's speed, as the field words it ("Speed ×1")
var _voice: Font = null
var _secondary: Array = []    # [normal, hover] faces for a secondary button

var _plate: PanelContainer
var _scroll: ScrollContainer
var _rows: VBoxContainer
var _head: Label
var _purse: Label
var _help: Label
var _foot: HBoxContainer      # the answers (Fight, Go on, ...), set to the right
var _tools: HBoxContainer     # on a small window: the battle's speed and the skip hint, set to the left
var _speed: Button = null
var _hint: Label = null
var _numbered: Array = []     # the buttons the digit keys press, in order
var _primary: Button = null


func setup(voice: Font, normal_face: StyleBox, hover_face: StyleBox) -> void:
	"""The window's own voice font and the face of its secondary buttons."""
	_voice = voice
	_secondary = [normal_face, hover_face]
	if _plate != null:
		return
	mouse_filter = Control.MOUSE_FILTER_STOP
	_plate = PanelContainer.new()
	var face := StyleBoxFlat.new()
	face.bg_color = Utils.UI_POPUP_BG
	face.border_color = Utils.UI_GOLD
	face.set_border_width_all(1)
	face.set_content_margin_all(8)
	_plate.add_theme_stylebox_override("panel", face)
	add_child(_plate)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	_plate.add_child(box)
	var top := HBoxContainer.new()
	box.add_child(top)
	_head = _label(top, "", &"Lead", Utils.UI_GOLD_BRIGHT)
	_head.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_purse = _label(top, "", &"Lead", Utils.UI_GOLD)
	_scroll = ScrollContainer.new()
	# UI6-X22 (every scripted scroll): the bar's room is kept whether or not it
	# shows, so no row's width follows the bar
	_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_RESERVE
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	box.add_child(_scroll)
	_rows = VBoxContainer.new()
	_rows.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_rows.add_theme_constant_override("separation", 3)
	_scroll.add_child(_rows)
	# what the button under the cursor will do: two lines' room, always — and
	# never more (a wrapping label that has no width yet asks a line for every
	# word; seen in the first frame at 5120x1440: the card stood taller than the
	# window and its own Fight was off the screen)
	_help = _label(box, "", &"Caption", Utils.UI_GOLD_BRIGHT)
	_help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_help.max_lines_visible = 2
	_help.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_help.custom_minimum_size = Vector2(0.0, 38.0)
	var last := HBoxContainer.new()
	last.add_theme_constant_override("separation", 8)
	box.add_child(last)
	_tools = HBoxContainer.new()
	_tools.add_theme_constant_override("separation", 8)
	last.add_child(_tools)
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	last.add_child(gap)
	_foot = HBoxContainer.new()
	_foot.alignment = BoxContainer.ALIGNMENT_END
	_foot.add_theme_constant_override("separation", 8)
	last.add_child(_foot)


func _label(parent: Node, text: String, variation: StringName, color: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.theme_type_variation = variation
	l.add_theme_color_override("font_color", color)
	if _voice != null:
		l.add_theme_font_override("font", _voice)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(l)
	return l


func _button(parent: Node, text: String, does: String, pressed: Callable,
		primary := false, enabled := true, why := "") -> Button:
	"""A button that says what it will do: `does` on its hover and its focus,
	and — where it cannot be pressed — why not."""
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0.0, BUTTON_H)
	b.focus_mode = Control.FOCUS_ALL
	if primary:
		b.theme_type_variation = &"PrimaryButton"
	elif _secondary.size() == 2 and _secondary[0] != null:
		b.add_theme_color_override("font_color", Utils.UI_GOLD)
		b.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
		b.add_theme_color_override("font_pressed_color", Utils.UI_GOLD_BRIGHT)
		b.add_theme_color_override("font_disabled_color", Utils.UI_DISABLED_TEXT)
		b.add_theme_stylebox_override("normal", _secondary[0])
		b.add_theme_stylebox_override("hover", _secondary[1])
	var said: String = does if enabled else (why if why != "" else does)
	b.tooltip_text = said
	b.disabled = not enabled or _busy
	b.set_meta("says", said)
	b.set_meta("can", enabled)
	b.mouse_entered.connect(_say.bind(said))
	b.focus_entered.connect(_say.bind(said))
	if enabled:
		b.pressed.connect(pressed)
	parent.add_child(b)
	return b


func _choose(b: Button, on: bool) -> void:
	"""Mark a button as the one chosen of its row (a corps' place, the plan):
	a solid gold face with dark words — seen in the first frames, the engine's
	own pressed face (dark, white words) was too faint to find at a glance."""
	b.set_meta("on", on)
	if not on:
		return
	var face := StyleBoxFlat.new()
	face.bg_color = Utils.UI_GOLD
	face.border_color = Utils.UI_GOLD_BRIGHT
	face.set_border_width_all(1)
	face.set_content_margin_all(4)
	if _close and _state == "card":
		face.content_margin_top = CLOSE_PAD
		face.content_margin_bottom = CLOSE_PAD
	for state in ["normal", "hover", "pressed", "focus"]:
		b.add_theme_stylebox_override(state, face)
	for state in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		b.add_theme_color_override(state, Utils.UI_POPUP_BG)


func _say(text: String) -> void:
	_help.text = text


func _clear(node: Node) -> void:
	for child in node.get_children():
		node.remove_child(child)
		child.queue_free()


# ─────────────────────────────────────────────────────────────────────────────
# What the window's owner calls
# ─────────────────────────────────────────────────────────────────────────────

func state() -> String:
	return _state


func is_asking_wing() -> bool:
	"""A word has been chosen and waits for its wing."""
	return _state == "wing" and not _busy


func show_card(block: Dictionary) -> void:
	_block = block
	_state = "card"
	_busy = false
	_card_no += 1                # FUN-B5: a card the game sent is laid open, and `fit` decides if it must stand close
	_close = false
	_first = false
	_seats.clear()
	for corps in block.get("corps", []):
		if corps is Dictionary:
			_seats[str(corps.get("name", ""))] = str(corps.get("seat", ""))
	# FUN-B5: the place of each gun corps the card asks about (one with a choice)
	_guns.clear()
	for gun in block.get("guns", []):
		if gun is Dictionary and gun.get("choices", []) is Array \
				and not (gun.get("choices", []) as Array).is_empty():
			_guns[str(gun.get("name", ""))] = str(gun.get("place", ""))
	var plan = block.get("plan", {})
	_weight = str((plan as Dictionary).get("weight", "")) if plan is Dictionary else ""
	_mode = str((plan as Dictionary).get("mode", "")) if plan is Dictionary else ""
	_lay_card()


func show_stop(block: Dictionary) -> void:
	_block = block
	_state = "stop"
	_busy = false
	_close = false
	_first = false
	_kind = {}
	_lay_stop()


func show_status(line: String, rows: Array) -> void:
	"""Hours are playing: nothing to press. The order of battle as it stands —
	each corps, where it is and what its commander does this hour — and one
	line that says how far the battle goes before it stops again."""
	_state = "round"
	_busy = false
	_close = false
	_first = false
	_kind = {}
	_clear(_foot)
	_numbered.clear()
	_primary = null
	_head.text = "THE BATTLE GOES ON"
	_purse.text = _points_words() if not _block.is_empty() else ""
	_help.text = line
	_status_line = line
	if _hint != null:
		_hint.text = "click anywhere to skip ▸"
	set_status(rows)


func set_status(rows: Array) -> void:
	"""The hour's own rows (the face stays; only what each corps does changes)."""
	if _state != "round":
		return
	_status_rows = rows
	_clear(_rows)
	for row in rows:
		if not (row is Dictionary):
			continue
		var line := HBoxContainer.new()
		line.add_theme_constant_override("separation", 6)
		_rows.add_child(line)
		var who := _label(line, str(row.get("who", "")), &"Caption", Utils.UI_GOLD_BRIGHT)
		who.custom_minimum_size = Vector2(_name_w() + (60.0 if _narrow else 0.0), BUTTON_H)
		who.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		who.clip_text = true
		var does := _label(line, str(row.get("does", "")), &"Caption", Utils.UI_GOLD)
		does.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		does.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		# (the review: "Comes up on your right in the fifth hour, and is hel" — with
		# the road and a gift a row's words are long, and none may be cut off)
		does.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		does.custom_minimum_size = Vector2(60.0, 0.0)


func set_tools(speed_words: String, hint: String) -> void:
	"""On a small window the battle's bottom row stands here: its speed button
	and the skip hint ("" for none — the field keeps them under itself)."""
	if speed_words == "":
		if _speed != null:
			_clear(_tools)
			_speed = null
			_hint = null
		return
	if _speed == null:
		_speed = Button.new()
		_speed.custom_minimum_size = Vector2(0.0, BUTTON_H)
		_speed.tooltip_text = "How fast the battle plays: ×1 or ×2."
		_speed.set_meta("says", _speed.tooltip_text)
		_speed.set_meta("can", true)
		_speed.set_meta("tool", true)
		_speed.pressed.connect(func(): speed_asked.emit())
		_tools.add_child(_speed)
		_hint = _label(_tools, "", &"Caption", Utils.UI_GOLD)
	_speed_words = speed_words
	_show_speed()
	_hint.text = hint if _state == "round" else ""


func set_speed_words(words: String) -> void:
	_speed_words = words
	_show_speed()


func _show_speed() -> void:
	"""The speed button's words — its figure alone on a narrow panel (the
	answers' row ran off a small window's edge with text at 130 %)."""
	if _speed == null:
		return
	_speed.text = ("×2" if "2" in _speed_words else "×1") if _narrow else _speed_words


func set_busy(on: bool) -> void:
	"""A request is on its way: nothing can be pressed until its answer."""
	_busy = on
	for b in _all_buttons(self):
		if bool((b as Button).get_meta("tool", false)):
			continue                 # the speed is no answer: it stays open
		(b as Button).disabled = on or not bool((b as Button).get_meta("can", true))


func refuse(message: String) -> void:
	"""The game would not take the answer: say why, and let him press again."""
	set_busy(false)
	_help.text = message


func pick_part(part: String) -> bool:
	"""The wing a chosen word goes to, named by a click on the field. True when
	the click was this panel's to take (a word is waiting for its wing)."""
	if not is_asking_wing():
		return false
	for row in _kind.get("parts", []):
		if row is Dictionary and str(row.get("part", "")) == part:
			if int(row.get("ok", 0)) == 1:
				_on_word(str(row.get("word", "")), part)
			else:
				_say(str(row.get("why", "")))
			return true
	return true


func fit(width: float, room: float) -> void:
	"""Lay the panel for this width and this room: on a narrow window its rows
	narrow (seen at 1600x900 with the interface at 200 %: the plan's row ran
	off the window's edge and took Fight with it); where the room is short the
	help takes one line, so a row more is in view; and where not even one row
	would show beside it the help line is let go (every button keeps what it
	says as its tooltip)."""
	if _plate == null:
		return
	var narrow: bool = width < NARROW_W
	var was_tight: bool = _tight
	# (the card's rows are laid FOR a width: a corps' line stands beside its
	# buttons where it fits and under them where it does not)
	var resized: bool = absf(width - _fit_w) > 0.5
	_fit_w = width
	# FUN-B5 — a card too full for its room stands CLOSE. Seen at 1600x900: the
	# day of seven corps (six, and the gun corps) with two warnings asked 531 px
	# of the 476 it had, and its warnings were under the fold. Such a card sets
	# the buttons of its rows lower and its warnings two to a line: every word
	# stays, and nothing scrolls. Decided ONCE for a card, a width and a room, on
	# the card laid open for them — never off the rows as they happen to stand
	# (a card that changed its rows for its room and was measured again would
	# change them back).
	var laid := false
	if _state == "card" and not _busy:
		var asked := "%s|%.1f|%.1f|%d" % [str(narrow), width, room, _card_no]
		if asked != _close_for:
			_close_for = asked
			if _close or _first or narrow != _narrow or resized:
				_narrow = narrow
				_close = false
				_first = false
				_show_speed()
				_lay_card()
			_tight = true                # (the help gives way first: measured with it on one line)
			_help.visible = true
			if wanted_height(width) > room + 0.5:
				_close = true
				_lay_card()
				# FUNB6-27 (row FUN, FUN-B6, December 7) — a card too full for its room
				# even close. Seen at 1600x900 with text at 130 %: the day of six corps
				# and two gun corps asked 574 px of the 472 the field's fair third
				# leaves it, and its plan and both warnings lay under the fold. Its rows
				# scroll (the window is too small for the card and the field's fair
				# share: the field's own rule); the staff's warnings stand FIRST in
				# them, where the card opens, so none is under the fold.
				if wanted_height(width) > room + 0.5:
					_first = true
					_lay_card()
			laid = true
	_tight = false
	_help.visible = true
	var tight: bool = wanted_height(width) > room + 0.5
	_tight = tight
	var bare := false
	if tight:
		var fixed: float = wanted_height(width) - _rows_height(maxf(width - 16.0 - _bar_w(), 1.0))
		bare = room - fixed < BUTTON_H + 4.0
	_help.visible = not bare
	_help.max_lines_visible = 1 if tight else 2
	if laid or (narrow == _narrow and tight == was_tight and not (resized and _state == "card")):
		return
	_narrow = narrow
	_show_speed()
	_relay()


func _relay() -> void:
	"""The same face again (its rows laid for the width as it now is)."""
	if _busy:
		return
	if _state == "card":
		_lay_card()
	elif _state == "stop" or _state == "wing":
		_lay_stop()
	elif _state == "round":
		set_status(_status_rows)


func _name_w() -> float:
	return NAME_W_NARROW if _narrow else NAME_W


func _bar_w() -> float:
	"""The room the rows' scroll bar keeps beside them (kept whether or not it shows)."""
	if _scroll == null:
		return 0.0
	return _scroll.get_v_scroll_bar().get_combined_minimum_size().x


func wanted_height(width: float) -> float:
	"""The room the panel would like at this width, its scroll area unbounded.
	A row of buttons that wraps is measured here, at this width: the engine
	knows a wrapping row's height only after it has been laid out once."""
	if _plate == null:
		return 0.0
	# the help's own lines of type, whatever it says now (a label's line height
	# is its tallest shaped line's: it moved the panel by two pixels)
	var face: Font = _help.get_theme_font("font")
	var lines: float = 38.0
	if face != null:
		lines = ceilf(face.get_height(_help.get_theme_font_size("font_size"))) * (1.0 if _tight else 2.0) + 4.0
	_help.custom_minimum_size = Vector2(0.0, lines)
	# FUNB6-17: the line cap this height is measured for, set before the measure
	# (at the card's first face the label still held the cap of the face before)
	_help.max_lines_visible = 1 if _tight else 2
	var body: float = _rows_height(maxf(width - 16.0 - _bar_w(), 1.0))
	_plate.custom_minimum_size = Vector2(width, 0.0)
	return _plate.get_combined_minimum_size().y - _scroll.get_combined_minimum_size().y + body


func _rows_height(inner: float) -> float:
	"""The height the rows want at this width (a wrapping row measured at it)."""
	var body := 0.0
	var rows := 0
	for child in _rows.get_children():
		if not (child is Control) or child.is_queued_for_deletion():
			continue
		if child is HFlowContainer:
			body += _flow_height(child, inner)
		else:
			body += _row_height(child as Control, inner)
		rows += 1
	return body + 3.0 * float(maxi(rows - 1, 0))


func _row_height(row: Control, inner: float) -> float:
	"""A row's height. FUN-B5 — a line that WRAPS is counted here, for the width
	it will have, until it has that width: the engine knows a wrapping line's
	height only once its row has been laid out, and a card is measured the
	moment it is made. (Seen at 5120x1440: a road's line just set under its
	buttons was one pixel wide and asked a line for every letter — 1,941 px —
	so the card took the whole column, and would have taken itself for too
	full.)"""
	var tall := -1.0
	for line in [row] + row.get_children():
		if not (line is Label) or not (line as Label).has_meta("wraps"):
			continue
		var room: float = inner - float((line as Label).get_meta("wraps"))
		if absf((line as Label).size.x - room) <= 1.0:
			continue                 # it has its width: its height is the engine's own
		tall = maxf(tall, _wrapped_height(line as Label, room))
		for other in row.get_children():
			if other != line and other is Control:
				tall = maxf(tall, (other as Control).get_combined_minimum_size().y)
	return tall if tall >= 0.0 else row.get_combined_minimum_size().y


func _wrapped_height(line: Label, width: float) -> float:
	"""The height a wrapping line takes at this width: its lines of type, and the room between them."""
	var face: Font = line.get_theme_font("font")
	if face == null or width < 8.0 or line.text == "":
		return 0.0
	var px: int = line.get_theme_font_size("font_size")
	var one: float = maxf(face.get_height(px), 1.0)
	var block: Vector2 = face.get_multiline_string_size(line.text, HORIZONTAL_ALIGNMENT_LEFT, width, px)
	var lines: int = maxi(int(round(block.y / one)), 1)
	return ceilf(float(lines) * one + float(lines - 1) * float(line.get_theme_constant("line_spacing")))


func _flow_height(flow: Control, width: float) -> float:
	"""A wrapping row's height at this width: its children laid left to right,
	a new line when the next would not fit."""
	var h_sep := float(flow.get_theme_constant("h_separation"))
	var v_sep := float(flow.get_theme_constant("v_separation"))
	var x := 0.0
	var line := 0.0
	var total := 0.0
	for child in flow.get_children():
		if not (child is Control) or not (child as Control).visible:
			continue
		var want: Vector2 = (child as Control).get_combined_minimum_size()
		if x > 0.0 and x + h_sep + want.x > width:
			total += line + v_sep
			x = 0.0
			line = 0.0
		x += (h_sep if x > 0.0 else 0.0) + want.x
		line = maxf(line, want.y)
	return total + line


func place(at: Rect2) -> void:
	"""Stand in this rectangle; what does not fit scrolls inside it."""
	position = at.position
	size = at.size
	if _plate != null:
		_plate.custom_minimum_size = Vector2.ZERO
		_plate.position = Vector2.ZERO
		_plate.size = at.size


func key(event: InputEvent) -> bool:
	"""Enter presses the main button; a digit presses the numbered one; Esc
	steps back from the wing to the words. True when the key was taken."""
	if not visible or _busy or not (event is InputEventKey) or not event.pressed or event.echo:
		return false
	var code: int = (event as InputEventKey).keycode
	if code == KEY_ENTER or code == KEY_KP_ENTER:
		if _primary != null and not _primary.disabled:
			_primary.pressed.emit()
			return true
		return false
	if code == KEY_ESCAPE and _state == "wing":
		_on_back()
		return true
	var digit := -1
	if code >= KEY_1 and code <= KEY_9:
		digit = code - KEY_1
	elif code >= KEY_KP_1 and code <= KEY_KP_9:
		digit = code - KEY_KP_1
	if digit >= 0 and digit < _numbered.size():
		var b: Button = _numbered[digit]
		if not b.disabled:
			b.pressed.emit()
		else:
			_say(str(b.get_meta("says", "")))
		return true
	return false


func read() -> Dictionary:
	"""What the panel shows, for the walk's claims: its face, its buttons (the
	words on them, whether they can be pressed, what they say they will do),
	the seats as they stand, its lines."""
	var buttons: Array = []
	for b in _all_buttons(self):
		var btn: Button = b
		if bool(btn.get_meta("tool", false)):
			continue                 # the speed: no answer of the battle's
		buttons.append({"text": btn.text, "can": not btn.disabled, "says": str(btn.get_meta("says", "")),
				"on": bool(btn.get_meta("on", false)), "seat": str(btn.get_meta("seat", "")),
				"plan": str(btn.get_meta("plan", "")), "answer": str(btn.get_meta("answer", "")),
				"kind": str(btn.get_meta("kind", "")), "guns": str(btn.get_meta("guns", "")),
				"rect": [btn.global_position.x, btn.global_position.y, btn.size.x, btn.size.y]})
	var lines: Array = []
	var clipped: Array = []            # a line of the rows whose words do not fit the room it was given
	var under: Array = []              # a corps' line that stands under its buttons (it did not fit beside them)
	for l in _all_labels(_rows):
		var label: Label = l
		lines.append(str(label.text))
		if bool(label.get_meta("under", false)):
			under.append(str(label.text))
		var face: Font = label.get_theme_font("font")
		if label.clip_text and face != null and label.size.x > 1.0:
			for part in label.text.split("\n"):          # (a name cell may stand on two lines)
				if face.get_string_size(part, HORIZONTAL_ALIGNMENT_LEFT, -1.0,
						label.get_theme_font_size("font_size")).x > label.size.x + 1.0:
					clipped.append(str(label.text))
					break
	return {"state": _state, "head": _head.text if _head != null else "",
			"purse": _purse.text if _purse != null else "", "help": _help.text if _help != null else "",
			"help_shown": _help != null and _help.visible,
			"help_lines": _help.max_lines_visible if _help != null else 0,
			"seats": _seats.duplicate(), "weight": _weight, "mode": _mode, "buttons": buttons,
			"guns": _guns.duplicate(), "close": _close, "first": _first,
			"lines": lines, "clipped": clipped, "under": under,
			"busy": _busy, "speed": _speed.text if _speed != null else "",
			"hint": _hint.text if _hint != null else "",
			"foot": [_foot.global_position.x, _foot.global_position.y, _foot.size.x, _foot.size.y],
			"rows_room": _scroll.size.y if _scroll != null else 0.0,
			"rect": [global_position.x, global_position.y, size.x, size.y]}


func press(text: String) -> bool:
	"""Press the button that wears these words (the walk's hand). False when
	there is none, or it cannot be pressed."""
	for b in _all_buttons(self):
		var btn: Button = b
		if btn.text == text and not btn.disabled:
			btn.pressed.emit()
			return true
	return false


func _all_buttons(node: Node) -> Array:
	var out: Array = []
	for child in node.get_children():
		if child is Button:
			out.append(child)
		out.append_array(_all_buttons(child))
	return out


func _all_labels(node: Node) -> Array:
	var out: Array = []
	for child in node.get_children():
		if child is Label:
			out.append(child)
		out.append_array(_all_labels(child))
	return out


# ─────────────────────────────────────────────────────────────────────────────
# The card
# ─────────────────────────────────────────────────────────────────────────────

func _card() -> Dictionary:
	var card := {"seats": _seats.duplicate(), "weight": _weight, "mode": _mode}
	if not _guns.is_empty():
		card["guns"] = _guns.duplicate()         # FUN-B5: where each gun corps goes
	return card


func _points_words() -> String:
	var points = _block.get("points", [0, 0])
	var left: int = int((points as Array)[0]) if points is Array and (points as Array).size() > 0 else 0
	# (narrow: the short words — the head's two labels made the plate wider than
	# a small window's panel with text at 130 %)
	return ("Points: %d" % left) if _narrow else ("Points to spend in this battle: %d" % left)


func _lay_card() -> void:
	_clear(_rows)
	_clear(_foot)
	_numbered.clear()
	if _hint != null:
		_hint.text = ""
	var lead := str(_block.get("lead_shown", "your marshal"))
	_head.text = "YOUR ORDER OF BATTLE"
	_purse.text = _points_words()
	_help.text = "Change who stands where — a corps given a place changes with the one that holds it — then fight."
	if _roads():
		# FUN-B3: where a corps comes in is its road's; the card sends the ones that come up behind the line
		_help.text = "Each corps comes onto the field from the side it marched from, in its own hour. " \
				+ "Send the ones that come up behind your line where you want them — then fight."
	for corps in _block.get("corps", []):
		if not (corps is Dictionary):
			continue
		if bool(corps.get("battery", false)):
			continue                 # FUN-B5: a gun corps holds no place in the line — its row is the guns' (below)
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 6)
		_rows.add_child(row)
		var corps_name := str(corps.get("name", ""))
		var words := str(corps.get("shown", corps_name))
		if str(corps.get("title", "")) != "":
			words += ", " + str(corps.get("title", ""))
		if str(corps.get("nature", "")) != "":
			words += " · " + str(corps.get("nature", ""))
		# FUN-B3: the men he brings to this field — and his whole corps, where only a part comes
		var men: int = int(corps.get("men", 0))
		var whole: int = int(corps.get("whole", 0))
		var figure: String = Utils.format_number(men) \
				+ ((" of " + Utils.format_number(whole)) if whole > men else "") + " men"
		var named: String = words
		words += " · " + figure
		var who := _label(row, words, &"Caption", Utils.UI_GOLD_BRIGHT)
		who.custom_minimum_size = Vector2(_name_w(), 0.0)
		who.clip_text = true
		who.tooltip_text = words
		who.mouse_filter = Control.MOUSE_FILTER_PASS
		# (the review: "Davout · Careful · 15,600 of 26,0" — the figure the card is
		# there to give was cut off at the cell's edge.) Where the line does not
		# fit, it drops the word "men" (the row above says it); where that does
		# not fit either, the men stand on a line of their own under the name.
		var cell_face: Font = who.get_theme_font("font")
		var cell_size: int = who.get_theme_font_size("font_size")
		if cell_face != null and cell_face.get_string_size(
				words, HORIZONTAL_ALIGNMENT_LEFT, -1.0, cell_size).x > _name_w():
			var bare: String = figure.trim_suffix(" men")
			if cell_face.get_string_size(named + " · " + bare, HORIZONTAL_ALIGNMENT_LEFT, -1.0,
					cell_size).x <= _name_w():
				who.text = named + " · " + bare
			else:
				if cell_face.get_string_size(figure, HORIZONTAL_ALIGNMENT_LEFT, -1.0, cell_size).x > _name_w():
					figure = bare
				who.text = named + "\n" + figure
				who.set_meta("two_lines", true)
		# (FUN-B4: in the player's own frame — a defender's Left is the field's right)
		for p in _view_parts() + ["reserve"]:
			var why := _seat_closed(corps, str(p))
			var b := _button(row, PLACE_WORDS[_own(str(p))], _seat_says(corps, str(p), lead),
					_on_seat.bind(corps_name, str(p)), false, why == "", why)
			_choose(b, _seats.get(corps_name, "") == str(p))
			b.custom_minimum_size = Vector2(58.0 if _narrow else PLACE_W, BUTTON_H)
			b.size_flags_vertical = Control.SIZE_SHRINK_CENTER     # (a two-line name does not stretch it)
			b.set_meta("seat", corps_name + "|" + str(p))
		var note := str(corps.get("wing_line", ""))
		if str(corps.get("note", "")) != "":
			note = (note + " " if note != "" else "") + str(corps.get("note", ""))
		# FUN-B3: everything the row has to say, for its hover — what the man does
		# there, the road he comes by, his gift
		var whole_note := note
		for more in [str(corps.get("road_says", "")), str(corps.get("gift_says", ""))]:
			if more != "":
				whole_note = (whole_note + " " if whole_note != "" else "") + more
		who.tooltip_text = words + (("\n" + whole_note) if whole_note != "" else "")
		# ... and beside the buttons of a corps that comes by a road, the ROAD's own
		# sentence (where and when): one line a corps, so the card keeps its height
		var by_road: bool = str(corps.get("road_says", "")) != ""
		if by_road:
			note = str(corps.get("road_says", ""))
		# (narrow: each place's button says a row's line, and the name's tooltip — but
		# where and when a corps comes onto the field is said on every window)
		if (not _narrow or by_road) and note != "":
			var said := _label(row, note, &"Caption", Utils.UI_GOLD)
			said.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			said.clip_text = true
			said.tooltip_text = whole_note
			said.mouse_filter = Control.MOUSE_FILTER_PASS
			# FUNB2-23, seen in the real game at 5120x1440 / 1.8: the Guard's line
			# was cut off at the panel's edge ("... at your word alone (2 p"). A
			# line that does not fit beside its buttons stands under them.
			var face: Font = said.get_theme_font("font")
			var beside: float = _fit_w - 16.0 - _bar_w() - _name_w() - 6.0 \
					- float(PLACES.size()) * (PLACE_W + 6.0) - 12.0
			if _narrow or (face != null and _fit_w > 0.0 and face.get_string_size(
					note, HORIZONTAL_ALIGNMENT_LEFT, -1.0, said.get_theme_font_size("font_size")).x > beside):
				row.remove_child(said)
				var under := HBoxContainer.new()
				under.add_theme_constant_override("separation", 6)
				_rows.add_child(under)
				if not _narrow:
					var indent := Control.new()
					indent.custom_minimum_size = Vector2(_name_w(), 0.0)
					indent.mouse_filter = Control.MOUSE_FILTER_IGNORE
					under.add_child(indent)
				under.add_child(said)
				said.set_meta("under", true)
				# FUN-B3: under its buttons a line WRAPS — the road, the nature and the
				# gift make it long, and none of it may be cut off at the panel's edge
				said.clip_text = false
				said.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
				said.set_meta("wraps", 0.0 if _narrow else _name_w() + 6.0)     # (the room its row's indent takes)
	_lay_guns()                  # FUN-B5: the gun corps' places, and the guns each corps brings
	# the plan: where the weight goes, and attack or receive
	var plan_row := HBoxContainer.new()
	plan_row.add_theme_constant_override("separation", 6)
	_rows.add_child(plan_row)
	# (narrow: the row is headed "weight", and each button wears the wing alone —
	# at 800x450 with text at 130 % the long row pushed Fight off the window)
	var plan_head := _label(plan_row, "The plan · weight" if _narrow else "The plan", &"Caption",
			Utils.UI_GOLD_BRIGHT)
	plan_head.custom_minimum_size = Vector2(_name_w(), 0.0)
	var none := _button(plan_row, "No plan", _plan_says("", ""), _on_plan.bind("", ""))
	_choose(none, _weight == "")
	none.set_meta("plan", "|")
	for part in _view_parts():
		var mode := _mode if _mode != "" else "attack"
		var b := _button(plan_row, _own(str(part)).capitalize() if _narrow else "Weight: " + _own(str(part)),
				_plan_says(str(part), mode),
				_on_plan.bind(str(part), mode))
		_choose(b, _weight == str(part))
		b.set_meta("plan", str(part) + "|" + mode)
	for mode in ["attack", "receive"]:
		var can: bool = _weight != ""
		var b := _button(plan_row, str(mode).capitalize(), _plan_says(_weight, str(mode)),
				_on_plan.bind(_weight, str(mode)), false, can, "Choose where the weight goes first.")
		_choose(b, can and _mode == str(mode))
		b.set_meta("plan", _weight + "|" + str(mode))
	# the staff's warnings: a line each — on a card that stands close, side by
	# side where two fit whole (FUN-B5; one too long for the row keeps its own
	# line, cut at the edge with its whole words on its hover, as it always was)
	var warnings: Array = []
	if _block.get("warnings", []) is Array:
		warnings = _block.get("warnings", [])
	var shared: HFlowContainer = null
	var told: Array = []             # FUNB6-27: the rows the warnings stand in, in their order
	for line in warnings:
		var warned := _label(_rows, WARNING_WORD + " " + str(line), &"Caption", Utils.UI_WARNING)
		warned.clip_text = true
		warned.tooltip_text = str(line)
		warned.mouse_filter = Control.MOUSE_FILTER_PASS
		if not _close or warnings.size() < 2 or _fit_w <= 0.0:
			told.append(warned)
			continue
		var w_face: Font = warned.get_theme_font("font")
		if w_face == null or w_face.get_string_size(warned.text, HORIZONTAL_ALIGNMENT_LEFT, -1.0,
				warned.get_theme_font_size("font_size")).x > _fit_w - 16.0 - _bar_w() - 2.0:
			told.append(warned)
			continue
		_rows.remove_child(warned)
		if shared == null:
			shared = HFlowContainer.new()
			shared.add_theme_constant_override("h_separation", WARNING_GAP)
			shared.add_theme_constant_override("v_separation", 3)
			_rows.add_child(shared)
			told.append(shared)
		shared.add_child(warned)
		warned.clip_text = false
	if _first:
		for n in told.size():
			_rows.move_child(told[n] as Node, n)     # FUNB6-27: where the rows must scroll, the warnings first
	if _close:
		for b in _all_buttons(_rows):
			_set_low(b as Button)    # FUN-B5: a card too full for its room — its rows' buttons stand lower
	if bool(_block.get("can_cancel", false)):
		_button(_foot, "Call it off", "The attack is not made. Nothing has happened yet, and nothing is spent.",
				_on_act.bind({"action": "cancel"})).set_meta("answer", "cancel")
	_button(_foot, "Leave it to " + lead,
			lead + " commands the whole day and spends the battle's points as the man he is"
			+ (" — he may send in the Guard" if _has_guard() else "") + ". You watch.",
			_on_leave).set_meta("answer", "leave")
	_primary = _button(_foot, "Fight", "The battle begins with this order of battle. " + _stops_say(),
			_on_fight, true)
	_primary.set_meta("answer", "fight")
	_primary.custom_minimum_size = Vector2(110.0, BUTTON_H)
	_focus_main.call_deferred()


func _set_low(b: Button) -> void:
	"""FUN-B5 — a button of a card that stands close: the same face in every
	state, with less room above and below its words (a button is as high as its
	words and the face it wears NOW, so every state's face is set)."""
	for face_name in ["normal", "hover", "pressed", "disabled", "focus", "hover_pressed"]:
		var face: StyleBox = b.get_theme_stylebox(face_name)
		if face == null or (is_equal_approx(face.content_margin_top, CLOSE_PAD)
				and is_equal_approx(face.content_margin_bottom, CLOSE_PAD)):
			continue                 # (the chosen place's own face is made low where it is made)
		if not _low_faces.has(face):
			var low: StyleBox = face.duplicate()
			low.content_margin_top = CLOSE_PAD
			low.content_margin_bottom = CLOSE_PAD
			_low_faces[face] = low
		b.add_theme_stylebox_override(face_name, _low_faces[face])


func _lay_guns() -> void:
	"""FUN-B5 — the guns on the card. A row for each gun corps of his: the guns
	it brings, the places it may take (each button says what the guns will do
	there before it is pressed), and where it stands as the card is filled in.
	Then one line for the few guns every corps brings with it (the user's word,
	December 5: "give all units some guns just make the main gun units do
	more")."""
	for gun in _block.get("guns", []):
		if not (gun is Dictionary):
			continue
		var gun_name := str(gun.get("name", ""))
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 6)
		_rows.add_child(row)
		var shown := str(gun.get("shown", gun_name))
		var figure: String = Utils.plural(int(gun.get("guns", 0)), "gun")
		var says := str(gun.get("says", ""))
		var who := _label(row, shown + " · " + figure, &"Caption", Utils.UI_GOLD_BRIGHT)
		who.custom_minimum_size = Vector2(_name_w(), 0.0)
		who.tooltip_text = shown + " · " + figure + (("\n" + says) if says != "" else "")
		who.mouse_filter = Control.MOUSE_FILTER_PASS
		who.set_meta("gun_row", gun_name)
		# (a name too long for its cell stands over its guns: nothing is cut off)
		var cell_face: Font = who.get_theme_font("font")
		if cell_face != null and cell_face.get_string_size(who.text, HORIZONTAL_ALIGNMENT_LEFT, -1.0,
				who.get_theme_font_size("font_size")).x > _name_w():
			who.text = shown + "\n" + figure
		var choices: Array = []
		if gun.get("choices", []) is Array:
			choices = gun.get("choices", [])
		var used: float = _name_w() + 6.0
		var asked := 0
		for choice in choices:
			if not (choice is Dictionary):
				continue
			var spot := str(choice.get("place", ""))
			var b := _button(row, _gun_place_words(spot, str(choice.get("label", ""))),
					str(choice.get("does", "")), _on_gun.bind(gun_name, spot))
			_choose(b, str(_guns.get(gun_name, "")) == spot)
			b.size_flags_vertical = Control.SIZE_SHRINK_CENTER
			b.set_meta("guns", gun_name + "|" + spot)
			used += b.get_combined_minimum_size().x + 6.0
			asked += 1
		if says == "":
			continue
		var said := _label(row, says, &"Caption", Utils.UI_GOLD)
		said.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		said.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		said.custom_minimum_size = Vector2(60.0, 0.0)
		said.set_meta("guns_says", gun_name)
		# beside its buttons where it fits on one line; under them where it does not
		var face: Font = said.get_theme_font("font")
		var beside: float = _fit_w - 16.0 - _bar_w() - used - 12.0
		if asked > 0 and (_narrow or (face != null and _fit_w > 0.0 and face.get_string_size(
				says, HORIZONTAL_ALIGNMENT_LEFT, -1.0, said.get_theme_font_size("font_size")).x > beside)):
			row.remove_child(said)
			var below := HBoxContainer.new()
			below.add_theme_constant_override("separation", 6)
			_rows.add_child(below)
			if not _narrow:
				var indent := Control.new()
				indent.custom_minimum_size = Vector2(_name_w(), 0.0)
				indent.mouse_filter = Control.MOUSE_FILTER_IGNORE
				below.add_child(indent)
			below.add_child(said)
			said.set_meta("wraps", 0.0 if _narrow else _name_w() + 6.0)
		else:
			# (the review, R3-4) beside its buttons — or beside the name, in a row
			# with none — it is measured for the room it has there, as the line
			# under them is: unlaid, the engine read this wrapping line at its
			# least width, a word a line, and took the card for too full
			said.set_meta("wraps", used)
	# ... and the guns each corps brings: no choice to make, so one line says it
	var brought: PackedStringArray = []
	for corps in _block.get("corps", []):
		if corps is Dictionary and int(corps.get("own_guns", 0)) > 0:
			brought.append(str(corps.get("shown", corps.get("name", ""))) + " "
					+ str(int(corps.get("own_guns", 0))))
	if brought.is_empty():
		return
	var line := HBoxContainer.new()
	line.add_theme_constant_override("separation", 6)
	_rows.add_child(line)
	var head := _label(line, "Each corps' own guns", &"Caption", Utils.UI_GOLD_BRIGHT)
	head.custom_minimum_size = Vector2(_name_w(), 0.0)
	var told := _label(line, " · ".join(brought) + " — " + OWN_GUNS_SAY, &"Caption", Utils.UI_GOLD)
	told.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	told.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	told.custom_minimum_size = Vector2(60.0, 0.0)
	told.set_meta("own_guns", true)
	told.set_meta("wraps", maxf(head.get_combined_minimum_size().x, _name_w()) + 6.0)


func _gun_place_words(spot: String, label: String) -> String:
	"""The words on a gun corps' place: the game's own ("From next door",
	"Behind the left" — his own left) on a panel with room, short ones on a
	narrow panel. The button says the whole of it either way."""
	if not _narrow and label != "":
		return label
	if spot in ["left", "centre", "right"]:
		return "Behind " + _own(spot)
	return "Next door"


func _on_gun(gun_name: String, spot: String) -> void:
	"""FUN-B5: a gun corps is given its place — next door, or behind a part of
	his line. The game looks ahead again, and the card comes back as it stands."""
	if str(_guns.get(gun_name, "")) == spot:
		_lay_card()
		return
	_guns[gun_name] = spot
	_on_act({"action": "look", "card": _card()})


func _defends() -> bool:
	"""FUN-B4: does the player defend in this battle? The field names its parts
	in the attacker's frame; a defender's own left is the field's right."""
	return str(_block.get("player_side", "attacker")) == "defender"


func _own(part: String) -> String:
	"""A part as the player names it: his own left and right (FUN-B4)."""
	if _defends() and part in ["left", "right"]:
		return "right" if part == "left" else "left"
	return part


func _view_parts() -> Array:
	"""The three parts of the line laid left to right as he sees them — the
	field's own names on the buttons' meta, his own words on their faces."""
	return ["right", "centre", "left"] if _defends() else ["left", "centre", "right"]


func _has_guard() -> bool:
	for corps in _block.get("corps", []):
		if corps is Dictionary and bool(corps.get("guard", false)):
			return true
	return false


func _roads() -> bool:
	"""FUN-B3: does any corps of this card come onto the field by a road?"""
	for corps in _block.get("corps", []):
		if corps is Dictionary and str(corps.get("road", "")) != "":
			return true
	return false


func _stops_say() -> String:
	"""When the battle will stop for his word — off the game's own stops, and
	only if no army gives way first (FUNB2-35: "after the third hour" was
	promised to a day that can be over sooner)."""
	var hours: PackedStringArray = []
	for h in _block.get("stops", []):
		hours.append("hour %d" % int(h))
	if hours.is_empty():
		return "It is fought to its end."
	return "It stops for your word after " + " and after ".join(hours) + " — unless an army gives way first."


func _row_of(corps_name: String) -> Dictionary:
	for corps in _block.get("corps", []):
		if corps is Dictionary and str(corps.get("name", "")) == corps_name:
			return corps
	return {}


func _holder(part: String, but: String) -> String:
	"""The corps that holds a place now and would change with another: the one
	in that part of the line; in reserve, the first held back that is not the
	Guard. "" when no corps holds it."""
	for corps in _block.get("corps", []):
		if not (corps is Dictionary):
			continue
		var other := str(corps.get("name", ""))
		if other == but or bool(corps.get("guard", false)) or int(corps.get("late", 0)) > 0:
			continue
		if str(_seats.get(other, "")) == part:
			return other
	return ""


func _seat_closed(corps: Dictionary, part: String) -> String:
	"""Why this corps cannot be given this place — "" when it can (or holds it)."""
	var corps_name := str(corps.get("name", ""))
	if str(_seats.get(corps_name, "")) == part:
		return ""
	# FUN-B3: a corps whose road decides its place takes no other — the game says why
	# (and the leading marshal, while the others are still on the road)
	if str(corps.get("closed", "")) != "":
		return str(corps.get("closed", ""))
	if str(corps.get("road", "")) != "":
		return "He comes up behind your line and goes straight into it." if part == "reserve" else ""
	if int(corps.get("late", 0)) > 0:
		return "He comes up late: he goes straight into the line." if part == "reserve" else ""
	if bool(corps.get("guard", false)):
		return "The Guard is your last reserve: it stays held back, and goes in at your word at a stop."
	if _holder(part, corps_name) == "":
		if part == "reserve":
			return "Only the Guard is held back, and the Guard stays there: there is no one to change places with."
		return "No corps of yours holds that part of the line to change places with: part of another corps stands there."
	return ""


func _seat_says(corps: Dictionary, part: String, _lead: String) -> String:
	var who := str(corps.get("shown", ""))
	var corps_name := str(corps.get("name", ""))
	var late: bool = int(corps.get("late", 0)) > 0
	var where := "at the centre" if part == "centre" else "on the " + _own(part)
	if str(corps.get("road", "")) != "":
		# FUN-B3: the place his road gives him says the road; another place (a corps
		# that comes up behind the line) says where he will go in
		var road_says := str(corps.get("road_says", ""))
		var does := str(corps.get("wing_line", ""))
		var gift := str(corps.get("gift_says", ""))
		var more: String = ((" " + does) if does != "" else "") + ((" " + gift) if gift != "" else "")
		if str(_seats.get(corps_name, "")) == part or str(corps.get("closed", "")) != "":
			return ((who + " c" + road_says.substr(1)) if road_says.begins_with("C") else road_says) + more
		return who + " comes up behind your line and goes in " + where + "." + more
	if late:
		return who + " comes up late and goes in " + where + "."
	var his := str(corps.get("wing_line", ""))
	var mine: bool = str(_seats.get(corps_name, "")) == part
	if part == "reserve":
		if bool(corps.get("guard", false)):
			return "The Guard is held back. It goes in at your word alone, for 2 points."
		if mine:
			return who + " is held back, to be sent in by your word or your plan."
	elif mine:
		return who + " commands " + ("the centre" if part == "centre" else "the " + _own(part)) + "." \
				+ ((" " + his) if his != "" else "")
	var other := _holder(part, corps_name)
	if other == "":
		return _seat_closed(corps, part)
	var was := str(_seats.get(corps_name, ""))
	var his_place := "is held back" if was == "reserve" else ("takes the centre" if was == "centre"
			else "takes the " + _own(was))
	var line: String
	if part == "reserve":
		line = who + " is held back; " + Utils.display_marshal_name(other) + " " + his_place + " in his stead."
	else:
		line = who + " takes " + ("the centre" if part == "centre" else "the " + _own(part)) + "; " \
				+ Utils.display_marshal_name(other) + " " + his_place + "."
		if his != "":
			line += " " + his
	return line


func _plan_says(weight: String, mode: String) -> String:
	for plan in _block.get("plans", []):
		if plan is Dictionary and str(plan.get("weight", "")) == weight \
				and (weight == "" or str(plan.get("mode", "")) == mode):
			return str(plan.get("does", ""))
	return ""


func _on_seat(corps: String, part: String) -> void:
	var was := str(_seats.get(corps, ""))
	if was == part:
		_lay_card()
		return
	var row := _row_of(corps)
	if int(row.get("late", 0)) > 0:
		_seats[corps] = part                 # where he goes in when he comes up: no one changes places
	else:
		# the card exchanges places: the corps that held it takes the place left
		var other := _holder(part, corps)
		if other == "" or bool(row.get("guard", false)):
			_lay_card()
			return
		_seats[other] = was
		_seats[corps] = part
	_on_act({"action": "look", "card": _card()})


func _on_plan(weight: String, mode: String) -> void:
	_weight = weight
	_mode = mode if weight != "" else ""
	_on_act({"action": "look", "card": _card()})


func _on_fight() -> void:
	_on_act({"action": "fight", "card": _card()})


func _on_leave() -> void:
	var body := {"action": "leave"}
	if _state == "card":
		body["card"] = _card()
	_on_act(body)


func _on_act(body: Dictionary) -> void:
	if _busy:
		return
	# FUN-B4: every answer names its battle — a double press is never given to
	# the next battle of the same turn
	if str(_block.get("battle_id", "")) != "":
		body["battle_id"] = str(_block.get("battle_id", ""))
	set_busy(true)
	act.emit(body)


# ─────────────────────────────────────────────────────────────────────────────
# A stop
# ─────────────────────────────────────────────────────────────────────────────

func _lay_stop() -> void:
	_clear(_rows)
	_clear(_foot)
	_numbered.clear()
	_primary = null
	if _hint != null:
		_hint.text = ""
	var lead := str(_block.get("lead_shown", "your marshal"))
	var hour := int(_block.get("hour", 0))
	_head.text = ("HOUR %d — YOUR WORD" % hour) if _narrow \
			else ("HOUR %d — THE BATTLE WAITS FOR YOUR WORD" % hour)
	_purse.text = _points_words()
	_help.text = str(_block.get("held", ""))
	var flow := HFlowContainer.new()
	flow.add_theme_constant_override("h_separation", 6)
	flow.add_theme_constant_override("v_separation", 4)
	_rows.add_child(flow)
	if _state == "wing":
		_label(flow, str(_kind.get("label", "")) + " — where?  (or click that part of the field)",
				&"Caption", Utils.UI_GOLD_BRIGHT)
		for part in _kind.get("parts", []):
			if not (part is Dictionary):
				continue
			var n := _numbered.size() + 1
			var b := _button(flow, "%d  %s" % [n, str(part.get("place", ""))], str(part.get("does", "")),
					_on_word.bind(str(part.get("word", "")), str(part.get("part", ""))), false,
					int(part.get("ok", 0)) == 1, str(part.get("why", "")))
			b.set_meta("part", str(part.get("part", "")))
			_numbered.append(b)
		_button(flow, "Back", "Choose another word.", _on_back)
		_help.text = str(_kind.get("does", ""))
	else:
		for kind in _block.get("kinds", []):
			if not (kind is Dictionary) or (kind.get("parts", []) as Array).is_empty():
				continue
			var n := _numbered.size() + 1
			var price := int(kind.get("price", 0))
			var b := _button(flow, "%d  %s · %s" % [n, str(kind.get("label", "")), Utils.plural(price, "point")],
					str(kind.get("does", "")), _on_kind.bind(kind), false,
					int(kind.get("ok", 0)) == 1, str(kind.get("why", "")))
			b.set_meta("kind", str(kind.get("word", "")))
			_numbered.append(b)
	# FUN-B3: who of ours is still on the road, and where and when each comes in
	var coming := str(_block.get("coming_line", ""))
	if coming != "":
		var road := _label(_rows, coming, &"Caption", Utils.UI_GOLD)
		road.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		road.tooltip_text = coming
		road.mouse_filter = Control.MOUSE_FILTER_PASS
		road.set_meta("coming", true)
		road.set_meta("wraps", 0.0)          # (it has the row's whole width)
	# the words already given at this stop: it waits until he goes on
	var given = _block.get("given", [])
	if given is Array and not (given as Array).is_empty():
		var said: PackedStringArray = []
		for line in given:
			said.append(str(line))
		var told := _label(_rows, "Given here: " + " ".join(said), &"Caption", Utils.UI_GOLD_BRIGHT)
		told.clip_text = true
		told.tooltip_text = " ".join(said)
		told.mouse_filter = Control.MOUSE_FILTER_PASS
	var last := {}
	for kind in _block.get("kinds", []):
		if kind is Dictionary and (kind.get("parts", []) as Array).is_empty():
			last[str(kind.get("word", ""))] = kind
	# Break off · Leave the rest · Go on — the main button last, as Fight is
	for word in ["break_off", "leave", "stand"]:
		if not last.has(word):
			continue
		var kind: Dictionary = last[word]
		var can: bool = int(kind.get("ok", 0)) == 1
		if word == "break_off":
			# (narrow: the short words — the long ones ran off a small window's edge)
			_button(_foot, "Break off" if _narrow else str(kind.get("label", "Break off the attack")),
					str(kind.get("does", "")),
					_on_word.bind("break_off", ""), false, can, str(kind.get("why", ""))) \
					.set_meta("answer", "break_off")
		elif word == "leave":
			_button(_foot, "Leave the rest" if _narrow
					else str(kind.get("label", "Leave the rest to " + lead)), str(kind.get("does", "")),
					_on_leave, false, can, str(kind.get("why", ""))).set_meta("answer", "leave")
		else:
			_primary = _button(_foot, str(kind.get("label", "Go on")), str(kind.get("does", "")),
					_on_word.bind("stand", ""), true, can, str(kind.get("why", "")))
			_primary.set_meta("answer", "stand")
			_primary.custom_minimum_size = Vector2(110.0, BUTTON_H)
	if _primary != null and _state == "stop":
		_focus_main.call_deferred()


func _focus_main() -> void:
	"""The main button takes the keyboard — the one that stands NOW (a face laid
	again in the same frame has cleared the button this was asked for)."""
	if _primary != null and is_instance_valid(_primary) and _primary.is_inside_tree() \
			and is_visible_in_tree() and not _primary.disabled:
		_primary.grab_focus()


func _on_kind(kind: Dictionary) -> void:
	_kind = kind
	_state = "wing"
	_lay_stop()


func _on_back() -> void:
	_state = "stop"
	_kind = {}
	_lay_stop()


func _on_word(word: String, part: String) -> void:
	_on_act({"action": "word", "word": {"word": word, "part": part}})
