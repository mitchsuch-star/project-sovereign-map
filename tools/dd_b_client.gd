# DD-B "The fresh-eyes campaign" — a player's hands on the real client
# (Pre-Deploy S13, Slice 1, October 14, 2026).
#
# The players of DD-B see exactly what a player sees and act only as a player
# can. This SceneTree script boots the game as it launches — the title screen,
# `main_menu.tscn`, whose real client talks to a sandboxed backend — in a
# 5120x1440 window parked past the desktop, at the Interface Scale a player at
# that screen gets (the menu derives it: `UiSettings.derive_ui_scale_for`
# gives 1.4), from a FIRST launch (an empty in-memory `UiSettings`, `_persist`
# false: the scale card, the parser hint and the tutor are not marked seen).
#
# Then it polls `<run>/inbox/NNNN.json` for one action at a time. For each it
# acts as a player would — through real input events (`push_input`) or the
# control's own road — settles (the API idle, then 20 frames, then 600 ms of
# real time: entrances animate in real time), and writes
#   <run>/frames/NNNN.png       the full frame
#   <run>/frames/NNNN_view.jpg  2560 wide, for reading
#   <run>/state/NNNN.json       what the frame shows (below)
# Frame 0000 is the boot (the title screen, the backend answered).
#
# The actions (`tools/dd_b_play.py act` writes them):
#   type <text>        the command line takes the text, key by key, and Enter
#   click <words>      the ONE visible control (a button, a chip, a [url] link)
#                      whose text holds the words, pressed by a real click at
#                      its centre (a link by its own meta_clicked road); an
#                      error when none or several match, naming them;
#                      `click#N <words>` picks the N-th (1-based).
#                      A bracketed glyph link ([+], [-]) has no text of its
#                      own (S14G-I1): it is listed as an ICON — its glyph,
#                      the line it stands on and its measured rect — and
#                      named by the glyph with the line's words:
#                      `click + gold`, `click - on the Britain gold line`
#   click_at <x> <y>   a real click at logical px (the state's `factor` says
#                      how a view-JPEG pixel converts)
#   ctrlclick <words>  `click`, with Ctrl held on the mouse press and release
#   ctrlclick_at <x> <y>  `click_at`, with Ctrl held
#   key <K>            Escape, Enter, T, Alt+T, F1, Ctrl+A …
#   scroll <x> <y> up|down <n>
#   look               no action, a fresh frame
#   quit               the last state, then the engine exits
#
# The state record: every visible text row with its rect and layer, grouped
# by surface (the CanvasLayer it stands on, or the war room's own pane); every
# visible button, chip and link with its text, rect and disabled state (a
# bracketed glyph link — kind "icon" — with its glyph, its line and its
# measured rect); the map's drawn place names and pieces with their screen rects; which screens,
# popups and the region panel are open; the focus; the command line's text;
# the command window's last 12 lines; every backend reply the action drew
# (`responses`; a typed line's own is `reply`).
#
# Rails: it refuses the player's 8005; UiSettings is in memory only; the
# window is parked past the desktop and takes no OS focus; an idle engine
# (no action for IDLE_QUIT_S) writes a last state and quits.
#
#   SOVEREIGN_PORT=<sandbox port> DD_B_RUN=<run dir> \
#   <godot> --audio-driver Dummy --windowed --resolution 5120x1440 \
#           --position 5200,20 --path godot-client/project-sovereign \
#           --script <abs>/tools/dd_b_client.gd
extends SceneTree

const MENU_SCENE := "res://scenes/main_menu.tscn"
const WINDOW := Vector2i(5120, 1440)
const PARKED := Vector2i(5200, 20)


func _window() -> Vector2i:
	"""The run's window: WINDOW, or `DD_B_WINDOW=WxH` (row PW — a maximised game
	on this monitor is 5120 x 1377: the title bar and the taskbar taken off)."""
	var asked := OS.get_environment("DD_B_WINDOW").split("x")
	if asked.size() == 2 and asked[0].is_valid_int() and asked[1].is_valid_int():
		return Vector2i(int(asked[0]), int(asked[1]))
	return WINDOW
const SETTLE_FRAMES := 20
const SETTLE_REAL_MS := 600
const IDLE_MS := 120000
const BOOT_MS := 120000
const SCENE_CHANGE_MS := 30000
const VIEW_WIDTH := 2560
const IDLE_QUIT_S := 2700.0
const TERMINAL_TAIL := 12
const MODAL_COVER := 0.95
const MAX_TEXT := 4000
# S14e (October 24, 2026): a control's text was cut at 120 characters, so a
# long chip (the Cabinet's instruments, after DDB-31 lengthened them) read as
# clipped in the record while the real chip wraps — half of a filed row was
# the instrument's own. The cap now holds the longest chip whole.
const MAX_CONTROL_TEXT := 600
# S14G-I1 (Pre-Deploy S14h part 2, October 26, 2026): the words `click` skips
# when it matches an icon ("click + on the Britain gold line" asks for the
# "+" whose line holds "britain" and "gold").
const ICON_FILLER := ["on", "the", "line", "a", "of", "at", "button", "icon", "link"]
const MAX_ICON_LINE := 120
const _SKIP_KEYS := ["message", "success", "game_state", "new_state"]

var _run_dir := ""
var _n := 0
var _responses: Array = []
var _hooked: Array = []
# Row FUN, FUN-4 (FUNB6-37, December 8, 2026): each action's requests, by the
# api client's own counts — when each went out and when the client fell idle
# (ms from the action's start), so a list drawn late or not at all is on the
# record with its timing.
var _act_t0 := 0
var _req_trace: Array = []
var _req_seen: Dictionary = {}
var _req_busy := false
var _last_action_ms := 0
var _quitting := false
var _boot_scale := 0.0
var _derived_scale := 0.0
var _url_re := RegEx.create_from_string("(?s)\\[url(?:=([^\\]]*))?\\](.*?)\\[/url\\]")
var _tag_re := RegEx.create_from_string("\\[[^\\]]*\\]")
var _img_re := RegEx.create_from_string("(?s)\\[img[^\\]]*\\].*?\\[/img\\]")
var _ws_re := RegEx.create_from_string("\\s+")
# S14G-I1: a glyph link's text is a bracketed symbol ("[+]", "[-]") — no
# letter or digit, so a tag ("[b]", "[color=#fff]", "[/url]") never is one.
var _bbtag_re := RegEx.create_from_string("\\[/?[A-Za-z][^\\]]*\\]")
var _glyph_re := RegEx.create_from_string("^\\[([^\\sA-Za-z0-9\\[\\]=/]{1,3})\\]$")
var _glyph_any_re := RegEx.create_from_string("\\[[^\\sA-Za-z0-9\\[\\]=/]{1,3}\\]")
var _lead_sym_re := RegEx.create_from_string("^[\\s*\\-•·▸▾>]+")
var _sv_display_cache: Dictionary = {}
# Row PW: the moves seen while the last action settled (`_settle`).
var _settle_moves: Array = []
var _settle_frame := 0
# Row PW part 2: the enemy's moves played on the map (`main.gd::_pw_play_then_report`)
const REPLAY_MAX_MS := 8000
var _replay_seen := false
var _replay_shot := {}
var _replay_frames: Array = []
var _replay_beat_seen := -1
var _replay_beat_frames := 0
const SETTLE_GRACE := 2


func _init():
	# A FIRST launch: nothing stored, nothing seen; nothing written to disk.
	UiSettings._cfg = ConfigFile.new()
	var settings_class: Variant = UiSettings
	settings_class.set("_persist", false)
	# Row PW (November 18, 2026 — the first playtest): the player's OWN Interface
	# Scale. The player who found the oversized war window and the bobbing table
	# plays at 1.8 on this 5120x1440 screen (a logical view of 2844 x 800), a
	# size no measure had stood at (the derived 1.4, and 1.0 / 2.0 by hand).
	# `DD_B_UI_SCALE=1.8` boots the run at a stored scale, as that player's
	# settings file does (the scale card acknowledged); unset, a first launch.
	var own_scale := OS.get_environment("DD_B_UI_SCALE")
	if own_scale.is_valid_float():
		UiSettings._cfg.set_value("display", "ui_scale", float(own_scale))
		UiSettings._cfg.set_value("display", "ui_scale_auto", false)
		UiSettings._cfg.set_value("display", "scale_acknowledged", true)
		# ...and a PLAYER's default where a harness's differs (`UiSettings.
		# harness_active`): one click sends a plain move — what that player's
		# game does. (The idle-corps warning stays off, as under every harness:
		# a walk that means to meet it switches it on.)
		UiSettings._cfg.set_value("orders", "confirm_every_order", false)
		UiSettings._cfg.set_value("orders", "card_waits_for_quote", true)
		# row PW part 2: and the enemy's moves are played on the map before the
		# report opens (a harness's default is off: its scripts read the report
		# the moment the turn ends)
		UiSettings._cfg.set_value("orders", "play_enemy_moves", true)
	# Row FUN, FUN-4 (December 8, 2026): `DD_B_TEXT_SIZE=1.3` boots the run at a
	# stored text size, as a player's settings file does (main applies it at
	# boot); unset, the shipped 115 % (UiSettings.DEFAULT_TEXT_SIZE).
	var own_text := OS.get_environment("DD_B_TEXT_SIZE")
	if own_text.is_valid_float():
		UiSettings._cfg.set_value("display", "text_size", float(own_text))
	# Row IC, Session 2: `DD_B_READBACK=1` shows the reading under the command
	# line as a player's game does (a harness's default is off - `UiSettings.
	# get_readback` - so the walks before it read the line alone): the rows
	# "Taken", "Not taken", "Enter sends" are what that walk is there to press.
	if OS.get_environment("DD_B_READBACK") == "1":
		UiSettings._cfg.set_value("display", "readback", true)
	_run.call_deferred()


# ── the run ─────────────────────────────────────────────────────────────────

func _run() -> void:
	_run_dir = OS.get_environment("DD_B_RUN").replace("\\", "/")
	if _run_dir == "":
		push_error("[DD-B] DD_B_RUN is not set")
		quit(2)
		return
	for sub in ["inbox", "frames", "state"]:
		DirAccess.make_dir_recursive_absolute(_run_dir + "/" + sub)
	if Utils.backend_url().ends_with(":8005"):
		_write_json(_run_dir + "/state/0000.json",
				{"n": 0, "ok": false, "error": "refused: SOVEREIGN_PORT points at the player's 8005"})
		quit(1)
		return
	root.mode = Window.MODE_WINDOWED
	root.unfocusable = OS.get_environment("DD_B_FOCUSABLE") != "1"
	root.position = PARKED
	root.size = _window()
	await _frames(10)
	var menu: Node = (load(MENU_SCENE) as PackedScene).instantiate()
	root.add_child(menu)
	current_scene = menu
	# The menu answers once the war office does (its Begin is disabled until).
	var start := Time.get_ticks_msec()
	while Time.get_ticks_msec() - start < BOOT_MS:
		await process_frame
		if bool(menu.get("_backend_up")):
			break
	_boot_scale = root.content_scale_factor
	_derived_scale = UiSettings.derive_ui_scale_for(_window().x, _window().y,
			float(DisplayServer.screen_get_dpi(DisplayServer.window_get_current_screen())))
	await _settle()
	var rec := {"n": 0, "action": "boot", "ok": bool(menu.get("_backend_up")),
			"error": "" if bool(menu.get("_backend_up")) else "the menu never heard the war office",
			"note": "the title screen, a first launch"}
	_record(rec, 0)
	_n = 1
	_last_action_ms = Time.get_ticks_msec()
	while not _quitting:
		var path := "%s/inbox/%04d.json" % [_run_dir, _n]
		if FileAccess.file_exists(path):
			var req = _read_json(path)
			var action := str(req.get("action", "")) if req is Dictionary else ""
			await _do(action)
			_last_action_ms = Time.get_ticks_msec()
			_n += 1
		else:
			if Time.get_ticks_msec() - _last_action_ms > int(IDLE_QUIT_S * 1000.0):
				await _do("quit idle")
				break
			await create_timer(0.1).timeout


func _do(action: String) -> void:
	var t0 := Time.get_ticks_msec()
	_hook_api()
	_responses = []
	_act_t0 = t0
	_req_trace = []
	_trace_requests(true)
	var tail_before := _terminal_text()
	var msgs_before := _log_messages()
	var rec := {"n": _n, "action": action, "ok": true, "error": "", "note": ""}
	_replay_seen = false       # row PW part 2: this action's own telling of the turn, if any
	_replay_shot = {}
	_replay_frames = []
	_replay_beat_seen = -1
	var words := action.strip_edges()
	var verb := words.get_slice(" ", 0).to_lower()
	var rest := words.substr(verb.length()).strip_edges()
	if verb == "type":
		await _act_type(rest, rec)
	elif verb == "draft":
		# Row IC, Session 2: the words typed on the command line and NOT sent -
		# what a player sees before Enter (the read-back's rows under the line).
		await _act_type(rest, rec, false)
	elif verb == "click" or verb.begins_with("click#"):
		var pick := 0
		if verb.begins_with("click#"):
			pick = int(verb.substr(6))
		await _act_click_words(rest, pick, rec)
	elif verb == "ctrlclick":
		# Row IC, directives: `click` with Ctrl held (a Ctrl-click ticks a marshal
		# into an order, or sends it to the standing list).
		await _act_click_words(rest, 0, rec, true)
	elif verb == "ctrlclick_at":
		var cp2 := rest.split(" ", false)
		if cp2.size() != 2 or not cp2[0].is_valid_float() or not cp2[1].is_valid_float():
			_err(rec, "ctrlclick_at wants two numbers: ctrlclick_at <x> <y> (logical px)")
		else:
			await _act_click_at(Vector2(float(cp2[0]), float(cp2[1])), rec, true)
	elif verb == "click_at":
		var p := rest.split(" ", false)
		if p.size() != 2 or not p[0].is_valid_float() or not p[1].is_valid_float():
			_err(rec, "click_at wants two numbers: click_at <x> <y> (logical px)")
		else:
			await _act_click_at(Vector2(float(p[0]), float(p[1])), rec)
	elif verb == "rightclick_at":
		# Row IC, Session 2: the RIGHT button at a point - with a corps selected, a
		# province's march card ("show me the order first").
		var rp := rest.split(" ", false)
		if rp.size() != 2 or not rp[0].is_valid_float() or not rp[1].is_valid_float():
			_err(rec, "rightclick_at wants two numbers: rightclick_at <x> <y> (logical px)")
		else:
			await _act_click_at(Vector2(float(rp[0]), float(rp[1])), rec, false, true)
	elif verb == "click_mark":
		# Row IC, Session 2: a click on a standing order's mark on the map, at a
		# point of it where the click IS the mark's - the map's own hover reading
		# decides (a piece, a label or the near-grab of a piece takes the click
		# everywhere else, and a mark often runs under a neighbour's label).
		var at := _clear_point_on_mark(rest.strip_edges())
		if at.x < 0.0:
			_err(rec, "no clear point on %s's mark (no standing order on the map, or pieces cover it)" % rest)
		else:
			await _act_click_at(at, rec)
	elif verb == "fail_next":
		# Row FUN, FUN-4 (FUNB6-37): `fail_next /directive_quote 1` — the api
		# client answers the next N requests to that endpoint as timed out,
		# unsent, by a real timeout's road (`api_client.gd` `fail_next`); the
		# action after it meets a read that is lost on purpose.
		var fp := rest.split(" ", false)
		var fcs: Node = current_scene
		var fapi = fcs.get("api_client") if fcs != null and is_instance_valid(fcs) else null
		if fp.size() != 2 or not fp[1].is_valid_int():
			_err(rec, "fail_next wants an endpoint and a count: fail_next /directive_quote 1")
		elif fapi == null or not is_instance_valid(fapi) or not (fapi.get("fail_next") is Dictionary):
			_err(rec, "fail_next: the game's api client has no fail_next seam")
		else:
			(fapi.get("fail_next") as Dictionary)[fp[0]] = int(fp[1])
			rec["note"] = "the next %d request(s) to %s are answered as timed out" % [int(fp[1]), fp[0]]
	elif verb == "key":
		await _act_key(rest, rec)
	elif verb == "scroll":
		await _act_scroll(rest, rec)
	elif verb == "hover":
		# Row PW: the cursor brought to rest at a point, nothing pressed — what a
		# player sees BEFORE he clicks (the piece's ring, the order's tag).
		var hp := rest.split(" ", false)
		if hp.size() != 2 or not hp[0].is_valid_float() or not hp[1].is_valid_float():
			_err(rec, "hover wants two numbers: hover <x> <y> (logical px)")
		else:
			_motion(Vector2(float(hp[0]), float(hp[1])))
			await _frames(30)   # past the order's dwell (0.15 s) and its one GET
			rec["note"] = "the cursor rests at (%d, %d)" % [int(float(hp[0])), int(float(hp[1]))]
	elif verb in ["whover", "wclick", "wrclick"]:
		# Row FUN, FUN-1 (November 25, 2026): the same gestures by a REAL mouse's
		# road — window pixels through `Input.parse_input_event`, which the
		# window's stretch divides back by the Interface Scale. Every other verb
		# hands the viewport logical points (`push_input(ev, true)`) and skips
		# that step, so no driven test had clicked as the player's mouse does.
		var wp := rest.split(" ", false)
		if wp.size() != 2 or not wp[0].is_valid_float() or not wp[1].is_valid_float():
			_err(rec, "%s wants two numbers: %s <x> <y> (logical px)" % [verb, verb])
		else:
			var wat := Vector2(float(wp[0]), float(wp[1]))
			if verb == "whover":
				_win_motion(wat)
				await _frames(30)   # past the order's dwell (0.15 s) and its one GET
				rec["note"] = "the cursor rests at (%d, %d), by the window's road" % [int(wat.x), int(wat.y)]
			else:
				var wunder := _cover_at(wat, null)
				await _win_click(wat, verb == "wrclick")
				rec["note"] = "%sclicked at (%d, %d) by the window's road%s" % [
					"right-" if verb == "wrclick" else "", int(wat.x), int(wat.y),
					(" on " + wunder) if wunder != "" else ""]
	elif verb == "endturn_skip":
		# Row PW part 2: End Turn, then a key while the map is telling the turn
		# (`main.gd::_pw_play_then_report`) — a player's skip. The record's
		# `replay.skipped` says the press ended it.
		await _act_click_words("End Turn", 0, rec)
		var waited_from := Time.get_ticks_msec()
		while not _replay_running() and Time.get_ticks_msec() - waited_from < 20000:
			await process_frame
		if _replay_running():
			_replay_seen = true
			await _frames(12)
			# (the part's review) `endturn_skip shift …`: a modifier alone is no
			# answer — Shift first, and the record says the map was still telling
			# (`shift_left_it_running`); `endturn_skip [shift] click X Y`: a real
			# click on the map while it is told — the press must end the telling
			# and pick nothing under the cursor. Bare: Space.
			var how := rest.strip_edges()
			if how.begins_with("shift"):
				await _push_key(KEY_SHIFT, false, false, true, 0)
				await _frames(4)
				rec["shift_left_it_running"] = _replay_running()
				rec["note"] = str(rec.get("note", "")) + " · pressed Shift (still telling: %s)" % str(rec["shift_left_it_running"])
				how = how.substr(5).strip_edges()
			if how.begins_with("click"):
				var xy := how.split(" ", false)
				var at := Vector2(float(xy[1]), float(xy[2])) if xy.size() >= 3 else Vector2(1400.0, 400.0)
				rec["click_found_it_running"] = _replay_running()
				await _real_click(at)
				rec["note"] = str(rec.get("note", "")) + " · clicked the map at (%d, %d) while it told the turn" % [int(at.x), int(at.y)]
			else:
				_push_key(KEY_SPACE, false, false, false, 32)
				rec["note"] = str(rec.get("note", "")) + " · pressed Space while the map told the turn"
		else:
			rec["note"] = str(rec.get("note", "")) + " · the map told nothing this turn (no skip to press)"
	elif verb == "clickshots":
		# Row PW part 3: a click, then a strip of frames WHILE the board moves
		# (a march is over before an action's own frame is taken):
		# `clickshots <x> <y> [n=5] [gap_ms=220]` — the frames are JPEG crops of
		# the map round the click (`shots`), each with its age in ms.
		var cp := rest.split(" ", false)
		if cp.size() < 2 or not cp[0].is_valid_float() or not cp[1].is_valid_float():
			_err(rec, "clickshots wants: clickshots <x> <y> [n] [gap_ms]")
		else:
			var at := Vector2(float(cp[0]), float(cp[1]))
			var shots_n: int = clampi(int(cp[2]) if cp.size() > 2 and cp[2].is_valid_int() else 5, 1, 12)
			var gap_ms: int = clampi(int(cp[3]) if cp.size() > 3 and cp[3].is_valid_int() else 220, 40, 2000)
			await _real_click(at)
			var began := Time.get_ticks_msec()
			var shots: Array = []
			for i in range(shots_n):
				while Time.get_ticks_msec() - began < (i + 1) * gap_ms:
					await process_frame
				var img := root.get_texture().get_image()
				var k: float = float(img.get_width()) / maxf(root.get_visible_rect().size.x, 1.0)
				var box := Rect2i(int((at.x - 420.0) * k), int((at.y - 230.0) * k), int(840.0 * k), int(460.0 * k)) \
					.intersection(Rect2i(Vector2i.ZERO, img.get_size()))
				var crop := img.get_region(box)
				crop.resize(1120, int(1120.0 * float(box.size.y) / float(maxi(box.size.x, 1))), Image.INTERPOLATE_BILINEAR)
				var rel := "frames/%04d_shot%d.jpg" % [_n, i + 1]
				crop.save_jpg("%s/%s" % [_run_dir, rel], 0.85)
				shots.append({"file": rel, "ms": Time.get_ticks_msec() - began})
			rec["shots"] = shots
			rec["note"] = "clicked at (%d, %d) and took %d frames while the board moved" % [int(at.x), int(at.y), shots_n]
	elif verb == "still":
		await _act_still(rest, rec)
	elif verb == "look":
		rec["note"] = "a fresh frame"
	elif verb == "quit":
		_quitting = true
		rec["note"] = "the engine quits" + (" (idle)" if rest == "idle" else "")
	else:
		_err(rec, "unknown action %s — the actions: type, click, click#N, ctrlclick, click_at, ctrlclick_at, clickshots, hover, key, scroll, still, look, endturn_skip" % verb)
	var t1 := Time.get_ticks_msec()
	_settle_moves = []
	_settle_frame = 0
	if not _quitting:
		await _settle_after()
	# Row PW part 2: what the map's telling of the enemy's moves showed
	if _replay_seen and _main() != null and _main().get("_pw_last_replay") is Dictionary:
		rec["replay"] = (_main().get("_pw_last_replay") as Dictionary).duplicate(true)
		rec["replay_frames"] = _replay_frames.duplicate()
	# Row PW: what moved while the action settled. The first frames are the
	# window taking its place (a panel that did not exist has no "before", so an
	# opening is no move); anything after frame SETTLE_GRACE is a window moving
	# under the player's eye.
	var late: Array = _settle_moves.filter(func(m): return int(m["frame"]) > SETTLE_GRACE)
	if not late.is_empty():
		rec["settle_moves"] = late
	# Row PW: what stands PAST THE SCREEN once the action has settled (the first
	# playtest: "clicking war detail makes a popup buigger than screen").
	var beyond := _off_screen()
	if not beyond.is_empty():
		rec["off_screen"] = beyond
	var tail_after := _terminal_text()
	rec["terminal_new"] = _new_lines(tail_before, tail_after)
	# Row FUN, FUN-4 (December 8, 2026): the count of the log's new lines,
	# uncapped (`terminal_new` keeps the last 80) — the turn diet's measure
	# reads how many lines a turn prints into the log.
	rec["terminal_new_count"] = _new_count(msgs_before, _log_messages())
	rec["responses"] = _responses.duplicate()
	_trace_requests()
	rec["requests"] = _req_trace.duplicate()
	if verb == "type":
		rec["reply"] = _reply_of(_responses)
	rec["durations_ms"] = {"act": t1 - t0, "settle": Time.get_ticks_msec() - t1}
	_record(rec, _n)
	if _quitting:
		await _frames(2)
		quit(0)


# ── the actions ─────────────────────────────────────────────────────────────

func _act_type(text: String, rec: Dictionary, send: bool = true) -> void:
	var main := _main()
	var input: LineEdit = main.get("command_input") if main != null else null
	if input == null or not input.is_visible_in_tree():
		_err(rec, "the command line is not on screen")
		return
	if not input.editable:
		_err(rec, "the command line is not taking orders now (it is disabled)")
		return
	if text == "":
		_err(rec, "type wants the words to type")
		return
	var how := []
	if not input.has_focus():
		# A click at the line's right end: the caret lands after any text.
		var r := input.get_global_rect()
		await _real_click(Vector2(r.end.x - 6.0, r.get_center().y))
		if not input.has_focus():
			input.grab_focus()
			how.append("focus by grab_focus (the click did not focus the line)")
	_restore_editing(rec)
	# Typed at the caret, as a player's keys land: a click into an unfocused
	# line put it at the end; a selection the player made (Ctrl+A) is
	# replaced by the first key.
	var base := input.text
	var at := input.caret_column
	if input.has_selection():
		at = input.get_selection_from_column()
		base = input.text.substr(0, at) + input.text.substr(input.get_selection_to_column())
	var expected := base.substr(0, at) + text + base.substr(at)
	var k := 0
	for ch in text:
		var ev := InputEventKey.new()
		ev.unicode = ch.unicode_at(0)
		ev.pressed = true
		root.push_input(ev, true)
		var up := ev.duplicate() as InputEventKey
		up.pressed = false
		root.push_input(up, true)
		k += 1
		if k % 8 == 0:
			await process_frame
	await _frames(2)
	if input.text != expected:
		# The keystrokes did not land as typed: the control's own road.
		input.text = expected
		input.caret_column = at + text.length()
		how.append("typed by the line's own road (the keystrokes did not land)")
	if not send:
		# `draft`: the line stands as typed; wait past the read-back's rest
		# (0.22 s) and its one GET, so the frame shows the reading
		await _frames(60)
		rec["typed"] = expected
		rec["note"] = "typed, not sent" + ("; " + "; ".join(how) if not how.is_empty() else "")
		return
	var sent_before := _sent("/command")
	await _push_key(KEY_ENTER, false, false, false, 0)
	await _frames(3)
	if input.text == expected and _sent("/command") == sent_before and input.is_visible_in_tree():
		input.text_submitted.emit(input.text)
		how.append("sent by the line's own road (Enter did not submit)")
	rec["typed"] = expected
	rec["note"] = "typed and Enter" + ("; " + "; ".join(how) if not how.is_empty() else "")


func _act_click_words(words: String, pick: int, rec: Dictionary, ctrl: bool = false) -> void:
	if words == "":
		_err(rec, "click wants the words on the control")
		return
	var want := _squash(words)
	var controls := _controls(true)
	# S14G-I1: a bracketed glyph link is an icon (no text): `click +` names it
	# before any control whose text merely HOLDS a "+" ("+ Add demand"), so the
	# icons are their own tier between the exact text and the contained one.
	var tiers := [[], [], [], []]
	for c in controls:
		var t := _squash(str(c["text"]))
		if t != "" and t == want:
			tiers[0].append(c)
		elif str(c["kind"]) == "icon" and _icon_matches(c, want):
			tiers[1].append(c)
		elif t != "" and t.find(want) >= 0:
			tiers[2].append(c)
		elif t == "" and _squash(str(c.get("tooltip", ""))).find(want) >= 0:
			tiers[3].append(c)
	var found: Array = []
	for tier in tiers:
		if not tier.is_empty():
			found = tier
			break
	if found.is_empty():
		_err(rec, "no visible control's text holds \"%s\"" % words)
		rec["candidates"] = []
		return
	if found.size() > 1 and pick == 0:
		_err(rec, "%d controls match \"%s\" — pick one with click#N" % [found.size(), words])
		rec["candidates"] = _describe(found)
		return
	if pick > found.size() or pick < 0:
		_err(rec, "click#%d: only %d controls match \"%s\"" % [pick, found.size(), words])
		rec["candidates"] = _describe(found)
		return
	var c: Dictionary = found[maxi(pick, 1) - 1]
	rec["pressed"] = _describe([c])[0]
	if bool(c.get("disabled", false)):
		# A player can click a disabled control: nothing happens. Say so.
		await _real_click(_centre(c), ctrl)
		rec["note"] = "the control is disabled; the click did nothing" + \
				(" (its reason: %s)" % c["tooltip"] if str(c.get("tooltip", "")) != "" else "")
		return
	if str(c["kind"]) == "link" or str(c["kind"]) == "icon":
		var rtl: RichTextLabel = c["_node"]
		rtl.meta_clicked.emit(c["meta_value"])
		rec["note"] = "pressed the link by its own road (meta_clicked)"
		return
	var node: Control = c["_node"]
	var hit := {"pressed": false}
	var on_pressed := func(): hit["pressed"] = true
	var on_input := func(ev):
		if ev is InputEventMouseButton and (ev as InputEventMouseButton).pressed:
			hit["pressed"] = true
	if node is BaseButton:
		(node as BaseButton).pressed.connect(on_pressed)
		(node as BaseButton).button_down.connect(on_pressed)
	else:
		node.gui_input.connect(on_input)
	var at := _centre(c)
	var cover := _cover_at(at, node)
	await _real_click(at, ctrl)
	if is_instance_valid(node):
		if node is BaseButton:
			if (node as BaseButton).pressed.is_connected(on_pressed):
				(node as BaseButton).pressed.disconnect(on_pressed)
			if (node as BaseButton).button_down.is_connected(on_pressed):
				(node as BaseButton).button_down.disconnect(on_pressed)
		elif node.gui_input.is_connected(on_input):
			node.gui_input.disconnect(on_input)
	if bool(hit["pressed"]) or not is_instance_valid(node):
		rec["note"] = "%sclicked at (%d, %d)" % ["ctrl-" if ctrl else "", int(at.x), int(at.y)]
		return
	# The click did not reach it: record what took it, then press it by its
	# own road so the run goes on — the fallback is itself a finding.
	rec["click_taken_by"] = cover
	if node is BaseButton:
		var b := node as BaseButton
		if b.toggle_mode:
			b.button_pressed = not b.button_pressed
		b.pressed.emit()
	else:
		for pressed in [true, false]:
			var ev := InputEventMouseButton.new()
			ev.button_index = MOUSE_BUTTON_LEFT
			ev.pressed = pressed
			ev.position = node.size * 0.5
			ev.global_position = at
			node.gui_input.emit(ev)
	rec["note"] = "the click at (%d, %d) did not reach it (taken by %s); pressed by its own road" % [
			int(at.x), int(at.y), cover if cover != "" else "nothing"]


# ── Row PW: does the screen stand still? ─────────────────────────────────────
# The first playtest: "some screens bobble up and down". A frame is one sample
# of every window on the screen — each visible panel's rect, each scroll's
# offset and its page; `still <frames>` (default 90) takes that many in a row
# with NOTHING pressed and records every frame on which a sample differs from
# the one before, and by how much. A screen that has opened and come to rest
# reports no change; a panel that re-fits itself after it is shown, or a scroll
# that trades a row with a cue, reports each move with its frame.

func _still_sample() -> Dictionary:
	"""Every WINDOW on the screen — a visible panel standing directly on a
	CanvasLayer — with its rect, and inside it each scroll's offset and height.
	Only windows are walked (a few hundred nodes), never the whole tree."""
	var out := {}
	var layers: Array = []
	_collect_layers(root, layers, 0)
	for layer in layers:
		if not (layer as CanvasLayer).visible:
			continue
		for child in layer.get_children():
			if not (child is Control) or not (child as Control).visible:
				continue
			if not (child is PanelContainer or child is Panel):
				continue
			var c: Control = child
			# A window is on the screen once it is SEEN: one still held unseen as
			# it opens (`Utils.motion_open`'s hold, alpha 0) may lay itself out.
			if c.modulate.a < 0.05:
				continue
			var path := str(layer.name) + "/" + str(c.name)
			var r := c.get_global_rect()
			out["panel " + path] = [roundi(r.position.x), roundi(r.position.y), roundi(r.size.x), roundi(r.size.y)]
			_sample_scrolls(c, path, out, 0)
	return out


func _off_screen() -> Array:
	"""Every WINDOW (a visible panel standing directly on a CanvasLayer) that
	reaches past the view, with how far on each side — [{"what", "rect",
	"past": {"left", "top", "right", "bottom"}}]. A pixel of rounding is not
	counted. The map's own layer 0 furniture is the HUD's, measured too."""
	var out: Array = []
	var view := root.get_visible_rect().size
	var layers: Array = []
	_collect_layers(root, layers, 0)
	for layer in layers:
		if not (layer as CanvasLayer).visible:
			continue
		for child in layer.get_children():
			if not (child is Control) or not (child as Control).visible:
				continue
			if not (child is PanelContainer or child is Panel):
				continue
			var c: Control = child
			if c.modulate.a < 0.05:
				continue
			var r := c.get_global_rect()
			var past := {}
			if r.position.x < -1.0:
				past["left"] = roundi(-r.position.x)
			if r.position.y < -1.0:
				past["top"] = roundi(-r.position.y)
			if r.end.x > view.x + 1.0:
				past["right"] = roundi(r.end.x - view.x)
			if r.end.y > view.y + 1.0:
				past["bottom"] = roundi(r.end.y - view.y)
			if not past.is_empty():
				out.append({"what": str(layer.name) + "/" + str(c.name),
						"rect": [roundi(r.position.x), roundi(r.position.y), roundi(r.size.x), roundi(r.size.y)],
						"past": past})
	return out


func _collect_layers(node: Node, into: Array, depth: int) -> void:
	if depth > 6:
		return
	for child in node.get_children():
		if child is CanvasLayer:
			into.append(child)
		if not (child is SubViewport):
			_collect_layers(child, into, depth + 1)


func _sample_scrolls(node: Node, path: String, out: Dictionary, depth: int) -> void:
	if depth > 12:
		return
	for child in node.get_children():
		if not (child is Control) or not (child as Control).visible:
			continue
		if child is ScrollContainer:
			var sc: ScrollContainer = child
			out["scroll " + path + "/" + str(sc.name)] = [sc.scroll_vertical, roundi(sc.size.y)]
		elif child is RichTextLabel and (child as RichTextLabel).scroll_active:
			var bar := (child as RichTextLabel).get_v_scroll_bar()
			out["text " + path + "/" + str(child.name)] = [roundi(bar.value), roundi((child as Control).size.y)]
		_sample_scrolls(child, path, out, depth + 1)


func _act_still(spec: String, rec: Dictionary) -> void:
	var frames := 90
	if spec.strip_edges().is_valid_int():
		frames = clampi(int(spec.strip_edges()), 10, 600)
	var before := _still_sample()
	var changes: Array = []
	for i in range(frames):
		await process_frame
		var now := _still_sample()
		for key in now:
			if before.has(key) and before[key] != now[key]:
				if changes.size() < 60:
					changes.append({"frame": i + 1, "what": key, "from": before[key], "to": now[key]})
		before = now
	var moved := {}
	for ch in changes:
		moved[ch["what"]] = int(moved.get(ch["what"], 0)) + 1
	rec["still"] = {"frames": frames, "changes": changes, "moved": moved}
	rec["note"] = ("stood still for %d frames" % frames) if changes.is_empty() \
		else ("MOVED: %d change(s) in %d frames — %s" % [changes.size(), frames, ", ".join(PackedStringArray(moved.keys()))])


func _act_click_at(at: Vector2, rec: Dictionary, ctrl: bool = false, right: bool = false) -> void:
	var view := root.get_visible_rect().size
	if at.x < 0 or at.y < 0 or at.x > view.x or at.y > view.y:
		_err(rec, "(%d, %d) is off the screen (%d x %d logical px)" % [int(at.x), int(at.y), int(view.x), int(view.y)])
		return
	var under := _cover_at(at, null)
	await _real_click(at, ctrl, right)
	rec["note"] = "%sclicked at (%d, %d)%s" % ["ctrl-" if ctrl else ("right-" if right else ""), int(at.x), int(at.y), (" on " + under) if under != "" else ""]


func _act_key(spec: String, rec: Dictionary) -> void:
	if spec == "":
		_err(rec, "key wants a key: Escape, Enter, T, Alt+T, F1 …")
		return
	var parts := spec.split("+", false)
	var name := parts[parts.size() - 1].strip_edges()
	var alt := false
	var ctrl := false
	var shift := false
	for i in range(parts.size() - 1):
		var m := parts[i].strip_edges().to_lower()
		if m == "alt":
			alt = true
		elif m == "ctrl" or m == "control":
			ctrl = true
		elif m == "shift":
			shift = true
		else:
			_err(rec, "unknown modifier %s (Alt, Ctrl, Shift)" % parts[i])
			return
	var aliases := {"esc": "Escape", "return": "Enter", "del": "Delete", "pgup": "PageUp", "pgdn": "PageDown",
			"space": "Space", "tab": "Tab"}
	if aliases.has(name.to_lower()):
		name = aliases[name.to_lower()]
	var code := OS.find_keycode_from_string(name)
	if code == KEY_NONE:
		_err(rec, "unknown key %s" % name)
		return
	_restore_editing(rec)
	var uni := 0
	if name.length() == 1 and not ctrl and not alt:
		uni = (name.to_upper() if shift else name.to_lower()).unicode_at(0)
	elif name == "Space" and not ctrl and not alt:
		uni = 32
	await _push_key(code, alt, ctrl, shift, uni)
	rec["note"] = "pressed %s" % spec
	if ctrl and not alt and name.to_lower() == "a":
		# S15H-5 (November 6, 2026): the select-all a typed line replaces raced
		# the parked window's editing state (one hook run in three typed "end
		# turn" beside the stray letter instead of over it). When the keystroke
		# did not select, the control's own road selects, and the note says so.
		var main := _main()
		var input: LineEdit = main.get("command_input") if main != null else null
		if input != null and input.has_focus() and input.text != "" and not input.has_selection():
			await _frames(2)
			if not input.has_selection():
				input.select_all()
				rec["note"] = str(rec["note"]) + " (the key did not select — selected by the control's own road)"


func _act_scroll(spec: String, rec: Dictionary) -> void:
	var p := spec.split(" ", false)
	if p.size() < 3 or not p[0].is_valid_float() or not p[1].is_valid_float() \
			or not (p[2].to_lower() in ["up", "down"]):
		_err(rec, "scroll wants: scroll <x> <y> up|down <n>")
		return
	var at := Vector2(float(p[0]), float(p[1]))
	var n := int(p[3]) if p.size() > 3 and p[3].is_valid_int() else 3
	var button := MOUSE_BUTTON_WHEEL_UP if p[2].to_lower() == "up" else MOUSE_BUTTON_WHEEL_DOWN
	_motion(at)
	await _frames(2)
	for _i in range(clampi(n, 1, 50)):
		for pressed in [true, false]:
			var ev := InputEventMouseButton.new()
			ev.button_index = button
			ev.pressed = pressed
			ev.factor = 1.0
			ev.position = at
			ev.global_position = at
			root.push_input(ev, true)
		await _frames(2)
	rec["note"] = "scrolled %s %d at (%d, %d)" % [p[2].to_lower(), n, int(at.x), int(at.y)]


# ── input ───────────────────────────────────────────────────────────────────

func _restore_editing(rec: Dictionary) -> void:
	"""The parked window never holds the OS focus (it is unfocusable, so the
	player's own keys never reach it), and Godot 4.4's LineEdit does not
	start EDITING on `grab_focus` in a window without it: the client's
	focused command line would swallow every key. A player's window holds
	the focus, so their focused line edits; the harness gives the line that
	state before a key or a typed line (`edit()`), and says so."""
	var main := _main()
	var input: LineEdit = main.get("command_input") if main != null else null
	if input != null and input.has_focus() and input.editable and not input.is_editing():
		input.edit()
		rec["editing_restored"] = true


func _motion(at: Vector2) -> void:
	var ev := InputEventMouseMotion.new()
	ev.position = at
	ev.global_position = at
	root.push_input(ev, true)


func _real_click(at: Vector2, ctrl: bool = false, right: bool = false) -> void:
	_motion(at)
	await _frames(3)
	for pressed in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_RIGHT if right else MOUSE_BUTTON_LEFT
		ev.ctrl_pressed = ctrl   # Row IC, directives: `ctrlclick` holds Ctrl
		ev.pressed = pressed
		ev.button_mask = (MOUSE_BUTTON_MASK_RIGHT if right else MOUSE_BUTTON_MASK_LEFT) if pressed else 0
		ev.position = at
		ev.global_position = at
		root.push_input(ev, true)
		await _frames(2)


func _win_point(at: Vector2) -> Vector2:
	"""Row FUN, FUN-1: a logical point as the WINDOW's pixel — where the OS
	reports a real mouse (the root's content scale divides it back)."""
	return at * maxf(root.content_scale_factor, 0.01)


func _win_motion(at: Vector2) -> void:
	"""Row FUN, FUN-1: the cursor moved by the road a real mouse takes."""
	var ev := InputEventMouseMotion.new()
	var p := _win_point(at)
	ev.position = p
	ev.global_position = p
	Input.parse_input_event(ev)


func _win_click(at: Vector2, right: bool = false) -> void:
	"""Row FUN, FUN-1: a press and release by a real mouse's road."""
	_win_motion(at)
	await _frames(3)
	for pressed in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_RIGHT if right else MOUSE_BUTTON_LEFT
		ev.pressed = pressed
		ev.button_mask = (MOUSE_BUTTON_MASK_RIGHT if right else MOUSE_BUTTON_MASK_LEFT) if pressed else 0
		var p := _win_point(at)
		ev.position = p
		ev.global_position = p
		Input.parse_input_event(ev)
		await _frames(2)


func _push_key(code: int, alt: bool, ctrl: bool, shift: bool, uni: int) -> void:
	for pressed in [true, false]:
		var ev := InputEventKey.new()
		ev.keycode = code
		ev.physical_keycode = code
		ev.alt_pressed = alt
		ev.ctrl_pressed = ctrl
		ev.shift_pressed = shift
		ev.pressed = pressed
		if pressed:
			ev.unicode = uni
		root.push_input(ev, true)
		await _frames(2)


# ── settling ────────────────────────────────────────────────────────────────

func _main() -> Node:
	var cs: Node = current_scene
	if cs == null or not is_instance_valid(cs):
		return null
	return cs if cs.get("command_input") != null else null


func _api_idle() -> bool:
	var cs: Node = current_scene
	if cs == null or not is_instance_valid(cs):
		return false
	var api = cs.get("api_client")
	if api != null and is_instance_valid(api):
		if bool(api.get("_request_in_flight")):
			return false
		var queue = api.get("_request_queue")
		if queue is Array and not (queue as Array).is_empty():
			return false
	if cs.get("_http_mode") != null and str(cs.get("_http_mode")) != "":
		return false
	return true


func _settle() -> void:
	# Row PW: every frame of the settle is sampled (`_still_sample`), so a
	# window that moves AFTER it has opened — a late re-fit, a scroll that
	# trades a row with a cue — is on the record of the action that opened it
	# (`settle_moves`), with the frame it moved on. The waits are unchanged.
	var start := Time.get_ticks_msec()
	var calm := 0
	var before := _still_sample()
	while Time.get_ticks_msec() - start < IDLE_MS:
		await process_frame
		_replay_watch()
		before = _note_moves(before)
		if _api_idle():
			calm += 1
			if calm >= SETTLE_FRAMES:
				break
		else:
			calm = 0
	var rest := Time.get_ticks_msec()
	while Time.get_ticks_msec() - rest < SETTLE_REAL_MS:
		await process_frame
		_replay_watch()
		before = _note_moves(before)
	# Row PW part 2: the map is still TELLING the turn (the pieces march, the
	# plaques stand) — the report opens when it ends. Waited out, as a player
	# who does not skip waits; then the report's own opening settles.
	var telling := Time.get_ticks_msec()
	var waited := false
	while _replay_running() and Time.get_ticks_msec() - telling < REPLAY_MAX_MS:
		waited = true
		await process_frame
		_replay_watch()
		before = _note_moves(before)
		# Row FUN, FUN-B2 (FUNB1-12): the turn's dramatic battle stands in the
		# middle of the telling (after its march, before its plaques) — the
		# telling waits for the player to close it, and so the settle ends here
		if _the_turns_battle_stands():
			break
	if waited:
		var after := Time.get_ticks_msec()
		while Time.get_ticks_msec() - after < SETTLE_REAL_MS:
			await process_frame
			before = _note_moves(before)


func _replay_running() -> bool:
	var main := _main()
	return main != null and bool(main.get("_pw_replay_running"))


func _the_turns_battle_stands() -> bool:
	var main := _main()
	if main == null:
		return false
	var battle = main.get("battle_diorama")
	return battle != null and bool(battle.visible)


func _trace_requests(start: bool = false) -> void:
	"""FUNB6-37: the api client's requests since the last look — each one sent
	(by its endpoint's count) and each turn of the client between busy and idle,
	ms from the action's start. `start`: only take the counts as they stand."""
	var cs: Node = current_scene
	if cs == null or not is_instance_valid(cs):
		return
	var api = cs.get("api_client")
	if api == null or not is_instance_valid(api):
		return
	var counts = api.get("sent_counts")
	var now := Time.get_ticks_msec() - _act_t0
	if counts is Dictionary:
		for ep in counts:
			var was := int(_req_seen.get(ep, 0))
			var got := int(counts[ep])
			if not start:
				for _k in range(was, got):
					if _req_trace.size() < 60:
						_req_trace.append({"sent": str(ep).get_slice("?", 0), "t": now})
			_req_seen[ep] = got
	var busy := bool(api.get("_request_in_flight"))
	if busy != _req_busy:
		if not start and _req_trace.size() < 60:
			_req_trace.append({"busy": busy, "t": now})
		_req_busy = busy


func _replay_watch() -> void:
	"""One frame of each beat of the telling, kept beside the action's own:
	the march mid-way, the plaques once they stand (`replay_frames`)."""
	_trace_requests()
	if not _replay_running():
		return
	_replay_seen = true
	var beat := int(_main().get("_pw_replay_beat"))
	if beat != _replay_beat_seen:
		_replay_beat_seen = beat
		_replay_beat_frames = 0
	_replay_beat_frames += 1
	var due: int = 18 if beat == 1 else 14
	if _replay_beat_frames == due and not _replay_shot.has(beat):
		_replay_shot[beat] = true
		var rel := "frames/%04d_replay%d.png" % [_n, beat]
		root.get_texture().get_image().save_png("%s/%s" % [_run_dir, rel])
		_replay_frames.append(rel)


func _note_moves(before: Dictionary) -> Dictionary:
	_settle_frame += 1
	var now := _still_sample()
	for key in now:
		if before.has(key) and before[key] != now[key] and _settle_moves.size() < 80:
			_settle_moves.append({"frame": _settle_frame, "what": key, "from": before[key], "to": now[key]})
	return now


func _settle_after() -> void:
	"""Settle; a scene change in flight (the menu's fade to the war room, the
	pause menu's road back) is waited out, then the war room's boot."""
	await _settle()
	for _round in range(3):
		var cs: Node = current_scene
		# Row PW (November 18, 2026): NO scene standing is a change in flight
		# too — the old scene freed, the next still loading. The settle now
		# samples every frame (`_still_sample`) and can end inside that gap,
		# where it used to end while the menu was still `_leaving`: the record
		# of "click Begin" was taken on an empty tree (scene '', no texts).
		if cs == null or not is_instance_valid(cs):
			var gap := Time.get_ticks_msec()
			while Time.get_ticks_msec() - gap < SCENE_CHANGE_MS:
				await process_frame
				if current_scene != null and is_instance_valid(current_scene):
					break
			await _frames(5)
			cs = current_scene
		var leaving: bool = cs != null and is_instance_valid(cs) and cs.get("_leaving") == true
		if leaving:
			var start := Time.get_ticks_msec()
			while Time.get_ticks_msec() - start < SCENE_CHANGE_MS:
				await process_frame
				if current_scene != cs:
					break
			await _frames(5)
		var main := _main()
		if main != null and not bool(main.get("_initial_map_bootstrapped")):
			var start2 := Time.get_ticks_msec()
			while Time.get_ticks_msec() - start2 < BOOT_MS:
				await process_frame
				if bool(main.get("_initial_map_bootstrapped")) and _api_idle():
					break
			await _settle()
			continue
		if leaving:
			await _settle()
			continue
		break


func _frames(n: int) -> void:
	for _i in range(n):
		await process_frame


# ── the backend's replies ───────────────────────────────────────────────────

func _hook_api() -> void:
	var cs: Node = current_scene
	if cs == null or not is_instance_valid(cs):
		return
	var api = cs.get("api_client")
	if api == null or not is_instance_valid(api) or _hooked.has(api):
		return
	if api.has_signal("response_received"):
		api.response_received.connect(_on_response)
		_hooked.append(api)


func _on_response(data) -> void:
	if not (data is Dictionary):
		return
	var d: Dictionary = data
	if not (d.has("message") or d.has("success")):
		return
	var keys: Array = []
	for k in d.keys():
		var v = d[k]
		if v != null and not (v is bool and v == false) and not _SKIP_KEYS.has(str(k)):
			keys.append(str(k))
	keys.sort()
	_responses.append({"success": d.get("success"), "message": str(d.get("message", "")).left(MAX_TEXT),
			"action": str(d.get("action", "")), "keys": keys.slice(0, 40),
			"t": Time.get_ticks_msec() - _act_t0})     # FUNB6-37: when it landed


func _reply_of(responses: Array):
	for r in responses:
		if str(r.get("message", "")) != "":
			return r
	return null


func _sent(endpoint: String) -> int:
	var main := _main()
	var api = main.get("api_client") if main != null else null
	var counts = api.get("sent_counts") if api != null else null
	return int((counts as Dictionary).get(endpoint, 0)) if counts is Dictionary else -1


# ── the record ──────────────────────────────────────────────────────────────

func _record(rec: Dictionary, n: int) -> void:
	var t0 := Time.get_ticks_msec()
	var img := root.get_texture().get_image()
	var stem := "%s/frames/%04d" % [_run_dir, n]
	img.save_png(stem + ".png")
	var view_img := img.duplicate() as Image
	var vh := int(round(float(img.get_height()) * VIEW_WIDTH / float(img.get_width())))
	view_img.resize(VIEW_WIDTH, vh, Image.INTERPOLATE_LANCZOS)
	view_img.save_jpg(stem + "_view.jpg", 0.9)
	var logical := root.get_visible_rect().size
	var phys := float(img.get_width()) / maxf(logical.x, 1.0)
	rec["frame"] = "frames/%04d.png" % n
	rec["view"] = "frames/%04d_view.jpg" % n
	rec["factor"] = {"physical_per_logical": snappedf(phys, 0.0001),
			"logical_per_view_px": snappedf(float(img.get_width()) / VIEW_WIDTH / phys, 0.0001),
			"logical_size": [roundf(logical.x), roundf(logical.y)],
			"physical_size": [img.get_width(), img.get_height()],
			"view_size": [VIEW_WIDTH, vh]}
	rec["ui_scale"] = {"window": snappedf(root.content_scale_factor, 0.01),
			"derived_for_5120x1440": snappedf(_derived_scale, 0.01), "at_boot": snappedf(_boot_scale, 0.01)}
	rec.merge(_state(), true)
	rec["durations_ms"] = rec.get("durations_ms", {})
	rec["durations_ms"]["record"] = Time.get_ticks_msec() - t0
	_write_json("%s/state/%04d.json" % [_run_dir, n], rec)


func _state() -> Dictionary:
	var out := {}
	var cs: Node = current_scene
	out["scene"] = cs.scene_file_path.get_file().get_basename() if cs != null and is_instance_valid(cs) else ""
	var texts: Array = []
	var surfaces := {}
	var order: Array = []
	# The command window's log is recorded as its tail and its new lines.
	var main0 := _main()
	var log_node: Node = main0.get("output_display") if main0 != null else null
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n) or _inside_subviewport(n) or n == log_node:
			continue
		var ctrl := n as Control
		var vis := _visible_rect(ctrl)
		if vis.size.x < 1.0 or vis.size.y < 1.0:
			continue
		var t := ""
		if n is RichTextLabel:
			t = (n as RichTextLabel).get_parsed_text().replace("\u00A0", " ")
		elif n is Label:
			t = (n as Label).text
		elif n is LineEdit:
			t = (n as LineEdit).text
			if t == "" and (n as LineEdit).placeholder_text != "":
				t = "(" + (n as LineEdit).placeholder_text + ")"
		elif n is TextEdit:
			t = (n as TextEdit).text
		elif n is BaseButton:
			continue
		t = t.strip_edges()
		if t == "":
			continue
		var s := _surface_of(ctrl)
		if not surfaces.has(s["name"]):
			surfaces[s["name"]] = {"name": s["name"], "layer": s["layer"], "lines": [], "buttons": []}
			order.append(s["name"])
		var row := {"text": t.left(MAX_TEXT), "rect": _r(vis), "layer": s["layer"], "surface": s["name"]}
		# (row FUN, FUN-B6, December 7, 2026) a cut is half a pixel or more: the
		# rect is met with the screen's in float, and (p + s) - p is not always s
		# — a whole line a ten-thousandth of a pixel short was marked cut (seen
		# at 5120x1440 on the battle card's lines, each whole on the screen)
		var whole: Vector2 = ctrl.get_global_rect().size
		if absf(vis.size.x - whole.x) > 0.5 or absf(vis.size.y - whole.y) > 0.5:
			row["clipped"] = true
		texts.append(row)
		surfaces[s["name"]]["lines"].append(row)
	var controls := _controls(false)
	var buttons: Array = _describe(controls)
	for b in buttons:
		var sname := str(b["surface"])
		if not surfaces.has(sname):
			surfaces[sname] = {"name": sname, "layer": b["layer"], "lines": [], "buttons": []}
			order.append(sname)
		surfaces[sname]["buttons"].append(b)
	# Where each scrolling pane stands (a surface's full text does not change
	# when the player scrolls it; its scroll does).
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n) or _inside_subviewport(n):
			continue
		var bar: VScrollBar = null
		if n is ScrollContainer:
			bar = (n as ScrollContainer).get_v_scroll_bar()
		elif n is RichTextLabel and (n as RichTextLabel).scroll_active and n != log_node:
			bar = (n as RichTextLabel).get_v_scroll_bar()
		if bar == null or bar.max_value - bar.page <= 1.0:
			continue
		var sc := _surface_of(n as Control)
		if surfaces.has(sc["name"]):
			if not surfaces[sc["name"]].has("scroll"):
				surfaces[sc["name"]]["scroll"] = []
			surfaces[sc["name"]]["scroll"].append([roundf(bar.value), roundf(bar.max_value - bar.page)])
	var floor_layer := _live_floor()
	var listed: Array = []
	for name in order:
		var sf: Dictionary = surfaces[name]
		var rows: Array = sf["lines"]
		rows.sort_custom(_reading_order)
		var lines: Array = []
		for r in rows:
			lines.append(r["text"])
		sf["lines"] = lines
		sf["above_floor"] = int(sf["layer"]) >= floor_layer
		listed.append(sf)
	listed.sort_custom(_by_layer_desc)
	out["surfaces"] = listed
	out["texts"] = texts
	out["buttons"] = buttons
	out["modal_floor"] = floor_layer
	out["map"] = _map_rows()
	# Row FUN, FUN-1: the drawn pieces, fog chips and name plates with their
	# SCREEN rects, what the box under the cursor names, what the last click did.
	out["pieces"] = _map_pieces()
	out["hover"] = _hover_now()
	out["click"] = _click_outcome()
	# Row IC: the provinces that wear the map's standing danger mark.
	out["map_dangers"] = _map_dangers()
	out["map_danger_names"] = _map_danger_names()
	out["map_danger_plates"] = _map_danger_plates()   # FUN-4: what each plate says
	# Row IC, Session 2: where each standing order's mark stands (the arrow card's door).
	out["order_marks"] = _order_marks()
	# Row IC, directives: the order card's report, the provinces marked as goals
	# (and the names they wear), the army chips on the marshal row.
	out["directive_card"] = _directive_card()
	out["map_goals"] = _map_goals()
	out["map_goal_names"] = _map_goal_names()
	out["army_chips"] = _army_chips()
	out["turn_end"] = _turn_end_rects()
	# Row FUN, FUN-4: the turn's marks on the map (each with its screen point),
	# the strip of what is coming (its chips and their rects) and what sleeps.
	out["turn_marks"] = _turn_marks_now()
	out["coming"] = _coming_now()
	out["sleeping"] = _sleeping_now()
	out["open"] = _open_surfaces()
	var fo: Control = root.gui_get_focus_owner()
	out["focus"] = (str(fo.name) + " (" + fo.get_class() + ")") if fo != null else ""
	var main := _main()
	if main != null:
		var input: LineEdit = main.get("command_input")
		out["command_line"] = {"text": input.text, "editable": input.editable,
				"focused": input.has_focus(), "editing": input.is_editing(),
				"rect": _r(input.get_global_rect())} if input != null else {}
		out["window_has_focus"] = root.has_focus()
		var top = main.get("top_bar")
		if top != null and top.get("turn_label") != null:
			# Session UI-2: the date and the turn's figure are two labels (the
			# turn by the hourglass); the record reads them as one line.
			var fig = top.get("_turn_figure")
			var fig_text: String = str(fig.text) if fig != null else ""
			out["turn"] = ("Turn " + fig_text + " — " + str(top.turn_label.text)) \
					if fig_text != "" else str(top.turn_label.text)
		out["terminal_tail"] = _tail_lines(_terminal_text(), TERMINAL_TAIL)
	return out


func _reading_order(a: Dictionary, b: Dictionary) -> bool:
	var ay := float(a["rect"][1])
	var by := float(b["rect"][1])
	if absf(ay - by) > 4.0:
		return ay < by
	return float(a["rect"][0]) < float(b["rect"][0])


func _by_layer_desc(a: Dictionary, b: Dictionary) -> bool:
	return int(a["layer"]) > int(b["layer"])


func _open_surfaces() -> Dictionary:
	var main := _main()
	var out := {"screens": [], "pinned": "", "popups": [], "region_panel": false, "other": []}
	var cs: Node = current_scene
	if main == null:
		if cs != null and is_instance_valid(cs):
			out["other"].append(cs.scene_file_path.get_file().get_basename())
			var card = cs.get("_scale_card")
			if card != null and is_instance_valid(card) and (card as CanvasItem).is_visible_in_tree():
				out["popups"].append("scale_card")
		return out
	var top = main.get("top_bar")
	if top != null:
		var screens = top.get("screens")
		if screens is Dictionary:
			for k in screens:
				var s = screens[k]
				if s != null and is_instance_valid(s) and s.visible:
					out["screens"].append(str(k))
		if top.has_method("get_pinned_screen"):
			out["pinned"] = str(top.get_pinned_screen())
	var dm = main.get("dialog_manager")
	if dm != null and dm.get("_dialogs") is Dictionary:
		for k in dm._dialogs:
			var node = dm._dialogs[k].node
			if node != null and is_instance_valid(node) and node.visible:
				out["popups"].append(str(k) + ("" if dm._dialogs[k].modal else " (not modal)"))
	var rp = main.get("region_panel")
	out["region_panel"] = rp != null and is_instance_valid(rp) and rp.visible
	for key in ["diplomacy_wizard", "pause_menu", "mailbox_panel"]:
		var node = main.get(key)
		if node != null and is_instance_valid(node) and node is CanvasItem and (node as CanvasItem).visible:
			out["other"].append(key)
	return out


func _map_rows() -> Array:
	"""The map's drawn place names and the pieces' labels, with their SCREEN
	rects in logical px (the capture harness's X28 reading)."""
	var out: Array = []
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n):
			continue
		if n.has_method("drawn_label_rects") and not _inside_subviewport(n):
			var xf: Transform2D = (n as Control).get_global_transform()
			for row in n.drawn_label_rects():
				var r: Rect2 = row.get("rect", Rect2())
				var a: Vector2 = xf * r.position
				var b: Vector2 = xf * r.end
				var g := Rect2(a, b - a).abs()
				out.append({"text": str(row.get("text", "")), "kind": "place " + str(row.get("tier", "")),
						"rect": _r(g)})
		elif n is Label and _inside_subviewport(n) and str((n as Label).text).strip_edges() != "":
			var sr := _map_screen_rect(n as Control)
			if sr.is_empty():
				continue
			var view := root.get_visible_rect()
			var g2 := Rect2(sr[0], sr[1], sr[2], sr[3])
			if not view.intersects(g2):
				continue
			out.append({"text": str((n as Label).text).strip_edges(),
					"kind": str(n.get_meta("furniture_kind", "piece")), "rect": _r(g2)})
	return out


func _map_area():
	var main := _main()
	return main.get("map_area") if main != null else null


func _screen_rect_of_world(ma, r: Rect2) -> Rect2:
	var a: Vector2 = ma.screen_point_of_world(r.position)
	var b: Vector2 = ma.screen_point_of_world(r.end)
	return Rect2(a, b - a).abs()


func _map_pieces() -> Array:
	"""Row FUN, FUN-1: every piece the map draws — a corps' figure ("piece"), a
	fog chip ("fog") and a name plate ("plate") — with its SCREEN rect and
	centre in logical px, so a probe aims where the eye sees him."""
	var ma = _map_area()
	if ma == null or not ma.has_method("screen_point_of_world"):
		return []
	var out: Array = []
	var view := root.get_visible_rect()
	var sources := [["piece", "marshal_hitboxes", "marshal"], ["fog", "fogged_force_hitboxes", "force"],
			["plate", "label_hitboxes", "marshal"], ["plate", "label_hitboxes", "force"]]
	for src in sources:
		var boxes = ma.get(src[1])
		for hb in (boxes if boxes is Array else []):
			if not (hb is Dictionary) or not hb.has(src[2]):
				continue
			var who = hb[src[2]]
			var r: Rect2 = hb.get("rect", Rect2())
			if not (who is Dictionary) or r.size == Vector2.ZERO:
				continue
			var g := _screen_rect_of_world(ma, r)
			if not view.intersects(g):
				continue
			var c := g.get_center()
			var nm := str(who.get("name", ""))
			out.append({"kind": src[0], "name": nm,
					"nation": str(who.get("nation", "")), "rect": _r(g),
					"center": [roundf(c.x), roundf(c.y)],
					"region": _piece_region(ma, nm, src[2] == "force")})
	return out


func _piece_region(ma, name: String, fogged: bool) -> String:
	"""The province a piece (or a fog chip's force) stands in, read from the
	map's own boards."""
	if not fogged and ma.has_method("_region_of_marshal"):
		return str(ma._region_of_marshal(name))
	var boards = ma.get("region_fogged_forces")
	if boards is Dictionary:
		for region_name in boards:
			for f in boards[region_name]:
				if f is Dictionary and str(f.get("name", "")) == name:
					return str(region_name)
	return ""


func _hover_now() -> Dictionary:
	"""Row FUN, FUN-1: what the box under the cursor names right now — the
	piece, the fog chip or the province — and the order layer's tag and road
	(what a player reads before he clicks)."""
	var ma = _map_area()
	if ma == null:
		return {}
	var hm = ma.get("hovered_marshal")
	var hf = ma.get("hovered_fogged_force")
	var stack = ma.get("_hovered_stack")
	var out := {
		"marshal": str(hm.get("name", "")) if hm is Dictionary else "",
		"fogged": str(hf.get("name", "")) if hf is Dictionary else "",
		"region": str(ma.get("hovered_region")),
		# a stack's plate stands for all of them: its click asks "which of them"
		"stack": (stack as Array).duplicate() if stack is Array else [],
	}
	var layer = ma.get("order_layer")
	if layer != null and layer.has_method("report"):
		var rep: Dictionary = layer.report()
		out["road_points"] = int(rep.get("ghost_points", 0))
		out["road_kind"] = str(rep.get("ghost_kind", ""))
		out["tag"] = str(rep.get("ghost_label", ""))
		out["road_faded"] = bool(rep.get("ghost_faded", false))
		out["lone_tag"] = str(rep.get("tag", ""))
		out["badge_west"] = bool(rep.get("badge_west", false))
	return out


func _click_outcome() -> Dictionary:
	"""Row FUN, FUN-1: what the last click did — the selected corps, the
	province whose window stands open, the order card's target."""
	var main := _main()
	if main == null:
		return {}
	var rp = main.get("region_panel")
	var card = main.get("order_card")
	var panel := ""
	if rp != null and is_instance_valid(rp) and bool(rp.get("visible")) and rp.has_method("current_region"):
		panel = str(rp.current_region())
	var card_key := ""
	if card != null and is_instance_valid(card) and bool(card.get("visible")):
		card_key = str(main.get("_order_card_key"))
	# ...and whose pieces a click may select (the player's own corps on the board)
	var own: Array = []
	var board = main.get("_last_game_state")
	if board is Dictionary and board.get("marshals") is Dictionary:
		own = (board["marshals"] as Dictionary).keys()
	# a stack's pick-list ("which of them?") standing under the cursor
	var picker = main.get("_stack_picker")
	var picking: bool = picker != null and is_instance_valid(picker) and bool(picker.get("visible"))
	return {"selected": str(main.get("_order_marshal")), "panel": panel, "card": card_key, "own": own,
			"picker": picking}


func _map_dangers() -> Array:
	"""Row IC: the names of the provinces the map marks as in danger — an
	enemy in sight one march from ground nothing holds (`set_danger_regions`)."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	if map_area != null and map_area.has_method("danger_regions"):
		return map_area.danger_regions()
	return []


func _directive_card() -> Dictionary:
	"""Row IC, directives: the order card's own report (`directive_report()`),
	as it returns it; {} while the card is absent, hidden or has no report."""
	var main := _main()
	if main == null:
		return {}
	var card = main.get("order_card")
	# (the card is a CanvasLayer — a Node, not a CanvasItem — so its `visible` is read by name)
	if card != null and is_instance_valid(card) and bool(card.get("visible")) \
			and card.has_method("directive_report"):
		var rep = card.directive_report()
		if rep is Dictionary:
			return rep
	return {}


func _order_marks() -> Array:
	"""Row IC, Session 2: where each standing order's mark stands on screen -
	{marshal, at: [x, y]} in logical px (the centre of its arrow's badge; a hold's
	mark stands just below his feet) - so a walk can press it and read the card
	that says what the order is ("... if he is attacked, dig in (2 of 2 left)")."""
	var out: Array = []
	var main := _main()
	if main == null:
		return out
	var map_area = main.get("map_area")
	if map_area == null or not is_instance_valid(map_area) or not map_area.has_method("screen_point_of_arrow"):
		return out
	var layer = map_area.get("order_layer")
	if layer == null or not is_instance_valid(layer) or not layer.has_method("_arrow_geometry"):
		return out
	for geo in layer._arrow_geometry():
		var who := str(geo.get("marshal", ""))
		if who == "":
			continue
		var at: Vector2 = map_area.screen_point_of_arrow(who)
		if at.x >= 0.0:
			# `badge`: the mark's own box, [x, y, w, h] - a stack's label may stand
			# over its middle, so a walk picks a point of the box that is clear
			var box: Rect2 = geo.get("badge", Rect2())
			box.position += (layer as CanvasItem).global_position
			out.append({"marshal": who, "at": [int(at.x), int(at.y)], "badge": _r(box)})
	return out


func _clear_point_on_mark(who: String) -> Vector2:
	"""Row IC, Session 2: a point (logical px) of `who`'s standing-order mark
	where a click opens the order's card - read with the map's OWN hover logic
	(`_refresh_hover_state`: the piece under the cursor, a label, the near-grab)
	and its own arrow test; (-1, -1) for none. The hover is put back as it was."""
	var none := Vector2(-1, -1)
	var main := _main()
	if main == null or who == "":
		return none
	var map_area = main.get("map_area")
	if map_area == null or not is_instance_valid(map_area) or not ("mouse_position" in map_area) 			or not map_area.has_method("_refresh_hover_state") or not map_area.has_method("_order_arrow_under"):
		return none
	var layer = map_area.get("order_layer")
	if layer == null or not is_instance_valid(layer) or not layer.has_method("_arrow_geometry"):
		return none
	var box := Rect2()
	for geo in layer._arrow_geometry():
		if str(geo.get("marshal", "")) == who:
			box = geo.get("badge", Rect2())
			box.position += (layer as CanvasItem).global_position
	if box.size == Vector2.ZERO:
		return none
	var origin: Vector2 = (map_area as Control).global_position
	var keep: Vector2 = map_area.mouse_position
	var found := none
	var cy := box.position.y + box.size.y * 0.5
	var x := box.end.x - 6.0
	while x > box.position.x + 4.0 and found.x < 0.0:
		var local := Vector2(x, cy) - origin
		map_area.mouse_position = local
		map_area._refresh_hover_state()
		var piece: Dictionary = map_area.get("hovered_marshal")
		var force: Dictionary = map_area.get("hovered_fogged_force")
		if piece.is_empty() and force.is_empty() and str(map_area._order_arrow_under(local)) == who:
			found = Vector2(x, cy)
		x -= 6.0
	map_area.mouse_position = keep
	map_area._refresh_hover_state()
	return found


func _map_goals() -> Array:
	"""Row IC, directives: the provinces the map marks as goals."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	if map_area != null and is_instance_valid(map_area) and map_area.has_method("goal_regions"):
		return map_area.goal_regions()
	return []


func _map_goal_names() -> Array:
	"""Row IC, directives: the names the goal marks wear (the order layer's list)."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	var layer = map_area.get("order_layer") if map_area != null and is_instance_valid(map_area) else null
	if layer != null and is_instance_valid(layer) and layer.has_method("goal_names"):
		return layer.goal_names()
	return []


func _turn_marks_now() -> Array:
	"""Row FUN, FUN-4: the marks the map holds, each with where it stands on
	the screen ((-1, -1) when it is not drawn) — a hover or a press goes there."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	if map_area == null or not is_instance_valid(map_area) or not map_area.has_method("turn_marks"):
		return []
	var out: Array = []
	var rows: Array = map_area.turn_marks()
	for i in rows.size():
		var row: Dictionary = rows[i]
		var at: Vector2 = map_area.turn_mark_point(i)
		out.append({"kind": str(row.get("kind", "")), "region": str(row.get("region", "")),
				"line": str(row.get("line", "")).left(MAX_TEXT), "open": str(row.get("open", "")),
				"tone": str(row.get("tone", "")), "at": [roundf(at.x), roundf(at.y)]})
	return out


func _coming_now() -> Dictionary:
	"""Row FUN, FUN-4: the strip of what is coming — shown or not, its rect, and
	each chip's words (the turns left) with its line and door."""
	var main := _main()
	var strip = main.get("_coming_strip") if main != null else null
	if strip == null or not is_instance_valid(strip):
		return {"shown": false, "rect": [], "chips": []}
	var chips: Array = []
	var texts: Array = strip.chip_texts() if strip.has_method("chip_texts") else []
	var rows: Array = strip.rows() if strip.has_method("rows") else []
	for i in rows.size():
		var row: Dictionary = rows[i]
		chips.append({"kind": str(row.get("kind", "")), "turns": int(row.get("turns", -1)),
				"line": str(row.get("line", "")).left(MAX_TEXT), "door": str((row.get("door", {}) as Dictionary).get("kind", "")) if row.get("door", {}) is Dictionary else "",
				"text": str(texts[i]) if i < texts.size() else ""})
	var shown: bool = (strip as Control).is_visible_in_tree()
	return {"shown": shown, "rect": _r((strip as Control).get_global_rect()) if shown else [], "chips": chips}


func _sleeping_now() -> Dictionary:
	"""Row FUN, FUN-4: what sleeps — the top bar's hidden chips, the rail's
	hidden notice types, the systems the reply's `wake` names asleep."""
	var main := _main()
	if main == null:
		return {}
	var top = main.get("top_bar")
	var bar = main.get("notification_bar")
	var wake = main.get("_fun4_wake")
	var asleep: Array = []
	if wake is Dictionary:
		for row in (wake as Dictionary).get("asleep", []):
			if row is Dictionary:
				asleep.append(str((row as Dictionary).get("system", "")))
	return {"chips": top.sleeping_chips() if top != null and top.has_method("sleeping_chips") else [],
			"notices": bar.hidden_types() if bar != null and bar.has_method("hidden_types") else [],
			"systems": asleep}


func _army_chips() -> Array:
	"""Row IC, directives: the army chips standing on the marshal row."""
	var main := _main()
	if main == null:
		return []
	var row = main.get("_marshal_row")
	if row != null and is_instance_valid(row) and row.has_method("shown_armies"):
		return row.shown_armies()
	return []


func _turn_end_rects() -> Dictionary:
	"""Row IC, lever L6: where the turn's-end list stands and where the log
	stands — {list, log}, each [x, y, w, h] (absent while not on show)."""
	var out := {}
	var main := _main()
	if main == null:
		return out
	var listing = main.get("_turn_end_list")
	if listing != null and is_instance_valid(listing) and listing.is_visible_in_tree():
		out["list"] = _r(listing.get_global_rect())
	var log_scroll = main.get("output_scroll")
	if log_scroll != null and is_instance_valid(log_scroll) and log_scroll.is_visible_in_tree():
		out["log"] = _r(log_scroll.get_global_rect())
	return out


func _map_danger_names() -> Array:
	"""Row IC, lever L3: the names the map's danger marks WEAR (the order
	layer's own list — what is drawn beside each triangle)."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	var layer = map_area.get("order_layer") if map_area != null else null
	if layer != null and layer.has_method("danger_names"):
		return layer.danger_names()
	return []


func _map_danger_plates() -> Array:
	"""Row FUN, FUN-4: what each danger mark's plate says (the name and its words)."""
	var main := _main()
	if main == null:
		return []
	var map_area = main.get("map_area")
	var layer = map_area.get("order_layer") if map_area != null else null
	if layer != null and layer.has_method("danger_plates"):
		return layer.danger_plates()
	return []


# ── controls ────────────────────────────────────────────────────────────────

func _controls(above_floor_only: bool) -> Array:
	var floor_layer := _live_floor() if above_floor_only else -1000000
	var out: Array = []
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n) or _inside_subviewport(n):
			continue
		var ctrl := n as Control
		var layer := _layer_of(ctrl)
		if layer < floor_layer:
			continue
		var vis := _visible_rect(ctrl)
		if vis.size.x < 2.0 or vis.size.y < 2.0:
			continue
		var s := _surface_of(ctrl)
		var base := {"surface": s["name"], "layer": layer, "rect": _r(vis),
				"tooltip": str(ctrl.tooltip_text).strip_edges().left(240), "_node": ctrl}
		if ctrl is BaseButton:
			var b := ctrl as BaseButton
			var text := (str(n.text) if ("text" in n) else "").strip_edges()
			if text == "":
				text = _own_text(ctrl).strip_edges()
			base["kind"] = "button"
			base["text"] = text.left(MAX_CONTROL_TEXT)
			base["disabled"] = b.disabled
			if b.toggle_mode:
				base["toggled"] = b.button_pressed
			out.append(base)
		elif ctrl.mouse_default_cursor_shape == Control.CURSOR_POINTING_HAND \
				and ctrl.mouse_filter != Control.MOUSE_FILTER_IGNORE and not (ctrl is RichTextLabel):
			base["kind"] = "chip"
			base["text"] = _own_text(ctrl).strip_edges().left(MAX_CONTROL_TEXT)
			base["disabled"] = false
			out.append(base)
		elif ctrl is Slider:
			# Dragged or clicked along its track (click_at): listed so the
			# player knows it is there.
			var sl := ctrl as Slider
			base["kind"] = "slider"
			base["text"] = ""
			base["value"] = sl.value
			base["range"] = [sl.min_value, sl.max_value]
			base["disabled"] = not sl.editable
			out.append(base)
		if ctrl is RichTextLabel:
			var rtl := ctrl as RichTextLabel
			for m in _url_re.search_all(rtl.text):
				var meta := m.get_string(1)
				var label := _tag_re.sub(_img_re.sub(m.get_string(2), "", true), "", true).replace("\u00A0", " ").strip_edges()
				if label == "":
					# S14G-I1 (Pre-Deploy S14h part 2, October 26, 2026): the
					# strip above reads a "[+]" link as empty and the listing
					# skipped it, so the settlement table's gold [-][+] could
					# not be named or located (the sea player clicked a guessed
					# point that missed). A bracketed glyph link is listed as
					# an icon; an image-only or empty link is skipped as before.
					var glyph := _glyph_of(m.get_string(2))
					if glyph != "":
						var icon := _icon_link(rtl, base, vis, m, glyph)
						if not icon.is_empty():
							out.append(icon)
					continue
				var link := base.duplicate()
				link["kind"] = "link"
				link["text"] = label.left(MAX_CONTROL_TEXT)
				link["meta_value"] = meta if meta != "" else m.get_string(2)
				link["disabled"] = false
				link["tooltip"] = ""
				out.append(link)
	return out


# ── bracketed glyph links (S14G-I1) ─────────────────────────────────────────

func _glyph_of(inner: String) -> String:
	"""The glyph of a bracketed glyph link — "+" from "[+]" — or "" when the
	link's text is anything else (an image, a word, nothing). Tags that carry a
	name ("[color=#fff]", "[/color]", "[b]") are not the glyph."""
	var t := _bbtag_re.sub(_img_re.sub(inner, "", true), "", true).replace("\u00A0", " ").strip_edges()
	var m := _glyph_re.search(t)
	return m.get_string(1) if m != null else ""


func _icon_link(rtl: RichTextLabel, base: Dictionary, vis: Rect2, m: RegExMatch, glyph: String) -> Dictionary:
	"""A glyph link as a control of kind "icon": no text, its glyph, the line it
	stands on (`on_line`: the heading above it, then its own words) and its
	measured rect. `{}` when the glyph is scrolled out of the pane."""
	var where := _glyph_place(rtl, m.get_start(), "[" + glyph + "]", vis)
	if bool(where.get("hidden", false)):
		return {}
	var meta := m.get_string(1)
	var icon := base.duplicate()
	icon["kind"] = "icon"
	icon["text"] = ""
	icon["glyph"] = glyph
	icon["on_line"] = str(where.get("on_line", ""))
	icon["meta_value"] = meta if meta != "" else m.get_string(2)
	icon["disabled"] = false
	icon["tooltip"] = ""
	icon["placed"] = where.has("rect")
	if where.has("rect"):
		icon["rect"] = _r(where["rect"])
	return icon


func _glyph_place(rtl: RichTextLabel, start: int, shown: String, vis: Rect2) -> Dictionary:
	"""Where a glyph link stands on screen, and what its line says. A label has
	no API for a link's rect, so it is measured the way the label lays it out:
	the link's index in the PARSED text (the BBCode before it, parsed by a
	scratch label), its visual line (get_character_line), the width of that
	line's text before it in the label's own font, and the line's offset less
	the label's own scroll. {"on_line", "rect"} (clipped to what is visible),
	{"on_line", "hidden"} when it is scrolled out, {"on_line"} alone when the
	label cannot be measured (the control then keeps the label's rect)."""
	# (A bound space reads as a space, as in every reader of this file: the
	# replace is one character for one, so no index below moves.)
	var parsed := rtl.get_parsed_text().replace("\u00A0", " ")
	var scratch := RichTextLabel.new()
	scratch.bbcode_enabled = true
	scratch.text = rtl.text.substr(0, start)
	var idx := scratch.get_parsed_text().replace("\u00A0", " ").length()
	scratch.free()
	var out := {"on_line": _line_of(parsed, idx)}
	if idx >= parsed.length() or not rtl.has_method("get_character_line"):
		return out
	var line := int(rtl.call("get_character_line", idx))
	if line < 0:
		return out
	var first := idx
	while first > 0 and int(rtl.call("get_character_line", first - 1)) == line:
		first -= 1
	var font: Font = rtl.get_theme_font("normal_font")
	var size: int = rtl.get_theme_font_size("normal_font_size")
	if font == null:
		return out
	var x := font.get_string_size(parsed.substr(first, idx - first), HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	var w := font.get_string_size(shown, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	var h := float(rtl.call("get_line_height", line)) if rtl.has_method("get_line_height") \
			else font.get_height(size)
	var origin := rtl.get_global_rect().position
	var box: StyleBox = rtl.get_theme_stylebox("normal")
	if box != null:
		origin += Vector2(box.get_margin(SIDE_LEFT), box.get_margin(SIDE_TOP))
	var scroll := rtl.get_v_scroll_bar().value if rtl.scroll_active else 0.0
	var seen := Rect2(origin.x + x, origin.y + float(rtl.get_line_offset(line)) - scroll, w, h).intersection(vis)
	if seen.size.x < 2.0 or seen.size.y < 2.0:
		out["hidden"] = true
	else:
		out["rect"] = seen
	return out


func _line_of(parsed: String, idx: int) -> String:
	"""The paragraph a parsed-text index stands in, its glyph links removed and
	its whitespace collapsed, led by the nearest heading above it (a paragraph
	indented less): "Britain · Demanded · 300 gold (yours)"."""
	var paras := parsed.split("\n")
	var p := parsed.substr(0, idx).count("\n")
	if p < 0 or p >= paras.size():
		return ""
	var own := _ws_re.sub(_glyph_any_re.sub(paras[p], "", true), " ", true).strip_edges()
	var indent := _indent_of(paras[p])
	var head := ""
	if indent > 0:
		for j in range(p - 1, -1, -1):
			if paras[j].strip_edges() != "" and _indent_of(paras[j]) < indent:
				head = _group_name(paras[j])
				break
	return ((head + " · " + own) if head != "" else own).left(MAX_ICON_LINE)


func _indent_of(para: String) -> int:
	return para.length() - para.lstrip(" \t\u00A0").length()


func _group_name(heading: String) -> String:
	"""A heading's name: "  * Britain ▸ - Holding out (17/50) …" -> "Britain"."""
	var h := _lead_sym_re.sub(heading.strip_edges(), "", false).strip_edges()
	for cut in [" ▸", " ▾", " - ", " — ", " ("]:
		var at := h.find(cut)
		if at > 0:
			h = h.substr(0, at)
	return h.left(28)


func _icon_matches(c: Dictionary, want: String) -> bool:
	"""`click <glyph> [words]`: the icon whose glyph is the first word and whose
	line holds the rest ("+ gold", "+ on the Britain gold line"). `want` is
	already squashed (lower-case, one space between words)."""
	var words := want.split(" ", false)
	var glyph := _squash(str(c.get("glyph", "")))
	if glyph == "" or words.is_empty() or words[0] != glyph:
		return false
	var line := _squash(str(c.get("on_line", "")))
	for i in range(1, words.size()):
		if not ICON_FILLER.has(words[i]) and line.find(words[i]) < 0:
			return false
	return true


func _describe(controls: Array) -> Array:
	var out: Array = []
	for c in controls:
		var d := {}
		for k in c:
			if str(k).begins_with("_") or str(k) == "meta_value":
				continue
			d[k] = c[k]
		out.append(d)
	return out


func _centre(c: Dictionary) -> Vector2:
	var r: Array = c["rect"]
	return Vector2(float(r[0]) + float(r[2]) * 0.5, float(r[1]) + float(r[3]) * 0.5)


func _cover_at(at: Vector2, target: Control) -> String:
	"""The topmost visible input-taking Control at the point, by layer then
	tree order."""
	var best := ""
	var best_layer := -1000000
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n) or _inside_subviewport(n):
			continue
		var ctrl := n as Control
		if target != null and (ctrl == target or target.is_ancestor_of(ctrl)):
			continue
		if ctrl.mouse_filter == Control.MOUSE_FILTER_IGNORE:
			continue
		if not _visible_rect(ctrl).has_point(at):
			continue
		var layer := _layer_of(ctrl)
		if layer >= best_layer:
			best_layer = layer
			var label := _own_text(ctrl).strip_edges().left(40) if not (ctrl is BaseButton) \
					else str(ctrl.get("text")).left(40)
			best = "%s %s (%s, layer %d)" % [ctrl.name, ("'" + label + "'") if label != "" else "",
					ctrl.get_class(), layer]
	return best


func _live_floor() -> int:
	"""The highest layer a near-full-screen input-taking control stands on: a
	player cannot press what lies under it."""
	var view := root.get_visible_rect()
	var area := view.size.x * view.size.y
	var floor_layer := -1000000
	for n in _all_nodes(root):
		if not (n is Control) or not _shown(n) or _inside_subviewport(n):
			continue
		var ctrl := n as Control
		if ctrl.mouse_filter == Control.MOUSE_FILTER_IGNORE:
			continue
		var r := ctrl.get_global_rect().intersection(view)
		if r.size.x * r.size.y >= MODAL_COVER * area:
			floor_layer = maxi(floor_layer, _layer_of(ctrl))
	return floor_layer


func _own_text(ctrl: Control) -> String:
	for n in _all_nodes(ctrl):
		if n is Label and (n as Label).is_visible_in_tree():
			return str((n as Label).text)
		if n is RichTextLabel and (n as RichTextLabel).is_visible_in_tree():
			return (n as RichTextLabel).get_parsed_text().replace("\u00A0", " ")
	return ""


# ── tree helpers ────────────────────────────────────────────────────────────

func _all_nodes(from: Node) -> Array:
	var out: Array = []
	var stack: Array = [from]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		out.append(n)
		var kids := n.get_children()
		for i in range(kids.size() - 1, -1, -1):
			stack.append(kids[i])
	return out


func _inside_subviewport(n: Node) -> bool:
	var p: Node = n.get_parent()
	while p != null:
		if p is SubViewport:
			return true
		p = p.get_parent()
	return false


func _shown(n: Node) -> bool:
	if not (n is CanvasItem) or not (n as CanvasItem).is_visible_in_tree():
		return false
	var p: Node = n.get_parent()
	while p != null:
		if p is SubViewport:
			var holder: Node = p.get_parent()
			if holder is CanvasItem and not (holder as CanvasItem).is_visible_in_tree():
				return false
		if p is CanvasLayer and not (p as CanvasLayer).visible:
			return false
		p = p.get_parent()
	return true


func _layer_of(n: Node) -> int:
	var p: Node = n
	while p != null:
		if p is CanvasLayer:
			return (p as CanvasLayer).layer
		p = p.get_parent()
	return 0


func _surface_of(n: Node) -> Dictionary:
	"""The surface a node stands on: its CanvasLayer, or (on the scene's own
	canvas) the scene's child that holds it."""
	var p: Node = n
	var cs: Node = current_scene
	var last: Node = n
	while p != null:
		if p is CanvasLayer:
			return {"name": str(p.name), "layer": (p as CanvasLayer).layer}
		if p == cs or p == root:
			break
		last = p
		p = p.get_parent()
	return {"name": str(last.name), "layer": 0}


func _visible_rect(ctrl: Control) -> Rect2:
	"""The part of the control a player can see: its rect, clipped by every
	ancestor that clips its children (a scroll's window) and by the screen."""
	var r := ctrl.get_global_rect()
	var p: Node = ctrl.get_parent()
	while p != null and not (p is CanvasLayer) and not (p is Viewport):
		if p is Control and ((p as Control).clip_contents or p is ScrollContainer):
			r = r.intersection((p as Control).get_global_rect())
			if r.size.x <= 0.0 or r.size.y <= 0.0:
				return Rect2()
		p = p.get_parent()
	return r.intersection(root.get_visible_rect())


func _subviewport_of(n: Node) -> SubViewport:
	var p: Node = n.get_parent()
	while p != null:
		if p is SubViewport:
			return p
		p = p.get_parent()
	return null


func _subviewport_display(sv: SubViewport) -> Control:
	if sv.get_parent() is SubViewportContainer:
		return sv.get_parent()
	var shown: Control = _sv_display_cache.get(sv.get_instance_id(), null)
	if shown == null or not is_instance_valid(shown):
		shown = null
		var tex := sv.get_texture()
		for c in _all_nodes(root):
			if c is TextureRect and (c as TextureRect).texture == tex:
				shown = c
				break
		_sv_display_cache[sv.get_instance_id()] = shown
	return shown


func _map_screen_rect(n: Control) -> Array:
	var sv := _subviewport_of(n)
	if sv == null or sv.size.x <= 0 or sv.size.y <= 0:
		return []
	var shown := _subviewport_display(sv)
	if shown == null or not shown.is_visible_in_tree():
		return []
	var xf: Transform2D = n.get_global_transform_with_canvas()
	var a: Vector2 = xf * Vector2.ZERO
	var b: Vector2 = xf * n.size
	var r := Rect2(a, b - a).abs()
	var sr := shown.get_global_rect()
	var k := Vector2(sr.size.x / float(sv.size.x), sr.size.y / float(sv.size.y))
	return [sr.position.x + r.position.x * k.x, sr.position.y + r.position.y * k.y,
			r.size.x * k.x, r.size.y * k.y]


# ── text helpers ────────────────────────────────────────────────────────────

func _terminal_text() -> String:
	var main := _main()
	var od: RichTextLabel = main.get("output_display") if main != null else null
	return od.get_parsed_text().replace("\u00A0", " ") if od != null else ""


func _tail_lines(text: String, n: int) -> Array:
	var lines: Array = []
	for line in text.split("\n"):
		if line.strip_edges() != "":
			lines.append(line.strip_edges().left(600))
	return lines.slice(maxi(0, lines.size() - n))


func _new_lines(before: String, after: String) -> Array:
	var fresh := after.substr(before.length()) if after.begins_with(before) else after
	var lines: Array = []
	for line in fresh.split("\n"):
		if line.strip_edges() != "":
			lines.append(line.strip_edges().left(1200))
	return lines.slice(maxi(0, lines.size() - 80))


func _log_messages() -> Array:
	"""The log's messages as `main.add_output` keeps them (`_output_messages`):
	the trim drops the oldest from the front and keeps the rest whole."""
	var main := _main()
	var kept = main.get("_output_messages") if main != null else null
	return (kept as Array).duplicate() if kept is Array else []


func _new_count(before: Array, after: Array) -> int:
	"""The log's new non-blank lines across an action, uncapped: `after` is the
	tail of `before` (the trim takes from the front) and then the new messages.
	The fewest new messages that make the rest a tail of `before` are the new
	ones; their lines are counted with the BBCode tags taken out. -1 if no
	reading fits."""
	var tags := RegEx.new()
	tags.compile("\\[[^\\]]*\\]")
	for k in range(0, after.size() + 1):
		var keep := after.size() - k
		if keep > before.size():
			continue
		var fits := true
		for j in keep:
			if str(after[j]) != str(before[before.size() - keep + j]):
				fits = false
				break
		if not fits:
			continue
		var n := 0
		for j in range(keep, after.size()):
			for line in str(after[j]).split("\n"):
				if tags.sub(line, "", true).strip_edges() != "":
					n += 1
		return n
	return -1


func _squash(t: String) -> String:
	return _ws_re.sub(t.to_lower(), " ", true).strip_edges()


func _r(r: Rect2) -> Array:
	return [roundf(r.position.x), roundf(r.position.y), roundf(r.size.x), roundf(r.size.y)]


func _err(rec: Dictionary, msg: String) -> void:
	rec["ok"] = false
	rec["error"] = msg


func _read_json(path: String):
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return null
	var text := f.get_as_text()
	f.close()
	return JSON.parse_string(text)


func _write_json(path: String, value) -> void:
	var tmp := path + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		push_error("[DD-B] cannot write " + path)
		return
	f.store_string(JSON.stringify(value, " "))
	f.close()
	DirAccess.rename_absolute(tmp, path)
