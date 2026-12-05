extends Control
## Row FUN, Session FUN-B1 — "the field fights": the battlefield, on screen.
##
## What it draws is the hour-by-hour RECORD the backend fought
## (`backend/game_logic/battle_field.py`, the payload's `battlefield` key): the
## province's survey sheet with its ground drawn on it, the three parts of the
## field, and each corps' blocks — lines of battalions under their colours —
## closing, firing, wavering, breaking and running. Nothing is decided here.
##
## The viewer's own army stands along the BOTTOM and the enemy along the top (a
## battle he only watched: the attacker below). The record names its parts in
## the attacker's frame; a defending viewer sees them mirrored, so his own left
## is at his left hand.
##
## Hosted by `battle_field_host.gd` (the battle window), which opens it, plays
## or settles it and owns Close / Replay / skip. Every type size is one of the
## theme's named steps; every sound goes through the host's `_cue`.
##
## Row FUN, Session FUN-B2 — "the order of battle and the hand". Two things are
## added. (1) Every wing is fought by its commander as the man he is, and that
## is DRAWN: a wing that presses stands close to the enemy, one that holds
## stands off, one told to give ground stands further back; its smoke is thick
## or thin with it; a word stands by its commander's name. (2) A key battle the
## player orders WAITS for him (`hand`): the card under the field before the
## first hour, then a stop after the third and the sixth hour. The field still
## decides nothing and asks the game nothing — what he presses goes out as a
## signal (`hand_act`) and the window's owner sends it.
##
## Row FUN, Session FUN-B3 — the horse, as it is SEEN (the user's word at his own
## play, November 30, 2026: "they just shoot like normal units in the visual").
## A block of horse is laid no volley. Where it stands before the enemy its
## squadrons ride at his line and back, by turns, with the dust of it
## (`_ride_at_them`); the charge the game records sends every squadron in at
## once (`_charge`). Nothing is decided here: the record is the game's.

signal finished          # the last hour has played out
signal stopped           # FUN-B2: a round has played out; the day waits for the player's word
signal hand_act(body: Dictionary)   # FUN-B2: what the player pressed on the card or at a stop

const HandPanel := preload("res://scripts/battle_hand.gd")

const PARTS := ["left", "centre", "right"]
const STEADY := 0
const WAVERING := 1
const BROKEN := 2
const RESERVE := "reserve"
const OFF := "off"
const REAR := "rear"
const ABSENT_STATUSES := ["failed_arrive", "refused", "out_of_reach"]

const BACKDROP := Color(0.075, 0.062, 0.050, 1.0)        # the desk under the sheet
const SHEET_BARE := Utils.UI_DIORAMA_BAIZE               # no survey for this ground: the tableau's felt
const SHEET_LIGHT := Color(1.85, 1.76, 1.56, 1.0)        # the survey, brought up to read as a map
const SHEET_EDGE := Color(0.86, 0.80, 0.62, 0.45)
const PART_LINE := Color(0.14, 0.10, 0.06, 0.38)
const INK := Color(0.15, 0.10, 0.06, 0.80)               # the ground, drawn on the sheet
const WATER := Color(0.26, 0.40, 0.52, 0.85)
const BROKEN_GREY := Utils.UI_TOPPLE_TINT                # a broken block: the fallen figure's tint
const BRASS := Color(0.72, 0.60, 0.36, 1.0)
const CRIMSON := Color(0.843, 0.388, 0.369, 1.0)
const BONE := Color(0.83, 0.80, 0.73, 1.0)
const ROSE := Color(0.90, 0.68, 0.64, 1.0)
const SMOKE := Color(0.93, 0.91, 0.86, 1.0)
const SHEET_MAX_ASPECT := 3.2           # the survey is cropped, never stretched
const ROLL_MIN_W := 190.0               # a margin this wide holds a side's roll
const HOUR_S := 3.0                     # an hour of a battle played in full
const HOUR_S_BRIEF := 1.15              # ... of a small one
const OPEN_HOLD_S := 0.9
const LINE_AT := 0.35                   # the lines, as shares of the sheet's height
const RESERVE_AT := 0.11
const REAR_AT := 0.035
const HOUR_WORDS := ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth",
		"ninth", "tenth", "eleventh", "twelfth"]
const BROKEN_TILT := 0.21              # a broken block lies askew
const POLE := 1.2                       # a colour's pole, in block heights
const TAG_DIAMETER := 26.0              # a commander's locket before the sheet is measured
const MIN_SHEET_SHARE := 0.33           # of the window's height, what the field keeps at the day's end
const MIN_SHEET_H := 120.0
const GROUND_GIVEN := 0.10              # how far the lines move when a part is carried
# FUN-B2: how a wing stands by what its commander does, as shares of the sheet's
# height toward the enemy (+) or away from him (-), and its smoke with it.
const STANCE := {"press": 0.038, "hold": -0.022, "back": -0.052}
const STANCE_WORDS := {"press": "presses", "hold": "holds", "back": "gives ground"}
const STANCE_PUFFS := {"press": 6, "hold": 2, "back": 1}
# The horse does not fire (the user's word, November 30, 2026): its squadrons
# ride at the enemy's line and back. How often in an hour, by what its wing's
# commander does (twice where he says nothing); in which share of the hour;
# when the charge that the game records goes in, all together; and how far a
# ride goes at most (a share of the sheet's height).
const STANCE_RIDES := {"press": 2, "hold": 1, "back": 0}
const RIDE_FROM := 0.06
const RIDE_TO := 0.94
const RIDE_TO_CHARGE := 0.62            # in the hour of its charge it rides once, then charges
const CHARGE_FROM := 0.66
const CHARGE_TO := 0.98
const RIDE_MAX := 0.26
const HAND_GAP := 6.0                   # between the hour's line and the panel under it
const HAND_MAX_W := 1180.0              # the panel's width under the field (its rows read as rows)
# Where the panel stands (seen in the walk at three window shapes). On a WIDE
# window it stands BESIDE the field, which keeps the window's whole height — at
# 5120x1440 the panel under the field left the battle a third of the screen.
# Else it stands under the hour's line, the bottom row (the speed, the skip
# hint) folded into it, and the field keeps at least the height its names need
# — at 1600x900 with the interface at 200 % the panel had squeezed the field
# until the commanders' names lay over the blocks and each other.
const HAND_BESIDE_MIN_W := 1500.0
const HAND_BESIDE_ASPECT := 2.2
const HAND_MIN_SHEET_H := 200.0

# The ground's words, as the record names each part's feature.
const FEATURE_WORDS := {
	"village": "the village", "open": "open ground", "wood": "the wood",
	"ridge": "the ridge", "slope": "the slope", "heights": "the heights",
	"pass": "the pass", "town": "the town", "fields": "the fields",
	"ford": "the ford", "stream": "the stream",
}
# A feature whose survey plate carries it on one half of the sheet.
const SIDED_FEATURES := {"wood": true, "town": true}
# Houses and trees, as offsets in the old table's pixels (scaled with the sheet).
const HOUSES := [Vector2(-24, -9), Vector2(-9, -13), Vector2(6, -10), Vector2(21, -12),
		Vector2(-16, 4), Vector2(-1, 2), Vector2(14, 5), Vector2(28, 3),
		Vector2(-30, 7), Vector2(-9, 15), Vector2(9, 16), Vector2(36, -6)]
const TREES := [Vector2(-34, -6), Vector2(-22, -14), Vector2(-9, -8), Vector2(4, -15),
		Vector2(17, -7), Vector2(31, -13), Vector2(-28, 7), Vector2(-14, 3),
		Vector2(0, 8), Vector2(13, 4), Vector2(26, 9), Vector2(38, 1)]

var _host = null                 # the battle window (`battle_field_host.gd`)
var _data: Dictionary = {}
var _rec: Dictionary = {}
var _timeline: Array = []
var _low := "attacker"           # the side along the bottom
var _mirror := false
var _hour_now := -2              # index into the timeline; -1 the opening; -2 nothing laid
var _gave_way_at := -1           # the hour index an army gave way at (-1: none did)
var _after: Array = []           # the pursuit, told after the last hour: [{side, men, text}]
var _after_now := 0              # how many of them have been told
var _tiers: Array = []           # the end's words under the field, most telling first
var _tiers_shown := 0            # how many of them the room held
var _banner_in_row := false      # the banner stands at the head (the battle's name's place), not on the field
var _info: Dictionary = {}       # block id -> the record's row
var _blocks: Dictionary = {}     # block id -> FieldBlock
var _order: Array = []           # block ids, in the record's order
var _flank: Array = []           # per hour: {block id: the part it turned in from}
var _last_x: Dictionary = {}     # block id -> where it last stood in line (a share of the sheet's width)
var _tags: Dictionary = {}       # "side|name" -> {"box": Control, "locket": PortraitLocket, "label": Label}
var _marks: Dictionary = {}      # FUN-B3: "side|name" -> the Label that waits at the edge a corps of ours comes in by
var _mark_probe: Label = null    # ... and the label a mark's words are measured on
var _spot_i := -1                # the hour index `_spots` last laid (the marks read it)
var _fx_hour: Dictionary = {}    # the hour's fighting as drawn: {"volleys": {id: n}, "rides": {id: n}, "charges": [id]}
var _feature_labels: Dictionary = {} # part -> Label
var _seq: Tween = null
var _live: Array = []
var _playing := false
var _ended := false
var _built := false
var _rng := RandomNumberGenerator.new()
# FUN-B2: the hand. "" none (FUN-B1's play) · "card" before the first hour ·
# "round" hours playing up to a stop · "stop" the day waits for a word ·
# "last" the hours after his last word, to the day's end.
var _hand := ""
var _hand_block: Dictionary = {} # the `battle_hand` block now shown
var _hand_room := 0.0            # the room kept under the field for the panel while the battle is his
var _hours_seen := 0             # how many hours of the day he has watched
var _now: Dictionary = {}        # at a stop: the field as it stands after the words given there
var _panel = null                # the card and the stops (`battle_hand.gd`)
var _mid_x := 0.0                # the middle of the field's own part of the window (the head and the foot centre on it)

var _sheet_rect := Rect2()
var _side_w := 0.0
var _backdrop: ColorRect = null
var _sheet: Sheet = null
var _units: Node2D = null
var _fx: Node2D = null
var _title: Label = null
var _clock: Label = null
var _track: Track = null
var _side_low: Label = null
var _side_high: Label = null
var _lost_low: Label = null
var _lost_high: Label = null
var _roll_low: Label = null
var _roll_high: Label = null
var _flag_low: TextureRect = null
var _flag_high: TextureRect = null
var _men_low: Label = null
var _men_high: Label = null
var _absent_low: Label = null
var _absent_high: Label = null
var _said: Label = null
var _banner_plate: ColorRect = null
var _banner: Label = null
var _verdict: RichTextLabel = null
var _btn_close: Button = null
var _btn_replay: Button = null
var _btn_speed: Button = null
var _skip_hint: Label = null


# ─────────────────────────────────────────────────────────────────────────────
# The pieces
# ─────────────────────────────────────────────────────────────────────────────

class Sheet:
	extends Control
	# The province's survey, cropped to the field's shape and brought up to
	# read as a map, with the ground of each part drawn on it in ink.
	var tex: Texture2D = null
	var features: Array = ["", "", ""]     # the three parts' features, left to right on screen
	var defender_high := true              # the defender's line is the upper one

	func _draw() -> void:
		var r := Rect2(Vector2.ZERO, size)
		if tex == null:
			draw_rect(r, SHEET_BARE)
		else:
			var ts: Vector2 = tex.get_size()
			var src_h: float = minf(ts.y, ts.x * r.size.y / maxf(r.size.x, 1.0))
			var src_w: float = minf(ts.x, src_h * r.size.x / maxf(r.size.y, 1.0))
			draw_texture_rect_region(tex, r, Rect2(Vector2((ts.x - src_w) / 2.0,
					(ts.y - src_h) / 2.0), Vector2(src_w, src_h)), SHEET_LIGHT)
		for i in 3:
			_feature(i, str(features[i]) if i < features.size() else "")
		for i in [1, 2]:
			var x: float = r.size.x * float(i) / 3.0
			draw_dashed_line(Vector2(x, 6.0), Vector2(x, r.size.y - 6.0), PART_LINE, 1.0, 9.0)
		draw_rect(r, SHEET_EDGE, false, 1.5)

	func _feature(i: int, word: String) -> void:
		"""One part's ground, drawn just before the defender's line."""
		var s: float = size.y / 440.0
		var w: float = size.x / 3.0
		var c := Vector2(w * (float(i) + 0.5), size.y * (0.455 if defender_high else 0.545))
		var down: float = 1.0 if defender_high else -1.0     # toward the attacker
		match word:
			"ridge", "heights", "slope", "pass":
				var crest := PackedVector2Array()
				for k in 25:
					var t: float = float(k) / 24.0
					var lift: float = sin(t * PI) * 13.0 * s
					if word == "pass":
						lift *= absf(cos(t * PI))          # two shoulders and the gap between
					crest.append(Vector2(c.x + w * (t - 0.5) * 0.78, c.y - down * lift))
				draw_polyline(crest, INK, maxf(1.5 * s, 1.0))
				for k in range(1, 24):
					if word == "slope" and k % 2 == 0:
						continue
					draw_line(crest[k], crest[k] + Vector2(0.0, down * (7.0 + float(k % 3) * 2.0) * s),
							INK, maxf(s, 1.0))
				if word == "heights":
					var inner := PackedVector2Array()
					for k in 13:
						var t2: float = float(k) / 12.0
						inner.append(Vector2(c.x + w * (t2 - 0.5) * 0.36, c.y - down * (10.0 + sin(t2 * PI) * 9.0) * s))
					draw_polyline(inner, INK, maxf(1.2 * s, 1.0))
			"village", "town":
				var count: int = 12 if word == "town" else 7
				for k in count:
					var at: Vector2 = c + (HOUSES[k] as Vector2) * s * (1.25 if word == "town" else 1.0)
					draw_rect(Rect2(at - Vector2(5.0, 3.5) * s, Vector2(10.0, 7.0) * s), INK)
			"wood":
				for k in TREES.size():
					var tree: Vector2 = c + (TREES[k] as Vector2) * s
					draw_circle(tree, 5.5 * s, Color(INK.r, INK.g, INK.b, 0.45))
					draw_arc(tree, 5.5 * s, 0.0, TAU, 12, INK, maxf(s, 1.0))
			"stream", "ford":
				var run := PackedVector2Array()
				for k in 33:
					var t3: float = float(k) / 32.0
					if word == "ford" and t3 > 0.40 and t3 < 0.60:
						if run.size() > 1:
							draw_polyline(run, WATER, maxf(2.5 * s, 1.5))
						run = PackedVector2Array()
						continue
					run.append(Vector2(c.x + w * (t3 - 0.5) * 0.9, c.y + sin(t3 * TAU * 2.0) * 6.0 * s))
				if run.size() > 1:
					draw_polyline(run, WATER, maxf(2.5 * s, 1.5))
				if word == "ford":
					for k in 4:
						draw_circle(Vector2(c.x + (float(k) - 1.5) * 9.0 * s, c.y), 1.8 * s, INK)
			"fields":
				for k in 3:
					var plot := Rect2(c + Vector2((float(k) - 1.0) * 34.0 - 14.0, -9.0) * s, Vector2(28.0, 18.0) * s)
					draw_rect(plot, Color(INK.r, INK.g, INK.b, 0.5), false, maxf(s, 1.0))


class FieldBlock:
	extends Node2D
	# One block of a corps: a line of battalions (wide and thin), a column
	# standing back, or what is left of it running. Foot is plain, horse is cut
	# by a diagonal, the guns carry round shot; the corps' first block flies its
	# colours.
	#
	# The horse does not fire (the user's word, November 30, 2026: "they just
	# shoot like normal units in the visual"): its squadrons RIDE at the line
	# before them and back — by turns through an hour, all at once in a charge.
	var size := Vector2(60.0, 14.0): set = _set_size
	var color := Color.WHITE
	var arm := "infantry"
	var mood := 0
	var faces_up := true
	var flag: Texture2D = null
	var flag_h := 14.0          # the colours' height (the line's block height, whatever this block's)
	var ride := Vector2.ZERO    # the horse: how far its squadrons ride, and which way, on the sheet
	var passes := 0             # ... how often each of them goes in this hour
	var together := false       # ... a charge: every squadron at once
	var ride_t := -1.0          # ... the riding's course, 0..1 (-1: the block stands)
	var _t := 0.0

	func _set_size(v: Vector2) -> void:
		size = v
		queue_redraw()

	func squadrons() -> int:
		"""How many small bodies the block is drawn as."""
		return clampi(int(round(size.x / maxf(size.y * 1.9, 1.0))), 1, 14)

	func ride_out(reach: Vector2, times: int, at_once: bool) -> void:
		"""The horse rides: `reach` to the line it strikes, each squadron `times`
		this hour — every one together when it is a charge."""
		ride = reach
		passes = times
		together = at_once
		ride_at(0.0)

	func ride_at(t: float) -> void:
		ride_t = t
		queue_redraw()

	func rest() -> void:
		"""Every squadron in its place."""
		if ride_t >= 0.0:
			ride_t = -1.0
			queue_redraw()

	func pass_of(k: int) -> float:
		"""Where squadron `k` is in a pass of its own, 0..1 (-1: in its place).
		The squadrons go in by turns, every other one half a pass behind the
		rest; in a charge all go together."""
		if ride_t < 0.0 or ride_t >= 1.0 or passes <= 0 or mood == 2:
			return -1.0
		var lag: float = 0.0 if (together or k % 2 == 0) else 0.5
		var p: float = ride_t * (float(passes) + (0.0 if together else 0.5)) - lag
		if p < 0.0 or p >= float(passes):
			return -1.0
		return p - floor(p)

	func reach_of(k: int) -> float:
		"""How far along its ride squadron `k` is: 0 in its place, 1 at the line
		it rides at. It gathers pace going in, strikes, and comes back to form."""
		var f := pass_of(k)
		if f < 0.0:
			return 0.0
		if f < 0.40:
			return (f / 0.40) * (f / 0.40)
		if f < 0.52:
			return 1.0
		return 1.0 - smoothstep(0.0, 1.0, (f - 0.52) / 0.48)

	func out_now() -> int:
		"""How many of its squadrons are out of the line now."""
		var n := 0
		for k in squadrons():
			if reach_of(k) > 0.02:
				n += 1
		return n

	func set_mood(m: int) -> void:
		mood = m
		set_process(m == 1)
		queue_redraw()

	func _ready() -> void:
		set_process(false)
		set_notify_local_transform(true)

	func _notification(what: int) -> void:
		if what == NOTIFICATION_LOCAL_TRANSFORM_CHANGED and flag != null:
			queue_redraw()       # the colours stay upright as the block turns

	func _process(delta: float) -> void:
		_t += delta          # a wavering line will not stand still
		queue_redraw()

	func _draw() -> void:
		var fill: Color = color if mood != 2 else BROKEN_GREY
		var ink: Color = fill.darkened(0.6)
		var count: int = squadrons()
		var gap: float = maxf(size.x * 0.014, 1.0)
		var bw: float = (size.x - gap * float(count - 1)) / float(count)
		# the horse's ride lies on the sheet: in the block's own frame it turns with the block
		var way: Vector2 = ride.rotated(-rotation) if arm == "cavalry" else Vector2.ZERO
		for k in count:
			var off := Vector2.ZERO
			if mood == 1:        # ragged, shifting
				off = Vector2(sin(_t * 19.0 + float(k) * 1.7) * 1.4, cos(_t * 15.0 + float(k) * 2.3) * 2.2)
			elif mood == 2:      # scattered
				off = Vector2(sin(float(k) * 12.9898) * 4.0, cos(float(k) * 78.233) * size.y * 0.9)
			var reach: float = reach_of(k) if arm == "cavalry" else 0.0
			off += way * reach           # a squadron out of the line, riding
			var r := Rect2(Vector2(-size.x / 2.0 + float(k) * (bw + gap), -size.y / 2.0) + off,
					Vector2(bw, size.y))
			if reach > 0.05 and pass_of(k) < 0.52 and way.length() > 1.0:
				# the dust it raises going in, behind it
				var back: Vector2 = -way.normalized() * size.y
				for j in 3:
					draw_circle(r.get_center() + back * (0.75 + 0.6 * float(j)), size.y * (0.36 + 0.10 * float(j)),
							Color(BRASS.r, BRASS.g, BRASS.b, 0.30 - 0.08 * float(j)))
			draw_rect(Rect2(r.position + Vector2(2.0, 3.0), r.size), Color(0.0, 0.0, 0.0, 0.32))
			draw_rect(r, fill)
			if arm == "cavalry":
				draw_colored_polygon(PackedVector2Array([r.position, r.position + Vector2(r.size.x, 0.0),
						r.position + Vector2(0.0, r.size.y)]), fill.lightened(0.42))
			elif arm == "artillery":
				draw_circle(r.get_center(), clampf(r.size.y * 0.26, 1.5, 5.0), ink)
			var edge_y: float = r.position.y if faces_up else r.end.y - 2.0
			draw_rect(Rect2(Vector2(r.position.x, edge_y), Vector2(r.size.x, 2.0)),
					fill.lightened(0.5) if mood != 2 else fill.darkened(0.25))
			draw_rect(r, Color(1.0, 0.95, 0.80, 0.9) if mood == 1 else ink, false, 1.0)
		if flag != null and mood != 2:
			# the colours stand over the block (up the screen), whichever way it
			# faces — and upright when the block has turned onto a flank: they are
			# drawn in the screen's frame, from the block's top as it now lies
			draw_set_transform(Vector2.ZERO, -rotation, Vector2.ONE)
			var half := Vector2(absf(cos(rotation)) * size.x + absf(sin(rotation)) * size.y,
					absf(sin(rotation)) * size.x + absf(cos(rotation)) * size.y) * 0.5
			var foot := Vector2(-half.x + 2.0, -half.y)
			var head := foot - Vector2(0.0, flag_h * POLE)
			draw_line(foot, head, Color(INK.r, INK.g, INK.b, 1.0), 2.0)
			var fs := Vector2(flag_h * 1.5, flag_h)
			var at := Vector2(head.x + 1.0, head.y)
			draw_rect(Rect2(at - Vector2(1.0, 1.0), fs + Vector2(2.0, 2.0)), Color(0.0, 0.0, 0.0, 0.5))
			draw_texture_rect(flag, Rect2(at, fs), false)
			draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)


class Puff:
	extends Node2D
	# A volley: the flash, and the smoke that hangs and drifts off it. As `dust`:
	# no flash — what the horse raises where it strikes, lying low.
	var r := 8.0
	var t := -1.0
	var dust := false

	func go(delay: float, life: float) -> void:
		var tw: Tween = create_tween()
		tw.tween_interval(maxf(delay, 0.0))
		tw.tween_method(_at, 0.0, 1.0, life)
		tw.tween_callback(queue_free)

	func _at(v: float) -> void:
		t = v
		queue_redraw()

	func _draw() -> void:
		if t < 0.0:
			return
		var flash: float = 0.0 if dust else clampf(1.0 - t * 7.0, 0.0, 1.0)
		if flash > 0.0:
			draw_circle(Vector2.ZERO, r * (0.5 + 0.5 * (1.0 - flash)), Color(1.0, 0.92, 0.66, flash))
		var tint: Color = BRASS if dust else SMOKE
		var a: float = clampf(1.0 - t, 0.0, 1.0) * (0.46 if dust else 0.50)
		var drift: Vector2 = Vector2(-r * 0.5 * t, -r * 0.4 * t) if dust else Vector2(-r * 0.9 * t, -r * 1.3 * t)
		draw_circle(drift, r * (0.8 + 1.5 * t), Color(tint.r, tint.g, tint.b, a))
		draw_circle(drift + Vector2(r * 0.9, r * 0.25), r * (0.6 + 1.2 * t), Color(tint.r, tint.g, tint.b, a * 0.8))
		draw_circle(drift + Vector2(-r * 0.7, r * 0.4), r * (0.5 + 1.0 * t), Color(tint.r, tint.g, tint.b, a * 0.6))


class Trail:
	extends Node2D
	# The road a block took this hour: an arrow that fades.
	var a := Vector2.ZERO
	var b := Vector2.ZERO
	var color := Color.WHITE
	var width := 3.0

	func _draw() -> void:
		var d := b - a
		if d.length() < width * 4.0:
			return
		var n := d.normalized()
		var tip := b - n * width * 2.0
		draw_line(a, tip, color, width)
		var side := Vector2(-n.y, n.x) * width * 2.2
		draw_colored_polygon(PackedVector2Array([b, tip + side, tip - side]), color)


class Track:
	extends Control
	# The day's hours as pips: the hours fought are lit.
	var hours := 8
	var now := 0
	var ended_at := 0      # the hour an army gave way (0: none): the hours after it are the pursuit

	func _draw() -> void:
		var pip: float = minf(size.y, size.x / maxf(float(hours) * 1.8, 1.0))
		var step: float = size.x / float(maxi(hours, 1))
		for k in hours:
			var c := Vector2(step * (float(k) + 0.5), size.y / 2.0)
			var lit: bool = k < now
			var col: Color = BRASS if lit else Color(BRASS.r, BRASS.g, BRASS.b, 0.28)
			if lit and ended_at > 0 and k >= ended_at:
				col = CRIMSON
			draw_circle(c, pip * 0.42, col)


# ─────────────────────────────────────────────────────────────────────────────
# Open, play, settle
# ─────────────────────────────────────────────────────────────────────────────

func open(data: Dictionary, host) -> void:
	"""Lay the field for this battle, as it stood before the first hour."""
	stop()
	_ended = false
	_host = host
	_data = data
	var rec = data.get("battlefield")
	_rec = rec if rec is Dictionary else {}
	var timeline = _rec.get("timeline")
	_timeline = timeline if timeline is Array else []
	_low = "defender" if str(data.get("player_side", "")) == "defender" else "attacker"
	_mirror = _low == "defender"
	_after = _read_after()
	_after_now = 0
	_rng.seed = hash(str(data.get("battle_name", "")) + "|" + str(data.get("turn", "")))
	_hand = ""
	_hand_block = {}
	_hand_room = 0.0
	_hours_seen = 0
	_now = {}
	if not _built:
		_build()
	if _panel != null:
		_panel.visible = false
	_lay()
	_hour_now = -1
	_show_end(false)


func play() -> void:
	stop()
	_playing = true
	_ended = false
	_hour_now = -1
	_after_now = 0
	_show_end(false)
	_seq = create_tween()
	_seq.set_speed_scale(_speed())
	_seq.tween_interval(OPEN_HOLD_S if not _brief() else OPEN_HOLD_S * 0.5)
	for i in _timeline.size():
		_seq.tween_callback(_begin_hour.bind(i))
		_seq.tween_interval(_hour_s())
	for k in _after.size():
		_seq.tween_callback(_begin_after.bind(k))
		_seq.tween_interval(_after_s())
	_seq.tween_interval(0.3)
	_seq.tween_callback(_finish)
	_cue("drum_cadence")


func settle() -> void:
	"""The field as it stood when the day ended, at once."""
	stop()
	_hour_now = _timeline.size() - 1
	_after_now = _after.size()
	_ended = true
	_show_end(true)


func stop() -> void:
	if _seq != null and _seq.is_valid():
		_seq.kill()
	_seq = null
	for tw in _live:
		if tw != null and tw.is_valid():
			tw.kill()
	_live.clear()
	_playing = false
	if _fx != null:
		for c in _fx.get_children():
			c.queue_free()


func refit() -> void:
	"""The window changed size. While the day plays, the hour's own moves are
	ended where they stand in the NEW layout (they were heading for the old
	one's places); the day goes on from the next hour (FUNB1-23)."""
	if not _built or _hour_now < -1:
		return
	for tw in _live:
		if tw != null and tw.is_valid():
			tw.kill()
	_live.clear()
	_show_end(_ended)


func _longest_line() -> String:
	"""The longest line this day will say under the field (its hours' and its pursuit's)."""
	var longest := ""
	if _hand == "card":
		longest = str(_hand_block.get("message", ""))     # FUN-B2: the card's own line
	for entry in _timeline:
		var line := str((entry as Dictionary).get("said", ""))
		if line.length() > longest.length():
			longest = line
	var given := _word_given_here()
	if given.length() > longest.length():
		longest = given
	for e in _after:
		var told := str((e as Dictionary).get("text", ""))
		if told.length() > longest.length():
			longest = told
	return longest


func is_playing() -> bool:
	return _playing


func has_ended() -> bool:
	return _ended


func hour_shown() -> int:
	"""The hour on the clock (0 before the first)."""
	if _hour_now < 0 or _hour_now >= _timeline.size():
		return 0
	return int((_timeline[_hour_now] as Dictionary).get("hour", _hour_now + 1))


func after_shown() -> int:
	"""How many of the pursuit's beats have been told."""
	return _after_now


func _finish() -> void:
	_playing = false
	_after_now = _after.size()
	_ended = true
	_show_end(true)
	finished.emit()


# ─────────────────────────────────────────────────────────────────────────────
# FUN-B2: the hand — the card, the rounds, the stops
# ─────────────────────────────────────────────────────────────────────────────

func is_waiting() -> bool:
	"""The battle is the player's to answer: its card, a round on its way to a
	stop, or a stop. (Not the hours after his last word: those only play.)"""
	return _hand == "card" or _hand == "round" or _hand == "stop"


func hand_state() -> String:
	return _hand


func hand_panel():
	"""The card and the stops (the walk's claims read and press it)."""
	return _panel


func hand(block: Dictionary) -> void:
	"""The game's answer while a battle waits: the card laid (again, when a
	seat or the plan changed), or a stop — with a round to play first, or the
	same stop after a word given there."""
	var rec = block.get("record")
	if not (rec is Dictionary):
		return
	_hand_block = block
	_ensure_panel()
	if str(block.get("state", "")) == "card":
		stop()
		_set_record(rec)
		_hand = "card"
		_hours_seen = 0
		_now = {}
		_hour_now = -1
		_panel.visible = true
		_panel.show_card(block)
		_show_end(false)
		_said.text = str(block.get("message", ""))
		_glide_to(-1, 0.35)
		return
	var shown: int = _hours_seen
	_set_record(rec)
	if _timeline.size() > shown:
		_play_round(shown, _timeline.size())
		return
	# the same stop, a word later: the field as it now stands, the panel anew
	_hand = "stop"
	_take_now()
	_panel.visible = true
	_panel.show_stop(block)
	_show_end(false)
	_said.text = _line_at(_timeline.size() - 1)
	_glide_to(_timeline.size() - 1, 0.45)


func _word_given_here() -> String:
	"""At a stop: the last word he has given there, in the game's own line —
	"" at a stop not yet answered, and away from a stop."""
	if _hand != "stop":
		return ""
	var given = _hand_block.get("given", [])
	if given is Array and not (given as Array).is_empty():
		return str((given as Array)[(given as Array).size() - 1])
	return ""


func _line_at(i: int) -> String:
	"""The line under the field at hour index `i`: the hour's own — or, at a
	stop where he has given a word, that word (the hour's line is from before
	it, and it said "Ney's centre presses." beside a name that already read
	"holds"; on a small window the panel's own "Given here" may be scrolled
	out of sight)."""
	if i == _timeline.size() - 1 and _word_given_here() != "":
		return _word_given_here()
	if i < 0 or i >= _timeline.size():
		return ""                # (the review: a stop with no hour told has no line of its own)
	return str((_timeline[i] as Dictionary).get("said", ""))


func hand_refused(message: String) -> void:
	"""The game would not take the answer: the panel says why and can be pressed again."""
	if _panel != null:
		_panel.refuse(message)


func finish_with(data: Dictionary) -> void:
	"""The battle as it was applied, after his last word: it plays on from the
	hour he has watched to the day's end (and the pursuit, where one follows)."""
	stop()
	_data = data
	var rec = data.get("battlefield")
	_set_record(rec if rec is Dictionary else {})
	_after = _read_after()
	_after_now = 0
	_lay_words()
	_hand = "last"
	_now = {}
	_ended = false
	_ensure_panel()
	_panel.visible = true
	_panel.show_status("The battle goes on to its end.", _status_rows(maxi(_hours_seen - 1, -1)))
	_show_end(false)
	_playing = true
	_seq = create_tween()
	_seq.set_speed_scale(_speed())
	if _hours_seen == 0:
		_seq.tween_callback(_glide_to.bind(-1, 0.5))
		_seq.tween_interval(OPEN_HOLD_S if not _brief() else OPEN_HOLD_S * 0.5)
		_cue("drum_cadence")
	for i in range(_hours_seen, _timeline.size()):
		_seq.tween_callback(_begin_hour.bind(i))
		_seq.tween_interval(_hour_s())
	for k in _after.size():
		_seq.tween_callback(_begin_after.bind(k))
		_seq.tween_interval(_after_s())
	_seq.tween_interval(0.3)
	_seq.tween_callback(_finish)


func skip_round() -> void:
	"""A click while a round plays: the stop, at once."""
	if _hand != "round":
		return
	stop()
	_apply(_timeline.size() - 1)
	_at_stop()


func _ensure_panel() -> void:
	if _panel != null:
		return
	_panel = HandPanel.new()
	_panel.name = "Hand"
	add_child(_panel)
	_panel.setup(_host._font_voice if _host != null else null,
			_host._replay_face(false) if _host != null else null,
			_host._replay_face(true) if _host != null else null)
	_panel.act.connect(_on_panel_act)
	_panel.speed_asked.connect(_on_speed)
	_panel.visible = false


func _on_panel_act(body: Dictionary) -> void:
	hand_act.emit(body)


func _set_record(rec: Dictionary) -> void:
	"""Another record of the SAME battle (the card laid again; a round more):
	the blocks and the names on screen stay, what they read from changes — and
	the ENEMY's are laid when the first hour's record brings them (FUNB2-31:
	the card's record holds our army alone; his is told with the first hour,
	on the screen and in what the game sends)."""
	_rec = rec
	var timeline = _rec.get("timeline")
	_timeline = timeline if timeline is Array else []
	var info = _rec.get("blocks")
	_info = info if info is Dictionary else {}
	_lay_more()
	_read_turns()
	_track.hours = int(_rec.get("hours", 8))
	_track.ended_at = int((_timeline[_gave_way_at] as Dictionary).get("hour", 0)) if _gave_way_at >= 0 else 0


func _take_now() -> void:
	"""At a stop: the field as it stands after the words given there so far
	(the hour's own frame is from before them)."""
	var hand_rec = _rec.get("hand")
	var now = (hand_rec as Dictionary).get("now") if hand_rec is Dictionary else null
	_now = now if now is Dictionary else {}


func _play_round(from: int, to: int) -> void:
	stop()
	_playing = true
	_hand = "round"
	_now = {}
	_ended = false
	_panel.visible = true
	var line := "The battle goes on to its end."
	var last_hour: int = int((_timeline[to - 1] as Dictionary).get("hour", to))
	var stops = _hand_block.get("stops", [])
	if stops is Array:
		for h in stops:
			if int(h) == last_hour:
				line = "The battle goes on to the end of hour %d. It stops there for your word." % last_hour
	_panel.show_status(line, _status_rows(from - 1))
	_show_end(false)
	_seq = create_tween()
	_seq.set_speed_scale(_speed())
	if from == 0:
		# the enemy's line comes into sight as the day opens
		_seq.tween_callback(_glide_to.bind(-1, 0.5))
		_seq.tween_interval(OPEN_HOLD_S if not _brief() else OPEN_HOLD_S * 0.5)
		_cue("drum_cadence")
	for i in range(from, to):
		_seq.tween_callback(_begin_hour.bind(i))
		_seq.tween_interval(_hour_s())
	_seq.tween_interval(0.2)
	_seq.tween_callback(_at_stop)


func _at_stop() -> void:
	"""The round has played out: the day waits for his word."""
	_playing = false
	_hours_seen = _timeline.size()
	_hand = "stop"
	_take_now()
	_panel.visible = true
	_panel.show_stop(_hand_block)
	_show_end(false)
	stopped.emit()


func _own_part(part: String) -> String:
	"""A part of the line as the player names it (FUN-B4): the field names its
	parts in the attacker's frame, and a defender's own left is its right."""
	if _mirror and part in ["left", "right"]:
		return "right" if part == "left" else "left"
	return part


func _status_rows(i: int) -> Array:
	"""For the panel while hours play: each corps of the player's, the men it
	has left, where it stands and what its commander does at hour index `i`."""
	var out: Array = []
	var snap := _snapshot(i)
	var wings = _wings_at(i).get(_low)
	var rear := _rear_at(i)
	for corps in _corps_of(_low):
		var marshal := str(corps.get("name", ""))
		var men := 0
		var at := {}
		for id in corps.get("blocks", []):
			if not snap.has(id):
				continue
			var st: Array = snap[id]
			men += int(st[0])
			var where := str(st[2]) if int(st[1]) != BROKEN else REAR
			at[where] = int(at.get(where, 0)) + 1
		var place := ""
		var most := 0
		for where in ["centre", "left", "right", RESERVE, OFF, REAR]:
			if int(at.get(where, 0)) > most:
				most = int(at[where])
				place = str(where)
		var does := ""
		var across := false           # FUN-B3: he stands behind the enemy's line
		for id in corps.get("blocks", []):
			if rear.has(id):
				across = true
		# (the review: "across his road" was a figure of speech — say what it does)
		var closes: String = ": his road back is closed" if int(corps.get("closes", 0)) == 1 else ""
		if place in PARTS and across:
			does = "Behind the enemy's line" + closes
		elif place == RESERVE and across:
			does = "Held back behind the enemy's line" + closes
		elif place in PARTS:
			# (FUN-B4: in the player's own frame — a defender's left is the field's right)
			does = ("On the " + _own_part(place)) if place != "centre" else "In the centre"
			var row = (wings as Dictionary).get(place) if wings is Dictionary else null
			if row is Array and (row as Array).size() >= 2 and str((row as Array)[0]) == marshal \
					and STANCE_WORDS.has(str((row as Array)[1])):
				does += " — " + str(STANCE_WORDS[str((row as Array)[1])])
		elif place == RESERVE:
			does = "Held back"
		elif place == OFF:
			does = _coming_words(corps)        # FUN-B3: "Comes up on the right in the third hour"
		elif place == REAR:
			does = "Broken"
		var who: String = Utils.display_marshal_name(marshal)
		if str(corps.get("nature", "")) != "":
			who += " · " + str(corps.get("nature", ""))
		who += " · " + Utils.format_number(men) + " men"
		var gift := _gift_at(i, _low, corps)
		if gift != "":
			does += " · " + _gift_line(corps)      # the gift's name, and beside it what it does
		out.append({"who": who, "does": does})
	return out


func _glide_to(i: int, over: float) -> void:
	"""Every block and every name to where it stands at hour index `i`, over
	`over` seconds — no volley, no line of its own (the card laid again; the
	enemy's line coming into sight; a word's men marching at a stop)."""
	_retag(i)
	var spots := _spots(i)
	for id in _blocks:
		if not spots.has(id):
			continue
		var b: FieldBlock = _blocks[id]
		var s: Dictionary = spots[id]
		var tw := _child_tween()
		tw.set_parallel(true)
		tw.tween_property(b, "position", s["pos"], over).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
		tw.tween_property(b, "size", s["size"], over)
		tw.tween_property(b, "rotation", float(s["rot"]), over)
		tw.tween_property(b, "modulate:a", float(s["alpha"]), over)
		if int(s["mood"]) != b.mood:
			b.set_mood(int(s["mood"]))
	_place_tags(spots, over)


func _gui_input(event: InputEvent) -> void:
	"""At a stop, when a word asks for its wing: a click on that third of the
	field names it (the buttons under the field do the same)."""
	if _hand != "stop" or _panel == null or not _panel.is_asking_wing():
		return
	if not (event is InputEventMouseButton) or not event.pressed \
			or (event as InputEventMouseButton).button_index != MOUSE_BUTTON_LEFT:
		return
	var at: Vector2 = (event as InputEventMouseButton).position
	if not _sheet_rect.has_point(at):
		return
	var third: int = clampi(int((at.x - _sheet_rect.position.x) / maxf(_sheet_rect.size.x / 3.0, 1.0)), 0, 2)
	if _panel.pick_part(str(_screen_parts()[third])):
		accept_event()


# ─────────────────────────────────────────────────────────────────────────────
# Built once
# ─────────────────────────────────────────────────────────────────────────────

func _build() -> void:
	_built = true
	mouse_filter = Control.MOUSE_FILTER_PASS
	# FUNB1-6: the desk under the sheet covers the WHOLE window — it and the field
	# are sized by `_layout`, to the view, every time. (Anchored full-rect and
	# never sized, both stood at nothing: in the real game the log, the bars and
	# the map showed round the field, the battle's report readable beside it.)
	_backdrop = ColorRect.new()
	_backdrop.color = BACKDROP
	_backdrop.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_backdrop)
	_sheet = Sheet.new()
	_sheet.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_sheet)
	for part in PARTS:
		_feature_labels[part] = _label(self, "", &"Caption", Color(0.16, 0.11, 0.06, 0.85), true)
	_units = Node2D.new()
	add_child(_units)
	_fx = Node2D.new()
	add_child(_fx)
	_title = _label(self, "", &"TableauPlate", BRASS, false, true)
	_clock = _label(self, "", &"Lead", BONE)
	_track = Track.new()
	_track.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_track)
	_side_low = _label(self, "", &"Caption", BRASS)
	_side_high = _label(self, "", &"Caption", BRASS)
	_lost_low = _label(self, "0", &"TableauOdometer", CRIMSON, false, true)
	_lost_high = _label(self, "0", &"TableauOdometer", CRIMSON, false, true)
	_lost_high.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_flag_low = _flag_rect()
	_flag_high = _flag_rect()
	_roll_low = _label(self, "", &"TableauPlate", BONE, false, true)
	_roll_high = _label(self, "", &"TableauPlate", BONE, false, true)
	_men_low = _label(self, "", &"Caption", BONE)
	_men_high = _label(self, "", &"Caption", BONE)
	_absent_low = _label(self, "", &"Caption", ROSE)
	_absent_high = _label(self, "", &"Caption", ROSE)
	for l in [_absent_low, _absent_high, _men_low, _men_high]:
		(l as Label).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_said = _label(self, "", &"Lead", Utils.UI_GOLD, true)
	_said.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_said.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_banner_plate = ColorRect.new()
	_banner_plate.color = Color(0.05, 0.04, 0.03, 0.78)
	_banner_plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_banner_plate)
	_banner = _label(self, "", &"TableauBanner", Utils.UI_GOLD, false, true)
	_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_verdict = RichTextLabel.new()
	_verdict.bbcode_enabled = true
	_verdict.fit_content = false
	_verdict.scroll_active = false
	_verdict.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_verdict.theme_type_variation = &"BodyLargeRich"
	if _host != null and _host._font_voice != null:
		_verdict.add_theme_font_override("normal_font", _host._font_voice)
		_verdict.add_theme_font_override("italics_font", _host._font_voice)
	add_child(_verdict)
	_btn_close = Button.new()
	_btn_close.text = "Close"
	_btn_close.theme_type_variation = &"PrimaryButton"
	_btn_close.custom_minimum_size = Vector2(110, 34)
	_btn_close.pressed.connect(_on_close)
	add_child(_btn_close)
	_btn_replay = Button.new()
	_btn_replay.text = "Replay"
	_btn_replay.custom_minimum_size = Vector2(110, 34)
	_btn_replay.add_theme_color_override("font_color", Utils.UI_GOLD)
	_btn_replay.add_theme_color_override("font_hover_color", Utils.UI_GOLD)
	if _host != null:
		_btn_replay.add_theme_stylebox_override("normal", _host._replay_face(false))
		_btn_replay.add_theme_stylebox_override("hover", _host._replay_face(true))
	_btn_replay.pressed.connect(_on_replay)
	add_child(_btn_replay)
	_btn_speed = Button.new()
	_btn_speed.custom_minimum_size = Vector2(110, 34)
	_btn_speed.tooltip_text = "How fast the battle plays: ×1 or ×2."
	_btn_speed.pressed.connect(_on_speed)
	add_child(_btn_speed)
	_skip_hint = _label(self, "click anywhere to skip ▸", &"Caption", Utils.toned(Utils.UI_TEXT_DIM))


func _label(parent: Node, text: String, variation: StringName, color: Color,
		voice := false, engraved := false) -> Label:
	var l := Label.new()
	l.text = text
	l.theme_type_variation = variation
	l.add_theme_color_override("font_color", color)
	if _host != null:
		if voice and _host._font_voice != null:
			l.add_theme_font_override("font", _host._font_voice)
		elif engraved and _host._font_engraved != null:
			l.add_theme_font_override("font", _host._font_engraved)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(l)
	return l


func _flag_rect() -> TextureRect:
	var t := TextureRect.new()
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(t)
	return t


# ─────────────────────────────────────────────────────────────────────────────
# Laid for each battle
# ─────────────────────────────────────────────────────────────────────────────

func _lay() -> void:
	for id in _blocks:
		(_blocks[id] as Node).queue_free()
	_blocks.clear()
	for key in _tags:
		((_tags[key] as Dictionary)["box"] as Node).queue_free()
	_tags.clear()
	for key in _marks:                # FUN-B3: the marks at the edges, laid afresh for each battle
		(_marks[key] as Node).queue_free()
	_marks.clear()
	_last_x.clear()
	var info = _rec.get("blocks")
	_info = info if info is Dictionary else {}
	_lay_more()
	_read_turns()
	_lay_words()


func _lay_more() -> void:
	"""A block on the field for every block of the record that has none yet,
	and a name for every corps that has none: all of them when a battle is
	laid — and, in a battle that waited on its card, the enemy's when the first
	hour's record brings them (FUNB2-31). A block that comes onto a field
	already standing starts off it, unseen; the hour's own move brings it in."""
	var standing: bool = not _blocks.is_empty() and _sheet_rect.size.x > 1.0
	_order = _info.keys()
	_order.sort_custom(func(a, b):
		var sa := str(a)
		var sb := str(b)
		if sa.substr(0, 1) != sb.substr(0, 1):
			return sa < sb
		return int(sa.substr(1)) < int(sb.substr(1)))
	var nations := {}
	var flag_block := {}      # the first block of each corps flies its colours
	for side in ["attacker", "defender"]:
		for corps in _corps_of(str(side)):
			var key: String = str(side) + "|" + str(corps.get("name", ""))
			nations[key] = str(corps.get("nation", ""))
			var ids = corps.get("blocks", [])
			if ids is Array and not (ids as Array).is_empty():
				flag_block[str((ids as Array)[0])] = true
			if not _tags.has(key):
				_tags[key] = _tag(str(corps.get("name", "")), str(corps.get("nature", "")),
						bool(corps.get("sovereign", false)))
	for id in _order:
		if _blocks.has(id):
			continue
		var row: Dictionary = _info[id]
		var b := FieldBlock.new()
		b.arm = str(row.get("arm", "infantry"))
		b.faces_up = str(row.get("side", "")) == _low
		var nation := str(nations.get(str(row.get("side", "")) + "|" + str(row.get("corps", "")), ""))
		b.color = Utils.NATION_COLORS.get(nation, Utils.UI_NEUTRAL_FIGURE)
		if flag_block.has(str(id)):
			var path := Utils.nation_flag_path(nation)
			if path != "" and ResourceLoader.exists(path):
				b.flag = load(path)
		_units.add_child(b)
		_blocks[id] = b
		if standing:
			b.position = _entry(str(row.get("side", "")), _corps_row(id))     # FUN-B3: at its road's edge
			b.size = _block_size(int(row.get("men", 0)), int(row.get("men", 1)), false,
					_sheet_rect.size.x / 3.0)
			b.modulate.a = 0.0
			b.flag_h = _block_size(1, 1, true, 1.0).y


func _read_turns() -> void:
	"""Off the record's hours: which blocks have turned onto a flank by each
	hour, and the hour an army gave way."""
	_flank.clear()
	_gave_way_at = -1
	var turned := {}
	for i in _timeline.size():
		var before := _snapshot(i - 1)
		for e in (_timeline[i] as Dictionary).get("events", []):
			if not (e is Dictionary):
				continue
			if str(e.get("t", "")) == "wheel":
				var id := str(e.get("block", ""))
				if before.has(id):
					turned[id] = str((before[id] as Array)[2])
			elif str(e.get("t", "")) == "give_way" and _gave_way_at < 0:
				_gave_way_at = i
		_flank.append(turned.duplicate())


func _lay_words() -> void:
	"""The ground, the battle's name, each side's roll — off the payload."""
	var features = (_rec.get("ground", {}) as Dictionary).get("features", {})
	var shown: Array = []
	for part in _screen_parts():
		shown.append(str((features as Dictionary).get(part, "")) if features is Dictionary else "")
	_sheet.tex = _plate()
	_sheet.features = shown
	_sheet.defender_high = _low == "attacker"
	_sheet.queue_redraw()
	for part in PARTS:
		(_feature_labels[part] as Label).text = str(FEATURE_WORDS.get(
				str((features as Dictionary).get(part, "")), "")) if features is Dictionary else ""
	_title.text = str(_data.get("battle_name", "")).to_upper()
	_track.hours = int(_rec.get("hours", 8))
	_track.ended_at = int((_timeline[_gave_way_at] as Dictionary).get("hour", 0)) if _gave_way_at >= 0 else 0
	var nation_of := {"attacker": str(_data.get("attacker_nation", "")),
			"defender": str(_data.get("defender_nation", ""))}
	for pair in [[_low, _side_low, _roll_low, _flag_low, _absent_low, _men_low],
			[_other(_low), _side_high, _roll_high, _flag_high, _absent_high, _men_high]]:
		var nation: String = str(nation_of[str(pair[0])])
		var shown_nation: String = Utils.display_nation_name(nation)
		(pair[1] as Label).text = shown_nation.to_upper() + " LOSSES"
		(pair[2] as Label).text = shown_nation.to_upper()
		var flag_path := Utils.nation_flag_path(nation)
		(pair[3] as TextureRect).texture = load(flag_path) if flag_path != "" \
				and ResourceLoader.exists(flag_path) else null
		(pair[4] as Label).text = _absent_text(str(pair[0]))
		var block = _data.get(str(pair[0]))
		var men: int = int((block as Dictionary).get("committed_total", 0)) if block is Dictionary else 0
		# FUN-B3: the men who stood on the field — and every corps whole beside them,
		# where only a part of one came
		var marched: int = int((block as Dictionary).get("marched_total", 0)) if block is Dictionary else 0
		(pair[5] as Label).text = ((Utils.format_number(men) + " men")
				+ (("\nof " + Utils.format_number(marched) + " in their corps") if marched > men else "")) \
				if men > 0 else ""
	_btn_speed.text = "Speed ×2" if _speed() > 1.0 else "Speed ×1"


func _tag(marshal: String, nature: String, sovereign: bool) -> Dictionary:
	"""A corps' commander on the field: his face in its locket, his name and nature."""
	var box := Control.new()
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.visible = false          # not drawn until it is placed (`_place_tags`)
	add_child(box)
	# FUNB1-7: a locket is given its size before it is ever drawn (one drawn at
	# no size shapes its monogram at a font size of nothing: the engine's
	# "p_size <= 0" line, once a battle)
	var locket := PortraitLocket.new()
	box.add_child(locket)
	locket.setup(marshal, TAG_DIAMETER, false, sovereign)
	var words: String = Utils.display_marshal_name(marshal) + (" · " + nature if nature != "" else "")
	var l := _label(box, words, &"Caption", BONE)
	l.add_theme_color_override("font_outline_color", Color(0.05, 0.04, 0.03, 0.95))
	l.add_theme_constant_override("outline_size", 4)
	return {"box": box, "locket": locket, "label": l, "marshal": marshal, "sovereign": sovereign,
			"words": words, "dead": false, "diameter": TAG_DIAMETER}


func _wings_at(i: int) -> Dictionary:
	"""FUN-B2: who commands each contested part and what he does there, at hour
	index `i` — at a stop, as he will fight the next hour (the words given)."""
	if i < 0 or _timeline.is_empty():
		return {}
	if not _now.is_empty() and i >= _timeline.size() - 1 and _now.get("wings") is Dictionary:
		return _now["wings"]
	var wings = (_timeline[mini(i, _timeline.size() - 1)] as Dictionary).get("wings")
	return wings if wings is Dictionary else {}


func _doing_at(i: int, side: String, part: String) -> String:
	"""What the commander of a side's part does at hour index `i`: "press",
	"hold", "back" — or "" (he fights it evenly, or no one stands there)."""
	var mine = _wings_at(i).get(side)
	var row = (mine as Dictionary).get(part) if mine is Dictionary else null
	if row is Array and (row as Array).size() >= 2 and STANCE.has(str((row as Array)[1])):
		return str((row as Array)[1])
	return ""


func _stance(side: String, doing: String) -> float:
	"""How far a wing's line stands from its place by what its commander does,
	in pixels down the screen: a pressing wing closes on the enemy."""
	if doing == "":
		return 0.0
	var toward: float = -1.0 if side == _low else 1.0
	return toward * float(STANCE[doing]) * _sheet_rect.size.y


func _retag(i: int) -> void:
	"""Each commander's name with what he does at hour index `i` beside it
	("Ney · Bold · presses") — and the box sized to the words."""
	var wings := _wings_at(i)
	for key in _tags:
		var tag: Dictionary = _tags[key]
		var side: String = str(key).get_slice("|", 0)
		var marshal: String = str(tag["marshal"])
		var doing := ""
		var mine = wings.get(side)
		if mine is Dictionary:
			for part in ["centre", "left", "right"]:
				var row = (mine as Dictionary).get(part)
				if row is Array and (row as Array).size() >= 2 and str((row as Array)[0]) == marshal \
						and STANCE_WORDS.has(str((row as Array)[1])):
					doing = str(STANCE_WORDS[str((row as Array)[1])])
					break
		var words: String = str(tag["words"]) + (" · " + doing if doing != "" else "")
		# FUN-B3: his gift, by its name, in the hours it tells
		var gift := ""
		var gift_says := ""
		for corps in _corps_of(side):
			if str(corps.get("name", "")) == marshal:
				gift = _gift_at(i, side, corps)
				gift_says = _gift_line(corps) if gift != "" else ""
				break
		tag["plain"] = words
		tag["gift"] = gift
		# (the review) the gift's name stands by his own; what it does, in plain
		# words, is on the panel's row — and here on the name itself, at the pointer
		(tag["box"] as Control).tooltip_text = gift_says
		(tag["label"] as Label).tooltip_text = gift_says
		(tag["label"] as Label).mouse_filter = Control.MOUSE_FILTER_PASS if gift_says != "" \
				else Control.MOUSE_FILTER_IGNORE
		if gift != "":
			words += " · " + gift
		var l: Label = tag["label"]
		if l.text != words:
			l.text = words
	_size_tags()


func _size_tags() -> void:
	"""Each commander's locket and name, sized to the sheet and to the words."""
	var d: float = clampf(_sheet_rect.size.y * 0.085, 26.0, 52.0)
	for key in _tags:
		var tag: Dictionary = _tags[key]
		if not is_equal_approx(float(tag["diameter"]), d):
			var old: PortraitLocket = tag["locket"]
			var box: Control = tag["box"]
			old.queue_free()
			var locket := PortraitLocket.new()
			box.add_child(locket)
			box.move_child(locket, 0)
			locket.setup(str(tag["marshal"]), d, false, bool(tag["sovereign"]))
			tag["locket"] = locket
			tag["diameter"] = d
			tag["dead"] = false
		var l: Label = tag["label"]
		l.reset_size()
		l.position = Vector2(d + 4.0, d / 2.0 - l.size.y / 2.0)
		(tag["box"] as Control).size = Vector2(d + 4.0 + l.size.x, d)


func _absent_text(side: String) -> String:
	"""The corps that did not come, and why — the payload's own words."""
	var block = _data.get(side)
	if not (block is Dictionary):
		return ""
	var lines: PackedStringArray = []
	for c in (block as Dictionary).get("contingents", []):
		if not (c is Dictionary) or not (str(c.get("status", "")) in ABSENT_STATUSES):
			continue
		var line := "%s — %s" % [Utils.display_marshal_name(str(c.get("name", ""))),
				str(c.get("absence_reason", "did not march"))]
		var grudge := str(c.get("grudge", ""))
		if grudge != "" and grudge != "<null>":
			line += " " + grudge
		lines.append(line)
	# FUN-B3 (the review): a corps the day ended before its hour never stood on the field
	if _record_is_final():
		for corps in _corps_of(side):
			if int(corps.get("off", 0)) == 1:
				lines.append("%s — the day ended before he came up"
						% Utils.display_marshal_name(str(corps.get("name", ""))))
	if lines.is_empty():
		return ""
	return "Did not come:\n" + "\n".join(lines)


func _corps_of(side: String) -> Array:
	var sides = _rec.get("sides")
	if not (sides is Dictionary):
		return []
	var row = (sides as Dictionary).get(side)
	if not (row is Dictionary):
		return []
	var corps = (row as Dictionary).get("corps")
	return corps if corps is Array else []


func _other(side: String) -> String:
	return "defender" if side == "attacker" else "attacker"


func _plate() -> Texture2D:
	"""The survey the old table lays for this province's ground (`BattleActs.Ground`)."""
	var ground = _rec.get("ground")
	if not (ground is Dictionary):
		return null
	var kind := str((ground as Dictionary).get("kind", ""))
	var names: Array = BattleActs.Ground.PLATES.get(kind, [])
	if BattleActs.Ground.SIDED.has(kind):
		var features = (ground as Dictionary).get("features", {})
		var half := "right"
		if features is Dictionary:
			for part in PARTS:
				if SIDED_FEATURES.has(str((features as Dictionary).get(part, ""))):
					half = "left" if _screen_parts().find(part) == 0 else "right"
		names = BattleActs.Ground.SIDED[kind][half]
	if names.is_empty():
		return null
	var pick := RandomNumberGenerator.new()
	pick.seed = (kind + "|" + str(_data.get("region", ""))).hash()
	var path: String = BattleActs.Ground.PLATE_DIR + str(names[pick.randi() % names.size()]) + ".jpg"
	return load(path) if ResourceLoader.exists(path) else null


# ─────────────────────────────────────────────────────────────────────────────
# Where everything stands
# ─────────────────────────────────────────────────────────────────────────────

func _view() -> Vector2:
	return get_viewport().get_visible_rect().size if is_inside_tree() else Vector2(1600.0, 900.0)


func _layout() -> void:
	"""Everything's place for this view. The head and the foot take what their
	words need; the sheet has the rest, cropped to the field's shape. At the
	day's end the field keeps a fair share of the window: the banner stands on
	it only where it covers nothing (else it takes the battle's name's place at
	the head), and the words under it keep the most telling lines when the room
	is short."""
	var view: Vector2 = _view()
	# the field and the desk under it are the window's whole size, whatever the
	# parent's anchors made of them (FUNB1-6)
	position = Vector2.ZERO
	size = view
	_backdrop.position = Vector2.ZERO
	_backdrop.size = view
	var pad: float = clampf(view.x * 0.01, 8.0, 24.0)
	for l in [_title, _clock, _side_low, _side_high, _lost_low, _lost_high, _banner]:
		(l as Label).reset_size()
	# the head: our losses left, the battle and its hours in the middle, theirs right
	var pip_h: float = clampf(view.y * 0.014, 8.0, 12.0)
	# FUNB1-9: on a small window the banner takes the battle's name's place
	var crowned: bool = _ended and _banner_in_row
	var head: Label = _banner if crowned else _title
	_title.visible = not crowned
	_banner_plate.visible = _ended and not _banner_in_row
	var top_h: float = maxf(4.0 + head.size.y - 3.0 + _clock.size.y + pip_h + 6.0,
			4.0 + _side_low.size.y - 4.0 + _lost_low.size.y + 2.0)
	var banner_row := 0.0
	# FUN-B2: where the panel stands, and what is left of the window's width for the field
	var hand_up: bool = _hand != "" and not _ended and _panel != null
	var beside: bool = hand_up and view.x >= HAND_BESIDE_MIN_W and view.x >= view.y * HAND_BESIDE_ASPECT
	# (a third of a wide window, up to 1,000: at 5120x1440 / 1.8 that is wide enough
	# for the card's whole rows — each place's line beside its buttons)
	var beside_w: float = clampf(view.x * 0.34, 640.0, 1000.0) if beside else 0.0
	var field_w: float = view.x - 2.0 * pad - ((beside_w + pad) if beside else 0.0)
	var folded: bool = hand_up and not beside       # the bottom row stands on the panel
	_mid_x = pad + field_w / 2.0
	# the foot: the hour's line and the buttons; at the day's end, its words between them
	var said_w: float = minf(field_w, 1200.0)
	# FUNB1-22: while the day plays, the line's room is the room of the LONGEST
	# line it will say (measured here; the hour's own line is put back) — a
	# second line of words on a narrow window ran into the buttons under it
	var said_now: String = _said.text
	if not _ended:
		_said.text = _longest_line()
	_said.size = Vector2(said_w, 0.0)
	_said.reset_size()
	_said.size.x = said_w
	var said_h: float = maxf(_said.size.y, 24.0)
	if not _ended:
		_said.text = said_now
		_said.size = Vector2(said_w, said_h)
	var verdict_w: float = minf(field_w, 1500.0)
	var verdict_h := 0.0
	var foot_fixed: float = 6.0 + said_h + ((maxf(pad, 10.0) * 0.5) if folded else (34.0 + maxf(pad, 10.0))) + 4.0
	if _ended:
		var keep: float = maxf(view.y * MIN_SHEET_SHARE, MIN_SHEET_H)
		verdict_h = _fit_verdict(verdict_w, maxf(view.y - top_h - banner_row - keep - foot_fixed - 4.0, 0.0))
	# FUN-B2: while the battle is the player's, the panel has its room — the most
	# its faces have asked so far, so the field does not change size between the
	# card, a round and a stop (the panel scrolls inside it where the window is
	# too small for it and the field's fair share)
	var hand_w: float = beside_w if beside else minf(field_w, HAND_MAX_W)
	var hand_h := 0.0
	if hand_up:
		var most: float = view.y - top_h - maxf(pad, 10.0)
		if not beside:
			var keep_field: float = maxf(view.y * MIN_SHEET_SHARE, HAND_MIN_SHEET_H)
			most = maxf(view.y - top_h - banner_row - keep_field - foot_fixed - HAND_GAP, 96.0)
		_panel.set_tools(_btn_speed.text if folded else "", "click anywhere to skip ▸" if folded else "")
		_panel.fit(hand_w, most)
		var hand_want: float = minf(float(_panel.wanted_height(hand_w)), most)
		_hand_room = minf(maxf(_hand_room, hand_want), most)
		hand_h = 0.0 if beside else (_hand_room + HAND_GAP)
	var foot_h: float = foot_fixed + ((verdict_h + 4.0) if _ended else 0.0) + hand_h
	var area := Rect2(pad, top_h + banner_row, field_w,
			maxf(view.y - top_h - banner_row - foot_h, 80.0))
	var sheet_w: float = minf(area.size.x, area.size.y * SHEET_MAX_ASPECT)
	_sheet_rect = Rect2(area.position.x + (area.size.x - sheet_w) / 2.0, area.position.y,
			sheet_w, area.size.y)
	_side_w = (area.size.x - sheet_w) / 2.0
	_sheet.position = _sheet_rect.position
	_sheet.size = _sheet_rect.size
	_sheet.queue_redraw()
	for part in PARTS:
		var word: Label = _feature_labels[part]
		word.reset_size()
		var span := _part_span(part)
		word.position = Vector2((span.x + span.y) / 2.0 - word.size.x / 2.0,
				_sheet_rect.position.y + _sheet_rect.size.y * 0.5 - word.size.y / 2.0)
	# the head's middle, and the two sides clear of it: at the sheet's edges
	# where there is room, further out where the battle's name would lie over them
	var track_w: float = clampf(view.x * 0.16, 150.0, 300.0)
	var middle: float = maxf(head.size.x, maxf(_clock.size.x, track_w)) / 2.0 + 14.0
	_title.position = Vector2(_mid_x - _title.size.x / 2.0, 4.0)
	_clock.position = Vector2(_mid_x - _clock.size.x / 2.0, 4.0 + head.size.y - 3.0)
	_track.size = Vector2(track_w, pip_h)
	_track.position = Vector2(_mid_x - track_w / 2.0, _clock.position.y + _clock.size.y)
	_track.queue_redraw()
	var low_w: float = maxf(_side_low.size.x, _lost_low.size.x)
	var low_x: float = maxf(minf(_sheet_rect.position.x, _mid_x - middle - low_w), pad)
	_side_low.position = Vector2(low_x, 4.0)
	_lost_low.position = Vector2(low_x, 4.0 + _side_low.size.y - 4.0)
	var high_room: float = maxf(_side_high.size.x, _lost_high.size.x)
	var high_end: float = minf(maxf(_sheet_rect.end.x, _mid_x + middle + high_room), pad + field_w)
	_side_high.position = Vector2(high_end - _side_high.size.x, 4.0)
	# the figure is set to the right in a box that does not move as it counts —
	# as wide as the room beside the battle's name allows
	_lost_high.size = Vector2(clampf(high_end - (_mid_x + middle), _lost_high.size.x, 220.0),
			_lost_high.size.y)
	_lost_high.position = Vector2(high_end - _lost_high.size.x, 4.0 + _side_high.size.y - 4.0)
	# the margins, where the screen is wide enough to have them: each side's roll
	var rolls: bool = _side_w >= ROLL_MIN_W
	var compact_absent := ""
	for pair in [[_roll_low, _flag_low, _absent_low, _sheet_rect.position.x - _side_w + 6.0, _men_low],
			[_roll_high, _flag_high, _absent_high, _sheet_rect.end.x + 10.0, _men_high]]:
		var roll: Label = pair[0]
		var flag: TextureRect = pair[1]
		var absent: Label = pair[2]
		var men: Label = pair[4]
		roll.visible = rolls
		flag.visible = rolls and flag.texture != null
		absent.visible = rolls and absent.text != ""
		men.visible = rolls and men.text != ""
		if not rolls:
			continue
		var x: float = float(pair[3])
		var w: float = _side_w - 16.0
		var flag_w: float = clampf(w * 0.42, 60.0, 130.0)
		flag.size = Vector2(flag_w, flag_w * 0.66)
		flag.position = Vector2(x, _sheet_rect.position.y + 4.0)
		roll.reset_size()
		roll.position = Vector2(x, flag.position.y + flag.size.y + 6.0)
		men.size = Vector2(w, 0.0)          # (the review) its second line wraps inside the margin
		men.reset_size()
		men.size.x = w
		men.position = Vector2(x, roll.position.y + roll.size.y)
		absent.size = Vector2(w, 0.0)
		absent.reset_size()
		absent.size.x = w
		absent.position = Vector2(x, men.position.y + men.size.y + 14.0)
	if not rolls:
		compact_absent = _absent_low.text.replace("\n", "  ·  ").replace("Did not come:  ·  ", "Did not come: ")
	var foot_y: float = _sheet_rect.end.y + 6.0
	_said.position = Vector2(_mid_x - said_w / 2.0, foot_y)
	_verdict.position = Vector2(_mid_x - verdict_w / 2.0, foot_y + said_h + 2.0)
	_verdict.size = Vector2(verdict_w, maxf(verdict_h, 20.0))
	var buttons_y: float = view.y - 34.0 - maxf(pad, 10.0)
	_btn_close.position = Vector2(_sheet_rect.end.x - 110.0, buttons_y)
	_btn_replay.position = Vector2(_sheet_rect.end.x - 230.0, buttons_y)
	_btn_speed.position = Vector2(_sheet_rect.position.x, buttons_y)
	_btn_speed.visible = not folded
	if folded:
		_skip_hint.visible = false
	_skip_hint.text = "click anywhere to skip ▸" + (("      " + compact_absent) if compact_absent != "" else "")
	_skip_hint.reset_size()
	_skip_hint.position = Vector2(_sheet_rect.position.x + 122.0,
			buttons_y + 17.0 - _skip_hint.size.y / 2.0)
	# the banner: at the head in the battle's name's place, or on the ground the
	# beaten army left (the middle, when neither broke)
	if _banner_in_row:
		_banner.position = Vector2(_mid_x - _banner.size.x / 2.0, 4.0)
	else:
		var beaten := str(_rec.get("gave_way", ""))
		var banner_at: float = 0.5
		if beaten != "":
			banner_at = 0.72 if beaten != _low else 0.28
		_banner.position = Vector2(_mid_x - _banner.size.x / 2.0,
				_sheet_rect.position.y + _sheet_rect.size.y * banner_at - _banner.size.y / 2.0)
	_banner_plate.position = _banner.position - Vector2(26.0, 8.0)
	_banner_plate.size = _banner.size + Vector2(52.0, 16.0)
	# FUN-B2: the card and the stops — beside the field, or under the hour's line.
	# One plate, one place, one size from the card to the last word: only what
	# stands on it changes.
	if _panel != null:
		_panel.visible = hand_up
		if hand_up and beside:
			_panel.place(Rect2(pad + field_w + pad, area.position.y, hand_w, _hand_room))
		elif hand_up:
			_panel.place(Rect2(_mid_x - hand_w / 2.0, foot_y + said_h + HAND_GAP, hand_w, _hand_room))
	# each commander's locket, sized to the sheet
	_size_tags()


func _fit_verdict(verdict_w: float, room: float) -> float:
	"""As many of the end's words as the room under the field holds — the
	game's own reasons first, then Berthier's reading, then the enemy's voice
	(`_tiers`). Shown in the order they are read: Berthier, the enemy, why."""
	for k in range(_tiers.size(), -1, -1):
		var shown: PackedStringArray = []
		for j in range(1, k):
			if str(_tiers[j]) != "":
				shown.append(str(_tiers[j]))
		if k >= 1 and str(_tiers[0]) != "":
			shown.append(str(_tiers[0]))
		_verdict.text = "\n".join(shown)
		_verdict.size = Vector2(verdict_w, 0.0)
		var h: float = float(_verdict.get_content_height()) if k > 0 else 0.0
		# the game's own reasons are never let go: where even they do not fit,
		# the field gives them the room (down to its floor)
		if h <= room or k == 0 or (k == 1 and str(_tiers[0]) != ""):
			_tiers_shown = k
			return h
	return 0.0


func _banner_covers_the_field() -> bool:
	"""Would the banner, standing on the field, lie over a commander's name or a
	standing block — or run past the sheet?"""
	var r := Rect2(_banner_plate.position, _banner_plate.size)
	if not _sheet_rect.encloses(r):
		return true
	for key in _tags:
		var box: Control = (_tags[key] as Dictionary)["box"]
		if box.visible and r.intersects(Rect2(box.position, box.size)):
			return true
	for id in _blocks:
		var b: FieldBlock = _blocks[id]
		if b.modulate.a <= 0.01 or b.mood == BROKEN:
			continue
		var half := Vector2(absf(cos(b.rotation)) * b.size.x + absf(sin(b.rotation)) * b.size.y,
				absf(sin(b.rotation)) * b.size.x + absf(cos(b.rotation)) * b.size.y) * 0.5
		# its colours rise over it
		if r.intersects(Rect2(b.position - half - Vector2(0.0, b.flag_h * (POLE + 1.0)),
				half * 2.0 + Vector2(0.0, b.flag_h * (POLE + 1.0)))):
			return true
	return false


func _screen_parts() -> Array:
	"""The parts as they lie on screen, left to right."""
	return ["right", "centre", "left"] if _mirror else PARTS


func _part_span(part: String) -> Vector2:
	var i: int = maxi(_screen_parts().find(part), 0)
	var w: float = _sheet_rect.size.x / 3.0
	return Vector2(_sheet_rect.position.x + w * i, _sheet_rect.position.x + w * (i + 1))


func _depth_y(side: String, depth: String, push: int) -> float:
	var share: float = LINE_AT
	match depth:
		"reserve":
			share = RESERVE_AT
		"rear":
			share = REAR_AT
		"off":
			share = -0.16
	if side == _low:
		share = 1.0 - share
	var y: float = _sheet_rect.position.y + _sheet_rect.size.y * share
	if depth == "line":
		# ground gained by the attacker moves BOTH lines toward the defender's side
		var toward: float = -1.0 if _low == "attacker" else 1.0
		y += toward * float(push) / 100.0 * _sheet_rect.size.y * GROUND_GIVEN
	return y


# ─────────────────────────────────────────────────────────────────────────────
# FUN-B3 — the roads onto the field (`battle_field.py` law 12)
# ─────────────────────────────────────────────────────────────────────────────

func _behind_y(i: int, his: String, part: String) -> float:
	"""Where a corps that came up BEHIND `his` line stands in a part — midway
	between that line as it stands this hour (the ground given, the wing's own
	stance) and his reserve behind it. (The review: a fixed row lay over a line
	that had been pushed back.)"""
	var line_y: float = _depth_y(his, "line", _push_at(i, part)) + _stance(his, _doing_at(i, his, part))
	return (line_y + _depth_y(his, "reserve", 0)) / 2.0


func _record_is_final() -> bool:
	"""Is this the record of a day fought to its end — never a card's, never a
	stop's?"""
	if _timeline.is_empty():
		return false
	var hand = _rec.get("hand")
	if hand is Dictionary:
		return int((hand as Dictionary).get("halted", 0)) == 0 \
				and int((hand as Dictionary).get("at_card", 0)) == 0
	return true


func _day_over_at(i: int) -> bool:
	"""Has the day ended by hour index `i`? An army has given way, or it is the
	last hour of a day fought to its end."""
	if _gave_way_at >= 0 and i >= _gave_way_at:
		return true
	return _record_is_final() and i >= _timeline.size() - 1


func _called(corps: Dictionary) -> String:
	"""How a corps of ours is called: the man by his name; "the Guard"; "Murat's
	horse"; "Senarmont's guns" (the game's own `battle_field._called`)."""
	var who: String = Utils.display_marshal_name(str(corps.get("name", "")))
	if bool(corps.get("lead", false)):
		return who
	if bool(corps.get("sovereign", false)):
		return "the Guard"
	match str(corps.get("arm", "")):
		"cavalry":
			return who + "'s horse"
		"artillery":
			return who + "'s guns"
	return who


func _gift_line(corps: Dictionary) -> String:
	"""A gift's name with what it does, in plain words ("Roland of the Army: he
	marches to the sound of the guns, and comes up sooner.")."""
	var gift = corps.get("gift")
	if not (gift is Dictionary):
		return ""
	var says := str((gift as Dictionary).get("says", ""))
	return str((gift as Dictionary).get("name", "")) + ((": " + says) if says != "" else "")


func _corps_row(id) -> Dictionary:
	"""The corps a block belongs to, as the record names it ({} when it does not)."""
	var row = _info.get(id)
	if not (row is Dictionary):
		return {}
	for corps in _corps_of(str((row as Dictionary).get("side", ""))):
		if str(corps.get("name", "")) == str((row as Dictionary).get("corps", "")):
			return corps
	return {}


func _road_edge(side: String, corps: Dictionary) -> String:
	"""The edge of the sheet a corps comes onto the field by, off the road its
	row carries: "left" or "right" as they lie on screen, "back" (behind its own
	line — and every corps with no road), "front" (behind the enemy's)."""
	var road := str(corps.get("road", ""))
	if road == "left" or road == "right":
		# a road is in its side's own frame; the parts are the attacker's
		var part: String = road if side == "attacker" else ("right" if road == "left" else "left")
		return "left" if _screen_parts().find(part) == 0 else "right"
	if road == "behind":
		return "front"            # behind the enemy's line — the horse and the Guard held back there too
	return "back"


func _entry(side: String, corps: Dictionary, size: Vector2 = Vector2.ZERO) -> Vector2:
	"""Where a block that has not yet come waits, unseen: at the edge its road
	comes in by, wholly inside the sheet (the review: it stood half outside it,
	and popped in) — so the hour that brings it on marches it in from there."""
	var held_back: bool = str(corps.get("seat", "")) == RESERVE
	var y: float = _depth_y(side, "reserve" if held_back else "line", 0)
	var in_x: float = size.x / 2.0 + 2.0
	var in_y: float = size.y / 2.0 + 2.0
	match _road_edge(side, corps):
		"left":
			return Vector2(_sheet_rect.position.x + in_x, y)
		"right":
			return Vector2(_sheet_rect.end.x - in_x, y)
		"front":
			return Vector2(_sheet_rect.get_center().x, _edge_y(_other(side), in_y))
	if str(corps.get("road", "")) == "":
		return Vector2(_sheet_rect.get_center().x, _depth_y(side, "off", 0))     # no road: as FUN-B1 laid it
	return Vector2(_sheet_rect.get_center().x, _edge_y(side, in_y))


func _edge_y(side: String, inset: float = 2.0) -> float:
	"""The sheet's edge behind a side's line, this far inside it."""
	return (_sheet_rect.end.y - inset) if side == _low else (_sheet_rect.position.y + inset)


func _rear_at(i: int) -> Array:
	"""The blocks that stand BEHIND the enemy's line at hour index `i`."""
	if i < 0 or _timeline.is_empty():
		return []
	if not _now.is_empty() and i >= _timeline.size() - 1 and _now.get("rear") is Array:
		return _now["rear"]
	var rear = (_timeline[mini(i, _timeline.size() - 1)] as Dictionary).get("rear")
	return rear if rear is Array else []


func _hour_word(hour: int) -> String:
	return str(HOUR_WORDS[clampi(hour, 0, HOUR_WORDS.size() - 1)])


func _coming_words(corps: Dictionary) -> String:
	"""Of a corps of ours still on the road: where it comes in, and when."""
	var road := str(corps.get("road", ""))
	var hour := int(corps.get("hour", 0))
	if road == "" or hour <= 1:
		return "Not yet on the field"
	if _record_is_final() and int(corps.get("off", 0)) == 1:
		return "Did not come up before the day ended"
	# (the blind readers: "comes up, and is held back" said no side, and the
	# Guard was read as coming from behind the line) — every corps says its side
	var when: String = " in the " + _hour_word(hour) + " hour"
	var held: bool = str(corps.get("seat", "")) == RESERVE
	if road == "behind":
		return "Comes up behind the enemy's line" + when + (", and is held back there" if held else "")
	if road == "left" or road == "right":
		return "Comes up on your " + road + when + (", and is held back" if held else "")
	return "Comes up behind your line" + when + (", and is held back" if held else "")


func _gift_at(i: int, side: String, corps: Dictionary) -> String:
	"""A commander's gift, by its name, in the hours it tells: as he comes up,
	all day (said as the day opens), or as a beaten army is chased."""
	var gift = corps.get("gift")
	if not (gift is Dictionary):
		return ""
	var beaten := str(_rec.get("gave_way", ""))
	var chased: bool = _gave_way_at >= 0 and i >= _gave_way_at and beaten != ""
	match str((gift as Dictionary).get("at", "")):
		"arrive":
			var hour := int(corps.get("hour", 0))
			if hour > 1 and (i == hour - 1 or i == hour):
				return str((gift as Dictionary).get("name", ""))
		"day":
			var comes := int(corps.get("hour", 0))
			if (comes <= 1 and i <= 0) or (comes > 1 and (i == comes - 1 or i == comes)):
				return str((gift as Dictionary).get("name", ""))
		"pursuit":
			if chased and beaten != side:
				return str((gift as Dictionary).get("name", ""))
		"beaten":
			if chased and beaten == side:
				return str((gift as Dictionary).get("name", ""))
	return ""


func _mark_rects(spots: Dictionary, taken: Array) -> Dictionary:
	"""Where the name of each of OUR corps still on the road waits, at the edge
	it will come in by, with its hour — "edge|hour" -> {"rect", "text"}. A mark
	stands only where it lies over no standing block and no commander's name
	(`taken`): the names keep their places. The enemy's corps are never marked —
	one is seen when it stands on the field, and not before."""
	var out := {}
	if _day_over_at(_spot_i):
		return out                # (the review) no corps is still "to come" once the day is over
	var solid := _standing(spots)
	var line_y: float = _depth_y(_low, "line", 0)
	var down: float = 1.0 if line_y > _sheet_rect.get_center().y else -1.0
	# the corps that come in by one edge in one hour share one mark, the soonest
	# first. A mark stands through the hour its corps comes in (the blind
	# readers: with the mark gone as the blocks appeared, nothing said which
	# edge they had come by) and is gone the hour after.
	var waiting := {}             # "edge|hour" -> their names
	var many := {}                # ... and whether "come" (several, or the guns) or "comes"
	var order: Array = []
	for corps in _corps_of(_low):
		var hour := int(corps.get("hour", 0))
		if str(corps.get("road", "")) == "" or hour <= 1 or _spot_i + 1 > hour:
			continue
		var seen := false
		for id in corps.get("blocks", []):
			if spots.has(id):
				seen = true
		if not seen:
			continue
		var slot: String = _road_edge(_low, corps) + "|" + str(hour)
		if not waiting.has(slot):
			waiting[slot] = []
			order.append(slot)
		(waiting[slot] as Array).append(_called(corps))
		if str(corps.get("arm", "")) == "artillery":
			many[slot] = true
	order.sort_custom(func(a, b): return int(str(a).get_slice("|", 1)) < int(str(b).get_slice("|", 1)))
	for slot in order:
		var edge: String = str(slot).get_slice("|", 0)
		var who: Array = waiting[slot]
		var names: String = str(who[0])
		if who.size() > 1:
			names = ", ".join(PackedStringArray(who.slice(0, who.size() - 1))) + " and " + str(who[who.size() - 1])
		# (the review: "Soult, Davout — third hour" did not say what happens then)
		# (one line: on its own side of the lines there is room for two of these
		# stacked where one two-line mark stood)
		var text: String = names.left(1).to_upper() + names.substr(1) + " " \
				+ ("come" if (who.size() > 1 or many.has(slot)) else "comes") + " up here in the " \
				+ _hour_word(int(str(slot).get_slice("|", 1))) + " hour"
		var dim: Vector2 = _mark_size(text)
		var step: float = dim.y + 3.0
		# the places a mark may take, the first that is free: at a side edge
		# behind our line (one, two, three steps), then just before it; at the
		# near and the far edge, in the middle and then to either side of it
		var his_line_y: float = _depth_y(_other(_low), "line", 0)
		var places: Array = []
		match edge:
			"left", "right":
				var x: float = (_sheet_rect.position.x + 4.0) if edge == "left" \
						else (_sheet_rect.end.x - 4.0 - dim.x)
				for n in [1.0, 2.0, 3.0]:
					places.append(Vector2(x, line_y + down * step * n - (0.0 if down > 0.0 else dim.y)))
				places.append(Vector2(x, line_y - down * step - (dim.y if down > 0.0 else 0.0)))
			"front":
				for dx in [0.0, -1.0, 1.0]:
					places.append(Vector2(_sheet_rect.get_center().x - dim.x / 2.0 + dx * (dim.x + 12.0),
							(_sheet_rect.position.y + 3.0) if down > 0.0
							else (_sheet_rect.end.y - 3.0 - dim.y)))
			_:
				for dx in [0.0, -1.0, 1.0]:
					places.append(Vector2(_sheet_rect.get_center().x - dim.x / 2.0 + dx * (dim.x + 12.0),
							(_sheet_rect.end.y - 3.0 - dim.y) if down > 0.0
							else (_sheet_rect.position.y + 3.0)))
		for at in places:
			var r := Rect2(at as Vector2, dim)
			# A mark says "here": it stands at its own edge, on its own side of the
			# lines — or it is not drawn. (Seen at 1600x900 at 200 %: with no room
			# under our line, "Davout comes up here" had climbed to the middle of
			# the field. The card's row says where and when at every size.)
			var its_side := false
			match edge:
				"front":
					its_side = (r.end.y <= his_line_y) if down > 0.0 else (r.position.y >= his_line_y)
				"left", "right":
					var between: float = (line_y + his_line_y) / 2.0
					its_side = (r.position.y >= between) if down > 0.0 else (r.end.y <= between)
				_:
					its_side = (r.position.y >= line_y) if down > 0.0 else (r.end.y <= line_y)
			if its_side and _sheet_rect.grow(-1.0).encloses(r) and _clear_of(r, solid, 1.0) \
					and _clear_of(r, taken, 2.0):
				taken.append(r)
				out[str(slot)] = {"rect": r, "text": text}
				break
	return out


func _mark_size(text: String) -> Vector2:
	"""A mark's size: its words in the names' own style (it follows the text size
	the player has set), measured on a label that is never drawn."""
	if _mark_probe == null:
		_mark_probe = _label(self, "", &"Caption", BONE)
		_mark_probe.visible = false
		_mark_probe.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mark_probe.text = text
	return _mark_probe.get_minimum_size() + Vector2(8.0, 4.0)


func _place_marks(spots: Dictionary, names: Dictionary) -> void:
	"""The marks at the edges, laid for these spots (`_mark_rects`)."""
	var taken: Array = []
	for key in names:
		if bool((names[key] as Dictionary)["shown"]):
			taken.append((names[key] as Dictionary)["rect"])
	var rects := _mark_rects(spots, taken)
	for key in _marks.keys():
		if not rects.has(key):
			(_marks[key] as Label).queue_free()
			_marks.erase(key)
	for key in rects:
		var l: Label = _marks.get(key)
		if l == null:
			l = _label(self, "", &"Caption", BONE)
			l.add_theme_color_override("font_outline_color", Color(0.05, 0.04, 0.03, 0.95))
			l.add_theme_constant_override("outline_size", 4)
			l.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_marks[key] = l
		l.text = str((rects[key] as Dictionary)["text"])
		var r: Rect2 = (rects[key] as Dictionary)["rect"]
		l.position = r.position + Vector2(4.0, 2.0)
		l.size = r.size - Vector2(8.0, 4.0)


func marks() -> Dictionary:
	"""For a walk: the marks now drawn — "side|name" -> its words."""
	var out := {}
	for key in _marks:
		out[key] = str((_marks[key] as Label).text)
	return out


func _snapshot(i: int) -> Dictionary:
	"""block id -> [men, mood, where] at hour index `i` (-1: before the first)."""
	if i < 0:
		var out := {}
		for id in _info:
			var row: Dictionary = _info[id]
			out[id] = [int(row.get("men", 0)), STEADY, str(row.get("at", OFF))]
		return out
	if _timeline.is_empty():
		return {}
	# FUN-B2: at a stop, the last hour's frame is the field as it now stands —
	# a block a word has sent in is where it went
	if not _now.is_empty() and i >= _timeline.size() - 1 and _now.get("blocks") is Dictionary:
		return _now["blocks"]
	var blocks = (_timeline[mini(i, _timeline.size() - 1)] as Dictionary).get("blocks")
	return blocks if blocks is Dictionary else {}


func _push_at(i: int, part: String) -> int:
	if i < 0 or i >= _timeline.size():
		return 0
	var push = (_timeline[i] as Dictionary).get("push")
	return int((push as Dictionary).get(part, 0)) if push is Dictionary else 0


func _block_size(men: int, men0: int, in_line: bool, part_w: float) -> Vector2:
	var h: float = clampf(_sheet_rect.size.y * 0.058, 12.0, 34.0)
	var w: float = clampf(part_w * 0.30 * float(men0) / 8000.0, part_w * 0.10, part_w * 0.42)
	w *= clampf(float(men) / maxf(float(men0), 1.0), 0.35, 1.0)      # a block thins as it bleeds
	return Vector2(w, h) if in_line else Vector2(w * 0.5, h * 1.45)


func _spots(i: int) -> Dictionary:
	"""block id -> {pos, size, rot, alpha, mood, men} at hour index `i`."""
	_spot_i = i
	var snap := _snapshot(i)
	var turned: Dictionary = _flank[i] if (i >= 0 and i < _flank.size()) else {}
	var rear := _rear_at(i)
	var out := {}
	var part_w: float = _sheet_rect.size.x / 3.0
	# the victor steps onto the beaten army's ground in the hour AFTER it gives
	# way — in that hour itself, when the day has no other left
	var press_from: int = _gave_way_at + (1 if _gave_way_at < _timeline.size() - 1 else 0)
	var beaten := str(_rec.get("gave_way", "")) if (_gave_way_at >= 0 and i >= press_from) else ""
	for side in ["attacker", "defender"]:
		var pressing: bool = beaten != "" and str(side) != beaten     # the victor, after the line broke
		var mine: Array = []
		for id in _order:
			if str((_info[id] as Dictionary).get("side", "")) == str(side) and snap.has(id):
				mine.append(id)
		var held_behind: Array = []      # FUN-B3: the horse and the Guard held back BEHIND his line
		for id in mine:
			if str((snap[id] as Array)[2]) == RESERVE and rear.has(id) and not pressing:
				held_behind.append(id)
		for part in PARTS:
			var line: Array = []
			var flankers: Array = []
			var behind: Array = []        # FUN-B3: the blocks that came up BEHIND the enemy's line here
			for id in mine:
				var st: Array = snap[id]
				if str(st[2]) != part:
					continue
				if turned.has(id) and str(turned[id]) != part and not pressing:
					flankers.append(id)
				elif rear.has(id) and not pressing:
					behind.append(id)
				else:
					line.append(id)
			var span := _part_span(part)
			# FUN-B2: a wing stands as its commander fights it — close, off, or back
			var y: float = _depth_y(str(side), "line", _push_at(i, part)) \
					+ _stance(str(side), _doing_at(i, str(side), str(part)))
			if pressing:
				y = _depth_y(beaten, "line", 0)          # he stands on the ground they held
			_row(out, snap, line, (span.x + span.y) / 2.0, y, part_w * 0.94, part_w, true)
			# FUN-B3: behind his line as it stands this hour; the horse and the Guard
			# held back there stand beside them, in the centre
			var kept: Array = held_behind if str(part) == "centre" else []
			var behind_y: float = _behind_y(i, _other(str(side)), str(part))
			var mid: float = (span.x + span.y) / 2.0
			var both: bool = not behind.is_empty() and not kept.is_empty()
			_row(out, snap, behind, mid - (part_w * 0.24 if both else 0.0), behind_y,
					part_w * (0.46 if both else 0.94), part_w, true)
			_row(out, snap, kept, mid + (part_w * 0.24 if both else 0.0), behind_y,
					part_w * (0.46 if both else 0.94), part_w, false)
			for id in behind + kept:
				(out[id] as Dictionary)["behind"] = true
			if pressing:
				for id in line:
					if str((_info[id] as Dictionary).get("arm", "")) == "cavalry":
						(out[id] as Dictionary)["pos"] = Vector2(((out[id] as Dictionary)["pos"] as Vector2).x,
								_depth_y(beaten, "reserve", 0))     # the horse rides on
			var n := 0
			for id in flankers:
				var st: Array = snap[id]
				var from_span := _part_span(str(turned[id]))
				var from_left: bool = from_span.x < span.x
				var size := _block_size(int(st[0]), int((_info[id] as Dictionary).get("men", 1)), true, part_w)
				var enemy_y: float = _depth_y(_other(str(side)), "line", _push_at(i, part))
				var x: float = (span.x + size.y) if from_left else (span.y - size.y)
				out[id] = {"pos": Vector2(x, enemy_y + (float(n) - float(flankers.size() - 1) / 2.0) * (size.y + 4.0)),
						"size": size, "rot": PI / 2.0 * (1.0 if from_left else -1.0),
						"alpha": 1.0, "mood": int(st[1]), "men": int(st[0])}
				n += 1
		var held: Array = []
		var gone: Array = []
		for id in mine:
			var where := str((snap[id] as Array)[2])
			if where == RESERVE:
				if not held_behind.has(id):
					held.append(id)
			elif where == REAR:
				gone.append(id)
			elif where == OFF:
				var off_row := _corps_row(id)
				var off_size := _block_size(int((snap[id] as Array)[0]),
						int((_info[id] as Dictionary).get("men", 1)),
						str(off_row.get("road", "")) != "" and str(off_row.get("seat", "")) != RESERVE,
						part_w)
				out[id] = {"pos": _entry(str(side), off_row, off_size),      # FUN-B3: at its road's edge
						"size": off_size,
						"rot": 0.0, "alpha": 0.0, "mood": STEADY, "men": int((snap[id] as Array)[0])}
		_row(out, snap, held, _sheet_rect.get_center().x,
				_depth_y(str(side), "line" if pressing else "reserve", 0),
				_sheet_rect.size.x * 0.5, part_w, false)
		var k := 0
		for id in gone:
			var st: Array = snap[id]
			var x: float = _sheet_rect.position.x + float(_last_x.get(id, 0.5)) * _sheet_rect.size.x
			var gone_size := _block_size(int(st[0]), int((_info[id] as Dictionary).get("men", 1)), false, part_w)
			# FUNB2-22: a broken block stays ON the sheet, tilt and all — when the
			# army along the bottom broke, its blocks' lower corners lay over the
			# hour's line under the field
			var half: float = (absf(sin(BROKEN_TILT)) * gone_size.x + absf(cos(BROKEN_TILT)) * gone_size.y) * 0.5 + 2.0
			var rear_y: float = _depth_y(str(side), "rear", 0)
			if _sheet_rect.size.y > half * 2.0:
				rear_y = clampf(rear_y, _sheet_rect.position.y + half, _sheet_rect.end.y - half)
			out[id] = {"pos": Vector2(x, rear_y), "size": gone_size,
					"rot": BROKEN_TILT * (1.0 if (k % 2 == 0) else -1.0),
					"alpha": 0.55, "mood": BROKEN, "men": int(st[0])}
			k += 1
	return out


func _row(out: Dictionary, snap: Dictionary, ids: Array, centre_x: float, y: float,
		room: float, part_w: float, in_line: bool) -> void:
	"""Blocks side by side, centred on `centre_x`, within `room`."""
	if ids.is_empty():
		return
	var sizes: Array = []
	var total := 0.0
	var gap: float = part_w * 0.035
	for id in ids:
		var st: Array = snap[id]
		var s := _block_size(int(st[0]), int((_info[id] as Dictionary).get("men", 1)), in_line, part_w)
		sizes.append(s)
		total += s.x
	total += gap * float(ids.size() - 1)
	var fit: float = minf(1.0, room / maxf(total, 1.0))
	var x: float = centre_x - total * fit / 2.0
	for k in ids.size():
		var s: Vector2 = sizes[k]
		s.x *= fit
		var st: Array = snap[ids[k]]
		out[ids[k]] = {"pos": Vector2(x + s.x / 2.0, y), "size": s, "rot": 0.0, "alpha": 1.0,
				"mood": int(st[1]), "men": int(st[0])}
		if in_line:
			_last_x[ids[k]] = (x + s.x / 2.0 - _sheet_rect.position.x) / maxf(_sheet_rect.size.x, 1.0)
		x += s.x + gap * fit


func _apply(i: int) -> void:
	"""Everything where it stands at hour index `i`, at once."""
	_hour_now = i
	_retag(i)
	var spots := _spots(i)
	for id in _blocks:
		if not spots.has(id):
			continue
		var b: FieldBlock = _blocks[id]
		var s: Dictionary = spots[id]
		b.position = s["pos"]
		b.size = s["size"]
		b.rotation = float(s["rot"])
		b.modulate.a = float(s["alpha"])
		b.flag_h = _block_size(1, 1, true, 1.0).y
		b.set_mood(int(s["mood"]))
		b.rest()                 # no squadron left out of its line
	_place_tags(spots, 0.0)
	var lost := _lost_with(_after_now) if i == _timeline.size() - 1 else _lost_at(i)
	_lost_low.text = Utils.format_number(int(lost[_low]))
	_lost_high.text = Utils.format_number(int(lost[_other(_low)]))
	_set_clock()
	if _ended:
		_said.text = _end_words()        # the end's own words: the layout measured them
	elif _after_now > 0 and _after_now <= _after.size():
		_said.text = str((_after[_after_now - 1] as Dictionary).get("text", ""))
	elif i >= 0 and i < _timeline.size():
		_said.text = _line_at(i)
	elif _hand == "card":
		_said.text = str(_hand_block.get("message", ""))     # FUN-B2: the card's own line
	else:
		_said.text = ""


func _lost_at(i: int) -> Dictionary:
	"""Each side's men lost by hour index `i`, off the blocks themselves."""
	var out := {"attacker": 0, "defender": 0}
	if i < 0:
		return out
	var snap := _snapshot(i)
	for id in _info:
		var row: Dictionary = _info[id]
		if snap.has(id):
			out[str(row.get("side", "attacker"))] += maxi(
					int(row.get("men", 0)) - int((snap[id] as Array)[0]), 0)
	return out


func _block_rect(s: Dictionary) -> Rect2:
	"""A block as it lies on the sheet (turned onto a flank, it stands on end)."""
	var sz: Vector2 = s["size"]
	var rot: float = float(s["rot"])
	var half := Vector2(absf(cos(rot)) * sz.x + absf(sin(rot)) * sz.y,
			absf(sin(rot)) * sz.x + absf(cos(rot)) * sz.y) * 0.5
	return Rect2((s["pos"] as Vector2) - half, half * 2.0)


func _named_by(side: String, up: Array) -> Array:
	"""The blocks a commander's name stands by: the largest body of his standing
	men — those in one part of the line, or those held back together. Where two
	bodies are as large: the line before the reserve, the centre before a wing.
	(FUNB1-29: a corps with one block sent in and one waiting wore its name
	between the two, on top of the one that waited; a corps on both wings wore
	it in the centre, over another's.)"""
	var mid: float = (_depth_y(side, "line", 0) + _depth_y(side, "reserve", 0)) / 2.0
	var third: float = maxf(_sheet_rect.size.x / 3.0, 1.0)
	var bodies := {}          # 0, 1, 2: a part of the line as it lies on screen; 3: held back
	for s in up:
		var at: Vector2 = (s as Dictionary)["pos"]
		var behind: bool = (at.y > mid) == (side == _low)
		var body: int = 3 if behind else clampi(int((at.x - _sheet_rect.position.x) / third), 0, 2)
		if not bodies.has(body):
			bodies[body] = []
		(bodies[body] as Array).append(s)
	var best: Array = []
	for body in [1, 0, 2, 3]:          # the first of the largest
		var men: Array = bodies.get(body, [])
		if men.size() > best.size():
			best = men
	return best


func _standing(spots: Dictionary) -> Array:
	"""Every block that stands on the field, as a rectangle of the sheet: what a
	commander's name may not lie over."""
	var out: Array = []
	for id in spots:
		var s: Dictionary = spots[id]
		if float(s["alpha"]) > 0.01 and int(s["mood"]) != BROKEN:
			out.append(_block_rect(s))
	return out


func _clear_of(r: Rect2, others: Array, pad: float) -> bool:
	var wide := r.grow(pad)
	for o in others:
		if wide.intersects(o as Rect2):
			return false
	return true


func _tag_rects(spots: Dictionary) -> Dictionary:
	"""Where each commander's name stands for these spots — "side|name" ->
	{"shown", "dead", "rect"}. Nothing on screen moves.

	A name stands by the blocks where most of his standing men are
	(`_named_by`): under ours, over theirs. It lies over no standing block and
	no other name, inside the sheet. Where that place has no room — two corps
	side by side in one part (FUNB1-10); the reserve, a locket's height from
	the sheet's edge (FUNB1-29) — it steps further from the line, and where
	that has none either it stands beside its blocks, away from the middle
	first. With no room anywhere it is not drawn (FUN-B2: a small window with
	the panel under the field — the name lay over the corps' own block; the
	panel names every corps of ours and says where it stands)."""
	var out := {}
	var solid := _standing(spots)
	var colours: float = _block_size(1, 1, true, 1.0).y * POLE + 4.0
	var want: Array = []          # [key, the places to try in order, dead, the name's size]
	for side in ["attacker", "defender"]:
		for corps in _corps_of(str(side)):
			var key: String = str(side) + "|" + str(corps.get("name", ""))
			if not _tags.has(key):
				continue
			var dim: Vector2 = ((_tags[key] as Dictionary)["box"] as Control).size
			var seen: Array = []          # his blocks on the field
			var up: Array = []            # ... those still standing
			for id in corps.get("blocks", []):
				if not spots.has(id):
					continue
				var s: Dictionary = spots[id]
				if float(s["alpha"]) <= 0.01:
					continue
				seen.append(s)
				if int(s["mood"]) != BROKEN:
					up.append(s)
			if seen.is_empty():
				out[key] = {"shown": false, "dead": false, "rect": Rect2(Vector2.ZERO, dim)}
				continue
			var dead: bool = up.is_empty()
			var by: Array = seen if dead else _named_by(str(side), up)
			var around := _block_rect(by[0])
			var mid_x := 0.0
			for s in by:
				around = around.merge(_block_rect(s))
				mid_x += ((s as Dictionary)["pos"] as Vector2).x
			mid_x /= float(by.size())
			var below: bool = (str(side) == _low) != dead
			var away: float = 1.0 if below else -1.0
			var x: float = clampf(mid_x - dim.x / 2.0, _sheet_rect.position.x + 2.0,
					maxf(_sheet_rect.end.x - dim.x - 2.0, _sheet_rect.position.x + 2.0))
			var y: float = (around.end.y + 5.0) if below \
					else (around.position.y - 5.0 - dim.y - (0.0 if dead else colours))
			var level: float = around.get_center().y - dim.y / 2.0
			var left := Vector2(around.position.x - 6.0 - dim.x, level)
			var right := Vector2(around.end.x + 6.0, level)
			var outward_left: bool = mid_x < _sheet_rect.get_center().x
			var places: Array = [Vector2(x, y), Vector2(x, y + away * (dim.y + 3.0)),
					Vector2(x, y + away * (dim.y + 3.0) * 2.0),
					left if outward_left else right, right if outward_left else left]
			# FUN-B3: a corps that stands BEHIND the enemy's line wears its name beside
			# its blocks first, then beyond them — under them is his line, and ours
			var behind_him := false       # (the review: off the spot's own mark, never off where it lies)
			for s in by:
				if bool((s as Dictionary).get("behind", false)):
					behind_him = true
			if not dead and behind_him:
				var beyond := Vector2(x, (around.position.y - 5.0 - dim.y) if below else (around.end.y + 5.0))
				places = [right, left, beyond, Vector2(x, y + away * (dim.y + 3.0) * 2.0)]
			want.append([key, places, dead, dim])
	# left to right, each name takes the first of its places that is free
	want.sort_custom(func(a, b): return ((a[1] as Array)[0] as Vector2).x < ((b[1] as Array)[0] as Vector2).x)
	var room := _sheet_rect.grow(-1.5)
	var placed: Array = []
	for row in want:
		var dim: Vector2 = row[3]
		var places: Array = row[1]
		var first: Vector2 = places[0]
		var at := Vector2(first.x, clampf(first.y, _sheet_rect.position.y + 2.0,
				_sheet_rect.end.y - dim.y - 2.0))
		var free := false
		for p in places:
			var r := Rect2(p as Vector2, dim)
			if room.encloses(r) and _clear_of(r, solid, 1.0) and _clear_of(r, placed, 2.0):
				at = p
				free = true
				break
		if not free:
			out[str(row[0])] = {"shown": false, "dead": bool(row[2]), "rect": Rect2(at, dim)}
			continue
		placed.append(Rect2(at, dim))
		out[str(row[0])] = {"shown": true, "dead": bool(row[2]), "rect": Rect2(at, dim)}
	return out


func _place_tags(spots: Dictionary, over: float) -> void:
	"""Each commander's name to where `_tag_rects` stands it — at once, or
	gliding there over `over` seconds."""
	var rects := _tag_rects(spots)
	# FUN-B3: a gift by a name must cost no name its place — where a name with
	# its gift finds no room, the gift is taken off and the names are laid again
	var dropped := false
	for key in rects:
		var gifted: Dictionary = _tags[key]
		if not bool((rects[key] as Dictionary)["shown"]) and str(gifted.get("gift", "")) != "":
			gifted["gift"] = ""
			(gifted["label"] as Label).text = str(gifted.get("plain", gifted["words"]))
			dropped = true
	if dropped:
		_size_tags()
		rects = _tag_rects(spots)
	_place_marks(spots, rects)
	for key in rects:
		var row: Dictionary = rects[key]
		var tag: Dictionary = _tags[key]
		var box: Control = tag["box"]
		var was_shown: bool = box.visible
		box.visible = bool(row["shown"])
		if not box.visible:
			continue
		var dead: bool = bool(row["dead"])
		if dead != bool(tag["dead"]):
			tag["dead"] = dead
			var locket: PortraitLocket = tag["locket"]
			if dead:
				locket.set_dead(over > 0.0)
			else:
				locket._apply_dead(0.0)
		box.modulate.a = 0.6 if dead else 1.0
		var to: Vector2 = (row["rect"] as Rect2).position
		# a name that was not on the field appears at its place (FUNB2-36: it slid
		# there from the window's corner — a corps that came up late)
		if over <= 0.0 or not was_shown:
			box.position = to
		else:
			var tw := _child_tween()
			tw.tween_property(box, "position", to, over).set_trans(Tween.TRANS_SINE)


func layouts() -> Array:
	"""Where every standing block and every commander's name stands at rest —
	before the first hour (hour 0) and at the end of each hour: [{"hour",
	"blocks": {id: [x, y, w, h]}, "names": {"side|name": [x, y, w, h]}}].
	Nothing on screen moves; the walk's claims read it (FUNB1-29: the end's
	frame was the only one a claim had read)."""
	var keep := _last_x.duplicate()
	var out: Array = []
	for i in range(-1, _timeline.size()):
		var spots := _spots(i)
		var blocks := {}
		for id in spots:
			var s: Dictionary = spots[id]
			if float(s["alpha"]) > 0.01 and int(s["mood"]) != BROKEN:
				blocks[str(id)] = _plain(_block_rect(s))
		var names := {}
		var rects := _tag_rects(spots)
		for key in rects:
			if bool((rects[key] as Dictionary)["shown"]):
				names[key] = _plain((rects[key] as Dictionary)["rect"] as Rect2)
		var marked := {}
		var taken: Array = []
		for key in rects:
			if bool((rects[key] as Dictionary)["shown"]):
				taken.append((rects[key] as Dictionary)["rect"])
		var edge := _mark_rects(spots, taken)
		for key in edge:
			marked[key] = _plain((edge[key] as Dictionary)["rect"] as Rect2)
		out.append({"hour": i + 1, "blocks": blocks, "names": names, "marks": marked})
	_last_x = keep
	return out


func _plain(r: Rect2) -> Array:
	return [snappedf(r.position.x, 0.1), snappedf(r.position.y, 0.1),
			snappedf(r.size.x, 0.1), snappedf(r.size.y, 0.1)]


func _set_clock() -> void:
	var hours := int(_rec.get("hours", 8))
	var h := hour_shown()
	_clock.text = ("Hour %d of %d" % [h, hours]) if h > 0 else "Before the first hour"
	if _after_now > 0 and not _ended:
		_clock.text = "The pursuit"
	_clock.reset_size()
	_clock.position.x = (_mid_x if _mid_x > 0.0 else _view().x / 2.0) - _clock.size.x / 2.0
	_track.now = h
	_track.queue_redraw()


# ─────────────────────────────────────────────────────────────────────────────
# An hour, played
# ─────────────────────────────────────────────────────────────────────────────

func _brief() -> bool:
	var script = _data.get("script")
	var form := str((script as Dictionary).get("form", "")) if script is Dictionary else ""
	return UiSettings.get_battle_scenes() == "brief" or form == "brief"


func _hour_s() -> float:
	return HOUR_S_BRIEF if _brief() else HOUR_S


func _speed() -> float:
	return float(UiSettings.BATTLE_SPEED_FACTORS.get(UiSettings.get_battle_speed(), 1.0))


func _child_tween() -> Tween:
	var tw := create_tween()
	tw.set_speed_scale(_speed())
	_live.append(tw)
	return tw


func _begin_hour(i: int) -> void:
	_live = _live.filter(func(t): return t != null and t.is_valid() and t.is_running())
	var entry: Dictionary = _timeline[i]
	var before := _snapshot(i - 1)
	var now := _snapshot(i)
	_hour_now = i
	_set_clock()
	_said.text = str(entry.get("said", ""))
	_said.modulate.a = 0.0
	_child_tween().tween_property(_said, "modulate:a", 1.0, 0.25)
	var hs := _hour_s()
	_retag(i)                # FUN-B2: what each commander does this hour, by his name
	if _panel != null and (_hand == "round" or _hand == "last"):
		_panel.set_status(_status_rows(i))
	var spots := _spots(i)
	for id in _blocks:
		if not spots.has(id):
			continue
		var b: FieldBlock = _blocks[id]
		var s: Dictionary = spots[id]
		var to: Vector2 = s["pos"]
		var marched: bool = before.has(id) and now.has(id) \
				and str((before[id] as Array)[2]) != str((now[id] as Array)[2]) \
				and str((now[id] as Array)[2]) in PARTS
		# FUN-B3: a block that comes onto the field this hour is seen coming on,
		# from the edge its road comes in by, a trail behind it
		var came: bool = before.has(id) and now.has(id) and str((before[id] as Array)[2]) == OFF \
				and str((now[id] as Array)[2]) != OFF and str(_corps_row(id).get("road", "")) != ""
		if came:
			b.modulate.a = maxf(b.modulate.a, 0.9)
			_trail(b.position, to, b.color, hs, true)      # the road it came by, drawn to stay the hour
		elif marched and b.modulate.a > 0.5:
			_trail(b.position, to, b.color, hs)
		var tw := _child_tween()
		tw.set_parallel(true)
		tw.tween_property(b, "position", to, hs * (0.7 if came else (0.42 if marched else 0.6))) \
				.set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
		tw.tween_property(b, "size", s["size"], hs * 0.85)
		tw.tween_property(b, "rotation", float(s["rot"]), hs * 0.5)
		tw.tween_property(b, "modulate:a", float(s["alpha"]), hs * 0.5)
		if int(s["mood"]) != b.mood:
			tw.tween_callback(b.set_mood.bind(int(s["mood"]))).set_delay(hs * 0.55)
	_place_tags(spots, hs * 0.6)
	_fire(before, hs, spots)
	_charge(entry, spots, hs)        # FUN-B3: the horse's charge, seen
	_tell_events(entry, hs)
	var count := _child_tween()
	count.tween_method(_count.bind(_lost_at(i - 1), _lost_at(i)), 0.0, 1.0, hs * 0.85)


func _read_after() -> Array:
	"""What the battle's own telling adds after the last hour — the pursuit (a
	corps' ability; the reserve of a day of battle): its line, and the men it
	cost the beaten side. The words and the names are the script's own, so
	what it may not name of another crown's corps is not named here."""
	var out: Array = []
	var script = _data.get("script")
	if not (script is Dictionary):
		return out
	var acts = (script as Dictionary).get("acts")
	if not (acts is Array):
		return out
	for act in acts:
		if not (act is Dictionary):
			continue
		var beats = (act as Dictionary).get("beats")
		if not (beats is Array):
			continue
		for beat in beats:
			if not (beat is Dictionary) or str((beat as Dictionary).get("kind", "")) != "pursue":
				continue
			var men := int((beat as Dictionary).get("damage", 0))
			if men <= 0:
				continue
			out.append({"side": _other(str((beat as Dictionary).get("side", "attacker"))),
					"men": men, "text": str((beat as Dictionary).get("text", ""))})
	return out


func _lost_with(k: int) -> Dictionary:
	"""Each side's men lost when the first `k` beats of the pursuit have been told."""
	var out := _lost_at(_timeline.size() - 1)
	for j in mini(k, _after.size()):
		var e: Dictionary = _after[j]
		out[str(e["side"])] = int(out[str(e["side"])]) + int(e["men"])
	return out


func _after_s() -> float:
	return _hour_s() * 0.9


func _begin_after(k: int) -> void:
	"""A beat of the pursuit: its line, the riders, and the beaten side's count rising."""
	_live = _live.filter(func(t): return t != null and t.is_valid() and t.is_running())
	var entry: Dictionary = _after[k]
	var s := _after_s()
	_after_now = k + 1
	_set_clock()
	_said.text = str(entry["text"])
	_said.modulate.a = 0.0
	_child_tween().tween_property(_said, "modulate:a", 1.0, 0.25)
	_cue("cavalry")
	_ride(str(entry["side"]), s)
	var count := _child_tween()
	count.tween_method(_count.bind(_lost_with(k), _lost_with(k + 1)), 0.0, 1.0, s * 0.8)


func _ride(beaten: String, s: float) -> void:
	"""The victor's horse — his foot, where he has none standing — rides at the
	beaten army's rear."""
	var snap := _snapshot(_timeline.size() - 1)
	var horse: Array = []
	var foot: Array = []
	for id in _order:
		if not snap.has(id) or not _blocks.has(id):
			continue
		var row: Dictionary = _info[id]
		var st: Array = snap[id]
		if str(row.get("side", "")) == beaten or int(st[1]) == BROKEN:
			continue
		if not (str(st[2]) in PARTS) and str(st[2]) != RESERVE:
			continue
		if str(row.get("arm", "")) == "cavalry":
			horse.append(id)
		else:
			foot.append(id)
	var rear_y := _depth_y(beaten, REAR, 0)
	for id in (horse if not horse.is_empty() else foot):
		var b: FieldBlock = _blocks[id]
		_trail(b.position, Vector2(b.position.x, rear_y), b.color, s)


func _count(t: float, was: Dictionary, now: Dictionary) -> void:
	_lost_low.text = Utils.format_number(int(lerpf(float(was[_low]), float(now[_low]), t)))
	_lost_high.text = Utils.format_number(int(lerpf(float(was[_other(_low)]), float(now[_other(_low)]), t)))


func _trail(from: Vector2, to: Vector2, color: Color, hs: float, road: bool = false) -> void:
	"""A block's march, drawn behind it. `road` (FUN-B3): a corps coming onto the
	field — heavier, and it stays the hour (the blind readers lost the side a
	corps had come from as soon as it stood)."""
	var trail := Trail.new()
	trail.a = from
	trail.b = to
	trail.color = Color(color.r, color.g, color.b, 0.9 if road else 0.75)
	trail.width = clampf(_sheet_rect.size.y * (0.014 if road else 0.008), 2.0, 9.0 if road else 5.0)
	_fx.add_child(trail)
	var tw := _child_tween()
	tw.tween_interval(hs * (0.8 if road else 0.35))
	tw.tween_property(trail, "modulate:a", 0.0, hs * (0.45 if road else 0.55))
	tw.tween_callback(trail.queue_free)


func _charge(entry: Dictionary, spots: Dictionary, hs: float) -> void:
	"""FUN-B3, the horse's rule (`battle_field.py` `the_horse_charges`): the horse
	that charges this hour goes in ALL TOGETHER at the line it strikes — onto
	the ground he held, where he broke — and comes back, with the dust of it.
	(In the hour's last third: its own moves are made by then, and the walk's
	picture of the hour, taken at 0.63, shows every block at its place.) At the
	hour's end it stands where the hour left it."""
	var snap := _snapshot(_hour_now)
	var u: float = _sheet_rect.size.y / 440.0
	if not _fx_hour.has("charges"):
		_fx_hour = {"volleys": {}, "rides": {}, "charges": []}
	for e in entry.get("events", []):
		if not (e is Dictionary) or not (str(e.get("t", "")) in ["charge", "check"]):
			continue
		var side := str(e.get("side", ""))
		var part := str(e.get("part", ""))
		for id in _blocks:
			var row = _info.get(id)
			if not (row is Dictionary) or str((row as Dictionary).get("side", "")) != side \
					or str((row as Dictionary).get("arm", "")) != "cavalry" or not snap.has(id) \
					or not spots.has(id) or str((snap[id] as Array)[2]) != part \
					or int((snap[id] as Array)[1]) == BROKEN:
				continue
			var reach := _ride_reach(id, side, part, spots)
			if reach.length() < 4.0:
				continue
			var b: FieldBlock = _blocks[id]
			(_fx_hour["charges"] as Array).append(id)
			var tw := _child_tween()
			tw.tween_interval(hs * CHARGE_FROM)
			tw.tween_callback(b.ride_out.bind(reach, 1, true))
			tw.tween_method(b.ride_at, 0.0, 1.0, hs * (CHARGE_TO - CHARGE_FROM))
			tw.tween_callback(b.rest)
			_dust((spots[id] as Dictionary)["pos"], (spots[id] as Dictionary)["size"], reach, 1, true,
					CHARGE_FROM, CHARGE_TO, hs, u)


func _charges_here(side: String, part: String) -> bool:
	"""Does the game record a charge of this side's horse in this part, this hour?"""
	if _hour_now < 0 or _hour_now >= _timeline.size():
		return false
	for e in (_timeline[_hour_now] as Dictionary).get("events", []):
		if e is Dictionary and str(e.get("t", "")) in ["charge", "check"] \
				and str(e.get("side", "")) == side and str(e.get("part", "")) == part:
			return true
	return false


func _ride_reach(id, side: String, part: String, spots: Dictionary) -> Vector2:
	"""How far a block of horse rides, and which way on the sheet, to strike the
	enemy who stands in its part this hour: up to the nearest of his standing
	blocks before it (beside it, where none is before it) — onto the ground his
	line holds where none of his stands there any more — and no further than
	`RIDE_MAX` of the field."""
	var mine := _block_rect(spots[id])
	var snap := _snapshot(_hour_now)
	var before_it := Vector2.ZERO
	var beside_it := Vector2.ZERO
	for other in _order:
		if not spots.has(other) or not snap.has(other) \
				or str((_info[other] as Dictionary).get("side", "")) == side:
			continue
		var st: Array = snap[other]
		if str(st[2]) != part or int(st[1]) == BROKEN:
			continue
		var his := _block_rect(spots[other])
		if his.position.y >= mine.end.y or his.end.y <= mine.position.y:
			var dy: float = (his.position.y - mine.end.y) if his.position.y >= mine.end.y \
					else (his.end.y - mine.position.y)
			if before_it == Vector2.ZERO or absf(dy) < before_it.length():
				before_it = Vector2(0.0, dy)
		elif his.position.x >= mine.end.x or his.end.x <= mine.position.x:
			var dx: float = (his.position.x - mine.end.x) if his.position.x >= mine.end.x \
					else (his.end.x - mine.position.x)
			if beside_it == Vector2.ZERO or absf(dx) < beside_it.length():
				beside_it = Vector2(dx, 0.0)
	var to: Vector2 = before_it if before_it != Vector2.ZERO else beside_it
	if to == Vector2.ZERO:
		var his_side := _other(side)
		var line_y: float = _depth_y(his_side, "line", _push_at(_hour_now, part)) \
				+ _stance(his_side, _doing_at(_hour_now, his_side, part))
		var gone: float = line_y - mine.get_center().y
		to = Vector2(0.0, signf(gone) * maxf(absf(gone) - mine.size.y / 2.0 - _block_size(1, 1, true, 1.0).y / 2.0, 0.0))
	if to == Vector2.ZERO:
		return Vector2.ZERO
	return to.normalized() * clampf(to.length() - 3.0, 0.0, _sheet_rect.size.y * RIDE_MAX)


func _ride_at_them(id, side: String, part: String, doing: String, mood_before: int,
		spots: Dictionary, hs: float, u: float) -> void:
	"""A block of horse that stands before the enemy does not fire: its
	squadrons ride at his line and back, by turns — twice an hour, once where
	its wing holds, not at all where it gives ground. Never when it is shaken,
	and never in the hour it leaves its place. In the hour of its charge
	(`_charge`) it rides once, and then goes in all together."""
	var now := _snapshot(_hour_now)
	if mood_before != STEADY or not now.has(id) or not spots.has(id):
		return
	var st: Array = now[id]
	if str(st[2]) != part or int(st[1]) == BROKEN:
		return
	var charges := _charges_here(side, part)
	var times: int = int(STANCE_RIDES.get(doing, 2))
	if charges or _brief():
		times = mini(times, 1)
	if times <= 0:
		return
	var reach := _ride_reach(id, side, part, spots)
	if reach.length() < 4.0:
		return
	var b: FieldBlock = _blocks[id]
	var to: float = RIDE_TO_CHARGE if charges else RIDE_TO
	(_fx_hour["rides"] as Dictionary)[id] = times
	var tw := _child_tween()
	tw.tween_interval(hs * RIDE_FROM)
	tw.tween_callback(b.ride_out.bind(reach, times, false))
	tw.tween_method(b.ride_at, 0.0, 1.0, hs * (to - RIDE_FROM))
	tw.tween_callback(b.rest)
	_dust((spots[id] as Dictionary)["pos"], (spots[id] as Dictionary)["size"], reach, times, false,
			RIDE_FROM, to, hs, u)


func _dust(home: Vector2, block: Vector2, reach: Vector2, times: int, at_once: bool,
		from: float, to: float, hs: float, u: float) -> void:
	"""The dust where the horse strikes: a burst at his line each time a wave of
	squadrons reaches it (`FieldBlock.pass_of`: a wave strikes at 0.40 of its pass)."""
	var along: Vector2 = reach.normalized()
	var across := Vector2(-along.y, along.x)
	var front: Vector2 = home + reach + along * (block.y / 2.0)
	var one_wave: bool = at_once or clampi(int(round(block.x / maxf(block.y * 1.9, 1.0))), 1, 14) < 2
	var waves: Array = [0.0] if one_wave else [0.0, 0.5]
	var span: float = float(times) + (0.0 if at_once else 0.5)
	for j in times:
		for lag in waves:
			var strikes: float = from + (float(j) + float(lag) + 0.40) / span * (to - from)
			for k in (5 if at_once else 3):
				var puff := Puff.new()
				puff.dust = true
				puff.r = (9.0 if at_once else 6.5) * u
				puff.position = front + across * _rng.randf_range(-block.x / 2.0, block.x / 2.0)
				_fx.add_child(puff)
				puff.go((strikes + _rng.randf_range(0.0, 0.05)) * hs / _speed(), 1.3 / _speed())


func fx_now() -> Dictionary:
	"""What this hour's fighting looks like, for the walk: the volleys each
	block fires, the passes each block of horse rides, the blocks that charge —
	and how many squadrons of each block are out of its line now (`out`), of
	how many a block of horse has (`of`)."""
	var out := {}
	var whole := {}
	for id in _blocks:
		var b: FieldBlock = _blocks[id]
		if b.arm == "cavalry":
			whole[id] = b.squadrons()
		var n: int = b.out_now()
		if n > 0:
			out[id] = n
	return {"volleys": _fx_hour.get("volleys", {}), "rides": _fx_hour.get("rides", {}),
			"charges": _fx_hour.get("charges", []), "out": out, "of": whole}


func _fire(before: Dictionary, hs: float, spots: Dictionary = {}) -> void:
	"""Smoke along both lines wherever the two armies stand face to face — and
	the horse, which does not fire, riding at the line before it."""
	_fx_hour = {"volleys": {}, "rides": {}, "charges": []}
	var any := false
	var u: float = _sheet_rect.size.y / 440.0
	for part in PARTS:
		var faced := {"attacker": [], "defender": []}
		for id in _order:
			if not before.has(id):
				continue
			var st: Array = before[id]
			if str(st[2]) == part and int(st[1]) != BROKEN:
				(faced[str((_info[id] as Dictionary).get("side", "attacker"))] as Array).append(id)
		if (faced["attacker"] as Array).is_empty() or (faced["defender"] as Array).is_empty():
			continue
		any = true
		for side in ["attacker", "defender"]:
			# FUN-B2: a wing that presses fires thick, one that holds fires thin
			var doing := _doing_at(_hour_now, str(side), str(part))
			var volleys: int = int(STANCE_PUFFS.get(doing, 4))
			if _brief():
				volleys = maxi(int(float(volleys) * 0.5), 1)
			for id in (faced[side] as Array):
				var b: FieldBlock = _blocks[id]
				if b.arm == "cavalry":
					_ride_at_them(id, str(side), str(part), doing, int((before[id] as Array)[1]), spots, hs, u)
					continue
				(_fx_hour["volleys"] as Dictionary)[id] = volleys
				for k in volleys:
					var puff := Puff.new()
					puff.r = (7.0 if b.arm != "artillery" else 11.0) * u
					var front: float = (-b.size.y / 2.0 - puff.r * 0.4) if b.faces_up else (b.size.y / 2.0 + puff.r * 0.4)
					puff.position = b.position + Vector2(_rng.randf_range(-b.size.x / 2.0, b.size.x / 2.0), front)
					_fx.add_child(puff)
					puff.go(_rng.randf_range(0.0, hs * 0.75) / _speed(), 1.5 / _speed())
	if any:
		_cue("cannon" if hour_shown() <= 1 else "musket_volley")


func _tell_events(entry: Dictionary, _hs: float) -> void:
	"""The hour's happenings that are heard."""
	var heard := {}
	for e in entry.get("events", []):
		if not (e is Dictionary):
			continue
		var cue := ""
		match str(e.get("t", "")):
			"commit":
				cue = "bugle_charge" if int(e.get("charge", 0)) == 1 else "march_step"
			"charge":
				cue = "cavalry"          # FUN-B3: the charge that broke shaken men
			"check":
				cue = "bugle_charge"     # ... and the one that broke nobody
			"arrive", "wheel":
				cue = "march_step"
			"break":
				cue = "drum_sting"
			"give_way":
				cue = "bugle_retreat"
			"pursue":
				cue = "cavalry" if int(e.get("horse", 0)) == 1 else ""
		if cue != "" and not heard.has(cue):
			heard[cue] = true
			_cue(cue)


func _cue(cue: String) -> void:
	if _host != null:
		_host._cue(cue)


# ─────────────────────────────────────────────────────────────────────────────
# The day's end
# ─────────────────────────────────────────────────────────────────────────────

func _show_end(on: bool) -> void:
	"""The buttons and the words of the day's end (or their absence while it
	plays); the field is laid again under them, since the foot changes size."""
	if on:
		# FUN-B2: the day is over — the battle is no longer the player's to answer
		_hand = ""
		_hand_room = 0.0
		_now = {}
		if _panel != null:
			_panel.visible = false
	_btn_close.visible = on
	_btn_replay.visible = on
	_skip_hint.visible = not on and _hand != "card" and _hand != "stop"
	_banner.visible = on
	_banner_plate.visible = on
	_verdict.visible = on
	for part in PARTS:
		(_feature_labels[part] as Label).visible = not on
	_tiers = []
	_tiers_shown = 0
	_banner_in_row = false
	if on and _host != null:
		var register := str(_data.get("register", ""))
		_banner.text = str(_host._banner_text(register))
		_banner.add_theme_color_override("font_color", _host._banner_color(register))
		_tiers = _end_tiers()
		_said.text = _end_words()
	_layout()
	_apply(_hour_now)
	if on:
		if _banner_covers_the_field():
			# FUNB1-9: it would lie over the men or their names (a small window):
			# it takes the battle's name's place at the head, and the field is laid again
			_banner_in_row = true
			_layout()
			_apply(_hour_now)
		# what decided the day, and the truth of the battle: the payload's own
		# figure for the men each side lost
		_said.text = _end_words()
		_said.modulate.a = 1.0
		for pair in [[_lost_low, _low], [_lost_high, _other(_low)]]:
			var side = _data.get(str(pair[1]))
			if side is Dictionary and (side as Dictionary).has("casualties_total"):
				(pair[0] as Label).text = Utils.format_number(int((side as Dictionary)["casualties_total"]))


func _end_tiers() -> Array:
	"""The end's words under the field, most telling first: the game's own
	reasons, Berthier's reading of the day, the enemy's voice."""
	var out: Array = []
	var why = _data.get("why")
	if why is Array and not (why as Array).is_empty():
		var parts: PackedStringArray = []
		for w in why:
			parts.append(str(w))
		out.append("[center]Why: " + "; ".join(parts) + ".[/center]")
	else:
		out.append("")
	if _host != null:
		for line in str(_host._verdict_bbcode()).split("\n", false):
			out.append(str(line))
	return out


func _end_words() -> String:
	"""What decided the day, then what the pursuit added to it."""
	var parts: PackedStringArray = []
	var why := str(_rec.get("why", ""))
	if why != "":
		parts.append(why)
	for e in _after:
		if str((e as Dictionary).get("text", "")) != "":
			parts.append(str((e as Dictionary)["text"]))
	return " ".join(parts)


func _on_close() -> void:
	if _host != null:
		_host._on_close_pressed()


func _on_replay() -> void:
	if _host != null:
		_host._on_replay_pressed()


func _on_speed() -> void:
	var faster := _speed() <= 1.0
	if _host != null:
		_host.keep_battle_speed("x2" if faster else "x1")
	_btn_speed.text = "Speed ×2" if faster else "Speed ×1"
	if _panel != null:
		_panel.set_speed_words(_btn_speed.text)
	if _seq != null and _seq.is_valid():
		_seq.set_speed_scale(_speed())
	for tw in _live:
		if tw != null and tw.is_valid():
			tw.set_speed_scale(_speed())
