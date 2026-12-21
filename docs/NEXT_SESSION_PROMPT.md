# NEXT SESSION PROMPT — Row FUN, Session FUN-7: the typed line, part 3 (read the first block); then row TU, Session H

## ▶ Row FUN, Session FUN-7 — the typed line, part 3 (written December 20, 2026, after FUN-6)

> **▶ NEXT: FUN-7.** Open in Plan Mode. Plain words with the user. Window tests only when his game is closed.
> Commit and push only when he says.
>
> **Check before anything:** `git log --oneline -1` is FUN-6's commit (its subject begins "feat(ux,client,backend,tools): row FUN — Session FUN-6") and `git status --short` is empty. If the tree still holds FUN-6's files uncommitted, stop and ask the user for his word to commit them first.
>
> **Asked and passed over — do not ask again unless he brings it up:** his play of S16 and his picks from the fun list (`docs/audits/FUN_DOORS_2026_12_15.md`; build nothing from it without his pick).
>
> **The brief.** Six rows wait here, FUN6-8 – FUN6-13 (`docs/BUG_FIXES.md` §"Row FUN, Session FUN-6"), each with
> its done-when and a strict-xfail behaviour test in `TestTheRowsFiled` of
> `tests/test_fun6_the_typed_line_part_2.py` (34 cases). The day a test passes, its marker comes off. They are the
> lines FUN-6's closing measure could not answer (`SYSTEMS_REFERENCE.md` §253.7): a fresh blind set, its bar
> written first; of its 86 real questions the game answered 56 in full and shrugged at 24 — 28 in 100 against a
> bar of 15.
> - **A place** (FUN6-8): "whats happening in swabia", "what are the threats to paris"; and three read as an order
>   that forgot its marshal ("which marshal should act?") — "do you see any austrian troops near munich",
>   "berthier what is the situation in tyrol", "any enemy armies close to Paris".
> - **A marshal in other words** (FUN6-9): "how's massena doing in milan", "How is Soult? he seemed grumpy last
>   turn", "is Davout in any danger?", "can bernadotte be trusted", "is Murat being reckless again", "how is
>   morale".
> - **A court's intent and its ties** (FUN6-10): "will prussia attack me", "is Austria coming for me?", "does Spain
>   like me or not", "are russia and austria allied", "is a coalition forming against me"; and "who is Mack and
>   should i worry" weighs his men against ours near him.
> - **The turn and the realm in other words** (FUN6-11): "how am i doing overall", "what's my biggest problem this
>   turn", "how many action points are left", "which provinces do i hold in Italy", "what about the fleet, is it
>   any use", "are the british blockading me?".
> - **A rule asked** (FUN6-12): "how does supply work", "how do alliances work in this game", "how do i move a
>   corps" — a few sentences naming the button, never the manual's index or a whole section.
> - **Small talk** (FUN6-13): "tell me a joke", "are you a real person berthier", "do you ever get tired of me", a
>   rude line with a question in it, "lol i love napoleon" — one plain line in Berthier's voice.
>
> **Where the answers come from — read first:** `backend/ai/plain_answers.py` (FUN-6: `KINDS`, one reading and
> one answer per kind, keyless, the board left as it was), `backend/ai/question_desk.py` (`classify_question`,
> `classify_board_question`), `backend/ai/state_desk.py` (its plain-question seam), `backend/ai/first_contact.py`
> (`first_contact_route`), `backend/ai/clause_guards.py` (`is_question`), and `counsel.surface_pointer` — the one
> way an answer names a screen (never a bare key). Many of the six lose a line a desk already answers by one
> extra word ("overall", "left", "hold", "in milan", a second sentence): widen the reading before writing a new
> answer. Diplomacy has no fog; a corps does — what the player reads uses `in_sight` (R5), never
> `get_enemies_of_nation`.
>
> **The method FUN-6 used, to reuse:** say the line to the real game first and keep the reply
> (`timeout 120 .venv/Scripts/python.exe .claude/s16_notes/say_lines.py "<line>"` from the repo root); a question
> must be answered AND leave the board exactly as it was; one proof row per fix, every row KILLED, in FUN-7's own
> file `tools/_sweep_fun7_the_typed_line_part_3.json` (FUN-6's builder is the model: `build_sweep_fun6.py` in
> `C:\Users\User\AppData\Roaming\Claude\side-session-notes\local_b4d33de6-9959-4288-9cb8-866ab8739248\`); an
> INERT row is either a dead guard (say the line with it switched off — FUN-6 removed one) or a road no test
> takes (add the test); while a sweep runs nothing else imports the backend and no source or test is edited; a
> golden-corpus line per new wording (`tests/data/parser_golden_corpus.json`, through
> `backend.ai.parser_eval.evaluate_entry`); after any keyword change `python -m tools.gen_routed_order_words`,
> then `--check`; every reply in everyday words (golden rule 11); a sibling sweep for each fix (rule 10). At the
> end, check that S16's and FUN-6's proof files still find every line they point at — a row whose line the
> session rewrote is re-pointed (FUN-6 re-pointed S16's "thanks" row).
>
> **The closing measure:** a NEW blind set of 100 lines, by two helpers who have seen none of S16's or FUN-6's
> lines, said to the real game and marked by two judges who see only a line and its reply. Write the bar first
> (FUN-6's: answered in full at least 65 in 100, shrugged at most 15, wrong at most 5, no line moves the board —
> its shrug bar was missed). A bar missed is reported as missed, and each line the game should answer is filed
> as a row homed in the plan.
>
> **Traps (FUN-6):** `parse_preview.py`, `main.gd`, `save_manager.py`, `STATUS.md`, `BUG_FIXES.md`,
> `SYSTEMS_REFERENCE.md` and `PRE_DEPLOY_PLAN.md` are CRLF on disk — patch them by bytes; a regex anchor in a
> Python literal is a raw string (`"\b"` is a backspace); a question that asks back
> (`state == "awaiting_clarification"`) puts a dialogue on the board — a "the board is unmoved" snapshot leaves
> it out; a change to `battle_acts.gd` or `utils.gd` moves the battle walk's record (`tests/test_ba2_the_review.py`)
> — re-shoot it with `tools/ba1_acts_walk.py`, game closed; two pins of the mutation instrument fail under the
> shell's `PYTHONDONTWRITEBYTECODE` and pass with it cleared, as the hook runs them.
>
> **Then** row TU (the tutorial brought up to date — its brief is kept below, "(kept) NEXT SESSION PROMPT — Row
> TU"), then Session H, the deploy.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-6: the typed line, part 2 — ✅ BUILT December 19–20, 2026, CODE6-3 closed at its head (`SYSTEMS_REFERENCE.md` §253; the brief as it was written December 16 and 18, kept)

> **▶ NEXT: FUN-6.** Open in Plan Mode. Plain words with the user. Window tests only when his game is closed.
> Commit and push only when he says.
>
> **Check before anything:** `git log --oneline -1` is CODE-6's commit (its subject begins "refactor(client,tests,tools): CODE-6") and `git status --short` is empty. If the tree still holds CODE-6's files uncommitted, stop and ask the user for his word to commit them first.
>
> **Asked and passed over — do not ask again unless he brings it up:** his play of S16 (its question is in S16's STATUS entry; anything he reports is filed from S16-41 on and fixed at this session's head) and his picks from the fun list (`docs/audits/FUN_DOORS_2026_12_15.md`; build nothing from it without his pick).
>
> **At this session's head: CODE6-3** (`BUG_FIXES.md` §"CODE-6"): name the order chip's fill (`"233043"`) in `utils.gd` and read the name in the five places that write it raw; then `tests/test_ui6_interaction.py`'s `CHIP_FILLS_OUTSIDE_THE_OLD_BLOCK` empties and the strict xfail `tests/test_code6_the_main_gd_chain.py::TestTheRowsFiled::test_codesix_3_main_gd_names_every_colour` passes — drop its mark.
>
> **The client's main script is a chain now** (CODE-6, `SYSTEMS_REFERENCE.md` §252): `main.gd` extends eight `main_*.gd` layers. A new client function goes in the layer its header names, never back into `main.gd` (the ratchet caps it at 6,852 lines); a layer calls only down; every constant and variable goes in `main_state.gd`. A test reads it through `tests/_main_gd.py` (`read_gd`, `gd_files`); `tests/test_code6_the_main_gd_chain.py` fails on any other read.
>
> **The brief.** Eighteen rows wait here, S16-1 – S16-18 (`docs/BUG_FIXES.md` §"Row FUN, Session S16"), each with
> its done-when and a strict-xfail behaviour test in `TestTheRowsFiled` of
> `tests/test_s16_the_typed_line_answers.py` (S16-1 – S16-16) and
> `tests/test_s16_every_ship_action_has_a_button.py` (S16-17, S16-18). The day a test passes, its marker comes off.
> - **Questions the game still shrugs at:** "why did I lose Swabia" (S16-1), "what is going on in Italy" (S16-2),
>   "which marshal should I use" (S16-3), a cheeky line answered in character (S16-4), a strait named as a place
>   to march to (S16-5), "how do I recruit" answered with a wall of text (S16-6 — the fun list's item a2), an
>   ally's corps reported as "no word of" (S16-7), "is Ney safe" / "where are my allies" / "what should my goal
>   be" (S16-9), "what is fog of war" (S16-10), "what does Bold mean" (S16-11), "how are my supplies" (S16-12),
>   "who is the weakest enemy general" (S16-13), "is Austria stronger than me" (S16-14), "is Rhineland
>   fortified" (S16-15), "who threatens me" (S16-16).
> - **The one P2 — S16-8:** a bare "retreat", naming nobody, pulls every corps back with no question asked.
> - **From the ship check:** a line that names the fleet and no station ("fleet, put to sea", "set the fleet
>   posture") is answered as a marshal's (S16-17); the line under the command box reads a build, a keel, a levy
>   or a commission as "Build · Corsica · 1 admin action" — it names neither the work, its gold nor the game's
>   refusal (S16-18).
>
> **The method S16 used, to reuse:** say the line to the real game first and keep the reply
> (`timeout 120 .venv/Scripts/python.exe .claude/s16_notes/say_lines.py "<line>"` from the repo root — the script
> is outside git, in the project folder; a test's own `post` helper does the same); a question must be answered AND leave the board exactly as it
> was; an order must do what it says and nothing else; one proof row per fix
> (`tools/_sweep_s16_the_typed_line.json`, built by `.claude/s16_notes/build_sweep_2.py`, every row KILLED); a
> golden-corpus line per new wording (`tests/data/parser_golden_corpus.json`, checked through
> `backend.ai.parser_eval.evaluate_entry` before it is written); after any keyword change
> `python -m tools.gen_routed_order_words`, then `--check`; every reply in everyday words (golden rule 11); the
> reader keyless and deciding no outcome (rule 6). The census that the reading and the road agree
> (`tests/test_parse_preview_vs_command.py`; `TestTheReadBackOfAFleetOrder`) is the model for S16-18.
>
> **A measure worth repeating at its end:** a fresh blind set (two writers who see only a description of the
> game, a hundred questions), read by the game's own reader: S16's set stood at 33 shrugs of 85 real questions
> before its wiring and 11 after. Write the bar first.

---

## (kept) NEXT SESSION PROMPT — the `main.gd` split (CODE-6) — ✅ BUILT December 18, 2026 (`SYSTEMS_REFERENCE.md` §252; the brief as it was decided, kept)

> **▶ NEXT: the `main.gd` split.** It was S16's first brief. The user ranked the fun above it (December 15), so
> S16 became the typed line and the ship buttons (`SYSTEMS_REFERENCE.md` §251) and the split moved here. Its row
> is `docs/PRE_DEPLOY_PLAN.md` §2's S16; its contract is `docs/CODE_HEALTH_PLAN.md` §CODE-6. Nothing the player
> sees changes. Open in Plan Mode. Plain words with the user. Window tests only when his game is closed. Commit
> and push only when he says.
>
> **Check before anything:** `git log --oneline -1` is S16's commit (its subject begins "feat(ux,client,backend,tools): row FUN — Session S16") and `git status --short` is empty. If the log still reads ae027992 and the tree is dirty, S16 was not committed: stop and ask the user for his word to commit it first — the split never starts on a dirty tree.
>
> **His play of S16 is owed** — one question, with the steps: "Type three questions in your own words (for
> example 'how am I doing', 'who is Ney', 'how do I move my navy'), then click your fleet's piece and read the
> Admiralty's buttons. Did the game answer you, and is there a button for everything you want your ships to do?"
> Anything his play reports is filed from S16-41 on and fixed at this session's head, before the split.
>
> **His picks from the fun list** (`docs/audits/FUN_DOORS_2026_12_15.md`): none had come when S16 was handed over — he was asked on December 16 (a2: short answers to "how do I…"; b: the battle card's figure in plain words; b2: three clearer refusals; d: a change to the rules, his call). Ask once at the session's start; build nothing from the list without his pick.
>
> **What S16 measured for the split** (planner scripts, outside git, in the project folder:
> `.claude/s16_notes/split_main.py`, `main_graph.py`, `main_sections.py`):
> - `main.gd` is 18,729 lines and 764 functions (the plan was sized at 8,655 lines; the counts below were taken five lines earlier).
> - A shape that works: a chain of scripts, each `extends` the one below (as `scenes/map.gd` does), `main.gd` on
>   top and still the scene's script; every function moved whole, byte for byte; all variables in the bottom
>   file; the engine's own callbacks stay in `main.gd`.
> - 213 functions (6,749 lines) all call each other and must stay together; 518 functions (10,087 lines) can
>   move down. `main.gd` can fall to about 6,800 lines.
> - The big cost: 197 test files and 21 tools read `main.gd`'s text. They need ONE shared reader that returns
>   the whole chain, or a "must not contain" check passes while testing nothing.
> - Try it first on a copy of the tree outside the repo.
>
> **Done when** the parse harness (`tools/godot_parse_check.gd`, run from the repo root), the driven harnesses
> (`tools/ep_f3_client_layout_harness.gd`, `tools/mode_c_driven_session.py`) and the boot smoke read 0
> `SCRIPT ERROR`; `tests/test_code_health_ratchet.py` gains a `main.gd` line cap; every test and tool that reads
> `main.gd`'s source reads the whole chain through the one shared reader, each re-pointed consciously with a
> dated note; the client's own pins and walks read the same frames before and after; the whole suite is green.
> `main.gd` is CRLF on disk: the Edit tool or byte-level Python only. After the last `.gd` edit and the last
> proof sweep, run the parse harness again and commit `tools/godot_parse_report.json` with the change (it rides
> in every session's commit).
>
> **Traps (keep them):**
> - THE SUITE BOOTS WITHOUT THE GUN CORPS (`INK_IRON_GUN_CORPS=0`, `INK_IRON_FIELD=0`, the historical seed —
>   `tests/conftest.py`): the real game's opening differs. A test stages its board; a probe of the real game sets
>   the real switches.
> - `-m "not engine"` FILTERS NOTHING: a list of test files made by a grep can hold a window-opening module. Read
>   `ENGINE_LANES` in `tests/conftest.py` first; exclude by file.
> - A BASH HEREDOC EATS BACKSLASHES (`\b` became a backspace and a pattern silently matched nothing): write any
>   script with a backslash in it with the Write tool.
> - A SCRATCH SCRIPT THAT OPENS THE GAME'S TestClient MAY NEVER EXIT: run it under `timeout`.
> - WHILE A PROOF SWEEP RUNS, NOTHING ELSE IMPORTS THE BACKEND, and no source or test is edited: the sweep rewrites
>   a source file in place for one row. Its log is written when it ends, not as it goes.
> - THE HELP IS SPLICED AT ANCHORS (`meta_executor.py`), and `_execute_help` and `classify_state_question` stand at
>   exactly their 500-line cap: add nothing inside them.
> - THE REWRITES RUN BEFORE THE READER, law words first (`dd0_rewrites.apply_all`): try a new wording against the
>   rules that run before it.
> - A PROOF SWEEP MOVES A `.gd` FILE'S TIME (it rewrites and restores the file): two tests then read the parse
>   report as stale (`test_godot_parse_harness.py`, `test_map_owner_fill.py`). Run the parse harness again, last.
> - MEASURE A PANEL AT MORE THAN ONE SCREEN: the map's Key fitted the first player's view and ran 690 px off a
>   laptop's (S16-38). `.claude/s16_notes/key_at.py <WIDTHxHEIGHT> <scale> <run>` opens it in a test game.
> - A WORD CENSUS READS COMMENTS TOO; PYTHON ROUNDS HALF TO EVEN; PROVE EACH FIX RED, then restore byte for byte.
>
> **Then FUN-6** (its brief is the next block), then row TU (the tutorial brought up to date — its brief is kept
> below, "(kept) NEXT SESSION PROMPT — Row TU"), then Session H, the deploy. The deploy waits until the user calls
> a FUN build fun.

---

## (kept) NEXT SESSION PROMPT — S16 — ✅ BUILT December 14–16, 2026: FUN5-81, FUN5-39 and FUN5-80 closed at its head; then, at the user's word that fun comes first, the typed line and the ship buttons — the `main.gd` split moved to the session after (the brief as it was written December 13, 2026, kept; the session's true brief was the user's prompt of December 15, "S16, continued")

> **▶ NEXT: S16 — the `main.gd` split (CODE-6), with FUN5-81, FUN5-39 and FUN5-80 at its head.** Its row is `docs/PRE_DEPLOY_PLAN.md`
> §2's S16 (moved before the deploy, right after row FUN, in FUN-1's plan the user approved, November 25, 2026); its
> contract is `docs/CODE_HEALTH_PLAN.md` §CODE-6: `main.gd` split by the surfaces into `command_road.gd` (input,
> completer, send), `result_renderer.gd` (the `_display_*` family), `control_return.gd` (the one stash-and-raise
> chain) and `screen_router.gd` (the top bar and the hotkeys). Done when the parse harness
> (`tools/godot_parse_check.gd`), the driven harnesses (`tools/ep_f3_client_layout_harness.gd`,
> `tools/mode_c_driven_session.py`) and the boot smoke read 0 `SCRIPT ERROR`, and `tests/test_code_health_ratchet.py`
> gains a `main.gd` line cap. Nothing the player sees changes: the client's own pins and walks read the same frames
> before and after. Open in Plan Mode (the user's standing preference).
>
> **Before it:** FUN-5 is committed as 79acf65a and pushed (December 14, 2026, at his word "Yes, commit and push").
> His play of FUN-5 is owed — one question, with the steps: "Click the map-view button under the map until
> it says Sea (or press Alt+M); hover a strait's mark and a sea's name; then march a corps across a strait. Can you
> see where your army can cross the sea, and why a crossing is closed?" Anything his play reports is filed from
> FUN5-81 on and fixed at S16's head, before FUN5-39 and FUN5-80. His play so far (December 14): he found the Sea
> view ("i saw it"), asked how to open the Admiralty (Ledger, its ADMIRALTY tab, key 7), then asked "how do you
> move navy to strait" — FUN5-81.
>
> **At S16's head, first — FUN5-81 (his play, December 14):** asked "how do you move navy to strait", the screen
> has no answer. No ship is moved in this game: a fleet sails every sea where its court holds a dockyard (or keeps
> a station), at its full strength in each, and a keel laid down at any yard joins that one fleet. The Strait of
> Messina's hover reads "To open it, build warships at Provence (400 gold a ship); or win an ally whose fleet sails
> the Mediterranean", while the Admiralty's keel button reads "Lay down ships (400g at Bordelais)" for the same act,
> and the plainest way through is missing: only the fleets of courts at war with us close a strait
> (`seas.commander_of`), so peace with Britain opens the Dardanelles, Bonifacio, Gibraltar and Messina (the Belt
> and the Sound stay closed by the Russian fleet). Done when a closed strait's ways (`seas.strait_ways_through`)
> say how a fleet comes to a sea, name the same yard as the keel button (`naval.build_admiralty_report`'s
> `yards[0]`) or neither names one, and name peace with the holding court while it is at war with us — and say
> honestly how far building is (100 to our 47; France blockaded: one keel a turn, crews worn toward readiness 50).
> The behaviour test is `tests/test_fun5_the_sea_made_plain.py::test_a_closed_straits_ways_say_how_a_fleet_comes_to_its_sea`,
> strict-xfail today. Sweep the class (golden rule 10): the sea plates' lines (`seas.sea_rows`), the closed
> voyage's remedy (`naval._shut_remedy`), the refused march's card and the Map key.
>
> **At S16's head — FUN5-39 (`BUG_FIXES.md` §"Row FUN, Session FUN-5"):** 25 sentences a player reads still count
> ships as "sail" ("45 sail", "{n} sail", "sail-effective", "under enemy sail") — the period's word outside a named
> man's quoted line (golden rule 11); M3b's readers met it on the fleet's hover. Done when each says "ships" (or
> "ships of the line", as FUN5-38 put it): `naval.py` (8), `dispatch.py` (3), `state_desk.py` (2), `affairs.py` (2),
> `ledger.py` (2), `moments.py` (2), `campaign_log.py`, `naval_executor.py`, `naval_diorama.py`, `top_bar.gd` and
> `battle_diorama.gd` (2). Row BA's walks of record fingerprint `battle_diorama.gd`'s frames: read
> `tools/ba1_acts_walk.py` and `tools/_funb2_fingerprint.py` before touching it. The parser's words ("sail", "set
> sail") are what a player may type and stay. The behaviour test is
> `tests/test_fun5_the_sea_made_plain.py::test_no_naval_sentence_counts_ships_as_sail`, strict-xfail today — the day
> it passes, its marker comes off. Sweep the class (golden rule 10): the Codex, the Map key, the help.
>
> **At S16's head — FUN5-80 (filed December 14, after FUN-5's commit):** in a new 1805 campaign every landing's
> hover ends "Marmont at Lorraine — inland; nearest shore 3 provinces (Oldenburg) — march one there", and
> Oldenburg is Hanover's, at peace with France: the march it asks for is refused. `naval.nearest_embark_shore`
> (S14G-17) walks every land road; done when it walks only the provinces the nation may enter
> (`can_enter_territory`) and names a shore it may embark from, or says none is within reach. The behaviour test is
> `tests/test_fun5_the_sea_made_plain.py::test_the_nearest_shore_is_one_we_may_reach`, strict-xfail today. Sweep the
> class (golden rule 10): every remedy that sends a corps to a named place.
>
> **Read before the split:** the ~330 references across `main.gd` and the 14–20 test files that pin its text
> (FUN-1's measure). Every test that reads `main.gd`'s source by a function's name follows its function to its new
> file, re-pointed consciously with a dated note — FUN-5's own among them (`_gd_func` in
> `tests/test_fun5_the_sea_map.py`; `_on_output_wheel`, `_output_follow_px`, `_output_head` and `_boot_view_shown`
> in `tests/test_fun5_the_log_never_starts_mid_sentence.py`). `main.gd` is CRLF on disk: the Edit tool or
> byte-level Python only. The window tests (`tests/conftest.py` `ENGINE_LANES` / `ENGINE_GROUP_MODULES`) run with
> his game closed, never beside the suite or a press.
>
> **Traps FUN-5 learned (keep them):**
> - THE HELP IS SPLICED AT ANCHORS (`meta_executor.py`: `_MISSIONS_HELP_ANCHOR`, `_PORTS_HELP_ANCHOR`,
>   `_DIVERSION_HELP_ANCHOR`): a paragraph put between an anchor's line and the blank line after it drops a whole
>   section of the help — put new help above the anchored paragraph.
> - A WORD CENSUS READS COMMENTS TOO: FUN5-60's census caught a `.gd` comment quoting the old word; reword the
>   comment, never narrow the census.
> - A STAGE HAS A SIZE CAP: `_attack_resolve_combat` in `combat_executor.py` is capped at 500 lines
>   (`tests/test_funb2_the_hand_on_the_field.py`); fold a change into the lines it touches instead of adding lines.
> - PYTHON ROUNDS HALF TO EVEN (6.5 → "6"): a test of shown figures needs the half-unit tolerance.
> - THE GODOT PARSE CHECK RUNS FROM THE REPO ROOT (`--path godot-client/project-sovereign --script
>   ../../tools/godot_parse_check.gd`): from inside the project it cannot write its report.
> - A MEASURE CAN MISS BY ITS OWN FAULT (M4's frames skipped the one notch where the line stands whole): say so,
>   fix the measure, read again, and report both readings.
> - PROVE EACH FIX RED: put the old code back, see its test fail, restore byte for byte.
> - The heredoc into `python -` eats backslashes: write scripts with the Write tool.
>
> **Then** row TU (the tutorial brought up to date — its brief is kept below, "(kept) NEXT SESSION PROMPT — Row TU"),
> then Session H, the deploy. The deploy waits until the user calls a FUN build fun.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-5: the sea made plain — ✅ BUILT December 12–13, 2026, FUN4-59 and FUN4-60 closed at its head (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-5 — the sea made plain.** Its brief is the November 25 review's FUN-5 row
> (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §5, and §1's "The real fix, FUN-5"): straits like EU4's — a short strait
> (the Bosphorus, the Dardanelles, Messina, the Sound) is a land link with a strait icon, closed only while an enemy
> fleet commands that sea, crossed like a river; long sea routes stay landings; the Bosphorus moves to Constantinople
> ↔ Anatolia; one sea map mode — who commands each sea, which crossings are open, and why; a blockade covers only the
> straits of its own seas (FUN1-11, moved here from FUN-1). Done when a corps crosses the Bosphorus at war with no
> enemy fleet in that sea, Britain's blockade no longer shuts it once France holds Rumelia, and every closed crossing
> says why on hover; the behaviour test is `tests/test_fun5_the_sea_made_plain.py` (FUN1-11's strict pin
> `TestFUN5TheSeaMadePlain::test_a_blockade_does_not_shut_a_strait_in_another_sea` turns red the day it is fixed —
> promote it then). Open in Plan Mode (the user's standing preference).
>
> **Before it:** his play of FUN-4 is in (December 8): "Does the turn read fast?" — "YEP SOME ITEMS HAVE ! INFRONT
> OF THEM THOUGH". A yes; the marks became words in FUN-4 itself before its commit (FUN4-65: "Urgent:" on a matter
> that bites, "Warning:" on the card's warnings, "in danger" on the map's danger plate, no bare mark before a
> name). FUN-4's commit and push wait for his word (check `git log` for "FUN-4"); its window tests ran with
> his game closed (December 8 evening: 16,424 passed; two older pins of the old marks re-seated, rerun green).
>
> **At FUN-5's head — FUN4-59 (`BUG_FIXES.md` §"Row FUN, Session FUN-4"):** the command window's log shows its tail,
> so the paragraph its top edge cuts begins mid-sentence. M2's third blind reading (December 8) failed on it: a
> reader made "a marshal's refusal" of "as a refusal: loyalty −10 (82 → 72); bond 0 → -20 (-1 a turn). Nothing is
> charged." — its subject, "Switzerland's petition for relief went unanswered and lapses", had scrolled off the
> top. Done when no visible line of the log begins mid-sentence, at the user's setup (5120 × 1377, 1.8, text
> 115 %) and at 1600 × 900; the behaviour test is `tests/test_fun5_the_log_never_starts_mid_sentence.py` — a
> headless probe (long lines appended at both widths; the first visible character is a paragraph's start), red on
> today's log and green after. Its siblings ride with it: the campaign log's petition entry ("…refused: loyalty 82
> → 72, bond 0 → -20", `campaign_log.py`) and the two flag replies ("The flag is shown in Bavaria: loyalty …",
> `diplomatic_executor.py`, `vassal.py`).
>
> **And FUN4-60 (the same window, found pressing the real game):** the log prints a battle's modifier lines with
> the tags the server builds them with — "[Combat] Ney leads the charge! (Bold: +15% attack)", "[Combat] Ney's
> combined arms coordination! (+10% attack)", "[Shield] Mack holds the position exactly as ordered! (Immovable:
> +15% defense)"; no client code draws a tag as a picture. Done when no line the log prints carries a bracketed
> machine tag (`[Combat]`, `[Shield]`, `[Cavalry]`) and each says in everyday words what helped or hurt and by how
> much (golden rule 11), at both setups; the behaviour test is `tests/test_fun5_the_log_speaks_plainly.py` (a census
> of every line the combat roads put in a battle's message — `combat.py`'s prefix pairs, the charge, the pursuit
> and the reserve's chase in `combat.py` and `combat_executor.py`, the auto-charge in `world_state.py`); the pins
> that read the tags today (`tests/test_bugfix_session6.py`, `tests/test_fa_slice8_the_instrument_2026_09_02.py`)
> re-seated consciously.
>
> **Read before touching the sea:** CLAUDE.md's map facts — the registry `europe.json` is the single source;
> `adjacent` = walkability including the 18 sea links, `sea_links` = the drawn dashed routes only; NEVER re-run
> `build_region_key_from_psd.py --adjacency-only` (it clobbers the hand-authored sea-link folds and the DEF-7
> cuts); restart the server after a registry edit (lru_cached). `docs/NAVAL_SPEC.md` §14 (the landing record) and
> §18 (yards, coasts, port anchors); `naval.py` (`_fleet_covers_link`, the crossing gate at BOTH movement seams —
> `movement_executor.py`, `combat_executor.py`, `enemy_ai.py`); run `tools/gen_port_anchors.py --audit` and
> `--check` after any map-art, `is_coastal` or dockyard change. The enemy uses the same crossing rule (golden rule 5).
>
> **Traps FUN-4 learned (keep them):**
> - PRESS THE REAL GAME AT BOTH SETUPS BEFORE THE MEASURE: the press found eight defects the tests had not
>   (FUN4-51 – FUN4-58) — an empty line, a mark saying its line twice, the map drawn over the panels, a toast over the
>   desk card, the strip under the notices. `tools/dd_b_play.py` (`start --road diplomacy`, `act`, `crop`, `stop`);
>   never beside a window test or the suite.
> - A BLIND READER READS EVERYTHING IN THE FRAME, the log behind the box included (FUN4-59); a chip's face must say
>   what it counts (FUN4-34); "this turn" is read the morning after (FUN4-49). Write the key from the game's own
>   payload before any frame is shown.
> - A REAL-WINDOW WALK UNDER THE GATE'S LOAD CAN LOSE A READ (FUNB6-37): the client now reads a lost read once more by
>   itself; a walk can lose one on purpose (`act --out R "fail_next /path 1"`).
> - A TEST THAT FAILS NOW AND THEN: replay it many times in one process before blaming the workers. FUN4-43's flake
>   was Talleyrand's own dice on the suite's `historical` seed (`campaign_variance.temper_rng` is None there and the
>   module's `random` decides, as designed) — cool him in the fixture (`talleyrand_defiance_cooldown = 99`).
> - THE FORTY-TURN SERIES IS PINNED UNDER THE SUITE'S SWITCH PINS (`tools/_fun4_series_arms.py`, FUN4-30); unpinned
>   it has moved, unmeasured, since FUN-B2.
> - `main.gd` is CRLF on disk and LF in git: edit it with the Edit tool, never a script that asserts its endings.
> - A STORE ON THE WORLD IS WRITTEN THROUGH THE CLEANER ITS SAVE IS READ BACK THROUGH (FUN4-63: a mark held twelve
>   lines in play and six after a load); A READ AT THE BOOT LEAVES THE PER-TURN CACHES COLD (FUN4-64: `wake.arm`
>   filled the province cache and three economy pins priced stale provinces). The whole suite found both — run it
>   before the records are called done.
> - A SWEEP FOR A CLASS READS EVERY WAY IT REACHES THE SCREEN (FUN4-65: the first patterns for a bare "!" missed the
>   log's `icon = "»"`, a lone mark set in code and joined to the name later; an old pin named it). And READ EVERY
>   EDITED LINE BACK: a Bash heredoc ate a backslash and wrote a literal "\n" into a `.gd` line — write scripts
>   with the Write tool.
> Law 3 (one throw fixes a day's losses) is not FUN-5's unless he asks. Commit and push only at the user's word; his
> game must be CLOSED before the commit (the commit's gate runs the whole suite, which opens game windows of its own).
>
> **The hand-over for his play of FUN-4:** start the game for him (the server in its own console window, the client
> with `--path`; never click in his game), then: "A new campaign. Give an order or two, then press **End Turn** (if
> it warns that your corps stand in peril, press it again; if a battle's card opens, fight it or leave it to the
> marshal). When the turn has turned, the box opens on five lines — what changed for you; **+n more** opens the
> rest. Close it: the marks on the map say where things happened — hover one for its line, click it to open it. The
> strip near the top says what is coming and when; **Envoys (n)** in the top bar holds the letters that cost nothing
> to leave. Play three turns. One question: **does the turn read fast?**"

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-4: the turn diet — ✅ BUILT December 8, 2026, FUNB6-26 and FUNB6-37 closed at its head (the block as it was written December 7, kept)

> **▶ NEXT: row FUN, Session FUN-4 — the turn diet.** Its brief is kept below as it was decided ("(kept) NEXT
> SESSION PROMPT — Row FUN, Session FUN-4: the turn diet", with §5.1 of the November 28 review, the strip of what
> is coming) — read it; this block says only what changed since it was written. Open in Plan Mode (the user's
> standing preference).
>
> **Before it:** his plays, one question each (FUN-B6 is committed as 76ab6b2b and pushed; the hand-overs are the
> last paragraphs of this block): FUN-B6, **"Order 'Ney, attack Smola' on the first turn: did the card tell you plainly
> who you would really be fighting?"**; FUN-B5, **"Did your cannons matter in the big battle — from where they
> stood?"**; and FUN-B4, still owed: **"When the enemy fell on you, was the battle yours to fight?"** A "no" becomes a
> row fixed before FUN-4. FUN-B5's proposal (`docs/GAMEPLAY_REVIEW_2026_11_28.md` §12: R1 the decisive blow, R2 the
> general is the man, R3 earn Ulm) was built and measured in FUN-B6: all three missed their marks and were taken out
> (§13). What would change the answer to his December 6 question is law 3 — one throw fixes the day's losses. A
> change to it is NOT planned: if he asks for it, his word homes it as a session of its own with its own plan,
> before or after FUN-4 — his call.
>
> **At FUN-4's head — FUNB6-26 (`BUG_FIXES.md`, the first of the two open rows FUN-B6 left):** with two of the player's gun
> corps firing in from one edge, that edge's road mark finds no row on the battle window — the two batteries and
> their names fill the rows behind his line, and the ground's words and the colours fill the room before it (the
> full window, the third face: "Lannes, Murat's horse and the Guard come up here" not drawn; with text at 130 %, the
> first face's back mark and the third face's near mark). The card's rows still say where and when every corps
> comes up. Done when, on the two-gun day at 1600 × 900 (the full window and text at 130 %), every corps on the road
> is named by a mark at the field's edge; the strict xfail `tests/test_funb6_the_card_on_screen.py::TestFunB6sCardOnScreen::test_every_corps_on_the_road_is_marked_beside_two_gun_corps` turns red the day it is fixed — promote it then.
> Tried and not enough: the mark before our line, the second battery stacked beside the first (breaks FUN-B5's edge
> claim, and Ney's name still blocks), a mark on two lines, the two batteries' markers merged. The walk:
> `tools/funb6_card_walk.py` (FUN-B2's probe) — never beside another window test, the suite or a measure.
>
> **And FUNB6-37 (the second, found by FUN-B6's commit gate):** in the real-game walk of an army's task
> (`tests/test_dd_b_the_client_hands.py`, row IC Session 3b), after "Stand down Ney (free) and list again" the
> list came back with the actions in hand at 4 and nobody ticked, so Give stayed shut. The server ticks all three
> rows at 4 (`directive._quote_locked`); no press in the walk unticks them; the step passed with its file run alone
> on the same tree. Find the cause first: the step's assertion now prints the card it read — rows with no ticks
> point at the list's builder or the card; no rows and a note point at the list's request failing
> (`main.gd::_on_directive_quote` draws that card with the actions in hand). Ruled out: the stand-down and the
> list's read share the state lock (`_LOCKED_READS`), and the client asks for the list inside the stand-down's
> reply, so the harness cannot read the screen between them. Fix it with a test; done is the step passing in the
> commit's gate.
>
> **What changed for FUN-4 since its brief:** the battle now stands on a field (FUN-B1 … FUN-B4), and an End Turn
> of a played campaign may now stop at a battle's card before the turn goes on (FUN-B4, `SYSTEMS_REFERENCE.md`
> §246). The card of a turn's battle is the battle window, not a popup: say in the plan how the measure's "at most
> one popup" counts it (the driver leaves every card to its marshal unless told otherwise — `tools/playtest_driver.py`
> `settle_turn_cards`, its `battle_hand` dial). The morning report after such a turn is the turn's own reply, built
> by `main._the_turn_goes_on` exactly as /command builds an End Turn's: a change to how the report is built must
> reach both roads (`tests/test_funb4_the_hand_on_the_defence.py::TestTheTurnWaits` reads the second).
>
> FUN-B5 (December 5–6) put a gun corps on the 1805 map for each great power — five more corps in
> `world.marshals`, led from each court's bench — and the courts now march their guns to their armies
> (`EnemyAI._guns_march_to_their_army`): the enemy's list carries those marches, so count them in the measure's
> turn lines. Every pitched battle's window now draws the guns (`SYSTEMS_REFERENCE.md` §247).
>
> FUN-B6 (December 6–7) changed no road of the turn: what stays is a battle's inner share and words, and SCREEN
> (only a corps of the line covers a beaten man's retreat) changes who stands in a beaten man's place — the swap,
> the quotes, the courts' odds. France reads 28 / 28 / 28 and the fourteen kept campaigns are FUN-B5's battle for
> battle (430). Its switches are in `tests/_funb6_seams.py`; SCREEN is held down suite-wide
> (`INK_IRON_RETREAT_COVER=0` in `tests/conftest.py`) and up in the game.
>
> **Where things stand — Row FUN, Session FUN-B6 ✅ BUILT AND MEASURED December 6–7, 2026** (`SYSTEMS_REFERENCE.md`
> §248; `BUG_FIXES.md` §"Row FUN, Session FUN-B6", FUNB6-1 … FUNB6-37, two open — FUNB6-26 and FUNB6-37, at this session's head;
> `GAMEPLAY_REVIEW_2026_11_28.md` §13): FUN-B5's proposal built by the plan he approved, each rule behind its own
> switch and measured against marks written first — R1 the decisive blow (0 of 20 at Austerlitz, the mark 12; made
> stronger it broke France as surely, the answer guard 38 of 154), R2 the general is the man (poor over able ×0.998,
> the mark ×1.10), R3 earn Ulm (the straight attack still took Mack 4 of 7 with a road home, 6 of 7 with Austria in
> Munich) — all three taken out, code and switch, by the plan's own rule (`FUNB6_TAKEN_OUT`). Four small rules stay,
> each behind its own switch: SHARE (a further gun corps at one edge a quarter of the one before; met for both
> sides), SCREEN (only a corps of the line covers a retreat), RIDERS (the chase names the horse that rides) and
> GAVEWAY (a day whose loser the morale rule drove off says "Mack's army gives way."); with them the card's, the
> read-back's and the Trust screen's words on who really stands and why (6 of 6 each, three fresh readers). The
> guards on what ships: France 28 / 28 / 28, Bavaria at turn 10 as before, FUN-B1's two rules (×0.875; 430 of 430);
> every switch down = FUN-B5 board for board (the fingerprint 150 of 150 and four kept sets; the road 40 of 40 × 3).
> The answer to his question as it ships: no Austerlitz, the hand a way to lose, generals alike, Ulm handed over —
> law 3. Pressed in the real game at his setup. The whole suite (`-n 10 --dist loadgroup`, December 7, 41 min
> 46 s): 44,886 passed, none failed. Committed as 76ab6b2b and pushed December 7, 2026, at his word ("commit pusb
> then give next prompt"; the commit's first gate refused it — 44,883 passed, 3 failed: FUNB6-36 fixed, FUNB6-37
> filed at this session's head; the second: 44,888 passed in 42 min 08 s).
>
> **Written after that push and NOT yet committed — these lines ride in FUN-4's commit** (`git status` shows three
> record files changed and nothing else): the "committed" lines in this block, `docs/STATUS.md` (row FUN and the
> FUN-B6 entry) and `docs/PRE_DEPLOY_PLAN.md` row FUN.
>
> **What FUN-B6 learned, for this session:**
> - A RULE CANNOT MOVE WHAT THE ONE THROW HAS ALREADY FIXED: R1, R2 and R3 each missed for law 3 — the throw sets
>   a day's losses, the field only where and when. Before building on a battle, ask what the throw has decided.
> - A PLAN THAT SAYS HOW A MISS ENDS SAVES THE ARGUMENT: "taken out, code and switch, and said" was written before
>   the data, and all three went in one sitting; their names are listed (`FUNB6_TAKEN_OUT`) and the tests pin that
>   none is left behind.
> - THE SIBLING SWEEP AND THE PRESS FIND WHAT A MEASURE CANNOT: SCREEN (Smola's guns stepping forward for Mack) and
>   RIDERS ("Davout's horse" of Murat's cavalry) came from sweeping the siblings of rules being built; GAVEWAY ("Both
>   armies remain in the field." above a capture) from pressing the real game. A line that says what did not happen
>   is a defect.
> - ONE REGISTRY OF SWITCHES, READ BY EVERY HOLDER: FUN-B1's – FUN-B5's tests, the walks, the fingerprint and the road
>   read `tests/_funb6_seams.py`, so the fourth switch joined all of them in one line; a switch on another module
>   (GAVEWAY on `combat`) also needs its own hold in the measure's arm hook (`tools/_funb6_arm/sitecustomize.py`).
> - A BATTLE WITH TWO CORPS ON ONE SIDE TAKES THE COORDINATED ROAD: `combat_executor` rebuilds the resolver's
>   description there, in display names; a change to a battle's words must reach both roads (GAVEWAY's `shown`).
> - A CHILD PROCESS'S ENVIRONMENT IS READ BEFORE IT IS CLEARED: the measure's arms started with no PATH or
>   SYSTEMROOT and died on `import _overlapped` (FUNB6-22).
> - THE BATTLE WINDOW AT 1600 × 900 IS FULL: two gun corps next door leave no row for a road mark (FUNB6-26), and a
>   day of six corps with text at 130 % overflows the card even close (FUNB6-27 — it scrolls now, the staff's
>   warnings first). Walk any new card line at 1600 × 900 and at 130 % before calling it done.
> - A FIXTURE THAT PUTS THE SUITE'S PINS BACK PUTS BACK WHAT WAS THERE: the battle-window walks popped the save
>   floor after their stage (FUNB6-36, found by the commit's gate), so a later test's child process saw the repo's
>   own `saves/`. Keep the prior value and restore it; `test_no_test_takes_the_floor_away` refuses a pop.
>
> **Where things stand — Row FUN, Session FUN-B5 ✅ BUILT December 5–6, 2026** (`SYSTEMS_REFERENCE.md` §247;
> `BUG_FIXES.md` §"Row FUN, Session FUN-B5", FUNB5-1 … FUNB5-47, none open; `GAMEPLAY_REVIEW_2026_11_28.md` §12):
> a gun corps per power stands behind its line and fires over it into its own part and the next, or fires in from
> the province next door at its side's edge (heart only, nothing can reach it); every corps brings guns of its own;
> the card asks where each gun corps goes, "Mass the guns" turns them on one part at a stop; batteries duel, horse
> rides a battery down; seven map rules keep a gun corps with its army (COVER, FOLLOW, HOME, FLOOR, PARK, KEEP with
> the courts' march, ROAD). Nineteen seams (`tests/_funb5_seams.py`); with every one down a battle and a campaign
> are FUN-B4's, board for board. The measure: the old odds stand (430 of 430), the best hand ×1.042, no recipe above
> ×1.05, France 28 / 28 / 28; missed and said — rule 2 (83 of 110), rule 4 (73 of 81), rule 6's massing (41 of
> 154), C3 (a second gun corps next door adds more than the first). The trials on his December 6 question: no
> Austerlitz (the one throw fixes the day's losses), the enemy plays the field as well whoever commands, the hand is
> a way to lose, Ulm falls to the plain attack. Committed as 87faa043 and pushed December 6, 2026, at his word
> ("commit / push then do the work"; the commit's gate: 44,833 passed in 44 min 53 s).
>
> **What FUN-B5 learned, for this session:**
> - A MARK THAT NEVER ASKS WHAT A THING ADDS SETTLES NOTHING: D6's mark said "a cheap trick" with the rule in and
>   out; the arm with nobody on the road was what told. Write the comparison arm into the mark before the data.
> - A FIX FOUND BY PRESSING THE GAME MAY CHANGE WHAT OLD BATTLES SAY: put it behind a seam the moment it is written.
>   The road and the fingerprint each missed on their first reading because two fixes (LATE, SHAKEN) stood behind
>   none.
> - A RULE THAT MOVES THE MAP MOVES THE HARVEST: after the map rules the campaigns were played again (422 battles
>   became 430) and every trial read on the new set; the trials were run once more with the last fix in.
> - FRESH CAMPAIGNS IN FRESH PROCESSES MOVE: the band tool's battle counts move between runs even with every seam
>   down (13 and 23) — the game's own process order. Read the score, or pin `PYTHONHASHSEED`.
> - THE ENEMY PLAYS THE FIELD AS WELL WHOEVER COMMANDS (×1.020 left on the table): a general's quality is in the
>   price of his battles and his nature on the map, not in his battle play — measure the enemy's turn knowing it.
> - NEVER RUN A WINDOW TEST BESIDE ANOTHER: a run of the document tests started beside the whole suite's
>   game-window lane broke two real-game tests (`tests/test_dd_b_the_client_hands.py`); run again alone, they
>   passed, 18 of 18. Window tests run one lane at a time (`--dist loadgroup`), and nothing runs beside the suite.
>
> **Where things stand — Row FUN, Session FUN-B4 ✅ BUILT November 30, 2026** (`SYSTEMS_REFERENCE.md` §246;
> `BUG_FIXES.md` §"Row FUN, Session FUN-B4", FUNB4-1 … FUNB4-22): a pitched battle that begins while the turn
> turns, and that the player's marshal leads, waits for his card and stops for his words; it cannot be called off;
> when he defends, every left and right he reads or presses is his own; after his last word the turn goes on by
> itself. The whole turn is fought ahead on a copy and stops at the battle's door; the real turn runs once, with
> every hand he gave. One seam (`tests/_funb4_seams.py`, row TURN); with it down a turn is FUN-B3's. The measure:
> rule 1 met (80 of 80; 32 of 32; 40 of 40 turns ×3 with every card left); rule 2 met (30 battles); rule 3 missed on
> the count in its own set (nine defences, ×1.015) and met in a second reading labelled as such (ten, ×1.023, none
> turned); rule 4 met (5 of 5 each); France 28 / 28 / 28 with the seam down and up. The count of the plan's
> decision 1 was measured (18 / 28 / 28) and not kept. Its review (three readers on a frozen copy, each finding tried by a skeptic): thirteen findings, all upheld, nine rows, each fixed with a test — the worst a changed order of battle lost on "Leave it" (FUNB4-9), then a capture choice of the night riding no reply after a card (FUNB4-10). The whole suite (`-n 10 --dist loadgroup`) ran across a night the machine slept (19 h 30 min): 44,590 passed; one real failure (FUNB4-21: the new Help entry said "on his own"), fixed; 25 game-window runs timed out in the sleep — run again on their own: 212 of 214 passed, every timeout gone; the 2 that failed were FUN-B3's window walk looking at a charge too late under load, a flaky claim of FUN-B3's (FUNB4-22), fixed in the walk's probe, after which the three window walks that share it passed beside their server tests at three workers (354) and twice at eight (589 and 589). Not committed when this was
> written — the commit and the push are the user's word.
>
> **What FUN-B4 learned, for this session:**
> - PROVE THE ROAD BEFORE BUILDING ON IT. The whole turn fought ahead was compared with the real turn — 80 of 80,
>   two seeds — and a battle fought again from the board kept at its door with the turn's own — 32 of 32 — before
>   one line was built on either. Nothing built later had to be undone.
> - A TURN FOUGHT TWICE MOVES THINGS OUTSIDE THE BOARD: the module's dice, Berthier's rotation of remarks, a
>   counter of sightings, a note of where glory was won, three stamps on the executor, the error log's counters,
>   the autosave. Each is held and put back (`battle_hand._hold_process`, `_hold_tally`, `save_manager.autosave`).
>   New state at process level that the turn writes must join them, or the look ahead leaves a trace on the real
>   game (`test_a_turn_fought_ahead_leaves_no_trace_outside_the_board`).
> - A SIGNAL THROUGH OLD CODE: the stop is a BaseException (`_TheTurnHalts`) because the turn's code is full of
>   `except Exception` guards; a bare `except:` or `except BaseException` anywhere in `backend/` would swallow it
>   (`test_the_halt_passes_every_except_exception` reads the whole tree).
> - A RULE'S OWN SET MAY HOLD FEWER THAN ITS COUNT: rule 3's commanded campaigns held nine pitched defences, not
>   ten. Reported as missed on the count; a second reading, labelled as such, read ten from a wider set. Count the
>   harvest before the rule is read.
> - A COUNT THAT DECIDES WHICH BATTLES ARE PITCHED MOVES THE WHOLE CAMPAIGN: one more corps counted made turn 1's
>   battle at Milan pitched, both sides spent points, and France ended at 18 provinces in place of 28. Measured,
>   and not kept (FUNB4-8).
> - THE DEFENDER'S FRAME: the field's part names are the attacker's. Every left and right the player reads or
>   presses in a defence passes through his frame (`battle_field._wing`, the client's `_own`, `_own_part`) — the
>   battle panel had named a defender's wings in the attacker's frame since FUN-B1 (FUNB4-1), unseen because the
>   player had only watched a defence, never ordered one.
> - KEEP THE MACHINE AWAKE FOR THE WHOLE SUITE: a run that spans a sleep fails its game-window tests on their time
>   limits (25 here) and takes 19 hours. Ask the app to keep it awake (`mcp__ccd_host__request_keep_awake`) before
>   starting, and run again on their own whatever a sleep broke.
> - A WALK'S LOOK TIMED BY ITS OWN CLOCK IS A RACE UNDER LOAD: FUN-B3's look at a charge, 0.52 s after the
>   mid-hour picture at eight times speed, stepped past the charge when frames came late (FUNB4-22). Time a look
>   off what the field draws (the first frame the thing is on screen, with a deadline so the claim can fail) and
>   slow the hour it looks at.
> - EVERY NEW STOP ON A REPLY'S ROAD NEEDS AN ANSWER IN THE INSTRUMENTS: the playtest driver and the release smoke
>   took the halted End Turn's card for the turn's reply (FUNB4-4); FUN-B2's real-game walk met a card it did not
>   expect (FUNB4-5).
> - A CHECK FOR "UNTOUCHED" MUST READ THE ORIGINAL, NOT THE STATE THE CHANGE WAS APPLIED TO: `_card_is_untouched`
>   compared the card with the look fought WITH it, so a changed order of battle left to the marshal was lost
>   (FUNB4-9). Keep the baseline where it is made (the door's first look, `rec["dawn"]`).
> - A NEW REPLY ROAD MUST TAKE EVERY EARLY RETURN OF THE ROAD IT COPIES: `/command`'s stage 13 returns a capture
>   choice, an interrupt or a dialogue whole; the turn's road after a card copied only the card (FUNB4-10). Reuse the
>   stage itself (`_command_question_returns(SimpleNamespace(result=…, command_text=…))` — its source is pinned by
>   `tests/test_response_pipeline.py`, so it is called, not refactored).
> - AN INSTRUMENT MUST SAY EVERY WAY IT CAN MISS: `hand_mismatch` read only the last battle of the turn and was
>   blind to a hand that never met its door (FUNB4-14, FUNB4-17) — rule 2 would have passed in the case it exists for.
> - RUN `tools/_code_health_census.py` BEFORE THE GATE: it caught a broad except that reported after its `finally`
>   (FUNB4-18), which `tests/test_code_health_ratchet.py` refuses.
> Commit and push only at the user's word; his game must be CLOSED before the commit (the commit's gate runs the
> whole suite, which opens game windows of its own).
>
> **The hand-over for his play of FUN-B6:** start the game for him (the server in its own console window, the
> client with `--path`; never click in his game), then: "A new campaign. Type **Ney, attack Smola** — Smola's guns
> stand with Mack's army at Swabia. The read-back says whom Ney will meet (the line in front of Smola's guns); give
> the order, and the battle's card says first who the attack really falls on, and why. Press **Fight** and watch it
> to the end. Then, if you like, **Davout, attack Mack**, and watch who gives way and whose horse rides them down.
> One question: **did the card tell you plainly who you would really be fighting?**" Pressed so at his setup on
> December 7 (`tools/dd_b_play.py`): the card's first warning "Smola's guns stand behind Mack's line: the attack
> falls on Mack."
>
> **The hand-over for his play of FUN-B5:** start the game for him (the server in its own console window, the
> client with `--path`; never click in his game), then: "A new campaign. Order **Soult, attack Mack** — Soult
> stands at Lorraine beside Mack at Swabia, and Marmont's guns stand at Lorraine too; Smola's guns stand with Mack.
> If Marmont's guns answer the call, the card has a row for them: keep them next door, or bring them up behind
> your left, centre or right — each button says what the guns will do there. Press **Fight**. At a stop, try
> **Mass the guns** on one part of his line. Watch where the guns stand and what they hit, hour by hour. One
> question: **did your cannons matter in the big battle — from where they stood?**"
>
> **The hand-over for his play of FUN-B4:** start the game for him (the server in its own console window, the
> client with `--path`; never click in his game), then: "A new campaign. Press **End Turn** (if it warns that your
> corps stand in peril, press it again). The turn stops at a battle: the enemy falls on one of your marshals — Archduke Charles on Massena at Milan, or on Bernadotte in
> Franconia — and the battle opens with your order of battle ("You defend: set your order of battle,
> then fight."). Left and right are your own: your line is at the foot of the field. Press **Fight** (or set a
> place or a plan first). At each stop a word or **Go on**. When the battle ends and you close it, the turn goes
> on and the morning report comes. One question: **when the enemy fell on you, was the battle yours to fight?**"
> Probed through the real `/new_game` on thirty rolled campaigns, twice (the second time on the finished code): the
> first End Turn brought a card every time (Milan eighteen and fifteen times, Franconia twelve and fifteen).

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-B6: the decisive blow, the general, and Ulm — ✅ BUILT AND MEASURED December 6–7, 2026, its three rules taken out (the plan as it was approved, kept)

> **(✅ BUILT AND MEASURED December 6–7, 2026 — `SYSTEMS_REFERENCE.md` §248; `GAMEPLAY_REVIEW_2026_11_28.md` §13.)**
> The brief came from the session that built FUN-B5: "Done when the user has approved a plan in Plan Mode. Build
> only after that. Then measure, review, run the whole suite and write the records, as FUN-B5 did. Commit and push
> only at his word." The user's word first: "commit / push then do the work" (FUN-B5 committed as 87faa043 and
> pushed).
>
> **The plan he approved** (Plan Mode, December 6): FUN-B5's proposal — R1 "the decisive blow" (weight where his
> line is thin shakes it; a broken centre or two of three parts shakes his whole army, by the Guard's road; horse or
> the Guard held back chases a beaten army past the day's ceiling), R2 "the general is the man" (a commander left to
> himself reads the field one hour late at skill 5, two at 4 or less), R3 "earn Ulm" (arm F: an enemy province with
> no enemy corps, bordering his own soil, is a road home; arm A, only if F missed: Austria in Munich at the start),
> and the smaller share for a further gun corps at one edge — each behind its own switch, answering the panel's
> three dangers (a new recipe; the enemy using the blow as precisely; R3 moving the opening). Its one call, built as
> recommended: the Emperor's hand is bigger than a general's (a general left to himself has no plan and one word a
> stop). Not built, and not promised: one bold enemy army commander; a small corps sharing a big target's shells.
>
> **The marks, written before any data:** R1 — under the best hand the Allies give way in at least 12 fights of 20
> on board A or B, and the best hand is worth ×1.25 the marshal's own; guards: no fixed recipe above ×1.10 or
> turning more than 2 in 10, the blow answerable (the best hand keeps France on the field in at least half the fights
> a broken line would lose it), no swing above ×1.25 on the kept battles. R2 — a poor lead leaves at least ×1.10
> what an able one leaves; an able lead within ×1.075 of a general's best. R3 — Mack caught in at least 4 of 7 going
> round and at most 1 of 7 straight at him; guards: the price at most ×1.10, the Archduke Charles caught a turn ahead
> in at most 2 of 7, Bavaria at war with Austria at turn 10. Every rule: France 23–28 on three runs; every switch down
> = FUN-B5 board for board; FUN-B1's two rules; the new words 5 of 6 each. **The rule for a miss:** "A rule that
> misses its point or breaks a guard after tuning on dice 0–11 is taken out, code and switch, and said."
>
> **What came of it:** all three missed and were taken out; the share met and stays; three more small rules found on
> the way stay (SCREEN, RIDERS, GAVEWAY) — the first block, §248, §13.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-B5: the guns — ✅ BUILT December 5–6, 2026 (the brief as it was decided, kept)

> **(✅ BUILT December 5–6, 2026 — `SYSTEMS_REFERENCE.md` §247.) Row FUN, Session FUN-B5 — the guns: cannons that tell in a big battle, firing from where they stand.**
> Its owning doc is `docs/GAMEPLAY_REVIEW_2026_11_28.md` (§3.2 promised "a battery tearing the square open"; §3.4
> "mass the guns on one part"; §8's landing record admits "The square and the guns' own act are not drawn yet" and
> left them with the hand — FUN-B2 built only the word, so this session owns that promise). The field's laws are
> `SYSTEMS_REFERENCE.md` §243–§246; the guns off the field §6b (artillery, bombardment), `docs/MULTI_MARSHAL_SPEC.md`
> (reinforcement, overwatch), `docs/BATTLE_DIORAMA_SPEC.md` §15 (BA-2's rule for the table: "a battery that fires
> from the next province (guns ordered in support) is a gun set at its side's edge of the field while it fires").
> Open in Plan Mode (the user's standing preference); the forks below are pre-decided — say in the plan which you
> keep, each one line to reverse.
>
> **What the user asked (December 4, 2026, word for word):** "give oprmot for new session to malke caNNONS WORJK
> BETTER FOR BIG BATTLES REMMBER THEY DONT NEED TO EB IN SAME SPACE" — make the cannons work better in big battles;
> they do not need to stand in the same place as what they hit.
>
> **Before it:** FUN-B4's commit and push (his word; his game closed first), and his play of FUN-B4 — one question,
> "When the enemy fell on you, was the battle yours to fight?" (the hand-over is the last paragraph of the FUN-4
> block below). A "no" becomes a row fixed first. Placed before FUN-4, as the other battle sessions were (one line to
> move it after FUN-4).
>
> **What is true today** (read December 4, 2026; line numbers approximate — navigate by the name):
> - **On the field a block of guns is a block of men.** `battle_field._Field._fire` (≈1151) sums men × mood × flank
>   × fresh for every block of a part, with NO arm term: a battery fires exactly like foot of the same number.
> - **It fires only at the enemy in the SAME part.** `_exchange` (≈1168) pairs fire part by part and skips a part
>   where either side has no block. No range, no fire into the next part, no counter-battery, no gun-against-square
>   or horse-against-gun on the field — those exist only in the one-throw resolver (`combat.py` ≈691–718) and reach
>   the field only through the two strengths.
> - **Guns held back fire nothing** (a reserve block is in no part). At dawn a gun corps stands IN the line, face to
>   face (`_deploy` ≈763 holds back only the horse and the Guard); it takes half losses beside other arms (`_bleed` ≈1220).
> - **"Mass the guns"** (1 point; `_moved_by` ≈1549, `_say` ≈1631) MOVES every gun block into one part; it "adds no
>   fire" (law 9) and strips the other parts of the guns' share. A commander left to himself never gives it
>   (`_nature_words` ≈1481 gives guard, horse, reserve, back, hold — never guns: one word used by one side only,
>   against golden rule 5).
> - **Guns already fire from the next province OFF the field — and the field throws it away.** An artillery corps that
>   reinforces a battle from an adjacent province "stays in adjacent position (Gate 4: artillery reinforces via fire
>   support, not advance)" (`combat_executor.py` ≈11306) and is priced "from where they stand" (≈3353) — yet
>   `_field_for` hands the field an ordinary row, so on the field those guns stand in a part, face to face, and bleed
>   like the line. FUN-B3's roads send every gun "behind its own line whatever province they fire from" (`_road` ≈692)
>   — and then into a part.
> - **Bombardment** (`_execute_bombardment` ≈8888) fires into an adjacent province, at most twice a turn; a SUPPORT
>   order's auto-bombardment fires before a battle only when the supported marshal ATTACKS ("Does NOT fire on
>   defensive battles", ≈11504); overwatch counts only guns in the defender's own province (≈5648).
> - **On screen** a battery is a line of rectangles with one small round-shot dot (`battle_field.gd` ≈413), lost at
>   5120×1440; its smoke is a bigger puff at its own front, only while an enemy stands in its part (`_fire` ≈2765); no
>   shot travels, nothing lands; the cannon's sound plays in the first hour only (≈2793).
> - **The 1805 campaign starts with NO artillery corps.** In `europe_1805.json` `"artillery": true` appears only in
>   the `marshal_pool` — Marmont and Senarmont for France (4,500 gold each), Smola, Kutaisov, Holtzendorff, Shrapnel.
>   Most big battles have no guns at all.
>
> **The pre-decided design (the forks; say which you keep, each one line to reverse):**
> 1. **A battery stands behind its line and fires at range.** Guns are never in the infantry's exchange: a battery
>    stands behind the part it was given and fires on the enemy before that part, and on the part beside it at a
>    reduced weight (the centre reaches both wings, a wing the centre — fire along a line, as at Wagram and Waterloo).
>    The enemy's musketry does not reach it: it loses men to the enemy's guns and to horse that breaks through.
>    Law 3 holds: the guns' fire is their share of the side's strength laid where they aim, never more (the field
>    moves where and when weight tells, never how much). Fork: give guns more than their men's weight — a resolver
>    change, measured against the band — recommended NOT in this session.
> 2. **Guns fire into the battle from the next province, on attack and on defence.** An artillery corps of either
>    side standing in a province beside a pitched battle (one that reinforces, as today — and, new, a defender's guns
>    next door) fires into it for the whole day from its side's edge of the field, never entering it: BA-2's rule for
>    the table, made the field's. Not across a sea link, not from neutral soil (the bombardment's own guards). The card
>    and the panel say who fires from where ("Senarmont's guns fire from Bavaria, on your left").
> 3. **"Mass the guns" becomes the grand battery.** No block moves: every battery — those firing from next door
>    included — turns its fire on the one part named, for the rest of the round; men under massed guns lose heart
>    faster (unanswered fire shook lines before contact; the Guard's shock, law 10, is the precedent for a word that
>    strikes heart). It is the strongest word: its price, 1 or 2 points, is set by rule 3 below; the other parts lose
>    the guns' fire meanwhile.
> 4. **Counter-battery.** Where both sides' guns can reach each other, they fire at each other first each hour; the
>    side with more guns (or the heights) silences a share of the other's — said in one line ("Our guns silenced
>    theirs on the left.").
> 5. **The guns' counters and their own act** (the November 28 promise): horse that carries a part overruns the
>    battery behind it (FUN-B3's charge, carried on); a battery firing on a part where the enemy stands in square tears
>    it open faster (the resolver's own +50 % against a square, shown where it tells).
> 6. **Every commander uses his guns** (golden rule 5): a commander left to himself masses them by his nature (a bold
>    man where he attacks, a careful man where the enemy is strongest), so the enemy's guns are massed at you too.
> 7. **Guns in the 1805 campaign — the big fork, put to the user in Plan Mode with this recommendation:** (a) every
>    corps brings its own guns — a share of its men (about a gun to a thousand men; a French corps had 36–48) laid as a
>    battery behind its part — so every big battle has guns on both sides; it moves where weight falls, not how much,
>    and every kept battle set must re-meet the tuning rule [RECOMMENDED: the only choice that puts guns in the
>    battles he plays]; or (b) seed each great power's artillery reserve at boot (a gun corps each, from the pool); or
>    (c) keep guns to commissioned artillery corps and make the commission worth its gold.
> 8. **Seen in every hour** (FUN-B3's lesson: what a rule does must be seen, not only recorded): a battery reads as
>    guns (a gun glyph, standing back from the line); its smoke at the battery and the shot landing on its target part;
>    the guns from next door at their side's edge with their name and province; the grand battery's fire converging;
>    the duel of batteries; the cannon's sound for gun fire in every hour.
> 9. **Plain words** (golden rule 11): "Mass the guns" says what it will do before the press ("Every gun you have fires
>    on Mack's left for the rest of the round: his men there lose heart faster."); the card says where each battery
>    stands and what it can reach; Help & Keys gains "The guns in a big battle".
>
> **The measure — each rule written before its data** (FUN-B1 … B4's instruments; name every record file):
> 1. **The old odds stand.** The tuning rule (`tools/_funb1_measure.py`) on the kept sets — FUN-B1's 499 battles,
>    FUN-B2's 397, FUN-B3's 412 — and on a fresh harvest with guns on both sides: in each odds band of 30 or more, the
>    attacker's win rate within 5 points of the one throw's and each side's losses within a tenth; the army shown
>    giving way is the game's in every battle.
> 2. **The range is real.** In every battle with guns, their fire lands in a part where no gun of theirs stands face to
>    face (a share you write before the data), and a battery from the next province fires from its edge and is never
>    drawn in the line.
> 3. **No free win.** FUN-B2's rule 3 (`tools/_funb2_measure.py`): on ten pitched battles with guns (chosen from the
>    game's own record, guns on both sides where it holds them), the best hand — the grand battery at its best part and
>    stop, every card — betters the filled-in one by at most ×1.075 and turns at most two of ten. Count the harvest
>    before reading it (FUN-B4's rule 3 found nine, not ten).
> 4. **The screen reads right.** Three fresh readers, the real window's pictures (a battery behind its line firing
>    into the next part; guns firing from the next province; a grand battery): where do your guns stand, what are they
>    hitting, whose guns fire from outside the field, what does "Mass the guns" do — every reader, every answer, the key
>    written before.
> 5. **Reported:** France's forty-turn result — today 28 / 28 / 28, the TOP of the 23–28 guard. A rule that helps
>    France's battles may push it over; if it does, say so and bring it to the user before keeping the rule.
>
> **Done when:** in a pitched battle the guns stand behind their line and fire at range into their own part and the
> next; guns in a neighbouring province fire into the battle from their side's edge, on attack and on defence; "Mass
> the guns" turns every battery's fire on one part, with its blow to heart; batteries duel, and horse can overrun
> them; a commander left to himself masses his guns; the 1805 campaign's big battles have guns (fork 7); all of it
> seen hour by hour and said in plain words; every rule behind its own seam (`tests/_funb5_seams.py`); the measure's
> rules met, each miss said; `tests/test_funb5_the_guns.py` and `tests/test_funb5_the_guns_on_screen.py` (opened by
> this session) pass; pressed in the real game at the user's setup (5120×1440 at 1.8, text at 115 %) and at the small
> window; one question for his play — **"Did your cannons matter in the big battle — from where they stood?"**
>
> **What FUN-B1 … B4 taught, for this session:**
> - Never lay telling over the one throw ("its just numbers ticking"). Law 3: the field moves where and when weight
>   tells, never how much. Every bonus is read from `marshal.py` (golden rule 1); the enemy fights by the same rules (5).
> - What a rule does must be seen in every hour, not only in its own: the horse fired like foot in every hour but its
>   charge's (FUNB3-48). Read a drawing loop's "every block" against each arm — the guns' smoke included.
> - Probe the real road: a corps that marches to a battle LEAVES its province; guns that support from next door do
>   not. Check who `_field_for` hands the field, on the real order through `/command`.
> - A free card is a free win (FUN-B2's first round, ×1.13): price the grand battery by rule 3, not by taste.
> - A walk's look timed by its own clock is a race under load (FUNB4-22): time a look off what the field draws.
> - Run the whole suite before the hand-over (`env -u PYTHONDONTWRITEBYTECODE`, `-n 10 --dist loadgroup`, ~42 min)
>   and KEEP THE MACHINE AWAKE: in FUN-B4 it slept twice mid-run (25 game-window tests timed out; one run took a day).
>   The app declined the keep-awake request then, so run long work inside a working turn, or ask the user to allow
>   `mcp__ccd_host__request_keep_awake`. A leftover `tools/dd_b_client.gd` Godot process makes every real-game test
>   skip ("another Godot window is open"): look for one first.
> - The frozen-copy review (three readers, a skeptic on each finding) found a P1 in FUN-B4 that the session's own tests
>   had missed; then check the review's fixes too. Run `tools/_code_health_census.py` before the gate. Write scripts with
>   the Write tool — never `sed` on Windows paths (it failed silently twice).
> Commit and push only at the user's word.
>
> **Homed (golden rule 9):** owner row FUN (`PRE_DEPLOY_PLAN.md` §2 row FUN: FUN-B5, 1.0 session), landing slice
> FUN-B5, the done-when above, STATUS ▶ NEXT UP row FUN, behaviour tests `tests/test_funb5_the_guns.py` and
> `tests/test_funb5_the_guns_on_screen.py`. It also owns the November 28 review's open promise, "a battery tearing the
> square open" (§3.2; §8: "the guns' own act are not drawn yet").

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-B4: the hand on the defence — ✅ BUILT November 30, 2026 (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-B4 — the hand on the defence.** Its owning doc is
> `docs/GAMEPLAY_REVIEW_2026_11_28.md` (§3.4 "Your hand"; §6 the plan; §10 FUN-B3's landing record); the
> field's rules are `SYSTEMS_REFERENCE.md` §243 (laws 1 to 7), §244 (laws 8 to 11) and §245 (law 12, the roads;
> the horse's rule). Open in Plan Mode (the user's standing preference).
>
> **The user's play of FUN-B3 is DONE (November 30, 2026).** Asked **"Did where your corps stood on the map
> matter in the battle?"** he answered **"Yes, it did"**. On the way to it he said two things, both acted on the
> same day — the horse on screen ("they just shoot like normal units in the visual"; after the change, "Yes, it
> does") and the steps to see the horse (FUNB3-48, FUNB3-49). No row is left open from his play: this session
> goes ahead once FUN-B3 is committed (the commit and the push are his word).
>
> **What he ruled** (FUN-B2's Plan Mode, November 28, 2026, to "In a battle that starts while the turn turns —
> the enemy attacks your corps, or your marshal attacks at the end of a march — who commands?"): **"Marshal
> commands"** — there the lead commands, as FUN-B2 built it; the hand in those battles is this session
> (golden rule 9).
>
> **What it lands:** the card and the stops in a KEY battle (50,000 men or more engaged) that begins while the
> turn turns — the enemy attacks a corps of ours; our marshal attacks at the end of a march, or on his own.
> Today such a battle plays on the field with the marshal commanding (and a dramatic enemy attack opens before
> the enemy's list). The roads of FUN-B3 apply there already; the card does not.
>
> **How (proven for one attack in FUN-B2, to be proven for a whole turn FIRST):** the enemy's turn is fought
> ahead on a copy of the world and run again with each word — `battle_hand._run`'s road for an order, widened
> to `TurnManager`'s phase. The first thing to show, before anything is built on it: a whole enemy turn fought
> ahead and then for real gives the same world byte for byte, on a rolled seed and the default seed (FUN-B2's
> "a look ahead leaves no trace" test, for a turn). If it does not hold, say so and bring the alternatives
> (the battle alone held back and the turn resumed after it; standing instructions given on the card before
> End Turn) to the user before building.
>
> **Done when:** such a battle waits for the player's card and the turn goes on after his last word, the same
> turn byte for byte whether he watched or left it to the marshal; the strict-xfail pin
> `tests/test_funb2_the_hand_on_the_field.py::TestTheHandOnTheDefenceIsHomed::
> test_a_key_battle_the_enemy_brings_waits_for_the_players_card` turns green and is promoted into
> `tests/test_funb4_the_hand_on_the_defence.py`; pressed in the real game at the user's setup; one question for
> his play — **"When the enemy fell on you, was the battle yours to fight?"**
>
> **Where things stand — Row FUN, Session FUN-B3 ✅ BUILT November 29, 2026** (`SYSTEMS_REFERENCE.md` §245;
> `BUG_FIXES.md` §"Row FUN, Session FUN-B3", FUNB3-1 … FUNB3-49): a corps comes onto the field from the side
> its province lies on the map and in its own hour, and the card says both; the wing it falls on loses heart
> faster; a corps that stands behind the enemy's line closes his road back; each marshal's gift where it tells;
> one figure for the men; a day lost says how; an enemy corps is seen when it stands on the field. And at the
> user's word during the build ("do cavalry behave differently? if not, assure they do"): the horse's charge
> breaks shaken men. And at his word at his own play, November 30 ("they just shoot like normal units in the
> visual"): on screen the horse never fires — its squadrons ride at the enemy's line and back by turns, and the
> charge sends every squadron in at once (§245.12; the client only, no rule changed).
> Seven seams (`tests/_funb3_seams.py`); with them down a battle is FUN-B2's. The measure:
> rule 1 met; rule 2 missed in its first round (3, 3, 4 of 4) and met in its second (4, 4, 4); rule 3 missed in
> its first round (×1.190 against ×1.075) and met after (×1.013); rule 4, the horse, met. **The France band
> stands at 28 / 28 / 28 — the top of the 23–28 guard on all three runs: anything this session adds to
> France's battles must be measured against it before it is kept.** Not committed when this was written — the commit and the push are the user's word; the five FUN-B2 record files changed after the last push ride in the same commit.
>
> **What FUN-B3 learned, for this session:**
> - A RULE "THE GAME ALREADY HAS" MUST BE SHOWN TO HOLD ON THE ROAD IT IS USED ON. Reading a review finding I
>   took the closed-road rule out, because the retreat's own scan refuses a province where an enemy stands —
>   true on a still board, false in a battle: a corps that marches to the guns stands in the battle's province,
>   and the one it left is empty (FUNB3-41). The road's own test caught it. Probe the real road (the order
>   through `/command`), never the helper alone.
> - A STATE WRITTEN BEFORE THE FIGHT IS A PROMISE THE FIGHT MAY NOT KEEP. The road was first closed from the
>   order of battle; a corps due in the sixth hour "cornered" an army beaten in the first (FUNB3-19). What the
>   field decides is read AFTER the field is fought (`battle_field.across`). FUN-B4 fights a whole turn ahead:
>   every note it keeps beside the world needs the same care, and the look-ahead must leave none on the real
>   world.
> - THE CONTROL OF A MEASURE MUST BE ABLE TO FIGHT. Rule 3 missed at ×1.19 because "every corps behind our own
>   line" sent a corps to a wing where no enemy stood (FUNB3-8): the control was starved, not the rule wrong.
>   When a rule misses, read the table's outliers before touching the bound.
> - A BLIND READER READS WHAT STANDS, NOT WHAT MOVED. The Guard came from the right and stood behind the line;
>   two of three readers named the place it stood. What told them in round 2: the words said the side for a
>   corps that is held back, the mark at the edge stayed through the hour its corps came in, and the road was
>   drawn to stay the hour. A still picture is what a reader — and a player who looked away — has.
> - A WORD ON A BUTTON IS READ AS ADVICE. "A charge breaks only shaken men" read as "do not press"; at the
>   two stops the enemy's line is nearly always steady, so the button would nearly always have said it
>   (FUNB3-44). Say what WILL happen ("the horse will charge them when they waver").
> - ONE THING, ONE NAME: the words' reader found the Guard under two names and the horse under two in lines a
>   few seconds apart (`battle_field._called` is now the one place).
> - THE PICTURES: at eight times the clock a 5120×1440 picture takes longer to save than an hour to play, and
>   hours go unpictured — walk for pictures at 1.5 (`tools/funb3_roads_walk.py`, `WALK.walk(..., time_scale=1.5,
>   windowed=True)`); the claims hold headless at 8.
> - THE FROZEN-COPY REVIEW (three readers: the rules and the road; the screen; the words and the tests) found
>   forty rows the session's own tests had not, two of them P1. Give it its hour before the suite's last run,
>   and read each finding against the code — one of them led me wrong (above) until a test said so.
> - THE TOOLS: shell heredocs eat backslashes and break on apostrophes — write every patch as a file; `sed -i`
>   on a line with slashes and backslashes fails silently mid-chain; GDScript patches written with four spaces
>   a level and turned to tabs must match the file's real depth (count it off `sed -n`).
> - WHAT A RULE DOES MUST BE SEEN IN EVERY HOUR, NOT ONLY IN ITS OWN (his play, November 30, FUNB3-48). The
>   horse's rule was true in the record and the charge's hour had been looked at; in every other hour the horse
>   stood and smoked like foot, because one loop laid a volley for "every block before the enemy". For each arm,
>   ask of every hour "what would he see this block doing?", and read a drawing loop's "every block" against
>   each arm. FUN-B4 puts the hand on the defence: what a defending wing DOES at his word must be seen too.
> - THE STEPS HANDED OVER FOR HIS PLAY MUST NOT HANG ON A ROLL (FUNB3-49). Murat's march fails about one time
>   in four at the opening, a plain New Game rolls its own seed, and one probe on the `historical` world proved
>   nothing about his dice: his first battle had no horse in it. Probe the steps through the real `/new_game`
>   many times, and hand over the sure road (a support order).
> Commit and push only at the user's word. **After the change of November 30 the whole suite was NOT run again
> (his game was open): the commit's own gate runs it — and his game must be CLOSED first** (the real-game press
> tests refuse to start beside an open game window, and their sandboxed backend scans upward from port 8006).
>
> **The hand-over for his play of FUN-B3 (kept as it was given; no longer owed — he answered on November 30):** start the game for him (the server in its
> own console window, the client with `--path`; never click in his game), then: "A new campaign. Type **Murat,
> support Ney** (if he objects, press **Proceed with Support**), then **Ney, attack Mack**. The battle opens
> with your order of battle: each corps says where it comes onto the field and in which hour. Press **Fight**
> and watch the edges of the field. At the first stop press **Loose the horse** and a wing — the button says
> what the charge will do — then **Go on**: the horse rides at the enemy's line, and charges when his men
> waver. One question: **did where your corps stood on the map matter in the battle?**" To make it bite, the
> manoeuvre (checked in a new campaign, November 29): turn 1 **Lannes, move to Munich**, End Turn; turn 2 **Ney,
> attack Mack** — the card then says "Lannes — Comes up behind Mack's line in the second hour, from Munich, and
> closes his road back." His play so far (November 30): "looks good"; "No, it's fine" (the horse's block as
> drawn); "they just shoot like normal units in the visual" (changed the same day); and, shown the change in his
> own game and asked "Does the cavalry now look and fight like cavalry on the field?" — "Yes, it does". He then
> answered the question itself: "Yes, it did".

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-B3: the roads onto the field — ✅ BUILT November 29, 2026 (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-B3 — the roads onto the field.** Its owning doc is
> `docs/GAMEPLAY_REVIEW_2026_11_28.md` (§3.2 "The direction you come from is the flank you hit"; §6 the FUN-B3
> row); the field's rules are `SYSTEMS_REFERENCE.md` §243 (laws 1 to 7) and §244 (laws 8 to 11). Open in Plan
> Mode (the user's standing preference); the forks below are pre-decided — say in the plan which you keep, each
> one line to reverse. The user's play of FUN-B2 is done (November 29, 2026) — **"Did who you put where change
> what you saw?" — "Yes, it did"** (one pitched battle, Ney on Mack, through the card and the stops; every
> reply of the game good and no error line in either log; he said nothing more of the card, the stops or the
> look, so no rows come first).
>
> **Why:** where a corps stood on the big map does not yet show in the battle. A corps that marched to the guns
> enters "at the sixth hour, where its side is hardest pressed" (FUN-B1's interim, kept by FUN-B2 — the card
> says "Comes up late: he goes in at the sixth hour."). The review's point is Napoleon's whole art: march
> apart, arrive together, fall on the flank — and it needs no finer map.
>
> **The pre-decided design:**
> 1. **A corps comes onto the field from the side its province lies, and in its own hour.** The side is read
>    off the map the game already has (the registry's province anchors: where the corps' province lies against
>    the line from the lead's province to the battle's); the hour off the march the game already counts (a
>    corps in the battle's own province stands in the line from the first hour; one that marched to the guns
>    comes later). The card says both before the battle ("Davout comes up on your right in the fourth hour").
> 2. **A corps that arrives behind the enemy stands across his road** — the rule already in the game by which
>    Mack was taken; on the field it is a thing that happens, and the line that says why says it.
> 3. **Each marshal's gift and title shown on the field** where it tells (Murat's pursuit is already played;
>    the others as the game already has them — `personality_modifiers.py`, `marshal_overview._WIRED_ABILITY_
>    MARSHALS`). Nothing new is invented about a marshal.
> 4. **The fog law of the script is kept:** the field never shows where an ENEMY corps marched from.
> 5. **The eleven laws stand** (`battle_field.py`'s docstring). The side a corps comes from moves WHERE and WHEN
>    its weight tells, never how much the resolver gave (law 3); anything that can end an army's day goes
>    through the game's morale rule (law 7); a nature still fights its wing (law 8); the card's seats are the
>    deployed ones (law 9) — so say in the plan how a late corps' place on the card and the side it comes from
>    fit together (the fork below).
>
> **The fork to settle in Plan Mode — a late corps on the card:** today a late corps "goes in where the card
> sends it". Once it has a side: (A, recommended) it comes in on the side its road gives, the card shows that
> place as its own and offers the other places closed with the reason ("his road comes in on the right"); (B)
> the player may still send it anywhere and it arrives an hour later for the march across the rear; (C) the
> card is unchanged and only the picture shows the side. Each one line to reverse.
>
> **Two things seen in FUN-B2's play of the real game, older than it, to put to the user in Plan Mode (they
> belong here: this session decides how much of a corps comes onto the field, and when):**
> - *Two figures for a corps' men.* The card and the field's blocks show the men a corps BRINGS to this field
>   (a corps that marches to the guns brings a share: Davout 15,600 of his 26,000), while the end screen's
>   figure by each flag and the line that says why count every corps WHOLE (`battle_diorama` `committed_total`,
>   `battle_telling._committed` — "Why: you had more men — 100,000 against 52,000"). In the opening battle the
>   card adds up to 65,700 and the end says 100,000. Recommended: one figure — the men who stood on the field —
>   on the end screen and in the line that says why, and the whole corps named beside it where only a part
>   came ("15,600 of Davout's 26,000"); the other way is to show both on the card. The game's rules for who
>   was outnumbered (WS-13) read the whole figure today: changing what is SAID must not change what is ruled.
> - *The banner over a drawn day.* Where the game's verdict is that the field was lost and no army gave way on
>   it, the end reads "THE FIELD IS LOST" over the field's own line "Neither line broke before night."
>   Recommended: the field's line says how the day was lost when no line broke (the lead drew off at
>   nightfall), in the game's own words.
>
> **The measure, the rules written before the data:** (1) FUN-B1's two rules hold UNCHANGED with the hand laid
> aside (`tools/_funb1_measure.py --judge` on the kept 499 and on a fresh harvest; the second rule on every
> battle). (2) On the 1805 opening the corps come onto Mack's field from the sides their provinces lie, and a
> blind reader says from which side each French corps came — bar 4 of 5, the key written first. (3) Where a
> corps stood must matter and must not be a free win: write the bound before the data, as FUN-B2's rule 3 did.
> The France band reported, never gated; an arm with the session's seams down must read FUN-B2's shipped
> 26 / 24 / 28 exactly.
>
> **Done when:** the rules hold; `tests/test_funb3_the_roads_to_the_field.py` passes; every new word plain
> (golden rule 11); pressed in the real game at 5120×1440 / 1.8 and a small window, the frames looked at in
> every hour at that size; a build the user plays with one question — **"Did where your corps stood on the map
> matter in the battle?"** Then FUN-B4 (the hand on the defence — its brief is the block below), FUN-4 (the turn
> diet, plus the strip of what is coming), FUN-5, S16, row TU, Session H.
>
> **Before the commit hook (FUN-B2's lessons, on top of FUN-B1's in the block further below):**
> - PRESS THE REAL GAME, and early. After the last hour and Close the battle came up again and played from its
>   first hour (FUNB2-24): the reply carried the battle's picture twice and one copy was marked seen. No
>   stand-alone walk can see what lies between the window and the game. The real game is now DRIVEN for the
>   battle window (`tests/test_dd_b_the_client_hands.py::TestRowFunB2TheHandInTheRealGame` and
>   `::TestRowFunB2TheHandAtTheSmallWindow` — the instrument's children are given `INK_IRON_FIELD=1`): extend
>   those two walks; a new campaign there rolls its own seed, so read only what every road gives.
> - A WALK RUNS AT THE GAME'S OWN TEXT SIZE (115 %, the user's). FUN-B2's first walks ran at 100 % and passed a
>   card whose longest line the real game then cut (FUNB2-16, FUNB2-23).
> - A MEASURE'S TEST SET CHOSEN BY STRUCTURE CAN HOLD CASES WHERE THE THING MEASURED DOES NOT EXIST. Rule 2
>   missed twice on that (a walkover; a wing with no enemy opposite; a bold man put for a bold man) before its
>   third round was written against the game's own record (`tools/_funb2_measure.py --differs` prints what the
>   record has a commander doing, hour by hour). Write the set's test against the record first. A reading by a
>   fresh sonnet agent costs about 105,000 tokens with four pictures of two stacked frames (120,000 with
>   eight): one fresh agent a battle a reader.
> - EVERY RULE OF THE SESSION SITS BEHIND A NAMED SEAM — also a rule that only takes something away ("no day
>   after a field battle" had none, and the band's arm could not reproduce FUN-B1 until it did, FUNB2-14).
> - A SCRIPT WRITTEN THROUGH THE SHELL'S HEREDOC BREAKS ON AN APOSTROPHE as well as eating backslashes: write
>   every script with the Write tool and run the file. When copying `.gd` lines out of a read, check the
>   indentation with `cat -A` — a tab too many matched nothing and the patch stopped half-way.
> - Three laws of the hand to keep in mind: a look ahead must leave no trace (the dice, the report's
>   observation counts and the square notice are held and put back — `battle_hand._run`); NOTHING else moves
>   the board while a battle waits (the gate stands at the door: every POST but `battle_hand.OPEN_POSTS` is
>   refused with the card again — a new endpoint is closed there until it is opened by name); the battle
>   applied is the battle watched (law 11). And the card tells nothing of the enemy's army, in the data as on
>   the screen (FUNB2-31): what a card or a stop sends is scrubbed in `battle_hand._block`.
> - RUN THE WHOLE SUITE BEFORE THE HAND-OVER, AS THE HOOK RUNS IT, with `env -u PYTHONDONTWRITEBYTECODE`.
>   FUN-B2's first whole run failed 21 tests (FUNB2-38) though every module it had touched passed: older tests
>   pin or count what a session changes — the scripts that handle Esc, the sites that close the screens, the
>   keys a blocking route reads, every scripted scroll's reserved bar, the Help entries, the words row IC
>   reserves ("on his own"), the attack door's first wrapper (WS-15), the one sync of the HUD on an answer's
>   road, who may write Berthier's rotation. And an order of things changed on purpose re-seats every harness
>   that fed the old order: with FUNB1-12 a dramatic enemy attack opens BEFORE the enemy's list — a harness
>   that reads the list first closes that battle by its own Close (which says `dismissed`; a bare `hide()`
>   does not, and the list then never comes).
> - A REVIEW ON A FROZEN COPY, three readers (the rules and the road; the screen; the words and the tests),
>   each finding read against the code before anything changes, found what the session's own tests had not:
>   FUNB2-30 … FUNB2-37. Give it its hour before the suite's last run.
> Commit and push only at the user's word.
>
> **Row FUN, Session FUN-B2 ✅ BUILT November 28–29, 2026** (`SYSTEMS_REFERENCE.md` §244; `BUG_FIXES.md` §"Row
> FUN, Session FUN-B2", FUNB2-1 … FUNB2-39): the card before a pitched battle the player orders, three rounds
> with a stop after the third and the sixth hour, the battle's points spent in words, each wing of every field
> battle fought by its commander as the man he is, no day of clashes after a field battle, a dramatic enemy
> attack opened on the field before the enemy's list (FUNB1-12 closed). The measure: rule 1 met; rule 3 missed
> in its first round and met in its second (×1.057 against ×1.075); rule 2 missed in two rounds on the choice of
> battles and met in its third (three readers, ten of ten each); the France band 26 / 24 / 28. Committed
> (89425a0c) at the user's word ("Commit the working tree changes with a sensible message", November 29) and
> pushed with FUN-B1 (78c65219) at his word ("Push both", November 29).
>
> **Written after that push and NOT yet committed — these lines ride in FUN-B3's commit** (`git status` shows
> five record files changed and nothing else): his play's answer and the "pushed" lines, in this block,
> `docs/STATUS.md`, `docs/PRE_DEPLOY_PLAN.md` row FUN, `docs/GAMEPLAY_REVIEW_2026_11_28.md` §9 and
> `docs/SYSTEMS_REFERENCE.md` §244's first paragraph.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-B2: the order of battle and the hand — ✅ BUILT November 28–29, 2026 (the brief as it was decided, kept)

> **As built, against this brief** (`SYSTEMS_REFERENCE.md` §244): fork A was his answer ("Three rounds"). Changed
> by the measure and by pressing: the card EXCHANGES the deployed places (any seating was a free win — rule 3's
> first round); a stop waits until it is closed, so several words may be given at one; where a commander holds
> the points his Guard goes in at his word alone; no "place of honour" rule exists in the game and none was
> invented (the card shows the rules that do: a senior under a junior, a rival's half weight, a late corps);
> the six words of the brief and no "tell a wing to press"; the panel stands beside the field on a wide window.
> FUNB1-12's driven claim is read in the real game where the dice give a dramatic enemy attack.
>
> **(as decided) Row FUN, Session FUN-B2 — the order of battle and the hand.** Its owning doc is
> `docs/GAMEPLAY_REVIEW_2026_11_28.md` (§3.4 "Your hand"; §6 the FUN-B2 row; §8 FUN-B1's landing record). Open in
> Plan Mode (the user's standing preference); the forks below are pre-decided — say in the plan which you keep,
> each one line to reverse. Before it: the user's play of FUN-B1, one question — **"Is it a battle you want to
> watch?"** (a "no" becomes rows fixed before FUN-B2; what he says about the LOOK — the blocks, the pace, the
> words — is this session's first input). **ANSWERED November 28, 2026, the day it was built: "Yes"** — one
> word, on the next-step box; he said nothing of the look.
>
> **Why:** FUN-B1 made the battle real and watchable, and gave the player nothing to do in it. The review's point:
> the player's part is the part Napoleon played — before the battle, who commands where and where the weight goes;
> during it, a few points spent at the turning points — and each marshal then fights his wing as the man he is.
> The game's own hook (marshals with natures, jealousies, a pecking order) would at last be played where the main
> event is.
>
> **The pre-decided design:**
> 1. **One card before a KEY battle** (today's bar, 50,000 men — `GREAT_BATTLE_THRESHOLD`; a small battle keeps
>    FUN-B1's field with no card): who commands the left, the centre, the right and the reserve — FILLED IN as
>    FUN-B1 deploys them today, so one press fights — and the plan: where the weight goes (left, centre or right)
>    and whether to attack or receive; or "Leave it to <the lead>". The enemy chooses his by the same rules and
>    neither side sees the other's (golden rule 5).
> 2. **Each marshal fights his wing by his nature, on the field** — the natures FUN-B1 uses only for the reserve
>    become what a wing DOES: a bold man presses and takes ground, a careful one holds and gives it grudgingly,
>    a man who goes to the letter does what the plan says and no more. The rules that already exist are played
>    here: Murat serving under Ney, a senior man passed over for the place of honour (`precedence.py`,
>    `jealousy.py`), Bernadotte who may come late. Nothing new is invented about a marshal.
> 3. **The battle's own points, spent on the field** — the day's points (`battle_day.py`: two, three under a
>    great captain) buy what a commander of the day could do: send the reserve to a wing, send in the Guard, mass
>    the guns on one part, loose the horse, tell a wing to hold or give ground, break off. The man there answers
>    as the man he is. **This replaces the old table's menu**: after FUN-B2 a key battle never leaves the field
>    (FUN-B1's interim — the field, then the old table and its menu — ends here).
> 4. **The line that says why names the hand**: "You gave Ney the right; he carried it in the third hour."
> 5. **FUN-B1's laws stand** (`battle_field.py`'s docstring): the field replaces only the two loss figures; no
>    bonus is worked out on the field (a wing's nature moves WHERE and WHEN the weight tells, never how much the
>    resolver gave); an army gives way only when the game's own morale rule sends it off (law 7 — every new road
>    that can end a wing goes through it); one draw from the battle's dice; ints only in the record.
>
> **The one fork to settle in Plan Mode — how the stops are fought** (the review said "at most three stops";
> FUN-B1's fight is one shot):
> - **A. Rounds, re-fought on the same dice (recommended).** A key battle's day on the field is three rounds
>   (hours 1–3, 4–6, 7–8). The first reply plays round one and stops; each word the player gives is one more
>   request, and the backend fights the day again FROM THE START with every word so far — the same dice give the
>   same first rounds, so nothing of the field has to be saved between requests but the words. The battle is
>   applied to the world on the last round (the naval expedition's quote-then-confirm road is the pattern; the
>   pending battle is one hard-stop dialogue). It fits his ruling "the table offers commands between rounds".
> - **B. Standing instructions.** The card also takes the points as instructions given before the battle ("the
>   Guard goes in where a wing wavers"); the field carries them out at the turning point and says so. One
>   request, no pending battle; less of a hand.
> - **C. The menu moved, nothing else.** Keep the day as it is (clash by clash) and draw its choices on the
>   field's end frame. Smallest; the card of point 1 still lands.
> **And one the user has ruled (FUNB1-12 — November 28, 2026: "Yes, open it first"):** the enemy's-turn list
> names a battle's result and losses in its row before the player has opened it. BUILD: a dramatic enemy attack
> on the player's corps (the list's own bar) opens on the field FIRST, and its row is written into the list
> after. The row is OPEN in the ledger; its strict pin is `tests/test_funb2_the_hand_on_the_field.py` (opened
> by FUN-B1: a read of `main.gd`'s road to the list) — it turns red the day this lands; replace it with the
> DRIVEN claim: in the real window the row's losses are absent from the list until the battle window has closed.
>
> **The measure, the rules written before the data:** (1) FUN-B1's two rules hold UNCHANGED with the card left
> as filled in and no point spent (`tools/_funb1_measure.py` — the default card must be FUN-B1's deployment byte
> for byte, so the tuning rule and the 499-of-499 agreement need no new harvest to hold; run them once on the
> final tree anyway). (2) In ten seeded key battles, changing who holds a wing changes what happens on that wing
> in a way a fresh reader can name from the screen alone (bar 8 of 10, the key written first). (3) The hand must
> not be a free win: over the same ten battles, the best card the player can give beats the filled-in one by no
> more than the game's own reward for a plan today (the Act I plan's bonus — read it off `battle_script.py` /
> `battle_day.py` before the data and write the bound down); a card that makes every battle a rout fails.
> The France band reported, never gated.
>
> **Done when:** the three rules hold; `tests/test_funb2_the_hand_on_the_field.py` (opened by FUN-B1 with
> FUNB1-12's pin) passes with that pin made a plain driven test and FUNB1-12 closed; the old table's day menu is reached by no field battle (its tests re-seated, its walk of record kept
> for sieges and the sea); every new word plain (golden rule 11); pressed in the real game at 5120×1440 / 1.8
> and a small window; a build the user plays with one question — **"Did who you put where change what you saw?"**
> Then FUN-B3 (the roads onto the field: a corps arrives from the side its province lies and in its own hour, a
> corps behind the enemy cuts his road, each marshal's gift shown on the field — it must keep the script's fog
> law, the field never shows where an ENEMY corps marched from; `tests/test_funb3_the_roads_to_the_field.py`),
> FUN-4 (the turn diet, plus the strip of what is coming — its brief is kept below), FUN-5, S16, row TU, Session H.
>
> **Before the commit hook (FUN-B1's lessons, on top of FUN-2b's and FUN-3's below):** PRESS THE REAL GAME — the
> field did not cover the window there (the log, with the battle's report already written, stood readable beside
> it) and no stand-alone probe could see it; the probe now reads the cover's rectangle, but only the real client
> has a game behind the window. Stage REAL battles for the walk (`tools/funb1_field_walk.py --stage`): the first
> staged defence showed an army running that the game found standing — 31 battles in 100 — which no unit test
> had asked. Walk THREE window shapes (1600×900 at 1.0 and at 2.0, 5120×1440 at 1.8): the small one at 200% broke
> the end screen. Look at the frames yourself: a flag drawn on its side and two names over each other passed
> every claim then written. Look at them AT THE USER'S SCREEN and in every hour, not the end alone: two
> misplaced names stood in the opening hours of the showpiece battle through three walks and the review
> (FUNB1-29) — a claim on where things stand reads the field's own `layouts()`, every hour's rest. The walk fails on any engine ERROR / WARNING line but the two at quit. The suite
> holds the field DOWN (`INK_IRON_FIELD=0` in `tests/conftest.py`); a test of the field raises it; a tool run by
> hand has it up — pass `--seam backend.game_logic.battle_field:the_field_fights=False` for an arm that must
> reproduce an older record. THE SHELL'S HEREDOC EATS BACKSLASHES (`\\n` arrives as a newline): write every
> script and every multi-line edit with the Write or Edit tool. After any `.gd` edit run every `ENGINE_LANES`
> module at `-n 3 --dist loadgroup` and refresh `tools/godot_parse_report.json`. A NEW client file is bound by
> the client's colour rules (no dim text token, no one-off grey `Color(...)` — take colours from `Utils.UI_*`):
> run `tests/test_uxr3_s12_fixes.py`, three seconds, the moment one is written — FUNB1-28 was met only by the
> 36-minute lanes. Commit and push only at the user's word.
>
> **Row FUN, Session FUN-B1 ✅ BUILT November 28, 2026** (`SYSTEMS_REFERENCE.md` §243; `BUG_FIXES.md` §"Row FUN,
> Session FUN-B1"): a field battle of a played 1805 campaign fought on three parts and a reserve, hour by hour
> (`backend/game_logic/battle_field.py` — seven laws in its docstring), in place of the resolver's two loss
> figures and nothing else; played in the battle window as moving blocks that fill the screen
> (`battle_field.gd`, `battle_field_host.gd`); nothing of the result before it is watched. The measure: the
> tuning rule met on 499 fresh campaign battles in all six bands (worst miss 0.60 of the bar); the army the
> field shows giving way is the army the game sends off, 499 of 499; the France band 28 / 28 / 25 with the field
> off and 26 / 27 / 28 with it on; the series unchanged. Committed (78c65219) at the user's word ("Yes, commit
> it", November 28); pushed November 29 with FUN-B2.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-4: the turn diet — AFTER FUN-B3 since November 28, 2026 (the brief as it was decided, kept; add §5.1 of the November 28 review, the strip of what is coming)

> **▶ NEXT: row FUN, Session FUN-4 — the turn diet.** Its owning doc is `docs/GAMEPLAY_REVIEW_2026_11_25.md` (§2 P3
> "a turn is mostly reading", P6 "everything at once"; §3 items 5–6; §5 the FUN-4 row). Open in Plan Mode (the user's
> standing preference); the forks below are pre-decided — say in the plan which you keep, each one line to reverse.
> Before it: the user's play of FUN-3, one question — "do you know what you're aiming for?" (a "no" becomes a row
> fixed before FUN-4).
>
> **Why:** the review counted a turn as mostly reading — the morning report's paragraphs, one to three envoys a turn
> each a letter, other courts' decrees in the log, and the desk card's own lines (FUN-3 added two: the card now
> reaches about 66% of the view's height at the user's 5120×1377, scale 1.8 — `SYSTEMS_REFERENCE.md` §242.3).
>
> **The pre-decided design:**
> 1. **The turn told on the map** — an icon where something happened this turn (a battle, a province that changed
>    hands, a court that mobilised, an envoy waiting), each with its one line on hover and a press that opens it; a
>    line of the report that an icon now carries leaves the report (folded, never cut).
> 2. **A report of at most five lines** — the morning report's head: what changed for you (captures, battles, the
>    enemy next to you), a goal met (FUN-3's line, which rides beneath), and "+n more" for the rest.
> 3. **Envoys folded into one list** — the courts' letters that ask nothing that bites this turn (open borders,
>    pacts) wait in one "Envoys (n)" list; only a letter that lapses with a price stays a TO DECIDE row.
> 4. **Systems wake up when they matter** — nothing is cut and nothing is switched off: a system's lines first appear
>    when it first touches France (the Designs when a road can be proclaimed and the ladder names it, the navy when a
>    fleet sails, the Awakening when a people stirs …), each with a first-open line saying what woke. Anything the
>    user wants on from turn 1 stays on.
> 5. **The desk card's reading load** — the card's lines are part of the turn's reading; FUN-4 may shorten THE PEACE's
>    line now that NEXT GOAL stands under it (its titled-province definition into its hover; the row IC reading's
>    lever L5 — re-read it blind if so), which would bring the card back toward the 60% it stood at before FUN-3.
>
> **The measure, the rule written before the data:** on the hands-off run (historical seed, ten turns) a typical turn
> shows at most five report lines and at most one popup; fresh blind readers say what happened on each of three turns
> from the map and the report alone (the key written first; bar 2 of 3 per reader, no answer reading a happening the
> turn did not have); the France band reported, never gated; the forty-turn series re-pinned with its history kept
> by name if it moves.
>
> **Done when:** the review's §5 done-when for FUN-4 holds; `tests/test_fun4_turn_diet.py` (opened by this session)
> passes; every new word plain (golden rule 11); a build the user plays with one question — "does the turn read
> fast?". Then FUN-5 (the sea made plain — it owns FUN1-11), S16 (the `main.gd` split), row TU, Session H.
>
> **Before the commit hook (FUN-2b's and FUN-3's lessons):** after any `.gd` edit run every `ENGINE_LANES` module in
> `tests/conftest.py` at `-n 3 --dist loadgroup`; check `tools/ba1_acts_walk.py` SOURCES for the files you changed
> (re-shoot the whole walk of record if `utils.gd` moves); run `tools/_code_health_census.py` (a broad except must
> call `errors.report`); refresh `tools/godot_parse_report.json` after a `.gd` edit on its staleness list (`main.gd`
> is); a Python rewrite of a file keeps its line endings (`open(path, "rb")`/`"wb"` — `Path.write_text` turns LF into
> CRLF on Windows, and `sed -i` turns CRLF into LF); press the real client at the user's setup — FUN-3's first press
> found a goal paid while its battle still stood open, which no test had read. Commit and push only at the user's word.
>
> **Row FUN, Session FUN-3 ✅ BUILT November 27, 2026** (`SYSTEMS_REFERENCE.md` §242; `BUG_FIXES.md` §"Row FUN, Session
> FUN-3", FUN3-1 … FUN3-26): France's goal ladder (thirteen goals in the 1805 file's `goals` block, each a plain
> condition read off a system that exists, a gold reward paid the moment it is met, the goals it opens and closes),
> NEXT GOAL and IF JUDGED TODAY under THE PEACE, told once (the order's reply, or the morning report), the typed
> answers and Help & Keys. The measure: three blind readers 10 / 10 / 10 on round 1 (bar 9); the band 28 / 28 / 25 on
> both arms; the series unchanged. Committed at the user's word (“Commit the working tree changes with a sensible
> message”, November 28) and pushed.

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-3: goals — ✅ BUILT November 27, 2026 (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-3 — goals.** Its owning doc is `docs/GAMEPLAY_REVIEW_2026_11_25.md` (§2 the loop's
> problems — "one far goal"; §3 item 1, the goal ladder; §5 the FUN-3 row). Open in Plan Mode (the user's standing
> preference); the forks below are pre-decided — say in the plan which you keep, each one line to reverse. Before it:
> the user's play of FUN-2b, one question — "did the peace table tell you what each province costs?" — **the user's
> answer, given in FUN-2b's session: "Yes, it did"** (recorded in FUN-3's commit; no row before FUN-3).
>
> **Why:** the review measured one far goal (THE PEACE: 45 titled provinces, then the Congress) and nothing in
> between — the player cannot say what to aim for this turn or in five. EU4's mission trees and Civ's eras give a
> ladder: something that finishes soon, something in five to ten turns, something for the campaign.
>
> **The pre-decided design:**
> 1. **France's goal ladder** — about 12–15 authored goals in the 1805 campaign file (a `goals` block, armed like
>    `fear`: the bare test world, the tutorials and the legacy map keep the old desk byte for byte), Ulm to Tilsit:
>    each a plain condition read off the board through the systems that exist (a capture, a peace signed and what it
>    gave, a crown erected, a coalition broken, the Continental System's ports, the 45 titled provinces), a reward said
>    on the goal (gold, authority, a law's cost, a marshal's laurels), and the goals it opens (branches: peace with
>    Britain, partition Austria, the Rhine, Prussia, Poland).
> 2. **The desk shows the next goals** — THE PEACE row gains the ladder's current rung and the one after, with its
>    progress in plain words; a goal met is told once (the dispatch), its reward paid at once.
> 3. **The turn-44 scoreboard on the desk** — what the campaign's verdict at turn 44 reads from (`game_end`), counted
>    as it stands now, so "how am I doing" has an answer every turn.
> 4. **No new mechanics** — every condition and reward reads or pays through an existing system (golden rule 5 for the
>    AI: the courts' own agendas stay theirs).
>
> **The measure, the rule written before the data:** fresh readers name the next goal on each of the first ten turns
> of the historical seed from the desk's own text (blind, the key written first; bar 9 of 10 per reader and no answer
> naming a goal the game does not have); the France band reported, never gated; the forty-turn series re-pinned with
> its history kept by name if it moves.
>
> **Done when:** the review's §5 done-when for FUN-3 holds; `tests/test_fun3_goals.py` (opened by this session)
> passes; every new word plain (golden rule 11); a build the user plays with one question — "do you know what you're
> aiming for?". Then FUN-4 (the turn diet — FUN-3 and FUN-4 may merge), FUN-5 (the sea made plain), S16 (the `main.gd`
> split), row TU, Session H.
>
> **Row FUN, Session FUN-2b ✅ BUILT November 27, 2026** (`SYSTEMS_REFERENCE.md` §241; `BUG_FIXES.md` §"Row FUN,
> Session FUN-2b", FUN2B-1 … FUN2B-24): every province priced at the table (9 + 5 on the court's bar of 50, its
> capital 15 more, no floor — "costs her 24 — without it she would be at 77"; "would cost her 14 more — she would fall
> to 56"; "She would give 1 more province now"), the guided table within what the war buys (greyed rows say why), no
> whole country at one peace France's house signs (an authored carve alone keeps the 90 line; two computer courts keep
> it), land at the table frightening as a capture and land handed back calming the court that gets it (the ledger
> fades with the fear), said on the peace table, the two-court peace card, the ultimatum card and the province-return
> letter. The measure: 10 of 10 seeds, the band 28 / 28 / 25, the series unchanged. Committed and pushed at the user's
> word ("code commit push", November 27).

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-2b: peace terms priced — ✅ BUILT November 27, 2026 (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-2b — peace terms priced.** Its owning doc is `docs/GAMEPLAY_REVIEW_2026_11_25.md`
> (§1.3, §5 — the FUN-2 row's sixth point, which FUN-2's approved plan moved here). Open in Plan Mode (the user's
> standing preference); the forks below are pre-decided — say in the plan which you keep, each one line to reverse.
>
> **Why:** FUN-2 made land taken BY ARMS cost something (every court's fear of France, the league of the afraid, the
> rising of unheld land). Land taken AT THE TABLE is still cheap past a point: the settlement table's land price stops
> rising at five provinces (`calculate_raw_treaty_harshness`: 0.3 a province; `calculate_term_harshness_penalty`
> caps the raw at 1.5, −45 — `settlement_scoring.py` ~894–915), and a cession at the table adds no fear. (The
> bilateral peace already refuses a total cession of Austria at any war score — `tests/test_fun2b_peace_terms_
> priced.py`'s plain test.)
>
> **The pre-decided design:**
> 1. **A province costs war score at the table** — each province a package takes from a court is priced in the
>    settlement's own scorer (a province, a capital more), so the price keeps rising past five; a package beyond the
>    war score it can buy is refused, and the guided terms and Talleyrand's suggestions never offer one.
> 2. **A total conquest by treaty takes more than one war** — a package that would take a court's every province is
>    refused whatever the score (the same line the order card's "Erase this country?" draws by arms).
> 3. **Land at the table frightens like a capture** — a cession to France's house writes `fear.capture_deltas` as a
>    capture does (one writer, at the treaty roads — `settlement_ratify._apply_settlement_terms`, the one-time treaty
>    clauses, compensation), never twice for a province France already took by arms.
> 4. **Land handed back calms** — a province France's house hands back lowers that court's fear by what taking it
>    added (`diplomacy.hand_back_province`, `game_end._return_home`, the treaty's `territory_return`).
> 5. **Both sides** — the AI's demands of France are priced by the same scorer (golden rule 5).
>
> **The measure, the rule written before the data:** the three strict pins in `tests/test_fun2b_peace_terms_priced.py`
> turn green (each made a plain test in the commit); on the ten ambient seeds, no peace France signs takes a court's
> every province; the France band (`tools/_fr2_band_measure.py`) reported, never gated; the forty-turn series re-pinned
> with its history kept by name if it moves.
>
> **Done when:** the pins hold; `tests/test_fun2b_peace_terms_priced.py` passes; every new word plain (golden rule
> 11); a build the user plays with one question — "did the peace table tell you what each province costs?". Then
> FUN-3 (goals), FUN-4 (the turn diet), FUN-5 (the sea made plain), S16 (the `main.gd` split), row TU, Session H.
>
> **Row FUN, Session FUN-2 ✅ BUILT November 26, 2026** (`SYSTEMS_REFERENCE.md` §240; `BUG_FIXES.md` §"Row FUN, Session FUN-2", FUN2-1 … FUN2-27): every court's fear of France (8 × nearness × stake, the capital ×3, fading 2 a turn), the league of the afraid (past 50 with a border or a stake, never an ally, three to a league, the afraid joining a league that stands, the by-fear members fading home under 25), a declaration angering its target's friends only, the order card's "erase this country?" with the peace table one button away, land that must be held or it rises after four turns, recruits from settled land, the "Who fears you" map mode and the Balance tab's WHO FEARS YOU — all armed by the 1805 campaign's `fear` block. The measure (`tools/_fun2_measure.py`, the rule written before the data): erasing Austria by turn 20 meets a coalition on 10 of 10 seeds with no member lacking a border or a stake; taking only the war aim meets none by turn 30 on 10 of 10 (bar 7); the France band 28 / 28 / 25 (reported); the forty-turn series unchanged. Committed and pushed at the user's word ("coe commit push", November 26).

---

## (kept) NEXT SESSION PROMPT — Row FUN, Session FUN-2: conquest with a cost — ✅ BUILT November 26, 2026 (the brief as it was decided, kept)

> **▶ NEXT: row FUN, Session FUN-2 — conquest with a cost.** Its owning doc is `docs/GAMEPLAY_REVIEW_2026_11_25.md`
> (§1.3 the diagnosis with file:line, §3 the research, §5 the row). Open in Plan Mode (the user's standing
> preference); the forks below are pre-decided — say in the plan which you keep, each one line to reverse.
>
> **Why (the user's second play, November 25, 2026):** "I beat Austria in the first war by eliminating them and got
> to keep all the land, then a coalition of every country formed later." The code: erasing a court is the cheapest
> conquest (the hand-back rule skips the player — `settlement_third_party.py:1159-1187`); a conquered province pays
> nothing at first and full in ~10 turns, with no revolt and no upkeep (`region.py:394-403`); the push-back is ONE
> France-wide number (+2 a province, +15 a capital, +3/+5 a battle; brewing at 60, instant at 80 —
> `coalition.py:40-46`); any court below −10 relations joins, with no check of distance or stake
> (`coalition.py:1887-1928`); every war France declares costs −15 with EVERY court (`diplomacy.py`,
> `declaration_relation_penalties`); a forecast exists but not at the moment of the capture that erases a court.
>
> **The pre-decided design (EU4's aggressive expansion, measured in our numbers):**
> 1. **A grudge per court** (`world.court_grudges`, serialized, `SAVE_FORMAT_REFERENCE.md`): each capture by the
>    player's house adds to every court's grudge — the province's weight × the court's nearness (bordering 1.0, one
>    court between 0.5, farther 0.25) × its stake (a court that wanted or lost that province ×2; a capital ×3);
>    grudges fade 2 a turn; shown in each court's row (the Balance of Europe) and as a map mode, "Who fears you".
>    The France-wide threat meter stays as the clock that brews a league.
> 2. **Who joins a league:** a court whose grudge is past 50 AND that borders France (or a vassal of France) or holds
>    a stake, never an ally, a vassal or a court under truce; a league needs at least three members. A member drops
>    out when its grudge falls under 25 or France gives it land back.
> 3. **A declaration angers the target and its friends** (allies, the target's own vassals, courts bordering the
>    target) — not every court in Europe.
> 4. **"Erase this country?"** — an order whose capture would take a court's LAST province (or carry a court's
>    grudge past the line) says so on its card in plain words: who would join a league and in about how many turns,
>    with the alternative as a button (offer peace now: the peace table).
> 5. **Land settles slowly** — a province taken by arms gives no recruits until it is Settling; at Hostile with no
>    garrison for 4 turns it rises (back to its old court while that court lives, else as a rebel province) — the
>    Tyrol, 1809. Deterministic, never a hidden roll; shown on the province window with its count.
> 6. **Peace terms priced** — taking a province at the table costs war score (the settlement's own scorer); a total
>    conquest by treaty takes more than one war. If FUN-2 cannot hold 6 at the standard, it is **FUN-2b**, the next
>    session, with its own STATUS line and test (`tests/test_fun2b_peace_terms_priced.py`) — never "later".
>
> **The measure, the rule written before the data:** on the ten ambient seeds and the commanded arms
> (`tools/playtest_driver.py`, the AI-France harness): (a) a France that erases Austria by turn 20 meets a league
> on every seed, and no member lacks a border or a stake; (b) a France that takes only its war aim meets no league
> by turn 30 on at least 7 of 10 seeds; (c) the France band (`PRE_DEPLOY_PLAN.md` §2, row OC's record) reported,
> never gated; (d) the standing forty-turn series re-pinned with its history kept by name. Play every new rule
> out on crafted boards before the long measure (the user's rule).
>
> **Done when:** the review's §5 done-when for FUN-2 holds; `tests/test_fun2_conquest_with_a_cost.py` passes;
> every new word plain (golden rule 11); a build the user plays for 20–30 minutes with one question — "did you
> see the league coming, and could you do something about it?". Then FUN-3 (goals), FUN-4 (the turn diet), FUN-5
> (the sea made plain), S16 (the `main.gd` split), row TU, Session H.
>
> **Row FUN, Session FUN-1 ✅ BUILT November 25, 2026** (`SYSTEMS_REFERENCE.md` §239; `BUG_FIXES.md` §"Row FUN,
> Session FUN-1", FUN1-1 … FUN1-10): what the box under the cursor names is what the click does (left, right,
> drop); your own piece wins where boxes overlap, targets at least 32 px, the near-grab in order mode takes only
> your own pieces; the line never blanks — "Select Davout", "Let Soult go", an enemy's attack road at once, the
> last road faded while the next is read, a refusal's reason; the tag on one side; no box over the line; a refused
> crossing offers the landing as a button (dimmed with why when nobody can sail) and a closed border "Ask <court>
> for open borders"; the Codex's landing line corrected; the real-window probe `tests/test_fun1_the_hands.py` and
> the fast lane `tools/fast_lane.py`. Committed (f3df82a4) and pushed at the user's word (“Push it”, November 26).

---

## (kept) NEXT SESSION PROMPT — Row TU, the tutorial brought up to date, then Session H, the deploy (read the first block)

> **▶ NEXT: row TU** — its section below, and first its design doc `docs/TUTORIAL_UPDATE_SPEC.md` (read its §12
> "What TU must re-read after FR-1 and FR-2" before the plan).
> **Session FR-2 ✅ BUILT November 23, 2026** (`SYSTEMS_REFERENCE.md` §238; `BUG_FIXES.md` WS-R and WS-R1 … WS-R12;
> the landing record `docs/WEAK_SPOT_FINDS_SPEC.md` §7):
> - **All twelve finds in one session:** ten confirmed and fixed (each for the part that was real), one refuted
>   (WS-R6), and find 12 a farm by the rule written before the data, fixed (WS-R12: a salvo writes a won battle only
>   past 5,000 dead).
> - **Row FR is closed:** the census lists no open defect row.
> - **What TU inherits from FR-2:**
>   - the battle report's new rows — "Confidence in his orders", "Jealous lone attack", "Pride after proving
>     himself", "Cavalry momentum (charged again today)" and "Defence limit (the bonuses multiply to +N%; the limit
>     is +75%)" (card VIII shows the report);
>   - a Help & Keys entry saying that a battle's bonuses multiply and that a defence is limited to +75 %. FR-2's
>     blind reading left two answers guessing at that arithmetic. It is homed in the design's §3 and §5, with a
>     strict pin, `tests/test_tu_the_tutorial_brought_up_to_date.py::…::test_help_and_keys_says_a_battles_bonuses_multiply`;
>   - the refusals a card may quote: "No road reaches …" (find 2), and the out-of-sight answers that name a man's
>     last sighting (finds 1 and 10);
>   - what a bombardment scores (card VI): a salvo is a won battle only past 5,000 dead.
> - FR-2 is committed at the user's word (“Commit the working tree changes with a sensible message”, November 24), and was pushed November 26
>   with FUN-1 (“Push it”).
>
> **Session FR-1 ✅ BUILT November 23, 2026** (`SYSTEMS_REFERENCE.md` §237): WS-10, IC3-N1, PW3-D1 and IC2-N1 closed;
> FR1-1 and FR1-2 found on the way and fixed; committed as 8dd99217 and pushed.

> **READ THIS FIRST — the user's word of November 23, 2026, after row IC closed:** "after this give prompt for a
> session to update tutorial so it reflects all updates we made and ficx Five defect rows remain open can eb
> mul;tiple sessions". So three sessions come before Session H, in this order, each a session of its own:
>
> 1. **FR-1 — the four rows on the player's screen** (WS-10, IC3-N1, PW3-D1, IC2-N1): keys, words and layout, pressed in
>    the real client.
> 2. **FR-2 — the readers' twelve finds** (WS-R): each confirmed in the code, then fixed (or filed and fixed under
>    its own id), or refuted with its reason.
> 3. **TU — the tutorial brought up to date**: both lessons, Help & Keys, the first-open lines and
>    `docs/TUTORIAL_SCRIPT.md`, rewritten from the code as it stands after FR-1 and FR-2.
>
> Then **Session H, the deploy** (its section is kept below; the five rows it once carried at its head are row FR's
> now). The order is reasoned: the tutorial must describe the finished game, and FR-1 changes keys (WS-10), hovers
> and words (IC3-N1), the Cabinet's first page (PW3-D1) and the command line (IC2-N1) — all things the lessons show
> or quote; FR-2 touches mostly the backend and may change a sentence a lesson quotes. So the tutorial goes last.
> The release waits for 0 open defect rows (`.venv/Scripts/python.exe tools/defect_census.py --open`).
>
> Current hand-over: **November 23, 2026 — ROW IC COMPLETE** (52868a3e, committed and pushed at the user's word).
> Written after that push and NOT yet committed — they ride in FR-1's commit: this block; rows FR and TU in
> `docs/PRE_DEPLOY_PLAN.md` §2; the STATUS ▶ NEXT UP lines that name them; the five rows' new owner in
> `docs/BUG_FIXES.md`; row FR's sessions in `tests/test_the_plan_homes_every_row.py`'s list; and the records' stale
> "committed at your word, not pushed" lines put right. Records: `docs/STATUS.md`, `SYSTEMS_REFERENCE.md` §236 and
> §236.8, `BUG_FIXES.md` §"Row IC, Session 4b", `docs/PRE_DEPLOY_PLAN.md` §2 (rows FR and TU).
>
> **Every session, the standing rules:** work on master in `C:\Users\User\PycharmProjects\project-sovereign-map`;
> open in Plan Mode, in plain everyday words; commit and push ONLY at the user's word (the hook runs ruff and the
> whole suite — about 30 minutes at 10 workers: commit in the background with `env -u PYTHONDONTWRITEBYTECODE`,
> never `--no-verify`); the user's live game runs on port 8005 — never touch it (test servers on 8006 and up; the
> driven client `tools/dd_b_play.py` refuses 8005); press every changed screen in the real client at the user's setup (Interface
> Scale 1.8 on 5120 × 1377) and at the small window (2.0 on 1600 × 900); blind readers are fresh **Explore**
> agents with the key written first; helpers on Sonnet or Haiku; golden rules 9 (no open-ended deferral), 10 (the
> sibling sweep) and 11 (plain words). A strict xfail that starts passing FAILS the suite: drop each row's xfail in
> the commit that fixes it.

## Row FR, Session FR-1 — the four rows on the player's screen (WS-10 · IC3-N1 · PW3-D1 · IC2-N1) — ✅ BUILT November 23, 2026 (`SYSTEMS_REFERENCE.md` §237; the plan below as it was decided, kept)

**Open in Plan Mode, in plain everyday words.** Read each row in `docs/BUG_FIXES.md` and its pin before planning,
then the code it names — the line numbers below were read on November 23, 2026; check them. All four are client
work, so they share one pressing pass, one suite run and one commit (the user's "fewer, larger sessions").

1. **WS-10 (P2) — who owns a bare digit while a ledger is docked.** RULED
   (`docs/audits/OPEN_CALLS_RULED_2026_11_17.md` §3): the war room keeps the bare digits; a docked ledger's books
   move to Alt+1–8, and its lead line says Alt+1–8 while it is docked. Today both ledgers read bare digits in
   `_input` (`strategic_ledger.gd` ~101–140, `diplomatic_ledger.gd` ~141–170) and their lead lines say "Keys 1–8"
   (`strategic_ledger.gd` ~368, 372, 1517, 1520, 1793, 1797, and the diplomatic ledger's own). Copy the Generals
   screen's stand-aside (`marshal_management.gd` ~182–184, the `side_desk_docked` meta). Pin:
   `tests/test_ws_weak_spot_review_2026_11_13.py::TestWS10TwoSurfacesClaimTheBareDigits` (strict xfail, both
   ledgers). Press it: a ledger docked, a corps selected — 1 gives the card's order, Alt+1 turns the book. Sibling
   sweep: every other screen that can dock, and every line that teaches the digits (the lessons quote "T, then N").
2. **IC3-N1 (P3) — three words a blind reader could not read.** The actions counter's hover says what an action is
   ("an order spends them"); a chip that writes into the typed line says so on its hover ("into your sentence");
   the Congress tab says what a titled province is before it uses the word (`diplomatic_ledger.gd` ~2709). Pin:
   `tests/test_ic10_on_his_own.py::TestWhatTheSecondReadingSaidOfTheOlderScreens::test_n1_actions_the_writing_chips_and_titled_provinces_are_said_plainly`
   (strict xfail, source strings; it excludes `codex_terms.gd` on purpose, so the words live on the screens). The
   pin is weaker than the row: the row is done when a fresh blind reader at the user's setup reads all three right.
3. **PW3-D1 (P3) — the Cabinet's court list has no room.** At 1.8 on a 765-px-tall view the Cabinet's first page
   (F1) shows two court rows under the Congress, the Designs and Talleyrand's opening words; reaching Austria is a
   scroll. Done when the first page shows at least five courts without scrolling, read in the real client — the
   courts in two columns, or the page's fixed head folded (`diplomacy_wizard.gd`). Pin:
   `tests/test_pw3_the_finishing_pass.py::TestPW3D1TheCabinetsCourtListHasRoom::test_the_courts_stand_in_columns`
   (strict xfail on a source string) — replace it with a driven check of the rows the page shows
   (`tests/test_dd_b_the_client_hands.py`'s idiom).
4. **IC2-N1 (P3) — the command line shows about twenty characters.** At the user's setup the line is 171 px wide: it shares
   its row with the send mark, Cabinet and End Turn, so a typed task scrolls its own start away. Done when it shows
   at least forty characters (360 logical px of the command window's 429), pressed there. The left column is full
   at that setup, so find the layout by pressing it — Cabinet and End Turn off the line's row, or the line on a row
   of its own (`main.gd` ~154–155 and ~15226–15231, `main.tscn`'s BottomLeftUI → … → InputSection; mind the
   read-back's row, ~16240–16431). Pin:
   `tests/test_dd_b_the_client_hands.py::TestRowIC7TheButtons::test_the_command_line_shows_the_task_being_typed`
   (strict xfail, driven, the engine lane). It must not break the 32:9 wing, the order strip, the selection card or
   the small window.

**Also in this session:** put right the stale "not pushed" lines named in the first block.

**Done when:** the four rows closed in `docs/BUG_FIXES.md`, each with a behaviour test; their xfails dropped; every
changed screen pressed at both setups; IC3-N1's blind reading met (three fresh readers, the key written first);
the census lists WS-R alone (a sibling the sweep finds is fixed here, or heads FR-2 as a row of its own). Records: STATUS (the entry; ▶ NEXT UP → FR-2), `SYSTEMS_REFERENCE.md` (a new section),
`BUG_FIXES.md`, `docs/PRE_DEPLOY_PLAN.md` row FR, this file (FR-2 next).

## Row FR, Session FR-2 — the readers' twelve finds (WS-R) — ✅ BUILT November 23, 2026 (`SYSTEMS_REFERENCE.md` §238; the plan below as it was decided, kept)

> **Design doc: `docs/WEAK_SPOT_FINDS_SPEC.md`** (written November 23, 2026, at FR-1's head) — read it first: each
> find read in the code with a first reading (§2), the census trap that keeps the pin red if WS-R closes as REFUTED
> (§1), find 12's rule written before the data (§3), the measure (§4) and the split (§5: likely two sessions, FR-2a
> combat, FR-2b the roads, the read-back and the client). The list below is the row as filed; the doc overrules it
> where they differ.

**Open in Plan Mode, in plain everyday words.** The row (`docs/BUG_FIXES.md`, WS-R) holds twelve finds from the
November 13 weak-spot review, none yet confirmed in the code. For each: read the code. CONFIRMED → fix it in this
session under its own id (WS-R1 …, a behaviour test each; rule 10: sweep its class). REFUTED → the reason,
recorded beside it. The finds, as filed:

1. An ordered charge at a man out of sight but within reach still meets the crossing, "already engaged" and
   terrain refusals, which speak of where he is (`combat_executor._execute_glorious_charge`).
2. "No foe is in sight to march on" is said when a foe IS in sight but no road reaches him
   (`strategic_executor._find_nearest_enemy` reads "no path" as "none").
3. The battle report disagrees with what was applied: an Iron Resolve release prints the stance's −10% that it
   undoes; the jealous solo attack's +15%, the jealousy surge's +10% and cavalry momentum have no row
   (`battle_report.py`, `combat.py` — golden rule 1: the report reads `marshal.py`'s modifiers, never recalculates).
4. `strategic_combat_bonus` and `strategic_defense_bonus` are cleared only when spent: a literal marshal's clear
   order banks them with no expiry (set at `meta_executor.py` ~836–837 and `ai/feedback.py` ~159, read at
   `battle_report.py` ~113 and ~280) — WS-12 retired the model-number road; check what is left.
5. A corps killed by a bombardment goes down the forced-retreat road, never `destroy_marshal`; the
   auto-bombardment kill returns before the attack count and the reinforcers' trust dock.
6. The post-objection road's action gate asks for one action left, not the order's price.
7. A marshal of one man still counts for combined arms, the adjacent-ally bonus, a flank's origin and the battle's
   glory.
8. The read-back's and the counsel's `redirect_stdout` swap the process's stdout across threads — present on
   November 23 (`parse_preview.py` ~205, 1819, 1827, 2226; `counsel.py` ~186).
9. The diplomatic ledger re-renders on every resize step once a tab that measures no width is shown (client).
10. The WS-2 answer stands beside the pursuit road's for a man with a stale sighting.
11. The read-back's cost per keystroke: name alternations recompiled per line; `last_seen` reads every region's
    intel (golden rule 8).
12. A bombardment passes a won battle to the war score at no risk — is it a farm? Settle it by evidence: a rule
    written before the data, measured on seeds, and a fix only if the rule says so.

Pin: `tests/test_ws_weak_spot_review_2026_11_13.py::TestWSRTheReviewsUnconfirmedFinds::test_every_find_is_confirmed_or_refuted`
(strict xfail; green when the census reads WS-R closed). If the session cannot hold all twelve at the standard,
split by the code — the combat finds (1, 3, 4, 5, 7, 12) first, the road, read-back and client finds (2, 6, 8, 9,
10, 11) second — and say which is done; never half-ship a find. A fix that moves the AI or a battle re-times the
standing forty-turn series: measure it from a frozen copy (arm 0 against the arm with the fix) and re-pin
`BASELINE_SERIES` with its history, as row IC did (`tools/_ic4_series_arms.py`'s idiom).

**Done when:** the census lists no open defect row; the pin green; every find closed or refuted in the row;
records (STATUS → row TU next, `SYSTEMS_REFERENCE.md`, `BUG_FIXES.md`, this file).

## Row TU — the tutorial brought up to date (after FR-1 and FR-2)

> **Design doc: `docs/TUTORIAL_UPDATE_SPEC.md`** (written November 23, 2026, at FR-1's head) — read it first: the
> inventory with every card's predicate (§1), the stale lines with their lines (§2), the first-hour items mapped to a
> card or a Help entry (§3), the card plan (§4), every pin that moves (§8), the blind reading's key (§9) and what to
> re-read after FR-1 and FR-2 (§12). Its behaviour test is `tests/test_tu_the_tutorial_brought_up_to_date.py`
> (strict xfails on the stale lines — drop each in the commit that fixes it). The section below is kept; the doc
> overrules it where they differ.

**Open in Plan Mode, in plain everyday words.** The user's words: "update tutorial so it reflects all updates we
made". Rewrite from the CODE, never from `docs/TUTORIAL_SCRIPT.md` — last revised October 24, its header still
says "Eighteen cards".

**What there is today** (read on November 23, 2026):
- **The School of War — a guided campaign** (the Danube): `tutorial_overlay.gd` STEPS, 22 cards over 14 turns,
  mirrored by `backend/game_logic/tutorial_state.py`; the scenario `tutorial_1805.json`.
- **The Table — a guided peace** (the Peace of Pressburg): `tutorial_table_steps.gd`, 7 cards;
  `tutorial_table_1805.json`.
- **Help & Keys**: `codex_view.gd`, its data in `codex_terms.gd`.
- **The first-open lines**: `backend/game_logic/first_open.py` (13 screens, the desk and a task among them).
- The main menu's two rows (`main_menu.gd`), the play scripts `tools/playtest_scripts/tutorial_lesson*.json` and
  `tutorial_table_lesson.json`, and the driver `tools/tutorial_overlay_harness.gd`.

**Stale lines found:**
- Card I says "Every command is TYPED". Since row IC's Session 2 every simple order is a button; typing is for
  tasks, exact orders and questions.
- Card V's hearing is now the task to prove himself (`trial.py`), not "his own judgement".
- Card XXI repeats the Admiralty and names no surface from row IC.
- Cards XIX and XX pass on any successful reply: nothing checks that a task or a question was typed.
- The Table's card II must be read against the live table's words (row PW: "Ask more / Offer more / Leave out",
  THIS DEAL, "Make peace" on a war's card).
- `docs/TUTORIAL_SCRIPT.md` throughout: "AP" (retired); "Aggressive, Cautious, Literal" (now Bold · Careful · To
  the letter); "type end turn" (the End Turn button and its list); no row IC, no selection card, no read-back, no
  Help & Keys.

**Taught nowhere, though a new player meets each in the first hour:**
- the desk (THE PEACE / THE WAR / TO DECIDE), the End Turn list and the danger mark;
- the selection card's seven orders and keys 1–7, the right-click cards, one click sends, the read-back (Taken /
  Not taken / Enter sends), Take back, the map's Key;
- orders to several corps, named armies, war goals, an army's task; exact orders (if-thens);
- the task to prove himself; "Set him on his own" and "This turn: …" on his card; the voice and the portraits;
- battles in acts and a key battle's points (50,000 men and more), Berthier's reading, THE ENEMY'S MOVES;
- authority (the chip, what spends it) and the letters of state (the Correspondence);
- the war's page and what France learned of the enemy's plans (the plans are ON since November 23);
- the Order of the Marshalate; Settings (Explanations folded or on the page, text size, the read-back), saves (F5
  and F9), and Help & Keys itself.

**One call for the user in Plan Mode** (recommendation first): the School hides the desk
(`backend/game_logic/today.py` ~1046: "The School of War keeps its own guide"). **Recommended: show the desk from
the card that teaches it onward**, the card and the desk saying the same next thing, so a new player meets it before
the campaign. The other road — keep it hidden and teach it in words only — is weaker: rule 9 forbids promising what
the lesson cannot show.

**The plan's shape** (pre-decided; the session refines it):
- Fold the new teaching into cards a player already passes, where it fits:
  - card I: the selection card, its buttons and the read-back;
  - card III: the End Turn list and THE ENEMY'S MOVES;
  - card VIII: the battle in acts and a day's points;
  - card X: several corps, a named army, a war goal;
  - card XIX: "Set him on his own" and "This turn";
  - card XXI: the books — Help & Keys, Take back, the Key, saves and Settings.
  Add a card only where nothing fits (the desk). Every card passes by doing what it teaches — fix the predicates of
  XIX and XX.
- Help & Keys gains entries for on his own, the desk, the End Turn list, the read-back, the selection card's seven
  orders, the war's page and what we learned; check every entry against the code.
- `docs/TUTORIAL_SCRIPT.md` rewritten from the code, both lessons card by card, with its update instructions.
- Every card in plain words (golden rule 11): Berthier's period voice only in his quoted line, and no "AP".
- The pins that move with any card change, all together:
  - `tests/test_tutorial_unbreakable_2026_09_23.py` (~543, the 22 rows);
  - `tests/test_rf4c_the_school_and_the_census.py` (~64);
  - `tests/test_fa_slice17_f_the_instrument_answers_2026_09_11.py` (~582, the STEPS mirror);
  - `tests/test_tutorial_table_scenario.py` (the Table's mirror);
  - `tests/test_ic13_every_man_his_own_line.py` (~565–587, the card order and gates);
  - `tests/test_hc5_tutorial_names_fleet.py`, `tests/test_ui6_settings_tutor.py`, `tests/test_tutorial_registry.py`
    and `tests/test_first_open.py`;
  - the lessons' play scripts.

**If one session cannot hold it at the standard,** split at a clean line — the School of War and Help & Keys
first; the Table, the first-open lines and `docs/TUTORIAL_SCRIPT.md` second — and say which is done; never
half-ship a card.

**Verify:**
- Both lessons played in the real client at both setups, every card passed by doing its thing, and the skip,
  refusal and catch-up roads still holding.
- A blind reading of the finished lessons: three fresh Explore readers and a key of about ten questions a new player
  must answer after the lesson (how do I give an order; what does the desk tell me; what happens when I press End
  Turn; what does "on his own" mean; how is a great battle fought; what is authority for; …), the bar written first.
- The sibling sweep: every screen's first-open line and Help entry read against the code.

**Done when:** every first-hour item is taught by a lesson or pointed to by Help; no stale line is left; both lessons
play end to end at both setups; the blind reading meets its bar; the pins and the docs moved together; records
(STATUS → Session H next, `SYSTEMS_REFERENCE.md`, `BUG_FIXES.md` for any defect found, this file).

## The hand-over written at row IC's close (November 23, 2026) — kept; the first block above overrules it

> **READ THIS FIRST — the next session is SESSION H, THE DEPLOY** (its section is kept below, with the lines that
> overrule it), with WS-10, WS-R, PW3-D1, IC2-N1 and IC3-N1 at its head — the five open defect rows
> (`tools/defect_census.py --open`); the release waits for 0. The order is `PRE_DEPLOY_PLAN.md` §2.
>
> Current hand-over: **November 23, 2026 — ROW IC, SESSION 4b — WHAT YOU LEARN — ROW IC COMPLETE.** Session 4b built
> his own judgement, his move at the start of the turn and what you learn; the user's three calls were answered the
> same day — the price kept at 12 ("make decision on price"), the war plans FIXED (a plan is drawn only by a court at
> war with France) and, shown the measure, SWITCHED ON ("Switch them on"), the voice passed ("Count it as passed").
> No Session 4c is needed. Committed at the user's word ("Commit the working tree changes with a sensible message")
> and pushed at the user's word ("Push it"). Records: `docs/STATUS.md` (the entry),
> `SYSTEMS_REFERENCE.md` §236 and §236.8, `BUG_FIXES.md` §"Row IC, Session 4b" (IC4b-1 … IC4b-32), the spec's §15
> landing record and its Session 4c table.
>
> **What the plans being ON means for Session H:** the enemy's courts at war with France follow written plans now
> (`war_plans.the_courts_follow_a_plan` ships True); the standing record `BASELINE_SERIES` is the plans-up series
> (the old kept as `SERIES_BEFORE_IC4B`); a measure's arm 0 holds `tests/_ic4_seams.py`'s rows down to read the tree
> before row IC. The continuation's traps (§236.8): name a flipped arm by what it holds (`+PLAN`), never ALL; read a
> gate clause that rests on a rare event on hundreds of fresh seeds before calling a cause; compare arms that differ
> in one thing; a screen built while its feature shipped off has never been seen — press it when the feature goes on.

## Row IC, Session 4c — the plan, pre-decided (November 23, 2026) — ✅ CARRIED OUT the same day, in Session 4b's continuation (the user's answers: keep 12; fix the plans, then "Switch them on"; "Count it as passed")

> **CARRIED OUT — do not act on the lines below.** On the plans the user chose the road this plan did NOT recommend:
> "fix warplans", then "Switch them on" — the seam ships UP and `BASELINE_SERIES` was re-pinned from
> `tools/_ic4b_fix_series_arms_2026_11_23.json` (not the record named in item 2). Kept as the record of the plan.

**Open in plain everyday words.** If the user answered in Session 4b's closing turn, carry the answers out; if
not, ask each as one plain question, the recommendation first. Read each against the code before acting.

1. **The price of a chance off the ground he was told to hold** (`own_judgement.WEIGHTS["off_held"]`).
   **Recommended: keep 12** — the plan's one price (a march off held ground costs what a march off your road
   costs); every Part 1 rule is met on it. The doubled 24 the first build carried missed two (bold men 56 in 100;
   one band seed at 22). If he picks 24: that one number, the line in
   `tests/test_ic4b_his_own_judgement.py` that asserts 12, and the miss written into §236.6 and the ledger.
2. **The enemy's war plans (IC4-D1).** **Recommended: off for the release** — close IC4-D1 as ruled; the seam
   stays down (`war_plans.the_courts_follow_a_plan`), the spy's words already follow it, D41's row records it.
   If he wants them fixed instead: a slice that finds why no minor court is raised with the plans up
   (`tools/_ic4_promotions_wide_2026_11_23.json`; the promotions code), its rule written before any data, the
   thirty-seed gate read again; only then up, with `BASELINE_SERIES` re-pinned from
   `tools/_ic4b_series_arms_2026_11_23.json`'s "+PLAN" arm (history kept by name).
3. **The voice's "nobody guesses" clause (IC4-R1).** **Recommended: count "right on every pair" as met**
   (108 of 108; 263 of 270 in the six-way test) and close IC4-R1 as ruled. If he wants the pass: one systematic
   pass over the three bold men's lines (Ney, Lannes, Murat — a mark only he has, in every line), a fresh draw
   with `tools/_ic4b_voice_key.py`, three fresh readers **as Explore agents** (that type loads no CLAUDE.md),
   the key written first.

**Done when** `tools/defect_census.py --open` lists no IC row but IC2-N1 and IC3-N1, and the STATUS line reads
"ROW IC COMPLETE". Then Session H, the deploy (below), with WS-10, WS-R, PW3-D1, IC2-N1 and IC3-N1 at its head.

**Traps Session 4b met (`SYSTEMS_REFERENCE.md` §236.7 has all nine):** a blind reader briefed as a
general-purpose agent loads CLAUDE.md — use Explore agents; check a question's premise against the data before
the key (Masséna is Bold); grade a measure from the board, never from the man's own labels; the full suite runs
about 25 minutes at 10 workers — commit in the background.

## Row IC, Session 4b — the plan (November 22, 2026) — ✅ BUILT November 23, 2026; its calls answered the same day (Session 4c, above)

**Open in Plan Mode, in plain everyday words. The one decision Session 4 left him is RULED (IC4-D1, the spec's
D41):** asked the same evening whether this session should switch the enemy's war plans on — leave them off /
on as built / on with "still strikes at good odds" (the last not recommended: one test campaign falls to 22
provinces) — he answered **"On, after 20 seeds"**: switch them on, as built, once the twenty wide seeds are
read with them up. (The rule written before Session 4's measure — the enemy's two marshals who follow orders to
the letter, Mack and Buxhowden, act no less often than today — stays missed: about 36 nights in 100 against 48,
because a planned marshal attacks only when one of his written lines says so; Mack sits at Ulm as he did, which
is what makes capturing his orders worth it.)

Read each rule against the code first and say what you found (Session 4's plan carried several the code
contradicted — `SYSTEMS_REFERENCE.md` §235 and the spec's D39 list them).

**Switching them on — the order of work:** build IC-15 and IC4-D3 first (IC4-D3 moves French marshals, so the
seeds are read on the final tree); then flip `war_plans.the_courts_follow_a_plan` (and `tests/_ic4_seams.py`
`IC4_SHIPPED_UP/DOWN`), read the TWENTY wide seeds with the plans up (the deploy gate's promoted-minor clause is a
thirty-seed reading — `tools/_oc_gate_2026_11_18.json`; `tools/_ic4_measure.py` reads ten), take the whole measure
again from a frozen copy (`tools/_ic4_measure.py --surfaces band,ambient,gate,hill --arms 0,ALL`), and re-pin
`BASELINE_SERIES` with its lineage (`tools/_ic4_series_arms.py`: arm `+PLAN` is today's reading of the plans up).
If the twenty seeds break a clause of the deploy gate, leave the seam down, say which clause and why, and put it
to him again (my reading of "after 20 seeds").

**Then build IC-15 (IC4-D2) — what you learn** (the server's store is built: `backend/game_logic/learned.py`,
`tests/test_ic15_what_you_learn.py`; its three strict expected-failures name what is owed):
- Every marshal's nature on every screen — **Bold · Careful · To the letter** (his ruling), with one line of what
  it means: `display_names.NATURE_WORDS`; a `nature` key on every row that names a marshal (never the player-only
  `personality` block — the map tooltip would print "Trust: 0" for an enemy); the Generals page, the Help, the
  battle's `his_temper`, `state_desk`, the lesson's card IV and the map tooltip's "Type:" change to match.
- What France learned, with its age ("learned 2 turns ago", never "changed"), on the enemy marshal's card and the
  war's page (`learned.payload`).
- Captured orders told in the battle's result (`world._orders_taken` is written by the rout and read by nobody;
  `learned.taken_words` has the words, headed in the court's own register).
- The spy: its button and its report say what it now gives and its true price (1 point a turn for three turns).
- The audience window draws his `trial_ask` line (the server sends `proposal.says`).
(The plans go on by his ruling; if the twenty seeds keep them off, say plainly what of this is still worth
building — natures and the audience's line are; the rest reads plans that do not exist.)

**His ruling at the end of Session 4 (November 22, 2026) — IC4-D3, the spec's D40: a marshal given autonomy is
his own commander. Your orders guide him; he takes the initiative and never sits still in a war.** His words,
verbatim, in order: "autonomous generals dont cost ap really thats benefit right" · "if you give them nothing they
shoudl make deciions right" · "they support frienfds because they want to right" · "we want this dynamic fun and
relaistic and thats what would happen correct" · and, answering the question:

> "tihis is for one sgiven autonomous right i mean yeah they are autonomous your word sguide them it should be
> like napoleonic warfare buit no orders and they dont just sit there during war"

Then, correcting my first wording of the row (I had written "never sits still" but kept his choices inside your
task — "a task you give replaces his own aim", "never takes land the task did not name"):

> "oi was syaing they shouldnt sit still because they take initiaitve! is that what you did?" · "like i was
> croitiquing the fact that if they dont do their own thing its really no different then guys you move very turn
> in essance" · "orders shlould beguiding ai that has its own actions and does its own thing you get it"

**The point of the ruling:** a marshal on his own who only carries out the task is a man you move every turn by
another name. He is an AI with its own actions; the task is guidance. It is about the men GIVEN autonomy only —
his cap of November 19 stands, and a marshal with no orders who is not on his own still waits.

What the code does today (read November 22 by four readers, every claim re-checked by a skeptic):
- **his task fences his choice:** each night's act is chosen INSIDE the task (D36's reading; §6.10 "he never takes
  land the task did not name"). Told to take Bohemia, Ney marches from Rhineland to Swabia past a 4,000-man
  Austrian raid standing in French Lorraine beside him, which France sees;
- a finished chase ends his order (`own_order._life`, the pursuit's "destroyed — done") and he waits;
- a take done becomes a hold of the place, and a holder acts only on an enemy in strike reach (`_task_reading`'s
  hold arm; one step out beside the area per order) — a quiet hold is a man sitting;
- four quiet nights with no enemy France sees within two marches make him ASK for work (`_quiet_front`,
  `QUIET_FRONT_ASKS`), and an ask unanswered for three turns stands him down (`ASK_LAPSE`);
- a forced retreat wipes every order, his task included (`combat_executor._apply_forced_retreat_or_break`:
  "forced retreat breaks all orders" — no on-his-own guard);
- he can be set on his own only with one of four tasks (`own_order.TASKS`, `spec_from`); none has no aim;
- R-ACTS (each man does something visible on 7 nights in 10 and stays put under 3) is missed for Davout — visible
  60%, stays put 36% (Session 3, and again in Session 4's re-read,
  `tools/_ic4_side_ic3_sweep_2026_11_22.json`) — accepted then as "his character" (D37).

Build, as recommended (put each choice to him in Plan Mode in plain words, recommendation first):
- **His own commander, every night:** he chooses among ALL his actions — attack, march, take, besiege, chase, go
  to a friend's battle, stand by a friend, dig in, scout — by his nature, his odds, the men beside him and the
  board. The task is a PULL toward your aim, not a fence: a chance beside him (a beatable enemy next to his road,
  a friend under threat, an open enemy province within a march) can win the night by his nature — a bold man
  takes such chances readily, a careful man only at good odds or to cover a friend — and then he turns back
  toward your aim. One thing a night (D7). "Tonight" shows his choice the evening before (D8 kept as "show
  before, never surprise").
- **No task:** "Ney, act on your own" — and a button on his card — sets him on his own with no task (2 actions,
  one of the places): he makes war as he sees fit near where he stands. A task you give later guides him; it
  does not take his initiative away.
- **A task run out, in a war:** a finished chase or a take done leads him on by his nature; a quiet front sends
  him toward the nearest enemy France can see instead of asking; an unanswered ask leaves him at work. At peace,
  today's rules stand.
- **Beaten, he keeps his autonomy:** a forced retreat moves him and breaks a hold's post, but he rallies
  (`recover`) and carries on.
- §6.10 and D36's "inside your task" are replaced by the ruling; the enemy's use of the same rules is read on the
  AI's side (rule 10).
- **The measure, its rules written before any data:** an initiative rule (how often he acts outside the task
  when a chance stands beside him — a bar for bold, one for careful, written before the data); R-ACTS met for
  EVERY man, Davout included; the France band inside 23–28 on the three commanded seeds; R-TOGETHER, R-FRIENDS and
  R-TRUE as recorded; "Tonight" never differs from what a man did.
- **Pins:** `tests/test_ic10_on_his_own.py::TestWhatSession4bOwesHisRuling` — five STRICT expected failures (he
  strikes the raid beside his road; a finished chase; a quiet front; a beaten man; no task); each becomes a plain
  test when built. Two tests pin today's ends and change with it:
  `TestTheLifeTable::test_a_pursuit_ends_when_the_quarry_is_gone` and
  `::test_an_unanswered_ask_ends_the_order_after_three_turns_no_trust_lost` (in a war).

**The voice, read again (IC4-R1):** rounds 4–7 were right on 143 of 144 pairs and 356 of 360 six-way lines,
but every reader still marked two to four pairs "partly guessed" (the bold pair Ney/Lannes, the holding pair
Masséna/Davout). Put the "none guessing" clause to him in plain words first; then, as he rules, read again on a
fresh draw (`docs/audits/ic_client/session4/` — the seeded key procedure; include the hold-proposal lines added
after round 7), three fresh readers, the key written first.

**The read-back of a renewed hold (IC4-N1):** it refuses "already holding here" while Enter gives the order and
charges an action — make the reading the order (`tests/test_ic8_the_line.py::TestICN1TheReadBackOfARenewedHold`,
a strict pin, turns red when fixed).

**The row's close:** §13 on the final tree — `tools/_ic3_measure.py`, `tools/_ic3b_measure.py`, the readings of
the earlier sessions asked once more; press everything in the real client at 1.8 on 5120 × 1377 and at 2.0 on
1600 × 900 before any reader (not pressed in Session 4: the after-battle line with its portrait, the desk row's
hover); ONE review on a frozen copy; the whole suite without the engine lanes once; the records. Done when
`tools/defect_census.py --open` lists no IC row but IC2-N1 and IC3-N1 and the STATUS line reads "ROW IC, SESSION
4b — WHAT YOU LEARN — ROW IC COMPLETE".

**Traps** (`SYSTEMS_REFERENCE.md` §235, the last paragraph): a new campaign's seed starts each set of lines at
its own place; never write a patch through a shell heredoc; a reading card in the lesson's last gates costs a
response the idle player does not have; the words census takes "on his own" by name; the gate's clause 2 is a
thirty-seed reading; copy a measure's rule from the approved plan word for word.

---

*(Below: the previous hand-over, kept for its Session H section. Its "Row IC, Session 4" plan is DONE as far as
the entry above says — do not run it again.)*


> **READ THIS FIRST — the next session is ROW IC's SESSION 4** (the section "## Row IC, Session 4 — the voice, and
> the other side of the hill: the plan, decided" below — the last session of row IC). Then **Session H, the
> deploy** (its section is kept below, with the lines that overrule it). The order is `PRE_DEPLOY_PLAN.md` §2
> (row IC).
>
> Overwritten each time a session hands off. Current hand-over: **November 22, 2026 — ROW IC, SESSION 3b: AN
> ARMY'S TASK ✅ BUILT, COMMITTED AND PUSHED at his word ("code commit and push").** His words: "Session 3b (its
> plan is at the head of docs/NEXT_SESSION_PROMPT.md), code commit and push based opn next session writeups" —
> the plan approved in Plan Mode. Built (`SYSTEMS_REFERENCE.md` §234; `BUG_FIXES.md` §"Row IC, Session 3b"; the
> spec's §15 landing record and D38; `backend/commands/army_task.py` — ONE module: which lines are a task
> (`read`), who commands (`commander`), each man's own line (`build`), the list's rows and its one offer (`rows`,
> `offer`, `dress`), the hooks of the fan-out (`lead_stands`, `after`, `before`, `after_all`), the derived test
> `following`, the followers' night (`follower_reading`, `followers_night` inside `own_order.the_pass`), the
> tidying `settle`; `war_goals.task_for` / `serving` / `release`; `tests/test_ic12_an_armys_task.py`, the driven
> `TestRowIC12AnArmysTask`; the measure `tools/_ic3b_measure.py`): **IC-12, both halves** — an army's task as ONE
> list (its commander on his own, 2 actions; every other man FOLLOWING him, 1 action, taking none of the places
> for men on their own), the army moving as one in the night's pass before the enemy, "take the war goal", a
> changed goal as a list. Five lines of the plan changed at the build, each one line to reverse (D38): follow
> not support; low authority changes nothing; the army moves as one; "attack" stays one battle; followers keep
> following when the task ends. IC3-D1 is closed. The measure met all four rules (R-TRUE 0 differences in 1,390
> nights; R-TOGETHER no follower battle, the commander named on all 1,064 shared nights; the band 26 / 27 / 28
> with no task and 28 / 25 / 28 with one); the blind reading 9 of 9 three times (sure on 3, then 6, then 9);
> the review's ten rows fixed, seven not upheld. Open: five rows, all at Session H's head (WS-10, WS-R, PW3-D1,
> IC2-N1, IC3-N1).
> **Its traps (fresh):** (1) **a plan's line can contradict the code** — Session 3b's "below authority 50 the
> order is not heard" was the Staff's rule, never a named army's: read each rule of the plan against the code in
> Plan Mode and say what you found; (2) a bold follower may OBJECT to following and stops the list behind his
> question — test the list with men who do not, or give with `members=[…]`; (3) the fan-out's `continue` roads
> (a line unread, refused by the state probe, an error) never reach the hook that runs AFTER a line — a rule
> about "the rest" belongs before each of the rest (`army_task.lead_stands`); (4) a mark on a task that names a
> thing (an army, a court) outlives the thing unless every road that ends the thing takes it off (`settle`,
> `war_goals._let_go`); (5) **the order card is itself a registered modal** — "is a window open?" asked while the
> card is up is always yes: ask `dialog_manager.is_any_modal_open_but("order_card")` (a review fix was wrong for
> exactly this, and only the driven walk caught it — re-run the driven class after every client fix); (6) words
> added to a list row are pressed again at his setup: two levers of the reading added two lines and the card
> stood 8 px from the screen's foot — a card on the screen's edge has no spare line; (7) the directive card
> measures a row's words itself — a width a few pixels off shows as a blank line or a card past the screen (it
> now asks the scroll bar); (8) `tests/test_parse_preview.py::TestParity` compares a fixed QUARTER of the golden
> corpus by sorted id — new golden rows move the quarter and can surface an old mismatch; and every new golden
> row is run through the metamorphic variants (a reason tail, the name last) — the ledger stands at 0, so a new
> failure is fixed, not listed; (9) `TestAMutationIsNeverMaskedByStaleBytecode` fails wherever
> `PYTHONDONTWRITEBYTECODE` is set — the shell's, not the tree's; (10) CLAUDE.md stands 6 bytes under its
> 62,000-byte cap: every added word there takes one out; (11) the words census — list every gap in one pass
> (what `_census(_all_prose())` flags, and what `SET_BY_YOU` names that is gone) before patching; (12) GNU tar
> reads `C:` as a host — `tar --force-local -xf`, from inside the folder; a copy of HEAD beside the tree
> (`git archive`) is the quick way to ask "did this pass before my change?"; (13) the measure: `tools/
> _ic3b_measure.py --seeds 30 --turns 20` (≈ 5 min) then `DD_B_STAGE=1 … --band --jobs 4` (≈ 15 min); re-take
> it after any change to the server's logic, the review's fixes too; (14) the full run takes 17 to 20 minutes
> at ten workers — run the suite without the engine lanes once BEFORE the commit (it found five things here).
>
> The hand-over before it: **November 21, 2026 — ROW IC, SESSION 3: ON HIS
> OWN ✅ BUILT, COMMITTED AND PUSHED at his word ("commit and push when done").** His words: "make this engaging
> make the typing really fun for this on make sure ux is good etc", with his direction of November 20 at the plan's
> head (generals set on their own "really do stuff", work together, "help their friends"; orders are "just
> guidance"). Built (`SYSTEMS_REFERENCE.md` §233; `BUG_FIXES.md` §"Row IC, Session 3"; the spec's §15 landing record
> and D37; `backend/game_logic/own_order.py` — the ONE pure reading `read` / `tonight`, the pass `the_pass` FIRST of
> all in `end_turn`, the life table `close_of_turn`; `own_voice.py`; `backend/ai/own_words.py`; the read-back's
> `parse_preview._own_reading`; `tests/test_ic10_on_his_own.py`, `test_ic11_different_men.py`, the driven
> `TestRowIC10OnHisOwn`; the measure `tools/_ic3_measure.py`): **IC-10 and IC-11** — the order
> (`StrategicOrder.own`, a mode the strategic pass skips), the count (1 + the Staff + the new Aides-de-Camp law,
> `requires_law`), giving it by the line with a live read-back in his voice, free questions, "Tonight" on his card,
> the desk and End Turn, the men's own odds and habits, R-TOGETHER, R-FRIENDS at the reinforcement seam, the
> petition's "Give him a front" writing his proposal. **IC-12 (an army's task; "take the war goal") was handed
> on whole to Session 3b** by the plan's decided fork (row IC3-D1). The three follow-ups of Session 2b (IC3-H1 …
> H3) are closed. The measure met R-INERT (26 / 27 / 28), R-BAND, R-TRUE, R-TOGETHER, R-VARIETY; R-ACTS 4 of 5
> (Davout 60%, accepted as his character); the blind reading 18/18 twice; the review's 23 rows fixed — its P1, a
> hand order that ended his task in silence, now leaves the task standing. Open: IC3-D1 (Session 3b) and IC3-N1
> (Session H's head, three older-screen words, a strict-xfail pin).
> **Its traps (fresh):** (1) **the executor's strategic override** (Phase 5.2-C: attack, move, defend, fortify,
> drill, retreat by hand) sets ANY standing order aside — a new mode of the standing order must be taught to it,
> or a hand order ends it in silence (IC3-V1); (2) a record that counts from a tick must set the tick when the
> thing it counts begins — a new order — or an earlier order's battles read as last night's (IC3-V5); (3) the
> screens' "Tonight" is cached on `own_order._board_key` — whatever `read` consults must be in that key
> (`last_ordered_turn` and `reinforced_this_turn` were added late); (4) `world.get_visible_enemies_in_region`
> returns ROWS, not marshals — read the player's sight through `ground._visible_foes`; (5) the words census teaches
> "on his own" BY NAME: to regenerate its `SET_BY_YOU` table, blank it, ask `_census(_all_prose())` what it flags
> and write each flagged string back with its reason (a new file needs a reason line, or the regeneration
> stops); (6) `end_turn` stands at 494 of its 499 lines — a new step goes in a module helper beside
> `_their_own_night`; (7) the measure: `DD_B_STAGE=1 tools/_ic3_measure.py --jobs 4` (≈ 3½ min) and `--band`
> (≈ 15 min); an arm that changes how often a man ASKS moves R-VARIETY's raw repeat count — the measure counts
> asks apart, as not his choice; (8) the driven walk's actions counter reads "" while the read-back is drawn —
> read the command line's text instead; (9) Bash heredocs STILL mangle `\'` and `\n` in a Python patch (it bit
> again) — write every script with the Write tool; (10) a review lane's report can arrive after the others —
> wait for every lane before the records; (11) the full run takes 17 to 20 minutes at ten workers.
>
> The hand-over before it: **November 20, 2026 — ROW IC, SESSION 2b: THE
> TASK TO PROVE HIMSELF ✅ BUILT AND COMMITTED, and PUSHED November 21 at his word ("Push it").** His words in its Plan Mode:
> "its good but he shouldnt take orders if its low trust and he does it for x turns then maybe you get control
> unless hes on a roll etc. also make sure when you give genmrals autonomy they really do stuff and iunteract
> withe achother and even help their friends your strategoic suggestions are just guidance for ai" — and his two
> answers, "No call-back" and "He presses on". Built (`SYSTEMS_REFERENCE.md` §232; `BUG_FIXES.md` §"Row IC,
> Session 2b"; `backend/game_logic/trial.py`; `tests/test_autonomy.py` rewritten, `tests/test_ic9b_the_trial.py`;
> the driven `TestRowIC9bTheTaskToProveHimself` and `TestRowIC9bTheAudienceAtTheCompactView`): the audience's arm
> **"Give him a task to prove himself"** where "Grant Autonomy" stood — his own proposal by nature, said in full
> on the window, given free; **no orders at all until it ends, and no call-back**; three turns, **one more for
> each last turn ended on a victory, six at most**; today's rewards by what he did; old saves settled on
> loading; the words census. **Deleted in the same commit:** `TurnManager._process_autonomous_marshals`,
> `_end_autonomy`, every reader, the six autonomy fields — no French marshal is ever moved by the enemy's
> decision logic. IC2-D1 is closed. **The second sentence of his words is Session 3's subject** and heads its
> plan below.
> **Its traps (fresh):** (1) **an order with NO NAME on it** ("retreat", "attack", "scout X", "bombard X",
> "attack <enemy>") is routed to the man it picks BELOW the executor's refusal, which reads the name — a rule
> that closes a man to orders must also be taught to the five pickers (`executor._MARSHAL_LESS_TYPES`); the
> review found it, and a typed "retreat" had walked a man on his task off it; (2) every `CAMPAIGN_LOG_TYPES`
> count pin keeps the WHOLE chain of earlier "flipped consciously" rationales on its line — a flip PREPENDS,
> never replaces (two censuses catch it only in the full run); (3) `tools/playtest_scripts/commanded_provoke40.json`
> carries its own policy `"redemption": "dismiss"` — pass `--answer trial` to `tools/_ic2b_measure.py`; (4) the
> suite's `/new_game` boots bare Europe: a served-campaign test seats its own marshals; (5) the audience's debug
> arm is on the `debug` road (`{"action": "debug", "target": "audience <marshal>"}`), never `cheat`; (6) blind
> readers doubt a greyed button — where the screen says "he takes no orders", take the control away; (7) a
> window that gains long text must be pressed at the compact view too (Interface Scale 2.0 on 1600 x 900): the
> audience ran 77 px past the screen there while it fitted at his setup; (8) `end_turn` stands at 493 of its 499
> lines — a new step goes in a helper; (9) the NPC-2 census wants `clear_order_bound_interrupt` within six
> lines before or twenty after any `strategic_order = None`; (10) a wording sweep can move another feature's
> driven pins ("on his own order" → "by his own order" moved the directives') — run the engine lane after one;
> (11) a status line must read the thing that will RUN, never a copy of it (`trial.announced_take`); (12) a
> multi-file patcher that stops at its first mismatch leaves the earlier files written — re-run only what is
> left; (13) shell heredocs still mangle backslashes: write every script with the Write tool; (14) the top
> bar's keys ("G") are typed INTO the command line when it has the focus — the instrument presses the button
> (`click Generals (G)`); (15) the full run takes 17 to
> 20 minutes at ten workers, and two older tests that time the real client can stop it on a busy machine —
> the hook stopped this commit once on them (the head of Session 3's plan below).
>
> The hand-over before it: **November 20, 2026 — ROW IC, SESSION 2: BUTTONS
> FOR ORDERS, THE LINE FOR TASKS, EXACT ORDERS ✅ BUILT AND COMMITTED, and PUSHED November 20 at his word ("Push
> it").** His
> words: "make sure buttons exist for simpler things but typing is used for missions and excepts a wide array if
> things". Built (`SYSTEMS_REFERENCE.md` §231; `BUG_FIXES.md` §"Row IC, Session 2"; `tests/test_ic7_the_buttons.py`,
> `test_ic8_the_line.py`, `test_ic9_exact_orders.py`; the driven `TestRowIC7TheButtons`): **the buttons** — one
> client table `SIMPLE_ORDER_BUTTONS` (`scripts/simple_orders.gd`), the card's second row (Stand here · Stay put ·
> Posture · Give him a task…), the enemy card's other choices (Chase him, Bombard, Charge him, Attack held back), a
> march's "then", the province's "Look at it", the group's Attack… / Support… / Fall back… / Garrison…; **the line
> for tasks** — the word table (`backend/ai/word_table.py` → generated `task_words.py` / `task_words.gd`), the
> read-back's rows (Taken · Not taken · He says · Enter sends), the typed gate (`typed: true`), what the line
> refuses (`task_line.py`), the ready tasks (`GET /task_presets`); **exact orders** — `StrategicOrder.if_thens`
> (`backend/commands/if_thens.py`: eight ifs, five thens, three lines for a literal man and one on a hold for the
> others). Ten rows closed (UI6-X70, X73, X74, X75, WS-12 with GRD-33, WS-14, IC-V1 … IC-V4). **NOT built: the
> trust crisis's "Grant Autonomy" replaced by a task to prove himself** — the plan's decided fork was taken at the
> checkpoint; it is Session 2b (row IC2-D1, two strict-xfail pins). *(✅ Built the same day — the hand-over above.)*
> **Its traps (fresh):** (1) a harness's client hides the reading under the command line (`UiSettings.get_readback`
> defaults to off under a harness) — a walk that means to read it sets `DD_B_READBACK=1`; (2) the general's card
> stands on its BOTTOM edge: whatever makes it taller lifts every row above the new one — add rows above what was
> pressed, or in the hint's place; (3) the order card's headline is ONE clipped line, and an autowrap Label in it
> made the card 1,400 px tall (a container reads a wrapping label at width 0) — long words go in the terms, which
> wrap; (4) a standing order's mark on the map is pressed with the instrument's `click_mark <Marshal>` (pieces,
> labels and the near-grab take the click almost everywhere else); (5) the map MOVES when a card opens — read every
> place off the state, never a remembered pixel; (6) the attack's twenty stages are read from `_execute_attack`'s
> source by a dozen tests — a new step goes INSIDE a stage, never around the loop; (7) a new marshal-order word
> must bind to a NAME (the metamorphic ratchet), and `python -m tools.gen_task_words` then
> `python -m tools.gen_routed_order_words` after any change to the word table; (8) the ledger's row tag is
> `⟨SF step=… ⟩` (U+27E8 / U+27E9), not the brackets it looks like; (9) Bash heredocs mangle apostrophes and
> backslashes — write files with the Write tool; (10) the broad suite's output is block-buffered: its file looks
> stalled for minutes, the run is not.
>
> The hand-over before it: **November 20, 2026 — ROW IC, THE REVIEW OF
> "ON HIS OWN": THE DESIGN'S VERSION 6 ✅ WRITTEN, COMMITTED AND PUSHED at his word ("commit and push these
> with it").** His words: "review the new autonomous generla conmcept assure low authority autonomy isnt in
> conflict even removing it if needed and make sure buttons exist for simpler things but typing is used for
> missions and excepts a wide array if things and also if army has differner personalities they arent all doing
> same thing every turn etc full reveiw and u[pdates". The plan approved in Plan Mode. **No game code changed**:
> the design (`docs/INDEPENDENT_COMMAND_SPEC.md` version 6 — §1.1 his three rulings, §1.3 what the code showed,
> §6.7 how the men differ, §6.11 autonomy you grant, §8 buttons and typed tasks, §9.1 an army's task, §15 the
> re-cut build, §16 D24–D31, §19.4 how the review ran), the ledger of every finding
> (`docs/audits/ic_focus_groups/round4_review_ledger.md`), four defects filed with strict-xfail pins
> (`BUG_FIXES.md` §"Row IC — the review of 'on his own'": IC-V1 a one-word condition dropped in silence, IC-V2 the
> read-back shows no condition, IC-V3 a man in the trust crisis's three turns can fight twice in one end of turn,
> IC-V4 the missing buttons; `tests/test_ic_review_pins.py`), seven typed-road rows moved from Session H's head to
> IC-8 (UI6-X70, X73, X74, X75, WS-12 with GRD-33, WS-14), row IC homed in `PRE_DEPLOY_PLAN.md` §2 (the plan-homes
> pin taught `IC-7` … `IC-15`), and the six stale "not pushed" record lines corrected. **What version 6 rules:**
> the trust crisis's "Grant Autonomy" (three turns on the enemy's AI) is REMOVED by his consent and replaced by a
> task to prove himself under exact orders with today's rewards; every simple order is a button; a task is a typed
> sentence (the line opens filled with his proposal, chips write into it, a wide word table, a four-row read-back);
> men differ in seven ways with no dice (a seeded "day's nerve" only if R-VARIETY is missed); an army's task puts
> its commander on his own and the rest in support.
> **Its traps (fresh):** (1) a quoted CAPITAL closing word in a ledger row (ACCEPTED, RETIRED, RE-HOMED, NOT TAKEN,
> RULED …) makes `tools/defect_census.py` read an OPEN row as disposed or closed — quote in lower case; (2) a row
> naming an id beside a closing word earns that id the census's "*" (informational; no test reads it); (3) the
> review workflow failed on its last line (a variable named `P4`, returned as `p4`) — its resume RE-RAN the
> panels, which turned out useful (two independent samples) but cost tokens; check a script's return names; (4)
> `.venv` reads of the 1805 board need `SOVEREIGN_SCENARIO`/`SOVEREIGN_MAP`/`SOVEREIGN_SMOKE_START` popped (the
> suite pins `none`); (5) a `cd` inside a Bash call moves the session's working directory — use absolute paths.
>
> The hand-over before it: **November 19, 2026 — ROW IC, THE SECOND
> COMMIT: DIRECTIVES ✅ BUILT AND COMMITTED, and PUSHED November 20 at his word, "Push it" (the desk and row PW
> part 3 before it were pushed November 19 at his word, "Push both").** His
> rulings in Plan Mode: "One list for all", "Yes, named armies", "Desk, then directives". Built
> (`SYSTEMS_REFERENCE.md` §230; `BUG_FIXES.md` §IC directives — none open; `tests/test_ic4_the_directive.py`,
> `test_ic5_named_armies.py`, `test_ic6_the_war_goal.py`; the driven `TestRowICDirectives`): **the directive**
> (`backend/commands/directive.py` — `address`, `quote`, `stale`, `give`; `/command` with `list_first` = the ask,
> `members` + `expect_ap` = the give, refused free and drawn again when it no longer holds, a man charged more
> than his row putting the board back; `GET /directive_quote`; one Take-back unit); **named armies**
> (`world.armies`, the free action `army`, the chip, "Army of Italy, hold"); **the war goal** (`world.war_goals`,
> the free action `set_war_goal`, THE WAR line's "your war goal", the gold ring, the TO DECIDE row that opens the
> march as one list). **A typed list of names now orders every man named** (ruling 1 — the seam
> `directive.a_named_list_is_one_directive`; the relay's rule is pinned with it down). **Its four blind readings**
> (`docs/audits/ic_client/directives/README.md`): 21/21, 28/30 (NOT met — "see the list" read as the roster;
> built out), 15/15, 12/12 — twelve fresh readers; sixteen levers built from what they said confused them. **Its
> review:** see the ledger. **Inert where unused:** the byte-identity series and the France band reproduce.
> **The directives' traps (fresh):** (1) every `/command` the client sends carries `list_first` — a test or tool
> that posts without it has the order carried out at once, with no list (scripts, the band and the series do), so the client's road and the
> scripts' road differ for lines to several; read `main._directive_road`'s docstring; (2) a group stopped by a
> question pops the list's prices off the stash (the men who wait go on later at their own price): anything
> built after the run must read the prices kept before it (`group_orders._carry_out`'s `shown_prices`); (3) the
> order card is a CanvasLayer — a reader of its `visible` must read it by name (`card.get("visible")`), not as a
> CanvasItem; (4) the card's room is reckoned from UNDER the top bar — two edges of the whole height is 26 px too
> much at 765; (5) a card that opens on a placeholder and fills grows under the eye: open once, when the data
> lands, and show the placeholder only after a delay; (6) the map's draw pass may now step a displaced name BELOW
> a mark (`map_label_layer._nudge_clear(…, allow_down)`); the layout pass never does; (7) blind readers take the
> question's words as literally as the screen's — "every corps of the Army of Italy" drew hedges about the other
> six marshals; and a hint's first sentence primes every answer after it; (8) the Bash tool mangles heredocs
> with backslashes or quotes — write scripts with the Write tool and run them alone (it bit twice again).
>
> The hand-over before it: **November 19, 2026 — ROW IC, THE DESK ✅ BUILT AND COMMITTED, and PUSHED November 19
> at his word ("Push both")** (`SYSTEMS_REFERENCE.md` §229; `BUG_FIXES.md` §IC — 31 rows, none open): the `desk`
> key (THE PEACE, THE WAR, TO DECIDE), what a seen enemy can reach, the card at the map's corner, the list when
> End Turn stops, the danger mark, the menu's steer to the School of War. Its traps are kept in §229 and in its
> landing record (`docs/INDEPENDENT_COMMAND_SPEC.md` §15).
>
> The hand-over before it: **November 19, 2026 — ROW PW PART 3, "THE
> FINISHING PASS" ✅ BUILT AND COMMITTED (on his word; pushed November 19 at his word, "Push both").** His words: "fix these the general
> game ux and perhaps animate pieces moving and make sure the game isnt clunky or wierd to play … dont ask me
> questions use reason", then "sound when they move too think of a human playing game, also evaluate the
> utility of the parser and typed commands". Built (`SYSTEMS_REFERENCE.md` §228; `BUG_FIXES.md` §PW part 3;
> `tests/test_pw3_the_finishing_pass.py`; the driven `TestRowPW3TheFinishingPass`): **PW2-D1 CLOSED** (no
> price says "AP" — `display_names.actions_words`); **the take-back** (`backend/commands/take_back.py`,
> `POST /undo`, the Take back chip, Ctrl+Z, the typed `undo`); **the march** (a piece walks its road, a trail,
> the order's own cue for the walk's length, a halt); one flash; words beside every counter; trust and
> authority said; Talleyrand's plain line and a table that adds up; **the map's key** (`map_key.gd`, K); the
> empty command line's ideas; Esc sets a letter aside. **One row open and owned — PW3-D1** (the Cabinet's
> first page seats two courts above a scroll at 1.8: its courts in columns; strict-xfail
> `TestPW3D1TheCabinetsCourtListHasRoom`). Recommended, not built: the typed "who threatens me?".
> **Its blind reading** (`docs/audits/pw_client/README.md`, part 3): reading 5 NOT MET (what "Admin" buys and
> which arm each levy is; "+828"'s period; the port's mark read as a stopwatch), each fixed, reading 6 with three
> new readers MET, 18 of 18; the readers' still-unclear list there is the next UX pass's worklist (what
> Authority and Threat measure on the bar; the idle dot; "Scale + −"; "100%" on the card).
> the full test suite passes on the final build.
>
> **Part 3's traps (fresh):** a new `class_name` needs the engine's class cache (`--import`) — load a new
> script by path; a two-line lambda inside a call does not parse; a panel standing on the map needs its own
> CanvasLayer (the map's names draw over layer 0); `clickshots <x> <y> [n] [gap_ms]` on the instrument takes
> frames WHILE the board moves; STATUS, the Q4 archive and CLAUDE.md are MIXED or LF line endings — patch on
> bytes and match each anchor as it stands; the suite ran slowly beside a windowed instrument — stop the
> instrument before the suite; `tests/test_s14f…::TestS14EX155` is the census of the reply envelope's keys
> (a new key on `build_base_response` joins it).
>
> The hand-over before it: **November 18, 2026 — ROW PW "PLAIN WORDS",
> BOTH PARTS ✅ LANDED (two commits, each through the hook and pushed at the user's word, "commit and push
> everything when you are done"; his ruling "Keep going — all screens").** **Part 2** (`SYSTEMS_REFERENCE.md`
> §227.10–§227.14; `BUG_FIXES.md` §PW part 2 — 40 rows, ONE open and owned, PW2-D1): the enemy's moves played
> on the map before the report (his "can we show the pieces moving or something better?"), a typed line that
> forgives a slipped key (GRD-16 built with it: "did you mean Ney?"), and plain words on the rest of the
> screens (the Cabinet, the peace table's faces, a marshal's objection, a letter's IN SHORT, the battle's
> dice). Its review: nineteen findings, sixteen fixed. Its blind reading met the bar on the final tree, 18 of
> 18 (`docs/audits/pw_client/README.md`). **PW2-D1 heads Session H:** no price a player acts on says "AP" —
> every tag reads "N actions" (251 pins in 81 test files; the strict-xfail `TestPW2D1NoPriceTagSaysAP`).
> **Part 1** —
> the user's FIRST playtest (thirteen turns: "everything feels convoluted and opaque and disconnected") and
> the fixes of everything he reported: the sounds that would not stop, generals easier to click and sent on
> one click (a move next door costs 1 action), the order that TAKES a province a corps stands in, the turn's
> report that opens on what changed for the player, the battle and the peace table in everyday words, the
> dial that never gives his land unasked, the forecast that says what the peace will do, windows that stand
> still at his own setup (Interface Scale 1.8 on 5120 x 1377). Rules `SYSTEMS_REFERENCE.md` §227; ledger
> `BUG_FIXES.md` §PW (54 rows, 0 open); pins `tests/test_pw_plain_words.py`; the blind reading and what
> its readers still found unclear `docs/audits/pw_client/README.md`; **CLAUDE.md golden rule 11 — plain
> words — is now standing law** (read `memory/feedback_first_playtest_ux_is_key.md`). Then Session H,
> below — its head gains PW2-D1 and loses GRD-16 (built).
>
> The hand-over before it: **November 18, 2026 — ROW OC "THE RULINGS
> BUILT" ✅ LANDED (committed and pushed at the user's word, "commit and push")** (the rules and the measure
> `SYSTEMS_REFERENCE.md` §226; the ledger `BUG_FIXES.md` §OC; the rulings
> `docs/audits/OPEN_CALLS_RULED_2026_11_17.md` §5; the seams `tests/_oc_seams.py`; the pins
> `tests/test_oc_the_rulings_to_build.py`).
> **What landed:** the four slices the November 17 rulings homed before the deploy — **the courts' purse**
> (an AI court buys a law only once it uses what the law gives; a court at war saves for its General Staff
> against the price and one turn of upkeep, and holds its discretionary gold while the Staff is within reach;
> every cheap purchase keeps a turn of upkeep; a court keeps its doctrine cure's authority in hand), **the
> Emperor's purse** (the mercy turn after a deficit pays no arrears down — deficit, solvent, solvent deserts
> at turn 11; a restless interior costs 75 a province, capped at 250), **the Strangulation's letter** (a
> Britain whose ports the System closes and whose war-weariness has passed 80 writes for an armistice with no
> contact) and **golden rule 1** (the ground's scaling of a reckless cavalryman's dash read in
> `Marshal.get_attack_modifier` alone; the coordination magnitudes named on the marshal). The deploy gate is
> MET on the final tree (band 26 / 27 / 28, story classes 10, the roster in three readings, no annexation
> outside aim), its clause 2 — a minor raised by promotion — read on thirty ambient seeds by the user's ruling
> (`DYNAMISM_SPEC.md` §7): two campaigns in thirty raise one, with row OC as without it.
> **Open with the user: NONE.** What stays the user's is an act, not a call: **the certificate is a purchase**
> (a payment the user makes), and the walk is the user's own.

**FIRST — in this order:**

0. `git log`: row IC's Session 3 is ONE commit (on his own — IC-10, IC-11), pushed at his word; before it
   Session 2b (`e3f8cf26`, pushed November 21, "Push it"), Session 2 (`cc7dc22b`), the review of "on his own"
   (`a2518541`), directives and the desk — each through the hook. Read `STATUS.md` ▶ NEXT UP first, then the
   spec's §9.1 (an army's task), §15 (its table "Session 3b") and `SYSTEMS_REFERENCE.md` §230 (directives) and
   §233 (on his own).
1. **ROW IC, SESSION 3b** — the section "## Row IC, Session 3b — an army's task: the plan, decided" below. Plan
   Mode first (the user's standing rule); the plan's forks are decided there, so the Plan-Mode draft is that plan
   made concrete against the code as it then stands.
2. **Then row IC's Session 4** (the spec's §15: the voice, and the other side of the hill), its own Plan-Mode
   session.
3. **Then SESSION H — S15 THE DEPLOY** (the section below; read first `PRE_DEPLOY_PLAN.md` §2 S15 and
   `DYNAMISM_SPEC.md` §7). Its head's open rows — each a defect with a strict-xfail pin, none a call:
   **WS-10** (the war room keeps the bare digits; a docked ledger's tabs move to Alt+1–8 and its lead line says
   so — `TestWS10TwoSurfacesClaimTheBareDigits`), **WS-R** (the readers' unconfirmed finds), **PW3-D1** (row PW
   part 3: the Cabinet's first page seats its courts in columns — `TestPW3D1TheCabinetsCourtListHasRoom`), **IC2-N1** (row IC's
   Session 2: at his setup the command line shows about twenty characters of a typed task — the strict-xfail driven
   pin `TestRowIC7TheButtons::test_the_command_line_shows_the_task_being_typed`), **IC3-N1** (row IC's Session 3:
   "actions" never explained where they are counted, the dashed chips not known to be buttons, "titled provinces"
   unexplained — the strict-xfail pin `TestWhatTheSecondReadingSaidOfTheOlderScreens::test_n1_…`); **moved
   November 20, 2026 to row IC's IC-8 and ✅ FIXED there, in Session 2** (the read-back of typed tasks depends on them): **WS-12 with GRD-33** (the
   live model's number moves nothing — `TestWS12AModelsNumberMovesAMarshal`, `TestSessionHsHead::test_grd33_…`),
   **WS-14** (the readback's standing question) and **UI6-X70, X73, X74, X75** (the typed order road's compound
   subjects; GRD-16, "Did you mean Ney?", was BUILT by row PW part 2); and — CLOSED by row
   PW part 3, kept here as the record — **PW2-D1** (row PW part 2:
   no price a player acts on says "AP" — every tag on a chip, a button and a message reads "N actions",
   "1 action" or "free", its 251 pins re-seated and the chips re-read for fit at 1.0, 1.5, 1.8 and 2.0;
   `TestPW2D1NoPriceTagSaysAP`). `tools/defect_census.py --open` lists them; the release waits for 0 open
   defect rows.

**What rows BA and OC change in Session H's brief below** (the brief is kept as it stood; these lines overrule
it where they differ):

- **Row BA has no open row.** BA1-X4, BA1-X8, BA2-X6, BA2-X16, BA5-X15, BA5-X16 and BA5-X17 are closed, and
  so are WS-13 and WS-15 (the weak-spot review's two battle-pipeline rows). The head is the list in step 1.
- **The gate's record files — read each clause against row OC's** (`tools/_oc_*_2026_11_18.json`; the tool
  `tools/_oc_measure.py`): the probe `tools/_oc_probe_2026_11_18.json` (arm 0 identical to `9c5228a5` on every
  key); the band `tools/_oc_band_2026_11_18.json` (ALL 26 / 27 / 28; the STAFF arm's CMD-M 20 is the ladder's
  one breach, reported in §226.2); the day's sweeps `_oc_sweep_0_` (72 of 72 equal the commit before) and
  `_oc_sweep_all_`; the ambient ten `tools/_dy_signature_oc_all_2026_11_18.json` and
  `tools/_oc_all_census_2026_11_18.json`; the harness `tools/_oc_chain_d_2026_11_18.json`; the series
  `tools/_oc_series_arms_final.json`; the purse `_oc_purse_0_` / `_oc_purse_all_`, T8 `_oc_t8_0_` / `_oc_t8_all_`
  and the sea arms `_oc_sea_`; **the gate `tools/_oc_gate_2026_11_18.json`**, its clause 2 read on thirty ambient
  seeds (`tools/_oc_promotions_wide_2026_11_18.json`; the user's ruling, `DYNAMISM_SPEC.md` §7). BA-6's records
  (`tools/_ba6_*_2026_11_17.json`) stand as the game before row OC. Row OC changed no `.gd`: the client's
  records are BA-6's — `docs/audits/ba1_client/walk_record.json` (the walk of record) and
  `docs/audits/ba6_mode_c_2026_11_17/` (the live boards); the DD-1 sign-ability records
  `docs/audits/dd1/sign_ability_*.json` are re-taken on row OC's final tree.
- **The user's walk** is also the first look at BA-6 and the court: the survey plates under every table (plains, forest, hills, mountains, a town, a river crossing — never mirrored); the day's taller panel and its three-line cards, the free words' stakes, "+N more", the dice's luck line, the legend; and the Generals screen's court — the order of precedence, each marshal's bonds with their causes, a title in the Emperor's gift and its price, a claim, an account after a joint defeat. Row OC adds no screen: what the walk may meet is the courts' purses (an AI court buying fewer laws and reaching its Staff) and, in a war with a strangled Britain, an armistice letter with Talleyrand's line on the System.

**Row OC's traps (fresh; `SYSTEMS_REFERENCE.md` §226.3 has them in full):** a purchase rung's sibling is the
rung that saves for it (the save's reach was found on Russia's trace, not by a grep); a done-when about the
close is read to its cause (GRD-21's two misses are wars, not purchases); a wider sample is not a lower bar,
but it is an easier one — say both in the record; never edit a chain script while its chain runs (bash reads
it as it goes) — queue a second short chain.

**BA-6's traps (`SYSTEMS_REFERENCE.md` §225 has them in full):** a probe must hold its seams before the world is built (BA6-X7); count what a played court does before believing a rule lives — `tools/_ba6_court_count.py` found the Auerstedt rule deaf for France; a row built after the final chain goes LAST on the ladder, so only its arm and ALL are re-taken; when the world-line moves, run the full suite before the frozen pass (the treaty fuzzer's seed re-timed onto two latent defects, BA6-X5 and X6) and re-take the DD-1 sign-ability records (its pin compares a live run with them); a decorator keeps a CODE-2a driver a driver; a review row not upheld reads "REFUTED — not upheld" or the census counts it open; a frozen copy leaves `docs/audits/` out; never chain two heredocs with `||` (the shell ran the second script's lines as commands and hung — write patches with the Write tool); commit with `env -u PYTHONDONTWRITEBYTECODE`.

**The standing rules** (unchanged): commit on master through the pre-commit hook only when the user asks;
never `--no-verify`; no branches, no worktrees, no stash; nothing pushed unless asked; no player-facing cut or
deferral without the user's word; the model never moves a number; subagents run on Sonnet or Haiku; play
every new rule out before the long measure; one commit and one review a session. If it will not fit, stop and
say what is built and what is not.

---

## Row IC, Session 4 — the voice, and the other side of the hill: the plan, decided (November 22, 2026)

**What it is.** The last session of row IC (the spec's §10, §11 and §13; §15's table "Session 4": IC-13, IC-14,
IC-15). Sessions 1–3b built the player's side — the desk, directives, buttons and typed tasks, the task to prove
himself, a man on his own, an army's task. This builds how the marshals SOUND, how the enemy PLANS, and what the
player LEARNS of it; then it closes the row. Open in Plan Mode, and **read §10, §11 and §13 against the code
first** (Session 3b's plan carried a rule the code contradicted): say in the plan what you found.

1. **IC-13 — the voice** (§11): the new lines, "said lately" (no line twice in a man's last three), the portrait,
   `docs/MARSHAL_VOICE_BIBLE.md`, rule 11's wording on every new line, the lesson's two cards, the two first-open
   lines. The lines are AUTHORED, never generated (golden rule 6); a line states no number the screen does not.
   Start from `backend/game_logic/own_voice.py` (Session 3's answers) and `first_open.py`.
2. **IC-14 — war plans** (§10): each court at war draws a plan; an enemy marshal who follows orders to the letter
   is under exact orders with ONE master (`commands/if_thens.py` — the same if-thens the player's literal men
   take, golden rule 5); every enemy if-then reads its OWN nation's sight (a fog census pin for each). The
   enemy's per-man mood (§10.6) changes the old game: it is built as an ARM and measured.
3. **IC-15 — what you learn**: natures public; the spy's report; captured orders; the hunt, as an arm; the closing
   measure of the row (every rule of §13 on the final tree) and its readings; the records.

**The measure** (rules written before any data): R-INERT — with the war plans' seam down and nobody on his own
the France band reads 26 / 27 / 28; with the war plans up, the band on the three commanded seeds stays inside
23–28 and the ambient measures of `PLAYTESTING.md` hold; the mood arm and the hunt arm are each read on the same
seeds and REPORTED; every rule of §13 is read on the final tree and the report says which, if any, was not met.

**The reading** (three fresh readers, the key written first, at his setup — and a NEW panel after every change):
"Here are two lines with no names — which marshal said which, and what told you?" · "What do you know of the
enemy's plan, and how did you come to know it?" · "The report says Mack follows orders to the letter. What does
that tell you he will do?"

**Forks, decided now** (each one line to reverse): *the enemy's per-man mood* → ships OFF, an arm measured and
reported, adopted only with the user's word (the spec's §19: "it changes the old game"); *the hunt* → the same;
*a voice line and a screen disagree* → the screen's number stands and the line is rewritten; *an enemy if-then
would read what its nation cannot see* → it is not written (the fog pin fails the build); *the session cannot
hold all three slices at the standard* → IC-13 and IC-14 land whole, and IC-15's spy's report, captured orders
and hunt go to a Session 4b with the closing measure — nothing half-built, said plainly.

**Done when:** no line repeats inside a man's last three and three readers tell two marshals apart from their
lines alone; each court at war draws a plan and a planned literal marshal has one master; nothing is shown that
was not learned; every rule of §13 is met on the final tree or the report says which was not;
`tools/defect_census.py --open` lists no IC row but IC2-N1 and IC3-N1 (Session H's). STATUS line: *"ROW IC,
SESSION 4 — THE VOICE AND THE OTHER SIDE OF THE HILL — ROW IC COMPLETE"*. Then Session H, the deploy.

**The way of working** (unchanged, and it held again): Plan Mode first; tests beside the code; press it in the
real client at his setup (Interface Scale 1.8 on 5120 × 1377) and the compact view (2.0 on 1600 × 900) BEFORE
any reader; the measure with its rules written first; the blind reading with its key written first; ONE review
on a frozen copy outside the repository, every finding checked against the code; the suite without the engine
lanes once before the commit; the records; one commit through the hook.

---

## Row IC, Session 3b — an army's task: the plan, decided (November 21, 2026) — ✅ BUILT November 22, 2026 (five of its lines changed at the build — `SYSTEMS_REFERENCE.md` §234.7)

**What it is.** The half of Session 3 its plan's fork handed on whole (row IC3-D1; the spec's §9.1 and §15 table
"Session 3b"). Session 3 built the man on his own; this builds the ARMY on its own and the war goal's task, on the
same reading, the same pass and the same directive card. **The user's direction of November 20 stands over it**:
generals on their own "really do stuff", work together, "help their friends"; the order is guidance.

1. **An army's task** (§9.1): "Army of Italy, take Swabia" (and "…, hold …", "…, chase …") → ONE list on the
   directive card (`directive.quote` → `order_confirm_card`), nothing spent before Give: its **commander** set on
   his own with the task (the army's named commander, `armies.py`; else the senior of its men who may be set —
   `own_order.why_not`); every other man **set to Support him** by today's standing SUPPORT order (1 action each,
   not counted against "on their own"), each row his part — a literal man's row his exact line; a man already on
   his own "not included — on his own: <his task>"; the count full → the list says so and offers to stand down the
   lowest-ranked man on his own; below authority 50 the Staff's order to several is not heard and the list says so
   before Give (read how §230's directive gate treats authority first). One Take-back unit.
2. **"Take the war goal"** — "Ney, take the war goal" (and the army's form) sets him on his own with a take toward
   the war's goal (`war_goals.py`); when the goal changes, every man serving it is turned — the change is a list
   too, 1 action each, said before Give; a goal reached → the task becomes a hold, as a take done does.
3. **Typing and the read-back:** the word table (`word_table.py` → `python -m tools.gen_task_words`, then
   `python -m tools.gen_routed_order_words`) learns "the war goal"; the read-back's head names the list ("Army of
   Italy · on its own: take Swabia · 6 actions") and the first night of the commander and of each supporter, as
   `own_order.reading_of_parse` does for one man; a golden-corpus row per form.
4. **The desk and the card:** the army's chip says "on its own"; the desk's ON THEIR OWN line counts the
   commander once; his card says "commands the Army of Italy on its own".

**The measure** (rules written before any data): R-INERT (the band 26 / 27 / 28 with no army's task); on 30
seeds × 20 turns with one army's task — R-TRUE (Tonight equals every act, commander and supporters), R-TOGETHER
(never two separate attacks; the supporters' lines name the commander on at least half of the shared nights);
the band with an army's task on the three commanded seeds inside 23–28.

**The reading** (three fresh readers, the key written first, at his setup): "You type 'Army of Italy, take
Swabia'. Who goes on his own, and what do the others do?" · "What does it cost?" · "You change the war goal. What
happens to Ney?"

**Forks, decided now** (each one line to reverse): *a supporter cannot reach the commander* → his row says so and
he is left out (he is not charged); *the commander is literal, or below trust 30* → the next who may be set
commands, and the list says why; *the war goal is a province no man can reach* → "take the war goal" is refused
free, with why; *the session cannot hold both halves at the standard* → the army's task lands whole and the war
goal's task goes to its own session — nothing half-built.

**Done when:** an army's task is one list with its commander on his own and the rest supporting; the war goal's
task follows a changed goal at its price; the census passes; `tools/defect_census.py --open` lists no IC row but
IC2-N1 and IC3-N1 (Session H's). STATUS line: *"ROW IC, SESSION 3b — AN ARMY'S TASK"*. Then Session 4 (the voice,
and the other side of the hill).

---

## Row IC, Session 3 — on his own: the plan, decided (November 20, 2026) — ✅ BUILT November 21, 2026, less IC-12 (Session 3b, above)

**The user's direction heads this session** (Session 2b's Plan Mode, November 20, 2026 — his words):

> "also make sure when you give genmrals autonomy they really do stuff and iunteract withe achother and even help
> their friends your strategoic suggestions are just guidance for ai"

Read as four rules, each built INTO the slices below and three of them measured by a rule written before any data
(`docs/INDEPENDENT_COMMAND_SPEC.md` §1.1, §13, D36):

1. **They really do stuff — R-ACTS.** Each man on his own does something the player can see (a march, a fight, a
   siege, a probe, a look, a first dig-in, a join) on at least 7 nights in 10; "stays put" is under 3 in 10; a
   bold man with a seen enemy within two marches fights, besieges or marches toward him on at least half of
   those nights.
2. **They work with each other — R-TOGETHER.** Men near the same seen enemy never make two separate attacks on
   him (a test); on at least half of such nights one man's line names another — he joins him, covers his road
   or flank, or supports him.
3. **They help their friends — R-FRIENDS.** Every man on his own, not Lannes alone, answers the battle of any
   of our corps attacked within his reach — by the game's own arrival roll, shown as "may" — never a man he
   hates; a friend (a relationship of +1 or more) first.
4. **Your task is guidance.** The typed task names the aim and the area; each night's act is HIS choice inside
   it — by his nature, his line, his record and the men beside him — and is shown under "Tonight" before the
   turn ends. (D8 stands: he never improvises unseen. Guidance means you need not say how.)

**What it is.** The spec's Session 3 — slices **IC-10** (the order, the pure reading, the pass, "Tonight", the
count and its law, giving it by the line, the morning block, the exemptions, the petition's button, the desk
row's two buttons), **IC-11** (the men differ: proposals, ways of waiting, the third night, one man per target,
the recent record, the personal lines; R-VARIETY) and **IC-12** (an army's task; "take the war goal").

**Read first:** `docs/INDEPENDENT_COMMAND_SPEC.md` §0, §2, §6 whole (§6.5 and §6.7 carry notes for D36), §7, §8.6,
§9.1, §12, §13 (the rules), §14 (verify every line against the code first), §15, §16 (D32–D36);
`SYSTEMS_REFERENCE.md` §231 and §232; `backend/game_logic/trial.py` — Session 2b's reader is what this session
generalises; `tests/test_ic9b_the_trial.py::TestTheWordsCensus`. Plan Mode first (his standing rule); the forks
below are decided, so the Plan-Mode draft is this plan made concrete against the code as it then stands.

**What Session 2b left that this session stands on** (verify each name first):

- ONE pure reader of "a place the enemy holds that he may go for, as France sees it": `trial._reading`,
  `_place_to_take` (nearest, then fewest known defenders, then name; never a place France knows to outnumber
  him; an enemy on a friend's ground is driven out; an ally's ground is freed for that ally).
- The friend he helps: `trial._friend_to_help` (the weakest of our corps next to him, never a man he hates) and
  the join line that fires inside the friend's battle (`if_thens.join_line`,
  `combat_executor._calculate_reinforcements`' row `joined_by_line`). R-FRIENDS is that seam made a standing
  disposition of every man on his own — not a written line, not used up.
- A take that rides a standing order and is run once by the pass: `StrategicOrder.opening_take`,
  `trial.run_take` (the fired-if-then attack idiom; the last look by the proposal's own reader; never a night
  late: `trial.drop_take`, `trial.announced_take`).
- **An order with no name on it** ("retreat", "attack", "scout X", "bombard X", "attack <enemy>") is routed
  below the executor's refusal: the pickers pass over a man who takes no orders
  (`_scan_general_attack_candidates`, `_execute_general_retreat`, the nameless scout and bombardment,
  `find_nearest_marshal_to_region(…, for_order=True)`). A man on his own TAKES today's order (§6.3), so these
  need a ruling of their own in this session's Plan Mode — decided below.
- The audience's window sends back what it showed (`RedemptionResponse.shown`); every refusal that leaves the
  audience standing carries the question again.
- **The words census holds "on his own" on NO screen today.** This session must teach it the strings of a man
  you set — by name, in the census's own exemption tables, never by widening a pattern.

**The head of the session — three small finds of Session 2b's last night, none in its own code** (rule 10: each
is filed in the ledger with its tag and fixed here, before the build; each recommendation is one line to reverse):

1. **A slow list jumps** — the sibling of IC-P1 (`BUG_FIXES.md` §"Row IC — the second commit: DIRECTIVES"). When
   `GET /directive_quote` takes longer than `DIRECTIVE_READING_DELAY_S` (0.35 s), `main.gd::_directive_show_reading`
   opens the "reading" card, and `_on_directive_quote` then opens the list somewhere else. Read once, under the
   hook's load: on "Hold…" the card moved from [1142, 50, 560, 207] (the middle of the 2844-wide view) to
   [2272, 174, 560, 416] (its right edge), and the driven `TestRowICDirectives::test_the_list_fits_and_stands_still`
   stopped the commit; it passes alone and passed on the next run. **Recommended:** the list opens where the
   "reading" card stood — one anchor for both. **Done when:** a driven arm holds the reply past 0.35 s and the
   card's rect does not move between "reading" and the list.
2. **A stopwatch started late** — `tools/readback_harness.gd` stamps `_typed_at` AFTER `_on_command_text_changed`
   returns, so under load the rest reads short: 144 ms against the pin's floor of 150 (the debounce is 220) in
   `tests/test_cx_readback_history_fog.py::TestTheReadbackRow::test_one_ask_after_the_rest`, which stopped the same
   run. **Recommended:** stamp before the call; the floor stands. **Done when:** the stamp is first and the module
   passes five runs in a row beside a full run.
3. **"Broken" on the Generals page** — the trust tile of a man at 20 or less carries the trust band's word
   "Broken" (`backend/models/trust.py::get_label`, the tile's caption in `scripts/marshal_management.gd`), the word
   the corps badge uses for a routed corps ("Broken - rallying", `scripts/marshal_state.gd`). **Recommended:** this
   session's reading asks one more question on that page — "Is Ney's corps broken?" (the key: no — it is his trust
   in you) — and the tile changes to "Trust broken" only if a reader answers yes; a test holds whichever stands.
   **Done when:** the question is asked and scored, and the ledger's row says which way it went.

**Scope — one slice, one commit, one review, one measure with arms:**

1. **The order** (IC-10): one of the four tasks (take · pursue · hold · support) with its area, the risk step
   (more · usual · less) and up to two if-thens (§6.1); who can be set (§6.2: a bold or a careful man at trust
   30 or more — never a literal man, the Emperor, an ally's commander or a man on his task to prove himself);
   the price (2 actions; 1 for a support) and [Withdraw] until the turn ends (§6.3); the count N — 1 at the
   start, 2 with the Staff, 3 with the new law (§6.4).
2. **The pure reading** — ONE reader of what he will do tonight, PURE (no write, no die, France's own sight; the
   game's own battle forecast, never recomputed beside it): the card's "Tonight" line, the read-back and the
   pass all ask it.
3. **The pass** — FIRST of all when the turn ends (D6), in rank order (`precedence.order_of_precedence`), one
   thing a turn (D7), each man's reading leaving out what a higher man has taken; what "Tonight" said, or he
   stays put (D8).
4. **His direction, in the pass:** R-FRIENDS at the reinforcement seam; the ways of waiting that R-ACTS needs
   (§6.7 point 3: probe, look, strike a neighbour, a first dig-in, a siege — never the same idle act a third
   night); the lead / join / cover lines that name each other (R-TOGETHER, §6.7 point 5).
5. **Giving it by the line** (§6.9, §8.6): "Give him a task…" opens the command line already written with HIS
   proposal; the read-back's four rows; the morning's block "Your marshals"; his move replayed on the map with
   a mark that says he acted on his own; the desk's "On their own: n of N" and its rows; the life of the order
   (§6.8); the petition's button.
6. **The men** (IC-11): each marshal's own odds authored in the scenario file (the validator clamps them), his
   proposal, his recent record, the personal lines (§6.7).
7. **An army's task** (IC-12; §9.1): its commander on his own, the rest supporting by today's rules; "take the
   war goal".
8. **The words:** "on his own" only for a man you set; the census taught, never loosened.

**Saves:** the order's new fields and each man's saved nights (`to_dict` / `from_dict` with `.get`,
`SAVE_FORMAT_REFERENCE.md`, the enforcement test).

**The measure — one sweep with arms** (as today · N 1 · N 2 at the start · N by the ladder) on the three
commanded seeds, and R-VARIETY's 30 seeds × 20 turns: R-INERT, R-TRUE, R-BAND, R-FUN, R-VARIETY, **R-ACTS,
R-TOGETHER, R-FRIENDS** — each reported per seed and per man; a miss is said as a miss. Play every new rule out
on crafted boards before the sweep (his rule).

**The reading** (R-READ; the bar and the key written before any frame; three fresh readers a round, a changed
screen read again by a new panel; at his setup, Interface Scale 1.8 on 5120 x 1377): §13's "on his own"
questions — "What will Masséna do tonight?" · "What might he do that you did not ask?" · "How many more men can
you set on their own?" — and one for his direction: **"Ney is attacked beside Lannes, who is on his own. What
does Lannes do?"**

**Forks, decided now** (each one line to reverse):

- *The session cannot hold all three slices at the standard* → land IC-10 with his direction built in (the
  pass, "Tonight", the count, R-FRIENDS, the ways of waiting R-ACTS needs) and hand IC-11's remaining ways and
  IC-12 to a Session 3b; nothing half-built — no man can be set on his own until the pass, "Tonight" and the
  count are whole.
- *R-ACTS is missed* → say it per man; add ways of waiting from §6.7's own list before anything else; the day's
  nerve stays R-VARIETY's fallback and nothing else.
- *R-BAND breaks on a commanded seed* → N at the start stays 1; reported per seed.
- *"Guidance" against "Tonight is true"* → D8 stands. What he will do tonight is always shown before the turn
  ends; guidance means the player names the aim and the area, never the how.
- *A friend is attacked on a night he has already acted* → he still answers (the arrival roll): joining a
  friend's battle in the enemy's phase is the one exception to "one thing a turn", as it is for the written
  join line (§231.2).
- *An order with no name on it and a man on his own* → he is an ordinary corps to it: today's order to a man on
  his own is an ordinary order (§6.3) — its price, his one thing that turn. Only a man on his task to prove
  himself is passed over.
- *A man on his own whose trust falls to 20* → he asks for an audience like any man; the task to prove himself
  ends his order "on his own" (he is under exact orders then, and is not counted).

**Done when:** every rule of the spec's §13 that this session owns is met on the final tree, or the report says
which was not, per seed; "Tonight" equals the act on every path of the life table; the count holds; the census
passes with "on his own" only for a man you set; `tools/defect_census.py --open` lists no IC row but IC2-N1;
the head's three finds are filed in the ledger and closed. STATUS line: *"ROW IC, SESSION 3 — ON HIS OWN"*. Then Session 4 (the voice, and the other side of the hill).

---

## Row IC, Session 2b — the task to prove himself: the plan as it was decided (November 20, 2026) — ✅ BUILT the same day; two of its lines were changed by his rulings in Plan Mode (no "Call him back"; three turns run longer on a roll)

**What it is.** The half of IC-9 that Session 2 handed on at its checkpoint (ledger row **IC2-D1**, `BUG_FIXES.md`
§"Row IC, Session 2"; `SYSTEMS_REFERENCE.md` §231.10): the trust crisis's "Grant Autonomy" replaced by **"Give him
a task to prove himself"**, and the old engine deleted in the same commit. Everything it stands on is built:
exact orders (`backend/commands/if_thens.py`, `StrategicOrder.if_thens`), the saved field
`StrategicOrder.opening_take` (None today; nothing reads it yet), the read-back and the buttons.

**Read first:** `docs/INDEPENDENT_COMMAND_SPEC.md` version 6 §6.11, §7, §12, §13 (the words census; R-INERT's one
exception — the audience's arm), §15; `SYSTEMS_REFERENCE.md` §231; the strict-xfail pins
`tests/test_ic_review_pins.py::TestIC2D1TheTrialReplacesGrantAutonomy`. Plan Mode first; verify every name below
against the code before relying on it (the line numbers of the November 20 plan have moved).

**Scope — one slice, one commit, one review, one measure:**

1. **The proposal** (`backend/game_logic/trial.py`, new): `proposal(world, marshal)`, PURE — bold: take the
   nearest enemy-held place France SEES within reach; careful: hold his province; literal: hold, and if
   outnumbered fall back to his nearest held province; nothing in reach: hold where he stands. The bold man's take
   is a HOLD whose saved `opening_take` the strategic pass runs on its first night — the take order as
   `take_quote` builds it, at no cost, its battle reported in the strategic rows like a fired if-then; his hold
   then stands where he ends.
2. **The audience** (`backend/commands/disobedience.py`): the arm `trial` replaces `grant_autonomy`, ALWAYS offered
   (the last field marshal too; the `/debug/trigger_redemption` no-world fallback too), its text the proposal in
   full; `check_redemption_threshold`'s guard reads `trial`. Answering installs the exact order (free) and
   `marshal.trial = {line, turns_left: 3, won, lost, taken, given}`; he takes no other order meanwhile (the
   executor's block, replacing "acting independently"); **"Call him back"** (the cancel slot's face;
   `_execute_cancel`) ends it, trust unchanged; the combat pipeline counts his battles won and lost (attacking or
   defending) and defended places taken; after three turns the bands apply — spectacular (two battles won or a
   defended place taken) +40 trust and +10 authority (`standing.move`, cause `spectacular_return`), good +25, none
   +15, poor +5 — his order cleared, a morning line; the five-turn cooldown kept. A man on trial is never warned
   and makes no jealous strike (IC-V3's guard `jealousy.acts_independently` is re-seated on the trial).
3. **Old saves:** `Marshal.from_dict` parks the legacy autonomy values on a non-saved attribute;
   `WorldState.from_dict` settles the man just before its `return` (the same bands on what he achieved) and writes
   one line through `world.log_event` with a weight in the dispatch's priority table. A saved `pending_redemption`
   whose options still name `grant_autonomy` has them rebuilt at load; the answer also accepts the old id as the
   trial, so a standing question never sticks.
4. **Deleted in the same commit:** `TurnManager._process_autonomous_marshals`, `_end_autonomy`, their call and
   report keys (`turn_manager.py`, `main.py`); the debug arm `set_autonomy`, its help line, the `[AUTO]` tag,
   `/debug/marshal_status`'s readout; the `grant_autonomy` arm, its words and `main.py`'s `autonomous` /
   `autonomy_turns` reply keys; `meta_executor`'s INDEPENDENT COMMAND REPORT; `while_you_waited._own_way`, its seam
   and its reader in `enemy_phase_dialog.gd`; `state_probe`'s "acting on his own authority"; the reads in
   `war_council.py`, `enemy_ai.py`, `combat_executor.py`, `marshal_overview.py` (and the client's
   `marshal_management.gd`). The fields `autonomous`, `autonomy_turns`, `autonomy_reason`, `autonomous_*` leave
   the Marshal. `EnemyAI.decide_single_action` refuses a player-nation marshal.
5. **Client:** `redemption_dialog.gd/.tscn` (AutonomyButton → TrialButton with the proposal), `main.gd` (the
   "AUTONOMY GRANTED" banner → the task's line; the typed shortcut), `marshal_management.gd` (the flag → "On a
   task to prove himself — 2 turns left").
6. **The words census** (a test): "autonomy" / "independent command" on no marshals'-screen string (the vassal
   scale exempt by name); "on his own" nowhere on them before Session 3 — the jealous strike says "without waiting
   for orders", V2b says "refused your order".
7. **Tests rewritten, never deleted:** `test_autonomy.py` (→ the trial), `test_redemption_v2b.py`,
   `test_administrative_role.py` (last marshal → the trial), `test_wo41_redemption_survives_the_save.py`, and every
   other file naming `grant_autonomy` or the old fields (about twenty: fa26, fa_slice14, fa_slice17_f,
   fa_slice17_p2b, systems_audit_session2 / v2_session3, serialization, marshal_overview, ic3, endpoint_wiring,
   response_pipeline, t3_5, bombardment, iq7_satellites, pt_b_silent_losses, vassal_recovery_lever, …).
   `tools/playtest_driver.py` default `redemption: "trial"`; recorded digests are history and stay.

**Saves:** `Marshal.trial` (new; `to_dict` / `from_dict` with `.get`, `SAVE_FORMAT_REFERENCE.md`, the enforcement
test). The legacy autonomy keys are read once and dropped.

**The measure:** the France band on the commanded arms with the driver's new answer, per seed, naming which
campaigns met a trust crisis and how they moved (R-INERT's one exception); `BASELINE_SERIES` in the hook's run.
**The reading:** §13's third version-6 question, in Session 2's form — "Why does Davout propose a different task
to prove himself from Ney?" — on the audience's window at the user's setup (Interface Scale 1.8 on 5120 x 1377),
the key written before any frame, three fresh readers.

**Forks, decided now** (each one line to reverse): the trial's window cannot hold the proposal at his setup → the
proposal wraps, the type never shrinks; a man with no enemy in sight and nothing to hold → "hold where he stands";
the measure moves the band outside 23–28 on any commanded seed → say so per seed, and keep the shipped bands (the
rewards are today's).

**Done when:** IC2-D1 closed with its two pins promoted; the audience offers no autonomy arm; no French marshal is
ever moved by the enemy's decision logic; an old save settles; the words census passes; `tools/defect_census.py
--open` lists no IC row. STATUS line: *"ROW IC, SESSION 2b — THE TASK TO PROVE HIMSELF"*. Then Session 3
(`docs/INDEPENDENT_COMMAND_SPEC.md` §15).

---

## Row IC, Session 2 — the plan as it was decided (November 20, 2026) — ✅ BUILT the same day, less item 3's trial (Session 2b, above)

**Read first:** `docs/INDEPENDENT_COMMAND_SPEC.md` version 6 — §8 (all of it), §7, §6.11, §13 (R-INERT's one
exception, the words census, R-READ's version-6 questions), §14's version-6 rows, §15's Session 2 table;
`BUG_FIXES.md` §"Row IC — the review of 'on his own'" (IC-V1 … IC-V4) and the rows moved there (UI6-X70, X73,
X74, X75, WS-12, WS-14; GRD-33 in `DESIGN_REFINEMENT.md`); `tests/test_ic_review_pins.py`. Verify every line of
§14 against the code before relying on it. Press everything in the real client at the user's setup (Interface
Scale 1.8 on 5120 x 1377).

**Scope — three slices, one commit, one review, one measure** (the user's "combine slices per session"):

1. **IC-7, the buttons** (§8.1; closes IC-V4). Where each goes, decided:
   - "Chase him" beside Attack on the order card that a click on an enemy opens — a new quote kind `pursue` through
     `order_quotes`, priced as the standing PURSUE (2 actions; 1 for a literal man and the sovereign);
   - the card's Hold slot becomes a pair: "Stand here · 1 action" (`defend`) and "Hold the ground · 2 actions";
   - "Look at <province>" on a click on a province he can look into (the targeted `scout`);
   - one "Posture" slot: stance, and form or break square where the executor allows it;
   - "Bombard" beside Attack for a gun corps; "Charge" / "Restrain" on a reckless horseman's card;
   - "Stay put" — free; quiets his "no orders" row for this turn only; never "engaged" for a literal man's
     restlessness; never clears a warning;
   - the march card's "then …" pick (hold · fortify · dig in);
   - the group face's Attack…, Support…, Fall back…, Garrison… — each the directive's one list first.
   One client table, `SIMPLE_ORDER_BUTTONS` (the pin's name): each row a verb, its label, its price word and where it
   shows. The Help's Orders page footer (`codex_view.gd`) and the boot help say what is true.
2. **IC-8, the line for tasks** (§8.2–§8.5; closes IC-V1, IC-V2 and the moved rows). **First** the typed road's
   defects — UI6-X70, X73, X74, X75, WS-14, WS-12 with GRD-33 (as ruled November 17: the model's number moves
   nothing; the literal man's buff expires at the turn's end), IC-V1 (name a one-word clause in the read-back's "not
   taken" row; keep the two-word floor `cr2-when-ready-then-retreat-not-split` depends on; re-seat the corpus row
   `parseneg-retreat-if-outnumbered-executes` to expect the note) and IC-V2 (the read-back's condition and if-then
   from `describe_condition` / `describe_contingency`). **Then** the word table (one table in `backend/ai/`, its
   lists generated into the parser like `tools/gen_routed_order_words`, a census test, a golden-corpus row per part);
   the read-back's four rows ("Send what I understood" sends the restated line, shown); the refusals with the
   nearest sentence written in (an unseen enemy and a name that does not exist read the same); "Give him a task…"
   opening the line with ready sentences (in Session 2 the exact-order presets and today's standing orders with
   their conditions — his own on-his-own proposal lands with Session 3); the chips.
3. **IC-9, exact orders and the trial** (§7, §6.11; closes IC-V3). The list of if-thens (three for a literal man,
   one for the others as today); the six new ifs and three new answers, deterministic, reading France's own sight;
   each used once ("2 of 3 left"); the renew row; one thing a turn. Then the audience's **"Give him a task to prove
   himself"** — his proposal by nature (bold: take the nearest enemy-held place France sees within reach; careful:
   hold his province; literal: hold, and fall back on his nearest held province if outnumbered; nothing in reach:
   hold where he stands), as an exact order for three turns; the bands (+40 trust and +10 authority / +25 / +15 /
   +5; "spectacular" = two battles won or a defended place taken); "Call him back"; always offered; the five-turn
   cooldown kept; an old save settles on load with a morning line. **Delete** `TurnManager._process_autonomous_marshals`,
   `_end_autonomy`, the debug arm and the old arm (keep the `autonomous` fields only to read an old save); the words
   census test; the playtest driver's default audience answer becomes the trial.

**The measure** (one sweep, with arms): R-INERT on every arm but the audience's — with the buttons and the line
unused, the byte-identity series and the France band reproduce; the audience's arm re-reads the band and names,
per seed, which campaigns met a trust crisis and how they moved. **R-READ** for the buttons and the line: §13's
three version-6 questions, the answer key written before any frame, three fresh readers, frames at his setup.

**Forks, decided now** (each one line to reverse):
- A button whose verb the executor refuses where it would show (stance, square, charge): greyed, with the
  executor's own refusal as its hover — never a dead button.
- The card cannot hold the new slots at his setup: the least-used fold behind "▸ more" (UI-3's fold idiom); the
  type never shrinks.
- Naming the one-word clause breaks `cr2-when-ready-then-retreat-not-split`: name it in the read-back only; the
  parse's split keeps its floor.
- The session cannot hold all three slices at the standard: land IC-7 and IC-8, and hand IC-9 to its own session
  the same day — safe, because "on his own", the thing the old autonomy conflicts with, is not built before
  Session 3. Say so in STATUS.
- New saved fields (the if-then list, used lines, the trial's task, turns and score): `to_dict` / `from_dict` with
  `.get` defaults, `SAVE_FORMAT_REFERENCE.md`, the enforcement test, and the take-back's `ORDER_KEYS` decided field
  by field.

**Done when:** the pins of IC-V1 … IC-V4 and of the moved rows are promoted to behaviour tests and green; §15's
Session 2 done-whens hold; `tools/defect_census.py --open` lists none of those rows; the band is re-read; the
reading meets its bar, or the report says which question it missed. One review before the commit (three readers by
lane, each finding put to a skeptic). STATUS line: *"ROW IC, SESSION 2 — BUTTONS FOR ORDERS, THE LINE FOR TASKS,
EXACT ORDERS"*. Then Session 3 (`docs/INDEPENDENT_COMMAND_SPEC.md` §15).

---

## Row IC, the second commit — directives ✅ BUILT November 19, 2026

Built from the plan the user approved in Plan Mode ("One list for all", "Yes, named armies", "Desk, then
directives"); its record is the landing record in `docs/INDEPENDENT_COMMAND_SPEC.md` §15, the rules
`SYSTEMS_REFERENCE.md` §230, the ledger `BUG_FIXES.md` §IC directives, the readings
`docs/audits/ic_client/directives/README.md`.

---

## Session H: S15 the deploy (the prompt as it stood on November 13–14, 2026 — read it with the lines above; rows BA's and OC's lines overrule it where they differ)

> Two things changed since it was written: **WS-11 is closed** (row BA's BA-1) and **WS-16 is BA-3's**, so the
> weak-spot review brings SIX rows to Session H's head, not seven; and **BA1-X4** and **BA1-X8** join that head,
> with **BA2-X6** (row BA's BA-2: the province panel, scrolled, on a cut line) and **BA2-X16** (its review: the
> four older live-client walk tools and the mutation sweep's missing lock).
>
> The hand-over before row BA: **November 13, 2026 — SESSION UI-6 ✅ LANDED: THE
> LAST READING** (`UI_VISUAL_FOUNDATION_SPEC.md` §14; `SYSTEMS_REFERENCE.md` §217; `BUG_FIXES.md` §UI6;
> `tests/test_ui6_*.py`, `tests/test_parse_preview*.py`). The user's "this is last scoring make all deicisons and fix
> this, while at it please analyze if there are better ways to interact with gernals as well and to make typing
> clicking etc cleaner": every decision ruled (UI-5's eighteen kept, N1–N12 new); the generals rebuilt for play (the
> selection card with seven fixed slots and digits 1–7, right-click orders, the next idle marshal after an order, the
> marshal row, the Generals screen as roster + detail with its orders pinned); typing (the readback line,
> `GET /parse_preview`, never executed; the history's offers on today's board); the fog ruled by the recorded doctrine
> (name and side public, place secret) with every position leak in the live order road fixed (four compound-subject rows left open, at session H's head — (0) below); the crash the measure
> found (a scroll flipping its bar forever in one frame — every ScrollContainer keeps its gutter); blind readers
> 7 / 7 / 7, the mean of the marks 7.07 → 7.43 (every UI-5 six now 7 or 8 but the war room at 2.0). **Session H's walk now includes the user's own look at UI-6:** the frames in `docs/audits/ui_gilt6/`,
> the live walk's in `docs/audits/ui6_mode_c_2026_11_13/`; each decision one switch or one line; the levers the final
> readers name (§14 "What holds it now"), the user's to rule.
>
> The sessions before it: **Session UI-5 (November 13) — the full measure** (§13; sound, pictures, Help & Keys,
> saves; 7 / 7 / 7, mean 7.07) and Sessions UI, UI-2, UI-3, UI-4 (November 11–12, the client's re-skin; §9–§12).
>
> The session before the UI sessions: **November 11, 2026 — SESSION G5 ✅ LANDED: A
> CLIENT RALLIES AGAINST THE HOUSE** (`DYNAMISM_SPEC.md` §7e the landing record, §2b session G5, §8 rows G5-*;
> `SYSTEMS_REFERENCE.md` §211; `tests/test_session_g5_a_client_rallies.py`; ONE sweep with three arms 0 / RALLY /
> ALL on three surfaces, the series re-read). The user's "do what you deem best then tell me what next", to
> session G4's five readings: the commission ceiling, the band and Italy's numbers STAND; the neutral client is
> re-cut — where her lord already fights the aggressor's house a client takes up his war with it and marches on
> its client (`diplomacy.a_client_rallies_against_the_house`), staying out only where her lord is at peace with
> that house; and the sweep's catch — the gate's annexation read counts a house's AUTHORED aims though it stands
> under the survival override (`war_council.the_gate_reads_the_authored_aims`; marengo read 2 on the voice, 0 as
> authored). **Measured:** arm 0 == session G4 byte for byte on both surfaces; the rally moves six ambient seeds
> and the harness's lodi; classes 10 of 10; **the promotion clause MET on TWO seeds again (lodi 33, marengo
> 39)**; the roster in TWO readings (friedland's kingdom falls again); annexations 0 on both surfaces; **the band
> 26 / 26 / 25**; the series unmoved.
>
> The session before it: **November 11, 2026 — SESSION G4 ✅ LANDED: THE
> OPEN READINGS, RULED AND BUILT** (`DYNAMISM_SPEC.md` §7d the landing record, §2b session G4, §8 rows G4-*;
> `SYSTEMS_REFERENCE.md` §210; `tests/test_session_g4_the_open_readings.py`; ONE sweep with eleven arms 0 / FORM /
> WON / LAPSE / REAR / CEILING / ALLY / GUNS / WAGON / HOUSE / ALL on three surfaces, the series re-read; drafted in
> Plan Mode and approved). The user's "evaluate options choose the best", then "and decide and do these":
> fourteen rulings — a nation proclaimed on what it HOLDS at its authored bar (`forms.at`, Italy 3 of 5;
> `forms.first`, Rome then Naples; `formations.backfill_forms` at load); an ally's soil is not won; a pact lapses
> at the vassalage; a backer is no menace; the people drive out a foreign king (and a king named in the treaty is
> seated though his laurels fade); a commission reads the arming ceiling; the Emperor's ally takes no separate
> peace while it wins; no guns from a sanctuary; a bandwagoner joins a neighbour's war; a client joins no war
> against a client of a house it is at peace with (the DD-1 fuzzer's catch); the dispatch drops an overtaken
> capture; the crown row leads the demands; no "§" in the chip. **Measured:** arm 0 == session G3 byte for byte
> on both surfaces; six rules move no ambient seed; classes 10 of 10 on every arm; **the promotion clause MET on
> ONE seed (lodi 33 — marengo's turn-40 crown falls out of the window on CEILING's arm)**; the roster in THREE
> readings; annexations 0 on both surfaces; **the band 26 / 26 / 25** (28 / 27 / 25 before ALLY and GUNS); the
> series unmoved.
>
> Before that: **November 11, 2026 — SESSION G3 ✅ LANDED: A
> CLIENT SWEARS NO PACT OF ITS OWN** (`DYNAMISM_SPEC.md` §7c the landing record, §2b session G3, §8 row G3-CLIENT;
> `SYSTEMS_REFERENCE.md` §209; `tests/test_session_g3_a_client_swears_no_pact.py`; ONE sweep with two arms 0 /
> CLIENT on three surfaces, the series re-read; drafted in Plan Mode and approved). The user's "Rule on clients
> first", then "make best cal for game": **a client's foreign policy is its lord's** — no defensive alliance and no
> alliance is proposed to or from a court that answers to a lord (`ai_diplomacy.a_client_swears_no_pact_of_its_own`;
> `client_in_the_pair` the one read, at the poll's gate and the recipient-addressed road's guard, `reason: client`;
> every lord's clients alike; a non-aggression pact, open borders, the player's own proposals and a standing pact
> untouched); the Vassals card says it (`diplomatic_ledger.CLIENT_POLICY_LINE`). **Measured:** arm 0 == session G2
> byte for byte on both surfaces; ambient no seed moves; **the AI-France harness's annexation line 4 → 0** (the
> Kingdom of Italy is never called into Naples' Roman war; client pacts 19 → 0); the band 28 / 27 / 25; the series
> unmoved (735 bites on the rig); every gate clause as session G2 left it. **Reported:** a freed Kingdom of Italy no
> longer proclaims Italy on the pacts it signed as a client (four harness seeds → none) — put to the user, with
> two smaller readings (a pact brought into a vassalage; a client's non-aggression pacts).
>
> The session before it: **November 11, 2026 — SESSION G2 ✅ LANDED: THE
> PLAYED CAMPAIGN** (`DYNAMISM_SPEC.md` §7b the landing record, §2b session G2, §8 rows G2-*; `SYSTEMS_REFERENCE.md`
> §208; `tests/test_session_g2_the_played_campaign.py`; ONE sweep with four arms 0 / ASK / LADDER / ALL on three
> surfaces, the series re-read; drafted in Plan Mode and approved). A France was played by hand on a fresh seed and
> five defects were fixed at the cause: the king survives the separate peace (`_pair_substitute_seed_terms` carries
> `crowns.CROWN_CLAUSE_KEYS`); the war names the beaten (`crowns.the_war_names_the_beaten` — the pair's score, then
> the burden; the ceding court recognizes the crown it signs); a court at `fight` still asks
> (`ai_diplomacy.a_court_at_fight_still_asks`); the ladder outlasts the rest
> (`ai_diplomacy.the_ladder_outlasts_the_rest`, 24 turns); a backed design dares (`intent.a_backed_design_dares`,
> +10 — the one new mechanic). The marshals' side told (the pick's price, the Generals screen's REIGNING block, the
> rebel king named); the crown row's name opens the king list. **The gate on the shipped tree:** classes 10 of 10;
> Hesse promoted on lodi (33) and marengo (40); the roster {Kingdom of Italy, Papal States} on jena and wagram;
> `annexations_outside_aim` 0 AMBIENT; the band 28 / 27 / 25; the series unmoved. **CORRECTED:** the AI-France
> harness reads 4 provinces kept outside aim (jena and wagram — the cast Naples keeps Milan and Piedmont, the soil of
> the player's own erased client; session G's tree read 2 and its record said 0) — pinned at what it reads, the
> cure the user's ruling on his own clients and "sign at the last" (never a silent 0).
>
> The session before it: **November 11, 2026 — SESSION G ✅ LANDED: THE GATE
> EARNED** (`DYNAMISM_SPEC.md` §7a the landing record, §7 the gate's reading, §2b session G, §8 rows G-PACT / G-CHEST;
> `SYSTEMS_REFERENCE.md` §207; `tests/test_session_g_the_gate_earned.py`, 19 pins; the seams G-PACT / G-CHEST in
> `tests/_t3_seams.py`; ONE sweep with three arms (0 / PACT / ALL) on three surfaces, the series re-read, ONE commit;
> drafted in Plan Mode and approved). The user's word at session F's close: **"Earn them first."**
> **As built:** **no pact with the coveted** (`ai_diplomacy.no_pact_with_the_coveted`; `pact_with_the_coveted` the one
> read; `_evaluate_ai_ai_proposal` wraps `_evaluate_ai_ai_triggers`, `_resolve_ai_ai_proposal` refuses with `reason:
> covets`) — the defect that defused the cast Naples' Roman Expedition at turn 3 (jena, wagram) and Hesse's Westphalian
> Duchy at turn 16 (marengo): an AI court allied the very court whose province it coveted and the ally clause read the
> want as "won". **A crown is bought with the whole chest** (`reforms.a_crown_is_bought_with_the_whole_chest`;
> `_purse_bar` returns the price for `is_promotion` rows; every other law keeps the reserve).
> **The measure (`tools/_gate_measure.py`, `_gate_series_arms.py`; the pins `TestTheSessionGMeasure`):** arm 0
> reproduces session F byte for byte on both surfaces; PACT alone moves jena / lodi / marengo / wagram and earns both
> clauses — **lodi: Hesse's Grand Ducal Title at 33** (Westphalia 25, the aim peace 26); **wagram: the Papal States
> erased at 31** by the cast Naples (the crisis 27, the declaration 29, Rome stormed 30–31), then her war runs on to
> Sardinia and Austria; marengo: Hesse holds Westphalia from 25 under the old bar; jena: Austria's pact with the Pope at
> 23 deters Naples. ALL adds **marengo's crown at 40**. Classes 10 of 10 on every arm; the band 28 / 27 / 26 → **28 /
> 27 / 25**; the harness moves six seeds, promotes nobody; the series unmoved (the pact seam biting 105 times on the rig).
> **THE DEPLOY GATE READS MET IN FULL (§7): classes 10 ≥ 6; a minor at secondary rank by promotion on two seeds; the
> roster in two readings; `annexations_outside_aim` 0 on the ambient record (the harness read 2 — corrected by
> session G2, above); the band inside 23–28; 0 open GR rows.**
>
> **What session G leaves with the user (none blocks the deploy):** (a) **the understudy's reach** — a Naples at war
> with Austria has no authored aim against her, so the conduct rule leaves her free to plunder Piedmont, Lyonnais and
> Limousin from Austria's hands (`captures_outside_aim` 251 → 269): a reading on a court at war without an aim;
> (b) **the chest's number** — the price alone (built), or a half-reserve; (c) **the commanded middle arm** 26 → 25;
> (d) **jena's Pope under Vienna's wing** — the deterrence working, or an understudy's ask-ladder one refusal short
> (`REFUSAL_MEMORY_TURNS`); (e) session F's three, session E's four, session D's three and session C's five stand.

**THEN — SESSION H (`DYNAMISM_SPEC.md` §2b): S15 THE DEPLOY — the user's own walk.** The order: **(0) Session UI-6's
four open rows** (and one note from BA-3's review, not a row: the enemy phase's filter blanks the structured
origin of a march seen to arrive (PT-E5) but leaves the action's `message` string — "… moves from Hungary
to Bohemia" — on the wire; the client never prints it; decide whether the wire should carry it)
(`BUG_FIXES.md` §UI6 — UI6-X70, X73, X74, X75: a report subject naming a friend or a title, a third
clause after an arrival, a friend-only report subject, a title-first list; nothing spent wrongly by any): each is a
strict-xfail pin in `tests/test_ui6_fog_siblings.py` that turns red the day it lands — fix each at its cause, sweep
the class on both roads (`/command` and `GET /parse_preview`; rule 10), re-point the pin to the landing's words, and
the census reads 0 open defect rows before (1) — counting **the weak-spot review's six still open** (`BUG_FIXES.md` §WS, November 14, 2026: WS-10 and WS-12 are the user's rulings, put to them first — WS-11 was ruled and closed by row BA's BA-1, and WS-16 is BA-3's; WS-13, WS-14 and WS-15 fixed at their cause; WS-R's twelve finds each confirmed or refuted; pins in `tests/test_ws_weak_spot_review_2026_11_13.py`) and **BA1-X4** (`BUG_FIXES.md` §BA1: the tableau's lines at Text size 150 % and over; the strict-xfail pin `tests/test_ba1_the_battle_in_acts.py::TestBA1X4TheTableAtLargeType`); **(1) the gate
checks, each against its record file — ROW BA'S BA-4 RECORDS, listed in the head above; the `_g5_*` files named in this
paragraph are the game before row BA** (`PRE_DEPLOY_PLAN.md` §2 S15; `DYNAMISM_SPEC.md` §2 the S15 row, §7):
0 open GR rows (`.venv/Scripts/python.exe tools/defect_census.py --open`); story classes ≥ 6 — 10
(`_dy_signature_g5_2026_11_11.json`, session G5's shipped arm); a minor at secondary rank by promotion on ≥ 1 seed —
lodi 33 and marengo 39, TWO seeds (`_g5_census_2026_11_11.json` `rank_promotions`); the roster varying — two
readings: jena's and wagram's {Kingdom of Italy, Papal States}, {Kingdom of Italy} on eight (the signature's
`eliminations`); `annexations_outside_aim` 0 on the AMBIENT record (`_g5_census_2026_11_11.json` — by session G5's
corrected read; the old read counts 2 on marengo, `_g5_rally_census_2026_11_11.json`) and 0 on the AI-France
harness (`_g5_chain_d_2026_11_11.json` arm ALL), reported, never gated; the France band 23–28 — **28 / 28 / 27
(`tools/_ba4_band_2026_11_16_k50.json` — row BA's BA-4, the final tree; the readings of 26 / 26 / 25, 26 / 27 / 28 and
28 / 27 / 27 before it are the game before that session)**;
the historian test green on every seed (the suite's pins); the ratchet (`tests/test_code_health_ratchet.py`); the
parse harness green; **(2) the build** — `deploy\build.bat`, UNSIGNED until the certificate arrives
(`SYSTEMS_REFERENCE.md` §153.3–§153.4, `UX_UI_REVIEW_PLAN.md` §UXR-4: nothing on this machine — no signtool, no
certificate in either store; the day it arrives, `INK_IRON_SIGNTOOL_ARGS` / `SIGNTOOL` and the same script);
**(3) the clean-environment run** (a fresh clone, the venv from `requirements`, the hook installed with `Copy-Item
scripts/git-hooks/pre-commit .git/hooks/pre-commit`, the backend as `-m backend.main`, the client from the export, one
forty-turn Mode C walk by the user — `docs/PLAYTESTING.md`; the walk is also the user's first look at row BA's battle table in motion (the readers' blind marks were not taken for it: his look is the reading) and at Session
UI's new skin — the gilt frame, the desk, the books as cards, End Turn gilt on a spent day — its before / after pairs
in `docs/audits/ui_gilt/`, its reversals one line each, `UI_VISUAL_FOUNDATION_SPEC.md` §9); **(4) the release record** (the commit SHA, the gate's
readings with their record files, the certificate's state, the user's walk's notes — `SYSTEMS_REFERENCE.md` §211,
`STATUS.md`). **After the deploy** (`PRE_DEPLOY_PLAN.md` §2; no cuts without consent, spec §0): S14k-3 (Spain alone),
S16, S17c.

**The commit:** session H's commits are the user's walk's — the release record and any gate fix each its own commit
through the hook (about 10 minutes; never `--no-verify`); push only on the user's word.

**Session G5's own traps (fresh):** a gate number that moves is READ TO ITS CAUSE before it is believed — replay
both arms and put the read's inputs side by side (marengo's 2 was the instrument: a court under the survival
override has no design voice, so `_house_aims` read empty; `authored=True` is the deck as written); the three-arm
sweep on three surfaces takes about seven minutes — re-run it WHOLE on the final tree; a rule that removes a war
pair to keep an invariant has a sibling that completes the war instead — play the real road
(`vassal._client_takes_the_field`) before choosing; session G4's own neutral-client pin holds G5-RALLY down; an
ally's branch of the cascade is untouched (the fuzzer exempts a bought client's pairs — it leads its own war);
`( cmd & )` in a shell loop is not waited on by `wait`; STATUS holds 7 "▶ ▶ ▶" entries (session D archived).

**Session G4's own traps (fresh):** PLAY THE RULES OUT BEFORE THE SWEEP — three restarts here, each for a
fix the played checks found mid-measure (a freed Italy aimed at France, not Rome; a king's laurels fading before
ratification; the fuzzer's latent I2); the deck rides the save — a new authored key on an existing deck entry
needs `formations.backfill_forms` (entries are never added: the AI-0d precedent stands for goals), and only the
client walk on an OLD save shows it; an acquire design's obstacle is the FIRST unmet target in its order
(`forms.first` leads it for a forming design); `_court_demand_suggestions` sits at exactly 500 lines — wrap at
its call; a rebelling client still carries its lord's row while the war cascade runs; the treaty fuzzer's ledger
is a zero ratchet and a shifted world-line can reach a latent class — bisect by holding each seam down
(`treaty_fuzzer.run_seed`); the glob `_dy_signature_g4_*_2026_11_11.json` does not match the shipped arm's
record; T2-3's, T3-4's and T3-5's own stagings hold G4-WAGON / G4-ALLY down by autouse fixtures; CLAUDE.md is
patched on bytes under its script's 62,000 assert; STATUS holds 7 "▶ ▶ ▶" entries (session C archived).

**Session G3's own traps (fresh):** the AMBIENT surface cannot see a client rule — the idle France's kingdom is
gone by turn 23 on every seed; the harness and a commanded France are its surfaces; the harness's France refuses
every petition and loses its clients (`final.vassals` is empty on most seeds) — read a client's story off the events
(`vassal_broke_free`, `vassal_defected` with `outcome: free_*` or `transfer`, `vassal_transferred`); a harness
`formations` entry is a proclamation a freed client can reach through the ally clause (`agendas.region_coveted`
reads a target in an ally's bloc as met) — read the design's list before believing it gathered anything;
`_UPGRADE_ORDER` starts at WAR and the first step above PEACE is OPEN_BORDERS; `tools/dd_b_play.py` loads a save
copied into `<run>/saves/` before `start` ("Load a Campaign…" lists it); CLAUDE.md is patched on bytes and held
under 62,000 LF bytes by its own script's assert; STATUS holds 7 "▶ ▶ ▶" entries (session B archived); **stopping a
background commit orphans the hook** — git dies, `sh .git/hooks/pre-commit`, the pytest controller, its workers and
any headless engine run on (27 processes): find them by `ParentProcessId` from the hook's `sh` and stop the tree
before committing again, or let the commit finish; `test_ep_f4`'s `_decisive_win` rolls on `DECISIVE_ROLL` since
this session (unseeded, seed 261 left 69 of Mack's 900 to escape and failed the hook's first run).

**Session G's own traps (fresh):** the AI–AI poll's body is `_evaluate_ai_ai_triggers` — a gate on its outcomes wraps
it, never sits inside it (0a's alignment arm must still exclude the obstacle, the design ask must still pass);
`get_agenda_covets` already excludes an ALLY's soil, so `pact_with_the_coveted` reads the live deck and never undoes a
pact already standing; a `crisis_passed` with `cause: satisfied` after a treaty is the ally clause speaking — check
the pair's state before believing the want was won; `spawn_run(seed, 10000, 40)` from `tools.ai_v_sweep` gives a
seed's whole story in five seconds — the digest's `intents` (per court: design, against, weight, rung) and
`wars_opened` rows are the diagnosis; the census's `signed_cessions` consequence lines carry the indemnity ("Hanover
pays 243 gold"); `test_sf_lb2`'s caller census names the poll's body by function name; the Awakening's beats move
when a people's court is erased (the Pope's gone with Rome); CLAUDE.md sat at 61,988 LF bytes after this session's
trims (12 bytes of headroom — the next row trims first); STATUS holds 7 "▶ ▶ ▶" entries (session A archived).

**Session F's own traps (fresh):** a `gold` clause prices ZERO burden — the dialect's names are `gold_lump` (bilateral)
and `gold_indemnity` (settlement), `territory_cede` with `regions`; Russia's seat on the drawn map is **Vilna** (the
Alarm's `_seat` → `seat_as_metonym`), never St Petersburg; a vassal pair trades nothing (`calculate_trade_breakdown`
skips it) — a client-side trade price is an empty set; `filter_campaign_log` sits at EXACTLY 500 lines — a new
court-knowledge type joins `levee`'s line, never its own; `calculate_acceptance` is already 630+ lines (counted among
the 28); the Net components have a cross-file tripwire (`test_economy_ledger_reconciliation.EXPECTED_NET_SIGNS`) and
the scorer's components three set pins (`test_ca8_gate_closeout`, `test_common_peace_acceptance`,
`test_settlement_guided_terms_slice3`); the census pins are SEVENTEEN now (the sixteen `== N  # …` lines plus
`test_dy5`'s bare one) and `test_iq7`'s unexplained check names every slice tag; the carved people's scalar lives under
the vassal row's `carved_from`; the Neapolitans are already stirred by the carve (`AW.move` adds to a live row); a
Python patch script that inserts after an anchor is NOT idempotent when the new text begins with the anchor — guard
with `if new in text`; the Godot parse report regenerates with `Start-Process … --headless --quit --path
godot-client/project-sovereign --script ../../tools/godot_parse_check.gd` AFTER the `.gd` edits (exit 0, 13 KB).

**Session E's own traps (fresh):** the guided rows hang on `per_court_acceptance[]` (the confirm popup's
`_per_court_row`), each court's `demand_suggestions[]` — not on a `per_court_rows` key; `_demand_clause_label` is
the table's clause-words function in `settlement_actions`; `world._starting_controllers` is the Europe map's
starting-controller read (`get_starting_controllers()` bare is the legacy world's); a peace treaty has its OWN
trust reactions (Soult −5 on the Naples peace) — a trust pin reads against a control carve of the same board; the
threat slot caps at 100 (`min(100, before + 12)`); `display_nation` does not know a formed name — use
`formations.formed_display_name`; `formable_nations` templates are validated in the `validate_scenario` loop
(`_validate_crown_block` beside the `seeds` check), the top-level block in `_validate_crowns`; a new heraldry SVG
needs its `.svg.import` sidecar — a headless `--import` pass writes it (`Start-Process … --headless --import --path
godot-client/project-sovereign`), then `git add -f` both (the ignored `assets/`) and a line in
`THIRD_PARTY_LICENSES.md`; the parse report regenerates with `--script ../../tools/godot_parse_check.gd` AFTER the
`.gd` edits; the gift's two pins (`test_dy2` `TestTheEmperorsGift`) hold `a_victor_erects_a_crown` down — their
board is the AI road's live case; `CARVE_TAGS` + `CROWN_TAGS` in `test_nation_agendas_formables` (the catalogue
census 10, the Formables page 12); the jealousy council's stash is `world._pending_jealousy_turn_events`; the
seam-down strike keys on `crown.since == "DY-6"` (an older template keeps its place, its block struck); a
measure's four arms with ten harness seeds each ran 28 minutes alone, the series 3 beside it.

**Session D's, C's, B's, A's and the earlier traps:** unchanged from the prior prompts — read them in the archive's
copies (`git show 90bada87:docs/NEXT_SESSION_PROMPT.md` for session D's, `git show 2589f3c1:docs/NEXT_SESSION_PROMPT.md`
for session C's, `git show 93f82fb2:docs/NEXT_SESSION_PROMPT.md` for the earlier), every one still binding.

**Open with the user beyond session H's head (none blocks the deploy):** session G5's readings
(`DYNAMISM_SPEC.md` §7e — Switzerland bought on six unattended seeds; friedland's kingdom falls again; the gate's
read corrected in the session that tripped it; the ally's branch); session G4's five are RULED (§7e), session
G3's three and session G2's list are RULED (§7d); session G's four
readings above; session F's three levers (`DYNAMISM_SPEC.md` §6c); session E's four readings (`DYNAMISM_SPEC.md` §6b); session D's three
(the letter's floor; the levée's reach; the dial's ambient road); session C's five (the march does not visibly bleed
— the ulcer's teeth; the letters' seat at the desk; the bands' pace; the raised gate's clauses 2 and 3; the pacing
record's drift); session B's three (the envy's cap at the coerce floor too; the crowns after the gift; no second
great-power war on the 1805 board — the content levers); GRD-38; GRD-37; the design rows of `DESIGN_REFINEMENT.md`
§GRD; the flip's two readings (`AUTHORITY_CURRENCY_SPEC.md` §6.8.3); the Crown's readings (`EVENTS_SPEC.md` §18);
the road record's readings (`VP1_DESIGNS_SPEC.md` §14.6); S14d's A1; AO's three questions (`REFORMS_SPEC.md` §5a);
the crown term's level; SF-NAV-1-D1; Britain's letter without contact; the hook's remaining levers; the two
hash-seed orderings with no reader yet checked. (`test_ep_f4`'s flake is CLOSED — session G3's hook caught it and
its helper now rolls on a fixed seed.)

**After session H — the session plan (`docs/DYNAMISM_SPEC.md` §2b; no cuts without consent, spec §0):** the deploy
is the last session of the plan. **After the deploy:** S14k-3 (Spain alone), S16, S17c (`PRE_DEPLOY_PLAN.md` §2).

**Traps the rows have paid for (do not re-discover):** the ratchet has NO headroom — levers 231 of 231
(seams are named functions, zero-arg, in the module they gate), functions over 500 lines 28 of 28,
`WorldState.to_dict` 497 of 500 (every new field in an existing store), CLAUDE.md within 62,000 LF bytes
(27 bytes of headroom after session E's `crowns.py` row — the next row trims first), STATUS at most 7 "▶ ▶ ▶"
entries (archive the oldest to the top of `docs/archive/STATUS_2026_Q4.md` — session E archived THE LEDGER);
every `except Exception` must speak; a measure chain runs ALONE and no backend, test or deck edit lands while it
runs; **a sweep or driver PARENT runs PLAIN, never `-X utf8`**; **never pipe a measure's output through `tail`
into the task file**; a probe itself runs under `python -X utf8` when IT prints; the recorded boards' hold-list is
`tests/_oct27_seams.py` (it folds `tests/_t3_seams.py`'s rows — a new seam goes THERE); **a record superseded but
still pinned is KEPT under a dated or named file and its pins re-pointed**; the rig-record pins in
`test_ai_drill_fix_2026_09_27.py` re-link through `SERIES_BEFORE_*` constants when the live constant moves on; the
bytecode pins fail under the shell's `PYTHONDONTWRITEBYTECODE=1` (run pytest and the commit with `env -u
PYTHONDONTWRITEBYTECODE`); the driver reads `--seam`, never `INK_IRON_SEAMS`; every rig shim passes through `*a,
**k`; a rig re-run writes its OWN record (`--out`); the scenario and every asset sidecar sit under the ignored
`assets/` — `git add -f` them; the docs are CRLF or LF per file (STATUS, SYSTEMS_REFERENCE, MODDING_FORMAT, CLAUDE.md,
the archive CRLF — patched on bytes; DYNAMISM_SPEC, SAVE_FORMAT_REFERENCE and this prompt LF); the deck JSON files,
the scenario and the golden corpus are hand-formatted — insert text, never re-dump; the three decks are one deck,
in lockstep; commit with `env -u PYTHONDONTWRITEBYTECODE git commit -F <file>` from Bash in the background (the
hook runs ruff and the full suite, about 8.5 minutes; never `--no-verify`) and read the log's EXIT line; a test
module that opens a Godot WINDOW or starts a sandboxed backend joins `ENGINE_LANES["engine"]`; a `.gd` edit with
the morning's parse report FAILS the hook (regenerate `tools/godot_parse_report.json`); `tools/playtest_runs/` is
gitignored; `get_visible_enemies` is the PLAYER's fog; a rung's structured field reaches the executor only
through `enemy_ai.execute_admin_phase`'s whitelist; an UNQUOTED Bash heredoc runs every backticked name in
its body as a command — write every script with the Write tool; the cheapest proof that a change moves
nothing is the keyed world probe (`to_dict` per turn, one hash per top-level key, against a `git archive
HEAD` copy, `PYTHONHASHSEED=0`).
