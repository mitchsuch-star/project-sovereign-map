# Row FUN, Session FUN-3 — the blind reading of the goal ladder (November 27, 2026)

**The rule, written before any data** (the plan approved in Plan Mode; `SYSTEMS_REFERENCE.md` §242.8):
three fresh readers (Sonnet) each get the desk's text — drawn as the card draws it — for turns 1–10 of a
commanded game on the historical seed (`tools/playtest_scripts/commanded_full40.json`), and answer, per
turn, "What is the next goal France is aiming for?". The key is written by `tools/_fun3_reading.py` from
the game's own payload before any reader runs: each turn's NEXT GOAL, and the list of the ladder's 13
goals. **The bar:** each reader 9 of 10 right, and no answer naming a goal not on the list; all three
readers. A second packet, from a crafted game, is read too when the commanded game never moves the ladder
in ten turns — the commanded game did move it (three goals in ten turns), so the crafted reading is
reported, never gated.

**The files:**
- `reading_packet.md` — what each reader was given (the brief and the ten cards; nothing else).
- `READING_KEY.md`, `reading_key.json` — the key, written by the tool before the readers ran.
- `round1_reader1.txt` … `round1_reader3.txt` — the three readers' answers, verbatim.
- `reading_packet_crafted.md`, `READING_KEY_CRAFTED.md`, `reading_key_crafted.json`, `crafted_reader1.txt` —
  the crafted game (France idle; Mack beaten on turn 3, Vienna taken on turn 6), one reader, reported.

**Frames from the real client** (`frames/`, `tools/dd_b_play.py`): `FUN3_01_board_hover_5120x1377.jpg` — the
card's two new lines and the board's hover at the user's 5120×1377, scale 1.8 (final words);
`FUN3_02_night_goal_morning_5120x1377.jpg` — turn 2's morning after a night that closed the battle of Swabia
(Berthier's note under the report: "A goal met is paid at once, Sire. The desk names the next one — hover it for
the whole ladder."; the report's line, verbatim in the run's state, said "Sire — a goal is met: Beat Mack — 2,000
gold paid. Next goal: take Vienna." — the words before FUN3-19 changed the dash to "(2,000 gold paid)");
`FUN3_03_slim_bar_1600x900.jpg` — the slim bar at 1600×900, scale 2.0 (its hover carries NEXT GOAL and the board,
FUN3-20); `FUN3_04_question_road_lines_5120x1377.jpg` — FUN3-26, pressed on the seed 'davout12' (one of five in 45
on which the dice make Davout question the army's task): Bernadotte's and Murat's lines in the log, after the
order's head, as Davout's window opens.

**The result (round 1, on the final tree):**

| Reader | Right of 10 | A goal the game does not have? | The extra question (reported): what IF JUDGED TODAY says on turn 4 |
|---|---|---|---|
| 1 | 10 | none | right — "1 point, still short of the 2 needed to be called an ascendant empire" |
| 2 | 10 | none | right — "an empire contested with 1 point, one short of the 2 needed to be ascendant" |
| 3 | 10 | none | right — the same |
| crafted 1 | 10 (reported) | none | — |

**The bar is met on round 1.** Reader 2 added the THEN goal in brackets on turns 1 and 10 ("Beat Mack (then
take Vienna)") — the next goal named first and right, so counted right.

**Before this round** the words were changed by the session's own press and review (no reader had seen
them): the score line from "(score 0; 2 for the ascendant empire) · judged at turn 44, Early July 1807" to
"(0 points; ascendant at 2)" (the card's height at the user's setup, FUN3-3; "points" by the review's lane
2, FUN3-19), and the progress words shortened ("not beaten yet", "still at war", "10 of 13 shut").
