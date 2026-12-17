"""Row FUN, Session FUN-5 — "the sea made plain" — measure M1: the strait rule
in forty-turn campaigns.

THE RULE, written December 12, 2026 BEFORE the data (the approved plan's M1):
"zero strait crossings while an enemy commanded its sea, and zero straits
closed by a fleet that does not sail it". So, in every campaign:

  CROSSINGS  every army that moves across one of the seven straits is recorded
             with the rule's verdict for its court AT THAT MOMENT, computed
             here from the board alone (the property test's statement —
             `tests/test_fun5_the_sea_made_plain.py`, TestTheRuleOverManyBoards:
             closed while the strongest enemy side that sails the strait's sea
             has more fighting strength there than the mover's side; a side is
             a court's own fleet if it sails that sea plus each co-belligerent
             ally or vassal that does, at 0.8; a fleet sails the seas of the
             yards its court holds and its stations; a tie is open). A crossing
             while closed is a BREACH — except a beaten army's retreat (the
             Corunna case), listed apart and judged in the record;
  CLOSURES   every verdict the gate gives a strait that says closed names a
             commander, and that commander sails the strait's sea — or it is a
             BREACH (FUN1-11: Britain shut the Bosphorus from the Channel).

The campaigns: the commanded script (score_run's CMD-H / CMD-A / CMD-M:
commanded_full40.json, forty turns, the mock parser) on its three seeds and on
seven more — ten campaigns. Bar: zero breaches of either kind. A campaign
where no army crosses a strait proves little: the record counts crossings and
closures per court and per strait, so a thin reading is seen as thin.

    .venv/Scripts/python.exe tools/_fun5_strait_audit.py [--jobs 3] [--seeds a,b,...]
THIS PARENT RUNS PLAIN (never `-X utf8`).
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
from fractions import Fraction

ROOT = pathlib.Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe.json"
SEEDS = ("historical", "austerlitz", "marengo",
         "fun5-straits-01", "fun5-straits-02", "fun5-straits-03", "fun5-straits-04",
         "fun5-straits-05", "fun5-straits-06", "fun5-straits-07")
OUT = ROOT / "tools" / "_fun5_strait_audit_2026_12_12.json"
POOLING = ("ALLIANCE", "DEFENSIVE_ALLIANCE")


# ── the child: the driver, with the recorders on ─────────────────────────────

def _registry():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    name_of = {k: v["name"] for k, v in data["regions"].items()}
    prov_seas = {name_of[k]: set(v) for k, v in data["province_seas"].items()}
    straits = {frozenset((name_of[s["between"][0]], name_of[s["between"][1]])): (s["name"], s["sea"])
               for s in data["straits"]}
    return prov_seas, straits


def _rule(world, mover: str, sea: str, prov_seas: dict) -> dict:
    """The strait rule for `mover` on `sea`, from the board alone."""
    from backend.game_logic import naval
    fleets = {n: r for n, r in (world.fleets or {}).items()
              if n != naval.META_KEY and isinstance(r, dict) and "ships" in r}
    courts = sorted(fleets)
    vassals = getattr(world, "vassals", {}) or {}

    def state(a, b):
        return world.diplomatic_states.get(world._make_diplo_key(a, b), "PEACE")

    def linked(a, b):
        if state(a, b) in POOLING:
            return True
        return ((vassals.get(a, {}) or {}).get("lord") == b
                or (vassals.get(b, {}) or {}).get("lord") == a)

    eff = {}
    for n in courts:
        ships = int(fleets[n].get("ships", 0) or 0)
        eff[n] = (Fraction(ships * int(fleets[n].get("readiness", 0) or 0), 100)
                  if ships > 0 else Fraction(0))
    sailed = {n: set(fleets[n].get("stations") or []) for n in courts}
    for y in naval.all_dockyard_provinces(world):
        region = world.regions.get(y)
        holder = getattr(region, "controller", None)
        if holder in sailed:
            sailed[holder] |= prov_seas.get(y, set())
    war = {(p, q) for p in courts for q in courts if p != q and state(p, q) == "WAR"}

    def side(n, against):
        total = eff[n] if (n in eff and sea in sailed.get(n, set())) else Fraction(0)
        for p in courts:
            if (p not in (n, against) and eff[p] > 0 and (p, against) in war
                    and sea in sailed[p] and linked(n, p)):
                total += Fraction(4, 5) * eff[p]
        return total

    enemies = [e for e in courts if (e, mover) in war and eff[e] > 0 and sea in sailed[e]]
    sides = {e: side(e, mover) for e in enemies}
    sides = {e: v for e, v in sides.items() if v > 0}
    if not sides:
        return {"closed": False, "commander": None, "theirs": 0.0, "ours": float(side(mover, ""))}
    top = max(sides.values())
    commander = min(e for e, v in sides.items() if v == top)
    ours = side(mover, commander)
    return {"closed": top > ours, "commander": commander, "theirs": float(top), "ours": float(ours)}


def _child(events_path: pathlib.Path, driver_argv: list) -> int:
    sys.path.insert(0, str(ROOT))
    sys.argv = [str(ROOT / "tools" / "playtest_driver.py")] + driver_argv
    import backend.main as M                       # every module the driver will touch
    from backend.game_logic import naval, seas
    from backend.models.marshal import Marshal
    from backend.models.world_state import WorldState
    prov_seas, straits = _registry()
    events: list = []
    closures_seen: set = set()

    def world_of(marshal):
        f = sys._getframe(2)
        while f is not None:
            for v in list(f.f_locals.values()):
                if isinstance(v, WorldState):
                    ms = getattr(v, "marshals", None)
                    if isinstance(ms, dict) and any(m is marshal for m in ms.values()):
                        return v
            f = f.f_back
        return None

    def stack_names() -> list:
        out = []
        f = sys._getframe(2)
        while f is not None and len(out) < 14:
            out.append(f.f_code.co_name)
            f = f.f_back
        return out

    original_cc = naval.crossing_check
    original_set = Marshal.__setattr__

    def recording_set(self, name, value):
        if name == "location":
            old = getattr(self, "location", None)
            pair = frozenset((old, value)) if (old and value and old != value) else None
            if pair is not None and pair in straits:
                strait, sea = straits[pair]
                world = world_of(self)
                row = {"turn": None, "marshal": getattr(self, "name", "?"),
                       "nation": getattr(self, "nation", "?"), "from": old, "to": value,
                       "strait": strait, "sea": sea, "stack": stack_names(), "real": False}
                if world is not None:
                    row["turn"] = int(getattr(world, "current_turn", 0) or 0)
                    row["real"] = world is getattr(M, "world", None)
                    row["rule"] = _rule(world, row["nation"], sea, prov_seas)
                    row["gate"] = {k: original_cc(world, row["nation"], old, value).get(k)
                                   for k in ("allowed", "kind", "commander", "sea")}
                    row["seams_up"] = [bool(seas.the_straits_are_crossed_like_rivers()),
                                       bool(seas.a_fleet_counts_only_in_its_own_seas())]
                row["retreat"] = any("retreat" in n.lower() or "rout" in n.lower() for n in row["stack"])
                events.append({"kind": "crossing", **row})
        original_set(self, name, value)

    def recording_cc(world, mover_nation, from_region, to_region, mover_strength=None, **kw):
        # S16 (FUN5-81): the gate's keyword `words` rides through
        verdict = original_cc(world, mover_nation, from_region, to_region, mover_strength, **kw)
        try:
            if verdict.get("kind") == "strait" and not verdict.get("allowed", True):
                turn = int(getattr(world, "current_turn", 0) or 0)
                key = (turn, mover_nation, frozenset((from_region, to_region)))
                if key not in closures_seen:
                    closures_seen.add(key)
                    sea = verdict.get("sea")
                    commander = verdict.get("commander")
                    sails = bool(commander) and sea in seas.fleet_seas(world, commander)
                    rule = _rule(world, mover_nation, sea, prov_seas) if sea else {}
                    events.append({"kind": "closure", "turn": turn, "mover": mover_nation,
                                   "pair": sorted([from_region, to_region]),
                                   "strait": verdict.get("strait"), "sea": sea,
                                   "commander": commander, "commander_sails": sails,
                                   "rule": rule, "real": world is getattr(M, "world", None)})
        except Exception as exc:                       # the recorder never breaks a campaign
            events.append({"kind": "recorder_error", "error": repr(exc)})
        return verdict

    Marshal.__setattr__ = recording_set
    for mod in list(sys.modules.values()):
        if mod is not None and getattr(mod, "crossing_check", None) is original_cc:
            setattr(mod, "crossing_check", recording_cc)

    from tools import playtest_driver as D
    code = 0
    try:
        D.main()
    except SystemExit as exc:
        code = int(exc.code or 0) if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        events_path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return code


# ── the parent: ten campaigns, one record ─────────────────────────────────────

def _judge(events: list) -> dict:
    crossings = [e for e in events if e.get("kind") == "crossing" and e.get("real")]
    closures = [e for e in events if e.get("kind") == "closure" and e.get("real")]
    breaches, retreats = [], []
    for e in crossings:
        if (e.get("rule") or {}).get("closed"):
            (retreats if e.get("retreat") else breaches).append(e)
    gate_disagrees = [e for e in crossings
                      if e.get("gate") and (e["gate"].get("allowed") is not (not e["rule"]["closed"]))]
    by_court: dict = {}
    for e in crossings:
        k = f"{e['nation']} · {e['strait']}"
        by_court[k] = by_court.get(k, 0) + 1
    closed_by: dict = {}
    for e in closures:
        k = f"{e['mover']} · {e['strait']} · by {e['commander']}"
        closed_by[k] = closed_by.get(k, 0) + 1
    return {
        "crossings": len(crossings),
        "crossings_by_court_and_strait": dict(sorted(by_court.items())),
        "breaches_crossed_while_closed": breaches,
        "retreats_across_a_closed_strait": retreats,
        "gate_disagrees_with_rule": gate_disagrees,
        "closures_seen": len(closures),
        "closures_by_mover_strait_commander": dict(sorted(closed_by.items())),
        "breaches_closed_by_a_fleet_not_sailing_it": [e for e in closures if not e.get("commander_sails")],
        "closures_the_rule_calls_open": [e for e in closures if not (e.get("rule") or {}).get("closed")],
        "copy_world_events": sum(1 for e in events if e.get("kind") in ("crossing", "closure")
                                 and not e.get("real")),
        "recorder_errors": [e for e in events if e.get("kind") == "recorder_error"],
    }


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        events_path = pathlib.Path(sys.argv[2])
        return _child(events_path, sys.argv[4:] if sys.argv[3] == "--" else sys.argv[3:])
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--seeds", default=",".join(SEEDS))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    if os.environ.get("INK_IRON_FIELD", "") == "0":
        raise SystemExit("[fun5] INK_IRON_FIELD=0 is set: the field would be down")
    sys.path.insert(0, str(ROOT))
    from tools import score_run as SR
    run_dir = ROOT / "tools" / "playtest_runs" / "fun5_strait_audit"
    run_dir.mkdir(parents=True, exist_ok=True)
    seeds = [s.strip() for s in args.seeds.split(",") if s.strip()]

    def one(seed: str) -> tuple:
        name = f"audit-{seed}"
        events = run_dir / f"{name}.events.jsonl"
        argv = (["--name", name, "--fresh", "--out", str(run_dir), "--llm", "mock"]
                + SR._cmd(seed, []))
        t0 = time.time()
        with (run_dir / f"{name}.log").open("w", encoding="utf-8") as fh:
            proc = subprocess.run([SR._python(), str(pathlib.Path(__file__).resolve()), "--child",
                                   str(events), "--"] + argv, cwd=str(ROOT), env=SR._env(run_dir),
                                  stdout=fh, stderr=subprocess.STDOUT, text=True)
        rows = []
        digest = run_dir / name / "digest.jsonl"
        if digest.is_file():
            rows = [json.loads(x) for x in digest.read_text(encoding="utf-8").splitlines() if x.strip()]
        ledgers = [r for r in rows if r.get("kind") == "ledger"]
        evs = ([json.loads(x) for x in events.read_text(encoding="utf-8").splitlines() if x.strip()]
               if events.is_file() else [])
        print(f"[fun5] audit {seed}: exit {proc.returncode}, {round(time.time() - t0)} s, "
              f"{len(evs)} events", flush=True)
        return seed, proc.returncode, (int(ledgers[-1]["provinces"]) if ledgers else None), _judge(evs)

    record = {"_note": ("Row FUN, Session FUN-5 - measure M1, the strait rule in forty-turn campaigns: the "
                        "commanded script on ten seeds, every army that moved across a strait judged by "
                        "the rule computed from the board at that moment, every closed verdict's commander "
                        "checked to sail the sea. Bar: zero breaches of either kind (a beaten army's retreat "
                        "listed apart). Written by tools/_fun5_strait_audit.py."),
              "seeds": seeds, "campaigns": {}}
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for seed, code, provinces, judged in pool.map(one, seeds):
            record["campaigns"][seed] = {"exit": code, "france_provinces_t40": provinces, **judged}
    camps = record["campaigns"].values()
    record["_totals"] = {
        "crossings": sum(c["crossings"] for c in camps),
        "closures_seen": sum(c["closures_seen"] for c in camps),
        "breaches_crossed_while_closed": sum(len(c["breaches_crossed_while_closed"]) for c in camps),
        "breaches_closed_by_a_fleet_not_sailing_it": sum(
            len(c["breaches_closed_by_a_fleet_not_sailing_it"]) for c in camps),
        "retreats_across_a_closed_strait": sum(len(c["retreats_across_a_closed_strait"]) for c in camps),
        "gate_disagrees_with_rule": sum(len(c["gate_disagrees_with_rule"]) for c in camps),
        "closures_the_rule_calls_open": sum(len(c["closures_the_rule_calls_open"]) for c in camps),
        "recorder_errors": sum(len(c["recorder_errors"]) for c in camps),
        "failed_campaigns": [s for s, c in record["campaigns"].items() if c["exit"] != 0],
    }
    t = record["_totals"]
    record["_bar_met"] = (t["breaches_crossed_while_closed"] == 0
                          and t["breaches_closed_by_a_fleet_not_sailing_it"] == 0
                          and not t["failed_campaigns"] and t["recorder_errors"] == 0)
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(record["_totals"]))
    print("bar met:", record["_bar_met"], "· wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
