"""Row FUN, Session FUN-5 — "the sea made plain" (December 12, 2026): the
session's seams, held DOWN.

`docs/NAVAL_SPEC.md` §22, `SYSTEMS_REFERENCE.md` §250. Each rule sits behind a
named zero-argument FUNCTION (`tools/playtest_driver.py --seam
MODULE:NAME=EXPR`). With both down the crossing gate judges as FUN-4
(30e83b5d) did, on the redrawn map:

    STRAITS   `seas.the_straits_are_crossed_like_rivers`: a strait is a road
              an enemy fleet closes only while it holds the strait's sea — no
              landing, no odds, no posture. Down: a strait is judged as a
              voyage (covered by posture, the 1.25 ratio, the shore rule).
    SEAS      `seas.a_fleet_counts_only_in_its_own_seas`: a fleet counts in
              the seas of the yards its court holds and its stations. Down:
              every fleet counts in every sea (FUN1-11: Britain shut the
              Bosphorus from the Channel).

The map's redraw (Constantinople in Europe, the Dardanelles' road, Stralsund
joined to Pomerania, Bonifacio and Messina straits) and the plain log stand
under both: they are the board and the words, not a rule to switch.
"""
from __future__ import annotations

_G = "backend.game_logic"

FUN5_SEAMS_BY_ROW = {
    "STRAITS": [f"{_G}.seas:the_straits_are_crossed_like_rivers=False"],
    "SEAS": [f"{_G}.seas:a_fleet_counts_only_in_its_own_seas=False"],
}

FUN5_SHIPPED_UP = tuple(FUN5_SEAMS_BY_ROW)
FUN5_SHIPPED_DOWN: tuple = ()

FUN5_SEAMS_DOWN = [spec for row in FUN5_SEAMS_BY_ROW for spec in FUN5_SEAMS_BY_ROW[row]]
