"""Row FUN, Session FUN-B6 — the decisive blow, the general, and Ulm
(December 6-7, 2026): the session's seams, held DOWN.

The plan the user approved in Plan Mode on December 6 (the proposal
`docs/GAMEPLAY_REVIEW_2026_11_28.md` §12; the landing record §13;
`SYSTEMS_REFERENCE.md` §248) built R1 "the decisive blow" (weight, the broken
line, the chase), R2 "the general is the man" (the eye) and R3 "earn Ulm" (the
road home and the line that says it; arm A measured after arm F), each behind
its own switch, and measured them against marks written before the data. Each
missed its point or broke a guard after tuning on dice 0-11, and the plan's
own rule took it out, code and switch: "A rule that misses its point or breaks
a guard after tuning on dice 0-11 is taken out, code and switch, and said, as
FUN-B4 did with its 50,000 change." What they were and how each missed:
§248 and `docs/BUG_FIXES.md` "Row FUN, Session FUN-B6". `FUNB6_TAKEN_OUT`
names them, and the session's tests pin that none is left behind.

Four rules stay, each behind a named zero-argument FUNCTION
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With all four down a battle,
its record and every turn of a campaign are FUN-B5's (87faa043) — proved first,
before any FUN-B6 rule was played (`tools/_funb6_fingerprint.py`,
`tools/_funb6_road.py`).

    SHARE    `a_further_gun_corps_tells_less` (the proposal's smaller item;
             FUN-B5's C3 missed — a second gun corps next door added more than
             the first): of a side's gun corps firing in from next door at one
             edge, the largest counts `EDGE_SHARE` of a gun on the field and
             each after it `SHARE_STEP` (0.25, tuned on dice 0-11) of the one
             before.
    SCREEN   `only_a_corps_covers_a_retreat` (`backend.models.world_state`;
             found in the sibling sweep of R3's retreat rule, December 7, and
             kept when that rule went — a defect of FUN-B5's): only a corps of
             the line covers a beaten corps' retreat — never a gun corps, a
             remnant, a broken or taken corps (the old ALLY COVERS RETREAT rule
             took any man of his nation beside him). The suite ALSO holds it
             down through the environment (`INK_IRON_RETREAT_COVER=0`,
             `tests/conftest.py`), as it holds the field and the gun corps'
             start down — every board recorded before the session reads as it
             was recorded; the session's own tests raise it.
    RIDERS   `the_chase_names_its_horse` (found in the sibling sweep of the
             session's chase line, December 7, and kept when the chase's haul
             went — a defect of FUN-B1's): the chase's hour line names the horse
             that rides ("Murat's horse rides down the beaten army"), where
             FUN-B1's line put the army's lead's name on another man's horse.
             Words only: no figure, event or block moves.
    GAVEWAY  `the_day_says_who_gave_way` (`backend.game_logic.combat`; found
             pressing the real game, December 7 — RIDERS's sibling sweep: a
             battle's words that say what did not happen; a defect older than
             the field): a tactical day whose loser the morale rule drives off
             says "Mack's army gives way." where its sentence said "Both armies
             remain in the field." and the next lines took him prisoner. Words
             only: no figure, flag or event moves.

SHARE and RIDERS read FUN-B1's own seam first (`the_field_fights`; the suite holds it
down through the environment): where no battle is fought on a field it never
bites.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"
_W = "backend.models.world_state"
_C = "backend.game_logic.combat"

FUNB6_SEAMS_BY_ROW = {
    "SHARE": [f"{_M}:a_further_gun_corps_tells_less=False"],
    "SCREEN": [f"{_W}:only_a_corps_covers_a_retreat=False"],
    "RIDERS": [f"{_M}:the_chase_names_its_horse=False"],
    "GAVEWAY": [f"{_C}:the_day_says_who_gave_way=False"],
}

FUNB6_SEAMS_DOWN = [spec for row in FUNB6_SEAMS_BY_ROW for spec in FUNB6_SEAMS_BY_ROW[row]]

# the battlefield's own (the fingerprint and the battle tests hold these)
FUNB6_FIELD_SEAMS_DOWN = [spec for spec in FUNB6_SEAMS_DOWN if spec.startswith(_M + ":")]

# (row, module, function) — read by the session's tests and tools.
FUNB6_SEAM_FUNCTIONS = [
    ("SHARE", _M, "a_further_gun_corps_tells_less"),
    ("SCREEN", _W, "only_a_corps_covers_a_retreat"),
    ("RIDERS", _M, "the_chase_names_its_horse"),
    ("GAVEWAY", _C, "the_day_says_who_gave_way"),
]

# The rules the measure took out (December 7), with their switches: none of
# these names is left in the game (row, module, the name).
FUNB6_TAKEN_OUT = [
    ("EYE", _M, "a_general_reads_the_field_as_he_is"),
    ("WEIGHT", _M, "weight_tells"),
    ("LINE", _M, "a_broken_line_gives_way"),
    ("CHASE", _M, "the_chase_hauls"),
    ("WAYHOME", _W, "a_beaten_army_has_a_road_home"),
    ("TOLD", _W, "the_read_back_says_his_road"),
]
