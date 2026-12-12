extends CanvasLayer

# =============================================================================
# PROJECT SOVEREIGN - Campaign Log Overlay
# =============================================================================
# Fog-filtered event log grouped by turn. Turn headers now carry a simple
# expand/collapse affordance so the current state reads at a glance.
# =============================================================================

signal closed

@onready var background_overlay = $BackgroundOverlay
@onready var close_button = $PanelContainer/VBoxContainer/HeaderRow/CloseButton
@onready var scroll_container = $PanelContainer/VBoxContainer/ScrollContainer
@onready var turn_list = $PanelContainer/VBoxContainer/ScrollContainer/TurnList
@onready var empty_label = $PanelContainer/VBoxContainer/ScrollContainer/TurnList/EmptyLabel

# LV-16 (row EP F3): the row prefix is a GLYPH — the phosphor set the notice
# rail already uses (UI-6), tinted the category's colour. The letters were
# the fallback and had been rendering AS the prefix ("D An envoy…", "X Battle
# of Vienna…"); they stay the fallback for a glyph missing on disk.
const CATEGORY_GLYPHS = {
	"combat": "sword",
	"territory": "flag",
	"economy": "coins",
	"command": "scroll",
	"diplomacy": "handshake",
}
const CATEGORY_LETTERS = {
	"combat": "X",
	"territory": ">",
	"economy": "$",
	"command": "C",      # FUN-4 (December 8, 2026): never a bare "!" in front of a line
	"diplomacy": "D",
}

const CATEGORY_COLORS = {
	"combat": "daa06d",
	"territory": "90d890",
	"economy": "d9c08c",
	"command": "c9b8e0",
	"diplomacy": "b0a0d0",
}

var expanded_turns: Dictionary = {}
var header_buttons: Dictionary = {}
var turn_data: Dictionary = {}


# EAS-2 (Score Finish Step 7 slice 8): a row's size follows the backend's
# importance tier (`campaign_log.event_tier`: lead / notable / routine, the
# 171 types partitioned) — the one dramatic line of a turn sat among the
# routine ones in identical styling. A row without a tier (an older
# payload, or the backend lever down) keeps the old size.
# UXR-1b (October 9, 2026): lifted to the readability floor — the routine
# tier at 11 px was a P1 on every monitor in the whole-client census. The
# hierarchy stands: lead 18 bold, notable the theme's 16, routine 14 as the
# Caption class (`CaptionRich`), so the census reads it as the caption it is.
# UXR-2 (October 12, 2026): the three sizes are the theme's named steps — the
# lead row `LeadRich` (18), the routine row `CaptionRich` (14); a notable or
# untiered row takes the theme's RichTextLabel 16 with no variation at all.


func _ready():
	# UXR3-F3: the reading scroll comes to rest on whole lines.
	Utils.keep_whole_lines(scroll_container)
	close_button.pressed.connect(close_log)
	# UXR3-F5 (Pre-Deploy S12 part 2): the drawn cross every screen closes
	# with, not a boxed letter X.
	Utils.apply_icon_only_button(close_button, Utils.ICON_PHOSPHOR + "x.svg")
	# S14G-X78 (Pre-Deploy S14h part 2, October 26, 2026): "Close (L)" named a
	# bare key the command line swallows - the screens' own close hint.
	close_button.tooltip_text = "Esc closes it (Alt+L while you type)"
	background_overlay.gui_input.connect(_on_overlay_input)
	# UXR-2: clamped AND gripped — the player's size is remembered.
	ResizeGrip.attach_centered($PanelContainer, "event_log")
	hide()


var _api_client_ref = null


func open_log(api_client):
	_api_client_ref = api_client
	AudioManager.play("book_open")
	empty_label.text = "Loading..."
	empty_label.visible = true
	scroll_container.scroll_vertical = 0
	show()
	# Session UI-3 (November 12, 2026): the books take the room (0.62 x 0.85).
	Utils.set_reading_share($PanelContainer, Utils.BOOK_SHARE, Utils.BOOK_MAX)
	Utils.clamp_centered_panel($PanelContainer)
	api_client.get_campaign_log(_on_campaign_log_received)


func refresh_pinned() -> void:
	"""UXR-D4 (Pre-Deploy S12b): the Side Desk re-reads a pinned screen
	after every command and every end turn — every turn the reader folded or unfolded kept so (a new turn opens as ever), its scroll where the
	reader left it."""
	if not visible or _api_client_ref == null:
		return
	_api_client_ref.get_campaign_log(_on_pinned_log.bind(expanded_turns.duplicate(),
			scroll_container.scroll_vertical))


func _on_pinned_log(response, held_open: Dictionary, held_scroll: int) -> void:
	_on_campaign_log_received(response)
	for turn_num in held_open:
		if expanded_turns.has(turn_num) and bool(expanded_turns[turn_num]) != bool(held_open[turn_num]):
			_toggle_turn(int(turn_num))
	Utils.restore_scroll(scroll_container, held_scroll)


func close_log():
	if visible:
		AudioManager.play("book_close")
	hide()
	closed.emit()


func _on_campaign_log_received(response):
	var children_snapshot = turn_list.get_children()
	for child in children_snapshot:
		if child != empty_label:
			turn_list.remove_child(child)
			child.queue_free()

	if not response.get("success", false):
		empty_label.text = "Failed to load campaign log."
		empty_label.visible = true
		return

	var turns = response.get("turns", [])
	if turns.is_empty():
		empty_label.text = "No events recorded."
		empty_label.visible = true
		return

	empty_label.visible = false
	expanded_turns.clear()
	header_buttons.clear()
	turn_data.clear()

	var is_first = true
	for turn_block in turns:
		var turn_num = int(turn_block.get("turn", 0))
		var events = turn_block.get("events", [])
		var event_count = events.size()
		if event_count == 0:
			continue

		turn_data[turn_num] = events

		var header_btn = Button.new()
		header_btn.set_meta("turn_label", "Turn 0 - Setup" if turn_num == 0 else "Turn %d" % turn_num)
		header_btn.set_meta("event_count", event_count)
		header_btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
		header_btn.add_theme_color_override("font_color", Utils.UI_GOLD)
		header_btn.add_theme_color_override("font_hover_color", Color(1, 0.95, 0.75, 1))
		header_btn.theme_type_variation = &"CaptionButton"
		header_btn.pressed.connect(_toggle_turn.bind(turn_num))
		turn_list.add_child(header_btn)
		header_buttons[turn_num] = header_btn

		var event_container = VBoxContainer.new()
		event_container.name = "TurnEvents_%d" % turn_num
		event_container.add_theme_constant_override("separation", 2)
		turn_list.add_child(event_container)

		for evt in events:
			var label = RichTextLabel.new()
			label.bbcode_enabled = true
			label.fit_content = true
			label.scroll_active = false
			var tier = str(evt.get("tier", ""))
			if tier == "routine":
				# The Caption class carries the 14 (all four sizes) and tells
				# the readability census what this row is.
				label.theme_type_variation = &"CaptionRich"
			elif tier == "lead":
				label.theme_type_variation = &"LeadRich"

			var category = evt.get("category", "unknown")
			var icon = _category_icon(str(category))
			var color = CATEGORY_COLORS.get(category, Utils.toned_hex("a0a0a8"))
			var display_text = evt.get("display", "Unknown event")
			var body = Utils.humanize_nation_keys_in_text(str(display_text))
			if tier == "lead":
				body = "[b]" + body + "[/b]"

			label.text = "  %s [color=#%s]%s[/color]" % [icon, color, body]
			event_container.add_child(label)

		if is_first:
			expanded_turns[turn_num] = true
			event_container.visible = true
			is_first = false
		else:
			expanded_turns[turn_num] = false
			event_container.visible = false
		_update_turn_header(turn_num)


func _category_icon(category: String) -> String:
	"""LV-16: the category's glyph, tinted; the letter only as a fallback."""
	var color = str(CATEGORY_COLORS.get(category, Utils.toned_hex("a0a0a8")))
	var glyph = str(CATEGORY_GLYPHS.get(category, ""))
	if glyph != "":
		var path = Utils.ICON_PHOSPHOR + glyph + ".svg"
		if ResourceLoader.exists(path):
			return Utils.bb_icon(path, 12, color)
	var letter = str(CATEGORY_LETTERS.get(category, " "))
	return "[color=#" + color + "]" + letter + "[/color]"


func _toggle_turn(turn_num: int):
	var event_container = turn_list.get_node_or_null("TurnEvents_%d" % turn_num)
	if event_container:
		var is_expanded = expanded_turns.get(turn_num, false)
		expanded_turns[turn_num] = not is_expanded
		event_container.visible = not is_expanded
		_update_turn_header(turn_num)


func _update_turn_header(turn_num: int):
	var header_btn = header_buttons.get(turn_num)
	if header_btn == null:
		return
	var event_count = int(header_btn.get_meta("event_count"))
	var turn_label = str(header_btn.get_meta("turn_label"))
	# UXR3-F6: the fold's own arrows, not a typed "v" and ">".
	var affordance = "▾" if expanded_turns.get(turn_num, false) else "▸"
	header_btn.text = "%s %s  -  %d event%s" % [
		affordance,
		turn_label,
		event_count,
		"" if event_count == 1 else "s",
	]


func _on_overlay_input(event):
	if event is InputEventMouseButton and event.pressed:
		close_log()
