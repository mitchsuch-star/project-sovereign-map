extends Control

# =============================================================================
# PROJECT SOVEREIGN - Main UI Controller
# =============================================================================
# Handles command input, output display, and status updates
# Color scheme: Dark blue background, gold accents, cream text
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


const BOOT_HELP_META := "help:boot"


var _boot_board: Dictionary = {}   # FUN5-71: the board the boot help is printed with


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


func _maybe_print_parser_hint(response) -> void:
	"""C1 (the release build): ONE non-modal Berthier line, said once ever on
	this machine, on a campaign start with no key anywhere — neither the
	launcher's (`/test` says whether the war office parses live) nor a stored
	one (pushed right after this). Latched in UiSettings; never a nag, never a
	modal — the reactive-but-discoverable discipline of the Reward gate."""
	if bool(response.get("smarter_parsing", false)):
		return
	if UiSettings.get_api_key() != "":
		return
	if UiSettings.get_parser_hint_seen():
		return
	UiSettings.set_parser_hint_seen(true)
	add_output("[color=#" + Utils.COLOR_INFO + "]Berthier: \"Sire, the staff will read your orders as written. Should you wish the clerks to puzzle out unusual phrasings, see Settings — Smarter Parsing (optional).\"[/color]")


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


func _remember_game_state(game_state: Dictionary) -> void:
	"""CX-3: the completer's only board source.

	Everything it needs already rides every `/command` response —
	`marshals`, a FOG-FILTERED `enemies`, and `map_data` — so the predictor
	needs no endpoint of its own and cannot name a corps the player has not
	seen. Copied rather than referenced so a later response cannot mutate the
	list under the player's fingers mid-keystroke.
	"""
	if game_state is Dictionary:
		_last_game_state = game_state.duplicate(true)
		_ui6_refresh_marshal_row()   # Session UI-6: the desk's marshal row reads the same board
		_history_known_built = false   # UI6-X1: the board's words are read again
		_readback_forget()             # Session UI-6: a new board, new readings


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


func _on_send_button_pressed():
	"""Handle send button click."""
	_execute_command()

func _on_command_text_changed(_text: String) -> void:
	"""CX-3: re-derive the completion list as the player types. Reaching
	into history leaves `history_index` set, and a walk must not re-open the
	list under the line it just filled.

	CX3-R7. That guard never released. `history_index` is cleared only by
	`_add_to_history`, i.e. by SENDING, so recalling a line with Up switched
	the completer off for the rest of that line — and the ordinary thing a
	player does with a shell history is recall the last order and change its
	target. Measured on the real scene with real key events: after
	`Up` then four backspaces then `Bru`, the shipped code offered nothing,
	where a live completer had `Ney, attack Brunswick` — a single unambiguous
	completion. The row is dead at exactly the keystroke it exists for.

	The walk is over the moment the player EDITS, so the walk records what it
	put on the line and any other text is the player's own."""
	if history_index != -1 and _text != _history_walk_text:
		history_index = -1
		_history_anchor = ""
		_history_walk_text = ""
	if history_index == -1:
		_refresh_suggestions()
	_refresh_draft_glow()   # CC-1: the map answers the draft
	# CC-3: a typed draft takes the clicks back (CC-1's pen): the selection,
	# which lives only on an empty line, is let go.
	if _text.strip_edges() != "":
		_clear_order_selection()
	_readback_changed(_text)   # Session UI-6 (N6): the readback reads the line


func _on_command_submitted(_text: String):
	"""Handle enter key in command input."""
	_execute_command()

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


func _history_pool() -> Array:
	"""The history entries that begin with what is typed, oldest first.

	An empty (or whitespace) line yields the whole remembered history; typed
	words narrow it as before.

	Session UI-6: the walk recalls the player's OWN lines, every one as typed
	(a typo comes back to be mended); only the completer's offers read
	`_history_safe_lines()` (UI6-X1) — an offer is the table's suggestion and
	stands on today's board. A name is public under the fog doctrine; the walk
	writes nothing the player did not write."""
	var prefix: String = command_input.text if history_index == -1 else _history_anchor
	prefix = prefix.strip_edges()
	var remembered: Array = command_history
	if prefix == "":
		return remembered
	var out := []
	for past in remembered:
		if str(past).to_lower().begins_with(prefix.to_lower()):
			out.append(past)
	return out


func _history_previous():
	"""Navigate to previous command in history (up arrow).

	CX-3: the walk is PREFIX-FILTERED. Type `ney` and Up walks only the
	commands that begin `ney` — the standard shell idiom, and the thing that
	makes a longer window pay instead of cost (see MAX_HISTORY). With an
	empty line it is the old whole-history walk, byte-for-byte.
	"""
	if command_history.is_empty():
		return
	var pool := _history_pool()
	if pool.is_empty():
		return

	if history_index == -1:
		# Remember what the player had typed, so Down can give it back.
		_history_anchor = command_input.text
		history_index = pool.size() - 1
	elif history_index > 0:
		history_index -= 1
	# else: already at oldest, stay there

	command_input.text = str(pool[history_index])
	_history_walk_text = command_input.text       # CX3-R7
	command_input.caret_column = command_input.text.length()
	_clear_suggestions()
	_readback_sync()   # Session UI-6: a walked line is read (a code write emits no text_changed)

func _history_next():
	"""Navigate to next command in history (down arrow).

	CX-3: walks the same filtered pool, and coming off the end restores what
	the player had TYPED rather than blanking the line — a filtered walk that
	threw the prefix away would cost the keystrokes it just saved.
	"""
	if history_index == -1:
		# Already in new command mode
		return
	var pool := _history_pool()

	if history_index < pool.size() - 1:
		# Go forward in history
		history_index += 1
		command_input.text = str(pool[history_index])
		_history_walk_text = command_input.text   # CX3-R7
		command_input.caret_column = command_input.text.length()
	else:
		# At newest, return to new command mode
		history_index = -1
		command_input.text = _history_anchor
		_history_walk_text = ""                   # CX3-R7
		command_input.caret_column = command_input.text.length()
		_history_anchor = ""
	_readback_sync()   # Session UI-6: the walked (or restored) line is read

func _add_to_history(command: String):
	"""Add command to history if valid."""
	if command.is_empty():
		return

	# Don't add if same as last command
	if not command_history.is_empty() and command_history.back() == command:
		return

	command_history.append(command)

	# Trim to max size
	while command_history.size() > MAX_HISTORY:
		command_history.pop_front()
	UiSettings.set_command_history(command_history)   # Session UI-5: persisted

	# Reset to new command mode
	history_index = -1
	_history_anchor = ""
	_clear_suggestions()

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

func _forget_unreadable_command(response: Dictionary) -> void:
	if response.get("success", false):
		return
	var kind := str(response.get("kind", ""))
	if kind == "" or not UNREADABLE_KINDS.has(kind):
		return
	if command_history.is_empty():
		return
	command_history.pop_back()
	UiSettings.set_command_history(command_history)
	history_index = -1
	_history_anchor = ""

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

func _minimize_terminal():
	"""Collapse the terminal panel, show restore button."""
	bottom_left_ui.visible = false
	restore_button.visible = true
	if resize_grip:
		resize_grip.visible = false
	# A minimized terminal hands the map back its labels.
	_push_map_label_avoid_rects()
	_queue_fit_map_controls()

func _restore_terminal():
	"""Expand the terminal panel, hide restore button."""
	if _hud_hidden:
		# UI-5 review: Tab / the restore button while the HUD is hidden bring
		# the WHOLE HUD back (Hide-HUD's own road), never the window alone.
		_ui5_toggle_hud()
		return
	bottom_left_ui.visible = true
	restore_button.visible = false
	if resize_grip:
		resize_grip.visible = true
	_reposition_after_layout()
	command_input.grab_focus()
	_scroll_output_to_end()   # CC-X13


func _scroll_output_to_end() -> void:
	"""CC-X13 (CC-3's walk): a terminal restored after orders were given with
	it minimized — the map's gestures make that a way to play — came back on
	old scrollback: a hidden scroll never measured the lines added under it,
	and `add_output`'s scroll-to-end read a stale height. Once the restored
	log has laid out (and `_resnap_output` has run), it stands on its newest
	line."""
	for _i in range(5):
		await get_tree().process_frame
	if output_scroll != null and bottom_left_ui.visible:
		output_scroll.scroll_vertical = roundi(_output_follow_px())   # FUN-5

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


func _output_line_px() -> float:
	"""One line of the command window's text, in px (font height + spacing)."""
	if output_display == null:
		return 20.0
	var font: Font = output_display.get_theme_font("normal_font")
	var font_size: int = output_display.get_theme_font_size("normal_font_size")
	var sep: int = output_display.get_theme_constant("line_separation")
	if font == null:
		return 20.0
	return maxf(1.0, font.get_height(font_size) + float(sep))


func _on_output_wheel(event: InputEvent) -> void:
	"""DDB-57: a wheel notch travels three lines (the signal runs before the
	ScrollContainer's own handling, which accepting the event skips).

	Row FUN, FUN-5 (FUN4-59): the notch stops on the paragraph start nearest
	that travel, so the top edge never stands inside a sentence — a line's
	start only inside a paragraph taller than the window
	(`Utils.log_wheel_stop`)."""
	if not (event is InputEventMouseButton) or not event.pressed:
		return
	var up: bool = event.button_index == MOUSE_BUTTON_WHEEL_UP
	if not up and event.button_index != MOUSE_BUTTON_WHEEL_DOWN:
		return
	var notches: float = event.factor if event.factor > 0.0 else 1.0
	var notch_px := _output_line_px() * OUTPUT_WHEEL_LINES
	var step := notch_px * notches
	# FUN5-65 (the review of December 12): a touchpad sends a stream of small
	# steps (a factor under 1, the fraction of a notch each moves), and each
	# one moved the top edge a whole paragraph — the stop nearest a tiny
	# travel is the next paragraph's start. They are summed until together
	# they travel a notch, then move as one; a turn of the other way starts
	# the sum again. A mouse's notch (factor 1) moves at once, as before.
	var travel: float = -step if up else step
	if travel * _output_wheel_sum < 0.0:
		_output_wheel_sum = 0.0
	_output_wheel_sum += travel
	if absf(_output_wheel_sum) < notch_px - Utils.LOG_EDGE:
		output_scroll.accept_event()
		return
	travel = _output_wheel_sum
	_output_wheel_sum = 0.0
	output_scroll.scroll_vertical = roundi(Utils.log_wheel_stop(output_display,
		float(output_scroll.scroll_vertical), travel,
		output_scroll.size.y, _output_end_px()))
	output_scroll.accept_event()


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


func _output_head() -> String:
	"""The words of the paragraph the log's top edge stands inside, "" when
	it stands on a paragraph's start."""
	if output_display == null or output_scroll == null:
		return ""
	var para := Utils.log_head_paragraph(output_display, float(output_scroll.scroll_vertical))
	if para < 0:
		return ""
	# FUN5-70 (the review of December 12): keyed on the log's own count of
	# writes, not its characters and paragraphs — a trim that cut as many as
	# an append added left the old parse, and the head read another line.
	var key: int = _output_version
	if key != _output_parsed_key:
		_output_parsed_key = key
		_output_parsed = output_display.get_parsed_text().split("\n")
	return _output_parsed[para].strip_edges() if para < _output_parsed.size() else ""


func _on_output_scrolled(_value: float) -> void:
	if output_display != null:
		output_display.queue_redraw()


func _draw_output_head() -> void:
	"""Over the log's text, after it is drawn: the head of the paragraph the
	top edge stands inside, on a band over the line it covers."""
	_output_head_text = _output_head()
	if _output_head_text == "":
		return
	var top := float(output_scroll.scroll_vertical)
	var cover := Utils.log_head_px(output_display, top)
	var font: Font = output_display.get_theme_font("normal_font")
	var font_size: int = output_display.get_theme_font_size("normal_font_size")
	if cover <= 0.0 or font == null:
		return
	var pad: StyleBox = output_display.get_theme_stylebox("normal")
	var left: float = pad.get_margin(SIDE_LEFT) if pad != null else 0.0
	var right: float = pad.get_margin(SIDE_RIGHT) if pad != null else 0.0
	var w: float = output_display.size.x
	output_display.draw_rect(Rect2(0.0, top, w, cover), Utils.UI_LOG_HEAD_BAND)
	output_display.draw_line(Vector2(0.0, top + cover - 0.5), Vector2(w, top + cover - 0.5),
		Utils.UI_LOG_HEAD_RULE, 1.0)
	var room := maxf(w - left - right, 1.0)
	var sep := float(output_display.get_theme_constant("line_separation"))
	var baseline := top + cover - font.get_descent(font_size) - sep
	output_display.draw_string(font, Vector2(left, baseline),
		Utils.fit_words(font, font_size, _output_head_text, room),
		HORIZONTAL_ALIGNMENT_LEFT, room, font_size, Utils.UI_TEXT_DIM)


func _output_end_px() -> float:
	"""The end of the log's scroll, in px (its top edge at the end)."""
	var bar: VScrollBar = output_scroll.get_v_scroll_bar()
	return maxf(0.0, float(bar.max_value - bar.page))


func _output_follow_px() -> float:
	"""Row FUN, FUN-5: where the log stands when it follows its newest line —
	the end, or the newest paragraph's start when it alone is taller than the
	window (`Utils.log_follow_stop`).

	FUN5-64 (the review of December 12): UI6-X32's rule — a hidden log is
	never measured (a hidden label keeps a 1-px width, every character its
	own line, and reading its layout lays all of it out again); it follows
	to the plain end, and opening it re-snaps it (`_resnap_output`)."""
	if output_display == null or output_scroll == null:
		return 0.0
	if not output_scroll.is_visible_in_tree():
		return _output_end_px()
	return Utils.log_follow_stop(output_display, output_scroll.size.y, _output_end_px())


func _begin_reply() -> void:
	"""DDB-57: a typed order's reply opens here — after the echo, at the send.

	Row FUN, FUN-5 (FUN5-1): the reply's first line lands in the empty
	paragraph after the log's last newline — count − 1. Counted as `count`,
	a tall reply opened on its SECOND line (the FUN-5 probe, both setups)."""
	_reply_from_paragraph = maxi(0, output_display.get_paragraph_count() - 1) if output_display else -1
	_reply_line_count = 0   # Session UI-6: the bar counts the reply's lines


func _end_reply() -> void:
	"""DDB-57: the next command closes the reply and puts the window back."""
	_reply_from_paragraph = -1
	_reply_held = false   # Session UI-6: the bar's and the column's hold lets go
	if _reply_raised:
		_reply_raised = false
		_apply_terminal_size(_terminal_width, _reply_restore_height)


func _reply_top_px() -> float:
	if output_display == null or _reply_from_paragraph < 0:
		return 0.0
	var count: int = output_display.get_paragraph_count()
	if _reply_from_paragraph >= count:
		return float(output_display.get_content_height())
	return float(output_display.get_paragraph_offset(_reply_from_paragraph))


func _hold_tall_reply() -> bool:
	"""DDB-57: true when an open reply is taller than the window — which is
	then raised (once) and the view put on the reply's first line.

	Session UI-6: only the desk raises. The bar opens its log upward for a
	reply of more than a line, the column's long log only scrolls — each
	then holds the view on the reply's first line (`_ui6_hold_reply`)."""
	if _reply_from_paragraph < 0 or output_display == null or not bottom_left_ui.visible:
		return false
	# UI6-X32: the folded bar counts the reply's lines (`_reply_line_count`) and
	# never measures its hidden log (a 1-px label: see `_snap_output_to_a_whole_line`).
	if _desk_mode_now == "bar" and not _ui5_log_open:
		return _ui6_hold_reply(0.0)
	var reply_h: float = float(output_display.get_content_height()) - _reply_top_px()
	if _desk_mode_now == "bar" or _desk_mode_now == "column":
		return _ui6_hold_reply(reply_h)
	if not _reply_raised:
		if reply_h <= output_scroll.size.y:
			return false
		_reply_raised = true
		_reply_restore_height = _terminal_height
		_apply_terminal_size(_terminal_width, UiSettings.MAX_TERMINAL_HEIGHT)
	output_scroll.scroll_vertical = int(_reply_top_px())
	return true


func _on_scale_down_pressed() -> void:
	_step_ui_scale(-1)

func _on_scale_up_pressed() -> void:
	_step_ui_scale(1)

func _step_ui_scale(direction: int) -> void:
	"""Bump the GLOBAL interface scale one coarse step from the header Text Size
	buttons. Reuses _apply_ui_scale so the map-crispness compensation, terminal
	relayout, pause-slider sync, and persistence all happen in one place."""
	var current := UiSettings.get_ui_scale()
	_apply_ui_scale(current + float(direction) * UiSettings.UI_SCALE_BUTTON_STEP, true)

func _update_text_size_readout() -> void:
	"""Keep the Text Size control's tooltip showing the live percentage (the
	label text stays a stable "Scale" — UXR-X23 — so the header never reflows)."""
	if text_size_label and is_instance_valid(text_size_label):
		var pct := int(round(UiSettings.get_ui_scale() * 100.0))
		# UXR-X23: this control is the Interface SCALE (panels and text
		# together); Settings → Text size grows the words alone.
		text_size_label.tooltip_text = "Interface Scale: %d%% — scales the command window and every pop-up/ledger, panels and text together." % pct

func _create_resize_grip() -> void:
	if resize_grip and is_instance_valid(resize_grip):
		return
	# UXR-2 (October 12, 2026): the grip's look is the shared ResizeGrip
	# (moved there verbatim — the six top-bar screens carry the same one).
	# The command window keeps its OWN geometry: the HOST-mode grip has no
	# input of its own, and the fixed bottom-left corner, the desired /
	# displayed split and the viewport-fraction default stay below.
	resize_grip = ResizeGrip.make(ResizeGrip.Corner.TOP_RIGHT, ResizeGrip.TOOLTIP)
	resize_grip.name = "TerminalResizeGrip"
	# Session UI-2: the hatch stands inside the HUD frame's fillet, never
	# across its corner (the frame's thickness and a pixel).
	resize_grip.frame_inset = Utils.frame_thickness(
		bottom_left_ui.get_theme_stylebox("panel")) + 1.0
	add_child(resize_grip)
	resize_grip.gui_input.connect(_on_grip_gui_input)
	_position_resize_grip()

func _apply_terminal_size(width: float, height: float) -> void:
	"""Set the DESIRED terminal footprint (the user's intent) and lay it out.
	The desired size is clamped only to the absolute min/max — never to the
	window — so a transient viewport shrink (a window resize or a raised global
	scale) can't permanently shrink it. The window fit happens in
	_relayout_terminal, for DISPLAY only, and is never written back over intent."""
	_terminal_width = clampf(width, UiSettings.MIN_TERMINAL_WIDTH, UiSettings.MAX_TERMINAL_WIDTH)
	_terminal_height = clampf(height, UiSettings.MIN_TERMINAL_HEIGHT, UiSettings.MAX_TERMINAL_HEIGHT)
	_relayout_terminal()

func _relayout_terminal() -> void:
	"""Fit the DESIRED size to the current viewport for display only. Anchored
	bottom-left: the fixed corner stays, width extends offset_right, height
	extends offset_top (negative = upward). Growing the window back restores the
	intended footprint because _terminal_width/height are left untouched here.

	Session UI-6 (November 13, 2026): the window takes one of three forms
	(`_desk_mode`) — the DESK (as before: folded, its header one line of
	figures), the slim BAR on the compact view (the line, End Turn and ⋯ over
	the last reply's line, the log a drawer that opens upward — `_ui5_log_open`)
	and the COLUMN on a very wide screen (the whole left column; the map's room
	is the gap). The bar and the column size themselves: neither reads nor
	writes the stored size, and neither shows the grip."""
	var mode := _desk_mode()
	_ui6_apply_desk_mode(mode)
	var disp_w = clampf(_terminal_width, UiSettings.MIN_TERMINAL_WIDTH,
			maxf(UiSettings.MIN_TERMINAL_WIDTH, _hud_room().x - TERMINAL_ANCHOR_LEFT * 2.0))
	# Reserve the top-bar strip (CanvasLayer 75, y 0..36): without it a
	# full-height drag slides the header row and the corner resize grip under
	# the bar, where they are hidden and click-blocked — the grip becomes
	# unreachable and the terminal is wedged at full height.
	var disp_h = clampf(_terminal_height, UiSettings.MIN_TERMINAL_HEIGHT,
			maxf(UiSettings.MIN_TERMINAL_HEIGHT, size.y - 20.0 - TOP_BAR_RESERVED_PX - Utils.top_bar_growth()))
	# Session UI-2: the log's floor follows the room — 110 on a short logical
	# view (Interface Scale 2.0 on 900 px: the window yields the map more), the
	# authored 140, and 180 on a tall one (the 40 px the header's band saved).
	# Session UI-6: the bar's log is its drawer — BAR_LOG_SHARE of the view
	# while it stands open (hidden while it is folded).
	if output_scroll != null:
		output_scroll.custom_minimum_size.y = _fr1_log_floor(mode)
	_fold_header()
	# Session UI-6 (N8): folded, the chest and the turn leave the window — the
	# top bar carries both, the turn at every scale; the bar shows "T1" on its
	# reply line. On the page the desk's header stands as authored.
	var full_header := mode != "bar" and not Utils.explanations_folded()
	if gold_value != null and gold_value.get_parent() is Control:
		(gold_value.get_parent() as Control).visible = full_header
	if turn_value != null and turn_value.get_parent() is Control:
		(turn_value.get_parent() as Control).visible = full_header
	var left := _terminal_left()
	if mode == "bar":
		# The bar is its rows: its width a share of the view, its height its
		# own minimum (offset_top = offset_bottom; the frame grows upward to it,
		# grow_vertical BEGIN) — the offers, the readback and the open log each
		# raise it, and it falls back the moment they go.
		disp_w = minf(BAR_MAX_WIDTH, floorf(size.x * BAR_WIDTH_SHARE))
		disp_h = 0.0
	elif mode == "column":
		# The whole left column, under the top bar to the bottom margin.
		disp_w = maxf(Utils.hud_columns(size).x - TERMINAL_ANCHOR_LEFT - Utils.HUD_MARGIN,
				UiSettings.MIN_TERMINAL_WIDTH)
		disp_h = maxf(size.y + TERMINAL_ANCHOR_BOTTOM - _ui6_column_top(), UiSettings.MIN_TERMINAL_HEIGHT)
	# FR1-2: the window's own height, as drawn (the column's or the desk's; the bar
	# grows upward to its rows) — the room a long reading may take is read from it
	_fr1_window_h = disp_h if mode != "bar" else 0.0
	if _readback_row != null and is_instance_valid(_readback_row) and _readback_row.visible:
		_readback_fit_now.call_deferred()
	bottom_left_ui.offset_left = left
	bottom_left_ui.offset_bottom = TERMINAL_ANCHOR_BOTTOM
	bottom_left_ui.offset_right = left + disp_w
	bottom_left_ui.offset_top = TERMINAL_ANCHOR_BOTTOM - disp_h
	# UXR-D3: the minimized window's restore button keeps its corner too.
	if restore_button != null:
		restore_button.offset_left = left
		restore_button.offset_right = left + RESTORE_BUTTON_WIDTH
	_reposition_after_layout()
	# Session UI-4: the war list re-fits against the window's new rect (it
	# never stands on it — war_status_panel `_clear_the_command_window`).
	if war_status_panel != null and war_status_panel.visible \
			and war_status_panel.has_method("_fit_panel_to_content"):
		war_status_panel.call_deferred("_fit_panel_to_content")
	_ui6_fit_right_wing()   # Session UI-6: the 32:9 right column's frame follows the form


const LOG_FLOOR_SHORT := 80.0   # Session UI-4: 110 -> 80 — at 2.0 the window ate half the screen
const LOG_FLOOR_MIN := 60.0     # IC2-N1 (row FR, FR-1): the log's floor less the turn row's, never below this
const LOG_FLOOR := 140.0
const LOG_FLOOR_TALL := 180.0
# Session UI-2: under this logical height the header folds into one band.
const HEADER_FOLD_BELOW := 600.0
var _header_folded := false


func _fold_header() -> void:
	"""Session UI-2: under HEADER_FOLD_BELOW logical px of height (Interface
	Scale 2.0 on a 1600 x 900 screen) the header folds into ONE band — the
	window's name steps aside and the scale steppers and the minimise control
	ride at the end of the status figures — so the command window yields the
	map a row (the blind readers: at 2.0 it covered the map). At 600 and up
	the header is as authored; the scene's node paths are the scene's (the
	two controls move back on the unfold, in their order)."""
	var fold := size.y < HEADER_FOLD_BELOW
	if fold == _header_folded:
		return
	var content := get_node_or_null("BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent")
	if content == null or text_size_label == null or minimize_button == null:
		return
	var title_row := content.get_node_or_null("TitleRow") as Control
	var status := content.get_node_or_null("StatusSection") as Control
	var size_box := text_size_label.get_parent() as Control
	if title_row == null or status == null or size_box == null:
		return
	_header_folded = fold
	if fold:
		size_box.reparent(status, false)
		minimize_button.reparent(status, false)
	else:
		size_box.reparent(title_row, false)
		minimize_button.reparent(title_row, false)
	text_size_label.visible = not fold
	title_row.visible = not fold


func _log_floor() -> float:
	if size.y < 600.0:
		return LOG_FLOOR_SHORT
	if size.y >= 1000.0:
		return LOG_FLOOR_TALL
	return LOG_FLOOR


func _dress_status_glyphs() -> void:
	"""Session UI-2: a stat glyph before each status key — the turn, the day's
	orders, the administration, the chest, and foot / horse / guns (the same
	glyphs as the top bar and the books). The words stay; the glyphs lead."""
	# the log's chips are rimmed buttons too (Utils._unline_links' rule; the
	# log was added before the hook was installed)
	if output_display != null:
		output_display.meta_underlined = false
	var status := get_node_or_null("BottomLeftUI/MainMargin/MainLayout/Header/HeaderMargin/HeaderContent/StatusSection")
	if status == null or status.has_meta("glyphs_dressed"):
		return
	status.set_meta("glyphs_dressed", true)
	var pairs := [["TurnDisplay/TurnLabel", "turn"], ["ActionsDisplay/ActionsLabel", "actions"],
		["AdminDisplay/AdminLabel", "admin"], ["GoldDisplay/GoldLabel", "gold"],
		["ManpowerDisplay/InfLabel", "foot"], ["CavalryDisplay/CavLabel", "horse"],
		["ArtilleryDisplay/ArtLabel", "guns"]]
	for pair in pairs:
		var key := status.get_node_or_null(pair[0]) as Control
		if key == null:
			continue
		var glyph := TextureRect.new()
		glyph.name = "Glyph_" + str(pair[1])
		glyph.texture = load(Utils.glyph(pair[1]))
		glyph.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		glyph.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		glyph.custom_minimum_size = Vector2(16, 16)
		glyph.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		glyph.modulate = Color(Utils.UI_GOLD, 0.9)
		glyph.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var row := key.get_parent()
		row.add_child(glyph)
		row.move_child(glyph, key.get_index())


func _terminal_left() -> float:
	"""UXR-D3: the command window's fixed left edge — the HUD band's left
	edge plus the authored 10 (0 + 10 at Full, as ever).

	Session UI-6: the band WITH its columns (`hud_band_full`) — in the
	columns' layout `hud_band` is the map's gap, and the desk stands in the
	left column outside it."""
	return Utils.hud_band_full(size).x + TERMINAL_ANCHOR_LEFT


func _hud_room() -> Vector2:
	"""UXR-D3: the room the HUD has — the band's width by the viewport's
	height. The command window's default footprint and its width cap are
	fractions of this, not of the whole viewport."""
	var band := Utils.hud_band(size)
	return Vector2(band.y - band.x, size.y)


func _hud_size_room() -> Vector2:
	"""Session UI-4: the room the command window's DEFAULT footprint is a
	fraction of — the band, never wider than the 16:9 zone on a very wide
	view (`Utils.hud_size_room`): at the screen's edges the window keeps the
	size it had in the zone; only its corner moves. The width CAP stays the
	whole band (`_hud_room`), so a player may still drag it wider."""
	return Vector2(Utils.hud_size_room(size), size.y)

func _position_resize_grip() -> void:
	if resize_grip == null or not is_instance_valid(resize_grip):
		return
	# Session UI-6: the grip is the desk's — the bar and the column size
	# themselves (a drag there would store a size neither reads).
	resize_grip.visible = bottom_left_ui.visible and _desk_mode_now == "desk"
	if not bottom_left_ui.visible:
		return
	# Read the ACTUAL rendered rect: BottomLeftUI is a PanelContainer, so it
	# clamps up to its combined minimum size (header + output + input row), and
	# A+ text scale enlarges that min — the grip must follow the real top-right
	# corner, not the requested footprint, or it strands mid-panel.
	var rect: Rect2 = bottom_left_ui.get_global_rect()
	var corner := Vector2(rect.position.x + rect.size.x, rect.position.y)
	resize_grip.position = corner - resize_grip.size * 0.5

func _reposition_after_layout() -> void:
	# Font/scale changes can reflow container min-sizes a frame later.
	call_deferred("_position_resize_grip")
	call_deferred("_push_map_label_avoid_rects")
	_queue_fit_map_controls()
	call_deferred("_resnap_output")


var _resnap_queued := false
var _resnap_height := -1.0


func _on_output_scroll_resized() -> void:
	"""The log's height changed (a relayout, the column, the drawer): re-snap its
	top onto a whole line once, after the layout settles (a width-only change
	re-wraps and is caught by add_output's own snap)."""
	if output_scroll == null or _resnap_queued:
		return
	if is_equal_approx(output_scroll.size.y, _resnap_height):
		return
	_resnap_height = output_scroll.size.y
	_resnap_queued = true
	call_deferred("_resnap_output_once")


func _resnap_output_once() -> void:
	_resnap_queued = false
	_resnap_output()


func _resnap_output() -> void:
	"""UXR-D4 (Pre-Deploy S12b): the command window re-fitted — the Side
	Desk's dock narrowed the HUD band, the scale or the window changed — so
	its lines re-wrapped and the whole-line end (UXR3-F3) is measured again,
	the log kept on its newest line when it stood there."""
	if output_scroll == null or output_display == null:
		return
	# Row FUN, FUN-5: "at the end" is where the log follows its newest line.
	var at_end: bool = output_scroll.scroll_vertical >= int(_output_follow_px()) - 2
	# Measured from no pad: the old one was the old width's.
	if _output_pad != null and _output_pad.content_margin_bottom != 0.0:
		_output_pad.content_margin_bottom = 0.0
	await get_tree().process_frame
	await get_tree().process_frame
	await _snap_output_to_a_whole_line()
	await get_tree().process_frame
	if _reply_raised or _reply_held:
		output_scroll.scroll_vertical = int(_reply_top_px())   # DDB-57: the reply's first line
	elif at_end:
		output_scroll.scroll_vertical = roundi(_output_follow_px())


# ── UXR-D3 (Pre-Deploy S9b): the map's own controls, [− ⌂ +] ──────────────
# The map had no on-screen zoom at all — the wheel and the keys only — and
# Home only re-centred. Three chips at the bottom-centre of the HUD band:
# zoom out, Fit Europe (the whole theatre: the contain-fit zoom AND the
# centre), zoom in. They never take keyboard focus from the command line.
const MAP_CONTROL_SIZE := 32.0
var map_controls: PanelContainer = null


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


func _pw3_toggle_map_key() -> void:
	if _map_key == null or not is_instance_valid(_map_key):
		# Its own layer: over the map and the map's names (they stood on the
		# key), under the war card (25) and every window.
		var key_layer := CanvasLayer.new()
		key_layer.name = "MapKeyLayer"
		key_layer.layer = 24
		add_child(key_layer)
		_map_key = MapKeyPanel.new()
		key_layer.add_child(_map_key)
	_map_key.toggle()
	_pw3_fit_map_key()


func _pw3_fit_map_key() -> void:
	"""The key stands over the map's controls, centred on the HUD band and
	kept clear of the command window (left) and the war card (right): as many
	columns as that room seats."""
	if _map_key == null or not is_instance_valid(_map_key) or not _map_key.visible:
		return
	var band := Utils.hud_band(size)
	var left: float = band.x + Utils.HUD_MARGIN
	if bottom_left_ui != null and bottom_left_ui.visible:
		left = maxf(left, bottom_left_ui.get_global_rect().end.x + Utils.HUD_MARGIN)
	var right: float = band.y - Utils.HUD_MARGIN
	var hud := _war_hud_rect()
	if hud.size.x > 0.0:
		right = minf(right, hud.position.x - Utils.HUD_MARGIN)
	var floor_y: float = size.y - Utils.HUD_MARGIN
	if map_controls != null and is_instance_valid(map_controls):
		floor_y = minf(floor_y, map_controls.position.y - Utils.HUD_MARGIN)
	# Row FUN, S16 (S16-38): the room's height too — in a room shorter than
	# the key its body scrolls, where it ran off the foot of a laptop's screen.
	_map_key.fit(right - left, floor_y - _ui6_column_top())
	var ks: Vector2 = _map_key.get_combined_minimum_size()
	var x: float = clampf((left + right - ks.x) / 2.0, left, maxf(left, right - ks.x))
	# … and in a room narrower than one column (the compact view) the key
	# stands over the command window, never off the screen's edge.
	x = minf(x, maxf(band.x + Utils.HUD_MARGIN, right - ks.x))
	var y: float = maxf(_ui6_column_top(), floor_y - ks.y)
	_map_key.position = Vector2(x, y)
	_map_key.size = ks


func _pw3_note_take_back(response) -> void:
	"""Every reply says whether the last order can be taken back (`undo`:
	{available, words, why}); a reply without the key (an older server, a
	read) leaves the chip as it stands."""
	if response is Dictionary and (response as Dictionary).get("undo") is Dictionary:
		_take_back_offer = ((response as Dictionary).get("undo") as Dictionary).duplicate()
	if _take_back_btn == null or not is_instance_valid(_take_back_btn):
		return
	var available: bool = bool(_take_back_offer.get("available", false)) and not _take_back_in_flight
	var why := str(_take_back_offer.get("why", ""))
	if why == "":
		why = "There is no order to take back."
	Utils.set_available(_take_back_btn, available,
		TAKE_BACK_TIP % ("“" + str(_take_back_offer.get("words", "")) + "”"), TAKE_BACK_NONE_TIP % why)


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
const ZOOM_OUT_FLOOR_TIP := "Zoomed out as far as the map goes — the whole theatre is in view"
const FIT_EUROPE_DONE_TIP := "The whole theatre is already in view"


func _refresh_map_controls() -> void:
	"""UXR3-12 (Pre-Deploy S12): honest availability on the map's chips —
	Zoom out is disabled at the minimum zoom and ⌂ at the fit (the contain-fit
	zoom, centred), each with its reason as the tooltip."""
	if map_area == null or not map_area.has_method("is_fit_view"):
		return
	if _map_zoom_out_btn != null:
		Utils.set_available(_map_zoom_out_btn, not map_area.is_at_min_zoom(),
			str(_map_zoom_out_btn.get_meta("tip", "")), ZOOM_OUT_FLOOR_TIP)
	if _map_fit_btn != null:
		# Session UI-3: on a very wide screen ⌂ toggles the map filling the
		# width and the whole sheet — it always acts, and says which comes next.
		if map_area.has_method("home_toggles") and map_area.home_toggles():
			Utils.set_available(_map_fit_btn, true, map_area.home_tip(), FIT_EUROPE_DONE_TIP)
		else:
			Utils.set_available(_map_fit_btn, not map_area.is_fit_view(),
				str(_map_fit_btn.get_meta("tip", "")), FIT_EUROPE_DONE_TIP)


func _on_map_zoom_out() -> void:
	if map_area != null and map_area.has_method("zoom_step"):
		map_area.zoom_step(false)


func _on_map_zoom_in() -> void:
	if map_area != null and map_area.has_method("zoom_step"):
		map_area.zoom_step(true)


func _on_fit_europe() -> void:
	# Session UI-3: the chip's own door — the filled view and the whole sheet
	# in turn on a very wide screen, the whole sheet everywhere else.
	if map_area != null and map_area.has_method("home_view"):
		map_area.home_view()
	elif map_area != null and map_area.has_method("fit_europe"):
		map_area.fit_europe()


func _on_wide_map_changed(_mode: String) -> void:
	"""Session UI-3: Settings → DISPLAY → Wide map — the map's boot view
	re-derived (filled on a very wide screen, else the whole sheet)."""
	if map_area != null and map_area.has_method("apply_boot_view"):
		map_area.apply_boot_view()
	_refresh_map_controls()
	# Session UI-4: on a very wide screen the HUD band follows the map — Auto
	# stands the HUD at the screen's edges while the map fills the width and
	# in the 16:9 zone while it shows the whole sheet (Utils.hud_band_full).
	_refit_hud_band()


var _map_controls_fit_queued := false


func _queue_fit_map_controls() -> void:
	if not _map_controls_fit_queued:
		_map_controls_fit_queued = true
		_fit_map_controls.call_deferred()


func _fit_map_controls() -> void:
	"""The cluster's place: the bottom-centre of the HUD band; to the right
	of the command window when the window reaches past the centre; above the
	war HUD's corner when there is no room between the two."""
	_map_controls_fit_queued = false
	if map_controls == null or not is_instance_valid(map_controls):
		return
	var band := Utils.hud_band(size)
	var cs := map_controls.get_combined_minimum_size()
	var x := floorf((band.x + band.y - cs.x) / 2.0)
	var y := size.y - Utils.HUD_MARGIN - cs.y
	if bottom_left_ui != null and bottom_left_ui.visible:
		x = maxf(x, bottom_left_ui.get_global_rect().end.x + Utils.HUD_MARGIN)
	elif restore_button != null and restore_button.visible:
		x = maxf(x, restore_button.get_global_rect().end.x + Utils.HUD_MARGIN)
	var hud := _war_hud_rect()
	# Session UI-6: only a war HUD that reaches the controls' row moves them —
	# at 2.0 the war list is a chip at the top right, and the controls stay
	# at the slim bar's right instead of climbing onto the northern labels (F03).
	if hud.size.x > 0.0 and x + cs.x > hud.position.x - Utils.HUD_MARGIN \
			and hud.end.y > y - Utils.HUD_MARGIN:
		x = hud.end.x - cs.x
		y = hud.position.y - Utils.HUD_MARGIN - cs.y
	map_controls.position = Vector2(x, y)
	map_controls.size = cs
	_pw3_fit_map_key()   # row PW part 3: the key stands over the controls' row
	_fit_order_strip()   # CC-3: the selection's strip rides above the chips
	_push_map_label_avoid_rects.call_deferred()


func _war_hud_rect() -> Rect2:
	if war_status_panel == null or not war_status_panel.visible:
		return Rect2()
	var panel = war_status_panel.get("panel_container")
	return (panel as Control).get_global_rect() if panel is Control else Rect2()


func _push_map_label_avoid_rects() -> void:
	"""Tell the map which screen rects its labels must dodge.

	The label layer only ever knew about WORLD-space map furniture, so the
	nation and province names drew straight across the Imperial Command
	window — 'FRANCE', 'SPAIN' and 'PORTUGAL' over the terminal's own text.
	Pushed after every layout pass because the panel is resizable, and after
	visibility toggles because a hidden terminal must free the map again."""
	if map_area == null or not map_area.has_method("set_ui_avoid_rects"):
		return
	var rects: Array = []
	if bottom_left_ui != null and bottom_left_ui.visible:
		rects.append(bottom_left_ui.get_global_rect())
	# UXR-D3: the map controls too — no name draws under the chips.
	if map_controls != null and is_instance_valid(map_controls) and map_controls.visible:
		rects.append(map_controls.get_global_rect())
	# CC-3: and the selection's strip while it stands.
	if _order_strip != null and is_instance_valid(_order_strip) and _order_strip.visible:
		rects.append(_order_strip.get_global_rect())
	# Session UI-6: the selection card in its place, and the 32:9 right wing.
	if _selection_card != null and is_instance_valid(_selection_card) and _selection_card.visible:
		rects.append(_selection_card.get_global_rect())
	if _right_wing != null and is_instance_valid(_right_wing) and _right_wing.visible:
		rects.append(_right_wing.get_global_rect())
	# Session UI-6: the war list (its chip at 2.0) and the notice rail (its
	# bell) — the compact view's top-right corner was where the names met
	# them (F03: "the war chip and the map controls overlap the labels").
	var war := _war_hud_rect()
	if war.size.x > 0.0:
		rects.append(war)
	if notification_bar != null and notification_bar.has_method("rail_rect"):
		var rail: Rect2 = notification_bar.rail_rect()
		if rail.size.x > 0.0:
			rects.append(rail)
	# Row IC: the desk's card at the map's top-left corner.
	var desk_card := _ic_desk_card_rect()
	if desk_card.size.x > 0.0:
		rects.append(desk_card)
	# Row FUN, FUN-4: and the strip of what is coming beside it.
	if _coming_strip != null and is_instance_valid(_coming_strip) and _coming_strip.visible:
		rects.append(_coming_strip.get_global_rect())
	# Row FUN, FUN-5 (FUN5-18): the seas' plates stand clear of the top bar
	# too — the map runs under it (the map's names keep their own rule).
	if map_area.has_method("set_plate_extra_rects"):
		map_area.set_plate_extra_rects([Rect2(Vector2.ZERO,
			Vector2(size.x, TOP_BAR_RESERVED_PX + Utils.top_bar_growth()))])
	map_area.set_ui_avoid_rects(rects)

func _on_grip_gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			if event.double_click:
				_reset_terminal_size()
			else:
				_grip_dragging = true
				_grip_moved = false
				# UXR-2 review: the shared grip's rules — a press-and-release
				# within ResizeGrip.MOVE_THRESHOLD is a click, and the corner
				# keeps its offset from the cursor (no jump on grab). S12
				# part 2: the EVENT's own position, as the shared grip reads
				# it — never the OS cursor, which a pushed event (the action
				# probe's drag) does not move.
				_grip_press_at = event.global_position
				var rect: Rect2 = bottom_left_ui.get_global_rect()
				_grip_grab_offset = Vector2(rect.end.x, rect.position.y) - _grip_press_at
		else:
			if _grip_dragging:
				_grip_dragging = false
				# UXR-2: a click that does not move is not a resize — it used
				# to freeze the viewport-fraction default into a stored size.
				if _grip_moved:
					# UXR-1b: a dragged size is the player's — the viewport
					# fraction stops following the screen from here.
					_terminal_uses_default = false
					_reply_raised = false   # DDB-57: his size stands, not the raise
					UiSettings.set_terminal_size(_terminal_width, _terminal_height)
	elif event is InputEventMouseMotion and _grip_dragging:
		var mouse: Vector2 = event.global_position
		if not _grip_moved and mouse.distance_to(_grip_press_at) <= ResizeGrip.MOVE_THRESHOLD:
			return  # a click's jitter is not a resize
		_grip_moved = true
		_resize_terminal_from_mouse(mouse + _grip_grab_offset)

func _resize_terminal_from_mouse(mouse_pos: Vector2) -> void:
	# The panel's fixed corner is bottom-left; the grip drags the top-right one.
	var new_width = mouse_pos.x - _terminal_left()
	var bottom_y = size.y + TERMINAL_ANCHOR_BOTTOM
	var new_height = bottom_y - mouse_pos.y
	_apply_terminal_size(new_width, new_height)

func _reset_terminal_size() -> void:
	# UXR-1b: the reset is the viewport-fraction default, and the stored size
	# is CLEARED so the fraction follows the screen again.
	UiSettings.clear_terminal_size()
	_terminal_uses_default = true
	_reply_raised = false   # DDB-57: the reset is the default, not the raise
	var default_size := UiSettings.default_terminal_size(_hud_size_room())
	_apply_terminal_size(default_size.x, default_size.y)

func _on_root_resized() -> void:
	# Window / global-scale reflow: re-fit the UNCHANGED desired size to the new
	# viewport (display-only) and re-glue the grip. Must NOT go through
	# _apply_terminal_size, which would re-clamp the intent — unless the
	# intent IS the viewport fraction (nothing stored), which follows the
	# viewport by definition.
	if _terminal_uses_default:
		var default_size := UiSettings.default_terminal_size(_hud_size_room())
		_terminal_width = clampf(default_size.x, UiSettings.MIN_TERMINAL_WIDTH, UiSettings.MAX_TERMINAL_WIDTH)
		var default_h := clampf(default_size.y, UiSettings.MIN_TERMINAL_HEIGHT, UiSettings.MAX_TERMINAL_HEIGHT)
		if _reply_raised:
			_reply_restore_height = default_h   # DDB-57: the raise stands; it returns to the new default
		else:
			_terminal_height = default_h
	_relayout_terminal()
	# UXR-2 (October 12, 2026): the one live-refit road. Every clamped
	# surface fitted the viewport only when it OPENED, so a scale change
	# (Ctrl+=, the pause slider, the sizing card) or a window resize under an
	# open ledger or popup stranded it — its header could leave the screen.
	# Every OPEN surface re-fits here: the registered dialogs, the open
	# top-bar screen (its grip follows its corner), and the sizing card.
	if dialog_manager != null:
		dialog_manager.refit_visible()
	if top_bar != null and top_bar.has_method("refit_active_screen"):
		top_bar.refit_active_screen()
	if _scale_card != null and is_instance_valid(_scale_card) and _scale_card.visible:
		Utils.clamp_centered_panel(_scale_card)
	# UXR-D4: the map's view keeps to the room left of the Side Desk's dock.
	_fit_map_inset()


func _fit_map_inset() -> void:
	"""UXR-D4 (Pre-Deploy S12b): the strip a pinned screen's dock covers on
	the map's right — from the dock's left edge (where `Utils.hud_band` now
	ends) to the window's — or 0 with nothing pinned.

	Session UI-6 (November 13, 2026): and the HUD's two columns on a very wide
	screen (`Utils.hud_columns`) — the map's room is the gap between them, so
	the filled view covers the gap (the map's fill rule reads the left inset)."""
	if map_area == null or not map_area.has_method("set_right_inset"):
		return
	var inset := 0.0
	if Utils.dock_width() > 0.0 or Utils.hud_columns(size).y > 0.0:
		inset = maxf(size.x - Utils.hud_band(size).y, 0.0)
	map_area.set_right_inset(inset)
	if map_area.has_method("set_left_inset"):
		map_area.set_left_inset(maxf(Utils.hud_band(size).x - Utils.hud_band_full(size).x, 0.0))

func _apply_ui_scale(scale: float, persist: bool = true) -> void:
	"""Global interface scale via content_scale_factor (UI-2 / DEF-13 fold).
	The map SubViewport is recompensated to stay crisp."""
	var clamped = clampf(scale, UiSettings.MIN_UI_SCALE, UiSettings.MAX_UI_SCALE)
	var win = get_window()
	if win:
		win.content_scale_factor = clamped
	if map_area and map_area.has_method("refresh_viewport_scale"):
		map_area.refresh_viewport_scale()
	if persist:
		UiSettings.set_ui_scale(clamped)
	# Reflect the new percentage on the header Text Size control.
	_update_text_size_readout()
	# Logical viewport size just changed — re-glue the terminal + grip.
	call_deferred("_on_root_resized")

func _on_ui_scale_changed(scale: float, persist: bool = true) -> void:
	# Applied live for preview on every slider step; persisted only when the drag
	# ends (or immediately for a click / keyboard change) so a drag doesn't spam
	# the config file to disk each step.
	_apply_ui_scale(scale, persist)


# ── UXR-1b: the sizing card in the campaign, the scale keys, Reset layout ──

func _build_scale_card() -> void:
	_scale_card_layer = CanvasLayer.new()
	_scale_card_layer.name = "ScaleCardLayer"
	_scale_card_layer.layer = 125
	add_child(_scale_card_layer)
	_scale_card = ScaleCard.new()
	_scale_card.visible = false
	_scale_card_layer.add_child(_scale_card)
	_scale_card.scale_previewed.connect(func(v): _apply_ui_scale(v, false))
	_scale_card.accepted.connect(func(v): _apply_ui_scale(v, true))


func open_scale_card() -> void:
	"""Settings → INTERFACE → Preview with a sample… — the same card the
	menu raises on the first boot, over the war room."""
	if _scale_card == null:
		return
	if pause_menu and pause_menu.visible:
		pause_menu.close_menu()
	_scale_card.open(UiSettings.get_ui_scale(), UiSettings.derive_default_ui_scale())


func _on_dock_changed() -> void:
	"""UXR-D4: a screen was pinned or unpinned (or the docked one re-fitted
	to a new width) — `Utils.hud_band` now ends at the dock's edge, so every
	HUD surface re-measures it on the band's own road."""
	call_deferred("_refit_hud_band")


func _on_bar_height_changed() -> void:
	"""UXR-D1: the top bar's strip grew or shrank with Text size — the HUD
	under it (the command window's reserve, the tutor card, the region
	panel's dock, every clamped surface's band) refits to clear it."""
	_on_root_resized()
	if tutorial_overlay != null and tutorial_overlay.has_method("_on_viewport_changed"):
		tutorial_overlay.call("_on_viewport_changed")
	if region_panel != null and region_panel.visible and region_panel.has_method("_on_viewport_resized"):
		region_panel.call("_on_viewport_resized")


func _refit_hud_band() -> void:
	"""UXR-D3: Settings → HUD width (or Reset layout) — every HUD surface
	re-measures the band: the command window, the top bar's clusters and the
	rail slot, the war HUD, the region panel, the tutor card and the map
	controls (the open dialogs ride the live-refit road)."""
	_on_root_resized()
	if top_bar != null and top_bar.has_method("refit_hud_band"):
		top_bar.refit_hud_band()
	if war_status_panel != null and war_status_panel.visible and war_status_panel.has_method("_fit_panel_to_content"):
		war_status_panel.call("_fit_panel_to_content")
	if region_panel != null and region_panel.visible and region_panel.has_method("_on_viewport_resized"):
		region_panel.call("_on_viewport_resized")
	if tutorial_overlay != null and tutorial_overlay.has_method("_on_viewport_changed"):
		tutorial_overlay.call("_on_viewport_changed")
	_queue_fit_map_controls()


func _on_text_size_changed(_value: float, _persist: bool) -> void:
	"""UXR-D1: the settings panel re-themed the type sizes (the theme is
	global); every open surface refits on the one live-refit road once the
	controls have taken the new sizes."""
	call_deferred("_on_root_resized")


func _on_layout_reset() -> void:
	"""Settings → Reset layout: the panel reset the stored values; apply
	them here — the derived scale (with the map's compensation) and the
	command window's viewport-fraction footprint."""
	_apply_ui_scale(UiSettings.get_ui_scale(), false)
	# UXR-D1: the text back to 100 % (a no-op when the panel already did it).
	Utils.apply_text_size()
	_reset_terminal_size()
	# UXR-D3: the HUD back to Full.
	_refit_hud_band()
	# UXR-2: every gripped screen back to its authored size (the store is
	# already cleared; an OPEN screen re-fits at once).
	get_tree().call_group(ResizeGrip.GROUP, "reset_to_authored")
	# UXR-D4: a pinned screen's stored width is gone too — it re-docks at a
	# third of the band.
	if top_bar and top_bar.has_method("is_pinned") and top_bar.is_pinned():
		call_deferred("_refit_hud_band")


func _ctrl_scale_key(keycode: int) -> bool:
	"""Ctrl+= / Ctrl+− step the Interface Scale (the header's own + / −);
	Ctrl+0 returns to this screen's derived size. True when the key was ours."""
	match keycode:
		KEY_EQUAL, KEY_KP_ADD:
			_step_ui_scale(1)
			return true
		KEY_MINUS, KEY_KP_SUBTRACT:
			_step_ui_scale(-1)
			return true
		KEY_0, KEY_KP_0:
			UiSettings.set_ui_scale_auto()
			_apply_ui_scale(UiSettings.get_ui_scale(), false)
			return true
	return false

func _toggle_terminal():
	"""Toggle terminal panel visibility."""
	if _hud_hidden:
		_ui5_toggle_hud()   # UI-5 review: the hidden HUD comes back whole
		return
	if bottom_left_ui.visible:
		_minimize_terminal()
	else:
		_restore_terminal()

func _is_end_turn_phrasing(command: String) -> bool:
	"""Every phrasing the backend parser accepts as `end_turn`.

	Aug 30, 2026 review. The lapse-confirmation gate matched the literal
	string "end turn" while `llm_client` reads the action from a SUBSTRING
	test over three keywords — so "next turn" and "end turn now" advanced
	the turn without ever meeting the warning that unanswered envoys were
	about to lapse. A client-side gate on a server-side vocabulary has to
	speak that vocabulary; this mirrors `llm_client.py`s own arm.

	FA-6 / FA-N22, Sept 2, 2026. The vocabulary is unchanged; what changed
	is that it must be the WHOLE command. A substring gate intercepted every
	sentence that merely mentioned one of the three words and sent "end
	turn" instead — measured against the backend with a mock parser,
	"Davout, fortify until next turn" FORTIFIES on the server and ended the
	turn in the shipped client, and so did "Davout, defend Ulm until next
	turn", "Murat, wait until next turn" and "Ney, hold Bavaria until the
	end turn". The two gates had to change together: narrowing either one
	alone leaves the other classifying."""
	var c := command.to_lower().strip_edges()
	while c.length() > 0 and ".!? 	".find(c[c.length() - 1]) != -1:
		c = c.substr(0, c.length() - 1)
	c = c.strip_edges()
	# FA-R4, Sept 5 2026. The desk may be ADDRESSED. `Berthier, status` and
	# `Berthier, help` had worked since slice 7 while `Berthier, end turn`
	# shrugged, and this gate is why the backend was not widened alone: it
	# mirrors the backend vocabulary word for word, so a server that ended
	# the turn on an addressed form while this gate said no would advance
	# behind the unanswered-envoys confirm — the UX23 soft-lock class.
	# Mirrors `clause_guards.strip_desk_address`: at most ONE address, so a
	# second name after the desk still owns the order, and `Berthier, Sire,
	# end turn` is not an end turn.
	#
	# The helper is defined further down, deliberately: FOUR Python-side pins
	# re-derive this gate by reading the source between this function's own
	# header and the header of the next one, and HARVEST the equality
	# comparisons below. Do not quote either header verbatim in this comment:
	# an earlier draft did, and it truncated the harvested body to nothing.
	#
	# FA-N34 (slice 15) removed the other reason this warning used to carry.
	# A pin here once asserted the body contained no order verbs, so a comment
	# naming one turned it red — production prose bent around a test that
	# could not fail for the right reason. It is deleted; the behaviour is
	# pinned by evaluation instead, and this comment may now say `attack`.
	c = _strip_desk_address(c)
	# SF-CMD-1 W3 (Oct 3, 2026): the vocabulary widens with the backend's
	# END_TURN_PHRASINGS, word for word, and one leading filler word is
	# stripped as `is_bare_end_turn` strips it (a trailing word is not).
	for filler in ["just", "now", "then", "so", "and", "please", "ok", "okay", "right"]:
		if c.begins_with(filler + " "):
			c = c.substr(filler.length()).strip_edges()
			while c.begins_with(","):
				c = c.substr(1).strip_edges()
			break
	return c == "end turn" or c == "end_turn" or c == "next turn" or c == "end the turn" or c == "end my turn" or c == "end this turn" or c == "finish the turn" or c == "pass the turn" or c == "end of turn"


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


var _take_warned := false       # row PW: the End Turn gate's "he can take it" latch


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

func _strip_desk_address(text: String) -> String:
	"""Remove ONE leading address to the desk.

	Mirrors the backend single source, clause_guards.DESK_ADDRESS_RE, which
	matches an optional-whitespace "berthier" or "sire" followed by a comma
	or a colon. Whitespace before the separator is allowed because the
	backend allows it. NOTE: do not write the backend regex out here — a
	backslash-s in a GDScript string is an invalid escape and fails the
	parse harness with reload_error_43. (It did.)

	Defined below the end-turn pair on purpose: six Python-side pins read
	the gate's body as the source between its header and the next
	function header, so a helper written between them is read as part of
	it."""
	var c := text.strip_edges()
	for addr in ["berthier", "sire"]:
		if not c.begins_with(addr):
			continue
		var rest := c.substr(addr.length()).strip_edges()
		if rest.begins_with(",") or rest.begins_with(":"):
			return rest.substr(1).strip_edges()
	return c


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

func _treasury_goes_negative() -> bool:
	"""DDB-13: the treasury after next turn's projected net is below zero."""
	return _has_gold_projected_net and gold + gold_projected_net < 0


func _army_warning_stands() -> bool:
	"""S14E-7: the backend's army line is up and has not yet stopped this gate.
	S14E-X31: so is its second clause (a corps in peril) — ONE latch for both."""
	if end_turn_army_warning != "" and not _army_warned:
		return true
	return end_turn_peril_warning != "" and not _army_warned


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
			str(row.get("label", "Take it")) + " — " + str(row.get("name", "")), Utils.COLOR_GOLD, "233043"))
	# a warning is not a dead end: a chip opens each day's table (the notice's road)
	for row in day_rows:
		var enemy_key := str(row.get("enemy", ""))
		if enemy_key != "":
			add_output("   " + Utils.bb_button_chip("dayopen:" + enemy_key, "Give your orders — " + str(row.get("field_shown", "")),
				Utils.COLOR_GOLD, "233043"))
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

func _redirect_diplomatic_command(command: String) -> bool:
	"""G1: true when the typed sentence is a diplomatic order — Berthier
	points at the Cabinet (or the war table for request terms), NOTHING
	is sent and nothing is spent. False = fail-open: the backend sees the
	sentence exactly as it always did.

	Deliberately NOT claimed, each recorded in the spec's family table:
	marshal reward verbs (rente / endow / commission — the reward economy
	is not diplomacy), read-only advisories and questions, dialogue
	answers (not sentence-shaped) and the underscore redemption tokens —
	nothing else: since PC-X42 … X45 every diplomatic verb has its Cabinet
	row, so none keeps a typed-only road."""
	var lower := command.to_lower().strip_edges()
	if lower.is_empty():
		return false

	# The redemption tokens are ANSWERS, not sentences (§2 G1-9). Scoped
	# to a single bare token: the first cut bailed on an underscore
	# ANYWHERE, which the review round showed was a wildcard — "declare
	# war on Prussia_" walked through the door untouched.
	if (not (" " in lower)) and "_" in lower:
		return false

	# Counsel is not an order.
	if _is_advisory_question(lower):
		return false

	# PC-X45: the priced bid no longer passes — its sum is chosen on the
	# Cabinet row (DDB-10 let it through while the chip could bid only 100g).

	for keyword in DIPLO_WAR_ROOM_KEYWORDS:
		if keyword in lower:
			# Row FUN, FUN-5 (FUN5-44): the button's own face — row PW renamed
			# "Request Terms" to "Ask what they want" and left this line behind.
			add_output("[color=#" + Utils.COLOR_GOLD + "]Berthier: Terms are asked across the table, Sire — open the war banner and press [b]Ask what they want[/b].[/color]")
			command_input.grab_focus()
			return true

	if not _matches_cabinet_family(lower):
		return false

	add_output("[color=#" + Utils.COLOR_GOLD + "]Berthier: Matters of state are conducted at the table, Sire — not by dispatch. Take your seat in the Cabinet and the courts of Europe will answer.[/color]")
	# DDB-10: the refusal names the control the player wanted.
	var control := _cabinet_control_for(lower)
	if control != "":
		add_output("[color=#" + Utils.COLOR_GOLD + "]   In the Cabinet: " + control + ".[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]   [url=cabinet:open]⚜ Take your seat at the table (F1)[/url][/color]")
	AudioManager.play("click")
	command_input.grab_focus()
	return true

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


func _cabinet_control_for(lower: String) -> String:
	"""DDB-10: "F1 → <court> → <row>" for the first verb the sentence names,
	the court when it names one; "" when no row is recognised."""
	for pair in DIPLO_CABINET_TOP_ROWS:
		if str(pair[0]) in lower and not ("recognition" in lower or "recognise" in lower or "recognize" in lower):
			return "F1 → " + str(pair[1])
	var row := ""
	for pair in DIPLO_CABINET_CONTROLS:
		if str(pair[0]) in lower:
			row = str(pair[1])
			break
	if row == "":
		return ""
	var court := ""
	for tag in Utils.NATION_COLORS.keys():
		var shown := Utils.display_nation_name(str(tag))
		if shown.to_lower() in lower or str(tag).to_lower() in lower:
			court = shown
			break
	if court == "":
		return "F1 → the court → " + row
	return "F1 → " + court + " → " + row


func _is_advisory_question(lower: String) -> bool:
	"""Questions and counsel stay spoken — Talleyrand answers them."""
	if lower.ends_with("?"):
		return true
	var body := lower
	var comma := body.find(",")
	if comma >= 0 and comma <= 24 and "talleyrand" in body.substr(0, comma):
		body = body.substr(comma + 1).strip_edges()
	var words := body.split(" ", false)
	if words.size() == 0:
		return false
	var first := str(words[0])
	if first in DIPLO_ADVISORY_STARTS:
		return true
	# CRT-3: the parser's subject rule, mirrored — a modal lead with a
	# first-person subject asks ("should we declare war on Prussia"); the
	# copular / perfect leads ask whatever follows ("is it wise to …").
	if first in DIPLO_NEVER_IMPERATIVE_STARTS:
		return true
	if first in DIPLO_MODAL_QUESTION_STARTS and words.size() > 1 \
			and str(words[1]) in DIPLO_FIRST_PERSON_SUBJECTS:
		return true
	return false

func _matches_cabinet_family(lower: String) -> bool:
	for keyword in DIPLO_FAMILY_KEYWORDS:
		if keyword in lower:
			return true
	# The courting mission, on the parser's own word-with-exception rule.
	if _contains_word(lower, DIPLO_COURT_WORD) \
			and not (DIPLO_COURT_EXCEPTION in lower):
		return true
	# The autonomy change stated by LEVEL rather than by the word.
	for verb in DIPLO_AUTONOMY_VERBS:
		if not _contains_word(lower, verb):
			continue
		for level in DIPLO_AUTONOMY_LEVELS:
			if _contains_word(lower, level):
				return true
	for prefix in DIPLO_NATION_GATED_PREFIXES:
		var at := lower.find(prefix)
		if at >= 0 and _names_a_nation(lower.substr(at + prefix.length())):
			return true
	if _mentions_a_nation(lower):
		for keyword in DIPLO_NATION_ANYWHERE_KEYWORDS:
			if keyword in lower:
				return true
		# VS-3 cede: "cede Tyrol to Bavaria" / "grant Tyrol to Bavaria",
		# gated on the court after "to" exactly as the parser gates it.
		if ("cede " in lower or "grant " in lower) and _names_court_after_to(lower):
			return true
		# PC-R7 (ii) part 3 (Chaumont): the bond — "bind Bavaria to the war
		# against Austria", on the parser's own gate (the word `bind` with the
		# war or the separate peace, a court named).
		if _contains_word(lower, "bind") and (_contains_word(lower, "war") or "separate peace" in lower):
			return true
	if _is_diplomat_addressed(lower):
		for word in DIPLO_ADDRESS_EXEMPT_WORDS:
			if word in lower:
				return false
		return true
	return false

func _is_diplomat_addressed(lower: String) -> bool:
	"""True when the sentence names the foreign minister ANYWHERE — the
	parser's own gate (`any(name in command_lower for name in
	_diplomat_names)`), mirrored.

	The first cut scoped this to the text before an early comma, and the
	review round measured what that cost: *"send the envoy to Bavaria"*,
	*"instruct the ambassador to seek an armistice with Austria"*,
	*"our minister will offer a truce to Prussia"* and *"tell Talleyrand
	to demand Silesia from Prussia"* all parse as proposals at 0.95 and
	SENT, because none of them opens with a comma address. Matching on a
	WORD rather than a substring is what makes the wider rule safe —
	"administer" is not the minister."""
	for name in DIPLO_ADDRESS_NAMES:
		if _contains_word(lower, name):
			return true
	return false

func _contains_word(text: String, word: String) -> bool:
	"""Substring search with word boundaries — the `\\bword\\b` the parser
	gets from `re`, which GDScript's `in` does not give. Boundaries are
	anything that is not a letter or a digit, so possessives, commas and
	full stops all bound a word ("court Bavaria's favour" contains the
	word "court"; "courtier" and "administer" do not contain theirs)."""
	var from_index := 0
	while true:
		var at := text.find(word, from_index)
		if at < 0:
			return false
		var before_ok := at == 0 or not _is_word_char(text[at - 1])
		var after := at + word.length()
		var after_ok := after >= text.length() or not _is_word_char(text[after])
		if before_ok and after_ok:
			return true
		from_index = at + 1
	return false

func _is_word_char(character: String) -> bool:
	return character.length() == 1 and (
		(character >= "a" and character <= "z")
		or (character >= "A" and character <= "Z")
		or (character >= "0" and character <= "9"))

func _nation_forms() -> Array:
	"""Every known court as tag + display-name lowercase forms, built once."""
	if _diplo_nation_forms.is_empty():
		for tag in Utils.NATION_COLORS.keys():
			var tag_lower := str(tag).to_lower()
			if not (tag_lower in _diplo_nation_forms):
				_diplo_nation_forms.append(tag_lower)
			var display := Utils.display_nation_name(tag).to_lower()
			if not (display in _diplo_nation_forms):
				_diplo_nation_forms.append(display)
	return _diplo_nation_forms

func _names_a_nation(text: String) -> bool:
	"""True when the remainder of a nation-gated prefix NAMES a court.
	An unknown remainder fails open — a runtime-carved client's typed
	release reaches the backend as before (recorded residual)."""
	var t := text.strip_edges()
	if t.begins_with("the "):
		t = t.substr(4)
	if t.is_empty():
		return false
	for form in _nation_forms():
		if t == form or t.begins_with(str(form) + " ") or t.begins_with(str(form) + ","):
			return true
	return false

func _mentions_a_nation(lower: String) -> bool:
	for form in _nation_forms():
		if str(form) in lower:
			return true
	return false

func _names_court_after_to(lower: String) -> bool:
	for form in _nation_forms():
		if (" to " + str(form)) in lower:
			return true
	return false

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

# ── Row FUN, Session FUN-B2: the order of battle and the hand ────────────────
# A key battle the player orders WAITS for him: the game answers the order with
# its card (`battle_hand`) and nothing has happened yet. The battle window opens
# on the field with the card under it; every press there goes to the game
# (`POST /battle_hand`) and comes back as the card again, a stop, or — after his
# last word — the battle itself, which plays on in the open window. What that
# last reply tells (the report, the goal, a province to plunder or secure) is
# told when the window closes, as every battle's is.

const BATTLE_UNREACHED_HINT := "Press again, or press Esc to put the battle away."


func _response_has_battle_hand_route(response: Dictionary) -> bool:
	# (FUNB2-36: a card with no record of its field is no card — it raised no
	# window and left the command line shut; such a reply is an ordinary one)
	var block = response.get("battle_hand")
	return block is Dictionary and (block as Dictionary).get("record") is Dictionary \
			and battle_diorama != null and battle_diorama.has_method("show_hand")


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


func _close_battle_hand() -> void:
	"""Put the waiting battle's window away without the dismissal's own chain."""
	if battle_diorama == null:
		return
	battle_diorama.end_hand()
	if battle_diorama.visible:
		_day_parking = true
		battle_diorama._on_close_pressed()
		_day_parking = false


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

func _route_objection_response(response: Dictionary):
	if DEBUG_VERBOSE:
		print("5. OBJECTION DETECTED - About to show dialog")
	_show_objection_dialog(response)

func _response_has_glorious_charge_route(response: Dictionary) -> bool:
	return response.has("pending_glorious_charge") and response.pending_glorious_charge

func _route_glorious_charge_response(response: Dictionary):
	if DEBUG_VERBOSE:
		print("GLORIOUS CHARGE CONDITION MET")
	_show_glorious_charge_dialog(response)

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

func _route_capture_choice_response(response: Dictionary):
	_show_capture_choice_dialog(response)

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


func _last_game_state_for_ending() -> Dictionary:
	if _last_command_response is Dictionary:
		var gs = _last_command_response.get("game_state")
		if gs is Dictionary:
			return gs
	return {}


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


func _on_campaign_end_main_menu_requested() -> void:
	_on_pause_main_menu_requested()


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


func _the_battle_is_closed() -> void:
	"""Wait for the player to close the battle window (an old day's table being
	parked for a word is no close)."""
	while battle_diorama != null:
		await battle_diorama.dismissed
		if not _day_parking and not battle_diorama.visible:
			return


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


func _day_label(chip: Dictionary) -> String:
	"""A word that costs nothing shows no price."""
	var price := int(chip.get("price", 0))
	var label := str(chip.get("label", ""))
	return label if price <= 0 else "%s · %d" % [label, price]


func _day_chip_command(chip: Dictionary, enemy: String) -> String:
	var word := str(chip.get("word", ""))
	return ("@word:%s:%s" % [word, enemy]) if word != "" else str(chip.get("command", ""))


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


const DAY_SHOWS_ITS_LATEST_CLASH := true   # BA5-D2: one constant reverses it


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


func _release_the_day_panel() -> void:
	"""The panel latched on its press and main refused the word: let the chips go."""
	if battle_diorama != null and battle_diorama.visible and battle_diorama._acts != null:
		battle_diorama._acts.release_the_day()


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
				row += Utils.bb_button_chip("day:" + command, label, Utils.COLOR_GOLD, "233043") + " "
			else:
				row += Utils.bb_chip_disabled(label, "", str(chip.get("why", ""))) + " "
		add_output(row)
	add_output("")


func _open_battle_day(enemy: String) -> void:
	"""The notice's button: the day's table. GET /battle_day, then his last
	clash's tableau (not yet shown) if the server holds one, else the last
	tableau the client holds for this day, else the compact presentation."""
	if api_client == null or _is_modal_dialog_open():
		return
	api_client.get_battle_day(func(response): _on_battle_day_fetched(enemy, response))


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


func _the_same_battle(a: Dictionary, b: Dictionary) -> bool:
	"""Two tableau payloads of one battle: the same object, or the same name,
	turn and province."""
	if is_same(a, b):
		return true
	for key in ["battle_name", "turn", "region"]:
		if str(a.get(key, "")) == "" or str(a.get(key, "")) != str(b.get(key, "")):
			return false
	return true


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


var _pinned_refresh_queued := false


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


func _show_pending_deferred_dialogue() -> bool:
	"""Raise a stashed hard stop through the ordinary dialogue route. True when
	a route took it — the popup's own handler then re-enables input."""
	if pending_deferred_dialogue == null:
		return false
	var dialogue = pending_deferred_dialogue
	pending_deferred_dialogue = null
	var synthetic = {"success": true, "diplomatic_dialogue": dialogue}
	return _route_response_ui(synthetic, _post_hud_response_routes)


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

func _route_incoming_settlement_offer_response(response: Dictionary):
	var dialogue = response.get("incoming_settlement_offer", {})
	if typeof(dialogue) != TYPE_DICTIONARY or dialogue.is_empty():
		dialogue = response.get("diplomatic_dialogue", {})
	if proposal_confirm_popup != null and dialogue is Dictionary and dialogue.size() > 0:
		set_input_enabled(false)
		proposal_confirm_popup.show_dialogue(dialogue)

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

func _response_has_clarification_route(response: Dictionary) -> bool:
	return response.has("state") and response.state == "awaiting_clarification"

func _route_clarification_response(response: Dictionary):
	_show_clarification_popup(response)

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

func _route_interrupt_response(response: Dictionary):
	_show_interrupt_popup(response.pending_interrupt)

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

func _route_redemption_response(response: Dictionary):
	if response.success:
		_display_result(response)
	_show_redemption_dialog(response.redemption_event)

func _pw_shut_the_stack_list() -> void:
	"""The review (PW-R25): the "Which corps?" list answers the board it was
	opened on — an answer from the server (a turn ended by its key, an order
	typed) or another campaign shuts it."""
	if _stack_picker != null and is_instance_valid(_stack_picker) and _stack_picker.is_open():
		_stack_picker.close_list()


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

func _stringify_list(values) -> PackedStringArray:
	var result = PackedStringArray()
	if values is Array:
		for value in values:
			result.append(str(value))
	return result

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
		add_output(indent + "  " + Utils.bb_button_chip("do:" + str(rescue.get("command", "")), str(rescue.get("label", "")), Utils.COLOR_GOLD, "233043") + "  [color=#" + Utils.COLOR_INFO + "]" + str(rescue.get("note", "")) + "[/color]")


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
	var sink_suffix := "" if law_sink == "" else "[color=#" + Utils.COLOR_INFO + "] — " + law_sink + " (the Laws tab: T, then 8) [/color]" + Utils.bb_button_chip("ledger:7", "Open the Laws", Utils.COLOR_COMMAND, "233043")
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

func _show_action_cost(action_info: Dictionary):
	"""Show action point usage."""
	var cost = int(action_info.get("cost", 0))
	var remaining = int(action_info.get("remaining", actions_remaining))
	
	if cost > 0:
		# Row FUN, FUN-5 (FUN5-25): words, not "[3/4 actions remaining]".
		add_output("[color=#" + Utils.COLOR_INFO + "]   " + str(int(remaining)) + " of " + str(int(max_actions)) + " actions left this turn[/color]")

func _update_status(action_summary: Dictionary):
	"""Update header status displays.

	Backend sends action_summary with: actions_remaining, max_actions,
	admin_actions_remaining, max_admin_actions, turn, max_turns.
	All values are int() wrapped by world_state.py get_action_summary().
	"""
	if action_summary.has("actions_remaining"):
		actions_remaining = int(action_summary.actions_remaining)

	if action_summary.has("max_actions"):
		max_actions = int(action_summary.max_actions)

	if action_summary.has("admin_actions_remaining"):
		admin_actions_remaining = int(action_summary.admin_actions_remaining)

	if action_summary.has("max_admin_actions"):
		max_admin_actions = int(action_summary.max_admin_actions)

	if action_summary.has("turn"):
		current_turn = int(action_summary.turn)

	if action_summary.has("max_turns"):
		max_turns = int(action_summary.max_turns)

	# Update displays - force integer conversion in strings
	# EC-6a: max_turns == 0 is the backend's open-ended-sandbox sentinel
	# (Europe campaign) — show the bare turn number, never "N/0" or a
	# stale "61/60" countdown. Legacy worlds keep the N/limit clock.
	if int(max_turns) <= 0:
		turn_value.text = str(int(current_turn))
	else:
		turn_value.text = str(int(current_turn)) + "/" + str(int(max_turns))

	# Color actions based on remaining
	if actions_remaining <= 1:
		actions_value.add_theme_color_override("font_color", Color(0.8, 0.4, 0.4))  # Red when low
	elif actions_remaining <= 2:
		actions_value.add_theme_color_override("font_color", Color(0.9, 0.7, 0.3))  # Yellow when medium
	else:
		actions_value.add_theme_color_override("font_color", Color(0.4, 0.8, 0.4))  # Green when good

	actions_value.text = str(int(actions_remaining)) + "/" + str(int(max_actions))

	# Admin AP display
	if admin_actions_remaining == 0:
		admin_value.add_theme_color_override("font_color", Color(Utils.COLOR_INFO))  # spent: the floor step (S12)
	else:
		admin_value.add_theme_color_override("font_color", Color(0.6, 0.7, 0.9))  # Blue when available
	admin_value.text = str(int(admin_actions_remaining)) + "/" + str(int(max_admin_actions))
	_note_the_end_of_the_day()

	# Update top bar turn counter (HC-0: dated when the campaign carries
	# a calendar anchor; "" keeps the plain "Turn N").
	if top_bar:
		top_bar.update_turn(current_turn, str(action_summary.get("calendar_label", "")))
	AudioManager.set_calendar_label(str(action_summary.get("calendar_label", "")))   # Session UI-5: the season's ambience
	_ui5_calendar_label = str(action_summary.get("calendar_label", ""))
	# Session UI-6: the figures' hovers, and the slim bar's "T1 · 4/4 · 2/2".
	_ui6_refresh_status_tips()
	_ui6_refresh_bar()


func _note_the_end_of_the_day() -> void:
	"""Chunk 9's client half, as DDB-R4 (Pre-Deploy S13b part 3) leaves it: no
	order ends the turn by itself on either pool, so nothing warns before the
	last action — the receipt of the order that empties the day says so
	("the last order of the day"), and a spent day turns the End Turn button
	gold: it is the next thing to press, and its own gate (envoys, last
	stands) guards every end of a turn."""
	if end_turn_button == null:
		return
	var spent := int(actions_remaining) <= 0 and int(admin_actions_remaining) <= 0
	end_turn_button.text = DAY_SPENT_BUTTON_TEXT if spent else END_TURN_BUTTON_TEXT
	# Session UI (November 11, 2026): the cue is VISIBLE now. It used to add a
	# gold font colour to a button whose words were already that gold, so a
	# spent day changed nothing but the "▸". The button takes the theme's
	# primary step instead — the gilt fill, navy words — and gives it back the
	# moment an action returns. No font-colour override in either state: an
	# override would beat the step's own words (gold on gilt).
	end_turn_button.remove_theme_color_override("font_color")
	# Session UI-2: End Turn wears its own step every day (a double gilt rim —
	# the research's "End Turn always distinct"), the gilt primary when spent.
	var step: StringName = &"PrimaryCaptionButton" if spent else &"EndTurnButton"
	if end_turn_button.theme_type_variation != step:
		end_turn_button.theme_type_variation = step


func _update_diplomatic_top_bar(response: Dictionary):
	"""Update diplomatic fields in top bar from /test or /command response."""
	if not top_bar:
		return
	if not top_bar.has_method("update_diplomatic_fields"):
		return
	var diplo_data = {}
	# Check game_state first (command responses), then top-level (connection test)
	if response.has("diplomatic_points"):
		diplo_data["diplomatic_points"] = response.get("diplomatic_points", 0)
		diplo_data["max_diplomatic_points"] = response.get("max_diplomatic_points", 3)
		diplo_data["threat_level"] = response.get("threat_level", 0)
		diplo_data["coalition_brewing"] = response.get("coalition_brewing", false)
		diplo_data["talleyrand_mission_summary"] = response.get("talleyrand_mission_summary", "Idle")
		diplo_data["pending_envoy_count"] = response.get("pending_envoy_count", 0)
		# S14E-18: the Cabinet's letter lock, on the button's tooltip.
		# S14G-6: and on its face, naming whose letter shuts it (the backend's
		# `cabinet_locked_by`, read before the lock is applied) - and on the
		# Envoys badge's tooltip, from the same three fields.
		var locked_by = response.get("cabinet_locked_by", [])
		_cabinet_locked_by = locked_by.duplicate() if locked_by is Array else []
		_set_cabinet_locked(bool(response.get("cabinet_locked", false)), int(response.get("cabinet_locked_until", 0)))
		diplo_data["cabinet_locked"] = bool(response.get("cabinet_locked", false))
		diplo_data["cabinet_locked_by"] = _cabinet_locked_by
		diplo_data["cabinet_locked_until"] = int(response.get("cabinet_locked_until", 0))
		# Aug 30, 2026 VISUAL PASS — and this line is the pass earning its
		# keep. `diplo_data` is hand-copied key by key out of the response,
		# and the first cut of the lapse-count fix read
		# `diplo_data["pending_lapsing_count"]` without ever copying it in:
		# the gate saw 0 forever, so ending a turn with three envoys waiting
		# asked nothing at all. Exactly the producer-to-renderer join this
		# review round exists to close, introduced by the review round.
		# Caught on screen, not by a test — the tests pinned the backend
		# field and the client's READ, and neither could see the gap between.
		diplo_data["pending_lapsing_count"] = response.get(
			"pending_lapsing_count", 0)
		# Row FUN, FUN-4: the FREE letters among them (open borders, a pact, a
		# gift, an alliance — leaving one costs nothing): the warning leaves
		# them out; they wait in the Envoys list.
		diplo_data["pending_free_letter_count"] = response.get(
			"pending_free_letter_count", 0)
		# IQ-7 review R8(d): the same join, for the priced petitions.
		diplo_data["pending_lapsing_petitions"] = response.get(
			"pending_lapsing_petitions", [])
		# S14C-X26: the same join, for the moment letters.
		diplo_data["pending_lapsing_moments"] = response.get(
			"pending_lapsing_moments", [])
		# FA-16 review round: the same join, for the marshal's question.
		diplo_data["pending_marshal_decisions"] = response.get(
			"pending_marshal_decisions", [])
		# AU-1 (docs/AUTHORITY_CURRENCY_SPEC.md §5.6): the same join, for the
		# Authority chip — the one key `authority` of every base response.
		diplo_data["authority"] = response.get("authority", {})
	if not diplo_data.is_empty():
		_set_pending_envoy_count(int(diplo_data.get("pending_envoy_count", 0)))
		_current_lapsing_count = int(diplo_data.get("pending_lapsing_count", 0))
		# Row FUN, FUN-4: a free letter lapses at no cost — the End Turn
		# warning counts only the letters whose lapse has a price.
		_current_lapsing_count = maxi(0, _current_lapsing_count
				- int(diplo_data.get("pending_free_letter_count", 0)))
		var lapsing_petitions = diplo_data.get("pending_lapsing_petitions", [])
		_current_lapsing_petitions = lapsing_petitions if lapsing_petitions is Array else []
		var lapsing_moments = diplo_data.get("pending_lapsing_moments", [])
		_current_lapsing_moments = lapsing_moments if lapsing_moments is Array else []
		_set_pending_decisions(diplo_data.get("pending_marshal_decisions", []))
		top_bar.update_diplomatic_fields(diplo_data)
	# PC15-10 B1: the antechamber's badge rides every envelope.
	if response.has("marshal_audience") and top_bar.has_method("update_audience_badge"):
		top_bar.update_audience_badge(response.get("marshal_audience"))


func _set_pending_envoy_count(count: int):
	"""Sync cached envoy count and clear stale end-turn confirmation when needed."""
	var new_count = int(count)
	if new_count != _current_envoy_count or new_count <= 0:
		_awaiting_end_turn_confirmation = false
		_set_open_envoys_prompt_visible(false)
	_current_envoy_count = new_count


func _set_cabinet_locked(locked: bool, until: int = 0) -> void:
	"""S14E-18 (S14f part 2): the Cabinet button says it is shut BEFORE it is
	clicked. The backend's one flag (`cabinet_locked`, the offers arm of the
	wizard's `dialogue_pending`) rides every gameplay response; while a letter
	stands unanswered the button's tooltip carries the rule in the sentence the
	"Not Now" echo and the wizard's notice use. The authored tooltip comes back
	when the lock lifts.

	S14E-X92: `until` is the backend's `cabinet_locked_until` -- the answer-by
	turn of a standing call to arms (0 = the lock lifts when the turn ends), so
	the sentence is exact on the first turn of a two-turn call."""
	if diplomacy_button == null:
		return
	if _cabinet_tooltip_default == "":
		_cabinet_tooltip_default = diplomacy_button.tooltip_text
	if _cabinet_face_default_text == "":
		_cabinet_face_default_text = diplomacy_button.text
		_cabinet_face_default_color = diplomacy_button.get_theme_color("font_color")
	_cabinet_locked = locked
	# S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): the lock on the
	# button's FACE, not only its tooltip - "The Cabinet — shut" in amber while
	# a letter that locks stands (a great court's, an ultimatum, a war
	# decision: S14G-D3) - and the tooltip names the court(s)
	# (`_cabinet_locked_by`, the backend's `cabinet_locked_by`). The authored
	# face comes back when the lock lifts. (`_cabinet_locked`, written above,
	# is what the face reads - it used to have no reader.)
	if _cabinet_locked:
		diplomacy_button.text = CABINET_SHUT_FACE
		diplomacy_button.add_theme_color_override("font_color", Utils.UI_WARNING)
		diplomacy_button.tooltip_text = "The Cabinet (F1) — " + Utils.cabinet_shut_lead(_cabinet_locked_by) + Utils.cabinet_shut_line(until)
	else:
		_cabinet_locked_by = []
		diplomacy_button.text = _cabinet_face_default_text
		diplomacy_button.add_theme_color_override("font_color", _cabinet_face_default_color)
		diplomacy_button.tooltip_text = _cabinet_tooltip_default
	_ui6_dress_cabinet()   # Session UI-6 (N7): folded, "⚖ Cabinet" (its shut face shortened too)


func _set_pending_decisions(names) -> void:
	"""Cache the cornered marshals whose last stand is unanswered, clearing a
	stale end-turn confirmation when the set changes (the envoy count's twin)."""
	var new_names: Array = []
	if names is Array:
		new_names = names.duplicate()
	if new_names != _current_decision_names:
		_awaiting_end_turn_confirmation = false
		_set_open_envoys_prompt_visible(false)
	_current_decision_names = new_names


func _set_open_envoys_prompt_visible(is_visible: bool):
	open_envoys_button.visible = is_visible and _current_envoy_count > 0
	if open_envoys_button.visible:
		open_envoys_button.text = "Open Envoys (%d)" % _current_envoy_count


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


func _signed_number(value: int) -> String:
	return ("+" if value >= 0 else "−") + _format_number(absi(value))


func _update_gold_display():
	"""Update treasury display with formatting. DDB-13: the projected net
	rides beside it — "432 (−486 next turn)"."""
	if _has_gold_projected_net:
		gold_value.text = "%s (%s next turn)" % [_format_number(gold), _signed_number(gold_projected_net)]
	else:
		gold_value.text = _format_number(gold)
	# Session UI-2: the top bar carries the chest too (its resource group).
	if top_bar != null and top_bar.has_method("update_treasury"):
		top_bar.update_treasury(int(gold), int(gold_projected_net), _has_gold_projected_net)

func _apply_manpower(pools: Dictionary):
	"""Extract manpower values from a dict and update display."""
	if pools.has("infantry"):
		infantry_pool = int(pools.infantry)
	if pools.has("cavalry"):
		cavalry_pool = int(pools.cavalry)
	if pools.has("artillery"):
		artillery_pool = int(pools.artillery)
	_update_manpower_display()

func _update_manpower_display():
	"""Update manpower pool display with formatting. Session UI-6: folded,
	each levy reads in thousands ("80k") beside its glyph — the whole figure
	is the hover; On the page the whole number prints as authored."""
	inf_value.text = _levy_text(infantry_pool)
	cav_value.text = _levy_text(cavalry_pool)
	art_value.text = _levy_text(artillery_pool)
	_ui6_refresh_status_tips()
	# Color shift when pools are low
	if cavalry_pool < 5000:
		cav_value.add_theme_color_override("font_color", Color(0.9, 0.3, 0.3))
	elif cavalry_pool < 10000:
		cav_value.add_theme_color_override("font_color", Color(0.9, 0.6, 0.4))
	else:
		cav_value.add_theme_color_override("font_color", Color(0.85, 0.75, 0.55))
	if infantry_pool < 20000:
		inf_value.add_theme_color_override("font_color", Color(0.9, 0.3, 0.3))
	elif infantry_pool < 40000:
		inf_value.add_theme_color_override("font_color", Color(0.9, 0.6, 0.4))
	else:
		inf_value.add_theme_color_override("font_color", Color(0.6, 0.8, 0.6))
	if artillery_pool < 3000:
		art_value.add_theme_color_override("font_color", Color(0.9, 0.3, 0.3))
	elif artillery_pool < 8000:
		art_value.add_theme_color_override("font_color", Color(0.9, 0.6, 0.4))
	else:
		art_value.add_theme_color_override("font_color", Color(0.75, 0.7, 0.85))

func _format_number(num) -> String:
	"""Format number with comma separators (delegates to the Utils single
	source — the old local loop counted the '-' sign as a digit and rendered
	a deficit treasury as \"-,500\")."""
	return Utils.format_number(int(num))

func _add_separator():
	"""Add a visual separator line."""
	add_output("[color=#" + Utils.COLOR_INFO + "]─────────────────────────────────────[/color]")

func add_output(text: String):
	"""Add text to output display with message limit."""
	text = Utils.humanize_nation_keys_in_text(text)
	message_count += 1

	# Trim old messages if over limit
	if message_count > MAX_MESSAGES:
		_trim_old_messages()

	# SF7-X17: the scrollback the trim keeps is the messages as appended
	# here — the one place the terminal is written.
	_output_messages.append(text)
	output_display.append_text(text + "\n")
	_output_version += 1   # FUN5-70
	_ui6_note_log_line(text)   # Session UI-6: the bar's reply line reads the newest

	# Ensure scroll to bottom
	await get_tree().process_frame
	# UI6-X40: the whole-line pad's layout first — the snap waits a frame when the
	# pad moves — THEN the end. Scrolled in the same frame, the end was the old
	# one (the label grows by the pad only at the next layout) and the view's top
	# line stood cut by the pad: 11.8 px on the 32:9 desk column's log.
	await _snap_output_to_a_whole_line()
	# DDB-57: a reply taller than the window stands on its first line.
	if _hold_tall_reply():
		await get_tree().process_frame
		if _reply_raised or _reply_held:
			output_scroll.scroll_vertical = int(_reply_top_px())
		return
	# Row FUN, FUN-5: the newest paragraph's start when it alone outgrows the window.
	output_scroll.scroll_vertical = roundi(_output_follow_px())


# UXR3-F3 (Pre-Deploy S12 part 2): the log follows its newest line, and the
# view's TOP line was cut in half under the command window's header. A pad
# under the text (the label's own bottom margin) makes the end of the scroll
# fall on a line's start: the top line whole, the newest line whole above
# the pad.
var _output_pad: StyleBoxEmpty = null


func _snap_output_to_a_whole_line() -> void:
	if output_display == null or output_scroll == null:
		return
	# UI6-X32 (Session UI-6): nothing to snap while the log is hidden — the
	# bar's folded drawer, a minimised window. A hidden label keeps a 1-px
	# width (every character its own line) and the walk below reads each
	# line's offset from the top, so the snap went quadratic: GE-2's Verdict
	# day at the compact view spent minutes in one frame. Opening the log
	# re-snaps it (`_relayout_terminal` -> `_resnap_output`, and the
	# `output_scroll.resized` hook).
	if not output_scroll.is_visible_in_tree():
		return
	if _output_pad == null:
		_output_pad = StyleBoxEmpty.new()
		output_display.add_theme_stylebox_override("normal", _output_pad)
	# Row FUN, FUN-5 (FUN4-59): the end falls on a PARAGRAPH's start, not a
	# visual line's — a line's start cut the paragraph above it, and the top
	# edge stood mid-sentence ("lapses as a refusal: loyalty −10 …", its
	# subject lost; a blind reader gave the figures to a marshal). The walk is
	# a binary search over the paragraphs (the old one read every line's
	# offset, each a walk of its own).
	var pad := Utils.log_end_pad(output_display, output_scroll.size.y)
	if not is_equal_approx(_output_pad.content_margin_bottom, pad):
		_output_pad.content_margin_bottom = pad
		# UI6-X40: a stylebox margin grows the label but never tells its parent a
		# new minimum, so the scroll kept its old max (1978 against the label's
		# 1991 on the 32:9 log) and the end cut the top line by the pad. Under
		# UI-5's AUTO scroll mode the bar's show / hide re-sorted the scroll by
		# chance; UI6-X22's reserved gutter re-sorts on nothing — so say it, and
		# have the scroll re-read its child (it caches the child's minimum only
		# when its own is recomputed) and re-sort, so its max is the new height.
		output_display.update_minimum_size()
		output_scroll.update_minimum_size()
		output_scroll.get_combined_minimum_size()
		output_scroll.queue_sort()
		await get_tree().process_frame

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

func _trim_old_messages():
	"""Remove the oldest quarter of the messages to bound the scrollback.

	SF7-X17 (Score Finish Step 7, the frames, Oct 4 2026): this read
	`output_display.text`, and in Godot 4 `append_text()` never updates
	`.text` — every line reaches the terminal through `add_output`'s
	`append_text`, so `.text` held nothing and "keep the last 75%" kept 75%
	of an empty string. The first time the terminal passed MAX_MESSAGES —
	turn 1 of the 1805 boot (the briefing, the help and one battle) — the
	whole scrollback was replaced by the trim marker, the report being
	printed with it; seen twice in the Mode C session's five turns. The
	messages are now kept as `add_output` appends them (BBCode intact, so
	the battle links still click)."""
	_output_version += 1   # FUN5-70: the trim rewrites the log
	if THE_TRIM_KEEPS_THE_MESSAGES:
		var keep_from := int(_output_messages.size() * 0.25)
		_output_messages = _output_messages.slice(keep_from)
		output_display.clear()
		output_display.append_text("[color=#" + Utils.COLOR_INFO + "]Older lines were cleared from this window to make room.[/color]\n\n")
		for kept in _output_messages:
			output_display.append_text(str(kept) + "\n")
		message_count = _output_messages.size()
		return
	var current_text = output_display.text
	var lines = current_text.split("\n")

	# Keep last 75% of messages
	var keep_from = int(lines.size() * 0.25)
	var new_lines = lines.slice(keep_from)

	output_display.clear()
	output_display.append_text("[color=#" + Utils.COLOR_INFO + "]Older lines were cleared from this window to make room.[/color]\n\n")
	output_display.append_text("\n".join(new_lines))

	message_count = new_lines.size()

const EXECUTE_EMPTY_TIP := "Type an order first"
var _input_open := true


func _refresh_send_button() -> void:
	"""UXR3-12 (Pre-Deploy S12): honest availability — Execute is disabled
	while the command line is empty ("Type an order first") and while input
	is closed (a request in flight, a modal's answer awaited, the Fall)."""
	if send_button == null or command_input == null:
		return
	var empty: bool = str(command_input.text).strip_edges() == ""
	var folded := Utils.explanations_folded()
	Utils.set_available(send_button, _input_open and not empty, SEND_GLYPH_TIP if folded else "",
		EXECUTE_EMPTY_TIP if (_input_open and empty) else "")
	# Session UI-6 (N7): folded, Execute is a send glyph that stands only while
	# the line holds an order (Enter sends either way); On the page it is the
	# authored button, always there. Deferred: this runs inside the line's draw.
	var shown := (not empty) or not folded
	if send_button.visible != shown:
		send_button.set_deferred("visible", shown)
	# CC-X12 (CC-3's sweep): a selected corps lives only beside an EMPTY line
	# — a line filled by CODE (a suggestion taken, the history walked, a relay,
	# a tutor's chip) lets him go as a typed draft does. This hook is the
	# line's own redraw, so no writer has to remember it; deferred, since it
	# runs inside that draw.
	if not empty and _order_marshal != "":
		_clear_order_selection.call_deferred()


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


# The review (PW2-R11): a key that is no answer — a modifier pressed alone
# (Alt on its way to Alt+Tab), a lock, the screenshot key.
const PW_REPLAY_NO_SKIP_KEYS := [KEY_SHIFT, KEY_CTRL, KEY_ALT, KEY_META, KEY_CAPSLOCK, KEY_NUMLOCK,
	KEY_SCROLLLOCK, KEY_PRINT]


func _pw_replay_skips(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		return event.pressed and event.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return false
	return not (event.keycode in PW_REPLAY_NO_SKIP_KEYS) and not event.alt_pressed and not event.meta_pressed


func _map_pointer_blocked() -> bool:
	"""The map takes no pointer while a modal covers it (SF7-X21) — nor while
	the enemy's moves are played on it (the review, PW2-R10: the map reads a
	press BEFORE this script's `_input` ends the telling, so the press that
	skipped it also picked the province or the corps under the cursor, and a
	turn of the wheel rebuilt the board under its marchers)."""
	return _pw_replay_running or _is_modal_dialog_open()


func _pw_replay_plaques(digest: Dictionary) -> Array:
	var rows = digest.get("plaques", [])
	var out: Array = []
	if rows is Array:
		for row in rows:
			if row is Dictionary and str(row.get("text", "")) != "":
				out.append(row)
	return out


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


func _pw_digest_of(response) -> Dictionary:
	"""Row PW: the end-turn response's `while_you_waited` ({} when it has none)."""
	if not (response is Dictionary):
		return {}
	var d = (response as Dictionary).get("while_you_waited", {})
	return d if d is Dictionary else {}


func _pw_digest_has_news(digest: Dictionary) -> bool:
	return not digest.is_empty() and not bool(digest.get("quiet", true))


# ═══ Row FUN, Session FUN-4 "the turn diet" (December 8, 2026) ═══════════════
# The report's head (the end-turn response's `turn_head`): five lines at most,
# the rest folded. The box opens on it; the log keeps the same lines and a door
# to the whole report — never the whole morning dispatch printed again (its
# every section is on the Dispatch screen). A reply with no head reads as before.
const DISPATCH_DOOR_META := "dispatch:open"
var _dispatch_told_by_the_head := false   # this turn's dispatch: the head printed its door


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


func _fun4_queue_fit_strip() -> void:
	if _fun4_strip_fit_queued:
		return
	_fun4_strip_fit_queued = true
	_fun4_fit_strip.call_deferred()


func _fun4_fit_strip() -> void:
	"""The strip stands under the top bar, beside the desk card (at the map's
	top-left corner when the card does not stand; under the card where the
	room beside it is too narrow); it goes with the HUD (H) and the campaign."""
	_fun4_strip_fit_queued = false
	if _coming_strip == null or not is_instance_valid(_coming_strip):
		return
	var shown: bool = not _coming_strip.rows().is_empty() and not _hud_hidden and not _campaign_over
	# FUN4-34: each chip says what it counts in words, so the strip is wider
	# than its figures were; where one line has no room its chips wrap (the
	# height is the wrapped strip's own, read again once the chips have sorted)
	var want := Vector2(_coming_strip.natural_width(), _coming_strip.get_combined_minimum_size().y)
	var at: Vector2 = _coming_strip.position
	if shown:
		var band := Utils.hud_band(size)
		# the right column's top holds the war list and the notice rail
		# (`hud_anchor_band`): the strip stops short of them
		var right: float = band.y - Utils.HUD_MARGIN
		if Utils.hud_columns(size).y > 0.0:
			right = minf(right, Utils.hud_anchor_band(size).x - Utils.HUD_MARGIN)
		at = Vector2(band.x + Utils.HUD_MARGIN,
				TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + Utils.HUD_MARGIN)
		if _desk_card != null and is_instance_valid(_desk_card) and _desk_card.visible:
			var card := Rect2(_desk_card.position, _desk_card.size)
			at.x = card.end.x + Utils.HUD_MARGIN
			if right - at.x < minf(want.x, STRIP_BESIDE_MIN):
				at = Vector2(card.position.x, card.end.y + Utils.HUD_MARGIN)
		# FUN4-58 (the press of December 8, 1600 × 900): the compact view has
		# no right column, so the notice rail (and the war list, where it
		# stands that high) can stand over the strip's row — "IMPERIAL BOX"
		# hid "History judges in 43 turns". The strip stops short of it where
		# the room left is a strip's, and steps below it where it is not.
		var rail := Rect2()
		if notification_bar != null and notification_bar.has_method("rail_rect"):
			rail = notification_bar.rail_rect()
		for other in [rail, _war_hud_rect()]:
			var box: Rect2 = other
			if not box.has_area() or not box.intersects(Rect2(at, Vector2(minf(want.x, right - at.x), want.y))):
				continue
			if box.position.x - Utils.HUD_MARGIN - at.x >= minf(want.x, STRIP_BESIDE_MIN):
				right = box.position.x - Utils.HUD_MARGIN
			else:
				at.y = box.end.y + Utils.HUD_MARGIN
		want.x = maxf(_coming_strip.widest_chip(), minf(want.x, right - at.x))
		# As the card does, it steps right of a command window raised that
		# high, and away where the window leaves it no room (review, Dec 8:
		# with the card stood away it drew over the window).
		if bottom_left_ui != null and bottom_left_ui.visible:
			var window: Rect2 = bottom_left_ui.get_global_rect()
			if window.intersects(Rect2(at, want)):
				at.x = minf(window.end.x + Utils.HUD_MARGIN,
						maxf(band.x + Utils.HUD_MARGIN, band.y - Utils.HUD_MARGIN - want.x))
				if window.intersects(Rect2(at, want)):
					shown = false
	# ONE write of its showing a fit (the card's own rule).
	if _coming_strip.visible != shown:
		_coming_strip.visible = shown
	if shown:
		if not _coming_strip.size.is_equal_approx(want):
			_coming_strip.size = want
		if not _coming_strip.position.is_equal_approx(at):
			_coming_strip.position = at
	# FUN4-50: the toasts (autosaved, saved, loaded) stand below the strip, not on it
	ToastLayer.keep_clear_of(_coming_strip.get_global_rect() if shown else Rect2())
	# FUN4-57: ...and step around the desk card where it stands under the
	# top-centre (a narrower window than the player's); the card's own moves
	# refit here (`_fun4_build_strip`: its rect and its showing)
	var card_up: bool = _desk_card != null and is_instance_valid(_desk_card) and _desk_card.is_visible_in_tree()
	ToastLayer.keep_beside(_desk_card.get_global_rect() if card_up else Rect2())
	_push_map_label_avoid_rects()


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


func _pw_after_the_report() -> void:
	"""The report is put away: the provinces it named flash on the map (what
	changed is seen where it changed), the digest's lines are kept in the log,
	and the held autosave toast is said."""
	if _pw_toast_after_report != "":
		ToastLayer.say(_pw_toast_after_report, "letter")
		_pw_toast_after_report = ""
	_pw_say_the_digest(_pw_digest_of(pending_enemy_phase_response), _turn_head_of(pending_enemy_phase_response))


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


# ════════════════════════════════════════════════════════════════════════════
# GLORIOUS CHARGE DIALOG (Phase 3 Cavalry Recklessness)
# ════════════════════════════════════════════════════════════════════════════

var pending_charge_marshal: String = ""
var pending_charge_target: String = ""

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


# ════════════════════════════════════════════════════════════════════════════
# PAUSE MENU (Phase 6.5)
# ════════════════════════════════════════════════════════════════════════════

func _is_modal_dialog_open() -> bool:
	"""True when a modal dialog requiring player choice is visible.
	These block EVERYTHING. Campaign log is NOT a modal — it's a screen.
	Delegates to DialogManager which tracks all registered modal dialogs."""
	# Session UI-5: the Help & Keys book and the save dialog count as open.
	if _ui5_overlay_open():
		return true
	if dialog_manager:
		return dialog_manager.is_any_modal_open()
	return false

func _is_screen_open() -> bool:
	"""True when a top bar screen is open. Blocks map, allows terminal."""
	if codex != null and codex.is_open():
		return true   # Session UI-5: the Help & Keys book is a screen
	return top_bar != null and top_bar.is_screen_open()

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


func _on_wizard_open_congress_requested():
	"""GE-3: the wizard's Congress row → the Diplomatic Ledger on its
	CONGRESS tab (the same review-target road a notification takes)."""
	if top_bar and top_bar.has_method("open_diplomatic_ledger_review"):
		top_bar.open_diplomatic_ledger_review("ledger_congress")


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


# ════════════════════════════════════════════════════════════════════════════
# DIPLOMACY WIZARD (Session B)
# ════════════════════════════════════════════════════════════════════════════

func _on_diplomacy_button_pressed():
	"""Handle Diplomacy button click."""
	_open_diplomacy_wizard()


func _open_diplomacy_wizard():
	"""Open the diplomacy wizard (§9c, §9d)."""
	if _is_modal_dialog_open():
		return
	if not diplomacy_wizard:
		return
	# Close any open top bar screens first (§9d)
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	diplomacy_wizard.open()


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


# ═══════ UI-6: VASSAL CHIPS + DIPLOMATIC-LEDGER ACTIONS ═══════

# Review fix UI6-R2: bbcode chips have no disabled state while a command is
# in flight — without a latch a double-click sends the typed command twice
# (double recruit spend, double DP charge). One shared latch covers every
# chip pipeline (reward/commission/order, vassal, region panel); it clears
# in each result callback (which also runs on the failure path).
var _chip_command_in_flight := false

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


func _no_envoys_line() -> String:
	"""RE-C (RECURRING_EVENTS_SPEC.md §12b.1): the one pointer into the home —
	the clause joins only once the client has seen the page's dict (an armed
	world); a world without a deck keeps the old sentence."""
	if dispatch_view != null and dispatch_view.has_method("has_correspondence") and dispatch_view.has_correspondence():
		return "No pending envoys at this time, and the Correspondence (the Dispatch) keeps every letter answered."
	return "No pending envoys at this time."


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


func _on_region_panel_closed():
	"""The panel closed (X, ESC, right-click, toggle) — clear the glow."""
	if map_area and map_area.has_method("set_selected_region"):
		map_area.set_selected_region("")
	# CC-1: the glow goes back to whatever the draft names.
	_draft_glow_region = ""
	_refresh_draft_glow()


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


func _is_text_key(event: InputEventKey) -> bool:
	"""A key that edits text: a printable character (no Ctrl/Alt/Meta),
	Backspace or Delete."""
	if event.ctrl_pressed or event.alt_pressed or event.meta_pressed:
		return false
	var code: int = event.unicode
	return (code >= 32 and code != 127) or event.keycode in [KEY_BACKSPACE, KEY_DELETE]


const COMMAND_PLACEHOLDER_FOCUSED := "Type command..."
const COMMAND_PLACEHOLDER_RELEASED := "Esc: menu · click to type"
# Session UI-6 (November 13, 2026): folded, the empty line shows an order to
# copy — the example the boot help's second line used to print (On the page
# the line reads COMMAND_PLACEHOLDER_FOCUSED, as authored).
const COMMAND_PLACEHOLDER_EXAMPLE := "Ney, attack Mack…"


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


func _resume_editing() -> void:
	"""CC-X10: put the focused command line back in EDITING mode. Godot 4.4's
	LineEdit drops editing on submit and keeps focus, and `grab_focus()` on a
	control that already holds it does nothing — so the line looked live and
	ate the next order's keys."""
	if command_input == null or not command_input.editable:
		return
	if command_input.has_method("is_editing") and not command_input.is_editing():
		command_input.edit()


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


func _offer_beside_line(cmd: String, announce: bool) -> void:
	"""CC-0: hold `cmd` at the head of the suggestion row instead of writing
	it over the player's draft. Tab (or a click) takes it, parking the draft."""
	if cmd == "":
		return
	_offered_command = cmd
	if command_input != null and command_input.editable:
		command_input.grab_focus()
		_resume_editing()
	_refresh_suggestions()
	if announce:
		add_output("[color=#" + Utils.COLOR_INFO + "]Your line is kept — the order waits beside it: Tab takes it, Tab again brings yours back.[/color]")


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


func _type_through_ready() -> bool:
	"""CC-0: a key pressed while the line has lost focus belongs to the draft
	when there IS a draft — and to nothing else that takes text."""
	if command_input == null or not command_input.editable:
		return false
	if command_input.has_focus() or not command_input.is_visible_in_tree():
		return false
	if command_input.text.strip_edges() == "":
		return false
	var owner = get_viewport().gui_get_focus_owner()
	if owner is LineEdit or owner is TextEdit:
		return false
	if pause_menu and pause_menu.visible:
		return false
	return not _is_modal_dialog_open() and not _is_screen_open()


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


func _click_name_plan(name: String) -> int:
	"""CC-1: how many characters before the caret the clicked `name` replaces,
	or -1 when the line is not waiting for a name.

	Two shapes wait: the caret just after a word that takes a name (`march
	to `, `attack `, `until `), or mid-word on a prefix of THIS name
	(`march to Mor` + Moravia; also across a space, `White Ru` + White
	Russia). `ho` + Moravia does not — that is a verb being typed."""
	var text: String = command_input.text
	if text.strip_edges() == "":
		return -1
	var caret: int = clampi(command_input.caret_column, 0, text.length())
	var head := text.substr(0, caret)
	if head.strip_edges() == "":
		return -1
	if head.ends_with(" ") or head.ends_with(","):
		var words := head.strip_edges().trim_suffix(",").split(" ", false)
		if words.is_empty():
			return -1
		var last := str(words[words.size() - 1]).to_lower().trim_suffix(",")
		return 0 if _NAME_SLOT_WORDS.has(last) else -1
	# Mid-word: the longest tail of the head (up to three words) that the
	# clicked name begins with, as typed.
	var lower_name := name.to_lower()
	var best := -1
	var words_in := head.split(" ")
	for n in range(1, mini(3, words_in.size()) + 1):
		var tail := " ".join(words_in.slice(words_in.size() - n))
		if tail.strip_edges() == "" or tail.begins_with(" "):
			continue
		if lower_name.begins_with(tail.to_lower()):
			best = tail.length()
	return best


func _click_writes_a_name(region_name: String) -> bool:
	"""CC-1: the map click as a pen. With the caret waiting for a name — or
	Shift held — the province's name (or the clicked piece's) is written at
	the caret, and the panel stays shut. Returns whether it wrote."""
	if command_input == null or not command_input.editable or map_area == null:
		return false
	var mk = map_area.get("last_click_marshal")
	var marshal_key := str(mk) if mk != null else ""
	var shift_held := bool(map_area.get("last_click_shift")) if map_area.get("last_click_shift") != null else false
	var name := Utils.humanize_entity_name(marshal_key) if marshal_key != "" else _canonical_region(region_name)
	if name == "":
		name = region_name
	var replace := _click_name_plan(name)
	if replace < 0 and not shift_held:
		return false
	# An own marshal clicked onto an EMPTY line is the order's addressee.
	var addressee: bool = (marshal_key != "" and command_input.text.strip_edges() == ""
		and name in _own_marshal_names())
	_line_insert_name(name, maxi(replace, 0), addressee)
	return true


func _line_insert_name(name: String, replace_len: int, addressee: bool) -> void:
	"""CC-1: write `name` at the caret, replacing the `replace_len` characters
	before it (a typed prefix of the name), with one space either side as the
	line needs — and never touching any other character of the draft."""
	var text: String = command_input.text
	var caret: int = clampi(command_input.caret_column, 0, text.length())
	var cut: int = clampi(caret - replace_len, 0, caret)
	var head := text.substr(0, cut)
	var tail := text.substr(caret)
	var piece := name + (", " if addressee else "")
	if head != "" and not head.ends_with(" "):
		head += " "
	var after_piece := ""
	if tail != "" and not (tail.begins_with(" ") or tail.begins_with(",") or tail.begins_with(".")):
		after_piece = " "
	command_input.text = head + piece + after_piece + tail
	command_input.grab_focus()
	_resume_editing()
	command_input.caret_column = (head + piece).length()
	_on_command_text_changed(command_input.text)


func _region_lookup() -> Dictionary:
	"""Lower-cased province name → its own spelling, built once per call."""
	var out := {}
	for region in _region_names():
		out[str(region).to_lower()] = str(region)
	return out


func _draft_region(text: String) -> String:
	"""CC-1: the province the draft is about — the LAST province it names
	(windows of up to three words, so "East Prussia" counts), else the
	location of the own marshal it addresses, else ""."""
	var words := text.replace(",", " ").split(" ", false)
	if words.is_empty():
		return ""
	var lookup := _region_lookup()
	var found := ""
	for i in range(words.size()):
		for n in range(3, 0, -1):
			if i + n > words.size():
				continue
			var window := " ".join(words.slice(i, i + n)).to_lower()
			if lookup.has(window):
				found = str(lookup[window])
				break
	if found != "":
		return found
	var comma := text.find(",")
	if comma > 0:
		var who := text.substr(0, comma).strip_edges()
		for shown in _own_marshal_names():
			if str(shown).to_lower() == who.to_lower():
				return str(_marshal_entry(_marshal_key_for(str(shown))).get("location", ""))
	return ""


func _refresh_draft_glow() -> void:
	"""CC-1 "The map answers the draft": the province the draft names glows
	(the panel's own glow, while no panel is open), so a misspelt or
	mistaken target shows on the map before Enter."""
	if map_area == null or not map_area.has_method("set_selected_region"):
		return
	if region_panel != null and region_panel.visible:
		return
	var region := _draft_region(command_input.text) if command_input != null else ""
	if region == _draft_glow_region:
		return
	_draft_glow_region = region
	map_area.set_selected_region(region)


func _on_suggestion_meta_clicked(meta) -> void:
	"""CC-1: a click on an offer takes exactly that offer — as Tab does, it
	fills the line and never sends."""
	var m := str(meta)
	if not m.begins_with("sugg:") or command_input == null or not command_input.editable:
		return
	var i := int(m.substr(5))
	if i < 0 or i >= _suggestions.size():
		return
	_take_suggestion(i)
	command_input.grab_focus()
	_resume_editing()
	command_input.caret_column = command_input.text.length()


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


func _order_input_ready() -> bool:
	"""A map gesture may act: nothing on the wire (the line open, no chip in
	flight), no modal, no screen, no pause menu."""
	return (command_input != null and command_input.editable
		and not _chip_command_in_flight
		and not _is_modal_dialog_open() and not _is_screen_open()
		and not (pause_menu != null and pause_menu.visible))


func _own_field_marshal(key: String) -> bool:
	"""A corps of ours standing in the field on the last board (a prisoner or
	a corps on administrative duty is not on the map)."""
	if key == "":
		return false
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary) or not marshals.has(key):
		return false
	var row = marshals[key]
	return row is Dictionary and int(row.get("strength", 0)) > 0 and not _marshal_entry(key).is_empty()


func _last_click_marshal_key() -> String:
	if map_area == null:
		return ""
	var mk = map_area.get("last_click_marshal")
	return str(mk) if mk != null else ""


func _last_click_target_key() -> String:
	"""The corps an order gesture's click (or drop) named: the piece under
	it, else — CC-X11 — the corps a fog chip names (partial sight knows him;
	the panel's ATTACK row offers him), else ""."""
	var key := _last_click_marshal_key()
	if key == "" and map_area != null:
		var fogged = map_area.get("last_click_fogged")
		key = str(fogged) if fogged != null else ""
	return key


func _piece_may_drag(piece) -> bool:
	"""The renderer's `drag_allowed_check`: a piece of ours in the field, the
	line EMPTY (a draft owns the clicks — CC-1's pen), nothing on the wire."""
	if not (piece is Dictionary):
		return false
	return (_own_field_marshal(str(piece.get("name", "")))
		and command_input != null and command_input.text.strip_edges() == ""
		and _order_input_ready())


func _click_selects_a_marshal() -> bool:
	"""On an EMPTY line a plain click on a piece of ours selects him (Shift
	writes his name — CC-1; Ctrl is the group's — CC-5)."""
	if map_area == null or command_input.text.strip_edges() != "":
		return false
	var shift = map_area.get("last_click_shift")
	var ctrl = map_area.get("last_click_ctrl")
	if (shift != null and bool(shift)) or (ctrl != null and bool(ctrl)):
		return false
	var key := _last_click_marshal_key()
	if not _own_field_marshal(key) or not _order_input_ready():
		return false
	_select_marshal(key)
	return true


func _select_marshal(key: String) -> void:
	"""Select a corps of ours: the ring, the strip, his reach asked for once
	(a selection replaces a CC-5 group)."""
	_order_serial += 1
	# The review (PW-R17): a click that waited on a quote, or a card that
	# waited on it, belongs to the selection that made it — dropped here, or a
	# later HOVER of the same province under another corps consumed it and
	# sent him there with no click.
	_order_go_pending = ""
	_order_card_wait = ""
	_directive_waiting = 0   # row IC: a list on its way belongs to the selection it was asked for
	_order_marshal = key
	_order_group = []
	_group_from_army = ""   # row IC
	_group_pick = ""   # (the review, C3) one corps selected: no group pick is waiting
	if map_area and map_area.has_method("set_order_group"):
		map_area.set_order_group([])
	_order_reach = {}
	_order_quotes = {}
	_order_quote_pending = {}
	_order_hover_key = ""
	_order_card_key = ""
	if region_panel and region_panel.visible:
		region_panel.close_panel()   # the panel stays shut while he is selected
	if map_area and map_area.has_method("set_order_selection"):
		map_area.set_order_selection(key)
	_render_order_strip()
	_ui6_mark_selected()   # Session UI-6: his chip in the marshal row wears the bright rim
	AudioManager.play("select")
	_fetch_order_reach()


func _fetch_order_reach() -> void:
	if _order_marshal == "" or api_client == null or not api_client.has_method("get_march_reach"):
		return
	var serial := _order_serial
	var key := _order_marshal
	api_client.get_march_reach(key, func(response): _on_march_reach(serial, key, response))


func _on_march_reach(serial: int, key: String, response) -> void:
	if serial != _order_serial or key != _order_marshal:
		return   # the answer for a selection already let go
	_order_reach = response if response is Dictionary else {}
	if map_area and map_area.has_method("set_order_reach"):
		map_area.set_order_reach(_order_reach)
	_render_order_strip()
	if _order_hover_key != "" and not _order_card_open():
		_show_ghost_for(_order_hover_key)


func _reread_order_selection() -> void:
	"""A new board arrived: the selected corps missing from it is let go; one
	still standing has his reach read again (the board moved under it). A
	CC-5 group keeps the members still standing (one left is a selection)."""
	if _order_group.size() >= 2:
		var still: Array = _order_group.filter(func(k): return _own_field_marshal(str(k)))
		if still.size() != _order_group.size():
			if _order_card_open():
				_clear_order_selection()   # the card's lines were read on the old board
			else:
				_set_order_group(still)
		else:
			_render_order_strip()
		return
	if _order_marshal == "":
		return
	if not _own_field_marshal(_order_marshal):
		_clear_order_selection()
		return
	if _order_card_open():
		return
	_order_serial += 1
	_order_go_pending = ""   # (PW-R17: the board moved under a waiting click)
	_order_card_wait = ""
	_order_reach = {}
	_order_quotes = {}
	_order_quote_pending = {}
	if map_area and map_area.has_method("set_order_selection"):
		map_area.set_order_selection(_order_marshal)
	_render_order_strip()
	_fetch_order_reach()


func _clear_order_selection() -> void:
	"""Let the selection go — the ring, the tint, the ghost, the strip, and a
	card still open (shut, nothing sent)."""
	_directive_waiting = 0   # row IC: a list still on its way is let go with it
	var card_open := _order_card_open()
	if _order_marshal == "" and not card_open and _order_group.is_empty():
		return
	_order_serial += 1
	_order_marshal = ""
	_order_group = []   # CC-5: the group goes with it
	_order_reach = {}
	_order_quotes = {}
	_order_quote_pending = {}
	_order_hover_key = ""
	_order_card_key = ""
	_order_go_pending = ""   # row PW: a click that waited on a quote waits no more
	_order_card_wait = ""
	_group_from_army = ""   # row IC: and the army it was picked from
	_group_pick = ""   # row IC, Session 2: and a pick that was waiting
	if _order_dwell != null:
		_order_dwell.stop()
	if map_area and map_area.has_method("clear_order_selection"):
		map_area.clear_order_selection()
	if card_open and not _directive_offer_held:
		order_card.close_card()
		# Row IC, directives (the review): a list shut under a let-go selection
		# is said in the log, and the typed line it held is let go with it.
		_directive_card_typed = ""
		if order_card.has_method("given_up_words"):
			var shut := str(order_card.given_up_words())
			if shut != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]Not given: " + Utils.humanize_nation_keys_in_text(shut)
					+ " — nothing was spent.[/color]")
		_update_war_panel_visibility()
	_render_order_strip()
	_ui6_mark_selected()   # Session UI-6: and the marshal row lets him go


func _order_card_open() -> bool:
	return order_card != null and order_card.visible


func _on_modal_shown(dialog_name: String) -> void:
	"""Any modal but the card lets the selection go."""
	if dialog_name != "order_card":
		_clear_order_selection()
	# Session UI-5: a modal covers the busy chip; one that asks for the line
	# brings a hidden HUD back.
	if _busy_chip != null:
		_busy_chip.hide_busy()
	if _hud_hidden and dialog_name in UI5_MODALS_THAT_ASK_FOR_THE_LINE:
		_ui5_toggle_hud()


func _order_target_key(region: String, marshal_key: String, via_right := true) -> String:
	"""What a click or a drop on `marshal_key` (a piece, "" for none) or on
	`region` orders the selected corps to do, as a quote key: "self" (his own
	piece), "ally:<key>" (a corps of ours — support), "enemy:<key>" (a corps
	we see and are at war with — attack), "dest:<province>" (march), or ""
	(open water). A foreign corps we are not at war with is a march to his
	province — the backend's `attack` is an order, never a declaration.

	Session UI-6 (N3): `via_right` false is the LEFT click, on which another
	of ours is "pick:<key>" — he becomes the selection (a misclick used to
	open a SUPPORT card). Support is the right click's, and the drag's and
	the hover's (their callers keep the default)."""
	if marshal_key != "":
		if marshal_key == _order_marshal:
			return "self"
		if _own_field_marshal(marshal_key):
			return ("ally:" if via_right else "pick:") + marshal_key
		var enemies = _last_game_state.get("enemies", {})
		var row = enemies.get(marshal_key, null) if enemies is Dictionary else null
		if row is Dictionary:
			if bool(row.get("at_war_with_player", false)):
				return "enemy:" + marshal_key
			if region == "":
				region = str(row.get("location", ""))
	return ("dest:" + region) if region != "" else ""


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


func _stack_may_be_picked(names: Array) -> bool:
	"""The renderer's `stack_pick_check`: one of the stack is ours in the
	field, the line is EMPTY and nothing is on the wire."""
	if command_input == null or command_input.text.strip_edges() != "" or not _order_input_ready():
		return false
	for n in names:
		if _own_field_marshal(str(n)):
			return true
	return false


func _on_stack_clicked(region: String, names: Array, at: Vector2) -> void:
	"""A click on a stack's label: the list of OUR corps there — a row picks
	one (`_select_marshal`). One of ours alone is picked at once."""
	var rows: Array = []
	for n in names:
		var key := str(n)
		if not _own_field_marshal(key):
			continue
		var board = _last_game_state.get("marshals", {})
		var row = board.get(key, {}) if board is Dictionary else {}
		var entry := _marshal_entry(key)
		var ts = entry.get("tactical_state", {})
		var doing := ""
		if ts is Dictionary and bool(ts.get("in_strategic_mode", false)):
			doing = "on the march"
		elif ts is Dictionary and bool(ts.get("fortified", false)):
			doing = "fortified"
		rows.append({"key": key, "name": Utils.humanize_entity_name(key),
			"men": int(row.get("strength", 0)) if row is Dictionary else 0, "doing": doing})
	if rows.is_empty():
		return
	if rows.size() == 1:
		_select_marshal(str(rows[0]["key"]))
		return
	if _stack_picker == null:
		_stack_picker = load("res://scripts/stack_picker.gd").new()
		add_child(_stack_picker)
		_stack_picker.picked.connect(_on_stack_picked)
	_stack_picker.open_list(region, rows, at)


func _on_order_card_diplomacy(nation: String) -> void:
	"""Row FUN, FUN-1 (November 25, 2026): a march refused at a court's closed
	border — the card's "Ask <court> for open borders" opens the Diplomacy
	window on that court (diplomacy is never typed); the selection is let go,
	as any screen lets it go."""
	if nation == "" or diplomacy_wizard == null or not diplomacy_wizard.has_method("open_for_nation"):
		return
	_clear_order_selection()
	_update_war_panel_visibility()
	diplomacy_wizard.open_for_nation(nation)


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


func _on_stack_picked(key: String) -> void:
	# He is on screen already (his label was under the cursor): no camera move.
	if _own_field_marshal(key) and _order_input_ready():
		_select_marshal(key)


func _order_target_shown(key: String) -> String:
	var target := key.substr(key.find(":") + 1)
	return target if key.begins_with("dest:") else Utils.humanize_entity_name(target)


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


const ORDER_CARD_WAIT_SEC := 0.35
var _order_card_wait := ""      # the target whose card waits on its quote


func _raise_order_card(key: String, quote) -> void:
	order_card.open_card(quote if quote is Dictionary else {},
		"ORDERS FOR " + Utils.humanize_entity_name(_order_marshal).to_upper(),
		"Reading the road to " + _order_target_shown(key) + "…", _order_card_avoid())
	_update_war_panel_visibility()


func _order_card_wait_due(key: String, serial: int) -> void:
	"""The quote is slow: raise the card on its placeholder, as it always did."""
	if serial != _order_serial or _order_card_wait != key or _order_card_open():
		return
	_order_card_wait = ""
	_raise_order_card(key, null)


func _order_card_avoid() -> Array:
	"""What the card must not hide: the road it confirms (and the ring at his
	feet), and the selection's strip."""
	var out: Array = []
	if map_area != null and map_area.has_method("order_screen_rect"):
		out.append(map_area.order_screen_rect())
	if _order_strip != null and _order_strip.visible:
		out.append(_order_strip.get_global_rect())
	# Session UI-6: the selection card in the strip's place.
	if _selection_card != null and is_instance_valid(_selection_card) and _selection_card.visible:
		out.append(_selection_card.get_global_rect())
	return out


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


func _on_order_card_line(command: String) -> void:
	"""[Put in line]: the quoted order is written on the line — empty while a
	corps is selected, so it fills it (CC-0's offer beside a draft
	otherwise) — and NEVER sent; the selection is let go (a draft now)."""
	_clear_order_selection()
	_update_war_panel_visibility()
	if command == "" or command_input == null:
		return
	_on_tutorial_suggest_command(command)
	if command_input.editable:
		command_input.grab_focus()
		_resume_editing()
		command_input.caret_column = command_input.text.length()
	_refresh_draft_glow()


func _on_order_card_cancel() -> void:
	"""[Cancel] / Esc on the card: back to the selection — nothing sent. Row IC:
	a list drawn from a TYPED line puts the line back where it was written."""
	_order_card_key = ""
	_directive_waiting = 0   # row IC: Esc on the reading card lets the list on its way go too
	_update_war_panel_visibility()
	if map_area and map_area.has_method("rearm_order_hover"):
		map_area.rearm_order_hover()
	var typed := _directive_card_typed
	_directive_card_typed = ""
	# Row IC, directives (the blind reading 2: "whether the earlier order was
	# given or only drafted was unclear"): a list let go says so in the log.
	if order_card != null and order_card.has_method("given_up_words"):
		var words := str(order_card.given_up_words())
		if words != "":
			add_output("[color=#" + Utils.COLOR_INFO + "]Not given: " + Utils.humanize_nation_keys_in_text(words)
				+ " — nothing was spent." + (" Your line is back below: change it, or press Enter to see the list again."
					if typed != "" else "") + "[/color]")
	if typed != "" and command_input != null and order_card != null and str(order_card.mode()) == "directive":
		command_input.text = typed
		if command_input.editable:
			command_input.grab_focus()
			_resume_editing()
			command_input.caret_column = command_input.text.length()
		_refresh_draft_glow()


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


func _on_map_order_hover(region: String, marshal_key: String) -> void:
	"""The renderer's word that the thing under the cursor changed while a
	corps is selected or dragged: draw its ghost road now (the reach's road
	for a province), and after a short rest fetch its exact quote."""
	if _order_marshal == "" or _order_card_open():
		return
	# Row FUN, FUN-1 (November 25, 2026): the tag shows what THIS gesture will
	# do — a plain hover the LEFT click's meaning (another of ours is "pick:",
	# he becomes the selection), a dragged piece the DROP's (support). The
	# hover used to wear the right click's meaning, so its tag could promise a
	# support the left click never gave (Session UI-6's N3 — its hover arm).
	var dragging: bool = map_area != null and map_area.has_method("is_dragging_piece") \
		and bool(map_area.is_dragging_piece())
	_order_hover_key = _order_target_key(region, marshal_key, dragging)
	_show_ghost_for(_order_hover_key)
	if _order_dwell != null and _quote_key(_order_hover_key):
		_order_dwell.start(ORDER_DWELL_SEC)


func _quote_key(key: String) -> bool:
	"""Row FUN, FUN-1: a target the backend quotes (a march, an attack, a
	support) — never "", "self" or "pick:" (a selection is no order)."""
	return key != "" and key != "self" and not key.begins_with("pick:")


func _on_order_dwell_timeout() -> void:
	if _quote_key(_order_hover_key) and _order_input_ready():
		_fetch_order_quote(_order_hover_key)


func _show_ghost_for(key: String) -> void:
	"""The ghost road for `key`: the exact quote's road once it is in; before
	that (and for an order already standing) a province's road from the reach
	— the same road law, pinned equal.

	Row FUN, FUN-1 (November 25, 2026 — the second play: "the line goes crazy"):
	the line never blanks between two targets that both have roads, and every
	target says what the click will do. One of ours: "Select <name>" at his
	feet. Himself: "Let <name> go" (no tag mid-drag — a drop on himself orders
	nothing). An enemy: his attack road at once, from the reach row of the
	province he stands in. A target whose road is still being read: the last
	road kept, faded, and the target named by the cursor. A refusal: no road,
	its short reason as the tag. Open water: nothing."""
	if map_area == null or not map_area.has_method("show_order_ghost"):
		return
	var tags: bool = map_area.has_method("show_order_tag")
	if tags:
		map_area.clear_order_tag()
	if key == "":
		map_area.clear_order_ghost()
		return
	if key == "self" or key.begins_with("pick:"):
		map_area.clear_order_ghost()
		var dragging: bool = map_area.has_method("is_dragging_piece") and bool(map_area.is_dragging_piece())
		if tags and key.begins_with("pick:"):
			var who := key.substr(5)
			map_area.show_order_tag("Select " + Utils.humanize_entity_name(who), who)
		elif tags and not dragging:
			map_area.show_order_tag("Let " + Utils.humanize_entity_name(_order_marshal) + " go", _order_marshal)
		return
	var steps := maxi(1, int(_order_reach.get("range", 1)))
	var quote = _order_quotes.get(key, null)
	if quote is Dictionary and bool(quote.get("already", false)):
		# (the review, lane A: an order already standing — its road if it has
		# one, else the word; never the "…" of a road still being read)
		var standing = quote.get("road", [])
		if standing is Array and not (standing as Array).is_empty():
			map_area.show_order_ghost(standing, str(quote.get("kind", "march")), "Already ordered", steps)
		else:
			map_area.clear_order_ghost()
			if tags:
				map_area.show_order_tag("Already ordered")
		return
	if quote is Dictionary:
		var road = quote.get("road", [])
		if bool(quote.get("ok", false)) and road is Array and not road.is_empty():
			map_area.show_order_ghost(road, str(quote.get("kind", "march")),
				_order_ghost_label(quote, key), steps)
		elif bool(quote.get("ok", false)):
			# (the review, lane A: an order the click will take with no road —
			# a support of a friend beside him — wears its own tag, not a refusal)
			map_area.clear_order_ghost()
			if tags:
				map_area.show_order_tag(_order_ghost_label(quote, key), _order_marshal)
		else:
			map_area.clear_order_ghost()
			if tags:
				map_area.show_order_tag(_refusal_tag(quote, key))
		return
	var reach = _order_reach.get("reach", {})
	if key.begins_with("dest:"):
		var row = reach.get(key.substr(5), null) if reach is Dictionary else null
		if row is Dictionary:
			# Row PW: a province within the plain move's reach carries its own
			# price and kind on its row ("ap", "kind": "move").
			var row_kind := str(row.get("kind", "march"))
			map_area.show_order_ghost(row.get("road", []), row_kind, _order_ghost_label({
				"kind": row_kind, "turns": row.get("turns", 0),
				"ap": row.get("ap", _order_reach.get("ap", 0)),
				"tag": row.get("tag", []),
				"already": row.get("already", false)}, key), steps)
			return
	elif key.begins_with("enemy:"):
		# Row FUN, FUN-1: his attack road at once — the march road to the
		# province he stands in (the renderer knows a fog chip's province too).
		var foe := key.substr(6)
		var where := ""
		if map_area.has_method("region_of_piece"):
			where = str(map_area.region_of_piece(foe))
		var row2 = reach.get(where, null) if reach is Dictionary and where != "" else null
		if row2 is Dictionary and row2.get("road", []) is Array and not (row2.get("road", []) as Array).is_empty():
			map_area.show_order_ghost(row2.get("road", []), "attack",
				"Attack " + Utils.humanize_entity_name(foe) + " …", steps)
			return
	# A road is coming (the dwell asks for its quote): keep the last one, faded,
	# and name the new target by the cursor — never at the old road's head.
	if map_area.has_method("fade_order_ghost"):
		map_area.fade_order_ghost(true)
	if tags:
		map_area.show_order_tag(_reading_tag(key))


func _reading_tag(key: String) -> String:
	"""Row FUN, FUN-1: the tag by the cursor while a target's road is read."""
	var shown := _order_target_shown(key)
	if key.begins_with("enemy:"):
		return "Attack " + shown + " …"
	if key.begins_with("ally:"):
		return "Support " + shown + " …"
	return shown + " …"


func _refusal_tag(quote: Dictionary, key: String) -> String:
	"""Row FUN, FUN-1: a refused target's tag — its place and the refusal's
	first clause ("Cannot enter Nassau"), short enough to read at a glance;
	the card says the rest. A road refused at the sea says so in its own
	words: the landing is the way across, and where."""
	var shown := _order_target_shown(key)
	var crossing = quote.get("crossing", null)
	if crossing is Dictionary and str(crossing.get("to", "")) != "":
		var shore := str(crossing.get("to", ""))
		return (shown + " — by sea only: a landing") if shore == shown \
			else (shown + " — the road needs a landing at " + shore)
	var why := str(quote.get("refusal", "")).strip_edges()
	var first := why.length()
	for cut in [" — ", ". ", ": ", ", "]:
		var at := why.find(cut)
		if at > 0 and at < first:
			first = at
	why = why.substr(0, first)
	if why.length() > 70:
		why = why.substr(0, 67).strip_edges() + "…"
	if why == "":
		return shown + " — not open to him"
	return why if why.contains(shown) else (shown + " — " + why)


func _order_ghost_label(q: Dictionary, key := "") -> String:
	"""The tag at the ghost road's head (row PW — plain words): WHERE or WHOM
	(the province's name, the enemy's), what the order is, its price and its
	clock; and under it what happens first — a corps in the road, else what
	the order does to the province it ends in (the quote's `ground` line —
	"takes the province", "enters only — a garrison of 12,500 holds it"), or
	for an attack what to expect of the odds. The province's own hover box
	steps aside while the tag stands (`map_renderer_base._draw`), so the tag
	names the place itself. A word of an open day of battle is priced in the
	day's points, never as "free"; an order that halts at the approach says so
	in place of a road's clock (row BA, BA-4 - the card's own two rules,
	`OrderConfirmCard.price_of` / `_clock`)."""
	if bool(q.get("already", false)):
		return "Already ordered"
	var ap := int(q.get("ap", 0))
	var price := "free" if ap <= 0 else Utils.plural(ap, "action")
	if str(q.get("word", "")) != "":
		price = Utils.quote_price_tail(q)
	var kind := str(q.get("kind", ""))
	var named := key.get_slice(":", 1) if key.contains(":") else ""
	# The lines under the head are the BACKEND's (`order_quotes.tag_lines`, on
	# every quote and every row of the reach): what happens first, what the
	# order does to the province, the men the march costs, an attack's odds.
	var under := ""
	var tag = q.get("tag", [])
	if tag is Array:
		for tag_line in tag:
			if str(tag_line) != "":
				under += "\n" + str(tag_line)
	if kind == "attack":
		var whom := Utils.humanize_entity_name(named) if key.begins_with("enemy:") else ""
		return ("Attack " + whom if whom != "" else "Attack") + " · " + price + under
	var head: String
	if bool(q.get("halts", false)):
		head = "Halts at the approach · " + price
	else:
		var turns := int(q.get("turns", 0))
		var verb := "Move" if kind == "move" else ("Support" if kind in ["support", "follow"] else "March")
		if kind == "march_attack":
			verb = "March, then attack"   # (the review, PW-R24: it read "March")
		head = verb + " · " + price + " · " \
			+ ("arrives now" if turns <= 0 else "arrives in " + Utils.plural(turns, "turn"))
	if key.begins_with("dest:") and named != "":
		head = named + " — " + head
	elif (key.begins_with("ally:") or key.begins_with("enemy:")) and named != "":
		head = Utils.humanize_entity_name(named) + " — " + head
	return head + under


func _on_piece_drag_started(marshal_key: String) -> void:
	"""A piece of ours dragged 8 px: he is selected (the reach, the ghost to
	the cursor), and the drop names the target."""
	if not _own_field_marshal(marshal_key) or not _order_input_ready():
		return
	if marshal_key != _order_marshal:
		_select_marshal(marshal_key)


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


func _on_piece_drag_cancelled(_marshal_key: String) -> void:
	"""Released over open water or a panel, or Esc mid-drag: let him go."""
	_clear_order_selection()


# ═══════ CC-5 "THE WAR TABLE" (October 18, 2026) ═══════
#
# THE ARROWS: every standing order of ours stands on the map as a dashed
# arrow along the road it has still to walk (the board's player-only
# `tactical_state.order_road` — the renderer draws it). A click on one opens
# the card's ARROW face: [Cancel order] through the existing POST
# /cancel_order (ONE cancel road — the Orders tab's Cancel rides it too,
# CC-X15), or [Change], which selects him (CC-3).
# THE NEXT IDLE MARSHAL: `.` (Alt+`.` while typing) walks our corps with no
# standing order and no works, drill or square — the camera on him, and on
# an empty line he is selected.
# GROUP ORDERS: Ctrl-click gathers our pieces; a province click opens ONE
# card — a line per corps, each its own quote, the taken lines' actions
# summed against the pool — and Send carries the lines down the typed road
# one at a time, stopping at the first question or refusal and saying how
# far it got. The named-list line ("Ney, Davout and Soult, march to …") is
# NOT that road: it is CQ-8's relay — the second name handed back for the
# seal, never spent — so the card's sealed orders go one by one
# (SYSTEMS_REFERENCE §129).

func _order_engaged() -> bool:
	"""A corps — or a CC-5 group — is selected."""
	return _order_marshal != "" or _order_group.size() >= 2


func _arrow_may_take_a_click() -> bool:
	"""The renderer's `arrow_click_check`: the line EMPTY (a draft owns the
	clicks — CC-1's pen), nothing on the wire, no modal or screen."""
	return (command_input != null and command_input.text.strip_edges() == ""
		and _order_input_ready())


func _on_order_arrow_clicked(marshal_key: String) -> void:
	"""A click on a standing order's arrow: the card's ARROW face — what the
	order is, its road and clock, and what cancelling costs."""
	if order_card == null or not _arrow_may_take_a_click():
		return
	var info := _order_road_of(marshal_key)
	if info.is_empty():
		return
	if region_panel and region_panel.visible:
		region_panel.close_panel()
	var avoid: Array = []
	if map_area and map_area.has_method("order_arrow_screen_rect"):
		avoid.append(map_area.order_arrow_screen_rect(marshal_key))
	order_card.open_standing_card(marshal_key, Utils.humanize_entity_name(marshal_key), info,
		int(actions_remaining), avoid)
	_update_war_panel_visibility()


func _order_road_of(marshal_key: String) -> Dictionary:
	"""His standing order's `order_road` on the last board ({} for none)."""
	var ts = _marshal_entry(marshal_key).get("tactical_state", {})
	var info = ts.get("order_road", {}) if ts is Dictionary else {}
	return info if info is Dictionary else {}


func _on_standing_change_requested(marshal_key: String) -> void:
	"""[Change] (or Enter) on the arrow card: he is selected — the next
	click names his new order (CC-3), and its card says what it replaces."""
	_update_war_panel_visibility()
	if _own_field_marshal(marshal_key) and _order_input_ready():
		_select_marshal(marshal_key)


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


# ── the next idle marshal ──────────────────────────────────────────────────

func _idle_marshals() -> Array:
	"""Our corps in the field with nothing to do — no standing order, no
	works, no drill, no square — in the board's roster order."""
	var out: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary):
		return out
	for key in marshals.keys():
		var k := str(key)
		if not _own_field_marshal(k):
			continue
		var ts = _marshal_entry(k).get("tactical_state", {})
		if not (ts is Dictionary):
			continue
		if bool(ts.get("in_strategic_mode", false)) or str(ts.get("strategic_command_type", "")) != "":
			continue
		if (bool(ts.get("fortified", false)) or bool(ts.get("drilling", false))
				or bool(ts.get("drilling_locked", false)) or bool(ts.get("square_formation", false))):
			continue
		# Row IC, Session 2 (IC-7): told to "stay put" this turn - not idle today
		if bool(ts.get("stay_put", false)):
			continue
		out.append(k)
	return out


func _cycle_idle_marshal() -> void:
	"""`.` — the next corps with nothing to do: the camera on him and, on an
	empty line, he is selected (CC-3). With a draft on the line only the
	camera moves (the draft owns the clicks)."""
	if not _order_input_ready() or map_area == null:
		return
	var idle := _idle_marshals()
	if idle.is_empty():
		add_output("[color=#" + Utils.COLOR_INFO + "]Every corps in the field has its orders, Sire.[/color]")
		return
	var after := _order_marshal if _order_marshal != "" else _idle_cursor
	var at := idle.find(after)
	var key: String = idle[(at + 1) % idle.size()] if at >= 0 else idle[0]
	_idle_cursor = key
	if map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(key)
	if command_input.text.strip_edges() == "":
		_select_marshal(key)


# ── group orders ───────────────────────────────────────────────────────────

func _click_groups_a_marshal() -> bool:
	"""Ctrl-click on a piece of ours (the line empty): he joins the group —
	or leaves it. A selected corps is the group's first member; a group of
	one is a selection again. While a selection or a group stands, a
	Ctrl-click on anything else does nothing. Returns whether it acted."""
	if map_area == null:
		return false
	var ctrl = map_area.get("last_click_ctrl")
	if not (ctrl != null and bool(ctrl)):
		return false
	var key := _last_click_marshal_key()
	if not _own_field_marshal(key) or not _order_input_ready():
		return _order_engaged()
	var members: Array = _order_group.duplicate() if _order_group.size() >= 2 \
		else ([_order_marshal] if _order_marshal != "" else [])
	if key in members:
		members.erase(key)
	else:
		members.append(key)
	_set_order_group(members)
	return true


func _set_order_group(members: Array) -> void:
	"""Two or more: the group (a ring at every member's feet, the strip — no
	single corps' tint or ghost); one: a selection; none: let go."""
	if members.size() < 2:
		if members.size() == 1:
			_select_marshal(str(members[0]))
		else:
			_clear_order_selection()
		return
	_order_serial += 1
	_order_go_pending = ""   # (PW-R17)
	_order_card_wait = ""
	_group_pick = ""   # (the review, C3) a new group: no pick is waiting
	_directive_waiting = 0   # row IC: a new group lets an old group's list go
	_order_marshal = ""
	_order_reach = {}
	_order_quotes = {}
	_order_quote_pending = {}
	_order_hover_key = ""
	_order_card_key = ""
	_order_group = members.duplicate()
	if _order_dwell != null:
		_order_dwell.stop()
	if region_panel and region_panel.visible:
		region_panel.close_panel()
	if map_area and map_area.has_method("clear_order_selection"):
		map_area.clear_order_selection()
	if map_area and map_area.has_method("set_order_group"):
		map_area.set_order_group(_order_group)
	_render_order_strip()
	_ui6_mark_selected()   # Session UI-6: a group is no one chip's
	AudioManager.play("select")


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


func _directive_show_reading(serial: int, placeholder: Dictionary) -> void:
	"""The list is slow to come: the card stands on "reading" meanwhile."""
	if serial != _directive_serial or serial != _directive_waiting or _order_card_open() \
			or _is_modal_dialog_open():
		return
	order_card.open_directive(placeholder, _order_card_avoid())
	_update_war_panel_visibility()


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


func _directive_reply(response, typed_line: String = "") -> bool:
	"""Row IC, directives: a reply that is the LIST of an order to several
	corps (`directive`, and no `group` — nothing was carried out) opens the
	card; True when it did. Its message — a list drawn again because the one
	answered no longer held — is said in the log and above the rows."""
	if not (response is Dictionary):
		return false
	var listing = (response as Dictionary).get("directive", null)
	if not (listing is Dictionary) or (listing as Dictionary).is_empty() \
			or (response as Dictionary).get("group") is Dictionary or order_card == null:
		return false
	_directive_card_typed = typed_line   # a Cancel puts the typed line back
	var note := str((response as Dictionary).get("message", "")).strip_edges()
	if note != "":
		add_output("[color=#" + Utils.COLOR_WARNING + "]" + note + "[/color]")
	_directive_serial += 1
	order_card.open_directive(listing, _order_card_avoid(), note)
	_update_war_panel_visibility()
	return true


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


func directive_report() -> Dictionary:
	"""The list on the card — read by the CC harness and the instrument."""
	if order_card == null or not order_card.has_method("directive_report"):
		return {}
	return order_card.directive_report()


func _ic_names_line(keys: Array) -> String:
	"""The roster keys as a list of names the server reads ("Ney, Davout and Soult")."""
	var names: Array = []
	for key in keys:
		names.append(str(key))
	if names.size() <= 1:
		return "".join(PackedStringArray(names))
	return ", ".join(PackedStringArray(names.slice(0, names.size() - 1))) + " and " + str(names[-1])


func _build_order_strip() -> void:
	"""The selection's status strip — what each click will do and the ETA
	bands' legend — centred over the map's controls at the bottom of the HUD
	band. It takes no mouse (the map beneath it stays clickable)."""
	_order_strip = PanelContainer.new()
	_order_strip.name = "OrderStrip"
	_order_strip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	# Session UI (November 11, 2026): the gilt frame, the smallest weight.
	var style := Utils.gilt_frame(Color(0.08, 0.07, 0.06, 0.9), Color(Utils.UI_GOLD, 0.75),
			Utils.FRAME_HAIRLINE, 12.0)
	style.content_margin_top = 6.0
	style.content_margin_bottom = 6.0
	_order_strip.add_theme_stylebox_override("panel", style)
	_order_strip_label = RichTextLabel.new()
	_order_strip_label.name = "OrderStripText"
	_order_strip_label.bbcode_enabled = true
	_order_strip_label.scroll_active = false
	_order_strip_label.autowrap_mode = TextServer.AUTOWRAP_OFF
	_order_strip_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_order_strip.add_child(_order_strip_label)
	_order_strip.visible = false
	add_child(_order_strip)
	_order_strip.resized.connect(_queue_fit_map_controls)


func order_strip_text() -> String:
	"""The strip's words, plain — read by the CC harness.

	Session UI-6: the selection card stands in the strip's place and shows
	these words as its hint; the strip's label still carries them (the strip
	itself stays hidden while the card stands)."""
	if _order_strip_label == null or _ui6_selection_surface() == null:
		return ""
	return _order_strip_label.get_parsed_text()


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


func _render_order_strip() -> void:
	if _order_strip == null:
		return
	if _order_marshal == "" and _order_group.size() < 2:
		_order_strip.visible = false
		_ui6_hide_selection_card()   # Session UI-6: the card goes with the selection
		_queue_fit_map_controls()
		return
	if _order_group.size() >= 2:
		_show_order_strip(_group_strip_text())
		return
	var text := ORDER_STRIP_HINT
	var proving_ts = _marshal_entry(_order_marshal).get("tactical_state", {})
	var proving = proving_ts.get("trial", {}) if proving_ts is Dictionary else {}
	if proving is Dictionary and not (proving as Dictionary).is_empty():
		_show_order_strip(ORDER_STRIP_TRIAL_HINT)
		return
	if _order_reach.is_empty():
		text += "\n[color=#" + Utils.COLOR_INFO + "]Reading his roads…[/color]"
	elif not bool(_order_reach.get("ok", false)):
		var why := str(_order_reach.get("refusal", "")).strip_edges()
		if why == "":
			why = str(_order_reach.get("message", "")).strip_edges()
		text += "\n[color=#" + Utils.COLOR_WARNING + "]No march today — " + why + "[/color]"
	else:
		var legend := ""
		if map_area and map_area.has_method("order_band_legend_bbcode"):
			legend = str(map_area.order_band_legend_bbcode()) + "   "
		var reach = _order_reach.get("reach", {})
		var count: int = reach.size() if reach is Dictionary else 0
		# Row PW: the two prices, said — a move within his reach, a march beyond it.
		var move_ap := -1
		if reach is Dictionary:
			for dest in reach:
				var reach_row = reach[dest]
				if reach_row is Dictionary and str(reach_row.get("kind", "")) == "move":
					move_ap = int(reach_row.get("ap", 1))
					break
		# The card stands on the map: its words are kept to what the colours
		# mean and the two prices (the count of provinces told him nothing).
		var prices := "a march costs " + Utils.plural(int(_order_reach.get("ap", 0)), "action")
		var march_refusal := str(_order_reach.get("march_refusal", "")).strip_edges()
		if march_refusal != "":
			prices = "this turn: " + Utils.plural(maxi(move_ap, 1), "action") \
				+ " · no longer march today — " + march_refusal
		elif move_ap >= 0:
			# Row PW part 3: said as a sentence ("this turn: 1 action · further off: 1 action" was two labels).
			prices = "a province he reaches this turn costs " + Utils.plural(move_ap, "action") \
				+ " · a longer march costs " + Utils.plural(int(_order_reach.get("ap", 0)), "action")
		if count <= 0:
			prices = "no province on his roads"
		text += "\n" + legend + "[color=#" + Utils.COLOR_INFO + "]" + prices + "[/color]"
	_show_order_strip(text)


func _group_strip_text() -> String:
	"""CC-5: the group's strip — who is in it, what a click does, and what a
	march for all of them costs against the pool (each man's own price,
	`tactical_state.order_prices.march`, the executor's)."""
	var names := PackedStringArray()
	var total := 0
	for key in _order_group:
		names.append(Utils.humanize_entity_name(str(key)))
		var ts = _marshal_entry(str(key)).get("tactical_state", {})
		var prices = ts.get("order_prices", {}) if ts is Dictionary else {}
		total += int(prices.get("march", 0)) if prices is Dictionary else 0
	var text := ("[b]" + ", ".join(names) + "[/b] — " + str(_order_group.size())
		+ " corps selected — click a province: march together · Ctrl-click a marshal: add or drop him · Esc cancels")
	# Row IC, directives: "up to" — a province next door is each man's one-action
	# move on the click road; the list names each corps' order and price first.
	text += ("\n[color=#" + Utils.COLOR_INFO + "]A march for them all costs up to " + Utils.plural(total, "action")
		+ " of " + str(actions_remaining) + " in hand · the list names each corps' order and price first[/color]")
	return text


func _show_order_strip(text: String) -> void:
	_order_strip_label.text = text
	# Session UI-6: the selection card carries the words in the strip's place
	# (a hidden HUD hides it with the rest — H).
	if _hud_hidden or _ui6_show_selection_card(text):
		_order_strip.visible = false
		if _hud_hidden:
			_ui6_hide_selection_card()
		_queue_fit_map_controls()
		return
	# The strip's two lines, measured (no `fit_content`: UXR-2's scroll rule
	# keeps unbounded text out of a panel's minimum) — unwrapped, so their
	# own widths, laid out on a wide line first.
	_order_strip_label.size = Vector2(4096.0, _order_strip_label.size.y)
	_order_strip_label.custom_minimum_size = Vector2(
		float(_order_strip_label.get_content_width()), float(_order_strip_label.get_content_height()))
	_order_strip.visible = true
	_queue_fit_map_controls()


func _fit_order_strip() -> void:
	"""The strip's place: centred over the map's controls, clear of the
	command window, clamped inside the HUD band.

	Session UI-6: on the compact view, over the slim bar (and its open log) —
	the room right of the bar is the map controls' (`_hud_desk_rect`). The
	selection card stands in the strip's slot (`_ui6_selection_surface`); in
	the columns' layout it docks at the foot of the right wing instead."""
	var surface: Control = _ui6_selection_surface()
	if surface == null:
		return
	if _ui6_dock_card_in_wing(surface):
		return
	if _pw_dock_card_beside_the_window(surface):
		return
	var band := Utils.hud_band(size)
	var cs := surface.get_combined_minimum_size()
	var anchor_x := (band.x + band.y) / 2.0
	var bottom := size.y - Utils.HUD_MARGIN
	if map_controls != null and is_instance_valid(map_controls) and map_controls.visible:
		anchor_x = map_controls.position.x + map_controls.size.x / 2.0
		bottom = map_controls.position.y - Utils.HUD_MARGIN
	var x := floorf(anchor_x - cs.x / 2.0)
	var desk := _hud_desk_rect()
	if _ui5_bar_mode() and desk.size.x > 0.0:
		x = floorf(desk.position.x + (desk.size.x - cs.x) / 2.0)
		bottom = desk.position.y - Utils.HUD_MARGIN
	elif bottom_left_ui != null and bottom_left_ui.visible:
		x = maxf(x, bottom_left_ui.get_global_rect().end.x + Utils.HUD_MARGIN)
	x = clampf(x, band.x + Utils.HUD_MARGIN, maxf(band.x + Utils.HUD_MARGIN, band.y - Utils.HUD_MARGIN - cs.x))
	# Session UI-6: never under the top bar (the bar's open log can stand tall).
	var top_floor := TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + Utils.HUD_MARGIN
	surface.position = Vector2(x, maxf(top_floor, bottom - cs.y))
	surface.size = cs


func _pw_dock_card_beside_the_window(surface: Control) -> bool:
	"""Row PW (November 18, 2026 — the first playtest: "clicking on genral and
	sending them somewhere is bad ux"). The selection card stood centred over
	the map's controls — on the player's own screen (5120x1440 at 1.8) that is
	the MIDDLE of the map, on top of the selected corps and the provinces round
	him: the very ground the next click is meant for. It now stands in the
	map's bottom-left corner, against the command window (where his chip was
	pressed), and above the map controls' row only where it would cross them.
	False on the compact view's slim bar (its own layout) and with the command
	window hidden — the old slot is kept there."""
	if surface == null or surface != _selection_card or _ui5_bar_mode():
		return false
	if bottom_left_ui == null or not bottom_left_ui.visible:
		return false
	var term: Rect2 = bottom_left_ui.get_global_rect()
	var cs: Vector2 = surface.get_combined_minimum_size()
	var x: float = term.end.x + Utils.HUD_MARGIN
	var bottom: float = size.y - Utils.HUD_MARGIN
	if map_controls != null and is_instance_valid(map_controls) and map_controls.visible:
		var mc: Rect2 = map_controls.get_global_rect()
		if x + cs.x > mc.position.x - Utils.HUD_MARGIN and x < mc.end.x + Utils.HUD_MARGIN:
			bottom = mc.position.y - Utils.HUD_MARGIN
	var top_floor: float = TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + Utils.HUD_MARGIN
	if x + cs.x > size.x - Utils.HUD_MARGIN:
		return false     # no room beside the window: the centred slot
	surface.position = Vector2(x, maxf(top_floor, bottom - cs.y))
	surface.size = cs
	return true


func _on_map_dismiss_requested():
	"""Right-click or open-water click on the map — put the panel away (and,
	CC-3, let a selected corps go). Session UI-6: the right-click on nothing
	(no province, no piece — `_on_order_context_requested` takes the rest)."""
	_clear_order_selection()
	if region_panel and region_panel.visible:
		region_panel.close_panel()


# ── NUI "The Admiralty on the Map" (September 23, 2026) ──
# Three doors, one room: a fleet piece, a sea crossing and the top bar's
# Admiralty chip all open THE ADMIRALTY — the ledger's own book 7 — never a
# second naval surface. The chip's data rides every map refresh.

func _update_admiralty_chip(overlay) -> void:
	if top_bar == null or not top_bar.has_method("update_admiralty"):
		return
	var summary = overlay.get("player_summary", {}) if overlay is Dictionary else {}
	top_bar.update_admiralty(summary if summary is Dictionary else {})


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


func _fetch_march_quotes(region: String) -> void:
	"""CC-2 "March here": ask the backend for the panel's click orders — a
	read-only GET on the request queue (it runs no command and pops no
	popup). The answer is handed back with the province it was asked for, so
	the panel can drop one that arrives after the player moved on."""
	if region == "" or api_client == null or not api_client.has_method("get_march_quotes"):
		return
	api_client.get_march_quotes(region, func(response): _on_march_quotes(region, response))


func _on_march_quotes(region: String, response) -> void:
	if region_panel != null and region_panel.has_method("set_march_quotes"):
		region_panel.set_march_quotes(region, response)


func _on_region_panel_command_result(response):
	_chip_command_in_flight = false
	_on_command_result(response)
	if not _is_modal_dialog_open():
		_day_word_sent = false   # BA-3: a day's order that took no answer leaves no claim on the next table
	if region_panel and region_panel.has_method("refresh_if_open"):
		region_panel.refresh_if_open()


func _on_region_negotiate_requested(nation: String):
	"""[Negotiate with X] on a foreign province — close the panel, open the
	F1 wizard at that court."""
	if region_panel:
		region_panel.close_panel()
	_on_ledger_open_diplomacy_for(nation)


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


# ════════════════════════════════════════════════════════════════════════════
# WAR STATUS PANEL (N4)
# ════════════════════════════════════════════════════════════════════════════

func _update_war_panel_visibility():
	"""N4i: Hide HUD when screens/modals open, show when wars exist."""
	var should_show = (
		not _is_screen_open()
		and not _is_modal_dialog_open()
		and _has_active_wars
	)
	if war_status_panel:
		war_status_panel.visible = should_show and not _hud_hidden   # Session UI-5: H hides it
	if not should_show and war_detail_popup:
		war_detail_popup.hide()
	# UI-6: the Region Action Panel follows the same rule — never over a
	# screen or a modal.
	if region_panel and region_panel.visible and (_is_screen_open() or _is_modal_dialog_open()):
		region_panel.close_panel()
	if notification_bar and notification_bar.has_method("set_suspended"):
		# Session UI-4 (November 12, 2026): the rail stands aside for a
		# covering screen too, as the war HUD does — the books (62 % of the
		# width since Session UI-3, layer 50) reach under its corner at
		# 1600 x 900, where it hid a book's close button. A screen pinned at
		# the Side Desk is not a covering one: the rail stays beside it.
		notification_bar.set_suspended(_is_modal_dialog_open() or _is_screen_open() or _hud_hidden)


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

func _on_tutorial_suggest_command(cmd: String) -> void:
	"""POSITION 7: the tutor chip FILLS the command line — the player presses
	Enter themselves (muscle memory for a typed-command game). It never
	sends. Respects the shared chip latch: filling cannot double-send, but it
	must not clobber the line while a chip command is mid-flight."""
	if cmd.is_empty() or _chip_command_in_flight or not command_input.editable:
		return
	# CC-0: never over what the player is typing — the order waits beside
	# the line instead (a dispatch TODAY chip used to wipe a half-typed order).
	var typed: String = command_input.text.strip_edges()
	if typed != "" and typed != cmd:
		_offer_beside_line(cmd, true)
		return
	command_input.text = cmd
	command_input.caret_column = cmd.length()
	command_input.grab_focus()
	_readback_sync()   # Session UI-6: the filled line is read (a code write emits no text_changed)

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


func _on_first_open_seen(screen: String) -> void:
	"""S14d (docs/TABLE_LESSON_SPEC.md §3): a surface drew its first-open line.
	The wizard and the popups own no api_client, so they say so on a signal and
	the acknowledgement goes out through the one request queue, once per
	screen per world (`api_client.note_first_open`)."""
	if api_client and api_client.has_method("note_first_open"):
		api_client.note_first_open(screen)


func _on_new_game_result(response):
	"""Handle fresh-campaign hydration from backend."""
	if response.success:
		_apply_world_swap_response(response, "New campaign ready.")
	else:
		set_input_enabled(true)
		add_output("[color=#" + Utils.COLOR_ERROR + "]New campaign failed: " + str(response.get("message", "Unknown error")) + "[/color]")
		add_output("")
		command_input.grab_focus()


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


func _install_suggestion_row() -> void:
	"""One RichTextLabel, inside the terminal's OWN VBox, above the input.

	NOT a CanvasLayer. `BottomLeftUI` is a plain PanelContainer at the scene
	root, so every CanvasLayer >= 25 (war HUD 25, region panel 26, screens 50,
	top bar 75) would draw over a popup placed here — and a surface authored
	at a fixed size is exactly what IQ-10 found breaking at Interface Scale
	2.0. A child of the terminal's own layout reflows with the panel the
	player can already resize, and inherits `content_scale_factor` by
	construction rather than by a clamp.
	"""
	if _suggestion_row != null or not COMPLETIONS_ACTIVE:
		return
	var input_row := command_input.get_parent()
	if input_row == null:
		return
	var layout := input_row.get_parent()
	if layout == null:
		return
	_suggestion_row = RichTextLabel.new()
	_suggestion_row.name = "CompletionRow"
	_suggestion_row.bbcode_enabled = true
	_suggestion_row.fit_content = true
	_suggestion_row.scroll_active = false
	# CC-1: each offer is a link — a click takes it exactly as Tab does
	# (fills the line, never sends).
	_suggestion_row.mouse_filter = Control.MOUSE_FILTER_STOP
	_suggestion_row.meta_underlined = false
	_suggestion_row.meta_clicked.connect(_on_suggestion_meta_clicked)
	# CX3-R8. The row took no font override, so it inherited the theme's
	# RichTextLabel 16 while the terminal's own prose is 11 and the line it
	# completes is 12 — measured off the live nodes, capitals 21px against
	# 14px and 16px, half again as tall as the game's prose. A suggestion is
	# an aside, and it now matches the line it is completing.
	# UXR-1 (October 9, 2026): the floor lifted the command line to the
	# theme's 16. UXR-2 (October 12, 2026): so the row takes NO override —
	# the theme's RichTextLabel 16 is the LineEdit's 16, one source for both
	# (the driven pin `test_cx7_predictor_driven` holds the two equal).
	_suggestion_row.visible = false
	layout.add_child(_suggestion_row)
	layout.move_child(_suggestion_row, input_row.get_index())
	# Session UI-6 (N6): the readback row, right after it — next to the line.
	_ui6_install_readback_row(layout, input_row)


func _own_marshal_names() -> Array:
	var out := []
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for name in marshals.keys():
			out.append(Utils.humanize_entity_name(str(name)))
	out.sort()
	return out


func _enemy_rows() -> Array:
	"""[[shown name, province]] for every visible corps France is AT WAR
	with. Fog-honest by construction: `game_state.enemies` is the
	fog-filtered payload, and the completer keeps no roster of its own.
	CX-R2: that dict holds EVERY foreign corps — France's Bavarian ally and
	neutral Prussia included — and `attack` is an order, not a declaration,
	so only `at_war_with_player` (the executor's own `is_at_war`) is kept."""
	var rows := []
	var enemies = _last_game_state.get("enemies", {})
	if enemies is Dictionary:
		for name in enemies.keys():
			var row = enemies[name]
			if row is Dictionary and bool(row.get("at_war_with_player", false)):
				rows.append([Utils.humanize_entity_name(str(name)),
					str(row.get("location", ""))])
	return rows


func _region_names() -> Array:
	"""Every province NAME. Public by the same rule the question desk states
	for a province's holder — the map already paints all 126 of them. What is
	never offered here is who stands in one."""
	var out := []
	var map_data = _last_game_state.get("map_data", {})
	if map_data is Dictionary:
		for name in map_data.keys():
			out.append(str(name))
	out.sort()
	return out


# ── CX-R2: every pool nearest-first, and drawn from the executor's answer ──

func _marshal_key_for(shown: String) -> String:
	"""The payload key of the marshal printed as `shown`."""
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			if Utils.humanize_entity_name(str(key)) == shown:
				return str(key)
	return shown


func _marshal_entry(key: String) -> Dictionary:
	"""His entry on the map (it carries `tactical_state`) with `location`
	added, or {} when he is not on the map — a prisoner, or a marshal on
	administrative duty. Neither takes a field order, so the completer
	offers him none."""
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary) or not marshals.has(key):
		return {}
	var row = marshals[key]
	var where := str(row.get("location", "")) if row is Dictionary else ""
	var map_data = _last_game_state.get("map_data", {})
	if where == "" or not (map_data is Dictionary) or not map_data.has(where):
		return {}
	var region = map_data[where]
	if not (region is Dictionary):
		return {}
	for m in region.get("marshals", []):
		if m is Dictionary and str(m.get("name", "")) == key:
			var entry: Dictionary = m.duplicate()
			entry["location"] = where
			return entry
	return {}


func _completion_topology() -> Dictionary:
	if map_area != null and map_area.has_method("get_region_topology"):
		var topology = map_area.get_region_topology()
		if topology is Dictionary:
			return topology
	return {}


func _link_id(a: String, b: String) -> String:
	return (a + "|" + b) if a < b else (b + "|" + a)


func _closed_crossings() -> Dictionary:
	"""The sea links the navy shuts to us — `naval_overlay.sea_link_verdicts`,
	the crossing verdicts the map already tints (shown = applied). Row FUN,
	FUN-5: every crossing on the map — the straits too — from `crossings`
	when the payload carries it; the tracked list otherwise."""
	var closed := {}
	var overlay = _last_game_state.get("naval_overlay", {})
	if overlay is Dictionary:
		var rows = overlay.get("crossings", [])
		if not (rows is Array) or (rows as Array).is_empty():
			rows = overlay.get("sea_link_verdicts", [])
		for verdict in rows:
			if verdict is Dictionary and not (str(verdict.get("verdict", "")) in _OPEN_CROSSINGS):
				closed[_link_id(str(verdict.get("link_a", "")),
					str(verdict.get("link_b", "")))] = true
	return closed


func _march_distances(origin: String) -> Dictionary:
	"""Steps from `origin` over the provinces a march may enter — our own
	soil and every court in `passable_nations`, through no sea crossing the
	navy shuts: the road the executor's lawful route takes. {} before the
	topology has arrived."""
	var topology := _completion_topology()
	var dist := {}
	if origin == "" or topology.is_empty():
		return dist
	var passable := {}
	for nation in _last_game_state.get("passable_nations", []):
		passable[str(nation)] = true
	var map_data = _last_game_state.get("map_data", {})
	if not (map_data is Dictionary):
		map_data = {}
	var closed := _closed_crossings()
	dist[origin] = 0
	var queue := [origin]
	var head := 0
	while head < queue.size():
		var here: String = queue[head]
		head += 1
		for nxt in topology.get(here, []):
			var name := str(nxt)
			if dist.has(name) or closed.has(_link_id(here, name)):
				continue
			var region = map_data.get(name, {})
			var holder := str(region.get("controller", "")) if region is Dictionary else ""
			if holder != "" and not passable.has(holder):
				continue
			dist[name] = int(dist[here]) + 1
			queue.append(name)
	return dist


func _plain_distances(origin: String) -> Dictionary:
	"""Steps from `origin` over every road on the map — how `world.get_distance`
	measures scouting range and the danger a retreat needs. {} before the
	topology has arrived."""
	var topology := _completion_topology()
	var dist := {}
	if origin == "" or topology.is_empty():
		return dist
	dist[origin] = 0
	var queue := [origin]
	var head := 0
	while head < queue.size():
		var here: String = queue[head]
		head += 1
		for nxt in topology.get(here, []):
			var name := str(nxt)
			if not dist.has(name):
				dist[name] = int(dist[here]) + 1
				queue.append(name)
	return dist


func _nearest_first(rows: Array, dist: Dictionary) -> Array:
	"""`rows` = [[shown, province]] → the shown names, nearest province
	first, then alphabetically. A row whose province `dist` never reached is
	dropped — no road leads there. With no distances at all (the topology
	has not arrived) the rows come back alphabetically, unjudged."""
	var ranked := []
	for row in rows:
		var place := str(row[1])
		if dist.is_empty():
			ranked.append([0, str(row[0])])
		elif dist.has(place):
			ranked.append([int(dist[place]), str(row[0])])
	ranked.sort_custom(func(a, b): return a[0] < b[0] or (a[0] == b[0] and a[1] < b[1]))
	var out := []
	for row in ranked:
		out.append(row[1])
	return out


func _enemy_offers(origin: String) -> Array:
	"""Enemies France is at war with, nearest to `origin` first over the road
	a march may take; one no lawful road reaches is not offered."""
	return _nearest_first(_enemy_rows(), _march_distances(origin))


func _marshal_offers(origin: String, except_key: String) -> Array:
	"""Our other marshals ON THE MAP (a prisoner can be neither supported nor
	awaited), nearest to `origin` first over the road a march may take."""
	var rows := []
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			var name := str(key)
			if name == except_key or _marshal_entry(name).is_empty():
				continue
			# Where the payload says he is — a prisoner is still somewhere
			# (his captor's capital), so it is the map entry above, not the
			# distance below, that leaves him out.
			var row = marshals[key]
			var where := str(row.get("location", "")) if row is Dictionary else ""
			rows.append([Utils.humanize_entity_name(name), where])
	return _nearest_first(rows, _march_distances(origin))


func _province_offers(slot: String, entry: Dictionary, march: Dictionary,
		plain: Dictionary) -> Array:
	"""The province pools. `march` / `plain` are the distances from where he
	stands (`_march_distances` / `_plain_distances`)."""
	var here := str(entry.get("location", ""))
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		state = {}
	var rows := []
	match slot:
		"R":
			for name in march.keys():
				if str(name) != here:
					rows.append([str(name), str(name)])
			return _nearest_first(rows, march) if not march.is_empty() else []
		"A":
			# The move executor's own probe (`move_open`), nearest first.
			for name in state.get("move_open", []):
				rows.append([str(name), str(name)])
			return _nearest_first(rows, plain)
		"S":
			var reach := int(state.get("scout_range", 0))
			for name in plain.keys():
				if str(name) != here and int(plain[name]) <= reach:
					rows.append([str(name), str(name)])
			return _nearest_first(rows, plain) if not plain.is_empty() else []
		"H":
			# A detachment is left where the corps stands — never elsewhere.
			# Whether it WILL be left is `garrison_refusal`, read once, by
			# `_verb_open`, like every other gated verb.
			return [here]
	return []


func _in_visible_danger(entry: Dictionary, plain: Dictionary) -> bool:
	"""`retreat` is refused unless an enemy threatens him. The executor's
	test (`world.is_in_danger`) counts corps the player cannot see, so it is
	deliberately NOT shipped — on every response it would say where a hidden
	enemy stands. The completer asks only what the map shows: an enemy at
	war, seen now (a stale sighting is not a position), in his province or
	one march away. It may leave out a retreat the executor would take (a
	hidden threat; cavalry two marches off); it never offers one refused for
	want of danger."""
	var here := str(entry.get("location", ""))
	var enemies = _last_game_state.get("enemies", {})
	if not (enemies is Dictionary):
		return false
	for name in enemies.keys():
		var row = enemies[name]
		if not (row is Dictionary) or not bool(row.get("at_war_with_player", false)):
			continue
		if str(row.get("fog_level", "")) == "stale":
			continue
		var where := str(row.get("location", ""))
		if where == here or (plain.has(where) and int(plain[where]) <= 1):
			return true
	return false


func _verb_open(verb: String, entry: Dictionary, plain: Dictionary) -> bool:
	"""A no-target verb's own gate: its `<verb>_refusal` is empty (the
	executor would take it). A missing field is a closed gate."""
	# CRT-9 (CQ-24): the marshal's STATE first — the one probe
	# (`tactical_state.order_refusals`) the chips read too. A fortified
	# man is offered no `move to`, a drill-locked man no order at all, a
	# routed man no `attack` / `march to` / `scout`, and nobody an order
	# the turn's actions cannot pay for.
	if not _state_open(verb, entry):
		return false
	if verb == "retreat":
		return _in_visible_danger(entry, plain)
	if not _VERB_GATE_FIELD.has(verb):
		return true
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		return false
	return str(state.get(_VERB_GATE_FIELD[verb], "-")) == ""


# CRT-9: the completer's verbs, keyed to the probe's (`state_probe.VERBS`).
const _STATE_PROBE_VERB := {
	"attack": "attack", "march to": "march", "move to": "move",
	"scout": "scout", "fortify": "fortify", "unfortify": "unfortify",
	"drill": "drill", "defend": "defend", "hold": "hold",
	"retreat": "retreat", "support": "support", "follow": "follow",
	"garrison": "garrison",
}


func _state_open(verb: String, entry: Dictionary) -> bool:
	"""CRT-9 (CQ-24): false when the marshal's state or the turn's actions
	refuse `verb` (`tactical_state.order_refusals`); a missing map is open
	(an older payload — the verb's own gate still decides)."""
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		return true
	var refusals = state.get("order_refusals", {})
	if not (refusals is Dictionary):
		return true
	return str(refusals.get(str(_STATE_PROBE_VERB.get(verb, verb)), "")) == ""


func _starts_with_ci(text: String, prefix: String) -> bool:
	return text.to_lower().begins_with(prefix.to_lower())


func _build_completions(typed: String) -> Array:
	"""History first, then the slot the prefix says the player is in."""
	if not COMPLETIONS_ACTIVE:
		return []
	var prefix := typed
	var out := []
	var seen := {}
	# CC-0: an order offered beside the line, and a draft parked for it, head
	# the row whatever is typed — the row is rebuilt every keystroke, and an
	# offer that vanished on the next key would be an overwrite by delay.
	for held in [_offered_command, _parked_draft]:
		var h := str(held)
		if h != "" and h != typed and not seen.has(h.to_lower()):
			seen[h.to_lower()] = true
			out.append(h)
	if prefix.strip_edges() == "":
		# Row PW part 3: an empty line asked for ideas (Tab, or a click on it)
		# offers what the typed line is best at — never over an offer held.
		if out.is_empty() and _line_ideas_wanted:
			return _pw3_line_ideas()
		return out

	# 1. What this player has already sent — 86% of the archive is exact
	#    repeats, so a past command is the likeliest next one, and it costs
	#    nothing to keep. UI6-X1: only the lines today's board can stand
	#    behind (a fogged name withholds its line).
	var remembered := _history_safe_lines()
	for i in range(remembered.size() - 1, -1, -1):
		var past := str(remembered[i])
		if _starts_with_ci(past, prefix) and not seen.has(past.to_lower()):
			seen[past.to_lower()] = true
			out.append(past)
			if out.size() >= MAX_SUGGESTIONS:
				return out

	# 2. The grammar. `<Marshal>, <verb> <target>` — find which slot we are
	#    in and complete only that one.
	var comma := prefix.find(",")
	if comma < 0:
		_add_addressee_or_bare(prefix, out, seen)
	else:
		var who := prefix.substr(0, comma).strip_edges()
		var rest := prefix.substr(comma + 1).strip_edges()
		var marshals := _own_marshal_names()
		var matched := ""
		for name in marshals:
			if str(name).to_lower() == who.to_lower():
				matched = str(name)
				break
		if matched == "":
			_add_addressee_or_bare(prefix, out, seen)
		else:
			_add_verb_or_target(matched, rest, prefix, out, seen)
	return out


func _add_addressee_or_bare(prefix: String, out: Array, seen: Dictionary) -> void:
	for name in _own_marshal_names():
		var line := str(name) + ", "
		if _starts_with_ci(line, prefix) and not seen.has(line.to_lower()):
			seen[line.to_lower()] = true
			out.append(line)
			if out.size() >= MAX_SUGGESTIONS:
				return
	for entry in _BARE_COMMANDS:
		var bare := str(entry[0])
		if _starts_with_ci(bare, prefix) and not seen.has(bare.to_lower()):
			seen[bare.to_lower()] = true
			out.append(bare)
			if out.size() >= MAX_SUGGESTIONS:
				return


func _is_region_name(name: String) -> bool:
	return _canonical_region(name) != ""


func _canonical_region(name: String) -> String:
	"""The province's own spelling for a case-insensitive match, or ""."""
	var wanted := name.strip_edges().to_lower()
	if wanted == "":
		return ""
	for region in _region_names():
		if str(region).to_lower() == wanted:
			return str(region)
	return ""


func _continuation_head(after: String) -> String:
	"""The head order's own target — the words before the first `then` /
	`until` / `for`, which may be none (`hold until …` holds where he
	stands). CX-R2: the cut used to look for " until" WITH its leading space,
	and `strip_edges` had already removed it, so the moment the player typed
	the word the continuation was built for — `Ney, hold until ` — every
	offer vanished (the head read as a province called "until")."""
	var kept := []
	for word in after.split(" ", false):
		if str(word).to_lower() in ["then", "until", "for"]:
			break
		kept.append(word)
	return " ".join(kept)


func _add_continuations(marshal: String, rest: String, out: Array,
		seen: Dictionary) -> void:
	"""CR-7-7: offer `then attack <E>` after a complete march, and the
	hold's `until <M> arrives` / `for 3 turns` / `until relieved` after a
	complete hold. Only when the head's own target is a real province name
	(or the hold names none), so nothing is offered on a half-typed target."""
	var typed := marshal + ", " + rest
	# CX-R2: the head must be a march his road reaches (a two-step order
	# whose first step is refused is refused whole), the attack is drawn
	# nearest the DESTINATION, and the awaited marshal nearest the ground
	# being held.
	var key := _marshal_key_for(marshal)
	var here := str(_marshal_entry(key).get("location", ""))
	var reach := _march_distances(here)
	for entry in _CONTINUATIONS:
		var verb := str(entry[0])
		var cont := str(entry[1])
		var slot := str(entry[2])
		if not (_starts_with_ci(rest, verb + " ") or rest.to_lower() == verb):
			continue
		# CRT-9 (CQ-24): a two-step order whose head his state refuses is
		# refused whole (`march to` reads the probe's `march`).
		var head_entry := _marshal_entry(key)
		if not head_entry.is_empty() and not _state_open(
				"march to" if verb == "move to" else verb, head_entry):
			continue
		var after := rest.substr(verb.length()).strip_edges()
		var head_target := _continuation_head(after)
		var base := ""
		var ground := here
		if verb == "hold":
			if head_target != "" and not _is_region_name(head_target):
				continue
			if head_target != "":
				ground = _canonical_region(head_target)
				if ground != here and not reach.has(ground):
					continue
			base = marshal + ", hold" + ("" if head_target == "" else " " + ground)
		else:
			if not _is_region_name(head_target):
				continue
			ground = _canonical_region(head_target)
			if ground == here or not reach.has(ground):
				continue
			base = marshal + ", " + verb + " " + ground
		var lines := []
		if slot == "E":
			for enemy in _enemy_offers(ground):
				lines.append(base + " " + cont + " " + str(enemy))
		elif slot == "M":
			for name in _marshal_offers(ground, key):
				lines.append(base + " " + cont + " " + str(name) + " arrives")
		else:
			lines.append(base + " " + cont)
		for line in lines:
			var full := str(line)
			if not _starts_with_ci(full, typed):
				continue
			if seen.has(full.to_lower()):
				continue
			seen[full.to_lower()] = true
			out.append(full)
			if out.size() >= MAX_SUGGESTIONS:
				return


func _add_verb_or_target(marshal: String, rest: String, _prefix: String,
		out: Array, seen: Dictionary) -> void:
	# CX3-R12: `_prefix` is unused ON PURPOSE. The verdict measured that
	# filtering by it, as the sibling `_add_addressee_or_bare` does, ships a
	# P2: this branch NORMALISES the player's spacing ("Ney,attack " offers
	# "Ney, attack Mack"), and the canonical line is never a completion of
	# the line as typed — wired, 1,016 of 1,486 measured lines went silent.
	# CX-R2: a marshal not on the map (a prisoner, or on administrative
	# duty) takes no field order — offer him none.
	var key := _marshal_key_for(marshal)
	var entry := _marshal_entry(key)
	if entry.is_empty():
		return
	_add_continuations(marshal, rest, out, seen)
	if out.size() >= MAX_SUGGESTIONS:
		return
	var here := str(entry.get("location", ""))
	var march := _march_distances(here)
	var plain := _plain_distances(here)
	for row in _MARSHAL_VERBS:
		var verb := str(row[0])
		var slot := str(row[1])
		# CX-R2: the pool, drawn once, decides both halves — a verb whose
		# pool is empty, or whose own gate is shut, is not offered at all.
		var pool: Array = []
		if slot == "E":
			pool = _nearest_first(_enemy_rows(), march)
		elif slot == "M":
			pool = _marshal_offers(here, key)
		elif slot != "":
			pool = _province_offers(slot, entry, march, plain)
		var offered := (_verb_open(verb, entry, plain)
			and (slot == "" or not pool.is_empty()))
		if not _starts_with_ci(rest, verb):
			# Still typing the verb.
			if offered and _starts_with_ci(verb, rest):
				var line := marshal + ", " + verb + ("" if slot == "" else " ")
				if not seen.has(line.to_lower()):
					seen[line.to_lower()] = true
					out.append(line)
					if out.size() >= MAX_SUGGESTIONS:
						return
			continue
		if slot == "" or not offered:
			continue
		# The verb is typed — complete its TARGET, nearest first.
		var tail := rest.substr(verb.length()).strip_edges()
		for candidate in pool:
			if tail != "" and not _starts_with_ci(str(candidate), tail):
				continue
			var full := marshal + ", " + verb + " " + str(candidate)
			if seen.has(full.to_lower()):
				continue
			seen[full.to_lower()] = true
			out.append(full)
			if out.size() >= MAX_SUGGESTIONS:
				return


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


func _pw3_line_ideas() -> Array:
	var out: Array = []
	var who_key: String = _order_marshal
	if who_key == "":
		var idle := _idle_marshals()
		if not idle.is_empty():
			who_key = str(idle[0])
	var who := ""
	var origin := ""
	if who_key != "" and not _marshal_entry(who_key).is_empty():
		who = Utils.humanize_entity_name(who_key)
		origin = str(_marshal_entry(who_key).get("location", ""))
	var foes: Array = _enemy_offers(origin) if origin != "" else []
	var foe := str(foes[0]) if not foes.is_empty() else ""
	if who != "":
		out.append("what can %s do?" % who)
		if foe != "":
			out.append("what if %s attacks %s?" % [who, foe])
	out.append("what now?")
	out.append(("where is %s?" % foe) if foe != "" else "who is my best general?")
	return out


func _pw3_want_line_ideas() -> void:
	"""Tab on an empty line, or a click on it: the ideas stand until the line
	is typed into, sent, or let go."""
	if not COMPLETIONS_ACTIVE or command_input == null or not command_input.editable:
		return
	if command_input.text.strip_edges() != "":
		return
	_line_ideas_wanted = true
	_refresh_suggestions()


func _pw3_drop_line_ideas() -> void:
	if _line_ideas_wanted:
		_line_ideas_wanted = false
		if command_input != null and command_input.text.strip_edges() == "":
			_refresh_suggestions()


func _refresh_suggestions() -> void:
	if not COMPLETIONS_ACTIVE or _suggestion_row == null:
		return
	_suggestions = _build_completions(command_input.text)
	_suggestion_index = 0
	_render_suggestions()


func _render_suggestions() -> void:
	if _suggestion_row == null:
		return
	if _suggestions.is_empty():
		_suggestion_row.visible = false
		_suggestion_row.text = ""
		return
	# Session UI-6 (the readers: "a dense line of five whole sentences"): the
	# words every offer shares print dim and each offer's own tail in gold, so
	# the eye lands on what differs; the highlighted offer stands in brackets,
	# its tail the brightest. The offered lines, their marks and their links
	# are unchanged (the row's theme font is the line's, CX3-R8).
	var shared := _ui6_shared_offer_head()
	var lit_hex: String = Utils.UI_GOLD_BRIGHT.to_html(false)
	var parts := []
	for i in range(_suggestions.size()):
		var line := str(_suggestions[i]).strip_edges()
		# CC-0: mark what is held beside the line — the offer (↳) and the
		# player's own parked draft (↩) — so neither reads as a guess.
		var raw := str(_suggestions[i])
		var mark := ""
		if raw == _offered_command:
			mark = "↳ "
		elif raw == _parked_draft:
			mark = "↩ "
		var head := ""
		var tail := line
		if shared != "" and line.length() > shared.length() and line.begins_with(shared):
			head = line.substr(0, shared.length())
			tail = line.substr(shared.length())
		var shown: String
		if i == _suggestion_index:
			shown = (Utils.bbcode_color("[" + mark, Utils.COLOR_GOLD) + _ui6_dim(head)
				+ Utils.bbcode_color(tail, lit_hex) + Utils.bbcode_color("]", Utils.COLOR_GOLD))
		else:
			shown = _ui6_dim(mark + head) + Utils.bbcode_color(tail, Utils.COLOR_GOLD)
		# IC3-N1's sibling (row FR, Session FR-1): an offer writes into the line —
		# said on its hover, the hint inside the link (the read-back chips' idiom)
		shown = Utils.bb_hint(shown, COMPLETION_FILL_TIP)
		parts.append("[url=sugg:%d]%s[/url]" % [i, shown])   # CC-1: clickable
	var hint := "(Tab)" if _suggestions.size() < 2 else "(Tab · ↓)"
	_suggestion_row.text = ("  " + "   ".join(parts) + "  "
		+ Utils.bbcode_color(hint, Utils.COLOR_INFO))
	_suggestion_row.visible = true


func _cycle_suggestion() -> bool:
	"""Move the highlight to the next offer. CX3-R1."""
	if _suggestions.is_empty():
		return false
	_suggestion_index = (_suggestion_index + 1) % _suggestions.size()
	_render_suggestions()
	return true


func _cycle_suggestion_back() -> bool:
	"""CX3-R6: Shift+Tab — the highlight steps to the previous offer."""
	if _suggestions.is_empty():
		return false
	_suggestion_index = (_suggestion_index - 1 + _suggestions.size()) % _suggestions.size()
	_render_suggestions()
	return true


func _accept_suggestion() -> bool:
	"""Tab takes the highlighted line; Tab again walks the list.

	It NEVER sends. The player still presses Enter, so a completion can no
	more issue an order by itself than the tutorial's suggest chip can — the
	same rule, for the same reason (`tutorial_overlay.gd`: "NEVER sends a
	command … muscle memory for a typed-command game").
	"""
	if not COMPLETIONS_ACTIVE or _suggestions.is_empty():
		return false
	if command_input.text == str(_suggestions[_suggestion_index]):
		_suggestion_index = (_suggestion_index + 1) % _suggestions.size()
	_take_suggestion(_suggestion_index)
	return true


func _take_suggestion(i: int) -> void:
	"""Put offer `i` on the line (Tab, Down-then-Tab, or a click — CC-1).

	CC-0: taking the order held beside the line PARKS the player's draft in
	its place, and taking the parked draft puts the order back beside it — a
	swap, never a loss."""
	var chosen := str(_suggestions[i])
	var before: String = command_input.text
	if before.strip_edges() != "" and before != chosen:
		if chosen == _offered_command:
			_parked_draft = before
			_offered_command = ""
		elif chosen == _parked_draft:
			_offered_command = before
			_parked_draft = ""
	_suggestion_index = i
	command_input.text = chosen
	command_input.caret_column = command_input.text.length()
	_refresh_after_accept()
	_refresh_draft_glow()
	_readback_sync()   # Session UI-6: the taken offer is read


func _refresh_after_accept() -> void:
	"""Re-derive from the newly filled line so the NEXT slot is offered
	immediately — type `ne`, Tab, and the verbs are already there."""
	var kept: String = str(_suggestions[_suggestion_index]) if not _suggestions.is_empty() else ""
	_suggestions = _build_completions(command_input.text)
	_suggestion_index = 0
	for i in range(_suggestions.size()):
		if str(_suggestions[i]) == str(kept):
			_suggestion_index = i
			break
	_render_suggestions()
	_readback_sync()   # Session UI-6: the filled line is read


func _clear_suggestions() -> void:
	_line_ideas_wanted = false   # row PW part 3: the ideas go with the line they stood over
	_suggestions = []
	_suggestion_index = 0
	_render_suggestions()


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


func _ui5_overlay_open() -> bool:
	return (codex != null and codex.is_open()) or (save_dialog != null and save_dialog.visible)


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


func _on_pause_menu_closed() -> void:
	"""A key may have been rebound in Settings: the (L) labels follow. Row FUN,
	FUN-4: and "Show every system from the first turn" may have been turned —
	what sleeps is shown or hidden again at once."""
	if top_bar and top_bar.has_method("refresh_key_hints"):
		top_bar.refresh_key_hints()
	_fun4_apply_wake()
	_fun4_rail_wake(true)


# ── Hide-HUD (F03) ──────────────────────────────────────────────────────────

func _ui5_toggle_hud() -> void:
	_hud_hidden = not _hud_hidden
	if _hud_hidden:
		if command_input.has_focus():
			command_input.release_focus()
		_hud_was_minimized = restore_button != null and restore_button.visible
		_hud_region_was_open = region_panel != null and region_panel.visible
		bottom_left_ui.visible = false
		if resize_grip:
			resize_grip.visible = false
		if restore_button:
			restore_button.visible = false
		if _busy_chip != null:
			_busy_chip.visible = false
		if region_panel and region_panel.visible:
			region_panel.hide()
		ToastLayer.say("HUD hidden — press " + Keys.key_name("hide_hud") + " to bring it back", "command")
	else:
		if _hud_was_minimized:
			if restore_button:
				restore_button.visible = true
		else:
			bottom_left_ui.visible = true
			if resize_grip:
				resize_grip.visible = true
		if _hud_region_was_open and region_panel:
			region_panel.show()
		_reposition_after_layout()
		_ui5_busy_sync(_input_open)
	_update_war_panel_visibility()
	# Session UI-6: the 32:9 wing and the selection card stand aside with the HUD.
	_ui6_fit_right_wing()
	_render_order_strip()
	_ic_queue_fit_card()   # row IC: and the desk's card (its fit pushes the names' avoid rects)
	_fun4_queue_fit_strip()   # Row FUN, FUN-4: and the strip (in the bar layout no card signal fires)
	_push_map_label_avoid_rects()
	_queue_fit_map_controls()


# ── the busy chip ───────────────────────────────────────────────────────────

func _ui5_build_busy_chip() -> void:
	"""One chip, a child of the root (so it scales with Interface Scale), stood
	just above the command window's top edge — never over its input line."""
	_busy_chip = BusyChip.new()
	add_child(_busy_chip)


func _ui5_place_busy_chip() -> void:
	if _busy_chip == null or not is_instance_valid(_busy_chip) or bottom_left_ui == null:
		return
	var rect: Rect2 = bottom_left_ui.get_global_rect()
	var chip_size: Vector2 = _busy_chip.get_combined_minimum_size()
	_busy_chip.size = chip_size
	# Session UI-6: in the column the window is the whole left column — the
	# chip stands at the bottom-left corner of the map's gap instead.
	if _desk_mode_now == "column":
		_busy_chip.global_position = Vector2(Utils.hud_band(size).x + Utils.HUD_MARGIN,
				size.y - Utils.HUD_MARGIN - chip_size.y)
		return
	_busy_chip.global_position = Vector2(rect.position.x + 8.0, maxf(TOP_BAR_RESERVED_PX, rect.position.y - chip_size.y - 4.0))


func _ui5_busy_sync(enabled: bool) -> void:
	"""The one seam every send and every reply passes (set_input_enabled)."""
	if _busy_chip != null:
		if enabled or _campaign_over:
			_ui5_end_turn_out = false
			_ui5_busy_kind = ""
			_busy_chip.hide_busy()
		elif _is_modal_dialog_open():
			# The line is held for a dialog the PLAYER answers (the enemy phase,
			# a report, an objection): nothing is out at the backend — no chip.
			_busy_chip.hide_busy()
		elif not _hud_hidden and bottom_left_ui != null and bottom_left_ui.visible:
			var kind := _ui5_busy_kind
			if kind == "":
				kind = "enemy" if _ui5_end_turn_out else "order"
			_busy_chip.show_busy(kind)
			_ui5_place_busy_chip()
			_ui5_place_busy_chip.call_deferred()


# ── the compact command window (F03) ────────────────────────────────────────

func _ui5_bar_mode() -> bool:
	"""Session UI-6 (November 13, 2026): the compact view's slim command bar
	stands (the desk in its "bar" form, the HUD shown). One explicit state —
	the bar and its log drawer, `_ui5_log_open` — replaced UI-5's fold, which
	followed the line's focus: a click on the map folded the window under the
	player's hand and a key in the line threw it open again (the F03 readers'
	"the command card covers a third of the map" stood whenever he typed)."""
	return _desk_mode_now == "bar" and Utils.compact_view() and not _hud_hidden \
			and bottom_left_ui != null and bottom_left_ui.visible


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


# ── the map-mode chip ───────────────────────────────────────────────────────

func _ui5_map_mode_name(mode: String) -> String:
	return str(UI5_MAP_MODE_NAMES.get(mode, mode.capitalize()))


func _ui5_current_map_mode() -> String:
	if map_area != null:
		var m = map_area.get("_map_fill_mode")
		if m != null:
			return str(m)
	return "blended"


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


func _ui5_refresh_map_mode_chip(mode: String) -> void:
	if _map_mode_chip != null and is_instance_valid(_map_mode_chip):
		_map_mode_chip.text = _ui5_map_mode_name(mode) + " ▾"
		_queue_fit_map_controls()


func _on_map_mode_chip_pressed() -> void:
	if map_area != null and map_area.has_method("cycle_map_fill_mode"):
		_on_map_mode_changed(map_area.cycle_map_fill_mode())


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


# ── the rest of the pause menu's roads, the camera jumps ────────────────────

func _on_pause_tutorial_requested() -> void:
	_on_tutorial_boot_requested()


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


func _desk_mode() -> String:
	"""The command window's form for this view: "bar" on the compact view
	(under Utils.COMPACT_BELOW logical px tall — Interface Scale 2.0 on a
	900-px screen), "column" where the HUD stands in two full-height columns
	(Utils.hud_columns: a very wide view, HUD width Auto, the map filling the
	width), else "desk"."""
	if Utils.compact_view():
		return "bar"
	if Utils.hud_columns(size).x > 0.0:
		return "column"
	return "desk"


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


func _ui6_apply_desk_mode(mode: String) -> void:
	"""The window's parts for its form — every relayout runs it (each write
	lands only on a change); the marshal row moves only when the form does."""
	var changed := mode != _desk_mode_now
	_desk_mode_now = mode
	var bar := mode == "bar"
	if not bar:
		_ui5_log_open = false
	var header := get_node_or_null(DESK_PATH + "/Header") as Control
	if header != null:
		header.visible = not bar
	var margin := get_node_or_null("BottomLeftUI/MainMargin") as Control
	if margin != null:
		for side in ["margin_left", "margin_top", "margin_right", "margin_bottom"]:
			_ui6_set_constant(margin, side, BAR_MARGIN if bar else DESK_MARGIN)
	var layout := get_node_or_null(DESK_PATH) as Control
	if layout != null:
		_ui6_set_constant(layout, "separation", BAR_SEPARATION if bar else DESK_SEPARATION)
	if output_scroll != null:
		output_scroll.visible = (not bar) or _ui5_log_open
	if diplomacy_button != null:
		diplomacy_button.visible = not bar   # the bar's ⋯ carries the Cabinet
	if _more_button != null:
		_more_button.visible = bar
	if _bar_row != null:
		_bar_row.visible = bar
	if _map_mode_chip != null and is_instance_valid(_map_mode_chip):
		_map_mode_chip.visible = not bar     # M still cycles; the bar's ⋯ names the view
	if changed:
		_ui6_seat_marshal_row(mode)
	_fr1_seat_turn_buttons(mode)   # IC2-N1: the line on a row of its own (desk, column)
	_ic_apply_desk_mode(mode)   # row IC: the desk's lines keep their seat under the header
	_ui6_dress_status_row()
	_ui6_refresh_bar()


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


func _fr1_build_turn_row(layout: Node) -> void:
	var input_row := command_input.get_parent() if command_input != null else null
	if layout == null or input_row == null or _turn_row != null:
		return
	_turn_row = HBoxContainer.new()
	_turn_row.name = "TurnSection"
	_turn_row.alignment = BoxContainer.ALIGNMENT_END
	_turn_row.add_theme_constant_override("separation", 6)
	_turn_row.visible = false
	layout.add_child(_turn_row)
	layout.move_child(_turn_row, input_row.get_index() + 1)


var _fr1_window_h := 0.0   # FR1-2: the window's height as `_relayout_terminal` set it (0 on the bar)


func _fr1_log_floor(mode: String) -> float:
	"""The log's floor: the bar's drawer; on the desk and in the column the room's
	floor less the turn row's (IC2-N1) — and 0 while a reading stands under the
	line (FR1-2: the log yields first, the reading scrolls past what is left)."""
	if mode == "bar":
		return _ui6_bar_log_height()
	if _readback_row != null and is_instance_valid(_readback_row) and _readback_row.visible:
		return 0.0
	return maxf(LOG_FLOOR_MIN, _log_floor() - _fr1_turn_row_room())


func _fr1_readback_room() -> float:
	"""FR1-2: the height the reading may take — the window's own height less what
	its other rows need at their floors (the log's is 0 while the reading stands)
	and its frame, never under READBACK_MIN_ROOM nor over its share of the view; on
	the slim bar (it grows upward to its rows) the share alone."""
	var share := floorf(size.y * READBACK_VIEW_SHARE)
	if _desk_mode_now == "bar" or bottom_left_ui == null or _fr1_window_h <= 0.0:
		return share
	var layout := _readback_row.get_parent() as Control
	if layout == null:
		return share
	var others: float = layout.get_combined_minimum_size().y - _readback_row.custom_minimum_size.y
	var frame: float = bottom_left_ui.get_combined_minimum_size().y - layout.get_combined_minimum_size().y
	return clampf(_fr1_window_h - others - frame, minf(READBACK_MIN_ROOM, share), share)


func _fr1_turn_row_room() -> float:
	"""The height the turn's own row takes (its buttons and the layout's gap) —
	taken from the log's floor, so the window's own floor is what it was before
	the row (pressed at the first player's setup: with a four-line reading under
	the line the column's header rose under the top bar until the log yielded it)."""
	if _turn_row == null or not _turn_row.visible:
		return 0.0
	var layout := _turn_row.get_parent() as Control
	var gap: float = float(layout.get_theme_constant("separation")) if layout != null else 0.0
	return _turn_row.get_combined_minimum_size().y + gap


func _fr1_seat_turn_buttons(mode: String) -> void:
	"""The three buttons on the turn's own row (desk, column) or back on the
	line's row (the bar), in their old order; each move lands only on a change."""
	if _turn_row == null or command_input == null:
		return
	var input_row := command_input.get_parent()
	var bar := mode == "bar"
	var target: Node = input_row if bar else _turn_row
	var moved := false
	for b in [diplomacy_button, end_turn_button, open_envoys_button]:
		if b != null and is_instance_valid(b) and b.get_parent() != target:
			b.reparent(target, false)
			moved = true
	if moved and bar and _more_button != null and _more_button.get_parent() == input_row:
		input_row.move_child(_more_button, input_row.get_child_count() - 1)   # ⋯ last, as built
	_turn_row.visible = not bar


func _ui6_set_constant(node: Control, constant: String, value: int) -> void:
	if node.has_theme_constant_override(constant) and node.get_theme_constant(constant) == value:
		return
	node.add_theme_constant_override(constant, value)


func _ui6_seat_marshal_row(mode: String) -> void:
	"""The marshal row's seat and form: under the header on the desk ("row")
	and in the column ("grid"); at the head of the bar's second row on the
	compact view ("idle" — one "● N idle" chip)."""
	if _marshal_row == null or not is_instance_valid(_marshal_row):
		return
	var layout := get_node_or_null(DESK_PATH)
	if layout == null:
		return
	if mode == "bar" and _bar_row != null:
		if _marshal_row.get_parent() != _bar_row:
			_marshal_row.reparent(_bar_row, false)
		_bar_row.move_child(_marshal_row, 0)
		_marshal_row.set_mode("idle")
		return
	if _marshal_row.get_parent() != layout:
		_marshal_row.reparent(layout, false)
	var header := layout.get_node_or_null("Header")
	layout.move_child(_marshal_row, (header.get_index() + 1) if header != null else 0)
	_marshal_row.set_mode("grid" if mode == "column" else "row")


func _ui6_column_top() -> float:
	"""The column's top edge: under the top bar's drawn strip."""
	return TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + Utils.HUD_MARGIN


func _ui6_bar_log_height() -> float:
	"""The bar's log drawer, open: BAR_LOG_SHARE of the view's height."""
	return floorf(size.y * BAR_LOG_SHARE)


func _hud_desk_rect() -> Rect2:
	"""The command window's drawn rect (the bar with its open log), or an
	empty rect while it is hidden or minimised — read by the surfaces placed
	against the bar (the selection's strip)."""
	if bottom_left_ui == null or not bottom_left_ui.visible:
		return Rect2()
	return bottom_left_ui.get_global_rect()


# ── the desk's words: the figures, the levies, the Cabinet, the send glyph ──

func _ui6_dress_status_row() -> void:
	"""Folded, the desk's status line is figures — the day's two pools and
	the three levies, each led by its glyph, its words the hover (the turn
	and the chest are the top bar's); On the page the keys print as authored
	("Actions:", "Inf:" …)."""
	var status := get_node_or_null(STATUS_PATH)
	if status == null:
		return
	# Row PW part 3 (the readers: "the unlabelled counters on the command desk
	# ('4/4', '80k')"): folded, each group of figures still wears ONE short
	# word — "Actions 4/4", "Admin (build · recruit) 2/2", "Recruits: foot 80k
	# horse 15k guns 10k" (the part's own blind reading: three readers of three
	# could not say what "Admin" buys or which arm each levy is). On the page
	# the keys print as authored. The whole sentence stays the hover.
	var folded := Utils.explanations_folded()
	for row in DESK_KEY_WORDS:
		var key_label := status.get_node_or_null(str(row[0])) as Label
		if key_label == null:
			continue
		if not key_label.has_meta("authored"):
			key_label.set_meta("authored", key_label.text)
		var short := str(row[1])
		key_label.text = short if folded else str(key_label.get_meta("authored"))
		key_label.visible = (short != "") if folded else true


# [the key's node under the status row, its short word while folded ("" = the glyph alone)]
const DESK_KEY_WORDS := [
	["ActionsDisplay/ActionsLabel", "Actions"], ["AdminDisplay/AdminLabel", "Admin (build · recruit)"],
	["ManpowerDisplay/InfLabel", "Recruits: foot"], ["CavalryDisplay/CavLabel", "horse"], ["ArtilleryDisplay/ArtLabel", "guns"],
]


func _ui6_refresh_status_tips() -> void:
	"""The figures' hovers: the words a folded key gave up."""
	if actions_value != null and actions_value.get_parent() is Control:
		# IC3-N1 (row FR, Session FR-1): the word is said where it is counted —
		# what an action is, what one costs and when they come back.
		(actions_value.get_parent() as Control).tooltip_text = (
			"Actions left this turn: %d of %d — an order spends them (1 or 2 each; the price stands on his card and under the line); they come back when you end the turn"
			% [int(actions_remaining), int(max_actions)])
	if admin_value != null and admin_value.get_parent() is Control:
		(admin_value.get_parent() as Control).tooltip_text = (
			"Administrative actions left this turn: %d of %d — recruiting, building and laws spend them, never your marshals' orders"
			% [int(admin_actions_remaining), int(max_admin_actions)])
	# (row PW part 3: each levy is its own group of the row — the row wraps between
	# them, so the window's width floor stays its input row's, UXR-X21 — and each
	# wears the whole sentence)
	for levy in [inf_value, cav_value, art_value]:
		if levy != null and levy.get_parent() is Control:
			(levy.get_parent() as Control).tooltip_text = (
				"Men you can still recruit — infantry %s · cavalry %s · artillery %s (the Ledger's Manpower book)"
				% [_format_number(infantry_pool), _format_number(cavalry_pool), _format_number(artillery_pool)])


func _levy_text(n) -> String:
	"""A levy's figure: folded, in thousands ("80k"); On the page the whole
	number as authored ("80,000")."""
	if not Utils.explanations_folded():
		return _format_number(n)
	return _ui6_thousands(int(n))


static func _ui6_thousands(n: int) -> String:
	"""A levy in thousands: 80,000 → "80k", 7,500 → "7.5k", 900 → "900"."""
	var a := absi(n)
	var minus := "−" if n < 0 else ""
	if a >= 10000:
		return minus + str(roundi(float(a) / 1000.0)) + "k"
	if a >= 1000:
		var k := snappedf(float(a) / 1000.0, 0.1)
		var shown: String = str(int(k)) if is_equal_approx(k, floorf(k)) else String.num(k, 1)
		return minus + shown + "k"
	return minus + str(a)


func _ui6_dress_send_button() -> void:
	"""N7: folded, Execute is a send glyph (a sealed letter — the order goes
	out) that stands only while the line holds an order (`_refresh_send_button`;
	Enter sends either way); On the page, the authored words."""
	if send_button == null:
		return
	if Utils.explanations_folded():
		Utils.apply_icon_only_button(send_button, Utils.glyph(SEND_GLYPH))
		send_button.custom_minimum_size = Vector2(SEND_GLYPH_PX, SEND_GLYPH_PX)
	else:
		send_button.icon = null
		send_button.expand_icon = false
		send_button.text = _send_words
		send_button.custom_minimum_size = Vector2.ZERO
		for state in ["normal", "hover", "pressed", "focus", "disabled"]:
			send_button.remove_theme_stylebox_override(state)
		for tone in ["icon_normal_color", "icon_hover_color", "icon_pressed_color", "icon_focus_color"]:
			send_button.remove_theme_color_override(tone)
	_refresh_send_button()


func _ui6_dress_cabinet() -> void:
	"""N7: folded, the Cabinet reads "⚖ Cabinet" (shut: "⚖ Cabinet — shut",
	still amber, the court named on the hover); On the page its authored
	words. Runs after every `_set_cabinet_locked`, which writes those."""
	if diplomacy_button == null or _cabinet_face_default_text == "":
		return
	if Utils.explanations_folded():
		diplomacy_button.text = CABINET_SHUT_FACE_SHORT if _cabinet_locked else CABINET_FACE_SHORT
	else:
		diplomacy_button.text = CABINET_SHUT_FACE if _cabinet_locked else _cabinet_face_default_text


func _ui6_on_explanations_changed() -> void:
	"""Settings → Explanations moved: the desk's words re-dress in place."""
	_ui6_dress_send_button()
	_ui6_dress_cabinet()
	_update_manpower_display()
	_refresh_command_placeholder()
	_relayout_terminal()
	if not _readback_last.is_empty() and _readback_row != null and _readback_row.visible:
		_readback_render(_readback_last.duplicate(true))   # its notes fold (or print) with the switch


# ── the bar: its second row, its log drawer, its ⋯ ──────────────────────────

func _ui6_refresh_bar() -> void:
	"""The bar's second row: the last reply's line and the day's figures."""
	if _bar_row == null or not _bar_row.visible:
		return
	if _bar_reply != null:
		_bar_reply.text = _bar_reply_text
		_bar_reply.tooltip_text = ("The log — click to fold it (Esc)" if _ui5_log_open
			else "The last reply — click to open the log above the line")
	if _bar_figures != null:
		_bar_figures.text = _ui6_bar_figures_bbcode()
		# One short line, measured unwrapped (the order strip's idiom): no
		# `fit_content`, so no unbounded text feeds the bar's minimum.
		_bar_figures.size = Vector2(4096.0, _bar_figures.size.y)
		_bar_figures.custom_minimum_size = Vector2(float(_bar_figures.get_content_width()),
				float(_bar_figures.get_content_height()))
		_bar_figures.tooltip_text = ("Turn %d · military actions %d of %d · administrative actions %d of %d"
			% [int(current_turn), int(actions_remaining), int(max_actions),
				int(admin_actions_remaining), int(max_admin_actions)])


func _ui6_bar_figures_bbcode() -> String:
	"""(e): "T1 · ⟨actions⟩ 4/4 · ⟨admin⟩ 2/2" — the turn the bar lost with
	its header, and the day's two pools in the header's own tones."""
	var a_hex: String = Utils.COLOR_SUCCESS
	if int(actions_remaining) <= 1:
		a_hex = Utils.COLOR_ERROR
	elif int(actions_remaining) <= 2:
		a_hex = Utils.COLOR_WARNING
	var m_hex: String = Utils.COLOR_INFO if int(admin_actions_remaining) == 0 else Utils.COLOR_COMMAND
	var sep := " [color=#" + Utils.COLOR_INFO + "]·[/color] "
	# Row PW part 3: each figure wears its word here too ("Turn 1 · Actions 4/4 · Admin 2/2").
	return ("[color=#" + Utils.COLOR_GOLD + "]Turn " + str(int(current_turn)) + "[/color]" + sep
		+ Utils.bb_glyph("actions", 16, a_hex) + " [color=#" + a_hex + "]Actions "
		+ str(int(actions_remaining)) + "/" + str(int(max_actions)) + "[/color]" + sep
		+ Utils.bb_glyph("admin", 16, m_hex) + " [color=#" + m_hex + "]Admin "
		+ str(int(admin_actions_remaining)) + "/" + str(int(max_admin_actions)) + "[/color]")


func _ui6_note_log_line(text: String) -> void:
	"""The bar's reply line reads the log's newest words (a rule or a blank
	is no line); a typed order's reply counts its lines (`_ui6_hold_reply`)."""
	var plain := Utils.bb_plain(text)
	if plain.replace("─", "").replace("═", "").strip_edges() == "":
		return
	# The interim blind reading (November 13): the boot greeting's folded link
	# ran the bar's line out ("▸ every c…"); the ⋯ menu carries Every command.
	# (a link's words are joined by no-break spaces in the log - normalised first,
	# or the suffix never matched: the dry-run shoot still read "▸ every c…")
	plain = plain.replace("\u00A0", " ").trim_suffix("▸ every command").strip_edges()
	_bar_reply_text = plain
	if _reply_from_paragraph >= 0:
		_reply_line_count += 1
	if _bar_reply != null and _desk_mode_now == "bar":
		_bar_reply.text = plain


func _ui5_open_log(scroll_to_end: bool = true) -> void:
	"""The bar's log opens upward above its line (BAR_LOG_SHARE of the view):
	a click on the reply line, ⋯ → Open the log, every command, or a typed
	order's reply of more than a line (`_hold_tall_reply`)."""
	if _desk_mode_now != "bar" or _ui5_log_open:
		return
	_ui5_log_open = true
	_relayout_terminal()
	if scroll_to_end and not _reply_held:
		_scroll_output_to_end()


func _ui5_close_log() -> void:
	"""The log folds: Esc, a send, a press outside the bar."""
	if not _ui5_log_open:
		return
	_ui5_log_open = false
	_relayout_terminal()


func _ui6_toggle_log() -> void:
	if _ui5_log_open:
		_ui5_close_log()
	else:
		_ui5_open_log()


func _ui6_hold_reply(reply_h: float) -> bool:
	"""The bar and the column hold a typed order's reply on its first line
	instead of raising the window: the bar opens its log for a reply of
	BAR_REPLY_LINES lines or more (once — a log the player folded stays
	folded), the column's long log only scrolls."""
	if _desk_mode_now == "bar" and not _ui5_log_open:
		if _reply_held or _reply_line_count < BAR_REPLY_LINES:
			return false
		_reply_held = true
		_ui5_open_log(false)
	elif not _reply_held:
		if reply_h <= output_scroll.size.y:
			return false
		_reply_held = true
	output_scroll.scroll_vertical = int(_reply_top_px())
	return true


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


# ── the marshal row: our corps in the field, idle first ─────────────────────

func _ui6_marshal_rows() -> Array:
	"""Our corps in the field on the last board, each read by the shared kit
	(the view the selection card and the Generals' roster read too). The
	board's `marshals` are our own: no foreign corps reaches the row."""
	var rows: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary):
		return rows
	for key in marshals.keys():
		var k := str(key)
		if not _own_field_marshal(k):
			continue
		var row = marshals[key]
		var view: Dictionary = MarshalStateKit.from_board(_marshal_entry(k), row if row is Dictionary else {})
		rows.append({"key": k, "view": view, "status": MarshalStateKit.status_of(view)})
	return rows


func _ui6_refresh_marshal_row() -> void:
	"""A new board: the row re-reads it (it rebuilds only on a change)."""
	if _marshal_row == null or not is_instance_valid(_marshal_row):
		return
	_marshal_row.set_rows(_ui6_marshal_rows())
	if _marshal_row.has_method("set_armies"):
		_marshal_row.set_armies(_ic_armies)   # row IC: the named armies, first on the row
	_ui6_mark_selected()


func _ui6_mark_selected() -> void:
	"""The selection changed: his chip wears the bright rim (a group: none —
	row IC: a group that is exactly an army lights the army's chip)."""
	if _marshal_row != null and is_instance_valid(_marshal_row):
		_marshal_row.set_selected(_order_marshal)
		if _marshal_row.has_method("set_selected_army"):
			_marshal_row.set_selected_army(_ic_army_matching(_order_group))


func _on_marshal_chip_pressed(key: String) -> void:
	"""A chip of the marshal row: on an empty line he is selected and the
	camera goes to him (the map click's own road, CC-3). With a draft on the
	line it is CC-1's pen: his name is written at the caret (Session UI-6 —
	as a Shift-click on his piece writes it); it never sends."""
	if command_input == null:
		return
	if command_input.text.strip_edges() != "":
		_ui6_pen_writes_marshal(key)
		return
	if not _order_input_ready() or not _own_field_marshal(key):
		return
	if _order_marshal != key:
		_select_marshal(key)
	if map_area != null and map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(key)


func _on_marshal_chip_opened(key: String) -> void:
	"""A double-click on his chip: the Generals screen, open on him (the
	master-detail's select — remembered until the screen's data lands)."""
	if key == "":
		return
	var generals = top_bar.screens.get("generals", null) if top_bar != null else null
	if generals != null and generals.has_method("select_marshal"):
		generals.select_marshal(key)
	_ui6_open_generals()


func _on_marshal_row_more() -> void:
	"""The row's "+N": every marshal, in the Generals screen (G)."""
	_ui6_open_generals()


func _on_marshal_row_idle() -> void:
	"""The bar's "● N idle": the next idle marshal, as `.` is."""
	_cycle_idle_marshal()


func _ui6_open_generals() -> void:
	"""The Generals screen, as the top bar's own button opens it."""
	if top_bar == null or _is_modal_dialog_open():
		return
	if not top_bar.screens.has("generals") or top_bar.screens["generals"] == null:
		return
	# WS-9 (the weak-spot review, November 14, 2026): pinned beside the map it is
	# open already - the toggle below would unpin it and close it.
	if top_bar.get_pinned_screen() == "generals":
		return
	if top_bar.get_active_screen() != "generals":
		top_bar.toggle_screen("generals")


# ── the offers: the shared head dim, each tail gold ─────────────────────────

func _ui6_shared_offer_head() -> String:
	"""The words every offer begins with, cut back to a whole word (the slot
	the player is in): "Ney, attack " over "Ney, attack Mack" and "Ney, attack
	Deroy". One offer shares what the player has typed of it."""
	var lines: Array = []
	for s in _suggestions:
		lines.append(str(s).strip_edges())
	if lines.is_empty():
		return ""
	var head: String = str(lines[0])
	if lines.size() == 1:
		var typed: String = str(command_input.text) if command_input != null else ""
		head = head.substr(0, typed.length()) if head.to_lower().begins_with(typed.to_lower()) else ""
	else:
		for other in lines:
			var o := str(other)
			var n := 0
			var top := mini(head.length(), o.length())
			while n < top and head[n] == o[n]:
				n += 1
			head = head.substr(0, n)
	var cut := head.rfind(" ")
	return head.substr(0, cut + 1) if cut >= 0 else ""


func _ui6_dim(text: String) -> String:
	return Utils.bbcode_color(text, Utils.COLOR_INFO) if text != "" else ""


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


func _ui6_selection_surface() -> Control:
	"""What stands in the strip's slot: the card, else (no card built) the
	strip, else nothing."""
	if _selection_card != null and is_instance_valid(_selection_card) and _selection_card.visible:
		return _selection_card
	if _order_strip != null and is_instance_valid(_order_strip) and _order_strip.visible:
		return _order_strip
	return null


func _ui6_show_selection_card(hint: String) -> bool:
	"""Raise the card on the selection — one marshal's face (his board view
	through the kit, his morale from the roster row), or a Ctrl-click group's.
	False when there is no card to raise."""
	if _selection_card == null or not is_instance_valid(_selection_card):
		return false
	_ui6_card_width_cap()
	if _order_group.size() >= 2:
		_selection_card.show_group(_order_group, _ui6_group_total(), int(actions_remaining), GROUP_CARD_HINT)
		_ic_group_army_on_card()   # row IC: Name this army / Save as / Disband
		return true
	if _order_marshal == "":
		return false
	var marshals = _last_game_state.get("marshals", {})
	var row = marshals.get(_order_marshal, {}) if marshals is Dictionary else {}
	if not (row is Dictionary):
		row = {}
	var view: Dictionary = MarshalStateKit.from_board(_marshal_entry(_order_marshal), row)
	if (row as Dictionary).has("morale"):
		view["morale"] = int(row.get("morale", 0))
	# Row PW: the province he stands on, when it is not ours — why, and the
	# order that takes it (the board's `tactical_state.stands_on`).
	var stands_ts = _marshal_entry(_order_marshal).get("tactical_state", {})
	var stands = stands_ts.get("stands_on", {}) if stands_ts is Dictionary else {}
	if stands is Dictionary and not stands.is_empty():
		view["stands_on"] = stands
		view["stands_at"] = str(_marshal_entry(_order_marshal).get("location", ""))
	_selection_card.show_for(view, _order_marshal, int(actions_remaining), hint)
	return true


func _ui6_hide_selection_card() -> void:
	if _selection_card != null and is_instance_valid(_selection_card) and _selection_card.visible:
		_selection_card.hide_card()


func _ui6_group_total() -> int:
	"""A march for the whole group: each man's own price (the board's
	`order_prices.march`, the executor's) — `_group_strip_text`'s sum."""
	var total := 0
	for key in _order_group:
		var ts = _marshal_entry(str(key)).get("tactical_state", {})
		var prices = ts.get("order_prices", {}) if ts is Dictionary else {}
		total += int(prices.get("march", 0)) if prices is Dictionary else 0
	return total


func _ui6_card_width_cap() -> void:
	"""On 32:9 the card stands in the right wing, narrower than its own width:
	its cap is the wing's room (read by the card where it offers `width_cap`;
	a card without it keeps its width and stands right-aligned in the wing)."""
	if _selection_card == null or not ("width_cap" in _selection_card):
		return
	var cap := 0.0
	if _right_wing != null and is_instance_valid(_right_wing) and _right_wing.visible:
		cap = maxf(_right_wing.size.x - 2.0 * WING_PAD, 0.0)
	_selection_card.set("width_cap", cap)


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


func _on_selection_task(marshal: String) -> void:
	"""Row IC, Session 2 (IC-8): "Give him a task…" - the staff writes ready
	sentences for him with real names (`GET /task_presets`, read-only). Each
	is a button on his card; a press writes its sentence on the command line.
	Nothing is written unasked and nothing is sent. (The review, C1: the first
	sentence used to be written at once - and writing on the line lets the
	selection go, so the card closed with the other tasks unread.)"""
	if marshal == "" or api_client == null or not api_client.has_method("get_task_presets"):
		return
	api_client.get_task_presets(marshal, func(response): _on_task_presets(marshal, response))


func _on_task_presets(marshal: String, response) -> void:
	# (the second look) an answer that comes back after the card has moved on to
	# another man is dropped whole - it used to print its first-open line, and
	# mark it seen, for a list nobody was shown
	if _selection_card == null or not _selection_card.has_method("current_marshal") \
			or str(_selection_card.current_marshal()) != marshal:
		return
	if typeof(response) != TYPE_DICTIONARY or not bool(response.get("success", false)):
		ToastLayer.say("The staff has no ready task for him.", "")
		return
	var presets = response.get("presets", [])
	if not (presets is Array) or (presets as Array).is_empty():
		ToastLayer.say("The staff has no ready task for him.", "")
		return
	var fo = response.get("first_open")
	if fo is Dictionary and str((fo as Dictionary).get("line", "")) != "":
		add_output("[color=#" + Utils.COLOR_INFO + "]" + str((fo as Dictionary).get("line", "")) + "[/color]")
		_on_first_open_seen(str((fo as Dictionary).get("screen", "task")))
	if _selection_card != null and _selection_card.has_method("show_tasks"):
		_selection_card.show_tasks(marshal, presets)


func _write_on_the_line(line: String) -> void:
	"""A sentence written on the command line for the player to send or change
	(a ready task, a desk row's order) - the read-back's fill idiom: the caret
	at its end, the line read back, nothing sent."""
	if line.strip_edges() == "" or command_input == null or not command_input.editable:
		return
	command_input.text = line
	command_input.caret_column = line.length()
	command_input.grab_focus()
	_resume_editing()
	_on_command_text_changed(command_input.text)


func _on_selection_cancel(marshal: String) -> void:
	"""Slot 7: his standing order cancelled down the arrow card's one road
	(`_send_cancel_order`, POST /cancel_order); freed of it, he is selected
	again for his next order."""
	if marshal == "" or _chip_command_in_flight or not _order_input_ready():
		return
	_card_sent_for = marshal
	_card_sent_stays = true
	_send_cancel_order(marshal)


# ── the digits (N5) ─────────────────────────────────────────────────────────

func _ui6_slot_digit(event) -> int:
	"""The card slot (1-7) a key names — the top row's digit (or, on a layout
	that shifts its digits, the key in that place) or the keypad's; pressed,
	no echo, no Ctrl / Shift / Meta. 0 for any other key. The digits are fixed
	(Keys.RESERVED): never remapped, like the books' own numbers."""
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return 0
	if event.ctrl_pressed or event.shift_pressed or event.meta_pressed:
		return 0
	var code: int = event.keycode
	if code >= KEY_KP_1 and code <= KEY_KP_7:
		return code - KEY_KP_0
	if not (code >= KEY_1 and code <= KEY_7):
		code = event.physical_keycode
	if code >= KEY_1 and code <= KEY_7:
		return code - KEY_0
	return 0


func _ui6_digits_live() -> bool:
	"""N5's gate: one marshal selected (no group) and his card standing, the
	line EMPTY (no order begins with a digit — the `.` precedent: focused or
	not, an empty line gives its digits to the card), nothing on the wire and
	no order card, screen, modal or pause menu."""
	return (_selection_card != null and is_instance_valid(_selection_card)
		and _selection_card.visible and _order_marshal != "" and _order_group.size() < 2
		and command_input != null and command_input.text.strip_edges() == ""
		and _order_input_ready() and not _order_card_open())


func _ui6_press_slot(n: int) -> void:
	"""The card presses its slot `n` (a locked or missing one plays the deny
	cue itself and sends nothing)."""
	if _selection_card != null and is_instance_valid(_selection_card):
		_selection_card.press_slot(n)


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


# ── the next marshal after an order (N4) ────────────────────────────────────

func _ui6_order_answered(response) -> void:
	"""The answer to an order a card slot, a gesture or the card's Cancel
	sent: once control is back, the selection moves on (`_ui6_after_order`).
	A typed line never sets `_card_sent_for`, so it never moves anything."""
	var actor := _card_sent_for
	var stays := _card_sent_stays
	_card_sent_for = ""
	_card_sent_stays = false
	if actor == "":
		return
	var took: bool = response is Dictionary and bool((response as Dictionary).get("success", false))
	_ui6_after_order.call_deferred(actor, stays or not took)


func _ui6_after_order(actor: String, stay: bool) -> void:
	"""Settings → Next marshal after an order. On: the next idle marshal (in
	the board's roster order after `actor`, never `actor`) is selected and
	the camera eases to him — none idle, nothing moves. Off — or the order was
	refused, or it was his Cancel (`stay`): `actor` is selected again, his
	card showing his new state (Fortify → Unfortify). Only on an EMPTY line
	with control back (a question the answer raised keeps the floor)."""
	if actor == "" or _order_engaged() or not _order_input_ready():
		return
	if command_input.text.strip_edges() != "":
		return
	if not stay and UiSettings.get_next_marshal_after_order():
		var nxt := _ui6_next_idle_after(actor)
		if nxt == "":
			return
		_idle_cursor = nxt
		_select_marshal(nxt)
		if map_area != null and map_area.has_method("focus_on_marshal"):
			map_area.focus_on_marshal(nxt)
		return
	if _own_field_marshal(actor):
		_select_marshal(actor)


func _ui6_next_idle_after(actor: String) -> String:
	"""The first idle marshal after `actor` in the board's roster order
	(wrapping; `_idle_marshals()` is the one idle test), never `actor`."""
	var idle := _idle_marshals()
	idle.erase(actor)
	if idle.is_empty():
		return ""
	var order: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for k in marshals.keys():
			order.append(str(k))
	var at := order.find(actor)
	if at >= 0:
		for step in range(1, order.size() + 1):
			var k: String = order[(at + step) % order.size()]
			if k in idle:
				return k
	return str(idle[0])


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


# ── the Generals, the province panel, the marshal row's pen ─────────────────

func _on_generals_locate_requested(marshal_name: String) -> void:
	"""The Generals' "On the map": the screen shuts (its own key's road — a
	screen pinned at the Side Desk stays: the map is live beside it), he is
	selected and the camera goes to him. With a draft on the line only the
	camera moves (the draft owns the clicks — the `.` rule)."""
	if marshal_name == "" or top_bar == null:
		return
	if str(top_bar.get_active_screen()) == "generals":
		top_bar.toggle_screen("generals")
	var key := marshal_name if _own_field_marshal(marshal_name) else _marshal_key_for(marshal_name)
	if _own_field_marshal(key) and command_input != null \
			and command_input.text.strip_edges() == "" and _order_input_ready():
		_select_marshal(key)
	if map_area != null and map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(key)


func _on_panel_marshal_select(marshal_name: String) -> void:
	"""The province panel's FORCES PRESENT: a name of ours selects him — the
	panel shuts (a selection keeps it shut) and the selection card stands in
	its place; the camera goes to him. Only on an empty line (a draft owns
	the clicks)."""
	if marshal_name == "" or not _own_field_marshal(marshal_name):
		return
	if command_input == null or command_input.text.strip_edges() != "" or not _order_input_ready():
		return
	_select_marshal(marshal_name)
	if map_area != null and map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(marshal_name)


func _ui6_pen_writes_marshal(key: String) -> void:
	"""CC-1's pen for the marshal row: with a draft on the line his name is
	written at the caret — over a typed prefix of it where the line waits for
	a name, else where the caret stands (as a Shift-click on his piece writes
	it). It never sends."""
	if command_input == null or not command_input.editable or key == "":
		return
	var shown := Utils.humanize_entity_name(key)
	_line_insert_name(shown, maxi(_click_name_plan(shown), 0), false)


# ── the war detail covers the rail ──────────────────────────────────────────

func _ui6_refresh_rail_suspension() -> void:
	"""The war detail opened or shut: the notice rail stands aside for it as
	for any covering surface — `_update_war_panel_visibility`'s own rule (a
	modal, a covering screen, the hidden HUD) — and comes back as it shuts."""
	if notification_bar and notification_bar.has_method("set_suspended"):
		notification_bar.set_suspended(_is_modal_dialog_open() or _is_screen_open() or _hud_hidden)


# ── the 32:9 right wing ─────────────────────────────────────────────────────

func _ui6_build_right_wing() -> void:
	"""The very wide view's right column as a full-height framed wing, the
	left column's twin (the desk's own frame), behind the notice rail and the
	war list (their CanvasLayers draw over it) — the readers' "empty space on
	the ultrawide": one small war list over a full height of bare leather.
	It is the CONTEXT wing: the province panel docks in it under the war list
	(region_panel.gd), the selection card at its foot. It takes the mouse, as
	the desk does (no click falls through it to the map)."""
	if _right_wing != null:
		return
	_right_wing = PanelContainer.new()
	_right_wing.name = "RightWing"
	var frame: StyleBox = bottom_left_ui.get_theme_stylebox("panel") if bottom_left_ui != null else null
	if frame == null:
		frame = Utils.leather_frame(Utils.FRAME_HUD, 12.0)
	_right_wing.add_theme_stylebox_override("panel", frame)
	_right_wing.mouse_filter = Control.MOUSE_FILTER_STOP
	_right_wing.visible = false
	add_child(_right_wing)


func _ui6_fit_right_wing() -> void:
	"""The wing's rect: the right column (`Utils.hud_anchor_band`), from just
	under the top bar to the desk's bottom margin — standing only while the
	HUD stands in its two columns (a very wide view, HUD width Auto, the map
	filling the width, no Side Desk pinned) and is not hidden (H)."""
	if _right_wing == null or not is_instance_valid(_right_wing):
		return
	# The interim blind reading (November 13): the full-height frame over one
	# small war list read as "a large empty panel" — the right column is
	# collapsed (`Utils.hud_band`) and its frame is no longer drawn; the rail,
	# the war list, the province panel and the card stand over the map's edge.
	var shown: bool = WING_FRAME_DRAWN and Utils.hud_columns(size).y > 0.0 and not _hud_hidden
	if _right_wing.visible != shown:
		_right_wing.visible = shown
		_queue_fit_map_controls()
	if not shown:
		return
	var band := Utils.hud_anchor_band(size)
	var top := TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + WING_TOP_GAP
	var bottom := size.y + TERMINAL_ANCHOR_BOTTOM
	_right_wing.position = Vector2(band.x + WING_INSET, top)
	_right_wing.size = Vector2(maxf(band.y - band.x - 2.0 * WING_INSET, 0.0), maxf(bottom - top, 0.0))


func _ui6_dock_card_in_wing(surface: Control) -> bool:
	"""On 32:9 the selection card stands at the foot of the right wing, inside
	its frame (centred; a card wider than the wing's room keeps its right
	edge in the frame). False where there is no wing (the strip's slot)."""
	if surface == null or surface != _selection_card or _right_wing == null \
			or not is_instance_valid(_right_wing) or not _right_wing.visible:
		return false
	var wing := _right_wing.get_global_rect()
	var cs := surface.get_combined_minimum_size()
	var room := wing.size.x - 2.0 * WING_PAD
	var x := wing.position.x + WING_PAD + floorf((room - cs.x) / 2.0)
	if cs.x > room:
		x = wing.end.x - WING_PAD - cs.x
	surface.position = Vector2(x, wing.end.y - WING_PAD - cs.y)
	surface.size = cs
	return true


# ── the readback (N6) ───────────────────────────────────────────────────────

func _ui6_install_readback_row(layout: Node, input_row: Node) -> void:
	"""THE READBACK ROW: one RichTextLabel in the window's own VBox, right
	after the completion row, next to the line it reads. No font override
	(the theme's 16 is the line's, as the completion row's is). Measured,
	never fit_content (UXR-2's scroll rule): its height is its wrapped lines'
	(`_readback_fit_now`) — the bar grows upward while it stands. Its links
	FILL the line; nothing here ever sends."""
	if _readback_row != null or layout == null or input_row == null:
		return
	_readback_row = RichTextLabel.new()
	_readback_row.name = "ReadbackRow"
	_readback_row.bbcode_enabled = true
	_readback_row.fit_content = false
	_readback_row.scroll_active = false
	_readback_row.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_readback_row.meta_underlined = false
	_readback_row.mouse_filter = Control.MOUSE_FILTER_STOP
	_readback_row.visible = false
	_readback_row.meta_clicked.connect(_on_readback_meta_clicked)
	_readback_row.resized.connect(_readback_fit_now)
	layout.add_child(_readback_row)
	layout.move_child(_readback_row, input_row.get_index())
	_readback_timer = Timer.new()
	_readback_timer.name = "ReadbackDebounce"
	_readback_timer.one_shot = true
	_readback_timer.timeout.connect(_readback_ask)
	add_child(_readback_timer)


func _readback_sync() -> void:
	"""The one seam every code write of the line calls (a code write emits no
	`text_changed`): the history walk, an offer taken, a relay filled, a draft
	restored, control returning."""
	if command_input != null:
		_readback_changed(command_input.text)


func _readback_changed(text: String) -> void:
	"""The line changed: ask — after READBACK_DEBOUNCE_SEC at rest — how the
	backend would read it, if it could be an order; a remembered reading shows
	at once; the reading on show dims (kept, never blanked) until the new one
	lands; an empty or unwanted line hides the row."""
	if _readback_row == null:
		return
	var line := text.strip_edges()
	if not _readback_wanted(line):
		_readback_cancel()
		return
	if _readback_cache.has(line):
		_readback_settle()
		_readback_render(_readback_cache[line])
		return
	_readback_dim()
	_readback_settle()
	_readback_asked = line
	if _readback_timer != null:
		_readback_timer.start(READBACK_DEBOUNCE_SEC)


func _readback_wanted(line: String) -> bool:
	"""Ask only for a line that could be an order: 4 to 500 characters, the
	line open (no modal, not after the Fall), no cheat or debug line, and an
	addressee's comma, a first word the completer knows (or a question's), or
	the name of one of our marshals. Settings → DISPLAY → Readback."""
	if _readback_row == null or not UiSettings.get_readback():
		return false
	if line.length() < READBACK_MIN_CHARS or line.length() > READBACK_MAX_CHARS:
		return false
	if command_input == null or not command_input.editable or _campaign_over or _is_modal_dialog_open():
		return false
	var low := line.to_lower()
	if low.begins_with("cheat ") or low.begins_with("debug "):
		return false
	if line.find(",") >= 2:
		return true
	var words := _history_words(line)
	if words.is_empty():
		return false
	var first := str(words[0])
	if first in READBACK_LEAD_WORDS:
		return true
	for row in _MARSHAL_VERBS:
		if first == str(row[0]).split(" ")[0]:
			return true
	for row in _BARE_COMMANDS:
		if first == str(row[0]).split(" ")[0]:
			return true
	var own := {}
	for shown in _own_marshal_names():
		for w in _history_words(str(shown)):
			own[str(w)] = true
	for w in words:
		if own.has(str(w)):
			return true
	return false


func _readback_ask() -> void:
	"""The rest ran out: ONE request for the line as it stands now (its own
	HTTPRequest — a /command never queues behind it)."""
	if command_input == null or api_client == null or not api_client.has_method("get_parse_preview"):
		return
	var line: String = command_input.text.strip_edges()
	if line == "" or line != _readback_asked or not _readback_wanted(line):
		return
	_readback_serial += 1
	var serial := _readback_serial
	api_client.get_parse_preview(line, func(reading): _on_readback(serial, line, reading))


func _on_readback(serial: int, line: String, reading) -> void:
	"""A stale answer is dropped — by its serial AND by its line (the backend
	echoes the line it read) — and so is one for a closed line; `busy` and a
	failed wire ({}) keep the old reading dimmed."""
	if serial != _readback_serial or command_input == null or not command_input.editable:
		return
	if not (reading is Dictionary) or (reading as Dictionary).is_empty():
		return
	var resp: Dictionary = reading
	var now: String = command_input.text.strip_edges()
	if line != now or str(resp.get("line", "")) != now:
		return
	if str(resp.get("kind", "")) == "busy":
		return
	if _readback_cache.size() >= READBACK_CACHE_MAX:
		_readback_cache.clear()
	_readback_cache[line] = resp
	_readback_render(resp)


func _readback_settle() -> void:
	"""The rest and the question in flight are dropped (its answer, if it
	still lands, reaches nobody — the serial moved on)."""
	if _readback_timer != null:
		_readback_timer.stop()
	_readback_serial += 1
	_readback_asked = ""
	if api_client != null and api_client.has_method("cancel_parse_preview"):
		api_client.cancel_parse_preview()


func _readback_cancel() -> void:
	"""The line went — a send, a closed line, an empty or unwanted line, a
	world swap: nothing waits and the row hides."""
	_readback_settle()
	_readback_hide()


func _readback_forget() -> void:
	"""A /command answer or a new board: the readings held were read on the
	old state (the backend's epoch moved with the POST)."""
	_readback_cache.clear()


func _readback_dim() -> void:
	if _readback_row != null and _readback_row.visible:
		_readback_row.modulate.a = READBACK_STALE_ALPHA


func _readback_hide() -> void:
	if _readback_row == null:
		return
	_readback_row.visible = false
	_readback_row.text = ""
	_readback_row.tooltip_text = ""
	_readback_row.custom_minimum_size = Vector2.ZERO
	_readback_row.scroll_active = false
	_readback_row.modulate.a = 1.0
	# FR1-2: the reading gone, the log takes its floor back
	if output_scroll != null:
		output_scroll.custom_minimum_size.y = _fr1_log_floor(_desk_mode_now)
	_readback_last = {}


func _readback_render(resp: Dictionary) -> void:
	"""One line in the reading's own words (the parts are built by the
	backend; the client only colours them by role): "▸" in gold for an order,
	a question, a report, the Cabinet's or a delegation; "✕" in red for a
	refusal (its reason prints inline — it IS the answer to the line, not a
	locked chip's reason); "?" in amber for an unknown name, a missing
	addressee, the secretary's reading or a standing question, with its
	candidates as links that FILL the line. Folded, the notes are the row's
	hover; the compact view drops them. `none` and `busy` change nothing."""
	if _readback_row == null:
		return
	var kind := str(resp.get("kind", ""))
	if kind == "" or kind == "none" or kind == "busy":
		_readback_dim()
		return
	var ask: bool = kind in READBACK_ASK_KINDS
	var glyph := "▸"
	var glyph_hex: String = Utils.COLOR_GOLD
	if kind == "refusal":
		glyph = "✕"
		glyph_hex = Utils.COLOR_ERROR
	elif ask:
		glyph = "?"
		glyph_hex = Utils.COLOR_WARNING
	var folded := Utils.explanations_folded()
	var compact := Utils.compact_view()
	var shown := PackedStringArray()
	var notes := PackedStringArray()
	var parts = resp.get("parts", [])
	if parts is Array:
		for part in parts:
			if not (part is Dictionary):
				continue
			var role := str((part as Dictionary).get("role", ""))
			var words := str((part as Dictionary).get("text", "")).strip_edges()
			if words == "":
				continue
			# Row IC, Session 2 (IC-8): what the line TOOK, what it did NOT
			# take and his answer are drawn on their own labelled lines below
			if role == "taken" or role == "nottaken" or role == "answer" or role == "tonight":
				continue
			if compact and words == "he may object":
				words = "may object"
			if role == "note":
				if compact:
					continue
				if folded:
					notes.append(words)
					continue
			if role == "cost":
				words = _readback_price_in_hand(words)
			shown.append(Utils.bbcode_color(_ui6_bb_escape(words), _readback_part_hex(role, ask)))
	var body := (" " + Utils.bbcode_color("·", Utils.COLOR_INFO) + " ").join(shown)
	if kind == "cabinet":
		body = "[url=cabinet:open]" + body + "[/url]"   # the Cabinet's door, as F1 opens it
	_readback_last = resp
	_readback_row.text = (Utils.bbcode_color(glyph, glyph_hex) + " " + body + _readback_chips(resp, ask)
		+ _readback_task_lines(resp))
	_readback_row.tooltip_text = Utils.clean_tip(" · ".join(notes))
	_readback_row.modulate.a = 1.0
	_readback_row.visible = true
	_readback_fit_now.call_deferred()


func _readback_task_lines(resp: Dictionary) -> String:
	"""Row IC, Session 2 (IC-8; the read-back's rows): under the reading's first
	line (who, what, the price) - "Taken" (each condition, each if-then, what a
	march does on arrival), "Not taken" (the part quoted, with the plain
	reason - never folded), "He says" (his own line), and, while a part that
	was not taken would change what he does, "Enter sends" with the line as
	understood. "" for a plain order: its reading stays one line."""
	var taken := PackedStringArray()
	var missed := PackedStringArray()
	var nights := PackedStringArray()   # row IC, Session 3: what he would do (on his own)
	var says := ""
	var parts = resp.get("parts", [])
	if parts is Array:
		for part in parts:
			if not (part is Dictionary):
				continue
			var role := str((part as Dictionary).get("role", ""))
			var words := _ui6_bb_escape(str((part as Dictionary).get("text", "")).strip_edges())
			if words == "":
				continue
			if role == "taken":
				taken.append(words)
			elif role == "nottaken":
				missed.append(words)
			elif role == "answer":
				says = words
			elif role == "tonight":
				nights.append(words)
	var out := ""
	var pad := "\n    "
	if not taken.is_empty():
		out += pad + Utils.bbcode_color("Taken: ", Utils.COLOR_INFO) \
			+ Utils.bbcode_color(" · ".join(taken), Utils.COLOR_TEXT)
	# Row IC, Session 3 (the user's "make the typing really fun"): what HE would
	# do — "Tomorrow night, as things stand: Ney attacks Mack at Swabia …" —
	# each on its own line, in the order's colour, before his answer.
	for night in nights:
		out += pad + Utils.bbcode_color(night, Utils.COLOR_COMMAND)
	if not missed.is_empty():
		out += pad + Utils.bbcode_color("Not taken: " + " · ".join(missed), Utils.COLOR_WARNING)
	if says != "":
		var speaker := "He says: "
		var face := ""
		# Row IC, Session 4 (IC-13): his NAME when the reading knows it, and
		# his portrait beside it (the small inline one - `VoiceLine`)
		if str(resp.get("marshal", "")) != "":
			speaker = _ui6_bb_escape(Utils.display_marshal_name(str(resp.get("marshal", "")))) + ": "
			face = VoiceLine.portrait_bbcode(str(resp.get("marshal", "")))
		out += pad + face + Utils.bbcode_color(speaker, Utils.COLOR_INFO) + Utils.bbcode_color(says, Utils.COLOR_TEXT)
	var understood := str(resp.get("understood", "")).strip_edges()
	if understood != "":
		out += pad + Utils.bbcode_color("Enter sends: ", Utils.COLOR_INFO) \
			+ Utils.bbcode_color(_ui6_bb_escape(understood), Utils.COLOR_GOLD)
		# (pressed in the real client) the order the dropped words MEANT stands on
		# its own line, said for what it is - at the end of the first line, in
		# brackets, nothing said what it was
		var offered := _readback_chip_links(resp)
		if offered != "":
			# (the blind reading: "it is not clear whether I can click it") a press
			# writes it on the line - nothing is sent
			out += pad + Utils.bbcode_color("Or press to write: ", Utils.COLOR_INFO) + offered
	return out


func _readback_understood(line: String) -> String:
	"""Row IC, Session 2 (IC-8): the line AS UNDERSTOOD, when the reading on
	screen is of exactly `line` and carries one - what Enter then sends."""
	if line == "" or _readback_last.is_empty() or _readback_row == null or not _readback_row.visible:
		return ""
	if str(_readback_last.get("line", "")).strip_edges() != line:
		return ""
	return str(_readback_last.get("understood", "")).strip_edges()


func _readback_part_hex(role: String, ask: bool) -> String:
	"""A part's ink by its role (the design's §3.5)."""
	match role:
		"head":
			return Utils.COLOR_WARNING if ask else Utils.COLOR_TEXT
		"warn":
			return Utils.COLOR_WARNING
		"bad":
			return Utils.COLOR_ERROR
	return Utils.COLOR_INFO


var _price_rx: RegEx = null


func _readback_price_in_hand(words: String) -> String:
	"""IC3-N1 (row FR, Session FR-1 — the blind readers: "actions" never said
	what it is): a plain price under the line is said against the actions in
	hand — "2 actions of the 4 in hand", the order card's own words — so the
	word reads as the pool the counter shows. Only "1 action" / "N actions",
	and only once the counter knows its pool."""
	if int(max_actions) <= 0:
		return words
	if _price_rx == null:
		_price_rx = RegEx.create_from_string("^\\d+ actions?$")
	if _price_rx.search(words) == null:
		return words
	return words + " of the %d in hand" % int(actions_remaining)


func _readback_chips(resp: Dictionary, ask: bool) -> String:
	"""The reading's candidates as links — `fill:N` FILLS the line with
	candidate N's whole line; it never sends."""
	# Row IC, Session 2: while a part of the line blocks, the offers stand on
	# their own line below "Enter sends" (`_readback_task_lines`)
	if str(resp.get("understood", "")).strip_edges() != "":
		return ""
	var links := _readback_chip_links(resp)
	if links == "":
		return ""
	return (" " + Utils.bbcode_color("—", Utils.COLOR_INFO) + " " + links
		+ (Utils.bbcode_color("?", Utils.COLOR_WARNING) if ask else ""))


func _readback_chip_links(resp: Dictionary) -> String:
	"""The candidates as `fill:N` links, a space between them ("" for none)."""
	var cands = resp.get("candidates", [])
	if not (cands is Array) or (cands as Array).is_empty():
		return ""
	var links := PackedStringArray()
	for i in range(mini((cands as Array).size(), READBACK_CHIPS_MAX)):
		var c = cands[i]
		if not (c is Dictionary):
			continue
		var label := str((c as Dictionary).get("label", "")).strip_edges()
		if label == "":
			continue
		# IC3-N1: what the chip does rides as its hover — the hint INSIDE the link
		# (the `bb_button_chip` idiom), so the whole chip is still the target.
		links.append("[url=fill:%d]%s[/url]" % [i, Utils.bb_hint(Utils.bbcode_color(
			"[lb]" + _ui6_bb_escape(label) + "[rb]", Utils.COLOR_GOLD), READBACK_FILL_TIP)])
	return " ".join(links)


func _readback_fit_now() -> void:
	"""The row's height is its wrapped lines' (no fit_content) — at most its
	share of the view (FR1-2); a longer reading scrolls in its own row, its
	head first."""
	if _readback_row == null or not is_instance_valid(_readback_row) or not _readback_row.visible:
		return
	# FR1-2: the log yields its floor while the reading stands, then the reading
	# takes the room that is left (the window's head stays in view)
	if output_scroll != null:
		var floor_now := _fr1_log_floor(_desk_mode_now)
		if absf(output_scroll.custom_minimum_size.y - floor_now) > 0.5:
			output_scroll.custom_minimum_size.y = floor_now
	var h := float(_readback_row.get_content_height())
	var cap := _fr1_readback_room()
	var capped := cap > 0.0 and h > cap
	if _readback_row.scroll_active != capped:
		_readback_row.scroll_active = capped
	if capped:
		# whole lines only (pressed: the row's foot cut a line in half) — the
		# reading's own average line, its paragraphs' gaps shared among them
		var line_px := h / float(maxi(1, _readback_row.get_line_count()))
		h = maxf(line_px, floorf(cap / line_px) * line_px)
	if absf(_readback_row.custom_minimum_size.y - h) > 0.5:
		_readback_row.custom_minimum_size = Vector2(0.0, h)


func _on_readback_meta_clicked(meta) -> void:
	"""A candidate FILLS the line with its whole line and puts the caret at
	its end — the player's own draft, repaired by his click (Ctrl+Z in the
	line undoes it); `cabinet:open` opens the Cabinet as F1 does. Nothing is
	sent: Enter stays the player's."""
	var m := str(meta)
	if m == "cabinet:open":
		if not _is_modal_dialog_open():
			_open_diplomacy_wizard()
		return
	if not m.begins_with("fill:") or command_input == null or not command_input.editable:
		return
	var i := int(m.substr(5))
	var cands = _readback_last.get("candidates", [])
	if not (cands is Array) or i < 0 or i >= (cands as Array).size() or not (cands[i] is Dictionary):
		return
	var line := str((cands[i] as Dictionary).get("line", "")).strip_edges()
	if line == "":
		return
	command_input.text = line
	command_input.caret_column = line.length()
	command_input.grab_focus()
	_resume_editing()
	_on_command_text_changed(command_input.text)


static func _ui6_bb_escape(text: String) -> String:
	"""Words that may carry a bracket (the player's own token, echoed) as
	text, never as a tag."""
	return text.replace("[", "\u0001").replace("]", "[rb]").replace("\u0001", "[lb]")


# ── UI6-X1: the persisted history offers only what the board shows ─────────

func _history_line_is_safe(line: String) -> bool:
	"""A remembered line may be OFFERED (the completer's first step) or WALKED
	(Up / Down) only when every word in it stands on today's board
	(`_history_known_words`; a number always does). The client keeps no roster
	of who is hidden, so the test is a whitelist: a fogged commander's name —
	or a typo — is on none of its lists and the line is withheld. Before the
	first board of a session nothing naming a marshal is offered (fail closed)."""
	var known := _history_known_words()
	for word in _history_words(line):
		var w := str(word)
		if w.is_valid_int():
			continue
		if not known.has(w):
			return false
	return true


func _history_safe_lines() -> Array:
	"""The remembered lines today's board can stand behind, oldest first."""
	var out: Array = []
	for past in command_history:
		if _history_line_is_safe(str(past)):
			out.append(past)
	return out


func _history_known_words() -> Dictionary:
	"""Every word today's board can stand behind: our marshals, the corps in
	sight (the backend's fog-filtered `enemies`), every province, the
	completer's own verbs and continuations, the client's verb words, the
	words after which the line waits for a name, and a few joining words.
	Built once a board (`_remember_game_state` drops it)."""
	if _history_known_built:
		return _history_known
	var known := {}
	for w in HISTORY_JOIN_WORDS:
		known[str(w)] = true
	for w in _NAME_SLOT_WORDS:
		known[str(w)] = true
	for row in _MARSHAL_VERBS:
		_history_add_words(known, str(row[0]))
	for row in _CONTINUATIONS:
		_history_add_words(known, str(row[1]))
	for row in _BARE_COMMANDS:
		_history_add_words(known, str(row[0]))
	for pair in UI5_VERB_WORDS:
		_history_add_words(known, str(pair[0]))
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			_history_add_words(known, str(key))
			_history_add_words(known, Utils.humanize_entity_name(str(key)))
	var enemies = _last_game_state.get("enemies", {})
	if enemies is Dictionary:
		for key in enemies.keys():
			_history_add_words(known, str(key))
			_history_add_words(known, Utils.humanize_entity_name(str(key)))
	for region in _region_names():
		_history_add_words(known, str(region))
	_history_known = known
	_history_known_built = true
	return known


static func _history_add_words(known: Dictionary, text: String) -> void:
	for w in _history_words(text):
		known[str(w)] = true


static func _history_words(text: String) -> PackedStringArray:
	"""A line's words, as the history's test reads them: lower case, split at
	anything that is not a letter or a digit (a comma, an apostrophe, a
	hyphen, a typographic mark)."""
	var clean := ""
	for ch in text.to_lower():
		var c: String = str(ch)
		var code: int = c.unicode_at(0)
		var letter: bool = (code >= 48 and code <= 57) or (code >= 97 and code <= 122) \
			or (code > 191 and not HISTORY_BREAKS.contains(c))
		clean += c if letter else " "
	return clean.split(" ", false)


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


func _ic_apply_desk_mode(mode: String) -> void:
	"""The lines' seat for the desk's form: one line at the head of the slim
	bar (the compact view); else the card at the map's top-left corner."""
	if _desk_lines == null or not is_instance_valid(_desk_lines) or _desk_card == null:
		return
	var layout := get_node_or_null(DESK_PATH)
	if mode == "bar" and layout != null:
		if _desk_lines.get_parent() != layout:
			_desk_lines.reparent(layout, false)
		if _desk_lines.get_index() != 0:
			layout.move_child(_desk_lines, 0)
		_desk_lines.set_foldable(false)
		_desk_lines.set_mode("line")
	else:
		if _desk_lines.get_parent() != _desk_card:
			_desk_lines.reparent(_desk_card, false)
		_desk_lines.set_foldable(true)
		_desk_lines.set_mode("full")
	_ic_queue_fit_card()


func _ic_queue_fit_card() -> void:
	"""One fit a frame, for a few frames (a wrapped row's height is known only
	once its width has been laid out); a fit that changes nothing ends them."""
	_ic_fit_passes = 4
	if _ic_fit_queued:
		return
	_ic_fit_queued = true
	_ic_fit_card.call_deferred()


func _ic_fit_card() -> void:
	"""The card stands at the top-left corner of the map's room — under the
	top bar, beside the 32:9 column or over the desk's corner of the map —
	as wide as IC_CARD_SHARE of that room (between its floor and ceiling) and
	as tall as its lines. It steps right of the command window where the
	window reaches that high, and goes with the HUD (H) and the campaign."""
	_ic_fit_queued = false
	if _desk_card == null or not is_instance_valid(_desk_card) or _desk_lines == null:
		return
	var shown: bool = _desk_mode_now != "bar" and not _hud_hidden and not _campaign_over \
			and _desk_lines.get_parent() == _desk_card and _desk_lines.visible
	var before := Rect2(_desk_card.position, _desk_card.size)
	var at: Vector2 = _desk_card.position
	if shown:
		var band := Utils.hud_band(size)
		var short_view: bool = size.y < IC_CARD_SHORT_VIEW
		var width: float = clampf(floorf((band.y - band.x) * (IC_CARD_WIDE_SHARE if short_view else IC_CARD_SHARE)),
				IC_CARD_MIN_WIDTH, IC_CARD_WIDE_WIDTH if short_view else IC_CARD_WIDTH)
		at = Vector2(band.x + Utils.HUD_MARGIN,
				TOP_BAR_RESERVED_PX + Utils.top_bar_growth() + Utils.HUD_MARGIN)
		if not is_equal_approx(_desk_card.custom_minimum_size.x, width):
			_desk_card.custom_minimum_size = Vector2(width, 0.0)
		var want := Vector2(width, _desk_card.get_combined_minimum_size().y)
		if not _desk_card.size.is_equal_approx(want):
			_desk_card.size = want
		if bottom_left_ui != null and bottom_left_ui.visible:
			var desk_rect: Rect2 = bottom_left_ui.get_global_rect()
			if desk_rect.intersects(Rect2(at, want)):
				at.x = desk_rect.end.x + Utils.HUD_MARGIN
			# Never past the band's right edge (the review: a window dragged
			# wide pushed the card off the view). Where the window leaves it
			# no room at all — raised tall AND wide — the card steps away
			# until the window goes back (a raise lasts until the next send).
			at.x = minf(at.x, maxf(band.x + Utils.HUD_MARGIN, band.y - Utils.HUD_MARGIN - width))
			if desk_rect.intersects(Rect2(at, want)):
				shown = false
	# ONE write of its showing a fit (a show-then-hide inside one fit would
	# raise the signals that queue the next fit, for ever).
	if _desk_card.visible != shown:
		_desk_card.visible = shown
	if shown and not _desk_card.position.is_equal_approx(at):
		_desk_card.position = at
	_push_map_label_avoid_rects()
	_ic_fit_passes -= 1
	var settled: bool = Rect2(_desk_card.position, _desk_card.size).is_equal_approx(before)
	if _ic_fit_passes > 0 and not (settled and _ic_fit_passes < 3):
		_ic_fit_queued = true
		_ic_fit_card.call_deferred()


func _ic_desk_card_rect() -> Rect2:
	"""The card's drawn rect (empty while it does not stand) — the map's names
	dodge it (`_push_map_label_avoid_rects`)."""
	if _desk_card == null or not is_instance_valid(_desk_card) or not _desk_card.visible:
		return Rect2()
	return _desk_card.get_global_rect()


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


func _ic_go_to_marshal(key: String) -> void:
	"""Select the corps (on an empty line) and put the camera on him."""
	if key == "" or not _own_field_marshal(key):
		return
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	if _order_input_ready() and command_input.text.strip_edges() == "" and _order_marshal != key:
		_select_marshal(key)
	if map_area != null and map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(key)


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


# ════════════════════════════════════════════════════════════════════════════
# Row IC, directives (November 19, 2026) — named armies and the war goal
# ════════════════════════════════════════════════════════════════════════════

func _ic_take_armies(response) -> void:
	"""A reply's `armies` (absent = none): the chips beside the marshals'."""
	if not (response is Dictionary):
		return
	var raw = (response as Dictionary).get("armies", [])
	_ic_armies = raw if raw is Array else []
	if _marshal_row != null and is_instance_valid(_marshal_row) and _marshal_row.has_method("set_armies"):
		_marshal_row.set_armies(_ic_armies)
	_ui6_mark_selected()


func _ic_army_row(army_name: String) -> Dictionary:
	for row in _ic_armies:
		if row is Dictionary and str(row.get("name", "")) == army_name:
			return row
	return {}


func _ic_army_field_members(army_name: String) -> Array:
	"""The army's men standing in the field on the last board, in its order."""
	var out: Array = []
	var members = _ic_army_row(army_name).get("members", [])
	if members is Array:
		for key in members:
			if _own_field_marshal(str(key)):
				out.append(str(key))
	return out


func _ic_army_matching(keys: Array) -> String:
	"""The army whose men in the field are exactly `keys` (two or more), or ""."""
	if keys.size() < 2:
		return ""
	for row in _ic_armies:
		if not (row is Dictionary):
			continue
		var field := _ic_army_field_members(str(row.get("name", "")))
		if field.size() != keys.size():
			continue
		var same := true
		for key in keys:
			if not field.has(str(key)):
				same = false
				break
		if same:
			return str(row.get("name", ""))
	return ""


func _on_army_chip_pressed(army_name: String) -> void:
	"""An army's chip: its corps in the field are selected — two or more as a
	group (the card's group face: Hold, Fortify, Drill, or a click on a
	province), one alone as his own selection. With a draft on the line the
	chip writes the army's name at the caret, as a marshal's chip writes his."""
	if command_input == null:
		return
	if command_input.text.strip_edges() != "":
		var at: int = int(command_input.caret_column)
		command_input.text = command_input.text.substr(0, at) + army_name + command_input.text.substr(at)
		command_input.caret_column = at + army_name.length()
		command_input.grab_focus()
		_resume_editing()
		_refresh_draft_glow()
		return
	if not _order_input_ready():
		return
	var members := _ic_army_field_members(army_name)
	if members.is_empty():
		add_output("[color=#" + Utils.COLOR_WARNING + "]No corps of the " + army_name
			+ " is in the field, Sire.[/color]")
		return
	if members.size() == 1:
		_select_marshal(str(members[0]))
	else:
		_group_from_army = army_name
		_set_order_group(members)
		_group_from_army = army_name   # (kept past the group's own refresh)
		_ic_group_army_on_card()
	if map_area != null and map_area.has_method("focus_on_marshal"):
		map_area.focus_on_marshal(str(members[0]))


func _ic_group_army_on_card() -> void:
	"""The selection card's army buttons for the group held now: "Disband" when
	it is exactly an army, "Save as" when it was picked from one and changed,
	else "Name this army…"."""
	if _selection_card == null or not is_instance_valid(_selection_card) \
			or not _selection_card.has_method("set_group_army"):
		return
	var exact := _ic_army_matching(_order_group)
	if exact != "":
		_selection_card.set_group_army(exact, true)
	elif _group_from_army != "" and not _ic_army_row(_group_from_army).is_empty():
		_selection_card.set_group_army(_group_from_army, false)
	else:
		_selection_card.set_group_army("", false)
	if _marshal_row != null and is_instance_valid(_marshal_row) and _marshal_row.has_method("set_selected_army"):
		_marshal_row.set_selected_army(exact)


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


func _ic_group_address(keys: Array) -> String:
	"""Who a composed line is for: the army's name when the group is exactly an
	army in the field ("Army of Italy" — the list is titled by it and the reply
	names it), else the men by name ("Ney, Davout and Soult")."""
	var exact := _ic_army_matching(keys)
	return exact if exact != "" else _ic_names_line(keys)


func _ic_group_place(keys: Array) -> String:
	"""The province most of the group stands in (the first among equals)."""
	var counts := {}
	var best := ""
	for key in keys:
		var place := str(_marshal_entry(str(key)).get("location", ""))
		if place == "":
			continue
		counts[place] = int(counts.get(place, 0)) + 1
		if best == "" or int(counts[place]) > int(counts[best]):
			best = place
	return best


func _on_name_army() -> void:
	""""Name this army…": the order that forms it is written on the line with
	its name selected — Enter forms it, typing replaces the name first (free)."""
	if _order_group.size() < 2 or command_input == null or not command_input.editable:
		return
	var keys := _order_group.duplicate()
	var place := _ic_group_place(keys)
	var army_name := ("Army of " + place) if place != "" else "Army of the Emperor"
	var line := "form the " + army_name + " with " + _ic_names_line(keys)
	_clear_order_selection()
	command_input.text = line
	command_input.grab_focus()
	_resume_editing()
	var start := line.find(army_name)
	command_input.select(start, start + army_name.length())
	command_input.caret_column = start + army_name.length()
	_refresh_draft_glow()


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


func _on_army_task(army_name: String) -> void:
	"""Row IC, Session 3b: "Give it a task…" on an army's card — the staff
	writes a ready task for the army on the command line (`GET /task_presets`
	with `army`: its commander's own idea, said to the army). Nothing is sent:
	the reading under the line says who commands and what it costs, and Enter
	shows the list."""
	if army_name == "" or api_client == null or not api_client.has_method("get_army_task"):
		return
	api_client.get_army_task(army_name, func(response): _on_army_task_line(army_name, response))


func _on_army_task_line(army_name: String, response) -> void:
	var line := ""
	if typeof(response) == TYPE_DICTIONARY and bool(response.get("success", false)):
		line = str(response.get("line", ""))
	if line == "":
		line = army_name + ", take "   # the staff had no idea: the player names the place
	_clear_order_selection()
	_write_on_the_line(line)
	_resume_editing()
	ToastLayer.say("A task for the " + army_name + " is on the command line — change it, or press Enter to see the list.", "")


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
