"""Row FUN, Session FUN-B1 — "the field fights" — the BASELINE_SERIES
attribution (November 28, 2026): whether the session's row moves the ambient
forty-turn series (`tests/test_ai_intent_threat_migration.py --emit-series`, the
idle France on the historical seed). The field's seam is wrapped in the child
and its reads COUNTED (an arm whose seam never bites cannot pass for a
byte-identical one). The prior is HEAD's `BASELINE_SERIES` (never the working
tree's), the S14k rig's rule.

The field fights only where a campaign is PLAYED (`campaign_variance.
campaign_is_served`); the series' runner builds its own world, which nobody
serves — so BOTH arms must reproduce the prior byte for byte, and the count of
reads says the seam was asked at every battle and the answer did not matter.

Arms:
    0          the row of `tests/_funb1_seams.py` down — the tree before the session
    ALL        the tree as shipped (the field's seam as it stands: up)

    .venv/Scripts/python.exe tools/_funb1_series_arms.py [--arms 0,ALL] [--jobs 2]

Writes tools/_funb1_series_arms_final.json (a re-run writes its own via --out).
THIS PARENT must not carry INK_IRON_FIELD=0 (the suite's pin): arm ALL would be arm 0.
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
from tests._funb1_seams import FUNB1_SEAMS_BY_ROW  # noqa: E402

ROWS = list(FUNB1_SEAMS_BY_ROW)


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


def run_arm(state: dict, forced: str = "") -> dict:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONPATH"] = str(ROOT)
    env["SOVEREIGN_SEED"] = "historical"
    env["LLM_MODE"] = "mock"
    for k in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "PYTHONIOENCODING",
              "PYTHONDONTWRITEBYTECODE", "INK_IRON_SEAMS"):
        env.pop(k, None)
    rows = {r: list(FUNB1_SEAMS_BY_ROW[r]) for r in ROWS}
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
    ap.add_argument("--out", default=str(ROOT / "tools" / "_funb1_series_arms_final.json"))
    ap.add_argument("--git", default=str(ROOT), help="the repository whose HEAD holds the prior")
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[funb1] INK_IRON_FIELD=0 is set: the field would be down in every arm")
    prior = prior_series(args.git)
    names = [x.strip() for x in args.arms.split(",") if x.strip()]
    unknown = [a for a in names if a not in ARMS]
    if unknown:
        raise SystemExit(f"unknown arms {unknown}; known: {sorted(ARMS)}")
    out = {"prior": prior, "rows": ROWS, "arms": {}}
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
