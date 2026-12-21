extends CanvasLayer

# =============================================================================
# PROJECT SOVEREIGN - Proposal Confirm Popup (Proposal Flow Bugfix)
# =============================================================================
# Displays when the player initiates a diplomatic proposal via the Diplomacy
# Button (F1). Shows Talleyrand's proposed terms with acceptance estimate,
# harshness, DP cost, and action buttons built from dialogue options.
# =============================================================================

signal choice_made(action: String, data: Dictionary)
# S14d (docs/TABLE_LESSON_SPEC.md §2 lines 3–4): a first-open line was drawn at
# the head of the table or the chooser — main.gd acknowledges it.
signal first_open_seen(screen: String)

# UI References
@onready var content_label = $PanelContainer/VBoxContainer/ContentLabel
@onready var button_container = $PanelContainer/VBoxContainer/ButtonContainer
# GT-Slice-3 (Guided Terms §9) + UX-5: the per-court settlement table lives in
# a ScrollContainer so the inline `Add demand` expansion scrolls instead of
# growing the popup unbounded (the full-1805 court-count horizon).
# Session UI-3 (November 12, 2026): the table is TWO regions — the head
# (ContentLabel, never scrolling) and ONE body (PerCourtScroll > PerCourtBody)
# holding the first-open line, one card per court with its real Demand / Ease /
# Drop buttons, the coverage row and Talleyrand's footer. The old PerCourtTable
# label, FooterLabel and the Tier2Scroll rail are gone (four stacked scroll
# areas read 5/10); `PerCourtFrame` is the plain Control that carries the
# body's height floor and lets the "more below" cue lie over its foot.
@onready var per_court_frame: Control = $PanelContainer/VBoxContainer/PerCourtFrame
@onready var per_court_scroll: ScrollContainer = $PanelContainer/VBoxContainer/PerCourtFrame/PerCourtScroll
@onready var per_court_body: VBoxContainer = $PanelContainer/VBoxContainer/PerCourtFrame/PerCourtScroll/PerCourtBody

var current_data: Dictionary = {}
# Session UI-3: each court's host for its real buttons (a court's index in
# `per_court_acceptance` -> the HFlowContainer `_add_settlement_tier2_buttons`
# fills), the coverage row's host, and the body's "more below" cue.
var _court_flows: Dictionary = {}
var _court_open: Dictionary = {}   # nation -> the player's toggle of a court's words (Session UI-4)
var _coverage_flow: HFlowContainer = null
var _body_more_below: Control = null
# the table's S14d first-open line, read once per open (`show_dialogue`) so a
# local re-render never emits `first_open_seen` twice
var _settlement_first_open: String = ""
# where the body's scroll stood when an action left for the backend: the
# restage re-mounts the same draft, and the reader finds their place again
var _scroll_resume: Dictionary = {"key": "", "value": 0}
# GT-Slice-3 client-side expansion state for the guided per-court rows.
# Reset on every show_dialogue (each backend restage re-mounts fresh data;
# the §3.3 lead-group defaults re-apply).
var _add_demand_expanded: Dictionary = {}
var _trailing_group_expanded: Dictionary = {}
var _suggestion_options_expanded: Dictionary = {}

const COLOR_GOLD = "#d9c08c"
# UXR-D2: the dim grey through High contrast (a getter, not a const).
var COLOR_DIMMED: String:
	get: return "#" + Utils.COLOR_INFO
const COLOR_RED = "#e66262"
# Session UI-2: the settlement table's own tones. Words in red take the alert
# text token; the meters and cards (fills, not words) take the muted tones.
const _ALERT_HEX := "de5757"   # == Utils.UI_ALERT_TEXT
const _TONE_CARRIES := "4f8f58"
const _TONE_NEAR := "c9a23c"
const _TONE_SHORT := "a8453f"
const _TEXT_CARRIES := "8fbc8f"
const _TEXT_NEAR := "e0c070"
# the score's meter: a row of exact segments with the 50 mark in gilt
const SCORE_METER_WIDTH := 240
const SCORE_METER_HEIGHT := 8
# IGR-G1: the settlement authoring surface is a DOCUMENT (treasury preamble +
# the per-court table + footer + tier-2 affordance rails), not a dialog — on a
# 2560-wide monitor the shared 720x520 authored rect squeezed the per-court
# table to ~145px (~6 rows) while 70% of the screen sat empty. This ceiling
# applies to dtype settlement_confirm ONLY (set per-open, removed for every
# other dtype); clamp_centered_panel still shrinks it to fit small viewports.
const SETTLEMENT_CEILING := Vector2(1160, 980)
# EA-E6 (SF-RR5, October 21, 2026): at a short window (Interface Scale 2.0)
# the table's three reading regions and its Press / Ease / Drop rows could not
# all stand: the relax pass took every region to its 48-px floor — four
# stacked scroll thumbs — and Britain's and Russia's rows fell under the fold.
# The rows are answers and keep their height (`relax_floor`); the header and
# the footer may give up to one line each; the four actions stand in one row.
const SETTLEMENT_LINE_FLOOR := 26.0
const SETTLEMENT_ACTION_COLUMNS := 4
# Session UI-3 (November 12, 2026): which part of the per-court block a caller
# wants from `_build_settlement_per_court_block` — all of it (the old string),
# the section heading alone, the closing summary + carry hint alone, or ONE
# court's card (a court's index in `per_court_acceptance`, >= 0).
const PART_ALL := -1
const PART_LEAD := -2
const PART_TAIL := -3
# the head's floor on every other dtype (the scene's authored 72)
const HEAD_FLOOR := 72.0
# a court's line in the short window: its buttons stand at this height
const COMPACT_ROW_HEIGHT := 30.0
# Session UI-4: a court's status row — fixed widths so the courts stand in columns
const COURT_NAME_WIDTH := 130.0
const COURT_METER_WIDTH := 160.0
const COURT_METER_WIDTH_COMPACT := 64.0   # row PW: 90 -> 64, the plain button faces need the room
const COURT_SCORE_WIDTH := 66.0
const COURT_STATUS_WIDTH := 104.0
const COURT_BLOCKER_WIDTH := 250.0
# Session UI-3: the body's "more below" strip — the scroll gives it up while
# lines remain below, so the tag stands under the last line, never on it.
const BODY_CUE_STRIP := 20.0
const PARTS_NOTE_HEAD := "settle.head"
const _PER_COURT_OPS := ["focus", "addmenu", "group", "suggopts", "sugg", "suggcs", "suggpick", "rm", "mag"]
# GT-Slice-3: client-side magnitude step for the per-line gold controls
# (mirrors the backend SETTLEMENT_DIAL_GOLD_STEP; the server clamps and
# revalidates every value — this is presentation-side convenience only).
const DEMAND_GOLD_MAGNITUDE_STEP = 100

# Session UI-5 (F16 + the treaty sounds). The settlement table leads with its
# table: the narration and the advice stand BELOW it behind "▸ counsel" when
# Explanations is Folded (On the page they stand in the head, where they were).
const COUNSEL_NOTE_ID := "settle.counsel"
# Session UI-6 (F16): Folded, the table is figures first - a verdict panel under
# the title row (`_sync_verdict_panel`), "The peace" as a card above the counsel
# (`_build_peace_bbcode`), the repeated verdict lines folded into the verdict
# tile's hover and the one counsel note. On the page nothing of this stands.
const _StatStrip := preload("res://scripts/stat_strip.gd")
const PEACE_CHIP_CAP := 10
var _verdict_panel: Control = null
# the dialogues that are a treaty or a settlement on the desk: parchment on open,
# quill then seal on a signing, the soft "back" on a cancel
const TREATY_DTYPES := ["settlement_confirm", "settlement_scope_replace_confirm",
		"settlement_pair_substitute_confirm", "incoming_settlement_offer",
		"ally_settlement_petition", "proposal_confirm", "proposal_execute"]
const SIGNING_ACTIONS := ["confirm_settlement", "submit_settlement_for_review",
		"execute_proposal", "confirm", "confirm_pair_substitute"]
const SEAL_DELAY := 0.7   # the wax follows the quill
const BANNER_MIN_VIEW_HEIGHT := 880.0   # Session UI-5: the header picture stands on a 900-px view, never on the 32:9 panel's 800 (the engine lane: the nation list and the table's courts below the fold)
const BANNER_MAX_HEIGHT := 84.0
var _banner: TextureRect = null
# Untyped on purpose (AudioManager.stop_player's note): a one-shot frees
# itself when its sound ends, and a typed handle throws at the call.
var _open_cue = null
var _court_music: bool = false

func _ready():
	hide()
	visibility_changed.connect(_on_visibility_changed)
	# IGR-G1: the per-court table is the PRIMARY settlement content — mark it
	# so clamp_centered_panel's relax pass shrinks it LAST. The old
	# headroom-proportional pass charged the largest floor the largest share,
	# robbing exactly the region the player needs most. Session UI-3: the
	# frame carries the floor, so the frame carries the tag.
	if per_court_frame:
		per_court_frame.set_meta("relax_last", true)
	# Session UI-3: the head's folded notes (the narration, the advisory, the
	# compact view's "▸ more") are links in ContentLabel — they open in place.
	content_label.meta_clicked.connect(_on_head_meta_clicked)
	# UXR3-F3: the document's regions come to rest on whole lines — the head
	# (where it scrolls, on every other dtype) and the one body.
	for region in [content_label, per_court_scroll]:
		Utils.keep_whole_lines(region)
	# S14G-12: the header says when it holds more than its pane shows.
	_install_header_cue()
	# Session UI-3: and the body says so over its own foot.
	_install_body_cue()
	# Session UI-3: the Settings → Explanations switch re-renders the table in
	# place (cached data, the scroll kept — never a network re-fetch).
	Utils.on_explanations_changed(_on_explanations_changed)
	# UXR3-F5 (Pre-Deploy S12 part 2): a drawn cross at the top right, like
	# every screen's — it takes the dialogue's own safe exit (Esc's), and
	# stands only where the dialogue has one.
	var head := HBoxContainer.new()
	head.name = "CloseRow"
	head.alignment = BoxContainer.ALIGNMENT_END
	_close_x = Button.new()
	_close_x.name = "CloseButton"
	_close_x.custom_minimum_size = Vector2(28, 28)
	_close_x.focus_mode = Control.FOCUS_NONE
	Utils.apply_icon_only_button(_close_x, Utils.ICON_PHOSPHOR + "x.svg")
	_close_x.pressed.connect(func():
		var exit_action := _find_safe_exit_action()
		if exit_action != "":
			_on_option_selected(exit_action))
	head.add_child(_close_x)
	var vb: VBoxContainer = $PanelContainer/VBoxContainer
	vb.add_child(head)
	vb.move_child(head, 0)

# July 18, 2026: a last-resort escape hatch. This popup had no ESC handler and
# no overlay click-to-close, and main.gd's ESC ladder deliberately refuses to
# act while a modal is open — so when the geometry pushed the action buttons
# off-screen the player was soft-locked with no way out at all. The geometry
# fixes above are the real fix; this is the belt-and-braces so a future theme
# or font regression can never re-open an unrecoverable state.
#
# It is OPTION-DERIVED, never a hard-coded action: `dismiss` is a proposal-
# family action with no settlement arm, so emitting it on a settlement_confirm
# would send the backend an option its dialogue does not define. If no safe
# exit option is present, ESC deliberately does nothing rather than desync the
# dialogue — the buttons ARE the decision contract for a staged settlement.
#
# S14E-3 (S14f): the guided wizards' "Never mind" is `reconsider`, so their
# every step has the Esc and the X; their "Back" (`step_back`) is a STEP, not
# an exit, and is deliberately NOT here. The four after `close` are the plain
# "keep what I had" answers of the small confirms (a drafting pushback's
# Cancel; the settlement draft / scope-replace / pair-substitute chooser's
# Keep) — each already returns the player to the unchanged draft.
const _SAFE_EXIT_ACTIONS = ["dismiss", "reconsider", "back_out", "cancel",
		"not_now", "close", "cancel_pushback", "keep_current_settlement_draft",
		"keep_current_scope_draft", "keep_joint_settlement"]

func _unhandled_input(event: InputEvent) -> void:
	if not visible:
		return
	if not event.is_action_pressed("ui_cancel"):
		return
	var exit_action := _find_safe_exit_action()
	if exit_action == "":
		return
	get_viewport().set_input_as_handled()
	_on_option_selected(exit_action)

func _find_safe_exit_action() -> String:
	var options = current_data.get("options", [])
	if not (options is Array):
		return ""
	for opt in options:
		if not (opt is Dictionary):
			continue
		if not bool(opt.get("available", true)):
			continue
		var action_str := str(opt.get("action", ""))
		if action_str in _SAFE_EXIT_ACTIONS:
			return action_str
	return ""

func _should_label_ask_later(dtype: String, action_str: String, original_label: String) -> bool:
	if dtype not in ["proposal_confirm", "proposal_execute", "proposal_options", "pushback_confirm"]:
		return false
	if action_str == "reconsider":
		return true
	if action_str == "dismiss" and original_label in ["Dismiss", "Not now", "Reconsider"]:
		return true
	return false

var _close_x: Button = null


func show_dialogue(data: Dictionary):
	"""Display proposal confirmation popup with terms and options."""
	current_data = data
	if str(data.get("type", "")) == "settlement_confirm":
		_pw_plain_table_strings(current_data)   # row PW: the guidance sentences, in the buttons' words
	var was_visible: bool = visible
	# Row PW (November 18, 2026 — the first playtest: "some screens bobble up
	# and down"): the peace table as it STANDS when a press restages it — its
	# rect, the body's floor, the two regions' shares (`_hold_document`).
	var held_doc: Dictionary = {}
	if was_visible and _doc_fitted and per_court_frame != null and content_label != null:
		var held_panel := $PanelContainer as Control
		held_doc = {"top": held_panel.offset_top, "bottom": held_panel.offset_bottom,
			"floor": per_court_frame.custom_minimum_size.y,
			"shares": [content_label.size_flags_stretch_ratio, per_court_frame.size_flags_stretch_ratio]}
	_doc_fitted = false
	_restaging = false     # the restage a press waited on (or any other showing) is here
	if _close_x != null:
		var exit_action := _find_safe_exit_action()
		_close_x.visible = exit_action != ""
		_close_x.tooltip_text = "Close (Esc)"
	var dtype = data.get("type", "proposal_confirm")
	var bbcode = ""
	match dtype:
		"mission":
			bbcode = _build_mission_content(data)
		"feasibility":
			bbcode = _build_feasibility_content(data)
		"advisory", "advisory_threat", "advisory_recommendation":
			bbcode = _build_advisory_content(data)
		"war_purpose_selection":
			bbcode = _build_war_purpose_content(data)
		"force_declare_war_confirmation":
			bbcode = _build_war_confirm_content(data)
		"conflict_alert":
			bbcode = _build_conflict_alert_content(data)
		"ultimatum_confirm", "ultimatum_demand_wizard":
			bbcode = _build_ultimatum_content(data)
		"settlement_confirm":
			bbcode = _build_settlement_content(data)
		"settlement_scope_replace_confirm":
			bbcode = _build_settlement_scope_replace_content(data)
		"settlement_pair_substitute_confirm":
			bbcode = _build_pair_substitute_confirm_content(data)
		# SC-5 reversal commit 2 (Slice G1): incoming AI settlement
		# offers render with accepting-side framing — the player is
		# reading a draft authored by a foreign court, so the popup
		# uses the Voice Bible §16.1 incoming-offer arrival families.
		# SC-5R-2: the "open the offer" action is now labelled Review
		# Settlement Offer to match its behavior (staged review, not
		# immediate ratification).
		"incoming_settlement_offer":
			bbcode = _build_incoming_settlement_offer_content(data)
		"ally_settlement_petition":
			bbcode = _build_ally_settlement_petition_content(data)
		_:
			if data.has("war_context_snapshot"):
				bbcode = _build_peace_preview_content(data)
			else:
				bbcode = _build_content(data)
	# PC-F34 (S13e part 1, October 16, 2026): ONE read of the refusal for
	# every builder — a refused action re-mounts its dialogue with
	# `transient_error_display` (main.gd), and twelve of the fourteen
	# builders above dropped it, so the click read as a silent no-op. The
	# two builders that already print it (`_build_content`, the settlement
	# builder) are left alone; every other dtype gets the line here.
	var _prints_its_own_refusal: bool = (dtype == "settlement_confirm") or (bbcode != "" and _is_default_builder(dtype, data))
	if not _prints_its_own_refusal:
		var _refusal = _safe_str(data.get("transient_error_display"))
		if _refusal != "":
			bbcode = "[color=#e0a040]⚠ %s[/color]\n\n" % _refusal + bbcode
	# Backend prose (Voice Bible lines, clause strings) can embed raw
	# multi-word nation keys — humanize once at the render chokepoint.
	# UXR3-38 (Pre-Deploy S12): written through `text`, never `append_text`,
	# so the label's own text holds its [url] links (append_text leaves it
	# empty, and the action probe read the table's links as absent).
	var content_bbcode := Utils.humanize_nation_keys_in_text(bbcode)

	# GT-Slice-3 + UX-5: the settlement_confirm surface renders in three
	# regions — header (ContentLabel), the scrollable per-court table
	# (PerCourtScroll/PerCourtTable), and the post-table footer. Every other
	# dialogue type keeps the single-label layout.
	var is_settlement_table = (dtype == "settlement_confirm")
	_add_demand_expanded = {}
	_trailing_group_expanded = {}
	_suggestion_options_expanded = {}
	if per_court_frame:
		per_court_frame.visible = is_settlement_table
		# The authored 320px floor is a CEILING, not a promise: on a small
		# logical viewport (the Interface Scale slider divides it by up to 2.0)
		# a fixed 320 floor plus the head and button rows already exceeds the
		# screen. Derive it from the live viewport so the table keeps visual
		# priority when there is room and yields when there is not.
		# get_visible_rect() is already in LOGICAL units, so no scale math.
		var _vp := get_viewport()
		if _vp:
			per_court_frame.custom_minimum_size.y = minf(
				320.0, maxf(120.0, _vp.get_visible_rect().size.y * 0.35))
	# Session UI-3: the head of the settlement table never scrolls and asks for
	# no floor of its own — it is as tall as the verdict, the one-shot beats and
	# the treasury line; every other dtype keeps the scrolling, floored label.
	content_label.fit_content = is_settlement_table
	content_label.scroll_active = not is_settlement_table
	content_label.size_flags_vertical = Control.SIZE_FILL if is_settlement_table else Control.SIZE_EXPAND_FILL
	content_label.custom_minimum_size.y = 0.0 if is_settlement_table else HEAD_FLOOR
	# the short window packs the table: tighter rows, no rule above the acts
	var _packed: bool = is_settlement_table and Utils.compact_view()
	$PanelContainer/VBoxContainer.add_theme_constant_override("separation", 4 if _packed else 8)
	$PanelContainer/VBoxContainer/HSeparator.visible = not _packed
	for region in [content_label]:
		if region == null:
			continue
		if is_settlement_table:
			region.set_meta("relax_floor", SETTLEMENT_LINE_FLOOR)
		elif region.has_meta("relax_floor"):
			region.remove_meta("relax_floor")
	button_container.columns = 3
	_header_beat_paragraph = -1
	_settlement_first_open = ""
	if is_settlement_table:
		# Gate-4 G4F-3: the treasury / narration / advisory / voice-beat
		# preamble renders in the HEAD (above the body), so the body holds only
		# the court rows — at 2 courts the second court and the Add demand
		# affordances were below the fold and the guided authoring surface read
		# as missing. Session UI-3: the narration and the advisory fold to their
		# first sentence, so the court rows stand above the fold.
		var head_paragraphs: int = content_bbcode.count("\n")
		content_bbcode += Utils.humanize_nation_keys_in_text(_build_settlement_table_preamble(data))
		# S14G-12: where the one-shot beats stand in the header, so a header
		# too short to show them is scrolled to them (`_reveal_header_beats`).
		if _preamble_beat_paragraph >= 0:
			_header_beat_paragraph = head_paragraphs + _preamble_beat_paragraph
		content_bbcode = _fold_head_for_compact(content_bbcode, data)
		# S14d: the table's first-open line is the body's FIRST line — read
		# once here (it tells main.gd it was drawn), set by `_render_per_court_table`.
		_settlement_first_open = _first_open_bbcode(data, "settlement")
	content_label.text = content_bbcode
	if is_settlement_table:
		# a new table opens at its head; a restage of the draft the reader just
		# acted on finds their place again
		per_court_scroll.scroll_vertical = 0
		_render_per_court_table()
		var _resume_key: String = _scroll_resume_key()
		if str(_scroll_resume.get("key", "")) == _resume_key and int(_scroll_resume.get("value", 0)) > 0:
			Utils.restore_scroll(per_court_scroll, int(_scroll_resume.get("value", 0)))
	_scroll_resume = {"key": "", "value": 0}

	# Create buttons dynamically from dialogue options
	_rail_rebuilds_in_place = true   # row PW: the last showing's buttons leave the rail NOW
	_clear_buttons()
	_rail_rebuilds_in_place = false
	var options = data.get("options", [])
	var is_options_picker = (dtype == "proposal_options")
	var idx = 1
	for opt in options:
		var btn = Button.new()
		var original_label = str(opt.get("label", "???"))
		var original_tooltip = str(opt.get("description", ""))
		var available = bool(opt.get("available", true))
		# G4F-16: the backend's pair-substitute disabled options carry the
		# reason in `disabled_reason_display` (the wizard's key); the old
		# `disabled_reason`-only read rendered a bare "Unavailable" tooltip.
		var disabled_reason = str(opt.get("disabled_reason_display", opt.get("disabled_reason", original_tooltip)))
		# Row PW: a dial that the last press found could change nothing is shut,
		# its reason its hover (the backend's `dial_dead`), until the terms change.
		var dead_why: String = _pw_dial_dead_reason(str(opt.get("action", "")), str(opt.get("scope", "table")))
		if dead_why != "":
			available = false
			disabled_reason = "Nothing more to change — " + dead_why + "."
		btn.text = original_label
		btn.tooltip_text = original_tooltip
		# Row PW (plain words): the peace table's buttons say what they DO
		# ("Offer them more", "Review and sign") — the backend's labels stay the
		# options' names (every road that reads them is untouched).
		if is_settlement_table:
			var plain_face: Array = plain_option_face(str(opt.get("action", "")), original_label, original_tooltip)
			btn.text = str(plain_face[0])
			btn.tooltip_text = str(plain_face[1])
			original_tooltip = str(plain_face[1])
			# Row PW (PW-X13 — the blind reading: no reader could say what "Offer
			# them more" would do before pressing it): a dial wears what its NEXT
			# press does as its second line ("+100 gold to each court"), the change
			# in full as its hover, and stands shut with its reason when a press
			# would change nothing — before the press, not after it.
			var next_step: Dictionary = _pw_dial_next(str(opt.get("action", "")), str(opt.get("scope", "table")))
			if not next_step.is_empty():
				var second: String = str(next_step.get("face", ""))
				if second != "" and not Utils.compact_view():
					btn.text = str(plain_face[0]) + "\n" + second
				var next_line: String = str(next_step.get("line", ""))
				if next_line != "":
					original_tooltip = next_line + "\n" + original_tooltip
					btn.tooltip_text = original_tooltip
				if bool(next_step.get("dead", false)) and available:
					available = false
					disabled_reason = "Nothing more to change — " + str(next_step.get("why", "nothing more can change")) + "."
			# Row PW part 2 (the second blind reading, three readers of three: "can
			# Review and sign be pressed while all three refuse?"): the review
			# wears what it will find.
			if str(opt.get("action", "")) == "submit_settlement_for_review" and not Utils.compact_view():
				btn.text = str(plain_face[0]) + "\n" + (REVIEW_WILL_SIGN if bool(data.get("can_ratify", true)) else REVIEW_WILL_NOT_SIGN)
		# Session UI-4: 5 px lower in the compact view — at the shipped 115 % the
		# table's last court row stood at the body's very edge (EA-E6)
		btn.custom_minimum_size = Vector2(160, 40 if Utils.compact_view() else 45)
		# Session UI-2: the act a table exists for is its primary button.
		# Row PW (the blind reading: "Review and sign is the highlighted button
		# even though all 3 refuse"): the review is the table's primary act only
		# where the courts would sign what stands.
		var _would_be_signed: bool = (not is_settlement_table) or bool(data.get("can_ratify", true))
		if (original_label.begins_with("Submit for Review") and _would_be_signed) or original_label.begins_with("Ratify"):
			btn.theme_type_variation = &"PrimaryButton"
		btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		btn.disabled = not available
		if not available:
			# Session UI-2: the theme's dashed disabled face, never re-coloured.
			btn.tooltip_text = disabled_reason if disabled_reason != "" else "Unavailable"
		var action_str = opt.get("action", "dismiss")
		# Session UI-5: a button whose press plays its own cue (the signing's quill
		# and seal, the cancel's "back") does not also click under it.
		if _decision_cue_kind(str(dtype), str(action_str)) != "":
			btn.set_meta("no_click_sfx", true)
		if _should_label_ask_later(dtype, action_str, original_label):
			btn.text = "Not Now"
			btn.tooltip_text = "Close this for now — offer lapses at end of turn."
		# For proposal_options, bind 1-based index so backend can parse as int
		# S14G-8: EVERY option of the picker, not only the nation list's
		# `expand_options` rows — the menus' options share action strings (T1
		# "Generous peace" / "Harsh demands" are both `execute_proposal`; T2
		# "Sue for peace" / "Stall"), and main.gd resolves a non-index action
		# to the FIRST option carrying it, so the second button of a pair
		# opened the first one's draft.
		if is_options_picker:
			action_str = str(idx)
		# War-purpose objectives ALL share action "select_war_objective", so
		# the shared string cannot tell the backend which one was clicked —
		# bind the 1-based index (backend resolves options[choice-1] and reads
		# that option's objective_type). Was: first-match always picked #1.
		# PC-R7 (ii) part 2: the articles step's buttons share
		# "declare_war_article" the same way — the index names the article.
		elif dtype == "war_purpose_selection" and action_str in ["select_war_objective", "declare_war_article"]:
			action_str = str(idx)
		btn.pressed.connect(_on_option_selected.bind(action_str))
		if is_options_picker and original_tooltip != "":
			# S14G-8 (Pre-Deploy S14h part 1, October 26, 2026): the menu's
			# option descriptions rendered as tooltips alone — a large empty
			# card with three bare buttons. The picker's description now
			# stands as a line UNDER its button (a shut option's own reason in
			# place of it), the button itself unchanged. Picker only.
			var cell := VBoxContainer.new()
			cell.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			cell.add_theme_constant_override("separation", 2)
			cell.add_child(btn)
			var note := Label.new()
			var note_text: String = disabled_reason if (not available and disabled_reason != "") else original_tooltip
			note.text = note_text
			# Session UI-4 (November 12, 2026): folded, a note of more than one
			# sentence stands as its first, marked "…", the whole of it the
			# note's hover (the button's own tooltip says it too) — a shut
			# path's 452-character refusal stood as a column of fourteen lines
			# under its button and, at 115 % on the compact 2.0 view, ran the
			# panel off the top of the window. On the page the whole note stands.
			var first_end: int = Utils.first_sentence_end(note_text) if Utils.explanations_folded() else -1
			if first_end > 0 and first_end < note_text.strip_edges().length():
				note.text = note_text.substr(0, first_end).strip_edges() + " …"
				note.tooltip_text = note_text
				note.mouse_filter = Control.MOUSE_FILTER_PASS
			note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			note.custom_minimum_size = Vector2(160, 0)
			note.theme_type_variation = &"Caption"
			note.add_theme_color_override("font_color", Color(COLOR_DIMMED))
			cell.add_child(note)
			button_container.add_child(cell)
		else:
			button_container.add_child(btn)
		idx += 1

	# Re-front Slice 2: per-court row affordances (holdout Ease/Drop, focused
	# dials) and conversational coverage prompts are NOT in options[] — they ride
	# on the per-court table and the coverage suggestion list. Session UI-3: they
	# are real Buttons inside their court's card (`_add_settlement_tier2_buttons`,
	# run by `_render_per_court_table` every time the body is built).

	_sync_head_banner(is_settlement_table)
	_sync_verdict_panel(is_settlement_table)
	show()
	_after_shown(str(dtype), is_settlement_table, was_visible)
	# Fit the panel to the CURRENT logical viewport. Must run AFTER show() so
	# the container has been laid out; bounding the content above is what makes
	# this bite, since Godot clamps a Control's size UP to its combined minimum
	# regardless of offsets. This popup is the settle-a-war surface the July 18,
	# 2026 report flagged as "too big for the screen".
	# IGR-G1: the settlement table gets the document ceiling; every other
	# dtype must REMOVE the meta (this node instance is shared), or a later
	# proposal_confirm would inherit the settlement's rect.
	if is_settlement_table:
		$PanelContainer.set_meta("clamp_ceiling_override", SETTLEMENT_CEILING)
	elif $PanelContainer.has_meta("clamp_ceiling_override"):
		$PanelContainer.remove_meta("clamp_ceiling_override")
	_reset_document_shares()
	# Row PW: the cue's row is reserved NOW (the body's frame is visible), so
	# the clamp and the fit below measure the window with it — never some
	# frames later, under the reader's eye (`_update_body_cue`).
	_update_body_cue()
	Utils.clamp_centered_panel($PanelContainer)
	if is_settlement_table:
		# Row PW (PW-X12 — "some screens bobble up and down", measured frame by
		# frame in the real client): the rail's grid was thrown back to three
		# columns above and put in ONE row again by the fit two frames later —
		# so under every press the four buttons stood in two rows for two
		# frames (the rail 45 -> 98 px, the list 78 px shorter, then back). The
		# row is decided HERE, in the frame the buttons are built: the last
		# showing's buttons are already out of the grid (`_clear_buttons`), so
		# the measure reads the new ones alone. The fit's own measure, two
		# frames on, finds the same answer and changes nothing.
		if _fit_action_columns():
			Utils.clamp_centered_panel($PanelContainer)
		if held_doc.is_empty():
			_fit_settlement_document()
		else:
			_fit_settlement_document(_hold_document(held_doc))
	# S14G-12: the header's "more below" cue (every dtype's ContentLabel) and,
	# on the settlement table, the one-shot beats brought into view.
	call_deferred("_update_header_cue")
	_reveal_header_beats()


func _fit_action_columns() -> bool:
	"""EA-E6: the settlement table's actions stand in ONE row when that row
	fits the panel (Harsher terms / More generous / Submit / Back Out) — a
	second row was 53 px a short window could not spare — and keep the
	shared three columns when it does not (a holdout review's long roads).
	A grid's minimum is the sum of its widest cells, so the row is measured,
	not assumed. True when the columns changed."""
	var n := 0
	for child in button_container.get_children():
		if not child.is_queued_for_deletion():
			n += 1
	if n <= 3:
		return false
	var cols: int = mini(n, SETTLEMENT_ACTION_COLUMNS)
	var room: float = ($PanelContainer.offset_right - $PanelContainer.offset_left) \
		- $PanelContainer.get_theme_stylebox("panel").get_minimum_size().x
	button_container.columns = cols
	if button_container.get_combined_minimum_size().x > room + 0.5:
		button_container.columns = 3
		return false
	return true

func _add_settlement_tier2_buttons(data: Dictionary):
	# UX-2 (GT-Slice-3): REVIEW is a frozen staged-decision surface — no
	# dial / holdout / coverage affordances render there. The backend already
	# withholds them server-side (rows carry empty lists outside PROPOSE);
	# this client gate keeps the contract explicit at the render layer too.
	if str(data.get("dialogue_mode", "REVIEW")) != "PROPOSE":
		return
	# LV-14(b) (row EP F3): ONE ROW PER COURT, and a last row for the coverage
	# suggestions — a per-court row can never lose a court. Session UI-3
	# (November 12, 2026): the rows are REAL Buttons inside their court's card
	# (the card's `_court_flows` host, made by `_render_per_court_table`), no
	# longer a rail of their own under the table: "Demand more of Austria" stands
	# under Austria's words. The Coverage row follows the last card.
	var court_rows: Array = []   # [{index, label, affordances}]
	var per_court = data.get("per_court_acceptance", [])
	if per_court is Array:
		var court_index := -1
		for row in per_court:
			court_index += 1
			if not (row is Dictionary):
				continue
			var court_affordances: Array = []
			# Focused dials ("Demand more of <court>" / "Ease <court>") ride on every
			# dialable row; holdout Ease/Drop ride on holdout rows.
			var dial_actions = row.get("dial_actions", [])
			if dial_actions is Array:
				for da in dial_actions:
					if da is Dictionary and str(da.get("action", "")) != "":
						court_affordances.append(da)
			var holdout_actions = row.get("holdout_actions", [])
			if holdout_actions is Array:
				for ha in holdout_actions:
					if ha is Dictionary and str(ha.get("action", "")) != "":
						court_affordances.append(ha)
			if not court_affordances.is_empty():
				court_rows.append({
					"index": court_index,
					"label": Utils.display_nation_name(str(row.get("nation", "?"))),
					"affordances": court_affordances,
				})
	var coverage: Array = []
	var coverage_suggestions = data.get("coverage_add_suggestions", [])
	if coverage_suggestions is Array:
		for cs in coverage_suggestions:
			if cs is Dictionary and str(cs.get("action", "")) != "":
				coverage.append(cs)
	if not coverage.is_empty():
		court_rows.append({"index": -1, "label": "Coverage", "affordances": coverage})
	# the short window: a court's line holds its three buttons at one height
	var compact: bool = Utils.compact_view()
	for entry in court_rows:
		var at: int = int(entry.get("index", -1))
		var line: HFlowContainer = _court_flows.get(at) if at >= 0 else _coverage_flow
		if line == null:
			continue
		if at < 0:
			var caption := Label.new()
			caption.text = str(entry.get("label", "")) + ":"
			caption.custom_minimum_size = Vector2(0, COMPACT_ROW_HEIGHT if compact else 36)
			caption.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
			caption.theme_type_variation = &"Caption"
			caption.add_theme_color_override("font_color", Color(COLOR_GOLD))
			line.add_child(caption)
		for aff in entry.get("affordances", []):
			var btn = Button.new()
			# Row PW (plain words): the face and its hover by what the press does.
			var court_face: Array = plain_court_face(aff)
			btn.text = str(court_face[0])
			btn.tooltip_text = str(court_face[1])
			# Session UI-4: folded, a court's three buttons wear short faces (Demand
			# more / Ease / Drop) in its status row; the full label and the
			# description are the hover. On the page the full label stands.
			var short_face: String = _short_face(str(aff.get("action", ""))) if at >= 0 and Utils.explanations_folded() else ""
			var face_tip: String = str(court_face[1])
			if short_face != "":
				btn.text = short_face
				face_tip = (str(court_face[0]) + " — " + face_tip) if face_tip != "" else str(court_face[0])
			btn.custom_minimum_size = Vector2(0.0 if (compact or short_face != "") else 150.0, COMPACT_ROW_HEIGHT if (compact or short_face != "") else 36.0)
			# Session UI-2: one button language — the theme's gilt face.
			btn.theme_type_variation = &"CaptionButton"
			# Session UI-3: a Button's default STOP eats the wheel before the
			# body can scroll (PC15-18's trap, on a button now).
			btn.mouse_filter = Control.MOUSE_FILTER_PASS
			# F5 (row EP, LV-14(a)): a row chip may be honestly unavailable —
			# the "Separate peace with <court>" chip carries the same
			# `available` / `disabled_reason_display` pair the rail's
			# substitute does, and renders shut WITH its reason.
			# DDB-8 (S13b): through `Utils.set_available` — "Bavaria is still
			# at war with Austria" is the shut chip's own reason.
			var aff_available := bool(aff.get("available", true))
			var aff_reason := str(aff.get("disabled_reason_display", ""))
			var aff_scope: String = str(aff.get("scope", ""))
			var aff_dead: String = _pw_dial_dead_reason(str(aff.get("action", "")), aff_scope) if aff_scope != "" else ""
			# PW-X13: the court's own next step leads its hover; a press that would
			# change nothing is shut before it is made
			var aff_next: Dictionary = _pw_dial_next(str(aff.get("action", "")), aff_scope) if aff_scope != "" else {}
			if str(aff_next.get("line", "")) != "":
				face_tip = str(aff_next.get("line", "")) + "\n" + face_tip
			if aff_dead == "" and bool(aff_next.get("dead", false)):
				aff_dead = str(aff_next.get("why", "nothing more can change"))
			if aff_dead != "":   # row PW: a press here changes nothing
				aff_available = false
				aff_reason = "Nothing more to change — " + aff_dead + "."
			Utils.set_available(btn, aff_available, face_tip,
				aff_reason if aff_reason != "" else face_tip)
			btn.pressed.connect(_on_settlement_tier2_affordance.bind(aff))
			line.add_child(btn)
		# the host (a court's wrapper beneath its words, the coverage row) stands
		# only where it holds buttons
		if line.has_meta("host"):
			(line.get_meta("host") as Control).visible = true

func _short_face(action: String) -> String:
	"""Session UI-4: a court row's short button face, by the affordance's action.
	Row PW (plain words): the faces say what the press does to the DEAL — the
	table's own words ("Ease", "Drop") told a first reader nothing."""
	match action:
		"settlement_dial_harsher":
			return "Ask more"
		"settlement_dial_generous":
			return "Offer more"
		"settlement_cover_drop":
			return "Leave out"
	return ""


# Row PW "Plain Words" (November 18, 2026 — the first playtest: "diplomacy is
# very confusing"). The peace table's rail, by the option's ACTION: what the
# button does, on its face, and one plain sentence for its hover. The
# backend's `label` stays the option's name (no road that reads it changes).
const PLAIN_FACES := {
	"settlement_dial_harsher": ["Ask for more", "Ask more of every court. Each court's answer updates at once."],
	"settlement_dial_generous": ["Offer them more", "Offer every court more gold. Your land is never added unless you choose it. Each court's answer updates at once."],
	"submit_settlement_for_review": ["Review and sign", "See the whole deal once more — then sign it, or go back and change it. Nothing is sent yet."],
	"suspend_settlement_editor": ["Cancel", "Close the talks. Nothing is sent; this draft is kept until the turn ends."],
	"back_out_settlement": ["Cancel", "Close without signing. Nothing changes."],
	"confirm_settlement": ["Sign the peace", "Sign. The war ends on these terms."],
	"return_to_settlement_terms": ["Go back and change the terms", "Return to the talks with this draft."],
	"open_war_detail": ["See the war", "Close this and open the war's own window."],
}


# Row PW (plain words): the table's own guidance sentences name its buttons and
# its verdict in the table's old trade ("Will NOT carry as drafted", "Holding
# out", "use 'More generous'", "Submit for Review", "Ratify"). The backend's
# sentences stay what every road, rule and pin reads; the popup PRINTS this
# reading of them — each phrase to the words now on the buttons. Ordered: the
# longer phrase first.
const TABLE_WORDS := [
	["Will NOT carry as drafted — every court must reach", "They will not sign this — every court's number must reach"],
	["Will carry as drafted — every court at or above", "They will sign — every court is at or above"],
	["Will NOT carry as drafted", "They will not sign this"],
	["Will carry as drafted", "They will sign"],
	["Holding out:", "Refusing:"],
	["'More generous'", "'Offer them more'"],
	["More generous", "Offer them more"],
	["'Harsher terms'", "'Ask for more'"],
	["Harsher terms", "Ask for more"],
	["Submit for Review", "Review and sign"],
	["Back Out", "Cancel"],
	["Drop a court from the table (they fight on)", "Leave a court out (it fights on)"],
	["Drop a court from the table", "Leave a court out"],
	["ratification", "signing"],
	["Ratify", "Sign"],
	["ratify", "sign"],
	["ratified", "signed"],
	["won't accept", "will not sign"],
]


# PW-X12: what stands in the change line's row before the first press.
const CHANGE_LINE_HINT := "What each press changes is written on this line."
# Row PW (the blind reading): what the number on each court's row is.
const TABLE_NUMBER_CAPTION := "The number on each row is how willing that court is to sign — it signs at 50. It rises as you win the war and as you offer more, and falls as you ask more."
# Row PW part 2: what the review will find, on the button that opens it.
const REVIEW_WILL_SIGN := "they would all sign"
const REVIEW_WILL_NOT_SIGN := "they will not sign it yet"


func _pw_plain_table_strings(data: Dictionary) -> void:
	"""Row PW: the peace table's guidance sentences re-worded ONCE as its data
	arrives (TABLE_WORDS), so every site that prints them — the head, the
	verdict tile's hover, the counsel note, the review's "Why not" — reads the
	plain form. Display strings only; nothing the backend reads back."""
	for key in ["propose_carry_hint", "ratify_blocked_reason"]:
		if data.get(key) is String:
			data[key] = plain_table_words(str(data[key]))
	var overall = data.get("overall_acceptance", {})
	if overall is Dictionary:
		for key in ["carry_verdict_display", "summary_display"]:
			if (overall as Dictionary).get(key) is String:
				(overall as Dictionary)[key] = plain_table_words(str((overall as Dictionary)[key]))


static func plain_table_words(text: String) -> String:
	"""A guidance sentence of the table in the words on its buttons (TABLE_WORDS)."""
	var out := text
	for pair in TABLE_WORDS:
		out = out.replace(str(pair[0]), str(pair[1]))
	return out


static func plain_option_face(action: String, label: String, tip: String) -> Array:
	"""[face, hover] for a rail option of the peace table — the plain pair for
	a known action, else the option's own label and description."""
	if action == "confirm_settlement" and label.findn("white peace") >= 0:
		return ["Sign a white peace", "Sign. The war ends and nothing changes hands."]
	if PLAIN_FACES.has(action):
		var pair: Array = PLAIN_FACES[action]
		return [str(pair[0]), str(pair[1])]
	if action == "seek_armistice_instead":
		# "Armistice with Britain only" -> "Truce with Britain only" (the
		# Cabinet's own word for it: "Ask for a truce")
		return [label.replace("Armistice with", "Truce with"), tip.replace("an armistice", "a truce")]
	return [label, tip]


static func plain_court_face(aff: Dictionary) -> Array:
	"""[face, hover] for a per-court button of the peace table, by its action
	and the court it names — "Ask more of Russia", "Offer Russia more",
	"Leave Russia out". Every other affordance keeps its own label."""
	var court := Utils.display_nation_name(str(aff.get("nation", aff.get("scope", ""))))
	var label := str(aff.get("label", "???"))
	var tip := str(aff.get("description", ""))
	if court == "":
		return [label, tip]
	match str(aff.get("action", "")):
		"settlement_dial_harsher":
			return ["Ask more of " + court, "Ask more of " + court + " alone. Their answer updates at once."]
		"settlement_dial_generous":
			return ["Offer " + court + " more", "Offer " + court + " more gold. Your land is never added unless you choose it."]
		"settlement_cover_drop":
			return ["Leave " + court + " out", "Leave " + court + " out of this peace. You stay at war with them."]
		"settlement_cover_add":
			return ["Add " + court + " to this peace", "Bring " + court + " into these talks."]
	return [label, tip]

func _is_default_builder(dtype: String, data: Dictionary) -> bool:
	"""PC-F34: true when `show_dialogue`'s match fell to `_build_content`
	(the one builder besides the settlement's that prints the refusal)."""
	if data.has("war_context_snapshot"):
		return false
	return dtype not in ["mission", "feasibility", "advisory", "advisory_threat",
		"advisory_recommendation", "war_purpose_selection", "force_declare_war_confirmation",
		"conflict_alert", "ultimatum_confirm", "ultimatum_demand_wizard", "settlement_confirm",
		"settlement_scope_replace_confirm", "settlement_pair_substitute_confirm",
		"incoming_settlement_offer", "ally_settlement_petition"]


func _build_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var proposal_display = data.get("proposal_type_display", "Proposal")

	var bbcode = ""
	bbcode += "[b]DIPLOMATIC PROPOSAL — %s[/b]\n\n" % Utils.display_nation_name(str(target))
	# DDB-9 (S13b): a refused send re-mounts this popup with its reason
	# (`transient_error_display`, set by main.gd) — the settlement surface's
	# PF-1 line, on the ordinary proposal too, so a refusal is never a silent
	# blink (diplomacy-first #5).
	var proposal_error = _safe_str(data.get("transient_error_display"))
	if proposal_error != "":
		bbcode += "[color=#e0a040]⚠ %s[/color]\n\n" % proposal_error

	# BPH-A: Annotated terms grouped by direction
	var annotated = data.get("annotated_terms", [])
	if not annotated.is_empty():
		bbcode += _build_annotated_terms_section(annotated)
	else:
		# Legacy fallback: flat terms summary
		var terms = data.get("proposal_terms_summary", [])
		if not terms.is_empty():
			bbcode += "[b]Terms Talleyrand proposes:[/b]\n"
			for t in terms:
				bbcode += "  [color=#e0c070]•[/color] %s\n" % str(t)
			bbcode += "\n"

	# Harshness
	var harshness_label = data.get("harshness_label", "")
	if harshness_label:
		var h_color = "#80c080"  # green for Low
		if harshness_label == "Moderate":
			h_color = "#e0e060"
		elif harshness_label == "High":
			h_color = "#e09040"
		elif harshness_label == "Very High":
			h_color = "#e66262"
		bbcode += "Harshness: [color=%s]%s[/color]\n" % [h_color, harshness_label]

	# Acceptance estimate
	var acceptance = data.get("acceptance_estimate", -1)
	# G4F-13: prefer the constructibility-aware verdict copy ("COUNTER
	# expected" / "REJECT likely — no counter within their means") over the
	# raw band outcome, so the preview never promises a counter the AI
	# cannot build.
	var outcome = str(data.get("acceptance_outcome_display", data.get("acceptance_outcome", "")))
	if acceptance >= 0:
		var a_color = "#e66262"  # red
		if acceptance >= 50:
			a_color = "#80c080"  # green
		elif acceptance >= 30:
			a_color = "#e0e060"  # yellow
		bbcode += "Acceptance estimate: [color=%s]~%d%%[/color] (%s)\n" % [a_color, acceptance, outcome]
		var hint = data.get("acceptance_hint", "")
		if hint:
			bbcode += "[color=#" + Utils.toned_hex("a0a0a0") + "]%s[/color]\n" % hint
	# G4F-13: the ratify gate can veto a formula-passing deal (PEACE needs
	# relations >= -60) — say so BEFORE the player spends DP on it.
	var gate_warning = str(data.get("ratification_gate_warning", ""))
	if gate_warning != "":
		bbcode += "[color=#e0a040]%s[/color]\n" % gate_warning
	# FUN-2b (row FUN, "peace terms priced"): the peace's fear of France —
	# land demanded frightens Europe, land given back calms its court — said
	# before the send, as the settlement table says it.
	var proposal_fear = _safe_str(data.get("fear_line"))
	if proposal_fear != "" and proposal_fear != "null":
		bbcode += "[color=#e0a040]%s[/color]\n" % proposal_fear.replace("[", "[lb]")

	# DP cost
	var dp_cost = data.get("dp_cost", -1)
	if dp_cost >= 0:
		bbcode += "DP cost: [color=#80a0d0]%d[/color]\n" % dp_cost

	var warnings = data.get("warnings", [])
	if not warnings.is_empty():
		bbcode += "\n[b]Political Context:[/b]\n"
		# IGR-A2: the backend no longer inlines these lines into the prose
		# above, so this block is now their ONLY surface. S14E-25's sweep:
		# every warning is printed (the popup scrolls) — a cap of any size
		# leaves the rest with no way open.
		for warning in warnings:
			var severity = str(warning.get("severity", "low"))
			var color = "#e0c070"
			if severity == "critical":
				color = "#e66262"
			elif severity == "high":
				color = "#e09040"
			elif severity == "medium":
				color = "#e0c060"
			bbcode += "  [color=%s]•[/color] %s\n" % [color, str(warning.get("text", ""))]

	# Talleyrand commentary
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += _talleyrand_paragraph_bbcode(str(ttext))

	return bbcode


# S14G-X53 (Pre-Deploy S14h part 1, October 26, 2026): S14G-8's menu body is
# `talleyrand_text` + "\n\nThe paths before us, Sire:\n• …" — the backend
# appends the option list to the VOICE field, and this builder wrapped the
# whole of it in the italic quoted paragraph, so the list stood inside
# Talleyrand's quotation marks. The prose stays quoted and italic; the list
# (its lead-in line and one line per option, the bullet kept) renders after it
# as plain lines.
const MENU_BODY_MARKER := "\n\nThe paths before us, Sire:"


func _talleyrand_paragraph_bbcode(ttext: String) -> String:
	var at: int = ttext.find(MENU_BODY_MARKER)
	var prose: String = ttext if at < 0 else ttext.substr(0, at)
	var bbcode := ""
	if prose.strip_edges() != "":
		bbcode += "\n[color=#c0b080][i]\"%s\"[/i][/color]\n" % prose
	if at >= 0:
		var lines: PackedStringArray = ttext.substr(at + 2).split("\n")
		bbcode += "\n"
		for i in lines.size():
			var line: String = lines[i].strip_edges()
			if line == "":
				continue
			bbcode += ("[b]%s[/b]\n" % line) if i == 0 else ("%s\n" % line)
	return bbcode


func _build_settlement_content(data: Dictionary) -> String:
	var war_label = str(data.get("war_label", data.get("war_id", "Settlement")))
	var scope = str(data.get("coverage_scope_display", data.get("war_scope_display", "Settlement review")))
	var review = data.get("review_sections", {})
	var sections = review.get("sections", {}) if review is Dictionary else {}
	var bbcode = ""

	# PF-1 (D3): a failed settlement action re-mounts this popup on its
	# unchanged dialogue with the failure reason attached by main.gd. Render
	# it as the first line so a blocked dial / Submit / Ratify never reads
	# as a silent no-op blink.
	var transient_error = _safe_str(data.get("transient_error_display"))
	if transient_error != "":
		bbcode += "[color=#e0a040]⚠ %s[/color]\n\n" % transient_error

	# SC-17: Humanize the malformed-payload guard. Players never need to
	# see raw structured key names; the voice-resolved talleyrand_text
	# below stays mounted while the player escapes via Back Out / war
	# detail.
	var missing = []
	for key in ["war_label", "review_sections", "covered_enemy_display_chips"]:
		if not data.has(key):
			missing.append(key)
	if missing.size() > 0 and str(data.get("type", data.get("dialogue_type", ""))) == "settlement_confirm":
		bbcode += "[color=#e66262]We could not prepare this settlement review. Reopen from war detail.[/color]\n\n"

	var awe = review.get("awe_tag_displays", data.get("awe_tag_displays", [])) if review is Dictionary else []
	if awe is Array and awe.size() > 0:
		bbcode += "[color=#e0c070][b]" + str(awe[0]) + "[/b][/color]\n"

	# SC-19: Settlement heading routes through the backend-resolved
	# settlement voice family (talleyrand_text). When ratification is
	# blocked the backend supplies blocked-banner copy that suppresses
	# "Will they accept?" framing; otherwise the live-review voice line
	# carries acceptance band + top blocker. Foreign-court / observer
	# settlements get their own chancery voice via the same field.
	var accepting_side = str(data.get("accepting_side", ""))
	var leaders = data.get("staged_leaders", {})
	var accepting_leader = "their leader"
	if leaders is Dictionary and accepting_side != "":
		accepting_leader = str(leaders.get(accepting_side, accepting_leader))
	# UXR3-31 (Pre-Deploy S12 part 2): the per-court rows lead. The heading
	# keeps one line; Talleyrand's voice paragraph (`talleyrand_text`, five
	# bold lines over the table) opens the footer, under the table and its
	# Press / Ease / Drop rows (`_build_settlement_footer`).
	var can_ratify_now = bool(data.get("can_ratify", true))
	# S14D-X6 (October 23, 2026): PROPOSE has no Ratify — its acts are the
	# dials and Submit for Review — so its heading names the draft and the
	# review; REVIEW keeps ratification.
	var dialogue_mode = str(data.get("dialogue_mode", "REVIEW"))
	if _figures_first(data):
		# Session UI-6 (F16): Folded, the verdict is the panel's tile under the
		# title row (`_sync_verdict_panel`); its heading sentence is that tile's hover.
		pass
	elif dialogue_mode == "PROPOSE":
		# Session UI-2: the verdict stands in the title face — gilt when the
		# table carries, the alert red when it does not.
		if can_ratify_now:
			bbcode += Utils.HEAD_OPEN + _verdict_heading_words(data) + Utils.HEAD_CLOSE + "\n"
		else:
			bbcode += "[font=" + Utils.TITLE_FONT + "][color=#" + _ALERT_HEX + "]" + _verdict_heading_words(data) + "[/color][/font]\n"
	elif can_ratify_now:
		bbcode += Utils.HEAD_OPEN + _verdict_heading_words(data) + Utils.HEAD_CLOSE + "\n"
	else:
		bbcode += "[font=" + Utils.TITLE_FONT + "][color=#" + _ALERT_HEX + "]" + _verdict_heading_words(data) + "[/color][/font]\n"
	# Session UI-5 (F16): Folded, the war line repeats the title row and stands
	# under "▸ counsel" (`_build_settlement_counsel_below`); On the page, as ever.
	if not Utils.explanations_folded():
		bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]%s - %s[/color]\n" % [war_label, scope]
	# S14d: the table's first-open line is NOT here. Measured on the re-shot
	# frame (part 1's second landing): at Interface Scale 2.0 the EA-E6 fit
	# leaves this head region ONE line tall (SETTLEMENT_LINE_FLOOR), and that
	# line must stay the verdict — a third head line was never seen. The line
	# opens the FOOTER instead (`_build_settlement_footer`), whose first line
	# is seen at both scales.

	# UX-2 (GT-Slice-3): REVIEW reads as a staged-decision surface, visually
	# distinct from the PROPOSE authoring surface — the terms are frozen, the
	# blockers are promoted to the top, and no authoring affordances render
	# anywhere below (the backend already withholds them server-side).
	if dialogue_mode == "REVIEW":
		# Row PW (plain words): "STAGED FOR REVIEW — the terms are frozen.
		# Ratify, revise, or return to shaping." told a first reader nothing.
		if can_ratify_now:
			bbcode += "[color=#80a0d0][b]REVIEW[/b] — nothing is sent yet. Sign it, or go back and change the terms.[/color]\n"
		else:
			bbcode += "[color=#80a0d0][b]REVIEW[/b] — nothing is sent yet. They will not sign this; go back and change the terms.[/color]\n"
		if not can_ratify_now:
			var promoted_blocker = plain_table_words(str(data.get("ratify_blocked_reason", "")))
			if promoted_blocker != "":
				bbcode += "[color=#e0a040]▸ Why not: %s[/color]\n" % promoted_blocker
			var overall_review = data.get("overall_acceptance", {})
			if overall_review is Dictionary:
				var holdouts = overall_review.get("holdout_courts", [])
				if holdouts is Array and holdouts.size() > 0:
					var holdout_names: Array = []
					for holdout in holdouts:
						holdout_names.append(Utils.display_nation_name(str(holdout)))
					# (said once: the "Why not" line above names them with their numbers)
					if str(data.get("ratify_blocked_reason", "")).find("Refusing:") < 0:
						bbcode += "[color=#e0a040]▸ Refusing: %s[/color]\n" % ", ".join(PackedStringArray(holdout_names))

	# Session UI-5 (F16): Folded, "Covered enemies" repeats the war line and
	# stands under "▸ counsel" too.
	if not Utils.explanations_folded():
		bbcode += _covered_enemies_line(data)
	var uncovered = data.get("uncovered_enemy_display_chips", review.get("uncovered_enemy_display_chips", [])) if review is Dictionary else []
	if uncovered is Array and uncovered.size() > 0:
		bbcode += "[color=#e0a040][b]Still at war:[/b] " + ", ".join(PackedStringArray(uncovered)) + "[/color]\n"

	# The per-court table itself renders into the scrollable PerCourtTable
	# region (GT-Slice-3 / UX-5 — see _render_per_court_table); the post-table
	# sections render into the footer region (_build_settlement_footer).
	return bbcode


func _covered_enemies_line(data: Dictionary) -> String:
	var chips = data.get("covered_enemy_display_chips", null)
	if chips == null:
		var raw_chips = data.get("covered_enemy_participants", [])
		chips = []
		if raw_chips is Array:
			for raw_chip in raw_chips:
				chips.append(Utils.display_nation_name(str(raw_chip)))
	if chips is Array and chips.size() > 0:
		return "[b]Covered enemies:[/b] " + ", ".join(PackedStringArray(chips)) + "\n"
	return ""


func _build_settlement_footer(data: Dictionary) -> String:
	var review = data.get("review_sections", {})
	var sections = review.get("sections", {}) if review is Dictionary else {}
	var bbcode = ""
	# Session UI-6 (F16): Folded, the reading, the titles, the manner, the allies,
	# the warnings and the terms stand in "The peace" card and the counsel note.
	var figures: bool = _figures_first(data)
	# S14d (TABLE_LESSON_SPEC §2 line 3): the table's first-open line stood
	# here, the footer's head, while the head region was a one-line scroll at
	# Interface Scale 2.0. Session UI-3 (November 12, 2026): the head never
	# scrolls and the footer is the body's tail, so the line now opens the BODY
	# (`_render_per_court_table` — the first thing under the verdict, seen with
	# the first court's "Demand more" at both scales).
	# SC-19's settlement voice (the backend-resolved `talleyrand_text`): the
	# live-review line or the blocked banner, under the table since UXR3-31.
	var heading_voice = str(data.get("talleyrand_text", ""))
	if heading_voice != "" and not figures:
		# Session UI-2: Talleyrand's reading is a quote block. Session UI-3: it
		# opens from its first sentence ("▸ more"), the whole reading in place.
		bbcode += _quote_block(_fold_first_sentence("settle.talleyrand", heading_voice), "e0c070") + "\n"
	# DDB-5 (S13b): every province whose title the treaty fixes — the
	# ratifier's own status-quo rule, read before the signature, our own
	# homeland first.
	var titled = data.get("status_quo_review", [])
	if titled is Array and titled.size() > 0 and not figures:
		# PC-F33 (S13e part 4): the "White Peace" that confirms every holding
		# is labelled as the peace on the held line.
		var held_note = str(data.get("held_line_note", ""))
		if held_note != "":
			bbcode += "[b][color=#e0c070]%s[/color][/b]\n" % held_note
		bbcode += "[b]What the treaty titles[/b]\n"
		for line in titled:
			bbcode += "  [color=#e0c070]*[/color] %s\n" % str(line)
		bbcode += "\n"
	# S14E-15: what this peace does to a formable road the bloc has begun
	# against a covered court ("... closes the Ireland carve — Ulster not yet
	# held."), the backend road builder's own line.
	var road_closing = data.get("road_closing_lines", [])
	if road_closing is Array and road_closing.size() > 0:
		for line in road_closing:
			bbcode += "[color=#e0a040]%s[/color]\n" % Utils.humanize_nation_keys_in_text(str(line))
		bbcode += "\n"

	# VP1-X7 (S14b part 2): the table's Revanche and each covered court's
	# manner — the latch's own reading of these terms.
	if not figures:
		bbcode += _settlement_designs_lines(data)

	var ally_petitions = data.get("ally_petitions", [])
	if ally_petitions is Array and ally_petitions.size() > 0:
		bbcode += "[b]Allied petitions[/b]\n"
		var petition_index = 0
		for petition in ally_petitions:
			if not petition is Dictionary:
				petition_index += 1
				continue
			var ally = str(petition.get("ally_nation", "An ally"))
			var ally_voice = str(petition.get("ally_voice", ""))
			if ally_voice != "":
				bbcode += "  [color=#e0c070]*[/color] [i]\"" + ally_voice + "\"[/i]\n"
			else:
				bbcode += "  [color=#e0c070]*[/color] " + Utils.display_nation_name(ally) + " petitions over settlement scope.\n"
			# DDB-28: answered here, on the staged draft — the petition no
			# longer waits until the settlement is ratified and gone.
			if str(petition.get("petition_key", "")) != "":
				bbcode += "    [url=petition:%d:grant][color=#80c080]Grant[/color][/url]   [url=petition:%d:decline][color=#e08060]Decline[/color][/url]\n" % [petition_index, petition_index]
			petition_index += 1
		bbcode += "\n"

	var allies = sections.get("allies", {}) if sections is Dictionary else {}
	if allies is Dictionary and not figures:
		var rows = allies.get("rows", [])
		if rows is Array and rows.size() > 0:
			bbcode += "[b]Allies and Standing[/b]\n"
			for row in rows:
				if not row is Dictionary:
					continue
				var nation = str(row.get("nation", "?"))
				var standing = str(row.get("standing_display", row.get("standing", "Standing").replace("_", " ").capitalize()))
				var side_label = str(row.get("side_label", row.get("side", "")))
				var stamps = []
				if side_label != "":
					stamps.append(side_label)
				if bool(row.get("is_leader", false)):
					stamps.append("war leader")
				if bool(row.get("is_beneficiary", false)):
					stamps.append("rewarded")
				var stamp_text = ""
				if stamps.size() > 0:
					stamp_text = " [color=#" + Utils.COLOR_INFO + "](" + ", ".join(PackedStringArray(stamps)) + ")[/color]"
				bbcode += "  [color=#e0c070]*[/color] %s - %s%s\n" % [Utils.display_nation_name(nation), standing, stamp_text]
			var overflow = int(allies.get("overflow_count", 0))
			if overflow > 0:
				bbcode += "  [color=#" + Utils.COLOR_INFO + "]+%d more participants in the ledger[/color]\n" % overflow
			bbcode += "\n"

	# S14E-10 / S14E-D3: the allies this settlement LEAVES OUT, priced before
	# the click ("Spain is left out: -18 relation and a grievance; Make Amends
	# (400g + 2 DP) clears it.") - the backend's own plan for the ratifier, so
	# the list is the allies that will be punished and the figures the ones
	# that will be applied.
	var left_out = data.get("shut_out_forecast", [])
	if left_out is Array and left_out.size() > 0 and not figures:
		bbcode += "[b]Left out of the peace[/b]\n"
		for left_row in left_out:
			if not left_row is Dictionary:
				continue
			var left_line = str(left_row.get("display", ""))
			if left_line != "":
				bbcode += "  [color=#e0a040]*[/color] " + Utils.humanize_nation_keys_in_text(left_line.replace("[", "[lb]")) + "\n"
		bbcode += "\n"

	# S14E-D8 / S14E-X51 (S14f part 2): and the allies the ratifier does NOT
	# punish - the ally the instrument names ("Austria takes Tyrol by it and
	# thanks us (+10 relation).") and the ally whose war the table does not
	# touch ("Spain fights on alone against Britain - the table does not touch
	# her war.") - stated before the click, from the same plan the ratifier runs.
	var ally_lines = data.get("ally_standing_forecast", [])
	if ally_lines is Array and ally_lines.size() > 0 and not figures:
		bbcode += "[b]The allies[/b]\n"
		for ally_row in ally_lines:
			if not ally_row is Dictionary:
				continue
			var ally_line = str(ally_row.get("display", ""))
			if ally_line != "":
				bbcode += "  [color=#80c080]*[/color] " + Utils.humanize_nation_keys_in_text(ally_line.replace("[", "[lb]")) + "\n"
		bbcode += "\n"

	# G4F-12 (Gate-4 smoke): this footer block is the LEAD COURT's score
	# (the pre-refront single-leader gate), not a deal aggregate — on the
	# per-court table it duplicated one row, read as "the aggregate", and
	# could flash green ("Will sign") under a table the red header verdict
	# says will NOT carry. The header carry verdict + per-court rows own
	# acceptance on the settlement table; render this block only when no
	# per-court rows exist (legacy/single-court payloads).
	var has_per_court_rows = (
		data.get("per_court_acceptance", []) is Array
		and (data.get("per_court_acceptance", []) as Array).size() > 0
	)
	var acceptance = data.get("acceptance_display", sections.get("acceptance", {}))
	if not has_per_court_rows and acceptance is Dictionary and not acceptance.is_empty():
		var band = str(acceptance.get("band_display", acceptance.get("band", "Review").replace("_", " ").capitalize()))
		var band_code = str(acceptance.get("band", "")).to_lower()
		# Color decisions are made off the raw enum band code, never the
		# humanized `band` string — that way a future tweak to
		# ACCEPTANCE_BAND_DISPLAY wording does not silently swap the colour.
		var color = "#e66262"
		if band_code in ["accept", "acceptable"]:
			color = "#80c080"
		elif band_code == "near_acceptable":
			color = "#e0e060"
		bbcode += "[b]Acceptance[/b]\n"
		# SC-15b: structurally blocked acceptance must not show a
		# numeric `0 / 50` line that reads like a tunable score gap.
		# The backend payload sets total/threshold to null in this
		# case and supplies blocker_display + band_display="Blocked".
		if band_code == "blocked" or acceptance.get("total") == null or acceptance.get("threshold") == null:
			var blocker_display = str(acceptance.get("blocker_display", ""))
			bbcode += "  [color=%s]%s[/color]" % [color, band]
			if blocker_display != "":
				bbcode += " — " + blocker_display
			bbcode += "\n"
		else:
			# SC-20: render exactly one acceptance label per band. The
			# legacy " (phrase)" suffix that produced "Unlikely (Likely
			# to reject)" duplicates is gone; band_display is the single
			# player-facing label per band.
			var total = int(acceptance.get("total", 0))
			var threshold = int(acceptance.get("threshold", 50))
			bbcode += "  [color=%s]%d / %d - %s[/color]\n" % [color, total, threshold, band]
		var top_blocker = str(acceptance.get("top_blocker_display", ""))
		var top_value = str(acceptance.get("top_blocker_value_display", ""))
		# May 24, 2026 audit punch list Tier 3 P3 polish: when the
		# acceptance band reads "Acceptable" and the total comfortably
		# exceeds threshold (>= +10), suppress the "Top pressure" line
		# so the popup does not read as conflicting with its own verdict.
		# The line still renders when the score is close to threshold
		# (the player needs to know which component is the swing factor),
		# in non-accept bands, and on structurally blocked acceptance
		# (covered separately above).
		var suppress_top_pressure = false
		if band_code in ["accept", "acceptable"]:
			var current_total = int(acceptance.get("total", 0))
			var current_threshold = int(acceptance.get("threshold", 50))
			if current_total - current_threshold >= 10:
				suppress_top_pressure = true
		if top_blocker != "" and not suppress_top_pressure:
			bbcode += "  Top pressure: " + top_blocker
			if top_value != "":
				bbcode += " " + top_value
			bbcode += "\n"
		var ratify_blocked_reason = str(data.get("ratify_blocked_reason", ""))
		if ratify_blocked_reason != "":
			bbcode += "  [color=#e0a040]" + ratify_blocked_reason + "[/color]\n"
		# May 24, 2026 audit punch list Tier 2: render the
		# `terminal_recovery_copy` field after `ratify_blocked_reason`
		# so the chancery recovery line authored by the backend via
		# `settlement_no_alternative_route_chancery` actually reaches
		# the player. Backend emits empty string when ratification is
		# available or War Detail recovery is actionable; this render
		# is therefore a no-op outside the terminal-stale state.
		var terminal_recovery_copy = str(data.get("terminal_recovery_copy", ""))
		if terminal_recovery_copy != "":
			bbcode += "  [color=#" + Utils.toned_hex("a0a0a0") + "][i]" + terminal_recovery_copy + "[/i][/color]\n"
		bbcode += "\n"

	# G4F-20: the SC-16 forced-alliance coalition threat projection was
	# computed and shipped on every preview but never rendered — the only
	# consumer died with the retired freeform editor. A forced alliance is
	# the single most coalition-provoking clause; the projection renders
	# whenever one is staged.
	var threat_preview = review.get("forced_alliance_threat_preview", {}) if review is Dictionary else {}
	if threat_preview is Dictionary:
		var threat_display = _safe_str(threat_preview.get("display"))
		if threat_display != "":
			var crossed = threat_preview.get("crossed_threshold_displays", [])
			var threat_color = "#e66262" if (crossed is Array and crossed.size() > 0) else "#e0a040"
			bbcode += "[color=%s]%s[/color]\n\n" % [threat_color, threat_display]

	var warnings = sections.get("warnings", {}) if sections is Dictionary else {}
	if warnings is Dictionary and not figures:
		var inline_warns = warnings.get("inline", [])
		if inline_warns is Array and inline_warns.size() > 0:
			bbcode += "[b]Warnings[/b]\n"
			for warning in inline_warns:
				if not warning is Dictionary:
					continue
				var severity = str(warning.get("severity", "WARNING"))
				var color = "#e66262" if severity == "HARD_STOP" else "#e0a040"
				var label = str(warning.get("code_display", warning.get("code", "Concern").replace("_", " ").capitalize()))
				var detail = str(warning.get("detail", ""))
				bbcode += "  [color=%s]*[/color] %s" % [color, label]
				if detail != "":
					bbcode += " - " + detail
				bbcode += "\n"
			var overflow_warns = warnings.get("overflow", [])
			if overflow_warns is Array and overflow_warns.size() > 0:
				bbcode += "  [color=#" + Utils.COLOR_INFO + "]+%d more warnings in the ledger[/color]\n" % overflow_warns.size()
			bbcode += "\n"

	var terms = sections.get("terms", {}) if sections is Dictionary else {}
	if terms is Dictionary and not figures:
		var term_rows = terms.get("rows", [])
		if term_rows is Array and term_rows.size() > 0:
			bbcode += "[b]Terms[/b]\n"
			for term in term_rows:
				if term is Dictionary:
					var label = str(term.get("display_label", term.get("type_display", "Settlement term")))
					var role = str(term.get("role_display", term.get("role", "")))
					if role != "":
						label = role + ": " + label
					bbcode += "  [color=#e0c070]*[/color] %s\n" % label
			var term_overflow = int(terms.get("overflow_count", 0))
			if term_overflow > 0:
				bbcode += "  [color=#" + Utils.COLOR_INFO + "]+%d more terms in the ledger[/color]\n" % term_overflow
			bbcode += "\n"

	# SETTLEMENT_UI_CLEANUP_SPEC v0.28 G2-Slice-W1 Concession Baseline:
	# when `concession_baseline_visible=true` the dialogue carries a
	# deterministic draft + humanized reasoning. The popup renders a
	# first-frame primary-weighted note describing the suggested
	# Talleyrand concession; the actual "Generate concession baseline"
	# action button is rendered alongside the existing options by the
	# editor surface. Click-time revalidation re-POSTs the preview and
	# only applies the baseline when the predicate still holds.
	if bool(data.get("concession_baseline_visible", false)) and not bool(data.get("surrender_preset", false)):
		var baseline = data.get("concession_baseline", {})
		if baseline is Dictionary:
			var reasoning = str(baseline.get("reasoning", ""))
			if reasoning != "":
				bbcode += "[color=#80c080][b]Talleyrand's concession draft:[/b] %s[/color]\n" % reasoning
	# Surrender preset banner: a single banner covers both the editor-side
	# "Talleyrand is offering a surrender draft" affordance and the
	# staged-outcome "surrender draft applied at ratification" state.
	# May 24, 2026 audit punch list Tier 3 P2 collapsed the previous
	# double-banner cluster (reasoning banner + outcome banner) into one
	# labeled block so the popup does not advertise the same draft twice.
	var surrender_preset_staged = bool(data.get("surrender_preset", false))
	var surrender_preset_visible = bool(data.get("surrender_preset_visible", false))
	if surrender_preset_staged or surrender_preset_visible:
		var preset_reasoning = ""
		var preset_payload = data.get("surrender_preset_payload", {})
		if preset_payload is Dictionary:
			preset_reasoning = str(preset_payload.get("reasoning", ""))
		if surrender_preset_staged:
			var staged_line = "[color=#d09080][b]Surrender draft[/b] — dependency consequence applied at ratification."
			if preset_reasoning != "":
				staged_line += " " + preset_reasoning
			staged_line += "[/color]\n"
			bbcode += staged_line
		else:
			if preset_reasoning != "":
				bbcode += "[color=#d0a080][b]Talleyrand's surrender draft:[/b] %s[/color]\n" % preset_reasoning
	# White peace banner: when the dialogue is staged with
	# `white_peace=true` the popup labels the outcome explicitly.
	if bool(data.get("white_peace", false)):
		bbcode += "[color=#a0a0d0][b]White Peace[/b] — no terms will be exchanged.[/color]\n"
	# SETTLEMENT_UI_CLEANUP_SPEC v0.30 G2-Slice-9 SC-33: Recurring-gold
	# draft payloads expose the finite payer / recipient / amount /
	# duration before the player clicks the structured authoring action.
	if bool(data.get("recurring_gold_preset_visible", false)):
		var recurring_payload = data.get("recurring_gold_preset_payload", {})
		if recurring_payload is Dictionary:
			var recurring_reasoning = str(recurring_payload.get("reasoning", ""))
			if recurring_reasoning != "":
				bbcode += "[color=#80b8c0][b]Talleyrand's recurring-gold draft:[/b] %s[/color]\n" % recurring_reasoning

	# G4F-16 (D3 never-wordless): disabled rail options carry their reason
	# in the popup body, not only in a hover tooltip the player may never
	# find. The backend emits `available: false` + `disabled_reason_display`
	# for the cooldown / already-in-armistice / insufficient-DP states.
	var withheld_lines = ""
	for opt in data.get("options", []):
		if not opt is Dictionary:
			continue
		if bool(opt.get("available", true)):
			continue
		var withheld_reason = _safe_str(opt.get("disabled_reason_display"))
		if withheld_reason == "":
			continue
		withheld_lines += "  [color=#" + Utils.COLOR_INFO + "]%s — %s[/color]\n" % [_safe_str(opt.get("label")), withheld_reason]
	if withheld_lines != "":
		bbcode += "[b]Not available now[/b]\n" + withheld_lines

	var ttext = data.get("talleyrand_text", "")
	if ttext and not figures:
		# the same reading, closing the footer: one note (`settle.talleyrand`)
		# opens both
		bbcode += _quote_block(_fold_first_sentence("settle.talleyrand", str(ttext), "\"", "\""), "c0b080")
	return bbcode


func _first_sentence_end(text: String) -> int:
	"""Session UI-3: where a passage's first sentence ends (`Utils.first_sentence_end`,
	the one rule the Cabinet's counsel reads too)."""
	return Utils.first_sentence_end(text)


func _fold_first_sentence(id: String, text: String, pre: String = "", post: String = "") -> String:
	"""Session UI-3: counsel opens from its first sentence. On the page the
	passage is `pre + text + post`, byte for byte; Folded, its first sentence
	and "▸ more" until the player opens it in place ("▾ less"). `pre` / `post`
	are what stands round it (a pair of quotation marks): with none the
	passage goes through `Utils.bb_note`; with some the link follows the
	closing mark, so a folded quotation is never left open."""
	var at: int = _first_sentence_end(text)
	if at < 0:
		return pre + text + post
	if pre == "" and post == "":
		return Utils.bb_note(id, text.substr(0, at), text.substr(at))
	if not Utils.explanations_folded():
		return pre + text + post
	if Utils.note_is_open(id):
		return pre + text + post + " " + Utils.note_link(id)
	return pre + text.substr(0, at) + post + " " + Utils.note_link(id)

func _safe_str(v) -> String:
	# Coalesce JSON null -> "" so a null field never renders as Godot's literal
	# "<null>". `row.get(key, "")` returns the present-but-null value (the default
	# only applies to MISSING keys), and str(null) == "<null>", which leaked into
	# the per-court table on first paint (delta_display is null before any dial).
	return "" if v == null else str(v)

# UXR3-F7 (Pre-Deploy S12 part 2): the settlement document stands on its
# 1160 x 980 ceiling (IGR-G1) with expanding regions which shared the spare
# height equally. A white peace's review holds a few lines in each, so empty
# bands split it. When the regions need less than the ceiling, the panel
# shrinks to them and each region takes the height of what it holds (its
# stretch ratio is that height; the table's floor drops to its rows). When
# they need more, nothing changes: IGR-G1's relax order stands.
# Session UI-3 (November 12, 2026): TWO regions now — the head and the body
# (the frame that holds the one scroll).
const DOCUMENT_SLACK := 4.0


func _document_regions() -> Array:
	return [content_label, per_court_frame]


func _reset_document_shares() -> void:
	for region in _document_regions():
		if region:
			region.size_flags_stretch_ratio = 1.0


func _refit_settlement_document() -> void:
	if str(current_data.get("type", "")) != "settlement_confirm" or not visible:
		return
	_reset_document_shares()
	Utils.clamp_centered_panel($PanelContainer)
	_fit_settlement_document()


func _region_need(region: Control) -> float:
	# The height a region's content takes: a label's text plus its box's
	# margins; the body's cards (the VBox inside the scroll).
	if region == per_court_frame:
		return per_court_body.get_combined_minimum_size().y + DOCUMENT_SLACK
	var label := region as RichTextLabel
	var box: StyleBox = label.get_theme_stylebox("normal")
	var margins: float = box.get_minimum_size().y if box else 0.0
	return float(label.get_content_height()) + margins + DOCUMENT_SLACK


# Row PW: true once the table stands fitted (`_fit_settlement_document` ran to
# its end) — a restage may then hold what stands (`show_dialogue`).
var _doc_fitted := false


func _hold_document(held: Dictionary) -> Dictionary:
	"""Row PW (the first playtest: "some screens bobble up and down"). A press
	on the peace table restages it: the same window, new words. The restage
	threw the window to its FULL size and its two regions to equal shares, and
	the fit shrank them again two frames on — measured on the real client, the
	window grew and shrank under every press of Harsher / More generous.

	The full values the clamp just set are RETURNED (the fit measures against
	them); the screen keeps what stood (`held`), so the window changes once,
	to the size its new words need — and not at all when they need the same."""
	var panel := $PanelContainer as Control
	var full := {"top": panel.offset_top, "bottom": panel.offset_bottom,
		"floor": per_court_frame.custom_minimum_size.y}
	panel.offset_top = float(held["top"])
	panel.offset_bottom = float(held["bottom"])
	per_court_frame.custom_minimum_size.y = float(held["floor"])
	var held_shares: Array = held["shares"]
	content_label.size_flags_stretch_ratio = float(held_shares[0])
	per_court_frame.size_flags_stretch_ratio = float(held_shares[1])
	return full


func _fit_settlement_document(full: Dictionary = {}) -> void:
	var panel := $PanelContainer as Control
	# the frame the text is set, a wrapping label has no width yet
	await get_tree().process_frame
	await get_tree().process_frame
	if not is_instance_valid(panel) or not visible:
		return
	# Row PW: `full` in hand = a restage whose old rect still stands on the
	# screen (`_hold_document`); the measure reads the FULL values from it.
	var held: bool = not full.is_empty()
	# EA-E6: the actions take one row where it fits — measured once the last
	# open's buttons are gone — and the clamp refits to it.
	if _fit_action_columns() and not held:
		Utils.clamp_centered_panel(panel)
	var have: float = (float(full["bottom"]) - float(full["top"])) if held \
		else (panel.offset_bottom - panel.offset_top)
	var floor_auth: float = float(full["floor"]) if held else per_court_frame.custom_minimum_size.y
	var need_panel: float = panel.get_combined_minimum_size().y
	if held:
		# ...as if the body's authored floor stood, not the held one
		var body_inner: float = per_court_frame.get_minimum_size().y
		need_panel += maxf(floor_auth, body_inner) \
			- maxf(per_court_frame.custom_minimum_size.y, body_inner)
	var shares: Array = []
	var table_floor: float = -1.0
	for region in _document_regions():
		if region == null or not region.visible:
			shares.append(0.0)
			continue
		var need: float = _region_need(region)
		var floor_y: float = region.get_combined_minimum_size().y
		if held and region == per_court_frame:
			floor_y = maxf(floor_auth, per_court_frame.get_minimum_size().y)
		if region == per_court_frame and need < floor_y:
			# the table's floor is a priority for a long table, not a band
			table_floor = need
			need_panel -= floor_y - need
			floor_y = need
		need_panel += maxf(need - floor_y, 0.0)
		shares.append(maxf(need, floor_y))
	need_panel = ceilf(need_panel)
	if need_panel >= have:
		if held:
			# the new words need the whole window: its full rect, the authored
			# floor, equal shares — what a first open would have left
			per_court_frame.custom_minimum_size.y = floor_auth
			_reset_document_shares()
			panel.offset_top = float(full["top"])
			panel.offset_bottom = float(full["bottom"])
		_doc_fitted = true
		return
	if table_floor >= 0.0:
		per_court_frame.custom_minimum_size.y = table_floor
	elif held:
		per_court_frame.custom_minimum_size.y = floor_auth
	var regions := _document_regions()
	for i in regions.size():
		if regions[i] and regions[i].visible:
			regions[i].size_flags_stretch_ratio = maxf(float(shares[i]), 1.0)
	panel.offset_top = -need_panel / 2.0
	panel.offset_bottom = need_panel / 2.0
	_doc_fitted = true


func _render_per_court_table():
	# GT-Slice-3 / UX-5: (re)paint the scrollable table from current_data.
	# Client-side expansion toggles re-enter here without a round trip; backend
	# mutations re-mount the whole popup instead. The preamble (G4F-3) lives in
	# the head label, so toggles never repaint it.
	# Session UI-3 (November 12, 2026): the body is ONE scroll — the S14d
	# first-open line, then one CARD PER COURT (its words, its real buttons),
	# the table's closing line, the coverage row and Talleyrand's footer. Built
	# in code, whole, each time; the reader's place in the scroll is kept.
	if per_court_body == null:
		return
	var keep_scroll: int = per_court_scroll.scroll_vertical
	for child in per_court_body.get_children():
		# out of the layout NOW — a queue_free'd node still stands in it until
		# the frame ends, and the fit measures this frame
		per_court_body.remove_child(child)
		child.queue_free()
	_court_flows = {}
	_coverage_flow = null
	var data: Dictionary = current_data
	var compact: bool = Utils.compact_view()
	var per_court = data.get("per_court_acceptance", [])
	var has_courts: bool = per_court is Array and (per_court as Array).size() > 0
	# the head of the body: the first-open line (seen with the first court's
	# "Demand more" at Interface Scale 2.0), then the section's own title —
	# the short window keeps the line and spends the title's height on a court
	# Row PW (plain words): THIS DEAL leads the body — what you get, give and
	# keep, what an ally hands back, who stays at war — before any court's row.
	# (The compact view — a window under 600 logical px — keeps EA-E6's rule:
	# every court's row and its three buttons above the fold; THIS DEAL follows
	# the rows there, one scroll down.)
	var deal_bb: String = _pw_this_deal_bbcode(data)
	var deal_label: RichTextLabel = null
	if deal_bb != "":
		deal_label = _body_label(12.0, 8.0, 0.0, 8.0, _on_deal_meta_clicked)
		deal_label.name = "ThisDeal"
		deal_label.text = Utils.humanize_nation_keys_in_text(deal_bb)
		if not (compact and has_courts):
			per_court_body.add_child(deal_label)
	var lead: String = _settlement_first_open
	if has_courts and not compact:
		var table_head: String = _build_settlement_per_court_block(data, PART_LEAD)
		# Session UI-3 (the interim reading, F16): a breath between the
		# first-open line and the section's title — the title read as the
		# line's last words.
		if lead != "" and table_head.strip_edges() != "":
			lead += "\n"
		lead += table_head
	if lead.strip_edges() != "":
		var lead_label := _body_label(0.0, 0.0)
		lead_label.name = "PerCourtLead"
		lead_label.text = Utils.humanize_nation_keys_in_text(lead.rstrip("\n"))
		per_court_body.add_child(lead_label)
	if has_courts:
		# Session UI-4 (November 12, 2026): every court is ONE uniform status row
		# (flag + name as the toggle, the score on a meter, a status tag, the
		# blocker, the three buttons); the readers wanted "a compact table with one
		# status line per court". A court's words (band, the envoy, the demand lines)
		# open under ITS row when its name is clicked; the court in focus
		# (`focused_court`, REFRONT-9's) opens by itself, the rest stay shut. On the
		# page every court's words stand, as ever.
		var court_index := -1
		for row in per_court:
			court_index += 1
			if not (row is Dictionary):
				continue
			per_court_body.add_child(_court_card(row, court_index, compact))
		if deal_label != null and compact:
			per_court_body.add_child(deal_label)   # row PW: under the rows in the compact view
		# the table's closing line (carries / does not carry) and the next step
		var tail: String = _build_settlement_per_court_block(data, PART_TAIL).rstrip("\n")
		if tail.strip_edges() != "":
			var tail_label := _body_label(0.0, 0.0)
			tail_label.name = "PerCourtTail"
			tail_label.text = Utils.humanize_nation_keys_in_text(tail)
			per_court_body.add_child(tail_label)
		# Session UI-6 (F16): "The peace" - a card above the counsel (Folded)
		if _figures_first(data):
			var peace: String = _build_peace_bbcode(data)
			if peace.strip_edges() != "":
				per_court_body.add_child(_peace_card(peace))
		# F16: the narration and the advice, under the table, folded
		var counsel: String = _build_settlement_counsel_below(data).rstrip("\n")
		if counsel.strip_edges() != "":
			var counsel_label := _body_label(0.0, 0.0, 0.0, 0.0, _on_footer_meta_clicked)
			counsel_label.name = "PerCourtCounsel"
			counsel_label.text = Utils.humanize_nation_keys_in_text(counsel)
			per_court_body.add_child(counsel_label)
	# the coverage suggestions' row (filled by `_add_settlement_tier2_buttons`)
	var coverage_host := MarginContainer.new()
	coverage_host.name = "CoverageHost"
	coverage_host.mouse_filter = Control.MOUSE_FILTER_PASS
	coverage_host.add_theme_constant_override("margin_left", 12)
	coverage_host.add_theme_constant_override("margin_right", 8)
	coverage_host.visible = false
	_coverage_flow = HFlowContainer.new()
	_coverage_flow.name = "CoverageRow"
	_coverage_flow.add_theme_constant_override("h_separation", 8)
	_coverage_flow.add_theme_constant_override("v_separation", 6)
	_coverage_flow.set_meta("host", coverage_host)
	coverage_host.add_child(_coverage_flow)
	per_court_body.add_child(coverage_host)
	# Talleyrand's footer: his reading (a note, folded to its first sentence),
	# what the treaty titles, the allies, the warnings
	var footer_label := _body_label(12.0, 8.0, 0.0, 0.0, _on_footer_meta_clicked)
	footer_label.name = "PerCourtFooter"
	footer_label.text = Utils.humanize_nation_keys_in_text(_build_settlement_footer(data))
	if footer_label.text.strip_edges() == "":
		footer_label.queue_free()
	else:
		per_court_body.add_child(footer_label)
	_add_settlement_tier2_buttons(data)
	call_deferred("_update_body_cue")
	Utils.restore_scroll(per_court_scroll, keep_scroll)


func _body_label(left: float = 12.0, right: float = 8.0, top: float = 0.0, bottom: float = 0.0, handler: Callable = Callable()) -> RichTextLabel:
	"""Session UI-3: one of the body's reading labels — fit to its words, never
	scrolling on its own (the body scrolls), links routed to the table's handler.
	A fit_content label's default STOP would eat the wheel (PC15-18), hence PASS."""
	var label := RichTextLabel.new()
	label.bbcode_enabled = true
	label.fit_content = true
	label.scroll_active = false
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.mouse_filter = Control.MOUSE_FILTER_PASS
	var box := StyleBoxEmpty.new()
	box.content_margin_left = left
	box.content_margin_right = right
	box.content_margin_top = top
	box.content_margin_bottom = bottom
	label.add_theme_stylebox_override("normal", box)
	if handler.is_valid():
		label.meta_clicked.connect(handler)
	else:
		label.meta_clicked.connect(_on_per_court_meta_clicked)
	return label


func _court_total(row: Dictionary):
	"""A court's score as the table draws it: null where its own offer is on
	the table (DDB-5 — 'Their own terms', no /50 beside 'This peace carries')."""
	if _safe_str(row.get("band")) == "consented":
		return null
	return row.get("total", null)


func _slug(key: String) -> String:
	"""A note id's court part: the nation key in `[A-Za-z0-9._-]` only."""
	var out := ""
	for i in key.length():
		var ch: String = key[i]
		out += ch if (ch.unicode_at(0) < 128 and (ch.is_valid_identifier() or ch == "." or ch == "-" or ch.is_valid_int())) else "_"
	return out


func _court_card(row: Dictionary, court_index: int, compact: bool) -> Control:
	"""Session UI-4: ONE court as ONE uniform status row inside a card — flag and
	name (the toggle: "Austria ▸" / "Austria ▾"), the score on a meter with its
	"33 / 50", a status tag (Holding out / Carries / Consents), the blocker, then
	its real buttons (Demand more / Ease / Drop, added by
	`_add_settlement_tier2_buttons`). The pieces have fixed widths so the courts
	stand in columns; a narrow window wraps the buttons to a second line under the
	status, never off the panel. The court's words (the chunk
	`_build_settlement_per_court_block` writes for it) stand under the row when it
	is open (`_court_is_open`)."""
	var nation: String = str(row.get("nation", "?"))
	var total = _court_total(row)
	var tone_hex: String = _court_tone_hex(total, row)
	var tone: Color = Color.from_string(tone_hex, Color(0.85, 0.75, 0.55))
	var card := PanelContainer.new()
	card.name = "CourtCard%d" % court_index
	card.mouse_filter = Control.MOUSE_FILTER_PASS
	var well := StyleBoxFlat.new()
	well.bg_color = Color(0, 0, 0, 0.22)
	well.border_color = Color(tone.r, tone.g, tone.b, 0.32)
	well.set_border_width_all(1)
	well.content_margin_left = 1.0
	well.content_margin_right = 1.0
	well.content_margin_top = 1.0
	well.content_margin_bottom = 1.0
	card.add_theme_stylebox_override("panel", well)
	var across := HBoxContainer.new()
	across.add_theme_constant_override("separation", 0)
	across.mouse_filter = Control.MOUSE_FILTER_PASS
	card.add_child(across)
	var spine := ColorRect.new()
	spine.name = "Spine"
	spine.color = Color(tone.r, tone.g, tone.b, 0.85)
	spine.custom_minimum_size = Vector2(3, 0)
	spine.mouse_filter = Control.MOUSE_FILTER_IGNORE
	across.add_child(spine)
	var inner := VBoxContainer.new()
	inner.add_theme_constant_override("separation", 2)
	inner.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	inner.mouse_filter = Control.MOUSE_FILTER_PASS
	across.add_child(inner)
	# the court's own words — its BBCode chunk exactly as the block builds it
	var per_court_table := _body_label(10.0, 8.0, 6.0, 4.0)
	per_court_table.name = "CourtWords"
	var chunk: String = _build_settlement_per_court_block(current_data, court_index)
	chunk = chunk.replace(Utils.CARD_CLOSE, "").rstrip("\n")
	per_court_table.text = Utils.humanize_nation_keys_in_text(chunk)
	var buttons := HFlowContainer.new()
	buttons.name = "CourtLine"
	buttons.add_theme_constant_override("h_separation", 6 if compact else 8)
	buttons.add_theme_constant_override("v_separation", 4)
	buttons.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	buttons.mouse_filter = Control.MOUSE_FILTER_PASS
	var row_h: float = COMPACT_ROW_HEIGHT
	var is_open: bool = _court_is_open(nation)
	var flag_path: String = Utils.nation_flag_path(nation)
	if flag_path != "":
		var flag_tex: Texture2D = load(flag_path)
		if flag_tex != null:
			var flag := TextureRect.new()
			flag.texture = flag_tex
			flag.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			flag.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			flag.custom_minimum_size = Vector2(26, row_h)
			flag.mouse_filter = Control.MOUSE_FILTER_PASS
			buttons.add_child(flag)
	var name_button := Button.new()
	name_button.name = "CourtName"
	name_button.flat = true
	name_button.text = "%s %s" % [Utils.display_nation_name(nation), "▾" if is_open else "▸"]
	name_button.alignment = HORIZONTAL_ALIGNMENT_LEFT
	name_button.theme_type_variation = &"CaptionButton"
	name_button.custom_minimum_size = Vector2(COURT_NAME_WIDTH, row_h)
	name_button.mouse_filter = Control.MOUSE_FILTER_PASS
	name_button.add_theme_color_override("font_color", Color(COLOR_GOLD))
	name_button.tooltip_text = "Open or close %s's terms." % Utils.display_nation_name(nation)
	name_button.pressed.connect(_on_court_line_toggled.bind(nation))
	buttons.add_child(name_button)
	# the meter and its figure: score against the bar (no meter where the court's
	# own offer is on the table — a spacer holds the column)
	var threshold: int = int(row.get("threshold", 50))
	var meter_w: float = COURT_METER_WIDTH_COMPACT if compact else COURT_METER_WIDTH
	var meter_host := Control.new()
	meter_host.name = "CourtMeter"
	meter_host.custom_minimum_size = Vector2(meter_w, row_h)
	meter_host.mouse_filter = Control.MOUSE_FILTER_PASS
	if total != null:
		_court_meter_nodes(meter_host, int(total), threshold, tone, meter_w, row_h)
	buttons.add_child(meter_host)
	var score := Label.new()
	score.name = "CourtScore"
	score.text = ("%d / %d" % [int(total), threshold]) if total != null else ""
	score.theme_type_variation = &"Caption"
	score.custom_minimum_size = Vector2(COURT_SCORE_WIDTH, row_h)
	score.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	score.add_theme_color_override("font_color", Color.from_string(_court_text_hex(total, row), Color.WHITE))
	buttons.add_child(score)
	# the status tag
	var tag := PanelContainer.new()
	tag.name = "CourtStatus"
	tag.custom_minimum_size = Vector2(0.0 if compact else COURT_STATUS_WIDTH, 0)
	tag.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	tag.mouse_filter = Control.MOUSE_FILTER_PASS
	var tag_box := StyleBoxFlat.new()
	tag_box.bg_color = Color(tone.r, tone.g, tone.b, 0.28)
	tag_box.border_color = Color(tone.r, tone.g, tone.b, 0.8)
	tag_box.set_border_width_all(1)
	tag_box.set_corner_radius_all(3)
	tag_box.content_margin_left = 6.0
	tag_box.content_margin_right = 6.0
	tag_box.content_margin_top = 2.0
	tag_box.content_margin_bottom = 2.0
	tag.add_theme_stylebox_override("panel", tag_box)
	var tag_label := Label.new()
	tag_label.text = _court_status_short(total, row) if compact else _court_status_text(total, row)
	tag.tooltip_text = _court_status_text(total, row)
	tag_label.theme_type_variation = &"Caption"
	tag_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	tag_label.mouse_filter = Control.MOUSE_FILTER_PASS
	tag_label.add_theme_color_override("font_color", Color.from_string(_court_text_hex(total, row), Color.WHITE))
	tag.add_child(tag_label)
	buttons.add_child(tag)
	# the blocker (a wide window; the short one keeps it in the court's words)
	var blocker_words: String = _safe_str(row.get("top_blocker_display"))
	if not compact:
		var blocker := Label.new()
		blocker.name = "CourtBlocker"
		blocker.text = ("Blocker: " + blocker_words) if blocker_words != "" else ""
		# Row PW (plain words): the reason said so the player can act on it
		# ("Why: you ask for more than you have won") — the backend's
		# `top_blocker_plain`; the scorer's column name is the hover.
		var plain_why: String = _safe_str(row.get("top_blocker_plain"))
		if plain_why != "" and blocker_words != "":
			blocker.text = "Why: " + plain_why
		blocker.tooltip_text = blocker.text + ((" (" + blocker_words + ")") if plain_why != "" and blocker_words != "" else "")
		blocker.theme_type_variation = &"Caption"
		blocker.custom_minimum_size = Vector2(COURT_BLOCKER_WIDTH, row_h)
		# Row PW: ...and whatever more the line has to spare (the reason is
		# never cut where there is room for it beside the three buttons).
		blocker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		blocker.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		blocker.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		blocker.mouse_filter = Control.MOUSE_FILTER_PASS
		blocker.add_theme_color_override("font_color", Color("#e0a040"))
		buttons.add_child(blocker)
	inner.add_child(buttons)
	_court_flows[court_index] = buttons
	if is_open:
		inner.add_child(per_court_table)
	else:
		per_court_table.queue_free()
	return card


func _court_is_open(nation: String) -> bool:
	"""Session UI-4: whether a court's words stand under its row — always On the
	page; folded, as the player last toggled it, else the court in focus
	(`focused_court`) is open and the rest shut."""
	if not Utils.explanations_folded():
		return true
	if _court_open.has(nation):
		return bool(_court_open[nation])
	# the compact view's rows stand alone (UI-3's rule: each court one line with
	# its three buttons, every one above the fold — EA-E6); a court's words open
	# on its name there, never by themselves
	if Utils.compact_view():
		return false
	return nation == _safe_str(current_data.get("focused_court"))


func _court_status_text(total, row: Dictionary) -> String:
	"""The status tag's words: Consents (its own offer is on the table), Carries
	(its score reaches the bar), else the band as the backend names it (Holding out)."""
	# Row PW (plain words): what the court will DO — "Will sign" / "Will not
	# sign" — where the table said "Consents" / "Carries" / "Holding out".
	if bool(row.get("consents", false)) or _safe_str(row.get("band")) == "consented":
		return "Will sign"
	if _court_standing(total, row) == 2:
		return "Will sign"
	var plain: String = _safe_str(row.get("band_plain"))
	if plain != "":
		return plain.substr(0, 1).to_upper() + plain.substr(1)
	var band: String = _safe_str(row.get("band_display"))
	return band if band != "" else _safe_str(row.get("band"))


func _court_status_short(total, row: Dictionary) -> String:
	"""Row PW: the compact row's tag in ONE word — the row must hold the court's
	three buttons on its one line (EA-E6); the full words are the tag's hover."""
	var full: String = _court_status_text(total, row)
	if full.begins_with("Will sign"):
		return "Signs"
	if full.begins_with("Will not sign yet"):
		return "Not yet"
	if full.begins_with("Will not sign"):
		return "Refuses"
	if full.begins_with("Cannot sign"):
		return "Cannot"
	# (the review, PW-R24) any other status: its first two words — the compact
	# row has no room for a sentence, and the full words are the tag's hover
	var words: PackedStringArray = full.split(" ", false)
	return " ".join(words.slice(0, 2)) if words.size() > 2 else full


func _court_meter_nodes(host: Control, total: int, threshold: int, tone: Color, w: float, h: float) -> void:
	"""The row's meter: a track, the fill in the court's tone, and the bar's mark
	in gilt — the scale runs a fifth past the bar, as `_score_meter`'s does."""
	var bar_h: float = 10.0
	var y: float = floorf((h - bar_h) / 2.0)
	var scale: float = maxf(maxf(float(threshold) * 1.2, float(total)), 1.0)
	var track := ColorRect.new()
	track.color = Color.html(Utils.METER_TRACK)
	track.position = Vector2(0, y)
	track.size = Vector2(w, bar_h)
	track.mouse_filter = Control.MOUSE_FILTER_IGNORE
	host.add_child(track)
	var fill := ColorRect.new()
	fill.color = tone
	fill.position = Vector2(0, y)
	fill.size = Vector2(w * clampf(float(total), 0.0, scale) / scale, bar_h)
	fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	host.add_child(fill)
	var mark := ColorRect.new()
	mark.color = Color.from_string("#" + Utils.COLOR_GOLD, Color(0.8, 0.7, 0.3))
	mark.position = Vector2(clampf(floorf(w * float(threshold) / scale), 0.0, w - 2.0), y - 2.0)
	mark.size = Vector2(2, bar_h + 4.0)
	mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	host.add_child(mark)


func _court_score_text(row: Dictionary, total) -> String:
	"""The short window's score: '44/50', or the band where the court has none."""
	if total != null:
		return "%d/%d" % [int(total), int(row.get("threshold", 50))]
	var band: String = _safe_str(row.get("band_display"))
	return band if band != "" else _safe_str(row.get("band"))


func _on_court_line_toggled(nation: String) -> void:
	# the name's click opens or shuts the court's words (folded only; the page keeps them open)
	_court_open[nation] = not _court_is_open(nation)
	_render_per_court_table()
	_refit_settlement_document()


# ── the head, in the short window ───────────────────────────────────────────
# Session UI-3 (November 12, 2026): at Interface Scale 2.0 (logical height
# under Utils.COMPACT_BELOW) the head can stand ONE heading tall — the table's
# court lines need the room. The heading keeps its line and a "▸ more"; the
# lines under it (the covered courts, the verdict, the treasury, the narration,
# the advisory) open in place. The one-shot beats — the answer to the click
# just made (S14G-12) — always stand. Not the Explanations switch: this is a
# layout necessity of the short window, so it holds with the lead-ins on the
# page too.

func _fold_head_for_compact(full: String, data: Dictionary) -> String:
	# Session UI-3 (the lead's pass): On the page every word stands, the short
	# window too — the head scrolls with the panel rather than fold.
	if not Utils.compact_view() or not Utils.explanations_folded():
		return full
	var lines: PackedStringArray = full.split("\n")
	var heading_at: int = -1
	for i in lines.size():
		if lines[i].find(Utils.TITLE_FONT) >= 0:
			heading_at = i
			break
	if heading_at < 0 or heading_at >= lines.size() - 1:
		return full
	var rest: String = "\n".join(lines.slice(heading_at + 1)).strip_edges(true, false)
	if rest.strip_edges() == "":
		return full
	var before: String = "\n".join(lines.slice(0, heading_at))
	if before != "":
		before += "\n"
	var link_words: String = Utils.NOTE_LESS if Utils.note_is_open(PARTS_NOTE_HEAD) else Utils.NOTE_MORE
	var link: String = " [url=" + Utils.NOTE_META + PARTS_NOTE_HEAD + "][color=#" + Utils.COLOR_GOLD + "]" + link_words + "[/color][/url]"
	if Utils.note_is_open(PARTS_NOTE_HEAD):
		return before + lines[heading_at] + link + "\n" + rest
	return before + lines[heading_at] + link + "\n" + Utils.humanize_nation_keys_in_text(_settlement_voice_beats_bbcode(data))


func _rerender_settlement_head() -> void:
	"""The head again from the cached data (a note opened or shut, the
	Explanations switch moved) — never a network re-fetch."""
	if str(current_data.get("type", "")) != "settlement_confirm":
		return
	var content: String = Utils.humanize_nation_keys_in_text(_build_settlement_content(current_data))
	content += Utils.humanize_nation_keys_in_text(_build_settlement_table_preamble(current_data))
	content_label.text = _fold_head_for_compact(content, current_data)


func _on_head_meta_clicked(meta) -> void:
	var meta_str := str(meta)
	# Row PW: the land question's two buttons (`_pw_dial_change_bbcode`).
	if meta_str.begins_with("landoffer:") or meta_str.begins_with("landkeep:"):
		_pw_land_answer(meta_str)
		return
	if not Utils.is_note_meta(meta):
		return
	Utils.toggle_note(meta)
	_rerender_settlement_head()
	_refit_settlement_document()


# === Row PW "Plain Words" (November 18, 2026 — the first playtest) ===========
# "hasrher and more genrous sometime s do nothing" and — on the player's own
# record — three presses of More generous that ended by giving Bohemia to
# Russia. The answer to every press of the dial is now ONE plain line at the
# head of the table (what changed, or that nothing did and why), and where the
# gold ran out the land that COULD be offered is a question with two buttons:
# the backend's `land_offers` rows. Nothing is ceded unless the named button
# is pressed (it sends the guided table's own add verb for that clause).

func _pw_dial_next(action: String, scope: String) -> Dictionary:
	"""Row PW (PW-X13): what the NEXT press of this dial would do — the
	backend's `dial_next` row ("<scope>:<direction>": {face, line, changes,
	dead, why, asks_land, refused}), read fresh from the terms that stand; {}
	for any other button or a table that carries none."""
	var direction := ""
	if action == "settlement_dial_harsher":
		direction = "harsher"
	elif action == "settlement_dial_generous":
		direction = "generous"
	else:
		return {}
	var next_map = current_data.get("dial_next", {})
	if not (next_map is Dictionary):
		return {}
	var row = (next_map as Dictionary).get((scope if scope != "" else "table") + ":" + direction, {})
	return row if row is Dictionary else {}


func _pw_dial_dead_reason(action: String, scope: String) -> String:
	"""Row PW: why this dial button can change nothing right now ("" when it
	can) — the backend's `dial_dead` map ("<scope>:<direction>": why), written
	by the press that found it so and gone once the terms change."""
	var dead = current_data.get("dial_dead", {})
	if not (dead is Dictionary) or (dead as Dictionary).is_empty():
		return ""
	var direction := ""
	if action == "settlement_dial_harsher":
		direction = "harsher"
	elif action == "settlement_dial_generous":
		direction = "generous"
	else:
		return ""
	return str((dead as Dictionary).get((scope if scope != "" else "table") + ":" + direction, ""))


func _pw_dial_change_bbcode(data: Dictionary) -> String:
	var out := ""
	var change = data.get("dial_change", {})
	if change is Dictionary and str(change.get("line", "")) != "":
		var ink: String = Utils.COLOR_SUCCESS if bool(change.get("changed", false)) else Utils.COLOR_WARNING
		out += "[color=#" + ink + "][b]" + str(change.get("line", "")) + "[/b][/color]\n"
	var offers = data.get("land_offers", [])
	if offers is Array:
		for i in range(offers.size()):
			var row = offers[i]
			if not (row is Dictionary) or bool(row.get("kept", false)):
				continue
			out += "[color=#" + Utils.COLOR_WARNING + "]" + str(row.get("line", "")) + "[/color]\n"
			out += "  " + Utils.bb_button_chip("landoffer:" + str(i), str(row.get("label", "Offer it")),
					Utils.COLOR_GOLD, "4a2f12") \
				+ "    " + Utils.bb_button_chip("landkeep:" + str(i), str(row.get("keep_label", "No — keep it")),
					Utils.COLOR_TEXT, Utils.COLOR_CHIP_BG) + "\n"
	# PW-X12 (the table stands still): the change line's ROW stands from the
	# first open of the player's own table — the first press wrote the line in
	# and pushed the courts' rows down by it (measured: the list 430 -> 405).
	# (The short window keeps every row for a court: EA-E6.)
	if out == "" and str(data.get("dialogue_mode", "REVIEW")) == "PROPOSE" and not Utils.compact_view():
		out = "[color=%s]%s[/color]\n" % [COLOR_DIMMED, CHANGE_LINE_HINT]
	return out


func _pw_join(names: Array) -> String:
	var words := PackedStringArray()
	for n in names:
		words.append(str(n))
	if words.size() <= 1:
		return "".join(words)
	return ", ".join(words.slice(0, words.size() - 1)) + " and " + words[words.size() - 1]


func _pw_this_deal_bbcode(data: Dictionary) -> String:
	"""Row PW: THIS DEAL, in plain words — the backend's `plain_deal`
	(`settlement_staging.settlement_plain_deal`: the package's own terms and
	the ratifier's own forecast). "" when the payload carries none."""
	var deal = data.get("plain_deal", {})
	if not (deal is Dictionary) or (deal as Dictionary).is_empty():
		return ""
	var d: Dictionary = deal
	var good := Utils.COLOR_SUCCESS
	var bad := Utils.COLOR_ERROR
	var out := "[font=" + Utils.TITLE_FONT + "][color=#" + Utils.COLOR_GOLD + "]THIS DEAL[/color][/font]\n"
	var gets: Array = d.get("get", [])
	var gives: Array = d.get("give", [])
	out += "[b]You get:[/b] " + ("[color=#" + good + "]" + " · ".join(PackedStringArray(gets)) + "[/color]"
		if not gets.is_empty() else "[color=#" + Utils.COLOR_INFO + "]nothing[/color]") + "\n"
	out += "[b]You give:[/b] " + ("[color=#" + bad + "]" + " · ".join(PackedStringArray(gives)) + "[/color]"
		if not gives.is_empty() else "[color=#" + Utils.COLOR_INFO + "]nothing[/color]") + "\n"
	# (The review, PW-R8: an ally's gains and payments are the ally's — said
	# under their own heads, never as "You get" / "You give".)
	var allies_get: Array = d.get("allies_get", [])
	if not allies_get.is_empty():
		out += "[b]Your allies get:[/b] " + " · ".join(PackedStringArray(allies_get)) + "\n"
	var allies_give: Array = d.get("allies_give", [])
	if not allies_give.is_empty():
		out += "[b]Your allies give:[/b] [color=#" + Utils.COLOR_WARNING + "]" + " · ".join(PackedStringArray(allies_give)) + "[/color]\n"
	var keep: Array = d.get("keep", [])
	if not keep.is_empty():
		out += "[b]You keep:[/b] [color=#" + good + "]" + _pw_join(keep) + "[/color] — taken in this war, yours by the peace\n"
	# (PW-R9: what our side holds and the treaty sends home to one of our own)
	for home_row in d.get("goes_home", []):
		if home_row is Dictionary and not (home_row.get("regions", []) as Array).is_empty():
			if bool(home_row.get("yours", false)):
				out += "[b]Comes back to you:[/b] [color=#" + good + "]" + _pw_join(home_row.get("regions", [])) + "[/color] — your own land, retaken by an ally\n"
			else:
				out += "[b]Goes home to " + str(home_row.get("to_display", "an ally")) + ":[/b] " \
					+ _pw_join(home_row.get("regions", [])) + " — its own land, retaken in this war\n"
	var they_keep: Array = d.get("they_keep", [])
	if not they_keep.is_empty():
		out += "[b]They keep:[/b] [color=#" + bad + "]" + _pw_join(they_keep) + "[/color] — your side's land they hold now\n"
	for row in d.get("allies_keep", []):
		if row is Dictionary:
			out += "[b]" + str(row.get("ally_display", "An ally")) + " keeps:[/b] " + _pw_join(row.get("regions", [])) + "\n"
	var hand_rows: Array = d.get("allies_hand_back", [])
	for i in range(hand_rows.size()):
		var row = hand_rows[i]
		if not (row is Dictionary):
			continue
		var regions: Array = row.get("regions", [])
		out += "[b]" + str(row.get("ally_display", "An ally")) + " hands back:[/b] [color=#" + Utils.COLOR_WARNING + "]" \
			+ _pw_join(regions) + " to " + str(row.get("to_display", "them")) + "[/color] — an ally only occupies a province; " \
			+ "the peace returns it unless this deal claims it"
		var claims: Array = row.get("claims", [])
		for c in range(claims.size()):
			var claim = claims[c]
			if claim is Dictionary:
				out += "  " + Utils.bb_button_chip("dealclaim:%d:%d" % [i, c], str(claim.get("label", "Take it")),
					Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG)
		out += "\n"
	var still: Array = d.get("still_at_war", [])
	if not still.is_empty():
		out += "[b]Still at war after this:[/b] [color=#" + Utils.COLOR_WARNING + "]" + _pw_join(still) + "[/color]\n"
	return out


func _on_deal_meta_clicked(meta) -> void:
	"""A "Take <province>" chip of THIS DEAL: the guided table's own demand for
	that province (the row's `claims`), sent as any row's add is."""
	var meta_str := str(meta)
	if not meta_str.begins_with("dealclaim:"):
		_on_per_court_meta_clicked(meta)
		return
	var deal = current_data.get("plain_deal", {})
	var rows = deal.get("allies_hand_back", []) if deal is Dictionary else []
	var row_i := int(meta_str.get_slice(":", 1))
	var claim_i := int(meta_str.get_slice(":", 2))
	if not (rows is Array) or row_i < 0 or row_i >= rows.size() or not (rows[row_i] is Dictionary):
		return
	var claims = (rows[row_i] as Dictionary).get("claims", [])
	if not (claims is Array) or claim_i < 0 or claim_i >= claims.size() or not (claims[claim_i] is Dictionary):
		return
	var claim: Dictionary = claims[claim_i]
	var params = claim.get("action_params", {})
	var payload: Dictionary = params.duplicate(true) if params is Dictionary else {}
	payload["war_id"] = str(claim.get("war_id", current_data.get("war_id", "")))
	payload["draft_key"] = str(claim.get("draft_key", current_data.get("draft_key", "")))
	_emit_settlement_action(str(claim.get("action", "settlement_demand_add")), payload)


func _pw_land_answer(meta_str: String) -> void:
	var offers = current_data.get("land_offers", [])
	var index := int(meta_str.get_slice(":", 1))
	if not (offers is Array) or index < 0 or index >= offers.size() or not (offers[index] is Dictionary):
		return
	var row: Dictionary = offers[index]
	if meta_str.begins_with("landkeep:"):
		# Declined: the question goes, the province stays his, nothing is sent.
		row["kept"] = true
		_rerender_settlement_head()
		_refit_settlement_document()
		return
	var params = row.get("action_params", {})
	var payload: Dictionary = params.duplicate(true) if params is Dictionary else {}
	payload["war_id"] = str(row.get("war_id", current_data.get("war_id", "")))
	payload["draft_key"] = str(row.get("draft_key", current_data.get("draft_key", "")))
	_emit_settlement_action(str(row.get("action", "settlement_demand_add")), payload)


func _on_explanations_changed() -> void:
	if not visible or str(current_data.get("type", "")) != "settlement_confirm":
		return
	_rerender_settlement_head()
	_sync_verdict_panel(true)
	_render_per_court_table()
	_refit_settlement_document()


func _scroll_resume_key() -> String:
	return "%s|%s" % [str(current_data.get("war_id", "")), str(current_data.get("draft_key", ""))]


func _remember_scroll() -> void:
	"""An action is leaving for the backend, which restages this same draft:
	note where the body's scroll stood (read by `show_dialogue`, then cleared)."""
	if per_court_scroll == null or str(current_data.get("type", "")) != "settlement_confirm":
		return
	_scroll_resume = {"key": _scroll_resume_key(), "value": per_court_scroll.scroll_vertical}


# ── the body's "more below" cue ─────────────────────────────────────────────
# Session UI-3: S14G-12's header cue stood over the LAST LINE of a scrolling
# label. The body's lies over the frame's foot — a soft fade band and the tag —
# as an overlay of the frame (a child of the ScrollContainer would be laid out
# as content), shown while the body has more below, gone at its end.

func _install_body_cue() -> void:
	if per_court_frame == null or _body_more_below != null:
		return
	var cue := Control.new()
	cue.name = "PerCourtMoreBelow"
	cue.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cue.visible = false
	per_court_frame.add_child(cue)
	# Session UI-3 (the lead's pass on the frames): the cue is a row of its
	# own under the scroll in the frame (a VBox: the scroll, the whole-line
	# pad, this strip), shown only while lines remain below
	# (`_update_body_cue`) — so the tag never lies over a line (the old fade
	# band and its dark chip did, at 1.0 and at 2.0).
	cue.custom_minimum_size = Vector2(0, BODY_CUE_STRIP)
	var tag := Label.new()
	tag.name = "Tag"
	tag.text = "▼ more below"
	tag.theme_type_variation = &"Caption"
	tag.add_theme_color_override("font_color", Color("#" + Utils.COLOR_INFO))
	tag.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	tag.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	tag.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cue.add_child(tag)
	tag.set_anchors_preset(Control.PRESET_FULL_RECT)
	tag.offset_right = -18.0
	_body_more_below = cue
	var bar: VScrollBar = per_court_scroll.get_v_scroll_bar()
	bar.value_changed.connect(func(_v): _update_body_cue())
	bar.changed.connect(_update_body_cue)
	per_court_scroll.resized.connect(_update_body_cue)


func _update_body_cue() -> void:
	# lines remain below the fold of the body. Session UI-3 (the lead's pass on
	# the frames): the cue never lies over a line — while there is more below,
	# its strip stands under the scroll in the frame's VBox (stable: the strip
	# taking its row keeps "more below" true, and at the very bottom it goes).
	if _body_more_below == null or per_court_scroll == null:
		return
	var bar: VScrollBar = per_court_scroll.get_v_scroll_bar()
	var more: bool = bar != null and per_court_frame.visible \
		and (bar.max_value - bar.page) > bar.value + 1.0
	# Row PW (the first playtest: "some screens bobble up and down"): on a full
	# view the strip's ROW is reserved while the table stands — its words come
	# and go, the scroll over it keeps its height. (The cue arrived some frames
	# after the window opened and shortened the scroll by its 18 px under the
	# reader's eye: measured in the real client.) The compact view keeps the
	# old rule — there every row is a court's (EA-E6).
	var tag: Control = _body_more_below.get_node_or_null("Tag") as Control
	if tag != null and per_court_frame.visible and not Utils.compact_view():
		if not _body_more_below.visible:
			_body_more_below.visible = true
		tag.visible = more
		return
	if tag != null:
		tag.visible = true
	if _body_more_below.visible != more:
		_body_more_below.visible = more


func _build_settlement_table_preamble(data: Dictionary) -> String:
	# Gate-4 G4F-3: the table preamble — treasury line, table narration,
	# targeted-posture advisory, and one-shot authoring voice beats — renders
	# in the HEADER above PerCourtScroll so the scroll viewport spends its
	# whole height on court rows (at 2 courts the second court and the Add
	# demand affordances sat below the fold and read as missing).
	_preamble_beat_paragraph = -1
	_header_beat_paragraphs = 0
	var per_court = data.get("per_court_acceptance", [])
	if not (per_court is Array) or per_court.size() == 0:
		return ""
	var dialogue_mode = str(data.get("dialogue_mode", "REVIEW"))
	var authoring_surface = (dialogue_mode == "PROPOSE")
	var bbcode = ""
	# G4F-7: the carry verdict LEADS the header — the one full-deal fact
	# (carries iff every court reaches the threshold), with per-court score
	# attribution. The per-court integers alone read as "high acceptance"
	# in the live smoke while both courts were holdouts.
	var overall_verdict = data.get("overall_acceptance", {})
	if overall_verdict is Dictionary:
		var verdict_line = _safe_str(overall_verdict.get("carry_verdict_display"))
		# Session UI-5 (F16): Folded, the heading IS the verdict; this repeat stands under "▸ counsel".
		if verdict_line != "" and not Utils.explanations_folded():
			# Session UI-2: a medal for a table that carries, the threat glyph
			# for one that does not — the verdict leads with its sign.
			var verdict_color = "#" + _ALERT_HEX
			var verdict_glyph = Utils.bb_glyph("threat", 18, _ALERT_HEX)
			if bool(overall_verdict.get("carries", false)):
				verdict_color = "#80c080"
				verdict_glyph = Utils.bb_glyph("medal", 18, "80c080")
			bbcode += "%s [b][color=%s]%s[/color][/b]\n" % [verdict_glyph, verdict_color, verdict_line]
	# S14G-12 (Pre-Deploy S14h part 1, October 26, 2026): THE BEATS STAND HERE,
	# directly under the verdict and ABOVE the treasury / narration / advisory
	# block. They were the LAST lines of this header — a scrolling label that
	# shows about nine lines at 5120x1440 — so the dial's ceiling note ("Gold
	# past 1,000 buys nothing more from Britain at this table, Sire.") and the
	# named diplomat's reaction were authored, shipped and never seen (sea #8:
	# frames 0266 / 0272 / 0278). Each beat is its own line; the next restage
	# drops them (GT-Slice-V).
	var beats_bbcode := _settlement_voice_beats_bbcode(data)
	if beats_bbcode != "":
		_preamble_beat_paragraph = bbcode.count("\n")
		_header_beat_paragraphs = beats_bbcode.count("\n")
		bbcode += beats_bbcode
	# Guided Terms §3.4 (GT-A1): the shared-treasury allocation line, one pool
	# across every court's France-paid gold. PROPOSE-only payload.
	var treasury = data.get("treasury_line", {})
	# Session UI-6: Folded, the treasury stands as the verdict panel's tiles.
	if authoring_surface and treasury is Dictionary and treasury.size() > 0 and not _figures_first(data):
		# (row PW, the review PW-R24: the tiles' own three figures — "committed
		# / reserve / remaining" was the suggestions' bookkeeping)
		bbcode += "[color=#d9c08c][b]Treasury[/b] %s gold: you offer %s; left if they sign %s[/color]\n" % [
			Utils.format_number(int(treasury.get("treasury", 0))),
			Utils.format_number(int(treasury.get("committed", 0))),
			Utils.format_number(maxi(int(treasury.get("treasury", 0)) - int(treasury.get("committed", 0)), 0)),
		]
	# Session UI-3 (November 12, 2026): the narration and the advisory open from
	# their first sentence (`settle.narration`, `settle.advisory`) — G4F-3's rule
	# holds: the court rows stand above the fold. On the page, byte for byte.
	# Session UI-5 (F16): Folded, both stand below the table behind "▸ counsel"
	# (`_build_settlement_counsel_below`); On the page they stand here, as ever.
	var counsel_below: bool = Utils.explanations_folded()
	var narration = _safe_str(data.get("multi_court_table_narration"))
	if narration != "" and not counsel_below:
		bbcode += "[i][color=#c0c0c8]%s[/color][/i]\n" % _fold_first_sentence("settle.narration", narration)
	# Re-front Slice 2 / OQ#1: Talleyrand's voice-only targeted-posture advice
	# (PF-1/DC-2 + OQ-6: carries the binding-constraint + budget-bound
	# recommendation voice when the treasury binds).
	var advisory = _safe_str(data.get("targeted_posture_advisory"))
	if advisory != "" and not counsel_below:
		bbcode += "[i][color=#c0b080]%s[/color][/i]\n" % _fold_first_sentence("settle.advisory", advisory, "\"", "\"")
	# The one-shot authoring voice beats (the DC-4 caution, the dial's notes,
	# the named diplomat's reaction) stand ABOVE — see the verdict's lines.
	return bbcode


func _settlement_voice_beats_bbcode(data: Dictionary) -> String:
	# GT-Slice-V: one-shot authoring voice beats from the last mutation — the
	# DC-4 concede-court caution (Talleyrand), the dial's notes (`dial_note`:
	# the credit ceiling, a protected line) and the affected court's
	# named-diplomat reaction. Dropped by the next restage. S14G-12: the
	# caution and the dial's notes are the answers to the click just made —
	# the warm gold of a caution, a line each; the diplomat's reaction keeps
	# its grey italic.
	var voice_beats = data.get("authoring_voice_beats", [])
	# Row PW: what the press changed — the plain line and the land question —
	# leads the beats (the period asides follow as colour).
	var bbcode := _pw_dial_change_bbcode(data)
	if not (voice_beats is Array):
		return bbcode
	for beat in voice_beats:
		if not (beat is Dictionary):
			continue
		var beat_line = _safe_str(beat.get("line"))
		if beat_line == "":
			continue
		if str(beat.get("kind", "")) in ["talleyrand_caution", "dial_note"]:
			bbcode += "[i][color=#e0c070]\"%s\"[/color][/i]\n" % beat_line
		else:
			bbcode += "[i][color=#c0c0c8]%s[/color][/i]\n" % beat_line
	return bbcode


# S14G-12 (Pre-Deploy S14h part 1, October 26, 2026): the header is a
# scrolling label (`scroll_active`, `fit_content = false`) — the settlement's
# head holds the heading, the covered courts, the verdict, the treasury, the
# table's narration and the advice, and a pane that shows about nine lines at
# 5120x1440 shows fewer wherever the window is smaller. Two things keep it from
# burying what the player must read. (1) The beats stand at the TOP of the
# preamble (`_build_settlement_table_preamble`). (2) A header taller than its
# pane says so — a "▼ more below" chip over the pane's bottom edge, shown while
# lines remain below the fold and gone once they are read — and a header too
# short to show the beats is scrolled TO them (`_reveal_header_beats`), the
# beats being the answer to the click just made. Chosen over a raised
# `custom_minimum_size` on ContentLabel, which is shared by every dialogue
# type and the document fit (`_fit_settlement_document`) and would take the
# height from the court table; the chip and the scroll change no layout.
var _header_more_below: Label = null
var _preamble_beat_paragraph: int = -1
var _header_beat_paragraph: int = -1
var _header_beat_paragraphs: int = 0


func _install_header_cue() -> void:
	if content_label == null or _header_more_below != null:
		return
	var cue := Label.new()
	cue.name = "HeaderMoreBelow"
	cue.text = "▼ more below"
	cue.theme_type_variation = &"Caption"
	cue.add_theme_color_override("font_color", Color("#" + Utils.COLOR_INFO))
	cue.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	cue.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var chip := StyleBoxFlat.new()
	chip.bg_color = Color(0.07, 0.07, 0.09, 0.92)
	chip.content_margin_left = 8.0
	chip.content_margin_right = 8.0
	chip.content_margin_top = 1.0
	chip.content_margin_bottom = 1.0
	cue.add_theme_stylebox_override("normal", chip)
	cue.visible = false
	content_label.add_child(cue)
	# the pane's bottom-right corner, left of its scrollbar
	cue.anchor_left = 1.0
	cue.anchor_right = 1.0
	cue.anchor_top = 1.0
	cue.anchor_bottom = 1.0
	cue.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	cue.grow_vertical = Control.GROW_DIRECTION_BEGIN
	cue.offset_left = -140.0
	cue.offset_right = -24.0
	cue.offset_top = -26.0
	cue.offset_bottom = -2.0
	_header_more_below = cue
	var bar: VScrollBar = content_label.get_v_scroll_bar()
	bar.value_changed.connect(func(_v): _update_header_cue())
	bar.changed.connect(_update_header_cue)
	content_label.resized.connect(_update_header_cue)


func _update_header_cue() -> void:
	# lines remain below the fold of the header pane
	if _header_more_below == null or content_label == null:
		return
	var bar: VScrollBar = content_label.get_v_scroll_bar()
	_header_more_below.visible = bar != null and (bar.max_value - bar.page) > bar.value + 1.0


func _reveal_header_beats() -> void:
	var paragraph: int = _header_beat_paragraph
	if paragraph < 0 or content_label == null:
		return
	# the frame the text is set a wrapping label has no width yet; the document
	# fit waits two frames and moves the header's height, so this waits three
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	if not is_instance_valid(content_label) or not visible or paragraph != _header_beat_paragraph:
		return
	var after: int = paragraph + _header_beat_paragraphs
	var beats_bottom: float = content_label.get_paragraph_offset(after) \
		if after < content_label.get_paragraph_count() else float(content_label.get_content_height())
	var bar: VScrollBar = content_label.get_v_scroll_bar()
	if bar != null and (bar.max_value - bar.page) > 1.0 and beats_bottom > bar.value + bar.page + 1.0:
		content_label.scroll_to_paragraph(paragraph)
	_update_header_cue()

func _court_standing(total, row: Dictionary) -> int:
	"""Session UI-2: where a court stands on the table — 2 carries (its score
	reaches the bar, or its own offer is on the table), 1 near (within ten),
	0 short (or structurally blocked, no score)."""
	if total == null:
		if _safe_str(row.get("band")) == "consented":
			return 2
		return 0 if _safe_str(row.get("top_blocker_display")) != "" else 1
	var threshold: int = int(row.get("threshold", 50))
	if int(total) >= threshold:
		return 2
	return 1 if int(total) >= threshold - 10 else 0


func _court_tone_hex(total, row: Dictionary) -> String:
	match _court_standing(total, row):
		2:
			return _TONE_CARRIES
		1:
			return _TONE_NEAR
	return _TONE_SHORT


func _court_text_hex(total, row: Dictionary) -> String:
	match _court_standing(total, row):
		2:
			return _TEXT_CARRIES
		1:
			return _TEXT_NEAR
	return _ALERT_HEX


func _score_meter(total: int, threshold: int, fill_hex: String) -> String:
	"""Session UI-2: a court's score on an exact meter whose scale runs a fifth
	past the bar, with the bar itself marked in gilt — a court at 44 of 50
	stands just short of the mark, one at 56 stands past it."""
	var scale: float = maxf(maxf(float(threshold) * 1.2, float(total)), 1.0)
	var w: int = SCORE_METER_WIDTH
	var h: int = SCORE_METER_HEIGHT
	var mark_x: int = clampi(int(round(float(w) * float(threshold) / scale)), 1, w - 2)
	var fill_w: int = int(round(float(w) * clampf(float(total), 0.0, scale) / scale))
	var left_fill: int = mini(fill_w, mark_x)
	var right_len: int = w - mark_x - 1
	var right_fill: int = clampi(fill_w - mark_x - 1, 0, right_len)
	var seg := func(width: int, hex: String) -> String:
		return "[img width=%d height=%d color=#%s]%s[/img]" % [width, h, hex, Utils.SWATCH] if width > 0 else ""
	var out := ""
	out += seg.call(left_fill, fill_hex)
	out += seg.call(mark_x - left_fill, Utils.METER_TRACK)
	out += seg.call(1, Utils.COLOR_GOLD)
	out += seg.call(right_fill, fill_hex)
	out += seg.call(right_len - right_fill, Utils.METER_TRACK)
	return out


func _quote_block(text: String, ink_hex: String) -> String:
	"""Session UI-2: a voice (the envoy's, Talleyrand's) as a quote block — a
	one-cell table with a gilt rim over a darker ground, the words in italic.
	A table is one paragraph of its page (`Utils.flatten_tables`)."""
	return "[table=1][cell expand=1 border=#" + Utils.COLOR_GOLD + "55 bg=#00000047 padding=12,5,12,5]" \
		+ "[i][color=#" + ink_hex + "]" + text + "[/color][/i][/cell][/table]\n"


func _build_settlement_per_court_block(data: Dictionary, part: int = PART_ALL) -> String:
	# Re-front Slice 1: render the per-court acceptance table (PROPOSE + REVIEW).
	# GT-Slice-3 (Guided Terms §3.1-§3.3): on the PROPOSE authoring surface each
	# row additionally renders its current demand lines (per-line Remove +
	# magnitude controls), the inline `Add demand` expansion fed by
	# `demand_suggestions[]`, the §3.4 treasury line, and the REFRONT-9 focused
	# component breakdown. REVIEW renders the same table frozen (UX-2 — no
	# links, no authoring affordances).
	# Session UI-3 (November 12, 2026): `part` — PART_ALL is the whole string,
	# as ever; the body builds its cards from the same text: PART_LEAD the
	# section's title alone, a court's index THAT court's card alone, PART_TAIL
	# the closing summary + carry hint alone.
	var per_court = data.get("per_court_acceptance", [])
	if not (per_court is Array) or per_court.size() == 0:
		return ""
	var dialogue_mode = str(data.get("dialogue_mode", "REVIEW"))
	var authoring_surface = (dialogue_mode == "PROPOSE")
	var bbcode = ""
	if part == PART_ALL or part == PART_LEAD:
		bbcode += Utils.bb_section("The table")
		# Row PW (the blind reading, three readers of three: "I don't know what
		# the number measures"): said once, where the rows begin.
		if authoring_surface:
			bbcode += "[color=%s]%s[/color]\n" % [COLOR_DIMMED, TABLE_NUMBER_CAPTION]
	if part == PART_LEAD:
		return bbcode
	var focused_court = _safe_str(data.get("focused_court"))
	var court_index = -1
	for row in per_court:
		if part == PART_TAIL:
			break
		court_index += 1
		if part >= 0 and court_index != part:
			continue
		if not (row is Dictionary):
			continue
		var nation = str(row.get("nation", "?"))
		var band_display = _safe_str(row.get("band_display"))
		if band_display == "":
			band_display = _safe_str(row.get("band"))
		var direction = _safe_str(row.get("direction_summary"))
		var total = row.get("total", null)
		var total_text = ""
		# DDB-5 (S13b): a court whose own offer is on the table reads "Their
		# own terms" without a /50 beside "This peace carries" (FA-3's row).
		if _safe_str(row.get("band")) == "consented":
			total = null
		if total != null:
			# G4F-7: threshold-honest framing — "44/50" makes the ratify bar
			# visible in the number itself instead of a bare integer.
			total_text = " (%d/%d)" % [int(total), int(row.get("threshold", 50))]
		var is_focused = (focused_court != "" and nation == focused_court)
		# REFRONT-9 (OQ-5/GT-A4): on PROPOSE the court name is the focus
		# trigger — clicking it round-trips presentation-only
		# `settlement_focus_court` and the focused row expands into the full
		# component breakdown below. Clicking again clears the focus.
		var nation_display = Utils.display_nation_name(nation)
		var name_cell = "[b]%s[/b]" % nation_display
		if authoring_surface:
			name_cell = "[url=focus:%d][b]%s[/b] %s[/url]" % [
				court_index, nation_display, "▾" if is_focused else "▸",
			]
		# Session UI-2: a court is a CARD — its flag and name, the band in the
		# colour of where it stands, then the score on its meter with the
		# threshold's mark, the blocker as a badge, the envoy's voice as a
		# quote block. The marks paint the card (`card_underlay.gd`); a blank
		# line between cards is the gap.
		var tone_hex := _court_tone_hex(total, row)
		var text_hex := _court_text_hex(total, row)
		bbcode += Utils.card_open(tone_hex)
		bbcode += Utils.bb_flag(nation, 16)
		bbcode += "%s - [color=#%s]%s%s[/color]" % [name_cell, text_hex, band_display, total_text]
		if direction != "":
			bbcode += " [color=#" + Utils.toned_hex("a0a0a8") + "]%s[/color]" % direction
		bbcode += "\n"
		if total != null:
			bbcode += "      " + _score_meter(int(total), int(row.get("threshold", 50)), tone_hex) \
				+ "  [opentype_features=tnum,lnum][b]%d[/b] / %d[/opentype_features]\n" % [
					int(total), int(row.get("threshold", 50))]
		var blocker = _safe_str(row.get("top_blocker_display"))
		if blocker != "":
			# S14E-6: a legitimacy MISMATCH names the clause on this court
			# that overreaches the field ("the demand for Beira on Portugal").
			var blocker_clause = _safe_str(row.get("top_blocker_clause"))
			if blocker_clause != "":
				blocker += " — " + blocker_clause
			bbcode += "      " + Utils.bb_badge("Blocker:", "8a6d2a") + " [color=#e0a040]%s[/color]\n" % blocker
		# Re-front Slice 2 / §11.2: the live band delta after a dial (presentation
		# only — it never feeds the scored result). Null on first paint (no
		# previous band) — _safe_str coalesces so it never prints "<null>".
		var delta = _safe_str(row.get("delta_display"))
		if delta != "":
			bbcode += "      [color=#80b0e0]%s[/color]\n" % delta
		var voice = _safe_str(row.get("voice_line"))
		if voice != "":
			# indented with the court's own lines (six spaces, as the voice line was):
			# the lines' reader names a line by the nearest LESS-indented paragraph
			# above it — the court's, not its envoy's words
			bbcode += "      " + _quote_block(voice, "d8cba8")
			# Rendered as real clickable buttons by _add_settlement_tier2_buttons
			# (self-labeled, e.g. "Ease Britain") -- intentionally NOT echoed inline.
			# The old blue "Ease X | Drop X" body text was inert (looked clickable,
			# did nothing) and duplicated the working buttons; Gate-4 smoke finding.
		if is_focused:
			bbcode += _build_focused_component_breakdown(row)
		if authoring_surface:
			bbcode += _build_court_authoring_lines(row, court_index)
		# the card ends on the line above; the blank paragraph is the gap
		bbcode += Utils.CARD_CLOSE + "\n"
	if part >= 0:
		return bbcode
	# FUN-2b (row FUN, "peace terms priced"): under the courts, in every view —
	# the rule of the prices once, then what this peace would do to Europe's
	# fear of France (the price before the click, as the order card says a
	# capture's; it stays on the Review and its Ratify).
	# (the review's lane 2: the legend speaks of "the figure shown", and the
	# figures are drawn only where the terms are written — PROPOSE)
	var land_legend = _safe_str(data.get("land_legend"))
	if land_legend != "" and land_legend != "null" and authoring_surface:
		bbcode += "[color=%s]%s[/color]\n" % [COLOR_DIMMED, land_legend.replace("[", "[lb]")]
	var fear_line = _safe_str(data.get("fear_line"))
	if fear_line != "" and fear_line != "null":
		bbcode += "[color=#e0a040]%s[/color]\n" % fear_line.replace("[", "[lb]")
	# Session UI-6 (F16): Folded, the court count and the how-to-carry line are
	# the verdict tile's hover and stand in the counsel note (`_verdict_words`).
	if _figures_first(data):
		return bbcode
	var overall = data.get("overall_acceptance", {})
	if overall is Dictionary:
		var summary = str(overall.get("summary_display", ""))
		if summary != "":
			var carries = bool(overall.get("carries", false))
			var color = "#60c060" if carries else "#e0a040"
			bbcode += "[b][color=%s]%s[/color][/b]\n" % [color, summary]
	# Re-front UX follow-up: when the package does not carry yet, the PROPOSE
	# surface spells out the next step (ease until every court accepts, THEN
	# Submit) so the player does not submit into a blocked, no-Ratify REVIEW.
	# Backend emits this ONLY on PROPOSE-while-not-carrying.
	var carry_hint = _safe_str(data.get("propose_carry_hint"))
	if carry_hint != "":
		# Session UI-3 (the interim reading, F16): the how-to after the court
		# count opens from its first sentence ("▸ more", `settle.carry`);
		# On the page, the line as it was.
		bbcode += "[color=#e0a040]▸ %s[/color]\n" % _fold_first_sentence("settle.carry", carry_hint)
	bbcode += "\n"
	return bbcode


func _build_focused_component_breakdown(row: Dictionary) -> String:
	# REFRONT-9 (re-front spec §14 row, re-owned by Guided Terms GT-A4): the
	# focused court's expanded row renders the FULL component table — all ten
	# acceptance components incl. concession_credit — from the row's
	# `component_breakdown` (already computed by the score pass; the focus
	# trigger stays presentation-only).
	var breakdown = row.get("component_breakdown", [])
	if not (breakdown is Array) or breakdown.size() == 0:
		return ""
	var nation = str(row.get("nation", "?"))
	var bbcode = "      [b]Why %s stands here[/b]\n" % Utils.display_nation_name(nation)
	for entry in breakdown:
		if not (entry is Dictionary):
			continue
		var value = int(entry.get("value", 0))
		var color = "#80c080" if value > 0 else ("#e08060" if value < 0 else "#" + Utils.toned_hex("a0a0a8"))
		bbcode += "        [color=%s]%s %s[/color]\n" % [
			color,
			_safe_str(entry.get("value_display")),
			_safe_str(entry.get("component_display")),
		]
	return bbcode


func _build_court_authoring_lines(row: Dictionary, court_index: int) -> String:
	# GT-Slice-3 (Guided Terms §3.1/§3.3): the per-court authoring block —
	# current demand/offer lines with per-line Remove + magnitude controls,
	# then the inline `Add demand` expansion. All affordances are [url] metas
	# resolved by _on_per_court_meta_clicked; direction is fixed per option
	# server-side, so no identity ever crosses this surface.
	var bbcode = ""
	var nation = str(row.get("nation", "?"))
	var current_demands = row.get("current_demands", [])
	if current_demands is Array:
		var line_index = -1
		for line in current_demands:
			line_index += 1
			if not (line is Dictionary):
				continue
			var tag = _safe_str(line.get("direction_tag"))
			var tag_color = "#e09040" if tag == "Demanded" else ("#80c0a0" if tag == "Conceded" else "#e0c070")
			var authored_suffix = ""
			if str(line.get("authored_by", "")) == "player":
				authored_suffix = " [color=#" + Utils.COLOR_INFO + "](yours)[/color]"
			# FUN-2b (row FUN, "peace terms priced"): a province says what it
			# costs this court ("costs her 14"), beside its line.
			var price_suffix = ""
			var line_price = _safe_str(line.get("price_display"))
			if line_price != "" and line_price != "null":
				price_suffix = " [color=#" + Utils.COLOR_INFO + "](%s)[/color]" % line_price
			bbcode += "      [color=%s]%s[/color] · %s%s%s" % [
				tag_color, tag, _safe_str(line.get("line_display")), price_suffix, authored_suffix,
			]
			var magnitude = line.get("magnitude", null)
			if magnitude is Dictionary:
				bbcode += "  [url=mag:%d:%d:amount:-][-][/url][url=mag:%d:%d:amount:+][+][/url]" % [
					court_index, line_index, court_index, line_index,
				]
				# S14G-12: a line that PAYS this court shows the bound its gold
				# counts to ("up to 1,000"; "a turn" on a stream) — the credit
				# ceiling the verb clamps to, not a limit found by pressing [+].
				if magnitude.has("amount_max"):
					bbcode += " [color=#" + Utils.toned_hex("a0a0a8") + "]up to %s%s[/color]" % [
						Utils.format_number(int(magnitude.get("amount_max", 0))),
						" a turn" if magnitude.has("turns") else "",
					]
				if magnitude.has("turns"):
					bbcode += " [color=#" + Utils.toned_hex("a0a0a8") + "]turns[/color][url=mag:%d:%d:turns:-][-][/url][url=mag:%d:%d:turns:+][+][/url]" % [
						court_index, line_index, court_index, line_index,
					]
			if line.get("remove_action") != null:
				bbcode += "  [url=rm:%d:%d][color=#e08060]Remove[/color][/url]" % [
					court_index, line_index,
				]
			bbcode += "\n"
	# FUN-2b: how many more provinces this court would give now — the price
	# of the next one said once, under the land already asked.
	var land_line = _safe_str(row.get("land_line"))
	if land_line != "" and land_line != "null":
		bbcode += "      [i][color=#" + Utils.COLOR_INFO + "]%s[/color][/i]\n" % land_line
	# The `Add demand` affordance (§3.1): disabled with the humanized reason
	# (clause cap / hard stop / frozen) when the row cannot author.
	if not bool(row.get("can_author", false)):
		var disabled_reason = _safe_str(row.get("authoring_disabled_reason_display"))
		if disabled_reason != "":
			# Session UI-2: the shut chip, its reason said after it.
			bbcode += "      " + Utils.bb_chip_disabled("+ Add demand") + " [color=#" + Utils.COLOR_INFO + "]— %s[/color]\n" % disabled_reason
		return bbcode
	var suggestions = row.get("demand_suggestions", [])
	if not (suggestions is Array) or suggestions.size() == 0:
		return bbcode
	if not bool(_add_demand_expanded.get(nation, false)):
		bbcode += "      " + Utils.bb_button_chip("addmenu:%d" % court_index, "+ Add demand", Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG) + "\n"
		return bbcode
	bbcode += "      " + Utils.bb_button_chip("addmenu:%d" % court_index, "− Add demand", Utils.COLOR_GOLD, Utils.COLOR_CHIP_BG) + "\n"
	# §3.3: the direction-led group leads and renders expanded; the trailing
	# group renders collapsed behind a toggle. The dead-band (lead_group
	# empty) keeps the §3.1 order with BOTH groups behind toggles.
	var lead_group = str(row.get("lead_group", ""))
	var groups: Array = []
	if lead_group == "offer":
		groups = [["offer", true], ["demand", false]]
	elif lead_group == "demand":
		groups = [["demand", true], ["offer", false]]
	else:
		groups = [["demand", false], ["offer", false]]
	for group_spec in groups:
		var group_name: String = group_spec[0]
		var pre_expanded: bool = group_spec[1]
		var entries: Array = []
		var sugg_index = -1
		for sugg in suggestions:
			sugg_index += 1
			if sugg is Dictionary and str(sugg.get("group", "")) == group_name:
				entries.append([sugg_index, sugg])
		if entries.size() == 0:
			continue
		var group_label = ("Demands of %s" % Utils.display_nation_name(nation)) if group_name == "demand" else ("Offers to %s" % Utils.display_nation_name(nation))
		var group_key = "%s|%s" % [nation, group_name]
		var expanded = pre_expanded or bool(_trailing_group_expanded.get(group_key, false))
		if not expanded:
			bbcode += "        [url=group:%d:%s][color=#a0a0c0]▸ %s (%d)[/color][/url]\n" % [
				court_index, group_name, group_label, entries.size(),
			]
			continue
		bbcode += "        [color=#a0a0c0]%s[/color]\n" % group_label
		for entry in entries:
			bbcode += _build_suggestion_lines(entry[1], court_index, int(entry[0]))
	return bbcode


func _build_suggestion_lines(sugg: Dictionary, court_index: int, sugg_index: int) -> String:
	# One Talleyrand-suggested, fully-formed option (§3.1): the act link, the
	# OQ-1 dropdown toggle when several candidates are valid, and the
	# GT-Slice-V in-character reason line.
	# NA-6c: honest availability (§11.6-1). A suggestion may now ship with
	# `available: false` — shown, with its gate terms, but structurally
	# un-clickable: the unavailable arm emits PLAIN TEXT, never a [url], so
	# it cannot become a dead button. Options without the key keep the old
	# always-live behaviour, so every pre-NA-6c suggestion is unchanged.
	# FUN-2b (row FUN, "peace terms priced"): a land row's price, said on the
	# row itself — offered or greyed ("costs her 24").
	var price_display = _safe_str(sugg.get("price_display"))
	var price_text = ""
	if price_display != "" and price_display != "null":
		price_text = " (%s)" % price_display
	if sugg.has("available") and not bool(sugg.get("available", true)):
		var gate = _safe_str(sugg.get("gate_terms"))
		var why = _safe_str(sugg.get("disabled_reason_display"))
		var line = "          [color=#%s]%s%s — unavailable" % [
			Utils.COLOR_INFO, _safe_str(sugg.get("label")), price_text,
		]
		if gate != "" and gate != "null":
			line += " (%s)" % gate
		line += "[/color]\n"
		if why != "" and why != "null":
			line += "            [i][color=#" + Utils.COLOR_INFO + "]— %s[/color][/i]\n" % why
		return line
	# G2 (the played campaign): a crown's row is never added by its NAME — that
	# click seated a regency without a word, and the king list hid behind a
	# small ▾. Where a king may be chosen the name opens the list, and "A
	# regency" is one of its picks.
	var king_pick: bool = _suggestion_asks_who_reigns(sugg)
	var bbcode = "          [url=sugg:%d:%d][color=#80b0e0]%s[/color][/url]" % [
		court_index, sugg_index, _safe_str(sugg.get("label")),
	]
	if king_pick:
		bbcode = "          [url=suggopts:%d:%d][color=#80b0e0]%s[/color][/url]" % [
			court_index, sugg_index, _safe_str(sugg.get("label")),
		]
	if price_text != "":
		bbcode += " [color=#%s]%s[/color]" % [Utils.COLOR_INFO, price_text.strip_edges()]
	# The Tilsit clause (Score Finish Step 7 slice 4): a row that states its
	# price where it can be clicked ("closes 10 → 11 of 26 ports · +10 alarm").
	var terms_display = _safe_str(sugg.get("terms_display"))
	if terms_display != "" and terms_display != "null":
		bbcode += " [color=#%s](%s)[/color]" % [Utils.COLOR_INFO, terms_display]
	var options: Array = []
	var option_labels: Array = []
	if sugg.get("region_options") is Array:
		options = sugg.get("region_options")
		# FUN-2b (the review's lane 2): each province in the ▾ says its own
		# price — the row's price is its first province's.
		if sugg.get("region_labels") is Array:
			option_labels = sugg.get("region_labels")
	elif sugg.get("vassal_options") is Array:
		options = sugg.get("vassal_options")
	elif sugg.get("king_options") is Array:
		# DY-6 (DYNAMISM_SPEC.md §6): a crown's throne — the picker's labels
		# ride beside the names (a marshal's glory and corps, a prince).
		options = sugg.get("king_options")
		if sugg.get("king_labels") is Array:
			option_labels = sugg.get("king_labels")
	# G2: what each pick costs, in words, under its name; and the footnote
	# (the risk a marshal king carries, who has not the laurels yet).
	var option_notes: Array = []
	if king_pick and sugg.get("king_notes") is Array:
		option_notes = sugg.get("king_notes")
	if options.size() > 1:
		bbcode += " [url=suggopts:%d:%d]▾[/url]" % [court_index, sugg_index]
	if bool(sugg.get("supports_continental_system", false)):
		bbcode += " [url=suggcs:%d:%d][color=#80b0e0][+ Continental System][/color][/url]" % [
			court_index, sugg_index,
		]
	bbcode += "\n"
	var reason = _safe_str(sugg.get("reason_display"))
	if reason != "":
		bbcode += "            [i][color=#" + Utils.COLOR_INFO + "]— %s[/color][/i]\n" % reason
	var options_key = "%d|%d" % [court_index, sugg_index]
	if options.size() > 1 and bool(_suggestion_options_expanded.get(options_key, false)):
		var opt_index = -1
		for opt in options:
			opt_index += 1
			var opt_text = Utils.display_nation_name(str(opt))
			if opt_index < option_labels.size():
				opt_text = str(option_labels[opt_index])
			bbcode += "            [url=suggpick:%d:%d:%d][color=#9ec0e0]%s[/color][/url]\n" % [
				court_index, sugg_index, opt_index, opt_text,
			]
			if opt_index < option_notes.size():
				var note = _safe_str(option_notes[opt_index])
				if note != "" and note != "null":
					bbcode += "              [i][color=#" + Utils.COLOR_INFO + "]%s[/color][/i]\n" % note
		if king_pick:
			var footnote = _safe_str(sugg.get("king_footnote"))
			if footnote != "" and footnote != "null":
				bbcode += "            [i][color=#" + Utils.COLOR_INFO + "]%s[/color][/i]\n" % footnote
	return bbcode


func _suggestion_asks_who_reigns(sugg: Dictionary) -> bool:
	# G2: a crown row with a king to choose (the first option is the regency).
	var kings = sugg.get("king_options")
	return kings is Array and (kings as Array).size() > 1


func _on_per_court_meta_clicked(meta):
	# GT-Slice-3: dispatch the per-court table's inline affordances. Encoding
	# is `op:court_index[:...]` with all names resolved from current_data at
	# click time (indices, never embedded identities). Client-only toggles
	# repaint the table; everything else round-trips through main.gd's
	# structured `action_params` path (send_dialogue_response_with_params).
	# Session UI-3: a folded note opens in place FIRST (its id is not a court's
	# index: `int("settle.talleyrand")` is 0 — it would read as court 0's), and
	# only the table's own ops reach the court lookup.
	if Utils.is_note_meta(meta):
		Utils.toggle_note(meta)
		_render_per_court_table()
		_refit_settlement_document()
		return
	var parts = str(meta).split(":")
	if parts.size() < 2 or not (parts[0] in _PER_COURT_OPS):
		return
	var op = parts[0]
	var row = _per_court_row(int(parts[1]))
	if row.is_empty():
		return
	var nation = str(row.get("nation", ""))
	match op:
		"focus":
			# REFRONT-9: presentation-only focus round trip; clicking the
			# focused court again clears the focus.
			var target = "" if str(current_data.get("focused_court", "")) == nation else nation
			_emit_settlement_action("settlement_focus_court", {
				"nation": target,
				"war_id": str(current_data.get("war_id", "")),
				"draft_key": str(current_data.get("draft_key", "")),
			})
		"addmenu":
			_add_demand_expanded[nation] = not bool(_add_demand_expanded.get(nation, false))
			_render_per_court_table()
			_refit_settlement_document()
		"group":
			if parts.size() >= 3:
				var group_key = "%s|%s" % [nation, parts[2]]
				_trailing_group_expanded[group_key] = not bool(_trailing_group_expanded.get(group_key, false))
				_render_per_court_table()
				_refit_settlement_document()
		"suggopts":
			if parts.size() >= 3:
				var options_key = "%s|%s" % [parts[1], parts[2]]
				_suggestion_options_expanded[options_key] = not bool(_suggestion_options_expanded.get(options_key, false))
				_render_per_court_table()
				_refit_settlement_document()
		"sugg", "suggcs", "suggpick":
			if parts.size() >= 3:
				_fire_suggestion(row, int(parts[2]), op, parts)
		"rm":
			if parts.size() >= 3:
				_fire_line_action(row, int(parts[2]), "remove_action", {})
		"mag":
			if parts.size() >= 5:
				_fire_magnitude_step(row, int(parts[2]), parts[3], parts[4])


func _on_footer_meta_clicked(meta):
	# DDB-28: `petition:<index>:grant|decline` — the petition resolved from
	# current_data at click time (an index, never an embedded identity).
	# Session UI-3: Talleyrand's reading (a folded note) opens in place first.
	if Utils.is_note_meta(meta):
		Utils.toggle_note(meta)
		_render_per_court_table()
		_refit_settlement_document()
		return
	var parts = str(meta).split(":")
	if parts.size() < 3 or parts[0] != "petition":
		return
	var petitions = current_data.get("ally_petitions", [])
	var index = int(parts[1])
	if not (petitions is Array) or index < 0 or index >= petitions.size():
		return
	var petition = petitions[index]
	if not (petition is Dictionary):
		return
	_emit_settlement_action("settlement_answer_petition", {
		"nation": str(petition.get("ally_nation", "")),
		"petition_key": str(petition.get("petition_key", "")),
		"answer": parts[2],
		"war_id": str(current_data.get("war_id", "")),
	})


func _per_court_row(court_index: int) -> Dictionary:
	var per_court = current_data.get("per_court_acceptance", [])
	if per_court is Array and court_index >= 0 and court_index < per_court.size():
		var row = per_court[court_index]
		if row is Dictionary:
			return row
	return {}


func _fire_suggestion(row: Dictionary, sugg_index: int, op: String, parts: PackedStringArray):
	# Fire one suggestion verbatim: the payload IS the suggestion's
	# `action_params` (the exact shape the GT-Slice-1 add verb accepts) plus
	# the transport keys. `suggpick` overrides the pre-picked region/vassal
	# with the chosen dropdown candidate; `suggcs` adds the optional
	# Continental System clause field (§3.1 — an existing clause field, not a
	# new mechanic).
	var suggestions = row.get("demand_suggestions", [])
	if not (suggestions is Array) or sugg_index < 0 or sugg_index >= suggestions.size():
		return
	var sugg = suggestions[sugg_index]
	if not (sugg is Dictionary):
		return
	# NA-6c defence-in-depth: the renderer already emits an unavailable
	# suggestion as un-clickable plain text, but a stale index (the table
	# repaints on every response) must not be able to fire one anyway. The
	# original `generic`-sentinel defect in this codebase was precisely one
	# layer trusting that another had handled it.
	if sugg.has("available") and not bool(sugg.get("available", true)):
		return
	# G2 defence-in-depth: a bare `sugg` on a crown row (a stale link) opens
	# the king list rather than seating a regency nobody chose.
	if op == "sugg" and _suggestion_asks_who_reigns(sugg) and parts.size() >= 3:
		_suggestion_options_expanded["%s|%s" % [parts[1], parts[2]]] = true
		_render_per_court_table()
		_refit_settlement_document()
		return
	var params = sugg.get("action_params", {})
	var payload = params.duplicate(true) if params is Dictionary else {}
	payload["war_id"] = str(sugg.get("war_id", current_data.get("war_id", "")))
	payload["draft_key"] = str(sugg.get("draft_key", current_data.get("draft_key", "")))
	if op == "suggcs":
		payload["includes_continental_system"] = true
	elif op == "suggpick" and parts.size() >= 4:
		var options: Array = []
		var option_field = ""
		if sugg.get("region_options") is Array:
			options = sugg.get("region_options")
			option_field = "region"
		elif sugg.get("vassal_options") is Array:
			options = sugg.get("vassal_options")
			option_field = "vassal_nation"
		elif sugg.get("king_options") is Array:
			# DY-6: the king picked for a crown ('' = a regency).
			options = sugg.get("king_options")
			option_field = "king"
		var opt_index = int(parts[3])
		if option_field == "" or opt_index < 0 or opt_index >= options.size():
			return
		payload[option_field] = str(options[opt_index])
	_emit_settlement_action(str(sugg.get("action", "settlement_demand_add")), payload)


func _fire_line_action(row: Dictionary, line_index: int, action_field: String, extra: Dictionary):
	# Fire a current-demand line's ready-made mutation payload (GT-Slice-2's
	# `remove_action` / `set_magnitude_action` — clause_index + expected_type,
	# the stale-click guard).
	var current_demands = row.get("current_demands", [])
	if not (current_demands is Array) or line_index < 0 or line_index >= current_demands.size():
		return
	var line = current_demands[line_index]
	if not (line is Dictionary):
		return
	var action_dict = line.get(action_field, null)
	if not (action_dict is Dictionary):
		return
	var params = action_dict.get("action_params", {})
	var payload = params.duplicate(true) if params is Dictionary else {}
	payload["war_id"] = str(action_dict.get("war_id", current_data.get("war_id", "")))
	payload["draft_key"] = str(action_dict.get("draft_key", current_data.get("draft_key", "")))
	# `nation` keys the structured action_params route in main.gd; the
	# backend verbs key on clause_index, so this is transport-only.
	payload["nation"] = str(row.get("nation", ""))
	for key in extra:
		payload[key] = extra[key]
	_emit_settlement_action(str(action_dict.get("action", "")), payload)


func _fire_magnitude_step(row: Dictionary, line_index: int, field: String, direction: String):
	# GT-Slice-3 magnitude controls: compute the stepped value client-side
	# against the GT-Slice-2 magnitude metadata bounds, then fire the
	# set-magnitude verb with an ABSOLUTE value (the server clamps and
	# revalidates; a no-op step is skipped without a round trip).
	var current_demands = row.get("current_demands", [])
	if not (current_demands is Array) or line_index < 0 or line_index >= current_demands.size():
		return
	var line = current_demands[line_index]
	if not (line is Dictionary):
		return
	var magnitude = line.get("magnitude", null)
	if not (magnitude is Dictionary):
		return
	var extra = {}
	if field == "amount":
		var step = DEMAND_GOLD_MAGNITUDE_STEP if direction == "+" else -DEMAND_GOLD_MAGNITUDE_STEP
		var amount_min = int(magnitude.get("amount_min", 1))
		var new_amount = max(amount_min, int(magnitude.get("amount", 0)) + step)
		if new_amount == int(magnitude.get("amount", 0)):
			return
		extra["amount"] = new_amount
	elif field == "turns":
		var turn_step = 1 if direction == "+" else -1
		var new_turns = clampi(
			int(magnitude.get("turns", 0)) + turn_step,
			int(magnitude.get("turns_min", 1)),
			int(magnitude.get("turns_max", 20)),
		)
		if new_turns == int(magnitude.get("turns", 0)):
			return
		extra["turns"] = new_turns
	else:
		return
	_fire_line_action(row, line_index, "set_magnitude_action", extra)


func _emit_settlement_action(action: String, payload: Dictionary):
	# Same contract as _on_settlement_tier2_affordance: hide, emit, and let
	# main.gd route the structured payload through
	# send_dialogue_response_with_params; the backend re-mounts the popup on
	# success AND on failure (the CH-5 re-attach + error_display invariant).
	if action == "" or _restaging:
		return
	_remember_scroll()
	if _stay_for_restage(action):   # row PW: the table stays, the words change in place
		choice_made.emit(action, payload)
		return
	_clear_buttons()
	hide()
	choice_made.emit(action, payload)


func _first_open_bbcode(data: Dictionary, screen: String) -> String:
	"""S14d: the payload's `first_open` for THIS screen, as one INFO line at the
	head of the body; the backend keeps carrying it through every restage of
	the turn it was first shown, so no local copy is kept."""
	var fo = data.get("first_open")
	if not (fo is Dictionary):
		return ""
	if str(fo.get("screen", "")) != screen:
		return ""
	var line := str(fo.get("line", ""))
	if line == "":
		return ""
	first_open_seen.emit(screen)
	# Session UI-6 (F16): the line stays on the figures-first table in its quiet
	# info ink — never a dim step under the contrast floor (UXR3's census).
	return "[color=#" + Utils.COLOR_INFO + "]" + line.replace("[", "[lb]") + "[/color]\n"


func _build_pair_substitute_confirm_content(data: Dictionary) -> String:
	# G4F-8: the pair-substitute confirm chooser. States the consequence
	# (other courts fight on; drafted terms for the target carry over)
	# BEFORE anything is discarded — the one-click trapdoor read as the
	# system's verdict in the Gate-4 smoke.
	var target = str(data.get("selected_target_nation", "the court"))
	var war_label = str(data.get("war_label", data.get("war_id", "this war")))
	var bbcode = ""
	bbcode += _first_open_bbcode(data, "separate_peace")
	bbcode += "[b][color=#e0c070]Leave the joint settlement?[/color][/b]\n"
	bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]%s[/color]\n\n" % war_label
	# S14D-X34 (October 23, 2026): the act's ONE name on every surface.
	bbcode += "Separate peace with [b]%s[/b] — every other court keeps its war.\n" % Utils.display_nation_name(target)
	# IGR-D: this line used to be a hardcoded, unconditional
	# "Your drafted terms for X carry into the talks." The backend has
	# composed the honest sentence since the July-25 R5 fix — naming what
	# will NOT travel, and (on the armistice arm) that no demand travels at
	# all — but it only ever reached a hover tooltip, so the body text kept
	# making the exact promise the review caught it breaking.
	# No fallback sentence, deliberately: the old hardcoded line IS the
	# promise this became data-driven in order to stop making, so restoring
	# it whenever the key is missing would put the lie straight back on the
	# one arm (armistice) that provably cannot keep it.
	var carry_line = str(data.get("carry_line", ""))
	if carry_line != "":
		bbcode += "[color=#80b0e0]%s[/color]\n" % Utils.humanize_nation_keys_in_text(carry_line)
	bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]The joint draft stays untouched if you cancel.[/color]\n\n"
	var ttext = str(data.get("talleyrand_text", ""))
	if ttext != "":
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % ttext
	return bbcode

func _build_settlement_scope_replace_content(data: Dictionary) -> String:
	var war_label = str(data.get("war_label", data.get("war_id", "Settlement")))
	var current_scope = str(data.get("current_scope_display", "current scope"))
	var incoming_scope = str(data.get("incoming_scope_display", "new scope"))
	var bbcode = ""
	bbcode += "[b][color=#e0c070]Settlement scope already staged[/color][/b]\n"
	bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]%s[/color]\n\n" % war_label
	bbcode += "[b]Current draft:[/b] %s\n" % current_scope
	bbcode += "[b]New scope:[/b] %s\n\n" % incoming_scope
	var ttext = str(data.get("talleyrand_text", ""))
	if ttext != "":
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % ttext
	return bbcode

func _build_war_purpose_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	# PC-R7 (ii) part 2: the card's second step names the war's articles.
	var heading = "ARTICLES OF THE WAR" if str(data.get("stage", "")) == "articles" else "WAR PURPOSE"
	var bbcode = "[b]%s - %s[/b]\n\n" % [heading, Utils.display_nation_name(str(target))]
	var message = str(data.get("message", "Choose your war purpose."))
	bbcode += message + "\n\n"

	var objectives = data.get("objectives", [])
	for obj in objectives:
		var available = bool(obj.get("available", true))
		var label = str(obj.get("label", obj.get("type", "Objective")))
		var label_color = COLOR_GOLD if available else COLOR_DIMMED
		bbcode += "[color=" + label_color + "][b]" + label + "[/b][/color]\n"
		var description = str(obj.get("description", ""))
		if description:
			bbcode += "  " + description + "\n"
		var rate = int(float(obj.get("ticking_rate", 0)))
		if rate > 0:
			bbcode += "  Ticking score: +" + str(rate) + "/turn\n"
		if not available:
			var reason = str(obj.get("reason", "Not available"))
			bbcode += "  [color=" + COLOR_RED + "]" + reason + "[/color]\n"
		bbcode += "\n"

	return bbcode

func _build_peace_preview_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var snapshot = data.get("war_context_snapshot", {})
	# DDB-26 (Pre-Deploy S13b part 2): titled by its treaty type — an
	# armistice preview read "PEACE PREVIEW".
	var preview_title = str(snapshot.get("preview_title", "PEACE PREVIEW"))
	var bbcode = "[b]%s - %s[/b]\n\n" % [preview_title, Utils.display_nation_name(str(target))]

	# UXR3-31 (Pre-Deploy S12 part 2): the terms and the acceptance
	# components lead the snapshot; the War Summary (a long red list
	# on a losing war) follows them.
	bbcode += "[b]Proposed Terms[/b]\n"
	var annotated = snapshot.get("annotated_terms", data.get("annotated_terms", []))
	if annotated is Array and not annotated.is_empty():
		bbcode += _build_annotated_terms_section(annotated)
	else:
		var terms = data.get("proposal_terms_summary", [])
		for t in terms:
			bbcode += "  [color=#e0c070]*[/color] %s\n" % str(t)

	var harshness_label = str(snapshot.get("harshness_label", data.get("harshness_label", "")))
	if harshness_label:
		var h_color = "#80a0d0"
		if harshness_label == "generous":
			h_color = "#80c080"
		elif harshness_label == "harsh":
			h_color = "#e09040"
		elif harshness_label == "punitive":
			h_color = "#e66262"
		bbcode += "Assessment: [color=%s]%s[/color]\n" % [h_color, harshness_label.to_upper()]

	# VP1-X7 (S14b part 2): the manner of this peace and its Revanche — the
	# snapshot's pair, off the clause list the ratifier builds.
	var manner_line = str(snapshot.get("manner_line", ""))
	if manner_line != "":
		bbcode += "[color=#e0c070]" + Utils.humanize_nation_keys_in_text(manner_line.replace("[", "[lb]")) + "[/color]\n"
	var revanche_line = str(snapshot.get("revanche_line", ""))
	if revanche_line != "":
		var rv_color = "#e66262" if revanche_line.begins_with("Revanche stands") else "#80a0d0"
		bbcode += "[color=" + rv_color + "]" + Utils.humanize_nation_keys_in_text(revanche_line.replace("[", "[lb]")) + "[/color]\n"

	# G4F-17: explain what an armistice IS at decision time — duration,
	# the relations-vs--60 expiry fork, and where this one is heading.
	# DDB-26 (Pre-Deploy S13b part 2): above the score — the player learned
	# only at the bottom that the truce strikes the battle from the war score.
	var armistice_mechanics = snapshot.get("armistice_mechanics", {})
	if armistice_mechanics is Dictionary and not armistice_mechanics.is_empty():
		bbcode += "\n[b]Armistice Terms[/b]\n"
		for line in armistice_mechanics.get("display_lines", []):
			var line_color = "#a0a0d0"
			if str(line).begins_with("Relations stand"):
				line_color = "#80c080" if str(armistice_mechanics.get("projected_outcome", "")) == "peace" else "#e09040"
			bbcode += "  [color=%s]%s[/color]\n" % [line_color, str(line)]

	bbcode += "\n[b]Acceptance Estimate[/b]\n"
	var acceptance = snapshot.get("acceptance_preview", {})
	if acceptance is Dictionary:
		var score = int(acceptance.get("score", data.get("acceptance_estimate", 0)))
		var outcome = str(acceptance.get("outcome", data.get("acceptance_outcome", "REJECT")))
		var a_color = "#e66262"
		if outcome == "ACCEPT":
			a_color = "#80c080"
		elif outcome == "COUNTER" or outcome == "COUNTER_OFFER":
			a_color = "#e0e060"
		# G4F-13: constructibility-aware verdict copy when present.
		var outcome_label = str(acceptance.get("outcome_display", ""))
		if outcome_label == "":
			outcome_label = outcome
		bbcode += "Score: [color=%s]%d - %s[/color]\n" % [a_color, score, outcome_label]
		var lp = str(acceptance.get("largest_positive", ""))
		var ln = str(acceptance.get("largest_negative", ""))
		if lp:
			bbcode += "[color=#80c080]Key advantage: %s[/color]\n" % lp
		if ln:
			bbcode += "[color=#e66262]Key obstacle: %s[/color]\n" % ln
	# FUN-2b (row FUN, "peace terms priced" — the review's lane 2): a two-court
	# PEACE card is this preview, not `_build_content`; land demanded frightens
	# Europe and land given back calms its court — said before the send.
	var peace_fear = _safe_str(data.get("fear_line"))
	if peace_fear != "" and peace_fear != "null":
		bbcode += "[color=#e0a040]%s[/color]\n" % peace_fear.replace("[", "[lb]")

	bbcode += "\n[b]War Summary[/b]\n"
	# PC-X27 (S13e part 4): the war is named by its stake.
	var war_title_line = str(snapshot.get("war_title_line", ""))
	if war_title_line != "":
		bbcode += Utils.humanize_nation_keys_in_text(war_title_line) + "\n"
	var war_score = int(snapshot.get("war_score", 0))
	var score_color = "#80c080"
	if war_score < 0:
		score_color = "#e66262"
	elif war_score == 0:
		score_color = "#80a0d0"
	var trend = str(snapshot.get("war_score_trend", "stagnant"))
	var trend_arrow = "->"
	if trend == "rising":
		trend_arrow = "^"
	elif trend == "falling":
		trend_arrow = "v"
	bbcode += "War score: [color=%s]%d %s[/color]" % [score_color, war_score, trend_arrow]

	var components = snapshot.get("war_score_components", {})
	if components is Dictionary:
		var parts = []
		for key in ["territory", "battle", "decisive_battle", "capital", "ticking"]:
			var val = int(components.get(key, 0))
			if val != 0:
				var label = str(key).replace("_", " ").capitalize()
				parts.append("%s %s%d" % [label, "+" if val > 0 else "", val])
		if not parts.is_empty():
			bbcode += " (%s)" % ", ".join(parts)
	bbcode += "\n"

	var tier_display = str(snapshot.get("settlement_tier_display", ""))
	if tier_display:
		# IQ-2 review round: the tier is direction-blind — a losing France
		# read the enemy's leverage as a gold prize on the very popup where
		# she signs. Absent key = the old line.
		var tier_side = snapshot.get("settlement_tier_side", "")
		if tier_side is String and tier_side == "theirs":
			bbcode += "Settlement (theirs to impose): [color=#" + Utils.COLOR_ERROR + "]%s[/color]\n" % tier_display
		else:
			bbcode += "Settlement: [color=#e0c070]%s[/color]\n" % tier_display
	var objective = snapshot.get("war_objective", {})
	if objective is Dictionary and not objective.is_empty():
		var objective_type = str(objective.get("type", "")).replace("_", " ").capitalize()
		# LV-8 (row EP F1): one sentence, not the 28-name homeland list.
		var region_text = Utils.objective_targets_text(objective, "objective target")
		var accumulated = int(objective.get("accumulated_ticking", 0))
		var active = bool(objective.get("ticking_active", false))
		var active_text = "active" if active else "inactive"
		bbcode += "Objective: %s - %s (%s)\n" % [objective_type, region_text, active_text]
		bbcode += "Ticking: +%d\n" % accumulated

	var duration = int(snapshot.get("war_duration_turns", 0))
	var won = int(snapshot.get("battles_won", 0))
	var lost = int(snapshot.get("battles_lost", 0))
	# S14E-X201: a drawn battle (a stalemate) is a battle fought — "0W / 0L / 1 drawn"
	var drawn = int(snapshot.get("battles_drawn", 0))
	var drawn_text = (" / %d drawn" % drawn) if drawn > 0 else ""
	bbcode += "Duration: %d turns   Battles: %dW / %dL%s\n" % [duration, won, lost, drawn_text]

	var fc = int(snapshot.get("french_casualties_total", 0))
	var ec = int(snapshot.get("enemy_casualties_total", 0))
	if fc > 0 or ec > 0:
		bbcode += "Casualties: ours %s / theirs %s\n" % [Utils.format_number(fc), Utils.format_number(ec)]

	var held_by_us = snapshot.get("regions_held_by_france", [])
	if held_by_us is Array and not held_by_us.is_empty():
		bbcode += "[color=#80c080]We hold: %s[/color]\n" % ", ".join(held_by_us)
	var held_by_them = snapshot.get("regions_held_by_enemy", [])
	if held_by_them is Array and not held_by_them.is_empty():
		bbcode += "[color=#e66262]They hold: %s[/color]\n" % ", ".join(held_by_them)
	if snapshot.has("armistice_remaining_turns"):
		bbcode += "Armistice remaining: %d turns\n" % int(snapshot.get("armistice_remaining_turns", 0))


	var warnings = data.get("warnings", [])
	var tier_warnings = snapshot.get("tier_mismatch_warnings", [])
	var fallout = snapshot.get("fallout_warnings", [])
	var conflicts = snapshot.get("commitment_conflicts", [])
	if not warnings.is_empty() or (tier_warnings is Array and not tier_warnings.is_empty()) or (fallout is Array and not fallout.is_empty()) or (conflicts is Array and not conflicts.is_empty()):
		bbcode += "\n[b]Political Consequences[/b]\n"
		var consequence_items = []
		for warning in warnings:
			var txt = warning.get("text", str(warning)) if warning is Dictionary else str(warning)
			var sev = str(warning.get("severity", "medium")).to_upper() if warning is Dictionary else "MEDIUM"
			var category = str(warning.get("category", "")) if warning is Dictionary else ""
			var priority = 1
			if sev == "CRITICAL" or category == "hard_reject":
				priority = 0
			elif sev == "LOW":
				priority = 4
			consequence_items.append({"priority": priority, "color": "#e66262" if priority == 0 else "#e0c070", "text": txt})
		for warning in tier_warnings:
			var txt = warning.get("display", warning.get("text", str(warning))) if warning is Dictionary else str(warning)
			consequence_items.append({"priority": 1, "color": "#e0c070", "text": txt})
		for warning in fallout:
			var txt = warning.get("display", str(warning)) if warning is Dictionary else str(warning)
			var sev = str(warning.get("severity", "INFO")).to_upper() if warning is Dictionary else "INFO"
			var warning_type = str(warning.get("warning_type", "")) if warning is Dictionary else ""
			var priority = 2 if warning_type in ["separate_peace_ally", "contingent_released", "sanctuary"] else 3
			var color = "#e66262" if sev == "SEVERE" else "#e0c070"
			consequence_items.append({"priority": priority, "color": color, "text": txt})
		for conflict in conflicts:
			var txt = conflict.get("display", str(conflict)) if conflict is Dictionary else str(conflict)
			var sev = str(conflict.get("severity", "INFO")).to_upper() if conflict is Dictionary else "INFO"
			var priority = 0 if sev == "HARD_STOP" else 4
			if sev == "WARNING":
				priority = 1
			# S14G-X52 (Pre-Deploy S14h part 1, October 26, 2026): S14G-7's
			# truce row (`war_runs_on`, severity WARNING) leads the backend's
			# list, but every WARNING sorted to priority 1 and the dialogue's
			# own warnings could print before it. It sorts beside HARD_STOP.
			if conflict is Dictionary and str(conflict.get("conflict_type", "")) == "war_runs_on":
				priority = 0
			var color = "#e66262" if sev in ["WARNING", "HARD_STOP"] else "#e0c070"
			consequence_items.append({"priority": priority, "color": color, "text": txt})
		consequence_items.sort_custom(func(a, b): return int(a.get("priority", 99)) < int(b.get("priority", 99)))
		# S14E-25: every consequence is printed — the popup scrolls, and a cap
		# of three with an overflow line left the rest with no way open.
		# S14E-X198: each consequence once — two producers reading one sentence
		# printed it twice back to back; the backend now sends it once, and a
		# line already printed is not printed again.
		var printed_texts := {}
		for item in consequence_items:
			if printed_texts.has(str(item.get("text", ""))):
				continue
			printed_texts[str(item.get("text", ""))] = true
			bbcode += "  [color=%s]*[/color] %s\n" % [str(item.get("color", "#e0c070")), str(item.get("text", ""))]

	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "\n[color=#c0b080][i]\"%s\"[/i][/color]\n" % ttext
	return bbcode

func _build_ultimatum_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var bbcode = "[b][color=#e66262]ULTIMATUM — %s[/color][/b]\n\n" % Utils.display_nation_name(str(target))

	# Talleyrand text (wizard step instructions)
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n\n" % ttext

	# Demands display
	var demands = data.get("demands_display", [])
	if not demands.is_empty():
		bbcode += "[b]Demands:[/b]\n"
		for d in demands:
			bbcode += "  [color=#e09040]\u2022[/color] %s\n" % str(d)
		bbcode += "\n"

	# Harshness — "Coercive" maps to red
	var harshness_label = data.get("harshness_label", "")
	if harshness_label:
		var h_color = "#e66262"
		if harshness_label == "Low":
			h_color = "#80c080"
		elif harshness_label == "Moderate":
			h_color = "#e0e060"
		elif harshness_label == "High":
			h_color = "#e09040"
		bbcode += "Harshness: [color=%s]%s[/color]\n" % [h_color, harshness_label]

	# Acceptance estimate
	var acceptance = data.get("acceptance_estimate", -1)
	var outcome = data.get("acceptance_outcome", "")
	if acceptance >= 0:
		var a_color = "#e66262"
		if acceptance >= 50:
			a_color = "#80c080"
		elif acceptance >= 30:
			a_color = "#e0e060"
		bbcode += "Acceptance estimate: [color=%s]~%d%%[/color] (%s)\n" % [a_color, acceptance, outcome]
		var hint = data.get("acceptance_hint", "")
		if hint:
			bbcode += "[color=#" + Utils.toned_hex("a0a0a0") + "]%s[/color]\n" % hint

	# DP cost
	var dp_cost = data.get("dp_cost", -1)
	if dp_cost >= 0:
		bbcode += "DP cost: [color=#80a0d0]%d[/color]\n" % dp_cost

	# Splash damage preview
	var splash = data.get("splash_damage_preview", [])
	if not splash.is_empty():
		bbcode += "\n[b]Diplomatic Fallout:[/b]\n"
		for s in splash:
			var nation_name = s.get("nation", "?")
			var penalty = s.get("relation_penalty", 0)
			var treaty = str(s.get("treaty_with_target", "")).replace("_", " ").to_lower()
			bbcode += "  [color=#e09040]\u2022[/color] %s: %d relations (%s)\n" % [Utils.display_nation_name(str(nation_name)), penalty, treaty]

	# Threat preview
	var threat = data.get("threat_increase_preview", "")
	if threat:
		bbcode += "\n[color=#e09040]Threat: %s[/color]\n" % threat
	# FUN-2b (row FUN, "peace terms priced" — the sibling sweep): a province
	# yielded to the ultimatum frightens Europe as a capture does.
	var ultimatum_fear = _safe_str(data.get("fear_line"))
	if ultimatum_fear != "" and ultimatum_fear != "null":
		bbcode += "[color=#e0a040]%s[/color]\n" % ultimatum_fear.replace("[", "[lb]")

	return bbcode

func _build_mission_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var bbcode = "[b]DIPLOMATIC MISSION — %s[/b]\n\n" % Utils.display_nation_name(str(target))
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n\n" % ttext
	# Show mission options from context if available
	var context = data.get("context", {})
	var dp_cost = data.get("dp_cost", -1)
	if dp_cost >= 0:
		bbcode += "DP cost: [color=#80a0d0]%d/turn[/color]\n" % dp_cost
	return bbcode

func _build_feasibility_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var bbcode = "[b]FEASIBILITY ASSESSMENT — %s[/b]\n\n" % Utils.display_nation_name(str(target))
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n\n" % ttext
	# Acceptance estimate
	var acceptance = data.get("acceptance_estimate", -1)
	var outcome = str(data.get("acceptance_outcome_display", str(data.get("acceptance_outcome", "")).capitalize()))
	if acceptance >= 0:
		var a_color = "#e66262"
		if acceptance >= 50:
			a_color = "#80c080"
		elif acceptance >= 30:
			a_color = "#e0e060"
		bbcode += "Estimated acceptance: [color=%s]~%d%%[/color] (%s)\n" % [a_color, acceptance, outcome]
		var hint = data.get("acceptance_hint", "")
		if hint:
			bbcode += "[color=#" + Utils.toned_hex("a0a0a0") + "]%s[/color]\n" % hint
	return bbcode


func _settlement_designs_lines(data: Dictionary) -> String:
	"""VP1-X7 / X17: the Revanche line and the manner lines a table or an
	AI's settlement letter carries (top level), coloured as the bilateral
	preview colours them. '' when the payload carries neither."""
	var out := ""
	var manner_lines = data.get("manner_lines", [])
	if manner_lines is Array:
		for ml in manner_lines:
			if ml is Dictionary and str(ml.get("line", "")) != "":
				out += "[color=#e0c070]" + Utils.humanize_nation_keys_in_text(str(ml.get("line", "")).replace("[", "[lb]")) + "[/color]\n"
	var revanche_line = str(data.get("revanche_line", ""))
	if revanche_line != "":
		var rv_color = "#e66262" if revanche_line.begins_with("Revanche stands") else "#80a0d0"
		out += "[color=" + rv_color + "]" + Utils.humanize_nation_keys_in_text(revanche_line.replace("[", "[lb]")) + "[/color]\n"
	return out + ("\n" if out != "" else "")


func _build_incoming_settlement_offer_content(data: Dictionary) -> String:
	"""SC-5 reversal commit 2 (Slice G1): render an AI-authored
	settlement offer using accepting-side framing. The backend popup
	payload supplies `talleyrand_text` (Talleyrand framing) and
	`proposer_voice` (foreign chancery line) per Voice Bible §16.1
	incoming-offer families, plus a structured terms summary.
	"""
	var proposer = str(data.get("proposer_nation", "Unknown"))
	var war_label = str(data.get("war_label", data.get("war_id", "settlement")))
	var bbcode = ""
	bbcode += "[b]SETTLEMENT OFFER FROM %s[/b]\n\n" % Utils.display_nation_name(proposer).to_upper()
	bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]%s[/color]\n\n" % war_label

	var proposer_voice = str(data.get("proposer_voice", ""))
	if proposer_voice != "":
		bbcode += "[color=#e0c070][i]\"%s\"[/i][/color]\n\n" % proposer_voice

	var terms = data.get("terms_summary", [])
	if terms is Array and terms.size() > 0:
		bbcode += "[b]Their proposed terms:[/b]\n"
		for t in terms:
			bbcode += "  [color=#e0c070]•[/color] %s\n" % str(t)
		bbcode += "\n"

	# VP1-X17 (S14b part 2): the letter's Revanche and the manner.
	bbcode += _settlement_designs_lines(data)

	var covered = data.get("covered_enemy_participants", [])
	if covered is Array and covered.size() > 0:
		var covered_names: Array = []
		for covered_nation in covered:
			covered_names.append(Utils.display_nation_name(str(covered_nation)))
		bbcode += "[b]Covered enemies:[/b] " + ", ".join(PackedStringArray(covered_names)) + "\n\n"

	var talleyrand = str(data.get("talleyrand_text", ""))
	if talleyrand != "":
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % talleyrand

	return bbcode


func _build_ally_settlement_petition_content(data: Dictionary) -> String:
	var ally = str(data.get("ally_nation", "Ally"))
	var war_label = str(data.get("war_label", data.get("war_id", "settlement")))
	var claim_war = str(data.get("claim_war_label", data.get("claim_war_id", "")))
	var claim_region = str(data.get("claim_region", "claim"))
	var target_enemy = str(data.get("target_enemy", "the enemy"))
	var bbcode = ""
	bbcode += "[b]ALLY SETTLEMENT PETITION - %s[/b]\n\n" % Utils.display_nation_name(ally).to_upper()
	bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]%s[/color]\n" % war_label
	if claim_war != "":
		bbcode += "[color=#" + Utils.toned_hex("a0a0a8") + "]Related claim: %s[/color]\n" % claim_war
	bbcode += "\n"

	var ally_voice = str(data.get("ally_voice", ""))
	if ally_voice != "":
		bbcode += "[color=#e0c070][i]\"%s\"[/i][/color]\n\n" % ally_voice

	bbcode += "[b]Claim at issue:[/b] %s" % claim_region
	if target_enemy != "":
		bbcode += " against " + Utils.display_nation_name(target_enemy)
	bbcode += "\n\n"

	# Slice H: the full-agency petition types carry the named basis, the
	# exact clause Grant would inject (the incoming-offer bullet pattern),
	# and — for bargain honor — the landed consequence ladder.
	var basis_display = str(data.get("basis_display", ""))
	if basis_display != "":
		bbcode += "[b]Basis:[/b] %s\n\n" % basis_display
	var clause_display = str(data.get("candidate_clause_display", ""))
	if clause_display != "":
		bbcode += "[b]The petitioned clause:[/b]\n"
		bbcode += "  [color=#e0c070]•[/color] %s\n\n" % clause_display
	var consequence = str(data.get("consequence_display", ""))
	if consequence != "":
		bbcode += "[color=#e09040]%s[/color]\n\n" % consequence

	var talleyrand = str(data.get("talleyrand_text", ""))
	if talleyrand != "":
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % talleyrand
	return bbcode


func _build_advisory_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "")
	var header = "TALLEYRAND'S ASSESSMENT"
	if target:
		header += " — %s" % Utils.display_nation_name(str(target))
	var bbcode = "[b]%s[/b]\n\n" % header
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % ttext
	# PC-F12 (S13e part 1): the counsel's recommendation, its confidence and
	# its hints reach the screen (they rode `context` unread).
	var context = data.get("context", {})
	if context is Dictionary:
		var rec = context.get("recommendation", "")
		if rec is Dictionary:
			rec = rec.get("label", "")
		var confidence = str(context.get("confidence_level", ""))
		if str(rec) != "":
			bbcode += "\n[color=#" + Utils.COLOR_GOLD + "]Recommendation: " + str(rec)
			if confidence != "":
				bbcode += " (" + confidence + " confidence)"
			bbcode += "[/color]\n"
		var hints = context.get("action_hints", [])
		if hints is Array and hints.size() > 0:
			bbcode += "[color=#" + Utils.toned_hex("a0a0a0") + "]Roads: "
			var shown: Array = []
			for h in hints:
				if str(h) != "":
					shown.append(str(h))
			bbcode += " · ".join(shown) + "[/color]\n"
	return bbcode

func _build_war_confirm_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var bbcode = "[b][color=#e66262]WAR DECLARATION — %s[/color][/b]\n\n" % Utils.display_nation_name(str(target))
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#e09040]%s[/color]\n" % ttext
	var warnings = data.get("warnings", [])
	if not warnings.is_empty():
		bbcode += "\n[b]Political Context:[/b]\n"
		# IGR-A2: the backend no longer inlines these lines into the prose
		# above, so this block is now their ONLY surface. S14E-25's sweep:
		# every warning is printed (the popup scrolls) — a cap of any size
		# leaves the rest with no way open.
		for warning in warnings:
			var severity = str(warning.get("severity", "low"))
			var color = "#e0c070"
			if severity == "critical":
				color = "#e66262"
			elif severity == "high":
				color = "#e09040"
			elif severity == "medium":
				color = "#e0c060"
			bbcode += "  [color=%s]•[/color] %s\n" % [color, str(warning.get("text", ""))]
	return bbcode

func _build_conflict_alert_content(data: Dictionary) -> String:
	var target = data.get("target_nation", "Unknown")
	var bbcode = "[b][color=#e09040]ALLIANCE CONFLICT — %s[/color][/b]\n\n" % Utils.display_nation_name(str(target))
	var ttext = data.get("talleyrand_text", "")
	if ttext:
		bbcode += "[color=#c0b080][i]\"%s\"[/i][/color]\n" % ttext
	var warnings = data.get("warnings", [])
	if not warnings.is_empty():
		bbcode += "\n[b]Political Context:[/b]\n"
		# IGR-A2: the backend no longer inlines these lines into the prose
		# above, so this block is now their ONLY surface. S14E-25's sweep:
		# every warning is printed (the popup scrolls) — a cap of any size
		# leaves the rest with no way open.
		for warning in warnings:
			var severity = str(warning.get("severity", "low"))
			var color = "#e0c070"
			if severity == "critical":
				color = "#e66262"
			elif severity == "high":
				color = "#e09040"
			elif severity == "medium":
				color = "#e0c060"
			bbcode += "  [color=%s]•[/color] %s\n" % [color, str(warning.get("text", ""))]
	return bbcode

func _build_annotated_terms_section(annotated: Array) -> String:
	var demands = []
	var concessions = []
	var mutual = []
	for term in annotated:
		var direction = str(term.get("term_direction", "mutual"))
		if direction == "demand":
			demands.append(term)
		elif direction == "concession":
			concessions.append(term)
		else:
			mutual.append(term)

	var bbcode = ""
	if not demands.is_empty():
		bbcode += "[b]France demands:[/b]\n"
		for t in demands:
			bbcode += "  [color=#e09040]•[/color] %s\n" % str(t.get("display_label", "?"))
	if not concessions.is_empty():
		bbcode += "[b]France concedes:[/b]\n"
		for t in concessions:
			bbcode += "  [color=#80c0a0]•[/color] %s\n" % str(t.get("display_label", "?"))
	if not mutual.is_empty():
		bbcode += "[b]Mutual:[/b]\n"
		for t in mutual:
			bbcode += "  [color=#e0c070]•[/color] %s\n" % str(t.get("display_label", "?"))
	if bbcode:
		bbcode += "\n"
	return bbcode


# ── Session UI-5: the table's sounds, its banner and its court's music ───────

func _decision_cue_kind(dtype: String, action: String) -> String:
	""""sign" for a treaty's signing, "back" for its cancel, "" otherwise."""
	if not (dtype in TREATY_DTYPES):
		return ""
	if action in SIGNING_ACTIONS:
		return "sign"
	if action in _SAFE_EXIT_ACTIONS:
		return "back"
	return ""


func _play_decision_cue(dtype: String, action: String) -> void:
	var kind: String = _decision_cue_kind(dtype, action)
	if kind == "sign":
		AudioManager.play("quill_sign")
		get_tree().create_timer(SEAL_DELAY).timeout.connect(_play_wax_seal)
	elif kind == "back":
		AudioManager.play("back")


func _play_wax_seal() -> void:
	AudioManager.play("wax_seal")


func _after_shown(dtype: String, is_settlement_table: bool, was_visible: bool) -> void:
	"""The open cue (parchment, once per opening - a restage of a shown table
	is not an opening) and the court's music (the table only)."""
	if not was_visible and dtype in TREATY_DTYPES:
		_open_cue = AudioManager.play("parchment_open")
	if is_settlement_table and not _court_music:
		_court_music = true
		AudioManager.request_scene_music("court")
	elif not is_settlement_table and _court_music:
		_court_music = false
		AudioManager.release_scene_music("court")


func _on_visibility_changed() -> void:
	"""Every road that hides the popup (a choice, Esc, main.gd) stops the arrival
	cue and releases the court's music - once, the flag guarding it."""
	if visible:
		return
	# Row PW: a table that is put away holds no restage and no fitted rect.
	_restaging = false
	_doc_fitted = false
	if _open_cue != null:
		if is_instance_valid(_open_cue):
			AudioManager.stop_player(_open_cue)
		_open_cue = null
	if _court_music:
		_court_music = false
		AudioManager.release_scene_music("court")
	if _title_row != null:
		_title_row.queue_free()
		_title_row = null
	if _banner != null:
		_banner.queue_free()
		_banner = null
	if _verdict_panel != null:
		_verdict_panel.queue_free()
		_verdict_panel = null


var _title_row: Label = null


func _sync_title_row(is_settlement_table: bool) -> void:
	"""Session UI-5 (F16): the table's window title row, as the Cabinet has one -
	"THE TABLE - <the war's name>" in the title face."""
	if _title_row != null:
		_title_row.queue_free()
		_title_row = null
	# The compact view gives its height to the table's answers: the title row
	# steps aside there, as the header picture does (the engine lane caught
	# Back Out and Harsher terms below the fold at 2.0).
	if not is_settlement_table or Utils.compact_view():
		return
	var war_label: String = str(current_data.get("war_label", current_data.get("war_id", "")))
	# The war's name alone ("the War for Vienna"): the label's own "— the table
	# with Austria + Britain + Russia" doubled the title's first words.
	war_label = war_label.split(" — ")[0].strip_edges()
	var text: String = "THE TABLE"
	if war_label != "":
		text += " — " + Utils.humanize_nation_keys_in_text(war_label).to_upper()
	var row := Label.new()
	row.name = "TableTitleRow"
	row.text = text
	# A long war's name trims with an ellipsis (its whole name rides the hover):
	# it never sets the window's width.
	row.clip_text = true
	row.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.tooltip_text = text
	row.mouse_filter = Control.MOUSE_FILTER_PASS
	row.add_theme_color_override("font_color", Utils.UI_GOLD_BRIGHT)
	var face = load(Utils.TITLE_FONT)
	if face is Font:
		row.add_theme_font_override("font", face)
	var vb: VBoxContainer = $PanelContainer/VBoxContainer
	vb.add_child(row)
	vb.move_child(row, 0)
	_title_row = row


func _sync_head_banner(is_settlement_table: bool) -> void:
	"""The table's header picture ("settlement"): the full view only, at the head of
	the panel, and the first thing to give its height up (relax_floor 0) - it never
	pushes the table's first court row below the fold."""
	_sync_title_row(is_settlement_table)
	if _banner != null:
		_banner.queue_free()
		_banner = null
	if not is_settlement_table or Utils.compact_view():
		return
	var vp := get_viewport()
	if vp == null:
		return
	var view: Vector2 = vp.get_visible_rect().size
	if view.y < BANNER_MIN_VIEW_HEIGHT:
		return
	var w: float = minf(SETTLEMENT_CEILING.x, view.x - 24.0) - 48.0
	var pic: TextureRect = Illustrations.make_banner("settlement", w)
	if pic == null:
		return
	pic.custom_minimum_size.y = minf(pic.custom_minimum_size.y, BANNER_MAX_HEIGHT)
	pic.set_meta("relax_floor", 0.0)
	var vb: VBoxContainer = $PanelContainer/VBoxContainer
	vb.add_child(pic)
	vb.move_child(pic, content_label.get_index())
	_banner = pic


# ── Session UI-6 (F16): the settlement table, figures first ─────────────────
# Folded only (Utils.explanations_folded()) and not in the short window: a
# verdict panel (one status tile + the treasury tiles) under the title row, the
# repeated verdict lines folded into the tile's hover and the one counsel note,
# "The peace" as a card above the counsel. On the page every sentence stands
# where it always stood.

func _figures_first(data: Dictionary) -> bool:
	"""True when the table is drawn figures first: Folded, the full view, a
	settlement table with at least one court."""
	if not Utils.explanations_folded() or Utils.compact_view():
		return false
	if str(data.get("type", data.get("dialogue_type", ""))) != "settlement_confirm":
		return false
	var rows = data.get("per_court_acceptance", [])
	return rows is Array and (rows as Array).size() > 0


func _holdout_count(data: Dictionary) -> int:
	var n: int = 0
	for row in data.get("per_court_acceptance", []):
		if not (row is Dictionary):
			continue
		if bool(row.get("consents", false)) or _safe_str(row.get("band")) == "consented":
			continue
		if _court_standing(_court_total(row), row) != 2:
			n += 1
	return n


func _verdict_heading_words(data: Dictionary) -> String:
	"""The heading sentence the head prints On the page (`_build_settlement_content`)."""
	var war_label: String = str(data.get("war_label", data.get("war_id", "Settlement")))
	var can: bool = bool(data.get("can_ratify", true))
	# Row PW (plain words): ONE source for the sentence, in everyday words —
	# "will not carry", "consents", "ratification" were the table's own trade.
	if str(data.get("dialogue_mode", "REVIEW")) == "PROPOSE":
		if can:
			return "Peace for %s — they will all sign. Review it, then sign." % war_label
		return "They will not sign this yet."
	if can:
		return "Peace for %s — ready to sign" % war_label
	return "This peace cannot be signed now."


func _verdict_words(data: Dictionary) -> String:
	"""Every sentence Folded takes off the page's tail, in one string: the
	heading, the carry verdict, the court count and the how-to-carry line. It is
	the verdict tile's hover; the opened counsel note prints them too."""
	var parts: Array = [_verdict_heading_words(data)]
	var overall = data.get("overall_acceptance", {})
	if overall is Dictionary:
		var verdict_line: String = _safe_str(overall.get("carry_verdict_display"))
		if verdict_line != "":
			parts.append(verdict_line)
		var summary: String = _safe_str(overall.get("summary_display"))
		if summary != "":
			parts.append(summary)
	var hint: String = _safe_str(data.get("propose_carry_hint"))
	if hint != "":
		parts.append(hint)
	return plain_table_words(" ".join(PackedStringArray(parts)))


func _verdict_tiles(data: Dictionary) -> Array:
	var rows: Array = data.get("per_court_acceptance", [])
	var total: int = rows.size()
	var holdouts: int = _holdout_count(data)
	var can: bool = bool(data.get("can_ratify", true))
	var propose: bool = str(data.get("dialogue_mode", "REVIEW")) == "PROPOSE"
	# Row PW (plain words — the first playtest: "diplomacy is very confusing"):
	# the verdict says what will HAPPEN if the deal is sent, never the table's
	# own jargon ("Will not carry — 2 of 2 hold out").
	var figure: String
	if propose:
		figure = "They will sign" if can else "They will not sign yet"
	else:
		figure = "Ready to sign" if can else "Cannot be signed"
	var caption: String
	if can:
		caption = "%d of %d will sign" % [total - holdouts, total]
	elif holdouts > 0:
		caption = "%d of %d refuse" % [holdouts, total] if total > 1 else "they refuse these terms"
	else:
		caption = "something else blocks it — see below"
	var tone: Color = Color.from_string("#" + (_TEXT_CARRIES if can else _ALERT_HEX), Color.WHITE)
	var tiles: Array = [{
		"glyph": "medal" if can else "threat",
		"figure": figure,
		"caption": caption,
		"tone": tone,
		"tip": Utils.clean_tip(_verdict_words(data)),
	}]
	var treasury = data.get("treasury_line", {})
	if propose and treasury is Dictionary and treasury.size() > 0:
		# Row PW (plain words): the three figures a player can check against
		# his purse — what this deal offers, what he has, what he would have
		# left. (They read "Committed / Reserve / Remaining": the middle one, a
		# hold-back the SUGGESTIONS keep, fell as "Offer them more" was pressed
		# while "Remaining" stood at 0 — found pressing the real table.)
		var have: int = int(treasury.get("treasury", 0))
		var offered: int = int(treasury.get("committed", 0))
		var pool: String = "Your treasury holds %s gold now." % Utils.format_number(have)
		tiles.append({"glyph": "gold", "figure": Utils.format_number(offered),
			"caption": "Gold you offer", "tip": pool + " This deal pays out %s of it." % Utils.format_number(offered)})
		tiles.append({"glyph": "gold", "figure": Utils.format_number(have),
			"caption": "In your treasury", "tip": pool})
		tiles.append({"glyph": "gold", "figure": Utils.format_number(maxi(have - offered, 0)),
			"caption": "Left if they sign", "tip": pool + " Gold paid by the turn is counted in full."})
	return tiles


func _sync_verdict_panel(is_settlement_table: bool) -> void:
	"""Session UI-6 (F16): the verdict panel under the title row (and the header
	picture, where the view has one): a stat strip, the status tile first."""
	if _verdict_panel != null:
		_verdict_panel.queue_free()
		_verdict_panel = null
	if not is_settlement_table or not _figures_first(current_data):
		return
	var vb: VBoxContainer = $PanelContainer/VBoxContainer
	var strip = _StatStrip.new()
	strip.name = "VerdictPanel"
	vb.add_child(strip)
	vb.move_child(strip, content_label.get_index())
	strip.set_tiles(_verdict_tiles(current_data))
	_verdict_panel = strip


func _peace_nation_cell(nation: String) -> String:
	if nation == "":
		return ""
	return Utils.bb_flag(nation, 16) + Utils.display_nation_name(nation)


func _peace_term_glyph(label: String) -> String:
	var l: String = label.to_lower()
	if l.find("gold") >= 0 or l.find("indemn") >= 0 or l.find("tribute") >= 0:
		return "gold"
	if l.find("fleet") >= 0 or l.find("navy") >= 0 or l.find("naval") >= 0:
		return "fleet"
	if l.find("army") >= 0 or l.find("troops") >= 0 or l.find("disarm") >= 0 or l.find("garrison") >= 0:
		return "foot"
	if l.find("alliance") >= 0 or l.find("vassal") >= 0 or l.find("ally") >= 0 or l.find("trade") >= 0 or l.find("treaty") >= 0:
		return "envoy"
	if l.find("province") >= 0 or l.find("cede") >= 0 or l.find("cession") >= 0 or l.find("carve") >= 0 or l.find("region") >= 0:
		return "europe"
	return "letter"


func _peace_manner_label(kind: String) -> String:
	match kind:
		"partition":
			return "partition"
		"subjugation":
			return "subjugation"
		"moderate":
			return "moderate peace"
		"guarded":
			return "voided"
	return "no terms"


func _peace_manner_tone(kind: String) -> String:
	match kind:
		"partition", "subjugation", "moderate":
			return _TONE_CARRIES
		"guarded":
			return _TONE_NEAR
	return Utils.COLOR_CHIP_BG_NAVY


func _peace_titles_bbcode(data: Dictionary) -> String:
	"""The titled provinces as chips (a held-line peace's badge beside them);
	every sentence of the review is the lead word's hover."""
	var titled = data.get("status_quo_review", [])
	if not (titled is Array) or (titled as Array).size() == 0:
		return ""
	var sentences: Array = []
	for line in titled:
		sentences.append(str(line))
	var review_words: String = " ".join(PackedStringArray(sentences))
	var regions = data.get("status_quo_regions", [])
	var names: Array = []
	if regions is Array:
		for entry in regions:
			if entry is Dictionary and _safe_str(entry.get("region")) != "":
				names.append(_safe_str(entry.get("region")))
	var out: String = ""
	if names.is_empty():
		# an older payload: the review's own lines, as they were
		out += Utils.bb_glyph("europe", 16, Utils.COLOR_GOLD) + " [b]What the treaty titles[/b]\n"
		for line in sentences:
			out += "  [color=#" + Utils.COLOR_GOLD + "]*[/color] %s\n" % line
	else:
		out += Utils.bb_glyph("europe", 16, Utils.COLOR_GOLD) + " " + Utils.bb_hint("[b]Yours by this treaty[/b]", review_words) + "  "
		var shown: int = mini(names.size(), PEACE_CHIP_CAP)
		for i in shown:
			out += Utils.bb_badge(str(names[i]), Utils.COLOR_CHIP_BG_NAVY) + " "
		if names.size() > shown:
			var rest: Array = []
			for i in range(shown, names.size()):
				rest.append(str(names[i]))
			out += Utils.bb_hint(Utils.bb_badge("+%d" % (names.size() - shown), Utils.COLOR_CHIP_BG_NAVY), ", ".join(PackedStringArray(rest))) + " "
		out += "\n"
	var held_note: String = _safe_str(data.get("held_line_note"))
	if held_note != "":
		out += "  " + Utils.bb_hint(Utils.bb_badge("White Peace — held line", _TONE_NEAR), held_note) + "\n"
	return out


func _peace_manner_bbcode(data: Dictionary) -> String:
	var manner_lines = data.get("manner_lines", [])
	if not (manner_lines is Array) or (manner_lines as Array).size() == 0:
		return ""
	var badges = data.get("manner_badges", [])
	var kind_by_court: Dictionary = {}
	if badges is Array:
		for b in badges:
			if b is Dictionary:
				kind_by_court[_safe_str(b.get("court"))] = _safe_str(b.get("manner"))
	var out: String = ""
	var label_row: String = ""
	for ml in manner_lines:
		if not (ml is Dictionary) or _safe_str(ml.get("line")) == "":
			continue
		var court: String = _safe_str(ml.get("court"))
		var line: String = Utils.humanize_nation_keys_in_text(_safe_str(ml.get("line")))
		if not kind_by_court.has(court):
			# no badge for this court (an older payload): its sentence, as it stood
			out += "[color=#e0c070]" + line.replace("[", "[lb]") + "[/color]\n"
			continue
		var kind: String = str(kind_by_court[court])
		label_row += Utils.bb_flag(court, 16) + Utils.bb_hint(
			Utils.bb_badge("%s: %s" % [Utils.display_nation_name(court), _peace_manner_label(kind)], _peace_manner_tone(kind)), line) + "  "
	if label_row != "":
		out += Utils.bb_glyph("envoy", 16, Utils.COLOR_GOLD) + " " + Utils.bb_hint("[b]Each court's peace[/b]", "What kind of peace each court would sign.") + "  " + label_row + "\n"
	return out


func _peace_revanche_bbcode(data: Dictionary) -> String:
	var line: String = _safe_str(data.get("revanche_line"))
	if line == "":
		return ""
	var stands: bool = line.begins_with("Revanche stands")
	var head: String = line.split(":")[0].strip_edges()
	return Utils.bb_glyph("war", 16, Utils.COLOR_GOLD) + " " + Utils.bb_hint(
		Utils.bb_badge(head, _TONE_SHORT if stands else Utils.COLOR_CHIP_BG_NAVY), Utils.humanize_nation_keys_in_text(line)) + "\n"


func _peace_terms_bbcode(data: Dictionary) -> String:
	var review = data.get("review_sections", {})
	var sections = review.get("sections", {}) if review is Dictionary else {}
	var terms = sections.get("terms", {}) if sections is Dictionary else {}
	if not (terms is Dictionary):
		return ""
	var term_rows = terms.get("rows", [])
	if not (term_rows is Array) or (term_rows as Array).size() == 0:
		return ""
	var out: String = Utils.bb_glyph("letter", 16, Utils.COLOR_GOLD) + " [b]Terms[/b]\n"
	for term in term_rows:
		if not (term is Dictionary):
			continue
		var label: String = str(term.get("display_label", term.get("type_display", "Settlement term")))
		var role: String = str(term.get("role_display", term.get("role", "")))
		if role != "":
			label = role + ": " + label
		out += "    " + Utils.bb_glyph(_peace_term_glyph(label), 16, Utils.COLOR_GOLD) + " " + label + "\n"
	var overflow: int = int(terms.get("overflow_count", 0))
	if overflow > 0:
		out += "    [color=#" + Utils.COLOR_INFO + "]+%d more terms in the ledger[/color]\n" % overflow
	return out


func _peace_relation_text(row: Dictionary) -> String:
	var delta: int = int(row.get("relation_delta", 0))
	return ("%+d relation" % delta) if delta != 0 else ""


func _peace_table_bbcode(data: Dictionary) -> String:
	"""Allies, the ones left out and the warnings as ONE compact table (flag |
	stamp | note); each row's whole sentence is its hover."""
	var review = data.get("review_sections", {})
	var sections = review.get("sections", {}) if review is Dictionary else {}
	var rows: Array = []
	var allies = sections.get("allies", {}) if sections is Dictionary else {}
	if allies is Dictionary:
		var ally_rows = allies.get("rows", [])
		if ally_rows is Array:
			for row in ally_rows:
				if not (row is Dictionary):
					continue
				var nation: String = str(row.get("nation", "?"))
				var standing: String = str(row.get("standing_display", row.get("standing", "Standing").replace("_", " ").capitalize()))
				var stamps: Array = []
				var side_label: String = str(row.get("side_label", row.get("side", "")))
				if side_label != "":
					stamps.append(side_label)
				if bool(row.get("is_leader", false)):
					stamps.append("war leader")
				if bool(row.get("is_beneficiary", false)):
					stamps.append("rewarded")
				var stamp_cell: String = ""
				for st in stamps:
					stamp_cell += Utils.bb_tag(str(st), Utils.COLOR_CHIP_BG_NAVY) + " "
				rows.append([_peace_nation_cell(nation), stamp_cell, standing])
		var overflow: int = int(allies.get("overflow_count", 0)) if allies is Dictionary else 0
		if overflow > 0:
			rows.append(["", "", "+%d more participants in the ledger" % overflow])
	var left_out = data.get("shut_out_forecast", [])
	if left_out is Array:
		for row in left_out:
			if not (row is Dictionary):
				continue
			var sentence: String = _safe_str(row.get("display"))
			if sentence == "":
				continue
			var figure: String = _peace_relation_text(row)
			if figure == "":
				figure = sentence
			rows.append([_peace_nation_cell(_safe_str(row.get("nation"))),
				Utils.bb_hint(Utils.bb_tag("Left out", _TONE_SHORT), sentence),
				Utils.bb_hint(figure, sentence)])
	var ally_lines = data.get("ally_standing_forecast", [])
	if ally_lines is Array:
		for row in ally_lines:
			if not (row is Dictionary):
				continue
			var ally_sentence: String = _safe_str(row.get("display"))
			if ally_sentence == "":
				continue
			var rewarded: bool = _safe_str(row.get("kind")) == "rewarded"
			var ally_figure: String = _peace_relation_text(row)
			if ally_figure == "":
				ally_figure = "war goes on" if not rewarded else "thanks us"
			rows.append([_peace_nation_cell(_safe_str(row.get("nation"))),
				Utils.bb_hint(Utils.bb_tag("Rewarded" if rewarded else "Fights on", _TONE_CARRIES if rewarded else Utils.COLOR_CHIP_BG_NAVY), ally_sentence),
				Utils.bb_hint(ally_figure, ally_sentence)])
	var warnings = sections.get("warnings", {}) if sections is Dictionary else {}
	if warnings is Dictionary:
		var inline_warns = warnings.get("inline", [])
		if inline_warns is Array:
			for warning in inline_warns:
				if not (warning is Dictionary):
					continue
				var hard: bool = str(warning.get("severity", "WARNING")) == "HARD_STOP"
				var label: String = str(warning.get("code_display", warning.get("code", "Concern").replace("_", " ").capitalize()))
				var detail: String = str(warning.get("detail", ""))
				rows.append(["", Utils.bb_tag("Hard stop" if hard else "Warning", _TONE_SHORT if hard else _TONE_NEAR),
					Utils.bb_hint(label, detail)])
		var overflow_warns = warnings.get("overflow", []) if warnings is Dictionary else []
		if overflow_warns is Array and (overflow_warns as Array).size() > 0:
			rows.append(["", "", "+%d more warnings in the ledger" % (overflow_warns as Array).size()])
	if rows.is_empty():
		return ""
	return Utils.bb_table(["Court", "Stamp", "Note"], rows, [], [3, 3, 6]) + "\n"


func _build_peace_bbcode(data: Dictionary) -> String:
	"""Session UI-6 (F16): "The peace" - what the treaty titles (chips), the held
	line (a badge), the manner per court (badges), the Revanche (a badge), the
	terms (a glyph list) and the allies / left out / warnings table. Every long
	sentence is a hover (`Utils.bb_hint`); '' when the draft says none of it."""
	var body: String = ""
	body += _peace_titles_bbcode(data)
	body += _peace_manner_bbcode(data)
	body += _peace_revanche_bbcode(data)
	body += _peace_terms_bbcode(data)
	body += _peace_table_bbcode(data)
	if body.strip_edges() == "":
		return ""
	return Utils.bb_section("The peace") + body.rstrip("\n")


func _peace_card(bbcode: String) -> Control:
	"""The card the peace stands in: the court cards' well and a gilt hairline."""
	var card := PanelContainer.new()
	card.name = "PerCourtPeaceCard"
	card.mouse_filter = Control.MOUSE_FILTER_PASS
	var well := StyleBoxFlat.new()
	well.bg_color = Color(0, 0, 0, 0.22)
	well.border_color = Color(Utils.UI_GOLD, 0.32)
	well.set_border_width_all(1)
	well.content_margin_left = 1.0
	well.content_margin_right = 1.0
	well.content_margin_top = 1.0
	well.content_margin_bottom = 1.0
	card.add_theme_stylebox_override("panel", well)
	var label := _body_label(10.0, 8.0, 6.0, 6.0)
	label.name = "PerCourtPeace"
	label.text = Utils.humanize_nation_keys_in_text(bbcode)
	card.add_child(label)
	return card


func _build_settlement_counsel_below(data: Dictionary) -> String:
	"""F16: the table's narration and Talleyrand's advice, BELOW the table behind
	"▸ counsel" (Folded). On the page they stand in the head
	(`_build_settlement_table_preamble`), where they always stood."""
	if not Utils.explanations_folded():
		return ""
	var per_court = data.get("per_court_acceptance", [])
	if not (per_court is Array) or per_court.size() == 0:
		return ""
	var narration: String = _safe_str(data.get("multi_court_table_narration"))
	var advisory: String = _safe_str(data.get("targeted_posture_advisory"))
	# Session UI-5 (F16): the repeated head lines fold here too.
	var war_label: String = str(data.get("war_label", data.get("war_id", "Settlement")))
	var scope: String = str(data.get("coverage_scope_display", data.get("war_scope_display", "Settlement review")))
	var verdict_bb: String = ""
	var overall = data.get("overall_acceptance", {})
	if overall is Dictionary:
		var verdict_line: String = _safe_str(overall.get("carry_verdict_display"))
		if verdict_line != "":
			var carries: bool = bool(overall.get("carries", false))
			var vcolor: String = "80c080" if carries else _ALERT_HEX
			var vglyph: String = Utils.bb_glyph("medal", 18, "80c080") if carries else Utils.bb_glyph("threat", 18, _ALERT_HEX)
			verdict_bb = "%s [b][color=#%s]%s[/color][/b]\n" % [vglyph, vcolor, verdict_line]
	var covered_bb: String = _covered_enemies_line(data)
	var war_bb: String = "[color=#" + Utils.toned_hex("a0a0a8") + "]%s - %s[/color]\n" % [war_label, scope]
	var opened: bool = Utils.note_is_open(COUNSEL_NOTE_ID)
	var words: String = "▾ counsel" if opened else "▸ counsel"
	var bbcode: String = "[url=" + Utils.NOTE_META + COUNSEL_NOTE_ID + "][color=#" + Utils.COLOR_GOLD + "]" + words + "[/color][/url]\n"
	var figures: bool = _figures_first(data)
	var reading: String = _safe_str(data.get("talleyrand_text"))
	if figures:
		# Session UI-6: the ONE counsel fold - Talleyrand's reading has no fold of
		# its own; its first sentence is this link's hover.
		var cut: int = _first_sentence_end(reading)
		var first_words: String = reading if cut < 0 else reading.substr(0, cut)
		bbcode = "[url=" + Utils.NOTE_META + COUNSEL_NOTE_ID + "]" + Utils.bb_hint(
			"[color=#" + Utils.COLOR_GOLD + "]" + words + "[/color]", first_words) + "[/url]\n"
	if opened:
		bbcode += war_bb + covered_bb + verdict_bb
		if narration != "":
			bbcode += "[i][color=#c0c0c8]%s[/color][/i]\n" % narration
		if advisory != "":
			bbcode += "[i][color=#c0b080]\"%s\"[/color][/i]\n" % advisory
		if figures:
			# the words Folded took off the table's tail, and the reading whole
			if overall is Dictionary:
				var summary: String = _safe_str(overall.get("summary_display"))
				if summary != "":
					bbcode += "[b][color=#%s]%s[/color][/b]\n" % [_TEXT_CARRIES if bool(overall.get("carries", false)) else _TEXT_NEAR, summary]
			var carry_hint: String = _safe_str(data.get("propose_carry_hint"))
			if carry_hint != "":
				bbcode += "[color=#" + _TEXT_NEAR + "]▸ %s[/color]\n" % carry_hint
			if reading != "":
				bbcode += _quote_block(reading, "e0c070")
	return bbcode


func _on_option_selected(action: String):
	if _restaging:
		return   # row PW: one press at a time — the table is being restaged
	_play_decision_cue(str(current_data.get("type", "proposal_confirm")), action)
	_remember_scroll()
	if _stay_for_restage(action):
		choice_made.emit(action, current_data)
		return
	_clear_buttons()
	hide()
	choice_made.emit(action, current_data)

func _on_settlement_tier2_affordance(affordance: Dictionary):
	# Re-front Slice 2: a per-row dial / coverage affordance carries its own
	# structured params (scope / nation / war_id / draft_key). Emit the affordance
	# dict as the choice data so main.gd routes it through the structured
	# `action_params` dialogue path instead of options[] index matching.
	# Session UI-3: the restage re-mounts this same draft — the reader keeps
	# their place in the body.
	if _restaging:
		return   # row PW
	_remember_scroll()
	if _stay_for_restage(str(affordance.get("action", ""))):
		choice_made.emit(str(affordance.get("action", "")), affordance)
		return
	_clear_buttons()
	hide()
	choice_made.emit(str(affordance.get("action", "")), affordance)


# === Row PW "Plain Words" (November 18, 2026 — the first playtest) ===========
# "some screens bobble up and down … hasrher and more genrous sometime s do
# nothing". Every press on the peace table HID the window, sent the action,
# and showed the window again when the restage came back — at its full size,
# shrunk two frames later. To the player the table vanished and came back at
# another height on every press. THE TABLE NOW STAYS: a press that restages
# the same draft leaves the window where it stands (its buttons shut for the
# moment the answer takes) and the new words arrive in place
# (`show_dialogue` → `_hold_document`). A press that LEAVES the table (its
# safe exit, an action that is no settlement verb) closes it as before; and
# if the answer carries no restage (`restage_answered`), or none comes
# (RESTAGE_WAIT_SEC), the table goes — never a window left standing.

const RESTAGE_WAIT_SEC := 6.0
# the presses that restage the SAME table (the guided rows' verbs join them by
# their prefix: settlement_demand_* / settlement_offer_*)
const STAYS_THROUGH := [
	"settlement_dial_harsher", "settlement_dial_generous",
	"settlement_cover_add", "settlement_cover_drop", "settlement_focus_court",
	"submit_settlement_for_review", "return_to_settlement_terms",
]
var _restaging := false
var _restage_serial := 0
var _rail_rebuilds_in_place := false


func the_table_stays_through_a_press() -> bool:
	"""The seam (one line to reverse). Down (False): every press hides the
	table and the restage shows it again, as before."""
	return true


func _stay_for_restage(action: String) -> bool:
	if not the_table_stays_through_a_press() or not visible:
		return false
	if str(current_data.get("type", "")) != "settlement_confirm":
		return false
	# The review (PW-R21): by NAME. "Review and sign" and "Go back and change
	# the terms" restage the same table and did not begin with "settlement_":
	# they still hid it and showed it again (the bobble, on the flip the
	# player presses most). And an action that merely begins so is no promise
	# of a restage.
	if action == "" or action == _find_safe_exit_action() \
			or not (STAYS_THROUGH.has(action) or action.begins_with("settlement_demand_")
				or action.begins_with("settlement_offer_")):
		return false
	_restaging = true
	_restage_serial += 1
	_shut_buttons_for_the_moment()
	var serial := _restage_serial
	get_tree().create_timer(RESTAGE_WAIT_SEC).timeout.connect(func(): _restage_gave_none(serial))
	return true


func _shut_buttons_for_the_moment() -> void:
	"""The rail's buttons are shut (never removed: the row would fold and the
	window's foot jump) until the restage rebuilds them."""
	for child in button_container.get_children():
		for node in [child] + child.get_children():
			if node is BaseButton:
				(node as BaseButton).disabled = true


func is_restaging() -> bool:
	return _restaging


func restage_answered() -> void:
	"""main.gd's word that the press's answer has been handled. A restage has
	already cleared the flag (`show_dialogue`); an answer that brought none —
	the draft was signed, shut, or another surface was raised — closes the
	table now."""
	if _restaging:
		_restage_gave_none.call_deferred(_restage_serial)


func _restage_gave_none(serial: int) -> void:
	if not _restaging or serial != _restage_serial:
		return
	_restaging = false
	_clear_buttons()
	hide()


func _clear_buttons():
	# The per-court Demand / Ease / Drop buttons live inside the body's cards
	# now (rebuilt whole by `_render_per_court_table`, never stacked), so only
	# the primary rail is cleared here.
	for child in button_container.get_children():
		# Row PW: out of the layout NOW when the table stays through a press —
		# a queued button still stands in the rail until the frame ends, beside
		# the new ones (the per-court body's own rule, above).
		if _rail_rebuilds_in_place and not child.is_queued_for_deletion():
			button_container.remove_child(child)
		child.queue_free()

