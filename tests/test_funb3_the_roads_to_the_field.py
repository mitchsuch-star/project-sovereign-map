"""Row FUN, Session FUN-B3 — "the roads onto the field" (November 29, 2026).

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.2 and §6 (the FUN-B3 row); the
rules `docs/SYSTEMS_REFERENCE.md` §245; the field's law 12
(`backend/game_logic/battle_field.py`), the map's reading
(`backend/game_logic/battle_roads.py`), the road of a battle that waits
(`backend/game_logic/battle_hand.py`). The user's four answers in Plan Mode
(November 29, 2026): "No, it fights where it comes in", "The men who fought",
"Keep the banner, fix the line", "Yes, the road is closed".

The suite holds the field DOWN (`tests/conftest.py`); the tests of the road
raise it for themselves. FUN-B2's own file (`tests/test_funb2_the_hand_on_the_
field.py`) holds THIS session's seams down and so keeps proving that with them
down a battle is FUN-B2's.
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
from backend.commands.combat_executor import CombatExecutor
from backend.commands.parser import CommandParser
from backend.game_logic import battle_field as bf
from backend.game_logic import battle_hand as bh
from backend.game_logic import battle_roads as br
from backend.game_logic.battle_script import LAST_HOUR_MARGIN
from backend.models.region import europe_province_anchors
from backend.models.world_state import WorldState
from tests._funb3_seams import (FUNB3_SEAM_FUNCTIONS, FUNB3_SEAMS_BY_ROW, FUNB3_SEAMS_DOWN,
                                FUNB3_SHIPPED_DOWN, FUNB3_SHIPPED_UP)
from tests._oct27_seams import OCT27_SEAMS_DOWN, hold_down

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _fun_b3s_own_turn(monkeypatch):
    """Row FUN, FUN-B4 (November 30, 2026). This file pins the battle AS FUN-B3
    BUILT IT; FUN-B4's seam — a pitched battle of the player's that comes in the
    turn waits for his card — is held down for every test here (with it down a
    turn is FUN-B3's). Its own promises are read in
    `tests/test_funb4_the_hand_on_the_defence.py`. FUN-B5's seams (December 5,
    2026 — the guns) are held down here too: this file pins a gun corps coming
    by its road AS FUN-B3 BUILT IT, into the line behind its own men; the
    battery, its range and its place are read in `tests/test_funb5_the_guns.py`.
    FUN-B6's seams (December 6-7, 2026 — of the decisive blow, the general
    and Ulm only the gun corps' share and the cover of a retreat stayed; the
    rest was measured, missed its marks and was taken out) are held down here
    too: their own promises are read in `tests/test_funb6_a_further_gun_corps.py`
    and `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb4_seams import FUNB4_SEAMS_DOWN
    from tests._funb5_seams import FUNB5_SEAMS_DOWN
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    hold_down(monkeypatch, FUNB4_SEAMS_DOWN + FUNB5_SEAMS_DOWN + FUNB6_SEAMS_DOWN)


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, sovereign=False,
         late=False, rout_at=25, nation="France", **more):
    row = {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature,
           "nature_shown": "", "morale": morale, "rout_at": rout_at, "lead": lead,
           "sovereign": sovereign, "late": late}
    row.update(more)
    return row


def _setup(attacker, defender, hand=None, terrain="plains", region="Swabia", hours=8):
    setup = {"hours": hours, "block_men": 8000, "region": region, "terrain": terrain,
             "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
    if hand is not None:
        setup["hand"] = copy.deepcopy(hand)
    return setup


def _bodies(attacker, defender):
    return (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))


def _fight(attacker, defender, strength, price=(1.0, 1.0), seed=1, routs=(None, None), hand=None, **kw):
    setup = _setup(attacker, defender, hand=hand, **kw)
    return bf.fight(setup, _bodies(attacker, defender), strength, price, rng=random.Random(seed), routs=routs)


def _field(attacker, defender, strength, seed=1, hand=None, **kw):
    """The field itself, played — for what a record does not carry."""
    setup = _setup(attacker, defender, hand=hand, **kw)
    field = bf._Field(setup, _bodies(attacker, defender), strength, (1.0, 1.0), random.Random(seed),
                      (None, None))
    field.play()
    return field


def _hand(points=2, foe=2, **mine):
    return {"attacker": dict({"points": points}, **mine), "defender": {"points": foe}}


def _arrivals(fought, side="attacker"):
    return [(hour["hour"], e["corps"], e.get("part", ""), e.get("road", ""))
            for hour in fought["record"]["timeline"] for e in hour["events"]
            if e.get("t") == "arrive" and e.get("side") == side]


def _at(fought, hour, block_id):
    return fought["record"]["timeline"][hour - 1]["blocks"][block_id][2]


# Ney opens the battle; Davout comes up behind his line, Soult on the right,
# Bernadotte on the left; Mack stands with two corps of his own.
NEY = _row("Ney", 24000, lead=True, nature="aggressive")
MACK = _row("Mack", 52000, lead=True, nature="literal", morale=70, nation="Austria")
ROADED_A = [NEY,
            _row("Davout", 15600, nature="cautious", road="own", hour=2, whole=26000),
            _row("Soult", 18000, nature="literal", road="right", hour=3, whole=30000),
            _row("Bernadotte", 10200, nature="cautious", road="left", hour=5, whole=17000)]
PLAIN_A = [{k: v for k, v in row.items() if k not in ("road", "hour", "whole", "from")} for row in ROADED_A]
LEVEL = (70000.0, 64000.0)


# ═══════════════════════════════════════════════════════════════════════
# 1. A row with no road is FUN-B2's row
# ═══════════════════════════════════════════════════════════════════════

class TestARowWithNoRoadFightsAsFunB2FoughtIt:

    def test_the_recorded_fights_come_back_with_this_sessions_seams_up(self, monkeypatch):
        """FUN-B2's own fingerprint — 36 fights of 78c65219, read with FUN-B2's
        two seams down — with every seam of the ROADS up: the rows carry no
        road, so nothing of law 12 may touch them. (The horse's rule is held
        down: it changes any battle with horse in it by design, and has its own
        class below.)"""
        sys.path.insert(0, str(REPO / "tools"))
        import _funb2_fingerprint as FP
        kept = json.loads(FP.RECORD.read_text(encoding="utf-8"))
        assert kept["commit"] == "78c65219" and len(kept["fights"]) == 36
        assert all(getattr(bf, name)() is True for _row_id, _module, name in FUNB3_SEAM_FUNCTIONS)
        monkeypatch.setattr(bf, "a_wing_fights_by_its_nature", lambda: False)
        monkeypatch.setattr(bf, "the_hand_is_given", lambda: False)
        monkeypatch.setattr(bf, "the_horse_charges", lambda: False)
        assert FP.fight_all(bf) == kept["fights"]

    def test_with_the_seam_down_a_road_on_a_row_is_not_read(self, monkeypatch):
        monkeypatch.setattr(bf, "a_corps_comes_by_its_road", lambda: False)
        for seed in (1, 2, 3):
            with_roads = _fight(ROADED_A, [MACK], LEVEL, seed=seed)
            without = _fight(PLAIN_A, [MACK], LEVEL, seed=seed)
            for row in with_roads["record"]["sides"]["attacker"]["corps"]:
                row.pop("whole", None)               # (the men figure's own key: another seam)
            assert with_roads == without

    def test_an_unroaded_record_carries_none_of_the_new_keys(self):
        fought = _fight(PLAIN_A, [MACK], LEVEL, seed=2, hand=_hand())
        record = fought["record"]
        assert all("rear" not in hour for hour in record["timeline"])
        assert "coming" not in record["hand"]
        assert all(set(row) == {"name", "nation", "arm", "nature", "men", "lead", "sovereign", "late",
                                "seat", "blocks"}
                   for side in bf.SIDES for row in record["sides"][side]["corps"])
        assert not any(e.get("t") == "command" for hour in record["timeline"] for e in hour["events"])

    def test_fun_b1s_late_corps_still_comes_at_the_sixth_hour_where_hardest_pressed(self):
        late = [NEY, _row("Davout", 15600, nature="cautious"), _row("Lannes", 10800, late=True)]
        fought = _fight(late, [MACK], LEVEL, seed=3)
        assert _arrivals(fought) and all(hour == 6 and road == "" for hour, _c, _p, road in _arrivals(fought))
        row = next(r for r in fought["record"]["sides"]["attacker"]["corps"] if r["name"] == "Lannes")
        assert row["late"] == bf.LATE_HOUR and "road" not in row and "hour" not in row


# ═══════════════════════════════════════════════════════════════════════
# 2. The side is read off the map; the hour off the march
# ═══════════════════════════════════════════════════════════════════════

class TestTheSideIsReadOffTheMap:

    def _road(self, battle, lead_from, corps_from, defending=False):
        anchors = europe_province_anchors()
        return br.road_of(anchors[battle], anchors[lead_from], anchors[corps_from], defending)

    def test_the_1805_opening_ney_comes_at_mack_from_the_rhineland(self):
        """The showpiece, as the map lies: Davout stands with Ney and comes up
        behind him; Lorraine and Franche-Comte lie to Ney's right hand as he
        faces Swabia, Franconia and Nassau to his left; Munich lies behind
        Mack."""
        assert {name: self._road("Swabia", "Rhineland", name) for name in
                ("Rhineland", "Lorraine", "Franche-Comte", "Franconia", "Nassau", "Munich")} == {
            "Rhineland": "own", "Lorraine": "right", "Franche-Comte": "right",
            "Franconia": "left", "Nassau": "left", "Munich": "behind"}

    def test_the_defenders_roads_are_read_in_his_own_frame(self):
        """Mack faces the Rhineland: Munich is behind HIS line, the Rhineland
        behind his enemy, and Franconia — Ney's left — is Mack's right."""
        got = {name: self._road("Swabia", "Rhineland", name, defending=True) for name in
               ("Munich", "Rhineland", "Franconia", "Lorraine")}
        assert got == {"Munich": "own", "Rhineland": "behind", "Franconia": "right", "Lorraine": "left"}

    def test_the_quarters_are_cut_on_the_diagonals(self):
        battle, lead_from = (0.0, 0.0), (0.0, -100.0)        # the lead comes down from the north
        assert br.road_of(battle, lead_from, (0.0, -50.0), False) == "own"
        assert br.road_of(battle, lead_from, (0.0, 50.0), False) == "behind"
        assert br.road_of(battle, lead_from, (-50.0, 0.0), False) == "right"   # facing south, west is the right hand
        assert br.road_of(battle, lead_from, (50.0, 0.0), False) == "left"
        assert br.bearing(battle, lead_from, (-50.0, -50.0), False) == pytest.approx(45.0)
        assert br.road_of(battle, lead_from, (-49.0, -51.0), False) == "own"
        assert br.road_of(battle, lead_from, (-51.0, -49.0), False) == "right"
        assert br.road_of(battle, lead_from, (-50.0, 50.0), False) == "behind"   # 135 degrees: the rear's
        assert (br.FLANK_FROM, br.REAR_FROM) == (45.0, 135.0)

    def test_where_the_map_cannot_say_there_is_no_road(self):
        assert br.road_of(None, (0, 1), (1, 0), False) == ""
        assert br.road_of((0, 0), (0, 0), (1, 0), False) == ""       # the lead stands in the battle's province
        assert br.road_of((0, 0), (0, 1), (0, 0), False) == ""

    def test_the_anchors_are_the_registrys_and_built_once(self):
        anchors = europe_province_anchors()
        assert len(anchors) == 126 and anchors["Swabia"] == (1328, 771)
        assert europe_province_anchors() is anchors
        with _quiet():
            world = WorldState()
        assert br.anchors_for(world, ["Swabia", "Rhineland"]) == {
            "Swabia": (1328.0, 771.0), "Rhineland": (1277.0, 666.0)}
        assert "Nowhere" not in br.anchors_for(world, ["Swabia", "Nowhere"])

    def test_a_map_with_no_registry_anchor_reads_its_own_grid_and_never_mixes_the_two(self):
        """(The review: only "Nowhere" was looked at.) The legacy map has no
        entry in the registry: its (row, col) grid ranks are read, as (x, y)."""
        class _Region:
            def __init__(self, row, col):
                self.grid_position = (row, col)

        class _World:
            regions = {"Lowlands": _Region(2, 5), "Uplands": _Region(4, 1), "Swabia": _Region(9, 9)}

            def get_region(self, name):
                return self.regions.get(name)
        assert br.anchors_for(_World(), ["Lowlands", "Uplands"]) == {"Lowlands": (5.0, 2.0), "Uplands": (1.0, 4.0)}
        # one battle, one source: with one province off the registry, every anchor is the grid's
        assert br.anchors_for(_World(), ["Swabia", "Lowlands"]) == {"Swabia": (9.0, 9.0), "Lowlands": (5.0, 2.0)}
        assert br.anchors_for(None, ["Lowlands"]) == {}

    def test_no_region_scan(self):
        source = (REPO / "backend" / "game_logic" / "battle_roads.py").read_text(encoding="utf-8")
        assert "regions.values()" not in source and "world.regions" not in source


class TestTheHourIsTheMarch:

    def test_five_points_an_hour_from_the_sixth_back_to_the_second(self):
        got = {margin: br.hour_of(margin, LAST_HOUR_MARGIN) for margin in (1, 5, 6, 10, 11, 15, 16, 20, 21, 60)}
        assert got == {1: 6, 5: 6, 6: 5, 10: 5, 11: 4, 15: 4, 16: 3, 20: 3, 21: 2, 60: 2}
        assert LAST_HOUR_MARGIN == 5 and br.LAST_HOUR == bf.LATE_HOUR == 6 and br.EARLIEST_HOUR == 2

    def test_the_games_last_hour_is_the_sixth(self):
        """A march won by five points or fewer is `battle_script`'s "last hour"
        (three quarters of its weight): the same corps, the same hour."""
        from backend.game_logic.battle_script import arrived_at_the_last_hour
        for margin in range(1, 12):
            row = {"arrived": True, "score": 65 + margin, "threshold": 65}
            assert arrived_at_the_last_hour(row) == (br.hour_of(margin, LAST_HOUR_MARGIN) == 6)


# ═══════════════════════════════════════════════════════════════════════
# 3. On the field — law 12
# ═══════════════════════════════════════════════════════════════════════

class TestACorpsComesByItsRoadAndInItsHour:

    def test_each_corps_is_off_the_field_until_its_hour(self):
        fought = _fight(ROADED_A, [MACK], LEVEL, seed=1)
        # (both wings are a road's: Davout, behind the line, goes in where it is hardest pressed)
        assert _arrivals(fought) == [(2, "Davout", "centre", "own"), (3, "Soult", "right", "right"),
                                     (5, "Bernadotte", "left", "left")]
        rows = {r["name"]: r for r in fought["record"]["sides"]["attacker"]["corps"]}
        for name, hour in (("Davout", 2), ("Soult", 3), ("Bernadotte", 5)):
            for block_id in rows[name]["blocks"]:
                assert all(_at(fought, h, block_id) == "off" for h in range(1, hour))
                assert _at(fought, hour, block_id) in bf.PARTS
            assert rows[name]["late"] == rows[name]["hour"] == hour
        assert "road" not in rows["Ney"] and rows["Ney"]["late"] == 0

    def test_the_lead_screens_the_whole_front_until_they_come(self):
        """A line of fewer than three blocks with corps still on the road is
        laid as three: no part of it stands open at dawn."""
        small = [_row("Ney", 12000, lead=True, nature="aggressive"),
                 _row("Davout", 15600, road="own", hour=3), _row("Soult", 18000, road="right", hour=4)]
        fought = _fight(small, [MACK], LEVEL, seed=1)
        ney = next(r for r in fought["record"]["sides"]["attacker"]["corps"] if r["name"] == "Ney")
        assert len(ney["blocks"]) == bf.SCREEN_BLOCKS == 3
        assert sorted(fought["record"]["blocks"][i]["at"] for i in ney["blocks"]) == ["centre", "left", "right"]
        first = fought["record"]["timeline"][0]["events"]
        assert not any(e.get("t") == "carry" for e in first)          # nobody walks through an open wing
        alone = _fight([_row("Ney", 12000, lead=True, nature="aggressive")], [MACK], LEVEL, seed=1)
        assert len(alone["record"]["sides"]["attacker"]["corps"][0]["blocks"]) == 2   # no road: FUN-B1's two

    def test_a_corps_brings_its_whole_weight_whenever_it_comes(self, monkeypatch):
        """Law 3 with roads: on a day when no block gives way each side loses
        what the one throw gives it — the road moves where and when a corps'
        weight tells, never how much."""
        monkeypatch.setattr(bf, "TILT", 0.0)
        steady = dict(morale=100, rout_at=0)
        a = [_row("Ney", 24000, lead=True, **steady), _row("Davout", 16000, road="own", hour=2, **steady),
             _row("Soult", 16000, road="right", hour=4, **steady),
             _row("Bernadotte", 8000, road="left", hour=6, **steady)]
        d = [_row("Mack", 56000, lead=True, nation="Austria", **steady)]
        strength = (64000.0, 60000.0)
        # (ground with no feature: FUN-B1's ground moves the defender's bonus between the
        # parts by where HE stands, so where the attacker's fire falls would move a few men)
        fought = _fight(a, d, strength, seed=5, terrain="level")
        assert fought["record"]["gave_way"] == "" and not any(
            e["t"] in ("break", "carry") for hour in fought["record"]["timeline"] for e in hour["events"])
        throw = [64000 * bf.DAY_RATE * bf.TEMPO * strength[1] / strength[0],
                 56000 * bf.DAY_RATE * bf.TEMPO * strength[0] / strength[1]]
        assert abs(fought["attacker"] - throw[0]) <= 2 and abs(fought["defender"] - throw[1]) <= 2

    def test_a_flank_road_goes_in_on_that_wing_in_its_own_sides_frame(self):
        fought = _fight(ROADED_A, [MACK], LEVEL, seed=1)
        assert (3, "Soult", "right", "right") in _arrivals(fought)
        mirrored = [_row("Mack", 30000, lead=True, nation="Austria", morale=70),
                    _row("Kienmayer", 16000, nation="Austria", road="left", hour=3)]
        fought = _fight([dict(NEY, men=40000)], mirrored, LEVEL, seed=1)
        # the defender's own left is the attacker's right: the PART is "right"
        assert _arrivals(fought, "defender") == [(3, "Kienmayer", "right", "left")]

    def test_finding_no_enemy_on_his_wing_he_turns_on_the_nearest(self):
        # Mack is one block: he stands in the centre alone; Soult's wing has no enemy before it
        fought = _fight([NEY, _row("Soult", 18000, road="right", hour=3)],
                        [_row("Mack", 8000, lead=True, nation="Austria", morale=95)], (60000.0, 30000.0), seed=1)
        events = [e for hour in fought["record"]["timeline"] for e in hour["events"] if e.get("t") == "arrive"]
        assert events and events[0]["part"] == "centre" and events[0].get("open") == 1
        assert events[0]["road"] == "right"

    def test_a_corps_behind_its_own_line_never_goes_in_where_no_enemy_stands(self):
        """FUNB3-8 (rule 3's first reading, x1.19 against x1.075): the order of
        battle sent a corps that came up behind its own line to a wing where no
        enemy stood, and there it stood idle all day — the weight the game
        counted for it never told, and "every road behind our own line" was
        starved. It goes in where the enemy stands, and it fights."""
        # (the second hour: Ney's screen still stands on the wing, with no enemy before it)
        a = [NEY, _row("Davout", 16000, nature="cautious", road="own", hour=2)]
        d = [_row("Mack", 8000, lead=True, nation="Austria", morale=95)]       # one block: the centre alone
        field = _field(a, d, (60000.0, 30000.0), seed=1)
        assert field.plan_seats[0] == {"Davout": "right"}                      # the wing the order of battle has open
        assert field.came_by[(0, "Davout")] == (2, "centre", "own")            # ... where no enemy stood
        davout = [b for b in field.blocks if b.side == 0 and field.rows[0][b.corps]["name"] == "Davout"]
        assert davout and all(b.lost > 0 for b in davout)                      # he fought
        fought = _fight(a, d, (60000.0, 30000.0), seed=1)
        events = [e for hour in fought["record"]["timeline"] for e in hour["events"] if e.get("t") == "arrive"]
        assert events[0]["part"] == "centre" and events[0].get("open") == 1
        assert bf._road_line(events[0], 0, None, "Davout", "Ney", "Mack", "centre") == (
            "Davout comes up behind Ney's line and goes in at the centre.")

    def test_a_corps_behind_the_enemy_stands_in_his_rear_where_his_line_is_thickest(self):
        a = [NEY, _row("Davout", 15600, nature="cautious", road="behind", hour=3)]
        fought = _fight(a, [MACK], LEVEL, seed=1)
        events = [e for hour in fought["record"]["timeline"] for e in hour["events"] if e.get("t") == "arrive"]
        assert events == [{"t": "arrive", "side": "attacker", "corps": "Davout", "part": "centre",
                           "road": "behind", "rear": 1}]
        davout = next(r for r in fought["record"]["sides"]["attacker"]["corps"] if r["name"] == "Davout")
        frames = fought["record"]["timeline"]
        assert frames[0]["rear"] == [] and frames[1]["rear"] == []
        assert set(frames[2]["rear"]) == set(davout["blocks"])       # drawn behind his line from the third hour
        assert davout["seat"] == bf.BEHIND_SEAT == "behind"

    def test_the_horse_and_the_guard_come_into_the_reserve_the_guns_behind_their_own_line(self):
        a = [NEY, _row("Murat", 13200, arm="cavalry", road="right", hour=3),
             _row("Napoleon", 6000, sovereign=True, road="right", hour=2),
             _row("Senarmont", 6000, arm="artillery", road="left", hour=2)]
        field = _field(a, [MACK], LEVEL, seed=1)
        assert field.came_by[(0, "Murat")] == (3, "reserve", "right")
        assert field.came_by[(0, "Napoleon")] == (2, "reserve", "right")
        assert field.came_by[(0, "Senarmont")][2] == "own" and field.came_by[(0, "Senarmont")][1] in bf.PARTS
        assert all(not b.came for b in field.blocks)                 # none of them hit a flank
        behind = _field([NEY, _row("Murat", 13200, arm="cavalry", road="behind", hour=3),
                         _row("Napoleon", 6000, sovereign=True, road="behind", hour=2)], [MACK], LEVEL, seed=1)
        assert behind.came_by[(0, "Murat")] == (3, "reserve", "behind")       # the horse is held back — there
        assert behind.came_by[(0, "Napoleon")] == (2, "reserve", "behind")    # ... and the Guard

    def test_the_guard_that_comes_up_behind_him_is_held_back_there_and_goes_in_from_his_rear(self):
        """(The review.) The Emperor's own corps on a road behind the enemy was
        "held back behind Ney's line" — a place it never marched to. It is held
        back where its road brought it, behind HIS line, and goes in from there."""
        a = [NEY, _row("Napoleon", 6000, sovereign=True, road="behind", hour=2)]
        hand = _hand(points=2, foe=0, ask=True, final=True, words=[[1, "guard", "centre"], [2, "stand", ""]])
        fought = _fight(a, [MACK], LEVEL, seed=1, hand=hand)
        record = fought["record"]
        guard = next(r for r in record["sides"]["attacker"]["corps"] if r["name"] == "Napoleon")
        assert guard["seat"] == "reserve"                              # on the card: held back
        frames = record["timeline"]
        assert frames[0]["rear"] == []
        for hour in (2, 3):                                            # held back, behind his line
            assert set(frames[hour - 1]["rear"]) == set(guard["blocks"])
            assert all(_at(fought, hour, i) == "reserve" for i in guard["blocks"])
        came = [e for hour in frames for e in hour["events"] if e.get("t") == "arrive"]
        assert came == [{"t": "arrive", "side": "attacker", "corps": "Napoleon", "part": "", "road": "behind",
                         "rear": 1}]
        assert all(_at(fought, 4, i) == "centre" for i in guard["blocks"])       # sent in at his word ...
        assert set(guard["blocks"]) <= set(frames[3]["rear"])                    # ... from behind his line
        field = _field(a, [MACK], LEVEL, seed=1, hand=hand)
        mine = [b for b in field.blocks if b.side == 0 and field.rows[0][b.corps]["name"] == "Napoleon"]
        assert mine and all(b.came == "centre" for b in mine if b.rear and b.at == "centre")
        his_centre = [b for b in field.blocks if b.side == 1 and (b.at == "centre" or b.was == "centre")]
        assert his_centre and any(b.flanked > 0 for b in his_centre)             # an enemy on his flank, for nerve

    def test_a_corps_behind_its_own_line_takes_the_wing_the_order_of_battle_has_open(self):
        fought = _fight(ROADED_A, [MACK], LEVEL, seed=1)
        seats = {r["name"]: r["seat"] for r in fought["record"]["sides"]["attacker"]["corps"]}
        # Soult's road fills the right, Bernadotte's the left; with both taken Davout goes
        # where the line is hardest pressed
        assert seats == {"Ney": "centre", "Davout": "", "Soult": "right", "Bernadotte": "left"}
        two = _fight([NEY, dict(ROADED_A[1]), dict(ROADED_A[2])], [MACK], LEVEL, seed=1)
        seats = {r["name"]: r["seat"] for r in two["record"]["sides"]["attacker"]["corps"]}
        assert seats == {"Ney": "centre", "Davout": "left", "Soult": "right"}     # the left is still open
        assert (2, "Davout", "left", "own") in _arrivals(two)

    def test_the_card_sends_a_corps_behind_its_own_line_and_no_other(self):
        # (the review: sent to the centre he went where he goes anyway — a card that
        # was ignored passed too. Uncarded he takes the left the order of battle has open.)
        three = [NEY, dict(ROADED_A[1]), dict(ROADED_A[2])]
        assert (2, "Davout", "left", "own") in _arrivals(_fight(three, [MACK], LEVEL, seed=1))
        hand = _hand(points=0, foe=0, seats={"Davout": "centre", "Soult": "left"})
        carded = _fight(three, [MACK], LEVEL, seed=1, hand=hand)
        assert _arrivals(carded) == [(2, "Davout", "centre", "own"), (3, "Soult", "right", "right")]

    def test_command_of_a_wing_passes_to_the_corps_that_brings_the_most_men(self):
        fought = _fight(ROADED_A, [MACK], LEVEL, seed=1)
        timeline = fought["record"]["timeline"]
        assert timeline[0]["wings"]["attacker"]["right"][0] == "Ney"          # his screen, at dawn
        assert timeline[2]["wings"]["attacker"]["right"][0] == "Soult"        # the third hour: Soult's wing
        took = [(hour["hour"], e["corps"], e["part"]) for hour in timeline for e in hour["events"]
                if e.get("t") == "command"]
        assert (3, "Soult", "right") in took
        assert all(part != "centre" for _hour, _corps, part in took)          # the lead keeps the centre
        assert all(hour["wings"]["attacker"]["centre"][0] == "Ney" for hour in timeline
                   if "centre" in hour["wings"]["attacker"])

    def test_a_wing_a_road_will_fill_is_the_last_the_line_takes(self):
        # the defender's line takes its left first (FUN-B1) — unless a road will fill it
        d = [dict(MACK, men=24000), _row("Jellacic", 16000, nation="Austria"),
             _row("Kienmayer", 16000, nation="Austria", road="left", hour=3)]
        fought = _fight([dict(NEY, men=50000)], d, LEVEL, seed=1)
        seats = {r["name"]: r["seat"] for r in fought["record"]["sides"]["defender"]["corps"]}
        assert seats["Jellacic"] == "left" and seats["Kienmayer"] == "right"   # (parts: his own right / left)
        plain = [dict(MACK, men=24000), _row("Jellacic", 16000, nation="Austria")]
        seats = {r["name"]: r["seat"] for r in
                 _fight([dict(NEY, men=50000)], plain, LEVEL, seed=1)["record"]["sides"]["defender"]["corps"]}
        assert seats["Jellacic"] == "left"

    def test_the_same_dice_fight_the_same_day(self):
        one = _fight(ROADED_A, [MACK], LEVEL, seed=7)
        again = _fight(ROADED_A, [MACK], LEVEL, seed=7)
        assert one == again

    def test_a_short_day_brings_every_corps_inside_it(self):
        fought = _fight(ROADED_A, [MACK], LEVEL, seed=1, hours=4)
        assert [hour for hour, _c, _p, _r in _arrivals(fought)] == [2, 3, 4]

    def test_ints_and_strings_only_in_the_record(self):
        def walk(node):
            if isinstance(node, dict):
                return all(isinstance(k, str) and walk(v) for k, v in node.items())
            if isinstance(node, list):
                return all(walk(v) for v in node)
            return isinstance(node, (int, str)) and not isinstance(node, float)
        assert walk(_fight(ROADED_A, [MACK], LEVEL, seed=1, hand=_hand(ask=True))["record"])


class TestTheSideYouComeFromIsTheFlankYouHit:

    def test_the_wing_hit_loses_heart_and_the_corps_that_came_fires_as_any_block(self):
        field = _field(ROADED_A, [MACK], LEVEL, seed=1)
        soult = [b for b in field.blocks if b.side == 0 and field.rows[0][b.corps]["name"] == "Soult"]
        there = [b for b in soult if b.mood != bf.BROKEN and b.at == "right"]
        assert there and all(b.came == "right" and not b.flank for b in there)
        his_left = [b for b in field.blocks if b.side == 1 and (b.at == "right" or b.was == "right")]
        assert his_left and all(b.flanked > 0 for b in his_left)
        davout = [b for b in field.blocks if b.side == 0 and field.rows[0][b.corps]["name"] == "Davout"]
        assert davout and all(b.came == "" for b in davout)          # behind our own line: no flank

    def test_with_the_seam_down_the_road_is_place_and_hour_and_no_more(self, monkeypatch):
        """The same short day, the seam up and down (no block of ours wheels in
        it: every flank counted is the road's own)."""
        def flanked(field):
            assert not any(b.flank for b in field.blocks)            # nobody wheeled
            return sum(b.flanked for b in field.blocks if b.side == 1)
        up = _field(ROADED_A[:3], [MACK], LEVEL, seed=1, hours=4)
        assert up.came_by[(0, "Soult")] == (3, "right", "right") and flanked(up) > 0
        monkeypatch.setattr(bf, "a_road_hits_the_flank", lambda: False)
        down = _field(ROADED_A[:3], [MACK], LEVEL, seed=1, hours=4)
        assert down.came_by[(0, "Soult")] == (3, "right", "right") and flanked(down) == 0

    def test_a_block_that_leaves_the_place_its_road_brought_it_to_is_a_flanker_like_any_other(self):
        field = _field([NEY, _row("Davout", 15600, road="behind", hour=2)], [MACK], LEVEL, seed=1, hours=4)
        block = next(b for b in field.blocks if b.side == 0 and b.rear and b.at in bf.PARTS
                     and b.mood != bf.BROKEN)
        was = block.at
        assert block.came == was and any(field._engaged(1, p) for p in bf.PARTS if p != was)
        block.free = True                                            # the part is carried: he turns on the next
        field._wheel()
        assert block.at != was and block.flank and block.came == "" and block.rear is False


class TestLawSevenAndTheStopsWithRoads:

    def test_only_the_morale_law_ends_an_armys_day(self):
        """A wing hit in flank and a corps in his rear are losses and heart —
        never a verdict (law 7): with no morale law given, no army gives way."""
        a = [NEY, _row("Davout", 15600, road="behind", hour=2), _row("Soult", 18000, road="right", hour=2)]
        for seed in range(6):
            assert _fight(a, [MACK], (90000.0, 40000.0), seed=seed)["record"]["gave_way"] == ""

    def test_a_stop_says_who_is_still_to_come_and_a_word_cannot_send_men_on_the_road(self):
        a = ROADED_A + [_row("Murat", 13200, arm="cavalry", road="right", hour=5),
                        _row("Napoleon", 6000, sovereign=True, road="right", hour=4)]
        fought = _fight(a, [MACK], LEVEL, seed=1, hand=_hand(ask=True))
        assert fought["halted"] == 3
        hand = fought["record"]["hand"]
        assert [(c["name"], c["hour"], c["road"], c["place"]) for c in hand["coming"]] == [
            ("Napoleon", 4, "right", "reserve"), ("Bernadotte", 5, "left", "left"),
            ("Murat", 5, "right", "reserve")]
        why = {(o["word"], o["part"]): o["why"] for o in hand["offer"]}
        assert why[("guard", "centre")] == "The Guard has not come up yet: it comes in the fourth hour."
        assert why[("horse", "centre")] == "Murat's horse has not come up yet: it comes in the fifth hour."
        assert why[("reserve", "centre")] == "Nothing is held back yet: the Guard comes in the fourth hour."

    def test_guns_that_stand_on_the_field_answer_before_guns_still_on_the_road(self):
        """(The review.) "Mass the guns" where the guns already stand said that
        ANOTHER battery "has not come up yet"."""
        guns = _row("Senarmont", 6000, arm="artillery")
        late = _row("Drouot", 6000, arm="artillery", road="left", hour=5)
        hand = _fight([NEY, guns, late], [MACK], LEVEL, seed=1, hand=_hand(ask=True))["record"]["hand"]
        now = hand["now"]["blocks"]
        stands = {state[2] for block_id, state in now.items() if block_id.startswith("a")
                  and state[2] in bf.PARTS and block_id in
                  next(r["blocks"] for r in _fight([NEY, guns, late], [MACK], LEVEL, seed=1,
                                                   hand=_hand(ask=True))["record"]["sides"]["attacker"]["corps"]
                       if r["name"] == "Senarmont")}
        assert len(stands) == 1
        why = {o["part"]: (o["ok"], o["why"]) for o in hand["offer"] if o["word"] == "guns"}
        there = stands.pop()
        assert why[there] == (0, "The guns already stand there.")
        assert all(ok == 1 for part, (ok, _why) in why.items() if part != there)       # they can be massed elsewhere
        # ... and with no guns on the field yet, the battery on the road is named with its hour
        alone = _fight([NEY, late], [MACK], LEVEL, seed=1, hand=_hand(ask=True))["record"]["hand"]
        assert {o["why"] for o in alone["offer"] if o["word"] == "guns"} == {
            "Drouot's guns have not come up yet: they come in the fifth hour."}

    def test_the_rounds_watched_are_the_rounds_of_the_battle_applied(self):
        """Law 11 with roads: fought again with the next answer it is the same
        day to that hour."""
        first = _fight(ROADED_A, [MACK], LEVEL, seed=4, hand=_hand(ask=True))
        whole = _fight(ROADED_A, [MACK], LEVEL, seed=4,
                       hand=_hand(ask=True, final=True, words=[[1, "stand", ""], [2, "stand", ""]]))
        assert first["halted"] == 3
        assert json.dumps(whole["record"]["timeline"][:3], sort_keys=True) == json.dumps(
            first["record"]["timeline"], sort_keys=True)


# ═══════════════════════════════════════════════════════════════════════
# 4. The words
# ═══════════════════════════════════════════════════════════════════════

class TestTheFieldsWords:

    def _event(self, **more):
        return dict({"t": "arrive", "side": "attacker", "corps": "Soult"}, **more)

    def test_an_arrival_is_said_by_its_road_and_never_by_its_province(self):
        line = bf._road_line
        soult, davout = {"name": "Soult", "arm": "infantry"}, {"name": "Davout", "arm": "infantry"}
        assert line(self._event(part="right", road="right"), 0, soult, "Soult", "Ney", "Mack", "right") == (
            "Soult comes up on Ney's right and falls on Mack's flank.")
        assert line(self._event(part="centre", road="right", open=1), 0, soult, "Soult", "Ney", "Mack",
                    "centre") == ("Soult comes up on Ney's right, finds no enemy before him, and turns on "
                                  "Mack's centre.")
        assert line(self._event(part="centre", road="behind", rear=1), 0, davout, "Davout", "Ney", "Mack",
                    "centre") == "Davout comes up behind Mack's line."
        assert line(self._event(part="centre", road="behind", rear=1), 0, dict(davout, closes=1), "Davout",
                    "Ney", "Mack", "centre") == "Davout comes up behind Mack's line: Mack's road back is closed."
        assert line(self._event(part="left", road="own"), 0, davout, "Davout", "Ney", "Mack", "left") == (
            "Davout comes up behind Ney's line and goes in on the left.")
        # the enemy's corps, in the same words: where it comes in — his own frame
        kienmayer = {"name": "Kienmayer", "arm": "infantry"}
        assert line(self._event(side="defender", part="right", road="left"), 1, kienmayer, "Kienmayer", "Mack",
                    "Ney", "right") == "Kienmayer comes up on Mack's left and falls on Ney's flank."
        assert line(self._event(side="defender", part="centre", road="behind", rear=1), 1,
                    dict(kienmayer, closes=1), "Kienmayer", "Mack", "Ney", "centre") == (
            "Kienmayer comes up behind Ney's line: Ney's road back is closed.")

    def test_the_horse_the_guard_and_the_guns_are_called_what_they_are(self):
        """(The review: "Napoleon comes up and is held back behind Ney's line" —
        the Guard under another name, and a side it never came from.)"""
        line = bf._road_line
        murat = {"name": "Murat", "arm": "cavalry"}
        guard = {"name": "Napoleon", "arm": "infantry", "sovereign": True}
        guns = {"name": "Senarmont", "arm": "artillery"}
        held = self._event(part="", road="right")
        assert line(held, 0, murat, "Murat", "Ney", "Mack", "") == (
            "Murat's horse comes up on Ney's right and is held back.")
        assert line(self._event(part="", road="left"), 0, guard, "Napoleon", "Ney", "Mack", "") == (
            "Napoleon's Guard comes up on Ney's left and is held back.")
        assert line(self._event(part="", road="own"), 0, guard, "Napoleon", "Ney", "Mack", "") == (
            "Napoleon's Guard comes up behind Ney's line and is held back.")
        assert line(self._event(part="", road="behind", rear=1), 0, dict(guard, closes=1), "Napoleon", "Ney",
                    "Mack", "") == ("Napoleon's Guard comes up behind Mack's line and is held back there: "
                                    "Mack's road back is closed.")
        assert line(self._event(part="centre", road="behind", rear=1), 0, dict(murat, closes=1), "Murat", "Ney",
                    "Mack", "centre") == "Murat's horse comes up behind Mack's line: Mack's road back is closed."
        assert line(self._event(part="centre", road="own"), 0, guns, "Senarmont", "Ney", "Mack", "centre") == (
            "Senarmont's guns come up behind Ney's line and go in at the centre.")
        assert bf._called({"name": "ArchdukeCharles", "lead": True, "sovereign": True}) == (
            "Archduke Charles", False)                               # a sovereign who LEADS is the man
        assert bf._called(None, "Soult") == ("Soult", False)

    def test_with_the_flank_seam_down_the_line_claims_no_flank(self, monkeypatch):
        monkeypatch.setattr(bf, "a_road_hits_the_flank", lambda: False)
        assert bf._road_line(self._event(part="right", road="right"), 0, None, "Soult", "Ney", "Mack",
                             "right") == "Soult comes up on Ney's right."

    def test_the_line_that_says_why_names_the_road(self):
        routs = (None, lambda own, his, lift=0: own > 9000)
        said = set()
        for seed in range(12):
            fought = _fight(ROADED_A, [MACK], (90000.0, 52000.0), seed=seed, routs=routs)
            said.add(re.sub(r"(second|third|fourth|fifth|sixth|seventh|eighth)", "Nth", fought["record"]["why"]))
        assert any(line.startswith("Soult came up on Ney's right in the Nth hour; he took Mack's left")
                   for line in said), said

    def test_a_corps_across_his_road_is_said_when_his_army_gives_way(self):
        soult = _row("Soult", 18000, road="right", hour=2)
        routs = (None, lambda own, his, lift=0: own > 9000)

        def lines(corps):
            return {_fight([NEY, corps, soult], [MACK], (90000.0, 52000.0), seed=seed, routs=routs)["record"]["why"]
                    for seed in range(8)}
        said = lines(_row("Davout", 15600, road="behind", hour=2, closes=1))
        assert all("road back" in line for line in said), said
        assert any("Davout stood behind Mack's line: Mack's road back was closed." in line
                   or "Davout came up behind Mack's line in the second hour, closing Mack's road back" in line
                   for line in said)
        # where the map does not close it (or the seam is down) nothing is claimed
        plain = lines(_row("Davout", 15600, road="behind", hour=2))
        assert plain and not any("road back" in line for line in plain), plain
        # the Guard held back behind his line is named as what it is
        guard = lines(_row("Napoleon", 6000, sovereign=True, road="behind", hour=2, closes=1))
        assert all("Napoleon's Guard stood behind Mack's line: Mack's road back was closed." in line
                   for line in guard), guard

    def test_every_new_line_is_plain_and_whole(self):
        lines = []
        a = ROADED_A + [_row("Murat", 13200, arm="cavalry", road="behind", hour=4, closes=1)]
        for seed in range(6):
            record = _fight(a, [MACK], LEVEL, seed=seed, hand=_hand(ask=True, final=True))["record"]
            lines += [hour["said"] for hour in record["timeline"]] + [record["why"]]
        fought = len(lines)
        # (the review: an hour says one line, so most of the road's lines were never
        # looked at) — every line the road can say, of every kind of corps, either side
        kinds = [{"name": "Davout", "arm": "infantry"}, {"name": "Murat", "arm": "cavalry"},
                 {"name": "Napoleon", "arm": "infantry", "sovereign": True},
                 {"name": "Senarmont", "arm": "artillery"}]
        for kind in kinds:
            for closes in (0, 1):
                row = dict(kind, closes=closes)
                for road in bf.ROADS:
                    for part in ("", "left", "centre", "right"):
                        for extra in ({}, {"open": 1}, {"rear": 1}):
                            for side in (0, 1):
                                event = dict({"t": "arrive", "side": bf.SIDES[side], "corps": kind["name"],
                                              "part": part, "road": road}, **extra)
                                lines.append(bf._road_line(event, side, row, kind["name"], "Ney", "Mack", part))
                    for seat in ("left", "centre", "right", "reserve", "behind"):
                        for whence in ("", "Munich"):
                            card = dict(row, road=road, seat=seat, hour=4, **({"from": whence} if whence else {}))
                            lines.append(bh._road_note(card, "Mack"))
                            for marching in (True, False):
                                closed = bh._closed_by_the_road(card, marching, "Mack")
                                if closed:
                                    lines.append(closed)
        lines.append(bh._closed_by_the_road({"lead": True}, True, "Mack"))
        coming = [{"name": k["name"], "hour": 3 + i, "road": road, "place": place}
                  for i, (k, road, place) in enumerate(zip(kinds, ("left", "behind", "right", "own"),
                                                           ("left", "behind", "reserve", "")))]
        still = bh._still_to_come({"hand": {"coming": coming},
                                   "sides": {"attacker": {"corps": [dict(k) for k in kinds]}}})
        assert still == ["Davout, on your left in the third hour", "Murat's horse, behind the enemy's line in "
                         "the fourth hour", "the Guard, on your right in the fifth hour",
                         "Senarmont's guns, behind your line in the sixth hour"]
        lines.append("Still to come: " + "; ".join(still) + ".")
        assert len(lines) > fought + 300
        for line in lines:
            assert line and line[0].isupper() and line.rstrip()[-1] in ".!?", line
            assert "_" not in line and "  " not in line, line
            assert not re.search(r"\b(own|behind_seat|roaded|flanked|rear=|None)\b", line), line
            assert " ," not in line and ".." not in line and " ." not in line and ":." not in line, line


class TestADayLostSaysHow:
    """The user's answer: "Keep the banner, fix the line"."""

    def _record(self, why="Neither line broke before night.", gave_way=""):
        return {"gave_way": gave_way, "why": why,
                "sides": {"attacker": {"lead": "ArchdukeCharles"}, "defender": {"lead": "Bernadotte"}}}

    def test_a_day_lost_on_points_says_who_had_the_better_of_it(self):
        record = self._record()
        bf.say_how_the_day_went(record, "attacker_tactical_victory")
        assert record["why"] == ("Neither line broke before night, but Archduke Charles had the better "
                                 "of the day: Bernadotte lost many more men.")
        held = self._record()
        bf.say_how_the_day_went(held, "defender_tactical_victory")
        assert held["why"].endswith("but Bernadotte had the better of the day: Archduke Charles lost many "
                                    "more men.")
        assert "much" not in record["why"] and "far" not in record["why"]     # (the review: the rule is
        #                                    half as many again — "far the heavier" overstated it)

    def test_what_follows_the_line_is_kept(self):
        record = self._record("Neither line broke before night. You sent in the Guard at the centre "
                              "after the sixth hour.")
        bf.say_how_the_day_went(record, "attacker_tactical_victory")
        assert record["why"].endswith("lost many more men. You sent in the Guard at the centre after the "
                                      "sixth hour.")

    def test_a_drawn_day_an_army_that_gave_way_and_an_attack_broken_off_are_left_as_they_were(self):
        for outcome in ("stalemate", "", "mutual_destruction"):
            record = self._record()
            bf.say_how_the_day_went(record, outcome)
            assert record["why"] == "Neither line broke before night."
        gone = self._record("Mack's army gave way in the sixth hour under its losses.", gave_way="defender")
        bf.say_how_the_day_went(gone, "attacker_victory")
        assert gone["why"] == "Mack's army gave way in the sixth hour under its losses."
        off = dict(self._record("You broke off the attack after the third hour; neither army had left the "
                                "field."), hand={"broke_off": "attacker"})
        bf.say_how_the_day_went(off, "defender_tactical_victory")
        assert off["why"].startswith("You broke off the attack")

    def test_a_wing_driven_in_on_a_day_lost_says_both(self):
        record = self._record("Bernadotte's left was driven in, but his army held till night.")
        bf.say_how_the_day_went(record, "attacker_tactical_victory")
        assert record["why"] == ("Bernadotte's left was driven in, but his army held till night. Archduke "
                                 "Charles had the better of the day: Bernadotte lost many more men.")

    def test_with_the_seam_down_the_line_is_as_it_was(self, monkeypatch):
        monkeypatch.setattr(bf, "a_day_lost_says_how", lambda: False)
        record = self._record()
        bf.say_how_the_day_went(record, "attacker_tactical_victory")
        assert record["why"] == "Neither line broke before night."


class TestTheMenSaid:
    """The user's answer: "The men who fought"."""

    def test_the_clause_is_said_again_with_the_men_who_stood_on_the_field(self):
        why = ["you had more men — 100,000 against 52,000", "your bold temper +15%"]
        assert bf.the_men_said(why, 65700, 52000, 1.25) == [
            "you had more men — 65,700 against 52,000", "your bold temper +15%"]
        assert bf.the_men_said(why, 56000, 60000, 1.25)[0] == "the numbers were close — your 56,000 against 60,000"
        assert bf.the_men_said(why, 40000, 60000, 1.25)[0] == "he had more men — 60,000 against your 40,000"
        assert bf.the_men_said(["he had more men — 60,000 against your 40,000"], 70000, 50000, 1.25) == [
            "you had more men — 70,000 against 50,000"]

    def test_a_list_with_no_such_clause_or_no_men_is_left_alone(self):
        why = ["your bold temper +15%"]
        assert bf.the_men_said(why, 65700, 52000, 1.25) == why
        assert bf.the_men_said(None, 1, 1, 1.25) is None
        clause = ["you had more men — 100,000 against 52,000"]
        assert bf.the_men_said(clause, 0, 52000, 1.25) == clause

    def _says(self, record, outcome, halted=0):
        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.field_setup = {"fought": {"record": record, "halted": halted}}
        ctx.battle_result = {"outcome": outcome}
        payload = {"player_side": "attacker", "attacker": {"committed_total": 100000},
                   "defender": {"committed_total": 52000},
                   "why": ["you had more men — 100,000 against 52,000", "your bold temper +15%"],
                   "verdict_told": "You lost. Why: you had more men — 100,000 against 52,000; your bold temper +15%."}
        CombatExecutor._field_says(ctx, payload)
        return payload

    def _record(self):
        return {"gave_way": "", "why": "Neither line broke before night.", "sides": {
            "attacker": {"lead": "Ney", "corps": [
                {"name": "Ney", "men": 24000}, {"name": "Davout", "men": 15600, "whole": 26000},
                {"name": "Soult", "men": 9000, "whole": 30000, "off": 1}]},        # the day ended before his hour
            "defender": {"lead": "Mack", "corps": [{"name": "Mack", "men": 52000}]}}}

    def test_the_executor_says_the_days_own_line_and_one_figure_everywhere(self):
        """(The review: only the two pure functions were tested — never that the
        executor hands them the battle's real outcome, the men who stood on the
        field, or the headline.)"""
        record = self._record()
        payload = self._says(record, "defender_tactical_victory")
        assert record["why"] == ("Neither line broke before night, but Mack had the better of the day: Ney "
                                 "lost many more men.")
        ours, his = payload["attacker"], payload["defender"]
        assert (ours["committed_total"], ours["marched_total"]) == (39600, 50000)      # Soult never stood there
        assert his["committed_total"] == 52000 and "marched_total" not in his
        assert payload["why"] == ["he had more men — 52,000 against your 39,600", "your bold temper +15%"]
        assert payload["verdict_told"] == ("You lost. Why: he had more men — 52,000 against your 39,600; your "
                                           "bold temper +15%.")

    def test_a_look_ahead_stopped_for_a_word_names_no_winner(self):
        """(The review.) At a stop the line named a winner off a battle half fought."""
        record = self._record()
        self._says(record, "defender_tactical_victory", halted=3)
        assert record["why"] == "Neither line broke before night."

    def test_a_side_with_no_men_counted_keeps_the_tables_figure(self):
        record = self._record()
        record["sides"]["defender"]["corps"] = []
        payload = self._says(record, "stalemate")
        assert payload["defender"]["committed_total"] == 52000          # nothing to count: left as it was
        assert payload["why"][0] == "you had more men — 100,000 against 52,000"

    def test_the_margin_is_the_tables_own(self):
        from backend.game_logic.battle_telling import BETTER_MARGIN
        assert BETTER_MARGIN == 1.25
        source = (REPO / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        assert "_battle_field.the_men_said(was, men[ours], men[his], BETTER_MARGIN)" in source


# ═══════════════════════════════════════════════════════════════════════
# 5. The road — a served 1805 board, the field raised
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


def _to_the_end(client, reply):
    for _ in range(6):
        if not reply.get("battle_hand"):
            break
        reply = _answer(client, "word", word={"word": "stand", "part": ""})
    return reply


def _state(world, drop=()):
    state = json.loads(json.dumps(world.to_dict(), sort_keys=True, default=str))
    for key in drop:
        state.pop(key, None)
    return json.dumps(state, sort_keys=True)


def _every_march_arrives(monkeypatch, score=95):
    """Every corps that may march to the guns does, on the same good march
    (the class's method — `M.executor`'s own is a bound copy)."""
    monkeypatch.setattr(CombatExecutor, "_calculate_arrival_score",
                        lambda self, corps, lead, world, rng=None: score)
    _one_bar(monkeypatch)


def _one_bar(monkeypatch, bar=65):
    """One bar for every march (a court's doctrine moves it: Austria's by ten)."""
    monkeypatch.setattr(CombatExecutor, "_arrival_threshold", lambda self, *args, **kwargs: bar)


class TestTheCardSaysWhereAndWhen:
    """The user's answer: "No, it fights where it comes in"."""

    def test_the_opening_card_names_each_corps_road_and_hour(self, board):
        card = _order(board)["battle_hand"]
        rows = {c["shown"]: c for c in card["corps"]}
        assert {name: (row["road"], row["hour"], row["from"], row["seat"]) for name, row in rows.items()} == {
            "Ney": ("", 0, "", "centre"),
            "Davout": ("own", 2, "Rhineland", "left"),
            "Lannes": ("right", 2, "Franche-Comte", "right"),
            "Murat": ("right", 5, "Franche-Comte", "reserve"),
            "Napoleon": ("right", 2, "Lorraine", "reserve")}
        # the road's own sentence, one a corps (it stands beside his buttons)
        assert {name: row["road_says"] for name, row in rows.items()} == {
            "Ney": "",
            "Davout": "Comes up behind your line in the second hour, from Rhineland.",
            "Lannes": "Comes up on your right in the second hour, from Franche-Comte.",
            "Murat": "Comes up on your right in the fifth hour, from Franche-Comte, and is held back.",
            "Napoleon": "Comes up on your right in the second hour, from Lorraine, and is held back."}
        # FUN-B2's notes are as they were; a gift has its own line
        assert rows["Murat"]["note"] == "Horse." and rows["Davout"]["note"] == ""
        assert rows["Napoleon"]["note"] == ("The Guard: it stays held back, and goes in at your word "
                                            "alone (2 points).")
        assert rows["Lannes"]["gift_says"] == ("Roland of the Army: he marches to the sound of the guns, "
                                               "and comes up sooner.")
        assert rows["Davout"]["gift_says"] == ""
        assert {name: row["closed"] for name, row in rows.items()} == {
            "Ney": "He opens the battle: his corps holds the whole front until the others come up.",
            "Davout": "",
            "Lannes": "He comes onto the field on your right, so that is where he fights.",
            "Murat": "The horse comes up after the battle has begun, and is held back until you loose it.",
            "Napoleon": "The Guard comes up after the battle has begun, and is held back."}
        assert all(row["late"] == row["hour"] for row in rows.values())
        # the field laid at dawn: Ney's corps alone, along the whole front
        dawn = {b["corps"]: b["at"] for b in card["record"]["blocks"].values() if b["at"] != "off"}
        assert set(dawn) == {"Ney"}
        assert sorted(b["at"] for b in card["record"]["blocks"].values() if b["corps"] == "Ney") == [
            "centre", "left", "right"]

    def test_a_corps_whose_road_decides_its_place_takes_no_other(self, board):
        _order(board)
        look = _answer(board, "look", card={"seats": {"Lannes": "left", "Murat": "centre",
                                                      "Napoleon": "centre", "Davout": "centre"}})
        card = look["battle_hand"]
        assert {c["shown"]: c["seat"] for c in card["corps"]} == {
            "Ney": "centre", "Davout": "centre", "Lannes": "right", "Murat": "reserve", "Napoleon": "reserve"}
        assert M.world._pending_battle["card"]["seats"] == {"Davout": "centre"}
        reply = _answer(board, "leave")
        arrivals = _arrivals({"record": reply["battle_diorama"]["battlefield"]})
        assert (2, "Davout", "centre", "own") in arrivals and (2, "Lannes", "right", "right") in arrivals

    def test_a_corps_behind_our_line_is_not_sent_to_the_reserve(self, board):
        _order(board)
        _answer(board, "look", card={"seats": {"Davout": "reserve"}})
        assert M.world._pending_battle["card"]["seats"] == {}
        assert bh.road_fixes_the_place({"road": "right", "seat": "right"}) is True
        assert bh.road_fixes_the_place({"road": "own", "seat": "left"}) is False
        assert bh.road_fixes_the_place({"road": "own", "seat": "reserve"}) is True      # horse, the Guard
        assert bh.road_fixes_the_place({"road": "", "seat": "centre"}) is False

    def test_a_stop_says_who_is_still_to_come(self, board):
        _order(board)
        stop = _answer(board, "fight")["battle_hand"]
        assert stop["state"] == "stop" and stop["hour"] == 3
        assert stop["coming"] == ["Murat's horse, on your right in the fifth hour"]
        assert stop["coming_line"] == "Still to come: Murat's horse, on your right in the fifth hour."
        # (the review) a stop says nothing yet of how the day went, and nothing of an
        # enemy corps' whole strength: both are the end's
        assert stop["record"]["why"] == ""
        assert all("whole" not in row for row in stop["record"]["sides"]["defender"]["corps"])
        assert stop["held"] == "Held back: the Guard (6,000 men)."

    def test_nothing_has_happened_while_the_card_stands(self, board):
        before = _state(M.world, TB.INERT_KEYS)                   # (the typed line is kept in the history)
        _order(board)
        _answer(board, "look", card={"seats": {"Davout": "right"}})
        assert _state(M.world, TB.INERT_KEYS) == before
        _answer(board, "cancel")
        assert _state(M.world, TB.INERT_KEYS) == before and not bh.waits(M.world)

    def test_the_battle_applied_is_the_battle_watched(self, board):
        _order(board)
        stop = _answer(board, "fight")["battle_hand"]
        watched = json.dumps(stop["record"]["timeline"], sort_keys=True)
        final = _to_the_end(board, {"battle_hand": stop})
        record = final["battle_diorama"]["battlefield"]
        assert json.dumps(record["timeline"][:3], sort_keys=True) == watched
        assert not bh.waits(M.world)


class TestTheFogLaw:
    """The field never shows where an ENEMY corps marched from — and nothing
    of an enemy corps before it has come."""

    def test_a_row_carries_a_province_for_the_players_own_corps_alone(self, board, monkeypatch):
        _every_march_arrives(monkeypatch)
        world = M.world
        world.get_marshal("ArchdukeJohn").location = "Munich"          # an Austrian corps next to the field
        _order(board)
        reply = _answer(board, "leave")
        record = reply["battle_diorama"]["battlefield"]
        ours = record["sides"]["attacker"]["corps"]
        theirs = record["sides"]["defender"]["corps"]
        assert [r["name"] for r in theirs] == ["Mack", "ArchdukeJohn"]
        assert all("from" in r for r in ours if r.get("road"))
        john = theirs[1]
        assert john["road"] == "own" and john["hour"] == 2 and "from" not in john   # seen to come, never whence
        assert "Munich" not in json.dumps(record)
        assert "Munich" not in json.dumps(reply["battle_diorama"].get("script") or {})

    def test_an_enemy_corps_still_on_the_road_is_in_nothing_a_stop_sends(self, board, monkeypatch):
        monkeypatch.setattr(CombatExecutor, "_calculate_arrival_score",
                            lambda self, corps, lead, world, rng=None: 95 if corps.nation == "France" else 67)
        _one_bar(monkeypatch)                                     # 67 against 65: he comes at the last hour
        M.world.get_marshal("ArchdukeJohn").location = "Munich"
        card = _order(board)["battle_hand"]
        assert "ArchdukeJohn" not in json.dumps(card) and "Archduke John" not in json.dumps(card)
        stop = _answer(board, "fight")["battle_hand"]
        assert stop["hour"] == 3
        told = json.dumps(stop)
        assert "ArchdukeJohn" not in told and "Archduke John" not in told      # he comes in the sixth hour
        record = stop["record"]
        assert [r["name"] for r in record["sides"]["defender"]["corps"]] == ["Mack"]
        assert all(state[2] != "off" for hour in record["timeline"] for block_id, state in hour["blocks"].items()
                   if record["blocks"][block_id]["side"] == "defender")
        assert set(record["hand"]["now"]["blocks"]) == set(record["blocks"])
        # ... and when he has come he is named, in the place he fights
        final = _to_the_end(board, {"battle_hand": stop})
        theirs = final["battle_diorama"]["battlefield"]["sides"]["defender"]["corps"]
        assert [r["name"] for r in theirs] == ["Mack", "ArchdukeJohn"] and theirs[1]["hour"] == 6

    def test_a_look_at_the_card_tells_nothing_of_the_enemy_either(self, board, monkeypatch):
        """(The review: only the first card was looked at.) Each change to the
        card is answered with a new look ahead — it too names no enemy corps."""
        _every_march_arrives(monkeypatch)
        M.world.get_marshal("ArchdukeJohn").location = "Munich"
        _order(board)
        look = _answer(board, "look", card={"seats": {"Davout": "centre"}})
        told = json.dumps(look["battle_hand"])                    # (the map beside it shows what the map shows)
        assert "ArchdukeJohn" not in told and "Archduke John" not in told
        record = look["battle_hand"]["record"]
        assert record["sides"]["defender"] == {"corps": [], "lead": ""} and record["timeline"] == []
        assert record["why"] == ""
        assert all(block["side"] == "attacker" for block in record["blocks"].values())

    def test_an_enemy_corps_on_the_field_at_a_stop_is_seen_but_its_whole_strength_is_the_ends(self, board,
                                                                                               monkeypatch):
        """(The review.) Once on the field an enemy corps' row carried its WHOLE
        strength at a stop — a figure the end screen gives, not a stop."""
        _every_march_arrives(monkeypatch)
        M.world.get_marshal("ArchdukeJohn").location = "Munich"
        _order(board)
        stop = _answer(board, "fight")["battle_hand"]
        theirs = stop["record"]["sides"]["defender"]["corps"]
        assert [r["name"] for r in theirs] == ["Mack", "ArchdukeJohn"]                # he has come: he is seen
        assert all("whole" not in r and "from" not in r for r in theirs)
        ours = stop["record"]["sides"]["attacker"]["corps"]
        assert any(r.get("whole") for r in ours)                                      # our own are ours to know

    def test_the_stops_scrub_hides_a_corps_only_while_it_is_off_the_field(self):
        record = {"blocks": {"a0": {"side": "attacker", "at": "centre"},
                             "d0": {"side": "defender", "at": "centre"},
                             "d1": {"side": "defender", "at": "off"},
                             "d2": {"side": "defender", "at": "off"}},
                  "timeline": [{"hour": 1, "blocks": {"a0": [1, 0, "centre"], "d0": [1, 0, "centre"],
                                                      "d1": [1, 0, "off"], "d2": [1, 0, "off"]}},
                               {"hour": 2, "blocks": {"a0": [1, 0, "centre"], "d0": [1, 0, "centre"],
                                                      "d1": [1, 0, "left"], "d2": [1, 0, "off"]}}],
                  "sides": {"attacker": {"corps": [{"name": "Ney", "blocks": ["a0"]}]},
                            "defender": {"corps": [{"name": "Mack", "blocks": ["d0"]},
                                                   {"name": "Came", "blocks": ["d1"]},
                                                   {"name": "Coming", "blocks": ["d2"]}], "lead": "Mack"}}}
        bh._hide_what_has_not_come(record)
        assert set(record["blocks"]) == {"a0", "d0", "d1"}
        assert [r["name"] for r in record["sides"]["defender"]["corps"]] == ["Mack", "Came"]
        assert all("d2" not in hour["blocks"] for hour in record["timeline"])
        assert "Coming" not in json.dumps(record)


class TestACorpsBehindHimClosesTheRoad:
    """The user's answer: "Yes, the road is closed". A corps that marches to
    the guns leaves its province — it stands in the battle's — so the retreat's
    own "no retreat into enemies" does not bar the road it came by: the field's
    rule does, for a corps that really stood behind his line."""

    NOTE = {"nation": "Austria", "at": ["Swabia"], "closed": ["Munich"], "battle": "Swabia"}

    def test_davout_from_munich_closes_macks_road_and_the_card_and_the_field_say_so(self, board, monkeypatch):
        _every_march_arrives(monkeypatch)
        world = M.world
        world.get_marshal("Davout").location = "Munich"               # behind Mack, as Ney comes from the Rhineland
        card = _order(board)["battle_hand"]
        davout = next(c for c in card["corps"] if c["shown"] == "Davout")
        assert (davout["road"], davout["seat"], davout["from"]) == ("behind", "behind", "Munich")
        assert davout["road_says"] == ("Comes up behind Mack's line in the second hour, from Munich, and "
                                       "closes his road back.")
        assert davout["closed"] == "He comes onto the field behind Mack's line, so that is where he fights."
        assert not getattr(world, "_roads_closed", None)              # nothing is closed before the field is fought
        reply = _answer(board, "leave")
        record = reply["battle_diorama"]["battlefield"]
        row = next(r for r in record["sides"]["attacker"]["corps"] if r["name"] == "Davout")
        assert row["closes"] == 1 and "across" not in record
        came = [e for hour in record["timeline"] for e in hour["events"]
                if e.get("t") == "arrive" and e["corps"] == "Davout"]
        assert came and came[0]["road"] == "behind" and came[0].get("rear") == 1
        assert bf._road_line(came[0], 0, row, "Davout", "Ney", "Mack", came[0]["part"]) == (
            "Davout comes up behind Mack's line: Mack's road back is closed.")
        assert [dict(n, turn=0) for n in world._roads_closed] == [dict(self.NOTE, turn=0)]
        assert world.get_marshal("Davout").location == "Swabia"       # he marched to the guns: Munich stands empty
        assert world.get_marshal("Mack").location != "Munich"         # ... and Mack did not walk down that road

    def test_a_corps_that_never_reached_the_field_closes_nothing(self, board, monkeypatch):
        """(The review.) Davout barely made his march — the sixth hour — and
        Mack's army gave way long before it: Davout never stood behind him. The
        road was closed all the same, from the order of battle, and Mack was
        taken without Davout firing a shot."""
        monkeypatch.setattr(CombatExecutor, "_calculate_arrival_score",
                            lambda self, corps, lead, world, rng=None: 66 if corps.name == "Davout" else 10)
        _one_bar(monkeypatch)                                         # 66 against 65: the sixth hour; no other marches
        world = M.world
        world.get_marshal("Davout").location = "Munich"
        world.get_marshal("Mack").morale = 12                         # his army gives way in the first hours
        world.get_marshal("Ney").strength = 60000
        _order(board)
        reply = _answer(board, "leave")
        tableau = reply["battle_diorama"]
        record = tableau["battlefield"]
        assert record["gave_way"] == "defender" and record["ended"] < 6
        rows = record["sides"]["attacker"]["corps"]
        davout = next(r for r in rows if r["name"] == "Davout")
        assert davout["hour"] == 6 and davout.get("off") == 1         # he never came onto the field ...
        assert not getattr(world, "_roads_closed", None)              # ... so he closed nothing
        mack = world.get_marshal("Mack")
        assert mack.location == "Munich" and int(mack.strength) > 0   # the road was open, and Mack took it
        # ... and "the men who fought" count only who stood on the field (the review)
        stood = [r for r in rows if not r.get("off")]
        assert [r["name"] for r in stood] == ["Ney"]
        assert tableau["attacker"]["committed_total"] == sum(r["men"] for r in stood) == 60000
        assert "marched_total" not in tableau["attacker"]
        assert tableau["why"][0].startswith(("you had more men — 60,000 against ",
                                             "the numbers were close — your 60,000 against "))

    def test_only_a_corps_that_stands_behind_his_line_as_the_day_ends_closes_it(self):
        davout = _row("Davout", 15600, road="behind", hour=2, closes=1)
        fought = _fight([NEY, davout], [MACK], LEVEL, seed=1)
        assert fought["across"] == {"attacker": ["Davout"], "defender": []}
        assert "across" not in fought["record"]
        # the map does not say so: nothing
        plain = _fight([NEY, dict(davout, closes=0)], [MACK], LEVEL, seed=1)
        assert plain["across"] == {"attacker": [], "defender": []}
        # the day ended before his hour: nothing
        routs = (None, lambda own, his, lift=0: True)                 # Mack's army gives way in the first hour
        early = _fight([NEY, dict(davout, hour=4)], [MACK], LEVEL, seed=1, routs=routs)
        assert early["record"]["gave_way"] == "defender" and early["across"]["attacker"] == []
        # his own army beaten after he came: he stands nowhere
        lost = _fight([NEY, davout], [MACK], LEVEL, seed=1, routs=(lambda own, his, lift=0: own > 2500, None))
        assert lost["record"]["gave_way"] == "attacker" and (2, "Davout", "centre", "behind") in _arrivals(lost)
        assert lost["across"]["attacker"] == []
        # the horse and the Guard held back behind his line close it too
        held = _fight([NEY, _row("Murat", 13200, arm="cavalry", road="behind", hour=2, closes=1),
                       _row("Napoleon", 6000, sovereign=True, road="behind", hour=2, closes=1)],
                      [MACK], LEVEL, seed=1)
        assert held["across"]["attacker"] == ["Murat", "Napoleon"]

    def test_the_emperor_behind_him_is_held_back_there_and_closes_it_too(self, board, monkeypatch):
        _every_march_arrives(monkeypatch)
        world = M.world
        world.get_marshal("Napoleon").location = "Munich"
        card = _order(board)["battle_hand"]
        guard = next(c for c in card["corps"] if c["shown"] == "Napoleon")
        assert (guard["road"], guard["seat"], guard["guard"]) == ("behind", "reserve", True)
        assert guard["road_says"] == ("Comes up behind Mack's line in the second hour, from Munich, is held "
                                      "back there, and closes his road back.")
        assert guard["closed"] == ("The Guard comes up behind Mack's line, and is held back there until you "
                                   "send it in.")
        _answer(board, "leave")
        assert [dict(n, turn=0) for n in world._roads_closed] == [dict(self.NOTE, turn=0)]

    def test_the_retreat_scan_skips_a_closed_road_and_only_that_army_and_that_turn(self, board):
        world = M.world
        mack = world.get_marshal("Mack")
        assert world.get_safe_retreat_destination("Mack", "Rhineland") == "Munich"   # the only road he has
        turn = int(world.current_turn)
        world._roads_closed = [dict(self.NOTE, turn=turn)]
        assert world.roads_closed_to(mack) == frozenset({"Munich"})
        assert world.get_safe_retreat_destination("Mack", "Rhineland") is None        # cornered, as at Ulm
        assert world.roads_closed_to(world.get_marshal("ArchdukeJohn")) == frozenset()    # another province
        assert world.roads_closed_to(world.get_marshal("Ney")) == frozenset()             # another nation
        world._roads_closed[0]["turn"] = turn - 1
        assert world.roads_closed_to(mack) == frozenset()             # the turn after, the road is open
        assert world.get_safe_retreat_destination("Mack", "Rhineland") == "Munich"

    def test_each_battles_note_is_its_own(self, board):
        """The next battle's field clears the last battle's note (the review:
        it stayed for every army of that nation standing there, all turn)."""
        world = M.world
        world._roads_closed = [dict(self.NOTE, turn=int(world.current_turn))]
        _order(board)
        assert world._roads_closed                                    # a look ahead touches nothing
        _answer(board, "leave")                                       # the opening: nobody comes up behind him
        assert not world._roads_closed

    def _more(self, world, corps, origin, defending, anchors=None):
        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.world, ctx.marshal, ctx.battle_region_name = world, world.get_marshal("Ney"), "Swabia"
        anchors = anchors or br.anchors_for(world, ["Swabia", "Rhineland", origin])
        roads = {"battle": anchors["Swabia"], "lead": anchors["Rhineland"], "anchors": anchors}
        march = {"marshal": corps.name, "origin": origin, "score": 95, "threshold": 65, "arrived": True}
        return CombatExecutor._field_row_more(ctx, corps, 15600, march, roads, defending)

    def test_only_a_road_the_map_closes_is_said_to_be_closed(self, board):
        world = M.world
        davout = world.get_marshal("Davout")
        got = self._more(world, davout, "Munich", False)
        assert (got["road"], got["closes"], got["from"]) == ("behind", 1, "Munich")
        assert "closes" not in self._more(world, davout, "Franche-Comte", False)      # a flank road closes nothing
        # the guns stand behind their own line on the field: nothing is said of them
        davout.artillery = True
        assert "closes" not in self._more(world, davout, "Munich", False)
        davout.artillery = False
        # an enemy corps behind OUR line: only where its province is beside the one
        # our army would leave (the attack came from the Rhineland)
        john = world.get_marshal("ArchdukeJohn")
        here = br.anchors_for(world, ["Swabia", "Rhineland"])
        away = (2 * here["Rhineland"][0] - here["Swabia"][0], 2 * here["Rhineland"][1] - here["Swabia"][1])
        beside = next(n for n in world.get_region("Rhineland").adjacent_regions if n != "Swabia")
        got = self._more(world, john, beside, True, dict(here, **{beside: away}))
        assert got["road"] == "behind" and got["closes"] == 1 and "from" not in got   # (the fog law)
        far = next(n for n in world.regions if n not in world.get_region("Rhineland").adjacent_regions
                   and n != "Rhineland")
        got = self._more(world, john, far, True, dict(here, **{far: away}))
        assert got["road"] == "behind" and "closes" not in got

    def test_no_road_is_read_where_the_lead_stands_in_the_battles_province_or_the_map_has_no_anchor(
            self, board, monkeypatch):
        world = M.world

        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.world, ctx.marshal, ctx.battle_region_name = world, world.get_marshal("Ney"), "Swabia"
        ctx.attacker_reinforcements, ctx.defender_reinforcements = [], []
        got = CombatExecutor._field_roads(ctx)
        assert got["battle"] == (1328.0, 771.0) and got["lead"] == (1277.0, 666.0)
        ctx.battle_region_name = "Rhineland"                           # he stands on the field itself
        assert CombatExecutor._field_roads(ctx) is None
        ctx.battle_region_name = "Nowhere"                             # the map has no anchor for it
        assert CombatExecutor._field_roads(ctx) is None
        ctx.battle_region_name = "Swabia"
        monkeypatch.setattr(bf, "a_corps_comes_by_its_road", lambda: False)
        assert CombatExecutor._field_roads(ctx) is None

    def test_with_the_seam_down_no_road_is_closed_and_nothing_is_said_of_it(self, board, monkeypatch):
        _every_march_arrives(monkeypatch)
        monkeypatch.setattr(bf, "a_corps_behind_closes_the_road", lambda: False)
        world = M.world
        world.get_marshal("Davout").location = "Munich"
        card = _order(board)["battle_hand"]
        davout = next(c for c in card["corps"] if c["shown"] == "Davout")
        assert davout["road_says"] == "Comes up behind Mack's line in the second hour, from Munich."
        record = _answer(board, "leave")["battle_diorama"]["battlefield"]
        assert not any(r.get("closes") for side in bf.SIDES for r in record["sides"][side]["corps"])
        assert "road back" not in json.dumps(record)
        assert not getattr(world, "_roads_closed", None)
        world._roads_closed = [dict(self.NOTE, turn=int(world.current_turn))]
        assert world.roads_closed_to(world.get_marshal("Mack")) == frozenset()

    def test_the_note_is_never_saved(self, board):
        world = M.world
        world._roads_closed = [dict(self.NOTE, turn=int(world.current_turn))]
        assert "_roads_closed" not in json.dumps(world.to_dict(), default=str)


class TestTheHorseCharges:
    """The user's word, November 29, 2026: "do cavalry behave differently? if
    not, assure they do". Until then a block of horse in the fight fought as a
    block of foot, and "charges" was a word. The horse's rule moves heart,
    never weight: shaken men break at a charge."""

    def _two(self, his_morale=60, square=False, horse_at="centre"):
        """Ney's line with Murat's horse in it, before Mack's — nothing fought yet."""
        mack = dict(MACK, morale=his_morale, **({"square": 1} if square else {}))
        setup = _setup([NEY, _row("Murat", 13200, arm="cavalry")], [mack])
        field = bf._Field(setup, (37200, 52000), LEVEL, (1.0, 1.0), random.Random(1), (None, None))
        horse = [b for b in field.blocks if b.side == 0 and b.arm == "cavalry"]
        assert horse and all(b.at == "reserve" for b in horse)        # held back at dawn, as ever
        for b in horse:
            b.at = horse_at
        his = [b for b in field.blocks if b.side == 1 and b.at == "centre"]
        assert len(his) >= 1 and len([b for b in field.blocks if b.side == 1 and b.at in bf.PARTS]) >= 2
        return field, horse, his

    def _shake(self, block, nerve, dawn=60):
        """Leave this block wavering with this much heart left (it breaks at 25)."""
        block.mood, block.wavered = bf.WAVERING, True
        block.lost = block.men0 * (dawn - nerve) / (bf.NERVE_PER_LOSS * 100.0)

    def test_a_shaken_block_breaks_at_a_charge(self):
        field, _horse, his = self._two()
        self._shake(his[0], nerve=30)                                 # 30 - 8 = 22: under the 25 he breaks at
        field._moods()
        assert his[0].mood == bf.BROKEN and his[0].charged == 1
        charge = [e for e in field.events if e.get("t") in ("charge", "check")]
        assert charge == [{"t": "charge", "side": "attacker", "part": "centre", "corps": "Murat", "struck": 1,
                           "broke": 1, "all": 1 if len(his) == 1 else 0, "square": 0}]
        line = bf._line_for(field, charge[0])
        assert line in ("Murat's horse charges Mack's shaken centre: part of it breaks and runs.",
                        "Murat's horse charges Mack's shaken centre: it breaks and runs.")

    def test_without_the_horse_before_him_the_same_block_stands(self):
        field, _horse, his = self._two(horse_at="reserve")
        self._shake(his[0], nerve=30)
        field._moods()
        assert his[0].mood == bf.WAVERING and his[0].charged == 0
        assert not [e for e in field.events if e.get("t") in ("charge", "check")]

    def test_a_charge_that_breaks_nothing_is_said_so_and_is_made_once(self):
        field, _horse, his = self._two()
        self._shake(his[0], nerve=42)                                 # 42 - 8 = 34: he holds on, shaken worse
        field._moods()
        assert his[0].mood == bf.WAVERING and his[0].charged == 1
        check = [e for e in field.events if e.get("t") in ("charge", "check")]
        assert [(e["t"], e["struck"], e["broke"]) for e in check] == [("check", 1, 0)]
        assert bf._line_for(field, check[0]) == (
            "Murat's horse charges Mack's shaken centre, but his men there hold on.")
        field.events = []
        field._moods()                                                # the next hour: no second charge on him
        assert his[0].charged == 1 and not [e for e in field.events if e.get("t") in ("charge", "check")]

    def test_the_charge_is_heart_and_never_weight(self):
        """A block of horse fires as any block (the field's laws): the rule
        adds nothing to anyone's fire."""
        field, horse, _his = self._two()
        foot = next(b for b in field.blocks if b.side == 0 and b.arm == "infantry" and b.at == "centre")
        per_man = field._fire(0, [foot], "centre") / foot.men0
        assert field._fire(0, [horse[0]], "centre") / horse[0].men0 == pytest.approx(per_man)
        assert bf.CHARGE_NERVE == 8

    def test_men_in_square_are_not_broken_by_a_charge(self):
        field, _horse, his = self._two(square=True)
        self._shake(his[0], nerve=30)
        field._moods()
        assert his[0].mood == bf.WAVERING and his[0].charged == 2     # charged, and stood
        check = [e for e in field.events if e.get("t") in ("charge", "check")]
        assert [(e["t"], e["square"], e["struck"]) for e in check] == [("check", 1, 0)]
        assert bf._line_for(field, check[0]) == (
            "Murat's horse charges Mack's centre, but his men there stand in square: the charge fails.")

    def test_shaken_horse_does_not_charge_home(self):
        field, horse, his = self._two()
        for b in horse:
            b.mood = bf.WAVERING
        self._shake(his[0], nerve=30)
        field._moods()
        assert his[0].charged == 0 and his[0].mood == bf.WAVERING

    def test_with_the_seam_down_a_block_of_horse_fights_as_a_block_of_foot(self, monkeypatch):
        monkeypatch.setattr(bf, "the_horse_charges", lambda: False)
        field, _horse, his = self._two()
        self._shake(his[0], nerve=30)
        field._moods()
        assert his[0].mood == bf.WAVERING and his[0].charged == 0
        assert not [e for e in field.events if e.get("t") in ("charge", "check")]
        behind = _field([NEY, _row("Murat", 13200, arm="cavalry", road="behind", hour=3)], [MACK], LEVEL, seed=1)
        assert behind.came_by[(0, "Murat")][1] in bf.PARTS            # ... and goes straight into his rear

    def test_charges_are_made_in_a_day_fought_and_told_in_its_hours(self):
        """A whole day, the commander's own way: the horse goes in where the
        enemy wavers, and what its charge did is the hour's line."""
        a = [NEY, _row("Murat", 13200, arm="cavalry")]
        d = [dict(MACK, morale=50)]
        told, made = [], 0
        for seed in range(12):
            record = _fight(a, d, LEVEL, seed=seed)["record"]
            for hour in record["timeline"]:
                events = [e for e in hour["events"] if e.get("t") in ("charge", "check")]
                made += len(events)
                if any(e["t"] == "charge" for e in events):
                    told.append(hour["said"])
        assert made >= 6 and told, (made, told)
        assert all(line.startswith("Murat's horse charges Mack's shaken ") and line.endswith("and runs.")
                   or "gives way" in line for line in told), told

    def test_a_commander_on_his_own_sends_his_horse_where_there_are_shaken_men_to_charge(self):
        """(Read off the first measure of the rule: in most battles with horse
        no charge was ever made — "shaken" also meant a part whose shaken men
        had already run, and the horse went there and struck nobody.)"""
        field, horse, his = self._two(horse_at="reserve")
        left = next(b for b in field.blocks if b.side == 1 and b.at == "left")
        self._shake(left, nerve=40)
        field.gone[(1, "right")] = 1                                  # his right: shaken, its men already run
        assert field._ripe(0, ["left", "centre", "right"]) == ["left"]
        left.charged = 1
        assert field._ripe(0, ["left", "centre", "right"]) == []      # a block is charged once
        left.charged = 0
        field.hour = 3
        field.rows[0][0]["nature"] = "aggressive"                     # Ney: he strikes where the enemy wavers
        for b in field.blocks:
            if b.side == 0 and b.at == "reserve" and b.arm != "cavalry":
                b.at = "centre"                                       # nothing but the horse is held back
        field._commit(0)
        went = [e for e in field.events if e.get("t") == "commit"]
        assert [(e["corps"], e["part"], e["charge"]) for e in went] == [("Murat", "left", 1)]

    def test_horse_that_comes_up_behind_him_is_held_back_there_until_it_is_loosed(self):
        a = [NEY, _row("Murat", 13200, arm="cavalry", road="behind", hour=2, closes=1)]
        hand = _hand(points=2, foe=0, ask=True, final=True, words=[[1, "horse", "centre"], [2, "stand", ""]])
        fought = _fight(a, [MACK], LEVEL, seed=1, hand=hand)
        record = fought["record"]
        murat = next(r for r in record["sides"]["attacker"]["corps"] if r["name"] == "Murat")
        assert murat["seat"] == "reserve"
        frames = record["timeline"]
        assert set(frames[1]["rear"]) == set(murat["blocks"])         # held back behind his line
        assert all(_at(fought, 3, i) == "reserve" for i in murat["blocks"])
        assert all(_at(fought, 4, i) == "centre" for i in murat["blocks"])       # loosed at his word ...
        assert set(murat["blocks"]) & set(frames[3]["rear"])          # ... from behind his line
        came = next(e for hour in frames for e in hour["events"] if e.get("t") == "arrive")
        assert bf._road_line(came, 0, murat, "Murat", "Ney", "Mack", "") == (
            "Murat's horse comes up behind Mack's line and is held back there: Mack's road back is closed.")

    def test_the_button_says_what_the_charge_will_do_before_it_is_pressed(self):
        a = [NEY, _row("Murat", 13200, arm="cavalry")]
        seen = set()
        for seed in range(8):
            for morale in (45, 90):
                hand = _fight(a, [dict(MACK, morale=morale)], LEVEL, seed=seed, hand=_hand(ask=True))["record"]["hand"]
                now = hand["now"]["blocks"]
                for offer in hand["offer"]:
                    if offer["word"] != "horse" or not offer["ok"]:
                        continue
                    shaken = any(state[1] == bf.WAVERING and state[2] == offer["part"]
                                 and block_id.startswith("d") for block_id, state in now.items())
                    where = bf._where(0, offer["part"])
                    want = (f"Murat's horse charges {where}: Mack's shaken men there may break at once."
                            if shaken else
                            f"Murat's horse goes in {where}. Mack's men there are steady: the horse will "
                            f"charge them when they waver.")
                    assert offer["does"] == want
                    seen.add(shaken)
        assert seen == {True, False}                                  # both were offered, each in its own words


class TestOneFigureForTheMen:
    """The user's answer: "The men who fought"."""

    def test_the_end_screen_and_why_count_the_men_who_stood_on_the_field(self, board):
        card = _order(board)["battle_hand"]
        on_the_card = sum(c["men"] for c in card["corps"])
        reply = _answer(board, "leave")
        tableau = reply["battle_diorama"]
        assert tableau["attacker"]["committed_total"] == on_the_card == 65700
        assert tableau["attacker"]["marched_total"] == 100000          # every corps whole, kept beside it
        assert tableau["defender"]["committed_total"] == 52000 and "marched_total" not in tableau["defender"]
        assert tableau["why"][0] == "you had more men — 65,700 against 52,000"
        rows = {r["name"]: r for r in tableau["battlefield"]["sides"]["attacker"]["corps"]}
        assert (rows["Davout"]["men"], rows["Davout"]["whole"]) == (15600, 26000)
        assert "whole" not in rows["Ney"]                               # his whole corps fights
        assert {c["shown"]: c["whole"] for c in card["corps"]} == {
            "Ney": 0, "Davout": 26000, "Lannes": 18000, "Murat": 22000, "Napoleon": 10000}

    def test_with_the_seam_down_every_corps_is_counted_whole_as_before(self, board, monkeypatch):
        monkeypatch.setattr(bf, "the_men_shown_are_the_men_who_fought", lambda: False)
        _order(board)
        tableau = _answer(board, "leave")["battle_diorama"]
        assert tableau["attacker"]["committed_total"] == 100000 and "marched_total" not in tableau["attacker"]
        assert tableau["why"][0] == "you had more men — 100,000 against 52,000"
        assert all("whole" not in r for r in tableau["battlefield"]["sides"]["attacker"]["corps"])

    def test_the_tables_own_files_are_not_edited(self):
        """`battle_diorama.py` and `battle_telling.py` are fingerprinted: the
        figure is set right where the payload is already adjusted in place."""
        source = (REPO / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        assert "self._field_says(ctx, _bd_payload)" in source
        for name in ("battle_diorama.py", "battle_telling.py"):
            text = (REPO / "backend" / "game_logic" / name).read_text(encoding="utf-8")
            assert "marched_total" not in text and "the_men_said" not in text


class TestEachMarshalsGiftWhereItTells:

    def test_the_opening_names_the_gifts_at_work_and_no_other(self, board):
        _order(board)
        record = _answer(board, "leave")["battle_diorama"]["battlefield"]
        gifts = {r["name"]: (r["gift"]["name"], r["gift"]["at"])
                 for side in bf.SIDES for r in record["sides"][side]["corps"] if r.get("gift")}
        assert gifts == {"Ney": ("Bravest of the Brave", "day"), "Lannes": ("Roland of the Army", "arrive"),
                         "Murat": ("First Horseman of Europe", "pursuit"), "Napoleon": ("The Presence", "day")}
        says = {r["name"]: r["gift"]["says"] for r in record["sides"]["attacker"]["corps"] if r.get("gift")}
        assert says["Lannes"] == "he marches to the sound of the guns, and comes up sooner."
        assert says["Murat"] == "his men chase a beaten army — up to 5,000 more of its men are lost."
        assert says["Napoleon"] == "every corps of his fights harder where he stands (+10%)."
        assert says["Ney"] == "he leads the attack from the front, and his blow lands harder."

    def test_a_gift_that_does_nothing_here_is_not_shown_here(self, board):
        world = M.world
        gift = CombatExecutor._field_gift

        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.world, ctx.marshal = world, world.get_marshal("Ney")
        davout, lannes, soult = (world.get_marshal(n) for n in ("Davout", "Lannes", "Soult"))
        assert gift(ctx, davout, False, False, True) == {}             # Iron Resolve: nothing coiled
        assert gift(ctx, soult, False, False, True) == {}              # the Drillmaster's gift is the drill-ground's
        assert gift(ctx, lannes, False, False, False) == {}            # Roland tells when he MARCHES
        assert gift(ctx, world.get_marshal("Ney"), True, True, False) == {}     # Ney defending: not his blow
        assert gift(ctx, world.get_marshal("Mack"), True, True, False) == {}    # no gift authored
        davout.iron_resolve_stacks = 2
        assert gift(ctx, davout, True, False, False)["gift"]["says"] == (
            "he attacks out of his defences: +16% on this attack.")
        charles = world.get_marshal("ArchdukeCharles")
        assert gift(ctx, charles, True, True, False)["gift"] == {
            "name": "Habsburg Resolve", "at": "day",
            "says": "his regiments stand steady, and hold longer before they give way."}

    def test_the_other_gifts_tell_where_the_game_makes_them_tell(self, board):
        """(The review: only six men's gifts were ever looked at.)"""
        world = M.world
        gift = CombatExecutor._field_gift

        class _Ctx:
            pass
        ctx = _Ctx()
        ctx.world, ctx.marshal = world, world.get_marshal("Ney")
        bernadotte, massena, kutuzov = (world.get_marshal(n) for n in ("Bernadotte", "Massena", "Kutuzov"))
        assert gift(ctx, bernadotte, False, False, True)["gift"] == {
            "name": "Eyes on a Crown", "at": "arrive",
            "says": "he weighs every order against his own ambitions, and comes up later."}
        assert gift(ctx, bernadotte, False, False, False) == {}        # he did not march: nothing to tell
        massena.strength = int(ctx.marshal.strength) - 1               # outnumbered, leading the defence
        assert gift(ctx, massena, True, True, False)["gift"] == {
            "name": "Child of Victory", "at": "day",
            "says": "outnumbered is where he fights best: his line is harder to hurt."}
        massena.strength = int(ctx.marshal.strength) + 1
        assert gift(ctx, massena, True, True, False) == {}
        assert gift(ctx, kutuzov, True, True, False)["gift"] == {
            "name": "The Old Fox", "at": "beaten", "says": "beaten and chased, he loses half as many men."}
        assert gift(ctx, kutuzov, True, False, False) == {}            # the game halves it for the DEFENCE's lead
        for says in (gift(ctx, world.get_marshal(n), True, d, m).get("gift", {}).get("says", "")
                     for n in ("Bernadotte", "Massena", "Kutuzov", "Murat", "Davout")
                     for d in (True, False) for m in (True, False)):
            assert not re.search(r"harvest|ride down|his works|springs", says), says   # (the review's words)

    def test_with_the_seam_down_no_gift_is_shown(self, board, monkeypatch):
        monkeypatch.setattr(bf, "a_gift_is_shown_where_it_tells", lambda: False)
        _order(board)
        record = _answer(board, "leave")["battle_diorama"]["battlefield"]
        assert not any(r.get("gift") or r.get("title") for side in bf.SIDES
                       for r in record["sides"][side]["corps"])

    def test_nothing_is_invented_about_a_man(self):
        """Every gift named is one the game already wires, by its own name."""
        source = (REPO / "backend" / "commands" / "combat_executor.py").read_text(encoding="utf-8")
        body = source[source.index("def _field_gift("):source.index("def _field_split(")]
        named = set(re.findall(r'name == "([^"]+)"', body)) - {"None"}
        wired = ((REPO / "backend" / "game_logic" / "combat.py").read_text(encoding="utf-8")
                 + (REPO / "godot-client" / "project-sovereign" / "assets" / "maps"
                    / "europe_1805.json").read_text(encoding="utf-8"))
        assert len(named) >= 8 and all(name in wired for name in named), named
        assert "_WIRED_ABILITY_MARSHALS" in body and "pursuit_bonus(p)" in body


# ═══════════════════════════════════════════════════════════════════════
# 6. The seams, and what was touched
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeams:

    def test_every_rule_of_the_session_sits_behind_a_named_function(self):
        assert [row for row, _m, _n in FUNB3_SEAM_FUNCTIONS] == list(FUNB3_SEAMS_BY_ROW) == [
            "ROADS", "FLANK", "CUT", "FIGURE", "LOSTLINE", "GIFT", "HORSE"]
        for row, module, name in FUNB3_SEAM_FUNCTIONS:
            assert module == "backend.game_logic.battle_field"
            assert callable(getattr(bf, name)) and getattr(bf, name)() is True
            assert FUNB3_SEAMS_BY_ROW[row] == [f"{module}:{name}=False"]
        assert FUNB3_SHIPPED_UP == tuple(FUNB3_SEAMS_BY_ROW) and FUNB3_SHIPPED_DOWN == ()
        assert set(FUNB3_SEAMS_DOWN) <= set(OCT27_SEAMS_DOWN)

    def test_held_down_together_the_opening_is_fun_b2s(self, board, monkeypatch):
        hold_down(monkeypatch, FUNB3_SEAMS_DOWN)
        card = _order(board)["battle_hand"]
        assert {c["shown"]: c["seat"] for c in card["corps"]} == {
            "Ney": "centre", "Davout": "right", "Lannes": "left", "Murat": "reserve", "Napoleon": "reserve"}
        assert all(c["road"] == "" and c["hour"] == 0 and c["whole"] == 0 and c["closed"] == ""
                   for c in card["corps"])
        tableau = _answer(board, "leave")["battle_diorama"]
        record = tableau["battlefield"]
        assert all("rear" not in hour for hour in record["timeline"])
        assert tableau["attacker"]["committed_total"] == 100000
        assert not any(r.get("closes") or r.get("off") for side in bf.SIDES
                       for r in record["sides"][side]["corps"])

    def test_a_board_the_field_does_not_fight_on_is_untouched(self):
        """The suite's own boards: the field is down, and no road is read."""
        import os
        assert os.environ.get("INK_IRON_FIELD") == "0"
        with _quiet():
            world = WorldState()
        assert bf.fights(world) is False

    def test_the_fingerprinted_files_are_not_edited(self):
        """The table's own files keep their walk of record (`tools/ba1_acts_
        walk.py` SOURCES): none of them names a thing of this session."""
        for path in ("backend/game_logic/battle_day.py", "backend/game_logic/battle_script.py",
                     "backend/game_logic/battle_diorama.py", "backend/game_logic/battle_telling.py",
                     "godot-client/project-sovereign/scripts/battle_diorama.gd",
                     "godot-client/project-sovereign/scripts/battle_acts.gd",
                     "godot-client/project-sovereign/scripts/diorama_plinth.gd"):
            text = (REPO / path).read_text(encoding="utf-8")
            assert "FUN-B3" not in text and "marched_total" not in text, path
