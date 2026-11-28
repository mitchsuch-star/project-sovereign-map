"""Row FUN, Session FUN-3 — "goals" — the France band on the COMMANDED arms (the
brief's measure: "the France band reported, never gated"), and the ladder walk.
The deploy gate's difficulty guard (DYNAMISM_SPEC.md §2: France holds 23–28
provinces at turn 40 on the commanded arms) through `tools/playtest_driver.py`
(`score_run.ARMS` CMD-H / CMD-A / CMD-M: commanded_full40.json, forty turns, the
mock parser), France's provinces on the last `ledger` row.
    arm 0    every row of `tests/_fun3_seams.py` held DOWN through the driver's
             own `--seam` (no goal pays) — MUST reproduce row FUN-2b's reading
             (`tools/_fun2b_band_2026_11_27.json` arm ALL: 28 / 28 / 25);
    arm ALL  the tree as shipped — reported (the band is a guard, not FUN-3's gate).
Every run records the desk at each turn's head (`--record-desk`), so the record
also says which goals the commanded France met, and when (the ladder walk —
reported).
    .venv/Scripts/python.exe tools/_fun3_band_measure.py [--arms 0,ALL] [--jobs 3]
        [--tree <frozen copy>]
THIS PARENT RUNS PLAIN (never `-X utf8`).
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
STANDING = {"CMD-H": 28, "CMD-A": 28, "CMD-M": 25}


def _seams(tree: pathlib.Path) -> dict:
    """arm -> the seams held DOWN: "0" every row, "ALL" none."""
    if str(tree) not in sys.path:
        sys.path.insert(0, str(tree))
    from tests._fun3_seams import FUN3_SEAMS_DOWN
    return {"0": list(FUN3_SEAMS_DOWN), "ALL": []}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="0,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="", help="a comma list of CMD-H / CMD-A / CMD-M (default all)")
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "tools" / "_fun3_band_2026_11_27.json"))
    args = ap.parse_args()
    tree = pathlib.Path(args.tree).resolve()
    arms = _seams(tree)
    from tools import score_run as SR
    run_dir = tree / "tools" / "playtest_runs" / "fun3_band"
    record = {"_note": ("Row FUN, Session FUN-3 — the France band on the commanded arms (the deploy "
                        "gate's difficulty guard, 23–28; FUN-3 reports it, never gates): score_run's "
                        "CMD-H / CMD-A / CMD-M per arm, France's provinces on the last ledger row. Arm 0 "
                        "holds FUN-3's seam down (no goal pays) and must read 28 / 28 / 25 (row FUN-2b's "
                        "reading); arm ALL is the shipped tree. `goals` per run: each goal met (id, turn, "
                        "where) and closed, read off the last desk row. Written by tools/_fun3_band_measure.py."),
              "band": list(BAND), "standing": STANDING, "arms": {}}
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(BAND_ARMS)
    jobs = [(arm, name) for arm in [a.strip() for a in args.arms.split(",") if a.strip()]
            for name in names]

    def _one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        print(f"[fun3] band {arm} {name} ...", flush=True)
        result = SR._run_driver(tree, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams + ["--record-desk"])
        if result["exit"] != 0:
            raise SystemExit(f"[fun3] band {arm} {name} failed: {result}")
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
            print(f"[fun3] band {arm} {name}: {provinces} ({seconds} s); goals met "
                  f"{[g[0] for g in goals['met']]}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = (all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured)
                         if measured else None)
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
