"""Row FUN, Session FUN-4 — "the turn diet" — measure M5's second half: the
BASELINE_SERIES attribution (December 8, 2026): whether the session's rows move
the ambient forty-turn series (`tests/test_ai_intent_threat_migration.py
--emit-series`, the idle France on the historical seed). Each seam is wrapped in
the child and its reads COUNTED (an arm whose seam never bites cannot pass for a
byte-identical one). The prior is HEAD's `BASELINE_SERIES` (never the working
tree's), the S14k rig's rule.

THE RULE, written before the data (the approved plan's M5): "the forty-turn
series re-pinned with its history kept by name if it moves". The session tells
the turn and decides when a free letter opens; it moves no court, corps or die —
so BOTH arms are expected to reproduce the prior byte for byte, and a reading
that moves is re-pinned with the history kept by name.

Arms:
    0          every row of `tests/_fun4_seams.py` down — the tree before the session
    ALL        the tree as shipped (every seam up)
    +ROW       every row down but ROW

    .venv/Scripts/python.exe tools/_fun4_series_arms.py [--arms 0,ALL] [--jobs 2]

Writes tools/_fun4_series_arms_final.json (a re-run writes its own via --out).
THIS PARENT must not carry INK_IRON_FIELD=0 (the suite's pin).

FUN4-30 (December 8, 2026): the prior is the SUITE's pin, and the suite holds
three of the game's switches down (`tests/conftest.py`: INK_IRON_FIELD,
INK_IRON_GUN_CORPS, INK_IRON_RETREAT_COVER = "0", read from that file by
`suite_pins`) — so the reading that answers the rule is taken the same way:
`--pins suite` (the default) sets them in each child. The first run of this tool
held none of them and compared that against the pin (both arms parted at 8,
identically: the gun corps move the courts from turn 8). `--pins none` is the
game as it ships, read against HEAD's own series taken the same way
(`--head`, a clean export of HEAD), never against the pin.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tests" / "test_ai_intent_threat_migration.py"
SCENARIO = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
sys.path.insert(0, str(ROOT))
from tests._fun4_seams import FUN4_SEAMS_BY_ROW  # noqa: E402

ROWS = list(FUN4_SEAMS_BY_ROW)


def _shipped() -> dict:
    return {row: "real" for row in ROWS}


def _arms() -> dict:
    down = {row: "down" for row in ROWS}
    arms = {
        "0": (dict(down), ""),
        "ALL": (_shipped(), ""),
    }
    for row in ROWS:
        arms["+" + row] = ({**down, row: "real"}, "")
    return arms


ARMS = _arms()

CHILD = r"""
import sys, runpy, atexit, collections, importlib
ROWS = {rows!r}
STATE = {state!r}
FORCED = {forced!r}
_c = collections.Counter()
def _wrap(module, name, row):
    mod = importlib.import_module(module)
    real = getattr(mod, name)
    def seam():
        _c[f"{{row}}:{{name}}"] += 1
        how = STATE.get(row, "real")
        return False if how == "down" else (True if how == "up" else real())
    setattr(mod, name, seam)
for row, specs in ROWS.items():
    for spec in specs:
        target = spec.split("=", 1)[0]
        module, name = target.split(":", 1)
        _wrap(module, name, row)
def _dump():
    print("REACH=" + repr(dict(_c)))
atexit.register(_dump)
sys.argv = [r"{runner}", "--emit-series"]
runpy.run_path(r"{runner}", run_name="__main__")
"""


PINS = {"value": "suite"}


def suite_pins() -> dict:
    """The game switches the suite holds (`tests/conftest.py`'s module-level
    `os.environ["INK_IRON_…"] = "…"` lines; the save folder is not a switch)."""
    text = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    found = dict(re.findall(r'^os\.environ\["(INK_IRON_[A-Z_]+)"\] = "([^"]*)"', text, re.M))
    found.pop("INK_IRON_SAVE_DIR", None)
    return found


def _pin(env: dict) -> dict:
    for k in suite_pins():
        env.pop(k, None)
    if PINS["value"] == "suite":
        env.update(suite_pins())
    return env


def run_arm(state: dict, forced: str = "") -> dict:
    env = _pin(dict(os.environ))
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONPATH"] = str(ROOT)
    env["SOVEREIGN_SEED"] = "historical"
    env["LLM_MODE"] = "mock"
    for k in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "PYTHONIOENCODING",
              "PYTHONDONTWRITEBYTECODE", "INK_IRON_SEAMS"):
        env.pop(k, None)
    rows = {r: list(FUN4_SEAMS_BY_ROW[r]) for r in ROWS}
    code = CHILD.format(rows=rows, state=dict(state), forced=str(forced or ""), runner=str(RUNNER))
    proc = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(ROOT),
                          capture_output=True, timeout=3600)
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise SystemExit(f"arm failed:\n{stdout[-2000:]}\n{stderr[-3000:]}")
    lines = stdout.splitlines()
    payload = json.loads([ln for ln in lines if ln.startswith("PAYLOAD=")][-1][len("PAYLOAD="):])
    counts = [ln for ln in lines if ln.startswith("REACH=")]
    payload["reach"] = ast.literal_eval(counts[-1].split("=", 1)[1]) if counts else None
    return payload


def head_series(tree: Path) -> list:
    """HEAD's own ambient series under the same pins as the arms, read in a
    clean export of HEAD (no seam, no wrapper: the tree as it was committed)."""
    env = _pin(dict(os.environ))
    env.update({"PYTHONHASHSEED": "0", "PYTHONPATH": str(tree), "SOVEREIGN_SEED": "historical",
                "LLM_MODE": "mock"})
    for k in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "PYTHONIOENCODING", "PYTHONDONTWRITEBYTECODE",
              "INK_IRON_SEAMS"):
        env.pop(k, None)
    runner = tree / "tests" / "test_ai_intent_threat_migration.py"
    proc = subprocess.run([sys.executable, str(runner), "--emit-series"], env=env, cwd=str(tree),
                          capture_output=True, timeout=3600)
    stdout = proc.stdout.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise SystemExit("HEAD's series failed:\n" + stdout[-2000:] + proc.stderr.decode("utf-8", "replace")[-3000:])
    line = [ln for ln in stdout.splitlines() if ln.startswith("PAYLOAD=")][-1]
    return json.loads(line[len("PAYLOAD="):])["series"]


def first_divergence(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def prior_series(git_root: str = str(ROOT)) -> list:
    """HEAD's `BASELINE_SERIES`, read from `git_root` (the repository a frozen
    copy was taken from)."""
    rel = RUNNER.relative_to(ROOT).as_posix()
    text = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=git_root,
                          capture_output=True, check=True).stdout.decode("utf-8")
    m = re.search(r"^BASELINE_SERIES = (\[[^\]]*\])", text, re.M)
    return json.loads(m.group(1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="0,ALL")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--out", default=str(ROOT / "tools" / "_fun4_series_arms_final.json"))
    ap.add_argument("--git", default=str(ROOT), help="the repository whose HEAD holds the prior")
    ap.add_argument("--pins", choices=("suite", "none"), default="suite",
                    help="suite (the switches the suite holds — the pin's own reading, the default) "
                         "or none (the game as it ships; read against --head)")
    ap.add_argument("--head", default="",
                    help="a clean export of HEAD: its own series under the same pins, kept beside")
    args = ap.parse_args()
    PINS["value"] = args.pins
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[fun4] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    prior = prior_series(args.git)
    names = [x.strip() for x in args.arms.split(",") if x.strip()]
    unknown = [a for a in names if a not in ARMS]
    if unknown:
        raise SystemExit(f"unknown arms {unknown}; known: {sorted(ARMS)}")
    out = {"prior": prior, "pins": args.pins, "pinned": suite_pins() if args.pins == "suite" else {},
           "rows": ROWS, "arms": {}}
    if args.head:
        out["head_series"] = head_series(Path(args.head))
        print(f"HEAD's own series (pins {args.pins}):", out["head_series"], flush=True)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = dict(zip(names, pool.map(lambda a: run_arm(*ARMS[a]), names)))
    for arm in names:
        payload = results[arm]
        series = payload["series"]
        out["arms"][arm] = {"state": ARMS[arm][0], "forced": ARMS[arm][1], "series": series,
                            "first_divergence_vs_prior": first_divergence(series, prior),
                            "provinces": payload.get("provinces"),
                            "reach": payload.get("reach")}
        print(f"arm {arm:>26}: divergence vs prior {out['arms'][arm]['first_divergence_vs_prior']}",
              flush=True)
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
