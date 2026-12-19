"""Row FUN, Session FUN-B1 — "the field fights" (November 28, 2026).

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3 and §6 (adopted by the user's "Yes,
start FUN-B1" after "look at the battles please its just numbers ticking");
`SYSTEMS_REFERENCE.md` §243. A field battle of a played 1805 campaign is fought
ON A FIELD — `backend/game_logic/battle_field.py`: three parts and a reserve,
blocks, eight hours — and the resolver's two loss figures are the field's.

1. The field's own laws (no world): the same law as the one throw, the dice,
   the split, the record, the deployment, the natures, the end of the day, the
   words.
2. The seam, the arming, the served campaign — and the suite's own pin.
3. The resolver: with a field the two figures are the field's; without one the
   throw is untouched; the morale law asked during a battle is the law applied
   after it.
4. The attack road, on a served 1805 board with the field raised.
5. A campaign played on the field.
6. The client's seams (source pins; the driven half is
   `tests/test_funb1_the_field_on_screen.py`).

The suite holds the field DOWN (`tests/conftest.py`, INK_IRON_FIELD=0); every
test here that fights on it raises it for itself.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import random
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands.parser import CommandParser
from backend.game_logic import battle_field as bf
from backend.game_logic import combat as cb
from backend.game_logic.campaign_variance import serve_campaign
from backend.models.world_state import WorldState
from tests.conftest import MarshalFactory
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
SCRIPTS = ROOT / "godot-client" / "project-sovereign" / "scripts"


@pytest.fixture(autouse=True)
def _fun_b1s_own_field(monkeypatch):
    """Row FUN, FUN-B6 (December 6-7, 2026). This file pins the field AS
    FUN-B1 BUILT IT, and its later sessions' rules have been read beside it
    ever since without a hold. FUN-B6's seams change what a battle IS (a
    further gun corps at one edge tells less; only a corps of the line covers
    a retreat — the two rules the session's measure kept), so they are held
    DOWN for every test here; their own promises are read in
    `tests/test_funb6_a_further_gun_corps.py` and
    `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    from tests._oct27_seams import hold_down
    hold_down(monkeypatch, FUNB6_SEAMS_DOWN)


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, sovereign=False,
         late=False, rout_at=25):
    return {"name": name, "nation": "France", "men": men, "arm": arm, "nature": nature,
            "nature_shown": "", "morale": morale, "rout_at": rout_at, "lead": lead,
            "sovereign": sovereign, "late": late}


def _setup(attacker, defender, terrain="plains", region="Swabia", hours=8, block_men=8000):
    return {"hours": hours, "block_men": block_men, "region": region, "terrain": terrain,
            "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}


def _fight(attacker, defender, strength, price=(1.0, 1.0), seed=1, routs=(None, None), **kw):
    setup = _setup(attacker, defender, **kw)
    bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
    return bf.fight(setup, bodies, strength, price, rng=random.Random(seed), routs=routs), setup


def _throw(bodies, strength, price):
    a = int(max(1, int(bodies[0] * min(0.6, 0.15 * strength[1] / strength[0]))) * price[0])
    d = int(max(1, int(bodies[1] * min(0.6, 0.15 * strength[0] / strength[1]))) * price[1])
    return a, d


def _floats(node, path="record"):
    if isinstance(node, float):
        yield path
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _floats(value, f"{path}.{key}")
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _floats(value, f"{path}[{index}]")


ULM_A = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("Davout", 15600, nature="cautious"),
         _row("Lannes", 10800, nature="aggressive"), _row("Murat", 13200, arm="cavalry"),
         _row("Napoleon", 6000, sovereign=True)]
ULM_D = [_row("Mack", 52000, lead=True, nature="literal", morale=70)]


# ═══════════════════════════════════════════════════════════════════════
# 1. The field's own laws
# ═══════════════════════════════════════════════════════════════════════

class TestTheSameLawInSpaceAndTime:

    def test_a_day_in_which_nothing_breaks_ends_on_the_throws_figures(self, monkeypatch):
        """Every block in the line, none breaking, no fortune of the hour: eight
        hours on three parts pay what the one throw pays, times the day's tempo."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        a = [_row("A", 24000, lead=True, morale=100)]
        d = [_row("D", 24000, lead=True, morale=100)]
        strength, price = (24000.0, 28800.0), (0.8, 1.1)
        fought, _ = _fight(a, d, strength, price, terrain="open")
        ta, td = _throw((24000, 24000), strength, price)
        assert fought["record"]["gave_way"] == ""
        assert abs(fought["attacker"] - ta * bf.TEMPO) <= max(3, ta * 0.005)
        assert abs(fought["defender"] - td * bf.TEMPO) <= max(3, td * 0.005)

    def test_the_same_dice_fight_the_same_battle(self):
        one, _ = _fight(ULM_A, ULM_D, (114000.0, 62000.0), (0.75, 1.16), seed=7, terrain="hills")
        two, _ = _fight(ULM_A, ULM_D, (114000.0, 62000.0), (0.75, 1.16), seed=7, terrain="hills")
        assert one == two
        others = {json.dumps(_fight(ULM_A, ULM_D, (62000.0, 62000.0), seed=s)[0]["split"], sort_keys=True)
                  for s in range(6)}
        assert len(others) > 1                      # the hour's fortune is the dice's

    def test_one_draw_is_taken_from_the_battles_stream(self):
        """Law 5: however many draws the field makes, the battle's own stream
        moves by ONE — a later roll of the battle never depends on the field."""
        stream, twin = random.Random(11), random.Random(11)
        bf.fight(_setup(ULM_A, ULM_D), (69600, 52000), (114000.0, 62000.0), (0.75, 1.16), rng=stream)
        twin.getrandbits(64)
        assert stream.random() == twin.random()

    def test_on_an_unseeded_board_the_module_stream_moves_by_one_too(self):
        random.seed(5)
        bf.fight(_setup(ULM_A, ULM_D), (69600, 52000), (114000.0, 62000.0), (0.75, 1.16), rng=None)
        after = random.random()
        random.seed(5)
        random.getrandbits(64)
        assert after == random.random()

    def test_a_side_never_loses_more_than_the_throws_cap(self):
        """The one throw caps a side at six tenths of its men, times its price."""
        for seed in range(12):
            fought, _ = _fight([_row("A", 60000, lead=True)], [_row("D", 8000, lead=True, morale=100)],
                               (200000.0, 9000.0), (0.8, 1.3), seed=seed)
            assert fought["defender"] <= int(8000 * bf.DAY_CAP * 1.3) + 1
            assert fought["defender"] <= 8000


class TestTheSplitAndTheRecord:

    def test_the_split_sums_to_the_sides_figure_and_no_corps_bleeds_more_than_it_stood(self):
        for seed in range(10):
            fought, setup = _fight(ULM_A, ULM_D, (114000.0, 62000.0), (0.75, 1.16), seed=seed)
            for side, rows in (("attacker", ULM_A), ("defender", ULM_D)):
                split = fought["split"][side]
                assert sum(split.values()) == fought[side]
                assert set(split) == {r["name"] for r in rows}
                engaged = {c["name"]: c["men"] for c in fought["record"]["sides"][side]["corps"]}
                assert all(0 <= split[name] <= engaged[name] for name in split)
            assert setup["fought"] is fought

    def test_no_corps_is_charged_a_man_more_than_it_brought(self):
        """FUNB1-14 (the review's fuzz): a block's whole-man count let it bleed a
        man more than it stood with — a corps of 50 charged 51. Over corps of
        every size, at prices above one, the split still sums to the side's
        figure and no corps exceeds the men it engaged."""
        checked = 0
        for k in range(160):
            mix = random.Random(k)
            sides = []
            for _side in range(2):
                rows = [_row(f"C{i}", mix.choice((1, 50, 900, 6000, 16000, 30000)), lead=(i == 0),
                             arm=mix.choice(("infantry", "infantry", "cavalry", "artillery")),
                             morale=mix.choice((20, 60, 100)), late=(i > 0 and mix.random() < 0.2))
                        for i in range(mix.randint(1, 5))]
                sides.append(rows)
            strength = (float(mix.choice((800, 9000, 60000, 200000))), float(mix.choice((800, 9000, 60000))))
            price = (mix.choice((0.5, 1.0, 1.6)), mix.choice((0.5, 1.0, 1.6)))
            fought, _ = _fight(sides[0], sides[1], strength, price, seed=k,
                               hours=mix.choice((4, 8, 12)), block_men=mix.choice((2000, 8000, 20000)))
            for side in bf.SIDES:
                split = fought["split"][side]
                assert sum(split.values()) == fought[side] >= 0
                engaged = {c["name"]: c["men"] for c in fought["record"]["sides"][side]["corps"]}
                for name, lost in split.items():
                    assert 0 <= lost <= engaged[name], (k, side, name, lost, engaged[name])
                    checked += 1
        assert checked > 600

    def test_the_guns_behind_the_line_take_half(self):
        """`_distribute_casualties`' rule, kept: a battery beside foot bleeds half
        its share; a battery alone in its part bleeds the whole of it."""
        field = bf._Field(_setup([_row("L", 8000, lead=True)], [_row("D", 8000, lead=True)]),
                          (8000, 8000), (8000.0, 8000.0), (1.0, 1.0), random.Random(1), (None, None))
        foot, guns = bf._Block("x0", 0, 0, "infantry", 8000), bf._Block("x1", 0, 0, "artillery", 8000)
        field._bleed(0, [foot, guns], 900.0)
        assert round(foot.lost) == 600 and round(guns.lost) == 300
        alone = bf._Block("x2", 0, 0, "artillery", 8000)
        field._bleed(0, [alone], 900.0)
        assert round(alone.lost) == 900

    def test_the_record_is_ints_and_strings_only(self):
        """The tableau's payload is not float-stripped: a float would reach Godot."""
        for seed in range(6):
            fought, _ = _fight(ULM_A, ULM_D, (114000.0, 62000.0), (0.75, 1.16), seed=seed, terrain="forest")
            assert list(_floats(fought["record"])) == []
            json.dumps(fought["record"])

    def test_the_record_tells_every_hour_fought_and_every_block_in_each(self):
        fought, _ = _fight(ULM_A, ULM_D, (114000.0, 62000.0), (0.75, 1.16), seed=3)
        rec = fought["record"]
        assert rec["v"] == bf.RECORD_VERSION and rec["parts"] == list(bf.PARTS)
        assert [t["hour"] for t in rec["timeline"]] == list(range(1, rec["ended"] + 1))
        for hour in rec["timeline"]:
            assert set(hour["blocks"]) == set(rec["blocks"])
            assert set(hour["push"]) == set(bf.PARTS)
            assert all(-100 <= v <= 100 for v in hour["push"].values())
            assert isinstance(hour["said"], str) and hour["said"]
            for men, mood, at in hour["blocks"].values():
                assert mood in (bf.STEADY, bf.WAVERING, bf.BROKEN)
                assert at in bf.PARTS + (bf.RESERVE, bf.OFF, bf.REAR)
        last = rec["timeline"][-1]["blocks"]
        lost = {"attacker": 0, "defender": 0}
        for block, row in rec["blocks"].items():
            lost[row["side"]] += row["men"] - last[block][0]
        # the blocks' own count and the side's figure agree to a man a block
        assert abs(lost["attacker"] - fought["attacker"]) <= len(rec["blocks"])
        assert abs(lost["defender"] - fought["defender"]) <= len(rec["blocks"])


class TestTheDeployment:

    def _open(self, attacker, defender):
        fought, _ = _fight(attacker, defender, (50000.0, 50000.0), seed=1)
        rec = fought["record"]
        return rec, {c["name"]: [rec["blocks"][b]["at"] for b in c["blocks"]]
                     for side in bf.SIDES for c in rec["sides"][side]["corps"]}

    def test_the_lead_in_the_centre_the_next_two_on_the_wings_the_rest_behind(self):
        a = [_row("Lead", 16000, lead=True), _row("Big", 24000), _row("Mid", 16000),
             _row("Small", 8000), _row("Horse", 16000, arm="cavalry"), _row("Guard", 8000, sovereign=True)]
        _rec, at = self._open(a, [_row("D", 24000, lead=True)])
        assert set(at["Lead"]) == {"centre"}
        assert set(at["Big"]) == {"right"} and set(at["Mid"]) == {"left"}
        assert set(at["Small"]) == set(at["Horse"]) == set(at["Guard"]) == {"reserve"}

    def test_the_defenders_own_right_faces_the_attackers_left(self):
        """The parts are named in the attacker's frame: the defender's second
        corps takes HIS right, which is the field's left."""
        d = [_row("Lead", 8000, lead=True), _row("Second", 10000), _row("Third", 8000)]
        _rec, at = self._open([_row("A", 24000, lead=True)], d)
        assert at["Lead"] == ["centre"]
        assert at["Second"] == ["left"] and at["Third"] == ["right"]
        a = [_row("Lead", 8000, lead=True), _row("Second", 10000), _row("Third", 8000)]
        _rec, at = self._open(a, [_row("D", 24000, lead=True)])
        assert at["Second"] == ["right"] and at["Third"] == ["left"]

    def test_a_line_of_three_blocks_leaves_no_part_empty(self):
        _rec, at = self._open([_row("A", 24000, lead=True)], [_row("D", 32000, lead=True)])
        assert sorted(at["A"]) == ["centre", "left", "right"]
        assert sorted(at["D"]) == ["centre", "centre", "left", "right"]

    def test_a_small_force_holds_the_centre(self):
        _rec, at = self._open([_row("A", 14000, lead=True)], [_row("D", 6000, lead=True)])
        assert at["A"] == ["centre", "centre"] and at["D"] == ["centre"]

    def test_three_corps_spare_a_reserve_when_the_line_can(self):
        a = [_row("Lead", 16000, lead=True), _row("Two", 16000), _row("Three", 8000)]
        _rec, at = self._open(a, [_row("D", 24000, lead=True)])
        assert set(at["Three"]) == {"reserve"}
        assert {"left", "centre", "right"} <= set(at["Lead"]) | set(at["Two"])

    def test_a_corps_that_came_up_at_the_last_hour_enters_then(self):
        a = [_row("Lead", 24000, lead=True, nature="aggressive", morale=100),
             _row("Late", 16000, late=True, morale=100)]
        fought, _ = _fight(a, [_row("D", 30000, lead=True, morale=100)], (40000.0, 40000.0), seed=2,
                           terrain="open")
        rec = fought["record"]
        late = [c for c in rec["sides"]["attacker"]["corps"] if c["name"] == "Late"][0]
        assert late["late"] == bf.LATE_HOUR
        for hour in rec["timeline"]:
            places = {hour["blocks"][b][2] for b in late["blocks"]}
            if hour["hour"] < bf.LATE_HOUR:
                assert places == {bf.OFF}
            else:
                assert bf.OFF not in places
        arrived = [e for h in rec["timeline"] for e in h["events"] if e["t"] == "arrive"]
        assert [e["corps"] for e in arrived] == ["Late"]


class TestTheCommandersNature:
    """A commander feeds his reserve by his nature; nothing else differs (golden rule 5)."""

    def _first_commit(self, nature, seed=1):
        a = [_row("Lead", 24000, lead=True, nature=nature, morale=100), _row("Horse", 8000, arm="cavalry",
                                                                          morale=100)]
        fought, _ = _fight(a, [_row("D", 24000, lead=True, morale=100)], (32000.0, 32000.0), seed=seed,
                           terrain="open")
        for hour in fought["record"]["timeline"]:
            if any(e["t"] == "commit" and e["side"] == "attacker" for e in hour["events"]):
                return hour["hour"]
        return 0

    def test_a_bold_man_sends_his_reserve_in_early(self):
        assert self._first_commit("aggressive") == 2

    def test_a_careful_man_keeps_it_until_his_line_is_shaken_or_the_fifth_hour(self):
        assert self._first_commit("cautious") == 5

    def test_any_other_man_feeds_it_from_mid_day(self):
        assert self._first_commit("literal") == 4
        assert self._first_commit("") == 4


class TestTheEndOfTheDay:

    def test_an_army_gives_way_when_the_resolvers_law_says_it_would_rout(self):
        asked = []

        def law(own, his):
            asked.append((own, his))
            return len(asked) >= 3                     # the third hour

        fought, _ = _fight([_row("A", 24000, lead=True, morale=100)],
                           [_row("D", 24000, lead=True, morale=100)], (30000.0, 30000.0),
                           routs=(None, law), terrain="open")
        rec = fought["record"]
        assert rec["gave_way"] == "defender"
        hours = {e["t"]: h["hour"] for h in rec["timeline"] for e in h["events"]}
        assert hours["give_way"] == 3
        assert rec["ended"] == 3 + bf.ROUT_HOURS
        assert all(e["t"] == "pursue" for h in rec["timeline"][3:] for e in h["events"])
        last = rec["timeline"][-1]["blocks"]
        assert all(last[b][1] == bf.BROKEN and last[b][2] == bf.REAR
                   for b, row in rec["blocks"].items() if row["side"] == "defender")
        assert rec["why"] == "D's army gave way in the third hour under its losses."

    def test_what_is_left_of_the_days_price_is_settled_in_the_rout(self, monkeypatch):
        """An army that gives way early has not fought the day out: the beaten
        side pays LOSER_REST of what was left of its price, the victor
        VICTOR_REST of his."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        strength, price = (30000.0, 30000.0), (1.0, 1.0)
        fought, _ = _fight([_row("A", 24000, lead=True, morale=100)],
                           [_row("D", 24000, lead=True, morale=100)], strength, price,
                           routs=(None, lambda own, his: True), terrain="open")
        day = 24000 * bf.DAY_RATE * bf.TEMPO            # either side's price for the whole day
        assert fought["record"]["gave_way"] == "defender"
        assert abs(fought["defender"] - day * (1 / 8 + 7 / 8 * bf.LOSER_REST)) <= 4
        assert abs(fought["attacker"] - day * (1 / 8 + 7 / 8 * bf.VICTOR_REST)) <= 4

    def test_the_beaten_army_is_seen_breaking_in_the_hour_it_gives_way(self):
        fought, _ = _fight([_row("A", 24000, lead=True, morale=100)],
                           [_row("D", 24000, lead=True, morale=100)], (30000.0, 30000.0),
                           routs=(None, lambda own, his: True), hours=4, terrain="open")
        rec = fought["record"]
        gave = [h for h in rec["timeline"] if any(e["t"] == "give_way" for e in h["events"])]
        assert len(gave) == 1 and gave[0]["hour"] == 1
        assert all(gave[0]["blocks"][b][1] == bf.BROKEN and gave[0]["blocks"][b][2] == bf.REAR
                   for b, row in rec["blocks"].items() if row["side"] == "defender")
        assert all(gave[0]["blocks"][b][1] != bf.BROKEN
                   for b, row in rec["blocks"].items() if row["side"] == "attacker")


class TestNoVerdictTheGameDoesNotGive:
    """FUNB1-4 (law 7). The first staged defence showed Bernadotte's army
    running on the field while the game said "Neither line gives way: the day
    hangs"; the kept battles put that at 31 in 100. Who leaves the field is the
    resolver's morale law's to say, and nothing else's."""

    def test_a_line_driven_in_and_a_wing_gone_is_not_a_rout(self):
        """No law says he routs: his centre is carried, his line taken in flank
        — and his army is on the field at dusk."""
        a = [_row("A", 40000, lead=True, nature="aggressive", morale=100)]
        d = [_row("D", 24000, lead=True, morale=30)]
        for seed in range(8):
            fought, _ = _fight(a, d, (120000.0, 20000.0), (0.5, 1.2), seed=seed,
                               routs=(lambda own, his: False, lambda own, his: False))
            rec = fought["record"]
            assert rec["gave_way"] == "" and rec["spent"] == "" and rec["ended"] == 8
            assert any(e["t"] == "carry" and not e["open"] for h in rec["timeline"] for e in h["events"])
            assert not any(e["t"] in ("give_way", "pursue") for h in rec["timeline"] for e in h["events"])
            assert rec["why"].endswith("was driven in, but his army held till night.")
            assert rec["why"].startswith("D's ")

    def test_the_last_of_a_line_wavers_and_stands(self):
        """Law 7(b): one block against five, bled past the point a block is
        spent — it wavers, and it is in the line at the last hour."""
        a = [_row("A", 40000, lead=True, morale=100)]
        d = [_row("D", 8000, lead=True, morale=30)]
        for seed in range(8):
            fought, _ = _fight(a, d, (150000.0, 6000.0), (0.5, 1.3), seed=seed)
            rec = fought["record"]
            last = rec["timeline"][-1]["blocks"]
            (block,) = [b for b, row in rec["blocks"].items() if row["side"] == "defender"]
            assert last[block][1] == bf.WAVERING and last[block][2] in bf.PARTS
            assert not any(e["t"] == "break" and e["side"] == "defender"
                           for h in rec["timeline"] for e in h["events"])

    def test_only_the_last_block_is_held_to_the_line(self):
        d = [_row("D", 32000, lead=True, morale=30)]
        fought, _ = _fight([_row("A", 40000, lead=True, morale=100)], d, (150000.0, 20000.0),
                           (0.5, 1.3), seed=1)
        rec = fought["record"]
        last = rec["timeline"][-1]["blocks"]
        mine = [b for b, row in rec["blocks"].items() if row["side"] == "defender"]
        assert len(mine) == 4
        assert sum(1 for b in mine if last[b][1] != bf.BROKEN) == 1
        assert sum(1 for h in rec["timeline"] for e in h["events"]
                   if e["t"] == "break" and e["side"] == "defender") == 3

    def test_a_break_the_days_losses_do_not_bear_out_is_fought_again(self):
        """Law 7(c). This law sends him off only while his losses are in a
        window: he would go in the third hour — and, paying the rest of the
        day's price as he ran, he would end above the window, where the game
        finds him standing. So he does not go."""
        window = (2500, 4000)
        asked = []

        def law(own, his):
            asked.append(own)
            return window[0] <= own < window[1]

        setup = _setup([_row("A", 24000, lead=True, morale=100)],
                       [_row("D", 24000, lead=True, morale=100)], terrain="open")
        fought = bf.fight(setup, (24000, 24000), (36000.0, 24000.0), (1.0, 1.0),
                          rng=random.Random(2), routs=(None, law))
        rec = fought["record"]
        assert any(window[0] <= own < window[1] for own in asked)     # he would have gone
        assert rec["gave_way"] == "" and fought["defender"] >= window[1]
        assert not law(fought["defender"], fought["attacker"])        # ... and the game holds him
        assert not any(e["t"] == "give_way" for h in rec["timeline"] for e in h["events"])

    def test_a_later_hour_the_losses_do_bear_out_is_the_hour_he_goes(self):
        """The same law with a second window at the day's end: he holds through
        the first, and gives way where the final losses agree."""
        def law(own, his):
            return 2500 <= own < 3000 or own >= 5200

        setup = _setup([_row("A", 24000, lead=True, morale=100)],
                       [_row("D", 24000, lead=True, morale=100)], terrain="open")
        fought = bf.fight(setup, (24000, 24000), (36000.0, 24000.0), (1.0, 1.0),
                          rng=random.Random(2), routs=(None, law))
        rec = fought["record"]
        assert rec["gave_way"] == "defender" and law(fought["defender"], fought["attacker"])

    def test_the_second_fight_is_on_the_same_dice(self):
        """However many times the day is fought, the battle's stream moves by one."""
        def law(own, his):
            return 2500 <= own < 4000

        stream, twin = random.Random(2), random.Random(2)
        setup = _setup([_row("A", 24000, lead=True, morale=100)],
                       [_row("D", 24000, lead=True, morale=100)], terrain="open")
        bf.fight(setup, (24000, 24000), (36000.0, 24000.0), (1.0, 1.0), rng=stream, routs=(None, law))
        twin.getrandbits(64)
        assert stream.random() == twin.random()

    def test_through_the_resolver_the_field_and_the_game_say_the_same(self):
        """The whole of it, end to end: over a spread of odds, morale and dice,
        the army the field shows giving way is the army the resolver forces to
        retreat — and no other."""
        seen = {"attacker": 0, "defender": 0, "": 0}
        for k in range(120):
            mix = random.Random(k)
            a, d = _pair()
            a.strength = mix.choice((12000, 24000, 40000, 60000))
            d.strength = mix.choice((12000, 24000, 40000, 60000))
            a.morale = mix.choice((35, 50, 70, 95))
            d.morale = mix.choice((35, 50, 70, 95))
            setup = bf.setup(None, "Swabia", mix.choice(("open", "hills", "forest")),
                             [bf.corps_row(a, a.strength, True, False)],
                             [bf.corps_row(d, d.strength, True, False)])
            with _quiet():
                result = cb.CombatResolver().resolve_battle(a, d, terrain=setup["terrain"],
                                                            rng=random.Random(k), field=setup)
            rec = setup["fought"]["record"]
            shown = {side: rec["gave_way"] == side or rec["spent"] == side for side in bf.SIDES}
            for side, marshal in (("attacker", a), ("defender", d)):
                sent = bool(result[side]["forced_retreat"]) or marshal.strength <= 0
                assert sent == shown[side], (k, side, result["outcome"], rec["gave_way"], rec["spent"])
            seen[rec["gave_way"]] += 1
        assert seen["attacker"] >= 5 and seen["defender"] >= 15 and seen[""] >= 15, seen

    def test_the_module_says_its_seventh_law(self):
        source = (ROOT / "backend" / "game_logic" / "battle_field.py").read_text(encoding="utf-8")
        assert "7. The field never shows a verdict the game does not give (FUNB1-4)." in source
        gives = source[source.index("    def _gives_way("):source.index("    def _break_up(")]
        assert "self.would_rout(side)" in gives and "carried" not in gives and "stood" not in gives

    def test_neither_breaking_the_day_ends_at_night(self):
        fought, _ = _fight([_row("A", 24000, lead=True, morale=100)],
                           [_row("D", 24000, lead=True, morale=100)], (24000.0, 28000.0), terrain="open")
        rec = fought["record"]
        assert rec["gave_way"] == "" and rec["ended"] == 8
        assert rec["timeline"][-1]["events"][-1] == {"t": "night"} or \
            {"t": "night"} in rec["timeline"][-1]["events"]
        assert rec["why"] == "Neither line broke before night."


class TestTheThrowsWeightIsTheFieldsWeight:
    """FUNB1-5. The first fresh harvest missed the rule by a third in two
    bands, and the battles that flipped were the same battles every time —
    three flaws, each of which gave or took weight the game had not."""

    def _day(self, attacker, defender, strength, price=(1.0, 1.0), **kw):
        fought, _ = _fight(attacker, defender, strength, price, **kw)
        bodies = (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))
        return fought, _throw(bodies, strength, price)

    def test_the_ground_adds_nothing_where_the_defender_stands_in_one_part(self, monkeypatch):
        """A defender whose whole line is in the centre: whether the heights
        lie there or not, the day ends on the throw's figures. Unscaled, he had
        a fifth more than the game gave him where they did, a tenth less where
        they did not."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        a = [_row("A", 16000, lead=True, morale=100)]
        d = [_row("D", 16000, lead=True, morale=100)]
        seen = set()
        for region in ("Swabia", "Vienna", "Milan", "Tyrol", "Bavaria", "Bohemia", "Saxony", "Lorraine"):
            seen.add(bf.ground_of("mountains", region)["features"]["centre"])
            fought, (ta, td) = self._day(a, d, (16000.0, 24000.0), (0.8, 0.7), terrain="mountains",
                                         region=region)
            assert fought["record"]["gave_way"] == ""
            assert abs(fought["attacker"] - ta * bf.TEMPO) <= ta * 0.01 + 3, region
            assert abs(fought["defender"] - td * bf.TEMPO) <= td * 0.01 + 3, region
        assert seen == {"heights", "pass"}              # both kinds of centre were fought on

    def test_where_he_stands_in_all_three_the_ground_still_tells(self, monkeypatch):
        """... and it is still ground: the part that holds the heights bleeds
        its attacker more than the parts that do not."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        field = bf._Field(_setup([_row("A", 24000, lead=True, morale=100)],
                                 [_row("D", 24000, lead=True, morale=100)],
                                 terrain="mountains", region="Swabia"),
                          (24000, 24000), (24000.0, 24000.0), (1.0, 1.0), random.Random(1), (None, None))
        high = [p for p in bf.PARTS if field.ground["features"][p] == "heights"]
        assert len(high) == 1
        low = [p for p in bf.PARTS if p not in high]
        assert field.edge[high[0]] > 1.0 > field.edge[low[0]] == field.edge[low[1]]
        stand = {p: sum(b.men0 for b in field._engaged(1, p)) for p in bf.PARTS}
        mean = sum(field.edge[p] * stand[p] for p in bf.PARTS) / sum(stand.values())
        assert abs(mean - 1.0) < 1e-9                   # it averages one over where he stands

    def test_a_corps_that_came_up_late_brings_the_weight_the_game_counts(self, monkeypatch):
        """The game cuts a late corps' weight for its lateness and then counts
        it for the whole battle. On the field it goes straight into the line at
        its hour and gives in the hours left what the line gave in the day: the
        enemy's losses are the throw's. Fed in from the reserve a block an
        hour, it brought a third of that."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        a = [_row("Lead", 16000, lead=True, morale=100), _row("Late", 16000, late=True, morale=100)]
        d = [_row("D", 32000, lead=True, morale=100)]
        fought, (_ta, td) = self._day(a, d, (32000.0, 32000.0), terrain="open")
        rec = fought["record"]
        assert rec["gave_way"] == ""
        assert abs(fought["defender"] - td * bf.TEMPO) <= td * 0.03
        late = [c for c in rec["sides"]["attacker"]["corps"] if c["name"] == "Late"][0]
        at_its_hour = rec["timeline"][bf.LATE_HOUR - 1]
        assert all(at_its_hour["blocks"][b][2] in bf.PARTS for b in late["blocks"])   # the line, not the reserve
        (came,) = [e for h in rec["timeline"] for e in h["events"] if e["t"] == "arrive"]
        assert came["corps"] == "Late" and came["part"] in bf.PARTS
        assert at_its_hour["said"].startswith("Late comes up late in the day and goes in ")

    def test_a_corps_already_shaken_fights_before_it_breaks(self):
        """A corps at morale 10 stands in the line at dawn — wavering — and
        breaks when it has bled, not in the first hour before a shot. The one
        throw counts its whole weight."""
        a = [_row("A", 16000, lead=True, morale=100)]
        d = [_row("Lead", 8000, lead=True, morale=100), _row("Shaken", 8000, morale=10),
             _row("Third", 8000, morale=100)]
        for seed in range(6):
            fought, _ = _fight(a, d, (16000.0, 30000.0), seed=seed, terrain="open")
            rec = fought["record"]
            shaken = [c for c in rec["sides"]["defender"]["corps"] if c["name"] == "Shaken"][0]
            (block,) = shaken["blocks"]
            first = rec["timeline"][0]
            assert first["blocks"][block][1] == bf.WAVERING          # it wavers from the first hour ...
            assert not any(e["t"] == "break" for e in first["events"])   # ... and it does not run in it
            for hour in rec["timeline"]:
                broke = [e for e in hour["events"] if e["t"] == "break" and e.get("block") == block]
                if broke:
                    lost = rec["blocks"][block]["men"] - hour["blocks"][block][0]
                    assert lost >= rec["blocks"][block]["men"] * bf.DAWN_NERVE / (bf.NERVE_PER_LOSS * 100.0) * 0.5


class TestTheGround:

    def test_the_ground_is_the_provinces_own(self):
        assert bf.ground_of("hills", "Swabia") == bf.ground_of("hills", "Swabia")
        where = {bf.ground_of("hills", name)["features"]["centre"] for name in
                 ("Swabia", "Vienna", "Milan", "Tyrol", "Bavaria", "Bohemia", "Saxony", "Lorraine")}
        assert where == {"ridge", "slope"}              # the ridge lies in different parts of different fields

    def test_the_grounds_edges_average_one(self):
        """The ground moves the defender's advantage between the parts; the
        resolver's terrain bonus is the whole of it."""
        for kind in bf._GROUND:
            edge = bf.ground_of(kind, "Swabia")["edge"]
            assert sum(edge.values()) == 300, kind
            assert all(isinstance(v, int) for v in edge.values())
        assert set(bf.ground_of("open", "x")["features"].values()) == {"open"}


class TestTheWords:
    """Golden rule 11: everyday words; names as the map shows them; no key of the code."""

    BANNED = ("attacker", "defender", "a0", "d0", "centre_", "None", "morale", "modifier",
              "sector", "AP", "rout_at", "cavalry", "infantry")

    def _lines(self):
        out = []
        for seed in range(25):
            a = [_row("Ney", 24000, lead=True, nature="aggressive"), _row("ArchdukeCharles", 16000),
                 _row("Murat", 8000, arm="cavalry"), _row("Late", 8000, late=True)]
            d = [_row("Mack", 30000, lead=True, nature="cautious", morale=60), _row("ArchdukeJohn", 12000,
                                                                                    morale=60)]
            ratio = (20000.0 + seed * 9000.0, 60000.0)
            fought, _ = _fight(a, d, ratio, (0.8, 1.1), seed=seed, terrain=list(bf._GROUND)[seed % 6])
            rec = fought["record"]
            out.append((rec, [h["said"] for h in rec["timeline"]] + [rec["why"]]))
        return out

    def test_every_hour_has_a_plain_line_and_no_two_running_hours_say_the_same(self):
        for rec, lines in self._lines():
            said = lines[:-1]
            assert all(line.endswith(".") and line[0].isupper() for line in lines), lines
            assert all(said[i] != said[i + 1] for i in range(len(said) - 1)), said
            for line in lines:
                assert not any(word in line for word in self.BANNED), line
                assert "  " not in line and "'s's" not in line

    def _many(self):
        """A wide spread of battles for the words: every nature, arm, ground and odds."""
        for seed in range(140):
            mix = random.Random(1000 + seed)
            a = [_row("Ney", mix.choice((16000, 32000)), lead=True, nature=mix.choice(("aggressive", "cautious", "")),
                      morale=mix.choice((40, 70, 100))),
                 _row("Lannes", mix.choice((8000, 24000)), morale=mix.choice((30, 80))),
                 _row("Murat", 16000, arm="cavalry"), _row("Davout", 16000, late=mix.random() < 0.4),
                 _row("Napoleon", 8000, sovereign=True)]
            d = [_row("ArchdukeCharles", mix.choice((16000, 32000)), lead=True, nature=mix.choice(("cautious", "")),
                      morale=mix.choice((30, 60, 100))),
                 _row("Doctorov", mix.choice((8000, 24000)), morale=mix.choice((30, 80))),
                 _row("Bagration", 16000, arm="cavalry")]
            strength = (float(mix.choice((40000, 90000, 200000))), float(mix.choice((40000, 90000, 200000))))
            law = (lambda own, his, _m=mix.choice((0.2, 0.35, 9.0)): own > 96000 * _m,
                   lambda own, his, _m=mix.choice((0.2, 0.35, 9.0)): own > 56000 * _m)
            fought, _ = _fight(a, d, strength, (0.8, 1.1), seed=seed, routs=law,
                               terrain=list(bf._GROUND)[seed % 6])
            yield fought["record"]

    def test_a_line_says_part_where_only_part_broke(self):
        """FUNB1-16 (the review): a corps stands as one to four blocks and they
        break one at a time; "Charles's centre breaks and runs" was said of one
        block in four. The line says the whole only where the whole went."""
        seen = {"Part of": 0, "whole wing": 0, "Some of": 0, "whole corps": 0}
        for rec in self._many():
            leads = {side: bf.humanize_entity_name(rec["sides"][side]["lead"]) for side in bf.SIDES}
            for hour in rec["timeline"]:
                said, now = hour["said"], hour["blocks"]
                if "break" not in said or "gives way" in said:
                    continue
                for side in bf.SIDES:
                    mine = {b: row for b, row in rec["blocks"].items() if row["side"] == side}
                    for wing in ("left", "centre", "right"):
                        part = wing if side == "attacker" or wing == "centre" else {"left": "right", "right": "left"}[wing]
                        standing = [b for b in mine if now[b][2] == part and now[b][1] != bf.BROKEN]
                        if said == f"Part of {leads[side]}'s {wing} breaks and runs.":
                            assert standing, (said, hour["hour"])
                            seen["Part of"] += 1
                        if said == f"{leads[side]}'s {wing} breaks and runs.":
                            assert not standing, (said, hour["hour"])
                            seen["whole wing"] += 1
                    for corps in rec["sides"][side]["corps"]:
                        name = bf.humanize_entity_name(corps["name"])
                        standing = [b for b in corps["blocks"]
                                    if now[b][1] != bf.BROKEN and now[b][2] in bf.PARTS + (bf.RESERVE,)]
                        if said == f"Some of {name}'s men break and run.":
                            assert standing, (said, hour["hour"])
                            seen["Some of"] += 1
                        if said == f"{name}'s men break and run.":
                            assert not standing, (said, hour["hour"])
                            seen["whole corps"] += 1
        # (a lead's WHOLE wing going is told by the line that outranks it — the
        # enemy "takes" that wing — so that form is read off the field itself)
        assert seen["Part of"] and seen["Some of"] and seen["whole corps"], seen
        field = bf._Field(_setup([_row("Ney", 24000, lead=True)], [_row("Mack", 24000, lead=True)]),
                          (24000, 24000), (24000.0, 24000.0), (1.0, 1.0), random.Random(1), (None, None))
        centre = [b for b in field._of(0) if b.at == "centre"]
        if len(centre) < 2:                             # make it two for the reading
            other = [b for b in field._of(0) if b.at != "centre"][0]
            other.at = "centre"
            centre.append(other)
        event = {"t": "break", "side": "attacker", "block": centre[0].id, "corps": "Ney", "part": "centre"}
        centre[0].mood, centre[0].at = bf.BROKEN, bf.REAR
        assert bf._line_for(field, event) == "Part of Ney's centre breaks and runs."
        for b in centre[1:]:
            b.mood, b.at = bf.BROKEN, bf.REAR
        assert bf._line_for(field, event) == "Ney's centre breaks and runs."
        steady = [b for b in field._of(1) if b.at in bf.PARTS]
        waver = {"t": "waver", "side": "defender", "block": steady[0].id, "corps": "Mack", "part": steady[0].at}
        steady[0].mood = bf.WAVERING
        here = [b for b in steady if b.at == steady[0].at]
        wing = "centre" if steady[0].at == "centre" else {"left": "right", "right": "left"}[steady[0].at]
        expect = f"Mack's {wing} wavers." if len(here) == 1 else f"Part of Mack's {wing} wavers."
        assert bf._line_for(field, waver) == expect

    def test_the_reviews_words(self):
        """FUNB1-17 (the review): a sentence that lost its noun ("gave way in
        the fifth."), "his left" (whose?), "at the last hour" under a clock that
        reads hour 6 of 8, a charge at a "wavering" wing that had only broken
        blocks, "carries", "taken in flank", "spent"."""
        lines = [line for rec in self._many() for line in [h["said"] for h in rec["timeline"]] + [rec["why"]]]
        text = "\n".join(lines)
        assert len(lines) > 900
        assert not re.search(r" in the (first|second|third|fourth|fifth|sixth|seventh|eighth)\.", text)
        assert re.search(r"; his army gave way in the \w+ hour\.", text)
        for stale in (" his left", " his right", "at the last hour", "wavering", " carries ",
                      "taken in flank", "spent", "with it."):
            assert stale not in text, stale
        for fresh in ("late in the day and goes in", " in on the ", " in at the centre", " takes ",
                      "hit in the flank", "shaken", "Night falls; neither army has left the field."):
            assert fresh in text, fresh
        source = (ROOT / "backend" / "game_logic" / "battle_field.py").read_text(encoding="utf-8")
        assert "was worn out as well, and left the field too." in source

    def test_names_are_as_the_map_shows_them(self):
        seen = " ".join(line for _rec, lines in self._lines() for line in lines)
        assert "Archduke Charles" in seen or "Archduke John" in seen
        assert "ArchdukeCharles" not in seen and "ArchdukeJohn" not in seen

    def test_the_line_that_says_why_is_true_of_the_record(self):
        for rec, lines in self._lines():
            why = lines[-1]
            if not rec["gave_way"]:
                carried = [e for h in rec["timeline"] for e in h["events"]
                           if e["t"] == "carry" and not e["open"]]
                if not carried:
                    assert why == "Neither line broke before night."
                else:
                    assert why.endswith("held till night.")
                continue
            loser = rec["sides"][rec["gave_way"]]["lead"]
            assert why.startswith(bf.humanize_entity_name(loser) + "'s ")
            assert "gave way" in why


# ═══════════════════════════════════════════════════════════════════════
# 2. The seam, the arming, the served campaign
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeamAndTheArming:

    def test_the_seam_list_and_its_fold(self, monkeypatch):
        import importlib
        from tests._funb1_seams import FUNB1_SEAM_FUNCTIONS, FUNB1_SEAMS_DOWN
        from tests._oct27_seams import OCT27_SEAMS_DOWN
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        for _row_id, module, name in FUNB1_SEAM_FUNCTIONS:
            fn = getattr(importlib.import_module(module), name)
            assert callable(fn) and fn() is True
        assert all(spec in OCT27_SEAMS_DOWN for spec in FUNB1_SEAMS_DOWN)

    def test_the_suite_holds_the_field_down(self):
        """The pin of `tests/conftest.py`: every served 1805 board of the suite
        was recorded on the one throw; the environment reaches a child process."""
        assert os.environ.get("INK_IRON_FIELD") == "0"
        assert bf.the_field_fights() is False
        text = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
        assert 'os.environ["INK_IRON_FIELD"] = "0"' in text
        assert 'monkeypatch.setenv("INK_IRON_FIELD", "0")' in text

    def test_the_seam_is_a_function_and_no_lever(self):
        source = (ROOT / "backend" / "game_logic" / "battle_field.py").read_text(encoding="utf-8")
        assert "def the_field_fights() -> bool:" in source
        assert not re.search(r"^[A-Z][A-Z0-9_]{3,}\s*(?::\s*bool)?\s*=\s*(True|False)\s*(#.*)?$", source, re.M)

    def test_it_takes_the_seam_the_block_and_a_served_campaign(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        with _quiet():
            world = WorldState.from_scenario(str(SCENARIO))
            bare = WorldState()
        assert bf.armed(world) and bf.rule(world, "hours") == 8 and bf.rule(world, "block_men") == 8000
        assert bf.fights(world) is False                # a harness's own world keeps the one throw
        serve_campaign(world)
        assert bf.fights(world) is True
        monkeypatch.setattr(bf, "the_field_fights", lambda: False)
        assert bf.fights(world) is False
        monkeypatch.undo()
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        serve_campaign(bare)
        assert not bf.armed(bare) and bf.fights(bare) is False
        assert "battlefield" not in (bare.moments or {})   # nothing is written where none is authored
        assert bf.fights(None) is False

    def test_the_store_rides_the_save_and_an_old_save_gains_it(self):
        from backend import save_manager
        with _quiet():
            world = WorldState.from_scenario(str(SCENARIO))
            again = WorldState.from_dict(json.loads(json.dumps(world.to_dict(), default=str)))
        assert again.moments["battlefield"] == {"block": {"hours": 8, "block_men": 8000}}
        del again.moments["battlefield"]                # a save from before the field
        assert not bf.armed(again)
        save_manager._backfill_battlefield(again)
        assert bf.armed(again)
        source = (ROOT / "backend" / "save_manager.py").read_text(encoding="utf-8")
        assert "(_QUESTIONS, _AWAKENING, _CROWNS, _GOALS, _BATTLEFIELD)" in source   # FUN3-4's lesson

    def test_the_validator_knows_the_block(self):
        from backend.modding.validator import validate_scenario
        data = json.loads(SCENARIO.read_text(encoding="utf-8"))
        assert data["battlefield"] == {"hours": 8, "block_men": 8000}

        def errors(block):
            copy_ = copy.deepcopy(data)
            copy_["battlefield"] = block
            with _quiet():
                result = validate_scenario(copy_)
            return [str(e) for e in result.errors if "battlefield" in str(e)]

        assert errors({"hours": 8, "block_men": 8000}) == []
        assert errors({}) == []
        assert len(errors({"hours": 99})) == 1
        assert len(errors({"days": 3})) == 1
        assert len(errors([8])) == 1
        assert bf.clean_block({"hours": 99, "block_men": 1}) == {"hours": 12, "block_men": 2000}
        assert bf.clean_block(None) is None and bf.clean_block([]) is None
        # FUNB1-13 (the review): a hand-edited save's `Infinity` is a float JSON
        # reads; the block falls back to its default and the load does not stop
        odd = json.loads('{"hours": Infinity, "block_men": NaN}')
        assert bf.clean_block(odd) == {"hours": 8, "block_men": 8000}
        assert bf.clean_block({"hours": "eight", "block_men": True}) == {"hours": 8, "block_men": 8000}

    def test_the_block_is_documented(self):
        assert "| `battlefield` |" in (ROOT / "docs" / "MODDING_FORMAT.md").read_text(encoding="utf-8")
        assert "moments.battlefield" in (ROOT / "docs" / "SAVE_FORMAT_REFERENCE.md").read_text(encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════
# 3. The resolver
# ═══════════════════════════════════════════════════════════════════════

def _pair():
    a = MarshalFactory.infantry(name="Ney", location="Swabia", strength=30000, nation="France")
    d = MarshalFactory.infantry(name="Mack", location="Swabia", strength=30000, nation="Austria")
    return a, d


class TestTheResolver:

    def test_with_a_field_the_two_figures_are_the_fields(self):
        a, d = _pair()
        setup = bf.setup(None, "Swabia", "hills", [bf.corps_row(a, a.strength, True, False)],
                         [bf.corps_row(d, d.strength, True, False)])
        with _quiet():
            result = cb.CombatResolver().resolve_battle(a, d, terrain="hills", rng=random.Random(3),
                                                        field=setup)
        fought = setup["fought"]
        assert result["attacker"]["casualties"] == fought["attacker"]
        assert result["defender"]["casualties"] == fought["defender"]
        assert "battlefield" not in result and "fought" not in result      # never in the result itself
        assert "battlefield" not in json.dumps(result.get("log_battle_event"), default=str)

    def test_without_a_field_the_throw_is_untouched(self):
        """`field=None` is the code before the session, draw for draw."""
        figures = []
        for extra in ({}, {"field": None}):
            a, d = _pair()
            with _quiet():
                result = cb.CombatResolver().resolve_battle(a, d, terrain="hills", rng=random.Random(3),
                                                            **extra)
            figures.append((result["attacker"]["casualties"], result["defender"]["casualties"],
                            result["outcome"], a.morale, d.morale))
        assert figures[0] == figures[1]
        source = (ROOT / "backend" / "game_logic" / "combat.py").read_text(encoding="utf-8")
        body = source[source.index("    def resolve_battle("):source.index("\n    def _fortune_pct(")]
        assert body.count("if field is not None:") == 1
        assert body.index("attacker_roll['multiplier']  # Dice roll affects damage") < \
            body.index("if field is not None:") < body.index("# GLORIOUS CHARGE (Phase 3)")

    def test_the_field_draws_after_the_resolvers_own_three(self):
        """The dice, the attacker's fortune and the defender's are drawn before
        the field takes its one: the same roll as the one throw's."""
        rolls = []
        for extra in (False, True):
            a, d = _pair()
            kw = {}
            if extra:
                kw["field"] = bf.setup(None, "Swabia", "hills", [bf.corps_row(a, a.strength, True, False)],
                                       [bf.corps_row(d, d.strength, True, False)])
            with _quiet():
                result = cb.CombatResolver().resolve_battle(a, d, terrain="hills", rng=random.Random(9), **kw)
            rolls.append((result["attacker_roll"]["natural"], result["fortune"]))
        assert rolls[0] == rolls[1]

    def test_the_morale_law_asked_during_a_battle_is_the_law_applied_after_it(self, monkeypatch):
        """`would_rout` against the resolver's own forced retreat, over a grid of
        losses — the field's give-way and the game's rout cannot drift."""
        checked = 0
        for a_cas in (300, 1500, 4000, 9000, 15000):
            for d_cas in (300, 1500, 4000, 9000, 15000):
                for morale in (95, 60, 40):
                    a, d = _pair()
                    a.morale = d.morale = morale
                    expect = (cb.would_rout(a, a_cas, d_cas, 30000, False),
                              cb.would_rout(d, d_cas, a_cas, 30000, True))
                    monkeypatch.setattr(bf, "fight", lambda setup, *args, _a=a_cas, _d=d_cas, **kw:
                                        {"attacker": _a, "defender": _d})
                    with _quiet():
                        result = cb.CombatResolver().resolve_battle(a, d, rng=random.Random(1), field={})
                    got = (result["attacker"]["forced_retreat"], result["defender"]["forced_retreat"])
                    assert got == expect, (a_cas, d_cas, morale, got, expect)
                    checked += 1
        assert checked == 75

    def test_the_morale_arithmetic_stands_three_times_and_is_one(self):
        """The nested helper, its deferred mirror and the one the field asks:
        the same two lines (their own comments say they MUST mirror)."""
        source = (ROOT / "backend" / "game_logic" / "combat.py").read_text(encoding="utf-8")
        assert source.count("severity = min(casualty_rate / 0.15, 2.5)") == 3
        assert source.count("return max(base_loss, int(base_loss * severity))") == 3

    def test_the_stage_gained_four_lines_and_no_stage(self):
        """`_attack_resolve_combat` is capped at 500 lines; the field's work
        lives in three helpers outside it."""
        source = (ROOT / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        stage = source[source.index("    def _attack_resolve_combat("):]
        stage = stage[:stage.index("\n    def ", 10)]
        # set once; each of the two resolve_battle calls passes it only when present
        assert stage.count("ctx.field_setup = self._field_for(ctx)") == 1
        assert stage.count('**({"field": ctx.field_setup} if ctx.field_setup else {}),') == 2
        assert stage.count("self._field_split(ctx)") == 1
        # FUNB1-15 (the review): the field's corps are read AFTER the Guard's
        # shock lowers his lead's morale — the blocks' nerve is the morale the
        # battle is fought at, as the morale law's already was
        assert stage.index("_battle_day.guard_shock(ctx)") < stage.index("ctx.field_setup = self._field_for(ctx)")
        assert stage.count("self._field_for(ctx)") == 1
        for helper in ("def _field_for(self, ctx):", "def _field_split(self, ctx) -> None:",
                       "def _field_on_the_table(ctx) -> dict:"):
            assert helper in source and helper not in stage
        assert "field_setup: Any = field(init=False)" in source


# ═══════════════════════════════════════════════════════════════════════
# 4. The attack road — a served 1805 board, the field raised
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app, on a rolled seed (so the
    battle's dice are the campaign's), with the field raised for this module."""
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


def _board(snap) -> WorldState:
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    return world


def _order(client, line):
    """The order — and, since FUN-B2, a pitched battle that waits for the
    player's word is LEFT TO ITS LEAD (`POST /battle_hand`, "leave"): the day
    as the marshal fights it, which is the battle these tests read. The card
    and the stops themselves are `tests/test_funb2_the_hand_on_the_field.py`'s."""
    random.seed(1805)
    with _quiet():
        body = client.post("/command", json={"command": line, "typed": True}).json()
        if body.get("battle_hand"):
            body = client.post("/battle_hand", json={"action": "leave"}).json()
    return body


class TestTheAttackRoad:

    def test_the_opening_battle_is_fought_on_the_field(self, road, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        client, snap = road
        world = _board(snap)
        assert bf.fights(world)
        body = _order(client, "Ney, attack Mack")
        payload = body.get("battle_diorama")
        assert isinstance(payload, dict) and isinstance(payload.get("battlefield"), dict)
        rec = payload["battlefield"]
        assert list(_floats(payload, "payload")) == []
        assert rec["sides"]["attacker"]["lead"] == "Ney" and rec["sides"]["defender"]["lead"] == "Mack"
        assert rec["ground"]["kind"] == payload["ground"]
        # the men each corps lost are its own blocks': the tableau's rows say the split
        seated = {c["name"]: c["casualties"] for c in payload["attacker"]["contingents"]
                  if c.get("status") in ("engaged", "reinforced")}
        last = rec["timeline"][-1]["blocks"]
        for corps in rec["sides"]["attacker"]["corps"]:
            if corps["name"] not in seated:
                continue
            blocks_lost = sum(rec["blocks"][b]["men"] - last[b][0] for b in corps["blocks"])
            assert abs(blocks_lost - seated[corps["name"]]) <= len(corps["blocks"]) + 1, corps["name"]
        # FUNB1-3: what the screen counts is the field's own blocks, then the
        # pursuit the battle's telling adds after the last hour (Murat's horse:
        # an existing rule, applied after the battle) — together, the tableau's
        # own total, so the count never jumps at the end with nothing shown
        after = {"attacker": 0, "defender": 0}
        for act in payload["script"]["acts"]:
            for beat in act.get("beats", []):
                if beat.get("kind") == "pursue" and int(beat.get("damage") or 0) > 0:
                    after["defender" if beat["side"] == "attacker" else "attacker"] += int(beat["damage"])
        assert after == {"attacker": 0, "defender": 5000}
        for side in bf.SIDES:
            blocks_lost = sum(row["men"] - last[b][0] for b, row in rec["blocks"].items()
                              if row["side"] == side)
            told = blocks_lost + after[side]
            assert abs(payload[side]["casualties_total"] - told) <= len(rec["blocks"]), side
        # nothing of it is saved, and nothing of it is in the battle's log row
        saved = json.dumps(world.to_dict(), default=str)
        assert '"timeline"' not in saved and '"gave_way"' not in saved
        assert world.moments["battlefield"] == {"block": {"hours": 8, "block_men": 8000}}

    def test_the_same_campaign_fights_the_same_field(self, road, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        client, snap = road
        records = []
        for _ in range(2):
            _board(snap)
            records.append(_order(client, "Ney, attack Mack")["battle_diorama"]["battlefield"])
        assert records[0] == records[1]

    def test_with_the_seam_down_the_same_order_is_the_one_throw(self, road, monkeypatch):
        client, snap = road
        monkeypatch.setenv("INK_IRON_FIELD", "0")
        world = _board(snap)
        assert bf.armed(world) and not bf.fights(world)
        payload = _order(client, "Ney, attack Mack").get("battle_diorama")
        assert isinstance(payload, dict) and "battlefield" not in payload
        assert payload["script"]["acts"]

    def test_the_muster_promises_what_the_field_keeps(self, road, monkeypatch):
        """FUNB1-19 (the review's sibling sweep). Under the one throw every
        corps on the field takes a share of the losses, and the muster said so:
        "his men will absorb part of any losses". On the field a corps bleeds
        where its own blocks stand — one held in reserve and never sent in
        loses nobody — so the line shown before the click says that."""
        from backend.commands.combat_executor import CombatExecutor
        client, snap = road
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        world = _board(snap)
        assert bf.fights(world)
        on_the_field = CombatExecutor._shared_losses_words(world)
        assert on_the_field == ("fight there too: in the line they take losses; held in reserve, "
                                "only if they are sent in.")
        monkeypatch.setenv("INK_IRON_FIELD", "0")
        assert CombatExecutor._shared_losses_words(world) == "will absorb part of any losses."
        source = (ROOT / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        assert 'f"{self._shared_losses_words(world)}"' in source
        # the thing itself: a corps in reserve that is never sent in loses nobody
        a = [_row("Lead", 24000, lead=True, nature="cautious", morale=100), _row("Two", 16000, morale=100),
             _row("Three", 16000, morale=100), _row("Fourth", 8000, morale=100)]
        fought, _ = _fight(a, [_row("D", 8000, lead=True, morale=100)], (400000.0, 4000.0), (0.5, 1.4),
                           routs=(None, lambda own, his: True), terrain="open")
        assert fought["record"]["gave_way"] == "defender" and fought["record"]["ended"] <= 3
        assert fought["split"]["attacker"]["Fourth"] == 0 < fought["split"]["attacker"]["Lead"]

    def test_the_field_reads_the_men_each_corps_engaged(self, road, monkeypatch):
        """The lead's whole corps, a reinforcer's committed share — the split's
        own arithmetic (`_committed_weight`)."""
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        client, snap = road
        world = _board(snap)
        before = {name: int(m.strength) for name, m in world.marshals.items()}
        rec = _order(client, "Ney, attack Mack")["battle_diorama"]["battlefield"]
        corps = {c["name"]: c for c in rec["sides"]["attacker"]["corps"]}
        assert corps["Ney"]["lead"] and abs(corps["Ney"]["men"] - before["Ney"]) <= 1
        others = [c for name, c in corps.items() if name != "Ney"]
        assert others and all(c["men"] < before[c["name"]] for c in others)
        assert corps["Ney"]["nature"] == "Bold"
        assert all(c["arm"] in ("infantry", "cavalry", "artillery") for c in corps.values())


# ═══════════════════════════════════════════════════════════════════════
# 5. A campaign played on the field
# ═══════════════════════════════════════════════════════════════════════

class TestACampaignOnTheField:

    def test_eight_commanded_turns_fight_their_battles_on_the_field(self, tmp_path):
        """The driver's own road (`/new_game`, a served campaign), the field
        raised in the child: every field battle carries its record and the run
        ends clean."""
        import subprocess
        import sys
        out = tmp_path / "run.json"
        env = dict(os.environ, PYTHONHASHSEED="0", INK_IRON_FIELD="1", LLM_MODE="mock")
        env.pop("SOVEREIGN_SCENARIO", None)
        done = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "_funb1_measure.py"), "--child", "--play", "commanded",
             "--seed", "marengo", "--turns", "8", "--out", str(out)],
            env=env, cwd=str(ROOT), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        assert out.exists(), done.stderr[-2000:]
        run = json.loads(out.read_text(encoding="utf-8"))
        assert run["exit"] == 0, done.stdout[-1500:]
        assert len(run["battles"]) >= 2
        for row in run["battles"]:
            assert row["played"][0] >= 0 and row["played"][1] >= 0
            assert row["bodies"][0] > 0 and row["bodies"][1] > 0
            assert row["law"] is not None
        assert "Traceback" not in done.stderr
        # FUNB1-4, the second rule, on the real attack road: in every battle
        # the army the field showed giving way is the army the game sent off
        sys.path.insert(0, str(ROOT / "tools"))
        import _funb1_measure as MEASURE
        agreed = MEASURE.agreement([dict(row, _id=str(i)) for i, row in enumerate(run["battles"])])
        assert agreed["battles"] == len(run["battles"])
        assert agreed["disagree"] == [] and agreed["agree"] == agreed["battles"]


# ═══════════════════════════════════════════════════════════════════════
# 6. The client's seams
# ═══════════════════════════════════════════════════════════════════════

class TestTheClientsSeams:

    def _gd(self, name):
        return read_gd(SCRIPTS / name, encoding="utf-8")

    def test_the_game_opens_the_window_that_carries_the_field(self):
        main = self._gd("main.gd")
        assert 'dialog_manager.register("battle_diorama", "res://scenes/battle_field.tscn")' in main
        scene = (SCRIPTS.parent / "scenes" / "battle_field.tscn").read_text(encoding="utf-8")
        assert 'path="res://scripts/battle_field_host.gd"' in scene and "layer = 121" in scene
        assert '[node name="BattleDiorama" type="CanvasLayer"]' in scene
        host = self._gd("battle_field_host.gd")
        assert host.startswith('extends "res://scripts/battle_diorama.gd"')
        # the table's own scene still plays the table alone (row BA's walks)
        table = (SCRIPTS.parent / "scenes" / "battle_diorama.tscn").read_text(encoding="utf-8")
        assert 'path="res://scripts/battle_diorama.gd"' in table

    def test_the_host_lays_the_field_only_where_a_record_rides(self):
        host = self._gd("battle_field_host.gd")
        show = host.split("func show_diorama", 1)[1].split("\nfunc ", 1)[0]
        assert "if not _has_field(data):" in show and "super(data, cinematic)" in show
        assert "BattleActs.opens_settled()" in show
        assert "if not cinematic and _has_day(data):" in show
        done = host.split("func _field_done", 1)[1].split("\nfunc ", 1)[0]
        assert "if _has_day(_data):" in done and "super.show_diorama(data, false)" in done
        for override in ("func _skip_to_final() -> void:", "func _on_replay_pressed() -> void:",
                         "func _kill_sequence() -> void:", "func refit() -> void:"):
            assert override in host

    def test_a_goal_a_battle_met_is_told_when_the_battle_has_been_watched(self):
        main = self._gd("main.gd")
        take = main.split("func _take_goals_met", 1)[1].split("\nfunc ", 1)[0]
        assert "if _a_battle_waits_to_be_watched():" in take and "_goals_said_later.append(said)" in take
        flush = main.split("func _flush_goals_met", 1)[1].split("\nfunc ", 1)[0]
        assert "if _a_battle_waits_to_be_watched():" in flush
        waits = main.split("func _a_battle_waits_to_be_watched", 1)[1].split("\nfunc ", 1)[0]
        assert "pending_diorama_data != null" in waits and "battle_diorama.visible" in waits
        dismissed = main.split("func _on_battle_diorama_dismissed", 1)[1].split("\nfunc ", 1)[0]
        assert dismissed.index("_say_the_goals_held()") < dismissed.index("if _day_parking:")
        tail = main.split("func _return_control_to_player", 1)[1].split("\nfunc ", 1)[0]
        assert tail.index("if _raise_pending_surfaces():") < tail.index("_say_the_goals_held()")
        forget = main.split("func _ic_forget_the_board", 1)[1].split("\nfunc ", 1)[0]
        assert "_goals_said_later.clear()" in forget

    def test_the_fields_words_are_plain(self):
        field = self._gd("battle_field.gd")
        for words in ('"Hour %d of %d"', '"Before the first hour"', '"Did not come:\\n"',
                      '"click anywhere to skip ▸"', '"Speed ×2"', '"Speed ×1"', '" men"', '" LOSSES"'):
            assert words in field, words
        assert "add_theme_font_size_override" not in field + self._gd("battle_field_host.gd")
        assert "AudioStreamPlayer" not in field
        for feature in ("village", "open", "wood", "ridge", "slope", "heights", "pass", "town",
                        "fields", "ford", "stream"):
            assert f'"{feature}": "' in field            # every ground word the backend can send
        sent = {word for row in bf._GROUND.values() for word in row[:2]} | {"open"}
        assert sent <= {"village", "open", "wood", "ridge", "slope", "heights", "pass", "town",
                        "fields", "ford", "stream"}
