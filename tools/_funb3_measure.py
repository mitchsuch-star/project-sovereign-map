"""Row FUN, Session FUN-B3 — "the roads onto the field": the measure.

THE RULES, WRITTEN BEFORE THEIR DATA (November 29, 2026 — in Plan Mode with
the user, before a line of the session's rules was built and before any fight
with a road in it had been read; `docs/SYSTEMS_REFERENCE.md` §245 keeps the
text). A miss is reported as a miss, with its table; nothing is rounded into a
pass.

  RULE 1 — THE FIELD STILL GIVES THE OLD ODDS. FUN-B1's two rules, word for
  word as `tools/_funb1_measure.py` states them, judged by that tool unchanged
  with the hand laid aside (`--judge`):
    (a) on the kept 499 battles of `tools/playtest_runs/funb1_measure`. Their
        rows carry no road, and a row without a road must fight as FUN-B2
        fought it: the reading must be FUN-B2's kept reading EXACTLY
        (`tools/_funb2_field_2026_11_28.json`, the 499's table);
    (b) on a FRESH harvest of the same fourteen campaigns with this session's
        rules up (`tools/_funb1_measure.py --harvest --runs
        tools/playtest_runs/funb3_measure`): in every band of odds holding
        thirty battles or more each side wins within FIVE POINTS IN A HUNDRED
        of the one throw and each side's losses stay within A TENTH; and the
        second rule on EVERY battle of that harvest — the army the field shows
        giving way is the army the game sends from the field: a single
        disagreement is the rule missed.

  RULE 2 — A FRESH READER SEES THE SIDE. The 1805 opening, the player's first
  order "Ney, attack Mack", fought through the real `/command` and
  `/battle_hand` and left to Ney from the card. The campaign seeds are tried in
  this order — austerlitz, marengo, ulm, jena, wagram, lodi, historical — and
  the battle read is the FIRST on which five French corps or more besides Ney
  come onto Mack's field (if no seed gives five: the first with the most, and
  that is said). THE KEY is written to a file before a frame is made: for each
  French corps on that field besides Ney, the side the rule gives it off the
  map — "from the left edge", "from the right edge", "from the bottom edge
  (behind the French line)", "from the top edge (behind the enemy)". A fresh
  reader is shown the real battle window's frames, an hour a picture, the first
  six hours, and asked for each of those corps (named to him; the sides are
  not) from which edge it came onto the field. Three readers, each scored
  alone; THE RULE is met when EVERY reader names the side of at least FOUR IN
  FIVE of the corps (4 of 5; 5 of 6).

  RULE 3 — IT MATTERS, AND IT IS NO FREE WIN.
  THE TEN: from the fresh harvest's commanded campaigns, seeds in the tool's
  order, battles in the order fought — a battle qualifies when France attacks,
  50,000 men or more are engaged, and two French corps or more besides the lead
  marched to the guns (rows with a road of their own); no two on the same field
  under the same lead; one a campaign until every campaign has given one, then
  a second from each, and so on to ten. Fewer than ten qualifying: all that
  qualify, and that is said; fewer than six: the rule is not judged.
  A SET OF ROADS gives each French marching corps of a battle (its five
  largest; any others stay as the map had them) one of: behind our own line,
  our left, our right, behind the enemy. The hours each corps comes in, the
  enemy's rows, the men, the two strengths and the two prices are untouched;
  the hand is laid aside (no card, no word, no point).
  The EXCHANGE of a fight is the enemy's losses divided by ours; of a battle
  and a set of roads, the mean over the battle's dice. The CONTROL is every
  road "behind our own line". The BEST set and the WORST set are those with the
  highest and the lowest exchange among every set there is, CHOSEN on dice 0-19
  and SCORED on dice 20-39; AS THE MAP HAD THEM is scored on the same dice and
  reported beside them.
  The bound, read off the game before the data: the most the game gives today
  for coming at an enemy from several provinces is +3 on the dice — the enemy's
  losses x 1.073 (`WorldState.calculate_flanking_bonus`; `combat`'s dice
  multiplier, 0.025 a point).
  THE RULE: over the ten,
    NO FREE WIN — the geometric mean of (best set's exchange / the control's)
    on dice 20-39 is AT MOST 1.075, and the best sets turn AT MOST TWO of the
    ten from "his army stood" to "his army gave way" (each read as: gave way in
    more than half of dice 20-39);
    IT MATTERS — the geometric mean of (best set's exchange / worst set's) on
    dice 20-39 is AT LEAST 1.02.

  THE FRANCE BAND (reported, never gated): the forty-turn result of the three
  standard commanded runs with every seam down, with FUN-B2's and this
  session's down, with this session's alone down, and as shipped. The arm with
  this session's seams down must read FUN-B2's shipped 26 / 24 / 28 EXACTLY
  (`tools/_funb3_band_measure.py`).

  RULE 4 — THE HORSE. Written November 29, 2026, after the user's word that
  day ("do cavalry behave differently? if not, assure they do") and BEFORE a
  fight with the horse's rule in it had been read. The horse's rule
  (`battle_field.the_horse_charges`): shaken men break at a charge — a
  wavering block with enemy horse standing before it loses heart once, there
  and then; men in square do not; and horse that comes up behind the enemy is
  held back there until it is loosed. It moves heart, never weight.
    (a) THE OLD ODDS STAND — FUN-B1's two rules, judged as in rule 1 with the
        horse's rule UP, on the kept 499 and on the fresh harvest: the same
        bars (five points in a hundred, a tenth; the second rule on every
        battle). (Rule 1 (a)'s "exactly" is read with the horse's rule DOWN:
        it is the roads' own check, and the horse's rule changes any battle
        with horse in it by design.)
    (b) IT MATTERS — THE HORSE BATTLES are every battle of the fresh harvest
        (both arms, all fourteen campaigns) in which a corps of horse takes
        the field on either side. Each is fought on dice 0-39 with the hand
        laid aside and the horse's rule up. Of the CHARGES made in them (a
        wavering block struck by horse), AT LEAST ONE IN THREE breaks the
        block it strikes in that same hour. Fewer than twenty charges in all:
        the rule is not judged, and that is said.
    (c) NO FREE WIN — over the horse battles with horse on ONE side only, the
        geometric mean of (the exchange of the side that has the horse with
        the rule up / the same with the rule down; the exchange is the other
        side's losses over its own, the mean over dice 0-39) is AT MOST 1.075
        — the session's bound — and the rule turns AT MOST ONE BATTLE IN FIVE
        from "the other army stood" to "the other army gave way" (each read
        as: gave way in more than half of the dice).

  THE READINGS SO FAR (each kept; a miss is a miss).
  ROUND 1 —
    RULE 1 (a) the kept 499 and the kept 397: FUN-B2's exported code and this
        tree gave the same judged table, line for line. MET, exactly.
    RULE 1 (b) 430 battles: MET (worst miss x0.33 of the bar; the second rule
        430 of 430).
    RULE 2  MISSED. Seed austerlitz, four French corps besides Ney (no seed
        gave five, and that is said; four in five of four is all four).
        Readers 3 of 4, 3 of 4 and 4 of 4: the Guard, which comes from the
        right and is held back, was read as coming from the bottom. The reader
        shown the field alone (reported): 2 of 4.
    RULE 3  MISSED. Best over control x1.190 against "at most x1.075" (turned
        1 of 10; best over worst x1.246). Cause, FUNB3-8: a corps that came up
        behind its own line was sent to a wing where no enemy stood, and stood
        idle all day — the control was starved. The table is kept in
        `tools/_funb3_roads_round1_2026_11_29.json`.
  ROUND 2 (after FUNB3-8; a fresh harvest of 403 battles) —
    RULE 1 (a) the same table again, exactly. (b) MET (x0.37 of the bar, five
        bands judged; the second rule 403 of 403).
    RULE 3  MET: best over control x1.031, turned 0 of 10; best over worst
        x1.079 (the worst x0.955 of the control, the map's own roads x0.995).
  ROUND 3 (after the review's fixes and the horse's rule; a fresh harvest of
  412 battles; kept as `tools/_funb3_*_round3_2026_11_29.json`) —
    RULE 1 (a) exactly, with the horse's rule down. (b) MET (x0.37).
    RULE 3  MET: x1.013, turned 0 of 10; best over worst x1.061.
    RULE 4  (a) MET (kept 499: x0.53, 499 of 499; kept 397: x0.41, 397 of
        397). (b) MET: 217 of 535 charges broke their block that hour (0.41).
        (c) MET: x1.002, turned 0 of 112. Read off its table: a charge was
        made in 14 of the 112 battles with horse — "shaken" had also meant a
        part whose shaken men had already run, and the horse struck nobody.
  ROUND 4, THE READING OF RECORD (a commander on his own sends his horse
  where there are shaken men to charge; `tools/_funb3_roads_2026_11_29.json`,
  `tools/_funb3_field_2026_11_29.json`) —
    RULE 1 (a) exactly, with the horse's rule down. (b) MET (412 battles,
        x0.37 of the bar, five bands judged; the second rule 412 of 412).
    RULE 2  ROUND 2, on the changed screen: MET — readers 4, 4 and 4 of 4 (the
        field alone, reported: 4 of 4). `tools/_funb3_readers_2026_11_29.json`
        keeps both rounds word for word.
    RULE 3  MET: best over control x1.013, turned 0 of 10; best over worst
        x1.061 (the worst x0.955 of the control, the map's own roads x0.995).
    RULE 4  (a) MET, as round 3. (b) MET: 220 of 538 charges (0.41). (c) MET:
        x1.002, turned 0 of 112. A charge was made in 15 of the 112 battles
        with horse: said, in `docs/SYSTEMS_REFERENCE.md` §245.7.
    THE FRANCE BAND: 28 / 28 / 25, 26 / 27 / 28 and 26 / 24 / 28 with the
        seams down, each as it must read; as shipped 28 / 28 / 28 — the top
        of the 23-28 guard on all three runs.

    .venv/Scripts/python.exe tools/_funb3_measure.py --ten
    .venv/Scripts/python.exe tools/_funb3_measure.py --rule3 [--jobs 8] [--record]
    .venv/Scripts/python.exe tools/_funb3_measure.py --opening <out dir>
    .venv/Scripts/python.exe tools/_funb3_measure.py --said [--record]
    .venv/Scripts/python.exe tools/_funb3_measure.py --horse [--record]

THIS PARENT RUNS PLAIN (never `-X utf8`).
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import pathlib
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "tools" / "playtest_runs" / "funb3_measure"
RECORD = ROOT / "tools" / "_funb3_roads_2026_11_29.json"
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
OPENING_SEEDS = ("austerlitz", "marengo", "ulm", "jena", "wagram", "lodi", "historical")
KEY_MEN = 50000
BOUND = 1.075                 # no free win: best / control, at most
MATTERS = 1.02                # it matters: best / worst, at least
TURNED_AT_MOST = 2
CHOSEN_ON = range(0, 20)
SCORED_ON = range(20, 40)
ROADS = ("own", "left", "right", "behind")
SEARCHED_CORPS = 5
READERS = 3
READ_HOURS = 6
HORSE_DICE = range(0, 40)     # rule 4: every horse battle on these dice
CHARGES_JUDGED_FROM = 20      # ... fewer charges than this in all: (b) is not judged
BREAKS_AT_LEAST = 1.0 / 3.0   # (b) it matters: of the charges, this share breaks its block that hour
HORSE_TURNED_AT_MOST = 0.2    # (c) no free win: at most this share of battles turned to "gave way"


def _modules():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    from backend.game_logic import battle_field as bf
    from backend.game_logic import combat as cb
    import _funb1_measure as B1
    return bf, cb, B1


# ── the ten ─────────────────────────────────────────────────────────────────

def kept(runs: pathlib.Path = RUNS, plays=("commanded",)) -> dict:
    """(play, seed) -> that campaign's field battles, in the order fought."""
    out = {}
    for play in plays:
        for seed in SEEDS:
            path = runs / f"{play}_{seed}.json"
            if not path.exists():
                continue
            rows = json.loads(path.read_text(encoding="utf-8")).get("battles") or []
            for index, row in enumerate(rows):
                row["_id"] = f"{play}_{seed}#{index}"
                row["_seed"] = seed
            out[(play, seed)] = rows
    return out


def _lead(rows) -> str:
    return next((str(r["name"]) for r in rows if r.get("lead")), str(rows[0]["name"]) if rows else "")


def marching(row) -> list:
    """The indices of the attacker's corps that marched to the guns (a road of
    their own), the largest first."""
    rows = (row.get("setup") or {}).get("attacker") or []
    found = [i for i, r in enumerate(rows) if not r.get("lead") and str(r.get("road") or "") in ROADS]
    return sorted(found, key=lambda i: (-int(rows[i].get("men") or 0), str(rows[i].get("name"))))


def qualifies(row) -> bool:
    attacker = (row.get("setup") or {}).get("attacker") or []
    return bool(attacker and attacker[0].get("nation") == "France" and sum(row["bodies"]) >= KEY_MEN
                and len(marching(row)) >= 2)


def ten(runs: pathlib.Path = RUNS) -> list:
    """The ten, by structure and order alone (the rule's own words)."""
    by_seed = {seed: [row for row in rows if qualifies(row)]
               for (_play, seed), rows in kept(runs).items()}
    taken, seen = [], set()
    cursor = {seed: 0 for seed in by_seed}
    while len(taken) < 10:
        moved = False
        for seed in SEEDS:
            rows = by_seed.get(seed) or []
            while cursor.get(seed, 0) < len(rows):
                row = rows[cursor[seed]]
                cursor[seed] += 1
                key = (str(row["setup"].get("region")), _lead(row["setup"]["attacker"]))
                if key in seen:
                    continue
                seen.add(key)
                taken.append(row)
                moved = True
                break
            if len(taken) >= 10:
                break
        if not moved:
            break
    return taken


# ── a battle fought with a set of roads ─────────────────────────────────────

def fight(bf, cb, B1, row, roads, dice):
    """`roads`: {index of an attacking corps: its road}, or None — as the map
    had them. The hand is laid aside (the rule)."""
    setup = json.loads(json.dumps(row["setup"]))
    setup.pop("hand", None)
    for index, road in (roads or {}).items():
        setup["attacker"][int(index)]["road"] = road
    return bf.fight(setup, row["bodies"], row["strength"], row["price"],
                    rng=random.Random(f"{row['_id']}|{dice}"), routs=B1._routs(row, cb))


def read(bf, cb, B1, row, roads, dice_range) -> dict:
    """A set of roads' exchange over these dice (the mean of enemy losses /
    ours), and how often the enemy's army gave way."""
    ratios, gave = [], 0
    for dice in dice_range:
        fought = fight(bf, cb, B1, row, roads, dice)
        ratios.append(fought["defender"] / float(max(fought["attacker"], 1)))
        gave += fought["record"]["gave_way"] == "defender"
    return {"exchange": sum(ratios) / len(ratios), "gave": gave, "n": len(ratios)}


def _said(row, roads) -> str:
    rows = row["setup"]["attacker"]
    if roads is None:
        roads = {i: rows[i].get("road") for i in marching(row)}
    return ", ".join(f"{rows[int(i)]['name']} {road}" for i, road in sorted(roads.items()))


def one_battle(row) -> dict:
    bf, cb, B1 = _modules()
    began = time.time()
    searched = marching(row)[:SEARCHED_CORPS]
    control = {i: "own" for i in searched}
    scored = []
    for choice in itertools.product(ROADS, repeat=len(searched)):
        roads = dict(zip(searched, choice))
        scored.append((read(bf, cb, B1, row, roads, CHOSEN_ON)["exchange"], roads))
    scored.sort(key=lambda item: (-item[0], _said(row, item[1])))
    best, worst = scored[0], scored[-1]
    held = {"control": read(bf, cb, B1, row, control, SCORED_ON),
            "best": read(bf, cb, B1, row, best[1], SCORED_ON),
            "worst": read(bf, cb, B1, row, worst[1], SCORED_ON),
            "map": read(bf, cb, B1, row, None, SCORED_ON)}
    base = max(held["control"]["exchange"], 1e-9)
    return {
        "battle": row["_id"], "field": str(row["setup"].get("region")),
        "lead": _lead(row["setup"]["attacker"]), "enemy": _lead(row["setup"]["defender"]),
        "men": [int(row["bodies"][0]), int(row["bodies"][1])],
        "odds": round(row["strength"][0] / max(row["strength"][1], 1e-9), 3),
        "marching": [str(row["setup"]["attacker"][i]["name"]) for i in marching(row)],
        "sets_tried": len(scored),
        "scored_on_20_39": {name: {"exchange": round(got["exchange"], 4), "gave_way": got["gave"],
                                   "of": got["n"]} for name, got in held.items()},
        "best_over_control": round(held["best"]["exchange"] / base, 4),
        "best_over_worst": round(held["best"]["exchange"] / max(held["worst"]["exchange"], 1e-9), 4),
        "worst_over_control": round(held["worst"]["exchange"] / base, 4),
        "map_over_control": round(held["map"]["exchange"] / base, 4),
        "turned": bool(held["best"]["gave"] * 2 > held["best"]["n"]
                       and not held["control"]["gave"] * 2 > held["control"]["n"]),
        "roads": {"map": _said(row, None), "best": _said(row, best[1]), "worst": _said(row, worst[1])},
        "seconds": round(time.time() - began, 1),
    }


def _geo(table, key) -> float:
    return math.exp(sum(math.log(max(r[key], 1e-9)) for r in table) / len(table))


def rule3(jobs: int, record: bool, runs: pathlib.Path = RUNS) -> int:
    rows = ten(runs)
    print(f"{len(rows)} battles taken from {runs}")
    if not rows:
        return 2
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        table = list(pool.map(one_battle, rows))
    best, spread = _geo(table, "best_over_control"), _geo(table, "best_over_worst")
    worst, as_map = _geo(table, "worst_over_control"), _geo(table, "map_over_control")
    turned = sum(1 for r in table if r["turned"])
    for r in table:
        s = r["scored_on_20_39"]
        print(f"  {r['battle']:26} {r['field']:14} {r['lead']:10} v {r['enemy']:16} odds {r['odds']:5.2f}  "
              f"control {s['control']['exchange']:5.2f}  best x{r['best_over_control']:.3f}  worst "
              f"x{r['worst_over_control']:.3f}  as the map had it x{r['map_over_control']:.3f}  gave way "
              f"{s['control']['gave_way']:2}->{s['best']['gave_way']:2} of {s['best']['of']}"
              f"{'  TURNED' if r['turned'] else ''}  [{r['sets_tried']} sets, {r['seconds']} s]")
        print(f"      map: {r['roads']['map']} | best: {r['roads']['best']} | worst: {r['roads']['worst']}")
    judged = len(table) >= 6
    free_win = best <= BOUND and turned <= TURNED_AT_MOST
    matters = spread >= MATTERS
    print(f"NO FREE WIN: the best roads better the control's exchange x{best:.4f} (at most x{BOUND}); turned "
          f"from 'stood' to 'gave way': {turned} of {len(table)} (at most {TURNED_AT_MOST}) -> "
          + ("MET" if free_win else "MISSED"))
    print(f"IT MATTERS: best over worst x{spread:.4f} (at least x{MATTERS}) -> " + ("MET" if matters else "MISSED"))
    print(f"reported: the worst roads x{worst:.4f} of the control; the roads as the map had them x{as_map:.4f}")
    met = bool(judged and free_win and matters)
    print("RULE 3: " + ("MET" if met else "MISSED" if judged else "NOT JUDGED (fewer than six battles)")
          + ("" if len(table) == 10 else f" (read on {len(table)} battles: the harvest held no more)"))
    if record:
        data = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
        data["rule3"] = {
            "_note": ("Row FUN, Session FUN-B3 - rule 3, where a corps stood matters and is no free win "
                      "(the rule in tools/_funb3_measure.py's docstring, written before this data). Each "
                      "row: a pitched battle of a commanded campaign France attacked with two marching "
                      "corps or more; its exchange (enemy losses / ours) with every road 'behind our own "
                      "line' (the control), with the best and the worst set of roads (every set tried on "
                      "dice 0-19), and as the map had them - all scored on dice 20-39, the hand laid aside."),
            "harvest": str(runs.relative_to(ROOT)).replace("\\", "/"),
            "bound": BOUND, "matters": MATTERS, "turned_at_most": TURNED_AT_MOST, "battles": len(table),
            "best_over_control": round(best, 4), "best_over_worst": round(spread, 4),
            "worst_over_control": round(worst, 4), "map_over_control": round(as_map, 4),
            "turned": turned, "no_free_win": bool(free_win), "it_matters": bool(matters),
            "judged": bool(judged), "met": met, "table": table}
        RECORD.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"written: {RECORD}")
    return 0 if met else 1


# ── what is said and what is ruled (the men figure) ─────────────────────────

def said(record: bool, runs: pathlib.Path = RUNS) -> int:
    """The user's answer "The men who fought": the "Why:" clause counts the men
    who stood on the field, by the table's own 5-to-4 margin; the game's
    rulings on who was outnumbered keep reading every corps whole. Counted on
    the harvest: in how many battles would the two readings say something
    different (more men / close / fewer)?"""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from backend.game_logic.battle_telling import BETTER_MARGIN

    def reading(ours, his):
        return ("more" if ours >= BETTER_MARGIN * his else "fewer" if his >= BETTER_MARGIN * ours
                else "close")

    rows = [row for battles in kept(runs, plays=("commanded", "ambient")).values() for row in battles]
    differ, french = [], 0
    for row in rows:
        setup = row["setup"]
        field = [sum(int(r.get("men") or 0) for r in setup[side]) for side in ("attacker", "defender")]
        whole = [sum(int(r.get("whole") or r.get("men") or 0) for r in setup[side])
                 for side in ("attacker", "defender")]
        mine = (0 if setup["attacker"] and setup["attacker"][0].get("nation") == "France" else
                1 if setup["defender"] and setup["defender"][0].get("nation") == "France" else None)
        if mine is None:
            continue
        french += 1
        a, b = reading(field[mine], field[1 - mine]), reading(whole[mine], whole[1 - mine])
        if a != b:
            differ.append({"battle": row["_id"], "field": str(setup.get("region")),
                           "on_the_field": [field[mine], field[1 - mine], a],
                           "every_corps_whole": [whole[mine], whole[1 - mine], b]})
    print(f"{len(rows)} battles; France fought {french}; the two readings differ in {len(differ)}")
    for item in differ[:20]:
        print("  ", item)
    if record:
        data = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
        data["said_and_ruled"] = {
            "_note": ("The men figure (the user's answer: 'The men who fought'). The 'Why:' clause counts "
                      "the men who stood on the field; the game's rulings on who was outnumbered read every "
                      "corps whole. Here: the battles of the harvest France fought in which the two "
                      "readings class the numbers differently (more / close / fewer, at 5 to 4)."),
            "battles": len(rows), "france_fought": french, "differ": len(differ), "table": differ}
        RECORD.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"written: {RECORD}")
    return 0


# ── rule 4: the horse ───────────────────────────────────────────────────────

def horse_sides(row) -> list:
    """The sides of a kept battle that field a corps of horse."""
    setup = row.get("setup") or {}
    return [side for side in ("attacker", "defender")
            if any(r.get("arm") == "cavalry" for r in setup.get(side) or [])]


def horse(record: bool, runs: pathlib.Path = RUNS) -> int:
    """Rule 4 (b) and (c), as the docstring states them — written before this
    was run."""
    bf, cb, B1 = _modules()
    battles = [row for rows in kept(runs, plays=("commanded", "ambient")).values() for row in rows
               if horse_sides(row)]
    print(f"{len(battles)} battles with horse on the field, of the harvest in {runs}")
    shipped = bf.the_horse_charges
    charges = broke = 0
    table = []
    try:
        for row in battles:
            sides = horse_sides(row)
            mine = sides[0] if len(sides) == 1 else ""
            his = {"attacker": "defender", "defender": "attacker"}.get(mine, "")
            got = {}
            struck_here = broke_here = 0
            for name, seam in (("up", shipped), ("down", lambda: False)):
                bf.the_horse_charges = seam
                ratios, gave = [], 0
                for dice in HORSE_DICE:
                    fought = fight(bf, cb, B1, row, None, dice)
                    if name == "up":
                        for hour in fought["record"]["timeline"]:
                            for e in hour["events"]:
                                if e.get("t") in ("charge", "check"):
                                    struck_here += int(e.get("struck") or 0)
                                    broke_here += int(e.get("broke") or 0)
                    if mine:
                        ratios.append(fought[his] / float(max(fought[mine], 1)))
                        gave += fought["record"]["gave_way"] == his
                got[name] = {"exchange": (sum(ratios) / len(ratios)) if ratios else 0.0, "gave": gave}
            charges += struck_here
            broke += broke_here
            n = len(HORSE_DICE)
            item = {"battle": row["_id"], "field": str(row["setup"].get("region")),
                    "horse": "both" if len(sides) == 2 else mine,
                    "men": [int(row["bodies"][0]), int(row["bodies"][1])],
                    "charges": struck_here, "broke_that_hour": broke_here}
            if mine:
                item.update({
                    "exchange_up": round(got["up"]["exchange"], 4),
                    "exchange_down": round(got["down"]["exchange"], 4),
                    "up_over_down": round(got["up"]["exchange"] / max(got["down"]["exchange"], 1e-9), 4),
                    "gave_way_up": got["up"]["gave"], "gave_way_down": got["down"]["gave"], "of": n,
                    "turned": bool(got["up"]["gave"] * 2 > n and not got["down"]["gave"] * 2 > n)})
            table.append(item)
            print(f"  {item['battle']:26} {item['field']:14} horse: {item['horse']:8} charges {struck_here:4} "
                  f"broke {broke_here:4}"
                  + (f"  exchange x{item['up_over_down']:.3f}  gave way {item['gave_way_down']:2}->"
                     f"{item['gave_way_up']:2} of {n}" if mine else "  (horse on both sides: left out of (c))"))
    finally:
        bf.the_horse_charges = shipped
    one_sided = [item for item in table if item["horse"] != "both"]
    share = (broke / float(charges)) if charges else 0.0
    judged_b = charges >= CHARGES_JUDGED_FROM
    matters = judged_b and share >= BREAKS_AT_LEAST
    if judged_b:
        print(f"IT MATTERS: of {charges} charges, {broke} broke the block they struck in that hour "
              f"({share:.3f}; at least {BREAKS_AT_LEAST:.3f}) -> {'MET' if matters else 'MISSED'}")
    else:
        print(f"IT MATTERS: NOT JUDGED — {charges} charges in all (fewer than {CHARGES_JUDGED_FROM})")
    geo = _geo(one_sided, "up_over_down") if one_sided else 0.0
    turned = sum(1 for item in one_sided if item["turned"])
    judged_c = bool(one_sided)
    free = judged_c and geo <= BOUND and turned <= HORSE_TURNED_AT_MOST * len(one_sided)
    if judged_c:
        print(f"NO FREE WIN: the side with the horse betters its exchange x{geo:.4f} (at most x{BOUND}); "
              f"turned to 'gave way': {turned} of {len(one_sided)} (at most one in five) -> "
              f"{'MET' if free else 'MISSED'}")
    else:
        print("NO FREE WIN: NOT JUDGED — no battle with horse on one side only")
    met = (matters or not judged_b) and (free or not judged_c) and (judged_b or judged_c)
    print(f"RULE 4 (b), (c): {'MET' if met and judged_b and judged_c else 'NOT WHOLLY JUDGED' if met else 'MISSED'}")
    if record:
        data = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
        data["rule4_the_horse"] = {
            "_note": ("Row FUN, Session FUN-B3 - rule 4 (b) and (c), the horse (the rule in tools/_funb3_"
                      "measure.py's docstring, written before this data). Every battle of the harvest with a "
                      "corps of horse on the field, fought on dice 0-39 with the hand laid aside: the charges "
                      "made with the horse's rule up and how many broke the block they struck in that hour; "
                      "and the exchange of the side that has the horse, the rule up against the rule down."),
            "harvest": str(runs.relative_to(ROOT)).replace("\\", "/"), "battles": len(table),
            "charges": charges, "broke_that_hour": broke, "share": round(share, 4),
            "breaks_at_least": round(BREAKS_AT_LEAST, 4), "it_matters_judged": judged_b,
            "it_matters": bool(matters), "one_sided": len(one_sided), "up_over_down": round(geo, 4),
            "bound": BOUND, "turned": turned, "no_free_win_judged": judged_c, "no_free_win": bool(free),
            "table": table}
        RECORD.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"written: {RECORD}")
    return 0 if met else 1


# ── rule 2: the opening, staged, and its key ────────────────────────────────

EDGE_WORDS = {"left": "from the left edge", "right": "from the right edge",
              "back": "from the bottom edge (behind the French line)",
              "front": "from the top edge (behind the enemy)"}


def edge_of(corps: dict) -> str:
    """The edge of the screen a French corps of the opening comes on by — the
    attacker stands along the bottom, his left at the left (the window's own
    rule, `battle_field.gd` `_road_edge`)."""
    road = str(corps.get("road") or "")
    if road in ("left", "right"):
        return road
    if road == "behind" and str(corps.get("seat") or "") == "behind":
        return "front"
    return "back"


def opening(out_dir: pathlib.Path) -> int:
    """Stage the opening by the rule: the seeds in order, the first on which
    five French corps or more besides Ney come onto Mack's field (else the
    first with the most). Writes the conversation (for the walk) and THE KEY —
    before a frame is made."""
    sys.path.insert(0, str(ROOT / "tools"))
    import funb2_hand_walk as H

    def _leave(talk):
        talk.leave()
        return "the opening, left to Ney from the card"

    out_dir.mkdir(parents=True, exist_ok=True)
    found = []
    for seed in OPENING_SEEDS:
        kept_seeds, H.SEEDS = H.SEEDS, (seed,)
        try:
            manifest = H.stage(out_dir / f"try_{seed}", ["opening"], roads=True, scenes={"opening": _leave},
                               wanted={})
        finally:
            H.SEEDS = kept_seeds
        if "error" in manifest.get("opening", {}):
            continue
        talk = json.loads((out_dir / f"try_{seed}" / "opening.json").read_text(encoding="utf-8"))
        final = next(s["answer"]["battle_diorama"]["battlefield"] for s in talk["steps"]
                     if (s["answer"].get("battle_diorama") or {}).get("battlefield"))
        corps = [c for c in final["sides"]["attacker"]["corps"] if not c.get("lead")]
        found.append((seed, len(corps), corps, talk))
        print(f"  {seed:12} French corps besides Ney on the field: {len(corps)} "
              f"({', '.join(c['name'] for c in corps)})")
        if len(corps) >= 5:
            break
    if not found:
        print("no seed gave the opening battle")
        return 2
    seed, count, corps, talk = next((f for f in found if f[1] >= 5), max(found, key=lambda f: f[1]))
    stage_dir = out_dir / "stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    (stage_dir / "opening.json").write_text(json.dumps(talk, ensure_ascii=False), encoding="utf-8")
    key = {"seed": seed, "five_or_more": bool(count >= 5), "corps": count,
           "bar": int(math.ceil(0.8 * count)), "hours_shown": READ_HOURS,
           "key": {c["name"]: {"edge": edge_of(c), "words": EDGE_WORDS[edge_of(c)],
                               "hour": int(c.get("hour") or 1), "road": str(c.get("road") or "")}
                   for c in corps}}
    (out_dir / "key.json").write_text(json.dumps(key, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"the opening read: seed {seed}, {count} corps besides Ney"
          + ("" if count >= 5 else " (no seed gave five: the first with the most)")
          + f"; the bar is {key['bar']} of {count}")
    print(json.dumps(key["key"], indent=1))
    print(f"written: {out_dir / 'key.json'} and {stage_dir / 'opening.json'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ten", action="store_true")
    ap.add_argument("--rule3", action="store_true")
    ap.add_argument("--said", action="store_true")
    ap.add_argument("--horse", action="store_true")
    ap.add_argument("--opening", default="")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--runs", default=str(RUNS))
    args = ap.parse_args()
    runs = pathlib.Path(args.runs)
    if args.ten:
        for row in ten(runs):
            rows = row["setup"]["attacker"]
            print(f"  {row['_id']:26} {row['setup'].get('region'):14} {_lead(rows):10} "
                  f"men {row['bodies']}  marching: {_said(row, None)}")
        return 0
    if args.rule3:
        return rule3(args.jobs, args.record, runs)
    if args.said:
        return said(args.record, runs)
    if args.horse:
        return horse(args.record, runs)
    if args.opening:
        return opening(pathlib.Path(args.opening))
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
