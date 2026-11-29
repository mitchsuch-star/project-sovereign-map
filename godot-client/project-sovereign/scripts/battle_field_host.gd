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
##   a day of battle    the clash plays on the field, then the table stands
##                      with the day's lines and its menu (FUN-B2 moves the
##                      menu onto the field)
##
## `main.gd` reaches for `show_diorama`, `_data`, `_acts`, `visible`,
## `_on_close_pressed`, `dismissed` and `word_given`; all are the table's own.

const FieldView := preload("res://scripts/battle_field.gd")

var _field: Control = null
var _field_up := false           # the field, not the table, is what stands on screen


func show_diorama(data: Dictionary, cinematic := true) -> void:
	_field_stop()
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
	_kill_sequence()
	_data = data
	_acts = null
	_final = not play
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
		visibility_changed.connect(_on_host_visibility)
	_field.visible = true
	_field_up = true
	_field.open(data, self)
	if play:
		_field.play()
	else:
		_field.settle()


func _on_field_finished() -> void:
	_field_done()


func _on_host_visibility() -> void:
	"""FUNB1-24: hidden by another road than Close (every dialog put away, a
	board swapped under it) — the field stops; it does not play on unseen,
	sounding, and raise the window again at a day's end."""
	if not visible:
		_field_stop()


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
