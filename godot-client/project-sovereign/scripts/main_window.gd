extends "res://scripts/main_state.gd"

# =============================================================================
# main_window.gd — the command window and its frame: printing a line, the log and its scrolling, the window's size and text scale, the grips, the bars and their figures, the map's buttons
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

func _stringify_list(values) -> PackedStringArray:
	var result = PackedStringArray()
	if values is Array:
		for value in values:
			result.append(str(value))
	return result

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


# ── NUI "The Admiralty on the Map" (September 23, 2026) ──
# Three doors, one room: a fleet piece, a sea crossing and the top bar's
# Admiralty chip all open THE ADMIRALTY — the ledger's own book 7 — never a
# second naval surface. The chip's data rides every map refresh.

func _update_admiralty_chip(overlay) -> void:
	if top_bar == null or not top_bar.has_method("update_admiralty"):
		return
	var summary = overlay.get("player_summary", {}) if overlay is Dictionary else {}
	top_bar.update_admiralty(summary if summary is Dictionary else {})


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


func _ui5_overlay_open() -> bool:
	return (codex != null and codex.is_open()) or (save_dialog != null and save_dialog.visible)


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


static func _ui6_bb_escape(text: String) -> String:
	"""Words that may carry a bracket (the player's own token, echoed) as
	text, never as a tag."""
	return text.replace("[", "\u0001").replace("]", "[rb]").replace("\u0001", "[lb]")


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
