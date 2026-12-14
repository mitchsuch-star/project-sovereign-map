"""Row FUN, Session FUN-5 — "the sea made plain" — measure M2: the France band on
the COMMANDED arms, reported (never gated): FUN-4 as committed, the tree with
the session's two seams down, and the tree as it ships.

THE RULE, written December 12, 2026 BEFORE the data (the approved plan's M2):
"France's provinces at turn 40, 23–28, reported and never gated, HEAD against
the tree and seams down against up. Strait crossings and refusals counted per
side and per cause. Every series mover explained." So:
    arm HEAD   FUN-4 as committed (30e83b5d, a `git archive` export outside the
               repo) — expected to read FUN-4's shipped band exactly
               (`tools/_fun4_band_2026_12_08.json` arm ALL: 28 / 28 / 28);
    arm DOWN   the tree with `tests/_fun5_seams.py` held DOWN — the crossing
               gate as FUN-4 judged it, on the redrawn map with its new roads;
    arm ALL    the tree as it ships.
A difference between arms is said with the first ledger row where France
parts, and the strait crossings and closures each tree arm saw (the M1
recorder, `tools/_fun5_strait_audit.py`, rides the tree arms: it reads the
board and changes nothing).

The deploy gate's guard (DYNAMISM_SPEC.md §2: France holds 23–28 provinces at
turn 40) through `tools/playtest_driver.py` (`score_run.ARMS` CMD-H / CMD-A /
CMD-M: commanded_full40.json, forty turns, the mock parser), France's
provinces on the last `ledger` row.

    .venv/Scripts/python.exe tools/_fun5_band_measure.py --head-tree <export> [--jobs 3]
THIS PARENT RUNS PLAIN (never `-X utf8`). It must not carry INK_IRON_FIELD=0.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BAND = (23, 28)
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")
SEEDS = {"CMD-H": "historical", "CMD-A": "austerlitz", "CMD-M": "marengo"}
MUST_READ = {"HEAD": {"CMD-H": 28, "CMD-A": 28, "CMD-M": 28}}      # FUN-4's shipped reading
FLAGS = ["--record-desk", "--save-turn-replies"]


def _rows(p: pathlib.Path) -> list:
    f = p / "digest.jsonl"
    if not f.is_file():
        return []
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def _first_parting(a: pathlib.Path, b: pathlib.Path) -> str:
    la = [r for r in _rows(a) if r.get("kind") == "ledger"]
    lb = [r for r in _rows(b) if r.get("kind") == "ledger"]
    for ra, rb in zip(la, lb):
        if (ra.get("provinces"), ra.get("gold"), ra.get("strength")) != \
                (rb.get("provinces"), rb.get("gold"), rb.get("strength")):
            return (f"turn {ra.get('turn')}: provinces {ra.get('provinces')} / {rb.get('provinces')}, "
                    f"gold {ra.get('gold')} / {rb.get('gold')}, strength {ra.get('strength')} / {rb.get('strength')}")
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="HEAD,DOWN,ALL")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--head-tree", default="")
    ap.add_argument("--out", default=str(ROOT / "tools" / "_fun5_band_2026_12_12.json"))
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[fun5] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    from tools import score_run as SR
    from tools import _fun5_strait_audit as AU
    from tests._fun5_seams import FUN5_SEAMS_DOWN
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    if "HEAD" in arms and not (args.head_tree and (pathlib.Path(args.head_tree) / "tools").is_dir()):
        raise SystemExit("[fun5] arm HEAD wants --head-tree: a `git archive 30e83b5d` export")
    seams = {"HEAD": [], "DOWN": list(FUN5_SEAMS_DOWN), "ALL": []}
    run_dir = ROOT / "tools" / "playtest_runs" / "fun5_band"
    record = {"_note": ("Row FUN, Session FUN-5 - measure M2, the France band on the commanded arms (the "
                        "deploy gate's difficulty guard, 23-28), reported and never gated: score_run's "
                        "CMD-H / CMD-A / CMD-M per arm, France's provinces on the last ledger row. Arm HEAD "
                        "is FUN-4 as committed (expected: 28 / 28 / 28); arm DOWN holds the session's two "
                        "seams down; arm ALL is the shipped tree. Written by tools/_fun5_band_measure.py."),
              "band": list(BAND), "must_read": MUST_READ, "arms": {}}
    jobs = [(arm, name) for arm in arms for name in BAND_ARMS]

    def one(job):
        arm, name = job
        arms_dir = run_dir / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        flags = [flag for spec in seams[arm] for flag in ("--seam", spec)] + FLAGS
        print(f"[fun5] band {arm} {name} ...", flush=True)
        t0 = time.time()
        judged = None
        if arm == "HEAD":
            result = SR._run_driver(pathlib.Path(args.head_tree), arms_dir, name,
                                    list(SR.ARMS[name]["argv"]) + flags)
            code = result["exit"]
        else:
            events = arms_dir / f"{name}.events.jsonl"
            argv = (["--name", name, "--fresh", "--out", str(arms_dir), "--llm", "mock"]
                    + list(SR.ARMS[name]["argv"]) + flags)
            with (arms_dir / f"{name}.log").open("w", encoding="utf-8") as fh:
                code = subprocess.run([SR._python(), str(ROOT / "tools" / "_fun5_strait_audit.py"),
                                       "--child", str(events), "--"] + argv, cwd=str(ROOT),
                                      env=SR._env(arms_dir), stdout=fh, stderr=subprocess.STDOUT,
                                      text=True).returncode
            evs = ([json.loads(x) for x in events.read_text(encoding="utf-8").splitlines() if x.strip()]
                   if events.is_file() else [])
            j = AU._judge(evs)
            judged = {k: j[k] for k in ("crossings", "crossings_by_court_and_strait", "closures_seen",
                                        "closures_by_mover_strait_commander")}
            judged["breaches_crossed_while_closed"] = len(j["breaches_crossed_while_closed"])
            judged["retreats_across_a_closed_strait"] = len(j["retreats_across_a_closed_strait"])
        if code != 0:
            raise SystemExit(f"[fun5] band {arm} {name} failed: exit {code}")
        rows = _rows(arms_dir / name)
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        return arm, name, int(ledgers[-1]["provinces"]), round(time.time() - t0), judged

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for arm, name, provinces, seconds, judged in pool.map(one, jobs):
            row = record["arms"].setdefault(arm, {"seams": seams[arm]})
            row[name] = provinces
            if judged is not None:
                row.setdefault("straits", {})[name] = judged
            print(f"[fun5] band {arm} {name}: {provinces} ({seconds} s)", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = (all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured) if measured else None)
        if arm in MUST_READ and measured:
            row["_reproduces"] = all(int(row[n]) == MUST_READ[arm][n] for n in measured)
    for a, b in (("HEAD", "ALL"), ("DOWN", "ALL"), ("HEAD", "DOWN")):
        if a in record["arms"] and b in record["arms"]:
            record[f"_first_parting_{a}_vs_{b}"] = {
                n: _first_parting(run_dir / a / n, run_dir / b / n) for n in BAND_ARMS}
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: {n: r.get(n) for n in BAND_ARMS} for a, r in record["arms"].items()}))
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
