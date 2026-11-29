"""Row FUN, Session FUN-B1 — "the field fights" (November 28, 2026).

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3 and §6 (the review the user
adopted with "Yes, start FUN-B1"); the rules `docs/SYSTEMS_REFERENCE.md` §243.
The user's words: "look at the battles please its just numbers ticking look at
dominokn 4 another lowe budget game we want massive improvments".

A battle fought ON A FIELD. Three PARTS — left, centre, right, named in the
attacker's own frame (his left faces the defender's right) — and a reserve
behind each line. Each corps stands as one to four BLOCKS. The day is eight
HOURS. Each hour the blocks in a part exchange fire; a block that has bled
enough WAVERS, then BREAKS and leaves the line; a part with no line left is
CARRIED and its victor turns on the flank of the part beside it; a commander
feeds his reserve by his nature; an army GIVES WAY when the game's own morale
law says it would rout on the losses so far — and by nothing else. What it
returns is what the resolver asked for — each side's losses — with each corps'
share of them and an hour-by-hour RECORD the client plays.

The laws of this module:

1. The field replaces ONLY the resolver's two loss figures
   (`combat.CombatResolver.resolve_battle`). Morale, the outcome's class, the
   forced retreat, capture, pursuit, the reports, the day of battle and the AI
   all read those two figures as they always did.
2. The same law, in space and in time. `combat._calculate_casualties` says a
   side loses `0.15 x enemy strength / own strength` of its men in a battle
   (0.6 at most), times its price. Said another way: a side's loss is the
   ENEMY'S FIRE over its own per-man worth. Here that is paid hour by hour and
   part by part — the fire being that of the blocks actually in the line there
   — so a day in which every block stands in line and none breaks ends on the
   resolver's own figures.
3. Golden rule 1. No bonus is worked out here. The two strengths and the two
   prices arrive from the resolver, made of `marshal.get_attack_modifier` /
   `get_defense_modifier`, the dice, the ground and the skills, as before.
4. Golden rule 5. Both sides are deployed, fed and broken by the same rules;
   the commander's nature is the only thing that differs.
5. Its own dice. ONE draw is taken from the battle's stream (or the module
   `random` on an unseeded board) and seeds a private stream, so the count of
   draws made here never moves a later roll of that battle.
6. Ints only in the record (the tableau's payload is not float-stripped), and
   nothing here is saved: the record rides the reply's `battle_diorama`.
7. The field never shows a verdict the game does not give (FUNB1-4). Who
   leaves the field is the resolver's morale law's to say, on the day's whole
   losses; so (a) nothing but that law makes an army give way here — a centre
   driven in and a wing gone are losses and flanks, not a rout; (b) the last
   block of a side's line wavers and STANDS (an army the game finds standing
   is on the field at dusk); and (c) a day whose army gave way at an hour the
   day's final losses do not bear out is fought again, on the same dice, with
   that army holding until a later hour (`fight`). Measured before the rule:
   in 31 of 100 battles the field showed an army running that the game then
   found standing (`tools/_funb1_measure.py`, the agreement line).

Armed like `fear` and `goals`: the 1805 campaign's `battlefield` block. The
bare flag world, the tutorials and the legacy map author none and keep the one
throw byte for byte. And only where a campaign is PLAYED
(`campaign_variance.campaign_is_served`), so a harness that builds its own
world keeps the series it pins.
"""
from __future__ import annotations

import os
import random
import zlib
from typing import Any, Callable, Dict, List, Optional, Sequence

from backend.display_names import humanize_entity_name

STORE_KEY = "battlefield"
RECORD_VERSION = 1

SIDES = ("attacker", "defender")
PARTS = ("left", "centre", "right")           # the attacker's own frame
RESERVE, OFF, REAR = "reserve", "off", "rear"
STEADY, WAVERING, BROKEN = 0, 1, 2

_DEFAULTS = {"hours": 8, "block_men": 8000}
_BOUNDS = {"hours": (4, 12), "block_men": (2000, 20000)}
MAX_BLOCKS_A_CORPS = 4

# The resolver's own law (`combat._calculate_casualties`): 15% of a side's men
# at even strength, 60% at most.
DAY_RATE = 0.15
DAY_CAP = 0.6

# The field's own figures — settled by `tools/_funb1_measure.py` against the
# rule written before its data (SYSTEMS_REFERENCE §243.4): in each band of
# odds the attacker wins within five points in a hundred of how often the one
# throw gives him the day, and each side's losses stay within a tenth.
TEMPO = 1.02             # the day's price against the one throw's
TILT = 0.15              # an hour's fortune in one part, either way
WAVER_FIRE = 1.0         # a wavering block's fire (it wavers; it still fires)
FLANK_FIRE = 1.15        # the fire of a block that has turned a flank
NERVE_PER_LOSS = 1.4     # nerve lost for each hundredth of a block's men lost
WAVER_MARGIN = 20        # a block wavers this far above the nerve it breaks at
DAWN_NERVE = 10          # ... and stands at least this far above it when the day opens
FLANKED_NERVE = 3        # nerve lost for each hour with an enemy on the flank
NEIGHBOUR_NERVE = 5      # ... and for each block of its own part already gone
BLOCK_SPENT = 0.6        # a block that has lost this share of its men is gone
LATE_HOUR = 6            # "came up at the last hour"
ROUT_HOURS = 2           # the hours a beaten army is chased
LOSER_REST = 1.0         # of the day's price still unpaid, what the beaten side pays in them
VICTOR_REST = 1.0        # ... and the victor: both pay the rest of the throw's price, no more
ROUT_HORSE = 1.15        # the beaten side's share with fresh horse behind it
GAIN_SCALE = 900         # ground gained for a hundredth more of the enemy's line lost
GAIN_AN_HOUR = 16        # ... in one hour, at most (of a hundred: the part carried)
GAIN_TOLD = 7            # an hour's gain worth a line of its own

# kind -> (the feature of one part, the word for the other two, the defender's
# edge there, his edge elsewhere). The three edges average one: the ground
# shifts the defender's advantage between the parts and never changes its sum.
_GROUND = {
    "plains": ("village", "open", 1.06, 0.97),
    "forest": ("wood", "open", 1.16, 0.92),
    "hills": ("ridge", "slope", 1.16, 0.92),
    "mountains": ("heights", "pass", 1.20, 0.90),
    "urban": ("town", "fields", 1.20, 0.90),
    "river_crossing": ("ford", "stream", 0.80, 1.10),
}

_WHERE = {
    "village": "by the village", "open": "in the open", "wood": "in the wood",
    "ridge": "on the ridge", "slope": "on the slope", "heights": "on the heights",
    "pass": "in the pass", "town": "in the town", "fields": "in the fields",
    "ford": "at the ford", "stream": "along the stream",
}

_ORDINALS = ("", "first", "second", "third", "fourth", "fifth", "sixth", "seventh",
             "eighth", "ninth", "tenth", "eleventh", "twelfth")


# ═══════════════════════════════════════════════════════════════════════
# The seam, and the arming
# ═══════════════════════════════════════════════════════════════════════

def the_field_fights() -> bool:
    """FUN-B1's seam — a FUNCTION, not a module lever (the code-health ratchet
    caps those). Up: in a played campaign whose scenario authors the
    `battlefield` block, a field battle is fought on the field. Down: every
    battle is the one throw, as before the session.

    It is held down two ways: a tool's `--seam
    backend.game_logic.battle_field:the_field_fights=False`, and the
    environment (`INK_IRON_FIELD=0`). The suite pins the second
    (`tests/conftest.py`) as it pins the scenario and the seed, because a
    variable reaches what a patch cannot — the driver's children and the
    sandboxed backends — so every board recorded before the field replays
    under the rules it was recorded under; the field's own tests raise it."""
    return os.environ.get("INK_IRON_FIELD", "") != "0"


def _int_or(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):   # FUNB1-13: a save's `Infinity` is a float JSON reads
        return int(default)


def clean_block(raw: Any) -> Optional[Dict[str, int]]:
    """The `battlefield` block, clamped (`modding/validator.py` reports the
    same bounds). None when absent or not a mapping — the field stays off."""
    if not isinstance(raw, dict):
        return None
    out: Dict[str, int] = {}
    for key, default in _DEFAULTS.items():
        lo, hi = _BOUNDS[key]
        out[key] = max(lo, min(hi, _int_or(raw.get(key, default), default)))
    return out


def _moments(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    if not isinstance(value, dict):
        value = {}
        world.moments = value
    return value


def install(world, data: Dict[str, Any]) -> None:
    """`WorldState.from_dict`, beside the other installs: a save's
    `moments.battlefield` is the store; a scenario's top-level `battlefield`
    is the authored block. Writes NOTHING on a world that authors none."""
    data = data or {}
    moments = data.get("moments")
    saved = moments.get(STORE_KEY) if isinstance(moments, dict) else None
    block = clean_block(saved.get("block") if isinstance(saved, dict) else None)
    if block is None:
        block = clean_block(data.get(STORE_KEY))
    if block is None:
        return
    _moments(world)[STORE_KEY] = {"block": block}


def backfill(world, scenario_data: Dict[str, Any]) -> bool:
    """A save of a scenario that NOW authors the block, from before the field,
    gains it on load (`save_manager._backfill_battlefield`). A save carrying a
    store is never overwritten."""
    if armed(world):
        return False
    block = clean_block((scenario_data or {}).get(STORE_KEY))
    if block is None:
        return False
    _moments(world)[STORE_KEY] = {"block": block}
    return True


def store(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    value = value.get(STORE_KEY) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


def armed(world) -> bool:
    return bool(store(world).get("block")) if world is not None else False


def rule(world, key: str) -> int:
    block = store(world).get("block") or {}
    return _int_or(block.get(key), _DEFAULTS[key])


def fights(world) -> bool:
    """Is a field battle of this world fought on the field? The seam, the
    scenario's block and a campaign the game itself holds — all three."""
    if world is None or not the_field_fights() or not armed(world):
        return False
    from backend.game_logic.campaign_variance import campaign_is_served
    return campaign_is_served(world)


# ═══════════════════════════════════════════════════════════════════════
# What the executor hands over
# ═══════════════════════════════════════════════════════════════════════

def corps_row(marshal, men: float, lead: bool, late: bool, world=None,
              rout_base: int = 25) -> Dict[str, Any]:
    """One corps as the field reads it: plain reads of the marshal, and the
    men he ENGAGED (the executor's `_committed_weight` — the split's own
    arithmetic)."""
    from backend.display_names import nature_of
    nature = str(getattr(getattr(marshal, "personality", ""), "value",
                         getattr(marshal, "personality", "")) or "").lower()
    sovereign = bool(getattr(marshal, "is_sovereign", False))
    if sovereign and world is not None and getattr(marshal, "nation", None) != getattr(
            world, "player_nation", None):
        nature = "aggressive"            # an enemy sovereign plays bold (`nature_of`)
    arm = ("cavalry" if getattr(marshal, "cavalry", False)
           else "artillery" if getattr(marshal, "artillery", False) else "infantry")
    return {
        "name": str(getattr(marshal, "name", "") or ""),
        "nation": str(getattr(marshal, "nation", "") or ""),
        "men": max(0, int(men)),
        "arm": arm,
        "nature": nature,
        "nature_shown": str(nature_of(marshal, world).get("nature") or ""),
        "morale": max(0, min(100, _int_or(getattr(marshal, "morale", 100), 100))),
        "rout_at": _int_or(marshal.get_rout_threshold(rout_base)
                           if hasattr(marshal, "get_rout_threshold") else rout_base, rout_base),
        "lead": bool(lead),
        "sovereign": sovereign,
        "late": bool(late),
    }


def setup(world, region: str, terrain: str, attacker: List[Dict[str, Any]],
          defender: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The field as it stands before the first hour — what `fight` reads, and
    where it leaves what was fought (`setup["fought"]`)."""
    return {
        "hours": rule(world, "hours"),
        "block_men": rule(world, "block_men"),
        "region": str(region or ""),
        "terrain": str(terrain or ""),
        "attacker": [dict(row) for row in attacker if int(row.get("men") or 0) > 0],
        "defender": [dict(row) for row in defender if int(row.get("men") or 0) > 0],
    }


def ground_of(terrain: str, region: str) -> Dict[str, Any]:
    """The province's ground laid over the three parts. Which part holds the
    feature is the province's own — the same field every time it is fought."""
    kind = str(terrain or "")
    feature, plain, edge, elsewhere = _GROUND.get(kind, ("open", "open", 1.0, 1.0))
    at = PARTS[zlib.crc32(f"{region}|{kind}".encode("utf-8")) % len(PARTS)]
    return {
        "kind": kind,
        "features": {part: (feature if part == at else plain) for part in PARTS},
        "edge": {part: int(round((edge if part == at else elsewhere) * 100)) for part in PARTS},
    }


def _share_out(total: int, weights: Sequence[float]) -> List[int]:
    """`total` split by `weights` in whole men that sum to it (largest
    remainder; ties to the earlier)."""
    total = max(0, int(total))
    if not weights:
        return []
    whole = float(sum(weights)) or 1.0
    exact = [total * float(w) / whole for w in weights]
    out = [int(x) for x in exact]
    order = sorted(range(len(out)), key=lambda i: (-(exact[i] - out[i]), i))
    for i in order[:max(0, total - sum(out))]:
        out[i] += 1
    return out


class _Block:
    __slots__ = ("id", "side", "corps", "arm", "men0", "lost", "mood", "at", "was",
                 "flank", "free", "flanked", "wavered", "fresh", "has")

    def __init__(self, block_id: str, side: int, corps: int, arm: str, men: int):
        self.id = block_id
        self.side = side
        self.corps = corps
        self.arm = arm
        self.men0 = max(1, int(men))
        self.has = max(0, int(men))            # what it can lose (a share of nothing loses nothing)
        self.lost = 0.0
        self.mood = STEADY
        self.at = OFF
        self.was = ""
        self.flank = False
        self.free = False
        self.flanked = 0
        self.wavered = False
        self.fresh = 1.0

    @property
    def men(self) -> int:
        return max(0, self.men0 - int(self.lost))


# ═══════════════════════════════════════════════════════════════════════
# The day
# ═══════════════════════════════════════════════════════════════════════

class _Field:
    """One battle's field. Side 0 attacks, side 1 defends."""

    def __init__(self, setup_: Dict[str, Any], bodies: Sequence[float],
                 strength: Sequence[float], price: Sequence[float], rng,
                 routs: Sequence[Optional[Callable[[int, int], bool]]],
                 not_before: Sequence[int] = (1, 1)):
        self.hours = max(1, _int_or(setup_.get("hours"), _DEFAULTS["hours"]))
        self.block_men = max(1, _int_or(setup_.get("block_men"), _DEFAULTS["block_men"]))
        source = rng if rng is not None else random
        self.rng = random.Random(source.getrandbits(64))        # law 5
        self.rows = [[dict(row) for row in setup_.get(name) or []] for name in SIDES]
        self.pool = [max(1, int(bodies[0])), max(1, int(bodies[1]))]
        self.strength = [max(1.0, float(strength[0])), max(1.0, float(strength[1]))]
        self.price = [max(0.0, float(price[0])), max(0.0, float(price[1]))]
        self.routs = list(routs) + [None, None]
        self.not_before = [int(not_before[0]), int(not_before[1])]   # law 7(c)
        self.spent: Optional[int] = None
        self.ground = ground_of(setup_.get("terrain"), setup_.get("region"))
        self.blocks: List[_Block] = []
        for side in (0, 1):
            self._raise(side)
        self.per_man = [self.strength[s] / float(sum(b.men0 for b in self._of(s)) or 1)
                        for s in (0, 1)]
        self.lost = [0.0, 0.0]
        self.carried: Dict[str, int] = {}
        self.stood: Dict[tuple, bool] = {}
        self.gone: Dict[tuple, int] = {}
        self.gave_way: Optional[int] = None
        self.gave_way_hour = 0
        self.first_carry: Dict[int, tuple] = {}
        self.turned: Dict[int, bool] = {}
        self.hour = 0
        self.push = {part: 0 for part in PARTS}   # + : the attacker gains ground
        self.events: List[Dict[str, Any]] = []
        self.timeline: List[Dict[str, Any]] = []
        for side in (0, 1):
            self._deploy(side)
        self.opening = {b.id: b.at for b in self.blocks}
        self.edge = self._edges()

    # ── the men ──────────────────────────────────────────────────────────

    def _of(self, side: int) -> List[_Block]:
        return [b for b in self.blocks if b.side == side]

    def _engaged(self, side: int, part: str) -> List[_Block]:
        return [b for b in self.blocks if b.side == side and b.at == part and b.mood != BROKEN]

    def _lead(self, side: int) -> Dict[str, Any]:
        for row in self.rows[side]:
            if row.get("lead"):
                return row
        return self.rows[side][0] if self.rows[side] else {"name": "", "nature": ""}

    def _raise(self, side: int) -> None:
        rows = self.rows[side]
        if not rows:
            rows.append({"name": "", "nation": "", "men": self.pool[side], "arm": "infantry",
                         "nature": "", "nature_shown": "", "morale": 100, "rout_at": 25,
                         "lead": True, "sovereign": False, "late": False})
        shares = _share_out(self.pool[side], [max(1, int(r["men"])) for r in rows])
        for index, (row, men) in enumerate(zip(rows, shares)):
            row["men"] = men
            count = max(1, min(MAX_BLOCKS_A_CORPS, int(round(men / float(self.block_men)))))
            row["blocks"] = []
            for part_men in _share_out(men, [1] * count):
                block = _Block(f"{'ad'[side]}{len(self._of(side))}", side, index,
                               str(row.get("arm") or "infantry"), part_men)
                self.blocks.append(block)
                row["blocks"].append(block.id)

    def _deploy(self, side: int) -> None:
        """The lead's corps in the centre, the next two on the wings, the rest
        — and the horse, and a sovereign's corps that is not the lead — in
        reserve. A line of three blocks or more leaves no part empty."""
        rows = self.rows[side]
        order = sorted(range(len(rows)),
                       key=lambda i: (not rows[i].get("lead"), -int(rows[i]["men"]), rows[i]["name"]))
        line: List[int] = []
        reserve: List[int] = []
        for i in order:
            row = rows[i]
            if row.get("late"):
                continue                                   # off the field until his hour
            if not row.get("lead") and (row.get("arm") == "cavalry" or row.get("sovereign")):
                reserve.append(i)
            else:
                line.append(i)
        reserve += line[3:]
        line = line[:3]
        if not reserve and len(line) == 3:
            spare = sum(len(rows[i]["blocks"]) for i in line[:2])
            if spare >= 4:                                 # the line can spare a reserve
                reserve.append(line.pop())
        mine = ("centre", "right", "left") if side == 0 else ("centre", "left", "right")
        by_id = {b.id: b for b in self.blocks}
        for slot, i in enumerate(line):
            for block_id in rows[i]["blocks"]:
                by_id[block_id].at = mine[slot]
        for i in reserve:
            for block_id in rows[i]["blocks"]:
                by_id[block_id].at = RESERVE
        in_line = [b for b in self._of(side) if b.at in PARTS]
        if len(in_line) >= 3:
            for part in mine[1:]:
                if any(b.at == part for b in in_line):
                    continue
                fullest = max(mine, key=lambda p: (sum(1 for b in in_line if b.at == p), p == "centre"))
                donors = [b for b in in_line if b.at == fullest]
                if len(donors) >= 2:
                    donors[-1].at = part
        for b in self._of(side):
            if b.at in PARTS:
                self.stood[(side, b.at)] = True

    # ── an hour ──────────────────────────────────────────────────────────

    def play(self) -> None:
        for hour in range(1, self.hours + 1):
            self.hour = hour
            self.events = []
            self.edge = self._edges()
            self._arrive()
            self._wheel()
            for side in (0, 1):
                self._commit(side)
            self._exchange()
            self._moods()
            self._carry()
            loser = self._gives_way()
            if loser is not None:
                self.gave_way, self.gave_way_hour = loser, hour
                self.events.append({"t": "give_way", "side": SIDES[loser]})
                self._break_up(loser)
            elif hour == self.hours:
                self.events.append({"t": "night"})
            self._tell()
            if loser is not None:
                self._rout(loser)
                break

    def _arrive(self) -> None:
        """A corps that came up at the last hour. The game counts the weight it
        brings — already cut for its lateness — for the WHOLE battle, so it
        goes straight into the line where its side is hardest pressed and gives
        in the hours left what the line gave in the day (FUNB1-5: fed in a
        block an hour from the reserve, it brought a third of that)."""
        if self.hour != min(LATE_HOUR, self.hours):
            return
        for side in (0, 1):
            for row in self.rows[side]:
                if not row.get("late"):
                    continue
                held = [p for p in PARTS if self._engaged(side, p)] or ["centre"]
                part = min(held, key=lambda p: (self._balance(side, p), p != "centre", p))
                for b in self._of(side):
                    if b.id in row["blocks"] and b.at == OFF:
                        b.at = part
                        b.fresh = self.hours / float(self.hours - self.hour + 1)
                self.stood[(side, part)] = True
                self.events.append({"t": "arrive", "side": SIDES[side], "corps": row["name"],
                                    "part": part})

    def _edges(self) -> Dict[str, float]:
        """The ground in each part, as a factor on the defender's fire and worth
        there — scaled over where his line STANDS so that it averages one. The
        ground moves the resolver's terrain bonus between the parts and adds
        nothing to it (law 3; FUNB1-5: unscaled, a defender standing only where
        the heights were had a fifth more than the game gave him)."""
        raw = self.ground["edge"]
        stand = {part: sum(b.men0 for b in self._engaged(1, part)) for part in PARTS}
        whole = float(sum(stand.values()))
        if whole <= 0.0:
            return {part: 1.0 for part in PARTS}
        mean = sum(raw[part] * stand[part] for part in PARTS) / whole
        return {part: raw[part] / mean for part in PARTS}

    def _fire(self, side: int, blocks: List[_Block], part: str) -> float:
        """The fire of a side's line in one part."""
        total = 0.0
        for b in blocks:
            total += (b.men0 * (WAVER_FIRE if b.mood == WAVERING else 1.0)
                      * (FLANK_FIRE if b.flank else 1.0) * b.fresh)
        if side == 1:
            total *= self.edge[part]
        return total * self.per_man[side]

    def _worth(self, side: int, part: str) -> float:
        """A man's worth where he stands: what the enemy's fire is spread over."""
        worth = self.per_man[side]
        if side == 1:
            worth *= self.edge[part]
        return max(worth, 1e-9)

    def _exchange(self) -> None:
        self.edge = self._edges()
        base = DAY_RATE * TEMPO / float(self.hours)
        best = ("", 0)
        for part in PARTS:
            ours, theirs = self._engaged(0, part), self._engaged(1, part)
            if not ours or not theirs:
                continue
            tilt = self.rng.uniform(1.0 - TILT, 1.0 + TILT)
            fire = [self._fire(0, ours, part) * tilt, self._fire(1, theirs, part) / tilt]
            stood = [float(sum(b.men for b in ours)) or 1.0, float(sum(b.men for b in theirs)) or 1.0]
            before = list(self.lost)
            self._bleed(0, ours, base * self.price[0] * fire[1] / self._worth(0, part))
            self._bleed(1, theirs, base * self.price[1] * fire[0] / self._worth(1, part))
            gain = ((self.lost[1] - before[1]) / stood[1]) - ((self.lost[0] - before[0]) / stood[0])
            step = max(-GAIN_AN_HOUR, min(GAIN_AN_HOUR, int(round(gain * GAIN_SCALE))))
            self._shift(part, step)
            if abs(step) > abs(best[1]):
                best = (part, step)
        if best[0] and abs(best[1]) >= GAIN_TOLD:
            side = 0 if best[1] > 0 else 1
            head = max(self._engaged(side, best[0]), key=lambda b: (b.men, b.id))
            self.events.append({"t": "gain", "side": SIDES[side], "part": best[0],
                                "corps": self.rows[side][head.corps]["name"]})

    def _shift(self, part: str, step: int) -> None:
        self.push[part] = max(-90, min(90, self.push[part] + int(step)))

    def _bleed(self, side: int, blocks: List[_Block], men: float) -> None:
        """`men` lost by this side, spread over `blocks` by their strength;
        the guns, behind the line, take half (as `_distribute_casualties`)."""
        room = self.pool[side] * DAY_CAP * max(self.price[side], 1e-9) - self.lost[side]
        men = max(0.0, min(float(men), room))
        if men <= 0.0 or not blocks:
            return
        weights = [b.men * (0.5 if (b.arm == "artillery"
                                    and any(o.arm != "artillery" for o in blocks)) else 1.0)
                   for b in blocks]
        whole = float(sum(weights))
        if whole <= 0.0:
            return
        for b, weight in zip(blocks, weights):
            # FUNB1-14: what the block has LEFT, to the fraction — its whole-man
            # count let it bleed a man more than it stood with
            taken = min(max(0.0, float(b.has) - b.lost), men * weight / whole)
            b.lost += taken
            self.lost[side] += taken

    def _moods(self) -> None:
        for part in PARTS:
            for side in (0, 1):
                flanked = any(b.flank for b in self._engaged(1 - side, part))
                for b in self._engaged(side, part):
                    if flanked:
                        b.flanked += 1
                    row = self.rows[side][b.corps]
                    breaks_at = int(row["rout_at"])
                    # A corps already shaken stands in the line at dawn and
                    # fights before it breaks (FUNB1-5: the one throw counts
                    # its whole weight; a block of a corps at morale 10 that
                    # ran in the first hour took a third off its enemy's losses)
                    dawn = max(int(row["morale"]), breaks_at + DAWN_NERVE)
                    nerve = (dawn - NERVE_PER_LOSS * 100.0 * b.lost / b.men0
                             - FLANKED_NERVE * b.flanked
                             - NEIGHBOUR_NERVE * self.gone.get((side, part), 0))
                    breaks = nerve <= breaks_at or b.lost >= BLOCK_SPENT * b.men0
                    if breaks and sum(len(self._engaged(side, p)) for p in PARTS) <= 1:
                        breaks = False              # law 7(b): the last of his line stands
                    if breaks:
                        b.mood, b.was, b.at = BROKEN, part, REAR
                        self.gone[(side, part)] = self.gone.get((side, part), 0) + 1
                        self._shift(part, -25 if side == 0 else 25)
                        self.events.append({"t": "break", "side": SIDES[side], "block": b.id,
                                            "corps": row["name"], "part": part})
                    elif nerve <= breaks_at + WAVER_MARGIN or b.lost >= BLOCK_SPENT * b.men0:
                        b.mood = WAVERING
                        if not b.wavered:
                            b.wavered = True
                            self.events.append({"t": "waver", "side": SIDES[side], "block": b.id,
                                                "corps": row["name"], "part": part})

    def _carry(self) -> None:
        for part in PARTS:
            if part in self.carried:
                continue
            stand = [bool(self._engaged(0, part)), bool(self._engaged(1, part))]
            if stand[0] == stand[1]:
                continue
            winner = 0 if stand[0] else 1
            self.carried[part] = winner
            self.push[part] = 100 if winner == 0 else -100
            taken = bool(self.stood.get((1 - winner, part)))
            if taken:
                self.first_carry.setdefault(1 - winner, (part, self.hour))
            for b in self._engaged(winner, part):
                b.free = True
            head = self._engaged(winner, part)[0]
            self.events.append({"t": "carry", "side": SIDES[winner], "part": part,
                                "corps": self.rows[winner][head.corps]["name"],
                                "open": 0 if taken else 1})

    def _wheel(self) -> None:
        """The victors of a carried part turn on the part beside it."""
        for b in list(self.blocks):
            if not b.free or b.mood == BROKEN or b.at not in PARTS:
                continue
            b.free = False
            foe = 1 - b.side
            near = ["centre"] if b.at != "centre" else ["left", "right"]
            far = [p for p in PARTS if p != b.at and p not in near]
            targets = [p for p in near + far if self._engaged(foe, p)]
            if not targets:
                continue
            if len(targets) > 1 and b.at == "centre":
                targets.sort(key=lambda p: (self._balance(b.side, p), p))
            b.at, b.flank = targets[0], True
            self.stood[(b.side, b.at)] = True
            self.turned[foe] = True
            self.events.append({"t": "wheel", "side": SIDES[b.side], "block": b.id,
                                "corps": self.rows[b.side][b.corps]["name"], "part": b.at})

    def _balance(self, side: int, part: str) -> float:
        """This side's fire over the enemy's in a part (low: hard pressed)."""
        mine = self._fire(side, self._engaged(side, part), part)
        his = self._fire(1 - side, self._engaged(1 - side, part), part)
        return mine / max(his, 1e-9)

    def _commit(self, side: int) -> None:
        """A commander feeds his reserve, one block an hour, by his nature:
        bold — early, where the enemy wavers; careful — late, where his own
        line wavers; any other — from mid-day, where he is hardest pressed."""
        reserve = [b for b in self._of(side) if b.at == RESERVE]
        if not reserve:
            return
        foe = 1 - side
        held = [p for p in PARTS if self.carried.get(p) != foe and self._engaged(side, p)]
        if not held:
            held = [p for p in PARTS if p not in self.carried]
        if not held:
            return

        def shaken(who: int, part: str) -> bool:
            return (bool(self.gone.get((who, part)))
                    or any(b.mood == WAVERING for b in self._engaged(who, part)))

        own = [p for p in held if shaken(side, p)]
        his = [p for p in held if shaken(foe, p) and self._engaged(foe, p)]
        pressed = sorted(held, key=lambda p: (self._balance(side, p), p != "centre", p))
        nature = str(self._lead(side).get("nature") or "")
        if nature == "aggressive":
            go, where = self.hour >= 2, (his or own or pressed)
        elif nature == "cautious":
            go, where = bool(own) or self.hour >= 5, (own or pressed)
        else:
            go, where = bool(own) or self.hour >= 4, (own or his or pressed)
        if not go:
            return
        part = "centre" if "centre" in where and where is not pressed else where[0]
        charge = part in his and part not in own
        rows = self.rows[side]

        def keep_back(b: _Block) -> tuple:
            guard = bool(rows[b.corps].get("sovereign"))
            horse = b.arm == "cavalry"
            last = guard and not (self.hour >= 6 or (part == "centre" and part in own))
            return (last, horse != charge, -b.men0, b.id)

        block = sorted(reserve, key=keep_back)[0]
        block.at = part
        self.stood[(side, part)] = True
        self.events.append({"t": "commit", "side": SIDES[side], "block": block.id,
                            "corps": rows[block.corps]["name"], "part": part,
                            "charge": 1 if (charge and block.arm == "cavalry") else 0,
                            "guard": 1 if rows[block.corps].get("sovereign") else 0})

    # ── the end of the day ───────────────────────────────────────────────

    def would_rout(self, side: int) -> bool:
        """The resolver's morale law, on the losses as they stand."""
        rout = self.routs[side]
        return bool(rout and rout(int(self.lost[side]), int(self.lost[1 - side])))

    def _gives_way(self) -> Optional[int]:
        """Law 7(a): an army gives way when the resolver's own morale law says
        it would rout on the losses so far — and by nothing else. Where both
        would, the one that has bled the greater share of its men goes."""
        down = [side for side in (0, 1)
                if self.hour >= self.not_before[side] and self.would_rout(side)]
        if not down:
            return None
        if len(down) == 2:
            down.sort(key=lambda s: -(self.lost[s] / float(self.pool[s])))
        return down[0]

    def _break_up(self, loser: int) -> None:
        """The beaten army leaves its line (seen in the hour it gives way)."""
        for b in self._of(loser):
            if b.at == OFF:
                continue                       # a corps that never reached the field
            if b.at in PARTS:
                b.was = b.at
            b.mood, b.at = BROKEN, REAR

    def _rest(self, side: int) -> float:
        """What is left of the day's price for a side at this hour: the one
        throw's figure for the hours not yet fought."""
        left = (self.hours - self.hour) / float(self.hours)
        return (self.pool[side] * DAY_RATE * TEMPO * left
                * self.strength[1 - side] / self.strength[side] * self.price[side])

    def _rout(self, loser: int) -> None:
        """The hours after an army gives way: it is chased off the field. The
        day ends early, so what was left of its price is settled here — the
        beaten side pays `LOSER_REST` of its share while it runs (more with
        fresh horse behind it), the victor `VICTOR_REST` of his."""
        victor = 1 - loser
        horse = any(b.arm == "cavalry" and b.mood != BROKEN and b.at != OFF
                    for b in self._of(victor))
        hours = min(ROUT_HOURS, self.hours - self.hour)
        owed = [0.0, 0.0]
        if hours > 0:
            owed[loser] = self._rest(loser) * LOSER_REST * (ROUT_HORSE if horse else 1.0) / hours
            owed[victor] = self._rest(victor) * VICTOR_REST / hours
        for _ in range(hours):
            self.hour += 1
            self.events = [{"t": "pursue", "side": SIDES[victor], "horse": 1 if horse else 0}]
            chased = [b for b in self._of(loser) if b.men > 0 and b.at != OFF]
            chasers = [b for p in PARTS for b in self._engaged(victor, p)]
            self._bleed(loser, chased, owed[loser])
            self._bleed(victor, chasers, owed[victor])
            self._tell()

    # ── what is handed back ──────────────────────────────────────────────

    def _tell(self) -> None:
        self.timeline.append({
            "hour": self.hour,
            "events": [dict(e) for e in self.events],
            "blocks": {b.id: [b.men, b.mood, b.at] for b in self.blocks},
            "push": dict(self.push),
            "said": _said(self),
        })

    def split(self, side: int) -> Dict[str, int]:
        """Each corps' share of the side's losses, in whole men that sum to
        the side's figure."""
        rows = self.rows[side]
        exact = [sum(b.lost for b in self._of(side) if b.corps == i) for i in range(len(rows))]
        shares = _share_out(int(self.lost[side]), exact) if sum(exact) > 0 else [0] * len(rows)
        return {rows[i]["name"]: shares[i] for i in range(len(rows))}

    def record(self) -> Dict[str, Any]:
        sides = {}
        for side, name in enumerate(SIDES):
            sides[name] = {
                "lead": self._lead(side)["name"],
                "corps": [{"name": row["name"], "nation": row.get("nation", ""),
                           "arm": row["arm"], "nature": row.get("nature_shown", ""),
                           "men": int(row["men"]), "lead": bool(row.get("lead")),
                           "sovereign": bool(row.get("sovereign")),
                           "late": LATE_HOUR if row.get("late") else 0,
                           "blocks": list(row["blocks"])}
                          for row in self.rows[side]],
            }
        return {
            "v": RECORD_VERSION,
            "hours": self.hours,
            "ended": self.hour,
            "parts": list(PARTS),
            "ground": {"kind": self.ground["kind"], "features": dict(self.ground["features"])},
            "sides": sides,
            "blocks": {b.id: {"side": SIDES[b.side], "corps": self.rows[b.side][b.corps]["name"],
                              "arm": b.arm, "men": b.men0, "at": self.opening[b.id]}
                       for b in self.blocks},
            "timeline": self.timeline,
            "gave_way": SIDES[self.gave_way] if self.gave_way is not None else "",
            "spent": SIDES[self.spent] if self.spent is not None else "",
            "why": _why(self),
        }

    def result(self) -> Dict[str, Any]:
        return {
            "attacker": int(self.lost[0]),
            "defender": int(self.lost[1]),
            "split": {"attacker": self.split(0), "defender": self.split(1)},
            "record": self.record(),
        }


def fight(setup_: Dict[str, Any], bodies: Sequence[float], strength: Sequence[float],
          price: Sequence[float], rng=None,
          routs: Sequence[Optional[Callable[[int, int], bool]]] = (None, None)) -> Dict[str, Any]:
    """Fight the day. `bodies` are the men of each side's pool, `strength` its
    effective strength and `price` what multiplies its losses — the resolver's
    own figures, attacker first. `routs[side](own_losses, enemy_losses)` is the
    resolver's morale law: would that side's lead rout on those losses?

    Law 7(c): an army that gives way at an hour pays the rest of the day's
    price in the rout, and the day's whole losses may then not bear the rout
    out (the law reads the two losses against each other). The game would find
    that army standing — so the day is fought again ON THE SAME DICE with it
    holding until a later hour, until the army the field shows running is one
    the law, on the final losses, sends from the field. An army that gives way
    in the last hour pays nothing more, so the last pass always agrees.

    Returns `{"attacker": n, "defender": n, "split": {...}, "record": {...}}`
    and leaves the same under `setup_["fought"]`."""
    source = rng if rng is not None else random
    dice = source.getrandbits(64)                     # law 5: the battle's stream moves by ONE
    hours = max(1, _int_or(setup_.get("hours"), _DEFAULTS["hours"]))
    not_before = [1, 1]
    field = None
    for _ in range(2 * hours + 1):
        field = _Field(setup_, bodies, strength, price, random.Random(dice), routs, not_before)
        field.play()
        loser = field.gave_way
        if loser is None or field.would_rout(loser):
            break
        not_before[loser] = field.gave_way_hour + 1
    if field.gave_way is not None and field.would_rout(1 - field.gave_way):
        field.spent = 1 - field.gave_way              # a drawn day that spends both armies
    fought = field.result()
    setup_["fought"] = fought
    return fought


# ═══════════════════════════════════════════════════════════════════════
# The words (golden rule 11: everyday words; names as the map shows them)
# ═══════════════════════════════════════════════════════════════════════

_EVENT_RANK = ("give_way", "pursue", "carry", "break", "wheel", "commit", "arrive",
               "waver", "night", "gain")


def _name(raw: Any) -> str:
    return humanize_entity_name(str(raw or "")) or "the enemy"


def _wing(side: int, part: str) -> str:
    """A part in a side's OWN frame: the attacker's left faces the defender's right."""
    if side == 1 and part != "centre":
        return "right" if part == "left" else "left"
    return part


def _where(side: int, part: str) -> str:
    """Where a corps goes in, in its own side's frame — never "his left"
    (whose?): "on the left", "at the centre"."""
    return "at the centre" if part == "centre" else f"on the {_wing(side, part)}"


def _part_or_all(field: "_Field", event: Dict[str, Any], side: int, part: str, mood: int) -> tuple:
    """(of the lead's wing, of the block's own corps): is the WHOLE of it in
    this state — broken (`mood` BROKEN: none of it still stands) or wavering
    (every block of it still standing wavers) — or only a part? A corps stands
    as one to four blocks and they break one at a time: the line says so
    (FUNB1-16 — "Charles's centre breaks and runs" was said of one block in
    four)."""
    block = next((b for b in field.blocks if b.id == event.get("block")), None)
    here = field._engaged(side, part)
    mine = ([b for b in field._of(side) if b.corps == block.corps and b.mood != BROKEN
             and b.at in PARTS + (RESERVE,)] if block is not None else [])
    if mood == BROKEN:
        return (not here, not mine)
    return (bool(here) and all(b.mood == WAVERING for b in here),
            bool(mine) and all(b.mood == WAVERING for b in mine))


def _line_for(field: "_Field", event: Dict[str, Any]) -> str:
    kind = event.get("t")
    side = SIDES.index(event["side"]) if event.get("side") in SIDES else 0
    foe = 1 - side
    lead, his_lead = _name(field._lead(side)["name"]), _name(field._lead(foe)["name"])
    corps = _name(event.get("corps")) if event.get("corps") else lead
    part = str(event.get("part") or "")
    wing = f"{lead}'s {_wing(side, part) if part else 'line'}"
    if kind == "give_way":
        return f"{lead}'s army gives way."
    if kind == "pursue":
        return (f"{lead}'s horse rides down the beaten army." if event.get("horse")
                else f"{lead}'s men press the beaten army off the field.")
    if kind == "carry":
        if event.get("open"):
            return f"{corps} finds no enemy before him on {his_lead}'s {_wing(foe, part)}."
        return f"{corps} takes {his_lead}'s {_wing(foe, part)}."
    if kind == "break":
        whole_wing, whole_corps = _part_or_all(field, event, side, part, BROKEN)
        if corps == lead:
            return f"{wing} breaks and runs." if whole_wing else f"Part of {wing} breaks and runs."
        return (f"{corps}'s men break and run." if whole_corps
                else f"Some of {corps}'s men break and run.")
    if kind == "wheel":
        return f"{corps} turns on {his_lead}'s {_wing(foe, part)} from the flank."
    if kind == "commit":
        where = _where(side, part)
        if event.get("charge"):
            return f"{corps}'s horse charges {his_lead}'s shaken {_wing(foe, part)}."
        if event.get("guard"):
            return f"{corps} goes in with the reserve {where}."
        if corps == lead:
            return f"{lead} sends in more of his men {where}."
        return f"{lead} sends {corps} in {where}."
    if kind == "arrive":
        if not part:
            return f"{corps} comes up late in the day."
        return f"{corps} comes up late in the day and goes in {_where(side, part)}."
    if kind == "waver":
        whole_wing, whole_corps = _part_or_all(field, event, side, part, WAVERING)
        if corps == lead:
            return f"{wing} wavers." if whole_wing else f"Part of {wing} wavers."
        return f"{corps}'s men waver." if whole_corps else f"Some of {corps}'s men waver."
    if kind == "night":
        return "Night falls; neither army has left the field."
    if kind == "gain":
        where = _WHERE.get(str(field.ground["features"].get(part) or ""), "")
        if corps == lead:
            return f"{wing} gains ground{(' ' + where) if where else ''}."
        return f"{corps}'s men gain ground{(' ' + where) if where else ''}."
    return ""


_QUIET_HOURS = ("The firing goes on along the line.", "Neither line gives ground.",
                "The guns answer one another.", "Both lines hold; the smoke thickens.")


def _said(field: "_Field") -> str:
    """The hour's one line: its heaviest happening — and never the line the
    hour before it had (a second hour of the same thing is said another way)."""
    last = field.timeline[-1]["said"] if field.timeline else ""
    events = sorted(field.events,
                    key=lambda e: _EVENT_RANK.index(e["t"]) if e.get("t") in _EVENT_RANK else 99)
    lines = [line for line in (_line_for(field, e) for e in events) if line]
    if field.hour == 1 and not any(e.get("t") != "gain" for e in events):
        lines.insert(0, f"The lines close: {_name(field._lead(0)['name'])} "
                        f"against {_name(field._lead(1)['name'])}.")
    if events and events[0].get("t") == "pursue" and lines and lines[0] == last:
        lines.insert(0, "The pursuit goes on until dark.")
    lines += [_QUIET_HOURS[(field.hour + k) % len(_QUIET_HOURS)] for k in range(len(_QUIET_HOURS))]
    for line in lines:
        if line != last:
            return line
    return lines[0]


def _why(field: "_Field") -> str:
    """What decided the day, in one line that is true because the field did it."""
    lead = [_name(field._lead(side)["name"]) for side in (0, 1)]
    if field.gave_way is None:
        hurt = [side for side in (0, 1) if field.first_carry.get(side)]
        if len(hurt) == 2:
            return "Both lines were broken into, and both armies held till night."
        if hurt:
            part = field.first_carry[hurt[0]][0]
            return (f"{lead[hurt[0]]}'s {_wing(hurt[0], part)} was driven in, "
                    f"but his army held till night.")
        return "Neither line broke before night."
    loser = field.gave_way
    hour = _ORDINALS[min(field.gave_way_hour, len(_ORDINALS) - 1)]
    first = field.first_carry.get(loser)
    if not first:
        line = f"{lead[loser]}'s army gave way in the {hour} hour under its losses."
    else:
        part, when = first
        line = f"{lead[loser]}'s {_wing(loser, part)} broke in the {_ORDINALS[min(when, len(_ORDINALS) - 1)]} hour"
        if field.turned.get(loser):
            line += " and his line was hit in the flank"
        line += ("; his army gave way." if when == field.gave_way_hour
                 else f"; his army gave way in the {hour} hour.")
    if field.spent is not None:
        line += f" {lead[field.spent]}'s army was worn out as well, and left the field too."
    return line
