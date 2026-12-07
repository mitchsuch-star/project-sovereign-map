"""Row FUN, Session FUN-B5 — "the guns" (December 5, 2026): the session's
seams, held DOWN.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §12, `SYSTEMS_REFERENCE.md` §247. Each of
the session's rules sits behind a named zero-argument FUNCTION
(`tools/playtest_driver.py --seam MODULE:NAME=EXPR`). With all of them down a
battle, its record and the campaign's start are FUN-B4's (168b8278): a gun
corps on the field fights in the line as a block of foot, guns next door do
nothing unless they answered the call, and no power starts 1805 with a gun
corps on the map — proved first, before any gun rule was played
(`tools/_funb5_fingerprint.py`, `tools/_funb5_road.py`).

    GUNS      `the_guns_stand_back`: a gun corps with a line to stand behind
              is a BATTERY behind one part of it — it fires into the part in
              front and the parts beside, muskets do not reach it, and the
              men under it lose heart. Every seam below needs this one.
    EDGE      `the_guns_fire_from_next_door`: a gun corps in a province beside
              the battle's fires in from its own side's edge — heart only.
    PLACE     `the_guns_place_is_chosen`: the card (else the lead's nature)
              gives each battery its part, and brings up or keeps next door
              a gun corps that answered the call.
    MASS      `the_guns_mass`: "Mass the guns" moves nothing — every gun that
              can bear turns its fire on the part named until the next stop.
    DUEL      `the_guns_duel`: guns fire at guns; the harder hit falls silent.
    OVERRUN   `the_horse_takes_the_guns`: a battery whose line is gone is
              ridden down where enemy horse stands.
    SQUARE    `the_guns_break_the_square`: men in square lose heart half
              again as fast under the guns.
    NATURE    `commanders_mass_their_guns`: a commander left to it masses his
              guns at a stop as the man he is.
    CORPS     `every_corps_brings_guns` (the user's word, December 5: "give
              all units some guns just make the main gun units do more"):
              every corps that is not a battery brings guns of its own, which
              stand in its line and take a little heart from the enemy line
              in front of it each hour. Heart alone; never massed, never from
              next door, never the part beside.
    START    `the_gun_corps_stand` (`backend.models.world_state`): each great
              power's gun corps stands on the map when a campaign of 1805
              begins. The suite ALSO holds it down through the environment
              (`INK_IRON_GUN_CORPS=0`, `tests/conftest.py`), as it holds the
              field down — every board recorded before the session boots as
              it was recorded; the session's own tests raise it.
    SHAKEN   `a_shaken_army_is_told_as_shaken` (December 6, a fault of
              FUN-B1's words found in the real game): a lead who came onto
              the field near his breaking point and went in the first two
              hours is said to have been shaken when the day began, not to
              have given way "under its losses". Words alone.
    LATE     `a_corps_the_day_ended_before_never_came` (December 6, a fault of
              FUN-B1's and FUN-B3's record found in the real game): a corps
              still off the field when the day ended is not said to have come
              up - not by Berthier, not by the command window, not by a rescue
              in the book of incidents (which moves a marshal's bond).

The road and the fingerprint were proved first against the first ten rows;
the press's two fixes (SHAKEN, LATE) changed what FUN-B4's battles SAY - the
one line in 252 of the 1,308 kept battles, a rescue that never happened in
two of the three road campaigns - and both were read again, on December 6,
with all twelve down.

They read FUN-B1's own seam first (`the_field_fights`; the suite holds it down
through the environment): where no battle is fought on a field none of the
eight battlefield seams ever bites.
"""
from __future__ import annotations

_M = "backend.game_logic.battle_field"
_W = "backend.models.world_state"

FUNB5_SEAMS_BY_ROW = {
    "GUNS": [f"{_M}:the_guns_stand_back=False"],
    "EDGE": [f"{_M}:the_guns_fire_from_next_door=False"],
    "PLACE": [f"{_M}:the_guns_place_is_chosen=False"],
    "MASS": [f"{_M}:the_guns_mass=False"],
    "DUEL": [f"{_M}:the_guns_duel=False"],
    "OVERRUN": [f"{_M}:the_horse_takes_the_guns=False"],
    "SQUARE": [f"{_M}:the_guns_break_the_square=False"],
    "NATURE": [f"{_M}:commanders_mass_their_guns=False"],
    "CORPS": [f"{_M}:every_corps_brings_guns=False"],
    "START": [f"{_W}:the_gun_corps_stand=False"],
    "SHAKEN": [f"{_M}:a_shaken_army_is_told_as_shaken=False"],
    "LATE": [f"{_M}:a_corps_the_day_ended_before_never_came=False"],
}

FUNB5_SHIPPED_UP = tuple(FUNB5_SEAMS_BY_ROW)
FUNB5_SHIPPED_DOWN: tuple = ()

FUNB5_SEAMS_DOWN = [spec for row in FUNB5_SEAMS_BY_ROW for spec in FUNB5_SEAMS_BY_ROW[row]]

# the battlefield's own (the fingerprint and the battle tests hold these; the
# start's seam moves no battle fought from a kept set-up)
FUNB5_FIELD_SEAMS_DOWN = [spec for spec in FUNB5_SEAMS_DOWN if spec.startswith(_M + ":")]

# (row, module, function) — read by `tests/test_funb5_the_guns.py` and the tools.
FUNB5_SEAM_FUNCTIONS = [
    ("GUNS", _M, "the_guns_stand_back"),
    ("EDGE", _M, "the_guns_fire_from_next_door"),
    ("PLACE", _M, "the_guns_place_is_chosen"),
    ("MASS", _M, "the_guns_mass"),
    ("DUEL", _M, "the_guns_duel"),
    ("OVERRUN", _M, "the_horse_takes_the_guns"),
    ("SQUARE", _M, "the_guns_break_the_square"),
    ("NATURE", _M, "commanders_mass_their_guns"),
    ("CORPS", _M, "every_corps_brings_guns"),
    ("START", _W, "the_gun_corps_stand"),
    ("SHAKEN", _M, "a_shaken_army_is_told_as_shaken"),
    ("LATE", _M, "a_corps_the_day_ended_before_never_came"),
]

# Every corps' own guns alone, held DOWN: the fence of the tests that read a
# GUN CORPS' rules by themselves (a crafted battle's exact figures were taken
# before every corps had guns), and of FUN-B1's and FUN-B4's own files, whose
# battles have no gun corps and so never met the session's other seams.
FUNB5_CORPS_GUNS_DOWN = list(FUNB5_SEAMS_BY_ROW["CORPS"])


# ── The guns on the MAP (December 5, 2026 — the user: "does the ai effectivley
# fight these battles are there cheese methods or faults") ───────────────────
# Six rules the trials' fourteen campaigns asked for - and a seventh the real
# game asked for on December 6 - each behind its own
# function in `backend.models.world_state`; each also falls with the start's
# seam (it returns `the_gun_corps_stand()`), so a board recorded before the
# session — replayed with START down — plays without them. Kept APART from the
# rows above: the fingerprint, the road and the first measure were recorded
# against the first ten (and read again, December 6, with all twelve).
#
#     COVER   `the_line_covers_its_guns`: an attack named at a gun corps falls
#             on the strongest corps of its nation in its province that is no
#             gun corps.
#     FOLLOW  `the_guns_go_with_their_line`: a gun corps is never driven off a
#             field by itself; it stays behind its line, or goes with its lead -
#             (December 6) or, its lead not driven off, with the strongest corps
#             of its line that was.
#     HOME    `guns_next_door_keep_their_ground`: a gun corps that came to a
#             battle from next door is not driven out of its own province.
#     FLOOR   `a_gun_corps_is_no_remnant`: the fate of a cornered marshal waits
#             on a gun corps under 1,500 men, not under 5,000.
#     PARK    `a_gun_park_has_a_ceiling`: 60 guns; a levy that does not fit is
#             refused, and every levy selector passes a full park over.
#     KEEP    `the_courts_keep_their_guns_with_the_line`: a court never ships
#             its gun corps, and steps it back to its foot when it stands
#             alone beside an enemy corps; (December 6) its guns march to the
#             nearest army of their line, rally with it when driven back, and
#             are not walked off from it alone - nor left alone by its line.
#     ROAD    `a_lone_gun_corps_closes_no_road` (December 6, the user: "without
#             obvious cheese"): a province whose only enemy corps are gun corps
#             is a road still to a beaten army - read as if they were not there.
FUNB5_MAP_SEAMS_BY_ROW = {
    "COVER": [f"{_W}:the_line_covers_its_guns=False"],
    "FOLLOW": [f"{_W}:the_guns_go_with_their_line=False"],
    "HOME": [f"{_W}:guns_next_door_keep_their_ground=False"],
    "FLOOR": [f"{_W}:a_gun_corps_is_no_remnant=False"],
    "PARK": [f"{_W}:a_gun_park_has_a_ceiling=False"],
    "KEEP": [f"{_W}:the_courts_keep_their_guns_with_the_line=False"],
    "ROAD": [f"{_W}:a_lone_gun_corps_closes_no_road=False"],
}
FUNB5_MAP_SEAMS_DOWN = [spec for row in FUNB5_MAP_SEAMS_BY_ROW for spec in FUNB5_MAP_SEAMS_BY_ROW[row]]
FUNB5_MAP_SEAM_FUNCTIONS = [(row, _W, specs[0].split(":", 1)[1].split("=", 1)[0])
                            for row, specs in FUNB5_MAP_SEAMS_BY_ROW.items()]
