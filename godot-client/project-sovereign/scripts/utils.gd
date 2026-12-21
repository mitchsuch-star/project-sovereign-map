extends Node
class_name Utils

# =============================================================================
# PROJECT SOVEREIGN - Shared Utilities (R15)
# =============================================================================
# Single source of truth for color palette, nation colors, and formatting
# helpers. Referenced as Utils.COLOR_* from any script (class_name autoload).
# =============================================================================

# === Backend origin (Golden Rule 7 + SOVEREIGN_PORT override) ===
# THE single source for the backend URL on the client side. Default stays
# 127.0.0.1:8005; a SOVEREIGN_PORT env var moves BOTH sides at once
# (backend/main.py reads the same variable), so a test client can run
# beside the player's live session without fighting over one port.
# Every script that talks to the backend derives from this — never
# hardcode the origin again.

static func backend_url() -> String:
	var port := OS.get_environment("SOVEREIGN_PORT")
	if port == "" or not port.is_valid_int():
		port = "8005"
	return "http://127.0.0.1:" + port


static func backend_origin_label() -> String:
	"""The origin without the scheme — for status lines."""
	return backend_url().trim_prefix("http://")


# FA-29 (slice 13): what to tell somebody whose war office does not answer.
# Two surfaces said `.venv\Scripts\python.exe -m backend.main` and
# `python -m backend.main` unconditionally, and NEITHER exists in the zip a
# tester unpacks — no Python, no `backend/`, no venv. The whole project had
# ZERO `has_feature` / `is_debug_build` / `is_editor_hint` calls (census over
# every tracked file), so no arm could exist.
#
# The template arm deliberately does NOT say "double-click launch.bat" alone:
# `launch.bat` reuses an already-answering server and then runs
# `start /wait InkAndIron.exe`, so a player who launched the exe directly must
# CLOSE it first or the batch waits behind the window it is telling them about.
# FA-D10 (slice 17, Phase 2): the ally-standing rows, formatted ONCE for the
# HUD tooltip and the War Detail screen (both read `contribution_share`).
static func standing_lines(war_data: Dictionary) -> Array:
	var lines: Array = []
	var contribution = war_data.get("contribution_share", [])
	if contribution is Array and contribution.size() > 0:
		lines.append("Standing (top 5):")
		for row in contribution:
			if not row is Dictionary:
				continue
			var nation = str(row.get("nation", "?"))
			var standing = str(row.get("standing_display", "Standing pending"))
			# S14E-X100: the backend sends whole percents (Golden Rule 2).
			var material = float(row.get("material_share_pct", 0))
			var leader_marker = "*" if row.get("is_leader", false) else " "
			# FA-S17-18 (Phase 4): say which side each row is on. The block
			# listed both sides under a title naming only the ENEMIES
			# ("WAR WITH BRITAIN + AUSTRIA + RUSSIA"), so France and her
			# allies read as peers of the courts they are fighting — and on
			# the boot board Austria sorted FIRST, above France. The backend
			# has always carried `side_label`; the formatter dropped it. The
			# ordering, the cap and the overflow count are untouched.
			var side_label = str(row.get("side_label", ""))
			var side_note = ""
			if side_label != "":
				side_note = " [" + side_label + "]"
			lines.append("  " + leader_marker + " " + display_nation_name(nation) + side_note + " — " + standing + " (" + str(int(round(material))) + "%)")
		var overflow = int(war_data.get("contribution_overflow_count", 0))
		if overflow > 0:
			lines.append("  +" + plural(overflow, "more participant"))
	else:
		var status_display = str(war_data.get("standing_status_display", ""))
		if status_display != "":
			lines.append("Standing: " + status_display)
	return lines


# LV-7 (row EP F1): the SITUATION line's first sentence, ONCE for the terminal
# briefing and the Dispatch screen. It read "Enemy nations hold 98 regions" on
# the 1805 boot — every controller that was not France, vassals and neutral
# courts included. The backend now counts only the courts AT WAR with us and
# says so with `enemy_regions_are_at_war`; a payload without the flag (the
# legacy fixture, the lever down) keeps the old wording, which is what it
# counted.
static func enemy_regions_sentence(situation: Dictionary) -> String:
	var n := int(situation.get("enemy_regions", 0))
	var noun := "region" if n == 1 else "regions"
	var at_war = situation.get("enemy_regions_are_at_war", false)
	if typeof(at_war) == TYPE_BOOL and at_war:
		return "The courts at war hold " + str(n) + " " + noun + "."
	return "Enemy nations hold " + str(n) + " " + noun + "."


# LV-8 (row EP F1): a war purpose's targets, ONCE for the war panel tooltip,
# the war-detail popup and both War Summaries. The backend's `target_summary`
# is the one sentence ("the homeland — 28 of 28 provinces held", or at most
# eight names); a payload without it (the legacy fixture, the lever down)
# keeps the joined list — or `fallback` when there is none.
static func objective_targets_text(objective: Dictionary, fallback: String) -> String:
	var summary = objective.get("target_summary", "")
	if summary is String and summary != "":
		return summary
	var targets = objective.get("target_regions", [])
	if targets is Array and not targets.is_empty():
		return ", ".join(targets)
	return fallback


static func learned_orders_text(row: Dictionary) -> String:
	"""Row IC 4b: a learned row's written orders (the server sends a list of
	sentences) as one plain line. Empty when there are none."""
	var orders = row.get("orders", [])
	var out := ""
	if orders is Array:
		var parts := PackedStringArray()
		for said in orders:
			var text := str(said).strip_edges()
			if text != "":
				parts.append(text)
		out = " ".join(parts)
	else:
		out = str(orders).strip_edges()
	# (server words drawn into BBCode: a bracket can never open a tag)
	return out.replace("[", "(").replace("]", ")")


static func learned_tail(row: Dictionary) -> String:
	"""Row IC 4b: when and how it was learned — "learned 2 turns ago, from
	captured orders". Empty when the row says neither."""
	var when := str(row.get("learned", "")).strip_edges()
	var how := str(row.get("how", "")).strip_edges()
	if when != "" and how != "":
		return when + ", " + how
	return when + how


static func launch_hint() -> String:
	if OS.has_feature("editor"):
		return ".venv\\Scripts\\python.exe -m backend.main"
	return ("close this window and start the game with launch.bat "
			+ "(it starts the war office first, and must stay open)")


static func server_lost_hint() -> String:
	"""PB-4 (the release build, Sept 23 2026): what to do when the war office
	stops answering mid-game. The zip has no console to read, so the line names
	the remedy and the log a report should carry."""
	if OS.has_feature("editor"):
		return "The war office is not answering — restart it with " + launch_hint() + "."
	return ("The war office (the server window) is not answering. If that window "
		+ "has closed, close the game and start it again with launch.bat — your "
		+ "campaign is autosaved every turn (Load). Its log is "
		+ SERVER_LOG_PATH + " — please send it with a report.")


static func server_error_hint(code: int) -> String:
	"""PB-4: a 500 is a bug, and the log holds its traceback."""
	if OS.has_feature("editor"):
		return "Server error (code " + str(code) + ") — see the backend console."
	return ("The war office hit an error (code " + str(code) + "). Your last turn "
		+ "is autosaved. The details are in " + SERVER_LOG_PATH
		+ " — please send it with a report.")


const SERVER_LOG_PATH = "%APPDATA%\\InkAndIron\\logs\\server.log"


static func build_label() -> String:
	"""The version line. `application/config/version` is authored in
	project.godot; the fallback is what a source checkout without one reads."""
	var v := str(ProjectSettings.get_setting(
		"application/config/version", ""))
	if v.strip_edges() == "":
		return "development build"
	return v


# === Shared Color Palette (hex strings for BBCode) ===
const COLOR_GOLD = "d9c08c"
const COLOR_COMMAND = "7eb8da"
# Session UI-5 (November 12, 2026): the semantic green and red are static, like
# the dim greys — Settings → Colour vision → "Red-green safe" re-tones them to
# blue and orange (Utils.apply_colour_vision); their values are unchanged.
static var COLOR_SUCCESS := "8fbc8f"
static var COLOR_ERROR := "d06e6e"  # UXR3-X4 (S12 part 2): cd6b6b read 4.42 : 1 on the command window; the same red, lighter
# S12 (UXR3-4, UXR3-35): COLOR_ERROR read 3.75 : 1 as chip text on the chip
# fill 233043; a red chip label takes the same hue, lighter (4.83 : 1).
const COLOR_ERROR_CHIP = "d68686"
const COLOR_BATTLE = "daa06d"
# UXR-D2 (Pre-Deploy S9b): the DIM tokens are static — High contrast raises
# them (Utils.apply_contrast); every other colour stays a constant.
static var COLOR_INFO := "a0a0a8"
const COLOR_MARSHAL = "c9b8e0"
static var COLOR_CONQUEST := "90d890"
const COLOR_FEEDBACK = "b8a0d9"
const COLOR_DISPATCH = "c9b878"
const COLOR_BERTHIER = "B8860B"
const COLOR_OBSERVATION = "DAA520"
# CA8-7: the enemy commander's own line. A cool tone against
# Berthier's gold, so the two narrators are never confused for one
# another in the enemy phase (battle_diorama.gd dims it instead --
# there the speaker is already labelled by position on the tableau).
const COLOR_ENEMY_VOICE = "9aaec9"
const COLOR_TEXT = "eeeeee"
static var COLOR_DIMMED := "808080"
const COLOR_WARNING = "e0c060"

# === Semantic Aliases (same hex, different context) ===
const COLOR_BLUE = "6495ed"
const COLOR_ORANGE = "daa06d"       # Same as COLOR_BATTLE — semantic alias for ledger UIs
static var COLOR_GREY := "808080"         # Same as COLOR_DIMMED — semantic alias
# The faintest grey (the Generals screen's own until UXR-D2 shared it).
static var COLOR_DIM := "666670"
const COLOR_HEADER = "B8860B"       # Same as COLOR_BERTHIER — semantic alias for ledger headers

# === The letter's INK (RE-2, docs/RECURRING_EVENTS_SPEC.md §12b.2) ===
# Ink on parchment — never gold on paper. Hex strings for BBCode and
# Color.html, constants (never retoned: the ink IS the contrast; High
# contrast swaps the sheet for a flat cream and keeps the ink). Pinned by
# tests/test_affairs_client.py's ink census: every inline colour the letter
# register emits is one of these.
const INK_BODY := "2B1D12"      # the body, 8.8 : 1 on the sheet's measured tone
const INK_RUBRIC := "6A1410"    # the rubric: the dateline, the headings, the lapse line (6.6 : 1)
const INK_SEPIA := "4E3820"     # the counsel and the first-open line (5.9 : 1)
const INK_RULE := "8A7A5A"      # the seal well's ring, the exhibit's rule
const INK_SHEET_HC := "EFE3C6"  # the flat cream sheet under High contrast

# === Nation Colors (Color objects for UI elements) ===
# Single source of truth for nation colors (SCALE_READINESS_PLAN §3.3).
# Any script needing a nation color reads Utils.NATION_COLORS — do NOT
# redefine these locally. Drift is guarded by
# tests/test_gdscript_color_centralization.py.
const NATION_COLORS = {
	# Re-authored July 16, 2026 (user-directed): Paradox/EU4-convention national
	# colors so each nation reads by its grand-strategy identity — Austria WHITE,
	# Spain GOLD, Russia forest green, Ottoman vivid green, Prussia anthracite,
	# Portugal teal, Hanover pale yellow, Sardinia (Savoy) dark red-brown, Papal
	# cardinal purple. Second-tier entries keep their Slice-7.5 values where EU4
	# identity doesn't demand a change. The SET discipline still holds (DEF-10):
	# every edit must pass the perceptual floors in
	# tests/test_map_slice75_presentation.py — this set measures min pairwise
	# blended deltaE 13.4 / fogged 7.8 over the shipped terrain art.
	"France": Color(0.255, 0.412, 0.882),
	"Britain": Color(0.863, 0.078, 0.235),
	"Prussia": Color(0.16, 0.18, 0.22),
	"Austria": Color(0.93, 0.93, 0.90),
	"Saxony": Color(0.62, 0.72, 0.18),
	"Russia": Color(0.16, 0.38, 0.20),
	"Spain": Color(0.93, 0.76, 0.18),
	"Ottoman": Color(0.0, 0.58, 0.33),
	"Sweden": Color(0.0, 0.42, 0.65),
	"Naples": Color(0.62, 0.15, 0.4),
	"Portugal": Color(0.10, 0.42, 0.44),
	"Denmark": Color(0.5, 0.08, 0.12),
	"Bavaria": Color(0.62, 0.78, 0.95),
	"Hanover": Color(0.90, 0.86, 0.58),
	"Hesse": Color(0.66, 0.53, 0.82),
	"PapalStates": Color(0.50, 0.28, 0.58),
	"Sardinia": Color(0.42, 0.20, 0.24),
	"Holland": Color(0.95, 0.44, 0.03),
	"KingdomOfItaly": Color(0.25, 0.78, 0.35),
	"Switzerland": Color(0.92, 0.5, 0.6),
	"Neutral": Color(0.565, 0.933, 0.565),
	# NA-6c (July 19, 2026): the three Class C carve-out client states. None
	# exists at boot — these paint only once a settlement erects one — but an
	# unauthored tag falls through to COLOR_ENEMY_DEFAULT magenta, which is
	# deliberately "a bug to be seen" and would be exactly wrong for a state
	# the player just created on purpose. Chosen by searching the palette
	# space for the nearest colour to each nation's own heraldry that still
	# clears both perceptual floors: Polish crimson, Norman russet (gold on
	# gules), republican slate. Measured with the set present: min pairwise
	# blended deltaE 13.4 -> 13.35, fogged 7.8 -> 7.66 (floors 12.0 / 7.0).
	"DuchyOfWarsaw": Color(0.8, 0.275, 0.35),
	"Normandy": Color(0.725, 0.425, 0.175),
	"RomanRepublic": Color(0.4, 0.425, 0.475),
	# DY-6 (DYNAMISM_SPEC.md §6): the six crowns — Murat's violet, Westphalian
	# cornflower, the Hungarian tricolour's green, Illyrian lilac, a Finnish
	# rose, Milanese olive. Searched on a 0.05 grid against the whole set with
	# the Slice 7.5 measurement (the palette pins' own blend and fog): worst
	# blended pair 12.68 (Finland / Naples, floor 12.0), worst fogged 7.54
	# (Illyria / Hesse, floor 7.0); the set's own minimums (13.2 / 7.66) stand.
	# A plum for Naples sat on the Bourbon Naples at 6.7 / 3.7 and a rose for
	# Milan on Switzerland at 3.2 under fog — both re-authored here.
	"KingdomOfNaples": Color(0.5, 0.2, 0.7),
	"Westphalia": Color(0.3, 0.5, 0.8),
	"Hungary": Color(0.25, 0.6, 0.25),
	"Illyria": Color(0.85, 0.5, 0.85),
	"Finland": Color(0.85, 0.2, 0.55),
	"DuchyOfMilan": Color(0.55, 0.55, 0.2),
	# DEF-5 naval NV-2 (Free Ireland): emerald-teal — measured with the set
	# present: blended worst pair 13.2 vs Ottoman (floor 12.0), fogged 7.88
	# (floor 7.0); the set minimums stay 13.2 / 7.66.
	"Ireland": Color(0.0, 0.73, 0.60),
}

# === Nation Display Names (map labels / player-facing surfaces) ===
# Internal nation keys are single tokens ("KingdomOfItaly"); never show them
# raw (R7). Map labels resolve through display_nation_name(); keys absent
# here fall back to a camelCase split.
const NATION_DISPLAY_NAMES = {
	"Ottoman": "Ottoman Empire",
	"PapalStates": "Papal States",
	"KingdomOfItaly": "Kingdom of Italy",
	# NA-6c: the carve tags. "DuchyOfWarsaw" would otherwise camelCase-split
	# to "Duchy Of Warsaw" (capital O). RomanRepublic splits correctly by
	# luck — authored anyway so the rendering is intentional rather than
	# incidental. "Normandy" needs no row (single token, already correct)
	# and deliberately gets none: it is also a PROVINCE name on this map,
	# and prose substitution must keep skipping it.
	"DuchyOfWarsaw": "Duchy of Warsaw",
	"RomanRepublic": "Roman Republic",
	# DY-6: the crowns' compound tags ("Hungary" and "Finland" are province
	# names too — absent for Normandy's reason; the override renders them).
	"KingdomOfNaples": "Kingdom of Naples",
	"DuchyOfMilan": "Duchy of Milan",
}

static func contrast_text_color(background: Color) -> Color:
	# Slice 7.5 review fold: light palette entries (Austria white, Bavaria
	# pale blue, Spain gold, Hanover pale yellow) make white chip text
	# illegible. Any consumer drawing text directly over a raw NATION_COLORS
	# fill picks its text color here so the palette can be re-authored
	# without re-auditing every chip.
	if background.get_luminance() > 0.62:
		return Color(0.12, 0.1, 0.08)
	return Color.WHITE


# === NA-6 Formable Dreams: the formation identity override ===
# A formed nation keeps its internal TAG forever (save safety) and changes
# only its DISPLAY identity. The backend ships the whole map on every
# response (`nation_display_overrides` / `nation_flag_overrides`); both R7
# chokepoints below consult it FIRST, so "no surface may show the dead
# name" is a two-function property rather than an N-call-site sweep.
static var formation_overrides := {}      # tag -> new display name
static var formation_flag_overrides := {}  # tag -> heraldry asset tag

static func set_formation_overrides(names: Dictionary, flags: Dictionary) -> void:
	"""Adopt the backend's override maps. Flushes the nation-keyed flag
	path cache, which is otherwise NEVER invalidated and caches the
	negative result — without this a single lookup taken before the new
	asset resolved would serve the dead flag for the rest of the session."""
	if names == formation_overrides and flags == formation_flag_overrides:
		return
	formation_overrides = names.duplicate(true)
	formation_flag_overrides = flags.duplicate(true)
	_flag_path_cache.clear()


static func display_nation_name(nation: String) -> String:
	# The override outranks the static map: a formed nation must not fall
	# through to its authored name, nor to the camelCase split below
	# (which would render "DuchyOfWarsaw" as "Duchy Of Warsaw").
	if formation_overrides.has(nation):
		return formation_overrides[nation]
	if NATION_DISPLAY_NAMES.has(nation):
		return NATION_DISPLAY_NAMES[nation]
	# The camelCase split only applies to strict single-token alphabetic keys.
	# Anything carrying a space, hyphen, or digit is already display text
	# (e.g. region names like "Franche-Comte" pass through untouched, so the
	# helper is safe on mixed nation-or-region fields).
	for i in range(nation.length()):
		var ch := nation[i]
		if ch.to_upper() == ch.to_lower():
			return nation
	var result := ""
	for i in range(nation.length()):
		var ch := nation[i]
		if i > 0 and ch == ch.to_upper() and ch != ch.to_lower():
			result += " "
		result += ch
	return result


# === Diplomatic State Display (player-facing pills) ===
# Internal diplomatic states are SNAKE_CASE enums; multi-word states must not
# leak raw underscores to players (R7). Pills stay upper-case by convention.
const DIPLO_STATE_DISPLAY = {
	"NON_AGGRESSION": "NON-AGGRESSION",
}

static func display_diplo_state(state: String) -> String:
	if DIPLO_STATE_DISPLAY.has(state):
		return DIPLO_STATE_DISPLAY[state]
	return state.replace("_", " ")


# === Backend-Prose Nation Key Substitution ===
# Backend-composed prose (dispatch lines, notifications, headlines) can embed
# raw multi-word nation keys mid-sentence. These tokens never appear in
# correct display text, so whole-string replacement is safe. "Ottoman" is
# deliberately EXCLUDED: it is valid prose on its own ("the Ottoman court")
# and substituting "Ottoman Empire" would corrupt existing sentences.
const PROSE_NATION_KEY_SUBSTITUTIONS = {
	"KingdomOfItaly": "Kingdom of Italy",
	"PapalStates": "Papal States",
}

# PT-G5(a): the client had NO marshal-name helper at all. Nation keys are
# routed (`display_nation_name`), marshal keys never were — measured ~84
# raw camelCase renders in one campaign, with the correctly spaced name
# printing three lines below in the same block because the BACKEND
# humanizes `enemy_voice` and the dialog does not humanize its own.
#
# Mirrors `display_names.humanize_entity_name` exactly: split camelCase
# boundaries, and underscores to spaces.
static func humanize_entity_name(name: String) -> String:
	if name == "":
		return name
	var out := ""
	for i in name.length():
		var ch := name[i]
		if i > 0 and ch == ch.to_upper() and ch != ch.to_lower() 				and name[i - 1] != " " and name[i - 1] == name[i - 1].to_lower() 				and name[i - 1] != name[i - 1].to_upper():
			out += " "
		out += ch
	return out.replace("_", " ")


# LV-2 (row EP F2, Sept 25 2026): the marshal-name sibling of
# `display_nation_name` — the diorama nameplate and the war-table piece
# label rendered the roster KEY ("ArchdukeCharles"). One name for the
# concept, so a new surface reaches for it rather than the raw field.
static func display_marshal_name(name: String) -> String:
	return humanize_entity_name(name)


# LV-9 (row EP F2): "1 unanswered envoy(s)" — the `(s)` hedge stood at
# fourteen client sites. The client mirror of `display_names.plural`:
# the count and the noun, the noun agreeing with the count.
const _PLURAL_IRREGULAR = {
	"envoy": "envoys", "man": "men", "corps": "corps", "sail": "sail",
	"province": "provinces", "turn": "turns", "port": "ports",
	"region": "regions", "participant": "participants",
	"petition": "petitions",
}

## PC-X11 (S13e part 2): word-wrap `text` at `width` characters a line.
## A tooltip never wraps a line of its own, so a long reading (the truce's
## one wording) ran wider than the screen; paragraphs ("\n") are kept.
static func wrap_text(text: String, width: int = 96) -> String:
	var out: Array = []
	for para in text.split("\n"):
		var line: String = ""
		for word in para.split(" "):
			if line == "":
				line = word
			elif line.length() + 1 + word.length() > width:
				out.append(line)
				line = word
			else:
				line += " " + word
		out.append(line)
	return "\n".join(out)


# PC-F47 (S15 head, October 25, 2026): hover text wraps to the window. Godot's
# default hover popup (a `TooltipPanel` holding one `TooltipLabel`) never
# wraps — the counsel's 452-character refusal under "Generous peace" ran off a
# 1920 window at "...the alliance with Bavar" — and drew on a translucent
# panel (ui/main_theme.tres now styles it opaque). The engine offers no setting
# for either, and a custom tooltip (`_make_custom_tooltip`) needs a script on
# every control that carries one (seventy-odd `tooltip_text` sites, most of
# them `Button.new()`), so ONE hook serves them all: `wrap_tooltips` watches
# the tree for the engine's popup (`node_added`) and gives its label a
# measured, word-wrapped width. The width is a fraction of the logical viewport, between
# a floor and a ceiling — a tooltip never asks for more than the window has.
const TOOLTIP_WRAP_FRACTION := 0.4
const TOOLTIP_WRAP_MIN := 240.0
const TOOLTIP_WRAP_MAX := 720.0


static func tooltip_wrap_width(view_width: float) -> float:
	"""The widest a hover line may run (logical px) in a viewport this wide."""
	return minf(clampf(view_width * TOOLTIP_WRAP_FRACTION, TOOLTIP_WRAP_MIN, TOOLTIP_WRAP_MAX),
			maxf(view_width - 24.0, 120.0))


static func wrap_tooltips(tree: SceneTree) -> void:
	"""Install the tooltip wrap, once per run (the root window keeps the mark):
	main_menu.gd and main.gd call it from `_ready`, and the IQ-10 harness
	mirrors the call. Safe to call again."""
	if tree == null or tree.root == null or tree.root.has_meta("tooltip_wrap"):
		return
	tree.root.set_meta("tooltip_wrap", true)
	tree.node_added.connect(_wrap_tooltip_popup)
	# Session UI-2: a page's chips are rimmed buttons now (bb_button_chip), so
	# no link draws an underline — a link reads by its colour, its ▸ and the
	# pointer, and a chip by its rim.
	tree.node_added.connect(_unline_links)


static func _unline_links(node: Node) -> void:
	if node is RichTextLabel:
		(node as RichTextLabel).meta_underlined = false
		# Session UI-3: a hinted chip or ⓘ draws no dashed underline either (the
		# engine's default for [hint]) — a chip reads by its rim, the ⓘ by itself.
		(node as RichTextLabel).hint_underlined = false


static func _wrap_tooltip_popup(node: Node) -> void:
	"""The tree's `node_added` handler (the audio hook and the High-contrast
	re-tone take the same seam). The engine parents its hover popup to the
	hovered control — a `PopupPanel` whose theme variation is "TooltipPanel",
	holding one Label (measured in 4.4.1; its class name reads PopupPanel) —
	so it is told by that variation; anything else, or a popup whose label
	the engine one day stops using, is left exactly as it arrives."""
	if not (node is PopupPanel) or (node as PopupPanel).theme_type_variation != &"TooltipPanel":
		return
	var view: Vector2 = node.get_tree().root.get_visible_rect().size
	for child in node.get_children():
		if child is Label:
			fit_tooltip_label(child as Label, view)
	_hold_tooltip(node)


# Session UI-5 (November 12, 2026): Settings → Tooltip delay. Godot 4.4.1 reads
# `gui/timers/tooltip_delay_sec` ONCE, when the root viewport is made — a
# probe measured the popup at 505 ms with the setting changed at run time to
# 1.6 s and to 0.1 s alike. So project.godot sets the engine's floor (this
# constant) and the rest of the player's delay is spent with the popup drawn
# transparent: it is revealed when the delay has passed, and a hover that
# moves on first never shows it (the engine frees the popup; the reveal finds
# no node).
const TOOLTIP_ENGINE_FLOOR_S := 0.05


static func _hold_tooltip(popup: Node) -> void:
	var extra := UiSettings.get_tooltip_delay_seconds() - TOOLTIP_ENGINE_FLOOR_S
	if extra <= 0.01 or not popup.is_inside_tree():
		return
	for child in popup.get_children(true):
		if child is CanvasItem:
			(child as CanvasItem).modulate.a = 0.0
	var t := popup.get_tree().create_timer(extra)
	t.timeout.connect(Callable(Utils, "_reveal_tooltip").bind(popup.get_instance_id()))


static func _reveal_tooltip(popup_id: int) -> void:
	var popup = instance_from_id(popup_id)
	if not is_instance_valid(popup):
		return
	for child in (popup as Node).get_children(true):
		if child is CanvasItem:
			(child as CanvasItem).modulate.a = 1.0


static func fit_tooltip_label(label: Label, view: Vector2) -> void:
	"""Word-wrap a hover label at `tooltip_wrap_width` and give it the wrapped
	block's own size as its minimum, so the popup is sized once, right — not
	one wrapped-per-word line tall until the next layout pass. A tip that
	already fits keeps its single natural line. A tip that wrapped TALLER than
	the window (the war card's 25 lines at Interface Scale 2.0, an 800 x 450
	logical window, where a 320-px column would stand a thousand px high)
	widens by a third at a time, to the window's own width, before it
	overflows."""
	var wrap := tooltip_wrap_width(view.x)
	var widest := maxf(view.x - 24.0, wrap)
	var font: Font = label.get_theme_font("font")
	var font_px: int = label.get_theme_font_size("font_size")
	if font == null or label.text == "":
		return
	var line_h: float = maxf(font.get_height(font_px), 1.0)
	var spacing: float = float(label.get_theme_constant("line_spacing"))
	var block: Vector2 = font.get_multiline_string_size(
			label.text, HORIZONTAL_ALIGNMENT_LEFT, wrap, font_px)
	if block.x <= 0.0:
		return
	var rows: int = maxi(int(round(block.y / line_h)), 1)
	while rows * (line_h + spacing) > view.y - 32.0 and wrap < widest - 1.0:
		wrap = minf(wrap * 1.33, widest)
		block = font.get_multiline_string_size(label.text, HORIZONTAL_ALIGNMENT_LEFT, wrap, font_px)
		rows = maxi(int(round(block.y / line_h)), 1)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.custom_minimum_size = Vector2(ceilf(block.x) + 1.0,
			ceilf(rows * line_h + (rows - 1) * spacing))


static func turn_events_beside_lapses(data: Dictionary) -> Array:
	"""S14C-X27: the dispatch's TURN EVENTS without a sentence LAPSED ENVOYS
	prints — IQ-7 R8(b) threads a lapsed petition's priced receipt into both
	(the payload keeps both rows); the player reads it once, under the
	envoys, where every lapsed letter's sentence stands."""
	var lapsed := {}
	for lapse in data.get("lapsed_offers", []):
		if lapse is Dictionary and str(lapse.get("line", "")) != "":
			lapsed[str(lapse.get("line"))] = true
	var out: Array = []
	for evt in data.get("turn_events", []):
		if evt is Dictionary and lapsed.has(str(evt.get("message", ""))):
			continue
		out.append(evt)
	return out


static func quote_price(q: Dictionary) -> String:
	"""Row BA, BA-4 (BA3-X5): the price a quote states in words, capitalised —
	"A word of the day — 1 point" for an order that is a word of an open day
	of battle (the backend's `price`), "" for every other order (the caller
	prints its actions)."""
	var said := str(q.get("price", "")).strip_edges()
	return said.substr(0, 1).to_upper() + said.substr(1) if said != "" else ""


static func quote_price_tail(q: Dictionary) -> String:
	"""A quote's price as a chip's tail: `1 point` for a word of the day (`free`
	for one that asks none), `2 actions` for every other order — and `free` for an
	order that would be taken at no action (Davout's counter-punch), as the
	card and the map's badge say it (the session's review, lane 5: the chip
	said `0 AP` beside them). A refused quote keeps its bare figure. Row PW
	(PW2-D1): the figure is in actions, never "AP"."""
	if str(q.get("word", "")) != "":
		var points := int(q.get("points", 0))
		return "free" if points <= 0 else plural(points, "point")
	var ap := int(q.get("ap", 0))
	if ap <= 0 and bool(q.get("ok", true)):
		return "free"
	return plural(ap, "action")


static func plural(n: int, noun: String) -> String:
	if n == 1:
		return str(n) + " " + noun
	if _PLURAL_IRREGULAR.has(noun):
		return str(n) + " " + _PLURAL_IRREGULAR[noun]
	if noun.ends_with("s") or noun.ends_with("x") or noun.ends_with("ch") or noun.ends_with("sh"):
		return str(n) + " " + noun + "es"
	if noun.ends_with("y") and noun.length() > 1 and not ("aeiou".contains(noun[noun.length() - 2])):
		return str(n) + " " + noun.substr(0, noun.length() - 1) + "ies"
	return str(n) + " " + noun + "s"


# S14E-X122 (S14f part 2): the caption both dispatch screens print under the
# headline when the re-read's board has moved since the morning's briefing
# (`stale_headline`, set by the backend's `_readable_dispatch`).
const DISPATCH_AS_OF_THE_MORNING := "Headline and Berthier's note: as of this morning's dispatch. The marshal rows below are as they stand now."


static func cabinet_shut_line(answer_by_turn: int = 0) -> String:
	"""S14E-18 (S14f part 2): the Cabinet's lock, in ONE sentence — a letter
	that stands unanswered keeps the wizard shut (`dialogue_pending`) until it
	is answered or the turn ends. Said at the click ("Not Now" echo), on Not
	Now's tooltip, on the locked Cabinet button and in the wizard's notice. A
	call to arms stands to its answer-by turn, and says so."""
	if answer_by_turn > 0:
		return "the Cabinet stays shut until it is answered or turn %d ends." % answer_by_turn
	return "the Cabinet stays shut until it is answered or the turn ends."


static func upper_first(text: String) -> String:
	"""S14G-6 (Pre-Deploy S14h part 1): the first letter in capitals, the rest
	untouched ("the Cabinet stays shut..." -> "The Cabinet stays shut...") — a
	sentence that was built to follow a dash, set to start one."""
	if text.length() == 0:
		return text
	return text.substr(0, 1).to_upper() + text.substr(1)


static func cabinet_shut_sentence(answer_by_turn: int = 0) -> String:
	"""S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): the lock's ONE
	sentence (`cabinet_shut_line`) set to start a sentence — the letter's body
	prints it in amber, and the line under the letter's buttons leads it with
	"Set aside — ". One source: every surface that says the lock calls
	`cabinet_shut_line`, never a second wording."""
	return upper_first(cabinet_shut_line(answer_by_turn))


static func cabinet_shut_letters(courts: Array) -> String:
	"""S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): WHOSE letters shut the
	Cabinet, as a noun phrase — "Austria's letter", "Austria's and Prussia's
	letters". `courts` is the backend's `cabinet_locked_by` (printed forms, so
	"the Ottoman Empire's letter"); "" when no court is named."""
	var owners: Array = []
	for court in courts:
		var named := str(court).strip_edges()
		if named != "" and not owners.has(named + "'s"):
			owners.append(named + "'s")
	if owners.is_empty():
		return ""
	if owners.size() == 1:
		return str(owners[0]) + " letter"
	return ", ".join(PackedStringArray(owners.slice(0, owners.size() - 1))) + " and " + str(owners[owners.size() - 1]) + " letters"


static func cabinet_shut_lead(courts: Array, capitalize: bool = false) -> String:
	"""S14G-6 (Pre-Deploy S14h part 1): the lock with a name in it — the lead
	every surface puts before `cabinet_shut_line`: "Austria's letter stands
	unanswered — " (several: "Austria's and Prussia's letters stand
	unanswered — "; no court named: "a letter stands unanswered — "). The
	sentence after the dash is always `cabinet_shut_line`, called by the
	surface itself: the lock is worded in ONE place."""
	var letters := cabinet_shut_letters(courts)
	var plural_letters := letters.ends_with("letters")
	if letters == "":
		letters = "a letter"
	var lead := letters + (" stand" if plural_letters else " stands") + " unanswered — "
	return upper_first(lead) if capitalize else lead


static func humanize_nation_keys_in_text(text: String) -> String:
	var result := text
	# NA-6: the formation overrides run FIRST and shadow the static map.
	# Order is load-bearing: PROSE_NATION_KEY_SUBSTITUTIONS rewrites
	# "KingdomOfItaly" -> "Kingdom of Italy", after which the raw token is
	# gone and the override below could never match — which made the whole
	# formation branch dead for the entire v1 formable set.
	for key in formation_overrides:
		if _is_prose_safe_nation_key(key) and result.contains(key):
			result = result.replace(key, formation_overrides[key])
	for key in PROSE_NATION_KEY_SUBSTITUTIONS:
		# A live override already renamed this tag — never re-apply the
		# authored (now dead) name over it.
		if formation_overrides.has(key):
			continue
		if result.contains(key):
			result = result.replace(key, PROSE_NATION_KEY_SUBSTITUTIONS[key])
	# ONLY prose-safe tags are substituted above — that is, tags that
	# are safe to substring-replace. A tag that is also a province name on
	# this map (Normandy, Rome) or valid standalone prose would corrupt
	# every sentence containing the word; that is the documented `Ottoman`
	# exclusion above, and the NA-6c carve tags hit it head-on. Multi-token
	# camelCase tags ("KingdomOfItaly") never occur in correct prose, so
	# they are safe. Single-word tags are skipped and rely on the exact-key
	# display_nation_name() path instead.
	return result


static func _is_prose_safe_nation_key(key: String) -> bool:
	"""True when a nation tag can never appear as ordinary prose — i.e. it
	is a multi-token camelCase key like "KingdomOfItaly". Single words
	("Holland", "Normandy", "Rome") are NOT safe to substring-replace."""
	var seen_lower := false
	for i in range(key.length()):
		var ch := key[i]
		if ch.to_upper() == ch.to_lower():
			return false   # space, hyphen or digit — already display text
		if i > 0 and ch == ch.to_upper() and seen_lower:
			return true    # a second capitalised token
		if ch == ch.to_lower():
			seen_lower = true
	return false

# === Map Connection Line Color ===
# Slice 7.5 fold (user report: lines blend in with the map): sea-link routes
# draw as dashed dark map-ink — the old light grey vanished against the
# blue-grey sea art and read as a rendering artifact rather than a route.
const COLOR_CONNECTION = Color(0.25, 0.17, 0.1, 0.8)

# === Default Fallback Colors for Unknown Nations ===
# Deliberately artificial magenta (Slice 7.5 / DEF-10): the old muted red sat
# a blended deltaE ~4 from Switzerland, so an unmapped controller silently
# impersonated Swiss territory. A controller falling back to this color is a
# BUG to be seen, not camouflage.
const COLOR_ENEMY_DEFAULT = Color(0.9, 0.05, 0.85)

# === Shared UI Chrome Colors (Color objects for StyleBox / theme overrides) ===
# UI-2 Part 2 centralization: these navy/gold/state Colors recurred inline
# across the HUD, ledger, and popup scripts (top_bar, both ledgers, popup_base,
# war status/detail, notifications, dialogs). Single source so a re-skin is one
# edit instead of touching dozens of scenes. The COLOR_* consts above are hex
# STRINGS for BBCode; these are the Color-object equivalents for
# add_theme_*_override() and StyleBoxFlat. Values are byte-identical to the
# literals they replace (the gold matches main_theme.tres / COLOR_GOLD).
const UI_GOLD := Color(0.85, 0.75, 0.55, 1.0)                    # primary gold accent (borders, active text)
const UI_GOLD_BRIGHT := Color(0.941176, 0.878431, 0.690196, 1.0)  # hover/focus gold
const UI_PANEL_BG := Color(0.12, 0.14, 0.18, 1.0)               # normal tab / bar panel fill
const UI_ACTIVE_TAB_BG := Color(0.25, 0.22, 0.15, 1.0)         # active tab / highlighted button fill
const UI_POPUP_BG := Color(0.1, 0.1, 0.18, 0.95)               # modal popup panel fill (matches theme PanelContainer)
const UI_TEXT_DIM := Color(0.75, 0.72, 0.65, 1.0)              # dimmed label text
# UXR-D2 (Pre-Deploy S9b): the dim ladder, faintest first — 666670, 808080,
# a0a0a8, UI_TEXT_DIM, and the step High contrast adds above it.
const DIM_LADDER: Array = [
	Color(0.4, 0.4, 0.4392, 1.0), Color(0.502, 0.502, 0.502, 1.0),
	Color(0.6275, 0.6275, 0.6588, 1.0), UI_TEXT_DIM, Color(0.8667, 0.8392, 0.7843, 1.0)]
# The step that reads 4.5 : 1 on the game's panels: High contrast leaves no
# dim text under it (808080 on the navy panel read 4.3 : 1).
const DIM_FLOOR_INDEX := 2
const UI_ALERT := Color(0.85, 0.25, 0.25, 1.0)                 # alert / danger red
const UI_WARNING := Color(0.85, 0.65, 0.2, 1.0)               # amber warning / threat
# Score / balance-bar palette (shared by war_status_panel + war_detail_popup):
const UI_SCORE_POSITIVE := Color(0.29, 0.67, 0.29)            # winning green
const UI_SCORE_NEGATIVE := Color(0.67, 0.27, 0.27)           # losing red
# S12 (the re-read's shoot): the war HUD's losing score as TEXT on its row
# chrome read 2.77 : 1; the same red, lighter (b84e4e, 3.20 : 1 as a caption).
const UI_SCORE_NEGATIVE_TEXT := Color(0.722, 0.306, 0.306)
const UI_SCORE_NEUTRAL := Color(0.75, 0.75, 0.78)           # neutral grey
const UI_BAR_BG := Color(0.15, 0.15, 0.2, 0.8)              # score bar track
# UXR-3 fixes (Pre-Deploy S12, R4 "0 one-off greys in a surface's own files"):
# every grey a script drew as a literal is a named token here, its value
# unchanged. Alpha is part of the token where the site drew one.
const UI_REASON_GREY := Color(0.6, 0.6, 0.65, 1)            # a closed arm's reason line (wizard, petition card)
# Session UI-2 (November 12, 2026): the alert red lifted for words and
# figures on the dark ground — UI_ALERT (d94040) read 4.36 : 1 on the top
# bar and 4.24 on a book's page as body type; this (de5757) reads 5.1 and 5.0.
const UI_ALERT_TEXT := Color(0.871, 0.341, 0.341, 1.0)
# The map plaques' greys and the region panel's quiet badge, named (R4).
const UI_PLAQUE_DIM_INK := Color(0.72, 0.72, 0.74, 1.0)       # a stale plaque's figures
const UI_PLAQUE_FADED_RIM := Color(0.62, 0.62, 0.64, 0.55)    # a stale plaque's rim
const UI_PLAQUE_FADE_TO := Color(0.5, 0.5, 0.5)               # a stale plaque's band fades toward it
const COLOR_BADGE_QUIET := "6b6f80"                            # the region panel's kind-of-province badge
const COLOR_BADGE_QUIET_SOLID := "5f6376"                      # a quiet badge drawn as a SOLID fill (the enemy phase's outcome badges): f4ead2 on it reads 4.97:1; COLOR_BADGE_QUIET stays for the translucent tags
const UI_DISABLED_TEXT := Color(0.55, 0.55, 0.55, 0.8)      # the title screen's disabled button text
const UI_FAINT_BORDER := Color(0.5, 0.48, 0.42, 0.2)        # the title screen's disabled button border
# Session UI-4: a WAITING title-screen button's ink — no face, still read (4.5 : 1+ on the dark painting)
const UI_MENU_WAITING_INK := Color(0.68, 0.66, 0.60)
const UI_VERSION_LINE := Color(0.65, 0.63, 0.58, 0.8)       # the build line (title screen, pause menu)
const UI_CLOSED_ARM := Color(0.55, 0.52, 0.48, 1)           # the petition card's closed command arm
const UI_MAILBOX_NOTE := Color(0.7, 0.72, 0.78, 1.0)        # the letter-book's caption note
const UI_MAILBOX_IDLE_BORDER := Color(0.26, 0.3, 0.38, 0.9) # a waiting letter's border
const UI_MAILBOX_WAITING := Color(0.66, 0.66, 0.7, 1.0)     # the WAITING badge
const UI_TURN_STAMP := Color(0.56, 0.58, 0.64, 1.0)         # a letter's turn stamp; the letter-book hint
const UI_MAILBOX_TERMS := Color(0.68, 0.72, 0.8, 1.0)       # a digest letter's terms line
const UI_RAIL_TURN_STAMP := Color(0.58, 0.58, 0.64, 1)      # the notice rail's turn stamp
const UI_ENVOY_IDLE_BORDER := Color(0.32, 0.35, 0.42, 0.9)  # the top bar's idle Envoys border
const UI_ENVOY_IDLE_HOVER := Color(0.16, 0.18, 0.23, 0.95)  # its hover fill
const UI_BAR_CENTER_HUD := Color(0.35, 0.35, 0.4, 0.6)      # the war HUD bar's centre tick
const UI_BAR_CENTER_DETAIL := Color(0.4, 0.4, 0.45, 0.6)    # the war-detail bar's centre tick
const UI_NEUTRAL_FIGURE := Color(0.6, 0.6, 0.6)             # a tableau figure with no nation colour
const UI_ABSENT_FIGURE := Color(0.62, 0.62, 0.66, 1.0)      # a no-show's line on the tableau's shelf
const UI_ABSENT_WASH := Color(0.62, 0.62, 0.66, 0.9)        # the no-show shelf's figure wash
const UI_DIORAMA_BAIZE := Color(0.129, 0.208, 0.153, 1.0)   # the tableau's green felt
const UI_TOPPLE_TINT := Color(0.52, 0.47, 0.44, 1.0)        # a fallen figure
const UI_FOUNDER_TINT := Color(0.42, 0.40, 0.42, 1.0)       # a foundering ship
const UI_DEAD_RING := Color(0.45, 0.45, 0.48, 1.0)          # a fallen marshal's locket ring
# Row BA (BA-1, November 14, 2026): the corps plinth and the battle's acts.
const UI_PLINTH_FACE_DOWN := Color(0.62, 0.60, 0.58, 1.0)   # a beaten corps' slab, dulled
const UI_CORPS_UNSEEN := Color(0.30, 0.27, 0.24, 1.0)       # an enemy corps coming up, not yet made out
# Row BA (BA-2, November 14, 2026): the walls, the works and the reserve.
const UI_WALL_STONE := Color(0.58, 0.55, 0.50, 1.0)         # a garrison's curtain wall
const UI_WALL_SHADE := Color(0.36, 0.33, 0.30, 1.0)         # its shaded face and its gate
const UI_WALL_SCAR := Color(0.20, 0.17, 0.15, 1.0)          # shot holes, and the breach's dark
# Row BA (BA-5, November 17, 2026): the ground on the table and the exits' cards.
const UI_GROUND_STONE := Color(0.40, 0.42, 0.38)             # a town's walls and roofs drawn on the felt
const UI_WORKS_EARTH := Color(0.42, 0.33, 0.22, 1.0)        # field works: thrown-up earth
const UI_WORKS_CREST := Color(0.56, 0.46, 0.32, 1.0)        # the rampart's lit crest
const UI_WHITE_FLAG := Color(0.93, 0.91, 0.86, 1.0)         # a garrison's white flag
const UI_SQUARE_MARK := Color(0.79, 0.76, 0.70, 0.75)       # the ground mark of a corps in square
const UI_END_PLATE_BG := Color(0.17, 0.15, 0.11, 1.0)       # the end card's register plate
const UI_HINT_GREY := Color(0.7, 0.7, 0.75, 1)              # a dialog's hint line (Load, Reward)
# Session UI-6 (November 13, 2026): the title screen's drawn gilt faces and the
# tableau's secondary Replay face — named here, never one-off literals (UXR-3's
# consistency census).
const UI_MENU_FACE_PROMINENT := Color(0.13, 0.15, 0.23, 0.92)  # the menu's prominent live face
const UI_MENU_FACE := Color(0.105, 0.12, 0.19, 0.9)            # a sibling live face
const UI_MENU_FACE_FOOT := Color(0.065, 0.08, 0.135, 0.94)     # a live face's lower band
const UI_MENU_FACE_HOVER := Color(0.17, 0.185, 0.28, 0.94)     # a live face under the pointer
const UI_MENU_FACE_HOVER_FOOT := Color(0.09, 0.105, 0.17, 0.95)
const UI_MENU_FACE_PRESSED := Color(0.09, 0.09, 0.08, 0.95)    # the sunk well
const UI_MENU_FACE_PRESSED_FOOT := Color(0.12, 0.11, 0.09, 0.95)
const UI_REPLAY_FACE := Color(0.13, 0.095, 0.06, 1.0)          # the tableau's Replay (secondary)
const UI_REPLAY_FACE_HOVER := Color(0.20, 0.15, 0.09, 1.0)
const COLOR_REPORT := "aaaaaa"                              # the enemy phase's report lines (toned at the site)
# UXR3-X4 (Pre-Deploy S12 part 2): the war-room log's own colours, named —
# main.gd wrote them as literals the contrast instrument cannot read (the log
# appends, so its frame census sees only its default). Values unchanged; a
# census holds each at 4.5 : 1 on the command window's panel.
const LOG_REPORT := "cccccc"                                # battle-report lines
const LOG_ALARM := "e66262"                                 # a settlement that cannot reopen
const LOG_CASUALTY_RED := "d96868"                          # the enemy's casualties (cd5c5c read 3.95 : 1)
const LOG_TERRAIN := "b0a890"                               # terrain notes in a report
const COLOR_CHIP_BG := "233043"                             # an order chip's fill (CODE6-3: named, never written raw)
const COLOR_CHIP_BG_NAVY := "22283a"                        # the Marshalate's Back chip
const COLOR_CHIP_BG_GREEN := "1e3320"                       # the Commission chip
# The war room's map: the renderer's 29 grey literals, values unchanged.
const MAP_UNWIRED_GREY := Color(0.32, 0.32, 0.34, 1.0)      # a province not yet in play
const MAP_CONNECTION_GREY := Color(0.6, 0.6, 0.6)           # a road with no colour of its own
const MAP_FOG_BORDER := Color(0.25, 0.25, 0.3)              # an unknown province's border
const MAP_FOG_TEXT := Color(0.5, 0.5, 0.55)                 # unknown / last-known text
const MAP_STALE_TEXT := Color(0.7, 0.7, 0.75)               # stale text; a fogged tooltip's border
const MAP_NEUTRAL_NATION := Color(0.5, 0.5, 0.5)            # a force or province with no nation colour
const MAP_CHIP_BORDER := Color(0.4, 0.4, 0.45)              # a force chip's border
const MAP_CHIP_DARK_BORDER := Color(0.25, 0.22, 0.18)       # a garrison chip's border on a light fill
const MAP_TEXT_GREY := Color(0.7, 0.7, 0.7)                 # secondary tooltip and chip text
const MAP_TOOLTIP_BORDER := Color(0.6, 0.6, 0.7)            # a force tooltip's border
const MAP_TOOLTIP_FOG_BORDER := Color(0.4, 0.4, 0.5)        # an unknown province's tooltip border
const MAP_UNKNOWN_TEXT := Color(0.55, 0.55, 0.6)            # "Income: Unknown", "Stability: Unknown"
# Session UI-3: the circle-map fallback's province rim — a one-off grey the
# census had passed only because a mis-scanned span covered it (value unchanged).
const MAP_CIRCLE_RIM := Color(0.2, 0.18, 0.16, 0.9)
# S14E-D10 (Pre-Deploy S14f part 2): the Descent camp's wash on its four provinces
# while the camp counts, and its tooltip line (the Admiralty's count).
const MAP_CAMP_WASH := Color(0.95, 0.66, 0.22, 0.30)         # the camp is counting its turns
const MAP_CAMP_WASH_STAGED := Color(0.96, 0.50, 0.18, 0.44)  # the descent is staged
const MAP_CAMP_TEXT := Color(0.96, 0.74, 0.40)               # "Descent camp: 46,500 men, 2 turns"

# === The chrome kit (Session UI, November 11, 2026) ===
# ONE frame, ONE rule, ONE tab strip, ONE card. Every window used to carry its
# own StyleBoxFlat (a navy fill in a thick tan rounded border — thirty-four
# copies of it) and three scripts each built their own tab styles. The frame
# is `scripts/gilt_frame.gd` (a scripted StyleBox: vector, crisp at every
# Interface Scale); scenes name it as a sub_resource, code builds it through
# `gilt_frame()` below. docs/UI_VISUAL_FOUNDATION_SPEC.md §9 is the record.
const GILT_FRAME := preload("res://scripts/gilt_frame.gd")
const CARD_UNDERLAY := preload("res://scripts/card_underlay.gd")
# The frame's weights (gilt_frame.gd `Weight`): screens and popups; panels that
# live over the map; the smallest chrome.
const FRAME_WINDOW := 0
const FRAME_HUD := 1
const FRAME_HAIRLINE := 2
const UI_LEATHER := "res://assets/textures/fabric_leather_01_diff_1k.jpg"
# The command window's leather, as the theme's PanelContainer tints it.
const UI_LEATHER_TINT := Color(0.24, 0.27, 0.46, 0.96)
# The words on a gilt-filled (primary) button.
const UI_INK_NAVY := Color(0.07, 0.085, 0.14, 1.0)
# The war room's strip: deeper than a panel, so the map's colours read against it.
const UI_STRIP_BG := Color(0.043, 0.055, 0.094, 0.97)
# The desk the map lies on (the leather's own brown, darkened).
const UI_DESK_TINT := Color(0.34, 0.235, 0.15, 1.0)
# Row FUN, FUN-5 (FUN5-24): the band behind a long paragraph's head in the
# command log (the log's own dark leather, near opaque), and its hairline.
const UI_LOG_HEAD_BAND := Color(0.105, 0.08, 0.1, 0.97)
const UI_LOG_HEAD_RULE := Color(0.85, 0.75, 0.55, 0.45)


static func gilt_frame(fill: Color = UI_POPUP_BG, tone: Color = UI_GOLD,
		weight: int = FRAME_WINDOW, margin: float = 24.0) -> StyleBox:
	"""The game's window chrome for a panel built in code: its fill, its tone
	(the gilt, or a surface's own amber / crimson), its weight, and one content
	margin on every side (set the four apart on the box when they differ)."""
	var frame: StyleBox = GILT_FRAME.new()
	frame.set("bg_color", fill)
	frame.set("border_color", tone)
	frame.set("weight", weight)
	frame.set_content_margin_all(margin)
	return frame


static func leather_frame(weight: int = FRAME_HUD, margin: float = 12.0) -> StyleBox:
	"""The HUD's panel: the theme's leather inside a gilt frame."""
	var frame := gilt_frame(Color(0.07, 0.075, 0.12, 1.0), UI_GOLD, weight, margin)
	frame.set("texture", load(UI_LEATHER))
	frame.set("texture_modulate", UI_LEATHER_TINT)
	frame.set("wash", 0.12)
	return frame


static func frame_thickness(box: StyleBox) -> float:
	"""How far a gilt frame reaches in from its panel's edge (0 for any other
	box) — what a corner control, the resize grip's hatch, must clear."""
	if box != null and box.has_method("thickness"):
		return float(box.call("thickness"))
	return 0.0


static func tab_styles(margin_h: float = 6.0, margin_v: float = 3.0) -> Dictionary:
	"""ONE tab strip — {normal, hover, pressed, active}. A closed book is its
	words alone; the pointer lifts a faint ground under it; the open book
	stands on a gilt underline over the same ground. The margins are the
	caller's own (a strip's buttons keep the size they had)."""
	var normal := StyleBoxFlat.new()
	normal.draw_center = false
	var hover := StyleBoxFlat.new()
	hover.bg_color = Color(UI_GOLD, 0.08)
	var pressed := StyleBoxFlat.new()
	pressed.bg_color = Color(UI_GOLD, 0.04)
	var active := StyleBoxFlat.new()
	active.bg_color = Color(UI_GOLD, 0.12)
	active.border_width_bottom = 2
	active.border_color = UI_GOLD_BRIGHT
	for box in [normal, hover, pressed, active]:
		box.content_margin_left = margin_h
		box.content_margin_right = margin_h
		box.content_margin_top = margin_v
		box.content_margin_bottom = margin_v
	return {"normal": normal, "hover": hover, "pressed": pressed, "active": active}


static func dress_tab(tab: Button, styles: Dictionary) -> void:
	"""A strip's button at rest: the closed book's three states and no focus
	box (the strip's focus is the open book's underline)."""
	if tab == null:
		return
	tab.add_theme_stylebox_override("normal", styles["normal"])
	tab.add_theme_stylebox_override("hover", styles["hover"])
	tab.add_theme_stylebox_override("pressed", styles["pressed"])
	tab.add_theme_stylebox_override("focus", StyleBoxEmpty.new())


static func tint_tab(tab: Button, active: bool) -> void:
	"""A strip's words: the open book's bright, a closed book's dim — toned,
	so a closed book keeps its raised step under High contrast (this is set
	again at every switch, after `contrast_node` has had its one look)."""
	if tab == null:
		return
	tab.add_theme_color_override("font_color", UI_GOLD_BRIGHT if active else toned(UI_TEXT_DIM))
	tab.add_theme_color_override("font_hover_color", UI_GOLD_BRIGHT)


# ── The dressed page: cards ────────────────────────────────────────────────
# A text-heavy book is ONE RichTextLabel. A builder wraps an entry between
# these two invisible marks and `scripts/card_underlay.gd` paints a card behind
# the lines between them. The marks are empty no-op colour tags: nothing is
# drawn for them and nothing is added to `get_parsed_text()`, so the words a
# reader, an instrument or a driven test takes off the screen are unchanged.
const CARD_CLOSE := "[bgcolor=#00000000][/bgcolor]"


static func card_open(tone_hex: String = COLOR_GOLD) -> String:
	"""Open a card whose hairline and spine take `tone_hex` (six digits, no
	'#'): the gilt by default, a state's own colour where the entry has one."""
	var tone := tone_hex if tone_hex.length() == 6 and tone_hex.is_valid_hex_number(false) else COLOR_GOLD
	return "[fgcolor=#" + tone + "00][/fgcolor]"


static func card_page(label: RichTextLabel) -> void:
	"""Give a content label its card underlay (once): call it in a screen's
	`_ready`. A page with no marks draws no cards."""
	CARD_UNDERLAY.attach(label)


# ── The dressed page: the figure column ────────────────────────────────────
# A book's "label: 1,234g" lines were set with runs of spaces that no
# proportional face lines up. On each run of such lines ONE of the spaces after
# the colon becomes an invisible inline image of measured width, so the figures
# stand right-aligned in one column, in lining tabular numerals. An image is a
# single space to `get_parsed_text()`: the page's words are character-identical.
const FIGURE_GAP := 18.0
const _FIGURE_SPACER := "[img color=#00000000 width=%d height=1]res://assets/ui/bars/bar_0.png[/img]"
const _FIGURE_OPEN := "[opentype_features=tnum,lnum]"
const _FIGURE_CLOSE := "[/opentype_features]"
static var _figure_re: RegEx = null


static func figure_row(line: String) -> Dictionary:
	"""One line read as 'label: figure' — {space_at, figure_from, figure_to,
	label, spaces, figure} in the line's own indices — or {} when it is not one
	(no gold figure after a colon, or a link / image / escape on the line)."""
	if line.find("[url") >= 0 or line.find("[img") >= 0 or line.find("[lb]") >= 0 or line.find("[rb]") >= 0:
		return {}
	if _figure_re == null:
		_figure_re = RegEx.create_from_string("^( *[^:]{1,60}:)( +)([+\\-−]?\\d[\\d,]*g)(?![\\w])")
	# the words the line shows, and where each stands in the line
	var shown := ""
	var at: Array = []
	var i := 0
	while i < line.length():
		if line[i] == "[":
			var close := line.find("]", i)
			if close < 0:
				return {}
			i = close + 1
			continue
		shown += line[i]
		at.append(i)
		i += 1
	var m := _figure_re.search(shown)
	if m == null:
		return {}
	var label := m.get_string(1)
	var spaces := m.get_string(2)
	var figure := m.get_string(3)
	var first: int = m.get_start(3)
	var last: int = m.get_end(3) - 1
	# the figure must stand whole in the line (no tag inside it)
	if int(at[last]) - int(at[first]) != figure.length() - 1:
		return {}
	return {"space_at": int(at[label.length()]), "figure_from": int(at[first]),
			"figure_to": int(at[last]) + 1, "label": label, "spaces": spaces.length(), "figure": figure}


static func bb_tabulate(bbcode: String, label: RichTextLabel) -> String:
	"""Stand the gold figures of every run of 'label: figure' lines in one
	right-aligned column (the header comment says how). A blank line ends a
	run, so each block of the page keeps its own column."""
	if label == null or bbcode == "":
		return bbcode
	var font: Font = label.get_theme_font("normal_font")
	var size: int = label.get_theme_font_size("normal_font_size")
	if font == null or size <= 0:
		return bbcode
	var figures := FontVariation.new()
	figures.base_font = font
	var server := TextServerManager.get_primary_interface()
	figures.opentype_features = {server.name_to_tag("tnum"): 1, server.name_to_tag("lnum"): 1}
	var space_w := font.get_string_size(" ", HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	var lines := bbcode.split("\n")
	var run: Array = []
	for n in range(lines.size() + 1):
		var row := figure_row(lines[n]) if n < lines.size() else {}
		if not row.is_empty():
			row["line"] = n
			row["label_w"] = font.get_string_size(row["label"], HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
			row["figure_w"] = figures.get_string_size(row["figure"], HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
			run.append(row)
			continue
		if n < lines.size() and bb_plain(lines[n]) != "":
			continue    # a note between two figure lines: the run goes on
		if run.size() >= 2:
			var widest_label := 0.0
			var widest_figure := 0.0
			for r in run:
				widest_label = maxf(widest_label, r["label_w"])
				widest_figure = maxf(widest_figure, r["figure_w"])
			var column := widest_label + FIGURE_GAP + widest_figure
			for r in run:
				var gap: float = column - float(r["label_w"]) - float(r["figure_w"]) \
						- float(int(r["spaces"]) - 1) * space_w
				var text: String = lines[int(r["line"])]
				# the figure first (the later index), then the space before it
				text = text.substr(0, r["figure_to"]) + _FIGURE_CLOSE + text.substr(r["figure_to"])
				text = text.substr(0, r["figure_from"]) + _FIGURE_OPEN + text.substr(r["figure_from"])
				text = text.substr(0, r["space_at"]) + (_FIGURE_SPACER % maxi(int(round(gap)), 1)) \
						+ text.substr(int(r["space_at"]) + 1)
				lines[int(r["line"])] = text
		run.clear()
	return "\n".join(lines)


# === UI-3 Icon Wiring Helpers ===
# The curated icon sets ship as WHITE silhouettes (game-icons: black bg stripped;
# phosphor: currentColor→#ffffff), so a gold icon_*_color tint lands the intended
# hue. These centralize the two button-icon patterns so every screen wires icons
# identically (display-only, GR6).
const ICON_PHOSPHOR := "res://assets/ui/icons/phosphor/"
const ICON_GAME := "res://assets/ui/icons/game-icons/"

static func apply_icon_only_button(btn, icon_path: String) -> void:
	"""Turn a small text button (a close X, etc.) into a tinted icon-only button:
	transparent bg, tight margins so a 256px SVG shrinks to the button, gold tint
	that brightens on hover. `expand_icon` keeps the source high-res (crisp at any
	UI scale)."""
	if btn == null:
		return
	var tex = load(icon_path)
	if tex == null:
		return
	btn.text = ""
	btn.icon = tex
	btn.expand_icon = true
	var empty := StyleBoxEmpty.new()
	empty.set_content_margin_all(3)
	for state in ["normal", "hover", "pressed", "focus", "disabled"]:
		btn.add_theme_stylebox_override(state, empty)
	btn.add_theme_color_override("icon_normal_color", UI_GOLD)
	btn.add_theme_color_override("icon_hover_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("icon_pressed_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("icon_focus_color", UI_GOLD_BRIGHT)


static func apply_stepper_button(btn: Button) -> void:
	"""A one-character stepper ("+", "−") at its words' own height (Session UI,
	November 11, 2026 — the command window's scale controls): no box, no
	vertical padding, gold that brightens under the pointer. The character
	stays TEXT: a 256-px glyph drawn under ~16 px aliases away to nothing
	(the texture has no mipmaps), which is EA-E1's finding met again."""
	if btn == null:
		return
	var bare := StyleBoxEmpty.new()
	bare.content_margin_left = 7.0
	bare.content_margin_right = 7.0
	for state in ["normal", "hover", "pressed", "focus", "disabled"]:
		btn.add_theme_stylebox_override(state, bare)
	btn.add_theme_color_override("font_color", UI_GOLD)
	btn.add_theme_color_override("font_hover_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("font_pressed_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("font_focus_color", UI_GOLD_BRIGHT)
	btn.custom_minimum_size = Vector2.ZERO


# EA-E1 (SF-RR5, October 21, 2026): a glyph's own drawn width. `expand_icon`
# sized the glyph from what the button's words LEFT of its content box — none
# in a button sized to its words, none in an empty one — so the compact top
# bar's six buttons drew blank boxes. A fixed `icon_max_width` scales the
# 256-px source and counts in the button's minimum (the mission row's idiom,
# UXR3-1), so the glyph always has its room.
const NAV_ICON_PX := 18


static func apply_button_icon(btn, icon_path: String) -> void:
	"""A tinted glyph NAV_ICON_PX wide that counts in the button's minimum
	size: a leading glyph beside words, or the whole face of a button without
	them (the compact top bar)."""
	if btn == null:
		return
	var tex = load(icon_path)
	if tex == null:
		return
	btn.icon = tex
	btn.expand_icon = false
	btn.add_theme_constant_override("icon_max_width", NAV_ICON_PX)
	btn.add_theme_color_override("icon_normal_color", UI_GOLD)
	btn.add_theme_color_override("icon_hover_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("icon_pressed_color", UI_GOLD_BRIGHT)
	btn.add_theme_color_override("icon_focus_color", UI_GOLD_BRIGHT)


# === UI-6 Heraldry Helpers ===
# 16 period national flag SVGs (PD, assets/ui/heraldry/<Nation>.svg) — wired
# into the diplomatic ledger, wizard, and war surfaces. Flags are colored art:
# NEVER tint them gold (that is the silhouette-icon pattern above). Lookups
# are cached so bbcode re-renders do not re-probe ResourceLoader.
const FLAG_DIR := "res://assets/ui/heraldry/"
static var _flag_path_cache := {}

static func nation_flag_path(nation: String) -> String:
	"""Path to a nation's flag SVG, or '' when no flag asset exists."""
	if _flag_path_cache.has(nation):
		return _flag_path_cache[nation]
	# NA-6: a formed nation flies its NEW colours. The cache is keyed by
	# the incoming tag, and set_formation_overrides() clears it, so the
	# swap takes effect on the response that carries the override.
	var asset := nation
	if formation_flag_overrides.has(nation):
		asset = str(formation_flag_overrides[nation])
	var path := FLAG_DIR + asset + ".svg"
	if not ResourceLoader.exists(path):
		path = ""
	_flag_path_cache[nation] = path
	return path


static var _flag_aspect_cache := {}

static func bb_flag(nation: String, height: int = 14) -> String:
	"""Inline BBCode flag thumbnail (with trailing space), or '' if none.
	Width derives from the texture's REAL aspect ratio — a hardcoded 3:2 box
	squashed the 2:1 Union Jack 25% and stretched the 1:1 Papal banner 50%
	([img] with both dims hard-stretches; only width-alone preserves aspect)."""
	var path := nation_flag_path(nation)
	if path == "":
		return ""
	var aspect: float = 1.5
	if _flag_aspect_cache.has(path):
		aspect = _flag_aspect_cache[path]
	else:
		var tex = load(path)
		if tex != null and tex.get_height() > 0:
			aspect = float(tex.get_width()) / float(tex.get_height())
		_flag_aspect_cache[path] = aspect
	# Session UI-4: a flag stands inline with the words, so it grows with them
	# (the Text size factor — 14 → 16 at the shipped 115 %).
	var h := text_px(height)
	var width := int(round(h * aspect))
	return "[img width=%d height=%d]%s[/img] " % [width, h, path]


static func apply_flag_icon(btn, nation: String) -> void:
	"""Add a nation flag as a button's leading icon (untinted — flags are
	colored art, unlike the white-silhouette icon sets)."""
	if btn == null:
		return
	var path := nation_flag_path(nation)
	if path == "":
		return
	var tex = load(path)
	if tex == null:
		return
	btn.icon = tex
	btn.expand_icon = true


# === Shared BBCode Widget Helpers (UI-6) ===
# Single source for the inline-icon and button-chip idioms that grew up in
# marshal_management.gd — any RichTextLabel surface builds chips through
# these instead of re-authoring the pattern.

static func bb_icon(path: String, size: int, color: String) -> String:
	"""Inline BBCode icon, tinted (the curated sets ship as white silhouettes
	so the [img color=...] multiply lands the intended hue). Session UI-4: an
	inline icon grows with the words around it (the Text size factor — an
	18-px glyph is 21 at the shipped 115 %); a meter is geometry and keeps
	its size."""
	var px := text_px(size)
	return "[img width=%d height=%d color=#%s]%s[/img]" % [px, px, color, path]


static func bb_button_chip(url_meta: String, label: String, text_hex: String, bg_hex: String, icon_path := "", tip := "") -> String:
	"""A filled bbcode 'button' — a `bgcolor` pill with padding, an optional
	leading icon, and a `url` covering the whole chip. Reads as a button
	inside a RichTextLabel without a real Button node."""
	var inner := ""
	if icon_path != "":
		inner += bb_icon(icon_path, 18, text_hex) + " "
	# UXR3-83 (S15, October 26, 2026): the label's spaces are bound (U+00A0),
	# so a wrapped row breaks BETWEEN chips, never through one — "Fall" /
	# "back" read as two pills. The instruments read the bound space as a
	# space (their get_parsed_text() readers normalise it).
	inner += "[color=#" + text_hex + "]" + CHIP_PAD + label.replace(" ", "\u00A0") + CHIP_PAD + "[/color]"
	# Session UI-3 (November 12, 2026): what the chip does may ride as its
	# hover (`tip`) — the hint INSIDE the link, so `mark_chip_sent` still finds
	# `[/url]` against the cell's close.
	if tip != "":
		inner = bb_hint(inner, tip)
	# Session UI-2 (November 11, 2026): the chip is a one-cell table standing
	# INLINE on its line (baseline-aligned), so it wears a real rim — the
	# readers took the old flat pill, underlined, for a link. The padding is
	# bound spaces INSIDE the link: the whole button is the target.
	return CHIP_OPEN_HEAD + text_hex + CHIP_RIM_ALPHA + " bg=#" + bg_hex + "][url=" + url_meta + "]" \
		+ inner + "[/url]" + CHIP_CLOSE


# ── The in-surface echo (UXR-3 R6, Pre-Deploy S12 part 2) ──────────────────
# A chip on a screen that covers the war room (the Generals, the two ledgers)
# hands its order to main.gd, whose terminal echo lies UNDER the screen: the
# press answered nothing the player could see. The chip itself answers now.
# The handshake: the screen clears `order_taken`, emits its order signal, and
# greys the chip only when main.gd's road took the order (its one in-flight
# latch can refuse a second press) — a chip never says "Sent" for an order
# that was not sent. The screen's refresh after the command's result redraws
# the chip from the new state.
static var order_taken := false
static var _bb_tag_re: RegEx = null
static var _bb_img_re: RegEx = null


static func bb_plain(bbcode: String) -> String:
	"""The words a BBCode fragment shows: images and tags dropped."""
	if _bb_tag_re == null:
		_bb_tag_re = RegEx.create_from_string("\\[[^\\]]*\\]")
		_bb_img_re = RegEx.create_from_string("(?s)\\[img[^\\]]*\\].*?\\[/img\\]")
	return _bb_tag_re.sub(_bb_img_re.sub(bbcode, "", true), "", true).strip_edges()


static func mark_chip_sent(rtl: RichTextLabel, meta: String, words := "") -> bool:
	"""Grey the chip whose link is `meta` to 'Sent: <its words>' (the
	disabled chip, no link), in place, through `text`. A bare link greys to
	the same words in COLOR_INFO. False when the label holds no such link."""
	if rtl == null or meta == "":
		return false
	var src := rtl.text
	var open := "[url=" + meta + "]"
	var at := src.find(open)
	if at < 0:
		return false
	var close := src.find("[/url]", at)
	if close < 0:
		return false
	if words == "":
		words = bb_plain(src.substr(at + open.length(), close - at - open.length())) \
			.replace(" ", " ").strip_edges()
	var start := at
	var end := close + "[/url]".length()
	var sent := "[color=#" + COLOR_INFO + "]Sent: " + words + "[/color]"
	# Session UI-2: a chip is a rimmed one-cell table round its link
	# (bb_button_chip) — the whole cell becomes the disabled chip.
	var cell := src.rfind(CHIP_OPEN_HEAD, at)
	if cell >= 0 and src.substr(cell, at - cell).count("[url=") == 0 \
			and src.substr(end, CHIP_CLOSE.length()) == CHIP_CLOSE:
		rtl.text = src.substr(0, cell) + bb_chip_disabled("Sent: " + words) \
			+ src.substr(end + CHIP_CLOSE.length())
		return true
	# A chip is `[bgcolor=#…]  [url=…]…[/url]  [/bgcolor]` (bb_button_chip):
	# the whole pill becomes the disabled pill.
	var pill := src.rfind("[bgcolor=", at)
	if pill >= 0:
		var head := src.substr(pill, at - pill)
		var pill_end := src.find("[/bgcolor]", end)
		if head.find("]") == head.length() - 3 and head.ends_with("]  ") \
				and pill_end >= 0 and src.substr(end, pill_end - end).strip_edges() == "":
			start = pill
			end = pill_end + "[/bgcolor]".length()
			sent = bb_chip_disabled("Sent: " + words)
	rtl.text = src.substr(0, start) + sent + src.substr(end)
	return true


static func fall_clock_rows(warning: Dictionary) -> Array:
	"""UXR3-F8 (Pre-Deploy S12 part 2): the Fall's clock lines to print under
	a defeat warning — ONE road for the terminal banner (main.gd) and the
	dispatch. An arm whose clock the warning's own prose already states (its
	title in the message: the long form with the exits) is not printed a
	second time. Each row is [line, tint]: the backend's `severity` picks the
	tint (warning amber, critical crimson, paused grey)."""
	var rows: Array = []
	var fall = warning.get("fall", null)
	if not (fall is Dictionary) or not (fall.get("arms", []) is Array):
		return rows
	var message := str(warning.get("message", ""))
	for arm in fall.get("arms", []):
		if not (arm is Dictionary):
			continue
		var line := str(arm.get("clock_line", ""))
		if line == "":
			continue
		var title: String = line.split(" — ")[0].strip_edges()
		if title != "" and message.contains(title):
			continue
		var severity := str(arm.get("severity", "warning"))
		var tint: String = COLOR_BATTLE
		if severity == "critical":
			tint = COLOR_ERROR
		elif severity == "paused":
			tint = COLOR_INFO
		rows.append([line, tint])
	return rows


static func bb_bar_img(filled: int, hex_color: String, width: int = 110, height: int = 14) -> String:
	"""UXR3-F6 (Pre-Deploy S12 part 2): the game's one inline bar — the
	Generals' 0..10 bar image, tinted (no '#') — for every ledger bar that
	was drawn with hatched glyphs."""
	var v := clampi(filled, 0, 10)
	# Session UI-2: an exact meter with its track showing (bb_meter) — the
	# stepped images drew no track, so a short bar read as a gap.
	return bb_meter(float(v), 10.0, width, mini(height, 10), hex_color)


static func bb_chip_disabled(label: String, icon_path := "", tip := "") -> String:
	"""The honest-availability partner of bb_button_chip: the same pill shape
	with NO url and dimmed ink, so a gated action reads as present-but-locked
	instead of missing. Pair it with a short stated reason after the chip \u2014
	or, Session UI-3, with explanations folded, carry the reason as the
	chip's hover (`tip`)."""
	# Session UI-4 (November 12, 2026): the blind readers could not tell a
	# locked chip from a live one (two rimmed boxes, grey-blue and grey). A
	# locked action keeps its words and its place but loses the look of a
	# button: no rim, no ground (the cell stays, transparent, so a row never
	# jumps), a lock before its name. The reason is its hover, or the stated
	# line after it on the page.
	var inner := bb_icon(LOCK_GLYPH, 16, CHIP_DIM_INK) + "\u00A0"
	if icon_path != "":
		inner += bb_icon(icon_path, 18, CHIP_DIM_INK) + " "
	# UXR3-83: the dimmed pill holds together the same way as the lit one.
	inner += "[color=#" + CHIP_DIM_INK + "]" + label.replace(" ", "\u00A0") + CHIP_PAD + "[/color]"
	if tip != "":
		inner = bb_hint(inner, tip)
	return CHIP_OPEN_HEAD + CHIP_DIM_RIM + " bg=#" + CHIP_DIM_BG + "]" + inner + CHIP_CLOSE


# === The imperial desk (Session UI-2, November 11, 2026) ===================
# The kit the books, the war room and the ceremonies share: the stat glyphs
# (one per category, assets/ui/icons/glyphs/ \u2014 game-icons.net, CC BY 3.0,
# imported with mipmaps so they render at 16\u201328 px), exact meters, state
# badges, section headings, and the open motion. Rules in
# docs/SYSTEMS_REFERENCE.md \u00A7213.
const GLYPH_DIR := "res://assets/ui/icons/glyphs/"
# A 4 x 4 white swatch: tinted by [img color=], it draws a meter's segments.
const SWATCH := "res://assets/ui/bars/swatch.png"
const CHIP_PAD := "\u00A0\u00A0"
const CHIP_OPEN_HEAD := "[table=1,baseline][cell border=#"
const CHIP_CLOSE := "[/cell][/table]"
# Session UI-4: a live chip's rim at full strength (it was b0) — the lit
# button beside a locked one, which has no rim at all.
const CHIP_RIM_ALPHA := "ff"
# Session UI-4: a locked chip has no ground and no rim (transparent, so the
# cell keeps its padding and a row never jumps). The contrast census exempts
# that pair — an inactive control (WCAG; tools/uxr2b_contrast_report.py).
const CHIP_DIM_BG := "00000000"
const CHIP_DIM_RIM := "00000000"
const CHIP_DIM_INK := "6f7480"
# Row BA (BA-5): an exit's card rim — dim: the words that cost points are the loudest things on the table.
const CHIP_EXIT_RIM := "7d7461"
# Phosphor's lock-simple (MIT, shipped beside info.svg): a locked action.
const LOCK_GLYPH := "res://assets/ui/icons/phosphor/lock-simple.svg"
const METER_TRACK := "232838"
const EAGLE := "res://assets/ui/ornaments/eagle_empire.svg"
# The title face as a resource whose path has no brackets (a BBCode
# `[font=…]` ends at the first "]" — the Cinzel file's own name has two).
const TITLE_FONT := "res://ui/title_face.tres"
# A book's or a panel's section heading: the title face in gilt.
const HEAD_OPEN := "[font=" + TITLE_FONT + "][color=#" + COLOR_GOLD + "]"
const HEAD_CLOSE := "[/color][/font]"
const MOTION_SECONDS := 0.16
# Row PW: how many frames a surface stays unseen when it opens — its fit to its
# own words runs two frames after a deferred call (`motion_open`).
const MOTION_HOLD_FRAMES := 4


static func glyph(name: String) -> String:
	"""The stat glyph's path (`gold`, `dp`, `authority`, `threat`, `foot` \u2026)."""
	return GLYPH_DIR + name + ".svg"


static func bb_glyph(name: String, size: int = 18, hex: String = COLOR_GOLD) -> String:
	"""An inline stat glyph, tinted. 16 px is the floor that renders."""
	return bb_icon(glyph(name), maxi(size, 16), hex)


static func bb_meter(value: float, maximum: float, width: int = 110, height: int = 8,
		fill_hex: String = COLOR_GOLD, track_hex: String = METER_TRACK) -> String:
	"""An exact meter: the fill and the track as two tinted swatches (a full
	or an empty meter is one). Two images read as two spaces in the parsed
	text \u2014 the words around a meter never touch it."""
	var f := clampf(value / maxf(maximum, 0.001), 0.0, 1.0)
	var fw := int(round(float(width) * f))
	var tw := width - fw
	var out := ""
	if fw > 0:
		out += "[img width=%d height=%d color=#%s]%s[/img]" % [fw, height, fill_hex, SWATCH]
	if tw > 0:
		out += "[img width=%d height=%d color=#%s]%s[/img]" % [tw, height, track_hex, SWATCH]
	return out


static func bb_badge(text: String, tone_hex: String, ink_hex: String = "f4ead2") -> String:
	"""A state badge \u2014 WAR, ALLIANCE, VASSAL \u2014 a small rimmed cell in its
	tone, inline on the line (the chip's geometry without a link)."""
	# no rim: a badge is a state, never a button
	return "[table=1,baseline][cell bg=#" + tone_hex + "66][color=#" + ink_hex + "]\u00A0" \
		+ text.replace(" ", "\u00A0") + "\u00A0[/color]" + CHIP_CLOSE


# Session UI-2: under this logical height (Interface Scale 2.0 on a 900-px
# screen: 800 x 450) the client folds — the command window's header to one
# band (main.gd), the popups' arms rows and figure strips step aside, the
# School of War card drops its spacing — so every answer, term and door
# stays above the fold, as the frames' pins require.
const COMPACT_BELOW := 600.0


static func compact_view() -> bool:
	"""True when the window's logical height is under COMPACT_BELOW."""
	var tree := Engine.get_main_loop() as SceneTree
	if tree == null or tree.root == null:
		return false
	return tree.root.get_visible_rect().size.y < COMPACT_BELOW


static func bb_tag(text: String, tone_hex: String, ink_hex: String = "f4ead2") -> String:
	"""A badge for INSIDE a table cell: a nested one-cell table is squeezed
	to its narrowest there (one letter a line — measured on the frames), so
	a cell's state wears its tint as an inline run ([bgcolor], the old pill's
	form, which the contrast census reads against its own ground)."""
	return "[bgcolor=#" + tone_hex + "66][color=#" + ink_hex + "]\u00A0" \
		+ text.replace(" ", "\u00A0") + "\u00A0[/color][/bgcolor]"


static func bb_section(title: String, glyph_name: String = "") -> String:
	"""A book's section heading in the title face (it replaces the old
	`\u2550\u2550\u2550 X \u2550\u2550\u2550` rules); the title's words are unchanged."""
	var lead := (bb_glyph(glyph_name, 18, COLOR_GOLD) + " ") if glyph_name != "" else ""
	return lead + HEAD_OPEN + title + HEAD_CLOSE + "\n"


static func motion_open(node: Node) -> void:
	"""A surface opens with a 160 ms fade (the readers judge motion too).
	Nothing waits on it \u2014 the node is visible at once, so no test, record or
	instrument reads a different state; Settings \u2192 Reduce motion turns it off
	(the capture harness shoots with it off)."""
	if node == null or not is_instance_valid(node) or UiSettings.get_reduce_motion():
		return
	var targets: Array = []
	if node is CanvasLayer:
		for child in node.get_children():
			if child is Control and (child as Control).visible:
				targets.append(child)
	elif node is CanvasItem:
		targets.append(node)
	for t in targets:
		var item := t as CanvasItem
		item.modulate.a = 0.0
		# Row PW (November 18, 2026 — the first playtest: "some screens bobble
		# up and down"): a window is laid out when it opens and FITTED to its
		# words two frames later (`fit_reading_window`, `shrink_centered_
		# panel_to_content` — a text's height is not known sooner). The fade's
		# ease-out had it half visible by then: measured on the real client,
		# the turn's report stood 680 px tall and snapped to 417 under the
		# player's eye, every End Turn. The surface is now held unseen for
		# MOTION_HOLD_FRAMES — FRAMES, not a time: the fit waits on frames, and
		# a slow one (a save just loaded) outran an 80 ms hold — and fades in
		# at the size it keeps.
		_fade_in_after_the_fit(item)


static func _fade_in_after_the_fit(item: CanvasItem) -> void:
	for _i in range(MOTION_HOLD_FRAMES):
		if not is_instance_valid(item) or not item.is_inside_tree():
			return
		await item.get_tree().process_frame
	if not is_instance_valid(item) or not item.is_inside_tree():
		return
	var tw := item.create_tween()
	tw.tween_property(item, "modulate:a", 1.0, MOTION_SECONDS) \
		.set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)


static func watch_motion(node: Node) -> void:
	"""Fade a surface in every time it becomes visible (the dialog and screen
	registries call this once per surface)."""
	if node == null or node.has_meta("motion_watched"):
		return
	node.set_meta("motion_watched", true)
	if node.has_signal("visibility_changed"):
		node.visibility_changed.connect(func():
			if is_instance_valid(node) and node.get("visible"):
				motion_open(node))


# === High contrast (UXR-D2, Pre-Deploy S9b) ===
# Settings → INTERFACE → High contrast. "Dim" is a CLASS, not one token: the
# BBCode greys (COLOR_DIM / DIMMED / GREY / INFO), UI_TEXT_DIM, and the grey
# font colours authored as literals in scenes and scripts. On: every member
# rises at least one step of DIM_LADDER, and none stays under the step that
# reads 4.5 : 1. Two roads carry it: the BBCode tokens are static (re-toned
# here, so every text built after reads them), and every Control's grey
# font-colour override is raised through ONE chokepoint (`contrast_node`) —
# as each node enters the tree (main / main_menu hook `node_added`) and over
# the whole tree when the toggle flips. Text a screen already wrote in BBCode
# takes the new colour when that screen next draws.
static var _hc_on := false


static func is_dim(c: Color) -> bool:
	"""A grey (low chroma) in the dim band: from the ladder's faintest step
	to UI_TEXT_DIM. Brighter text and coloured text are not dim."""
	var chroma := maxf(c.r, maxf(c.g, c.b)) - minf(c.r, minf(c.g, c.b))
	var l := c.get_luminance()
	return chroma <= 0.12 and l >= 0.15 and l <= UI_TEXT_DIM.get_luminance() + 0.02


static func raise_dim(c: Color) -> Color:
	"""A dim colour one ladder step up (never under DIM_FLOOR_INDEX), its
	alpha kept; anything else unchanged."""
	if not is_dim(c):
		return c
	var l := c.get_luminance()
	for i in range(DIM_LADDER.size()):
		var t: Color = DIM_LADDER[i]
		if i >= DIM_FLOOR_INDEX and t.get_luminance() > l + 0.02:
			return Color(t.r, t.g, t.b, c.a)
	return c


static func toned(c: Color) -> Color:
	"""A colour as High contrast would draw it (unchanged when off) — for
	code that re-sets a grey at run time (the top bar's idle buttons)."""
	return raise_dim(c) if _hc_on else c


static func toned_hex(hex: String) -> String:
	"""A BBCode grey as High contrast would draw it (the same hex when off) —
	for a literal grey written straight into a string."""
	return raise_dim(Color(hex)).to_html(false) if _hc_on else hex


# === Session UI-5 (November 12, 2026): colour vision ===
# "Red-green safe" turns the semantic greens to a blue and the reds to an
# orange at the SINKS — the BBCode tokens below, and `cv` / `cv_hex` where a
# surface draws a red or green of its own (the war score's bars, trust,
# stability, the top bar's deltas). Lightness is kept (a re-toned colour is
# never darker than the one it replaces, so the contrast floor still holds).
static var _cv_on := false


static func apply_colour_vision() -> void:
	_cv_on = UiSettings.get_colour_vision() == "red_green"
	COLOR_SUCCESS = cv_hex("8fbc8f")
	COLOR_ERROR = cv_hex("d06e6e")
	COLOR_CONQUEST = cv_hex("90d890")


static func colour_vision_on() -> bool:
	return _cv_on


static func cv(c: Color) -> Color:
	"""A semantic red or green as the player's colour vision reads it."""
	if not _cv_on or c.s < 0.15:
		return c
	var hue := c.h * 360.0
	var out := c
	if hue >= 70.0 and hue <= 170.0:
		out = Color.from_hsv(205.0 / 360.0, clampf(c.s * 1.1, 0.0, 1.0), c.v, c.a)
	elif hue <= 20.0 or hue >= 335.0:
		out = Color.from_hsv(28.0 / 360.0, clampf(c.s * 1.1, 0.0, 1.0), clampf(c.v * 1.04, 0.0, 1.0), c.a)
	else:
		return c
	# Never darker than the colour it replaces (the 4.5 : 1 floor holds).
	var want := c.get_luminance()
	var steps := 0
	while out.get_luminance() + 0.002 < want and steps < 24:
		out = Color.from_hsv(out.h, maxf(0.0, out.s - 0.02), minf(1.0, out.v + 0.03), out.a)
		steps += 1
	return out


static func cv_hex(hex: String) -> String:
	return cv(Color(hex)).to_html(false) if _cv_on else hex


static func apply_contrast(tree: SceneTree = null) -> void:
	"""Re-tone the BBCode tokens from the stored setting; with a tree, hook
	(or unhook) `node_added` and re-tone every node already in it."""
	apply_colour_vision()
	_hc_on = UiSettings.get_high_contrast()
	COLOR_DIM = toned_hex("666670")
	COLOR_DIMMED = toned_hex("808080")
	COLOR_GREY = toned_hex("808080")
	COLOR_INFO = toned_hex("a0a0a8")
	if tree == null:
		return
	var hook := Callable(Utils, "_on_node_added_contrast")
	if _hc_on and not tree.node_added.is_connected(hook):
		tree.node_added.connect(hook)
	elif not _hc_on and tree.node_added.is_connected(hook):
		tree.node_added.disconnect(hook)
	apply_contrast_to(tree.root)


static func _on_node_added_contrast(node: Node) -> void:
	# Deferred: a node's builder often sets its colour right after add_child.
	Callable(Utils, "contrast_node").call_deferred(node)


static func apply_contrast_to(root: Node) -> void:
	if root == null:
		return
	contrast_node(root)
	for child in root.get_children():
		apply_contrast_to(child)


static func contrast_node(node) -> void:
	"""THE chokepoint: a Control's grey font-colour override raised (the
	original kept in meta, so turning High contrast off restores it)."""
	if not (node is Control) or not is_instance_valid(node):
		return
	var c := node as Control
	for key in ["font_color", "default_color"]:
		var meta: String = "hc_" + key
		if _hc_on:
			if c.has_theme_color_override(key) and not c.has_meta(meta):
				var orig: Color = c.get_theme_color(key)
				var up := raise_dim(orig)
				if up != orig:
					c.set_meta(meta, orig)
					c.add_theme_color_override(key, up)
		elif c.has_meta(meta):
			c.add_theme_color_override(key, c.get_meta(meta))
			c.remove_meta(meta)


# === Display settings (UXR-1b, October 9, 2026) ===

static func apply_window_settings(window: Window) -> void:
	"""Apply the stored window mode and size (Settings → DISPLAY) to the OS
	window. The project boots maximized (project.godot), so the default mode
	changes nothing; the other three are set here, at the menu's boot and on
	every change. NEVER under a capture / driven harness — it parked the
	window where it must stay (`UiSettings.harness_active`)."""
	if window == null or UiSettings.harness_active():
		return
	var mode := UiSettings.get_window_mode()
	var screen := window.current_screen
	var screen_size := DisplayServer.screen_get_size(screen)
	var screen_pos := DisplayServer.screen_get_position(screen)
	match mode:
		"fullscreen":
			window.borderless = false
			window.mode = Window.MODE_FULLSCREEN
		"borderless":
			# The usual "borderless full-screen window": windowed, no frame,
			# the screen's own size at its origin.
			window.mode = Window.MODE_WINDOWED
			window.borderless = true
			window.size = screen_size
			window.position = screen_pos
		"windowed":
			window.mode = Window.MODE_WINDOWED
			window.borderless = false
			var want := window_size_for(UiSettings.get_window_size(), screen_size)
			window.size = want
			window.position = screen_pos + (screen_size - want) / 2
		_:
			window.borderless = false
			window.mode = Window.MODE_MAXIMIZED


static func window_size_for(choice: String, screen_size: Vector2i) -> Vector2i:
	"""A Settings size choice → pixels, never larger than the screen."""
	var want := screen_size
	var parts := choice.split("x")
	if parts.size() == 2 and parts[0].is_valid_int() and parts[1].is_valid_int():
		want = Vector2i(int(parts[0]), int(parts[1]))
	return Vector2i(mini(want.x, screen_size.x), mini(want.y, screen_size.y))


static func window_size_choices(screen_size: Vector2i) -> Array:
	"""The size choices that fit this screen (native always)."""
	var out := []
	for choice in UiSettings.WINDOW_SIZES:
		var parts = choice.split("x")
		if parts.size() != 2:
			out.append(choice)
		elif int(parts[0]) <= screen_size.x and int(parts[1]) <= screen_size.y:
			out.append(choice)
	return out


const _PLAIN_BODY_REGULAR := "res://assets/fonts/SourceSans3[wght].ttf"
const _PLAIN_BODY_ITALIC := "res://assets/fonts/SourceSans3-Italic[wght].ttf"
static var _garamond_faces: Dictionary = {}
# S14E-X202: true once the plain face has written the theme's `normal_font` —
# the only time the July face has anything to clear. The garamond branch
# cleared it on EVERY call, boot included, and the engine printed "Cannot clear
# the font 'normal_font' because it does not exist" twice per run.
static var _plain_wrote_normal_font := false


static func apply_body_font() -> void:
	"""Settings → INTERFACE → Body text: swap the project theme's body faces
	(the default font and the RichTextLabel's four) for Source Sans 3 — or
	back to the July design. Headings keep Cinzel; the menu's own faces and
	the map's labels are untouched. The theme resource is live: every control
	re-renders on its `changed` signal."""
	var theme: Theme = ThemeDB.get_project_theme()
	if theme == null:
		return
	if _garamond_faces.is_empty():
		_garamond_faces = {
			"default": theme.default_font,
			"bold": theme.get_font("bold_font", "RichTextLabel"),
			"italics": theme.get_font("italics_font", "RichTextLabel"),
			"bold_italics": theme.get_font("bold_italics_font", "RichTextLabel"),
		}
	if UiSettings.get_body_font() == "plain":
		var regular: Font = load(_PLAIN_BODY_REGULAR)
		var italic: Font = load(_PLAIN_BODY_ITALIC)
		if regular == null:
			return
		var bold := FontVariation.new()
		bold.base_font = regular
		bold.variation_opentype = {"wght": 700}
		var bold_italic := FontVariation.new()
		bold_italic.base_font = italic if italic != null else regular
		bold_italic.variation_opentype = {"wght": 700}
		theme.default_font = regular
		theme.set_font("normal_font", "RichTextLabel", regular)
		_plain_wrote_normal_font = true
		theme.set_font("bold_font", "RichTextLabel", bold)
		theme.set_font("italics_font", "RichTextLabel", italic if italic != null else regular)
		theme.set_font("bold_italics_font", "RichTextLabel", bold_italic)
	else:
		theme.default_font = _garamond_faces["default"]
		if _plain_wrote_normal_font and theme.has_font("normal_font", "RichTextLabel"):
			theme.clear_font("normal_font", "RichTextLabel")
		_plain_wrote_normal_font = false
		theme.set_font("bold_font", "RichTextLabel", _garamond_faces["bold"])
		theme.set_font("italics_font", "RichTextLabel", _garamond_faces["italics"])
		theme.set_font("bold_italics_font", "RichTextLabel", _garamond_faces["bold_italics"])


# S14E-X207: the engine's last plain ERROR line, "2 resources still in use at
# exit" - the faces captured above are the theme's own path-loaded fonts, and
# this static dictionary kept them alive past the resource cache's teardown.
# Called ONCE, at the true exit, by AudioManager's `_exit_tree` (the one node
# that lives from the first scene to the last) - never on a scene change, which
# would make the next apply_body_font capture the PLAIN faces as the July ones.
static func release_static_caches() -> void:
	_garamond_faces.clear()


# UXR-D1 (Pre-Deploy S9b): the theme's authored type sizes, captured once —
# "type|item" → [type, item, size] — and the factor last written over them.
static var _text_size_bases: Dictionary = {}
static var _text_size_default_base := 0
static var _text_size_applied := 1.0


# UXR-3 fixes (Pre-Deploy S12): the title screen's and the tableau's display
# type are named theme steps now (they were the RAW_RATCHET's exemptions), and
# Text size leaves them at their authored sizes, as it left the raw overrides:
# both are fixed-geometry art (a 96-px title, the engraved tableau).
const TEXT_SIZE_FIXED_STEPS := [
	"TitleScreen", "TitleScreenOverline", "TitleScreenLead", "TitleScreenHeader",
	"TitleScreenButton", "TitleScreenButtonProminent",
	"TableauClash", "TableauOdometer", "TableauBanner", "TableauPlate",
]


static func apply_text_size(preview := -1.0) -> void:
	"""Settings → INTERFACE → Text size: every named type size in the project
	theme — the default 16, the Label / Button / RichTextLabel / LineEdit
	sizes, and the ladder's steps (Caption 14 … DisplayTitleLarge 30) — times
	the stored factor (or `preview`, a slider step not yet persisted), from
	the AUTHORED sizes captured on the first call (so repeated changes never
	compound). One `merge_with` writes them all, so the controls re-theme
	once. No panel rect, no Interface Scale and no raw override moves: the
	eighteen named raw overrides (the map's furniture, the title screen's and
	the tableau's display type) keep their sizes. At the factor already
	applied it does nothing. Session UI-4: the game ships at 115 %
	(UiSettings.DEFAULT_TEXT_SIZE), so boot applies it once; 100 % is then
	the no-op it always was."""
	var factor := UiSettings.get_text_size() if preview < 0.0 else clampf(
			preview, UiSettings.MIN_TEXT_SIZE, UiSettings.MAX_TEXT_SIZE)
	if is_equal_approx(factor, _text_size_applied):
		return
	var theme: Theme = ThemeDB.get_project_theme()
	if theme == null:
		return
	if _text_size_bases.is_empty():
		_text_size_default_base = theme.default_font_size
		for theme_type in theme.get_font_size_type_list():
			if String(theme_type) in TEXT_SIZE_FIXED_STEPS:
				continue
			for item in theme.get_font_size_list(theme_type):
				_text_size_bases["%s|%s" % [theme_type, item]] = [
					theme_type, item, theme.get_font_size(item, theme_type)]
	var scaled := Theme.new()
	if _text_size_default_base > 0:
		scaled.default_font_size = text_px(_text_size_default_base, factor)
	for key in _text_size_bases:
		var row: Array = _text_size_bases[key]
		scaled.set_font_size(row[1], row[0], text_px(int(row[2]), factor))
	theme.merge_with(scaled)
	_text_size_applied = factor


static func text_size_factor() -> float:
	"""The Text size factor the theme carries now (1.0 at the shipped theme)."""
	return _text_size_applied


# Row BA (BA-5, November 17, 2026 — the user's "make best call" on the house rule): ONE named step in
# rich text. A day's two-line card draws its second line a ladder step smaller inside the same cell,
# and a cell holds one step of its label's own; this is the one sanctioned way. The size is the
# theme's NAMED step, read live (Text size has already scaled it), never a number of the caller's —
# so a step's size stays a visible decision. The BBCode-size ratchet counts this helper and nothing
# else (`tests/test_uxr2_override_diet.py`).
const RICH_STEPS := [&"Caption"]


static func bb_step(text: String, step: StringName) -> String:
	"""`text` at the ladder step `step` (one of RICH_STEPS) inside rich text."""
	var theme: Theme = ThemeDB.get_project_theme()
	if not (step in RICH_STEPS) or theme == null or not theme.has_font_size(&"font_size", step):
		return text
	return "[font_size=%d]%s[/font_size]" % [theme.get_font_size(&"font_size", step), text]


static func text_px(authored: int, factor := -1.0) -> int:
	"""An authored theme size at the Text size factor (the factor the theme
	carries now when none is given): the one rounding rule every scaled size
	shares."""
	var f := _text_size_applied if factor < 0.0 else factor
	return int(round(float(authored) * f))


# === Honest availability (UXR-3 fixes, Pre-Deploy S12) ===

const ACTIVE_TAB_TIP := "You are reading this book"


static func mark_active_tab(tab: Button, active: bool, active_style: StyleBox) -> void:
	"""UXR3-37 / UXR3-43 (Pre-Deploy S12): a control that cannot act is
	disabled, with its reason. The open book's tab is selected AND disabled —
	pressing it answered nothing — with "You are reading this book" as its
	tooltip; it keeps the selected look (the active fill, its own text
	colour), never the greyed disabled one, and the arrow cursor."""
	if tab == null:
		return
	if not tab.has_meta("_tab_tip"):
		tab.set_meta("_tab_tip", tab.tooltip_text)
		tab.set_meta("_tab_cursor", tab.mouse_default_cursor_shape)
	tab.disabled = active
	if active:
		tab.add_theme_stylebox_override("disabled", active_style)
		tab.add_theme_color_override("font_disabled_color", tab.get_theme_color("font_color"))
		tab.tooltip_text = ACTIVE_TAB_TIP
		tab.mouse_default_cursor_shape = Control.CURSOR_ARROW
	else:
		tab.tooltip_text = str(tab.get_meta("_tab_tip"))
		tab.mouse_default_cursor_shape = int(tab.get_meta("_tab_cursor"))


static func set_available(button: BaseButton, available: bool, tip_on: String, tip_off: String) -> void:
	"""UXR-3 fixes (S12): a control that cannot act in the current state is
	DISABLED, its reason the tooltip; when it can, it carries its own tip.
	Writes only on change, so a caller may run it every frame the state moves."""
	if button == null:
		return
	if button.disabled == available:
		button.disabled = not available
	var tip := tip_on if available else tip_off
	if button.tooltip_text != tip:
		button.tooltip_text = tip


# === Layout Helpers ===

static func shrink_centered_panel_to_content(panel: Control) -> void:
	"""SF7-X27's fit as one helper (Pre-Deploy S12, UXR3-X2): after the
	clamp, a centre-anchored popup shrinks to the height its content needs —
	never past the clamp (it only ever SHRINKS) — and stays centred. The
	objection and capture dialogs were authored as fixed rects, so a two-line
	question sat over a band of empty panel below its buttons.

	A coroutine: it waits two frames for the containers to sort (the frame
	the text is set, a wrapping label has no width yet and its minimum is
	thousands of px tall — the interrupt popup measured this). Call it after
	`clamp_centered_panel`, without awaiting."""
	if panel == null:
		return
	await panel.get_tree().process_frame
	await panel.get_tree().process_frame
	if not is_instance_valid(panel) or not panel.visible:
		return
	var have: float = panel.offset_bottom - panel.offset_top
	var need: float = panel.get_combined_minimum_size().y
	if need > 0.0 and need < have:
		# AU-15 (BUG_FIXES.md §AU): content taller than the centred band keeps
		# SF-RR5's place BELOW the bar (the clamp's band) — re-centring it ran
		# its top under the top bar (the objection dialog's five answers at
		# Interface Scale 2.0: 389 px centred at y 30.5, the bar's 44 over it)
		var view: Vector2 = panel.get_viewport().get_visible_rect().size
		if need > view.y - 88.0 - 2.0 * top_bar_growth():
			panel.offset_top = TOP_BAR_HEIGHT + HUD_MARGIN + top_bar_growth() - view.y / 2.0
			panel.offset_bottom = panel.offset_top + need
		else:
			panel.offset_top = -need / 2.0
			panel.offset_bottom = need / 2.0


# ── UXR3-F3 (Pre-Deploy S12 part 2): whole lines at a scroll's edges ─────
# A scroll at rest showed a line cut in half under its top or bottom edge
# (the dispatch, the end card, the wizard, the settlement table, the Congress
# table, the Generals, the war detail, the log's folds). `keep_whole_lines`
# makes a reading scroll come to rest on whole lines: a self-scrolling
# RichTextLabel's own lines, or — for a ScrollContainer — every line of every
# RichTextLabel inside it and every other control in it as one whole box.
# At rest the top snaps onto a line's start, the way the scroll was moving
# (a wheel step smaller than a line still advances; a scroll at its end steps
# back), and the bottom is padded by the part of a line that would show cut:
# inside a self-scrolling label as its own bottom margin (it draws no line
# that starts there); around a ScrollContainer as a spacer beside it in its
# box (a container's panel margin does not clip its child: the container
# clips at its own rect, so the scroll itself must end on the line). A box
# taller than WHOLE_LINE_MAX_BOX is never padded away (a tall card is cut,
# not hidden). The war-room log keeps its own snap (main.gd), which follows
# the newest line.
const WHOLE_LINE_EDGE := 2.0
const WHOLE_LINE_MAX_BOX := 120.0
# RR5-X4 (SF-RR5, October 21, 2026): and never more than a quarter of the
# window. At Interface Scale 2.0 the Generals' window was 278 px and the
# Emperor's 104-px portrait counted as a "line": the pad hid it behind an
# 82-px dead band. The wizard's chip list did the same at 1.0, and its spacer
# took the height from the assessment beside it, whose own snap then hid
# Talleyrand's counsel. A dead band the snap opens is bounded the same way.
const WHOLE_LINE_MAX_SHARE := 0.25
# A row of text or a one-line chip (a 46-px button with the box's edges) is
# always a "line" whatever the window: the bound above is for the TALL boxes
# — a portrait, a two-line chip — not for the lines it protects.
const WHOLE_LINE_TEXT_ROW := 52.0
# Session UI-4: a RichTextLabel "line" taller than this many text rows is a
# block (a table, a portrait row) — cut at the edge, never padded away.
const WHOLE_LINE_BLOCK_ROWS := 2.2
# bb_table's cell padding, top + bottom (padding=6,3,6,3): a table row's height
# is one text row, this, and the theme's table_v_separation.
const TABLE_ROW_PAD := 6.0
# a block's height must divide into whole rows within this share of a row for
# the rest to read it as a table of one-line rows (_table_row_step)
const WHOLE_LINE_ROW_FIT := 0.12


static func _whole_line_max_box(view_h: float) -> float:
	return minf(WHOLE_LINE_MAX_BOX,
			maxf(WHOLE_LINE_TEXT_ROW, maxf(view_h, 0.0) * WHOLE_LINE_MAX_SHARE))


static func keep_whole_lines(node: Control) -> void:
	"""A self-scrolling RichTextLabel, a ScrollContainer, or a label inside one."""
	if node == null:
		return
	var sc: ScrollContainer = null
	var rtl: RichTextLabel = null
	if node is ScrollContainer:
		sc = node as ScrollContainer
	elif node is RichTextLabel and (node as RichTextLabel).scroll_active:
		rtl = node as RichTextLabel
	else:
		var p: Node = node.get_parent()
		while p != null and not (p is ScrollContainer):
			p = p.get_parent()
		sc = p as ScrollContainer
	if sc == null and rtl == null:
		return
	var host: Control = sc if sc != null else rtl
	if host.has_meta("whole_lines"):
		return
	var box: StyleBox = null
	var base := 0.0
	var spacer: Control = null
	if rtl != null:
		var found: StyleBox = rtl.get_theme_stylebox("normal")
		box = found.duplicate() if found != null else StyleBoxEmpty.new()
		base = box.get_margin(SIDE_BOTTOM)
		box.content_margin_bottom = base
		rtl.add_theme_stylebox_override("normal", box)
	elif sc.get_parent() is BoxContainer and (sc.size_flags_vertical & Control.SIZE_EXPAND) != 0:
		spacer = Control.new()
		spacer.name = "WholeLinePad"
		spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
		sc.add_sibling(spacer)
	var bar: ScrollBar = sc.get_v_scroll_bar() if sc != null else rtl.get_v_scroll_bar()
	host.set_meta("whole_lines", {"box": box, "base": base, "bar": bar, "spacer": spacer, "last_v": -1.0,
			"key": Vector3(-1.0, -1.0, -1.0), "h0": -1.0, "share": 1.0, "share_read": false,
			"floor0": -1.0, "floor_set": -1.0})
	bar.value_changed.connect(func(_v: float): _whole_lines_soon(host))
	host.resized.connect(func(): _whole_lines_soon(host))
	if rtl != null:
		rtl.finished.connect(func(): _whole_lines_soon(host))
	else:
		sc.sort_children.connect(func(): _whole_lines_soon(host))
	_whole_lines_soon(host)


static func _whole_lines_soon(host: Control) -> void:
	# Two frames after the last change (a wrapping label has no lines the
	# frame its text is set), and only once the scroll has come to rest.
	if not is_instance_valid(host) or not host.is_inside_tree():
		return
	var tick: int = int(host.get_meta("whole_lines_tick", 0)) + 1
	host.set_meta("whole_lines_tick", tick)
	await host.get_tree().process_frame
	if not is_instance_valid(host) or not host.is_inside_tree():
		return
	await host.get_tree().process_frame
	if not is_instance_valid(host) or int(host.get_meta("whole_lines_tick", 0)) != tick:
		return
	snap_whole_lines(host)


static func _rtl_lines(r: RichTextLabel, top: float, out: Array) -> void:
	var rbox: StyleBox = r.get_theme_stylebox("normal")
	var t0: float = top + (rbox.get_margin(SIDE_TOP) if rbox else 0.0)
	# Session UI-4 (November 12, 2026): a "line" taller than two text rows is a
	# table (the books' figures, the Balance's designs) or a portrait row. The
	# label cannot say where a table's rows fall, so the rest padded a table
	# away whole (a dead band up to WHOLE_LINE_MAX_BOX — the Balance) or cut a
	# row in half at the scroll's foot (three interim readers: "the bottom row
	# clips mid-line"). A block whose height divides into whole rows of one of
	# the two table shapes — Utils.bb_table's (a text row, its 3 + 3 cell
	# padding and the theme's table separation) or a bare [table]'s (a text row
	# and the separation; the Congress's sitting) — is laid out as those rows,
	# so the rest stops on a row; any other block stays one box, as before (cut
	# where it falls, or padded away whole when it is short).
	var font: Font = r.get_theme_font("normal_font")
	var row_px: float = font.get_height(r.get_theme_font_size("normal_font_size")) if font != null else 24.0
	var sep: float = float(r.get_theme_constant("table_v_separation"))
	var count := r.get_line_count()
	for i in range(count):
		var a: float = t0 + float(r.get_line_offset(i))
		var b: float = t0 + (float(r.get_line_offset(i + 1)) if i + 1 < count else float(r.get_content_height()))
		if b - a > row_px * WHOLE_LINE_BLOCK_ROWS:
			var step := _table_row_step(b - a, row_px, sep)
			if step > 0.0:
				var y := a
				while y + step <= b + 0.5:
					out.append(Vector2(y, y + step))
					y += step
				continue
		out.append(Vector2(a, b))


static func _table_row_step(block_h: float, row_px: float, sep: float) -> float:
	"""The row height a block's rows stand at when it is a table of one-line
	rows — bb_table's padded row or a bare table's — the one the block's height
	divides into whole rows (within an eighth of a row); 0 when neither does
	(rows of differing heights: a wrapped cell, a meter, a portrait)."""
	for step in [row_px + TABLE_ROW_PAD + sep, row_px + sep]:
		if step <= 1.0:
			continue
		var n: float = block_h / step
		if n >= 1.5 and absf(n - roundf(n)) <= WHOLE_LINE_ROW_FIT:
			return step
	return 0.0


static func _whole_line_boxes(sc: ScrollContainer, v: float) -> Array:
	# In the scrolled content's coordinates: every line of every visible
	# RichTextLabel inside the scroll, and every other visible leaf control
	# as one box.
	var out: Array = []
	var origin: float = sc.global_position.y - v
	var stack: Array = sc.get_children()
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if not (n is Control) or not (n as Control).visible or n.name == "WholeLinePad":
			continue
		if n is RichTextLabel:
			_rtl_lines(n as RichTextLabel, (n as Control).global_position.y - origin, out)
			continue
		if n is ScrollContainer:
			# a scroll inside the scroll is one box (its own lines scroll apart)
			var gs: Rect2 = (n as Control).get_global_rect()
			out.append(Vector2(gs.position.y - origin, gs.end.y - origin))
			continue
		if n is Container or (n.get_child_count() > 0 and not (n is BaseButton) and not (n is Label)):
			stack.append_array(n.get_children())
			continue
		var g: Rect2 = (n as Control).get_global_rect()
		if g.size.y > 0.5:
			# a control is whole only with its borders: no edge tolerance
			out.append(Vector2(g.position.y - origin - WHOLE_LINE_EDGE - 1.0,
					g.end.y - origin + WHOLE_LINE_EDGE + 1.0))
	return out


static func snap_whole_lines(host: Control) -> void:
	var rec: Dictionary = host.get_meta("whole_lines", {})
	if rec.is_empty() or not host.is_visible_in_tree():
		return
	var box: StyleBox = rec["box"]
	var base: float = rec["base"]
	var bar: ScrollBar = rec["bar"]
	var spacer: Control = rec["spacer"]
	var own := host is RichTextLabel
	var v: float = float(bar.value)
	var view_h: float
	var boxes: Array = []
	if own:
		view_h = host.size.y - box.get_margin(SIDE_TOP) - base
		_rtl_lines(host as RichTextLabel, -box.get_margin(SIDE_TOP), boxes)
	else:
		var sc := host as ScrollContainer
		if spacer != null and not _scroll_window_settled(sc, rec, spacer):
			return    # the layout moves; its resize brings the snap back
		# the window as it stands with no pad
		view_h = float(rec["h0"]) if spacer != null else sc.size.y
		boxes = _whole_line_boxes(sc, v)
	if boxes.is_empty():
		return
	# RR5-X4: a box taller than this is cut, not hidden
	var max_box := _whole_line_max_box(view_h)
	# the top edge: rest on a line's start, the way the scroll was moving
	var last_v: float = rec["last_v"]
	var top_max: float = maxf(float(bar.max_value - bar.page), 0.0)
	for b in boxes:
		if b.x < v - WHOLE_LINE_EDGE and b.y > v + WHOLE_LINE_EDGE and b.y - b.x <= max_box:
			var to: float
			if last_v < 0.0:
				to = b.x if v - b.x <= b.y - v else b.y
			else:
				to = b.y if v > last_v else b.x
			# a scroll at its end cannot step forward onto a line: step back
			if to > top_max + 0.5:
				to = b.x
			to = clampf(to, 0.0, top_max)
			v = to
			if own:
				bar.value = to
			else:
				(host as ScrollContainer).scroll_vertical = int(round(to))
			break
	rec["last_v"] = v
	# the bottom edge: pad away the part of a line that would show cut
	var bottom := v + view_h
	var cut_at := INF
	var cut_h := 0.0
	for b in boxes:
		if b.x > v + 1.0 and b.x < bottom - WHOLE_LINE_EDGE and b.y > bottom + WHOLE_LINE_EDGE \
				and b.y - b.x <= max_box and b.x < cut_at:
			cut_at = b.x
			cut_h = b.y - b.x
	# whole pixels, and one more: the layout rounds sizes to the pixel
	var pad := 0.0 if cut_at == INF else ceilf(bottom - cut_at) + 1.0
	# RR5-X4: nor may the dead band a spacer opens for a TALL box (the pad
	# over the share the scroll gives up) exceed it — then the box is cut
	# instead; a row of text is always padded whole. A floored scroll gives
	# its pad to its neighbours and opens no band.
	if spacer != null and pad > 0.0 and cut_h > WHOLE_LINE_TEXT_ROW:
		var floored: bool = float(rec["floor0"]) >= 0.0 \
				or (host as ScrollContainer).custom_minimum_size.y >= view_h - 0.5
		if not floored and pad / maxf(float(rec["share"]), 0.2) > max_box:
			pad = 0.0
	if own:
		if not is_equal_approx(box.content_margin_bottom, base + pad):
			box.content_margin_bottom = base + pad
	elif spacer != null:
		var sc := host as ScrollContainer
		if float(rec["floor0"]) >= 0.0 or (pad > 0.0 and sc.custom_minimum_size.y >= view_h - 0.5):
			# a scroll held at its height floor (the settlement table's)
			# gives the pad up from that floor — never more than the line it
			# hides; the room it frees goes to its neighbours
			if float(rec["floor0"]) < 0.0:
				rec["floor0"] = sc.custom_minimum_size.y
			var floor_y: float = maxf(float(rec["floor0"]) - pad, 0.0)
			if not is_equal_approx(sc.custom_minimum_size.y, floor_y):
				sc.custom_minimum_size.y = floor_y
				rec["floor_set"] = floor_y
		else:
			# a spacer beside the scroll; when the box has other expanding
			# children they give up part of its height too, so the spacer
			# is the pad over the share the scroll was measured to give up
			var want: float = ceilf(pad / maxf(float(rec["share"]), 0.2))
			if not is_equal_approx(spacer.custom_minimum_size.y, want):
				spacer.custom_minimum_size.y = want


static func _scroll_window_settled(sc: ScrollContainer, rec: Dictionary, spacer: Control) -> bool:
	"""The scroll's unpadded window (h0) and the share of a spacer's height it
	gives up. An outside change — its content, its width, its box's height —
	takes the pad away and measures again; the pad's own effect on the layout
	does not count as one."""
	var content_h := 0.0
	for c in sc.get_children():
		if c is Control:
			content_h = maxf(content_h, (c as Control).get_combined_minimum_size().y)
	var box_h: float = (sc.get_parent() as Control).size.y if sc.get_parent() is Control else 0.0
	var key := Vector3(content_h, sc.size.x, box_h)
	if not key.is_equal_approx(rec["key"]):
		var was: Vector3 = rec["key"]
		rec["key"] = key
		# FUN-2b (row FUN, November 27, 2026 — the commit hook's engine lane): a
		# change of the CONTENT alone leaves the window as it was measured — a
		# ScrollContainer's height never follows its content — so the pad stays
		# and the lines are measured again. Taking the pad away first showed the
		# window a line taller for two frames and put it back: the settlement
		# table's body swung 11 px under its first "Offer them more" (its
		# footer went and its peace card grew). Any other change (the width,
		# the box's height, or the window the pad leaves) measures afresh.
		if _same_window(sc, rec, spacer, was, key):
			return true
		rec["h0"] = -1.0
		rec["share"] = 1.0
		rec["share_read"] = false
		var moved := spacer.custom_minimum_size.y > 0.0
		spacer.custom_minimum_size.y = 0.0
		if float(rec["floor_set"]) >= 0.0 and is_equal_approx(sc.custom_minimum_size.y, float(rec["floor_set"])):
			sc.custom_minimum_size.y = float(rec["floor0"])
			moved = true
		rec["floor0"] = -1.0
		rec["floor_set"] = -1.0
		if moved:
			return false
	if float(rec["h0"]) < 0.0:
		rec["h0"] = sc.size.y
	elif not bool(rec["share_read"]) and spacer.custom_minimum_size.y > 0.5:
		rec["share"] = clampf((float(rec["h0"]) - sc.size.y) / spacer.custom_minimum_size.y, 0.2, 1.0)
		rec["share_read"] = true
	return true


static func _same_window(sc: ScrollContainer, rec: Dictionary, spacer: Control, was: Vector3,
		key: Vector3) -> bool:
	"""A change of the content alone (FUN-2b): the width and the box's height
	as they were, and the window with the pad in force taken off — a floored
	scroll's floor given back, a spacer's share given back — still the window
	measured with no pad (h0)."""
	if float(rec["h0"]) < 0.0 or was.x < 0.0:
		return false
	if not is_equal_approx(was.y, key.y) or not is_equal_approx(was.z, key.z):
		return false
	var unpadded: float = sc.size.y
	if float(rec["floor_set"]) >= 0.0 and is_equal_approx(sc.custom_minimum_size.y, float(rec["floor_set"])):
		unpadded += float(rec["floor0"]) - float(rec["floor_set"])
	elif spacer.custom_minimum_size.y > 0.0:
		unpadded += spacer.custom_minimum_size.y * float(rec["share"])
	return absf(unpadded - float(rec["h0"])) <= 0.5


static func clamp_centered_panel(panel: Control) -> void:
	"""Fit a centre-anchored fixed-size panel inside the CURRENT logical
	viewport. The layer-50 screens and every modal popup are authored as fixed
	rects (e.g. 840x620) that overflow small windows at high Interface Scale
	(content_scale_factor up to 2.0 halves the logical viewport) — the header
	row with the close X slides off-screen and becomes unclickable. Display-
	only: call on every open; the authored rect (captured on first call) stays
	the ceiling, so nothing changes on viewports that already fit. The 88px
	height reserve covers the 36px top bar plus breathing room.

	IMPORTANT (July 18, 2026): rewriting the offsets is NOT sufficient on its
	own. Godot clamps a Container's size UP to get_combined_minimum_size(), so
	a panel whose children declare fixed custom_minimum_size heights ignores
	the clamped offsets entirely — which is why the settlement popup ran off
	the screen. The second pass below therefore relaxes descendant height
	minimums to fit the budget, caching each authored value once so it stays
	the CEILING and viewports that already fit are byte-unchanged.

	Content that is genuinely unbounded (a fit_content RichTextLabel outside
	any ScrollContainer) still cannot be clamped by this function — such a
	label imposes height through its rendered text, not through a minimum this
	pass can see. Bound it at the scene level (scroll_active + fit_content
	false, or wrap it in a ScrollContainer) as well as calling this."""
	if panel == null:
		return
	# Anchor guard: this function assumes a CENTRE anchor (it writes symmetric
	# offsets about the midpoint). Edge-anchored panels — war_detail_popup
	# (right-anchored), war_status_panel — would be teleported by it, so they
	# are structurally excluded here rather than relying on each caller to
	# remember to skip.
	if not (is_equal_approx(panel.anchor_left, 0.5)
			and is_equal_approx(panel.anchor_right, 0.5)):
		return
	var viewport := panel.get_viewport()
	if viewport == null:
		return
	if not panel.has_meta("design_size"):
		var authored := Vector2(
			panel.offset_right - panel.offset_left,
			panel.offset_bottom - panel.offset_top)
		# Degenerate-rect guard: a scene that authors no offsets (only a
		# custom_minimum_size, as proclamation_popup did) would otherwise cache
		# (0,0) forever and every later clamp would compute w=h=0.
		var floor_size := panel.get_combined_minimum_size()
		if authored.x <= 1.0:
			authored.x = maxf(floor_size.x, 320.0)
		if authored.y <= 1.0:
			authored.y = maxf(floor_size.y, 240.0)
		panel.set_meta("design_size", authored)
	var design: Vector2 = panel.get_meta("design_size")
	# UXR-2 (October 12, 2026): the player's remembered size — set by a
	# ResizeGrip, larger or smaller than authored — REPLACES the authored
	# rect; the per-state override below may still raise it and the viewport
	# caps below still fit it. `design_size` stays the authored rect (the
	# size a double-click or Reset layout returns to).
	if panel.has_meta("clamp_user_size"):
		design = panel.get_meta("clamp_user_size")
	# IGR-G1: a caller may raise the ceiling for ONE surface without touching
	# the authored rect every other dialogue type shares. The settlement
	# authoring screen (proposal_confirm_popup, dtype settlement_confirm) sets
	# this meta per-open and REMOVES it for every other dtype — the cached
	# design_size stays the ceiling for the other ~27 call sites, so their
	# rendering is byte-unchanged. A meta (not a parameter) because the exact
	# call string `Utils.clamp_centered_panel($PanelContainer)` is pinned
	# across every centre-anchored surface by test_ui_visual_foundation.py.
	if panel.has_meta("clamp_ceiling_override"):
		var override: Vector2 = panel.get_meta("clamp_ceiling_override")
		design = Vector2(maxf(design.x, override.x), maxf(design.y, override.y))
	var view: Vector2 = viewport.get_visible_rect().size
	# S14G-22 (Pre-Deploy S14h part 2, October 26, 2026): a ceiling that is a
	# FRACTION of the viewport - the Cabinet's (the diplomacy wizard, authored
	# 560x520) was a bare 560x520 window on a 5120x1440 screen, five lines of
	# the court list and a scroll for every court. The meta
	# `clamp_ceiling_fraction` (Vector2, 0 = no raise on that axis) raises the
	# DEFAULT size to that share of the viewport; the authored rect stays the
	# floor (`maxf`), the viewport caps below still apply, and the PLAYER's
	# remembered size (`clamp_user_size`, a grip's) is never raised - the
	# fraction is the default the grip's double-click returns to. Only the
	# Cabinet sets it: every other centred modal keeps its authored rect.
	if panel.has_meta("clamp_ceiling_fraction") and not panel.has_meta("clamp_user_size"):
		var share: Vector2 = panel.get_meta("clamp_ceiling_fraction")
		design = Vector2(maxf(design.x, share.x * view.x), maxf(design.y, share.y * view.y))
	# Session UI-3 (November 12, 2026): a reading window's or a book's DEFAULT
	# size as a share of the view, CAPPED — `clamp_reading_share` =
	# {"share": Vector2, "max": Vector2}. The blind readers saw the books and
	# the Dispatch as half-screen boxes in a void (700x500 on 1600x900). The
	# authored rect stays the floor, the viewport caps below still apply, and a
	# grip's size is never raised (as the Cabinet's fraction above).
	if panel.has_meta("clamp_reading_share") and not panel.has_meta("clamp_user_size"):
		var reading: Dictionary = panel.get_meta("clamp_reading_share")
		var r_share: Vector2 = reading.get("share", Vector2.ZERO)
		var r_max: Vector2 = reading.get("max", Vector2(100000.0, 100000.0))
		design = Vector2(maxf(design.x, minf(r_share.x * view.x, r_max.x)),
			maxf(design.y, minf(r_share.y * view.y, r_max.y)))
	var w: float = minf(design.x, maxf(320.0, view.x - 24.0))
	var h: float = minf(design.y, maxf(240.0, view.y - 88.0 - 2.0 * top_bar_growth()))
	panel.offset_left = -w / 2.0
	panel.offset_right = w / 2.0
	panel.offset_top = -h / 2.0
	panel.offset_bottom = h / 2.0
	# SF-RR5 (October 21, 2026): a panel taller than the centred band stands
	# in the band BELOW the bar instead — its top at the bar + HUD_MARGIN, its
	# bottom CLAMP_EDGE from the window's edge (the side inset). Centring kept
	# the bar's 44 px twice, once at the bottom where nothing stands: at
	# Interface Scale 2.0 that was 32 px of every height-limited panel, the
	# room the decision modals' answers needed. A panel that fits the centred
	# band stays centred, byte for byte.
	var below_top: float = TOP_BAR_HEIGHT + HUD_MARGIN + top_bar_growth()
	var below_h: float = view.y - below_top - CLAMP_EDGE
	if design.y > h and below_h > h:
		h = minf(design.y, below_h)
		panel.offset_top = below_top - view.y / 2.0
		panel.offset_bottom = panel.offset_top + h
	_relax_child_minimums(panel, h)



# ── the ANCHORED half of the layout law (UXR-2 Slice D, October 12, 2026) ──
# The top bar's height — the one number every HUD surface keeps clear of:
# the command window's reserve (main.gd TOP_BAR_RESERVED_PX 36), the region
# panel's dock (48 = 36 + 12), the tutor card's top (44 = 36 + 8), the rail
# slot's top (42 = 36 + 6) and the centre clamp's vertical reserve (88 =
# 2 x (36 + 8)). The layout-law census pins each authored number to it.
const TOP_BAR_HEIGHT := 36.0
const HUD_MARGIN := 8.0
# SF-RR5: a height-limited centred panel's bottom inset — the clamp's own
# side inset (`view.x - 24.0`, 12 a side), so a grip's 24-px square stays on
# screen (clamp_centered_panel).
const CLAMP_EDGE := 12.0
# UXR-D1 (Pre-Deploy S9b): the bar's DRAWN height, published by top_bar.gd.
# Its one line of buttons grows with Text size (45 px at 150 %), so every
# number above clears TOP_BAR_HEIGHT + top_bar_growth(); 0 at 100 %.
static var _top_bar_drawn := TOP_BAR_HEIGHT


static func top_bar_growth() -> float:
	"""How far the top bar's drawn strip stands below its authored height."""
	return maxf(_top_bar_drawn - TOP_BAR_HEIGHT, 0.0)


static func set_top_bar_drawn(height: float) -> bool:
	"""top_bar.gd's report of its strip's drawn height; true when it moved."""
	if is_equal_approx(height, _top_bar_drawn):
		return false
	_top_bar_drawn = height
	return true


static func hud_band(view: Vector2) -> Vector2:
	"""UXR-D3 (Pre-Deploy S9b): the HUD's horizontal band, (left, right) in
	logical px. Full: the whole viewport. Centred: UiSettings.HUD_BAND_WIDTH
	about the viewport's centre — on a viewport wider than the band and its
	margins only; a narrower one reads as Full. Every HUD surface measures
	its edge inset and its fraction from this band, never from 0 / view.x.

	UXR-D4 (Pre-Deploy S12b, the Side Desk): while a screen is pinned the
	band gives the dock its third — it ends at the dock's left edge (the
	dock's width plus HUD_MARGIN off its right), so every HUD surface that
	measures from it stands beside the dock. The dock itself and the top
	bar's strip measure the whole band (`hud_band_full`).

	Session UI-6 (November 13, 2026): on a very wide view with HUD width Auto
	and the map filling the width, the HUD stands in two full-height columns
	(`hud_columns`) and this band is the GAP between them — the map's room,
	where the province panel, the order card, the tutor card and the map's
	controls stand. The columns themselves are read through `hud_band_full`
	(the command desk) and `hud_anchor_band` (the notice rail, the war list)."""
	var band := hud_band_full(view)
	var cols := hud_columns(view)
	band.x += cols.x
	# The interim blind reading (November 13): a full-height right column held
	# one small war list over bare leather ("a large empty Active Wars panel";
	# "fill or collapse the empty right column"). The right column is collapsed:
	# the map's room runs to the screen's edge and the notice rail and the war
	# list keep the column's width at its top (`hud_anchor_band`); only the
	# desk keeps a full-height column.
	if _dock_width > 0.0:
		band.y = maxf(band.x, band.y - _dock_width - HUD_MARGIN)
	return band


# Session UI-6: the columns' one switch (false: the UI-4 corners at every width).
const HUD_COLUMNS_ACTIVE := true


static func hud_columns(view: Vector2) -> Vector2:
	"""Session UI-6 (November 13, 2026): the widths of the HUD's two
	full-height columns, (left, right) in logical px — the readers' "tiny HUD
	stranded in the corners" of a 32:9 frame. Zero unless the view is very
	wide (`very_wide_view`), HUD width is Auto and the map fills the width
	(Session UI-3's "fill"), and the view is not the compact one (the slim bar
	answers a short view). Left: the command desk, a fraction of the width
	between a floor and a ceiling; right: the notice rail and the war list —
	0 while a screen is pinned at the Side Desk (the dock is the right edge's
	then). HUD width "Full" keeps UI-4's corners; "16:9" and "Centred" their
	bands."""
	if not HUD_COLUMNS_ACTIVE or view.y < COMPACT_BELOW or not very_wide_view(view):
		return Vector2.ZERO
	if UiSettings.get_hud_width() != "auto" or UiSettings.get_wide_map() != "fill":
		return Vector2.ZERO
	var left := floorf(clampf(view.x * UiSettings.COLUMN_LEFT_FRACTION,
			UiSettings.COLUMN_LEFT_MIN, UiSettings.COLUMN_LEFT_MAX))
	var right := 0.0
	if _dock_width <= 0.0:
		right = floorf(clampf(view.x * UiSettings.COLUMN_RIGHT_FRACTION,
				UiSettings.COLUMN_RIGHT_MIN, UiSettings.COLUMN_RIGHT_MAX))
	return Vector2(left, right)


static func hud_anchor_band(view: Vector2) -> Vector2:
	"""Session UI-6: the band the right-hand HUD anchors to — the notice rail
	and the war list. In the columns' layout, the right column's span; else
	the HUD band (`hud_band`, which a pinned dock narrows)."""
	var cols := hud_columns(view)
	if cols.y > 0.0:
		var full := hud_band_full(view)
		return Vector2(full.y - cols.y, full.y)
	return hud_band(view)


static func hud_band_full(view: Vector2) -> Vector2:
	"""The HUD band with no dock taken out of it (see `hud_band`)."""
	var width := UiSettings.get_hud_width()
	if width == "centred" \
			and view.x > UiSettings.HUD_BAND_WIDTH + 2.0 * HUD_MARGIN:
		var left := floorf((view.x - UiSettings.HUD_BAND_WIDTH) / 2.0)
		return Vector2(left, left + UiSettings.HUD_BAND_WIDTH)
	# Session UI-2: Auto — a 16:9 safe zone about the centre on a very wide
	# screen (32:9, 32:10); Full everywhere else.
	# Session UI-4 (November 12, 2026), the user's "Screen edges": Auto gives
	# the zone only while the map shows its whole sheet in the middle; while
	# the map fills the width the HUD stands at the screen's edges. "16:9"
	# gives the zone whatever the map does.
	if very_wide_view(view) and (width == "16:9" \
			or (width == "auto" and UiSettings.get_wide_map() == "sheet")):
		var zone := floorf(view.y * 16.0 / 9.0)
		var at := floorf((view.x - zone) / 2.0)
		return Vector2(at, at + zone)
	return Vector2(0.0, view.x)


static func very_wide_view(view: Vector2) -> bool:
	"""A view SAFE_ZONE_ASPECT or wider (32:9, 32:10)."""
	return view.y > 0.0 and view.x / view.y >= UiSettings.SAFE_ZONE_ASPECT


static func hud_size_room(view: Vector2) -> float:
	"""Session UI-4 (November 12, 2026): the width a HUD panel SIZES against —
	the band's width (`hud_band`), never wider than the 16:9 zone on a very
	wide view. At the screen's edges of a 3200-px logical view, 0.28 of the
	band would make the command window 896 px and the tutor card 1,280: the
	panels keep the sizes they had in the zone, and only their anchors move
	(`hud_band` still says where they stand)."""
	var band := hud_band(view)
	var room := band.y - band.x
	if very_wide_view(view):
		room = minf(room, floorf(view.y * 16.0 / 9.0))
	return room


# ── the Side Desk (UXR-D4, Pre-Deploy S12b) ───────────────────────────────
# A pinned layer-50 screen docks NON-modal in the right third of the HUD
# band, beside a live map. One screen at a time (top_bar.gd owns the pin);
# this is the placement and the room the HUD gives it.
const DOCK_FRACTION := 1.0 / 3.0
const DOCK_MIN_FRACTION := 0.25
const DOCK_MAX_FRACTION := 0.5
static var _dock_width := 0.0


static func dock_width() -> float:
	"""The pinned screen's width in logical px (0 when nothing is pinned)."""
	return _dock_width


static func set_dock_width(width: float) -> bool:
	"""Publish the dock's width; true when it changed (the HUD re-fits)."""
	var w := maxf(width, 0.0)
	if is_equal_approx(w, _dock_width):
		return false
	_dock_width = w
	return true


static func dock_rect(panel: Control) -> Rect2:
	"""Where a pinned screen's panel stands, in logical px: the right third
	of the HUD band (`hud_band_full`), from under the top bar to HUD_MARGIN
	above the bottom. Its width is the screen's remembered grip width
	(`clamp_user_size`) when the player set one, else a third of the band,
	held between a quarter and a half of it — and never under what the
	panel's content needs, which would otherwise grow it about its centre
	past the band's edge."""
	var view: Vector2 = panel.get_viewport().get_visible_rect().size
	var band := hud_band_full(view)
	var bw := band.y - band.x
	# Session UI-4: at the screen's edges of a very wide view the dock keeps
	# the width it had in the 16:9 zone (a third of 1,600, not of 3,200) —
	# a reading pane, never a 1,000-px line.
	if very_wide_view(view):
		bw = minf(bw, floorf(view.y * 16.0 / 9.0))
	var want := bw * DOCK_FRACTION
	if panel.has_meta("clamp_user_size"):
		want = (panel.get_meta("clamp_user_size") as Vector2).x
	var w := clampf(want, bw * DOCK_MIN_FRACTION, bw * DOCK_MAX_FRACTION)
	w = minf(maxf(w, panel.get_combined_minimum_size().x), bw - 2.0 * HUD_MARGIN)
	var top := TOP_BAR_HEIGHT + top_bar_growth() + HUD_MARGIN
	var bottom := view.y - HUD_MARGIN
	var right := band.y - HUD_MARGIN
	return Rect2(right - w, top, w, maxf(bottom - top, 0.0))


static func restore_scroll(scroll: ScrollContainer, value: int) -> void:
	"""UXR-D4: put a re-read screen's scroll back where the reader left it,
	once its new content has laid out (a pinned screen re-reads after every
	command and every end turn; it must not jump to the top)."""
	if scroll == null or value <= 0 or not scroll.is_inside_tree():
		return
	var tree := scroll.get_tree()
	await tree.process_frame
	await tree.process_frame
	if is_instance_valid(scroll) and scroll.is_inside_tree():
		scroll.scroll_vertical = value


static func dock_right(panel: Control) -> float:
	"""Place a pinned screen's centre-anchored panel at `dock_rect` and
	return its width. The anchors stay where they are (the centre), so
	unpinning restores the centred rect through `clamp_centered_panel`."""
	if panel == null or panel.get_viewport() == null:
		return 0.0
	var view: Vector2 = panel.get_viewport().get_visible_rect().size
	var r := dock_rect(panel)
	panel.offset_left = r.position.x - view.x * panel.anchor_left
	panel.offset_right = r.end.x - view.x * panel.anchor_right
	panel.offset_top = r.position.y - view.y * panel.anchor_top
	panel.offset_bottom = r.end.y - view.y * panel.anchor_bottom
	_relax_child_minimums(panel, r.size.y)
	return r.size.x


static func fraction_px(view_len: float, frac: float, min_px: float, max_px: float,
		reserve: float = 16.0) -> float:
	"""An ANCHORED surface's extent: a fraction of the logical viewport
	between a floor and a ceiling (logical px) — and never more than the room
	the viewport leaves (`view_len - reserve`), so a floor cannot push a HUD
	panel off a narrow screen."""
	return minf(clampf(view_len * frac, min_px, max_px), maxf(view_len - reserve, 0.0))


static func clamp_anchored_panel(panel: Control) -> void:
	"""The edge-anchored twin of `clamp_centered_panel` (whose centre-only
	anchor guard is pinned and stays). On each axis whose anchors meet at a
	point, the extent is capped to the band the viewport leaves — x in
	[HUD_MARGIN, view.x - HUD_MARGIN], y in [TOP_BAR_HEIGHT + HUD_MARGIN,
	view.y - HUD_MARGIN] — keeping the edge its grow direction holds; the
	descendant height minimums relax to that height (the centre clamp's own
	second pass, so a Container cannot override it); and the rect is slid
	back inside the band, so its header never sits under the top bar."""
	if panel == null or not is_instance_valid(panel):
		return
	var viewport := panel.get_viewport()
	if viewport == null:
		return
	var view: Vector2 = viewport.get_visible_rect().size
	var band_top := TOP_BAR_HEIGHT + top_bar_growth() + HUD_MARGIN
	# Session UI-4 (November 12, 2026): a panel may set a lower top for its
	# band (`clamp_band_top`, logical px) — the war detail under the notice
	# rail it would otherwise stand beneath, its close button hidden.
	if panel.has_meta("clamp_band_top"):
		band_top = maxf(band_top, float(panel.get_meta("clamp_band_top")))
	var max_h := maxf(view.y - band_top - HUD_MARGIN, 0.0)
	# UXR-D3: x lives in the HUD band (the whole width at Full).
	var band := hud_band(view)
	var max_w := maxf(band.y - band.x - 2.0 * HUD_MARGIN, 0.0)
	var w := minf(panel.offset_right - panel.offset_left, max_w)
	var h := minf(panel.offset_bottom - panel.offset_top, max_h)
	_relax_child_minimums(panel, h)
	# A Container grows to its combined minimum whatever its offsets say:
	# place (and slide) by the size it will really draw at, within the band.
	var drawn := panel.get_combined_minimum_size()
	w = maxf(w, minf(drawn.x, max_w))
	h = maxf(h, minf(drawn.y, max_h))
	if is_equal_approx(panel.anchor_left, panel.anchor_right):
		match panel.grow_horizontal:
			Control.GROW_DIRECTION_BEGIN:
				panel.offset_left = panel.offset_right - w
			Control.GROW_DIRECTION_END:
				panel.offset_right = panel.offset_left + w
			_:
				var cx := (panel.offset_left + panel.offset_right) / 2.0
				panel.offset_left = cx - w / 2.0
				panel.offset_right = cx + w / 2.0
	if is_equal_approx(panel.anchor_top, panel.anchor_bottom):
		match panel.grow_vertical:
			Control.GROW_DIRECTION_BEGIN:
				panel.offset_top = panel.offset_bottom - h
			Control.GROW_DIRECTION_END:
				panel.offset_bottom = panel.offset_top + h
			_:
				var cy := (panel.offset_top + panel.offset_bottom) / 2.0
				panel.offset_top = cy - h / 2.0
				panel.offset_bottom = cy + h / 2.0
	# Slide inside the band (a point anchor adds its own position to the offsets).
	var left := panel.anchor_left * view.x + panel.offset_left
	var top := panel.anchor_top * view.y + panel.offset_top
	var dx := 0.0
	var dy := 0.0
	if left + w > band.y - HUD_MARGIN:
		dx = (band.y - HUD_MARGIN) - (left + w)
	if left + dx < band.x + HUD_MARGIN:
		dx = band.x + HUD_MARGIN - left
	if top + h > view.y - HUD_MARGIN:
		dy = (view.y - HUD_MARGIN) - (top + h)
	if top + dy < band_top:
		dy = band_top - top
	panel.offset_left += dx
	panel.offset_right += dx
	panel.offset_top += dy
	panel.offset_bottom += dy


static func refit_surface(host: Node) -> void:
	"""UXR-2: the one live-refit road's per-surface step. Every clamped
	surface used to fit the viewport ON OPEN only, so raising the Interface
	Scale (Ctrl+=, the pause slider) or resizing the window under an open
	ledger or popup left it at the old size — its header could leave the
	screen. `main._on_root_resized` now refits every OPEN surface: a surface
	with its own fit (`refit()`: the wizard, the diorama, the interrupt and
	petition popups) runs it; any other re-clamps its PanelContainer (the
	clamp's anchor guard leaves an edge-anchored panel to its own fit)."""
	if host == null or not is_instance_valid(host):
		return
	if host.has_method("refit"):
		host.refit()
		return
	var panel := host.get_node_or_null("PanelContainer") as Control
	if panel != null:
		clamp_centered_panel(panel)


static func bound_rich_body(body: RichTextLabel, room: float, min_height: float) -> void:
	"""UXR-2 part 5 (October 12, 2026) — the rule the docstring above states:
	a `fit_content` RichTextLabel outside any ScrollContainer imposes its
	height through its text, so no clamp can bound it. This bounds it: content
	that fits `room` keeps `fit_content` (no scrollbar, no reserved space);
	content past it becomes a scrolling body `room` tall, never under
	`min_height`. The tutor card's toggle (UXR-X3) as one helper — call it
	deferred, once the body's width has settled, and again on a resize."""
	if body == null or not is_instance_valid(body):
		return
	var budget := maxf(room, min_height)
	if float(body.get_content_height()) <= budget:
		body.fit_content = true
		body.scroll_active = false
		body.custom_minimum_size.y = 0.0
	else:
		body.fit_content = false
		body.scroll_active = true
		body.custom_minimum_size.y = budget


const _RELAX_FLOOR := 48.0
const _RELAX_ROUNDS := 4


static func _relax_child_minimums(panel: Control, budget: float) -> void:
	"""Second pass: shrink descendant height minimums so the clamped offsets
	are not overridden by get_combined_minimum_size(). Never shrinks below a
	usable floor, and never shrinks a Button (its minimum is a click target).

	RESTORE FIRST, THEN MEASURE. The first cut measured the excess against the
	ALREADY-SHRUNK minimums left by the previous open and never wrote anything
	back, which made it a one-way ratchet: open the settlement popup once at
	Interface Scale 2.0 and the per-court table stayed pinned near the floor for
	the rest of the session, on a full-size screen, with no way to recover short
	of a restart. Restoring the cached authored values before measuring makes
	the result a pure function of (viewport, content) instead of a function of
	the previous call's writes — so it is genuinely idempotent, and it grows
	back when the player enlarges the window or lowers Interface Scale.

	ITERATE. One proportional pass systematically under-delivers, because a
	share handed to a control whose REAL minimum is text-derived (a fit_content
	label) or scroll-internal buys no actual reduction. Re-measuring each round
	and redistributing only among controls that still have room converges on the
	budget instead of stopping short of it."""
	var flexible: Array = []
	_collect_flexible(panel, flexible)
	if flexible.is_empty():
		return
	for control in flexible:
		control.custom_minimum_size.y = float(control.get_meta("authored_min_y"))
	# SF-RR5 (EA-E6): a control may carry a floor of its own (`relax_floor`):
	# a block of click targets keeps its rows (the settlement table's Press /
	# Ease / Drop), a secondary reading region may give up to one line.

	for _round in range(_RELAX_ROUNDS):
		var excess: float = panel.get_combined_minimum_size().y - budget
		if excess <= 0.0:
			break
		# Only controls that can still give something up take a share.
		# IGR-G1: the old pass distributed proportional to headroom, which
		# charged the LARGEST floor the largest share — the settlement
		# per-court table (the primary content, 320px authored floor) was
		# robbed hardest precisely because it declared the biggest minimum.
		# A control tagged `relax_last` (the caller marks its primary
		# content) now yields only when every untagged control is already
		# at the floor — secondary rails give first, the document last.
		var room: float = 0.0
		var givers: Array = []
		for control in flexible:
			if control.has_meta("relax_last"):
				continue
			var headroom: float = control.custom_minimum_size.y - _relax_floor(control)
			if headroom > 0.5:
				givers.append(control)
				room += headroom
		if givers.is_empty() or room <= 0.0:
			for control in flexible:
				if not control.has_meta("relax_last"):
					continue
				var headroom: float = control.custom_minimum_size.y - _relax_floor(control)
				if headroom > 0.5:
					givers.append(control)
					room += headroom
		if givers.is_empty() or room <= 0.0:
			break
		var take: float = minf(excess, room)
		for control in givers:
			var headroom: float = control.custom_minimum_size.y - _relax_floor(control)
			var share: float = take * (headroom / room)
			control.custom_minimum_size.y = maxf(
				_relax_floor(control), control.custom_minimum_size.y - share)
			# Record our OWN output, so the next open can tell a value this pass
			# wrote apart from one the caller re-derived (see _collect_flexible).
			control.set_meta("relaxed_min_y", control.custom_minimum_size.y)


static func _relax_floor(control: Control) -> float:
	return float(control.get_meta("relax_floor", _RELAX_FLOOR))


static func _collect_flexible(node: Node, out: Array) -> void:
	for child in node.get_children():
		if child is Control and child.visible and child.custom_minimum_size.y > 0.0:
			# The cached ceiling must FOLLOW the caller. proposal_confirm_popup
			# re-derives PerCourtScroll's floor from the live viewport on every
			# open, so a write-once cache would let a later relax clobber that
			# fresh value with a stale, smaller one. A value this pass wrote is
			# always smaller than the authored ceiling, so recognising our own
			# output (relaxed_min_y) is what keeps the two apart.
			var live: float = child.custom_minimum_size.y
			var ours: bool = (child.has_meta("relaxed_min_y")
					and is_equal_approx(live, float(child.get_meta("relaxed_min_y"))))
			if not ours and (not child.has_meta("authored_min_y")
					or not is_equal_approx(live, float(child.get_meta("authored_min_y")))):
				child.set_meta("authored_min_y", live)
			# A Button's minimum is its click target — shrinking it makes the
			# control harder to hit, which is the opposite of the goal.
			if not (child is Button):
				out.append(child)
		_collect_flexible(child, out)


# === Formatting Helpers ===

static func bbcode_color(text: String, color: String) -> String:
	return "[color=#" + color + "]" + text + "[/color]"

static func format_number(n: int) -> String:
	"""Format integer with thousands separators (e.g. 12,500)."""
	var s = str(abs(n))
	var result = ""
	var count = 0
	for i in range(s.length() - 1, -1, -1):
		if count > 0 and count % 3 == 0:
			result = "," + result
		result = s[i] + result
		count += 1
	if n < 0:
		result = "-" + result
	return result


# ── The books' kit (Session UI-2, November 11, 2026) ─────────────────────────
# Figures before prose: tables with header rows and striped cells, exact
# meters, a relation meter centred on nought, headings in the title face. A
# table is ONE paragraph of its page (the card underlay counts paragraphs by
# the text's newlines OUTSIDE tables — `flatten_tables`).
const ZEBRA_A := "141a2a"
const ZEBRA_B := "10141f"
const TABLE_HEAD_BG := "1c2236"
const RELATION_NEG := "c0504a"
const RELATION_POS := "6aa564"
static var _head_re: RegEx = null
static var _rule_head_re: RegEx = null
static var _bar_re: RegEx = null


static func flatten_tables(text: String) -> String:
	"""`text` with every newline INSIDE a [table]…[/table] span turned into a
	space: what the page's paragraphs count (a cell's lines are the cell's)."""
	if text.find("[table") < 0:
		return text
	var out := ""
	var depth := 0
	var i := 0
	while i < text.length():
		if text.substr(i, 6) == "[table":
			depth += 1
		elif text.substr(i, 8) == "[/table]":
			depth = maxi(depth - 1, 0)
		var ch := text[i]
		out += " " if (ch == "\n" and depth > 0) else ch
		i += 1
	return out


static func dress_heads(bbcode: String) -> String:
	"""A book's capital headings in the title face: `[color=#B8860B]═══ X ═══`
	rules and `[color=#B8860B]CAPS[/color]` headings both become the gilt title
	face (the words are the heading's own; the rules' bars go)."""
	if _head_re == null:
		_rule_head_re = RegEx.create_from_string("\\[color=#(?:B8860B|b8860b)\\]═+ ([^\\[═]+?) ═+\\[/color\\]")
		_head_re = RegEx.create_from_string("\\[color=#(?:B8860B|b8860b)\\]([A-Z][A-Z0-9 ,'’·—\\-&]+[A-Z0-9])\\[/color\\]")
	var out := _rule_head_re.sub(bbcode, HEAD_OPEN + "$1" + HEAD_CLOSE, true)
	out = _head_re.sub(out, HEAD_OPEN + "$1" + HEAD_CLOSE, true)
	# a line of bare ═ rules (the Dispatch's masthead) becomes a gilt hairline
	if _bar_re == null:
		_bar_re = RegEx.create_from_string("\\[color=#(?:B8860B|b8860b)\\]═{8,}\\[/color\\]")
	return _bar_re.sub(out, "[img width=360 height=1 color=#" + COLOR_GOLD + "99]" + SWATCH + "[/img]", true)


static func bb_relation_meter(value: int, width: int = 120, height: int = 7) -> String:
	"""A relation from −100 to +100 as a meter centred on nought: the hostile
	half fills leftward in crimson, the friendly half rightward in green."""
	var half := int(width / 2.0)
	var v := clampi(value, -100, 100)
	var neg := int(round(float(half) * float(maxi(-v, 0)) / 100.0))
	var pos := int(round(float(half) * float(maxi(v, 0)) / 100.0))
	var out := ""
	var seg := func(w: int, hex: String) -> String:
		return "[img width=%d height=%d color=#%s]%s[/img]" % [w, height, hex, SWATCH] if w > 0 else ""
	out += seg.call(half - neg, METER_TRACK)
	out += seg.call(neg, RELATION_NEG)
	out += seg.call(1, COLOR_GOLD)
	out += seg.call(pos, RELATION_POS)
	out += seg.call(half - pos, METER_TRACK)
	return out


static func bb_signed_meter(value: float, cap: float, width: int = 160, height: int = 8) -> String:
	"""Session UI-4 (November 12, 2026): a signed figure on its own scale,
	from −cap to +cap, centred on nought — the losing half fills leftward in
	crimson, the winning half rightward in green (a war's score components:
	territory −35 of 40, battles +15 of 15). The blind readers asked for the
	war detail's breakdown "as bars". A cap of 0 reads as 1 (never a divide)."""
	var half := int(width / 2.0)
	var c := maxf(absf(cap), 1.0)
	var v := clampf(value, -c, c)
	var neg := int(round(float(half) * maxf(-v, 0.0) / c))
	var pos := int(round(float(half) * maxf(v, 0.0) / c))
	var out := ""
	var seg := func(w: int, hex: String) -> String:
		return "[img width=%d height=%d color=#%s]%s[/img]" % [w, height, hex, SWATCH] if w > 0 else ""
	out += seg.call(half - neg, METER_TRACK)
	out += seg.call(neg, RELATION_NEG)
	out += seg.call(1, COLOR_GOLD)
	out += seg.call(pos, RELATION_POS)
	out += seg.call(half - pos, METER_TRACK)
	return out


static func bb_table(header: Array, rows: Array, right_cols: Array = [], expand: Array = [],
		width_px: float = 0.0) -> String:
	"""A striped table: a header row (each cell plain words, small caps) over
	the rows; columns in `right_cols` right-aligned in lining tabular figures;
	`expand` gives a column its share of the width. No cell holds a newline.

	Session UI-4 (November 12, 2026): `width_px` (the page's width) makes the
	table SPAN it. Measured: a BBCode table here shrinks to its words — the
	economy's books stood 130 px wide on a 990-px page, the territories two
	thirds of theirs — so each head cell gets a transparent floor
	(`bb_col_floor`), the column's `expand` share of the width less its own
	words and padding (the words measured in capitals, a little over the small
	caps they print in, so the table never overruns the page)."""
	var n := header.size()
	if n == 0:
		return ""
	var floors: Array = []
	if width_px > 0.0 and expand.size() >= n:
		var share_total := 0.0
		for c in range(n):
			share_total += maxf(float(expand[c]), 0.0)
		for c in range(n):
			floors.append(width_px * maxf(float(expand[c]), 0.0) / maxf(share_total, 1.0) - 12.0)
	var out := "[table=%d]" % n
	for c in range(n):
		var ex := ("expand=%d " % int(expand[c])) if c < expand.size() and int(expand[c]) > 0 else ""
		var head_txt := str(header[c])
		if not floors.is_empty():
			var pad := bb_col_floor(float(floors[c]) - _head_words_px(head_txt))
			head_txt = (pad + head_txt) if c in right_cols else (head_txt + pad)
		if c in right_cols:
			head_txt = "[right]" + head_txt + "[/right]"
		out += "[cell %sbg=#%s padding=6,3,6,3][color=#%s][opentype_features=smcp]%s[/opentype_features][/color][/cell]" \
			% [ex, TABLE_HEAD_BG, COLOR_GOLD, head_txt]
	for r in rows:
		for c in range(n):
			var cell_txt := str(r[c]) if c < (r as Array).size() else ""
			if c in right_cols:
				cell_txt = "[right][opentype_features=tnum,lnum]" + cell_txt + "[/opentype_features][/right]"
			out += "[cell bg=#%s,#%s padding=6,3,6,3]%s[/cell]" % [ZEBRA_A, ZEBRA_B, cell_txt]
	return out + "[/table]"


static func bb_col_floor(px: float) -> String:
	"""Session UI-4: a transparent image `px` wide and 1 px tall — a table
	column's floor (`bb_table`'s `width_px`), or a label set under a gauge's
	tick. Reads as one space in the parsed text; nothing below 1 px."""
	var n := int(floor(px))
	return "[img width=%d height=1 color=#00000000]%s[/img]" % [n, SWATCH] if n >= 1 else ""


static func _head_words_px(text: String) -> float:
	"""A table head's words, measured in capitals at the page's body size (the
	small caps they print in are a little narrower — the floor errs short)."""
	var theme: Theme = ThemeDB.get_project_theme()
	var font: Font = theme.default_font if theme != null and theme.default_font != null else ThemeDB.fallback_font
	var size: int = theme.get_font_size("normal_font_size", "RichTextLabel") if theme != null else 16
	return font.get_string_size(bb_plain(text).to_upper(), HORIZONTAL_ALIGNMENT_LEFT, -1, size).x


static func bb_portrait_row(portrait: String, sheet: String, frame_hex: String = COLOR_GOLD) -> String:
	"""A portrait beside its sheet (the sheet may hold several lines — a
	cell's lines are its own; see flatten_tables). Session UI-4: the cell is
	no longer ruled — a cell is as tall as its row, so the rule ran the
	sheet's whole height round a portrait half as tall (the readers: "the
	portrait column is a tall empty box"). `frame_hex` stays for its callers."""
	return "[table=2][cell padding=2,2,2,2]" + portrait.strip_edges() \
		+ "[/cell][cell expand=1 padding=12,0,0,0]" + sheet.strip_edges() + "[/cell][/table]"


# ── Session UI-3 (November 12, 2026): explanations fold, a switch restores ───
# The user's ruling at the session's head: "Fold, a switch restores." Three
# treatments, no word cut: (1) a page's lead-in stands behind an ⓘ at its
# heading (`lead_mark` + `bb_lead`); (2) what a control does or why it cannot
# is its hover (`bb_hint`, a chip's `tip`, a Button's `tooltip_text`), its
# figures kept on the face; (3) long counsel opens from its first sentence
# (`show_note` + `note_link`, or `bb_note`). Settings → INTERFACE →
# Explanations: "page" prints every word exactly as before — each helper's
# page branch returns the caller's old string byte for byte. Rules in
# docs/SYSTEMS_REFERENCE.md §214.
const NOTE_META := "note:"
const INFO_GLYPH := ICON_PHOSPHOR + "info.svg"
# the arrow and its word bound (U+00A0): a wrapped line never parts them
const NOTE_MORE := "▸ more"
const NOTE_LESS := "▾ less"
static var _open_notes := {}
static var _explanation_listeners: Array = []
static var _hint_tag_re: RegEx = null
static var _bb_known_tag_re: RegEx = null


static func explanations_folded() -> bool:
	"""True unless the player chose Explanations: On the page."""
	return UiSettings.get_explanations() != "page"


static func clean_tip(tip: String) -> String:
	"""A hover's words as `[hint=…]` can carry them: BBCode tags and images
	dropped, any other bracket a parenthesis (the tag ends at the first `]`),
	double quotes dropped (they would print), a straight apostrophe the
	typographic one (it would open a quoted value), newlines a space (a stray
	newline in a page's text trips the card underlay's paragraph count)."""
	if _bb_known_tag_re == null:
		_bb_known_tag_re = RegEx.create_from_string(
			"\\[/?(?:b|i|u|s|color|font|font_size|url|hint|table|cell|center|right|left|fill|indent|"
			+ "bgcolor|fgcolor|opentype_features|outline_size|outline_color|p|ul|ol|lb|rb|code)(?:[= ][^\\]]*)?\\]")
	if _bb_img_re == null:
		bb_plain("")
	var t := _bb_img_re.sub(tip, "", true)
	t = _bb_known_tag_re.sub(t, "", true)
	# A straight apostrophe opens a quoted tag value and the whole tag then
	# prints raw (measured: "The lead-in's words."); the typographic one keeps
	# the word. A straight double quote would print as-is: dropped.
	t = t.replace("[", "(").replace("]", ")").replace("\"", "").replace("'", "’")
	t = t.replace("\r", " ").replace("\n", " ").replace("\t", " ")
	while t.find("  ") >= 0:
		t = t.replace("  ", " ")
	return t.strip_edges()


static func bb_hint(inner: String, tip: String) -> String:
	"""`inner` with `tip` as its hover — the ONLY road a hint is written by
	(the tip is cleaned; an empty tip leaves `inner` as it was)."""
	var t := clean_tip(tip)
	if t == "":
		return inner
	return "[hint=" + t + "]" + inner + "[/hint]"


static func bb_hints(text: String) -> Array:
	"""Every hover's words in a page's BBCode, in order (the no-word-lost pin
	and the harness's record read them: `get_parsed_text()` never does)."""
	if _hint_tag_re == null:
		_hint_tag_re = RegEx.create_from_string("\\[hint=([^\\]]*)\\]")
	var out: Array = []
	for m in _hint_tag_re.search_all(text):
		out.append(m.get_string(1))
	return out


static func bb_info_glyph(size: int = 16, hex: String = "") -> String:
	"""The ⓘ (Phosphor's info, shipped, MIT) — a page's lead-in stands behind it."""
	return bb_icon(INFO_GLYPH, maxi(size, 16), hex if hex != "" else COLOR_GOLD)


static func is_note_meta(meta) -> bool:
	return str(meta).begins_with(NOTE_META)


static func note_is_open(id: String) -> bool:
	return bool(_open_notes.get(id.trim_prefix(NOTE_META), false))


static func toggle_note(meta_or_id) -> bool:
	"""Open or close a note (a `note:<id>` meta or the bare id); the new state."""
	var id := str(meta_or_id).trim_prefix(NOTE_META)
	var open := not bool(_open_notes.get(id, false))
	_open_notes[id] = open
	return open


static func reset_notes() -> void:
	"""Every note closed (the capture harness, between shots)."""
	_open_notes.clear()


static func show_note(id: String) -> bool:
	"""Whether a note's body stands on the page: always On the page, and when
	the player opened it Folded. A builder writes the body only when true."""
	return not explanations_folded() or note_is_open(id)


static func note_link(id: String, more: String = NOTE_MORE, less: String = NOTE_LESS) -> String:
	"""The note's own toggle (`▸ more` / `▾ less`) — nothing On the page."""
	if not explanations_folded():
		return ""
	var words := less if note_is_open(id) else more
	return "[url=" + NOTE_META + id + "][color=#" + COLOR_GOLD + "]" + words + "[/color][/url]"


static func bb_note(id: String, summary: String, body: String, tail: String = "") -> String:
	"""A passage that opens from its first words: On the page `summary + body
	+ tail` (the caller's old string, split); Folded `summary ▸ more` until
	opened, then the whole passage and `▾ less`. `tail` is the old string's
	trailing newline(s), kept after the link."""
	if not explanations_folded():
		return summary + body + tail
	if note_is_open(id):
		return summary + body + " " + note_link(id) + tail
	return summary + " " + note_link(id) + tail


static func first_sentence_end(text: String) -> int:
	"""Where a passage's first sentence ends — the index just past its terminal
	mark (and a closing quote or bracket), or -1 when the passage is one
	sentence, or when cutting there would split a BBCode tag. A mark counts only
	after a dozen characters (an abbreviation is not a sentence) and before
	whitespace. The settlement table's counsel and the Cabinet's read it."""
	var n: int = text.length()
	var i: int = 12
	while i < n - 1:
		var ch: String = text[i]
		if ch == "." or ch == "!" or ch == "?" or ch == "…":
			var j: int = i + 1
			if j < n and (text[j] == "\"" or text[j] == char(8221) or text[j] == "’" or text[j] == ")"):
				j += 1
			if j < n and text[j] in [" ", "\n", "\t"]:
				var summary: String = text.substr(0, j)
				if summary.count("[") != summary.count("]"):
					return -1
				return j
		i += 1
	return -1


static func lead_mark(line: String, id: String) -> String:
	"""The ⓘ a page's lead-in stands behind: set it after the heading's
	closing tag (inside a `[color=#B8860B]` heading it would defeat
	`dress_heads`). Its hover is the lead-in's words; a click opens it in
	place. Nothing On the page (the line prints, `bb_lead`)."""
	if not explanations_folded():
		return ""
	return " [url=" + NOTE_META + id + "]" + bb_hint(bb_info_glyph(18, COLOR_GOLD), line) + "[/url]"


static func bb_lead(line: String, id: String) -> String:
	"""A page's lead-in line: On the page as it was (the caller's whole old
	string, newlines and all); Folded only once its ⓘ was clicked open."""
	return line if show_note(id) else ""


static func explain_tip(button: Control, tip: String, keep: String = "") -> void:
	"""A Button whose consequence line folds: Folded, the line is its hover
	(after any tooltip it already carries, `keep`); On the page the hover is
	`keep` alone and the line prints where it did."""
	if button == null:
		return
	var parts: Array = []
	if keep != "":
		parts.append(keep)
	if explanations_folded() and clean_tip(tip) != "":
		parts.append(clean_tip(tip))
	button.tooltip_text = "\n".join(parts)


static func on_explanations_changed(callback: Callable) -> void:
	"""A page re-renders in place when the switch moves (cached data, the
	scroll kept — never a network re-fetch). Freed owners drop out."""
	if not _explanation_listeners.has(callback):
		_explanation_listeners.append(callback)


static func notify_explanations_changed() -> void:
	var live: Array = []
	for cb in _explanation_listeners:
		if (cb as Callable).is_valid():
			live.append(cb)
	_explanation_listeners = live
	for cb in live:
		(cb as Callable).call()


static func restore_label_scroll(label: RichTextLabel, value: float) -> void:
	"""A self-scrolling label's bar put back where the reader left it once its
	new text has laid out (a note toggled in place must not jump to the top)."""
	if label == null or value <= 0.0 or not label.is_inside_tree():
		return
	var tree := label.get_tree()
	await tree.process_frame
	await tree.process_frame
	if is_instance_valid(label) and label.is_inside_tree():
		label.get_v_scroll_bar().value = value


# ── Session UI-3: reading windows sized to what they hold ───────────────────
# The Dispatch and the Moniteur were 700x500 boxes on a 1600x900 screen with
# their text cut by a scroll — a still shows the cut and the readers marked
# it. A window takes a share of the view as its ceiling (`clamp_reading_share`,
# read by clamp_centered_panel), then its scroll asks for the body's height up
# to the room and the panel shrinks to its content (the Correspondence page's
# pattern, `_fit_correspondence`, made one road).
const READING_SHARE := Vector2(0.55, 0.85)
const READING_MAX := Vector2(900.0, 1000.0)
const BOOK_SHARE := Vector2(0.62, 0.85)
const BOOK_MAX := Vector2(1100.0, 1000.0)


static func set_reading_share(panel: Control, share: Vector2 = READING_SHARE,
		max_size: Vector2 = READING_MAX) -> void:
	"""Give a centred window its reading ceiling (call before clamping)."""
	if panel != null:
		panel.set_meta("clamp_reading_share", {"share": share, "max": max_size})


static func fit_reading_window(panel: Control, scroll: Control, body: Control, floor_h: float = 120.0) -> void:
	"""Size `scroll` to `body`'s height, capped at the room the clamp left,
	then shrink the panel to its content. Skipped when the panel is docked
	(the side desk) or gripped (the player's size wins). Call on open and on
	new content — never on a note toggle, or the window jumps under the
	reader's hand."""
	if panel == null or scroll == null or body == null or not panel.is_inside_tree():
		return
	if panel.has_meta("side_desk_docked") or panel.has_meta("clamp_user_size"):
		return
	var tree := panel.get_tree()
	await tree.process_frame
	await tree.process_frame
	if not (is_instance_valid(panel) and is_instance_valid(scroll) and is_instance_valid(body)):
		return
	if not panel.is_inside_tree() or panel.has_meta("side_desk_docked"):
		return
	var have: float = panel.offset_bottom - panel.offset_top
	scroll.custom_minimum_size.y = 0.0
	var others: float = panel.get_combined_minimum_size().y
	var room: float = maxf(have - others, floor_h)
	var need: float = body.get_combined_minimum_size().y + 6.0
	if need >= room:
		# A page longer than its window keeps the window's full height and a
		# scroll with no minimum of its own: the whole-line pad
		# (`keep_whole_lines`) takes its share FROM the scroll, and a minimum
		# set at the room left it nothing — the last line stood cut (the
		# frame census caught it on six Dispatch frames).
		scroll.custom_minimum_size.y = minf(floor_h, room)
		return
	scroll.custom_minimum_size.y = need
	shrink_centered_panel_to_content(panel)


# ── Row FUN, FUN-5 (December 12, 2026) — FUN4-59: the log never starts mid-sentence ──
# The command log's end of scroll fell on the start of a VISUAL line, so its
# top edge could stand inside a paragraph: "lapses as a refusal: loyalty −10
# (82 → 72); bond 0 → −20" stood at the top with its subject cut off, and a
# blind reader gave the figures to a marshal. The end of the scroll, and
# every wheel stop, now rest on the START of a paragraph (the text one
# `add_output` line holds between its newlines); a line start only where one
# paragraph alone is taller than the window. Offsets rise with the index, so
# each search is a binary one: the cost never grows with the scrollback.
const LOG_EDGE := 0.5


static func _log_first_at_or_after(count: int, offset_of: Callable, px: float) -> int:
	var lo := 0
	var hi := count
	while lo < hi:
		var mid := (lo + hi) >> 1
		if float(offset_of.call(mid)) < px - LOG_EDGE:
			lo = mid + 1
		else:
			hi = mid
	return lo


static func log_starts(label: RichTextLabel, from_px: float, to_px: float, lines: bool = false) -> Array:
	"""The offsets of the log's paragraphs — or, `lines`, its visual lines —
	that start inside [from_px, to_px], top first. The empty paragraph after
	the last newline has no line of its own (its offset is the text's
	height) and is left out."""
	var out: Array = []
	if label == null:
		return out
	var text_h := float(label.get_content_height())
	var count: int = label.get_line_count() if lines else label.get_paragraph_count()
	var offset_of := Callable(label, "get_line_offset" if lines else "get_paragraph_offset")
	var i := _log_first_at_or_after(count, offset_of, from_px)
	while i < count:
		var at := float(offset_of.call(i))
		if at > to_px + LOG_EDGE or at >= text_h - LOG_EDGE:
			break
		out.append(at)
		i += 1
	return out


static func log_end_pad(label: RichTextLabel, view_h: float) -> float:
	"""The pad under the log's text that puts the end of its scroll on the
	start of a paragraph: the paragraph the window's top edge would cut is
	left above it, whole, and the blank (shorter than that paragraph) stands
	under the newest line. When the newest paragraph alone is taller than the
	window the end is a line's start (UXR3-F3's whole line) and the log
	follows to that paragraph's start instead (`log_follow_stop`)."""
	if label == null:
		return 0.0
	var text_h := float(label.get_content_height())
	var top := text_h - view_h
	if top <= 0.0:
		return 0.0
	var starts := log_starts(label, top, text_h)
	if starts.is_empty():
		starts = log_starts(label, top, text_h, true)
	if starts.is_empty():
		return 0.0
	return maxf(0.0, float(starts[0]) - top)


static func log_follow_stop(label: RichTextLabel, view_h: float, end_px: float) -> float:
	"""Where the log stands when it follows its newest line: the end of its
	scroll, which `log_end_pad` has put on a paragraph's start — or, when the
	newest paragraph alone is taller than the window, that paragraph's start:
	its first line at the top and the rest below, read on with the wheel (a
	typed order's tall reply opens the same way, DDB-57)."""
	if label == null:
		return end_px
	var text_h := float(label.get_content_height())
	var top := text_h - view_h
	if top <= 0.0 or not log_starts(label, top, text_h).is_empty():
		return end_px
	for p in range(label.get_paragraph_count() - 1, -1, -1):
		var at := float(label.get_paragraph_offset(p))
		if at < text_h - LOG_EDGE:
			return clampf(at, 0.0, end_px)
	return end_px


static func log_wheel_stop(label: RichTextLabel, at: float, step: float, view_h: float, end_px: float) -> float:
	"""Where a wheel notch leaves the log's top edge: the paragraph start
	nearest the notch's travel (`step`, signed: up is negative), in the way
	it moves and never more than a window away — else, where a paragraph
	taller than the window stands between, the nearest line start.

	Row FUN, FUN-5 (FUN5-24): "a window" is what the window shows less the
	head over the lower stop's top line (`log_reach`), so the line a head
	covers was read whole at the stop before."""
	var target := clampf(at + step, 0.0, end_px)
	var up := step < 0.0
	var lo := maxf(target - view_h, 0.0) if up else at + LOG_EDGE
	var hi := at - LOG_EDGE if up else minf(target + view_h, end_px)
	var cands: Array = []
	for s in log_starts(label, lo, hi):
		if (up and s < at - LOG_EDGE) or (not up and s > at + LOG_EDGE):
			cands.append(float(s))
	if not up and end_px > at + LOG_EDGE:
		cands.append(end_px)
	if up and at > LOG_EDGE and lo <= LOG_EDGE:
		cands.append(0.0)
	# the stop nearest the notch's travel among those within a window of the
	# old top (none of the text between is skipped unseen); a tie goes to the
	# shorter move
	var best := -1.0
	for s in cands:
		var d := absf(float(s) - target)
		if absf(float(s) - at) > log_reach(label, at, float(s), view_h):
			continue
		if (best < 0.0 or d < absf(best - target) - LOG_EDGE
				or (d <= absf(best - target) + LOG_EDGE and absf(float(s) - at) < absf(best - at))):
			best = float(s)
	if best >= 0.0:
		return best
	var found := false
	var best_line := target
	var nearest := -1.0
	for s in log_starts(label, maxf(minf(at, target) - LOG_EDGE, 0.0), maxf(at, target) + LOG_EDGE, true):
		if (up and s < at - LOG_EDGE) or (not up and s > at + LOG_EDGE):
			if nearest < 0.0 or absf(float(s) - at) < absf(nearest - at):
				nearest = float(s)
			if absf(float(s) - at) > log_reach(label, at, float(s), view_h):
				continue
			if not found or absf(float(s) - target) < absf(best_line - target):
				best_line = float(s)
				found = true
	if not found and nearest >= 0.0:
		best_line = nearest   # a window too short for the head: one line, so a notch still moves
	return clampf(best_line, 0.0, end_px)


# ── Row FUN, FUN-5 (FUN5-24): a long paragraph keeps its start in view ──
# The press at 1600 x 900 (December 12): the log shows three lines there, so
# most of a turn's paragraphs are taller than the window, and a wheel stop
# inside one (the line start FUN4-59 keeps for them) opened the window
# mid-sentence — "orders of France. They stand with Massena." and "of
# France. The nearest host is Davout at Rhineland." on three of six stops.
# Whenever the top edge stands inside a paragraph, a head over the top line
# shows that paragraph's opening words (`main.gd` `_draw_output_head`), and
# a notch never travels farther than the lines the head leaves in view.

static func log_head_paragraph(label: RichTextLabel, at: float) -> int:
	"""The paragraph the log's top edge stands INSIDE — its start above the
	edge — or -1 when the edge stands on a paragraph's start (the scroll is
	whole pixels: within one of it), above the text or below its last line."""
	if label == null:
		return -1
	var text_h := float(label.get_content_height())
	if at <= 1.0 or at >= text_h - LOG_EDGE:
		return -1
	var count: int = label.get_paragraph_count()
	var offset_of := Callable(label, "get_paragraph_offset")
	var i := _log_first_at_or_after(count, offset_of, at - 0.5)
	if i < count and absf(float(offset_of.call(i)) - at) <= 1.0:
		return -1
	return i - 1


static func log_head_px(label: RichTextLabel, at: float) -> float:
	"""How much of the window's top the head covers when the top edge stands
	at `at`: none on a paragraph's start; else the line at the edge, whole —
	and, when the edge cuts a line, that sliver and the next line."""
	if log_head_paragraph(label, at) < 0:
		return 0.0
	var text_h := float(label.get_content_height())
	var count: int = label.get_line_count()
	var offset_of := Callable(label, "get_line_offset")
	var i := _log_first_at_or_after(count, offset_of, at + 1.0)
	if not (i > 0 and absf(float(offset_of.call(i - 1)) - at) <= 1.0):
		i += 1
	var end := float(offset_of.call(i)) if i < count else text_h
	return clampf(end - at, 0.0, maxf(text_h - at, 0.0))


static func log_reach(label: RichTextLabel, at: float, to: float, view_h: float) -> float:
	"""How far a notch may move the top edge from `at` to `to` and leave no
	line unread: the window, less the head over the lower stop's top line —
	going down the new stop's, going up the old one's."""
	return view_h - log_head_px(label, maxf(at, to)) + LOG_EDGE


# Row FUN, FUN-5 (FUN5-25): the coalition gauge's tier in words. The morning
# dispatch printed "Threat: 68/100 [Murmurs]" — a word in square brackets,
# FUN4-60's machine tag on the client's side. The name stays; what it means
# rides beside it (§227). An old payload's band ("HIGH") reads "High".
const COALITION_TIER_WORDS := {
	"Calm": "the courts are calm",
	"Tension": "the courts are uneasy",
	"Murmurs": "the courts talk of a coalition",
	"Watchful": "the courts watch, but none can join a coalition now",
	"Brewing": "a coalition is gathering against us",
	"Imminent": "a coalition is about to form against us",
	"Formed": "a coalition has formed against us",
}


static func coalition_tier_words(tier: String) -> String:
	"""The tier's name, then what it means: "Murmurs: the courts talk of a
	coalition". An empty tier reads empty."""
	var words: String = str(COALITION_TIER_WORDS.get(tier, ""))
	if words == "":
		return tier.capitalize()
	return tier + ": " + words


# Row FUN, FUN-5 (FUN5-27): a battle row that is the OTHER side's — its square,
# the guns firing in for it — names its owner on Berthier's Attack / Defence
# line, as the Why line does (FUN5-23). The press read "Attack: Murat (Bold
# nature +15%, Square formation (vs cavalry) -40%)": the enemy's square on
# Murat's own line, with no owner.
const BATTLE_ROWS_OF_THE_OTHER_SIDE := {
	"square formation (vs cavalry)": "{who}'s square vs cavalry",
	"square formation (vs artillery)": "{who}'s packed square, a target for guns",
	"artillery overwatch": "guns firing in for {who} from next door",
}


static func battle_row_label(label: String, other_side: String) -> String:
	"""A modifier row's label for one side's line: the other side's rows
	named with `other_side`'s name, every other row as it came."""
	var owned: String = str(BATTLE_ROWS_OF_THE_OTHER_SIDE.get(label.strip_edges().to_lower(), ""))
	return owned.format({"who": other_side}) if owned != "" else label


static func fit_words(font: Font, font_size: int, text: String, width: float) -> String:
	"""`text` cut after the last word that fits `width`, an ellipsis after
	the cut (the whole text when it fits)."""
	if font == null or font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x <= width:
		return text
	var out := ""
	for word in text.split(" ", false):
		var longer: String = (out + " " + word) if out != "" else word
		if font.get_string_size(longer + " …", HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x > width:
			break
		out = longer
	return (out + " …") if out != "" else "…"
