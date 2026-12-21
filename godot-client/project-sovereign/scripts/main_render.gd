extends "res://scripts/main_window.gd"

# =============================================================================
# main_render.gd — what a reply says: the result, the battle report, the morning dispatch and the other printed reports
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


func _say_the_group_before_its_question(response: Dictionary) -> void:
	"""Row IC, directives: an order to several corps that stopped at one man's
	question — its head, who went and who waits behind him — said in the log
	BEFORE his window, which carries only his question (without this the rest
	of the order's result was never shown: the CC harness's walk found it).
	The server's own words (`group.said`); a route that renders the whole
	result first (`result_first`) never comes here."""
	var group = response.get("group", null)
	if not (group is Dictionary) or not bool((group as Dictionary).get("asked", false)):
		return
	var said := str((group as Dictionary).get("said", "")).strip_edges()
	if said == "":
		return
	add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + Utils.humanize_nation_keys_in_text(said) + "[/color]")
	var info = response.get("action_info", null)
	if info is Dictionary:
		_show_action_cost(info)
	# FUN3-26: what the men who went before him SAID (`voices`), as
	# `_display_result` says it under its message — his window carries only
	# his question, and the order resumed after his answer starts a fresh
	# list, so a line left here was lost for good (the lead's own answer to an
	# army's task, when a follower's mood roll stopped it at his question).
	_say_reply_voices(response)


func _add_fall_clock_lines(warning: Dictionary) -> void:
	"""GE-2 (ENDGAME_PLAN §4, the clock line): one line per held arm of the
	Fall, the backend's own `clock_line` — the same words the war room and
	the Strategic Ledger's Territories tab print (`fall.clock_line`, one
	source). A paused clock says the clock stands still and names NO date;
	the backend's `severity` picks the tint."""
	# UXR3-F8: one road (Utils.fall_clock_rows) — an arm the warning's prose
	# already states is not printed twice.
	for row in Utils.fall_clock_rows(warning):
		add_output("[color=#" + str(row[1]) + "]  " + str(row[0]) + "[/color]")


static func congress_clock_tint(severity: String) -> String:
	"""GE-3: the Congress clock's tint — the fall clock's tints (warning
	amber, critical crimson, paused grey), gold for the gate. The backend
	decided the severity once (`congress.clock_severity`)."""
	match severity:
		"critical":
			return Utils.COLOR_ERROR
		"warning":
			return Utils.COLOR_BATTLE
		"paused":
			return Utils.COLOR_INFO
	return Utils.COLOR_GOLD


func _add_congress_clock_line(clock) -> void:
	"""GE-3 (ENDGAME_PLAN §4): the Congress's clock on the end-turn banner,
	under its own heading — `{line, severity, phase}` from the one source.
	dispatch_view.gd mirrors this block (the R screen re-reads the banner)."""
	if not (clock is Dictionary):
		return
	var line = clock.get("line", "")
	if not (line is String) or line == "":
		return
	var severity = clock.get("severity", "gate")
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]THE CONGRESS OF PARIS[/color]")
	add_output("[color=#" + congress_clock_tint(severity if severity is String else "") + "]  " + line + "[/color]")
	add_output("")


func _add_designs_clock_line(clock) -> void:
	"""VP-1 (S14b part 2): the designs' clock under its own heading — the
	proclaimed road's two designs, off the one payload. dispatch_view.gd
	mirrors this block (`_designs_block`)."""
	if not (clock is Dictionary):
		return
	var line = clock.get("line", "")
	if not (line is String) or line == "":
		return
	var severity = clock.get("severity", "gate")
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]THE EMPEROR'S DESIGNS[/color]")
	add_output("[color=#" + congress_clock_tint(severity if severity is String else "") + "]  " + line + "[/color]")
	add_output("")


func _day_label(chip: Dictionary) -> String:
	"""A word that costs nothing shows no price."""
	var price := int(chip.get("price", 0))
	var label := str(chip.get("label", ""))
	return label if price <= 0 else "%s · %d" % [label, price]


func _day_chip_command(chip: Dictionary, enemy: String) -> String:
	var word := str(chip.get("word", ""))
	return ("@word:%s:%s" % [word, enemy]) if word != "" else str(chip.get("command", ""))


func _say_the_day_later() -> void:
	"""The day as it stands, for a word typed by hand: said once, AFTER the
	order's own reply (the stasher decided at the chokepoint; this is its print).
	Cleared as it is said, and at the head of every command answer, so it is never
	said twice nor under a later command."""
	if _day_say_later == null:
		return
	var block = _day_say_later
	_day_say_later = null
	if block is Dictionary:
		_say_the_day(block)


func _say_the_day(block: Dictionary) -> void:
	"""The compact presentation (no tableau in hand for this day, or a word typed
	by hand): the day as lines in the log, its chips pressable while the day still
	offers them (a stale chip answers "that word has passed")."""
	add_output("[color=#" + Utils.COLOR_GOLD + "]The day at " + str(block.get("field_shown", ""))
		+ ": " + str(block.get("lead_shown", "")) + " against " + str(block.get("enemy_shown", ""))
		+ " — " + Utils.plural(int(block.get("ours", 0)), "point") + " of ours, "
		+ str(int(block.get("theirs", 0))) + " of his.[/color]")
	if str(block.get("morning", "")) != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]" + str(block.get("morning", "")) + "[/color]")
	var told = block.get("told", [])
	if told is Array:
		for t in told.slice(maxi(0, told.size() - 4)):
			if t is Dictionary and str(t.get("line", "")) != "":
				add_output("   " + str(t.get("line", "")))
	var chips = block.get("chips", [])
	if bool(block.get("open", false)) and chips is Array and not (chips as Array).is_empty() \
			and not bool(block.get("pending", false)):
		var row := "   "
		for chip in chips:
			if not (chip is Dictionary):
				continue
			var label := _day_label(chip)
			var command := _day_chip_command(chip, str(block.get("enemy", "")))
			if bool(chip.get("ok", false)) and command != "":
				row += Utils.bb_button_chip("day:" + command, label, Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG) + " "
			else:
				row += Utils.bb_chip_disabled(label, "", str(chip.get("why", ""))) + " "
		add_output(row)
	add_output("")


func _say_event_voice(event) -> void:
	"""Row IC, Session 4 (IC-13): a turn event of a man on his task to prove
	himself, or on his own, may carry his own line (`says`, `speaker`) — printed
	under the event's plain sentence."""
	if not (event is Dictionary):
		return
	var text := VoiceLine.bbcode(str(event.get("speaker", event.get("marshal", ""))), str(event.get("says", "")))
	if text != "":
		add_output("[color=#" + Utils.COLOR_MARSHAL + "]    " + text + "[/color]")


func _say_reply_voices(response) -> void:
	"""Row IC, Session 4 (IC-13): what the marshals SAID in answer to this order
	(`voices` - [{speaker, says}]), one line each under the staff's message: his
	small portrait, his name, his line (`VoiceLine.bbcode`). Display only."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var said_voices = response.get("voices", [])
	if not (said_voices is Array):
		return
	for voice in said_voices:
		if not (voice is Dictionary):
			continue
		var voice_text := VoiceLine.bbcode(str(voice.get("speaker", "")), str(voice.get("says", "")))
		if voice_text != "":
			add_output("[color=#" + Utils.COLOR_MARSHAL + "]  " + voice_text + "[/color]")


func _display_result(response):
	"""Display result with appropriate formatting based on event type."""
	var message = str(response.get("message", ""))
	var events = response.get("events", [])
	var action_info = response.get("action_info", {})
	# LV-22 (row EP F3): the capture route's renderer prints the message only
	# when no result has rendered it yet — stamped HERE, at the one renderer,
	# so the command path (a `result_first` route) and the muster road
	# (`_on_interrupt_response` renders, then routes) agree by construction.
	if typeof(response) == TYPE_DICTIONARY:
		response["_result_rendered"] = true

	# Music & Sound Core §2: a refused/failed order lands with a soft error
	# tone (successes stay quiet — the quill flick already marked the send).
	if typeof(response) == TYPE_DICTIONARY and response.get("success", true) == false:
		AudioManager.play("error")

	# Determine event type for coloring
	var event_type = ""
	if events.size() > 0:
		var event = events[0]
		event_type = event.get("type", "")
		if event.get("marshal_switched", false):
			# Split message at double newline
			var parts = message.split("\n\n", true, 1)
			if parts.size() == 2:
				 # Color explanation differently
				add_output("[color=#" + Utils.COLOR_INFO + "]" + parts[0] + "[/color]")
				add_output("")
				message = parts[1]  # Rest of message

	# Session UI-5: a successful order is heard once as it is carried out, and a
	# province taken is cheered (once per result).
	if typeof(response) == TYPE_DICTIONARY and response.get("success", true) != false 			and not bool(response.get("_cue_played", false)):
		response["_cue_played"] = true
		_ui5_order_cue(response, event_type)
		if event_type == "conquest" or (event_type == "battle" and bool(events[0].get("region_conquered", false))):
			AudioManager.play("crowd_cheer")

	# Color based on event type
	match event_type:
		"battle":
			_display_battle_result(message, events[0], action_info)
		"bombardment":
			add_output("[color=#" + Utils.COLOR_BATTLE + "]" + message + "[/color]")
			_show_action_cost(action_info)
		"conquest":
			add_output("[color=#" + Utils.COLOR_CONQUEST + "]⚑ " + message + "[/color]")
			_show_action_cost(action_info)
		"move":
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]→ " + message + "[/color]")
			_show_action_cost(action_info)
		"scout":
			add_output("[color=#" + Utils.COLOR_INFO + "]👁 " + message + "[/color]")
			_show_action_cost(action_info)
		"recruit":
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]+ " + message + "[/color]")
			_show_action_cost(action_info)
		"defend":
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]⛨ " + message + "[/color]")
			_show_action_cost(action_info)
		"turn_end":
			_display_turn_change(events[0])
			# Morning Dispatch — stored for display after all dialogs (enemy phase, strategic reports)
			if response.has("morning_dispatch"):
				pending_dispatch_data = response.morning_dispatch
				# Row FUN, FUN-4: a turn the report's head told is printed as
				# its five lines and the door; the dispatch itself is on R.
				_dispatch_told_by_the_head = _head_has_lines(_turn_head_of(response))
		_:
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + message + "[/color]")
			_show_action_cost(action_info)

	_say_reply_voices(response)

	# Reinforcement inline-dramatic display (Session 66) — before Berthier report
	# IQ-5: the handler is typed Array — a present-but-null key must not reach it.
	if response.get("reinforcement_messages") is Array and not response.reinforcement_messages.is_empty():
		_display_reinforcement_messages(response.reinforcement_messages)

	# Berthier's After-Action Report — shown after any combat event type
	if response.has("battle_report"):
		_display_berthier_report(response.battle_report)

	# AU-1 (docs/AUTHORITY_CURRENCY_SPEC.md §5.6): a line of authority crossed
	# by ANY write — a battle at night, a letter declined, a law — rides the
	# base response (drained from the tracker's queue); the objection handler
	# prints its own from the objection endpoint.
	if response.has("authority_event") and response.authority_event is Dictionary:
		_display_authority_event(response.authority_event)

	# First-time coordination tutorial (Session 66)
	if response.has("coordination_tutorial"):
		_display_coordination_tutorial(response.coordination_tutorial)

	# Berthier's Bombardment Report — shown after bombardment actions
	# First-hour opener guidance (PL-26) reuses the same inline report surface.
	if response.has("opening_attack_guidance"):
		_display_coordination_tutorial(response.opening_attack_guidance)

	if response.has("bombardment_result"):
		_display_bombardment_report(response.bombardment_result)

	# Peace Deals BPH-D: immediate ratification outcome summary
	if response.has("peace_ratification_summary") and response.peace_ratification_summary is Dictionary:
		_display_peace_ratification_summary(response.peace_ratification_summary)

	# Common Peace: compact result feedback after the confirm popup resolves.
	if response.has("settlement_result_feedback") and response.settlement_result_feedback is Dictionary:
		_display_settlement_result_feedback(response.settlement_result_feedback)

	# Row BA, BA-2 (November 14, 2026): a garrison assault and a bombardment
	# carry a tableau as a battle does — on their first event. A battle's own
	# renderer draws its link (`_display_battle_result`); every other event
	# type's is drawn, and its payload stashed, HERE (the BD §14.1 lesson: the
	# link and the stash are one place, whichever endpoint answered).
	if event_type != "battle" and events.size() > 0 and events[0] is Dictionary \
			and battle_diorama != null:
		var siege_tableau = events[0].get("diorama")
		if siege_tableau is Dictionary and not siege_tableau.is_empty():
			last_battle_diorama = siege_tableau
			if bool(siege_tableau.get("significant", false)):
				pending_diorama_data = siege_tableau
			add_output("[color=#" + Utils.COLOR_GOLD + "]   [url=diorama:last]⚔ View the field[/url][/color]")

	# NV-7: a fleet action's replay link. Stashed at the same place it is
	# drawn (the BD §14.1 lesson) so the link and the tableau can never
	# come apart — and drawn AFTER the message, so the player reads what
	# happened before being offered the chance to watch it again.
	var naval_tableau = response.get("naval_diorama")
	if naval_tableau is Dictionary and not naval_tableau.is_empty() \
			and battle_diorama != null:
		last_battle_diorama = naval_tableau
		add_output("[color=#" + Utils.COLOR_GOLD + "]   [url=diorama:last]⚓ View the action[/url][/color]")

	# Berthier's Bombardment Advisory - shown when artillery crumbles enemy forts
	var bombardment_advisory = response.get("bombardment_advisory", "")
	if bombardment_advisory != "" and bombardment_advisory != null:
		add_output("[color=#" + Utils.COLOR_DISPATCH + "]  Berthier: \"" + str(bombardment_advisory) + "\"[/color]")
	
	# Check for turn advancement
	if action_info.get("turn_advanced", false):
		_display_turn_advance(action_info)

	# Display AI feedback if present (LLM mode only)
	if response.has("feedback"):
		_display_feedback(response.feedback)


func _pw_dialogue_echo(action: String) -> String:
	if PW_TABLE_ECHO.has(action):
		return "Peace talks: " + str(PW_TABLE_ECHO[action])
	if action.begins_with("settlement_"):
		# (the review, PW-R24) a table verb with no row above still says the
		# table, never "Directing Talleyrand: settlement …"
		return "Peace talks: " + action.trim_prefix("settlement_").replace("_", " ")
	return "Directing Talleyrand: %s" % action.replace("_", " ")


func _display_peace_ratification_summary(summary: Dictionary):
	var target = str(summary.get("target_nation", "Unknown"))
	var capital = str(summary.get("target_capital", target))
	var outcome = _peace_outcome_label(str(summary.get("war_outcome", "")))
	var duration = int(summary.get("war_duration_turns", 0))
	var score = int(summary.get("final_war_score", 0))
	var score_sign = "+" if score > 0 else ""

	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]PEACE SETTLEMENT: Treaty of " + capital + "[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  Outcome: " + outcome + " after " + str(duration) + " turns. Final war score: " + score_sign + str(score) + "[/color]")

	var gained = _stringify_list(summary.get("territory_gained", []))
	var lost = _stringify_list(summary.get("territory_lost", []))
	if gained.size() > 0:
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]  Gained: " + ", ".join(gained) + "[/color]")
	if lost.size() > 0:
		add_output("[color=#" + Utils.COLOR_ERROR + "]  Lost: " + ", ".join(lost) + "[/color]")

	var gold_received = int(summary.get("gold_received", 0))
	var gold_paid = int(summary.get("gold_paid", 0))
	if gold_received > 0 or gold_paid > 0:
		var gold_parts = PackedStringArray()
		if gold_received > 0:
			gold_parts.append("+" + str(gold_received) + " gold")
		if gold_paid > 0:
			gold_parts.append("-" + str(gold_paid) + " gold")
		add_output("[color=#" + Utils.COLOR_GOLD + "]  Treasury: " + ", ".join(gold_parts) + "[/color]")

	var casualties_france = int(summary.get("casualties_france", 0))
	var casualties_enemy = int(summary.get("casualties_enemy", 0))
	if casualties_france > 0 or casualties_enemy > 0:
		add_output("[color=#" + Utils.COLOR_INFO + "]  Casualties: France " + _format_number(casualties_france) + " / " + target + " " + _format_number(casualties_enemy) + "[/color]")

	var terms = _stringify_list(summary.get("terms_ratified", []))
	if terms.size() > 0:
		add_output("[color=#" + Utils.COLOR_INFO + "]  Terms: " + "; ".join(terms) + "[/color]")

	var aftermath = _stringify_list(summary.get("political_aftermath", []))
	if aftermath.size() > 0:
		add_output("[color=#" + Utils.COLOR_BATTLE + "]  Aftermath: " + "; ".join(aftermath) + "[/color]")

func _display_settlement_result_feedback(feedback: Dictionary):
	var title = str(feedback.get("title", "Settlement Ratified"))
	var message = str(feedback.get("message", ""))
	var war_label = str(feedback.get("war_label", ""))
	var resolved = int(feedback.get("resolved_pair_count", 0))
	# Row PW (plain words): what the peace did — who signed, what you got,
	# gave and keep, what an ally handed back, who you are still at war with —
	# in place of "2 hostile pairs resolved. Covered pairings: 2".
	var plain = feedback.get("plain", {})
	if plain is Dictionary and not (plain as Dictionary).is_empty():
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + str(plain.get("head", "Peace signed.")) + "[/color]")
		for plain_line in plain.get("lines", []):
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + str(plain_line) + "[/color]")
		var said := str(plain.get("toast", "")).strip_edges()
		if said != "":
			ToastLayer.say(said, "letter")
	else:
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + title + "[/color]")
		if message != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + message + "[/color]")
		elif war_label != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + war_label + " updated.[/color]")
		if resolved > 0:
			add_output("[color=#" + Utils.COLOR_INFO + "]  Covered pairings: " + str(resolved) + "[/color]")
	var review_route = feedback.get("review_route", {})
	var route_id = str(feedback.get("route_id", ""))
	var war_id = str(feedback.get("war_id", ""))
	if typeof(review_route) == TYPE_DICTIONARY:
		route_id = str(review_route.get("route_id", route_id))
		war_id = str(review_route.get("war_id", war_id))
	if route_id != "" or war_id != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]  Opening diplomatic ledger to settlement…[/color]")
		# Programmatic open of the ledger focused on this settlement so the
		# player does not have to manually press D after ratification.
		if top_bar and top_bar.has_method("open_diplomatic_ledger_review"):
			top_bar.open_diplomatic_ledger_review("ledger_settlements", route_id, war_id)

func _peace_outcome_label(outcome: String) -> String:
	match outcome:
		"french_victory":
			return "French victory"
		"enemy_victory":
			return "Enemy victory"
		"stalemate":
			return "Stalemate"
		"white_peace":
			return "White peace"
		_:
			return outcome.replace("_", " ").capitalize()

func _display_battle_result(message: String, event: Dictionary, action_info: Dictionary):
	"""Display battle results with dramatic formatting."""
	var outcome = event.get("outcome", "")
	var victor = event.get("victor", "")
	var enemy_destroyed = event.get("enemy_destroyed", false)
	var region_conquered = event.get("region_conquered", false)

	# Battle header - use battle_name if available
	var battle_name = event.get("battle_name", "BATTLE")
	add_output("[color=#" + Utils.COLOR_BATTLE + "]⚔ " + battle_name + " ⚔[/color]")
	
	# Main result
	add_output("[color=#" + Utils.COLOR_BATTLE + "]" + message + "[/color]")

	# Row PW (plain words — the first playtest: "battles are opaque"): WHY it
	# went as it did, with the numbers, in one line under the result (the
	# tableau's own `why`: the men, the largest advantages, the dice).
	var tableau = event.get("diorama", {})
	var why = tableau.get("why", []) if tableau is Dictionary else []
	if why is Array and not (why as Array).is_empty():
		var causes := PackedStringArray()
		for cause in why:
			causes.append(str(cause))
		add_output("[color=#" + Utils.COLOR_INFO + "]   Why: " + "; ".join(causes) + ".[/color]")

	# Cavalry terrain flavor (Phase 6.1: separate colored line for cavalry effectiveness)
	var cav_terrain_msg = event.get("cavalry_terrain_message", "")
	if cav_terrain_msg != "" and cav_terrain_msg != null:
		add_output("[color=#" + Utils.COLOR_DISPATCH + "]   🐴 " + cav_terrain_msg + "[/color]")

	# Special notifications
	if enemy_destroyed:
		add_output("[color=#" + Utils.COLOR_CONQUEST + "]   ★ Enemy army destroyed! ★[/color]")
	
	if region_conquered:
		var region_name = event.get("region_name", "territory")
		# S14G-X10 (Pre-Deploy S14h part 1, October 26, 2026): a liberation
		# is not a capture - the province went back to its home nation, and
		# the reply above already says so in the backend's own sentence
		# (`liberation_line`). The flourish under it said "captured!" over the
		# same Munich: it reads the event's `liberated_to` (and the court's
		# printed name, article and all) and says what the field did.
		var liberated_home := str(event.get("liberated_to_name", ""))
		if liberated_home == "" or liberated_home == "<null>":
			liberated_home = ""
			var liberated_key := str(event.get("liberated_to", ""))
			if liberated_key != "" and liberated_key != "<null>":
				liberated_home = Utils.display_nation_name(liberated_key)
		if liberated_home != "":
			add_output("[color=#" + Utils.COLOR_CONQUEST + "]   ⚑ " + str(region_name) + " — handed back to " + liberated_home + " ⚑[/color]")
		else:
			add_output("[color=#" + Utils.COLOR_CONQUEST + "]   ⚑ " + region_name + " captured! ⚑[/color]")

	# BD: every battle with a tableau payload keeps a replay link in the
	# terminal — the auto-play case for re-viewing, the routine case for a
	# first look ("⚔ View the field", eval §7 Q1).
	#
	# THE STASH LIVES HERE, at the render chokepoint — not only in
	# _on_command_result. A real attack frequently resolves through a
	# DIFFERENT endpoint (the W6-4 muster "Attack Anyway" interrupt, an
	# objection Proceed, a capture-choice follow-up), whose handlers call
	# _display_result but never ran the stash: the link rendered dead
	# (last_battle_diorama stayed null) and nothing auto-played. Stashing
	# where the link is drawn makes the two structurally inseparable.
	var diorama = event.get("diorama")
	if diorama is Dictionary and not diorama.is_empty() and battle_diorama != null:
		last_battle_diorama = diorama
		if bool(diorama.get("significant", false)):
			pending_diorama_data = diorama
		add_output("[color=#" + Utils.COLOR_GOLD + "]   [url=diorama:last]⚔ View the field[/url][/color]")

	_show_action_cost(action_info)

func _display_berthier_report(report: Dictionary):
	"""Display Berthier's After-Action Report with modifier breakdown and observation."""
	var COLOR_REPORT = Utils.LOG_REPORT   # report grey (UXR3-X4: a palette token)

	add_output("[color=#" + Utils.COLOR_BERTHIER + "]--- Berthier's Report ---[/color]")

	# Marshal Voice Tier 1 (position 9): the player's own commander speaks
	# first, in his register — the staff annotates after him. Backend-composed
	# (marshal_voice.pick_marshal_voice), display-only.
	var own_voice = str(report.get("marshal_voice", ""))
	var own_by = report.get("marshal_voice_by", {})
	if own_by is Dictionary and str((own_by as Dictionary).get("says", "")) != "":
		# Row IC, Session 4 (IC-13): his portrait and name beside his line
		add_output("[color=#" + Utils.COLOR_GOLD + "]  "
			+ VoiceLine.bbcode(str((own_by as Dictionary).get("speaker", "")),
				str((own_by as Dictionary).get("says", ""))) + "[/color]")
	elif own_voice != "" and own_voice != "<null>":
		add_output("[color=#" + Utils.COLOR_GOLD + "]  " + own_voice + "[/color]")

	# CR-5 rider (d) "words become the record": when this battle came from a
	# delegation the marshal INTERPRETED (not an order the player typed), quote
	# the player's verbatim words. Backend sets this only on delegation-inferred
	# battles against the delegation's own quarry (game_logic/combat.py).
	var deleg_attr = str(report.get("delegation_attribution", ""))
	if deleg_attr != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + deleg_attr + "[/color]")

	# ES-7 second pass (§0.6.8 item 4c): a decisive victory that raised the
	# winner's reward expectation says so in the after-action report.
	var exp_note = str(report.get("expectation_note", ""))
	if exp_note != "":
		add_output("[color=#" + Utils.COLOR_GOLD + "]  " + exp_note + "[/color]")

	# Jealousy v3.2 (spec §11): Berthier notes jealous conduct on the field.
	var jl_note = str(report.get("jealousy_note", ""))
	if jl_note != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + jl_note + "[/color]")

	# IQ-5 / PR-X3 (FA-D23): when trust halved a marshal's weight on this
	# field, the report names trust and the figure, on either side of it.
	# Backend-composed (`battle_report["trust_note"]`, display-only, GR6);
	# absent when nobody's faith was spent. `is String` guards the
	# present-but-null payload, which `str()` would print as "<null>".
	var tr_note = report.get("trust_note", "")
	if tr_note is String and tr_note != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + tr_note + "[/color]")

	# EG-X5 (SF-RR4): a field win that takes a province names the works it
	# took — "Munich falls to Lannes. The last 2,000 of the garrison at
	# Munich give way." Backend-composed; absent when no works were named.
	var cap_note = report.get("capture_note", "")
	if cap_note is String and cap_note != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + cap_note + "[/color]")

	# SR-7d DC-3b (DOCTRINES_SPEC RV-7, RV-16): a doctrine-decided arrival or
	# no-show named ("The corps system brought Davout in"), Berthier's "the
	# corps marched apart and arrived together", and the morale line of a
	# doctrine-scaled lopsided defeat. Backend-composed; absent when none.
	var doctrine_lines = report.get("doctrine_lines", [])
	if doctrine_lines is Array:
		for dl in doctrine_lines:
			if dl is String and dl != "":
				add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + dl + "[/color]")
	var morale_line = report.get("morale_line", "")
	if morale_line is String and morale_line != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + morale_line + "[/color]")

	# Modifier breakdown
	var breakdown = report.get("modifier_breakdown", {})

	# Attacker modifiers
	var atk_mods = breakdown.get("attacker", [])
	var casualty = report.get("casualty_summary", {})
	var atk_name = str(casualty.get("attacker_name", "Attacker"))
	var def_name = str(casualty.get("defender_name", "Defender"))
	# Row FUN, FUN-5 (FUN5-27): the other side's square or guns named with
	# its owner ("Abdurrahman's square vs cavalry -40%" on Murat's line).
	if atk_mods.size() > 0:
		var atk_parts: Array = []
		for m in atk_mods:
			var sign = "+" if m.get("type", "") == "bonus" else "-"
			atk_parts.append(Utils.battle_row_label(str(m.get("label", "")), def_name) + " " + sign + str(int(m.get("value", 0))) + "%")
		add_output("[color=#" + COLOR_REPORT + "]  Attack: " + atk_name + " (" + ", ".join(PackedStringArray(atk_parts)) + ")[/color]")

	# Defender modifiers
	var def_mods = breakdown.get("defender", [])
	if def_mods.size() > 0:
		var def_parts: Array = []
		for m in def_mods:
			var sign = "+" if m.get("type", "") == "bonus" else "-"
			def_parts.append(Utils.battle_row_label(str(m.get("label", "")), atk_name) + " " + sign + str(int(m.get("value", 0))) + "%")
		# Row FUN, FUN-5 (FUN5-15): "defence", as the modifier lines above it
		# spell it ("…adds 15% to his defence") — one word, one spelling.
		add_output("[color=#" + COLOR_REPORT + "]  Defence: " + def_name + " (" + ", ".join(PackedStringArray(def_parts)) + ")[/color]")

	# Casualty summary
	var atk_cas = int(casualty.get("attacker_casualties", 0))
	var def_cas = int(casualty.get("defender_casualties", 0))
	var atk_orig = int(casualty.get("attacker_original", 0))
	var atk_rem = int(casualty.get("attacker_remaining", 0))
	var def_orig = int(casualty.get("defender_original", 0))
	var def_rem = int(casualty.get("defender_remaining", 0))

	# PT-D5: this figure is the LEAD's own corps; the terminal line three
	# rows above prints the WHOLE ARMY's total under the same word. Both
	# are right, and a player seeing two casualty figures for one battle
	# stops trusting every number in the game. The backend says whose
	# losses these are, and only when it differs.
	var atk_scope = casualty.get("attacker_casualties_scope", "")
	if not (atk_scope is String):
		atk_scope = ""  # present-but-null must never print "Ney's <null>"
	var atk_label = atk_name if atk_scope == "" else atk_name + "'s " + atk_scope
	# IQ-5 / PR-X2: the defender mirror. A reinforced DEFENDER's figure here
	# is his lead corps' share while the description above prints his army's
	# total — PT-D5's two-figures-one-label shape, fixed for the attacker
	# only. The backend leaves the key "" for a side that fought alone, so a
	# solo battle's line is byte-identical.
	var def_scope = casualty.get("defender_casualties_scope", "")
	if not (def_scope is String):
		def_scope = ""
	var def_label = def_name if def_scope == "" else def_name + "'s " + def_scope
	# Format with thousands separators
	add_output("[color=#" + COLOR_REPORT + "]  Casualties: " + atk_label + " " + _format_number(atk_cas) + " | " + def_label + " " + _format_number(def_cas) + "[/color]")
	# LV-11 (row EP F2): the lead's locked figure, then the advance's toll
	# beside it when the backend recorded one ("22,181 → 21,863 after the
	# advance"). LV-19: one arrow, the one every other surface uses.
	var atk_after := ""
	if casualty.has("attacker_after_advance") and int(casualty.get("attacker_advance_losses", 0)) > 0:
		atk_after = " → " + _format_number(int(casualty.get("attacker_after_advance", 0))) + " after the advance"
	add_output("[color=#" + COLOR_REPORT + "]  Strength: " + atk_name + " " + _format_number(atk_orig) + " → " + _format_number(atk_rem) + atk_after + " | " + def_name + " " + _format_number(def_orig) + " → " + _format_number(def_rem) + "[/color]")

	# Berthier's observation
	var observation = str(report.get("observation", ""))
	if observation != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Berthier: \"" + observation + "\"[/color]")

	# HC-2 "The Butcher's Ledger Speaks": past the dead threshold the
	# report closes on the war's running cost (stateless, backend-derived).
	var cost_note = str(report.get("campaign_cost_note", ""))
	if cost_note != "":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  " + cost_note + "[/color]")

	add_output("")

func _display_reinforcement_messages(messages: Array):
	"""Display reinforcement arrival/failure as gold-bordered inline-dramatic blocks."""
	var COLOR_REINF_BORDER = Utils.COLOR_GOLD
	var COLOR_REINF_ARRIVE = Utils.COLOR_CONQUEST
	var COLOR_REINF_FAIL = Utils.COLOR_ERROR
	var COLOR_REINF_INFO = Utils.LOG_REPORT   # the mass and the ally-loss lines

	# IQ-5 (R6): three kinds of line, not two. Only a reinforcer who did not
	# come is a failure. The massed-strength line and the ally-loss line are
	# the REPORT of a fight that happened, and the old rule ("arrived" or
	# red) painted every one of them in the failure colour. The markers are
	# read off the producer strings in combat_executor.py `_execute_attack`
	# (the not-arrived reasons); enemy_phase_dialog.gd carries the same list.
	var failure_markers = ["did not march", "fate intervened",
		"halted at the frontier", "took his time", "could not reach"]

	for msg in messages:
		var text = str(msg)
		var is_arrival = text.find("arrived") >= 0
		var is_failure = false
		if not is_arrival:
			for marker in failure_markers:
				if text.findn(marker) >= 0:
					is_failure = true
					break
		if is_arrival:
			add_output("[color=#" + COLOR_REINF_BORDER + "]┌─── REINFORCEMENT ───┐[/color]")
			add_output("[color=#" + COLOR_REINF_ARRIVE + "]  " + text + "[/color]")
			add_output("[color=#" + COLOR_REINF_BORDER + "]└─────────────────────┘[/color]")
		elif is_failure:
			add_output("[color=#" + COLOR_REINF_BORDER + "]┌─── REINFORCEMENT ───┐[/color]")
			add_output("[color=#" + COLOR_REINF_FAIL + "]  " + text + "[/color]")
			add_output("[color=#" + COLOR_REINF_BORDER + "]└─────────────────────┘[/color]")
		else:
			add_output("[color=#" + COLOR_REINF_BORDER + "]┌─── REINFORCEMENT ───┐[/color]")
			add_output("[color=#" + COLOR_REINF_INFO + "]  " + text + "[/color]")
			add_output("[color=#" + COLOR_REINF_BORDER + "]└─────────────────────┘[/color]")

func _display_coordination_tutorial(tutorial: Dictionary):
	"""Display first-time coordination tutorial as gold-bordered inline-dramatic block."""
	var COLOR_TUTORIAL_BORDER = Utils.COLOR_GOLD
	var COLOR_TUTORIAL_TITLE = Utils.COLOR_BERTHIER
	var COLOR_TUTORIAL_TEXT = Utils.COLOR_OBSERVATION
	var COLOR_TUTORIAL_TIP = Utils.COLOR_SUCCESS
	var COLOR_TUTORIAL_WARN = Utils.COLOR_ERROR

	var title = str(tutorial.get("title", "BERTHIER'S REPORT"))
	var message = str(tutorial.get("message", ""))
	var tip = str(tutorial.get("tip", ""))
	var warning = str(tutorial.get("warning", ""))

	add_output("")
	add_output("[color=#" + COLOR_TUTORIAL_BORDER + "]┌─────────────────────────────────────────────────┐[/color]")
	add_output("[color=#" + COLOR_TUTORIAL_TITLE + "]  " + title + "[/color]")
	add_output("[color=#" + COLOR_TUTORIAL_BORDER + "]  ─────────────────────────────────────────────── [/color]")
	if message != "":
		add_output("[color=#" + COLOR_TUTORIAL_TEXT + "]  " + message + "[/color]")
		add_output("")
	if tip != "":
		add_output("[color=#" + COLOR_TUTORIAL_TIP + "]  " + tip + "[/color]")
		add_output("")
	if warning != "":
		add_output("[color=#" + COLOR_TUTORIAL_WARN + "]  " + warning + "[/color]")
	add_output("[color=#" + COLOR_TUTORIAL_BORDER + "]└─────────────────────────────────────────────────┘[/color]")
	add_output("")

func _display_bombardment_report(result: Dictionary):
	"""Display Berthier's bombardment report with casualty summary and observation."""
	var COLOR_CASUALTY = Utils.COLOR_INFO
	var COLOR_ENEMY_CAS = Utils.LOG_CASUALTY_RED
	var COLOR_OWN_CAS = Utils.COLOR_SUCCESS
	var COLOR_TERRAIN = Utils.LOG_TERRAIN
	var COLOR_FORT = Utils.COLOR_BATTLE
	var COLOR_FRIENDLY = Utils.COLOR_ERROR
	var COLOR_REMAINING = Utils.COLOR_INFO

	add_output("[color=#" + Utils.COLOR_BERTHIER + "]--- Bombardment Report ---[/color]")

	# Attacker (artillery) casualties
	var atk = result.get("attacker", {})
	var atk_name = str(atk.get("name", "Artillery"))
	var atk_cas = int(atk.get("casualties", 0))
	var atk_rem = int(atk.get("remaining", 0))

	# Defender casualties
	var defn = result.get("defender", {})
	var def_name = str(defn.get("name", "Enemy"))
	var def_cas = int(defn.get("casualties", 0))
	var def_rem = int(defn.get("remaining", 0))
	var def_morale = int(defn.get("morale", 100))

	# Terrain effectiveness
	var terrain_name = str(result.get("terrain", "plains")).replace("_", " ").capitalize()
	var terrain_mod = result.get("terrain_modifier", 1.0)
	# terrain_mod may be a float — display as percentage
	var terrain_pct = int(terrain_mod * 100)
	var terrain_label = ""
	if terrain_pct > 100:
		terrain_label = terrain_name + " (+" + str(terrain_pct - 100) + "% damage)"
	elif terrain_pct < 100:
		terrain_label = terrain_name + " (-" + str(100 - terrain_pct) + "% damage)"
	else:
		terrain_label = terrain_name + " (no modifier)"
	add_output("[color=#" + COLOR_TERRAIN + "]  Terrain: " + terrain_label + "[/color]")

	# Casualty summary — enemy in red, own in green
	add_output("[color=#" + COLOR_ENEMY_CAS + "]  Enemy casualties: " + def_name + " " + _format_number(def_cas) + " (remaining: " + _format_number(def_rem) + ", morale: " + str(def_morale) + "%)[/color]")
	add_output("[color=#" + COLOR_OWN_CAS + "]  Return fire: " + atk_name + " " + _format_number(atk_cas) + " (remaining: " + _format_number(atk_rem) + ")[/color]")

	# Fort degradation
	var fort_degraded = result.get("fort_degraded", false)
	if fort_degraded:
		var fort_old = int(result.get("fort_old", 0))
		var fort_new = int(result.get("fort_new", 0))
		if fort_new <= 0:
			add_output("[color=#" + COLOR_FORT + "]  Fortifications DESTROYED! (" + str(fort_old) + "% -> 0%)[/color]")
		else:
			add_output("[color=#" + COLOR_FORT + "]  Fort degraded: " + str(fort_old) + "% -> " + str(fort_new) + "%[/color]")

	# Collateral damage
	var collateral = result.get("collateral", [])
	if collateral is Array and collateral.size() > 0:
		add_output("[color=#" + COLOR_CASUALTY + "]  -- Collateral Damage --[/color]")
		for c in collateral:
			var c_name = str(c.get("name", "Unknown"))
			var c_nation = str(c.get("nation", ""))
			var c_cas = int(c.get("casualties", 0))
			var is_friendly = c.get("friendly_fire", false)
			if is_friendly:
				add_output("[color=#" + COLOR_FRIENDLY + "]  FRIENDLY FIRE: " + c_name + " (" + c_nation + ") — " + _format_number(c_cas) + " casualties[/color]")
			else:
				add_output("[color=#" + COLOR_ENEMY_CAS + "]  " + c_name + " (" + c_nation + ") — " + _format_number(c_cas) + " casualties[/color]")

	# Bombardments remaining
	var remaining = int(result.get("bombardments_remaining", 0))
	add_output("[color=#" + COLOR_REMAINING + "]  Bombardments remaining today: " + str(remaining) + "[/color]")

	# Berthier's observation
	var obs = str(result.get("berthier_observation", ""))
	if obs != "" and obs != "null":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Berthier: \"" + obs + "\"[/color]")

	add_output("")

func _display_defiance_result(response: Dictionary):
	"""Display V2b defiance result — marshal defied a direct order."""
	var outcome = str(response.get("defiance_outcome", ""))
	var defiance_action = str(response.get("defiance_action", ""))
	var berthier_text = str(response.get("berthier_text", ""))
	var trust_change = int(response.get("trust_change", 0))
	var authority_change = int(response.get("authority_change", 0))
	var message = str(response.get("message", ""))

	# Defiance header — distinct from normal objection
	add_output("")
	add_output("[color=#" + Utils.COLOR_ERROR + "]┌─────── DEFIANCE ───────┐[/color]")

	# Main message (e.g. "Despite your insistence, Ney attacked instead!")
	if message != "":
		add_output("[color=#" + Utils.COLOR_MARSHAL + "]  " + message + "[/color]")

	# Outcome label with color coding
	var outcome_color = Utils.COLOR_INFO
	var outcome_label = ""
	match outcome:
		"right":
			outcome_color = Utils.COLOR_SUCCESS
			outcome_label = "VINDICATED — Marshal was right"
		"wrong":
			outcome_color = Utils.COLOR_ERROR
			outcome_label = "FAILURE — Marshal was wrong"
		"inconclusive":
			outcome_color = Utils.COLOR_INFO
			outcome_label = "INCONCLUSIVE — No clear result"
		"failed_roll":
			outcome_color = Utils.COLOR_DISPATCH
			outcome_label = "DISCIPLINE HELD — Marshal obeyed reluctantly"

	if outcome_label != "":
		add_output("[color=#" + outcome_color + "]  " + outcome_label + "[/color]")

	# Stat changes
	var stat_parts = []
	if trust_change != 0:
		var sign = "+" if trust_change > 0 else ""
		var tc_color = Utils.COLOR_SUCCESS if trust_change > 0 else Utils.COLOR_ERROR
		stat_parts.append("[color=#" + tc_color + "]Trust " + sign + str(trust_change) + "[/color]")
	if authority_change != 0:
		var sign = "+" if authority_change > 0 else ""
		var ac_color = Utils.COLOR_SUCCESS if authority_change > 0 else Utils.COLOR_ERROR
		stat_parts.append("[color=#" + ac_color + "]Authority " + sign + str(authority_change) + "[/color]")

	if stat_parts.size() > 0:
		add_output("  " + "  ".join(stat_parts))

	# Berthier's flavor text
	if berthier_text != "" and berthier_text != "null":
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Berthier: \"" + berthier_text + "\"[/color]")

	add_output("[color=#" + Utils.COLOR_ERROR + "]└────────────────────────┘[/color]")
	add_output("")

func _display_authority_event(authority_event: Dictionary):
	"""Display authority threshold event (e.g. 'Whispers of Weakness')."""
	var title = str(authority_event.get("title", "Authority Changed"))
	var message = str(authority_event.get("message", ""))
	var authority = int(authority_event.get("authority", 0))

	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]┌─── AUTHORITY ───┐[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]  " + title + "[/color]")
	if message != "":
		add_output("[color=#" + Utils.COLOR_DISPATCH + "]  " + message + "[/color]")
	# AU-1: the move that crossed the line, in the creditor's voice.
	var cause = str(authority_event.get("cause", ""))
	if cause != "" and cause != "null":
		add_output("[color=#" + Utils.COLOR_DISPATCH + "]  " + Utils.humanize_nation_keys_in_text(cause) + "[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  Authority: " + str(authority) + "[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]└─────────────────┘[/color]")
	add_output("")

func _display_turn_change(event: Dictionary):
	"""Display turn end notification with full financial summary.

	Backend sends: income, upkeep, spent, net, treasury in turn_end event.
	All values are int() wrapped by executor.py (Godot crashes on floats).
	"""
	# Close all information screens on turn transition (avoid stale data)
	if top_bar:
		top_bar.close_all_screens()

	# Clear deferred state — new turn starts fresh
	_dismissed_proposal_nation = ""
	# IGR-F: the letter-book is raised once per turn; a new turn re-arms it.
	# Belt and braces — the latch already compares against the digest's own
	# `turn` — but a save loaded into a different turn must not stay latched.
	_envoy_digest_shown_turn = -1

	var new_turn = int(event.get("new_turn", 0))
	var income = int(event.get("income", 0))
	var upkeep = int(event.get("upkeep", 0))
	var spent = int(event.get("spent", 0))
	var net = int(event.get("net", 0))
	var treasury = int(event.get("treasury", 0))

	var net_sign = "+" if net >= 0 else ""
	var spent_str = ""
	if spent > 0:
		spent_str = " | Spent: " + str(int(spent)) + "g"
	# ES-2 (S6): occupation is a separate Net component — without it the
	# banner's Income/Upkeep lines would not visibly sum toward Net
	var occupation = int(event.get("occupation", 0))
	var occupation_str = ""
	if occupation > 0:
		occupation_str = " | Occupation: -" + str(int(occupation)) + "g"
	# ES-7 (S7): the estate redirect is a separate Net component too
	var dotation_skim = int(event.get("dotation_skim", 0))
	var dotation_str = ""
	if dotation_skim > 0:
		dotation_str = " | Dotations: -" + str(int(dotation_skim)) + "g"
	# ES-7 second pass (§0.6.8): the rente bill is a separate Net component
	var rente_cost = int(event.get("rente_cost", 0))
	var rente_str = ""
	if rente_cost > 0:
		rente_str = " | Rentes: -" + str(int(rente_cost)) + "g"
	# SR-5r RF-1 (REFORMS_SPEC §2.2): the upkeep of the laws in force
	var laws = int(event.get("laws", 0))
	var laws_str = ""
	if laws > 0:
		laws_str = " | Laws: -" + str(int(laws)) + "g"
	# EC-W1/EC-W2 (Econ War-Coupling): the presence-suspension and war-effort
	# drains are separate Net components — without them the wartime banner's
	# visible lines would not sum toward Net
	var contributions = int(event.get("contributions", 0))
	var contributions_str = ""
	if contributions > 0:
		contributions_str = " | Contributions: -" + str(int(contributions)) + "g"
	# EB-1: the Charges of Empire (absorbed EC-W2's War Effort key)
	var state_charges = int(event.get("state_charges", 0))
	var state_charges_str = ""
	if state_charges > 0:
		state_charges_str = " | Charges of Empire: -" + str(int(state_charges)) + "g"
	# EB-5a/EB-2: the positive war-and-sea components
	var requisitions = int(event.get("requisitions", 0))
	var requisitions_str = ""
	if requisitions > 0:
		requisitions_str = " | Requisitions: +" + str(int(requisitions)) + "g"
	var overseas = int(event.get("overseas", 0))
	var overseas_str = ""
	if overseas > 0:
		overseas_str = " | Overseas: +" + str(int(overseas)) + "g"
	# EA-1 (the economy audit, Oct 5 2026): the recurring transfers between
	# courts — sponsorships, the paymaster's subsidy, London's Congress
	# subsidy — signed (we pay −, we receive +), out of `Other` now.
	var subsidies = int(event.get("subsidies", 0))
	var subsidies_str = ""
	if subsidies != 0:
		subsidies_str = " | Subsidies: " + ("+" if subsidies > 0 else "") + str(int(subsidies)) + "g"
	# EA-4: the Continental System's closure on the trade we earn.
	var cs_loss = int(event.get("continental_system", 0))
	if cs_loss > 0:
		subsidies_str += " | Continental System: -" + str(int(cs_loss)) + "g"
	# EB review [6]: the event carries admiralty/blockade/other and the
	# backend Net includes them — without these three renders the banner's
	# visible lines did not sum to the Net beside them (the SC-33 class).
	var admiralty = int(event.get("admiralty", 0))
	var admiralty_str = ""
	if admiralty > 0:
		admiralty_str = " | Admiralty: -" + str(int(admiralty)) + "g"
	var blockade = int(event.get("blockade", 0))
	var blockade_str = ""
	if blockade > 0:
		blockade_str = " | Blockade: -" + str(int(blockade)) + "g"
	# PT-C4 / EC-U2 mirror (Aug 2026 health-check audit): the backend banner
	# named Materiel and Infrastructure and subtracted both from `other`, but
	# never keyed them on the event — so this banner's lines could not sum
	# to the Net beside them (the SC-33 class again).
	var materiel = int(event.get("materiel", 0))
	var materiel_str = ""
	if materiel > 0:
		materiel_str = " | Materiel: -" + str(int(materiel)) + "g"
	var infrastructure = int(event.get("infrastructure", 0))
	var infrastructure_str = ""
	if infrastructure > 0:
		infrastructure_str = " | Infrastructure: -" + str(int(infrastructure)) + "g"
	var other_val = int(event.get("other", 0))
	var other_str = ""
	if other_val != 0:
		var other_sign = "+" if other_val >= 0 else ""
		other_str = " | Other: " + other_sign + str(int(other_val)) + "g"

	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]         TURN " + str(int(new_turn)) + " BEGINS[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	# PT-C3 mirror (verify fleet, Aug 2026): Upkeep signs like its siblings
	# so the banner's terms sum legibly to Net.
	add_output("[color=#" + Utils.COLOR_SUCCESS + "]Income: " + str(int(income)) + "g" + requisitions_str + overseas_str + subsidies_str + occupation_str + contributions_str + state_charges_str + dotation_str + rente_str + laws_str + infrastructure_str + admiralty_str + blockade_str + materiel_str + other_str + " | Upkeep: -" + str(int(upkeep)) + "g | Net: " + net_sign + str(int(net)) + "g" + spent_str + "[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]Treasury: " + _format_number(int(treasury)) + "g[/color]")

	# Bankruptcy warning
	var bankruptcy_turns = int(event.get("bankruptcy_turns", 0))
	if bankruptcy_turns > 0:
		if bankruptcy_turns >= 3:
			add_output("[color=#" + Utils.COLOR_ERROR + "]BANKRUPTCY: Troops are deserting! (" + str(bankruptcy_turns) + " turns in deficit)[/color]")
		elif bankruptcy_turns >= 2:
			add_output("[color=#" + Utils.COLOR_ERROR + "]WARNING: Treasury in deficit! Troops grow restless![/color]")
		else:
			add_output("[color=#" + Utils.COLOR_ERROR + "]WARNING: Treasury in deficit! Upkeep costs halved as mercy.[/color]")

	# IQ-2 (Sept 14, 2026): the collapse, stated beside the treasury. A France
	# holding one province — then none — read this banner as an ordinary turn
	# for four turns running. The backend sends "" while the realm stands (and
	# on the legacy world), so a standing realm renders nothing new here. A
	# null-safe read: str(null) would print "<null>".
	var collapse_line = event.get("collapse_line", "")
	if collapse_line is String and collapse_line != "":
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + collapse_line + "[/color]")

	# SR-5r RF-4b: the lapse the ledger foresees for THIS turn's end.
	_render_law_forecast(event.get("law_forecast", null), "")

	add_output("[color=#" + Utils.COLOR_SUCCESS + "]Actions refreshed: " + str(int(max_actions)) + "/" + str(int(max_actions)) + "[/color]")
	add_output("")

func _render_law_forecast(forecast, indent: String) -> void:
	"""SR-5r RF-4b — THE FORECAST (REFORMS_SPEC §8), one renderer for the
	end-turn banner and the morning dispatch: the law that lapses when this
	turn ends and the gold that saves it, and the one lever — repeal another
	law instead — as a chip when it can be taken (the line itself says so
	when it cannot). The backend reads the lapse rule itself (one source)."""
	if not (forecast is Dictionary) or forecast.is_empty():
		return
	add_output("[color=#" + Utils.COLOR_WARNING + "]" + indent + "THE LAWS: " + str(forecast.get("line", "")) + "[/color]")
	var rescue = forecast.get("repeal_instead", null)
	if rescue is Dictionary and bool(rescue.get("enabled", false)):
		add_output(indent + "  " + Utils.bb_button_chip("do:" + str(rescue.get("command", "")), str(rescue.get("label", "")), Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG) + "  [color=#" + Utils.COLOR_INFO + "]" + str(rescue.get("note", "")) + "[/color]")


func _display_morning_dispatch(data: Dictionary):
	"""Display Berthier's Morning Dispatch — structured turn-start briefing (Phase 6.5).

	Renders SITUATION, MARSHAL STATUS, INTELLIGENCE, and Berthier's closing note
	as formatted terminal output. All data is fog-filtered by the backend.
	"""
	var turn_num = int(data.get("turn", 0))
	var situation = data.get("situation", {})
	var marshals_list = data.get("marshals", [])
	var intel_list = data.get("intelligence", [])
	var peace_settlements = data.get("peace_settlements", [])
	var berthier_note = str(data.get("berthier_note", "Your orders, Sire."))

	# Reveille — the camp wakes with the dispatch (capped: the full call is 21s).
	AudioManager.play("reveille")

	# ═══ DISPATCH HEADER ═══
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]════════════════════════════════════[/color]")
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]  MORNING DISPATCH — Turn " + str(turn_num) + "[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  Chief of Staff Berthier reporting[/color]")
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]════════════════════════════════════[/color]")
	add_output("")

	# ═══ W6-3 HEADLINE — the turn's top story, then up to 2 sub-beats ═══
	var headline = data.get("headline", {})
	if headline is Dictionary and headline.size() > 0:
		add_output("[color=#" + Utils.COLOR_WARNING + "]" + str(headline.get("text", "")) + "[/color]")
		var sub_beats = headline.get("sub_beats", [])
		if sub_beats is Array:
			for beat in sub_beats:
				add_output("[color=#" + Utils.COLOR_INFO + "]  • " + str(beat) + "[/color]")
		add_output("")
	# S14E-X122 (S14f part 2): a world swap (/load, /new_game) renders the
	# stored briefing with the marshal rows read live; the backend flags the
	# copy when a corps has moved since the morning it describes.
	if bool(data.get("stale_headline", false)):
		add_output("[color=#" + Utils.COLOR_INFO + "]" + Utils.DISPATCH_AS_OF_THE_MORNING + "[/color]")
		add_output("")

	# ═══ SITUATION ═══
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]SITUATION[/color]")
	var player_regions = int(situation.get("player_regions", 0))
	var treasury = int(situation.get("treasury", 0))
	var treasury_delta = int(situation.get("treasury_delta", 0))
	var bankrupt = situation.get("bankrupt", false)
	var strength_pct = int(situation.get("strength_ratio_pct", 0))

	# Treasury line
	var delta_sign = "+" if treasury_delta >= 0 else ""
	var delta_color = Utils.COLOR_SUCCESS if treasury_delta >= 0 else Utils.COLOR_ERROR
	# PT-C4: a component sum, not an observed delta — say so.
	var delta_label = str(situation.get("treasury_delta_label", ""))
	var delta_suffix = "" if delta_label == "" else " " + delta_label
	# DDB-R7 (Pre-Deploy S13b part 3): at a rich peace the line names the law
	# the chest could buy (`law_sink`, absent otherwise).
	var law_sink := str(situation.get("law_sink", ""))
	# S14D-X3 (October 23, 2026): the line carries a DOOR to the eighth book —
	# the Admiralty had a chip and LAWS only a pointer (DD-B opened it 0 times).
	var sink_suffix := "" if law_sink == "" else "[color=#" + Utils.COLOR_INFO + "] — " + law_sink + " (the Laws tab: T, then 8) [/color]" + Utils.bb_button_chip("ledger:7", "Open the Laws", Utils.COLOR_COMMAND, Utils.COLOR_CHIP_BG)
	# VP-1 (S14b part 3): once the laws are bought, the Act of the Empire the
	# chest could decree — its row is on the road page (`act_sink`).
	var act_sink := str(situation.get("act_sink", ""))
	if sink_suffix == "" and act_sink != "":
		sink_suffix = "[color=#" + Utils.COLOR_INFO + "] — " + act_sink + " (F1 → The Emperor's Designs)[/color]"
	add_output("[color=#" + Utils.COLOR_INFO + "]  France holds " + str(player_regions) + " regions. Treasury: " + _format_number(treasury) + "g [/color][color=#" + delta_color + "](" + delta_sign + _format_number(treasury_delta) + delta_suffix + ")[/color]" + sink_suffix)
	# Tier 1 (DYNAMISM_SPEC §2): the first morning names the campaign's
	# seed — boot briefing only (the key rides no later morning).
	var seed_line := str(situation.get("campaign_seed_line", ""))
	if seed_line != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]  " + seed_line + "[/color]")
	# SR-5r RF-4b (REFORMS_SPEC §8a): the Staff's first refill, named ("the
	# dispatch names why"), and the forecast — the same source as the
	# end-turn banner and the LAWS tab.
	var staff_arrived = situation.get("staff_arrived", null)
	if staff_arrived is String and staff_arrived != "":
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]  THE STAFF: " + staff_arrived + " is established — one more order of the day, from today.[/color]")
	_render_law_forecast(situation.get("law_forecast", null), "  ")
	# RE-R (docs/RECURRING_EVENTS_SPEC.md §12c, P10): the answers' receipts
	# the morning after — plain, the same key the Dispatch screen prints.
	var affair_receipt = situation.get("affair_receipt", null)
	if affair_receipt is Array:
		for receipt_line in affair_receipt:
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + str(receipt_line) + "[/color]")
	# RE-H (docs/RECURRING_EVENTS_SPEC.md §6.5, §22.2): a squadron's fate on
	# its morning — amber, the same key the Dispatch screen prints.
	var affair_fate = situation.get("affair_fate", null)
	if affair_fate is Array:
		for fate_line in affair_fate:
			add_output("[color=#" + Utils.COLOR_WARNING + "]  THE SQUADRON: " + str(fate_line) + "[/color]")

	# Enemy regions + estimated strength
	if bankrupt:
		add_output("[color=#" + Utils.COLOR_ERROR + "]  BANKRUPT — Treasury exhausted. Troops desert.[/color]")
	else:
		# WO-10 (WO slice 12): the estimate says how good it is.
		var strength_note = str(situation.get("enemy_strength_note", ""))
		var note_suffix = "" if strength_note == "" else " " + strength_note
		# LV-7 (row EP F1): who holds the counted regions, as the backend
		# counted them (one source for both surfaces: Utils).
		var held_line = Utils.enemy_regions_sentence(situation)
		# IQ-2 (Sept 14, 2026): with no French corps under arms the ratio has
		# no denominator — it printed "Estimated enemy strength: 0% of French
		# forces" over an annihilated army. The backend says so instead.
		var no_field_army = situation.get("no_field_army", false)
		if typeof(no_field_army) == TYPE_BOOL and no_field_army:
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + held_line + " [/color][color=#" + Utils.COLOR_ERROR + "]France has no army in the field.[/color]")
		else:
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + held_line + " Estimated enemy strength: " + str(strength_pct) + "% of French forces" + note_suffix + ".[/color]")

	# Authority (V2b)
	var authority = int(situation.get("authority", 100))
	var authority_label = str(situation.get("authority_label", ""))
	var auth_color = Utils.COLOR_INFO
	if authority >= 80:
		auth_color = Utils.COLOR_SUCCESS
	elif authority < 50:
		auth_color = Utils.COLOR_ERROR
	add_output("[color=#" + Utils.COLOR_INFO + "]  Your authority: [/color][color=#" + auth_color + "]" + str(authority) + (" (" + authority_label + ")" if authority_label != "" else "") + "[/color]")
	add_output("")

	# ═══ MARSHAL STATUS ═══
	if marshals_list.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]MARSHAL STATUS[/color]")
		for m in marshals_list:
			var m_name = str(m.get("name", "?"))
			var m_loc = str(m.get("location", "?"))
			var m_str = int(m.get("strength", 0))
			var m_status = str(m.get("status", "awaiting"))
			var m_note = str(m.get("status_note", ""))
			var m_trust = int(m.get("trust", 75))
			var m_trust_notable = m.get("trust_notable", false)
			var m_morale = int(m.get("morale", 100))
			var m_morale_warning = m.get("morale_warning", false)

			# Status icon
			var icon = ""
			# Session UI-5: the ASCII marks became glyphs of the same meaning
			# (one inline picture per state, tinted in the line's own ink).
			match m_status:
				"awaiting":
					icon = _status_mark("hourglass", m_status)
				"drilling":
					icon = _status_mark("drum", m_status, true)
				"fortified":
					icon = _status_mark("shield", m_status)
				"retreating":
					icon = _status_mark("arrow-left", m_status)
				"broken":
					icon = _status_mark("warning", m_status)
				"en_route":
					icon = _status_mark("march", m_status, true)
				"idle_restless":
					icon = _status_mark("hourglass", m_status)
				"artillery":
					icon = _status_mark("guns", m_status, true)
				"awaiting_decision":
					# FA-N28: a man whose question the player has not answered.
					icon = _status_mark("question", m_status)
				"counter_punch":
					# AAR-25: a free strike, open this turn only.
					icon = _status_mark("shock", m_status, true)   # FUN-4: a glyph, never a bare mark
				"on_his_own":
					# Row IC, Session 3: a man you set on his own.
					icon = _status_mark("march", m_status, true)
				_:
					icon = _status_mark("hourglass", m_status)

			# Build the line. Separator-based, NOT space-padded columns: the UI
			# font (EB Garamond) is proportional, so char-count padding rendered
			# as ragged staircases, and an exactly-full field fused into the
			# next with no gap. Mirrors dispatch_view.gd.
			var line = "  " + icon + " "
			line += m_name + " — " + m_loc + " — " + _format_number(m_str)
			if m_note != "":
				line += " — " + m_note

			# Append trust/morale warnings
			if m_trust_notable and m_trust < 55:
				line += " Trust:" + str(m_trust)
			if m_morale_warning:
				line += " Morale:" + str(m_morale) + "%"

			# Color based on status
			var line_color = Utils.COLOR_INFO
			if m_status == "broken":
				line_color = Utils.COLOR_ERROR
			elif m_status == "retreating":
				line_color = Utils.COLOR_ERROR
			elif m_status == "idle_restless":
				line_color = Utils.COLOR_BATTLE

			add_output("[color=#" + line_color + "]" + line + "[/color]")

			# W6-3 §5.2: danger flag line (fog-legal threat under the row)
			var m_danger = str(m.get("danger", ""))
			if m_danger != "":
				add_output("[color=#" + Utils.COLOR_WARNING + "]      ⚠ " + m_danger + "[/color]")
		add_output("")

	# ═══ INTELLIGENCE ═══
	add_output("[color=#" + Utils.COLOR_BERTHIER + "]INTELLIGENCE[/color]")
	if intel_list.size() == 0:
		add_output("[color=#" + Utils.COLOR_INFO + "]  No enemy forces in observation range.[/color]")
	else:
		for intel in intel_list:
			var i_name = str(intel.get("name", "?"))
			var i_loc = str(intel.get("location", "?"))
			var i_strength = str(intel.get("strength_display", "?"))
			var i_vis = str(intel.get("visibility", "unknown"))
			var i_turn = int(intel.get("intel_turn", 0))

			var vis_label = ""
			var vis_color = Utils.COLOR_INFO
			match i_vis:
				"full":
					vis_label = "[confirmed]"
					vis_color = Utils.COLOR_SUCCESS
				"partial":
					vis_label = "[partial]"
					vis_color = Utils.COLOR_INFO
				"stale":
					vis_label = "[stale - T" + str(i_turn) + "]"
					vis_color = Utils.COLOR_BATTLE
				"last_known":
					vis_label = "[last known - T" + str(i_turn) + "]"
					vis_color = Utils.COLOR_ERROR
				_:
					vis_label = ""

			# Separator-based (see MARSHAL STATUS above): proportional font
			# breaks char-count column stops.
			var intel_line = "  " + i_name + " — " + i_loc + " — " + i_strength

			add_output("[color=#" + Utils.COLOR_INFO + "]" + intel_line + " [/color][color=#" + vis_color + "]" + vis_label + "[/color]")
	add_output("")

	# ═══ TURN EVENTS ═══
	# S14C-X27: a lapsed petition's receipt prints once — under LAPSED ENVOYS.
	var turn_events = Utils.turn_events_beside_lapses(data)
	if turn_events.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]TURN EVENTS[/color]")
		for evt in turn_events:
			var evt_msg = str(evt.get("message", ""))
			var evt_sev = str(evt.get("severity", "info"))
			var evt_color = Utils.COLOR_INFO
			if evt_sev == "warning":
				evt_color = Utils.COLOR_ERROR
			elif evt_sev == "good":
				evt_color = Utils.COLOR_SUCCESS
			add_output("[color=#" + evt_color + "]  " + evt_msg + "[/color]")
		add_output("")

	# ═══ PRISONERS OF WAR ═══
	# FA-32 (slice 11), and the same shape PT-E2 found one block below: the
	# backend builds `dispatch["prisoners"]` and no client script read it, on
	# EITHER surface. The `marshal_captured` headline window is two turns
	# wide, so a marshal taken at Ulm vanished from the morning briefing on
	# turn three and stayed gone for the rest of the campaign.
	var prisoners = data.get("prisoners", [])
	if prisoners != null and prisoners.size() > 0:
		add_output("")
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]PRISONERS OF WAR[/color]")
		for p in prisoners:
			var p_name = str(p.get("name", "?"))
			var p_captor = Utils.display_nation_name(str(p.get("captor", "")))
			var p_turn = int(p.get("captured_turn", 0))
			var p_line = "  " + p_name + " — held by " + p_captor
			if p_turn > 0:
				p_line += " since turn " + str(p_turn)
			add_output("[color=#" + Utils.COLOR_ERROR + "]" + p_line + ".[/color]")

	# ═══ DIPLOMATIC EVENTS ═══
	# PT-E2: this block existed only on the re-read screen
	# (`dispatch_view.gd:321`) and `main.gd` had ZERO references to
	# `diplomatic_events` — so every agenda shift, revanche, subsidy
	# switch, intent change and third-party peace lived on a screen
	# nobody opens, while the one the player reads every turn skipped
	# diplomacy entirely. Paired with PT-E1, which is what puts anything
	# in the rail at all.
	var diplo_events = data.get("diplomatic_events", [])
	if diplo_events.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]DIPLOMATIC EVENTS[/color]")
		for de in diplo_events:
			var de_text = str(de.get("text", ""))
			var de_priority = str(de.get("priority", "MEDIUM"))
			var de_color = Utils.COLOR_INFO
			match de_priority:
				"HIGH":
					de_color = Utils.COLOR_BATTLE
				"MEDIUM":
					de_color = Utils.COLOR_INFO
				"LOW":
					de_color = Utils.COLOR_INFO
			add_output("[color=#" + de_color + "]  " + de_text + "[/color]")
		add_output("")

	# Peace Deals BPH-D: previous-turn ratification summaries
	if peace_settlements.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]PEACE SETTLEMENTS[/color]")
		for settlement in peace_settlements:
			# Renamed from `headline`: W6-1 added a dispatch-headline local at
			# the top of this function and GDScript forbids the shadow.
			var settlement_headline = str(settlement.get("headline", "Peace Settlement"))
			var detail = str(settlement.get("detail", ""))
			add_output("[color=#" + Utils.COLOR_GOLD + "]  " + settlement_headline + "[/color]")
			if detail != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]    " + detail + "[/color]")
		add_output("")

	# LAPSED ENVOYS
	var lapsed_offers = data.get("lapsed_offers", [])
	if lapsed_offers.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]LAPSED ENVOYS[/color]")
		for lapse in lapsed_offers:
			var l_nation = str(lapse.get("nation", "?"))
			# IQ-7 review R8(b): a lapsed PETITION prints the priced line the
			# lapse hook kept (shown = applied), never "offer lapsed"; R7 —
			# the court's display name, as dispatch_view.gd already did.
			var l_line = str(lapse.get("line", ""))
			if bool(lapse.get("is_petition", false)) and l_line != "":
				add_output("[color=#" + Utils.COLOR_BATTLE + "]  " + l_line + "[/color]")
				continue
			# S14C-X15: a letter that carries its own sentence (a moment's, a
			# call's) prints it — never "'s … offer lapsed unanswered".
			if l_line != "":
				add_output("[color=#" + Utils.COLOR_BATTLE + "]  " + l_line + "[/color]")
				continue
			if bool(lapse.get("is_moment", false)):
				add_output("[color=#" + Utils.COLOR_BATTLE + "]  A letter of the record was left unanswered.[/color]")
				continue
			# PC-F45 (S13e part 4): the letter's display name (R7), never the raw key.
			var l_ptype = str(lapse.get("proposal_type_display", str(lapse.get("proposal_type", "offer")).replace("_", " ").capitalize()))
			add_output("[color=#" + Utils.COLOR_BATTLE + "]  " + Utils.display_nation_name(l_nation) + "'s " + l_ptype + " offer lapsed unanswered[/color]")
		add_output("")

	# ═══ ENVOYS AWAITING RESPONSE ═══
	var pending_envoys = data.get("pending_envoys", [])
	var pending_envoy_count = int(data.get("pending_envoy_count", pending_envoys.size()))
	if pending_envoys.size() > 0 and pending_envoy_count > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]ENVOYS AWAITING RESPONSE[/color]")
		add_output("[color=#" + Utils.COLOR_INFO + "]  Talleyrand: " + Utils.plural(pending_envoy_count, "envoy") + (" awaits" if pending_envoy_count == 1 else " await") + " your reply this turn. Open [b]Envoys[/b] before ending the turn.[/color]")
		for i in range(min(pending_envoys.size(), 3)):
			var envoy = pending_envoys[i]
			var envoy_nation = str(envoy.get("nation", "?"))
			# PC-F45: the backend's display name names the letter; R7 — the
			# court's display name too.
			var envoy_type = str(envoy.get("proposal_type_display", str(envoy.get("proposal_type", "proposal")).capitalize()))
			add_output("[color=#" + Utils.COLOR_INFO + "]    - " + Utils.display_nation_name(envoy_nation) + " — " + envoy_type + "[/color]")
		if pending_envoys.size() > 3:
			add_output("[color=#" + Utils.COLOR_INFO + "]    - ...and " + str(pending_envoys.size() - 3) + " more[/color]")
		add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Berthier: \"I have placed the diplomatic packet atop the morning dispatch, Sire.\"[/color]")
		add_output("")

	# ═══ TURN LIMIT WARNING ═══
	var turn_limit_warning = data.get("turn_limit_warning", null)
	if turn_limit_warning != null and turn_limit_warning is Dictionary:
		var tlw_msg = str(turn_limit_warning.get("message", ""))
		var tlw_sev = str(turn_limit_warning.get("severity", "warning"))
		if tlw_msg != "":
			var tlw_color = Utils.COLOR_ERROR if tlw_sev == "critical" else Utils.COLOR_BATTLE
			add_output("[color=#" + tlw_color + "]  " + tlw_msg + "[/color]")
			add_output("")

	# ═══ TALLEYRAND REPORT ═══
	# â•â•â• DEFEAT WARNING â•â•â•
	# Defeat warning
	var defeat_imminent_warning = data.get("defeat_imminent_warning", null)
	if defeat_imminent_warning != null and defeat_imminent_warning is Dictionary:
		var diw_msg = str(defeat_imminent_warning.get("message", ""))
		var diw_sev = str(defeat_imminent_warning.get("severity", "warning"))
		if diw_msg != "":
			# IQ-2 (Sept 14, 2026): the sandbox arm of this warning may not
			# promise an ending (the 1805 campaign is open-ended), so it names
			# its own heading; the legacy arm sends none and keeps the literal.
			var diw_heading = defeat_imminent_warning.get("heading", "")
			if not (diw_heading is String) or diw_heading == "":
				diw_heading = "DEFEAT WARNING"
			add_output("[color=#" + Utils.COLOR_BERTHIER + "]" + diw_heading + "[/color]")
			var diw_color = Utils.COLOR_ERROR if diw_sev == "critical" else Utils.COLOR_BATTLE
			add_output("[color=#" + diw_color + "]  " + diw_msg + "[/color]")
			# GE-2 (ENDGAME_PLAN §4): the clock LINE — one per held arm, the
			# backend's own words (the war room and the Territories tab print
			# the same line); a paused clock says so and names no date.
			_add_fall_clock_lines(defeat_imminent_warning)
			add_output("")

	# ═══ THE CONGRESS OF PARIS (GE-3, ENDGAME_PLAN §4 — the clock line) ═══
	# The gate before a summons, the sitting's turn and table while it sits,
	# the cooldown after a dissolution — the backend's ONE line
	# (`congress.state_line`, the same words the war room and the Territories
	# tab print); its `severity` picks the tint. Absent on a world whose ending
	# is not authored, and after the Imperial Peace.
	_add_congress_clock_line(data.get("congress_clock", null))
	_add_designs_clock_line(data.get("designs_clock", null))

	# â•â•â• TALLEYRAND REPORT â•â•â•
	# Talleyrand report
	var talleyrand_report = data.get("talleyrand_report", [])
	# FA-N64 (slice 17): the override payoff — "was overriding Talleyrand
	# right?" — was written to this key and read by no renderer.
	var override_note = data.get("talleyrand_override_note", null)
	var has_override_note = override_note != null and str(override_note) != ""
	if (talleyrand_report is Array and talleyrand_report.size() > 0) or has_override_note:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]DIPLOMATIC STATUS[/color]")
		if talleyrand_report is Array:
			for tal_entry in talleyrand_report:
				var tal_msg = str(tal_entry.get("message", "")) if tal_entry is Dictionary else str(tal_entry)
				if tal_msg != "":
					add_output("[color=#" + Utils.COLOR_INFO + "]  " + tal_msg + "[/color]")
		if has_override_note:
			add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Talleyrand: " + str(override_note) + "[/color]")
		add_output("")

	# FA-N71 (slice 17): WAR PURPOSE — WPS-A's section was built on every
	# dispatch and rendered by nothing. Empty until a war has a stated
	# purpose (the boot wars have none — FA-D4).
	var war_objectives = data.get("war_objectives", [])
	if war_objectives is Array and war_objectives.size() > 0:
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]WAR PURPOSE[/color]")
		for wo in war_objectives:
			var wo_text = str(wo.get("text", "")) if wo is Dictionary else str(wo)
			if wo_text != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]  " + wo_text + "[/color]")
		add_output("")

	# ═══ COALITION STATUS ═══
	var coalition_status = data.get("coalition_status", null)
	if coalition_status != null and coalition_status is Dictionary:
		var threat_level = int(coalition_status.get("threat_level", 0))
		var tier = str(coalition_status.get("tier", ""))
		if threat_level > 0:
			add_output("[color=#" + Utils.COLOR_BERTHIER + "]COALITION THREAT[/color]")
			# SF7-X48: the section's tier is the coalition's name (Brewing / Formed
			# are the dangerous ones); the band names stay for an old payload.
			var tier_color = Utils.COLOR_ERROR if tier in ["Brewing", "Formed", "CRITICAL", "HIGH"] else Utils.COLOR_BATTLE
			# S14G-M3 (Pre-Deploy S14h part 2, October 26, 2026): what moved the figure
			# since yesterday's dawn - the backend's own sentence ("up 8 since
			# yesterday (Won a battle +3, Won a decisive battle +5)"); absent
			# where yesterday's figure is unknown, and the line reads as before.
			var threat_delta_line = str(coalition_status.get("threat_delta_line", ""))
			var threat_tail = (" — " + threat_delta_line) if threat_delta_line != "" else ""
			# Row FUN, FUN-5 (FUN5-25): the tier in words, never "[Murmurs]".
			var tier_words: String = Utils.coalition_tier_words(tier)
			var tier_part: String = (" — " + tier_words) if tier_words != "" else ""
			add_output("[color=#" + tier_color + "]  Threat: " + str(threat_level) + "/100" + tier_part + threat_tail + "[/color]")
			var brewing = coalition_status.get("brewing", null)
			if brewing != null and brewing is Dictionary:
				var brew_turns = int(brewing.get("turns_remaining", 0))
				# SF-RR7: a brew the Congress holds waits on Paris — no countdown.
				var brew_paris = str(brewing.get("waits_on_paris", ""))
				if brew_paris != "":
					add_output("[color=#" + Utils.COLOR_BATTLE + "]  A coalition brews — " + brew_paris + ".[/color]")
				else:
					add_output("[color=#" + Utils.COLOR_ERROR + "]  Coalition forming in " + str(brew_turns) + " turns![/color]")
			var active_coal = coalition_status.get("active_coalition", null)
			if active_coal != null and active_coal is Dictionary:
				var coal_name = str(active_coal.get("name", "Coalition"))
				var coal_leader = str(active_coal.get("leader", "?"))
				add_output("[color=#" + Utils.COLOR_ERROR + "]  ACTIVE: " + coal_name + " — Leader: " + coal_leader + "[/color]")
			# SF-LB-3 (Score Finish Step 7b): the next league in one line; the
			# rows and their prices live on the Dispatch (R) and the Balance of
			# Europe tab (D). S14G-X76 (Pre-Deploy S14h part 2): the key in the
			# focus-safe form every other card says ("D, or Alt+D while you type" -
			# a bare D types into the line).
			var league_line = str(coalition_status.get("league_line", ""))
			if league_line != "":
				add_output("[color=#" + Utils.COLOR_BATTLE + "]  " + league_line + " The Balance of Europe (D, or Alt+D while you type) names the price to keep each court out.[/color]")
			add_output("")

	# ═══ TODAY — the first morning's doors (LV-1, row EP F1) ═══
	# Only the turn-1 briefing carries it: the orders the board will take,
	# read off the counsel's one source, and first contact's three doors.
	var today = data.get("today", null)
	if today is Dictionary and not today.is_empty():
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]TODAY[/color]")
		# Row PW part 2: what to do with the map, first and in plain words.
		var what_now = str(today.get("what_now", ""))
		if what_now != "":
			add_output("[color=#" + Utils.COLOR_GOLD + "]  " + what_now + "[/color]")
		var today_orders = today.get("orders", [])
		if today_orders is Array and today_orders.size() > 0:
			# SF7-X47: the header is the backend's sentence (a choice, not a plan).
			var today_header = str(today.get("orders_header", "Orders the board will take at once:"))
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + today_header + "[/color]")
			for order in today_orders:
				add_output("[color=#" + Utils.COLOR_COMMAND + "]    • " + str(order) + "[/color]")
			# S14E-24: an attack among them is taught with its free preview.
			var today_hint = str(today.get("orders_hint", ""))
			if today_hint != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]  " + today_hint + "[/color]")
		var today_doors = str(today.get("doors", ""))
		if today_doors != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + today_doors + "[/color]")
		var today_cabinet = str(today.get("cabinet", ""))
		if today_cabinet != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + today_cabinet + "[/color]")
		# SR-7d DC-3a (DOCTRINES_SPEC §4a): our doctrine, named on the first
		# morning with the screen that shows it.
		var today_doctrine = today.get("doctrine", "")
		if today_doctrine is String and today_doctrine != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + today_doctrine + "[/color]")
		# VP-1 (S14b part 2): the road page's door — a line, never a typed chip.
		var today_designs = today.get("designs", "")
		if today_designs is String and today_designs != "":
			add_output("[color=#" + Utils.COLOR_GOLD + "]  " + today_designs + "[/color]")
		add_output("")

	# ═══ BERTHIER'S NOTE ═══
	add_output("[color=#" + Utils.COLOR_OBSERVATION + "]  Berthier: \"" + berthier_note + "\"[/color]")
	# Session UI-6 (November 13, 2026): folded, the dispatch's closing rule goes —
	# the desk's short, bottom-aligned log showed it alone over the greeting (the
	# blind readers' "stray rule", twice); the blank line still parts the
	# dispatch from what follows. On the page the block closes on its rule.
	if not Utils.explanations_folded():
		add_output("[color=#" + Utils.COLOR_BERTHIER + "]════════════════════════════════════[/color]")
	add_output("")

func _display_turn_advance(action_info: Dictionary):
	"""Display automatic turn advancement when actions run out."""
	# Close all information screens on turn transition (avoid stale data)
	if top_bar:
		top_bar.close_all_screens()

	var new_turn = int(action_info.get("new_turn", current_turn + 1))
	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]  Actions exhausted — Turn " + str(int(new_turn)) + " begins[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("")

func _show_action_cost(action_info: Dictionary):
	"""Show action point usage."""
	var cost = int(action_info.get("cost", 0))
	var remaining = int(action_info.get("remaining", actions_remaining))
	
	if cost > 0:
		# Row FUN, FUN-5 (FUN5-25): words, not "[3/4 actions remaining]".
		add_output("[color=#" + Utils.COLOR_INFO + "]   " + str(int(remaining)) + " of " + str(int(max_actions)) + " actions left this turn[/color]")


func _take_goals_met(response: Dictionary) -> void:
	"""Row FUN, Session FUN-3: the goals the reply's order met (`goals_met`,
	riding only when one was) — each told ONCE: a GOAL MET box in the log and a
	toast. The reward is already in the chest (the server paid it before it
	built this reply); a goal met while the turn turned is the morning
	report's, never this box's. Read here, beside the desk, so every reply road
	that syncs the HUD tells it — a peace signed at the table as much as an
	order typed on the line."""
	var rows = response.get("goals_met", [])
	if not (rows is Array):
		return
	for r in rows:
		if not (r is Dictionary):
			continue
		var gid := str(r.get("goal", ""))
		if gid == "" or _goals_told.has(gid):
			continue
		_goals_told[gid] = true
		var line := str(r.get("line", ""))
		if line == "":
			line = str(r.get("title", ""))
		var reward := str(r.get("reward", ""))
		var said := "Goal met: " + str(r.get("title", "")) + (" — " + reward if reward != "" else "")
		# Row FUN, FUN-B1: a battle is about to be shown — its result is not
		# told over it; the goal is said when the battle's window closes.
		if _a_battle_waits_to_be_watched():
			_goals_said_later.append(said)
		else:
			ToastLayer.say(said, "letter")
		# The review (lanes 2 and 3): the box is written AFTER the order's own
		# report (its battle, its result) — the HUD sync runs before them, so
		# the box waits for the end of this frame's handling.
		_goals_pending.append(line)
	if not _goals_pending.is_empty() and not _goals_flush_queued:
		_goals_flush_queued = true
		_flush_goals_met.call_deferred()


func _flush_goals_met() -> void:
	"""Row FUN, Session FUN-3: the GOAL MET boxes this reply earned, written
	after everything the reply's handler printed (`_take_goals_met`)."""
	_goals_flush_queued = false
	if _a_battle_waits_to_be_watched():
		return   # FUN-B1: the box waits with the toast (`_say_the_goals_held`)
	for line in _goals_pending:
		add_output("")
		add_output("[color=#" + Utils.COLOR_GOLD + "]┌─── GOAL MET ───┐[/color]")
		add_output("[color=#" + Utils.COLOR_GOLD + "]  " + _ui6_bb_escape(str(line)) + "[/color]")
		add_output("[color=#" + Utils.COLOR_GOLD + "]└────────────────┘[/color]")
		add_output("")
	_goals_pending.clear()


func _a_battle_waits_to_be_watched() -> bool:
	"""Row FUN, FUN-B1: a battle of this reply is stashed to be shown, or its
	window stands — whatever tells its result waits for the window to close."""
	return pending_diorama_data != null or (battle_diorama != null and battle_diorama.visible)


func _say_the_goals_held() -> void:
	"""Row FUN, FUN-B1: the goals a battle met, said now that it has been
	watched (or skipped) — the toast, then the GOAL MET box."""
	if _a_battle_waits_to_be_watched():
		return
	for said in _goals_said_later:
		ToastLayer.say(str(said), "letter")
	_goals_said_later.clear()
	if not _goals_pending.is_empty() and not _goals_flush_queued:
		_goals_flush_queued = true
		_flush_goals_met.call_deferred()

func _display_feedback(feedback: Dictionary):
	"""Display AI feedback from LLM response (words, not numbers)."""
	if feedback.is_empty():
		return

	# Strategic feedback (eloquence/inspiration)
	if feedback.has("strategic") and feedback.strategic != "":
		add_output("[color=#" + Utils.COLOR_FEEDBACK + "][i]" + feedback.strategic + "[/i][/color]")

	# Ambiguity feedback (clarity)
	if feedback.has("ambiguity") and feedback.ambiguity != "":
		add_output("[color=#" + Utils.COLOR_FEEDBACK + "][i]" + feedback.ambiguity + "[/i][/color]")


func _enemy_phase_is_quiet_fog(phase) -> bool:
	"""S14G-27: true for an enemy phase that is fog and nothing else (the
	backend's `fog_only`: no visible action, no enemy victory) in which no
	court it names is at war with France or in a truce with her
	(`fog_war_courts` empty). Anything else - visible actions, a victory,
	a war or truce court - keeps the blocking ENEMY PHASE box."""
	if not (phase is Dictionary):
		return false
	if not bool(phase.get("fog_only", false)) or phase.has("enemy_victory"):
		return false
	var war_courts = phase.get("fog_war_courts", [])
	return war_courts is Array and war_courts.is_empty()


func _print_quiet_fog_lines(phase: Dictionary) -> void:
	"""S14G-27: the quiet fog phase's one line, in the terminal's info colour
	(the same sentence the box would have carried)."""
	var lines = phase.get("fog_hidden_summary", [])
	if not (lines is Array):
		return
	for line in lines:
		if str(line).strip_edges() != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]" + str(line) + "[/color]")


func _show_mild_dispatches(response):
	"""V2a: Show MILD concerns as 'Field Dispatches' in the turn log.
	Atmosphere text — feels like reading war dispatches, not game feedback.
	Key 'mild_concerns' must match exactly what main.py sends — verify with curl if dispatches stop appearing."""
	if not response.has("mild_concerns"):
		return
	var concerns = response.mild_concerns
	if concerns is Array and concerns.size() > 0:
		add_output("")
		add_output("[color=#" + Utils.COLOR_DISPATCH + "]━━ Field Dispatches ━━[/color]")
		for concern in concerns:
			var marshal_name = concern.get("marshal", "Unknown")
			var msg = concern.get("message", "")
			if msg != "":
				add_output("[color=#" + Utils.COLOR_DISPATCH + "]  " + msg + "[/color]")
		add_output("")


func _pw_digest_of(response) -> Dictionary:
	"""Row PW: the end-turn response's `while_you_waited` ({} when it has none)."""
	if not (response is Dictionary):
		return {}
	var d = (response as Dictionary).get("while_you_waited", {})
	return d if d is Dictionary else {}


func _pw_digest_has_news(digest: Dictionary) -> bool:
	return not digest.is_empty() and not bool(digest.get("quiet", true))


func _turn_head_of(response) -> Dictionary:
	if not (response is Dictionary):
		return {}
	var head = (response as Dictionary).get("turn_head", {})
	return head if head is Dictionary else {}


func _head_has_lines(head: Dictionary) -> bool:
	var lines = head.get("lines", [])
	return lines is Array and not (lines as Array).is_empty()


func _head_has_news(head: Dictionary) -> bool:
	"""A head line other than "nothing of yours changed" (a marshal's line, a
	goal met, a system woken, a court turned against you)."""
	for row in head.get("lines", []):
		if row is Dictionary and str(row.get("kind", "")) != "quiet":
			return true
	return false


func _say_the_head(head: Dictionary) -> void:
	"""The log keeps the report's five lines and the door to the whole report."""
	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]━━ What changed for you ━━[/color]")
	for row in head.get("lines", []):
		if not (row is Dictionary) or str(row.get("text", "")).strip_edges() == "":
			continue
		# (each line's ink is a palette token: the log's colour census reads it)
		var head_ink := Utils.COLOR_INFO
		match str(row.get("tone", "")):
			"good":
				head_ink = Utils.COLOR_SUCCESS
			"bad":
				head_ink = Utils.COLOR_ERROR
			"warn":
				head_ink = Utils.COLOR_WARNING
			"voice":
				head_ink = Utils.COLOR_MARSHAL
		if str(row.get("kind", "")) == "woke":
			head_ink = Utils.COLOR_GOLD
		add_output("[color=#" + head_ink + "]  " + str(row.get("text", "")) + "[/color]")
	var more := int(head.get("more", 0))
	var key := Keys.hint("dispatch")
	var door := "[url=" + DISPATCH_DOOR_META + "]The whole morning report: the Dispatch screen" \
		+ (" " + key if key != "" else "") + " ▸[/url]"
	if more > 0:
		door = "+" + str(more) + " more — " + door
	add_output("[color=#" + Utils.COLOR_GOLD + "]  " + door + "[/color]")


func _fun4_say_the_battle(mark: Dictionary) -> void:
	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]━━ " + str(mark.get("line", "")) + " ━━[/color]")
	var lines = mark.get("lines", [])
	if lines is Array:
		for row in lines:
			add_output("[color=#" + Utils.COLOR_INFO + "]  " + str(row) + "[/color]")


func _fun4_say_what_woke(head: Dictionary, response) -> void:
	"""A system that woke as the turn turned says so ("Sire, …") — inside the
	report's head when there is one (its `woke` lines), else here, in the log
	(the reply's `woke`: one line of text per system)."""
	if not (response is Dictionary) or _head_has_lines(head):
		return
	var woke = (response as Dictionary).get("woke", [])
	if not (woke is Array):
		return
	for row in woke:
		var text := str((row as Dictionary).get("text", "")) if row is Dictionary else str(row)
		if text.strip_edges() != "":
			add_output("[color=#" + Utils.COLOR_GOLD + "]" + text + "[/color]")


func _pw_say_the_digest(digest: Dictionary, head: Dictionary = {}) -> void:
	"""What changed for the player, in the log and on the map: the provinces
	flash, the digest's lines are printed. Row FUN, FUN-4: with a head in hand,
	its five lines and the door instead of every row."""
	if digest.is_empty() and not _head_has_lines(head):
		return
	var flash = digest.get("flash", [])
	# Row PW part 3: a turn the map already told flashed these provinces in its
	# second beat, where the eye was; the report's close does not flash them
	# again (it did — "by design", and it read as a second event). A telling
	# skipped before that beat, or not played at all, still flashes here.
	var told: bool = bool(_pw_last_replay.get("flashed", false)) \
		and int(_pw_last_replay.get("digest_turn", -1)) == int(digest.get("turn", -2))
	if not told and flash is Array and not flash.is_empty() and map_area != null \
			and map_area.has_method("flash_regions"):
		map_area.flash_regions(flash)
	if _head_has_lines(head):
		_say_the_head(head)
		return
	if not _pw_digest_has_news(digest):
		return
	# The log keeps what the window said (the window is gone once Continue is pressed).
	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]━━ The enemy's moves ━━[/color]")
	for wyw_group in ["lost", "gained", "friends_lost", "friends_gained", "battles", "beside"]:
		var rows = digest.get(wyw_group, [])
		if not (rows is Array):
			continue
		# (each line's ink is a palette token: the log's colour census reads it)
		var wyw_ink := Utils.COLOR_INFO
		if wyw_group in ["lost", "friends_lost"]:
			wyw_ink = Utils.COLOR_ERROR
		elif wyw_group in ["gained", "friends_gained"]:
			wyw_ink = Utils.COLOR_SUCCESS
		elif wyw_group == "beside":
			wyw_ink = Utils.COLOR_WARNING
		for row in rows:
			if row is Dictionary and str(row.get("line", "")) != "":
				add_output("[color=#" + wyw_ink + "]  " + str(row.get("line", "")) + "[/color]")
	var keep := str(digest.get("keep_it", ""))
	if keep != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]  " + keep + "[/color]")


# ════════════════════════════════════════════════════════════════════════════
# STRATEGIC COMMAND UI (Phase J)
# ════════════════════════════════════════════════════════════════════════════

func _display_jealousy_attacks(response) -> void:
	"""PT-F1: show the battle a marshal fought without being ordered to.

	`process_autonomous_attacks` returns the full executor result for
	every attack it fires and it was assigned to a local nothing read.
	The player was told "Murat, hungry for glory, has attacked Archduke
	John on his own initiative." and shown nothing else — no battle, no
	report, no casualties, no diorama — while Murat lost 3,387 men with
	no event to explain it. Reproduced on all four of the campaign's
	autonomous attacks.
	"""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var attacks = response.get("jealousy_attacks", [])
	if typeof(attacks) != TYPE_ARRAY or attacks.is_empty():
		return
	for attack in attacks:
		if typeof(attack) != TYPE_DICTIONARY:
			continue
		var who = str(attack.get("jealousy_autonomous", "A marshal"))
		add_output("")
		add_output("[color=#" + Utils.COLOR_ERROR + "]⚔ "
			+ Utils.humanize_nation_keys_in_text(who)
			+ " went in without orders:[/color]")
		var events = attack.get("events", [])
		var battle_event = {}
		if typeof(events) == TYPE_ARRAY:
			for evt in events:
				if typeof(evt) == TYPE_DICTIONARY and str(evt.get("type", "")) == "battle":
					battle_event = evt
					break
		# The chokepoint: link + stash ride this call.
		_display_battle_result(str(attack.get("message", "")), battle_event, {})
		if attack.has("reinforcement_messages"):
			var reinf = attack.get("reinforcement_messages", [])
			if typeof(reinf) == TYPE_ARRAY and not reinf.is_empty():
				_display_reinforcement_messages(reinf)
		if attack.has("battle_report") and attack.battle_report != null:
			_display_berthier_report(attack.battle_report)


func _no_envoys_line() -> String:
	"""RE-C (RECURRING_EVENTS_SPEC.md §12b.1): the one pointer into the home —
	the clause joins only once the client has seen the page's dict (an armed
	world); a world without a deck keeps the old sentence."""
	if dispatch_view != null and dispatch_view.has_method("has_correspondence") and dispatch_view.has_correspondence():
		return "No pending envoys at this time, and the Correspondence (the Dispatch) keeps every letter answered."
	return "No pending envoys at this time."


func _failure_line(response, head: String) -> String:
	"""DD-C (Pre-Deploy S7b): the backend's own sentence for a failed save or
	load ("Save failed — the disk is full. Free some space and save again."),
	with `head` added only when the sentence does not already carry it — the
	route's refusals ("Invalid save name") and the version messages do not.
	The old arm prefixed every message, so the player read "Save failed: Save
	failed: [Errno 28] …" with a filesystem path in it."""
	var why = ""
	if response is Dictionary:
		why = str(response.get("message", "")).strip_edges()
	if why == "":
		why = "Unknown error"
	if why.begins_with(head):
		return why
	return head + ": " + why


# ── order success cues ──────────────────────────────────────────────────────

func _ui5_ap_total() -> int:
	return int(actions_remaining) * 100 + int(admin_actions_remaining)


func _ui5_verb_for(event_type: String, text: String) -> String:
	match event_type:
		"battle", "conquest":
			return "attack"
		"bombardment":
			return "bombard"
		"move":
			return "move"
		"scout":
			return "scout"
		"recruit":
			return "recruit"
		"defend":
			return "defend"
	var t := " " + text + " "
	for pair in UI5_VERB_WORDS:
		if t.contains(" " + str(pair[0])):
			return str(pair[1])
	return ""


func _ui5_order_cue(_response, event_type: String) -> void:
	"""ONE cue per successful player order: the order spent some of the day
	(a status, a question, a help line or an end turn spends none)."""
	var mark := _ui5_ap_mark
	var text := _ui5_order_text
	_ui5_ap_mark = -1
	_ui5_order_text = ""
	if event_type == "turn_end" or mark < 0:
		return
	if _ui5_ap_total() >= mark:
		return
	AudioManager.play_result(_ui5_verb_for(event_type, text))


# ── the marshal board's marks ───────────────────────────────────────────────

func _status_mark(icon_name: String, status: String, stat_glyph: bool = false) -> String:
	var hex: String = Utils.COLOR_INFO
	if status == "broken" or status == "retreating":
		hex = Utils.COLOR_ERROR
	elif status == "idle_restless":
		hex = Utils.COLOR_BATTLE
	var path: String = Utils.glyph(icon_name) if stat_glyph else (Utils.ICON_PHOSPHOR + icon_name + ".svg")
	return Utils.bb_icon(path, 16, hex)
