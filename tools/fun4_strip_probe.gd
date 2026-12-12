extends SceneTree
# Row FUN, Session FUN-4 (December 8, 2026) — FUN4-51, THE STRIP'S EMPTY LINE.
#
#   Godot --headless --path godot-client/project-sovereign \
#         --script <abs path>/tools/fun4_strip_probe.gd -- <out json> [listen|deaf]
#
# The press of December 8 at the player's 5120 x 1377 / Interface Scale 1.8:
# on turn 2 the strip of what is coming stood twice as tall as its one line of
# chips — an empty line under "Soult reaches Franconia in 2 turns · History
# judges in 43 turns" — from the turn's start until some other change fitted
# it again (the press's states 13 to 23: 86 px where its chips take 47).
#
# The cause, read off a traced replay of that press (the strip's every sort,
# fit and signal printed): a flow container's minimum height is its LAST
# sort's, and a Control's `minimum_size_changed` fires only for a change
# against the minimum it last REPORTED. The refill shrank the strip to its
# widest chip for a moment (`reset_size()`), its chips sorted onto two lines in
# passing, the caller's fit read that height (86) and set it; the chips then
# sorted back onto one line at the full width and the minimum came back to the
# 47 it had last reported — no signal, no fit, an empty line.
#
# The probe drives the strip alone as its caller does (`main._fun4_fit_strip`:
# the natural width and the height the strip reports, refitted on its
# `minimum_size_changed` and on its `laid_out`) through that order of events,
# forced — a sort in passing at the widest chip's width, the fit reading it,
# the chips sorted back at the full width — then lets the frames run, and
# writes the strip's height against its chips'. `listen` (the default) fits on
# `laid_out` as the caller does now; `deaf` does not — the caller as it stood
# before the fix, the arm that proves the probe still meets the fault.

var _out := ""
var _strip = null
var _fits := 0
var _queued := false


func _initialize() -> void:
	_run.call_deferred()


func _rows(a: String, b: String) -> Array:
	return [
		{"kind": "march", "turns": 2, "face": a, "line": a + ".", "door": {"kind": "marshal"}},
		{"kind": "judged", "turns": 43, "face": b, "line": b + ".", "door": {"kind": "congress"}},
	]


func _queue_fit() -> void:
	if _queued:
		return
	_queued = true
	_fit.call_deferred()


func _fit() -> void:
	# the caller's fit, as `main._fun4_fit_strip` writes it
	_queued = false
	_fits += 1
	var want := Vector2(_strip.natural_width(), _strip.get_combined_minimum_size().y)
	if not _strip.visible:
		_strip.visible = true
	if not _strip.size.is_equal_approx(want):
		_strip.size = want


func _frames(n: int) -> void:
	for _i in range(n):
		await process_frame


func _chips_node() -> Control:
	return _strip.get_node("Chips") as Control


func _sort_now() -> void:
	# the panel lays its chips' box out, then the chips sort in it — at once
	_strip.notification(Container.NOTIFICATION_SORT_CHILDREN)
	_chips_node().notification(Container.NOTIFICATION_SORT_CHILDREN)


func _measure(tag: String) -> Dictionary:
	var lines := {}
	var chip_h := 0.0
	for chip in _chips_node().get_children():
		if chip is Control and (chip as Control).visible:
			lines[int(round((chip as Control).position.y))] = true
			chip_h = maxf(chip_h, (chip as Control).size.y)
	var box: StyleBox = _strip.get_theme_stylebox("panel")
	var frame := 0.0 if box == null else box.get_margin(SIDE_TOP) + box.get_margin(SIDE_BOTTOM)
	var n := lines.size()
	var sep := float(_chips_node().get_theme_constant("v_separation"))
	return {
		"tag": tag,
		"height": snappedf(_strip.size.y, 0.01),
		"width": snappedf(_strip.size.x, 0.01),
		"lines": n,
		"want": snappedf(float(n) * chip_h + float(maxi(n - 1, 0)) * sep + frame, 0.01),
	}


func _run() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() < 1:
		push_error("usage: -- <out json> [strip script]")
		quit(2)
		return
	_out = a[0]
	var mode := a[1] if a.size() > 1 else "listen"
	var strip_script = load("res://scripts/coming_strip.gd")
	root.content_scale_factor = 1.8
	var host := Control.new()
	host.size = Vector2(2844, 765)
	root.add_child(host)
	_strip = strip_script.new()
	host.add_child(_strip)
	_strip.position = Vector2(1219, 46)
	_strip.minimum_size_changed.connect(_queue_fit)
	var listens: bool = mode != "deaf" and _strip.has_signal("laid_out")
	if listens:
		_strip.connect("laid_out", _queue_fit)
	var seen: Array = []
	# turn 1: shown, its two chips on one line
	_strip.set_rows(_rows("Soult reaches Franconia in 3 turns", "History judges in 44 turns"))
	_queue_fit()
	await _frames(8)
	seen.append(_measure("shown"))
	# turn 2, the order of events the trace read: the refill, a sort in passing
	# at the widest chip's width (two lines), the fit reading that height, the
	# chips sorted back onto one line at the full width — then the frames run
	_strip.set_rows(_rows("Soult reaches Franconia in 2 turns", "History judges in 43 turns"))
	_strip.size = Vector2(_strip.widest_chip(), _strip.size.y)
	_sort_now()
	var passing := _measure("in passing")
	_fit()
	_sort_now()
	await _frames(12)
	seen.append(passing)
	seen.append(_measure("settled"))
	var f := FileAccess.open(_out, FileAccess.WRITE)
	f.store_string(JSON.stringify({"done": true, "mode": mode, "listens": listens,
			"states": seen, "fits": _fits}))
	f.close()
	quit(0)
