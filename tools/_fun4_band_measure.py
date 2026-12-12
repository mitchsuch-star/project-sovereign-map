"""Row FUN, Session FUN-4 — "the turn diet" — measure M5: the France band on
the COMMANDED arms, reported (never gated), with every seam of the session down
and with the tree as it ships.

THE RULE, written December 8, 2026 BEFORE the data (the approved plan's M5):
"the France band reported, never gated; the forty-turn series re-pinned with
its history kept by name if it moves (the driver keeps answering the Envoys
list as it answered the letters, so it should not)". So:
    arm B6     every row of `tests/_fun4_seams.py` held DOWN — expected to read
               FUN-B6's shipped band exactly (`tools/_funb6_band_2026_12_07.json`
               arm ALL: 28 / 28 / 28); a different reading is said, with the
               first board that parts;
    arm ALL    the tree as it ships — expected to read arm B6 exactly: the
               session changes what is told and when a free letter opens, never
               what a court, a corps or a die does. The driver reads GET /mailbox
               at each turn's head and activates every letter the letter-book
               did not answer (FA-75), so a free letter that waits in Envoys is
               answered on the same turn it was before, by the same policy.
The deploy gate's guard (DYNAMISM_SPEC.md §2: France holds 23–28 provinces at
turn 40) through `tools/playtest_driver.py` (`score_run.ARMS` CMD-H / CMD-A /
CMD-M: commanded_full40.json, forty turns, the mock parser), France's provinces
on the last `ledger` row. Every run records the desk at each turn's head and
each End Turn's reply (`--record-desk`, `--save-turn-replies`), so the report's
head, the marks and the strip of a forty-turn campaign can be read afterwards.

    .venv/Scripts/python.exe tools/_fun4_band_measure.py [--arms B6,ALL] [--jobs 3]
THIS PARENT RUNS PLAIN (never `-X utf8`). It must not carry INK_IRON_FIELD=0
(the suite's pin): every arm would then be the one throw.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
BAND = (23, 28)
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")
MUST_READ = {"B6": {"CMD-H": 28, "CMD-A": 28, "CMD-M": 28}}       # FUN-B6's shipped reading


def _seams(tree: pathlib.Path) -> dict:
    """arm -> the seams held DOWN."""
    if str(tree) not in sys.path:
        sys.path.insert(0, str(tree))
    from tests._fun4_seams import FUN4_SEAMS_DOWN
    return {"B6": list(FUN4_SEAMS_DOWN), "ALL": []}


def _first_parting(a: pathlib.Path, b: pathlib.Path) -> str:
    """The first ledger row where two runs' France differs ("" when none)."""
    def rows(p: pathlib.Path) -> list:
        f = p / "digest.jsonl"
        if not f.is_file():
            return []
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    la = [r for r in rows(a) if r.get("kind") == "ledger"]
    lb = [r for r in rows(b) if r.get("kind") == "ledger"]
    for ra, rb in zip(la, lb):
        if (ra.get("provinces"), ra.get("gold"), ra.get("strength")) != \
                (rb.get("provinces"), rb.get("gold"), rb.get("strength")):
            return (f"turn {ra.get('turn')}: provinces {ra.get('provinces')} / {rb.get('provinces')}, "
                    f"gold {ra.get('gold')} / {rb.get('gold')}, strength {ra.get('strength')} / {rb.get('strength')}")
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="B6,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="", help="a comma list of CMD-H / CMD-A / CMD-M (default all)")
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "tools" / "_fun4_band_2026_12_08.json"))
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[fun4] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    tree = pathlib.Path(args.tree).resolve()
    arms = _seams(tree)
    from tools import score_run as SR
    run_dir = tree / "tools" / "playtest_runs" / "fun4_band"
    record = {"_note": ("Row FUN, Session FUN-4 - measure M5, the France band on the commanded arms (the "
                        "deploy gate's difficulty guard, 23-28), reported and never gated: score_run's "
                        "CMD-H / CMD-A / CMD-M per arm, France's provinces on the last ledger row. Arm B6 "
                        "holds the session's six seams down (expected: FUN-B6's 28 / 28 / 28); arm ALL is "
                        "the shipped tree (expected: arm B6 exactly). Written by tools/_fun4_band_measure.py."),
              "band": list(BAND), "must_read": MUST_READ, "arms": {}}
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(BAND_ARMS)
    jobs = [(arm, name) for arm in [a.strip() for a in args.arms.split(",") if a.strip()]
            for name in names]

    def _one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        print(f"[fun4] band {arm} {name} ...", flush=True)
        result = SR._run_driver(tree, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams
                                + ["--record-desk", "--save-turn-replies"])
        if result["exit"] != 0:
            raise SystemExit(f"[fun4] band {arm} {name} failed: {result}")
        rows = [json.loads(line) for line in (arms_dir / name / "digest.jsonl")
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        popups = sum(1 for r in rows if r.get("kind") == "popup")
        return arm, name, int(ledgers[-1]["provinces"]), result.get("seconds"), popups

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for arm, name, provinces, seconds, popups in pool.map(_one, jobs):
            row = record["arms"].setdefault(arm, {"seams": arms[arm]})
            row[name] = provinces
            row.setdefault("popups_answered", {})[name] = popups
            print(f"[fun4] band {arm} {name}: {provinces} ({seconds} s); popups answered {popups}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = (all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured)
                         if measured else None)
        if arm in MUST_READ and measured:
            row["_reproduces"] = all(int(row[n]) == MUST_READ[arm][n] for n in measured)
    if "ALL" in record["arms"] and "B6" in record["arms"]:
        record["arms"]["ALL"]["_equals_B6"] = all(
            record["arms"]["ALL"].get(n) == record["arms"]["B6"].get(n) for n in BAND_ARMS
            if n in record["arms"]["ALL"])
        record["arms"]["ALL"]["_first_parting"] = {
            n: _first_parting(run_dir / "B6" / n, run_dir / "ALL" / n) for n in BAND_ARMS
            if n in record["arms"]["ALL"]}
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
