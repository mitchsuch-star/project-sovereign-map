"""Row FUN, Session FUN-B2 — "the order of battle and the hand" (November 28,
2026): the session's seams, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6, `SYSTEMS_REFERENCE.md` §244.
Each rule of the session that can move the board sits behind a named
zero-argument FUNCTION in `backend/game_logic/battle_field.py`
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With both rows down a
field battle is FUN-B1's, loss for loss (78c65219): every part of a line fights
at one pace, no battle waits for the player's card, no commander holds or
spends the battle's points, and a field battle that does not decide opens the
old table's day. A board recorded before the session replays under the rules
it was recorded under (`tests/_oct27_seams.py` folds these rows in).

    NATURE    `a_wing_fights_by_its_nature`: a part's commander sets its pace
              as the man he is (law 8). Down: every part at one pace.
    HAND      `the_hand_is_given`: a key battle the player orders waits for his
              card and stops for his words, and both commanders hold the
              battle's points (laws 9 to 11). Down: no battle waits, no point
              is held or spent.
    NODAY     `a_field_battle_opens_no_day`: a battle fought on the field
              opens no day of clashes on the old table — its eight hours are
              the day. Down: a field battle that hangs opens the table's day.

All read FUN-B1's own seam first (`the_field_fights`; the suite holds it down
through the environment): where no battle is fought on a field none bites.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"

FUNB2_SEAMS_BY_ROW = {
    "NATURE": [f"{_M}:a_wing_fights_by_its_nature=False"],
    "HAND": [f"{_M}:the_hand_is_given=False"],
    "NODAY": [f"{_M}:a_field_battle_opens_no_day=False"],
}

FUNB2_SHIPPED_UP = tuple(FUNB2_SEAMS_BY_ROW)
FUNB2_SHIPPED_DOWN: tuple = ()

FUNB2_SEAMS_DOWN = [spec for row in FUNB2_SEAMS_BY_ROW for spec in FUNB2_SEAMS_BY_ROW[row]]

# (row, module, function) — read by `tests/test_funb2_the_hand_on_the_field.py`.
FUNB2_SEAM_FUNCTIONS = [("NATURE", _M, "a_wing_fights_by_its_nature"),
                        ("HAND", _M, "the_hand_is_given"),
                        ("NODAY", _M, "a_field_battle_opens_no_day")]
