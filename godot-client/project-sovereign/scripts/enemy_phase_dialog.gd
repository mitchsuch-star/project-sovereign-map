extends CanvasLayer

# =============================================================================
# PROJECT SOVEREIGN - Enemy Phase Dialog
# =============================================================================
# Displays enemy actions after player ends their turn.
# Shows full battle details: casualties, outcomes, conquests.
# Player must click Continue to proceed.
# =============================================================================

signal dismissed
# BD: a "⚔ View the field" link was clicked — main.gd opens the tableau
# over this dialog (layer 121 > 118); the dialog's input hold stands.
signal view_field_requested(payload: Dictionary)
# Session UI-5: a "⌖ <place>" link was clicked - the dialog closes the way
# Continue does, then main.gd pans the map to the region.
signal focus_region_requested(region: String)
# Row FUN, FUN-4 "the turn diet": the fold's "whole morning report" door — the
# dialog closes the way Continue does, then main.gd opens the Dispatch (R).
signal dispatch_requested

# UI References
@onready var panel_container = $PanelContainer
@onready var title_label = $PanelContainer/VBoxContainer/TitleLabel
@onready var content_label = $PanelContainer/VBoxContainer/ContentScroll/ContentLabel
@onready var continue_button = $PanelContainer/VBoxContainer/ContinueButton

# Color palette (matching main.gd). Nation header tints come from
# Utils.NATION_COLORS (single source, all 20 nations) — see _get_nation_color.
# S12 (UXR3-52): cd5c5c read 4.29 : 1 on the dialog's panel; the same hue, lighter.
const COLOR_ERROR = "d16969"

# IQ-2 (Sept 14, 2026) flip lever — true: a province taken FROM the player
# renders as a loss. Measured in the played collapse campaigns: France losing
# her own capital printed "Region captured: Paris" in COLOR_CONQUEST — the
# success green — because every capture line was coloured as a victory,
# whoever lost it. false = the pre-IQ-2 colours byte-for-byte.
const OUR_LOSS_READS_AS_LOSS := true
# The player's court on every shipped world — the same fact
# `_victor_is_player` below compares against.
const _PLAYER_NATION := "France"
# IQ-5 review (G): the reinforcement lines and the "ARMY DESTROYED!" line are
# coloured by the SIDE they are about (the battle's attacker for the former,
# the destroyed defender for the latter) — never by matching names in the
# prose. False = the side-blind colours, as IQ-5 first shipped them.
const IQ5_COLOUR_BY_SIDE := true
# SF7-X26 (Score Finish Step 7, the frames, Oct 5 2026): the result line was
# green only when FRANCE won, and every "forced to retreat!" line was red
# whoever retreated — so Bavaria, our ally, beating Mack printed in the
# colour of a defeat (seen in the live 5-turn session, turn 1). The backend
# stamps each side's standing toward the player on the battle event
# (`attacker_alignment` / `defender_alignment`: player, friend, foe or
# neutral — diplomacy has no fog) and the dialog colours by it. Absent
# stamps (an old payload) keep the France-only colours. False = those
# colours byte-for-byte.
const THE_COLOURS_KNOW_OUR_FRIENDS := true

# BD: tableau payloads for this phase's battles, indexed by the meta link.
var _diorama_payloads: Array = []
# Session UI-5: the day's end sounds once per phase (the first Continue), and
# the "enemy_phase" banner stands at the head of the sheet.
var _day_ended := false
var _banner: TextureRect = null
const BANNER_MIN_VIEW_H := 900.0

# Row PW: the report's title, in plain words — what the other courts did while
# the turn passed. (It first read "WHILE YOU WAITED"; the user, November 18:
# "isnt thematic or sensible".) The payload's key keeps its name.
const REPORT_TITLE := "THE ENEMY'S MOVES"


func _ensure_banner() -> void:
	var box: Node = $PanelContainer/VBoxContainer
	if _banner != null and is_instance_valid(_banner):
		box.remove_child(_banner)
		_banner.free()
	_banner = null
	# Row PW: on a short view (the first playtest's 2844 x 800 at Interface
	# Scale 1.8) the painting took a third of the window and left nine lines
	# for the report. Under BANNER_MIN_VIEW_H the words have the room.
	if get_viewport().get_visible_rect().size.y < BANNER_MIN_VIEW_H:
		return
	var w: float = panel_container.size.x
	if w < 200.0:
		w = get_viewport().get_visible_rect().size.x * 0.5
	_banner = Illustrations.make_banner("enemy_phase", w)
	if _banner == null:
		return
	box.add_child(_banner)
	box.move_child(_banner, title_label.get_index() + 1)


func _place_link(place: String) -> String:
	"""A '⌖ Place' link line (meta `focus:<region>`) - '' where the event named
	no place. The region reads through the humanize helper."""
	var key := place.strip_edges()
	if key == "" or key == "<null>" or key == "null":
		return ""
	return "[color=#" + Utils.COLOR_GOLD + "]    [url=focus:" + key + "]⌖ " \
		+ Utils.humanize_entity_name(key) + "[/url][/color]\n"


func _place_of(event: Dictionary, action: Dictionary) -> String:
	"""The place a battle event happened, from whichever field it carries:
	`location`, `region_name`, `region`, or the defender's own `location`."""
	for key in ["location", "region_name", "region", "battle_location"]:
		var v = event.get(key, null)
		if v is String and v != "":
			return v
	var dfn = event.get("defender", {})
	if dfn is Dictionary:
		var dl = dfn.get("location", null)
		if dl is String and dl != "":
			return dl
	var al = action.get("location", null)
	if al is String and al != "":
		return al
	return ""


func _ready():
	continue_button.set_meta("no_click_sfx", true)   # its handler plays the day's end
	# UXR3-F3: the reading scroll comes to rest on whole lines.
	Utils.keep_whole_lines(content_label)
	# Session UI-2: each court's move is a card (the marks are put in
	# `_format_action`; `card_underlay.gd` paints them behind the lines).
	Utils.card_page(content_label)
	# Connect button signal
	continue_button.pressed.connect(_on_continue_pressed)
	# BD: battle lines carry [url=diorama:N] view-field links.
	content_label.meta_clicked.connect(_on_content_meta_clicked)

	# PC15-18 (NV-P1 family): the dialog ignored the mouse wheel. The
	# RichTextLabel defaults to MOUSE_FILTER_STOP, so it consumed the wheel
	# event before its own ScrollContainer parent ever saw it — the same
	# defect the Strategic Ledger fixed in NV-6. PASS still delivers
	# _gui_input (the ⚔ View-the-field meta links keep working) and then
	# lets the parent scroll.
	content_label.mouse_filter = Control.MOUSE_FILTER_PASS

	# Row PW (the first playtest: "some sound lingers on after"): the armies'
	# march ends with the report, by whatever road it shut (Continue and the
	# view-field link were its only stops; a world swap's `hide_all` was not).
	visibility_changed.connect(_on_visibility_changed)

	# Hide by default
	hide()


func _on_visibility_changed() -> void:
	if not visible:
		AudioManager.stop_loop("march_long")

# ═══ Row PW "Plain Words" (November 18, 2026 — the first playtest) ═══════════
# "what happens on eenmy turns is opaque and ocnfusing … it seemd liek things
# randfomly flipped back to enemy control." The report was every court's every
# move in the order it was made; a province of the player's changing hands was
# one line among forty. It now OPENS on what changed for him — the backend's
# digest (`while_you_waited.digest`, on the end-turn response): the provinces
# he lost and won and why, his allies', his own battles, the enemies now beside
# him — and the courts' full list stands folded under it, one click away.

const WYW_FOLD_META := "wyw:more"
var _phase: Dictionary = {}
var _phase_turn := 0
var _digest: Dictionary = {}
var _courts_open := false
# The provinces the digest named as changed — the owner flashes them on the map
# when the report is put away.
var flash_regions: Array = []

# ═══ Row FUN, Session FUN-4 "the turn diet" (December 8, 2026) ═══════════════
# The review (GAMEPLAY_REVIEW_2026_11_25 §2 P3): a turn is mostly reading. The
# report now OPENS on five lines at most — the backend's `turn_head`: what
# changed for you (a province lost or taken, your corps' battles, a court
# turned against you, the enemy now beside you), the turn's marshal line, a
# goal met, a system that woke — and "+n more" folds open the rest: every
# changed province, the courts' own list, the whole report's door (R). A reply
# without a head (the backend's seam down, an old reply) reads as before.
const HEAD_DISPATCH_META := "head:dispatch"
const HEAD_GLYPHS := {"lost": "europe", "gained": "europe", "allies": "europe", "battle": "war",
		"turned": "threat", "beside": "march", "marshal": "trust", "goal": "medal",
		"woke": "intel", "quiet": "turn"}
var _head: Dictionary = {}


func _has_head() -> bool:
	var lines = _head.get("lines", [])
	return lines is Array and not (lines as Array).is_empty()


func _head_ink(row: Dictionary) -> String:
	if str(row.get("kind", "")) == "woke":
		return Utils.COLOR_GOLD
	match str(row.get("tone", "")):
		"good":
			return Utils.COLOR_SUCCESS
		"bad":
			return COLOR_ERROR
		"warn":
			return Utils.COLOR_WARNING
		"voice":
			return Utils.COLOR_MARSHAL
	return Utils.COLOR_INFO


func _head_rows(rows) -> String:
	"""The head's rows, each in its tone, with the digest rows' own links
	(⌖ show on the map, ⚔ View the field)."""
	var out := ""
	if not (rows is Array):
		return out
	for row in rows:
		if not (row is Dictionary):
			continue
		var text := str(row.get("text", "")).strip_edges()
		if text == "":
			continue
		var ink := _head_ink(row)
		var mark := str(HEAD_GLYPHS.get(str(row.get("kind", "")), "turn"))
		out += "  " + Utils.bb_glyph(mark, 16, ink) + " [color=#" + ink + "]" + text + "[/color]"
		var place := str(row.get("region", ""))
		if place != "" and place != "<null>":
			out += "  [color=#" + Utils.COLOR_GOLD + "][url=focus:" + place + "]⌖ show on the map[/url][/color]"
		var field := _wyw_field_link(row)
		if field != "":
			out += "  " + field
		out += "\n"
	return out


func _head_block() -> String:
	var out := "[font=" + Utils.TITLE_FONT + "][color=#" + Utils.COLOR_GOLD + "]WHAT CHANGED FOR YOU[/color][/font]\n"
	return out + _head_rows(_head.get("lines", []))


func _head_fold_line(open: bool) -> String:
	"""Folded: "▸ +n more · m moves by the other courts"; open: the line that
	folds it again."""
	if open:
		return "\n[color=#" + Utils.COLOR_GOLD + "][url=" + WYW_FOLD_META + "]▾ Fold it again[/url][/color]\n"
	var parts := PackedStringArray()
	var more := int(_head.get("more", 0))
	if more > 0:
		parts.append("+" + str(more) + " more")
	var moves := _courts_count()
	if moves > 0:
		parts.append(Utils.plural(moves, "move") + " by the other courts")
	elif _phase.has("fog_hidden_summary"):
		parts.append("what the fog hid")
	if parts.is_empty():
		parts.append("the whole report")
	return "\n[color=#" + Utils.COLOR_GOLD + "][url=" + WYW_FOLD_META + "]▸ " + " · ".join(parts) + "[/url][/color]\n"


func _head_dispatch_door() -> String:
	# The key as the player bound it (`Keys.hint`: "(R)" by default).
	var key := Keys.hint("dispatch")
	return "\n[color=#" + Utils.COLOR_GOLD + "][url=" + HEAD_DISPATCH_META \
		+ "]The whole morning report is on the Dispatch screen" + (" " + key if key != "" else "") \
		+ " ▸[/url][/color]\n"


func digest_has_news(digest) -> bool:
	"""True when the digest names anything of the player's that changed."""
	if not (digest is Dictionary) or (digest as Dictionary).is_empty():
		return false
	return not bool((digest as Dictionary).get("quiet", true))


func _wyw_rows(rows, more: int, ink: String, glyph: String) -> String:
	var out := ""
	if not (rows is Array):
		return out
	for row in rows:
		if not (row is Dictionary):
			continue
		var line := str(row.get("line", "")).strip_edges()
		if line == "":
			continue
		out += "  " + Utils.bb_glyph(glyph, 16, ink) + " [color=#" + ink + "]" + line + "[/color]"
		var place := str(row.get("region", row.get("at", row.get("place", ""))))
		if place != "" and place != "<null>":
			out += "  [color=#" + Utils.COLOR_GOLD + "][url=focus:" + place + "]⌖ show on the map[/url][/color]"
		var field := _wyw_field_link(row)
		if field != "":
			out += "  " + field
		out += "\n"
	if more > 0:
		out += "  [color=#" + Utils.COLOR_INFO + "]… and " + str(more) + " more[/color]\n"
	return out


func _wyw_field_link(row: Dictionary) -> String:
	"""A digest battle row's "⚔ View the field" — the phase's own battle event
	for the same place and pair, when it carried a tableau."""
	if not row.has("ours") or not row.has("theirs"):
		return ""
	var place := str(row.get("place", ""))
	var names := [str(row.get("ours", "")), str(row.get("theirs", ""))]
	var nations = _phase.get("nations", {})
	if not (nations is Dictionary):
		return ""
	for court_key in nations:
		var nd = nations[court_key]
		if not (nd is Dictionary):
			continue
		for action in nd.get("actions", []):
			if not (action is Dictionary):
				continue
			for ev in action.get("events", []):
				if typeof(ev) != TYPE_DICTIONARY or str(ev.get("type", "")) != "battle":
					continue
				if str(ev.get("location", "")) != place:
					continue
				var att = ev.get("attacker", {})
				var dfn = ev.get("defender", {})
				var a := Utils.humanize_entity_name(str(att.get("name", "") if att is Dictionary else ""))
				var d := Utils.humanize_entity_name(str(dfn.get("name", "") if dfn is Dictionary else ""))
				if not (a in names and d in names):
					continue
				var diorama = ev.get("diorama")
				if not (diorama is Dictionary) or (diorama as Dictionary).is_empty():
					continue
				_diorama_payloads.append(diorama)
				var open_day: bool = str(row.get("result", "")) == "open"
				return "[color=#" + Utils.COLOR_GOLD + "][url=diorama:" \
					+ str(_diorama_payloads.size() - 1) + "]⚔ " \
					+ ("open the battle" if open_day else "view") + "[/url][/color]"
	return ""


func _wyw_block() -> String:
	"""The digest, in plain words: what the player lost and won, his allies',
	his battles, who now stands beside him."""
	var d := _digest
	var out := ""
	if d.is_empty():
		return out
	out += "[font=" + Utils.TITLE_FONT + "][color=#" + Utils.COLOR_GOLD + "]WHAT CHANGED FOR YOU[/color][/font]\n"
	if bool(d.get("quiet", true)):
		out += "  [color=#" + Utils.COLOR_INFO + "]Nothing of yours changed hands and none of your corps fought.[/color]\n\n"
		return out
	var lost = d.get("lost", [])
	if lost is Array and not lost.is_empty():
		out += "[color=#" + COLOR_ERROR + "][b]You lost[/b][/color]\n"
		out += _wyw_rows(lost, int(d.get("lost_more", 0)), COLOR_ERROR, "europe")
	var gained = d.get("gained", [])
	if gained is Array and not gained.is_empty():
		out += "[color=#" + Utils.COLOR_SUCCESS + "][b]You gained[/b][/color]\n"
		out += _wyw_rows(gained, int(d.get("gained_more", 0)), Utils.COLOR_SUCCESS, "europe")
	var f_lost = d.get("friends_lost", [])
	var f_gained = d.get("friends_gained", [])
	if (f_lost is Array and not f_lost.is_empty()) or (f_gained is Array and not f_gained.is_empty()):
		out += "[color=#" + Utils.COLOR_TEXT + "][b]Your allies[/b][/color]\n"
		out += _wyw_rows(f_lost, int(d.get("friends_lost_more", 0)), COLOR_ERROR, "europe")
		out += _wyw_rows(f_gained, int(d.get("friends_gained_more", 0)), Utils.COLOR_SUCCESS, "europe")
	var battles = d.get("battles", [])
	if battles is Array and not battles.is_empty():
		out += "[color=#" + Utils.COLOR_TEXT + "][b]Your battles[/b][/color]\n"
		for row in battles:
			if not (row is Dictionary):
				continue
			var ink: String = Utils.COLOR_INFO
			match str(row.get("result", "")):
				"won":
					ink = Utils.COLOR_SUCCESS
				"lost":
					ink = COLOR_ERROR
				"open":
					ink = Utils.COLOR_WARNING
			out += _wyw_rows([row], 0, ink, "war")
		if int(d.get("battles_more", 0)) > 0:
			out += "  [color=#" + Utils.COLOR_INFO + "]… and " + str(int(d.get("battles_more", 0))) + " more[/color]\n"
	# (Row IC, Session 2b: the rows that stood here — a French marshal moved
	# by the enemy's logic — went with that engine. A man on his task to
	# prove himself reports with the standing orders and the turn's events.)
	var beside = d.get("beside", [])
	if beside is Array and not beside.is_empty():
		out += "[color=#" + Utils.COLOR_WARNING + "][b]Now next to you[/b][/color]\n"
		out += _wyw_rows(beside, int(d.get("beside_more", 0)), Utils.COLOR_WARNING, "march")
	var keep := str(d.get("keep_it", "")).strip_edges()
	if keep != "":
		out += "  [color=#" + Utils.COLOR_INFO + "]" + keep + "[/color]\n"
	return out + "\n"


func _courts_count() -> int:
	var n := 0
	var nations = _phase.get("nations", {})
	if nations is Dictionary:
		for court_key in nations:
			var nd = nations[court_key]
			if nd is Dictionary:
				n += (nd.get("actions", []) as Array).size()
	return n


func show_enemy_phase(enemy_phase: Dictionary, turn: int, digest: Dictionary = {}, head: Dictionary = {}):
	"""Display enemy phase with full battle details. Row PW: `digest` (the
	end-turn response's `while_you_waited`) leads the sheet; with one in hand
	the courts' list is folded under it. Row FUN, FUN-4: `head` (the
	response's `turn_head`) opens it instead — five lines, the rest folded."""
	_phase = enemy_phase
	_phase_turn = turn
	_digest = digest if digest is Dictionary else {}
	_head = head if head is Dictionary else {}
	_courts_open = _digest.is_empty() and not _has_head()     # no digest (an old reply): the list, as before
	flash_regions = []
	var flash = _digest.get("flash", [])
	if flash is Array:
		flash_regions = flash.duplicate()
	AudioManager.start_loop("march_long")  # the armies of Europe on the move
	_render_phase()

	# Show the dialog
	show()
	# July 18, 2026 viewport sweep: fit to the CURRENT logical viewport.
	# Interface Scale (content_scale_factor, up to 2.0) divides the logical
	# viewport, so a fixed authored rect can push the action row off-screen.
	# Runs AFTER show() so layout has settled.
	# Session UI-4 (November 12, 2026): a reading window that fits its report
	# (the three interim readers: "the card is small and the content scrolls
	# beyond view") — the reading share, then the scroll sized to the report.
	_fit_window()
	_connect_entry_snap()


func _fit_window() -> void:
	Utils.set_reading_share($PanelContainer, Vector2(0.5, 0.85), Vector2(820.0, 980.0))
	Utils.clamp_centered_panel($PanelContainer)
	Utils.fit_reading_window($PanelContainer, $PanelContainer/VBoxContainer/ContentScroll, content_label)


func _render_phase() -> void:
	"""The sheet's words: the digest, then the courts' list (or the line that
	opens it)."""
	var enemy_phase := _phase
	var turn := _phase_turn

	# DEBUG: Print received enemy_phase structure
	print("[GODOT_ENEMY_PHASE] ═══════════════════════════════════════")
	print("[GODOT_ENEMY_PHASE] Received enemy_phase for turn ", turn)
	print("[GODOT_ENEMY_PHASE] Keys: ", enemy_phase.keys())
	print("[GODOT_ENEMY_PHASE] total_actions: ", enemy_phase.get("total_actions", "MISSING"))

	# Set title
	title_label.text = (REPORT_TITLE + " · TURN %d") % turn if not _digest.is_empty() \
		else "ENEMY PHASE - Turn %d" % turn

	# Build content
	_diorama_payloads = []
	_day_ended = false
	var content = _head_block() if _has_head() else _wyw_block()
	if _has_head():
		# Row FUN, FUN-4: the head, then its fold; opened, the rest of the
		# turn's rows and the courts' own list beneath it.
		content += _head_fold_line(_courts_open)
		if not _courts_open:
			content_label.text = Utils.dress_heads(content)
			_ensure_banner()
			return
		var rest := _head_rows(_head.get("rest", []))
		if rest != "":
			content += rest
		content += "\n"
	elif not _digest.is_empty() and not _courts_open:
		# The courts' own list, folded: one line that opens it.
		var moves := _courts_count()
		if moves > 0 or enemy_phase.has("fog_hidden_summary"):
			var said := "Everything else that happened"
			if moves > 0:
				said += " — " + Utils.plural(moves, "move") + " by the other courts"
			content += "[color=#" + Utils.COLOR_GOLD + "][url=" + WYW_FOLD_META + "]▸ " + said + "[/url][/color]\n"
		content_label.text = Utils.dress_heads(content)
		_ensure_banner()
		return
	if not _digest.is_empty() and not _has_head():
		content += "[color=#" + Utils.COLOR_GOLD + "][url=" + WYW_FOLD_META + "]▾ Everything else that happened[/url][/color]\n\n"

	var nations = enemy_phase.get("nations", {})
	var total_actions = enemy_phase.get("total_actions", 0)

	print("[GODOT_ENEMY_PHASE] nations count: ", nations.size())
	for n in nations:
		var nd = nations[n]
		print("[GODOT_ENEMY_PHASE]   ", n, ": ", nd.get("action_count", 0), " actions")
		var acts = nd.get("actions", [])
		for i in range(acts.size()):
			var act = acts[i]
			print("[GODOT_ENEMY_PHASE]     [", i, "] ai_action=", act.get("ai_action", {}))
			print("[GODOT_ENEMY_PHASE]     [", i, "] has events=", act.has("events"), " count=", act.get("events", []).size() if act.has("events") else 0)

	if enemy_phase.has("fog_hidden_summary"):
		# PL-4: Fog hid all enemy actions — show Berthier fog summary
		var fog_messages = enemy_phase.get("fog_hidden_summary", [])
		for msg in fog_messages:
			content += "[color=#" + Utils.COLOR_INFO + "]" + msg + "[/color]\n"
	elif total_actions == 0:
		# S14G-27 (Pre-Deploy S14h part 2, October 26, 2026): this arm was
		# believed to carry the quiet turns and never did - the backend sends
		# no payload for a phase with nothing in it, and a phase of fog alone
		# carries `fog_hidden_summary` (the arm above). Fog with no war/truce
		# court never reaches this dialog at all: main.gd prints its one line
		# to the terminal (`_enemy_phase_is_quiet_fog`). Kept as the fallback
		# for a payload that is neither. (Row PW: under a digest it follows it.)
		content += "[color=#" + Utils.COLOR_INFO + "]No enemy actions this turn.[/color]"
	else:
		# Session UI-6 (F19): the report opens on ONE summary line - what the
		# phase held, counted from the entries' own kinds - before the entries.
		if Utils.explanations_folded():
			var summary := _phase_summary(nations)
			if summary != "":
				content += Utils.bb_glyph("war", 18, Utils.COLOR_GOLD) + " [color=#" + Utils.COLOR_GOLD + "][b]" + summary + "[/b][/color]\n\n"
		for nation in nations:
			var nation_data = nations[nation]
			var action_count = nation_data.get("action_count", 0)

			# Nation header with colored name
			var nation_color = _get_nation_color(nation)
			# Session UI-2: the court's flag leads its name.
			content += Utils.bb_flag(str(nation), 16) + "[color=#" + nation_color + "][b]" + Utils.display_nation_name(nation).to_upper() + "[/b][/color]\n"
			# Session UI-5 interim fix (Nov 13): the short stray rule under the heading is gone.

			# Process each action
			var actions = nation_data.get("actions", [])
			for action in actions:
				var entry_text: String = _format_action(action)
				if Utils.explanations_folded():
					entry_text = _lighten_details(entry_text)   # Session UI-6: detail in a lighter ink
				content += entry_text

			content += "\n"

	# CA9-F7: courts that acted but whose actions were entirely fogged.
	# Its OWN key, appended AFTER the nation blocks — `fog_hidden_summary`
	# above branches INSTEAD of the loop, so reusing that key would have
	# deleted every visible action.
	var hidden_courts = enemy_phase.get("fog_hidden_nations", [])
	if hidden_courts.size() > 0 and not enemy_phase.has("fog_hidden_summary"):
		content += "[color=#" + Utils.COLOR_INFO + "]" + "─".repeat(28) + "[/color]\n"
		for line in hidden_courts:
			content += "[color=#" + Utils.COLOR_INFO + "]" + str(line) + "[/color]\n"

	if _has_head():
		content += _head_dispatch_door()   # Row FUN, FUN-4: the whole report's door (R)

	# Set content
	content_label.text = Utils.dress_heads(content)
	_ensure_banner()


# Session UI-6 (F19) -----------------------------------------------------------
# The detail lines of an entry were COLOR_ERROR / COLOR_INFO / the report grey on
# the crimson-navy ground; the readers asked for a lighter ink. Each is lifted
# toward white (the same hue) so the detail reads >= 4.5 : 1 on the ground.
const DETAIL_LIFT := 0.35
const DETAIL_GROUND := Color(0.102, 0.102, 0.18, 1.0)   # the dialog's own fill (enemy_phase_dialog.tscn)
var _snap_tick := 0
var _snap_wired := false


func _detail_hex(hex: String) -> String:
	"""A detail ink: `hex` lightened until it reads >= 4.5 : 1 on the dialog's
	ground (one lift, then more only if the hue still falls short)."""
	var c := Color.html("#" + hex)
	var lift := DETAIL_LIFT
	var out := c.lightened(lift)
	while _contrast(out, DETAIL_GROUND) < 4.5 and lift < 0.95:
		lift += 0.1
		out = c.lightened(lift)
	return out.to_html(false)


func _contrast(a: Color, b: Color) -> float:
	var la := _rel_lum(a)
	var lb := _rel_lum(b)
	return (maxf(la, lb) + 0.05) / (minf(la, lb) + 0.05)


func _rel_lum(c: Color) -> float:
	var ch: Array = []
	for v in [c.r, c.g, c.b]:
		var f: float = float(v)
		ch.append(f / 12.92 if f <= 0.03928 else pow((f + 0.055) / 1.055, 2.4))
	return 0.2126 * float(ch[0]) + 0.7152 * float(ch[1]) + 0.0722 * float(ch[2])


func _lighten_details(entry: String) -> String:
	"""The folded page's detail lines (the four-space indented `[color=#..]` runs)
	in a lighter ink; the heading line of an entry and every word stay as they are."""
	var inks: Array = [COLOR_ERROR, Utils.COLOR_INFO, Utils.toned_hex(Utils.COLOR_REPORT)]
	for hex in inks:
		entry = entry.replace("[color=#" + str(hex) + "]    ", "[color=#" + _detail_hex(str(hex)) + "]    ")
	return entry


func _phase_summary(nations: Dictionary) -> String:
	"""'3 battles · 2 captures · Austria advances' - counted from the entries' own
	events (a battle / assault is a battle; a province changing hands, on any
	event, is one capture per entry), and the courts that marched named."""
	var battles := 0
	var captures := 0
	var movers: Array = []
	for nation in nations:
		var nd = nations[nation]
		if not (nd is Dictionary):
			continue
		var moved := false
		for action in nd.get("actions", []):
			if not (action is Dictionary):
				continue
			var ai_action = action.get("ai_action", {})
			var kind := str(ai_action.get("action", "")) if ai_action is Dictionary else ""
			if kind in ["move", "forced_march"]:
				moved = true
			var captured := false
			var evs = action.get("events", [])
			if evs is Array:
				for ev in evs:
					if typeof(ev) != TYPE_DICTIONARY:
						continue
					var et := str(ev.get("type", ""))
					if et == "battle" or et == "garrison_assault":
						battles += 1
					if et == "conquest" or bool(ev.get("region_conquered", false)) \
							or (et == "move" and str(ev.get("captured_from", "")) != ""):
						captured = true
			if captured:
				captures += 1
				moved = true
		if moved:
			movers.append(Utils.display_nation_name(str(nation)))
	var parts: Array = []
	if battles > 0:
		parts.append("%d battle%s" % [battles, "" if battles == 1 else "s"])
	if captures > 0:
		parts.append("%d capture%s" % [captures, "" if captures == 1 else "s"])
	if movers.size() == 1:
		parts.append(str(movers[0]) + " advances")
	elif movers.size() == 2:
		parts.append(str(movers[0]) + " and " + str(movers[1]) + " advance")
	elif movers.size() > 2:
		parts.append("%d courts advance" % movers.size())
	if parts.is_empty():
		var n := 0
		for nation in nations:
			n += 1
		parts.append("1 court acts" if n == 1 else "%d courts act" % n)
	return " · ".join(PackedStringArray(parts))


func _connect_entry_snap() -> void:
	"""The scroll comes to rest on a whole entry: once the bar stops moving, an
	entry cut by the top edge is brought to its head (or the next one's)."""
	if _snap_wired:
		return
	var sc: ScrollContainer = $PanelContainer/VBoxContainer/ContentScroll
	_snap_wired = true
	sc.get_v_scroll_bar().value_changed.connect(func(_v: float):
		_snap_tick += 1
		var mine := _snap_tick
		await get_tree().create_timer(0.2).timeout
		if mine == _snap_tick and visible:
			_snap_to_entry())


func _entry_tops() -> Array:
	"""[[top_y, bottom_y], ...] of every card, in the label's own coordinates -
	empty if the label's paragraphs disagree with the text's (no guess)."""
	var text := Utils.flatten_tables(content_label.text)
	if text.find(Utils.CARD_CLOSE) < 0:
		return []
	var count: int = content_label.get_paragraph_count()
	if count != text.count("\n") + 1:
		return []
	var box: StyleBox = content_label.get_theme_stylebox("normal")
	var top: float = box.get_margin(SIDE_TOP) if box != null else 0.0
	var foot := float(content_label.get_content_height())
	var out: Array = []
	for card in Utils.CARD_UNDERLAY.cards_in(text):
		var first: int = card[0]
		var last: int = card[1]
		if first >= count:
			continue
		var y0: float = top + content_label.get_paragraph_offset(first)
		var y1: float = top + (content_label.get_paragraph_offset(last + 1) if last + 1 < count else foot)
		out.append([y0, y1])
	return out


func _snap_to_entry() -> void:
	var sc: ScrollContainer = $PanelContainer/VBoxContainer/ContentScroll
	var bar := sc.get_v_scroll_bar()
	var sv := float(sc.scroll_vertical)
	if sv >= bar.max_value - bar.page - 2.0:
		return   # at the foot: the last entry is whole by being last
	var cards := _entry_tops()
	for i in range(cards.size()):
		var y0: float = cards[i][0]
		var y1: float = cards[i][1]
		if sv > y0 + 1.0 and sv < y1:
			var target := y0
			if sv - y0 > (y1 - y0) * 0.5 and i + 1 < cards.size():
				target = float(cards[i + 1][0])
			sc.scroll_vertical = int(target)
			return


func _format_action(action: Dictionary) -> String:
	"""Format a single action with full details."""
	var result = ""

	# DEBUG: Print entire action to see what's coming through
	print("[ENEMY_PHASE_DEBUG] action keys: ", action.keys())
	if action.has("events"):
		print("[ENEMY_PHASE_DEBUG] events: ", action.get("events"))
	else:
		print("[ENEMY_PHASE_DEBUG] NO events key in action!")

	var ai_action = action.get("ai_action", {})
	# PT-G5(a): humanized ONCE at extraction, so every interpolation below
	# inherits it. Six sites rendered the raw camelCase key ~84 times in
	# one campaign, with the correctly spaced name three lines below in
	# `enemy_voice` — which the BACKEND humanizes.
	var marshal_name = Utils.humanize_entity_name(str(ai_action.get("marshal", "")))
	var action_type = ai_action.get("action", "unknown")
	# PT-G5(a): humanized with the marshal, not left raw beside it.
	var target = Utils.humanize_entity_name(str(ai_action.get("target", "")))
	var nation = action.get("nation", "")
	# UXR3-F9 (Pre-Deploy S12 part 2): an action with no `ai_action` (a battle
	# result handed on as-is) printed "- unknown". The battle names the mover
	# and the verb; with no battle either, the nation acts.
	if not (ai_action is Dictionary) or not ai_action.has("action"):
		# T0-A TURN-1 (November 6, 2026; GR-51): a court's crash row — `action`
		# is "error" and the row carries no move; its own arm below says so.
		if str(action.get("action", "")) == "error":
			action_type = "error"
		for ev in action.get("events", []):
			if ev is Dictionary and str(ev.get("type", "")) == "battle":
				var att = ev.get("attacker", {})
				var dfn = ev.get("defender", {})
				marshal_name = Utils.humanize_entity_name(str(att.get("name", "") if att is Dictionary else ""))
				target = Utils.humanize_entity_name(str(dfn.get("name", "") if dfn is Dictionary else ""))
				action_type = "attack"
				break
		if action_type == "unknown":
			action_type = "acts"

	# Basic action line — admin actions (build/repair/recruit) may not have a marshal
	var action_str = ""
	if marshal_name != "":
		action_str = marshal_name + " "
	elif nation != "":
		action_str = Utils.display_nation_name(nation) + " "

	# Detect bombardment (AI sends action="attack" but result has bombardment_result)
	var is_bombardment = action.has("bombardment_result")
	# IQ-2: the action line's colour — a march that takes OUR province is a loss.
	var line_color = Utils.COLOR_TEXT

	match action_type:
		"attack":
			if is_bombardment:
				action_str += "bombards " + target
			else:
				action_str += "attacks " + target
		"move":
			action_str += "moves to " + target
			# FA-N33 (slice 11): a province changing hands is not a march.
			# The event has carried `captured_from` since PT-E5 and this arm
			# read only the destination, so an enemy army walking unopposed
			# into a French province rendered as routine movement — while
			# the player's own mirror march says "Bohemia falls to France!"
			# and asks what to do with it.
			#
			# Review round: the first cut of this arm read `action.get(...)`.
			# The backend stamps the capture on `events[0]`, and the action
			# dict is the executor RESULT — measured, its top-level keys are
			# exactly [action_info, action_summary, drill_cancelled, events,
			# message, new_state, success]. So the arm was production-dead,
			# and the pin that was meant to prove it was a source-text grep
			# for the wrong expression. Read the event.
			var taken_from = ""
			var fate = ""
			var taken_event: Dictionary = {}
			for mv in action.get("events", []):
				if typeof(mv) != TYPE_DICTIONARY:
					continue
				if str(mv.get("type", "")) != "move":
					continue
				if str(mv.get("captured_from", "")) == "":
					continue
				taken_from = str(mv.get("captured_from", ""))
				fate = str(mv.get("capture_choice", ""))
				taken_event = mv
				break
			if taken_from != "":
				# DDB-56: ours or a friend's (`_taken_from_player`).
				if _taken_from_player(taken_event):
					line_color = COLOR_ERROR
				# S14G-X10: an ally's ground retaken from an enemy is handed
				# back, not "fallen" - said in the liberation's own words.
				var move_home := _liberated_court(taken_event)
				if move_home != "":
					action_str += " — " + target + " is handed back to " + move_home
				else:
					action_str += " — " + target + " falls"
				action_str += " (was " + Utils.display_nation_name(taken_from) + ")"
				if fate == "plunder":
					action_str += " and is sacked"
				elif fate == "secure":
					action_str += " and is secured"
		"forced_march":
			# PT-D4: a 3+ hop chain collapsed server-side into one line —
			# origin (when scouted) → each stage → terminus, losses summed.
			var fm = action.get("forced_march", {})
			var fm_stages: Array = fm.get("stages", [])
			var fm_route = ""
			if fm.has("from"):
				fm_route = str(fm.get("from")) + " → "
			for fm_i in range(fm_stages.size()):
				if fm_i > 0:
					fm_route += " → "
				fm_route += str(fm_stages[fm_i])
			if fm_route == "":
				fm_route = target
			action_str += "drives a forced march — " + fm_route
			var fm_losses = int(fm.get("march_losses", 0))
			if fm_losses > 0:
				action_str += " (" + Utils.format_number(fm_losses) + " lost on the march)"
		"defend":
			action_str += "defends"
		"fortify":
			action_str += "fortifies position"
		"unfortify":
			action_str += "abandons fortified position"
		"drill":
			action_str += "drills troops"
		"stance_change":
			action_str += "changes stance to " + target
		"retreat":
			action_str += "retreats to " + target
		"wait":
			action_str += "holds position"
		"recruit":
			action_str += "recruits troops"
			# SR-7d DC-3b (DOCTRINES_SPEC §4): the doctrine's own term only, from
			# a structured field (the CA8-6 idiom) — "the Hereditary Lands, ×0.85".
			# SF-DC-1: off the ACTION entry — the executor's result carries
			# the note; `ai_action` is the AI's decision, which never did.
			var dnote = action.get("doctrine_note", "")
			if dnote is String and dnote != "":
				action_str += " (" + dnote + ")"
		"error":
			# T0-A TURN-1 (GR-51): the court's turn raised; what it had done
			# stands, the rest was skipped; the rail carries the same notice.
			action_str += "did not complete its turn — an error was recorded"
			line_color = COLOR_ERROR
		"scout":
			action_str += "scouts " + target
		"build":
			var building_type = ai_action.get("building_type", "building").replace("_", " ")
			action_str += "builds " + building_type + " at " + target
		"repair":
			action_str += "repairs " + target
		# --------------------------------------------------------
		# CA8-6 (creative audit, Aug 4 2026): six AI-reachable verbs
		# fell through to action_type.replace("_", " ") and printed the
		# debug token -- live-proven as "Deroy grant dotation Bohemia",
		# "ArchdukeCharles grant pension" and "Castanos form square",
		# 12% of one campaign's AI actions. That is exactly the failure
		# CLAUDE.md's Don't-Do list names.
		#
		# Sourced from STRUCTURED FIELDS, deliberately NOT by piping the
		# server's `message`: that prose is second-person player-addressed
		# feedback ("Sire", "Use 'unfortify'"), and the fog filter gates
		# on a marshal's DESTINATION while a raw move message names the
		# ORIGIN unconditionally -- PT-D4 withholds origin below FULL
		# intel. Both hazards are avoided by never reading that field.
		# --------------------------------------------------------
		"grant_dotation":
			if target != "":
				action_str += "is endowed with " + target
			else:
				action_str += "is endowed with an estate"
		"grant_pension":
			action_str += "is granted a rente upon the treasury"
		"form_square":
			action_str += "forms square"
		"break_square":
			action_str += "breaks from square"
		"garrison":
			if target != "":
				action_str += "detaches a garrison at " + target
			else:
				action_str += "detaches a garrison"
		"naval_expedition":
			if target != "":
				action_str += "embarks an expedition for " + target
			else:
				action_str += "embarks an expedition"
		"acts":
			action_str += "acts" if action_str != "" else "An enemy court acts"
		_:
			action_str += action_type.replace("_", " ")
			if target:
				action_str += " " + target

	# Session UI-2: the move is a card, led by the glyph of its kind (a loss to
	# us takes the red tone); the card closes at the end of this function.
	var card_hex: String = COLOR_ERROR if line_color == COLOR_ERROR else Utils.COLOR_GOLD
	var first_glyph := Utils.bb_glyph(_action_glyph(action, str(action_type), is_bombardment), 18, card_hex) + " "
	var outcome_badge := _outcome_badge_for(action)
	_badge_on_first_line = not outcome_badge.is_empty()
	if outcome_badge.is_empty():
		result += Utils.card_open(card_hex) + first_glyph
		result += "[color=#" + line_color + "]- " + action_str + "[/color]\n"
	else:
		# Session UI-5 interim fix (Nov 13, F19): the outcome badge ends the first line
		result += Utils.card_open(card_hex) + "[table=2][cell expand=1]" + first_glyph
		result += "[color=#" + line_color + "]- " + action_str + "[/color][/cell]"
		result += "[cell padding=10,0,2,0]" + _outcome_badge_run(outcome_badge) + "[/cell][/table]\n"

	# Check for battle events
	var events = action.get("events", [])
	print("[ENEMY_PHASE_DEBUG] events count: ", events.size() if events else 0)
	for i in range(events.size()):
		var event = events[i]
		print("[ENEMY_PHASE_DEBUG] event[", i, "] type: ", event.get("type", "NO TYPE"))
		if event.get("type") == "battle":
			AudioManager.play("cannon_distant")
			print("[ENEMY_PHASE_DEBUG] Calling _format_battle for battle event")
			# Pass the action line's own pair so the battle block does not
			# restate it: "- Mack attacks Ney" was immediately followed by
			# "Mack attacks Ney" under the battle name, every single turn.
			result += _format_battle(event, marshal_name, str(target), _place_of(event, action))
		elif event.get("type") == "bombardment":
			print("[ENEMY_PHASE_DEBUG] Calling _format_bombardment for bombardment event")
			result += _format_bombardment(event)
			result += _field_link(event)   # row BA, BA-2: the cannonade's tableau
		elif event.get("type") == "garrison_assault":
			# FA-23 / FA-N21 (slice 11): the assault on a garrison has no
			# marshal on the defending side, so no arm here matched it and
			# the dialog printed the action line alone — "Mack attacks
			# Rhineland" — with no losses, no remaining strength, nothing.
			# Built from the STRUCTURED event, never the server `message`
			# (FA-N21's own requirement, and the reason both rows share
			# this fix).
			AudioManager.play("cannon_distant")
			var ga_region = str(event.get("region", "the works"))
			var ga_lost = int(event.get("garrison_losses", 0))
			var ga_left = int(event.get("garrison_remaining", 0))
			var ga_att = int(event.get("attacker_losses", 0))
			# SF7-X26: whose garrison it was decides the colour — red was
			# right for ours and wrong for a foe's.
			var ga_colour := COLOR_ERROR
			var ga_standing := _standing(event, "defender")
			if ga_standing != "":
				ga_colour = _standing_colour(ga_standing, false)
			result += "[color=#" + ga_colour + "]    Assault on the garrison of " + ga_region + "[/color]\n"
			result += _place_link(str(event.get("region", "")))
			result += "[color=#" + ga_colour + "]      Garrison: " + _format_number(ga_lost)
			result += " lost, " + _format_number(ga_left) + " still under arms[/color]\n"
			if ga_att > 0:
				result += "[color=#" + Utils.COLOR_INFO + "]      The assault cost them "
				result += _format_number(ga_att) + ".[/color]\n"
			result += _field_link(event)   # row BA, BA-2: the wall that held
		elif event.get("type") == "garrison_destroyed":
			AudioManager.play("cannon_distant")
			var gd_region = str(event.get("region", "the works"))
			result += "[color=#" + COLOR_ERROR + "]    The garrison of " + gd_region + " is destroyed.[/color]\n"
			result += _place_link(str(event.get("region", "")))
			result += _field_link(event)   # row BA, BA-2: the wall stormed, or yielded
		elif event.get("type") == "conquest":
			var region = event.get("region", "territory")
			var capture_choice = event.get("capture_choice", "")
			var choice_str = ""
			if capture_choice == "plunder":
				choice_str = " (plundered)"
			elif capture_choice == "secure":
				choice_str = " (secured)"
			# IQ-2: both conquest producers stamp `captured_from` (WO-9) — a
			# province taken from us is a loss, not a victory in green.
			var conquest_color = COLOR_ERROR if _taken_from_player(event) else Utils.COLOR_CONQUEST
			# Session UI-5: a province lost to the enemy tolls the bell (the
			# cue's own throttle and voice cap keep a run of losses to one toll).
			if _taken_from_player(event):
				AudioManager.play("bell_toll")
			# LV-10 (row EP F2): whom it was taken from — the movement
			# branch's " (was X)" (FA-N33), the same field, the same words.
			var conquest_from = str(event.get("captured_from", ""))
			var conquest_was = ""
			if conquest_from != "":
				conquest_was = " (was " + Utils.display_nation_name(conquest_from) + ")"
			# SF7-X31: a garrison under the collapse line gives way rather
			# than fight — said, where the capture alone read as a mystery
			# after the assault's "still under arms".
			var gave_way := int(event.get("garrison_gave_way", 0))
			if gave_way > 0:
				result += "[color=#" + conquest_color + "]    The last " + _format_number(gave_way) + " of the garrison of " + str(region) + " give way.[/color]\n"
			# S14G-X10: a liberation reads as one, in the battle arm's own words.
			var conquest_home := _liberated_court(event)
			if conquest_home != "":
				result += "[color=#" + conquest_color + "]    " + str(region).to_upper() + " HANDED BACK TO " + conquest_home.to_upper() + conquest_was + "[/color]\n"
			else:
				result += "[color=#" + conquest_color + "]    Region captured: " + region + conquest_was + choice_str + "[/color]\n"
			result += _place_link(str(region))

	# Berthier's After-Action Report (if battle occurred)
	if action.has("battle_report"):
		result += _format_berthier_report(action.battle_report)

	# Bombardment report (if bombardment occurred)
	if action.has("bombardment_result"):
		result += _format_bombardment_report(action.bombardment_result)

	# Session 66: Reinforcement messages (from coordinated battles)
	if action.has("reinforcement_messages"):
		var reinf_msgs = action.get("reinforcement_messages", [])
		if not (reinf_msgs is Array):
			reinf_msgs = []
		# IQ-5 (R6): three kinds of line, not two. Only a reinforcer who did
		# not come is a failure. The massed-strength line and the ally-loss
		# line are the REPORT of a fight that happened, and the old rule
		# ("arrived" or red) painted every one of them in the failure colour.
		# The markers are read off the producer strings in
		# combat_executor.py `_execute_attack` (the not-arrived reasons);
		# main.gd `_display_reinforcement_messages` carries the same list.
		var failure_markers = ["did not march", "fate intervened",
			"halted at the frontier", "took his time", "could not reach"]
		# IQ-5 review (G): the colour belongs to the SIDE the line is about.
		# Every "arrived" and no-show line comes from the ATTACKER's
		# reinforcements (a defender who marched in reads "was reinforced",
		# report grey), so the side is the battle's attacker — read off the
		# event's `attacker_nation` / the action's `nation`, never guessed
		# from the prose. An enemy arriving against us is bad news, and an
		# enemy failing to come is good news; a third party's is neither.
		var reinf_side = _reinforcement_side(action)
		var arrive_color = Utils.COLOR_SUCCESS
		var noshow_color = COLOR_ERROR
		if reinf_side == "enemy":
			arrive_color = COLOR_ERROR
			noshow_color = Utils.COLOR_SUCCESS
		elif reinf_side == "third":
			arrive_color = Utils.COLOR_INFO
			noshow_color = Utils.COLOR_INFO
		for msg in reinf_msgs:
			var msg_text = str(msg)
			var reinf_color = Utils.COLOR_INFO
			if msg_text.find("arrived") >= 0:
				reinf_color = arrive_color
			else:
				for marker in failure_markers:
					if msg_text.findn(marker) >= 0:
						reinf_color = noshow_color
						break
			result += "[color=#" + reinf_color + "]    " + msg_text + "[/color]\n"

	# Session UI-2: the card closes on its last line (no new paragraph), a blank
	# line parts it from the next, and the glyph stands where the list dash was.
	var dash_at: int = result.find("]- ")
	if dash_at >= 0:
		result = result.substr(0, dash_at + 1) + " " + result.substr(dash_at + 3)
	return result.trim_suffix("\n") + Utils.CARD_CLOSE + "\n\n"


# Session UI-5 interim fix (Nov 13, F19): the outcome is a solid badge at the
# right end of the event's first line - green for a win, red for a loss or a
# capture (Utils.cv for the colour-vision swap). Returns [text, tone_hex] or [].
var _badge_on_first_line := false


func _day_badge(ev: Dictionary, action: Dictionary) -> Array:
	"""Row BA, BA-3 (K13): a battle whose tableau carries a day with a banner
	("The day hangs", "Night falls", "<Enemy> draws off") is badged by that
	banner in capitals, in the stalemate badge's neutral colour, not by the
	clash's result. No day, or a day decided by its clash (banner ""), is []."""
	for tab in [ev.get("diorama"), ev.get("battle_diorama"), action.get("battle_diorama")]:
		if tab is Dictionary and (tab as Dictionary).get("day") is Dictionary:
			var banner := str(((tab as Dictionary)["day"] as Dictionary).get("banner", ""))
			if banner != "":
				return [banner.to_upper(), Utils.COLOR_BADGE_QUIET_SOLID]
			return []
	return []


func _outcome_badge_for(action: Dictionary) -> Array:
	var evs = action.get("events", [])
	if not (evs is Array):
		return []
	for ev in evs:
		if typeof(ev) != TYPE_DICTIONARY:
			continue
		if str(ev.get("type", "")) != "battle":
			continue
		var day_badge := _day_badge(ev, action)
		if not day_badge.is_empty():
			return day_badge
		var defender = ev.get("defender", {})
		var defender_name = Utils.humanize_entity_name(str(defender.get("name", "Unknown")))
		var victor = ev.get("victor", null)
		if str(ev.get("outcome", "")) == "stalemate":
			return ["STALEMATE", Utils.COLOR_BADGE_QUIET_SOLID]
		if victor:
			var victor_s := Utils.humanize_entity_name(str(victor))
			var tone_c: String = Utils.COLOR_SUCCESS if _victor_is_player(ev, victor_s) else COLOR_ERROR
			var role := "defender" if victor_s == defender_name else "attacker"
			var vs := _standing(ev, role)
			if vs != "":
				tone_c = _standing_colour(vs, true)
			if tone_c == Utils.COLOR_SUCCESS:
				return ["VICTORY", "2f6b3a"]
			if tone_c == COLOR_ERROR:
				return ["DEFEAT", "8b2a2a"]
		return ["BATTLE", Utils.COLOR_BADGE_QUIET_SOLID]
	for ev in evs:
		if typeof(ev) != TYPE_DICTIONARY:
			continue
		var kind := str(ev.get("type", ""))
		if (kind == "conquest" or kind == "move") and str(ev.get("captured_from", "")) != "" and _taken_from_player(ev):
			return ["CAPTURED", "8b2a2a"]
	return []


func _outcome_badge_run(badge: Array) -> String:
	"""A solid, bold inline badge (a [bgcolor] run: a nested table squeezes inside a cell)."""
	var tone: String = Utils.cv_hex(str(badge[1])) if str(badge[1]) in ["2f6b3a", "8b2a2a"] else str(badge[1])
	return "[bgcolor=#" + tone + "][color=#f4ead2][b]\u00A0" + str(badge[0]).replace(" ", "\u00A0") + "\u00A0[/b][/color][/bgcolor]"


func _action_glyph(action: Dictionary, action_type: String, is_bombardment: bool) -> String:
	"""The glyph of a move's kind: europe for a province changing hands, war for
	a battle or an assault, guns for a bombardment, march for a move, and so on.
	Read off the action and its events — nothing guessed from the prose."""
	var evs = action.get("events", [])
	if evs is Array:
		for ev in evs:
			if typeof(ev) != TYPE_DICTIONARY:
				continue
			var kind := str(ev.get("type", ""))
			if kind == "conquest" or bool(ev.get("region_conquered", false)) \
					or (kind == "move" and str(ev.get("captured_from", "")) != ""):
				return "europe"
			if kind == "garrison_destroyed":
				return "garrison"
	if is_bombardment:
		return "guns"
	if evs is Array:
		for ev in evs:
			if typeof(ev) == TYPE_DICTIONARY and str(ev.get("type", "")) in ["battle", "garrison_assault"]:
				return "war"
	match action_type:
		"attack":
			return "war"
		"move", "forced_march", "retreat":
			return "march"
		"defend", "fortify", "unfortify", "form_square", "break_square":
			return "defense"
		"drill":
			return "tactical"
		"recruit":
			return "foot"
		"build", "repair":
			return "build"
		"scout":
			return "intel"
		"garrison":
			return "garrison"
		"naval_expedition":
			return "fleet"
		"grant_dotation", "grant_pension":
			return "medal"
		"error":
			return "threat"
	return "command"


func _format_battle(event: Dictionary, action_marshal: String = "", action_target: String = "", place: String = "") -> String:
	"""Format battle details.

	`action_marshal`/`action_target` are the pair the caller's action line
	already printed; when the battle is between exactly those two, the
	"X attacks Y" restatement is dropped as a duplicate.
	"""
	var result = ""

	var attacker = event.get("attacker", {})
	var defender = event.get("defender", {})
	var outcome = event.get("outcome", "unknown")
	var victor = event.get("victor", null)
	if typeof(victor) == TYPE_STRING:
		victor = Utils.humanize_entity_name(str(victor))  # PT-G5(a)

	var attacker_name = Utils.humanize_entity_name(str(attacker.get("name", "Unknown")))
	var attacker_casualties = attacker.get("casualties", 0)
	var attacker_remaining = attacker.get("remaining", 0)
	var attacker_morale = attacker.get("morale", 0)

	var defender_name = Utils.humanize_entity_name(str(defender.get("name", "Unknown")))
	var defender_casualties = defender.get("casualties", 0)
	var defender_remaining = defender.get("remaining", 0)
	var defender_morale = defender.get("morale", 0)

	# Battle header - use battle_name if available, fallback to attacker vs defender
	var battle_title = event.get("battle_name", attacker_name + " vs " + defender_name)
	# Session UI-2: the battle's name is its heading — the title face, led by the
	# crossed-swords glyph.
	# Session UI-4 (November 12, 2026): the readers asked for "the outcome badge
	# larger and put first". The outcome is worked out here, ahead of the title,
	# so the badge LEADS the entry (the Result words stay where they were).
	var outcome_text = _get_outcome_text(outcome)
	var outcome_color = Utils.COLOR_INFO
	if victor:
		outcome_color = Utils.COLOR_SUCCESS if _victor_is_player(event, str(victor)) else COLOR_ERROR
		# SF7-X26: the victor's standing toward us, when the event says it.
		var victor_role := "defender" if str(victor) == defender_name else "attacker"
		var victor_standing := _standing(event, victor_role)
		if victor_standing != "":
			outcome_color = _standing_colour(victor_standing, true)
	# Session UI-2: the result is a badge first — VICTORY / DEFEAT in the colour
	# the line already carries (green good news, red bad), BATTLE where it is
	# neither's, STALEMATE for a drawn field.
	var result_badge := "BATTLE"
	var result_tone := Utils.COLOR_BADGE_QUIET_SOLID
	if outcome == "stalemate":
		result_badge = "STALEMATE"
	elif outcome_color == Utils.COLOR_SUCCESS:
		result_badge = "VICTORY"
		result_tone = "2f6b3a"
	elif outcome_color == COLOR_ERROR:
		result_badge = "DEFEAT"
		result_tone = "8b2a2a"
	var day_badge := _day_badge(event, {})   # BA-3 (K13): a day that hangs is not a result
	if not day_badge.is_empty():
		result_badge = str(day_badge[0])
		result_tone = str(day_badge[1])
	# Session UI-5 interim fix (Nov 13): the badge now ends the action's first
	# line (_outcome_badge_for); a battle with no action line keeps it here.
	if not _badge_on_first_line:
		result += "    " + Utils.bb_badge(result_badge, result_tone) + "\n"
	result += "    " + Utils.bb_glyph("war", 18, Utils.COLOR_BATTLE) + " [font=" + Utils.TITLE_FONT + "][color=#" + Utils.COLOR_BATTLE + "]" + battle_title + "[/color][/font]\n"
	result += _place_link(place)   # Session UI-5: the place, a link to the map
	var already_stated = (
		action_marshal != "" and attacker_name == action_marshal
		and action_target != "" and defender_name == action_target
	)
	if not already_stated:
		result += "[color=#" + Utils.COLOR_INFO + "]    " + attacker_name + " attacks " + defender_name + "[/color]\n"

	# Casualties
	# IQ-5 / PR-X2: on a reinforced side `casualties` is the whole ARMY's
	# loss while `remaining` is the lead corps' own survivors — two scopes
	# printed under one name, on the surface where the player defends. The
	# backend stamps `casualties_scope: "army"` on exactly that side (never
	# on a side that fought alone) and `lead_remaining` beside `remaining`,
	# so each figure is named for whose it is. Absent → today's line.
	var atk_is_army = str(attacker.get("casualties_scope", "")) == "army"
	var def_is_army = str(defender.get("casualties_scope", "")) == "army"
	var atk_lead_rem = attacker.get("lead_remaining", null)
	if atk_is_army and (atk_lead_rem is int or atk_lead_rem is float):
		attacker_remaining = atk_lead_rem
	var def_lead_rem = defender.get("lead_remaining", null)
	if def_is_army and (def_lead_rem is int or def_lead_rem is float):
		defender_remaining = def_lead_rem
	# IQ-5 review (F): a LONE side the rubble rule (or the overkill cap)
	# destroyed lost its whole corps, not the raw figure resolve_battle
	# computed — "Ney: 28 casualties, 0 remaining" for a 60-man corps sat
	# above Berthier's "Ney 60". The backend stamps `applied_casualties` on
	# exactly that side (never on an army side, never with its lever down),
	# so prefer it. Absent -> the raw figure, as before.
	var atk_applied = attacker.get("applied_casualties", null)
	if not atk_is_army and (atk_applied is int or atk_applied is float):
		attacker_casualties = atk_applied
	var def_applied = defender.get("applied_casualties", null)
	if not def_is_army and (def_applied is int or def_applied is float):
		defender_casualties = def_applied

	if atk_is_army:
		result += "[color=#" + Utils.COLOR_INFO + "]    " + attacker_name + "'s army: "
		result += _format_number(attacker_casualties) + " casualties — "
		result += attacker_name + "'s own corps: "
		result += _format_number(attacker_remaining) + " remaining[/color]\n"
	else:
		result += "[color=#" + Utils.COLOR_INFO + "]    " + attacker_name + ": "
		result += _format_number(attacker_casualties) + " casualties, "
		result += _format_number(attacker_remaining) + " remaining[/color]\n"

	if def_is_army:
		result += "[color=#" + Utils.COLOR_INFO + "]    " + defender_name + "'s army: "
		result += _format_number(defender_casualties) + " casualties — "
		result += defender_name + "'s own corps: "
		result += _format_number(defender_remaining) + " remaining[/color]\n"
	else:
		result += "[color=#" + Utils.COLOR_INFO + "]    " + defender_name + ": "
		result += _format_number(defender_casualties) + " casualties, "
		result += _format_number(defender_remaining) + " remaining[/color]\n"

	# Outcome — colored by WHO WON: green only when the victor fought for
	# France. (The old check colored on "defender is a player marshal" against
	# a hardcoded legacy roster, so Soult/Murat/Lannes victories rendered red
	# and a player DEFEAT under Ney rendered green.)
	# (the outcome and its badge were worked out above, ahead of the title)
	result += "[color=#" + outcome_color + "]    Result: " + outcome_text
	if victor:
		result += " (" + victor + " victorious)"
	# DDB-37 (Pre-Deploy S13b part 2): the victor's advance, from its field.
	var advanced_to = str(event.get("advanced_to", "") if event.get("advanced_to", null) != null else "")
	if advanced_to != "":
		result += " — and advances into " + advanced_to
	result += "[/color]\n"

	# Check for enemy destroyed
	if event.get("enemy_destroyed", false):
		# IQ-5 review (G): `enemy_destroyed` flags the DEFENDER destroyed
		# (`enemy_marshal.strength <= 0` in `_execute_attack`). When that
		# defender was ours, "ARMY DESTROYED!" in conquest green read our
		# loss as a victory — the IQ-2 conquest-line fix, one line over.
		var destroyed_color = Utils.COLOR_CONQUEST
		if IQ5_COLOUR_BY_SIDE and str(event.get("defender_nation", "")) == _PLAYER_NATION:
			destroyed_color = COLOR_ERROR
		result += "[color=#" + destroyed_color + "]    ARMY DESTROYED![/color]\n"

	# Check for region conquered
	if event.get("region_conquered", false):
		var region = event.get("region_name", "territory")
		# IGR-X8: field-battle conquests now carry the decided choice like
		# the garrison/unopposed conquest events — same suffix vocabulary.
		var battle_capture_choice = str(event.get("capture_choice", ""))
		var battle_choice_str = ""
		if battle_capture_choice == "plunder":
			battle_choice_str = " (plundered)"
		elif battle_capture_choice == "secure":
			battle_choice_str = " (secured)"
		# IQ-2: the same rule when the battle event carries `captured_from`
		# (absent today on the field-battle event — then unchanged).
		var battle_capture_color = COLOR_ERROR if _taken_from_player(event) else Utils.COLOR_CONQUEST
		# LV-10 (row EP F2): the field-battle branch says whom it was
		# taken from too, when the event carries the stamp.
		var battle_from = str(event.get("captured_from", ""))
		var battle_was = ""
		if battle_from != "":
			battle_was = " (was " + Utils.display_nation_name(battle_from) + ")"
		# S14G-X10: a liberation is not "CAPTURED!" - the province went back
		# to its home nation (`liberated_to`, the court's printed name beside it).
		var battle_home := _liberated_court(event)
		if battle_home != "":
			result += "[color=#" + battle_capture_color + "]    " + str(region).to_upper() + " HANDED BACK TO " + battle_home.to_upper() + battle_was + "[/color]\n"
		else:
			result += "[color=#" + battle_capture_color + "]    " + region + " CAPTURED!" + battle_was + battle_choice_str + "[/color]\n"

	# Check for forced retreat
	# SF7-X26: a foe driven off is good news; ours (or a friend's) is not.
	if attacker.get("forced_retreat", false):
		var atk_retreat_colour := COLOR_ERROR
		var atk_standing := _standing(event, "attacker")
		if atk_standing != "":
			atk_retreat_colour = _standing_colour(atk_standing, false)
		result += "[color=#" + atk_retreat_colour + "]    " + attacker_name + " forced to retreat![/color]\n"
	if defender.get("forced_retreat", false):
		var def_retreat_colour := COLOR_ERROR
		var def_standing := _standing(event, "defender")
		if def_standing != "":
			def_retreat_colour = _standing_colour(def_standing, false)
		result += "[color=#" + def_retreat_colour + "]    " + defender_name + " forced to retreat![/color]\n"

	# BD: the tableau link — every battle that carried a diorama payload is
	# one click from its field (the routine-raid case; the dramatic case
	# auto-plays after this dialog closes).
	var diorama = event.get("diorama")
	if diorama is Dictionary and not diorama.is_empty():
		_diorama_payloads.append(diorama)
		result += "[color=#" + Utils.COLOR_GOLD + "]    [url=diorama:" \
			+ str(_diorama_payloads.size() - 1) + "]⚔ View the field[/url][/color]\n"
		# Row BA, BA-3: a great battle that did not decide the day says so on its row
		var day = diorama.get("day")
		if day is Dictionary and bool(day.get("open", false)) and str(day.get("awaits", "")) == "ours":
			result += "[color=#" + Utils.COLOR_WARNING + "]    — the day awaits your word[/color]\n"

	# Fort degradation
	if event.get("fortification_degraded", false):
		# FA-N55 (slice 17): the producer already emits an INT percent (combat.py's
		# `int(fortification_old * 100)`, "FINAL-8: int() for Godot") — scaling it again
		# printed "Fort degraded: 2000% -> 1000%". main.gd reads it bare; so does this.
		var fort_old = int(event.get("fortification_old", 0))
		var fort_new = int(event.get("fortification_new", 0))
		if fort_new <= 0:
			result += "[color=#" + Utils.COLOR_INFO + "]    Fortifications DESTROYED! (" + str(fort_old) + "% -> 0%)[/color]\n"
		else:
			result += "[color=#" + Utils.COLOR_INFO + "]    Fort degraded: " + str(fort_old) + "% -> " + str(fort_new) + "%[/color]\n"

	return result

func _format_berthier_report(report: Dictionary) -> String:
	"""Format Berthier's After-Action Report for enemy phase dialog."""
	var result = ""
	var COLOR_RPT = Utils.toned_hex(Utils.COLOR_REPORT)

	result += "[color=#" + Utils.COLOR_BERTHIER + "]    --- Berthier's Report ---[/color]\n"

	# Modifier lines
	var breakdown = report.get("modifier_breakdown", {})
	var casualty = report.get("casualty_summary", {})
	var atk_name = str(casualty.get("attacker_name", "Attacker"))
	var def_name = str(casualty.get("defender_name", "Defender"))

	var atk_mods = breakdown.get("attacker", [])
	# Row FUN, FUN-5 (FUN5-27): the other side's square or guns named with its owner.
	if atk_mods.size() > 0:
		var parts: Array = []
		for m in atk_mods:
			var sign = "+" if m.get("type", "") == "bonus" else "-"
			parts.append(Utils.battle_row_label(str(m.get("label", "")), def_name) + " " + sign + str(int(m.get("value", 0))) + "%")
		result += "[color=#" + COLOR_RPT + "]    Attack: " + atk_name + " (" + ", ".join(PackedStringArray(parts)) + ")[/color]\n"

	var def_mods = breakdown.get("defender", [])
	if def_mods.size() > 0:
		var parts: Array = []
		for m in def_mods:
			var sign = "+" if m.get("type", "") == "bonus" else "-"
			parts.append(Utils.battle_row_label(str(m.get("label", "")), atk_name) + " " + sign + str(int(m.get("value", 0))) + "%")
		# Row FUN, FUN-5 (FUN5-15): "defence", one spelling with the log's lines.
		result += "[color=#" + COLOR_RPT + "]    Defence: " + def_name + " (" + ", ".join(PackedStringArray(parts)) + ")[/color]\n"

	# IQ-5 / PR-X2: the Casualties line main.gd prints, with BOTH scope
	# labels. This whitelist printed no casualty line at all, so on defence —
	# where the player fights most of his battles — the lead corps' own loss
	# never reached him. Placed after the modifiers exactly as main.gd places
	# it. Rendered ONLY when a side carries a scope: a solo battle's figures
	# are already printed whole by `_format_battle`, and repeating them here
	# would add a line the absent key never produced.
	var atk_scope = casualty.get("attacker_casualties_scope", "")
	if not (atk_scope is String):
		atk_scope = ""
	var def_scope = casualty.get("defender_casualties_scope", "")
	if not (def_scope is String):
		def_scope = ""
	if atk_scope != "" or def_scope != "":
		var atk_label = atk_name if atk_scope == "" else atk_name + "'s " + atk_scope
		var def_label = def_name if def_scope == "" else def_name + "'s " + def_scope
		var atk_cas = casualty.get("attacker_casualties", 0)
		if not (atk_cas is int or atk_cas is float):
			atk_cas = 0
		var def_cas = casualty.get("defender_casualties", 0)
		if not (def_cas is int or def_cas is float):
			def_cas = 0
		result += ("[color=#" + COLOR_RPT + "]    Casualties: " + atk_label + " "
			+ _format_number(atk_cas) + " | " + def_label + " "
			+ _format_number(def_cas) + "[/color]\n")

	# --------------------------------------------------------------
	# CA8-7 (creative audit, Aug 4 2026): the enemy commander speaks.
	#
	# `enemy_voice` is generated for BOTH directions by
	# combat_executor.py, and had exactly ONE consumer in the whole
	# client (battle_diorama.gd) -- so on the player's own battles the
	# line surfaced fine, and in the enemy phase, where the antagonist's
	# story actually happens, it was produced and dropped. Archduke
	# Charles's arc across twelve turns ("I trade ground for time. Time
	# is on my side.") reached the player only if they opened a diorama
	# or scrolled a log. It is the best-written enemy content in the
	# game and it was mute in its own scene.
	#
	# Placed ABOVE Berthier's observation deliberately: the enemy speaks
	# on the field, and the staff comments afterwards.
	# --------------------------------------------------------------
	var enemy_voice = str(report.get("enemy_voice", ""))
	var enemy_by = report.get("enemy_voice_by", {})
	if enemy_by is Dictionary and str((enemy_by as Dictionary).get("says", "")) != "":
		# Row IC, Session 4 (IC-13): his portrait and name beside his line
		enemy_voice = VoiceLine.bbcode(str((enemy_by as Dictionary).get("speaker", "")),
			str((enemy_by as Dictionary).get("says", "")))
	if enemy_voice != "":
		result += ("[color=#" + Utils.COLOR_ENEMY_VOICE + "]    "
			+ Utils.humanize_nation_keys_in_text(enemy_voice) + "[/color]
")

	# Marshal Voice Tier 1 (position 9): our own commander answers in his
	# register — enemy speaks, our marshal answers, Berthier observes.
	var own_voice = str(report.get("marshal_voice", ""))
	var own_by = report.get("marshal_voice_by", {})
	if own_by is Dictionary and str((own_by as Dictionary).get("says", "")) != "":
		own_voice = VoiceLine.bbcode(str((own_by as Dictionary).get("speaker", "")),
			str((own_by as Dictionary).get("says", "")))
	if own_voice != "" and own_voice != "<null>":
		result += ("[color=#" + Utils.COLOR_GOLD + "]    "
			+ Utils.humanize_nation_keys_in_text(own_voice) + "[/color]
")

	# Jealousy v3.2 (spec §11) — A7 (CA9 row 3): jealous conduct on the
	# field. The payload has always carried this key here; this whitelist
	# simply never read it, so a grievance settled or shown on DEFENCE —
	# which is most of them, since the enemy phase is when the player is
	# attacked — was reported nowhere. Mirrors main.gd's ordering
	# (voice -> jealousy_note -> observation).
	var exp_note = str(report.get("expectation_note", ""))
	if exp_note != "" and exp_note != "<null>":
		result += ("[color=#" + Utils.COLOR_GOLD + "]    "
			+ Utils.humanize_nation_keys_in_text(exp_note) + "[/color]\n")

	var jl_note = str(report.get("jealousy_note", ""))
	if jl_note != "" and jl_note != "<null>":
		result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
			+ Utils.humanize_nation_keys_in_text(jl_note) + "[/color]
")

	# IQ-5 / PR-X3 (FA-D23): trust's price, named where it was paid. The
	# defender case only ever arrives through this dialog (the enemy attacks,
	# a disaffected reinforcer brings half his weight), so this whitelist is
	# where the note must be read — UX23-R8's lesson is that whitelists drop
	# keys. Mirrors main.gd's order (jealousy_note -> trust_note). The
	# enemy-side copy names a court, hence the humaniser. `is String` guards
	# the present-but-null payload.
	var tr_note = report.get("trust_note", "")
	if tr_note is String and tr_note != "":
		result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
			+ Utils.humanize_nation_keys_in_text(tr_note) + "[/color]\n")
	# EG-X5 (SF-RR4): the works an enemy field win took, named (main.gd's
	# twin — the whitelist reads every report key it renders).
	var cap_note = report.get("capture_note", "")
	if cap_note is String and cap_note != "":
		result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
			+ Utils.humanize_nation_keys_in_text(cap_note) + "[/color]\n")

	# SF-DC-1 "Nothing unnamed" (Score Finish Step 7, October 4, 2026): the
	# doctrine lines and the morale line — "The Hofkriegsrat's orders reached
	# Archduke John too late.", "the Prussian line broke: Brittle deepened the
	# rout" — are composed by the SHARED `_execute_attack` for every battle, so
	# they ride the enemy phase too, where the player defends; main.gd read
	# both and this whitelist read neither (the T10 census found the gap on
	# its first run — UX23-R8's lesson again). Mirrors main.gd's order: after
	# the trust note, before Berthier's observation.
	var doctrine_lines = report.get("doctrine_lines", [])
	if doctrine_lines is Array:
		for dl in doctrine_lines:
			if dl is String and dl != "":
				result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
					+ Utils.humanize_nation_keys_in_text(dl) + "[/color]\n")
	var morale_line = report.get("morale_line", "")
	if morale_line is String and morale_line != "":
		result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
			+ Utils.humanize_nation_keys_in_text(morale_line) + "[/color]\n")

	# UX23-R8: the same whitelist gap, two more keys. `expectation_note`
	# (ES-7 §0.6.8 item 4c) and `campaign_cost_note` (HC-2) are produced by the
	# SHARED `_execute_attack`, so they fire on the enemy phase too — and a
	# defensive victory is where most of a player's battles are won. The
	# terminal renderer in `main.gd` reads both; this whitelist read neither,
	# so on every defence the backend built the sentence and nothing on any
	# surface showed it.
	#
	# Rendered rather than gated at the producer, for two reasons: the
	# producing block also calls `restate_reward_notice` (UX23-A's mid-turn
	# re-pricing), so a phase gate would either regress that P1 or need the
	# branch split; and deleting a player-facing beat is worse than showing it.
	#
	# ORDER MATTERS, and mirrors main.gd exactly. The first cut put
	# `expectation_note` AFTER `jealousy_note` and `campaign_cost_note`
	# BEFORE Berthier, while main.gd reads voice -> delegation ->
	# expectation -> jealousy -> ... -> observation -> campaign cost --
	# and HC-2's own contract calls the cost the line the report CLOSES
	# on. Caught by the review round.
	#
	# The sentence only — NOT a [Reward…] chip. `enemy_phase_dialog.tscn` is
	# CanvasLayer 118 and `reward_dialog.tscn` is 109, so a chip here would
	# open the dialog BEHIND the modal that launched it. The chip belongs on
	# the terminal report, which is a different slice.
	# Observation
	var observation = report.get("observation", "")
	if observation != "":
		result += "[color=#" + Utils.COLOR_OBSERVATION + "]    Berthier: \"" + observation + "\"[/color]\n"

	var cost_note = str(report.get("campaign_cost_note", ""))
	if cost_note != "" and cost_note != "<null>":
		result += ("[color=#" + Utils.COLOR_OBSERVATION + "]    "
			+ Utils.humanize_nation_keys_in_text(cost_note) + "[/color]\n")

	return result

func _field_link(event: Dictionary) -> String:
	"""Row BA, BA-2 (November 14, 2026): the tableau link for an event that is
	not a field battle. A garrison assault (the wall held, stormed or yielded)
	and a bombardment carry their tableau on the event as a battle does
	(`siege_diorama._carry`), one click from the field. "" when the event
	carries none (fog, or a payload from before the walls and the guns)."""
	var diorama = event.get("diorama")
	if not (diorama is Dictionary) or diorama.is_empty():
		return ""
	_diorama_payloads.append(diorama)
	return "[color=#" + Utils.COLOR_GOLD + "]    [url=diorama:" \
		+ str(_diorama_payloads.size() - 1) + "]⚔ View the field[/url][/color]\n"


func _format_bombardment(event: Dictionary) -> String:
	"""Format bombardment event details."""
	var result = ""
	var attacker_name = Utils.humanize_entity_name(str(event.get("attacker", "Artillery")))
	var defender_name = Utils.humanize_entity_name(str(event.get("defender", "Enemy")))
	var atk_location = str(event.get("attacker_location", ""))
	var def_location = str(event.get("defender_location", ""))
	var def_casualties = int(event.get("defender_casualties", 0))
	var atk_casualties = int(event.get("attacker_casualties", 0))

	result += "    " + Utils.bb_glyph("guns", 18, Utils.COLOR_BATTLE) + " [font=" + Utils.TITLE_FONT + "][color=#" + Utils.COLOR_BATTLE + "]Bombardment of " + def_location + "[/color][/font]\n"
	result += "[color=#" + Utils.COLOR_INFO + "]    " + attacker_name + " fires from " + atk_location + " on " + defender_name + "[/color]\n"
	result += "[color=#" + COLOR_ERROR + "]    " + defender_name + ": " + _format_number(def_casualties) + " casualties[/color]\n"
	result += "[color=#" + Utils.COLOR_INFO + "]    " + attacker_name + ": " + _format_number(atk_casualties) + " return fire[/color]\n"

	# Fort degradation
	if event.get("fort_degraded", false):
		var fort_old = int(event.get("fort_old", 0))
		var fort_new = int(event.get("fort_new", 0))
		if fort_new <= 0:
			result += "[color=#" + Utils.COLOR_BATTLE + "]    Fortifications DESTROYED![/color]\n"
		else:
			result += "[color=#" + Utils.COLOR_INFO + "]    Fort degraded: " + str(fort_old) + "% -> " + str(fort_new) + "%[/color]\n"

	return result

func _format_bombardment_report(bombard_result: Dictionary) -> String:
	"""Format bombardment result details for enemy phase dialog."""
	var result = ""
	var COLOR_RPT = Utils.toned_hex(Utils.COLOR_REPORT)

	result += "[color=#" + Utils.COLOR_BERTHIER + "]    --- Bombardment Report ---[/color]\n"

	var atk = bombard_result.get("attacker", {})
	var defn = bombard_result.get("defender", {})

	var atk_name = str(atk.get("name", "Artillery"))
	var def_name = str(defn.get("name", "Enemy"))
	var def_cas = int(defn.get("casualties", 0))
	var def_rem = int(defn.get("remaining", 0))
	var def_morale = int(defn.get("morale", 100))
	var atk_cas = int(atk.get("casualties", 0))
	var atk_rem = int(atk.get("remaining", 0))

	result += "[color=#" + COLOR_RPT + "]    " + def_name + ": " + _format_number(def_cas) + " casualties, " + _format_number(def_rem) + " remaining, morale " + str(def_morale) + "%[/color]\n"
	result += "[color=#" + COLOR_RPT + "]    " + atk_name + ": " + _format_number(atk_cas) + " return fire, " + _format_number(atk_rem) + " remaining[/color]\n"

	# Berthier observation
	var obs = str(bombard_result.get("berthier_observation", ""))
	if obs != "" and obs != "null":
		result += "[color=#" + Utils.COLOR_OBSERVATION + "]    Berthier: \"" + obs + "\"[/color]\n"

	return result

func _get_outcome_text(outcome: String) -> String:
	"""Convert outcome code to readable text."""
	match outcome:
		"attacker_victory":
			return "Decisive attacker victory"
		"defender_victory":
			return "Decisive defender victory"
		"attacker_tactical_victory":
			return "Attacker tactical victory"
		"defender_tactical_victory":
			return "Defender tactical victory"
		"stalemate":
			return "Bloody stalemate"
		_:
			return outcome.replace("_", " ").capitalize()

func _get_nation_color(nation: String) -> String:
	"""Nation header tint from the central 20-nation palette (Utils.NATION_COLORS,
	Slice 7.5) instead of a private 3-nation map. Palette entries are map fills,
	so near-black ones (Prussia) get a one-shot luminance lift to stay legible
	on the dark panel."""
	if not Utils.NATION_COLORS.has(nation):
		return Utils.COLOR_TEXT
	var c: Color = Utils.NATION_COLORS[nation]
	var lum := c.get_luminance()
	if lum < 0.45:
		c = c.lightened(clampf(0.55 - lum, 0.0, 0.6))
	return c.to_html(false)

func _taken_from_player(event: Dictionary) -> bool:
	"""IQ-2: true when this capture took a province FROM the player — read off
	the event's own `captured_from` stamp, never guessed from the battle's
	sides (a French corps can fall on an ally's soil). Lever-gated.
	DDB-56 (Pre-Deploy S13b part 4): or from a FRIEND of ours — the backend
	stamps `captured_from_alignment` as it stamps a battle's sides
	(`main.battle_standing`); an ally's lost province read in the green of
	good news (diplomacy-first #7)."""
	if not OUR_LOSS_READS_AS_LOSS:
		return false
	var taken = event.get("captured_from", "")
	if taken is String and taken == _PLAYER_NATION:
		return true
	return str(event.get("captured_from_alignment", "")) in ["player", "friend"]

func _liberated_court(event: Dictionary) -> String:
	"""S14G-X10 (Pre-Deploy S14h part 1, October 26, 2026): the court a capture
	HANDED THE PROVINCE BACK TO, as it prints ("Bavaria", "the Kingdom of
	Italy") - '' for a plain capture. A province whose home nation is the
	capturer's ally or client, retaken from an enemy, is a liberation, and the
	three lines of this dialog that said "falls" / "Region captured" /
	"CAPTURED!" over it read the event's `liberated_to` instead (the court's
	printed name rides `liberated_to_name`; the key through the display chokepoint
	when an event carries only the key)."""
	var key := str(event.get("liberated_to", ""))
	if key == "" or key == "<null>":
		return ""
	var named := str(event.get("liberated_to_name", ""))
	if named == "" or named == "<null>":
		named = Utils.display_nation_name(key)
	return named

func _reinforcement_side(action: Dictionary) -> String:
	"""IQ-5 review (G): whose reinforcements the lines describe — "player",
	"enemy" or "third". Every "arrived" and no-show line is about the
	ATTACKER's reinforcements, so read the first battle event's
	`attacker_nation` (else the action's `nation`). The player attacking ->
	"player" (arrivals green, no-shows red); attacking the player ->
	"enemy" (inverted); a third-party battle the fog let through -> "third"
	(neutral — one foreign court's arrival is not France's defeat). Lever
	down -> "player", the side-blind colours."""
	if not IQ5_COLOUR_BY_SIDE:
		return "player"
	var atk_nation := ""
	var def_nation := ""
	var evs = action.get("events", [])
	if evs is Array:
		for ev in evs:
			if typeof(ev) == TYPE_DICTIONARY and str(ev.get("type", "")) == "battle":
				var an = ev.get("attacker_nation", "")
				var dn = ev.get("defender_nation", "")
				atk_nation = an if an is String else ""
				def_nation = dn if dn is String else ""
				break
	if atk_nation == "":
		var nat = action.get("nation", "")
		atk_nation = nat if nat is String else ""
	if atk_nation == _PLAYER_NATION:
		return "player"
	if def_nation == _PLAYER_NATION:
		return "enemy"
	return "third"

func _victor_is_player(event: Dictionary, victor: String) -> bool:
	"""True when the battle's victor fought for France. Side nations ride the
	battle event (attacker_nation/defender_nation) — never a hardcoded roster,
	which broke for the 1805 marshals and Marshalate recruits."""
	var defender_dict = event.get("defender", {})
	var defender_name = Utils.humanize_entity_name(str(defender_dict.get("name", ""))) if defender_dict is Dictionary else ""
	var side_nation = ""
	if victor == defender_name:
		side_nation = str(event.get("defender_nation", ""))
	else:
		side_nation = str(event.get("attacker_nation", ""))
	return side_nation == "France"

func _standing(event: Dictionary, role: String) -> String:
	"""SF7-X26: the side's standing toward the player as the backend stamped
	it ("player", "friend", "foe", "neutral"), or "" when the event carries
	no stamp (or the lever is down) — the caller then keeps the old colour."""
	if not THE_COLOURS_KNOW_OUR_FRIENDS:
		return ""
	var standing = event.get(role + "_alignment", "")
	return standing if standing is String else ""


func _standing_colour(standing: String, won: bool) -> String:
	"""Good news is green, bad news red, a war that is not ours the info
	grey: a win by us or a friend (or a foe's retreat) is good news."""
	var ours := standing == "player" or standing == "friend"
	if standing == "neutral" or standing == "":
		return Utils.COLOR_INFO
	if ours == won:
		return Utils.COLOR_SUCCESS
	return COLOR_ERROR


func _format_number(num) -> String:
	"""Format number with comma separators (delegates to the Utils single source)."""
	return Utils.format_number(int(num))

# July 18, 2026 viewport sweep: a keyboard escape hatch. main.gd's ESC ladder
# deliberately refuses to act while a modal is open, and dialog_manager
# registers this dialog as modal=true — so if a geometry, theme or font change
# ever pushes [Continue] off the bottom, there is literally no way out and the
# turn is lost. Routing through _on_continue_pressed keeps hide()+dismissed
# single-source, so the dismissal is identical to clicking the button.
func _unhandled_input(event: InputEvent) -> void:
	if not visible:
		return
	if event.is_action_pressed("ui_accept") or event.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_on_continue_pressed()

func _on_content_meta_clicked(meta) -> void:
	"""BD: open the tableau for a battle line's view-field link."""
	var meta_str := str(meta)
	if meta_str == WYW_FOLD_META:
		# Row PW: the courts' own list, opened or folded again under the digest.
		_courts_open = not _courts_open
		_render_phase()
		_fit_window()
		return
	if meta_str.begins_with("focus:"):
		# Session UI-5: close the way Continue does, then ask the map to pan.
		var region := meta_str.trim_prefix("focus:")
		_on_continue_pressed()
		focus_region_requested.emit(region)
		return
	if meta_str == HEAD_DISPATCH_META:
		# Row FUN, FUN-4: close the way Continue does, then the Dispatch (R).
		_on_continue_pressed()
		dispatch_requested.emit()
		return
	if not meta_str.begins_with("diorama:"):
		return
	var idx := int(meta_str.trim_prefix("diorama:"))
	if idx < 0 or idx >= _diorama_payloads.size():
		return
	AudioManager.stop_loop("march_long")  # the diorama takes the stage
	view_field_requested.emit(_diorama_payloads[idx])


func _on_continue_pressed():
	"""Handle continue button press."""
	AudioManager.stop_loop("march_long")
	if not _day_ended:
		_day_ended = true
		AudioManager.play("bugle_retreat")   # the day's end
	hide()
	dismissed.emit()
