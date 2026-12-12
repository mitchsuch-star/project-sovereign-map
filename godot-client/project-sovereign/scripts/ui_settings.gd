extends RefCounted
class_name UiSettings

# =============================================================================
# PROJECT SOVEREIGN — UI Settings persistence (UI-2 / DEF-13 fold)
# =============================================================================
# Single source of truth for the user-adjustable display preferences added in
# the UI Visual Foundation Sweep, Session U2 (+ U2c: Global Text Size):
#   • the command window's footprint (drag-resize grip)   → terminal/width,height
#   • the global interface / text scale                   → display/ui_scale
#     — driven by BOTH the pause-menu "Interface Scale" slider AND the command
#       window's "Text Size" +/- buttons (they share this one value, so a bump
#       from either surface scales the terminal, every ledger, AND every pop-up;
#       the map is kept crisp by the renderer's native-resolution compensation).
#
# U2c retired the old *terminal-only* text scale (`terminal/scale`, the former
# A− / A+): it multiplied font-size overrides inside the command window alone and
# never reached the CanvasLayer pop-ups the player actually asked to enlarge.
# The one global `display/ui_scale` (`content_scale_factor`) supersedes it and
# scales the whole GUI uniformly, so there is now a single text-size source.
#
# Backed by a ConfigFile at `user://ui_settings.cfg`. Every setter writes
# through immediately (the file is a handful of scalars). Values are clamped to
# their published ranges on read AND write, so a hand-edited or corrupt config
# can never push the UI into an unusable geometry.
#
# Display-only (Golden Rule 6): nothing here touches game state or serialization.
# =============================================================================

const PATH := "user://ui_settings.cfg"

# --- Command-window footprint (logical px; drag-resize grip) ---
const DEFAULT_TERMINAL_WIDTH := 400.0
const DEFAULT_TERMINAL_HEIGHT := 270.0
const MIN_TERMINAL_WIDTH := 300.0
const MAX_TERMINAL_WIDTH := 1000.0
const MIN_TERMINAL_HEIGHT := 180.0
const MAX_TERMINAL_HEIGHT := 900.0

# --- Global interface / text scale (content_scale_factor) ---
# Driven by the pause-menu slider (fine 0.05 steps) AND the command-window
# "Text Size" +/- buttons (coarser BUTTON_STEP so one click is a visible jump).
# UXR-1 (October 9, 2026): the DEFAULT is no longer a number — it is DERIVED
# from the screen the game boots on (`derive_default_ui_scale`), and the cap
# rose 2.0 → 3.0 for 4K-and-up panels. DEFAULT_UI_SCALE stays as the floor the
# derivation can never go under and the value a headless run (no screen) gets.
const DEFAULT_UI_SCALE := 1.0
const MIN_UI_SCALE := 0.75
const MAX_UI_SCALE := 3.0
const UI_SCALE_STEP := 0.05
const UI_SCALE_BUTTON_STEP := 0.1
# The derivation's own terms (the Python twin lives in
# tools/uxr0_readability_report.py `derive_ui_scale`; a test pins the two on
# a table — change both or neither):
#   d = dpi / 96                 the Windows scaling the player chose
#   h = height / 1080            1.0 at 1080p, 1.33 at 1440p, 2.0 at 2160p
#   s = max(d, (d + h) / 2)      never below the player's own scaling
#   +0.45 when width/height ≥ 3.0 (a 32:9 panel is sat further from; a 21:9
#   at 2.39 is a 27-inch's distance and gets no bonus). Session UI-2 raised it
#   from 0.25: at 5120x1440 the HUD read small against the screen (the user's
#   word); 1.60 gives a 3200x900 logical view, the 1600x900 layout 14 % larger.
#   clamp [1.0, 3.0], rounded to 0.05
const DERIVE_FLOOR := 1.0
const ULTRA_WIDE_ASPECT := 3.0
# Session UI-4 (November 12, 2026): 0.45 -> 0.65 — the three interim readers: the
# 32:9 HUD "tiny and stranded at the edges", "scale the HUD up on ultrawide"
# (5120 x 1440 derives 1.80, logical 2844 x 800; the slider still sets any size).
const ULTRA_WIDE_BONUS := 0.65

static var _cfg: ConfigFile = null
# UXR-0 (October 9, 2026): the capture harnesses shim `_cfg` onto an in-memory
# ConfigFile so the player's stored settings are never READ — but every setter
# still `save()`d that in-memory file over the player's real one, which is why
# no harness could ever call a setter, and why a scene that writes a setting
# in its own `_ready` (the auto-derived scale, the first-run card) could not be
# shot. `_persist = false` keeps every write in memory. Set ONLY by harnesses.
static var _persist := true


static func _config() -> ConfigFile:
	if _cfg == null:
		_cfg = ConfigFile.new()
		# A missing/unreadable file leaves an empty ConfigFile → pure defaults.
		_cfg.load(PATH)
	return _cfg


static func _save() -> void:
	if _persist:
		_config().save(PATH)


static func _read_num(section: String, key: String, default: float) -> float:
	return float(_config().get_value(section, key, default))


static func _write_num(section: String, key: String, value: float) -> void:
	_config().set_value(section, key, value)
	_save()


static func harness_active() -> bool:
	"""True under a capture / driven harness (which sets `_persist` false):
	the one thing such a run must never do is move or resize the OS window
	it was parked in (`Utils.apply_window_settings` checks this)."""
	return not _persist


# --- Terminal footprint ---
# UXR-1b (October 9, 2026): the DEFAULT footprint is no longer the 400x270 a
# 24-inch monitor wanted — with nothing stored, main.gd sizes the command
# window as a FRACTION of its logical viewport (`_default_terminal_size`,
# TERMINAL_WIDTH_FRACTION / TERMINAL_HEIGHT_FRACTION inside the published
# min/max). The constants below are the floor of that default and the value
# a caller with no viewport gets.
const TERMINAL_WIDTH_FRACTION := 0.28
const TERMINAL_HEIGHT_FRACTION := 0.32


# --- Panel sizes (UXR-2 "the layout law", October 12, 2026) ---
# Every gripped surface's remembered size, in LOGICAL px (like the terminal's,
# so a panel and its text scale together with the Interface Scale), one
# section per surface with `width` / `height` keys — `[terminal]` is the
# command window's own section, byte-identical to its pre-UXR-2 format. A
# closed table: name → [min, max]. The min is the floor a grip cannot drag
# under (the panel's own content minimum floors it further at drag time);
# the max only guards a hand-edited file — the clamp caps every panel to the
# live viewport anyway. The keys are the top bar's screen names.
const PANEL_LIMITS := {
	"terminal": [Vector2(MIN_TERMINAL_WIDTH, MIN_TERMINAL_HEIGHT), Vector2(MAX_TERMINAL_WIDTH, MAX_TERMINAL_HEIGHT)],
	"war_status": [Vector2(150, 60), Vector2(800, 1400)],
	"ledger": [Vector2(640, 360), Vector2(8192, 8192)],
	"diplomatic_ledger": [Vector2(680, 360), Vector2(8192, 8192)],
	"generals": [Vector2(560, 360), Vector2(8192, 8192)],
	"dispatch": [Vector2(480, 320), Vector2(8192, 8192)],
	"event_log": [Vector2(480, 320), Vector2(8192, 8192)],
	"gazette": [Vector2(480, 320), Vector2(8192, 8192)],
	# S14G-22 (Pre-Deploy S14h part 2): the Cabinet (the diplomacy wizard, a
	# modal at layer 110) is clamped AND gripped - the key its grip stores by.
	"cabinet": [Vector2(480, 320), Vector2(8192, 8192)],
}


static func panel_min(panel_name: String) -> Vector2:
	return (PANEL_LIMITS[panel_name][0] if PANEL_LIMITS.has(panel_name) else Vector2.ZERO)


static func panel_max(panel_name: String) -> Vector2:
	return (PANEL_LIMITS[panel_name][1] if PANEL_LIMITS.has(panel_name) else Vector2(4096, 4096))


static func has_panel_size(panel_name: String) -> bool:
	return PANEL_LIMITS.has(panel_name) \
			and _config().has_section_key(panel_name, "width") \
			and _config().has_section_key(panel_name, "height")


static func get_panel_size(panel_name: String, fallback: Vector2) -> Vector2:
	"""The stored size clamped to the table's range, or `fallback` when none."""
	if not has_panel_size(panel_name):
		return fallback
	var lo := panel_min(panel_name)
	var hi := panel_max(panel_name)
	return Vector2(
		clampf(_read_num(panel_name, "width", fallback.x), lo.x, hi.x),
		clampf(_read_num(panel_name, "height", fallback.y), lo.y, hi.y))


static func set_panel_size(panel_name: String, panel_size: Vector2) -> void:
	if not PANEL_LIMITS.has(panel_name):
		return
	var lo := panel_min(panel_name)
	var hi := panel_max(panel_name)
	_config().set_value(panel_name, "width", clampf(panel_size.x, lo.x, hi.x))
	_config().set_value(panel_name, "height", clampf(panel_size.y, lo.y, hi.y))
	_save()


static func clear_panel_size(panel_name: String) -> void:
	for key in ["width", "height"]:
		if _config().has_section_key(panel_name, key):
			_config().erase_section_key(panel_name, key)
	_save()


static func clear_all_panel_sizes() -> void:
	"""Reset layout: every gripped surface back to its authored / fractional size."""
	for panel_name in PANEL_LIMITS:
		for key in ["width", "height"]:
			if _config().has_section_key(panel_name, key):
				_config().erase_section_key(panel_name, key)
	_save()


static func has_terminal_size() -> bool:
	return has_panel_size("terminal")


static func get_terminal_width() -> float:
	return clampf(_read_num("terminal", "width", DEFAULT_TERMINAL_WIDTH),
			MIN_TERMINAL_WIDTH, MAX_TERMINAL_WIDTH)


static func get_terminal_height() -> float:
	return clampf(_read_num("terminal", "height", DEFAULT_TERMINAL_HEIGHT),
			MIN_TERMINAL_HEIGHT, MAX_TERMINAL_HEIGHT)


static func set_terminal_size(width: float, height: float) -> void:
	# UXR-2: the command window is one row of the panel store (same keys,
	# same clampf to MIN/MAX_TERMINAL_* via PANEL_LIMITS, one save not two).
	set_panel_size("terminal", Vector2(width, height))


static func clear_terminal_size() -> void:
	"""Back to the viewport-fraction default (Reset layout / the grip's double-click)."""
	clear_panel_size("terminal")


static func default_terminal_size(viewport: Vector2) -> Vector2:
	"""The footprint a fresh install gets on THIS viewport (logical px)."""
	if viewport.x <= 0.0 or viewport.y <= 0.0:
		return Vector2(DEFAULT_TERMINAL_WIDTH, DEFAULT_TERMINAL_HEIGHT)
	return Vector2(
		clampf(viewport.x * TERMINAL_WIDTH_FRACTION, DEFAULT_TERMINAL_WIDTH, MAX_TERMINAL_WIDTH),
		clampf(viewport.y * TERMINAL_HEIGHT_FRACTION, DEFAULT_TERMINAL_HEIGHT, MAX_TERMINAL_HEIGHT))


# --- Window mode and size (UXR-1b: Settings → DISPLAY) ---
# "maximized" is the project's own boot (project.godot window/size/mode=2) and
# the default; the other three are applied by Utils.apply_window_settings at
# the menu's boot and on change. The size applies to "windowed" only.
const WINDOW_MODES := ["maximized", "fullscreen", "borderless", "windowed"]
const DEFAULT_WINDOW_MODE := "maximized"
const WINDOW_SIZES := ["native", "3440x1440", "2560x1440", "1920x1080"]
const DEFAULT_WINDOW_SIZE := "native"


static func get_window_mode() -> String:
	var mode := str(_config().get_value("display", "window_mode", DEFAULT_WINDOW_MODE))
	return mode if mode in WINDOW_MODES else DEFAULT_WINDOW_MODE


static func set_window_mode(mode: String) -> void:
	_config().set_value("display", "window_mode", mode if mode in WINDOW_MODES else DEFAULT_WINDOW_MODE)
	_save()


static func get_window_size() -> String:
	var size := str(_config().get_value("display", "window_size", DEFAULT_WINDOW_SIZE))
	return size if size in WINDOW_SIZES else DEFAULT_WINDOW_SIZE


static func set_window_size(size: String) -> void:
	_config().set_value("display", "window_size", size if size in WINDOW_SIZES else DEFAULT_WINDOW_SIZE)
	_save()


# --- Body text face (UXR-1b: Settings → INTERFACE) ---
# "garamond" is the July design (EB Garamond, x-height 0.44 em); "plain" swaps
# the theme's body faces for Source Sans 3 (OFL, shipped) — 0.49 em at the same
# size — through Utils.apply_body_font. Headings (Cinzel), the menu's own faces
# and the map's labels are untouched.
const BODY_FONTS := ["garamond", "plain"]
const DEFAULT_BODY_FONT := "garamond"


static func get_body_font() -> String:
	var face := str(_config().get_value("display", "body_font", DEFAULT_BODY_FONT))
	return face if face in BODY_FONTS else DEFAULT_BODY_FONT


static func set_body_font(face: String) -> void:
	_config().set_value("display", "body_font", face if face in BODY_FONTS else DEFAULT_BODY_FONT)
	_save()


# --- Text size (UXR-D1, Pre-Deploy S9b: Settings → INTERFACE) ---
# A multiplier on the THEME's named type sizes alone (Utils.apply_text_size):
# Caption 14, the theme's 16, BodyLarge 17 … DisplayTitleLarge 30 all scale
# together; no panel rect, no Interface Scale, no raw override moves. On an
# ultra-wide the panels have room and the type is the problem — this grows
# the type without growing the chrome. Never under 1.0: below it the theme's
# own sizes would read RED by the readability floor's rule.
# Session UI-4 (November 12, 2026): the game ships at 115 % — the user's
# ruling on the blind readers' first reason for 7 ("small body type"): body
# 16 → 18 px, captions 14 → 16, the ladder in step. 100 % stays a choice.
const DEFAULT_TEXT_SIZE := 1.15
const MIN_TEXT_SIZE := 1.0
const MAX_TEXT_SIZE := 1.75
const TEXT_SIZE_STEP := 0.05


static func get_text_size() -> float:
	return clampf(_read_num("display", "text_size", DEFAULT_TEXT_SIZE), MIN_TEXT_SIZE, MAX_TEXT_SIZE)


static func set_text_size(value: float) -> void:
	_write_num("display", "text_size", clampf(snappedf(value, TEXT_SIZE_STEP), MIN_TEXT_SIZE, MAX_TEXT_SIZE))


# --- High contrast (UXR-D2, Pre-Deploy S9b: Settings → INTERFACE) ---
# Every dim-grey text class raised at least one step of the dim ladder, and
# none left under the step that reads 4.5 : 1 on the game's panels (this hex,
# the old COLOR_INFO) — Utils.apply_contrast holds the ladder. A preference
# like the body face: Reset layout keeps it.
const HIGH_CONTRAST_FLOOR_HEX := "a0a0a8"


static func get_high_contrast() -> bool:
	return bool(_config().get_value("display", "high_contrast", false))


static func set_high_contrast(on: bool) -> void:
	_config().set_value("display", "high_contrast", on)
	_save()


# --- Reduce motion (Session UI-2, November 11, 2026: Settings → INTERFACE) ---
# Screens and popups open with a 160 ms fade (Utils.motion_open); this turns
# it off. A preference like High contrast: Reset layout keeps it.
static func get_reduce_motion() -> bool:
	return bool(_config().get_value("display", "reduce_motion", false))


static func set_reduce_motion(on: bool) -> void:
	_config().set_value("display", "reduce_motion", on)
	_save()


# --- HUD width (UXR-D3, Pre-Deploy S9b: Settings → DISPLAY) ---
# "full" spreads the HUD to the viewport's edges (the default, as ever);
# "centred" confines the command window, the notice rail, the top bar's two
# clusters, the war HUD and the map controls to a central band
# HUD_BAND_WIDTH logical px wide — on a 32:9 panel they sat 4,300–5,000 px
# apart. The map stays full-bleed. A viewport no wider than the band reads
# as Full (Utils.hud_band).
# Session UI-2 (November 11, 2026): "auto", the new default, is Full on an
# ordinary screen and a 16:9 SAFE ZONE about the centre on a very wide one
# (SAFE_ZONE_ASPECT and wider: 32:9, 32:10) — the HUD frames the map as it
# does on a 16:9 screen instead of standing in the far corners (the blind
# readers' ultrawide frame). "centred" keeps its fixed band.
# Session UI-4 (November 12, 2026), the user's "Screen edges": once the map
# fills a very wide view (Session UI-3's "fill"), Auto stands the HUD at the
# screen's edges — the panels keep the sizes they had in the zone
# (Utils.hud_size_room), only their anchors move. With the map showing the
# whole sheet, Auto keeps the zone (the sheet sits in the middle, the panels
# frame it). "16:9" keeps the zone whatever the map does.
const HUD_WIDTHS := ["auto", "full", "16:9", "centred"]
const DEFAULT_HUD_WIDTH := "auto"
const HUD_BAND_WIDTH := 2560.0
const SAFE_ZONE_ASPECT := 2.6
# Session UI-6 (November 13, 2026): Auto on a very wide view with the map
# filling the width frames the map with two FULL-HEIGHT columns (Utils
# hud_columns) — the command desk at the left, the notice rail and the war
# list at the right; the map's room is the gap between them. Each column is a
# fraction of the view between a floor and a ceiling (logical px): on the
# user's 5120 x 1440 panel (2844 x 800 at 1.80) 483 and 426. "Full" keeps
# UI-4's corners, "16:9" and "Centred" their bands; Reset layout restores Auto.
const COLUMN_LEFT_FRACTION := 0.17
const COLUMN_LEFT_MIN := 420.0
const COLUMN_LEFT_MAX := 560.0
const COLUMN_RIGHT_FRACTION := 0.15
const COLUMN_RIGHT_MIN := 380.0
const COLUMN_RIGHT_MAX := 480.0


static func get_hud_width() -> String:
	var width := str(_config().get_value("display", "hud_width", DEFAULT_HUD_WIDTH))
	return width if width in HUD_WIDTHS else DEFAULT_HUD_WIDTH


static func set_hud_width(width: String) -> void:
	_config().set_value("display", "hud_width", width if width in HUD_WIDTHS else DEFAULT_HUD_WIDTH)
	_save()


# --- Explanations (Session UI-3, November 12, 2026: Settings → INTERFACE) ---
# The user's ruling at the session's head: "Fold, a switch restores." Folded,
# a page's lead-in stands behind an ⓘ, what a control does is its tooltip and
# long counsel opens from its first sentence (Utils.show_note); "page" prints
# every word on the face exactly as before — byte for byte. A preference like
# High contrast: Reset layout keeps it.
const EXPLANATIONS := ["folded", "page"]
const DEFAULT_EXPLANATIONS := "folded"


static func get_explanations() -> String:
	var mode := str(_config().get_value("display", "explanations", DEFAULT_EXPLANATIONS))
	return mode if mode in EXPLANATIONS else DEFAULT_EXPLANATIONS


static func set_explanations(mode: String) -> void:
	_config().set_value("display", "explanations", mode if mode in EXPLANATIONS else DEFAULT_EXPLANATIONS)
	_save()


# --- Battle scenes (row BA, BA-1, November 14, 2026: Settings → INTERFACE) ---
# The user's ruling: "Great ones in full" — a great or dramatic battle plays
# its acts in full and another significant battle plays a brief form; this
# switch is the player's own say. "acts" follows the battle (the default),
# "brief" plays every battle's brief form, "final" opens the settled frame at
# once (Replay still plays it). A preference like Explanations: Reset layout
# keeps it.
const BATTLE_SCENES := ["acts", "brief", "final"]
const DEFAULT_BATTLE_SCENES := "acts"


static func get_battle_scenes() -> String:
	var mode := str(_config().get_value("display", "battle_scenes", DEFAULT_BATTLE_SCENES))
	return mode if mode in BATTLE_SCENES else DEFAULT_BATTLE_SCENES


static func set_battle_scenes(mode: String) -> void:
	_config().set_value("display", "battle_scenes", mode if mode in BATTLE_SCENES else DEFAULT_BATTLE_SCENES)
	_save()


# --- Battle speed (row BA, BA-5, November 17, 2026: Settings → INTERFACE) ---
# The user's tick at BA-5's gate — "Speed for the acts": a battle's acts play at
# their own pace ("x1", the default) or twice as fast ("x2"). The same switch
# stands on the battle's table beside the skip hint while the acts play, and a
# press there writes this (through the tableau: the acts' helper writes no
# setting). A preference like Battle scenes: Reset layout keeps it.
const BATTLE_SPEEDS := ["x1", "x2"]
const DEFAULT_BATTLE_SPEED := "x1"
const BATTLE_SPEED_FACTORS := {"x1": 1.0, "x2": 2.0}


static func get_battle_speed() -> String:
	var speed := str(_config().get_value("display", "battle_speed", DEFAULT_BATTLE_SPEED))
	return speed if speed in BATTLE_SPEEDS else DEFAULT_BATTLE_SPEED


static func set_battle_speed(speed: String) -> void:
	_config().set_value("display", "battle_speed", speed if speed in BATTLE_SPEEDS else DEFAULT_BATTLE_SPEED)
	_save()


# --- The very wide screen (Session UI-3, November 12, 2026: Settings → DISPLAY) ---
# On a view SAFE_ZONE_ASPECT or wider (32:9, 32:10) the map's 16:10 sheet
# covered 45 % of the width and the desk the rest — the blind readers' wasted
# width. "fill" (the default) opens the map filling the width, ⌂ toggling to
# the whole sheet; "sheet" opens the whole sheet as before. Ordinary screens
# never see the difference. A layout default: Reset layout restores it.
const WIDE_MAPS := ["fill", "sheet"]
const DEFAULT_WIDE_MAP := "fill"


static func get_wide_map() -> String:
	var mode := str(_config().get_value("display", "wide_map", DEFAULT_WIDE_MAP))
	return mode if mode in WIDE_MAPS else DEFAULT_WIDE_MAP


static func set_wide_map(mode: String) -> void:
	_config().set_value("display", "wide_map", mode if mode in WIDE_MAPS else DEFAULT_WIDE_MAP)
	_save()


static func reset_layout() -> void:
	"""Settings → Reset layout: the scale back to the derivation, the text
	size to 100 %, the HUD to Full, the command window back to its viewport
	fraction, the window back to the project's maximized boot. Sound, the
	key, the School's latch stay."""
	set_ui_scale_auto()
	set_text_size(DEFAULT_TEXT_SIZE)
	set_hud_width(DEFAULT_HUD_WIDTH)
	# Session UI-3: the very wide screen's map view is a layout default.
	set_wide_map(DEFAULT_WIDE_MAP)
	clear_terminal_size()
	# UXR-2: every gripped screen's remembered size too.
	clear_all_panel_sizes()
	set_window_mode(DEFAULT_WINDOW_MODE)
	set_window_size(DEFAULT_WINDOW_SIZE)


# --- Global interface / text scale ---
static func get_ui_scale() -> float:
	# No stored value → the screen's own derived scale (never the flat 1.0 a
	# 24-inch monitor wanted), so every road into the game agrees with the
	# menu that boots first. A stored value, auto or chosen, is read as is.
	if not _config().has_section_key("display", "ui_scale"):
		return derive_default_ui_scale()
	return clampf(_read_num("display", "ui_scale", DEFAULT_UI_SCALE),
			MIN_UI_SCALE, MAX_UI_SCALE)


static func set_ui_scale(scale: float) -> void:
	# A scale the player CHOSE — the slider, the +/- buttons, the first-run
	# card's "Looks right" — is never overwritten by a later derivation.
	_config().set_value("display", "ui_scale", clampf(scale, MIN_UI_SCALE, MAX_UI_SCALE))
	_config().set_value("display", "ui_scale_auto", false)
	_save()


static func is_ui_scale_auto() -> bool:
	"""True while the stored scale is the derivation's (or none is stored):
	a monitor change re-derives it; a chosen scale stays."""
	if not _config().has_section_key("display", "ui_scale"):
		return true
	return bool(_config().get_value("display", "ui_scale_auto", false))


static func resolve_ui_scale_at_boot() -> float:
	"""The main menu's boot call: derive the scale for THIS screen when none
	is stored or the stored one was auto, write it tagged auto, and return
	what the game should draw at. A chosen scale is returned untouched."""
	if is_ui_scale_auto():
		var derived := derive_default_ui_scale()
		_config().set_value("display", "ui_scale", derived)
		_config().set_value("display", "ui_scale_auto", true)
		_save()
		return derived
	return get_ui_scale()


static func set_ui_scale_auto() -> void:
	"""Reset layout / 'size for this screen': back to the derivation."""
	_config().set_value("display", "ui_scale", derive_default_ui_scale())
	_config().set_value("display", "ui_scale_auto", true)
	_save()


static func derive_default_ui_scale() -> float:
	"""The Interface Scale a player at this screen would have (the terms are
	documented at the constants). Reads the window's screen; a headless run
	(no screen, size 0) gets DEFAULT_UI_SCALE."""
	var screen := DisplayServer.window_get_current_screen()
	var size := DisplayServer.screen_get_size(screen)
	var dpi := float(DisplayServer.screen_get_dpi(screen))
	return derive_ui_scale_for(size.x, size.y, dpi)


static func derive_ui_scale_for(width: int, height: int, dpi: float) -> float:
	if width <= 0 or height <= 0:
		return DEFAULT_UI_SCALE
	var d := maxf(dpi, 1.0) / 96.0
	var h := float(height) / 1080.0
	var s := maxf(d, (d + h) / 2.0)
	if float(width) / float(height) >= ULTRA_WIDE_ASPECT:
		s += ULTRA_WIDE_BONUS
	s = clampf(s, DERIVE_FLOOR, MAX_UI_SCALE)
	return snappedf(s, UI_SCALE_STEP)


# --- The first-run sizing card's latch (UXR-1) ---
static func get_scale_acknowledged() -> bool:
	return bool(_config().get_value("display", "scale_acknowledged", false))


static func set_scale_acknowledged(done: bool) -> void:
	_config().set_value("display", "scale_acknowledged", done)
	_save()


# --- Battle sound effects (BD: the diorama's cannon thud + drum sting) ---
# The game's first audio — one boolean, honoured by every diorama sound call.
static func get_battle_sfx() -> bool:
	return bool(_config().get_value("audio", "battle_sfx", true))


static func set_battle_sfx(enabled: bool) -> void:
	_config().set_value("audio", "battle_sfx", enabled)
	_save()


# --- POSITION 7: the School of War completion/skip latch ---
# Per-machine is ACCEPTED for "don't re-open the tutor": the in-campaign step
# is DERIVED from game_state.turn, never stored here.
# S14d part 2: one latch PER LESSON. The Danube keeps its original key
# ("tutorial", "done") byte-for-byte; every other lesson has its own.
static func _tutorial_done_key(lesson: String) -> String:
	return "done" if lesson == "tutorial" else "done_" + lesson


static func get_tutorial_done(lesson: String = "tutorial") -> bool:
	return bool(_config().get_value("tutorial", _tutorial_done_key(lesson), false))


static func set_tutorial_done(done: bool, lesson: String = "tutorial") -> void:
	_config().set_value("tutorial", _tutorial_done_key(lesson), done)
	_save()


# --- C1 (the release build): the once-ever keyless Smarter Parsing hint ---
# Per-machine, like the School's latch: Berthier's line is said on the first
# keyless campaign start and never again (reactive-but-discoverable, never a
# nag; the line itself lives in main.gd `_maybe_print_parser_hint`).
static func get_parser_hint_seen() -> bool:
	return bool(_config().get_value("parser", "hint_seen", false))


static func set_parser_hint_seen(seen: bool) -> void:
	_config().set_value("parser", "hint_seen", seen)
	_save()


# --- Bus volumes (Music & Sound Core: Master / Music / SFX / UI) ---
# Linear 0..1, applied by AudioManager (linear→dB); pause-menu sliders write here.
const AUDIO_VOLUME_DEFAULTS := {
	"Master": 1.0,
	"Music": 0.55,
	"SFX": 0.9,
	"UI": 0.65,
	# Session UI-5 (November 12, 2026): the fifth bus — every bed (the study's
	# fire and clock, the wind, the season, the battle and sea beds) rides it.
	"Ambience": 0.7,
}

# --- Session UI-5 (November 12, 2026): the sound's behaviour ---
# Each one switch in Settings → SOUND; each default is the plan's decision
# (docs/MUSIC_SOUND_SPEC.md §6). "quiet" lowers the game 12 dB while its
# window is in the background; "mute" silences it; "play" leaves it be.
const BACKGROUND_AUDIO_MODES := ["play", "quiet", "mute"]
const DEFAULT_BACKGROUND_AUDIO := "quiet"


static func get_hover_sfx() -> bool:
	return bool(_config().get_value("audio", "hover_sfx", true))


static func set_hover_sfx(on: bool) -> void:
	_config().set_value("audio", "hover_sfx", on)
	_save()


static func get_typing_sfx() -> bool:
	return bool(_config().get_value("audio", "typing_sfx", true))


static func set_typing_sfx(on: bool) -> void:
	_config().set_value("audio", "typing_sfx", on)
	_save()


static func get_music_rests() -> bool:
	return bool(_config().get_value("audio", "music_rests", true))


static func set_music_rests(on: bool) -> void:
	_config().set_value("audio", "music_rests", on)
	_save()


static func get_background_audio() -> String:
	var mode := str(_config().get_value("audio", "background", DEFAULT_BACKGROUND_AUDIO))
	return mode if mode in BACKGROUND_AUDIO_MODES else DEFAULT_BACKGROUND_AUDIO


static func set_background_audio(mode: String) -> void:
	if mode in BACKGROUND_AUDIO_MODES:
		_config().set_value("audio", "background", mode)
		_save()


# --- Session UI-5: the End Turn gate names the corps without orders ---
static func get_idle_warning() -> bool:
	# A driven harness (its settings in memory: `harness_active`) plays the
	# scripted day it was written for — one End Turn ends it — so the gate's
	# idle-corps clause is off there unless the harness switches it on. A
	# player's default is ON (the plan's decision 9).
	return bool(_config().get_value("orders", "idle_warning", not harness_active()))


static func set_idle_warning(on: bool) -> void:
	_config().set_value("orders", "idle_warning", on)
	_save()


# --- Session UI-6 (November 13, 2026): the next idle marshal after an order ---
# Settings → ORDERS (the plan's N4): after a card verb, a gesture order or a
# confirm-card send that began from a selection, the next idle marshal is
# selected and the camera eases to him; off, the same marshal is selected
# again. Never after a typed line.
#
# Row PW (November 18, 2026 — the first playtest: "everything feels convoluted
# and opaque and disconnected"): the default is OFF. On, every order's answer
# took the selection AND the camera to another corps — the player never saw
# the order he had just given carried out, and with one click sending a move
# the next click on the map would have commanded a different marshal than the
# one he had been ordering. The switch stays for the player who wants the
# round of the corps; an order sent with no card keeps its man whatever it
# says (`main.gd _pw_send_and_keep_him`).
static func get_next_marshal_after_order() -> bool:
	return bool(_config().get_value("orders", "next_marshal_after_order", false))


static func set_next_marshal_after_order(on: bool) -> void:
	_config().set_value("orders", "next_marshal_after_order", on)
	_save()


# --- Row PW (November 18, 2026 — the first playtest): ask before every order? ---
# Settings → ORDERS. The player: "clicking on genral and sending them somewhere
# is bad ux" — every click order opened a card that had to be sent. Off (a
# player's default): with a marshal selected, a click on a province SENDS a
# plain move or march at once (the tag by the cursor has said its price and
# what it does); the card opens only where the backend's quote says to ask
# (`confirm`: an attack, a refusal, a road that meets a corps, a province he
# would enter without taking). On: the card opens for every order, as before.
# A driven harness keeps the card (its scripts press Send), like the settings
# above; a player's default is OFF.
static func get_confirm_every_order() -> bool:
	return bool(_config().get_value("orders", "confirm_every_order", harness_active()))


static func set_confirm_every_order(on: bool) -> void:
	_config().set_value("orders", "confirm_every_order", on)
	_save()


# --- Row PW part 2 (November 18, 2026): the enemy's moves on the map ---
# Settings → ORDERS. On (a player's default): after End Turn the map SHOWS the
# turn before the report opens — the pieces march, the provinces that changed
# hands take their colour, a plaque names what is the player's business
# (`main.gd::_pw_play_then_report`); any press skips it. Off: the report opens
# at once, as before. A driven capture harness keeps it off (its scripts read
# the report the moment the turn ends), and Reduce motion turns it off too.
static func get_play_enemy_moves() -> bool:
	return bool(_config().get_value("orders", "play_enemy_moves", not harness_active()))


static func set_play_enemy_moves(on: bool) -> void:
	_config().set_value("orders", "play_enemy_moves", on)
	_save()


# --- Row FUN, FUN-4 (December 8, 2026): systems wake when they matter ---
# A system's lines on the surfaces seen every turn (the top bar's chips, the
# notice rail, the strip of what is coming) wait until it first touches France
# (`backend/game_logic/wake.py`) and appear with one line saying what woke. On:
# every system shows from the first turn. A client preference — the campaign's
# own record of what woke is untouched.
static func get_show_every_system() -> bool:
	return bool(_config().get_value("orders", "show_every_system", false))


static func set_show_every_system(on: bool) -> void:
	_config().set_value("orders", "show_every_system", on)
	_save()


# --- Row PW: the order's card rises once, on its quote ---
# A player's card waits the moment its quote takes (`main.gd _open_order_card`:
# it used to rise on a placeholder and lay itself out again when the quote
# came — one of the windows that "bobble"). A driven harness HOLDS each quote
# until its script answers it and reads the card in between, so there the
# card rises at once on the placeholder, as it always did. No Settings row:
# it is not a choice a player needs.
static func get_card_waits_for_quote() -> bool:
	return bool(_config().get_value("orders", "card_waits_for_quote", not harness_active()))


# --- Session UI-6: the readback line above the command line ---
# Settings → DISPLAY (the plan's N6): while the player types, one line says
# what the order will do ("▸ Ney · attack Mack (Bavaria) · 1 action") — read
# from the backend's parse preview, never sent. A driven harness types its
# own lines and reads its own frames: off there unless it switches it on
# (`harness_active`); a player's default is ON.
static func get_readback() -> bool:
	return bool(_config().get_value("display", "readback", not harness_active()))


static func set_readback(on: bool) -> void:
	_config().set_value("display", "readback", on)
	_save()


# --- Session UI-5: colour vision (Settings → DISPLAY, Accessibility) ---
# "red_green" re-tones the semantic red/green (results, stability, trust,
# battle lines, the war score, the top bar's deltas) to orange/blue at the
# sinks (Utils.cv / cv_hex), the High-contrast precedent — no const moves.
const COLOUR_VISIONS := ["standard", "red_green"]
const DEFAULT_COLOUR_VISION := "standard"


static func get_colour_vision() -> String:
	var mode := str(_config().get_value("display", "colour_vision", DEFAULT_COLOUR_VISION))
	return mode if mode in COLOUR_VISIONS else DEFAULT_COLOUR_VISION


static func set_colour_vision(mode: String) -> void:
	if mode in COLOUR_VISIONS:
		_config().set_value("display", "colour_vision", mode)
		_save()


# --- Session UI-5: how long a hover waits before its tooltip ---
const TOOLTIP_DELAYS := ["instant", "short", "normal", "long"]
const TOOLTIP_DELAY_SECONDS := {"instant": 0.05, "short": 0.3, "normal": 0.5, "long": 0.9}
const DEFAULT_TOOLTIP_DELAY := "short"


static func get_tooltip_delay() -> String:
	var mode := str(_config().get_value("display", "tooltip_delay", DEFAULT_TOOLTIP_DELAY))
	return mode if mode in TOOLTIP_DELAYS else DEFAULT_TOOLTIP_DELAY


static func get_tooltip_delay_seconds() -> float:
	return float(TOOLTIP_DELAY_SECONDS.get(get_tooltip_delay(), 0.3))


static func set_tooltip_delay(mode: String) -> void:
	if mode in TOOLTIP_DELAYS:
		_config().set_value("display", "tooltip_delay", mode)
		_save()


# --- Session UI-5: the map scrolls when the cursor rests on a screen edge ---
static func get_edge_scroll() -> bool:
	return bool(_config().get_value("display", "edge_scroll", false))


static func set_edge_scroll(on: bool) -> void:
	_config().set_value("display", "edge_scroll", on)
	_save()


# --- Session UI-5: key bindings (Keys) — action -> physical keycode ---
# Only the actions the player rebound are stored; Keys.DEFAULTS holds the rest.
static func get_key_binding(action: String, default_key: int) -> int:
	return int(_config().get_value("keys", action, default_key))


static func set_key_binding(action: String, keycode: int) -> void:
	_config().set_value("keys", action, keycode)
	_save()


static func clear_key_bindings() -> void:
	if _config().has_section("keys"):
		_config().erase_section("keys")
		_save()


# --- Session UI-5: the command line's history survives a restart ---
const MAX_STORED_HISTORY := 50


static func get_command_history() -> Array:
	var stored = _config().get_value("history", "commands", [])
	var out: Array = []
	if stored is Array:
		for item in stored:
			var text := str(item).strip_edges()
			if text != "":
				out.append(text)
	return out.slice(maxi(0, out.size() - MAX_STORED_HISTORY))


static func set_command_history(history: Array) -> void:
	var keep: Array = []
	for item in history:
		var text := str(item).strip_edges()
		if text != "" and not text.begins_with("debug"):
			keep.append(text)
	_config().set_value("history", "commands", keep.slice(maxi(0, keep.size() - MAX_STORED_HISTORY)))
	_save()


static func get_audio_volume(bus_name: String) -> float:
	var default := float(AUDIO_VOLUME_DEFAULTS.get(bus_name, 1.0))
	return clampf(_read_num("audio", "volume_" + bus_name.to_lower(), default), 0.0, 1.0)


static func set_audio_volume(bus_name: String, linear: float) -> void:
	_write_num("audio", "volume_" + bus_name.to_lower(), clampf(linear, 0.0, 1.0))


# --- The parser key (BYOK — Main Menu pass, position 6) ---
# The Anthropic API key the player enters in Settings. Plaintext in the local
# user:// config — the same trust level as the developer .env; it never leaves
# this machine except to the player's OWN backend at 127.0.0.1:8005.
static func get_api_key() -> String:
	return str(_config().get_value("llm", "api_key", ""))


static func set_api_key(key: String) -> void:
	_config().set_value("llm", "api_key", key.strip_edges())
	_save()
