extends "res://scripts/main_road.gd"

# =============================================================================
# main_orders.gd — orders on the map: clicking and dragging a corps, the order card, groups, directives and armies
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


func _on_stack_picked(key: String) -> void:
	# He is on screen already (his label was under the cursor): no camera move.
	if _own_field_marshal(key) and _order_input_ready():
		_select_marshal(key)


func _order_target_shown(key: String) -> String:
	var target := key.substr(key.find(":") + 1)
	return target if key.begins_with("dest:") else Utils.humanize_entity_name(target)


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


func _directive_show_reading(serial: int, placeholder: Dictionary) -> void:
	"""The list is slow to come: the card stands on "reading" meanwhile."""
	if serial != _directive_serial or serial != _directive_waiting or _order_card_open() \
			or _is_modal_dialog_open():
		return
	order_card.open_directive(placeholder, _order_card_avoid())
	_update_war_panel_visibility()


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


func _on_first_open_seen(screen: String) -> void:
	"""S14d (docs/TABLE_LESSON_SPEC.md §3): a surface drew its first-open line.
	The wizard and the popups own no api_client, so they say so on a signal and
	the acknowledgement goes out through the one request queue, once per
	screen per world (`api_client.note_first_open`)."""
	if api_client and api_client.has_method("note_first_open"):
		api_client.note_first_open(screen)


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
