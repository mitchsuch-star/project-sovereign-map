extends Control

signal region_hovered(region_name)
signal region_clicked(region_name)
# NUI "The Admiralty on the Map" (September 23, 2026): a fleet piece or a
# sea crossing answers a click by opening THE ADMIRALTY — main.gd routes
# both to the ledger's own book, never to a second naval surface.
signal fleet_clicked(nation)
signal sea_link_clicked(link_a, link_b)
# Row FUN, FUN-4 (December 8, 2026): a mark of the turn pressed — the
# backend's `turn_marks` row (main.gd opens what it names).
signal turn_mark_clicked(mark: Dictionary)
# UX pass July 16: dismiss affordances — right-click anywhere or left-click on
# open water both read as "put the panel away" in every map game.
signal map_dismiss_requested
# FA-S13-1(b) (slice 17): the bare M key's report. The renderer has no
# terminal; main.gd prints the mode through ONE handler the Alt route shares.
signal map_mode_changed(mode: String)
# UXR3-12 (Pre-Deploy S12): the camera's zoom or position moved — main.gd's
# map chips read is_at_min_zoom / is_fit_view on it (honest availability).
signal view_changed
# CC-3 "Select, click, Enter" (row CC, Pre-Deploy S13c part 2): while a corps
# is selected (or a piece is dragged) the thing under the cursor changed —
# the owner draws its ghost road (`show_order_ghost`). A piece of ours dragged
# 8 px is a drag; dropped on the map it names its target (`last_click_marshal`
# holds the piece under the drop, "" for none; "" region = open water).
signal order_hover(region_name: String, marshal_name: String)
signal piece_drag_started(marshal_name: String)
signal piece_dropped(marshal_name: String, region_name: String)
signal piece_drag_cancelled(marshal_name: String)
# CC-5 "The war table": a click on a standing order's ARROW (the owner opens
# its card — Cancel or Change). Only while nothing is selected and the owner
# lets the arrows take a click (`arrow_click_check`: the line empty, nothing
# on the wire); a piece or a fog chip under the cursor wins over an arrow.
signal order_arrow_clicked(marshal_name: String)
# Session UI-6: a RIGHT click on a province or a piece asks the owner for the
# order's card (march / attack / support by what is under the cursor).
# `marshal` is the visible piece's roster key ("" for a province or a fog chip,
# which never names its man). Right-click on nothing still dismisses.
signal order_context_requested(region: String, marshal: String)
# Row PW (November 18, 2026 — the first playtest: "its hard to click genral
# pieces"): a click on a STACK's label ("Napoleon · 3 more") — the province and
# every roster key the label gathers, and where it was clicked (screen px), for
# the owner's pick-list. The label used to pick the lead alone.
signal stack_clicked(region_name: String, marshal_names: Array, at: Vector2)

const MapConnectionLayer = preload("res://scenes/map_connection_layer.gd")
const MapTooltipLayer = preload("res://scenes/map_tooltip_layer.gd")
const MapLabelLayer = preload("res://scenes/map_label_layer.gd")
const MapOrderLayer = preload("res://scenes/map_order_layer.gd")

const REGION_RADIUS: float = 30.0
const REGION_DIAMETER: float = REGION_RADIUS * 2.0
const REGION_LABEL_WIDTH: float = 120.0
const REGION_LABEL_HEIGHT: float = 20.0
const MARSHAL_ICON_SIZE := Vector2(16, 16)
const MARSHAL_ICON_SPACING: float = 8.0
const MARSHAL_ICON_Y_OFFSET: float = -50.0
# UI-5 War-Table Pieces: on-map draw size of a carved-wood standee (the full
# 256px source frame maps to this height; the visible figure is ~55% of it), the
# horizontal spread for co-located marshals, and the province->province move
# tween. Tunable — flagged for visual sign-off like the U2/U3 gates. Shrunk from
# 84 -> 64 so standees in neighbouring provinces stop overlapping (July 13 feedback).
const WAR_PIECE_FRAME_PX: float = 64.0
# IGR-G2: 30px spacing against a ~35px visible figure (64 * 0.55) meant
# co-located pieces overlapped at EVERY zoom — geometry, not zoom. 38 gives
# each figure daylight while a 5-stack still reads as one massed province.
const WAR_PIECE_SLOT_SPACING: float = 38.0
# UI-6 (U5 residual): 3+ co-located standees split into two ranks — the rear
# rank steps back by this many map px (pieces_layer y-sorts, so rear draws
# behind) instead of stretching one overlapping x-line across the province.
const WAR_PIECE_RANK_DEPTH: float = 16.0
const WAR_PIECE_MOVE_DURATION: float = 0.45
const GARRISON_SIZE := Vector2(26, 18)
const GARRISON_Y_OFFSET: float = 38.0
# UI cleanup (July 2 playtest feedback): force name labels draw straight on
# the terrain art — without an outline the white text vanished on light
# provinces and read as part of the colliding province labels.
const FORCE_NAME_OUTLINE_COLOR := Color(0.09, 0.07, 0.05, 0.9)
const FORCE_NAME_OUTLINE_SIZE: int = 4
# Session UI-2 (November 11, 2026): the map's markers are plaques
# (scripts/map_plaque.gd) — a palette that stands off the painted paper.
const MapPlaque = preload("res://scripts/map_plaque.gd")
const PLAQUE_IVORY := Color(0.96, 0.92, 0.83, 1.0)
const PLAQUE_DIM_INK := Utils.UI_PLAQUE_DIM_INK
const NAME_ROW_GAP: float = 2.0
var _name_font: Font = null
# UXR-X4 (Pre-Deploy S9b): the map's own furniture — the marshals' names and
# stacks, the fogged chips, the garrison chips, the sail counts — follows the
# screen. Its authored sizes (WORLD px at the authored zoom) are this named
# table. At a zoom where the smallest would read under FURNITURE_FLOOR_PX
# logical px on screen, every one — chips with their text — grows by one
# factor, times the Interface Scale: the province names' own rule
# (screen-space, with a floor). At the whole-map view they read 6.75–9 px.
# Sized through one Theme per kind (no per-node override — the diet's census)
# and quantized, so a zoom eases through a rebuild or two, not one a frame.
const FURNITURE_PX := {"region": 14, "name": 11, "fog_chip": 12, "garrison": 10, "sail": 11}
const FURNITURE_SMALLEST_PX := 10.0
const FURNITURE_FLOOR_PX := 16.0
const FURNITURE_SCALE_STEP := 0.125
var _furniture_scale := 1.0
var _furniture_themes := {}
var _furniture_rescale_pending := false
# UXR-X28 (Pre-Deploy S12b): the map's text furniture as layout items the
# label layer arranges (map_label_layer.gd `set_furniture`): {kind, nodes,
# base} — `base` is each node's authored position, so a layout pass always
# starts from it. Names and chips are rebuilt with the dynamic nodes; the
# sail counts are laid out with their ships (keyed by the label's id).
var _furniture_items: Array = []
var _sail_items: Dictionary = {}
# UXR-D4 (Pre-Deploy S12b, the Side Desk): the logical px a pinned screen's
# dock covers on the map's right. The view's fit, centre, clamp and zoom
# anchor use the room left of it (the camera's offset centres the view
# there); 0 — no dock — leaves every one of them as it was.
var _right_inset := 0.0
# Session UI-6: the twin on the map's LEFT — the 32:9 HUD's left column covers
# the map's left edge, the room is the gap between the columns.
var _left_inset := 0.0
# Session UI-6: the gap between two HUD columns on a 32:9 screen reads 2.42:1,
# under SAFE_ZONE_ASPECT (2.6); with a left column up the fill rule reads this.
const COLUMN_FILL_ASPECT := 2.2
const DEFAULT_CAPITAL_REGIONS := ["Paris", "Berlin", "Vienna", "London", "Madrid"]
const DEFAULT_MAP_PADDING: float = 140.0
const MAP_BACKGROUND_COLOR := Color(0.12, 0.13, 0.14, 1.0)
# Slice 7.5 (DEF-9): with commissioned art the out-of-map margin reads as the
# map sheet itself — parchment sampled from the art's edge (rgb 153,125,90) —
# instead of a black void band. The legacy circle map keeps the dark canvas.
const BITMAP_LETTERBOX_COLOR := Color(0.6, 0.49, 0.353, 1.0)
# Session UI (November 11, 2026) — THE DESK. DEF-9's parchment margin made the
# out-of-map band read as the sheet itself; on a 32:9 screen that left half the
# window a flat tan void with a seam where the art ends. The map is a SHEET
# now: it lies on a dark leather desk (a shader over the tracked leather
# texture, vignetted), casts a soft shadow and carries a neatline. Bitmap maps
# only. The tan ColorRect above stays underneath (and is what shows if the
# leather cannot load); false here restores the July look exactly.
const DESK_SURFACE := true
# The sheet's shadow and its two rules, in the art's own px (they scale with
# the camera like the sheet they belong to).
const SHEET_SHADOW_PX := 46
const SHEET_RULE_PX := 4
const SHEET_FILLET_INSET_PX := 14.0
const SHEET_INK := Color(0.2, 0.13, 0.075, 0.9)
const DESK_SHADER := """
shader_type canvas_item;
// The leather, sampled in window pixels (so its grain keeps one size at every
// Interface Scale) from the texture's seam-free region, mirrored at each tile
// so no seam repeats; darkened toward the window's edges.
uniform sampler2D leather : source_color, filter_linear, repeat_disable;
uniform vec4 tint : source_color = vec4(0.34, 0.235, 0.15, 1.0);
uniform vec4 region = vec4(0.30, 0.15, 0.66, 0.66);
uniform float tile_px = 560.0;
uniform float vignette = 0.62;
void fragment() {
	vec2 t = FRAGCOORD.xy / tile_px;
	vec2 m = abs(fract(t * 0.5) * 2.0 - 1.0);
	vec3 hide = texture(leather, region.xy + m * region.zw).rgb;
	float lum = dot(hide, vec3(0.299, 0.587, 0.114));
	vec3 col = tint.rgb * (0.5 + lum * 1.7);
	vec2 c = (UV - vec2(0.5)) * vec2(1.0, 1.15);
	col *= 1.0 - vignette * smoothstep(0.2, 0.8, length(c));
	COLOR = vec4(col, 1.0);
}
"""
# Slice 7.5 (DEF-9): Camera2D hardware limits are deliberately disabled (set
# to the engine's wide-open defaults). When the visible extent exceeded the
# map, Godot's limit clamps (left->right, bottom->top; last write wins)
# pinned the view to limit_right/limit_top and dumped the entire letterbox
# deficit on one side as a single void band — fighting (and beating)
# _clamp_camera_position()'s centered letterboxing.
const CAMERA_LIMIT_DISABLED: int = 10000000
const NO_PROVINCE_COLOR := Color8(0, 0, 0, 255)
# §4.4: unwired provinces are painted over with a flat grey tint so authors can
# see map coverage without exposing outlined-but-unimplemented territory as
# playable. `UNWIRED_GREY_BLEND` is the lerp factor toward `UNWIRED_GREY_COLOR`:
# 0.0 = underlying visual unchanged, 1.0 = fully flat grey. Kept high enough to
# clearly read as "not yet in play" without erasing the underlying shape.
const UNWIRED_GREY_COLOR := Utils.MAP_UNWIRED_GREY
const UNWIRED_GREY_BLEND: float = 0.7
const UNWIRED_TOOLTIP_SUFFIX := "(not yet in play)"
# §4.4 tooltip palette: warm sepia so "unwired" is visually unmistakable next to
# the cold blue-grey fogged-region tooltip (panel `(0.08, 0.08, 0.12, 0.95)`,
# border `(0.4, 0.4, 0.5)`). The panel reads as an old-paper map margin —
# "drawn but not yet in play" — instead of another shade of intel darkness.
const UNWIRED_TOOLTIP_PANEL := Color(0.14, 0.11, 0.08, 0.95)
const UNWIRED_TOOLTIP_BORDER := Color(0.55, 0.42, 0.28, 0.9)
const UNWIRED_TOOLTIP_TITLE_COLOR := Color(0.82, 0.72, 0.55)
const UNWIRED_TOOLTIP_SUFFIX_COLOR := Color(0.72, 0.58, 0.38)
# Map Slice 6: province ownership fills. In bitmap mode every province is
# tinted by its owner's Utils.NATION_COLORS color through the lookup mask on a
# dedicated shader layer. OWNER_FILL_STRENGTH is the tint alpha over the
# terrain art (0.0 = invisible, 1.0 = flat political map). An ownership change
# costs ONE <=128-entry palette uniform upload (G4: re-tint in <= one frame) —
# never a per-pixel CPU pass; the per-pixel §4.4 grey-overlay pattern is
# load-time-only and must not be mirrored here.
const OWNER_FILL_STRENGTH: float = 0.55
const OWNER_FILL_MAX_PROVINCES: int = 128
# Slice 7.5 (DEF-12 cheap tier): three intensities on the SAME fill_strength
# uniform — "blended" (shipped default), "political" (near-flat ownership),
# "terrain" (art-forward, fills faint). Cycled with the M key; one uniform
# write per switch, the same G4 budget shape as the palette upload. A real
# multi-overlay map-mode system (supply/diplomatic overlays, fog decoupled
# from the owner palette) stays owned by the DEF-12 future spec.
const MAP_FILL_MODE_ORDER: Array = ["blended", "political", "terrain", "fear", "sea"]
const MAP_FILL_MODE_STRENGTHS := {
	"blended": OWNER_FILL_STRENGTH,
	"political": 0.85,
	"terrain": 0.15,
	"fear": 0.85,
	"sea": 0.80,
}
# Row FUN, FUN-5 (December 12, 2026): "Sea" — the fifth M mode. The land is
# drawn pale so the water reads; each sea carries a plate (who holds it against
# us, the two fighting strengths); every sea route is tinted, not only those
# touching our shore; the straits' marks grow and wear their names. The same
# one palette upload as ownership (G4). A world without the sea rules sends no
# `seas`, and the cycle skips the mode as it skips the fear mode.
const SEA_MODE_LAND := Color(0.90, 0.87, 0.78, 1.0)
# Row FUN, FUN-2 (November 26, 2026): "Who fears you" — the fourth M mode paints
# each court by its fear of France (the summary's `court_fear`, the line past
# which a court may join a league): calm parchment, amber as it nears the line,
# red past it; France and its vassals in their own quiet slate. The same one
# palette upload as ownership (G4) — only the colour a province gets changes.
const FEAR_CALM := Color(0.86, 0.82, 0.70, 1.0)
const FEAR_NEAR := Color(0.88, 0.62, 0.20, 1.0)
const FEAR_PAST := Color(0.78, 0.16, 0.12, 1.0)
const FEAR_HOUSE := Color(0.36, 0.42, 0.55, 1.0)
const FEAR_NONE := Color(0.62, 0.62, 0.60, 1.0)   # a holder with no fear to show (no court)
# Slice 7.5 (DEF-10): fog previously lerped owner rgb by the FULL fog alpha —
# "unknown" (0.75) destroyed 75% of the national hue and collapsed the mostly
# fogged turn-1 map to uniform grey-brown (measured mean pairwise deltaE 11.7
# across the 20-nation roster). The HUE lerp is scaled down so fogged-but-
# known ownership stays readable, while the alpha wash (maxf) keeps fog
# clearly visible. Measured at 0.6: turn-1 mean pairwise deltaE 26.5.
const FOG_HUE_LERP_SCALE: float = 0.6
# The palette match loop runs per on-screen fragment every frame; the sea
# early-out (sentinel [0,0,0] covers most of the image) bounds it and also
# guarantees a zeroed palette slot can never paint open water.
# Slice 7.5 (DEF-10) border pass: fragments whose lookup key differs from the
# right/down neighbor darken into a 1px province border — the art's painted
# borders are washed by the owner fill, and without edges the re-authored
# palette still smears at province granularity. Land-land edges only (sea
# neighbors are skipped) so coastlines keep the painted art. Two extra texture
# taps + key compares per land fragment; no palette rescans, no CPU.
const OWNER_FILL_SHADER := """
shader_type canvas_item;

uniform int province_count = 0;
uniform vec4 lookup_colors[128];
uniform vec4 owner_colors[128];
uniform float fill_strength = 0.55;
uniform float border_strength = 0.5;

void fragment() {
	vec4 key = texture(TEXTURE, UV);
	if (key.r + key.g + key.b < 0.002) {
		COLOR = vec4(0.0);
	} else {
		vec4 result = vec4(0.0);
		for (int i = 0; i < province_count; i++) {
			if (all(lessThan(abs(key.rgb - lookup_colors[i].rgb), vec3(0.002)))) {
				result = vec4(owner_colors[i].rgb, owner_colors[i].a * fill_strength);
				break;
			}
		}
		vec3 right = texture(TEXTURE, UV + vec2(TEXTURE_PIXEL_SIZE.x, 0.0)).rgb;
		vec3 down = texture(TEXTURE, UV + vec2(0.0, TEXTURE_PIXEL_SIZE.y)).rgb;
		bool right_differs = (right.r + right.g + right.b >= 0.002) && any(greaterThanEqual(abs(key.rgb - right), vec3(0.002)));
		bool down_differs = (down.r + down.g + down.b >= 0.002) && any(greaterThanEqual(abs(key.rgb - down), vec3(0.002)));
		if (right_differs || down_differs) {
			result = vec4(mix(result.rgb, vec3(0.13, 0.1, 0.07), 0.7), max(result.a, border_strength));
		}
		COLOR = result;
	}
}
"""
# UX pass July 16: hover/selection highlight moved onto the GPU. The old path
# allocated a full map-canvas RGBA image and CPU-stamped a CIRCLE on every
# hover change; this shader reads the SAME lookup mask the owner fill uses and
# lights the TRUE province silhouette — soft fill + rim at the real border —
# for the cost of a uniform write per hover change. `selected_key` keeps the
# clicked province lit while the Region Action Panel is open; `selected_boost`
# is tweened 1→0 on click for a brief confirmation pulse. Sentinel vec3(-10)
# can never match a texture key in [0,1]. Legacy circle-fixture maps (no
# lookup image) keep the old CPU circle path.
const HIGHLIGHT_SHADER := """
shader_type canvas_item;

uniform vec3 hover_key = vec3(-10.0);
uniform vec3 selected_key = vec3(-10.0);
uniform float selected_boost = 0.0;

const vec4 HOVER_FILL = vec4(1.0, 0.94, 0.78, 0.10);
const vec4 HOVER_RIM = vec4(1.0, 0.90, 0.62, 0.85);
const vec4 SELECT_FILL = vec4(1.0, 0.87, 0.55, 0.16);
const vec4 SELECT_RIM = vec4(1.0, 0.82, 0.40, 0.95);

bool key_match(vec3 a, vec3 b) {
	return all(lessThan(abs(a - b), vec3(0.002)));
}

void fragment() {
	vec3 key = texture(TEXTURE, UV).rgb;
	vec4 result = vec4(0.0);
	if (key.r + key.g + key.b >= 0.002) {
		bool sel = key_match(key, selected_key);
		bool hov = key_match(key, hover_key);
		if (sel || hov) {
			vec2 px = TEXTURE_PIXEL_SIZE * 2.0;
			bool rim = !key_match(texture(TEXTURE, UV + vec2(px.x, 0.0)).rgb, key)
				|| !key_match(texture(TEXTURE, UV - vec2(px.x, 0.0)).rgb, key)
				|| !key_match(texture(TEXTURE, UV + vec2(0.0, px.y)).rgb, key)
				|| !key_match(texture(TEXTURE, UV - vec2(0.0, px.y)).rgb, key);
			if (sel) {
				result = rim ? SELECT_RIM : SELECT_FILL;
				result.a = min(1.0, result.a + selected_boost * 0.30);
			} else {
				result = rim ? HOVER_RIM : HOVER_FILL;
			}
		}
	}
	COLOR = result;
}
"""
const HIGHLIGHT_KEY_NONE := Vector3(-10.0, -10.0, -10.0)
# CC-3 "Select, click, Enter": a selected corps' REACH, tinted by ETA band on
# the true province silhouettes — the owner fill's own palette pattern (one
# ≤128-entry uniform upload per selection, never a per-pixel CPU pass) on the
# owner fill's own lookup texture; the layer is hidden while nothing is
# selected, so it costs nothing then. The bands are the march's own clock
# (`strategic.march_turns`, read by `GET /march_reach`): on the order, one
# turn, two or three, four and more. Out of reach is washed darker.
const REACH_FILL_SHADER := """
shader_type canvas_item;

uniform int province_count = 0;
uniform vec4 lookup_colors[128];
uniform vec4 band_colors[128];

void fragment() {
	vec4 key = texture(TEXTURE, UV);
	vec4 result = vec4(0.0);
	if (key.r + key.g + key.b >= 0.002) {
		for (int i = 0; i < province_count; i++) {
			if (all(lessThan(abs(key.rgb - lookup_colors[i].rgb), vec3(0.002)))) {
				result = band_colors[i];
				break;
			}
		}
	}
	COLOR = result;
}
"""
const ORDER_BAND_COLORS := [
	Color(1.0, 0.98, 0.84, 0.58),   # 0 — on the order: he is there this turn
	Color(1.0, 0.90, 0.52, 0.44),   # 1 — one turn
	Color(0.98, 0.74, 0.34, 0.30),  # 2 — two or three turns
	Color(0.90, 0.58, 0.28, 0.16),  # 3 — four turns and more
]
const ORDER_BAND_NAMES := ["this turn", "1 turn", "2–3 turns", "4+ turns"]
const ORDER_OUT_OF_REACH := Color(0.03, 0.02, 0.02, 0.42)
# A press on a piece of ours travels this far before it is a drag — the
# grip's click-vs-drag rule, at the plan's 8 px: a piece is a target a hand
# trembles on, where the grip's 2 px corner is not.
const PIECE_DRAG_THRESHOLD_PX := 8.0

static var _bitmap_load_error_latch := {}
const FOG_OVERLAYS = {
	"full": Color(0, 0, 0, 0),
	"partial": Color(0.15, 0.15, 0.2, 0.3),
	"stale": Color(0.1, 0.1, 0.15, 0.5),
	"last_known": Color(0.05, 0.05, 0.1, 0.65),
	"unknown": Color(0.02, 0.02, 0.05, 0.75),
}

var region_controllers := {}
var region_marshals := {}
var region_visibility := {}
var region_fogged_forces := {}
var region_garrisons := {}
var region_full_data := {}
# Nation-level establishment status (econ spec review §6). Read by the region
# panel's Recruit row; empty on the legacy world, where there is no limit.
var levy_status := {}
# CRT-9 (CQ-21): the turn's two action pools (the top bar's own figures), so
# the region panel dims an administrative chip when none is left.
var action_pools := {}

var mouse_position: Vector2 = Vector2.ZERO
var hovered_marshal := {}
var hovered_fogged_force := {}
var hovered_region: String = ""
# S14G-19: the province a garrison chip under the cursor names ("" for none) -
# a click on the chip opens ITS province, ahead of the colour map under it.
var _label_region_hit: String = ""
# CC-1 "Click names into the line" (October 15, 2026): what the last left
# click carried besides its province. `region_clicked(name)` keeps its one
# argument (pinned), so the owner reads the rest here — the piece under the
# cursor (its roster key, "" for none) and the modifiers held.
var last_click_marshal: String = ""
var last_click_shift := false
var last_click_ctrl := false
# CC-X11 (CC-3's sweep): the corps a FOG CHIP names, when the click landed on
# one ("" otherwise) — partial sight knows him by name (the panel's ATTACK
# row offers him), so the order gesture targets him. `last_click_marshal`
# keeps CC-1's meaning (a piece the eye sees).
var last_click_fogged: String = ""
# CC-3 "Select, click, Enter" (October 17, 2026): the corps the owner selected
# (his roster key, "" for none) — the ring at his feet, his reach tinted by
# ETA band, the ghost road under the cursor — and a press on a piece of ours
# that may become a DRAG (`_drag_pending` until it travels 8 px, then
# `_dragging`). The owner says which pieces may drag (`drag_allowed_check`:
# ours, in the field, nothing typed, nothing on the wire); a press with Shift
# or Ctrl never drags (CC-1 writes, CC-5 groups).
var order_selected: String = ""
var drag_allowed_check: Callable = Callable()
# Row FUN, FUN-1 (November 25, 2026): the owner's PURE word that a piece is ours
# (`main._own_field_marshal`, called with his roster key) — `drag_allowed_check`
# also asks for an empty line and nothing on the wire, so the hover would flip
# as the player typed. Where boxes overlap a piece of ours wins the hover, and
# order mode's near-grab takes only ours.
var own_piece_check: Callable = Callable()
# Row FUN, FUN-1: order mode's near-grab (logical px) — our own pieces only, and
# closer than the selection's PIECE_GRAB_PX: a mis-grab re-selects (free), a
# mis-click marches (it costs actions).
const ORDER_GRAB_PX := 18.0
# Row FUN, FUN-1: no piece's click box reads smaller than this square (logical
# px), asked after every exact box of every kind has had its chance.
const MIN_PIECE_TARGET_PX := 32.0
# Row PW: the stack whose label is under the cursor (roster keys; [] for none)
# and the owner's word that a click on it may open the pick-list (some of them
# are ours, the line is empty, nothing is on the wire).
var _hovered_stack: Array = []
var stack_pick_check: Callable = Callable()
# CC-5: a Ctrl-click GROUP (roster keys, two or more — one is a selection):
# a ring at every member's feet; and whether an arrow may take a click now.
var order_group: Array = []
var arrow_click_check: Callable = Callable()
var order_layer = null
# FUN4-56: the tooltips' z. The game draws the whole map 100 below the panels
# set over it (`main.MAP_UNDER_THE_PANELS_Z`); at 200 the tooltips still stand
# above every panel (100 over them), as they did at 100 before that shift.
const MAP_TOOLTIP_Z := 200
var reach_fill_layer: TextureRect = null
# S14E-D10: the Descent camp's wash — a sibling between the owner fill and the
# reach tint, lit on the camp provinces while the camp counts.
var camp_fill_layer: TextureRect = null
var _order_bands := {}
var _order_reach_ok := false
var _order_hover_last := ""
var _order_ghost_set := false
var _drag_pending := {}
var _dragging := false
var pan_keys_pressed := {
	"left": false,
	"right": false,
	"up": false,
	"down": false,
}

var _zoom_level: float = 1.0
var min_zoom: float = 0.5
# Slice 7.5 fold (user zoom feedback): capped at the art's useful limit —
# the 2560x1600 sheet carries no information past ~2.5x; the old 4.0 was
# pure upscaled pixel soup.
var max_zoom: float = 2.5
var is_panning: bool = false
var pan_start_pos: Vector2 = Vector2.ZERO
var zoom_tween: Tween = null
var panning_enabled: bool = true
# SF7-X21 (Score Finish Step 7, the frames, Oct 4 2026): the owner's "a
# modal covers the map" test (main.gd hands it `_is_modal_dialog_open`).
# The Mode C session drew province tooltips under the enemy-phase dialog
# and over the campaign log: a hover set before a screen or modal opened was
# never cleared (only a mouse motion clears it), and a modal's empty
# backdrop let motion through to the map.
var pointer_blocked_check: Callable = Callable()
const THE_COVERED_MAP_HAS_NO_HOVER := true
# SF7-X22: our own soil's figures are exact by ownership — the tooltip hedge
# is for someone else's ground (WO-V-D2's rule, on the panel's twin).
const _PLAYER_NATION := "France"
const OUR_SOIL_CARRIES_NO_HEDGE := true

const PAN_SPEED_KEYS: float = 300.0
const ZOOM_SPEED: float = 0.1
const ZOOM_DURATION: float = 0.2

var viewport_background: ColorRect
# Session UI: the desk under the map sheet, its shadow and its neatline
# (null on the legacy circle map, or with DESK_SURFACE off).
var desk_surface: ColorRect
var sheet_shadow: Panel
var sheet_neatline: Control
var map_viewport: SubViewport
# UI-2 Part 2: the SubViewport is displayed through this TextureRect (not a
# stretch-drawing SubViewportContainer) so it can render at PHYSICAL resolution
# and stay crisp under a global content_scale_factor > 1.0.
var map_display: TextureRect
var map_root: Node2D
var map_camera: Camera2D
var world_layer: Control
var connection_layer
var region_layer: Control
var force_layer: Control
var garrison_layer: Control
var tooltip_layer
var visual_map_layer: TextureRect
var highlight_map_layer: TextureRect
var owner_fill_layer: TextureRect

var region_nodes := {}
var marshal_hitboxes: Array = []
var piece_layout_version := 0   # row FUN, FUN-5 (FUN5-17): one more at each rebuild of the pieces
var fogged_force_hitboxes: Array = []
# S14G-19 (Pre-Deploy S14h part 2, October 26, 2026): a map LABEL is a click
# target. The stack label ("Ney +4"), a marshal's name, a fogged force's name
# and a garrison chip were `MOUSE_FILTER_IGNORE` text with no box, and hits
# came only from the pieces' footprints - so a click on the visible name fell
# to the province under the label (the label floats ~78 world px above its
# stack and the furniture layout can move it further). Each entry is
# {rect (WORLD), node (the label), <binding>}, the binding one of `marshal`
# (a name or stack label: the group's lead), `force` (a fog name), `region`
# (a garrison chip); `rect` follows the node (`sync_label_hitboxes`, called by
# the label layer after every furniture layout). The sail counts' own are
# `sail_hitboxes` (bound `fleet`), rebuilt with the ships. Read AFTER the
# pieces' boxes (CC-X5: the front piece still wins the hit). NOT part of
# `_label_avoid_world_rects`: the text furniture yields to the place names
# (UXR-X28), it is not an obstacle to them.
var label_hitboxes: Array = []
var sail_hitboxes: Array = []
# NUI: the fleets on the map. A ship standee per fleet in commission at its
# senior yard (`naval_overlay.fleets` — public counts, the §9 fog ruling),
# faction-tinted like the corps, its sail count above it. Hitboxes are in
# WORLD coords like the marshals'. `_sea_segments` keeps the drawn sea links
# in world coords so a hover over open water can name the crossing.
var fleet_hitboxes: Array = []
var hovered_fleet := {}
# Row FUN, FUN-4: the turn told on the map — the backend's `turn_marks` rows as
# handed in (`set_turn_marks`), and the one under the cursor.
var _turn_marks: Array = []
var hovered_turn_mark := {}
var hovered_sea_link := {}
var hovered_sea_mark := {}     # row FUN, FUN-5: a strait's mark or a sea's plate
var _fleet_pieces := {}        # nation -> WarTablePiece
var _fleet_sail_labels := {}   # nation -> Label (the sail count)
var _sea_segments: Array = []  # [{a, b, start, end}] in world coords
# The pre-NUI-2 placement beside a province's CENTRE — now only the fallback
# for a province whose registry entry carries no `port_anchor`.
const FLEET_PIECE_OFFSET := Vector2(-30.0, 24.0)
# NUI-2: the blockade glyph beside the ship at a port anchor (the anchor is
# the ship's base; tools/gen_port_anchors.py clears water for both).
const PORT_GLYPH_BESIDE_SHIP := Vector2(26.0, -12.0)
const FLEET_PIECE_SCALE := 0.85
const SEA_LINK_HOVER_RADIUS := 14.0
# UI-5 War-Table Pieces: a PERSISTENT, y-sorted layer of tin-flat standees at
# marshal anchors. Unlike the force_layer icons (torn down every refresh — see
# _rebuild_dynamic_nodes), pieces keep per-marshal node identity across updates
# so they can tween province->province and flip facing by travel heading. Only
# populated in bitmap-art mode (the legacy circle fixture keeps its square icons).
var pieces_layer: Node2D = null
var _war_pieces := {}          # marshal name -> WarTablePiece
var _war_piece_anchors := {}   # marshal name -> Vector2 (last layer anchor)
var _war_piece_regions := {}   # marshal name -> String (last region — a REAL
                               # move (region change) tweens + flips facing; a
                               # pure slot re-center from a neighbor arriving/
                               # leaving snaps, so idle marshals don't slide.
var province_definition := {}
var province_shapes := {}
var province_color_lookup := {}
var province_lookup_image: Image = null
var visual_map_texture = null
var highlight_map_texture = null
# UX pass July 16: shader-highlight state. _highlight_material is non-null only
# in bitmap mode (lookup mask present); selected_region survives layer rebuilds
# so the lit province re-applies after a topology refresh.
var selected_region: String = ""
var _highlight_material: ShaderMaterial = null
var _select_pulse_tween: Tween = null
# True iff _load_map_images() delivered artist bitmaps (vs the circle
# fallback). The owner-fill layer only exists in bitmap mode — the legacy
# circle map keeps its per-region Panel fills as the ownership display.
var _bitmap_mode := false
# Fixed province ordering shared by the lookup_colors and owner_colors shader
# palettes — index alignment between the two arrays is the load-bearing
# invariant of the owner-fill pass.
var _owner_fill_province_order: Array = []
var map_origin: Vector2 = Vector2.ZERO
var map_canvas_size: Vector2 = Vector2.ZERO
var world_bounds: Rect2 = Rect2(Vector2.ZERO, Vector2.ONE)
# Slice 7.5 (DEF-11): the zoom-LOD label layer; null outside bitmap mode.
var map_label_layer = null
# GLOBAL-space rects of overlaying UI panels (the command terminal) that map
# labels must dodge. Cached here because the owner pushes them on every
# layout pass, which can precede the label layer's creation.
var _ui_avoid_global_rects: Array = []
var _plate_extra_global_rects: Array = []   # row FUN, FUN-5 (FUN5-18): the top bar, for the seas' plates
# WORLD-coord rects of the pieces themselves (the standees' and the legacy
# icons' footprints) this rebuild — pushed to the label layer so province
# labels never draw over a piece. The TEXT furniture (names, chips, sail
# counts) is not here: since UXR-X28 it yields to the place names instead
# (`_furniture_items`, laid out by the label layer).
var _label_avoid_world_rects: Array = []
# Slice 7.5 (DEF-12 cheap tier): the active fill mode key.
var _map_fill_mode: String = "blended"
# Row FUN, FUN-2: {court: fear of France}, the joining line and France's house
# (France and its vassals — the slate), for the fear mode.
var court_fear: Dictionary = {}
var fear_line: int = 50
var fear_house: Array = []


func _get_region_positions() -> Dictionary:
	return {}


func _get_region_connections() -> Dictionary:
	return {}


func _get_colors() -> Dictionary:
	return {}


func _get_capital_regions() -> Array:
	return DEFAULT_CAPITAL_REGIONS.duplicate()


func _get_map_asset_definition_path() -> String:
	return ""


func _get_map_visual_bitmap_path() -> String:
	# Subclasses override to return the artist-delivered "pretty map" bitmap.
	# Empty string means: fall back to generated circle visuals.
	return ""


func _get_map_lookup_bitmap_path() -> String:
	# Subclasses override to return the artist-delivered province color-map
	# (the hidden image used for pixel-perfect hit detection).
	# Empty string means: fall back to generated circle color-map.
	return ""


func _get_active_region_positions() -> Dictionary:
	if not province_shapes.is_empty():
		var positions := {}
		for region_name in province_shapes:
			positions[region_name] = province_shapes[region_name].get("center", Vector2.ZERO)
		return positions
	return _get_region_positions()


func _ready():
	resized.connect(_on_map_area_resized)
	_initialize_map()
	_initialize_map_assets()
	_create_scene_layers()
	_build_static_map_visuals()
	call_deferred("_finalize_view_setup")


func _initialize_map():
	region_controllers = {}
	region_marshals = {}
	region_visibility = {}
	region_fogged_forces = {}
	region_garrisons = {}
	region_full_data = {}


func _initialize_map_assets():
	province_definition = _load_province_definition()
	_build_province_shapes()
	_build_map_textures()
	world_bounds = _compute_world_bounds()


func _finalize_view_setup():
	_on_map_area_resized()
	_set_camera_zoom_level(_get_initial_zoom_level())
	_center_view_on_map()
	# Session UI-3: a very wide room opens on the filled view instead.
	_boot_view_pending = true
	if _fills_width():
		_apply_fill_view()
	queue_redraw()


# ── Session UI-3 (November 12, 2026): the very wide screen fills its width ──
# The sheet is 16:10 (2560x1600). On a 32:9 room its contain-fit covered 45 %
# of the width and the desk the rest — the blind readers' "wasted width". A
# room SAFE_ZONE_ASPECT (2.6) or wider with `UiSettings.get_wide_map() ==
# "fill"` (the default) opens on the FILLED view: the zoom that fills the
# room's width (the cover zoom), centred on the sheet (on 5120x1440 about
# 45 % of the sheet's height shows — Britain to Rome; drag or the keys pan).
# `min_zoom` stays the contain fit, so the whole sheet is one ⌂ press (or the
# wheel) away; ⌂ toggles the two (`home_view`). `fit_europe`, `is_fit_view`
# and `_get_initial_zoom_level` keep their contain meaning (the tools and the
# side desk call them so). Until the player first zooms or pans, a resize or
# an Interface Scale change re-derives the boot view (the deferred boot can
# read a transient size). Ordinary screens never take any of these roads.
var _boot_view_pending := false
var _boot_kind := "sheet"
var _applying_boot := false


func _fills_width() -> bool:
	"""The room (the dock's strip taken out) is very wide and the player
	keeps the filled view."""
	if map_canvas_size == Vector2.ZERO or UiSettings.get_wide_map() != "fill":
		return false
	var room := _get_camera_viewport_size()
	if _left_inset > 0.0 and room.y > 0.0 and room.x / room.y >= COLUMN_FILL_ASPECT:
		return true   # Session UI-6: the gap between the HUD columns
	return is_wide_room(room)


func _get_fill_zoom_level() -> float:
	"""The cover zoom: the room's width (or height) filled by the sheet."""
	return fill_zoom_for(_get_camera_viewport_size(), world_bounds.size)


static func fill_zoom_for(room: Vector2, sheet: Vector2) -> float:
	"""Pure: the zoom at which `sheet` covers `room` (its width on a room
	wider than the sheet's aspect)."""
	return maxf(room.x / maxf(sheet.x, 1.0), room.y / maxf(sheet.y, 1.0))


static func is_wide_room(room: Vector2) -> bool:
	"""Pure: a room SAFE_ZONE_ASPECT (2.6) or wider — 32:9, 32:10."""
	return room.y > 0.0 and room.x / room.y >= UiSettings.SAFE_ZONE_ASPECT


func _apply_fill_view() -> void:
	_applying_boot = true
	if zoom_tween:
		zoom_tween.kill()
	_update_zoom_floor()
	_set_camera_zoom_level(_get_fill_zoom_level())
	_center_view_on_map()
	_boot_kind = "fill"
	_applying_boot = false


func _is_fill_view() -> bool:
	"""The filled view is on screen (its zoom, centred on the sheet's middle
	row — the clamp centres the width at the cover zoom)."""
	if map_camera == null or not _fills_width():
		return false
	if absf(_zoom_level - clampf(_get_fill_zoom_level(), min_zoom, max_zoom)) > 0.0001:
		return false
	var centre: Vector2 = _clamp_camera_position(map_origin + map_canvas_size / 2.0)
	return map_camera.position.distance_to(centre) < 1.0


func apply_boot_view() -> void:
	"""The view the map opens on: filled on a very wide room, else the whole
	sheet. Called when the Wide map setting changes."""
	if _fills_width():
		_apply_fill_view()
	else:
		_applying_boot = true
		fit_europe()
		_boot_kind = "sheet"
		_applying_boot = false
	_boot_view_pending = true


func home_toggles() -> bool:
	"""⌂ toggles the filled view and the whole sheet (a very wide room)."""
	return _fills_width()


func home_view() -> void:
	"""The ⌂ chip: on a very wide room the filled view and the whole sheet in
	turn; everywhere else the whole sheet (`fit_europe`)."""
	_boot_view_pending = false
	if _fills_width() and not _is_fill_view():
		_apply_fill_view()
		return
	fit_europe()


func home_zoom_target() -> float:
	"""The zoom ⌂ lands on next (the filled view on a wide room unless it is
	already on screen, else the whole sheet's contain fit)."""
	if _fills_width() and not _is_fill_view():
		return clampf(_get_fill_zoom_level(), min_zoom, max_zoom)
	return _get_initial_zoom_level()


func home_tip() -> String:
	"""What ⌂ shows next, said as its hover."""
	if not _fills_width():
		return ""
	if _is_fill_view():
		return "The whole sheet — all Europe on its desk  (⌂ again fills the screen)"
	return "The map filling the screen — Britain to Rome  (⌂ again shows the whole sheet)"


func _rederive_boot_view() -> void:
	"""A resize or a scale change before the player's first zoom or pan."""
	if not _boot_view_pending or map_camera == null:
		return
	if _fills_width():
		_apply_fill_view()
	elif _boot_kind == "fill":
		_applying_boot = true
		fit_europe()
		_boot_kind = "sheet"
		_applying_boot = false


func _player_moved_view() -> void:
	if not _applying_boot:
		_boot_view_pending = false


func _compute_world_bounds() -> Rect2:
	if map_canvas_size != Vector2.ZERO:
		return Rect2(map_origin, map_canvas_size)

	var positions = _get_active_region_positions()
	if positions.is_empty():
		return Rect2(Vector2.ZERO, Vector2.ONE)

	var padding = max(DEFAULT_MAP_PADDING, REGION_LABEL_WIDTH)
	var min_x = INF
	var max_x = -INF
	var min_y = INF
	var max_y = -INF

	for pos in positions.values():
		min_x = min(min_x, pos.x - padding)
		max_x = max(max_x, pos.x + padding)
		min_y = min(min_y, pos.y - padding)
		max_y = max(max_y, pos.y + padding)

	return Rect2(
		Vector2(min_x, min_y),
		Vector2(max(1.0, max_x - min_x), max(1.0, max_y - min_y))
	)


func _load_province_definition() -> Dictionary:
	var definition_path = _get_map_asset_definition_path()
	if definition_path == "":
		return {}

	if not FileAccess.file_exists(definition_path):
		push_warning("Map province definition missing: %s" % definition_path)
		return {}

	var file = FileAccess.open(definition_path, FileAccess.READ)
	if file == null:
		push_warning("Could not open province definition: %s" % definition_path)
		return {}

	var parsed = JSON.parse_string(file.get_as_text())
	if not (parsed is Dictionary):
		push_warning("Province definition is not a dictionary: %s" % definition_path)
		return {}

	return parsed


func _build_province_shapes():
	province_shapes.clear()
	province_color_lookup.clear()
	map_origin = Vector2.ZERO
	map_canvas_size = Vector2.ZERO
	province_lookup_image = null
	visual_map_texture = null
	highlight_map_texture = null
	_bitmap_mode = false
	_owner_fill_province_order = []

	var positions = _get_region_positions()
	if positions.is_empty():
		return

	var regions = province_definition.get("regions", {})
	var padding = float(province_definition.get("padding", DEFAULT_MAP_PADDING))
	var min_x = INF
	var max_x = -INF
	var min_y = INF
	var max_y = -INF

	for region_name in positions:
		var center: Vector2 = positions[region_name]
		var region_data: Dictionary = regions.get(region_name, {})
		if region_data.has("anchor"):
			center = _vector_from_array(region_data.get("anchor", []), center)
		var radius = float(region_data.get("radius", REGION_RADIUS * 1.8))
		var lookup_color = _color_from_rgb_array(region_data.get("lookup_color", []), _fallback_lookup_color(region_name))
		var visual_tint = _color_from_rgb_array(region_data.get("visual_tint", []), lookup_color.lightened(0.45))
		var province_id = str(region_data.get("province_id", region_name.to_lower()))
		var unit_anchor = _vector_from_array(region_data.get("unit_anchor", []), center)
		var label_anchor = _vector_from_array(region_data.get("label_anchor", []), center)
		var garrison_anchor = _vector_from_array(region_data.get("garrison_anchor", []), center)
		var building_anchor = _vector_from_array(region_data.get("building_anchor", []), center)
		var wired = bool(region_data.get("wired", true))
		var interactive = bool(region_data.get("interactive", true))

		province_shapes[region_name] = {
			"center": center,
			"radius": radius,
			"lookup_color": lookup_color,
			"visual_tint": visual_tint,
			"province_id": province_id,
			"unit_anchor": unit_anchor,
			"label_anchor": label_anchor,
			"garrison_anchor": garrison_anchor,
			"building_anchor": building_anchor,
			"wired": wired,
			"interactive": interactive,
		}
		# NUI-2: where a fleet rides at anchor — on the water off this
		# province's own shore (the registry's `port_anchor`, derived from the
		# painted map by tools/gen_port_anchors.py). Coastal provinces only.
		if region_data.has("port_anchor"):
			province_shapes[region_name]["port_anchor"] = _vector_from_array(
				region_data.get("port_anchor", []), center)
		province_color_lookup[_color_to_key(lookup_color)] = region_name

		min_x = min(min_x, center.x - radius)
		max_x = max(max_x, center.x + radius)
		min_y = min(min_y, center.y - radius)
		max_y = max(max_y, center.y + radius)

	map_origin = Vector2(min_x - padding, min_y - padding)
	map_canvas_size = Vector2(
		max(1.0, (max_x - min_x) + padding * 2.0),
		max(1.0, (max_y - min_y) + padding * 2.0)
	)


func _build_map_textures():
	if province_shapes.is_empty() or map_canvas_size == Vector2.ZERO:
		return

	# §4.2: prefer artist-delivered bitmaps when the subclass declares them.
	# Fall back to generated circles so the 19-region placeholder scene
	# (which has no bitmap) keeps working unchanged.
	if _load_map_images():
		return

	var image_width = max(1, int(ceil(map_canvas_size.x)))
	var image_height = max(1, int(ceil(map_canvas_size.y)))
	var visual_image = Image.create(image_width, image_height, false, Image.FORMAT_RGBA8)
	visual_image.fill(MAP_BACKGROUND_COLOR)
	var color_map = Image.create(image_width, image_height, false, Image.FORMAT_RGBA8)
	color_map.fill(NO_PROVINCE_COLOR)

	for region_name in province_shapes:
		var shape: Dictionary = province_shapes[region_name]
		var center: Vector2 = shape["center"] - map_origin
		var radius = float(shape["radius"])
		_draw_circle_on_image(visual_image, center + Vector2(8.0, 10.0), radius + 2.0, Color(0.0, 0.0, 0.0, 0.18))
		_draw_circle_on_image(visual_image, center, radius, shape["visual_tint"])
		_draw_circle_outline_on_image(visual_image, center, radius, Utils.MAP_CIRCLE_RIM, 3)
		_draw_circle_on_image(color_map, center, radius, shape["lookup_color"])

	province_lookup_image = color_map
	_apply_unwired_grey_overlay(visual_image, color_map)
	visual_map_texture = ImageTexture.create_from_image(visual_image)
	_clear_highlight_texture()


func _load_map_images() -> bool:
	# Attempts to load artist-delivered visual + lookup bitmaps declared by the
	# subclass via _get_map_visual_bitmap_path() / _get_map_lookup_bitmap_path().
	#
	# Returns true iff both bitmaps loaded successfully and their dimensions
	# match. On success: sets visual_map_texture + province_lookup_image,
	# overrides map_origin to Vector2.ZERO and map_canvas_size to the bitmap
	# dimensions (so authored anchors are interpreted in bitmap-pixel coords),
	# and clears any stale highlight texture.
	#
	# Returns false on any failure — caller falls back to circle generation.
	# Deeper asset validation (color-map vs registry coverage, artifact pixels,
	# etc.) is §4.3's job; this routine only checks that the files exist, load,
	# and agree on size.
	var visual_path = _get_map_visual_bitmap_path()
	var lookup_path = _get_map_lookup_bitmap_path()
	if visual_path == "" or lookup_path == "":
		return false

	var visual_image = _load_bitmap_texture_image(visual_path, "visual")
	if visual_image == null:
		return false

	var lookup_image = _load_bitmap_texture_image(lookup_path, "lookup")
	if lookup_image == null:
		return false

	if visual_image.get_size() != lookup_image.get_size():
		_report_bitmap_load_error_once(
			"Map visual/lookup bitmap size mismatch: visual=%s lookup=%s" %
			[visual_image.get_size(), lookup_image.get_size()]
		)
		return false

	if not _validate_lookup_bitmap_image(lookup_image, lookup_path):
		return false

	# Bitmap mode convention: the bitmap's (0, 0) is the map origin in world
	# coords, and anchors in the province registry are authored in bitmap-pixel
	# coords. _build_province_shapes() already populated province_color_lookup
	# from the registry, so hit detection via province_lookup_image.get_pixel()
	# + province_color_lookup keeps working unchanged.
	map_origin = Vector2.ZERO
	map_canvas_size = Vector2(visual_image.get_size())
	province_lookup_image = lookup_image
	_bitmap_mode = true
	_apply_unwired_grey_overlay(visual_image, lookup_image)
	# Slice 7.5 fold: mipmaps let the linear filter minify without shimmer at
	# low zoom (one-time load cost; the lookup image stays mip-less/NEAREST).
	visual_image.generate_mipmaps()
	visual_map_texture = ImageTexture.create_from_image(visual_image)
	_clear_highlight_texture()
	return true


func _load_bitmap_texture_image(resource_path: String, label: String) -> Image:
	if not ResourceLoader.exists(resource_path):
		_report_bitmap_load_error_once("Map %s bitmap resource missing: %s" % [label, resource_path])
		return null

	var resource = ResourceLoader.load(resource_path)
	if resource == null:
		_report_bitmap_load_error_once("Failed to load map %s bitmap resource: %s" % [label, resource_path])
		return null

	var texture := resource as Texture2D
	if texture == null:
		_report_bitmap_load_error_once("Map %s bitmap is not a Texture2D: %s" % [label, resource_path])
		return null

	var image := texture.get_image()
	if image == null or image.get_width() <= 0 or image.get_height() <= 0:
		_report_bitmap_load_error_once("Map %s bitmap returned no image data: %s" % [label, resource_path])
		return null

	return image


func _validate_lookup_bitmap_image(lookup_image: Image, lookup_path: String) -> bool:
	var no_province_key = _color_to_key(NO_PROVINCE_COLOR)
	var seen_region_keys := {}

	for y in range(lookup_image.get_height()):
		for x in range(lookup_image.get_width()):
			var pixel_key = _color_to_key(lookup_image.get_pixel(x, y))
			if pixel_key == no_province_key:
				continue
			if not province_color_lookup.has(pixel_key):
				_report_bitmap_load_error_once(
					"Map lookup bitmap has unmapped province color %s at (%d, %d): %s" %
					[pixel_key, x, y, lookup_path]
				)
				return false
			seen_region_keys[pixel_key] = true

	for pixel_key in province_color_lookup.keys():
		if not seen_region_keys.has(pixel_key):
			_report_bitmap_load_error_once(
				"Map lookup bitmap is missing province color %s (%s): %s" %
				[pixel_key, province_color_lookup[pixel_key], lookup_path]
			)
			return false

	return true


func _report_bitmap_load_error_once(message: String) -> void:
	if _bitmap_load_error_latch.has(message):
		return
	_bitmap_load_error_latch[message] = true
	push_error(message)


func _vector_from_array(values, fallback: Vector2) -> Vector2:
	if values is Array and values.size() >= 2:
		return Vector2(float(values[0]), float(values[1]))
	return fallback


func _color_from_rgb_array(values, fallback: Color) -> Color:
	if values is Array and values.size() >= 3:
		return Color8(int(values[0]), int(values[1]), int(values[2]), 255)
	return fallback


func _fallback_lookup_color(region_name: String) -> Color:
	var hash_value = abs(region_name.hash())
	return Color8(
		55 + (hash_value % 180),
		55 + (int(hash_value / 3) % 180),
		55 + (int(hash_value / 7) % 180),
		255
	)


func _color_to_key(color: Color) -> String:
	return "%s,%s,%s" % [
		int(round(color.r * 255.0)),
		int(round(color.g * 255.0)),
		int(round(color.b * 255.0)),
	]


func _is_region_wired(region_name: String) -> bool:
	# §4.4: unwired provinces render in grey tint, hover shows "(not yet in
	# play)", and clicks are suppressed. Regions not in province_shapes
	# (legacy paths without registry data) default to wired so existing
	# behavior is preserved.
	if not province_shapes.has(region_name):
		return true
	return bool(province_shapes[region_name].get("wired", true))


func _unwired_lookup_keys() -> Dictionary:
	# Returns a set (dict-as-set) of lookup-color keys belonging to unwired
	# provinces, used to stamp the grey overlay onto the visual image in one
	# pass.
	var keys := {}
	for color_key in province_color_lookup.keys():
		var region_name = province_color_lookup[color_key]
		if not _is_region_wired(region_name):
			keys[color_key] = true
	return keys


func _apply_unwired_grey_overlay(visual_image: Image, lookup_image: Image) -> void:
	# §4.4: blend UNWIRED_GREY_COLOR over every visual pixel whose lookup color
	# belongs to an unwired province. Runs after either the bitmap loader or
	# the circle fallback has populated visual_image, so the tint applies
	# uniformly regardless of source. No-op when every province is wired.
	if visual_image == null or lookup_image == null:
		return
	var unwired_keys := _unwired_lookup_keys()
	if unwired_keys.is_empty():
		return
	if visual_image.get_size() != lookup_image.get_size():
		return
	var width = lookup_image.get_width()
	var height = lookup_image.get_height()
	for y in range(height):
		for x in range(width):
			var pixel_key = _color_to_key(lookup_image.get_pixel(x, y))
			if not unwired_keys.has(pixel_key):
				continue
			var base = visual_image.get_pixel(x, y)
			var tinted = base.lerp(UNWIRED_GREY_COLOR, UNWIRED_GREY_BLEND)
			tinted.a = base.a
			visual_image.set_pixel(x, y, tinted)


func _draw_circle_on_image(image: Image, center: Vector2, radius: float, color: Color):
	var start_x = max(0, int(floor(center.x - radius)))
	var end_x = min(image.get_width() - 1, int(ceil(center.x + radius)))
	var start_y = max(0, int(floor(center.y - radius)))
	var end_y = min(image.get_height() - 1, int(ceil(center.y + radius)))
	var radius_sq = radius * radius

	for y in range(start_y, end_y + 1):
		for x in range(start_x, end_x + 1):
			var delta = Vector2(float(x) + 0.5, float(y) + 0.5) - center
			if delta.length_squared() <= radius_sq:
				image.set_pixel(x, y, color)


func _draw_circle_outline_on_image(image: Image, center: Vector2, radius: float, color: Color, width: int = 2):
	var outer_radius = radius
	var inner_radius = max(radius - float(width), 0.0)
	var outer_sq = outer_radius * outer_radius
	var inner_sq = inner_radius * inner_radius
	var start_x = max(0, int(floor(center.x - outer_radius)))
	var end_x = min(image.get_width() - 1, int(ceil(center.x + outer_radius)))
	var start_y = max(0, int(floor(center.y - outer_radius)))
	var end_y = min(image.get_height() - 1, int(ceil(center.y + outer_radius)))

	for y in range(start_y, end_y + 1):
		for x in range(start_x, end_x + 1):
			var delta = Vector2(float(x) + 0.5, float(y) + 0.5) - center
			var dist_sq = delta.length_squared()
			if dist_sq <= outer_sq and dist_sq >= inner_sq:
				image.set_pixel(x, y, color)


func _clear_highlight_texture():
	if _highlight_material != null:
		_highlight_material.set_shader_parameter("hover_key", HIGHLIGHT_KEY_NONE)
		return
	highlight_map_texture = null
	if highlight_map_layer != null:
		highlight_map_layer.texture = null


func _lookup_key_for(region_name: String) -> Vector3:
	# The shader's match key for a province: its lookup-mask color as a vec3.
	# Unknown/empty names return the sentinel that matches nothing.
	if region_name == "" or not province_shapes.has(region_name):
		return HIGHLIGHT_KEY_NONE
	var lookup = province_shapes[region_name].get("lookup_color", null)
	if lookup == null:
		return HIGHLIGHT_KEY_NONE
	return Vector3(lookup.r, lookup.g, lookup.b)


func set_selected_region(region_name: String):
	# UX pass July 16: the clicked province stays lit while the Region Action
	# Panel is open (cleared with ""). Bitmap-shader maps only — the legacy
	# circle fixture keeps hover-only feedback. A fresh selection fires a brief
	# brightness pulse so the click visibly "took".
	selected_region = region_name if province_shapes.has(region_name) else ""
	if _highlight_material == null:
		return
	_highlight_material.set_shader_parameter("selected_key", _lookup_key_for(selected_region))
	if _select_pulse_tween != null and _select_pulse_tween.is_valid():
		_select_pulse_tween.kill()
	_select_pulse_tween = null
	if selected_region == "":
		_highlight_material.set_shader_parameter("selected_boost", 0.0)
		return
	_highlight_material.set_shader_parameter("selected_boost", 1.0)
	_select_pulse_tween = create_tween()
	_select_pulse_tween.tween_method(
		func(v): _highlight_material.set_shader_parameter("selected_boost", v),
		1.0, 0.0, 0.45
	).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)


func _refresh_highlight_texture():
	if highlight_map_layer == null:
		return
	# Shader path: one uniform write, no per-pixel CPU work (G4 budget shape).
	if _highlight_material != null:
		_highlight_material.set_shader_parameter("hover_key", _lookup_key_for(hovered_region))
		return
	if hovered_region == "" or not province_shapes.has(hovered_region) or map_canvas_size == Vector2.ZERO:
		_clear_highlight_texture()
		return

	var image_width = max(1, int(ceil(map_canvas_size.x)))
	var image_height = max(1, int(ceil(map_canvas_size.y)))
	var highlight_image = Image.create(image_width, image_height, false, Image.FORMAT_RGBA8)
	highlight_image.fill(Color(0, 0, 0, 0))
	var shape: Dictionary = province_shapes[hovered_region]
	var center: Vector2 = shape["center"] - map_origin
	var radius = float(shape["radius"]) + 5.0
	_draw_circle_on_image(highlight_image, center, radius, Color(1.0, 0.94, 0.78, 0.12))
	_draw_circle_outline_on_image(highlight_image, center, radius, Color(1.0, 0.9, 0.62, 0.85), 4)
	highlight_map_texture = ImageTexture.create_from_image(highlight_image)
	highlight_map_layer.texture = highlight_map_texture


func _make_desk_surface() -> ColorRect:
	"""The leather desk: a full-rect ColorRect under the map's display, drawn
	by DESK_SHADER. Null when the leather cannot be loaded — the parchment
	margin then shows as it always did."""
	var hide: Texture2D = load(Utils.UI_LEATHER)
	if hide == null:
		return null
	var shader := Shader.new()
	shader.code = DESK_SHADER
	var material := ShaderMaterial.new()
	material.shader = shader
	material.set_shader_parameter("leather", hide)
	material.set_shader_parameter("tint", Utils.UI_DESK_TINT)
	var desk := ColorRect.new()
	desk.name = "DeskSurface"
	desk.mouse_filter = Control.MOUSE_FILTER_IGNORE
	desk.set_anchors_preset(Control.PRESET_FULL_RECT)
	desk.color = Utils.UI_DESK_TINT
	desk.material = material
	return desk


func _sheet_rect() -> Rect2:
	return Rect2(map_origin - world_bounds.position, map_canvas_size)


func _make_sheet_shadow() -> Panel:
	"""The map sheet's shadow on the desk: a box with no centre, UNDER the art
	(the art covers its inner half). Black, so the transparent map viewport's
	premultiplied alpha composites it true."""
	var box := StyleBoxFlat.new()
	box.draw_center = false
	box.shadow_size = SHEET_SHADOW_PX
	box.shadow_color = Color(0, 0, 0, 0.6)
	box.shadow_offset = Vector2(0, SHEET_SHADOW_PX * 0.3)
	var shadow := Panel.new()
	shadow.name = "SheetShadow"
	shadow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var rect := _sheet_rect()
	shadow.position = rect.position
	shadow.size = rect.size
	shadow.z_index = -3
	shadow.add_theme_stylebox_override("panel", box)
	return shadow


func _make_sheet_neatline() -> Control:
	"""The sheet's neatline: a rule at its edge and a fillet inside it, drawn
	over the art in its own ink."""
	var rect := _sheet_rect()
	var holder := Control.new()
	holder.name = "SheetNeatline"
	holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.position = rect.position
	holder.size = rect.size
	holder.z_index = -2
	for spec in [[0.0, SHEET_RULE_PX, 1.0], [SHEET_FILLET_INSET_PX, 2, 0.7]]:
		var box := StyleBoxFlat.new()
		box.draw_center = false
		box.set_border_width_all(int(spec[1]))
		box.border_color = Color(SHEET_INK.r, SHEET_INK.g, SHEET_INK.b, SHEET_INK.a * float(spec[2]))
		var rule := Panel.new()
		rule.mouse_filter = Control.MOUSE_FILTER_IGNORE
		rule.position = Vector2(float(spec[0]), float(spec[0]))
		rule.size = rect.size - Vector2(float(spec[0]), float(spec[0])) * 2.0
		rule.add_theme_stylebox_override("panel", box)
		holder.add_child(rule)
	return holder


func _create_scene_layers():
	viewport_background = ColorRect.new()
	viewport_background.name = "ViewportBackground"
	viewport_background.mouse_filter = Control.MOUSE_FILTER_IGNORE
	viewport_background.set_anchors_preset(Control.PRESET_FULL_RECT)
	viewport_background.color = MAP_BACKGROUND_COLOR
	if _bitmap_mode:
		viewport_background.color = BITMAP_LETTERBOX_COLOR
	add_child(viewport_background)
	# Session UI: the desk lies over the parchment margin (bitmap art only).
	desk_surface = _make_desk_surface() if (_bitmap_mode and DESK_SURFACE) else null
	if desk_surface != null:
		add_child(desk_surface)

	# UI-2 Part 2 — native-resolution map under content_scale_factor.
	# The SubViewport is hosted directly (no stretch-drawing SubViewportContainer)
	# and sized to PHYSICAL pixels (logical size * content_scale_factor) by
	# _refresh_map_viewport_resolution(). A dedicated TextureRect scales its
	# texture (STRETCH_SCALE) into the logical full-rect — 1 render texel : 1
	# physical pixel = crisp at any UI scale. The old container stretch-drew a
	# logical-sized render target which the global content scale then magnified
	# (soft at scale > 1.0). Input is handled by this Control's own _input(), so
	# dropping the container's input routing is intentional.
	map_viewport = SubViewport.new()
	map_viewport.name = "MapViewport"
	map_viewport.disable_3d = true
	map_viewport.handle_input_locally = false
	map_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	map_viewport.transparent_bg = true
	add_child(map_viewport)

	map_display = TextureRect.new()
	map_display.name = "MapDisplay"
	map_display.mouse_filter = Control.MOUSE_FILTER_IGNORE
	map_display.set_anchors_preset(Control.PRESET_FULL_RECT)
	map_display.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	map_display.stretch_mode = TextureRect.STRETCH_SCALE
	map_display.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	map_display.texture = map_viewport.get_texture()
	add_child(map_display)

	_refresh_map_viewport_resolution()

	map_root = Node2D.new()
	map_root.name = "MapRoot"
	map_viewport.add_child(map_root)

	map_camera = Camera2D.new()
	map_camera.name = "MapCamera"
	map_camera.enabled = true
	map_camera.anchor_mode = Camera2D.ANCHOR_MODE_DRAG_CENTER
	map_root.add_child(map_camera)

	world_layer = Control.new()
	world_layer.name = "WorldLayer"
	world_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	world_layer.show_behind_parent = true
	world_layer.position = world_bounds.position
	world_layer.size = world_bounds.size
	map_root.add_child(world_layer)

	visual_map_layer = TextureRect.new()
	visual_map_layer.name = "VisualMapLayer"
	visual_map_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	visual_map_layer.position = map_origin - world_bounds.position
	visual_map_layer.size = map_canvas_size
	visual_map_layer.stretch_mode = TextureRect.STRETCH_SCALE
	# Slice 7.5 fold: the commissioned art scales smoothly (mipmapped linear
	# — NEAREST was blocky zoomed in and shimmered minified). The legacy
	# circle canvas keeps hard NEAREST edges. The owner-fill layer must stay
	# NEAREST regardless: filtering would blend province lookup keys at
	# borders and break the shader's exact palette match.
	visual_map_layer.texture_filter = (
		CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS if _bitmap_mode
		else CanvasItem.TEXTURE_FILTER_NEAREST
	)
	visual_map_layer.z_index = -2
	visual_map_layer.texture = visual_map_texture
	sheet_shadow = null
	sheet_neatline = null
	if desk_surface != null:
		sheet_shadow = _make_sheet_shadow()
		world_layer.add_child(sheet_shadow)
	world_layer.add_child(visual_map_layer)
	if desk_surface != null:
		sheet_neatline = _make_sheet_neatline()
		world_layer.add_child(sheet_neatline)

	_create_owner_fill_layer()
	_create_camp_fill_layer()
	_create_reach_fill_layer()

	highlight_map_layer = TextureRect.new()
	highlight_map_layer.name = "ProvinceHighlightLayer"
	highlight_map_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	highlight_map_layer.position = map_origin - world_bounds.position
	highlight_map_layer.size = map_canvas_size
	highlight_map_layer.stretch_mode = TextureRect.STRETCH_SCALE
	highlight_map_layer.z_index = -1
	_highlight_material = null
	if _bitmap_mode and province_lookup_image != null:
		# Shader path: the layer displays the lookup mask itself and the shader
		# lights matching fragments. NEAREST is mandatory — filtering would
		# blend lookup keys at borders and break the exact palette match (same
		# rule as the owner-fill layer).
		highlight_map_layer.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		highlight_map_layer.texture = ImageTexture.create_from_image(province_lookup_image)
		var highlight_shader = Shader.new()
		highlight_shader.code = HIGHLIGHT_SHADER
		_highlight_material = ShaderMaterial.new()
		_highlight_material.shader = highlight_shader
		_highlight_material.set_shader_parameter("hover_key", _lookup_key_for(hovered_region))
		_highlight_material.set_shader_parameter("selected_key", _lookup_key_for(selected_region))
		_highlight_material.set_shader_parameter("selected_boost", 0.0)
		highlight_map_layer.material = _highlight_material
	else:
		highlight_map_layer.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		highlight_map_layer.texture = highlight_map_texture
	world_layer.add_child(highlight_map_layer)

	connection_layer = MapConnectionLayer.new()
	connection_layer.name = "ConnectionLayer"
	connection_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	connection_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	connection_layer.z_index = 0
	world_layer.add_child(connection_layer)

	region_layer = Control.new()
	region_layer.name = "RegionLayer"
	region_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	region_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	region_layer.z_index = 1
	world_layer.add_child(region_layer)

	# UI-5: war-table pieces — tin-flat standees at marshal anchors. A Node2D
	# (not a Control) so it can y-sort its children by depth and each piece can
	# tween. z_index 2 = above the province art/region fills, and — added BEFORE
	# force_layer (same z) — it draws UNDER the marshal name labels so text stays
	# readable over the pieces. Bitmap-art maps only (the war-table fantasy is on
	# the commissioned map); the legacy circle fixture keeps its square icons.
	pieces_layer = null
	if _bitmap_mode and WarTablePiece.pieces_available():
		pieces_layer = Node2D.new()
		pieces_layer.name = "WarTablePieceLayer"
		pieces_layer.y_sort_enabled = true
		pieces_layer.z_index = 2
		world_layer.add_child(pieces_layer)

	force_layer = Control.new()
	force_layer.name = "ForceLayer"
	force_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	force_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	force_layer.z_index = 2
	world_layer.add_child(force_layer)

	garrison_layer = Control.new()
	garrison_layer.name = "GarrisonLayer"
	garrison_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	garrison_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	garrison_layer.z_index = 3
	world_layer.add_child(garrison_layer)

	# Slice 7.5 (DEF-11, screen-space fold): zoom-LOD name labels — a SCREEN-
	# SPACE overlay (sibling of the tooltip layer) that re-projects world
	# anchors through the camera transform each draw. NOT a world_layer child:
	# world-space text rasterized glyphs at tiny world font sizes and the
	# camera scaled them up blurry, and constant-screen-size labels read as
	# "shrinking" while the map grew. Bitmap-art maps only — the legacy circle
	# map draws its own per-region labels in _build_region_nodes.
	map_label_layer = null
	if _bitmap_mode:
		map_label_layer = MapLabelLayer.new()
		map_label_layer.name = "MapLabelLayer"
		map_label_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
		map_label_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
		map_label_layer.z_index = 50
		map_label_layer.setup(self)
		add_child(map_label_layer)
		# Re-apply any UI rects pushed before the layer existed.
		if not _ui_avoid_global_rects.is_empty():
			map_label_layer.set_ui_avoid_rects(_ui_avoid_global_rects)

	# CC-3: the ORDER layer — the selected corps' ring and the ghost road,
	# screen-space like the labels (crisp at every zoom), above the names and
	# below the tooltip.
	order_layer = MapOrderLayer.new()
	order_layer.name = "MapOrderLayer"
	order_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	order_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	order_layer.z_index = 60
	order_layer.setup(self)
	add_child(order_layer)
	_forward_plate_rects()   # row FUN, FUN-5 (FUN5-16/18)

	tooltip_layer = MapTooltipLayer.new()
	tooltip_layer.name = "TooltipLayer"
	tooltip_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	tooltip_layer.set_anchors_preset(Control.PRESET_FULL_RECT)
	tooltip_layer.z_index = MAP_TOOLTIP_Z
	add_child(tooltip_layer)
	tooltip_layer.set_panels(_ui_avoid_global_rects)   # row FUN, FUN-5 (FUN5-22)


func _create_owner_fill_layer():
	# Map Slice 6: political ownership fills. Same z_index as the visual layer
	# but a later sibling, so it draws above the terrain art and below the
	# hover highlight (z -1). Skipped entirely on the circle-fallback path.
	owner_fill_layer = null
	if not _bitmap_mode or province_lookup_image == null:
		return
	if province_shapes.size() > OWNER_FILL_MAX_PROVINCES:
		push_error(
			"Owner-fill palette holds %d provinces; registry has %d — the overflow will never tint" %
			[OWNER_FILL_MAX_PROVINCES, province_shapes.size()]
		)

	owner_fill_layer = TextureRect.new()
	owner_fill_layer.name = "OwnerFillLayer"
	owner_fill_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	owner_fill_layer.position = map_origin - world_bounds.position
	owner_fill_layer.size = map_canvas_size
	owner_fill_layer.stretch_mode = TextureRect.STRETCH_SCALE
	owner_fill_layer.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	owner_fill_layer.z_index = -2
	owner_fill_layer.texture = ImageTexture.create_from_image(province_lookup_image)

	var shader = Shader.new()
	shader.code = OWNER_FILL_SHADER
	var fill_material = ShaderMaterial.new()
	fill_material.shader = shader

	# Both palette arrays MUST iterate _owner_fill_province_order so slot i's
	# lookup color and owner color describe the same province. Arrays are
	# always uploaded at exactly OWNER_FILL_MAX_PROVINCES entries — a short
	# upload would leave zeroed tail slots.
	_owner_fill_province_order = []
	var lookups := PackedColorArray()
	lookups.resize(OWNER_FILL_MAX_PROVINCES)
	for region_name in province_shapes:
		if _owner_fill_province_order.size() >= OWNER_FILL_MAX_PROVINCES:
			break
		_owner_fill_province_order.append(region_name)
	for i in range(_owner_fill_province_order.size()):
		lookups[i] = province_shapes[_owner_fill_province_order[i]]["lookup_color"]
	fill_material.set_shader_parameter("lookup_colors", lookups)
	fill_material.set_shader_parameter("province_count", _owner_fill_province_order.size())
	fill_material.set_shader_parameter("fill_strength", OWNER_FILL_STRENGTH)
	owner_fill_layer.material = fill_material
	world_layer.add_child(owner_fill_layer)

	_refresh_owner_fill_palette()


func _refresh_owner_fill_palette():
	# G4 hot path: an ownership change costs one <=128-entry uniform upload.
	# Called on every update_all_regions/update_region, including the legacy
	# circle map where no owner layer exists — must no-op there.
	if owner_fill_layer == null:
		return
	var owners := PackedColorArray()
	owners.resize(OWNER_FILL_MAX_PROVINCES)
	for i in range(_owner_fill_province_order.size()):
		var region_name: String = _owner_fill_province_order[i]
		var owner_color := Color(0, 0, 0, 0)
		if region_controllers.has(region_name) and _is_region_wired(region_name):
			var controller = str(region_controllers[region_name])
			owner_color = Utils.NATION_COLORS.get(controller, Utils.COLOR_ENEMY_DEFAULT)
			if _map_fill_mode == "fear":
				owner_color = fear_color(controller)
			elif _map_fill_mode == "sea":
				owner_color = SEA_MODE_LAND   # row FUN, FUN-5: the land pale, the water read
		# Map Slice 7: province-level fog rides the same palette entry (legacy
		# parity with the circle map's FogOverlay panels). rgb lerps toward the
		# fog color by its alpha (scaled by FOG_HUE_LERP_SCALE since Slice 7.5
		# so the national hue survives the wash — DEF-10); alpha takes the max
		# so unknown-but-unowned provinces still get a dark wash over the raw
		# art. Pure per-province color math ahead of the SAME single uniform
		# upload — the G4 re-tint budget (no per-pixel work) is preserved.
		var visibility := str(region_visibility.get(region_name, "full"))
		var fog: Color = FOG_OVERLAYS.get(visibility, FOG_OVERLAYS["full"])
		if fog.a > 0.0:
			var hue_wash: float = fog.a * FOG_HUE_LERP_SCALE
			owner_color = Color(
				lerpf(owner_color.r, fog.r, hue_wash),
				lerpf(owner_color.g, fog.g, hue_wash),
				lerpf(owner_color.b, fog.b, hue_wash),
				maxf(owner_color.a, fog.a)
			)
		owners[i] = owner_color
	owner_fill_layer.material.set_shader_parameter("owner_colors", owners)


func _create_camp_fill_layer():
	# S14E-D10: the Descent camp's wash — the reach tint's own pattern (one
	# <=128-entry uniform upload, the owner fill's lookup texture and palette
	# order, no second copy of the mask), created BEFORE the reach tint so a
	# selected corps' reach draws over it. Hidden until the camp counts.
	camp_fill_layer = null
	if owner_fill_layer == null:
		return
	camp_fill_layer = TextureRect.new()
	camp_fill_layer.name = "CampFillLayer"
	camp_fill_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	camp_fill_layer.position = owner_fill_layer.position
	camp_fill_layer.size = owner_fill_layer.size
	camp_fill_layer.stretch_mode = TextureRect.STRETCH_SCALE
	camp_fill_layer.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	camp_fill_layer.z_index = -2
	camp_fill_layer.texture = owner_fill_layer.texture
	var shader = Shader.new()
	shader.code = REACH_FILL_SHADER
	var camp_material = ShaderMaterial.new()
	camp_material.shader = shader
	var lookups := PackedColorArray()
	lookups.resize(OWNER_FILL_MAX_PROVINCES)
	for i in range(_owner_fill_province_order.size()):
		lookups[i] = province_shapes[_owner_fill_province_order[i]]["lookup_color"]
	camp_material.set_shader_parameter("lookup_colors", lookups)
	camp_material.set_shader_parameter("province_count", _owner_fill_province_order.size())
	camp_fill_layer.material = camp_material
	camp_fill_layer.visible = false
	world_layer.add_child(camp_fill_layer)


func _refresh_camp_fill() -> void:
	"""S14E-D10: one palette upload per payload — each camp province washed
	(`camp` in its region data, which the backend stamps ONLY while the camp
	counts: France at war with an island power, 40,000 men standing in the
	camp), the staged descent a shade stronger. Nothing counting, nothing
	shown: the layer hides and costs nothing."""
	if camp_fill_layer == null:
		return
	var washes := PackedColorArray()
	washes.resize(OWNER_FILL_MAX_PROVINCES)
	# S14E-X197 (the re-play's P2): a resized PackedColorArray is OPAQUE BLACK
	# by default, and the shader paints every province its slot's colour — so
	# every province outside the camp went black. Clear first; the reach layer
	# never met this because it sets every slot.
	washes.fill(Color.TRANSPARENT)
	var any_camp := false
	for i in range(_owner_fill_province_order.size()):
		var region_name: String = _owner_fill_province_order[i]
		var data: Dictionary = region_full_data.get(region_name, {})
		if bool(data.get("camp", false)):
			washes[i] = Utils.MAP_CAMP_WASH_STAGED if bool(data.get("camp_staged", false)) else Utils.MAP_CAMP_WASH
			any_camp = true
	camp_fill_layer.material.set_shader_parameter("band_colors", washes)
	camp_fill_layer.visible = any_camp


func _create_reach_fill_layer():
	# CC-3: the reach tint — a later sibling of the owner fill at its z, so it
	# draws over the ownership colours and under the hover highlight (z -1).
	# It shares the owner fill's lookup texture and palette order (no second
	# copy of the mask); bitmap maps only, like the owner fill.
	reach_fill_layer = null
	if owner_fill_layer == null:
		return
	reach_fill_layer = TextureRect.new()
	reach_fill_layer.name = "ReachFillLayer"
	reach_fill_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	reach_fill_layer.position = owner_fill_layer.position
	reach_fill_layer.size = owner_fill_layer.size
	reach_fill_layer.stretch_mode = TextureRect.STRETCH_SCALE
	reach_fill_layer.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	reach_fill_layer.z_index = -2
	reach_fill_layer.texture = owner_fill_layer.texture
	var shader = Shader.new()
	shader.code = REACH_FILL_SHADER
	var reach_material = ShaderMaterial.new()
	reach_material.shader = shader
	var lookups := PackedColorArray()
	lookups.resize(OWNER_FILL_MAX_PROVINCES)
	for i in range(_owner_fill_province_order.size()):
		lookups[i] = province_shapes[_owner_fill_province_order[i]]["lookup_color"]
	reach_material.set_shader_parameter("lookup_colors", lookups)
	reach_material.set_shader_parameter("province_count", _owner_fill_province_order.size())
	reach_fill_layer.material = reach_material
	reach_fill_layer.visible = false
	world_layer.add_child(reach_fill_layer)


static func order_band(turns: int) -> int:
	"""CC-3: the ETA band of a march of `turns` (`ORDER_BAND_COLORS`)."""
	if turns <= 0:
		return 0
	if turns == 1:
		return 1
	if turns <= 3:
		return 2
	return 3


func _refresh_reach_fill() -> void:
	"""CC-3: one palette upload per selection — each province its band's
	colour, the selected corps' own province clear, the rest washed dark.
	Shown only while a corps is selected and his reach has come back taken
	(a corps that cannot march today tints nothing: the strip says why)."""
	if reach_fill_layer == null:
		return
	if order_selected == "" or not _order_reach_ok:
		reach_fill_layer.visible = false
		return
	var home := _order_home_region()
	var bands := PackedColorArray()
	bands.resize(OWNER_FILL_MAX_PROVINCES)
	for i in range(_owner_fill_province_order.size()):
		var region_name: String = _owner_fill_province_order[i]
		if _order_bands.has(region_name):
			bands[i] = ORDER_BAND_COLORS[int(_order_bands[region_name])]
		elif region_name == home:
			bands[i] = Color(0, 0, 0, 0)
		else:
			bands[i] = ORDER_OUT_OF_REACH
	reach_fill_layer.material.set_shader_parameter("band_colors", bands)
	reach_fill_layer.visible = true


func recenter_view() -> void:
	"""FA-N56 (slice 13): the public door for Home / Alt+Home.

	`_unhandled_input` returns the moment a LineEdit holds focus, and the
	client re-grabs the command line at 35 sites — so the map keys the boot
	help advertises are dead in the game's dominant state, and re-emitting
	the key event cannot help because it lands on the same guard. The focused
	path therefore CALLS, and these are the doors it calls through.
	"""
	# UXR-D3: a zoom still easing in would carry the camera off the centre.
	if zoom_tween:
		zoom_tween.kill()
	_center_view_on_map()


func fit_europe() -> void:
	"""UXR-D3 (Pre-Deploy S9b): the ⌂ chip — the whole theatre: the boot's
	contain-fit zoom AND the map's centre (Home only re-centres). A zoom
	still easing in (the wheel, + / −) is stopped first, or its tween would
	land after the fit and undo it (found by the driven harness: + three
	times, then ⌂, read 0.97 where the fit is 0.90)."""
	if zoom_tween:
		zoom_tween.kill()
	_set_camera_zoom_level(_get_initial_zoom_level())
	_center_view_on_map()


func is_at_min_zoom() -> bool:
	"""UXR3-12 (S12): the view cannot zoom out any further."""
	return _zoom_level <= min_zoom + 0.0001


func is_fit_view() -> bool:
	"""UXR3-12 (S12): the view ⌂ would produce — the contain-fit zoom with the
	map centred — is the view on screen. (At the fit the camera's clamp
	centres both axes, so the zoom decides it; the position is read too.)"""
	if map_camera == null:
		return true
	if absf(_zoom_level - _get_initial_zoom_level()) > 0.0001:
		return false
	if map_canvas_size == Vector2.ZERO:
		return false
	var centre: Vector2 = _clamp_camera_position(map_origin + map_canvas_size / 2.0)
	return map_camera.position.distance_to(centre) < 1.0


func zoom_step(zoom_in: bool) -> void:
	"""FA-N56: the public door for +/- and Alt+/-. Zooms about the same
	screen centre the unfocused arm uses, so both routes agree."""
	var screen_center := global_position + _view_centre()
	_zoom_at_point(screen_center,
		1.0 + ZOOM_SPEED if zoom_in else 1.0 - ZOOM_SPEED)


func cycle_map_fill_mode() -> String:
	# Slice 7.5 (DEF-12 cheap tier): M key cycles blended -> political ->
	# terrain. Returns the new mode key so callers can surface it.
	# Row FUN, FUN-2: a world without the fear rules sends no `court_fear` —
	# its cycle skips the fear mode rather than paint every court one slate.
	# Row FUN, FUN-5: and one without the sea rules skips the sea mode — the
	# next mode a world can show, so a skipped fear mode never hides the sea.
	var idx: int = MAP_FILL_MODE_ORDER.find(_map_fill_mode)
	for _step in range(MAP_FILL_MODE_ORDER.size()):
		idx = (idx + 1) % MAP_FILL_MODE_ORDER.size()
		if map_fill_mode_available(str(MAP_FILL_MODE_ORDER[idx])):
			break
	_map_fill_mode = MAP_FILL_MODE_ORDER[idx]
	_apply_map_fill_mode()
	return _map_fill_mode


func map_fill_mode_available(mode: String) -> bool:
	"""Row FUN, FUN-5: whether this world can show `mode` — the fear mode needs
	the fear rules (`court_fear`), the sea mode the sea rules (`seas`)."""
	if mode == "fear":
		return not court_fear.is_empty()
	if mode == "sea":
		return _has_sea_rows()
	return MAP_FILL_MODE_ORDER.has(mode)


func set_map_fill_mode(mode: String) -> String:
	"""Row FUN, FUN-5: show `mode` at once (a strait's mark opens the sea map);
	a mode this world cannot show leaves the map as it is. Returns the mode."""
	if map_fill_mode_available(mode) and mode != _map_fill_mode:
		_map_fill_mode = mode
		_apply_map_fill_mode()
	return _map_fill_mode


func _has_sea_rows() -> bool:
	var seas = naval_overlay.get("seas", [])
	return seas is Array and not (seas as Array).is_empty()


func _apply_map_fill_mode():
	# One fill_strength uniform write — the same G4 budget shape as the
	# palette upload; no-ops on the legacy circle map (no owner layer).
	if owner_fill_layer == null:
		return
	owner_fill_layer.material.set_shader_parameter(
		"fill_strength", MAP_FILL_MODE_STRENGTHS[_map_fill_mode]
	)
	# Row FUN, FUN-2: the fear mode paints other colours — re-upload the palette
	# (one upload, as an ownership change costs) on the way in and out of it.
	_refresh_owner_fill_palette()
	# Row FUN, FUN-5: the sea mode tints every sea route and grows the straits'
	# marks — both re-read on the way in and out of it.
	if connection_layer != null:
		_build_connection_nodes()
	_refresh_sea_marks()


func fear_color(controller: String) -> Color:
	"""Row FUN, FUN-2: a court's colour in the "Who fears you" mode — France and
	its vassals (`fear_house`) slate; a court calm at 0, amber as its fear nears
	the line, red once past it; a holder that is neither, a neutral grey."""
	if fear_house.has(controller):
		return FEAR_HOUSE
	if not court_fear.has(controller):
		return FEAR_NONE
	var fear := float(court_fear.get(controller, 0))
	var line := float(maxi(fear_line, 1))
	if fear > line:
		return FEAR_PAST
	return FEAR_CALM.lerp(FEAR_NEAR, clampf(fear / line, 0.0, 1.0))


func update_court_fear(fear: Dictionary, line: int = 50, house: Array = []) -> void:
	"""Row FUN, FUN-2: the summary's `court_fear`, `fear_line` and `fear_house` —
	repainted at once only while the fear mode shows (the other modes never read
	it). A world that sends no fear (a save without the rules) leaves the fear
	mode for the first one, and says so (`map_mode_changed`)."""
	court_fear = fear if fear is Dictionary else {}
	fear_line = line
	fear_house = house if house is Array else []
	if _map_fill_mode == "fear":
		if court_fear.is_empty():
			_map_fill_mode = MAP_FILL_MODE_ORDER[0]
			_apply_map_fill_mode()
			map_mode_changed.emit(_map_fill_mode)
		else:
			_refresh_owner_fill_palette()


func _refresh_map_labels():
	# Slice 7.5 (DEF-11): rebuild both label tiers from the same ownership
	# state the owner fill renders (region_controllers) — labels can never
	# reveal more than the fill already tints. Province tier reads the
	# registry's label_anchor; nation tier sits at the radius^2-weighted
	# centroid of owned provinces, SNAPPED back onto an owned province when
	# the raw centroid falls outside every owned blob (multi-blob nations
	# like Naples+Sicily otherwise print their name in open sea).
	# Per-province work only; no per-pixel cost.
	if map_label_layer == null:
		return
	var province_labels: Array = []
	var nation_accum := {}
	for region_name in province_shapes:
		var shape: Dictionary = province_shapes[region_name]
		if not bool(shape.get("wired", true)):
			continue
		# WORLD coords — the screen-space layer projects them through the
		# camera transform at draw time.
		var label_pos: Vector2 = shape.get("label_anchor", shape.get("center", Vector2.ZERO))
		province_labels.append({"text": region_name, "position": label_pos})
		if not region_controllers.has(region_name):
			continue
		var controller := str(region_controllers[region_name])
		if controller == "" or controller == "Neutral":
			continue
		var radius := float(shape.get("radius", REGION_RADIUS))
		var weight := radius * radius
		if not nation_accum.has(controller):
			nation_accum[controller] = [Vector2.ZERO, 0.0, []]
		nation_accum[controller][0] += label_pos * weight
		nation_accum[controller][1] += weight
		nation_accum[controller][2].append({
			"label_pos": label_pos,
			"center": shape.get("center", label_pos),
			"radius": radius,
		})
	var nation_labels: Array = []
	for nation in nation_accum:
		var weight_sum: float = nation_accum[nation][1]
		if weight_sum <= 0.0:
			continue
		var centroid: Vector2 = nation_accum[nation][0] / weight_sum
		nation_labels.append({
			"text": Utils.display_nation_name(str(nation)),
			"position": _snap_label_to_owned_land(centroid, nation_accum[nation][2]),
		})
	map_label_layer.set_labels(nation_labels, province_labels)


func _snap_label_to_owned_land(centroid: Vector2, provinces: Array) -> Vector2:
	# Multi-blob nations (Naples + Sicily, Piedmont + Sardinia) can average
	# their provinces to a point in open water. Province circles overlap when
	# tiling a landmass, so a centroid inside ANY owned circle is on (or hugging)
	# the nation's own soil and keeps its nice central placement; a centroid
	# outside every circle is at sea and snaps to the hand-authored label
	# anchor of the nearest owned blob instead.
	var best_pos: Vector2 = centroid
	var best_gap: float = INF
	for prov in provinces:
		var gap: float = centroid.distance_to(prov["center"]) - float(prov["radius"])
		if gap <= 0.0:
			return centroid
		if gap < best_gap:
			best_gap = gap
			best_pos = prov["label_pos"]
	return best_pos


func _build_static_map_visuals():
	connection_layer.clear_connections()
	_clear_children(region_layer)
	region_nodes.clear()
	_build_connection_nodes()
	_build_region_nodes()
	_refresh_all_region_visuals()
	_refresh_map_labels()


func _world_to_layer_position(world_position: Vector2) -> Vector2:
	return world_position - world_bounds.position


func _build_connection_nodes():
	var positions = _get_active_region_positions()
	var connections = _get_region_connections()
	var colors = _get_colors()
	var drawn_connections := {}
	var segments: Array = []
	_sea_segments.clear()

	for region_name in connections:
		var start_pos = positions.get(region_name, null)
		if start_pos == null:
			continue
		for adjacent in connections[region_name]:
			var end_pos = positions.get(adjacent, null)
			if end_pos == null:
				continue
			var connection_key = [region_name, adjacent]
			connection_key.sort()
			var key_text = str(connection_key)
			if key_text in drawn_connections:
				continue

			var segment := {
				"start": _world_to_layer_position(start_pos),
				"end": _world_to_layer_position(end_pos),
				"a": region_name,
				"b": adjacent,
			}
			# DEF-5 naval §9: verdict tint — the drawn dashed route answers
			# "can this army cross?" where the move is being considered.
			var verdict := _naval_verdict_for_link(region_name, adjacent)
			if verdict == "shut":
				segment["color"] = Utils.cv(Color(0.85, 0.25, 0.25, 0.9))
				segment["width"] = 3.0
			elif verdict == "landing":
				# NV-4 the host rule: the water is ours, the far shore is
				# enemy country. Amber reads "passable, but not by marching"
				# — deliberately neither the crimson of a shut sea nor the
				# gold of an open window.
				segment["color"] = Color(0.88, 0.55, 0.18, 0.92)
				segment["width"] = 3.0
			elif verdict == "window":
				segment["color"] = Color(0.95, 0.78, 0.2, 0.95)
				segment["width"] = 3.0
			segments.append(segment)
			# NUI: the same segment in WORLD coords for the hover hit-test.
			_sea_segments.append({"a": region_name, "b": adjacent,
				"start": start_pos, "end": end_pos})
			drawn_connections[key_text] = true

	connection_layer.set_connections(segments, colors.get("connection", Utils.MAP_CONNECTION_GREY), 2.0)
	_refresh_port_glyphs()


# DEF-5 naval (NAVAL_SPEC §9 v1.0.4): the map's two render arms ride the
# game-state summary's `naval_overlay` — sea-link verdicts (player
# perspective) + blockaded dockyard provinces. Absent/empty = dormant.
var naval_overlay: Dictionary = {}


func update_naval_overlay(overlay) -> void:
	if overlay is Dictionary:
		naval_overlay = overlay
	else:
		naval_overlay = {}
	# Row FUN, FUN-5: a world that stops sending the seas (a save without the
	# sea rules) leaves the sea mode for the first one, and says so.
	if _map_fill_mode == "sea" and not _has_sea_rows():
		_map_fill_mode = MAP_FILL_MODE_ORDER[0]
		_apply_map_fill_mode()
		map_mode_changed.emit(_map_fill_mode)
	if connection_layer != null:
		_build_connection_nodes()
	_update_fleet_pieces()
	_refresh_sea_marks()


func _refresh_sea_marks() -> void:
	"""Row FUN, FUN-5: the straits' marks (every mode) and the seas' plates
	(the sea mode) from `naval_overlay.straits` / `.seas` — the backend's own
	verdicts and words (shown = applied); none when the world has no sea rules."""
	if order_layer == null or not order_layer.has_method("set_sea_marks"):
		return
	var straits: Array = []
	var rows = naval_overlay.get("straits", [])
	if rows is Array:
		for i in range(rows.size()):
			var row = rows[i]
			if not (row is Dictionary) or not (row.get("icon", null) is Array) \
					or (row.get("icon", []) as Array).size() < 2:
				continue
			var name_text := str(row.get("name", ""))
			straits.append({"at": Vector2(float(row["icon"][0]), float(row["icon"][1])), "index": i,
				"label": name_text.substr(0, 1).to_upper() + name_text.substr(1),
				# FUN5-32: the sea map's second line — open or closed, and why
				"short": Utils.humanize_nation_keys_in_text(str(row.get("short", ""))),
				"open": bool(row.get("open", str(row.get("verdict", "")) != "shut"))})
	var plates: Array = []
	var seas = naval_overlay.get("seas", [])
	if seas is Array:
		for i in range(seas.size()):
			var sea = seas[i]
			if not (sea is Dictionary) or not (sea.get("plate", null) is Array) \
					or (sea.get("plate", []) as Array).size() < 2:
				continue
			var head := str(sea.get("name", ""))
			head = head.substr(0, 1).to_upper() + head.substr(1)
			var short := str(sea.get("short", ""))
			# Row FUN, FUN-5 (FUN5-16): every point the plate may stand at,
			# ranked (the order layer takes the first clear of the panels)
			var ats: Array = []
			var cand = sea.get("plates", [])
			if cand is Array:
				for pt in cand:
					if pt is Array and (pt as Array).size() >= 2:
						ats.append(Vector2(float(pt[0]), float(pt[1])))
			plates.append({"at": Vector2(float(sea["plate"][0]), float(sea["plate"][1])), "index": i,
				"ats": ats,
				"text": head + ("\n" + Utils.humanize_nation_keys_in_text(short) if short != "" else ""),
				"closed": bool(sea.get("closed", false))})
	order_layer.set_sea_marks(straits, plates, _map_fill_mode == "sea")
	if map_label_layer != null and map_label_layer.has_method("set_mark_boxes") \
			and order_layer.has_method("mark_boxes"):
		map_label_layer.set_mark_boxes(order_layer.mark_boxes())


func _crossing_rows() -> Array:
	"""Row FUN, FUN-5: the crossings the map tints and answers on hover — in the
	sea mode every voyage and strait on the map (`crossings`), otherwise those
	touching our shore (`sea_link_verdicts`), as before."""
	var rows = naval_overlay.get("crossings", []) if _map_fill_mode == "sea" else []
	if not (rows is Array) or (rows as Array).is_empty():
		rows = naval_overlay.get("sea_link_verdicts", [])
	return rows if rows is Array else []


func _naval_verdict_for_link(a: String, b: String) -> String:
	var verdicts = _crossing_rows()   # row FUN, FUN-5
	if not (verdicts is Array):
		return ""
	for entry in verdicts:
		if not (entry is Dictionary):
			continue
		var ea := str(entry.get("link_a", ""))
		var eb := str(entry.get("link_b", ""))
		if (ea == a and eb == b) or (ea == b and eb == a):
			return str(entry.get("verdict", ""))
	return ""


func _refresh_port_glyphs() -> void:
	if connection_layer == null:
		return
	var glyphs: Array = []
	var ports = naval_overlay.get("blockaded_ports", [])
	if ports is Array and ports.size() > 0:
		var positions = _get_active_region_positions()
		for port_name in ports:
			var port_key := str(port_name)
			var shape = province_shapes.get(port_key, {})
			if shape is Dictionary and shape.has("port_anchor"):
				# NUI-2: on the water off the yard, beside where its fleet
				# would ride — never on the province's land.
				glyphs.append(_world_to_layer_position(
					shape["port_anchor"] + PORT_GLYPH_BESIDE_SHIP))
				continue
			var pos = positions.get(port_key, null)
			if pos != null:
				# Offset the anchor glyph off the piece/label anchor so it
				# reads as a port marker, not a unit.
				glyphs.append(_world_to_layer_position(pos) + Vector2(14, -14))
	connection_layer.set_port_glyphs(glyphs)


func _fleet_anchor(station: String, positions: Dictionary) -> Vector2:
	# NUI-2: a fleet stands on the water off its senior yard (the registry's
	# `port_anchor`). The pre-NUI-2 offset from the province centre is the
	# fallback for a map whose registry carries no port anchor — it drew
	# Russia's fleet 260 px inland and Holland's on the Amsterdam plain.
	var shape = province_shapes.get(station, {})
	if shape is Dictionary and shape.has("port_anchor"):
		return shape["port_anchor"]
	return positions[station] + FLEET_PIECE_OFFSET


func _build_region_nodes():
	var positions = _get_active_region_positions()
	for region_name in positions:
		var pos: Vector2 = positions[region_name]
		var layer_pos = _world_to_layer_position(pos)

		var root = Control.new()
		root.name = "%sRegionRoot" % region_name
		root.mouse_filter = Control.MOUSE_FILTER_IGNORE
		root.position = layer_pos - Vector2(REGION_RADIUS, REGION_RADIUS)
		root.size = Vector2(REGION_DIAMETER, REGION_DIAMETER)
		region_layer.add_child(root)

		var fill = Panel.new()
		fill.name = "Fill"
		fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
		fill.position = Vector2.ZERO
		fill.size = root.size
		root.add_child(fill)

		var overlay = Panel.new()
		overlay.name = "FogOverlay"
		overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
		overlay.position = Vector2.ZERO
		overlay.size = root.size
		root.add_child(overlay)

		var label = Label.new()
		label.name = "%sLabel" % region_name
		label.mouse_filter = Control.MOUSE_FILTER_IGNORE
		label.position = layer_pos + Vector2(-REGION_LABEL_WIDTH / 2.0, -5.0)
		label.size = Vector2(REGION_LABEL_WIDTH, REGION_LABEL_HEIGHT)
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_style_furniture(label, "region")
		label.text = region_name
		region_layer.add_child(label)

		region_nodes[region_name] = {
			"fill": fill,
			"overlay": overlay,
			"label": label,
		}


func _refresh_all_region_visuals():
	for region_name in _get_active_region_positions():
		_refresh_region_visual(region_name)


func _refresh_region_visual(region_name: String):
	if not region_nodes.has(region_name):
		return

	var colors = _get_colors()
	var controller = region_controllers.get(region_name, "Neutral")
	var visibility = region_visibility.get(region_name, "full")
	var fill_color = colors.get(controller, Color(1.0, 0.0, 1.0))
	var fog_color = FOG_OVERLAYS.get(visibility, FOG_OVERLAYS["full"])
	var border_color = Color.BLACK

	if region_name in _get_capital_regions():
		border_color = Color(0.85, 0.75, 0.3)
	elif visibility == "unknown" or visibility == "last_known":
		border_color = Utils.MAP_FOG_BORDER

	var label_color = Color.WHITE if controller != "Neutral" else Color.BLACK
	if visibility == "unknown" or visibility == "last_known":
		label_color = Utils.MAP_FOG_TEXT
	elif visibility == "stale":
		label_color = Utils.MAP_STALE_TEXT

	var nodes: Dictionary = region_nodes[region_name]
	var border_width = 2.0
	if region_name in _get_capital_regions():
		border_width = 3.0
	nodes["fill"].add_theme_stylebox_override(
		"panel",
		_make_box_style(fill_color, border_color, border_width, int(REGION_RADIUS))
	)
	nodes["overlay"].add_theme_stylebox_override(
		"panel",
		_make_box_style(fog_color, Color(0, 0, 0, 0), 0.0, int(REGION_RADIUS))
	)
	nodes["label"].add_theme_color_override("font_color", label_color)


const SAIL_LABEL_WIDTH := 60.0


func _layout_sail_label(sail: Label, anchor: Vector2) -> void:
	"""The sail count sits just above its ship's hull (the hover box is the
	hull's 0.62 of the frame), centred on the ship, at the furniture scale.
	UXR-X28: the box is the count's own width, not a fixed 60, so the layout
	pass moves it only for what it really covers."""
	var frame := WAR_PIECE_FRAME_PX * FLEET_PIECE_SCALE
	var w := _furn(SAIL_LABEL_WIDTH)
	var font = ThemeDB.fallback_font
	if font != null and sail.text != "":
		w = minf(w, font.get_string_size(sail.text, HORIZONTAL_ALIGNMENT_CENTER, -1, _furn_px("sail")).x + _furn(6.0))
	var h := _furn(14.0)
	sail.size = Vector2(w, h)
	sail.position = anchor + Vector2(-w / 2.0, -frame * 0.62 - 2.0 - h)
	_sail_items[sail.get_instance_id()] = {"kind": "sail", "nodes": [sail], "base": [sail.position]}


func _layout_sail_labels() -> void:
	for nation in _fleet_sail_labels:
		var sail = _fleet_sail_labels[nation]
		var piece = _fleet_pieces.get(nation, null)
		if sail != null and is_instance_valid(sail) and piece != null and is_instance_valid(piece):
			_layout_sail_label(sail, piece.position)
	_push_furniture()
	sync_label_hitboxes()   # S14G-19: the counts moved back to their authored places


func _furniture_theme(kind: String) -> Theme:
	var theme: Theme = _furniture_themes.get(kind, null)
	if theme == null:
		theme = Theme.new()
		theme.set_font_size("font_size", "Label", _furn_px(kind))
		if kind == "name":
			theme.set_font("font", "Label", _small_caps())
		_furniture_themes[kind] = theme
	return theme


func _small_caps() -> Font:
	"""Session UI-2: the nameplates' face — the body face's small capitals."""
	if _name_font == null:
		var base: Font = load("res://assets/fonts/EBGaramond[wght].ttf")
		var fv := FontVariation.new()
		fv.base_font = base
		fv.opentype_features = {TextServerManager.get_primary_interface().name_to_tag("smcp"): 1,
			TextServerManager.get_primary_interface().name_to_tag("lnum"): 1}
		_name_font = fv
	return _name_font


func _plaque(kind: int, band: Color, faded: bool = false):
	"""A map plaque of `kind` (MapPlaque.Kind) in `band` — the holder's colour."""
	var p = MapPlaque.new()
	p.kind = kind
	p.band_color = band
	if faded:
		p.bg_color = Color(p.bg_color.r, p.bg_color.g, p.bg_color.b, p.bg_color.a * 0.72)
		p.border_color = Utils.UI_PLAQUE_FADED_RIM
		p.band_color = band.lerp(Utils.UI_PLAQUE_FADE_TO, 0.45)
	return p


func _nameplate(band: Color, faded: bool = false) -> StyleBox:
	var plate = _plaque(MapPlaque.Kind.NAME, band, faded)
	plate.content_margin_left = _furn(4.0)
	plate.content_margin_right = _furn(4.0)
	plate.content_margin_top = _furn(0.5)
	plate.content_margin_bottom = _furn(2.5)
	return plate


static func name_rows(xs: Array, widths: Array, gap: float) -> Array:
	"""Session UI-2: the rows a province's names stand in, above their own
	pieces. Pure (pinned on numbers). `xs` are the pieces' centres, `widths`
	the plates'. Zig-zag first — the k-th name from the left on row k % 2 at
	its own piece; if two names on one row would touch, every name stands in
	one column over the group's centre instead. Returns [[row, centre_x], …]
	in the input's order."""
	var n := xs.size()
	var out: Array = []
	if n == 0:
		return out
	var order := range(n)
	order.sort_custom(func(a, b): return float(xs[a]) < float(xs[b]))
	var rank := {}
	for k in range(n):
		rank[order[k]] = k
	var clash := false
	for k in range(n - 2):
		var a: int = order[k]
		var b: int = order[k + 2]
		if float(xs[b]) - float(xs[a]) < (float(widths[a]) + float(widths[b])) * 0.5 + gap:
			clash = true
	if n == 2 or n == 1:
		clash = false
	var mean := 0.0
	for x in xs:
		mean += float(x)
	mean /= float(n)
	for i in range(n):
		if clash:
			out.append([int(rank[i]), mean])
		else:
			out.append([int(rank[i]) % 2, float(xs[i])])
	return out


func _style_furniture(label: Label, kind: String) -> void:
	"""A furniture label takes its size from its kind's Theme (the one the
	scale term rewrites), never a raw override."""
	label.theme = _furniture_theme(kind)


func _furn_px(kind: String) -> int:
	# ceil: the floor is a floor — never a half pixel under it.
	return int(ceil(float(FURNITURE_PX[kind]) * _furniture_scale - 0.001))


func _furn(length: float) -> float:
	"""A furniture length (a line height, a stagger, a chip's side) at the
	current scale — positions grow with the text they hold."""
	return length * _furniture_scale


func _wanted_furniture_scale() -> float:
	"""The smallest kind on screen at FURNITURE_FLOOR_PX logical px: the
	camera's zoom is physical px per world px (the SubViewport renders at
	physical resolution), the floor physical is its logical px x the
	Interface Scale. Never under 1 — zoomed in, the furniture is world-space
	as it always was."""
	var zoom := maxf(_zoom_level, 0.001)
	var s := FURNITURE_FLOOR_PX * _target_content_scale() / (FURNITURE_SMALLEST_PX * zoom)
	return ceilf(maxf(s, 1.0) / FURNITURE_SCALE_STEP) * FURNITURE_SCALE_STEP


func _sync_furniture_scale() -> bool:
	"""Adopt the scale the zoom wants; true when it moved."""
	var want := _wanted_furniture_scale()
	if is_equal_approx(want, _furniture_scale):
		return false
	_furniture_scale = want
	for kind in _furniture_themes:
		(_furniture_themes[kind] as Theme).set_font_size("font_size", "Label", _furn_px(kind))
	return true


func _check_furniture_scale() -> void:
	# Called on every zoom step and scale change; the rebuild waits for the
	# zoom's ease to end (_process), so it happens once, not every frame.
	if not is_equal_approx(_wanted_furniture_scale(), _furniture_scale):
		_furniture_rescale_pending = true


func _apply_pending_furniture_scale() -> void:
	if not _furniture_rescale_pending:
		return
	if zoom_tween != null and zoom_tween.is_running():
		return
	_furniture_rescale_pending = false
	if _sync_furniture_scale():
		_rebuild_dynamic_nodes()
		_layout_sail_labels()


func _rebuild_dynamic_nodes():
	_sync_furniture_scale()
	_clear_children(force_layer)
	_clear_children(garrison_layer)
	marshal_hitboxes.clear()
	fogged_force_hitboxes.clear()
	label_hitboxes.clear()   # S14G-19: the labels are rebuilt, so are their boxes
	_label_avoid_world_rects.clear()
	_furniture_items.clear()
	# Row FUN, FUN-5 (FUN5-17): the straits' marks stand clear of the pieces,
	# so a new board is a new place for them — drawn this frame.
	piece_layout_version += 1
	if order_layer != null:
		order_layer.queue_redraw()
	var positions = _get_active_region_positions()

	for region_name in positions:
		var region_pos: Vector2 = positions[region_name]
		var regular_count = 0

		if region_marshals.has(region_name):
			var marshals = region_marshals[region_name]
			regular_count = marshals.size()
			var mark_pieces := marshal_hitboxes.size()
			var mark_names := label_hitboxes.size()
			_create_marshal_nodes(region_pos, marshals)
			_tag_stands_in(marshal_hitboxes, mark_pieces, region_name)   # row FUN, FUN-1
			_tag_stands_in(label_hitboxes, mark_names, region_name)

		if region_fogged_forces.has(region_name):
			var mark_chips := fogged_force_hitboxes.size()
			var mark_fog_names := label_hitboxes.size()
			_create_fogged_force_nodes(region_pos, region_fogged_forces[region_name], regular_count)
			_tag_stands_in(fogged_force_hitboxes, mark_chips, region_name)
			_tag_stands_in(label_hitboxes, mark_fog_names, region_name)

		if region_garrisons.has(region_name):
			var controller = region_controllers.get(region_name, "Neutral")
			var visibility = region_visibility.get(region_name, "full")
			_create_garrison_node(region_pos, region_garrisons[region_name], controller, visibility, region_name)

	if map_label_layer != null:
		map_label_layer.set_avoid_rects(_label_avoid_world_rects)
	_push_furniture()
	_refresh_hover_state()
	_refresh_order_ring()   # CC-3: the hitboxes the ring stands on were rebuilt
	_refresh_order_arrows() # CC-5: and the feet every arrow starts from


# ── Session UI-3 (November 12, 2026): names gather at the whole-sheet view ──
# The blind readers saw the plates crowd the centre at the whole-map zoom. At
# the whole-sheet view (the contain fit, `is_at_min_zoom`) a nation's plates
# that would touch gather into their lead's plate (map_label_layer.gd
# `_gather_names`): the Emperor leads, then the strongest corps. Any zoom in
# splits them; their click boxes follow (`sync_label_hitboxes`).
func _gather_rank(marshal: Dictionary) -> int:
	if str(marshal.get("name", "")) == "Napoleon":
		return 1000000000
	return int(marshal.get("strength", 0))


func gathers_names() -> bool:
	"""Session UI-6: the layer gathers a nation's touching plates at ANY zoom
	(they split as space opens) — the readers' crowded plaques were not only a
	whole-sheet matter."""
	return map_canvas_size != Vector2.ZERO and pieces_layer != null


func gather_rank_boost(display_name: String) -> int:
	"""Session UI-6: the SELECTED marshal's plate (or a Ctrl-click group
	member's) always stands as a lead: rank +2e9 over any other."""
	if display_name == "":
		return 0
	var keys: Array = order_group.duplicate() if order_group.size() >= 2 else []
	if order_selected != "":
		keys.append(order_selected)
	for k in keys:
		if Utils.display_marshal_name(str(k)) == display_name:
			return 2000000000
	return 0


func gather_label(label: Label, words: String) -> Vector2:
	"""Give a lead's plate its gathered words, widened about its centre; the
	shift the layer adds to its built place. `ungather_label` undoes it."""
	if not label.has_meta("gather_text"):
		label.set_meta("gather_text", label.text)
		label.set_meta("gather_size", label.size)
	var built: Vector2 = label.get_meta("gather_size")
	var font = ThemeDB.fallback_font
	var w: float = font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0 + _furn(8.0)
	label.text = words
	label.size = Vector2(maxf(w, built.x), built.y)
	return Vector2(-(label.size.x - built.x) / 2.0, 0.0)


func ungather_label(label: Label) -> void:
	if label == null or not label.has_meta("gather_text"):
		return
	label.text = str(label.get_meta("gather_text"))
	label.size = label.get_meta("gather_size")
	label.remove_meta("gather_text")
	label.remove_meta("gather_size")


func _add_furniture(kind: String, nodes: Array) -> void:
	var base: Array = []
	for n in nodes:
		base.append((n as Control).position)
	_furniture_items.append({"kind": kind, "nodes": nodes, "base": base})


func _label_hit_rect(node) -> Rect2:
	"""S14G-19: a label's click box in WORLD coords, from where the node stands
	NOW (the layout moves nodes): the layers sit at `world_bounds.position`
	(`_world_to_layer_position`'s inverse), the size is the larger of the
	node's own and its theme's minimum (a Label grows past what it was given
	- the label layer measures it the same way). A freed or hidden label has
	no box: what is not drawn is not a target."""
	if node == null or not is_instance_valid(node) or not (node as CanvasItem).visible:
		return Rect2()
	var c: Control = node
	var minimum := c.get_combined_minimum_size()
	return Rect2(c.position + world_bounds.position,
		Vector2(maxf(c.size.x, minimum.x), maxf(c.size.y, minimum.y)))


func _add_label_hitbox(into: Array, node: Control, binding: Dictionary) -> void:
	"""S14G-19: `node`'s box as a click target, bound to what the label names
	(`binding`: marshal / force / region / fleet - the same dictionaries the
	pieces' boxes carry, so a hit on the label IS a hit on the thing)."""
	var box: Dictionary = binding.duplicate()
	box["node"] = node
	box["rect"] = _label_hit_rect(node)
	into.append(box)


func sync_label_hitboxes() -> void:
	"""S14G-19: put every label box where its label now stands. The label layer
	calls this after each furniture layout (`_lay_out_furniture` moves, nudges
	and hides names and chips to clear the place names), so the target is the
	text the player SEES. The fogged chips' boxes ride their chip the same way
	(a hidden chip keeps the place it had, as before)."""
	for box in label_hitboxes:
		box["rect"] = _label_hit_rect(box["node"])
	for box in sail_hitboxes:
		box["rect"] = _label_hit_rect(box["node"])
	for box in fogged_force_hitboxes:
		var chip = box.get("node", null)
		if chip != null and is_instance_valid(chip) and (chip as CanvasItem).visible:
			box["rect"] = _label_hit_rect(chip)
	_refresh_hover_state()


func _label_hit(key: String, map_mouse: Vector2, boxes: Array):
	"""S14G-19: what the label under the point names (`key` = marshal / force /
	region / fleet), or null. Labels never overlap once laid out; where two
	do, the lower one is drawn in front, as with the pieces (CC-1)."""
	var box = _label_hit_box(key, map_mouse, boxes)
	return box[key] if box != null else null


func _label_hit_box(key: String, map_mouse: Vector2, boxes: Array):
	"""Row PW: the label BOX under the point (its binding and all), or null —
	`_label_hit`'s own search; a stack's box carries its group (`stack`)."""
	var named = null
	var front_bottom := -INF
	for box in boxes:
		if not box.has(key):
			continue
		var rect: Rect2 = box["rect"]
		if rect.has_point(map_mouse) and rect.end.y >= front_bottom:
			named = box
			front_bottom = rect.end.y
	return named


# Row PW: how far from a piece's body a click still picks it, in LOGICAL screen
# px (a 60-px target, whatever the zoom). Measured on the player's own screen
# (5120x1440 at Interface Scale 1.8): the piece is drawn 25 px tall and its own
# box is 25 x 26 px — a click 30 px off its middle used to open the province.
const PIECE_GRAB_PX := 30.0


func _piece_grab_world() -> float:
	"""PIECE_GRAB_PX in WORLD units at the current zoom (the camera's zoom is
	physical px per world px; the pointer is in logical px)."""
	return PIECE_GRAB_PX * _viewport_pixel_scale() / maxf(_zoom_level, 0.001)


static func pick_piece_near(hitboxes: Array, point: Vector2, reach: float,
		keep: Callable = Callable(), whole: bool = false) -> Dictionary:
	"""PURE: the piece whose body centre is nearest `point`, when that is
	within `reach` (WORLD units) — {} when none is. The body centre is the
	middle of the piece's own box (its feet are the box's bottom edge). Row
	FUN, FUN-1: `keep` (given a piece's dictionary) narrows the candidates —
	order mode grabs only pieces of ours; `whole` returns the hitbox itself
	(its `stands_in` with it) rather than the piece's dictionary."""
	var best := {}
	var best_d := INF
	for hitbox in hitboxes:
		if keep.is_valid() and not bool(keep.call(hitbox["marshal"])):
			continue
		var rect: Rect2 = hitbox["rect"]
		var d: float = rect.get_center().distance_to(point)
		if d <= reach and d < best_d:
			best_d = d
			best = hitbox if whole else hitbox["marshal"]
	return best


func _order_grab_world() -> float:
	"""Row FUN, FUN-1: ORDER_GRAB_PX in WORLD units at the current zoom."""
	return ORDER_GRAB_PX * _viewport_pixel_scale() / maxf(_zoom_level, 0.001)


func _tag_stands_in(boxes: Array, from_index: int, region_name: String) -> void:
	"""Row FUN, FUN-1: every box built from `from_index` on stands in
	`region_name` — a click on a piece, his name plate or a fog chip is a click
	on the province HE stands in, never on the colour under the cursor (a
	plate floats 25–35 px off its figure, often over a neighbour). The key is
	"stands_in": "region" is a garrison chip's own binding (`_label_hit`)."""
	for i in range(from_index, boxes.size()):
		boxes[i]["stands_in"] = region_name


func _is_own_piece(piece) -> bool:
	"""Row FUN, FUN-1: the owner's pure word that `piece` (a hitbox's
	dictionary) is a corps of ours — false where no owner set one."""
	if not (piece is Dictionary) or not own_piece_check.is_valid():
		return false
	return bool(own_piece_check.call(str(piece.get("name", ""))))


static func grown_rect(rect: Rect2, floor_side: float) -> Rect2:
	"""PURE (row FUN, FUN-1): `rect` read at least `floor_side` square,
	centred on its own centre — the feet and the ring keep the real box."""
	var side := Vector2(maxf(rect.size.x, floor_side), maxf(rect.size.y, floor_side))
	return Rect2(rect.get_center() - side * 0.5, side)


func _piece_at(map_mouse: Vector2, grown: bool, own_only: bool = false) -> Dictionary:
	"""Row FUN, FUN-1: the piece box under `map_mouse` — {} for none. Where
	boxes overlap a piece of OURS wins; among the rest the lower box, drawn
	in front (CC-1: the piece the eye sees). `grown` reads every box at least
	MIN_PIECE_TARGET_PX square — asked only after every exact box of every
	kind (plates, fog chips, fleets, garrison chips) has had its chance;
	`own_only` (an order engaged — the review, lane A) grows only OUR pieces,
	so the margin round an enemy's never turns a province click into an
	attack (PW-R19's rule)."""
	var best := {}
	var best_own := false
	var front_bottom := -INF
	var floor_side := MIN_PIECE_TARGET_PX * _viewport_pixel_scale() / maxf(_zoom_level, 0.001)
	for hitbox in marshal_hitboxes:
		var rect: Rect2 = hitbox["rect"]
		var test := grown_rect(rect, floor_side) if grown else rect
		if not test.has_point(map_mouse):
			continue
		var mine := _is_own_piece(hitbox["marshal"])
		if own_only and not mine:
			continue
		if mine and not best_own:
			best = hitbox
			best_own = true
			front_bottom = rect.end.y
		elif mine == best_own and rect.end.y >= front_bottom:
			best = hitbox
			front_bottom = rect.end.y
	return best


func region_of_piece(name: String) -> String:
	"""Row FUN, FUN-1: the province a piece of the board stands in — a corps
	(`region_marshals`) or a fog chip's force (`region_fogged_forces`) — ""
	when the board has no such piece."""
	var home := _region_of_marshal(name)
	if home != "":
		return home
	for region_name in region_fogged_forces:
		for f in region_fogged_forces[region_name]:
			if f is Dictionary and str(f.get("name", "")) == name:
				return str(region_name)
	return ""


func _push_furniture() -> void:
	"""UXR-X28: hand the label layer every text furniture item, the sail
	counts included, so ONE pass lays them out against the place names."""
	if map_label_layer == null:
		return
	var items: Array = _furniture_items.duplicate()
	for key in _sail_items.keys():
		var item: Dictionary = _sail_items[key]
		var node = item["nodes"][0]
		if node == null or not is_instance_valid(node) or node.is_queued_for_deletion():
			_sail_items.erase(key)
			continue
		items.append(item)
	map_label_layer.set_furniture(items)


func is_zoom_settled() -> bool:
	"""No zoom is easing and no furniture rescale waits on one — the label
	layer lays the furniture out only then (once, not every frame)."""
	return not (zoom_tween != null and zoom_tween.is_running()) and not _furniture_rescale_pending


func set_ui_avoid_rects(global_rects: Array) -> void:
	"""Screen-space UI panels the map labels must not draw over (main.gd
	pushes the command terminal's rect on every layout pass)."""
	_ui_avoid_global_rects = global_rects.duplicate()
	if map_label_layer != null:
		map_label_layer.set_ui_avoid_rects(_ui_avoid_global_rects)
	# Row FUN, FUN-5 (FUN5-16): and the seas' plates stand clear of them too.
	_forward_plate_rects()
	# Row FUN, FUN-5 (FUN5-22): and the hover box never stands under one.
	if tooltip_layer != null and tooltip_layer.has_method("set_panels"):
		tooltip_layer.set_panels(_ui_avoid_global_rects)


func set_plate_extra_rects(global_rects: Array) -> void:
	"""Row FUN, FUN-5 (FUN5-18): what the seas' plates stand clear of beyond
	the panels the map's names dodge — the top bar the map runs under."""
	_plate_extra_global_rects = global_rects.duplicate()
	_forward_plate_rects()


func _forward_plate_rects() -> void:
	if order_layer != null and order_layer.has_method("set_ui_avoid_rects"):
		order_layer.set_ui_avoid_rects(_ui_avoid_global_rects + _plate_extra_global_rects)


func _marshal_slot_offset(i: int, count: int) -> float:
	# x component of the shared slot math (legacy callers).
	return _marshal_slot_offset_2d(i, count).x


func _marshal_slot_offset_2d(i: int, count: int) -> Vector2:
	# Symmetric spread for co-located marshals — shared by the standee layer,
	# the name labels, and the hover hitboxes so a name rests over its own
	# piece (the label is rebuilt at the destination each refresh; during a
	# march the piece tweens up to it over WAR_PIECE_MOVE_DURATION).
	# UI-6 (U5 residual): 1-2 pieces keep the flat x-line; 3+ split into two
	# ranks (even indexes front, odd indexes a rank back) so a massed
	# province stops drawing as one overlapping smear.
	# IGR-G2: 5+ split into THREE ranks (i % ranks round-robin, generalizing
	# the two-rank math — the 3-4 piece shape is numerically unchanged) so a
	# Grande-Armee stack grows back instead of stretching one long x-line.
	if count <= 2:
		return Vector2((float(i) - float(count - 1) / 2.0) * WAR_PIECE_SLOT_SPACING, 0.0)
	var ranks := 2 if count <= 4 else 3
	var rank := i % ranks
	var idx := int(i / float(ranks))
	# Pieces in this rank: indexes {rank, rank+ranks, ...} below count.
	var rank_count := int(ceil(float(count - rank) / float(ranks)))
	var x := (float(idx) - float(rank_count - 1) / 2.0) * WAR_PIECE_SLOT_SPACING
	var y := -float(rank) * WAR_PIECE_RANK_DEPTH
	return Vector2(x, y)


func _create_marshal_nodes(region_pos: Vector2, marshals: Array):
	var font = ThemeDB.fallback_font
	var pieces_active := pieces_layer != null
	var colors = _get_colors()
	# Legacy square-icon horizontal layout (only used when pieces are inactive).
	var total_width = marshals.size() * MARSHAL_ICON_SIZE.x + max(0, marshals.size() - 1) * MARSHAL_ICON_SPACING
	var start_x = -total_width / 2.0

	# IGR-G2: above 3 co-located pieces the per-marshal name pile (a 13px
	# stagger of 40-60px-wide names over 38px slots) is unreadable at every
	# zoom — draw ONE stack label ("Ney +4") instead. Hover hitboxes stay
	# per-marshal, so the tooltip still identifies each piece.
	# Review fix (nation-blind aggregation): the region's marshals[] array is
	# MIXED-NATION — the backend appends FULL-visibility enemy marshals to the
	# same list (an engaged battle province, or a co-located neutral) — so the
	# collapse is PER NATION: a nation's group of 4+ becomes one label, and a
	# marshal whose nation has <= 3 here always keeps its own name. "Ney +4"
	# must never count Mack, and Mack must never lose his label to Ney's rank.
	var nation_counts := {}
	if pieces_active:
		for m in marshals:
			var mn := str(m.get("nation", "Neutral"))
			nation_counts[mn] = int(nation_counts.get(mn, 0)) + 1
	# Session UI-2: the named pieces' rows — zig-zag over their own pieces, or
	# one column when two would touch (`name_rows`, pure).
	var plate_pad := _furn(8.0)
	var name_rows_at := {}
	if pieces_active:
		var named_i: Array = []
		var xs: Array = []
		var ws: Array = []
		for j in range(marshals.size()):
			var mj: Dictionary = marshals[j]
			if int(nation_counts.get(str(mj.get("nation", "Neutral")), 0)) > 3:
				continue
			named_i.append(j)
			xs.append(_marshal_slot_offset_2d(j, marshals.size()).x)
			var nm := Utils.display_marshal_name(str(mj.get("name", "?")))
			ws.append(font.get_string_size(nm, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0 + plate_pad)
		var rows := name_rows(xs, ws, _furn(NAME_ROW_GAP))
		for k in range(named_i.size()):
			name_rows_at[named_i[k]] = rows[k]

	for i in range(marshals.size()):
		var marshal: Dictionary = marshals[i]
		# LV-2 (row EP F2): the piece label prints the man's name, not the
		# roster key ("ArchdukeCharles"); hitboxes and lookups keep the key.
		var marshal_name = Utils.display_marshal_name(str(marshal.get("name", "?")))
		var nation = str(marshal.get("nation", "Neutral"))
		var in_collapsed_group := (pieces_active
				and int(nation_counts.get(nation, 0)) > 3)
		var name_width = font.get_string_size(marshal_name, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0 \
			+ (plate_pad if pieces_active else 0.0)
		# UXR-X4: a label's BOTTOM keeps its authored place; it grows upward.
		var name_h := _furn(14.0) + (_furn(3.0) if pieces_active else 0.0)

		# label_anchor_world = top-left of the name label (WORLD coords);
		# hitbox_rect = the hover target (WORLD coords).
		var label_anchor_world: Vector2
		var hitbox_rect: Rect2

		if pieces_active:
			# The standee IS the marshal's map presence (drawn by
			# _update_war_table_pieces, spread by the same slot math). Skip the
			# colored square; float the name above the standee and size the hover
			# box to its footprint.
			var slot := _marshal_slot_offset_2d(i, marshals.size())
			var placed: Array = name_rows_at.get(i, [0, slot.x])
			var row: int = int(placed[0])
			var name_y := -(WAR_PIECE_FRAME_PX * 0.6 + 8.0) + 14.0 - name_h \
				- float(row) * (name_h + _furn(NAME_ROW_GAP))
			label_anchor_world = region_pos + Vector2(float(placed[1]) - name_width / 2.0, name_y)
			var box_w := maxf(WAR_PIECE_SLOT_SPACING, 34.0)
			var box_h := WAR_PIECE_FRAME_PX * 0.62
			hitbox_rect = Rect2(
				region_pos + Vector2(slot.x - box_w / 2.0, slot.y - box_h),
				Vector2(box_w, box_h)
			)
		else:
			var icon_pos = region_pos + Vector2(start_x + i * (MARSHAL_ICON_SIZE.x + MARSHAL_ICON_SPACING), MARSHAL_ICON_Y_OFFSET)
			var icon_panel = Panel.new()
			icon_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
			icon_panel.position = _world_to_layer_position(icon_pos)
			icon_panel.size = MARSHAL_ICON_SIZE
			icon_panel.add_theme_stylebox_override("panel", _make_box_style(colors.get(nation, Color(1.0, 0.0, 1.0)), Color.BLACK, 2.0, 2))
			force_layer.add_child(icon_panel)
			label_anchor_world = icon_pos + Vector2(MARSHAL_ICON_SIZE.x / 2.0 - name_width / 2.0, _furn(-15.0 - i * 14.0) + 14.0 - name_h)
			hitbox_rect = Rect2(icon_pos, MARSHAL_ICON_SIZE)

		if not in_collapsed_group:
			var name_label = Label.new()
			name_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
			name_label.position = _world_to_layer_position(label_anchor_world)
			name_label.size = Vector2(name_width, name_h)
			name_label.text = marshal_name
			name_label.set_meta("furniture_kind", "name")
			# Session UI-3: what the whole-sheet view's gathering reads.
			name_label.set_meta("gather_nation", nation)
			name_label.set_meta("gather_rank", _gather_rank(marshal))
			name_label.set_meta("gather_name", marshal_name)
			name_label.set_meta("gather_count", 1)
			name_label.set_meta("gather_keys", [str(marshal.get("name", ""))])   # row PW: his roster key
			_style_furniture(name_label, "name")
			name_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			if pieces_active:
				name_label.add_theme_color_override("font_color", PLAQUE_IVORY)
				name_label.add_theme_stylebox_override("normal",
					_nameplate(colors.get(nation, Utils.COLOR_ENEMY_DEFAULT)))
			else:
				name_label.add_theme_color_override("font_color", Color.WHITE)
				name_label.add_theme_color_override("font_outline_color", FORCE_NAME_OUTLINE_COLOR)
				name_label.add_theme_constant_override("outline_size", FORCE_NAME_OUTLINE_SIZE)
			force_layer.add_child(name_label)
			_add_furniture("name", [name_label])
			# S14G-19: the visible name is a click target for its own man.
			_add_label_hitbox(label_hitboxes, name_label, {"marshal": marshal})

		# The hover hitbox is appended for EVERY marshal — collapsed or not —
		# so the tooltip still identifies each individual piece. Review-fix
		# pin: this append must stay OUTSIDE the label gate above.
		marshal_hitboxes.append({
			"rect": hitbox_rect,
			"marshal": marshal,
		})
		_label_avoid_world_rects.append(hitbox_rect)

	# One aggregate label per COLLAPSED nation group ("Ney +4"), lifted clear
	# of the rearmost rank's figures; a second collapsed nation (rare — an
	# engaged mass battle) stacks one 13px row higher, so two groups can
	# never overprint each other.
	if pieces_active:
		var stack_row := 0
		for group_nation in nation_counts:
			var group_size := int(nation_counts[group_nation])
			if group_size <= 3:
				continue
			var lead_name := ""
			var lead_marshal: Dictionary = {}   # S14G-19: whom the stack label's box names
			for m in marshals:
				if str(m.get("nation", "Neutral")) == group_nation:
					lead_name = Utils.display_marshal_name(str(m.get("name", "?")))  # LV-2
					lead_marshal = m
					break
			var stack_text := "%s · %d more" % [lead_name, group_size - 1]
			var stack_width = font.get_string_size(stack_text, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0 + plate_pad
			var stack_h := _furn(17.0)
			var rear_ranks := 1 if marshals.size() <= 4 else 2
			var stack_y := -(WAR_PIECE_FRAME_PX * 0.6 + 8.0
					+ float(rear_ranks) * WAR_PIECE_RANK_DEPTH
					+ _furn(float(stack_row) * 13.0)) + 14.0 - stack_h
			var stack_anchor := region_pos + Vector2(-stack_width / 2.0, stack_y)
			var stack_label = Label.new()
			stack_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
			stack_label.position = _world_to_layer_position(stack_anchor)
			stack_label.size = Vector2(stack_width, stack_h)
			stack_label.text = stack_text
			stack_label.set_meta("furniture_kind", "stack")
			# Session UI-3: a co-located stack gathers as its lead with its count.
			stack_label.set_meta("gather_nation", group_nation)
			stack_label.set_meta("gather_rank", _gather_rank(lead_marshal))
			stack_label.set_meta("gather_name", lead_name)
			stack_label.set_meta("gather_count", group_size)
			_style_furniture(stack_label, "name")
			stack_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			stack_label.add_theme_color_override("font_color", PLAQUE_IVORY)
			stack_label.add_theme_stylebox_override("normal",
				_nameplate(colors.get(group_nation, Utils.COLOR_ENEMY_DEFAULT)))
			force_layer.add_child(stack_label)
			_add_furniture("stack", [stack_label])
			# S14G-19 (Pre-Deploy S14h part 2, October 26, 2026): "Ney +4" was
			# text with no box - a click on the visible name opened the
			# province under the label (Rhineland, with Ney at Franconia), and
			# the command strip says "click a marshal". The label's own box
			# names the group's lead (the piece the label names) and moves
			# with the label.
			# Row PW: ...and it carries the whole group, so a click on it can
			# ask WHICH man (`stack_clicked`) — it only ever picked the lead.
			var stack_names: Array = []
			for sm in marshals:
				if str(sm.get("nation", "Neutral")) == group_nation:
					stack_names.append(str(sm.get("name", "")))
			stack_label.set_meta("gather_keys", stack_names)
			_add_label_hitbox(label_hitboxes, stack_label,
				{"marshal": lead_marshal, "stack": stack_names})
			stack_row += 1


func _marshal_arm(marshal: Dictionary) -> String:
	# One marshal is a single unit type (models/marshal.py: cavalry/artillery are
	# mutually-exclusive bools, else infantry). That IS the dominant arm.
	# The backend ships a display-only top-level "arm" for EVERY visible marshal
	# (own + FULL-visibility enemy); read it first so enemy corps key correctly.
	# tactical_state.cavalry/artillery is the player-only fallback for older
	# payloads (it is absent on enemy marshals — hence the top-level field).
	var top := str(marshal.get("arm", ""))
	if top == "cavalry" or top == "artillery" or top == "infantry":
		return top
	var ts: Dictionary = marshal.get("tactical_state", {})
	if bool(ts.get("cavalry", false)):
		return "cavalry"
	if bool(ts.get("artillery", false)):
		return "artillery"
	return "infantry"


func _update_war_table_pieces() -> void:
	# Diff the live marshal set against the persistent standee layer: retire gone
	# marshals, tween movers (facing by travel heading), spawn newcomers. Runs
	# after _rebuild_dynamic_nodes so region_marshals is current.
	if pieces_layer == null:
		return
	var colors = _get_colors()
	var positions = _get_active_region_positions()

	# Desired state: marshal name -> {anchor (layer coords), arm, nation}.
	var desired := {}
	for region_name in region_marshals:
		if not positions.has(region_name):
			continue
		var region_pos: Vector2 = positions[region_name]
		var marshals: Array = region_marshals[region_name]
		var count := marshals.size()
		for i in range(count):
			var marshal: Dictionary = marshals[i]
			var mname := str(marshal.get("name", ""))
			if mname == "":
				continue
			var world_anchor := region_pos + _marshal_slot_offset_2d(i, count)
			desired[mname] = {
				"anchor": _world_to_layer_position(world_anchor),
				"region": region_name,
				"arm": _marshal_arm(marshal),
				"nation": str(marshal.get("nation", "Neutral")),
			}

	# Retire pieces whose marshal is gone (killed / captured / fogged out).
	for mname in _war_pieces.keys():
		if not desired.has(mname):
			var gone: Node = _war_pieces[mname]
			if is_instance_valid(gone):
				gone.queue_free()
			_war_pieces.erase(mname)
			_war_piece_anchors.erase(mname)
			_war_piece_regions.erase(mname)

	# Create or update the live pieces.
	var marched := 0             # row PW part 3: the pieces that march on this board
	var marched_s := 0.0
	var marched_horse := true
	for mname in desired:
		var spec: Dictionary = desired[mname]
		var anchor: Vector2 = spec["anchor"]
		var region: String = spec["region"]
		var arm: String = spec["arm"]
		var nation_color: Color = colors.get(spec["nation"], Utils.COLOR_ENEMY_DEFAULT)

		var piece = _war_pieces.get(mname, null)
		if piece != null and is_instance_valid(piece):
			piece.set_arm(arm)
			piece.set_faction(nation_color)
			var prev_region: String = str(_war_piece_regions.get(mname, region))
			var prev: Vector2 = _war_piece_anchors.get(mname, anchor)
			if region != prev_region:
				# A REAL march — he walks the road, province by province (row PW
				# part 3), facing the way each leg runs; the trail is drawn behind
				# him and the batch's sound is played once, below.
				var road_names: Array = march_road(prev_region, region)
				var seconds: float = _play_seconds if _play_seconds > 0.0 else march_seconds(road_names.size() - 1)
				var road_layer: Array = []
				var road_world: Array = [prev + world_bounds.position]
				for k in range(1, road_names.size() - 1):
					if positions.has(road_names[k]):
						road_layer.append(_world_to_layer_position(positions[road_names[k]]))
						road_world.append(positions[road_names[k]])
				road_layer.append(anchor)
				road_world.append(anchor + world_bounds.position)
				piece.march(road_layer, seconds)
				marched_s = maxf(marched_s, seconds)
				marched_horse = marched_horse and arm == "cavalry"
				marched += 1
				if order_layer != null and order_layer.has_method("add_trail") \
						and not UiSettings.get_reduce_motion():
					order_layer.add_trail(road_world, nation_color, seconds)
				if _play_seconds > 0.0:
					_play_moved += 1
			elif prev.distance_to(anchor) > 0.5:
				# Same region, slot re-centered because a neighbor arrived/left —
				# snap in place (no slide, no facing flip) so idle pieces are still.
				piece.position = anchor
			_war_piece_anchors[mname] = anchor
			_war_piece_regions[mname] = region
			continue

		var new_piece = WarTablePiece.new()
		pieces_layer.add_child(new_piece)
		new_piece.setup(arm, "r", nation_color, WAR_PIECE_FRAME_PX)
		new_piece.position = anchor
		_war_pieces[mname] = new_piece
		_war_piece_anchors[mname] = anchor
		_war_piece_regions[mname] = region
	if marched > 0:
		_sound_the_march(marched_s, marched_horse)


# ═══ Row PW part 3 (November 19, 2026): a march walks its road, and is heard ═══
# One province of road is MARCH_STEP_S of walking, between MARCH_MIN_S and
# MARCH_MAX_S — long enough to follow with the eye, short enough never to be
# waited for (the next order can be given while he walks).
const MARCH_STEP_S := 0.36
const MARCH_MIN_S := 0.6
const MARCH_MAX_S := 1.6
const MARCH_MAX_HOPS := 7
var last_march: Dictionary = {}      # what the last marching board showed (the instrument reads it)


static func march_seconds(hops: int) -> float:
	return clampf(float(maxi(hops, 1)) * MARCH_STEP_S, MARCH_MIN_S, MARCH_MAX_S)


func march_road(from_region: String, to_region: String) -> Array:
	"""The provinces a marching piece is SHOWN through: the shortest road on
	the map's own links, at most MARCH_MAX_HOPS long — else the two ends
	alone (a crossing the links do not carry, a far redeployment). The
	server's board says where he stands; this is only how the eye is led."""
	var links = _march_links()
	if from_region == to_region or not (links is Dictionary) or not links.has(from_region):
		return [from_region, to_region]
	var came := {from_region: ""}
	var frontier: Array = [from_region]
	for _depth in range(MARCH_MAX_HOPS):
		var next: Array = []
		for name in frontier:
			for other in links.get(name, []):
				if came.has(other):
					continue
				came[other] = name
				if str(other) == to_region:
					var road: Array = [to_region]
					while str(came[road[0]]) != "":
						road.push_front(came[road[0]])
					return road
				next.append(other)
		if next.is_empty():
			break
		frontier = next
	return [from_region, to_region]


func _march_links() -> Dictionary:
	"""{province: [its neighbours]} a march is shown along: the drawn links
	here; the game map answers with the backend's whole topology (`map.gd`)."""
	return _get_region_connections()


func _sound_the_march(seconds: float, horse: bool) -> void:
	"""The column's tramp (the horses' trot when every marcher is cavalry) for
	as long as the pieces walk, and the halt as they are set down. One play a
	board: the cue is the order's own (`AudioManager.RESULT_CUES`), so the
	order's sound and the march's are one sound, never two."""
	last_march = {"seconds": seconds, "horse": horse, "msec": Time.get_ticks_msec()}
	AudioManager.play_march(seconds, horse)
	if is_inside_tree() and seconds > 0.0 and not UiSettings.get_reduce_motion():
		get_tree().create_timer(seconds).timeout.connect(AudioManager.play.bind("march_halt"))


func _create_fogged_force_nodes(region_pos: Vector2, fogged_forces: Array, regular_marshal_offset: int):
	var font = ThemeDB.fallback_font
	var total_icons = regular_marshal_offset + fogged_forces.size()
	var total_width = total_icons * MARSHAL_ICON_SIZE.x + max(0, total_icons - 1) * MARSHAL_ICON_SPACING
	var start_x = -total_width / 2.0
	var colors = _get_colors()

	for i in range(fogged_forces.size()):
		var force: Dictionary = fogged_forces[i]
		# The man's name, never the roster key ("ArchdukeJohn") — LV-2's rule
		# for the standees' names, which the fogged names had missed.
		var force_name = Utils.display_marshal_name(str(force.get("name", "?")))
		var force_nation = str(force.get("nation", "Unknown"))
		var fog_level = str(force.get("fog_level", "partial"))
		var slot = regular_marshal_offset + i
		var slot_pos = region_pos + Vector2(start_x + slot * (MARSHAL_ICON_SIZE.x + MARSHAL_ICON_SPACING), MARSHAL_ICON_Y_OFFSET)
		# UXR-X4: the "?" chip holds text, so it grows with it about its own
		# centre (the slot keeps its authored place).
		var chip_size: Vector2 = MARSHAL_ICON_SIZE * _furniture_scale
		var icon_pos = slot_pos + (MARSHAL_ICON_SIZE - chip_size) / 2.0
		var layer_icon_pos = _world_to_layer_position(icon_pos)
		var nation_color = colors.get(force_nation, Utils.MAP_NEUTRAL_NATION)
		var fill_color = nation_color.darkened(0.5 if fog_level == "partial" else 0.7)
		fill_color.a = 0.7 if fog_level == "partial" else 0.5

		var icon_panel = Panel.new()
		icon_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		icon_panel.position = layer_icon_pos
		icon_panel.size = chip_size
		# Session UI-2: a round token, its dashed rim in the holder's tint.
		var token = _plaque(MapPlaque.Kind.FOG, nation_color.lightened(0.25))
		token.bg_color = Color(0.06, 0.07, 0.1, 0.82 if fog_level == "partial" else 0.62)
		icon_panel.add_theme_stylebox_override("panel", token)
		force_layer.add_child(icon_panel)

		var icon_label = Label.new()
		icon_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
		icon_label.position = layer_icon_pos
		icon_label.size = chip_size
		icon_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		icon_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		icon_label.text = "?"
		icon_label.set_meta("furniture_kind", "fog_chip")
		_style_furniture(icon_label, "fog_chip")
		icon_label.add_theme_color_override("font_color", Color(PLAQUE_IVORY, 0.9))
		force_layer.add_child(icon_label)

		var name_width = font.get_string_size(force_name, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0
		var name_h := _furn(14.0)
		var name_offset := Vector2(chip_size.x / 2.0 - name_width / 2.0, _furn(-15.0 - slot * 14.0) + 14.0 - name_h)
		var name_label = Label.new()
		name_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
		name_label.position = layer_icon_pos + name_offset
		name_label.size = Vector2(name_width, name_h)
		name_label.text = force_name
		name_label.set_meta("furniture_kind", "fog_name")
		_style_furniture(name_label, "name")
		name_label.add_theme_color_override(
			"font_color",
			Color(Utils.MAP_STALE_TEXT, 0.85) if fog_level == "partial" else Color(Utils.MAP_FOG_TEXT, 0.7)
		)
		name_label.add_theme_stylebox_override("normal", _nameplate(nation_color, true))
		force_layer.add_child(name_label)
		# S14G-19: the fogged force's visible name is a click target for it
		# (as its "?" chip is), and the chip's own box follows the chip when
		# the furniture layout moves it (`node`, read by sync_label_hitboxes).
		_add_label_hitbox(label_hitboxes, name_label, {"force": force})

		fogged_force_hitboxes.append({
			"rect": Rect2(icon_pos, chip_size),
			"force": force,
			"node": icon_panel,
		})
		_add_furniture("fog_name", [name_label])
		_add_furniture("fog_chip", [icon_panel, icon_label])


func _create_garrison_node(region_pos: Vector2, garrison_data: Dictionary, controller: String, visibility: String, region_name: String = ""):
	var strength = garrison_data.get("strength", 0)
	var colors = _get_colors()
	var nation_color = colors.get(controller, Utils.MAP_NEUTRAL_NATION)
	var fill_color = nation_color
	# Slice 7.5 review fold: light nation fills (PapalStates white, Bavaria
	# pale blue) need dark text/border — white-on-near-white was illegible.
	# Session UI-2: a dark plate with the holder's colour as its band; the
	# figure in ivory (grey when the report is old or half-seen).
	var text_color: Color = PLAQUE_IVORY
	var faded := false
	var label_text = "?"
	if strength >= 1000:
		label_text = "%sk" % int(strength / 1000)
	elif strength > -1:
		label_text = str(int(strength))

	if visibility == "stale":
		fill_color = Color(nation_color.r * 0.5, nation_color.g * 0.5, nation_color.b * 0.5, 0.6)
		text_color = PLAQUE_DIM_INK
		faded = true
	elif visibility == "partial":
		fill_color = Color(nation_color.r * 0.7, nation_color.g * 0.7, nation_color.b * 0.7, 0.8)
		text_color = Color(0.85, 0.85, 0.85)
		faded = true

	# UXR-X4: the chip and its text grow together (the chip's centre keeps
	# its authored place below the province's anchor).
	var font = ThemeDB.fallback_font
	var band_w := _furn(5.0)
	var panel_width = _furn(GARRISON_SIZE.x) + band_w
	if font != null:
		panel_width = max(panel_width, font.get_string_size(label_text, HORIZONTAL_ALIGNMENT_CENTER, -1, _furn_px("garrison")).x + _furn(10.0) + band_w)
	var panel_size = Vector2(panel_width, _furn(GARRISON_SIZE.y))

	var panel = Panel.new()
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var panel_world_pos := region_pos + Vector2(-panel_size.x / 2.0, GARRISON_Y_OFFSET - panel_size.y / 2.0)
	panel.position = _world_to_layer_position(panel_world_pos)
	panel.size = panel_size
	var plate = _plaque(MapPlaque.Kind.GARRISON, fill_color if faded else nation_color, faded)
	plate.band_width = band_w
	panel.add_theme_stylebox_override("panel", plate)
	garrison_layer.add_child(panel)
	_add_furniture("garrison", [panel])
	# S14G-19: the garrison chip is a click target for its own province (it
	# floats GARRISON_Y_OFFSET below the anchor, so the colour map under it can
	# be the neighbour's), moved with the chip.
	if region_name != "":
		_add_label_hitbox(label_hitboxes, panel, {"region": region_name})

	var label = Label.new()
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	label.position = Vector2(band_w, 0.0)
	label.size = Vector2(panel.size.x - band_w, panel.size.y)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.text = label_text
	label.set_meta("furniture_kind", "garrison")
	_style_furniture(label, "garrison")
	label.add_theme_color_override("font_color", text_color)
	panel.add_child(label)


func _make_box_style(fill_color: Color, border_color: Color, border_width: float, corner_radius: int) -> StyleBoxFlat:
	var style = StyleBoxFlat.new()
	style.bg_color = fill_color
	style.border_color = border_color
	style.border_width_left = int(round(border_width))
	style.border_width_top = int(round(border_width))
	style.border_width_right = int(round(border_width))
	style.border_width_bottom = int(round(border_width))
	style.corner_radius_top_left = corner_radius
	style.corner_radius_top_right = corner_radius
	style.corner_radius_bottom_left = corner_radius
	style.corner_radius_bottom_right = corner_radius
	return style


func _clear_children(node: Node):
	for child in node.get_children():
		child.queue_free()


func _on_map_area_resized():
	_refresh_map_viewport_resolution()
	_update_zoom_floor()
	_update_camera_limits()
	# Session UI-3: before the player's first zoom or pan, the boot view
	# follows the room (filled on a very wide one).
	_rederive_boot_view()
	queue_redraw()


func _target_content_scale() -> float:
	# The global UI scale (get_window().content_scale_factor). The SubViewport is
	# a separate viewport that the content scale does NOT apply to, so we bake it
	# into the render resolution ourselves (UI-2 Part 2).
	var win := get_window()
	if win == null:
		return 1.0
	return maxf(win.content_scale_factor, 0.01)


func _viewport_pixel_scale() -> float:
	# Ratio of SubViewport RENDER pixels to the Control's LOGICAL pixels — equals
	# _target_content_scale() once _refresh_map_viewport_resolution() has run.
	# Used to convert logical pointer/pan deltas into the camera's viewport-pixel
	# space (the camera's canvas_transform maps world -> physical viewport px).
	if map_viewport == null or size.x <= 0.0:
		return 1.0
	return maxf(float(map_viewport.size.x) / size.x, 0.01)


func _refresh_map_viewport_resolution() -> void:
	# UI-2 Part 2: render the map at PHYSICAL resolution so it stays crisp under a
	# global content_scale_factor > 1.0. `size` is the Control's LOGICAL rect;
	# multiply by the content scale to get physical pixels. The TextureRect then
	# scales this back into the logical full-rect at 1 texel : 1 physical pixel.
	if map_viewport == null:
		return
	var scale := _target_content_scale()
	var target := Vector2i(
		max(1, int(round(size.x * scale))),
		max(1, int(round(size.y * scale)))
	)
	if map_viewport.size != target:
		map_viewport.size = target


func refresh_viewport_scale() -> void:
	# UI-2 Part 2 hook: after the global content_scale_factor changes, resize the
	# SubViewport to the new PHYSICAL resolution (keeping the map crisp — the
	# TextureRect scales it back into the logical full-rect) and recompute the
	# camera fit metrics. On-screen COVERAGE is unchanged; only render resolution
	# tracks the scale now.
	_refresh_map_viewport_resolution()
	_update_zoom_floor()
	_update_camera_limits()
	_check_furniture_scale()
	# Session UI-3: an Interface Scale change before the first zoom or pan.
	_rederive_boot_view()
	queue_redraw()


func _get_camera_viewport_size() -> Vector2:
	# UXR-D4: the room the view has — the dock's strip on the right is not
	# the map's (`_right_inset`, 0 with no dock).
	var s: Vector2
	if map_viewport != null and map_viewport.size.x > 0 and map_viewport.size.y > 0:
		s = Vector2(map_viewport.size)
	else:
		s = Vector2(max(size.x, 1.0), max(size.y, 1.0))
	s.x = maxf(s.x - _inset_view_px(), 1.0)
	return s


func _inset_view_px() -> float:
	"""The strips the dock (right) and the HUD's left column took, in the
	camera's (SubViewport) px — the room the view does not have."""
	return (_left_inset + _right_inset) * _viewport_pixel_scale()


func _inset_offset_px() -> float:
	"""Session UI-6: the camera offset's pixels (right minus left) — the room's
	centre against the viewport's, in the camera's px."""
	return (_right_inset - _left_inset) * _viewport_pixel_scale()


func _view_centre() -> Vector2:
	"""The centre of the map's room in this Control's logical px — the
	viewport's centre, or left of it by half the dock's strip."""
	return Vector2((size.x + _left_inset - _right_inset) / 2.0, size.y / 2.0)


func set_right_inset(px: float) -> void:
	"""UXR-D4: the Side Desk's dock took (or gave back) the map's right edge.
	A whole-map view stays the whole-map view, re-fitted into the room left
	of the dock; any other view keeps its zoom and is re-clamped."""
	var inset := maxf(px, 0.0)
	if is_equal_approx(inset, _right_inset):
		return
	var was_fit := is_fit_view()
	# Session UI-3: the filled view stays the filled view (re-derived on the
	# room left of the dock — a dock can drop a 32:9 room under 2.6).
	var was_fill := _is_fill_view()
	_right_inset = inset
	_update_zoom_floor()
	if was_fill:
		if _fills_width():
			_apply_fill_view()
		else:
			fit_europe()
	elif was_fit:
		fit_europe()
	else:
		_sync_camera_zoom()
		if map_camera != null:
			_set_camera_position(map_camera.position)


func set_left_inset(px: float) -> void:
	"""Session UI-6: the HUD's left column took (or gave back) the map's left
	edge on a very wide screen — the twin of `set_right_inset`: a whole-map
	view stays the whole map and the filled view stays filled, re-derived on
	the gap between the columns; any other view keeps its zoom, re-clamped."""
	var inset := maxf(px, 0.0)
	if is_equal_approx(inset, _left_inset):
		return
	var was_fit := is_fit_view()
	var was_fill := _is_fill_view()
	_left_inset = inset
	_update_zoom_floor()
	if was_fill:
		if _fills_width():
			_apply_fill_view()
		else:
			fit_europe()
	elif was_fit:
		fit_europe()
	else:
		_sync_camera_zoom()
		if map_camera != null:
			_set_camera_position(map_camera.position)


func _get_fit_zoom_level() -> float:
	# Contain-fit: the zoom at which the whole map is exactly visible on the
	# longer-fitting axis. Anything below it can only add out-of-map margin.
	var viewport_size = _get_camera_viewport_size()
	var width_ratio = viewport_size.x / max(world_bounds.size.x, 1.0)
	var height_ratio = viewport_size.y / max(world_bounds.size.y, 1.0)
	var fit_ratio = min(width_ratio, height_ratio)
	return fit_ratio


func _update_zoom_floor():
	# Slice 7.5 (DEF-9): min_zoom is the contain-fit ratio, recomputed on every
	# viewport resize — the map can never be zoomed out past the whole-map
	# view. The old hard 0.5 floor sat far below fit on any modern monitor and
	# let the view sink into void.
	# Session UI-3: the filled view must lie inside the zoom range — a 7680 x
	# 2160 room fills its width at 3.0, past the 2.5 ceiling — so a very wide
	# room raises the ceiling to a quarter past its cover zoom.
	if _fills_width():
		max_zoom = maxf(2.5, _get_fill_zoom_level() * 1.25)
	else:
		max_zoom = 2.5
	min_zoom = clampf(_get_fit_zoom_level(), 0.05, max_zoom)
	if _zoom_level < min_zoom:
		_set_camera_zoom_level(min_zoom)
	elif _zoom_level > max_zoom:
		_set_camera_zoom_level(max_zoom)
	view_changed.emit()


func _get_initial_zoom_level() -> float:
	# Slice 7.5 (DEF-9): boot at exact contain-fit (the whole theater visible,
	# any letterbox symmetric and parchment-toned). The old /1.18 overscan
	# deliberately zoomed past fit and guaranteed void at boot on every aspect.
	return clamp(_get_fit_zoom_level(), min_zoom, max_zoom)


func _sync_camera_zoom():
	if map_camera == null:
		return
	map_camera.zoom = Vector2(_zoom_level, _zoom_level)
	# UXR-D4: the camera's position is the centre of the map's ROOM; the
	# offset (world units) shifts the view by half the dock's strip.
	map_camera.offset = Vector2(_inset_offset_px() / 2.0 / maxf(_zoom_level, 0.001), 0.0)


func _get_camera_half_extents() -> Vector2:
	return _get_camera_viewport_size() / max(_zoom_level, 0.001) / 2.0


func _clamp_camera_position(target: Vector2) -> Vector2:
	var clamped = target
	var half_extents = _get_camera_half_extents()
	var bounds_end = world_bounds.position + world_bounds.size

	if world_bounds.size.x <= half_extents.x * 2.0:
		clamped.x = world_bounds.position.x + world_bounds.size.x / 2.0
	else:
		clamped.x = clamp(target.x, world_bounds.position.x + half_extents.x, bounds_end.x - half_extents.x)

	if world_bounds.size.y <= half_extents.y * 2.0:
		clamped.y = world_bounds.position.y + world_bounds.size.y / 2.0
	else:
		clamped.y = clamp(target.y, world_bounds.position.y + half_extents.y, bounds_end.y - half_extents.y)

	return clamped


func _set_camera_position(target: Vector2):
	if map_camera == null:
		return
	map_camera.position = _clamp_camera_position(target)
	if map_label_layer != null:
		map_label_layer.queue_redraw()
	_refresh_hover_state()
	queue_redraw()
	view_changed.emit()


func _set_camera_zoom_level(value: float):
	_zoom_level = clamp(value, min_zoom, max_zoom)
	_sync_camera_zoom()
	_check_furniture_scale()
	if map_camera != null:
		map_camera.position = _clamp_camera_position(map_camera.position)
	if map_label_layer != null:
		map_label_layer.set_zoom_level(_zoom_level)
	_refresh_hover_state()
	queue_redraw()
	view_changed.emit()


func _update_camera_limits():
	# Slice 7.5 (DEF-9): hardware limits stay wide open —
	# _clamp_camera_position() is the single clamping authority (it centers
	# each axis whenever the map is smaller than the view; see
	# CAMERA_LIMIT_DISABLED for why the old map-rect limits produced the
	# one-sided void band). The call still re-clamps after resizes.
	if map_camera == null:
		return
	map_camera.limit_left = -CAMERA_LIMIT_DISABLED
	map_camera.limit_top = -CAMERA_LIMIT_DISABLED
	map_camera.limit_right = CAMERA_LIMIT_DISABLED
	map_camera.limit_bottom = CAMERA_LIMIT_DISABLED
	_set_camera_position(map_camera.position)


func _center_view_on_map():
	if map_canvas_size != Vector2.ZERO:
		var asset_center = map_origin + map_canvas_size / 2.0
		focus_on_map_point(asset_center)
		return

	var positions = _get_active_region_positions()
	if positions.is_empty():
		return

	var min_x = INF
	var max_x = -INF
	var min_y = INF
	var max_y = -INF

	for pos in positions.values():
		min_x = min(min_x, pos.x)
		max_x = max(max_x, pos.x)
		min_y = min(min_y, pos.y)
		max_y = max(max_y, pos.y)

	var map_center = Vector2((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
	focus_on_map_point(map_center)


func focus_on_map_point(map_point: Vector2):
	_player_moved_view()   # Session UI-3: a focus by the player's hand (not the boot's)
	_set_camera_position(map_point)


func focus_on_region(region_name: String):
	var positions = _get_active_region_positions()
	if positions.has(region_name):
		focus_on_map_point(positions[region_name])


const EDGE_SCROLL_BAND_PX: float = 10.0
# hover intent (Session UI-5, D7/D10): the tooltip waits a still hover
var _tip_key: String = ""
var _tip_since_msec: int = 0
var _tip_waiting: bool = false


func _edge_scroll_direction() -> Vector2:
	"""The pan direction (in the arrow keys' sense: +x = the left key) when the
	cursor rests within EDGE_SCROLL_BAND_PX of the window's edge, the window
	is focused and no GUI control other than the map is under the cursor."""
	var window := get_window()
	if window == null or not window.has_focus():
		return Vector2.ZERO
	var vp := get_viewport()
	var view: Vector2 = vp.get_visible_rect().size
	var mouse: Vector2 = vp.get_mouse_position()
	if mouse.x < 0.0 or mouse.y < 0.0 or mouse.x > view.x or mouse.y > view.y:
		return Vector2.ZERO
	var over = vp.gui_get_hovered_control()
	if over != null and over != self and not is_ancestor_of(over):
		return Vector2.ZERO
	var dir := Vector2.ZERO
	if mouse.x <= EDGE_SCROLL_BAND_PX:
		dir.x += 1.0
	elif mouse.x >= view.x - EDGE_SCROLL_BAND_PX:
		dir.x -= 1.0
	if mouse.y <= EDGE_SCROLL_BAND_PX:
		dir.y += 1.0
	elif mouse.y >= view.y - EDGE_SCROLL_BAND_PX:
		dir.y -= 1.0
	return dir


func _tooltip_hover_key() -> String:
	if hovered_turn_mark.size() > 0:
		return "t:" + str(hovered_turn_mark.get("kind", "")) + ":" + str(hovered_turn_mark.get("region", ""))
	if hovered_sea_mark.size() > 0:
		return "w:" + str(hovered_sea_mark.get("key", ""))   # row FUN, FUN-5
	if hovered_marshal.size() > 0:
		return "m:" + str(hovered_marshal.get("name", ""))
	if hovered_fogged_force.size() > 0:
		return "f:" + str(hovered_fogged_force.get("name", ""))
	if hovered_fleet.size() > 0:
		return "s:" + str(hovered_fleet.get("nation", ""))
	if hovered_sea_link.size() > 0:
		return "l:" + str(hovered_sea_link.get("a", "")) + ">" + str(hovered_sea_link.get("b", ""))
	if hovered_region != "":
		return "r:" + hovered_region
	return ""


func _tooltip_waits() -> bool:
	"""True while a new hover target has not yet been held for the Settings
	delay. A new target restarts the wait; no target resets it."""
	var key := _tooltip_hover_key()
	if key != _tip_key:
		_tip_key = key
		_tip_since_msec = Time.get_ticks_msec()
	if key == "":
		_tip_waiting = false
		return false
	var wait_msec: int = int(UiSettings.get_tooltip_delay_seconds() * 1000.0)
	_tip_waiting = Time.get_ticks_msec() - _tip_since_msec < wait_msec
	return _tip_waiting


func _process(delta: float):
	if _tip_waiting:
		var due_msec: int = int(UiSettings.get_tooltip_delay_seconds() * 1000.0)
		if Time.get_ticks_msec() - _tip_since_msec >= due_msec:
			queue_redraw()
	_apply_pending_furniture_scale()
	# SF7-X21: a hover set before a screen or modal opened is cleared at once
	# — only a mouse motion used to clear it, so a still cursor kept its
	# tooltip on screen under the dialog, or beside the open ledger.
	if THE_COVERED_MAP_HAS_NO_HOVER and not is_panning and _has_hover() \
			and (not panning_enabled or _pointer_is_blocked()):
		_clear_hover_state()
		queue_redraw()

	var focused = get_viewport().gui_get_focus_owner()
	var text_focused = focused is LineEdit or focused is TextEdit

	if not text_focused and panning_enabled:
		var pan_input = Vector2.ZERO
		if pan_keys_pressed["left"]:
			pan_input.x += 1
		if pan_keys_pressed["right"]:
			pan_input.x -= 1
		if pan_keys_pressed["up"]:
			pan_input.y += 1
		if pan_keys_pressed["down"]:
			pan_input.y -= 1
		if pan_input != Vector2.ZERO:
			var world_delta = Vector2(-pan_input.x, -pan_input.y) * PAN_SPEED_KEYS * delta * _viewport_pixel_scale() / _zoom_level
			_set_camera_position(map_camera.position + world_delta)
		elif UiSettings.get_edge_scroll():
			var edge_dir: Vector2 = _edge_scroll_direction()
			if edge_dir != Vector2.ZERO:
				_player_moved_view()
				var edge_delta = Vector2(-edge_dir.x, -edge_dir.y) * PAN_SPEED_KEYS * delta * _viewport_pixel_scale() / _zoom_level
				_set_camera_position(map_camera.position + edge_delta)
	elif pan_keys_pressed["left"] or pan_keys_pressed["right"] or pan_keys_pressed["up"] or pan_keys_pressed["down"]:
		_clear_pan_key_state()


func _input(event):
	event = Keys.canonical(event)   # Session UI-5 (D12): the player's own bindings
	if event is InputEventKey:
		# CC-3: Esc while a piece is dragged cancels the gesture — consumed
		# here, before the owner's Esc ladder sees it.
		if _dragging and event.pressed and not event.echo and event.keycode == KEY_ESCAPE:
			_cancel_piece_drag()
			get_viewport().set_input_as_handled()
			return
		_handle_pan_key_event(event)
		return

	if not _should_handle_map_pointer_event(event):
		if event is InputEventMouseMotion:
			_clear_hover_state()
			queue_redraw()
		return

	if event is InputEventMouseMotion:
		mouse_position = event.position
		if is_panning:
			var drag_delta = event.position - pan_start_pos
			pan_start_pos = event.position
			_player_moved_view()   # Session UI-3
			_set_camera_position(map_camera.position - drag_delta * _viewport_pixel_scale() / _zoom_level)
		else:
			# CC-3: a press on a piece of ours becomes a drag past 8 px.
			if not _drag_pending.is_empty() and not _dragging \
					and event.position.distance_to(_drag_pending["at"]) >= PIECE_DRAG_THRESHOLD_PX:
				_dragging = true
				_order_hover_last = ""   # (the review, lane A: a drag previews the drop's meaning — re-ask)
				AudioManager.play("select")
				piece_drag_started.emit(str(_drag_pending["marshal"]))
			_refresh_hover_state()
			_order_hover_tick()
			_refresh_arrow_hover(event.position)   # CC-5
			queue_redraw()
		return

	# CC-3: the left button's RELEASE ends a press on a piece of ours — a drop
	# when it travelled, else the click it was.
	if event is InputEventMouseButton and not event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		_release_piece_drag(event)
		return

	if event is InputEventMouseButton and event.pressed:
		if event.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_MIDDLE]:
			get_viewport().gui_release_focus()
		if event.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT] and not is_panning:
			# Row FUN, FUN-1 (November 25, 2026): the press reads what stands
			# under it NOW — a camera that moved without the mouse (the keys,
			# the screen's edge, a zoom's ease, Home) left the hover naming
			# what used to be there, and the click acted on that.
			mouse_position = event.position
			_refresh_hover_state()
			_order_hover_tick()   # (the review, lane A: the owner's tag follows the press's own reading)
		if event.button_index == MOUSE_BUTTON_WHEEL_UP:
			AudioManager.play("paper_slide")   # the cue throttles itself
			_zoom_at_point(event.position, 1.0 + ZOOM_SPEED)
			return
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			AudioManager.play("paper_slide")
			_zoom_at_point(event.position, 1.0 - ZOOM_SPEED)
			return
		elif event.button_index == MOUSE_BUTTON_MIDDLE:
			is_panning = true
			pan_start_pos = event.position
			return
		elif event.button_index == MOUSE_BUTTON_LEFT:
			# Review fix: while middle-button panning, _should_handle bypasses
			# the hovered-control guard — a click mid-pan could select/dismiss
			# through the panel or terminal under the drifting cursor.
			if is_panning:
				return
			# CC-1: record what this click carried before any branch emits.
			last_click_shift = event.shift_pressed
			last_click_ctrl = event.ctrl_pressed
			last_click_marshal = str(hovered_marshal.get("name", "")) if hovered_marshal.size() > 0 else ""
			last_click_fogged = str(hovered_fogged_force.get("name", "")) if hovered_fogged_force.size() > 0 else ""
			# Row FUN, FUN-4: a mark of the turn opens what it names (the
			# hover never takes one while an order is engaged).
			# A double click's second press opens nothing again (review, Dec
			# 8: a battle's report printed twice in the log).
			if hovered_turn_mark.size() > 0 and not event.shift_pressed and not event.ctrl_pressed:
				if not event.double_click:
					turn_mark_clicked.emit(hovered_turn_mark.duplicate(true))
				return
			# Row FUN, FUN-5: a strait's mark or a sea's plate — the first press
			# shows the sea map; in the sea map it opens THE ADMIRALTY.
			if hovered_sea_mark.size() > 0 and not event.shift_pressed and not event.ctrl_pressed:
				if not event.double_click:
					_press_sea_mark(hovered_sea_mark)
				return
			# CC-5: a click on a standing order's arrow opens its card — the
			# piece (or the fog chip) under the cursor wins: it is the more
			# particular thing, and every arrow starts at a piece's feet.
			if last_click_marshal == "" and last_click_fogged == "" \
					and not event.shift_pressed and not event.ctrl_pressed:
				var arrow := _order_arrow_under(event.position)
				if arrow != "":
					order_arrow_clicked.emit(arrow)
					return
			# Row PW: a plain click on a stack's label asks which of them — the
			# owner answers with a pick-list (never while an order is being
			# given: then the label is a target like any piece).
			if _hovered_stack.size() >= 2 and not event.shift_pressed and not event.ctrl_pressed \
					and not order_engaged() and stack_pick_check.is_valid() \
					and bool(stack_pick_check.call(_hovered_stack)):
				stack_clicked.emit(_stack_region(_hovered_stack),
					_hovered_stack.duplicate(), event.position)
				# The press is spent: the owner's list opens UNDER the cursor
				# with a click-away of its own, and the same press reaching it
				# through the GUI pass shut the list in the frame it opened.
				get_viewport().set_input_as_handled()
				# ...and the lead's hover box goes: it stood under the list.
				_clear_hover_state()
				queue_redraw()
				return
			# CC-3: a press on a piece of ours with nothing typed waits — 8 px
			# of travel make it a drag, a release where it stands the click.
			if _arm_piece_drag(event):
				return
			# NUI: a fleet piece or a hovered crossing (open water only — a
			# province always wins the hover) opens THE ADMIRALTY. CC-3: not
			# while a corps is selected — the click is an order then, and a
			# province beats the fleet pieces.
			if not order_engaged() and hovered_fleet.size() > 0:
				fleet_clicked.emit(str(hovered_fleet.get("nation", "")))
				return
			if not order_engaged() and hovered_sea_link.size() > 0:
				sea_link_clicked.emit(str(hovered_sea_link.get("a", "")),
					str(hovered_sea_link.get("b", "")))
				return
			var clicked_region = _lookup_region_from_color_map(_screen_to_map_position(event.position))
			if _label_region_hit != "":
				# S14G-19: a garrison chip is its province's. Row FUN, FUN-1: and a
				# piece, a name plate or a fog chip is the province HE stands in.
				clicked_region = _label_region_hit
			if clicked_region == "":
				clicked_region = hovered_region
			if clicked_region != "":
				# §4.4: clicks on unwired provinces are no-ops — the region is
				# outlined for coverage preview but has no gameplay data.
				if not _is_region_wired(clicked_region):
					return
				if event.double_click:
					# Session UI-5 (D7): a double-click centres the province.
					AudioManager.play("select")
					focus_on_region(clicked_region)
				region_clicked.emit(clicked_region)
			else:
				# UX pass July 16: clicking open water reads as "click away" —
				# let the owner dismiss whatever the last province click opened.
				map_dismiss_requested.emit()
			return
		elif event.button_index == MOUSE_BUTTON_RIGHT:
			# UX pass July 16: right-click on nothing = dismiss, the map-game
			# convention. Session UI-6: on a province or a piece it asks the
			# owner for the order's card; the right button never arms a drag.
			if is_panning:
				return
			last_click_shift = event.shift_pressed
			last_click_ctrl = event.ctrl_pressed
			last_click_marshal = str(hovered_marshal.get("name", "")) if hovered_marshal.size() > 0 else ""
			last_click_fogged = str(hovered_fogged_force.get("name", "")) if hovered_fogged_force.size() > 0 else ""
			var ctx_region = _lookup_region_from_color_map(_screen_to_map_position(event.position))
			if _label_region_hit != "":
				ctx_region = _label_region_hit
			if ctx_region == "":
				ctx_region = hovered_region
			if ctx_region != "" and not _is_region_wired(ctx_region):
				return
			# Row FUN, FUN-1: a fog chip names its man to the right button too, as
			# it does to the hover and the left click (it used to name nobody, so
			# the order became a march to his province where they were an attack).
			var ctx_piece := last_click_marshal if last_click_marshal != "" else last_click_fogged
			if ctx_region != "" or ctx_piece != "":
				order_context_requested.emit(str(ctx_region), ctx_piece)
			else:
				map_dismiss_requested.emit()
			return

	if event is InputEventMouseButton and not event.pressed and event.button_index == MOUSE_BUTTON_MIDDLE:
		is_panning = false


func _handle_pan_key_event(event: InputEventKey):
	var canon: InputEventKey = Keys.canonical(event) as InputEventKey   # Session UI-5 (D12)
	if canon != null:
		event = canon
	if event.echo:
		return
	var focused = get_viewport().gui_get_focus_owner()
	var text_focused = focused is LineEdit or focused is TextEdit
	if text_focused or not panning_enabled:
		if not event.pressed:
			_clear_pan_key_state()
		return

	if event.pressed and event.keycode in [KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN]:
		_player_moved_view()   # Session UI-3
	match event.keycode:
		KEY_LEFT:
			pan_keys_pressed["left"] = event.pressed
		KEY_RIGHT:
			pan_keys_pressed["right"] = event.pressed
		KEY_UP:
			pan_keys_pressed["up"] = event.pressed
		KEY_DOWN:
			pan_keys_pressed["down"] = event.pressed


func _clear_pan_key_state():
	pan_keys_pressed["left"] = false
	pan_keys_pressed["right"] = false
	pan_keys_pressed["up"] = false
	pan_keys_pressed["down"] = false


func _clear_hover_state():
	hovered_marshal = {}
	_hovered_stack = []   # row PW
	if order_layer != null:
		order_layer.clear_hover_ring()
	hovered_fogged_force = {}
	hovered_fleet = {}
	hovered_sea_link = {}
	hovered_turn_mark = {}   # row FUN, FUN-4
	if order_layer != null and order_layer.has_method("set_turn_mark_hover"):
		order_layer.set_turn_mark_hover(-1)
	hovered_sea_mark = {}    # row FUN, FUN-5
	if order_layer != null and order_layer.has_method("set_sea_mark_hover"):
		order_layer.set_sea_mark_hover("")
	_label_region_hit = ""   # S14G-19
	_set_hovered_region("")
	if order_layer != null:
		order_layer.set_arrow_hover("")   # CC-5


func _pointer_is_blocked() -> bool:
	"""SF7-X21: the owner's word that a modal covers the map
	(`main._is_modal_dialog_open`) — false when no owner set one (the smoke
	scenes, the capture harnesses)."""
	return THE_COVERED_MAP_HAS_NO_HOVER and pointer_blocked_check.is_valid() \
		and bool(pointer_blocked_check.call())


func _has_hover() -> bool:
	return hovered_region != "" or hovered_marshal.size() > 0 \
		or hovered_fogged_force.size() > 0 or hovered_fleet.size() > 0 \
		or hovered_sea_link.size() > 0 or hovered_turn_mark.size() > 0 \
		or hovered_sea_mark.size() > 0


func _should_handle_map_pointer_event(event) -> bool:
	if not panning_enabled:
		return false
	if not (event is InputEventMouseMotion or event is InputEventMouseButton):
		return false
	# CC-3: a pressed piece of ours follows the cursor over any panel, as a
	# pan does — its release is read wherever it lands.
	if is_panning or not _drag_pending.is_empty():
		return true
	# SF7-X21: a modal's dim backdrop lets motion through to the map (its
	# empty areas take no mouse), so the hovered-control guard below read
	# the map as hovered and drew province tooltips under the modal.
	if _pointer_is_blocked():
		return false
	var rect = get_global_rect()
	if not rect.has_point(event.position):
		return false
	var hovered_control = get_viewport().gui_get_hovered_control()
	if hovered_control != null and hovered_control != self and not is_ancestor_of(hovered_control):
		return false
	return true


# ═══ CC-3 "Select, click, Enter" + drag (row CC, Pre-Deploy S13c part 2) ═══
# The renderer is the canvas: the ring, the reach tint, the ghost road, the
# drag gesture. The owner (main.gd) is the mind — it selects, fetches the
# backend's quotes, opens the confirm card and sends through the typed road.

func _arm_piece_drag(event: InputEventMouseButton) -> bool:
	"""A plain press on a piece the owner lets drag waits for its release
	(the click) or 8 px of travel (the drag). Shift and Ctrl never drag."""
	if last_click_marshal == "" or event.shift_pressed or event.ctrl_pressed:
		return false
	if not drag_allowed_check.is_valid() or not bool(drag_allowed_check.call(hovered_marshal)):
		return false
	_drag_pending = {"marshal": last_click_marshal, "at": event.position}
	_dragging = false
	return true


func _release_piece_drag(event: InputEventMouseButton) -> void:
	if _drag_pending.is_empty():
		return
	var piece := str(_drag_pending["marshal"])
	var was_dragging := _dragging
	_drag_pending = {}
	_dragging = false
	_order_hover_last = ""   # (the review, lane A: the plain hover's meaning again, re-asked)
	if not was_dragging:
		# Released where it was pressed: the press's own click, emitted now —
		# on the province the piece stands in.
		last_click_marshal = piece
		var home := _region_of_marshal(piece)
		if home != "" and _is_region_wired(home):
			region_clicked.emit(home)
		return
	# A drop over a panel of the HUD is no target: the gesture is cancelled.
	var over = get_viewport().gui_get_hovered_control()
	if over != null and over != self and not is_ancestor_of(over):
		piece_drag_cancelled.emit(piece)
		return
	mouse_position = event.position
	_refresh_hover_state()
	last_click_marshal = str(hovered_marshal.get("name", "")) if hovered_marshal.size() > 0 else ""
	last_click_fogged = str(hovered_fogged_force.get("name", "")) if hovered_fogged_force.size() > 0 else ""
	last_click_shift = false
	last_click_ctrl = false
	var region := _lookup_region_from_color_map(_screen_to_map_position(event.position))
	if _label_region_hit != "":
		region = _label_region_hit   # row FUN, FUN-1: a drop on a piece is a drop on HIS province
	if region == "":
		region = hovered_region
	if region != "" and not _is_region_wired(region):
		region = ""
	if region == "" and last_click_marshal == "" and last_click_fogged == "":
		piece_drag_cancelled.emit(piece)   # open water: no target
		return
	# Row PW: a press that wobbled past the threshold and was let go on his OWN
	# province (on himself, or on bare ground there) is the click it was meant
	# as — he is selected; it used to open a march "to" the province he stands in.
	var home := _region_of_marshal(piece)
	if home != "" and region == home and last_click_marshal in ["", piece] and last_click_fogged == "":
		# The drag's start already selected him: a drop "on himself" keeps the
		# selection and clears the drag's line (the owner's own "self" arm).
		last_click_marshal = piece
		piece_dropped.emit(piece, home)
		return
	AudioManager.play("boots")
	piece_dropped.emit(piece, region)


func _cancel_piece_drag() -> void:
	var piece := str(_drag_pending.get("marshal", ""))
	_drag_pending = {}
	_dragging = false
	_order_hover_last = ""
	if piece != "":
		piece_drag_cancelled.emit(piece)


func _order_hover_tick() -> void:
	"""While a corps is selected or a piece is dragged, tell the owner when the
	thing under the cursor changes (it answers with `show_order_ghost`); a
	drag over ground no road is quoted to draws a plain line to the cursor."""
	if order_selected == "" and not _dragging:
		_order_hover_last = ""
		return
	var marshal_name := str(hovered_marshal.get("name", "")) if hovered_marshal.size() > 0 else ""
	if marshal_name == "" and hovered_fogged_force.size() > 0:
		marshal_name = str(hovered_fogged_force.get("name", ""))   # CC-X11: a chip names him
	# Row FUN, FUN-1: over a piece the province is HIS (`_label_region_hit`) —
	# `hovered_region` is "" there, and a court's corps we are not at war with
	# read as no target at all: the line blanked and a click let the selection
	# go. A piece standing in an unwired province offers no order (its click
	# is a no-op), so its tag is not drawn either.
	var region := hovered_region if hovered_region != "" else _label_region_hit
	if region != "" and not _is_region_wired(region):
		region = ""
		marshal_name = ""
	var key := region + "|" + marshal_name
	if key != _order_hover_last:
		_order_hover_last = key
		order_hover.emit(region, marshal_name)
	# (the review, lane A) a tag standing by the cursor — a road being read —
	# follows the cursor across a large province instead of staying behind
	if order_layer != null and order_layer.has_method("follow_cursor"):
		order_layer.follow_cursor(mouse_position - global_position)
	if _dragging and not _order_ghost_set and order_layer != null:
		var feet = _order_piece_feet(order_selected)
		if not feet.is_empty():
			order_layer.set_ghost_to_cursor(feet["feet"], mouse_position - global_position)


func _region_of_marshal(marshal_name: String) -> String:
	for region_name in region_marshals:
		for m in region_marshals[region_name]:
			if m is Dictionary and str(m.get("name", "")) == marshal_name:
				return region_name
	return ""


func _stack_region(keys: Array) -> String:
	"""Row PW: the ONE province a stack stands in — "" when a gathered plate
	spans more than one (the pick-list then names no place)."""
	var region := ""
	for k in keys:
		var r := _region_of_marshal(str(k))
		if region == "":
			region = r
		elif r != region:
			return ""
	return region


func _order_home_region() -> String:
	return _region_of_marshal(order_selected) if order_selected != "" else ""


func _order_piece_feet(marshal_name: String) -> Dictionary:
	"""The piece's feet (WORLD) and a ring radius — from its hover box."""
	for hitbox in marshal_hitboxes:
		var m = hitbox["marshal"]
		if m is Dictionary and str(m.get("name", "")) == marshal_name:
			var rect: Rect2 = hitbox["rect"]
			return {"feet": Vector2(rect.get_center().x, rect.end.y), "radius": rect.size.x * 0.62}
	return {}


func _sync_hover_ring() -> void:
	"""Row PW: the quiet ring under the piece of OURS the cursor would pick
	(the owner's `drag_allowed_check` — ours, in the field, the line free),
	and the hand cursor over any piece. Gone when the hover is no piece."""
	if order_layer == null:
		return
	var key := str(hovered_marshal.get("name", "")) if hovered_marshal.size() > 0 else ""
	if key == "":
		order_layer.clear_hover_ring()
		return
	mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	if key == order_selected or not drag_allowed_check.is_valid() \
			or not bool(drag_allowed_check.call(hovered_marshal)):
		order_layer.clear_hover_ring()
		return
	var feet := _order_piece_feet(key)
	if feet.is_empty():
		order_layer.clear_hover_ring()
		return
	order_layer.set_hover_ring(feet["feet"], float(feet["radius"]))


func _refresh_order_ring() -> void:
	"""The ring at the selected corps' feet — or, CC-5, at every member's of
	a group; the arrows step back while either is held."""
	if order_layer == null:
		return
	var members: Array = order_group if order_group.size() >= 2 \
		else ([order_selected] if order_selected != "" else [])
	var rings: Array = []
	for key in members:
		var feet := _order_piece_feet(str(key))
		if not feet.is_empty():
			rings.append({"at": feet["feet"], "r": float(feet["radius"])})
	order_layer.set_rings(rings)
	order_layer.set_arrow_focus(order_selected, not members.is_empty())


# ═══ CC-5 "The war table" (row CC, Pre-Deploy S13c part 3) ═══

func order_engaged() -> bool:
	"""A corps — or a CC-5 group — is selected: a click is an order then (a
	province beats the fleets)."""
	return order_selected != "" or order_group.size() >= 2


func set_order_group(keys: Array) -> void:
	"""CC-5: the owner's Ctrl-click group (two or more roster keys; fewer is
	no group) — a ring at every member's feet."""
	order_group = keys.duplicate() if keys.size() >= 2 else []
	if map_label_layer != null:
		map_label_layer.regather()   # Session UI-6: a selected plate stays a lead
	_refresh_order_ring()
	_refresh_arrow_hover(mouse_position)


func _refresh_order_arrows() -> void:
	"""CC-5: every standing order of ours as an arrow along the road it has
	still to walk — read from the board (`tactical_state.order_road`, which
	only our own corps carry: the fog boundary) and drawn by the order layer.
	A support or a follow ends on the friend's feet; a hold stands as an
	anchor where it holds. Rule 8: the board's own entries, no search."""
	if order_layer == null:
		return
	var positions = _get_active_region_positions()
	var arrows: Array = []
	for region_name in region_marshals:
		for m in region_marshals[region_name]:
			if not (m is Dictionary):
				continue
			var ts = m.get("tactical_state", null)
			var info = ts.get("order_road", {}) if ts is Dictionary else {}
			if not (info is Dictionary) or info.is_empty():
				continue
			var key := str(m.get("name", ""))
			var feet := _order_piece_feet(key)
			var points: Array = [feet.get("feet", positions.get(region_name, Vector2.ZERO))]
			var road = info.get("road", [])
			for r in (road if road is Array else []):
				if positions.has(str(r)):
					points.append(positions[str(r)])
			var kind := str(info.get("kind", ""))
			var friend := str(info.get("friend", ""))
			if friend != "" and kind in ["support", "follow"]:
				var at := _order_piece_feet(friend)
				if not at.is_empty():
					if points.size() > 1 and road is Array and not road.is_empty() \
							and str(road.back()) == str(info.get("dest", "")):
						points[points.size() - 1] = at["feet"]   # on his piece, not the province's centre
					else:
						points.append(at["feet"])
			arrows.append({"marshal": key, "kind": kind, "points": points,
				"anchor": kind == "hold", "label": order_arrow_label(info),
				"halted": bool(info.get("halted", false))})
	order_layer.set_arrows(arrows)
	# Row IC: the danger marks are seated from the same board (a boot whose
	# names arrived before the map knew where its provinces stand).
	if not _danger_regions.is_empty():
		set_danger_regions(_danger_regions)
	# Row IC, directives: so are the war goals' gold rings.
	if not _goal_regions.is_empty():
		set_goal_regions(_goal_regions)
	# Row FUN, FUN-4: and the turn's marks.
	if not _turn_marks.is_empty():
		set_turn_marks(_turn_marks)


func order_arrow_label(info: Dictionary) -> String:
	"""The badge on an arrow: where the order is bound and its clock — the
	backend's own numbers (`order_road`), composed for the eye."""
	if bool(info.get("halted", false)):
		return "halted — awaiting your word"
	var road = info.get("road", [])
	var on_road: bool = road is Array and not road.is_empty()
	var turns := int(info.get("turns", 0))
	var clock := "this turn" if turns <= 0 else Utils.plural(turns, "turn")
	var dest := str(info.get("dest", ""))
	var who := str(info.get("target_shown", ""))
	# CC-4: what the march does on arrival (D7), what the hold watches for (D8).
	var then := str(info.get("then", ""))
	var watch_who := str(info.get("watch_who", ""))
	# Row IC, Session 2: the first line's own IF, in the backend's words ("if he
	# is attacked · +1 more") - "if <whom> comes" was true of one IF only
	var watch_short := str(info.get("watch_short", ""))
	match str(info.get("kind", "")):
		"march":
			return dest + " · " + (clock if on_road else "arriving") + ((" · then " + then) if then != "" else "")
		"pursue":
			return "pursues " + who + ((" · " + clock) if on_road else "")
		"hold":
			# Row IC, Session 2b: a man on his task to prove himself who marches
			# on a place as this turn ends - never "holds <where he stands>".
			var goes := str(info.get("goes_for", ""))
			if goes != "":
				return "marches on " + goes + " as this turn ends"
			if on_road:
				return "to hold " + dest + " · " + clock
			var more := int(info.get("holds_for", 0))
			return "holds " + dest + ((" · " + Utils.plural(more, "more turn")) if more > 0 else "") \
				+ ((" · " + watch_short) if watch_short != ""
					else ((" · if " + watch_who + " comes") if watch_who != "" else ""))
		"support":
			return "supports " + who + ((" · " + clock) if on_road else "")
		"follow":
			return "follows " + who + ((" · " + clock) if on_road else "")
	return who


func _arrows_take_clicks() -> bool:
	"""An arrow answers the pointer only while nothing is selected and the
	owner allows it (the line empty, nothing on the wire)."""
	return order_layer != null and order_selected == "" and order_group.size() < 2 \
		and arrow_click_check.is_valid() and bool(arrow_click_check.call())


func _order_arrow_under(screen_pos: Vector2) -> String:
	if not _arrows_take_clicks():
		return ""
	return order_layer.arrow_at(screen_pos - order_layer.global_position)


func _refresh_arrow_hover(screen_pos: Vector2) -> void:
	"""The arrow under the cursor thickens (a piece or a chip under it wins)."""
	if order_layer == null:
		return
	var hit := ""
	if hovered_marshal.is_empty() and hovered_fogged_force.is_empty():
		hit = _order_arrow_under(screen_pos)
	order_layer.set_arrow_hover(hit)


func focus_on_marshal(marshal_name: String) -> void:
	"""CC-5: the camera on his piece (else on his province)."""
	var feet := _order_piece_feet(marshal_name)
	if not feet.is_empty():
		focus_on_map_point(feet["feet"])
		return
	var home := _region_of_marshal(marshal_name)
	if home != "":
		focus_on_region(home)


func order_arrow_screen_rect(marshal_name: String) -> Rect2:
	"""CC-5: one arrow's box on screen (GLOBAL; empty when he has none) —
	the arrow card stands clear of it."""
	if order_layer == null:
		return Rect2()
	var local: Rect2 = order_layer.arrow_rect(marshal_name)
	if local.size == Vector2.ZERO:
		return Rect2()
	return Rect2(local.position + order_layer.global_position, local.size)


func screen_point_of_arrow(marshal_name: String) -> Vector2:
	"""CC-5: the centre of his arrow's badge on screen — where a pushed click
	must land to touch it (the harness, the walk)."""
	if order_layer == null:
		return Vector2(-1, -1)
	for geo in order_layer._arrow_geometry():
		if str(geo["marshal"]) == marshal_name:
			return (geo["badge"] as Rect2).get_center() + order_layer.global_position
	return Vector2(-1, -1)


func set_order_selection(marshal_name: String) -> void:
	"""CC-3: the corps the owner selected (roster key) — the ring at his feet;
	his reach is tinted when it comes back (`set_order_reach`)."""
	order_selected = marshal_name
	if map_label_layer != null:
		map_label_layer.regather()   # Session UI-6: a selected plate stays a lead
	_order_bands = {}
	_order_reach_ok = false
	_order_hover_last = ""
	clear_order_ghost()
	clear_order_tag()   # row FUN, FUN-1: a selection let go takes its tag with it
	_refresh_order_ring()
	_refresh_reach_fill()
	# Hover what is under the cursor now, without waiting for a motion.
	_order_hover_tick()


func set_order_reach(payload: Dictionary) -> void:
	"""CC-3: `GET /march_reach`'s answer for the selected corps — each
	province he can march to, banded by the march's own clock."""
	_order_bands = {}
	_order_reach_ok = bool(payload.get("ok", false))
	var reach = payload.get("reach", {})
	if reach is Dictionary:
		for region_name in reach:
			var row = reach[region_name]
			if row is Dictionary:
				_order_bands[str(region_name)] = order_band(int(row.get("turns", 0)))
	_refresh_reach_fill()


func clear_order_selection() -> void:
	order_selected = ""
	order_group = []   # CC-5: the group goes with the selection
	_order_bands = {}
	_order_reach_ok = false
	_order_hover_last = ""
	_drag_pending = {}
	_dragging = false
	clear_order_ghost()
	# Row FUN, FUN-1: the tag goes with the selection ("Let Soult go" stood on
	# the map after Esc had let him go — found by the real-window probe).
	clear_order_tag()
	_refresh_order_ring()
	_refresh_reach_fill()
	# ...and the province or piece under the cursor speaks again at once.
	queue_redraw()


func show_order_ghost(road: Array, kind: String, label: String, steps_per_turn: int = 1) -> void:
	"""CC-3: draw `road` (the quote's provinces, his own stripped) from the
	selected piece's feet, a pip at each turn's end, `label` at its head."""
	if order_layer == null:
		return
	var feet := _order_piece_feet(order_selected)
	var positions = _get_active_region_positions()
	var start: Vector2 = feet.get("feet", positions.get(_order_home_region(), Vector2.ZERO))
	var points: Array = [start]
	for r in road:
		if positions.has(str(r)):
			points.append(positions[str(r)])
	var pips: Array = []
	var step := maxi(1, steps_per_turn)
	var k := step - 1
	while k < road.size() - 1:
		pips.append(k + 1)
		k += step
	order_layer.set_ghost(points, kind, label, pips)
	_order_ghost_set = points.size() > 1


func clear_order_ghost() -> void:
	_order_ghost_set = false
	if order_layer != null:
		order_layer.clear_ghost()


func show_order_tag(text: String, at_piece: String = "") -> void:
	"""Row FUN, FUN-1 (November 25, 2026): a tag with no road — "Select
	Davout" at his feet, "Let Soult go", a refusal's reason, a road being
	read — at the feet of the piece named, else by the cursor (never at the
	head of a road it does not belong to). "" clears it."""
	if order_layer == null or not order_layer.has_method("set_tag"):
		return
	if text == "":
		order_layer.clear_tag()
		return
	if at_piece != "":
		var feet := _order_piece_feet(at_piece)
		if not feet.is_empty():
			order_layer.set_tag(text, feet["feet"], true)
			return
	order_layer.set_tag(text, mouse_position - global_position, false)


func clear_order_tag() -> void:
	if order_layer != null and order_layer.has_method("clear_tag"):
		order_layer.clear_tag()


func fade_order_ghost(on: bool) -> void:
	"""Row FUN, FUN-1: the last road stays drawn, faded, while the next one is
	read — the line never blanks between two targets that both have roads."""
	if order_layer != null and order_layer.has_method("set_ghost_faded"):
		order_layer.set_ghost_faded(on)


func flash_regions(names: Array) -> void:
	"""Row PW: the provinces that changed hands while the turn turned pulse on
	the map for a few seconds (`map_order_layer.set_flashes`) — a name the
	sheet does not carry is skipped."""
	if order_layer == null or not order_layer.has_method("set_flashes"):
		return
	var positions = _get_active_region_positions()
	var points: Array = []
	for n in names:
		if positions.has(str(n)):
			points.append(positions[str(n)])
	order_layer.set_flashes(points)


var _danger_regions: Array = []


func set_danger_regions(names: Array) -> void:
	"""Row IC: the provinces of ours an enemy in sight could walk into next
	turn (the backend's `desk.danger`) wear a standing warning mark
	(`map_order_layer.set_dangers`) — a name the sheet does not carry is
	skipped; [] clears them."""
	_danger_regions = names.duplicate()
	if order_layer == null or not order_layer.has_method("set_dangers"):
		return
	var positions = _get_active_region_positions()
	var points: Array = []
	var shown: Array = []      # lever L3: each mark wears its province's name
	for n in names:
		if positions.has(str(n)):
			points.append(positions[str(n)])
			shown.append(str(n))
	order_layer.set_dangers(points, shown)
	# the map's names dodge each mark and its plate (a nation's name under the
	# plate hid half of both — seen in the real client)
	if map_label_layer != null and map_label_layer.has_method("set_mark_boxes") \
			and order_layer.has_method("mark_boxes"):
		# Row IC, directives: the goal ring's boxes join the danger marks' (one list for the label layer)
		map_label_layer.set_mark_boxes(order_layer.mark_boxes())


func danger_regions() -> Array:
	"""The provinces marked as in danger now (read by the driven tests)."""
	return _danger_regions.duplicate()


# Row FUN, FUN-4 "the turn diet" (December 8, 2026): the turn told on the map.
# The caller (`main.gd`) hands in the backend's `turn_marks` rows whole — each
# {kind, region, line, tone, open, nation?, lines?, mailbox_id?}; the order
# layer draws them (`map_order_layer.set_turn_marks`), this renderer reads the
# hover and the press.
const TURN_MARK_GLYPHS := {"battle": "war", "lost": "europe", "gained": "europe",
		"allies": "europe", "turned": "threat", "envoy": "envoy"}
const TURN_MARK_DOORS := {
	"report": "Click — the province, and the battle's report in the log",
	"province": "Click — the province",
	"court": "Click — this court in the Cabinet",
	"letter": "Click — the Envoys list",
}
const TURN_MARK_WRAP := 52       # characters a hover line holds


func set_turn_marks(rows: Array) -> void:
	"""The turn's marks (the backend's `turn_marks`); [] clears them. A
	province the sheet does not carry is skipped; a second mark of one province
	stands beside the first."""
	var kept: Array = []
	for row in rows:
		if row is Dictionary:
			kept.append((row as Dictionary).duplicate(true))
	_turn_marks = kept
	hovered_turn_mark = {}
	# the layer's thick rim goes with the hover (review, Dec 8: the layer's
	# own setter keeps its index when the entries are equal — a rim with no
	# tooltip until the mouse moved)
	if order_layer != null and order_layer.has_method("set_turn_mark_hover"):
		order_layer.set_turn_mark_hover(-1)
	if order_layer == null or not order_layer.has_method("set_turn_marks"):
		return
	var positions = _get_active_region_positions()
	var entries: Array = []
	var slots := {}
	for i in range(_turn_marks.size()):
		var row: Dictionary = _turn_marks[i]
		var region := str(row.get("region", ""))
		if not positions.has(region):
			continue
		var slot: int = int(slots.get(region, 0))
		slots[region] = slot + 1
		entries.append({"at": positions[region], "slot": slot, "index": i,
			"glyph": str(TURN_MARK_GLYPHS.get(str(row.get("kind", "")), "turn")),
			"tone": str(row.get("tone", "info"))})
	order_layer.set_turn_marks(entries)
	if map_label_layer != null and map_label_layer.has_method("set_mark_boxes") \
			and order_layer.has_method("mark_boxes"):
		map_label_layer.set_mark_boxes(order_layer.mark_boxes())


func turn_marks() -> Array:
	"""The marks handed in now (read by the driven tests)."""
	return _turn_marks.duplicate(true)


func turn_mark_point(index: int) -> Vector2:
	"""Where mark `index` stands on the screen (the driven tests hover it), or
	(-1, -1) when it is not drawn."""
	if order_layer == null or index < 0 or index >= _turn_marks.size():
		return Vector2(-1, -1)
	var region := str((_turn_marks[index] as Dictionary).get("region", ""))
	var slot := 0
	for i in range(index):
		if str((_turn_marks[i] as Dictionary).get("region", "")) == region:
			slot += 1
	var at := screen_point_of_region(region)
	if at.x < 0 or not order_layer.has_method("turn_mark_slot_offset"):
		return at
	return at + order_layer.turn_mark_slot_offset(slot)


func _turn_mark_index_under(screen_pos: Vector2) -> int:
	if order_layer == null or not order_layer.has_method("turn_mark_at") or _turn_marks.is_empty():
		return -1
	var i: int = int(order_layer.turn_mark_at(screen_pos - order_layer.global_position))
	return i if i >= 0 and i < _turn_marks.size() else -1


func _draw_turn_mark_tooltip() -> void:
	var m := hovered_turn_mark
	var lines: Array = []
	var tone := Color(0.85, 0.75, 0.55)
	if order_layer != null and order_layer.has_method("turn_mark_tone"):
		tone = order_layer.turn_mark_tone(str(m.get("tone", "info")))
	var head := Utils.humanize_nation_keys_in_text(str(m.get("line", "")))
	var first := true
	for part in Utils.wrap_text(head, TURN_MARK_WRAP).split("\n"):
		_push_tooltip_line(lines, part, Color.WHITE, 13 if first else 12)
		first = false
	var report = m.get("lines", [])
	if report is Array and not (report as Array).is_empty():
		_push_tooltip_spacer(lines, 6.0)
		for row in report:
			for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(str(row)), TURN_MARK_WRAP).split("\n"):
				_push_tooltip_line(lines, part, Utils.MAP_TEXT_GREY)
	var door := str(TURN_MARK_DOORS.get(str(m.get("open", "")), ""))
	if door != "":
		_push_tooltip_spacer(lines, 6.0)
		_push_tooltip_line(lines, door, Color(0.85, 0.75, 0.55))
	_draw_tooltip_lines(lines, 360.0, Color(0.08, 0.07, 0.06, 0.95), tone)


# Row IC, directives (November 19, 2026): the war goals' gold rings. The
# caller (`main.gd`) passes ONLY the rings to draw, each {"region", "label"}.
var _goal_regions: Array = []


func set_goal_regions(goals: Array) -> void:
	"""Each goal's province wears a gold ring and its label
	(`map_order_layer.set_goals`) — a name the sheet does not carry is
	skipped; [] clears them."""
	_goal_regions = goals.duplicate()
	if order_layer == null or not order_layer.has_method("set_goals"):
		return
	var positions = _get_active_region_positions()
	var points: Array = []
	var labels: Array = []
	for g in goals:
		if not (g is Dictionary):
			continue
		var n := str((g as Dictionary).get("region", ""))
		if n != "" and positions.has(n):
			points.append(positions[n])
			labels.append(str((g as Dictionary).get("label", "")))
	order_layer.set_goals(points, labels)
	# the map's names dodge the rings too (one list with the danger marks)
	if map_label_layer != null and map_label_layer.has_method("set_mark_boxes") \
			and order_layer.has_method("mark_boxes"):
		map_label_layer.set_mark_boxes(order_layer.mark_boxes())


func goal_regions() -> Array:
	"""The provinces ringed as war goals now (read by the driven tests)."""
	var out: Array = []
	for g in _goal_regions:
		if g is Dictionary and str((g as Dictionary).get("region", "")) != "":
			out.append(str((g as Dictionary)["region"]))
	return out


# ═══ Row PW part 2 (November 18, 2026): the enemy's moves, played on the map ═══
# The user, of the report after End Turn: "can we show the pieces moving or
# something better?" The pieces already slid from province to province — in
# 0.45 s, all at once, under the report's window. A PLAYED board changes in
# two beats the player can watch: the pieces march first, to where they stand
# on the new board, while every province that changed hands keeps its old
# holder's colour; then the new board stands whole (`finish_play`) and those
# provinces take their new colour where the eye already is. Nothing is shown
# that the new board does not show: both boards are the fog-filtered ones the
# server sent.
var _play_seconds: float = 0.0     # > 0 only inside `play_all_regions`: the march's length
var _play_applying: bool = false
var _play_final: Dictionary = {}   # the new board, while its pieces march
var _play_moved: int = 0
var _play_serial: int = 0          # one played board; a later one, or its finish, moves it on
# The review (PW2-R9): a played board whose caller never comes back for beat two
# (another window answered the same response first) finishes ITSELF this long
# after its march — it never stands in its old colours with its marchers out.
const PLAY_SELF_FINISH_S := 0.3


func play_all_regions(map_data: Dictionary, seconds: float) -> Dictionary:
	"""Beat one. Returns {"changed": the provinces that change hands (names),
	"moved": how many pieces march}."""
	var changed: Array = []
	var held: Dictionary = {}
	for region_name in map_data:
		var row = map_data[region_name]
		held[region_name] = row
		if not (row is Dictionary) or not region_controllers.has(region_name):
			continue
		var new_holder = (row as Dictionary).get("controller", "Neutral")
		if new_holder == null:
			new_holder = "Neutral"
		var old_holder = region_controllers[region_name]
		if str(old_holder) != str(new_holder):
			changed.append(str(region_name))
			var kept: Dictionary = (row as Dictionary).duplicate()
			kept["controller"] = old_holder
			held[region_name] = kept
	# The MARKERS march too. A corps the fog half-hides is a marker ("Mack ?"),
	# rebuilt where the new board has it: it jumped. Every name that stands in
	# one province on the board that stands and in another on the new one —
	# marker to marker, marker to piece (he came into sight), piece to marker
	# (he left it) — is held OUT of the board the march is shown on and walks
	# there as a marching marker (`_play_spawn_marker`); the new board, whole,
	# puts him down where he arrives. (Piece to piece is the standee's own
	# march.) Names and places are the two boards' own: nothing is shown that
	# they do not show.
	var was: Dictionary = _play_places(region_marshals, region_fogged_forces)
	var new_marshals: Dictionary = {}
	var new_forces: Dictionary = {}
	for region_name in map_data:
		var new_row = map_data[region_name]
		if new_row is Dictionary:
			new_marshals[region_name] = (new_row as Dictionary).get("marshals", [])
			new_forces[region_name] = (new_row as Dictionary).get("fogged_forces", [])
	var will: Dictionary = _play_places(new_marshals, new_forces)
	var marchers: Array = []
	for mname in will:
		if not was.has(mname):
			continue
		var a: Dictionary = was[mname]
		var b: Dictionary = will[mname]
		if str(a["region"]) == str(b["region"]):
			continue
		if bool(a["piece"]) and bool(b["piece"]) and pieces_layer != null:
			continue
		marchers.append({"name": str(mname), "from": str(a["region"]), "to": str(b["region"]),
			"nation": str(b["nation"])})
	for g in marchers:
		var dest = held.get(g["to"])
		if not (dest is Dictionary):
			continue
		var kept_row: Dictionary = (dest as Dictionary).duplicate()
		var who: String = g["name"]
		for key in ["marshals", "fogged_forces"]:
			var rows = kept_row.get(key, [])
			if rows is Array:
				kept_row[key] = (rows as Array).filter(
					func(m): return not (m is Dictionary and str((m as Dictionary).get("name", "")) == who))
		held[g["to"]] = kept_row
	_play_moved = 0
	_play_seconds = maxf(seconds, 0.0)
	_play_applying = true
	update_all_regions(held)
	_play_applying = false
	var marched: int = _play_moved
	for g in marchers:
		if _play_spawn_marker(g, _play_seconds):
			marched += 1
	var march_s: float = _play_seconds
	_play_seconds = 0.0
	_play_final = map_data
	_play_serial += 1
	if is_inside_tree():
		get_tree().create_timer(march_s + PLAY_SELF_FINISH_S).timeout.connect(
			_play_self_finish.bind(_play_serial))
	return {"changed": changed, "moved": marched}


func _play_self_finish(serial: int) -> void:
	"""The played board's own clock: a later board, or the caller's own
	`finish_play`, has moved the serial on and there is nothing to do."""
	if serial == _play_serial:
		finish_play()


func _play_places(marshals_by_region: Dictionary, forces_by_region: Dictionary) -> Dictionary:
	"""Who stands where on a board: name -> {region, nation, piece}. A force
	the fog leaves nameless ("?") cannot be followed and is not here."""
	var out := {}
	for region_name in marshals_by_region:
		var rows = marshals_by_region[region_name]
		if not (rows is Array):
			continue
		for m in rows:
			if m is Dictionary and str(m.get("name", "")) != "":
				out[str(m.get("name"))] = {"region": str(region_name),
					"nation": str(m.get("nation", "")), "piece": true}
	for region_name in forces_by_region:
		var rows = forces_by_region[region_name]
		if not (rows is Array):
			continue
		for f in rows:
			if f is Dictionary and not (str(f.get("name", "")) in ["", "?"]) and not out.has(str(f.get("name"))):
				out[str(f.get("name"))] = {"region": str(region_name),
					"nation": str(f.get("nation", "")), "piece": false}
	return out


func _play_spawn_marker(g: Dictionary, seconds: float) -> bool:
	"""A marker on the march: the man's name on his plate over a round token,
	sliding from where the board that stood showed him to where the new board
	shows him. A child of the force layer — the next board's rebuild frees it."""
	var positions = _get_active_region_positions()
	if force_layer == null or not positions.has(g["from"]) or not positions.has(g["to"]):
		return false
	var colors = _get_colors()
	var nation_color: Color = colors.get(str(g["nation"]), Utils.MAP_NEUTRAL_NATION)
	var chip_size: Vector2 = MARSHAL_ICON_SIZE * _furniture_scale
	var marker := Control.new()
	marker.name = "MarchingMarker"
	marker.mouse_filter = Control.MOUSE_FILTER_IGNORE
	marker.size = chip_size
	var token := Panel.new()
	token.mouse_filter = Control.MOUSE_FILTER_IGNORE
	token.size = chip_size
	var rim = _plaque(MapPlaque.Kind.FOG, nation_color.lightened(0.25))
	rim.bg_color = Color(0.06, 0.07, 0.1, 0.9)
	token.add_theme_stylebox_override("panel", rim)
	marker.add_child(token)
	var shown: String = Utils.display_marshal_name(str(g["name"]))
	var font = ThemeDB.fallback_font
	var name_width: float = font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, _furn_px("name")).x + 4.0
	var name_h: float = _furn(14.0)
	var plate := Label.new()
	plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	plate.text = shown
	plate.size = Vector2(name_width, name_h)
	plate.position = Vector2(chip_size.x / 2.0 - name_width / 2.0, -name_h - _furn(1.0))
	_style_furniture(plate, "name")
	plate.add_theme_color_override("font_color", Color(PLAQUE_IVORY, 0.95))
	plate.add_theme_stylebox_override("normal", _nameplate(nation_color, false))
	marker.add_child(plate)
	var slot := Vector2(-chip_size.x / 2.0, MARSHAL_ICON_Y_OFFSET)
	marker.position = _world_to_layer_position((positions[g["from"]] as Vector2) + slot)
	force_layer.add_child(marker)
	marker.create_tween().tween_property(marker, "position",
			_world_to_layer_position((positions[g["to"]] as Vector2) + slot), maxf(seconds, 0.05)) \
		.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN_OUT)
	# Row PW part 3: a force the fog half-hides leaves its trail too, and is
	# heard faintly — a column somewhere beyond the outposts.
	if order_layer != null and order_layer.has_method("add_trail"):
		order_layer.add_trail([positions[g["from"]], positions[g["to"]]], nation_color, maxf(seconds, 0.05))
	AudioManager.play("march_step")
	return true


func finish_play() -> bool:
	"""Beat two: the new board, whole. False when no played board stands
	(already finished, or another board has arrived since)."""
	_play_serial += 1   # its own clock (`PLAY_SELF_FINISH_S`) has nothing left to do
	if _play_final.is_empty():
		return false
	var final: Dictionary = _play_final
	_play_final = {}
	_play_applying = true
	update_all_regions(final)
	_play_applying = false
	return true


func region_on_screen(region_name: String, margin: float = 48.0) -> bool:
	var p := screen_point_of_region(region_name)
	if p.x < 0.0:
		return false
	return Rect2(global_position, size).grow(-margin).has_point(p)


func order_screen_rect() -> Rect2:
	"""CC-3: the selected corps' ring and ghost road on screen (GLOBAL
	coordinates; empty with neither) — the card stands clear of it."""
	if order_layer == null:
		return Rect2()
	var local: Rect2 = order_layer.screen_rect()
	if local.size == Vector2.ZERO:
		return Rect2()
	return Rect2(local.position + global_position, local.size)


func rearm_order_hover() -> void:
	"""CC-3: the card shut over the map — read what stands under the cursor
	now and say it again (the modal cleared the hover under it)."""
	_order_hover_last = ""
	if order_selected == "":
		return
	_refresh_hover_state()
	_order_hover_tick()


func order_band_legend_bbcode() -> String:
	"""CC-3: the strip's legend — each ETA band's swatch in the band's own
	colour (opaque, on the strip's dark ground) beside its name. Composed
	here, where the band colours live: they are the tint's, not the war
	room's text palette."""
	var parts := PackedStringArray()
	for i in range(ORDER_BAND_COLORS.size()):
		var c: Color = ORDER_BAND_COLORS[i]
		parts.append("[color=#%s]■[/color] %s" % [Color(c.r, c.g, c.b).to_html(false), ORDER_BAND_NAMES[i]])
	return "   ".join(parts)


func is_dragging_piece() -> bool:
	return _dragging


func order_report() -> Dictionary:
	"""What the order gesture holds — read by the CC harness."""
	return {
		"selected": order_selected,
		"group": order_group.duplicate(),
		"bands": _order_bands.duplicate(),
		"tint_visible": reach_fill_layer != null and reach_fill_layer.visible,
		"layer": order_layer.report() if order_layer != null else {},
		"drag_pending": not _drag_pending.is_empty(),
		"dragging": _dragging,
	}


func screen_point_of_world(world_position: Vector2) -> Vector2:
	"""A WORLD point in the viewport's (root) coordinates — where a pushed
	mouse event must land to touch it."""
	if map_viewport == null:
		return world_position
	return global_position + (map_viewport.canvas_transform * world_position) / _viewport_pixel_scale()


func screen_point_of_marshal(marshal_name: String) -> Vector2:
	"""His piece's centre on screen — else the fog chip that names him."""
	for hitbox in marshal_hitboxes:
		var m = hitbox["marshal"]
		if m is Dictionary and str(m.get("name", "")) == marshal_name:
			return screen_point_of_world((hitbox["rect"] as Rect2).get_center())
	for hitbox in fogged_force_hitboxes:
		var f = hitbox.get("force", {})
		if f is Dictionary and str(f.get("name", "")) == marshal_name:
			return screen_point_of_world((hitbox["rect"] as Rect2).get_center())
	return Vector2(-1, -1)


func screen_point_of_region(region_name: String) -> Vector2:
	var positions = _get_active_region_positions()
	if not positions.has(region_name):
		return Vector2(-1, -1)
	return screen_point_of_world(positions[region_name])


func _draw():
	if _tooltip_waits():
		if tooltip_layer != null:
			tooltip_layer.clear_tooltip()
		return
	if order_selected != "" and order_group.size() < 2:
		# Row FUN, FUN-1 (November 25, 2026): one corps selected — the order's
		# tag is the word (`show_order_ghost`, `show_order_tag`): no province
		# box and no marshal box over the ground the next click is meant for.
		# They used to take turns with the line as it came and went (the
		# second play: "the line goes crazy"). A Ctrl-click group keeps its
		# boxes — no tag speaks for a group.
		if tooltip_layer != null:
			tooltip_layer.clear_tooltip()
		return
	if hovered_turn_mark.size() > 0:
		_draw_turn_mark_tooltip()   # row FUN, FUN-4
	elif hovered_sea_mark.size() > 0:
		_draw_sea_mark_tooltip()    # row FUN, FUN-5
	elif hovered_marshal.size() > 0:
		# Row PW: the selected corps' card already stands on the screen — a
		# second box over him covers the ground the next click is meant for.
		if order_selected != "" and str(hovered_marshal.get("name", "")) == order_selected:
			if tooltip_layer != null:
				tooltip_layer.clear_tooltip()
		else:
			_draw_marshal_tooltip()
	elif hovered_fogged_force.size() > 0:
		_draw_fogged_force_tooltip()
	elif hovered_fleet.size() > 0:
		_draw_fleet_tooltip()
	elif hovered_sea_link.size() > 0:
		_draw_sea_link_tooltip()
	elif order_layer != null and order_layer.arrow_hovered() != "" and tooltip_layer != null:
		# CC-5: the hovered arrow's badge is the word — no province card over it.
		tooltip_layer.clear_tooltip()
	elif hovered_region != "" and not _is_region_wired(hovered_region):
		# §4.4: unwired provinces never populate region_full_data, so the
		# standard region tooltip cannot render. Show a dedicated placeholder
		# tooltip so authors can still identify the province by name.
		_draw_unwired_region_tooltip()
	elif hovered_region != "" and region_full_data.has(hovered_region):
		_draw_region_tooltip()
	elif tooltip_layer != null:
		tooltip_layer.clear_tooltip()


func _screen_to_map_position(screen_position: Vector2) -> Vector2:
	if map_viewport == null:
		return screen_position
	var local_pos = screen_position - global_position
	# local_pos is in the Control's LOGICAL pixels; the camera's canvas_transform
	# maps world -> the SubViewport's (physical) pixel space, so scale up first
	# (UI-2 Part 2 — the SubViewport renders at physical resolution).
	return map_viewport.canvas_transform.affine_inverse() * (local_pos * _viewport_pixel_scale())


func _get_map_mouse_position() -> Vector2:
	return _screen_to_map_position(mouse_position)


func _set_hovered_region(region_name: String):
	if hovered_region == region_name:
		return
	hovered_region = region_name
	# UX pass July 16: a wired province is clickable — say so with the cursor.
	mouse_default_cursor_shape = (
		Control.CURSOR_POINTING_HAND
		if hovered_region != "" and _is_region_wired(hovered_region)
		else Control.CURSOR_ARROW
	)
	_refresh_highlight_texture()
	region_hovered.emit(hovered_region)


func _lookup_region_from_color_map(map_position: Vector2) -> String:
	if province_lookup_image == null:
		return ""

	var local_position = map_position - map_origin
	var pixel_x = int(floor(local_position.x))
	var pixel_y = int(floor(local_position.y))
	if pixel_x < 0 or pixel_y < 0:
		return ""
	if pixel_x >= province_lookup_image.get_width() or pixel_y >= province_lookup_image.get_height():
		return ""

	var pixel = province_lookup_image.get_pixel(pixel_x, pixel_y)
	var region_name = province_color_lookup.get(_color_to_key(pixel), "")
	if region_name == "":
		return ""
	if province_shapes.has(region_name) and not bool(province_shapes[region_name].get("interactive", true)):
		return ""
	return region_name


func _refresh_hover_state():
	hovered_marshal = {}
	hovered_fogged_force = {}
	hovered_fleet = {}
	hovered_sea_link = {}
	hovered_turn_mark = {}
	hovered_sea_mark = {}   # row FUN, FUN-5
	_label_region_hit = ""
	# Row FUN, FUN-4: a mark of the turn is drawn over everything on the map,
	# so the eye's pick is the mark — never while an order is being given
	# (the click is the order's then) or a piece is pressed.
	var mark_hit := -1
	if not order_engaged() and _drag_pending.is_empty():
		mark_hit = _turn_mark_index_under(mouse_position)
	if order_layer != null and order_layer.has_method("set_turn_mark_hover"):
		order_layer.set_turn_mark_hover(mark_hit)
	if mark_hit >= 0:
		# FUN5-66 (the review of December 12): the turn's mark is the pick, so a
		# strait's mark lit a moment ago lets go (it stayed lit under it).
		if order_layer != null and order_layer.has_method("set_sea_mark_hover"):
			order_layer.set_sea_mark_hover("")
		hovered_turn_mark = _turn_marks[mark_hit]
		_set_hovered_region("")
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		return
	# Row FUN, FUN-5: a strait's mark (and in the sea mode a sea's plate) is
	# drawn over the map like the turn's marks — the eye's pick, never while an
	# order is being given (a strait is then a road like any other).
	var sea_hit := ""
	if not order_engaged() and _drag_pending.is_empty():
		sea_hit = _sea_mark_under(mouse_position)
	# FUN5-66: a mark whose row the payload no longer holds is no pick — it
	# lit while the province under it took the hover.
	if sea_hit != "":
		hovered_sea_mark = _sea_mark_row(sea_hit)
		if hovered_sea_mark.is_empty():
			sea_hit = ""
	if order_layer != null and order_layer.has_method("set_sea_mark_hover"):
		order_layer.set_sea_mark_hover(sea_hit)
	if sea_hit != "":
		_set_hovered_region("")
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		return

	var map_mouse = _get_map_mouse_position()
	var positions = _get_active_region_positions()

	# CC-1: the piece the eye sees wins. Pieces are y-sorted (the lower one is
	# drawn in front) and the boxes of two ranks overlap, so the FIRST box
	# hit used to name the man standing behind the one under the cursor —
	# the tooltip, and now the click, named the wrong marshal. Row FUN, FUN-1:
	# where boxes overlap a piece of OURS wins (`_piece_at`), and the province
	# he stands in rides `_label_region_hit` — what the box names, the click does.
	_hovered_stack = []
	var front := _piece_at(map_mouse, false)
	if front.size() > 0:
		hovered_marshal = front["marshal"]
		_label_region_hit = str(front.get("stands_in", ""))
		_set_hovered_region("")
		_sync_hover_ring()
		return

	# S14G-19: then the label the eye sees - a stack label ("Ney +4") or a
	# name is the man it names (a click on it selects him, it does not open
	# the province under the text).
	var named_box = _label_hit_box("marshal", map_mouse, label_hitboxes)
	if named_box != null:
		hovered_marshal = named_box["marshal"]
		# Row PW: a stack's label carries its whole group — a click on it asks
		# WHICH of them (`stack_clicked`), where it only ever picked the lead.
		var stack = named_box.get("stack", [])
		# ...and a plate the whole-sheet view GATHERED ("Napoleon · 2 more":
		# the label layer's `gathered_keys`) stands for every plate it took.
		var plate = named_box.get("node", null)
		if plate != null and is_instance_valid(plate) and (plate as Node).has_meta("gathered_keys"):
			stack = (plate as Node).get_meta("gathered_keys")
		_hovered_stack = stack if stack is Array else []
		_label_region_hit = str(named_box.get("stands_in", ""))   # row FUN, FUN-1: his province, not the plate's
		_set_hovered_region("")
		_sync_hover_ring()
		return

	# Row PW (the first playtest: "its hard to click genral pieces"): a piece's
	# own box is 38 world px wide — about 20 px on the screen at the whole-map
	# zoom, and half of it overlaps its neighbour in a stack. A miss within
	# PIECE_GRAB_PX of a piece's body (screen px, whatever the zoom) is that
	# piece: the NEAREST one wins, so a stack's members stay separable.
	# The review (PW-R19): the near-grab is for SELECTING — with a corps
	# already selected (or a piece being dragged) a click is an order, and a
	# province clicked beside another piece meant the province: the grab made
	# it a re-selection, or an attack card on the enemy standing near. It also
	# ran ahead of the exact hits below (a fog chip, a fleet, a garrison chip
	# within its radius lost their own click). So: exact hits first, the grab
	# last. Row FUN, FUN-1: before the grab, every piece's box read at least
	# MIN_PIECE_TARGET_PX square; and with an order engaged the grab takes only
	# OUR pieces, at ORDER_GRAB_PX — a mis-grab re-selects for free, where a
	# mis-click sends a march that costs actions (PW-R19's province beside an
	# ENEMY or a court's piece stays the order's target).
	_sync_hover_ring()

	for hitbox in fogged_force_hitboxes:
		if hitbox["rect"].has_point(map_mouse):
			hovered_fogged_force = hitbox["force"]
			_label_region_hit = str(hitbox.get("stands_in", ""))   # row FUN, FUN-1
			_set_hovered_region("")
			return
	var named_force_box = _label_hit_box("force", map_mouse, label_hitboxes)   # S14G-19: a fogged force's name
	if named_force_box != null:
		hovered_fogged_force = named_force_box["force"]
		_label_region_hit = str(named_force_box.get("stands_in", ""))   # row FUN, FUN-1
		_set_hovered_region("")
		return

	# NUI: a fleet piece is hoverable and clickable like a corps. CC-3: not
	# while a corps is selected or a piece is dragged — the province beneath
	# it is the order's target then.
	var ordering := order_engaged() or not _drag_pending.is_empty()   # CC-5: a group too
	for hitbox in ([] if ordering else fleet_hitboxes):
		if hitbox["rect"].has_point(map_mouse):
			hovered_fleet = hitbox["fleet"]
			_set_hovered_region("")
			mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
			return
	# S14G-19: the sail count is the fleet's (same ordering rule as the ship).
	var named_fleet = null if ordering else _label_hit("fleet", map_mouse, sail_hitboxes)
	if named_fleet != null:
		hovered_fleet = named_fleet
		_set_hovered_region("")
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		return
	# S14G-19: a garrison chip is its own province's (the colour map under a
	# chip that floats below the anchor can be the neighbour's).
	var chip_region = _label_hit("region", map_mouse, label_hitboxes)
	if chip_region != null:
		_label_region_hit = str(chip_region)
		_set_hovered_region(_label_region_hit)
		return

	# Row FUN, FUN-1: every piece's box at least MIN_PIECE_TARGET_PX square
	# (only ours while an order is engaged).
	var near := _piece_at(map_mouse, true, ordering)
	if near.size() > 0:
		hovered_marshal = near["marshal"]
		_label_region_hit = str(near.get("stands_in", ""))
		_set_hovered_region("")
		_sync_hover_ring()
		return
	var grabbed := pick_piece_near(marshal_hitboxes, map_mouse,
		_order_grab_world() if ordering else _piece_grab_world(),
		_is_own_piece if ordering else Callable(), true)
	if grabbed.size() > 0:
		hovered_marshal = grabbed["marshal"]
		_label_region_hit = str(grabbed.get("stands_in", ""))   # row FUN, FUN-1
		_set_hovered_region("")
		_sync_hover_ring()
		return

	var color_map_region = _lookup_region_from_color_map(map_mouse)
	if color_map_region != "":
		_set_hovered_region(color_map_region)
		return

	# NUI: over open water, a drawn sea crossing answers the hover with the
	# Admiralty's own verdict sentence. Land always wins the hover (above),
	# so a province click is never stolen by a crossing that ends on it.
	var sea_link: Dictionary = {} if ordering else _nearest_sea_link(map_mouse)
	if not sea_link.is_empty():
		hovered_sea_link = sea_link
		_set_hovered_region("")
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		return

	for region_name in positions:
		if province_shapes.has(region_name) and not bool(province_shapes[region_name].get("interactive", true)):
			continue
		if map_mouse.distance_to(positions[region_name]) <= REGION_RADIUS:
			_set_hovered_region(region_name)
			return

	# NUI: nothing under the cursor — the hand a fleet or a crossing set
	# must not outlive it (`_set_hovered_region` returns early when the
	# region is unchanged, so it would).
	mouse_default_cursor_shape = Control.CURSOR_ARROW
	_set_hovered_region("")


func _unhandled_input(event):
	event = Keys.canonical(event)   # Session UI-5 (D12): the player's own bindings
	var focused = get_viewport().gui_get_focus_owner()
	var text_focused = focused is LineEdit or focused is TextEdit
	if text_focused or not panning_enabled:
		return

	if event is InputEventKey and event.pressed and not event.echo:
		# UXR-1b: Ctrl+= / Ctrl+− / Ctrl+0 are the INTERFACE scale's keys
		# (main.gd), never a map zoom — the map answers the bare keys only.
		if event.ctrl_pressed:
			return
		var screen_center = global_position + size / 2.0
		# FA-S13-1(a) (slice 17): `keycode`, not `physical_keycode` — the
		# layout-mapped value a player expects from the LABELLED key, and the
		# field main.gd's Alt route (`_alt_game_key`) reads, so the bare key
		# and its Alt form answer the same key on a non-US layout.
		match event.keycode:
			KEY_EQUAL, KEY_KP_ADD:
				_zoom_at_point(screen_center, 1.0 + ZOOM_SPEED)
			KEY_MINUS, KEY_KP_SUBTRACT:
				_zoom_at_point(screen_center, 1.0 - ZOOM_SPEED)
			KEY_HOME:
				_center_view_on_map()
			KEY_M:
				# FA-S13-1(b): the renderer has no terminal; the mode goes out
				# on a signal main.gd prints, so the bare key and the Alt route
				# say the same thing.
				map_mode_changed.emit(cycle_map_fill_mode())
func _zoom_at_point(point: Vector2, zoom_factor: float):
	var new_zoom = clamp(_zoom_level * zoom_factor, min_zoom, max_zoom)
	if is_equal_approx(new_zoom, _zoom_level):
		return
	_player_moved_view()   # Session UI-3: the boot view stops following the room

	var map_point_before = _screen_to_map_position(point)
	var local_point = point - global_position
	# UXR-D4: the centre of the map's room (the viewport's with no dock).
	var viewport_center = _view_centre()
	# The logical cursor offset is scaled into the camera's physical viewport-px
	# space before dividing by the (world -> physical px) zoom (UI-2 Part 2).
	var target_position = map_point_before - (local_point - viewport_center) * _viewport_pixel_scale() / new_zoom
	target_position = _clamp_camera_position(target_position)

	if zoom_tween:
		zoom_tween.kill()

	zoom_tween = create_tween()
	zoom_tween.set_parallel(true)
	zoom_tween.tween_method(Callable(self, "_set_camera_zoom_level"), _zoom_level, new_zoom, ZOOM_DURATION).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	zoom_tween.tween_method(Callable(self, "_set_camera_position"), map_camera.position, target_position, ZOOM_DURATION).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	zoom_tween.finished.connect(func():
		_set_camera_zoom_level(new_zoom)
		_set_camera_position(target_position)
	)


func _draw_tooltip_lines(lines: Array, width: float, panel_color: Color, border_color: Color):
	if tooltip_layer != null:
		# Row PW: the order's tag (the ghost road's badge) is never covered —
		# both layers fill the map's rect, so the tag's box is in this space.
		var tag := Rect2()
		if _order_ghost_set and order_layer != null and order_layer.has_method("ghost_badge_rect"):
			tag = order_layer.ghost_badge_rect()
		tooltip_layer.show_tooltip(lines, width, panel_color, border_color, mouse_position, tag)


func _push_tooltip_line(lines: Array, text: String, color: Color, size: int = 11):
	# Session UI-5: every tooltip line's colour through the colour-vision sink
	# (a red or a green re-toned under "Red-green safe"; the identity otherwise).
	lines.append({
		"text": text,
		"color": Utils.cv(color),
		"size": size,
	})


func _push_tooltip_spacer(lines: Array, height: float = 8.0):
	lines.append({
		"spacer": true,
		"height": height,
	})


func _draw_marshal_tooltip():
	var marshal = hovered_marshal
	var lines: Array = []

	_push_tooltip_line(lines, str(marshal.get("name", "Unknown")), Color.WHITE, 14)
	_push_tooltip_line(lines, Utils.display_nation_name(str(marshal.get("nation", "Neutral"))), Utils.MAP_TEXT_GREY)
	_push_tooltip_spacer(lines, 8.0)

	_push_tooltip_line(lines, "Troops: " + _format_number(marshal.get("strength", 0)), Color.WHITE)
	_push_tooltip_line(lines, "Morale: %s%%" % int(marshal.get("morale", 0)), Color.WHITE)
	_push_tooltip_line(lines, "Movement: Range %s" % int(marshal.get("movement_range", 1)), Color.WHITE)

	var skills = marshal.get("skills", {})
	if skills.size() > 0:
		_push_tooltip_spacer(lines, 8.0)
		_push_tooltip_line(
			lines,
			"Skills: Shock %s | Def %s | Tac %s" % [
				int(skills.get("shock", 0)),
				int(skills.get("defense", 0)),
				int(skills.get("tactical", 0)),
			],
			Color(0.6, 0.8, 0.6)
		)

	var nature = str(marshal.get("nature", ""))
	var personality = str(marshal.get("personality", ""))
	if nature != "" or personality != "":
		_push_tooltip_spacer(lines, 8.0)
	if nature != "":
		_push_tooltip_line(lines, "Nature: " + nature, Color(0.85, 0.85, 0.5))
	if personality != "":
		var trust = int(marshal.get("trust", 0))
		var trust_color = Color(0.5, 0.85, 0.5)
		if trust < 40:
			trust_color = Color(0.85, 0.5, 0.5)
		elif trust < 60:
			trust_color = Color(0.85, 0.75, 0.5)
		trust_color = Utils.cv(trust_color)
		_push_tooltip_line(
			lines,
			"Trust: %s (%s)" % [trust, str(marshal.get("trust_label", ""))],
			trust_color
		)

		var vindication = int(marshal.get("vindication", 0))
		var vindication_text = "Track record: Neutral"
		if vindication >= 3:
			vindication_text = "Track record: Often right +%s" % vindication
		elif vindication >= 1:
			vindication_text = "Track record: Good +%s" % vindication
		elif vindication <= -3:
			vindication_text = "Track record: Often wrong %s" % vindication
		elif vindication <= -1:
			vindication_text = "Track record: Mixed %s" % vindication
		if marshal.get("has_pending_vindication", false):
			vindication_text += " [Pending]"
		_push_tooltip_line(lines, vindication_text, Color(0.7, 0.7, 0.9))

	var tactical_state = marshal.get("tactical_state", {})
	if tactical_state.size() > 0:
		_push_tooltip_spacer(lines, 8.0)
		var stance = str(tactical_state.get("stance", "neutral"))
		var stance_text = "Stance: NEUTRAL"
		var stance_color = Utils.MAP_TEXT_GREY
		if stance == "aggressive":
			stance_text = "Stance: AGGRESSIVE (+15% atk, -10% def)"
			stance_color = Color(0.9, 0.4, 0.3)
		elif stance == "defensive":
			stance_text = "Stance: DEFENSIVE (-10% atk, +15% def)"
			stance_color = Color(0.4, 0.6, 0.9)
		_push_tooltip_line(lines, stance_text, stance_color)

		if tactical_state.get("square_formation", false):
			_push_tooltip_line(lines, "SQUARE (+5% def, cav -40%, arty +50%)", Color(0.9, 0.8, 0.3))

		var cavalry = tactical_state.get("cavalry", false)
		var artillery = tactical_state.get("artillery", false)
		if cavalry:
			_push_tooltip_line(lines, "CAVALRY: Can attack 2 tiles away", Color(0.9, 0.6, 0.3))
		elif artillery:
			_push_tooltip_line(lines, "ARTILLERY: Cannot attack after moving", Color(0.8, 0.6, 0.4))
		else:
			_push_tooltip_line(lines, "INFANTRY", Color(0.5, 0.7, 0.9))

		if tactical_state.get("drilling", false) or tactical_state.get("drilling_locked", false):
			var drill_text = "DRILLING - Will lock next turn"
			var drill_color = Color(0.9, 0.7, 0.3)
			if tactical_state.get("drilling_locked", false):
				drill_text = "DRILLING (Locked) - Ready turn %s" % int(tactical_state.get("drill_complete_turn", -1))
				drill_color = Color(0.9, 0.5, 0.3)
			elif tactical_state.get("drill_completes_this_turn", false):
				# MC-1 Drillmaster of Boulogne: completes tonight, never locks
				drill_text = "DRILLING - Completes this turn (remains at your orders)"
			_push_tooltip_line(lines, drill_text, drill_color)

		var shock_bonus = float(tactical_state.get("shock_bonus", 0))
		if shock_bonus > 0:
			_push_tooltip_line(lines, "SHOCK READY: +%s%% attack bonus" % int(shock_bonus * 10), Color(0.3, 0.9, 0.3))

		# MC-1c Iron Resolve: coiled stacks — render the backend's derived
		# numbers (Q3 pattern: shown = applied, no hardcoded table here)
		var iron_stacks = int(tactical_state.get("iron_resolve_stacks", 0))
		if iron_stacks > 0:
			var iron_pct = int(tactical_state.get("iron_resolve_bonus_pct", 0))
			var iron_max = int(tactical_state.get("iron_resolve_max_stacks", 3))
			_push_tooltip_line(
				lines,
				"IRON RESOLVE: %s/%s stacks (+%s%% next attack)" % [iron_stacks, iron_max, iron_pct],
				Color(0.9, 0.8, 0.3)
			)

		if tactical_state.get("fortified", false):
			var fort_text = "FORTIFIED: +%s%%" % int(tactical_state.get("defense_bonus", 0))
			var fort_color = Color(0.5, 0.7, 0.9)
			var fortify_state = tactical_state.get("fortify_state", null)
			if fortify_state is Dictionary:
				match str(fortify_state.get("direction", "none")):
					"growing":
						fort_text += " [building]"
						fort_color = Color(0.3, 0.8, 0.3)
					"decaying":
						fort_text += " [decaying]"
						fort_color = Color(0.9, 0.6, 0.3)
					"stable":
						fort_text += " [max]"
					"at_floor":
						var floor = int(fortify_state.get("floor", 0))
						if floor > 0:
							fort_text += " [floor %s%%]" % floor
						else:
							fort_text += " [collapsed]"
						fort_color = Color(0.7, 0.7, 0.5)
					"cavalry_limit":
						fort_text += " [cavalry limit]"
						fort_color = Color(0.9, 0.5, 0.3)
			_push_tooltip_line(lines, fort_text, fort_color)

		if tactical_state.get("retreating", false):
			var recovery = int(tactical_state.get("retreat_recovery", 0))
			# MC gate Q3: the penalty is command-aware — render the backend's
			# derived value, never a hardcoded table (fallback for old payloads)
			var penalty = str(tactical_state.get("retreat_penalty", ""))
			if penalty == "":
				var retreat_penalties = {0: "-45%", 1: "-30%", 2: "-15%", 3: "0%"}
				penalty = str(retreat_penalties.get(recovery, "?"))
			_push_tooltip_line(
				lines,
				"RETREATING: %s effectiveness (stage %s/3)" % [penalty, recovery],
				Color(0.9, 0.5, 0.5)
			)

		if tactical_state.get("broken", false):
			# MC gate Q3: recovery speed is command-aware — use the backend's
			# derived turns_left (fallback for old payloads)
			var turns_left = int(tactical_state.get("broken_turns_left",
				max(0, 4 - int(tactical_state.get("broken_recovery", 0)))))
			_push_tooltip_line(lines, "BROKEN: Recruit only (%s turns to recover)" % turns_left, Color(0.8, 0.2, 0.2))

		var turns_defensive = int(tactical_state.get("turns_in_defensive_stance", 0))
		if turns_defensive > 0:
			var restless = "RESTLESS: %s/3 turns defensive" % turns_defensive
			if turns_defensive >= 3:
				restless += " (objecting)"
			_push_tooltip_line(lines, restless, Color(0.9, 0.7, 0.4))

		if tactical_state.get("counter_punch_available", false):
			_push_tooltip_line(lines, "COUNTER-PUNCH READY: Free attack after defense", Color(0.4, 0.9, 0.6))

		var in_hold = tactical_state.get("holding_position", false)
		var in_strategic = tactical_state.get("in_strategic_mode", false)
		var strategic_type = str(tactical_state.get("strategic_command_type", ""))
		var strategic_target = str(tactical_state.get("strategic_target", ""))
		if in_hold or (in_strategic and strategic_type == "HOLD"):
			var hold_text = "HOLDING POSITION"
			if in_hold:
				hold_text += " (Immovable): +15% defense"
			if strategic_target != "":
				hold_text += " at " + strategic_target
			elif str(tactical_state.get("hold_region", "")) != "":
				hold_text += " at " + str(tactical_state.get("hold_region", ""))
			_push_tooltip_line(lines, hold_text, Color(0.6, 0.6, 0.9))

		if in_strategic and strategic_type != "":
			var order_text = strategic_type
			if strategic_target != "":
				order_text += " -> " + strategic_target
			_push_tooltip_line(lines, order_text, Color(0.85, 0.75, 0.55))

		if artillery:
			var remaining = max(0, 2 - int(tactical_state.get("bombardments_this_turn", 0)))
			var ammo_color = Color(0.4, 0.8, 0.4)
			if remaining == 0:
				ammo_color = Color(0.8, 0.3, 0.3)
			elif remaining == 1:
				ammo_color = Color(0.9, 0.7, 0.3)
			_push_tooltip_line(lines, "Bombardments: %s/2 remaining" % remaining, ammo_color)

	var relationships = marshal.get("relationships", {})
	if relationships.size() > 0:
		_push_tooltip_spacer(lines, 8.0)
		_push_tooltip_line(lines, "Relationships:", Color(0.8, 0.8, 0.8))
		for rel_name in relationships:
			var rel_data = relationships[rel_name]
			var rel_value = int(rel_data.get("value", 0))
			var rel_label = str(rel_data.get("label", "Professional"))
			var rel_color = Color(0.8, 0.8, 0.8)
			match rel_value:
				-2:
					rel_color = Color(0.9, 0.3, 0.3)
				-1:
					rel_color = Color(0.9, 0.6, 0.3)
				1:
					rel_color = Color(0.4, 0.9, 0.4)
				2:
					rel_color = Color(1.0, 0.84, 0.0)
			_push_tooltip_line(lines, "  %s: %s (%s)" % [rel_name, rel_label, rel_value], rel_color)

	_draw_tooltip_lines(lines, 260.0, Color(0.1, 0.1, 0.15, 0.95), Color.WHITE)


func _draw_fogged_force_tooltip():
	var force = hovered_fogged_force
	var lines: Array = []
	var fog_level = str(force.get("fog_level", "partial"))
	var intel_text = "Intel: Recent reports"
	var intel_color = Color(0.6, 0.75, 0.6)
	if fog_level == "stale":
		intel_text = "Intel: Stale (outdated)"
		intel_color = Color(0.8, 0.6, 0.4)

	_push_tooltip_line(lines, str(force.get("name", "Unknown")), Color(0.85, 0.85, 0.9), 14)
	# Display name in the text; the raw key stays in the color lookup.
	_push_tooltip_line(lines, Utils.display_nation_name(str(force.get("nation", "Unknown"))), _get_colors().get(str(force.get("nation", "Unknown")), Utils.MAP_TEXT_GREY).lightened(0.2))
	_push_tooltip_spacer(lines, 8.0)
	_push_tooltip_line(lines, "Estimated: " + str(force.get("strength_band", "unknown forces")), Color(0.8, 0.75, 0.5))
	_push_tooltip_line(lines, intel_text, intel_color)

	_draw_tooltip_lines(lines, 220.0, Color(0.12, 0.1, 0.18, 0.95), Color(Utils.MAP_TOOLTIP_BORDER, 0.8))


func _draw_unwired_region_tooltip():
	# §4.4: named but unimplemented province. Panel uses the dedicated warm
	# sepia palette (UNWIRED_TOOLTIP_*) so authors can never mistake an unwired
	# province for a fogged one — the fogged tooltip uses a cold blue-grey
	# panel. The suffix line also sits in its own warmer accent color so the
	# "(not yet in play)" state reads at a glance without relying on panel
	# deltas alone.
	var lines: Array = []
	_push_tooltip_line(lines, hovered_region, UNWIRED_TOOLTIP_TITLE_COLOR, 14)
	_push_tooltip_line(lines, UNWIRED_TOOLTIP_SUFFIX, UNWIRED_TOOLTIP_SUFFIX_COLOR)
	_draw_tooltip_lines(lines, 220.0, UNWIRED_TOOLTIP_PANEL, UNWIRED_TOOLTIP_BORDER)


func _draw_region_tooltip():
	var data: Dictionary = region_full_data[hovered_region]
	var visibility = str(region_visibility.get(hovered_region, "full"))
	var controller = data.get("controller", "Neutral")
	if controller == null:
		controller = "Neutral"
	var region_type = str(data.get("region_type", "town"))
	var terrain = str(data.get("terrain", "plains"))
	var lines: Array = []

	_push_tooltip_line(lines, hovered_region, Color.WHITE if visibility == "full" else Utils.MAP_STALE_TEXT, 14)
	# Display name in the text; the raw key stays in the color lookup.
	_push_tooltip_line(lines, Utils.display_nation_name(str(controller)), _get_colors().get(str(controller), Utils.MAP_TEXT_GREY))
	_push_tooltip_spacer(lines, 8.0)

	if visibility == "unknown" or visibility == "last_known":
		_push_tooltip_line(lines, terrain.replace("_", " ").capitalize(), Utils.MAP_FOG_TEXT)
		_push_tooltip_line(lines, "No intelligence" if visibility == "unknown" else "Last known (outdated)", Color(0.6, 0.4, 0.4))
		_draw_tooltip_lines(lines, 240.0, Color(0.08, 0.08, 0.12, 0.95), Utils.MAP_TOOLTIP_FOG_BORDER)
		return

	_push_tooltip_line(lines, "%s | %s" % [region_type.replace("_", " ").capitalize(), terrain.replace("_", " ").capitalize()], Utils.MAP_TEXT_GREY)
	# SF7-X22: the hedge is for someone else's ground — Normandy, French and
	# empty of corps, read "Intel: Partial (reports only)" above four exact
	# figures (WO-V-D2 fixed the region panel; this is its tooltip twin).
	var hedge_ground := not (OUR_SOIL_CARRIES_NO_HEDGE and str(controller) == _PLAYER_NATION)
	if visibility == "partial" and hedge_ground:
		_push_tooltip_line(lines, "Intel: Partial (reports only)", Color(0.6, 0.75, 0.6))
	elif visibility == "stale" and hedge_ground:
		_push_tooltip_line(lines, "Intel: Stale (outdated)", Color(0.8, 0.6, 0.4))

	# PC15-16: -1 is the fog sentinel on income/stability too (same CA9-F5
	# idiom as Supply below) — a PARTIAL province rendered a fabricated
	# "Income: 0" and "Stability: 0% (Unknown)" as fact.
	var income_value = int(data.get("income_value", 0))
	var effective_income = int(data.get("effective_income", 0))
	if effective_income < 0:
		_push_tooltip_line(lines, "Income: Unknown", Utils.MAP_UNKNOWN_TEXT)
	else:
		var income_text = "Income: %s" % effective_income
		if effective_income != income_value:
			income_text += " (base %s)" % income_value
		_push_tooltip_line(lines, income_text, Color(0.9, 0.85, 0.4))

	var stability = int(data.get("stability", 100))
	var stability_label = str(data.get("stability_label", "Stable"))
	if stability < 0:
		_push_tooltip_line(lines, "Stability: Unknown", Utils.MAP_UNKNOWN_TEXT)
	else:
		var stability_color = Color(0.5, 0.85, 0.5)
		if stability <= 25:
			stability_color = Color(0.85, 0.3, 0.3)
		elif stability <= 50:
			stability_color = Color(0.85, 0.5, 0.3)
		elif stability <= 75:
			stability_color = Color(0.85, 0.75, 0.4)
		stability_color = Utils.cv(stability_color)
		_push_tooltip_line(lines, "Stability: %s%% (%s)" % [stability, stability_label], stability_color)
	# Row FUN, FUN-2 (the real-client press, November 27, 2026): an unheld
	# Hostile conquest's count, the province window's twin — the backend sends
	# `rises_in` only for a province of ours that counts down to rising.
	var rises_in := int(data.get("rises_in", 0))
	if rises_in > 0:
		var rises_to := str(data.get("rises_to", ""))
		var rises_when := "next turn" if rises_in == 1 else "in %d turns" % rises_in
		_push_tooltip_line(lines, "No troops here: it rises %s%s" % [rises_when,
			(", back to " + rises_to) if rises_to != "" else ""], Color(0.85, 0.3, 0.3))

	# CA9-F5: -1 is the fog sentinel (see region_panel.gd).
	var supply_cap := int(data.get("supply_capacity", 0))
	var supply_text := "Unknown" if supply_cap < 0 else _format_number(supply_cap)
	_push_tooltip_line(lines, "Supply: " + supply_text, Color(0.6, 0.8, 0.7))

	var garrison_info = region_garrisons.get(hovered_region, null)
	if garrison_info != null:
		var g_text = "Garrison: "
		var g_strength = int(garrison_info.get("strength", 0))
		if g_strength == -1:
			g_text += "Present (unknown strength)"
		else:
			g_text += _format_number(g_strength)
		if garrison_info.get("detachment", false):
			g_text += " [Detachment]"
		_push_tooltip_line(lines, g_text, Color(0.8, 0.6, 0.4))

	# S14E-D10: the Admiralty's count on a Descent camp province — the backend
	# stamps `camp_note` only while the camp counts (the wash lights with it).
	var camp_note := str(data.get("camp_note", ""))
	if camp_note != "":
		_push_tooltip_line(lines, camp_note, Utils.MAP_CAMP_TEXT)

	var war_damage = int(data.get("war_damage", 0))
	if war_damage > 0:
		_push_tooltip_line(lines, "War Damage: %s%%" % war_damage, Color(0.85, 0.4, 0.4))
	# SR-7d DC-3a (DOCTRINES_SPEC RV-13): the poor / stripped mark, fog applied
	# by the backend (a fogged province's war damage arrives as -1 and draws
	# no War Damage line above).
	var dmark = data.get("doctrine_supply")
	if dmark is Dictionary and str(dmark.get("line", "")) != "":
		_push_tooltip_line(lines, str(dmark.get("line", "")), Color(0.9, 0.75, 0.4))

	var watchtower_status = str(data.get("watchtower", "none"))
	if watchtower_status != "none":
		var watchtower_text = "Watchtower: "
		var watchtower_color = Color(0.6, 0.8, 0.9)
		if watchtower_status == "active":
			watchtower_text += "ACTIVE [observes adjacent]"
			watchtower_color = Color(0.5, 0.85, 0.5)
		elif watchtower_status == "under_construction":
			watchtower_text += "Under Construction (%s turns)" % int(data.get("watchtower_turns_remaining", 0))
			watchtower_color = Color(0.85, 0.75, 0.4)
		elif watchtower_status == "damaged":
			watchtower_text += "DAMAGED"
			watchtower_color = Color(0.85, 0.5, 0.3)
		_push_tooltip_line(lines, watchtower_text, watchtower_color)

	var buildings = data.get("buildings", [])
	var construction = data.get("building_under_construction", null)
	var max_slots = int(data.get("max_building_slots", 0))
	if max_slots > 0:
		_push_tooltip_spacer(lines, 8.0)
		var used_slots = buildings.size()
		if construction != null:
			used_slots += 1
		_push_tooltip_line(lines, "Buildings (%s/%s):" % [used_slots, max_slots], Color(0.7, 0.8, 0.9))
		for building in buildings:
			var building_text = "  " + str(building.get("type", "unknown")).replace("_", " ").capitalize()
			var building_color = Color(0.6, 0.8, 0.6)
			if building.get("damaged", false):
				building_text += " [DAMAGED]"
				building_color = Color(0.85, 0.5, 0.3)
			_push_tooltip_line(lines, building_text, building_color)
		if construction != null:
			_push_tooltip_line(
				lines,
				"  %s (%s turns)" % [
					str(construction.get("type", "unknown")).replace("_", " ").capitalize(),
					int(construction.get("turns_remaining", 0)),
				],
				Color(0.85, 0.75, 0.4)
			)

	var friendly_marshals: Array = []
	for marshal in data.get("marshals", []):
		if marshal.get("relationships", {}).size() > 0:
			friendly_marshals.append(marshal)

	if friendly_marshals.size() >= 2:
		_push_tooltip_spacer(lines, 8.0)
		_push_tooltip_line(lines, "COORDINATION READINESS:", Color(0.85, 0.75, 0.55))

		var has_infantry = false
		var has_cavalry = false
		var has_artillery = false
		for marshal in friendly_marshals:
			var tactical_state = marshal.get("tactical_state", {})
			if tactical_state.get("cavalry", false):
				has_cavalry = true
			elif tactical_state.get("artillery", false):
				has_artillery = true
			else:
				has_infantry = true

		var unit_types: Array = []
		if has_infantry:
			unit_types.append("Inf")
		if has_cavalry:
			unit_types.append("Cav")
		if has_artillery:
			unit_types.append("Art")
		var unit_count = unit_types.size()
		var combined_arms_color = Utils.MAP_TEXT_GREY
		if unit_count >= 2:
			combined_arms_color = Color(0.5, 0.85, 0.5)
		_push_tooltip_line(
			lines,
			"  Combined Arms: %s/3 (%s)" % [unit_count, ", ".join(PackedStringArray(unit_types))],
			combined_arms_color
		)

		for i in range(friendly_marshals.size()):
			for j in range(i + 1, friendly_marshals.size()):
				var marshal_a = friendly_marshals[i]
				var marshal_b = friendly_marshals[j]
				var name_a = str(marshal_a.get("name", ""))
				var name_b = str(marshal_b.get("name", ""))
				var rel_to_b = marshal_a.get("relationships", {}).get(name_b, {})
				var rel_label = str(rel_to_b.get("label", "Professional"))
				var rel_value = int(rel_to_b.get("value", 0))
				var rel_color = Color(0.8, 0.8, 0.8)
				match rel_value:
					-2:
						rel_color = Color(0.9, 0.3, 0.3)
					-1:
						rel_color = Color(0.9, 0.6, 0.3)
					1:
						rel_color = Color(0.4, 0.9, 0.4)
					2:
						rel_color = Color(1.0, 0.84, 0.0)

				var co_turns = int(marshal_a.get("co_location_turns", {}).get(name_b, 0))
				var pair_text = "  %s<>%s: %s" % [name_a, name_b, rel_label]
				if co_turns >= 2:
					pair_text += " [Dedicated]"
				else:
					pair_text += " (%s turns)" % co_turns
				_push_tooltip_line(lines, pair_text, rel_color)

	var panel_color = Color(0.1, 0.1, 0.15, 0.95)
	var border_color = Color.WHITE
	if visibility == "stale":
		panel_color = Color(0.1, 0.09, 0.14, 0.95)
		border_color = Utils.MAP_STALE_TEXT
	elif visibility == "partial":
		border_color = Color(0.85, 0.85, 0.9)

	_draw_tooltip_lines(lines, 300.0 if friendly_marshals.size() >= 2 else 270.0, panel_color, border_color)


func _format_number(num) -> String:
	var num_str = str(int(num))
	var result = ""
	var count = 0

	for i in range(num_str.length() - 1, -1, -1):
		if count == 3:
			result = "," + result
			count = 0
		result = num_str[i] + result
		count += 1

	return result


func update_region(region_name: String, controller: String, marshal_data = null):
	if not _get_active_region_positions().has(region_name):
		return
	if province_shapes.has(region_name) and not bool(province_shapes[region_name].get("wired", true)):
		return

	region_controllers[region_name] = controller
	if marshal_data == null:
		region_marshals.erase(region_name)
	elif marshal_data is Array:
		if marshal_data.is_empty():
			region_marshals.erase(region_name)
		else:
			region_marshals[region_name] = marshal_data
	elif marshal_data is Dictionary:
		region_marshals[region_name] = [marshal_data]
	elif marshal_data is String and marshal_data != "":
		region_marshals[region_name] = [{"name": marshal_data}]
	else:
		region_marshals.erase(region_name)

	_refresh_region_visual(region_name)
	_refresh_owner_fill_palette()
	_refresh_map_labels()
	_rebuild_dynamic_nodes()
	_update_war_table_pieces()
	_update_fleet_pieces()
	queue_redraw()


func update_levy(data: Dictionary) -> void:
	"""Store the nation-level establishment status (econ spec review §6)."""
	levy_status = data if data != null else {}


func update_action_pools(data: Dictionary) -> void:
	"""CRT-9: store the turn's action pools (`game_state.action_pools`)."""
	action_pools = data if data != null else {}


func update_all_regions(map_data: Dictionary):
	if not _play_applying:
		_play_final = {}   # row PW part 2: a board from anywhere else ends a played one
	var wired_data := {}
	for region_name in map_data:
		if province_shapes.has(region_name) and not bool(province_shapes[region_name].get("wired", true)):
			region_controllers.erase(region_name)
			region_visibility.erase(region_name)
			region_marshals.erase(region_name)
			region_fogged_forces.erase(region_name)
			region_garrisons.erase(region_name)
			continue
		wired_data[region_name] = map_data[region_name]

	region_full_data = wired_data

	for region_name in wired_data:
		var data: Dictionary = wired_data[region_name]
		var controller = data.get("controller", "Neutral")
		if controller == null:
			controller = "Neutral"
		region_controllers[region_name] = controller

		var visibility = data.get("visibility_status", "full")
		if visibility == null:
			visibility = "full"
		region_visibility[region_name] = visibility

		var marshals = data.get("marshals", [])
		if marshals.is_empty():
			region_marshals.erase(region_name)
		else:
			region_marshals[region_name] = marshals

		var fogged_forces = data.get("fogged_forces", [])
		if fogged_forces.is_empty():
			region_fogged_forces.erase(region_name)
		else:
			region_fogged_forces[region_name] = fogged_forces

		var garrison_strength = int(data.get("garrison_strength", 0))
		if garrison_strength != 0:
			region_garrisons[region_name] = {
				"strength": garrison_strength,
				"detachment": data.get("garrison_detachment", false),
				"band": data.get("garrison_strength_band", ""),
			}
		else:
			region_garrisons.erase(region_name)

	_refresh_all_region_visuals()
	_refresh_owner_fill_palette()
	_refresh_camp_fill()   # S14E-D10: the Descent camp's wash, while it counts
	_refresh_map_labels()
	_rebuild_dynamic_nodes()
	_update_war_table_pieces()
	_update_fleet_pieces()
	queue_redraw()


# ═══════════════════════════════════════════════════════════════════════════
# NUI "The Admiralty on the Map" (September 23, 2026)
# ═══════════════════════════════════════════════════════════════════════════
# The naval theatre had no presence on the map: the Wooden Wall shipped as
# ledger tab 7, a few tinted dashes and an anchor glyph, and nothing a player
# could hover or click. Every fleet in commission now stands at its senior
# yard as the fourth war-table piece (the NV-7 ship, faction-tinted like the
# corps) with its sail count, a sea crossing answers a hover over open water
# with the Admiralty's OWN verdict sentence (`crossing_line`, shown = the
# ledger's Crossings row), and both open THE ADMIRALTY on a click.


func _naval_entry_for_link(a: String, b: String) -> Dictionary:
	var verdicts = _crossing_rows()   # row FUN, FUN-5
	if not (verdicts is Array):
		return {}
	for entry in verdicts:
		if not (entry is Dictionary):
			continue
		var ea := str(entry.get("link_a", ""))
		var eb := str(entry.get("link_b", ""))
		if (ea == a and eb == b) or (ea == b and eb == a):
			return entry
	return {}


func _nearest_sea_link(map_mouse: Vector2) -> Dictionary:
	"""The drawn crossing under the cursor (world coords), or {}."""
	var best := {}
	var best_d := SEA_LINK_HOVER_RADIUS
	for seg in _sea_segments:
		var p: Vector2 = Geometry2D.get_closest_point_to_segment(
			map_mouse, seg["start"], seg["end"])
		var d := map_mouse.distance_to(p)
		if d <= best_d:
			best_d = d
			best = {"a": str(seg["a"]), "b": str(seg["b"])}
	if best.is_empty():
		return best
	var entry := _naval_entry_for_link(best["a"], best["b"])
	best["verdict"] = str(entry.get("verdict", ""))
	best["line"] = str(entry.get("line", ""))
	return best


func _update_fleet_pieces() -> void:
	"""DIFF-update the ship pieces against `naval_overlay.fleets` — retire,
	re-place, create — the war-table pieces' own idiom. Bitmap-art maps only
	(the legacy fixture has no pieces layer, and no navy)."""
	fleet_hitboxes.clear()
	sail_hitboxes.clear()   # S14G-19: the sail counts' boxes are rebuilt with the ships
	if pieces_layer == null:
		return
	var fleets = naval_overlay.get("fleets", [])
	var positions = _get_active_region_positions()
	var colors = _get_colors()
	var desired := {}
	if fleets is Array:
		for entry in fleets:
			if not (entry is Dictionary):
				continue
			var nation := str(entry.get("nation", ""))
			var station := str(entry.get("station", ""))
			if nation == "" or station == "" or not positions.has(station):
				continue
			desired[nation] = entry
	for nation in _fleet_pieces.keys():
		if not desired.has(nation):
			var gone: Node = _fleet_pieces[nation]
			if is_instance_valid(gone):
				gone.queue_free()
			var gone_sail = _fleet_sail_labels.get(nation, null)
			if gone_sail != null and is_instance_valid(gone_sail):
				gone_sail.queue_free()
			_fleet_pieces.erase(nation)
			_fleet_sail_labels.erase(nation)
	var frame := WAR_PIECE_FRAME_PX * FLEET_PIECE_SCALE
	for nation in desired:
		var entry: Dictionary = desired[nation]
		var station := str(entry.get("station", ""))
		var world_anchor: Vector2 = _fleet_anchor(station, positions)
		var anchor := _world_to_layer_position(world_anchor)
		var nation_color: Color = colors.get(nation, Utils.COLOR_ENEMY_DEFAULT)
		var piece = _fleet_pieces.get(nation, null)
		if piece == null or not is_instance_valid(piece):
			piece = WarTablePiece.new()
			pieces_layer.add_child(piece)
			piece.setup("ship", "l", nation_color, frame)
			_fleet_pieces[nation] = piece
			# UXR-X27 (Pre-Deploy S9b): the count is the piece's SIBLING. As
			# its child it inherited the standee's 64 x 0.85 / 256 = 0.21 scale
			# and drew at ~2.3 world px — a smudge on every screen.
			var sail := Label.new()
			sail.name = "SailCount_" + nation
			sail.set_meta("furniture_kind", "sail")
			_style_furniture(sail, "sail")
			sail.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			sail.mouse_filter = Control.MOUSE_FILTER_IGNORE
			sail.z_index = 1
			pieces_layer.add_child(sail)
			_fleet_sail_labels[nation] = sail
		else:
			piece.set_faction(nation_color)
		piece.position = anchor
		var sail_label = _fleet_sail_labels.get(nation, null)
		if sail_label != null and is_instance_valid(sail_label):
			sail_label.text = str(int(entry.get("ships", 0)))
			var tint := Color(0.92, 0.9, 0.85, 1.0)
			if bool(entry.get("is_player", false)):
				tint = Utils.UI_GOLD
			elif bool(entry.get("at_war_with_player", false)):
				tint = Color(0.9, 0.45, 0.4, 1.0)
			if bool(entry.get("is_player", false)) and str(entry.get("blockaded_by", "")) != "":
				tint = Color(0.9, 0.45, 0.4, 1.0)
			sail_label.add_theme_color_override("font_color", tint)
			# Session UI-2: the count on a navy roundel with a gilt rim.
			var roundel = _plaque(MapPlaque.Kind.SAIL, tint)
			roundel.bg_color = Color(0.06, 0.08, 0.15, 0.9)
			roundel.border_color = Color(tint, 0.85)
			roundel.content_margin_left = _furn(5.0)
			roundel.content_margin_right = _furn(5.0)
			sail_label.add_theme_stylebox_override("normal", roundel)
			_layout_sail_label(sail_label, anchor)
			# S14G-19: the sail count is a click target for its fleet (THE
			# ADMIRALTY), moved with the count.
			_add_label_hitbox(sail_hitboxes, sail_label, {"fleet": entry})
		fleet_hitboxes.append({
			"rect": Rect2(world_anchor + Vector2(-frame * 0.35, -frame * 0.62),
				Vector2(frame * 0.7, frame * 0.62)),
			"fleet": entry,
		})
	_push_furniture()
	# FUN5-69 (the review of December 12): the straits' marks stand clear of
	# the fleets too (FUN5-17), and a fleet re-placed by the naval overlay
	# alone moved under a mark that kept its old spot until the next board.
	piece_layout_version += 1
	if order_layer != null:
		order_layer.queue_redraw()


func _draw_fleet_tooltip():
	var f = hovered_fleet
	var lines: Array = []
	var nation := str(f.get("nation", ""))
	var admiral := str(f.get("admiral", ""))
	# The adjectival label the backend ships ("the Royal Navy", "the French
	# fleet"), capitalised; the nation name is the fallback.
	var head := str(f.get("label", ""))
	if head == "":
		head = Utils.display_nation_name(nation)
	head = Utils.humanize_nation_keys_in_text(head.substr(0, 1).to_upper() + head.substr(1))
	if admiral != "":
		head += " — Adm. " + admiral
	_push_tooltip_line(lines, head, Color.WHITE, 14)
	# FUN5-38: "ships of the line", the key's own words — "sail of the line"
	# is the period's idiom (an M3b reader: "somewhat jargon")
	_push_tooltip_line(lines, str(int(f.get("ships", 0))) + " ships of the line · readiness "
		+ str(int(f.get("readiness", 0))), Color.WHITE)
	# Row FUN, FUN-5 (FUN5-37): the fighting strength the sea plates add up
	# (ships times readiness) and the seas this fleet counts in — M3's six
	# readers could not make the plates' figures from the fleets' numbers.
	var counts := str(f.get("counts_line", ""))
	if counts != "":
		for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(counts), SEA_MARK_WRAP).split("\n"):
			_push_tooltip_line(lines, part, Utils.MAP_TEXT_GREY)
	var posture := str(f.get("posture", "guard"))
	_push_tooltip_line(lines, "Posture: " + ("blockade — every enemy port watched"
		if posture == "blockade" else "guard — home waters covered"), Utils.MAP_TEXT_GREY)
	# Row FUN, S16 (FUN5-81): "Station: Bordelais" read as where the fleet IS —
	# the user asked how to move it to a strait. The piece only marks a yard.
	var shown_at := str(f.get("station", ""))
	if shown_at != "":
		_push_tooltip_line(lines, "Shown at " + shown_at + ", its first dockyard", Utils.MAP_TEXT_GREY)
	var blockaded_by := str(f.get("blockaded_by", ""))
	if blockaded_by != "":
		# Row FUN, FUN-5: plain words, as the top bar's line ("blockaded by
		# Britain"); FUN5-37: and what it costs — M3b's readers saw the red
		# line and could not tell what it did
		var blockade_line := str(f.get("blockade_line", ""))
		if blockade_line == "":
			blockade_line = "Blockaded by " + Utils.display_nation_name(blockaded_by)
		for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(blockade_line),
				SEA_MARK_WRAP).split("\n"):
			_push_tooltip_line(lines, part, Color(0.9, 0.45, 0.4))
	var blockading = f.get("blockading", [])
	if blockading is Array and blockading.size() > 0:
		var names: Array = []
		for n in blockading:
			names.append(Utils.display_nation_name(str(n)))
		_push_tooltip_line(lines, "Blockading " + ", ".join(PackedStringArray(names)),
			Color(0.85, 0.75, 0.55))
	_push_tooltip_spacer(lines, 6.0)
	_push_tooltip_line(lines, "Click — THE ADMIRALTY", Color(0.85, 0.75, 0.55))
	# FUN5-37: as wide as the sea marks' hover, for the line above
	_draw_tooltip_lines(lines, 400.0, Color(0.08, 0.1, 0.16, 0.95), Color(0.55, 0.65, 0.85))


# Row FUN, FUN-5: the straits' marks and the seas' plates — the hover says
# the backend's own line (who holds the sea, the two fighting strengths) and,
# for a closed strait, the ways through; the press shows the sea map, or in it
# opens THE ADMIRALTY.
const SEA_MARK_WRAP := 56


func _sea_mark_under(screen_pos: Vector2) -> String:
	if order_layer == null or not order_layer.has_method("sea_mark_at"):
		return ""
	return str(order_layer.sea_mark_at(screen_pos - order_layer.global_position))


func _sea_mark_row(key: String) -> Dictionary:
	"""The payload row behind mark `key` ("s<i>" a strait, "p<i>" a sea)."""
	var is_strait := key.begins_with("s")
	var rows = naval_overlay.get("straits" if is_strait else "seas", [])
	var i := int(key.substr(1))
	if not (rows is Array) or i < 0 or i >= (rows as Array).size() or not (rows[i] is Dictionary):
		return {}
	var row: Dictionary = rows[i]
	var out := {"key": key, "kind": "strait" if is_strait else "sea",
		"name": str(row.get("name", "")), "line": str(row.get("line", ""))}
	if is_strait:
		out["open"] = bool(row.get("open", str(row.get("verdict", "")) != "shut"))
		out["ways"] = str(row.get("ways", ""))
		out["link_a"] = str(row.get("link_a", ""))
		out["link_b"] = str(row.get("link_b", ""))
		out["sea_name"] = str(row.get("sea_name", ""))
	else:
		out["open"] = not bool(row.get("closed", false))
		out["count"] = str(row.get("count", ""))
	return out


func sea_mark_screen_point(key: String) -> Vector2:
	"""Where mark `key` stands on the screen (the driven tests hover it), or
	(-1, -1) when it is not drawn."""
	if order_layer == null or not order_layer.has_method("sea_mark_point"):
		return Vector2(-1, -1)
	var p: Vector2 = order_layer.sea_mark_point(key)
	return p if p.x < 0 else p + order_layer.global_position


func _press_sea_mark(mark: Dictionary) -> void:
	if _map_fill_mode != "sea":
		set_map_fill_mode("sea")
		map_mode_changed.emit(_map_fill_mode)
		return
	sea_link_clicked.emit(str(mark.get("link_a", "")), str(mark.get("link_b", "")))


func _draw_sea_mark_tooltip() -> void:
	var m := hovered_sea_mark
	var lines: Array = []
	var open := bool(m.get("open", true))
	var tone := Color(0.6, 0.85, 0.6) if open else Color(0.9, 0.35, 0.35)
	if order_layer != null and order_layer.has_method("strait_tone"):
		tone = order_layer.strait_tone(open)
	var title := str(m.get("name", ""))
	_push_tooltip_line(lines, title.substr(0, 1).to_upper() + title.substr(1), Color.WHITE, 14)
	if str(m.get("kind", "")) == "strait":
		# FUN5-32: the sea it lies on (M3's readers all asked which sea the
		# Strait of Gibraltar answers to), and the river while it is OPEN —
		# "an army crosses it like a river" over "is closed" read as a
		# contradiction to two of them
		var sea := str(m.get("sea_name", ""))
		var head := "A strait between %s and %s" % [str(m.get("link_a", "")), str(m.get("link_b", ""))]
		if sea != "":
			head += ", on " + sea
		head += ": while it is open, an army crosses it like a river"
		for part in Utils.wrap_text(head, SEA_MARK_WRAP).split("\n"):
			_push_tooltip_line(lines, part, Utils.MAP_TEXT_GREY)
	_push_tooltip_spacer(lines, 4.0)
	for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(str(m.get("line", ""))),
			SEA_MARK_WRAP).split("\n"):
		_push_tooltip_line(lines, part, tone, 12)
	var ways := str(m.get("ways", ""))
	if ways != "":
		_push_tooltip_spacer(lines, 6.0)
		for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(ways), SEA_MARK_WRAP).split("\n"):
			_push_tooltip_line(lines, part, Utils.MAP_TEXT_GREY)
	# FUN5-37: a sea's two figures, fleet by fleet (ships times readiness, an
	# ally's at four-fifths) — the parts add up to the plate's figures
	var count := str(m.get("count", ""))
	if count != "":
		_push_tooltip_spacer(lines, 6.0)
		for part in Utils.wrap_text(Utils.humanize_nation_keys_in_text(count), SEA_MARK_WRAP).split("\n"):
			_push_tooltip_line(lines, part, Utils.MAP_TEXT_GREY)
	_push_tooltip_spacer(lines, 6.0)
	_push_tooltip_line(lines, "Click — THE ADMIRALTY" if _map_fill_mode == "sea"
		else "Click — the sea map: who holds each sea", Color(0.85, 0.75, 0.55))
	_draw_tooltip_lines(lines, 400.0, Color(0.08, 0.1, 0.16, 0.95), tone)


func _draw_sea_link_tooltip():
	var s = hovered_sea_link
	var lines: Array = []
	_push_tooltip_line(lines, str(s.get("a", "")) + " – " + str(s.get("b", "")), Color.WHITE, 14)
	var verdict := str(s.get("verdict", ""))
	var color := Color(0.75, 0.75, 0.75)
	if verdict == "shut":
		color = Color(0.9, 0.35, 0.35)
	elif verdict == "landing":
		color = Color(0.9, 0.6, 0.25)
	elif verdict == "window":
		color = Color(0.95, 0.8, 0.3)
	elif verdict != "":
		color = Color(0.6, 0.85, 0.6)
	var line := Utils.humanize_nation_keys_in_text(str(s.get("line", "")))
	if line == "":
		_push_tooltip_line(lines, "A sea crossing — outside the Admiralty's watch this turn",
			color)
	else:
		# The Admiralty's own sentence: "A–B: VERDICT — the reason". Split at
		# the dash so the reason gets its own line rather than a 500px one.
		var parts := line.split(" — ", false, 1)
		# Row FUN, FUN-5 (FUN5-14): the title already names the pair, so the
		# verdict reads alone ("Closed", not "London–Normandy: closed"), and
		# the reason begins with a capital.
		var verdict_words := parts[0]
		var head := verdict_words.split(": ", false, 1)
		if head.size() > 1 and head[0].contains("–"):
			verdict_words = head[1]
		_push_tooltip_line(lines, verdict_words.substr(0, 1).to_upper() + verdict_words.substr(1), color)
		if parts.size() > 1:
			_push_tooltip_line(lines, parts[1].substr(0, 1).to_upper() + parts[1].substr(1),
				Color(0.8, 0.8, 0.8))
	_push_tooltip_spacer(lines, 6.0)
	_push_tooltip_line(lines, "Click — THE ADMIRALTY", Color(0.85, 0.75, 0.55))
	_draw_tooltip_lines(lines, 380.0, Color(0.08, 0.1, 0.16, 0.95), color)
