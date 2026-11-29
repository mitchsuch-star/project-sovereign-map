"""Row FUN, Session FUN-B2 — "the order of battle and the hand" — the France
band on the COMMANDED arms: the session's seams down, and the tree as shipped.
The deploy gate's difficulty guard (DYNAMISM_SPEC.md §2: France holds 23–28
provinces at turn 40 on the commanded arms) through `tools/playtest_driver.py`
(`score_run.ARMS` CMD-H / CMD-A / CMD-M: commanded_full40.json, forty turns, the
mock parser), France's provinces on the last `ledger` row.
    arm 0    FUN-B1's seam AND this session's three held DOWN (every battle the
             one throw) — MUST reproduce row FUN-3's reading, 28 / 28 / 25: with
             the field off the session moved nothing;
    arm B1   this session's three seams held DOWN, the field up
             (`tests/_funb2_seams.py`: every part of a line at one pace, no
             battle waits and no point is held, a field battle that hangs opens
             the old table's day) — MUST reproduce FUN-B1's shipped reading
             (`tools/_funb1_band_2026_11_28.json` arm ALL: 26 / 27 / 28): the
             session moved nothing but through its seams;
    arm ALL  the tree as shipped — REPORTED per arm. The driver leaves every
             battle that waits to its lead (`--battle-hand` at its default), so
             this is the band with each marshal fighting his wing as the man he
             is, each lead spending the battle's points his own way, and no day
             of clashes after a field battle. The band is a guard, not this
             session's gate: what is judged are the three rules
             (`tools/_funb1_measure.py`, `tools/_funb2_measure.py`).
Every run records the desk at each turn's head (`--record-desk`), as FUN-3's did.
    .venv/Scripts/python.exe tools/_funb2_band_measure.py [--arms 0,B1,ALL] [--jobs 3]
THIS PARENT RUNS PLAIN (never `-X utf8`). It must not carry INK_IRON_FIELD=0
(the suite's pin): arms B1 and ALL would then be arm 0.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
BAND = (23, 28)
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")
MUST_READ = {"0": {"CMD-H": 28, "CMD-A": 28, "CMD-M": 25},        # row FUN-3's reading
             "B1": {"CMD-H": 26, "CMD-A": 27, "CMD-M": 28}}       # FUN-B1's shipped reading


def _seams(tree: pathlib.Path) -> dict:
    """arm -> the seams held DOWN."""
    if str(tree) not in sys.path:
        sys.path.insert(0, str(tree))
    from tests._funb1_seams import FUNB1_SEAMS_DOWN
    from tests._funb2_seams import FUNB2_SEAMS_DOWN
    return {"0": list(FUNB1_SEAMS_DOWN) + list(FUNB2_SEAMS_DOWN), "B1": list(FUNB2_SEAMS_DOWN), "ALL": []}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="0,B1,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="", help="a comma list of CMD-H / CMD-A / CMD-M (default all)")
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "tools" / "_funb2_band_2026_11_28.json"))
    args = ap.parse_args()
    import os
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[funb2] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    tree = pathlib.Path(args.tree).resolve()
    arms = _seams(tree)
    from tools import score_run as SR
    run_dir = tree / "tools" / "playtest_runs" / "funb2_band"
    record = {"_note": ("Row FUN, Session FUN-B2 - the France band on the commanded arms (the deploy "
                        "gate's difficulty guard, 23-28): score_run's CMD-H / CMD-A / CMD-M per arm, "
                        "France's provinces on the last ledger row. Arm 0 holds the field's seam and "
                        "this session's three down and must read 28 / 28 / 25 (row FUN-3's reading); "
                        "arm B1 holds this session's three down with the field up and must read "
                        "26 / 27 / 28 (FUN-B1's shipped reading); arm ALL is the shipped tree, every "
                        "battle that waits left to its lead - reported. `goals` per run: each goal "
                        "met and closed, read off the last desk row. Written by "
                        "tools/_funb2_band_measure.py."),
              "band": list(BAND), "must_read": MUST_READ, "arms": {}}
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(BAND_ARMS)
    jobs = [(arm, name) for arm in [a.strip() for a in args.arms.split(",") if a.strip()]
            for name in names]

    def _one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        print(f"[funb2] band {arm} {name} ...", flush=True)
        result = SR._run_driver(tree, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams + ["--record-desk"])
        if result["exit"] != 0:
            raise SystemExit(f"[funb2] band {arm} {name} failed: {result}")
        rows = [json.loads(line) for line in (arms_dir / name / "digest.jsonl")
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        desks = [r for r in rows if r.get("kind") == "desk"]
        last = desks[-1] if desks else {}
        goals = {"met": last.get("goals_met") or [], "closed": last.get("goals_closed") or [],
                 "next_at_40": last.get("goal_now") or ""}
        return arm, name, int(ledgers[-1]["provinces"]), result.get("seconds"), goals

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for arm, name, provinces, seconds, goals in pool.map(_one, jobs):
            row = record["arms"].setdefault(arm, {"seams": arms[arm]})
            row[name] = provinces
            row.setdefault("goals", {})[name] = goals
            print(f"[funb2] band {arm} {name}: {provinces} ({seconds} s); goals met "
                  f"{[g[0] for g in goals['met']]}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = (all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured)
                         if measured else None)
        if arm in MUST_READ and measured:
            row["_reproduces"] = all(int(row[n]) == MUST_READ[arm][n] for n in measured)
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
