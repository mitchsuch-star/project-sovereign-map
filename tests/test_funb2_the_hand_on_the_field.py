"""Row FUN, Session FUN-B2 — "the order of battle and the hand" (November 28,
2026). `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6; the plan the user
approved in Plan Mode that day; `SYSTEMS_REFERENCE.md` §244.

Before a pitched battle the player orders (50,000 men or more) the battle opens
on the field with a CARD — who commands the left, the centre, the right and the
reserve, filled in as FUN-B1 deploys — and is fought in THREE ROUNDS: after the
third and the sixth hour it stops and he may spend the battle's points. Every
wing, on both sides, is fought by its commander as the man he is.

1. The field's new laws (no world): FUN-B1 untouched with the seams down; who
   commands a part and the pace his nature gives it; the card's seats and the
   plan; the stops and the words; the Guard's blow; the words on the screen.
2. The seams.
3. The road, on a served 1805 board with the field raised: the order answers
   with the card and nothing has happened; everything else waits; the rounds;
   the battle applied is the battle shown; a look ahead leaves no trace;
   calling it off; who gets the hand and who does not; no day on the field.
4. The instruments: the order card's line, the list that waits, the driver.
5. FUNB1-12 (the enemy's attack opens on the field before the list) and the
   homing pin of the hand on the defence (Session FUN-B4).

The suite holds the field DOWN (`tests/conftest.py`, INK_IRON_FIELD=0); every
test here that fights on it raises it for itself. The screen's half is
`tests/test_funb2_the_hand_on_screen.py`.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import random
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands import take_back as TB
from backend.commands.parser import CommandParser
from backend.game_logic import battle_day
from backend.game_logic import battle_field as bf
from backend.game_logic import battle_hand as bh
from backend.game_logic import battle_report
from backend.game_logic import combat as cb
from backend.models.world_state import WorldState
from tests._ledgers import doc_text
from tests.conftest import MarshalFactory
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO
SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"
MAIN = SCRIPTS / "main.gd"


@pytest.fixture(autouse=True)
def _fun_b2s_own_battle(monkeypatch):
    """Row FUN, FUN-B3 (November 29, 2026). This file pins the battle AS FUN-B2
    BUILT IT — the card, the stops, the road — so FUN-B3's rules (a corps comes
    by its road and in its own hour, the one men figure, the gifts …) are held
    DOWN for every test here: with its seams down a battle is FUN-B2's, and
    that is what these 140 tests keep proving. The same promises with the roads
    up are read in `tests/test_funb3_the_roads_to_the_field.py`. FUN-B4's seam
    (the turn's battles wait for the card) is held down here too (November 30,
    2026): its own promises are read in `tests/test_funb4_the_hand_on_the_defence.py`.
    And FUN-B5's (December 5, 2026 — the guns: a gun corps as a battery behind
    its line, "Mass the guns" turning the fire and moving nothing, its price):
    this file pins "Mass the guns" AS FUN-B2 BUILT IT, the guns walking to the
    part named; the guns' own promises are read in `tests/test_funb5_the_guns.py`.
    FUN-B6's seams (December 6-7, 2026 — of the decisive blow, the general
    and Ulm only the gun corps' share and the cover of a retreat stayed; the
    rest was measured, missed its marks and was taken out) are held down here
    too: their own promises are read in `tests/test_funb6_a_further_gun_corps.py`
    and `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb3_seams import FUNB3_SEAMS_DOWN
    from tests._funb4_seams import FUNB4_SEAMS_DOWN
    from tests._funb5_seams import FUNB5_SEAMS_DOWN
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    from tests._oct27_seams import hold_down
    hold_down(monkeypatch, FUNB3_SEAMS_DOWN + FUNB4_SEAMS_DOWN + FUNB5_SEAMS_DOWN + FUNB6_SEAMS_DOWN)


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, sovereign=False,
         late=False, rout_at=25):
    return {"name": name, "nation": "France", "men": men, "arm": arm, "nature": nature,
            "nature_shown": "", "morale": morale, "rout_at": rout_at, "lead": lead,
            "sovereign": sovereign, "late": late}


def _setup(attacker, defender, hand=None, terrain="plains", region="Swabia", hours=8):
    setup = {"hours": hours, "block_men": 8000, "region": region, "terrain": terrain,
             "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
    if hand is not None:
        setup["hand"] = copy.deepcopy(hand)
    return setup


def _fight(attacker, defender, strength, price=(1.0, 1.0), seed=1, routs=(None, None), hand=None, **kw):
    setup = _setup(attacker, defender, hand=hand, **kw)
    bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
    return bf.fight(setup, bodies, strength, price, rng=random.Random(seed), routs=routs)


def _hand(points=2, foe=2, **mine):
    """A hand a side: the attacker's (the player's) with `mine`."""
    return {"attacker": dict({"points": points}, **mine), "defender": {"points": foe}}


def _head(fought, hours):
    return json.dumps(fought["record"]["timeline"][:hours], sort_keys=True)


# Ney leads in the centre, Davout stands on the right, Lannes on the left; the
# horse and the Guard are held back (FUN-B1's deployment).
ULM_A = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
         _row("Lannes", 10800, nature="aggressive"), _row("Murat", 13200, arm="cavalry"),
         _row("Napoleon", 6000, sovereign=True)]
ULM_D = [_row("Mack", 52000, lead=True, nature="literal", morale=70)]
TWO_D = [_row("Mack", 30000, lead=True, nature="literal", morale=70),
         _row("Jellacic", 22000, nature="cautious", morale=70)]
LEVEL = (70000.0, 64000.0)


# ═══════════════════════════════════════════════════════════════════════
# 1. The field's new laws
# ═══════════════════════════════════════════════════════════════════════

class TestFunB1IsUntouched:
    """With the session's two seams down and no hand, the field is FUN-B1's —
    held to its module AS COMMITTED (`tools/_funb2_fingerprint.py`)."""

    def test_with_both_seams_down_every_recorded_fight_is_fun_b1s(self, monkeypatch):
        sys.path.insert(0, str(REPO / "tools"))
        import _funb2_fingerprint as FP
        kept = json.loads(FP.RECORD.read_text(encoding="utf-8"))
        assert kept["commit"] == "78c65219" and len(kept["fights"]) == 36
        gave = {row["gave_way"] for row in kept["fights"].values()}
        assert gave == {"attacker", "defender", ""}          # armies that ran, and days that held
        monkeypatch.setattr(bf, "a_wing_fights_by_its_nature", lambda: False)
        monkeypatch.setattr(bf, "the_hand_is_given", lambda: False)
        now = FP.fight_all(bf)
        assert now == kept["fights"]

    def test_where_no_nature_is_at_work_the_pace_is_one(self, monkeypatch):
        """Law 8's own reduction: commanders of no nature and no plan wish every
        part the same pace — the day is the seam-down day, record for record."""
        plain_a = [dict(r, nature="") for r in ULM_A]
        plain_d = [dict(r, nature="") for r in TWO_D]
        up = _fight(plain_a, plain_d, LEVEL, seed=4)
        monkeypatch.setattr(bf, "a_wing_fights_by_its_nature", lambda: False)
        down = _fight(plain_a, plain_d, LEVEL, seed=4)
        assert up == down
        assert all(does == "even" for hour in up["record"]["timeline"]
                   for side in bf.SIDES for _who, does in hour["wings"][side].values())

    def test_a_battle_with_no_hand_keeps_no_hand_on_its_record(self):
        fought = _fight(ULM_A, ULM_D, LEVEL, seed=2)
        assert "hand" not in fought["record"]
        assert fought["halted"] == 0 and fought["guard"] == [0, 0]


class TestEachWingIsFoughtByItsCommander:
    """Law 8: a bold man presses, a careful one holds until he has the odds,
    a man who goes to the letter does what the plan says — both sides."""

    def test_a_bold_man_presses_a_careful_man_holds_a_literal_man_waits_for_the_plan(self):
        a = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
             _row("Lannes", 10800, nature="literal"), _row("Murat", 9000, arm="cavalry")]
        fought = _fight(a, ULM_D, (60000.0, 64000.0), seed=1)
        first = fought["record"]["timeline"][0]["wings"]
        assert first["attacker"] == {"centre": ["Ney", "press"], "right": ["Davout", "hold"],
                                     "left": ["Lannes", "even"]}
        assert set(does for _who, does in first["defender"].values()) == {"even"}   # Mack: to the letter, no plan

    def test_a_careful_man_goes_forward_once_he_has_the_odds(self):
        a = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
             _row("Lannes", 10800, nature="literal"), _row("Murat", 9000, arm="cavalry")]
        fought = _fight(a, ULM_D, (160000.0, 40000.0), seed=1)
        assert fought["record"]["timeline"][0]["wings"]["attacker"]["right"] == ["Davout", "even"]
        assert bf.CAREFUL_ODDS == 1.25

    def test_the_plan_tells_a_literal_man_what_to_do(self):
        a = [_row("Soult", 24000, lead=True, nature="literal"), _row("Marmont", 15600, nature="literal"),
             _row("Mortier", 10800, nature="literal"), _row("Kellermann", 9000, arm="cavalry")]
        attack = _fight(a, ULM_D, LEVEL, seed=1, hand=_hand(points=0, foe=0, weight="right", mode="attack"))
        wings = attack["record"]["timeline"][0]["wings"]["attacker"]
        assert wings["right"][1] == "press" and wings["centre"][1] == "even" and wings["left"][1] == "even"
        receive = _fight(a, ULM_D, LEVEL, seed=1, hand=_hand(points=0, foe=0, weight="right", mode="receive"))
        assert {does for _who, does in receive["record"]["timeline"][0]["wings"]["attacker"].values()} == {"hold"}

    def test_the_pace_moves_where_a_sides_losses_fall_never_how_many(self, monkeypatch):
        """Law 8 to the letter (and law 3): with every nature at work each
        side's losses of the day are what they are at one pace — to the man —
        and they fall elsewhere: more where the bold man presses. (The same
        men, the same natures, the pace's seam up and down: the lead feeds his
        reserve the same way in both.)"""
        monkeypatch.setattr(bf, "TILT", 0.0)
        a = [_row("Ney", 24000, lead=True, nature="aggressive", morale=100),
             _row("Davout", 16000, nature="cautious", morale=100),
             _row("Lannes", 16000, nature="literal", morale=100),
             _row("Murat", 8000, arm="cavalry", morale=100)]
        d = [_row("Mack", 56000, lead=True, nature="literal", morale=100)]
        natured = _fight(a, d, (56000.0, 56000.0), seed=3)
        monkeypatch.setattr(bf, "a_wing_fights_by_its_nature", lambda: False)
        plain = _fight(a, d, (56000.0, 56000.0), seed=3)
        assert not any(e["t"] in ("break", "carry") for h in natured["record"]["timeline"] for e in h["events"])
        for side in bf.SIDES:
            assert abs(natured[side] - plain[side]) <= 2, side
        assert natured["split"]["attacker"]["Ney"] > plain["split"]["attacker"]["Ney"] * 1.05
        assert natured["split"]["attacker"]["Davout"] < plain["split"]["attacker"]["Davout"] * 0.95

    def test_the_figures(self):
        assert (bf.PRESS, bf.HOLD, bf.BACK, bf.TOLD_HOURS, bf.POSTURE_STEP) == (1.3, 0.75, 0.5, 3, 8)

    def test_the_commander_of_a_part_is_the_corps_with_the_most_men_there(self):
        field = bf._Field(_setup(ULM_A, ULM_D), (69600, 52000), LEVEL, (1.0, 1.0), random.Random(1),
                          (None, None))
        assert field._commander(0, "centre")["name"] == "Ney"
        assert field._commander(0, "right")["name"] == "Davout"
        assert field._commander(0, "left")["name"] == "Lannes"
        assert field._commander(1, "centre")["name"] == "Mack"
        assert field.dawn_command[(0, "right")] == "Davout"


class TestTheCard:
    """Law 9: the seats — the corps exchange the places the army was deployed
    in — and the plan."""

    def _seats(self, fought):
        return {c["name"]: c["seat"] for c in fought["record"]["sides"]["attacker"]["corps"]}

    def test_the_card_is_filled_in_as_fun_b1_deploys(self):
        fought = _fight(ULM_A, ULM_D, LEVEL, seed=1, hand=_hand())
        assert self._seats(fought) == {"Ney": "centre", "Davout": "right", "Lannes": "left",
                                       "Murat": "reserve", "Napoleon": "reserve"}

    def test_a_card_left_as_filled_in_changes_nothing(self):
        plain = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand())
        seats = self._seats(plain)
        again = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats=seats))
        assert again == plain

    def test_a_corps_goes_where_the_card_puts_it(self):
        swapped = _fight(ULM_A, ULM_D, LEVEL, seed=5,
                         hand=_hand(seats={"Davout": "left", "Lannes": "right"}))
        assert self._seats(swapped) == {"Ney": "centre", "Davout": "left", "Lannes": "right",
                                        "Murat": "reserve", "Napoleon": "reserve"}
        rec = swapped["record"]
        for corps in rec["sides"]["attacker"]["corps"]:
            if corps["name"] == "Davout":
                assert {rec["blocks"][b]["at"] for b in corps["blocks"]} == {"left"}

    def test_a_corps_named_alone_changes_places_with_the_one_that_held_it(self):
        fought = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Davout": "left"}))
        seats = self._seats(fought)
        assert seats["Davout"] == "left" and seats["Lannes"] == "right"      # he takes the place Davout leaves

    def test_two_named_to_one_part_the_first_holds_it(self):
        fought = _fight(ULM_A, ULM_D, LEVEL, seed=5,
                        hand=_hand(seats={"Davout": "centre", "Lannes": "centre", "Ney": "left"}))
        seats = self._seats(fought)
        assert seats == {"Ney": "left", "Lannes": "centre", "Davout": "right", "Murat": "reserve",
                         "Napoleon": "reserve"}

    def test_the_horse_can_change_places_with_a_corps_of_the_line_and_the_guard_cannot(self):
        fought = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Murat": "left"}))
        seats = self._seats(fought)
        assert seats["Murat"] == "left" and seats["Lannes"] == "reserve"
        plain = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand())
        guard = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Napoleon": "left"}))
        assert guard == plain                              # the Guard stays held back: the card is as filled in
        swapped = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Lannes": "reserve"}))
        assert self._seats(swapped)["Murat"] == "left"     # ... and it is never the one who changes places

    def test_every_way_of_exchanging_the_places_is_what_the_field_lays(self):
        """The card's whole room: each of the 24 ways of giving the four
        deployed seats to the four corps that are not the Guard."""
        import itertools
        names = ["Ney", "Davout", "Lannes", "Murat"]
        seen = set()
        for perm in itertools.permutations(["centre", "right", "left", "reserve"]):
            card = dict(zip(names, perm))
            fought = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats=card))
            seats = self._seats(fought)
            assert {n: seats[n] for n in names} == card, card
            assert seats["Napoleon"] == "reserve"
            seen.add(tuple(sorted(seats.items())))
        assert len(seen) == 24

    def test_no_card_empties_a_part_enlarges_the_reserve_or_puts_the_guard_in_the_line(self):
        """The three seatings the measure's first round found to be a free win
        (rule 3: x1.13 against x1.075). Whatever the card names, the places
        stay the ones the army was deployed in."""
        rng = random.Random(7)
        places = ["left", "centre", "right", "reserve", "the moon"]
        names = ["Ney", "Davout", "Lannes", "Murat", "Napoleon", "Nobody"]
        for _ in range(60):
            card = {name: rng.choice(places) for name in rng.sample(names, rng.randint(1, 6))}
            fought = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats=card))
            seats = self._seats(fought)
            assert sorted(seats.values()) == ["centre", "left", "reserve", "reserve", "right"], card
            assert seats["Napoleon"] == "reserve", card
        everyone_back = _fight(ULM_A, ULM_D, LEVEL, seed=5,
                               hand=_hand(seats={name: "reserve" for name in ("Ney", "Davout", "Lannes")}))
        seats = self._seats(everyone_back)
        assert sorted(seats.values()) == ["centre", "left", "reserve", "reserve", "right"]
        assert seats["Murat"] == "centre" and seats["Ney"] == "reserve"      # one changed places; the line stands

    def test_a_seat_the_field_does_not_know_is_no_seat(self):
        plain = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand())
        odd = _fight(ULM_A, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Davout": "the moon", "Nobody": "left"}))
        assert odd == plain

    def test_a_corps_that_comes_late_goes_in_where_the_card_sends_it(self):
        a = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
             _row("Lannes", 10800, nature="aggressive"), _row("Bernadotte", 14000, late=True)]
        fought = _fight(a, ULM_D, LEVEL, seed=5, hand=_hand(seats={"Bernadotte": "left"}, leave=1))
        arrive = [e for h in fought["record"]["timeline"] for e in h["events"] if e["t"] == "arrive"]
        assert arrive and arrive[0]["corps"] == "Bernadotte" and arrive[0]["part"] == "left"
        late = next(c for c in fought["record"]["sides"]["attacker"]["corps"] if c["name"] == "Bernadotte")
        assert late["late"] == bf.LATE_HOUR and late["seat"] == "left"

    def test_the_plan_sends_the_reserve_where_the_weight_is_set(self):
        """Attack: from the second hour, a block each hour, to that wing."""
        a = [_row("Ney", 24000, lead=True, nature="cautious"), _row("Davout", 15600, nature="cautious"),
             _row("Lannes", 14000, nature="cautious"), _row("Oudinot", 12000, nature="literal")]
        fought = _fight(a, ULM_D, LEVEL, seed=5, hand=_hand(points=0, foe=0, weight="left", mode="attack"))
        commits = [(h["hour"], e["part"]) for h in fought["record"]["timeline"] for e in h["events"]
                   if e["t"] == "commit" and e["side"] == "attacker"]
        assert commits[:2] == [(2, "left"), (3, "left")]
        none = _fight(a, ULM_D, LEVEL, seed=5, hand=_hand(points=0, foe=0))
        first = [(h["hour"], e["part"]) for h in none["record"]["timeline"] for e in h["events"]
                 if e["t"] == "commit" and e["side"] == "attacker"]
        assert not first or first[0][0] >= 4            # a careful lead, left to it, feeds late


class TestTheStops:
    """Laws 9 and 11: three rounds; the day waits at a stop until it is closed;
    the hours a player has watched are the hours of the battle applied."""

    ASK = {"ask": True}

    def _first(self, seed=3, points=3, **mine):
        return _fight(ULM_A, TWO_D, LEVEL, seed=seed, hand=_hand(points=points, **dict(self.ASK, **mine)))

    def test_three_rounds(self):
        assert bf.stops_of(8) == [3, 6]
        assert bf.stops_of(12) == [4, 9]

    def test_a_card_still_being_set_lays_the_field_and_fights_nothing(self):
        fought = self._first(card=True)
        rec = fought["record"]
        assert rec["timeline"] == [] and rec["ended"] == 0 and fought["attacker"] == 0 == fought["defender"]
        assert rec["hand"]["at_card"] == 1 and rec["hand"]["asks"] == "attacker"
        assert rec["hand"]["points"] == {"attacker": [3, 3], "defender": [2, 2]}
        assert rec["hand"]["stops"] == [3, 6]

    def test_a_day_that_asks_waits_at_the_first_stop(self):
        fought = self._first()
        rec = fought["record"]
        assert fought["halted"] == 3 and rec["hand"]["halted"] == 3
        assert [h["hour"] for h in rec["timeline"]] == [1, 2, 3]
        offer = rec["hand"]["offer"]
        assert {o["word"] for o in offer} == {"reserve", "guard", "horse", "guns", "hold", "back",
                                              "break_off", "stand", "leave"}
        assert all(isinstance(o["does"], str) and o["does"].endswith(".") for o in offer)
        # the field as it stands at the stop: every block, and every contested wing
        assert set(rec["hand"]["now"]["blocks"]) == set(rec["blocks"])
        assert set(rec["hand"]["now"]["wings"]["attacker"]) == {"left", "centre", "right"}

    def test_a_word_is_said_at_once_and_the_stop_still_waits(self):
        first = self._first()
        again = self._first(words=[[1, "horse", "left"]])
        rec = again["record"]
        assert again["halted"] == 3 and _head(again, 3) == _head(first, 3) and len(rec["timeline"]) == 3
        assert rec["hand"]["points"]["attacker"] == [2, 3]
        said = rec["hand"]["said"]
        assert [(w["word"], w["part"], w["yours"], w["hour"]) for w in said] == [("horse", "left", 1, 3)]
        last = rec["timeline"][-1]["blocks"]
        moved = {b: now[2] for b, now in rec["hand"]["now"]["blocks"].items() if now[2] != last[b][2]}
        murat = next(c for c in rec["sides"]["attacker"]["corps"] if c["name"] == "Murat")
        assert moved == {b: "left" for b in murat["blocks"]}
        # ... and what may be said next is as the field now stands
        horse = [o for o in rec["hand"]["offer"] if o["word"] == "horse"]
        assert horse and not any(o["ok"] for o in horse)
        assert {o["why"] for o in horse} == {"No horse is held back."}

    def test_go_on_closes_the_stop_and_the_day_waits_at_the_next(self):
        on = self._first(words=[[1, "stand", ""]])
        assert on["halted"] == 6 and [h["hour"] for h in on["record"]["timeline"]] == [1, 2, 3, 4, 5, 6]
        end = self._first(words=[[1, "stand", ""], [2, "stand", ""]])
        assert end["halted"] == 0 and end["record"]["ended"] == 8

    @pytest.mark.parametrize("seed", [1, 2, 3, 5, 8, 13])
    def test_the_hours_watched_are_the_hours_of_the_battle_applied(self, seed):
        """Law 11, every way a stop is answered: a word, go on, the rest left
        to the lead, the attack broken off, the run that is applied."""
        first = self._first(seed)
        if not first["halted"]:
            pytest.skip("the day ended before its first stop")
        one = _head(first, 3)
        word = next((o["word"], o["part"]) for o in first["record"]["hand"]["offer"]
                    if o["ok"] and o["word"] in ("horse", "reserve", "hold"))
        roads = {
            "a word": [list((1,) + word)],
            "go on": [[1, "stand", ""]],
            "a word, then on": [list((1,) + word), [1, "stand", ""]],
            "broken off": [[1, "break_off", ""]],
        }
        for name, words in roads.items():
            assert _head(self._first(seed, words=words), 3) == one, name
        assert _head(self._first(seed, leave=2), 3) == one, "left at the first stop"
        assert _head(self._first(seed, words=[list((1,) + word)], final=True), 3) == one, "applied"
        on = self._first(seed, words=[list((1,) + word), [1, "stand", ""]])
        if on["halted"]:
            six = _head(on, 6)
            closed = [list((1,) + word), [1, "stand", ""]]
            assert _head(self._first(seed, words=closed + [[2, "stand", ""]]), 6) == six
            assert _head(self._first(seed, words=closed, leave=3), 6) == six, "left at the second stop"
            assert _head(self._first(seed, words=closed, final=True), 6) == six

    def test_a_day_left_at_a_stop_is_his_to_that_hour_and_the_leads_after(self):
        """What the count is for: left at the FIRST stop (`leave` 2) the three
        hours he watched stand; left from the card (`leave` 1) the lead
        commands from the first hour — and feeds the reserve his own way."""
        first = self._first(seed=3)
        at_stop = self._first(seed=3, leave=2)
        from_card = self._first(seed=3, leave=1)
        assert _head(at_stop, 3) == _head(first, 3) and at_stop["halted"] == 0
        assert _head(from_card, 3) != _head(first, 3) and from_card["halted"] == 0
        early = [e for h in from_card["record"]["timeline"][:3] for e in h["events"]
                 if e["t"] == "commit" and e["side"] == "attacker"]
        assert early                                      # Ney, a bold man, sends men in by the third hour
        held = [e for h in first["record"]["timeline"] for e in h["events"]
                if e["t"] == "commit" and e["side"] == "attacker"]
        assert held == []                                 # ... the player's reserve waited for his word

    def test_the_run_that_is_applied_never_waits(self):
        applied = self._first(final=True)
        assert applied["halted"] == 0 and applied["record"]["ended"] == 8
        assert applied["record"]["hand"]["halted"] == 0 and "offer" not in applied["record"]["hand"]

    def test_the_applied_run_is_the_last_look(self):
        words = [[1, "horse", "left"], [1, "stand", ""], [2, "stand", ""]]
        look = self._first(words=words)
        applied = self._first(words=words, final=True)
        assert look == applied

    def test_where_the_player_commands_the_guard_moves_at_his_word_alone(self):
        day = self._first(words=[[1, "stand", ""], [2, "stand", ""]])
        rec = day["record"]
        guard = next(c for c in rec["sides"]["attacker"]["corps"] if c["name"] == "Napoleon")
        for hour in rec["timeline"]:
            assert {hour["blocks"][b][2] for b in guard["blocks"]} == {"reserve"}, hour["hour"]
        sent = self._first(words=[[1, "guard", "centre"], [1, "stand", ""], [2, "stand", ""]])
        at = {sent["record"]["timeline"][3]["blocks"][b][2] for b in guard["blocks"]}
        assert at == {"centre"}

    def test_his_reserve_waits_for_his_word_until_the_last_stop_then_the_lead_brings_it_in(self):
        day = self._first(words=[[1, "stand", ""], [2, "stand", ""]])
        commits = [h["hour"] for h in day["record"]["timeline"] for e in h["events"]
                   if e["t"] == "commit" and e["side"] == "attacker"]
        assert commits and min(commits) >= 7
        assert not any(e.get("guard") for h in day["record"]["timeline"] for e in h["events"]
                       if e["t"] == "commit" and e["side"] == "attacker")

    def test_a_word_costs_what_the_old_table_priced_it(self):
        assert bf.WORD_PRICES == {"reserve": 1, "guard": 2, "guns": 1, "horse": 1, "hold": 1, "back": 1,
                                  "break_off": 0, "stand": 0}
        assert battle_day.PRICES["guard"] == 2
        spent = self._first(points=3, words=[[1, "guard", "centre"], [1, "horse", "left"]])
        assert spent["record"]["hand"]["points"]["attacker"] == [0, 3]

    def test_what_cannot_be_said_says_why_in_plain_words(self):
        poor = self._first(points=1)
        guard = [o for o in poor["record"]["hand"]["offer"] if o["word"] == "guard"]
        assert {o["why"] for o in guard} == {"That asks 2 points; 1 is left."}
        spent = self._first(points=1, words=[[1, "horse", "left"]])
        whys = {o["word"]: o["why"] for o in spent["record"]["hand"]["offer"] if o["part"] in ("", "left")}
        assert whys["hold"] == "The battle's points are spent."
        assert whys["break_off"] == "" and whys["stand"] == "" and whys["leave"] == ""
        rich = self._first(points=3)
        whys = {(o["word"], o["part"]): o["why"] for o in rich["record"]["hand"]["offer"]}
        # FUNB2-26: the horse and the Guard stand held back on the screen - the reason says so
        assert whys[("reserve", "left")] == "Only the horse and the Guard are held back: each goes in at its own word."
        assert whys[("guns", "centre")] == "There are no guns on this field."
        gone = self._first(points=5, words=[[1, "guard", "centre"]])
        whys = {(o["word"], o["part"]): o["why"] for o in gone["record"]["hand"]["offer"]}
        assert whys[("guard", "left")] == "The Guard is already in."
        assert whys[("reserve", "left")] == "Only the horse is held back: it goes in at its own word."
        both = self._first(points=5, words=[[1, "guard", "centre"], [1, "horse", "left"]])
        whys = {(o["word"], o["part"]): o["why"] for o in both["record"]["hand"]["offer"]}
        assert whys[("reserve", "left")] == "No reserve is left to send."

    def test_a_word_that_cannot_be_given_is_not_said_and_costs_nothing(self):
        day = self._first(points=3, words=[[1, "reserve", "left"], [1, "stand", ""], [2, "stand", ""]])
        assert day["record"]["hand"]["points"]["attacker"] == [3, 3]
        assert [w["word"] for w in day["record"]["hand"]["said"] if w["side"] == "attacker"] == ["stand", "stand"]

    def test_a_wing_told_to_hold_holds_and_a_bold_man_only_for_three_hours(self):
        told = self._first(words=[[1, "hold", "centre"], [1, "stand", ""], [2, "stand", ""]], final=True)
        centre = [h["wings"]["attacker"].get("centre", ["", ""])[1] for h in told["record"]["timeline"]]
        assert centre[:3] == ["press", "press", "press"]          # Ney, as the man he is
        assert centre[3:6] == ["hold", "hold", "hold"]            # told: hours four to six
        assert centre[6] == "press"                               # ... and he will be held no longer
        lapse = [e for e in told["record"]["timeline"][6]["events"] if e["t"] == "lapse"]
        assert lapse and lapse[0]["corps"] == "Ney"
        # a careful man keeps the word all day
        kept = self._first(words=[[1, "back", "right"], [1, "stand", ""], [2, "stand", ""]], final=True)
        right = [h["wings"]["attacker"].get("right", ["", ""])[1] for h in kept["record"]["timeline"]]
        assert right[3:] == ["back"] * (len(right) - 3)

    def test_a_wing_that_gives_ground_yields_it(self, monkeypatch):
        monkeypatch.setattr(bf, "TILT", 0.0)
        plain = self._first(words=[[1, "stand", ""], [2, "stand", ""]], final=True)
        back = self._first(words=[[1, "back", "right"], [1, "stand", ""], [2, "stand", ""]], final=True)
        assert back["record"]["timeline"][3]["push"]["right"] <= plain["record"]["timeline"][3]["push"]["right"] - 4

    def test_breaking_off_ends_the_day_with_the_losses_so_far(self):
        first = self._first()
        off = self._first(words=[[1, "break_off", ""]])
        rec = off["record"]
        assert off["halted"] == 0 and rec["ended"] == 3 and rec["gave_way"] == ""
        assert rec["hand"]["broke_off"] == "attacker"
        assert _head(off, 3) == _head(first, 3)
        assert (off["attacker"], off["defender"]) == (first["attacker"], first["defender"])
        assert rec["why"] == "You broke off the attack after the third hour; neither army had left the field."

    def test_only_the_attacker_breaks_off(self):
        field = bf._Field(_setup(ULM_A, TWO_D, hand=_hand()), (69600, 52000), LEVEL, (1.0, 1.0),
                          random.Random(1), (None, None))
        assert field.cannot(1, "break_off") == "Only the attacker can break off."
        assert field.cannot(0, "break_off") == ""
        assert field.cannot(0, "charge") == "No such word."
        assert field.cannot(0, "hold", "the moon") == "Name the part of the field."

    def test_a_commander_left_to_it_gives_his_words_as_the_man_he_is_and_so_does_the_enemy(self):
        """Golden rule 5: the same rule, both sides. Ney, a bold man, sends in
        the Guard at the last stop; a careful enemy with men held back sends
        them where his line is hurt."""
        careful_d = [_row("Kutuzov", 26000, lead=True, nature="cautious", morale=85),
                     _row("Dokhturov", 14000, nature="literal", morale=85),
                     _row("Langeron", 12000, nature="literal", morale=85),
                     _row("Miloradovich", 10000, nature="cautious", morale=85)]
        said = []
        for seed in range(1, 9):
            day = _fight(ULM_A, careful_d, LEVEL, seed=seed, hand=_hand(points=2, foe=2, leave=1, ask=True))
            said += [(w["side"], w["word"], w["yours"], w["hour"]) for w in day["record"]["hand"]["said"]]
        ours = [(word, hour) for side, word, _y, hour in said if side == "attacker"]
        his = [(word, hour) for side, word, _y, hour in said if side == "defender"]
        assert ("guard", 6) in ours and {word for word, _h in ours} <= {"guard", "horse", "reserve"}
        assert his and {word for word, _h in his} <= {"reserve", "back", "guard"}
        assert all(yours == 0 for _s, _w, yours, _h in said)    # nobody's word here is the player's

    def test_where_a_commander_holds_the_points_his_guard_goes_in_at_his_word_only(self):
        """Never as one more block of the reserve — the same rule, both sides.
        (With no point held — a battle under the key bar — it is FUN-B1's: fed
        late, as a block.)"""
        with_points = _fight(ULM_A, TWO_D, LEVEL, seed=3, hand=_hand(points=2, foe=2))
        fed = [e for h in with_points["record"]["timeline"] for e in h["events"]
               if e["t"] == "commit" and e.get("guard")]
        assert fed == []
        words = [(w["word"], w["hour"]) for w in with_points["record"]["hand"]["said"] if w["side"] == "attacker"]
        assert ("guard", 6) in words and with_points["guard"][0] == 7
        without = _fight(ULM_A, TWO_D, LEVEL, seed=3)
        fed = [h["hour"] for h in without["record"]["timeline"] for e in h["events"]
               if e["t"] == "commit" and e.get("guard")]
        assert fed and without["guard"] == [0, 0]                # in as a block, and no blow struck

    def test_a_guard_that_never_went_in_strikes_no_blow(self):
        """The word given, then the attack broken off at the same stop: the
        day ends before the Guard's hour, and the resolver is told so."""
        day = _fight(ULM_A, TWO_D, LEVEL, seed=3,
                     hand=_hand(points=3, ask=True, words=[[1, "guard", "centre"], [1, "break_off", ""]]))
        assert day["record"]["ended"] == 3 and day["guard"] == [0, 0]
        assert day["record"]["hand"]["guard"]["attacker"] == 4       # what he said is still on the record

    def test_a_side_with_no_point_says_nothing(self):
        day = _fight(ULM_A, TWO_D, LEVEL, seed=3, hand=_hand(points=0, foe=0))
        assert "hand" not in day["record"]


class TestTheGuardsBlow:
    """Law 10: the game's own figure, read by the morale law from its hour."""

    def test_the_morale_law_is_asked_with_the_blow_from_the_hour_the_guard_goes_in(self):
        asked = []

        def law(own, his, lift=0):
            asked.append(int(lift))
            return False

        day = _fight(ULM_A, TWO_D, LEVEL, seed=3, routs=(None, law),
                     hand=_hand(points=3, ask=True, final=True,
                                words=[[1, "guard", "centre"], [1, "stand", ""], [2, "stand", ""]]))
        assert day["guard"] == [4, 0]                         # said after the third hour: in from the fourth
        assert asked[:3] == [0, 0, 0]
        assert set(asked[3:]) == {-battle_day.GUARD_SHOCK} and battle_day.GUARD_SHOCK == 10
        assert bf.guard_shock() == 10

    def test_with_the_guards_numbers_off_the_blow_is_nothing(self, monkeypatch):
        monkeypatch.setattr(battle_day, "the_guards_numbers_bite", lambda: False)
        assert bf.guard_shock() == 0

    def test_a_law_that_takes_no_lift_is_still_asked(self):
        day = _fight(ULM_A, TWO_D, LEVEL, seed=3, routs=(None, lambda own, his: False),
                     hand=_hand(points=3, ask=True, final=True, words=[[1, "guard", "centre"]]))
        assert day["guard"] == [4, 0] and day["record"]["gave_way"] == ""

    def test_the_resolver_writes_the_blow_once_on_the_lead_it_fell_on(self, monkeypatch):
        def pair():
            a = MarshalFactory.infantry(name="Ney", location="Swabia", strength=30000, nation="France")
            d = MarshalFactory.infantry(name="Mack", location="Swabia", strength=30000, nation="Austria")
            a.morale = d.morale = 90
            return a, d

        ends = {}
        for went_in in ([0, 0], [4, 0], [0, 5]):
            a, d = pair()
            monkeypatch.setattr(bf, "fight", lambda setup, *args, _g=went_in, **kw:
                                {"attacker": 3000, "defender": 3000, "guard": list(_g)})
            with _quiet():
                cb.CombatResolver().resolve_battle(a, d, rng=random.Random(1), field={})
            ends[tuple(went_in)] = (a.morale, d.morale)
        plain = ends[(0, 0)]
        assert ends[(4, 0)] == (plain[0], plain[1] - 10)       # our Guard: his lead loses heart
        assert ends[(0, 5)] == (plain[0] - 10, plain[1])       # his Guard: ours does

    def test_the_morale_law_takes_the_lift(self):
        a = MarshalFactory.infantry(name="Ney", location="Swabia", strength=30000, nation="France")
        a.morale = 40
        assert cb.would_rout(a, 4000, 4000, 30000, False) is cb.would_rout(a, 4000, 4000, 30000, False, 0)
        for lift in (-10, 0):
            a.morale = 40
            asked = cb.would_rout(a, 4000, 4000, 30000, False, lift)
            a.morale = 40 + lift
            assert asked is cb.would_rout(a, 4000, 4000, 30000, False)

    def test_a_guard_thrown_back_costs_its_own_side_heart(self):
        """NP-D1's second write, by `battle_day`'s own rule and number."""
        from backend.commands.combat_executor import CombatExecutor

        def corps(name, strength=20000):
            m = MarshalFactory.infantry(name=name, location="Swabia", strength=strength, nation="France")
            m.morale = 80
            return m

        lead, wing, gone, foe = corps("Ney"), corps("Davout"), corps("Lannes", 0), corps("Mack")

        class Ctx:
            marshal, enemy_marshal = lead, foe
            atk_participants, def_participants = [lead, wing, gone], [foe]
            field_setup = {"fought": {"guard": [4, 0]}}
            battle_result = {"outcome": "defender_victory", "attacker": {}, "defender": {}}

        CombatExecutor._field_guard_recoil(Ctx)
        assert (lead.morale, wing.morale, gone.morale, foe.morale) == (70, 70, 80, 80)
        Ctx.battle_result = {"outcome": "attacker_victory", "attacker": {}, "defender": {}}
        CombatExecutor._field_guard_recoil(Ctx)
        assert (lead.morale, wing.morale) == (70, 70)             # it was not thrown back: nothing
        Ctx.field_setup = {"fought": {"guard": [0, 0]}}
        Ctx.battle_result = {"outcome": "defender_victory", "attacker": {}, "defender": {}}
        CombatExecutor._field_guard_recoil(Ctx)
        assert (lead.morale, wing.morale) == (70, 70)             # no Guard went in: nothing
        assert battle_day.GUARD_RECOIL == 10


class TestTheFieldsNewWords:
    """Golden rule 11: every new line in everyday words, true of the record."""

    STRONG = (114000.0, 62000.0)          # three to two: wings are taken, armies give way

    @staticmethod
    def _law(morale, body):
        """A morale law of the resolver's shape (as `tools/_funb2_fingerprint.py`)."""
        def rout(own, his, lift=0):
            own, his = float(own), float(his)
            if his > own * 1.5:
                return False
            return morale + lift - 400.0 * own / body - (10.0 if own > his * 1.5 else 0.0) <= 25
        return rout

    _KEPT: list = []

    def _days(self):
        """A spread of days fought with the player's hand: level and lopsided,
        with no morale law (wings are taken, armies hold till night), a law
        that sends Mack off, and one that lets him stand long."""
        if self._KEPT:
            return self._KEPT
        laws = ((None, None), (self._law(90, 69600), self._law(95, 52000)),
                (self._law(90, 69600), self._law(120, 52000)))
        for strength in (LEVEL, self.STRONG, (90000.0, 62000.0)):
            for routs in laws:
                for seed in range(1, 7):
                    for words in ([[1, "stand", ""], [2, "stand", ""]],
                                  [[1, "horse", "left"], [1, "stand", ""], [2, "guard", "centre"],
                                   [2, "stand", ""]],
                                  [[1, "hold", "centre"], [1, "back", "right"], [1, "stand", ""],
                                   [2, "stand", ""]]):
                        self._KEPT.append(_fight(
                            ULM_A, TWO_D, strength, seed=seed, routs=routs,
                            hand=_hand(points=3, ask=True, final=True, words=words))["record"])
        return self._KEPT

    def test_a_word_given_is_said_in_the_hour_after_it_as_the_players_own(self):
        day = _fight(ULM_A, TWO_D, LEVEL, seed=3,
                     hand=_hand(points=3, ask=True, final=True,
                                words=[[1, "guard", "centre"], [1, "stand", ""], [2, "stand", ""]]))
        assert day["record"]["timeline"][3]["said"] == "You send in the Guard at the centre."
        events = [e for e in day["record"]["timeline"][3]["events"] if e["t"] == "word"]
        assert [(e["word"], e["part"], e["yours"]) for e in events] == [("guard", "centre", 1)]

    def test_the_word_lines(self):
        def line(word, part, yours, corps="Davout"):
            return bf._word_line({"word": word, "part": part, "yours": yours}, 0, "Ney", corps)

        assert line("reserve", "left", 1) == "You send the reserve in on the left."
        assert line("reserve", "left", 0) == "Ney sends his reserve in on the left."
        assert line("guard", "centre", 0) == "Ney sends in the Guard at the centre."
        assert line("guns", "right", 1) == "You mass the guns on the right."
        assert line("horse", "right", 1) == "You loose the horse on the right."
        assert line("hold", "right", 1) == "You tell Davout to hold on the right."
        assert line("back", "right", 1) == "You tell Davout to give ground on the right."
        assert line("hold", "centre", 0, corps="Ney") == "Ney holds at the centre."
        assert line("back", "right", 0) == "Ney has Davout give ground on the right."
        assert line("break_off", "", 1) == "You break off the attack."
        assert line("stand", "", 1) == ""

    def test_who_presses_and_who_holds_is_said_once_each_in_a_quiet_hour(self):
        lines = [h["said"] for rec in self._days() for h in rec["timeline"]]
        text = "\n".join(lines)
        assert "Ney's centre presses." in text
        assert re.search(r"\w+ (presses|holds|gives ground) (on|in) \w+'s (left|right|centre)\.", text)
        for rec in self._days()[:6]:
            said = [h["said"] for h in rec["timeline"]]
            postures = [s for s in said if re.search(r" (presses|holds|gives ground)", s)]
            assert len(postures) == len(set(postures))            # each once in a day

    def test_a_corps_on_both_wings_is_said_once_of_both(self):
        """FUNB2-21, found laying the readers' pictures: with three corps the
        second stands on both wings, his name by the larger body of his men —
        and "Massena presses on Ney's left." was said of a name standing on the
        right."""
        attacker = [_row("Ney", 15800, lead=True, nature="aggressive"),
                    _row("Massena", 25200, nature="aggressive"), _row("Teulie", 4500, nature="aggressive")]
        defender = [_row("Charles", 29200, lead=True, nature="cautious", morale=80),
                    _row("John", 6900, nature="cautious", morale=80)]
        for seed in (1, 2, 3):
            rec = _fight(attacker, defender, (86000.0, 79000.0), seed=seed)["record"]
            first = rec["timeline"][0]["wings"]["attacker"]
            assert first["left"] == first["right"] == ["Massena", "press"]      # one corps, both wings
            said = [h["said"] for h in rec["timeline"]]
            assert "Massena presses on both of Ney's wings." in said
            assert "Massena presses on Ney's left." not in said and "Massena presses on Ney's right." not in said

    def test_the_line_that_says_why_names_the_hand(self):
        whys = [rec["why"] for rec in self._days()]
        mine = [w for w in whys if w.startswith("You gave ")]
        assert len(mine) >= 20, whys[:4]
        for why in mine:
            assert re.match(r"You gave (Ney|Davout|Lannes|Murat) the (left|centre|right); "
                            r"(he took \w+'s (left|centre|right) in the \w+ hour|it (broke|was driven in))", why), why
        held = [w for w in mine if w.endswith("army held till night.")]
        won = [w for w in mine if "army gave way" in w]
        assert held and won
        assert any(re.fullmatch(r"You gave Davout the right; he took Mack's left in the \w+ hour, "
                                r"but Mack's army held till night\.", w) for w in held)
        guard = [w for w in whys if "sent in the Guard" in w]
        assert guard, whys[:6]
        for why in guard:
            assert re.search(r" You sent in the Guard at the centre after the sixth hour\.$", why), why

    def test_the_line_names_the_man_only_where_he_took_the_wing_he_was_given(self):
        """True of the record: the man named commanded that part at dawn, and
        an event of the day says he took the wing opposite."""
        checked = 0
        for rec in self._days():
            found = re.match(r"You gave (\w+) the (left|centre|right); he took", rec["why"])
            if not found:
                continue
            man, part = found.group(1), found.group(2)
            seat = next(c["seat"] for c in rec["sides"]["attacker"]["corps"] if c["name"] == man)
            assert seat == part, rec["why"]
            carried = [e for h in rec["timeline"] for e in h["events"]
                       if e["t"] == "carry" and e["side"] == "attacker" and e["part"] == part]
            assert carried and carried[0]["corps"] == man, rec["why"]
            checked += 1
        assert checked >= 20

    def test_a_day_left_to_the_lead_from_the_card_names_no_hand(self):
        for seed in range(1, 9):
            rec = _fight(ULM_A, TWO_D, LEVEL, seed=seed, hand=_hand(points=3, ask=True, leave=1))["record"]
            assert "You " not in rec["why"], rec["why"]

    def test_every_word_of_the_offer_is_plain(self):
        first = _fight(ULM_A, TWO_D, LEVEL, seed=3, hand=_hand(points=3, ask=True))
        for row in first["record"]["hand"]["offer"]:
            for text in (row["label"], row["does"], row["why"]):
                assert "_" not in text and "AP" not in text and "  " not in text, text
                assert not re.search(r"\b(aggressive|cautious|literal|posture|purse|block|seat)\b", text), text
            assert row["price"] == bf.WORD_PRICES.get(row["word"], 0)
        labels = {(o["word"], o["part"]): o["label"] for o in first["record"]["hand"]["offer"]}
        assert labels[("guard", "centre")] == "Send in the Guard at the centre"
        assert labels[("hold", "right")] == "Tell Davout to hold on the right"
        assert labels[("stand", "")] == "Go on" and labels[("break_off", "")] == "Break off the attack"
        assert labels[("leave", "")] == "Leave the rest to Ney"
        does = {(o["word"], o["part"]): o["does"] for o in first["record"]["hand"]["offer"]}
        assert does[("stand", "")] == "No more words here. The battle goes on to the sixth hour."
        assert does[("guard", "centre")] == ("The Guard goes in at the centre. Mack loses heart (10 off his "
                                             "morale). If your army is beaten after it, every corps of yours "
                                             "that fought loses heart too.")
        assert does[("hold", "centre")].endswith("He is a bold man: after 3 hours he presses again.")
        # FUNB2-35: a battle left to him is his — the Guard too, while it waits and he can pay for it
        assert does[("leave", "")] == ("Ney commands the rest of the day, and spends the 3 points left as the "
                                       "man he is — he may send in the Guard. The battle stops no more.")
        spent = _fight(ULM_A, TWO_D, LEVEL, seed=3, hand=_hand(points=1, ask=True))
        left = {(o["word"], o["part"]): o["does"] for o in spent["record"]["hand"]["offer"]}[("leave", "")]
        assert left == ("Ney commands the rest of the day, and spends the 1 point left as the man he is. "
                        "The battle stops no more.")

    def test_the_record_holds_whole_numbers_only(self):
        def floats(node):
            if isinstance(node, float):
                yield node
            elif isinstance(node, dict):
                for value in node.values():
                    yield from floats(value)
            elif isinstance(node, (list, tuple)):
                for value in node:
                    yield from floats(value)

        for rec in self._days()[:6]:
            assert list(floats(rec)) == []
        halted = _fight(ULM_A, TWO_D, LEVEL, seed=3, hand=_hand(points=3, ask=True))["record"]
        assert list(floats(halted)) == []


# ═══════════════════════════════════════════════════════════════════════
# 2. The seams
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeams:

    def test_the_seam_list_and_its_fold(self):
        import importlib
        from tests._funb2_seams import FUNB2_SEAM_FUNCTIONS, FUNB2_SEAMS_BY_ROW, FUNB2_SEAMS_DOWN
        from tests._oct27_seams import OCT27_SEAMS_DOWN
        assert list(FUNB2_SEAMS_BY_ROW) == ["NATURE", "HAND", "NODAY"]
        for _row_id, module, name in FUNB2_SEAM_FUNCTIONS:
            fn = getattr(importlib.import_module(module), name)
            assert callable(fn) and fn() is True
        assert all(spec in OCT27_SEAMS_DOWN for spec in FUNB2_SEAMS_DOWN)

    def test_the_seams_are_functions_and_no_levers(self):
        for name in ("battle_field.py", "battle_hand.py"):
            source = (REPO / "backend" / "game_logic" / name).read_text(encoding="utf-8")
            assert not re.search(r"^[A-Z][A-Z0-9_]{3,}\s*(?::\s*bool)?\s*=\s*(True|False)\s*(#.*)?$", source, re.M)
        source = (REPO / "backend" / "game_logic" / "battle_field.py").read_text(encoding="utf-8")
        assert "def a_wing_fights_by_its_nature() -> bool:" in source
        assert "def the_hand_is_given() -> bool:" in source
        assert "def a_field_battle_opens_no_day() -> bool:" in source

    def test_nothing_of_the_hand_is_saved(self):
        with _quiet():
            world = WorldState()
        world._pending_battle = {"marshal": "Ney"}
        assert "_pending_battle" not in json.dumps(world.to_dict(), default=str)
        assert "pending_battle" not in json.dumps(world.to_dict(), default=str)


# ═══════════════════════════════════════════════════════════════════════
# 3. The road — a served 1805 board, the field raised
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app, on a rolled seed (so the
    battle's dice are the campaign's), the field raised for this module."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    mp.setenv("INK_IRON_FIELD", "1")
    prior = (M.world, M.game_state.get("world"), M.parser)
    with _quiet():
        M._reset_world_state(seed="austerlitz")
    snap = json.dumps(M.world.to_dict(), default=str)
    try:
        with TestClient(M.app) as client:
            yield client, snap
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        PP.invalidate()
        mp.undo()


@pytest.fixture
def board(road, monkeypatch):
    """A fresh copy of the opening board, the field up, the dice set."""
    monkeypatch.setenv("INK_IRON_FIELD", "1")
    client, snap = road
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    random.seed(1805)
    return client


def _post(client, path, body):
    with _quiet():
        return client.post(path, json=body).json()


def _order(client, line="Ney, attack Mack"):
    return _post(client, "/command", {"command": line, "typed": True})


def _answer(client, action, **body):
    return _post(client, "/battle_hand", dict({"action": action}, **body))


def _word(client, word, part=""):
    return _answer(client, "word", word={"word": word, "part": part})


def _to_the_end(client, reply):
    for _ in range(6):
        if not reply.get("battle_hand"):
            break
        reply = _word(client, "stand")
    return reply


def _state(world, drop=()):
    state = json.loads(json.dumps(world.to_dict(), sort_keys=True, default=str))
    for key in drop:
        state.pop(key, None)
    return json.dumps(state, sort_keys=True)


def _hours(block):
    return [h["hour"] for h in (block.get("record") or {}).get("timeline") or []]


class TestTheOrderAnswersWithTheCard:

    def test_the_order_answers_with_the_card_and_nothing_has_happened(self, board):
        before = _state(M.world, TB.INERT_KEYS)
        actions = int(M.world.actions_remaining)
        dice = random.getstate()
        seen = dict(battle_report._OBSERVATION_COUNTS)
        reply = _order(board)
        card = reply["battle_hand"]
        assert reply["success"] is True and reply.get("battle_diorama") is None
        assert card["state"] == "card" and card["can_cancel"] is True
        assert reply["message"] == ("A pitched battle. Set your order of battle, Sire — it is filled in "
                                    "as Ney would have it — then fight.")
        # nothing has happened: the board, the actions, the dice, Berthier's rotation
        assert _state(M.world, TB.INERT_KEYS) == before
        assert int(M.world.actions_remaining) == actions
        assert random.getstate() == dice
        assert dict(battle_report._OBSERVATION_COUNTS) == seen
        assert bh.waits(M.world) and M.world._pending_battle["marshal"] == "Ney"

    def test_the_card_names_every_corps_its_place_and_what_the_man_does(self, board):
        card = _order(board)["battle_hand"]
        rows = {c["shown"]: c for c in card["corps"]}
        assert {name: row["seat"] for name, row in rows.items()} == {
            "Ney": "centre", "Davout": "right", "Lannes": "left", "Murat": "reserve", "Napoleon": "reserve"}
        assert rows["Ney"]["lead"] and rows["Ney"]["nature"] == "Bold"
        assert rows["Ney"]["wing_line"] == "He presses whatever stands before him."
        assert rows["Davout"]["nature"] == "Careful"
        assert rows["Davout"]["wing_line"] == "He holds his wing, and goes forward only with the odds."
        assert rows["Napoleon"]["guard"] and rows["Napoleon"]["wing_line"] == ""
        assert rows["Napoleon"]["note"] == ("The Guard: it stays held back, and goes in at your word "
                                            "alone (2 points).")
        assert rows["Murat"]["note"] == "Horse." and rows["Murat"]["arm"] == "cavalry"
        assert all(isinstance(row["men"], int) and row["men"] > 0 for row in rows.values())
        assert card["points"] == [2, 2] and card["stops"] == [3, 6]
        assert card["lead_shown"] == "Ney" and card["enemy_shown"] == "Mack"
        assert card["warnings"] == ["Murat ranks above Ney and will resent serving under him."]

    def test_a_rivals_warning_is_one_whole_sentence(self, board):
        """FUNB2-25, seen in the real game: the court's line was cut at every
        ";" — and a rival's sentence has one of its own."""
        from backend.game_logic import precedence
        davout = M.world.get_marshal("Davout")
        davout.relationships["Ney"] = -1
        try:
            card = _order(board)["battle_hand"]
        finally:
            davout.relationships.pop("Ney", None)
        rival = [w for w in card["warnings"] if w.startswith("Davout")]
        assert rival == ["Davout is rival to Ney: " + precedence.CONSEQUENCE[-1] + "."]
        assert "; a support order beside him is resented." in rival[0]
        assert all(w[0].isupper() for w in card["warnings"])           # no line begins mid-sentence
        assert card["plan"] == {"weight": "", "mode": ""}
        plans = card["plans"]
        assert [p["label"] for p in plans] == [
            "No plan", "Attack on the left", "Receive, then strike on the left", "Attack at the centre",
            "Receive, then strike at the centre", "Attack on the right", "Receive, then strike on the right"]
        assert plans[0]["does"] == ("The men you hold back wait for your word, at the third and the sixth "
                                    "hour. After the last stop Ney brings in what is left, his own way.")
        assert all(p["does"].endswith(".") for p in plans)

    def test_the_enemys_line_is_not_laid_before_the_first_hour(self, board):
        """(What the card carries of him — nothing — is `TestTheCardTellsNothingOfTheEnemysArmy`.)"""
        card = _order(board)["battle_hand"]
        record = card["record"]
        assert record["timeline"] == []
        assert [b for b in record["blocks"].values() if b["side"] != "attacker"] == []
        assert record["sides"]["defender"]["corps"] == []
        ours = {b["at"] for b in record["blocks"].values() if b["side"] == "attacker"}
        assert ours == {"left", "centre", "right", "reserve"}

    def test_everything_else_waits_for_it(self, board):
        _order(board)
        before = _state(M.world, TB.INERT_KEYS)                  # (a refused line is still kept in the history)
        other = _order(board, "Davout, attack Mack")
        assert other["success"] is False and other["message"] == bh.WAITS
        assert other["battle_hand"]["state"] == "card"            # the card again
        end = _order(board, "end turn")
        assert end["success"] is False and end["message"] == bh.WAITS
        for path, body in (("/strategic_response", {"marshal_name": "Ney", "response_type": "muster_gate",
                                                    "choice": "commit"}),
                           ("/respond_to_objection", {"choice": "insist"}),
                           ("/respond_to_glorious_charge", {"choice": "charge"}),
                           ("/battle_day/word", {"enemy": "Mack", "word": "press"}),
                           ("/cancel_order", {"marshal": "Ney"})):
            reply = _post(board, path, body)
            assert reply.get("success") is False and reply.get("message") == bh.WAITS, path
        assert _state(M.world, TB.INERT_KEYS) == before and bh.waits(M.world)
        assert bh.WAITS == "A battle waits for your word, Sire: fight it, or call it off, before anything else."

    def test_the_belt_on_end_turn(self):
        source = (REPO / "backend" / "commands" / "meta_executor.py").read_text(encoding="utf-8")
        assert ('return {"success": False, "message": _battle_hand.waits_line(world), "battle_waits": True}'
                in source)

    def test_a_free_read_is_still_answered(self, board):
        _order(board)
        status = _order(board, "status")
        assert status["success"] is True and status["message"] != bh.WAITS
        assert bh.waits(M.world)

    def test_a_save_in_mid_battle_is_a_save_from_before_the_order(self, board):
        _order(board)
        _answer(board, "fight")
        saved = json.dumps(M.world.to_dict(), default=str)
        assert "_pending_battle" not in saved and '"timeline"' not in saved
        with _quiet():
            again = WorldState.from_dict(json.loads(saved))
        assert not bh.waits(again)
        assert int(again.actions_remaining) == int(M.world.actions_remaining)


class TestTheCardIsSet:

    def test_a_seat_changed_lays_the_card_again_and_nothing_has_happened(self, board):
        _order(board)
        before = _state(M.world)
        look = _answer(board, "look", card={"seats": {"Davout": "left", "Lannes": "right"}})
        card = look["battle_hand"]
        assert look["success"] is True and card["state"] == "card"
        assert {c["shown"]: c["seat"] for c in card["corps"]} == {
            "Ney": "centre", "Davout": "left", "Lannes": "right", "Murat": "reserve", "Napoleon": "reserve"}
        davout = {b["at"] for b in card["record"]["blocks"].values() if b["corps"] == "Davout"}
        assert davout == {"left"}
        assert _state(M.world) == before

    def test_the_plan_is_kept_on_the_card(self, board):
        _order(board)
        look = _answer(board, "look", card={"weight": "right", "mode": "receive"})
        assert look["battle_hand"]["plan"] == {"weight": "right", "mode": "receive"}
        odd = _answer(board, "look", card={"weight": "the moon", "mode": "storm", "seats": {"Nobody": "left"}})
        assert odd["battle_hand"]["plan"] == {"weight": "", "mode": ""}

    def test_an_answer_that_is_no_answer_is_refused_with_the_card(self, board):
        _order(board)
        odd = _answer(board, "surrender")
        assert odd["success"] is False and odd["battle_hand"]["state"] == "card"
        assert odd["message"] == "That is no answer to a battle: fight, give a word, leave it, or call it off."
        early = _word(board, "guard", "centre")
        assert early["success"] is False
        assert early["message"] == "The battle is not at a stop: there is no word to give yet."

    def test_with_no_battle_waiting_the_answer_says_so(self, board):
        reply = _answer(board, "fight")
        assert reply["success"] is False and reply["message"] == bh.NOTHING_WAITS == "No battle is waiting for your word."


def _a_kept_order(client):
    """An order that goes through and can be taken back: a stance, for a marshal
    far from the Danube (row PW part 3's own choice of order)."""
    for line in ("Massena, defend", "Massena, go aggressive", "Soult, defend", "Soult, go aggressive"):
        reply = _order(client, line)
        if (reply.get("undo") or {}).get("available"):
            return reply
        if M.world.pending_objection:
            _order(client, "insist")
    pytest.fail("no order of this board could be taken back")


class TestNothingElseMovesTheBoardWhileItWaits:
    """The review (FUNB2-30): while a battle waits NOTHING else moves the board.
    The gate stood on the roads that could fight; a take-back, a typed answer to
    another marshal's question, a title, a petition, a letter, a dialogue's
    answer and a plunder's choice all passed it. It now stands at the door."""

    def test_every_post_but_the_open_ones_is_refused_at_the_door(self, board):
        _order(board)
        before = _state(M.world, TB.INERT_KEYS)
        posts = sorted({route.path for route in M.app.routes
                        if "POST" in (getattr(route, "methods", None) or ())})
        assert set(bh.OPEN_POSTS) <= set(posts)                   # every open road is a real one
        refused = [path for path in posts if path not in bh.OPEN_POSTS]
        assert {"/undo", "/save", "/confer_title", "/marshal_petition_response", "/mailbox/respond",
                "/mailbox/activate", "/respond_to_diplomatic_dialogue", "/respond_to_diplomatic_objection",
                "/capture_choice", "/respond_to_redemption", "/strategic_response", "/respond_to_objection",
                "/battle_day/word", "/cancel_order", "/debug/set_trust"} <= set(refused)
        for path in refused:
            reply = _post(board, path, {})
            assert reply.get("success") is False and reply.get("battle_waits") is True, path
            assert reply.get("message") == bh.WAITS and reply["battle_hand"]["state"] == "card", path
        assert _state(M.world, TB.INERT_KEYS) == before and bh.waits(M.world)

    def test_the_open_roads_are_these_and_each_says_why(self):
        assert set(bh.OPEN_POSTS) == {"/battle_hand", "/command", "/new_game", "/load", "/first_open",
                                      "/notifications/dismiss", "/diplomatic_preview", "/config/llm",
                                      "/delete_save"}
        assert all(why and why[0].islower() for why in bh.OPEN_POSTS.values())

    def test_with_no_battle_waiting_the_door_is_open(self, board):
        reply = _post(board, "/undo", {})
        assert reply.get("battle_waits") is None and "battle_hand" not in reply

    def test_a_take_back_is_refused_typed_and_pressed(self, board):
        """An order kept for a take-back, then the attack's card: taking the
        first order back would put the board back from under the battle (and
        drop the battle with it, the window still open on it)."""
        _a_kept_order(board)
        _order(board)
        assert bh.waits(M.world)
        before = _state(M.world, TB.INERT_KEYS)
        for reply in (_order(board, "undo"), _post(board, "/undo", {})):
            assert reply["success"] is False and reply.get("battle_waits") is True
            assert reply["battle_hand"]["state"] == "card" and reply.get("taken_back") is None
        assert bh.waits(M.world) and _state(M.world, TB.INERT_KEYS) == before
        # called off, the kept order can be taken back as before
        assert _answer(board, "cancel")["success"] is True
        back = _post(board, "/undo", {})
        assert back["success"] is True and back["taken_back"] is True

    def test_a_typed_answer_to_another_marshals_question_waits_too(self, board):
        """Davout stands at a question of his own (a blocked road). "attack
        anyway", typed while Ney's battle waits, used to be handed to Davout's
        question first — the gate then refused the attack it ordered, and the
        refusal ended his order and his question with nothing done."""
        davout = M.world.get_marshal("Davout")
        question = {"interrupt_type": "blocked_path", "options": ["attack_anyway", "go_around", "hold"],
                    "message": "The road is held."}
        davout.pending_interrupt = dict(question)
        try:
            _order(board)
            before = _state(M.world, TB.INERT_KEYS)
            reply = _order(board, "attack anyway")
            # the line goes the ordinary road, where the one gate stands: nothing is
            # fought, Davout's question is still his, and the battle still waits
            assert not reply.get("battle_diorama") and not reply.get("battle_result")
            assert davout.pending_interrupt == question and bh.waits(M.world)
            assert _state(M.world, TB.INERT_KEYS) == before
        finally:
            davout.pending_interrupt = None

    def test_the_two_answer_stages_stand_aside_for_it(self):
        source = (REPO / "backend" / "main.py").read_text(encoding="utf-8")
        stage3 = source[source.index("def _command_interrupt_answer("):source.index("def _command_pending_answers(")]
        stage4 = source[source.index("def _command_pending_answers("):
                        source.index("def _command_carryover_and_lost_name(")]
        stage9 = source[source.index("def _command_dialogue_routing("):source.index("def _command_ordinary_road(")]
        assert "and not _a_battle_waits()" in stage3
        assert "if _a_battle_waits():\n        return _NEXT_STAGE" in stage4
        assert "and not is_cheat and not _a_battle_waits():" in stage9

    def test_a_card_called_off_keeps_the_take_back_and_a_battle_fought_closes_it(self, board):
        """The battle's own answers move nothing until the day is fought: a card
        laid again or called off leaves an earlier order to be taken back; the
        battle applied closes it (it cannot be un-fought)."""
        assert "/battle_hand" in TB.KEEPING_POSTS
        _a_kept_order(board)
        _order(board)
        look = _answer(board, "look", card={"seats": {"Davout": "left", "Lannes": "right"}})
        assert look["undo"]["available"] is True
        _order(board)                                   # (refused: the card again)
        fought = _to_the_end(board, _answer(board, "fight"))
        assert fought.get("battle_diorama") and fought["undo"]["available"] is False


class TestTheRefusalNamesWhatCanBeDone:
    """The review (FUNB2-30): "fight it, or call it off" was said at a stop and
    after an objection overruled — where the battle can no longer be called off."""

    def test_at_the_card_at_a_stop_and_after_an_objection_overruled(self, board):
        _order(board)
        assert bh.waits_line(M.world) == bh.WAITS
        M.world._pending_battle["committed"] = True
        assert bh.waits_line(M.world) == ("A battle waits for your word, Sire: fight it, or leave it to Ney, "
                                         "before anything else.")
        assert _order(board, "Davout, attack Mack")["message"] == bh.waits_line(M.world)
        M.world._pending_battle["committed"] = False
        _answer(board, "fight")
        at_stop = "A battle waits for your word, Sire: give it, or go on, before anything else."
        assert bh.waits_line(M.world) == at_stop
        assert _order(board, "Davout, attack Mack")["message"] == at_stop
        assert _order(board, "end turn")["message"] == at_stop
        assert _post(board, "/cancel_order", {"marshal": "Ney"})["message"] == at_stop

    def test_with_nothing_waiting_it_says_so(self, board):
        assert bh.waits_line(M.world) == bh.NOTHING_WAITS


class TestTheCardTellsNothingOfTheEnemysArmy:
    """The review (FUNB2-31): the card's record named every enemy corps with
    its men — the ones still on the road among them — though the screen showed
    none of it; and a card can be called off free."""

    def test_the_card_carries_our_army_alone(self, board):
        card = _order(board)["battle_hand"]
        record = card["record"]
        assert record["timeline"] == [] and record["why"] == ""
        assert record["blocks"] and all(b["side"] == "attacker" for b in record["blocks"].values())
        assert record["sides"]["defender"] == {"corps": [], "lead": ""}
        assert list(record["hand"]["points"]) == ["attacker"]
        assert card["enemy_shown"] == "Mack" and card["defender_nation"] == "Austria"      # the one he named
        told = json.dumps(card)
        stop = _answer(board, "fight")["battle_hand"]
        foe = stop["record"]["sides"]["defender"]["corps"]
        assert [c["name"] for c in foe] == ["Mack"] and foe[0]["men"] > 10000
        assert str(foe[0]["men"]) not in told                     # his men were not told before the first hour
        assert any(b["side"] == "defender" for b in stop["record"]["blocks"].values())
        assert list(stop["record"]["hand"]["points"]) == ["attacker"]      # his points left stay his

    def test_a_corps_of_his_still_on_the_road_is_not_named(self, board):
        _order(board)
        rec = M.world._pending_battle
        look = copy.deepcopy(rec["look"])
        field = look["field"]
        field["sides"]["defender"]["corps"].append(
            {"name": "Kienmayer", "nation": "Austria", "arm": "infantry", "nature": "Careful", "men": 18000,
             "lead": False, "sovereign": False, "late": 6, "seat": "", "blocks": ["d9"]})
        field["blocks"]["d9"] = {"side": "defender", "corps": "Kienmayer", "arm": "infantry", "men": 18000,
                                 "at": "off"}
        block = bh._block(M.world, rec, look)
        told = json.dumps(block)
        assert "Kienmayer" not in told and "18000" not in told and "d9" not in told

    def test_the_card_names_the_enemy_the_order_named(self, board):
        """A senior man of another court leading the defence is not named by
        the card either: it names the one the order named."""
        _order(board)
        rec = M.world._pending_battle
        look = copy.deepcopy(rec["look"])
        look["field"]["sides"]["defender"]["lead"] = "Kutuzov"
        block = bh._block(M.world, rec, look)
        assert block["enemy"] == "Mack" and block["defender_nation"] == "Austria"
        assert "Kutuzov" not in json.dumps(block)


class TestALookAheadThatFails:
    """The review: a look ahead must never break the order. When the copy of
    the world cannot be made, or the fight ahead raises, the attack is fought
    as an order — as it was before this session — and nothing is left waiting."""

    def test_no_copy_the_order_is_fought_at_once(self, board, monkeypatch):
        def no_copy(_world):
            raise RuntimeError("no copy today")
        monkeypatch.setattr(bh, "_twin", no_copy)
        actions = int(M.world.actions_remaining)
        reply = _order(board)
        assert reply["success"] is True and "battle_hand" not in reply
        assert (reply.get("battle_diorama") or {}).get("battlefield")
        assert not bh.waits(M.world) and int(M.world.actions_remaining) < actions

    def test_the_copy_failing_at_a_later_answer_runs_the_battle_with_the_hand_so_far(self, board, monkeypatch):
        _order(board)
        real = bh._twin

        def no_copy(_world):
            raise RuntimeError("no copy today")
        monkeypatch.setattr(bh, "_twin", no_copy)
        reply = _answer(board, "fight", card={"seats": {"Davout": "left", "Lannes": "right"}})
        monkeypatch.setattr(bh, "_twin", real)
        assert reply["success"] is True and "battle_hand" not in reply
        record = reply["battle_diorama"]["battlefield"]
        davout = {row["seat"] for row in record["sides"]["attacker"]["corps"] if row["name"] == "Davout"}
        assert davout == {"left"} and not bh.waits(M.world)

    def test_an_error_at_the_endpoint_keeps_the_card_and_says_it_plainly(self, board, monkeypatch):
        _order(board)

        def broken(*_a, **_k):
            raise RuntimeError("KeyError: 'internal thing'")
        monkeypatch.setattr(bh, "answer", broken)
        reply = _answer(board, "fight")
        assert reply["success"] is False and reply["battle_hand"]["state"] == "card"
        assert reply["message"] == "The game could not take that answer."
        assert "internal thing" not in reply["message"] and bh.waits(M.world)


class TestTheThreeRounds:

    def test_fight_plays_the_first_round_and_stops(self, board):
        _order(board)
        before = _state(M.world)
        stop = _answer(board, "fight")
        block = stop["battle_hand"]
        assert stop["success"] is True and block["state"] == "stop"
        assert (block["stop"], block["hour"], block["from_hour"]) == (1, 3, 0)
        assert _hours(block) == [1, 2, 3]
        assert stop["message"] == "The third hour. The battle waits for your word, Sire: 2 points are left."
        assert block["points"] == [2, 2] and block["given"] == []
        assert block["held"] == "Held back: Murat's horse (6,600 men) and the Guard (6,000 men)."
        assert block["can_cancel"] is False
        kinds = {k["word"]: k for k in block["kinds"]}
        assert list(kinds) == ["reserve", "guard", "guns", "horse", "hold", "back", "break_off", "stand", "leave"]
        assert kinds["guard"]["label"] == "Send in the Guard" and kinds["guard"]["price"] == 2
        assert kinds["guard"]["ok"] == 1 and len(kinds["guard"]["parts"]) == 3
        assert kinds["guard"]["does"] == ("The Guard goes in where you choose — left, centre or right — "
                                          "and the enemy's commander loses heart.")
        assert kinds["reserve"]["ok"] == 0 and kinds["reserve"]["why"] == (
            "Only the horse and the Guard are held back: each goes in at its own word.")
        places = [p["place"] for p in kinds["hold"]["parts"]]
        assert places == ["Left — Lannes", "Centre — Ney", "Right — Davout"]
        assert kinds["stand"]["label"] == "Go on" and kinds["stand"]["parts"] == []
        assert _state(M.world) == before                          # still nothing has happened

    def test_a_word_is_given_and_the_stop_waits_for_the_next(self, board):
        _order(board)
        first = _answer(board, "fight")["battle_hand"]
        said = _word(board, "horse", "left")
        block = said["battle_hand"]
        assert (block["state"], block["stop"], block["hour"]) == ("stop", 1, 3)
        assert block["points"] == [1, 2]
        assert block["given"] == ["You loose the horse on the left."]
        assert block["held"] == "Held back: the Guard (6,000 men)."
        assert said["message"] == "The third hour. The battle waits for your word, Sire: 1 point is left."
        assert block["record"]["timeline"] == first["record"]["timeline"]      # the round as it was watched
        now = block["record"]["hand"]["now"]["blocks"]
        horse = [b for b, row in block["record"]["blocks"].items() if row["corps"] == "Murat"]
        assert horse and {now[b][2] for b in horse} == {"left"}
        # the Guard asks two points and one is left: said plainly, and refused if pressed
        guard = next(k for k in block["kinds"] if k["word"] == "guard")
        assert guard["ok"] == 0 and guard["why"] == "That asks 2 points; 1 is left."
        refused = _word(board, "guard", "centre")
        assert refused["success"] is False and refused["message"] == "That asks 2 points; 1 is left."
        assert refused["battle_hand"]["points"] == [1, 2]
        unknown = _word(board, "charge", "left")
        assert unknown["success"] is False and unknown["message"] == "That word is not offered at this stop."

    def test_the_battle_applied_is_the_battle_that_was_shown(self, board):
        _order(board)
        actions = int(M.world.actions_remaining)
        shown = {}
        reply = _answer(board, "fight")
        shown[3] = reply["battle_hand"]["record"]["timeline"]
        reply = _word(board, "hold", "right")
        assert reply["battle_hand"]["stop"] == 1
        reply = _word(board, "stand")
        if reply.get("battle_hand"):
            assert (reply["battle_hand"]["stop"], reply["battle_hand"]["from_hour"]) == (2, 3)
            shown[6] = reply["battle_hand"]["record"]["timeline"]
            assert shown[6][:3] == shown[3]
            reply = _word(board, "stand")
        tableau = reply["battle_diorama"]
        record = tableau["battlefield"]
        for hours, timeline in shown.items():
            assert record["timeline"][:hours] == timeline, hours
        said = [(w["word"], w["part"], w["hour"]) for w in record["hand"]["said"] if w["yours"]]
        assert said[:2] == [("hold", "right", 3), ("stand", "", 3)]
        assert reply["success"] is True and not bh.waits(M.world)
        assert "day" not in tableau and not battle_day.open_days(M.world)
        assert int(M.world.actions_remaining) < actions            # charged — once (below)

    def test_the_battle_is_charged_once_and_as_the_same_order_without_the_hand(self, board, monkeypatch):
        _order(board)
        reply = _to_the_end(board, _answer(board, "fight"))
        assert reply.get("battle_diorama")
        with_hand = int(M.world.actions_remaining)
        monkeypatch.setattr(bf, "the_hand_is_given", lambda: False)
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(_SNAP["snap"])))
            M.parser = CommandParser(use_real_llm=False)
        random.seed(1805)
        plain = _order(board)
        assert plain.get("battle_diorama") and not plain.get("battle_hand")
        assert int(M.world.actions_remaining) == with_hand

    def test_the_rest_left_to_the_lead_at_a_stop_keeps_the_round_watched(self, board):
        _order(board)
        first = _answer(board, "fight")["battle_hand"]["record"]["timeline"]
        left = _answer(board, "leave")
        record = left["battle_diorama"]["battlefield"]
        assert record["timeline"][:3] == first and len(record["timeline"]) > 3
        assert not bh.waits(M.world)
        assert all(not w["yours"] for w in record["hand"]["said"])

    def test_breaking_off_at_a_stop_ends_the_battle_there(self, board):
        _order(board)
        first = _answer(board, "fight")["battle_hand"]["record"]["timeline"]
        off = _word(board, "break_off")
        record = off["battle_diorama"]["battlefield"]
        assert record["timeline"] == first and record["ended"] == 3 and record["gave_way"] == ""
        assert record["why"] == "You broke off the attack after the third hour; neither army had left the field."
        assert not bh.waits(M.world) and not battle_day.open_days(M.world)
        assert "day" not in off["battle_diorama"]
        # "Nobody is driven off: both armies stay on this field."
        field = off["battle_diorama"]["region"]
        assert M.world.get_marshal("Ney").location == M.world.get_marshal("Mack").location == field
        assert not M.world.get_marshal("Ney").retreating and not M.world.get_marshal("Mack").retreating

    def test_left_to_the_lead_from_the_card_is_the_day_the_marshal_would_have_fought(self, board):
        """One request, the whole day; no word of it is the player's — and it
        is the battle of the same order on a road that gets no hand."""
        _order(board)
        left = _answer(board, "leave")
        record = left["battle_diorama"]["battlefield"]
        assert record["ended"] >= 3 and not bh.waits(M.world)
        assert all(not w["yours"] for w in record["hand"]["said"])
        applied = json.loads(_state(M.world))["marshals"]
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(_SNAP["snap"])))
            M.parser = CommandParser(use_real_llm=False)
        random.seed(1805)
        command = {"marshal": "Ney", "action": "attack", "target": "Mack", "_muster_confirmed": True,
                   "_hand_off": True}
        with _quiet():
            result = M._execute_through_the_day({"success": True, "command": command})
        own = result["battle_diorama"]["battlefield"]
        assert own["timeline"] == record["timeline"] and own["why"] == record["why"]
        assert json.loads(_state(M.world))["marshals"] == applied     # every corps as the battle left it


_SNAP = {}


@pytest.fixture(autouse=True)
def _keep_the_snap(request):
    """The opening board's save, for the tests that lay a second board."""
    if "road" in request.fixturenames or "board" in request.fixturenames:
        _SNAP["snap"] = request.getfixturevalue("road")[1]
    yield


class TestALookAheadLeavesNoTrace:

    def _play(self, client, looks):
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(_SNAP["snap"])))
            M.parser = CommandParser(use_real_llm=False)
        PP.invalidate()
        random.seed(1805)
        _order(client)
        seats = {"Davout": "left", "Lannes": "right"}
        for _ in range(looks):
            _answer(client, "look", card={"seats": {"Davout": "right", "Lannes": "left"}})
            _answer(client, "look", card={"seats": seats})
        reply = _answer(client, "fight", card={"seats": seats})
        for _ in range(looks):
            assert _word(client, "guard", "nowhere")["success"] is False     # a refused word looks at nothing
        reply = _word(client, "guard", "centre")
        reply = _to_the_end(client, reply)
        return reply, _state(M.world), random.getstate(), dict(battle_report._OBSERVATION_COUNTS)

    def test_however_often_he_looks_the_battle_and_the_board_are_the_same(self, board):
        once = self._play(board, 0)
        often = self._play(board, 3)
        assert once[0]["battle_diorama"]["battlefield"] == often[0]["battle_diorama"]["battlefield"]
        assert once[1] == often[1]                               # the whole board, byte for byte
        assert once[2] == often[2]                               # the module's dice
        assert once[3] == often[3]                               # Berthier's rotation
        record = once[0]["battle_diorama"]["battlefield"]
        assert ("guard", "centre") in [(w["word"], w["part"]) for w in record["hand"]["said"] if w["yours"]]

    def test_the_default_seed_too(self, road, monkeypatch):
        """The historical seed keeps its battle dice on the module stream: the
        looks hold it and put it back (`battle_hand._run`)."""
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        monkeypatch.delenv("SOVEREIGN_SCENARIO", raising=False)     # the suite pins the bare world
        client, _snap = road
        with _quiet():
            M._reset_world_state(seed="historical")
        snap = json.dumps(M.world.to_dict(), default=str)
        ends = []
        for looks in (0, 2):
            with _quiet():
                M._set_active_world(WorldState.from_dict(json.loads(snap)))
                M.parser = CommandParser(use_real_llm=False)
            PP.invalidate()
            random.seed(1805)
            assert _order(client).get("battle_hand")
            for _ in range(looks):
                _answer(client, "look", card={"seats": {"Davout": "left", "Lannes": "right"}})
                _answer(client, "look", card={})
            reply = _to_the_end(client, _answer(client, "fight"))
            ends.append((reply["battle_diorama"]["battlefield"], _state(M.world), random.getstate()))
        assert ends[0] == ends[1]

    def test_what_a_look_holds_and_puts_back(self):
        source = (REPO / "backend" / "game_logic" / "battle_hand.py").read_text(encoding="utf-8")
        run = source.split("def _run(", 1)[1].split("\ndef ", 1)[0]
        # (FUN-B4, November 30, 2026: what a look holds is ONE snapshot of the
        # process — the dice, Berthier's rotation, the sightings counter, the
        # glory note and the executor's stamps, the square notice among them)
        for held in ("twin = _twin(world)", "serve_campaign(twin)", "random.setstate(rec[\"dice\"])",
                     "held = _hold_process(executor)", "_put_back_process(held, executor)",
                     "dict(game_state or {}, world=twin)", "with quiet():"):
            assert held in run, held
        assert run.count('random.setstate(rec["dice"])') == 2      # before the look, and after it
        process = source.split("def _hold_process(", 1)[1].split("\ndef ", 1)[0]
        for kept in ("random.getstate()", "_battle_report.hold_rotation()", "SIGHTINGS_SCANS", "_GLORY_PLACE",
                     "_STAMPS"):
            assert kept in process, kept
        assert '"_pending_square_break", "_pending_square_break_msg"' in source
        twin = source.split("def _twin(", 1)[1].split("\ndef ", 1)[0]
        assert "return copy.deepcopy(world)" in twin and "for name in IN_MEMORY" in twin
        assert '"_pending_battle"' in source.split("IN_MEMORY = (", 1)[1].split(")", 1)[0]
        # Berthier's rotation is written in its own module alone (IQ-8's census)
        assert "_OBSERVATION_COUNTS" not in source

    def test_the_rotation_is_held_and_put_back(self):
        held = battle_report.hold_rotation()
        try:
            battle_report._OBSERVATION_COUNTS[("a", "b")] = 7
            kept = battle_report.hold_rotation()
            battle_report._OBSERVATION_COUNTS[("a", "b")] = 9
            battle_report._OBSERVATION_COUNTS[("c", "d")] = 1
            battle_report.put_back_rotation(kept)
            assert battle_report._OBSERVATION_COUNTS == {**held, ("a", "b"): 7}
        finally:
            battle_report.put_back_rotation(held)

    def test_a_look_is_no_battle_of_the_campaign(self, board):
        seen = []
        real = bf.fight

        def fight(*args, **kw):
            seen.append(bh.looking_ahead())
            return real(*args, **kw)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(bf, "fight", fight)
            _order(board)
            _to_the_end(board, _answer(board, "fight"))
        assert seen and seen[-1] is False and all(seen[:-1])     # every fight but the last was a look
        assert bh.looking_ahead() is False


class TestCallingItOff:

    def test_a_card_called_off_costs_nothing(self, board):
        before = _state(M.world, TB.INERT_KEYS)
        actions = int(M.world.actions_remaining)
        _order(board)
        off = _answer(board, "cancel")
        assert off["success"] is True
        assert off["message"] == "The attack is called off, Sire. Ney stands where he was; nothing was spent."
        assert not off.get("battle_hand") and not off.get("battle_diorama")
        assert _state(M.world, TB.INERT_KEYS) == before and int(M.world.actions_remaining) == actions
        assert not bh.waits(M.world)
        # and the same order can be given again
        assert _order(board)["battle_hand"]["state"] == "card"

    def test_a_battle_once_joined_cannot_be_called_off(self, board):
        _order(board)
        _answer(board, "fight")
        off = _answer(board, "cancel")
        assert off["success"] is False and off["message"] == "The battle is joined: it cannot be called off now."
        assert off["battle_hand"]["state"] == "stop" and bh.waits(M.world)
        assert _answer(board, "look", card={})["message"] == "The battle is joined: the order of battle stands."
        assert _answer(board, "fight")["message"] == "The battle is already joined."

    def test_an_order_pressed_through_an_objection_cannot_be_called_off(self, board):
        """The marshal's trust was spent when he was overruled: the card offers
        "Leave it to Ney" in place of "Call it off"."""
        command = {"marshal": "Ney", "action": "attack", "target": "Mack",
                   "_muster_confirmed": True, "_pressed": True}
        with _quiet():
            result = M.executor._combat._execute_attack(
                M.world.get_marshal("Ney"), "Mack", M.world, M.game_state, command=command)
        card = result["battle_hand"]
        assert card["state"] == "card" and card["can_cancel"] is False
        off = _answer(board, "cancel")
        assert off["success"] is False
        assert off["message"] == "Ney has his order already: fight it, or leave it to him."
        assert bh.waits(M.world)
        source = (REPO / "backend" / "commands" / "meta_executor.py").read_text(encoding="utf-8")
        assert '_pressed = ({"_muster_confirmed": True, "_pressed": True,' in source
        assert '**({} if charge_ap else {"_hand_off": True})}' in source


class TestWhoGetsTheHand:

    def test_the_players_own_order_and_no_other_road(self, board):
        ney = M.world.get_marshal("Ney")
        order = {"marshal": "Ney", "action": "attack", "target": "Mack"}
        assert bh.eligible(ney, M.world, order) is True
        for flag in ("_strategic_execution", "_autonomous_execution", "_hand_off", "_dry"):
            assert bh.eligible(ney, M.world, dict(order, **{flag: True})) is False, flag
        assert bh.eligible(ney, M.world, dict(order, _hand={})) is False
        assert bh.eligible(ney, M.world, None) is False            # the charge's own road passes no command
        mack = M.world.get_marshal("Mack")
        assert bh.eligible(mack, M.world, {"marshal": "Mack", "action": "attack", "target": "Ney"}) is False
        M.world._pending_battle = {"marshal": "Davout"}
        assert bh.eligible(ney, M.world, order) is False           # one battle waits at a time
        M.world._pending_battle = None

    def test_with_the_field_down_no_battle_waits(self, board, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "0")
        ney = M.world.get_marshal("Ney")
        assert bh.eligible(ney, M.world, {"marshal": "Ney", "action": "attack", "target": "Mack"}) is False
        reply = _order(board)
        assert reply.get("battle_diorama") and not reply.get("battle_hand")

    def test_with_the_hands_seam_down_the_order_is_fought_at_once_as_fun_b1_fought_it(self, board, monkeypatch):
        monkeypatch.setattr(bf, "the_hand_is_given", lambda: False)
        reply = _order(board)
        record = reply["battle_diorama"]["battlefield"]
        assert not reply.get("battle_hand") and "hand" not in record and record["ended"] >= 1

    def test_a_battle_under_the_key_bar_gets_no_card_and_is_untouched(self, board, monkeypatch):
        """A look ahead that finds no pitched battle leaves no trace: the order
        runs as it would with the seam down, byte for byte."""
        dice = random.getstate()
        small = _order(board, "Massena, attack ArchdukeCharles")
        assert not small.get("battle_hand") and not bh.waits(M.world)
        got = _state(M.world)
        monkeypatch.setattr(bf, "the_hand_is_given", lambda: False)
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(_SNAP["snap"])))
            M.parser = CommandParser(use_real_llm=False)
        PP.invalidate()
        random.setstate(dice)
        plain = _order(board, "Massena, attack ArchdukeCharles")
        assert plain["message"] == small["message"]
        assert _state(M.world) == got

    def test_the_key_bar_is_the_games_own(self, board):
        assert int(battle_day.key_bar(M.world)) == 50000

    def test_both_commanders_hold_the_battles_points_and_only_the_players_order_asks(self, board):
        _order(board)
        left = _answer(board, "leave")
        hand = left["battle_diorama"]["battlefield"]["hand"]
        assert hand["points"]["attacker"][1] == int(battle_day.points_for(M.world.get_marshal("Ney")))
        assert hand["points"]["defender"][1] == 2
        assert hand["asks"] == "attacker"


class TestNoDayOnTheField:
    """The field's eight hours ARE the day: a battle fought on it opens none
    (the old table's menu is gone from field battles; its files are untouched)."""

    def test_the_hook_is_asked_as_for_a_battle_under_the_bar(self, monkeypatch):
        from backend.commands.combat_executor import CombatExecutor
        seen = []
        monkeypatch.setattr(battle_day, "after_the_battle",
                            lambda ctx: seen.append(ctx.total_engaged_strength) or "asked")

        class Ctx:
            total_engaged_strength = 76000
            field_setup = {"fought": {"record": {}}}

        assert CombatExecutor._after_the_battle_no_day_on_the_field(Ctx) == "asked"
        assert seen == [0] and Ctx.total_engaged_strength == 76000       # ... and put back
        Ctx.field_setup = None                                           # no field: the hook as it was
        CombatExecutor._after_the_battle_no_day_on_the_field(Ctx)
        assert seen == [0, 76000]

    def test_with_its_seam_down_a_field_battle_opens_the_day_as_fun_b1_left_it(self, monkeypatch):
        from backend.commands.combat_executor import CombatExecutor
        seen = []
        monkeypatch.setattr(battle_day, "after_the_battle",
                            lambda ctx: seen.append(ctx.total_engaged_strength) or "asked")
        monkeypatch.setattr(bf, "a_field_battle_opens_no_day", lambda: False)

        class Ctx:
            total_engaged_strength = 76000
            field_setup = {"fought": {"record": {}}}

        assert CombatExecutor._after_the_battle_no_day_on_the_field(Ctx) == "asked"
        assert seen == [76000]                                           # asked with the battle's own size

    def test_the_attack_road_asks_through_it(self):
        source = (REPO / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        stage = source[source.index("    def _attack_compose_result("):]
        stage = stage[:stage.index("\n    def ", 10)]
        assert "_day_block = self._after_the_battle_no_day_on_the_field(ctx)" in stage
        assert "_battle_day.after_the_battle(ctx)" not in stage
        assert stage.index("self._field_guard_recoil(ctx)") < stage.index("self._after_the_battle_no_day")

    def test_the_old_tables_files_are_not_edited(self):
        """Their fingerprint pins the walk of record (`tools/ba1_acts_walk.py`)."""
        sys.path.insert(0, str(REPO / "tools"))
        import ba1_acts_walk as WALK
        named = {str(path).replace("\\", "/").rsplit("/", 1)[-1] for path in WALK.SOURCES}
        assert {"battle_day.py", "battle_acts.gd", "battle_diorama.gd"} <= named

    def test_the_hook_sits_above_the_driver_and_the_stage_keeps_its_cap(self):
        source = (REPO / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        # (under WS-15's wrapper, which stays the door's first: `tests/test_ws_weak_spot_review_2026_11_13.py`)
        assert ("    @_gives_back_what_no_blow_spent          # WS-15, every road (the driver stays a driver)\n"
                "    @_waits_for_the_hand                     # FUN-B2: a key battle the player orders "
                "waits for his card\n    def _execute_attack(") in source
        stage = source[source.index("    def _attack_resolve_combat("):]
        stage = stage[:stage.index("\n    def ", 10)]
        assert "_battle_hand" not in stage and stage.count("\n") <= 500
        helper = source[source.index("    def _field_for(self, ctx):"):]
        helper = helper[:helper.index("\n    def ", 10)]
        assert "_battle_hand.lay(ctx, setup)" in helper


# ═══════════════════════════════════════════════════════════════════════
# 4. The instruments
# ═══════════════════════════════════════════════════════════════════════

class TestTheRoadsThatCarryTheCard:

    def test_the_card_is_a_question_on_every_road_that_rebuilds_a_reply(self):
        from backend.commands import group_orders, strategic
        assert "battle_hand" in M._QUESTION_KEYS
        assert "battle_hand" in M._COMMAND_RESULT_SIMPLE_FIELDS and "battle_waits" in M._COMMAND_RESULT_SIMPLE_FIELDS
        assert "battle_hand" in strategic._COMBAT_PASSTHROUGH_FIELDS
        assert "battle_hand" in group_orders._QUESTION_CARRY
        assert bh.RESULT_KEY == "battle_hand"

    def test_a_list_of_orders_waits_on_it(self):
        from backend.commands import group_orders
        with _quiet():
            world = WorldState()
        assert group_orders.question_pending(world) is False
        world._pending_battle = {"marshal": "Ney"}
        assert group_orders.question_pending(world) is True

    def test_an_order_whose_battle_waits_has_not_been_carried_out(self):
        from backend.commands.executor import a_battle_waits_in, order_was_not_carried_out
        waiting = {"success": True, "requires_input": True, "battle_hand": {"state": "card"}}
        assert a_battle_waits_in(waiting) and order_was_not_carried_out(waiting)
        fought = {"success": True, "battle_hand": {"state": "card"}, "battle_result": {"outcome": "x"}}
        assert not a_battle_waits_in(fought)
        assert not a_battle_waits_in({"success": True}) and not a_battle_waits_in(None)

    def test_the_take_back_reads_it_as_a_question(self, board):
        reply = _order(board)
        assert reply.get("requires_input") is True
        assert "requires_input" in TB.QUESTION_KEYS
        assert (reply.get("undo") or {}).get("available") is not True
        # (the battle's own answers keep a kept order; the battle applied closes it:
        # `TestNothingElseMovesTheBoardWhileItWaits`)
        assert "/battle_hand" in TB.KEEPING_POSTS

    def test_the_order_card_says_what_will_happen(self, board):
        from backend.commands import order_quotes
        quote = order_quotes.attack_quote(M.world, M.world.get_marshal("Ney"), M.world.get_marshal("Mack"))
        assert (quote.get("day") or {}).get("hand") is True
        small = order_quotes.attack_quote(M.world, M.world.get_marshal("Massena"),
                                          M.world.get_marshal("ArchdukeCharles"))
        assert not (small.get("day") or {}).get("hand")


class _Transport:
    def __init__(self):
        self.posts = []

    def post(self, path, body):
        self.posts.append((path, dict(body)))
        return {"success": True}

    def get(self, path):
        return {}


class _Digest:
    def __init__(self):
        self.popups = []

    def popup(self, key, summary, choice):
        self.popups.append((key, choice))

    def __getattr__(self, name):
        return lambda *a, **k: None


class TestTheDriverAnswersIt:

    def _answerer(self, **policy):
        from tools import playtest_driver as D
        t, d = _Transport(), _Digest()
        return D.Answerer(t, d, dict(D.POLICY_DEFAULTS) | policy, False), t, d

    def test_the_dial(self):
        from tools import playtest_driver as D
        assert D.BATTLE_HAND_MODES == ("leave", "fight", "cancel")
        assert "battle_hand" in D.POLICY_FLAG_KEYS and "battle_hand" not in D.POLICY_DEFAULTS

    @pytest.mark.parametrize("mode,card,stop", [
        (None, {"action": "leave"}, {"action": "leave"}),
        ("leave", {"action": "leave"}, {"action": "leave"}),
        ("fight", {"action": "fight"}, {"action": "word", "word": {"word": "stand", "part": ""}}),
        ("cancel", {"action": "cancel"}, {"action": "leave"}),
    ])
    def test_a_waiting_battle_is_answered_by_the_dial(self, mode, card, stop):
        answerer, t, d = self._answerer(**({"battle_hand": mode} if mode else {}))
        answerer.begin_post()
        answerer.scan({"success": True, "battle_hand": {"state": "card", "can_cancel": True, "lead": "Ney"}})
        answerer.scan({"success": True, "battle_hand": {"state": "stop", "stop": 1, "lead": "Ney"}})
        assert t.posts == [("/battle_hand", card), ("/battle_hand", stop)]
        assert [key for key, _choice in d.popups] == ["battle_hand", "battle_hand"]

    def test_a_card_that_cannot_be_called_off_is_left_to_the_lead(self):
        answerer, t, _d = self._answerer(battle_hand="cancel")
        answerer.begin_post()
        answerer.scan({"success": True, "battle_hand": {"state": "card", "can_cancel": False}})
        assert t.posts == [("/battle_hand", {"action": "leave"})]

    def test_the_endpoint_declares_its_popup_contract(self):
        from tests.test_pc15_10_b0_petition_channel import TestF7DrainFamily
        assert "/battle_hand" in TestF7DrainFamily.NON_DRAINING


class TestEveryNewWordIsPlain:
    """Golden rule 11: every button, verdict and consequence in everyday words."""

    MACHINE = r"\b(aggressive|cautious|literal|posture|purse|seat|payload|block|stance|dict|None|null)s?\b"

    def _texts(self):
        texts = [bh.WAITS, bh.NOTHING_WAITS, *bh.WING_LINES.values(), *bh.WORD_LABELS.values(),
                 *bh.WORD_SAYS.values()]
        for plan in bh._plans("Ney", [3, 6]):
            texts += [plan["label"], plan["does"]]
        return texts

    def test_no_word_of_the_machine(self):
        for text in self._texts():
            assert "_" not in text and "AP" not in text, text
            assert not re.search(self.MACHINE, text), text
            assert text[0].isupper() and (text.endswith(".") or len(text) < 40), text

    @staticmethod
    def _said(block):
        """Every line of a card or a stop that the player reads."""
        out = [block["message"], block.get("held", ""), *block.get("warnings", []), *block.get("given", [])]
        for corps in block.get("corps", []):
            out += [corps.get("wing_line", ""), corps.get("note", "")]
        for plan in block.get("plans", []):
            out += [plan["label"], plan["does"]]
        for kind in block.get("kinds", []):
            out += [kind["label"], kind["does"], kind.get("why", "")]
            for part in kind.get("parts", []):
                out += [part["label"], part["does"], part.get("why", ""), part.get("place", "")]
        return [text for text in out if text]

    def test_every_line_of_a_real_card_and_of_a_real_stop_is_plain(self, board):
        """The review: the test above read the tables only — never what a card
        and a stop of the game say, nor the refusals."""
        card = _order(board)["battle_hand"]
        refusals = [_answer(board, "surrender")["message"], _word(board, "guard", "centre")["message"],
                    _order(board, "Davout, attack Mack")["message"]]
        stop = _answer(board, "fight")["battle_hand"]
        refusals += [_answer(board, "cancel")["message"], _answer(board, "look")["message"],
                     _answer(board, "fight")["message"], _order(board, "end turn")["message"]]
        after = _word(board, "horse", "left")["battle_hand"]
        lines = self._said(card) + self._said(stop) + self._said(after) + refusals
        assert len(lines) > 60
        for text in lines:
            assert "_" not in text and "  " not in text and not re.search(r"\bAP\b", text), text
            assert not re.search(self.MACHINE, text), text
            assert text[0].isupper() or text[0] in "0123456789", text
        # whichever part can be chosen, no line calls the centre a wing
        for text in self._said(stop):
            assert "wing you choose" not in text, text

    def test_the_natures_are_said_as_every_screen_says_them(self):
        assert set(bh.WING_LINES) == {"aggressive", "cautious", "literal"}
        assert bh.WING_LINES["literal"] == "He does what the plan says, and no more."

    def test_every_word_has_a_label_and_says_what_it_will_do(self):
        assert set(bh.WORD_LABELS) == set(bh.WORD_SAYS) == set(bf.WORDS_TO_A_PART)
        assert bh.WORD_LABELS["back"] == "Tell a wing to give ground"
        assert bh.WORD_SAYS["back"] == ("The part of your line you choose gives ground: far fewer of its men "
                                        "fall, more fall elsewhere, and the enemy gains ground there.")
        assert bh.WORD_SAYS["guns"] == ("Your guns move to where you choose — left, centre or right — and "
                                        "fire from there.")
        assert not [text for text in bh.WORD_SAYS.values() if "wing" in text]      # the centre is no wing

    def test_a_word_closed_everywhere_for_different_reasons_names_each(self):
        """FUNB2-35: it said only "It cannot be given now."."""
        offer = [{"word": "hold", "part": "left", "ok": 0, "why": "No line of yours stands there.", "price": 1},
                 {"word": "hold", "part": "centre", "ok": 0, "why": "He has that word already.", "price": 1},
                 {"word": "hold", "part": "right", "ok": 0, "why": "He has that word already.", "price": 1}]
        kind = bh._kinds(offer, {})[0]
        assert kind["ok"] == 0 and kind["why"] == ("Left: No line of yours stands there. Centre: He has that "
                                                   "word already. Right: He has that word already.")
        same = bh._kinds([dict(row, why="The battle's points are spent.") for row in offer], {})[0]
        assert same["why"] == "The battle's points are spent."


# ═══════════════════════════════════════════════════════════════════════
# 5. FUNB1-12, and the hand on the defence
# ═══════════════════════════════════════════════════════════════════════

THE_LIST_AT_ONCE = "_show_enemy_phase_dialog(response.enemy_phase, turn, wyw)"
THE_LIST_AFTER_THE_MAP = "_pw_play_then_report(response.enemy_phase, turn, wyw)"


def _the_road_to_the_list() -> str:
    """`_on_command_result`, from where it meets an enemy phase to where it
    opens the list — by either road (the enemy's moves played on the map first,
    or at once)."""
    source = read_gd(MAIN, encoding="utf-8")
    handler = source.split("\nfunc _on_command_result(", 1)[1].split("\nfunc ", 1)[0]
    branch = handler.split('\t\tif response.has("enemy_phase"):\n', 1)[1]
    return branch.split(THE_LIST_AT_ONCE, 1)[0]


class TestTheEnemysAttackOpensOnTheFieldFirst:
    """FUNB1-12, LANDED by this session (the user, November 28, 2026: "Yes,
    open it first"). FUN-B1 left a strict pin here on the stretch of
    `main.gd` that leads to the enemy's list; the day that stretch read the
    battle that waits, the pin turned and was replaced — by this plain test,
    and by the claims of `tests/test_funb2_the_hand_on_screen.py`
    (`TestTheEnemysAttackOpensOnTheFieldFirst`: the battle opens before the
    list on both roads, between the map's march and its plaques; the list
    waits for the battle window to close)."""

    def test_the_road_to_the_list_is_where_the_pin_read(self):
        road = _the_road_to_the_list()
        assert THE_LIST_AFTER_THE_MAP in road
        assert "pending_enemy_phase_response = response" in road
        source = read_gd(MAIN, encoding="utf-8")
        assert source.count(THE_LIST_AT_ONCE) == 1 and source.count(THE_LIST_AFTER_THE_MAP) == 1
        # the battle that waits for the player is stashed under this name
        assert "pending_diorama_data = best" in source

    def test_a_dramatic_enemy_attack_opens_on_the_field_before_the_list(self):
        """The pin's own claim, now plain: the road to the list reads the
        battle that waits — and sends it to the field first."""
        road = _the_road_to_the_list()
        assert "pending_diorama_data" in road
        assert "_list_after_the_battle(response.enemy_phase, turn, wyw)" in road


class TestTheHandOnTheDefenceIsHomed:
    """Golden rule 9. The user's answer in Plan Mode (November 28, 2026) to
    "battles that start while the turn turns": "Marshal commands" — and the
    hand there is its own session, homed the same day: row FUN, Session FUN-B4
    "the hand on the defence", after FUN-B3 and before FUN-4
    (`docs/PRE_DEPLOY_PLAN.md` §2 row FUN; `docs/NEXT_SESSION_PROMPT.md`;
    `docs/STATUS.md` ▶ NEXT UP). FUN-B4 LANDED November 30, 2026: its strict pin
    was promoted into `tests/test_funb4_the_hand_on_the_defence.py`, driven
    through End Turn (a battle that comes in the TURN waits for the card). What
    stays here: an enemy attack run on its own, outside any End Turn, is still
    fought as the marshal would — it is no turn's door (and this file holds
    FUN-B4's seam down anyway)."""

    def _the_enemy_attacks(self):
        command = {"marshal": "Mack", "action": "attack", "target": "Ney"}
        with _quiet():
            return M.executor.execute({"success": True, "command": command}, M.game_state)

    def test_today_a_key_battle_the_enemy_brings_is_fought_as_the_marshal_would(self, board):
        result = self._the_enemy_attacks()
        record = (result.get("battle_diorama") or {}).get("battlefield")
        assert result.get("success") and isinstance(record, dict), result.get("message")
        men = sum(c["men"] for side in bf.SIDES for c in record["sides"][side]["corps"])
        assert men >= 50000 and "hand" in record                 # a key battle: both leads hold its points
        assert "asks" not in record["hand"]                      # ... and nobody is asked
        assert all(not w["yours"] for w in record["hand"]["said"])
        assert not bh.waits(M.world)

    def test_the_homing_is_written_where_the_next_session_reads(self):
        plan = (REPO / "docs" / "PRE_DEPLOY_PLAN.md").read_text(encoding="utf-8")
        status = doc_text("STATUS.md")          # the live page and its archives (the diet rule)
        prompt = (REPO / "docs" / "NEXT_SESSION_PROMPT.md").read_text(encoding="utf-8")
        for name, text in (("PRE_DEPLOY_PLAN", plan), ("STATUS", status), ("NEXT_SESSION_PROMPT", prompt)):
            assert "FUN-B4" in text and "the hand on the defence" in text, name

    def test_the_promoted_pin_lives_in_fun_b4s_file(self):
        """The strict xfail that stood here went with FUN-B4's landing: its claim
        is a plain driven test in FUN-B4's own file."""
        text = (REPO / "tests" / "test_funb4_the_hand_on_the_defence.py").read_text(encoding="utf-8")
        assert "def test_a_key_battle_the_enemy_brings_waits_for_the_players_card" in text
