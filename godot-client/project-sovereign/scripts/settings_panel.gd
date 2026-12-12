extends VBoxContainer
class_name SettingsPanel

# =============================================================================
# INK & IRON — Shared Settings surface (Main Menu pass, position 6)
# =============================================================================
# ONE settings component, embedded by BOTH the pause menu (its old code-built
# settings box promoted here) and the Main Menu's Settings view — so the two
# surfaces can never drift. Sections:
#   • INTERFACE — the global Interface Scale slider (UI-2 semantics: live-apply
#     every step, persist on drag end) + reset + hint
#   • SOUND     — Battle sounds toggle + the four bus volume sliders
#   • SMARTER PARSING — the player's own Anthropic API key (BYOK). Stored
#     locally in user://ui_settings.cfg, pushed to the player's OWN backend
#     (/config/llm), which checks it with Anthropic and sends hard phrasings
#     to Anthropic with it. An empty key reverts the backend to its launcher
#     configuration. C1 (the release build, Sept 23 2026): the copy says where
#     the key goes, and the status line says what the check found.
#   • SPOKEN ORDERS — the Voice-to-Text v1 hint (Road-to-EA position 8):
#     OS dictation (Win+H) into the command line. Display-only by design —
#     dictation types text; the SAME deterministic parser reads it (GR6).
#     Embedded STT (whisper.cpp) is deferred behind the ROADMAP row-8 re-open
#     condition (Round-0 tester usage).
#   • CREDITS   — the CC-BY obligations + courtesy lines
#
# The host applies scale itself (main.gd owns map compensation in-game; the
# menu applies content_scale_factor directly) via the ui_scale_changed signal —
# the same contract pause_menu.gd exposed before the promotion.
# Display-only (Golden Rule 6): nothing here reads or writes game state.
# =============================================================================

signal ui_scale_changed(value: float, persist: bool)
# UXR-1b (October 9, 2026): the panel asks its host to open the sizing card
# ("Preview with a sample…" — main_menu.gd / main.gd each hold a ScaleCard),
# and tells it a Reset layout happened (the terminal's footprint re-fits).
signal size_card_requested
signal layout_reset
# UXR-D1 (Pre-Deploy S9b): the panel re-themes the type sizes itself (the
# theme is global); the host refits its open surfaces on the live-refit road.
signal text_size_changed(value: float, persist: bool)
# UXR-D3 (Pre-Deploy S9b): HUD width changed; the campaign's host refits the
# HUD to the band (the menu has no HUD).
signal hud_width_changed(width: String)
# Session UI-3 (November 12, 2026): the very wide screen's map view changed;
# the campaign's host re-derives the map's boot view (the menu has no map).
signal wide_map_changed(mode: String)
# Session UI-5 (November 12, 2026): "Show first-open notes again" (the host asks
# the backend to clear the seen set) and Controls' "Help & Keys" button (the host
# opens the book). Both are the panel asking; the host acts.
signal first_open_reset_requested
signal help_requested

# Golden Rule 7: same origin as api_client.gd — one source, env-overridable.
var BACKEND_URL: String = Utils.backend_url()

# UXR-1b: the DISPLAY section's choices, by UiSettings key.
const _WINDOW_MODE_LABELS := {
	"maximized": "Maximized (the default)",
	"fullscreen": "Fullscreen",
	"borderless": "Borderless window",
	"windowed": "Windowed",
}
# Session UI-4 (November 12, 2026): the choices are short names (the interim
# readers: "long dropdown labels", "clumsy"); what each does is the row's hint,
# which already named every choice — no meaning moved off the page.
const _HUD_WIDTH_LABELS := {
	"auto": "Auto (the default)",
	"full": "Full",
	"16:9": "16:9 band",
	"centred": "Centred",
}
const _BODY_FONT_LABELS := {
	"garamond": "Garamond (the default)",
	"plain": "Plain (Source Sans)",
}
# Session UI-3 (November 12, 2026): the two new choices, by UiSettings key.
const _WIDE_MAP_LABELS := {
	"fill": "Fills the width (the default)",
	"sheet": "The whole sheet",
}
const _EXPLANATION_LABELS := {
	"folded": "Folded (the default)",
	"page": "On the page",
}
# Row BA (BA-1, November 14, 2026): how a battle plays on the tableau.
const _BATTLE_SCENES_LABELS := {
	"acts": "In acts (the default)",
	"brief": "Brief always",
	"final": "Final frame only",
}
# Row BA (BA-5, November 17, 2026): how fast a battle's acts play.
const _BATTLE_SPEED_LABELS := {
	"x1": "At their own pace (the default)",
	"x2": "Twice as fast",
}

# Session UI-6: FOLDED, a short choice is a segmented control (a row of gilt
# toggle buttons, one pressed) beside its dropdown, which steps aside; On the
# page the dropdown stands exactly as it always did. Short names, by UiSettings key.
# The interim blind reading (November 13): with every four-way choice a row of
# four buttons the tab read as "a long wall of toggles and segmented buttons"
# (6 / 6 / 7, against UI-5's 7 / 7 / 7 with drop-downs) — so a segmented control
# is for a choice of up to three; window, HUD width and tooltip delay keep their
# drop-downs folded too.
const _SEGMENT_MAX_CHOICES := 3
const _SEGMENT_LABELS := {
	"maximized": "Maximized", "fullscreen": "Fullscreen", "borderless": "Borderless",
	"windowed": "Windowed",
	"auto": "Auto", "full": "Full", "16:9": "16:9", "centred": "Centred",
	"garamond": "Garamond", "plain": "Plain",
	"fill": "Fills width", "sheet": "Whole sheet",
	"folded": "Folded", "page": "On the page",
	"play": "Play", "quiet": "Quieter", "mute": "Mute",
	"standard": "Standard", "red_green": "Red-green safe",
	"instant": "Instant", "short": "Short", "normal": "Normal", "long": "Long",
	"acts": "In acts", "brief": "Brief", "final": "Final frame",
	"x1": "×1", "x2": "×2",
}
# Session UI-6: FOLDED, a card joins the one before it (fewer boxes); On the page
# every card stands as it did. follower title -> leader title; the leader's
# heading takes a plainer name while merged.
const _MERGES := {
	"Map & HUD": "Window", "Accessibility": "Scale & type",
	"Behaviour": "Levels", "Help": "Keys",
}
const _MERGE_TITLES := {
	"Window": "Window & map", "Scale & type": "Interface",
	"Levels": "Levels & switches", "Keys": "Keys & help",
}
var _segments: Array = []        # {option, row, buttons}
var _card_nodes: Dictionary = {}  # title -> {panel, box, heading, title, moved}
var _next_marshal_toggle: CheckButton = null
var _confirm_orders_toggle: CheckButton = null   # row PW: ask before every order
var _play_moves_toggle: CheckButton = null       # row PW part 2: the enemy's moves on the map
var _every_system_toggle: CheckButton = null     # row FUN, FUN-4: show every system from the first turn
var _readback_toggle: CheckButton = null

var _scale_dragging := false
var _scale_slider: HSlider
var _scale_value: Label
var _text_dragging := false
var _text_slider: HSlider
var _text_value: Label
var _fit_button: Button
var _window_mode: OptionButton
var _window_size: OptionButton
var _window_size_row: HBoxContainer
var _body_font: OptionButton
var _hud_width: OptionButton
var _wide_map: OptionButton = null
var _explanations: OptionButton = null
var _battle_scenes: OptionButton = null   # row BA: In acts / Brief always / Final frame only
var _battle_speed: OptionButton = null    # row BA, BA-5: the acts at their own pace / twice as fast
# Session UI-3: each explanation hint and the control it explains — folded, the
# hint is that control's hover (and an ⓘ ends its row); On the page it prints.
var _hints: Array = []
# The CONTROLS section's key list is reference, not explanation: never folded.
var _hints_fold := true
var _motion_toggle: CheckButton = null
var _contrast_toggle: CheckButton
var _volume_sliders: Dictionary = {}   # bus name -> HSlider
var _battle_toggle: CheckButton
# Session UI-5: the rest of Sound, the new Display / Orders / Controls rows.
const _BUS_LABELS := {
	"Master": "Master", "Music": "Music", "SFX": "Effects", "UI": "Interface",
	"Ambience": "Ambience",
}
const _BACKGROUND_LABELS := {"play": "Play", "quiet": "Quieter", "mute": "Mute"}
const _COLOUR_VISION_LABELS := {"standard": "Standard", "red_green": "Red-green safe"}
const _TOOLTIP_DELAY_LABELS := {
	"instant": "Instant", "short": "Short", "normal": "Normal", "long": "Long",
}
var _hover_toggle: CheckButton = null
var _typing_toggle: CheckButton = null
var _rests_toggle: CheckButton = null
var _background_option: OptionButton = null
var _colour_vision: OptionButton = null
var _tooltip_delay: OptionButton = null
var _edge_toggle: CheckButton = null
var _idle_toggle: CheckButton = null
var _first_open_btn: Button = null
var _now_label: Label = null
var _room_fold_btn: Button = null
var _room_box: VBoxContainer = null
var _room_scroll: ScrollContainer = null
var _room_list: VBoxContainer = null
var _room_filled := false
var _remap_buttons: Dictionary = {}   # action -> Button
var _remap_notes: Dictionary = {}     # action -> Label
var _capturing := ""
# F28: each tab's options stand in titled cards. `_begin_card(title)` notes where
# the next control lands; `_paginate` wraps the run in a card AFTER the build, so
# `_add_hint` still sees the control it follows as `prev` (the fold pin).
var _card_starts: Array = []
var _key_edit: LineEdit
# UXR3-68 / 69 (Pre-Deploy S12): honest availability — Connect needs a key on
# the line, Disconnect a key connected.
var _connect_btn: Button
var _disconnect_btn: Button
const CONNECT_TIP_OFF := "Paste an Anthropic API key above first"
const DISCONNECT_TIP_OFF := "No key is connected"
var _parser_status: Label
var _http: HTTPRequest
var _http_busy := false


func _ready() -> void:
	add_theme_constant_override("separation", 6)
	_build_display_section()
	_build_interface_section()
	_build_sound_section()
	_build_parser_section()
	_build_voice_section()
	_build_controls_section()
	_build_credits_section()
	_dress_switches()
	_paginate()
	_refresh_new_controls()
	_snap_whole_rows.call_deferred()
	_http = HTTPRequest.new()
	_http.timeout = 6.0
	add_child(_http)
	_http.request_completed.connect(_on_http_completed)


const _TOGGLE_ON := "res://assets/ui/icons/toggle_on.svg"
const _TOGGLE_OFF := "res://assets/ui/icons/toggle_off.svg"
# Session UI-4 (November 12, 2026): the seven tabs, in the order the builders
# add their sections (each section's header starts a page). The words of every
# section's heading stay on its page; the tab is the short name.
# Session UI-4, after the first full shoot: a thin section joins the page before
# it (DISPLAY's three rows alone left the panel an empty box; SPOKEN ORDERS is two
# hints) — every section keeps its own heading on the page.
const _JOIN_PREVIOUS := ["INTERFACE", "SPOKEN ORDERS"]
const _TAB_NAMES := ["DISPLAY", "SOUND", "ORDERS", "CONTROLS", "CREDITS"]
# The open tab is remembered for the session (the panel is rebuilt per host).
static var _remembered_tab := 0
var _pages: Array = []
var _tabs: Array = []
var _tab_row: Control = null
var _tab_repeats: Array = []   # Session UI-6: headings (and their rules) that repeat a tab's name


func _dress_switches() -> void:
	"""Session UI-4: the readers could not tell High contrast from Reduce motion
	by their switches. Every CheckButton gets a drawn switch — a gilt track with
	the knob at the right when on, a dark grey-rimmed track with the knob at the
	left when off. Guarded: the icons import after the lead's run."""
	if not (ResourceLoader.exists(_TOGGLE_ON) and ResourceLoader.exists(_TOGGLE_OFF)):
		return
	var on_icon: Texture2D = load(_TOGGLE_ON)
	var off_icon: Texture2D = load(_TOGGLE_OFF)
	for node in _all_check_buttons(self):
		for item in ["checked", "checked_mirrored"]:
			node.add_theme_icon_override(item, on_icon)
		for item in ["unchecked", "unchecked_mirrored"]:
			node.add_theme_icon_override(item, off_icon)
		node.add_theme_icon_override("checked_disabled", on_icon)
		node.add_theme_icon_override("unchecked_disabled", off_icon)


func _all_check_buttons(root: Node) -> Array:
	var found: Array = []
	for child in root.get_children():
		if child is CheckButton:
			found.append(child)
		found.append_array(_all_check_buttons(child))
	return found


func _paginate() -> void:
	"""Session UI-4: the long scroll becomes tabs. Every builder has run as it
	always did; now each header (and what follows it) moves into its own page
	and a tab row above shows one page at a time."""
	var kids: Array = get_children()
	for start in _card_starts:
		var at: int = int(start["index"])
		if at >= 0 and at < kids.size():
			(kids[at] as Node).set_meta("card_title", str(start["title"]))
	var page: VBoxContainer = null
	var card_box: VBoxContainer = null
	var section := ""
	var mark_rule := false
	for child in kids:
		if mark_rule:
			mark_rule = false
			if child is HSeparator:
				_tab_repeats.append(child)
		if child.has_meta("settings_header"):
			card_box = null   # a heading stands on the page, never inside a card
			section = str((child as Label).text)
			if not (page != null and section in _JOIN_PREVIOUS):
				page = VBoxContainer.new()
				page.add_theme_constant_override("separation", 6)
				page.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				_pages.append(page)
			# UI-6: a header that only repeats its tab's name steps aside while the
			# tabs show (the tab says it); On the page, the tab row gone, it stands
			# as authored — the final page census found DISPLAY / SOUND / CONTROLS /
			# CREDITS missing there when the header (and its rule) were freed
			var tab_at: int = _pages.size() - 1
			if tab_at < _TAB_NAMES.size() and _same_words(section, str(_TAB_NAMES[tab_at])) \
					and not section in _JOIN_PREVIOUS:
				_tab_repeats.append(child)
				mark_rule = true
		if page == null:
			continue
		remove_child(child)
		if child.has_meta("card_title"):
			card_box = _make_card(page, str(child.get_meta("card_title")))
			_card_nodes[str(child.get_meta("card_title"))]["section"] = section
		if card_box != null:
			card_box.add_child(child)
		else:
			page.add_child(child)
	var row := HFlowContainer.new()
	row.name = "SettingsTabs"
	_tab_row = row
	row.add_theme_constant_override("h_separation", 4)
	row.add_theme_constant_override("v_separation", 2)
	add_child(row)
	var styles: Dictionary = Utils.tab_styles(12.0, 6.0)
	for i in range(_pages.size()):
		var tab := Button.new()
		tab.text = _TAB_NAMES[i] if i < _TAB_NAMES.size() else "MORE"
		tab.name = "Tab" + tab.text.capitalize()
		tab.focus_mode = Control.FOCUS_NONE
		Utils.dress_tab(tab, styles)
		tab.pressed.connect(_show_tab.bind(i))
		row.add_child(tab)
		_tabs.append(tab)
		add_child(_pages[i])
	_show_tab(clampi(_remembered_tab, 0, maxi(_pages.size() - 1, 0)))


func _same_words(a: String, b: String) -> bool:
	return a.strip_edges().to_lower() == b.strip_edges().to_lower()


func _begin_card(title: String) -> void:
	"""F28: the next control added starts a titled card (see `_card_starts`)."""
	_card_starts.append({"index": get_child_count(), "title": title})


func _make_card(page: VBoxContainer, title: String) -> VBoxContainer:
	var card := PanelContainer.new()
	card.name = "Card" + title.replace(" ", "").replace("&", "And")
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	card.add_theme_stylebox_override("panel", Utils.gilt_frame(
			Color(0.06, 0.07, 0.11, 0.55), Color(Utils.UI_GOLD, 0.5), Utils.FRAME_HAIRLINE, 10.0))
	page.add_child(card)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 6)
	card.add_child(box)
	var heading := Label.new()
	heading.text = title
	heading.theme_type_variation = &"HudTitle"
	heading.add_theme_color_override("font_color", Utils.UI_GOLD)
	box.add_child(heading)
	_card_nodes[title] = {"panel": card, "box": box, "heading": heading, "title": title, "moved": []}
	return box


func _apply_card_merge() -> void:
	"""Session UI-6: folded, a follower card's controls move into its leader's box
	and its own card hides; On the page they move back, in order, and every
	heading reads as before. Idempotent."""
	var merged := Utils.explanations_folded()
	for follower_title in _MERGES:
		var leader: Dictionary = _card_nodes.get(_MERGES[follower_title], {})
		var follower: Dictionary = _card_nodes.get(follower_title, {})
		if leader.is_empty() or follower.is_empty():
			continue
		var lbox: VBoxContainer = leader["box"]
		var fbox: VBoxContainer = follower["box"]
		var moved: Array = follower["moved"]
		if merged and moved.is_empty():
			var kids: Array = fbox.get_children()
			for i in range(1, kids.size()):
				moved.append(kids[i])
			for node in moved:
				(node as Node).reparent(lbox, false)
			(follower["panel"] as Control).visible = false
		elif not merged and not moved.is_empty():
			for node in moved:
				if is_instance_valid(node):
					(node as Node).reparent(fbox, false)
			moved.clear()
			(follower["panel"] as Control).visible = true
		var heading: Label = leader["heading"]
		heading.text = str(_MERGE_TITLES.get(leader["title"], leader["title"])) if merged else str(leader["title"])
	# UI-6: a card title that repeats the section header right above it is hidden
	for key in _card_nodes:
		var node: Dictionary = _card_nodes[key]
		var h: Label = node["heading"]
		h.visible = not _same_words(h.text, str(node.get("section", "")))


func _add_segments(row: HBoxContainer, option: OptionButton, keys: Array, default_key: String = "") -> void:
	"""Session UI-6: the segmented twin of `option`, its buttons direct children
	of the row (so the row's hint is their hover too). Pressing one selects the
	same item and fires the dropdown's own handler. A choice of more than
	_SEGMENT_MAX_CHOICES keeps its dropdown (no segments)."""
	if keys.size() > _SEGMENT_MAX_CHOICES:
		return
	var group := ButtonGroup.new()
	var buttons: Array = []
	var styles: Dictionary = _segment_styles()
	row.add_theme_constant_override("separation", 6)
	for i in range(keys.size()):
		var key: String = str(keys[i])
		var b := Button.new()
		b.name = "Segment_" + key.replace(":", "x")
		b.text = str(_SEGMENT_LABELS.get(key, key))
		b.toggle_mode = true
		b.button_group = group
		b.clip_text = true
		b.focus_mode = Control.FOCUS_NONE
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.custom_minimum_size = Vector2(0, 30)
		if key == default_key:
			b.tooltip_text = "The default choice"
		for state in ["normal", "hover", "pressed", "hover_pressed", "disabled", "focus"]:
			b.add_theme_stylebox_override(state, styles[state])
		b.pressed.connect(_on_segment_pressed.bind(option, i))
		row.add_child(b)
		buttons.append(b)
	_segments.append({"option": option, "row": row, "buttons": buttons})


func _segment_styles() -> Dictionary:
	var out: Dictionary = {}
	var base := StyleBoxFlat.new()
	base.bg_color = Color(0.06, 0.07, 0.11, 0.55)
	base.border_color = Color(Utils.UI_GOLD, 0.35)
	var hover: StyleBoxFlat = base.duplicate()
	hover.bg_color = Color(Utils.UI_GOLD, 0.10)
	var active: StyleBoxFlat = base.duplicate()
	active.bg_color = Color(Utils.UI_GOLD, 0.28)
	active.border_color = Utils.UI_GOLD_BRIGHT
	for box in [base, hover, active]:
		var flat: StyleBoxFlat = box
		flat.set_border_width_all(1)
		flat.set_corner_radius_all(4)
		flat.content_margin_left = 8
		flat.content_margin_right = 8
		flat.content_margin_top = 4
		flat.content_margin_bottom = 4
	out["normal"] = base
	out["hover"] = hover
	out["pressed"] = active
	out["hover_pressed"] = active
	out["disabled"] = base
	out["focus"] = StyleBoxEmpty.new()
	return out


func _on_segment_pressed(option: OptionButton, index: int) -> void:
	if option == null or option.selected == index:
		_sync_segments()
		return
	option.select(index)
	option.item_selected.emit(index)
	_sync_segments()


func _sync_segments() -> void:
	"""Folded: the segments show and the dropdown steps aside; On the page the
	dropdown stands alone. The pressed segment follows the dropdown."""
	var folded := Utils.explanations_folded()
	for entry in _segments:
		var option: OptionButton = entry["option"]
		if not is_instance_valid(option):
			continue
		option.visible = not folded
		var buttons: Array = entry["buttons"]
		for i in range(buttons.size()):
			var b: Button = buttons[i]
			b.visible = folded
			b.set_pressed_no_signal(i == option.selected)
			var ink: Color = Utils.UI_GOLD_BRIGHT if i == option.selected else Utils.toned(Utils.UI_TEXT_DIM)
			b.add_theme_color_override("font_color", ink)
			b.add_theme_color_override("font_hover_color", Utils.UI_GOLD_BRIGHT)
			b.add_theme_color_override("font_pressed_color", Utils.UI_GOLD_BRIGHT)
			b.add_theme_color_override("font_hover_pressed_color", Utils.UI_GOLD_BRIGHT)


func _snap_whole_rows() -> void:
	"""Session UI-6: the host's scroll comes to rest on a whole row."""
	if is_inside_tree():
		Utils.keep_whole_lines(self)


func _show_tab(index: int) -> void:
	_remembered_tab = index
	if _capturing != "":
		_capturing = ""   # UI-5 review: a tab change drops an armed key capture
		_refresh_new_controls()
	# Session UI-4: the tabs fold the panel the way an explanation folds — On the
	# page every section stands, one under another, and the tab row steps aside
	# (the switch restores every word: the page check found 500 words a tab away)
	_apply_card_merge()
	_sync_segments()
	var paged := Utils.explanations_folded()
	if _tab_row != null:
		_tab_row.visible = paged
	for node in _tab_repeats:
		if is_instance_valid(node):
			(node as Control).visible = not paged
	var styles: Dictionary = Utils.tab_styles(12.0, 6.0)
	for i in range(_pages.size()):
		(_pages[i] as Control).visible = (i == index) or not paged
		var tab: Button = _tabs[i]
		Utils.tint_tab(tab, i == index)
		Utils.mark_active_tab(tab, i == index, styles["active"])


func refresh() -> void:
	"""Re-sync every control from the persisted settings + backend state.
	Hosts call this on open — the command-window Text Size buttons write the
	same UiSettings scale, so re-reading keeps the slider honest."""
	if _scale_slider:
		_scale_slider.set_value_no_signal(UiSettings.get_ui_scale())
		_update_scale_value_label(UiSettings.get_ui_scale())
	if _text_slider:
		_text_slider.set_value_no_signal(UiSettings.get_text_size())
		_update_text_value_label(UiSettings.get_text_size())
	_refresh_display_controls()
	for bus_name in _volume_sliders:
		_volume_sliders[bus_name].set_value_no_signal(AudioManager.get_bus_volume(bus_name))
	if _battle_toggle:
		_battle_toggle.set_pressed_no_signal(UiSettings.get_battle_sfx())
	if _key_edit:
		_key_edit.text = ""
		_key_edit.placeholder_text = _key_placeholder()
	_show_stored_parser_state()
	_fetch_parser_status()
	_capturing = ""
	_refresh_new_controls()


# ── DISPLAY (UXR-1b) ────────────────────────────────────────────────────────

func _build_display_section() -> void:
	_add_header("DISPLAY")
	_begin_card("Window")
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	var lbl := Label.new()
	lbl.text = "Window"
	lbl.theme_type_variation = &"Caption"
	lbl.custom_minimum_size.x = 72
	row.add_child(lbl)
	_window_mode = OptionButton.new()
	_window_mode.name = "WindowModeOption"
	for i in range(UiSettings.WINDOW_MODES.size()):
		var mode: String = UiSettings.WINDOW_MODES[i]
		_window_mode.add_item(str(_WINDOW_MODE_LABELS.get(mode, mode)), i)
	_window_mode.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_window_mode.item_selected.connect(_on_window_mode_selected)
	row.add_child(_window_mode)
	_add_segments(row, _window_mode, UiSettings.WINDOW_MODES, UiSettings.DEFAULT_WINDOW_MODE)
	add_child(row)

	_window_size_row = HBoxContainer.new()
	_window_size_row.add_theme_constant_override("separation", 10)
	var size_lbl := Label.new()
	size_lbl.text = "Size"
	size_lbl.theme_type_variation = &"Caption"
	size_lbl.custom_minimum_size.x = 72
	_window_size_row.add_child(size_lbl)
	_window_size = OptionButton.new()
	_window_size.name = "WindowSizeOption"
	_window_size.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_window_size.item_selected.connect(_on_window_size_selected)
	_window_size_row.add_child(_window_size)
	add_child(_window_size_row)
	_begin_card("Map & HUD")
	# UXR-D3: HUD width — Full, or the HUD confined to a central band.
	var hud_row := HBoxContainer.new()
	hud_row.add_theme_constant_override("separation", 10)
	var hud_lbl := Label.new()
	hud_lbl.text = "HUD width"
	hud_lbl.theme_type_variation = &"Caption"
	hud_lbl.custom_minimum_size.x = 72
	hud_row.add_child(hud_lbl)
	_hud_width = OptionButton.new()
	_hud_width.name = "HudWidthOption"
	for i in range(UiSettings.HUD_WIDTHS.size()):
		var width_key: String = UiSettings.HUD_WIDTHS[i]
		_hud_width.add_item(str(_HUD_WIDTH_LABELS.get(width_key, width_key)), i)
	_hud_width.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_hud_width.item_selected.connect(_on_hud_width_selected)
	hud_row.add_child(_hud_width)
	_add_segments(hud_row, _hud_width, UiSettings.HUD_WIDTHS, UiSettings.DEFAULT_HUD_WIDTH)
	add_child(hud_row)
	_add_hint("Maximized is the game's own boot. Fullscreen takes the whole screen; "
		+ "a borderless window fills it without a frame; Windowed uses the size "
		+ "chosen above, centred. On a very wide screen, HUD width: Auto stands the "
		+ "command window, the notices, the top bar and the war panel at the screen's "
		+ "edges while the map fills the width (in a 16:9 band while it shows the whole "
		+ "sheet); 16:9 keeps them in that band; Centred gathers them into the middle "
		+ "2560 px while the map stays full width.")
	# Session UI-3 (November 12, 2026): the very wide screen's map — filling the
	# width (the default) or the whole sheet on the desk, as before.
	var wide_row := HBoxContainer.new()
	wide_row.add_theme_constant_override("separation", 10)
	var wide_lbl := Label.new()
	wide_lbl.text = "Wide map"
	wide_lbl.theme_type_variation = &"Caption"
	wide_lbl.custom_minimum_size.x = 72
	wide_row.add_child(wide_lbl)
	_wide_map = OptionButton.new()
	_wide_map.name = "WideMapOption"
	for i in range(UiSettings.WIDE_MAPS.size()):
		var wide_key: String = UiSettings.WIDE_MAPS[i]
		_wide_map.add_item(str(_WIDE_MAP_LABELS.get(wide_key, wide_key)), i)
	_wide_map.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_wide_map.item_selected.connect(_on_wide_map_selected)
	wide_row.add_child(_wide_map)
	_add_segments(wide_row, _wide_map, UiSettings.WIDE_MAPS, UiSettings.DEFAULT_WIDE_MAP)
	add_child(wide_row)
	_add_hint("On a very wide screen (32:9) the map opens filling the width — the "
		+ "Home button shows the whole sheet and back. The whole sheet opens it on "
		+ "its desk, as before. An ordinary screen always shows the whole sheet.")
	# Session UI-5: the map scrolls when the cursor rests on a screen edge (off by
	# default - the HUD sits at the edges).
	_edge_toggle = CheckButton.new()
	_edge_toggle.name = "EdgeScrollToggle"
	_edge_toggle.text = "Edge scrolling"
	_edge_toggle.button_pressed = UiSettings.get_edge_scroll()
	_edge_toggle.toggled.connect(func(on: bool): UiSettings.set_edge_scroll(on))
	add_child(_edge_toggle)
	_add_hint("Edge scrolling pans the map while the cursor rests on a screen edge.")
	_refresh_display_controls()


func _refresh_display_controls() -> void:
	if _window_mode == null:
		return
	var mode := UiSettings.get_window_mode()
	_window_mode.select(maxi(UiSettings.WINDOW_MODES.find(mode), 0))
	# The size choices that fit THIS screen (the label names the native size).
	var screen := DisplayServer.screen_get_size(DisplayServer.window_get_current_screen())
	_window_size.clear()
	var choices: Array = Utils.window_size_choices(screen)
	var stored := UiSettings.get_window_size()
	var selected := 0
	for i in range(choices.size()):
		var choice: String = str(choices[i])
		var label := choice
		if choice == "native":
			label = "This screen (%dx%d)" % [screen.x, screen.y]
		_window_size.add_item(label, i)
		_window_size.set_item_metadata(i, choice)
		if choice == stored:
			selected = i
	_window_size.select(selected)
	_window_size_row.visible = mode == "windowed"
	if _body_font != null:
		_body_font.select(maxi(UiSettings.BODY_FONTS.find(UiSettings.get_body_font()), 0))
	if _hud_width != null:
		_hud_width.select(maxi(UiSettings.HUD_WIDTHS.find(UiSettings.get_hud_width()), 0))
	if _wide_map != null:
		_wide_map.select(maxi(UiSettings.WIDE_MAPS.find(UiSettings.get_wide_map()), 0))
	if _explanations != null:
		_explanations.select(maxi(UiSettings.EXPLANATIONS.find(UiSettings.get_explanations()), 0))
	if _battle_scenes != null:
		_battle_scenes.select(maxi(UiSettings.BATTLE_SCENES.find(UiSettings.get_battle_scenes()), 0))
	if _battle_speed != null:      # BA-5: the table's own switch may have written it since
		_battle_speed.select(maxi(UiSettings.BATTLE_SPEEDS.find(UiSettings.get_battle_speed()), 0))
	if _contrast_toggle != null:
		_contrast_toggle.set_pressed_no_signal(UiSettings.get_high_contrast())
	if _motion_toggle != null:
		_motion_toggle.set_pressed_no_signal(UiSettings.get_reduce_motion())
	if _fit_button != null:
		_fit_button.text = "Size for this screen (%d%%)" % int(round(UiSettings.derive_default_ui_scale() * 100.0))
	_sync_segments()


func _on_window_mode_selected(index: int) -> void:
	var mode: String = UiSettings.WINDOW_MODES[clampi(index, 0, UiSettings.WINDOW_MODES.size() - 1)]
	UiSettings.set_window_mode(mode)
	_window_size_row.visible = mode == "windowed"
	Utils.apply_window_settings(get_window())


func _on_hud_width_selected(index: int) -> void:
	var width: String = UiSettings.HUD_WIDTHS[clampi(index, 0, UiSettings.HUD_WIDTHS.size() - 1)]
	UiSettings.set_hud_width(width)
	hud_width_changed.emit(width)


func _on_wide_map_selected(index: int) -> void:
	var mode: String = UiSettings.WIDE_MAPS[clampi(index, 0, UiSettings.WIDE_MAPS.size() - 1)]
	UiSettings.set_wide_map(mode)
	wide_map_changed.emit(mode)


func _on_battle_scenes_selected(index: int) -> void:
	"""Row BA: In acts / Brief always / Final frame only — read by the tableau
	each time a battle opens (`BattleActs.mode`)."""
	UiSettings.set_battle_scenes(
		str(UiSettings.BATTLE_SCENES[clampi(index, 0, UiSettings.BATTLE_SCENES.size() - 1)]))


func _on_battle_speed_selected(index: int) -> void:
	"""Row BA, BA-5: the acts at their own pace or twice as fast — read by the
	tableau each time a battle's acts begin (`BattleActs.speed`)."""
	UiSettings.set_battle_speed(
		str(UiSettings.BATTLE_SPEEDS[clampi(index, 0, UiSettings.BATTLE_SPEEDS.size() - 1)]))


func _on_explanations_selected(index: int) -> void:
	"""Session UI-3: the switch. Every page that carries a fold re-renders in
	place (its registered re-render, cached data, scroll kept) and this
	panel's own hints flip between the page and their controls' hovers."""
	var mode: String = UiSettings.EXPLANATIONS[clampi(index, 0, UiSettings.EXPLANATIONS.size() - 1)]
	UiSettings.set_explanations(mode)
	_apply_hints()
	_show_tab(_remembered_tab)   # Session UI-4: the tabs fold and unfold with the switch
	Utils.notify_explanations_changed()


func _on_window_size_selected(index: int) -> void:
	var choice := str(_window_size.get_item_metadata(index))
	UiSettings.set_window_size(choice)
	Utils.apply_window_settings(get_window())


# ── INTERFACE ───────────────────────────────────────────────────────────────

func _build_interface_section() -> void:
	_add_header("INTERFACE")
	_begin_card("Scale & type")
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	# The lead's frame reading (Session UI-6, November 13): with the card title
	# that repeated its section dropped, the slider stood unnamed — it says
	# what it scales, as "Text size" below it does.
	var scale_lbl := Label.new()
	scale_lbl.text = "Interface scale"
	scale_lbl.theme_type_variation = &"Caption"
	scale_lbl.custom_minimum_size.x = 72
	row.add_child(scale_lbl)
	_scale_slider = HSlider.new()
	_scale_slider.min_value = UiSettings.MIN_UI_SCALE
	_scale_slider.max_value = UiSettings.MAX_UI_SCALE
	_scale_slider.step = UiSettings.UI_SCALE_STEP
	_scale_slider.custom_minimum_size = Vector2(180, 0)
	_scale_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_scale_slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_scale_slider.set_value_no_signal(UiSettings.get_ui_scale())
	_scale_slider.value_changed.connect(_on_scale_changed)
	_scale_slider.drag_started.connect(func(): _scale_dragging = true)
	_scale_slider.drag_ended.connect(_on_scale_drag_ended)
	row.add_child(_scale_slider)
	_scale_value = Label.new()
	_scale_value.custom_minimum_size = Vector2(52, 0)
	_scale_value.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_scale_value.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_scale_value.add_theme_color_override("font_color", Color(0.9, 0.85, 0.7))
	_scale_value.theme_type_variation = &"Caption"
	row.add_child(_scale_value)
	add_child(row)
	_update_scale_value_label(UiSettings.get_ui_scale())

	# UXR-1b: the old reset went to the 24-inch default (one hundred percent);
	# the screen's own derived size is the reset now, and the card previews
	# it with a sample.
	var buttons := HBoxContainer.new()
	buttons.add_theme_constant_override("separation", 8)
	_fit_button = Button.new()
	_fit_button.name = "SizeForScreenButton"
	_fit_button.text = "Size for this screen"
	_fit_button.custom_minimum_size = Vector2(0, 32)
	_fit_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_fit_button.pressed.connect(_on_reset_scale)
	buttons.add_child(_fit_button)
	var preview := Button.new()
	preview.name = "PreviewSampleButton"
	preview.text = "Preview with a sample…"
	preview.custom_minimum_size = Vector2(0, 32)
	preview.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	preview.pressed.connect(func(): size_card_requested.emit())
	buttons.add_child(preview)
	add_child(buttons)

	_add_hint("Interface Scale resizes the whole interface — command window, "
		+ "ledgers, and pop-ups. Ctrl+= and Ctrl+− step it anywhere; Ctrl+0 returns "
		+ "to this screen's size; the command-window header has the same + / −.")

	# UXR-D1 (Pre-Deploy S9b): Text size — the theme's type sizes alone, the
	# panels left as they are. Live on every step, persisted when the drag
	# ends (the scale slider's own contract).
	var text_row := HBoxContainer.new()
	text_row.add_theme_constant_override("separation", 10)
	var text_lbl := Label.new()
	text_lbl.text = "Text size"
	text_lbl.theme_type_variation = &"Caption"
	text_lbl.custom_minimum_size.x = 72
	text_row.add_child(text_lbl)
	_text_slider = HSlider.new()
	_text_slider.name = "TextSizeSlider"
	_text_slider.min_value = UiSettings.MIN_TEXT_SIZE
	_text_slider.max_value = UiSettings.MAX_TEXT_SIZE
	_text_slider.step = UiSettings.TEXT_SIZE_STEP
	_text_slider.custom_minimum_size = Vector2(140, 0)
	_text_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_text_slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_text_slider.set_value_no_signal(UiSettings.get_text_size())
	_text_slider.value_changed.connect(_on_text_size_changed)
	_text_slider.drag_started.connect(func(): _text_dragging = true)
	_text_slider.drag_ended.connect(_on_text_size_drag_ended)
	text_row.add_child(_text_slider)
	_text_value = Label.new()
	_text_value.custom_minimum_size = Vector2(52, 0)
	_text_value.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_text_value.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_text_value.add_theme_color_override("font_color", Color(0.9, 0.85, 0.7))
	_text_value.theme_type_variation = &"Caption"
	text_row.add_child(_text_value)
	add_child(text_row)
	_update_text_value_label(UiSettings.get_text_size())
	_add_hint("Text size enlarges the words alone — the panels keep their size, "
		+ "so on a wide screen the type can grow without the chrome growing with it.")

	var reset_layout := Button.new()
	reset_layout.name = "ResetLayoutButton"
	reset_layout.text = "Reset layout"
	reset_layout.custom_minimum_size = Vector2(0, 32)
	reset_layout.pressed.connect(_on_reset_layout)
	add_child(reset_layout)
	_add_hint("Reset layout returns the scale to this screen's size, the text to "
		+ "100%, the HUD to Auto, the command window and the screens to their default "
		+ "sizes and the window to Maximized. Sound, the parser key and the School's "
		+ "progress are kept.")

	# UXR-1b: the body face. Garamond is the design; Plain (Source Sans 3)
	# gives a quarter more x-height at the same size.
	var font_row := HBoxContainer.new()
	font_row.add_theme_constant_override("separation", 10)
	var font_lbl := Label.new()
	font_lbl.text = "Body text"
	font_lbl.theme_type_variation = &"Caption"
	font_lbl.custom_minimum_size.x = 72
	font_row.add_child(font_lbl)
	_body_font = OptionButton.new()
	_body_font.name = "BodyFontOption"
	for i in range(UiSettings.BODY_FONTS.size()):
		var face: String = UiSettings.BODY_FONTS[i]
		_body_font.add_item(str(_BODY_FONT_LABELS.get(face, face)), i)
	_body_font.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_body_font.item_selected.connect(_on_body_font_selected)
	font_row.add_child(_body_font)
	_add_segments(font_row, _body_font, UiSettings.BODY_FONTS, UiSettings.DEFAULT_BODY_FONT)
	add_child(font_row)

	_begin_card("Accessibility")
	# UXR-D2 (Pre-Deploy S9b): High contrast — every dim grey one step brighter.
	_contrast_toggle = CheckButton.new()
	_contrast_toggle.name = "HighContrastToggle"
	_contrast_toggle.text = "High contrast"
	_contrast_toggle.button_pressed = UiSettings.get_high_contrast()
	_contrast_toggle.toggled.connect(_on_high_contrast_toggled)
	add_child(_contrast_toggle)
	_add_hint("High contrast raises every dim grey text one step, and no hint or "
		+ "caption stays under the step that reads clearly. Text already written in "
		+ "the command window keeps its colour; everything drawn after takes the new one.")

	# Session UI-2 (November 11, 2026): Reduce motion — the screens' fade off.
	_motion_toggle = CheckButton.new()
	_motion_toggle.name = "ReduceMotionToggle"
	_motion_toggle.text = "Reduce motion"
	_motion_toggle.button_pressed = UiSettings.get_reduce_motion()
	_motion_toggle.toggled.connect(func(on: bool): UiSettings.set_reduce_motion(on))
	add_child(_motion_toggle)
	_add_hint("Reduce motion opens every screen and letter at once, without its fade, "
		+ "and every battle on its final frame.")

	# Session UI-3 (November 12, 2026): Explanations — the user's ruling, "Fold,
	# a switch restores": folded, the pages keep to their figures; On the page
	# prints every explanation where it always stood.
	var explain_row := HBoxContainer.new()
	explain_row.add_theme_constant_override("separation", 10)
	var explain_lbl := Label.new()
	explain_lbl.text = "Explanations"
	explain_lbl.theme_type_variation = &"Caption"
	explain_lbl.custom_minimum_size.x = 72
	explain_row.add_child(explain_lbl)
	_explanations = OptionButton.new()
	_explanations.name = "ExplanationsOption"
	for i in range(UiSettings.EXPLANATIONS.size()):
		var explain_key: String = UiSettings.EXPLANATIONS[i]
		_explanations.add_item(str(_EXPLANATION_LABELS.get(explain_key, explain_key)), i)
	_explanations.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_explanations.select(maxi(UiSettings.EXPLANATIONS.find(UiSettings.get_explanations()), 0))
	_explanations.item_selected.connect(_on_explanations_selected)
	explain_row.add_child(_explanations)
	_add_segments(explain_row, _explanations, UiSettings.EXPLANATIONS, UiSettings.DEFAULT_EXPLANATIONS)
	add_child(explain_row)
	_add_hint("Folded keeps every page to its figures: what a page is for stands behind "
		+ "its ⓘ, what a button does is its hover, and long counsel opens from ▸ more. "
		+ "On the page prints every explanation in full, where it always stood.")

	# Row BA (BA-1, November 14, 2026): the battle in acts — the user's ruling,
	# "Great ones in full"; this row is the player's own say over it.
	var battle_row := HBoxContainer.new()
	battle_row.add_theme_constant_override("separation", 10)
	var battle_lbl := Label.new()
	battle_lbl.text = "Battle scenes"
	battle_lbl.theme_type_variation = &"Caption"
	battle_lbl.custom_minimum_size.x = 72
	battle_row.add_child(battle_lbl)
	_battle_scenes = OptionButton.new()
	_battle_scenes.name = "BattleScenesOption"
	for i in range(UiSettings.BATTLE_SCENES.size()):
		var scenes_key: String = UiSettings.BATTLE_SCENES[i]
		_battle_scenes.add_item(str(_BATTLE_SCENES_LABELS.get(scenes_key, scenes_key)), i)
	_battle_scenes.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_battle_scenes.select(maxi(UiSettings.BATTLE_SCENES.find(UiSettings.get_battle_scenes()), 0))
	_battle_scenes.item_selected.connect(_on_battle_scenes_selected)
	battle_row.add_child(_battle_scenes)
	_add_segments(battle_row, _battle_scenes, UiSettings.BATTLE_SCENES, UiSettings.DEFAULT_BATTLE_SCENES)
	add_child(battle_row)
	_add_hint("In acts plays a great or dramatic battle through its five acts and a "
		+ "lesser one in brief. Brief always keeps every battle to what decided it. "
		+ "Final frame only opens the field as it ended; Replay still plays it.")

	# Row BA (BA-5, November 17, 2026): how fast the acts play — the user's tick
	# "Speed for the acts". The same switch stands on the battle's table, beside
	# the skip hint, while the acts play.
	var speed_row := HBoxContainer.new()
	speed_row.add_theme_constant_override("separation", 10)
	var speed_lbl := Label.new()
	speed_lbl.text = "Battle speed"
	speed_lbl.theme_type_variation = &"Caption"
	speed_lbl.custom_minimum_size.x = 72
	speed_row.add_child(speed_lbl)
	_battle_speed = OptionButton.new()
	_battle_speed.name = "BattleSpeedOption"
	for i in range(UiSettings.BATTLE_SPEEDS.size()):
		var speed_key: String = UiSettings.BATTLE_SPEEDS[i]
		_battle_speed.add_item(str(_BATTLE_SPEED_LABELS.get(speed_key, speed_key)), i)
	_battle_speed.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_battle_speed.select(maxi(UiSettings.BATTLE_SPEEDS.find(UiSettings.get_battle_speed()), 0))
	_battle_speed.item_selected.connect(_on_battle_speed_selected)
	speed_row.add_child(_battle_speed)
	_add_segments(speed_row, _battle_speed, UiSettings.BATTLE_SPEEDS, UiSettings.DEFAULT_BATTLE_SPEED)
	add_child(speed_row)
	_add_hint("How fast the acts of a battle play. The ×1 / ×2 switch on the battle table, "
		+ "beside the skip hint while the acts play, sets the same thing.")

	# Session UI-5: colour vision, tooltip delay, and the first-open notes.
	_colour_vision = _option_row("Colour vision", "ColourVisionOption", UiSettings.COLOUR_VISIONS,
			_COLOUR_VISION_LABELS, _on_colour_vision_selected)
	_add_hint("Red-green safe swaps the red and green of results, stability, trust, battle "
		+ "lines and war scores for orange and blue.")
	_tooltip_delay = _option_row("Tooltip delay", "TooltipDelayOption", UiSettings.TOOLTIP_DELAYS,
			_TOOLTIP_DELAY_LABELS, _on_tooltip_delay_selected)
	_add_hint("How long the cursor rests on a control or the map before its tooltip shows.")
	_readback_toggle = _add_switch("Read back typed orders", "ReadbackToggle", UiSettings.get_readback())
	_readback_toggle.toggled.connect(func(on: bool): UiSettings.set_readback(on))
	_add_hint("While you type, a line above the command line says how the order reads "
		+ "and what it costs. It never sends anything; Enter still does.")
	_first_open_btn = Button.new()
	_first_open_btn.name = "FirstOpenResetButton"
	_first_open_btn.text = "Show first-open notes again"
	_first_open_btn.custom_minimum_size = Vector2(0, 32)
	_first_open_btn.pressed.connect(func(): first_open_reset_requested.emit())
	add_child(_first_open_btn)
	_add_hint("Brings back the one-line note each screen shows the first time it opens "
		+ "in this campaign.")



func _on_scale_changed(value: float) -> void:
	_update_scale_value_label(value)
	ui_scale_changed.emit(value, not _scale_dragging)


func _on_scale_drag_ended(_changed: bool) -> void:
	_scale_dragging = false
	ui_scale_changed.emit(_scale_slider.value, true)


func _on_reset_scale() -> void:
	# UXR-1b: the reset is the DERIVED size for this screen (1.0 on a 24-inch
	# 1080p, 1.40 on a 32:9 1440p), stored as auto so a monitor change
	# re-derives it; the host applies it like any slider change.
	UiSettings.set_ui_scale_auto()
	var derived := UiSettings.get_ui_scale()
	_scale_slider.set_value_no_signal(derived)
	_update_scale_value_label(derived)
	ui_scale_changed.emit(derived, false)


func _on_high_contrast_toggled(on: bool) -> void:
	UiSettings.set_high_contrast(on)
	# The tokens, the tree-wide re-tone and the node_added hook, at once.
	Utils.apply_contrast(get_tree())


func _on_text_size_changed(value: float) -> void:
	_update_text_value_label(value)
	_apply_text_size(value, not _text_dragging)


func _on_text_size_drag_ended(_changed: bool) -> void:
	_text_dragging = false
	_apply_text_size(_text_slider.value, true)


func _apply_text_size(value: float, persist: bool) -> void:
	if persist:
		UiSettings.set_text_size(value)
		Utils.apply_text_size()
	else:
		Utils.apply_text_size(value)
	text_size_changed.emit(value, persist)


func _update_text_value_label(value: float) -> void:
	if _text_value:
		_text_value.text = "%d%%" % int(round(value * 100.0))


func _on_body_font_selected(index: int) -> void:
	var face: String = UiSettings.BODY_FONTS[clampi(index, 0, UiSettings.BODY_FONTS.size() - 1)]
	UiSettings.set_body_font(face)
	Utils.apply_body_font()


func _on_reset_layout() -> void:
	UiSettings.reset_layout()
	Utils.apply_window_settings(get_window())
	Utils.apply_text_size()
	refresh()
	# Already persisted by reset_layout — the host applies the new value.
	ui_scale_changed.emit(UiSettings.get_ui_scale(), false)
	text_size_changed.emit(UiSettings.get_text_size(), false)
	hud_width_changed.emit(UiSettings.get_hud_width())
	wide_map_changed.emit(UiSettings.get_wide_map())
	layout_reset.emit()


func _update_scale_value_label(value: float) -> void:
	if _scale_value:
		_scale_value.text = "%d%%" % int(round(value * 100.0))


# ── CONTROLS (UXR-1b: the key reference, taught once on tutor card XIX) ────

func _build_controls_section() -> void:
	_add_header("CONTROLS")
	_begin_card("Keys")
	# Session UI-3: the key list is reference — it stays on the page folded too.
	_hints_fold = false
	_add_hint("Screens — L Event Log · T Ledger · G Generals · D Diplomacy · R Dispatch "
		+ "· N Moniteur (Alt+key while typing; Alt+B for the Dispatch where a graphics "
		+ "overlay keeps Alt+R) · F1 the Cabinet · Esc close / pause. "
		+ "The ledgers' books: 1–8 (Alt+1–8 while a ledger is pinned beside the map — "
		+ "the number keys then stay with your marshal's card).")
	_add_hint("The day — E End Turn · Tab show or hide the command window (Alt+` while "
		+ "typing) · Up / Down the command history · Tab completes a half-typed order.")
	_add_hint("The map — wheel zoom at the cursor · + / − zoom · Home recentre · the "
		+ "⌂ chip under the map fits all Europe · M map mode · arrows pan · middle-drag "
		+ "pan (Alt+key while typing).")
	_add_hint("The interface — Ctrl+= / Ctrl+− Interface Scale · Ctrl+0 this screen's "
		+ "size · the command window's corner grip resizes it (double-click resets).")
	_hints_fold = true
	_build_remap_rows()
	_begin_card("Help")
	var help_btn := Button.new()
	help_btn.name = "HelpAndKeysButton"
	help_btn.text = "Help & Keys"
	help_btn.custom_minimum_size = Vector2(0, 32)
	help_btn.pressed.connect(func(): help_requested.emit())
	help_btn.tooltip_text = ("The Help & Keys book lists every key, the terms of the game and "
		+ "the grammar of a typed order.")
	add_child(help_btn)


# ── SOUND ───────────────────────────────────────────────────────────────────

func _build_sound_section() -> void:
	_add_header("SOUND")
	_begin_card("Levels")
	for bus_name in ["Master", "Music", "SFX", "UI"]:
		_add_bus_slider(bus_name)
	# Session UI-5: the Ambience bus has its own slider (the second loop).
	for bus_name in ["Ambience"]:
		_add_bus_slider(bus_name)

	_begin_card("Behaviour")
	_battle_toggle = CheckButton.new()
	_battle_toggle.text = "Battle sounds"
	_battle_toggle.button_pressed = UiSettings.get_battle_sfx()
	_battle_toggle.toggled.connect(func(on): UiSettings.set_battle_sfx(on))
	add_child(_battle_toggle)
	_hover_toggle = _add_switch("Hover sounds", "HoverSoundsToggle", UiSettings.get_hover_sfx())
	_hover_toggle.toggled.connect(func(on: bool): UiSettings.set_hover_sfx(on))
	_typing_toggle = _add_switch("Typing sounds", "TypingSoundsToggle", UiSettings.get_typing_sfx())
	_typing_toggle.toggled.connect(func(on: bool): UiSettings.set_typing_sfx(on))
	_rests_toggle = _add_switch("Pauses between pieces", "MusicRestsToggle", UiSettings.get_music_rests())
	_rests_toggle.toggled.connect(func(on: bool): UiSettings.set_music_rests(on))
	_background_option = _option_row("Background", "BackgroundAudioOption", UiSettings.BACKGROUND_AUDIO_MODES,
			_BACKGROUND_LABELS, _on_background_selected)

	_begin_card("Music")
	var now_row := HBoxContainer.new()
	now_row.name = "NowPlayingRow"
	now_row.add_theme_constant_override("separation", 8)
	_now_label = Label.new()
	_now_label.name = "NowPlayingLabel"
	_now_label.theme_type_variation = &"Caption"
	_now_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_now_label.custom_minimum_size.x = 120
	_now_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_now_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	now_row.add_child(_now_label)
	var skip := Button.new()
	skip.name = "SkipTrackButton"
	skip.text = "⏭ Skip"
	skip.custom_minimum_size = Vector2(0, 32)
	skip.pressed.connect(_on_skip_track)
	now_row.add_child(skip)
	var timer := Timer.new()
	timer.name = "NowPlayingTimer"
	timer.wait_time = 1.0
	timer.autostart = true
	timer.timeout.connect(_refresh_now_playing)
	now_row.add_child(timer)
	add_child(now_row)
	_refresh_now_playing()

	_room_fold_btn = Button.new()
	_room_fold_btn.name = "MusicRoomButton"
	_room_fold_btn.text = "▸ The Music Room"
	_room_fold_btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
	_room_fold_btn.custom_minimum_size = Vector2(0, 32)
	_room_fold_btn.pressed.connect(_on_music_room_toggled)
	add_child(_room_fold_btn)
	_room_box = VBoxContainer.new()
	_room_box.name = "MusicRoom"
	_room_box.add_theme_constant_override("separation", 6)
	_room_box.visible = false
	add_child(_room_box)
	_room_scroll = ScrollContainer.new()
	_room_scroll.name = "MusicRoomScroll"
	_room_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_room_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_RESERVE   # UI6-X22: the bar's gutter is kept
	_room_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_room_box.add_child(_room_scroll)
	_room_list = VBoxContainer.new()
	_room_list.name = "MusicRoomList"
	_room_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_room_list.add_theme_constant_override("separation", 3)
	_room_scroll.add_child(_room_list)
	var back := Button.new()
	back.name = "BackToSituationButton"
	back.text = "Back to the situation's music"
	back.custom_minimum_size = Vector2(0, 32)
	back.pressed.connect(_on_room_back)
	_room_box.add_child(back)


func _add_bus_slider(bus_name: String) -> void:
	var row := HBoxContainer.new()
	var lbl := Label.new()
	lbl.text = str(_BUS_LABELS.get(bus_name, bus_name))
	lbl.custom_minimum_size.x = 84
	lbl.theme_type_variation = &"Caption"
	row.add_child(lbl)
	var slider := HSlider.new()
	slider.name = bus_name + "Slider"
	slider.min_value = 0.0
	slider.max_value = 1.0
	slider.step = 0.05
	slider.custom_minimum_size = Vector2(140, 0)
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	slider.set_value_no_signal(AudioManager.get_bus_volume(bus_name))
	slider.value_changed.connect(func(v): AudioManager.set_bus_volume(bus_name, v))
	# Session UI-5: letting go previews the bus the slider sets.
	slider.drag_ended.connect(func(_changed: bool): AudioManager.preview_bus(bus_name))
	row.add_child(slider)
	_volume_sliders[bus_name] = slider
	add_child(row)


func _add_switch(text: String, node_name: String, on: bool) -> CheckButton:
	var sw := CheckButton.new()
	sw.name = node_name
	sw.text = text
	sw.button_pressed = on
	add_child(sw)
	return sw


func _option_row(label_text: String, node_name: String, keys: Array, labels: Dictionary,
		handler: Callable) -> OptionButton:
	"""A labelled dropdown row: the choices are `keys`, shown by `labels`."""
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	var lbl := Label.new()
	lbl.text = label_text
	lbl.theme_type_variation = &"Caption"
	lbl.custom_minimum_size.x = 72
	row.add_child(lbl)
	var option := OptionButton.new()
	option.name = node_name
	for i in range(keys.size()):
		var key: String = str(keys[i])
		option.add_item(str(labels.get(key, key)), i)
	option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	option.item_selected.connect(handler)
	row.add_child(option)
	if keys.size() <= _SEGMENT_MAX_CHOICES:
		var defaults := {"BackgroundAudioOption": UiSettings.DEFAULT_BACKGROUND_AUDIO,
				"ColourVisionOption": UiSettings.DEFAULT_COLOUR_VISION,
				"TooltipDelayOption": UiSettings.DEFAULT_TOOLTIP_DELAY}
		_add_segments(row, option, keys, str(defaults.get(node_name, "")))
	add_child(row)
	return option


func _on_background_selected(index: int) -> void:
	var modes: Array = UiSettings.BACKGROUND_AUDIO_MODES
	UiSettings.set_background_audio(str(modes[clampi(index, 0, modes.size() - 1)]))


func _on_colour_vision_selected(index: int) -> void:
	var modes: Array = UiSettings.COLOUR_VISIONS
	UiSettings.set_colour_vision(str(modes[clampi(index, 0, modes.size() - 1)]))
	Utils.apply_contrast(get_tree())


func _on_tooltip_delay_selected(index: int) -> void:
	var modes: Array = UiSettings.TOOLTIP_DELAYS
	UiSettings.set_tooltip_delay(str(modes[clampi(index, 0, modes.size() - 1)]))


func _select_key(option: OptionButton, keys: Array, current: String) -> void:
	if option != null:
		option.select(maxi(keys.find(current), 0))


func _refresh_new_controls() -> void:
	"""Re-sync the Session UI-5 controls from the persisted settings."""
	_select_key(_background_option, UiSettings.BACKGROUND_AUDIO_MODES, UiSettings.get_background_audio())
	_select_key(_colour_vision, UiSettings.COLOUR_VISIONS, UiSettings.get_colour_vision())
	_select_key(_tooltip_delay, UiSettings.TOOLTIP_DELAYS, UiSettings.get_tooltip_delay())
	if _hover_toggle != null:
		_hover_toggle.set_pressed_no_signal(UiSettings.get_hover_sfx())
	if _typing_toggle != null:
		_typing_toggle.set_pressed_no_signal(UiSettings.get_typing_sfx())
	if _rests_toggle != null:
		_rests_toggle.set_pressed_no_signal(UiSettings.get_music_rests())
	if _edge_toggle != null:
		_edge_toggle.set_pressed_no_signal(UiSettings.get_edge_scroll())
	if _idle_toggle != null:
		_idle_toggle.set_pressed_no_signal(UiSettings.get_idle_warning())
	if _first_open_btn != null:
		# Only a campaign has notes to bring back: the pause menu's panel shows it.
		_first_open_btn.visible = _is_in_game()
	if _next_marshal_toggle != null:
		_next_marshal_toggle.set_pressed_no_signal(UiSettings.get_next_marshal_after_order())
	if _confirm_orders_toggle != null:
		_confirm_orders_toggle.set_pressed_no_signal(UiSettings.get_confirm_every_order())
	if _play_moves_toggle != null:
		_play_moves_toggle.set_pressed_no_signal(UiSettings.get_play_enemy_moves())
	if _every_system_toggle != null:
		_every_system_toggle.set_pressed_no_signal(UiSettings.get_show_every_system())
	if _readback_toggle != null:
		_readback_toggle.set_pressed_no_signal(UiSettings.get_readback())
	_refresh_remap()
	_refresh_now_playing()
	_sync_segments()


func _is_in_game() -> bool:
	"""True when this panel is embedded in the pause menu (a campaign is running);
	the main menu's Settings view is not."""
	var node: Node = get_parent()
	while node != null:
		var script: Script = node.get_script()
		if script != null and str(script.resource_path).ends_with("pause_menu.gd"):
			return true
		node = node.get_parent()
	return false


# ── Now playing and the Music Room ──────────────────────────────────────────

func _field(d: Dictionary, key: String) -> String:
	var v = d.get(key)
	return "" if v == null else str(v)


func _now_playing_text() -> String:
	var d: Dictionary = AudioManager.now_playing()
	var state: String = _field(d, "state")
	if state == "resting":
		return "Resting — the next piece soon"
	if state != "playing":
		return "Silence"
	var line: String = _field(d, "title")
	var composer: String = _field(d, "composer")
	if composer != "":
		line += " — " + composer
	var year: String = _field(d, "year")
	if year != "" and year != "0":
		line += ", " + year
	var performer: String = _field(d, "performer")
	if performer != "":
		line += " · " + performer
	return line


func _refresh_now_playing() -> void:
	"""Once a second, while the panel can be seen (a Timer child ticks it)."""
	if _now_label == null or not _now_label.is_visible_in_tree():
		return
	var text: String = _now_playing_text()
	if _now_label.text != text:
		_now_label.text = text


func _on_skip_track() -> void:
	AudioManager.skip_track()
	_refresh_now_playing()


func _on_music_room_toggled() -> void:
	var opening: bool = not _room_box.visible
	_room_box.visible = opening
	_room_fold_btn.text = ("▾ " if opening else "▸ ") + "The Music Room"
	if opening:
		_fill_music_room()
		# Scrolls inside the page; shorter where the view is short.
		_room_scroll.custom_minimum_size.y = 150.0 if Utils.compact_view() else 240.0


func _fill_music_room() -> void:
	if _room_filled:
		return
	_room_filled = true
	var current := ""
	for entry in AudioManager.music_room_tracks():
		var track: Dictionary = entry
		var label: String = _field(track, "situation_label")
		if label != current:
			current = label
			var head := Label.new()
			head.text = label
			head.theme_type_variation = &"HudTitle"
			head.add_theme_color_override("font_color", Utils.UI_GOLD)
			_room_list.add_child(head)
		var text: String = "▶ " + _field(track, "title")
		var composer: String = _field(track, "composer")
		if composer != "":
			text += " — " + composer
		var year: String = _field(track, "year")
		if year != "" and year != "0":
			text += " (" + year + ")"
		var play := Button.new()
		play.text = text
		play.alignment = HORIZONTAL_ALIGNMENT_LEFT
		play.clip_text = true
		# A long title trims with an ellipsis, never mid-word ("Beethoven (180"
		# in the live walk); the whole line is the row's hover.
		play.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		play.tooltip_text = text
		play.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		play.custom_minimum_size = Vector2(0, 30)
		play.pressed.connect(_on_room_play.bind(_field(track, "file")))
		_room_list.add_child(play)


func _on_room_play(file: String) -> void:
	AudioManager.play_track(file)
	_refresh_now_playing()


func _on_room_back() -> void:
	AudioManager.resume_situation_music()
	_refresh_now_playing()


# ── Key remapping (Settings → CONTROLS) ─────────────────────────────────────

func _build_remap_rows() -> void:
	for row in Keys.actions():
		var action: String = str(row[0])
		var line := HBoxContainer.new()
		line.name = "Remap_" + action
		line.add_theme_constant_override("separation", 8)
		var label := Label.new()
		label.text = Keys.label_of(action)
		label.theme_type_variation = &"Caption"
		label.custom_minimum_size.x = 120
		label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		line.add_child(label)
		var note := Label.new()
		note.name = "RemapNote"
		note.theme_type_variation = &"Caption"
		note.add_theme_color_override("font_color", Color(Utils.COLOR_ERROR))
		_remap_notes[action] = note
		line.add_child(note)
		var key_btn := Button.new()
		key_btn.name = "RemapKey"
		key_btn.custom_minimum_size = Vector2(96, 28)
		key_btn.focus_mode = Control.FOCUS_NONE
		key_btn.pressed.connect(_on_remap_pressed.bind(action))
		_remap_buttons[action] = key_btn
		line.add_child(key_btn)
		add_child(line)
	var restore := Button.new()
	restore.name = "RestoreKeysButton"
	restore.text = "Restore defaults"
	restore.custom_minimum_size = Vector2(0, 32)
	restore.pressed.connect(_on_restore_keys)
	add_child(restore)
	_refresh_remap()


func _refresh_remap() -> void:
	for action in _remap_buttons:
		var key_btn: Button = _remap_buttons[action]
		key_btn.text = "Press a key…" if action == _capturing else Keys.key_name(str(action))


func _clear_remap_notes() -> void:
	for action in _remap_notes:
		(_remap_notes[action] as Label).text = ""


func _on_remap_pressed(action: String) -> void:
	_clear_remap_notes()
	_capturing = "" if _capturing == action else action
	_refresh_remap()


func _on_restore_keys() -> void:
	Keys.reset_all()
	_capturing = ""
	_clear_remap_notes()
	_refresh_remap()


func _input(event: InputEvent) -> void:
	"""The next key press after a click on a key button is the new binding
	(Esc cancels); the press is consumed so nothing else reads it."""
	if _capturing == "" or not (event is InputEventKey):
		return
	if not is_visible_in_tree():
		# UI-5 review: a capture armed on a page since closed never eats the
		# next game key — it is dropped.
		_capturing = ""
		return
	var key := event as InputEventKey
	if not key.pressed or key.echo:
		return
	var code: int = int(key.keycode) if key.keycode != KEY_NONE else int(key.physical_keycode)
	if code in [KEY_SHIFT, KEY_CTRL, KEY_ALT, KEY_META]:
		return   # a modifier alone: keep listening
	get_viewport().set_input_as_handled()
	var action: String = _capturing
	_capturing = ""
	if code == KEY_ESCAPE:
		_refresh_remap()
		return
	var old_name: String = Keys.key_name(action)
	var result: String = Keys.rebind(action, code)
	if result == "reserved":
		(_remap_notes[action] as Label).text = "That key is reserved"
	else:
		var new_name: String = Keys.key_name(action)
		if result != "":
			ToastLayer.say("%s now on %s; %s moved to %s" % [
				Keys.label_of(action), new_name, Keys.label_of(result), old_name])
		else:
			ToastLayer.say("%s now on %s" % [Keys.label_of(action), new_name])
	_refresh_remap()


# ── THE PARSER (BYOK) ───────────────────────────────────────────────────────

func _build_parser_section() -> void:
	_add_header("SMARTER PARSING (OPTIONAL)")
	_begin_card("Parsing")
	_parser_status = Label.new()
	_parser_status.theme_type_variation = &"Caption"
	_parser_status.add_theme_color_override("font_color", Utils.UI_TEXT_DIM)
	_parser_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(_parser_status)

	_key_edit = LineEdit.new()
	_key_edit.secret = true
	_key_edit.placeholder_text = _key_placeholder()
	_key_edit.custom_minimum_size = Vector2(0, 34)
	add_child(_key_edit)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 8)
	var apply := Button.new()
	apply.text = "Connect"
	apply.custom_minimum_size = Vector2(0, 32)
	apply.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	apply.pressed.connect(_on_apply_key)
	btn_row.add_child(apply)
	_connect_btn = apply
	var clear := Button.new()
	clear.text = "Disconnect"
	clear.custom_minimum_size = Vector2(0, 32)
	clear.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	clear.pressed.connect(_on_clear_key)
	btn_row.add_child(clear)
	add_child(btn_row)
	_disconnect_btn = clear
	_key_edit.text_changed.connect(func(_t): _refresh_key_buttons())

	_add_hint("Your orders are read by a fast offline parser that needs no key. "
		+ "Connect your own Anthropic account and the orders it is unsure of are "
		+ "also read by Claude: create an API key at console.anthropic.com and "
		+ "paste it here. Anthropic bills your account — under a cent for each "
		+ "order it reads. The key is stored on this PC (user://ui_settings.cfg) "
		+ "and sent to Anthropic through the game's own local server — to no one else.")
	_show_stored_parser_state()

	# Session UI-5: the End Turn gate's idle-corps warning.
	_begin_card("Orders")
	_idle_toggle = _add_switch("Warn of idle corps at End Turn", "IdleWarningToggle",
			UiSettings.get_idle_warning())
	_idle_toggle.toggled.connect(func(on: bool): UiSettings.set_idle_warning(on))
	_next_marshal_toggle = _add_switch("Next marshal after an order", "NextMarshalToggle",
			UiSettings.get_next_marshal_after_order())
	_next_marshal_toggle.toggled.connect(func(on: bool): UiSettings.set_next_marshal_after_order(on))
	_add_hint("After an order from the selection card, the next idle marshal is selected "
		+ "and the map moves to him. Off keeps the same marshal selected.")
	# Row PW: one click sends a plain move; the card is for what needs a second look.
	_confirm_orders_toggle = _add_switch("Ask before every order", "ConfirmOrdersToggle",
			UiSettings.get_confirm_every_order())
	_confirm_orders_toggle.toggled.connect(func(on: bool): UiSettings.set_confirm_every_order(on))
	_add_hint("Off: with a marshal selected, a click on a province sends a plain move at once - "
		+ "the tag by the cursor shows its price and what it does first. Attacks and risky "
		+ "moves still ask. On: every order opens a card to confirm.")
	# Row PW part 2: the turn is shown on the map before it is told.
	_play_moves_toggle = _add_switch("Show the enemy's moves on the map", "PlayEnemyMovesToggle",
			UiSettings.get_play_enemy_moves())
	_play_moves_toggle.toggled.connect(func(on: bool): UiSettings.set_play_enemy_moves(on))
	_add_hint("On: when you end the turn the pieces march on the map and the provinces that "
		+ "changed hands are marked, then the report opens. Any click or key skips it. "
		+ "Off: the report opens at once.")
	# Row FUN, FUN-4: systems wake when they matter — this shows them all at once.
	_every_system_toggle = _add_switch("Show every system from the first turn", "EverySystemToggle",
			UiSettings.get_show_every_system())
	_every_system_toggle.toggled.connect(func(on: bool): UiSettings.set_show_every_system(on))
	_add_hint("Off: the navy's anchor and its notices wait until a fleet first sails for or "
		+ "against France (and the threat gauge and its notices until a court first fears "
		+ "France — in 1805 they already do); a line in the turn's report says what woke. "
		+ "On: you see them all from the first turn. The screens you open with a key always "
		+ "show everything.")


func _key_placeholder() -> String:
	var stored := UiSettings.get_api_key()
	if stored == "":
		return "sk-ant-…  (paste your Anthropic API key)"
	return "current key kept — ends …" + stored.right(4)


func _on_apply_key() -> void:
	var key := _key_edit.text.strip_edges()
	if key == "":
		return
	UiSettings.set_api_key(key)
	_key_edit.text = ""
	_key_edit.placeholder_text = _key_placeholder()
	_refresh_key_buttons()
	_push_key(key)


func _on_clear_key() -> void:
	UiSettings.set_api_key("")
	_key_edit.text = ""
	_key_edit.placeholder_text = _key_placeholder()
	_refresh_key_buttons()
	_push_key("")


func _refresh_key_buttons() -> void:
	"""UXR3-68 / 69 (S12): Connect is disabled with no key on the line,
	Disconnect while no key is connected — each with its reason."""
	if _key_edit != null:
		Utils.set_available(_connect_btn, _key_edit.text.strip_edges() != "", "", CONNECT_TIP_OFF)
	Utils.set_available(_disconnect_btn, UiSettings.get_api_key() != "", "", DISCONNECT_TIP_OFF)


func _show_stored_parser_state() -> void:
	_refresh_key_buttons()
	if _parser_status == null:
		return
	var stored := UiSettings.get_api_key()
	if stored == "":
		_parser_status.text = "No key connected — the offline parser reads your orders."
	else:
		_parser_status.text = "Your key (ends …" + stored.right(4) + ") is stored on this PC and connected when a campaign starts."


func _push_key(key: String) -> void:
	if _http == null or not is_inside_tree() or _http_busy:
		return
	_http_busy = true
	_http.set_meta("mode", "push")
	var body := JSON.stringify({"api_key": key})
	var err := _http.request(BACKEND_URL + "/config/llm",
		["Content-Type: application/json"], HTTPClient.METHOD_POST, body)
	if err != OK:
		_http_busy = false
		_parser_status.text = "Backend offline — the key is stored and will apply when the campaign starts."


func _fetch_parser_status() -> void:
	if _http == null or not is_inside_tree() or _http_busy:
		return
	_http_busy = true
	_http.set_meta("mode", "status")
	var err := _http.request(BACKEND_URL + "/config/llm")
	if err != OK:
		_http_busy = false


func _on_http_completed(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	_http_busy = false
	var mode := str(_http.get_meta("mode", ""))
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		if mode == "push":
			_parser_status.text = "Backend offline — the key is stored and will apply when the campaign starts."
		return
	var data = JSON.parse_string(body.get_string_from_utf8())
	if not (data is Dictionary):
		return
	# C1: the backend checked the key with Anthropic (a free Models-API GET)
	# and says what it found; a later live parse keeps the line honest.
	var line := str(data.get("key_status_text", ""))
	if line == "":
		line = "Smarter Parsing: on." if bool(data.get("live", false)) else "Not connected — the offline parser reads your orders."
	var status := str(data.get("key_status", ""))
	if status == "rejected" or status == "no_model":
		_parser_status.add_theme_color_override("font_color", Color(Utils.COLOR_ERROR))
	else:
		_parser_status.add_theme_color_override("font_color", Utils.UI_TEXT_DIM)
	_parser_status.text = line


# ── SPOKEN ORDERS (Voice-to-Text v1: OS dictation) ──────────────────────────

func _build_voice_section() -> void:
	_add_header("SPOKEN ORDERS")
	_add_hint("Dictation is supported through Windows voice typing: click the "
		+ "command line, press Win+H, and speak your order. It is typed into "
		+ "the box for you to review and send with Enter — through the same "
		+ "parser as typed orders. On Windows 10, turn on 'Online speech "
		+ "recognition' in Windows Settings if the panel refuses to listen.")


# ── CREDITS ─────────────────────────────────────────────────────────────────

func _build_credits_section() -> void:
	_add_header("CREDITS")
	var credit := Label.new()
	credit.name = "AssetCredits"
	# FA-S13-1(c) (slice 17): the location claim depends on which build is
	# running — the same reason `Utils.launch_hint()` exists. The zip carries
	# the notices beside the game in `licenses\`; a source checkout keeps
	# them at the repository root and beside each asset.
	var terms_where := ("THIRD_PARTY_LICENSES.md at the repository root, with the "
		+ "per-family notices beside each asset under assets\\"
		if OS.has_feature("editor")
		else "THIRD_PARTY_LICENSES.md, beside the game, with the per-family notices in licenses\\")
	credit.text = ("Unit icons by Lorc, Delapouite & contributors (game-icons.net, "
		+ "CC BY 3.0) · Interface icons: Phosphor (MIT) · Musket volley: aaronsiler "
		+ "& Benboncan (CC BY 4.0) · Menu paintings, marshal portraits & music: "
		+ "public domain (Wikimedia Commons / IMSLP) · Period paintings in letters and "
			+ "screens: public domain, Wikimedia Commons · Sound effects: CC0 (freesound.org "
			+ "contributors, Kenney) · Music: public-domain recordings — Musopen, US Navy Band, "
			+ "US Army Bands, US Marine Band, Kimiko Ishizaka · Full terms: " + terms_where + ".")
	credit.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	credit.theme_type_variation = &"Caption"
	credit.add_theme_color_override("font_color", Utils.UI_TEXT_DIM)
	add_child(credit)


# ── shared bits ─────────────────────────────────────────────────────────────

func _add_header(text: String) -> void:
	# Session UI-2 (L): a section's heading is in the title face (HudTitle)
	# over a gilt hairline — the theme's HSeparator is the gilt rule. The
	# words of the heading are unchanged.
	var header := Label.new()
	header.text = text
	header.theme_type_variation = &"HudTitle"
	header.set_meta("settings_header", true)
	header.add_theme_color_override("font_color", Utils.UI_GOLD)
	add_child(header)
	add_child(HSeparator.new())


func _add_hint(text: String) -> void:
	var hint := Label.new()
	hint.text = text
	hint.add_theme_color_override("font_color", Color(Utils.COLOR_INFO))
	hint.theme_type_variation = &"Caption"
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	# Session UI-3 (November 12, 2026): an explanation hint belongs to the
	# control added just before it — folded, it is that control's hover and an
	# ⓘ ends the control's row; On the page it prints here, as it always did.
	# The CONTROLS key list is reference, not explanation (`_hints_fold`), and
	# a hint that follows a section's heading has no control: both stay.
	var target: Control = null
	if _hints_fold and get_child_count() > 0:
		var prev := get_child(get_child_count() - 1)
		if prev is BaseButton or prev is HBoxContainer:
			target = prev as Control
	add_child(hint)
	if target == null:
		return
	var mark: TextureRect = null
	if target is HBoxContainer:
		mark = TextureRect.new()
		mark.name = "HintMark"
		mark.texture = load(Utils.INFO_GLYPH)
		mark.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		mark.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		mark.custom_minimum_size = Vector2(18, 18)
		mark.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		mark.self_modulate = Color(Utils.COLOR_GOLD)
		mark.mouse_filter = Control.MOUSE_FILTER_STOP
		mark.tooltip_text = text
		target.add_child(mark)
	_hints.append({"label": hint, "target": target, "mark": mark, "text": text})
	_apply_hint(_hints.back())


func _apply_hints() -> void:
	for entry in _hints:
		_apply_hint(entry)


func _apply_hint(entry: Dictionary) -> void:
	"""One explanation hint, folded or on the page (Session UI-3)."""
	var folded := Utils.explanations_folded()
	var hint: Label = entry["label"]
	var target: Control = entry["target"]
	var text := str(entry["text"])
	if not (is_instance_valid(hint) and is_instance_valid(target)):
		return
	hint.visible = not folded
	if entry["mark"] != null and is_instance_valid(entry["mark"]):
		(entry["mark"] as Control).visible = folded
	var holders: Array = [target]
	if target is HBoxContainer:
		holders = []
		for child in target.get_children():
			if child is Control and child.name != "HintMark":
				holders.append(child)
	for holder in holders:
		if not (holder is BaseButton or holder is Range):
			continue
		var ctl := holder as Control
		if not ctl.has_meta("tip_before_hint"):
			ctl.set_meta("tip_before_hint", ctl.tooltip_text)
		var before := str(ctl.get_meta("tip_before_hint"))
		if folded:
			ctl.tooltip_text = (before + "\n" + text) if before != "" else text
		else:
			ctl.tooltip_text = before
