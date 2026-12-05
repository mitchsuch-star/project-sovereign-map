"""Row FUN, Session FUN-B2 — "the order of battle and the hand": the measure's
second and third rules, on the battles played campaigns fight.

THE RULES, WRITTEN BEFORE THEIR DATA (November 28, 2026 — before the scratch
prototype ran, and their readings for the real build before any figure of it
was read; `docs/SYSTEMS_REFERENCE.md` §244.5 keeps the text):

  THE TEN. From the fresh harvest's commanded campaigns
  (`tools/_funb1_measure.py --harvest --runs tools/playtest_runs/funb2_measure`),
  seeds in the tool's order, battles in the order fought: a battle qualifies
  when France attacks, 50,000 men or more are engaged, France has three corps
  or more on the field and the battle carried a hand (a key battle on the
  field). No two on the same field under the same lead; one a campaign until
  every campaign has given one, then a second from each, and so on to ten.

  RULE 3 — THE HAND IS NO FREE WIN. The EXCHANGE of a fight is the enemy's
  losses divided by ours; of a battle and a hand, the mean over the battle's
  dice. The FILLED-IN hand is the card as filled in, no plan, left to the lead
  (he spends the points as the man he is; the enemy spends his by the same
  rule in every arm). The BEST hand is the one with the highest exchange among
  every card the game allows, x the plan (none; weight left, centre or right x
  attack or receive), the lead spending the points — and, for the five best
  cards and the filled-in card, every script of words the purse affords at
  the two stops (the player commanding; the attack broken off at either stop
  too). It is CHOSEN on dice 0-19 and
  SCORED on dice 20-39. The bound, read off the game before the data: the
  largest reward the game gives a plan today is +3 on the dice — the enemy's
  losses x 1.073. THE RULE: over the ten, the geometric mean of (best hand's
  exchange / filled-in hand's exchange) on dice 20-39 is AT MOST 1.075, and
  the best hands turn AT MOST TWO of the ten from "his army stood" to "his
  army gave way" (each read as: gave way in more than half of dice 20-39).
  A miss is reported as a miss, with its table.

  ROUND 1 (the build's first card — any seating, one corps to a part, at least
  one corps in the line): MISSED, x1.130 against x1.075, none turned (kept:
  `tools/_funb2_hand_round1_2026_11_28.json`). The gain was the card's alone
  (x1.128; the words added x1.002) and came from three seatings: most of the
  army "in reserve" with one corps in the line, a part of the line left
  empty, and the Guard fought as a corps of the line. What changed is the
  design, not the rule: THE CARD EXCHANGES PLACES — the seats are the ones
  the army was deployed in, the card says which corps takes which, the Guard
  stays held back (`battle_field._seat`). `--cards any` reads round 1's card
  again on today's tree.

  RULE 2 — WHO HOLDS A WING CAN BE NAMED FROM THE SCREEN. The same ten. On the
  first of right, left, centre whose commander is bold or careful, he is
  replaced by a French marshal of the other nature who is not on that field
  (the same men, the same dice, both plays left to the lead). A fresh reader is
  shown the real window's frames of the two plays, an hour a picture, named
  only "Play 1" and "Play 2", and asked on which wing the commander differs
  and what the man in Play 2 does differently. THE KEY: a bold man presses, a
  careful man holds. Three readers, each scored alone out of ten; the rule is
  met when EVERY reader scores 8 or more. (`--plays` lays the material; the
  readings are the session's, kept in its record.)

  RULE 2, ROUND 1: MISSED — the first reader scored 6 of 10 (kept:
  `tools/_funb2_readers_2026_11_28.json`). Every battle that was a real fight
  with a real change was read right (six of six); the four misses were three
  walkovers at 5.9 to 8.4 to one, the enemy broken inside two hours, where a
  careful man has the odds and goes forward as a bold man does (the law's own
  clause), and one battle where no careful marshal was free and the last line
  above put a bold man in a bold man's place. ROUND 2's RULE, WRITTEN BEFORE
  ITS DATA: the same question, pictures, key and bar on ten battles in which
  the thing asked about can exist — a battle qualifies as before AND (a) its
  odds (attacker's strength over defender's) are under 2.5, rule 1's own top
  band being left out, and (b) the change is real: the first of right, left,
  centre whose commander (not the lead) is bold or careful and for whom a
  French marshal of the other nature is free. A battle with no such wing does
  not qualify; the old last line is struck. `--round 2` reads that ten.

  RULE 2, ROUND 2: MISSED — the first reader scored 7 of 10. WHAT THE GAME'S
  OWN RECORD HOLDS, read after both rounds (`--differs`): each hour's record
  names what every part's commander does, or nothing where no enemy stands
  opposite. In 12 of the 20 battles read the record has the changed wing's
  commander doing something different in the two plays, and the reader named
  the wing and the difference in 12 of 12; in the other 8 the record itself
  has no difference (no enemy opposite that wing in 4, the enemy broken inside
  two hours in 3, a bold man for a bold man in 1) and the reader said so in
  7. Both rounds were missed on the choice of battles. ROUND 3's RULE, WRITTEN
  BEFORE ITS DATA: a battle qualifies as in round 2's (b) AND the record of
  its two plays has the changed wing's commander doing something different in
  at least THREE of the first four hours (the odds test is dropped: this one
  holds it); a reader is shown the first FOUR hours, a picture each; the
  questions, the key, the scoring and the bar as before. `--round 3`.

    .venv/Scripts/python.exe tools/_funb2_measure.py --ten [--round 2|3]
    .venv/Scripts/python.exe tools/_funb2_measure.py --rule3 [--jobs 8] [--record]
    .venv/Scripts/python.exe tools/_funb2_measure.py --plays <out dir> [--round 2|3]
    .venv/Scripts/python.exe tools/_funb2_measure.py --differs <plays dir> [<plays dir> ...]

THIS PARENT RUNS PLAIN (never `-X utf8`).
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
import pathlib
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "tools" / "playtest_runs" / "funb2_measure"
RECORD = ROOT / "tools" / "_funb2_hand_2026_11_28.json"
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
PARTS = ("left", "centre", "right")
KEY_MEN = 50000
BOUND = 1.075
TURNED_AT_MOST = 2
CHOSEN_ON = range(0, 20)
SCORED_ON = range(20, 40)
BEST_CARDS = 5
PLAY_DICE = "play"


def _modules():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    from backend.game_logic import battle_field as bf
    from backend.game_logic import combat as cb
    import _funb1_measure as B1
    return bf, cb, B1


# ── the ten ─────────────────────────────────────────────────────────────────

def kept(runs: pathlib.Path = RUNS) -> dict:
    """seed -> the commanded campaign's field battles, in the order fought."""
    out = {}
    for seed in SEEDS:
        path = runs / f"commanded_{seed}.json"
        if not path.exists():
            continue
        rows = json.loads(path.read_text(encoding="utf-8")).get("battles") or []
        for index, row in enumerate(rows):
            row["_id"] = f"commanded_{seed}#{index}"
            row["_seed"] = seed
        out[seed] = rows
    return out


def qualifies(row) -> bool:
    setup = row.get("setup") or {}
    attacker = setup.get("attacker") or []
    hand = setup.get("hand") if isinstance(setup.get("hand"), dict) else None
    return bool(attacker and attacker[0].get("nation") == "France" and sum(row["bodies"]) >= KEY_MEN
                and len(attacker) >= 3 and hand and (hand.get("attacker") or {}).get("points"))


def _lead(rows) -> str:
    return next((str(r["name"]) for r in rows if r.get("lead")), str(rows[0]["name"]) if rows else "")


TOP_BAND_FROM = 2.5        # rule 1's top band of odds: the attacker wins a hundred days in a hundred


def odds(row) -> float:
    return float(row["strength"][0]) / max(float(row["strength"][1]), 1e-9)


def ten(runs: pathlib.Path = RUNS, also=None) -> list:
    """The ten, by structure and order alone. `also`: one more test a battle
    must pass (rule 2's round 2)."""
    by_seed = {seed: [row for row in rows if qualifies(row) and (also is None or also(row))]
               for seed, rows in kept(runs).items()}
    taken, seen = [], set()
    cursor = {seed: 0 for seed in by_seed}
    while len(taken) < 10:
        moved = False
        for seed in SEEDS:
            rows = by_seed.get(seed) or []
            while cursor.get(seed, 0) < len(rows):
                row = rows[cursor[seed]]
                cursor[seed] += 1
                key = (str(row["setup"].get("region")), _lead(row["setup"]["attacker"]))
                if key in seen:
                    continue
                seen.add(key)
                taken.append(row)
                moved = True
                break
            if len(taken) >= 10:
                break
        if not moved:
            break
    return taken


# ── a battle fought with a hand ─────────────────────────────────────────────

def fight(bf, cb, B1, row, mine: dict, dice, side: str = "attacker"):
    """(FUN-B4: `side` is the side the player's hand is laid on — the defender's too.)"""
    setup = json.loads(json.dumps(row["setup"]))
    kept_hand = setup.get("hand") or {}
    hand = {name: {"points": int((kept_hand.get(name) or {}).get("points") or 2)}
            for name in ("attacker", "defender")}
    hand[side] = dict(hand[side], **mine)
    setup["hand"] = hand
    return bf.fight(setup, row["bodies"], row["strength"], row["price"],
                    rng=random.Random(f"{row['_id']}|{dice}"), routs=B1._routs(row, cb))


def read(bf, cb, B1, row, mine: dict, dice_range, side: str = "attacker") -> dict:
    """A hand's exchange over these dice (the mean of enemy losses / ours), and
    how often the enemy's army gave way. (FUN-B4: ours are `side`'s.)"""
    foe = "defender" if side == "attacker" else "attacker"
    ratios, gave = [], 0
    for dice in dice_range:
        fought = fight(bf, cb, B1, row, mine, dice, side)
        ratios.append(fought[foe] / float(max(fought[side], 1)))
        gave += fought["record"]["gave_way"] == foe
    return {"exchange": sum(ratios) / len(ratios), "gave": gave, "n": len(ratios)}


def filled_in(bf, cb, B1, row, side: str = "attacker") -> dict:
    """The card as filled in: each corps' seat as FUN-B1 deploys it."""
    fought = fight(bf, cb, B1, row, {"ask": True, "card": True}, 0, side)
    return {c["name"]: c["seat"] for c in fought["record"]["sides"][side]["corps"]}


def cards(row, seats: dict, rule: str = "game", side: str = "attacker") -> list:
    """Every card the game allows, x the plan: the corps EXCHANGE PLACES — every
    way of giving the deployed seats to the corps; the Guard stays held back; a
    corps that comes late is told where to go in (or left to go where the line
    is hardest pressed). `rule` "any" is the first build's card (round 1): any
    seating with one corps to a part and at least one corps in the line."""
    plans = [("", "")] + [(part, mode) for part in PARTS for mode in ("attack", "receive")]
    if rule == "any":
        names = [name for name, seat in seats.items() if seat in PARTS + ("reserve",)]
        seatings = []
        for line in itertools.product([None] + names, repeat=3):
            used = [n for n in line if n is not None]
            if not used or len(set(used)) != len(used):
                continue
            seating = {name: "reserve" for name in names}
            for part, name in zip(PARTS, line):
                if name is not None:
                    seating[name] = part
            seatings.append(seating)
        return [{"seats": seating, "weight": weight, "mode": mode} for seating in seatings
                for weight, mode in plans]
    rows = {str(r["name"]): r for r in row["setup"][side]}
    late = [n for n in seats if rows[n].get("late")]
    guard = [n for n in seats if rows[n].get("sovereign") and not rows[n].get("lead") and n not in late]
    free = [n for n in seats if n not in late and n not in guard]
    seatings = []
    for perm in sorted(set(itertools.permutations([seats[n] for n in free]))):
        for arrive in itertools.product(["", "left", "centre", "right"], repeat=len(late)):
            seating = {n: seats[n] for n in guard}
            seating.update(zip(free, perm))
            seating.update({n: where for n, where in zip(late, arrive) if where})
            seatings.append(seating)
    return [{"seats": seating, "weight": weight, "mode": mode} for seating in seatings
            for weight, mode in plans]


def _card_hand(card: dict, **more) -> dict:
    hand = {"ask": True, "seats": card["seats"]}
    if card.get("weight"):
        hand["weight"], hand["mode"] = card["weight"], card["mode"]
    hand.update(more)
    return hand


def _sets(offer: list, purse: int) -> list:
    """Every set of words the purse affords at one stop: each kind at most
    once, a wing told one thing — as lists of [word, part]."""
    ok = [(o["word"], o["part"], int(o["price"])) for o in offer
          if o.get("ok") and o["word"] in ("reserve", "guard", "guns", "horse", "hold", "back")]
    out = [[]]
    for size in (1, 2, 3):
        for combo in itertools.combinations(ok, size):
            if sum(price for _w, _p, price in combo) > purse:
                continue
            kinds = [w for w, _p, _c in combo]
            if len(set(kinds)) != len(kinds):
                continue
            told = [p for w, p, _c in combo if w in ("hold", "back")]
            if len(set(told)) != len(told):
                continue
            out.append([[w, p] for w, p, _c in combo])
    return out


def scripts(bf, cb, B1, row, card: dict, side: str = "attacker") -> list:
    """Every script of words for this card: at each of the two stops a set the
    purse affords, then on; and the attack broken off at either stop. Read off
    what the field offers at each stop (dice 0). (FUN-B4: a defender cannot
    break off.)"""
    out = []
    first = fight(bf, cb, B1, row, _card_hand(card, words=[]), 0, side)
    hand = first["record"].get("hand") or {}
    if not first["halted"]:
        return [[]]                                   # the day ended before its first stop
    if side == "attacker":
        out.append([[1, "break_off", ""]])
    for one in _sets(hand.get("offer") or [], int(hand["points"][side][0])):
        head = [[1, w, p] for w, p in one] + [[1, "stand", ""]]
        second = fight(bf, cb, B1, row, _card_hand(card, words=head), 0, side)
        if not second["halted"]:
            out.append(head)
            continue
        hand2 = second["record"].get("hand") or {}
        if side == "attacker":
            out.append(head + [[2, "break_off", ""]])
        for two in _sets(hand2.get("offer") or [], int(hand2["points"][side][0])):
            out.append(head + [[2, w, p] for w, p in two] + [[2, "stand", ""]])
    return out


def _said(hand: dict) -> str:
    seats = hand.get("seats") or {}
    card = ", ".join(f"{name} {seat}" for name, seat in seats.items())
    plan = f"; weight {hand['weight']}, {hand['mode']}" if hand.get("weight") else "; no plan"
    if hand.get("leave"):
        return f"[{card}{plan}] left to the lead"
    words = [f"stop {i}: {w}{(' ' + p) if p else ''}" for i, w, p in hand.get("words") or [] if w != "stand"]
    return f"[{card}{plan}] " + ("; ".join(words) if words else "no word given")


def one_battle(job) -> dict:
    row, card_rule = job[0], job[1]
    side = job[2] if len(job) > 2 else "attacker"       # FUN-B4: the defender's hand too
    foe = "defender" if side == "attacker" else "attacker"
    bf, cb, B1 = _modules()
    began = time.time()
    seats = filled_in(bf, cb, B1, row, side)
    base_hand = {"ask": True, "leave": 1}
    base = read(bf, cb, B1, row, base_hand, CHOSEN_ON, side)
    # every card, the lead spending the points
    scored = []
    for card in cards(row, seats, card_rule, side):
        hand = _card_hand(card, leave=1)
        scored.append((read(bf, cb, B1, row, hand, CHOSEN_ON, side)["exchange"], hand, card))
    scored.sort(key=lambda item: -item[0])
    best_card = scored[0]
    worst_card = scored[-1]
    # ... then every script of words, for the best cards and the filled-in one
    tried = [card for _x, _h, card in scored[:BEST_CARDS]] + [{"seats": seats, "weight": "", "mode": ""}]
    best = (best_card[0], best_card[1])
    n_scripts = 0
    for card in tried:
        for words in scripts(bf, cb, B1, row, card, side):
            n_scripts += 1
            hand = _card_hand(card, words=words, final=True)
            got = read(bf, cb, B1, row, hand, CHOSEN_ON, side)["exchange"]
            if got > best[0]:
                best = (got, hand)
    held = {
        "filled": read(bf, cb, B1, row, base_hand, SCORED_ON, side),
        "best_card": read(bf, cb, B1, row, best_card[1], SCORED_ON, side),
        "best": read(bf, cb, B1, row, best[1], SCORED_ON, side),
        "worst_card": read(bf, cb, B1, row, worst_card[1], SCORED_ON, side),
    }
    ratio = held["best"]["exchange"] / max(held["filled"]["exchange"], 1e-9)
    return {
        "battle": row["_id"], "field": str(row["setup"].get("region")),
        "lead": _lead(row["setup"][side]), "enemy": _lead(row["setup"][foe]), "side": side,
        "men": [int(row["bodies"][0]), int(row["bodies"][1])],
        "odds": round(row["strength"][0] / max(row["strength"][1], 1e-9), 3),
        "points": int((row["setup"]["hand"][side]).get("points") or 0),
        "corps": [str(r["name"]) for r in row["setup"][side]],
        "cards_tried": len(scored), "scripts_tried": n_scripts,
        "chosen_on_0_19": {"filled": round(base["exchange"], 4), "best_card": round(best_card[0], 4),
                           "best": round(best[0], 4)},
        "scored_on_20_39": {name: {"exchange": round(got["exchange"], 4), "gave_way": got["gave"],
                                   "of": got["n"]} for name, got in held.items()},
        "ratio": round(ratio, 4),
        "ratio_best_card": round(held["best_card"]["exchange"] / max(held["filled"]["exchange"], 1e-9), 4),
        "ratio_worst_card": round(held["worst_card"]["exchange"] / max(held["filled"]["exchange"], 1e-9), 4),
        "turned": bool(held["best"]["gave"] * 2 > held["best"]["n"]
                       and not held["filled"]["gave"] * 2 > held["filled"]["n"]),
        "best_hand": _said(best[1]), "best_card_said": _said(best_card[1]),
        "seconds": round(time.time() - began, 1),
    }


def rule3(jobs: int, record: bool, runs: pathlib.Path = RUNS, card_rule: str = "game") -> int:
    rows = ten(runs)
    print(f"{len(rows)} battles taken from {runs}; the card: "
          + ("the game's (the corps exchange places)" if card_rule == "game" else "round 1's (any seating)"))
    if not rows:
        return 2
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        table = list(pool.map(one_battle, [(row, card_rule) for row in rows]))
    geo = math.exp(sum(math.log(max(r["ratio"], 1e-9)) for r in table) / len(table))
    geo_card = math.exp(sum(math.log(max(r["ratio_best_card"], 1e-9)) for r in table) / len(table))
    geo_worst = math.exp(sum(math.log(max(r["ratio_worst_card"], 1e-9)) for r in table) / len(table))
    turned = sum(1 for r in table if r["turned"])
    for r in table:
        s = r["scored_on_20_39"]
        print(f"  {r['battle']:26} {r['field']:14} {r['lead']:10} v {r['enemy']:16} odds {r['odds']:5.2f} "
              f"pts {r['points']}  exchange {s['filled']['exchange']:5.2f} -> {s['best']['exchange']:5.2f} "
              f"x{r['ratio']:.3f} (card x{r['ratio_best_card']:.3f}, worst card x{r['ratio_worst_card']:.3f})  "
              f"gave way {s['filled']['gave_way']:2}->{s['best']['gave_way']:2} of {s['best']['of']}"
              f"{'  TURNED' if r['turned'] else ''}  [{r['cards_tried']} cards, {r['scripts_tried']} scripts, "
              f"{r['seconds']} s]")
        print(f"      best: {r['best_hand']}")
    met = geo <= BOUND and turned <= TURNED_AT_MOST and len(table) == 10
    print(f"the best hand betters the exchange x{geo:.4f} (bound x{BOUND}); the best card alone x{geo_card:.4f}; "
          f"the worst card x{geo_worst:.4f}")
    print(f"turned from 'stood' to 'gave way': {turned} of {len(table)} (at most {TURNED_AT_MOST})")
    print("RULE 3: " + ("MET" if met else "MISSED") + ("" if len(table) == 10 else
                                                       f" (read on {len(table)} battles: the harvest held no more)"))
    if record and card_rule == "game":
        RECORD.write_text(json.dumps({
            "_note": ("Row FUN, Session FUN-B2 - rule 3, the hand is no free win (the rule in "
                      "tools/_funb2_measure.py's docstring, written before this data). Each row: a key "
                      "battle of a commanded campaign France attacked; its exchange (enemy losses / ours) "
                      "under the filled-in hand left to the lead and under the best hand found - every "
                      "card, then every script of words for the five best cards and the filled-in one, "
                      "chosen on dice 0-19 - both scored on dice 20-39."),
            "harvest": str(runs.relative_to(ROOT)).replace("\\", "/"),
            "bound": BOUND, "turned_at_most": TURNED_AT_MOST, "battles": len(table),
            "geometric_mean": round(geo, 4), "geometric_mean_best_card": round(geo_card, 4),
            "geometric_mean_worst_card": round(geo_worst, 4), "turned": turned, "met": bool(met),
            "table": table}, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"written: {RECORD}")
    return 0 if met else 1


# ── rule 2: the two plays of each battle ────────────────────────────────────

NATURE_SHOWN = {"aggressive": "Bold", "cautious": "Careful", "literal": "To the letter"}


def _roster() -> dict:
    """France's marshals of the 1805 campaign by nature: {nature: [names]}."""
    import contextlib
    import io
    from backend.models.world_state import WorldState
    scenario = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
    with contextlib.redirect_stdout(io.StringIO()):
        world = WorldState.from_scenario(str(scenario))
    out = {}
    for name, marshal in sorted(world.marshals.items()):
        if getattr(marshal, "nation", "") != "France":
            continue
        raw = getattr(marshal, "personality", "")
        out.setdefault(str(getattr(raw, "value", raw) or "").lower(), []).append(name)
    return out


def the_change(bf, cb, B1, row, roster: dict, strict: bool = False):
    """Which wing's commander is changed, for whom. `strict` (round 2): None
    where no wing's commander can be changed for a man of the OTHER nature."""
    seats = filled_in(bf, cb, B1, row)
    rows = {str(r["name"]): r for r in row["setup"]["attacker"]}
    on_field = set(rows)
    for part in ("right", "left", "centre"):
        who = next((name for name, seat in seats.items() if seat == part), None)
        nature = str((rows.get(who) or {}).get("nature") or "")
        if who and nature in ("aggressive", "cautious") and not rows[who].get("lead"):
            other = "cautious" if nature == "aggressive" else "aggressive"
            new = next((n for n in roster.get(other, []) if n not in on_field and n != "Napoleon"), None)
            if new:
                return {"part": part, "was": who, "was_nature": nature, "now": new, "now_nature": other}
    if strict:
        return None
    part = "right"
    who = next((name for name, seat in seats.items() if seat == part), None) or next(iter(seats))
    new = next(n for n in roster.get("aggressive", []) if n not in on_field and n != "Napoleon")
    return {"part": part, "was": who, "was_nature": str(rows[who].get("nature") or ""),
            "now": new, "now_nature": "aggressive"}


def _payload(row, record: dict, name: str) -> dict:
    """A tableau the battle window plays: the field's record and the little the
    window reads beside it (no result is told: only the hours are looked at)."""
    def side(key):
        corps = record["sides"][key]["corps"]
        return {"committed_total": sum(int(c["men"]) for c in corps), "casualties_total": 0,
                "contingents": [{"name": c["name"], "status": "engaged", "casualties": 0} for c in corps]}
    defender_nation = str((row["setup"]["defender"][0]).get("nation") or "")
    return {"battle_name": name, "region": str(row["setup"].get("region") or ""), "turn": 1,
            "player_side": "attacker", "attacker_nation": "France", "defender_nation": defender_nation,
            "significant": True, "register": "", "outcome": "", "why": [], "script": {"acts": []},
            "attacker": side("attacker"), "defender": side("defender"), "battlefield": record}


def ten_round_2(runs: pathlib.Path = RUNS) -> list:
    """Rule 2, round 2: the ten in which the thing asked about can exist — no
    walkover (odds under 2.5), and a change that is real (a man of the other
    nature free for a wing). Read off the kept inputs before any fight."""
    bf, cb, B1 = _modules()
    roster = _roster()
    return ten(runs, also=lambda row: odds(row) < TOP_BAND_FROM
               and the_change(bf, cb, B1, row, roster, strict=True) is not None)


SHOWN_HOURS = 4            # round 3: the hours a reader is shown, and the test is on
DIFFER_IN = 3              # ... the record differs in this many of them


def _two_plays(bf, cb, B1, row, change) -> tuple:
    """(the play as filled in, the play with the wing's commander changed) —
    both left to the lead, the play's own dice."""
    plain = fight(bf, cb, B1, row, {"ask": True, "leave": 1}, PLAY_DICE)
    other = copy.deepcopy(row)
    for corps in other["setup"]["attacker"]:
        if corps["name"] == change["was"]:
            corps["name"] = change["now"]
            corps["nature"] = change["now_nature"]
            corps["nature_shown"] = NATURE_SHOWN[change["now_nature"]]
    return plain, fight(bf, cb, B1, other, {"ask": True, "leave": 1}, PLAY_DICE)


def does(record: dict, part: str) -> list:
    """What the record says the attacker's commander of `part` does, hour by
    hour: press · hold · back · even, or "" where no enemy stands opposite."""
    out = []
    for hour in record["timeline"]:
        wing = ((hour.get("wings") or {}).get("attacker") or {}).get(part)
        out.append(str(wing[1]) if wing else "")
    return out


def differing_hours(first: dict, second: dict, part: str, within: int = 0) -> int:
    a, b = does(first, part), does(second, part)
    hours = min(len(a), len(b)) if not within else min(len(a), len(b), within)
    return sum(1 for h in range(hours) if a[h] != b[h])


def ten_round_3(runs: pathlib.Path = RUNS) -> list:
    """Rule 2, round 3: the ten in which the game's OWN RECORD has the changed
    wing's commander doing something different in three of the first four
    hours — the difference a reader is asked to name is one the game makes."""
    bf, cb, B1 = _modules()
    roster = _roster()

    def passes(row) -> bool:
        change = the_change(bf, cb, B1, row, roster, strict=True)
        if change is None:
            return False
        plain, changed = _two_plays(bf, cb, B1, row, change)
        return differing_hours(plain["record"], changed["record"], change["part"], SHOWN_HOURS) >= DIFFER_IN

    return ten(runs, also=passes)


def differs(folders: list) -> int:
    """What the record holds, for rule 2's laid plays: per battle, what the
    changed wing's commander does in each play, hour by hour."""
    for folder in folders:
        plays_dir = pathlib.Path(folder)
        print(plays_dir.name if plays_dir.name != "plays" else plays_dir.parent.name)
        for row in json.loads((plays_dir / "key.json").read_text(encoding="utf-8")):
            b = int(row["battle"])
            records = [json.loads((plays_dir / f"battle_{b:02d}_play{p}.json").read_text(encoding="utf-8"))
                       ["battlefield"] for p in (1, 2)]
            n = differing_hours(records[0], records[1], row["wing"])
            print(f"  battle {b:2} {row['id']:24} {row['wing']:6} differs in {n} hour(s)")
            for play, record in zip((1, 2), records):
                print(f"      play {play} {row[f'play{play}_commander']:10} "
                      + " ".join(f"{(d or '-'):5}" for d in does(record, row["wing"])))
    return 0


def plays(out_dir: pathlib.Path, runs: pathlib.Path = RUNS, round_no: int = 1) -> int:
    """Lay rule 2's material: for each of the ten, the two plays' payloads and
    the key (which wing, who for whom, which play is the changed one)."""
    bf, cb, B1 = _modules()
    out_dir.mkdir(parents=True, exist_ok=True)
    roster = _roster()
    coin = random.Random("FUN-B2 rule 2" if round_no == 1 else f"FUN-B2 rule 2, round {round_no}")
    manifest = []
    the_ten = {1: ten, 2: ten_round_2, 3: ten_round_3}[round_no](runs)
    for index, row in enumerate(the_ten, 1):
        change = the_change(bf, cb, B1, row, roster, strict=round_no != 1)
        plain = fight(bf, cb, B1, row, {"ask": True, "leave": 1}, PLAY_DICE)
        other = copy.deepcopy(row)
        for corps in other["setup"]["attacker"]:
            if corps["name"] == change["was"]:
                corps["name"] = change["now"]
                corps["nature"] = change["now_nature"]
                corps["nature_shown"] = NATURE_SHOWN[change["now_nature"]]
        changed = fight(bf, cb, B1, other, {"ask": True, "leave": 1}, PLAY_DICE)
        second_is_changed = coin.random() < 0.5
        first, second = (plain, changed) if second_is_changed else (changed, plain)
        name = f"Battle {index}"
        for tag, fought in (("play1", first), ("play2", second)):
            (out_dir / f"battle_{index:02d}_{tag}.json").write_text(
                json.dumps(_payload(row, fought["record"], name), ensure_ascii=False), encoding="utf-8")
        hours = min(len(first["record"]["timeline"]), len(second["record"]["timeline"]))
        if round_no == 3:
            hours = min(hours, SHOWN_HOURS)
        man1 = change["was"] if second_is_changed else change["now"]
        man2 = change["now"] if second_is_changed else change["was"]
        nature2 = change["now_nature"] if second_is_changed else change["was_nature"]
        manifest.append({"battle": index, "id": row["_id"], "field": str(row["setup"].get("region")),
                         "odds": round(odds(row), 2),
                         "wing": change["part"], "play1_commander": man1, "play2_commander": man2,
                         "play2_nature": nature2, "changed_play": 2 if second_is_changed else 1,
                         "key": (f"the {change['part']}; the man in Play 2 ({man2}) is "
                                 + ("bold: he presses — stands closer, pushes harder" if nature2 == "aggressive"
                                    else "careful: he holds — stands back") + f" than Play 1's ({man1})"),
                         "hours": hours})
    (out_dir / "key.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    for row in manifest:
        print(f"  battle {row['battle']:2} {row['field']:14} {row['key']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ten", action="store_true")
    ap.add_argument("--rule3", action="store_true")
    ap.add_argument("--plays", default="")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--runs", default="")
    ap.add_argument("--cards", default="game", choices=["game", "any"],
                    help="the card's rule: the game's (default), or round 1's any seating (never recorded)")
    ap.add_argument("--round", type=int, default=1, choices=[1, 2, 3],
                    help="rule 2's round: 1 the ten of rule 3 (default), 2 the ten where the change is real, "
                         "3 the ten where the game's own record makes the difference")
    ap.add_argument("--differs", nargs="*", default=None,
                    help="what the record holds for laid plays: <plays dir> [...]")
    args = ap.parse_args()
    runs = RUNS
    if args.runs:
        runs = pathlib.Path(args.runs) if pathlib.Path(args.runs).is_absolute() else ROOT / args.runs
    if args.differs:
        return differs(args.differs)
    if args.ten:
        for row in {1: ten, 2: ten_round_2, 3: ten_round_3}[args.round](runs):
            print(f"  {row['_id']:26} {str(row['setup'].get('region')):14} {_lead(row['setup']['attacker']):10} v "
                  f"{_lead(row['setup']['defender']):16} odds {odds(row):5.2f} men {row['bodies']} "
                  f"corps {[r['name'] for r in row['setup']['attacker']]}")
        return 0
    if args.rule3:
        return rule3(args.jobs, args.record, runs, args.cards)
    if args.plays:
        return plays(pathlib.Path(args.plays), runs, args.round)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
