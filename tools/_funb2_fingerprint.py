"""Row FUN, Session FUN-B2 — the pin that FUN-B1's battle is untouched.

FUN-B2 adds to the field (`backend/game_logic/battle_field.py`): each part of a
line fought by its commander's nature, the card, the stops and the words. With
its two seams down and no hand, the field must be FUN-B1's — the same losses,
the same blocks in the same hours, the same lines. This tool reads FUN-B1's
module AS COMMITTED (78c65219, `git show`) and fights a fixed set of battles on
it; what it writes (`tests/data/funb1_field_fingerprint.json`) is what
`tests/test_funb2_the_hand_on_the_field.py` holds the module of today to.

    .venv/Scripts/python.exe tools/_funb2_fingerprint.py            # write the record
    .venv/Scripts/python.exe tools/_funb2_fingerprint.py --check    # today's module against it

Run once, at FUN-B2 (the record is of a commit; it does not move). THIS PARENT
RUNS PLAIN (never `-X utf8`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import subprocess
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = ROOT / "tests" / "data" / "funb1_field_fingerprint.json"
FUNB1_COMMIT = "78c65219"
SEEDS = (1, 2, 3, 5, 8, 13)


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, sovereign=False,
         late=False, rout_at=25, nation="France"):
    return {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature,
            "nature_shown": "", "morale": morale, "rout_at": rout_at, "lead": lead,
            "sovereign": sovereign, "late": late}


def cases() -> list:
    """(name, attacker rows, defender rows, strength, price, terrain, a morale law or None)"""
    ulm_a = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
             _row("Lannes", 10800, nature="aggressive"), _row("Murat", 13200, arm="cavalry"),
             _row("Napoleon", 6000, sovereign=True)]
    ulm_d = [_row("Mack", 52000, lead=True, nature="literal", morale=70, nation="Austria")]
    two_d = [_row("Mack", 30000, lead=True, nature="literal", morale=70, nation="Austria"),
             _row("Jellacic", 22000, nature="cautious", morale=70, nation="Austria")]
    even_a = [_row("Massena", 36000, lead=True, nature="cautious"), _row("Marmont", 12000, nature="literal")]
    even_d = [_row("ArchdukeCharles", 40000, lead=True, nature="cautious", morale=85, nation="Austria"),
              _row("Bellegarde", 9000, arm="artillery", nature="literal", morale=85, nation="Austria")]
    late_a = [_row("Soult", 28000, lead=True, nature="literal"), _row("Bernadotte", 14000, nature="cautious", late=True),
              _row("Bessieres", 5000, arm="cavalry", nature="aggressive")]
    late_d = [_row("Kutuzov", 34000, lead=True, nature="cautious", morale=80, nation="Russia"),
              _row("Bagration", 12000, nature="aggressive", morale=88, nation="Russia"),
              _row("Buxhowden", 15000, nature="literal", morale=75, late=True, nation="Russia")]
    return [
        ("ulm, three to two", ulm_a, ulm_d, (114000.0, 62000.0), (0.75, 1.16), "hills", False),
        ("ulm, level, a law", ulm_a, ulm_d, (70000.0, 64000.0), (1.0, 1.0), "plains", True),
        ("two corps defend", ulm_a, two_d, (70000.0, 64000.0), (1.0, 1.0), "forest", True),
        ("adige, even", even_a, even_d, (48000.0, 52000.0), (1.05, 0.95), "river_crossing", True),
        ("late corps both sides", late_a, late_d, (50000.0, 61000.0), (1.1, 0.9), "urban", True),
        ("outnumbered attack", even_a, ulm_d, (40000.0, 80000.0), (1.2, 0.8), "mountains", True),
    ]


def _law(morale: float, rout_at: int, body: int):
    """A plain morale law of the resolver's shape: rout when the share of his
    men lost, against the losses dealt, costs more heart than the lead has
    (four points of heart for each hundredth of his men; ten more when he is
    losing three to two)."""
    def rout(own, his, lift=0):
        own, his = float(own), float(his)
        if his > own * 1.5:
            return False
        loss = 400.0 * own / max(int(body), 1) + (10.0 if own > his * 1.5 else 0.0)
        return morale + lift - loss <= rout_at
    return rout


def fight_all(bf) -> dict:
    out = {}
    for name, attacker, defender, strength, price, terrain, law in cases():
        for seed in SEEDS:
            setup = {"hours": 8, "block_men": 8000, "region": "Swabia", "terrain": terrain,
                     "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
            bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
            routs = ((_law(attacker[0]["morale"], attacker[0]["rout_at"], bodies[0]),
                      _law(defender[0]["morale"], defender[0]["rout_at"], bodies[1])) if law else (None, None))
            fought = bf.fight(setup, bodies, strength, price, rng=random.Random(seed), routs=routs)
            rec = fought["record"]
            told = {
                "attacker": fought["attacker"], "defender": fought["defender"], "split": fought["split"],
                "ended": rec["ended"], "gave_way": rec["gave_way"], "spent": rec["spent"], "why": rec["why"],
                "opening": {b: row["at"] for b, row in rec["blocks"].items()},
                "hours": [[h["hour"], h["blocks"], h["push"], h["events"], h["said"]] for h in rec["timeline"]],
            }
            digest = hashlib.sha1(json.dumps(told, sort_keys=True).encode("utf-8")).hexdigest()
            out[f"{name} #{seed}"] = {"attacker": fought["attacker"], "defender": fought["defender"],
                                      "ended": rec["ended"], "gave_way": rec["gave_way"], "sha1": digest}
    return out


def funb1_module():
    """FUN-B1's `battle_field` as committed, loaded beside today's."""
    source = subprocess.run(["git", "show", f"{FUNB1_COMMIT}:backend/game_logic/battle_field.py"],
                            cwd=str(ROOT), capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType("battle_field_funb1")
    module.__file__ = f"<{FUNB1_COMMIT}:backend/game_logic/battle_field.py>"
    sys.modules[module.__name__] = module
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def today_seams_down():
    from backend.game_logic import battle_field as bf
    bf.a_wing_fights_by_its_nature = lambda: False
    bf.the_hand_is_given = lambda: False
    return bf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    if args.check:
        kept = json.loads(RECORD.read_text(encoding="utf-8"))["fights"]
        now = fight_all(today_seams_down())
        wrong = [name for name in kept if kept[name] != now.get(name)]
        print(f"{len(kept) - len(wrong)} of {len(kept)} fights are FUN-B1's" + (f"; NOT: {wrong[:6]}" if wrong else ""))
        return 1 if wrong else 0
    fights = fight_all(funb1_module())
    RECORD.write_text(json.dumps({
        "_note": ("Row FUN, Session FUN-B2: FUN-B1's battlefield as committed (" + FUNB1_COMMIT + "), "
                  "fought on a fixed set of battles (tools/_funb2_fingerprint.py). Each row: the two "
                  "losses, the hour the day ended, who gave way, and a sha1 over the losses, the split, "
                  "every hour's blocks, ground, events and line, and the line that says why. "
                  "tests/test_funb2_the_hand_on_the_field.py holds today's module, its two FUN-B2 "
                  "seams down, to every row."),
        "commit": FUNB1_COMMIT, "seeds": list(SEEDS), "fights": fights}, indent=1), encoding="utf-8")
    print(f"written: {RECORD} ({len(fights)} fights)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
