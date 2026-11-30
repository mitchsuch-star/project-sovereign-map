# Row FUN, Session FUN-B3 — the roads onto the field: the screen's record (November 29, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §245; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B3".
This folder holds what the battle window was seen to do when corps come onto the field by their roads.

## The walk of record

`tools/funb3_roads_walk.py --stage` has four real conversations of a battle with the game — the opening battle
(Ney on Mack) ordered through the real `/command`, answered through the real `/battle_hand`, this session's
rules up — and `--walk` plays them in the real battle window (`scenes/battle_field.tscn`) by pressing the
panel's own buttons, in ten shots at three shapes of window. Every claim is read off the engine's own record of
what the window showed (never a picture); FUN-B2's claims hold for these battles too. The text is the game's
own default size, 115 %.

| shot | scene | window | interface |
|---|---|---|---|
| `roads__full`, `roads__text_130`, `seat__card`, `behind__full`, `horse__full` | see below | 1600 × 900 | 100% (one with text at 130%) — the panel under the field |
| `roads__wide`, `behind__wide`, `horse__wide` | | 5120 × 1440 | 180% (the first player's setup) — the panel beside the field |
| `roads__small`, `behind__small` | | 1600 × 900 | 200% (a view of 800 × 450) |

The four scenes: **roads** — the opening as the map has it, every hour watched, no word given (Davout comes up
behind Ney's line, Lannes and the Guard on the right in the second hour, Murat's horse on the right in the
fifth); **seat** — the same card with Davout sent to the centre, then left to Ney; **behind** — Davout stands
at Munich, behind Mack, and every march arrives: he comes up behind Mack's line and Mack's road back is
closed; **horse** — every march arrives early, Murat's horse is loosed at the first stop it is offered, and
its charge is seen and said.

`walk_record.json` is the walk's record (10 shots, engine exit 0, 0 script errors, 0 shots with a claim that fails; walked in a real window at a time scale of 1.5); `staged_conversations_manifest.json` the four
conversations and why each was kept.

What is claimed of each, on top of FUN-B2's claims: the card's closed places are closed and say the game's own
reason; a corps still on the road is not drawn, and each one waits at an edge with its hour wherever the sheet
has the room; no mark lies over a name, a standing block or another mark; a mark is gone the hour after its
corps came, and none stands once the day is over; a corps is not seen before its hour and stands on the field
from it; a corps that came up behind the enemy stands behind his line; the panel says where and when each
corps comes; the card says each road and cuts no line. Each claim was shown able to fail
(`tests/test_funb3_the_roads_on_screen.py::TestAClaimThatCannotFailIsNoClaim`).

## The frames

Chosen from the walk in a real window (every hour pictured; all of them looked at, at the three shapes), the blind readers' pictures, and the real game pressed
by its test.

- `frames/FUNB3_01_real_game_the_card_5120x1440.jpg` — the real game at 5120 × 1440, 1.8: the card — each corps says where it comes onto the field and in which hour; the names wait at the field's edges.
- `frames/FUNB3_02_real_game_the_first_hour_who_is_still_to_come_5120x1440.jpg` — the real game: the first hour — the panel says where and when each corps still on the road comes.
- `frames/FUNB3_03_real_game_the_end_the_men_who_stood_on_the_field_5120x1440.jpg` — the real game: the end — "65,700 men, of 100,000 in their corps"; the line that says why names the road.
- `frames/FUNB3_04_real_game_the_card_at_200_percent_1600x900.jpg` — the real game at 1600 × 900, 200 %: the card shows one corps at a time and scrolls (a road's line is a scroll away).
- `frames/FUNB3_05_walk_hour_2_each_corps_by_its_road_5120x1440.jpg` — the walk: the second hour — Davout comes up behind Ney's line, Lannes and the Guard on the right; the road each came by is drawn, and the marks stand through the hour.
- `frames/FUNB3_06_walk_hour_5_the_horse_comes_up_and_is_held_back_5120x1440.jpg` — the walk: the fifth hour — "Murat's horse comes up on Ney's right and is held back.".
- `frames/FUNB3_07_readers_picture_round_1_hour_2.jpg` — the blind readers' picture, round 1 (missed): the second hour as the first build showed it — no mark left, a faint trail.
- `frames/FUNB3_08_readers_picture_round_2_hour_2.jpg` — the blind readers' picture, round 2 (met): the same hour on the changed screen.
- `frames/FUNB3_09_walk_a_corps_behind_the_enemy_the_card_5120x1440.jpg` — the walk: Davout at Munich — "Comes up behind Mack's line in the second hour, from Munich, and closes his road back.".
- `frames/FUNB3_10_walk_a_corps_behind_the_enemy_stands_behind_his_line_5120x1440.jpg` — the walk: the first stop — Davout's corps stands behind Mack's line, his name beside his blocks.
- `frames/FUNB3_11_walk_the_horse_loosed_at_the_first_stop_5120x1440.jpg` — the walk: "You loose the horse on the left." — Murat's horse in the line.
- `frames/FUNB3_12_walk_the_horses_charge_in_its_hour_5120x1440.jpg` — the walk, November 30 (the picture replaced: see "The horse as it is seen" below): "Murat's horse charges Mack's shaken right: it breaks and runs." — every squadron of the block has gone in, onto the ground the broken wing held; the dust lies where it struck.
- `frames/FUNB3_13_walk_the_card_1600x900.jpg` — the walk at 1600 × 900: the card, the panel under the field.
- `frames/FUNB3_14_walk_the_card_at_200_percent_1600x900.jpg` — the walk at 1600 × 900, 200 %: one mark has room at its own edge; the others are not drawn.
- `frames/FUNB3_15_walk_the_horse_rides_at_the_line_and_does_not_fire_5120x1440.jpg` — the walk, November 30: the sixth hour on the left — one squadron of Murat's horse at Mack's line, dust where it strikes, the other in its place; no smoke on the horse, smoke on the foot beside it.
- `frames/FUNB3_16_walk_the_horse_rides_at_the_line_1600x900.jpg` — the same at 1600 × 900: the fifth hour.

## The horse as it is seen (November 30, 2026)

The user at his own play of this build, word for word: **"they just shoot like normal units in the visual"**
(`docs/BUG_FIXES.md` FUNB3-48; `docs/SYSTEMS_REFERENCE.md` §245.12). The field had laid a volley's smoke for
every block that stood before the enemy, horse and foot alike. Now a block of horse is laid none: its squadrons
ride at the enemy's line and back, by turns, and the charge the game records sends every squadron in at once.

The two `horse` shots were walked again in a real window after the change
(`walk_record_horse_2026_11_30.json`: engine exit 0, no script error, no claim that fails; time scale 1.5), with
the walk's new claims (`funb2_hand_walk._horse_played`, read off the field's own record of how it drew each
hour): no block of horse is given a volley; a steady block of horse before the enemy rides; the charge is
drawn, its squadrons out of the line when it is looked at (a second picture of that hour, at 0.81 of it); a
block of foot before the enemy still fires. `FUNB3_12` (replaced), `FUNB3_15` and `FUNB3_16` are from that walk.
The other eight shots were not walked in a window again: the whole walk was run headless on the finished code
by its test (`tests/test_funb3_the_roads_on_screen.py`), every claim holding.

## The blind reading (rule 2)

`tools/_funb3_readers_2026_11_29.json` keeps both rounds word for word. Round 1 missed (3, 3 and 4 of 4): the
Guard, which comes from the right and is held back, was read as coming from the bottom. Round 2, on the
changed screen, met (4, 4 and 4 of 4; the reader shown the field alone, 4 of 4). `FUNB3_07` and `FUNB3_08` are
the same hour as each round's readers saw it.
