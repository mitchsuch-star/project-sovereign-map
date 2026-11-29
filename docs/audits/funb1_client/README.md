# Row FUN, Session FUN-B1 — the field fights: the screen's record (November 28, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §243; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B1".
This folder holds what the battle window was seen to do.

## The walks of record

`tools/funb1_field_walk.py` fights five battles fresh on the 1805 board — a campaign the game holds, the field
up, through the real attack road — and plays them in the real battle window (`scenes/battle_field.tscn`) in
fourteen shots, in a real window parked off the desktop. Every claim is read off the engine's own record of what
the window showed (never a picture). All claims hold at all three window shapes:

| record | window | interface |
|---|---|---|
| `walk_record_1600x900_100.json` | 1600 × 900 | 100% |
| `walk_record_1600x900_200.json` | 1600 × 900 | 200% (a view of 800 × 450) |
| `walk_record_5120x1440_180.json` | 5120 × 1440 | 180% (the first player's setup) |

`staged_battles_manifest.json` — the five battles: the dice kept and why each was kept (a great battle won with
a pursuit; a small battle; the enemy's attack thrown back, the player defending; another court's battle; a day
of battle that hangs).

The fourteen shots: the great battle in full · skipped · skipped then replayed · raised settled · at speed ×2 ·
"last frame only" · reduce motion · text at 130% · the same payload with no record (the old table plays) · the
small battle · the enemy's attack thrown back · the watched battle · the day of battle in full (the field, then
the table and its choices) · the day raised settled.

What is claimed of each: nothing of the result before it is watched; the field covers the whole window as it
opens, in every hour and at the end; the hours in order, each with the record's own line and clock; each side's
losses never falling and ending on the battle's own totals; the pursuit told as its own beat; the player's line
along the bottom and the field turned to his left and right; at the end, every block on the field, no name over
another, the banner over no name (or at the head in the battle's name's place), the head's words clear of each
other, the end's words whole with the game's own reasons among them; the hour's line clear of the buttons; Close
closes once; at every hour's rest — before the first hour and at the end of each, read off the field's own
layout of its hours — no name over another and none over a standing block, and each name where that layout
says as the window opens (FUNB1-29); the pace (a small battle within 12 seconds, a great one within 34, speed ×2 in six tenths of it);
no engine error or warning line but the two at quit that are older than this work.

To walk again:

    .venv/Scripts/python.exe tools/funb1_field_walk.py --stage <payloads>
    .venv/Scripts/python.exe tools/funb1_field_walk.py --walk <payloads> --out <dir> --windowed --size 5120x1440 --scale 1.8 --time-scale 4

The suite runs the same walk headless (`tests/test_funb1_the_field_on_screen.py`).

The three walks were walked again after FUNB1-28 (every colour of the field from the shared palette) and
FUNB1-29 (where a commander's name stands), and the records and frames 01–06, 11 and 12 here are theirs.
Frames 07–10 are from the press in the real game, before both: the skip hint there is a shade darker than
it ships, and the names in frames 07 and 09 stand by the rule FUNB1-29 replaced.

## The press in the real game

`tools/dd_b_play.py` at 5120 × 1440, 180%, a rolled campaign seed, three runs: the opening attack on the field;
a click to skip; Replay; the day's table after it; "Attack again" — the second clash on the field; the decided
day; Close, and the goal told then; End Turn; Charles's attack on Masséna opened from the enemy's list,
mirrored; the day's table; Continue. The last run: 0 script errors, 0 engine errors.

Found there, and fixed: the field did not cover the window (FUNB1-6 — frame 08 is what was seen); a locket drawn
at no size wrote an engine error line once a battle (FUNB1-7); a battle watched from the enemy's list was played
a second time after Continue (FUNB1-8).

## Frames

| frame | what it shows |
|---|---|
| `frames/FUNB1_01_great_battle_hour_2_5120x1440.jpg` | The great battle of Swabia in its second hour: the lines, the reserve going in, each corps' colours and commander, the hour's line. |
| `frames/FUNB1_02_great_battle_end_5120x1440.jpg` | Its end: the beaten army gone to the rear, the victor on its ground, the horse ridden on; the banner; what decided the day, the pursuit's line, Berthier, the enemy's voice, the game's own reasons. |
| `frames/FUNB1_03_enemy_attack_thrown_back_1600x900.jpg` | The enemy's attack on two French corps (the player defends, his line along the bottom): the wings wheeled onto the attacker's flanks, their colours upright. |
| `frames/FUNB1_04_enemy_attack_end_1600x900.jpg` | Its end: no name over another. |
| `frames/FUNB1_05_end_at_200_percent_1600x900.jpg` | The end on a small window at 200%: the banner at the head, the losses clear of it, the field with a third of the window, the game's reasons whole (FUNB1-9). |
| `frames/FUNB1_06_small_battle_end_1600x900.jpg` | A small battle's end ("Neither line broke before night."). |
| `frames/FUNB1_07_real_game_the_field_covers_5120x1440.jpg` | The real game: the field covers the whole window. |
| `frames/FUNB1_08_real_game_before_the_cover_fix_5120x1440.jpg` | The real game BEFORE the fix: the log readable beside the field, the battle's report already written in it. |
| `frames/FUNB1_09_real_game_enemy_attack_mirrored_5120x1440.jpg` | The real game: Charles's attack on Masséna at Milan, opened from the enemy's list. |
| `frames/FUNB1_10_real_game_days_table_after_the_field_5120x1440.jpg` | The real game: a key battle that does not decide — after the field, the old table with the day's choices (until FUN-B2). |
| `frames/FUNB1_11_before_the_first_hour_5120x1440.jpg` | The great battle before its first hour, at the first player's screen: the reserve's two names whole, each beside its blocks (FUNB1-29 — "Murat · Bold" had been cut off by the Emperor's portrait). |
| `frames/FUNB1_12_enemy_attack_opens_at_200_percent_1600x900.jpg` | The enemy's attack before its first hour on a small window at 200%: a corps that stands on both wings wears its name under the larger of the two (FUNB1-29). |
