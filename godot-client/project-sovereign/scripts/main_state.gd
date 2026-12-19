extends Control

# =============================================================================
# main_state.gd — what the controller remembers: every constant, variable and scene node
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

# Set to true for verbose debug logging in editor
const DEBUG_VERBOSE := false
const PROPOSAL_CONFIRM_DIALOGUE_TYPES := [
	"proposal_confirm",
	"pushback_confirm",
	"proposal_execute",
	"proposal_options",
	"mission",
	"feasibility",
	"advisory",
	"force_declare_war_confirmation",
	# IGR-A2: this one was ABSENT, so every treaty break fired the
	# "Unknown diplomatic_dialogue dtype" push_warning on its way to the
	# popup. Rendering is unchanged (it has no `match` arm and still falls to
	# `_build_content`, which owns the Political Context block) — but that
	# route is now load-bearing, since the backend no longer inlines the
	# warning lines into the prose.
	"force_break_treaty_confirmation",
	"conflict_alert",
	"terms_guidance",
	"ultimatum_confirm",
	"ultimatum_demand_wizard",
	"war_purpose_selection",
	"settlement_confirm",
	"settlement_scope_replace_confirm",
	# G4F-8: the pair-substitute confirm chooser (leave the joint
	# settlement?) — joint draft kept until Proceed; Cancel restores REVIEW.
	"settlement_pair_substitute_confirm",
	# SC-5 reversal commit 2 (Slice G1): incoming AI settlement offers
	# reuse the proposal_confirm popup; the popup script branches on
	# dtype to render the incoming-offer arrival copy and Voice Bible
	# §16.1 incoming-offer voice.
	"incoming_settlement_offer",
	"ally_settlement_petition",
	# Aug 2026 health-check audit: the paradox backstop — when an answer to
	# a commitment paradox is unrecognised, diplomatic_executor re-attaches
	# the dialogue as a HARD_STOP diplomatic_dialogue. Neither dtype was
	# whitelisted, so the backstop fired the "Unknown dtype" warning on its
	# way to the generic popup. Rendering still falls to _build_content
	# (the dialogue carries talleyrand_text + options).
	"commitment_paradox",
	"alliance_paradox",
]
const SETTLEMENT_DIALOGUE_ACTIONS := [
	"confirm_settlement",
	"revise_settlement_terms",
	"back_out_settlement",
	# Re-front Slice 1 PROPOSE rail. `submit_settlement_for_review` round-trips
	# so the backend re-stages the REVIEW surface for the per-court ratification
	# gate. (GT-Slice-4: the settlement `adjust_terms` rail verb is retired with
	# the freeform editor — the guided per-court rows are the deep tier. The
	# bilateral terms-guidance flow still owns the backend `adjust_terms`
	# action id and resolves through the option-index path.)
	"submit_settlement_for_review",
	# Re-front UX follow-up: a blocked REVIEW offers "Return to terms" to
	# re-stage the conversational PROPOSE surface (round-trips, no params).
	"return_to_settlement_terms",
	# Re-front Slice 2 PROPOSE Tier-2 verbs: intent dials (whole-table from the
	# rail, focused from a per-court row), coverage edits, and court focus. They
	# round-trip with structured `scope` / `nation` params (sent as
	# `action_params`) so the backend re-drafts + re-scores per court live.
	"settlement_dial_harsher",
	"settlement_dial_generous",
	"settlement_cover_add",
	"settlement_cover_drop",
	"settlement_focus_court",
	# GT-Slice-1 guided demand-mutation verbs (Guided Terms §7 wiring
	# point 3). Round-trip with structured `nation` / `group` /
	# `clause_type` / `clause_index` / magnitude params as `action_params`;
	# the backend authors the fully-formed clause (direction fixed per
	# option) and re-scores the court live. The per-court row UI that
	# emits them lands in GT-Slice-3 — the ids are whitelisted now so the
	# transport contract is complete from the backend slice.
	"settlement_demand_add",
	"settlement_demand_remove",
	"settlement_demand_set_magnitude",
	# DDB-28: an ally's petition answered on the review's own line (carries
	# `nation` + `petition_key` + `answer` as action_params).
	"settlement_answer_petition",
	# SC-5R-2 follow-up: the non-destructive Back Out on the PROPOSE
	# authoring surface. Pops the staged settlement_confirm while preserving
	# the scoped draft (back_out_settlement discards; this suspend does not).
	"suspend_settlement_editor",
	"open_war_detail",
	"re_author_with_concessions",
	"apply_concession_baseline_replacement",
	"keep_current_settlement_draft",
	# SC-29 / G2-Slice-7 pair-scoped peace substitute CTAs. The backend
	# dialogue handler re-runs `evaluate_pair_peace_substitute_eligibility`
	# at click time and either stages the underlying propose_armistice /
	# propose_peace proposal dialogue or returns a humanized refusal.
	"seek_bilateral_peace",
	"seek_armistice_instead",
	# SC-31 / G2-Slice-8 Author surrender terms (Talleyrand). Backend
	# handler revalidates surrender-preset visibility at click time and
	# stages a fresh settlement_confirm with surrender_preset=true on
	# success, or returns a humanized refusal without mutating the draft.
	"author_surrender_terms",
	"apply_surrender_preset_replacement",
	# SC-33 / G2-Slice-9 recurring-gold authoring path. Backend stages
	# a finite `gold_per_turn` draft and revalidates it at click time.
	"author_recurring_gold_terms",
	"apply_recurring_gold_preset_replacement",
	# Empty first-open settlement authoring controls for winning-side
	# gold demands.
	"author_gold_indemnity_terms",
	"author_gold_per_turn_terms",
	# G2-Slice-G2e same-war different-scope settlement chooser.
	"replace_current_scope_draft",
	"keep_current_scope_draft",
	# G4F-8 pair-substitute confirm chooser: Proceed runs the handoff with
	# terms carry-over; Cancel restores the prior REVIEW exactly.
	"confirm_pair_substitute",
	"keep_joint_settlement",
	# SC-5 reversal commit 2 (Slice G1) incoming-offer actions. Accept
	# stages settlement_confirm with the offered package preserved;
	# Reject removes the pending entry without mutation; Request
	# Revision opens the editor seeded from the offered terms so the
	# player can answer with a counter draft.
	"accept_settlement_offer",
	"reject_settlement_offer",
	"request_settlement_revision",
	"acknowledge_ally_settlement_petition",
	# Slice H (approved July 3, 2026) full-agency ally petition verbs.
	# Grant adds the petitioned clause to the mounted PROPOSE draft;
	# Decline / Proceed Regardless records the refusal; Honor adjusts
	# the draft so a pledged war-bargain claim survives ratification.
	"grant_ally_petition_clause",
	"decline_ally_petition",
	"honor_bargain_in_settlement",
]

# UI References - Header Status
@onready var turn_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/TurnDisplay/TurnValue
@onready var actions_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/ActionsDisplay/ActionsValue
@onready var admin_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/AdminDisplay/AdminValue
@onready var gold_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/GoldDisplay/GoldValue
@onready var inf_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/ManpowerDisplay/InfValue
@onready var cav_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/CavalryDisplay/CavValue
@onready var art_value = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection/ArtilleryDisplay/ArtValue

# UI References - Main Interface
@onready var output_scroll = $BottomLeftUI/MainMargin/MainLayout/OutputScroll
@onready var output_display = $BottomLeftUI/MainMargin/MainLayout/OutputScroll/OutputDisplay
@onready var command_input = $BottomLeftUI/MainMargin/MainLayout/InputSection/CommandInput
@onready var send_button = $BottomLeftUI/MainMargin/MainLayout/InputSection/SendButton
@onready var diplomacy_button = $BottomLeftUI/MainMargin/MainLayout/InputSection/DiplomacyButton
@onready var end_turn_button = $BottomLeftUI/MainMargin/MainLayout/InputSection/EndTurnButton
@onready var open_envoys_button = $BottomLeftUI/MainMargin/MainLayout/InputSection/OpenEnvoysButton

# UI References - Minimize/Restore
@onready var bottom_left_ui = $BottomLeftUI
@onready var minimize_button = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/TitleRow/MinimizeButton
@onready var restore_button = $RestoreButton

# UI References - Global "Text Size" control (stacked +/-), UI-2c
@onready var scale_down_button = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/TitleRow/TextSizeBox/TextSizeButtons/ScaleDownButton
@onready var scale_up_button = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/TitleRow/TextSizeBox/TextSizeButtons/ScaleUpButton
@onready var text_size_label = $BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/TitleRow/TextSizeBox/TextSizeLabel

# ── UI-2: Expandable command window + UI scale (DEF-13 fold) ──
# The terminal is anchored bottom-left; it grows UP and to the RIGHT from that
# fixed corner (offset_left / offset_bottom stay put; offset_right / offset_top
# carry the width / height). A corner grip drives the resize.
#
# UI-2c: the header "Text Size" +/- buttons drive the GLOBAL interface scale
# (content_scale_factor) — the same value as the pause-menu "Interface Scale"
# slider — so one control enlarges the command window AND every ledger/pop-up
# uniformly (the map stays crisp via the renderer's native-res compensation).
# The old terminal-only font scale was retired: it never reached the pop-ups.
# UXR-1b: true while the command window's footprint is the viewport fraction
# (nothing stored) — the grip's release stores a size and clears it.
var _terminal_uses_default := true
# UXR-1b: the in-game sizing card ("Preview with a sample…" from the pause
# menu's Settings), on its own layer above the pause menu (120).
var _scale_card: ScaleCard = null
var _scale_card_layer: CanvasLayer = null
const TERMINAL_ANCHOR_LEFT := 10.0    # matches BottomLeftUI offset_left in main.tscn
const RESTORE_BUTTON_WIDTH := 170.0    # matches RestoreButton offset_right - offset_left
const TERMINAL_ANCHOR_BOTTOM := -10.0  # matches BottomLeftUI offset_bottom in main.tscn
const TOP_BAR_RESERVED_PX := 36.0      # matches BarContainer offset_bottom in top_bar.tscn
var _terminal_width := UiSettings.DEFAULT_TERMINAL_WIDTH
var _terminal_height := UiSettings.DEFAULT_TERMINAL_HEIGHT
var resize_grip: Panel = null
var _grip_dragging := false
var _grip_moved := false
var _grip_press_at := Vector2.ZERO
var _grip_grab_offset := Vector2.ZERO
# Top Bar (Session A)
var top_bar = null

# Map reference
@onready var map_area = $MapArea
# FUN4-56: the map, every layer of it, draws below the panels set over it
# (they stand at z 0 in this canvas; the map's highest own layer is 60, its
# tooltips are lifted back above the panels in `map_renderer_base`).
const MAP_UNDER_THE_PANELS_Z := -100
var _pending_initial_map_data: Dictionary = {}
# DEF-5 naval: the map overlay that rides the same boot stash (NAVAL_SPEC section 9)
var _pending_initial_naval_overlay: Dictionary = {}
var _pending_initial_map_topology: Dictionary = {}
var _initial_map_bootstrapped: bool = false
var _initial_topology_failed: bool = false

# Dialog Manager (R16)
var dialog_manager = null

# Objection Dialog
var objection_dialog = null
# Its response → dialog mapping (UXR3-X1): one home, the dialog's script.
const ObjectionDialogScript := preload("res://scripts/objection_dialog.gd")

# Redemption Dialog
var redemption_dialog = null

# Enemy Phase Dialog
var enemy_phase_dialog = null
var pending_enemy_phase_response = null  # Store response to check game_over after dismissal

# Morning Dispatch — stored for display after all dialogs are dismissed
var pending_dispatch_data = null

# Glorious Charge Dialog (Phase 3 Cavalry Recklessness)
var glorious_charge_dialog = null

# Capture Choice Dialog (Phase 6.2.E Plunder/Secure)
var capture_choice_dialog = null
var reward_dialog = null  # ES-7 second pass (§0.6.8): the Marshal's Reward dialog
var marshal_petition_dialog = null  # Jealousy v3.2: the marshal-petition channel (layer 114)
var proclamation_popup = null  # NA-6b: The Proclamation, a formation landmark (layer 117)
var pending_proclamation_data = null  # NA-6b: stashed card, shown when control returns
# GE-2 (row EP): the end screen — the Fall, the Humbled Peace, the Verdict of
# History, the Imperial Peace (layer 122). Endings are stashed on arrival and
# raised at control return (the NA-6b discipline); each cause is raised once.
var campaign_end = null
var pending_ending_queue: Array = []     # screen payloads awaiting a control-return tail
var _endings_shown: Array = []           # causes this client has raised (or adopted as history)
var _ending_fetch_pending: bool = false  # one GET /campaign_end in flight at a time
var _campaign_over: bool = false         # a TERMINAL ending stands — the command line never reopens (R3)
var pending_redemption_data = null  # PT-B1: stashed redemption, shown when control returns
var _redemption_recheck_turn: int = -1  # PT-B1: once-per-turn recovery poll

# BD: the Battle Diorama tableau (layer 121)
var battle_diorama = null
var pending_diorama_data = null   # stashed payload, raised when control returns
# Aug 30, 2026 review: the same stash, for the same reason. A capture
# question mounted DURING end-turn processing (the strategic loop takes a
# province) arrives on the SAME response as the enemy phase, the strategic
# reports, the jealousy battles and the Morning Dispatch — and the capture
# route matched first, returned, and `_display_result` never ran. The player
# was asked to sack or secure a town and the entire report of the turn that
# took it was gone. The question is not dropped: it is raised when control
# returns, exactly as the tableau is.
var pending_capture_response = null
var last_battle_diorama = null    # latest payload for the "⚔ View the field" link
var _diorama_standalone := false  # dismissal owns the input chain only when true
# Row BA, BA-3: the day's points.
var _battle_word_in_flight := false   # one press, one word (the table's chips and the panel's)
var _day_word_sent := false           # a word is out: its answer's tableau opens the table
var _day_table_held = null            # the tableau the table showed when the word was given
var _day_followup = null              # HIS clash's tableau, raised after ours
var _day_settled_for = null           # the payload that is the settled frame (no replay of the acts)
var _day_latest: Dictionary = {}      # enemy lead's name -> the latest block the client holds for his day
var _day_tables: Dictionary = {}      # enemy lead's name -> the last tableau the client holds for his day
var _day_say_later = null             # a typed word's day block, told AFTER the order's own reply
var _day_answer_pending := false      # BA3-X22: the pending table is the ANSWER to a word given from a table
var _day_parking := false             # BA3-X22: the table is being closed silently (a park, not a dismissal)
# Row FUN, FUN-B2: the order of battle and the hand.
var _battle_hand_rest = null          # the reply of a battle fought by the player's hand: handled when its window closes
var _phase_battle = null              # FUNB1-12: the dramatic battle of the enemy's turn this reply carries
var _phase_battle_watched = null      # ... once it has been opened on the field (the list's link opens it settled)
var _phase_list_serial := 0           # ... and the list that waits behind it (a world swap makes the wait stale)

# WO-D2/G1: the known-court name forms, built once for the Cabinet redirect.
var _diplo_nation_forms: Array = []

# Load Game Dialog (Phase 6: Save/Load)
var load_dialog = null

# Strategic Command Dialogs (Phase J)
var strategic_report_popup = null
var interrupt_popup = null
var clarification_popup = null
# CR-2: true while the backend holds a pending command_clarification dialogue
var _clarification_backend_pending := false
var pending_strategic_response = null  # Store response for post-report flow
var interrupt_queue: Array = []  # Queue of interrupts to show one at a time

# Session 8C Diplomatic Popups
var incoming_proposal_popup = null
var talleyrand_objection_popup = null
var sabotage_discovery_popup = null
# PL-23: talleyrand_redemption_popup removed (trust system deleted)
var vassal_rebellion_popup = null
var proposal_confirm_popup = null
# GT-Slice-4: the SC-5R EDIT-mode settlement editor popup is retired. The
# guided per-court rows on the proposal_confirm PROPOSE surface are the deep
# authoring tier; settlement failures re-attach the dialogue + error_display
# (CH-5) and re-mount the proposal_confirm popup.

# Commitment Paradox Popup (Deep Audit Session 8)
var commitment_paradox_popup = null

# Diplomacy Wizard (Diplomacy Button Session B)
var diplomacy_wizard = null

# War Status Panel (N4: HUD Layer 1 + Detail Layer 2)
var war_status_panel = null
var war_detail_popup = null
# UI-6: the Region Action Panel — map provinces answer a click (layer 26)
var region_panel = null
var _cached_wars: Array = []
var _seen_war_ids: Dictionary = {}
var _cached_coalition_data = null
var _has_active_wars: bool = false
var _learned_payload: Dictionary = {}   # Row IC 4b: the server's "learned" key, last seen
var _last_command_response: Dictionary = {}  # Cached for post-popup war panel refresh
var _dismissed_proposal_nation: String = ""  # PL-27: Suppress re-show after "Not Now"
var _pending_envoy_request_active: bool = false
# S14E-18: the Cabinet button's authored tooltip (kept to put back) and whether
# a standing letter has the Cabinet shut (the backend's `cabinet_locked`).
var _cabinet_tooltip_default: String = ""
var _cabinet_locked: bool = false
# S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): the Cabinet button's
# authored face (text and colour, kept to put back) and WHOSE letters shut it
# (the backend's `cabinet_locked_by`, printed court names) - `_cabinet_locked`
# now has a reader: the button's face says "shut" in amber while a letter that
# locks stands, and its tooltip names the court.
const CABINET_SHUT_FACE := "⚖ The Cabinet — shut"
var _cabinet_face_default_text: String = ""
var _cabinet_face_default_color: Color = Color(1, 1, 1, 1)
var _cabinet_locked_by: Array = []
# IGR-F: the turn number the letter-book was last auto-raised on. -1 = never.
var _envoy_digest_shown_turn: int = -1
# The marshal a reward-rail notification asked us to open, held across the
# /marshal_overview round trip (the dialog needs his whole card).
var _reward_deep_link_name: String = ""
# Music & Sound Core: war ids the audio layer has reacted to (anthem/fanfare).
var _audio_seen_war_ids: Dictionary = {}
# IGR-F: a digest seen on the wire but not yet raised. -1 = nothing waiting.
var _pending_envoy_digest_turn: int = -1
var _current_envoy_count: int = 0  # Tracks pending envoy count for end-turn gate
# Aug 30, 2026 review: the gate needs a DIFFERENT number from the badge.
# `pending_envoy_count` counts every letter in the book, including the
# persistent settlement offers that survive an end turn by design — so the
# warning claimed a loss that could not happen, and when a persistent offer
# was the only item it produced a stop nothing could clear.
var _current_lapsing_count: int = 0
# IQ-7 review R8(d): the client PETITIONS among the lapsing envoys, each
# with its price — the end-turn gate names them (a lapse is a refusal).
var _current_lapsing_petitions: Array = []
# S14C-X26: the moment letters among them, each with what its lapse does —
# a moment lapses as its decline, so the gate names it too.
var _current_lapsing_moments: Array = []
# FA-16 review round (Sept 4 2026): the cornered marshals whose last stand is
# unanswered (backend `pending_marshal_decisions`) — the end-turn soft-stop
# names them, because the enemy phase decides the question for him (FA-1).
var _current_decision_names: Array = []
# FA slice 3 review round (Sept 4 2026, R2-F2): a HARD STOP staged by an
# end-turn battle rides the backend's `deferred_dialogue` key. Stashed on
# arrival, raised at control return behind the report (the NA-6b discipline).
var pending_deferred_dialogue = null
var pending_petition_data = null  # FA slice 6 (FA-5): the end-turn petition, stashed
# CR-7-3 — THE RELAY. A compound order's dropped tail comes back on the wire
# as `relay_command` (only when sending it now is coherent: relay_kind
# "ready"); the client FILLS the command line with it at the control-return
# chokepoint and NEVER sends — the tutor-chip philosophy (muscle memory for a
# typed-command game). Stashed here on arrival like the petition and the
# Proclamation, because the response that carries it may be an objection or
# an interrupt whose modal returns control from its own handler.
var pending_relay_command := ""
# The line the last fill put on the command line, so `_execute_command` can
# tell the backend the tail was sent UNCHANGED (the CR-7-8 re-open instrument).
var _last_relay_fill := ""
# CF-4 (October 17, 2026) — THE REMEDY. A refusal whose remedy is one known
# verb ("Ney is fortified … Order 'unfortify' first") rides `remedy_command`;
# the client puts it in the ↳ offer slot (beside the line, one Tab away —
# never on the line, never sent). Once the remedy goes out the backend
# re-offers the refused order on the relay's keys, which the fill above
# already handles. Stashed like the relay, raised at control return.
var pending_remedy_command := ""
# Row IC, Session 2 (IC-8) — "Send what I understood": the line as the backend
# understood it, handed back with a typed line it held; written on the command
# line at control return (the relay's idiom), never sent.
var pending_understood_command := ""
# CC-0 "The line is the player's" (October 15, 2026). An order OFFERED to the
# line — a dispatch TODAY chip, the tutor, a relay arriving over a draft —
# never overwrites what the player is typing. It waits at the head of the
# suggestion row, and taking it (Tab, a click) parks the draft there instead,
# one Tab away; a parked draft comes back to the line when control returns.
var _offered_command := ""
var _parked_draft := ""
var _awaiting_end_turn_confirmation: bool = false
var mailbox_panel = null  # Session 2 follow-up: browsable envoy inbox
var _pre_hud_response_routes: Array = []
var _post_hud_response_routes: Array = []
# PC15-10 B4b (F9): the post-HUD table for a handler that has ALREADY
# rendered its result (the objection, charge and interrupt answers) — the
# redemption route re-renders the result, so there the redemption rides
# the stash and the one tail instead.
var _post_answer_response_routes: Array = []

# Pause Menu (Phase 6.5)
var pause_menu = null

# POSITION 7: the School of War tutor card (non-modal, CanvasLayer 90)
var tutorial_overlay = null

# Campaign Log (Phase 6.5)
var campaign_log = null
var dispatch_view = null

# Notification Bar (Phase 6.5)
var notification_bar = null

# API Client
var api_client = null

# Game state tracking
var actions_remaining = 4
var max_actions = 4
var admin_actions_remaining = 2
var max_admin_actions = 2
var current_turn = 1
var max_turns = 40
# DDB-R4 (Pre-Deploy S13b part 3): no order ends the turn by itself, so the
# auto-end warning copy (AUTO_END_WARNING / AUTO_END_WAITS_WARNING) is
# retired; a spent day turns the End Turn button gold and waits on it.
const DAY_SPENT_BUTTON_TEXT := "End Turn (E) ▸"
const END_TURN_BUTTON_TEXT := "End Turn (E)"
var gold = 1200
# DDB-13 (Pre-Deploy S13b part 2): next turn's projected net (the ledger's
# own forecast, `gold_projected_net` on every response) — the Gold counter
# carries it and the end-turn gate warns when the treasury will go negative.
var gold_projected_net: int = 0
var _has_gold_projected_net: bool = false
var _treasury_warned: bool = false
# S14E-7 (Pre-Deploy S14f): the end-turn gate's army item — the backend's ONE
# sentence ("3 corps stand below 40% morale beside Bagration (55,404,
# Podolia) — end the turn anyway?", `end_turn_army_warning` on every
# response, "" when none). `_army_warned` is the treasury line's latch: the
# gate stops once, re-arms when the sentence changes and when a gate passes.
var end_turn_army_warning: String = ""
var _army_warned: bool = false
# S14E-X31: the gate's SECOND clause on the same latch (`_army_warned`) — a
# corps sharing its province with an enemy force at 1.5x its strength or more
# ("Ney's corps (17,000) stands in peril — an enemy force of ~52,000 shares
# the field (Belgium).", `end_turn_peril_warning` on every response, "" when
# none). The dawn dispatch's IN PERIL, said again at the click.
var end_turn_peril_warning: String = ""
# Row BA, BA-3 (K12): the gate's third item — a day of battle that awaits OUR
# word. `pending_battle_days` rides every base envelope (and the boot's), one
# row a day with no question out: {enemy, enemy_shown, lead, lead_shown, field,
# field_shown, side, ours}. A response without the key leaves the list alone
# (the mailbox reads carry none). `_day_warned` is its own once-per-gate latch.
var pending_battle_days: Array = []
var _day_warned := false
var infantry_pool = 80000
var cavalry_pool = 15000
var artillery_pool = 10000
var pending_redemption = false  # True when awaiting redemption choice

# Command history (up/down arrow navigation)
var command_history: Array = []
var history_index: int = -1  # -1 means "new command mode"
# CX-3: what the player had typed before reaching into history, so
# walking back off the end gives the prefix back instead of a blank line.
var _history_anchor: String = ""
# CX3-R7: what the history WALK put on the line. Any other text means
# the player has edited it, so the walk is over and the completer wakes.
var _history_walk_text: String = ""
# CX-3: raised from 10 BECAUSE the walk is prefix-filtered now. Measured,
# lengthening an UNFILTERED walk makes the feature worse (16.3% at 50
# against 14.8% at 10, because each Up press costs a keystroke); filtered,
# the same change is worth 12.6% -> 21.4%. Session UI-5 PERSISTS it
# (UiSettings' command history), so a remembered line can name a marshal
# this campaign never showed (4.7% of the archived commands name a fogged
# marshal) — Session UI-6 (UI6-X1) filters what the COMPLETER offers: only a
# line whose every word stands on today's board is suggested
# (`_history_line_is_safe`). The Up / Down walk recalls every line the player
# typed, as typed — a typo walked back to be mended, a free word kept: a
# commander's name is public and only his place is fogged
# (`llm_client._askable_enemy_names`), so the walk writes nothing the player
# did not write.
const MAX_HISTORY = 50

# Message history limit (prevents infinite growth)
const MAX_MESSAGES = 100
var message_count = 0
# SF7-X17: every message the terminal holds, as `add_output` appended it —
# what `_trim_old_messages` keeps (Godot 4's `append_text` never updates
# `RichTextLabel.text`, which the trim used to read).
var _output_messages: Array = []
const THE_TRIM_KEEPS_THE_MESSAGES := true


const BOOT_HELP_META := "help:boot"


var _boot_board: Dictionary = {}   # FUN5-71: the board the boot help is printed with

# PC15-18: the screen hotkeys, reachable while typing. The command input
# holds focus after nearly every action (the client re-grabs it at every
# control-return tail), and a focused LineEdit consumes printable keys
# before _unhandled_input ever sees them — so the advertised letter
# hotkeys (the button labels say "(N)", "(L)", …) were dead in the game's
# dominant state; the playtest hit it on N/Moniteur. A bare letter must
# keep typing ("ney…" starts with n), so the focus-safe form is
# Alt+<key>, intercepted here on the F1 precedent below. The bare keys
# still work whenever the input is unfocused (_unhandled_input path).
const _SCREEN_HOTKEYS := {
	KEY_L: "event_log",
	KEY_T: "ledger",
	KEY_G: "generals",
	KEY_D: "diplomatic_ledger",
	KEY_R: "dispatch",
	# EA-E9 (SF-RR5): the Dispatch's second while-typing key — NVIDIA's and
	# AMD's overlays both default to Alt+R and eat it before the game sees it.
	KEY_B: "dispatch",
	KEY_N: "gazette",
}

# CX-3's own rule is that the game must not offer a sentence it cannot read,
# and CX-3's own history arm broke it: `_add_to_history` is called ~50 lines
# BEFORE the command is sent and takes no success flag, so a refused command
# is recorded and never un-recorded. Measured by the review round — type
# `quickly attack Mack`, be refused, then type `qui`, and the completer hands
# the refused sentence straight back, 5 of 5.
#
# CX-7 removes most of the supply by making those sentences READABLE again,
# but the rule has to hold for the ones that stay refused (`Nay attack Mack`,
# `Zorglub pull back`). So the history forgets a command the backend answered
# with a kind that means *I could not read that*: it is the same structured
# handle the executor has always stamped, now carried to the wire.
#
# Deliberately narrow. An ordinary refusal — "Cannot move into Swabia, enemy
# forces present" — is a sentence the game read perfectly well and the player
# may want it back, so it stays in history. Only unreadability is forgotten.
const UNREADABLE_KINDS := {
	"marshal_not_found": true,
	"enemy_addressee": true,
}

# ── DDB-57 (Pre-Deploy S13b part 4): a long reply can be read ─────────────
# The command window showed about four lines and a wheel notch moved a
# fraction of a small page (the engine's page / 8), so the reference — one
# block of ~9,500 px — could not be read (the sea #5). A notch now moves
# three whole lines; and a reply taller than the window opens at its FIRST
# line, the window raised to its tallest (`MAX_TERMINAL_HEIGHT`, fitted to
# the screen) until the next command, which puts it back. Never persisted:
# the player's own size is the grip's.
const OUTPUT_WHEEL_LINES := 3
var _reply_from_paragraph := -1     # the open reply's first paragraph, -1 = none
var _reply_raised := false          # the window stands raised for it
var _reply_restore_height := 0.0    # the height it goes back to


var _output_wheel_sum := 0.0   # FUN5-65: a touchpad's small steps, summed to a notch


# Row FUN, FUN-5 (FUN5-24): the press at 1600 x 900 — a log three lines
# tall, so most of a turn's paragraphs outgrow it, and a wheel stop inside one
# opened the window mid-sentence ("of France. The nearest host is Davout at
# Rhineland."). Whenever the top edge stands inside a paragraph, a band over
# the top line shows that paragraph's opening words, cut at a word with an
# ellipsis; the wheel never moves past a line the band covers
# (`Utils.log_wheel_stop`).
var _output_head_text := ""                 # the head last drawn, "" = none
var _output_parsed_key := -1
var _output_version := 0   # FUN5-70: one more at every write to the log (add, trim, clear)
var _output_parsed := PackedStringArray()


const LOG_FLOOR_SHORT := 80.0   # Session UI-4: 110 -> 80 — at 2.0 the window ate half the screen
const LOG_FLOOR_MIN := 60.0     # IC2-N1 (row FR, FR-1): the log's floor less the turn row's, never below this
const LOG_FLOOR := 140.0
const LOG_FLOOR_TALL := 180.0
# Session UI-2: under this logical height the header folds into one band.
const HEADER_FOLD_BELOW := 600.0
var _header_folded := false


var _resnap_queued := false
var _resnap_height := -1.0


# ── UXR-D3 (Pre-Deploy S9b): the map's own controls, [− ⌂ +] ──────────────
# The map had no on-screen zoom at all — the wheel and the keys only — and
# Home only re-centred. Three chips at the bottom-centre of the HUD band:
# zoom out, Fit Europe (the whole theatre: the contain-fit zoom AND the
# centre), zoom in. They never take keyboard focus from the command line.
const MAP_CONTROL_SIZE := 32.0
var map_controls: PanelContainer = null


var _map_zoom_out_btn: Button = null
var _map_fit_btn: Button = null


# ── Row PW part 3 (November 19, 2026): the map's key and the take-back ──────
# Two more chips on the map's own controls. "Key" opens what every mark on the
# map means (`map_key.gd`; the readers: "no key on the screen"). "Take back"
# takes the last order back while the server keeps it (`take_back.py`: until it
# shows something new, starts a fight or raises a question) — every reply says
# whether one is kept (`undo`), so the chip never offers an order that stands.
const MAP_KEY_FACE := "Key"
const MAP_KEY_TIP := "What the marks on the map mean  (%s)"
const TAKE_BACK_FACE := "Take back"
const TAKE_BACK_TIP := "Take back your last order: %s  (Ctrl+Z)\nYou can take an order back until it shows you something new, starts a fight or raises a question."
const TAKE_BACK_NONE_TIP := "%s\nCtrl+Z takes back your last order — until it shows you something new, starts a fight or raises a question."
const MapKeyPanel = preload("res://scripts/map_key.gd")
var _map_key = null
var _map_key_btn: Button = null
var _take_back_btn: Button = null
var _take_back_offer: Dictionary = {}
var _take_back_in_flight := false
const ZOOM_OUT_FLOOR_TIP := "Zoomed out as far as the map goes — the whole theatre is in view"
const FIT_EUROPE_DONE_TIP := "The whole theatre is already in view"


var _map_controls_fit_queued := false


var _take_warned := false       # row PW: the End Turn gate's "he can take it" latch

# ════════════════════════════════════════════════════════════
# WO-D2 "THE CABINET IS THE ONLY DOOR" (G1 — WEIRD_OUTCOMES_SPEC §3
# slice 7). These lists are a deliberate MIRROR of the mock parser's own
# diplomatic funnel (`llm_client._parse_command`), NOT a second
# hand-rolled classifier. That is the whole design: the CA9 through-line
# is two implementations of one rule drifting apart, so the redirect
# classifies a sentence EXACTLY as the backend already would — a
# sentence the parser calls diplomacy is the sentence the Cabinet
# claims — and the drift pin (tests/test_wo_slice7_cabinet_door.py)
# reds when the two lists diverge. One double-quoted string per line:
# the pin regex-extracts them.
# ════════════════════════════════════════════════════════════

# The war room owns this one verb (recorded decision, spec §3 slice 7:
# the wizard has no request_terms case; the war-detail button is the
# live, verified home — reversible by removing these two entries).
const DIPLO_WAR_ROOM_KEYWORDS = [
	"request terms",
	"request their terms",
]

# The Cabinet's family — mirrored from the parser's keyword blocks.
# PC-X42 … X45 (S14 part 2, the user's rule: diplomacy is never typed): the
# war purpose, Make Amends and the bargain's repudiation have their Cabinet
# rows now (F1 → the court → the row), so their typed verbs are claimed like
# the rest — no diplomatic verb keeps a typed-only road.
const DIPLO_FAMILY_KEYWORDS = [
	"for recognition",
	"to recognize",
	"to recognise",
	"sweeten",
	# VP1-X8 (Pre-Deploy S14b part 2): the Congress's summons is a diplomatic
	# act — the Congress of Paris row atop the Cabinet is its one road. The
	# parser's own heads (`llm_client._CONGRESS_SUMMONS_RE`); a question or a
	# hedge stays spoken (the advisory guard); a negation meets the shut door
	# like every negated diplomatic order (nothing executes either way).
	"summon the congress",
	"convene the congress",
	"call the congress",
	# VP-1 (S14b part 2): a road of the Empire — the road page's Proclaim is
	# its one road (`llm_client._PROCLAIM_VERB_RE` heads the line).
	"proclaim ",
	# VP-1 (S14b part 3): an Act of the Empire — the road page's Decree is its
	# one road (`llm_client._DECREE_VERB_RE`). "decree the", never "decree ":
	# the Berlin Decree is a LAW ("enact the Berlin Decree" stays typed).
	"decree the ",
	# VP1-X19 (S14b part 2, found by the proclamation's census): talks with a
	# court are a proposal (NPC-10's parse) — the door let them through.
	"hold talks with",
	"repudiate bargain",
	"repudiate the bargain",
	"break bargain",
	"renounce bargain",
	"cancel bargain",
	"void bargain",
	"make amends",
	"offer amends",
	"amends with",
	"amends to",
	"repair relations",
	"offer reparations",
	"send reparations",
	"set war purpose",
	"war purpose",
	"set objective",
	"declare purpose",
	"declare war on",
	"declare war against",
	"go to war with",
	"go to war against",
	"war on ",
	"war against ",
	"open hostilities",
	"declare hostilities",
	"invade ",
	"launch war",
	"ultimatum to",
	"give ultimatum",
	"issue ultimatum",
	"final offer to",
	"demand surrender",
	"submit or face",
	"accept or face war",
	"send ultimatum",
	"deliver ultimatum",
	"surrender or",
	"submit or",
	"cancel treaty",
	"break treaty",
	"renounce treaty",
	"end treaty",
	"tear up treaty",
	"abrogate",
	"dissolve treaty",
	"terminate treaty",
	"nullify treaty",
	"revoke treaty",
	"cancel agreement",
	"end agreement",
	"void treaty",
	# WO slice 11 (WO-20): the articled and alliance forms the parser's
	# `_mentions_treaty_break` now accepts — the Cabinet claims them too,
	# so a typed "break the alliance with Austria" reaches the wizard's
	# break flow (the one with a working breach preview) and never the
	# backend by the terminal (G1).
	"break the treaty",
	"cancel the treaty",
	"renounce the treaty",
	"end the treaty",
	"dissolve the treaty",
	"terminate the treaty",
	"revoke the treaty",
	"void the treaty",
	"tear up the treaty",
	"break alliance",
	"break the alliance",
	"break our alliance",
	"end alliance",
	"end the alliance",
	"end our alliance",
	"leave the alliance",
	"quit the alliance",
	"dissolve the alliance",
	"renounce the alliance",
	"cancel the alliance",
	"cancel the agreement",
	"end the agreement",
	"downgrade",
	"reduce commitment",
	"step down relations",
	"lower relations",
	"cool relations",
	"ally with",
	"ally against",
	"become allies",
	"form alliance",
	"form an alliance",
	"make alliance",
	"join forces with",
	"unite with",
	"unite against",
	"propose peace",
	"propose alliance",
	"propose armistice",
	"propose treaty",
	"propose vassalization",
	"propose vassal",
	"offer peace",
	"offer alliance",
	"offer armistice",
	"negotiate peace",
	"negotiate alliance",
	"negotiate with",
	"sue for peace",
	"seek peace",
	"make peace",
	"sign treaty",
	"sign peace",
	"peace with",
	"open borders with",
	"non-aggression with",
	"non aggression with",
	"defensive alliance",
	"pact with",
	"improve relations with",
	"charm ",
	"gather intel on",
	"spy on ",
	"undermine ",
	"reassure ",
	"send envoy to",
	"send diplomat to",
	"common peace",
	"general peace",
	"settle the war with",
	"open settlement with",
	"settle with",
	"make vassal",
	"vassalize",
	"subjugate",
	"autonomy",
	"end the war",
	"end this war",
	"stop the war",
	"i want peace",
]

# Gated on a NAMED COURT in the remainder — the parser's own P8-1
# lesson, mirrored ("invest in defenses" and "release prisoners" are
# not diplomacy, and "court martial" is not courting Bavaria). A
# false-positive interception is worse than the backdoor it closes
# (§6 never-do 15).
const DIPLO_NATION_GATED_PREFIXES = [
	"invest in ",
	"release ",
]

# Mirrors the parser's `\bcourt\b(?!\s+martial)` (llm_client) — the word
# anywhere, with no nation requirement. It was a nation-GATED prefix in
# the first cut, which required the court's name to sit immediately after
# the verb; the review round found *"court Bavaria's favour"* walking
# through on an apostrophe. The martial exception is the parser's own.
const DIPLO_COURT_WORD = "court"
const DIPLO_COURT_EXCEPTION = "court martial"

# Mirrors the parser's SECOND change_autonomy arm — (make|set|turn) plus
# a level name. The first cut carried only the word "autonomy", and
# "autonomous" does not contain "autonomy", so *"make Holland a puppet"*,
# *"set Holland to satellite"* and *"turn Saxony into an autonomous
# state"* all executed on a boot vassal.
const DIPLO_AUTONOMY_VERBS = [
	"make",
	"set",
	"turn",
]
const DIPLO_AUTONOMY_LEVELS = [
	"puppet",
	"satellite",
	"autonomous",
]

# Gated on a named court ANYWHERE in the sentence — mirrors the
# parser's D5 instrument gate ("guarantee our supply lines" must not
# fire) and its VS-3 cede gate ("grant Ney the duchy of Swabia" has no
# " to <nation>", so the reward verb is never claimed).
const DIPLO_NATION_ANYWHERE_KEYWORDS = [
	"guarantee",
	"sponsor",
	"subsidize",
	"subsidise",
	"bankroll",
	"license",
	"licence",
	"buy off",
	"buy out",
	"bought off",
	"bought out",
	"pay off",
	"pay out",
	# DD-1 S8 Step 3 (October 12, 2026): the ask-back ("ask Spain to return
	# Provence", "give back", "the return of") and the bid ("bid for
	# Sardinia", "enter the bidding for Saxony", "outbid") — court-gated.
	"to return ",
	"give back",
	"hand back",
	"the return of",
	"the restoration of",
	"bid for",
	"bidding for",
	"outbid",
]

# The address route. The parser sends ANY diplomat-addressed sentence
# into the diplomatic funnel, so the Cabinet claims the whole route —
# an EXEMPTION list, not a whitelist of nouns. A whitelist was the first
# cut and this slice's own corpus census killed it: fourteen ordinary
# orders slipped through it ("negotiate a ceasefire with Prussia",
# "make Saxony a protectorate", "sow discord between Prussia and
# Austria", "build rapport with Saxony"), because synonym phrasings are
# exactly what a whitelist cannot enumerate.
const DIPLO_ADDRESS_NAMES = [
	"talleyrand",
	"foreign minister",
	"ambassador",
	"diplomat",
	"envoy",
	"minister",
]

# What the address route does NOT claim: counsel (which the help still
# teaches as spoken — claiming "assess" would make the help a liar), and
# a military order sent to the wrong man, which already has a better
# answer than a Cabinet pointer ("Talleyrand, attack Prussia" earns the
# parser's own diplomatic_error).
const DIPLO_ADDRESS_EXEMPT_WORDS = [
	"assess",
	"advise",
	"advice",
	"counsel",
	"opinion",
	"report",
	"brief",
	"tell me",
	"remind",
	"attack",
	"charge",
	"bombard",
	"march",
	"retreat",
	"fortify",
	"drill",
	"scout",
	"garrison",
	"recruit",
	"defend",
]

# THE NEGATION EXEMPTION IS DELETED, and the reversal is recorded rather
# than quietly dropped. This slice first added one so PARSE-NEG's clause
# guards — which refuse "don't declare war on Austria" by name — would
# keep that sentence, on the reasoning that both paths execute nothing so
# only the VOICE differed. The review round proved the reasoning right
# and the mechanism wrong: a substring bail is a wildcard, and
# "declare war on Prussia WITHOUT delay" bailed straight past the Cabinet
# into a real war declaration (the guards blank the adverbial clause and
# issue the order). A door with a wildcard in it is not a door. So a
# negated diplomatic sentence is claimed like any other — nothing
# executes either way — and PARSE-NEG keeps every MILITARY negation
# ("Ney, don't attack"), which is its actual domain and is untouched
# here: no family keyword, no diplomat address, fail-open.

# A question is counsel, not an order (the contract's read-only
# exclusion) — "Talleyrand, what would it take to get peace with
# Prussia?" carries a family keyword and must still reach Talleyrand.
# WH-WORDS ONLY, and that restriction is load-bearing. The first cut
# also carried the modals and auxiliaries (should/will/can/do/have/is…)
# and the review round proved every one of them a hole: a modal opens an
# ORDER at least as often as a question — "have Talleyrand propose peace
# to Austria", "do declare war on Prussia", "should we declare war on
# Prussia" (no question mark) all parse at confidence 0.95 and SEND. A
# wh-word cannot begin an order, so only those exempt; anything else
# phrased as a question carries the question mark, which is tested first.
const DIPLO_ADVISORY_STARTS = [
	"what",
	"how",
	"where",
	"who",
	"whom",
	"why",
	"which",
]
# CRT-3 (SR-3a, September 26, 2026): the backend now answers a modal
# question about an act of state ("should we declare war on Prussia",
# "can we make peace with Austria") at Talleyrand's advisory desk instead of
# staging the chooser — so the door must SEND it, not claim it. The rule is
# the parser's own subject rule (`clause_guards.is_question`): a modal lead
# followed by a FIRST-PERSON subject asks; "will you declare war on Prussia"
# is the polite imperative and stays a Cabinet order. The copular and perfect
# leads have no imperative form at all and ask whatever follows ("is it wise
# to declare war"). `do` is deliberately absent from both lists: "do declare
# war on Prussia" is the emphatic order. The Python mirror in
# tests/test_wo_slice7_cabinet_door.py re-runs these two lists verbatim.
const DIPLO_MODAL_QUESTION_STARTS = [
	"should", "can", "could", "shall", "may", "might", "would", "will",
]
const DIPLO_NEVER_IMPERATIVE_STARTS = [
	"is", "are", "was", "were", "am", "does", "did", "has", "had",
]
const DIPLO_FIRST_PERSON_SUBJECTS = [
	"we", "i",
]

# DDB-10: the Cabinet row each refused verb lives on (the wizard's own
# display names), named in the door's refusal: "F1 → Prussia → Buy Off
# Their Design".
# VP1-X8: the rows that stand ATOP the Cabinet, under no court — named
# "F1 → <row>" (checked before the court rows below).
const DIPLO_CABINET_TOP_ROWS = [
	["the congress", "The Congress of Paris"],
	["proclaim", "The Emperor's Designs"],
	["decree the ", "The Emperor's Designs"],
]

const DIPLO_CABINET_CONTROLS = [
	["recognition", "Offer Gold for Recognition (while the Congress sits)"],
	# PC-R7 (ii) part 3: the league's bond — bind an ally; outbid a paymaster
	["bind ", "Bind to the War (an ally's page — one choice per enemy we share)"],
	["bond", "Outbid Their Bond (the bonded court's page — the table with her alone, the bid staged)"],
	["vassalize", "Subjugate (at war), or Propose Vassal (at peace)"],
	["subjugate", "Subjugate (at war), or Propose Vassal (at peace)"],
	["licen", "Sponsor Their Design — Licence"],
	["amends", "Make Amends"],
	["reparations", "Make Amends"],
	["repair relations", "Make Amends"],
	["bargain", "Repudiate the Bargain"],
	["war purpose", "Set War Purpose"],
	["set objective", "Set War Purpose"],
	["declare purpose", "Set War Purpose"],
	["set war goal", "Set War Purpose"],
	["buy off", "Buy Off Their Design"],
	["bought off", "Buy Off Their Design"],
	["pay off", "Buy Off Their Design"],
	["sponsor", "Sponsor Their Design"],
	["subsidi", "Sponsor Their Design"],
	["license", "Sponsor Their Design"],
	["licence", "Sponsor Their Design"],
	["guarantee", "Guarantee Their Borders"],
	["cancel mission", "Cancel (the mission's row), or Recall on the rail"],
	["recall", "Cancel (the mission's row), or Recall on the rail"],
	["bid for", "Bid for Their Allegiance (choose the sum on the row)"],
	["declare war", "Declare War"],
	["ultimatum", "Send Ultimatum"],
	["break treaty", "Break Treaty"],
	["downgrade", "Downgrade"],
	["armistice", "Propose Armistice"],
	["alliance", "Propose Alliance"],
	["open borders", "Propose Open Borders"],
	["peace", "Propose Peace"],
	["vassal", "Propose Vassal"],
	["improve relations", "Improve Relations"],
	["court ", "Court Nation"],
]

# ── Row FUN, Session FUN-B2: the order of battle and the hand ────────────────
# A key battle the player orders WAITS for him: the game answers the order with
# its card (`battle_hand`) and nothing has happened yet. The battle window opens
# on the field with the card under it; every press there goes to the game
# (`POST /battle_hand`) and comes back as the card again, a stop, or — after his
# last word — the battle itself, which plays on in the open window. What that
# last reply tells (the report, the goal, a province to plunder or secure) is
# told when the window closes, as every battle's is.

const BATTLE_UNREACHED_HINT := "Press again, or press Esc to put the battle away."


const DAY_SHOWS_ITS_LATEST_CLASH := true   # BA5-D2: one constant reverses it


var _pinned_refresh_queued := false

# Row PW (plain words): the log's echo of a press on the peace table. It read
# "Directing Talleyrand: submit settlement for review" — the action's key with
# its underscores taken out. A press of the table is said as what was pressed;
# every other dialogue's echo is as it was.
const PW_TABLE_ECHO := {
	"settlement_dial_generous": "offer them more",
	"settlement_dial_harsher": "ask for more",
	"submit_settlement_for_review": "review the deal",
	"return_to_settlement_terms": "back to the terms",
	"suspend_settlement_editor": "closed — the draft is kept until the turn ends",
	"back_out_settlement": "closed without signing",
	"confirm_settlement": "sign the peace",
	"settlement_cover_drop": "leave a court out",
	"settlement_cover_add": "bring a court in",
	"settlement_demand_add": "add a term",
	"settlement_demand_remove": "take a term off",
}


var _pw_table_answer_due := false   # a press on a dialogue awaits its /command answer


# UXR3-F3 (Pre-Deploy S12 part 2): the log follows its newest line, and the
# view's TOP line was cut in half under the command window's header. A pad
# under the text (the label's own bottom margin) makes the end of the scroll
# fall on a line's start: the top line whole, the newest line whole above
# the pad.
var _output_pad: StyleBoxEmpty = null

const EXECUTE_EMPTY_TIP := "Type an order first"
var _input_open := true


var _pw_toast_after_report := ""     # row PW: the autosave toast held while the report stands


# ═══ Row PW part 2 (November 18, 2026): THE ENEMY'S MOVES, PLAYED ON THE MAP ═══
# The user, of the report after End Turn: "can we show the pieces moving or
# something better? thinj on it". The report TOLD the turn; the map now SHOWS
# it first (the research the plan stood on: nothing important may happen off
# screen untold, and a preview beats three sentences):
#   beat 1  THE ENEMY MOVES — every piece the player can see marches to where
#           it now stands (`map_renderer_base.play_all_regions`), the provinces
#           still in their old colours;
#   beat 2  the provinces that changed hands take their new colour and pulse,
#           and the ones that are the player's business wear a plaque for a
#           moment ("Swabia — Bavaria lost it to Austria" — the digest's own
#           words, `while_you_waited._plaques`);
#   then    the report opens, as before, with the same lines and its buttons.
# Any click or key ends the telling at once. It is not played with Reduce
# motion on, with the switch off (Settings → Orders → "Show the enemy's moves
# on the map"), under a capture harness, or when the phase is fog alone (that
# was already one line in the log, S14G-27).
const PW_REPLAY_MARCH_S := 1.4      # row PW part 3: 0.9 -> 1.4 — the pieces walk their roads, and are heard
const PW_REPLAY_HOLD_S := 1.8      # the plaques' time
const PW_REPLAY_QUIET_S := 0.4     # nothing of the player's changed: a breath, then the report
const PW_REPLAY_BANNER := "THE ENEMY MOVES"
const PW_REPLAY_SKIP_HINT := "click, or press any key, to skip"
var _pw_replay_board: Dictionary = {}       # what the renderer played ({changed, moved}); {} = not played
var _pw_replay_running := false
var _pw_replay_beat := 0                    # 0 none · 1 the march · 2 the plaques
var _pw_replay_serial := 0
var _pw_replay_then: Callable = Callable()
var _pw_replay_layer: CanvasLayer = null
var _pw_last_replay: Dictionary = {}        # what the last telling showed (the instrument reads it)


# The review (PW2-R11): a key that is no answer — a modifier pressed alone
# (Alt on its way to Alt+Tab), a lock, the screenshot key.
const PW_REPLAY_NO_SKIP_KEYS := [KEY_SHIFT, KEY_CTRL, KEY_ALT, KEY_META, KEY_CAPSLOCK, KEY_NUMLOCK,
	KEY_SCROLLLOCK, KEY_PRINT]


# ═══ Row FUN, Session FUN-4 "the turn diet" (December 8, 2026) ═══════════════
# The report's head (the end-turn response's `turn_head`): five lines at most,
# the rest folded. The box opens on it; the log keeps the same lines and a door
# to the whole report — never the whole morning dispatch printed again (its
# every section is on the Dispatch screen). A reply with no head reads as before.
const DISPATCH_DOOR_META := "dispatch:open"
var _dispatch_told_by_the_head := false   # this turn's dispatch: the head printed its door


# ── Row FUN, FUN-4: the turn told on the map, the strip of what is coming, the
# systems that sleep. Three keys ride beside `desk` on every reply, each absent
# when it holds nothing (a reply WITH `desk` and without one of them means
# none): `turn_marks` (the map's marks until the next End Turn), `coming` (the
# clocks, each tagged with its system) and `wake` (what a sleeping system's
# chips, rail notices and strip rows are — hidden until it first touches
# France, unless Settings → "Show every system from the first turn" is on).
const ComingStripScript := preload("res://scripts/coming_strip.gd")
var _coming_strip = null                 # scripts/coming_strip.gd, built once
var _fun4_marks: Array = []              # the last reply's `turn_marks`
var _fun4_coming: Array = []             # the last reply's `coming`, before the wake's filter
var _fun4_wake: Dictionary = {}          # the last reply's `wake` ({} = nothing sleeps)
var _fun4_strip_fit_queued := false
const STRIP_BESIDE_MIN := 360.0          # the room beside the card a wrapping strip needs, else it stands under it


# ════════════════════════════════════════════════════════════════════════════
# GLORIOUS CHARGE DIALOG (Phase 3 Cavalry Recklessness)
# ════════════════════════════════════════════════════════════════════════════

var pending_charge_marshal: String = ""
var pending_charge_target: String = ""


# ═══════ UI-6: VASSAL CHIPS + DIPLOMATIC-LEDGER ACTIONS ═══════

# Review fix UI6-R2: bbcode chips have no disabled state while a command is
# in flight — without a latch a double-click sends the typed command twice
# (double recruit spend, double DP charge). One shared latch covers every
# chip pipeline (reward/commission/order, vassal, region panel); it clears
# in each result callback (which also runs on the failure path).
var _chip_command_in_flight := false


# ═══════ CC — "CLICK & COMMAND" (October 15, 2026) ═══════
#
# CC-0 "The line is the player's": nothing the client does destroys what the
# player is typing. Offers wait beside the line (`_offer_beside_line`); keys
# typed after a click on the map go to the draft (`_input`, type-through);
# every sender retires the end-turn latch (`_retire_line_latches`).
# CC-1 "Click names into the line": a map click while the caret waits for a
# name writes the province's (or the clicked piece's) name there.

# The words after which the line waits for a NAME (a province or a marshal).
const _NAME_SLOT_WORDS := {
	"to": true, "attack": true, "support": true, "pursue": true, "hold": true,
	"at": true, "on": true, "in": true, "into": true, "toward": true,
	"towards": true, "from": true, "via": true, "reach": true, "scout": true,
	"defend": true, "garrison": true, "follow": true, "join": true,
	"intercept": true, "engage": true, "relieve": true, "until": true,
	"besiege": true, "bombard": true, "cover": true, "guard": true,
	"near": true, "against": true, "and": true, "with": true, "behind": true,
}

var _draft_glow_region := ""


const COMMAND_PLACEHOLDER_FOCUSED := "Type command..."
const COMMAND_PLACEHOLDER_RELEASED := "Esc: menu · click to type"
# Session UI-6 (November 13, 2026): folded, the empty line shows an order to
# copy — the example the boot help's second line used to print (On the page
# the line reads COMMAND_PLACEHOLDER_FOCUSED, as authored).
const COMMAND_PLACEHOLDER_EXAMPLE := "Ney, attack Mack…"


# ═══════ CC-3 "SELECT, CLICK, ENTER" + DRAG (October 17, 2026) ═══════
#
# On an EMPTY line a click on a piece of ours SELECTS him: a ring at his feet,
# a strip saying what each click will do, and the provinces he can march to
# tinted by the march's own clock (`GET /march_reach` — every province in one
# pathfinding pass, Rule 8). The cursor then draws the quote's road as a
# ghost line; a click opens the CONFIRM CARD (the plan's D4 — modal, its own
# Enter and Esc) on the exact quote (`GET /march_quotes?marshal=…`, fetched
# once and kept for the selection's life): a province → march, an enemy we
# see → attack (march and attack beyond his reach), a corps of ours →
# support. [Send] goes down the typed road, [Put in line] fills the line,
# [Cancel] returns to the selection. A piece of ours dragged 8 px and dropped
# is the same gesture in one motion. The client composes no order and judges
# no rule: every word on the card is the quote's. The selection is let go on
# Esc, a right-click, open water, a click on him again, any send, the turn's
# end, a screen or another modal, a load or a new campaign, a typed draft,
# or the corps missing from the next board; a map gesture does nothing while
# a command is on the wire.

var _order_marshal := ""                  # the selected corps (roster key), "" for none
var _order_serial := 0                    # bumps on every change: a late answer for an old selection is dropped
var _order_reach: Dictionary = {}         # his GET /march_reach answer ({} while it is out)
var _order_quotes: Dictionary = {}        # "dest:Vienna" / "enemy:Mack" / "ally:Ney" -> its quote
var _order_quote_pending: Dictionary = {} # the same keys while their GET is out
var _order_hover_key := ""                # the target under the cursor
var _order_card_key := ""                 # the target the card shows (or waits for)
var order_card = null                     # the confirm card (dialog_manager "order_card")
var _order_strip: PanelContainer = null
var _order_strip_label: RichTextLabel = null
var _order_dwell: Timer = null
# The rest the cursor takes on a target before its exact quote is fetched —
# one GET for what the player is looking at, not one per province crossed.
const ORDER_DWELL_SEC := 0.15
# CC-5 "The war table": a Ctrl-click GROUP (two or more roster keys — one is
# a selection), the province its card is for, the sequencer's run while its
# lines go, and the corps `.` visited last.
var _order_group: Array = []
var _group_card_dest := ""
var _idle_cursor := ""
# Row IC, directives (November 19, 2026): the line the player typed while its
# LIST stands on the card (put back on the line if he cancels), the serial a
# list's read belongs to (a late answer for a list let go is dropped), the
# army a group was last picked from (the selection card offers "Save as"),
# and the armies the last reply carried (the chips beside the marshals').
var _directive_typed_line := ""
var _directive_card_typed := ""
var _directive_serial := 0
var _directive_waiting := 0   # row IC: the serial of a list asked for and not yet shown
# Row IC, Session 3b: the list's offer is being carried out ("Stand down Ney
# (free) and list again") — the card is HELD on its reading face until the list
# is drawn again; the offer's own reply must not let it go (pressed: the reply
# closed it with a stray "Not given" and the new list opened 110 px away).
var _directive_offer_held := false
# A list slow to come shows the "reading" card after this wait; one that comes
# sooner opens once, fully formed (a card that grows as its rows arrive bobs).
const DIRECTIVE_READING_DELAY_S := 0.35
var _group_from_army := ""
# Row IC, Session 2 (IC-7): the group face's "Attack…" / "Support…" is waiting
# for its click ("attack" / "support"; "" = no pick pending).
var _group_pick := ""
var _ic_armies: Array = []
var _ic_enemies_known: Array = []


# ═══════ Row PW "Plain Words" (November 18, 2026 — the first playtest) ═══════
#
# "clicking on genral and sending them somewhere is bad ux". Every click order
# opened the confirm card and waited for its Send. ONE CLICK SENDS a plain
# move or march now: the tag by the cursor has already said its price, its
# clock and what it does to the province (`_order_ghost_label`), and the
# backend's quote says when to ask instead (`confirm`: an attack, a refusal,
# a road that meets a corps or guarded ground, a province he would enter
# without taking). Settings → Orders → "Ask before every order" keeps the card.

var _order_go_pending := ""     # the target whose quote a click waits on, to send or ask
var _stack_picker = null        # the StackPicker (loaded by path)


const ORDER_CARD_WAIT_SEC := 0.35
var _order_card_wait := ""      # the target whose card waits on its quote


# Session UI-6 (N3): the card's hint. The card's title names him, its slots
# his own orders; the hint is what a click on the map does (a left click on
# another of ours picks him — the hint keeps to the orders).
# Row PW (plain words; one click sends): what a click does now, said as it is.
const ORDER_STRIP_HINT := "Click a province to send him · an enemy to attack · right-click a marshal to support him · Esc lets him go"
# Row IC, Session 2b (pressed in the real client): a man on his task to prove
# himself takes no orders, so his card never says "click a province to send
# him" — it says what a click on the map does now.
# (the blind readings: "Esc lets him go" read as perhaps releasing him from
# his task, three of three; "a click on the map gives him no order" read as
# oddly worded, two of three — the card above already says he takes none)
const ORDER_STRIP_TRIAL_HINT := "Esc closes this card"


# ═══════════════════════════════════════════════════════════════════════════
# CX-3 — THE PREDICTOR
# ═══════════════════════════════════════════════════════════════════════════
# The user asked for "a text predictor, or a way to make it more efficient".
# Row CX measured four shapes over the 1,416 archived commands before picking
# one, and two of the measurements overturned the obvious instinct:
#
#   * INLINE GHOST TEXT LOSES ON ITS OWN NUMBERS. After three characters the
#     top-ranked proposal is the intended command 29.1% of the time and
#     something else 63.4% of the time. Ghost text that is wrong two times in
#     three is noise on the one surface the player is concentrating on. The
#     shape that works here is a short RANKED LIST.
#   * RAISING `MAX_HISTORY` ALONE MAKES THE FEATURE WORSE — each Up press
#     costs a keystroke, so walking forty entries costs more than typing
#     twenty characters. That is only true of an UNFILTERED walk. Measured
#     against `_add_to_history`'s real semantics (consecutive-repeat dedupe,
#     front trim):
#
#         window   plain walk   prefix-filtered (type 3, then reach up)
#           10        14.8%                 12.6%
#           50        16.3%                 21.4%
#
#     Filtering is what makes lengthening pay, and lengthening is what makes
#     filtering worth more than three points. The two findings are only
#     inconsistent if you change one at a time, so this changes both.
#
# HISTORY IS PERSISTED — AND ITS OFFERS ARE FILTERED (UI6-X1; the walk is not).
# 4.7% of the archived commands name a marshal who is FOGGED on the 1805 boot
# board (`ArchdukeCharles` 37 times, `Kutuzov` 28), and `Ney, attack Archduke
# Charles` parses at 0.95 and executes. Session UI-5 writes the history to the
# player's settings (it outlives a restart), so it can carry those names into
# a campaign that never saw them. Session UI-6: a remembered line is OFFERED
# here only when EVERY word in it stands on today's board — our marshals, the
# corps in sight, the provinces, this table's verbs and a few joining words
# (`_history_line_is_safe`); the client keeps no roster of who is hidden, so
# the test is a whitelist and a hidden or invented name simply fails it (an
# offer is the table's suggestion). The Up/Down walk is the player's own
# recall and writes every line back as typed: a name is public under the fog
# doctrine (only a commander's place is secret), so it discloses nothing.
# The completer's OTHER source is `game_state`, whose `enemies` dict the
# backend has already fog-filtered, so nothing generated here can name a
# hidden corps.
#
# IT COMPLETES THE SLOT THE PLAYER IS IN, not the whole line. The grammar is
# `<Marshal>, <verb> <target>`, so there are only three slots and the prefix
# says which one you are in. That is why it can offer five accurate lines
# instead of five guesses: `Ney, ma` proposes marches, `Ney, attack M`
# proposes visible enemies whose name starts with M, and it never proposes a
# province where an enemy belongs.
const COMPLETIONS_ACTIVE := true
const MAX_SUGGESTIONS := 5

# The verbs the completer offers, with the slot each one takes.
#   "" = no target · "E" = a visible enemy France is AT WAR with ·
#   "R" = a province his march can reach · "A" = a province his move can
#   enter · "S" = a province within his scouting range · "H" = the province
#   he stands in · "M" = another of our marshals
# ⚠ THIS TABLE IS PINNED FROM PYTHON (`tests/test_cx3_the_predictor.py`):
# every line it can produce is filled with real names from the shipped 1805
# board and run through the REAL parser, and must resolve to the action named
# here. That is the IQ10-6 rule generalised — *the game must not offer a
# sentence it cannot read* — and it is what stops this table rotting the way
# the help text's `halt Ney` did.
#
# CX-R2 "THE OFFER IS REACHABLE" (the Command-Road Queue, slice 4): the rule
# is drawn one layer deeper — *the game must not offer a sentence it will
# refuse*. Measured on the 1805 boot before: 280 of 280 offered lines parsed
# and 169 were refused (60.4%), because every target pool ended in
# `out.sort()` — a marshal at Rhineland was offered Albania, Alentejo,
# Algiers — `attack` offered France's Bavarian ally and neutral Prussia,
# `garrison <R>` named a province the executor never reads, and `unfortify`
# / `drill` went to corps with no works and an enemy one march away. Each
# slot now draws from the executor's own answer, nearest first: `E` is
# `enemies[].at_war_with_player`, `R` walks `/map_topology` over
# `passable_nations` and the open sea crossings, `A` is
# `tactical_state.move_open` (the move executor's own probe), `S` stops at
# `tactical_state.scout_range`, `H` is his own province behind
# `garrison_refusal`, and a no-target verb is offered only where its
# `<verb>_refusal` is empty. Proof: `tests/test_cx_r2_the_offer_is_reachable.py`
# drives this completer headless and sends every line it offers to
# POST /command.
const _MARSHAL_VERBS := [
	["attack", "E", "attack"],
	["march to", "R", "move"],
	["move to", "A", "move"],
	["scout", "S", "scout"],
	["fortify", "", "fortify"],
	["unfortify", "", "unfortify"],
	["drill", "", "drill"],
	["defend", "", "defend"],
	["hold", "", "hold"],
	["retreat", "", "retreat"],
	["support", "M", "move"],
	["follow", "M", "move"],
	["garrison", "H", "garrison"],
]
# CX-R2: the no-target verbs whose OWN gate rides the payload — the field in
# the marshal's `tactical_state` that holds the executor's refusal ("" when
# the order would be taken). `retreat` is gated below on what the MAP shows
# (see `_in_visible_danger`); `hold` has no gate of its own.
const _VERB_GATE_FIELD := {
	"fortify": "fortify_refusal",
	"unfortify": "unfortify_refusal",
	"drill": "drill_refusal",
	"defend": "defend_refusal",
	"garrison": "garrison_refusal",
}
# A crossing verdict the navy lets through (`naval._OPEN_VERDICTS`) — any
# other verdict on a sea link is no road for the completer's march.
const _OPEN_CROSSINGS := ["open", "open_ratio", "window"]
# CR-7-7 — THE CONTINUATIONS. Once the line holds a complete `<verb> <target>`
# the table knows, the two compound forms the manual teaches are offered:
# the engine's one two-step order (`march to <R> then attack <E>`) and the
# standing hold's conditions (`hold [<R>] until <M> arrives` / `for 3 turns`
# / `until relieved`). Columns: [head verb, continuation text, slot] where
# the slot is "E" (a visible enemy), "M" (another of our marshals — the line
# ends " arrives") or "" (the text stands alone).
# ⚠ PINNED FROM PYTHON like `_MARSHAL_VERBS` (`tests/test_cr7_7_*.py`): every
# line this table can compose is filled with real names from the shipped
# 1805 board and run through the REAL parser AND the REAL executor.
const _CONTINUATIONS := [
	["march to", "then attack", "E"],
	["move to", "then attack", "E"],
	["hold", "until", "M"],
	["hold", "for 3 turns", ""],
	["hold", "until relieved", ""],
]
# Whole commands with no addressee.
const _BARE_COMMANDS := [
	["status", "status"],
	["end turn", "end_turn"],
	["economy", "economy"],
	["help", "help"],
	["what can I do", "status"],
]

var _suggestion_row: RichTextLabel = null
var _suggestions: Array = []
var _suggestion_index := 0
var _last_game_state: Dictionary = {}


# CRT-9: the completer's verbs, keyed to the probe's (`state_probe.VERBS`).
const _STATE_PROBE_VERB := {
	"attack": "attack", "march to": "march", "move to": "move",
	"scout": "scout", "fortify": "fortify", "unfortify": "unfortify",
	"drill": "drill", "defend": "defend", "hold": "hold",
	"retreat": "retreat", "support": "support", "follow": "follow",
	"garrison": "garrison",
}


# ── Row PW part 3 (November 19, 2026): what the typed line is FOR ────────────
# The user, twice: "look into if parser is ever fun … when can entering text be
# useful instead of a chore", "looking up things can be a pain is there a way
# to make it fun". Measured on the live parser (28 lines a person might type):
# every order has a button and a click is faster, but the line ANSWERS — "can
# Ney reach Vienna?" names the road and who stands on it, "what if Ney attacks
# Mack?" musters the battle without fighting it, "who is my best general?",
# "how much gold do I have?" — free, at once, and no screen holds those. And
# one line moves an army ("everyone, attack Mack"). The chore was the lookup:
# a name to remember, a phrasing to guess. So an EMPTY line, on Tab or a click,
# offers those questions ready-made from the board — the corps in hand, an
# enemy in sight — and Tab or a click takes one. Nothing is sent by taking it.
const LINE_IDEAS_PLACEHOLDER := "Ask or order · Tab: ideas"
var _line_ideas_wanted := false


# ════════════════════════════════════════════════════════════════════════════
# SESSION UI-5 (November 12, 2026) — THE FULL MEASURE: the integrator's block.
# Everything the wave-1 components ask of main.gd lives here, in one place, so
# the pinned functions above change by a line, not by a body: Help & Keys, the
# save dialog and the quick keys, the busy chip, toasts, Hide-HUD, the compact
# command window, the idle corps in the End Turn gate, the order cues, the
# map-mode chip and the camera jumps.
# ════════════════════════════════════════════════════════════════════════════

var codex: CodexView = null
var save_dialog: SaveDialog = null
var _busy_chip: BusyChip = null
var _ui5_end_turn_out := false        # an end turn is on the wire (the chip says "the courts move")
var _ui5_busy_kind := ""              # "save" / "load" while those calls are out
var _ui5_leave_pending := ""          # "" | "menu" | "quit" — a Save & leave awaiting its save
var _ui5_saved_for_leave := false
var _idle_warned := false             # the End Turn gate's idle-corps latch
var _hud_hidden := false              # H: the command window, war list, rail and region panel stand aside
var _hud_was_minimized := false
var _hud_region_was_open := false
var _war_last_scores: Dictionary = {}  # war id -> its last war_score (the Te Deum)
var _ui5_ap_mark := -1                # the day's AP as the send left it (an order that spent some succeeded)
var _ui5_order_text := ""             # the typed order the success cue is chosen from
var _ui5_calendar_label := ""
var _map_mode_chip: Button = null
var _ui5_quickload_pending := false

const UI5_MAP_MODE_NAMES := {"blended": "Lands & rule", "political": "Political", "terrain": "Terrain",
	"fear": "Who fears you",   # row FUN, FUN-2: each court coloured by its fear of France
	"sea": "Sea"}              # row FUN, FUN-5: who holds each sea, and the straits
const UI5_VERB_WORDS := [
	["unfortify", "unfortify"], ["fortify", "fortify"], ["drill", "drill"], ["train", "drill"],
	["repair", "repair"], ["build", "build"], ["watchtower", "watchtower"],
	["retreat", "retreat"], ["fall back", "retreat"], ["withdraw", "retreat"],
	["garrison", "garrison"], ["recruit", "recruit"], ["scout", "scout"],
	["charge", "charge"], ["bombard", "bombard"], ["attack", "attack"],
	["pursue", "pursue"], ["support", "support"], ["march", "move"], ["move", "move"],
	["hold", "hold"], ["square", "form_square"], ["wait", "wait"],
]
const UI5_MODALS_THAT_ASK_FOR_THE_LINE := ["clarification", "objection", "marshal_petition", "redemption"]
# The keys the focused command line owns — never remapped while typing.
const UI5_LINE_OWNED_KEYS := [KEY_TAB, KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_ENTER,
	KEY_KP_ENTER, KEY_ESCAPE, KEY_HOME, KEY_END, KEY_PAGEUP, KEY_PAGEDOWN]


# ════════════════════════════════════════════════════════════════════════════
# SESSION UI-6 (November 13, 2026) — THE COMMAND DESK: one window, three forms.
# The blind readers' F01–F03: a cramped desk with a stray rule and an empty
# band above the prompt; at Interface Scale 2.0 the command card over a third
# of the map; on 32:9 "the tiny HUD stranded in the corners". The window keeps
# every node path and takes the form its view asks for (`_desk_mode`):
#   desk    as authored — folded, its header one line of figures (the turn and
#           the chest are the top bar's), the marshal row above the log, the
#           log on the line, the send glyph and "⚖ Cabinet";
#   bar     the compact view: [line | send | End Turn (E) | ⋯] over the last
#           reply's line ("● N idle" · the reply · "T1 · 4/4 · 2/2"); the log a
#           drawer that opens upward (`_ui5_log_open`);
#   column  a very wide view (Utils.hud_columns): the whole left column — the
#           marshals a portrait grid, a long log; the map in the gap.
# Layout only: every order still travels the /command road as typed text.
# ════════════════════════════════════════════════════════════════════════════

const MarshalChipRowScript := preload("res://scripts/marshal_chip_row.gd")
const MarshalStateKit := preload("res://scripts/marshal_state.gd")
const DESK_PATH := "BottomLeftUI/MainMargin/MainLayout"
const STATUS_PATH := "BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection"
const BAR_MAX_WIDTH := 560.0
const BAR_WIDTH_SHARE := 0.70
const BAR_LOG_SHARE := 0.40
const BAR_REPLY_LINES := 2           # a typed order's reply this many lines long opens the bar's log
const DESK_MARGIN := 6               # the desk's inner margin inside the gilt frame (authored 12)
const BAR_MARGIN := 0                # the bar's: the frame's own 12 is its margin
const DESK_SEPARATION := 8
const BAR_SEPARATION := 4
const CABINET_FACE_SHORT := "⚖ Cabinet"
const CABINET_SHUT_FACE_SHORT := "⚖ Cabinet — shut"
const SEND_GLYPH := "letter"
const SEND_GLYPH_TIP := "Send the order (Enter)"
const SEND_GLYPH_PX := 32.0
const MORE_CABINET := 1
const MORE_SCALE_UP := 2
const MORE_SCALE_DOWN := 3
const MORE_MAP_MODE := 4
const MORE_HELP := 5
const MORE_LOG := 6
const MORE_MINIMISE := 7

var _desk_mode_now := ""
var _ui5_log_open := false           # bar: the log drawer stands open above the line
var _reply_held := false             # bar / column: the view holds the open reply's first line
var _reply_line_count := 0           # the open reply's lines (the bar opens its log at BAR_REPLY_LINES)
var _marshal_row = null              # the MarshalChipRow (scripts/marshal_chip_row.gd, loaded by path)
var _bar_row: HBoxContainer = null
var _bar_reply: Button = null
var _bar_figures: RichTextLabel = null
var _more_button: MenuButton = null
var _bar_reply_text := ""
var _send_words := ""                # the send button's authored words


# ── IC2-N1 (row FR, Session FR-1, November 23, 2026): the line on its own row ──
# Row IC Session 2's blind reading, three readers of three, unasked: with
# "Ney, retreat if outnumbered" typed the box showed "retreat if outnumbered" —
# the line shared its row with the send mark, the Cabinet and End Turn and stood
# 171 px wide at the first player's setup (Interface Scale 1.8 on 5120 x 1377),
# about twenty characters, and a task is a sentence. On the desk and in the
# column the Cabinet, End Turn and Open Envoys stand on a row of their own under
# the line (right-aligned, in their old order), so the line takes the window's
# width less the send mark. The slim bar (the compact view) keeps them on the
# line's row, as Session UI-6 built it: its height is the scarce thing there.
# Built in code and moved at run time, so no scene path changes (`@onready`).
var _turn_row: HBoxContainer = null


var _fr1_window_h := 0.0   # FR1-2: the window's height as `_relayout_terminal` set it (0 on the bar)


# [the key's node under the status row, its short word while folded ("" = the glyph alone)]
const DESK_KEY_WORDS := [
	["ActionsDisplay/ActionsLabel", "Actions"], ["AdminDisplay/AdminLabel", "Admin (build · recruit)"],
	["ManpowerDisplay/InfLabel", "Recruits: foot"], ["CavalryDisplay/CavLabel", "horse"], ["ArtilleryDisplay/ArtLabel", "guns"],
]


# ════════════════════════════════════════════════════════════════════════════
# SESSION UI-6 (November 13, 2026) — THE INTERACTION: the generals and the line.
# Row CC built most of the clicking; what it lacked (the plan's analysis):
#   * the selection card (scripts/selection_card.gd) in the strip's place —
#     his face, his state, seven FIXED order slots that send at once down the
#     chip road (N2), digits 1-7 on an empty line (N5);
#   * the right click is an order with a corps selected (N3) — a province:
#     march, an enemy in sight: attack, another of ours: support — and the
#     LEFT click on another of ours picks him (it used to open a support card);
#   * after an order the next idle marshal is selected, the camera on him
#     (Settings → Next marshal after an order, N4; Off: he is selected again);
#   * the marshal row's pen, the Generals' "On the map", the province panel's
#     names and a toast for an order sent from behind a screen (decision 15);
#   * the readback (N6): how the typed line will be read, before Enter —
#     GET /parse_preview, never sent; its chips FILL the line;
#   * UI6-X1: the persisted history OFFERS only lines every word of which
#     stands on today's board (the Up / Down walk recalls every line typed);
#   * on 32:9 the right column a framed wing (the province panel docks in it,
#     the selection card at its foot); the war detail suspends the rail.
# Every order still travels the /command road as typed text; the executor
# judges every rule (prices and refusals are the backend's, read through the
# shared MarshalState kit).
# ════════════════════════════════════════════════════════════════════════════

const SelectionCardScript := preload("res://scripts/selection_card.gd")
# The group face's hint: its title names the corps, its sum line the price.
# (row IC, directives: what a button with "…" opens is said before the press —
# the blind reading's three readers each asked what the "…" would ask next.
# Row IC, Session 2: seven such buttons now - the sentence names none, and says
# what the two that need a target ask for.)
const GROUP_CARD_HINT := ("Each button first shows each corps' order and price — nothing is spent until "
	+ "you Give; Attack… and Support… first ask you to click the enemy or the friend. To march them "
	+ "instead, click a province. Ctrl-click a marshal to add or drop him; Esc unselects them.")
const WING_INSET := 4.0              # the wing's frame inside the right column (the war list stands 8 in)
const WING_FRAME_DRAWN := false     # the interim reading: the empty full-height frame is not drawn
const WING_TOP_GAP := 2.0            # under the top bar's strip, enclosing the rail's slot (6 under it)
const WING_PAD := 8.0                # the selection card inside the wing's frame
const TOAST_REPLY_MAX := 96
const READBACK_DEBOUNCE_SEC := 0.22
const READBACK_CACHE_MAX := 24
const READBACK_MIN_CHARS := 4
const READBACK_MAX_CHARS := 500
const READBACK_STALE_ALPHA := 0.5
const READBACK_CHIPS_MAX := 3
# FR1-2 (row FR, Session FR-1 — IC2-N1's sibling, found by pressing): a long
# reading (an "on his own" task reads seventeen lines, about 500 px at the first
# player's setup) lifted the command window's head — the title and the counters —
# under the top bar. The row stands at most this share of the view; past it the
# reading scrolls in its own row.
const READBACK_VIEW_SHARE := 0.4
const READBACK_MIN_ROOM := 96.0   # FR1-2: never under three lines — the order, its price and "Taken"
# IC3-N1 (row FR, Session FR-1 — the blind readers did not know the gold chips
# under the line were buttons): each says, on hover, that it writes into the line.
const READBACK_FILL_TIP := "A button: adds these words into your sentence on the line — nothing is sent until you press Enter"
const COMPLETION_FILL_TIP := "Click it, or press Tab: it is written into your sentence on the line — nothing is sent until you press Enter"
const READBACK_ASK_KINDS := ["unknown_name", "needs_marshal", "secretary", "pending"]
const READBACK_LEAD_WORDS := ["what", "how", "where", "who", "everyone", "all"]
# UI6-X1: the joining words a remembered order may carry beside the board's
# names and the completer's verbs (never a proper name).
const HISTORY_JOIN_WORDS := ["to", "then", "until", "for", "turns", "turn", "arrives", "relieved",
	"the", "and", "what", "if", "can", "i", "do", "a", "at", "on", "in", "of", "his", "all",
	"every", "everyone", "now", "infantry", "cavalry", "artillery", "men", "start", "begin",
	"dig", "here", "up", "out", "off"]
# Typographic marks that split words like the plain ones do.
const HISTORY_BREAKS := "’‘“”—–…"

var _selection_card = null           # the SelectionCard (loaded by path)
var _right_wing: PanelContainer = null
var _card_sent_for := ""             # the marshal whose card (or gesture) sent the order on the wire
var _card_sent_stays := false        # his card's Cancel: the answer selects him again, whatever the setting
var _readback_row: RichTextLabel = null
var _readback_timer: Timer = null
var _readback_serial := 0
var _readback_asked := ""
var _readback_cache: Dictionary = {}
var _readback_last: Dictionary = {}
var _history_known: Dictionary = {}
var _history_known_built := false


var _price_rx: RegEx = null


# ════════════════════════════════════════════════════════════════════════════
# Row IC "Independent Command" — the desk (November 19, 2026)
# ════════════════════════════════════════════════════════════════════════════
# The first playtest: "everything feels convoluted and opaque and disconnected."
# The backend now says, on every reply, what the campaign is for, what each war
# is fought for and what wants a word this turn — ONE key, `desk`
# (`backend/game_logic/today.py`). This section draws it:
#
#   * the desk's three lines (`scripts/desk_lines.gd`) — THE PEACE, THE WAR,
#     TO DECIDE — on a small card at the map's top-left corner, beside the
#     command desk (it folds to one line); one line at the head of the slim bar;
#   * the turn's-end list (`scripts/turn_end_list.gd`) floating just above the
#     command line while End Turn waits for its second press — the same stop
#     the log's warning says (that warning is unchanged), as rows with doors;
#   * the map's standing mark on a province an enemy in sight can walk into;
#   * two more reasons for End Turn to stop once: such a province (named once
#     per province, not every turn) and a man who may attack without orders.
#
# A row's door NEVER sends an order and never spends anything: it selects the
# corps, shows the province, or opens the screen that settles the matter.

const DeskLinesScript := preload("res://scripts/desk_lines.gd")
const TurnEndListScript := preload("res://scripts/turn_end_list.gd")
const IC_LIST_CLOSING := "Press End Turn again, or Enter, to end the turn anyway."
const IC_LIST_NO_ACTIONS := "No actions are left — Take back (Ctrl+Z) undoes your last order. "
const IC_LIST_NARROW_BELOW := 560.0  # under this width a row of the turn's-end list wraps to two lines
const IC_LIST_ROW_PX := 24.0         # one line of a row, with its air
const IC_LIST_CHROME_PX := 70.0      # the list's head, its closing line and its frame
const IC_LIST_MIN_ROWS := 1
const IC_CARD_WIDTH := 480.0         # the card's ceiling, logical px
const IC_CARD_MIN_WIDTH := 300.0
const IC_CARD_SHARE := 0.30          # of the map's room
# Row FUN, FUN-4 (FUN4-32): on a SHORT view (the player's own 5120 x 1377 at
# Interface Scale 1.8 reads 2844 x 765) every row wrapped to two lines and the
# card stood at 65-68 % of the view's height (M4's rule: at most 60 %). There
# the card takes the width the view has and the height it lacks.
const IC_CARD_SHORT_VIEW := 900.0    # a view under this logical height is short
const IC_CARD_WIDE_WIDTH := 720.0    # the card's ceiling on a short view
const IC_CARD_WIDE_SHARE := 0.36     # of the map's room, on a short view

var _desk_lines = null               # scripts/desk_lines.gd, loaded by path
var _desk_card: PanelContainer = null   # the frame the lines stand in, over the map's corner
var _ic_fit_queued := false
var _ic_fit_passes := 0
var _ic_list_rows: Array = []        # the rows the turn's-end list stands for
var _ic_list_cap := 6                # how many of them it shows (the rest are counted)
var _ic_list_stood_frame := -1       # the frame its rows were last built (they measure true a frame later)
var _turn_end_list = null            # scripts/turn_end_list.gd, loaded by path
var _ic_desk: Dictionary = {}        # the last reply's `desk`
var _goals_told := {}                # row FUN, Session FUN-3: goal id -> true, told in this campaign
var _goals_pending: Array = []       # row FUN, Session FUN-3: GOAL MET lines waiting for the reply's end
var _goals_flush_queued := false
var _goals_said_later: Array = []    # row FUN, FUN-B1: goal toasts held while a battle waits to be watched
var _ic_danger_warned := {}          # province -> true: a turn's end has named it
var _ic_strike_warned := {}          # row id -> true: this turn's gate has named him
var _ic_first_line_said := false
