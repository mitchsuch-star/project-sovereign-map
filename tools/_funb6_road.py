"""Row FUN, Session FUN-B6 — the decisive blow, the general, Ulm — THE ROAD, PROVED FIRST.

The approved plan's first step (December 6, 2026): "Fingerprint 87faa043 and its
forty-turn road, before any edit." This is the campaign half of it (the
battlefield half is `tools/_funb6_fingerprint.py`); the tool is FUN-B5's
`tools/_funb5_road.py`, pointed at FUN-B5's commit.

THE RULE, WRITTEN BEFORE ANY FUN-B6 CODE: the three commanded campaigns of the
France band (`score_run.ARMS` CMD-H / CMD-A / CMD-M — historical, austerlitz,
marengo; forty turns; the driver leaves every card to its marshal), played on
FUN-B5's tree as committed (87faa043), are kept turn by turn. With every FUN-B6
seam held down the working tree must give the SAME BOARD ON EVERY TURN of all
three: each turn's save, its stamp and each notice's id (a uuid4) set aside,
exactly as FUN-B4's rule 1(b) compares (`tools/_funb4_measure.py`, `_board`).
One differing turn is the rule missed.

    --head     play the three campaigns on a tree whose code IS the commit
               (refused otherwise) and keep each turn's board (and its sha1 in
               the record, so the baseline outlives the run folder);
    --check    play them on the working tree with `tests/_funb6_seams.py`'s
               FUNB6_SEAMS_DOWN and compare, turn by turn;
    --record   write `tools/_funb6_road_2026_12_06.json`.

    .venv/Scripts/python.exe tools/_funb6_road.py --head --record [--jobs 3]
    .venv/Scripts/python.exe tools/_funb6_road.py --check --record [--jobs 3]

THIS PARENT RUNS PLAIN. It must not carry INK_IRON_FIELD=0 (the suite's pin).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUNS = ROOT / "tools" / "playtest_runs" / "funb6_road"
RECORD = ROOT / "tools" / "_funb6_road_2026_12_06.json"
HEAD_COMMIT = "87faa043"
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")
TURNS = list(range(1, 41))
# what must be the commit's for a baseline: the game, its data, the driver and its script
CODE = ("backend", "godot-client/project-sovereign/assets/maps", "tools/playtest_driver.py",
        "tools/score_run.py", "tools/playtest_scripts")


def _board(path: pathlib.Path) -> str:
    import _funb4_measure as B4
    return B4._board(path)


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _is_the_commit() -> str:
    """"" when the code this tool plays IS FUN-B5's commit; else why not."""
    head = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=str(ROOT),
                          capture_output=True, text=True).stdout.strip()
    if head != HEAD_COMMIT:
        return f"HEAD is {head}, not {HEAD_COMMIT}"
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *CODE], cwd=str(ROOT),
                           capture_output=True, text=True).stdout.strip()
    return f"the code differs from {HEAD_COMMIT}:\n{dirty}" if dirty else ""


def _play(arm: str, seams: list, jobs: int) -> None:
    from tools import score_run as SR

    def one(name):
        arms_dir = RUNS / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        argv = list(SR.ARMS[name]["argv"])
        at = argv.index("--save-at")
        argv[at + 1] = ",".join(str(t) for t in TURNS)
        flags = [flag for spec in seams for flag in ("--seam", spec)]
        result = SR._run_driver(ROOT, arms_dir, name, argv + flags)
        return name, result

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for name, result in pool.map(one, BAND_ARMS):
            print(f"[funb6] road {arm} {name}: exit {result['exit']} ({result['seconds']} s)", flush=True)
            if result["exit"] != 0:
                raise SystemExit(f"[funb6] {arm} {name} failed: {result}")


def _boards(arm: str) -> dict:
    """run -> {turn: sha1 of the board}, and France's provinces on the last ledger row."""
    out = {}
    for name in BAND_ARMS:
        turns = {}
        for t in TURNS:
            path = next((RUNS / arm / name / "saves").glob(f"{name}_t{t}.json"), None)
            if path is not None:
                turns[str(t)] = _sha(_board(path))
        digest = RUNS / arm / name / "digest.jsonl"
        provinces = None
        if digest.exists():
            rows = [json.loads(line) for line in digest.read_text(encoding="utf-8").splitlines() if line.strip()]
            ledgers = [r for r in rows if r.get("kind") == "ledger"]
            provinces = int(ledgers[-1]["provinces"]) if ledgers else None
        out[name] = {"boards": turns, "provinces_at_40": provinces}
    return out


def _load() -> dict:
    return json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}


def _write(record: dict) -> None:
    record["_note"] = (
        "Row FUN, Session FUN-B6 - the road proved first (the rule in tools/_funb6_road.py's docstring, "
        "written before any FUN-B6 code). head: the three commanded campaigns on FUN-B5's tree as committed "
        f"({HEAD_COMMIT}), a sha1 of every turn's board. check: the working tree with every FUN-B6 seam "
        "down, compared turn by turn.")
    RECORD.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print("wrote", RECORD)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--head", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--compare-only", action="store_true", help="--check: read the runs already on disk")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[funb6] INK_IRON_FIELD=0 is set: the field would be down")
    if args.head:
        why = _is_the_commit()
        if why:
            raise SystemExit(f"[funb6] --head is refused: {why}")
        _play("head", [], args.jobs)
        head = _boards("head")
        for name in BAND_ARMS:
            print(f"  {name}: {len(head[name]['boards'])} boards kept; France at turn 40: "
                  f"{head[name]['provinces_at_40']}")
        if args.record:
            record = _load()
            record["commit"] = HEAD_COMMIT
            record["head"] = head
            _write(record)
        return 0 if all(len(head[n]["boards"]) == len(TURNS) for n in BAND_ARMS) else 1
    if args.check:
        from tests._funb6_seams import FUNB6_SEAMS_DOWN
        kept = _load().get("head") or {}
        if not kept:
            raise SystemExit("[funb6] no baseline in the record: run --head --record on the commit first")
        if not args.compare_only:
            _play("down", list(FUNB6_SEAMS_DOWN), args.jobs)
        now = _boards("down")
        missed = False
        result = {}
        for name in BAND_ARMS:
            want, got = kept[name]["boards"], now[name]["boards"]
            differ = [int(t) for t in want if t in got and want[t] != got[t]]
            absent = [int(t) for t in want if t not in got]
            same = sum(1 for t in want if got.get(t) == want[t])
            result[name] = {"same": same, "of": len(want), "differ": differ, "absent": absent,
                            "provinces_at_40": now[name]["provinces_at_40"]}
            missed = missed or bool(differ) or bool(absent)
            print(f"  {name}: {same} of {len(want)} turns the same board as {HEAD_COMMIT}"
                  + (f"; DIFFER from turn {min(differ)} ({len(differ)} turns)" if differ else "")
                  + (f"; no save at {absent[:6]}" if absent else "")
                  + f"; France at turn 40: {now[name]['provinces_at_40']}")
        print("THE ROAD: " + ("PROVED - every FUN-B6 seam down is FUN-B5, board for board"
                              if not missed else "MISSED"))
        if args.record:
            record = _load()
            record["check"] = {"seams_down": list(FUNB6_SEAMS_DOWN), "runs": result, "met": not missed}
            _write(record)
        return 0 if not missed else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
