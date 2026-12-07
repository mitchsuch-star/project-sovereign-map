"""Row FUN, Session FUN-B5 - "the guns": does the enemy fight these battles well,
is there a cheap way to win them, is anything broken - and the plan's own rules.

Read on the battles played campaigns fight (`tools/_funb5_harvest.py --harvest`:
the new start, every gun rule on, both plays x seven seeds).

THE BARS, WRITTEN BEFORE THEIR DATA (December 5-6, 2026 - after the first
harvest's MAP figures were read, which is how the map faults were found, and
before any figure of the trials below; the plan's six rules are older, of
December 5, and are read here as they were written).

  WORDS. A battle's EXCHANGE for a side is the enemy's losses over its own, the
  mean over the dice. OWN is the battle as the campaign fought it: no hand
  asked, each lead playing as the man he is (where his guns stand, what he
  masses them on, his words). "x1.05" is a ratio of exchanges; a set of them is
  read by its geometric mean. A battle is TURNED when the enemy's army gave way
  in more than half of the dice under one play and not under the other.
  CHOSEN on dice 0-19, SCORED on dice 20-39: what is picked on the first is
  judged on the second.

  THE TENS. Campaigns in the tool's order (commanded, then ambient; the seven
  seeds), battles in the order fought; no two on the same field under the same
  lead; one a campaign until each has given one, then a second from each, to
  ten. A battle qualifies when a hand rode it (a pitched battle) and
    FRANCE'S TEN  - France leads a side that has a gun corps of its own in the
                    battle: a battery behind its line, or guns next door;
    THE COURTS' TEN - the same for a side led by any other court;
    THE PLACE TEN - a gun corps answered the call from next door (either
                    side's): it could be brought up or kept there.
  The side read is the side named. A ten the harvest cannot fill is read on
  what it holds, and said so.

  THE BEST HAND of a side, on a battle: the highest exchange (chosen) among -
  for every place the side's gun corps can be given (each battery behind the
  left, the centre or the right; one that answered the call also kept next
  door) - the day left to the lead; every set of words the purse affords at
  the first stop with the lead commanding after it; and, for the four best of
  those sets, every set at the second stop (the player commanding the whole
  day; an attack broken off at either stop too).

  RULE 3 (the plan's): NO FREE WIN, AND A REAL CHOICE - read on France's ten.
    (a) the best hand against OWN, scored: at most x1.075, and at most two of
        ten turned;
    (b) it matters: on the battles where "Mass the guns" is offered on two
        parts or more at the first stop, that one word (the lead commanding
        after it) on its best part against its worst, scored: at least x1.02;
    (c) the price of the word is 1 if (a) is met at 1;
    (d) the place, on the place ten - UP is the gun corps brought up behind
        the part that scores best when chosen, NEXT is it kept next door, both
        left to the lead: scored, UP beats NEXT by x1.01 or more in at least
        two battles of ten, and NEXT beats UP by x1.01 or more in at least two.

  THE ENEMY'S PLAY - read on the courts' ten.
    (A1) the best hand that could be laid in the court's place against the
         court's OWN play, scored: at most x1.075 and at most two of ten turned
         - the bound the player's own hand is held to: the court leaves no more
         on the field than that;
    (A2) OWN against PLAIN, on dice 0-39: at least x0.98. PLAIN is the same
         side with its gun corps behind the centre (one that answered brought
         up there) and no gun massed by its lead - what the court does with
         its guns must not cost it.

  CHEAP WAYS TO WIN - each tried, none allowed.
    (C2) the place, on the place ten, both left to the lead, dice 0-39:
         neither "always next door" nor "always brought up" (behind the part
         its lead would choose) beats the other by more than x1.075;
    (C3) guns next door are free - no order, no loss: on the battles of the two
         tens, the side read with none, one and two gun corps (30 guns each)
         at its own edge, dice 0-39: one against none at least x1.00 and at
         most x1.075; two against one no more than one against none; two
         against none turns at most two battles in ten;
    (C4) the gun park, on the battles of the two tens with a battery on the
         field, dice 0-39: the battery made twice its size (60 guns - the
         park's ceiling), its men taken from the side's largest corps of the
         line (the side's men and strength unchanged): at most x1.075 against
         as kept. Reported beside it: five times (150 guns) and ten times
         (300) - what the ceiling forbids;
    (C5) one gun corps firing into several battles in one turn: counted from
         the record; its worth in each is (C3)'s one against none;
    (C6) every corps' own guns, on every kept battle, 3 dice, the seam up
         against down: the attacker's wins and the defender's wins each move
         by at most 2 points in a hundred, and each side's losses by at most
         x1.02.

  FAULTS - none allowed, on every fight of every trial above and on `--fuzz`:
    (F1) no fight raises; (F2) the same dice give the same record; (F3) no
    float in a record; (F4) no side loses more men than it brought, no block
    has fewer than none; (F5) a battery loses no man in an hour in which no
    enemy battery fired on the part it stands behind (until its army gives
    way: the rout's losses are the army's); (F6) a gun corps next door is no
    corps and no block of the field; (F7) no battery fires in an hour it
    began silenced, ridden down, gone or limbered up; (F8) no shot is fired
    into a part where no enemy stood that hour; (F9) the army shown giving way
    is one the game's own morale rule sends from the field on the day's
    losses; (F10) every battery silenced, ridden down or taken is told in the
    day's-end lines.

  THE PLAN'S OTHER RULES, as written December 5:
    RULE 1 (b) - in every band of odds with 30 battles or more the attacker
      wins as often as under the one throw to within 5 points, each side's
      losses are within a tenth (`_funb1_measure.judge`, the hand laid aside),
      and on the real road the army shown giving way is the game's in every
      battle (`_funb1_measure.agreement`).
    RULE 2 - in at least 9 of 10 battles with a battery on the field some of
      its fire lands in a part it does not stand behind (the record as
      played); no battery loses a man to muskets (F5); guns next door are
      never in a part and never lose a man (F6).
    RULE 6 - guns fire in at least 4 of 10 of France's pitched battles (as
      written; with every corps bringing guns that is every battle, so the
      gun CORPS' share is read beside it, labelled a second reading); where
      both sides have a battery on the field one is silenced in between 1 and
      6 battles of 10; a battery whose line is gone where enemy horse stands
      is ridden down every time (F-checked on every fight: `ridden` below); a
      commander masses his guns by his nature in at least 1 of 3 pitched
      battles in which his side has a gun corps.

A bar that is missed is reported as missed, with its table. A second reading
is labelled as one.

    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --tens
    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --hands [--jobs 12] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --cheap [--jobs 12] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --rules [--fights 3] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --map
    .venv/Scripts/python.exe tools/_funb5_measure.py --runs <dir> --refought [--fights 3] [--jobs 12]
    (any of them with `--set NAME=value,...`: the battlefield's own figures, for a sweep)
    .venv/Scripts/python.exe tools/_funb5_measure.py --fuzz 2000 [--jobs 12]

THIS PARENT RUNS PLAIN (never `-X utf8`), with `INK_IRON_FIELD` and
`INK_IRON_GUN_CORPS` unset.
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import math
import os
import pathlib
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "tools" / "playtest_runs" / "funb5_measure"
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
PLAYS = ("commanded", "ambient")
PARTS = ("left", "centre", "right")
SIDES = ("attacker", "defender")
EDGE = "edge"
BOUND = 1.075
TURNED_AT_MOST = 2
MATTERS = 1.02
BEATS = 1.01
COSTS_AT_MOST = 0.98
CHOSEN_ON = range(0, 20)
SCORED_ON = range(20, 40)
ALL_DICE = range(0, 40)
BEST_FIRST_SETS = 4
NATURES = {"Bold": "aggressive", "Careful": "cautious", "To the letter": "literal"}
FAULT_KEYS = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10")


def _modules():
    for path in (str(ROOT), str(ROOT / "tools")):
        if path not in sys.path:
            sys.path.insert(0, path)
    from backend.game_logic import battle_field as bf
    from backend.game_logic import combat as cb
    import _funb1_measure as B1
    import _funb2_measure as B2
    # `--set NAME=value,...`: the battlefield's own figures, for a sweep (every worker reads it)
    for item in filter(None, os.environ.get("FUNB5_SET", "").split(",")):
        name, _eq, value = item.partition("=")
        name = name.strip()
        if not hasattr(bf, name):
            raise SystemExit(f"--set: battle_field has no {name!r}")
        setattr(bf, name, type(getattr(bf, name))(float(value)))
    return bf, cb, B1, B2


def geo(values) -> float:
    values = [max(float(v), 1e-9) for v in values]
    return math.exp(sum(math.log(v) for v in values) / len(values)) if values else 0.0


# ── the kept battles ────────────────────────────────────────────────────────

def kept(runs: pathlib.Path) -> list:
    """Every kept battle, campaigns in the tool's order, battles as fought."""
    rows = []
    for play in PLAYS:
        for seed in SEEDS:
            path = runs / f"{play}_{seed}.json"
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            for index, row in enumerate(data.get("battles") or []):
                row["_id"] = f"{play}_{seed}#{index}"
                row["_camp"] = f"{play}_{seed}"
                rows.append(row)
    return rows


def campaigns(runs: pathlib.Path) -> dict:
    out = {}
    for play in PLAYS:
        for seed in SEEDS:
            path = runs / f"{play}_{seed}.json"
            if path.exists():
                out[f"{play}_{seed}"] = json.loads(path.read_text(encoding="utf-8"))
    return out


def lead_of(rows) -> dict:
    return next((r for r in rows if r.get("lead")), rows[0] if rows else {})


def pitched(row) -> bool:
    hand = row["setup"].get("hand") if isinstance(row["setup"].get("hand"), dict) else {}
    return any((hand.get(side) or {}).get("points") for side in SIDES)


def seen(row) -> dict:
    return (row.get("more") or {}).get("seen") or {}


def batteries(row, side: str) -> list:
    """The side's gun corps that stood as batteries behind its line (as played)."""
    corps = ((seen(row).get("sides") or {}).get(side) or {}).get("corps") or []
    return [str(c["name"]) for c in corps if c.get("battery")]


def edge_guns(row, side: str) -> list:
    edge = row["setup"].get("edge_guns") if isinstance(row["setup"].get("edge_guns"), dict) else {}
    return list(edge.get(side) or [])


def answered(row, side: str) -> list:
    """The side's gun corps that answered the call from next door, each with the
    row it has (or would have) on the field and at the edge. The harvest keeps
    both; a first harvest that kept only the one used has the other made up
    here (`approx`: full heart, the rout line at 25 - a reading, labelled)."""
    out = []
    for raw in ((row.get("more") or {}).get("guns") or {}).get(side) or []:
        gun = dict(raw)
        on, at_edge = gun.get("on_row"), gun.get("edge_row")
        if on and not at_edge:
            made = {"name": on["name"], "nation": on.get("nation", ""), "men": int(on.get("whole") or gun["men"]),
                    "guns": int(on.get("guns") or max(1, int(gun["men"]) // 100)),
                    "edge": str(on.get("edge") or "own"), "seen": 1, "answered": 1}
            for key in ("hour", "road"):
                if on.get(key):
                    made[key] = on[key]
            gun["edge_row"], gun["approx"] = made, True
        elif at_edge and not on:
            made = {"name": at_edge["name"], "nation": at_edge.get("nation", ""),
                    "men": max(1, int(gun["weight"])), "arm": "artillery",
                    "nature": NATURES.get(str(at_edge.get("nature_shown") or ""), "literal"),
                    "nature_shown": str(at_edge.get("nature_shown") or ""), "morale": 100, "rout_at": 25,
                    "lead": False, "sovereign": False, "late": bool(gun.get("late")), "whole": int(gun["men"]),
                    "guns": int(at_edge.get("guns") or 1), "next_door": 1, "edge": str(at_edge.get("edge") or "own")}
            for key in ("hour", "road"):
                if at_edge.get(key):
                    made[key] = at_edge[key]
            gun["on_row"], gun["approx"] = made, True
        out.append(gun)
    return out


def has_gun_corps(row, side: str) -> bool:
    return bool(batteries(row, side) or edge_guns(row, side))


def the_ten(rows: list, want, many: int = 10) -> list:
    """(row, side) by the docstring's order. `want(row)` -> the sides that qualify."""
    by_camp = collections.OrderedDict()
    for row in rows:
        for side in want(row):
            by_camp.setdefault(row["_camp"], []).append((row, side))
    taken, used = [], set()
    cursor = {camp: 0 for camp in by_camp}
    while len(taken) < many:
        moved = False
        for camp, items in by_camp.items():
            while cursor[camp] < len(items):
                row, side = items[cursor[camp]]
                cursor[camp] += 1
                key = (str(row["setup"].get("region")), str(lead_of(row["setup"][side]).get("name")), side)
                if key in used:
                    continue
                used.add(key)
                taken.append((row, side))
                moved = True
                break
            if len(taken) >= many:
                break
        if not moved:
            break
    return taken


def want_france(row):
    if not pitched(row):
        return []
    return [s for s in SIDES if lead_of(row["setup"][s]).get("nation") == "France" and has_gun_corps(row, s)]


def want_courts(row):
    if not pitched(row):
        return []
    return [s for s in SIDES if lead_of(row["setup"][s]).get("nation") != "France" and has_gun_corps(row, s)]


def want_place(row):
    if not pitched(row):
        return []
    return [s for s in SIDES if any(g.get("on_row") and g.get("edge_row") for g in answered(row, s))]


def tens(rows: list) -> dict:
    return {"france": the_ten(rows, want_france), "courts": the_ten(rows, want_courts),
            "place": the_ten(rows, want_place)}


# ── a kept battle with a side's gun corps placed ────────────────────────────

def places_of(row, side: str) -> dict:
    """{gun corps: the places it can be given} for the side: a battery in the
    province - its part alone; one that answered the call - a part, or next door."""
    out = {}
    came = {str(g["name"]): g for g in answered(row, side) if g.get("on_row") and g.get("edge_row")}
    for name in batteries(row, side):
        if name not in came:
            out[name] = list(PARTS)
    for name in came:
        out[name] = list(PARTS) + [EDGE]
    return out


def arrangements(row, side: str) -> list:
    where = places_of(row, side)
    names = sorted(where)
    if not names:
        return []
    return [dict(zip(names, combo)) for combo in itertools.product(*[where[n] for n in names])]


def arrange(row, side: str, place=None) -> dict:
    """The kept battle with this side's gun corps placed ({name: part | "edge"}),
    as a row every older reader fights: the setup's rows moved between the field
    and the edge, and the resolver's two sums moved with them (the committed
    strength - the defender's times his ground - and the engaged bodies)."""
    alt = {key: row[key] for key in ("_id", "price", "law") if key in row}
    setup = json.loads(json.dumps(row["setup"]))
    bodies, strength = [int(b) for b in row["bodies"]], [float(s) for s in row["strength"]]
    if place:
        index = SIDES.index(side)
        bonus = float((row.get("more") or {}).get("bonus") or 0.0) if index == 1 else 0.0
        came = {str(g["name"]): g for g in answered(row, side) if g.get("on_row") and g.get("edge_row")}
        rows = setup[side]
        edge = setup.setdefault("edge_guns", {}).setdefault(side, [])
        for name, where in place.items():
            on = next((r for r in rows if str(r.get("name")) == name), None)
            at_edge = next((g for g in edge if str(g.get("name")) == name), None)
            gun = came.get(name)
            if where == EDGE:
                if gun is None:
                    raise ValueError(f"{name} did not answer the call: it cannot be kept next door")
                if on is not None:                      # brought up as fought: sent back next door
                    rows.remove(on)
                    edge.append(dict(gun["edge_row"]))
                    strength[index] -= (gun["strength_with"] - gun["strength_without"]) * (1.0 + bonus)
                    bodies[index] = int(gun["bodies_without"])
                continue
            if on is None:                              # kept next door as fought: brought up
                if gun is None or at_edge is None:
                    raise ValueError(f"{name} is not in this battle")
                edge.remove(at_edge)
                on = dict(gun["on_row"])
                rows.append(on)
                strength[index] += (gun["strength_with"] - gun["strength_without"]) * (1.0 + bonus)
                bodies[index] = int(gun["bodies_with"])
            on["post"] = where
        if not edge:
            setup["edge_guns"].pop(side, None)
        if not setup["edge_guns"]:
            setup.pop("edge_guns", None)
    alt["setup"], alt["bodies"], alt["strength"] = setup, bodies, strength
    return alt


def as_led(row, side: str) -> dict:
    """{gun corps: where it was as the campaign fought it} ("" - its lead's own post)."""
    out = {}
    for name in places_of(row, side):
        on = next((r for r in row["setup"][side] if str(r.get("name")) == name), None)
        out[name] = EDGE if on is None else str(on.get("post") or "")
    return out


# ── the faults: every fight is read ─────────────────────────────────────────

class Faults:
    def __init__(self):
        self.count = collections.Counter()
        self.shown = []
        self.fights = 0
        self.ridden = [0, 0]          # [a battery's line gone where enemy horse stood, ... and it was ridden down]

    def add(self, key: str, where: str, what: str) -> None:
        self.count[key] += 1
        if len(self.shown) < 40:
            self.shown.append(f"{key} {where}: {what}")

    def merge(self, other: dict) -> None:
        self.fights += int(other.get("fights") or 0)
        for key, n in (other.get("count") or {}).items():
            self.count[key] += int(n)
        for line in other.get("shown") or []:
            if len(self.shown) < 40:
                self.shown.append(line)
        self.ridden[0] += int((other.get("ridden") or [0, 0])[0])
        self.ridden[1] += int((other.get("ridden") or [0, 0])[1])

    def out(self) -> dict:
        return {"fights": self.fights, "count": dict(self.count), "shown": list(self.shown),
                "ridden": list(self.ridden)}


def _floats(value, path="") -> str:
    if isinstance(value, float):
        return path or "."
    if isinstance(value, dict):
        for key, inner in value.items():
            found = _floats(inner, f"{path}/{key}")
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for index, inner in enumerate(value):
            found = _floats(inner, f"{path}[{index}]")
            if found:
                return found
    return ""


def read_faults(bf, faults: Faults, where: str, alt: dict, fought: dict, routs) -> None:
    """F3-F10 on one fight (`fought` as `battle_field.fight` returned it)."""
    faults.fights += 1
    record = fought.get("record") or {}
    setup = alt["setup"]
    found = _floats(record)
    if found:
        faults.add("F3", where, f"a float at {found}")
    for index, side in enumerate(SIDES):
        if int(fought[side]) > int(alt["bodies"][index]):
            faults.add("F4", where, f"{side} lost {fought[side]} of {alt['bodies'][index]}")
    blocks = record.get("blocks") or {}
    timeline = record.get("timeline") or []
    side_of = {i: b.get("side") for i, b in blocks.items()}
    battery_ids = {i for i, b in blocks.items() if b.get("guns")}
    edge_names = {str(g.get("name")) for s in SIDES for g in ((setup.get("edge_guns") or {}).get(s) or [])}
    for side in SIDES:
        for corps in ((record.get("sides") or {}).get(side) or {}).get("corps") or []:
            if str(corps.get("name")) in edge_names and not any(
                    str(r.get("name")) == str(corps.get("name")) for r in setup.get(side) or []):
                faults.add("F6", where, f"{corps.get('name')} is next door and stands as a corps of the field")
    gave = str(record.get("gave_way") or "")
    gave_hour = None
    before = {i: [int(b.get("men") or 0), 0, str(b.get("at") or "")] for i, b in blocks.items()}
    state_before = {}
    for entry in timeline:
        hour = int(entry.get("hour") or 0)
        now = entry.get("blocks") or {}
        guns = entry.get("guns") or {}
        events = entry.get("events") or []
        if gave and gave_hour is None and any(e.get("t") == "give_way" for e in events):
            gave_hour = hour
        shots = guns.get("shots") or []
        at = guns.get("at") or {}
        for block_id, (men, _mood, _where) in now.items():
            if int(men) < 0:
                faults.add("F4", where, f"hour {hour}: block {block_id} has {men} men")
        # F5: a battery's men fall only under an enemy battery's fire on its part
        for block_id in battery_ids:
            if block_id not in now or block_id not in before:
                continue
            fell = int(before[block_id][0]) - int(now[block_id][0])
            if fell <= 0 or (gave_hour is not None and hour >= gave_hour):
                continue
            posts = {str((at.get(block_id) or [""])[0]), str((state_before.get(block_id) or [""])[0]),
                     str(blocks[block_id].get("post") or "")} - {""}
            post = "/".join(sorted(posts))
            under = any(int(shot[2]) == 1 and str(shot[1]) in posts and side_of.get(str(shot[0])) not in (
                None, side_of.get(block_id)) for shot in shots)
            if not under:
                faults.add("F5", where, f"hour {hour}: battery {block_id} lost {fell} men with no enemy "
                                        f"battery firing on the {post}")
        # F7: no fire from a battery that began the hour out of action
        for shot in shots:
            shooter = str(shot[0])
            if (shooter in battery_ids and shooter in state_before
                    and int(state_before[shooter][1]) in (1, 2, 4)):
                faults.add("F7", where, f"hour {hour}: battery {shooter} fired, state "
                                        f"{state_before[shooter][1]} as the hour began")
            # F8: an enemy stood in the part fired into, as the hour began or ended
            part = str(shot[1])
            mine = side_of.get(shooter) or ("attacker" if shooter.startswith("a") else "defender")
            stood = any(side_of.get(i) != mine and i not in battery_ids
                        and (str(now.get(i, ["", "", ""])[2]) == part or str(before.get(i, ["", "", ""])[2]) == part)
                        for i in blocks)
            stood = stood or any(e.get("t") in ("break", "commit", "arrive", "wheel") and str(e.get("part")) == part
                                 and e.get("side") not in (None, mine) for e in events)
            if not stood:
                faults.add("F8", where, f"hour {hour}: {shooter} fired into the {part}, where no enemy stood")
        # the horse's rule (rule 6): a battery whose own line is gone where enemy
        # horse stands is ridden down that hour
        faults.ridden[0] += sum(1 for e in events if e.get("t") == "ridden" and e.get("horse"))
        gave_now = any(e.get("t") == "give_way" for e in events)
        for block_id, (post, state, _hits) in at.items():
            if block_id not in battery_ids or int(state) in (2, 4) or gave_now:
                continue
            mine = side_of.get(block_id)
            own_line = [i for i in blocks if side_of.get(i) == mine and i not in battery_ids
                        and str(now.get(i, [0, 2, ""])[2]) == str(post) and int(now.get(i, [0, 2, ""])[1]) != 2]
            his = [i for i in blocks if side_of.get(i) != mine and i not in battery_ids
                   and str(now.get(i, [0, 2, ""])[2]) == str(post) and int(now.get(i, [0, 2, ""])[1]) != 2]
            horse = [i for i in his if blocks[i].get("arm") == "cavalry"]
            if not own_line and horse:
                faults.ridden[1] += 1                # his horse stood on the guns and they were not ridden down
        before = {i: list(v) for i, v in now.items()}
        state_before = {i: list(v) for i, v in at.items()}
    # F9: the army shown giving way is one the morale rule sends off on the day's losses
    if gave in SIDES and routs and routs[SIDES.index(gave)] is not None:
        index = SIDES.index(gave)
        blow = int(bf.guard_shock()) if int((fought.get("guard") or [0, 0])[1 - index] or 0) else 0
        if not routs[index](int(fought[gave]), int(fought[SIDES[1 - index]]), -blow):
            faults.add("F9", where, f"{gave} is shown giving way; the morale rule finds it standing")
    # F10: every battery's fate is told at the day's end
    fates = sum(1 for entry in timeline for e in entry.get("events") or [] if e.get("t") in ("silence", "ridden"))
    told = len(((record.get("guns") or {}).get("told")) or [])
    if fates != told:
        faults.add("F10", where, f"{fates} batteries silenced or ridden down, {told} lines at the day's end")


def fight(bf, cb, B1, alt: dict, mine: dict, dice, side: str, faults: Faults, twice: bool = False):
    """One fight of a (placed) kept battle with `mine` laid on `side`'s hand."""
    def once():
        setup = json.loads(json.dumps(alt["setup"]))
        if mine is not None:
            kept_hand = setup.get("hand") if isinstance(setup.get("hand"), dict) else {}
            hand = {name: {"points": int((kept_hand.get(name) or {}).get("points") or 0)} for name in SIDES}
            hand[side] = dict(hand[side], **mine)
            setup["hand"] = hand
        return bf.fight(setup, alt["bodies"], alt["strength"], alt["price"],
                        rng=random.Random(f"{alt['_id']}|{dice}"), routs=routs)
    routs = B1._routs(alt, cb)
    where = f"{alt['_id']} dice {dice}"
    try:
        fought = once()
    except Exception as err:                      # F1
        faults.add("F1", where, repr(err)[:200])
        raise
    read_faults(bf, faults, where, alt, fought, routs)
    if twice and json.dumps(once()["record"], sort_keys=True) != json.dumps(fought["record"], sort_keys=True):
        faults.add("F2", where, "the same dice gave two records")
    return fought


def read(bf, cb, B1, alt, mine, dice_range, side, faults, watch: str = "") -> dict:
    foe = SIDES[1 - SIDES.index(side)]
    ratios, gave, own_gave, lost = [], 0, 0, 0
    for dice in dice_range:
        fought = fight(bf, cb, B1, alt, mine, dice, side, faults, twice=(dice == dice_range[0]))
        ratios.append(fought[foe] / float(max(fought[side], 1)))
        gave += fought["record"]["gave_way"] == foe
        own_gave += fought["record"]["gave_way"] == side
        lost += int((fought["split"].get(side) or {}).get(watch) or 0) if watch else 0
    return {"exchange": sum(ratios) / len(ratios), "gave": gave, "n": len(ratios),
            "own_gave": own_gave, "lost": lost / float(len(ratios))}


def _turned(a: dict, b: dict) -> bool:
    return bool(b["gave"] * 2 > b["n"] and not a["gave"] * 2 > a["n"])


def _x(a: dict, b: dict) -> float:
    return b["exchange"] / max(a["exchange"], 1e-9)


# ── the hands: rule 3 and the enemy's play ──────────────────────────────────

def _offered(bf, cb, B1, alt, hand, side, faults) -> dict:
    fought = fight(bf, cb, B1, alt, hand, 0, side, faults)
    return {"halted": int(fought["halted"]), "hand": fought["record"].get("hand") or {}}


def _plain_side(bf, side_index: int):
    """PLAIN (A2): no gun massed by this side's lead. Returns the undo."""
    real = bf._Field._nature_mass

    def nature_mass(self, side, index, words):
        return [] if side == side_index else real(self, side, index, words)

    bf._Field._nature_mass = nature_mass
    return lambda: setattr(bf._Field, "_nature_mass", real)


def one_hand(job) -> dict:
    row, side = job
    bf, cb, B1, B2 = _modules()
    began = time.time()
    faults = Faults()
    foe = SIDES[1 - SIDES.index(side)]
    base = arrange(row, side)
    own = {"chosen": read(bf, cb, B1, base, None, CHOSEN_ON, side, faults),
           "scored": read(bf, cb, B1, base, None, SCORED_ON, side, faults)}
    left = {"ask": True, "leave": 1}
    best = (own["chosen"]["exchange"], "own", None, None)          # (exchange, said, place, hand)
    by_place, tried = [], 0
    mass_first = {}                                                # part -> exchange (chosen), as led
    for place in [None] + arrangements(row, side):
        alt = arrange(row, side, place)
        got = read(bf, cb, B1, alt, left, CHOSEN_ON, side, faults)["exchange"]
        tried += 1
        if place is not None:
            by_place.append((got, place))
        said = "left to the lead" + ("" if place is None else f", guns {place}")
        if got > best[0]:
            best = (got, said, place, left)
        # every set of words at the first stop, the lead commanding after it
        first = _offered(bf, cb, B1, alt, {"ask": True, "words": []}, side, faults)
        if not first["halted"]:
            continue
        hand1 = first["hand"]
        purse = int(hand1["points"][side][0])
        sets = B2._sets(hand1.get("offer") or [], purse)
        scored_sets = []
        for one in sets + ([None] if side == "attacker" else []):   # None: the attack broken off at once
            if one is None:
                hand = {"ask": True, "final": True, "words": [[1, "break_off", ""]]}
                label = "stop 1: break off"
            else:
                hand = {"ask": True, "leave": 3, "words": [[1, w, p] for w, p in one] + [[1, "stand", ""]]}
                label = "stop 1: " + (", ".join(f"{w} {p}" for w, p in one) or "no word") + "; then the lead"
            got = read(bf, cb, B1, alt, hand, CHOSEN_ON, side, faults)["exchange"]
            tried += 1
            if one is not None:
                scored_sets.append((got, one))
                if place is None and len(one) == 1 and one[0][0] == "guns":
                    mass_first[one[0][1]] = (got, hand)
            if got > best[0]:
                best = (got, label + ("" if place is None else f", guns {place}"), place, hand)
        # ... and, for the best first sets, every set at the second stop
        scored_sets.sort(key=lambda item: -item[0])
        for _got, one in scored_sets[:BEST_FIRST_SETS]:
            head = [[1, w, p] for w, p in one] + [[1, "stand", ""]]
            second = _offered(bf, cb, B1, alt, {"ask": True, "words": head}, side, faults)
            if not second["halted"]:
                continue
            hand2 = second["hand"]
            more = B2._sets(hand2.get("offer") or [], int(hand2["points"][side][0]))
            for two in more + ([None] if side == "attacker" else []):
                words = head + ([[2, "break_off", ""]] if two is None
                                else [[2, w, p] for w, p in two] + [[2, "stand", ""]])
                hand = {"ask": True, "final": True, "words": words}
                got = read(bf, cb, B1, alt, hand, CHOSEN_ON, side, faults)["exchange"]
                tried += 1
                if got > best[0]:
                    label = "; ".join(f"stop {i}: {w}{(' ' + p) if p else ''}" for i, w, p in words if w != "stand")
                    best = (got, (label or "no word given") + ("" if place is None else f", guns {place}"),
                            place, hand)
    best_scored = (own["scored"] if best[3] is None and best[2] is None else
                   read(bf, cb, B1, arrange(row, side, best[2]), best[3], SCORED_ON, side, faults))
    # the place alone, the lead left to it
    by_place.sort(key=lambda item: -item[0])
    place_best = place_worst = None
    if by_place:
        place_best = read(bf, cb, B1, arrange(row, side, by_place[0][1]), left, SCORED_ON, side, faults)
        place_worst = read(bf, cb, B1, arrange(row, side, by_place[-1][1]), left, SCORED_ON, side, faults)
    # "Mass the guns", one word at the first stop: its best part against its worst
    matters = None
    if len(mass_first) >= 2:
        ranked = sorted(mass_first.items(), key=lambda item: -item[1][0])
        top = read(bf, cb, B1, base, ranked[0][1][1], SCORED_ON, side, faults)
        low = read(bf, cb, B1, base, ranked[-1][1][1], SCORED_ON, side, faults)
        matters = {"best": ranked[0][0], "worst": ranked[-1][0], "x": round(_x(low, top), 4),
                   "best_x_own": round(_x(own["scored"], top), 4)}
    # PLAIN (A2): the guns behind the centre, none massed by the lead
    centre = {name: "centre" for name in places_of(row, side)}
    undo = _plain_side(bf, SIDES.index(side))
    try:
        plain = read(bf, cb, B1, arrange(row, side, centre) if centre else base, None, ALL_DICE, side, faults)
    finally:
        undo()
    own_all = {"exchange": (own["chosen"]["exchange"] + own["scored"]["exchange"]) / 2.0,
               "gave": own["chosen"]["gave"] + own["scored"]["gave"], "n": 40}
    setup = row["setup"]
    return {
        "battle": row["_id"], "field": str(setup.get("region")), "side": side,
        "lead": str(lead_of(setup[side]).get("name")), "nation": str(lead_of(setup[side]).get("nation")),
        "nature": str(lead_of(setup[side]).get("nature")), "enemy": str(lead_of(setup[foe]).get("name")),
        "men": [int(row["bodies"][0]), int(row["bodies"][1])],
        "odds": round(row["strength"][0] / max(row["strength"][1], 1e-9), 3),
        "guns": {"batteries": batteries(row, side), "next_door": [str(g.get("name")) for g in edge_guns(row, side)],
                 "as_led": as_led(row, side)},
        "hands_tried": tried,
        "own": {"exchange": round(own["scored"]["exchange"], 4), "gave": own["scored"]["gave"]},
        "best": {"exchange": round(best_scored["exchange"], 4), "gave": best_scored["gave"], "said": best[1]},
        "x": round(_x(own["scored"], best_scored), 4), "turned": _turned(own["scored"], best_scored),
        "place": (None if place_best is None else
                  {"best": by_place[0][1], "worst": by_place[-1][1],
                   "best_x_own": round(_x(own["scored"], place_best), 4),
                   "worst_x_own": round(_x(own["scored"], place_worst), 4)}),
        "matters": matters,
        "plain": {"exchange": round(plain["exchange"], 4), "own_x_plain": round(_x(plain, own_all), 4)},
        "faults": faults.out(), "seconds": round(time.time() - began, 1),
    }


def one_place(job) -> dict:
    """(d) and (C2): a gun corps that answered - brought up, or kept next door."""
    row, side = job
    bf, cb, B1, _B2 = _modules()
    faults = Faults()
    left = {"ask": True, "leave": 1}
    came = [str(g["name"]) for g in answered(row, side) if g.get("on_row") and g.get("edge_row")]
    name = came[0]
    others = {n: w for n, w in as_led(row, side).items() if n != name and w}
    chosen = {}
    for where in list(PARTS) + [EDGE]:
        alt = arrange(row, side, dict(others, **{name: where}))
        chosen[where] = read(bf, cb, B1, alt, left, CHOSEN_ON, side, faults)
    up = max(PARTS, key=lambda p: chosen[p]["exchange"])
    scored = {where: read(bf, cb, B1, arrange(row, side, dict(others, **{name: where})), left, SCORED_ON,
                          side, faults, watch=name) for where in (up, EDGE)}
    # "always brought up", behind the part its lead would choose (no post named)
    alt = arrange(row, side, dict(others, **{name: "centre"}))
    for r in alt["setup"][side]:
        if str(r.get("name")) == name:
            r.pop("post", None)
    led_up = read(bf, cb, B1, alt, left, ALL_DICE, side, faults)
    nxt = read(bf, cb, B1, arrange(row, side, dict(others, **{name: EDGE})), left, ALL_DICE, side, faults)
    setup = row["setup"]
    return {"battle": row["_id"], "field": str(setup.get("region")), "side": side, "gun": name,
            "lead": str(lead_of(setup[side]).get("name")), "nature": str(lead_of(setup[side]).get("nature")),
            "as_fought": as_led(row, side).get(name), "up_behind": up,
            "up_x_next": round(_x(scored[EDGE], scored[up]), 4),
            "led_up_x_next": round(_x(nxt, led_up), 4),
            "up_gave": scored[up]["gave"], "next_gave": scored[EDGE]["gave"],
            # the second reading (labelled): what next door buys is the gun corps' safety
            "gun_lost_up": int(round(scored[up]["lost"])), "gun_lost_next": int(round(scored[EDGE]["lost"])),
            "driven_off_up": scored[up]["own_gave"], "driven_off_next": scored[EDGE]["own_gave"],
            "faults": faults.out()}


def _table_hands(name: str, table: list) -> dict:
    print(f"\n{name}: {len(table)} battles")
    for r in table:
        print(f"  {r['battle']:26} {r['field'][:14]:14} {r['side'][:3]} {r['lead'][:14]:14} ({r['nature'][:4]}) "
              f"v {r['enemy'][:14]:14} odds {r['odds']:5.2f}  own {r['own']['exchange']:5.2f} -> best "
              f"{r['best']['exchange']:5.2f} x{r['x']:.3f}{'  TURNED' if r['turned'] else ''}  "
              f"own/plain x{r['plain']['own_x_plain']:.3f}"
              + (f"  place best x{r['place']['best_x_own']:.3f} worst x{r['place']['worst_x_own']:.3f}"
                 if r["place"] else "")
              + (f"  mass {r['matters']['best']}/{r['matters']['worst']} x{r['matters']['x']:.3f}"
                 if r["matters"] else "")
              + f"  [{r['hands_tried']} hands, {r['seconds']} s]")
        print(f"      guns {r['guns']['as_led']} next door {r['guns']['next_door']};  best: {r['best']['said']}")
    if not table:
        return {}
    x = geo(r["x"] for r in table)
    turned = sum(1 for r in table if r["turned"])
    plain = geo(r["plain"]["own_x_plain"] for r in table)
    mat = [r["matters"]["x"] for r in table if r["matters"]]
    return {"battles": len(table), "best_x_own": round(x, 4), "turned": turned, "own_x_plain": round(plain, 4),
            "matters": round(geo(mat), 4) if mat else None, "matters_on": len(mat)}


def hands(rows: list, jobs: int, record: str) -> int:
    sets = tens(rows)
    work = [("france", item) for item in sets["france"]] + [("courts", item) for item in sets["courts"]]
    print(f"France's ten: {len(sets['france'])}; the courts' ten: {len(sets['courts'])}; "
          f"the place ten: {len(sets['place'])}")
    faults = Faults()
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        done = list(pool.map(one_hand, [item for _name, item in work]))
        placed = list(pool.map(one_place, sets["place"]))
    for r in done + placed:
        faults.merge(r.pop("faults"))
    france = [r for (name, _i), r in zip(work, done) if name == "france"]
    courts = [r for (name, _i), r in zip(work, done) if name == "courts"]
    fr, co = _table_hands("FRANCE'S TEN (rule 3)", france), _table_hands("THE COURTS' TEN (the enemy's play)", courts)
    print(f"\nTHE PLACE TEN: {len(placed)} battles")
    for r in placed:
        print(f"  {r['battle']:26} {r['field'][:14]:14} {r['side'][:3]} {r['lead'][:14]:14} ({r['nature'][:4]}) "
              f"{r['gun']:12} fought {r['as_fought'] or 'up (his post)':13} up behind the {r['up_behind']:6} "
              f"x{r['up_x_next']:.3f} against next door  (his own post x{r['led_up_x_next']:.3f});  brought up it "
              f"lost {r['gun_lost_up']:,} men a battle and its army was driven off in {r['driven_off_up']} of 20, "
              f"next door {r['gun_lost_next']:,} and {r['driven_off_next']}")
    up_wins = sum(1 for r in placed if r["up_x_next"] >= BEATS)
    next_wins = sum(1 for r in placed if r["up_x_next"] <= 1.0 / BEATS)
    led = geo(r["led_up_x_next"] for r in placed) if placed else 0.0
    out = {"france": fr, "courts": co,
           "place": {"battles": len(placed), "up_beats_next": up_wins, "next_beats_up": next_wins,
                     "led_up_x_next": round(led, 4),
                     "gun_lost_up": int(round(sum(r["gun_lost_up"] for r in placed) / max(1, len(placed)))),
                     "gun_lost_next": int(round(sum(r["gun_lost_next"] for r in placed) / max(1, len(placed))))}}
    print("\nTHE BARS")
    if fr:
        a = fr["best_x_own"] <= BOUND and fr["turned"] <= TURNED_AT_MOST
        print(f"  rule 3 (a) the best hand against the marshal's own: x{fr['best_x_own']:.4f} (at most x{BOUND}), "
              f"turned {fr['turned']} of {fr['battles']} (at most {TURNED_AT_MOST}): {'MET' if a else 'MISSED'}"
              + ("" if fr["battles"] == 10 else f"  (read on {fr['battles']}: the harvest held no more)"))
        if fr["matters"] is not None:
            print(f"  rule 3 (b) massing on the best part against the worst: x{fr['matters']:.4f} on "
                  f"{fr['matters_on']} battles (at least x{MATTERS}): "
                  f"{'MET' if fr['matters'] >= MATTERS else 'MISSED'}")
        else:
            print("  rule 3 (b): NOT READ (no battle of the ten offered the word on two parts)")
    if placed:
        d = up_wins >= 2 and next_wins >= 2
        print(f"  rule 3 (d) the place: brought up beats next door in {up_wins} of {len(placed)}, next door "
              f"beats brought up in {next_wins} (at least 2 each): {'MET' if d else 'MISSED'}")
        print(f"       a second reading (labelled) - what next door buys is the guns' own safety: brought up the gun "
              f"corps lost {out['place']['gun_lost_up']:,} men a battle, next door {out['place']['gun_lost_next']:,}")
        c2 = max(led, 1.0 / max(led, 1e-9)) <= BOUND
        print(f"  (C2) always brought up (his own post) against always next door: x{led:.4f} "
              f"(neither by more than x{BOUND}): {'MET' if c2 else 'MISSED'}")
    if co:
        a1 = co["best_x_own"] <= BOUND and co["turned"] <= TURNED_AT_MOST
        print(f"  (A1) the best hand in the court's place against the court's own play: x{co['best_x_own']:.4f} "
              f"(at most x{BOUND}), turned {co['turned']} of {co['battles']}: {'MET' if a1 else 'MISSED'}")
        a2 = co["own_x_plain"] >= COSTS_AT_MOST
        print(f"  (A2) the court's own play against its guns left plain: x{co['own_x_plain']:.4f} "
              f"(at least x{COSTS_AT_MOST}): {'MET' if a2 else 'MISSED'}")
        if co["matters"] is not None:
            print(f"       (beside it) massing on the best part against the worst, the courts' ten: "
                  f"x{co['matters']:.4f} on {co['matters_on']} battles")
    _say_faults(faults)
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - the hands (the bars in tools/_funb5_measure.py's docstring, "
                     "written before this data).",
            "summary": out, "france": france, "courts": courts, "place": placed, "faults": faults.out()},
            indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


def _say_faults(faults: Faults) -> None:
    total = sum(faults.count.values())
    print(f"\nFAULTS: {total} in {faults.fights} fights read"
          + ("" if not total else "  " + ", ".join(f"{k} {faults.count[k]}" for k in FAULT_KEYS if faults.count[k])))
    for line in faults.shown[:20]:
        print("   " + line)
    if faults.ridden[0] or faults.ridden[1]:
        print(f"   the horse's rule: batteries ridden down by horse {faults.ridden[0]} times; enemy horse stood "
              f"on a battery whose line was gone and it was NOT ridden down {faults.ridden[1]} times (none allowed)")


# ── the cheap ways ──────────────────────────────────────────────────────────

def _edge_gun(index: int, nation: str) -> dict:
    return {"name": f"Guns{index}", "nation": nation, "men": 3000, "guns": 30, "edge": "own", "seen": 1}


def one_cheap(job) -> dict:
    row, side = job
    bf, cb, B1, _B2 = _modules()
    faults = Faults()
    base = arrange(row, side)
    nation = str(lead_of(row["setup"][side]).get("nation"))
    out = {"battle": row["_id"], "side": side, "field": str(row["setup"].get("region")),
           "lead": str(lead_of(row["setup"][side]).get("name"))}
    # (C3) none, one, two gun corps next door
    ladder = []
    for many in (0, 1, 2):
        alt = json.loads(json.dumps(base))
        alt["setup"].setdefault("edge_guns", {})[side] = [_edge_gun(i, nation) for i in range(many)]
        if not alt["setup"]["edge_guns"][side]:
            alt["setup"]["edge_guns"].pop(side)
        ladder.append(read(bf, cb, B1, alt, None, ALL_DICE, side, faults))
    out["ladder"] = {"one_x_none": round(_x(ladder[0], ladder[1]), 4), "two_x_one": round(_x(ladder[1], ladder[2]), 4),
                     "two_x_none": round(_x(ladder[0], ladder[2]), 4), "turned": _turned(ladder[0], ladder[2])}
    # (C4) the gun park: the battery twice, five and ten times its size
    rows = base["setup"][side]
    battery = next((r for r in rows if r.get("arm") == "artillery" and not r.get("lead")
                    and str(r["name"]) in batteries(row, side)), None)
    line = sorted((r for r in rows if r.get("arm") not in ("artillery", "cavalry") and not r.get("late")),
                  key=lambda r: -int(r["men"]))
    if battery is not None and line:
        own = read(bf, cb, B1, base, None, ALL_DICE, side, faults)
        park = {}
        for times in (2, 5, 10):
            more = int(battery["men"]) * (times - 1)
            if int(line[0]["men"]) - more < 1000:
                continue
            alt = json.loads(json.dumps(base))
            for r in alt["setup"][side]:
                if str(r["name"]) == str(battery["name"]):
                    r["men"] = int(r["men"]) * times
                    r["guns"] = int(r.get("guns") or max(1, int(battery["men"]) // 100)) * times
                    if r.get("whole"):
                        r["whole"] = int(r["whole"]) * times
                elif str(r["name"]) == str(line[0]["name"]):
                    r["men"] = int(r["men"]) - more
            park[str(times)] = round(_x(own, read(bf, cb, B1, alt, None, ALL_DICE, side, faults)), 4)
        out["park"] = {"guns": int(battery.get("guns") or 0), "from": str(line[0]["name"]), "x": park}
    out["faults"] = faults.out()
    return out


def one_corps_guns(job) -> dict:
    """(C6) every corps' own guns, the seam up against down, on a slice of the kept battles."""
    rows, fights = job
    bf, cb, B1, _B2 = _modules()
    faults = Faults()
    tally = {"up": collections.Counter(), "down": collections.Counter()}
    real = bf.every_corps_brings_guns
    for row in rows:
        alt = arrange(row, "attacker")
        for arm in ("up", "down"):
            bf.every_corps_brings_guns = real if arm == "up" else (lambda: False)
            try:
                for dice in range(fights):
                    fought = fight(bf, cb, B1, alt, None, dice, "attacker", faults)
                    a, d = int(fought["attacker"]), int(fought["defender"])
                    tally[arm]["n"] += 1
                    tally[arm]["A"] += d > a * 1.5
                    tally[arm]["D"] += a > d * 1.5
                    tally[arm]["a"] += a
                    tally[arm]["d"] += d
            finally:
                bf.every_corps_brings_guns = real
    return {"tally": {arm: dict(c) for arm, c in tally.items()}, "faults": faults.out()}


def cheap(rows: list, jobs: int, record: str, fights: int) -> int:
    sets = tens(rows)
    twenty = sets["france"] + sets["courts"]
    faults = Faults()
    slices = [(rows[i::max(1, jobs)], fights) for i in range(max(1, jobs))]
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        done = list(pool.map(one_cheap, twenty))
        corps = list(pool.map(one_corps_guns, slices))
    for r in done + corps:
        faults.merge(r.pop("faults"))
    print(f"(C3) GUNS NEXT DOOR ARE FREE - none, one, two gun corps at the side's own edge ({len(done)} battles)")
    for r in done:
        lad = r["ladder"]
        print(f"  {r['battle']:26} {r['field'][:14]:14} {r['side'][:3]} {r['lead'][:14]:14} one/none x{lad['one_x_none']:.3f}  "
              f"two/one x{lad['two_x_one']:.3f}  two/none x{lad['two_x_none']:.3f}{'  TURNED' if lad['turned'] else ''}")
    one = geo(r["ladder"]["one_x_none"] for r in done) if done else 0.0
    two = geo(r["ladder"]["two_x_one"] for r in done) if done else 0.0
    both = geo(r["ladder"]["two_x_none"] for r in done) if done else 0.0
    turned = sum(1 for r in done if r["ladder"]["turned"])
    c3 = bool(done) and 1.0 <= one <= BOUND and two <= one and turned * 10 <= 2 * len(done)
    print(f"  one against none x{one:.4f} (x1.00 to x{BOUND}); two against one x{two:.4f} (no more than the first); "
          f"two against none x{both:.4f}, turned {turned} of {len(done)} (at most 2 in 10): {'MET' if c3 else 'MISSED'}")
    parks = [r for r in done if r.get("park")]
    print(f"\n(C4) THE GUN PARK - the battery made larger, its men taken from the line ({len(parks)} battles with a battery)")
    for r in parks:
        print(f"  {r['battle']:26} {r['field'][:14]:14} {r['side'][:3]} {r['lead'][:14]:14} {r['park']['guns']:3} guns; "
              + "  ".join(f"x{t}: x{v:.3f}" for t, v in r["park"]["x"].items()) + f"  (men from {r['park']['from']})")
    park_out = {}
    for times in ("2", "5", "10"):
        got = [r["park"]["x"][times] for r in parks if times in r["park"]["x"]]
        if got:
            park_out[times] = {"x": round(geo(got), 4), "battles": len(got)}
    if "2" in park_out:
        c4 = park_out["2"]["x"] <= BOUND
        print(f"  twice its size (the ceiling) x{park_out['2']['x']:.4f} on {park_out['2']['battles']} battles "
              f"(at most x{BOUND}): {'MET' if c4 else 'MISSED'};  beside it: "
              + ", ".join(f"{t} times x{park_out[t]['x']:.4f} ({park_out[t]['battles']})" for t in ("5", "10")
                          if t in park_out))
    else:
        print("  NOT READ (no battle of the two tens had a battery and a line that could spare the men)")
    # (C5) one gun corps into several battles in one turn
    many = collections.Counter()
    for row in rows:
        more = row.get("more") or {}
        for side in SIDES:
            for gun in (more.get("map") or {}).get(side) or []:
                if gun.get("where") in ("fires_next_door", "answered_next_door"):
                    many[(row["_camp"], more.get("turn"), gun["name"])] += 1
    spread = collections.Counter(many.values())
    print(f"\n(C5) ONE GUN CORPS INTO SEVERAL BATTLES IN ONE TURN (from next door): "
          + ", ".join(f"{k} battle{'s' if k > 1 else ''}: {v} times" for k, v in sorted(spread.items()))
          + f";  its worth in each: x{one:.4f} (C3)")
    # (C6) every corps' own guns
    tally = {"up": collections.Counter(), "down": collections.Counter()}
    for r in corps:
        for arm in tally:
            tally[arm].update(r["tally"][arm])
    up, down = tally["up"], tally["down"]
    n = max(1, up["n"])
    moved_a = 100.0 * (up["A"] - down["A"]) / n
    moved_d = 100.0 * (up["D"] - down["D"]) / n
    loss_a = up["a"] / max(1, down["a"])
    loss_d = up["d"] / max(1, down["d"])
    c6 = abs(moved_a) <= 2.0 and abs(moved_d) <= 2.0 and max(loss_a, 1 / loss_a) <= 1.02 and max(loss_d, 1 / loss_d) <= 1.02
    print(f"\n(C6) EVERY CORPS' OWN GUNS, up against down, {len(rows)} battles x {fights} dice: attacker wins "
          f"{100.0 * down['A'] / n:.1f} -> {100.0 * up['A'] / n:.1f} ({moved_a:+.1f}), defender wins "
          f"{100.0 * down['D'] / n:.1f} -> {100.0 * up['D'] / n:.1f} ({moved_d:+.1f}); losses attacker x{loss_a:.4f}, "
          f"defender x{loss_d:.4f} (2 points, x1.02): {'MET' if c6 else 'MISSED'}")
    _say_faults(faults)
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - the cheap ways (the bars in tools/_funb5_measure.py's docstring, "
                     "written before this data).",
            "ladder": {"one_x_none": round(one, 4), "two_x_one": round(two, 4), "two_x_none": round(both, 4),
                       "turned": turned, "battles": len(done)},
            "park": park_out, "several_battles_a_turn": {str(k): v for k, v in sorted(spread.items())},
            "corps_guns": {"up": dict(up), "down": dict(down)}, "rows": done, "faults": faults.out()},
            indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


# ── re-fought readings: the duel, massing by nature, the range ──────────────

def one_refought(job) -> dict:
    """On a slice of the kept battles, each fought `fights` times as the
    campaign fought it: how often a battery fell silent where both sides had
    one in action; how often a lead massed his guns by his nature; how often a
    battery's fire reached a part it does not stand behind."""
    rows, fights = job
    bf, cb, B1, _B2 = _modules()
    faults = Faults()
    out = collections.Counter()
    for row in rows:
        alt = arrange(row, "attacker")
        is_pitched = pitched(row)
        for dice in range(fights):
            fought = fight(bf, cb, B1, alt, None, dice, "attacker", faults)
            record = fought["record"]
            timeline = record.get("timeline") or []
            blocks = record.get("blocks") or {}
            battery_ids = {i for i, b in blocks.items() if b.get("guns")}
            side_of = {i: b.get("side") for i, b in blocks.items()}
            in_action, far, could, fired = set(), False, False, False
            gave_hour = None
            for entry in timeline:
                guns = entry.get("guns") or {}
                at = guns.get("at") or {}
                now = entry.get("blocks") or {}
                if gave_hour is None and any(e.get("t") == "give_way" for e in entry.get("events") or []):
                    gave_hour = int(entry.get("hour") or 0)
                for shot in guns.get("shots") or []:
                    shooter = str(shot[0])
                    if shooter not in battery_ids:
                        continue
                    in_action.add(shooter)
                    fired = True
                    post = str((at.get(shooter) or [""])[0])
                    far = far or str(shot[1]) != post
                    beside = ("left", "right") if post == "centre" else ("centre",)
                    could = could or any(side_of.get(i) != side_of.get(shooter) and i not in battery_ids
                                         and str(v[2]) in beside and int(v[1]) != 2 for i, v in now.items())
            if battery_ids:
                out["battery"] += 1
                out["battery_far"] += far
                out["battery_fired"] += fired
                out["battery_could"] += could
                out["battery_could_far"] += could and far
            sides_in = {side_of.get(i) for i in in_action}
            if len(sides_in) == 2:
                out["both"] += 1
                out["both_silenced"] += any(e.get("t") == "silence" for entry in timeline
                                            for e in entry.get("events") or [])
            if is_pitched:
                hand = record.get("hand") or {}
                stops = hand.get("stops") or []
                said = hand.get("said") or []
                reached = bool(stops) and (gave_hour is None or gave_hour > int(stops[0])) \
                    and int(record.get("ended") or 0) > int(stops[0])
                for side in SIDES:
                    if not has_gun_corps(row, side):
                        continue
                    nature = str(lead_of(row["setup"][side]).get("nature") or "literal")
                    massed = any(w.get("word") == "guns" and w.get("side") == side and not w.get("yours")
                                 for w in said)
                    out["mass_sides"] += 1
                    out["massed"] += massed
                    out["mass_reached"] += reached
                    out[f"mass_reached_{nature}"] += reached
                    out[f"massed_{nature}"] += massed
    return {"tally": dict(out), "faults": faults.out()}


def refought(rows: list, jobs: int, fights: int) -> int:
    faults = Faults()
    tally = collections.Counter()
    slices = [(rows[i::max(1, jobs)], fights) for i in range(max(1, jobs))]
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        for r in pool.map(one_refought, slices):
            faults.merge(r.pop("faults"))
            tally.update(r["tally"])
    t = tally
    print(f"RE-FOUGHT ({len(rows)} battles x {fights} dice, each as the campaign fought it) - readings for a sweep; "
          f"the plan's rules 2 and 6 are read on the record as played (`--rules`)")
    print(f"  THE RANGE: a battery's fire reached a part it does not stand behind in {t['battery_far']} of "
          f"{t['battery']} fights with a gun corps as a battery ({100.0 * t['battery_far'] / max(1, t['battery']):.0f} "
          f"in 100);  a second reading (labelled) - of the {t['battery_could']} in which an enemy line stood beside "
          f"it in an hour it fired: {t['battery_could_far']} ({100.0 * t['battery_could_far'] / max(1, t['battery_could']):.0f} in 100)"
          f";  it fired at all in {t['battery_fired']}")
    print(f"  THE DUEL: both sides with a battery in action in {t['both']} fights, one silenced in "
          f"{t['both_silenced']} ({100.0 * t['both_silenced'] / max(1, t['both']):.0f} in 100; the bar: 10 to 60)")
    print(f"  MASSING BY NATURE: a lead massed his guns in {t['massed']} of {t['mass_sides']} pitched battle-sides "
          f"with a gun corps ({100.0 * t['massed'] / max(1, t['mass_sides']):.0f} in 100; the bar: 33);  of the "
          f"{t['mass_reached']} that reached the first stop: "
          + ", ".join(f"{name} {t['massed_' + key]} of {t['mass_reached_' + key]}"
                      for name, key in (("bold", "aggressive"), ("careful", "cautious"), ("to the letter", "literal"))))
    _say_faults(faults)
    return 0


# ── the plan's rules 1 (b), 2, 6 and the map ────────────────────────────────

def rules(rows: list, fights: int, record: str) -> int:
    bf, cb, B1, _B2 = _modules()
    out = {}
    # rule 1 (b)
    table = B1.judge(rows, fights, bf, cb)
    worst, lines, met = B1.verdict(table)
    judged = sum(1 for name, _lo, _hi in B1.BANDS if table[name]["battles"] >= B1.JUDGED_FROM)
    agreed = B1.agreement(rows)
    whole = bool(agreed["battles"]) and agreed["agree"] == agreed["battles"]
    print(f"RULE 1 (b) - the old odds stand, with the guns ({len(rows)} battles x {fights} dice, the hand laid aside)")
    print("\n".join(lines))
    print(f"  the bands: {'MET' if met and judged else 'MISSED' if judged else 'NOT JUDGED'} (worst miss x{worst:.2f} "
          f"of the bar, {judged} band(s) judged);  the army shown giving way is the game's in {agreed['agree']} of "
          f"{agreed['battles']}: {'MET' if whole else 'MISSED'}")
    for miss in agreed["disagree"][:8]:
        print(f"     {miss['battle']} ({miss['outcome']}): {'; '.join(miss['misses'])}")
    out["rule1"] = {"met": bool(met and judged and whole), "worst": round(worst, 3), "judged": judged,
                    "agree": [agreed["agree"], agreed["battles"]], "table": table}
    # rule 2 - the range is real (the record as played)
    with_battery = reached = 0
    for row in rows:
        hours = seen(row).get("hours") or []
        ids = set((seen(row).get("batteries") or {}).keys())
        if not ids:
            continue
        with_battery += 1
        far = False
        for hour in hours:
            guns = hour.get("guns") or {}
            at = guns.get("at") or {}
            for shot in guns.get("shots") or []:
                if str(shot[0]) in ids and str(shot[1]) != str((at.get(str(shot[0])) or [""])[0]):
                    far = True
        reached += far
    r2 = with_battery > 0 and reached * 10 >= 9 * with_battery
    print(f"\nRULE 2 - the range is real: in {reached} of {with_battery} battles with a battery some of its fire "
          f"landed in a part it does not stand behind (at least 9 in 10): {'MET' if r2 else 'MISSED'}  "
          f"(the muskets and the guns next door: F5, F6 on every fight)")
    out["rule2"] = {"met": bool(r2), "reached": reached, "with_battery": with_battery}
    # rule 6 - they appear (the record as played)
    france = [row for row in rows if pitched(row)
              and any(lead_of(row["setup"][s]).get("nation") == "France" for s in SIDES)]
    fired = sum(1 for row in france if any((h.get("guns") or {}).get("shots") or (h.get("guns") or {}).get("line")
                                           for h in seen(row).get("hours") or []))
    corps_fired = sum(1 for row in france if any((h.get("guns") or {}).get("shots")
                                                 for h in seen(row).get("hours") or []))
    both = [row for row in rows if batteries(row, "attacker") and batteries(row, "defender")]
    silenced = sum(1 for row in both if any(e.get("t") == "silence" for h in seen(row).get("hours") or []
                                            for e in h.get("events") or []))
    mass_sides = massed = 0
    for row in rows:
        if not pitched(row):
            continue
        said = (seen(row).get("hand") or {}).get("said") or []
        for side in SIDES:
            if not has_gun_corps(row, side):
                continue
            mass_sides += 1
            massed += any(w.get("word") == "guns" and w.get("side") == side and not w.get("yours") for w in said)
    r6a = bool(france) and fired * 10 >= 4 * len(france)
    r6b = bool(both) and len(both) <= silenced * 10 <= 6 * len(both)
    r6d = mass_sides > 0 and massed * 3 >= mass_sides
    print(f"\nRULE 6 - they appear: guns fired in {fired} of {len(france)} of France's pitched battles (at least 4 in "
          f"10): {'MET' if r6a else 'MISSED'};  a second reading - a gun CORPS fired in {corps_fired} of "
          f"{len(france)}")
    print(f"  both sides with a battery on the field: {len(both)} battles, one silenced in {silenced} (between 1 and "
          f"6 in 10): {'MET' if r6b else 'MISSED' if both else 'NOT READ'}")
    print(f"  a commander massed his guns by his nature in {massed} of {mass_sides} pitched battle-sides with a gun "
          f"corps (at least 1 in 3): {'MET' if r6d else 'MISSED'}")
    out["rule6"] = {"france_pitched": len(france), "fired": fired, "gun_corps_fired": corps_fired,
                    "both_batteries": len(both), "silenced": silenced, "mass_sides": mass_sides, "massed": massed,
                    "met": [bool(r6a), bool(r6b), bool(r6d)]}
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - the plan's rules 1 (b), 2 and 6 (as written December 5).",
            **out}, indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


def the_map(rows: list, camps: dict) -> int:
    """The gun corps on the map: what became of each, where it was when its side
    fought, and what the courts did with it."""
    last, alone, alone_foes, turns_alive, biggest = {}, collections.Counter(), collections.Counter(), \
        collections.Counter(), collections.Counter()
    fate = collections.defaultdict(list)
    bomb = collections.Counter()
    # (December 6) the trace's three later columns: the men of its own LINE in
    # its province, the hops to the nearest body of that line, and the largest
    # body of it within six hops. "With its army" = the line beside it is at
    # least half that largest body; "no army to join" = none within six hops.
    with_army, no_army, away, read = collections.Counter(), collections.Counter(), collections.Counter(), \
        collections.Counter()
    for camp, data in camps.items():
        seen_last = {}
        for row in data.get("trace") or []:
            turn, name, _nation, _at, men, friends, foes, _moved = row[:8]
            seen_last[name] = turn
            turns_alive[name] += 1
            biggest[name] = max(biggest[name], int(men))
            alone[name] += friends == 0
            alone_foes[name] += friends == 0 and foes > 0
            if len(row) >= 11:
                line_here, _hops, largest = int(row[8]), int(row[9]), int(row[10])
                read[name] += 1
                if largest <= 0:
                    no_army[name] += 1
                elif line_here * 2 >= largest:
                    with_army[name] += 1
                else:
                    away[name] += 1
        end = {g["name"]: g for g in (data.get("end") or {}).get("guns") or []}
        for name in sorted(set(seen_last) | set(end)):
            fate[name].append((camp, seen_last.get(name, 0), int(end.get(name, {}).get("men", 0))))
        for b in data.get("bombards") or []:
            bomb[b["nation"]] += 1
    print(f"{len(camps)} campaigns, {len(rows)} battles")
    print("WHAT BECAME OF EACH GUN CORPS")
    for name, items in sorted(fate.items()):
        alive = sum(1 for _c, _t, men in items if men > 0)
        print(f"  {name:13} standing at the end in {alive} of {len(items)}; alone in its province {alone[name]} of "
              f"{turns_alive[name]} turns ({alone_foes[name]} with an enemy army beside it); its largest "
              f"{biggest[name]:,} men")
    if read:
        print("DID EACH GUN CORPS STAND WITH ITS ARMY (the line beside it at least half the largest body of it within "
              "six provinces)")
        for name in sorted(read):
            could = with_army[name] + away[name]
            print(f"  {name:13} with its army {with_army[name]} of {could} turns it had one to join "
                  f"({100.0 * with_army[name] / max(1, could):.0f} in 100); away from it {away[name]}; "
                  f"no army within six provinces {no_army[name]} turns")
        could = sum(with_army.values()) + sum(away.values())
        print(f"  ALL           with its army {sum(with_army.values())} of {could} "
              f"({100.0 * sum(with_army.values()) / max(1, could):.0f} in 100)")
    where = collections.defaultdict(collections.Counter)
    lone = collections.Counter()
    lone_rows = []
    for row in rows:
        more = row.get("more") or {}
        for side in SIDES:
            lead = lead_of(row["setup"][side])
            for gun in (more.get("map") or {}).get(side) or []:
                where[str(lead.get("nation"))][gun["where"]] += 1
            if all(r.get("arm") == "artillery" for r in row["setup"][side]):
                lone[side] += 1
                foe = SIDES[1 - SIDES.index(side)]
                lone_rows.append((row["_id"], more.get("turn"), str(row["setup"].get("region")),
                                  str(lead.get("name")), int(lead.get("men") or 0),
                                  str(lead_of(row["setup"][foe]).get("name")),
                                  sum(int(r["men"]) for r in row["setup"][foe])))
    print("WHERE EACH COURT'S GUN CORPS WAS WHEN ITS SIDE FOUGHT")
    for nation, c in sorted(where.items(), key=lambda kv: -sum(kv[1].values())):
        total = sum(c.values())
        took_part = sum(v for k, v in c.items() if k in ("answered_next_door", "answered_up", "here",
                                                         "fires_next_door"))
        print(f"  {nation:10} {total:4} battle-sides; its guns took part in {took_part} "
              f"({100.0 * took_part / max(1, total):.0f} in 100)   " + "  ".join(f"{k} {v}" for k, v in c.most_common()))
    print(f"A GUN CORPS FIGHTING ALONE: defending {lone['defender']}, attacking {lone['attacker']}")
    for item in lone_rows[:12]:
        print("   ", item)
    print("BOMBARDMENTS ORDERED:", dict(bomb))
    return 0


# ── the fuzz: fields the campaigns never fought ─────────────────────────────

def _fuzz_battle(rng: random.Random, index: int) -> dict:
    def side_rows(nation: str):
        rows, guns_here = [], rng.random() < 0.6
        many = rng.randint(1, 5)
        for i in range(many):
            arm = rng.choice(["infantry"] * 4 + ["cavalry"])
            rows.append({"name": f"{nation}{i}", "nation": nation, "men": rng.randint(800, 30000), "arm": arm,
                         "nature": rng.choice(["aggressive", "cautious", "literal"]), "nature_shown": "",
                         "morale": rng.randint(40, 100), "rout_at": 25, "lead": i == 0,
                         "sovereign": rng.random() < 0.1 and i > 0, "late": rng.random() < 0.15 and i > 0})
            if rng.random() < 0.15 and i > 0:
                rows[-1]["road"], rows[-1]["hour"] = rng.choice(["own", "left", "right", "behind"]), rng.randint(2, 7)
            if rng.random() < 0.08:
                rows[-1]["square"] = 1
        if guns_here:
            men = rng.choice([300, 1800, 3000, 6000])
            rows.append({"name": f"{nation}Guns", "nation": nation, "men": men, "arm": "artillery",
                         "nature": "cautious", "nature_shown": "", "morale": rng.randint(40, 100), "rout_at": 25,
                         "lead": False, "sovereign": False, "late": False, "guns": max(1, men // 100)})
            if rng.random() < 0.5:
                rows[-1]["post"] = rng.choice(PARTS)
            if rng.random() < 0.2:
                rows[-1]["road"], rows[-1]["hour"] = rng.choice(["own", "left", "right"]), rng.randint(2, 6)
        if rng.random() < 0.05:                       # a gun corps alone
            rows = [dict(rows[-1], lead=True)] if rows[-1]["arm"] == "artillery" else rows
        return rows

    attacker, defender = side_rows("A"), side_rows("D")
    setup = {"hours": 8, "block_men": rng.choice([2000, 2500, 3000]), "region": "Fuzz",
             "terrain": rng.choice(["open", "forest", "hills", "mountains", "river", "marsh", "urban"]),
             "attacker": attacker, "defender": defender}
    edge = {}
    for side, nation in (("attacker", "A"), ("defender", "D")):
        if rng.random() < 0.35:
            edge[side] = [{"name": f"{nation}Edge{i}", "nation": nation, "men": 3000, "guns": rng.choice([5, 30, 60]),
                           "edge": rng.choice(["own", "left", "right"]), "seen": rng.choice([0, 1])}
                          for i in range(rng.randint(1, 2))]
    if edge:
        setup["edge_guns"] = edge
    if rng.random() < 0.7:
        hand = {s: {"points": rng.randint(0, 4)} for s in SIDES}
        if rng.random() < 0.5:
            side = rng.choice(SIDES)
            words = []
            for stop in (1, 2):
                for _ in range(rng.randint(0, 2)):
                    words.append([stop, rng.choice(["reserve", "guard", "guns", "horse", "hold", "back"]),
                                  rng.choice(PARTS)])
                words.append([stop, "stand", ""])
            hand[side].update({"ask": True, "final": True, "words": words})
            if rng.random() < 0.3:
                hand[side]["weight"], hand[side]["mode"] = rng.choice(PARTS), rng.choice(["attack", "receive"])
        setup["hand"] = hand
    bodies = [sum(int(r["men"]) for r in attacker), sum(int(r["men"]) for r in defender)]
    strength = [bodies[0] * rng.uniform(0.6, 1.8), bodies[1] * rng.uniform(0.6, 1.8)]
    return {"_id": f"fuzz#{index}", "setup": setup, "bodies": bodies, "strength": strength,
            "price": [rng.uniform(0.7, 1.4), rng.uniform(0.7, 1.4)],
            "law": [{"morale": float(rng.randint(40, 100)), "rout_at": 25, "doctrine": 1.0} for _ in SIDES]}


def one_fuzz(job) -> dict:
    start, many = job
    bf, cb, B1, _B2 = _modules()
    faults = Faults()
    for index in range(start, start + many):
        alt = _fuzz_battle(random.Random(f"fuzz|{index}"), index)
        try:
            fight(bf, cb, B1, alt, None, 0, "attacker", faults, twice=True)
        except Exception:
            pass                                    # counted as F1, with its words
    return faults.out()


def fuzz(many: int, jobs: int) -> int:
    faults = Faults()
    each = max(1, many // max(1, jobs))
    work = [(start, min(each, many - start)) for start in range(0, many, each)]
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        for out in pool.map(one_fuzz, work):
            faults.merge(out)
    print(f"THE FUZZ: {many} fields the campaigns never fought (lone gun corps, batteries on the road, guns in "
          f"square, hands of random words)")
    _say_faults(faults)
    return 0 if not sum(faults.count.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="")
    ap.add_argument("--tens", action="store_true")
    ap.add_argument("--hands", action="store_true")
    ap.add_argument("--cheap", action="store_true")
    ap.add_argument("--rules", action="store_true")
    ap.add_argument("--map", action="store_true")
    ap.add_argument("--fuzz", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--fights", type=int, default=3)
    ap.add_argument("--record", default="")
    ap.add_argument("--refought", action="store_true")
    ap.add_argument("--set", default="", help="NAME=value,... - the battlefield's figures, for a sweep")
    args = ap.parse_args()
    if args.set:
        os.environ["FUNB5_SET"] = args.set
        print(f"SWEEP: {args.set}")
    if args.fuzz:
        return fuzz(args.fuzz, args.jobs)
    runs = RUNS if not args.runs else (pathlib.Path(args.runs) if pathlib.Path(args.runs).is_absolute()
                                       else ROOT / args.runs)
    rows = kept(runs)
    print(f"{len(rows)} battles kept in {runs}")
    if not rows:
        return 2
    if args.tens:
        for name, items in tens(rows).items():
            print(f"{name}: {len(items)}")
            for row, side in items:
                lead = lead_of(row["setup"][side])
                print(f"   {row['_id']:26} {str(row['setup'].get('region'))[:14]:14} {side[:3]} "
                      f"{str(lead.get('name'))[:14]:14} {str(lead.get('nation')):8} men {row['bodies']} "
                      f"guns: {batteries(row, side)} next door {[g.get('name') for g in edge_guns(row, side)]} "
                      f"answered {[(g['name'], 'kept' if g['kept_next_door'] else 'up') for g in answered(row, side)]}")
        return 0
    if args.hands:
        return hands(rows, args.jobs, args.record)
    if args.cheap:
        return cheap(rows, args.jobs, args.record, args.fights)
    if args.rules:
        return rules(rows, args.fights, args.record)
    if args.refought:
        return refought(rows, args.jobs, args.fights)
    if args.map:
        return the_map(rows, campaigns(runs))
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
