extends "res://scripts/main_desk.gd"

# =============================================================================
# main_screens.gd — screens, panels and dialogs: which one is open, the keys and buttons that open them, saving and loading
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

func _show_welcome():
	"""Display welcome message with proper formatting."""
	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "][b]═══════════════════════════════════════[/b][/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "][b]        IMPERIAL HEADQUARTERS[/b][/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "][b]═══════════════════════════════════════[/b][/color]")
	add_output("")
	add_output("[color=#" + Utils.COLOR_INFO + "]September 1805 — The War of the Third Coalition[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]You are Napoleon Bonaparte.[/color]")
	add_output("")


func _boot_view_shown(view: String) -> bool:
	"""Row FUN, FUN-5 (FUN5-71): whether the M key reaches `view` on this
	world — the map's own rule (`map_fill_mode_available`: the fear view
	needs `court_fear`, the sea view the overlay's `seas`). The first board
	may not have reached the map when the help prints (it waits for the
	map's topology), so the board the help is printed with is read too."""
	if view != "fear" and view != "sea":
		return true
	if map_area != null and map_area.has_method("map_fill_mode_available") \
			and map_area.map_fill_mode_available(view):
		return true
	if view == "fear":
		var fear = _boot_board.get("court_fear", {})
		return fear is Dictionary and not (fear as Dictionary).is_empty()
	var overlay = _boot_board.get("naval_overlay", {})
	var seas = (overlay as Dictionary).get("seas", []) if overlay is Dictionary else []
	return seas is Array and not (seas as Array).is_empty()


func _push_stored_llm_key() -> void:
	"""BYOK (Main Menu pass): if the player stored an Anthropic key in
	Settings, hand it to the backend's /config/llm now — the backend keeps it
	in memory only, so every fresh server start needs this push."""
	var stored_key := UiSettings.get_api_key()
	if stored_key == "":
		return
	api_client.set_llm_key(stored_key, _on_llm_key_pushed)


func _on_llm_key_pushed(response) -> void:
	if response.success:
		add_output("[color=#" + Utils.COLOR_INFO + "]Berthier's aide holds your parser key (…"
			+ UiSettings.get_api_key().right(4) + ") — live parsing armed.[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_INFO + "]Your stored parser key was not accepted; the backend keeps its .env configuration.[/color]")


func _on_pause_main_menu_requested() -> void:
	"""Leave the campaign for the Main Menu. The world lives on in the
	backend's memory (plus the per-turn autosave), so the menu's 'Return to
	the War Room' re-enters it without a load."""
	MenuBoot.came_from_game = true
	MenuBoot.pending_action = ""
	AudioManager.stop_all_loops()
	# Review round: one-shots live under the same singleton and had no
	# equivalent sweep, and `dialog_manager.hide_all()` below raw-hides
	# every popup WITHOUT running its close handler — so a 5-second peal
	# rang on into the freshly loaded campaign.
	AudioManager.stop_all_cues()
	get_tree().change_scene_to_file("res://scenes/main_menu.tscn")


func _on_map_topology_received(response):
	"""Backend /map_topology payload — hand off adjacency to the map renderer (§3.2)."""
	if not response or not response.get("success", false):
		if DEBUG_VERBOSE:
			print("⚠️  MAIN: /map_topology fetch failed: %s" % response)
		if not _initial_map_bootstrapped:
			_initial_topology_failed = true
			_try_finalize_initial_map_bootstrap()
		return
	if _initial_map_bootstrapped:
		if map_area and map_area.has_method("set_region_topology"):
			map_area.set_region_topology(response)
		return
	_pending_initial_map_topology = response.duplicate(true)
	_initial_topology_failed = false
	_try_finalize_initial_map_bootstrap()


func _update_map_from_game_state(game_state: Dictionary, played: bool = false) -> void:
	# One seam for every map refresh: regions + the DEF-5 naval overlay
	# (sea-link verdict tint + port blockade glyphs, NAVAL_SPEC section 9).
	_remember_game_state(game_state)
	_pw_replay_board = {}
	if played and map_area.has_method("play_all_regions"):
		# row PW part 2: the pieces march first; the provinces that changed
		# hands take their colour when they arrive (`_pw_play_then_report`)
		_pw_replay_board = map_area.play_all_regions(game_state.map_data, PW_REPLAY_MARCH_S)
	else:
		map_area.update_all_regions(game_state.map_data)
	if map_area.has_method("update_naval_overlay"):
		map_area.update_naval_overlay(game_state.get("naval_overlay", {}))
	# Row FUN, FUN-2: every court's fear of France, for the "Who fears you" map mode.
	if map_area.has_method("update_court_fear"):
		map_area.update_court_fear(game_state.get("court_fear", {}), int(game_state.get("fear_line", 50)),
			game_state.get("fear_house", []))
	_update_admiralty_chip(game_state.get("naval_overlay", {}))
	# "The Levy is Open" (econ spec review §6): nation-level, so it rides the
	# summary's top level rather than every province — the region panel reads
	# it to say what the establishment allows without a per-region scan.
	if map_area.has_method("update_levy"):
		map_area.update_levy(game_state.get("levy", {}))
	# CRT-9 (CQ-21): the turn's action pools, so the region panel's
	# administrative chips dim when none is left.
	if map_area.has_method("update_action_pools"):
		map_area.update_action_pools(game_state.get("action_pools", {}))
	# CC-3: a selected corps missing from the new board is let go; one still
	# standing has his roads read again (the board moved under them).
	_reread_order_selection()


func _try_finalize_initial_map_bootstrap() -> void:
	if _initial_map_bootstrapped or map_area == null:
		return
	if _pending_initial_map_topology.is_empty():
		if not _initial_topology_failed:
			return
	elif map_area.has_method("set_region_topology"):
		map_area.set_region_topology(_pending_initial_map_topology)
	if not _pending_initial_map_data.is_empty():
		map_area.update_all_regions(_pending_initial_map_data)
		if map_area.has_method("update_naval_overlay"):
			map_area.update_naval_overlay(_pending_initial_naval_overlay)
		_update_admiralty_chip(_pending_initial_naval_overlay)
	_pending_initial_map_data.clear()
	_pending_initial_naval_overlay.clear()
	_pending_initial_map_topology.clear()
	map_area.visible = true
	_initial_map_bootstrapped = true


func _close_battle_hand() -> void:
	"""Put the waiting battle's window away without the dismissal's own chain."""
	if battle_diorama == null:
		return
	battle_diorama.end_hand()
	if battle_diorama.visible:
		_day_parking = true
		battle_diorama._on_close_pressed()
		_day_parking = false


func _on_campaign_end_main_menu_requested() -> void:
	_on_pause_main_menu_requested()


func _on_view_field_requested(payload: Dictionary) -> void:
	# Opened over the enemy-phase dialog: fresh battle → full cinematic;
	# closing returns focus to the dialog beneath (its input hold stands).
	if battle_diorama == null or not (payload is Dictionary):
		return
	_diorama_standalone = false
	# Row FUN, FUN-B1 (FUNB1-8): a battle watched from the list is not played a
	# second time when the chain raises it after the list's Continue — it comes
	# up as it ended (a day's table and its menu, at once). Seen in the real
	# game: Charles's attack at Milan, watched for its eight hours, played again.
	if pending_diorama_data is Dictionary and _the_same_battle(pending_diorama_data, payload):
		_day_settled_for = pending_diorama_data
	# FUNB1-12: a battle already watched before this list opened comes up as it
	# ended; any other battle of the list plays (it has not been seen). FUN-B4 (the
	# review): a battle of the turn he fought by hand is marked `watched` — it too
	# comes up as it ended, never from its first hour
	var seen: bool = bool(payload.get("watched", false)) \
			or (_phase_battle_watched is Dictionary and _the_same_battle(_phase_battle_watched, payload))
	battle_diorama.show_diorama(_day_fresh(payload), not seen)   # BA-3: a day's chips are read again

func _reset_frontend_state_for_world_swap(clear_output: bool = true):
	"""Clear transient local UI state before hydrating a different campaign."""
	_pw_shut_the_stack_list()   # row PW: the "Which corps?" list is the old board's
	_ic_forget_the_board()      # row IC: the desk's lines and its latches are the old board's
	# S14d: the first-open acknowledgements are THIS world's (a new game or a
	# load in the same client session starts afresh).
	if api_client and api_client.has_method("reset_first_open_acks"):
		api_client.reset_first_open_acks()
	if top_bar:
		# UXR-D4: a load or a new campaign unpins the Side Desk as well.
		top_bar.close_everything()
	# Review fix (UX pass July 16): hide_all() below does a raw hide() that
	# skips close_panel(), so the `closed` signal would never clear the map's
	# selected-province glow — the OLD campaign's province would stay rim-lit
	# on the freshly loaded world. Close it properly first.
	if region_panel and region_panel.visible:
		region_panel.close_panel()
	if dialog_manager:
		dialog_manager.hide_all()
	# Aug 30, 2026 review: `hide_all()` raw-hides every popup WITHOUT running
	# its close handler, so neither ownership seam fires and the one-shots —
	# children of the AudioManager singleton, not of any scene — ring on into
	# the freshly loaded campaign. UX23-B added exactly this sweep for the
	# main-menu path and this in-scene swap (Load / New Campaign / the
	# tutorial boot) never got it: the same 5-second peal, one door over.
	AudioManager.stop_all_cues()
	AudioManager.stop_all_loops()
	# Session UI-5: the wind bed died here for the rest of the session — the
	# study's ambience starts again with the new world.
	AudioManager.start_ambience()
	if top_bar and top_bar.has_method("reset_figure_deltas"):
		top_bar.reset_figure_deltas()
	_audio_seen_war_ids = {}
	_war_last_scores = {}
	if codex != null:
		codex.close()
	if save_dialog != null and save_dialog.visible:
		save_dialog.close()
	if notification_bar and notification_bar.has_method("update_notifications"):
		notification_bar.update_notifications([])

	pending_enemy_phase_response = null
	pending_dispatch_data = null
	_dispatch_told_by_the_head = false   # Row FUN, FUN-4
	pending_strategic_response = null
	pending_redemption = false
	# WO-36 / WO-40: these five survived the reset. The stale
	# `_redemption_recheck_turn` was WO-36's real cause — the once-per-turn
	# recovery poll returned early when a same-turn reload (the ordinary
	# savescum) landed on a turn already polled, so the restored redemption
	# stayed silent for the rest of that turn. The identical hazard IGR-F
	# review [5] fixed for `_envoy_digest_shown_turn` below. The four
	# stashes are WO-40: a PREVIOUS campaign's stashed popup survived a load
	# and raised at the next control return in the new world — and a live
	# `pending_redemption_data` also short-circuits the recovery poll's own
	# guard, so the NEW world's real question was never polled for.
	_redemption_recheck_turn = -1
	# PC15-10 B4b (F9): EVERY stash, not the five this reset used to clear —
	# the petition, the deferred hard stop, the capture question and the
	# relayed order survived a Load, and the old campaign's relayed order was
	# typed into the new campaign's command line.
	_clear_pending_surfaces()
	# GE-2: a PREVIOUS campaign's stashed ending, its shown-list and its
	# closed command line must not outlive the world they belonged to.
	_endings_shown.clear()
	_ending_fetch_pending = false
	_campaign_over = false
	last_battle_diorama = null
	pending_charge_marshal = ""
	pending_charge_target = ""
	interrupt_queue.clear()
	_last_command_response = {}
	_cached_wars = []
	_cached_coalition_data = null
	_has_active_wars = false
	_dismissed_proposal_nation = ""
	_pending_envoy_request_active = false
	_awaiting_end_turn_confirmation = false
	_idle_warned = false   # Session UI-5 review: the idle corps' latch, as the army's and the treasury's
	_take_warned = false   # row PW
	# Session UI-6: a new world opens with the slim bar's log folded, its reply line blank.
	_ui5_close_log()
	_bar_reply_text = ""
	# IGR-F review [5]: the letter-book latches are per-turn, and a LOAD
	# produces no `turn_end` event — so the `_display_turn_change` re-arm never
	# runs. Loading a save whose turn matches one already raised this session
	# would silently skip the auto-raise. Reload-the-current-turn is the
	# ordinary savescum pattern.
	_envoy_digest_shown_turn = -1
	_set_pending_envoy_count(0)
	_set_cabinet_locked(false)   # S14E-18: the new world's desk is clear
	command_history.clear()
	history_index = -1
	command_input.text = ""
	_offered_command = ""
	_parked_draft = ""
	_clear_order_selection()   # CC-3: a load or a new campaign lets him go
	# Session UI-6: no reading, no remembered answer and no board's words
	# outlive the world they were read on; an order's re-select goes with it.
	_card_sent_for = ""
	_readback_cancel()
	_readback_forget()
	_history_known_built = false

	if clear_output:
		output_display.clear()
		_output_version += 1   # FUN5-70
		message_count = 0
		_output_messages.clear()

func _is_hotkey_blocked() -> bool:
	"""True when hotkeys should not fire (typing or modal open)."""
	return command_input.has_focus() or _is_modal_dialog_open()


func _petition_allows_lookup() -> bool:
	"""A14: G opens the Generals screen while a marshal petition is up.

	Scoped deliberately — it is true ONLY while the petition card itself is
	the thing on screen, and never while the player is typing. Every other
	hotkey stays blocked, and the petition stays modal."""
	if command_input and command_input.has_focus():
		return false
	if marshal_petition_dialog == null or not marshal_petition_dialog.visible:
		return false
	return true

func _on_screen_changed(screen_name: String):
	"""Handle top bar screen open/close — toggle map interaction."""
	if screen_name != "":
		# Screen opened — block map interaction
		_clear_order_selection()   # CC-3: a screen lets a selected corps go
		map_area.mouse_filter = Control.MOUSE_FILTER_IGNORE
		map_area.panning_enabled = false
	else:
		# All screens closed — restore map interaction
		map_area.mouse_filter = Control.MOUSE_FILTER_STOP
		map_area.panning_enabled = true
	# N4i: Update war panel visibility when screens open/close
	_update_war_panel_visibility()


func _on_wizard_open_congress_requested():
	"""GE-3: the wizard's Congress row → the Diplomatic Ledger on its
	CONGRESS tab (the same review-target road a notification takes)."""
	if top_bar and top_bar.has_method("open_diplomatic_ledger_review"):
		top_bar.open_diplomatic_ledger_review("ledger_congress")


# ════════════════════════════════════════════════════════════════════════════
# DIPLOMACY WIZARD (Session B)
# ════════════════════════════════════════════════════════════════════════════

func _on_diplomacy_button_pressed():
	"""Handle Diplomacy button click."""
	_open_diplomacy_wizard()


# ═══════ ES-7 SECOND PASS (§0.6.8 item 6): THE MARSHAL'S REWARD ═══════

func _on_reward_requested(card: Dictionary):
	"""The Generals screen's [Reward…] link — open the portfolio dialog."""
	if reward_dialog:
		reward_dialog.show_reward(card)


func _open_reward_for_marshal(marshal_name: String):
	"""Open the reward dialog for a marshal named from somewhere OTHER than
	his card — today, a click on his reward-rail notification.

	The dialog wants the whole card, and `/marshal_overview` is the one place
	that builds it, so this fetches and picks rather than inventing a second
	payload (the "two implementations of one rule" trap this codebase keeps
	paying for)."""
	if marshal_name.is_empty() or reward_dialog == null:
		return
	_reward_deep_link_name = marshal_name
	api_client.get_marshal_overview(_on_reward_deep_link_overview)


func _on_reward_deep_link_overview(response: Dictionary):
	var wanted := _reward_deep_link_name
	_reward_deep_link_name = ""
	if wanted.is_empty() or reward_dialog == null:
		return
	for card in response.get("marshals", []):
		if card is Dictionary and str(card.get("name", "")) == wanted:
			reward_dialog.show_reward(card)
			return
	add_output("[color=#" + Utils.COLOR_GOLD + "]Marshal %s is not on the rolls, Sire.[/color]"
			% wanted)

func _refresh_open_info_screens():
	"""Re-fetch whichever info surfaces are open (Generals, diplomatic
	ledger, region panel) after a deferred resolution changed state."""
	for screen_name in ["generals", "diplomatic_ledger", "ledger"]:
		if top_bar and top_bar.screens.has(screen_name):
			var node = top_bar.screens[screen_name]
			if node and node.has_method("refresh_if_open"):
				node.refresh_if_open()
	if region_panel and region_panel.has_method("refresh_if_open"):
		region_panel.refresh_if_open()


func _on_ledger_open_diplomacy_for(nation: String):
	"""[Cede Province…] — close the ledger, open the wizard at that nation
	(its positive-path picker states each eligible province's terms)."""
	if nation.is_empty() or not diplomacy_wizard:
		return
	if _is_modal_dialog_open():
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	diplomacy_wizard.open_for_nation(nation)


func _on_region_panel_closed():
	"""The panel closed (X, ESC, right-click, toggle) — clear the glow."""
	if map_area and map_area.has_method("set_selected_region"):
		map_area.set_selected_region("")
	# CC-1: the glow goes back to whatever the draft names.
	_draft_glow_region = ""
	_refresh_draft_glow()


func _on_map_fleet_clicked(_nation: String):
	_open_admiralty()


func _on_map_sea_link_clicked(_link_a: String, _link_b: String):
	_open_admiralty()


func _open_admiralty():
	"""Open THE ADMIRALTY (Strategic Ledger, book 7). The modal gate holds
	like every other screen hotkey; the region panel steps aside."""
	if top_bar == null or _is_modal_dialog_open():
		return
	if region_panel and region_panel.visible:
		region_panel.close_panel()
	if top_bar.has_method("open_ledger_to_tab"):
		top_bar.open_ledger_to_tab(6)


func _on_region_negotiate_requested(nation: String):
	"""[Negotiate with X] on a foreign province — close the panel, open the
	F1 wizard at that court."""
	if region_panel:
		region_panel.close_panel()
	_on_ledger_open_diplomacy_for(nation)


func _on_war_card_clicked(nation: String, status: String, war_instance_id: String = ""):
	"""N4h: Handle war card click — open detail popup."""
	if war_detail_popup == null:
		return
	if status == "armistice":
		var war_data = _find_war_data(nation, war_instance_id)
		if war_data != null:
			war_detail_popup.show_armistice(war_data)
	else:
		var war_data = _find_war_data(nation, war_instance_id)
		if war_data != null:
			war_detail_popup.show_war(war_data, _cached_coalition_data)


func _on_coalition_header_clicked():
	"""N4h: Handle coalition header click — open coalition detail."""
	if war_detail_popup == null or _cached_coalition_data == null:
		return
	war_detail_popup.show_coalition(_cached_coalition_data, _cached_wars)


func _on_war_negotiate_clicked(nation: String):
	"""N4h: Handle [Negotiate Peace] / [Diplomatic Options] — open wizard for nation."""
	if diplomacy_wizard:
		diplomacy_wizard.open_for_nation(nation)


func _on_war_target_clicked(nation: String):
	"""N4h: Handle [Target X] — open wizard for that nation."""
	if diplomacy_wizard:
		diplomacy_wizard.open_for_nation(nation)


func _is_war_archived_in_cache(war_id: String) -> bool:
	"""SC-5R-2: return true when the cached war list shows the war as
	ended / archived. _cached_wars only carries active wars, so a war_id
	that does NOT appear in any active row AND that we have seen before
	is treated as archived. An unknown war_id is treated as active
	(conservative — the backend will still validate)."""
	if war_id == "":
		return false
	for w in _cached_wars:
		if str(w.get("war_instance_id", w.get("war_id", ""))) == war_id:
			return false
	# War isn't in cached active wars. Check if it was previously in a
	# notification / treaty rail; otherwise default to active so live
	# wars without a war_instance_id still reach the backend.
	return bool(_seen_war_ids.get(war_id, false))


func _on_war_ended_notification(message: String):
	"""Fix 10: Display feedback when war ends while detail popup is open."""
	add_output("[color=#" + Utils.COLOR_INFO + "]" + message + "[/color]")


func _find_war_data(nation: String, war_instance_id: String = ""):
	"""Find war data for a specific nation from cached active_wars."""
	if war_instance_id != "":
		for w in _cached_wars:
			if str(w.get("war_instance_id", "")) == war_instance_id and str(w.get("opponent", "")) == nation:
				return w
	for w in _cached_wars:
		if str(w.get("opponent", "")) == nation:
			return w
	return null


func _process_active_wars(response: Dictionary):
	"""N4i: Parse active_wars from response and update HUD + detail popup.
	ALWAYS refreshes panel visibility — even when response lacks active_wars.
	This ensures the panel re-appears after modal popups close."""
	# Row IC 4b: what France has learned of the enemy, kept and handed on. The
	# server sends the key only while something is known, so a full reply (it
	# carries active_wars) WITHOUT it means nothing is known any more — a peace
	# put the knowledge away — and the windows are cleared.
	var learned_payload = response.get("learned", null)
	if not (learned_payload is Dictionary) and response.has("active_wars"):
		learned_payload = {}
	if learned_payload is Dictionary:
		_learned_payload = learned_payload
		if region_panel and region_panel.has_method("set_learned"):
			region_panel.set_learned(_learned_payload)
		if war_detail_popup and war_detail_popup.has_method("set_learned"):
			war_detail_popup.set_learned(_learned_payload)
	var active_wars_data = response.get("active_wars", null)
	if active_wars_data != null and active_wars_data is Dictionary:
		if war_status_panel:
			war_status_panel.update_wars(active_wars_data)

		_cached_wars = active_wars_data.get("wars", [])
		for w in _cached_wars:
			var cached_war_id = str(w.get("war_instance_id", w.get("war_id", "")))
			if cached_war_id != "":
				_seen_war_ids[cached_war_id] = true
		_cached_coalition_data = active_wars_data.get("coalition", null)
		_has_active_wars = not _cached_wars.is_empty()

		# ── Music & Sound Core: the war drives the score ──
		# A war France hadn't seen → La Marseillaise (one-shot lane over the
		# rotation; at the 1805 boot this IS the opening anthem). A war
		# concluded → the fanfare. Mood follows the live war count.
		var current_war_ids := {}
		for w in _cached_wars:
			var wid := str(w.get("war_instance_id", w.get("war_id", "")))
			if wid != "":
				current_war_ids[wid] = true
		var any_new_war := false
		var first_fill: bool = _audio_seen_war_ids.is_empty()
		var announced := false
		var worst_score: int = 0
		var scores_seen := false
		var live_scores := {}
		for w in _cached_wars:
			var wid2 := str(w.get("war_instance_id", w.get("war_id", "")))
			var score_raw = w.get("war_score")
			var score: int = int(score_raw) if score_raw != null else 0
			if wid2 != "":
				live_scores[wid2] = score
			if not scores_seen or score < worst_score:
				worst_score = score
				scores_seen = true
			if wid2 != "" and not _audio_seen_war_ids.has(wid2):
				any_new_war = true
				if not first_fill and not announced:
					# Session UI-5: a NEW war after the opener names its court
					# (France the attacker plays her own anthem).
					announced = true
					AudioManager.announce_war(str(w.get("opponent", "")), str(w.get("france_side", "")) == "attackers")
		var any_war_ended := false
		var thanksgiving := false
		for wid in _audio_seen_war_ids:
			if not current_war_ids.has(wid):
				any_war_ended = true
				# the Te Deum: a war won well (standing.py TE_DEUM_SCORE = 25)
				if int(_war_last_scores.get(wid, 0)) >= 25:
					thanksgiving = true
		if any_new_war and first_fill:
			AudioManager.play_music_once("marseillaise")
		elif any_war_ended and not any_new_war:
			AudioManager.play("fanfare")
			if thanksgiving:
				AudioManager.play("bells_peal")
		_audio_seen_war_ids = current_war_ids
		_war_last_scores = live_scores
		AudioManager.set_war_mood(_has_active_wars)
		AudioManager.set_war_pressure(worst_score if _has_active_wars else 0)

		# Refresh detail popup if open (in-place update, don't close)
		if war_detail_popup and war_detail_popup.visible:
			war_detail_popup.refresh_if_open(active_wars_data)

	# Always refresh visibility — critical for re-showing after popup dismiss
	_update_war_panel_visibility()


func _on_pause_save_requested():
	"""Handle Save Game from pause menu."""
	add_output("[color=#" + Utils.COLOR_INFO + "]Saving game...[/color]")
	api_client.save_game("quicksave", _on_pause_save_result)

func _on_pause_save_result(response):
	"""Handle save result from pause menu."""
	if response.success:
		AudioManager.play("confirm")
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]Game saved successfully.[/color]")
	else:
		AudioManager.play("error")
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + _failure_line(response, "Save failed") + "[/color]")
	add_output("")

func _on_tutorial_open_cabinet(nation: String) -> void:
	"""POSITION 7 (Sept 23, 2026): the tutor card's Cabinet chip opens the
	REAL diplomacy wizard on the court it names — the same door F1 opens
	(`_open_diplomacy_wizard`, same guards). Typed diplomatic verbs are
	redirected to this door by ruling G1, so a chip that filled one would
	teach a dead route. The card still sends nothing."""
	if nation.is_empty() or not diplomacy_wizard:
		return
	if _is_modal_dialog_open():
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	diplomacy_wizard.open_for_nation(nation)

func _on_tutorial_open_ledger(tab: int) -> void:
	"""SR-5r RF-4c: the laws card's door opens the REAL Strategic Ledger on
	the book it names (THE LAWS = 7) — the same door T then 8 opens, same
	modal guard. The card still sends nothing."""
	if _is_modal_dialog_open():
		return
	if top_bar and top_bar.has_method("open_ledger_to_tab"):
		top_bar.open_ledger_to_tab(tab)


func _ui5_build_overlays() -> void:
	"""The Help & Keys book and the save dialog (both CanvasLayers of their own)."""
	codex = CodexView.new()
	add_child(codex)
	codex.closed.connect(_on_codex_closed)
	save_dialog = SaveDialog.new()
	add_child(save_dialog)
	save_dialog.saved.connect(_on_save_dialog_saved)
	save_dialog.closed.connect(_on_save_dialog_closed)
	# Session UI-6: UI-5's focus-driven compact fold (the line's focus and keys
	# folded and unfolded the window under the player's hand) is retired — the
	# compact view's slim bar keeps one form, its log an explicit drawer
	# (`_ui5_log_open`, the SESSION UI-6 block at the file's end).


func _ui5_toggle_codex() -> void:
	if codex == null:
		return
	if codex.is_open():
		codex.close()
		return
	if _is_modal_dialog_open():
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	if command_input.has_focus():
		command_input.release_focus()
	codex.open("keys")
	_update_war_panel_visibility()


func _on_codex_closed() -> void:
	_update_war_panel_visibility()


func _on_pause_help_requested() -> void:
	if codex == null:
		return
	if command_input.has_focus():
		command_input.release_focus()
	codex.open("keys")
	_update_war_panel_visibility()


# ── the map-mode chip ───────────────────────────────────────────────────────

func _ui5_map_mode_name(mode: String) -> String:
	return str(UI5_MAP_MODE_NAMES.get(mode, mode.capitalize()))


func _ui5_current_map_mode() -> String:
	if map_area != null:
		var m = map_area.get("_map_fill_mode")
		if m != null:
			return str(m)
	return "blended"


func _ui5_refresh_map_mode_chip(mode: String) -> void:
	if _map_mode_chip != null and is_instance_valid(_map_mode_chip):
		_map_mode_chip.text = _ui5_map_mode_name(mode) + " ▾"
		_queue_fit_map_controls()


# ── saves: the dialog, F5, F9 ───────────────────────────────────────────────

func _ui5_open_save_dialog() -> void:
	if save_dialog == null:
		return
	if command_input.has_focus():
		command_input.release_focus()
	var label: String = _ui5_calendar_label if _ui5_calendar_label != "" else ("Turn %d" % current_turn)
	var nation := Utils.display_nation_name(str(_last_game_state.get("player_nation", "France")))
	# " - ", not " · ": the backend writes a "·" as "_" in the file's name, and a
	# default whose slug is stable finds its own slot (the overwrite confirm).
	save_dialog.open(label + " - " + nation)
	_update_war_panel_visibility()


func _on_pause_save_dialog_requested() -> void:
	_ui5_leave_pending = ""
	_ui5_open_save_dialog()


func _on_pause_save_and_leave_requested(to_menu: bool) -> void:
	_ui5_leave_pending = "menu" if to_menu else "quit"
	_ui5_saved_for_leave = false
	_ui5_open_save_dialog()


func _on_save_dialog_saved(_save_name: String, _calendar_label: String) -> void:
	_ui5_saved_for_leave = true


func _on_save_dialog_closed() -> void:
	_update_war_panel_visibility()
	# `closed` comes before `saved` on the same call: decide a frame later.
	_ui5_resolve_leave.call_deferred()


func _ui5_resolve_leave() -> void:
	var pending := _ui5_leave_pending
	_ui5_leave_pending = ""
	if pending == "" or not _ui5_saved_for_leave:
		return   # closed without a save: the leave is cancelled
	_ui5_saved_for_leave = false
	if pending == "menu":
		_on_pause_main_menu_requested()
	else:
		get_tree().quit()


func _ui5_quicksave() -> void:
	if not _input_open or _campaign_over or api_client == null:
		return
	if _busy_chip != null:
		_busy_chip.show_busy("save")
		_ui5_place_busy_chip()
		_ui5_place_busy_chip.call_deferred()
	api_client.save_game("quicksave", _on_quicksave_result)


func _on_quicksave_result(response) -> void:
	if _busy_chip != null:
		_busy_chip.hide_busy()
	if response is Dictionary and response.get("success", false):
		AudioManager.play("confirm")
		ToastLayer.say("Saved · " + (_ui5_calendar_label if _ui5_calendar_label != "" else "Quicksave"), "letter")
	else:
		AudioManager.play("error")
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + _failure_line(response, "Save failed") + "[/color]")
		add_output("")


func _ui5_quickload() -> void:
	if not _input_open or api_client == null or load_dialog == null:
		return
	_ui5_quickload_pending = true
	api_client.list_saves(_on_quickload_listed)


func _on_quickload_listed(response) -> void:
	if not _ui5_quickload_pending:
		return
	_ui5_quickload_pending = false
	var saves = response.get("saves") if response is Dictionary else null
	if not (saves is Array):
		add_output("[color=#" + Utils.COLOR_ERROR + "]Failed to list saves.[/color]")
		return
	var found := ""
	for save_data in saves:
		if save_data is Dictionary and str(save_data.get("filename", "")).to_lower() == "quicksave.json":
			found = str(save_data.get("filename", ""))
	if found == "":
		ToastLayer.say("No quicksave yet — press " + Keys.key_name("quicksave") + " to make one", "letter")
		AudioManager.play("error")
		return
	var damaged = response.get("damaged", [])
	load_dialog.show_saves(saves, damaged if damaged is Array else [])
	load_dialog._on_row_picked(found, "Quicksave")


func _on_first_open_reset_requested() -> void:
	if api_client == null:
		return
	if api_client.has_method("reset_first_open_acks"):
		api_client.reset_first_open_acks()
	api_client.first_open_reset(_on_first_open_reset_result)


func _on_first_open_reset_result(response) -> void:
	if response is Dictionary and response.get("success", true) != false:
		ToastLayer.say("First-open notes will show again", "intel")
	else:
		AudioManager.play("error")


func _on_show_on_map_requested(region: String) -> void:
	"""A notice's "Show on map": the camera goes there (a covering screen steps aside)."""
	if map_area == null or not map_area.has_method("focus_on_region") or region == "":
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	map_area.focus_on_region(region)
	AudioManager.play("select")


func _on_focus_region_requested(region: String) -> void:
	"""The enemy-phase line's pin: the dialog has dismissed; the pan follows (an
	unknown place, a conquest's "territory", is ignored by the map)."""
	_on_show_on_map_requested.call_deferred(region)


func _ui6_toggle_log() -> void:
	if _ui5_log_open:
		_ui5_close_log()
	else:
		_ui5_open_log()


func _ui6_press_outside_folds_the_log(event: InputEvent) -> void:
	"""A left press outside the bar (and its open log) folds the log. Never
	consumed: the map, a panel or a button beneath still takes the press."""
	if not _ui5_log_open or not (event is InputEventMouseButton):
		return
	var mb := event as InputEventMouseButton
	if not mb.pressed or mb.button_index != MOUSE_BUTTON_LEFT:
		return
	if _more_button != null and _more_button.get_popup().visible:
		return
	var desk := _hud_desk_rect()
	if desk.size.x > 0.0 and desk.has_point(mb.position):
		return
	_ui5_close_log()


func _ui6_fill_more_menu() -> void:
	"""⋯'s entries, read fresh as it opens (the Cabinet's face, the map's
	view, the log's state)."""
	if _more_button == null:
		return
	var menu := _more_button.get_popup()
	menu.clear()
	var cabinet_face: String = str(diplomacy_button.text) if diplomacy_button != null else CABINET_FACE_SHORT
	menu.add_item(cabinet_face + "  (F1)", MORE_CABINET)
	if diplomacy_button != null:
		var at := menu.get_item_index(MORE_CABINET)
		menu.set_item_tooltip(at, str(diplomacy_button.tooltip_text))
		menu.set_item_disabled(at, bool(diplomacy_button.disabled))
	menu.add_separator()
	menu.add_item("Larger interface  (Ctrl+=)", MORE_SCALE_UP)
	menu.add_item("Smaller interface  (Ctrl+−)", MORE_SCALE_DOWN)
	menu.add_item("Map view: " + _ui5_map_mode_name(_ui5_current_map_mode())
		+ "  (" + Keys.key_name("map_mode") + ")", MORE_MAP_MODE)
	menu.add_separator()
	menu.add_item("Every command", MORE_HELP)
	menu.add_item("Fold the log" if _ui5_log_open else "Open the log", MORE_LOG)
	menu.add_item("Minimise the window  (Alt+`)", MORE_MINIMISE)


func _ui6_on_more_menu_hidden() -> void:
	"""The menu shut: the line takes the keys back (CC-X10's re-arm)."""
	if command_input != null and command_input.editable and command_input.has_focus():
		_resume_editing()


func _ui6_on_rail_moved() -> void:
	"""The notice rail moved, folded or came and went: the war chip under it
	re-fits and the map's labels re-read what they dodge."""
	_queue_fit_map_controls()
	_fun4_queue_fit_strip()   # FUN4-58: the strip of what is coming steps around it
	if war_status_panel != null and war_status_panel.visible \
			and war_status_panel.has_method("_fit_panel_to_content"):
		war_status_panel.call_deferred("_fit_panel_to_content")


# ── an order sent from behind a screen (decision 15) ────────────────────────

func _ui6_toast_reply(response) -> void:
	"""Decision 15's one new act: an order sent from behind a covering screen
	(the Generals' order bar) says its answer in a toast — the log stands
	hidden under the screen. The reply's first line as the log prints it, a
	refusal under the warning glyph. Never a locked reason: those are hovers."""
	if not (response is Dictionary) or not _is_screen_open():
		return
	var first := ""
	for line in Utils.bb_plain(str((response as Dictionary).get("message", ""))).split("\n"):
		var t := str(line).strip_edges()
		if t != "":
			first = t
			break
	if first == "":
		return
	if first.length() > TOAST_REPLY_MAX:
		first = first.substr(0, TOAST_REPLY_MAX - 1).strip_edges() + "…"
	var took: bool = bool((response as Dictionary).get("success", false))
	ToastLayer.say(first, "command" if took else "threat")


# ── the war detail covers the rail ──────────────────────────────────────────

func _ui6_refresh_rail_suspension() -> void:
	"""The war detail opened or shut: the notice rail stands aside for it as
	for any covering surface — `_update_war_panel_visibility`'s own rule (a
	modal, a covering screen, the hidden HUD) — and comes back as it shuts."""
	if notification_bar and notification_bar.has_method("set_suspended"):
		notification_bar.set_suspended(_is_modal_dialog_open() or _is_screen_open() or _hud_hidden)
