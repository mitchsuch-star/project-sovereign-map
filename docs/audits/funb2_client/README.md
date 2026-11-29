# Row FUN, Session FUN-B2 — the order of battle and the hand: the screen's record (November 28–29, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §244; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B2".
This folder holds what the battle window was seen to do while a battle waits for the player.

## The walks of record

`tools/funb2_hand_walk.py --stage` has seven real conversations of a battle that waits with the game — the
opening battle (Ney on Mack) ordered through the real `/command`, answered through the real `/battle_hand` — and
`--walk` plays them in the real battle window (`scenes/battle_field.tscn`) by pressing the panel's own buttons,
in thirteen shots. At every press what the window sends is checked against what the game was sent; every claim is
read off the engine's own record of what the window showed (never a picture). The text is the game's own default
size, 115 %. All claims hold at all three window shapes:

| record | window | interface |
|---|---|---|
| `walk_record_1600x900_100.json` | 1600 × 900 | 100% — the panel under the field |
| `walk_record_1600x900_200.json` | 1600 × 900 | 200% (a view of 800 × 450) — the panel under the field, in its short words |
| `walk_record_5120x1440_180.json` | 5120 × 1440 | 180% (the first player's setup) — the panel beside the field |

`staged_conversations_manifest.json` — the seven conversations and why each was kept.

The records here are the walks shot AFTER the session's review (November 29, 2026; `SYSTEMS_REFERENCE.md`
§244.10): the card's data now holds our army alone, and the enemy's blocks and names are laid with the first hour.

The thirteen shots: the whole of it (a seat changed, a plan set and taken back, Fight, a word at each stop, on to
the end) in full · with each round skipped by a click · with text at 130% · the Guard kept for the second stop
and sent in at the centre · left to the marshal from the card · called off from the card · broken off at the
first stop · a click on the field names the wing · the keyboard (Enter, the digits) · the whole of it again in a
window of 5120 × 1440 at 1.8 · and in one of 1600 × 900 at 200%, that one with text at 130% too · and Fight
pressed into a game that does not answer (the panel says so, can be pressed again, and Esc puts the window away).

What is claimed of each: the card stands before the first hour, our line laid and nothing of the enemy's army
on the field or in the card's data; every block and every name of the record stands on the field from the first
hour on;
every button says what it will do; the chosen place of each corps is marked and is the game's; the Guard's
places in the line are closed and say why; no line of the card is cut off; the panel stands beside the field on
a wide window and under it on any other, never over it, and carries the one speed button where it stands under;
the field keeps its size and the panel its place from the card to the last word; the window cannot be closed
while the battle waits; a round stops at its stop and no hour is played twice; at a stop the points, the words
that can be given and the words already given are the game's, and the line under the field says the word just
given; a block a word sends in stands where it was sent; in every hour each wing of both armies stands as its
commander fights it and his name says so; the end shows Close and Replay and no panel.

## The real game

Pressed with `tools/dd_b_play.py` at 5120 × 1440 / 1.8 (two runs) and at 1600 × 900 / 200% (one run), a rolled
campaign seed each. What it found is rows FUNB2-23 to FUNB2-26 of the ledger — the first of them that after the
last hour and Close the battle came up again and played from its first hour. The real game is now pressed by a
test at both window shapes: `tests/test_dd_b_the_client_hands.py::TestRowFunB2TheHandInTheRealGame` and
`::TestRowFunB2TheHandAtTheSmallWindow`.

## The frames (`frames/`)

| frame | what it shows |
|---|---|
| `FUNB2_01` | The real game at the first player's setup, after the review's fixes: the card beside the field. The Guard's line stands under its buttons, whole; Fight says when the battle will stop ("after hour 3 and after hour 6 — unless an army gives way first"). |
| `FUNB2_02` | The first stop, after the review's fixes: the words as numbered buttons, the points left, Break off the attack · Leave the rest to Ney · Go on. |
| `FUNB2_03` | A wing told to hold by a click on that third of the field: "You tell Lannes to hold on the right." under the field and on the panel; his name reads "holds". |
| `FUNB2_04` | The end: the panel gone, the result and why. |
| `FUNB2_05` | End Turn: the enemy's attack on Bernadotte at Franconia, on the field BEFORE the enemy's list. |
| `FUNB2_06` | The enemy's list, after that battle's window closed. |
| `FUNB2_07` | The small window (1600 × 900 at 200%): the card under the field, one corps' row at a time. |
| `FUNB2_08` | The small window: the Guard sent in at the centre. |
| `FUNB2_09` | The small window: the end — "You sent in the Guard at the centre after the third hour." |
| `FUNB2_10` | Before the fix (FUNB2-23): the Guard's line cut off at the panel's edge. |
| `FUNB2_11`, `FUNB2_12` | The walk at 5120 × 1440: hour 2 (Davout holds on the left, Ney and Lannes press) and hour 8 (nightfall). |
| `FUNB2_13`, `FUNB2_14` | What a reader of rule 2 was shown: Play 1 above Play 2 at the same hour — and the same with every name painted out. |
| `FUNB2_15` | The walk's thirteenth shot (FUNB2-33): Fight pressed into a game that does not answer — "Request failed to send. Press again, or press Esc to put the battle away." The buttons are live again; Esc then puts the window away. |
| `FUNB2_16` | The real game, the first hour (FUNB2-31): the enemy's line and its commander's name are laid when the first hour brings them — the card held our army alone. |
| `FUNB2_17` | The small window's card as it stands (FUNB2-39, ruled): the centre commander's name on the reserve's little flag. Two ways of avoiding it were built and measured, and each lost names elsewhere. |

`FUNB2_03` to `FUNB2_12` are from before the review's fixes; what they show stands unchanged.

## The readers (rule 2 of the measure)

`tools/_funb2_measure.py --plays` lays the two plays of each battle, `tools/_funb2_readers_pictures.py` makes the
pictures, and every answer of the sixty readings is kept word for word in `tools/_funb2_readers_2026_11_28.json`.
Rounds 1 and 2 missed on the choice of battles; round 3 was met by three readers, ten of ten each
(`SYSTEMS_REFERENCE.md` §244.5).
