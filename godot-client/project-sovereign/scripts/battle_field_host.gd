extends "res://scripts/battle_diorama.gd"
## Row FUN, Session FUN-B1 — "the field fights": the battle window, with the
## field laid over the table.
##
## `battle_diorama.gd` is the table — the tray, the acts, the day's menu — and
## stays as it is (its scene `battle_diorama.tscn` plays it alone: row BA's
## walks). This is the window the GAME opens (`scenes/battle_field.tscn`,
## registered in `main.gd` under the same name): the same table, and over it
## the battlefield (`battle_field.gd`) whenever the payload carries the field's
## record (`battlefield` — a played 1805 campaign's field battle).
##
##   a fresh battle     the field plays, hour by hour; a click skips to its end
##   a settled raise    the field as it stood when the day ended
##   no record          the table, exactly as before (an old payload, a siege,
##                      a cannonade, a cavalry charge, a battle at sea)
##   a day of battle    (an old save's open day) the clash plays on the field,
##                      then the table stands with the day's lines and its menu
##
## Row FUN, Session FUN-B2 — "the order of battle and the hand":
##
##   a battle that waits   a key battle the player ordered opens on the field
##                         with its CARD under it (`show_hand`), is fought in
##                         rounds that stop for his word, and plays on to its
##                         end after his last one (`hand_final`). What he
##                         presses goes out as `hand_given`; the window asks the
##                         game nothing itself. While the battle waits the
##                         window cannot be closed: it is answered.
##
## `main.gd` reaches for `show_diorama`, `_data`, `_acts`, `visible`,
## `_on_close_pressed`, `dismissed` and `word_given` (all the table's own), and
## for `show_hand`, `hand_refused`, `hand_unreached`, `hand_final`, `end_hand`,
## `is_hand_open` and `hand_given`.

signal hand_given(body: Dictionary)   # FUN-B2: what the player pressed on the card or at a stop

const FieldView := preload("res://scripts/battle_field.gd")

var _field: Control = null
var _field_up := false           # the field, not the table, is what stands on screen
var _hand_open := false          # FUN-B2: a battle waits for the player (its card, a round, a stop)
var _hand_may_close := false     # ... and an answer never reached the game: Esc may put the window away
var _hand_battle_id := ""        # FUN-B4: which battle the open card is (the next of a turn gets a field of its own)
var _put_away_battle := ""       # FUN-B4: a battle put away with its answer unreached (`take_put_away`)


func show_diorama(data: Dictionary, cinematic := true) -> void:
	_field_stop()
	_hand_open = false
	if not _has_field(data):
		_field_down()
		super(data, cinematic)
		return
	if cinematic and BattleActs.opens_settled():
		cinematic = false
	if not cinematic and _has_day(data):
		_field_down()
		super(data, false)       # the table with the day's lines; Replay plays the field
		return
	_open_field(data, cinematic)


func _has_field(data: Dictionary) -> bool:
	var rec = data.get("battlefield")
	return rec is Dictionary and (rec as Dictionary).get("timeline") is Array \
			and not ((rec as Dictionary)["timeline"] as Array).is_empty()


func _has_day(data: Dictionary) -> bool:
	var day = data.get("day")
	return day is Dictionary and not (day as Dictionary).is_empty()


func _open_field(data: Dictionary, play: bool) -> void:
	"""The field takes the stage: the table is cleared away under it."""
	_raise_field(data, not play)
	if play:
		_field.play()
	else:
		_field.settle()


func _raise_field(data: Dictionary, final: bool) -> void:
	"""The window up, the table cleared away, the field laid for this battle."""
	_kill_sequence()
	_data = data
	_acts = null
	_final = final
	set_day_room(0.0)
	_tray.visible = false
	show()
	if not _music_ducked:
		_music_ducked = true
		AudioManager.duck_music(true)
	if UiSettings.get_battle_sfx():
		AudioManager.stop_loop("sea")
		AudioManager.stop_loop("creak")
		AudioManager.start_loop("battle_bed")
	if _field == null:
		_field = FieldView.new()
		_field.name = "Field"
		_root.add_child(_field)
		_field.finished.connect(_on_field_finished)
		_field.hand_act.connect(_on_field_hand_act)
		visibility_changed.connect(_on_host_visibility)
	_field.visible = true
	_field_up = true
	_field.open(data, self)


func _on_field_finished() -> void:
	_field_done()


func _on_host_visibility() -> void:
	"""FUNB1-24: hidden by another road than Close (every dialog put away, a
	board swapped under it) — the field stops; it does not play on unseen,
	sounding, and raise the window again at a day's end."""
	if not visible:
		_field_stop()
		_hand_open = false       # FUN-B2: the game sends the card again with its next answer


func _field_done() -> void:
	"""The last hour has played, or the player skipped to it."""
	if not _field_up or not visible:
		return
	if _has_day(_data):
		var data := _data
		_field_down()
		super.show_diorama(data, false)
		return
	_field.settle()
	_final = true


func _field_stop() -> void:
	if _field != null:
		_field.stop()


func _field_down() -> void:
	_field_up = false
	if _field != null:
		_field.stop()
		_field.visible = false
	if _tray != null:
		_tray.visible = true


func _skip_to_final() -> void:
	if _field_up and _hand_open:
		_field.skip_round()      # FUN-B2: a click while a round plays — its stop, at once
		return
	if _field_up:
		_field_done()
		return
	super()


func _on_replay_pressed() -> void:
	if _has_field(_data):
		_open_field(_data, true)
		return
	super()


func _kill_sequence() -> void:
	super()
	_field_stop()


func refit() -> void:
	super()
	if _field != null and _field.visible:
		_field.refit()


# ─────────────────────────────────────────────────────────────────────────────
# FUN-B2: a battle that waits for the player
# ─────────────────────────────────────────────────────────────────────────────

func is_hand_open() -> bool:
	return _hand_open


func show_hand(block: Dictionary) -> void:
	"""The game's answer while a key battle waits: its card (before the first
	hour), or a stop. The first answer raises the window on the field; each
	later one is the next for the same battle."""
	var rec = block.get("record")
	if not (rec is Dictionary):
		return
	_hand_may_close = false      # the game answered
	# FUN-B4: the side is the block's own (a battle that came in the turn may be a
	# defence), and another battle — the next of the same turn — is laid on a
	# field of its own, never on the one still open
	var battle_id := str(block.get("battle_id", ""))
	if not (_hand_open and _field_up and visible) or battle_id != _hand_battle_id:
		_hand_open = true
		_hand_battle_id = battle_id
		_raise_field({
			"battle_name": str(block.get("battle_name", "")), "region": str(block.get("region", "")),
			"turn": int(block.get("turn", 0)),
			"player_side": "defender" if str(block.get("player_side", "")) == "defender" else "attacker",
			"attacker_nation": str(block.get("attacker_nation", "")),
			"defender_nation": str(block.get("defender_nation", "")),
			"battlefield": rec}, false)
	_field.hand(block)


func hand_refused(message: String) -> void:
	"""The game would not take the answer: said on the panel; he presses again."""
	if _field != null and _hand_open:
		_field.hand_refused(message)


func hand_unreached(message: String) -> void:
	"""The answer never reached the game (no reply to read — FUNB2-33): the
	panel says so and can be pressed again, and Esc now puts the window away,
	so a game that has stopped answering does not hold the player in it. A
	battle that still waits is shown again with the game's next answer."""
	if _field != null and _hand_open:
		_hand_may_close = true
		_field.hand_refused(message)


func hand_final(data: Dictionary) -> void:
	"""His last word is given and the battle is applied: it plays on in the
	open window from the hour he has watched, to its end."""
	var was_open: bool = _hand_open and _field_up and visible
	_hand_open = false
	_hand_may_close = false
	if not was_open:
		show_diorama(data, true)     # the window was lost on the way: the whole battle plays
		return
	_data = data
	_final = false
	_field.finish_with(data)


func end_hand() -> void:
	"""The battle no longer waits (called off; or nothing was waiting): the
	window can be put away."""
	_hand_open = false
	_hand_may_close = false


func _on_field_hand_act(body: Dictionary) -> void:
	hand_given.emit(body)


func _on_close_pressed() -> void:
	if _hand_open and not _hand_may_close:
		return                   # a battle that waits is answered, not closed
	if _hand_open and _hand_may_close:
		_put_away_battle = _hand_battle_id     # FUN-B4: put away with its answer unreached
	_hand_open = false
	_hand_may_close = false
	super()


func take_put_away() -> String:
	"""FUN-B4 (the review): the battle whose window was put away while its last
	answer had not reached the game — asked once what stands — or ""."""
	var battle_id := _put_away_battle
	_put_away_battle = ""
	return battle_id


func _unhandled_input(event: InputEvent) -> void:
	if visible and _hand_open and _field != null:
		if _hand_may_close and event.is_action_pressed("ui_cancel"):
			get_viewport().set_input_as_handled()
			_on_close_pressed()      # FUNB2-33: the game did not answer — the window is put away
			return
		var panel = _field.hand_panel()
		if panel != null and panel.visible and panel.key(event):
			get_viewport().set_input_as_handled()
			return
		if event.is_action_pressed("ui_cancel") or event.is_action_pressed("ui_accept"):
			get_viewport().set_input_as_handled()
			_field.skip_round()      # while a round plays: its stop (the window does not close)
			return
	super(event)
