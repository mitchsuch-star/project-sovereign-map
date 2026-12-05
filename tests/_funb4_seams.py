"""Row FUN, Session FUN-B4 — "the hand on the defence" (November 30, 2026):
the session's seam, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6, `SYSTEMS_REFERENCE.md` §246.
The session's rule sits behind a named zero-argument FUNCTION in
`backend/game_logic/battle_field.py` (`tools/playtest_driver.py --seam
MODULE:NAME=EXPR`). With it down a turn, its battles and their records are
FUN-B3's (4904cb8d): a pitched battle that begins while the turn turns is
fought by the marshal alone.

    TURN      `the_hand_reaches_the_turn`: a pitched battle the player's
              marshal LEADS — as attacker or as defender — that begins while
              the turn turns waits for the player's card and stops for his
              words; the turn is fought ahead on a copy of the board, stops at
              that battle's door, and goes on after his last word. Down: the
              marshal commands it, as FUN-B2 left it (the user's "Marshal
              commands", November 28, 2026, with the hand there homed here).

The approved plan's decision 1 — the 50,000 count taking in the corps standing
in the battle's province — was measured and NOT kept (the rule written before
its data: kept only if France's forty-turn result stays inside 23–28 on all
three commanded runs; it read 18 / 28 / 28 — `tools/_funb4_band_count_2026_11_
30.json`), and its code was removed, so it has no seam.

It reads FUN-B1's own seam first (`the_field_fights`; the suite holds it down
through the environment): where no battle is fought on a field it never bites.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"

FUNB4_SEAMS_BY_ROW = {
    "TURN": [f"{_M}:the_hand_reaches_the_turn=False"],
}

FUNB4_SHIPPED_UP = tuple(FUNB4_SEAMS_BY_ROW)
FUNB4_SHIPPED_DOWN: tuple = ()

FUNB4_SEAMS_DOWN = [spec for row in FUNB4_SEAMS_BY_ROW for spec in FUNB4_SEAMS_BY_ROW[row]]

# (row, module, function) — read by `tests/test_funb4_the_hand_on_the_defence.py`.
FUNB4_SEAM_FUNCTIONS = [("TURN", _M, "the_hand_reaches_the_turn")]
