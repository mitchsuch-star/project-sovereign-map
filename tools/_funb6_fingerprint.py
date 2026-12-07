"""Row FUN, Session FUN-B6 — the decisive blow, the general, and Ulm — the pin
that FUN-B5's battle is untouched with every FUN-B6 seam down.

The battlefield half of the approved plan's first step (December 6, 2026:
"Fingerprint 87faa043 and its forty-turn road, before any edit"; the campaign
half is `tools/_funb6_road.py`). FUN-B6 built a general's eye (R2), a decisive
blow, a broken line and a chase (R1) — measured, missed and taken out with their
switches on December 7 — and a smaller share to each further gun corps at one
edge (kept). With every FUN-B6 seam down the field must be
FUN-B5's — the same losses, the same blocks in the same hours, the same lines,
the same offers at a stop. This tool reads FUN-B5's module AS COMMITTED
(87faa043, `git show`) and fights on it:

  * FUN-B5's own crafted battles (`tools/_funb5_fingerprint.py`, 114 fights:
    a gun corps in every place, the card, the stops, the roads, the horse,
    routs and nightfall), and six more built for the paths FUN-B6 touches —
    leads of every skill left to their nature at the stops (each row carries
    the `skill` FUN-B6 reads; FUN-B5 never reads it), a centre broken with
    horse and the Guard held back, a plan weighted on the centre, and two gun
    corps firing in from one edge;
  * and, where they are on this disk (`tools/playtest_runs/`, not tracked),
    every battle of the KEPT sets — FUN-B1's 499, FUN-B2's 397, FUN-B3's 412
    and FUN-B5's 430 (its final tree, guns and all) — each with its own hand.

What it writes (`tests/data/funb5_field_fingerprint.json`) is what the
session's tests hold the module of today to (the crafted fights; the kept sets
are read by `--check` where they are on disk).

    .venv/Scripts/python.exe tools/_funb6_fingerprint.py            # write the record
    .venv/Scripts/python.exe tools/_funb6_fingerprint.py --check    # today's module against it

Run once, at FUN-B6 (the record is of a commit; it does not move). THIS PARENT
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
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import _funb5_fingerprint as B5  # noqa: E402  (FUN-B5's crafted battles, its law and its digest)

RECORD = ROOT / "tests" / "data" / "funb5_field_fingerprint.json"
FUNB5_COMMIT = "87faa043"
SEEDS = B5.SEEDS
KEPT_SETS = (("funb1_measure", 499), ("funb2_measure", 397), ("funb3_measure", 412), ("funb5_final", 430))


def _row(*args, skill=None, **more):
    row = B5._row(*args, **more)
    if skill is not None:
        row["skill"] = int(skill)
    return row


def more_cases() -> list:
    """FUN-B6's own: (name, attacker rows, defender rows, strength, price, terrain, hand, law?, edge_guns)."""
    au = {"nation": "Austria", "morale": 70}
    ru = {"nation": "Russia", "morale": 80}
    ney = _row("Ney", 24000, lead=True, nature="aggressive", skill=5)
    soult = _row("Soult", 26000, lead=True, nature="literal", skill=9)
    davout = _row("Davout", 15600, nature="cautious", skill=8)
    lannes = _row("Lannes", 12800, nature="aggressive", skill=7)
    murat = _row("Murat", 9200, arm="cavalry", nature="aggressive", skill=4)
    guard = _row("Napoleon", 8000, sovereign=True, nature="aggressive", skill=10)
    marmont = _row("Marmont", 3000, arm="artillery", nature="cautious", skill=6)
    mack = _row("Mack", 46000, lead=True, nature="literal", skill=2, **au)
    john = _row("ArchdukeJohn", 18000, nature="cautious", skill=3, **au)
    smola = _row("Smola", 3000, arm="artillery", nature="cautious", skill=4, **au)
    kutuzov = _row("Kutuzov", 40000, lead=True, nature="cautious", skill=7, **ru)
    buxhowden = _row("Buxhowden", 30000, nature="literal", skill=3, **ru)
    kutaisov = _row("Kutaisov", 3000, arm="artillery", nature="aggressive", skill=5, **ru)
    both = {"attacker": {"points": 3}, "defender": {"points": 3}}
    centre = {"attacker": {"points": 3, "weight": "centre", "mode": "attack", "final": True},
              "defender": {"points": 2}}
    gun_a = {"name": "Marmont", "nation": "France", "men": 3000, "guns": 30, "edge": "own", "seen": 1}
    gun_b = {"name": "Senarmont", "nation": "France", "men": 3000, "guns": 30, "edge": "left", "seen": 1}
    gun_c = {"name": "Smola", "nation": "Austria", "men": 3000, "guns": 30, "edge": "own", "seen": 1}
    two_next_door = {"attacker": [gun_a, gun_b], "defender": [gun_c]}
    return [
        ("eyes: a poor lead and an able one, left to their nature at the stops",
         [ney, davout, lannes, murat, guard, marmont], [mack, john, smola],
         (90000.0, 70000.0), (1.0, 1.0), "plains", both, True, None),
        ("eyes: to nightfall", [soult, davout, murat], [kutuzov, buxhowden, kutaisov],
         (60000.0, 72000.0), (1.0, 1.0), "hills", both, False, None),
        ("the centre broken, horse and the Guard held back",
         [dict(lannes, lead=True), davout, murat, guard], [dict(mack, men=30000), john],
         (110000.0, 48000.0), (0.9, 1.1), "plains", None, True, None),
        ("a plan weighted on the centre", [soult, davout, lannes, murat, guard],
         [kutuzov, buxhowden, kutaisov], (95000.0, 80000.0), (1.0, 1.0), "plains", centre, True, None),
        ("two gun corps firing in from one edge", [ney, davout, lannes], [mack, john],
         (70000.0, 64000.0), (1.0, 1.0), "plains", both, True, two_next_door),
        ("two gun corps next door, to nightfall", [ney, davout], [mack, john],
         (52000.0, 64000.0), (1.0, 1.0), "forest", both, False, two_next_door),
    ]


def fight_all(bf) -> dict:
    out = B5.fight_all(bf)                      # FUN-B5's 114 crafted fights, as FUN-B5 fought them
    for name, attacker, defender, strength, price, terrain, hand, law, edge in more_cases():
        for seed in SEEDS:
            setup = {"hours": 8, "block_men": 8000, "region": "Swabia", "terrain": terrain,
                     "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
            if hand is not None:
                setup["hand"] = json.loads(json.dumps(hand))
            if edge is not None:
                setup["edge_guns"] = json.loads(json.dumps(edge))
            bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
            routs = ((B5._law(attacker[0]["morale"], attacker[0]["rout_at"], bodies[0]),
                      B5._law(defender[0]["morale"], defender[0]["rout_at"], bodies[1])) if law
                     else (None, None))
            fought = bf.fight(setup, bodies, strength, price, rng=random.Random(seed), routs=routs)
            rec = fought["record"]
            out[f"FUN-B6: {name} #{seed}"] = {"attacker": fought["attacker"], "defender": fought["defender"],
                                              "ended": rec["ended"], "gave_way": rec["gave_way"],
                                              "halted": fought["halted"], "sha1": B5._digest(fought)}
    return out


def kept_all(bf) -> dict:
    """Each kept set that is on this disk: every battle fought once with its
    own hand, on its own dice; the count, the two sums and one sha1 over all."""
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
                whole.update(B5._digest(fought).encode("ascii"))
        out[folder] = {"battles": count, "expected": expected, "attacker_losses": sums[0],
                       "defender_losses": sums[1], "sha1": whole.hexdigest()}
    return out


def funb5_module():
    """FUN-B5's `battle_field` as committed, loaded beside today's."""
    source = subprocess.run(["git", "show", f"{FUNB5_COMMIT}:backend/game_logic/battle_field.py"],
                            cwd=str(ROOT), capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType("battle_field_funb5")
    module.__file__ = f"<{FUNB5_COMMIT}:backend/game_logic/battle_field.py>"
    sys.modules[module.__name__] = module
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def today_seams_down():
    """Today's module with every FUN-B6 seam of the battlefield held down."""
    from backend.game_logic import battle_field as bf
    from tests._funb6_seams import FUNB6_SEAM_FUNCTIONS
    for _row_id, module, name in FUNB6_SEAM_FUNCTIONS:
        if module == bf.__name__:
            setattr(bf, name, lambda: False)
    return bf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        record = json.loads(RECORD.read_text(encoding="utf-8"))
        bf = today_seams_down()
        kept, now = record["fights"], fight_all(bf)
        wrong = [name for name in kept if kept[name] != now.get(name)]
        print(f"{len(kept) - len(wrong)} of {len(kept)} crafted fights are FUN-B5's"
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
                  f"{got['defender_losses']:,} - {'FUN-B5s, battle for battle' if same else 'NOT the same'}")
        return 1 if wrong else 0
    bf = funb5_module()
    fights = fight_all(bf)
    kept = kept_all(bf)
    RECORD.write_text(json.dumps({
        "_note": ("Row FUN, Session FUN-B6: FUN-B5's battlefield as committed (" + FUNB5_COMMIT + "), "
                  "fought on FUN-B5's crafted battles and six more for the paths FUN-B6 touches (leads of "
                  "every skill at the stops, a broken centre with horse and the Guard held back, a plan on "
                  "the centre, two gun corps at one edge), and on the four kept sets of campaign battles "
                  "(tools/_funb6_fingerprint.py). Each crafted row: the two losses, the hour the day ended, "
                  "who gave way, the hour it waits at, and a sha1 over the WHOLE result. Each kept set: its "
                  "count, the two sums of losses and one sha1 over every battle's. The session's tests hold "
                  "today's module, every FUN-B6 seam down, to every crafted row."),
        "commit": FUNB5_COMMIT, "seeds": list(SEEDS), "fights": fights, "kept": kept}, indent=1),
        encoding="utf-8")
    print(f"written: {RECORD} ({len(fights)} crafted fights; kept sets: "
          + ", ".join(f"{k} {v['battles']}" for k, v in kept.items()) + ")")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
