"""Row FUN, Session FUN-B1 — "the field fights" (November 28, 2026): the
session's seam, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3 and §6, `SYSTEMS_REFERENCE.md` §243.
The one rule of the session that can move the board sits behind a named
zero-argument FUNCTION in `backend/game_logic/battle_field.py`
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With the row down a
battle is the one throw, as at the commit before (a9869089), and nothing of
the field is on the tableau's payload. A board recorded before the session
replays under the rules it was recorded under (`tests/_oct27_seams.py` folds
this row in). The seam also reads `battle_field.armed(world)` — the 1805
campaign's `battlefield` block arms the field; the bare flag world, the
tutorials and the legacy map carry none — and
`campaign_variance.campaign_is_served(world)`: a harness that builds its own
world keeps the one throw.

    FIELD     `the_field_fights`: a field battle of a played, armed campaign is
              fought on the field. Down: the one throw.

The SUITE holds it down a second way, through the environment
(`INK_IRON_FIELD=0`, `tests/conftest.py`), because that reaches a child
process and a sandboxed backend; `tests/test_funb1_the_field_fights.py` raises
it.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"

FUNB1_SEAMS_BY_ROW = {
    "FIELD": [f"{_M}:the_field_fights=False"],
}

FUNB1_SHIPPED_UP = tuple(FUNB1_SEAMS_BY_ROW)
FUNB1_SHIPPED_DOWN: tuple = ()

FUNB1_SEAMS_DOWN = [spec for row in FUNB1_SEAMS_BY_ROW for spec in FUNB1_SEAMS_BY_ROW[row]]

# (row, module, function) — read by `tests/test_funb1_the_field_fights.py`.
FUNB1_SEAM_FUNCTIONS = [("FIELD", _M, "the_field_fights")]
