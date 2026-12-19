extends "res://scripts/main_orders.gd"

# =============================================================================
# main_return.gd — what waits while a card or letter is up, and how control comes back: the stashes, the routes, the battle days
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


func _take_pending_battle_days(response: Dictionary) -> void:
	"""K12: update the copy only from a response that carries the key; a
	changed list is a new gate."""
	if not response.has("pending_battle_days"):
		return
	var raw = response.get("pending_battle_days")
	var rows: Array = []
	if raw is Array:
		for row in raw:
			if row is Dictionary:
				rows.append(row)
	if JSON.stringify(rows) != JSON.stringify(pending_battle_days):
		_day_warned = false
	pending_battle_days = rows
	_prune_the_days(response)


func _prune_the_days(response: Dictionary) -> void:
	"""BA3-X18: a response that carries `open_battle_days` (the enemy keys of every
	day still open and alive on the server) retires every day the client holds that
	is not among them — its latest block (so a chip in an OLD log line goes dim),
	its remembered table, a held table, a say-later, and a follow-up (unless this
	very response speaks of the day: his clash that closed it is still to be seen).
	An older server has no key: nothing is pruned."""
	if not response.has("open_battle_days"):
		return
	var raw = response.get("open_battle_days")
	if not (raw is Array):
		return
	var open_keys := {}
	for k in raw:
		open_keys[str(k)] = true
	for key in _day_latest.keys():
		if not open_keys.has(str(key)):
			_day_latest.erase(key)
	for key in _day_tables.keys():
		if not open_keys.has(str(key)):
			_day_tables.erase(key)
	var speaks: bool = response.get("battle_day") is Dictionary
	if _day_table_held is Dictionary and (_day_table_held as Dictionary).get("day") is Dictionary \
			and not open_keys.has(str(((_day_table_held as Dictionary)["day"] as Dictionary).get("enemy", ""))) \
			and not speaks:
		_day_table_held = null
	if _day_say_later is Dictionary and not open_keys.has(str((_day_say_later as Dictionary).get("enemy", ""))) \
			and not speaks:
		_day_say_later = null
	if _day_followup is Dictionary and (_day_followup as Dictionary).get("day") is Dictionary \
			and not open_keys.has(str(((_day_followup as Dictionary)["day"] as Dictionary).get("enemy", ""))) \
			and not speaks:
		_day_followup = null


func _day_warning_stands() -> bool:
	"""K12: an open day awaits our word and has not yet stopped this gate."""
	return not pending_battle_days.is_empty() and not _day_warned


func _day_gate_sentence(row: Dictionary) -> String:
	var left := int(row.get("ours", 0))
	var lead := str(row.get("lead_shown", ""))
	var field := str(row.get("field_shown", ""))
	var foe := str(row.get("enemy_shown", ""))
	var tail := "End the turn and %s answers alone." % foe
	# Row PW (plain words): "The day at X still hangs — Ney holds 2 points.
	# End the turn and Mack answers alone."
	tail = "End the turn and %s decides alone." % foe
	if left > 0:
		return "The battle at %s has no winner yet — %s still has %s to spend. %s" % [field, lead, Utils.plural(left, "battle point"), tail]
	return "The battle at %s has no winner yet — %s can still wait, pull back or withdraw. %s" % [field, lead, tail]

func _configure_response_routes():
	"""Centralize modal response ordering for _on_command_result()."""
	# Order in these arrays is the precedence contract.
	_pre_hud_response_routes = [
		# Row FUN, FUN-B2: a key battle the player ordered waits for his card —
		# first of all, since nothing has happened yet and nothing else may.
		{"id": "battle_hand", "matches": "_response_has_battle_hand_route", "show": "_route_battle_hand_response"},
		{"id": "objection", "matches": "_response_has_objection_route", "show": "_route_objection_response"},
		{"id": "glorious_charge", "matches": "_response_has_glorious_charge_route", "show": "_route_glorious_charge_response"},
	]
	# LV-12 (row EP F1): `result_first` marks the modals the command did NOT
	# ask for — popped off the PopupQueue, they merely ride whatever response
	# comes next. Every route here returns BEFORE `_display_result`, so a
	# letter riding an order swallowed the order's own result: measured in the
	# live review, an armistice envoy and a settlement offer rode `Ney, attack
	# Archduke Charles`, and Berthier's report, the casualties and the strength
	# lines never printed. Such a route now renders the command's result first
	# (the BD §14.1 discipline, applied to the envoy family). The unmarked
	# routes ARE the command's result — its capture, its objection, its
	# confirm, its clarification, its interrupt — or render it themselves
	# (the redemption arm).
	_post_hud_response_routes = [
		{"id": "commitment_paradox", "matches": "_response_has_commitment_paradox_route", "show": "_route_commitment_paradox_response", "result_first": true},
		# LV-22 (row EP F3): the capture IS what the command asked for, but its
		# question still waits behind Berthier's report — a battle that ends in
		# a capture used to lose the report to the Plunder/Secure modal.
		{"id": "capture_choice", "matches": "_response_has_capture_choice_route", "show": "_route_capture_choice_response", "result_first": true},
		{"id": "marshal_petition", "matches": "_response_has_marshal_petition_route", "show": "_route_marshal_petition_response", "result_first": true},
		{"id": "diplomatic_objection", "matches": "_response_has_diplomatic_objection_route", "show": "_route_diplomatic_objection_response"},
		{"id": "incoming_proposal", "matches": "_response_has_incoming_proposal_route", "show": "_route_incoming_proposal_response", "result_first": true},
		{"id": "incoming_settlement_offer", "matches": "_response_has_incoming_settlement_offer_route", "show": "_route_incoming_settlement_offer_response", "result_first": true},
		{"id": "proposal_confirm", "matches": "_response_has_proposal_confirm_route", "show": "_route_proposal_confirm_response"},
		{"id": "clarification", "matches": "_response_has_clarification_route", "show": "_route_clarification_response"},
		{"id": "interrupt", "matches": "_response_has_interrupt_route", "show": "_route_interrupt_response"},
		{"id": "diplomatic_sabotage", "matches": "_response_has_sabotage_route", "show": "_route_sabotage_response", "result_first": true},
		{"id": "vassal_rebellion", "matches": "_response_has_vassal_rebellion_route", "show": "_route_vassal_rebellion_response", "result_first": true},
		{"id": "redemption_event", "matches": "_response_has_redemption_route", "show": "_route_redemption_response"},
	]
	_post_answer_response_routes = _post_hud_response_routes.filter(
		func(route): return str(route.get("id", "")) != "redemption_event")


func _response_has_battle_hand_route(response: Dictionary) -> bool:
	# (FUNB2-36: a card with no record of its field is no card — it raised no
	# window and left the command line shut; such a reply is an ordinary one)
	var block = response.get("battle_hand")
	return block is Dictionary and (block as Dictionary).get("record") is Dictionary \
			and battle_diorama != null and battle_diorama.has_method("show_hand")


func _mark_watched(node, seen: Dictionary) -> void:
	"""Every tableau of the battle `seen` anywhere in a reply — the result's
	own, its event's, a report row's — is marked not to be raised (the log's
	link still opens it)."""
	if node is Dictionary:
		for key in (node as Dictionary).keys():
			var value = (node as Dictionary)[key]
			if value is Dictionary and str(key) in ["battle_diorama", "diorama"] \
					and _the_same_battle(seen, value as Dictionary):
				(value as Dictionary)["significant"] = false
				(value as Dictionary)["watched"] = true      # FUN-B4: read by the enemy phase's scan
				continue
			if value is Dictionary or value is Array:
				_mark_watched(value, seen)
	elif node is Array:
		for value in (node as Array):
			if value is Dictionary or value is Array:
				_mark_watched(value, seen)


func _response_has_objection_route(response: Dictionary) -> bool:
	var is_tactical_objection = response.get("success", false) and response.has("state") and response.state == "awaiting_player_choice"
	var is_strategic_objection = response.get("success", false) and response.has("pending_objection") and response.pending_objection == true
	if DEBUG_VERBOSE:
		print("4. IS_OBJECTION CHECK: tactical=", is_tactical_objection, " strategic=", is_strategic_objection, " => ", is_tactical_objection or is_strategic_objection)
	return is_tactical_objection or is_strategic_objection

func _response_has_glorious_charge_route(response: Dictionary) -> bool:
	return response.has("pending_glorious_charge") and response.pending_glorious_charge

func _response_has_commitment_paradox_route(response: Dictionary) -> bool:
	return (
		response.has("commitment_paradox_popup")
		and response.commitment_paradox_popup != null
		and commitment_paradox_popup != null
	)

func _route_commitment_paradox_response(response: Dictionary):
	commitment_paradox_popup.show_paradox(response.commitment_paradox_popup)

func _response_has_capture_choice_route(response: Dictionary) -> bool:
	if not (response.has("pending_capture_choice") and response.pending_capture_choice):
		return false
	# An end-turn response carries the whole narrative of the turn. Let it be
	# told; the question waits for control to come back (see
	# `pending_capture_response`).
	if response.has("enemy_phase") and response.enemy_phase != null:
		pending_capture_response = response
		return false
	return true

func _response_has_marshal_petition_route(response: Dictionary) -> bool:
	# Jealousy v3.2: the PopupQueue delivers the petition under
	# `marshal_petition`; ESP-2 also attaches it directly to the
	# declare-war command result.
	return (
		response.has("marshal_petition")
		and response.marshal_petition != null
		and marshal_petition_dialog != null
	)

func _route_marshal_petition_response(response: Dictionary):
	marshal_petition_dialog.show_petition(response.marshal_petition)

# NA-6b: The Proclamation is deliberately NOT a pre-empting route.
# A formation fires inside advance_turn, so its response is the one
# carrying `enemy_phase` — and every entry in `_post_hud_response_routes`
# returns from `_on_command_result` BEFORE the enemy-phase dialog, the
# turn result text, strategic reports and the Morning Dispatch are shown,
# and without re-enabling input. Routing the card there swallowed the
# whole end-turn tail and soft-locked the terminal.
#
# Instead the card is STASHED the moment the response arrives — ahead of
# all routing, so a higher-precedence modal (capture choice, objection)
# cannot destroy it either — and shown at the points where the player
# would otherwise regain control.
func _stash_proclamation(response: Dictionary) -> void:
	if response.has("nation_proclamation") and response.nation_proclamation != null:
		pending_proclamation_data = response.nation_proclamation


func _ending_known(cause: String) -> bool:
	if cause == "" or cause in _endings_shown:
		return true
	for queued in pending_ending_queue:
		if queued is Dictionary and str(queued.get("cause", "")) == cause:
			return true
	return false


func _consider_ending(payload: Dictionary) -> void:
	if _ending_known(str(payload.get("cause", ""))):
		return
	pending_ending_queue.append(payload)


func _last_game_state_for_ending() -> Dictionary:
	if _last_command_response is Dictionary:
		var gs = _last_command_response.get("game_state")
		if gs is Dictionary:
			return gs
	return {}


# ── PT-B1: the redemption stash ───────────────────────────────────────────
# `_route_response_ui` returns on the FIRST match and `redemption_event` is
# the LAST of twelve routes, so any of the eleven above it — measured with
# Denmark's standing non-aggression pact at index 4 — discarded the whole
# response and the redemption with it. There was no recovery:
# `check_redemption_threshold` returns None forever once `redemption_pending`
# is set, and it is set at GENERATION. Bernadotte reached trust 2 on turn 12
# and never asked again in the following 19 responses.
#
# Same property as the Proclamation, the letter-book and the diorama: popped
# server-side, so a response that drops it loses the moment permanently.
# Same discipline, therefore — stash on arrival, raise on control return.
func _stash_redemption(response: Dictionary) -> void:
	# `enemy_phase` responses are excluded deliberately: that path has its own
	# handler (`_on_enemy_phase_dismissed`), and `_response_has_redemption_route`
	# carries the identical guard. Stashing here would double-show.
	if response.has("enemy_phase"):
		return
	if response.has("redemption_event") and response.redemption_event != null:
		pending_redemption_data = response.redemption_event


# ── BD: the Battle Diorama stash-and-raise (the NA-6b discipline) ──────────
# The tableau is STASHED at response arrival and raised only when control
# returns, after the whole response has rendered — never above it.

func _stash_diorama(response: Dictionary) -> void:
	# The player's own battle: auto-play whenever the payload is significant
	# (the eval §7 Q2 predicate — a battle the player ordered is the payoff
	# of their own command; one click skips it).
	var payload = response.get("battle_diorama")
	if payload is Dictionary and not payload.is_empty():
		last_battle_diorama = payload
		if bool(payload.get("significant", false)):
			pending_diorama_data = payload

	# FA slice 3 review round (R2-F7): a battle fought under a STANDING
	# order carries its tableau on the report ROW (`_combat_carry` lifts
	# it); it was built and discarded one level down. Same predicate.
	for report in response.get("strategic_reports", []):
		if report is Dictionary:
			var row_payload = report.get("battle_diorama")
			if row_payload is Dictionary and not row_payload.is_empty():
				last_battle_diorama = row_payload
				if bool(row_payload.get("significant", false)):
					pending_diorama_data = row_payload

	# NV-7: a fleet action. There are exactly two ways to cause one and
	# both stake a campaign on it, so it always auto-plays — the backend
	# builder says so with significant=true rather than the client deciding.
	var sea = response.get("naval_diorama")
	if sea is Dictionary and not sea.is_empty():
		last_battle_diorama = sea
		if bool(sea.get("significant", false)):
			pending_diorama_data = sea

	# Enemy-phase battles arrive UNINVITED — only a DRAMATIC battle on the
	# player's own line seizes the screen (a broken line, a fallen province,
	# a decisive field). Routine incoming raids stay one click away behind
	# the dialog's "⚔ View the field" links (eval §2 fun-curve).
	var phase = response.get("enemy_phase")
	if phase is Dictionary:
		_phase_battle = null            # FUNB1-12: a new turn's phase — its own battle, or none
		_phase_battle_watched = null
		var best = null
		var best_weight := -1
		for nation in phase.get("nations", {}):
			var nation_data = phase.nations[nation]
			for action in nation_data.get("actions", []):
				if not (action is Dictionary):
					continue
				# NV-7 review: an enemy-phase FLEET ACTION (the player's own
				# fleet intercepting an AI expedition, an AI diversion
				# caught) carries `naval_diorama`, not `battle_diorama` —
				# the original scan read only the land key, so the sea
				# tableau could never stash from the enemy phase. Same
				# player-side + dramatic bar as the land battles.
				var p = action.get("battle_diorama")
				if not (p is Dictionary) or p.is_empty():
					p = action.get("naval_diorama")
				if not (p is Dictionary) or p.is_empty():
					continue
				if str(p.get("player_side", "")) == "":
					continue
				if not bool(p.get("dramatic", false)):
					continue
				if bool(p.get("watched", false)):
					continue          # Row FUN, FUN-B4: fought by his hand already — never shown twice
				var weight := int(p.get("attacker", {}).get("casualties_total", 0)) \
					+ int(p.get("defender", {}).get("casualties_total", 0))
				if weight > best_weight:
					best_weight = weight
					best = p
		if best != null:
			last_battle_diorama = best
			pending_diorama_data = best
			_phase_battle = best         # FUNB1-12: it opens on the field before the list (`_phase_battle_opens_first`)


func _the_battle_is_closed() -> void:
	"""Wait for the player to close the battle window (an old day's table being
	parked for a word is no close)."""
	while battle_diorama != null:
		await battle_diorama.dismissed
		if not _day_parking and not battle_diorama.visible:
			return


# ── BA-3: the day's points ────────────────────────────────────────────────────
# A great battle that does not decide the day opens a day: the table's panel
# (battle_acts.gd) offers chips, each an order the game already has (or one of
# three words: stand / leave it / break off). The table is closed while the
# answer is read and raised again by the ONE raise chain: HIS clash after ours,
# or the settled frame with the new `battle_day` block (the panel updates in
# place). A question (the objection, the muster) parks the table until it is
# answered; the answer carries `battle_day` again.

func _day_plain(block: Dictionary) -> Dictionary:
	"""A block without the tableaux it carried (`reply_diorama`, `reply.diorama`)."""
	var out := block.duplicate(true)
	out.erase("reply_diorama")
	if out.get("reply") is Dictionary:
		(out["reply"] as Dictionary).erase("diorama")
	return out


func _day_chip_live(command: String) -> bool:
	"""A chip written into the log is pressable only while the latest block the
	client holds for its day still offers that very word."""
	for key in _day_latest:
		var b = _day_latest[key]
		if not (b is Dictionary) or not bool(b.get("open", false)) \
				or str(b.get("awaits", "")) != "ours" or bool(b.get("pending", false)):
			continue
		for chip in b.get("chips", []):
			if chip is Dictionary and bool(chip.get("ok", false)) \
					and _day_chip_command(chip, str(b.get("enemy", ""))) == command:
				return true
	return false


func _remember_day_block(b) -> void:
	if b is Dictionary and str(b.get("enemy", "")) != "":
		_day_latest[str(b["enemy"])] = _day_plain(b)


func _the_days_latest_table(enemy: String, fallback):
	"""BA5-D2: the last tableau the client holds for the day against `enemy`
	(ours, then his over it - `_remember_day_tables`), else `fallback`."""
	var latest = _day_tables.get(enemy, null) if DAY_SHOWS_ITS_LATEST_CLASH else null
	return latest if latest is Dictionary else fallback


func _the_day_raises(data) -> void:
	"""BA5-D2: a day's tableau that is RAISED - a later clash of ours, his answering
	clash, the settled frame - is the day's latest table, whatever road brought it:
	the log's "View the field" opens it, and a word given with no clash (break off,
	stand, night) closes on it. (His clash after a word that raised the muster's
	question came by a road `_remember_day_tables` does not read: it was shown, and
	the day then closed on OUR clash before it - found by pressing it in the real
	client, tools/ba4_mode_c_walk.py `finish`.) A replay from the log or from the
	enemy phase's list is shown directly and never comes here."""
	if not DAY_SHOWS_ITS_LATEST_CLASH or not (data is Dictionary) \
			or not ((data as Dictionary).get("day") is Dictionary):
		return
	last_battle_diorama = data
	var key := str(((data as Dictionary)["day"] as Dictionary).get("enemy", ""))
	if key != "":
		_day_tables[key] = data


func _remember_day_table(p, live: bool = false) -> void:
	"""`live`: the tableau's `day` is the day AS IT STANDS (the enemy phase's
	tableaux at dawn carry chips and all): its block is kept as the latest too."""
	if p is Dictionary and p.get("day") is Dictionary:
		var key := str((p["day"] as Dictionary).get("enemy", ""))
		if key != "":
			_day_tables[key] = p
			# BA3-X17: a `follows` day is the day as OUR clash left it (chips gone, his
			# clash next) — a snapshot; it never replaces the live block remembered from
			# the response's own `battle_day` / his tableau
			if live and not bool((p["day"] as Dictionary).get("follows", false)):
				_remember_day_block(p["day"])


func _remember_day_tables(response: Dictionary) -> void:
	"""Every tableau of a response that carries a `day`, by the day's enemy: the
	settled frame a later word re-shows, and the table the notice opens; and the
	latest block of every day the response speaks of."""
	_remember_day_table(response.get("battle_diorama"))
	var reply = response.get("battle_day")
	_remember_day_block(reply)
	if reply is Dictionary and reply.get("reply") is Dictionary:
		_remember_day_table((reply["reply"] as Dictionary).get("diorama"))
	for report in response.get("strategic_reports", []):
		if report is Dictionary:
			_remember_day_table(report.get("battle_diorama"))
	var phase = response.get("enemy_phase")
	if phase is Dictionary and phase.get("nations") is Dictionary:
		for nation in phase["nations"]:
			var data = phase["nations"][nation]
			if data is Dictionary:
				for action in data.get("actions", []):
					if action is Dictionary:
						_remember_day_table(action.get("battle_diorama"), true)
	for event in response.get("events", []):
		if event is Dictionary:
			_remember_day_table(event.get("diorama"), true)


func _remember_days(days: Array) -> void:
	"""`GET /battle_day` hands over every open day, and each day's `reply_diorama`
	ONCE (it is popped on the server): all of them are kept here, so a table
	closed meanwhile does not lose its tableau."""
	for d in days:
		if not (d is Dictionary):
			continue
		_remember_day_block(d)
		var tab = d.get("reply_diorama")
		if tab is Dictionary and not (tab as Dictionary).is_empty():
			var copy: Dictionary = (tab as Dictionary).duplicate(true)
			copy["day"] = _day_plain(d)
			_day_tables[str(d.get("enemy", ""))] = copy


func _day_fresh(payload):
	"""A tableau replayed from a stored payload (the log's "View the field", the
	enemy phase's list): its `day` is read again from the latest block the client
	holds for that enemy; with none, its chips are stripped (the lines told
	only). A lit chip on a stale purse is never shown."""
	if not (payload is Dictionary) or not ((payload as Dictionary).get("day") is Dictionary):
		return payload
	var out: Dictionary = (payload as Dictionary).duplicate(true)
	var key := str((out["day"] as Dictionary).get("enemy", ""))
	if _day_latest.has(key):
		out["day"] = (_day_latest[key] as Dictionary).duplicate(true)
	else:
		(out["day"] as Dictionary)["chips"] = []
	return out


func _stash_battle_day(response: Dictionary) -> void:
	"""The day's own surfaces, through the stash chokepoint. Which battles open
	the table stays `_stash_diorama`'s rule; only the answer to a word we gave
	puts the table back up (a later clash, his clash, or the settled frame)."""
	_remember_day_tables(response)
	var bd = response.get("battle_day")
	if not (bd is Dictionary) or bd.is_empty():
		return
	if bool(bd.get("pending", false)):
		return   # a question is out: the table stays parked, its answer carries the day again
	var asked := _day_word_sent
	_day_word_sent = false
	var held = _day_table_held
	_day_table_held = null
	var reply = bd.get("reply")
	var his = reply.get("diorama") if reply is Dictionary else null
	var mine = response.get("battle_diorama")
	var has_mine: bool = mine is Dictionary and not (mine as Dictionary).is_empty()
	var has_his: bool = his is Dictionary and not (his as Dictionary).is_empty()
	if has_his:
		_day_followup = his
	if not asked:
		# a word typed by hand is not silent: the day as it stands, in the log
		# (a clash the word fought shows its own table by the ordinary rule)
		var told = bd.get("told", [])
		if told is Array and not (told as Array).is_empty() and not has_mine and not has_his:
			_day_say_later = bd.duplicate(true)   # told by the control-return tail, after the reply
		return
	_day_answer_pending = true               # BA3-X22: raised by the chain, or over the list
	if has_mine:
		pending_diorama_data = mine          # a later clash of a day is always shown
		last_battle_diorama = mine
		_day_settled_for = null
	elif has_his:
		pending_diorama_data = _day_followup
		_day_followup = null
		_day_settled_for = null
	else:
		# BA5-D2: the settled frame is the day's LATEST clash (`_day_tables`: ours,
		# then his over it) - not the table that was up when the word was given. A
		# table re-opened from the log's "View the field" was an earlier clash, and
		# the day's closing lines stood under its men and its dice (two blind readers
		# of the frames: two clashes on one screen).
		var base = _the_days_latest_table(str(bd.get("enemy", "")), held)
		if not (base is Dictionary):
			base = _day_tables.get(str(bd.get("enemy", "")), null)
		if base is Dictionary:
			var again: Dictionary = (base as Dictionary).duplicate(true)
			again["day"] = _day_plain(bd)
			pending_diorama_data = again
			_day_settled_for = again          # the settled frame: honoured for THIS payload only
		else:
			_say_the_day(bd)


func _release_the_day_panel() -> void:
	"""The panel latched on its press and main refused the word: let the chips go."""
	if battle_diorama != null and battle_diorama.visible and battle_diorama._acts != null:
		battle_diorama._acts.release_the_day()


func _refresh_the_day(enemy: String) -> void:
	"""A table shows a day that awaits HIS word (it opened on a road that did not
	carry his answer): ask the server once; it has run his answer by now."""
	if api_client == null or enemy == "":
		return
	api_client.get_battle_day(func(response): _on_day_refreshed(enemy, response))


func _on_day_refreshed(enemy: String, response) -> void:
	if not (response is Dictionary) or not bool(response.get("success", false)):
		return
	var days = response.get("days", [])
	if days is Array:
		_remember_days(days)
	if battle_diorama == null or not battle_diorama.visible or _battle_word_in_flight:
		return
	# the table still on the screen must be this enemy's day
	var shown = (battle_diorama._data as Dictionary).get("day") if battle_diorama._data is Dictionary else null
	if not (shown is Dictionary) or str((shown as Dictionary).get("enemy", "")) != enemy:
		return
	var pick = null
	for d in days:
		if d is Dictionary and str(d.get("enemy", "")) == enemy:
			pick = d
			break
	if pick == null:
		return
	var tab = pick.get("reply_diorama")
	var has_tab: bool = tab is Dictionary and not (tab as Dictionary).is_empty()
	if not has_tab and str(pick.get("awaits", "")) == "theirs" and bool(pick.get("open", false)):
		return   # still his: no chips, nothing new to show (and no second ask)
	if not has_tab and str(pick.get("awaits", "")) == "ours" and (pick.get("chips", []) as Array).is_empty() \
			and not bool(pick.get("pending", false)):
		return   # ours, and the server offers no chips either: nothing new
	var block := _day_plain(pick)
	var data = null
	var settled := false
	if has_tab:
		data = (tab as Dictionary).duplicate(true)
	else:
		data = (_the_days_latest_table(enemy, battle_diorama._data) as Dictionary).duplicate(true)   # BA5-D2
		settled = true
	data["day"] = block
	_remember_day_table(data)
	var standalone := _diorama_standalone
	_park_the_day_table()
	battle_diorama.show_diorama(data, not settled)
	_diorama_standalone = standalone


func _park_the_day_table() -> void:
	"""Close the table WITHOUT handing control back (the dismissal handler
	returns early when the table is not standalone): a question, or the next
	table, comes up in its place."""
	if battle_diorama != null and battle_diorama.visible:
		_diorama_standalone = false
		_day_parking = true      # BA3-X22: a park is not a dismissal (no follow-up raised by it)
		battle_diorama._on_close_pressed()
		_day_parking = false


func _dismiss_day_notice(enemy: String) -> void:
	"""The day is over: its rail row does not invite again."""
	if notification_bar == null:
		return
	for n in notification_bar.current_notifications:
		if n is Dictionary and str(n.get("type", "")) == "battle_day_awaits":
			var details = n.get("details", {})
			if details is Dictionary and str(details.get("enemy", "")) == enemy:
				notification_bar._on_dismiss_pressed(str(n.get("id", "")))
				return


func _the_same_battle(a: Dictionary, b: Dictionary) -> bool:
	"""Two tableau payloads of one battle: the same object, or the same name,
	turn and province."""
	if is_same(a, b):
		return true
	for key in ["battle_name", "turn", "region"]:
		if str(a.get(key, "")) == "" or str(a.get(key, "")) != str(b.get(key, "")):
			return false
	return true


func _queue_pinned_refresh() -> void:
	"""UXR-D4: one re-read of the pinned screen per frame, however many
	roads ask for it in that frame."""
	if _pinned_refresh_queued or top_bar == null or not top_bar.has_method("is_pinned") \
			or not top_bar.is_pinned():
		return
	_pinned_refresh_queued = true
	call_deferred("_refresh_pinned_now")


func _refresh_pinned_now() -> void:
	_pinned_refresh_queued = false
	if top_bar != null and top_bar.has_method("refresh_pinned"):
		top_bar.refresh_pinned()


# IGR-F: the letter-book follows the Proclamation's discipline exactly, and
# for the same reason. It is NOT a `_post_hud_response_routes` entry: every
# entry there returns from `_on_command_result` BEFORE `_display_result`, so
# routing it would have swallowed the output of whatever command the player
# had just typed — which is precisely the "interrupts a command in flight"
# complaint this slice exists to answer. It would have replaced a storm of
# modals with a surface that eats your orders.
#
# So it is STASHED on arrival and raised only where the player would
# otherwise regain control, behind the Proclamation.
func _stash_relay(response: Dictionary) -> void:
	"""CR-7-3: remember the relayed tail (if the backend handed one back).
	A response that carries `dropped_sequel` ALWAYS resets the stash — a
	tail the backend refused, held for its moment or named a contradiction
	arrives with no `relay_command`, and must never be filled from an older
	one."""
	if typeof(response) != TYPE_DICTIONARY or not response.has("dropped_sequel"):
		return
	var relay = response.get("relay_command")
	pending_relay_command = str(relay) if relay is String and relay != "" else ""


func _stash_understood(response: Dictionary) -> void:
	"""Row IC, Session 2 (IC-8): a typed line the backend HELD because a part of
	it was not taken (`refusal: not_taken`, or an exact order's line that could
	not be carried) comes back with the line as understood. Every response
	resets it."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var line = response.get("understood")
	pending_understood_command = str(line) if line is String and line != "" \
		and not bool(response.get("success", false)) else ""


func _fill_pending_understood() -> void:
	"""… and it is written on the command line when control returns - an empty
	line only (the line is the player's), never sent: the next Enter sends
	exactly what is shown."""
	if pending_understood_command == "":
		return
	if _chip_command_in_flight or command_input == null or not command_input.editable:
		return
	var cmd := pending_understood_command
	pending_understood_command = ""
	if command_input.text.strip_edges() != "":
		_offer_beside_line(cmd, false)
		return
	command_input.text = cmd
	command_input.caret_column = cmd.length()
	_refresh_suggestions()
	_readback_sync()   # the line as understood is read


func _stash_remedy(response: Dictionary) -> void:
	"""CF-4: remember a refusal's one-verb remedy (`remedy_command`). Every
	response resets it — the key is absent on every reply but the refusal
	that named it, so an older remedy never outlives the next answer."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var remedy = response.get("remedy_command")
	pending_remedy_command = str(remedy) if remedy is String and remedy != "" else ""


func _fill_pending_remedy() -> void:
	"""CF-4: put the remedy in the ↳ offer slot when control returns — beside
	the line, never on it (the line is the player's, CC-0), never sent. A
	relay waiting on the same return takes the line first; the remedy then
	waits beside it like any offer."""
	if pending_remedy_command == "":
		return
	if _chip_command_in_flight or command_input == null or not command_input.editable:
		return
	var cmd := pending_remedy_command
	pending_remedy_command = ""
	_offer_beside_line(cmd, false)
	_readback_sync()   # Session UI-6: the seam the readback design names


func _fill_pending_relay() -> void:
	"""CR-7-3: put the relayed tail on the command line, once, when control
	returns. Fills only an EMPTY line (never over something the player is
	typing), never while a chip command is mid-flight, and never sends."""
	if pending_relay_command == "":
		return
	if _chip_command_in_flight or command_input == null or not command_input.editable:
		return
	if command_input.text.strip_edges() != "":
		# CC-0: over the player's own typing the tail is not lost either —
		# it waits beside the line, one Tab away, still the unchanged tail.
		var held := pending_relay_command
		pending_relay_command = ""
		_last_relay_fill = held
		_offer_beside_line(held, false)
		return
	var cmd := pending_relay_command
	pending_relay_command = ""
	command_input.text = cmd
	command_input.caret_column = cmd.length()
	_last_relay_fill = cmd
	_refresh_suggestions()
	_readback_sync()   # Session UI-6: the relayed tail on the line is read


func _stash_petition(response: Dictionary) -> void:
	"""FA slice 6 (FA-5): the marshal petition riding an END-TURN response.
	The backend defers every choice popup beside `enemy_phase` on purpose
	(the route table would swallow the turn report), so the petition rides
	`deferred_marshal_petition` and is raised from the shared control-return
	tail once the report has been read — the NA-6b discipline."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var petition = response.get("deferred_marshal_petition")
	if petition is Dictionary and not petition.is_empty():
		pending_petition_data = petition

func _show_pending_petition() -> bool:
	"""Raise a stashed petition on its own dialog. True when raised — the
	dialog's answer / Later handlers then re-enable input."""
	if pending_petition_data == null or marshal_petition_dialog == null:
		return false
	if _is_modal_dialog_open():
		return false
	var petition = pending_petition_data
	pending_petition_data = null
	marshal_petition_dialog.show_petition(petition)
	return true

func _stash_deferred_dialogue(response: Dictionary) -> void:
	"""FA slice 3 review round (R2-F2): the war-purpose HARD STOP (or any hard
	stop) staged by an END-TURN battle. The backend defers choice popups beside
	`enemy_phase` on purpose — routed raw, the route table would swallow the
	turn report — so it rides `deferred_dialogue` and is raised from the shared
	control-return tail once the report has been read."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var dialogue = response.get("deferred_dialogue")
	if dialogue is Dictionary and not dialogue.is_empty():
		pending_deferred_dialogue = dialogue


func _stash_envoy_digest(response: Dictionary) -> void:
	if typeof(response) != TYPE_DICTIONARY or not response.has("envoy_digest"):
		return
	var digest = response.get("envoy_digest")
	if typeof(digest) != TYPE_DICTIONARY or int(digest.get("count", 0)) <= 0:
		return
	if bool(digest.get("waits", false)):
		# Row FUN, FUN-4 "the turn diet": a free letter waits in the Envoys
		# list (the desk's Envoys line and the top bar open it) and never
		# raises itself at the turn's start.
		return
	var digest_turn = int(digest.get("turn", -1))
	if digest_turn == _envoy_digest_shown_turn:
		return  # already raised this turn; the envoy badge reopens it
	_pending_envoy_digest_turn = digest_turn

func _response_has_diplomatic_objection_route(response: Dictionary) -> bool:
	return (
		response.has("diplomatic_objection")
		and response.diplomatic_objection != null
		and talleyrand_objection_popup != null
	)

func _route_diplomatic_objection_response(response: Dictionary):
	talleyrand_objection_popup.show_objection(response.diplomatic_objection)

func _response_has_incoming_proposal_route(response: Dictionary) -> bool:
	if not response.has("incoming_proposal") or response.incoming_proposal == null or incoming_proposal_popup == null:
		return false
	# S14C-X21: a moment letter has no court (`from_nation` ""), and "" equals
	# the empty dismissal key — every one was swallowed. Its key is its id.
	return _proposal_dismiss_key(response.incoming_proposal) != _dismissed_proposal_nation


func _proposal_dismiss_key(proposal: Dictionary) -> String:
	"""The key "Not Now" sets aside: the court, or a moment letter's id."""
	if bool(proposal.get("is_moment", false)):
		return "moment:" + str(proposal.get("moment_id", ""))
	return str(proposal.get("from_nation", ""))

func _route_incoming_proposal_response(response: Dictionary):
	incoming_proposal_popup.show_proposal(response.incoming_proposal)


func _response_has_incoming_settlement_offer_route(response: Dictionary) -> bool:
	# SC-5 reversal commit 2 (Slice G1): match either the dedicated
	# `incoming_settlement_offer` popup-queue key or a dialogue dict
	# whose type is `incoming_settlement_offer`. The proposal_confirm
	# route handles the popup body once we deliver it here.
	if response.has("incoming_settlement_offer") and response.incoming_settlement_offer != null:
		return proposal_confirm_popup != null
	var dialogue = response.get("diplomatic_dialogue", {})
	if typeof(dialogue) == TYPE_DICTIONARY and dialogue.get("type", dialogue.get("dialogue_type", "")) == "incoming_settlement_offer":
		return proposal_confirm_popup != null
	return false

func _response_has_proposal_confirm_route(response: Dictionary) -> bool:
	return response.has("diplomatic_dialogue") and response.diplomatic_dialogue != null and proposal_confirm_popup != null

func _route_proposal_confirm_response(response: Dictionary):
	var dialogue = response.diplomatic_dialogue
	var dtype = dialogue.get("type", "")
	if dtype not in PROPOSAL_CONFIRM_DIALOGUE_TYPES:
		push_warning("Unknown diplomatic_dialogue dtype: '%s' - showing as popup (add to PROPOSAL_CONFIRM_DIALOGUE_TYPES)" % dtype)
	# PF-1 (D3): a failed settlement action (blocked dial, coverage edit,
	# Submit, Ratify) re-attaches the unchanged dialogue so the popup
	# re-mounts. Carry the failure reason onto that re-mount — otherwise the
	# popup repaints identical state and the click reads as a silent no-op.
	if not bool(response.get("success", true)):
		var err_text = str(response.get("error_display", response.get("message", "")))
		if err_text != "":
			dialogue = dialogue.duplicate(true)
			dialogue["transient_error_display"] = err_text
	proposal_confirm_popup.show_dialogue(dialogue)

func _response_has_clarification_route(response: Dictionary) -> bool:
	return response.has("state") and response.state == "awaiting_clarification"

func _response_has_interrupt_route(response: Dictionary) -> bool:
	if not (response.has("pending_interrupt") and response.pending_interrupt):
		return false
	# WIN-H1 / NPC-16: the backend promotes an END-TURN strategic interrupt
	# onto `pending_interrupt` so headless and scripted clients can answer
	# it (they have no other way to see it). In THIS client that interrupt
	# is already owned by the strategic-reports flow: _show_strategic_reports
	# prints the turn's summary, and _on_strategic_report_dismissed then
	# queues every report awaiting input. Routing it here as well would fire
	# the popup immediately and return — skipping the summary that narrates
	# what every marshal did that turn. Let the reports flow keep it. The
	# SYNCHRONOUS case (a blocked path hit mid-command) carries no such
	# report and still routes here, exactly as before.
	for report in response.get("strategic_reports", []):
		if report is Dictionary and report.get("requires_input", false):
			return false
	return true

func _response_has_sabotage_route(response: Dictionary) -> bool:
	return (
		response.has("diplomatic_sabotage")
		and response.diplomatic_sabotage != null
		and sabotage_discovery_popup != null
	)

func _route_sabotage_response(response: Dictionary):
	sabotage_discovery_popup.show_sabotage(response.diplomatic_sabotage)

func _response_has_vassal_rebellion_route(response: Dictionary) -> bool:
	return (
		response.has("vassal_rebellion_imminent")
		and response.vassal_rebellion_imminent != null
		and vassal_rebellion_popup != null
	)

func _route_vassal_rebellion_response(response: Dictionary):
	vassal_rebellion_popup.show_rebellion(response.vassal_rebellion_imminent)

func _response_has_redemption_route(response: Dictionary) -> bool:
	return response.has("redemption_event") and response.redemption_event != null and not response.has("enemy_phase")

func _pw_shut_the_stack_list() -> void:
	"""The review (PW-R25): the "Which corps?" list answers the board it was
	opened on — an answer from the server (a turn ended by its key, an order
	typed) or another campaign shuts it."""
	if _stack_picker != null and is_instance_valid(_stack_picker) and _stack_picker.is_open():
		_stack_picker.close_list()


func _clear_pending_surfaces() -> void:
	"""A world swap invalidates every stash — none of them belongs to the
	arriving campaign, whose own response is stashed after this runs."""
	pending_proclamation_data = null
	pending_diorama_data = null
	_battle_hand_rest = null      # row FUN, FUN-B2: a battle's held reply is the old board's
	_phase_list_serial += 1       # ... and so is a list that waits behind the old board's battle
	_phase_battle = null
	_phase_battle_watched = null
	if battle_diorama != null and battle_diorama.has_method("end_hand"):
		battle_diorama.end_hand()
	_day_word_sent = false
	_day_table_held = null
	_day_followup = null
	_day_settled_for = null
	_day_say_later = null
	_day_answer_pending = false
	_day_latest = {}
	_day_tables = {}
	pending_redemption_data = null
	pending_deferred_dialogue = null
	pending_petition_data = null
	pending_capture_response = null
	pending_relay_command = ""
	pending_understood_command = ""  # row IC, Session 2
	pending_remedy_command = ""  # CF-4
	pending_ending_queue.clear()
	_pending_envoy_digest_turn = -1


func _restore_parked_draft() -> void:
	"""CC-0: when control returns, a draft parked to send an offered order
	comes back — onto an empty line, or beside a line that has text again."""
	if _parked_draft == "" or command_input == null or not command_input.editable:
		return
	var draft := _parked_draft
	_parked_draft = ""
	if command_input.text.strip_edges() == "":
		command_input.text = draft
		command_input.caret_column = draft.length()
		_refresh_suggestions()
		_refresh_draft_glow()
	else:
		_offer_beside_line(draft, false)
	_readback_sync()   # Session UI-6: the draft back on the line is read
