extends "res://scripts/main_render.gd"

# =============================================================================
# main_road.gd — the command line: the history, the predictor and its suggestions, the read-back under the line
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


func _maybe_print_parser_hint(response) -> void:
	"""C1 (the release build): ONE non-modal Berthier line, said once ever on
	this machine, on a campaign start with no key anywhere — neither the
	launcher's (`/test` says whether the war office parses live) nor a stored
	one (pushed right after this). Latched in UiSettings; never a nag, never a
	modal — the reactive-but-discoverable discipline of the Reward gate."""
	if bool(response.get("smarter_parsing", false)):
		return
	if UiSettings.get_api_key() != "":
		return
	if UiSettings.get_parser_hint_seen():
		return
	UiSettings.set_parser_hint_seen(true)
	add_output("[color=#" + Utils.COLOR_INFO + "]Berthier: \"Sire, the staff will read your orders as written. Should you wish the clerks to puzzle out unusual phrasings, see Settings — Smarter Parsing (optional).\"[/color]")


func _remember_game_state(game_state: Dictionary) -> void:
	"""CX-3: the completer's only board source.

	Everything it needs already rides every `/command` response —
	`marshals`, a FOG-FILTERED `enemies`, and `map_data` — so the predictor
	needs no endpoint of its own and cannot name a corps the player has not
	seen. Copied rather than referenced so a later response cannot mutate the
	list under the player's fingers mid-keystroke.
	"""
	if game_state is Dictionary:
		_last_game_state = game_state.duplicate(true)
		_ui6_refresh_marshal_row()   # Session UI-6: the desk's marshal row reads the same board
		_history_known_built = false   # UI6-X1: the board's words are read again
		_readback_forget()             # Session UI-6: a new board, new readings

func _on_command_text_changed(_text: String) -> void:
	"""CX-3: re-derive the completion list as the player types. Reaching
	into history leaves `history_index` set, and a walk must not re-open the
	list under the line it just filled.

	CX3-R7. That guard never released. `history_index` is cleared only by
	`_add_to_history`, i.e. by SENDING, so recalling a line with Up switched
	the completer off for the rest of that line — and the ordinary thing a
	player does with a shell history is recall the last order and change its
	target. Measured on the real scene with real key events: after
	`Up` then four backspaces then `Bru`, the shipped code offered nothing,
	where a live completer had `Ney, attack Brunswick` — a single unambiguous
	completion. The row is dead at exactly the keystroke it exists for.

	The walk is over the moment the player EDITS, so the walk records what it
	put on the line and any other text is the player's own."""
	if history_index != -1 and _text != _history_walk_text:
		history_index = -1
		_history_anchor = ""
		_history_walk_text = ""
	if history_index == -1:
		_refresh_suggestions()
	_refresh_draft_glow()   # CC-1: the map answers the draft
	# CC-3: a typed draft takes the clicks back (CC-1's pen): the selection,
	# which lives only on an empty line, is let go.
	if _text.strip_edges() != "":
		_clear_order_selection()
	_readback_changed(_text)   # Session UI-6 (N6): the readback reads the line


func _history_pool() -> Array:
	"""The history entries that begin with what is typed, oldest first.

	An empty (or whitespace) line yields the whole remembered history; typed
	words narrow it as before.

	Session UI-6: the walk recalls the player's OWN lines, every one as typed
	(a typo comes back to be mended); only the completer's offers read
	`_history_safe_lines()` (UI6-X1) — an offer is the table's suggestion and
	stands on today's board. A name is public under the fog doctrine; the walk
	writes nothing the player did not write."""
	var prefix: String = command_input.text if history_index == -1 else _history_anchor
	prefix = prefix.strip_edges()
	var remembered: Array = command_history
	if prefix == "":
		return remembered
	var out := []
	for past in remembered:
		if str(past).to_lower().begins_with(prefix.to_lower()):
			out.append(past)
	return out


func _history_previous():
	"""Navigate to previous command in history (up arrow).

	CX-3: the walk is PREFIX-FILTERED. Type `ney` and Up walks only the
	commands that begin `ney` — the standard shell idiom, and the thing that
	makes a longer window pay instead of cost (see MAX_HISTORY). With an
	empty line it is the old whole-history walk, byte-for-byte.
	"""
	if command_history.is_empty():
		return
	var pool := _history_pool()
	if pool.is_empty():
		return

	if history_index == -1:
		# Remember what the player had typed, so Down can give it back.
		_history_anchor = command_input.text
		history_index = pool.size() - 1
	elif history_index > 0:
		history_index -= 1
	# else: already at oldest, stay there

	command_input.text = str(pool[history_index])
	_history_walk_text = command_input.text       # CX3-R7
	command_input.caret_column = command_input.text.length()
	_clear_suggestions()
	_readback_sync()   # Session UI-6: a walked line is read (a code write emits no text_changed)

func _history_next():
	"""Navigate to next command in history (down arrow).

	CX-3: walks the same filtered pool, and coming off the end restores what
	the player had TYPED rather than blanking the line — a filtered walk that
	threw the prefix away would cost the keystrokes it just saved.
	"""
	if history_index == -1:
		# Already in new command mode
		return
	var pool := _history_pool()

	if history_index < pool.size() - 1:
		# Go forward in history
		history_index += 1
		command_input.text = str(pool[history_index])
		_history_walk_text = command_input.text   # CX3-R7
		command_input.caret_column = command_input.text.length()
	else:
		# At newest, return to new command mode
		history_index = -1
		command_input.text = _history_anchor
		_history_walk_text = ""                   # CX3-R7
		command_input.caret_column = command_input.text.length()
		_history_anchor = ""
	_readback_sync()   # Session UI-6: the walked (or restored) line is read

func _add_to_history(command: String):
	"""Add command to history if valid."""
	if command.is_empty():
		return

	# Don't add if same as last command
	if not command_history.is_empty() and command_history.back() == command:
		return

	command_history.append(command)

	# Trim to max size
	while command_history.size() > MAX_HISTORY:
		command_history.pop_front()
	UiSettings.set_command_history(command_history)   # Session UI-5: persisted

	# Reset to new command mode
	history_index = -1
	_history_anchor = ""
	_clear_suggestions()

func _forget_unreadable_command(response: Dictionary) -> void:
	if response.get("success", false):
		return
	var kind := str(response.get("kind", ""))
	if kind == "" or not UNREADABLE_KINDS.has(kind):
		return
	if command_history.is_empty():
		return
	command_history.pop_back()
	UiSettings.set_command_history(command_history)
	history_index = -1
	_history_anchor = ""

func _is_end_turn_phrasing(command: String) -> bool:
	"""Every phrasing the backend parser accepts as `end_turn`.

	Aug 30, 2026 review. The lapse-confirmation gate matched the literal
	string "end turn" while `llm_client` reads the action from a SUBSTRING
	test over three keywords — so "next turn" and "end turn now" advanced
	the turn without ever meeting the warning that unanswered envoys were
	about to lapse. A client-side gate on a server-side vocabulary has to
	speak that vocabulary; this mirrors `llm_client.py`s own arm.

	FA-6 / FA-N22, Sept 2, 2026. The vocabulary is unchanged; what changed
	is that it must be the WHOLE command. A substring gate intercepted every
	sentence that merely mentioned one of the three words and sent "end
	turn" instead — measured against the backend with a mock parser,
	"Davout, fortify until next turn" FORTIFIES on the server and ended the
	turn in the shipped client, and so did "Davout, defend Ulm until next
	turn", "Murat, wait until next turn" and "Ney, hold Bavaria until the
	end turn". The two gates had to change together: narrowing either one
	alone leaves the other classifying."""
	var c := command.to_lower().strip_edges()
	while c.length() > 0 and ".!? 	".find(c[c.length() - 1]) != -1:
		c = c.substr(0, c.length() - 1)
	c = c.strip_edges()
	# FA-R4, Sept 5 2026. The desk may be ADDRESSED. `Berthier, status` and
	# `Berthier, help` had worked since slice 7 while `Berthier, end turn`
	# shrugged, and this gate is why the backend was not widened alone: it
	# mirrors the backend vocabulary word for word, so a server that ended
	# the turn on an addressed form while this gate said no would advance
	# behind the unanswered-envoys confirm — the UX23 soft-lock class.
	# Mirrors `clause_guards.strip_desk_address`: at most ONE address, so a
	# second name after the desk still owns the order, and `Berthier, Sire,
	# end turn` is not an end turn.
	#
	# The helper is defined further down, deliberately: FOUR Python-side pins
	# re-derive this gate by reading the source between this function's own
	# header and the header of the next one, and HARVEST the equality
	# comparisons below. Do not quote either header verbatim in this comment:
	# an earlier draft did, and it truncated the harvested body to nothing.
	#
	# FA-N34 (slice 15) removed the other reason this warning used to carry.
	# A pin here once asserted the body contained no order verbs, so a comment
	# naming one turned it red — production prose bent around a test that
	# could not fail for the right reason. It is deleted; the behaviour is
	# pinned by evaluation instead, and this comment may now say `attack`.
	c = _strip_desk_address(c)
	# SF-CMD-1 W3 (Oct 3, 2026): the vocabulary widens with the backend's
	# END_TURN_PHRASINGS, word for word, and one leading filler word is
	# stripped as `is_bare_end_turn` strips it (a trailing word is not).
	for filler in ["just", "now", "then", "so", "and", "please", "ok", "okay", "right"]:
		if c.begins_with(filler + " "):
			c = c.substr(filler.length()).strip_edges()
			while c.begins_with(","):
				c = c.substr(1).strip_edges()
			break
	return c == "end turn" or c == "end_turn" or c == "next turn" or c == "end the turn" or c == "end my turn" or c == "end this turn" or c == "finish the turn" or c == "pass the turn" or c == "end of turn"

func _strip_desk_address(text: String) -> String:
	"""Remove ONE leading address to the desk.

	Mirrors the backend single source, clause_guards.DESK_ADDRESS_RE, which
	matches an optional-whitespace "berthier" or "sire" followed by a comma
	or a colon. Whitespace before the separator is allowed because the
	backend allows it. NOTE: do not write the backend regex out here — a
	backslash-s in a GDScript string is an invalid escape and fails the
	parse harness with reload_error_43. (It did.)

	Defined below the end-turn pair on purpose: six Python-side pins read
	the gate's body as the source between its header and the next
	function header, so a helper written between them is read as part of
	it."""
	var c := text.strip_edges()
	for addr in ["berthier", "sire"]:
		if not c.begins_with(addr):
			continue
		var rest := c.substr(addr.length()).strip_edges()
		if rest.begins_with(",") or rest.begins_with(":"):
			return rest.substr(1).strip_edges()
	return c

func _redirect_diplomatic_command(command: String) -> bool:
	"""G1: true when the typed sentence is a diplomatic order — Berthier
	points at the Cabinet (or the war table for request terms), NOTHING
	is sent and nothing is spent. False = fail-open: the backend sees the
	sentence exactly as it always did.

	Deliberately NOT claimed, each recorded in the spec's family table:
	marshal reward verbs (rente / endow / commission — the reward economy
	is not diplomacy), read-only advisories and questions, dialogue
	answers (not sentence-shaped) and the underscore redemption tokens —
	nothing else: since PC-X42 … X45 every diplomatic verb has its Cabinet
	row, so none keeps a typed-only road."""
	var lower := command.to_lower().strip_edges()
	if lower.is_empty():
		return false

	# The redemption tokens are ANSWERS, not sentences (§2 G1-9). Scoped
	# to a single bare token: the first cut bailed on an underscore
	# ANYWHERE, which the review round showed was a wildcard — "declare
	# war on Prussia_" walked through the door untouched.
	if (not (" " in lower)) and "_" in lower:
		return false

	# Counsel is not an order.
	if _is_advisory_question(lower):
		return false

	# PC-X45: the priced bid no longer passes — its sum is chosen on the
	# Cabinet row (DDB-10 let it through while the chip could bid only 100g).

	for keyword in DIPLO_WAR_ROOM_KEYWORDS:
		if keyword in lower:
			# Row FUN, FUN-5 (FUN5-44): the button's own face — row PW renamed
			# "Request Terms" to "Ask what they want" and left this line behind.
			add_output("[color=#" + Utils.COLOR_GOLD + "]Berthier: Terms are asked across the table, Sire — open the war banner and press [b]Ask what they want[/b].[/color]")
			command_input.grab_focus()
			return true

	if not _matches_cabinet_family(lower):
		return false

	add_output("[color=#" + Utils.COLOR_GOLD + "]Berthier: Matters of state are conducted at the table, Sire — not by dispatch. Take your seat in the Cabinet and the courts of Europe will answer.[/color]")
	# DDB-10: the refusal names the control the player wanted.
	var control := _cabinet_control_for(lower)
	if control != "":
		add_output("[color=#" + Utils.COLOR_GOLD + "]   In the Cabinet: " + control + ".[/color]")
	add_output("[color=#" + Utils.COLOR_GOLD + "]   [url=cabinet:open]⚜ Take your seat at the table (F1)[/url][/color]")
	AudioManager.play("click")
	command_input.grab_focus()
	return true


func _cabinet_control_for(lower: String) -> String:
	"""DDB-10: "F1 → <court> → <row>" for the first verb the sentence names,
	the court when it names one; "" when no row is recognised."""
	for pair in DIPLO_CABINET_TOP_ROWS:
		if str(pair[0]) in lower and not ("recognition" in lower or "recognise" in lower or "recognize" in lower):
			return "F1 → " + str(pair[1])
	var row := ""
	for pair in DIPLO_CABINET_CONTROLS:
		if str(pair[0]) in lower:
			row = str(pair[1])
			break
	if row == "":
		return ""
	var court := ""
	for tag in Utils.NATION_COLORS.keys():
		var shown := Utils.display_nation_name(str(tag))
		if shown.to_lower() in lower or str(tag).to_lower() in lower:
			court = shown
			break
	if court == "":
		return "F1 → the court → " + row
	return "F1 → " + court + " → " + row


func _is_advisory_question(lower: String) -> bool:
	"""Questions and counsel stay spoken — Talleyrand answers them."""
	if lower.ends_with("?"):
		return true
	var body := lower
	var comma := body.find(",")
	if comma >= 0 and comma <= 24 and "talleyrand" in body.substr(0, comma):
		body = body.substr(comma + 1).strip_edges()
	var words := body.split(" ", false)
	if words.size() == 0:
		return false
	var first := str(words[0])
	if first in DIPLO_ADVISORY_STARTS:
		return true
	# CRT-3: the parser's subject rule, mirrored — a modal lead with a
	# first-person subject asks ("should we declare war on Prussia"); the
	# copular / perfect leads ask whatever follows ("is it wise to …").
	if first in DIPLO_NEVER_IMPERATIVE_STARTS:
		return true
	if first in DIPLO_MODAL_QUESTION_STARTS and words.size() > 1 \
			and str(words[1]) in DIPLO_FIRST_PERSON_SUBJECTS:
		return true
	return false

func _matches_cabinet_family(lower: String) -> bool:
	for keyword in DIPLO_FAMILY_KEYWORDS:
		if keyword in lower:
			return true
	# The courting mission, on the parser's own word-with-exception rule.
	if _contains_word(lower, DIPLO_COURT_WORD) \
			and not (DIPLO_COURT_EXCEPTION in lower):
		return true
	# The autonomy change stated by LEVEL rather than by the word.
	for verb in DIPLO_AUTONOMY_VERBS:
		if not _contains_word(lower, verb):
			continue
		for level in DIPLO_AUTONOMY_LEVELS:
			if _contains_word(lower, level):
				return true
	for prefix in DIPLO_NATION_GATED_PREFIXES:
		var at := lower.find(prefix)
		if at >= 0 and _names_a_nation(lower.substr(at + prefix.length())):
			return true
	if _mentions_a_nation(lower):
		for keyword in DIPLO_NATION_ANYWHERE_KEYWORDS:
			if keyword in lower:
				return true
		# VS-3 cede: "cede Tyrol to Bavaria" / "grant Tyrol to Bavaria",
		# gated on the court after "to" exactly as the parser gates it.
		if ("cede " in lower or "grant " in lower) and _names_court_after_to(lower):
			return true
		# PC-R7 (ii) part 3 (Chaumont): the bond — "bind Bavaria to the war
		# against Austria", on the parser's own gate (the word `bind` with the
		# war or the separate peace, a court named).
		if _contains_word(lower, "bind") and (_contains_word(lower, "war") or "separate peace" in lower):
			return true
	if _is_diplomat_addressed(lower):
		for word in DIPLO_ADDRESS_EXEMPT_WORDS:
			if word in lower:
				return false
		return true
	return false

func _is_diplomat_addressed(lower: String) -> bool:
	"""True when the sentence names the foreign minister ANYWHERE — the
	parser's own gate (`any(name in command_lower for name in
	_diplomat_names)`), mirrored.

	The first cut scoped this to the text before an early comma, and the
	review round measured what that cost: *"send the envoy to Bavaria"*,
	*"instruct the ambassador to seek an armistice with Austria"*,
	*"our minister will offer a truce to Prussia"* and *"tell Talleyrand
	to demand Silesia from Prussia"* all parse as proposals at 0.95 and
	SENT, because none of them opens with a comma address. Matching on a
	WORD rather than a substring is what makes the wider rule safe —
	"administer" is not the minister."""
	for name in DIPLO_ADDRESS_NAMES:
		if _contains_word(lower, name):
			return true
	return false

func _contains_word(text: String, word: String) -> bool:
	"""Substring search with word boundaries — the `\\bword\\b` the parser
	gets from `re`, which GDScript's `in` does not give. Boundaries are
	anything that is not a letter or a digit, so possessives, commas and
	full stops all bound a word ("court Bavaria's favour" contains the
	word "court"; "courtier" and "administer" do not contain theirs)."""
	var from_index := 0
	while true:
		var at := text.find(word, from_index)
		if at < 0:
			return false
		var before_ok := at == 0 or not _is_word_char(text[at - 1])
		var after := at + word.length()
		var after_ok := after >= text.length() or not _is_word_char(text[after])
		if before_ok and after_ok:
			return true
		from_index = at + 1
	return false

func _is_word_char(character: String) -> bool:
	return character.length() == 1 and (
		(character >= "a" and character <= "z")
		or (character >= "A" and character <= "Z")
		or (character >= "0" and character <= "9"))

func _nation_forms() -> Array:
	"""Every known court as tag + display-name lowercase forms, built once."""
	if _diplo_nation_forms.is_empty():
		for tag in Utils.NATION_COLORS.keys():
			var tag_lower := str(tag).to_lower()
			if not (tag_lower in _diplo_nation_forms):
				_diplo_nation_forms.append(tag_lower)
			var display := Utils.display_nation_name(tag).to_lower()
			if not (display in _diplo_nation_forms):
				_diplo_nation_forms.append(display)
	return _diplo_nation_forms

func _names_a_nation(text: String) -> bool:
	"""True when the remainder of a nation-gated prefix NAMES a court.
	An unknown remainder fails open — a runtime-carved client's typed
	release reaches the backend as before (recorded residual)."""
	var t := text.strip_edges()
	if t.begins_with("the "):
		t = t.substr(4)
	if t.is_empty():
		return false
	for form in _nation_forms():
		if t == form or t.begins_with(str(form) + " ") or t.begins_with(str(form) + ","):
			return true
	return false

func _mentions_a_nation(lower: String) -> bool:
	for form in _nation_forms():
		if str(form) in lower:
			return true
	return false

func _names_court_after_to(lower: String) -> bool:
	for form in _nation_forms():
		if (" to " + str(form)) in lower:
			return true
	return false


func _refresh_send_button() -> void:
	"""UXR3-12 (Pre-Deploy S12): honest availability — Execute is disabled
	while the command line is empty ("Type an order first") and while input
	is closed (a request in flight, a modal's answer awaited, the Fall)."""
	if send_button == null or command_input == null:
		return
	var empty: bool = str(command_input.text).strip_edges() == ""
	var folded := Utils.explanations_folded()
	Utils.set_available(send_button, _input_open and not empty, SEND_GLYPH_TIP if folded else "",
		EXECUTE_EMPTY_TIP if (_input_open and empty) else "")
	# Session UI-6 (N7): folded, Execute is a send glyph that stands only while
	# the line holds an order (Enter sends either way); On the page it is the
	# authored button, always there. Deferred: this runs inside the line's draw.
	var shown := (not empty) or not folded
	if send_button.visible != shown:
		send_button.set_deferred("visible", shown)
	# CC-X12 (CC-3's sweep): a selected corps lives only beside an EMPTY line
	# — a line filled by CODE (a suggestion taken, the history walked, a relay,
	# a tutor's chip) lets him go as a typed draft does. This hook is the
	# line's own redraw, so no writer has to remember it; deferred, since it
	# runs inside that draw.
	if not empty and _order_marshal != "":
		_clear_order_selection.call_deferred()


func _open_diplomacy_wizard():
	"""Open the diplomacy wizard (§9c, §9d)."""
	if _is_modal_dialog_open():
		return
	if not diplomacy_wizard:
		return
	# Close any open top bar screens first (§9d)
	if top_bar and top_bar.is_screen_open():
		top_bar.close_all_screens()
	diplomacy_wizard.open()


func _is_text_key(event: InputEventKey) -> bool:
	"""A key that edits text: a printable character (no Ctrl/Alt/Meta),
	Backspace or Delete."""
	if event.ctrl_pressed or event.alt_pressed or event.meta_pressed:
		return false
	var code: int = event.unicode
	return (code >= 32 and code != 127) or event.keycode in [KEY_BACKSPACE, KEY_DELETE]


func _resume_editing() -> void:
	"""CC-X10: put the focused command line back in EDITING mode. Godot 4.4's
	LineEdit drops editing on submit and keeps focus, and `grab_focus()` on a
	control that already holds it does nothing — so the line looked live and
	ate the next order's keys."""
	if command_input == null or not command_input.editable:
		return
	if command_input.has_method("is_editing") and not command_input.is_editing():
		command_input.edit()


func _offer_beside_line(cmd: String, announce: bool) -> void:
	"""CC-0: hold `cmd` at the head of the suggestion row instead of writing
	it over the player's draft. Tab (or a click) takes it, parking the draft."""
	if cmd == "":
		return
	_offered_command = cmd
	if command_input != null and command_input.editable:
		command_input.grab_focus()
		_resume_editing()
	_refresh_suggestions()
	if announce:
		add_output("[color=#" + Utils.COLOR_INFO + "]Your line is kept — the order waits beside it: Tab takes it, Tab again brings yours back.[/color]")


func _type_through_ready() -> bool:
	"""CC-0: a key pressed while the line has lost focus belongs to the draft
	when there IS a draft — and to nothing else that takes text."""
	if command_input == null or not command_input.editable:
		return false
	if command_input.has_focus() or not command_input.is_visible_in_tree():
		return false
	if command_input.text.strip_edges() == "":
		return false
	var owner = get_viewport().gui_get_focus_owner()
	if owner is LineEdit or owner is TextEdit:
		return false
	if pause_menu and pause_menu.visible:
		return false
	return not _is_modal_dialog_open() and not _is_screen_open()


func _click_name_plan(name: String) -> int:
	"""CC-1: how many characters before the caret the clicked `name` replaces,
	or -1 when the line is not waiting for a name.

	Two shapes wait: the caret just after a word that takes a name (`march
	to `, `attack `, `until `), or mid-word on a prefix of THIS name
	(`march to Mor` + Moravia; also across a space, `White Ru` + White
	Russia). `ho` + Moravia does not — that is a verb being typed."""
	var text: String = command_input.text
	if text.strip_edges() == "":
		return -1
	var caret: int = clampi(command_input.caret_column, 0, text.length())
	var head := text.substr(0, caret)
	if head.strip_edges() == "":
		return -1
	if head.ends_with(" ") or head.ends_with(","):
		var words := head.strip_edges().trim_suffix(",").split(" ", false)
		if words.is_empty():
			return -1
		var last := str(words[words.size() - 1]).to_lower().trim_suffix(",")
		return 0 if _NAME_SLOT_WORDS.has(last) else -1
	# Mid-word: the longest tail of the head (up to three words) that the
	# clicked name begins with, as typed.
	var lower_name := name.to_lower()
	var best := -1
	var words_in := head.split(" ")
	for n in range(1, mini(3, words_in.size()) + 1):
		var tail := " ".join(words_in.slice(words_in.size() - n))
		if tail.strip_edges() == "" or tail.begins_with(" "):
			continue
		if lower_name.begins_with(tail.to_lower()):
			best = tail.length()
	return best


func _line_insert_name(name: String, replace_len: int, addressee: bool) -> void:
	"""CC-1: write `name` at the caret, replacing the `replace_len` characters
	before it (a typed prefix of the name), with one space either side as the
	line needs — and never touching any other character of the draft."""
	var text: String = command_input.text
	var caret: int = clampi(command_input.caret_column, 0, text.length())
	var cut: int = clampi(caret - replace_len, 0, caret)
	var head := text.substr(0, cut)
	var tail := text.substr(caret)
	var piece := name + (", " if addressee else "")
	if head != "" and not head.ends_with(" "):
		head += " "
	var after_piece := ""
	if tail != "" and not (tail.begins_with(" ") or tail.begins_with(",") or tail.begins_with(".")):
		after_piece = " "
	command_input.text = head + piece + after_piece + tail
	command_input.grab_focus()
	_resume_editing()
	command_input.caret_column = (head + piece).length()
	_on_command_text_changed(command_input.text)


func _region_lookup() -> Dictionary:
	"""Lower-cased province name → its own spelling, built once per call."""
	var out := {}
	for region in _region_names():
		out[str(region).to_lower()] = str(region)
	return out


func _draft_region(text: String) -> String:
	"""CC-1: the province the draft is about — the LAST province it names
	(windows of up to three words, so "East Prussia" counts), else the
	location of the own marshal it addresses, else ""."""
	var words := text.replace(",", " ").split(" ", false)
	if words.is_empty():
		return ""
	var lookup := _region_lookup()
	var found := ""
	for i in range(words.size()):
		for n in range(3, 0, -1):
			if i + n > words.size():
				continue
			var window := " ".join(words.slice(i, i + n)).to_lower()
			if lookup.has(window):
				found = str(lookup[window])
				break
	if found != "":
		return found
	var comma := text.find(",")
	if comma > 0:
		var who := text.substr(0, comma).strip_edges()
		for shown in _own_marshal_names():
			if str(shown).to_lower() == who.to_lower():
				return str(_marshal_entry(_marshal_key_for(str(shown))).get("location", ""))
	return ""


func _refresh_draft_glow() -> void:
	"""CC-1 "The map answers the draft": the province the draft names glows
	(the panel's own glow, while no panel is open), so a misspelt or
	mistaken target shows on the map before Enter."""
	if map_area == null or not map_area.has_method("set_selected_region"):
		return
	if region_panel != null and region_panel.visible:
		return
	var region := _draft_region(command_input.text) if command_input != null else ""
	if region == _draft_glow_region:
		return
	_draft_glow_region = region
	map_area.set_selected_region(region)


func _on_suggestion_meta_clicked(meta) -> void:
	"""CC-1: a click on an offer takes exactly that offer — as Tab does, it
	fills the line and never sends."""
	var m := str(meta)
	if not m.begins_with("sugg:") or command_input == null or not command_input.editable:
		return
	var i := int(m.substr(5))
	if i < 0 or i >= _suggestions.size():
		return
	_take_suggestion(i)
	command_input.grab_focus()
	_resume_editing()
	command_input.caret_column = command_input.text.length()


func _order_input_ready() -> bool:
	"""A map gesture may act: nothing on the wire (the line open, no chip in
	flight), no modal, no screen, no pause menu."""
	return (command_input != null and command_input.editable
		and not _chip_command_in_flight
		and not _is_modal_dialog_open() and not _is_screen_open()
		and not (pause_menu != null and pause_menu.visible))


func _clear_order_selection() -> void:
	"""Let the selection go — the ring, the tint, the ghost, the strip, and a
	card still open (shut, nothing sent)."""
	_directive_waiting = 0   # row IC: a list still on its way is let go with it
	var card_open := _order_card_open()
	if _order_marshal == "" and not card_open and _order_group.is_empty():
		return
	_order_serial += 1
	_order_marshal = ""
	_order_group = []   # CC-5: the group goes with it
	_order_reach = {}
	_order_quotes = {}
	_order_quote_pending = {}
	_order_hover_key = ""
	_order_card_key = ""
	_order_go_pending = ""   # row PW: a click that waited on a quote waits no more
	_order_card_wait = ""
	_group_from_army = ""   # row IC: and the army it was picked from
	_group_pick = ""   # row IC, Session 2: and a pick that was waiting
	if _order_dwell != null:
		_order_dwell.stop()
	if map_area and map_area.has_method("clear_order_selection"):
		map_area.clear_order_selection()
	if card_open and not _directive_offer_held:
		order_card.close_card()
		# Row IC, directives (the review): a list shut under a let-go selection
		# is said in the log, and the typed line it held is let go with it.
		_directive_card_typed = ""
		if order_card.has_method("given_up_words"):
			var shut := str(order_card.given_up_words())
			if shut != "":
				add_output("[color=#" + Utils.COLOR_INFO + "]Not given: " + Utils.humanize_nation_keys_in_text(shut)
					+ " — nothing was spent.[/color]")
		_update_war_panel_visibility()
	_render_order_strip()
	_ui6_mark_selected()   # Session UI-6: and the marshal row lets him go


func _order_card_open() -> bool:
	return order_card != null and order_card.visible


# ── the next idle marshal ──────────────────────────────────────────────────

func _idle_marshals() -> Array:
	"""Our corps in the field with nothing to do — no standing order, no
	works, no drill, no square — in the board's roster order."""
	var out: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary):
		return out
	for key in marshals.keys():
		var k := str(key)
		if not _own_field_marshal(k):
			continue
		var ts = _marshal_entry(k).get("tactical_state", {})
		if not (ts is Dictionary):
			continue
		if bool(ts.get("in_strategic_mode", false)) or str(ts.get("strategic_command_type", "")) != "":
			continue
		if (bool(ts.get("fortified", false)) or bool(ts.get("drilling", false))
				or bool(ts.get("drilling_locked", false)) or bool(ts.get("square_formation", false))):
			continue
		# Row IC, Session 2 (IC-7): told to "stay put" this turn - not idle today
		if bool(ts.get("stay_put", false)):
			continue
		out.append(k)
	return out


func _install_suggestion_row() -> void:
	"""One RichTextLabel, inside the terminal's OWN VBox, above the input.

	NOT a CanvasLayer. `BottomLeftUI` is a plain PanelContainer at the scene
	root, so every CanvasLayer >= 25 (war HUD 25, region panel 26, screens 50,
	top bar 75) would draw over a popup placed here — and a surface authored
	at a fixed size is exactly what IQ-10 found breaking at Interface Scale
	2.0. A child of the terminal's own layout reflows with the panel the
	player can already resize, and inherits `content_scale_factor` by
	construction rather than by a clamp.
	"""
	if _suggestion_row != null or not COMPLETIONS_ACTIVE:
		return
	var input_row := command_input.get_parent()
	if input_row == null:
		return
	var layout := input_row.get_parent()
	if layout == null:
		return
	_suggestion_row = RichTextLabel.new()
	_suggestion_row.name = "CompletionRow"
	_suggestion_row.bbcode_enabled = true
	_suggestion_row.fit_content = true
	_suggestion_row.scroll_active = false
	# CC-1: each offer is a link — a click takes it exactly as Tab does
	# (fills the line, never sends).
	_suggestion_row.mouse_filter = Control.MOUSE_FILTER_STOP
	_suggestion_row.meta_underlined = false
	_suggestion_row.meta_clicked.connect(_on_suggestion_meta_clicked)
	# CX3-R8. The row took no font override, so it inherited the theme's
	# RichTextLabel 16 while the terminal's own prose is 11 and the line it
	# completes is 12 — measured off the live nodes, capitals 21px against
	# 14px and 16px, half again as tall as the game's prose. A suggestion is
	# an aside, and it now matches the line it is completing.
	# UXR-1 (October 9, 2026): the floor lifted the command line to the
	# theme's 16. UXR-2 (October 12, 2026): so the row takes NO override —
	# the theme's RichTextLabel 16 is the LineEdit's 16, one source for both
	# (the driven pin `test_cx7_predictor_driven` holds the two equal).
	_suggestion_row.visible = false
	layout.add_child(_suggestion_row)
	layout.move_child(_suggestion_row, input_row.get_index())
	# Session UI-6 (N6): the readback row, right after it — next to the line.
	_ui6_install_readback_row(layout, input_row)


func _own_marshal_names() -> Array:
	var out := []
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for name in marshals.keys():
			out.append(Utils.humanize_entity_name(str(name)))
	out.sort()
	return out


func _enemy_rows() -> Array:
	"""[[shown name, province]] for every visible corps France is AT WAR
	with. Fog-honest by construction: `game_state.enemies` is the
	fog-filtered payload, and the completer keeps no roster of its own.
	CX-R2: that dict holds EVERY foreign corps — France's Bavarian ally and
	neutral Prussia included — and `attack` is an order, not a declaration,
	so only `at_war_with_player` (the executor's own `is_at_war`) is kept."""
	var rows := []
	var enemies = _last_game_state.get("enemies", {})
	if enemies is Dictionary:
		for name in enemies.keys():
			var row = enemies[name]
			if row is Dictionary and bool(row.get("at_war_with_player", false)):
				rows.append([Utils.humanize_entity_name(str(name)),
					str(row.get("location", ""))])
	return rows


func _region_names() -> Array:
	"""Every province NAME. Public by the same rule the question desk states
	for a province's holder — the map already paints all 126 of them. What is
	never offered here is who stands in one."""
	var out := []
	var map_data = _last_game_state.get("map_data", {})
	if map_data is Dictionary:
		for name in map_data.keys():
			out.append(str(name))
	out.sort()
	return out


# ── CX-R2: every pool nearest-first, and drawn from the executor's answer ──

func _marshal_key_for(shown: String) -> String:
	"""The payload key of the marshal printed as `shown`."""
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			if Utils.humanize_entity_name(str(key)) == shown:
				return str(key)
	return shown


func _completion_topology() -> Dictionary:
	if map_area != null and map_area.has_method("get_region_topology"):
		var topology = map_area.get_region_topology()
		if topology is Dictionary:
			return topology
	return {}


func _link_id(a: String, b: String) -> String:
	return (a + "|" + b) if a < b else (b + "|" + a)


func _closed_crossings() -> Dictionary:
	"""The sea links the navy shuts to us — `naval_overlay.sea_link_verdicts`,
	the crossing verdicts the map already tints (shown = applied). Row FUN,
	FUN-5: every crossing on the map — the straits too — from `crossings`
	when the payload carries it; the tracked list otherwise."""
	var closed := {}
	var overlay = _last_game_state.get("naval_overlay", {})
	if overlay is Dictionary:
		var rows = overlay.get("crossings", [])
		if not (rows is Array) or (rows as Array).is_empty():
			rows = overlay.get("sea_link_verdicts", [])
		for verdict in rows:
			if verdict is Dictionary and not (str(verdict.get("verdict", "")) in _OPEN_CROSSINGS):
				closed[_link_id(str(verdict.get("link_a", "")),
					str(verdict.get("link_b", "")))] = true
	return closed


func _march_distances(origin: String) -> Dictionary:
	"""Steps from `origin` over the provinces a march may enter — our own
	soil and every court in `passable_nations`, through no sea crossing the
	navy shuts: the road the executor's lawful route takes. {} before the
	topology has arrived."""
	var topology := _completion_topology()
	var dist := {}
	if origin == "" or topology.is_empty():
		return dist
	var passable := {}
	for nation in _last_game_state.get("passable_nations", []):
		passable[str(nation)] = true
	var map_data = _last_game_state.get("map_data", {})
	if not (map_data is Dictionary):
		map_data = {}
	var closed := _closed_crossings()
	dist[origin] = 0
	var queue := [origin]
	var head := 0
	while head < queue.size():
		var here: String = queue[head]
		head += 1
		for nxt in topology.get(here, []):
			var name := str(nxt)
			if dist.has(name) or closed.has(_link_id(here, name)):
				continue
			var region = map_data.get(name, {})
			var holder := str(region.get("controller", "")) if region is Dictionary else ""
			if holder != "" and not passable.has(holder):
				continue
			dist[name] = int(dist[here]) + 1
			queue.append(name)
	return dist


func _plain_distances(origin: String) -> Dictionary:
	"""Steps from `origin` over every road on the map — how `world.get_distance`
	measures scouting range and the danger a retreat needs. {} before the
	topology has arrived."""
	var topology := _completion_topology()
	var dist := {}
	if origin == "" or topology.is_empty():
		return dist
	dist[origin] = 0
	var queue := [origin]
	var head := 0
	while head < queue.size():
		var here: String = queue[head]
		head += 1
		for nxt in topology.get(here, []):
			var name := str(nxt)
			if not dist.has(name):
				dist[name] = int(dist[here]) + 1
				queue.append(name)
	return dist


func _nearest_first(rows: Array, dist: Dictionary) -> Array:
	"""`rows` = [[shown, province]] → the shown names, nearest province
	first, then alphabetically. A row whose province `dist` never reached is
	dropped — no road leads there. With no distances at all (the topology
	has not arrived) the rows come back alphabetically, unjudged."""
	var ranked := []
	for row in rows:
		var place := str(row[1])
		if dist.is_empty():
			ranked.append([0, str(row[0])])
		elif dist.has(place):
			ranked.append([int(dist[place]), str(row[0])])
	ranked.sort_custom(func(a, b): return a[0] < b[0] or (a[0] == b[0] and a[1] < b[1]))
	var out := []
	for row in ranked:
		out.append(row[1])
	return out


func _enemy_offers(origin: String) -> Array:
	"""Enemies France is at war with, nearest to `origin` first over the road
	a march may take; one no lawful road reaches is not offered."""
	return _nearest_first(_enemy_rows(), _march_distances(origin))


func _marshal_offers(origin: String, except_key: String) -> Array:
	"""Our other marshals ON THE MAP (a prisoner can be neither supported nor
	awaited), nearest to `origin` first over the road a march may take."""
	var rows := []
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			var name := str(key)
			if name == except_key or _marshal_entry(name).is_empty():
				continue
			# Where the payload says he is — a prisoner is still somewhere
			# (his captor's capital), so it is the map entry above, not the
			# distance below, that leaves him out.
			var row = marshals[key]
			var where := str(row.get("location", "")) if row is Dictionary else ""
			rows.append([Utils.humanize_entity_name(name), where])
	return _nearest_first(rows, _march_distances(origin))


func _province_offers(slot: String, entry: Dictionary, march: Dictionary,
		plain: Dictionary) -> Array:
	"""The province pools. `march` / `plain` are the distances from where he
	stands (`_march_distances` / `_plain_distances`)."""
	var here := str(entry.get("location", ""))
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		state = {}
	var rows := []
	match slot:
		"R":
			for name in march.keys():
				if str(name) != here:
					rows.append([str(name), str(name)])
			return _nearest_first(rows, march) if not march.is_empty() else []
		"A":
			# The move executor's own probe (`move_open`), nearest first.
			for name in state.get("move_open", []):
				rows.append([str(name), str(name)])
			return _nearest_first(rows, plain)
		"S":
			var reach := int(state.get("scout_range", 0))
			for name in plain.keys():
				if str(name) != here and int(plain[name]) <= reach:
					rows.append([str(name), str(name)])
			return _nearest_first(rows, plain) if not plain.is_empty() else []
		"H":
			# A detachment is left where the corps stands — never elsewhere.
			# Whether it WILL be left is `garrison_refusal`, read once, by
			# `_verb_open`, like every other gated verb.
			return [here]
	return []


func _in_visible_danger(entry: Dictionary, plain: Dictionary) -> bool:
	"""`retreat` is refused unless an enemy threatens him. The executor's
	test (`world.is_in_danger`) counts corps the player cannot see, so it is
	deliberately NOT shipped — on every response it would say where a hidden
	enemy stands. The completer asks only what the map shows: an enemy at
	war, seen now (a stale sighting is not a position), in his province or
	one march away. It may leave out a retreat the executor would take (a
	hidden threat; cavalry two marches off); it never offers one refused for
	want of danger."""
	var here := str(entry.get("location", ""))
	var enemies = _last_game_state.get("enemies", {})
	if not (enemies is Dictionary):
		return false
	for name in enemies.keys():
		var row = enemies[name]
		if not (row is Dictionary) or not bool(row.get("at_war_with_player", false)):
			continue
		if str(row.get("fog_level", "")) == "stale":
			continue
		var where := str(row.get("location", ""))
		if where == here or (plain.has(where) and int(plain[where]) <= 1):
			return true
	return false


func _verb_open(verb: String, entry: Dictionary, plain: Dictionary) -> bool:
	"""A no-target verb's own gate: its `<verb>_refusal` is empty (the
	executor would take it). A missing field is a closed gate."""
	# CRT-9 (CQ-24): the marshal's STATE first — the one probe
	# (`tactical_state.order_refusals`) the chips read too. A fortified
	# man is offered no `move to`, a drill-locked man no order at all, a
	# routed man no `attack` / `march to` / `scout`, and nobody an order
	# the turn's actions cannot pay for.
	if not _state_open(verb, entry):
		return false
	if verb == "retreat":
		return _in_visible_danger(entry, plain)
	if not _VERB_GATE_FIELD.has(verb):
		return true
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		return false
	return str(state.get(_VERB_GATE_FIELD[verb], "-")) == ""


func _state_open(verb: String, entry: Dictionary) -> bool:
	"""CRT-9 (CQ-24): false when the marshal's state or the turn's actions
	refuse `verb` (`tactical_state.order_refusals`); a missing map is open
	(an older payload — the verb's own gate still decides)."""
	var state = entry.get("tactical_state", {})
	if not (state is Dictionary):
		return true
	var refusals = state.get("order_refusals", {})
	if not (refusals is Dictionary):
		return true
	return str(refusals.get(str(_STATE_PROBE_VERB.get(verb, verb)), "")) == ""


func _starts_with_ci(text: String, prefix: String) -> bool:
	return text.to_lower().begins_with(prefix.to_lower())


func _build_completions(typed: String) -> Array:
	"""History first, then the slot the prefix says the player is in."""
	if not COMPLETIONS_ACTIVE:
		return []
	var prefix := typed
	var out := []
	var seen := {}
	# CC-0: an order offered beside the line, and a draft parked for it, head
	# the row whatever is typed — the row is rebuilt every keystroke, and an
	# offer that vanished on the next key would be an overwrite by delay.
	for held in [_offered_command, _parked_draft]:
		var h := str(held)
		if h != "" and h != typed and not seen.has(h.to_lower()):
			seen[h.to_lower()] = true
			out.append(h)
	if prefix.strip_edges() == "":
		# Row PW part 3: an empty line asked for ideas (Tab, or a click on it)
		# offers what the typed line is best at — never over an offer held.
		if out.is_empty() and _line_ideas_wanted:
			return _pw3_line_ideas()
		return out

	# 1. What this player has already sent — 86% of the archive is exact
	#    repeats, so a past command is the likeliest next one, and it costs
	#    nothing to keep. UI6-X1: only the lines today's board can stand
	#    behind (a fogged name withholds its line).
	var remembered := _history_safe_lines()
	for i in range(remembered.size() - 1, -1, -1):
		var past := str(remembered[i])
		if _starts_with_ci(past, prefix) and not seen.has(past.to_lower()):
			seen[past.to_lower()] = true
			out.append(past)
			if out.size() >= MAX_SUGGESTIONS:
				return out

	# 2. The grammar. `<Marshal>, <verb> <target>` — find which slot we are
	#    in and complete only that one.
	var comma := prefix.find(",")
	if comma < 0:
		_add_addressee_or_bare(prefix, out, seen)
	else:
		var who := prefix.substr(0, comma).strip_edges()
		var rest := prefix.substr(comma + 1).strip_edges()
		var marshals := _own_marshal_names()
		var matched := ""
		for name in marshals:
			if str(name).to_lower() == who.to_lower():
				matched = str(name)
				break
		if matched == "":
			_add_addressee_or_bare(prefix, out, seen)
		else:
			_add_verb_or_target(matched, rest, prefix, out, seen)
	return out


func _add_addressee_or_bare(prefix: String, out: Array, seen: Dictionary) -> void:
	for name in _own_marshal_names():
		var line := str(name) + ", "
		if _starts_with_ci(line, prefix) and not seen.has(line.to_lower()):
			seen[line.to_lower()] = true
			out.append(line)
			if out.size() >= MAX_SUGGESTIONS:
				return
	for entry in _BARE_COMMANDS:
		var bare := str(entry[0])
		if _starts_with_ci(bare, prefix) and not seen.has(bare.to_lower()):
			seen[bare.to_lower()] = true
			out.append(bare)
			if out.size() >= MAX_SUGGESTIONS:
				return


func _is_region_name(name: String) -> bool:
	return _canonical_region(name) != ""


func _canonical_region(name: String) -> String:
	"""The province's own spelling for a case-insensitive match, or ""."""
	var wanted := name.strip_edges().to_lower()
	if wanted == "":
		return ""
	for region in _region_names():
		if str(region).to_lower() == wanted:
			return str(region)
	return ""


func _continuation_head(after: String) -> String:
	"""The head order's own target — the words before the first `then` /
	`until` / `for`, which may be none (`hold until …` holds where he
	stands). CX-R2: the cut used to look for " until" WITH its leading space,
	and `strip_edges` had already removed it, so the moment the player typed
	the word the continuation was built for — `Ney, hold until ` — every
	offer vanished (the head read as a province called "until")."""
	var kept := []
	for word in after.split(" ", false):
		if str(word).to_lower() in ["then", "until", "for"]:
			break
		kept.append(word)
	return " ".join(kept)


func _add_continuations(marshal: String, rest: String, out: Array,
		seen: Dictionary) -> void:
	"""CR-7-7: offer `then attack <E>` after a complete march, and the
	hold's `until <M> arrives` / `for 3 turns` / `until relieved` after a
	complete hold. Only when the head's own target is a real province name
	(or the hold names none), so nothing is offered on a half-typed target."""
	var typed := marshal + ", " + rest
	# CX-R2: the head must be a march his road reaches (a two-step order
	# whose first step is refused is refused whole), the attack is drawn
	# nearest the DESTINATION, and the awaited marshal nearest the ground
	# being held.
	var key := _marshal_key_for(marshal)
	var here := str(_marshal_entry(key).get("location", ""))
	var reach := _march_distances(here)
	for entry in _CONTINUATIONS:
		var verb := str(entry[0])
		var cont := str(entry[1])
		var slot := str(entry[2])
		if not (_starts_with_ci(rest, verb + " ") or rest.to_lower() == verb):
			continue
		# CRT-9 (CQ-24): a two-step order whose head his state refuses is
		# refused whole (`march to` reads the probe's `march`).
		var head_entry := _marshal_entry(key)
		if not head_entry.is_empty() and not _state_open(
				"march to" if verb == "move to" else verb, head_entry):
			continue
		var after := rest.substr(verb.length()).strip_edges()
		var head_target := _continuation_head(after)
		var base := ""
		var ground := here
		if verb == "hold":
			if head_target != "" and not _is_region_name(head_target):
				continue
			if head_target != "":
				ground = _canonical_region(head_target)
				if ground != here and not reach.has(ground):
					continue
			base = marshal + ", hold" + ("" if head_target == "" else " " + ground)
		else:
			if not _is_region_name(head_target):
				continue
			ground = _canonical_region(head_target)
			if ground == here or not reach.has(ground):
				continue
			base = marshal + ", " + verb + " " + ground
		var lines := []
		if slot == "E":
			for enemy in _enemy_offers(ground):
				lines.append(base + " " + cont + " " + str(enemy))
		elif slot == "M":
			for name in _marshal_offers(ground, key):
				lines.append(base + " " + cont + " " + str(name) + " arrives")
		else:
			lines.append(base + " " + cont)
		for line in lines:
			var full := str(line)
			if not _starts_with_ci(full, typed):
				continue
			if seen.has(full.to_lower()):
				continue
			seen[full.to_lower()] = true
			out.append(full)
			if out.size() >= MAX_SUGGESTIONS:
				return


func _add_verb_or_target(marshal: String, rest: String, _prefix: String,
		out: Array, seen: Dictionary) -> void:
	# CX3-R12: `_prefix` is unused ON PURPOSE. The verdict measured that
	# filtering by it, as the sibling `_add_addressee_or_bare` does, ships a
	# P2: this branch NORMALISES the player's spacing ("Ney,attack " offers
	# "Ney, attack Mack"), and the canonical line is never a completion of
	# the line as typed — wired, 1,016 of 1,486 measured lines went silent.
	# CX-R2: a marshal not on the map (a prisoner, or on administrative
	# duty) takes no field order — offer him none.
	var key := _marshal_key_for(marshal)
	var entry := _marshal_entry(key)
	if entry.is_empty():
		return
	_add_continuations(marshal, rest, out, seen)
	if out.size() >= MAX_SUGGESTIONS:
		return
	var here := str(entry.get("location", ""))
	var march := _march_distances(here)
	var plain := _plain_distances(here)
	for row in _MARSHAL_VERBS:
		var verb := str(row[0])
		var slot := str(row[1])
		# CX-R2: the pool, drawn once, decides both halves — a verb whose
		# pool is empty, or whose own gate is shut, is not offered at all.
		var pool: Array = []
		if slot == "E":
			pool = _nearest_first(_enemy_rows(), march)
		elif slot == "M":
			pool = _marshal_offers(here, key)
		elif slot != "":
			pool = _province_offers(slot, entry, march, plain)
		var offered := (_verb_open(verb, entry, plain)
			and (slot == "" or not pool.is_empty()))
		if not _starts_with_ci(rest, verb):
			# Still typing the verb.
			if offered and _starts_with_ci(verb, rest):
				var line := marshal + ", " + verb + ("" if slot == "" else " ")
				if not seen.has(line.to_lower()):
					seen[line.to_lower()] = true
					out.append(line)
					if out.size() >= MAX_SUGGESTIONS:
						return
			continue
		if slot == "" or not offered:
			continue
		# The verb is typed — complete its TARGET, nearest first.
		var tail := rest.substr(verb.length()).strip_edges()
		for candidate in pool:
			if tail != "" and not _starts_with_ci(str(candidate), tail):
				continue
			var full := marshal + ", " + verb + " " + str(candidate)
			if seen.has(full.to_lower()):
				continue
			seen[full.to_lower()] = true
			out.append(full)
			if out.size() >= MAX_SUGGESTIONS:
				return


func _pw3_line_ideas() -> Array:
	var out: Array = []
	var who_key: String = _order_marshal
	if who_key == "":
		var idle := _idle_marshals()
		if not idle.is_empty():
			who_key = str(idle[0])
	var who := ""
	var origin := ""
	if who_key != "" and not _marshal_entry(who_key).is_empty():
		who = Utils.humanize_entity_name(who_key)
		origin = str(_marshal_entry(who_key).get("location", ""))
	var foes: Array = _enemy_offers(origin) if origin != "" else []
	var foe := str(foes[0]) if not foes.is_empty() else ""
	if who != "":
		out.append("what can %s do?" % who)
		if foe != "":
			out.append("what if %s attacks %s?" % [who, foe])
	out.append("what now?")
	out.append(("where is %s?" % foe) if foe != "" else "who is my best general?")
	return out


func _pw3_want_line_ideas() -> void:
	"""Tab on an empty line, or a click on it: the ideas stand until the line
	is typed into, sent, or let go."""
	if not COMPLETIONS_ACTIVE or command_input == null or not command_input.editable:
		return
	if command_input.text.strip_edges() != "":
		return
	_line_ideas_wanted = true
	_refresh_suggestions()


func _pw3_drop_line_ideas() -> void:
	if _line_ideas_wanted:
		_line_ideas_wanted = false
		if command_input != null and command_input.text.strip_edges() == "":
			_refresh_suggestions()


func _refresh_suggestions() -> void:
	if not COMPLETIONS_ACTIVE or _suggestion_row == null:
		return
	_suggestions = _build_completions(command_input.text)
	_suggestion_index = 0
	_render_suggestions()


func _render_suggestions() -> void:
	if _suggestion_row == null:
		return
	if _suggestions.is_empty():
		_suggestion_row.visible = false
		_suggestion_row.text = ""
		return
	# Session UI-6 (the readers: "a dense line of five whole sentences"): the
	# words every offer shares print dim and each offer's own tail in gold, so
	# the eye lands on what differs; the highlighted offer stands in brackets,
	# its tail the brightest. The offered lines, their marks and their links
	# are unchanged (the row's theme font is the line's, CX3-R8).
	var shared := _ui6_shared_offer_head()
	var lit_hex: String = Utils.UI_GOLD_BRIGHT.to_html(false)
	var parts := []
	for i in range(_suggestions.size()):
		var line := str(_suggestions[i]).strip_edges()
		# CC-0: mark what is held beside the line — the offer (↳) and the
		# player's own parked draft (↩) — so neither reads as a guess.
		var raw := str(_suggestions[i])
		var mark := ""
		if raw == _offered_command:
			mark = "↳ "
		elif raw == _parked_draft:
			mark = "↩ "
		var head := ""
		var tail := line
		if shared != "" and line.length() > shared.length() and line.begins_with(shared):
			head = line.substr(0, shared.length())
			tail = line.substr(shared.length())
		var shown: String
		if i == _suggestion_index:
			shown = (Utils.bbcode_color("[" + mark, Utils.COLOR_GOLD) + _ui6_dim(head)
				+ Utils.bbcode_color(tail, lit_hex) + Utils.bbcode_color("]", Utils.COLOR_GOLD))
		else:
			shown = _ui6_dim(mark + head) + Utils.bbcode_color(tail, Utils.COLOR_GOLD)
		# IC3-N1's sibling (row FR, Session FR-1): an offer writes into the line —
		# said on its hover, the hint inside the link (the read-back chips' idiom)
		shown = Utils.bb_hint(shown, COMPLETION_FILL_TIP)
		parts.append("[url=sugg:%d]%s[/url]" % [i, shown])   # CC-1: clickable
	var hint := "(Tab)" if _suggestions.size() < 2 else "(Tab · ↓)"
	_suggestion_row.text = ("  " + "   ".join(parts) + "  "
		+ Utils.bbcode_color(hint, Utils.COLOR_INFO))
	_suggestion_row.visible = true


func _cycle_suggestion() -> bool:
	"""Move the highlight to the next offer. CX3-R1."""
	if _suggestions.is_empty():
		return false
	_suggestion_index = (_suggestion_index + 1) % _suggestions.size()
	_render_suggestions()
	return true


func _cycle_suggestion_back() -> bool:
	"""CX3-R6: Shift+Tab — the highlight steps to the previous offer."""
	if _suggestions.is_empty():
		return false
	_suggestion_index = (_suggestion_index - 1 + _suggestions.size()) % _suggestions.size()
	_render_suggestions()
	return true


func _accept_suggestion() -> bool:
	"""Tab takes the highlighted line; Tab again walks the list.

	It NEVER sends. The player still presses Enter, so a completion can no
	more issue an order by itself than the tutorial's suggest chip can — the
	same rule, for the same reason (`tutorial_overlay.gd`: "NEVER sends a
	command … muscle memory for a typed-command game").
	"""
	if not COMPLETIONS_ACTIVE or _suggestions.is_empty():
		return false
	if command_input.text == str(_suggestions[_suggestion_index]):
		_suggestion_index = (_suggestion_index + 1) % _suggestions.size()
	_take_suggestion(_suggestion_index)
	return true


func _take_suggestion(i: int) -> void:
	"""Put offer `i` on the line (Tab, Down-then-Tab, or a click — CC-1).

	CC-0: taking the order held beside the line PARKS the player's draft in
	its place, and taking the parked draft puts the order back beside it — a
	swap, never a loss."""
	var chosen := str(_suggestions[i])
	var before: String = command_input.text
	if before.strip_edges() != "" and before != chosen:
		if chosen == _offered_command:
			_parked_draft = before
			_offered_command = ""
		elif chosen == _parked_draft:
			_offered_command = before
			_parked_draft = ""
	_suggestion_index = i
	command_input.text = chosen
	command_input.caret_column = command_input.text.length()
	_refresh_after_accept()
	_refresh_draft_glow()
	_readback_sync()   # Session UI-6: the taken offer is read


func _refresh_after_accept() -> void:
	"""Re-derive from the newly filled line so the NEXT slot is offered
	immediately — type `ne`, Tab, and the verbs are already there."""
	var kept: String = str(_suggestions[_suggestion_index]) if not _suggestions.is_empty() else ""
	_suggestions = _build_completions(command_input.text)
	_suggestion_index = 0
	for i in range(_suggestions.size()):
		if str(_suggestions[i]) == str(kept):
			_suggestion_index = i
			break
	_render_suggestions()
	_readback_sync()   # Session UI-6: the filled line is read


func _clear_suggestions() -> void:
	_line_ideas_wanted = false   # row PW part 3: the ideas go with the line they stood over
	_suggestions = []
	_suggestion_index = 0
	_render_suggestions()


func _ui6_dress_send_button() -> void:
	"""N7: folded, Execute is a send glyph (a sealed letter — the order goes
	out) that stands only while the line holds an order (`_refresh_send_button`;
	Enter sends either way); On the page, the authored words."""
	if send_button == null:
		return
	if Utils.explanations_folded():
		Utils.apply_icon_only_button(send_button, Utils.glyph(SEND_GLYPH))
		send_button.custom_minimum_size = Vector2(SEND_GLYPH_PX, SEND_GLYPH_PX)
	else:
		send_button.icon = null
		send_button.expand_icon = false
		send_button.text = _send_words
		send_button.custom_minimum_size = Vector2.ZERO
		for state in ["normal", "hover", "pressed", "focus", "disabled"]:
			send_button.remove_theme_stylebox_override(state)
		for tone in ["icon_normal_color", "icon_hover_color", "icon_pressed_color", "icon_focus_color"]:
			send_button.remove_theme_color_override(tone)
	_refresh_send_button()


# ── the marshal row: our corps in the field, idle first ─────────────────────

func _ui6_marshal_rows() -> Array:
	"""Our corps in the field on the last board, each read by the shared kit
	(the view the selection card and the Generals' roster read too). The
	board's `marshals` are our own: no foreign corps reaches the row."""
	var rows: Array = []
	var marshals = _last_game_state.get("marshals", {})
	if not (marshals is Dictionary):
		return rows
	for key in marshals.keys():
		var k := str(key)
		if not _own_field_marshal(k):
			continue
		var row = marshals[key]
		var view: Dictionary = MarshalStateKit.from_board(_marshal_entry(k), row if row is Dictionary else {})
		rows.append({"key": k, "view": view, "status": MarshalStateKit.status_of(view)})
	return rows


func _ui6_refresh_marshal_row() -> void:
	"""A new board: the row re-reads it (it rebuilds only on a change)."""
	if _marshal_row == null or not is_instance_valid(_marshal_row):
		return
	_marshal_row.set_rows(_ui6_marshal_rows())
	if _marshal_row.has_method("set_armies"):
		_marshal_row.set_armies(_ic_armies)   # row IC: the named armies, first on the row
	_ui6_mark_selected()


func _ui6_mark_selected() -> void:
	"""The selection changed: his chip wears the bright rim (a group: none —
	row IC: a group that is exactly an army lights the army's chip)."""
	if _marshal_row != null and is_instance_valid(_marshal_row):
		_marshal_row.set_selected(_order_marshal)
		if _marshal_row.has_method("set_selected_army"):
			_marshal_row.set_selected_army(_ic_army_matching(_order_group))


# ── the offers: the shared head dim, each tail gold ─────────────────────────

func _ui6_shared_offer_head() -> String:
	"""The words every offer begins with, cut back to a whole word (the slot
	the player is in): "Ney, attack " over "Ney, attack Mack" and "Ney, attack
	Deroy". One offer shares what the player has typed of it."""
	var lines: Array = []
	for s in _suggestions:
		lines.append(str(s).strip_edges())
	if lines.is_empty():
		return ""
	var head: String = str(lines[0])
	if lines.size() == 1:
		var typed: String = str(command_input.text) if command_input != null else ""
		head = head.substr(0, typed.length()) if head.to_lower().begins_with(typed.to_lower()) else ""
	else:
		for other in lines:
			var o := str(other)
			var n := 0
			var top := mini(head.length(), o.length())
			while n < top and head[n] == o[n]:
				n += 1
			head = head.substr(0, n)
	var cut := head.rfind(" ")
	return head.substr(0, cut + 1) if cut >= 0 else ""


func _ui6_dim(text: String) -> String:
	return Utils.bbcode_color(text, Utils.COLOR_INFO) if text != "" else ""


func _write_on_the_line(line: String) -> void:
	"""A sentence written on the command line for the player to send or change
	(a ready task, a desk row's order) - the read-back's fill idiom: the caret
	at its end, the line read back, nothing sent."""
	if line.strip_edges() == "" or command_input == null or not command_input.editable:
		return
	command_input.text = line
	command_input.caret_column = line.length()
	command_input.grab_focus()
	_resume_editing()
	_on_command_text_changed(command_input.text)


func _ui6_pen_writes_marshal(key: String) -> void:
	"""CC-1's pen for the marshal row: with a draft on the line his name is
	written at the caret — over a typed prefix of it where the line waits for
	a name, else where the caret stands (as a Shift-click on his piece writes
	it). It never sends."""
	if command_input == null or not command_input.editable or key == "":
		return
	var shown := Utils.humanize_entity_name(key)
	_line_insert_name(shown, maxi(_click_name_plan(shown), 0), false)


# ── the readback (N6) ───────────────────────────────────────────────────────

func _ui6_install_readback_row(layout: Node, input_row: Node) -> void:
	"""THE READBACK ROW: one RichTextLabel in the window's own VBox, right
	after the completion row, next to the line it reads. No font override
	(the theme's 16 is the line's, as the completion row's is). Measured,
	never fit_content (UXR-2's scroll rule): its height is its wrapped lines'
	(`_readback_fit_now`) — the bar grows upward while it stands. Its links
	FILL the line; nothing here ever sends."""
	if _readback_row != null or layout == null or input_row == null:
		return
	_readback_row = RichTextLabel.new()
	_readback_row.name = "ReadbackRow"
	_readback_row.bbcode_enabled = true
	_readback_row.fit_content = false
	_readback_row.scroll_active = false
	_readback_row.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_readback_row.meta_underlined = false
	_readback_row.mouse_filter = Control.MOUSE_FILTER_STOP
	_readback_row.visible = false
	_readback_row.meta_clicked.connect(_on_readback_meta_clicked)
	_readback_row.resized.connect(_readback_fit_now)
	layout.add_child(_readback_row)
	layout.move_child(_readback_row, input_row.get_index())
	_readback_timer = Timer.new()
	_readback_timer.name = "ReadbackDebounce"
	_readback_timer.one_shot = true
	_readback_timer.timeout.connect(_readback_ask)
	add_child(_readback_timer)


func _readback_sync() -> void:
	"""The one seam every code write of the line calls (a code write emits no
	`text_changed`): the history walk, an offer taken, a relay filled, a draft
	restored, control returning."""
	if command_input != null:
		_readback_changed(command_input.text)


func _readback_changed(text: String) -> void:
	"""The line changed: ask — after READBACK_DEBOUNCE_SEC at rest — how the
	backend would read it, if it could be an order; a remembered reading shows
	at once; the reading on show dims (kept, never blanked) until the new one
	lands; an empty or unwanted line hides the row."""
	if _readback_row == null:
		return
	var line := text.strip_edges()
	if not _readback_wanted(line):
		_readback_cancel()
		return
	if _readback_cache.has(line):
		_readback_settle()
		_readback_render(_readback_cache[line])
		return
	_readback_dim()
	_readback_settle()
	_readback_asked = line
	if _readback_timer != null:
		_readback_timer.start(READBACK_DEBOUNCE_SEC)


func _readback_wanted(line: String) -> bool:
	"""Ask only for a line that could be an order: 4 to 500 characters, the
	line open (no modal, not after the Fall), no cheat or debug line, and an
	addressee's comma, a first word the completer knows (or a question's), or
	the name of one of our marshals. Settings → DISPLAY → Readback."""
	if _readback_row == null or not UiSettings.get_readback():
		return false
	if line.length() < READBACK_MIN_CHARS or line.length() > READBACK_MAX_CHARS:
		return false
	if command_input == null or not command_input.editable or _campaign_over or _is_modal_dialog_open():
		return false
	var low := line.to_lower()
	if low.begins_with("cheat ") or low.begins_with("debug "):
		return false
	if line.find(",") >= 2:
		return true
	var words := _history_words(line)
	if words.is_empty():
		return false
	var first := str(words[0])
	if first in READBACK_LEAD_WORDS:
		return true
	for row in _MARSHAL_VERBS:
		if first == str(row[0]).split(" ")[0]:
			return true
	for row in _BARE_COMMANDS:
		if first == str(row[0]).split(" ")[0]:
			return true
	var own := {}
	for shown in _own_marshal_names():
		for w in _history_words(str(shown)):
			own[str(w)] = true
	for w in words:
		if own.has(str(w)):
			return true
	return false


func _readback_ask() -> void:
	"""The rest ran out: ONE request for the line as it stands now (its own
	HTTPRequest — a /command never queues behind it)."""
	if command_input == null or api_client == null or not api_client.has_method("get_parse_preview"):
		return
	var line: String = command_input.text.strip_edges()
	if line == "" or line != _readback_asked or not _readback_wanted(line):
		return
	_readback_serial += 1
	var serial := _readback_serial
	api_client.get_parse_preview(line, func(reading): _on_readback(serial, line, reading))


func _on_readback(serial: int, line: String, reading) -> void:
	"""A stale answer is dropped — by its serial AND by its line (the backend
	echoes the line it read) — and so is one for a closed line; `busy` and a
	failed wire ({}) keep the old reading dimmed."""
	if serial != _readback_serial or command_input == null or not command_input.editable:
		return
	if not (reading is Dictionary) or (reading as Dictionary).is_empty():
		return
	var resp: Dictionary = reading
	var now: String = command_input.text.strip_edges()
	if line != now or str(resp.get("line", "")) != now:
		return
	if str(resp.get("kind", "")) == "busy":
		return
	if _readback_cache.size() >= READBACK_CACHE_MAX:
		_readback_cache.clear()
	_readback_cache[line] = resp
	_readback_render(resp)


func _readback_settle() -> void:
	"""The rest and the question in flight are dropped (its answer, if it
	still lands, reaches nobody — the serial moved on)."""
	if _readback_timer != null:
		_readback_timer.stop()
	_readback_serial += 1
	_readback_asked = ""
	if api_client != null and api_client.has_method("cancel_parse_preview"):
		api_client.cancel_parse_preview()


func _readback_cancel() -> void:
	"""The line went — a send, a closed line, an empty or unwanted line, a
	world swap: nothing waits and the row hides."""
	_readback_settle()
	_readback_hide()


func _readback_forget() -> void:
	"""A /command answer or a new board: the readings held were read on the
	old state (the backend's epoch moved with the POST)."""
	_readback_cache.clear()


func _readback_dim() -> void:
	if _readback_row != null and _readback_row.visible:
		_readback_row.modulate.a = READBACK_STALE_ALPHA


func _readback_hide() -> void:
	if _readback_row == null:
		return
	_readback_row.visible = false
	_readback_row.text = ""
	_readback_row.tooltip_text = ""
	_readback_row.custom_minimum_size = Vector2.ZERO
	_readback_row.scroll_active = false
	_readback_row.modulate.a = 1.0
	# FR1-2: the reading gone, the log takes its floor back
	if output_scroll != null:
		output_scroll.custom_minimum_size.y = _fr1_log_floor(_desk_mode_now)
	_readback_last = {}


func _readback_render(resp: Dictionary) -> void:
	"""One line in the reading's own words (the parts are built by the
	backend; the client only colours them by role): "▸" in gold for an order,
	a question, a report, the Cabinet's or a delegation; "✕" in red for a
	refusal (its reason prints inline — it IS the answer to the line, not a
	locked chip's reason); "?" in amber for an unknown name, a missing
	addressee, the secretary's reading or a standing question, with its
	candidates as links that FILL the line. Folded, the notes are the row's
	hover; the compact view drops them. `none` and `busy` change nothing."""
	if _readback_row == null:
		return
	var kind := str(resp.get("kind", ""))
	if kind == "" or kind == "none" or kind == "busy":
		_readback_dim()
		return
	var ask: bool = kind in READBACK_ASK_KINDS
	var glyph := "▸"
	var glyph_hex: String = Utils.COLOR_GOLD
	if kind == "refusal":
		glyph = "✕"
		glyph_hex = Utils.COLOR_ERROR
	elif ask:
		glyph = "?"
		glyph_hex = Utils.COLOR_WARNING
	var folded := Utils.explanations_folded()
	var compact := Utils.compact_view()
	var shown := PackedStringArray()
	var notes := PackedStringArray()
	var parts = resp.get("parts", [])
	if parts is Array:
		for part in parts:
			if not (part is Dictionary):
				continue
			var role := str((part as Dictionary).get("role", ""))
			var words := str((part as Dictionary).get("text", "")).strip_edges()
			if words == "":
				continue
			# Row IC, Session 2 (IC-8): what the line TOOK, what it did NOT
			# take and his answer are drawn on their own labelled lines below
			if role == "taken" or role == "nottaken" or role == "answer" or role == "tonight":
				continue
			if compact and words == "he may object":
				words = "may object"
			if role == "note":
				if compact:
					continue
				if folded:
					notes.append(words)
					continue
			if role == "cost":
				words = _readback_price_in_hand(words)
			shown.append(Utils.bbcode_color(_ui6_bb_escape(words), _readback_part_hex(role, ask)))
	var body := (" " + Utils.bbcode_color("·", Utils.COLOR_INFO) + " ").join(shown)
	if kind == "cabinet":
		body = "[url=cabinet:open]" + body + "[/url]"   # the Cabinet's door, as F1 opens it
	_readback_last = resp
	_readback_row.text = (Utils.bbcode_color(glyph, glyph_hex) + " " + body + _readback_chips(resp, ask)
		+ _readback_task_lines(resp))
	_readback_row.tooltip_text = Utils.clean_tip(" · ".join(notes))
	_readback_row.modulate.a = 1.0
	_readback_row.visible = true
	_readback_fit_now.call_deferred()


func _readback_task_lines(resp: Dictionary) -> String:
	"""Row IC, Session 2 (IC-8; the read-back's rows): under the reading's first
	line (who, what, the price) - "Taken" (each condition, each if-then, what a
	march does on arrival), "Not taken" (the part quoted, with the plain
	reason - never folded), "He says" (his own line), and, while a part that
	was not taken would change what he does, "Enter sends" with the line as
	understood. "" for a plain order: its reading stays one line."""
	var taken := PackedStringArray()
	var missed := PackedStringArray()
	var nights := PackedStringArray()   # row IC, Session 3: what he would do (on his own)
	var says := ""
	var parts = resp.get("parts", [])
	if parts is Array:
		for part in parts:
			if not (part is Dictionary):
				continue
			var role := str((part as Dictionary).get("role", ""))
			var words := _ui6_bb_escape(str((part as Dictionary).get("text", "")).strip_edges())
			if words == "":
				continue
			if role == "taken":
				taken.append(words)
			elif role == "nottaken":
				missed.append(words)
			elif role == "answer":
				says = words
			elif role == "tonight":
				nights.append(words)
	var out := ""
	var pad := "\n    "
	if not taken.is_empty():
		out += pad + Utils.bbcode_color("Taken: ", Utils.COLOR_INFO) \
			+ Utils.bbcode_color(" · ".join(taken), Utils.COLOR_TEXT)
	# Row IC, Session 3 (the user's "make the typing really fun"): what HE would
	# do — "Tomorrow night, as things stand: Ney attacks Mack at Swabia …" —
	# each on its own line, in the order's colour, before his answer.
	for night in nights:
		out += pad + Utils.bbcode_color(night, Utils.COLOR_COMMAND)
	if not missed.is_empty():
		out += pad + Utils.bbcode_color("Not taken: " + " · ".join(missed), Utils.COLOR_WARNING)
	if says != "":
		var speaker := "He says: "
		var face := ""
		# Row IC, Session 4 (IC-13): his NAME when the reading knows it, and
		# his portrait beside it (the small inline one - `VoiceLine`)
		if str(resp.get("marshal", "")) != "":
			speaker = _ui6_bb_escape(Utils.display_marshal_name(str(resp.get("marshal", "")))) + ": "
			face = VoiceLine.portrait_bbcode(str(resp.get("marshal", "")))
		out += pad + face + Utils.bbcode_color(speaker, Utils.COLOR_INFO) + Utils.bbcode_color(says, Utils.COLOR_TEXT)
	var understood := str(resp.get("understood", "")).strip_edges()
	if understood != "":
		out += pad + Utils.bbcode_color("Enter sends: ", Utils.COLOR_INFO) \
			+ Utils.bbcode_color(_ui6_bb_escape(understood), Utils.COLOR_GOLD)
		# (pressed in the real client) the order the dropped words MEANT stands on
		# its own line, said for what it is - at the end of the first line, in
		# brackets, nothing said what it was
		var offered := _readback_chip_links(resp)
		if offered != "":
			# (the blind reading: "it is not clear whether I can click it") a press
			# writes it on the line - nothing is sent
			out += pad + Utils.bbcode_color("Or press to write: ", Utils.COLOR_INFO) + offered
	return out


func _readback_understood(line: String) -> String:
	"""Row IC, Session 2 (IC-8): the line AS UNDERSTOOD, when the reading on
	screen is of exactly `line` and carries one - what Enter then sends."""
	if line == "" or _readback_last.is_empty() or _readback_row == null or not _readback_row.visible:
		return ""
	if str(_readback_last.get("line", "")).strip_edges() != line:
		return ""
	return str(_readback_last.get("understood", "")).strip_edges()


func _readback_part_hex(role: String, ask: bool) -> String:
	"""A part's ink by its role (the design's §3.5)."""
	match role:
		"head":
			return Utils.COLOR_WARNING if ask else Utils.COLOR_TEXT
		"warn":
			return Utils.COLOR_WARNING
		"bad":
			return Utils.COLOR_ERROR
	return Utils.COLOR_INFO


func _readback_price_in_hand(words: String) -> String:
	"""IC3-N1 (row FR, Session FR-1 — the blind readers: "actions" never said
	what it is): a plain price under the line is said against the actions in
	hand — "2 actions of the 4 in hand", the order card's own words — so the
	word reads as the pool the counter shows. Only "1 action" / "N actions",
	and only once the counter knows its pool."""
	if int(max_actions) <= 0:
		return words
	if _price_rx == null:
		_price_rx = RegEx.create_from_string("^\\d+ actions?$")
	if _price_rx.search(words) == null:
		return words
	return words + " of the %d in hand" % int(actions_remaining)


func _readback_chips(resp: Dictionary, ask: bool) -> String:
	"""The reading's candidates as links — `fill:N` FILLS the line with
	candidate N's whole line; it never sends."""
	# Row IC, Session 2: while a part of the line blocks, the offers stand on
	# their own line below "Enter sends" (`_readback_task_lines`)
	if str(resp.get("understood", "")).strip_edges() != "":
		return ""
	var links := _readback_chip_links(resp)
	if links == "":
		return ""
	return (" " + Utils.bbcode_color("—", Utils.COLOR_INFO) + " " + links
		+ (Utils.bbcode_color("?", Utils.COLOR_WARNING) if ask else ""))


func _readback_chip_links(resp: Dictionary) -> String:
	"""The candidates as `fill:N` links, a space between them ("" for none)."""
	var cands = resp.get("candidates", [])
	if not (cands is Array) or (cands as Array).is_empty():
		return ""
	var links := PackedStringArray()
	for i in range(mini((cands as Array).size(), READBACK_CHIPS_MAX)):
		var c = cands[i]
		if not (c is Dictionary):
			continue
		var label := str((c as Dictionary).get("label", "")).strip_edges()
		if label == "":
			continue
		# IC3-N1: what the chip does rides as its hover — the hint INSIDE the link
		# (the `bb_button_chip` idiom), so the whole chip is still the target.
		links.append("[url=fill:%d]%s[/url]" % [i, Utils.bb_hint(Utils.bbcode_color(
			"[lb]" + _ui6_bb_escape(label) + "[rb]", Utils.COLOR_GOLD), READBACK_FILL_TIP)])
	return " ".join(links)


func _on_readback_meta_clicked(meta) -> void:
	"""A candidate FILLS the line with its whole line and puts the caret at
	its end — the player's own draft, repaired by his click (Ctrl+Z in the
	line undoes it); `cabinet:open` opens the Cabinet as F1 does. Nothing is
	sent: Enter stays the player's."""
	var m := str(meta)
	if m == "cabinet:open":
		if not _is_modal_dialog_open():
			_open_diplomacy_wizard()
		return
	if not m.begins_with("fill:") or command_input == null or not command_input.editable:
		return
	var i := int(m.substr(5))
	var cands = _readback_last.get("candidates", [])
	if not (cands is Array) or i < 0 or i >= (cands as Array).size() or not (cands[i] is Dictionary):
		return
	var line := str((cands[i] as Dictionary).get("line", "")).strip_edges()
	if line == "":
		return
	command_input.text = line
	command_input.caret_column = line.length()
	command_input.grab_focus()
	_resume_editing()
	_on_command_text_changed(command_input.text)


# ── UI6-X1: the persisted history offers only what the board shows ─────────

func _history_line_is_safe(line: String) -> bool:
	"""A remembered line may be OFFERED (the completer's first step) or WALKED
	(Up / Down) only when every word in it stands on today's board
	(`_history_known_words`; a number always does). The client keeps no roster
	of who is hidden, so the test is a whitelist: a fogged commander's name —
	or a typo — is on none of its lists and the line is withheld. Before the
	first board of a session nothing naming a marshal is offered (fail closed)."""
	var known := _history_known_words()
	for word in _history_words(line):
		var w := str(word)
		if w.is_valid_int():
			continue
		if not known.has(w):
			return false
	return true


func _history_safe_lines() -> Array:
	"""The remembered lines today's board can stand behind, oldest first."""
	var out: Array = []
	for past in command_history:
		if _history_line_is_safe(str(past)):
			out.append(past)
	return out


func _history_known_words() -> Dictionary:
	"""Every word today's board can stand behind: our marshals, the corps in
	sight (the backend's fog-filtered `enemies`), every province, the
	completer's own verbs and continuations, the client's verb words, the
	words after which the line waits for a name, and a few joining words.
	Built once a board (`_remember_game_state` drops it)."""
	if _history_known_built:
		return _history_known
	var known := {}
	for w in HISTORY_JOIN_WORDS:
		known[str(w)] = true
	for w in _NAME_SLOT_WORDS:
		known[str(w)] = true
	for row in _MARSHAL_VERBS:
		_history_add_words(known, str(row[0]))
	for row in _CONTINUATIONS:
		_history_add_words(known, str(row[1]))
	for row in _BARE_COMMANDS:
		_history_add_words(known, str(row[0]))
	for pair in UI5_VERB_WORDS:
		_history_add_words(known, str(pair[0]))
	var marshals = _last_game_state.get("marshals", {})
	if marshals is Dictionary:
		for key in marshals.keys():
			_history_add_words(known, str(key))
			_history_add_words(known, Utils.humanize_entity_name(str(key)))
	var enemies = _last_game_state.get("enemies", {})
	if enemies is Dictionary:
		for key in enemies.keys():
			_history_add_words(known, str(key))
			_history_add_words(known, Utils.humanize_entity_name(str(key)))
	for region in _region_names():
		_history_add_words(known, str(region))
	_history_known = known
	_history_known_built = true
	return known


static func _history_add_words(known: Dictionary, text: String) -> void:
	for w in _history_words(text):
		known[str(w)] = true


static func _history_words(text: String) -> PackedStringArray:
	"""A line's words, as the history's test reads them: lower case, split at
	anything that is not a letter or a digit (a comma, an apostrophe, a
	hyphen, a typographic mark)."""
	var clean := ""
	for ch in text.to_lower():
		var c: String = str(ch)
		var code: int = c.unicode_at(0)
		var letter: bool = (code >= 48 and code <= 57) or (code >= 97 and code <= 122) \
			or (code > 191 and not HISTORY_BREAKS.contains(c))
		clean += c if letter else " "
	return clean.split(" ", false)
