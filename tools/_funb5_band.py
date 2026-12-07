"""Row FUN, Session FUN-B5 — "the guns" — RULE 5, THE CAMPAIGN (the France band).

The approved plan's rule 5, written December 5, 2026 before any data:

    "France's provinces at turn 40 on the three kept campaigns, three ways:
    today's start with the switches off must read 28 / 28 / 28 as FUN-B4 does;
    the new start with the switches off, and the new start with them on, are
    reported with what became of each power's gun corps. Anything outside 23
    to 28 comes to you before it is kept."

The three kept campaigns are the deploy gate's commanded arms (`score_run.ARMS`
CMD-H / CMD-A / CMD-M: historical, austerlitz, marengo; forty turns; the mock
parser; the driver leaves every card to its marshal), played as FUN-B4's band
tool plays them (`tools/_funb4_band_measure.py`), France's provinces read off
the last `ledger` row.

    arm OLD    today's start, every FUN-B5 switch down (`tests/_funb5_seams.py`:
               the ten rows, the start among them — and so the seven map rules,
               which fall with the start). MUST read 28 / 28 / 28.
    arm START  the new start (the gun corps stand on the map) with every other
               FUN-B5 switch down: the battlefield's nine and the map's seven.
    arm ALL    the tree as shipped: everything up.

What became of each power's gun corps is read off the campaign's last save
(`saves/<arm>_t40.json`: where it stands and its men; "taken" for a prisoner,
"gone" when it is no longer on the roll; on the OLD arm none stands at all).

    .venv/Scripts/python.exe tools/_funb5_band.py [--arms OLD,START,ALL] [--jobs 3]

THIS PARENT RUNS PLAIN, with `INK_IRON_FIELD` and `INK_IRON_GUN_CORPS` unset
(the suite's pins would put the field and the gun corps down in every arm).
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
MUST_READ = {"OLD": {"CMD-H": 28, "CMD-A": 28, "CMD-M": 28}}       # FUN-B4's shipped reading
GUN_CORPS = ("Marmont", "Smola", "Kutaisov", "Holtzendorff", "Shrapnel")
OUT = ROOT / "tools" / "_funb5_band_2026_12_06.json"


def _arms() -> dict:
    """arm -> the switches held DOWN."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests._funb5_seams import FUNB5_FIELD_SEAMS_DOWN, FUNB5_MAP_SEAMS_DOWN, FUNB5_SEAMS_DOWN
    return {"OLD": list(FUNB5_SEAMS_DOWN),
            "START": list(FUNB5_FIELD_SEAMS_DOWN) + list(FUNB5_MAP_SEAMS_DOWN),
            "ALL": []}


def _guns(run: pathlib.Path, name: str) -> dict:
    """{gun corps: "<province> <men>", "taken", or "gone"} off the campaign's last save."""
    saves = sorted((run / "saves").glob(f"{name}_t*.json"),
                   key=lambda p: int(p.stem.rsplit("_t", 1)[-1]) if p.stem.rsplit("_t", 1)[-1].isdigit() else -1)
    if not saves:
        return {"_": "no save"}
    world = json.loads(saves[-1].read_text(encoding="utf-8")).get("world_state") or {}
    roll = world.get("marshals") or {}
    out = {"_turn": saves[-1].stem.rsplit("_t", 1)[-1]}
    for gun in GUN_CORPS:
        m = roll.get(gun) if isinstance(roll, dict) else None
        if m is None:
            out[gun] = "gone"
        elif m.get("captured_by"):
            out[gun] = f"taken by {m.get('captured_by')}"
        else:
            out[gun] = f"{m.get('location')} {int(m.get('strength') or 0)}"
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="OLD,START,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    for key in ("INK_IRON_FIELD", "INK_IRON_GUN_CORPS"):
        if os.environ.get(key, "") == "0":
            raise SystemExit(f"[funb5] {key}=0 is set: run this parent plain")
    arms = _arms()
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools import score_run as SR
    run_dir = ROOT / "tools" / "playtest_runs" / "funb5_band"
    record = {"_note": ("Row FUN, Session FUN-B5 - rule 5, the France band on the commanded arms (the deploy "
                        "gate's difficulty guard, 23-28): score_run's CMD-H / CMD-A / CMD-M per arm, France's "
                        "provinces on the last ledger row; the driver leaves every card to its marshal. OLD = "
                        "today's start with every FUN-B5 switch down (must read 28 / 28 / 28); START = the gun "
                        "corps on the map, every other switch down; ALL = the tree as shipped. Written by "
                        "tools/_funb5_band.py."),
              "band": list(BAND), "must_read": MUST_READ, "arms": {}}
    jobs = [(arm, name) for arm in [a.strip() for a in args.arms.split(",") if a.strip()] for name in BAND_ARMS]

    def _one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for spec in arms[arm] for flag in ("--seam", spec)]
        print(f"[funb5] band {arm} {name} ...", flush=True)
        result = SR._run_driver(ROOT, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams + ["--record-desk"])
        if result["exit"] != 0:
            raise SystemExit(f"[funb5] band {arm} {name} failed: {result}")
        rows = [json.loads(line) for line in (arms_dir / name / "digest.jsonl")
                .read_text(encoding="utf-8").splitlines() if line.strip()]
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        battles = sum(1 for r in rows if r.get("kind") == "battle")
        return arm, name, int(ledgers[-1]["provinces"]), result.get("seconds"), _guns(arms_dir / name, name), battles

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for arm, name, provinces, seconds, guns, battles in pool.map(_one, jobs):
            row = record["arms"].setdefault(arm, {"seams": arms[arm]})
            row[name] = provinces
            row.setdefault("guns", {})[name] = guns
            row.setdefault("battles", {})[name] = battles
            print(f"[funb5] band {arm} {name}: {provinces} ({seconds} s); battles {battles}; guns {guns}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured) if measured else None
        if arm in MUST_READ and measured:
            row["_reproduces"] = all(int(row[n]) == MUST_READ[arm][n] for n in measured)
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    for arm, row in record["arms"].items():
        print(f"  {arm:6} {[row.get(n) for n in BAND_ARMS]}  inside 23-28: {row.get('_holds')}"
              + (f"  reproduces FUN-B4's 28 / 28 / 28: {row.get('_reproduces')}" if arm in MUST_READ else ""))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
