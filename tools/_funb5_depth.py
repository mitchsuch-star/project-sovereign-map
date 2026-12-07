"""Row FUN, Session FUN-B5 - the battles read as a GAME (December 6, 2026).

The user, December 6: "also test battles allow creative depth overalll without
obvious cheese enemies play well but play to level of generals etc. is the
system fun do you feel like you can have an austerlitz or good strategic win".

This tool answers the first three halves of that on the battles fourteen played
campaigns kept (`tools/_funb5_harvest.py`); the Austerlitz half is fought in
the real game (`tools/_funb5_austerlitz.py`), and "is it fun" is put to readers.

EVERY PASS MARK BELOW WAS WRITTEN ON DECEMBER 6 BEFORE ANY OF ITS DATA WAS READ.
A mark that is missed is reported as missed, with its table.

THE BATTLES. France's pitched battles (a hand with points, the side France
leads), up to 24, taken as the tens are taken (campaigns in turn; one battle
for each field x lead x side); and the courts' the same way, up to 24.

A BATTLE'S MENU - every hand the game lets that side give, by layers. A hand
is CHOSEN on dice 0-11 and SCORED on dice 20-39 (a pick is never scored on the
dice that picked it). The EXCHANGE of a hand is the enemy's losses over ours,
the mean over the dice.

  the card   each corps that holds a place of its own exchanges places with
             the others (a gun corps, the Guard, a corps that comes late or
             by road keeps the place the lead gave it - the card refuses them
             another), x the plan (none; weight left / centre / right x attack
             / receive); the day then left to the lead.
  the guns   each gun corps behind each part of the line (one that answered
             the call from next door: or kept there); the card as the lead
             fills it in; the day left to the lead.
  the words  the card as the lead fills it in; at the first stop every set of
             words the points afford (the attacker: or the attack broken off);
             at the second stop every set again, for the 6 best first sets
             and for "no word".
  together   the 2 best cards (and the lead's) on the best guns' place, every
             first set, and every second set for the 3 best; the same for the
             worst (worst card, worst place, the worst sets).

  OWN is the day left wholly to the lead ("Leave it to the marshal") - the
  very play a court's own lead makes.

D1 - DEPTH: do the player's choices in a battle matter, and differ?
  (a) THE CHOICE MATTERS. The best hand of the menu against the worst, scored:
      at least x1.15 in at least 7 battles of 10.
  (b) NO ONE RECIPE. No single plan (weight x mode, or none) is the best
      card's plan in more than half of the battles; and no single first word
      (kind + part; "no word" is one) is the best first set in more than half
      of the battles that reach a first stop.
  (c) THE BATTLE, NOT THE DICE. The card picked as best on dice 0-11 stands in
      the best third of all that battle's cards on dice 20-39, in at least 7
      battles of 10 (read on the battles with 6 cards or more to rank).
  (d) MORE THAN ONE GOOD ANSWER. In at least 3 battles of 10 the hand that
      breaks the enemy's army most often and the hand that loses the fewest of
      our own men are different answers: scored, the first breaks him in at
      least 4 more dice of 20, and the second loses at least a twentieth
      fewer of our men.

D2 - NO CHEAP RECIPE: a hand that needs no reading, the same in every battle.
  Each recipe below against OWN on dice 0-39 (no pick is made, so every die is
  read), on France's battles: none is worth more than x1.05 on the geometric
  mean, and none turns more than 2 battles in 10 (the enemy's army gives way
  in more than half the dice under the recipe and not under OWN).
      plan      weight centre / left / right, attack; the same three, receive
      first     at the first stop, then the lead: the reserve to the centre;
                the Guard in the centre (where it waits; else the reserve);
                the horse on the centre; the guns massed on the centre; the
                centre told to hold; the centre told to give ground
      silent    the player commands and says nothing at either stop
      guns      every gun corps behind the centre / the left / the right
      break     (the attacker) the attack broken off at the first stop. Read
                beside the rest and held to the same mark: breaking off must
                not be a way to bleed an enemy for nothing.
  A word the field does not offer in a battle is not given there (that stop
  has no word).

D3 - THE ENEMY: does he play well, and as the general he is?
  (a) HE PLAYS WELL. On the courts' battles the best hand of the whole menu is
      worth no more than x1.075 over the lead's own play on the geometric
      mean, scored, and turns no more than 2 battles in 10 (rule 3's own
      figures, asked of the enemy's side).
  (b) THE BETTER GENERAL PLAYS THE FIELD BETTER. The same reading split by the
      lead's tactical skill in the 1805 file (able: 6 or more; poor: 4 or
      less): what the poor leads leave on the table (best over own, geometric
      mean) is at least x1.03 what the able leads leave.
  (c) THE BETTER GENERAL'S ARMY IS WORTH MORE. On every kept battle (pitched or
      not), the attacker's strength for each man he brought, by the same
      split of his lead: the able leads' is at least x1.10 the poor leads'.
  (d) HIS NATURE SHOWS. Left to it, a bold lead sends men in (the reserve, the
      Guard or the horse) at the FIRST stop in at least 20 more fights of 100
      than a careful lead does (court-led pitched battles that reach a first
      stop, dice 0-11).

    .venv/Scripts/python.exe tools/_funb5_depth.py --runs <dir> [--jobs 12] [--many 24] [--record <file>]

THIS PARENT RUNS PLAIN (never `-X utf8`), with `INK_IRON_FIELD` and
`INK_IRON_GUN_CORPS` unset.
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import math
import pathlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
for _path in (str(ROOT), str(ROOT / "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import _funb5_measure as M5  # noqa: E402

PARTS, SIDES, EDGE = M5.PARTS, M5.SIDES, M5.EDGE
CHOSEN = range(0, 12)
SCORED = range(20, 40)
EVERY = range(0, 40)
SEATINGS_AT_MOST = 60
BEST_FIRST = 6
TOGETHER_CARDS = 2
TOGETHER_FIRST = 3

# the pass marks (the docstring's, as figures)
D1A_X, D1A_OF_TEN = 1.15, 7
D1B_SHARE = 0.5
D1C_THIRD, D1C_OF_TEN, D1C_CARDS = 1.0 / 3.0, 7, 6
D1D_DICE, D1D_MEN, D1D_OF_TEN = 4, 0.95, 3
D2_X, D2_TURNED_OF_TEN = 1.05, 2
D3A_X, D3A_TURNED_OF_TEN = 1.075, 2
D3B_X = 1.03
D3C_X = 1.10
D3D_POINTS = 20
ABLE, POOR = 6, 4
SENDS = ("reserve", "guard", "horse")

SCENARIO = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"


def skills() -> dict:
    """{marshal: tactical skill} from the 1805 file (its marshals, its pool, its gun corps)."""
    data = json.loads(SCENARIO.read_text(encoding="utf-8"))
    out = {}

    def take(block):
        items = block.items() if isinstance(block, dict) else [(m.get("name"), m) for m in block or []
                                                                 if isinstance(m, dict)]
        for name, m in items:
            if isinstance(m, dict) and isinstance(m.get("skills"), dict) and name:
                out[str(name)] = int(m["skills"].get("tactical") or 0)

    take(data.get("marshals"))
    pool = data.get("marshal_pool")
    if isinstance(pool, dict):
        for value in pool.values():
            if isinstance(value, (list, dict)):
                take(value)
    elif isinstance(pool, list):
        take(pool)
    return out


# ── one hand, read ──────────────────────────────────────────────────────────

def read2(bf, cb, B1, alt, mine, dice_range, side, faults) -> dict:
    foe = SIDES[1 - SIDES.index(side)]
    ratios, gave, own_gave, ours, his = [], 0, 0, 0, 0
    for dice in dice_range:
        fought = M5.fight(bf, cb, B1, alt, mine, dice, side, faults)
        ratios.append(fought[foe] / float(max(fought[side], 1)))
        gave += fought["record"]["gave_way"] == foe
        own_gave += fought["record"]["gave_way"] == side
        ours += int(fought[side])
        his += int(fought[foe])
    n = len(ratios)
    return {"exchange": sum(ratios) / n, "gave": gave, "own_gave": own_gave, "n": n,
            "ours": ours / float(n), "his": his / float(n)}


def _x(a: dict, b: dict) -> float:
    return b["exchange"] / max(a["exchange"], 1e-9)


def _turned(a: dict, b: dict) -> bool:
    return bool(b["gave"] * 2 > b["n"] and not a["gave"] * 2 > a["n"])


def _brief(got: dict) -> dict:
    return {"exchange": round(got["exchange"], 4), "gave": got["gave"], "own_gave": got["own_gave"],
            "of": got["n"], "ours": int(round(got["ours"])), "his": int(round(got["his"]))}


def filled_in(bf, cb, B1, alt, side, faults) -> dict:
    fought = M5.fight(bf, cb, B1, alt, {"ask": True, "card": True}, 0, side, faults)
    return {str(c["name"]): str(c.get("seat") or "") for c in fought["record"]["sides"][side]["corps"]}


def cards_of(row, side: str, seats: dict) -> list:
    """Every card: the corps that hold a place of their own exchange places, x the plan."""
    rows = {str(r["name"]): r for r in row["setup"][side]}
    free = [n for n, seat in seats.items() if seat in PARTS + ("reserve",) and n in rows
            and not rows[n].get("late") and not rows[n].get("road") and rows[n].get("arm") != "artillery"
            and not (rows[n].get("sovereign") and not rows[n].get("lead"))]
    seatings = sorted(set(itertools.permutations([seats[n] for n in free])))
    if len(seatings) > SEATINGS_AT_MOST:
        step = int(math.ceil(len(seatings) / float(SEATINGS_AT_MOST)))
        as_led = tuple(seats[n] for n in free)
        seatings = sorted(set(seatings[::step]) | {as_led})
    plans = [("", "")] + [(part, mode) for part in PARTS for mode in ("attack", "receive")]
    out = []
    for perm in seatings:
        seating = dict(zip(free, perm))
        for weight, mode in plans:
            out.append({"seats": seating, "weight": weight, "mode": mode,
                        "as_led": all(seats[n] == seating[n] for n in free)})
    return out


def card_hand(card: dict, **more) -> dict:
    hand = {"ask": True}
    if card.get("seats"):
        hand["seats"] = dict(card["seats"])
    if card.get("weight"):
        hand["weight"], hand["mode"] = card["weight"], card["mode"]
    hand.update(more)
    return hand


def plan_said(card: dict) -> str:
    return f"{card['weight']} {card['mode']}" if card.get("weight") else "no plan"


def card_said(card: dict) -> str:
    seats = ", ".join(f"{n} {s}" for n, s in (card.get("seats") or {}).items())
    return f"[{seats}; {plan_said(card)}]"


def set_said(one) -> str:
    if one is None:
        return "break off"
    return ", ".join(f"{w} {p}".strip() for w, p in one) or "no word"


def first_hand(one, then_lead: bool = True) -> dict:
    if one is None:
        return {"final": True, "words": [[1, "break_off", ""]]}
    words = [[1, w, p] for w, p in one] + [[1, "stand", ""]]
    return {"leave": 3, "words": words} if then_lead else {"words": words}


def offered(bf, cb, B1, B2, alt, hand, side, faults):
    """(the sets the points afford at the stop this hand halts at, or None when the day does not halt)"""
    got = M5._offered(bf, cb, B1, alt, hand, side, faults)
    if not got["halted"]:
        return None
    return B2._sets(got["hand"].get("offer") or [], int(got["hand"]["points"][side][0]))


def words_layer(bf, cb, B1, B2, alt, card, side, faults, sign: float, first_many: int) -> list:
    """Every first set (then the lead), and every second set for the `first_many` best
    (`sign` -1: worst) first sets and for "no word": [(got, label, hand)], chosen dice."""
    out = []
    sets = offered(bf, cb, B1, B2, alt, card_hand(card, words=[]), side, faults)
    if sets is None:
        return out
    firsts = []
    for one in sets + ([None] if side == "attacker" else []):
        hand = card_hand(card, **first_hand(one))
        got = read2(bf, cb, B1, alt, hand, CHOSEN, side, faults)
        out.append((got, f"stop 1: {set_said(one)}; then the lead", hand))
        if one is not None:
            firsts.append((got["exchange"], one))
    firsts.sort(key=lambda item: -sign * item[0])
    tried = [one for _g, one in firsts[:first_many]]
    if [] not in tried:
        tried.append([])
    for one in tried:
        head = [[1, w, p] for w, p in one] + [[1, "stand", ""]]
        more = offered(bf, cb, B1, B2, alt, card_hand(card, words=head), side, faults)
        if more is None:
            continue
        for two in more + ([None] if side == "attacker" else []):
            words = head + ([[2, "break_off", ""]] if two is None
                            else [[2, w, p] for w, p in two] + [[2, "stand", ""]])
            hand = card_hand(card, words=words, final=True)
            got = read2(bf, cb, B1, alt, hand, CHOSEN, side, faults)
            out.append((got, f"stop 1: {set_said(one)}; stop 2: {set_said(two)}", hand))
    return out


def recipe_first(bf, cb, B1, B2, alt, side, faults, wanted: list) -> dict:
    """The lead's own card; at the first stop the first of `wanted` ([word, part]) the field
    offers, then the lead. No stop, or none on offer: the day is the lead's."""
    got = M5._offered(bf, cb, B1, alt, {"ask": True, "words": []}, side, faults)
    if not got["halted"]:
        return {"ask": True, "leave": 1}
    ok = {(o["word"], o["part"]) for o in got["hand"].get("offer") or [] if o.get("ok")}
    purse = int(got["hand"]["points"][side][0])
    prices = {(o["word"], o["part"]): int(o.get("price") or 0) for o in got["hand"].get("offer") or []}
    for word, part in wanted:
        if (word, part) in ok and prices.get((word, part), 0) <= purse:
            return {"ask": True, "leave": 3, "words": [[1, word, part], [1, "stand", ""]]}
    return {"ask": True, "leave": 3, "words": [[1, "stand", ""]]}


# ── one battle ──────────────────────────────────────────────────────────────

def one_depth(job) -> dict:
    row, side, who = job
    bf, cb, B1, B2 = M5._modules()
    began = time.time()
    faults = M5.Faults()
    foe = SIDES[1 - SIDES.index(side)]
    base = M5.arrange(row, side)
    left = {"ask": True, "leave": 1}
    own_c = read2(bf, cb, B1, base, None, CHOSEN, side, faults)
    own_s = read2(bf, cb, B1, base, None, SCORED, side, faults)
    own_all = read2(bf, cb, B1, base, None, EVERY, side, faults)
    menu = [(own_c, "own", "", None, None)]              # (chosen, said, layer, place, hand)

    # the card
    seats = filled_in(bf, cb, B1, base, side, faults)
    cards = cards_of(row, side, seats)
    by_card = []
    for card in cards:
        hand = card_hand(card, leave=1)
        got = read2(bf, cb, B1, base, hand, CHOSEN, side, faults)
        by_card.append((got, card, hand))
        menu.append((got, card_said(card) + " left to the lead", "card", None, hand))
    by_card.sort(key=lambda item: -item[0]["exchange"])
    # (c) every card on the scored dice too: where does the chosen best stand?
    rank = None
    if len(by_card) >= D1C_CARDS:
        scored_cards = [read2(bf, cb, B1, base, hand, SCORED, side, faults)["exchange"]
                        for _g, _c, hand in by_card]
        # (cards that score the same share a place: the chosen best stands behind
        # only the cards that score BETTER than it on the other dice)
        better = sum(1 for value in scored_cards if value > scored_cards[0] * (1.0 + 1e-9))
        rank = (better + 1) / float(len(scored_cards))

    # the guns' place
    by_place = []
    for place in M5.arrangements(row, side):
        alt = M5.arrange(row, side, place)
        got = read2(bf, cb, B1, alt, left, CHOSEN, side, faults)
        by_place.append((got, place))
        menu.append((got, f"guns {place}, left to the lead", "guns", place, left))
    by_place.sort(key=lambda item: -item[0]["exchange"])

    # the words, the lead's own card
    own_card = {"seats": {}, "weight": "", "mode": ""}
    words = words_layer(bf, cb, B1, B2, base, own_card, side, faults, 1.0, BEST_FIRST)
    for got, said, hand in words:
        menu.append((got, said, "words", None, hand))
    firsts = [(got, said) for got, said, _h in words if said.endswith("then the lead") and "break off" not in said]
    firsts.sort(key=lambda item: -item[0]["exchange"])
    best_first = firsts[0][1].replace("stop 1: ", "").replace("; then the lead", "") if firsts else ""

    # together: the best, and the worst
    best_place = by_place[0][1] if by_place else None
    worst_place = by_place[-1][1] if by_place else None
    alt_best = M5.arrange(row, side, best_place) if best_place else base
    alt_worst = M5.arrange(row, side, worst_place) if worst_place else base
    for _got, card, _hand in by_card[:TOGETHER_CARDS]:
        for got, said, hand in words_layer(bf, cb, B1, B2, alt_best, card, side, faults, 1.0, TOGETHER_FIRST):
            menu.append((got, f"{card_said(card)} guns {best_place}; {said}", "together", best_place, hand))
    if best_place:
        for got, said, hand in words_layer(bf, cb, B1, B2, alt_best, own_card, side, faults, 1.0, TOGETHER_FIRST):
            menu.append((got, f"guns {best_place}; {said}", "together", best_place, hand))
    for _got, card, _hand in by_card[-1:]:
        for got, said, hand in words_layer(bf, cb, B1, B2, alt_worst, card, side, faults, -1.0, TOGETHER_FIRST):
            menu.append((got, f"{card_said(card)} guns {worst_place}; {said}", "together", worst_place, hand))

    def scored(item) -> dict:
        _got, _said, _layer, place, hand = item
        if hand is None and place is None:
            return own_s
        return read2(bf, cb, B1, M5.arrange(row, side, place) if place else base, hand, SCORED, side, faults)

    best = max(menu, key=lambda item: item[0]["exchange"])
    worst = min(menu, key=lambda item: item[0]["exchange"])
    breaks = max(menu, key=lambda item: (item[0]["gave"], item[0]["exchange"]))
    spares = min(menu, key=lambda item: (item[0]["ours"], -item[0]["exchange"]))
    best_s, worst_s, breaks_s, spares_s = scored(best), scored(worst), scored(breaks), scored(spares)
    layer_best = {}
    for layer in ("card", "guns", "words"):
        items = [item for item in menu if item[2] == layer]
        if items:
            top = max(items, key=lambda item: item[0]["exchange"])
            low = min(items, key=lambda item: item[0]["exchange"])
            layer_best[layer] = {"best": top[1], "best_x_own": round(_x(own_s, scored(top)), 4),
                                 "worst": low[1], "worst_x_own": round(_x(own_s, scored(low)), 4),
                                 "hands": len(items)}

    # D2: the recipes, every die, against OWN on the same dice
    recipes = {}

    def recipe(name: str, hand, place=None) -> None:
        alt = M5.arrange(row, side, place) if place else base
        got = read2(bf, cb, B1, alt, hand, EVERY, side, faults)
        recipes[name] = {"x": round(_x(own_all, got), 4), "turned": _turned(own_all, got),
                         "exchange": round(got["exchange"], 4), "gave": got["gave"], "own_gave": got["own_gave"],
                         "ours": int(round(got["ours"])), "his": int(round(got["his"]))}

    for part in PARTS:
        for mode in ("attack", "receive"):
            recipe(f"plan: weight {part}, {mode}", {"ask": True, "weight": part, "mode": mode, "leave": 1})
    for name, wanted in (("first: reserve centre", [["reserve", "centre"]]),
                         ("first: Guard centre (else reserve)", [["guard", "centre"], ["reserve", "centre"]]),
                         ("first: horse centre", [["horse", "centre"]]),
                         ("first: guns massed centre", [["guns", "centre"]]),
                         ("first: centre holds", [["hold", "centre"]]),
                         ("first: centre gives ground", [["back", "centre"]])):
        recipe(name, recipe_first(bf, cb, B1, B2, base, side, faults, wanted))
    recipe("silent: no word at either stop", {"ask": True, "final": True,
                                              "words": [[1, "stand", ""], [2, "stand", ""]]})
    where = M5.places_of(row, side)
    if where:
        for part in PARTS:
            recipe(f"guns: every gun corps behind the {part}", left, {name: part for name in where})
    if side == "attacker":
        recipe("break: break off at the first stop", {"ask": True, "final": True, "words": [[1, "break_off", ""]]})

    # D3 (d): what the lead, left to it, says at the first stop
    sent, reached, said_kinds = 0, 0, collections.Counter()
    for dice in CHOSEN:
        fought = M5.fight(bf, cb, B1, base, None, dice, side, faults)
        hand = fought["record"].get("hand") or {}
        stops = hand.get("stops") or []
        if not stops:
            continue
        first_hour = int(stops[0])
        timeline = fought["record"].get("timeline") or []
        if len(timeline) < first_hour:
            continue                                      # the day ended before its first stop
        reached += 1
        mine = [w for w in hand.get("said") or [] if w.get("side") == side and int(w.get("hour") or 0) == first_hour]
        for w in mine:
            said_kinds[str(w.get("word"))] += 1
        sent += any(str(w.get("word")) in SENDS for w in mine)

    setup = row["setup"]
    lead = M5.lead_of(setup[side])
    return {
        "battle": row["_id"], "who": who, "field": str(setup.get("region")), "side": side,
        "lead": str(lead.get("name")), "nation": str(lead.get("nation")), "nature": str(lead.get("nature")),
        "enemy": str(M5.lead_of(setup[foe]).get("name")),
        "men": [int(row["bodies"][0]), int(row["bodies"][1])],
        "odds": round(row["strength"][0] / max(row["strength"][1], 1e-9), 3),
        "corps": len(setup[side]), "gun_corps": bool(M5.has_gun_corps(row, side)),
        "hands": len(menu), "cards": len(cards),
        "own": _brief(own_s),
        "best": dict(_brief(best_s), said=best[1], layer=best[2]),
        "worst": dict(_brief(worst_s), said=worst[1], layer=worst[2]),
        "best_x_own": round(_x(own_s, best_s), 4), "worst_x_own": round(_x(own_s, worst_s), 4),
        "best_x_worst": round(_x(worst_s, best_s), 4),
        "turned": _turned(own_s, best_s), "decides": _turned(worst_s, best_s),
        "layers": layer_best,
        "best_plan": plan_said(by_card[0][1]) if by_card else "", "best_first": best_first,
        "best_card_as_led_seats": bool(by_card and by_card[0][1].get("as_led")),
        "card_rank": None if rank is None else round(rank, 4),
        "breaks": dict(_brief(breaks_s), said=breaks[1]), "spares": dict(_brief(spares_s), said=spares[1]),
        "trade": bool(breaks_s["gave"] - spares_s["gave"] >= D1D_DICE
                      and spares_s["ours"] <= D1D_MEN * breaks_s["ours"]),
        "recipes": recipes,
        "first_stop": {"reached": reached, "sent": sent, "said": dict(said_kinds)},
        "faults": faults.out(), "seconds": round(time.time() - began, 1),
    }


# ── the tables ──────────────────────────────────────────────────────────────

def want_france(row):
    if not M5.pitched(row):
        return []
    return [s for s in SIDES if M5.lead_of(row["setup"][s]).get("nation") == "France"]


def want_courts(row):
    if not M5.pitched(row):
        return []
    return [s for s in SIDES if M5.lead_of(row["setup"][s]).get("nation") != "France"]


def _of_ten(count: int, n: int) -> float:
    return 10.0 * count / max(1, n)


def _mark(ok: bool) -> str:
    return "MET" if ok else "MISSED"


def say_battles(name: str, table: list) -> None:
    print(f"\n{name}: {len(table)} battles")
    for r in table:
        print(f"  {r['battle']:26} {r['field'][:13]:13} {r['side'][:3]} {r['lead'][:13]:13} ({r['nature'][:4]:4}) v "
              f"{r['enemy'][:13]:13} men {r['men'][0]:6}/{r['men'][1]:6} odds {r['odds']:5.2f} | own "
              f"{r['own']['exchange']:5.2f} best x{r['best_x_own']:.3f} worst x{r['worst_x_own']:.3f} "
              f"spread x{r['best_x_worst']:.3f}{' TURNED' if r['turned'] else ''}{' DECIDES' if r['decides'] else ''}"
              f"{' TRADE' if r['trade'] else ''} | plan {r['best_plan']:15} first {r['best_first'][:22]:22} "
              f"rank {'-' if r['card_rank'] is None else format(r['card_rank'], '.2f')} "
              f"[{r['hands']} hands, {r['seconds']} s]")
        print(f"      best : {r['best']['said'][:200]}")
        print(f"      worst: {r['worst']['said'][:200]}")


def depth(table: list) -> dict:
    n = len(table)
    wide = sum(1 for r in table if r["best_x_worst"] >= D1A_X)
    a_ok = _of_ten(wide, n) >= D1A_OF_TEN
    plans = collections.Counter(r["best_plan"] for r in table if r["cards"] >= 2)
    firsts = collections.Counter(r["best_first"] for r in table if r["best_first"])
    top_plan = plans.most_common(1)[0] if plans else ("", 0)
    top_first = firsts.most_common(1)[0] if firsts else ("", 0)
    b_ok = (top_plan[1] <= D1B_SHARE * max(1, sum(plans.values()))
            and top_first[1] <= D1B_SHARE * max(1, sum(firsts.values())))
    ranked = [r for r in table if r["card_rank"] is not None]
    held = sum(1 for r in ranked if r["card_rank"] <= D1C_THIRD)
    c_ok = bool(ranked) and _of_ten(held, len(ranked)) >= D1C_OF_TEN
    trade = sum(1 for r in table if r["trade"])
    d_ok = _of_ten(trade, n) >= D1D_OF_TEN
    print("\nD1 - DEPTH")
    print(f"  (a) the choice matters: best over worst at least x{D1A_X} in {wide} of {n} "
          f"({_of_ten(wide, n):.1f} in 10; the mark {D1A_OF_TEN}) - {_mark(a_ok)}")
    print(f"      best over worst, geometric mean x{M5.geo(r['best_x_worst'] for r in table):.3f}; best over own "
          f"x{M5.geo(r['best_x_own'] for r in table):.3f}; worst over own x{M5.geo(r['worst_x_own'] for r in table):.3f}; "
          f"the best hand turns {sum(1 for r in table if r['turned'])} of {n} against own, and decides "
          f"{sum(1 for r in table if r['decides'])} of {n} against the worst")
    for layer in ("card", "guns", "words"):
        rows = [r["layers"][layer] for r in table if layer in r["layers"]]
        if rows:
            print(f"      the {layer:5} alone ({len(rows)} battles): best over own x"
                  f"{M5.geo(x['best_x_own'] for x in rows):.3f}, worst over own x"
                  f"{M5.geo(x['worst_x_own'] for x in rows):.3f}")
    print(f"  (b) no one recipe: the best card's plan - {dict(plans.most_common())}; the commonest in "
          f"{top_plan[1]} of {sum(plans.values())}")
    print(f"      the best first set - {dict(firsts.most_common(8))}; the commonest in {top_first[1]} of "
          f"{sum(firsts.values())} - {_mark(b_ok)}")
    print(f"  (c) the battle, not the dice: the chosen best card in the best third on other dice in {held} of "
          f"{len(ranked)} ({_of_ten(held, len(ranked)):.1f} in 10; the mark {D1C_OF_TEN}) - {_mark(c_ok)}")
    print(f"  (d) more than one good answer: {trade} of {n} ({_of_ten(trade, n):.1f} in 10; the mark "
          f"{D1D_OF_TEN}) - {_mark(d_ok)}")
    return {"battles": n, "a": {"wide": wide, "met": a_ok}, "b": {"plans": dict(plans), "firsts": dict(firsts),
                                                                   "met": b_ok},
            "c": {"held": held, "ranked": len(ranked), "met": c_ok}, "d": {"trade": trade, "met": d_ok}}


def recipes(table: list) -> dict:
    names = []
    for r in table:
        for name in r["recipes"]:
            if name not in names:
                names.append(name)
    print("\nD2 - NO CHEAP RECIPE (France's battles, against the marshal's own, dice 0-39)")
    out, all_ok = {}, True
    for name in names:
        rows = [r["recipes"][name] for r in table if name in r["recipes"]]
        x = M5.geo(row["x"] for row in rows)
        turned = sum(1 for row in rows if row["turned"])
        ok = x <= D2_X and _of_ten(turned, len(rows)) <= D2_TURNED_OF_TEN
        all_ok = all_ok and ok
        best = max(row["x"] for row in rows)
        print(f"  {name:42} {len(rows):3} battles  x{x:.3f}  best x{best:.3f}  turned {turned} "
              f"({_of_ten(turned, len(rows)):.1f} in 10) - {_mark(ok)}")
        out[name] = {"battles": len(rows), "x": round(x, 4), "turned": turned, "met": ok}
    print(f"  every recipe at most x{D2_X} and at most {D2_TURNED_OF_TEN} in 10 turned - {_mark(all_ok)}")
    return {"recipes": out, "met": all_ok}


def enemy(table: list, rows: list) -> dict:
    skill = skills()
    n = len(table)
    x = M5.geo(r["best_x_own"] for r in table)
    turned = sum(1 for r in table if r["turned"])
    a_ok = x <= D3A_X and _of_ten(turned, n) <= D3A_TURNED_OF_TEN
    print("\nD3 - THE ENEMY")
    print(f"  (a) he plays well: the best hand over his own x{x:.3f} (the mark x{D3A_X}); turned {turned} of {n} "
          f"({_of_ten(turned, n):.1f} in 10; the mark {D3A_TURNED_OF_TEN}) - {_mark(a_ok)}")
    able = [r for r in table if skill.get(r["lead"], 0) >= ABLE]
    poor = [r for r in table if 0 < skill.get(r["lead"], 0) <= POOR]
    left_able = M5.geo(r["best_x_own"] for r in able) if able else 0.0
    left_poor = M5.geo(r["best_x_own"] for r in poor) if poor else 0.0
    b_ok = bool(able and poor) and left_poor >= D3B_X * left_able
    print(f"  (b) the better general plays the field better: able leads (tactical {ABLE}+; {len(able)} battles: "
          f"{sorted({r['lead'] for r in able})}) leave x{left_able:.3f}; poor leads (tactical {POOR}-; {len(poor)} "
          f"battles: {sorted({r['lead'] for r in poor})}) leave x{left_poor:.3f}; the mark: the poor at least "
          f"x{D3B_X} the able - {_mark(b_ok)}")
    # (c) on every kept battle: the attacker's strength a man
    per = collections.defaultdict(list)
    for row in rows:
        lead = M5.lead_of(row["setup"]["attacker"])
        s = skill.get(str(lead.get("name")), 0)
        if s and row["bodies"][0] > 0:
            per["able" if s >= ABLE else ("poor" if s <= POOR else "middle")].append(
                float(row["strength"][0]) / float(row["bodies"][0]))
    mean = {k: sum(v) / len(v) for k, v in per.items() if v}
    c_ok = bool(mean.get("able") and mean.get("poor")) and mean["able"] >= D3C_X * mean["poor"]
    print(f"  (c) the better general's army is worth more: an attacker's strength a man - able "
          f"{mean.get('able', 0):.3f} ({len(per['able'])} battles), middle {mean.get('middle', 0):.3f} "
          f"({len(per['middle'])}), poor {mean.get('poor', 0):.3f} ({len(per['poor'])}); the mark: able at least "
          f"x{D3C_X} poor (it is x{mean.get('able', 0) / max(mean.get('poor', 0), 1e-9):.3f}) - {_mark(c_ok)}")
    by_nature = collections.defaultdict(lambda: [0, 0])
    for r in table:
        by_nature[r["nature"]][0] += r["first_stop"]["sent"]
        by_nature[r["nature"]][1] += r["first_stop"]["reached"]
    share = {k: 100.0 * v[0] / max(1, v[1]) for k, v in by_nature.items()}
    d_ok = ("aggressive" in share and "cautious" in share
            and share["aggressive"] - share["cautious"] >= D3D_POINTS)
    print(f"  (d) his nature shows: sends men in at the first stop - "
          + ", ".join(f"{k} {share[k]:.0f} in 100 ({by_nature[k][0]} of {by_nature[k][1]} fights)"
                      for k in sorted(share))
          + f"; the mark: bold at least {D3D_POINTS} more than careful - {_mark(d_ok)}")
    said = collections.defaultdict(collections.Counter)
    for r in table:
        said[r["nature"]].update(r["first_stop"]["said"])
    for nature in sorted(said):
        print(f"      {nature}: the words at the first stop {dict(said[nature].most_common())}")
    return {"a": {"x": round(x, 4), "turned": turned, "met": a_ok},
            "b": {"able": round(left_able, 4), "poor": round(left_poor, 4), "met": b_ok},
            "c": {"mean": {k: round(v, 4) for k, v in mean.items()}, "met": c_ok},
            "d": {"share": {k: round(v, 1) for k, v in share.items()}, "met": d_ok}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(M5.RUNS))
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--many", type=int, default=24)
    ap.add_argument("--record", default="")
    args = ap.parse_args()
    runs = pathlib.Path(args.runs)
    rows = M5.kept(runs)
    print(f"{len(rows)} battles kept in {runs}")
    france = M5.the_ten(rows, want_france, args.many)
    courts = M5.the_ten(rows, want_courts, args.many)
    work = [(row, side, "france") for row, side in france] + [(row, side, "courts") for row, side in courts]
    print(f"France's battles: {len(france)}; the courts': {len(courts)}")
    began = time.time()
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        table = list(pool.map(one_depth, work))
    faults = M5.Faults()
    for r in table:
        faults.merge(r["faults"])
    ours = [r for r in table if r["who"] == "france"]
    theirs = [r for r in table if r["who"] == "courts"]
    say_battles("FRANCE'S BATTLES", ours)
    say_battles("THE COURTS' BATTLES", theirs)
    out = {"d1": depth(ours), "d1_courts": None, "d2": recipes(ours), "d3": enemy(theirs, rows)}
    print("\n(the same depth reading on the courts' battles, for the record)")
    out["d1_courts"] = depth(theirs)
    print(f"\n{faults.fights} fights read; faults: {dict(faults.count) or 'none'}")
    for line in faults.shown[:10]:
        print("   ", line)
    print(f"{time.time() - began:.0f} s")
    if args.record:
        pathlib.Path(args.record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - the battles read as a game (December 6, 2026): the marks are in "
                     "tools/_funb5_depth.py's docstring, written before the data.",
            "runs": str(runs), "summary": out, "battles": table, "faults": faults.out()}, indent=1),
            encoding="utf-8")
        print(f"written: {args.record}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
