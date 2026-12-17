"""Row FUN, Session FUN-5 — measure M1, its STAGED ARM: the enemy at a strait.

Why: M1's ten forty-turn campaigns (`tools/_fun5_strait_audit.py`) saw 552
closed verdicts and no breach, but only three armies crossed a strait at
all — a thin reading of "the enemy follows the same rule" (golden rule 5).
This arm stages the board where the enemy most wants to cross: the Porte has
lost Constantinople (its capital and its one dockyard) and Rumelia to France,
and Abdurrahman's corps stands in Anatolia across the Bosphorus and the
Dardanelles. The Porte's own AI turn is run on twenty seeds in two arms:

  CLOSED  France's fleet (45 ships, 70% ready) sails the Black Sea from the
          taken yard and the Mediterranean from its own: both straits are
          closed to the Porte (its fleet sails no sea without its yard);
  OPEN    the same board with France's fleet sunk (0 ships): both are open.

THE BAR, written December 12, 2026 BEFORE any run:
  * CLOSED: across the twenty seeds no Ottoman army crosses either strait, by
    march or by attack — zero crossings; and every strait verdict the Porte's
    turn asks for while closed names France as the commander;
  * OPEN: the Porte crosses (a march or an attack across a strait) in at
    least ten of the twenty seeds — so the closed arm's zero is the rule
    holding, not an army that never meant to cross;
  * in both arms every crossing agrees with the rule computed from the board
    alone (`_fun5_strait_audit._rule`, the property test's statement).
Reported whatever it shows; a miss is said.

THE READINGS, December 12, 2026 (each said; the record is the last):
  1. MISSED by the letter — open 7 of 20. The recorder's fault, not the
     game's: it compared only where Abdurrahman began and ended the turn and
     read an `action` key the AI's results do not carry, so a corps that
     crossed the Bosphorus and marched on to Croatia was not counted. The
     turn's own messages showed all twenty crossing.
  2. open 0 of 20 — the second recorder (every order the executor is handed)
     read the order at the wrong level: the AI hands `{"command": {...}}`.
  3. MET — closed: 0 crossings; 294 strait verdicts asked, all refused, all
     by France (the Porte turned defensive and fortified in Anatolia on every
     seed); open: the Porte crossed on all 20 seeds (27 crossings, 60 attacks
     ordered); no crossing the rule calls closed.

    .venv/Scripts/python.exe tools/_fun5_strait_staged.py
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SCENARIO = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
OUT = ROOT / "tools" / "_fun5_strait_staged_2026_12_12.json"
SEEDS = 20
STRAITS = {frozenset(("Constantinople", "Anatolia")): ("the Bosphorus", "black_sea"),
           frozenset(("Rumelia", "Anatolia")): ("the Dardanelles", "mediterranean")}


def _stage(base, seed: int, open_arm: bool):
    from backend.game_logic import naval
    from backend.game_logic.diplomacy import set_diplomatic_state
    from backend.models.world_state import WorldState
    world = WorldState.from_dict(base.to_dict())
    rng = random.Random(seed)
    for name in ("Croatia", "Rumelia", "Constantinople"):
        world.regions[name].controller = "France"
    set_diplomatic_state(world, "France", "Ottoman", "WAR", reason="FUN-5 staged arm")
    abd = world.get_marshal("Abdurrahman")
    abd.location = "Anatolia"
    abd.strength = rng.randint(18, 40) * 1000
    world.regions["Constantinople"].garrison_strength = rng.randint(2, 15) * 1000
    world.regions["Rumelia"].garrison_strength = rng.randint(0, 8) * 1000
    if open_arm:
        naval.get_fleet(world, "France")["ships"] = 0
    world._build_marshal_index()
    random.seed(seed)
    return world, {"abd_strength": int(abd.strength),
                   "constantinople_garrison": int(world.regions["Constantinople"].garrison_strength),
                   "rumelia_garrison": int(world.regions["Rumelia"].garrison_strength)}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from tools._fun5_strait_audit import _registry, _rule
    with contextlib.redirect_stdout(io.StringIO()):
        from backend.ai.enemy_ai import EnemyAI
        from backend.commands.executor import CommandExecutor
        from backend.game_logic import naval
        from backend.models.world_state import WorldState
        base = WorldState.from_scenario(str(SCENARIO))
    prov_seas, _straits = _registry()

    asked: list = []
    original_cc = naval.crossing_check

    def recording_cc(world, mover_nation, from_region, to_region, mover_strength=None, **kw):
        # S16 (FUN5-81): the gate's keyword `words` rides through
        verdict = original_cc(world, mover_nation, from_region, to_region, mover_strength, **kw)
        if mover_nation == "Ottoman" and verdict.get("kind") == "strait":
            asked.append({"pair": sorted([from_region, to_region]),
                          "allowed": bool(verdict.get("allowed")),
                          "commander": verdict.get("commander")})
        return verdict

    for mod in list(sys.modules.values()):
        if mod is not None and getattr(mod, "crossing_check", None) is original_cc:
            setattr(mod, "crossing_check", recording_cc)

    # Every order the Porte's turn hands the executor (the AI and the player
    # share it, golden rule 5), with where the marshal stood when he gave it:
    # a march or an attack from one shore of a strait onto the other is a
    # crossing, whatever he does after it. (The first reading compared only
    # where he began and ended the turn, and read an `action` key the AI's
    # results do not carry: it saw 7 of 20 open seeds cross, where the
    # messages show all twenty crossing the Bosphorus.)
    orders: list = []
    original_execute = CommandExecutor.execute

    def recording_execute(self, parsed_command, game_state):
        world = (game_state or {}).get("world")
        # the AI hands its order one level down: {"command": {"marshal": …}}
        cmd = parsed_command.get("command") if isinstance(parsed_command.get("command"), dict) \
            else parsed_command
        who = str(cmd.get("marshal") or "")
        m = world.get_marshal(who) if (world is not None and who) else None
        stood = getattr(m, "location", None)
        result = original_execute(self, parsed_command, game_state)
        if m is not None and getattr(m, "nation", "") == "Ottoman":
            orders.append({"action": cmd.get("action"), "marshal": who,
                           "target": cmd.get("target"), "stood": stood,
                           "after": getattr(m, "location", None),
                           "success": bool((result or {}).get("success")),
                           "message": str((result or {}).get("message") or "")[:160]})
        return result

    CommandExecutor.execute = recording_execute

    record = {"_note": __doc__.split("THE BAR")[0].strip(), "arms": {}}
    for arm in ("closed", "open"):
        rows = []
        for seed in range(1, SEEDS + 1):
            world, staged = _stage(base, seed, arm == "open")
            rules = {name: _rule(world, "Ottoman", sea, prov_seas) for name, sea in STRAITS.values()}
            asked.clear()
            orders.clear()
            ai = EnemyAI(CommandExecutor())
            with contextlib.redirect_stdout(io.StringIO()):
                ai.process_nation_turn("Ottoman", world, {"world": world})
            after = world.get_marshal("Abdurrahman")
            after_loc = after.location if after is not None else None
            crossings = []
            for o in orders:
                if not o["success"]:
                    continue
                for dest, how in ((o["after"], "march"), (o["target"], o["action"])):
                    pair = frozenset((o["stood"], dest)) if (o["stood"] and dest) else None
                    if pair in STRAITS and o["stood"] != dest:
                        crossings.append({"how": how, "from": o["stood"], "to": dest,
                                          "strait": STRAITS[pair][0], "message": o["message"]})
                        break
            acts = [dict(o) for o in orders]
            for c in crossings:
                c["rule_closed"] = bool(rules[c["strait"]]["closed"])
            rows.append({"seed": seed, "staged": staged,
                         "rule": {k: {"closed": v["closed"], "commander": v["commander"]}
                                  for k, v in rules.items()},
                         "crossings": crossings, "gate_asked": list(asked),
                         "ended_in": after_loc, "orders": acts})
        record["arms"][arm] = rows

    closed, opened = record["arms"]["closed"], record["arms"]["open"]
    closed_crossings = sum(len(r["crossings"]) for r in closed)
    closed_asked = [a for r in closed for a in r["gate_asked"]]
    closed_wrong_commander = [a for a in closed_asked if not a["allowed"] and a["commander"] != "France"]
    open_seeds_crossed = sum(1 for r in opened if r["crossings"])
    disagree = [(arm, r["seed"], c) for arm in ("closed", "open") for r in record["arms"][arm]
                for c in r["crossings"] if c["rule_closed"]]
    rule_closed_in_closed_arm = all(v["closed"] for r in closed for v in r["rule"].values())
    rule_open_in_open_arm = all(not v["closed"] for r in opened for v in r["rule"].values())
    record["_totals"] = {
        "closed_arm_crossings": closed_crossings,
        "closed_arm_strait_verdicts_asked": len(closed_asked),
        "closed_arm_refusals": sum(1 for a in closed_asked if not a["allowed"]),
        "closed_arm_refusals_not_by_france": len(closed_wrong_commander),
        "open_arm_seeds_with_a_crossing": open_seeds_crossed,
        "open_arm_crossings": sum(len(r["crossings"]) for r in opened),
        "crossings_the_rule_calls_closed": len(disagree),
        "the_staged_rule_reads_closed_then_open": bool(rule_closed_in_closed_arm and rule_open_in_open_arm),
    }
    t = record["_totals"]
    record["_bar_met"] = bool(t["closed_arm_crossings"] == 0 and t["closed_arm_refusals_not_by_france"] == 0
                              and t["open_arm_seeds_with_a_crossing"] >= SEEDS // 2
                              and t["crossings_the_rule_calls_closed"] == 0
                              and t["the_staged_rule_reads_closed_then_open"])
    OUT.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(record["_totals"], indent=1))
    print("bar met:", record["_bar_met"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
