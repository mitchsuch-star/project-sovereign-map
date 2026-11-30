"""Row FUN, Session FUN-B3 — "the roads onto the field" (November 29, 2026):
the session's seams, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.2 and §6, `SYSTEMS_REFERENCE.md` §245.
Each rule of the session sits behind a named zero-argument FUNCTION in
`backend/game_logic/battle_field.py` (`tools/playtest_driver.py --seam
MODULE:NAME=EXPR`). With every row down a field battle, its card, its end
screen and the retreat after it are FUN-B2's (89425a0c): every corps on the
field from dawn or at the sixth hour, no flank hit by a road, no road closed,
every corps counted whole, "Neither line broke before night." alone, no gift
shown, a block of horse fighting as a block of foot. A board recorded before the session replays under the rules it was
recorded under (`tests/_oct27_seams.py` folds these rows in).

    ROADS     `a_corps_comes_by_its_road`: a corps comes onto the field by the
              road its row carries and in its own hour (law 12). Down: on the
              field from dawn, or at the sixth hour where hardest pressed.
    FLANK     `a_road_hits_the_flank`: the enemy blocks of a part a corps came
              in on from a flank or the rear lose heart as flanked. Down: a
              road moves where and when a corps comes in, and no more.
    CUT       `a_corps_behind_closes_the_road`: a beaten army may not retreat
              into the province an enemy corps came from behind it. Down: the
              retreat's rules as they were.
    FIGURE    `the_men_shown_are_the_men_who_fought`: the end screen and "Why:"
              count the men who stood on the field. Down: every corps whole.
    LOSTLINE  `a_day_lost_says_how`: a day lost with no army driven off says
              how, in the field's line. Down: the line as it was.
    GIFT      `a_gift_is_shown_where_it_tells`: a corps' row carries its
              commander's gift where it told, and his title. Down: none.
    HORSE     `the_horse_charges` (the user's word, November 29, 2026: "do
              cavalry behave differently? if not, assure they do"): shaken men
              break at a charge; horse behind the enemy is held back there
              until loosed. Down: a block of horse fights as a block of foot.

All read FUN-B1's own seam first (`the_field_fights`; the suite holds it down
through the environment): where no battle is fought on a field none bites.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"

FUNB3_SEAMS_BY_ROW = {
    "ROADS": [f"{_M}:a_corps_comes_by_its_road=False"],
    "FLANK": [f"{_M}:a_road_hits_the_flank=False"],
    "CUT": [f"{_M}:a_corps_behind_closes_the_road=False"],
    "FIGURE": [f"{_M}:the_men_shown_are_the_men_who_fought=False"],
    "LOSTLINE": [f"{_M}:a_day_lost_says_how=False"],
    "GIFT": [f"{_M}:a_gift_is_shown_where_it_tells=False"],
    "HORSE": [f"{_M}:the_horse_charges=False"],
}

FUNB3_SHIPPED_UP = tuple(FUNB3_SEAMS_BY_ROW)
FUNB3_SHIPPED_DOWN: tuple = ()

FUNB3_SEAMS_DOWN = [spec for row in FUNB3_SEAMS_BY_ROW for spec in FUNB3_SEAMS_BY_ROW[row]]

# (row, module, function) — read by `tests/test_funb3_the_roads_to_the_field.py`.
FUNB3_SEAM_FUNCTIONS = [("ROADS", _M, "a_corps_comes_by_its_road"),
                        ("FLANK", _M, "a_road_hits_the_flank"),
                        ("CUT", _M, "a_corps_behind_closes_the_road"),
                        ("FIGURE", _M, "the_men_shown_are_the_men_who_fought"),
                        ("LOSTLINE", _M, "a_day_lost_says_how"),
                        ("GIFT", _M, "a_gift_is_shown_where_it_tells"),
                        ("HORSE", _M, "the_horse_charges")]
