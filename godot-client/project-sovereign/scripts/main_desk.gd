extends "res://scripts/main_return.gd"

# =============================================================================
# main_desk.gd — the desk and the turn: THE PEACE / THE WAR / TO DECIDE, the strip of what is coming, the end-turn checks, the enemy's moves played on the map
# =============================================================================
# One layer of the main UI controller (CODE-6, December 18, 2026). The scene's script is
# main.gd; it extends this chain, bottom to top:
#   main_state.gd <- main_window.gd <- main_render.gd <- main_road.gd <- main_orders.gd <- main_return.gd <- main_desk.gd <- main_screens.gd <- main.gd
# A layer may call its own functions and those of the layers BELOW it, never
# one above: a parent script cannot see its child's functions, and Godot
# refuses to parse the call. Every constant and variable lives in
# main_state.gd, so each layer sees all of them. A test or tool reads the
# whole chain through tests/_main_gd.py, never one file of it.
# =============================================================================


func _pw_takers() -> Array:
	"""Our corps standing on an enemy province they can take NOW (the board's
	`tactical_state.stands_on.open`): [{"key", "name", "place", "label"}]."""
	var out: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary):
		return out
	for key in marshals:
		var entry := _marshal_entry(str(key))
		var ts = entry.get("tactical_state", {})
		var stands = ts.get("stands_on", {}) if ts is Dictionary else {}
		if not (stands is Dictionary) or not bool(stands.get("ok", false)):
			continue
		# Row IC, Session 3: a man on his own takes it himself tonight — his
		# "Tonight" says so; the gate does not urge an order of the player's.
		var own_task = ts.get("own", {}) if ts is Dictionary else {}
		if own_task is Dictionary and str((own_task as Dictionary).get("task", "")) != "":
			continue
		# Nothing holds it (one action takes it now), or only works do (one
		# action begins the siege — the Carniola of the first playtest: three
		# corps stood on a fortified province for three turns and none was
		# ever told to besiege it). A garrison's storm is a fight: never urged.
		var code := str(stands.get("code", ""))
		if bool(stands.get("open", false)) or code == "fort":
			out.append({"key": str(key), "name": Utils.humanize_entity_name(str(key)),
				"place": str(entry.get("location", "")), "label": str(stands.get("label", "Take it")),
				"fort": code == "fort"})
	return out


func _pw_take_warning_stands() -> bool:
	return not _take_warned and int(actions_remaining) > 0 and not _pw_takers().is_empty()


func _pw_take_sentence(rows: Array) -> String:
	var said := PackedStringArray()
	var open_rows := 0
	var fort_rows := 0
	for row in rows:
		if bool(row.get("fort", false)):
			fort_rows += 1
			said.append("%s stands in %s, which is fortified and not yet under siege" % [str(row.get("name", "")), str(row.get("place", ""))])
		else:
			open_rows += 1
			said.append("%s stands in %s and nothing holds it" % [str(row.get("name", "")), str(row.get("place", ""))])
	var remedy := "one action takes it"
	if fort_rows > 0 and open_rows > 0:
		remedy = "one action takes it, or begins the siege"
	elif fort_rows > 0:
		remedy = "one action begins the siege"
	return "; ".join(said) + " — " + remedy + ". Leave it and it stays the enemy's."

func _treasury_goes_negative() -> bool:
	"""DDB-13: the treasury after next turn's projected net is below zero."""
	return _has_gold_projected_net and gold + gold_projected_net < 0


func _army_warning_stands() -> bool:
	"""S14E-7: the backend's army line is up and has not yet stopped this gate.
	S14E-X31: so is its second clause (a corps in peril) — ONE latch for both."""
	if end_turn_army_warning != "" and not _army_warned:
		return true
	return end_turn_peril_warning != "" and not _army_warned


func _show_lapse_confirmation():
	"""Show confirmation before ending turn with pending envoys, or with a
	cornered marshal's last stand unanswered (FA-16 review round, Sept 4 2026:
	an unanswered question is decided FOR him when the enemy phase begins —
	FA-1 — so the player is told before the turn goes, as he is for envoys)."""
	var parts := PackedStringArray()
	if _current_lapsing_count > 0:
		parts.append("You have %s that will lapse if you end the turn now." % Utils.plural(_current_lapsing_count, "unanswered envoy"))
		# IQ-7 review R8(d): a petition among them is not a free lapse —
		# name each with the price the backend quotes (lever-aware).
		if not _current_lapsing_petitions.is_empty():
			var named := PackedStringArray()
			var refused := false
			for pet in _current_lapsing_petitions:
				if not (pet is Dictionary):
					continue
				# The backend's `price_line` names the court and the price
				# ("Switzerland — −10 loyalty / −20 bond (a lapse is a
				# refusal)"); the court alone is the fallback.
				var price = str(pet.get("price_line", ""))
				if price == "":
					price = Utils.display_nation_name(str(pet.get("court", pet.get("vassal", "?"))))
				named.append(price)
				if bool(pet.get("refused", false)):
					refused = true
			var verb = "REFUSED" if refused else "left unanswered"
			parts.append("%s will be %s if you end the turn: %s." % [Utils.plural(named.size(), "petition"), verb, ", ".join(named)])
		# S14C-X26: a moment letter lapses as its decline — the backend's
		# `price_line` is that decline planned now ("Let Baden keep her —
		# Bavaria's goodwill 53 → 48.").
		for mom in _current_lapsing_moments:
			if mom is Dictionary and str(mom.get("title", "")) != "":
				parts.append("%s will lapse unanswered if you end the turn: %s" % [str(mom.get("title")), str(mom.get("price_line", ""))])
	if not _current_decision_names.is_empty():
		var names := ", ".join(PackedStringArray(_current_decision_names))
		# LV-9: the verb agrees with the count of men, never "await(s)".
		var awaits := "awaits" if _current_decision_names.size() == 1 else "await"
		parts.append("%s %s your word — an unanswered last stand is decided for him when the enemy phase begins. Type 'fight to the last' or 'attempt a breakout'." % [names, awaits])
	# DDB-13: the treasury's own line — once per gate, then the turn ends.
	if _treasury_goes_negative():
		_treasury_warned = true
		parts.append("The treasury will stand at %s gold when the turn ends (%s now, %s next turn) — the Ledger's Economy tab shows what drains it." % [_format_number(gold + gold_projected_net), _format_number(gold), _signed_number(gold_projected_net)])
	# S14E-X31: a corps in peril — the army line's second clause, on the same
	# latch; the morale pairing's question (below) still closes the card.
	if end_turn_peril_warning != "":
		_army_warned = true
		parts.append(end_turn_peril_warning)
	# S14E-7: the army's own line — the backend's one sentence, last so its
	# question closes the card; once per gate, then the turn ends.
	if end_turn_army_warning != "":
		_army_warned = true
		parts.append(end_turn_army_warning)
	# Row BA, BA-3 (K12): the days of battle that await our word — one sentence each.
	var day_rows: Array = []
	if _day_warning_stands():
		_day_warned = true
		day_rows = pending_battle_days.duplicate()
		for row in day_rows:
			parts.append(_day_gate_sentence(row))
	# Row PW: corps that can take the province they stand on — once per gate.
	var take_rows: Array = []
	if _pw_take_warning_stands():
		_take_warned = true
		take_rows = _pw_takers()
		parts.append(_pw_take_sentence(take_rows))
	# Session UI-5: the idle corps — named last, on their own latch.
	if _ui5_idle_warning_stands():
		_idle_warned = true
		parts.append(_ui5_idle_sentence())
	# Row IC: the provinces in danger and the men who may attack without
	# orders — each named once (their own latches, set as they are read).
	for ic_said in _ic_gate_sentences():
		parts.append(ic_said)
	var msg := " ".join(parts)
	add_output("")
	add_output("[color=#" + Utils.COLOR_WARNING + "]⚠ %s[/color]" % msg)
	for row in take_rows:
		add_output("   " + Utils.bb_button_chip("pwtake:" + str(row.get("key", "")),
			str(row.get("label", "Take it")) + " — " + str(row.get("name", "")), Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG))
	# a warning is not a dead end: a chip opens each day's table (the notice's road)
	for row in day_rows:
		var enemy_key := str(row.get("enemy", ""))
		if enemy_key != "":
			add_output("   " + Utils.bb_button_chip("dayopen:" + enemy_key, "Give your orders — " + str(row.get("field_shown", "")),
				Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG))
	if _current_lapsing_count > 0:
		add_output("[color=#" + Utils.COLOR_GOLD + "]  Click [b]Open Envoys[/b] to review now, or press [b]End Turn[/b] again, [b]Enter[/b], or type [b]end turn[/b] again to confirm the lapse.[/color]")
	elif not _current_decision_names.is_empty():
		add_output("[color=#" + Utils.COLOR_GOLD + "]  Answer him now, or press [b]End Turn[/b] again, [b]Enter[/b], or type [b]end turn[/b] again to let the field decide.[/color]")
	elif _treasury_goes_negative() and end_turn_army_warning == "" and end_turn_peril_warning == "":
		add_output("[color=#" + Utils.COLOR_GOLD + "]  Press [b]End Turn[/b] again, [b]Enter[/b], or type [b]end turn[/b] again to end the turn in deficit.[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_GOLD + "]  Press [b]End Turn[/b] again, [b]Enter[/b], or type [b]end turn[/b] again to end the turn anyway.[/color]")
	_awaiting_end_turn_confirmation = true
	_set_open_envoys_prompt_visible(_current_lapsing_count > 0)
	end_turn_button.grab_focus()
	_ic_show_turn_end_list()   # row IC: the same stop, as a list above the line


func _pw_replay_due(response) -> bool:
	"""An end turn whose REPORT will open — a phase that is not fog alone, or
	one with news for the player — and a client that plays it."""
	if not (response is Dictionary) or not (response as Dictionary).has("enemy_phase"):
		return false
	if not UiSettings.get_play_enemy_moves() or UiSettings.get_reduce_motion():
		return false
	if DisplayServer.get_name() == "headless" or map_area == null:
		return false
	var digest := _pw_digest_of(response)
	return _pw_digest_has_news(digest) or not _enemy_phase_is_quiet_fog(response.enemy_phase)


func _pw_replay_skips(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		return event.pressed and event.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return false
	return not (event.keycode in PW_REPLAY_NO_SKIP_KEYS) and not event.alt_pressed and not event.meta_pressed


func _pw_replay_plaques(digest: Dictionary) -> Array:
	var rows = digest.get("plaques", [])
	var out: Array = []
	if rows is Array:
		for row in rows:
			if row is Dictionary and str(row.get("text", "")) != "":
				out.append(row)
	return out


func _pw_replay_finish(skipped: bool) -> void:
	"""The telling ends (by its clock or a press): the new board stands, the
	stage is cleared, the report opens."""
	if not _pw_replay_running:
		return
	_pw_replay_running = false
	_pw_replay_beat = 0
	_pw_replay_serial += 1
	if map_area != null and map_area.has_method("finish_play"):
		map_area.finish_play()
	_pw_last_replay["skipped"] = skipped
	_pw_last_replay["ended"] = true
	_pw_replay_clear_stage()
	var then := _pw_replay_then
	_pw_replay_then = Callable()
	if then.is_valid():
		then.call()


func _pw_replay_stage() -> CanvasLayer:
	if _pw_replay_layer == null or not is_instance_valid(_pw_replay_layer):
		_pw_replay_layer = CanvasLayer.new()
		_pw_replay_layer.name = "EnemyMovesStage"
		_pw_replay_layer.layer = 24      # over the map, under the war card (25) and every window
		add_child(_pw_replay_layer)
	return _pw_replay_layer


func _pw_replay_clear_stage() -> void:
	if _pw_replay_layer == null or not is_instance_valid(_pw_replay_layer):
		return
	for child in _pw_replay_layer.get_children():
		child.queue_free()


func _pw_replay_plate(rim: Color) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = Color(0.07, 0.08, 0.12, 0.95)
	box.border_color = rim
	box.set_border_width_all(2)
	box.set_corner_radius_all(3)
	box.content_margin_left = 12.0
	box.content_margin_right = 12.0
	box.content_margin_top = 5.0
	box.content_margin_bottom = 5.0
	return box


func _pw_replay_banner_show() -> void:
	var stage := _pw_replay_stage()
	_pw_replay_clear_stage()
	var plate := PanelContainer.new()
	plate.name = "EnemyMovesBanner"
	plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	plate.add_theme_stylebox_override("panel", _pw_replay_plate(Color("#" + Utils.COLOR_GOLD)))
	var words := VBoxContainer.new()
	words.mouse_filter = Control.MOUSE_FILTER_IGNORE
	words.add_theme_constant_override("separation", 0)
	var head := Label.new()
	head.name = "Head"
	head.text = PW_REPLAY_BANNER
	head.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	head.theme_type_variation = &"DialogTitle"   # a named step (the title face at 22), never a raw size
	head.add_theme_color_override("font_color", Color("#" + Utils.COLOR_GOLD))
	words.add_child(head)
	var hint := Label.new()
	hint.name = "Hint"
	hint.text = PW_REPLAY_SKIP_HINT
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint.theme_type_variation = &"Caption"
	hint.add_theme_color_override("font_color", Utils.UI_TEXT_DIM)
	words.add_child(hint)
	plate.add_child(words)
	stage.add_child(plate)
	# top centre of the view, under the top bar
	var view: Vector2 = get_viewport().get_visible_rect().size
	var want: Vector2 = plate.get_combined_minimum_size()
	plate.position = Vector2(roundf((view.x - want.x) / 2.0), 46.0)
	plate.modulate.a = 0.0
	plate.create_tween().tween_property(plate, "modulate:a", 1.0, 0.15)


func _pw_replay_plaques_show(plaques: Array) -> void:
	"""Each plaque under its province: the digest's own words, rimmed by what
	it is (lost, gained, a battle). Kept inside the view."""
	if plaques.is_empty() or map_area == null or not map_area.has_method("screen_point_of_region"):
		return
	var stage := _pw_replay_stage()
	var view: Vector2 = get_viewport().get_visible_rect().size
	var taken: Array = []
	for row in plaques:
		var at: Vector2 = map_area.screen_point_of_region(str(row.get("region", "")))
		if at.x < 0.0:
			continue
		var tone := str(row.get("tone", ""))
		var rim := Color("#" + Utils.COLOR_GOLD)
		if tone == "bad":
			rim = Color("#" + Utils.COLOR_ERROR)
		elif tone == "good":
			rim = Color("#" + Utils.COLOR_SUCCESS)
		var plate := PanelContainer.new()
		plate.name = "EnemyMovesPlaque"
		plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
		plate.add_theme_stylebox_override("panel", _pw_replay_plate(rim))
		var words := Label.new()
		words.text = str(row.get("text", ""))
		words.add_theme_color_override("font_color", Color("#" + Utils.COLOR_TEXT))
		plate.add_child(words)
		stage.add_child(plate)
		var want: Vector2 = plate.get_combined_minimum_size()
		var spot := Vector2(at.x - want.x / 2.0, at.y + 34.0)
		spot.x = clampf(spot.x, 8.0, maxf(view.x - want.x - 8.0, 8.0))
		spot.y = clampf(spot.y, 44.0, maxf(view.y - want.y - 8.0, 44.0))
		# two plaques never stand on each other: the later one steps down
		var box := Rect2(spot, want)
		var tries := 0
		while tries < 6:
			var hit := false
			for other in taken:
				if (other as Rect2).grow(2.0).intersects(box):
					hit = true
					break
			if not hit:
				break
			box.position.y += want.y + 4.0
			tries += 1
		taken.append(box)
		plate.position = box.position.round()
		plate.modulate.a = 0.0
		plate.create_tween().tween_property(plate, "modulate:a", 1.0, 0.12)


func _on_report_dispatch_requested() -> void:
	"""The report's "whole morning report" door: the box has dismissed (its
	tail runs first); the Dispatch screen opens after it."""
	_open_the_dispatch.call_deferred()


func _open_the_dispatch() -> void:
	if top_bar == null:
		return
	if _is_modal_dialog_open():
		# A question rose as the box put itself away (a capture, a redemption):
		# the press is never lost in silence — the log says where the report
		# waits (review, Dec 8).
		var key := Keys.hint("dispatch")
		add_output("[color=#" + Utils.COLOR_GOLD + "]  The whole morning report waits on the Dispatch screen"
			+ (" " + key if key != "" else "") + " — answer the question in front first.[/color]")
		return
	if str(top_bar.active_screen) != "dispatch":
		top_bar.toggle_screen("dispatch")


func _fun4_read_wake(response) -> void:
	"""The reply's `wake` — only a reply that carries `desk` speaks for it."""
	if response is Dictionary and (response as Dictionary).has("desk"):
		var raw = (response as Dictionary).get("wake", {})
		_fun4_wake = raw if raw is Dictionary else {}
		_fun4_rail_wake(false)


func _fun4_sleeping(field: String) -> Dictionary:
	"""What the sleeping systems hide on `field` (chips / notices / strip), as a
	set — empty when Settings shows every system from the first turn."""
	var out := {}
	if UiSettings.get_show_every_system():
		return out
	var rows = _fun4_wake.get("asleep", [])
	if rows is Array:
		for row in rows:
			if row is Dictionary:
				var names = (row as Dictionary).get(field, [])
				if names is Array:
					for n in names:
						out[str(n)] = true
	return out


func _fun4_rail_wake(refill: bool) -> void:
	"""The rail hides a sleeping system's notices: `notification_bar` keeps every
	row the server sent and shows a system's once it wakes (a row hidden is
	never marked seen, so it rings the turn it first shows). `refill` redraws
	the rail at once, silently (Settings turned)."""
	if notification_bar and notification_bar.has_method("set_hidden_types"):
		notification_bar.set_hidden_types(_fun4_sleeping("notices").keys(), refill)


func _fun4_forget() -> void:
	"""A load or a new campaign: the marks, the strip and what slept go."""
	_fun4_marks = []
	_fun4_coming = []
	_fun4_wake = {}
	if map_area != null and map_area.has_method("set_turn_marks"):
		map_area.set_turn_marks([])
	if _coming_strip != null and is_instance_valid(_coming_strip):
		_coming_strip.set_rows([])
	if top_bar != null and top_bar.has_method("set_sleeping_chips"):
		top_bar.set_sleeping_chips([])
	_fun4_rail_wake(false)


func _pw_after_the_report() -> void:
	"""The report is put away: the provinces it named flash on the map (what
	changed is seen where it changed), the digest's lines are kept in the log,
	and the held autosave toast is said."""
	if _pw_toast_after_report != "":
		ToastLayer.say(_pw_toast_after_report, "letter")
		_pw_toast_after_report = ""
	_pw_say_the_digest(_pw_digest_of(pending_enemy_phase_response), _turn_head_of(pending_enemy_phase_response))


# ── the idle corps in the End Turn gate ─────────────────────────────────────

func _ui5_idle_warning_stands() -> bool:
	# Row IC, lever L4 (the blind reading: "Actions 0/4 — '6 corps have no
	# orders' cannot be acted on"): with no action left nothing can be given
	# to a corps, so it is no reason to stop — the take warning's own rule
	# (`_pw_take_warning_stands`), and the desk's (`today._rows_reach_and_idle`).
	return UiSettings.get_idle_warning() and not _idle_warned and int(actions_remaining) > 0 \
			and not _idle_marshals().is_empty()


func _ui5_idle_sentence() -> String:
	var idle: Array = _idle_marshals()
	var names := PackedStringArray()
	for k in idle:
		if names.size() >= 3:
			break
		names.append(str(k))
	var extra: int = idle.size() - names.size()
	var who := ""
	if extra > 0:
		who = ", ".join(names) + " and %d more" % extra
	elif names.size() == 1:
		who = names[0]
	elif names.size() == 2:
		who = names[0] + " and " + names[1]
	else:
		who = names[0] + ", " + names[1] + " and " + names[2]
	var have := "has" if (idle.size() == 1) else "have"
	return "%s %s no orders yet — press End Turn again to end the day." % [who, have]


func _ic_forget_the_board() -> void:
	"""A load or a new campaign: the lines, the marks and every latch go."""
	_ic_desk = {}
	_goals_told.clear()   # row FUN, Session FUN-3
	_goals_said_later.clear()   # row FUN, FUN-B1
	_goals_pending.clear()
	_ic_danger_warned.clear()
	_ic_strike_warned.clear()
	_ic_first_line_said = false
	if _desk_lines != null and is_instance_valid(_desk_lines):
		_desk_lines.set_desk({}, -1)
	if _turn_end_list != null and is_instance_valid(_turn_end_list):
		_turn_end_list.hide_list()
	if map_area != null and map_area.has_method("set_danger_regions"):
		map_area.set_danger_regions([])
	if map_area != null and map_area.has_method("set_goal_regions"):
		map_area.set_goal_regions([])   # row IC
	_fun4_forget()   # row FUN, FUN-4: the marks, the strip and what slept
	_ic_armies = []
	_ic_enemies_known = []
	_group_from_army = ""


func _ic_say_first_line() -> void:
	"""The desk's once-per-campaign line (`first_open.py`, screen `desk`): said
	once in the log, then acknowledged (the showing sets the latch)."""
	if _ic_first_line_said:
		return
	var fo = _ic_desk.get("first_open")
	if not (fo is Dictionary) or str((fo as Dictionary).get("line", "")) == "":
		return
	_ic_first_line_said = true
	add_output("[color=#" + Utils.COLOR_INFO + "]" + str((fo as Dictionary).get("line", "")) + "[/color]")
	_on_first_open_seen(str((fo as Dictionary).get("screen", "desk")))


func _ic_rows() -> Array:
	"""The desk's TO DECIDE rows, in the backend's order."""
	var out: Array = []
	var rows = _ic_desk.get("decide", [])
	if rows is Array:
		for r in rows:
			if r is Dictionary:
				out.append(r)
	return out


func _ic_danger_regions() -> Array:
	var out: Array = []
	var rows = _ic_desk.get("danger", [])
	if rows is Array:
		for r in rows:
			if r is Dictionary and str(r.get("region", "")) != "":
				out.append(str(r.get("region", "")))
	return out


func _ic_new_danger() -> Array:
	"""The provinces in danger that no turn's end has named yet: [{region, line}]."""
	var out: Array = []
	var rows = _ic_desk.get("danger", [])
	if rows is Array:
		for r in rows:
			if r is Dictionary and str(r.get("region", "")) != "" \
					and not _ic_danger_warned.has(str(r.get("region", ""))):
				out.append(r)
	return out


func _ic_danger_warning_stands() -> bool:
	return not _ic_new_danger().is_empty()


func _ic_strikers() -> Array:
	"""The rows of the men who may attack without orders tonight, not yet named
	by this turn's gate."""
	var out: Array = []
	for r in _ic_rows():
		var row_id := str(r.get("id", ""))
		if row_id.begins_with("strike:") and not _ic_strike_warned.has(row_id):
			out.append(r)
	return out


func _ic_strike_warning_stands() -> bool:
	return not _ic_strikers().is_empty()


func _ic_gate_sentences() -> PackedStringArray:
	"""The log warning's sentences for the two new reasons — and their latches,
	set as they are read: every province now in danger is named (the new ones
	stopped the gate), each striker once a turn."""
	var said := PackedStringArray()
	for r in _ic_new_danger():
		if str(r.get("line", "")) != "":
			said.append(str(r.get("line", "")))
	for region_name in _ic_danger_regions():
		_ic_danger_warned[region_name] = true
	for r in _ic_strikers():
		if str(r.get("text", "")) != "":
			said.append(str(r.get("text", "")))
		_ic_strike_warned[str(r.get("id", ""))] = true
	return said


func _ic_show_turn_end_list() -> void:
	"""Stand the list above the line: every desk row that bites when the turn
	ends or wastes it (tiers 1 and 2), each with its door; End Turn keeps the
	focus, and Up from it reaches the last row."""
	if _turn_end_list == null or not is_instance_valid(_turn_end_list):
		return
	var rows: Array = []
	for r in _ic_rows():
		if int(r.get("tier", 3)) <= 2:
			rows.append(r)
	# (Row IC, Session 4b: no "Tonight" rows head the list any more — the men
	# on their own move as the next turn opens, and nothing is previewed.)
	if rows.is_empty():
		_turn_end_list.hide_list()
		return
	if bottom_left_ui == null or not bottom_left_ui.visible:
		_turn_end_list.hide_list()   # no command window to stand over (minimised, or H)
		return
	_ic_list_rows = rows
	_ic_list_cap = _ic_list_rows_that_fit()
	_ic_stand_the_list()
	set_process(true)


func _ic_stand_the_list() -> void:
	"""The list's rows at its present cap, End Turn's upward neighbour set to
	the last of them, and its place above the line."""
	# With no action left the one remedy still in hand is to take the last
	# order back (the third blind reading: "I am told to decide, but I have no
	# actions left") — said only while the server offers it.
	var closing := IC_LIST_CLOSING
	if int(actions_remaining) <= 0 and bool(_take_back_offer.get("available", false)):
		closing = IC_LIST_NO_ACTIONS + closing
	_turn_end_list.show_rows(_ic_list_rows, closing, _ic_list_cap)
	_ic_list_stood_frame = Engine.get_process_frames()
	var last: Button = _turn_end_list.last_button()
	if last != null and end_turn_button != null:
		end_turn_button.focus_neighbor_top = end_turn_button.get_path_to(last)
		last.focus_neighbor_bottom = last.get_path_to(end_turn_button)
	_ic_place_turn_end_list()


func _ic_list_room() -> float:
	"""The height the list may take: the log's own, above the command line
	(the list stands over the log, never over the marshals above it); half
	the view where the log is put away (the slim bar)."""
	var line_row := command_input.get_parent() as Control
	if line_row == null:
		return size.y * 0.5
	if output_scroll == null or not output_scroll.is_visible_in_tree():
		return size.y * 0.5
	return line_row.get_global_rect().position.y - 4.0 - output_scroll.get_global_rect().position.y


func _ic_list_rows_that_fit() -> int:
	"""A first reckoning of how many rows the room takes (a narrow window
	wraps each row to two lines); `_ic_place_turn_end_list` takes one more
	off while the laid-out list still stands taller than its room."""
	var line_row := command_input.get_parent() as Control
	var narrow: bool = line_row != null and line_row.size.x < IC_LIST_NARROW_BELOW
	var row_px: float = IC_LIST_ROW_PX * (2.0 if narrow else 1.0)
	return clampi(int(floor((_ic_list_room() - IC_LIST_CHROME_PX) / row_px)), IC_LIST_MIN_ROWS, 6)


func _ic_place_turn_end_list() -> void:
	"""The list floats just above the command line, as wide as the line's row
	and as tall as its rows — over the log, whose last lines say the same
	thing. It changes nothing in the window's own layout."""
	if _turn_end_list == null or command_input == null:
		return
	var row := command_input.get_parent() as Control
	if row == null:
		return
	var anchor := row.get_global_rect()
	if not is_equal_approx(_turn_end_list.custom_minimum_size.x, anchor.size.x):
		_turn_end_list.custom_minimum_size = Vector2(anchor.size.x, 0.0)
	var want: Vector2 = _turn_end_list.get_combined_minimum_size()
	# A row that wraps knows its height only once it has been laid out at its
	# width: measured in the frame it was built, every row read as tall as its
	# words stacked one a line, and the list fell to its floor (the review).
	# So the "one row fewer" reckoning waits a frame after the rows are stood.
	var measured: bool = Engine.get_process_frames() > _ic_list_stood_frame + 1
	if measured and want.y > _ic_list_room() + 2.0 and _ic_list_cap > IC_LIST_MIN_ROWS \
			and _ic_list_rows.size() > IC_LIST_MIN_ROWS:
		_ic_list_cap -= 1          # still taller than the log: one row fewer, counted on its last line
		_ic_stand_the_list()
		return
	# Lever L6 (both blind readings: the log's last reply showed above the
	# list, cut off mid-line, and was read as one more matter): while the log
	# is on show the panel covers its WHOLE room — its rows keep to the foot,
	# beside the line. On the slim bar (the log put away) it is as tall as its rows.
	var tall: float = want.y
	if output_scroll != null and output_scroll.is_visible_in_tree():
		tall = maxf(want.y, _ic_list_room())
	var box := Vector2(want.x, tall)
	if not _turn_end_list.size.is_equal_approx(box):
		_turn_end_list.size = box
	# Its foot stands just above the line — always: the command line and End
	# Turn are never covered (a list too tall for a very short view rises
	# toward the top bar instead).
	var at := Vector2(anchor.position.x, anchor.position.y - 4.0 - tall)
	if not _turn_end_list.position.is_equal_approx(at):
		_turn_end_list.position = at


func _ic_open_designs() -> void:
	"""Row FUN, Session FUN-3: the goal line's door to the Emperor's Designs —
	the Cabinet opened on its road page (the same page F1 → The Emperor's
	Designs shows; the same guards as every Cabinet door)."""
	if not diplomacy_wizard or _is_modal_dialog_open():
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	if diplomacy_wizard.has_method("open_designs"):
		diplomacy_wizard.open_designs()


func _ic_take_the_keyboard_back() -> void:
	"""The card's last row was set aside from the keyboard: the line takes it."""
	if command_input != null and command_input.editable and not _is_modal_dialog_open():
		command_input.grab_focus()
		_resume_editing()


func _ic_goals() -> Array:
	"""The desk's war goals ([] when none is set)."""
	var raw = _ic_desk.get("goals", [])
	return raw if raw is Array else []


func _ic_goal_rings() -> Array:
	"""The goals the map rings: still to be won, and placed (the fog keeps an
	army's province where we cannot see him — the server leaves it blank)."""
	var out: Array = []
	for goal in _ic_goals():
		if not (goal is Dictionary) or str(goal.get("status", "")) != "open":
			continue
		var region := str(goal.get("region", ""))
		if region == "":
			continue
		out.append({"region": region, "label": "War goal: " + str(goal.get("shown", region))})
	return out


func _ic_enemies_of(response) -> Array:
	"""The courts we are at war with, read off the reply's war rows (every court
	of a shared war). [] when the reply carries no war rows."""
	var out: Array = []
	if not (response is Dictionary):
		return out
	var wars_block = (response as Dictionary).get("active_wars", {})
	var wars = wars_block.get("wars", []) if wars_block is Dictionary else []
	if not (wars is Array):
		return out
	for w in wars:
		if not (w is Dictionary) or str(w.get("status", "")) != "war":
			continue
		var courts: Array = []
		courts.append(str(w.get("opponent", "")))
		var opponents = w.get("opponents", [])
		if opponents is Array:
			courts.append_array(opponents)
		var members = w.get("coalition_member_rows", [])
		if members is Array:
			for m in members:
				if m is Dictionary:
					courts.append(str(m.get("opponent", "")))
		for court in courts:
			var c := str(court)
			if c != "" and not out.has(c):
				out.append(c)
	return out
