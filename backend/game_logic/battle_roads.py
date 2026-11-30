"""Row FUN, Session FUN-B3 — "the roads onto the field": where a corps comes
onto a battlefield from, and when. Pure reads; no state, no dice.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.2 ("The direction you come from
is the flank you hit") and the plan the user approved in Plan Mode on November
29, 2026; the rules `docs/SYSTEMS_REFERENCE.md` §245; the field's own half is
`battle_field` (its law 12).

THE SIDE is read off the map the game already has — the registry's province
anchors, the points the client draws a corps at. A battle is fought in one
province (B) and the attacking lead comes at it from his own (L). Each side has
its OWN REAR: for the attacker the way back to L, for the defender the way on
from B, away from L. A corps that marched to the guns from province P comes
onto the field

    behind its own line   — P lies within 45 degrees of its side's own rear
    on its left / right   — P lies to that hand of a man facing the enemy
    behind the enemy      — P lies within 45 degrees of the enemy's rear

Quarters of ninety degrees, cut on the diagonals. No side at all — and the
battle is fought as before the session — where the lead stands in the battle's
own province (no road to read a hand off) or the map has no anchor for a
province.

THE HOUR is read off the march the game already rolls (the arrival roll of
`combat_executor._calculate_reinforcements`): a march won by `LAST_HOUR_MARGIN`
points or fewer is the game's own "last hour" — the sixth of eight — and every
`LAST_HOUR_MARGIN` points more brings the corps one hour sooner, the second
hour at best. So whatever already decides WHETHER a corps comes (its
commander's eye for a march, the ground it leaves, a friend to march to, a
written order) decides WHEN.
"""
from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

OWN, LEFT, RIGHT, BEHIND, FIELD = "own", "left", "right", "behind", "field"
ROADS = (OWN, LEFT, RIGHT, BEHIND)          # the roads a corps marches in by
FLANK_FROM = 45.0                           # degrees off its own rear: a flank road from here
REAR_FROM = 135.0                           # ... and a road behind the enemy from here
EARLIEST_HOUR = 2                           # a corps that marched is never there at dawn
LAST_HOUR = 6                               # `battle_field.LATE_HOUR`: "at the last hour"

Point = Tuple[float, float]


def hour_of(margin: int, step: int = 5, last: int = LAST_HOUR) -> int:
    """The hour a corps comes onto the field, off the points its march was won
    by (`score - threshold`, one or more for a corps that came). `step` is the
    game's own `battle_script.LAST_HOUR_MARGIN`."""
    step = max(1, int(step))
    sooner = max(0, int(margin) - 1) // step
    return max(EARLIEST_HOUR, int(last) - sooner)


def bearing(battle: Point, lead_from: Point, corps_from: Point, defending: bool) -> Optional[float]:
    """Degrees between a side's own rear and the province a corps marched from,
    seen from the battle: 0 straight behind its own line, +90 to ITS right
    hand as it faces the enemy, -90 to its left, 180 behind the enemy. None
    where there is no road to read it off. (The map's y runs south.)"""
    rear = (lead_from[0] - battle[0], lead_from[1] - battle[1])
    if defending:
        rear = (-rear[0], -rear[1])
    came = (corps_from[0] - battle[0], corps_from[1] - battle[1])
    if not (rear[0] or rear[1]) or not (came[0] or came[1]):
        return None
    facing = (-rear[0], -rear[1])
    right = (-facing[1], facing[0])          # the facing turned a quarter clockwise on a y-down map
    along = rear[0] * came[0] + rear[1] * came[1]
    across = right[0] * came[0] + right[1] * came[1]
    return math.degrees(math.atan2(across, along))


def road_of(battle: Optional[Sequence[float]], lead_from: Optional[Sequence[float]],
            corps_from: Optional[Sequence[float]], defending: bool) -> str:
    """The road a corps comes by — "own", "left", "right", "behind" in its OWN
    side's frame — or "" where the map cannot say."""
    if not battle or not lead_from or not corps_from:
        return ""
    angle = bearing((float(battle[0]), float(battle[1])), (float(lead_from[0]), float(lead_from[1])),
                    (float(corps_from[0]), float(corps_from[1])), bool(defending))
    if angle is None:
        return ""
    off = abs(angle)
    if off < FLANK_FROM:
        return OWN
    if off >= REAR_FROM:
        return BEHIND
    return RIGHT if angle > 0 else LEFT


def anchors_for(world, names: Sequence[str]) -> Dict[str, Point]:
    """The map's anchor for each of these provinces that has one. The 1805
    world reads the shared registry; a world with its own `grid_position`s and
    no registry entry (the legacy map) reads those — (row, col) turned to
    (x, y). A province with neither is left out."""
    keys = [str(name) for name in names if name]
    try:
        from backend.models.region import europe_province_anchors
        table = europe_province_anchors()
    except Exception as exc:                 # no registry on this install: no roads, and it is said
        from backend.errors import report
        report(exc, "battle_roads.anchors_for: the registry's anchors")
        table = {}
    if keys and all(key in table for key in keys):
        return {key: (float(table[key][0]), float(table[key][1])) for key in keys}
    # ONE source for one battle: pixels and grid ranks are never mixed
    out: Dict[str, Point] = {}
    for key in keys:
        region = world.get_region(key) if world is not None and hasattr(world, "get_region") else None
        grid = getattr(region, "grid_position", None) if region is not None else None
        if isinstance(grid, (list, tuple)) and len(grid) >= 2:
            out[key] = (float(grid[1]), float(grid[0]))
    return out
