"""Row FUN, Session FUN-B4 — "the hand on the defence": the measure's rules on
the battles played campaigns fight, and the turn left to its marshals against
the turn with the session's seam down.

THE RULES, WRITTEN BEFORE THEIR DATA (November 30, 2026 — in the plan the user
approved that day; `docs/SYSTEMS_REFERENCE.md` §246.5 keeps the text):

  RULE 1 — THE SAME TURN.
    (a) The turn fought ahead equals the turn fought for real, every turn, on a
        rolled seed and on the default seed (read before the build by the first
        proof — 80 of 80 turns —, and on the built road by `tests/test_funb4_
        the_hand_on_the_defence.py::TestTheTurnIsTheTurn::test_the_turn_fought_
        ahead_is_the_real_turn`).
    (b) `--equal`: with every card answered "Leave it to <marshal>" (the
        driver's default), the three commanded campaigns (CMD-H / CMD-A /
        CMD-M: historical, austerlitz, marengo, forty turns) are the campaigns
        with the session's seam down, BOARD FOR BOARD, EVERY TURN: each turn's
        save (`--save-at 1..40`), the save's stamp and each notice's id (a
        uuid4, drawn afresh on any run) set aside, is the same. One differing
        turn is the rule missed.

  RULE 2 — THE BATTLE WATCHED IS THE BATTLE APPLIED. In every battle fought by
    hand, the hours the real turn applies are the hours the player watched (the
    server compares them and says `hand_mismatch`; the session's runs read it
    over 30 battles fought with words, and the tests pin it).

  RULE 3 — THE HAND ON THE DEFENCE IS NO FREE WIN (`--rule3`). FUN-B2's rule 3
    (`tools/_funb2_measure.py`), for the side that DEFENDS. THE TEN: from a
    fresh harvest of the commanded campaigns on this tree (`--harvest`, seeds
    in FUN-B2's order, battles in the order fought), a battle qualifies when
    FRANCE DEFENDS (the defending lead is French), 50,000 men or more are
    engaged and the battle carried a hand (both leads hold its points). No two
    on the same field under the same enemy lead; one a campaign until every
    campaign has given one, then a second from each, and so on to ten. (FUN-B2's
    "three corps or more" is not asked: France defends with one or two corps in
    nearly every such battle — 3 of 29 in the commanded files read before the
    build had three — and the card's places, its plan and its words are then the
    hand.) The EXCHANGE is the attacker's losses over ours; the FILLED-IN hand
    is the card as filled in, left to our lead; the BEST hand is the best of
    every card the game allows x every plan (left to the lead), and — for the
    five best cards and the filled-in one — every script of words the purse
    affords at the two stops (no break-off: only the attacker can break off);
    CHOSEN on dice 0-19 and SCORED on dice 20-39. THE RULE: over the ten, the
    geometric mean of (best hand's exchange / filled-in hand's exchange) on dice
    20-39 is AT MOST 1.075, and the best hands turn AT MOST TWO of the ten from
    "his army stood" to "his army gave way" (each read as: gave way in more than
    half of dice 20-39). A miss is reported as a miss, with its table.

  RULE 4 — the defender's screen reads right (three fresh readers on the real
    window's pictures): the session's record (`tools/_funb4_readers_*.json`).
  RULE 5 — France's forty-turn result, REPORTED: `tools/_funb4_band_measure.py`.

    .venv/Scripts/python.exe tools/_funb4_measure.py --harvest [--jobs 7]
    .venv/Scripts/python.exe tools/_funb4_measure.py --rule3 [--jobs 6] [--record]
    .venv/Scripts/python.exe tools/_funb4_measure.py --equal [--jobs 6] [--record]

THIS PARENT RUNS PLAIN. It must not carry INK_IRON_FIELD=0 (the suite's pin).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import _funb2_measure as B2  # noqa: E402

RUNS = ROOT / "tools" / "playtest_runs" / "funb4_measure"
RECORD_RULE3 = ROOT / "tools" / "_funb4_hand_2026_11_30.json"
RECORD_EQUAL = ROOT / "tools" / "_funb4_equal_2026_11_30.json"
KEY_MEN = 50000
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")


# ── the ten ─────────────────────────────────────────────────────────────────

def _lead_row(rows) -> dict:
    return next((r for r in rows if r.get("lead")), rows[0] if rows else {})


def qualifies(row) -> bool:
    """France defends, 50,000 men or more, and the battle carried a hand."""
    setup = row.get("setup") or {}
    defender = setup.get("defender") or []
    hand = setup.get("hand") if isinstance(setup.get("hand"), dict) else None
    return bool(defender and _lead_row(defender).get("nation") == "France"
                and sum(row["bodies"]) >= KEY_MEN
                and hand and (hand.get("defender") or {}).get("points"))


def _kept(runs: pathlib.Path, plays=("commanded",)) -> dict:
    """seed -> the field battles of each play's campaign on that seed, in the
    order fought (the commanded campaign first) — FUN-B2's `kept`, for plays."""
    out = {}
    for seed in B2.SEEDS:
        rows = []
        for play in plays:
            path = runs / f"{play}_{seed}.json"
            if not path.exists():
                continue
            for index, row in enumerate(json.loads(path.read_text(encoding="utf-8")).get("battles") or []):
                row["_id"] = f"{play}_{seed}#{index}"
                row["_seed"] = seed
                rows.append(row)
        if rows:
            out[seed] = rows
    return out


def ten(runs: pathlib.Path = RUNS, plays=("commanded",)) -> list:
    by_seed = {seed: [row for row in rows if qualifies(row)] for seed, rows in _kept(runs, plays).items()}
    taken, seen = [], set()
    cursor = {seed: 0 for seed in by_seed}
    while len(taken) < 10:
        moved = False
        for seed in B2.SEEDS:
            rows = by_seed.get(seed) or []
            while cursor.get(seed, 0) < len(rows):
                row = rows[cursor[seed]]
                cursor[seed] += 1
                key = (str(row["setup"].get("region")), B2._lead(row["setup"]["attacker"]))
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


def harvest(jobs: int, plays=("commanded",)) -> int:
    """FUN-B1's harvest, on this tree, into this session's folder: the commanded
    campaigns (and, for the second reading, the hands-off ones), every battle
    the real turns applied (a turn fought ahead and a look are no battles of the
    campaign: `battle_hand.looking_ahead()`)."""
    import subprocess
    env = dict(os.environ, PYTHONHASHSEED="0", INK_IRON_FIELD="1", LLM_MODE="mock")
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START", "SOVEREIGN_SEED"):
        env.pop(key, None)
    return subprocess.call([sys.executable, str(ROOT / "tools" / "_funb1_measure.py"), "--harvest",
                            "--plays", ",".join(plays), "--seeds", ",".join(B2.SEEDS), "--jobs", str(jobs),
                            "--runs", str(RUNS)], env=env, cwd=str(ROOT))


def rule3(jobs: int, record: bool, plays=("commanded",), record_to: pathlib.Path = RECORD_RULE3) -> int:
    """`plays` ("commanded" is the rule's own set; the SECOND READING adds the
    hands-off campaigns on the same seeds where the commanded ones hold fewer
    than ten — reported as what it is, beside the first)."""
    rows = ten(RUNS, plays)
    print(f"{len(rows)} battles France defends taken from {RUNS} (plays: {', '.join(plays)})")
    if not rows:
        return 2
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        table = list(pool.map(B2.one_battle, [(row, "game", "defender") for row in rows]))
    geo = math.exp(sum(math.log(max(r["ratio"], 1e-9)) for r in table) / len(table))
    geo_card = math.exp(sum(math.log(max(r["ratio_best_card"], 1e-9)) for r in table) / len(table))
    geo_worst = math.exp(sum(math.log(max(r["ratio_worst_card"], 1e-9)) for r in table) / len(table))
    turned = sum(1 for r in table if r["turned"])
    for r in table:
        s = r["scored_on_20_39"]
        print(f"  {r['battle']:26} {r['field']:14} {r['lead']:10} v {r['enemy']:16} odds {r['odds']:5.2f} "
              f"pts {r['points']}  exchange {s['filled']['exchange']:5.2f} -> {s['best']['exchange']:5.2f} "
              f"x{r['ratio']:.3f} (card x{r['ratio_best_card']:.3f}, worst card x{r['ratio_worst_card']:.3f})  "
              f"gave way {s['filled']['gave_way']:2}->{s['best']['gave_way']:2} of {s['best']['of']}"
              f"{'  TURNED' if r['turned'] else ''}  [{r['cards_tried']} cards, {r['scripts_tried']} scripts, "
              f"{r['seconds']} s]")
        print(f"      best: {r['best_hand']}")
    met = geo <= B2.BOUND and turned <= B2.TURNED_AT_MOST and len(table) == 10
    print(f"the defender's best hand betters the exchange x{geo:.4f} (bound x{B2.BOUND}); the best card alone "
          f"x{geo_card:.4f}; the worst card x{geo_worst:.4f}")
    print(f"turned from 'his army stood' to 'it gave way': {turned} of {len(table)} (at most {B2.TURNED_AT_MOST})")
    print("RULE 3 (the defence): " + ("MET" if met else "MISSED") +
          ("" if len(table) == 10 else f" (read on {len(table)} battles: the harvest held no more)"))
    if record:
        record_to.write_text(json.dumps({
            "_note": ("Row FUN, Session FUN-B4 - rule 3 for the defender, the hand on the defence is no free "
                      "win (the rule in tools/_funb4_measure.py's docstring, written before this data). Each "
                      "row: a pitched battle of a commanded campaign France DEFENDED; its exchange (the "
                      "attacker's losses / ours) under the filled-in hand left to our lead and under the best "
                      "hand found - every card x plan, then every script of words for the five best cards and "
                      "the filled-in one, chosen on dice 0-19 - both scored on dice 20-39."),
            "harvest": str(RUNS.relative_to(ROOT)).replace("\\", "/"), "plays": list(plays),
            "bound": B2.BOUND, "turned_at_most": B2.TURNED_AT_MOST, "battles": len(table),
            "geometric_mean": round(geo, 4), "geometric_mean_best_card": round(geo_card, 4),
            "geometric_mean_worst_card": round(geo_worst, 4), "turned": turned, "met": bool(met),
            "table": table}, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"written: {record_to}")
    return 0 if met else 1


# ── rule 1(b): the turn left to its marshals is the turn with the seam down ──

def _board(path: pathlib.Path) -> str:
    state = json.loads(path.read_text(encoding="utf-8"))
    world = next((state[key] for key in ("world_state", "world") if isinstance(state.get(key), dict)), state)
    for key in ("saved_at", "save_name", "timestamp", "metadata"):
        state.pop(key, None)
    for row in (world.get("notifications") or []) if isinstance(world, dict) else []:
        if isinstance(row, dict) and "id" in row:
            row["id"] = "-"
    if isinstance(world, dict):
        world.pop("saved_at", None)
    return json.dumps(state, sort_keys=True, default=str)


def equal(jobs: int, record: bool, compare_only: bool = False) -> int:
    from tests._funb4_seams import FUNB4_SEAMS_DOWN
    from tools import score_run as SR
    turns = list(range(1, 41))
    run_dir = ROOT / "tools" / "playtest_runs" / "funb4_equal"
    arms = {"down": list(FUNB4_SEAMS_DOWN), "up": []}
    work = [] if compare_only else [(arm, name) for arm in arms for name in BAND_ARMS]

    def one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        argv = list(SR.ARMS[name]["argv"])
        at = argv.index("--save-at")
        argv[at + 1] = ",".join(str(t) for t in turns)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        result = SR._run_driver(ROOT, arms_dir, name, argv + seams)
        return arm, name, result

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for arm, name, result in pool.map(one, work):
            print(f"[funb4] equal {arm} {name}: exit {result['exit']} ({result['seconds']} s)")
            if result["exit"] != 0:
                raise SystemExit(f"[funb4] {arm} {name} failed: {result}")
    out = {"turns": len(turns), "runs": {}}
    missed = False
    for name in BAND_ARMS:
        same, differ, absent = 0, [], []
        for t in turns:
            # (the driver writes each run's saves in its own folder: <arm>/<run>/saves/<run>_t<turn>.json)
            paths = {arm: next((run_dir / arm / name / "saves").glob(f"{name}_t{t}.json"), None) for arm in arms}
            if not all(paths.values()):
                absent.append(t)
                continue
            if _board(paths["down"]) == _board(paths["up"]):
                same += 1
            else:
                differ.append(t)
        cards = 0
        digest = run_dir / "up" / name / "digest.jsonl"
        if digest.exists():
            cards = sum(1 for line in digest.read_text(encoding="utf-8").splitlines()
                        if '"key": "battle_hand"' in line and '"summary": "card' in line)
        out["runs"][name] = {"same": same, "differ": differ, "absent": absent, "cards_left_to_the_marshal": cards}
        missed = missed or bool(differ) or bool(absent)
        print(f"  {name}: {same} of {len(turns)} turns the same board"
              + (f"; DIFFER at {differ[:6]}" if differ else "") + (f"; no save at {absent[:6]}" if absent else "")
              + f"; cards answered 'leave' {cards}")
    out["met"] = not missed
    print("RULE 1(b): " + ("MET" if not missed else "MISSED"))
    if record:
        RECORD_EQUAL.write_text(json.dumps(dict(out, _note=(
            "Row FUN, Session FUN-B4 - rule 1(b): the three commanded campaigns with every card answered "
            "'Leave it to <marshal>' against the same campaigns with the session's seam down, each turn's "
            "save compared (its stamp and each notice's uuid set aside). Written by tools/_funb4_measure.py "
            "--equal.")), indent=1), encoding="utf-8")
        print(f"written: {RECORD_EQUAL}")
    return 0 if not missed else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--harvest", action="store_true")
    ap.add_argument("--rule3", action="store_true")
    ap.add_argument("--equal", action="store_true")
    ap.add_argument("--compare-only", action="store_true",
                    help="--equal: compare the runs already in tools/playtest_runs/funb4_equal")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--plays", default="commanded",
                    help="--harvest / --rule3: commanded (the rule's set) or commanded,ambient (the second reading)")
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[funb4] INK_IRON_FIELD=0 is set: the field would be down")
    plays = tuple(p for p in args.plays.split(",") if p)
    if args.harvest:
        return harvest(args.jobs, plays)
    if args.rule3:
        second = plays != ("commanded",)
        return rule3(args.jobs, args.record, plays,
                     RECORD_RULE3.with_name("_funb4_hand_second_reading_2026_11_30.json") if second else RECORD_RULE3)
    if args.equal:
        return equal(args.jobs, args.record, args.compare_only)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
