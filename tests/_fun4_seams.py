"""Row FUN, Session FUN-4 — "the turn diet" (December 8, 2026): the session's
seams, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P3/P6 and §5, `SYSTEMS_REFERENCE.md`
§249. Each part sits behind a named zero-argument FUNCTION
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With all six down a turn
reads as FUN-B6 (76ab6b2b) told it: the box's whole digest and the log's whole
morning report, every letter opening as it did, no marks, no strip, no system
asleep, THE PEACE's definition on its line.

    ENVOYS    `envoys.the_letters_wait_in_one_list`: a free letter (open
              borders, a pact, a gift, an offer of alliance) waits in the one
              Envoys list and never opens itself; the desk counts it on one
              Envoys line, the End Turn warning leaves it out.
    HEAD      `turn_head.the_report_is_five_lines`: the End Turn report opens
              on five lines at most, the rest folded; the log prints the five.
    MARKS     `turn_marks.the_turn_is_told_on_the_map`: the turn's marks stand
              on the map until the next End Turn.
    STRIP     `coming.the_strip_is_shown`: the strip of what is coming.
    WAKE      `wake.systems_wake_when_they_matter`: a system's marks wait until
              it first touches France.
    PEACE     `today.the_peace_line_defines_in_its_hover`: THE PEACE's
              titled-province definition rides its hover.

None of them moves a board: they change what is told and when a letter opens,
never what a court, a corps or a die does — the France band reads the same
with all six down and all six up (`tools/_fun4_band_measure.py`).
"""
from __future__ import annotations

_G = "backend.game_logic"

FUN4_SEAMS_BY_ROW = {
    "ENVOYS": [f"{_G}.envoys:the_letters_wait_in_one_list=False"],
    "HEAD": [f"{_G}.turn_head:the_report_is_five_lines=False"],
    "MARKS": [f"{_G}.turn_marks:the_turn_is_told_on_the_map=False"],
    "STRIP": [f"{_G}.coming:the_strip_is_shown=False"],
    "WAKE": [f"{_G}.wake:systems_wake_when_they_matter=False"],
    "PEACE": [f"{_G}.today:the_peace_line_defines_in_its_hover=False"],
}

FUN4_SHIPPED_UP = tuple(FUN4_SEAMS_BY_ROW)
FUN4_SHIPPED_DOWN: tuple = ()

FUN4_SEAMS_DOWN = [spec for row in FUN4_SEAMS_BY_ROW for spec in FUN4_SEAMS_BY_ROW[row]]
