extends "res://scripts/main_screens.gd"

# =============================================================================
# main.gd — the scene's script: the engine's callbacks and the handlers that call one another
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

# =============================================================================
# PROJECT SOVEREIGN - Main UI Controller
# =============================================================================
# Handles command input, output display, and status updates
# Color scheme: Dark blue background, gold accents, cream text
# =============================================================================

func _ready():
	# Music & Sound Core: install the audio singleton once the tree settles
	# (deferred — root is busy instantiating the main scene right now).
	AudioManager.boot.call_deferred()
	# PC-F47 (S15 head): hover text wraps to the window (once per run; the
	# menu has installed it already — main.tscn alone, from the editor, here).
	Utils.wrap_tooltips(get_tree())

	# Create API client
	api_client = load("res://scripts/api_client.gd").new()
	add_child(api_client)
	api_client.add_to_group("api_client")   # Session UI-5: the save dialog finds it by group
	command_history = UiSettings.get_command_history()   # Session UI-5: persisted history
	# GE-2: every 200-OK body, BEFORE its handler — the one seam that sees the
	# ratify road and the mailbox roads as well as the command family, so an
	# ending stamped on any of them is stashed for the handler's own tail.
	if api_client.has_signal("response_received"):
		api_client.response_received.connect(_stash_ending)

	# ── Dialog Manager (R16) — centralized dialog instantiation ──
	dialog_manager = DialogManager.new()
	add_child(dialog_manager)

	# Modal dialogs (layers 101-118, set in .tscn files)
	objection_dialog = dialog_manager.register("objection", "res://scenes/objection_dialog.tscn")
	if objection_dialog:
		objection_dialog.choice_made.connect(_on_objection_choice_made)

	redemption_dialog = dialog_manager.register("redemption", "res://scenes/redemption_dialog.tscn")
	if redemption_dialog:
		redemption_dialog.choice_made.connect(_on_redemption_choice_made)

	enemy_phase_dialog = dialog_manager.register("enemy_phase", "res://scenes/enemy_phase_dialog.tscn")
	if enemy_phase_dialog:
		enemy_phase_dialog.dismissed.connect(_on_enemy_phase_dismissed)
		# BD: "⚔ View the field" links inside the enemy-phase dialog open the
		# tableau OVER it (layer 121 > 118) without disturbing its input hold.
		enemy_phase_dialog.view_field_requested.connect(_on_view_field_requested)
		if enemy_phase_dialog.has_signal("focus_region_requested"):
			enemy_phase_dialog.focus_region_requested.connect(_on_focus_region_requested)
		if enemy_phase_dialog.has_signal("dispatch_requested"):
			enemy_phase_dialog.dispatch_requested.connect(_on_report_dispatch_requested)

	# BD: the Battle Diorama. Dismissal continues the control-return chain
	# exactly like the Proclamation (stash → raise when control returns).
	# Row FUN, FUN-B1: the window is the table with the field laid over it
	# (`battle_field_host.gd` — the table's own script, extended); a payload
	# that carries no field plays the table as before.
	battle_diorama = dialog_manager.register("battle_diorama", "res://scenes/battle_field.tscn")
	if battle_diorama:
		battle_diorama.dismissed.connect(_on_battle_diorama_dismissed)
		battle_diorama.word_given.connect(_on_battle_word_given)   # row BA, BA-3: the day's chips
		if battle_diorama.has_signal("hand_given"):
			battle_diorama.hand_given.connect(_on_battle_hand_given)   # row FUN, FUN-B2: the card and the stops
	# BD: the terminal's own "⚔ View the field" replay link.
	output_display.meta_clicked.connect(_on_output_meta_clicked)
	# PC15-18 (NV-P1 family census): the July-25 R4 fix set
	# scroll_active=false on OutputDisplay, but a MOUSE_FILTER_STOP
	# RichTextLabel still consumes the wheel before its ScrollContainer —
	# the ledger (NV-6) and the enemy-phase dialog both proved
	# scroll_active alone insufficient. PASS keeps the ⚔ replay links
	# working and lets OutputScroll actually scroll the scrollback.
	output_display.mouse_filter = Control.MOUSE_FILTER_PASS

	glorious_charge_dialog = dialog_manager.register("glorious_charge", "res://scenes/glorious_charge_dialog.tscn")
	if glorious_charge_dialog:
		glorious_charge_dialog.choice_made.connect(_on_glorious_charge_choice_made)

	capture_choice_dialog = dialog_manager.register("capture_choice", "res://scenes/capture_choice_dialog.tscn")
	if capture_choice_dialog:
		capture_choice_dialog.choice_made.connect(_on_capture_choice_made)

	# ES-7 second pass (§0.6.8 item 6): the Marshal's Reward dialog (layer 109)
	reward_dialog = dialog_manager.register("reward_dialog", "res://scenes/reward_dialog.tscn")
	if reward_dialog:
		reward_dialog.reward_command.connect(_on_reward_command)

	# Jealousy v3.2 (spec §0.2-10): the marshal-petition channel (layer 114) —
	# jealousy confrontations, rivalry events, Fontainebleau, war-weary counsel.
	marshal_petition_dialog = dialog_manager.register("marshal_petition", "res://scenes/marshal_petition_dialog.tscn")
	if marshal_petition_dialog:
		marshal_petition_dialog.petition_choice.connect(_on_marshal_petition_choice)
		# CA9 row 3 / A1: "Later" hands control back. Without this the
		# deferral affordance left input disabled for the rest of the
		# session — the same trap `dismissed` exists to close for the
		# Proclamation, whose route is the neighbouring entry in
		# `_post_hud_response_routes`.
		marshal_petition_dialog.petition_deferred.connect(
			_on_marshal_petition_deferred)

	# NA-6b (spec §11.8 stage 2): The Proclamation. Choice-less, so there is
	# no backend response to send — but `dismissed` MUST still be connected:
	# the card is shown from a control-returning seam that deliberately does
	# not re-enable input, and this handler is what hands it back.
	proclamation_popup = dialog_manager.register("proclamation", "res://scenes/proclamation_popup.tscn")
	if proclamation_popup:
		proclamation_popup.dismissed.connect(_on_proclamation_dismissed)

	# GE-2 (ENDGAME_PLAN §4): the end screen — the Fall, the Humbled Peace,
	# the Verdict of History, the Imperial Peace (layer 122). Stashed on
	# arrival, raised at control return; its signals own input from there:
	# Continue resumes the tail, the Fall's two roads leave the campaign.
	campaign_end = dialog_manager.register("campaign_end", "res://scenes/campaign_end.tscn")
	if campaign_end:
		campaign_end.continued.connect(_on_campaign_end_continued)
		campaign_end.load_requested.connect(_on_campaign_end_load_requested)
		campaign_end.main_menu_requested.connect(_on_campaign_end_main_menu_requested)

	load_dialog = dialog_manager.register("load", "res://scenes/load_dialog.tscn")
	if load_dialog:
		load_dialog.save_selected.connect(_on_load_save_selected)
		load_dialog.load_cancelled.connect(_on_load_cancelled)

	# LV-D3 (row EP F3): registered, never raised at turn start any more — the
	# recap lives in the terminal block and the dispatch's MARSHAL STATUS.
	strategic_report_popup = dialog_manager.register("strategic_report", "res://scenes/strategic_report_popup.tscn")
	if strategic_report_popup:
		strategic_report_popup.dismissed.connect(_on_strategic_report_dismissed)

	interrupt_popup = dialog_manager.register("interrupt", "res://scenes/interrupt_popup.tscn")
	if interrupt_popup:
		interrupt_popup.choice_made.connect(_on_interrupt_choice_made)

	clarification_popup = dialog_manager.register("clarification", "res://scenes/clarification_popup.tscn")
	if clarification_popup:
		clarification_popup.clarification_choice.connect(_on_clarification_choice_made)
		clarification_popup.clarification_command.connect(_on_clarification_command)
		clarification_popup.cancelled.connect(_on_clarification_cancelled)

	# Diplomatic popups
	incoming_proposal_popup = dialog_manager.register("incoming_proposal", "res://scenes/incoming_proposal_popup.tscn")
	if incoming_proposal_popup:
		incoming_proposal_popup.choice_made.connect(_on_incoming_proposal_choice)
		if incoming_proposal_popup.has_signal("first_open_seen"):
			incoming_proposal_popup.first_open_seen.connect(_on_first_open_seen)

	proposal_confirm_popup = dialog_manager.register("proposal_confirm", "res://scenes/proposal_confirm_popup.tscn")
	if proposal_confirm_popup:
		proposal_confirm_popup.choice_made.connect(_on_proposal_confirm_choice)
		if proposal_confirm_popup.has_signal("first_open_seen"):
			proposal_confirm_popup.first_open_seen.connect(_on_first_open_seen)

	talleyrand_objection_popup = dialog_manager.register("talleyrand_objection", "res://scenes/talleyrand_objection_popup.tscn")
	if talleyrand_objection_popup:
		talleyrand_objection_popup.choice_made.connect(_on_talleyrand_objection_choice)

	sabotage_discovery_popup = dialog_manager.register("sabotage_discovery", "res://scenes/sabotage_discovery_popup.tscn")
	if sabotage_discovery_popup:
		sabotage_discovery_popup.choice_made.connect(_on_sabotage_discovery_choice)

	# PL-23: talleyrand_redemption_popup registration removed

	vassal_rebellion_popup = dialog_manager.register("vassal_rebellion", "res://scenes/vassal_rebellion_popup.tscn")
	if vassal_rebellion_popup:
		vassal_rebellion_popup.choice_made.connect(_on_vassal_rebellion_choice)

	commitment_paradox_popup = dialog_manager.register("commitment_paradox", "res://scenes/commitment_paradox_popup.tscn")
	if commitment_paradox_popup:
		commitment_paradox_popup.choice_made.connect(_on_commitment_paradox_choice)

	# CC-3 "Select, click, Enter": a map gesture's confirm card (layer 123),
	# and any OTHER modal shown lets the map's selection go.
	order_card = dialog_manager.register("order_card", "res://scenes/order_confirm_card.tscn")
	if order_card:
		order_card.send_requested.connect(_on_order_card_send)
		order_card.line_requested.connect(_on_order_card_line)
		order_card.cancelled.connect(_on_order_card_cancel)
		# CC-5 "The war table": the same card for an arrow and for a group.
		order_card.standing_cancel_requested.connect(_on_standing_cancel_requested)
		order_card.standing_change_requested.connect(_on_standing_change_requested)
		order_card.directive_give_requested.connect(_send_directive)   # row IC: the list's Give, ONE request
		order_card.directive_offer_requested.connect(_on_directive_offer)   # Session 3b: the list's one offer
		order_card.bring_requested.connect(_on_order_card_bring)   # row BA, BA-2
		order_card.take_requested.connect(_on_order_card_take)     # row PW
		if order_card.has_signal("diplomacy_requested"):
			order_card.diplomacy_requested.connect(_on_order_card_diplomacy)   # row FUN, FUN-1
		if order_card.has_signal("peace_requested"):
			order_card.peace_requested.connect(_on_order_card_peace)   # row FUN, FUN-2
	dialog_manager.modal_shown.connect(_on_modal_shown)

	_configure_response_routes()

	# Diplomacy wizard
	diplomacy_wizard = dialog_manager.register("diplomacy_wizard", "res://scenes/diplomacy_wizard.tscn")
	if diplomacy_wizard and diplomacy_wizard.has_signal("structured_command_selected"):
		diplomacy_wizard.structured_command_selected.connect(_on_wizard_structured_command_selected)
	if diplomacy_wizard:
		diplomacy_wizard.command_selected.connect(_on_wizard_command_selected)
		if diplomacy_wizard.has_signal("first_open_seen"):
			diplomacy_wizard.first_open_seen.connect(_on_first_open_seen)
		if diplomacy_wizard.has_signal("open_envoys_requested"):
			diplomacy_wizard.open_envoys_requested.connect(_on_wizard_open_envoys_requested)
		# GE-3: the Congress row's "View the table" — the ledger's CONGRESS tab.
		if diplomacy_wizard.has_signal("open_congress_requested"):
			diplomacy_wizard.open_congress_requested.connect(_on_wizard_open_congress_requested)

	# War Status Panel (N4: HUD Layer 25 + Detail Layer 30) — not modal
	war_status_panel = dialog_manager.register("war_status_panel", "res://scenes/war_status_panel.tscn", false)
	if war_status_panel:
		war_status_panel.card_clicked.connect(_on_war_card_clicked)
		war_status_panel.coalition_header_clicked.connect(_on_coalition_header_clicked)
		# Row PW: a war card's own "Make peace" button.
		if war_status_panel.has_signal("peace_clicked"):
			war_status_panel.peace_clicked.connect(_on_war_card_peace)
		# Session UI-4: the war list never stands on the command window.
		if "avoid_control" in war_status_panel:
			war_status_panel.avoid_control = bottom_left_ui

	# UI-6: Region Action Panel — non-modal like the war HUD
	region_panel = dialog_manager.register("region_panel", "res://scenes/region_panel.tscn", false)
	if region_panel:
		region_panel.region_command.connect(_on_region_panel_command)
		if region_panel.has_signal("quotes_requested"):
			region_panel.quotes_requested.connect(_fetch_march_quotes)   # CC-2
		region_panel.negotiate_requested.connect(_on_region_negotiate_requested)
		# Row FUN, FUN-2: the panel's "Offer <court> peace now" (the card's road).
		if region_panel.has_signal("peace_requested"):
			region_panel.peace_requested.connect(_on_region_peace_requested)
		# NUI: THE SEA block's chip opens the ledger's naval book.
		if region_panel.has_signal("admiralty_requested"):
			region_panel.admiralty_requested.connect(_open_admiralty)
		# UX pass July 16: the panel clamps its height above the terminal's
		# live top edge, and closing it clears the map's selected-province glow.
		region_panel.avoid_control = bottom_left_ui
		region_panel.closed.connect(_on_region_panel_closed)
		# Session UI-6: a marshal's name in FORCES PRESENT selects him (the
		# panel shuts — the selection card takes its place); on a very wide
		# screen the panel docks in the right column under the war list.
		if region_panel.has_signal("marshal_select_requested"):
			region_panel.marshal_select_requested.connect(_on_panel_marshal_select)
		if "avoid_above" in region_panel and war_status_panel != null \
				and war_status_panel.get("panel_container") is Control:
			region_panel.avoid_above = war_status_panel.panel_container

	# POSITION 7: the School of War tutor card — non-modal like the war HUD.
	# modal=false is LOAD-BEARING: a modal registration would block ESC/pause,
	# hide the war HUD + region panel, and block every screen hotkey.
	tutorial_overlay = dialog_manager.register("tutorial_overlay", "res://scenes/tutorial_overlay.tscn", false)
	if tutorial_overlay:
		tutorial_overlay.suggest_command.connect(_on_tutorial_suggest_command)
		tutorial_overlay.open_cabinet.connect(_on_tutorial_open_cabinet)
		tutorial_overlay.open_ledger.connect(_on_tutorial_open_ledger)
		tutorial_overlay.open_settlement.connect(_on_tutorial_open_settlement)

	war_detail_popup = dialog_manager.register("war_detail", "res://scenes/war_detail_popup.tscn")
	if war_detail_popup:
		# Session UI-6: the war detail covers the war room — the notice rail
		# (the top bar's layer 75) stood bright over its 0.85 backdrop (layer
		# 30); it steps aside while the detail is open, as for any modal.
		if war_detail_popup.has_signal("visibility_changed"):
			war_detail_popup.visibility_changed.connect(_ui6_refresh_rail_suspension)
		war_detail_popup.negotiate_clicked.connect(_on_war_negotiate_clicked)
		war_detail_popup.target_clicked.connect(_on_war_target_clicked)
		if war_detail_popup.has_signal("settlement_clicked"):
			war_detail_popup.settlement_clicked.connect(_on_war_settlement_clicked)
		if war_detail_popup.has_signal("request_terms_clicked"):
			war_detail_popup.request_terms_clicked.connect(_on_war_request_terms_clicked)
		war_detail_popup.war_ended.connect(_on_war_ended_notification)

	# Mailbox panel (Session 2 follow-up: browsable inbox, layer 119)
	mailbox_panel = dialog_manager.register("mailbox_panel", "res://scenes/mailbox_panel.tscn")
	if mailbox_panel:
		mailbox_panel.item_selected.connect(_on_mailbox_item_selected)
		mailbox_panel.row_action.connect(_on_mailbox_row_action)
		mailbox_panel.panel_closed.connect(_on_mailbox_panel_closed)
		# RE-C: the letter-book's footer opens the Dispatch on the Correspondence.
		if mailbox_panel.has_signal("correspondence_requested"):
			mailbox_panel.correspondence_requested.connect(_on_mailbox_correspondence_requested)

	# Pause menu (layer 120, always on top)
	pause_menu = dialog_manager.register("pause_menu", "res://scenes/pause_menu.tscn")
	# UXR-1b: the sizing card and the pause panel's two new asks.
	_build_scale_card()
	if pause_menu:
		if pause_menu.has_signal("size_card_requested"):
			pause_menu.size_card_requested.connect(open_scale_card)
		if pause_menu.has_signal("layout_reset"):
			pause_menu.layout_reset.connect(_on_layout_reset)
		if pause_menu.has_signal("text_size_changed"):
			pause_menu.text_size_changed.connect(_on_text_size_changed)
		if pause_menu.has_signal("hud_width_changed"):
			pause_menu.hud_width_changed.connect(func(_w): _refit_hud_band())
		# Session UI-3: the very wide screen's map view — re-derive the boot
		# view (fill the width / the whole sheet) and the map chips' state.
		if pause_menu.has_signal("wide_map_changed"):
			pause_menu.wide_map_changed.connect(_on_wide_map_changed)
	if pause_menu:
		pause_menu.save_requested.connect(_on_pause_save_requested)
		pause_menu.load_requested.connect(_on_pause_load_requested)
		pause_menu.new_game_requested.connect(_on_pause_new_game_requested)
		pause_menu.main_menu_requested.connect(_on_pause_main_menu_requested)
		# Session UI-5: the pause menu's new roads.
		pause_menu.save_dialog_requested.connect(_on_pause_save_dialog_requested)
		pause_menu.help_requested.connect(_on_pause_help_requested)
		pause_menu.tutorial_requested.connect(_on_pause_tutorial_requested)
		pause_menu.save_and_leave_requested.connect(_on_pause_save_and_leave_requested)
		pause_menu.first_open_reset_requested.connect(_on_first_open_reset_requested)
		pause_menu.closed.connect(_on_pause_menu_closed)
	_ui5_build_overlays()

	# ── Top Bar + Screens (special setup, not managed by DialogManager) ──
	var top_bar_scene = load("res://scenes/top_bar.tscn")
	if top_bar_scene:
		top_bar = top_bar_scene.instantiate()
		add_child(top_bar)
		top_bar.set_api_client(api_client)
		top_bar.screen_changed.connect(_on_screen_changed)
		# UXR-D1: its strip grows with Text size; the HUD under it refits.
		top_bar.bar_height_changed.connect(_on_bar_height_changed)
		# UXR-D4 (Pre-Deploy S12b): the Side Desk's dock took or gave back
		# its third — the HUD re-fits beside it.
		if top_bar.has_signal("dock_changed"):
			top_bar.dock_changed.connect(_on_dock_changed)
		top_bar.envoy_clicked.connect(_on_envoy_clicked)
		# NUI: the Admiralty chip opens the ledger's own naval book.
		if top_bar.has_signal("admiralty_clicked"):
			top_bar.admiralty_clicked.connect(_open_admiralty)
		if top_bar.has_signal("menu_clicked"):
			top_bar.menu_clicked.connect(_on_top_bar_menu_clicked)

	# Screens registered with top bar
	var _screen_configs = [
		["event_log", "res://scenes/campaign_log.tscn"],
		["dispatch", "res://scenes/dispatch_view.tscn"],
		["ledger", "res://scenes/strategic_ledger.tscn"],
		["generals", "res://scenes/marshal_management.tscn"],
		["diplomatic_ledger", "res://scenes/diplomatic_ledger.tscn"],
		["gazette", "res://scenes/gazette_view.tscn"],
	]
	for config in _screen_configs:
		var scene = load(config[1])
		if scene:
			var instance = scene.instantiate()
			add_child(instance)
			if top_bar:
				top_bar.register_screen(config[0], instance)
			# Keep campaign_log reference for direct access
			if config[0] == "event_log":
				campaign_log = instance
			elif config[0] == "dispatch":
				dispatch_view = instance
				if dispatch_view.has_signal("open_envoys_requested"):
					dispatch_view.open_envoys_requested.connect(_on_dispatch_open_envoys_requested)
				# UXR3-23 (S12): a TODAY chip fills the command line, never sends.
				if dispatch_view.has_signal("order_typed"):
					dispatch_view.order_typed.connect(_on_tutorial_suggest_command)
				# S14D-X3: the re-read screen's LAWS door opens the eighth book.
				if dispatch_view.has_signal("ledger_tab_requested"):
					dispatch_view.ledger_tab_requested.connect(_on_tutorial_open_ledger)
				# RE-C (RECURRING_EVENTS_SPEC.md §12b.1): the Correspondence's two
				# roads — the desk's "Read the letter ▸" takes the rail card's
				# (POST /mailbox/activate); a court chip the ledger's guarded one.
				if dispatch_view.has_signal("read_letter_requested"):
					dispatch_view.read_letter_requested.connect(_on_correspondence_read_letter)
				if dispatch_view.has_signal("open_diplomacy_for"):
					dispatch_view.open_diplomacy_for.connect(_on_ledger_open_diplomacy_for)
			elif config[0] == "generals":
				# ES-7 second pass (§0.6.8): the card's [Reward…] link
				if instance.has_signal("reward_requested"):
					instance.reward_requested.connect(_on_reward_requested)
				# Marshal Recruitment (Jealousy v3.2): the Commission view
				if instance.has_signal("commission_requested"):
					instance.commission_requested.connect(_on_commission_requested)
				# Row MC: the title in the Emperor's gift
				if instance.has_signal("title_requested"):
					instance.title_requested.connect(_on_title_requested)
				# UI-6: per-card order chips (Fortify/Drill) — typed commands
				if instance.has_signal("order_command"):
					instance.order_command.connect(_on_reward_command)
				# PC15-10 B1: the card's "Hear him" chip — the antechamber.
				if instance.has_signal("audience_requested"):
					instance.audience_requested.connect(_open_marshal_audience)
				# Session UI-6: "On the map" — the screen shuts, he is selected,
				# the camera goes to him.
				if instance.has_signal("locate_requested"):
					instance.locate_requested.connect(_on_generals_locate_requested)
			elif config[0] == "ledger":
				# NV-6: THE ADMIRALTY's order chips (posture, the Diversion)
				if instance.has_signal("naval_command"):
					instance.naval_command.connect(_on_naval_command)
				# CC-X15 (CC-5's sweep): the Orders tab's Cancel rides the
				# arrow card's one cancel road.
				if instance.has_signal("cancel_order_requested"):
					instance.cancel_order_requested.connect(_on_ledger_cancel_requested)
			elif config[0] == "diplomatic_ledger":
				# UI-6: Vassals-tab action chips + wizard handoff + assess verb
				if instance.has_signal("vassal_command"):
					instance.vassal_command.connect(_on_vassal_command)
				if instance.has_signal("open_diplomacy_for"):
					instance.open_diplomacy_for.connect(_on_ledger_open_diplomacy_for)
				if instance.has_signal("assess_requested"):
					instance.assess_requested.connect(_on_ledger_assess_requested)

	# Notification bar — reparented into top bar
	var notification_bar_scene = load("res://scenes/notification_bar.tscn")
	if notification_bar_scene:
		notification_bar = notification_bar_scene.instantiate()
		if top_bar and top_bar.notification_area:
			top_bar.notification_area.add_child(notification_bar)
		else:
			add_child(notification_bar)
		notification_bar.set_api_client(api_client)
		if notification_bar.has_signal("show_on_map_requested"):
			notification_bar.show_on_map_requested.connect(_on_show_on_map_requested)
		if notification_bar.has_signal("notification_review_requested"):
			notification_bar.notification_review_requested.connect(_on_notification_review_requested)
		# UX23-A: a rail row that carries an `action_command` settles the
		# matter where the player is standing. `_on_reward_command` is the
		# shared typed-command pipeline every button surface uses — the
		# in-flight latch, the terminal echo, the history entry and the
		# Generals refresh all come with it.
		if notification_bar.has_signal("notification_action_requested"):
			notification_bar.notification_action_requested.connect(_on_notification_action_requested)
		# UXR3-1 / 18: the mission row's Recall chip fills the command line.
		if notification_bar.has_signal("suggest_command"):
			notification_bar.suggest_command.connect(_on_tutorial_suggest_command)
		# UXR-2 (the anchors): the tutor card keeps clear of the notice rail
		# its lessons point at (beside it, or below it on a narrow screen).
		if tutorial_overlay != null and "avoid_rail" in tutorial_overlay:
			tutorial_overlay.avoid_rail = notification_bar.rail_panel
		# Session UI-6: the war list's chip stands under the rail's bell at the
		# compact view, and the map's labels dodge the rail — both re-read it
		# whenever it moves, folds or comes and goes.
		if war_status_panel != null and "avoid_rail" in war_status_panel:
			war_status_panel.avoid_rail = notification_bar.rail_panel
		if notification_bar.get("rail_panel") is Control:
			notification_bar.rail_panel.item_rect_changed.connect(_ui6_on_rail_moved)
			notification_bar.visibility_changed.connect(_ui6_on_rail_moved)
	# UXR-2 (the anchors): the war-detail popup docks beside the war HUD's
	# LIVE left edge (the HUD's width is a viewport fraction, or the player's).
	if war_detail_popup != null and war_status_panel != null and "dock_beside" in war_detail_popup:
		war_detail_popup.dock_beside = war_status_panel.panel_container
	# Session UI-4: ...and starts below the notice rail when the rail stands
	# over its columns (it hid the popup's close button at t20).
	if war_detail_popup != null and notification_bar != null and "avoid_rail" in war_detail_popup \
			and notification_bar.get("rail_panel") is Control:
		war_detail_popup.avoid_rail = notification_bar.rail_panel
	# UXR-D3: the map controls step aside for the war HUD as it grows.
	if war_status_panel != null and war_status_panel.get("panel_container") is Control:
		war_status_panel.panel_container.item_rect_changed.connect(_queue_fit_map_controls)
		war_status_panel.visibility_changed.connect(_queue_fit_map_controls)

	# FUN4-56 (the press of December 8, at 1600 x 900): the map draws BELOW
	# every panel set over it. Its screen-space layers — the names (z 50), the
	# corps' orders, the danger marks and the turn's marks (z 60) — sat above
	# the panels in this canvas (all z 0), so arrows, "pursues Mack" and
	# "Rhineland" drew across the desk card's lines (the names alone dodged:
	# `_push_map_label_avoid_rects`). Shifted as one, the map keeps its own
	# order; its tooltips stand above the panels (`map_renderer_base`:
	# MAP_TOOLTIP_Z). Input is by the tree's order, as before.
	if map_area != null:
		map_area.z_index = MAP_UNDER_THE_PANELS_Z
	# UI-6: map province click → Region Action Panel (the region_clicked
	# signal existed since the cutover but nothing listened in the game path)
	if map_area and map_area.has_signal("region_clicked"):
		map_area.region_clicked.connect(_on_map_region_clicked)
		# NUI: a fleet piece or a sea crossing on the map opens THE ADMIRALTY.
		if map_area.has_signal("fleet_clicked"):
			map_area.fleet_clicked.connect(_on_map_fleet_clicked)
		if map_area.has_signal("sea_link_clicked"):
			map_area.sea_link_clicked.connect(_on_map_sea_link_clicked)
		# Row FUN, FUN-4: a mark of the turn opens what it names.
		if map_area.has_signal("turn_mark_clicked"):
			map_area.turn_mark_clicked.connect(_on_turn_mark_clicked)
	# UX pass July 16: right-click / open-water click dismiss the panel.
	if map_area and map_area.has_signal("map_dismiss_requested"):
		map_area.map_dismiss_requested.connect(_on_map_dismiss_requested)
	# Session UI-6 (N3): a right-click on a province or a piece is an order
	# with a corps selected (its card), a selection on an empty line, else
	# the old dismiss (`_on_order_context_requested`).
	if map_area and map_area.has_signal("order_context_requested"):
		map_area.order_context_requested.connect(_on_order_context_requested)
	# FA-S13-1(b): the bare M key (map focused) reports the mode through the
	# SAME sentence the Alt+M route prints — the renderer has no terminal.
	if map_area and map_area.has_signal("map_mode_changed"):
		map_area.map_mode_changed.connect(_on_map_mode_changed)
	# SF7-X21: a modal covers the map — no hover, no tooltip beneath it (the
	# screens already turn `panning_enabled` off in `_on_screen_changed`).
	if map_area and "pointer_blocked_check" in map_area:
		map_area.pointer_blocked_check = _map_pointer_blocked
	# CC-3: the order gesture — which pieces may drag, and what the cursor and
	# a dragged piece say while a corps is selected.
	if map_area and "drag_allowed_check" in map_area:
		map_area.drag_allowed_check = _piece_may_drag
		if "own_piece_check" in map_area:
			map_area.own_piece_check = _own_field_marshal   # row FUN, FUN-1: ours, nothing else asked
		map_area.order_hover.connect(_on_map_order_hover)
		map_area.piece_drag_started.connect(_on_piece_drag_started)
		map_area.piece_dropped.connect(_on_piece_dropped)
		map_area.piece_drag_cancelled.connect(_on_piece_drag_cancelled)
	# CC-5: an arrow takes a click while the line is empty and nothing is on
	# the wire; the click opens its card.
	if map_area and "arrow_click_check" in map_area:
		map_area.arrow_click_check = _arrow_may_take_a_click
		map_area.order_arrow_clicked.connect(_on_order_arrow_clicked)
	# Row PW: a click on a stack's label ("Napoleon · 3 more") asks which corps.
	if map_area and map_area.has_signal("stack_clicked"):
		map_area.stack_pick_check = _stack_may_be_picked
		map_area.stack_clicked.connect(_on_stack_clicked)
	_order_dwell = Timer.new()
	_order_dwell.one_shot = true
	_order_dwell.timeout.connect(_on_order_dwell_timeout)
	add_child(_order_dwell)

	# Connect signals
	if not send_button.pressed.is_connected(_on_send_button_pressed):
		send_button.pressed.connect(_on_send_button_pressed)
	# UXR3-12 (Pre-Deploy S12): Execute is available only with an order on the
	# line. The line's own redraw reaches the refresh (a typed key, and a line
	# filled by code — a chip, the history, a relayed order — alike), so no
	# site that writes the line has to remember to call it.
	if not command_input.draw.is_connected(_refresh_send_button):
		command_input.draw.connect(_refresh_send_button)
	_refresh_send_button()

	if not command_input.text_submitted.is_connected(_on_command_submitted):
		command_input.text_submitted.connect(_on_command_submitted)
	# CC-X10: Godot 4.4's LineEdit leaves EDITING on Enter and keeps focus, so
	# the control-return `grab_focus()` was a no-op and the next order's keys
	# were dropped until the player clicked the line. A command line is
	# submitted constantly: it stays in editing mode.
	if "keep_editing_on_text_submit" in command_input:
		command_input.keep_editing_on_text_submit = true

	if not end_turn_button.pressed.is_connected(_on_end_turn_pressed):
		end_turn_button.pressed.connect(_on_end_turn_pressed)

	if not diplomacy_button.pressed.is_connected(_on_diplomacy_button_pressed):
		diplomacy_button.pressed.connect(_on_diplomacy_button_pressed)

	if not open_envoys_button.pressed.is_connected(_on_open_envoys_button_pressed):
		open_envoys_button.pressed.connect(_on_open_envoys_button_pressed)

	if not command_input.gui_input.is_connected(_on_command_input_gui_input):
		command_input.gui_input.connect(_on_command_input_gui_input)

	# S14E-21: the line's placeholder follows its focus — released, it says
	# how to get back ("Esc: menu · click to type"); regained, the default.
	if not command_input.focus_exited.is_connected(_refresh_command_placeholder):
		command_input.focus_exited.connect(_refresh_command_placeholder)
		command_input.focus_exited.connect(_pw3_drop_line_ideas)   # row PW part 3
	if not command_input.focus_entered.is_connected(_refresh_command_placeholder):
		command_input.focus_entered.connect(_refresh_command_placeholder)
	_refresh_command_placeholder()

	# CX-3: the completion row and its one signal. `text_changed` was
	# connected nowhere before this — a census of every .gd returned empty —
	# so the completer costs no existing behaviour.
	_install_suggestion_row()
	if not command_input.text_changed.is_connected(_on_command_text_changed):
		command_input.text_changed.connect(_on_command_text_changed)
	# Session UI-6: the desk's three forms — the marshal row, the bar's second
	# row and its ⋯ menu, the send glyph — built before the first relayout.
	_ui6_build_desk()
	# Row IC: THE PEACE, THE WAR, TO DECIDE at the desk's head, and the list
	# that stands above the line when End Turn stops.
	_ic_build_desk()

	# Minimize/Restore terminal panel
	if not minimize_button.pressed.is_connected(_minimize_terminal):
		minimize_button.pressed.connect(_minimize_terminal)
	if not restore_button.pressed.is_connected(_restore_terminal):
		restore_button.pressed.connect(_restore_terminal)

	# ── UI-2: expandable + scaling command window (DEF-13 fold) ──
	# UXR-1b: the stored body face and window mode (no-ops at their defaults;
	# the window never moves under a capture harness) — the menu applied them
	# at boot, and this covers a main.tscn booted on its own.
	Utils.apply_body_font()
	# UXR-D1: the stored Text size (a no-op at 100 %).
	Utils.apply_text_size()
	# UXR-D2: High contrast — the tokens, and every node re-toned as it enters.
	Utils.apply_contrast(get_tree())
	Utils.apply_window_settings(get_window())
	# Apply the saved global interface scale FIRST so the logical viewport is
	# settled before the terminal geometry is computed in logical coordinates.
	_apply_ui_scale(UiSettings.get_ui_scale(), false)
	_setup_scalable_terminal()
	_build_map_controls()
	_ui5_build_busy_chip()
	_build_order_strip()   # CC-3
	_ui6_build_selection_card()   # Session UI-6: the card in the strip's slot (and the 32:9 wing)
	# The pause-menu Settings slider drives the global scale through us (we own
	# the map compensation + persistence).
	if pause_menu and pause_menu.has_signal("ui_scale_changed"):
		pause_menu.ui_scale_changed.connect(_on_ui_scale_changed)
	if not resized.is_connected(_on_root_resized):
		resized.connect(_on_root_resized)
	# CX3-R4 (Score Finish Step 7 slice 8): the terminal is a PanelContainer
	# that clamps up to its combined minimum, and the completion row is one
	# more contributor to it — so the panel grew on the keystroke that opened
	# the list and shrank on the one that closed it, while the resize grip
	# stayed where it was and the map labels kept dodging the old rect. ONE
	# connection closes the class: any resize of the panel re-runs the
	# layout pass (both halves are deferred, so this cannot loop).
	if bottom_left_ui != null and not bottom_left_ui.resized.is_connected(_reposition_after_layout):
		bottom_left_ui.resized.connect(_reposition_after_layout)

	# Start disabled until connected
	set_input_enabled(false)
	if map_area:
		# Keep the placeholder renderer hidden until `/map_topology` arrives so
		# startup does not flash an empty connection layer before the rebuild.
		map_area.visible = false

	# Welcome message
	_show_welcome()

	# Test connection after brief delay
	await get_tree().create_timer(0.5).timeout
	test_connection()

func test_connection():
	"""Test if backend is running."""
	add_output("[color=#" + Utils.COLOR_INFO + "]Establishing connection to headquarters...[/color]")
	api_client.test_connection(_on_connection_test)

func _on_connection_test(response):
	"""Handle connection test response."""
	if response.success:
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]✓ Communications established![/color]")
		add_output("")

		# S14E-X146: the /test payload carries the projected net and the End
		# Turn gate's two lines like every response, and they are set HERE,
		# the way `_sync_response_hud` sets them (same order, same latches),
		# ahead of the first gold paint below: the boot header read "432"
		# with no "(-N next turn)" and the gate's lines were empty until the
		# first response. This handler cannot call the sync itself: the sync
		# ends in `_update_map_from_game_state`, which would run before the
		# topology bootstrap below has the adjacency the map needs.
		if response.get("gold_projected_net") != null:
			var _net := int(response.get("gold_projected_net"))
			if _net != gold_projected_net or not _has_gold_projected_net:
				_treasury_warned = false
			gold_projected_net = _net
			_has_gold_projected_net = true
		if response.has("end_turn_army_warning"):
			var _army_raw = response.get("end_turn_army_warning")
			var _army: String = "" if _army_raw == null else str(_army_raw)
			if _army != end_turn_army_warning:
				_army_warned = false
			end_turn_army_warning = _army
		if response.has("end_turn_peril_warning"):
			var _peril_raw = response.get("end_turn_peril_warning")
			var _peril: String = "" if _peril_raw == null else str(_peril_raw)
			if _peril != end_turn_peril_warning:
				_army_warned = false
			end_turn_peril_warning = _peril
		_take_pending_battle_days(response)

		# Update status from server
		if response.has("action_summary"):
			_update_status(response.action_summary)
		if response.has("gold"):
			gold = int(response.gold)
			_update_gold_display()
		if response.has("manpower_pools"):
			_apply_manpower(response.manpower_pools)

		# Update diplomatic top bar fields (Session 8B)
		_update_diplomatic_top_bar(response)

		# Row IC: the desk's three lines from the first frame (`/test` carries
		# the same `desk` every reply does); its first-open line waits for the
		# boot help below.
		_ic_take_desk(response, false)
		_ic_take_armies(response)   # row IC, directives: a loaded campaign's armies, from the first frame

		# N4i: Initialize war status HUD on game start
		_process_active_wars(response)

		# S14E-D18 / S14E-X155 (S14f p3): the notice rail from the first
		# frame - `/test` carries the same `notifications` every response
		# does, and this FIRST fill is SILENT (`update_notifications(rows,
		# true)` marks the ids seen without the desk bell): the rows standing
		# when a campaign opens are not news, so one chime per row at boot
		# would be noise. A row that arrives on a later response still rings.
		if notification_bar and response.has("notifications") and response.notifications is Array:
			notification_bar.update_notifications(response.notifications, true)

		# POSITION 7: plain entry / Return-to-the-War-Room — the /test payload
		# carries the full game_state, so the tutor card arms (or disarms)
		# from the world's own scenario_name here too.
		if tutorial_overlay:
			tutorial_overlay.on_world_swap(response)

		# Fetch static map topology (adjacencies) from backend — §3.2 replaces
		# the hardcoded REGION_CONNECTIONS that used to live in map.gd.
		_initial_topology_failed = false
		api_client.get_map_topology(_on_map_topology_received)

		# CX3-R3. The completer's grammar half was DEAD on the ordinary boot
		# path. `_remember_game_state` was called only inside the
		# `_initial_map_bootstrapped` TRUE arm below, and that flag is
		# measurably false from frame 3 through frame 60 on a fresh scene —
		# the topology request that flips it is issued four lines above — so
		# on "Return to the War Room" the else-arm stored `map_data` and threw
		# the board away. Measured: `Ney, ` offered NOTHING until the player
		# issued a real command, while the same probe on the Begin path
		# offered all five verbs. The data was on the wire the whole time:
		# `/test` serves the same fog-filtered builder `/command` does, and
		# this handler already reads five other things out of it.
		#
		# Sited at the HEAD of the block, covering both arms, so a later
		# change that makes the true arm reachable cannot re-open the gap.
		if response.has("game_state"):
			_remember_game_state(response.game_state)
			# GE-2: plain entry / Return to the War Room — the world's stamped
			# MARKED endings are history; a fallen backend's terminal ending
			# is fetched off the record and raised (a silent board is not a
			# road out of the Fall).
			_adopt_endings_on_world_swap(response)
			_stash_ending(response)

		# Update map with initial state
		if response.has("game_state") and response.game_state.has("map_data"):
			if DEBUG_VERBOSE:
				print("MAIN: Connection test - map_data found, awaiting topology bootstrap")
			if _initial_map_bootstrapped:
				_update_map_from_game_state(response.game_state)
			else:
				_pending_initial_map_data = response.game_state.map_data.duplicate(true)
				_pending_initial_naval_overlay = response.game_state.get("naval_overlay", {}).duplicate(true)
				_try_finalize_initial_map_bootstrap()
		elif DEBUG_VERBOSE:
			print("⚠️  MAIN: Connection test - NO map_data in response!")

		# Show instructions
		_boot_board = response.game_state if response.get("game_state") is Dictionary else {}   # FUN5-71
		_print_boot_help()
		_ic_say_first_line()   # row IC: the desk's once-per-campaign line, under the help
		# PB-4 (the release build): the war office's build stamp, for the
		# pause menu's version line.
		MenuBoot.server_version = str(response.get("version", ""))
		# C1 (the release build): the once-ever Smarter Parsing hint, on a
		# keyless campaign start only.
		_maybe_print_parser_hint(response)

		set_input_enabled(true)

		# Main Menu pass (position 6): the stored parser key (Settings → THE
		# PARSER) travels to the backend at every campaign start, then the
		# menu's requested action is consumed exactly once (Golden Rule 4).
		_push_stored_llm_key()
		_consume_menu_boot_action()
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]✗ Cannot reach headquarters![/color]")
		# FA-29: this named a Python command that is not in the zip a
		# tester unpacks. One source, two arms.
		add_output("[color=#" + Utils.COLOR_INFO + "]To reach it: "
			+ Utils.launch_hint() + "[/color]")
		add_output("")


func _print_boot_help(full: bool = false) -> void:
	"""LV-1 (row EP F1): the boot help, in ONE place.

	It was printed only by `_on_connection_test` — and every road into a
	campaign (Begin, Continue, Load, the School of War) then ran the world
	swap, whose reset CLEARS the terminal. Measured in the live review: a
	fresh campaign opened on "New campaign ready." and nothing else. The
	world-swap handler now prints it last, after the briefing, so the orders
	sit nearest the command line. (PB-2 owns the examples' wording.)

	Session UI-4 (November 12, 2026): the blind readers met this list as a
	dim block in a short window — at Interface Scale 2.0 it stood cut
	mid-sentence ("shrink the tutorial blurb to one line"). Folded (the
	Explanations switch's default) it is two lines in the report's ink: the
	greeting and the two roads to an order (typed, or a click on the map) —
	short enough to stand whole at 2.0 — and "▸ every command" prints the
	whole list below (`full`), Berthier's questions with it. On the page it
	prints as it always did, every word. Folded, the rule comes FIRST and the
	help last: the log ends on the help's own lines, so a short window (2.0)
	shows them whole instead of a rule and the help's tail.

	Session UI-6 (November 13, 2026), folded: ONE line — the greeting, in the
	report's brighter ink, and "▸ every command". The rule above it is gone
	(the readers' "stray rule"), the example order waits in the empty line's
	placeholder (COMMAND_PLACEHOLDER_EXAMPLE) and the marshal row above the log
	is the click road. On the page every line prints as before."""
	if not full:
		var folded := Utils.explanations_folded()
		if folded:
			add_output("[color=#" + Utils.LOG_REPORT + "]Your marshals await your orders, Sire.[/color]  [url=" + BOOT_HELP_META + "][color=#" + Utils.COLOR_GOLD + "]▸ every command[/color][/url]")
			return
		add_output("[color=#" + Utils.COLOR_INFO + "]Your marshals await your orders, Sire.[/color]")
	add_output("")
	add_output("[color=#" + Utils.COLOR_INFO + "]Commands:[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  • \"Ney, attack Mack\"[/color]")
	# S14E-24: the free preview, named where the first typed attack is taught.
	add_output("[color=#" + Utils.COLOR_INFO + "]  • \"what if Ney attacks Mack\" — free: it names who marches with him before you commit[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  • \"scout Swabia\" or \"move to Flanders\"[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  • \"what can I do\" (Berthier names the orders the board takes today) or \"end turn\"[/color]")
	# SR Chunk 3 reserve (the boot help's own line, AAR-17's first half): the
	# desk answers questions, free — the first thing a new player wants to ask.
	add_output("[color=#" + Utils.COLOR_INFO + "]  • Ask Berthier: \"who am I fighting\", \"is Paris safe\", \"what happened last turn\" — an answer costs no action[/color]")
	# Row FUN, FUN-5 (FUN5-43): the button is named by the face it wears —
	# "click Diplomacy" named the top bar's "Diplomacy (D)", the Diplomatic
	# Ledger, while F1 opens "⚖ The Cabinet" (the press's log frames).
	add_output("[color=#" + Utils.COLOR_INFO + "]  • Diplomacy: click [b]⚖ The Cabinet[/b] (or press F1) to treat with ANY nation — allies, neutrals, or enemies, not only those you fight[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]  • Generals: press [b]G[/b] (Alt+G while you type) to review your marshals — their loyalty, rewards (duchies & rentes), and grievances[/color]")
	# Row FUN, FUN-5 (FUN5-45): the views by the names their button shows,
	# every one of them — the line said "blended / political / terrain" (the
	# code's keys) and named neither "Who fears you" nor "Sea".
	# FUN5-71 (the review of December 12): only those the M key reaches on
	# this world (`_boot_view_shown`) — on the 19-province rollback it skips
	# "Who fears you" and "Sea", and the help named them.
	var view_names := PackedStringArray()
	for view in UI5_MAP_MODE_NAMES:
		if _boot_view_shown(str(view)):
			view_names.append(str(UI5_MAP_MODE_NAMES[view]))
	add_output("[color=#" + Utils.COLOR_INFO + "]  • Map: Alt+M changes the view (" + " / ".join(view_names) + "), Alt +/- zoom, Alt+Home recenters; Alt+` hides the terminal — the bare keys work whenever the line is empty and you are not typing — Alt+key while you type[/color]")
	# CC-3: the map's order gesture, taught where the orders are.
	# Session UI-6: the gestures as they now stand — a click on another of ours
	# selects him; support is a right click or a drag; his card's orders are 1-7.
	add_output("[color=#" + Utils.COLOR_INFO + "]  • Map orders: with nothing typed, click one of your marshals (or his name in the marshal row, or drag his piece) — his roads light up and his card shows his orders, 1 to 7 — then click or right-click a province or an enemy, or right-click another marshal to support him: a card shows the exact order before it goes[/color]")
	# CC-5: the war table — the arrows, the idle corps, the group.
	add_output("[color=#" + Utils.COLOR_INFO + "]  • The war table: every standing order is an arrow on the map — click it to cancel or change it; [b].[/b] (Alt+. while typing) finds the next marshal with nothing to do; Ctrl-click several marshals, then a province, to march them together on one card[/color]")
	add_output("")
	_add_separator()


func _consume_menu_boot_action() -> void:
	"""Execute what the Main Menu asked for, through the SAME flows the pause
	menu uses (one world-swap machinery — no second hydration path)."""
	var action := MenuBoot.take_action()
	match action:
		"new_game":
			# Tier 1: the menu's seed box rides the boot action (Golden
			# Rule 4 — taken once, cleared by the take).
			_on_pause_new_game_requested(MenuBoot.take_seed())
		"tutorial":
			_on_tutorial_boot_requested()
		"tutorial_table":
			_on_tutorial_boot_requested("tutorial_table")
		"continue":
			add_output("[color=#" + Utils.COLOR_INFO + "]Resuming the campaign from the latest save...[/color]")
			set_input_enabled(false)
			api_client.list_saves(_on_continue_saves_listed)
		"load":
			_show_load_dialog()
		_:
			pass


func _on_continue_saves_listed(response) -> void:
	"""Menu 'Continue': /saves is newest-first — load the head of the list.
	NOTE: /saves carries NO `success` field (it returns {"saves": [...]}
	bare), so gate on the payload shape, never on response.success."""
	var saves = response.get("saves", []) if response is Dictionary else []
	# DD-C: a damaged file used to vanish from the list, and Continue silently
	# resumed whatever older save came next. It still resumes the newest save
	# that can be read — and says which newer file it could not.
	var damaged = response.get("damaged", []) if response is Dictionary else []
	if not (damaged is Array):
		damaged = []
	if saves is Array and saves.size() > 0:
		var meta = saves[0].get("metadata", {})
		var resumed_at = str(meta.get("saved_at", "")) if meta is Dictionary else ""
		var newer = []
		for bad in damaged:
			if bad is Dictionary and str(bad.get("saved_at", "")) > resumed_at:
				newer.append(str(bad.get("filename", "?")))
		if not newer.is_empty():
			var resumed_name = str(meta.get("save_name", saves[0].get("filename", ""))) if meta is Dictionary else str(saves[0].get("filename", ""))
			var be = "is" if newer.size() == 1 else "are"
			add_output("[color=#" + Utils.COLOR_WARNING + "]" + ", ".join(newer) + " " + be + " corrupt and cannot be read — continuing from " + resumed_name + ", the newest save that can be.[/color]")
		api_client.load_game(str(saves[0].get("filename", "")), _on_load_result)
	else:
		set_input_enabled(true)
		if not damaged.is_empty():
			var corrupt_files = Utils.plural(damaged.size(), "file")
			var verb = "is" if damaged.size() == 1 else "are"
			add_output("[color=#" + Utils.COLOR_ERROR + "]No save can be read — " + corrupt_files + " in the saves folder " + verb + " corrupt. The current campaign stands.[/color]")
		else:
			add_output("[color=#" + Utils.COLOR_ERROR + "]No save found to continue — the current campaign stands.[/color]")


func _on_send_button_pressed():
	"""Handle send button click."""
	_execute_command()


func _on_command_submitted(_text: String):
	"""Handle enter key in command input."""
	_execute_command()

func _on_command_input_gui_input(event):
	"""Handle special keys in command input."""
	# Session UI-5: a rebound global key is read as its default (Keys.canonical);
	# a plain typed character always stays what the player typed.
	var _raw_event = event
	# Row PW part 3: a click on an empty line asks for ideas (what can be typed).
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		_pw3_want_line_ideas()
	event = Keys.canonical(event)
	if _raw_event is InputEventKey and _is_text_key(_raw_event):
		event = _raw_event
	elif _raw_event is InputEventKey and not _raw_event.alt_pressed \
			and _raw_event.keycode in UI5_LINE_OWNED_KEYS:
		# UI-5 review: the keys the LINE owns (Tab completes, the arrows walk the
		# history and the offers, Enter sends, Esc lets go, Home/End edit) are
		# never remapped while typing — a rebind to or from one of them would
		# otherwise break completion or send a key the line never asked for.
		event = _raw_event
	if event is InputEventKey and event.pressed:
		# Session UI-5: the typing tick (a quill nib per key; never Enter, Tab or arrows).
		if not event.echo:
			if event.keycode == KEY_BACKSPACE or event.keycode == KEY_DELETE:
				AudioManager.keystroke(true)
			elif event.unicode > 31 and event.unicode != 127 and not event.ctrl_pressed and not event.alt_pressed:
				AudioManager.keystroke()
		# Session UI-5: Help & Keys (? on an empty line), Hide-HUD, quicksave,
		# quickload - the focus-safe forms (Alt+key where a letter types).
		if _ui5_line_hotkey(_raw_event):
			command_input.accept_event()
			return
		# CC-X10: the safety net. A text key reaching the FOCUSED line while it
		# is not editing (Godot 4.4 drops editing on submit, and on paths that
		# never let focus go) switches editing back on first — the signal runs
		# before the LineEdit's own handler, so the key then lands.
		if _is_text_key(event) and command_input.editable \
				and command_input.has_method("is_editing") and not command_input.is_editing():
			command_input.edit()
		if event.keycode == KEY_F1:
			_open_diplomacy_wizard()
			command_input.accept_event()
		elif (event.keycode == KEY_PERIOD and not event.alt_pressed and not event.shift_pressed
				and not event.ctrl_pressed and command_input.text.strip_edges() == ""):
			# CC-5: a bare `.` on an EMPTY line is the next idle corps — no
			# order begins with a period, and the line holds the keyboard
			# after every reply (with a draft it is a full stop, as typed).
			_cycle_idle_marshal()
			command_input.accept_event()
		elif not event.alt_pressed and _ui6_slot_digit(event) > 0 and _ui6_digits_live():
			# Session UI-6 (N5): a digit on an EMPTY line presses the selected
			# marshal's card slot — no order begins with a digit (the `.`
			# precedent), and the line holds the keyboard after every reply.
			_ui6_press_slot(_ui6_slot_digit(event))
			command_input.accept_event()
		elif event.ctrl_pressed and _ctrl_scale_key(event.keycode):
			# UXR-1b: the Interface Scale keys, reachable while typing (a
			# LineEdit would otherwise eat Ctrl+= as text).
			command_input.accept_event()
		elif event.alt_pressed and _SCREEN_HOTKEYS.has(event.keycode):
			# PC15-18: Alt+screen-key works even while typing — the modal
			# gate still holds (same rule _is_hotkey_blocked enforces on
			# the unfocused path).
			if not _is_modal_dialog_open() and top_bar:
				top_bar.toggle_screen(_SCREEN_HOTKEYS[event.keycode])
			command_input.accept_event()
		elif event.alt_pressed and _alt_game_key(event.keycode):
			# FA-N56 (slice 13): PC15-18 gave the six SCREEN keys a
			# focus-safe form and left the six GAME keys behind — E, Tab and
			# the four map keys were all dead while typing, which is the
			# state the client puts itself in after nearly every action.
			# The boot help advertises M, +/- and Home four lines before
			# `set_input_enabled(true)` kills them.
			command_input.accept_event()
		elif (event.keycode == KEY_DOWN and not _suggestions.is_empty()
			and _cycle_suggestion()):
			# CX3-R1. Tab accepts the FIRST offer and then re-derives from the
			# longer line, so an offer below the top one could not be reached by
			# any sequence of keys — the list drew five and delivered one. Down
			# walks them. It is free where Up is not: Up is the history walk, and
			# Down only returns from it, which `_history_next` still does the
			# moment the list is empty.
			#
			# A SEPARATE arm above the Tab one on purpose: editing the Tab line
			# reds `test_tab_is_the_accept_key_and_was_free`, whose docstring is
			# about nothing having been taken from the player.
			get_viewport().set_input_as_handled()
		elif event.keycode == KEY_TAB and not event.shift_pressed and _suggestions.is_empty() \
				and command_input.text.strip_edges() == "" and not _line_ideas_wanted:
			# Row PW part 3: Tab on an EMPTY line with nothing offered asks for
			# ideas (what the line is best at); the next Tab takes the first. A
			# SEPARATE arm above the Tab one, as the arm above asks of its own.
			_pw3_want_line_ideas()
			command_input.accept_event()
		elif event.keycode == KEY_TAB:
			# CX-3: Tab takes the highlighted completion, and Tab again walks
			# the list. It never SENDS — the player still presses Enter, the
			# same rule the tutorial's suggest chip obeys.
			# CX3-R6 (Score Finish Step 7 slice 8): Tab belongs to the command
			# line whether or not anything is offered. It was consumed only when
			# a suggestion existed; otherwise it fell through to the engine's
			# `ui_focus_next` and silently threw the caret to Execute, after
			# which typed characters went nowhere. Shift+Tab walks the list
			# backward (it used to be swallowed as a forward accept).
			if event.shift_pressed:
				_cycle_suggestion_back()
			else:
				_accept_suggestion()
			command_input.accept_event()
		elif event.keycode == KEY_UP:
			_history_previous()
			command_input.accept_event()  # Consume event, prevent camera movement
		elif event.keycode == KEY_DOWN:
			_history_next()
			command_input.accept_event()  # Consume event, prevent camera movement
		elif event.keycode == KEY_ESCAPE:
			# S14E-X123 (S14f part 2): a line the gate has closed (modal up,
			# reply pending) keeps focus -- `set_input_enabled(false)` never
			# releases it -- and this arm used to run the ladder and CONSUME
			# the event either way, so no modal's own Esc hatch
			# (enemy_phase_dialog, strategic_report_popup, popup_base,
			# mailbox_panel) ever saw the key. A disabled line has nothing to
			# clear or release: it passes Esc on, un-accepted, exactly as an
			# unfocused line does.
			if not command_input.editable:
				return
			# CX-3: the completion list goes first, so Escape does not throw
			# focus away from a player who only wanted the list gone.
			if not _suggestions.is_empty():
				_clear_suggestions()
			elif _map_key != null and is_instance_valid(_map_key) and _map_key.is_open():
				_map_key.close_key()   # row PW part 3: the map's key stands over the map — it goes first
			elif _ui5_log_open:
				_ui5_close_log()   # Session UI-6: then the bar's open log folds
			elif _order_engaged():
				_clear_order_selection()   # CC-3: then a selected corps (CC-5: or a group)
			elif _escape_closes_topmost():
				# DDB-54: then the topmost thing open. S14G-16: the ladder lets an
				# EMPTY line go itself (`_release_empty_line`) so the bare screen
				# keys work; a line holding a draft keeps its caret and its text.
				pass
			else:
				command_input.release_focus()  # Unfocus to allow camera controls
			command_input.accept_event()

func _alt_game_key(keycode: int) -> bool:
	"""FA-N56: the six GAME keys, reachable while typing. Returns whether the
	key was ours (so the caller consumes the event either way — Alt+E must
	never type an "e").

	Each arm mirrors the gate its UNFOCUSED twin obeys, and that is
	load-bearing: bare E and Tab sit BELOW `_unhandled_input`'s
	`if _is_screen_open(): return`, while the Alt screen-keys above check
	only `_is_modal_dialog_open()`. An Alt arm that copied the screen-key
	gate alone would let Alt+E end the turn with a full-screen ledger open,
	where bare E refuses — and toggling a screen does not move focus off the
	command line, so that state is ordinary rather than exotic.
	"""
	match keycode:
		KEY_E:
			if (not _is_modal_dialog_open() and not _is_screen_open()
					and end_turn_button.visible
					and not end_turn_button.disabled):
				_execute_end_turn()
			return true
		KEY_TAB, KEY_QUOTELEFT:
			# Alt+Tab is the OS window switcher on Windows and never reaches
			# the game, so the terminal's real focus-safe form is Alt+` —
			# which is what the README and the boot help advertise. Alt+Tab
			# is kept because it costs nothing and works on a platform where
			# the window manager lets it through.
			if not _is_modal_dialog_open() and not _is_screen_open():
				_toggle_terminal()
			return true
		KEY_M:
			if _map_keys_live():
				# The mode is what the player wanted to know. FA-S13-1(b):
				# both routes — this one and the renderer's bare M, which
				# emits `map_mode_changed` — say it through ONE handler.
				_on_map_mode_changed(map_area.cycle_map_fill_mode())
			return true
		KEY_HOME:
			if _map_keys_live():
				map_area.recenter_view()
			return true
		KEY_EQUAL, KEY_KP_ADD:
			if _map_keys_live():
				map_area.zoom_step(true)
			return true
		KEY_MINUS, KEY_KP_SUBTRACT:
			if _map_keys_live():
				map_area.zoom_step(false)
			return true
		KEY_PERIOD:
			# CC-5: the next idle corps (with a draft only the camera moves).
			if _map_keys_live():
				_cycle_idle_marshal()
			return true
		KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7:
			# Session UI-6 (N5): Alt+digit — the selected marshal's card slot,
			# the focus-safe form (ours only while a marshal is selected).
			if _order_marshal == "":
				return false
			if _ui6_digits_live():
				_ui6_press_slot(keycode - KEY_0)
			return true
	return false


func _map_keys_live() -> bool:
	"""The map keys' own gate.

	NOT "the same one their unfocused twin obeys" — the slice-12 review
	round caught that claim. Their unfocused twin is not in this file at
	all; it lives in `map_renderer_base.gd::_unhandled_input`, whose only
	gates are `text_focused` and `panning_enabled`. So the bare keys work
	under an open modal and these deliberately do not: a key pressed into
	a command line the player is typing in, while a dialog awaits an
	answer, is not a map command. Stated as a divergence rather than
	mis-described as a mirror."""
	return (map_area != null and not _is_modal_dialog_open()
			and not _is_screen_open())

func _on_end_turn_pressed():
	"""Handle End Turn button click."""
	_execute_end_turn()

func _escape_closes_topmost(include_selection: bool = false) -> bool:
	"""Esc's "close the topmost thing" ladder — ONE ladder (DDB-54, Pre-Deploy
	S13b part 4), read by the unfocused `_unhandled_input` below and by the
	command line's own Esc, which ran only "release focus": after a typed
	order the first Esc left the line and a second closed the screen (the
	conquest #25, the sea #28). True when it closed something.

	`include_selection`: the unfocused ladder clears a selected corps between
	the screen and the region panel; the command line clears it itself, before
	this ladder (CC-3)."""
	# S14E-21: the battle tableau is the topmost thing while it is up, and its
	# own Esc (battle_diorama.gd) closes it in ONE press. This rung gives the
	# same answer when the command line still holds focus beneath it — a
	# DISABLED line keeps focus, and its Esc would otherwise be the silent
	# release rung (one invisible press, then the skip, then the close).
	# S14G-16 (Pre-Deploy S14h part 2, October 26, 2026): every rung that CLOSES a
	# picture, a modal or a screen then lets an EMPTY command line go
	# (`_release_empty_line`), so the bare screen keys work at once. The line
	# held the caret after the close ("the line keeps focus", DDB-54), and the
	# next bare G / T / D typed a letter into it (conquest #4, diplomacy #14).
	# A line holding a draft keeps its caret and its text.
	# Row PW: the stack's pick-list is the topmost thing while it is up.
	if _stack_picker != null and _stack_picker.is_open():
		_stack_picker.close_list()
		return true
	# Row PW part 3: the map's key is put away before anything under it.
	if _map_key != null and is_instance_valid(_map_key) and _map_key.is_open():
		_map_key.close_key()
		return true
	# Session UI-5: the Help & Keys book and the save dialog are the topmost.
	if codex != null and codex.is_open():
		codex.close()
		_release_empty_line()
		return true
	if save_dialog != null and save_dialog.visible:
		save_dialog.close()
		_release_empty_line()
		return true
	if battle_diorama and battle_diorama.visible:
		battle_diorama._on_close_pressed()
		_release_empty_line()
		return true
	# Close diplomacy wizard first (Fix 11)
	if diplomacy_wizard and diplomacy_wizard.visible:
		diplomacy_wizard._close_wizard()
		_release_empty_line()
		return true
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
		_release_empty_line()
		return true
	# Session UI-6: the slim bar's open log folds — the topmost thing on the
	# compact view's floor (the line's own Esc folds it before the ladder).
	if _ui5_log_open and not _is_modal_dialog_open():
		_ui5_close_log()
		return true
	# CC-3: a selected corps swallows one Esc — the topmost thing on
	# the map (the card's own Esc is the card's, read in its _input).
	# CC-5: so does a Ctrl-click group.
	if include_selection and _order_engaged() and not _is_modal_dialog_open():
		_clear_order_selection()
		return true
	# UX pass July 16: an open Region Action Panel swallows one ESC
	# before the pause menu OPENS — same "close the topmost thing"
	# ladder. Review fix: never while a modal (incl. an already-open
	# pause menu, layer 120) covers it — ESC must reach the modal, not
	# silently close an invisible panel beneath it.
	if region_panel and region_panel.visible and not _is_modal_dialog_open():
		region_panel.close_panel()
		_release_empty_line()
		return true
	# UXR-D4: a screen pinned at the Side Desk — with no popup and
	# nothing else open, Esc unpins and closes it (before the pause
	# menu opens).
	if top_bar and top_bar.has_method("is_pinned") and top_bar.is_pinned() \
			and not _is_modal_dialog_open():
		top_bar.unpin()
		_release_empty_line()
		return true
	return false


func _release_empty_line() -> void:
	"""S14G-16: after Esc closes a picture, a modal, a screen or a panel, an
	EMPTY command line lets go of the keyboard, so the bare screen keys (T, G,
	D, L, R, N) work again — they are blocked while the line holds focus
	(`_is_hotkey_blocked`), and the line took the letter. The placeholder reads
	"Esc: menu · click to type" (S14E-21's `_refresh_command_placeholder`, wired
	to the line's focus_exited). A line holding a draft keeps its caret and its
	text: Esc never throws away what the player was writing."""
	if command_input == null or not command_input.has_focus():
		return
	if command_input.text.strip_edges() != "":
		return
	command_input.release_focus()


func _release_empty_line_after_esc() -> void:
	"""S14G-X74: `_release_empty_line` for the roads that close on their OWN
	Esc handler and hand the caret straight back through the one tail
	(`_return_control_to_player`: the battle tableau, the enemy-phase dialog, the
	strategic reports, the Proclamation, the letter-book, a marked ending). The
	dismissal runs inside the Esc key's own
	event, so the key is still down (`Input.is_key_pressed` is set before the
	event is delivered, and holds across a deferred tail); a button click, a
	backend reply or a timer finds it up and the line keeps the caret, as it
	always did (typing the next order is the default after a reply)."""
	if Input.is_key_pressed(KEY_ESCAPE):
		_release_empty_line()

func _unhandled_input(event):
	"""Handle hotkeys when command input is not focused."""
	var _raw_event = event
	event = Keys.canonical(event)
	if event is InputEventKey and event.pressed and not event.echo:
		if _ui5_global_hotkey(_raw_event):
			get_viewport().set_input_as_handled()
			return
		# ═══ ESC KEY: Smart context-aware (Phase 6.5 + Session A) ═══
		# Priority: 1) release focus (gui_input), 2) close screen, 3) close pause, 4) open pause
		if event.keycode == KEY_ESCAPE:
			if _escape_closes_topmost(true):
				get_viewport().set_input_as_handled()
				return
			if pause_menu and pause_menu.visible:
				pause_menu.close_menu()
			elif not _is_modal_dialog_open():
				if pause_menu:
					pause_menu.open_menu()
			get_viewport().set_input_as_handled()
			return

		# Block all hotkeys while pause menu is open
		if pause_menu and pause_menu.visible:
			get_viewport().set_input_as_handled()
			return

		# ═══ UXR-1b: Ctrl+= / Ctrl+− / Ctrl+0 — the Interface Scale ═══
		if event.ctrl_pressed and _ctrl_scale_key(event.keycode):
			get_viewport().set_input_as_handled()
			return

		# ═══ F1: DIPLOMACY WIZARD — works even when input focused ═══
		if event.keycode == KEY_F1:
			if not _is_modal_dialog_open():
				_open_diplomacy_wizard()
			get_viewport().set_input_as_handled()
			return

		# ═══ SCREEN HOTKEYS (L, T, G, D, R) — work even when a screen is open ═══
		# Only blocked by modal dialogs or text input focus
		if event.keycode == KEY_L:
			if not _is_hotkey_blocked():
				if top_bar:
					top_bar.toggle_screen("event_log")
				get_viewport().set_input_as_handled()
			return
		if event.keycode == KEY_T:
			if not _is_hotkey_blocked():
				if top_bar:
					top_bar.toggle_screen("ledger")
				get_viewport().set_input_as_handled()
			return
		if event.keycode == KEY_G:
			# A14 (CA9 row 3): the petition asks a question ABOUT a
			# marshal, so the player must be able to look him up while it
			# is on screen. The card stays modal — it must not be
			# answerable past — but the Generals screen is a read-only
			# lookup, and Q2(a)'s command arm made the character sheet
			# decision-relevant. The alternative the memo rejected was
			# duplicating a stat block onto the card; the card should not
			# own what the Generals screen already owns.
			if not _is_hotkey_blocked() or _petition_allows_lookup():
				if top_bar and top_bar.screens.has("generals") and top_bar.screens["generals"] != null:
					top_bar.toggle_screen("generals")
				get_viewport().set_input_as_handled()
			return
		if event.keycode == KEY_D:
			if not _is_hotkey_blocked():
				if top_bar:
					top_bar.toggle_screen("diplomatic_ledger")
				get_viewport().set_input_as_handled()
			return
		# EA-E9 (SF-RR5): Alt+B is the Dispatch's second key, off the line as
		# on it, where a graphics overlay keeps Alt+R; the bare B is no key.
		if event.keycode == KEY_R or (event.keycode == KEY_B and event.alt_pressed):
			if not _is_hotkey_blocked():
				if top_bar:
					top_bar.toggle_screen("dispatch")
				get_viewport().set_input_as_handled()
			return
		# HC-G: N for the newspaper — Le Moniteur's back-issue archive.
		if event.keycode == KEY_N:
			if not _is_hotkey_blocked():
				if top_bar:
					top_bar.toggle_screen("gazette")
				get_viewport().set_input_as_handled()
			return

		# ═══ MAP / GAME HOTKEYS — blocked when screen is open ═══
		if _is_screen_open():
			return

		# E key for End Turn (only when not typing in command input)
		if event.keycode == KEY_E:
			if not command_input.has_focus() and end_turn_button.visible and not end_turn_button.disabled:
				_execute_end_turn()
				get_viewport().set_input_as_handled()
		# Tab key to toggle terminal panel
		elif event.keycode == KEY_TAB:
			if not command_input.has_focus():
				_toggle_terminal()
				get_viewport().set_input_as_handled()
		# CC-5: `.` — the next corps with nothing to do (Alt+`.` while typing).
		elif event.keycode == KEY_PERIOD and not event.shift_pressed and not event.ctrl_pressed:
			_cycle_idle_marshal()
			get_viewport().set_input_as_handled()
		# Session UI-6 (N5): a digit presses the selected marshal's card slot
		# (the RAW key: the digits are fixed, never remapped — Keys.RESERVED).
		elif _ui6_slot_digit(_raw_event) > 0 and _ui6_digits_live():
			_ui6_press_slot(_ui6_slot_digit(_raw_event))
			get_viewport().set_input_as_handled()

# ═══════════════════════════════════════════════════════════════════════════
# UI-2: Expandable command window + terminal text scale (DEF-13 fold)
# ═══════════════════════════════════════════════════════════════════════════

func _setup_scalable_terminal() -> void:
	"""Wire the header "Text Size" +/- buttons + the corner resize grip and
	restore the saved footprint. Called once from _ready() after the global UI
	scale has been applied."""
	if scale_down_button and not scale_down_button.pressed.is_connected(_on_scale_down_pressed):
		scale_down_button.pressed.connect(_on_scale_down_pressed)
	if scale_up_button and not scale_up_button.pressed.is_connected(_on_scale_up_pressed):
		scale_up_button.pressed.connect(_on_scale_up_pressed)
	# Session UI (November 11, 2026): the header's three controls are compact.
	# The two stacked "+" / "−" buttons stood 58 px tall together in the
	# theme's boxes and stretched the minimise button beside them into a slab;
	# bare, at their words' own height, the stack is under 40 px and the log
	# has the difference back. Their nodes, paths, words and tooltips are the
	# scene's own.
	Utils.apply_stepper_button(scale_up_button)
	Utils.apply_stepper_button(scale_down_button)
	Utils.apply_icon_only_button(minimize_button, Utils.ICON_PHOSPHOR + "caret-down.svg")

	_create_resize_grip()
	_dress_status_glyphs()
	# DDB-57: a wheel notch over the command window moves three whole lines.
	if output_scroll and not output_scroll.gui_input.is_connected(_on_output_wheel):
		output_scroll.gui_input.connect(_on_output_wheel)
	# Row FUN, FUN-5 (FUN5-24): a long paragraph's head, drawn over the log's
	# top line and redrawn wherever the scroll stops.
	if output_display and not output_display.draw.is_connected(_draw_output_head):
		output_display.draw.connect(_draw_output_head)
	if output_scroll and not output_scroll.get_v_scroll_bar().value_changed.is_connected(_on_output_scrolled):
		output_scroll.get_v_scroll_bar().value_changed.connect(_on_output_scrolled)
	# Session UI-6 (the interim blind reading, November 13): on 32:9 the log's
	# top line stood half cut under the marshal row ("clipped scrolling text") —
	# the column's relayout changed the log's height and the whole-line snap
	# kept the old height's. The log re-snaps when its own size changes.
	if output_scroll and not output_scroll.resized.is_connected(_on_output_scroll_resized):
		output_scroll.resized.connect(_on_output_scroll_resized)

	# Restore the persisted footprint — or, with nothing stored, the VIEWPORT
	# FRACTION (UXR-1b, October 9, 2026): the 400x270 default was a 24-inch
	# monitor's number, 7.8% of a 5120-wide screen. Re-derived on every
	# resize until the player drags the grip (which stores a size).
	# The persisted text scale is applied globally by _apply_ui_scale()
	# (called just before us in _ready()).
	_terminal_uses_default = not UiSettings.has_terminal_size()
	if _terminal_uses_default:
		var default_size := UiSettings.default_terminal_size(_hud_size_room())
		_apply_terminal_size(default_size.x, default_size.y)
	else:
		_apply_terminal_size(UiSettings.get_terminal_width(), UiSettings.get_terminal_height())
	_update_text_size_readout()


func _build_map_controls() -> void:
	map_controls = PanelContainer.new()
	map_controls.name = "MapControls"
	# Session UI (November 11, 2026): the leather inside a gilt frame — the
	# theme panel's own 12-px margins, so the chips stand where they stood.
	map_controls.add_theme_stylebox_override("panel", Utils.leather_frame(Utils.FRAME_HUD, 12.0))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 2)
	map_controls.add_child(row)
	var chips := [
		["ZoomOutButton", "minus.svg", "Zoom out  (−)", _on_map_zoom_out],
		["FitEuropeButton", "house.svg", "Fit Europe — the whole theatre  (Home re-centres)", _on_fit_europe],
		["ZoomInButton", "plus.svg", "Zoom in  (+)", _on_map_zoom_in],
	]
	for chip in chips:
		var btn := Button.new()
		btn.name = chip[0]
		btn.tooltip_text = chip[2]
		btn.set_meta("tip", chip[2])
		btn.focus_mode = Control.FOCUS_NONE
		btn.custom_minimum_size = Vector2(MAP_CONTROL_SIZE, MAP_CONTROL_SIZE)
		Utils.apply_icon_only_button(btn, Utils.ICON_PHOSPHOR + chip[1])
		btn.pressed.connect(chip[3])
		row.add_child(btn)
		if chip[0] == "ZoomOutButton":
			_map_zoom_out_btn = btn
		elif chip[0] == "FitEuropeButton":
			_map_fit_btn = btn
	_ui5_build_map_mode_chip(row)   # Session UI-5: "Lands & rule ▾"
	_pw3_build_map_tools(row)       # row PW part 3: "Key", "Take back"
	add_child(map_controls)
	map_controls.resized.connect(_queue_fit_map_controls)
	_queue_fit_map_controls()
	# UXR3-12 (Pre-Deploy S12): the chips follow the view.
	if map_area and map_area.has_signal("view_changed") \
			and not map_area.view_changed.is_connected(_refresh_map_controls):
		map_area.view_changed.connect(_refresh_map_controls)
	_refresh_map_controls()


func _pw3_build_map_tools(row: HBoxContainer) -> void:
	_map_key_btn = Button.new()
	_map_key_btn.name = "MapKeyButton"
	_map_key_btn.text = MAP_KEY_FACE
	_map_key_btn.tooltip_text = MAP_KEY_TIP % Keys.key_name("map_key")
	_map_key_btn.focus_mode = Control.FOCUS_NONE
	_map_key_btn.custom_minimum_size = Vector2(0, MAP_CONTROL_SIZE)
	Utils.apply_button_icon(_map_key_btn, Utils.ICON_PHOSPHOR + "map-trifold.svg")
	_map_key_btn.pressed.connect(_pw3_toggle_map_key)
	row.add_child(_map_key_btn)
	_take_back_btn = Button.new()
	_take_back_btn.name = "TakeBackButton"
	_take_back_btn.text = TAKE_BACK_FACE
	_take_back_btn.focus_mode = Control.FOCUS_NONE
	_take_back_btn.custom_minimum_size = Vector2(0, MAP_CONTROL_SIZE)
	Utils.apply_button_icon(_take_back_btn, Utils.ICON_PHOSPHOR + "arrow-arc-left.svg")
	_take_back_btn.pressed.connect(_pw3_take_back)
	row.add_child(_take_back_btn)
	_pw3_note_take_back({})


func _pw3_take_back() -> void:
	"""The chip and Ctrl+Z: ask the server to put the board back. Nothing is
	sent under a modal, while an order is on its way, or when none is kept —
	then the reason is said, never a silent press."""
	if _take_back_in_flight or _chip_command_in_flight or _is_modal_dialog_open() or _pw_replay_running:
		return
	if command_input != null and not command_input.editable:
		return   # an order is still out: its reply decides what can be taken back
	if not bool(_take_back_offer.get("available", false)):
		var why := str(_take_back_offer.get("why", ""))
		ToastLayer.say(why if why != "" else "There is no order to take back.", "")
		AudioManager.play("error")
		return
	_take_back_in_flight = true
	_pw3_note_take_back(null)
	api_client.take_back_last_order(_on_take_back_result)


func _on_take_back_result(response) -> void:
	_take_back_in_flight = false
	_on_command_result(response)
	if response is Dictionary and bool((response as Dictionary).get("taken_back", false)):
		AudioManager.play("page_turn")
		ToastLayer.say("Order taken back", "")
	if top_bar and top_bar.screens.has("ledger"):
		var ledger_screen = top_bar.screens["ledger"]
		if ledger_screen and ledger_screen.has_method("refresh_if_open"):
			ledger_screen.refresh_if_open()


func _execute_end_turn():
	"""Execute end turn command with client-side lapse confirmation gate."""
	if _awaiting_end_turn_confirmation:
		_awaiting_end_turn_confirmation = false
		_send_end_turn()
		return

	# Client-side confirmation gate — spec §5 (+ the cornered marshal's
	# unanswered question, FA-16 review round)
	if _current_lapsing_count > 0 or not _current_decision_names.is_empty() or (_treasury_goes_negative() and not _treasury_warned):
		_show_lapse_confirmation()
		return
	# S14E-7: spent corps with a known army beside them — said at the click.
	if _army_warning_stands():
		_show_lapse_confirmation()
		return
	# Row IC: a province of ours that an enemy in sight can walk into (named
	# once per province), or a man who may attack without orders tonight.
	if _ic_danger_warning_stands() or _ic_strike_warning_stands():
		_show_lapse_confirmation()
		return
	# (Row IC, Session 4b — the user's "He moves at turn start": a man on his
	# own moves as the next turn opens; nothing of his is previewed, so End
	# Turn never stops for him.)
	# Row BA, BA-3 (K12): a day of battle that still awaits our word.
	if _day_warning_stands():
		_show_lapse_confirmation()
		return
	# Row PW: a corps of ours stands on an enemy province NOTHING holds — one
	# action takes it. Said once per gate, with the order as a chip.
	if _pw_take_warning_stands():
		_show_lapse_confirmation()
		return
	# Session UI-5: corps with no orders yet, named once per gate.
	if _ui5_idle_warning_stands():
		_show_lapse_confirmation()
		return

	_awaiting_end_turn_confirmation = false
	_set_open_envoys_prompt_visible(false)
	_send_end_turn()


func _send_end_turn():
	"""Actually send end turn command to backend."""
	_clear_order_selection()   # CC-3: the turn's end lets a selected corps go
	_army_warned = false   # S14E-7: a passed gate re-arms the army's line for the next day
	_treasury_warned = false   # S14E-X (DDB-13's sweep): and the treasury's — a deficit that stands gates every turn it stands
	_idle_warned = false   # Session UI-5: and the idle corps' line
	_take_warned = false   # row PW: and "he can take it"
	_day_warned = false   # BA-3 (K12): and the day of battle's
	_ic_strike_warned.clear()   # row IC: and the man who may attack without orders
	_ui5_end_turn_out = true   # the busy chip says "the courts of Europe move"
	_set_open_envoys_prompt_visible(false)
	# Add to history
	_add_to_history("end turn")

	# Display the command
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► end turn[/color]")
	# (Row IC, Session 4b: the men on their own make their move as the next
	# turn opens — the morning report says what each did; nothing is said
	# beforehand.)
	AudioManager.play("end_turn")  # the drummer closes the day

	# Disable input while processing
	set_input_enabled(false)

	# Send to backend
	api_client.send_command("end turn", _on_command_result)

func _execute_command():
	"""Execute the command in the input field."""
	# CC-3 (D4): the map gesture's confirm card owns Enter while it is up —
	# nothing on the line (nor an armed end turn) goes beneath it.
	if _order_card_open():
		return
	# Row IC, Session 2 (IC-8; "Send what I understood"): the reading on screen
	# may carry the line WITHOUT a part that was not taken - read before the
	# reading is let go.
	var understood := _readback_understood(command_input.text.strip_edges())
	_readback_cancel()     # Session UI-6: the line goes, and its reading with it
	_card_sent_for = ""    # Session UI-6 (N4): a typed line never moves the selection on
	var command = command_input.text.strip_edges()

	if command.is_empty():
		if _awaiting_end_turn_confirmation:
			_awaiting_end_turn_confirmation = false
			command_input.text = ""
			_send_end_turn()
		return

	# Route typed "end turn" through the same confirmation gate as button/hotkey.
	#
	# Aug 23, 2026 (user: "i cant end my turn"). The latch used to be cleared
	# UNCONDITIONALLY on the line above this block — including for the very
	# command that is meant to consume it. So `_execute_end_turn` always saw
	# `false`, always re-showed the lapse warning, and typing "end turn" a
	# second, fifth, twentieth time never got past it. The warning's own text
	# ("or type end turn again to confirm the lapse") named the one route that
	# could not work; the button, bare Enter and the E hotkey all could.
	# Aug 30, 2026 review: an EXACT string match, against a parser that reads
	# end_turn from a substring — so "next turn", "end turn now", "end the
	# turn" and "finish turn" all reached the backend as an ordinary command
	# and advanced the turn without ever meeting the lapse warning. The one
	# phrasing the gate knew was the one it had; every synonym was a bypass.
	if _is_end_turn_phrasing(command):
		command_input.text = ""
		_execute_end_turn()
		return

	# Any OTHER typed command means the player moved on — drop the latch so a
	# later "end turn" starts the warning afresh rather than skipping it.
	_awaiting_end_turn_confirmation = false
	_set_open_envoys_prompt_visible(false)
	# CC-0: so has an order offered beside the line. A parked draft is NOT
	# dropped here: it is the player's own, and comes back at control return.
	_offered_command = ""
	_clear_order_selection()   # CC-3: and a selected corps — a send lets him go
	_ui5_close_log()   # Session UI-6: a send folds the bar's log (a reply of more than a line reopens it)

	# Row IC, Session 2 (IC-8): while a "Not taken" row stood, what goes is the
	# line as understood - and the log says so, with what was typed.
	if understood != "" and understood != command:
		add_output("")
		add_output("[color=#" + Utils.COLOR_INFO + "]You typed: " + Utils.humanize_nation_keys_in_text(command)
			+ " — a part of it was not taken. Sent as understood:[/color]")
		command = understood

	# Add to history before clearing
	_add_to_history(command)

	# Display player command with prompt styling
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	# The order leaves the Emperor's pen (Music & Sound Core, §2 command flow).
	AudioManager.play("quill_flick")

	# Clear input
	command_input.text = ""
	_refresh_draft_glow()   # CC-1: a programmatic clear emits no text_changed

	# ════════════════════════════════════════════════════════════
	# CHECK FOR REDEMPTION COMMAND: Handle redemption choices
	# ════════════════════════════════════════════════════════════
	# WO-36 drive-by: the third verb was `demand_obedience`, which the
	# backend retired in Phase 3 (`administrative_role` replaced it) and now
	# rejects as invalid — the client advertised and forwarded a dead word.
	# Row IC, Session 2b: `trial` is the task to prove himself (it stands
	# where the retired `grant_autonomy` stood).
	# (the review: the fallback names `settle_account` when it is offered, and
	# this list did not take it)
	var redemption_choices = ["trial", "dismiss", "administrative_role", "settle_account"]
	if command.to_lower() in redemption_choices:
		if DEBUG_VERBOSE:
			print("REDEMPTION COMMAND DETECTED: ", command)
		set_input_enabled(false)
		AudioManager.start_scribble()
		api_client.send_redemption_response(command.to_lower(), _on_redemption_response)
		return

	# ════════════════════════════════════════════════════════════
	# WO-D2 "THE CABINET IS THE ONLY DOOR" (G1 — WEIRD_OUTCOMES_SPEC §3
	# slice 7). The typed diplomatic verb family is conducted through the
	# Cabinet: Berthier redirects in voice, costs nothing, SENDS NOTHING.
	# Sited BELOW the redemption token block (§2 G1-9 — the underscore
	# tokens above can never reach the matcher) and ONLY here: every chip
	# pipeline (_on_wizard_command_selected / _on_reward_command /
	# _on_vassal_command / the war-detail request-terms sender) bypasses
	# by construction (§6 never-do 14). Fail-open: a sentence that does
	# not clearly match a family head goes to the backend exactly as
	# before (§6 never-do 15 — verb heads only, never labels or copy).
	# ════════════════════════════════════════════════════════════
	if _redirect_diplomatic_command(command):
		return

	# Disable input while processing
	set_input_enabled(false)

	# Berthier composes the reply — quill on parchment until the response
	# lands (stop_scribble rides set_input_enabled(true), the one chokepoint
	# every response path already passes through).
	AudioManager.start_scribble()
	_ui5_order_text = command.to_lower()   # Session UI-5: the verb the success cue is chosen from

	# CR-7-3 / CR-7-8: a relayed tail sent UNCHANGED is flagged, and any send
	# retires whatever relay was pending — the player has moved on.
	var relayed: bool = (_last_relay_fill != "" and command == _last_relay_fill)
	_last_relay_fill = ""
	pending_relay_command = ""
	pending_remedy_command = ""   # CF-4: any send retires a waiting remedy

	# POSITION 7 (Sept 23, 2026): the School of War is told what was SENT
	# (observe-only — it reads the refusal of its own suggested order).
	if tutorial_overlay:
		tutorial_overlay.note_sent(command)

	# DDB-57: the reply to this line opens here (a tall one is read from its
	# first line; `set_input_enabled(false)` above closed the last one).
	_begin_reply()

	# Row IC, directives: a line addressed to several corps comes back as its
	# LIST, not carried out — kept here so a Cancel puts it back on the line.
	_directive_typed_line = command
	# Send to backend
	# Row IC, Session 2 (IC-8): this line was TYPED in the command window - the
	# one sender that says so (a stand-in client without the flag sends as before)
	if "typed_line" in api_client:
		api_client.typed_line = true
	api_client.send_command(command, _on_command_result, relayed)

func _route_response_ui(response: Dictionary, routes: Array, before_modal: Callable = Callable()) -> bool:
	"""Run the first matching response route and keep the precedence policy data-driven.

	`before_modal` (LV-12): called with the response just before a route
	marked `result_first` raises its modal — `_on_command_result` passes
	`_render_own_result`, so the order's own result is on the page first."""
	for route in routes:
		var matches_method = str(route.get("matches", ""))
		if matches_method == "" or not call(matches_method, response):
			continue
		var show_method = str(route.get("show", ""))
		if show_method == "":
			continue
		if DEBUG_VERBOSE:
			print("RESPONSE ROUTE MATCHED: ", route.get("id", "unknown"))
		if before_modal.is_valid() and bool(route.get("result_first", false)):
			before_modal.call(response)
		else:
			_say_the_group_before_its_question(response)
		call(show_method, response)
		_process_active_wars(response)
		return true
	return false


func _render_own_result(response: Dictionary) -> void:
	"""LV-12 (row EP F1): what the ordinary path of `_on_command_result`
	prints for the command itself, printed ahead of a modal that merely rides
	the response (a `result_first` route). The same blocks in the same order —
	the result (Berthier's report, the casualties and strength lines ride
	`_display_result`), the tactical events, the glory attacks, the field
	dispatches — or the refusal line. The tableau stays stashed (BD) and plays
	at the next control return, as it did before; nothing here raises a modal.
	A response carrying no result of its own (no message, no events) adds
	nothing, so a letter riding a bare answer does not print an empty line."""
	if response.get("success", false):
		var own_message = str(response.get("message", "")).strip_edges()
		var own_events = response.get("events", [])
		var has_events = own_events is Array and not own_events.is_empty()
		if own_message == "" and not has_events:
			return
		_display_result(response)
		if response.has("tactical_events"):
			var tactical = response.tactical_events
			if tactical is Array:
				for event in tactical:
					var msg = str(event.get("message", ""))
					if msg != "":
						add_output("[color=#" + Utils.COLOR_INFO + "]" + msg + "[/color]")
					_say_event_voice(event)
		_display_jealousy_attacks(response)
		_show_mild_dispatches(response)
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")
		# Row IC, Session 4 (IC-13): a refused order is answered in his words too
		_say_reply_voices(response)
	add_output("")


func _route_battle_hand_response(response: Dictionary) -> void:
	"""The card of a battle that waits — on the order's own reply, or sent again
	with the refusal of anything else ordered meanwhile."""
	set_input_enabled(false)
	if top_bar and not battle_diorama.is_hand_open():
		top_bar.close_all_screens()
	_diorama_standalone = true     # its Close, at the battle's end, returns control through the one tail
	battle_diorama.show_hand(response.battle_hand)
	if not bool(response.get("success", false)):
		battle_diorama.hand_refused(str(response.get("message", "")))


func _battle_hand_takes(response) -> bool:
	"""For the answers that do not come through `_on_command_result` (an
	objection overruled, the muster's "Commit the Attack"): the same road."""
	if typeof(response) != TYPE_DICTIONARY or not _response_has_battle_hand_route(response):
		return false
	_route_battle_hand_response(response)
	return true


func _on_battle_hand_given(body: Dictionary) -> void:
	api_client.post_battle_hand(body, _on_battle_hand_result)


func _on_battle_hand_result(response) -> void:
	if typeof(response) != TYPE_DICTIONARY:
		battle_diorama.hand_unreached("The answer did not reach the game. " + BATTLE_UNREACHED_HINT)
		return
	# Row FUN, FUN-B4: the battle of the turn his last word decided
	# (`battle_hand_done`) plays on to its end first — whether the reply is the
	# next battle's card (the same turn) or the turn itself — and the reply is
	# handled when its window closes (the next card then opens on a field of its own)
	var done = response.get("battle_hand_done")
	if bool(response.get("success", false)) and done is Dictionary and not (done as Dictionary).is_empty():
		last_battle_diorama = done
		_battle_hand_rest = response
		_diorama_standalone = true
		battle_diorama.hand_final(done)
		return
	if _response_has_battle_hand_route(response):
		_route_battle_hand_response(response)      # the card laid again, or a stop
		return
	var ok: bool = bool(response.get("success", false))
	if not ok and not response.has("action_summary"):
		# the request itself failed (no game reply): the battle still waits — and
		# the window may now be put away (FUNB2-33: a game that had stopped
		# answering held the player in it, with no way out but to quit)
		var said := str(response.get("message", "")).strip_edges().trim_suffix(".")
		battle_diorama.hand_unreached((said + ". " if said != "" else "") + BATTLE_UNREACHED_HINT)
		return
	var tableau = response.get("battle_diorama")
	if ok and tableau is Dictionary and not (tableau as Dictionary).is_empty() \
			and battle_diorama.is_hand_open():
		# his last word is given: the battle plays on in the open window, and
		# what its reply tells is told when the window closes
		last_battle_diorama = tableau
		_battle_hand_rest = response
		_diorama_standalone = true
		battle_diorama.hand_final(tableau)
		return
	# called off, or nothing was waiting: the window goes, and the reply is an
	# ordinary one (its line in the log, control back)
	_close_battle_hand()
	_on_command_result(response)


func _on_put_away_answer(response) -> void:
	"""FUN-B4 (the review): the game's answer once an unreached battle of the turn
	was put away. Its last answer applied: the battle's end, then the turn's report
	(or the next battle's card) — as the lost reply would have brought them. The
	battle still waiting: its window again (nothing else can be ordered). The game
	still silent: control back, as before."""
	if typeof(response) == TYPE_DICTIONARY:
		var done = response.get("battle_hand_done")
		if bool(response.get("success", false)) and done is Dictionary and not (done as Dictionary).is_empty():
			_on_battle_hand_result(response)
			return
		if _response_has_battle_hand_route(response):
			_route_battle_hand_response({"success": true, "battle_hand": response.get("battle_hand")})
			return
	_diorama_standalone = false
	_return_control_to_player()


func _the_hand_battle_was_watched() -> bool:
	"""The window of a battle fought by the player's hand has closed: its reply
	is handled now, as an order's reply — with the battle already seen (it is
	not raised a second time; the log's link still opens it)."""
	if _battle_hand_rest == null:
		return false
	# FUNB2-24, found pressing the real game: the reply carries the battle's
	# tableau TWICE — on the result and on the battle's own event in the log
	# (`event.diorama`, stashed where the log's link is drawn) — and only the
	# first was marked seen, so Close raised the battle and played it again
	# from its first hour. Every copy of it in this reply is marked.
	var rest: Dictionary = (_battle_hand_rest as Dictionary).duplicate(true)
	_battle_hand_rest = null
	var seen = rest.get("battle_diorama")
	if seen is Dictionary:
		_mark_watched(rest, (seen as Dictionary).duplicate())
	# Row FUN, FUN-B4: every battle of the turn he fought by hand — the one just
	# played to its end, and the ones before it — is never raised again (not as
	# the enemy's dramatic attack before his list either)
	var done = rest.get("battle_hand_done")
	if done is Dictionary:
		_mark_watched(rest, (done as Dictionary).duplicate())
	for fought in rest.get("hand_battles", []):
		if fought is Dictionary:
			_mark_watched(rest, (fought as Dictionary).duplicate())
	_diorama_standalone = false
	_on_command_result(rest)
	return true

func _route_objection_response(response: Dictionary):
	if DEBUG_VERBOSE:
		print("5. OBJECTION DETECTED - About to show dialog")
	_show_objection_dialog(response)

func _route_glorious_charge_response(response: Dictionary):
	if DEBUG_VERBOSE:
		print("GLORIOUS CHARGE CONDITION MET")
	_show_glorious_charge_dialog(response)

func _route_capture_choice_response(response: Dictionary):
	_show_capture_choice_dialog(response)


# ── GE-2: the end screen — stash-and-raise (the NA-6b discipline) ───────────
# An ending arrives on the response that stamped it (`ending`: the end-turn
# road, /load, a /command that ended the war — and, after a Fall, EVERY
# response) or only as a cause in the compact list every response carries
# (`game_state.endings`: a Humbled Peace ratified on the settlement road).
# Either way it is STASHED the moment the response arrives —
# `api_client.response_received` sees every 200-OK body before its handler —
# and raised where control would otherwise return, after the whole response
# has rendered (the battle that killed the Emperor plays first; the verdict
# on the reign is the last thing the campaign says). A cause is raised once
# per client session; a world swap adopts the arriving campaign's MARKED
# endings as history (a Verdict from an earlier sitting is not news) and
# keeps only a TERMINAL one to raise (R6: a defeated save loads onto the end
# screen, never onto a silent board).
func _stash_ending(response) -> void:
	if typeof(response) != TYPE_DICTIONARY:
		return
	var ending = response.get("ending")
	if ending is Dictionary and not ending.is_empty():
		_consider_ending(ending)
	var gs = response.get("game_state")
	if not (gs is Dictionary):
		return
	var compact = gs.get("endings")
	if not (compact is Array):
		return
	for row in compact:
		if row is Dictionary and not _ending_known(str(row.get("cause", ""))):
			_request_campaign_end()
			return


func _request_campaign_end() -> void:
	"""The compact list names a cause this client has not shown and the
	response carried no `ending` of its own — ask the record (`GET
	/campaign_end`) for the summary the screen renders. One request in
	flight at a time; the answer raises the card at once if control has
	already come back, else it waits for the next tail."""
	if _ending_fetch_pending or api_client == null or not api_client.has_method("get_campaign_end"):
		return
	_ending_fetch_pending = true
	api_client.get_campaign_end(_on_campaign_end_received)


func _on_campaign_end_received(response) -> void:
	_ending_fetch_pending = false
	if typeof(response) != TYPE_DICTIONARY:
		return
	var rows = response.get("endings", [])
	if not (rows is Array):
		return
	for row in rows:
		if row is Dictionary:
			_consider_ending(row)
	# Control already returned (the handler finished before the wire
	# answered): raise now rather than at a tail that may be a turn away.
	if not pending_ending_queue.is_empty() and command_input.editable and not _is_modal_dialog_open():
		_show_pending_ending()


func _show_pending_ending() -> bool:
	"""Raise the next stashed ending. True when shown — the caller must then
	NOT re-enable input; the card's own signals own it from here
	(`_on_campaign_end_continued` for a marked ending; after the Fall the
	command line never reopens)."""
	if pending_ending_queue.is_empty() or campaign_end == null:
		return false
	var payload = pending_ending_queue.pop_front()
	if not (payload is Dictionary):
		return false
	var cause := str(payload.get("cause", ""))
	if cause != "" and not (cause in _endings_shown):
		_endings_shown.append(cause)
	if bool(payload.get("terminal", false)):
		_campaign_over = true
		_fun4_queue_fit_strip()   # Row FUN, FUN-4: the strip goes with the campaign
		set_input_enabled(false)
		# The scrollback keeps the record beneath the card (R4: the terminal
		# text stays as the fallback surface).
		_show_game_over_screen(_last_game_state_for_ending(), payload)
	else:
		var tier := str(payload.get("tier_title", "")).strip_edges()
		add_output("")
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + str(payload.get("title", "AN ENDING"))
			+ (" — " + tier if tier != "" else "") + "[/color]")
		var cause_line := str(payload.get("cause_line", "")).strip_edges()
		if cause_line != "":
			add_output("[color=#" + Utils.COLOR_INFO + "][i]" + Utils.humanize_nation_keys_in_text(cause_line) + "[/i][/color]")
		add_output("")
	if top_bar:
		# UXR-D4: the Fall leaves the war room — the pinned screen goes too;
		# a marked ending is a card over a campaign that goes on, and the
		# desk keeps its screen beneath it.
		if bool(payload.get("terminal", false)):
			top_bar.close_everything()
		else:
			top_bar.close_all_screens()
	campaign_end.show_ending(payload)
	return true


func _on_campaign_over(response) -> void:
	"""Every road that reads `game_state.game_over` ends here (GE-2): the war
	is over, the command line closes for good (R3), and the ending stamped
	on the response is raised — or, with no ending to raise (a legacy
	world's game over; the scene failed to load), the terminal record
	prints on its own."""
	set_input_enabled(false)
	_campaign_over = true
	_fun4_queue_fit_strip()   # Row FUN, FUN-4: the strip goes with the campaign
	# UXR-D4: the Fall unpins the Side Desk too (the card's road, or the
	# terminal record's when no card can rise).
	if top_bar and top_bar.has_method("close_everything"):
		top_bar.close_everything()
	_stash_ending(response)
	if _show_pending_ending():
		return
	if campaign_end != null and campaign_end.visible:
		return  # already up (a second road reporting the same Fall)
	var gs = response.get("game_state") if response is Dictionary else null
	var ending = response.get("ending") if response is Dictionary else null
	_show_game_over_screen(gs if gs is Dictionary else {}, ending)


func _on_campaign_end_continued() -> void:
	"""A MARKED ending acknowledged — the reign goes on; the tail the card
	interrupted resumes, and anything stashed behind it gets its turn."""
	_return_control_to_player()


func _on_campaign_end_load_requested() -> void:
	"""The Fall: Load a campaign. The card steps aside for the Load dialog
	(layer 101 sits UNDER 122); a cancelled load brings it back
	(`_on_load_cancelled`), and a load swaps the world."""
	_show_load_dialog()


func _adopt_endings_on_world_swap(response) -> void:
	"""A world arrives (Begin, Continue, Load, plain entry): its already-
	stamped MARKED endings are history, not news — adopted as shown. A
	TERMINAL one is left to raise (R6), whether the response carries it as
	`ending` (/load) or only in the compact list (plain entry onto a fallen
	backend), where `_stash_ending` fetches its summary."""
	_endings_shown.clear()
	pending_ending_queue.clear()
	_ending_fetch_pending = false
	_campaign_over = false
	if typeof(response) != TYPE_DICTIONARY:
		return
	var carried := ""
	var ending = response.get("ending")
	if ending is Dictionary:
		carried = str(ending.get("cause", ""))
	var gs = response.get("game_state")
	var compact = gs.get("endings") if gs is Dictionary else null
	if not (compact is Array):
		return
	for row in compact:
		if not (row is Dictionary):
			continue
		var cause := str(row.get("cause", ""))
		if cause == "" or cause == carried or bool(row.get("terminal", false)):
			continue
		_endings_shown.append(cause)


func _show_pending_redemption() -> bool:
	"""Raise a stashed redemption. True when shown — the caller must then NOT
	re-enable input; the redemption dialog's own handler owns that."""
	if pending_redemption_data == null or redemption_dialog == null:
		return false
	if _is_modal_dialog_open():
		return false
	var data = pending_redemption_data
	_show_redemption_dialog(data)
	return true


func _maybe_recover_dropped_redemption() -> void:
	"""Once per turn, ask the backend whether a redemption is still waiting.

	The stash above closes the routes this review measured; this closes the
	ones it did not. The endpoint was written for exactly this and never
	called."""
	if _redemption_recheck_turn == current_turn:
		return
	_redemption_recheck_turn = current_turn
	if pending_redemption or pending_redemption_data != null:
		return
	if api_client == null:
		return
	api_client.get_pending_redemption(_on_pending_redemption_checked)


func _on_pending_redemption_checked(response) -> void:
	if typeof(response) != TYPE_DICTIONARY:
		return
	if not response.get("has_pending", false):
		return
	if pending_redemption or _is_modal_dialog_open():
		return
	_show_redemption_dialog({
		"marshal": response.get("marshal", "Marshal"),
		"trust": response.get("trust", 0),
		"message": response.get("message", ""),
		"options": response.get("options", []),
	})


# ── Row FUN, FUN-B2 — FUNB1-12 (the user, November 28, 2026: "Yes, open it
# first"). The list of the enemy's turn names a battle's result and both sides'
# losses; a dramatic attack on the player's own corps is WATCHED on the field
# before that list is written — after the map has shown the enemy coming, where
# the map plays the turn. The list's own "View the field" then opens it as it
# ended, and the chain does not raise it a second time.

func _phase_battle_opens_first() -> bool:
	"""Open the enemy phase's dramatic battle on the field now. True when it was
	opened: the caller waits for its Close (`_the_battle_is_closed`)."""
	if pending_diorama_data == null or battle_diorama == null or _phase_battle == null \
			or not is_same(pending_diorama_data, _phase_battle):
		return false
	var data = pending_diorama_data
	pending_diorama_data = null
	_phase_battle = null
	_phase_battle_watched = data
	_diorama_standalone = false          # its Close returns to the road that opened it
	set_input_enabled(false)
	battle_diorama.show_diorama(data, true)
	return true


func _list_after_the_battle(enemy_phase: Dictionary, turn: int, digest: Dictionary) -> void:
	"""The list of the enemy's turn — after its dramatic battle, where there is
	one that has not been watched yet. A list that waited behind a battle never
	comes up on another board (a world swapped under the battle hides its
	window without a word: the wait then ends at the NEXT battle closed)."""
	_phase_list_serial += 1
	var serial := _phase_list_serial
	if _phase_battle_opens_first():
		await _the_battle_is_closed()
		if serial != _phase_list_serial:
			return
	_show_enemy_phase_dialog(enemy_phase, turn, digest)


func _show_pending_capture_choice() -> bool:
	"""Raise a capture question stashed out of an end-turn response. True when
	shown — the caller must then NOT re-enable input."""
	if pending_capture_response == null or capture_choice_dialog == null:
		return false
	var stashed = pending_capture_response
	pending_capture_response = null
	_show_capture_choice_dialog(stashed)
	return true


func _on_battle_word_given(command: String) -> void:
	"""A day's chip: an order string is sent down the typed road (the echo, the
	history, the latch) WITH THE TABLE STILL UP; "@word:<word>:<enemy>" POSTs
	/battle_day/word; "@refresh:<enemy>" asks where a day stands that awaits
	his word. The table closes when the answer arrives."""
	if command.begins_with("@refresh:"):
		_refresh_the_day(command.substr("@refresh:".length()))
		return
	if command.is_empty() or _battle_word_in_flight or _chip_command_in_flight:
		if not _battle_word_in_flight:
			_release_the_day_panel()
		return
	var table_up: bool = battle_diorama != null and battle_diorama.visible
	if not table_up and not command_input.editable:
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	_battle_word_in_flight = true
	_chip_command_in_flight = true
	_day_word_sent = true
	_day_followup = null                   # a follow-up never outlives a newer table
	_day_table_held = null
	if table_up and battle_diorama._data is Dictionary:
		_day_table_held = (battle_diorama._data as Dictionary).duplicate(true)
	_retire_line_latches()
	set_input_enabled(false)
	if command.begins_with("@word:"):
		var parts := command.split(":", true, 2)
		var word: String = parts[1] if parts.size() > 1 else ""
		var enemy: String = parts[2] if parts.size() > 2 else ""
		add_output("")
		add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(word.replace("_", " ")) + "[/color]")
		api_client.post_battle_day_word(enemy, word, _on_battle_word_result)
		return
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	AudioManager.play("quill_flick")
	if tutorial_overlay:
		tutorial_overlay.note_sent(command)
	AudioManager.start_scribble()
	api_client.send_command(command, _on_battle_word_result)


func _on_battle_word_result(response) -> void:
	_battle_word_in_flight = false
	_chip_command_in_flight = false
	_park_the_day_table()
	if typeof(response) != TYPE_DICTIONARY:
		_day_word_sent = false
		_on_command_result(response)
		return
	var refused: bool = not bool(response.get("success", false)) and response.get("battle_day") is Dictionary
	_on_command_result(response)
	if refused and str(response.get("message", "")) != "":
		ToastLayer.say(str(response.get("message", "")), "command")   # a refused word is SEEN
	var held = _day_table_held
	var answered: bool = response.get("battle_day") is Dictionary
	# BA3-X22: a question the word raised (the muster's "Commit the Attack?", an
	# objection) is out whether or not its popup is up yet or the response carries the
	# day: the claim on the table is KEPT until the question's own answer arrives
	# (`pending_interrupt` is a Dictionary, and `bool(<Dictionary>)` is no constructor
	# in GDScript: the first cut of this line stopped the handler the moment the
	# muster's question arrived — found by the live walk; the parse check cannot see it)
	var question_out: bool = (response.has("pending_interrupt") and response.pending_interrupt) \
		or str(response.get("state", "")) == "awaiting_player_choice"
	if not answered and not question_out and not _is_modal_dialog_open() and _day_word_sent:
		# the word was not taken and nothing waits on the player: the table as it was
		_day_word_sent = false
		_day_table_held = null
		if held is Dictionary and battle_diorama != null:
			_diorama_standalone = false
			battle_diorama.show_diorama(_day_fresh(held), false)
		return
	if _day_answer_pending and not question_out and pending_diorama_data != null \
			and enemy_phase_dialog != null and enemy_phase_dialog.visible:
		# opened over the enemy phase's list: the chain waits for that dialog's own
		# dismissal, so the table is raised here — and the input held again under it.
		# ONLY the word's own answer (BA3-X22): with the list open the pending table
		# is otherwise the phase's own great battle, waiting for the list's Continue —
		# a word that raised a question re-raised that stale dawn table, purses and
		# chips as they were, and the answer then found a table already up
		var data = pending_diorama_data
		pending_diorama_data = null
		var settled: bool = _day_settled_for != null and is_same(_day_settled_for, data)
		_day_settled_for = null
		_day_answer_pending = false
		_diorama_standalone = false
		battle_diorama.show_diorama(data, not settled)
		set_input_enabled(false)
	if region_panel and region_panel.has_method("refresh_if_open"):
		region_panel.refresh_if_open()


func _open_battle_day(enemy: String) -> void:
	"""The notice's button: the day's table. GET /battle_day, then his last
	clash's tableau (not yet shown) if the server holds one, else the last
	tableau the client holds for this day, else the compact presentation."""
	if api_client == null or _is_modal_dialog_open():
		return
	api_client.get_battle_day(func(response): _on_battle_day_fetched(enemy, response))


func _on_battle_day_fetched(enemy: String, response, again: bool = false) -> void:
	# FUNB6-37's sibling (row FUN, FUN-4): a day whose read was lost is read once
	# more by itself; lost again, a line says so — the press did nothing at all.
	var lost := _read_lost(response)
	if lost != "":
		if not again and api_client != null:
			api_client.get_battle_day(func(answer): _on_battle_day_fetched(enemy, answer, true))
		else:
			ToastLayer.say("The day could not be read, Sire — the answer did not come. Press it again.", "command")
		return
	if not (response is Dictionary) or not bool(response.get("success", false)):
		return
	var days = response.get("days", [])
	if days is Array:
		_remember_days(days)    # every popped tableau is kept, whichever day is picked
	else:
		days = []
	if _is_modal_dialog_open():
		return                  # something else took the screen while the GET was out
	var pick = null
	for d in days:
		if d is Dictionary and str(d.get("enemy", "")) == enemy:
			pick = d
			break
	if pick == null and enemy == "":
		for d in days:
			if d is Dictionary and str(d.get("awaits", "")) == "ours":
				pick = d
				break
	if pick == null:
		ToastLayer.say("That day is over, Sire.", "command")
		_dismiss_day_notice(enemy)
		return
	if battle_diorama == null:
		_say_the_day(pick)
		return
	var key := str(pick.get("enemy", ""))
	var block := _day_plain(pick)
	var tab = pick.get("reply_diorama")
	var data = null
	var settled := false
	if tab is Dictionary and not (tab as Dictionary).is_empty():
		data = (tab as Dictionary).duplicate(true)
	else:
		var base = _day_tables.get(key, null)
		if base == null and last_battle_diorama is Dictionary \
				and (last_battle_diorama as Dictionary).get("day") is Dictionary \
				and str(((last_battle_diorama as Dictionary)["day"] as Dictionary).get("enemy", "")) == key:
			base = last_battle_diorama
		if base is Dictionary:
			data = (base as Dictionary).duplicate(true)
			settled = true
	if data == null:
		_say_the_day(block)
		return
	data["day"] = block
	_diorama_standalone = false
	battle_diorama.show_diorama(data, not settled)


func _show_pending_diorama() -> bool:
	"""Raise a stashed tableau. True when shown — the caller must then NOT
	re-enable input; `_on_battle_diorama_dismissed` owns that."""
	if pending_diorama_data == null and _day_followup != null:
		# BA-3: his clash of the day, on the same table after ours
		pending_diorama_data = _day_followup
		_day_followup = null
		_day_settled_for = null
	if pending_diorama_data == null or battle_diorama == null:
		return false
	var data = pending_diorama_data
	pending_diorama_data = null
	_the_day_raises(data)     # BA5-D2: the table raised is the day's latest
	var settled: bool = _day_settled_for != null and is_same(_day_settled_for, data)
	_day_settled_for = null
	_day_answer_pending = false
	_diorama_standalone = true
	battle_diorama.show_diorama(data, not settled)
	return true


func _day_raise_over_list() -> bool:
	"""BA3-X22: the answer to a word given from a table raised OVER the enemy phase's
	list (the question was answered on another road) is raised on that list at once —
	the chain waits for the list's Continue, and the player is left on a stale table.
	Only the list stands behind it (no other modal), the input stays held."""
	if not _day_answer_pending or pending_diorama_data == null or battle_diorama == null \
			or battle_diorama.visible or enemy_phase_dialog == null or not enemy_phase_dialog.visible:
		return false
	for entry in dialog_manager._dialogs.values():
		if entry.modal and entry.node and entry.node.visible \
				and entry.node != enemy_phase_dialog and entry.node != battle_diorama:
			return false
	var data = pending_diorama_data
	pending_diorama_data = null
	_day_answer_pending = false
	var settled: bool = _day_settled_for != null and is_same(_day_settled_for, data)
	_day_settled_for = null
	_diorama_standalone = false
	_the_day_raises(data)     # BA5-D2
	battle_diorama.show_diorama(data, not settled)
	set_input_enabled(false)
	return true


func _on_battle_diorama_dismissed():
	if not _day_parking and _the_hand_battle_was_watched():
		return  # row FUN, FUN-B2: the battle's own reply is handled now, and owns the return of control
	# Row FUN, FUN-B4 (the review): the window of a battle of the turn was put away
	# while its answer had not reached the game — which may still have applied it,
	# and the turn with it. Ask once what stands; that answer returns control.
	if not _day_parking and battle_diorama != null and battle_diorama.has_method("take_put_away"):
		var put_away: String = battle_diorama.take_put_away()
		if put_away.begins_with("turn-"):
			api_client.post_battle_hand({"action": "look", "battle_id": put_away}, _on_put_away_answer)
			return
	_say_the_goals_held()   # row FUN, FUN-B1: what the battle won is told once it is watched
	if _day_parking:
		return  # BA3-X22: a silent park, not a dismissal
	if not _diorama_standalone:
		# BA3-X22: opened over another surface (the enemy phase's list, the log): his
		# clash, when one follows ours, comes up on the same road — nothing else
		# would raise it from here (the raise chain waits behind the surface below)
		if _day_followup != null and battle_diorama != null and not battle_diorama.visible:
			var next_tab = _day_followup
			_day_followup = null
			_day_answer_pending = false
			_day_settled_for = null
			_the_day_raises(next_tab)     # BA5-D2
			battle_diorama.show_diorama(next_tab, true)
			if enemy_phase_dialog != null and enemy_phase_dialog.visible:
				set_input_enabled(false)
		return  # opened over another surface (enemy dialog / terminal link)
	if _battle_word_in_flight:
		return  # BA-3: a day's word is on the wire; its answer owns the return of control
	_diorama_standalone = false
	# PC15-10 B4b (F9): the one tail — the ending, the capture question, the
	# Proclamation, the letter-book, the redemption, a deferred hard stop, the
	# petition and the next queued question, in that order. S14G-X74: the
	# tableau's own Esc ends HERE, and the tail lets an empty line go.
	_return_control_to_player()


func _on_output_meta_clicked(meta) -> void:
	var meta_str := str(meta)
	# Session UI-4: the folded boot help's "▸ every command" — the whole list
	# printed below, at the log's end (a log is appended to, never rewritten).
	if meta_str == BOOT_HELP_META:
		_print_boot_help(true)
		return
	# Row FUN, FUN-4: the report's door in the log — the Dispatch screen (R).
	if meta_str == DISPATCH_DOOR_META:
		_open_the_dispatch()
		return
	if meta_str == "diorama:last" and last_battle_diorama != null:
		_diorama_standalone = false
		# A re-view renders the settled final frame instantly (eval §7 Q1 —
		# the Replay button inside runs the sequence again on demand).
		battle_diorama.show_diorama(_day_fresh(last_battle_diorama), false)   # BA-3: no stale chips
		return
	# WO-D2/G1: Berthier's redirect line carries the door itself — the
	# link opens the Cabinet exactly as F1 does, same modal guard.
	if meta_str == "cabinet:open":
		if not _is_modal_dialog_open():
			_open_diplomacy_wizard()
		return
	# S14D-X3 (October 23, 2026): the dispatch's law line carries a door to
	# the eighth book — the same door T then 8 opens, same modal guard.
	if meta_str.begins_with("ledger:"):
		_on_tutorial_open_ledger(int(meta_str.substr("ledger:".length())))
		return
	# Row BA, BA-3 (K12): the end-turn gate's "Take the field" for a day that awaits.
	if meta_str.begins_with("dayopen:"):
		if not _is_modal_dialog_open():
			_open_battle_day(meta_str.substr("dayopen:".length()))
		return
	# Row PW: the end-turn gate's "Take <province>" for a corps standing on it.
	if meta_str.begins_with("pwtake:"):
		_pw_take_where_he_stands(meta_str.substr("pwtake:".length()))
		return
	# Row BA, BA-3: a day's chip written into the log (the compact presentation).
	if meta_str.begins_with("day:"):
		var day_command := meta_str.substr("day:".length())
		if not _day_chip_live(day_command):
			ToastLayer.say("That word has passed, Sire.", "command")
		elif not _is_modal_dialog_open():
			_on_battle_word_given(day_command)
		return
	# SR-5r RF-4b: a terminal chip carries its full typed order (the
	# forecast's "repeal X instead") — the ledger's chip road, same latch.
	if meta_str.begins_with("do:"):
		var chip_command = meta_str.substr("do:".length())
		if chip_command != "" and not _is_modal_dialog_open():
			_on_naval_command(chip_command)
		return

func _show_pending_proclamation() -> bool:
	"""Show a stashed Proclamation. True when shown — the caller must then
	NOT re-enable input; `_on_proclamation_dismissed` owns that."""
	if pending_proclamation_data == null or proclamation_popup == null:
		return false
	var data = pending_proclamation_data
	pending_proclamation_data = null
	proclamation_popup.show_proclamation(data)
	return true

func _on_marshal_petition_deferred():
	"""CA9 row 3 / A1 — the player chose "Later".

	There is no answer to send: the backend never popped the petition, so it
	re-surfaces next turn exactly as the dialog's header promises. All this
	owes is control, which the route that showed the card deliberately did
	not return — through the one tail (PC15-10 B4b), so anything stashed
	behind the petition still gets its turn.
	"""
	_return_control_to_player()


func _on_proclamation_dismissed():
	# A second formation on the same tick queues behind the first; the one
	# tail raises it (PC15-10 B4b).
	_return_control_to_player()


func _return_control_to_player() -> void:
	"""The single tail EVERY control-returning seam must end with.

	PC15-10 B4b (F9): it raises through `_raise_pending_surfaces()` — the one
	chain, in one order — and only when nothing is waiting does it hand the
	terminal back. (The Proclamation was hung off this tail first, NA-6b:
	formations are triggered by conquest, i.e. by marshals under standing
	orders, the case that populates `strategic_reports`.)
	"""
	# UXR-D4: the chain has settled (or waits on a surface it raised) — a
	# pinned screen re-reads the new state.
	_queue_pinned_refresh()
	# Row PW: an autosave toast held for a report that never stood is said now.
	if _pw_toast_after_report != "" and (enemy_phase_dialog == null or not enemy_phase_dialog.visible):
		ToastLayer.say(_pw_toast_after_report, "letter")
		_pw_toast_after_report = ""
	_say_the_day_later()   # BA-3: the day as a typed word left it, after the reply
	if _day_raise_over_list():
		return   # BA3-X22: the answer's table, over the enemy phase's list
	if _raise_pending_surfaces():
		return
	_say_the_goals_held()   # row FUN, FUN-B1: nothing was raised — nothing is held back
	_maybe_recover_dropped_redemption()
	set_input_enabled(true)
	command_input.grab_focus()
	# S14G-X74 (Pre-Deploy S14h part 2, October 26, 2026): a picture or pop-up
	# closed by its OWN Esc handler (the battle tableau, the enemy-phase dialog,
	# the strategic reports, the Proclamation, the letter-book, a marked ending)
	# never reaches `_escape_closes_topmost` - it ends here, and the grab above
	# put the caret back: the next bare T typed a "t" (diplomacy #14). The tail
	# lets the empty line go again when the Esc key itself is still down.
	_release_empty_line_after_esc()


func _show_pending_deferred_dialogue() -> bool:
	"""Raise a stashed hard stop through the ordinary dialogue route. True when
	a route took it — the popup's own handler then re-enables input."""
	if pending_deferred_dialogue == null:
		return false
	var dialogue = pending_deferred_dialogue
	pending_deferred_dialogue = null
	var synthetic = {"success": true, "diplomatic_dialogue": dialogue}
	return _route_response_ui(synthetic, _post_hud_response_routes)

func _show_pending_envoy_digest() -> bool:
	"""Raise the letter-book. True when raised — the caller must then NOT
	re-enable input; `_on_mailbox_panel_closed` owns that.

	Latched per turn. The payload is derived fresh on EVERY response, so
	without the latch a closed panel would re-open on the very next one —
	the infinite-modal shape this review already found and fixed once."""
	if _pending_envoy_digest_turn < 0 or mailbox_panel == null:
		return false
	if _pending_envoy_request_active or mailbox_panel.visible or _is_modal_dialog_open():
		return false
	_envoy_digest_shown_turn = _pending_envoy_digest_turn
	_pending_envoy_digest_turn = -1
	_pending_envoy_request_active = true
	AudioManager.play("mail_call")  # the letter-book arrives
	# Fetched rather than rendered from the stash: the panel lists EVERY
	# pending envoy, so a great-power letter waiting behind the small courts
	# stays visible and one click from being opened in full.
	api_client.get_mailbox(_on_mailbox_list_result)
	return true

func _route_incoming_settlement_offer_response(response: Dictionary):
	var dialogue = response.get("incoming_settlement_offer", {})
	if typeof(dialogue) != TYPE_DICTIONARY or dialogue.is_empty():
		dialogue = response.get("diplomatic_dialogue", {})
	if proposal_confirm_popup != null and dialogue is Dictionary and dialogue.size() > 0:
		set_input_enabled(false)
		proposal_confirm_popup.show_dialogue(dialogue)

func _show_confirm_dialogue_from_response(response: Dictionary, missing_message: String):
	# SC-5 reversal commit 2 (Slice G1): the incoming-offer payload is
	# delivered via the dedicated `incoming_settlement_offer` response
	# key + popup route, not as a generic `diplomatic_dialogue`
	# fallback. This helper only inflates explicit
	# `diplomatic_dialogue` payloads.
	var dialogue = response.get("diplomatic_dialogue", {})
	if proposal_confirm_popup and dialogue is Dictionary and dialogue.size() > 0:
		set_input_enabled(false)
		# PC-F34 (S13e part 1): a refused action that re-mounts its dialogue
		# carries the refusal onto the re-mount on THIS road too (the
		# pending-envoy re-open) — the feasibility card's "Propose these
		# terms" was refused and the unchanged card came back in silence.
		if not bool(response.get("success", true)):
			var err_text = str(response.get("error_display", response.get("message", "")))
			if err_text != "":
				dialogue = dialogue.duplicate(true)
				dialogue["transient_error_display"] = err_text
		proposal_confirm_popup.show_dialogue(dialogue)
	else:
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + missing_message + "[/color]")

func _route_clarification_response(response: Dictionary):
	_show_clarification_popup(response)

func _route_interrupt_response(response: Dictionary):
	_show_interrupt_popup(response.pending_interrupt)

func _route_redemption_response(response: Dictionary):
	if response.success:
		_display_result(response)
	_show_redemption_dialog(response.redemption_event)


func _on_command_result(response):
	"""Handle command execution result."""
	# Row IC, directives: the line typed for THIS reply (the requests go one at
	# a time), handed to the list reader below and nowhere else.
	var typed_line := _directive_typed_line
	_directive_typed_line = ""
	_pw_shut_the_stack_list()
	# NA-6b: stash a Proclamation BEFORE any routing or early return — the
	# backend already popped it off the PopupQueue, so anything that drops
	# the response here loses the moment permanently (the formation latch
	# never re-fires it).
	# UXR-D4 (Pre-Deploy S12b): a screen pinned at the Side Desk re-reads
	# once this response is handled (deferred, so every route — early
	# returns included — reaches it; coalesced with the end-turn tail's).
	_queue_pinned_refresh()
	_readback_forget()   # Session UI-6: every /command answer ages the readings held
	# Row PW: the peace table stayed on the screen through a press; if this
	# answer brings no restage of it (handled below, in this same call), the
	# table closes once the answer has been routed.
	# (The review, PW-R22: only when this answer IS the table's own — any
	# other command's reply arriving meanwhile shut the table early.)
	if _pw_table_answer_due and proposal_confirm_popup != null \
			and proposal_confirm_popup.has_method("restage_answered"):
		_pw_table_answer_due = false
		proposal_confirm_popup.restage_answered.call_deferred()
	_pw3_note_take_back(response)   # row PW part 3: whether the last order can still be taken back
	if typeof(response) == TYPE_DICTIONARY:
		_forget_unreadable_command(response)  # CX-7
		# Session UI-5: the autosave at the turn's start is announced.
		if bool(response.get("autosaved", false)):
			var saved_line := "Autosaved · " + str(response.get("autosave_label", ""))
			# Row PW: the turn's report opens under the toast's place — its
			# title read "EN[Autosaved · Early October 1805]N 1". The toast
			# waits for the report to be put away (`_pw_after_the_report`).
			var report_follows: bool = response.has("enemy_phase") and (
				not _enemy_phase_is_quiet_fog(response.get("enemy_phase"))
				or _pw_digest_has_news(_pw_digest_of(response)))
			if report_follows:
				_pw_toast_after_report = saved_line
			else:
				ToastLayer.say(saved_line, "letter")
		# PC15-10 B4b (F9): every deferred surface this response carries is
		# stashed through ONE chokepoint, BEFORE any routing or early return.
		_day_say_later = null   # BA-3: a day left unsaid by an earlier answer is not this one's
		_stash_pending_surfaces(response)
		# C1 (the release build): the once-per-session Smarter Parsing notice
		# (the live parser failed; the offline parser read the order). Printed
		# BEFORE routing — an early-returning route must not swallow a line
		# the backend will not say twice.
		var _parser_notice = response.get("parser_notice", null)
		if _parser_notice is String and _parser_notice != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]" + _parser_notice + "[/color]")
		# SF-CMD-1 W3 (Oct 3, 2026): "reward Lannes" — the Reward desk's answer
		# prints below, and his Reward dialog opens on the key the desk sets.
		var _reward_for = response.get("open_reward_for", null)
		if _reward_for is String and _reward_for != "":
			call_deferred("_open_reward_for_marshal", _reward_for)
		# Row PW (the first playtest: "sometimes they enter enemy land without
		# taking it"): a corps that entered a province and did not take it —
		# the reason is SEEN (a notice over the map), not only printed; the
		# order that would take it waits in the ↳ slot (`remedy_command`).
		var _ground = response.get("ground", null)
		if _ground is Dictionary and str(_ground.get("line", "")).strip_edges() != "":
			var _said := str(_ground.get("line", "")).strip_edges()
			ToastLayer.say("Not taken — " + _said, "command")
		# RE-2 (docs/RECURRING_EVENTS_SPEC.md §12b.2): the answer beat — the
		# seal presses on the backend's OWN word that a letter of state was
		# answered (`moment_answered`, written by `moments.answer` on success
		# alone; a refusal carries `diplomatic_dialogue` instead and never
		# reaches this key), on a slip under the top bar's layer. Not Now
		# writes no such key: no slip, no seal, no sound.
		var _sealed = response.get("moment_answered", null)
		if _sealed is Dictionary and incoming_proposal_popup != null \
				and incoming_proposal_popup.has_method("play_answer_beat"):
			# RE5-3 (RE-5's Mode C walk, November 2, 2026): the slip under the
			# top bar's layer (75) sat BENEATH the dialog layers (101–123), so
			# a court's envoy promoted into the popup on the same response
			# covered the seal (Hesse's pact over the Marine's apostille). The
			# slip rides the scale card's EXISTING layer (125 — above every
			# dialog, always visible; only the card inside it hides); the top
			# bar stays the fallback. Never a CanvasLayer.new() for the beat.
			var _beat_parent = _scale_card_layer
			if _beat_parent == null or not is_instance_valid(_beat_parent):
				_beat_parent = top_bar
			incoming_proposal_popup.play_answer_beat(str(_sealed.get("answer", "")), _beat_parent)
		# POSITION 7: observe-only — the School of War reads every response
		# ahead of routing so an early-returning route (objection, capture)
		# still reaches the tutor. NEVER a _post_hud_response_routes entry
		# (that is the documented end-turn-tail soft-lock).
		if tutorial_overlay:
			tutorial_overlay.observe(response)

	# ═══════════════════════════════════════════════════════════
	# DEBUG TRACE: Exact step-by-step debugging
	# ═══════════════════════════════════════════════════════════
	if DEBUG_VERBOSE:
		print("\n" + "=".repeat(60))
		print("1. GOT RESPONSE: ", response)
		print("=".repeat(60))
		print("2. HAS 'state' key: ", response.has("state"))
		print("2b. HAS 'awaiting_player_choice' key: ", response.has("awaiting_player_choice"))
		if response.has("state"):
			print("3. STATE VALUE: ", response.state)
			print("3b. STATE == 'awaiting_player_choice': ", response.state == "awaiting_player_choice")
		print("3c. response.success: ", response.get("success", false))
		print("=".repeat(60) + "\n")

	# Cache response for post-popup war panel refresh (Fix 1)
	_last_command_response = response

	# GT-Slice-4: the settlement editor error-remount hooks are retired. A
	# failed settlement action re-attaches the dialogue + error_display
	# (CH-5), so the proposal_confirm route below re-mounts the PROPOSE /
	# REVIEW popup with the failure rendered (transient_error_display).
	if _route_response_ui(response, _pre_hud_response_routes):
		return  # Don't re-enable input or continue processing

	_sync_response_hud(response)
	if response.has("settlement_draft_notices") and response.settlement_draft_notices is Array:
		var _said_notices: Array = []   # row PW part 2: the same sentence is said once
		for notice in response.settlement_draft_notices:
			if notice is Dictionary:
				var notice_text = str(notice.get("message_display", "Your peace draft was dropped when the turn ended."))
				if _said_notices.has(notice_text):
					continue
				_said_notices.append(notice_text)
				add_output("[color=#" + Utils.COLOR_INFO + "]" + notice_text + "[/color]")

	# Priority 3: Coalition Declaration Popup (Session 8C)
	# Informational-only coalition declarations now route through the notice rail.

	# Check for capture choice (Phase 6.2.E: Plunder or Secure)
	# Check for load dialog request (Phase 6: Save/Load)
	if response.has("show_load_dialog") and response.show_load_dialog:
		_show_load_dialog()
		# Don't return - still show the save list message in terminal

	# Priority 6.25: Proposal Result Popup (PL-5A - proposal outcome)
	# Informational-only proposal results now route through the notice rail.

	# LV-12: a modal riding this response (a `result_first` route) waits
	# behind the command's own result.
	if _route_response_ui(response, _post_hud_response_routes, _render_own_result):
		# (row PW part 2, the review: a window that answers the end of a turn
		# first leaves no telling to run — the played board finishes itself,
		# `map_renderer_base.PLAY_SELF_FINISH_S`)
		_pw_replay_board = {}
		return  # Don't re-enable input until choice made

	# Re-enable input
	set_input_enabled(true)

	# Row IC, directives: a reply that is the LIST of an order to several corps
	# (`directive`, nothing carried out) stands on the card — nothing is
	# printed but the reason a list was drawn again.
	if _directive_reply(response, typed_line):
		return

	# Settlement reopen signal: backend asks the UI to re-open the settlement
	# review (e.g. after a stale active_pair_changed / proposer_leader_changed,
	# after Revise Terms, or after accepting an incoming offer with no war_id).
	# Acted on regardless of success because the helper paths return success=False
	# but still hand back a reopen_target.
	if bool(response.get("must_reopen", false)):
		var reopen_target = response.get("reopen_target", {})
		if typeof(reopen_target) == TYPE_DICTIONARY:
			var rt_war_id = str(reopen_target.get("war_id", ""))
			var rt_nation = str(reopen_target.get("target_nation", reopen_target.get("nation", "")))
			if rt_war_id != "" and rt_nation != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]Reopening settlement review for " + rt_nation + "…[/color]")
				_on_war_settlement_clicked(rt_war_id, rt_nation)
				return
		add_output("[color=#" + Utils.LOG_ALARM + "]Settlement review needs to reopen, but the backend did not provide a valid target.[/color]")
		set_input_enabled(true)
		command_input.grab_focus()
		return

	if response.has("recovery_route") and response.recovery_route is Dictionary:
		# SC-29 / G2-Slice-7 pair-scoped substitute CTAs return a
		# recovery_route with surface=proposal_confirm together with a
		# fresh diplomatic_dialogue. _route_settlement_recovery_route
		# only knows war_detail and settlement_history; if we return
		# early for proposal_confirm the new proposal popup never opens
		# and the player is left with no clickable target. Restrict the
		# early-return to surfaces the helper actually handles, and let
		# proposal_confirm fall through to the normal diplomatic_dialogue
		# route below.
		var rr_surface = str(response.recovery_route.get("surface", response.recovery_route.get("target", "")))
		if rr_surface in ["war_detail", "settlement_history"]:
			_process_active_wars(response)
			_route_settlement_recovery_route(response.recovery_route)
			return

	if response.success:
		# Format and display result based on event type
		_display_result(response)

		# Display tactical events (supply attrition, occupation updates)
		if response.has("tactical_events"):
			var events = response.tactical_events
			if events is Array:
				for event in events:
					var msg = str(event.get("message", ""))
					if msg != "":
						add_output("[color=#" + Utils.COLOR_INFO + "]" + msg + "[/color]")
					_say_event_voice(event)

		# Row FUN, FUN-4: the turn's report opens on its head (five lines at
		# most); a system that woke with no head to carry it says so here.
		var wyw_head := _turn_head_of(response)
		_fun4_say_what_woke(wyw_head, response)

		# Check for enemy phase (from end_turn)
		# NOTE: No total_actions > 0 gate — a payload that arrives is shown,
		# except (S14G-27) the `fog_only` phase with no war/truce court, which
		# `_enemy_phase_is_quiet_fog` turns into one terminal line below. The
		# backend sends no payload at all for a phase with nothing in it, so
		# the dialog's "No enemy actions this turn." arm is only the fallback
		# for a hand-built payload.
		# ═══ PT-F1: the autonomous glory attacks ═══
		# Rendered BEFORE the enemy phase, which is the order they were
		# fought in (`turn_manager.end_turn` fires them, then the enemy
		# answers). Reuses `_display_battle_result` deliberately: that is
		# the render chokepoint where the "⚔ View the field" link and the
		# diorama stash live, structurally inseparable since BD §14.1 —
		# so the marquee beat of the Jealousy system gets the same
		# treatment as any battle the player ordered himself.
		_display_jealousy_attacks(response)

		# Row PW: something of the player's changed while the turn turned and
		# the phase carries nothing he may see (the fog hid every move, or no
		# court moved in his sight): it is still SAID — a province is never
		# lost in silence. The review (PW-R20): said in the log, with the map's
		# flash, never as a report window the client raises by itself — the
		# server defers the turn's other popups only behind a phase it sent,
		# and a window raised here stood over (or under) them.
		var wyw := _pw_digest_of(response)
		var wyw_news := _pw_digest_has_news(wyw)
		if (wyw_news or _head_has_lines(wyw_head)) and not response.has("enemy_phase"):
			_pw_say_the_digest(wyw, wyw_head)
		if response.has("enemy_phase"):
			# S14G-27 (Pre-Deploy S14h part 2, October 26, 2026): a phase of
			# fog alone that names no court at war with France or in a truce
			# with her is ONE terminal line - not a blocking box the player
			# clicked through every turn at peace. The dismissal flow runs
			# at once (mild dispatches, game over, reports, the dispatch,
			# the control-return tail), exactly as if Continue were pressed.
			if not wyw_news and not _head_has_news(wyw_head) and _enemy_phase_is_quiet_fog(response.enemy_phase):
				_print_quiet_fog_lines(response.enemy_phase)
				set_input_enabled(false)   # as the box does: the tail returns control
				pending_enemy_phase_response = response
				_on_enemy_phase_dismissed()
				return
			if DEBUG_VERBOSE:
				print("ENEMY PHASE DETECTED - showing dialog")
			# Close screens before showing modal (avoid stale screen behind dialog)
			if top_bar:
				top_bar.close_all_screens()
			set_input_enabled(false)  # Disable input until dismissed
			# Use turn_ended (the turn enemy actually acted on) not action_summary.turn
			# (which is already incremented by advance_turn)
			var turn = current_turn
			if response.has("turn_ended") and response.turn_ended != null:
				turn = int(response.turn_ended)
			elif response.has("action_summary"):
				turn = int(response.action_summary.get("turn", current_turn))
			pending_enemy_phase_response = response  # Store for post-enemy-phase flow
			# Row FUN, FUN-B2 (FUNB1-12, the user's "Yes, open it first"): a
			# dramatic enemy attack on the player's corps — `pending_diorama_data`,
			# stashed off this phase — is watched on the field BEFORE the list
			# that names its result is written (`_list_after_the_battle`; where
			# the map plays the turn, after its march and before its plaques).
			if not _pw_replay_board.is_empty():
				_pw_play_then_report(response.enemy_phase, turn, wyw)   # the report opens when the map has shown it
			elif pending_diorama_data != null and _phase_battle != null:
				_list_after_the_battle(response.enemy_phase, turn, wyw)
			else:
				_show_enemy_phase_dialog(response.enemy_phase, turn, wyw)
			_update_war_panel_visibility()
			return  # Don't re-enable input until dialog dismissed

		# V2a: Show MILD dispatches when no enemy phase dialog
		_show_mild_dispatches(response)

		# Check for strategic reports (when no enemy phase dialog)
		if response.has("strategic_reports") and not response.strategic_reports.is_empty():
			set_input_enabled(false)
			pending_strategic_response = response
			_show_strategic_reports(response)
			return  # Don't re-enable input until reports dismissed

		# Check for game over
		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				_on_campaign_over(response)  # GE-2: the end screen (the terminal text is its fallback)
				return  # Don't auto-focus input

		# Morning Dispatch — displayed last, right before player gets control
		_show_pending_dispatch()

	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")
		# Row IC, Session 4 (IC-13): a REFUSED order is answered too (the man
		# who follows orders to the letter, asked to act on his own)
		_say_reply_voices(response)

	# N4i: Update war status HUD on every response
	_process_active_wars(response)

	add_output("")

	# PC15-10 B4b (F9): the ONE control-return tail. It raised five of the
	# nine deferred surfaces here — the deferred hard stop, the petition, the
	# capture question and the next queued marshal question were never
	# raised from a command's own tail.
	_return_control_to_player()

# ════════════════════════════════════════════════════════════════════════════
# PC15-10 B4b (PETITION_POPUP_REVISIT_SPEC §4 F9): the stash-and-raise
# discipline as ONE chokepoint.
#
# Nine surfaces are deferred rather than routed. The backend has already
# popped them, or they ride an end-turn response whose route table would
# swallow the report, so a response that drops one loses it for good. Each is
# STASHED the moment a response arrives and RAISED where control would
# otherwise return. The discipline had grown surface by surface: eight
# stashers called from five ingests, only two of ~fourteen control-return
# tails running the full chain, the objection and charge answers dropping a
# capture question the backend had sent, the interrupt handler's redemption
# arm throwing away the other marshals' questions, and a Load keeping the old
# campaign's stashes (its relayed order was typed into the new command line).
# ════════════════════════════════════════════════════════════════════════════

func _stash_pending_surfaces(response) -> void:
	"""Stash every deferred surface a response carries, in one place. Called by
	every response ingest BEFORE any routing or early return."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	_stash_proclamation(response)
	_stash_envoy_digest(response)
	_stash_diorama(response)  # BD
	_stash_redemption(response)  # PT-B1
	_stash_battle_day(response)  # BA-3: the day's points
	_stash_deferred_dialogue(response)  # FA slice 3 review round
	_stash_petition(response)  # FA slice 6 (FA-5)
	_stash_relay(response)  # CR-7-3
	_stash_understood(response)  # row IC, Session 2 (IC-8)
	_stash_remedy(response)  # CF-4
	_stash_ending(response)  # GE-2


func _raise_pending_surfaces() -> bool:
	"""THE raise chain, in its canonical order: the battle tableau (the
	freshest moment), the ending (the Fall after the battle that dealt it),
	the capture question (the town just taken asks what to do with it), the
	Proclamation (a nation born of that capture), the letter-book, the
	audience a route discarded, a deferred hard stop, the marshal petition,
	then the next queued marshal question. True when a surface took the flow —
	its own handler returns control through `_return_control_to_player()`
	again.

	Nothing is raised over an open modal (every chain dialog hides before it
	signals, so a dismissal handler always passes this guard). When one IS
	open the stash waits for the next control return and this answers false,
	so control is handed back exactly as before: a modal the player opened
	while a request was in flight — the pause menu, the Cabinet, a war's
	detail — never calls this tail when it closes, so a tail that waited on it
	would lock the command line for good."""
	if _is_modal_dialog_open():
		return false
	if _show_pending_diorama():
		return true  # BD: _on_battle_diorama_dismissed
	if _show_pending_ending():
		return true  # GE-2: the end screen's own signals
	if _show_pending_capture_choice():
		return true  # the capture handler
	if _show_pending_proclamation():
		return true  # _on_proclamation_dismissed
	if _show_pending_envoy_digest():
		return true  # _on_mailbox_panel_closed
	if _show_pending_redemption():
		return true  # PT-B1: the redemption dialog's handler
	if _show_pending_deferred_dialogue():
		return true  # FA slice 3 review round: the popup's own handler
	if _show_pending_petition():
		return true  # FA slice 6 (FA-5): the petition dialog's handlers
	if not interrupt_queue.is_empty():
		# FA slice 3 review round (R2-F5): the second marshal's question
		# never waits a whole turn.
		_process_next_interrupt()
		return true
	return false

func _show_pending_dispatch():
	"""Display pending morning dispatch if any, then clear it.

	The last thing printed before the player gets control back. PC15-10 B4b
	(F9): the capture question it used to raise from here now rides the one
	raise chain (`_raise_pending_surfaces`), right after the tableau and the
	ending — every caller ends in `_return_control_to_player()`, and raising
	it here let that tail stack other modals over the capture dialog and
	re-enable the command line beneath it.
	"""
	if pending_dispatch_data != null:
		if _dispatch_told_by_the_head:
			# Row FUN, FUN-4 "the turn diet": the log printed the report's five
			# lines and the door to the Dispatch screen; the camp still wakes.
			AudioManager.play("reveille")
		else:
			_display_morning_dispatch(pending_dispatch_data)
		_dispatch_told_by_the_head = false
		pending_dispatch_data = null

func _show_game_over_screen(game_state: Dictionary, ending = null):
	"""The terminal record of an ending, printed to the scrollback — and the
	FALLBACK surface when the end screen itself cannot be raised (GE-2).

	De-legacied (GAME_END_SPEC R4): the ending's own register title and cause
	line lead — no French-only heading; the figures are the ending's summary
	(`game_end.screen_payload`, the same payload the card renders), never a
	hard-coded thirteen-province board; with no summary at all (a legacy
	world's game over) it prints what `game_state` carries and claims no
	more."""
	set_input_enabled(false)

	var summary: Dictionary = {}
	if ending is Dictionary and ending.get("summary") is Dictionary:
		summary = ending.get("summary")
	var is_victory := str(game_state.get("victory", "defeat")) == "victory" \
		or (ending is Dictionary and str(ending.get("kind", "")) == "victory")
	var heading_color = Utils.COLOR_GOLD if is_victory else Utils.COLOR_ERROR
	var title := ""
	if ending is Dictionary:
		title = str(ending.get("title", "")).strip_edges()
	if title == "":
		title = "THE EMPIRE TRIUMPHANT" if is_victory else "THE FALL OF THE EMPIRE"

	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("[center][color=#" + heading_color + "][b]" + title + "[/b][/color][/center]")
	if ending is Dictionary:
		var date_bits: Array = []
		var cal := str(ending.get("calendar_label", "")).strip_edges()
		if cal != "":
			date_bits.append(cal)
		var turn := int(ending.get("turn", 0))
		if turn > 0:
			date_bits.append("turn " + str(turn))
		if not date_bits.is_empty():
			add_output("[center][color=#" + Utils.COLOR_INFO + "]" + " · ".join(date_bits) + "[/color][/center]")
		var cause := str(ending.get("cause_line", "")).strip_edges()
		if cause != "":
			add_output("[center][color=#" + Utils.COLOR_INFO + "][i]" + Utils.humanize_nation_keys_in_text(cause) + "[/i][/color][/center]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("")

	add_output("[color=#" + Utils.COLOR_GOLD + "]         THE RECORD[/color]")
	if not summary.is_empty():
		var totals = summary.get("totals", {})
		if not (totals is Dictionary):
			totals = {}
		var held := int(summary.get("provinces_held", 0))
		var total := int(summary.get("total_regions", 0))
		if total > 0:
			add_output("[color=#" + Utils.COLOR_INFO + "]The realm at the end: " + Utils.plural(held, "province") + " of " + str(total) + ".[/color]")
		add_output("[color=#" + Utils.COLOR_INFO + "]Battles fought: " + str(int(totals.get("battles_fought", 0)))
			+ " — won " + str(int(totals.get("battles_won", 0))) + ", lost " + str(int(totals.get("battles_lost", 0))) + ".[/color]")
		add_output("[color=#" + Utils.COLOR_INFO + "]Men lost: " + _format_number(int(totals.get("men_lost", 0)))
			+ " · men inflicted: " + _format_number(int(totals.get("men_inflicted", 0))) + ".[/color]")
		add_output("[color=#" + Utils.COLOR_INFO + "]Provinces taken: " + str(int(totals.get("provinces_taken", 0)))
			+ " · lost: " + str(int(totals.get("provinces_lost", 0)))
			+ " · coalitions faced: " + str(int(totals.get("coalitions_faced", 0))) + ".[/color]")
		var verdict = summary.get("verdict", {})
		if verdict is Dictionary and str(verdict.get("closing", "")) != "":
			add_output("[color=#" + Utils.COLOR_OBSERVATION + "]" + str(verdict.get("closing")) + "[/color]")
	else:
		# No summary: a legacy world's game over. Say only what the state says.
		var final_turn = int(game_state.get("turn", current_turn))
		add_output("[color=#" + Utils.COLOR_INFO + "]Campaign duration: " + Utils.plural(final_turn, "turn") + ".[/color]")
		if game_state.has("regions_controlled"):
			var held_line := "Provinces held: " + str(int(game_state.get("regions_controlled", 0)))
			if int(game_state.get("total_regions", 0)) > 0:
				held_line += " of " + str(int(game_state.get("total_regions", 0)))
			add_output("[color=#" + Utils.COLOR_INFO + "]" + held_line + ".[/color]")
		add_output("[color=#" + Utils.COLOR_INFO + "]Imperial treasury: " + _format_number(int(game_state.get("gold", gold))) + " gold.[/color]")
	add_output("")

	if ending is Dictionary and bool(ending.get("terminal", false)):
		add_output("[center][color=#" + Utils.COLOR_INFO + "]The campaign is over. Load another, or return to the Main Menu.[/color][/center]")
	elif is_victory:
		add_output("[center][color=#" + Utils.COLOR_GOLD + "]Vive l'Empereur![/color][/center]")
	else:
		add_output("[center][color=#" + Utils.COLOR_INFO + "]The war is over.[/color][/center]")
	add_output("")


func _sync_response_hud(response: Dictionary):
	"""Apply HUD updates before popup early-returns short-circuit the handler."""
	# DDB-13: the projected net rides every response (null when unknown).
	if response.get("gold_projected_net") != null:
		var _net := int(response.get("gold_projected_net"))
		if _net != gold_projected_net or not _has_gold_projected_net:
			_treasury_warned = false
		gold_projected_net = _net
		_has_gold_projected_net = true
		_update_gold_display()
	# S14E-7: the army's gate line rides every response ("" / null = none); a
	# changed sentence is a new gate.
	if response.has("end_turn_army_warning"):
		var _army_raw = response.get("end_turn_army_warning")
		var _army: String = "" if _army_raw == null else str(_army_raw)
		if _army != end_turn_army_warning:
			_army_warned = false
		end_turn_army_warning = _army
	# S14E-X31: the gate's second clause rides every response too; a changed
	# sentence is a new gate (one latch for both clauses).
	if response.has("end_turn_peril_warning"):
		var _peril_raw = response.get("end_turn_peril_warning")
		var _peril: String = "" if _peril_raw == null else str(_peril_raw)
		if _peril != end_turn_peril_warning:
			_army_warned = false
		end_turn_peril_warning = _peril
	_take_pending_battle_days(response)   # BA-3 (K12): the days that await our word
	if response.get("success", false):
		if response.has("action_summary"):
			_update_status(response.action_summary)
		if response.has("game_state") and response.game_state.has("gold"):
			gold = int(response.game_state.gold)
			_update_gold_display()
		if response.has("game_state") and response.game_state.has("manpower_pools"):
			_apply_manpower(response.game_state.manpower_pools)
		if response.has("game_state") and response.game_state.has("map_data"):
			# row PW part 2: an end turn whose report will open is played on the map first
			_update_map_from_game_state(response.game_state, _pw_replay_due(response))
	_update_diplomatic_top_bar(response)
	_fun4_read_wake(response)   # row FUN, FUN-4: the rail hides a sleeping system's notices
	if notification_bar and response.has("notifications"):
		notification_bar.update_notifications(response.notifications)
	_ic_take_desk(response)   # row IC: THE PEACE, THE WAR, TO DECIDE ride every reply
	_ic_take_armies(response)   # row IC, directives: the named armies, for the chips
	_take_goals_met(response)   # row FUN, Session FUN-3: a goal this order met, told once


func set_input_enabled(enabled: bool):
	"""Enable or disable command input and buttons."""
	# Session UI-5: the quill stops BEFORE the campaign-over coercion below
	# (the Fall left it looping).
	if enabled or _campaign_over:
		AudioManager.stop_scribble()
	# GE-2 (R3): after the Fall the command line never reopens — every
	# control-return tail passes here, and the war is over on all of them.
	# Only a world swap (Load / New Campaign) lifts it.
	if enabled and _campaign_over:
		enabled = false
	if not enabled:
		_end_reply()   # DDB-57: a send closes the last reply, the window back
		_readback_cancel()   # Session UI-6: a closed line has no reading
	command_input.editable = enabled
	if not enabled and _input_open:
		_ui5_ap_mark = _ui5_ap_total()   # the day's orders as the send left them
		_ui5_order_text = ""
	_input_open = enabled
	_ui5_busy_sync(enabled)
	_refresh_send_button()
	end_turn_button.disabled = not enabled
	diplomacy_button.disabled = not enabled

	if enabled:
		# The reply is on the desk — the quill rests. (Every response path
		# re-enables input, so this is the scribble loop's single stop seam.)
		AudioManager.stop_scribble()
		command_input.grab_focus()
		_resume_editing()   # CC-X10: focus never left, so grab_focus alone re-armed nothing
		# CR-7-3: the same chokepoint hands a relayed tail back to the line —
		# every control-return arm (success, objection answer, interrupt
		# answer, clarification reissue) passes through here.
		_fill_pending_relay()
		# Row IC, Session 2 (IC-8): a held typed line's "as understood".
		_fill_pending_understood()
		# CF-4: a refusal's remedy goes to the ↳ offer slot at the same
		# chokepoint.
		_fill_pending_remedy()
		# CC-0: and a draft the player parked to send an offered order.
		_restore_parked_draft()
		_readback_sync()   # Session UI-6: whatever the line holds now is read once
	# S14E-21: the placeholder reads the gate AND the focus — after the grab
	# above (so an open, focused line says "Type command...") and on the
	# closing arm (a line the gate shut cannot be clicked into).
	_refresh_command_placeholder()

func _show_objection_dialog(response):
	"""Display objection dialog when marshal objects."""
	# Strategic objections (Phase M) nest data in response.objection
	# Tactical objections have data at top level
	# The response → dialog mapping lives in the dialog (UXR3-X1, S12): it
	# handles both the tactical (top-level) and strategic (nested) shapes.
	var objection_data = ObjectionDialogScript.data_from_response(response)
	var marshal_name = str(objection_data.get("marshal", "Unknown"))

	add_output("")
	add_output("[color=#" + Utils.COLOR_MARSHAL + "]⚠ Marshal " + marshal_name + " raises concerns...[/color]")
	add_output("")

	if objection_dialog == null:
		push_error("objection_dialog is NULL! Cannot show dialog.")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Dialog not loaded![/color]")
		set_input_enabled(true)
		return

	objection_dialog.show_objection(objection_data)

func _on_objection_choice_made(choice: String):
	"""Handle player's choice in objection dialog."""
	# Disable input while processing
	set_input_enabled(false)

	# Display player choice
	var choice_text = ""
	match choice:
		"trust":
			choice_text = "You decide to trust your marshal's judgment."
		"insist":
			choice_text = "You insist the order be carried out as given."
		"cancel":
			choice_text = "You withdraw the order."
		"compromise":
			choice_text = "You seek a middle ground with your marshal."
		"word":
			# AU-3a: the order as given, on the Emperor's word (paid in authority)
			choice_text = "You give your word: the order stands as given."

	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + choice_text + "[/color]")
	add_output("")

	# Send choice to backend
	api_client.send_objection_response(choice, _on_objection_response)

func _on_objection_response(response):
	"""Handle backend response after player makes objection choice."""
	# POSITION 7 (FA-N78): this route BYPASSES _on_command_result, and the
	# modal it answers DISABLES the command line — so the typed route the
	# card names is unreachable and this is the only road a player can take.
	# Without this line the School of War never sees the answer it asked for.
	# Observe-only: it never routes, never sends, and returns immediately
	# outside the lesson.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)
	if typeof(response) == TYPE_DICTIONARY:
		# PC15-10 B4b (F9): the one stash chokepoint (the relayed tail — CR-7-3
		# — and every other deferred surface the answer's response carries).
		_stash_pending_surfaces(response)

	if DEBUG_VERBOSE:
		print("OBJECTION RESPONSE: success=%s disobeyed=%s defiance=%s" % [
			response.get("success", false), response.get("disobeyed", false), response.get("defiance", false)])

	# UI-6 (review fix UI6-R4): a chip command can raise this objection while
	# its screen stays open beneath the modal — the chip's own result callback
	# saw only the objection prompt, so refresh open info surfaces NOW that
	# the order actually resolved (executed, compromised, or refused).
	_refresh_open_info_screens()

	# S14E-X121 (S14f part 2): the ONE HUD sync, above every branch. The
	# defiance, disobey, redemption and normal arms each hand-copied part of
	# it (status / gold / manpower / map, the rail on two of them) and none
	# applied the projected net or the End Turn gate's two lines, so "(−N next
	# turn)" and the gate went stale after an objection answer; the
	# post-objection interrupt arm had no sync at all. The sync ends in the
	# top bar and the notification bar, so no arm repeats either.
	_sync_response_hud(response)

	# Row FUN, FUN-B2: the order pressed through his objection is a key battle —
	# it waits for the player's card like any he orders (and cannot be called
	# off: the marshal's trust is already spent).
	if _battle_hand_takes(response):
		return

	# ════════════════════════════════════════════════════════════
	# CHECK FOR DEFIANCE (V2b): Marshal defied a direct order
	# ════════════════════════════════════════════════════════════
	if response.get("defiance", false):
		_display_defiance_result(response)
		# FUN3-26: an order that waited behind his question goes on in this
		# same reply — its men's lines (`voices`) are said under the box, as
		# every answer that reaches `_display_result` says them
		_say_reply_voices(response)

		# Battle report if defiant action caused combat
		if response.has("battle_report"):
			_display_berthier_report(response.battle_report)

		# Authority threshold event
		if response.has("authority_event"):
			_display_authority_event(response.authority_event)

		# Check for redemption event triggered by defiance trust penalty
		if response.has("redemption_event"):
			_show_redemption_dialog(response.redemption_event)
			return

		_update_war_panel_visibility()
		# PC15-10 B4b (F9): a defiant attack can take a province — route the
		# capture question (or any popup) the response carries, then the tail.
		if _route_response_ui(response, _post_answer_response_routes):
			return
		_return_control_to_player()
		return

	# ════════════════════════════════════════════════════════════
	# CHECK FOR DISOBEY (V1): Marshal refused to obey
	# ════════════════════════════════════════════════════════════
	if response.get("disobeyed", false):
		add_output("[color=#" + Utils.COLOR_ERROR + "]⚠ DISOBEDIENCE![/color]")
		add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + str(response.get("message", "The marshal refuses.")) + "[/color]")
		_say_reply_voices(response)  # FUN3-26: the resumed order's lines, as above
		add_output("")

		# Check for redemption event triggered by disobey
		if response.has("redemption_event"):
			if DEBUG_VERBOSE:
				print("REDEMPTION EVENT after disobey - showing dialog")
			_show_redemption_dialog(response.redemption_event)
			return  # Don't re-enable input until redemption resolved

		_update_war_panel_visibility()
		_return_control_to_player()  # PC15-10 B4b: the one tail
		return

	# ════════════════════════════════════════════════════════════
	# CHECK FOR REDEMPTION EVENT: Trust at critical low
	# ════════════════════════════════════════════════════════════
	if response.has("redemption_event"):
		if DEBUG_VERBOSE:
			print("REDEMPTION EVENT detected - showing dialog")

		# First show the normal result
		if response.success:
			_display_result(response)

		# Then show redemption dialog
		_show_redemption_dialog(response.redemption_event)
		return  # Don't re-enable input until redemption resolved

	# Check for strategic interrupt (post-objection command hit blocked path)
	if response.has("pending_interrupt") and response.pending_interrupt:
		# Show the command result message first
		if response.has("message") and response.get("message", ""):
			_display_result(response)
		_show_interrupt_popup(response.pending_interrupt)
		return  # Don't re-enable input until interrupt resolved

	# PC15-10 B4b (F9): no early re-enable (normal flow) — the one tail at
	# the end hands the command line back, and re-enabling here would leave
	# it live beneath a capture question the route raises.

	if response.success:
		# Display result
		_display_result(response)

		# Authority threshold event (V2b)
		if response.has("authority_event"):
			_display_authority_event(response.authority_event)

		# Check for game over
		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				_on_campaign_over(response)  # GE-2
				return
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")
		# FUN3-26: a refused answer is said in their words too, as a refused
		# order is (`_on_command_result`, `_render_own_result`)
		_say_reply_voices(response)

	_update_war_panel_visibility()
	add_output("")
	# PC15-10 B4b (F9): an objection Proceed resolves the objected attack, and
	# the attack can take a province — the capture question (and any popup
	# the response carries) used to be DROPPED here: this handler read no
	# route table, and the question surfaced only when the player's next
	# order was refused by the capture block. Route it, then the one tail
	# (the tableau first, then everything else stashed).
	if _route_response_ui(response, _post_answer_response_routes):
		return
	_return_control_to_player()


func _show_redemption_dialog(redemption_event: Dictionary):
	"""Display redemption popup dialog when trust hits critical low."""
	print("REDEMPTION DIALOG - showing popup for event: ", redemption_event)

	# PT-B1: ONE chokepoint clears the stash, so whichever path shows the
	# audience first wins and a double-show is structurally impossible —
	# the inline handlers (`_on_objection_response`, the disobey branch,
	# `_on_enemy_phase_dismissed`) show it directly and never touch the stash.
	pending_redemption_data = null

	var marshal_name = redemption_event.get("marshal", "Marshal")

	# Show brief notification in log
	add_output("")
	add_output("[color=#" + Utils.COLOR_ERROR + "]⚠ " + marshal_name + " requests an urgent audience...[/color]")
	add_output("")

	# Check if dialog exists
	if redemption_dialog == null:
		print("❌ ERROR: redemption_dialog is NULL!")
		push_error("redemption_dialog is NULL! Cannot show dialog.")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Redemption dialog not loaded![/color]")
		# Fallback to text commands
		_show_redemption_text_fallback(redemption_event)
		return

	# Show the popup dialog
	redemption_dialog.show_redemption(redemption_event)
	pending_redemption = true


func _show_redemption_text_fallback(redemption_event: Dictionary):
	"""Fallback text display if dialog fails to load."""
	var options = redemption_event.get("options", [])

	add_output("[color=#" + Utils.COLOR_INFO + "]You must decide how to handle this:[/color]")
	var offered := PackedStringArray()
	for opt in options:
		add_output("[color=#" + Utils.COLOR_INFO + "]  • " + opt.get("id", "?") + ": " + opt.get("text", "Unknown") + "[/color]")
		# Row IC, Session 2b: his proposal, in full, where the window would say it
		if str(opt.get("id", "")) == "trial" and str(opt.get("description", "")) != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]      " + str(opt.get("description", "")) + "[/color]")
		offered.append("'" + str(opt.get("id", "?")) + "'")

	add_output("")
	add_output("[color=#" + Utils.COLOR_GOLD + "]Type one of: " + ", ".join(offered) + "[/color]")
	add_output("")

	pending_redemption = true
	set_input_enabled(true)
	command_input.grab_focus()


func _on_redemption_choice_made(choice: String):
	"""Handle player's choice in redemption dialog."""
	if DEBUG_VERBOSE:
		print("REDEMPTION CHOICE MADE: ", choice)

	# Disable input while processing
	set_input_enabled(false)

	# Display player choice in log
	var choice_text = ""
	match choice:
		"trial":
			# Row IC, Session 2b: the task to prove himself (where the
			# retired "Grant Autonomy" stood).
			choice_text = "You give the marshal his task to prove himself."
		"settle_account":
			# FA-D5 (slice 17, Phase 2): the arm that pays him.
			choice_text = "You settle the marshal's account with a rente."
		"dismiss":
			choice_text = "You dismiss the marshal from command."
		"administrative_role":
			# WO-36 drive-by: this arm matched the retired demand-obedience
			# verb (backend Phase 3), so the Staff-transfer choice the
			# dialog actually emits echoed an EMPTY line here.
			choice_text = "You transfer the marshal to the administrative staff."

	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + choice_text + "[/color]")
	add_output("")

	# Send choice to backend - with the proposal the window showed (row IC,
	# Session 2b: what was shown is what is given)
	var shown := ""
	if choice == "trial" and redemption_dialog != null and redemption_dialog.has_method("shown_line"):
		shown = str(redemption_dialog.shown_line())
	api_client.send_redemption_response(choice, _on_redemption_response, shown)


func _on_redemption_response(response):
	"""Handle backend response after player makes redemption choice."""
	# POSITION 7 (FA-N78): this route BYPASSES _on_command_result, and the
	# modal it answers DISABLES the command line — so the typed route the
	# card names is unreachable and this is the only road a player can take.
	# Without this line the School of War never sees the answer it asked for.
	# Observe-only: it never routes, never sends, and returns immediately
	# outside the lesson.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)

	if DEBUG_VERBOSE:
		print("REDEMPTION RESPONSE: success=%s choice=%s" % [
			response.get("success", false), response.get("choice", "unknown")])

	pending_redemption = false

	# S14E-X121 (S14f part 2): the ONE HUD sync -- status, treasury and its
	# projected net, the End Turn gate's lines, manpower, map, top bar and the
	# rail -- unconditional, so a refused answer syncs as well. The hand copy
	# here skipped the projected net and the gate (a rente or a dismissal moves
	# the treasury, and "(−N next turn)" stayed the old figure).
	_sync_response_hud(response)

	if response.success:
		# Display result based on choice
		var choice = response.get("choice", "")
		add_output("")

		var msg = str(response.get("message", ""))
		if choice == "trial":
			# Row IC, Session 2b: the task's own line — what he will do, and
			# that he takes no orders until it ends (the server's sentence).
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]   A TASK TO PROVE HIMSELF[/color]")
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + msg + "[/color]")
			# Row IC, Session 4 (IC-13): what HE said as he took it (this road
			# bypasses _display_result, which draws a /command reply's voices)
			_say_reply_voices(response)

		elif choice == "dismiss":
			add_output("[color=#" + Utils.COLOR_ERROR + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_ERROR + "]   MARSHAL DISMISSED[/color]")
			add_output("[color=#" + Utils.COLOR_ERROR + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + msg + "[/color]")

		elif choice == "administrative_role":
			# WO-36 drive-by: was the retired demand-obedience verb — the
			# Staff-transfer result the backend actually returns never
			# reached this banner.
			add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_GOLD + "]   TRANSFERRED TO THE STAFF[/color]")
			add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + msg + "[/color]")

		elif choice == "settle_account":
			# FA-D5 (slice 17, Phase 2): the executor's own receipt for the rente.
			add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_GOLD + "]   THE ACCOUNT SETTLED[/color]")
			add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
			add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + msg + "[/color]")

		else:
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + msg + "[/color]")

		add_output("")
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")
		add_output("")
		# Row IC, Session 2b: a refused answer leaves the question STANDING.
		# Where the board changed under his proposal the reply carries the
		# question again with what he proposes now — stashed here, raised by
		# the tail below (what the window shows is what is given).
		if response.get("standing", false) and response.get("redemption_event") is Dictionary:
			pending_redemption_data = response.redemption_event

	_update_war_panel_visibility()
	_return_control_to_player()


func _show_enemy_phase_dialog(enemy_phase: Dictionary, turn: int, digest: Dictionary = {}):
	"""Display enemy phase popup with full battle details. Row PW: `digest`
	(the response's `while_you_waited`) leads the report."""
	if DEBUG_VERBOSE:
		print("Showing enemy phase dialog for turn ", turn)

	# Check if dialog exists
	if enemy_phase_dialog == null:
		print("ERROR: enemy_phase_dialog is NULL!")
		push_error("enemy_phase_dialog is NULL! Cannot show dialog.")
		# Fallback: just re-enable input
		set_input_enabled(true)
		return

	# Show the dialog (Row FUN, FUN-4: opened on the report's head)
	enemy_phase_dialog.show_enemy_phase(enemy_phase, turn, digest, _turn_head_of(pending_enemy_phase_response))


func _map_pointer_blocked() -> bool:
	"""The map takes no pointer while a modal covers it (SF7-X21) — nor while
	the enemy's moves are played on it (the review, PW2-R10: the map reads a
	press BEFORE this script's `_input` ends the telling, so the press that
	skipped it also picked the province or the corps under the cursor, and a
	turn of the wheel rebuilt the board under its marchers)."""
	return _pw_replay_running or _is_modal_dialog_open()


func _pw_play_then_report(enemy_phase: Dictionary, turn: int, digest: Dictionary) -> void:
	_pw_replay_serial += 1
	var serial := _pw_replay_serial
	_pw_replay_running = true
	_pw_replay_beat = 1
	# FUNB1-12: the list comes after the turn's dramatic battle (a press that
	# ends the telling early still opens that battle first)
	_pw_replay_then = _list_after_the_battle.bind(enemy_phase, turn, digest)
	var plaques := _pw_replay_plaques(digest)
	var changed: Array = _pw_replay_board.get("changed", [])
	_pw_last_replay = {"turn": turn, "changed": changed.duplicate(),
		"moved": int(_pw_replay_board.get("moved", 0)), "plaques": [], "skipped": false, "ended": false,
		"flashed": false, "digest_turn": int(digest.get("turn", -1))}
	for row in plaques:
		(_pw_last_replay["plaques"] as Array).append(str(row.get("text", "")))
	_pw_replay_board = {}
	# what is the player's business stands on the screen before it is shown
	if not plaques.is_empty() and map_area.has_method("region_on_screen"):
		var seen := false
		for row in plaques:
			if map_area.region_on_screen(str(row.get("region", ""))):
				seen = true
				break
		if not seen:
			map_area.focus_on_region(str((plaques[0] as Dictionary).get("region", "")))
	_pw_replay_banner_show()
	await get_tree().create_timer(PW_REPLAY_MARCH_S).timeout
	if serial != _pw_replay_serial or not _pw_replay_running:
		return
	# FUNB1-12: the march has shown him coming — the battle is watched now,
	# before the provinces take their new colours and the plaques tell its end
	if _phase_battle_opens_first():
		await _the_battle_is_closed()
		if serial != _pw_replay_serial or not _pw_replay_running:
			return
	_pw_replay_beat = 2
	if map_area.has_method("finish_play"):
		map_area.finish_play()
	var flash: Array = digest.get("flash", []) if digest.get("flash", []) is Array else []
	for name in changed:
		if not flash.has(name):
			flash.append(name)
	if not flash.is_empty() and map_area.has_method("flash_regions"):
		map_area.flash_regions(flash)
		_pw_last_replay["flashed"] = true   # row PW part 3: shown once — not again when the report closes
	_pw_replay_plaques_show(plaques)
	await get_tree().create_timer(PW_REPLAY_HOLD_S if not plaques.is_empty() else PW_REPLAY_QUIET_S).timeout
	if serial != _pw_replay_serial or not _pw_replay_running:
		return
	_pw_replay_finish(false)


func _fun4_take_the_turn(response) -> void:
	"""A reply's three FUN-4 keys (only a reply that carries `desk`)."""
	if not (response is Dictionary) or not (response as Dictionary).has("desk"):
		return
	var r: Dictionary = response
	_fun4_read_wake(r)
	var marks = r.get("turn_marks", [])
	_fun4_marks = marks if marks is Array else []
	if map_area != null and map_area.has_method("set_turn_marks"):
		map_area.set_turn_marks(_fun4_marks)
	var coming = r.get("coming", [])
	_fun4_coming = coming if coming is Array else []
	_fun4_apply_wake()


func _fun4_apply_wake() -> void:
	"""What sleeps is hidden, what is awake shown (a reply, or the Settings
	switch turned): the top bar's chips and the strip's rows."""
	if top_bar != null and top_bar.has_method("set_sleeping_chips"):
		top_bar.set_sleeping_chips(_fun4_sleeping("chips").keys())
	_fun4_build_strip()
	if _coming_strip == null:
		return
	var hidden := _fun4_sleeping("strip")
	var rows: Array = []
	for row in _fun4_coming:
		if row is Dictionary and not hidden.has(str((row as Dictionary).get("system", ""))):
			rows.append(row)
	_coming_strip.set_rows(rows)
	_fun4_queue_fit_strip()


func _fun4_build_strip() -> void:
	if _coming_strip != null or command_input == null:
		return
	_coming_strip = ComingStripScript.new()
	add_child(_coming_strip)
	_coming_strip.door_pressed.connect(_ic_open_door)
	_coming_strip.minimum_size_changed.connect(_fun4_queue_fit_strip)
	_coming_strip.laid_out.connect(_fun4_queue_fit_strip)   # FUN4-51: refit after every sort of its chips
	resized.connect(_fun4_queue_fit_strip)
	if _desk_card != null:
		_desk_card.item_rect_changed.connect(_fun4_queue_fit_strip)
		_desk_card.visibility_changed.connect(_fun4_queue_fit_strip)
	if bottom_left_ui != null:
		bottom_left_ui.item_rect_changed.connect(_fun4_queue_fit_strip)
		bottom_left_ui.visibility_changed.connect(_fun4_queue_fit_strip)
	# FUN4-58: the war list's moves refit it too (the notice rail's ride on
	# `_ui6_on_rail_moved`, wired before the strip is built)
	if war_status_panel != null and war_status_panel.get("panel_container") is Control:
		war_status_panel.panel_container.item_rect_changed.connect(_fun4_queue_fit_strip)
		war_status_panel.visibility_changed.connect(_fun4_queue_fit_strip)


func _on_turn_mark_clicked(mark: Dictionary) -> void:
	"""A mark of the turn opens what it names: the province (a battle's mark
	prints the battle's report in the log as well), the court's page in the
	Cabinet, the Envoys list — the desk's own doors."""
	if _is_modal_dialog_open():
		return
	var region := str(mark.get("region", ""))
	match str(mark.get("open", "")):
		"report":
			_fun4_say_the_battle(mark)
			_ic_open_door({"kind": "region", "region": region})
		"province":
			_ic_open_door({"kind": "region", "region": region})
		"court":
			# a mark that names no court opens its province (a mark of
			# several courts names none — the server marks each court's own)
			if str(mark.get("nation", "")) == "":
				_ic_open_door({"kind": "region", "region": region})
			else:
				_ic_open_door({"kind": "court", "nation": str(mark.get("nation", ""))})
		"letter":
			_ic_open_door({"kind": "envoys"})


func _on_enemy_phase_dismissed():
	"""Handle enemy phase dialog dismissal."""
	# Enemy phase text removed from terminal — popup is sufficient,
	# campaign log has the full record.
	_pw_after_the_report()   # row PW: the map flash, the digest's lines, the held toast

	# Show MILD dispatches after enemy phase (V2a: atmosphere text)
	if pending_enemy_phase_response != null:
		_show_mild_dispatches(pending_enemy_phase_response)

	# Check for game over (Paris captured, all marshals destroyed, etc.)
	if pending_enemy_phase_response != null:
		var response = pending_enemy_phase_response

		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				pending_enemy_phase_response = null
				_on_campaign_over(response)  # GE-2: the Fall, after the enemy phase that dealt it
				return  # Don't re-enable input

		# Check for strategic reports (show after enemy phase)
		if response.has("strategic_reports") and not response.strategic_reports.is_empty():
			# PC-F48 (S13e part 1): the war HUD is re-shown on EVERY branch —
			# this early return skipped `_process_active_wars` below, and the
			# card stayed hidden on a turn that opened with a standing-order
			# report (the turn Austria's letter arrived).
			_process_active_wars(response)
			# Keep pending_enemy_phase_response for post-report game over check
			pending_strategic_response = response
			_show_strategic_reports(response)
			return  # Don't re-enable input until reports dismissed

		# Check for deferred redemption (cavalry trust penalty from end-turn)
		# FA slice-9 review (R1-5): STASH it and let the shared tail raise it,
		# behind a stashed capture question — the one raise chain asks the
		# town first (PC15-10 B4b), and the capture handler ends in
		# `_return_control_to_player()`, which raises the stash once the
		# capture is answered.
		if response.has("redemption_event"):
			_process_active_wars(response)  # PC-F48: the HUD on every branch
			pending_enemy_phase_response = null
			pending_redemption_data = response.redemption_event
			_show_pending_dispatch()
			_return_control_to_player()
			return

		# N4i: Update war status HUD after enemy phase
		_process_active_wars(response)
		pending_enemy_phase_response = null

	# Morning Dispatch — displayed last, right before player gets control
	_show_pending_dispatch()

	# POSITION 7: cosmetic pulse — replay the tutor's advance cue if a step
	# turned while the enemy-phase dialog covered the card. Correctness never
	# depends on this hook.
	if tutorial_overlay:
		tutorial_overlay.on_control_returned()

	_return_control_to_player()


# ════════════════════════════════════════════════════════════════════════════
# CAPTURE CHOICE DIALOG (Phase 6.2.E Plunder/Secure)
# ════════════════════════════════════════════════════════════════════════════

func _show_capture_choice_dialog(response):
	"""Display Plunder/Secure popup when player captures an enemy region."""
	var capture_data = response.get("capture_data", {})
	var region_name = capture_data.get("region", "Unknown") if capture_data is Dictionary else "Unknown"
	var capturer_name = capture_data.get("capturer", "Marshal") if capture_data is Dictionary else "Marshal"

	# Show the capture message in log first — unless the order's own result
	# already printed it (LV-22, row EP F3: `_display_result` stamps
	# `_result_rendered`, so Berthier's report prints once and the message
	# once on the command path AND on the muster road).
	if response.has("message") and not bool(response.get("_result_rendered", false)):
		add_output("[color=#" + Utils.COLOR_CONQUEST + "]" + str(response.get("message", "")) + "[/color]")

	# S14E-X145 (S14f part 2): no hand copy of the status / treasury / manpower
	# / map lines here. Every caller has synced the HUD before raising the
	# question (`_sync_response_hud` on the command road, the world swap and
	# the answer handlers; a stashed end-turn response synced on arrival), so
	# the copy was a stale second pass that skipped the projected net, the
	# gate's lines, the top bar and the rail.

	add_output("")
	if capture_data is Dictionary and str(capture_data.get("stage", "capture")) == "estate":
		# W6-8: the second, estate question
		add_output("[color=#" + Utils.COLOR_GOLD + "]An estate in your hands: Confiscate or Respect the title?[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_GOLD + "]Your forces await orders: Plunder or Secure?[/color]")
	add_output("")

	if capture_choice_dialog == null:
		push_error("capture_choice_dialog is NULL! Cannot show dialog.")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Capture choice dialog not loaded![/color]")
		set_input_enabled(true)
		return

	capture_choice_dialog.show_capture_choice(capture_data)


func _on_capture_choice_made(choice: String):
	"""Handle player's capture-pipeline choice (plunder/secure or the W6-8
	estate stage's confiscate/respect)."""
	set_input_enabled(false)

	var choice_text = ""
	if choice == "plunder":
		choice_text = "You order your troops to plunder the region!"
		add_output("[color=#" + Utils.COLOR_BATTLE + "]" + choice_text + "[/color]")
	elif choice == "confiscate":
		choice_text = "You order the estate confiscated for the treasury!"
		add_output("[color=#" + Utils.COLOR_BATTLE + "]" + choice_text + "[/color]")
	elif choice == "respect":
		choice_text = "You order the marshal's title respected."
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + choice_text + "[/color]")
	else:
		choice_text = "You order your troops to secure the region."
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + choice_text + "[/color]")
	add_output("")

	# W6-0/W6-8: answer with the identity of the question we rendered so a
	# superseded popup can never resolve the wrong matter.
	var dialogue_id: int = -1
	if capture_choice_dialog != null:
		dialogue_id = capture_choice_dialog.current_dialogue_id
	api_client.send_capture_choice_response(choice, _on_capture_choice_response, dialogue_id)


func _on_capture_choice_response(response):
	"""Handle backend response after player makes plunder/secure choice."""
	# POSITION 7 (FA-N78): this route BYPASSES _on_command_result, and the
	# modal it answers DISABLES the command line — so the typed route the
	# card names is unreachable and this is the only road a player can take.
	# Without this line the School of War never sees the answer it asked for.
	# Observe-only: it never routes, never sends, and returns immediately
	# outside the lesson.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)

	# PC15-10 B4b (F9): no early re-enable — the estate stage below mounts a
	# SECOND question, and the command line must stay closed beneath it;
	# every other arm ends in the one tail, which hands the line back.

	# S14E-X121 (S14f part 2): the ONE HUD sync, above the chain and the
	# arms -- status, treasury and its projected net, the End Turn gate's
	# lines, manpower, map, the top bar (a capture choice may change threat
	# and territory) and the rail. A plunder moves the treasury, and the hand
	# copy here skipped the projected net and the gate; the chained estate
	# question below returned before any sync.
	_sync_response_hud(response)

	# Row IC, Session 2b (pressed in the real client): ONE question can reach
	# the player by two roads - stashed out of the end-turn response
	# (`pending_capture_response`), and again on a reply that came before
	# control was handed back (a word given on a great battle's panel). Once
	# it is answered the stash is stale: this response says what still stands
	# (the chain below). Before, the window rose a second time for the province
	# just secured, and its answer read "No pending capture choice."
	pending_capture_response = null

	# W6-8: the answer may mount a SECOND question (the estate stage), or a
	# stale/wrong-token answer re-attaches the current one — chain straight
	# into the same dialog (it prints the message; the sync above has
	# already refreshed state).
	if _response_has_capture_choice_route(response):
		_show_capture_choice_dialog(response)
		return

	if response.success:
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + str(response.get("message", "")) + "[/color]")

		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				_on_campaign_over(response)  # GE-2
				return
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")

	_update_war_panel_visibility()
	add_output("")
	# BD: the capture choice arrives ON a battle's response — the tableau
	# waits behind the plunder/secure decision and raises here. FA slice 3
	# review round (R2-F5): through the SHARED tail now, so a queued second
	# marshal's question is drained rather than orphaned for the turn.
	_return_control_to_player()


# ════════════════════════════════════════════════════════════════════════════
# LOAD GAME DIALOG (Phase 6: Save/Load)
# ════════════════════════════════════════════════════════════════════════════

func _show_load_dialog():
	"""Fetch saves from backend and show load dialog."""
	if load_dialog == null:
		add_output("[color=#" + Utils.COLOR_ERROR + "]Load dialog not available.[/color]")
		return
	api_client.list_saves(_on_saves_listed)

func _on_saves_listed(response):
	"""Handle saves list response from backend. /saves returns a bare
	{"saves": [...]} with NO `success` field — gate on the payload shape
	(Main Menu pass hardening; the old response.success gate read a missing
	key)."""
	var saves = response.get("saves") if response is Dictionary else null
	if saves is Array:
		# DD-C: a save the backend cannot read is listed, not dropped.
		var damaged = response.get("damaged", [])
		load_dialog.show_saves(saves, damaged if damaged is Array else [])
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]Failed to list saves.[/color]")
		set_input_enabled(true)

func _on_load_save_selected(filename: String):
	"""Player selected a save to load."""
	_ui5_busy_kind = "load"
	set_input_enabled(false)
	add_output("[color=#" + Utils.COLOR_INFO + "]Loading save...[/color]")
	api_client.load_game(filename, _on_load_result)


func _apply_world_swap_response(response: Dictionary, success_text: String):
	"""Reuse one hydration path for load and new-game world swaps."""
	_reset_frontend_state_for_world_swap(true)
	# S14E-D18 / S14E-X155 (S14f p3): the arriving world's standing rows are
	# not news either - a load or a new campaign opens a rail that already
	# holds rows, and the sync below would ring the desk bell once per row
	# (`/load` and `/new_game` ship `notifications` like every envelope). One
	# SILENT fill first marks them seen; the sync then draws the rail as it
	# always does and rings for nothing standing.
	_fun4_read_wake(response)   # row FUN, FUN-4: the rail hides a sleeping system's notices
	if notification_bar and response.has("notifications") and response.notifications is Array:
		notification_bar.update_notifications(response.notifications, true)
	_sync_response_hud(response)
	_process_active_wars(response)
	# GE-2 (R6): the arriving campaign's MARKED endings are history; a
	# TERMINAL one (`/load` of a Final save carries it as `ending`) is
	# stashed and raised at this handler's tail — a defeated save never
	# loads onto a silent board.
	_adopt_endings_on_world_swap(response)
	# PC15-10 B4b (F9): the arriving campaign's own surfaces, through the one
	# stash chokepoint (the reset above cleared the old campaign's).
	_stash_pending_surfaces(response)

	# POSITION 7: arm/disarm the School of War from the world's own
	# scenario_name. This is also the mandatory re-assert after the reset's
	# dialog_manager.hide_all() (raw hide(), no signal).
	if tutorial_overlay:
		tutorial_overlay.on_world_swap(response)

	if success_text != "":
		add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + success_text + "[/color]")
	var detail = str(response.get("message", "")).strip_edges()
	if detail != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]" + detail + "[/color]")
	add_output("")

	# LV-1 (row EP F1): every road into a campaign — Begin, Continue, Load,
	# the School of War — lands here, and the reset above has just cleared
	# the terminal. The briefing first (the turn-1 one a new campaign is
	# born with, or the loaded turn's own, under "Loaded: …"), then the boot
	# help last so the orders sit nearest the command line. Both are printed
	# ABOVE the capture / interrupt / redemption arms below, which return
	# early and own input from there.
	var briefing = response.get("morning_dispatch")
	if briefing is Dictionary and not briefing.is_empty():
		_display_morning_dispatch(briefing)
	_boot_board = response.game_state if response.get("game_state") is Dictionary else {}   # FUN5-71
	_print_boot_help()

	# WO-30: a save can carry an unanswered plunder/secure (or W6-8 estate)
	# question. This handler consults no route table — the route tables are
	# read from _on_command_result and the muster tail only — so the backend
	# passthrough alone would be invisible and the player would discover the
	# question by having their next order refused. Raise it here through the
	# SAME predicate/route pair the command path uses, so the two cannot
	# drift. The load message is stripped from the copy handed to the route:
	# it has already been printed above, and _show_capture_choice_dialog
	# prints response.message itself.
	# The dialog owns input from here — both of its exits emit choice_made,
	# and _on_capture_choice_response re-enables input on every path.
	#
	# WO-41: a save can carry an unanswered redemption audience — the checker
	# now writes the question beside the latch, so the end-turn autosave
	# carries it and /load attaches it. Same stash-and-raise discipline as
	# the command path (PT-B1), NEVER the route: _route_redemption_response's
	# success arm calls _display_result, which would re-render the whole
	# load payload. Stashed ABOVE (the one stash chokepoint, PC15-10 B4b),
	# ahead of the two arms that return early, so a capture or interrupt
	# raised first leaves the stash standing for the next control-return
	# tail; raised below, by the one tail, behind both.
	if _response_has_capture_choice_route(response):
		var raised = response.duplicate()
		raised.erase("message")
		_route_capture_choice_response(raised)
		return

	# WO-35 (the pending_interrupt half): `/load` now attaches a restored
	# marshal interrupt (order-free last_stand / muster_confirm never
	# re-surface on their own, and the typed router would silently eat the
	# next unaddressed command as their answer). Same predicate/route pair
	# as the command path so the two cannot drift; the WIN-H1 defer inside
	# the predicate is vacuously satisfied (a load carries no
	# strategic_reports). PRECEDENCE, pinned consciously: the capture arm
	# above wins when a world carries both — the same relative order the
	# command path's route table runs them in (capture POST index 1,
	# interrupt later). Input: _show_interrupt_popup owns the terminal from
	# here (its popup's exits re-enable; a NULL popup falls to
	# _process_next_interrupt, which re-enables against the just-cleared
	# interrupt_queue).
	if _response_has_interrupt_route(response):
		var raised_interrupt = response.duplicate()
		raised_interrupt.erase("message")
		_route_interrupt_response(raised_interrupt)
		return

	# PC15-10 B4b (F9): the one tail — the stashed redemption (WO-41) and the
	# Final save's Fall (GE-2 R6) among everything else, in the chain's order.
	_return_control_to_player()


func _on_load_result(response):
	"""Handle load result from backend."""
	if response.success:
		_apply_world_swap_response(response, "Game loaded successfully.")
		ToastLayer.say("Loaded · " + (_ui5_calendar_label if _ui5_calendar_label != "" else "save"), "letter")
	else:
		set_input_enabled(true)
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + _failure_line(response, "Load failed") + "[/color]")
		add_output("")
		command_input.grab_focus()

func _on_load_cancelled():
	"""Player cancelled the load dialog."""
	# GE-2: after the Fall the card comes back — its two roads are the only
	# ones left, and the command line stays closed (R3).
	if _campaign_over and campaign_end != null:
		campaign_end.reraise()
		return
	set_input_enabled(true)
	command_input.grab_focus()

func _show_glorious_charge_dialog(response):
	"""Display Glorious Charge popup when reckless cavalry is at recklessness 3."""
	if DEBUG_VERBOSE:
		print("_show_glorious_charge_dialog() CALLED")

	# Store pending info for sending back to server
	# Handle null values (get() default doesn't work if key exists with null)
	var marshal_val = response.get("marshal")
	var target_val = response.get("target")
	var reck_val = response.get("recklessness")

	pending_charge_marshal = marshal_val if marshal_val != null else ""
	pending_charge_target = target_val if target_val != null else ""

	# Get recklessness - backend sends it in the response directly
	var recklessness = int(reck_val) if reck_val != null else 3

	if DEBUG_VERBOSE:
		print("  Parsed: marshal=%s, target=%s, recklessness=%d" % [pending_charge_marshal, pending_charge_target, recklessness])

	# Show notification in log
	add_output("")
	add_output("[color=#" + Utils.COLOR_BATTLE + "]🐴 " + pending_charge_marshal + "'s blood is up![/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]Recklessness at " + str(int(recklessness)) + "/4 - Glorious Charge available![/color]")
	add_output("")

	# Check if dialog exists
	if glorious_charge_dialog == null:
		print("❌ ERROR: glorious_charge_dialog is NULL!")
		push_error("glorious_charge_dialog is NULL! Cannot show dialog.")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Glorious Charge dialog not loaded![/color]")
		# Fallback to text
		_show_glorious_charge_text_fallback()
		return

	# Prepare data for dialog
	var charge_data = {
		"marshal": pending_charge_marshal,
		"target": pending_charge_target,
		"recklessness": recklessness
	}

	# Show the popup dialog
	glorious_charge_dialog.show_glorious_charge(charge_data)


func _show_glorious_charge_text_fallback():
	"""Fallback text display if dialog fails to load."""
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]         GLORIOUS CHARGE![/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]═══════════════════════════════════════[/color]")
	add_output("")
	add_output("[color=#" + Utils.COLOR_ERROR + "]⚠ Glorious Charge deals 2x damage but also TAKES 2x damage![/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]Target: " + pending_charge_target + "[/color]")
	add_output("")
	add_output("[color=#" + Utils.COLOR_INFO + "]Type 'charge' to execute Glorious Charge[/color]")
	add_output("[color=#" + Utils.COLOR_INFO + "]Type 'restrain' for normal attack[/color]")
	add_output("")

	set_input_enabled(true)
	command_input.grab_focus()


func _on_glorious_charge_choice_made(choice: String):
	"""Handle player's choice in Glorious Charge dialog."""
	if DEBUG_VERBOSE:
		print("GLORIOUS CHARGE CHOICE: %s marshal=%s target=%s" % [choice, pending_charge_marshal, pending_charge_target])

	# Disable input while processing
	set_input_enabled(false)

	# Display player choice in log
	var choice_text = ""
	if choice == "charge":
		choice_text = pending_charge_marshal + " unleashes a GLORIOUS CHARGE!"
		add_output("[color=#" + Utils.COLOR_BATTLE + "]🐴⚔ " + choice_text + " ⚔🐴[/color]")
	else:
		choice_text = "You restrain " + pending_charge_marshal + " - normal attack."
		add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + choice_text + "[/color]")

	add_output("")

	# Send choice to backend
	api_client.send_glorious_charge_response(choice, _on_glorious_charge_response)


func _on_glorious_charge_response(response):
	"""Handle backend response after player makes Glorious Charge choice."""
	# POSITION 7 (FA-N78): this route BYPASSES _on_command_result, and the
	# modal it answers DISABLES the command line — so the typed route the
	# card names is unreachable and this is the only road a player can take.
	# Without this line the School of War never sees the answer it asked for.
	# Observe-only: it never routes, never sends, and returns immediately
	# outside the lesson.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)
	# PC15-10 B4b (F9): the one stash chokepoint — the charge's response can
	# carry a capture question and a redemption the old handler dropped.
	_stash_pending_surfaces(response)

	if DEBUG_VERBOSE:
		print("GLORIOUS CHARGE RESPONSE: success=%s" % response.get("success", false))

	# Clear pending state
	pending_charge_marshal = ""
	pending_charge_target = ""

	# PC15-10 B4b (F9): no early re-enable — the one tail below hands the
	# command line back, and re-enabling here would leave it live beneath a
	# capture question the route raises.

	# S14E-X121 (S14f part 2): the ONE HUD sync -- status, treasury and its
	# projected net, the End Turn gate's lines, manpower, map, top bar and the
	# rail -- unconditional, ahead of the result and the routes. The hand copy
	# here (success only) skipped the projected net and the gate, and a
	# refused charge never refreshed the header.
	_sync_response_hud(response)

	if response.success:
		# Display result
		_display_result(response)

		# Check for game over
		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				_on_campaign_over(response)  # GE-2
				return
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + str(response.get("message", "An error occurred")) + "[/color]")

	_update_war_panel_visibility()
	add_output("")
	# PC15-10 B4b (F9): route what the charge carries (a capture question),
	# then the one tail.
	if _route_response_ui(response, _post_answer_response_routes):
		return
	_return_control_to_player()


func _show_strategic_reports(response):
	"""Print the turn's standing-order updates and continue the chain.

	LV-D3 (row EP F3, ENDGAME_PLAN D13): the STRATEGIC ORDERS recap modal is
	RETIRED. It blocked every turn start for every standing order — on top of
	the enemy phase, the dioramas, the petitions and the letter-book — with a
	Continue-only card whose lines the morning dispatch's MARSHAL STATUS now
	carries ("Moving to Vienna — arrives next turn."). The terminal block
	below is the non-blocking record; an order that needs an ANSWER still
	raises its own interrupt popup from `_on_strategic_report_dismissed`,
	which runs directly now. `strategic_report_popup` stays registered and is
	never raised at turn start."""
	var reports = response.get("strategic_reports", [])
	if reports.is_empty():
		_on_strategic_report_dismissed()
		return

	# Log reports to output
	add_output("")
	# Row IC, Session 3: the moves of the marshals ON THEIR OWN come first,
	# under their own head — each line already names its man ("Ney struck Mack
	# at Swabia …"), so no name is put before it. (Session 4b — "He moves at
	# turn start": they moved as this turn opened.)
	var own_rows: Array = []
	var other_rows: Array = []
	for report in reports:
		if bool(report.get("own", false)):
			own_rows.append(report)
		else:
			other_rows.append(report)
	if not own_rows.is_empty():
		add_output("[color=#" + Utils.COLOR_GOLD + "]--- Your marshals on their own, as this turn opened ---[/color]")
	if not other_rows.is_empty() and not own_rows.is_empty():
		reports = own_rows + other_rows
	# (the review, IC3-V: initialised false — the ordinary rows print their own
	# head on every turn, with or without a man on his own)
	var heads_said := false
	for report in reports:
		var marshal_name = report.get("marshal", "")
		var msg = report.get("message", "")
		if not heads_said and not bool(report.get("own", false)):
			add_output("[color=#" + Utils.COLOR_GOLD + "]--- Strategic Order Updates ---[/color]")
			heads_said = true
		if msg and bool(report.get("own", false)):
			add_output("[color=#" + Utils.COLOR_COMMAND + "]  ◆ " + str(msg) + "[/color]")
			# Row IC, Session 4 (IC-13): his own line about his night, beneath
			var own_voice := VoiceLine.bbcode(str(report.get("speaker", marshal_name)), str(report.get("says", "")))
			if own_voice != "":
				add_output("[color=#" + Utils.COLOR_MARSHAL + "]    " + own_voice + "[/color]")
		elif msg:
			add_output("[color=#" + Utils.COLOR_INFO + "]" + marshal_name + ": " + msg + "[/color]")
		# Log sally battle details to output
		var battle_msg = report.get("battle_message", "")
		if battle_msg:
			add_output("[color=#" + Utils.COLOR_BATTLE + "]  " + battle_msg + "[/color]")
		# SF-DC-1 "Nothing unnamed" (Score Finish Step 7, October 4, 2026): the
		# row has carried Berthier's report since WO-33, and nothing drew it —
		# so a battle a standing order fought printed its outcome and dropped
		# everything else, the doctrine lines among it (the T10 census). It
		# renders as the autonomous attacks' report does (PT-F1).
		if report.get("battle_report") is Dictionary and not report.battle_report.is_empty():
			_display_berthier_report(report.battle_report)
		var outcome = report.get("outcome", "")
		if outcome:
			var outcome_color = Utils.COLOR_SUCCESS if outcome == "victory" else Utils.COLOR_ERROR if outcome == "defeat" else Utils.COLOR_BATTLE
			add_output("[color=#" + outcome_color + "]  Result: " + outcome.capitalize() + "[/color]")
	add_output("")

	# LV-D3: no modal — straight on to the interrupts (if any) and the dispatch.
	_on_strategic_report_dismissed()


func _on_strategic_report_dismissed():
	"""Handle strategic report popup dismissed."""
	if DEBUG_VERBOSE:
		print("Strategic report popup dismissed")

	# Check if any reports have interrupts that need input
	if pending_strategic_response != null:
		var response = pending_strategic_response
		var reports = response.get("strategic_reports", [])

		# Queue up any interrupts that require input
		interrupt_queue.clear()
		for report in reports:
			if report.get("requires_input", false):
				interrupt_queue.append(report)

		# Show first interrupt if any
		if not interrupt_queue.is_empty():
			var first_interrupt = interrupt_queue.pop_front()
			# S14E-30: the briefing BEFORE the question. The dispatch was built
			# after the advance raised this very question, so its MARSHAL
			# STATUS says "HALTED … awaiting your word"; printed after the
			# answer ("Continue as Ordered" — he marches on) it contradicted
			# the log above it. Now: the briefing says halted, the question
			# follows, the answer follows, in truth order. (The pending stash
			# is consumed, so `_process_next_interrupt`'s call after the
			# answer is a no-op.)
			_show_pending_dispatch()
			_show_interrupt_popup(first_interrupt)
			return  # Don't re-enable input yet

		# Check for game over
		if response.has("game_state") and response.game_state.has("game_over"):
			if response.game_state.game_over:
				pending_strategic_response = null
				_on_campaign_over(response)  # GE-2
				return

		# Check for deferred redemption (cavalry trust penalty from end-turn)
		# FA slice-9 review (R1-5): stash, dispatch, shared tail — see
		# `_on_enemy_phase_dismissed`.
		if response.has("redemption_event"):
			_process_active_wars(response)  # PC-F48: the HUD on every branch
			pending_strategic_response = null
			pending_enemy_phase_response = null
			pending_redemption_data = response.redemption_event
			_show_pending_dispatch()
			_return_control_to_player()
			return

		# PC-F48 (S13e part 1): the reports' road never re-showed the war
		# HUD (`_on_enemy_phase_dismissed` returned before its call) — the
		# card re-appears here, as N4i's "ALWAYS refreshes" promises.
		_process_active_wars(response)

	pending_strategic_response = null
	pending_enemy_phase_response = null

	# Morning Dispatch — displayed last, right before player gets control
	_show_pending_dispatch()

	_return_control_to_player()


func _show_interrupt_popup(interrupt_data: Dictionary):
	"""Show interrupt popup for a marshal needing a decision."""
	set_input_enabled(false)

	if interrupt_popup == null:
		push_error("interrupt_popup is NULL!")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Interrupt popup not loaded![/color]")
		_process_next_interrupt()
		return

	var marshal_name = interrupt_data.get("marshal", "Marshal")
	# Row FUN, FUN-5 (FUN5-42): the popup asks a question — "awaits your
	# orders!" under the order just given read as the order lost.
	add_output("[color=#" + Utils.COLOR_BATTLE + "]" + marshal_name + " waits for your answer.[/color]")

	interrupt_popup.show_interrupt(interrupt_data)


func _on_interrupt_choice_made(marshal_name: String, response_type: String, choice: String):
	"""Handle player choosing an interrupt response."""
	if DEBUG_VERBOSE:
		print("Interrupt choice: marshal=%s, type=%s, choice=%s" % [marshal_name, response_type, choice])
	set_input_enabled(false)

	add_output("[color=#" + Utils.COLOR_COMMAND + "]> " + marshal_name + ": " + choice.replace("_", " ") + "[/color]")

	# Send to backend
	api_client.send_strategic_response(marshal_name, response_type, choice, _on_interrupt_response)


func _on_interrupt_response(response):
	"""Handle backend response to interrupt choice."""
	# CA8-25: stash BEFORE routing, the same discipline as _on_command_result
	# (:1599). The blocked-path arms rebuild a fresh response through the
	# backend's _COMBAT_PASSTHROUGH_FIELDS allowlist, which carries
	# `battle_diorama` at the top level but drops `events` entirely — so
	# `_display_battle_result`, the only other reader of a diorama and the
	# only place the "View the field" link is drawn, is never reached. And
	# this is the PRIMARY route, not the fallback: _show_interrupt_popup
	# disables the command line, so while the modal is up the typed
	# `press on` answer (which does work) is not even reachable. Without
	# this line, clicking the button the game presents and typing the same
	# answer gave two different outcomes.
	if typeof(response) == TYPE_DICTIONARY:
		# PC15-10 B4b (F9): the one stash chokepoint (the tableau, CR-7-3's
		# relayed tail, the redemption, …).
		_stash_pending_surfaces(response)
		# POSITION 7: this route BYPASSES _on_command_result — without this
		# observe, a muster "Attack Anyway" battle would never advance an
		# attack step of the School of War.
		if tutorial_overlay:
			tutorial_overlay.observe(response)
	# Row FUN, FUN-B2: the muster's "Commit the Attack" on a key battle — it
	# waits for the player's card; nothing has been fought yet, and nothing is
	# said of it in the log (the card says it). The card is routed AFTER the one
	# sync below (S14E-X121: one sync, at function level).
	var card_waits: bool = typeof(response) == TYPE_DICTIONARY and _response_has_battle_hand_route(response)
	if card_waits:
		pass
	elif response.success:
		# DDB-16 (Pre-Deploy S13b part 2): a last stand's answer prints its
		# fate on its own line, first — escaped, captured or fallen.
		if str(response.get("last_stand_fate", "")) != "":
			var fate_color = Utils.COLOR_SUCCESS if str(response.get("last_stand_fate", "")) == "escaped" else Utils.COLOR_WARNING
			add_output("[color=#" + fate_color + "]" + str(response.get("message", "")) + "[/color]")
		# A muster "Attack Anyway" RESOLVES a battle — render it with the same
		# battle / After-Action formatting a direct attack gets, not a flat
		# one-liner (was: plain text, so the confirmed battle read as a shrug).
		var events = response.get("events", [])
		var is_battle = response.has("battle_report") or (
			events.size() > 0 and str(events[0].get("type", "")) in ["battle", "bombardment", "conquest"])
		if str(response.get("last_stand_fate", "")) != "":
			pass  # DDB-16: said above
		elif is_battle:
			_display_result(response)
		else:
			var msg = response.get("message", "Order acknowledged.")
			add_output("[color=#" + Utils.COLOR_SUCCESS + "]" + msg + "[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_ERROR + "]" + response.get("message", "Error processing response.") + "[/color]")

	# S14E-X121 (S14f part 2): the ONE HUD sync -- status, treasury and its
	# projected net, the End Turn gate's lines, manpower, map, the top bar
	# (after interrupt resolution) and the rail -- after the answer's result
	# (as the old copy was) and for a refused answer too. The hand copy
	# skipped the projected net and the gate: a muster "Attack Anyway" that
	# spent the army left "(−N next turn)" and the gate's lines as they were.
	_sync_response_hud(response)

	if _battle_hand_takes(response):
		return                       # FUN-B2: the battle's card takes the flow

	# PC15-10 B4b (F9): a redemption from the interrupt's trust penalty is
	# STASHED by the chokepoint above and raised by the one tail. This arm
	# used to clear the interrupt queue ("redemption takes priority") —
	# throwing away the other marshals' questions — and to draw the dialog
	# straight after the dispatch, the stacking shape FA slice-9 (R1-5)
	# removed everywhere else.

	# A muster-confirmed attack can resolve into a CAPTURE (plunder/secure),
	# a glorious charge, or another follow-on popup. Route them through the
	# shared table so the choice is surfaced instead of silently dropped —
	# dropping the capture choice used to block the NEXT command with
	# "you must decide how to handle the captured region first!". If a
	# follow-on popup takes the flow, stop here (it owns re-enabling input).
	# PC15-10 B4b (F9): the answer's result is already rendered above, so
	# the post-ANSWER table — a redemption rides the stash, never the
	# route that would render the result a second time.
	if _route_response_ui(response, _post_answer_response_routes):
		return

	# PC15-10 B4b (F9): with questions still queued, the one chain decides
	# what comes next — what this answer stashed (its battle's tableau, the
	# redemption its trust penalty raised) before the next marshal's
	# question, which the chain raises last. With the queue drained,
	# `_process_next_interrupt()` closes the flow (the dispatch, then the tail).
	if interrupt_queue.is_empty():
		_process_next_interrupt()
	else:
		_return_control_to_player()


func _process_next_interrupt():
	"""Show next queued interrupt or re-enable input."""
	if not interrupt_queue.is_empty():
		var next_interrupt = interrupt_queue.pop_front()
		_show_interrupt_popup(next_interrupt)
	else:
		# Check for deferred redemption (cavalry trust penalty from end-turn)
		if pending_strategic_response and pending_strategic_response.has("redemption_event"):
			# FA slice-9 review (R1-5): stash, dispatch, shared tail.
			pending_redemption_data = pending_strategic_response.redemption_event
			pending_strategic_response = null
			pending_enemy_phase_response = null
			_show_pending_dispatch()
			_return_control_to_player()
			return
		# All interrupts processed
		pending_strategic_response = null
		pending_enemy_phase_response = null
		_update_war_panel_visibility()
		# Aug 30, 2026 review: this tail is a control-return tail like the
		# other four, and it was missing their shared chain. The end-turn
		# route that passes through an input-requiring interrupt early-returns
		# out of BOTH `_on_enemy_phase_dismissed` and
		# `_on_strategic_report_dismissed` ahead of their own
		# `_show_pending_dispatch()` calls — so on exactly the turns that
		# produced an interrupt worth stopping for, the Morning Dispatch was
		# stashed and never shown, and the player began the turn with no
		# briefing. The redemption arm above already knew to call it; the
		# ordinary exit did not.
		#
		# S14E-30 (October 25, 2026): the other edge of that fix. Showing the
		# dispatch only HERE printed the pre-answer snapshot ("HALTED at
		# Tyrol — awaiting your word") under the log's "Massena arrives at
		# Milan". `_on_strategic_report_dismissed` now shows it
		# BEFORE the first interrupt's question, so on that road this call is
		# a no-op (the stash is consumed). It stays as the net for any road
		# that reaches this tail with a dispatch still unshown.
		_show_pending_dispatch()
		# FA slice-9 review (R1-10): the shared tail, like the other four —
		# it raises the diorama and the petition this tail used to raise by
		# hand, and ALSO the stashed redemption and the once-per-turn poll
		# this tail never called. The queue is empty here, so the tail's own
		# interrupt arm cannot recurse.
		_return_control_to_player()


func _show_clarification_popup(response):
	"""Show clarification popup for literal marshals."""
	set_input_enabled(false)

	# CR-2: whether the backend registered a pending dialogue for this
	# question (drives the cancel round-trip that clears it)
	_clarification_backend_pending = bool(response.get("clarification_registered", false))

	var data = response.get("clarification_data", response)

	if clarification_popup == null:
		push_error("clarification_popup is NULL!")
		add_output("[color=#" + Utils.COLOR_ERROR + "]ERROR: Clarification popup not loaded![/color]")
		set_input_enabled(true)
		return

	var marshal_name = data.get("marshal", "Marshal")
	add_output("[color=#" + Utils.COLOR_MARSHAL + "]" + marshal_name + " requests clarification...[/color]")

	clarification_popup.show_clarification(data)


func _on_clarification_choice_made(marshal_name: String, chosen_target: String, strategic_type: String):
	"""Handle player selecting a clarification target."""
	_clarification_backend_pending = false
	if DEBUG_VERBOSE:
		print("Clarification choice: marshal=%s, target=%s, type=%s" % [marshal_name, chosen_target, strategic_type])
	add_output("[color=#" + Utils.COLOR_COMMAND + "]> " + marshal_name + ", target " + chosen_target + "[/color]")

	# Reissue with correct strategic keyword for the command type
	var keyword_map = {
		"PURSUE": "pursue",
		"MOVE_TO": "march to",
		"SUPPORT": "support",
		"HOLD": "hold",
	}
	var keyword = keyword_map.get(strategic_type, "pursue")
	var clarified_command = marshal_name + " " + keyword + " " + chosen_target
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(clarified_command, _on_command_result)


func _on_clarification_command(command: String):
	"""CR-2: reissue a clarification option's full command verbatim.
	The backend built the exact command ('Davout, support Ney'), so the
	popup and typed answers resolve through the same deterministic parse."""
	_clarification_backend_pending = false
	add_output("[color=#" + Utils.COLOR_COMMAND + "]> " + command + "[/color]")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(command, _on_clarification_command_result)


func _on_clarification_command_result(response):
	"""RF-4a: a confirm answered from the clarification popup — the Council
	of State's enactment, the Admiralty's Diversion — resolves an order a
	chip began on a screen still open beneath the modal. Refresh the open
	info screens now, as the objection answer already does (UI6-R4); the
	chip's own callback saw only the quote."""
	_on_command_result(response)
	_refresh_open_info_screens()


func _on_clarification_cancelled():
	"""Handle player cancelling a clarification."""
	add_output("[color=#" + Utils.COLOR_INFO + "]Order cancelled.[/color]")
	if _clarification_backend_pending:
		# CR-2: clear the backend's pending clarification question so it
		# cannot linger in the dialogue slot (it would block mailbox
		# activation until the next typed command consumed it)
		_clarification_backend_pending = false
		_retire_line_latches()   # CC-0: any send means the player moved on
		api_client.send_command("never mind", _on_command_result)
	else:
		set_input_enabled(true)
		command_input.grab_focus()


# ════════════════════════════════════════════════════════════════════════════
# SESSION 8C DIPLOMATIC POPUP HANDLERS
# ════════════════════════════════════════════════════════════════════════════

func _on_proposal_confirm_choice(action: String, data: Dictionary):
	"""Handle player response to outgoing proposal confirmation popup.
	CRITICAL: Use send_dialogue_response (direct action index), NOT send_command.
	Keyword routing in /command misroutes terms_guidance actions:
	'territory_no_ap' contains 'territory' → matches territory_yes → Belgium bug.
	See BUGFIX_PLAN_PROPOSAL_FLOW.md Bug 6."""
	# GT-Slice-4: the client-side `adjust_terms` / `revise_settlement_terms`
	# editor mounts are retired with the freeform editor — the guided
	# per-court rows on the PROPOSE surface are the deep authoring tier, and
	# a blocked REVIEW routes back to shaping via `Return to terms`. The
	# bilateral terms-guidance `adjust_terms` still resolves through the
	# option-index path below.
	# Re-front Slice 2: a per-court row affordance (focused dial / holdout
	# Ease/Drop / coverage add) carries its own structured params (scope / nation)
	# and is NOT in options[], so the index path below cannot resolve it. The
	# popup emits the affordance dict as `data`; route it through the structured
	# `action_params` dialogue path. (Whole-table dials ride in options[] and
	# resolve via the index path with their server-side `scope: "table"`.)
	_pw_table_answer_due = true   # row PW: the next /command answer is this press's (PW-R22)
	if action in SETTLEMENT_DIALOGUE_ACTIONS and (data.has("scope") or data.has("nation")):
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + _pw_dialogue_echo(action) + "[/color]")
		set_input_enabled(false)
		api_client.send_dialogue_response_with_params(action, data, _on_command_result, int(data.get("dialogue_id", -1)))
		return
	# Index-based pickers (war-purpose objectives; proposal_options) bind a
	# pure 1-based index as their action because every option shares the same
	# action string — the index is the ONLY signal of which row was clicked.
	# The backend resolves options[choice-1] directly. Was: the loop below
	# first-matched the shared action string and always sent index 1, so the
	# player's chosen war objective was silently dropped for conquest.
	if action.is_valid_int():
		add_output("[color=#" + Utils.COLOR_GOLD + "]Directing Talleyrand…[/color]")
		set_input_enabled(false)
		api_client.send_dialogue_response(int(action), _on_command_result, int(data.get("dialogue_id", -1)))
		return
	# Send the raw action directly to dialogue endpoint via 1-based option index.
	# DO NOT construct natural language — keyword routing causes mismatches.
	var options = data.get("options", [])
	var choice_index = -1
	for i in range(options.size()):
		if options[i].get("action", "") == action:
			choice_index = i + 1  # 1-based
			break
	if choice_index > 0:
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + _pw_dialogue_echo(action) + "[/color]")
		set_input_enabled(false)
		# W6-0 (BUG-CA-7): bind the answer to the dialogue this popup rendered.
		api_client.send_dialogue_response(choice_index, _on_command_result, int(data.get("dialogue_id", -1)))
	else:
		if action in SETTLEMENT_DIALOGUE_ACTIONS:
			add_output("[color=#" + Utils.LOG_ALARM + "]Settlement popup action lost its dialogue option: %s[/color]" % action)
			set_input_enabled(false)
			if proposal_confirm_popup:
				proposal_confirm_popup.show_dialogue(data)
			return
		# Fallback for unknown actions — use old keyword path
		var target = data.get("target_nation", "Unknown")
		var _ACTION_KEYWORD_MAP = {
			"execute_proposal": "send",
			"modify_harsh": "harsh",
			"modify_generous": "generous",
			"expand_options": "adjust",
			"send_override": "proceed",
			"send_suggested": "trust",
			"apply_suggestion": "trust",
			"start_mission": "begin",
			"dismiss": "dismiss",
			"reconsider": "reconsider",
			"elaborate": "elaborate",
			"expand_to_proposal": "elaborate",
			"review_counter": "review",
			"accept_with_conflict": "accept",
			"cancel_mission": "cancel",
			"force_declare_war": "proceed",
			"accept_ai_proposal": "accept",
			"reject_ai_proposal": "reject",
			"accept_counter_offer": "accept",
			"reject_counter_offer": "reject",
		}
		var keyword = _ACTION_KEYWORD_MAP.get(action, action)
		var command = "Talleyrand, %s the %s proposal" % [keyword, target]
		add_output("[color=#" + Utils.COLOR_GOLD + "]Directing Talleyrand: %s[/color]" % keyword)
		set_input_enabled(false)
		api_client.send_command(command, _on_command_result)

func _on_incoming_proposal_choice(choice: String, data: Dictionary):
	"""Handle player response to AI diplomatic proposal.
	PL-27: Uses typed dialogue response instead of synthesized command."""
	var from_nation = data.get("from_nation", "Unknown")
	var is_moment = bool(data.get("is_moment", false))
	if choice == "dismiss":
		# PL-27 Mailbox UX: Hide popup, keep proposal in backend for later
		_dismissed_proposal_nation = _proposal_dismiss_key(data)
		if is_moment:
			# S14C-X22: a moment letter has no court to name.
			add_output("[color=#" + Utils.COLOR_GOLD + "]Setting aside " + str(data.get("title", "the letter")) + ". Click the envoy badge to revisit.[/color]")
		else:
			# S14E-18 (S14f part 2): the lock is said AT THE CLICK — a set-aside
			# letter still stands, and while it does the Cabinet stays shut
			# (`dialogue_pending`). The court by its printed form, as the
			# answer's echo below names it; a call to arms stands to its
			# answer-by turn. A moment letter (above) never locks the wizard.
			var setting_aside_court = str(data.get("from_nation_display", Utils.display_nation_name(str(from_nation))))
			var lock_by_turn = int(data.get("answer_by_turn", 0)) if bool(data.get("is_call_to_arms", false)) else 0
			# S14G-6 / S14G-D3 (Pre-Deploy S14h part 1, October 26, 2026): the
			# echo says the lock only when this letter HOLDS it (the backend's
			# `locks_cabinet`); a lesser court's routine letter waits in the
			# mailbox and the Cabinet stays open - it used to claim a lock it
			# did not keep.
			if bool(data.get("locks_cabinet", false)):
				add_output("[color=#" + Utils.COLOR_GOLD + "]Setting aside %s's proposal — %s Click the envoy badge to revisit.[/color]" % [setting_aside_court, Utils.cabinet_shut_line(lock_by_turn)])
			else:
				add_output("[color=#" + Utils.COLOR_GOLD + "]Setting aside %s's proposal — it waits in the mailbox until the turn ends, and the Cabinet stays open. Click the envoy badge to revisit.[/color]" % setting_aside_court)
		# Row BA, BA-3 (found pressing the real client): "Not Now" is a control
		# return like every other. The letter rides an order's answer and is
		# routed first; a table that answer stashed (the battle just fought, a
		# day's closing frame) then waited for the NEXT order to be shown.
		_return_control_to_player()
		return
	# LV-3 (row EP F2): the court's printed form and the answer as a word —
	# the backend owns both (`from_nation_display`, `choice_display`); the
	# raw tag and the raw token are the fallback for a payload without them.
	var responding_court = str(data.get("from_nation_display", Utils.display_nation_name(str(from_nation))))
	var choice_labels = data.get("choice_display", {})
	var responding_choice = str(choice)
	if choice_labels is Dictionary and choice_labels.has(choice):
		responding_choice = str(choice_labels[choice])
	if is_moment:
		add_output("[color=#" + Utils.COLOR_GOLD + "]Answering " + str(data.get("title", "the letter")) + ": " + responding_choice + "[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_GOLD + "]Responding to %s's proposal: %s[/color]" % [responding_court, responding_choice])
	set_input_enabled(false)
	# W6-0 (BUG-CA-7): answer the proposal this popup RENDERED, not whatever
	# is on top of the dialogue stack by the time the response arrives.
	api_client.send_dialogue_response(choice, _on_command_result, int(data.get("dialogue_id", -1)))

func _on_talleyrand_objection_choice(choice: String, data: Dictionary):
	"""Handle player response to Talleyrand's diplomatic objection.
	Session 6: Uses a typed objection endpoint instead of synthesized commands."""
	if choice == "proceed":
		add_output("[color=#" + Utils.COLOR_GOLD + "]Overriding Talleyrand's objection...[/color]")
	elif choice == "modify":
		add_output("[color=#" + Utils.COLOR_GOLD + "]Reviewing the proposal again...[/color]")
	else:
		add_output("[color=#" + Utils.COLOR_INFO + "]Proposal cancelled.[/color]")
	set_input_enabled(false)
	api_client.send_diplomatic_objection_response(choice, data, _on_command_result)

func _on_sabotage_discovery_choice(choice: String, data: Dictionary):
	"""Handle player response to sabotage discovery.
	Session 6: Uses typed dialogue response instead of synthesized command."""
	var action = {
		"confront": "confront_sabotage",
		"overlook": "overlook_sabotage",
	}.get(choice, choice)
	add_output("[color=#" + Utils.COLOR_GOLD + "]%s Talleyrand's sabotage...[/color]" % choice.capitalize())
	set_input_enabled(false)
	# FA-N5: answer the dialogue this modal RENDERED, not whatever is on top.
	api_client.send_dialogue_response(action, _on_command_result, int(data.get("dialogue_id", -1)))

# PL-23: _on_talleyrand_redemption_choice removed (trust system deleted)

func _on_vassal_rebellion_choice(choice: String, data: Dictionary):
	"""Handle player response to vassal rebellion imminent.
	Session 6: Uses typed dialogue response instead of synthesized command."""
	var action = {
		"invest": "invest_vassal_rebellion",
		"garrison": "garrison_vassal_rebellion",
		"accept": "accept_vassal_rebellion",
	}.get(choice, choice)
	var nation = data.get("nation", "unknown")
	add_output("[color=#" + Utils.COLOR_GOLD + "]Vassal %s: %s[/color]" % [nation, choice])
	set_input_enabled(false)
	# FA-N5: without this id the backend could not tell that "Accept Risk"
	# about Holland was not "Accept" on an envoy's letter — and it signed the
	# letter. Measured on the 1805 boot: PEACE -> NON_AGGRESSION with Prussia.
	api_client.send_dialogue_response(action, _on_command_result, int(data.get("dialogue_id", -1)))

func _on_commitment_paradox_choice(choice: String, data: Dictionary):
	"""Handle player response to commitment paradox popup (Fix 15).
	Routes through dialogue response system (option index), not regular commands.
	Backend pending_diplomatic_dialogue has options[0]=honor_defender, options[1]=break."""
	var defender = str(data.get("defender", "unknown"))
	var attacker = str(data.get("attacker", "unknown"))
	set_input_enabled(false)
	if choice == "honor_defender":
		add_output("[color=#" + Utils.COLOR_GOLD + "]Honoring alliance with %s — declaring war on %s![/color]" % [defender, attacker])
		# FA-N5: an OPTION INDEX is the most dangerous shape to send blind —
		# it names no verb at all, so the backend applies it to options[0] of
		# whatever dialogue is current. The id is what makes "1" mean this
		# paradox.
		api_client.send_dialogue_response(1, _on_command_result, int(data.get("dialogue_id", -1)))  # Option 1: honor_defender
	elif choice == "break_defender_alliance":
		add_output("[color=#" + Utils.COLOR_ERROR + "]Breaking alliance with %s — siding with %s.[/color]" % [defender, attacker])
		api_client.send_dialogue_response(2, _on_command_result, int(data.get("dialogue_id", -1)))  # Option 2: break_defender_alliance
	else:
		# WO-39: input was disabled above and BOTH sends live inside the two
		# branches. A third emitted choice used to leave input disabled with
		# no request in flight — and ESC cannot open the pause menu while a
		# modal is visible, so that state was unrecoverable. Any world-swap
		# modal raise puts weight on this handler; the unknown arm must hand
		# the terminal back.
		push_error("Unknown commitment paradox choice: " + choice)
		set_input_enabled(true)
		command_input.grab_focus()


func _on_top_bar_menu_clicked():
	"""UI-6: the top-bar gear. Review fix UI6-GD-1: close any open screen
	FIRST (the ESC invariant — pause never coexists with a screen, whose
	_input handlers would stay live beneath the translucent overlay)."""
	if pause_menu and pause_menu.visible:
		pause_menu.close_menu()
		return
	if pause_menu and not _is_modal_dialog_open():
		# UXR-D4: the pause menu unpins the Side Desk as well.
		if top_bar:
			top_bar.close_everything()
		pause_menu.open_menu()


func _on_open_envoys_button_pressed():
	_on_envoy_clicked()


func _on_wizard_open_envoys_requested():
	_on_envoy_clicked()


func _on_dispatch_open_envoys_requested():
	_on_envoy_clicked()


func _on_notification_review_requested(review_target: String, route_id: String = "", war_id: String = ""):
	# Row BA, BA-3: "The day at <field> hangs" — its rail row opens the table.
	if review_target == "battle_day":
		_open_battle_day(route_id)
		return
	if review_target == "diplomacy_wizard":
		_open_diplomacy_wizard()
		return
	# PC15-10 B1: an AUDIENCE-tier petition's rail row — "Hear him".
	if review_target == "marshal_petition":
		_open_marshal_audience()
		return
	if review_target == "ally_settlement_petition_popup":
		_on_envoy_clicked()
		return
	# S14C-X14: a moment letter's rail row opens the letter itself (its
	# mailbox id in `route_id`) — one click, even behind a standing offer.
	if review_target == "moment_letter":
		if route_id.is_valid_int() and int(route_id) > 0:
			api_client.activate_mailbox_item(int(route_id), _on_mailbox_activate_result)
		else:
			_on_envoy_clicked()
		return
	# Aug 23, 2026 (user: "there's no way to do it without menuing"): the
	# reward-rail rows now open the reward dialog on the marshal they name,
	# instead of telling the player to go and find him. `route_id` carries the
	# name; the overview endpoint already ships every card the dialog needs.
	if review_target == "marshal_reward":
		_open_reward_for_marshal(route_id)
		return
	# WAR_SETTLEMENT_ALLY_PARTICIPATION_SPEC §11.6 — settlement events
	# either route to the live settlement review (war still active) or
	# fall back to the diplomatic ledger settlements section once the
	# war archives. Both targets land on the diplomatic ledger
	# CanvasLayer 50 surface for now; the settlement-review tab handle
	# is forwarded so the ledger can deep-link into recent settlements.
	if review_target == "settlement_review" or review_target == "ledger_settlements":
		if top_bar:
			if top_bar.has_method("open_diplomatic_ledger_review"):
				top_bar.open_diplomatic_ledger_review("ledger_settlements", route_id, war_id)
			else:
				top_bar.toggle_screen("diplomatic_ledger")
		return
	if review_target == "diplomatic_ledger" and top_bar:
		top_bar.toggle_screen("diplomatic_ledger")
		return
	if review_target.begins_with("ledger_") and top_bar:
		if top_bar.has_method("open_diplomatic_ledger_review"):
			top_bar.open_diplomatic_ledger_review(review_target, route_id, war_id)
		else:
			top_bar.toggle_screen("diplomatic_ledger")


func _on_envoy_clicked():
	"""Handle mailbox button click — Session 2 follow-up: open mailbox panel."""
	if _pending_envoy_request_active:
		return
	# Aug 23, 2026: the latch is NOT cleared here. The lapse warning's first
	# instruction is "Click Open Envoys to review now" — clearing it meant
	# following the game's own advice reset the confirmation and sent the
	# player back to the warning, forever. Reviewing the letters is part of
	# answering the warning, not a change of mind.
	#
	# ...and because the latch survives, the PROMPT must survive with it. The
	# review round caught this as the one place where the confirmation was
	# armed and the indicator hidden: close the panel, which grab-focuses the
	# command line, and a single Enter lapsed every unanswered envoy with
	# nothing on screen saying a confirmation was pending. Armed-and-visible
	# is one state.
	if not _awaiting_end_turn_confirmation:
		_set_open_envoys_prompt_visible(false)
	_dismissed_proposal_nation = ""  # Clear so popup can show again
	_pending_envoy_request_active = true
	api_client.get_mailbox(_on_mailbox_list_result)

func _on_mailbox_list_result(response: Dictionary):
	"""Handle GET /mailbox response — show mailbox panel or direct-open single item."""
	_pending_envoy_request_active = false
	if not response.get("success", false):
		add_output("[color=#" + Utils.COLOR_GOLD + "]%s[/color]" % str(
			response.get("message", "Unable to reach the envoy at this time.")
		))
		# IGR-F: `_show_pending_envoy_digest` left input disabled expecting the
		# panel to own the hand-back. If it never opens, hand it back here or
		# the terminal is locked with nothing on screen to unlock it — through
		# the one tail (PC15-10 B4b).
		_return_control_to_player()
		return
	var count = int(response.get("count", 0))
	var items = response.get("items", [])
	if top_bar and top_bar.has_method("update_mailbox_count"):
		top_bar.update_mailbox_count(count)
	_set_pending_envoy_count(count)
	if count == 0:
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + _no_envoys_line() + "[/color]")
		_return_control_to_player()  # PC15-10 B4b: the one tail
		return
	# IGR-F: a letter-book row is answered IN the panel, so the count==1
	# shortcut below must not divert it into the very modal the digest exists
	# to replace. Any digest content opens the panel.
	var digest = response.get("envoy_digest")
	var has_digest = typeof(digest) == TYPE_DICTIONARY and int(digest.get("count", 0)) > 0
	if count == 1 and not has_digest:
		# Single item: reopen directly if already active, otherwise activate it.
		var item = items[0] if items.size() > 0 else {}
		var mailbox_id = int(item.get("mailbox_id", 0))
		var is_active = str(item.get("state", "")) == "ACTIVE"
		if is_active:
			api_client.get_pending_envoy(_on_pending_envoy_result)
		elif mailbox_id > 0:
			api_client.activate_mailbox_item(mailbox_id, _on_mailbox_activate_result)
		else:
			add_output("[color=#" + Utils.COLOR_GOLD + "]That diplomatic item could not be opened.[/color]")
			set_input_enabled(true)
			command_input.grab_focus()
		return
	# 2+ items, or any letter-book content: show the browsable panel
	if mailbox_panel:
		mailbox_panel.show_mailbox(response)
	else:
		set_input_enabled(true)
		command_input.grab_focus()

func _on_pending_envoy_result(response: Dictionary):
	"""Handle pending envoy recovery — reopen the active proposal popup."""
	_pending_envoy_request_active = false
	var envoy_ct = int(response.get("pending_envoy_count", 0))
	if top_bar and top_bar.has_method("update_mailbox_count"):
		top_bar.update_mailbox_count(envoy_ct)
	_set_pending_envoy_count(envoy_ct)
	if not response.get("success", false):
		add_output("[color=#" + Utils.COLOR_GOLD + "]%s[/color]" % str(
			response.get("message", "Unable to reach the envoy at this time.")
		))
		return
	if not response.get("has_pending", false):
		add_output("[color=#" + Utils.COLOR_GOLD + "]" + _no_envoys_line() + "[/color]")
		return
	var dtype = response.get("dialogue_type", "")
	if dtype in ["incoming_proposal", "counter_offer", "counter_offer_response", "incoming_ultimatum"]:
		var proposal_data = response.get("incoming_proposal", {})
		if incoming_proposal_popup and proposal_data.size() > 0:
			set_input_enabled(false)
			incoming_proposal_popup.show_proposal(proposal_data)
		else:
			add_output("[color=#" + Utils.COLOR_GOLD + "]An envoy is waiting but the proposal data could not be retrieved.[/color]")
	elif dtype == "incoming_settlement_offer":
		# SC-5 reversal commit 2 (Slice G1): open the incoming
		# settlement offer popup. The pending-envoy response returns
		# the popup payload under `incoming_settlement_offer`.
		var offer_data = response.get("incoming_settlement_offer", {})
		if proposal_confirm_popup and offer_data is Dictionary and offer_data.size() > 0:
			set_input_enabled(false)
			proposal_confirm_popup.show_dialogue(offer_data)
		else:
			add_output("[color=#" + Utils.COLOR_GOLD + "]A settlement offer is waiting but the popup data could not be retrieved.[/color]")
	elif dtype in ["conflict_alert", "settlement_confirm", "ally_settlement_petition"]:
		_show_confirm_dialogue_from_response(response, "A diplomatic alert is pending.")
	else:
		# R7 (Aug 2026 health-check audit): never show a raw snake_case
		# dtype — humanize before it can reach the terminal. This arm is
		# unreachable today (the backend only sets dialogue_type for the
		# handled families) but is the trap the next dtype would spring.
		add_output("[color=#" + Utils.COLOR_GOLD + "]Pending diplomatic matter: %s[/color]" % str(dtype).replace("_", " ").capitalize())

func _on_mailbox_row_action(mailbox_id: int, action: String):
	"""IGR-F: Accept / Decline one letter without leaving the letter-book."""
	if _pending_envoy_request_active:
		return
	_pending_envoy_request_active = true
	api_client.respond_to_mailbox_item(mailbox_id, action, _on_mailbox_row_action_result)

func _on_mailbox_row_action_result(response: Dictionary):
	"""Render one letter's outcome inline and refresh the letter-book.

	Deliberately NOT routed through _on_command_result: that would run the
	modal route table and could raise a popup UNDER the open panel (layer 119
	sits above every dialog slot). Anything the answer promoted surfaces on
	the player's next command, through the normal path."""
	# POSITION 7 (FA-N78): the letter-book is deliberately isolated from the
	# modal route table (see the docstring) — which is a statement about
	# ROUTING, not about the tutor. observe() routes nothing, so feeding it
	# here is safe and is the only way a letter-book answer reaches the
	# School at all.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)

	_pending_envoy_request_active = false
	# S14E-29: the HUD syncs like every other road — the Gold label and its
	# projected net, the Actions / Admin counters, the manpower line, the map,
	# the notification bar and (inside it) the top bar. This handler called
	# only the top-bar half, so an Accept that moved the treasury or spent
	# actions left the header stale (it read 244 while the Admiralty read
	# 326). The sync is NOT the modal route table the docstring avoids: it
	# raises nothing, and it runs before the panel re-fetch below.
	_sync_response_hud(response)
	var msg = str(response.get("message", "")).strip_edges()
	if msg != "":
		var colour = Utils.COLOR_INFO if response.get("success", false) else Utils.COLOR_GOLD
		add_output("[color=#" + colour + "]" + Utils.humanize_nation_keys_in_text(msg) + "[/color]")
	if not response.get("success", false):
		# Aug 23, 2026: when the refusal is "something else is before you",
		# the letter-book must get OUT OF THE WAY. It is CanvasLayer 119 and
		# the dialogue modals it points at are 110 — so the panel was drawn on
		# top of the very matter it was telling the player to go and settle,
		# which is why the report was "i see nothing else to resolve".
		if response.get("activation_blocked", false):
			if mailbox_panel and mailbox_panel.visible:
				mailbox_panel.hide()
			set_input_enabled(true)
			command_input.grab_focus()
			return
		# Re-enable the buttons: the letter is still there to answer.
		if mailbox_panel and mailbox_panel.visible:
			mailbox_panel.set_row_buttons_enabled(true)
		return
	# Re-FETCH rather than mutate in place. A row can also vanish without
	# being answered — coalition formation removes every live proposal from a
	# joining court — so "the row I clicked is gone" is never proof of
	# anything. The server's list is the only truth.
	if mailbox_panel and mailbox_panel.visible:
		_pending_envoy_request_active = true
		api_client.get_mailbox(_on_mailbox_refresh_result)

func _on_mailbox_refresh_result(response: Dictionary):
	"""Re-render the open letter-book, or close it when the desk is clear."""
	_pending_envoy_request_active = false
	var count = int(response.get("count", 0))
	if top_bar and top_bar.has_method("update_mailbox_count"):
		top_bar.update_mailbox_count(count)
	_set_pending_envoy_count(count)
	if not mailbox_panel:
		return
	if not response.get("success", false) or count == 0:
		mailbox_panel.hide()
		_on_mailbox_panel_closed()
		return
	mailbox_panel.show_mailbox(response)

func _on_mailbox_item_selected(mailbox_id: int, is_active: bool, item_type: String):
	"""Handle click on a mailbox item row."""
	if is_active:
		# Active item: just reopen via /pending_envoy
		api_client.get_pending_envoy(_on_pending_envoy_result)
	else:
		# Queued item: activate it first via POST /mailbox/activate
		api_client.activate_mailbox_item(mailbox_id, _on_mailbox_activate_result)

func _on_mailbox_activate_result(response: Dictionary):
	"""Handle POST /mailbox/activate response — open the newly active item."""
	# POSITION 7 (FA-N78): the letter-book is deliberately isolated from the
	# modal route table (see the docstring) — which is a statement about
	# ROUTING, not about the tutor. observe() routes nothing, so feeding it
	# here is safe and is the only way a letter-book answer reaches the
	# School at all.
	if typeof(response) == TYPE_DICTIONARY and tutorial_overlay:
		tutorial_overlay.observe(response)

	var act_ct = int(response.get("count", 0))
	if top_bar and top_bar.has_method("update_mailbox_count"):
		top_bar.update_mailbox_count(act_ct)
	_set_pending_envoy_count(act_ct)
	if not response.get("success", false):
		add_output("[color=#" + Utils.COLOR_GOLD + "]%s[/color]" % str(
			response.get("message", "Could not activate that item.")
		))
		# Hand control back on EVERY failure, not only the blocked one. The
		# review round caught the hand-back nested inside the `blocked` branch:
		# api_client synthesises `{success: false}` for a timeout, a connection
		# failure, a JSON parse error and any non-200, none of which carry
		# `activation_blocked` — so a backend hiccup with the letter-book open
		# left the command line, Send, End Turn and Diplomacy all disabled with
		# nothing on screen, recoverable only by F1.
		set_input_enabled(true)
		command_input.grab_focus()
		# The panel (layer 119) covers the dialogue modals (110) it is naming,
		# so a BLOCKED activation additionally has to clear the screen or the
		# player is told to settle something invisible.
		if response.get("activation_blocked", false):
			if mailbox_panel and mailbox_panel.visible:
				mailbox_panel.hide()
		return
	var dtype = str(response.get("dialogue_type", ""))
	if dtype in ["incoming_proposal", "counter_offer", "counter_offer_response", "incoming_ultimatum"]:
		var proposal_data = response.get("incoming_proposal", {})
		if incoming_proposal_popup and proposal_data.size() > 0:
			set_input_enabled(false)
			incoming_proposal_popup.show_proposal(proposal_data)
		else:
			add_output("[color=#" + Utils.COLOR_GOLD + "]Item activated but popup data missing.[/color]")
	elif dtype == "incoming_settlement_offer":
		# SC-5 reversal commit 2 (Slice G1): open the incoming
		# settlement offer popup. The mailbox-activate response
		# returns the popup payload under `incoming_settlement_offer`.
		var offer_data = response.get("incoming_settlement_offer", {})
		if proposal_confirm_popup and offer_data is Dictionary and offer_data.size() > 0:
			set_input_enabled(false)
			proposal_confirm_popup.show_dialogue(offer_data)
		else:
			add_output("[color=#" + Utils.COLOR_GOLD + "]Item activated but settlement-offer popup data missing.[/color]")
	elif dtype in ["conflict_alert", "settlement_confirm", "ally_settlement_petition"]:
		_show_confirm_dialogue_from_response(response, "Item activated but alert data missing.")
	else:
		# S14C-X11: a letter of a kind this client cannot open says so, and
		# hands the terminal back (the row click hid the panel).
		add_output("[color=#" + Utils.COLOR_GOLD + "]That letter cannot be opened here, Sire ("
			+ str(dtype).replace("_", " ") + ").[/color]")
		_return_control_to_player()

func _on_mailbox_panel_closed():
	"""Mailbox panel closed without selecting an item.

	IGR-F: the letter-book can be raised by `_show_pending_envoy_digest`,
	which leaves input disabled the way the Proclamation does — so closing it
	is what hands control back, through the one tail (PC15-10 B4b), so a
	surface stashed behind the letter-book still gets its turn."""
	_return_control_to_player()


func _on_wizard_command_selected(command: String):
	"""Handle wizard action selection — execute constructed command (§2 Step 3)."""
	if command.is_empty():
		return

	# Add to history
	_add_to_history(command)

	# Display the command in terminal
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")

	# Disable input while processing
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)

	if tutorial_overlay:
		tutorial_overlay.note_sent(command)

	# Send to backend via normal command flow
	api_client.send_command(command, _on_command_result)


func _on_commission_requested(candidate_name: String):
	"""Marshal Recruitment: a [Commission X] button — the typed command
	through the reward pipeline (history, echo, Generals refresh)."""
	if candidate_name.is_empty():
		return
	_on_reward_command("commission " + candidate_name)


func _on_title_requested(marshal_name: String):
	"""Row MC: a [Confer: ...] chip - POST /confer_title, the answer where the
	other Generals actions show theirs, the screen refreshed in place."""
	if marshal_name.is_empty() or _chip_command_in_flight:
		return
	if command_input == null or not command_input.editable:
		# an end turn or a command is on the wire (as `_on_notification_action_requested`): say so
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	_chip_command_in_flight = true
	api_client.confer_title(marshal_name, _on_title_result)


func _on_title_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if top_bar and top_bar.screens.has("generals"):
		var generals_screen = top_bar.screens["generals"]
		if generals_screen and generals_screen.has_method("refresh_if_open"):
			generals_screen.refresh_if_open()
	_ui6_toast_reply(response)


func _on_notification_action_requested(command: String):
	"""A rail row's own action button.

	UX23-A review round. `_on_reward_command`'s `_chip_command_in_flight`
	latch is set ONLY by the chip pipelines — the three terminal send paths
	(`_execute_command`, `_send_end_turn`, `_on_wizard_command_selected`)
	never touch it. Every one of them does call `set_input_enabled(false)`,
	and the rail is hidden outright while a modal owns focus, so while the
	rail is CLICKABLE an un-editable command line means exactly one thing: a
	request is already on the wire. Firing into that queued a second POST
	behind an end-turn — echoing the order above output that had not been
	rendered yet, and spending an administrative action against a world the
	player had not seen.

	Before this slice every rail button was local (Keep, Reward…, Open Ledger)
	or a no-op dismiss, so nothing here had ever needed the guard.
	"""
	if command.is_empty():
		return
	if not command_input.editable:
		# Say so. A silently swallowed click on a button that names a price
		# is indistinguishable from a broken button.
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	_on_reward_command(command)


func _on_reward_command(command: String):
	"""A reward-dialog button — same pipeline as a typed command, then
	refresh the Generals screen so the card shows the new estate/rente."""
	if command.is_empty() or _chip_command_in_flight:
		return
	_chip_command_in_flight = true
	Utils.order_taken = true  # S12 part 2: the chip may say "Sent"
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(command, _on_reward_command_result)


func _on_reward_command_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if top_bar and top_bar.screens.has("generals"):
		var generals_screen = top_bar.screens["generals"]
		if generals_screen and generals_screen.has_method("refresh_if_open"):
			generals_screen.refresh_if_open()
	_ui6_toast_reply(response)      # Session UI-6 (decision 15): sent from behind a screen, it says so
	_ui6_order_answered(response)   # Session UI-6 (N4): a card verb's answer re-selects


func _on_vassal_command(command: String):
	"""A Vassals-tab chip — same pipeline as a typed command, then refresh
	the diplomatic ledger in place so loyalty/DP/chips update."""
	if command.is_empty() or _chip_command_in_flight:
		return
	_chip_command_in_flight = true
	Utils.order_taken = true  # S12 part 2: the chip may say "Sent"
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(command, _on_vassal_command_result)


func _on_vassal_command_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if top_bar and top_bar.screens.has("diplomatic_ledger"):
		var ledger_screen = top_bar.screens["diplomatic_ledger"]
		if ledger_screen and ledger_screen.has_method("refresh_if_open"):
			ledger_screen.refresh_if_open()


func _on_naval_command(command: String):
	"""NV-6 — an Admiralty chip. Same pipeline as a typed command, then
	refresh the strategic ledger in place so posture, the Crossings board
	and the gate terms all update under the click."""
	if command.is_empty() or _chip_command_in_flight:
		return
	_chip_command_in_flight = true
	Utils.order_taken = true  # S12 part 2: the chip may say "Sent"
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(command, _on_naval_command_result)


func _on_naval_command_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if top_bar and top_bar.screens.has("ledger"):
		var ledger_screen = top_bar.screens["ledger"]
		if ledger_screen and ledger_screen.has_method("refresh_if_open"):
			ledger_screen.refresh_if_open()


func _on_correspondence_read_letter(mailbox_id: int) -> void:
	"""RE-C: the Correspondence's "Read the letter ▸" — the rail card's road
	(`POST /mailbox/activate`); the view closed itself before emitting."""
	if mailbox_id <= 0 or api_client == null:
		return
	api_client.activate_mailbox_item(mailbox_id, _on_mailbox_activate_result)


func _on_mailbox_correspondence_requested() -> void:
	"""RE-C: the letter-book's footer — the panel hid itself; control returns
	through the one tail, the Dispatch opens and turns to the page (now, or
	as soon as its GET lands)."""
	_return_control_to_player()
	if top_bar == null or dispatch_view == null:
		return
	if top_bar.has_method("toggle_screen") and str(top_bar.get("active_screen")) != "dispatch":
		top_bar.toggle_screen("dispatch")
	if dispatch_view.has_method("open_correspondence"):
		dispatch_view.open_correspondence()


func _on_ledger_assess_requested():
	"""Talleyrand tab [Assess the Situation] — the war room renders in the
	terminal, so close the ledger before sending the W6-9 verb."""
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	_on_wizard_command_selected("Talleyrand, assess our situation")


# ═══════ UI-6: REGION ACTION PANEL (map provinces answer a click) ═══════

func _on_map_region_clicked(region_name: String, by_door: bool = false):
	"""Open the Region Action Panel for a clicked province. Map input is
	already disabled while screens are open; modals block via the guard.
	UX pass July 16: clicking the already-open province toggles the panel
	closed, and the clicked province stays lit on the map while it's open.
	Row IC: `by_door` — a row of the desk opens the province through this
	same function (the panel keeps its ONE door, S14G-X66). No click was
	made, so no click gesture is read and an open panel is not toggled shut."""
	if region_panel == null or region_name == "":
		return
	if _is_screen_open() or _is_modal_dialog_open():
		return
	if not by_door:
		# CC-3: with a corps selected the click is an ORDER gesture (a card,
		# never the panel) — while the line is empty; a draft owns the clicks
		# (CC-X12: a line filled by code lets the selection go first).
		var drafting: bool = command_input.text.strip_edges() != ""
		if _order_engaged() and drafting:
			_clear_order_selection()
		# CC-5: Ctrl-click on a piece of ours gathers him into the group (or lets
		# him out of it) — on an empty line only (a draft owns the clicks).
		if not drafting and _click_groups_a_marshal():
			return
		if _order_group.size() >= 2:
			_group_click(region_name)
			return
		if _order_marshal != "":
			# Session UI-6 (N3): the left path — another of ours is picked, not supported
			_order_click(region_name, _last_click_target_key())
			return
		# CC-1: a click while the line waits for a name writes the name there
		# (the province, or the piece clicked) instead of opening the panel.
		if _click_writes_a_name(region_name):
			return
		# CC-3: on an EMPTY line a plain click on a piece of ours selects him.
		if _click_selects_a_marshal():
			return
		if region_panel.visible and region_panel.current_region() == region_name:
			region_panel.close_panel()
			return
	# S14G-15 (Pre-Deploy S14h part 2, October 26, 2026): a tall reply
	# raises the command window to its tallest until the next SEND, and a map
	# click is not a send — the province panel opened above it was clamped to
	# its 120-px floor with the march list below the fold. Opening the panel
	# is the player turning from the reply to the map: the window goes back
	# (`_end_reply`) first, so the panel is fitted against the window the
	# player owns, not the raise. (A raise that arrives while the panel is
	# open is region_panel's own dock-beside arm.)
	_end_reply()
	region_panel.show_region(region_name, map_area)
	if map_area and map_area.has_method("set_selected_region"):
		map_area.set_selected_region(region_name)


func _refresh_command_placeholder() -> void:
	"""S14E-21: make Esc's release rung visible. One Esc on the focused line
	(with nothing open) lets it go, and the next Esc opens the pause menu — a
	ladder whose middle rung showed nothing (four pause menus by accident in
	the DD-B record). While the OPEN command line is unfocused and empty its
	placeholder now says what Esc and a click do; focused, or closed by the
	input gate (it cannot be typed into), it reads the default. The label only
	shows on an empty line, so a draft is never covered. Wired to the line's
	focus_entered / focus_exited in `_ready` and refreshed by
	`set_input_enabled`, the gate."""
	if command_input == null:
		return
	if command_input.editable and not command_input.has_focus():
		command_input.placeholder_text = COMMAND_PLACEHOLDER_RELEASED
	elif Utils.explanations_folded():
		command_input.placeholder_text = LINE_IDEAS_PLACEHOLDER   # row PW part 3 (was COMMAND_PLACEHOLDER_EXAMPLE, Session UI-6)
	else:
		command_input.placeholder_text = COMMAND_PLACEHOLDER_FOCUSED


func _retire_line_latches() -> void:
	"""CC-0: a chip or a dialogue answer is a SEND, and a send means the player
	moved on — the end-turn confirmation is disarmed (else: warning, a chip,
	then a bare Enter on the empty line ended the turn), a pending relay is
	retired, and an offer held beside the line is dropped. `_execute_command`
	keeps its own pinned clears; every other sender calls this."""
	_awaiting_end_turn_confirmation = false
	_set_open_envoys_prompt_visible(false)
	pending_relay_command = ""
	pending_remedy_command = ""   # CF-4
	_last_relay_fill = ""
	_offered_command = ""
	_clear_order_selection()      # CC-3: a send lets a selected corps go
	_ui5_close_log()              # Session UI-6: and folds the bar's open log


func _input(event: InputEvent) -> void:
	"""CC-0 TYPE-THROUGH. A map press releases the line's focus (pinned in
	`map_renderer_base.gd`), after which the next bare key was a HOTKEY — so
	`Soult, march to `, a click on the map, then `e…` ENDED THE TURN, and
	L/T/G/D/R/N/Tab/M/+/- did their own things. With a draft on the line, a
	printable key, Backspace, Delete or Enter goes to the draft instead. The
	arrow keys still pan; an empty line keeps every hotkey."""
	if _pw_replay_running and _pw_replay_skips(event) \
			and not (battle_diorama != null and battle_diorama.visible):   # FUNB1-12: a press on the battle is the battle's
		# row PW part 2: any press ends the map's telling — the report opens at once
		_pw_replay_finish(true)
		get_viewport().set_input_as_handled()
		return
	_ui6_press_outside_folds_the_log(event)   # Session UI-6: never consumes the press
	if not (event is InputEventKey) or not event.pressed:
		return
	if event.ctrl_pressed or event.alt_pressed or event.meta_pressed:
		return
	if not _type_through_ready():
		return
	var key: int = event.keycode
	var code: int = event.unicode
	var printable := code >= 32 and code != 127
	if not (printable or key in [KEY_ENTER, KEY_KP_ENTER, KEY_BACKSPACE, KEY_DELETE]):
		return   # not text (an arrow pans, Tab toggles, Esc…): focus stays put
	var caret: int = clampi(command_input.caret_column, 0, command_input.text.length())
	command_input.grab_focus()
	_resume_editing()
	command_input.caret_column = caret
	if key == KEY_ENTER or key == KEY_KP_ENTER:
		get_viewport().set_input_as_handled()
		_execute_command()
		return
	if key == KEY_BACKSPACE:
		if caret > 0:
			command_input.delete_text(caret - 1, caret)
			command_input.caret_column = caret - 1
		get_viewport().set_input_as_handled()
		_on_command_text_changed(command_input.text)
		return
	if key == KEY_DELETE:
		if caret < command_input.text.length():
			command_input.delete_text(caret, caret + 1)
			command_input.caret_column = caret
		get_viewport().set_input_as_handled()
		_on_command_text_changed(command_input.text)
		return
	command_input.insert_text_at_caret(char(code))
	get_viewport().set_input_as_handled()
	_on_command_text_changed(command_input.text)


func _order_click(region: String, marshal_key: String, via_right := false) -> void:
	"""A click on the map with a corps selected: the confirm card for what it
	names — never the panel. His own piece again lets him go.

	Session UI-6 (N3): the left click on another of ours selects HIM; the
	right click (`via_right`, `_on_order_context_requested`) opens his
	support card, as a drop on him does."""
	if not _order_input_ready():
		return   # nothing acts while a command is on the wire
	var key := _order_target_key(region, marshal_key, via_right)
	if key == "self" or key == "":
		_clear_order_selection()
		return
	if key.begins_with("pick:"):
		_select_marshal(key.substr(5))
		return
	# Row IC, Session 2 (IC-7): the RIGHT click on a province is "show me the
	# order first" - the march's card, where its price and "then hold · then dig
	# in · then drill · then stand" stand (the card's `thens`). The LEFT click
	# still sends a plain march at once (row PW). One line to reverse.
	if via_right and key.begins_with("dest:"):
		_open_order_card(key)
		return
	_order_go(key)


func _order_go(key: String) -> void:
	"""A click or a drop named `key` for the selected corps: send it at once
	when its quote says there is nothing to ask, else open the card."""
	_order_go_pending = ""
	if UiSettings.get_confirm_every_order() or not key.begins_with("dest:"):
		_open_order_card(key)
		return
	var quote = _order_quotes.get(key, null)
	if quote is Dictionary:
		_order_go_with(key, quote)
		return
	# The exact quote is one GET away (the hover's dwell may not have asked
	# yet): the click waits on it — a moment — and then sends or asks.
	_order_go_pending = key
	_fetch_order_quote(key)


func _order_go_with(key: String, quote: Dictionary) -> void:
	# The review (PW-R18): the quote may arrive a moment after the click —
	# the guards a click passes are asked again here (a draft begun on the
	# line, a screen opened, a modal raised in between: nothing is sent).
	if not _order_input_ready() or command_input.text.strip_edges() != "":
		return
	var command := str(quote.get("command", ""))
	var plain: bool = bool(quote.get("ok", false)) and command != "" \
		and quote.has("confirm") and not bool(quote.get("confirm"))
	if not plain:
		_open_order_card(key)
		return
	if bool(quote.get("already", false)):
		ToastLayer.say(Utils.humanize_entity_name(_order_marshal) + " already has that order.", "command")
		return
	_pw_send_and_keep_him(command)


func _pw_send_and_keep_him(command: String) -> void:
	"""An order sent on the click that named it — no card stood between. HE
	stays selected when the answer comes (`_card_sent_stays`), whatever
	Settings → "Next marshal after an order" says: the player's eye is on the
	ground he was just sent to, the result is seen where it happens, and the
	NEXT click on the map can never command a different corps than the one
	the ring and the card show (found pressing the real client: one click
	sent Massena, the camera left for Napoleon, and a second click — meant
	for a look at the province — would have marched the Emperor)."""
	var was_flying := _chip_command_in_flight
	_send_map_order(command)
	if _chip_command_in_flight and not was_flying:
		_card_sent_stays = true


func _on_order_card_peace(nation: String) -> void:
	"""Row FUN, FUN-2 (November 26, 2026): the card's "Offer <court> peace now"
	— instead of the capture that would erase the court or carry Europe past
	the line of fear: that war's peace table where it is open (the war card's
	own road, `_on_war_settlement_clicked`), else the Diplomacy window on the
	court, whose peace rows come first in a war."""
	if nation == "":
		return
	_clear_order_selection()
	_update_war_panel_visibility()
	var war_data = _find_war_data(nation)
	if war_data != null:
		var war_id := str(war_data.get("war_instance_id", ""))
		if bool(war_data.get("settlement_available", false)) and war_id != "":
			_on_war_settlement_clicked(war_id, nation)
			return
	if diplomacy_wizard != null and diplomacy_wizard.has_method("open_for_nation"):
		diplomacy_wizard.open_for_nation(nation)


func _on_region_peace_requested(nation: String) -> void:
	"""Row FUN, FUN-2 (November 27, 2026): the province window's "Offer <court>
	peace now" — the panel shuts, then the card's own road to the peace table."""
	if region_panel:
		region_panel.close_panel()
	_on_order_card_peace(nation)


func _on_order_card_take(province: String) -> void:
	"""The card's "Storm it instead" (or a "Take <province>" chip): the order
	that TAKES the province, on its own card — the storm's reckoning, its Send."""
	if _order_marshal == "" or province == "" or order_card == null:
		return
	_open_order_card.call_deferred("take:" + province)


func _pw_take_where_he_stands(key: String) -> void:
	"""A "Take <province>" chip for a corps of ours standing on ground that is
	not ours: nothing holds it — sent at once; a garrison or works — the card."""
	if not _own_field_marshal(key) or not _order_input_ready():
		return
	var ts = _marshal_entry(key).get("tactical_state", {})
	var stands = ts.get("stands_on", {}) if ts is Dictionary else {}
	if not (stands is Dictionary) or not bool(stands.get("ok", false)):
		return
	var foe := str(stands.get("foe", ""))
	if foe != "":
		# A corps of the enemy's stands on the same ground: the attack on HIM,
		# on its own card (the odds, the muster) — never sent blind.
		if _order_marshal != key:
			_select_marshal(key)
		_open_order_card.call_deferred("enemy:" + foe)
		return
	if bool(stands.get("open", false)) and not UiSettings.get_confirm_every_order() \
			and str(stands.get("command", "")) != "":
		if _order_marshal != key:
			_select_marshal(key)
		_pw_send_and_keep_him(str(stands.get("command", "")))
		return
	if _order_marshal != key:
		_select_marshal(key)
	_open_order_card.call_deferred("take:" + str(_marshal_entry(key).get("location", "")))


func _open_order_card(key: String) -> void:
	"""The confirm card (D4) on the target's exact quote — at once when it is
	in hand, else as soon as its one GET answers."""
	if order_card == null:
		return
	_order_card_key = key
	if _order_dwell != null:
		_order_dwell.stop()
	var quote = _order_quotes.get(key, null)
	if quote is Dictionary:
		_order_card_wait = ""
		_show_ghost_for(key)
		_raise_order_card(key, quote)
		return
	if not UiSettings.get_card_waits_for_quote():
		# A driven harness holds the quote and reads the card meanwhile: the
		# placeholder at once, as before row PW.
		_order_card_wait = ""
		_raise_order_card(key, null)
		_fetch_order_quote(key)
		return
	# Row PW (the first playtest: "some screens bobble up and down"): the quote
	# is one GET away. The card rose at once on a placeholder ("Reading the
	# road…") and laid itself out AGAIN when the answer came — measured on the
	# real client, 75 px taller and 37 px higher two frames after it opened, on
	# every order whose quote the hover had not fetched. It rises ONCE now, on
	# the quote; the placeholder is kept for an answer slower than
	# ORDER_CARD_WAIT_SEC (a busy backend), so a click is never met by nothing.
	_order_card_wait = key
	_fetch_order_quote(key)
	var serial := _order_serial
	get_tree().create_timer(ORDER_CARD_WAIT_SEC).timeout.connect(
		func(): _order_card_wait_due(key, serial))


func _fetch_order_quote(key: String) -> void:
	"""ONE GET per target for the selection's life (the cache is dropped when
	the selection — or the board under it — changes)."""
	if not _quote_key(key) or _order_marshal == "":
		return   # row FUN, FUN-1: a selection ("pick:") is no order to quote
	if _order_quotes.has(key) or _order_quote_pending.has(key):
		return
	if api_client == null or not api_client.has_method("get_order_quote"):
		return
	var cut := key.find(":")
	var serial := _order_serial
	_order_quote_pending[key] = true
	api_client.get_order_quote(_order_marshal, key.substr(0, cut), key.substr(cut + 1),
		func(response): _on_order_quote(serial, key, response))


func _on_order_quote(serial: int, key: String, response, again: bool = false) -> void:
	if serial != _order_serial:
		return   # the answer for a selection already let go
	# FUNB6-37's sibling (row FUN, FUN-4): a quote whose read was lost is read
	# once more by itself; lost again, the card says so in plain words, and it is
	# not kept — the next click asks again. (It was kept as a refusal in the
	# api's own words, "Server timeout - please try again", for the selection's life.)
	var lost := _read_lost(response)
	if lost != "" and not again and api_client != null and _order_marshal != "":
		var cut := key.find(":")
		api_client.get_order_quote(_order_marshal, key.substr(0, cut), key.substr(cut + 1),
			func(answer): _on_order_quote(serial, key, answer, true))
		return
	_order_quote_pending.erase(key)
	var quote = response.get("quote", null) if response is Dictionary else null
	if not (quote is Dictionary):
		# Refused before a quote (an enemy out of sight, a corps gone): the
		# route's own sentence is the card's refusal.
		var why := str(response.get("message", "")) if response is Dictionary else ""
		if lost != "":
			why = "The order could not be priced, Sire — the answer did not come. Click it again to ask once more."
		quote = {"ok": false, "command": "", "refusal": why, "lost": lost != ""}
	if lost == "":
		_order_quotes[key] = quote
	if key == _order_go_pending and not _order_card_open():
		# Row PW: the click that waited on this quote — send it, or ask.
		_order_go_pending = ""
		_show_ghost_for(key)
		_order_go_with(key, quote)
		return
	if key == _order_card_wait and not _order_card_open():
		# Row PW: the card that waited on this quote rises now, whole.
		_order_card_wait = ""
		_show_ghost_for(key)
		_raise_order_card(key, quote)
		return
	if _order_card_open() and key == _order_card_key:
		_show_ghost_for(key)
		order_card.show_quote(quote)
		order_card.set_avoid(_order_card_avoid())
	elif key == _order_hover_key and not _order_card_open():
		_show_ghost_for(key)


func _on_order_card_send(command: String) -> void:
	_send_map_order(command)


func _on_order_card_bring(command: String) -> void:
	"""Row BA, BA-2 (November 14, 2026): a `bring` chip on an attack's card —
	the order that brings a corps standing by goes down the card's own road
	(the typed road: its objection, its echo, its latch), and its answer
	selects the attack's lead again whatever the "next marshal" setting, so
	the next card quotes the muster as it then stands."""
	var was_flying := _chip_command_in_flight
	_send_map_order(command)
	if _chip_command_in_flight and not was_flying:
		_card_sent_stays = true


func _send_map_order(command: String) -> void:
	"""[Send] on the confirm card: the quoted command goes down the typed
	road — the wire guard, the end-turn latch retired, history, the echo,
	the in-flight latch — so a gesture's order is answered exactly as the
	same line typed (its objection, its contact, its relayed tail)."""
	if command.is_empty() or _chip_command_in_flight:
		return
	if not command_input.editable:
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	# Session UI-6 (N4): the order began from his selection — its answer
	# selects the next idle marshal (or him again); the send lets him go first.
	_card_sent_for = _order_marshal
	_card_sent_stays = false
	_clear_order_selection()
	_update_war_panel_visibility()
	_chip_command_in_flight = true
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	AudioManager.play("quill_flick")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	AudioManager.start_scribble()
	if tutorial_overlay:
		tutorial_overlay.note_sent(command)
	api_client.send_command(command, _on_map_order_result)


func _on_map_order_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	_ui6_order_answered(response)   # Session UI-6 (N4): the gesture's answer re-selects


func _on_order_dwell_timeout() -> void:
	if _quote_key(_order_hover_key) and _order_input_ready():
		_fetch_order_quote(_order_hover_key)


func _on_piece_dropped(marshal_key: String, region: String) -> void:
	"""The drag's release: the card for what it was dropped on, as a click
	there would open it. Dropped back on himself, nothing is ordered."""
	if marshal_key != _order_marshal or not _order_input_ready():
		return
	var key := _order_target_key(region, _last_click_target_key())
	if key == "self":
		if map_area and map_area.has_method("clear_order_ghost"):
			map_area.clear_order_ghost()
		return
	if key == "":
		_clear_order_selection()
		return
	_order_go(key)   # row PW: a drop sends a plain move, as a click does


func _on_standing_cancel_requested(marshal_key: String) -> void:
	_update_war_panel_visibility()
	_send_cancel_order(marshal_key)


func _on_ledger_cancel_requested(marshal_key: String) -> void:
	"""CC-X15: the Orders tab's Cancel — the same road as the arrow card's."""
	_send_cancel_order(marshal_key)


func _send_cancel_order(marshal_key: String) -> void:
	"""ONE cancel road (CC-5; CC-X15): the existing POST /cancel_order, sent
	like any other order — the wire guard, the end-turn latch retired (CC-0:
	any send means the player moved on), the in-flight latch — and its reply
	read by `_on_command_result`, so the map (the arrow goes), the actions
	count and any question it raises follow at once."""
	if marshal_key == "" or _chip_command_in_flight or api_client == null:
		return
	if not command_input.editable:
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	var info := _order_road_of(marshal_key)
	var shown := Utils.humanize_entity_name(marshal_key)
	var what: String = order_card.standing_headline(shown, info) if order_card != null and not info.is_empty() \
		else shown + "'s standing order"
	_clear_order_selection()
	_chip_command_in_flight = true
	Utils.order_taken = true   # the Orders tab's chip may say "Sent"
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► Cancel: " + what + "[/color]")
	AudioManager.play("quill_flick")
	_retire_line_latches()
	set_input_enabled(false)
	api_client.cancel_strategic_order(marshal_key, _on_cancel_order_result)


func _on_cancel_order_result(response) -> void:
	_chip_command_in_flight = false
	_on_command_result(response)
	if top_bar and top_bar.screens.has("ledger"):
		var ledger_screen = top_bar.screens["ledger"]
		if ledger_screen and ledger_screen.has_method("refresh_if_open"):
			ledger_screen.refresh_if_open()
	_ui6_order_answered(response)   # Session UI-6: the card's Cancel selects him again


func _group_click(region: String) -> void:
	"""A click with a group held: the group's march to the province under it
	(whatever stands there) — ONE card, a line per corps."""
	if not _order_input_ready():
		return   # nothing acts while a command is on the wire
	if region == "":
		_clear_order_selection()
		return
	# Row IC, Session 2 (IC-7): the click that follows "Attack…" / "Support…"
	if _group_pick != "":
		var pick := _group_pick
		_group_pick = ""
		_group_pick_resolve(pick, region, _last_click_target_key())
		return
	_open_group_card(region)


func _open_group_card(region: String) -> void:
	"""Row IC, directives: a Ctrl-click group sent to a province — the LIST of
	its march (each man's own plain order, as his single click sends it: a move
	next door is the one-action move), on the card, before anything is spent."""
	if order_card == null or _order_group.size() < 2:
		return
	_group_card_dest = region
	var names := PackedStringArray()
	for key in _order_group:
		names.append(Utils.humanize_entity_name(str(key)))
	_open_directive_line(_ic_group_address(_order_group) + ", march to " + region, true,
		"Reading the roads to " + region + " for " + ", ".join(names) + "…")


func _open_directive_line(line: String, click: bool, reading: String = "") -> void:
	"""Row IC, directives: the LIST of an order to several corps for a line the
	client composed (a group's march or Hold / Fortify / Drill, a TO DECIDE
	row): the card stands at once on "reading", and fills when the list
	arrives (`GET /directive_quote` — read-only, nothing spent)."""
	if order_card == null or api_client == null or line.strip_edges() == "" \
			or not api_client.has_method("get_directive_quote"):
		return
	_directive_serial += 1
	_directive_card_typed = ""
	var serial := _directive_serial
	_directive_waiting = serial
	var comma := line.rfind(", ")
	var order := line.substr(comma + 2) if comma >= 0 else line
	var placeholder := {"who": "", "order": order, "rows": [], "reading": true,
		"count": maxi(2, _order_group.size()), "have": int(actions_remaining),
		"note": reading if reading != "" else "Reading each corps' order and its price…"}
	get_tree().create_timer(DIRECTIVE_READING_DELAY_S).timeout.connect(
		_directive_show_reading.bind(serial, placeholder))
	api_client.get_directive_quote(line, click, func(response): _on_directive_quote(serial, response, line, click))


func _on_directive_quote(serial: int, response, line: String = "", click: bool = false,
		again: bool = false) -> void:
	if serial != _directive_serial or serial != _directive_waiting:
		return   # the answer for a list already let go
	var reading := _order_card_open() and str(order_card.mode()) == "directive"
	if not reading and (_order_card_open() or _is_modal_dialog_open()):
		_directive_waiting = 0
		return   # another window took the place meanwhile
	if response is Dictionary and bool(response.get("success", false)) and response.get("directive") is Dictionary:
		_directive_waiting = 0
		order_card.open_directive(response.get("directive"), _order_card_avoid())
		_update_war_panel_visibility()
		return
	# Row FUN, FUN-4 (FUNB6-37, December 8, 2026): a list whose READ was lost —
	# no answer in time, the war office unreachable, or its own error — is read
	# once more by itself (the card stays on its "reading" face), and if that
	# read is lost too the card says so and offers "Read the list again". Found
	# by the commit's gate: under its load the list after "Stand down Ney (free)
	# and list again" got no answer in the 30 s a request is given, and the card
	# stood with no rows, Give shut and no way on but Cancel. A list the war
	# office REFUSED (its own words) is its answer, and is shown as it came.
	var lost := _read_lost(response)
	if lost != "" and not again and line != "":
		api_client.get_directive_quote(line, click,
			func(answer): _on_directive_quote(serial, answer, line, click, true))
		return
	_directive_waiting = 0
	var said := str(response.get("message", "")) if response is Dictionary else ""
	if lost != "":
		said = "The list could not be read, Sire — the answer did not come. Nothing was sent or spent." \
			+ ("" if lost == "timeout" or said == "" else " " + said)
	elif said == "":
		said = "The list could not be read, Sire — nothing was sent."
	var listing := {"who": "", "order": "", "rows": [], "count": maxi(2, _order_group.size()),
		"have": int(actions_remaining), "sendable": false, "note": said}
	if lost != "" and line != "":
		listing["offer"] = {"label": "Read the list again", "kind": "list", "line": line, "click": click,
			"tip": "Ask for the list once more. Nothing is sent and nothing is spent."}
	order_card.open_directive(listing, _order_card_avoid())
	_update_war_panel_visibility()


func _read_lost(response) -> String:
	"""FUNB6-37: how a READ-ONLY request was lost — "timeout", "down" or
	"error" (the api client's own failure, or the war office's error with no
	words of its own) — or "" when the war office answered. Its readers: the
	list (`_on_directive_quote`), an order's quote (`_on_order_quote`) and a
	day of battle (`_on_battle_day_fetched`) — each reads once more by itself."""
	if not (response is Dictionary):
		return "error"
	var d: Dictionary = response
	if str(d.get("lost", "")) != "":
		return str(d.get("lost", ""))
	if d.has("error") and str(d.get("message", "")).strip_edges() == "":
		return "error"
	return ""


func _send_directive(line: String, members: Array, expect_ap: int, click: bool) -> void:
	"""Row IC, directives: the list's [Give the order] — ONE request (one
	Take-back unit) down the typed road's steps: the wire guard, the end-turn
	latch retired, the echo, the in-flight latch."""
	# (Session 3b: a changed war goal may be given with nobody ticked — the goal
	# is named, free, and the men who served the old one keep their targets)
	var names_only: bool = order_card != null and order_card.has_method("is_goal_list") \
		and bool(order_card.is_goal_list())
	if line == "" or (members.is_empty() and not names_only) or api_client == null:
		return
	if _chip_command_in_flight or not command_input.editable:
		# (the review) the list stays up: Give is pressed again once the rider is back
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment; the list stands.[/color]")
		return
	if order_card != null and order_card.has_method("close_given"):
		order_card.close_given()
	var typed := _directive_card_typed
	_directive_card_typed = ""
	_directive_typed_line = typed   # a list drawn again on the reply puts the typed line back on its Cancel
	_card_sent_for = ""
	_clear_order_selection()
	_update_war_panel_visibility()
	_chip_command_in_flight = true
	if typed == "":
		_add_to_history(line)   # a typed line is in the history already
	add_output("")
	# A click group's line is composed ("Ney and Davout, march to Lorraine") and
	# each man takes his own click order — the echo says "go to", as the list does.
	var said := line.replace(", march to ", ": go to ") if click else line
	var went := str(members.size()) + " corps"
	if names_only:
		went = "nobody turned" if members.is_empty() else (
			"1 man turned" if members.size() == 1 else (str(members.size()) + " men turned"))
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(said)
		+ " — " + went + "[/color]")
	AudioManager.play("quill_flick")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	AudioManager.start_scribble()
	if tutorial_overlay:
		tutorial_overlay.note_sent(line)
	api_client.send_directive(line, members, expect_ap, click, _on_directive_result)


func _on_directive_result(response) -> void:
	_chip_command_in_flight = false
	_on_command_result(response)   # a list that no longer held comes back as one (`_directive_reply`)


func _on_directive_offer(offer: Dictionary) -> void:
	"""Row IC, Session 3b: the list's one OFFER, pressed. An army's task that
	cannot be given as asked says what would let it be: "Stand down Ney (free)
	and list again" SENDS that order and then draws the list afresh (`then`);
	"Plain orders to each corps instead" draws that other list. The words are
	the server's; nothing here composes an order."""
	var line := str(offer.get("line", "")).strip_edges()
	if line == "" or api_client == null or order_card == null:
		return
	if _chip_command_in_flight or not command_input.editable:
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment; the list stands.[/color]")
		return
	var typed := _directive_card_typed
	# The card stays where it stands, on its "reading" face: the list drawn
	# again opens in its place (pressed in the real client: closed and opened
	# again it came back 110 px to the right — the first play's "bobbing").
	if order_card.has_method("hold_for_redraw"):
		order_card.hold_for_redraw("One moment — the list is drawn again…")
	_update_war_panel_visibility()
	if str(offer.get("kind", "list")) != "send":
		# (FUNB6-37: "Read the list again" reads it as it was asked — a group's
		# march by each man's own click order)
		_open_directive_line(line, bool(offer.get("click", false)))
		# (the review, IC3B-V2) the typed line the first list came from is still
		# the one a Cancel puts back — on the plain list too
		_directive_card_typed = typed
		return
	# (`_directive_card_typed` stands while the card is held: Esc on the held
	# card puts the typed line back, as on any list)
	var then := str(offer.get("then", "")).strip_edges()
	_chip_command_in_flight = true
	_directive_offer_held = true
	_add_to_history(line)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(line) + "[/color]")
	AudioManager.play("quill_flick")
	_retire_line_latches()
	set_input_enabled(false)
	AudioManager.start_scribble()
	api_client.send_command(line, func(response): _on_directive_offer_result(response, then, typed))


func _on_directive_offer_result(response, then: String, typed: String) -> void:
	"""The offer's order came back: say it, then draw the list again as it
	stands now (the typed line it came from stays the one a Cancel puts back)."""
	_chip_command_in_flight = false
	_on_command_result(response)      # (the held card is not let go by this reply)
	_directive_offer_held = false
	# (the review, IC3B-V1) the player let the held card go while the order was
	# on its way (Esc, Cancel): the card is his to close — no list springs back.
	if order_card == null or not _order_card_open() or str(order_card.mode()) != "directive":
		return
	var went: bool = response is Dictionary and bool((response as Dictionary).get("success", false))
	# (the card is itself a modal: the question is whether ANOTHER window stands)
	var another_window: bool = _ui5_overlay_open() or (
		dialog_manager != null and dialog_manager.is_any_modal_open_but("order_card"))
	if then == "" or not went or another_window:
		# the offer's order was refused (its reply says why), or its reply raised
		# a window of its own: the held card goes, and nothing is drawn behind it
		_directive_card_typed = ""
		if order_card.has_method("close_card"):
			order_card.close_card()
			order_card.given_up_words()   # (no "Not given": nothing was asked)
		return
	_open_directive_line(then, false)
	_directive_card_typed = typed


func _on_map_dismiss_requested():
	"""Right-click or open-water click on the map — put the panel away (and,
	CC-3, let a selected corps go). Session UI-6: the right-click on nothing
	(no province, no piece — `_on_order_context_requested` takes the rest)."""
	_clear_order_selection()
	if region_panel and region_panel.visible:
		region_panel.close_panel()


func _on_map_mode_changed(mode: String):
	"""FA-S13-1(b): the one sentence for a map-mode change — reached by the
	renderer's bare M (signal) and by Alt+M (`_alt_game_key`) alike, so the
	two routes cannot drift apart. Says which of blended / political /
	terrain the player landed on."""
	var mode_display: String = _ui5_map_mode_name(mode)
	var view_line: String = "Map view: " + mode_display
	add_output("[color=#" + Utils.COLOR_INFO + "]" + view_line + "[/color]")
	ToastLayer.say(view_line, "europe")
	_ui5_refresh_map_mode_chip(mode)


func _on_region_panel_command(command: String):
	"""A region-panel chip — the typed-command pipeline, then re-render the
	panel from the refreshed map data."""
	if command.begins_with("@word:"):
		_on_battle_word_given(command)   # BA-3: a day's word that is no order
		return
	var day_order := false
	if command.begins_with("@day:"):
		command = command.substr("@day:".length())   # BA-3: a day's order from the panel
		day_order = true
	if command.is_empty() or _chip_command_in_flight:
		return
	if not command_input.editable:
		# CC-0: a typed command is still on the wire. The panel stays clickable
		# under it (it is not a modal), so without this guard the chip queued a
		# second POST behind it — the rail's UX23-A guard, applied here too.
		add_output("[color=#" + Utils.COLOR_ERROR
			+ "]The despatch rider has not yet returned, Sire — one moment.[/color]")
		return
	if day_order:
		_day_word_sent = true    # only when the order really goes out
		_day_followup = null
	_chip_command_in_flight = true
	_add_to_history(command)
	add_output("")
	add_output("[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]")
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	api_client.send_command(command, _on_region_panel_command_result)


func _on_region_panel_command_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if not _is_modal_dialog_open():
		_day_word_sent = false   # BA-3: a day's order that took no answer leaves no claim on the next table
	if region_panel and region_panel.has_method("refresh_if_open"):
		region_panel.refresh_if_open()


# ═══════ JEALOUSY v3.2: THE MARSHAL-PETITION CHANNEL (spec §0.2-10) ═══════

func _on_marshal_petition_choice(choice_id: String):
	"""A petition-dialog button — POST the answer to the one shared
	endpoint; the backend dispatches by petition kind."""
	if choice_id.is_empty():
		return
	set_input_enabled(false)
	api_client.send_marshal_petition_response(choice_id, _on_marshal_petition_result)


func _open_marshal_audience():
	"""PC15-10 B1 "The Antechamber": open the waiting audience ON DEMAND —
	from its rail row or the Generals card's chip. The same dialog, the same
	answer endpoint; the game forced no modal on the player to get here."""
	if marshal_petition_dialog == null or _is_modal_dialog_open():
		return
	set_input_enabled(false)
	api_client.get_marshal_petition(_on_marshal_audience_fetched)


func _on_marshal_audience_fetched(response: Dictionary):
	var petition = response.get("petition")
	if petition is Dictionary and not petition.is_empty():
		marshal_petition_dialog.show_petition(petition)
		return  # the answer / Later handlers hand control back
	add_output("[color=#" + Utils.COLOR_GOLD + "]%s[/color]" % str(
		response.get("message", "No marshal waits upon you, Sire.")))
	_return_control_to_player()  # PC15-10 B4b: the one tail


func _on_marshal_petition_result(response):
	_on_command_result(response)
	# Row IC, Session 3 (§6.9): "Give him a front" writes his own proposal on the
	# command line — the read-back says the rest; nothing is sent.
	if response is Dictionary and str((response as Dictionary).get("write_line", "")) != "":
		_write_on_the_line(str((response as Dictionary).get("write_line", "")))
	if top_bar and top_bar.screens.has("generals"):
		var generals_screen = top_bar.screens["generals"]
		if generals_screen and generals_screen.has_method("refresh_if_open"):
			generals_screen.refresh_if_open()


func _on_wizard_structured_command_selected(command: String, data: Dictionary):
	"""Handle wizard action selection that needs structured POST fields
	(e.g. `open_settlement` carrying `war_id` so the backend can scope the
	settlement to the correct war_instance instead of falling through to
	the legacy first-active-war fallback)."""
	if command.is_empty():
		return

	# CN-4: an echo whose typed form does something else is display copy —
	# it is not parked on the up-arrow (re-sending "propose white peace with
	# Austria" proposed a treaty with terms) and it says where it came from.
	var echo_note := ""
	if diplomacy_wizard and diplomacy_wizard.has_method("echo_note"):
		# S14E-X125: a payload that shares its action with another echo
		# ("propose_common_peace") names its own disclosure key.
		echo_note = str(diplomacy_wizard.echo_note(str(data.get("echo_key", data.get("action", "")))))
	data.erase("echo_key")   # client-only: read, then dropped before the wire
	if echo_note == "":
		_add_to_history(command)

	add_output("")
	var echo_line := "[color=#" + Utils.COLOR_COMMAND + "]► " + Utils.humanize_nation_keys_in_text(command) + "[/color]"
	if echo_note != "":
		echo_line += "  [color=#" + Utils.COLOR_INFO + "](" + echo_note + ")[/color]"
	add_output(echo_line)

	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	if tutorial_overlay:
		tutorial_overlay.note_sent(command)

	if api_client.has_method("send_structured_command"):
		api_client.send_structured_command(command, data, _on_command_result)
	else:
		api_client.send_command(command, _on_command_result)


func _on_war_card_peace(nation: String, war_instance_id: String = "") -> void:
	"""Row PW (the first playtest: "its unclear how to end wars"): a war card's
	"Make peace" — straight to that war's peace talks where the table is open
	(the war window's own "Make peace" road, `_on_war_settlement_clicked`);
	where it is not, the war's window, which says why and what else can be
	done."""
	var war_data = _find_war_data(nation, war_instance_id)
	if war_data == null:
		return
	if _is_modal_dialog_open() or not _order_input_ready():
		return
	var war_id := str(war_data.get("war_instance_id", war_instance_id))
	if bool(war_data.get("settlement_available", false)) and war_id != "":
		_on_war_settlement_clicked(war_id, nation)
		return
	_on_war_card_clicked(nation, "war", war_instance_id)


func _route_settlement_recovery_route(route: Dictionary):
	var surface = str(route.get("surface", route.get("target", "")))
	var war_id = str(route.get("war_id", ""))
	var target_nation = str(route.get("selected_target_nation", route.get("target_nation", route.get("nation", ""))))
	if surface == "war_detail":
		if war_detail_popup == null:
			add_output("[color=#" + Utils.LOG_ALARM + "]War detail is not available.[/color]")
			set_input_enabled(true)
			command_input.grab_focus()
			return
		var war_data = _find_war_data(target_nation, war_id)
		if war_data != null:
			add_output("[color=#" + Utils.COLOR_INFO + "]Opening war detail for " + target_nation + ".[/color]")
			war_detail_popup.show_war(war_data, _cached_coalition_data)
		else:
			add_output("[color=#" + Utils.LOG_ALARM + "]This war is no longer active from the current war panel.[/color]")
		set_input_enabled(true)
		command_input.grab_focus()
		return
	if surface == "settlement_history":
		var route_id = str(route.get("route_id", ""))
		if top_bar and top_bar.has_method("open_diplomatic_ledger_review"):
			top_bar.open_diplomatic_ledger_review("ledger_settlements", route_id, war_id)
		set_input_enabled(true)
		command_input.grab_focus()
		return
	add_output("[color=#" + Utils.LOG_ALARM + "]No verified recovery route is available.[/color]")
	set_input_enabled(true)
	command_input.grab_focus()


func _on_war_settlement_clicked(war_id: String, nation: String):
	"""Open common-peace settlement from war detail / coalition detail.

	SC-5R-2: when the war is archived (already settled / cleaned up),
	the settlement surface is the Diplomatic Ledger Treaties tab, not
	the live war editor. Route to the ledger instead of POSTing a stale
	`propose_common_peace`, which would only return a humanized error.
	Active wars continue to open the live settlement review."""
	if _is_war_archived_in_cache(war_id):
		add_output("[color=#" + Utils.COLOR_GOLD + "]Opening the record of the peace with %s[/color]" % nation)
		_route_settlement_recovery_route({
			"surface": "settlement_history",
			"war_id": war_id,
		})
		return
	var command = "propose common peace with " + nation
	add_output("[color=#" + Utils.COLOR_GOLD + "]Peace talks: opening the table with %s[/color]" % nation)
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	if api_client.has_method("send_structured_command"):
		api_client.send_structured_command(command, {
			"action": "propose_common_peace",
			"target_nation": nation,
			"war_id": war_id,
		}, _on_command_result)
	else:
		api_client.send_command(command, _on_command_result)


func _on_war_request_terms_clicked(war_id: String, nation: String):
	"""SC-30 / Slice G1: ask the enemy war leader to name settlement terms.

	The answer arrives on the next AI phase — a granted request produces a
	real incoming settlement offer (the existing offer popup/mailbox), a
	refusal arrives as a voiced notification."""
	var command = "request terms from " + nation
	add_output("[color=#" + Utils.COLOR_GOLD + "]Requesting terms from %s[/color]" % Utils.display_nation_name(nation))
	_retire_line_latches()   # CC-0: any send means the player moved on
	set_input_enabled(false)
	if api_client.has_method("send_structured_command"):
		api_client.send_structured_command(command, {
			"action": "request_terms",
			"target_nation": nation,
			"war_id": war_id,
		}, _on_command_result)
	else:
		api_client.send_command(command, _on_command_result)

func _on_pause_load_requested():
	"""Handle Load Game from pause menu."""
	_show_load_dialog()

func _on_pause_new_game_requested(seed: String = ""):
	"""Handle New Campaign from the pause menu or the main menu's Begin.
	Tier 1 (DYNAMISM_SPEC §2): `seed` is the menu box's text — empty lets
	the backend roll (the pause-menu road), and the backend's reply names
	whichever seed the campaign got."""
	add_output("[color=#" + Utils.COLOR_INFO + "]Starting a new campaign. Current autosave will be replaced.[/color]")
	set_input_enabled(false)
	api_client.new_game(_on_new_game_result, "", seed)

func _on_tutorial_boot_requested(scenario: String = "tutorial"):
	"""POSITION 7: boot a School of War scenario (replaces the running
	world and the autosave, exactly like a new campaign — the menu's shared
	confirm row already guarded it). S14d part 2: the lesson's allowlist
	name (`tutorial_state.SCHOOL_SCENARIOS`); the Danube by default."""
	# FA-57: it is not replaced and has not been since TUT-F2 —
	# `save_manager.autosave` no-ops for `scenario_name == "tutorial"`,
	# and the backend says so in this same terminal one line later
	# ("Your campaign autosave is untouched").
	add_output("[color=#" + Utils.COLOR_INFO + "]Convening the School of War. Your campaign autosave is kept.[/color]")
	set_input_enabled(false)
	api_client.new_game(_on_new_game_result, scenario)


func _on_tutorial_open_settlement(war_id: String, nation: String) -> void:
	"""S14d part 2 (TABLE_LESSON_SPEC §4.2, card II): the Table lesson's door
	opens the REAL settlement table on the war the card names — the same road
	the war card's Settlement button takes (`_on_war_settlement_clicked`),
	same modal guard. The card is told the line the door sends, as the typed
	path tells it, so a refused door releases its step with the reason
	(observe-only — the card still sends nothing)."""
	if nation.is_empty() or war_id.is_empty():
		return
	if _is_modal_dialog_open():
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	if tutorial_overlay:
		tutorial_overlay.note_sent("propose common peace with " + nation)
	_on_war_settlement_clicked(war_id, nation)


func _on_new_game_result(response):
	"""Handle fresh-campaign hydration from backend."""
	if response.success:
		_apply_world_swap_response(response, "New campaign ready.")
	else:
		set_input_enabled(true)
		add_output("[color=#" + Utils.COLOR_ERROR + "]New campaign failed: " + str(response.get("message", "Unknown error")) + "[/color]")
		add_output("")
		command_input.grab_focus()


# ── hotkeys ─────────────────────────────────────────────────────────────────

func _ui5_global_hotkey(event) -> bool:
	"""The unfocused road: ?/F10, H, F5, F9 (the event is the RAW press)."""
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return false
	if pause_menu != null and pause_menu.visible:
		return false
	return _ui5_hotkey_core(event, false)


func _ui5_line_hotkey(event) -> bool:
	"""The focused road: a printable key keeps typing (except ? on an empty
	line); Alt+key and the function keys work while typing."""
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return false
	return _ui5_hotkey_core(event, true)


func _ui5_hotkey_core(event: InputEventKey, on_line: bool) -> bool:
	var printable: bool = _is_text_key(event)
	if Keys.is_help_key(event):
		if event.unicode == 63 and not event.alt_pressed:
			if on_line and command_input.text.strip_edges() != "":
				return false   # a question mark in an order
		elif printable and on_line:
			return false
		_ui5_toggle_codex()
		return true
	# Row PW part 3: Ctrl+Z takes the last order back — on the line only while
	# it is empty (a line holding a draft keeps Ctrl+Z for its own text).
	if event.keycode == KEY_Z and event.ctrl_pressed and not event.alt_pressed and not event.shift_pressed:
		if on_line and command_input.text != "":
			return false
		_pw3_take_back()
		return true
	if printable and on_line:
		return false
	if Keys.matches(event, "map_key"):
		if _is_modal_dialog_open():
			return false
		_pw3_toggle_map_key()
		return true
	if Keys.matches(event, "hide_hud"):
		if _is_modal_dialog_open():
			return false
		_ui5_toggle_hud()
		return true
	if Keys.matches(event, "quicksave"):
		if not _is_modal_dialog_open():
			_ui5_quicksave()
		return true
	if Keys.matches(event, "quickload"):
		if not _is_modal_dialog_open():
			_ui5_quickload()
		return true
	return false


func _on_pause_menu_closed() -> void:
	"""A key may have been rebound in Settings: the (L) labels follow. Row FUN,
	FUN-4: and "Show every system from the first turn" may have been turned —
	what sleeps is shown or hidden again at once."""
	if top_bar and top_bar.has_method("refresh_key_hints"):
		top_bar.refresh_key_hints()
	_fun4_apply_wake()
	_fun4_rail_wake(true)


func _ui5_build_map_mode_chip(row: HBoxContainer) -> void:
	_map_mode_chip = Button.new()
	_map_mode_chip.name = "MapModeButton"
	_map_mode_chip.focus_mode = Control.FOCUS_NONE
	_map_mode_chip.custom_minimum_size = Vector2(0, MAP_CONTROL_SIZE)
	_map_mode_chip.tooltip_text = ("Map view — click (or press %s) to change it.\n"
		+ "Lands & rule: the nations' colours over the lay of the land\n"
		+ "Political: the nations' colours alone\n"
		+ "Terrain: the land alone\n"
		+ "Who fears you: each country by its fear of France — pale is calm, amber is "
		+ "nearing the line, red is past it (it may join a coalition against you); "
		+ "slate is France and its vassals\n"
		+ "Sea: who holds each sea against you, and which straits your armies can cross") \
		% Keys.key_name("map_mode")
	_map_mode_chip.pressed.connect(_on_map_mode_chip_pressed)
	row.add_child(_map_mode_chip)
	_ui5_refresh_map_mode_chip(_ui5_current_map_mode())


func _on_map_mode_chip_pressed() -> void:
	if map_area != null and map_area.has_method("cycle_map_fill_mode"):
		_on_map_mode_changed(map_area.cycle_map_fill_mode())


# ── the rest of the pause menu's roads, the camera jumps ────────────────────

func _on_pause_tutorial_requested() -> void:
	_on_tutorial_boot_requested()


func _ui6_build_desk() -> void:
	"""The new parts, built in code (no scene node renamed): the marshal row,
	the bar's second row (the idle chip, the reply line, the day's figures),
	the ⋯ menu in the input row, the send glyph and the log on the line."""
	var layout := get_node_or_null(DESK_PATH) as VBoxContainer
	if layout == null or command_input == null:
		return
	# the Cabinet's and the send button's authored faces, kept to put back
	if diplomacy_button != null and _cabinet_face_default_text == "":
		_cabinet_face_default_text = diplomacy_button.text
		_cabinet_face_default_color = diplomacy_button.get_theme_color("font_color")
		_cabinet_tooltip_default = diplomacy_button.tooltip_text
	if send_button != null:
		_send_words = str(send_button.text)
	# the marshal row, under the header
	_marshal_row = MarshalChipRowScript.new()
	layout.add_child(_marshal_row)
	var header := layout.get_node_or_null("Header")
	layout.move_child(_marshal_row, (header.get_index() + 1) if header != null else 0)
	_marshal_row.marshal_pressed.connect(_on_marshal_chip_pressed)
	_marshal_row.marshal_double_pressed.connect(_on_marshal_chip_opened)
	_marshal_row.more_pressed.connect(_on_marshal_row_more)
	_marshal_row.idle_pressed.connect(_on_marshal_row_idle)
	if _marshal_row.has_signal("army_pressed"):
		_marshal_row.connect("army_pressed", _on_army_chip_pressed)   # row IC: an army's chip
	# IC2-N1 (row FR, Session FR-1): the Cabinet, End Turn and Open Envoys on a
	# row of their own under the line, on the desk and in the column
	_fr1_build_turn_row(layout)
	# the bar's second row, under the line
	_bar_row = HBoxContainer.new()
	_bar_row.name = "BarStatusRow"
	_bar_row.add_theme_constant_override("separation", 8)
	_bar_row.visible = false
	layout.add_child(_bar_row)
	_bar_reply = Button.new()
	_bar_reply.name = "ReplyLine"
	_bar_reply.flat = true
	_bar_reply.focus_mode = Control.FOCUS_NONE
	_bar_reply.theme_type_variation = &"CaptionButton"
	_bar_reply.alignment = HORIZONTAL_ALIGNMENT_LEFT
	_bar_reply.clip_text = true
	_bar_reply.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_bar_reply.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_bar_reply.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	_bar_reply.add_theme_color_override("font_color", Color.html("#" + Utils.LOG_REPORT))
	_bar_reply.pressed.connect(_ui6_toggle_log)
	_bar_row.add_child(_bar_reply)
	_bar_figures = RichTextLabel.new()
	_bar_figures.name = "BarFigures"
	_bar_figures.bbcode_enabled = true
	_bar_figures.scroll_active = false   # measured, never fit_content (UXR-2's scroll rule)
	_bar_figures.autowrap_mode = TextServer.AUTOWRAP_OFF
	_bar_figures.theme_type_variation = &"CaptionRich"
	_bar_figures.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_bar_figures.mouse_filter = Control.MOUSE_FILTER_PASS
	_bar_row.add_child(_bar_figures)
	# ⋯ — the bar's menu: the Cabinet, the scale, the map's view, every
	# command, the log, minimise (each the handler its own control calls)
	var input_row: Node = command_input.get_parent()
	if input_row != null:
		_more_button = MenuButton.new()
		_more_button.name = "MoreButton"
		_more_button.focus_mode = Control.FOCUS_NONE
		_more_button.flat = false
		_more_button.theme_type_variation = &"CaptionButton"
		_more_button.tooltip_text = "More — the Cabinet, the interface scale, the map's view, every command, the log"
		Utils.apply_button_icon(_more_button, Utils.ICON_PHOSPHOR + "list.svg")
		_more_button.visible = false
		input_row.add_child(_more_button)
		_more_button.about_to_popup.connect(_ui6_fill_more_menu)
		var menu := _more_button.get_popup()
		menu.id_pressed.connect(_ui6_on_more_menu)
		menu.popup_hide.connect(_ui6_on_more_menu_hidden)
	# the log stands on the line: two boot lines sat at the top of a 140-px
	# floor (the readers' "empty band above the prompt")
	if output_display != null and "vertical_alignment" in output_display:
		output_display.set("vertical_alignment", VERTICAL_ALIGNMENT_BOTTOM)
	_ui6_dress_send_button()
	_ui6_dress_cabinet()
	Utils.on_explanations_changed(_ui6_on_explanations_changed)


func _ui6_on_explanations_changed() -> void:
	"""Settings → Explanations moved: the desk's words re-dress in place."""
	_ui6_dress_send_button()
	_ui6_dress_cabinet()
	_update_manpower_display()
	_refresh_command_placeholder()
	_relayout_terminal()
	if not _readback_last.is_empty() and _readback_row != null and _readback_row.visible:
		_readback_render(_readback_last.duplicate(true))   # its notes fold (or print) with the switch


func _ui6_on_more_menu(id: int) -> void:
	match id:
		MORE_CABINET:
			_on_diplomacy_button_pressed()
		MORE_SCALE_UP:
			_step_ui_scale(1)
		MORE_SCALE_DOWN:
			_step_ui_scale(-1)
		MORE_MAP_MODE:
			_on_map_mode_chip_pressed()
		MORE_HELP:
			# the list as a reply: the log opens on its first line
			_begin_reply()
			_print_boot_help(true)
		MORE_LOG:
			_ui6_toggle_log()
		MORE_MINIMISE:
			_minimize_terminal()


# ── the selection card ──────────────────────────────────────────────────────

func _ui6_build_selection_card() -> void:
	"""The selection card, a child of the root after the strip (so it scales
	with Interface Scale and draws over the map), and the 32:9 right wing it
	docks in (built first: the card draws over it)."""
	_ui6_build_right_wing()
	if _selection_card != null:
		return
	_selection_card = SelectionCardScript.new()
	add_child(_selection_card)
	_selection_card.verb_pressed.connect(_on_selection_verb)
	_selection_card.cancel_order_pressed.connect(_on_selection_cancel)
	_selection_card.close_pressed.connect(_clear_order_selection)
	_selection_card.take_pressed.connect(_pw_take_where_he_stands)   # row PW
	# Row IC, directives: the group face's orders (each opens the list) and its army
	for pair in [["group_verb_pressed", _on_group_verb], ["name_army_pressed", _on_name_army],
			["save_army_pressed", _on_save_army], ["disband_army_pressed", _on_disband_army],
			# Row IC, Session 2: "Give him a task…" and a ready task chosen
			["task_pressed", _on_selection_task], ["task_line_pressed", _write_on_the_line],
			# Row IC, Session 3: a man on his own — a line written, or sent
			["own_write_pressed", _write_on_the_line], ["own_send_pressed", _pw_send_and_keep_him],
			# Row IC, Session 3b: "Give it a task…" on an army's card
			["army_task_pressed", _on_army_task]]:
		if _selection_card.has_signal(str(pair[0])):
			_selection_card.connect(str(pair[0]), pair[1])
	# its size settles after its labels measure themselves: the slot follows
	_selection_card.resized.connect(_queue_fit_map_controls)
	_selection_card.visibility_changed.connect(_queue_fit_map_controls)


func _on_selection_verb(verb: String, marshal: String) -> void:
	"""N2: a slot of the card — a click, or its digit. His order goes out at
	once down the chip road (`_on_reward_command`: the ONE in-flight latch,
	the echo, the history), as the province panel's chips do; its price was
	on the slot's face. The send lets the selection go (CC-3); the answer
	selects the next idle marshal, or him again (N4)."""
	if verb == "" or marshal == "" or _chip_command_in_flight or not _order_input_ready():
		return
	_card_sent_for = marshal
	_card_sent_stays = false
	_on_reward_command(marshal + ", " + verb)


func _on_selection_cancel(marshal: String) -> void:
	"""Slot 7: his standing order cancelled down the arrow card's one road
	(`_send_cancel_order`, POST /cancel_order); freed of it, he is selected
	again for his next order."""
	if marshal == "" or _chip_command_in_flight or not _order_input_ready():
		return
	_card_sent_for = marshal
	_card_sent_stays = true
	_send_cancel_order(marshal)


# ── the right click (N3) ────────────────────────────────────────────────────

func _on_order_context_requested(region: String, marshal_key: String) -> void:
	"""The map's RIGHT click on a province or a piece (`marshal_key` is the
	piece the box names — row FUN, FUN-1 (FUN1-9): a fog chip names its man,
	as the left click's CC-X11 does; "" for a province). With a corps selected
	it is his ORDER on the left click's card road (`_order_click`): a province —
	the march card; an enemy at war — the attack card; another of ours — the
	support card; himself — let go. A Ctrl-click group marches
	together. With nothing selected, a piece of ours on an EMPTY line is
	selected (the left click's rules, `_click_selects_a_marshal`); anything
	else dismisses, as the right click always did."""
	if _is_screen_open() or _is_modal_dialog_open():
		return
	var drafting: bool = command_input != null and command_input.text.strip_edges() != ""
	if _order_engaged() and drafting:
		_clear_order_selection()   # CC-X12: a draft owns the clicks
	if _order_group.size() >= 2:
		_group_click(region)
		return
	if _order_marshal != "":
		_order_click(region, marshal_key, true)
		return
	if not drafting and marshal_key != "" and _click_selects_a_marshal():
		return
	_on_map_dismiss_requested()


func _ic_build_desk() -> void:
	"""The card and the list, built once. Neither is a child of the command
	window: the window's own rows, heights and floors are exactly as they
	were (seen in the real client at 5120x1377, scale 1.8 — three more lines
	inside the 32:9 column pushed its header under the top bar)."""
	if command_input == null or _desk_lines != null:
		return
	_desk_lines = DeskLinesScript.new()
	_desk_lines.door_pressed.connect(_ic_open_door)
	_desk_lines.resized_by_content.connect(_ic_queue_fit_card)
	_desk_lines.focus_released.connect(_ic_take_the_keyboard_back)
	_desk_card = PanelContainer.new()
	_desk_card.name = "DeskCard"
	_desk_card.visible = false
	_desk_card.mouse_filter = Control.MOUSE_FILTER_STOP
	_desk_card.add_theme_stylebox_override("panel", Utils.leather_frame(Utils.FRAME_HUD, 8.0))
	add_child(_desk_card)
	_desk_card.add_child(_desk_lines)
	_desk_lines.set_foldable(true)
	# The card follows its own lines (a wrapped row's height settles a frame
	# after its width) and the command window's rect (the window widens when
	# "Open Envoys" joins its row — seen in the real client: it grew into the card).
	_desk_card.minimum_size_changed.connect(_ic_queue_fit_card)
	if bottom_left_ui != null:
		bottom_left_ui.item_rect_changed.connect(_ic_queue_fit_card)
		# … and its showing (the review: minimised and brought back, the card
		# stood where the window had pushed it) and the view's own size.
		bottom_left_ui.visibility_changed.connect(_ic_queue_fit_card)
	resized.connect(_ic_queue_fit_card)
	_turn_end_list = TurnEndListScript.new()
	add_child(_turn_end_list)
	_turn_end_list.door_pressed.connect(_ic_open_door)
	set_process(false)


func _ic_take_desk(response, say_line: bool = true) -> void:
	"""A reply's `desk` (absent on an older server: nothing changes): the three
	lines, the map's danger marks, and the danger latch pruned to what still
	stands — a province that leaves danger and comes back is named again."""
	if not (response is Dictionary) or not (response as Dictionary).has("desk"):
		return
	var raw = (response as Dictionary).get("desk")
	_ic_desk = raw if raw is Dictionary else {}
	if _desk_lines != null and is_instance_valid(_desk_lines):
		_desk_lines.set_desk(_ic_desk, int(current_turn))
	var standing := {}
	for region_name in _ic_danger_regions():
		standing[region_name] = true
	for region_name in _ic_danger_warned.keys():
		if not standing.has(region_name):
			_ic_danger_warned.erase(region_name)
	if map_area != null and map_area.has_method("set_danger_regions"):
		map_area.set_danger_regions(_ic_danger_regions())
	# Row IC, directives: the wars' goals — the map's gold ring, the province
	# panel's "Make this the war goal" (the courts we are fighting).
	if map_area != null and map_area.has_method("set_goal_regions"):
		map_area.set_goal_regions(_ic_goal_rings())
	var enemies := _ic_enemies_of(response)
	if not enemies.is_empty() or (response as Dictionary).has("active_wars"):
		_ic_enemies_known = enemies
	if region_panel != null and region_panel.has_method("set_war_goal_context"):
		region_panel.set_war_goal_context(_ic_goals(), _ic_enemies_known)
	_fun4_take_the_turn(response)   # row FUN, FUN-4: the map's marks, the strip, what sleeps
	if say_line:
		_ic_say_first_line()


func _process(_delta: float) -> void:
	"""Row IC: the list stands exactly while End Turn waits for its second
	press (eight roads end that wait; this is the one place that reads it),
	and keeps its place above the line while it stands."""
	if _turn_end_list == null or not is_instance_valid(_turn_end_list) or not _turn_end_list.visible:
		set_process(false)
		return
	if not _awaiting_end_turn_confirmation or bottom_left_ui == null or not bottom_left_ui.visible:
		_turn_end_list.hide_list()
		if end_turn_button != null:
			end_turn_button.focus_neighbor_top = NodePath("")   # the row it pointed at is gone
		set_process(false)
		return
	_ic_place_turn_end_list()


func _ic_open_door(door: Dictionary, _row_id: String = "") -> void:
	"""ONE road for every row of the desk and of the turn's-end list: the place
	that settles the matter. It sends nothing — and it does NOT end End Turn's
	wait (the review; `_on_envoy_clicked`'s own rule of August 23: "armed and
	visible is one state"). The list stays up while the wait stands, so a
	second matter is one press away, and "End Turn again, or Enter" still
	means what the list says; an order SENT ends the wait, as it always did
	(a wait ended here would have let the next End Turn straight through —
	every reason already named — with the other matters never seen again)."""
	if _is_modal_dialog_open():
		return
	match str(door.get("kind", "")):
		"marshal":
			_ic_go_to_marshal(str(door.get("marshal", "")))
			# Row IC, Session 2 (IC-9): a row about his exact order ("his
			# if-thens are used — renew them") also WRITES the order's
			# sentence on an empty command line - a door never sends.
			if str(door.get("line", "")) != "" and command_input != null \
					and command_input.text.strip_edges() == "":
				_write_on_the_line(str(door.get("line", "")))
		"region":
			_ic_go_to_region(str(door.get("region", "")))
		"day":
			_open_battle_day(str(door.get("enemy", "")))
		"envoys":
			_on_envoy_clicked()
		"ledger":
			_on_tutorial_open_ledger(int(door.get("tab", 0)))
		"congress":
			_on_wizard_open_congress_requested()
		"designs":
			# Row FUN, Session FUN-3: "Proclaim the Emperor's road" — the
			# Cabinet on the Emperor's Designs page.
			_ic_open_designs()
		"generals":
			_ui6_open_generals()
		"idle":
			_cycle_idle_marshal()
		"war":
			_on_tutorial_open_cabinet(str(door.get("opponent", "")))
		"court":
			_on_tutorial_open_cabinet(str(door.get("nation", "")))
		"balance":
			# Row FUN, FUN-4: the strip's league clock — the Balance of
			# Europe, the threat figure's own door (which courts fear France).
			if top_bar and top_bar.has_method("open_diplomatic_ledger_review"):
				top_bar.open_diplomatic_ledger_review("ledger_balance")
		"directive":
			# Row IC, directives: "N corps can march on Vienna, your war goal —
			# see the list" — the list, filled in; nothing is sent until Give.
			_open_directive_line(str(door.get("line", "")), bool(door.get("click", false)))
		"line":
			# Row IC, Session 3: "Set him on his own" — his card, and his own
			# proposal WRITTEN on the line (the read-back says the rest); a
			# door never sends.
			if str(door.get("marshal", "")) != "":
				_ic_go_to_marshal(str(door.get("marshal", "")))
			_write_on_the_line(str(door.get("line", "")))
	# A door that opened no window hands the keyboard back to the line (a
	# focused row would swallow the next typed letter as a hotkey).
	if not _is_modal_dialog_open() and not _is_screen_open() and command_input != null \
			and command_input.editable:
		command_input.grab_focus()
		_resume_editing()      # CC-X10: focus is not editing on Godot 4.4's LineEdit


func _ic_go_to_region(region_name: String) -> void:
	"""The camera on the province and its panel open (its chips are the
	remedies: garrison it, march a corps to it). Two roads that already
	exist, in order: a notice's "Show on map" (a covering screen steps aside,
	the camera goes there) and the panel's ONE door (`_on_map_region_clicked`,
	`by_door` — the window is lowered before the panel opens)."""
	if region_name == "" or region_panel == null:
		return
	if _order_engaged():
		_clear_order_selection()
	_on_show_on_map_requested(region_name)
	_on_map_region_clicked(region_name, true)


func _on_group_verb(verb: String) -> void:
	"""The group face's Hold / Fortify / Drill: the LIST of that order for the
	group, on the card — nothing is spent until Give."""
	_group_pick = ""   # (the review, C3) another verb pressed: the old pick is let go
	if _order_group.size() < 2 or not _order_input_ready() or verb == "":
		return
	# Row IC, Session 2 (IC-7): "Attack…" and "Support…" need their object -
	# the next click on the map names it (`_group_click`).
	if verb == "attack" or verb == "support":
		_group_pick = verb
		ToastLayer.say("Now click the enemy to attack." if verb == "attack"
			else "Now click the corps they are to support.", "")
		return
	_open_directive_line(_ic_group_address(_order_group) + ", " + verb, false)


func _group_pick_resolve(pick: String, region: String, piece_key: String) -> void:
	"""Row IC, Session 2 (IC-7): the click after the group's "Attack…" or
	"Support…". An attack by several is ONE battle - the first corps leads and
	the muster calls the others - so the LEAD's attack card opens (it says who
	will answer the guns). A support is each man's own order: the list."""
	var target := _order_target_key(region, piece_key)
	if pick == "attack":
		if not target.begins_with("enemy:"):
			# (the second look) the pick still waits: the toast asks for another click,
			# and the next click used to open the group's march list instead
			_group_pick = pick
			ToastLayer.say("Click an enemy corps in sight to attack.", "")
			return
		var lead := str(_order_group[0])
		_select_marshal(lead)
		if _order_marshal == lead:
			_open_order_card(target)
		return
	if piece_key == "" or not _own_field_marshal(piece_key) or _order_group.has(piece_key):
		_group_pick = pick   # (the second look) ... and so here
		ToastLayer.say("Click another of your corps for them to support.", "")
		return
	_open_directive_line(_ic_group_address(_order_group) + ", support "
		+ Utils.humanize_entity_name(piece_key), false)


func _on_save_army(army_name: String) -> void:
	""""Save as <army>": the army becomes exactly these corps (free; Take back undoes it)."""
	if army_name == "" or _order_group.size() < 2 or _chip_command_in_flight or not _order_input_ready():
		return
	_on_reward_command("form the " + army_name + " with " + _ic_names_line(_order_group))


func _on_disband_army(army_name: String) -> void:
	""""Disband <army>": the army is dissolved; its corps keep their orders (free; Take back undoes it)."""
	if army_name == "" or _chip_command_in_flight or not _order_input_ready():
		return
	_on_reward_command("disband the " + army_name)
