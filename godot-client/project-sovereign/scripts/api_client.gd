extends Node

# Golden Rule 7: the origin comes from ONE source — Utils.backend_url()
# (default 8005; SOVEREIGN_PORT env overrides both sides at once).
var API_URL: String = Utils.backend_url()

# GE-2: every 200-OK JSON body, emitted BEFORE its callback runs — the one
# seam that sees every road (the command family, the ratify road, the
# mailbox roads, the loads). main.gd stashes an ending off it.
signal response_received(data)

var http_request: HTTPRequest
var _request_in_flight: bool = false
var _in_flight_is_post: bool = false   # row PW: an order's reply stops the quill
var pending_callback: Callable
var _request_queue: Array = []
# S14d (docs/TABLE_LESSON_SPEC.md §3): the first-open acknowledgements of THIS
# world — one POST per screen; main.gd clears it on every world swap.
var _first_open_acked: Dictionary = {}
# UXR-D4 (Pre-Deploy S12b): the requests this client has SENT, by endpoint —
# the Side Desk's driven proof counts a pinned ledger's re-reads on it.
var sent_counts: Dictionary = {}
# Session UI-6 (the readback): `GET /parse_preview` rides its OWN HTTPRequest,
# so a typed order never queues behind a keystroke's question. It bypasses the
# request queue and `response_received` (a reading is nothing the game acts
# on), at most one is in flight (a newer line cancels the older), and its
# errors are silent — the callback gets {} and the row keeps what it showed.
var preview_request: HTTPRequest
var _preview_cb: Callable = Callable()
# Row FUN, FUN-4 (FUNB6-37, December 8, 2026): a request that got no answer says
# so — its failure reply carries `lost` ("timeout": no answer in time; "down":
# the war office unreachable; "error": a bad answer), so a READ-ONLY caller may
# read once more. A WALK's seam (`tools/dd_b_client.gd` `fail_next`): endpoint
# path -> how many of its next requests are answered as timed out, unsent —
# by the same road a real timeout takes. Empty in every game.
var fail_next: Dictionary = {}


func _ready():
	http_request = HTTPRequest.new()
	http_request.timeout = 30.0
	add_child(http_request)
	http_request.request_completed.connect(_on_request_completed)
	preview_request = HTTPRequest.new()
	preview_request.timeout = 3.0
	add_child(preview_request)
	preview_request.request_completed.connect(_on_preview_completed)


# --- Generic helpers ---

func _send_get(endpoint: String, callback: Callable):
	_enqueue_request({
		"endpoint": endpoint,
		"method": HTTPClient.METHOD_GET,
		"callback": callback,
	})


func _send_post(endpoint: String, body: Dictionary, callback: Callable):
	_enqueue_request({
		"endpoint": endpoint,
		"method": HTTPClient.METHOD_POST,
		"body": body,
		"callback": callback,
	})


func _enqueue_request(request_data: Dictionary):
	"""Queue requests so top-bar clicks are not dropped during another API call."""
	_request_queue.append(request_data)
	if not _request_in_flight:
		_start_next_request()


func _start_next_request():
	if _request_in_flight or _request_queue.is_empty():
		return

	var request_data = _request_queue.pop_front()
	pending_callback = request_data.get("callback", Callable())
	var endpoint = str(request_data.get("endpoint", ""))
	sent_counts[endpoint] = int(sent_counts.get(endpoint, 0)) + 1
	var method = int(request_data.get("method", HTTPClient.METHOD_GET))
	_in_flight_is_post = method != HTTPClient.METHOD_GET
	var error = OK

	# FUNB6-37: the walk's seam — this request is answered as one that timed out
	if not fail_next.is_empty() and int(fail_next.get(endpoint.get_slice("?", 0), 0)) > 0:
		var path := endpoint.get_slice("?", 0)
		fail_next[path] = int(fail_next[path]) - 1
		_request_in_flight = true
		get_tree().create_timer(0.1).timeout.connect(func():
			_on_request_completed(HTTPRequest.RESULT_TIMEOUT, 0, PackedStringArray(), PackedByteArray()))
		return

	if method == HTTPClient.METHOD_GET:
		error = http_request.request(API_URL + endpoint)
	else:
		var headers = ["Content-Type: application/json"]
		error = http_request.request(
			API_URL + endpoint,
			headers,
			method,
			JSON.stringify(request_data.get("body", {}))
		)

	if error != OK:
		push_error("HTTP request failed to send: " + str(error))
		var callback = pending_callback
		pending_callback = Callable()
		if callback:
			callback.call({"success": false, "message": "Request failed to send", "lost": "down"})
		_start_next_request()
		return

	_request_in_flight = true


# --- GET endpoints ---

func test_connection(callback: Callable):
	_send_get("/test", callback)


func get_marshal_trust(marshal_name: String, callback: Callable):
	_send_get("/marshal_trust/" + marshal_name, callback)


func list_saves(callback: Callable):
	_send_get("/saves", callback)


func set_llm_key(key: String, callback: Callable):
	# BYOK (Main Menu pass): push the player's Anthropic key to the backend's
	# in-memory parser config. An empty key reverts to .env configuration.
	_send_post("/config/llm", {"api_key": key}, callback)


func get_llm_config(callback: Callable):
	_send_get("/config/llm", callback)


func get_campaign_log(callback: Callable):
	_send_get("/campaign_log", callback)


func get_dispatch(callback: Callable):
	_send_get("/dispatch", callback)


func get_gazette(callback: Callable):
	_send_get("/gazette", callback)


func get_ledger(callback: Callable):
	_send_get("/ledger", callback)


func get_diplomatic_ledger(callback: Callable):
	_send_get("/diplomatic_ledger", callback)


func get_campaign_end(callback: Callable):
	"""GE-2: every ending stamped on the campaign, each with the summary the
	end screen renders (`GET /campaign_end`, read-only, alive after the war
	is over). The client asks for it when a response's `game_state.endings`
	names a cause it has not shown and the response carried no `ending` of
	its own (a Humbled Peace ratified on the settlement road)."""
	_send_get("/campaign_end", callback)


func get_marshal_overview(callback: Callable):
	_send_get("/marshal_overview", callback)


func get_pending_envoy(callback: Callable):
	_send_get("/pending_envoy", callback)

func get_marshal_petition(callback: Callable):
	"""PC15-10 B1 "The Antechamber": the standing petition, served on demand."""
	_send_get("/marshal_petition", callback)

func get_mailbox(callback: Callable):
	_send_get("/mailbox", callback)

func get_map_topology(callback: Callable):
	_send_get("/map_topology", callback)

func get_march_quotes(region: String, callback: Callable):
	"""CC-2 "March here": the province panel's click orders, quoted by the
	backend from the orders' own readers (a read-only GET)."""
	_send_get("/march_quotes?region=" + region.uri_encode(), callback)

func get_march_reach(marshal_name: String, callback: Callable):
	"""CC-3 "Select, click, Enter": where a selected corps of ours can march
	and in how many turns — every province at once (a read-only GET)."""
	_send_get("/march_reach?marshal=" + marshal_name.uri_encode(), callback)

func get_order_quote(marshal_name: String, kind: String, target: String, callback: Callable):
	"""CC-3: the ONE quote a map gesture's confirm card shows — `kind` is
	"dest" (a march), "enemy" (an attack) or "ally" (a support)."""
	_send_get("/march_quotes?marshal=" + marshal_name.uri_encode() + "&" + kind
		+ "=" + target.uri_encode(), callback)

func get_parse_preview(line: String, callback: Callable) -> void:
	"""Session UI-6 "the readback": how `line` WOULD be read — the marshal, the
	verb, the target, the price, or why it would be refused — before Enter.
	The backend never executes it (`backend/commands/parse_preview.py`). Its
	own HTTPRequest (never the shared queue); a newer line cancels the older;
	the callback gets the reading, or {} on any failure (silent)."""
	cancel_parse_preview()
	_preview_cb = callback
	var error: int = preview_request.request(API_URL + "/parse_preview?line=" + line.uri_encode())
	if error != OK:
		var failed: Callable = _preview_cb
		_preview_cb = Callable()
		if failed.is_valid():
			failed.call({})

func cancel_parse_preview() -> void:
	"""Drop the reading in flight (a keystroke, a send, a disabled line): its
	answer, if it still lands, reaches nobody."""
	if preview_request != null:
		preview_request.cancel_request()
	_preview_cb = Callable()

func _on_preview_completed(result, response_code, _headers, body) -> void:
	var waiting: Callable = _preview_cb
	_preview_cb = Callable()
	if not waiting.is_valid():
		return
	var reading: Dictionary = {}
	if result == HTTPRequest.RESULT_SUCCESS and int(response_code) == 200:
		var parser := JSON.new()
		if parser.parse(body.get_string_from_utf8()) == OK and typeof(parser.data) == TYPE_DICTIONARY:
			reading = parser.data
	waiting.call(reading)

func activate_mailbox_item(mailbox_id: int, callback: Callable):
	_send_post("/mailbox/activate", {"mailbox_id": mailbox_id}, callback)

func respond_to_mailbox_item(mailbox_id: int, choice: String, callback: Callable):
	# IGR-F: answer one letter-book row. The backend activates and answers in
	# ONE call so the dialogue id cannot go stale between the two halves.
	_send_post("/mailbox/respond", {"mailbox_id": mailbox_id, "choice": choice}, callback)


# --- POST endpoints ---

# Row IC, Session 2 (IC-8): the NEXT `send_command` is a line TYPED in the
# command window. Set by `main._execute_command` alone, right before its send,
# and spent by that send — never by a button, a chip, a card or a relayed
# fill. The backend holds a typed line whose order would go out without a part
# that changes what he does, and hands back the line as understood.
var typed_line := false


func send_command(command: String, callback: Callable, relayed: bool = false):
	# CR-7-3: `relayed` marks a compound order's tail sent back unchanged from
	# the relay fill; the backend records it on the command history (the
	# CR-7-8 queue re-open instrument). Omitted entirely when false so every
	# other request body is byte-identical to what it was.
	var body := {"command": command}
	if relayed:
		body["relayed"] = true
	if typed_line:
		body["typed"] = true
	typed_line = false
	# Row IC, directives (November 19, 2026): every order the client sends asks
	# to SEE the list first when it is addressed to several corps — the server
	# carries out an order to one man as before, and answers an order to
	# several with its list (`directive`; nothing spent, nothing written).
	body["list_first"] = true
	_send_post("/command", body, callback)


func send_directive(line: String, members: Array, expect_ap: int, click: bool, callback: Callable):
	"""Row IC, directives: the list's [Give the order] — ONE request: the
	line, the ticked men in the list's order and the total the player saw.
	The server draws the list again and refuses one that no longer holds
	(sent back drawn afresh, nothing spent)."""
	var body := {"command": line, "members": members, "expect_ap": int(expect_ap),
		"list_first": true}
	if click:
		body["click"] = true
	_send_post("/command", body, callback)


func get_task_presets(marshal_name: String, callback: Callable):
	"""Row IC, Session 2 (IC-8): "Give him a task…" — the staff's ready
	sentences for one of our marshals, read-only (`GET /task_presets`)."""
	_send_get("/task_presets?marshal=" + marshal_name.uri_encode(), callback)


func get_army_task(army_name: String, callback: Callable):
	"""Row IC, Session 3b: "Give it a task…" on an army's card — a ready task
	for a named army, read-only (`GET /task_presets` with `army`)."""
	_send_get("/task_presets?army=" + army_name.uri_encode(), callback)


func get_directive_quote(line: String, click: bool, callback: Callable):
	"""Row IC, directives: the LIST of an order to several corps, read-only
	(`GET /directive_quote`) — a group selected on the map, its Hold / Fortify
	/ Drill, a TO DECIDE row. `click` = each man's own plain order, as his
	single click would send it."""
	var path := "/directive_quote?line=" + line.uri_encode()
	if click:
		path += "&click=1"
	_send_get(path, callback)


func take_back_last_order(callback: Callable):
	# Row PW part 3: the board put back as it stood before the last order
	# (`backend/commands/take_back.py`); the reply is a command's reply.
	_send_post("/undo", {}, callback)


func send_structured_command(command: String, data: Dictionary, callback: Callable):
	var body = {"command": command}
	for key in data.keys():
		body[key] = data[key]
	_send_post("/command", body, callback)


func get_battle_day(callback: Callable):
	"""Row BA, BA-3: every day of battle still open, as the table reads it
	(`GET /battle_day`, read-only)."""
	_send_get("/battle_day", callback)


func post_battle_day_word(enemy: String, word: String, callback: Callable):
	"""Row BA, BA-3: a day's word that is no order — stand / leave_it /
	break_off (`POST /battle_day/word`). The words that ARE orders go through
	send_command like every order."""
	_send_post("/battle_day/word", {"enemy": enemy, "word": word}, callback)


func post_battle_hand(body: Dictionary, callback: Callable):
	"""Row FUN, FUN-B2: the player's answer to a key battle that waits for him
	(`POST /battle_hand`) — `{"action": "look" | "fight" | "word" | "leave" |
	"cancel", "card": {seats, weight, mode}, "word": {word, part}}`. Every
	answer but the last returns the card or the stop again; the last returns
	the battle itself, as an order's reply does."""
	_send_post("/battle_hand", body, callback)


func send_objection_response(choice: String, callback: Callable):
	_send_post("/respond_to_objection", {"choice": choice}, callback)


func confer_title(marshal_name: String, callback: Callable):
	# Row MC: confer the title in the Emperor's gift on this marshal.
	_send_post("/confer_title", {"marshal": marshal_name}, callback)


func send_marshal_petition_response(choice: String, callback: Callable):
	# Jealousy v3.2 (spec §0.2-10): ONE endpoint answers every marshal
	# petition kind — confrontation, rivalry, Fontainebleau, war-weary.
	_send_post("/marshal_petition_response", {"choice": choice}, callback)


func send_diplomatic_objection_response(choice: String, data: Dictionary, callback: Callable):
	var body = {"choice": choice}
	if data.has("action"):
		body["action"] = data.get("action")
	if data.has("target_nation"):
		body["target_nation"] = data.get("target_nation")
	# DDB-1: answer the proposal this modal was raised on.
	if data.get("dialogue_id") != null:
		body["dialogue_id"] = int(data.get("dialogue_id"))
	_send_post("/respond_to_diplomatic_objection", body, callback)


# Row IC, Session 2b (the review): `shown` is the proposal the audience's
# window displayed (the task's own line; "" from the typed word) - the
# server gives the task only if that is still what he proposes.
func send_redemption_response(choice: String, callback: Callable, shown: String = ""):
	var body := {"choice": choice}
	if shown != "":
		body["shown"] = shown
	_send_post("/respond_to_redemption", body, callback)


# PT-B1: the belt-and-braces recovery. `GET /pending_redemption` has existed
# at `main.py:3019` since the feature landed and NOTHING ever called it, so a
# redemption dropped by a response collision was gone for good — the backend
# latches `redemption_pending = True` at GENERATION, and only answering the
# dialog or a trust recovery above 20 clears it. Polled once per turn.
func get_pending_redemption(callback: Callable):
	_send_get("/pending_redemption", callback)


func send_capture_choice_response(choice: String, callback: Callable, dialogue_id: int = -1):
	var body = {"choice": choice}
	if dialogue_id >= 0:
		# W6-0/W6-8: identity of the question this answer targets
		body["dialogue_id"] = dialogue_id
	_send_post("/capture_choice", body, callback)


func send_glorious_charge_response(choice: String, callback: Callable):
	_send_post("/respond_to_glorious_charge", {"choice": choice}, callback)


func save_game(save_name: String, callback: Callable):
	_send_post("/save", {"save_name": save_name}, callback)


func load_game(filename: String, callback: Callable):
	_send_post("/load", {"filename": filename}, callback)


func delete_save(filename: String, callback: Callable):
	# Session UI-5: the save dialog's Delete (behind its confirm). The backend
	# refuses the autosave and a name that leaves the saves folder.
	_send_post("/delete_save", {"filename": filename}, callback)


func first_open_reset(callback: Callable):
	# Session UI-5: Settings → "Show first-open notes again" — the backend
	# clears this world's seen set; each surface's first-open line returns.
	_send_post("/first_open/reset", {}, callback)

func new_game(callback: Callable, scenario: String = "", seed: String = ""):
	# POSITION 7: `scenario` is an allowlist NAME ("tutorial"), never a path.
	# Empty keeps the wire body {} byte-identical to the pre-tutorial client.
	# Tier 1 (DYNAMISM_SPEC §2): `seed` is the campaign seed the player kept
	# or typed on the menu — absent, the backend rolls (or honors its env).
	var body = {}
	if scenario != "":
		body["scenario"] = scenario
	if seed != "":
		body["seed"] = seed
	_send_post("/new_game", body, callback)


func cancel_strategic_order(marshal_name: String, callback: Callable):
	_send_post("/cancel_order", {"marshal": marshal_name}, callback)


func send_strategic_response(marshal_name: String, response_type: String, choice: String, callback: Callable):
	_send_post("/strategic_response", {"marshal_name": marshal_name, "response_type": response_type, "choice": choice}, callback)


func dismiss_notification(notification_id: String, callback: Callable):
	_send_post("/notifications/dismiss", {"id": notification_id}, callback)


# S14d (docs/TABLE_LESSON_SPEC.md §3): a surface drew its first-open line —
# acknowledge it ONCE per screen per world. The callback is a discard: the
# endpoint returns a tiny dict, never an envelope, so nothing routes through
# the result path (which would re-enable the command line under a modal).
func note_first_open(screen: String) -> void:
	if screen == "" or _first_open_acked.has(screen):
		return
	_first_open_acked[screen] = true
	_send_post("/first_open", {"screen": screen}, func(_response): pass)


func reset_first_open_acks() -> void:
	_first_open_acked.clear()


# W6-0 (BUG-CA-7): popups pass the `dialogue_id` they RENDERED so the backend
# can refuse an answer aimed at a dialogue that is no longer on top of the
# stack. -1 (the default) omits the field — the typed terminal path and legacy
# callers always answer the visible top.
func send_dialogue_response(choice, callback: Callable, dialogue_id: int = -1):
	var body = {"choice": choice}
	if dialogue_id >= 0:
		body["dialogue_id"] = dialogue_id
	_send_post("/respond_to_diplomatic_dialogue", body, callback)


# Re-front Slice 2: settlement Tier-2 affordances (dials / coverage edits /
# focus) ride on per-court rows + rail buttons and carry structured `scope` /
# `nation` params the keyword `choice` path cannot express. The backend resolves
# `action_params` directly against the staged settlement_confirm.
func send_dialogue_response_with_params(choice, params: Dictionary, callback: Callable, dialogue_id: int = -1):
	var body = {"choice": choice, "action_params": params}
	if dialogue_id >= 0:
		body["dialogue_id"] = dialogue_id
	_send_post("/respond_to_diplomatic_dialogue", body, callback)


func dismiss_all_notifications(callback: Callable):
	_send_post("/notifications/dismiss", {"id": "all"}, callback)


# --- Response handler ---

func _on_request_completed(result, response_code, _headers, body):
	_request_in_flight = false
	var callback = pending_callback
	pending_callback = Callable()
	# Row PW (November 18, 2026 — the first playtest: "some sound lingers on
	# after"): the quill that scratches while an order's reply is on its way
	# stops HERE, where every reply lands — answered, refused, timed out or
	# lost. Its one stop used to be the command line re-opening
	# (`main.set_input_enabled`), and a reply that raises a popup, a tableau or
	# the enemy's turn leaves the line shut: the quill scratched under all of
	# them. An order is a POST; a GET (a ledger's read, a quote) is not what
	# the quill waits on.
	if _in_flight_is_post:
		_in_flight_is_post = false
		AudioManager.stop_scribble()

	if result == HTTPRequest.RESULT_TIMEOUT:
		push_error("HTTP request timed out")
		if callback:
			callback.call({"success": false, "message": "Server timeout - please try again", "lost": "timeout"})
		_start_next_request()
		return

	if result != HTTPRequest.RESULT_SUCCESS:
		push_error("HTTP request failed with result: " + str(result))
		if callback:
			callback.call({"success": false, "message": Utils.server_lost_hint(), "lost": "down"})
		_start_next_request()
		return

	var response_text = body.get_string_from_utf8()

	if response_code == 200:
		var json = JSON.new()
		var parse_result = json.parse(response_text)
		if parse_result == OK:
			_adopt_formation_overrides(json.data)
			# GE-2: every 200-OK body passes here BEFORE its handler — the one
			# seam that sees the ratify road, the mailbox roads and the
			# command family alike. main.gd stashes an ending off it, so the
			# handler's own control-return tail can raise the end screen.
			response_received.emit(json.data)
			if callback:
				callback.call(json.data)
		else:
			push_error("JSON parse failed")
			if callback:
				callback.call({"success": false, "message": "JSON parse error", "lost": "error"})
	else:
		push_error("Bad response code: " + str(response_code))
		if callback:
			callback.call({"success": false, "message": Utils.server_error_hint(response_code), "lost": "error"})

	_start_next_request()


# === NA-6 Formable Dreams: the identity chokepoint ===
# ONE function sees every 200-OK JSON body from every endpoint, GET and
# POST alike, and it runs BEFORE the callback — so the very response that
# proclaims a nation already renders under its new name. Deliberately
# placed here rather than in main.gd's _on_command_result, which only
# sees the /command family and sits after two early-return routes.
func _adopt_formation_overrides(data) -> void:
	if typeof(data) != TYPE_DICTIONARY:
		return
	# Absent key = a response shape that predates the field (or an error
	# envelope) — leave the store alone rather than wrongly clearing it.
	if not data.has("nation_display_overrides"):
		return
	var names = data.get("nation_display_overrides")
	var flags = data.get("nation_flag_overrides")
	if typeof(names) != TYPE_DICTIONARY:
		return
	if typeof(flags) != TYPE_DICTIONARY:
		flags = {}
	Utils.set_formation_overrides(names, flags)
