extends Control

# =============================================================================
# PROJECT SOVEREIGN - Notification Rail
# =============================================================================
# Persistent notice rail for informational events. Lives below the top bar so it
# no longer competes with Envoys/DP/threat controls, and expands downward from
# the rail instead of the viewport corner.
# =============================================================================

signal notification_dismissed(notification_id: String)
signal notification_review_requested(review_target: String, route_id: String, war_id: String)
# UX23-A: a row that can DO the thing it announces. The rail never sends a
# command itself — it names one, and main.gd puts it through the same typed
# pipeline a chip or the terminal would (latch, echo, history, refresh).
signal notification_action_requested(command: String)
# UXR3-1 / 18 (Pre-Deploy S12 part 2): the mission row's Recall chip FILLS the
# command line with the backend's own order and never sends it — the player
# presses Enter (the tutor chip's idiom, main._on_tutorial_suggest_command).
signal suggest_command(command: String)
# Session UI-5 (D6): a notice that names a province can take the player there.
# main.gd connects it to the map's focus_on_region.
signal show_on_map_requested(region: String)

const MAX_VISIBLE_ICONS := 6
# S14G-25 (Pre-Deploy S14h part 2, October 26, 2026): the mission chip's suffix while
# Talleyrand carries a letter - the SAME words the top bar's summary prints
# (`diplomacy.MISSION_PAUSED_SUFFIX`; tests/test_s14h_p2_row25.py pins the pair).
const MISSION_PAUSED_SUFFIX := "paused — carrying a letter"
const MAX_VISIBLE_COMMITMENTS_PER_TURN := 2
const DETAIL_PANEL_MIN_WIDTH := 280.0
const DETAIL_PANEL_MAX_WIDTH := 340.0
const DETAIL_PANEL_GAP := 6.0
# UXR-2 part 5: the detail body is bounded by the room below the panel's top
# (this margin kept under it) and scrolls past it; never shorter than this.
const DETAIL_PANEL_BOTTOM_MARGIN := 12.0
const DETAIL_BODY_MIN_HEIGHT := 60.0

const PRIORITY_COLORS = {
	2: Color(0.85, 0.25, 0.25, 1.0),
	1: Color(0.85, 0.6, 0.2, 1.0),
	0: Color(0.35, 0.55, 0.75, 1.0),
}

const PRIORITY_BORDER_COLORS = {
	2: Color(1.0, 0.4, 0.4, 1.0),
	1: Color(1.0, 0.75, 0.35, 1.0),
	0: Color(0.5, 0.7, 0.9, 1.0),
}

const TYPE_ICONS = {
	"save_failed": "SAV",
	"coalition_declared": "WAR",
	"balance_of_europe_shifted": "BOE",
	"amends_offered": "AMD",
	"hard_reject_posture_triggered": "HRT",
	"hard_reject_posture_cleared": "HRC",
	"diplomatic_treaty_broken": "BRK",
	"commitment_paradox": "OAT",
	"commitment_paradox_resolved": "WND",
	"witness_strike_recorded": "EYE",
	"call_to_arms_refused_offensive": "PCT",
	"call_to_arms_refused_defensive": "ALY",
	"call_to_arms_honored_costly": "OAT",
	"bargain_fulfilled": "HON",
	"bargain_breached": "BRK",
	"bargain_voided": "LAP",
	"bargain_ratified": "BAG",
	"bargain_triggered": "ACT",
	"diplomatic_proposal": "ENV",
	"diplomatic_proposal_result": "RPT",
	"treaty_signed": "TRT",
	"treaty_broken": "BRK",
	"war_declared": "WAR",
	"vassal_rebellion": "RBL",
	"vassal_rebellion_imminent": "LOY",
	"dp_insufficient": "DP",
	"turn_limit_warning": "TMR",
	"defeat_imminent_warning": "DNG",
	# UX23-A: the two reward rows fell through to the priority default ("INF"
	# / "NEW"), which names neither the marshal nor the matter — and the rail
	# is now the surface the reward is GRANTED from, so the player has to be
	# able to pick it out of six pills first.
	"dotation_expectation": "PAY",
	"dotation_erosion": "PAY",
	# Aug 30, 2026 visual pass — found ON SCREEN, not by a test. With the
	# review's own `buildings_damaged` join in place the live rail STILL
	# carried two anonymous "INF" pills: PT-J4's bench notice and HC-G's
	# Gazette. Same defect, same shape — a producer shipped without its
	# renderer join — and both are player-facing rows that named nothing.
	"commission_available": "MAR",
	"gazette_published": "GAZ",
	# Aug 30, 2026 review: the same fallthrough, one slice later. The [V-6]
	# damage-legibility work added the `buildings_damaged` producer so "the
	# damage announces itself" and never made the renderer join, so a wrecked
	# market or depot arrived as the anonymous priority pill "INF" — naming
	# neither the province nor the matter, in a rail the player scans by icon.
	"buildings_damaged": "DMG",
	# ── REV-V3 (Aug 31, 2026): the rail's unmapped tail ──────────────────
	# The Aug 30 review measured 33 of the backend's 57 notification types
	# with no renderer join, arriving as the anonymous priority pill "INF" /
	# "NEW" / "ALT" — naming neither the subject nor the matter, in a rail
	# the player scans by icon. Re-measuring with an AST census over every
	# `create_notification` producer found FOUR more the constant list could
	# not see (three shipped as bare string literals, one derived from
	# SETTLEMENT_ROUTES), and three of the filed 33 that no producer has ever
	# emitted — those stand in `notifications.RAIL_EXEMPT_TYPES` with their
	# reason instead.
	#
	# Both maps are keyed identically on purpose: a label without a glyph is
	# a half-join, which is the mistake `buildings_damaged` shipped with.
	# The label is a FALLBACK (the glyph blanks the button text), so it only
	# shows if an SVG fails to load — but it must still name the matter.

	# The marshal and his corps
	"strategic_order_complete": "ARR",
	"forced_retreat_order_voided": "RTR",
	"friendly_fire_trust": "FFR",
	"reckless_cavalry_action": "CAV",
	"counter_punch_earned": "CTR",
	"battle_day_awaits": "DAY",
	"drill_cancelled": "DRL",
	"marshal_defied_order": "DFY",
	"marshal_commissioned": "CMS",
	"marshal_last_stand": "ENC",
	# PC15-10 B1: a marshal waits in the antechamber (an AUDIENCE-tier
	# petition — the row's button opens his card; no modal).
	"jealousy_confrontation": "AUD",
	"rivalry_confrontation": "RIV",
	"vindication_expired": "VIN",

	# Men, money and land
	"manpower_depleted": "DRY",
	"manpower_replenished": "MEN",
	"bankruptcy_escalation": "BNK",
	"rente_defaulted": "RNT",
	"estate_lost": "EST",
	"estate_confiscated": "SZD",

	# The map of Europe
	"nation_formed": "PRC",
	"nation_eliminated": "END",

	# The coalition ladder, and what becomes of one
	"coalition_threat_tension": "TNS",
	"coalition_murmurs": "MUR",
	"coalition_brewing": "BRW",
	"coalition_member_peaced": "SEP",
	"coalition_dissolved": "DIS",
	"coalition_cooldown_ended": "CDN",
	"alliance_cascade_war": "CSC",

	# The satellites
	"vassal_courting_detected": "CRT",
	"defection_cascade": "CSD",

	# The chancery and the peace table
	"sabotage_discovered": "SAB",
	"diplo_auto_downgrade": "DWN",
	"incoming_settlement_offer": "OFR",
	"settlement_terms_request_result": "TRM",
	"ally_settlement_petition": "PET",
	"settlement_summary": "STL",
	"armistice_expired": "ARM",

	# IQ-4 "The Cabinet Is Visible": Talleyrand's running mission — one row
	# per mission, refreshed while it runs, re-issued on each change of state.
	"diplomatic_mission": "MSN",

	# DDB-X6 (Pre-Deploy S13b part 4): the sea's state changes — a blockade
	# on France begins or lifts, a diversion window opens or shuts.
	"naval_state_changed": "SEA",

	# T0-A TURN-1 (November 6, 2026): a court's AI turn raised — said, not fogged.
	"court_turn_failed": "ERR",
}

# UI-6: real glyphs for the rail (phosphor white silhouettes on the priority-
# colored pill). Types absent here fall back to the legacy 3-letter code.
const TYPE_ICON_SVGS = {
	"save_failed": "floppy-disk",
	"coalition_declared": "sword",
	"balance_of_europe_shifted": "scales",
	"amends_offered": "handshake",
	"hard_reject_posture_triggered": "x-circle",
	"hard_reject_posture_cleared": "check-circle",
	"diplomatic_treaty_broken": "warning",
	"commitment_paradox": "warning-circle",
	"commitment_paradox_resolved": "check-circle",
	"witness_strike_recorded": "eye",
	"call_to_arms_refused_offensive": "flag-banner",
	"call_to_arms_refused_defensive": "flag-banner",
	"call_to_arms_honored_costly": "flag-banner",
	"bargain_fulfilled": "check-circle",
	"bargain_breached": "warning",
	"bargain_voided": "hourglass",
	"bargain_ratified": "scroll",
	"bargain_triggered": "bell",
	"diplomatic_proposal": "scroll",
	"diplomatic_proposal_result": "info",
	"treaty_signed": "check",
	"treaty_broken": "warning",
	"war_declared": "sword",
	"vassal_rebellion": "castle-turret",
	"vassal_rebellion_imminent": "warning",
	"dp_insufficient": "coins",
	"turn_limit_warning": "hourglass-high",
	"defeat_imminent_warning": "warning-circle",
	# UX23-A: a purse for the expectation, the medal he has not been given
	# for the neglect. The pill colour already carries the urgency (NORMAL vs
	# HIGH), so the glyphs carry the subject instead.
	"dotation_expectation": "coins",
	"dotation_erosion": "medal",
	# The glyphs for the rows the Aug 30 review and its visual pass caught: a
	# wrecked works, a bench of officers waiting to be commissioned, and the
	# newspaper. `buildings_damaged` had been given a LABEL and no glyph — a
	# half-join, caught by this round's own floor pin rather than on screen.
	"buildings_damaged": "house",
	"commission_available": "users-three",
	"gazette_published": "book-open",
	# ── REV-V3 (Aug 31, 2026) ────────────────────────────────────────────
	# Every glyph below exists under assets/ui/icons/phosphor (a name with no
	# SVG renders NOTHING, which is worse than the pill it replaced — pinned).
	# Glyphs are a FAMILY signal, not a unique id: this file already runs
	# `warning` six times and `check-circle` six times, and the tooltip is
	# what names the particular matter. So rows that mean the same KIND of
	# thing deliberately share one — `hourglass` is "a window closed",
	# `flag` is "a nation's standing changed", `warning-circle` is the
	# coalition alarm whose rung the pill COLOUR already carries.

	# The marshal and his corps
	"strategic_order_complete": "arrow-right",
	"forced_retreat_order_voided": "arrow-arc-left",
	"friendly_fire_trust": "warning",
	"reckless_cavalry_action": "horse",
	"counter_punch_earned": "shield-check",
	"battle_day_awaits": "sword",
	"drill_cancelled": "hourglass",
	"marshal_defied_order": "x-circle",
	"marshal_commissioned": "medal-military",
	# NOT sovereign-only, despite the Emperor's copy: the ordinary cornered
	# marshal raises the same row, and both ask the player to answer.
	"marshal_last_stand": "shield",
	"jealousy_confrontation": "scales",
	"rivalry_confrontation": "scales",
	"vindication_expired": "hourglass",

	# Men, money and land
	"manpower_depleted": "minus",
	"manpower_replenished": "plus",
	"bankruptcy_escalation": "bank",
	"rente_defaulted": "coins",
	"estate_lost": "house",
	"estate_confiscated": "house",

	# The map of Europe — a flag raised, a flag struck
	"nation_formed": "flag",
	"nation_eliminated": "flag",

	# The coalition ladder, and what becomes of one
	"coalition_threat_tension": "warning-circle",
	"coalition_murmurs": "warning-circle",
	"coalition_brewing": "warning-circle",
	"coalition_member_peaced": "handshake",
	"coalition_dissolved": "arrows-out",
	"coalition_cooldown_ended": "hourglass",
	"alliance_cascade_war": "sword",

	# The satellites
	"vassal_courting_detected": "eye",
	"defection_cascade": "castle-turret",

	# The chancery and the peace table
	"sabotage_discovered": "magnifying-glass",
	"diplo_auto_downgrade": "caret-down",
	"incoming_settlement_offer": "scroll",
	"settlement_terms_request_result": "x-circle",
	"ally_settlement_petition": "flag-banner",
	"settlement_summary": "check",
	"armistice_expired": "hourglass",

	# IQ-4: Talleyrand's mission — his book of instructions.
	"diplomatic_mission": "book-open",

	# DDB-X6: the sea — the map of its crossings.
	"naval_state_changed": "map-trifold",

	# T0-A TURN-1: the court's turn broke.
	"court_turn_failed": "warning-circle",
}

const ROUTE_ICON_SVGS = {
	"icon_balance_of_europe": "scales",
	"icon_amends_offered": "handshake",
	"icon_hard_reject": "x-circle",
	"icon_chancery_reopened": "check-circle",
	"icon_treaty_broken": "warning",
	"icon_treaty_dragged": "clock",
	"icon_paradox": "warning-circle",
	"icon_paradox_resolved": "check-circle",
	"icon_witness_strike": "eye",
	"icon_call_refused_offensive": "flag-banner",
	"icon_call_refused_defensive": "flag-banner",
	"icon_call_honored_costly": "flag-banner",
	"icon_bargain_honoured": "check-circle",
	"icon_bargain_broken": "warning",
	"icon_bargain_lapsed": "hourglass",
	"icon_bargain_sealed": "scroll",
	"icon_bargain_activated": "bell",
}

const ROUTE_ICON_TEXT = {
	"icon_balance_of_europe": "BOE",
	"icon_amends_offered": "AMD",
	"icon_hard_reject": "HRT",
	"icon_chancery_reopened": "HRC",
	"icon_treaty_broken": "BRK",
	"icon_treaty_dragged": "TRT",
	"icon_paradox": "OAT",
	"icon_paradox_resolved": "WND",
	"icon_witness_strike": "EYE",
	"icon_call_refused_offensive": "PCT",
	"icon_call_refused_defensive": "ALY",
	"icon_call_honored_costly": "OAT",
	"icon_bargain_honoured": "HON",
	"icon_bargain_broken": "BRK",
	"icon_bargain_lapsed": "LAP",
	"icon_bargain_sealed": "BAG",
	"icon_bargain_activated": "ACT",
}

const COMMITMENTS_EVENT_TYPES = {
	"balance_of_europe_shifted": true,
	"amends_offered": true,
	"hard_reject_posture_triggered": true,
	"hard_reject_posture_cleared": true,
	"diplomatic_treaty_broken": true,
	"commitment_paradox": true,
	"commitment_paradox_resolved": true,
	"witness_strike_recorded": true,
	"call_to_arms_refused_offensive": true,
	"call_to_arms_refused_defensive": true,
	"call_to_arms_honored_costly": true,
	"bargain_fulfilled": true,
	"bargain_breached": true,
	"bargain_voided": true,
	"bargain_ratified": true,
	"bargain_triggered": true,
}

@onready var rail_panel: PanelContainer = $RailPanel
@onready var icon_container: HBoxContainer = $RailPanel/RailLayout/IconContainer
# UXR3-F10 (Pre-Deploy S12 part 2): the "+N" badge is a button — it opens
# the notices queued behind the visible rail (it said they existed and gave
# no way to reach them).
@onready var overflow_label: Button = $RailPanel/RailLayout/OverflowLabel

var expanded_panel: PanelContainer = null
# UXR-2 part 5: the open panel's body, bounded by `_fit_expanded_body`.
var _expanded_body: RichTextLabel = null
var current_notifications: Array = []
# Music & Sound Core: notification ids the bell has already rung for.
var _audio_seen_ids: Dictionary = {}
var api_client = null
var _suspended: bool = false
# Session UI-5 (F03): at the compact view the rail folds to one count chip.
var _fold_chip: Button = null
var _rail_open: bool = false


func _ready():
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	rail_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	icon_container.mouse_filter = Control.MOUSE_FILTER_IGNORE
	overflow_label.mouse_filter = Control.MOUSE_FILTER_STOP
	overflow_label.pressed.connect(_on_overflow_pressed)
	_refresh_visibility()
	# UXR-2 (the anchors): the rail fills the top bar's slot, whose width is a
	# viewport fraction (`top_bar._fit_rail`); its 360 minimum is the floor.
	if get_parent() != null and get_parent().name == "NotificationArea":
		set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	# UXR-2 part 5: an open detail panel re-bounds its body when the window
	# or the Interface Scale changes the logical viewport under it.
	get_viewport().size_changed.connect(_on_viewport_size_changed)
	# Session UI-4: the rail holds what its slot holds (_render_rail)
	resized.connect(_on_rail_resized)
	_build_fold_chip()


func _build_fold_chip() -> void:
	"""F03: the count chip that stands for the rail at the compact view."""
	_fold_chip = Button.new()
	_fold_chip.name = "FoldChip"
	_fold_chip.theme_type_variation = &"CaptionButton"
	# The glyph at the nav width (EA-E1): the bell's 256-px source drawn bare
	# filled a third of the compact view (the interim shoot's catch).
	Utils.apply_button_icon(_fold_chip, Utils.ICON_PHOSPHOR + "bell.svg")
	_fold_chip.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_fold_chip.mouse_filter = Control.MOUSE_FILTER_STOP
	_fold_chip.visible = false
	_fold_chip.pressed.connect(_on_fold_chip_pressed)
	var layout: Node = icon_container.get_parent()
	layout.add_child(_fold_chip)
	layout.move_child(_fold_chip, 0)


func _is_folded() -> bool:
	return Utils.compact_view() and not _rail_open


func _on_fold_chip_pressed() -> void:
	_rail_open = not _rail_open
	_close_expanded_panel()
	_render_rail()


func _sync_fold() -> void:
	if _fold_chip == null:
		return
	var compact: bool = Utils.compact_view()
	if not compact:
		_rail_open = false
	_fold_chip.visible = compact and not current_notifications.is_empty()
	_fold_chip.text = "%d %s" % [current_notifications.size(), "▴" if _rail_open else "▾"]
	_fold_chip.tooltip_text = "Notices — click to %s the rail." % ("fold" if _rail_open else "open")
	icon_container.visible = not _is_folded()
	if _is_folded():
		overflow_label.visible = false
	_seat_folded_rail(_is_folded())


func _seat_folded_rail(folded: bool) -> void:
	"""Session UI-6 (November 13, 2026): folded, the rail is its bell chip
	alone at the slot's right edge — the "Imperial Box" words and the spacer
	step aside, so the compact view's top-right corner holds a small chip, not
	a 360-px band (the war chip stands under it; the map's labels dodge it).
	Unfolded, the panel spans the slot as authored."""
	var words := rail_panel.get_node_or_null("RailLayout/RailLabel") as Control
	var spacer := rail_panel.get_node_or_null("RailLayout/Spacer") as Control
	if words != null:
		words.visible = not folded
	if spacer != null:
		spacer.visible = not folded
	rail_panel.anchor_left = 1.0 if folded else 0.0
	rail_panel.anchor_right = 1.0
	rail_panel.offset_left = 0.0
	rail_panel.offset_right = 0.0
	rail_panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN if folded else Control.GROW_DIRECTION_BOTH


func rail_rect() -> Rect2:
	"""Session UI-6: where the rail stands on screen (its bell chip while it
	is folded at the compact view), or an empty rect while it is hidden — the
	war chip stands under it and the map's labels dodge it (main.gd)."""
	if rail_panel == null or not is_instance_valid(rail_panel) or not rail_panel.is_visible_in_tree():
		return Rect2()
	return rail_panel.get_global_rect()


func _on_viewport_size_changed() -> void:
	if expanded_panel != null:
		_position_expanded_panel()


func set_api_client(client):
	api_client = client


func set_suspended(suspended: bool):
	"""Hide the rail while a blocking modal owns focus."""
	_suspended = suspended
	if _suspended:
		_close_expanded_panel()
	_refresh_visibility()


func update_notifications(notifications: Array, silent: bool = false):
	# Music & Sound Core: ring the desk bell once per NEW notification id —
	# refreshes re-deliver the whole list every response, so dedupe by id.
	# S14E-D18 / S14E-X155 (S14f p3): a `silent` fill — the boot payload's
	# rail (`/test`) and a world swap's (a load, a new campaign) — marks every
	# id seen WITHOUT the bell: the rows standing when a campaign opens are not
	# news, and ringing once per row at the door was why the rail was left
	# empty until the first response. A row that arrives on a later (default,
	# non-silent) call still rings, exactly as before.
	# Row FUN, FUN-4 (Dec 8, 2026): a sleeping system's notices wait — every
	# row is kept, those of the systems awake are drawn, and a row hidden is
	# not marked seen, so it rings on the turn it first shows.
	_raw_notifications = notifications.duplicate()
	notifications = _awake_rows(notifications)
	for notif in notifications:
		var nid := str(notif.get("id", ""))
		if nid != "" and not _audio_seen_ids.has(nid):
			var priority: int = int(notif.get("priority", 0))
			AudioManager.hint_notification_priority(int(priority))
			_audio_seen_ids[nid] = true
			if not silent:
				AudioManager.play("notification")
				if str(notif.get("type", "")) == "coalition_declared":
					var ndet = notif.get("details", {})
					if ndet is Dictionary:
						var leader: String = str(ndet.get("leader") if ndet.get("leader") != null else "")
						if leader != "":
							AudioManager.play_anthem(leader)
	current_notifications = notifications.duplicate()
	_close_expanded_panel()
	_render_rail()
	_refresh_visibility()



# ═══ Row FUN, FUN-4 (Dec 8, 2026): systems wake when they matter ═══════════
# main.gd names the notice types of the systems still asleep (the reply's
# `wake`, or none when Settings shows every system from the first turn); the
# rail keeps every row the server sent and shows the rest.
var _raw_notifications: Array = []
var _hidden_types: Dictionary = {}


func set_hidden_types(types: Array, refill: bool = false) -> void:
	var wanted := {}
	for t in types:
		wanted[str(t)] = true
	if wanted == _hidden_types:
		return
	_hidden_types = wanted
	if refill:
		# the player's own switch (Settings) shows them: not news — each row
		# now shown is seen without the bell, then the rail is drawn again
		for row in _awake_rows(_raw_notifications):
			if row is Dictionary and str((row as Dictionary).get("id", "")) != "":
				_audio_seen_ids[str((row as Dictionary).get("id", ""))] = true
		update_notifications(_raw_notifications)


func hidden_types() -> Array:
	"""The notice types hidden now (read by the driven tests)."""
	return _hidden_types.keys()


func _awake_rows(rows: Array) -> Array:
	if _hidden_types.is_empty():
		return rows
	var out: Array = []
	for row in rows:
		if row is Dictionary and _hidden_types.has(str((row as Dictionary).get("type", ""))):
			continue
		out.append(row)
	return out

func _render_rail() -> void:
	"""The rail's icons: the first MAX_VISIBLE_ICONS of the rail's notices —
	and never more than its slot holds (Session UI-4, November 12, 2026: at the
	shipped 115 % six icons, the label and the "+N" ran ~140 px past the 360-px
	slot and off the screen's right edge on a turn-20 desk). The icons that do
	not fit join the "+N" queue — `_on_overflow_pressed` lists whatever the
	rail does not show."""
	for child in icon_container.get_children():
		icon_container.remove_child(child)
		child.queue_free()
	var rail_notifications = _visible_notifications_for_rail(current_notifications)
	_sync_fold()
	if _is_folded():
		return
	var visible_count: int = mini(rail_notifications.size(), MAX_VISIBLE_ICONS)
	for i in range(visible_count):
		var notif: Dictionary = rail_notifications[i]
		if str(notif.get("type", "")) == "diplomatic_mission":
			icon_container.add_child(_create_mission_row(notif))
		else:
			icon_container.add_child(_create_notification_icon(notif))
	_set_overflow(maxi(current_notifications.size() - visible_count, 0))
	var room: float = size.x
	while room > 0.0 and visible_count > 1 and rail_panel.get_combined_minimum_size().x > room + 0.5:
		var last: Node = icon_container.get_child(icon_container.get_child_count() - 1)
		icon_container.remove_child(last)
		last.queue_free()
		visible_count -= 1
		_set_overflow(maxi(current_notifications.size() - visible_count, 0))


func _set_overflow(hidden_count: int) -> void:
	overflow_label.visible = hidden_count > 0
	overflow_label.text = "+%d" % hidden_count
	overflow_label.tooltip_text = "%d more notices queued behind the rail — click to list them." % hidden_count


func _on_rail_resized() -> void:
	"""The slot changed width (the window, the Interface Scale, the HUD band):
	the rail re-counts what it holds — its open panel stays where it is."""
	if current_notifications.is_empty():
		return
	_render_rail()


func _refresh_visibility():
	visible = (not _suspended) and not current_notifications.is_empty()


func _create_notification_icon(notif: Dictionary) -> Button:
	var priority = int(notif.get("priority", 0))
	var color = PRIORITY_COLORS.get(priority, PRIORITY_COLORS[0])
	var border_color = PRIORITY_BORDER_COLORS.get(priority, PRIORITY_BORDER_COLORS[0])

	var btn = Button.new()
	btn.custom_minimum_size = Vector2(38, 28)
	btn.text = _icon_text_for(notif)
	btn.tooltip_text = Utils.humanize_nation_keys_in_text(str(notif.get("title", "Notification")))
	btn.mouse_filter = Control.MOUSE_FILTER_STOP
	btn.focus_mode = Control.FOCUS_NONE

	# UI-6: a real glyph when one is mapped — white phosphor silhouette on the
	# priority-colored pill; unmapped types keep the legacy 3-letter code.
	var icon_svg = _icon_svg_for(notif)
	if icon_svg != "":
		var icon_tex = load(Utils.ICON_PHOSPHOR + icon_svg + ".svg")
		if icon_tex != null:
			btn.text = ""
			btn.icon = icon_tex
			btn.expand_icon = true
			btn.icon_alignment = HORIZONTAL_ALIGNMENT_CENTER
			# Session UI-2: the glyph in its urgency's colour on a dark roundel.
			var ink: Color = (color as Color).lightened(0.35)
			for icon_state in ["icon_normal_color", "icon_hover_color", "icon_pressed_color", "icon_focus_color"]:
				btn.add_theme_color_override(icon_state, ink if icon_state == "icon_normal_color" else ink.lightened(0.25))

	# Session UI-2 (November 11, 2026): a dark roundel with a rim in the
	# notice's urgency (crimson / amber / steel) — the readers saw the old
	# saturated squares as crude. A light under the head, as on the buttons.
	var style = StyleBoxFlat.new()
	style.bg_color = Color(0.075, 0.085, 0.135, 0.94)
	style.set_border_width_all(1)
	style.border_width_bottom = 2
	style.border_color = Color(border_color.r, border_color.g, border_color.b, 0.95)
	style.set_corner_radius_all(14)
	style.shadow_color = Color(0, 0, 0, 0.45)
	style.shadow_size = 3
	style.shadow_offset = Vector2(0, 1)
	style.content_margin_left = 4.0
	style.content_margin_right = 4.0
	style.content_margin_top = 2.0
	style.content_margin_bottom = 2.0
	btn.add_theme_stylebox_override("normal", style)

	var hover_style = style.duplicate()
	hover_style.bg_color = Color(0.13, 0.14, 0.21, 0.98)
	hover_style.shadow_color = Color(color.r, color.g, color.b, 0.35)
	hover_style.shadow_size = 5
	hover_style.shadow_offset = Vector2.ZERO
	btn.add_theme_stylebox_override("hover", hover_style)

	var pressed_style = style.duplicate()
	pressed_style.bg_color = Color(0.04, 0.045, 0.08, 0.98)
	btn.add_theme_stylebox_override("pressed", pressed_style)

	btn.theme_type_variation = &"CaptionButton"
	btn.add_theme_color_override("font_color", color.lightened(0.4))
	btn.set_meta("notification_data", notif)
	btn.pressed.connect(_on_icon_pressed.bind(btn))
	return btn


func _create_mission_row(notif: Dictionary) -> HBoxContainer:
	"""UXR3-1 / 18: Talleyrand's mission names itself beside its book icon —
	"Talleyrand at <court> — <kind>" — and carries a Recall chip that sends
	the backend's own recall order (DDB-10: the line it once filled was
	refused at the Cabinet door)."""
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 4)
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var btn := _create_notification_icon(notif)
	btn.expand_icon = false
	btn.icon_alignment = HORIZONTAL_ALIGNMENT_LEFT
	btn.add_theme_constant_override("icon_max_width", 18)
	btn.text = _mission_words(notif)
	btn.custom_minimum_size = Vector2(0, 28)
	row.add_child(btn)
	var details = notif.get("details", {})
	if details is Dictionary and str(details.get("rail_words", "")) != "":
		btn.tooltip_text = str(details.get("rail_words", ""))   # S14E-X199: the ending, not the standing title
	# S14G-25: a courtship paused under a letter says so on the tooltip as well - the
	# notice's own sentence ("While he travels the mission costs nothing and earns
	# nothing; it resumes when he returns"), not the standing title.
	if details is Dictionary and str(details.get("beat", "")) == "paused_transit" \
			and str(notif.get("message", "")).strip_edges() != "":
		btn.tooltip_text = str(notif.get("message", ""))
	var recall := ""
	if details is Dictionary:
		recall = str(details.get("action_command", ""))
	if recall != "":
		var chip := Button.new()
		chip.text = "Recall"
		chip.theme_type_variation = &"CaptionButton"
		chip.focus_mode = Control.FOCUS_NONE
		chip.custom_minimum_size = Vector2(0, 28)
		# DDB-10 (Pre-Deploy S13b): the chip SENDS its order — the rail's
		# own action pipeline, as every other rail button — instead of
		# writing a typed line the Cabinet door then refuses (diplomacy-first
		# #25: "Matters of state are conducted at the table").
		chip.tooltip_text = "Recalls Talleyrand from this court. " \
			+ str(details.get("action_detail", ""))
		chip.add_theme_color_override("font_color", Utils.UI_GOLD)
		chip.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
		chip.pressed.connect(func(): notification_action_requested.emit(recall))
		row.add_child(chip)
	return row


func _mission_words(notif: Dictionary) -> String:
	"""'Talleyrand at Denmark — Courting': the court from the details, the
	kind from the backend's own title ('Talleyrand: Courting - Denmark')."""
	var details = notif.get("details", {})
	# S14E-X199: a mission that has ENDED says so — "Talleyrand home from
	# Austria — mission done" — instead of the standing mission's words, which
	# read as if he were still at the court beside the top bar's "Idle".
	if details is Dictionary and str(details.get("rail_words", "")) != "":
		return str(details.get("rail_words", ""))
	var court := ""
	if details is Dictionary:
		court = Utils.display_nation_name(str(details.get("target_nation", "")))
	var kind := ""
	var title := str(notif.get("title", ""))
	if title.begins_with("Talleyrand: "):
		kind = title.substr("Talleyrand: ".length()).split(" - ")[0].strip_edges()
	var words := "Talleyrand"
	if court != "":
		words += " at " + court
	if kind != "":
		words += " — " + kind
	# S14G-25: ... and a mission paused under a letter says it on its face, not only in
	# the Cabinet afterwards ("Talleyrand at Prussia — Improving Relations (paused —
	# carrying a letter)").
	if details is Dictionary and str(details.get("beat", "")) == "paused_transit":
		words += " (" + MISSION_PAUSED_SUFFIX + ")"
	return words


func _on_overflow_pressed() -> void:
	"""UXR3-F10: the queued notices, one button each; a press opens that
	notice's own panel (its actions, Keep, Acknowledge)."""
	if expanded_panel != null and expanded_panel.has_meta("overflow"):
		_close_expanded_panel()
		return
	_close_expanded_panel()
	var shown := {}
	for child in icon_container.get_children():
		var b = child if child is Button else (child.get_child(0) if child.get_child_count() > 0 else null)
		if b != null and b.has_meta("notification_data"):
			shown[str(b.get_meta("notification_data").get("id", ""))] = true
	var hidden: Array = []
	for n in current_notifications:
		if not shown.has(str(n.get("id", ""))):
			hidden.append(n)
	if hidden.is_empty():
		return
	expanded_panel = PanelContainer.new()
	expanded_panel.set_meta("overflow", true)
	expanded_panel.set_meta("notification_id", "")
	expanded_panel.mouse_filter = Control.MOUSE_FILTER_STOP
	expanded_panel.custom_minimum_size = Vector2(DETAIL_PANEL_MIN_WIDTH, 0)
	# Session UI (November 11, 2026): the gilt frame, HUD weight.
	var style := Utils.gilt_frame(Color(0.04, 0.06, 0.1, 0.98), Utils.UI_GOLD, Utils.FRAME_HUD, 10.0)
	style.content_margin_top = 8.0
	expanded_panel.add_theme_stylebox_override("panel", style)
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 4)
	expanded_panel.add_child(list)
	var head := Label.new()
	head.text = "%d more notices" % hidden.size()
	head.theme_type_variation = &"BodyLarge"
	head.add_theme_color_override("font_color", Utils.UI_GOLD)
	list.add_child(head)
	for n in hidden:
		var b := Button.new()
		b.text = Utils.humanize_nation_keys_in_text(str(n.get("title", "Notification")))
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.clip_text = true
		b.custom_minimum_size = Vector2(DETAIL_PANEL_MIN_WIDTH - 20.0, 28)
		b.pressed.connect(func():
			_close_expanded_panel()
			_show_expanded_panel(n))
		list.add_child(b)
	add_child(expanded_panel)
	_position_expanded_panel.call_deferred()


func _icon_svg_for(notif: Dictionary) -> String:
	"""Phosphor glyph name for a notification, '' when unmapped."""
	var notif_type = str(notif.get("type", ""))
	if TYPE_ICON_SVGS.has(notif_type):
		return TYPE_ICON_SVGS[notif_type]
	var details = notif.get("details", {})
	if details is Dictionary:
		var icon_key = str(details.get("icon", ""))
		if ROUTE_ICON_SVGS.has(icon_key):
			return ROUTE_ICON_SVGS[icon_key]
	return ""


func _icon_text_for(notif: Dictionary) -> String:
	var notif_type = str(notif.get("type", ""))
	if TYPE_ICONS.has(notif_type):
		return TYPE_ICONS[notif_type]
	var details = notif.get("details", {})
	if details is Dictionary:
		var icon_key = str(details.get("icon", ""))
		if ROUTE_ICON_TEXT.has(icon_key):
			return ROUTE_ICON_TEXT[icon_key]
	var priority = int(notif.get("priority", 0))
	if priority >= 2:
		return "ALT"
	if priority == 1:
		return "NEW"
	return "INF"


func _visible_notifications_for_rail(notifications: Array) -> Array:
	var visible: Array = []
	var commitments_by_turn := {}
	for notif in notifications:
		if _is_commitments_notice(notif):
			var turn_key = str(int(notif.get("turn_created", 0)))
			var count = int(commitments_by_turn.get(turn_key, 0))
			if count >= MAX_VISIBLE_COMMITMENTS_PER_TURN:
				continue
			commitments_by_turn[turn_key] = count + 1
		visible.append(notif)
		if visible.size() >= MAX_VISIBLE_ICONS:
			break
	return visible


func _is_commitments_notice(notif: Dictionary) -> bool:
	var notif_type = str(notif.get("type", ""))
	if COMMITMENTS_EVENT_TYPES.has(notif_type):
		return true
	var details = notif.get("details", {})
	if details is Dictionary:
		var event_type = str(details.get("event_type", ""))
		return COMMITMENTS_EVENT_TYPES.has(event_type)
	return false


func _on_icon_pressed(btn: Button):
	var notif = btn.get_meta("notification_data")
	if not notif:
		return

	if expanded_panel and expanded_panel.has_meta("notification_id") and expanded_panel.get_meta("notification_id") == notif.get("id", ""):
		_close_expanded_panel()
		return

	_close_expanded_panel()
	_show_expanded_panel(notif)


func _show_expanded_panel(notif: Dictionary):
	var priority = int(notif.get("priority", 0))
	var accent = PRIORITY_BORDER_COLORS.get(priority, PRIORITY_BORDER_COLORS[0])

	expanded_panel = PanelContainer.new()
	expanded_panel.set_meta("notification_id", notif.get("id", ""))
	expanded_panel.mouse_filter = Control.MOUSE_FILTER_STOP
	expanded_panel.custom_minimum_size = Vector2(DETAIL_PANEL_MIN_WIDTH, 0)

	# Session UI (November 11, 2026): the gilt frame in the notice's accent.
	var panel_style := Utils.gilt_frame(Color(0.04, 0.06, 0.1, 0.98), accent, Utils.FRAME_HUD, 10.0)
	panel_style.content_margin_top = 8.0
	expanded_panel.add_theme_stylebox_override("panel", panel_style)

	var vbox = VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 8)
	expanded_panel.add_child(vbox)

	var header = HBoxContainer.new()
	header.add_theme_constant_override("separation", 8)
	vbox.add_child(header)

	# Title must sit ABOVE the body in the type hierarchy: the body RichTextLabel
	# inherits the theme's 16px, so a 12px title read as a sub-caption of its
	# own paragraph. 17px keeps the heading a heading.
	var title_label = Label.new()
	title_label.text = Utils.humanize_nation_keys_in_text(str(notif.get("title", "Notification")))
	title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title_label.add_theme_color_override("font_color", accent)
	title_label.theme_type_variation = &"BodyLarge"
	header.add_child(title_label)

	var turn_created = int(notif.get("turn_created", 0))
	if turn_created > 0:
		var turn_label = Label.new()
		turn_label.text = "T%d" % turn_created
		turn_label.add_theme_color_override("font_color", Utils.UI_RAIL_TURN_STAMP)
		turn_label.theme_type_variation = &"Caption"
		header.add_child(turn_label)

	var body = RichTextLabel.new()
	body.bbcode_enabled = true
	body.fit_content = true
	body.scroll_active = false
	body.custom_minimum_size = Vector2(DETAIL_PANEL_MIN_WIDTH - 20.0, 0)
	body.text = _build_detail_text(notif)
	vbox.add_child(body)
	_expanded_body = body

	var details = notif.get("details", {})
	# Row BA, BA-3: "The day at <field> hangs" opens the day's table from its
	# rail row (the notice itself carries no review target).
	if str(notif.get("type", "")) == "battle_day_awaits" and details is Dictionary \
			and str(details.get("review_target", "")) == "":
		details = details.duplicate()
		details["review_target"] = "battle_day"
		details["review_label"] = "Give your orders"   # row PW: was "Take the field"
		details["route_id"] = str(details.get("enemy", ""))

	# ── UX23-A: the primary action, on its own full-width row ──
	# (user: "no way to do it without menuing"). It sits ABOVE the button row
	# rather than as a fourth button in it, for two reasons.
	#
	# The layout one: `expanded_panel.custom_minimum_size` is a FLOOR of 280
	# and the panel has no maximum — `DETAIL_PANEL_MAX_WIDTH` is consumed only
	# by `_position_expanded_panel`, to compute an x offset. So a fourth button
	# beside the existing ~264px of [Reward…]/Keep/Acknowledge does not clip;
	# it makes the panel WIDER than the 340 the placement math assumes, and the
	# panel then hangs off the right edge it was meant to be flush with. (An
	# earlier draft of this comment claimed it would overflow; that was wrong,
	# and the real failure is the quieter one.)
	#
	# The design one: this is not a fourth peer. Full width, above the row,
	# reads as the thing to do — with reviewing, keeping and acknowledging
	# beneath it.
	#
	# Deliberately NOT gated on live AP. The producer cannot know the player's
	# admin actions — `_process_dotation_state` writes the notice BEFORE
	# `advance_turn` refills them, which is precisely the IGR-2 P1 that shipped
	# every AP-priced petition arm permanently disabled — and a button that
	# lies about being unavailable is worse than one whose refusal is honest
	# and free. The label states the price; the executor states the reason.
	if details is Dictionary:
		var action_command = str(details.get("action_command", ""))
		if action_command != "":
			var action_btn = Button.new()
			action_btn.text = str(details.get("action_label", "Act"))
			action_btn.tooltip_text = str(details.get("action_detail", ""))
			action_btn.custom_minimum_size = Vector2(0, 32)
			action_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			action_btn.clip_text = true
			# UX23-A review round: this carried an explicit 13px while the
			# project theme sets Button/font_size = 15, so the "primary" CTA
			# rendered SMALLER than the [Reward…]/[Keep]/[Acknowledge] row
			# beneath it — the type hierarchy inverted against the very intent
			# the comment above states. It takes the theme size now.
			action_btn.add_theme_color_override("font_color", Utils.UI_GOLD)
			action_btn.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
			action_btn.pressed.connect(_on_action_pressed.bind(action_command))
			vbox.add_child(action_btn)

	var button_row = HBoxContainer.new()
	button_row.alignment = BoxContainer.ALIGNMENT_END
	button_row.add_theme_constant_override("separation", 8)
	vbox.add_child(button_row)

	if details is Dictionary:
		var map_region: String = str(details.get("region") if details.get("region") != null else "")
		if map_region != "":
			var map_btn = Button.new()
			map_btn.text = "Show on map"
			map_btn.custom_minimum_size = Vector2(92, 28)
			map_btn.pressed.connect(_on_show_on_map_pressed.bind(map_region))
			button_row.add_child(map_btn)

	if details is Dictionary:
		var review_target = str(details.get("review_target", ""))
		var review_label = str(details.get("review_label", "Open Ledger"))
		if review_target != "":
			var review_btn = Button.new()
			review_btn.text = review_label
			review_btn.custom_minimum_size = Vector2(92, 28)
			review_btn.pressed.connect(_on_review_pressed.bind(
				review_target,
				str(details.get("route_id", "")),
				str(details.get("war_id", ""))
			))
			button_row.add_child(review_btn)

	var keep_btn = Button.new()
	keep_btn.text = "Keep"
	keep_btn.custom_minimum_size = Vector2(64, 28)
	keep_btn.pressed.connect(_close_expanded_panel)
	button_row.add_child(keep_btn)

	var dismiss_btn = Button.new()
	dismiss_btn.text = "Acknowledge"
	dismiss_btn.custom_minimum_size = Vector2(92, 28)
	dismiss_btn.set_meta("no_click_sfx", true)
	dismiss_btn.pressed.connect(_on_dismiss_pressed.bind(str(notif.get("id", ""))))
	button_row.add_child(dismiss_btn)

	add_child(expanded_panel)
	_position_expanded_panel.call_deferred()


func _build_detail_text(notif: Dictionary) -> String:
	var text = ""
	var message = str(notif.get("message", "")).strip_edges()
	if message != "":
		text += "[color=#d7d7dc]%s[/color]\n" % Utils.humanize_nation_keys_in_text(message)

	var notif_type = str(notif.get("type", ""))
	var details = notif.get("details", {})
	if details is Dictionary:
		match notif_type:
			"coalition_declared":
				text += "\n[color=#e0c060]Leader:[/color] %s\n" % Utils.display_nation_name(str(details.get("leader", "Unknown")))
				text += "[color=#e0c060]Posture:[/color] %s\n" % str(details.get("posture", "Unknown")).capitalize()
				var combined_strength = int(details.get("combined_strength", 0))
				if combined_strength > 0:
					text += "[color=#e0c060]Combined Strength:[/color] %s\n" % Utils.format_number(combined_strength)
				var members = details.get("members", [])
				if members is Array and not members.is_empty():
					var member_names: Array = []
					for member in members:
						member_names.append(Utils.display_nation_name(str(member)))
					text += "[color=#e0c060]Members:[/color] %s\n" % ", ".join(member_names)
			"diplomatic_proposal_result":
				text += "\n[color=#e0c060]Nation:[/color] %s\n" % Utils.display_nation_name(str(details.get("target_nation", "Unknown")))
				text += "[color=#e0c060]Proposal:[/color] %s\n" % str(details.get("proposal_type", "Diplomatic Action"))
				text += "[color=#e0c060]Outcome:[/color] %s\n" % str(details.get("outcome", "Unknown")).capitalize()
				var feedback = str(details.get("feedback", "")).strip_edges()
				if feedback != "":
					text += "\n[color=#8faed6]Talleyrand:[/color] \"%s\"\n" % feedback
			"diplomatic_proposal":
				text += "\n[color=#8faed6]The letter waits in Envoys (top bar) — open it there to answer.[/color]\n"

	return text.strip_edges()


func _position_expanded_panel():
	if not expanded_panel:
		return
	var panel_width = expanded_panel.size.x
	if panel_width <= 0:
		panel_width = DETAIL_PANEL_MIN_WIDTH
	panel_width = clamp(panel_width, DETAIL_PANEL_MIN_WIDTH, DETAIL_PANEL_MAX_WIDTH)
	var local_x = max(0.0, rail_panel.size.x - panel_width)
	expanded_panel.position = Vector2(local_x, rail_panel.size.y + DETAIL_PANEL_GAP)
	_fit_expanded_body.call_deferred()


func _fit_expanded_body() -> void:
	"""UXR-2 part 5: the body is unbounded payload text (a coalition's member
	list, Talleyrand's feedback) in a `fit_content` label outside any
	ScrollContainer, under a panel with no maximum height — at a high
	Interface Scale the logical viewport is ~450 px tall and the Acknowledge
	row could leave the screen. The body fits the room below the panel's top
	and scrolls past it (`Utils.bound_rich_body`)."""
	if expanded_panel == null or _expanded_body == null or not is_instance_valid(_expanded_body):
		return
	await get_tree().process_frame
	if expanded_panel == null or not is_instance_valid(_expanded_body):
		return
	var view := get_viewport().get_visible_rect().size
	var top := expanded_panel.get_global_rect().position.y
	var chrome := maxf(expanded_panel.size.y - _expanded_body.size.y, 0.0)
	var room := view.y - top - DETAIL_PANEL_BOTTOM_MARGIN - chrome
	Utils.bound_rich_body(_expanded_body, room, DETAIL_BODY_MIN_HEIGHT)
	# The panel is free-positioned (a child of the rail, not a container):
	# re-shrink it to its new minimum.
	expanded_panel.size = Vector2.ZERO


func _unhandled_input(event):
	if not expanded_panel or _suspended:
		return
	if event is InputEventMouseButton and event.pressed:
		var click_pos = event.position
		var panel_rect = Rect2(expanded_panel.global_position, expanded_panel.size)
		var rail_rect = Rect2(rail_panel.global_position, rail_panel.size)
		if not panel_rect.has_point(click_pos) and not rail_rect.has_point(click_pos):
			_close_expanded_panel()


func _close_expanded_panel():
	if expanded_panel:
		remove_child(expanded_panel)
		expanded_panel.queue_free()
		expanded_panel = null
		_expanded_body = null


func _on_show_on_map_pressed(region: String) -> void:
	_close_expanded_panel()
	show_on_map_requested.emit(region)


func _on_dismiss_pressed(notification_id: String):
	AudioManager.play("page_turn")
	_close_expanded_panel()
	# Row FUN, FUN-4: the rows a sleeping system holds are kept (the redraw
	# below is given the shown rows only)
	var kept := _raw_notifications.filter(
		func(n): return str(n.get("id", "")) != notification_id
	)
	current_notifications = current_notifications.filter(
		func(n): return str(n.get("id", "")) != notification_id
	)
	update_notifications(current_notifications)
	_raw_notifications = kept
	if api_client:
		api_client.dismiss_notification(notification_id, func(_response): pass)
	notification_dismissed.emit(notification_id)


func _on_action_pressed(command: String):
	"""UX23-A: the row settles what it announces. Close first — the terminal
	echoes the order and the response re-renders the rail, so leaving the
	panel open would show it over its own stale copy."""
	_close_expanded_panel()
	notification_action_requested.emit(command)


func _on_review_pressed(review_target: String, route_id: String = "", war_id: String = ""):
	_close_expanded_panel()
	notification_review_requested.emit(review_target, route_id, war_id)


func dismiss_all():
	_close_expanded_panel()
	current_notifications = []
	update_notifications([])
	if api_client:
		api_client.dismiss_all_notifications(func(_response): pass)
