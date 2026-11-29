"""Row FUN, Session FUN-B1 — "the field fights" — the field against the one
throw, on the battles real campaigns fight.

THE RULE, WRITTEN BEFORE THE DATA (`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.5,
adopted by the user's "Yes, start FUN-B1"; `SYSTEMS_REFERENCE.md` §243.4):

    Take the battles that played 1805 campaigns fight — the three commanded
    arms and hands-off campaigns on the same seeds — and for each one compare
    what the field gives with what the one throw gives ON THE SAME INPUTS (the
    men, the two strengths and the two prices the resolver worked out; the
    throw's two figures are then plain arithmetic). Group the battles by the
    odds, attacker's strength over defender's:
        under 0.67 · 0.67–0.9 · 0.9–1.1 · 1.1–1.5 · 1.5–2.5 · over 2.5.
    In every band holding thirty battles or more:
      (i)  the attacker WINS (the defender loses more than one and a half
           times what he does — the resolver's own line) within FIVE POINTS IN
           A HUNDRED of how often the throw gives him the day, and the same
           for the defender;
      (ii) each side's LOSSES, averaged over the band, stay within A TENTH of
           the throw's.
    A band with fewer than thirty battles is reported and not judged. If the
    rule is missed, it is reported as missed with its table — the field's
    figures are tuned toward it and what is left over is said plainly; nothing
    is rounded into a pass.

THE SECOND RULE, WRITTEN BEFORE ITS DATA (FUNB1-4, the same day — after the
first staged defence showed an army running on the field that the game then
found standing, and the kept battles put that at 31 in 100):

    In EVERY field battle of the harvest, on the real attack road: an army the
    field shows giving way is one the game sends from the field (a forced
    retreat, or the corps destroyed or taken), and an army the game sends from
    the field is one the field shows giving way. One exception, said on the
    field in its own line: a drawn battle that spends BOTH armies — the field
    shows the first to go and names the other as spent. Not one battle
    outside it; a single disagreement is the rule missed.

    (How "destroyed" is read — settled on the first harvest, where one battle
    in 414 read as a miss: Kutuzov held the field at Swabia and was KILLED at
    the head of his corps by the game's fate roll, his 5,905 men passing to
    Buxhowden. A lead killed with his men passed on is no army leaving the
    field; the measure reads the fate roll and does not count it. The rule's
    words are unchanged.)

How it is read. `--harvest` plays the campaigns with the field up and keeps
every field battle's INPUTS (what `battle_field.fight` was handed, and the
lead's morale, rout threshold and doctrine factor — everything the resolver's
morale law reads) and, beside them, what the field SHOWED (who gave way) and
what the game DID (who was sent from the field) — the second rule's two
columns. `--judge` fights each kept battle again `--fights` times
on fresh private dice with the module's figures as they stand, and sets the
table. `--sweep NAME=a,b …` does the same over a grid of the module's figures
and prints the best few (worst miss first). Nothing here moves a campaign: the
judging is arithmetic on kept inputs.

    .venv/Scripts/python.exe tools/_funb1_measure.py --harvest [--jobs 4]
    .venv/Scripts/python.exe tools/_funb1_measure.py --judge [--fights 5]
    .venv/Scripts/python.exe tools/_funb1_measure.py --sweep TEMPO=1.0,1.06 STORM=0.6,0.8

THIS PARENT RUNS PLAIN (never `-X utf8`).
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "tools" / "playtest_runs" / "funb1_measure"
RECORD = ROOT / "tools" / "_funb1_field_2026_11_28.json"
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
PLAYS = ("commanded", "ambient")
BANDS = (("under 0.67", 0.0, 0.67), ("0.67-0.9", 0.67, 0.9), ("0.9-1.1", 0.9, 1.1),
         ("1.1-1.5", 1.1, 1.5), ("1.5-2.5", 1.5, 2.5), ("over 2.5", 2.5, 1e9))
JUDGED_FROM = 30
WIN_POINTS = 5.0
LOSS_SHARE = 0.10
FIGURES = ("TEMPO", "TILT", "WAVER_FIRE", "FLANK_FIRE", "NERVE_PER_LOSS", "WAVER_MARGIN", "DAWN_NERVE",
           "FLANKED_NERVE", "NEIGHBOUR_NERVE", "BLOCK_SPENT", "ROUT_HOURS", "LOSER_REST",
           "VICTOR_REST", "ROUT_HORSE")


# ── the harvest: a child plays one campaign and keeps its battles' inputs ──

def _child(play: str, seed: str, turns: int, out: str) -> int:
    os.environ["INK_IRON_FIELD"] = "1"
    os.environ["INK_IRON_SAVE_DIR"] = tempfile.mkdtemp(prefix="funb1_measure_")
    sys.path.insert(0, str(ROOT))
    from backend.game_logic import battle_field as bf
    from backend.game_logic import battle_hand as bh
    from backend.game_logic import combat as cb
    from backend.game_logic.doctrines import scaled_defeat_penalty

    kept = []
    leads = {}
    by_setup = {}
    real_resolve = cb.CombatResolver.resolve_battle
    real_fight = bf.fight

    def resolve(self, attacker, defender, *a, **k):
        leads["now"] = (attacker, defender)
        return real_resolve(self, attacker, defender, *a, **k)

    def law(marshal) -> dict:
        return {"morale": float(getattr(marshal, "morale", 100)),
                "rout_at": int(marshal.get_rout_threshold(cb.FORCED_RETREAT_THRESHOLD)),
                "doctrine": scaled_defeat_penalty(marshal, 1000)[0] / 1000.0}

    def fight(setup_, bodies, strength, price, rng=None, routs=(None, None)):
        if bh.looking_ahead():
            # FUN-B2: a battle fought AHEAD on a copy of the world (the card, a
            # round) is no battle of the campaign — only the one applied is kept
            return real_fight(setup_, bodies, strength, price, rng=rng, routs=routs)
        attacker, defender = leads.get("now", (None, None))
        row = {"setup": {key: (value if key not in bf.SIDES else [dict(r) for r in value])
                         for key, value in setup_.items() if key != "fought"},
               "bodies": [int(bodies[0]), int(bodies[1])],
               "strength": [float(strength[0]), float(strength[1])],
               "price": [float(price[0]), float(price[1])],
               "law": [law(attacker), law(defender)] if attacker is not None else None}
        fought = real_fight(setup_, bodies, strength, price, rng=rng, routs=routs)
        row["played"] = [int(fought["attacker"]), int(fought["defender"])]
        row["field_says"] = [fought["record"]["gave_way"], fought["record"].get("spent", "")]
        by_setup[id(setup_)] = row
        kept.append(row)
        return fought

    from backend.commands.combat_executor import CombatExecutor
    real_compose = CombatExecutor._attack_compose_result

    def compose(self, ctx):
        # stage 18 of the attack road: the battle's FINAL result (after the
        # forced retreat and the capture) - what the game did, seen or unseen
        out = real_compose(self, ctx)
        row = by_setup.get(id(getattr(ctx, "field_setup", None)))
        if row is not None:
            result = ctx.battle_result or {}
            row["game_says"] = [bool((result.get(side) or {}).get("forced_retreat"))
                                for side in bf.SIDES]
            row["left"] = [int(getattr(ctx.marshal, "strength", 0) or 0),
                           int(getattr(ctx.enemy_marshal, "strength", 0) or 0)]
            row["outcome"] = str(result.get("outcome", ""))
            # VP-M1: the beaten lead may be killed at the head of his corps -
            # his men pass to another commander; that is no army leaving the field
            fate = result.get("fortunes_of_war") or {}
            fell = str(fate.get("marshal", "")) if fate.get("outcome") == "killed" else ""
            row["lead_killed"] = ("attacker" if fell and fell == ctx.marshal.name else
                                  "defender" if fell and fell == ctx.enemy_marshal.name else "")
        return out

    CombatExecutor._attack_compose_result = compose

    cb.CombatResolver.resolve_battle = resolve
    bf.fight = fight
    from tools import playtest_driver as drv
    argv = ["playtest_driver.py", "--turns", str(turns), "--seed", seed, "--fresh",
            "--name", f"funb1_{play}_{seed}", "--out", str(RUNS / "driver")]
    if play == "commanded":
        argv += ["--script", str(ROOT / "tools" / "playtest_scripts" / "commanded_full40.json"),
                 "--diplomacy", "accept"]
    sys.argv = argv
    code = 0
    try:
        drv.main()
    except SystemExit as stop:
        code = int(stop.code or 0)
    pathlib.Path(out).write_text(json.dumps({"play": play, "seed": seed, "turns": turns,
                                             "exit": code, "battles": kept}), encoding="utf-8")
    return 0


def harvest(jobs: int, turns: int, seeds, plays) -> int:
    RUNS.mkdir(parents=True, exist_ok=True)
    work = [(play, seed) for play in plays for seed in seeds]

    def one(item):
        play, seed = item
        out = RUNS / f"{play}_{seed}.json"
        env = dict(os.environ, PYTHONHASHSEED="0", INK_IRON_FIELD="1", LLM_MODE="mock")
        done = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--child",
                               "--play", play, "--seed", seed, "--turns", str(turns),
                               "--out", str(out), "--runs", str(RUNS)],
                              env=env, cwd=str(ROOT), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        count = len(json.loads(out.read_text(encoding="utf-8"))["battles"]) if out.exists() else -1
        return play, seed, done.returncode, count

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for play, seed, code, count in pool.map(one, work):
            print(f"  {play:9} {seed:10} exit {code}  battles kept {count}")
    return 0


# ── the judging: arithmetic on kept inputs ─────────────────────────────────

def _kept() -> list:
    rows = []
    for path in sorted(RUNS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for i, row in enumerate(data.get("battles") or []):
            row["_id"] = f"{path.stem}#{i}"
            rows.append(row)
    return rows


def _throw(row) -> tuple:
    """The one throw's two figures on these inputs (`combat._calculate_casualties`
    and the two multiplications after it)."""
    (ba, bd), (sa, sd), (pa, pd) = row["bodies"], row["strength"], row["price"]
    a = int(max(1, int(ba * min(0.6, 0.15 * sd / sa))) * pa)
    d = int(max(1, int(bd * min(0.6, 0.15 * sa / sd))) * pd)
    return a, d


def _routs(row, cb):
    """The resolver's morale law from the kept figures (`combat.would_rout`)."""
    laws = row.get("law")
    if not laws:
        return (None, None)

    def make(law, bodies, defending):
        def rout(own, his, lift=0):
            # FUN-B2 (law 10): `lift` is the Guard's blow to this lead's heart,
            # asked by the field from the hour the enemy's Guard goes in
            own, his = float(own), float(his)
            if his > own * 1.5:
                return False
            losing = own > his * 1.5
            loss = cb._morale_loss(own / max(int(bodies), 1), 10 if losing else 5)
            if defending:
                loss = int(round(loss * cb.DEFENDER_MORALE_CURVE_FACTOR))
            if losing:
                loss += int(round(cb.decisiveness_morale_penalty(own, his) * law["doctrine"]))
            return law["morale"] + lift - loss <= law["rout_at"]
        return rout

    return (make(laws[0], row["bodies"][0], False), make(laws[1], row["bodies"][1], True))


def agreement(rows) -> dict:
    """The second rule over the kept battles: the field's verdict beside the
    game's, battle by battle (the real attack road, not a re-fight)."""
    out = {"battles": 0, "agree": 0, "both_spent": 0, "disagree": []}
    for row in rows:
        if "game_says" not in row or "field_says" not in row:
            continue
        out["battles"] += 1
        gave, spent = row["field_says"]
        misses = []
        for index, side in enumerate(("attacker", "defender")):
            gone = int(row["left"][index]) <= 0 and row.get("lead_killed", "") != side
            sent = bool(row["game_says"][index]) or gone
            shown = gave == side or spent == side
            if sent != shown:
                misses.append(f"{side}: the game {'sent him off' if sent else 'found him standing'}, "
                              f"the field showed him {'giving way' if shown else 'holding'}")
        if misses:
            out["disagree"].append({"battle": row.get("_id", ""), "outcome": row.get("outcome", ""),
                                    "field_says": row["field_says"], "misses": misses})
        else:
            out["agree"] += 1
            out["both_spent"] += bool(spent)
    return out


def _who(a: int, d: int) -> str:
    if d > a * 1.5:
        return "A"
    if a > d * 1.5:
        return "D"
    return "="


def judge(rows, fights: int, bf, cb, with_hand: bool = False) -> dict:
    """FUN-B2: the tuning rule is read "with the card as filled in and no point
    spent by either side" (written before its data) — so a kept battle's hand
    is laid aside and the field fights with each wing's commander as the man he
    is and nothing more. `with_hand` keeps the hand the campaign fought with
    (each lead spending his points his own way): reported beside, never gated."""
    table = {name: {"n": 0, "battles": 0,
                    "throw": {"A": 0, "D": 0, "a": 0, "d": 0, "ra": 0, "rd": 0},
                    "field": {"A": 0, "D": 0, "a": 0, "d": 0, "ra": 0, "rd": 0, "gave": 0}}
             for name, _lo, _hi in BANDS}
    for row in rows:
        ratio = row["strength"][0] / max(row["strength"][1], 1e-9)
        band = next(name for name, lo, hi in BANDS if lo <= ratio < hi)
        routs = _routs(row, cb)
        ta, td = _throw(row)
        table[band]["battles"] += 1
        for k in range(fights):
            setup_ = json.loads(json.dumps(row["setup"]))
            if not with_hand:
                setup_.pop("hand", None)
            fought = bf.fight(setup_, row["bodies"], row["strength"], row["price"],
                              rng=random.Random(f"{row['_id']}|{k}"), routs=routs)
            cell = table[band]
            cell["n"] += 1
            for name, (a, d) in (("throw", (ta, td)), ("field", (fought["attacker"], fought["defender"]))):
                side = cell[name]
                who = _who(a, d)
                side["A"] += who == "A"
                side["D"] += who == "D"
                side["a"] += a
                side["d"] += d
                if routs[0] is not None:
                    side["ra"] += bool(routs[0](a, d))
                    side["rd"] += bool(routs[1](d, a))
            cell["field"]["gave"] += bool(fought["record"]["gave_way"])
    return table


def verdict(table: dict) -> tuple:
    """(worst miss as a multiple of the rule, the lines, met?)"""
    worst, lines, met = 0.0, [], True
    for name, _lo, _hi in BANDS:
        cell = table[name]
        n = cell["n"]
        if not n:
            lines.append(f"  {name:10} no battle")
            continue
        t, f = cell["throw"], cell["field"]
        wa = 100.0 * (f["A"] - t["A"]) / n
        wd = 100.0 * (f["D"] - t["D"]) / n
        la = f["a"] / max(t["a"], 1) - 1.0
        ld = f["d"] / max(t["d"], 1) - 1.0
        miss = max(abs(wa) / WIN_POINTS, abs(wd) / WIN_POINTS, abs(la) / LOSS_SHARE, abs(ld) / LOSS_SHARE)
        judged = cell["battles"] >= JUDGED_FROM
        if judged:
            worst = max(worst, miss)
            met = met and miss <= 1.0
        lines.append(
            f"  {name:10} battles {cell['battles']:4}  attacker wins {100.0 * t['A'] / n:5.1f} -> {100.0 * f['A'] / n:5.1f} ({wa:+5.1f})"
            f"  defender wins {100.0 * t['D'] / n:5.1f} -> {100.0 * f['D'] / n:5.1f} ({wd:+5.1f})"
            f"  losses att {la:+.3f} def {ld:+.3f}"
            f"  routs att {100.0 * t['ra'] / n:4.1f}->{100.0 * f['ra'] / n:4.1f}"
            f" def {100.0 * t['rd'] / n:4.1f}->{100.0 * f['rd'] / n:4.1f}"
            f"  {'' if judged else '(not judged: under thirty)'}{'  MISS' if judged and miss > 1.0 else ''}")
    return worst, lines, met


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--child", action="store_true")
    ap.add_argument("--play", default="commanded")
    ap.add_argument("--seed", default="historical")
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--out", default="")
    ap.add_argument("--harvest", action="store_true")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--sweep", nargs="*", default=None)
    ap.add_argument("--fights", type=int, default=5)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", default=",".join(SEEDS))
    ap.add_argument("--plays", default=",".join(PLAYS))
    ap.add_argument("--record", action="store_true", help="write the judged table to the record")
    ap.add_argument("--runs", default="", help="the folder of kept battles (default: FUN-B1's harvest)")
    ap.add_argument("--record-to", default="", help="the record file (default: FUN-B1's)")
    ap.add_argument("--with-hand", action="store_true",
                    help="FUN-B2: judge with the hand each battle was fought with (reported, never gated)")
    args = ap.parse_args()
    global RUNS, RECORD
    if args.runs:
        RUNS = pathlib.Path(args.runs) if pathlib.Path(args.runs).is_absolute() else ROOT / args.runs
    if args.record_to:
        RECORD = (pathlib.Path(args.record_to) if pathlib.Path(args.record_to).is_absolute()
                  else ROOT / args.record_to)
    if args.child:
        return _child(args.play, args.seed, args.turns, args.out)
    if args.harvest:
        return harvest(args.jobs, args.turns, [s for s in args.seeds.split(",") if s],
                       [p for p in args.plays.split(",") if p])
    sys.path.insert(0, str(ROOT))
    from backend.game_logic import battle_field as bf
    from backend.game_logic import combat as cb
    rows = _kept()
    print(f"{len(rows)} battles kept in {RUNS}")
    if not rows:
        return 2
    if args.sweep is not None:
        grid = {}
        for pair in args.sweep:
            name, values = pair.split("=", 1)
            assert name in FIGURES, name
            grid[name] = [float(v) for v in values.split(",")]
        names = list(grid)
        found = []
        for combo in itertools.product(*[grid[n] for n in names]):
            for name, value in zip(names, combo):
                setattr(bf, name, type(getattr(bf, name))(value))
            worst, lines, _met = verdict(judge(rows, args.fights, bf, cb))
            found.append((worst, combo, lines))
        found.sort(key=lambda item: item[0])
        for worst, combo, lines in found[:4]:
            print(f"worst miss x{worst:.2f}   " + "  ".join(f"{n}={v}" for n, v in zip(names, combo)))
            print("\n".join(lines))
        return 0
    table = judge(rows, args.fights, bf, cb, with_hand=args.with_hand)
    worst, lines, met = verdict(table)
    print("the hand: " + ("as each battle was fought (reported, never gated)" if args.with_hand
                          else "laid aside - no point spent by either side (the rule)"))
    print("\n".join(lines))
    judged = sum(1 for name, _lo, _hi in BANDS if table[name]["battles"] >= JUDGED_FROM)
    if not judged:
        met = False
        print("the rule: NOT JUDGED (no band holds thirty battles)")
    else:
        print(f"the rule: {'MET' if met else 'MISSED'} (worst miss x{worst:.2f} of the bar, "
              f"{judged} band(s) judged)")
    agreed = agreement(rows)
    if agreed["battles"]:
        whole = agreed["agree"] == agreed["battles"]
        print(f"the second rule: {'MET' if whole else 'MISSED'} - in {agreed['agree']} of "
              f"{agreed['battles']} battles the army the field shows giving way is the army the "
              f"game sends from the field ({agreed['both_spent']} a drawn day that spent both)")
        for miss in agreed["disagree"][:10]:
            print(f"   {miss['battle']} ({miss['outcome']}): {'; '.join(miss['misses'])}")
    else:
        print("the second rule: NOT READ (this harvest kept no verdicts - harvest again)")
    if args.record:
        RECORD.write_text(json.dumps({
            "_note": ("Row FUN, Session FUN-B1 - the field against the one throw on the battles "
                      "played campaigns fight (the rule in tools/_funb1_measure.py's docstring, "
                      "written before this data). Per band: n fights, how often each side wins and "
                      "its losses under the throw and on the field, how often each lead would be "
                      "forced from the field (reported, not judged). second_rule: battle by battle "
                      "on the real attack road, the army the field showed giving way beside the "
                      "army the game sent from the field (FUNB1-4)."),
            "battles_kept": len(rows), "fights_each": args.fights,
            "harvest": str(RUNS.relative_to(ROOT)).replace("\\", "/") if ROOT in RUNS.parents else str(RUNS),
            "hand": "as fought" if args.with_hand else "laid aside",
            "figures": {name: getattr(bf, name) for name in FIGURES},
            "rule": {"win_points": WIN_POINTS, "loss_share": LOSS_SHARE, "judged_from": JUDGED_FROM},
            "table": table, "worst_miss": round(worst, 3), "met": bool(met),
            "second_rule": {"battles": agreed["battles"], "agree": agreed["agree"],
                            "both_spent": agreed["both_spent"], "disagree": agreed["disagree"],
                            "met": bool(agreed["battles"]) and agreed["agree"] == agreed["battles"]},
        }, indent=1), encoding="utf-8")
        print(f"written: {RECORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
