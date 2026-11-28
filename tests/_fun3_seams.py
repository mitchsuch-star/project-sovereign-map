"""Row FUN, Session FUN-3 — "goals" (November 27, 2026): the session's seams,
held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_25.md` §3 item 1 and §5, `SYSTEMS_REFERENCE.md`
§242. The only rule of the session that can move the board sits behind a named
zero-argument FUNCTION in `backend/game_logic/goal_ladder.py`
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With the row down the
board plays as the commit before (666a1cec): goals are still met, closed and
told — the desk's lines, the GOAL MET box and the morning report's line move
no corps and no die, by design — but nothing is paid. A board recorded before
the session replays under the rules it was recorded under
(`tests/_oct27_seams.py` folds this row in). The seam also reads
`goal_ladder.armed(world)` — the 1805 campaign's `goals` block arms the ladder;
the bare flag world, the tutorials and the legacy map carry none.

    PAY       `goals_pay_their_rewards`: a goal met pays its reward (gold to the
              chest; an authority reward through `standing.move`). Down: met,
              closed and told, nothing paid.
"""
from __future__ import annotations

_M = "backend.game_logic.goal_ladder"

FUN3_SEAMS_BY_ROW = {
    "PAY": [f"{_M}:goals_pay_their_rewards=False"],
}

FUN3_SHIPPED_UP = tuple(FUN3_SEAMS_BY_ROW)
FUN3_SHIPPED_DOWN: tuple = ()

FUN3_SEAMS_DOWN = [spec for row in FUN3_SEAMS_BY_ROW for spec in FUN3_SEAMS_BY_ROW[row]]

# (row, module, function) — read by `tests/test_fun3_goals.py`.
FUN3_SEAM_FUNCTIONS = [("PAY", _M, "goals_pay_their_rewards")]
