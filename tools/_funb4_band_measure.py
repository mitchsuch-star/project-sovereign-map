"""Row FUN, Session FUN-B4 — "the hand on the defence" — the France band on
the COMMANDED arms: the session's seams down, each alone, and the tree as
shipped. The deploy gate's difficulty guard (DYNAMISM_SPEC.md §2: France holds
23–28 provinces at turn 40 on the commanded arms) through
`tools/playtest_driver.py` (`score_run.ARMS` CMD-H / CMD-A / CMD-M:
commanded_full40.json, forty turns, the mock parser), France's provinces on
the last `ledger` row. The driver answers every card — the player's own attack
and the turn's — with "Leave it to <marshal>" (its `battle_hand` dial).
    arm B3     this session's seam held DOWN (`tests/_funb4_seams.py`) — MUST
               reproduce FUN-B3's shipped reading
               (`tools/_funb3_band_2026_11_29.json` arm ALL: 28 / 28 / 28);
    arm ALL    the tree as shipped — MUST read arm B3 exactly (rule 1(b): every
               card left to the marshal is the turn with the seam down, board
               for board — here France's provinces).
The first run of this tool (November 30, 2026) carried two more arms for the
approved plan's decision 1 — the 50,000 count taking in the corps standing in
the province — and read them 18 / 28 / 28: below the guard, so the count was
not kept and its code was removed (`tools/_funb4_band_count_2026_11_30.json`
holds that run and its verdict).
Every run records the desk at each turn's head (`--record-desk`).
    .venv/Scripts/python.exe tools/_funb4_band_measure.py [--arms B3,ALL] [--jobs 3]
THIS PARENT RUNS PLAIN (never `-X utf8`). It must not carry INK_IRON_FIELD=0
(the suite's pin): every arm would then be the one throw.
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
MUST_READ = {"B3": {"CMD-H": 28, "CMD-A": 28, "CMD-M": 28}}       # FUN-B3's shipped reading


def _seams(tree: pathlib.Path) -> dict:
    """arm -> the seams held DOWN."""
    if str(tree) not in sys.path:
        sys.path.insert(0, str(tree))
    from tests._funb4_seams import FUNB4_SEAMS_DOWN
    return {"B3": list(FUNB4_SEAMS_DOWN), "ALL": []}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="B3,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="", help="a comma list of CMD-H / CMD-A / CMD-M (default all)")
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "tools" / "_funb4_band_2026_11_30.json"))
    args = ap.parse_args()
    import os
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[funb4] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    tree = pathlib.Path(args.tree).resolve()
    arms = _seams(tree)
    from tools import score_run as SR
    run_dir = tree / "tools" / "playtest_runs" / "funb4_band"
    record = {"_note": ("Row FUN, Session FUN-B4 - the France band on the commanded arms (the deploy "
                        "gate's difficulty guard, 23-28): score_run's CMD-H / CMD-A / CMD-M per arm, "
                        "France's provinces on the last ledger row; the driver leaves every card to "
                        "its marshal. Arm B3 holds this session's seam down and must read "
                        "28 / 28 / 28 (FUN-B3's shipped reading); arm ALL is the shipped tree and must "
                        "read arm B3 exactly (rule 1(b)). Written by tools/_funb4_band_measure.py."),
              "band": list(BAND), "must_read": MUST_READ, "arms": {}}
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(BAND_ARMS)
    jobs = [(arm, name) for arm in [a.strip() for a in args.arms.split(",") if a.strip()]
            for name in names]

    def _one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        print(f"[funb4] band {arm} {name} ...", flush=True)
        result = SR._run_driver(tree, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams + ["--record-desk"])
        if result["exit"] != 0:
            raise SystemExit(f"[funb4] band {arm} {name} failed: {result}")
        rows = [json.loads(line) for line in (arms_dir / name / "digest.jsonl")
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        desks = [r for r in rows if r.get("kind") == "desk"]
        cards = sum(1 for r in rows if r.get("kind") == "popup" and r.get("key") == "battle_hand"
                    and str(r.get("summary", "")).startswith("card"))
        last = desks[-1] if desks else {}
        goals = {"met": last.get("goals_met") or [], "closed": last.get("goals_closed") or [],
                 "next_at_40": last.get("goal_now") or ""}
        return arm, name, int(ledgers[-1]["provinces"]), result.get("seconds"), goals, cards

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for arm, name, provinces, seconds, goals, cards in pool.map(_one, jobs):
            row = record["arms"].setdefault(arm, {"seams": arms[arm]})
            row[name] = provinces
            row.setdefault("goals", {})[name] = goals
            row.setdefault("cards", {})[name] = cards
            print(f"[funb4] band {arm} {name}: {provinces} ({seconds} s); cards {cards}; goals met "
                  f"{[g[0] for g in goals['met']]}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = (all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured)
                         if measured else None)
        if arm in MUST_READ and measured:
            row["_reproduces"] = all(int(row[n]) == MUST_READ[arm][n] for n in measured)
    if "ALL" in record["arms"] and "B3" in record["arms"]:
        record["arms"]["ALL"]["_equals_B3"] = all(
            record["arms"]["ALL"].get(n) == record["arms"]["B3"].get(n) for n in BAND_ARMS
            if n in record["arms"]["ALL"])
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
