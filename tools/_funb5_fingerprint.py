"""Row FUN, Session FUN-B5 — "the guns" — the pin that FUN-B4's battle is untouched.

The battlefield half of the plan's first step ("Prove the road first: with the
switches off, the kept battle sets read FUN-B4's figures exactly"; the campaign
half is `tools/_funb5_road.py`). FUN-B5 gives the guns a place of their own on
the field (`backend/game_logic/battle_field.py`, law 14). With every FUN-B5
seam down the field must be FUN-B4's — the same losses, the same blocks in the
same hours, the same lines, the same offers at a stop. This tool reads FUN-B4's
module AS COMMITTED (168b8278, `git show`) and fights on it:

  * a fixed set of CRAFTED battles that put a gun corps in every place the old
    field knew — in the line, held back, on a road, moved by the word "guns",
    offered at a stop, alone, late — with the card, the stops, the roads and
    the horse at work, days that end in a rout and days that go to nightfall
    (114 fights);
  * and, where they are on this disk (`tools/playtest_runs/`, not tracked),
    every battle of the three KEPT sets of campaign battles — FUN-B1's 499,
    FUN-B2's 397 and FUN-B3's 412 — each with the hand it was fought with.

What it writes (`tests/data/funb4_field_fingerprint.json`) is what
`tests/test_funb5_the_guns.py` holds the module of today to (the crafted
fights; the kept sets are read by `--check` where they are on disk).

    .venv/Scripts/python.exe tools/_funb5_fingerprint.py            # write the record
    .venv/Scripts/python.exe tools/_funb5_fingerprint.py --check    # today's module against it

Run once, at FUN-B5 (the record is of a commit; it does not move). THIS PARENT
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
RECORD = ROOT / "tests" / "data" / "funb4_field_fingerprint.json"
FUNB4_COMMIT = "168b8278"
SEEDS = (1, 2, 3, 5, 8, 13)
KEPT_SETS = (("funb1_measure", 499), ("funb2_measure", 397), ("funb3_measure", 412))


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, sovereign=False,
         late=False, rout_at=25, nation="France", **more):
    row = {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature,
           "nature_shown": "", "morale": morale, "rout_at": rout_at, "lead": lead,
           "sovereign": sovereign, "late": late}
    row.update(more)
    return row


def cases() -> list:
    """(name, attacker rows, defender rows, strength, price, terrain, the hand or None, the law?)"""
    au = {"nation": "Austria", "morale": 70}
    ru = {"nation": "Russia", "morale": 80}
    ney = _row("Ney", 24000, lead=True, nature="aggressive")
    davout = _row("Davout", 15600, nature="cautious")
    lannes = _row("Lannes", 10800, nature="aggressive")
    murat = _row("Murat", 13200, arm="cavalry", nature="aggressive")
    guard = _row("Napoleon", 6000, sovereign=True, nature="aggressive")
    marmont = _row("Marmont", 6000, arm="artillery", nature="cautious")
    mack = _row("Mack", 40000, lead=True, nature="literal", **au)
    smola = _row("Smola", 5000, arm="artillery", nature="cautious", **au)
    ulm_a = [ney, davout, lannes, murat, guard, marmont]
    ulm_d = [_row("Mack", 52000, lead=True, nature="literal", **au), smola]
    held_a = [ney, davout, lannes, _row("Soult", 14000, nature="literal"),
              _row("Senarmont", 4000, arm="artillery", nature="cautious"),
              _row("Bessieres", 9000, arm="cavalry", nature="aggressive")]
    held_d = [_row("Kutuzov", 34000, lead=True, nature="cautious", **ru),
              _row("Bagration", 12000, nature="aggressive", **ru),
              _row("Kutaisov", 5000, arm="artillery", nature="aggressive", **ru),
              _row("Buxhowden", 15000, nature="literal", **ru)]
    road_a = [ney, dict(davout, road="right", hour=3, whole=26000),
              dict(_row("Marmont", 3000, arm="artillery", nature="cautious"), road="left", hour=4),
              dict(murat, road="behind", hour=5, closes=1)]
    road_d = [mack, dict(_row("Smola", 3000, arm="artillery", nature="cautious", **au), road="own", hour=3)]
    square_a = [_row("Murat", 13200, lead=True, arm="cavalry", nature="aggressive"),
                _row("Ney", 24000, nature="aggressive"),
                _row("Marmont", 4000, arm="artillery", nature="cautious")]
    square_d = [dict(_row("Mack", 30000, lead=True, nature="literal", **au), square=1),
                dict(_row("Smola", 4000, arm="artillery", nature="cautious", **au), square=1)]
    late_a = [ney, davout, dict(_row("Marmont", 5000, arm="artillery", nature="cautious"), late=True)]
    words = {"attacker": {"points": 3, "weight": "left", "mode": "attack", "final": True,
                          "words": [[1, "guns", "left"], [1, "stand", ""],
                                    [2, "guard", "centre"], [2, "stand", ""]]},
             "defender": {"points": 2}}
    asks = {"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}}
    second = {"attacker": {"points": 3, "ask": True,
                           "words": [[1, "horse", "right"], [1, "stand", ""]]},
              "defender": {"points": 2}}
    card = {"attacker": {"points": 3, "ask": True, "card": True,
                         "seats": {"Davout": "left", "Lannes": "right"}},
            "defender": {"points": 2}}
    defends = {"attacker": {"points": 2},
               "defender": {"points": 2, "ask": True, "words": [[1, "guns", "centre"], [1, "stand", ""]]}}
    left = {"attacker": {"points": 3, "ask": True, "leave": 2, "final": True}, "defender": {"points": 2}}
    broken = {"attacker": {"points": 2, "final": True, "words": [[1, "guns", "right"], [1, "break_off", ""]]},
              "defender": {"points": 2}}
    both = {"attacker": {"points": 2}, "defender": {"points": 2}}
    words_to_the_end = {"attacker": dict(words["attacker"]), "defender": {"points": 2}}
    return [
        # (… , the hand or None, is the morale law asked?)
        ("guns in the line", [ney, davout, marmont], [mack, smola], (62000.0, 58000.0), (1.0, 1.0),
         "plains", None, True),
        ("guns held back", held_a, held_d, (80000.0, 66000.0), (0.9, 1.1), "hills", None, True),
        ("guns on the road", road_a, road_d, (60000.0, 50000.0), (1.0, 1.0), "forest", both, True),
        ("mass the guns, by word", ulm_a, ulm_d, (75000.0, 64000.0), (1.0, 1.0), "plains", words, True),
        ("the day waits, with guns", ulm_a, ulm_d, (75000.0, 64000.0), (1.0, 1.0), "plains", asks, True),
        ("the day waits, no guns", ulm_a[:5], ulm_d[:1], (70000.0, 64000.0), (1.0, 1.0), "plains", asks,
         True),
        ("the second stop", ulm_a, ulm_d, (75000.0, 64000.0), (1.05, 0.95), "hills", second, True),
        ("the card waits", ulm_a, ulm_d, (75000.0, 64000.0), (1.0, 1.0), "plains", card, True),
        ("the defender asks", held_a, held_d, (80000.0, 66000.0), (1.0, 1.0), "urban", defends, True),
        ("a gun corps alone", [_row("Massena", 36000, lead=True, nature="cautious"),
                               _row("Molitor", 12000, nature="literal")],
         [_row("Smola", 6000, lead=True, arm="artillery", nature="cautious", **au)],
         (48000.0, 9000.0), (0.8, 1.2), "river_crossing", None, True),
        ("squares, horse and guns", square_a, square_d, (44000.0, 40000.0), (1.0, 1.0), "plains", both,
         True),
        ("left to the lead at a stop", ulm_a, ulm_d, (75000.0, 64000.0), (1.0, 1.0), "mountains", left,
         True),
        ("broken off", ulm_a, ulm_d, (60000.0, 70000.0), (1.1, 0.9), "plains", broken, True),
        ("guns late in the day", late_a, [mack, smola], (50000.0, 52000.0), (1.0, 1.0), "forest", None,
         True),
        # days no army leaves (no law asked): every hour of the eight, the night, the words to the end
        ("guns in the line, to nightfall", [ney, davout, marmont], [mack, smola], (62000.0, 58000.0),
         (1.0, 1.0), "plains", None, False),
        ("guns held back, to nightfall", held_a, held_d, (70000.0, 66000.0), (1.0, 1.0), "hills", both,
         False),
        ("mass the guns, to nightfall", ulm_a, ulm_d, (66000.0, 64000.0), (1.0, 1.0), "forest",
         words_to_the_end, False),
        ("guns on the road, to nightfall", road_a, road_d, (56000.0, 52000.0), (1.0, 1.0), "plains", both,
         False),
        # ... and an attack that is beaten
        ("the attacker outmatched", [ney, davout, marmont], held_d, (40000.0, 80000.0), (1.2, 0.8),
         "mountains", both, True),
    ]


def _law(morale: float, rout_at: int, body: int):
    """A plain morale law of the resolver's shape (as `tools/_funb2_fingerprint.py`)."""
    def rout(own, his, lift=0):
        own, his = float(own), float(his)
        if his > own * 1.5:
            return False
        loss = 400.0 * own / max(int(body), 1) + (10.0 if own > his * 1.5 else 0.0)
        return morale + lift - loss <= rout_at
    return rout


def _digest(fought: dict) -> str:
    return hashlib.sha1(json.dumps(fought, sort_keys=True).encode("utf-8")).hexdigest()


def fight_all(bf) -> dict:
    out = {}
    for name, attacker, defender, strength, price, terrain, hand, law in cases():
        for seed in SEEDS:
            setup = {"hours": 8, "block_men": 8000, "region": "Swabia", "terrain": terrain,
                     "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
            if hand is not None:
                setup["hand"] = json.loads(json.dumps(hand))
            bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
            routs = ((_law(attacker[0]["morale"], attacker[0]["rout_at"], bodies[0]),
                      _law(defender[0]["morale"], defender[0]["rout_at"], bodies[1])) if law
                     else (None, None))
            fought = bf.fight(setup, bodies, strength, price, rng=random.Random(seed), routs=routs)
            rec = fought["record"]
            out[f"{name} #{seed}"] = {"attacker": fought["attacker"], "defender": fought["defender"],
                                      "ended": rec["ended"], "gave_way": rec["gave_way"],
                                      "halted": fought["halted"], "sha1": _digest(fought)}
    return out


def kept_all(bf) -> dict:
    """Each kept set that is on this disk: every battle fought once with its
    own hand, on its own dice; the count, the two sums and one sha1 over all."""
    sys.path.insert(0, str(ROOT / "tools"))
    import _funb1_measure as B1
    from backend.game_logic import combat as cb
    out = {}
    for folder, expected in KEPT_SETS:
        runs = ROOT / "tools" / "playtest_runs" / folder
        files = sorted(runs.glob("*.json")) if runs.exists() else []
        if not files:
            continue
        sums, count, whole = [0, 0], 0, hashlib.sha1()
        for path in files:
            for i, row in enumerate(json.loads(path.read_text(encoding="utf-8")).get("battles") or []):
                row["_id"] = f"{path.stem}#{i}"
                setup = json.loads(json.dumps(row["setup"]))
                fought = bf.fight(setup, row["bodies"], row["strength"], row["price"],
                                  rng=random.Random(f"{row['_id']}|road"), routs=B1._routs(row, cb))
                sums[0] += int(fought["attacker"])
                sums[1] += int(fought["defender"])
                count += 1
                whole.update(_digest(fought).encode("ascii"))
        out[folder] = {"battles": count, "expected": expected, "attacker_losses": sums[0],
                       "defender_losses": sums[1], "sha1": whole.hexdigest()}
    return out


def funb4_module():
    """FUN-B4's `battle_field` as committed, loaded beside today's."""
    source = subprocess.run(["git", "show", f"{FUNB4_COMMIT}:backend/game_logic/battle_field.py"],
                            cwd=str(ROOT), capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType("battle_field_funb4")
    module.__file__ = f"<{FUNB4_COMMIT}:backend/game_logic/battle_field.py>"
    sys.modules[module.__name__] = module
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def today_seams_down():
    """Today's module with every FUN-B5 seam of the battlefield held down."""
    from backend.game_logic import battle_field as bf
    from tests._funb5_seams import FUNB5_SEAM_FUNCTIONS
    for _row_id, module, name in FUNB5_SEAM_FUNCTIONS:
        if module == bf.__name__:
            setattr(bf, name, lambda: False)
    return bf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    if args.check:
        record = json.loads(RECORD.read_text(encoding="utf-8"))
        bf = today_seams_down()
        kept, now = record["fights"], fight_all(bf)
        wrong = [name for name in kept if kept[name] != now.get(name)]
        print(f"{len(kept) - len(wrong)} of {len(kept)} crafted fights are FUN-B4's"
              + (f"; NOT: {wrong[:6]}" if wrong else ""))
        sets_now = kept_all(bf)
        for folder, row in (record.get("kept") or {}).items():
            got = sets_now.get(folder)
            if got is None:
                print(f"  {folder}: not on this disk (not read)")
                continue
            same = got == row
            wrong += [] if same else [folder]
            print(f"  {folder}: {got['battles']} battles, losses {got['attacker_losses']:,} / "
                  f"{got['defender_losses']:,} - {'FUN-B4s, battle for battle' if same else 'NOT the same'}")
        return 1 if wrong else 0
    bf = funb4_module()
    fights = fight_all(bf)
    kept = kept_all(bf)
    RECORD.write_text(json.dumps({
        "_note": ("Row FUN, Session FUN-B5: FUN-B4's battlefield as committed (" + FUNB4_COMMIT + "), "
                  "fought on a fixed set of crafted battles with a gun corps in every place the old "
                  "field knew, and on the three kept sets of campaign battles "
                  "(tools/_funb5_fingerprint.py). Each crafted row: the two losses, the hour the day "
                  "ended, who gave way, the hour it waits at, and a sha1 over the WHOLE result (the "
                  "split, the record with every hour's blocks, events, line and the stop's offers). "
                  "Each kept set: its count, the two sums of losses and one sha1 over every battle's. "
                  "tests/test_funb5_the_guns.py holds today's module, every FUN-B5 seam down, to "
                  "every crafted row."),
        "commit": FUNB4_COMMIT, "seeds": list(SEEDS), "fights": fights, "kept": kept}, indent=1),
        encoding="utf-8")
    print(f"written: {RECORD} ({len(fights)} crafted fights; kept sets: "
          + ", ".join(f"{k} {v['battles']}" for k, v in kept.items()) + ")")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
