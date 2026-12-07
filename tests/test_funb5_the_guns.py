"""Row FUN, Session FUN-B5 — "the guns" (December 5, 2026).

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §12 (the landing record); the rules
`docs/SYSTEMS_REFERENCE.md` §247; the field's law 14
(`backend/game_logic/battle_field.py`), the executor's half
(`combat_executor._field_guns`), the card's (`battle_hand._guns_on_card`), the
start (`world_state.stand_the_gun_corps`). The user's words (December 4, 2026):
"make cannons work better in big battles — remember they don't need to be in
the same space as what they hit", and his three answers in Plan Mode (December
5): "A gun corps per power", "Frighten, not kill", "I choose on the card".

The suite holds the field DOWN and begins every 1805 board WITHOUT the gun
corps (`tests/conftest.py`); the tests here raise both for themselves. FUN-B2's
and FUN-B3's own files hold THIS session's seams down and so keep proving that
with them down a battle with guns in it is the battle those sessions built.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands.combat_executor import CombatExecutor
from backend.commands.parser import CommandParser
from backend.game_logic import battle_field as bf
from backend.game_logic import battle_hand as bh
from backend.models import world_state as WS
from backend.models.world_state import WorldState
from tests._funb5_seams import (FUNB5_CORPS_GUNS_DOWN, FUNB5_FIELD_SEAMS_DOWN, FUNB5_SEAM_FUNCTIONS,
                                FUNB5_SEAMS_BY_ROW, FUNB5_SEAMS_DOWN, FUNB5_SHIPPED_DOWN, FUNB5_SHIPPED_UP)
from tests._oct27_seams import OCT27_SEAMS_DOWN, hold_down

REPO = Path(__file__).resolve().parents[1]
SCENARIO = REPO / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
SEEDS = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89)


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


AU = {"nation": "Austria", "morale": 70}
NEY = _row("Ney", 24000, lead=True, nature="aggressive")
DAVOUT = _row("Davout", 15600, nature="cautious")
LANNES = _row("Lannes", 10800, nature="aggressive")
MURAT = _row("Murat", 13200, arm="cavalry", nature="aggressive")
MARMONT = _row("Marmont", 3000, arm="artillery", nature="cautious")
MACK = _row("Mack", 40000, lead=True, nature="literal", **AU)
SMALL_MACK = _row("Mack", 30000, lead=True, nature="literal", **AU)
SMOLA = _row("Smola", 3000, arm="artillery", nature="cautious", **AU)
BOTH = {"attacker": {"points": 2}, "defender": {"points": 2}}


def _setup(attacker, defender, hand=None, edge=None, terrain="plains", region="Swabia", hours=8):
    setup = {"hours": hours, "block_men": 8000, "region": region, "terrain": terrain,
             "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
    if hand is not None:
        setup["hand"] = copy.deepcopy(hand)
    if edge is not None:
        setup["edge_guns"] = copy.deepcopy(edge)
    return setup


def _bodies(attacker, defender):
    return (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))


def _fight(attacker, defender, strength, price=(1.0, 1.0), seed=1, routs=(None, None), hand=None,
           edge=None, **kw):
    setup = _setup(attacker, defender, hand=hand, edge=edge, **kw)
    return bf.fight(setup, _bodies(attacker, defender), strength, price, rng=random.Random(seed), routs=routs)


def _field(attacker, defender, strength, price=(1.0, 1.0), seed=1, hand=None, edge=None, **kw):
    """The field itself, played — for what a record does not carry."""
    setup = _setup(attacker, defender, hand=hand, edge=edge, **kw)
    field = bf._Field(setup, _bodies(attacker, defender), strength, price, random.Random(seed), (None, None))
    field.play()
    return field


def _corps(rec, side, name):
    return next(c for c in rec["sides"][side]["corps"] if c["name"] == name)


def _events(rec, kind):
    return [(hour["hour"], e) for hour in rec["timeline"] for e in hour["events"] if e.get("t") == kind]


def _floats(obj, path="record"):
    if isinstance(obj, float):
        yield path
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield from _floats(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for i, value in enumerate(obj):
            yield from _floats(value, f"{path}[{i}]")


def _down(monkeypatch, *names):
    for name in names:
        assert callable(getattr(bf, name)), name
        monkeypatch.setattr(bf, name, lambda: False)


@pytest.fixture(autouse=True)
def _a_gun_corps_alone(request, monkeypatch):
    """The user's word of December 5 ("give all units some guns just make the
    main gun units do more") came after the gun corps' rules were built and
    read: the classes below read a GUN CORPS' rules by themselves, and their
    exact figures were taken with no other gun on the field. So every corps'
    own guns are held DOWN here — except in a class that asks for them
    (`CORPS_GUNS = True`), which reads the game as it ships."""
    if not getattr(request.node.cls, "CORPS_GUNS", False):
        hold_down(monkeypatch, FUNB5_CORPS_GUNS_DOWN)


@pytest.fixture(autouse=True)
def _fun_b5s_own_guns(monkeypatch):
    """Row FUN, FUN-B6 (December 6-7, 2026). This file pins the guns AS FUN-B5
    BUILT THEM.
    FUN-B6's seams (December 6-7, 2026 — of the decisive blow, the general
    and Ulm only the gun corps' share and the cover of a retreat stayed; the
    rest was measured, missed its marks and was taken out) are held down here
    too: their own promises are read in `tests/test_funb6_a_further_gun_corps.py`
    and `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    hold_down(monkeypatch, FUNB6_SEAMS_DOWN)


# ═══════════════════════════════════════════════════════════════════════
# 1. The seams, and the battle they leave alone
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeams:
    CORPS_GUNS = True                    # (the seams as they ship)

    def test_ten_rules_each_behind_its_own_function(self, monkeypatch):
        # (December 6: and the press's two fixes of FUN-B1's and FUN-B3's words
        # and record, each behind its own — SHAKEN, LATE)
        assert [row for row, _m, _n in FUNB5_SEAM_FUNCTIONS] == list(FUNB5_SEAMS_BY_ROW) == [
            "GUNS", "EDGE", "PLACE", "MASS", "DUEL", "OVERRUN", "SQUARE", "NATURE", "CORPS", "START",
            "SHAKEN", "LATE"]
        for row, module, name in FUNB5_SEAM_FUNCTIONS:
            assert FUNB5_SEAMS_BY_ROW[row] == [f"{module}:{name}=False"]
            owner = __import__(module, fromlist=[name])
            assert callable(getattr(owner, name))
        assert FUNB5_SHIPPED_UP == tuple(FUNB5_SEAMS_BY_ROW) and FUNB5_SHIPPED_DOWN == ()
        # the nine battlefield seams ship up; the start's ships up and is read
        # off the environment, where the suite holds it down (conftest)
        for _row_id, module, name in FUNB5_SEAM_FUNCTIONS:
            if module == bf.__name__:
                assert getattr(bf, name)() is True
        assert os.environ.get("INK_IRON_GUN_CORPS") == "0" and WS.the_gun_corps_stand() is False
        monkeypatch.delenv("INK_IRON_GUN_CORPS")
        assert WS.the_gun_corps_stand() is True
        assert len(FUNB5_FIELD_SEAMS_DOWN) == 11 and len(FUNB5_SEAMS_DOWN) == 12
        assert FUNB5_CORPS_GUNS_DOWN == ["backend.game_logic.battle_field:every_corps_brings_guns=False"]

    def test_every_recorded_board_replays_with_them_down(self):
        assert set(FUNB5_SEAMS_DOWN) <= set(OCT27_SEAMS_DOWN)
        # the files that pin a battle with guns in it AS THEIR SESSION BUILT IT hold
        # the seams down; FUN-B1's and FUN-B4's pin none and run with them up
        for name in ("test_funb2_the_hand_on_the_field.py", "test_funb3_the_roads_to_the_field.py"):
            assert "FUNB5_SEAMS_DOWN" in (REPO / "tests" / name).read_text(encoding="utf-8"), name
        conftest = (REPO / "tests" / "conftest.py").read_text(encoding="utf-8")
        assert 'os.environ["INK_IRON_GUN_CORPS"] = "0"' in conftest
        assert 'monkeypatch.setenv("INK_IRON_GUN_CORPS", "0")' in conftest

    def test_the_driver_records_the_start_a_run_was_made_on(self):
        sys.path.insert(0, str(REPO / "tools"))
        import playtest_driver as DRIVER
        assert "INK_IRON_GUN_CORPS" in DRIVER.BOARD_ENV_KEYS
        assert DRIVER.board_env_snapshot()["INK_IRON_GUN_CORPS"] == "0"      # the suite's pin, as recorded

    def test_with_the_seams_down_every_recorded_fight_is_fun_b4s(self, monkeypatch):
        """The plan's first step, kept: FUN-B4's battlefield AS COMMITTED
        (168b8278) fought 114 crafted battles with a gun corps in every place
        the old field knew (`tools/_funb5_fingerprint.py`); today's module with
        the nine battlefield seams down fights every one of them the same —
        the losses, the hours, the lines, the offers, to the last key."""
        sys.path.insert(0, str(REPO / "tools"))
        import _funb5_fingerprint as FP
        record = json.loads(FP.RECORD.read_text(encoding="utf-8"))
        assert record["commit"] == "168b8278" and len(record["fights"]) == 114
        hold_down(monkeypatch, FUNB5_FIELD_SEAMS_DOWN)
        now = FP.fight_all(bf)
        assert [name for name in record["fights"] if record["fights"][name] != now.get(name)] == []
        kept = record["kept"]
        assert {name: row["battles"] for name, row in kept.items()} == {
            "funb1_measure": 499, "funb2_measure": 397, "funb3_measure": 412}

    def test_the_campaign_road_was_proved_before_any_gun_rule_was_played(self):
        """... and the campaign's half (`tools/_funb5_road.py`): the three kept
        commanded campaigns, all the seams down, are FUN-B4's board for board
        through forty turns (played again on December 5 with the tenth, every
        corps' own guns, held down beside the nine; and on December 6 with all
        twelve, after the final measure found two of the three campaigns part
        from FUN-B4's at turn 2 with only ten down — the press's fix LATE wrote
        no rescue for a corps the day ended before. That first reading is kept
        in the record, missed)."""
        road = json.loads((REPO / "tools" / "_funb5_road_2026_12_05.json").read_text(encoding="utf-8"))
        assert road["commit"] == "168b8278"
        first = road["check_dec6_first"]
        assert first["met"] is False and first["differ_from_turn"] == {"CMD-A": 2, "CMD-M": 2}
        check = road["check"]
        assert check["met"] is True and sorted(check["seams_down"]) == sorted(FUNB5_SEAMS_DOWN)
        assert sorted(check["runs"]) == ["CMD-A", "CMD-H", "CMD-M"]
        for name, row in check["runs"].items():
            assert row["same"] == row["of"] == 40 and row["differ"] == [] and row["absent"] == [], name
            assert row["provinces_at_40"] == road["head"][name]["provinces_at_40"] == 28, name

    def test_a_battle_with_no_gun_in_it_is_the_same_battle_but_for_one_quiet_line(self, monkeypatch):
        """With every corps' own guns held down, the other seams up, and no gun
        corps on either side — on the field or next door — nothing of law 14
        runs. One line alone differs: a quiet hour no longer says "The guns
        answer one another." of a field with no gun on it."""
        hold_down(monkeypatch, FUNB5_CORPS_GUNS_DOWN)
        cases = [([NEY, DAVOUT, LANNES], [MACK], (55000.0, 52000.0), None),
                 ([NEY, DAVOUT, LANNES, MURAT], [SMALL_MACK], (70000.0, 40000.0), BOTH),
                 ([NEY, DAVOUT], [MACK, _row("Hohenlohe", 16000, nature="cautious", **AU)],
                  (40000.0, 60000.0), BOTH)]
        up = [_fight(a, d, s, hand=h, seed=seed) for a, d, s, h in cases for seed in SEEDS[:4]]
        assert all("guns" not in fought["record"] for fought in up)
        assert all("guns" not in hour for fought in up for hour in fought["record"]["timeline"])
        hold_down(monkeypatch, FUNB5_FIELD_SEAMS_DOWN)
        down = [_fight(a, d, s, hand=h, seed=seed) for a, d, s, h in cases for seed in SEEDS[:4]]
        said = 0
        for was, now in zip(down, up):
            text = json.dumps(now, sort_keys=True)
            said += text.count("The musketry rolls along the line.")
            assert "The guns answer one another." not in text
            assert text.replace("The musketry rolls along the line.",
                                "The guns answer one another.") == json.dumps(was, sort_keys=True)
        assert said > 0


# ═══════════════════════════════════════════════════════════════════════
# 2. A battery stands behind its line and fires at range
# ═══════════════════════════════════════════════════════════════════════

class TestABatteryStandsBehindItsLine:

    def test_a_gun_corps_with_a_line_is_a_battery_in_no_part_of_it(self):
        fought = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0))
        rec = fought["record"]
        assert rec["ended"] == 8 and rec["gave_way"] == ""
        for side, name, post in (("attacker", "Marmont", "right"), ("defender", "Smola", "centre")):
            corps = _corps(rec, side, name)
            assert corps["battery"] == 1 and corps["guns"] == 30 and corps["post"] == post
            assert corps["seat"] == bf.GUNS == "guns"
            (block,) = corps["blocks"]
            assert rec["blocks"][block]["at"] == bf.GUNS
            assert rec["blocks"][block]["guns"] == 30 and rec["blocks"][block]["post"] == post
            for hour in rec["timeline"]:
                assert hour["blocks"][block][2] == bf.GUNS          # never in a part of the line
                where, state, hurt = hour["guns"]["at"][block]
                assert where in bf.PARTS and state in (0, 1, 2, 3, 4) and 0 <= hurt <= 100
        # the line is laid without them: no part of either line is a gun's
        for block, row in rec["blocks"].items():
            if row["arm"] == "artillery":
                continue
            assert "guns" not in row and "post" not in row
        assert list(_floats(fought)) == []                          # golden rule 2

    def test_its_fire_lands_in_front_and_beside_and_never_on_the_far_wing(self):
        """The user's word: "they don't need to be in the same space as what
        they hit". Every shot of a battery lands in the part it stands behind
        or the part beside it; in every battle some of it lands beside (the
        plan's rule 2); a wing's battery never reaches the far wing."""
        for seed in SEEDS:
            rec = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0), seed=seed)["record"]
            posts = {b: row["post"] for b, row in rec["blocks"].items() if row.get("guns")}
            assert posts == {"a5": "right", "d4": "centre"}
            beside = {b: False for b in posts}
            for hour in rec["timeline"]:
                for shooter, part, kind, guns in hour["guns"]["shots"]:
                    assert part in bf._reach(posts[shooter]), (seed, hour["hour"], shooter, part)
                    assert kind in (0, 1) and isinstance(guns, int) and guns >= 1
                    beside[shooter] = beside[shooter] or part != posts[shooter]
                posts = {b: hour["guns"]["at"][b][0] for b in posts}    # where it ends the hour
            assert all(beside.values()), seed
        assert bf._reach("centre") == ("centre", "left", "right")
        assert bf._reach("left") == ("left", "centre") and bf._reach("right") == ("right", "centre")

    def test_a_battery_fires_seven_parts_in_ten_ahead_and_the_rest_beside(self):
        field = _field([_row("Ney", 30000, lead=True, nature="aggressive", morale=100),
                        dict(MARMONT, post="right")],
                       [_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100)],
                       (44000.0, 40000.0), hours=4)
        rec = field.record()
        for hour in rec["timeline"]:
            # 30 guns behind the right: 21 on the part in front, 9 on the centre, none on the far wing
            assert hour["guns"]["shots"] == [["a4", "centre", 0, 9], ["a4", "right", 0, 21]]
            assert hour["guns"]["under"] == {"centre": [0, 9], "right": [0, 21]}
        assert bf.BESIDE == 0.3
        # ... and a centre battery splits the rest between the two wings
        field = _field([_row("Ney", 30000, lead=True, nature="aggressive", morale=100),
                        dict(MARMONT, post="centre")],
                       [_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100)],
                       (44000.0, 40000.0), hours=4)
        shots = field.record()["timeline"][0]["guns"]["shots"]
        assert sorted(shots) == [["a4", "centre", 0, 21], ["a4", "left", 0, 4], ["a4", "right", 0, 4]]

    def test_with_no_enemy_in_front_it_turns_all_its_fire_beside(self):
        """Guns are never idle while an enemy stands in reach."""
        field = _field([NEY, DAVOUT, MURAT, MARMONT], [SMALL_MACK, dict(SMOLA, post="left")],
                       (80000.0, 40000.0), price=(0.8, 1.2), hand=BOTH)
        rec = field.record()
        carried = [(hour, e) for hour, e in _events(rec, "carry") if e["side"] == "attacker" and e["part"] == "right"]
        assert carried, "the attacker never took the part his battery stood behind"
        after = [h for h in rec["timeline"] if h["hour"] > carried[0][0] and h["guns"]["at"]["a7"][1] == 0]
        ours = [shot for h in after for shot in h["guns"]["shots"] if shot[0] == "a7"]
        assert ours and all(shot[1] != "right" for shot in ours)

    def test_muskets_do_not_reach_it(self, monkeypatch):
        """No enemy gun fires on it: the battery ends the day with every man."""
        for seed in SEEDS:
            fought = _fight([NEY, DAVOUT, LANNES, MARMONT], [MACK], (62000.0, 52000.0), seed=seed)
            rec = fought["record"]
            (block,) = _corps(rec, "attacker", "Marmont")["blocks"]
            assert rec["timeline"][-1]["blocks"][block][0] == rec["blocks"][block]["men"] == 3000
            assert fought["split"]["attacker"]["Marmont"] == 0
            assert fought["attacker"] > 0 and fought["defender"] > 0
        # ... and where the enemy has guns that never fire at guns (the duel's seam down)
        _down(monkeypatch, "the_guns_duel")
        for seed in SEEDS:
            fought = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0), seed=seed)
            assert fought["split"]["attacker"]["Marmont"] == 0 == fought["split"]["defender"]["Smola"]

    def test_it_kills_a_little(self):
        """The battery's weight is in the fight: with it, the enemy before it
        loses more men than the same line loses without it — and not many more
        (thirty guns among forty thousand men)."""
        for seed in SEEDS[:5]:
            with_guns = _fight([NEY, DAVOUT, LANNES, MARMONT], [MACK], (62000.0, 52000.0), seed=seed)
            without = _fight([NEY, DAVOUT, LANNES], [MACK], (62000.0 * 50400 / 53400, 52000.0), seed=seed)
            assert with_guns["defender"] > without["defender"], seed
            assert with_guns["defender"] < without["defender"] * 1.25, seed

    def test_the_men_under_the_guns_lose_heart_and_the_far_wing_does_not(self):
        """"Kills a little and frightens a lot": every block of the line under
        a battery's fire loses heart each hour — `GUN_FEAR` for each ten guns
        that bear on it — and a part the guns cannot reach loses none."""
        field = _field([_row("Ney", 30000, lead=True, nature="aggressive", morale=100),
                        dict(MARMONT, post="right")],
                       [_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100)],
                       (44000.0, 40000.0), hours=4)
        # the part in front (21 guns), the centre (9 guns), the far wing (none), four hours,
        # `GUN_FEAR` for each ten guns (neither part is near the cap: 6.3 an hour of 12)
        front_rate, centre_rate = bf.GUN_FEAR * 21 / 10, bf.GUN_FEAR * 9 / 10
        assert front_rate < bf.GUN_FEAR_CAP
        shelled = {b.at: round(b.shelled, 4) for b in field.blocks if b.side == 1}
        assert shelled == {"centre": round(4 * centre_rate, 4), "right": round(4 * front_rate, 4), "left": 0.0} or (
            shelled == {"centre": round(4 * centre_rate, 4), "left": round(4 * front_rate, 4), "right": 0.0})
        far = next(b for b in field.blocks if b.side == 1 and b.at == "left")
        front = next(b for b in field.blocks if b.side == 1 and b.at == "right")
        assert (round(front.shelled, 4), round(far.shelled, 4)) == (round(4 * front_rate, 4), 0.0)
        assert all(b.shelled == 0.0 for b in field.blocks if b.side == 0)

    def test_a_line_that_wavers_or_breaks_for_the_guns_is_said_to(self, monkeypatch):
        rec = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0))["record"]
        flagged = [e for kind in ("waver", "break") for _h, e in _events(rec, kind) if e.get("guns")]
        assert flagged
        assert "Mack's left wavers under the guns." in [hour["said"] for hour in rec["timeline"]]
        _down(monkeypatch, "the_guns_stand_back")
        rec = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0))["record"]
        assert not [e for kind in ("waver", "break") for _h, e in _events(rec, kind) if "guns" in e]
        assert not any("under the guns" in hour["said"] for hour in rec["timeline"])

    def test_a_gun_corps_with_no_line_to_stand_behind_fights_in_the_line(self):
        """A gun corps alone — or with only the horse and the Guard a commander
        holds back beside it — has no line to stand behind: it fights in the
        line as it always did."""
        alone = _fight([_row("Massena", 36000, lead=True, nature="cautious"),
                        _row("Molitor", 12000, nature="literal")],
                       [_row("Smola", 6000, lead=True, arm="artillery", nature="cautious", **AU)],
                       (48000.0, 9000.0), price=(0.8, 1.2))["record"]
        assert "guns" not in alone and "battery" not in _corps(alone, "defender", "Smola")
        assert _corps(alone, "defender", "Smola")["seat"] in bf.PARTS
        held_back = _fight([_row("Marmont", 6000, lead=True, arm="artillery", nature="cautious"),
                            MURAT, _row("Napoleon", 6000, sovereign=True, nature="aggressive")],
                           [MACK], (30000.0, 52000.0))["record"]
        assert "guns" not in held_back and "battery" not in _corps(held_back, "attacker", "Marmont")

    def test_with_the_seam_down_a_gun_corps_is_a_block_of_the_line(self, monkeypatch):
        _down(monkeypatch, "the_guns_stand_back")
        fought = _fight([NEY, DAVOUT, MARMONT], [MACK, SMOLA], (62000.0, 58000.0),
                        edge={"attacker": [bf.gun_row("Senarmont", "France", 3000, "left")]})
        rec = fought["record"]
        assert "guns" not in rec and all("guns" not in hour for hour in rec["timeline"])
        for side, name in (("attacker", "Marmont"), ("defender", "Smola")):
            corps = _corps(rec, side, name)
            assert "battery" not in corps and corps["seat"] != bf.GUNS
            assert all(rec["blocks"][b]["at"] != bf.GUNS for b in corps["blocks"])


# ═══════════════════════════════════════════════════════════════════════
# 3. Guns next door fire in from their side's edge
# ═══════════════════════════════════════════════════════════════════════

def _next_door():
    return {"attacker": [bf.gun_row("Marmont", "France", 3000, "left", True, {"from": "Lorraine"})],
            "defender": [bf.gun_row("Smola", "Austria", 3000, "own", False)]}


class TestGunsNextDoor:

    def test_a_gun_row_is_plain_reads(self):
        row = bf.gun_row("Marmont", "France", 3000, "left", True,
                         {"from": "Lorraine", "answered": 1, "hour": 2, "road": "right", "nature_shown": "Careful",
                          "anything": "else"})
        assert row == {"name": "Marmont", "nation": "France", "men": 3000, "guns": 30, "edge": "left",
                       "seen": 1, "from": "Lorraine", "answered": 1, "hour": 2, "road": "right",
                       "nature_shown": "Careful"}
        assert bf.MEN_A_GUN == 100
        assert bf.gun_row("X", "France", 40, "nowhere", False) == {
            "name": "X", "nation": "France", "men": 40, "guns": 1, "edge": "own", "seen": 0}

    def test_they_fire_in_from_their_edge_in_every_hour_from_the_first(self):
        fought = _fight([NEY, DAVOUT], [MACK], (55000.0, 52000.0), edge=_next_door())
        rec = fought["record"]
        assert rec["guns"]["edge"] == [
            {"id": "ae0", "side": "attacker", "edge": "left", "corps": "Marmont", "guns": 30, "from": "Lorraine"},
            {"id": "de0", "side": "defender", "edge": "own", "corps": "", "guns": 0}]
        assert [hour["hour"] for hour in rec["timeline"]] == list(range(1, 9))
        # (Dec 6, the guns' fear raised: Mack's right gives way under them and Ney takes it at
        # the seventh hour — `said` says so — so in the eighth the left edge looks to the
        # nearest part that still has an enemy line, the centre: `_edge_aim`'s own fallback)
        assert rec["timeline"][6]["said"] == "Ney takes Mack's right."
        for hour in rec["timeline"]:
            guns = hour["guns"]
            # a flank's edge looks along that wing; guns behind their own line, at the centre
            looks = "left" if hour["hour"] <= 7 else "centre"
            assert guns["edge"] == {"ae0": looks, "de0": "centre"}
            assert guns["shots"] == [["ae0", looks, 0, 30], ["de0", "centre", 0, 0]]
            assert guns["at"] == {}                                 # no battery: they stand in no part
        # no corps and no block of this battle is theirs: they lose no man
        names = {c["name"] for side in bf.SIDES for c in rec["sides"][side]["corps"]}
        assert names == {"Ney", "Davout", "Mack"}
        assert {row["corps"] for row in rec["blocks"].values()} == names
        assert set(fought["split"]["attacker"]) == {"Ney", "Davout"} and set(fought["split"]["defender"]) == {"Mack"}
        assert list(_floats(fought)) == []
        assert rec["timeline"][0]["said"] == "Marmont's guns open on Mack's right from the next province."

    def test_they_only_frighten_and_at_half_a_guns_worth(self):
        """The user's answer: "Frighten, not kill". Guns next door add no
        weight to the fight — the first hour's losses are the same with them
        and without — and take heart at `EDGE_SHARE` of a gun on the field."""
        assert bf.EDGE_SHARE == 0.5
        with_guns = _field([NEY, DAVOUT], [MACK], (55000.0, 52000.0), edge=_next_door())
        without = _field([NEY, DAVOUT], [MACK], (55000.0, 52000.0))
        assert with_guns.timeline[0]["blocks"] == without.timeline[0]["blocks"]
        assert [round(x, 6) for x in with_guns.strength] == [round(x, 6) for x in without.strength]
        assert with_guns.pool == without.pool
        shelled = {b.id: round(b.shelled, 4) for b in with_guns.blocks if b.shelled}
        # thirty guns at half, `GUN_FEAR` for each ten: an hour's heart is the same for each edge
        rate = bf.GUN_FEAR * (30 * bf.EDGE_SHARE) / 10
        assert rate == 4.5 and rate < bf.GUN_FEAR_CAP
        # the defender's guns look along his own centre all eight hours (the attacker's two
        # blocks that stood there; a third stood there one hour only); the attacker's look along
        # his left for seven — Mack's right is Ney's till the seventh hour is out — and in
        # the eighth along the centre, where Mack's other two blocks stand
        assert shelled == {"a0": 8 * rate, "a1": 8 * rate, "a2": rate,
                           "d3": 7 * rate, "d0": rate, "d1": rate}
        assert {b.id: b.at for b in with_guns.blocks if b.id in shelled} == {
            "a0": "centre", "a1": "centre", "a2": "centre", "d3": "rear", "d0": "centre", "d1": "centre"}

    def test_an_enemy_gun_corps_the_player_cannot_see_is_not_named(self):
        """The fog law: whose guns they are, how many, and where from — only
        of the player's own, and of an enemy corps he sees on the map."""
        rec = _fight([NEY, DAVOUT], [MACK], (55000.0, 52000.0), edge=_next_door())["record"]
        text = json.dumps(rec)
        assert "Smola" not in text and "Austria" not in json.dumps(rec["guns"])
        for hour in rec["timeline"]:
            # our centre is under guns, and none of them a corps the player sees: -1
            # (the eighth hour, Mack's right being gone, the left edge's thirty fall on his centre)
            assert hour["guns"]["under"] == ({"left": [0, 30], "centre": [-1, 0]} if hour["hour"] <= 7
                                             else {"centre": [-1, 30]})
        field = _field([NEY, DAVOUT], [MACK], (55000.0, 52000.0),
                       edge={"defender": [bf.gun_row("Smola", "Austria", 3000, "left", False)]})
        said = [hour["said"] for hour in field.record()["timeline"]]
        assert said[0] == "Guns open on Ney's right from the next province."
        seen = _fight([NEY, DAVOUT], [MACK], (55000.0, 52000.0),
                      edge={"defender": [bf.gun_row("Smola", "Austria", 3000, "left", True)]})["record"]
        assert seen["guns"]["edge"] == [{"id": "de0", "side": "defender", "edge": "left", "corps": "Smola",
                                         "guns": 30}]
        assert seen["timeline"][0]["said"] == "Smola's guns open on Ney's right from the next province."

    def test_nothing_reaches_them(self):
        """They cannot be silenced, ridden down or driven off: an army beaten
        off the field leaves its guns next door firing to the last hour."""
        def law(own, his, lift=0):
            return own > 6000
        fought = _fight([NEY, DAVOUT, MURAT], [SMALL_MACK], (90000.0, 30000.0), price=(0.7, 1.4),
                        routs=(None, law),
                        edge={"defender": [bf.gun_row("Smola", "Austria", 3000, "own", True)]})
        rec = fought["record"]
        assert rec["gave_way"] == "defender"
        assert rec["guns"]["told"] == []
        gave_way = next(hour for hour, _e in _events(rec, "give_way"))
        assert gave_way >= 2 and rec["ended"] > gave_way
        for hour in rec["timeline"]:
            guns = hour["guns"]
            assert guns["at"] == {}
            if hour["hour"] <= gave_way:
                assert guns["edge"]["de0"] in bf.PARTS
                assert guns["shots"] == [["de0", guns["edge"]["de0"], 0, 30]]
            else:
                # the army has left the field: its guns next door fire into no pursuit
                assert guns["edge"] == {"de0": ""} and guns["shots"] == []

    def test_with_the_seam_down_no_gun_fires_from_next_door(self, monkeypatch):
        plain = _fight([NEY, DAVOUT], [MACK], (55000.0, 52000.0))
        _down(monkeypatch, "the_guns_fire_from_next_door")
        fought = _fight([NEY, DAVOUT], [MACK], (55000.0, 52000.0), edge=_next_door())
        assert "guns" not in fought["record"]
        assert json.dumps(fought, sort_keys=True) == json.dumps(plain, sort_keys=True)


# ═══════════════════════════════════════════════════════════════════════
# 4. The guns' place: the card's, else the commander's as the man he is
# ═══════════════════════════════════════════════════════════════════════

def _posts(attacker, defender, strength=(62000.0, 58000.0), hand=None):
    rec = _fight(attacker, defender, strength, hand=hand)["record"]
    return {c["name"]: c["post"] for side in bf.SIDES for c in rec["sides"][side]["corps"] if c.get("battery")}


class TestTheGunsPlace:

    def test_the_card_puts_a_battery_behind_the_part_it_names(self):
        """The user's answer: "I choose on the card" — the row's `post`."""
        for mine, his in (("left", "right"), ("centre", "left"), ("right", "centre")):
            posts = _posts([NEY, DAVOUT, dict(MARMONT, post=mine)], [MACK, dict(SMOLA, post=his)])
            assert posts == {"Marmont": mine, "Smola": his}

    def test_left_to_him_a_commander_posts_his_guns_as_the_man_he_is(self):
        """Bold: behind the part he means to strike — the plan's weight, else
        where his own odds are best. Careful: where he is hardest pressed. To
        the letter (and a man of no marked nature): the centre. The enemy's
        commander is read by the same rule (golden rule 5)."""
        def lead(nature):
            return dict(NEY, nature=nature)

        def plan(weight):
            return {"attacker": {"points": 2, "weight": weight, "mode": "attack"}, "defender": {"points": 2}}

        # Ney's line: Davout's two blocks on the right against one of Mack's — his best odds;
        # one block on the left against one of Mack's larger ones — where he is hardest pressed
        assert _posts([lead("aggressive"), DAVOUT, MARMONT], [MACK, SMOLA]) == {"Marmont": "right", "Smola": "centre"}
        assert _posts([lead("aggressive"), DAVOUT, MARMONT], [MACK, SMOLA], hand=plan("left"))["Marmont"] == "left"
        assert _posts([lead("cautious"), DAVOUT, MARMONT], [MACK, SMOLA])["Marmont"] == "left"
        assert _posts([lead("cautious"), DAVOUT, MARMONT], [MACK, SMOLA], hand=plan("right"))["Marmont"] == "left"
        assert _posts([lead("literal"), DAVOUT, MARMONT], [MACK, SMOLA])["Marmont"] == "centre"
        assert _posts([lead("literal"), DAVOUT, MARMONT], [MACK, SMOLA], hand=plan("left"))["Marmont"] == "centre"
        assert _posts([lead(""), DAVOUT, MARMONT], [MACK, SMOLA])["Marmont"] == "centre"
        # the defender's own lead, the same: a bold Mack posts his guns where HIS odds are best
        bold_mack = dict(MACK, nature="aggressive")
        field = _field([NEY, DAVOUT, MARMONT], [bold_mack, SMOLA], (62000.0, 58000.0))
        post = next(row["post"] for row in field.rows[1] if row.get("battery"))
        assert post == max(bf.PARTS, key=lambda p: (field_balance_at_dawn(bold_mack, p), p == "centre"))

    def test_a_post_the_line_does_not_hold_is_the_nearest_part_it_does(self):
        """A line too short to hold a wing: guns sent behind it stand behind
        the centre."""
        short = [_row("Ney", 8000, lead=True, nature="aggressive"), dict(MARMONT, post="left")]
        field = _field(short, [MACK], (12000.0, 52000.0))
        assert {b.at for b in field.blocks if b.side == 0 and b.arm != "artillery"} <= {"centre", "rear"}
        assert next(row["post"] for row in field.rows[0] if row.get("battery")) == "centre"

    def test_with_the_seam_down_every_battery_stands_behind_the_centre(self, monkeypatch):
        _down(monkeypatch, "the_guns_place_is_chosen")
        assert _posts([NEY, DAVOUT, dict(MARMONT, post="left")], [MACK, dict(SMOLA, post="right")]) == {
            "Marmont": "centre", "Smola": "centre"}
        assert _posts([dict(NEY, nature="cautious"), DAVOUT, MARMONT], [MACK, SMOLA])["Marmont"] == "centre"

    def test_guns_brought_up_come_onto_the_field_at_their_hour(self):
        """A gun corps brought up from next door comes by its road, as marching
        corps do (FUN-B3's law): off the field until its hour, then it
        unlimbers behind its line and fires."""
        attacker = [NEY, dict(DAVOUT, road="right", hour=3, whole=26000),
                    dict(MARMONT, road="right", hour=3, next_door=1, edge="right", **{"from": "Lorraine"})]
        rec = _fight(attacker, [MACK, dict(SMOLA, road="own", hour=4)], (60000.0, 50000.0), hand=BOTH)["record"]
        ours = _corps(rec, "attacker", "Marmont")
        assert ours["battery"] == 1 and ours["guns"] == 30 and ours["seat"] == "guns"
        # (the guns come up behind their OWN line whatever province they fire from)
        assert (ours["road"], ours["hour"], ours["late"], ours["from"]) == ("own", 3, 3, "Lorraine")
        assert ours["next_door"] == 1 and ours["edge"] == "right"       # the card could have kept it there
        theirs = _corps(rec, "defender", "Smola")
        assert (theirs["road"], theirs["hour"]) == ("own", 4) and "next_door" not in theirs
        (mine,), (his,) = ours["blocks"], theirs["blocks"]
        assert rec["blocks"][mine]["at"] == bf.OFF == rec["blocks"][his]["at"]
        for hour in rec["timeline"]:
            shooters = {shot[0] for shot in hour["guns"]["shots"]}
            assert (mine in hour["guns"]["at"]) == (hour["hour"] >= 3)
            assert (his in hour["guns"]["at"]) == (hour["hour"] >= 4)
            if hour["hour"] < 3:
                assert shooters == set() and hour["blocks"][mine][2] == bf.OFF
            if hour["hour"] == 3:
                assert shooters == {mine}
        came = [e for _h, e in _events(rec, "arrive") if e.get("guns")]
        assert [(e["side"], e["corps"], e["road"]) for e in came] == [
            ("attacker", "Marmont", "own"), ("defender", "Smola", "own")]
        field = _field(attacker, [MACK, dict(SMOLA, road="own", hour=4)], (60000.0, 50000.0), hand=BOTH)
        assert bf._line_for(field, came[0]) == f"Marmont's guns come up and unlimber behind Ney's {came[0]['part']}."


def field_balance_at_dawn(lead, part):
    """Mack's own odds in a part before the first hour (`_balance`, his side)."""
    field = bf._Field(_setup([NEY, DAVOUT, MARMONT], [lead, SMOLA]),
                      _bodies([NEY, DAVOUT, MARMONT], [lead, SMOLA]), (62000.0, 58000.0), (1.0, 1.0),
                      random.Random(1), (None, None))
    return field._balance(1, part) if field._engaged(0, part) and field._engaged(1, part) else -1.0


# ═══════════════════════════════════════════════════════════════════════
# 5. "Mass the guns" turns every gun on one part
# ═══════════════════════════════════════════════════════════════════════

def _senarmont_next_door():
    return {"attacker": [bf.gun_row("Senarmont", "France", 3000, "right", True, {"from": "Alsace"})]}


def _massing_hand(*words):
    # (Dec 6: the enemy's commander gets NO points for words — a literal man with no plan now
    # masses his guns by the book, and these tests read the ATTACKER's massing alone)
    return {"attacker": {"points": 3, "final": True, "ask": True, "words": [list(w) for w in words]},
            "defender": {"points": 0}}


MASS_A = [NEY, DAVOUT, LANNES, dict(MARMONT, post="centre")]
# (Dec 6: sixty massed guns now break a line of Austrian morale 70 inside the three hours
# and the part is carried at the fifth hour — and a part with no enemy left is no mass. The
# tests that read the massing across the whole of its three hours stand against a defender of
# morale 100, whose line is shaken in the sixth and stands until then)
STOUT_MACK = dict(MACK, morale=100)


class TestMassTheGuns:

    def test_every_gun_turns_on_the_part_named_until_the_next_stop_and_none_moves(self):
        """The plan: "Mass the guns" no longer moves anything. Every gun the
        side has — on the field and next door — turns its fire on the one part
        named, until the next stop."""
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "stand", ""))
        field = _field(MASS_A, [STOUT_MACK, SMOLA], (66000.0, 58000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        by_hour = {hour["hour"]: hour["guns"] for hour in rec["timeline"]}
        for hour in (1, 2, 3):
            assert by_hour[hour]["massed"] == {}
            ours = [shot for shot in by_hour[hour]["shots"] if shot[0].startswith("a")]
            assert {shot[1] for shot in ours if shot[0] == "a6"} == {"left", "centre", "right"}
            assert ["ae0", "right", 0, 30] in ours                  # its own edge's wing
        for hour in (4, 5, 6):
            assert by_hour[hour]["massed"] == {"attacker": "left"}
            ours = [shot for shot in by_hour[hour]["shots"] if shot[0].startswith("a")]
            assert ours == [["a6", "left", 0, 30], ["ae0", "left", 0, 30]]
        for hour in (7, 8):                                          # the next stop: massed no longer
            assert by_hour[hour]["massed"] == {}
        # nothing moved: the battery stands where the card put it, all day
        assert all(by_hour[hour]["at"]["a6"][0] == "centre" for hour in by_hour)
        assert all(rec["timeline"][i]["blocks"]["a6"][2] == bf.GUNS for i in range(8))
        said = [w for w in field.words_said if w["word"] == "guns"]
        assert said == [{"hour": 3, "side": "attacker", "word": "guns", "part": "left", "corps": "Senarmont",
                         "yours": 1, "mass": 1}]
        # the attacker's left faces the defender's right
        assert rec["timeline"][3]["said"] == "You mass every gun on Mack's right."

    def test_the_word_costs_the_massing_price_and_no_more(self):
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "guns", "right"), (2, "stand", ""))
        field = _field(MASS_A, [MACK, SMOLA], (66000.0, 58000.0), hand=hand, edge=_senarmont_next_door())
        assert bf.MASS_PRICE in (1, 2)
        assert field.purse_of[0] == 3 and field.purse[0] == 3 - 2 * bf.MASS_PRICE
        assert field._price(0, "guns") == bf.MASS_PRICE
        assert [w["part"] for w in field.words_said if w["word"] == "guns" and w["side"] == "attacker"] == [
            "left", "right"]

    def test_the_rest_of_his_line_goes_without_the_guns_fire_meanwhile(self):
        """What massing costs: the parts the guns turn away from are under no
        gun — and a battery that turns away from guns firing on it does not
        answer them (the offer says so before the press)."""
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "stand", ""))
        field = _field(MASS_A, [STOUT_MACK, SMOLA], (66000.0, 58000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        for hour in rec["timeline"][3:6]:
            under = hour["guns"]["under"]
            # (the second figure of each pair: our guns on HIS line there)
            assert under["left"][1] == 60 and under.get("right", [0, 0])[1] == 0
            assert under.get("centre", [0, 0])[1] == 0
            assert not [shot for shot in hour["guns"]["shots"] if shot[0] == "a6" and shot[2] == 1]
        # Marmont's guns did not answer Smola's for three hours: Smola's fire told
        hurt = [hour["guns"]["at"]["a6"][2] for hour in rec["timeline"]]
        assert hurt[5] > hurt[2] + 50

    def test_a_battery_that_cannot_reach_the_part_fires_on_as_before(self):
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "stand", ""))
        attacker = [NEY, DAVOUT, LANNES, dict(MARMONT, post="right")]
        field = _field(attacker, [MACK], (66000.0, 52000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        for hour in rec["timeline"][3:6]:
            assert hour["guns"]["massed"] == {"attacker": "left"}
            ours = [shot for shot in hour["guns"]["shots"] if shot[0].startswith("a")]
            assert ["ae0", "left", 0, 30] in ours
            battery = [shot for shot in ours if shot[0] != "ae0"]
            assert battery and all(shot[1] in ("right", "centre") for shot in battery)

    def test_the_stop_says_what_massing_will_do_before_the_press(self):
        """Golden rule 11: whose guns turn, on whom, for how long — and what
        it leaves unanswered — said on the button, before it is pressed."""
        hand = {"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}}
        field = _field(MASS_A, [MACK, SMOLA], (66000.0, 58000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        assert field.halted == 3 and rec["ended"] == 3
        offers = {o["part"]: o for o in rec["hand"]["offer"] if o["word"] == "guns"}
        assert list(offers) == ["left", "centre", "right"]
        # (Dec 6: the button no longer promises "lose heart faster" — it forecasts, from the
        # heart the line has left AS THE PLAYER CAN SEE IT (the review, R1-2: Mack's line
        # stood at morale 70, which nobody across the field can see — read as an ordinary
        # corps', his right looks fresh though his own reading has it worn): worn, so the
        # guns should break it; fresh, so they will wear it; shaken already, so the horse
        # and foot can, and the guns add little)
        worn = "His men there look worn: your guns should bring them to breaking before the sixth hour."
        fresh = ("His men there look fresh: your guns will wear them down, not break them, before the "
                 "sixth hour.")
        shaken = ("His men there are shaken already: your horse and foot can break them, and the guns "
                  "add little.")
        for part, his, forecast in (("left", "right", fresh), ("centre", "centre", worn),
                                    ("right", "left", shaken)):
            offer = offers[part]
            assert offer["mass"] == 1 and offer["ok"] == 1 and offer["why"] == ""
            assert offer["price"] == bf.MASS_PRICE
            assert offer["label"] == f"Mass the guns on Mack's {his}"
            # (December 6: in fewer words — the hour said once, by the reading where it says it)
            when = "" if "before the sixth hour" in forecast else " until the sixth hour"
            assert offer["does"].startswith(
                f"Marmont's 30 guns behind your centre and Senarmont's 30 guns from next door turn their "
                f"fire on Mack's {his}{when}. {forecast}")
            assert "lose heart faster" not in offer["does"]
            # (every corps brings its own guns here, and those are not turned: the gun corps' fire)
            assert offer["does"].endswith("The rest of his line is spared your guns' fire.")
        assert "Some of your fire falls on Smola's guns behind them." in offers["centre"]["does"]
        for part in ("left", "right"):
            assert ("Smola's guns fire on Marmont's, which will not answer meanwhile and may be "
                    "silenced.") in offers[part]["does"]
        # the guns as they stand at the stop, after the words given there so far
        assert rec["hand"]["now"]["guns"]["massed"] == {}
        assert set(rec["hand"]["now"]["guns"]["at"]) == {"a6", "d4"}
        assert list(_floats(rec)) == []

    def test_why_the_guns_cannot_be_massed_is_said_in_plain_words(self):
        hand = {"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}}
        # a battery behind the right cannot reach his line on the far wing
        field = _field([NEY, DAVOUT, LANNES, dict(MARMONT, post="right")], [MACK], (66000.0, 52000.0), hand=hand)
        assert field.cannot(0, "guns", "left") == (
            "Your guns cannot reach that part of the field from where they stand.")
        assert field.cannot(0, "guns", "centre") == "" == field.cannot(0, "guns", "right")
        # massed there already
        assert field._say(0, "guns", "centre", True) and field.massed[0] == "centre"
        assert field.cannot(0, "guns", "centre") == "Your guns are massed there already."
        # no enemy stands there
        for b in field._engaged(1, "right"):
            b.mood = bf.BROKEN
        assert field.cannot(0, "guns", "right") == "No enemy stands there."
        # out of action
        for b in field.blocks:
            if b.at == bf.GUNS:
                b.silent = bf.GUNS_SILENT
        field.massed[0] = ""
        assert field.cannot(0, "guns", "centre") == "Your guns are out of action."
        # no guns at all: the word is FUN-B2's, and so is its answer
        none = _field([NEY, DAVOUT, LANNES], [MACK], (55000.0, 52000.0), hand=hand)
        assert not none._guns_mass(0) and none._price(0, "guns") == bf.WORD_PRICES["guns"]
        assert none.cannot(0, "guns", "centre") == "There are no guns on this field."

    def test_guns_next_door_alone_can_be_massed(self):
        hand = _massing_hand((1, "guns", "centre"), (1, "stand", ""), (2, "stand", ""))
        field = _field([NEY, DAVOUT, LANNES], [MACK], (55000.0, 52000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        assert [hour["guns"]["edge"]["ae0"] for hour in rec["timeline"]] == ["right"] * 3 + ["centre"] * 3 + [
            "right"] * 2
        assert rec["timeline"][3]["said"] == "You mass every gun on Mack's centre."

    def test_with_the_seam_down_the_word_moves_the_battery_as_fun_b2_had_it(self, monkeypatch):
        _down(monkeypatch, "the_guns_mass")
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "stand", ""))
        field = _field(MASS_A, [MACK, SMOLA], (66000.0, 58000.0), hand=hand)
        rec = field.record()
        assert all(hour["guns"]["massed"] == {} for hour in rec["timeline"])
        assert [hour["guns"]["at"]["a6"][0] for hour in rec["timeline"]][:4] == ["centre"] * 3 + ["left"]
        (said,) = [w for w in field.words_said if w["word"] == "guns"]
        assert "mass" not in said and field.purse[0] == 3 - bf.WORD_PRICES["guns"]
        assert rec["timeline"][3]["said"] == "You mass the guns on the left."


# ═══════════════════════════════════════════════════════════════════════
# 6. Guns duel
# ═══════════════════════════════════════════════════════════════════════

BIG = dict(_row("Marmont", 6000, arm="artillery", nature="cautious"), post="centre")
SMALL = dict(_row("Smola", 2000, arm="artillery", nature="cautious", **AU), post="centre")


class TestTheGunsDuel:

    def test_the_heavier_fire_wins_and_the_weaker_battery_falls_silent_for_the_day(self):
        hours = []
        for seed in SEEDS:
            field = _field([NEY, DAVOUT, BIG], [MACK, SMALL], (62000.0, 58000.0), seed=seed)
            rec = field.record()
            (when, event), = _events(rec, "silence")
            assert event == {"t": "silence", "side": "attacker", "part": "centre", "corps": "Marmont",
                             "guns": "Smola"}
            hours.append(when)
            assert bf._line_for(field, event) == "Marmont's guns silence Smola's guns behind Mack's centre."
            assert rec["guns"]["told"] == [f"Marmont's guns silenced Smola's guns in the {bf._ordinal(when)} hour."]
            for hour in rec["timeline"]:
                where, state, hurt = hour["guns"]["at"]["d4"]
                shooters = {shot[0] for shot in hour["guns"]["shots"]}
                if hour["hour"] > when:
                    assert state in (bf.GUNS_SILENT, bf.GUNS_GONE) and "d4" not in shooters
                    assert not [s for s in hour["guns"]["shots"] if s[0] == "a5" and s[2] == 1]
                elif hour["hour"] == when:
                    assert state == bf.GUNS_SILENT and hurt == 100
                else:
                    assert state == bf.GUNS_FIRE and hurt < 100 and "d4" in shooters
                assert hour["guns"]["at"]["a5"][1] == bf.GUNS_FIRE   # the heavier battery fires all day
            # the line it stood behind loses heart, once
            assert field.silenced == {(1, "centre"): 1} and bf.SILENCED_NERVE == 5
        # no battery falls silent in less than four hours under fire: one whole of hurt, at
        # `DUEL_CAP` an hour at most
        assert min(hours) >= 1.0 / bf.DUEL_CAP == 4.0

    def test_part_of_the_fire_goes_on_the_enemys_guns_and_those_guns_lose_men(self):
        fought = _fight([NEY, DAVOUT, BIG], [MACK, SMALL], (62000.0, 58000.0))
        first = fought["record"]["timeline"][0]["guns"]["shots"]
        # sixty guns behind the centre: 42 ahead — 27 on his line, 15 on his guns — and 9 on each wing
        assert ["a5", "centre", 0, 27] in first and ["a5", "centre", 1, 15] in first
        assert ["a5", "left", 0, 9] in first and ["a5", "right", 0, 9] in first
        assert bf.DUEL_SHARE == 0.35
        assert fought["split"]["defender"]["Smola"] > 0

    def test_two_batteries_that_answer_each_other_gun_for_gun_hurt_neither(self):
        # (Dec 6: with the guns' fear raised, a line of Austrian morale 70 gives way to even
        # unmassed guns by the seventh hour and its battery limbers up with it — the duel is
        # read where both lines stand all day: both leads at morale 100)
        for seed in SEEDS:
            rec = _fight([dict(NEY, morale=100), DAVOUT, dict(MARMONT, post="centre")],
                         [STOUT_MACK, dict(SMOLA, post="centre")], (62000.0, 58000.0), seed=seed)["record"]
            assert _events(rec, "silence") == [] and rec["guns"]["told"] == []
            assert all(row[1] == bf.GUNS_FIRE and row[2] < 60 for hour in rec["timeline"]
                       for row in hour["guns"]["at"].values())

    def test_with_the_seam_down_guns_never_fire_at_guns(self, monkeypatch):
        _down(monkeypatch, "the_guns_duel")
        for seed in SEEDS[:4]:
            fought = _fight([NEY, DAVOUT, BIG], [MACK, SMALL], (62000.0, 58000.0), seed=seed)
            rec = fought["record"]
            assert _events(rec, "silence") == []
            assert all(shot[2] == 0 for hour in rec["timeline"] for shot in hour["guns"]["shots"])
            assert all(row[2] == 0 for hour in rec["timeline"] for row in hour["guns"]["at"].values())
            assert fought["split"]["defender"]["Smola"] == 0 == fought["split"]["attacker"]["Marmont"]


# ═══════════════════════════════════════════════════════════════════════
# 7. Horse rides the guns down — or they limber up and pull back
# ═══════════════════════════════════════════════════════════════════════

# (Dec 6, the guns' fear raised: thirty guns on a line of Austrian morale 70 now break the
# defender's centre and left in the first four hours, so no part of his line is left to be
# CARRIED with the battery behind it, and his own massing turns the fire on Ney's wing. The
# horse's ground is restored with a battery of ten guns and the enemy given no points for
# words: he fights his battery, the horse comes to it)
SMALL_BATTERY = dict(MARMONT, men=1000)
ATTACK_ONLY = {"attacker": {"points": 2}, "defender": {"points": 0}}
HORSE_A = [NEY, DAVOUT, MURAT, SMALL_BATTERY]
FOOT_A = [NEY, _row("Davout", 24000, nature="aggressive"), LANNES, SMALL_BATTERY]


class TestTheHorseAndTheGuns:

    def test_horse_that_carries_a_part_rides_down_the_battery_behind_it(self):
        for seed in SEEDS:
            field = _field(HORSE_A, [SMALL_MACK, dict(SMOLA, post="left")], (80000.0, 40000.0),
                           price=(0.8, 1.2), seed=seed, hand=ATTACK_ONLY)
            rec = field.record()
            (when, event), = _events(rec, "ridden")
            assert event == {"t": "ridden", "side": "attacker", "corps": "Murat", "guns": "Smola",
                             "part": "left", "horse": 1}
            assert bf._line_for(field, event) == "Murat's horse rides down Smola's guns behind Mack's right."
            assert rec["guns"]["told"] == [f"Murat's horse rode down Smola's guns in the {bf._ordinal(when)} hour."]
            for hour in rec["timeline"]:
                state = hour["guns"]["at"]["d4"][1]
                if hour["hour"] >= when:
                    assert state == bf.GUNS_RIDDEN                    # out for the day
                    if hour["hour"] > when:
                        assert "d4" not in {shot[0] for shot in hour["guns"]["shots"]}
                else:
                    assert state in (bf.GUNS_FIRE, bf.GUNS_LIMBER)
            # Murat's horse stood in that part when the line there went
            before = next(h for h in rec["timeline"] if h["hour"] == when)["blocks"]
            assert any(row[2] == "left" for b, row in before.items()
                       if rec["blocks"][b]["corps"] == "Murat")

    def test_with_no_horse_there_the_battery_limbers_up_pulls_back_and_fires_again(self):
        for seed in SEEDS:
            field = _field(FOOT_A, [SMALL_MACK, dict(SMOLA, post="right")], (80000.0, 40000.0),
                           price=(0.8, 1.2), seed=seed, hand=ATTACK_ONLY)
            rec = field.record()
            assert _events(rec, "ridden") == []
            pulled = [(hour, e) for hour, e in _events(rec, "limber") if e["corps"] == "Smola" and not e.get("forward")]
            assert pulled, seed
            when, event = pulled[0]
            assert event["from"] == "right" and event["part"] in ("centre", "left")
            assert bf._line_for(field, event) == (
                f"Smola's guns limber up and pull back behind Mack's {bf._wing(1, event['part'])}.")
            by_hour = {hour["hour"]: hour["guns"] for hour in rec["timeline"]}
            # it had fired in the hour its line went (the guns fire before the line is carried) ...
            assert "d4" in {shot[0] for shot in by_hour[when]["shots"]}
            assert by_hour[when]["at"]["d4"][:2] == [event["part"], bf.GUNS_LIMBER]
            # ... it misses ONE hour's fire on the move ...
            assert by_hour[when + 1]["at"]["d4"][:2] == [event["part"], bf.GUNS_LIMBER]
            assert "d4" not in {shot[0] for shot in by_hour[when + 1]["shots"]}
            # ... and fires again the hour after, from its new post
            again = [shot for shot in by_hour[when + 2]["shots"] if shot[0] == "d4"]
            assert again, seed
            assert {shot[1] for shot in again} <= set(bf._reach(event["part"]))

    def test_a_battery_whose_enemy_is_gone_limbers_up_and_follows_the_line(self):
        # (the full battery of thirty guns, as it was: it is Marmont that follows the line)
        field = _field(FOOT_A[:3] + [MARMONT], [SMALL_MACK, dict(SMOLA, post="right")], (80000.0, 40000.0),
                       price=(0.8, 1.2), hand=BOTH)
        rec = field.record()
        forward =[(hour, e) for hour, e in _events(rec, "limber") if e.get("forward")]
        assert forward and forward[0][1]["corps"] == "Marmont" and forward[0][1]["side"] == "attacker"
        event = forward[0][1]
        assert bf._line_for(field, event) == (
            f"Marmont's guns limber up and follow the line behind Ney's {event['part']}.")

    def test_guns_with_nowhere_to_pull_back_to_are_taken(self):
        """The last part of a line stands (law 7b), so guns are seldom left
        with nowhere to go: only where the enemy is also behind every other
        part their side holds. Then they are taken — horse or no horse."""
        field = _field([NEY, DAVOUT, MARMONT], [MACK, dict(SMOLA, post="centre")], (62000.0, 58000.0))
        guns = [b for b in field.blocks if b.side == 1 and b.at == bf.GUNS]
        for b in field.blocks:                     # the enemy has come in behind both of Mack's wings
            if b.side == 0 and b.at in ("left", "right"):
                b.rear = True
        field.events = []
        field._guns_lose_their_line(1, "centre", guns, False, "Ney")
        (event,) = field.events
        assert event == {"t": "ridden", "side": "attacker", "corps": "Ney", "guns": "Smola",
                         "part": "centre", "horse": 0}
        assert all(b.silent == bf.GUNS_RIDDEN for b in guns)
        assert bf._line_for(field, event) == "Ney takes Smola's guns behind Mack's centre."
        assert field.gun_fates[-1] == (int(field.hour), "taken", 1, "Smola", "Ney")
        assert field.record()["guns"]["told"][-1] == (
            f"Ney took Smola's guns in the {bf._ordinal(int(field.hour))} hour.")
        # with a part still held and no enemy behind it, they pull back there instead
        other = _field([NEY, DAVOUT, MARMONT], [MACK, dict(SMOLA, post="centre")], (62000.0, 58000.0))
        guns = [b for b in other.blocks if b.side == 1 and b.at == bf.GUNS]
        other.events = []
        other._guns_lose_their_line(1, "centre", guns, False, "Ney")
        assert [e["t"] for e in other.events] == ["limber"] and not any(b.silent for b in guns)

    def test_with_the_seam_down_the_guns_always_pull_back(self, monkeypatch):
        _down(monkeypatch, "the_horse_takes_the_guns")
        for seed in SEEDS[:4]:
            rec = _fight(HORSE_A, [SMALL_MACK, dict(SMOLA, post="left")], (80000.0, 40000.0),
                         price=(0.8, 1.2), seed=seed, hand=ATTACK_ONLY)["record"]
            assert _events(rec, "ridden") == []
            assert [e for _h, e in _events(rec, "limber") if e["corps"] == "Smola" and not e.get("forward")]

    def test_a_ridden_down_battery_pays_most_when_its_army_runs(self):
        assert bf.RIDDEN_WEIGHT == 4.0
        field = _field(HORSE_A, [SMALL_MACK, dict(SMOLA, post="left")], (80000.0, 40000.0),
                       price=(0.8, 1.2), hand=ATTACK_ONLY)
        guns = next(b for b in field.blocks if b.side == 1 and b.arm == "artillery")
        foot = next(b for b in field.blocks if b.side == 1 and b.arm != "artillery" and b.men > 0)
        assert guns.silent == bf.GUNS_RIDDEN

        def rate():
            """What each loses of 100 men shared between them, to its own number."""
            men, before = (guns.men, foot.men), (guns.lost, foot.lost)
            field._bleed(1, [guns, foot], 100.0)
            return (guns.lost - before[0]) / men[0], (foot.lost - before[1]) / men[1]

        ridden = rate()
        guns.silent = bf.GUNS_FIRE
        standing = rate()
        # guns behind the line take half a line block's rate (FUN-B1's law, as the game's own
        # `_distribute_casualties`); ridden down, four times that — twice the line's rate
        assert standing[0] / standing[1] == pytest.approx(0.5)
        assert ridden[0] / ridden[1] == pytest.approx(0.5 * bf.RIDDEN_WEIGHT)


# ═══════════════════════════════════════════════════════════════════════
# 8. A square under the guns, and a commander's own guns
# ═══════════════════════════════════════════════════════════════════════

class TestTheSquareUnderTheGuns:

    def _shelled(self, square):
        attacker = [_row("Ney", 30000, lead=True, nature="aggressive", morale=100), dict(MARMONT, post="centre")]
        defender = [dict(_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100),
                         square=square)]
        field = _field(attacker, defender, (44000.0, 40000.0), hours=4)
        return {b.id: round(b.shelled, 4) for b in field.blocks if b.side == 1}

    def test_men_in_square_lose_heart_half_again_as_fast(self):
        assert bf.SQUARE_FEAR == 1.5
        line, square = self._shelled(0), self._shelled(1)
        # thirty guns behind the centre: 21 on the centre (d0, d1), 4.5 on each wing (d2, d3);
        # four hours at `GUN_FEAR` for each ten guns, under the cap (6.3 an hour of 12)
        centre, wing = 4 * bf.GUN_FEAR * 21 / 10, 4 * bf.GUN_FEAR * 4.5 / 10
        assert centre / 4 < bf.GUN_FEAR_CAP
        assert line == {"d0": round(centre, 4), "d1": round(centre, 4), "d2": round(wing, 4), "d3": round(wing, 4)}
        assert square == {b: round(v * 1.5, 4) for b, v in line.items()}

    def test_with_the_seam_down_a_square_is_frightened_as_any_line(self, monkeypatch):
        _down(monkeypatch, "the_guns_break_the_square")
        assert self._shelled(1) == self._shelled(0)


class TestCommandersMassTheirGuns:

    def _words(self, nature, weight="", foe=MACK, post="centre"):
        # (the enemy has no points: only the attacker's own massing is read here)
        hand = {"attacker": {"points": 2, "weight": weight, "mode": "attack" if weight else ""},
                "defender": {"points": 0}}
        field = _field([dict(NEY, nature=nature), DAVOUT, LANNES, dict(MARMONT, post=post)], [foe, SMOLA],
                       (66000.0, 58000.0), hand=hand)
        return field, [(w["hour"], w["word"], w["part"], w.get("mass", 0), w["yours"])
                       for w in field.words_said if w["side"] == "attacker"]

    def test_a_commander_left_to_it_masses_his_guns_as_the_man_he_is(self):
        """Bold: where the enemy is shaken, else where his own odds are best.
        Careful: ONLY on a sure thing — where most of his guns fire already
        and massed they can bring the line to the edge of breaking before the
        next stop; against a fresh line he does not mass at all. To the
        letter: where the plan's weight is, and with no plan by the book —
        where most of his guns fire already."""
        _field_, bold = self._words("aggressive")
        assert bold == [(3, "guns", "left", 1, 0)]
        # careful: Mack's line is worn (the guns can bring it to breaking in the three hours
        # left) — he masses where most of his guns fire already, the centre, after mending his line
        field, careful = self._words("cautious")
        assert careful == [(3, "reserve", "left", 0, 0), (3, "guns", "centre", 1, 0)]
        assert field.purse[0] == 0
        # ... against a line of morale 100 it is no sure thing: he does not mass; the
        # purse he did not spend on the guns is spent on his line (or kept) as before
        field, careful = self._words("cautious", foe=STOUT_MACK)
        assert not [w for w in careful if w[1] == "guns"]
        # to the letter: the plan's part (and he follows the plan, not the guns' post) ...
        def mass(words):
            return [w for w in words if w[1] == "guns"]

        _field_, letter = self._words("literal", weight="left")
        assert mass(letter) == [(3, "guns", "left", 1, 0)]
        # ... with no plan, by the book: the part most of his guns fire on already — the centre
        # behind which Marmont stands (the OLD rule: with no plan he never massed) ...
        _field_, letter = self._words("literal")
        assert mass(letter) == [(3, "guns", "centre", 1, 0)]
        # ... and with the battery behind the left, the left
        _field_, letter = self._words("literal", post="left")
        assert mass(letter) == [(3, "guns", "left", 1, 0)]
        # said as the commander's, not the player's
        rec = self._words("aggressive")[0].record()
        assert rec["timeline"][3]["said"] == "Ney masses every gun on Mack's right."

    def test_he_never_spends_the_points_his_guard_may_still_want(self):
        hand = {"attacker": {"points": 2}, "defender": {"points": 2}}
        guard = _row("Napoleon", 6000, sovereign=True, nature="aggressive")
        field = _field([NEY, DAVOUT, LANNES, guard, dict(MARMONT, post="centre")], [MACK, SMOLA],
                       (72000.0, 58000.0), hand=hand)
        first_stop = [w for w in field.words_said if w["side"] == "attacker" and w["hour"] == 3]
        assert not [w for w in first_stop if w["word"] == "guns"]

    def test_the_enemy_does_it_to_you_by_the_same_rule(self):
        hand = {"attacker": {"points": 2}, "defender": {"points": 2}}
        field = _field([dict(NEY, nature="literal"), DAVOUT, MARMONT],
                       [dict(MACK, nature="aggressive"), dict(SMOLA, post="centre")], (62000.0, 58000.0), hand=hand)
        theirs = [w for w in field.words_said if w["side"] == "defender" and w["word"] == "guns"]
        assert theirs and all(w["mass"] == 1 and w["yours"] == 0 for w in theirs)
        rec = field.record()
        hour = theirs[0]["hour"] + 1
        assert rec["timeline"][hour - 1]["guns"]["massed"].get("defender") == theirs[0]["part"]

    def test_with_the_seam_down_only_a_word_given_masses_them(self, monkeypatch):
        _down(monkeypatch, "commanders_mass_their_guns")
        for nature in ("aggressive", "cautious", "literal"):
            _field_, words = self._words(nature, weight="left")
            assert not [w for w in words if w[1] == "guns"]


def _at_the_stop(nature="aggressive", foe=MACK, points=3, weight="", stop=1, post="centre", army=None,
                 edge=None):
    """The attacker's battle halted at a stop of his own, for what a commander
    reads there: the lead of the given nature, a battery behind `post`, the
    enemy with no points for words. `stop` 2 halts at the sixth hour (the
    first stop closed with a plain "stand")."""
    attacker = army or [NEY, DAVOUT, LANNES, dict(MARMONT, post=post)]
    attacker = [dict(attacker[0], nature=nature)] + list(attacker[1:])
    hand = {"attacker": {"points": points, "ask": True, "weight": weight, "mode": "attack" if weight else ""},
            "defender": {"points": 0}}
    if stop == 2:
        hand["attacker"]["words"] = [[1, "stand", ""]]
    field = _field(attacker, [foe, SMOLA], (66000.0, 58000.0), hand=hand, edge=edge)
    assert field.halted == (3 if stop == 1 else 6)
    return field


def _mass_words(nature, mass_hours=None, monkeypatch=None, foe=MACK, points=4, army=None):
    """A battle left to the commander: the hours at which the attacker gave the word to mass."""
    if mass_hours is not None:
        monkeypatch.setattr(bf, "MASS_HOURS", mass_hours)
    hand = {"attacker": {"points": points}, "defender": {"points": 0}}
    attacker = army or [NEY, DAVOUT, LANNES, dict(MARMONT, post="centre")]
    field = _field([dict(attacker[0], nature=nature)] + list(attacker[1:]), [foe, SMOLA],
                   (66000.0, 58000.0), hand=hand)
    return field, [(w["hour"], w["part"]) for w in field.words_said if w["side"] == "attacker" and w["word"] == "guns"]


class TestTheMassingStudy:
    """December 6: a commander left to himself masses his guns only where the
    massing pays — never for fewer than `MASS_HOURS` hours (so never at the
    last stop), never with the two points the Guard may still want, and by his
    nature: bold where the enemy is shaken or his odds are best; careful only
    on a sure thing; to the letter where the plan is, else by the book."""

    def test_nobody_masses_for_fewer_hours_than_the_guns_need_whatever_his_nature(self, monkeypatch):
        """At the last stop (the sixth hour of eight: two hours left) no commander
        masses, bold, careful or to the letter, with the points in his purse and
        a part to mass on; at the first stop (three hours) each does. Said by
        the constant: let the guns need two hours and the same battle's second
        stop masses too."""
        assert bf.MASS_HOURS == 3
        for nature in ("aggressive", "cautious", "literal"):
            field, given = _mass_words(nature)
            assert [hour for hour, _part in given] == [3], nature
            assert field.purse[0] >= bf.MASS_PRICE                    # (the purse was not the reason)
            assert (field._hours_massed(1), field._hours_massed(2)) == (3, 2)
            assert field.stops == [3, 6]
        for nature in ("aggressive", "cautious", "literal"):
            with monkeypatch.context() as held:
                field, given = _mass_words(nature, mass_hours=2, monkeypatch=held)
                assert [hour for hour, _part in given] == [3, 6], nature
        # the same, read at the stop itself: nothing is given with two hours left, and a
        # gun that bears on a line that stands and the points to pay for it change nothing
        for nature in ("aggressive", "cautious", "literal"):
            late = _at_the_stop(nature, points=4, stop=2)
            assert late.purse[0] >= 2 * bf.MASS_PRICE
            assert [p for p in bf.PARTS if late._engaged(1, p) and late._guns_that_bear(0, p)]
            assert late._nature_mass(0, 2, []) == []
            assert late._nature_mass(0, 1, []) != []                  # (the first stop's reading, for contrast)

    def test_the_careful_man_masses_on_a_sure_thing_and_on_nothing_else(self):
        """Careful: only where most of his guns fire already AND massed they can
        bring that line to the edge of breaking before the next stop
        (`_guns_can_break`). A worn line: he masses (on the part most of his guns
        fire on, though others are as sure). A fresh line: no word. A line
        already shaken: no word either — that is for horse and foot."""
        worn = _at_the_stop("cautious")
        assert [p for p in bf.PARTS if worn._guns_can_break(0, p, 1)] == list(bf.PARTS)
        assert max(bf.PARTS, key=lambda p: (worn._guns_now_on(0, p), p == "centre")) == "centre"
        assert worn._nature_mass(0, 1, []) == [("guns", "centre")]
        fresh = _at_the_stop("cautious", foe=STOUT_MACK)
        assert not any(fresh._guns_can_break(0, p, 1) for p in bf.PARTS)
        assert fresh._nature_mass(0, 1, []) == []
        # the first rule — "where he is hardest pressed" — is gone: pressing his line does not move him
        assert [w for w in fresh.words_said if w["word"] == "guns"] == []
        # a line already shaken is no sure thing: the part most of his guns fire on is shaken
        # and the guns there add little (his other parts stay worn, so he masses where they are)
        for b in worn._engaged(1, "centre"):
            b.shelled += 100.0
        assert worn._shaken(1, "centre") or worn._heart_left(1, "centre") <= bf.WAVER_MARGIN
        assert not worn._guns_can_break(0, "centre", 1)
        assert worn._guns_can_break(0, "left", 1) and worn._guns_can_break(0, "right", 1)
        (word,) = worn._nature_mass(0, 1, [])
        assert word[0] == "guns" and word[1] in ("left", "right")
        # and a line that can only be worn: a part the guns would leave a long way from the edge
        for b in worn._engaged(1, "left"):
            b.shelled -= 60.0
        assert not worn._guns_can_break(0, "left", 1)

    def test_the_man_who_goes_to_the_letter_masses_on_the_plan_or_by_the_book(self):
        """To the letter: the plan's part when he has a plan, if his guns bear on
        it and the enemy stands there; with no plan, the part most of his guns
        fire on already."""
        # a plan: the part named, wherever the guns' post is
        for weight in bf.PARTS:
            field = _at_the_stop("literal", weight=weight)
            assert field._nature_mass(0, 1, []) == [("guns", weight)], weight
        # a plan on a part the guns cannot reach (the battery stands behind the left; the
        # far wing is out of its reach): he does not mass, and does not fall back to the book
        left = _at_the_stop("literal", weight="right", post="left")
        assert not left._guns_that_bear(0, "right") and left._guns_now_on(0, "left") > 0
        assert left._nature_mass(0, 1, []) == []
        # a plan on a part where no enemy stands: the same
        gone = _at_the_stop("literal", weight="left")
        for b in gone._engaged(1, "left"):
            b.mood = bf.BROKEN
        assert gone._nature_mass(0, 1, []) == []
        # no plan: by the book — where most of his guns already fire
        for post in bf.PARTS:
            field = _at_the_stop("literal", post=post)
            by_the_book = max(bf.PARTS, key=lambda p: (field._guns_now_on(0, p), p == "centre"))
            assert by_the_book == post
            assert field._nature_mass(0, 1, []) == [("guns", post)], post
        # guns next door count half a gun: with no battery on the field, the part the edge
        # looks along (Senarmont's right wing) is the book's
        door = _at_the_stop("literal", army=[NEY, DAVOUT, LANNES], edge=_senarmont_next_door())
        assert door._guns_now_on(0, "right") == 30 * bf.EDGE_SHARE
        assert door._nature_mass(0, 1, []) == [("guns", "right")]

    def test_the_hearts_a_commander_reads_are_the_fields_own(self):
        """`_heart_left`: nothing with no line; else the mean over the line's
        blocks, by their men, of the nerve each has above the nerve it breaks at
        (the one reading, `_nerve`)."""
        army = [NEY, DAVOUT, MARMONT]               # (a gun corps stands in it: the guns' heart is read)
        field = bf._Field(_setup(army, [MACK]), _bodies(army, [MACK]), (40000.0, 50000.0),
                          (1.0, 1.0), random.Random(1), (None, None))
        assert field.guns_on
        part = max(bf.PARTS, key=lambda p: len(field._engaged(1, p)))
        line = field._engaged(1, part)
        assert len(line) >= 2
        # dawn: a block of Mack (morale 70) stands max(70, 25 + `DAWN_NERVE`) = 70 — 45 above the
        # nerve it breaks at, 25
        assert field._heart_left(1, part) == pytest.approx(45.0)
        # two blocks of different heart and of different men, by hand: the first untouched; the
        # second has lost 2,000 men (`NERVE_PER_LOSS` for each hundredth of its men) and 10 heart
        # to the guns
        line[1].lost = 2000
        line[1].shelled = 10.0
        hearts = [45.0, 45.0 - bf.NERVE_PER_LOSS * 100.0 * 2000 / line[1].men0 - 10.0] + [45.0] * (len(line) - 2)
        men = [b.men for b in line]
        assert men[1] == line[1].men0 - 2000 != men[0]
        by_hand = sum(h * m for h, m in zip(hearts, men)) / sum(men)
        assert field._heart_left(1, part) == pytest.approx(by_hand)
        assert 7.0 < by_hand < 45.0
        # no line of his stands there: None
        for b in line:
            b.mood = bf.BROKEN
        assert field._heart_left(1, part) is None

    def test_the_hours_the_guns_stay_massed_are_the_hours_to_the_next_stop(self):
        field = _at_the_stop("aggressive")
        assert (field.hours, field.stops) == (8, [3, 6])
        assert [field._hours_massed(i) for i in (1, 2)] == [3, 2]       # to the sixth hour; to nightfall
        assert [field._hours_massed(i) for i in (0, 3, -1)] == [0, 0, 0]  # (no such stop)

    def test_massed_fear_is_the_guns_that_bear_at_the_massed_rate_capped(self, monkeypatch):
        """`_massed_fear`: the heart an hour massed guns take of every block of a
        line — `GUN_FEAR` x `MASS_FEAR` for each ten guns that bear, to the
        massed cap; a gun next door counts `EDGE_SHARE`, and with an enemy
        battery in action behind that line the batteries count `1 - DUEL_SHARE`."""
        field = _at_the_stop("aggressive")
        per_ten = bf.GUN_FEAR * bf.MASS_FEAR / 10.0
        # thirty guns; Smola's battery behind the centre fires, and takes its share of that fire
        assert field._massed_fear(0, "centre") == pytest.approx(per_ten * 30 * (1 - bf.DUEL_SHARE))
        assert field._massed_fear(0, "left") == pytest.approx(per_ten * 30)
        with monkeypatch.context() as held:
            _down(held, "the_guns_duel")
            assert field._massed_fear(0, "centre") == pytest.approx(per_ten * 30)
        # a gun corps next door: half a gun each
        door = _at_the_stop("aggressive", army=[NEY, DAVOUT, LANNES], edge=_senarmont_next_door())
        assert door._massed_fear(0, "left") == pytest.approx(per_ten * 30 * bf.EDGE_SHARE)
        # the cap: a hundred and twenty guns would be 54 an hour and are 18
        big = _at_the_stop("aggressive", army=[NEY, DAVOUT, LANNES, dict(MARMONT, men=12000, post="left")])
        assert per_ten * 120 > bf.GUN_FEAR_CAP * bf.MASS_FEAR
        assert big._massed_fear(0, "left") == bf.GUN_FEAR_CAP * bf.MASS_FEAR == 18.0

    def test_each_forecast_on_the_button_is_said_where_it_is_true(self):
        """The "Mass the guns" button forecasts what the guns can do to that line
        in the hours they have, said before the press: too little day left; his
        men already shaken (the horse and foot's to break); worn (the guns should
        break them); still fresh (the guns will wear them, not break them)."""
        def does(field):
            return {o["part"]: o["does"] for o in field.record()["hand"]["offer"] if o["word"] == "guns"}

        little = "Too little of the day is left for massed guns to break a line."
        shaken = ("His men there are shaken already: your horse and foot can break them, and the guns "
                  "add little.")
        worn = "His men there look worn: your guns should bring them to breaking before the sixth hour."
        fresh = ("His men there look fresh: your guns will wear them down, not break them, "
                 "before the sixth hour.")
        edge = _senarmont_next_door()
        # the first stop of a battle against a line that has worn (as the player sees it, the
        # fog law: an ordinary corps' heart at dawn): his centre worn, his right fresh, one
        # part shaken (its men waver on the field)
        said = does(_at_the_stop(army=MASS_A, edge=edge))
        assert said["centre"].count(worn) == 1 and said["left"].count(fresh) == 1
        assert shaken in said["right"] and worn not in said["right"]
        # against a line of morale 100 and thirty guns every part is still fresh
        said = does(_at_the_stop(foe=STOUT_MACK))
        assert all(fresh in text for text in said.values()) and len(said) == 3
        # at the last stop, whatever the line: too little of the day is left (and "until nightfall")
        for foe in (MACK, STOUT_MACK):
            said = does(_at_the_stop(army=MASS_A, edge=edge, foe=foe, stop=2))
            assert len(said) == 3
            assert all(little in text and "until nightfall" in text for text in said.values())
            assert not any(old in text for text in said.values() for old in (worn, fresh, shaken))

    def test_he_never_spends_on_the_guns_the_points_the_guard_needs(self):
        """A commander whose Guard still waits keeps the two points it costs:
        with two points he does not mass (bold, careful or to the letter); with
        three he can mass and still send in the Guard; the same battle with no
        Guard in it, he masses on his two."""
        guard = _row("Napoleon", 6000, sovereign=True, nature="aggressive")
        with_guard = [NEY, DAVOUT, LANNES, guard, dict(MARMONT, post="centre")]
        without = [NEY, DAVOUT, LANNES, dict(MARMONT, post="centre")]
        assert bf.WORD_PRICES["guard"] == 2 and bf.MASS_PRICE == 1
        for nature in ("aggressive", "cautious", "literal"):
            kept = _at_the_stop(nature, points=2, army=with_guard)
            assert any(b.at == bf.RESERVE and kept.rows[0][b.corps].get("sovereign") for b in kept._of(0))
            assert kept._nature_mass(0, 1, []) == [], nature
            spare = _at_the_stop(nature, points=3, army=with_guard)
            assert [w for w, _part in spare._nature_mass(0, 1, [])] == ["guns"], nature
            free = _at_the_stop(nature, points=2, army=without)
            assert [w for w, _part in free._nature_mass(0, 1, [])] == ["guns"], nature
            # a word he has already chosen at the stop is spent first: the third point goes on it
            assert spare._nature_mass(0, 1, [("reserve", "left")]) == [], nature

    def test_massed_guns_frighten_mass_fear_as_much_as_the_same_guns_unmassed(self):
        """The same battle with and without the massing word, the guns' aim
        the same either way (a gun corps next door looks along the part it is
        massed on already): in each hour massed the part's heart is taken
        `MASS_FEAR` times as fast, and in the others the same."""
        def played(word):
            words = [[1, "guns", "right"], [1, "stand", ""], [2, "stand", ""]] if word else [
                [1, "stand", ""], [2, "stand", ""]]
            hand = {"attacker": {"points": 3, "final": True, "ask": True, "words": words},
                    "defender": {"points": 0}}
            return _field([NEY, DAVOUT, LANNES], [STOUT_MACK], (55000.0, 52000.0), hand=hand,
                          edge=_senarmont_next_door())

        plain, massed = played(False), played(True)
        assert [h["guns"]["massed"] for h in massed.timeline] == [{}] * 3 + [{"attacker": "right"}] * 3 + [{}] * 2
        assert [h["guns"]["edge"] for h in massed.timeline] == [h["guns"]["edge"] for h in plain.timeline]
        rate = bf.GUN_FEAR * (30 * bf.EDGE_SHARE) / 10                 # an hour, unmassed
        assert rate * bf.MASS_FEAR < bf.GUN_FEAR_CAP * bf.MASS_FEAR and rate < bf.GUN_FEAR_CAP
        front = {side: next(b for b in f.blocks if b.side == 1 and b.at == "right")
                 for side, f in (("plain", plain), ("massed", massed))}
        assert round(front["plain"].shelled, 6) == round(8 * rate, 6)
        assert round(front["massed"].shelled, 6) == round(5 * rate + 3 * rate * bf.MASS_FEAR, 6)
        # ... and what the guns took is the only thing the word changed there
        assert massed.purse[0] == plain.purse[0] - bf.MASS_PRICE


class TestTheQuietHoursLine:

    def test_the_guns_answer_one_another_only_where_both_sides_guns_fired(self):
        # (the reading is of the LAST hour's fire: in this battle at the old morales the line
        # in front of Smola's guns is gone by the eighth hour and both batteries have limbered
        # up — so, as in the duel's test, both leads stand at morale 100 and both fire to dusk)
        both = _field([dict(NEY, morale=100), DAVOUT, MARMONT], [STOUT_MACK, SMOLA], (62000.0, 58000.0))
        assert {s[0][0] for s in both.shots} == {"a", "d"}
        assert bf._quiet_hours(both) == bf._QUIET_HOURS
        assert "The guns answer one another." in bf._QUIET_HOURS
        one = _field([NEY, DAVOUT, LANNES, MARMONT], [STOUT_MACK], (62000.0, 52000.0))
        assert bf._quiet_hours(one)[2] == "Ney's guns keep up their fire."
        none = _field([NEY, DAVOUT, LANNES], [MACK], (55000.0, 52000.0))
        assert bf._quiet_hours(none)[2] == "The musketry rolls along the line."
        for field in (one, none):
            assert not any(hour["said"] == "The guns answer one another." for hour in field.timeline)


# ═══════════════════════════════════════════════════════════════════════
# 9. The card keeps to what the field knows
# ═══════════════════════════════════════════════════════════════════════

class TestTheCardsGunsAreKeptHonest:

    def _rec(self):
        """Four gun corps of ours: Marmont answered the call and is brought up;
        Senarmont stands in the battle's province; Drouot answered and is kept
        next door; Eble did not answer and fires from next door."""
        attacker = [NEY, DAVOUT, dict(MARMONT, next_door=1, edge="right", road="right", hour=2),
                    _row("Senarmont", 3000, arm="artillery", nature="cautious")]
        edge = {"attacker": [bf.gun_row("Drouot", "France", 3000, "left", True, {"answered": 1, "hour": 3}),
                             bf.gun_row("Eble", "France", 3000, "own", True)]}
        record = _fight(attacker, [MACK, SMOLA], (62000.0, 58000.0), edge=edge)["record"]
        return {"side": "attacker", "look": {"field": record}}

    def test_the_cards_reader_knows_each_gun_corps_and_whether_it_may_move(self):
        rows = bh._gun_rows(self._rec()["look"]["field"], "attacker")
        assert {name: (row["place"] in bf.PARTS, row["answered"]) for name, row in rows.items()} == {
            "Marmont": (True, 1), "Senarmont": (True, 0), "Drouot": (False, 1), "Eble": (False, 0)}
        assert rows["Drouot"]["place"] == bf.NEXT_DOOR == rows["Eble"]["place"]
        assert bh._gun_rows(self._rec()["look"]["field"], "defender").keys() == {"Smola"}
        assert bh.GUN_PLACES == ("left", "centre", "right", "edge")

    def test_a_card_can_only_put_a_gun_corps_where_it_may_go(self):
        rec = self._rec()
        clean = bh._clean_card(rec, {
            "seats": {"Ney": "centre", "Marmont": "left", "Senarmont": "reserve"}, "weight": "", "mode": "",
            "guns": {"Marmont": "edge", "Drouot": "left",      # answered the call: either may move
                     "Senarmont": "edge",                      # stands in the province: cannot go next door
                     "Eble": "centre",                         # did not answer: cannot be brought up
                     "Nobody": "left", "Davout": "left", "Smola": "edge"}})
        assert clean["guns"] == {"Marmont": "edge", "Drouot": "left"}
        assert clean["seats"] == {"Ney": "centre"}             # a battery holds no place in the line
        # each may keep the place it has, and a battery may change its part
        kept = bh._clean_card(rec, {"guns": {"Senarmont": "left", "Eble": "edge", "Marmont": "centre",
                                             "Drouot": "edge"}})
        assert kept["guns"] == {"Senarmont": "left", "Eble": "edge", "Marmont": "centre", "Drouot": "edge"}
        # a place the field does not know is no place
        assert "guns" not in bh._clean_card(rec, {"guns": {"Marmont": "rear", "Drouot": "reserve", "Eble": ""}})
        assert "guns" not in bh._clean_card(rec, {"guns": ["Marmont"]})
        assert "guns" not in bh._clean_card(rec, {"seats": {"Ney": "left"}})

    def test_the_hand_carries_the_guns_places_to_the_field(self):
        assert bh._hand_of({"card": {"guns": {"Marmont": "edge"}}})["guns"] == {"Marmont": "edge"}
        assert "guns" not in bh._hand_of({"card": {"seats": {"Ney": "centre"}}})
        assert "guns" in bh.HAND_KEYS

    def test_a_card_whose_guns_he_moved_is_no_longer_the_marshals_own(self):
        rec = {"card": {"seats": {"Ney": "centre"}, "weight": "", "guns": {"Marmont": "right"}},
               "dawn": {"Ney": "centre"}, "dawn_guns": {"Marmont": "right"}}
        assert bh._card_is_untouched(rec)
        assert bh._card_is_untouched(dict(rec, card={"seats": {"Ney": "centre"}}))          # no guns sent at all
        assert not bh._card_is_untouched(dict(rec, card={"seats": {"Ney": "centre"}, "guns": {"Marmont": "edge"}}))
        assert not bh._card_is_untouched(dict(rec, card={"guns": {"Marmont": "left"}}))


# ═══════════════════════════════════════════════════════════════════════
# 10. The game — the served 1805 board, the field raised, the gun corps standing
# ═══════════════════════════════════════════════════════════════════════

GUN_CORPS = (("France", "Marmont", "Lorraine", "Soult"), ("Austria", "Smola", "Swabia", "Mack"),
             ("Russia", "Kutaisov", "Podolia", "Kutuzov"), ("Prussia", "Holtzendorff", "Berlin", "Brunswick"),
             ("Britain", "Shrapnel", "London", "Moore"))
GUN_NAMES = [name for _court, name, _province, _with in GUN_CORPS]


@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app, the field raised: the
    rolled seed with the gun corps standing ("up") and with the start held
    down ("down"), and the historical seed with them standing ("defence":
    Charles falls on Massena at Milan as its second turn turns)."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    mp.setenv("INK_IRON_FIELD", "1")
    prior = (M.world, M.game_state.get("world"), M.parser)
    snaps = {}
    with _quiet():
        for name, seed, start in (("down", "austerlitz", False), ("up", "austerlitz", True),
                                  ("defence", "historical", True)):
            if start:
                mp.delenv("INK_IRON_GUN_CORPS", raising=False)
            else:
                mp.setenv("INK_IRON_GUN_CORPS", "0")
            M._reset_world_state(seed=seed)
            snaps[name] = json.dumps(M.world.to_dict(), default=str)
    try:
        with TestClient(M.app) as client:
            yield client, snaps
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        PP.invalidate()
        mp.undo()


@pytest.fixture
def board(road, monkeypatch):
    """`board(name)` lays a fresh copy of one of the opening boards (the field
    up, the dice set) and returns the client; "up" is laid at once."""
    monkeypatch.setenv("INK_IRON_FIELD", "1")
    client, snaps = road

    def lay(name="up"):
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(snaps[name])))
            M.parser = CommandParser(use_real_llm=False)
        PP.invalidate()
        random.seed(1805)
        return client

    lay()
    return lay


def _post(client, path, body):
    with _quiet():
        return client.post(path, json=body).json()


def _order(client, line="Ney, attack Mack"):
    return _post(client, "/command", {"command": line, "typed": True})


def _end_turn(client):
    return _order(client, "end turn")


def _answer(client, action, block=None, **body):
    payload = dict({"action": action}, **body)
    if block is not None:
        payload["battle_id"] = block.get("battle_id")
    return _post(client, "/battle_hand", payload)


def _card_of(block, **guns):
    """The card as the window sends it: every corps in the seat it has, no
    plan, and each gun corps where `guns` puts it (else where it stands)."""
    places = {g["name"]: g["place"] for g in block.get("guns") or [] if g["choices"]}
    places.update(guns)
    return {"seats": {c["name"]: c["seat"] for c in block["corps"] if not c["battery"]},
            "weight": "", "mode": "", "guns": places}


def _stand_to_the_end(client, reply):
    """Stand at every stop of the battle that waits, until its reply."""
    first = (reply.get("battle_hand") or {}).get("battle_id")
    for _ in range(8):
        block = reply.get("battle_hand")
        if not block or block.get("battle_id") != first:
            return reply
        reply = _answer(client, "word", block, word={"word": "stand", "part": ""})
    raise AssertionError("the battle never came back from its stops")


def _leave_the_rest(client, reply):
    for _ in range(12):
        block = reply.get("battle_hand")
        if not block:
            return reply
        reply = _answer(client, "leave", block)
    raise AssertionError("the turn never came back from its cards")


def _gun(block, name="Marmont"):
    return next(g for g in block["guns"] if g["name"] == name)


def _guns_on_the_map(world):
    return [m.name for m in world.marshals.values() if getattr(m, "artillery", False)]


class TestTheStart:
    """The user's answer: "A gun corps per power"."""

    def _data(self):
        return json.loads(SCENARIO.read_text(encoding="utf-8"))

    def test_the_block_is_the_five_the_user_was_shown(self):
        from backend.modding.validator import gun_corps_start_problems
        data = self._data()
        assert data["gun_corps_start"] == {court: {"name": name, "location": province}
                                           for court, name, province, _with in GUN_CORPS}
        assert gun_corps_start_problems(data) == []
        # every one of them a gun corps of his own court's bench; Senarmont is left there
        for court, name, _province, _with in GUN_CORPS:
            man = next(c for c in data["marshal_pool"][court] if c["name"] == name)
            assert man["artillery"] is True and name not in data["marshals"]
        assert "Senarmont" in [c["name"] for c in data["marshal_pool"]["France"]]
        assert "Senarmont" not in [entry["name"] for entry in data["gun_corps_start"].values()]

    def test_five_gun_corps_stand_when_a_campaign_begins(self, board):
        from backend.game_logic import precedence
        board()
        world = M.world
        assert _guns_on_the_map(world) == GUN_NAMES
        others = max(precedence.seat_of(world, m) for m in world.marshals.values() if m.name not in GUN_NAMES)
        seats = []
        for court, name, province, beside in GUN_CORPS:
            gun = world.marshals[name]
            assert (gun.nation, gun.location, int(gun.strength)) == (court, province, 3000)
            assert int(gun.strength) // bf.MEN_A_GUN == 30
            assert world.marshals[beside].location == province and world.marshals[beside].nation == court
            assert name not in [c.get("name") for c in world.marshal_pool.get(court, [])]
            seats.append(precedence.seat_of(world, gun))
        # seated after every authored seat, in the block's order — as men commissioned later
        assert seats == sorted(seats) and seats[0] > others
        assert [m.name for m in precedence.order_of_precedence(world, "France")][-1] == "Marmont"
        assert "Senarmont" in [c.get("name") for c in world.marshal_pool["France"]]

    def test_the_start_costs_nothing_and_changes_nothing_else(self, road):
        _client, snaps = road
        up, down = json.loads(snaps["up"]), json.loads(snaps["down"])
        differ = sorted(key for key in set(up) | set(down) if up.get(key) != down.get(key))
        # the five men, their benches — and what is drawn up from the roster (the fog's map,
        # the morning's dispatch). No gold, no manpower, no notice.
        assert differ == ["intel", "last_morning_dispatch", "marshal_pool", "marshals"]
        assert sorted(set(up["marshals"]) - set(down["marshals"])) == sorted(GUN_NAMES)
        assert all(up["marshals"][name] == down["marshals"][name] for name in down["marshals"])
        for court, name, _province, _with in GUN_CORPS:
            bench = [c["name"] for c in down["marshal_pool"][court]]
            assert name in bench and [c["name"] for c in up["marshal_pool"][court]] == [n for n in bench if n != name]

    def test_the_block_is_the_boots_alone_and_never_reaches_a_save(self, road):
        _client, snaps = road
        assert "gun_corps_start" not in snaps["up"] and "gun_corps_start" not in snaps["down"]

    def test_with_the_start_held_down_every_man_stays_on_his_bench(self, board):
        board("down")
        assert _guns_on_the_map(M.world) == []
        for court, name, _province, _with in GUN_CORPS:
            assert name in [c.get("name") for c in M.world.marshal_pool[court]]

    def test_a_saved_campaign_keeps_the_start_it_was_begun_with(self, road, monkeypatch):
        _client, snaps = road
        monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)         # the start is up ...
        with _quiet():
            old = WorldState.from_dict(json.loads(snaps["down"]))
        assert _guns_on_the_map(old) == []                              # ... and no gun corps appears in an old save
        monkeypatch.setenv("INK_IRON_GUN_CORPS", "0")
        with _quiet():
            new = WorldState.from_dict(json.loads(snaps["up"]))
        assert _guns_on_the_map(new) == GUN_NAMES

    def test_standing_them_moves_each_man_from_his_bench_to_the_roster(self, monkeypatch):
        monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
        data = self._data()
        authored = list(data["marshals"])
        bench = next(c for c in data["marshal_pool"]["France"] if c["name"] == "Marmont")
        WS.stand_the_gun_corps(data)
        assert "gun_corps_start" not in data and "_gun_corps_start_comment" not in data
        assert list(data["marshals"]) == authored + GUN_NAMES           # after every authored man
        man = data["marshals"]["Marmont"]
        assert (man["nation"], man["location"], man["strength"], man["artillery"]) == (
            "France", "Lorraine", 3000, True)
        assert "cost" not in man and bench["cost"] > 0                  # nothing is paid: the price is not his
        assert {k: man[k] for k in bench if k != "cost"} == {k: v for k, v in bench.items() if k != "cost"}
        assert "Marmont" not in [c["name"] for c in data["marshal_pool"]["France"]]
        assert "Senarmont" in [c["name"] for c in data["marshal_pool"]["France"]]

    def test_held_down_the_block_is_still_taken_off_the_data(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_GUN_CORPS", "0")
        data = self._data()
        before = (copy.deepcopy(data["marshals"]), copy.deepcopy(data["marshal_pool"]))
        WS.stand_the_gun_corps(data)
        assert "gun_corps_start" not in data and "_gun_corps_start_comment" not in data
        assert (data["marshals"], data["marshal_pool"]) == before

    def test_a_strength_written_in_the_block_is_the_corps_he_has(self, monkeypatch):
        monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
        data = self._data()
        data["gun_corps_start"]["France"]["strength"] = 4200
        WS.stand_the_gun_corps(data)
        assert data["marshals"]["Marmont"]["strength"] == 4200 and data["marshals"]["Smola"]["strength"] == 3000

    @pytest.mark.parametrize("change, path, says", [
        (lambda b: b.__setitem__("France", "Marmont"), "gun_corps_start.France", "Must be an object, got str"),
        (lambda b: b["France"].__setitem__("post", "left"), "gun_corps_start.France.post",
         "Unknown key (allowed: location, name, strength)"),
        (lambda b: b["France"].__setitem__("name", "Nobody"), "gun_corps_start.France.name",
         "'Nobody' is no man of France's marshal_pool - nobody would stand"),
        (lambda b: b["France"].__setitem__("name", "Ney"), "gun_corps_start.France.name",
         "'Ney' is on the starting roster already"),
        (lambda b: b["France"].__setitem__("name", "Mortier"), "gun_corps_start.France.name",
         "'Mortier' is not a gun corps (his bench entry has no artillery: true)"),
        (lambda b: b["France"].__setitem__("name", "Smola"), "gun_corps_start.France.name",
         "'Smola' is no man of France's marshal_pool - nobody would stand"),
        (lambda b: b["France"].pop("location"), "gun_corps_start.France.location",
         "Required: the province he stands in"),
        (lambda b: b["France"].__setitem__("strength", 0), "gun_corps_start.France.strength",
         "Must be a positive integer"),
        (lambda b: b["France"].__setitem__("strength", True), "gun_corps_start.France.strength",
         "Must be a positive integer"),
    ])
    def test_a_block_that_is_not_sound_fails_the_boot_start_up_or_down(self, monkeypatch, change, path, says):
        """A gun corps that silently does not stand is an authoring error."""
        from backend.modding.validator import gun_corps_start_problems
        data = self._data()
        change(data["gun_corps_start"])
        assert (path, says) in gun_corps_start_problems(data)
        for start in (None, "0"):
            if start is None:
                monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
            else:
                monkeypatch.setenv("INK_IRON_GUN_CORPS", start)
            with pytest.raises(ValueError, match="Invalid scenario: gun_corps_start"):
                WS.stand_the_gun_corps(copy.deepcopy(data))

    def test_the_validator_reads_the_block_too(self):
        from backend.modding.validator import gun_corps_start_problems
        data = self._data()
        data["gun_corps_start"] = ["Marmont"]
        assert gun_corps_start_problems(data) == [("gun_corps_start", "Must be an object, got list")]
        data = self._data()
        data["gun_corps_start"]["France"]["location"] = "Atlantis"
        assert gun_corps_start_problems(data) == []            # (a Europe scenario's provinces come at boot)
        assert gun_corps_start_problems(data, {"Lorraine", "Swabia", "Podolia", "Berlin", "London"}) == [
            ("gun_corps_start.France.location", "References unknown province 'Atlantis'")]
        del data["gun_corps_start"]
        assert gun_corps_start_problems(data) == []            # absent: no gun corps stands at the start
        source = (REPO / "backend" / "modding" / "validator.py").read_text(encoding="utf-8")
        assert "_validate_gun_corps_start(result, data, all_region_names)" in source


class TestTheCardAsksWhereTheGunsGo:
    """The user's answer: "I choose on the card" — the attack on Mack, with
    Marmont's guns next door in Lorraine."""

    def test_the_card_shows_his_guns_and_what_each_place_will_do(self, board):
        block = _order(board())["battle_hand"]
        assert block["state"] == "card"
        gun = _gun(block)
        assert {key: gun[key] for key in ("name", "shown", "guns", "place", "answered", "edge", "from", "hour")} == {
            "name": "Marmont", "shown": "Marmont", "guns": 30, "place": "right", "answered": True,
            "edge": "right", "from": "Lorraine", "hour": 2}
        assert gun["says"] == "Comes up in the second hour and stands behind your right."
        assert [(c["place"], c["label"]) for c in gun["choices"]] == [
            ("edge", "From next door"), ("left", "Behind the left"), ("centre", "Behind the centre"),
            ("right", "Behind the right")]
        does = {c["place"]: c["does"] for c in gun["choices"]}
        assert does["edge"] == (
            "Marmont's 30 guns stay in Lorraine and fire in on your right from the first hour. They only "
            "frighten Mack's men — about half as much as guns on the field — and add no weight to the "
            "battle. Nothing can reach them: they lose no men.")
        assert does["left"] == (
            "Marmont's 30 guns come onto the field in the second hour and stand behind your left. They fire "
            "over your men at Mack's line in front of them and at the centre, not on the far wing: they kill "
            "a little and frighten a lot, and their weight counts in the battle. His guns can silence them, "
            "and his horse can ride them down if your line there is driven off. After the battle the corps "
            "is back in Lorraine.")
        assert "in front of them and on both wings" in does["centre"]
        assert does["right"] == does["left"].replace("behind your left", "behind your right")
        # a battery holds no place in the line
        row = next(c for c in block["corps"] if c["name"] == "Marmont")
        assert row["battery"] is True and row["seat"] == bf.GUNS and row["arm"] == "artillery"
        assert all(c["battery"] is False for c in block["corps"] if c["name"] != "Marmont")
        # before the first hour the card tells nothing of the enemy's guns (FUNB2-31's law)
        assert "Smola" not in json.dumps(block)
        assert block["record"]["guns"] == {"edge": [], "told": []}
        assert list(_floats(block["record"])) == [] and list(_floats(block["guns"])) == []

    def test_each_place_he_chooses_is_the_place_the_field_lays(self, board):
        client = board()
        block = _order(client)["battle_hand"]
        for part in bf.PARTS:
            look = _answer(client, "look", card=_card_of(block, Marmont=part))["battle_hand"]
            assert _gun(look)["place"] == part
            assert _gun(look)["says"] == f"Comes up in the second hour and stands behind your {part}."
            row = _corps(look["record"], "attacker", "Marmont")
            assert (row["battery"], row["post"], row["hour"], row["next_door"]) == (1, part, 2, 1)
            assert look["record"]["guns"]["edge"] == []
        look = _answer(client, "look", card=_card_of(block, Marmont="edge"))["battle_hand"]
        gun = _gun(look)
        assert gun["place"] == "edge" and gun["says"] == "Fires in on your right from the first hour, from Lorraine."
        assert [c["place"] for c in gun["choices"]] == ["edge", "left", "centre", "right"]    # it may come up again
        assert "Marmont" not in [c["name"] for c in look["corps"]]
        assert "Marmont" not in [c["name"] for c in look["record"]["sides"]["attacker"]["corps"]]
        assert look["record"]["guns"]["edge"] == [{
            "id": "ae0", "side": "attacker", "edge": "right", "corps": "Marmont", "guns": 30,
            "from": "Lorraine", "road": "right", "nature_shown": "Careful", "answered": 1, "hour": 2}]
        look = _answer(client, "look", card=_card_of(look, Marmont="centre"))["battle_hand"]
        assert _gun(look)["place"] == "centre" and look["record"]["guns"]["edge"] == []

    def test_left_to_it_each_commander_places_the_guns_as_the_man_he_is(self, board):
        """Bold: brought up, behind the part he means to strike. Careful: kept
        next door. To the letter (and a man of no marked nature): brought up
        behind the centre."""
        assert _gun(_order(board())["battle_hand"])["place"] == "right"                     # Ney, bold
        careful = _gun(_order(board(), "Davout, attack Mack")["battle_hand"])
        assert careful["place"] == "edge" and careful["answered"] is True
        client = board()
        M.world.marshals["Ney"].personality = "literal"
        assert _gun(_order(client)["battle_hand"])["place"] == "centre"
        assert _gun(_order(board(), "Soult, attack Mack")["battle_hand"])["place"] == "centre"    # to the letter
        assert _gun(_order(board(), "Napoleon, attack Mack")["battle_hand"])["place"] == "centre"

    def test_kept_next_door_the_guns_fire_all_day_and_nothing_reaches_them(self, board, monkeypatch):
        """The user's answer: "Frighten, not kill" — no weight in the throw,
        no share of the dead, and the corps never leaves its province."""
        client = board()
        took_part = {}
        real = CombatExecutor._guns_next_door_stand_out

        def spy(ctx):
            real(ctx)
            took_part["kept"] = list(ctx.guns_next_door)
            took_part["corps"] = [p.name for p in ctx.atk_participants]

        monkeypatch.setattr(CombatExecutor, "_guns_next_door_stand_out", staticmethod(spy))
        block = _order(client)["battle_hand"]
        marmont = M.world.marshals["Marmont"]
        before = (int(marmont.strength), int(marmont.morale), marmont.location)
        tally = int(marmont.battles_won) + int(marmont.battles_lost)
        reply = _stand_to_the_end(client, _answer(client, "fight", card=_card_of(block, Marmont="edge")))
        assert not reply.get("battle_hand")
        assert took_part["kept"] == ["Marmont"] and "Marmont" not in took_part["corps"]
        field = reply["battle_diorama"]["battlefield"]
        assert "Marmont" not in [c["name"] for c in field["sides"]["attacker"]["corps"]]
        assert [(g["id"], g["corps"], g["guns"]) for g in field["guns"]["edge"]] == [("ae0", "Marmont", 30)]
        fired = [hour for hour in field["timeline"] if hour["guns"]["edge"]["ae0"]]
        assert fired and fired[0]["hour"] == 1
        assert all(["ae0", hour["guns"]["edge"]["ae0"], 0, 30] in hour["guns"]["shots"] for hour in fired)
        assert "ae0" not in field["blocks"]                    # no block of the field: nothing can reach it
        marmont = M.world.marshals["Marmont"]
        assert (int(marmont.strength), int(marmont.morale), marmont.location) == before == (3000, 100, "Lorraine")
        # it answered the call: the day is on its record, and what the call stamped on it is cleared
        assert int(marmont.battles_won) + int(marmont.battles_lost) == tally + 1
        assert not getattr(marmont, "overwatch_penalty", 0)
        assert list(_floats(field)) == []

    def test_brought_up_the_guns_fight_on_the_field_and_are_home_when_it_is_done(self, board):
        client = board()
        block = _order(client)["battle_hand"]
        reply = _stand_to_the_end(client, _answer(client, "fight", card=_card_of(block, Marmont="centre")))
        field = reply["battle_diorama"]["battlefield"]
        row = _corps(field, "attacker", "Marmont")
        assert (row["battery"], row["post"], row["guns"], row["hour"]) == (1, "centre", 30, 2)
        (guns,) = row["blocks"]
        for hour in field["timeline"]:
            assert (guns in hour["guns"]["at"]) == (hour["hour"] >= 2)       # it comes up in its hour
        assert any(shot[0] == guns for shot in field["timeline"][1]["guns"]["shots"])
        assert field["guns"]["edge"] == []
        # Smola's guns stood behind Mack's line all day: both batteries are in the day's record
        assert _corps(field, "defender", "Smola")["battery"] == 1
        marmont = M.world.marshals["Marmont"]
        assert marmont.location == "Lorraine" and int(marmont.strength) < 3000   # under fire — and home again

    def test_left_to_ney_the_guns_come_up_behind_the_part_he_means_to_strike(self, board):
        client = board()
        block = _order(client)["battle_hand"]
        assert _gun(block)["place"] == "right"
        reply = _answer(client, "leave", card=_card_of(block))
        assert not reply.get("battle_hand")
        field = reply["battle_diorama"]["battlefield"]
        assert _corps(field, "attacker", "Marmont")["post"] == "right" and field["guns"]["edge"] == []

    def test_an_enemy_gun_corps_next_door_is_named_only_if_he_sees_it(self, board, monkeypatch):
        """The fog law. Enemy guns from outside the field are drawn at his
        edge; whose they are, and how many, only where the map shows that
        corps — and its province never."""
        real = WorldState.get_visible_enemies
        for sees in (True, False):
            client = board()
            M.world.marshals["Smola"].location = "Munich"      # beside Swabia, behind Mack

            def visible(self, nation, _sees=sees):
                seen = [m for m in real(self, nation) if m.name != "Smola"]
                return seen + ([self.marshals["Smola"]] if _sees else [])

            with monkeypatch.context() as patch:
                patch.setattr(WorldState, "get_visible_enemies", visible)
                block = _order(client)["battle_hand"]
                assert "Smola" not in json.dumps(block)                           # nothing of it on the card
                stop = _answer(client, "fight", card=_card_of(block, Marmont="edge"))["battle_hand"]
            record = stop["record"]
            theirs = [g for g in record["guns"]["edge"] if g["side"] == "defender"]
            first = record["timeline"][0]["guns"]
            if sees:
                assert theirs == [{"id": "de0", "side": "defender", "edge": "own", "corps": "Smola", "guns": 30}]
                assert ["de0", "centre", 0, 30] in first["shots"] and first["under"]["centre"][0] == 30
            else:
                assert theirs == [{"id": "de0", "side": "defender", "edge": "own", "corps": "", "guns": 0}]
                assert ["de0", "centre", 0, 0] in first["shots"] and first["under"]["centre"][0] == -1
                assert "Smola" not in json.dumps(stop)
            assert "Munich" not in json.dumps(stop)

    def test_what_lets_a_gun_corps_fire_in_without_answering_the_call(self, board):
        from backend.game_logic.naval import is_sea_link
        board()
        world = M.world
        fires = CombatExecutor._fires_from_next_door
        marmont, ney, swabia = world.marshals["Marmont"], world.marshals["Ney"], world.get_region("Swabia")
        assert fires(marmont, ney, swabia, world) is True
        for attr, value in (("moved_this_turn", True), ("broken", True), ("retreated_this_turn", True),
                            ("retreat_recovery", 2), ("drilling", True), ("drilling_locked", True),
                            ("square_formation", True), ("captured_by", "Austria")):
            was = getattr(marmont, attr)
            setattr(marmont, attr, value)
            assert fires(marmont, ney, swabia, world) is False, attr
            setattr(marmont, attr, was)
        assert fires(marmont, world.marshals["Mack"], swabia, world) is False     # another court's battle
        assert fires(world.marshals["Soult"], ney, swabia, world) is False        # no gun corps
        assert fires(None, ney, swabia, world) is False and fires(marmont, None, swabia, world) is False
        # where it stands
        home = marmont.location
        for province, may in (("Swabia", False),                # in the battle itself it is a battery, not next door
                              ("White Russia", False),          # not beside the battle
                              ("Rhineland", True), ("Munich", True),
                              ("Nassau", False)):               # a peaceful court's soil (Hesse)
            marmont.location = province
            assert fires(marmont, ney, swabia, world) is may, province
        marmont.location = home
        mack = world.marshals["Mack"]
        mack.location = "Lorraine"                              # an enemy in its own province: the guns are needed there
        assert fires(marmont, ney, swabia, world) is False
        mack.location = "Swabia"
        # never across the sea
        shrapnel, moore = world.marshals["Shrapnel"], world.marshals["Moore"]
        assert is_sea_link(world, "London", "Normandy") and not is_sea_link(world, "London", "Wessex")
        assert fires(shrapnel, moore, world.get_region("Wessex"), world) is True
        assert fires(shrapnel, moore, world.get_region("Normandy"), world) is False

    def test_with_the_next_door_seam_down_the_card_offers_the_parts_alone(self, board, monkeypatch):
        _down(monkeypatch, "the_guns_fire_from_next_door")
        gun = _gun(_order(board())["battle_hand"])
        assert [c["place"] for c in gun["choices"]] == ["left", "centre", "right"] and gun["answered"] is False
        careful = _gun(_order(board(), "Davout, attack Mack")["battle_hand"])
        assert careful["place"] in bf.PARTS                     # a careful man's guns come up too

    def test_with_the_place_seam_down_the_card_asks_nothing(self, board, monkeypatch):
        _down(monkeypatch, "the_guns_place_is_chosen")
        client = board()
        block = _order(client)["battle_hand"]
        assert _gun(block)["choices"] == [] and _gun(block)["place"] == "centre"
        look = _answer(client, "look", card=_card_of(block, Marmont="edge"))["battle_hand"]
        assert _gun(look)["place"] == "centre"                  # a place sent anyway moves nothing

    def test_with_the_guns_seam_down_the_card_is_fun_b4s(self, board, monkeypatch):
        _down(monkeypatch, "the_guns_stand_back")
        block = _order(board())["battle_hand"]
        assert block["guns"] == [] and "guns" not in block["record"]
        row = next(c for c in block["corps"] if c["name"] == "Marmont")
        assert row["battery"] is False and row["seat"] != bf.GUNS


class TestTheGunsOnTheDefence:
    """The plan: "on attack and on defence, both armies". Charles falls on
    Massena at Milan as the second turn of the historical seed turns (FUN-B4's
    road); the player's gun corps stands in Milan, or next door in Piedmont."""

    def _milan(self, board, province):
        client = board("defence")
        M.world.marshals["Marmont"].location = province
        assert not _end_turn(client).get("battle_hand")         # turn 1: no battle falls on him
        block = _end_turn(client).get("battle_hand")
        assert block and block["state"] == "card" and block["in_turn"] is True
        assert (block["player_side"], block["region"], block["lead"]) == ("defender", "Milan", "Massena")
        return client, block

    def test_guns_in_the_province_choose_their_part_alone(self, board):
        client, block = self._milan(board, "Milan")
        gun = _gun(block)
        assert (gun["place"], gun["answered"], gun["hour"], gun["from"]) == ("centre", False, 0, "")
        assert gun["says"] == "Stands behind your centre."
        # his own left first: a defender's left is the field's right (FUN-B4's frame)
        assert [(c["place"], c["label"]) for c in gun["choices"]] == [
            ("right", "Behind the left"), ("centre", "Behind the centre"), ("left", "Behind the right")]
        assert gun["choices"][0]["does"] == (
            "Marmont's 30 guns stand behind your left. They fire over your men at Archduke Charles's line in "
            "front of them and at the centre, not on the far wing: they kill a little and frighten a lot, and "
            "their weight counts in the battle. His guns can silence them, and his horse can ride them down "
            "if your line there is driven off.")
        look = _answer(client, "look", block, card=_card_of(block, Marmont="right"))["battle_hand"]
        assert _gun(look)["place"] == "right" and _gun(look)["says"] == "Stands behind your left."
        # "next door" is no place for a corps that stands here: a card that says so says
        # nothing of the guns, and they stand where Massena puts them
        still = _answer(client, "look", block, card=_card_of(block, Marmont="edge"))["battle_hand"]
        assert _gun(still)["place"] == "centre" and "Marmont" in [c["name"] for c in still["corps"]]

    def test_on_the_defence_his_battery_fires_and_can_be_massed(self, board):
        client, block = self._milan(board, "Milan")
        stop = _answer(client, "fight", block, card=_card_of(block, Marmont="right"))["battle_hand"]
        assert stop["state"] == "stop" and stop["hour"] == 3
        (guns,) = _corps(stop["record"], "defender", "Marmont")["blocks"]
        for hour in stop["record"]["timeline"]:
            assert hour["guns"]["at"][guns] == ["right", bf.GUNS_FIRE, 0]
            assert hour["guns"]["shots"] == [[guns, "centre", 0, 9], [guns, "right", 0, 21]]
        assert stop["record"]["timeline"][0]["said"] == "Marmont's guns open on Archduke Charles's right."
        kind = next(k for k in stop["kinds"] if k["word"] == "guns")
        assert (kind["label"], kind["price"], kind["ok"], kind["does"]) == (
            "Mass the guns", bf.MASS_PRICE, 1, bh.MASSING_SAYS)
        parts = {p["part"]: p for p in kind["parts"]}
        assert [p["part"] for p in kind["parts"]] == ["right", "centre", "left"]         # his own left first
        assert parts["right"]["place"].startswith("Left") and parts["left"]["place"].startswith("Right")
        assert parts["right"]["label"] == "Mass the guns on Archduke Charles's right"
        assert parts["right"]["does"] == (
            "Marmont's 30 guns behind your left turn their fire on Archduke Charles's right. His men there "
            "look fresh: your guns will wear them down, not break them, before the sixth hour. The rest "
            "of his line is spared your guns' fire.")
        assert (parts["left"]["ok"], parts["left"]["why"]) == (
            0, "Your guns cannot reach that part of the field from where they stand.")
        again = _answer(client, "word", stop, word={"word": "guns", "part": "right"})["battle_hand"]
        assert again["given"] == ["You mass every gun on Archduke Charles's right."]
        assert again["points"][0] == stop["points"][0] - bf.MASS_PRICE
        after = _answer(client, "word", again, word={"word": "stand", "part": ""})["battle_hand"]
        assert after["hour"] == 6
        for hour in after["record"]["timeline"][3:6]:
            assert hour["guns"]["massed"] == {"defender": "right"}
            assert hour["guns"]["shots"] == [[guns, "right", 0, 30]]
        reply = _answer(client, "word", after, word={"word": "stand", "part": ""})
        assert reply.get("turn_ended") == 2 and not reply.get("hand_mismatch")           # the battle shown is the battle applied
        applied = reply["battle_hand_done"]["battlefield"]["timeline"]
        assert [hour["guns"]["massed"] for hour in applied] == (
            [{}] * 3 + [{"defender": "right"}] * 3 + [{}] * 2)

    def test_guns_next_door_fire_in_behind_his_line_when_he_defends(self, board):
        client, block = self._milan(board, "Piedmont")
        gun = _gun(block)
        assert (gun["answered"], gun["edge"], gun["from"], gun["hour"]) == (True, "own", "Piedmont", 6)
        assert [c["place"] for c in gun["choices"]] == ["edge", "right", "centre", "left"]
        assert gun["choices"][0]["does"].startswith(
            "Marmont's 30 guns stay in Piedmont and fire in behind your line from the first hour.")
        assert gun["choices"][1]["does"].endswith("After the battle the corps is back in Piedmont.")
        look = _answer(client, "look", block, card=_card_of(block, Marmont="edge"))["battle_hand"]
        assert _gun(look)["says"] == "Fires in behind your line from the first hour, from Piedmont."
        assert look["record"]["guns"]["edge"] == [{
            "id": "de0", "side": "defender", "edge": "own", "corps": "Marmont", "guns": 30, "from": "Piedmont",
            "road": "own", "nature_shown": "Careful", "answered": 1, "hour": 6}]
        stop = _answer(client, "fight", block, card=_card_of(block, Marmont="edge"))["battle_hand"]
        assert [hour["guns"]["shots"] for hour in stop["record"]["timeline"]] == [[["de0", "centre", 0, 30]]] * 3
        assert stop["record"]["timeline"][0]["said"] == (
            "Marmont's guns open on Archduke Charles's centre from the next province.")
        kind = next(k for k in stop["kinds"] if k["word"] == "guns")
        assert all(p["ok"] == 1 for p in kind["parts"])                                 # guns next door reach every part
        assert "Marmont's 30 guns from next door" in kind["parts"][0]["does"]
        _leave_the_rest(client, _stand_to_the_end(client, {"battle_hand": stop}))
        marmont = M.world.marshals["Marmont"]
        assert (marmont.location, int(marmont.strength), int(marmont.morale)) == ("Piedmont", 3000, 100)

    def test_guns_brought_up_late_cannot_be_massed_before_they_come(self, board):
        client, block = self._milan(board, "Piedmont")
        stop = _answer(client, "fight", block, card=_card_of(block, Marmont="left"))["battle_hand"]
        kind = next(k for k in stop["kinds"] if k["word"] == "guns")
        assert kind["ok"] == 0 and kind["why"] == "Marmont's guns have not come up yet: they come in the sixth hour."
        assert all(hour["guns"]["shots"] == [] for hour in stop["record"]["timeline"])
        after = _answer(client, "word", stop, word={"word": "stand", "part": ""})["battle_hand"]
        assert after["record"]["timeline"][5]["said"] == "Marmont's guns come up and unlimber behind Massena's right."

    def test_a_gun_corps_that_already_answered_one_call_fires_from_next_door_at_the_next(self, board):
        """Two battles at Milan in one turn: Marmont answers the first; at the
        second he fires from where he stands, and the card says he cannot be
        brought up."""
        client, block = self._milan(board, "Piedmont")
        second = _answer(client, "leave", block, card=_card_of(block))["battle_hand"]
        assert second["battle_id"] != block["battle_id"] and second["region"] == "Milan"
        gun = _gun(second)
        assert (gun["place"], gun["answered"], gun["choices"]) == ("edge", False, [])
        assert gun["says"] == ("Fires in behind your line from the first hour, from Piedmont. It did not answer "
                               "the call to this battle, so it cannot be brought up.")

    def test_an_untouched_card_left_to_the_marshal_is_still_the_marshals_day(self, board):
        """FUN-B4's promise holds with guns on the card: untouched and left to
        Massena, no hand is filed; with the guns moved, his order is."""
        client, block = self._milan(board, "Piedmont")
        _answer(client, "leave", block, card=_card_of(block))
        record = M.world._turn_hands
        filed = record["hands"][record["last_filed"]]
        assert filed["hand"] is None and filed["battle_id"] == block["battle_id"]
        client, block = self._milan(board, "Piedmont")
        _answer(client, "leave", block, card=_card_of(block, Marmont="edge"))
        record = M.world._turn_hands
        filed = record["hands"][record["last_filed"]]
        assert filed["hand"] is not None and filed["hand"]["guns"] == {"Marmont": "edge"}
        assert filed["hand"]["leave"] == 1 and filed["hand"]["final"]


# ═══════════════════════════════════════════════════════════════════════
# 13. Every corps brings guns of its own (the user's word, December 5, 2026:
#     "give all units some guns just make the main gun units do more and able
#     to bombard")
# ═══════════════════════════════════════════════════════════════════════

FRENCH = [NEY, DAVOUT, LANNES]


class TestEveryCorpsBringsGuns:
    """Every corps that is not a battery has a gun to each 2,500 men. They
    stand in its line, fire only at the enemy line in front of it, and take a
    little of its heart each hour — heart alone. The gun corps does more."""
    CORPS_GUNS = True

    def test_a_corps_has_a_gun_to_each_2500_men_and_a_battery_has_none_of_them(self):
        assert bf.CORPS_MEN_A_GUN == 2500 and bf.every_corps_brings_guns() is True
        rec = _fight(FRENCH + [MURAT, MARMONT], [MACK, SMOLA], (70000.0, 58000.0))["record"]
        for side in ("attacker", "defender"):
            for corps in rec["sides"][side]["corps"]:
                if corps.get("battery"):
                    assert "own_guns" not in corps and corps["guns"] == 30, corps["name"]
                    continue
                assert corps["own_guns"] == max(1, round(corps["men"] / 2500)), corps["name"]
        ney = _corps(rec, "attacker", "Ney")
        assert (ney["men"], ney["own_guns"]) == (24000, 10)
        assert _corps(rec, "attacker", "Murat")["own_guns"] == 5            # the horse brings its guns too
        # a gun corps has three times a big corps' guns, and more
        assert _corps(rec, "attacker", "Marmont")["guns"] >= 3 * ney["own_guns"]
        assert list(_floats(rec)) == []                                     # golden rule 2

    def test_each_block_of_its_line_carries_its_share(self):
        field = _field(FRENCH, [MACK], (55000.0, 52000.0), hours=1)
        for side in (0, 1):
            for index, row in enumerate(field.rows[side]):
                blocks = [b for b in field.blocks if b.side == side and b.corps == index]
                assert round(sum(b.own for b in blocks), 6) == row["own_guns"]
                assert all(b.own > 0 for b in blocks)
        # a battery's block carries none: its guns are the battery's own
        field = _field(FRENCH + [MARMONT], [MACK], (58000.0, 52000.0), hours=1)
        (battery,) = [b for b in field.blocks if b.at == bf.GUNS]
        assert battery.own == 0.0 and battery.guns == 30

    def test_every_field_battle_has_guns_and_they_fire_where_both_lines_stand(self):
        """A battle with no gun corps in it — the commonest battle of the game —
        shows cannon in every hour both lines stand: each side's corps guns,
        part by part. No shot of a battery, no battery, no line "under" a gun
        corps."""
        for seed in SEEDS[:5]:
            rec = _fight(FRENCH, [MACK], (55000.0, 52000.0), seed=seed)["record"]
            assert rec["guns"]["edge"] == [] and rec["guns"]["told"] == []
            assert set(rec["guns"]["line"]) == {"left", "centre", "right"}
            for part, (ours, his) in rec["guns"]["line"].items():
                assert ours > 0 and his > 0, (seed, part)
            # Ney's ten and Davout's six stand in the line; Lannes' four are held back with him
            assert sum(ours for ours, _his in rec["guns"]["line"].values()) == 16
            assert sum(his for _ours, his in rec["guns"]["line"].values()) == 16
            fired = 0
            for i, hour in enumerate(rec["timeline"]):
                guns = hour["guns"]
                assert guns["shots"] == [] and guns["at"] == {} and guns["under"] == {} and guns["massed"] == {}
                # the hour's own frame is its end: read where both lines stood as it began
                before = rec["timeline"][i - 1]["blocks"] if i else {b: [row["men"], 0, row["at"]]
                                                                     for b, row in rec["blocks"].items()}
                for part in bf.PARTS:
                    stood = [any(st[2] == part and st[1] != bf.BROKEN for b, st in before.items()
                                 if rec["blocks"][b]["side"] == side) for side in ("attacker", "defender")]
                    if all(stood) and part in guns["line"]:
                        fired += 1
                        assert len(guns["line"][part]) == 2
                    if not all(stood):
                        assert part not in guns["line"], (seed, hour["hour"], part)
            assert fired >= 3, seed

    def test_no_gun_is_told_in_an_hour_of_the_chase(self):
        """(Found by the walk.) After an army gives way the hours left are the
        chase: no gun corps fires into it, and no corps' own guns do. The last
        fought hour's corps guns were told again in each hour of the chase, and
        the screen had nobody left to fire them."""
        chased = 0
        for seed in SEEDS[:4]:
            asked = []

            def law(own, his, lift=0):
                asked.append(own)
                return len(asked) >= 3                 # Mack's army gives way in the third hour

            rec = _fight(FRENCH + [MURAT, MARMONT], [SMALL_MACK, SMOLA], (90000.0, 40000.0),
                         price=(0.8, 1.2), seed=seed, routs=(None, law))["record"]
            (gave,) = _events(rec, "give_way")
            fought = [h for h in rec["timeline"] if h["hour"] <= gave[0]]
            assert any(h["guns"]["line"] for h in fought) and any(h["guns"]["shots"] for h in fought), seed
            for hour in rec["timeline"]:
                if hour["hour"] <= gave[0]:
                    continue
                chased += 1
                guns = hour["guns"]
                assert guns["shots"] == [] and guns["line"] == {} and guns["under"] == {}, (seed, hour["hour"])
                assert any(e["t"] == "pursue" for e in hour["events"]), (seed, hour["hour"])
        assert chased >= 4, chased

    def test_they_take_heart_and_not_one_man(self, monkeypatch):
        """Heart alone: in the first hour — before any line's heart has told —
        not a man more or fewer falls for them, on the same dice. And every
        block of a line loses a point of heart an hour for each ten of the
        enemy corps' guns before it."""
        for seed in SEEDS[:4]:
            up = _fight(FRENCH, [MACK], (55000.0, 52000.0), seed=seed)["record"]
            with monkeypatch.context() as held:
                hold_down(held, FUNB5_CORPS_GUNS_DOWN)
                down = _fight(FRENCH, [MACK], (55000.0, 52000.0), seed=seed)["record"]
            assert "guns" not in down
            assert {b: st[0] for b, st in up["timeline"][0]["blocks"].items()} == {
                b: st[0] for b, st in down["timeline"][0]["blocks"].items()}, seed
        field = _field([_row("Ney", 30000, lead=True, nature="literal", morale=100)],
                       [_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100)],
                       (40000.0, 40000.0), hours=1)
        assert field.rows[0][0]["own_guns"] == 12 == field.rows[1][0]["own_guns"]
        # 30,000 men in four blocks of three guns: one on each wing, two at the centre
        assert field.timeline[0]["guns"]["line"] == {"left": [3, 3], "centre": [6, 6], "right": [3, 3]}
        # (a corps' own guns take `CORPS_GUN_FEAR` of a point for each ten: three guns, 0.15;
        # six, 0.3 — the cap, `CORPS_GUN_CAP`, not reached)
        heart = {guns: round(bf.CORPS_GUN_FEAR * guns / 10.0, 6) for guns in (3, 6)}
        assert max(heart.values()) < bf.CORPS_GUN_CAP
        assert {b.at: round(b.shelled, 6) for b in field.blocks} == {
            "left": heart[3], "centre": heart[6], "right": heart[3]}

    def test_the_heart_they_take_is_capped_and_a_gun_corps_takes_its_own_beside_it(self):
        many = _field([_row("Ney", 180000, lead=True, nature="literal", morale=100)],
                      [_row("Mack", 180000, lead=True, nature="literal", nation="Austria", morale=100)],
                      (200000.0, 200000.0), hours=1, )
        assert many.rows[0][0]["own_guns"] == 72
        # (seventy-two guns would take 0.5 x 18 / 10 = 0.9 a block's share: more than the cap)
        assert bf.CORPS_GUN_FEAR * 18 / 10 > bf.CORPS_GUN_CAP
        assert {round(b.shelled, 6) for b in many.blocks} == {bf.CORPS_GUN_CAP}
        # Marmont's thirty behind the right: 21 in front (`GUN_FEAR` for each ten an hour), 9 at the
        # centre — and the corps' own guns on every line beside that
        with_corps = _field([_row("Ney", 30000, lead=True, nature="literal", morale=100),
                             dict(MARMONT, post="right")],
                            [_row("Mack", 30000, lead=True, nature="literal", nation="Austria", morale=100)],
                            (44000.0, 40000.0), hours=1)
        heart = {b.at: round(b.shelled, 4) for b in with_corps.blocks if b.side == 1}
        own = {part: sum(b.own for b in with_corps.blocks if b.side == 0 and b.at == part) for part in bf.PARTS}
        assert all(own[part] > 0 for part in bf.PARTS)
        front = next(p for p in ("left", "right") if heart[p] > bf.GUN_FEAR * 2.0)
        far = "left" if front == "right" else "right"

        def corps_heart(part):
            return min(bf.CORPS_GUN_CAP, bf.CORPS_GUN_FEAR * own[part] / 10.0)

        assert heart[front] == round(bf.GUN_FEAR * 21 / 10.0 + corps_heart(front), 4)
        assert heart["centre"] == round(bf.GUN_FEAR * 9 / 10.0 + corps_heart("centre"), 4)
        assert heart[far] == round(corps_heart(far), 4)                     # the far wing: the corps' guns alone
        # "under" counts the GUN CORPS' guns alone — every line is under the corps' own
        under = with_corps.timeline[0]["guns"]["under"]
        assert {part: guns[1] for part, guns in under.items()} == {front: 21, "centre": 9}
        assert all(guns[0] == 0 for guns in under.values())

    def test_they_are_never_massed_and_the_button_says_so(self):
        hand = {"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}}
        # no gun corps: the word cannot be given, and it says why in plain words
        none = _field(FRENCH, [MACK], (55000.0, 52000.0), hand=hand)
        assert none.halted == 3 and not none._guns_mass(0)
        for part in bf.PARTS:
            assert none.cannot(0, "guns", part) == bf.NO_GUN_CORPS == (
                "You have no gun corps in this battle. Each corps' own guns stay with it.")
        offers = [o for o in none.record()["hand"]["offer"] if o["word"] == "guns"]
        assert [o["ok"] for o in offers] == [0, 0, 0]
        assert {o["does"] for o in offers} == {
            "A gun corps turns all its fire on one part of his line. Each corps' own guns "
            "stay with it and fire at the men in front of them."}
        assert [o["label"] for o in offers] == [f"Mass the guns on Mack's {his}" for his in ("right", "centre", "left")]
        kind = next(k for k in bh._kinds(none.record()["hand"]["offer"], {}) if k["word"] == "guns")
        assert kind["ok"] == 0 and kind["why"] == bf.NO_GUN_CORPS and kind["does"] == bh.NO_GUN_CORPS_SAYS
        # with a gun corps the word is the gun corps' — and the corps' own guns fire on as before
        hand = _massing_hand((1, "guns", "left"), (1, "stand", ""), (2, "stand", ""))
        field = _field(MASS_A, [STOUT_MACK, SMOLA], (66000.0, 58000.0), hand=hand, edge=_senarmont_next_door())
        rec = field.record()
        for hour in rec["timeline"][3:6]:
            assert hour["guns"]["massed"] == {"attacker": "left"}
            assert [shot for shot in hour["guns"]["shots"] if shot[0].startswith("a")] == [
                ["a6", "left", 0, 30], ["ae0", "left", 0, 30]]
            # the corps' own guns still fire at the line in front of them, on every part fought
            assert all(guns[0] > 0 for guns in hour["guns"]["line"].values())
            assert set(hour["guns"]["line"]) >= {"centre"}
        assert rec["timeline"][3]["said"] == "You mass your gun corps' fire on Mack's right."
        (said,) = [w for w in field.words_said if w["word"] == "guns"]
        assert said["mass"] == 1 and said["gun_corps"] == 1
        waiting = _field(MASS_A, [MACK, SMOLA], (66000.0, 58000.0), edge=_senarmont_next_door(),
                         hand={"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}})
        offer = next(o for o in waiting.record()["hand"]["offer"] if o["word"] == "guns" and o["part"] == "centre")
        # (the corps' own guns are said by the word's own help, not again on each part: December 6)
        assert offer["does"].endswith("The rest of his line is spared your gun corps' fire.")
        assert "own guns" not in offer["does"]
        kind = next(k for k in bh._kinds(waiting.record()["hand"]["offer"], {}) if k["word"] == "guns")
        assert kind["does"] == bh.MASSING_SAYS_GUN_CORPS and "each corps' own guns fire on as before" in kind["does"]

    def test_a_stop_shows_them_as_they_stand_and_the_dawn_shows_both_lines(self):
        hand = {"attacker": {"points": 3, "ask": True}, "defender": {"points": 2}}
        field = _field(FRENCH, [MACK], (55000.0, 52000.0), hand=hand)
        rec = field.record()
        now = rec["hand"]["now"]["guns"]
        assert now["at"] == {} and now["massed"] == {}
        assert now["line"] and all(len(guns) == 2 for guns in now["line"].values())
        assert set(now["line"]) <= set(bf.PARTS)
        assert set(rec["guns"]["line"]) == {"left", "centre", "right"}
        assert list(_floats(rec)) == []

    def test_a_gun_corps_that_must_fight_in_the_line_brings_every_gun_it_has(self):
        alone = _fight([_row("Massena", 36000, lead=True, nature="cautious"),
                        _row("Molitor", 12000, nature="literal")],
                       [_row("Smola", 6000, lead=True, arm="artillery", nature="cautious", **AU)],
                       (48000.0, 9000.0), price=(0.8, 1.2))["record"]
        smola = _corps(alone, "defender", "Smola")
        assert "battery" not in smola and smola["own_guns"] == 60 and smola["seat"] in bf.PARTS
        assert sum(his for _ours, his in alone["guns"]["line"].values()) == 60

    def test_a_quiet_hour_may_say_the_guns_answer_one_another(self, monkeypatch):
        """Both sides' corps guns fire in every hour both lines stand: a quiet
        hour's lines are FUN-B1's four again, "The guns answer one another."
        among them — and never "The musketry rolls along the line."."""
        field = _field(FRENCH, [MACK], (55000.0, 52000.0), hours=1)
        assert bf._quiet_hours(field) == bf._QUIET_HOURS
        assert "The guns answer one another." in bf._QUIET_HOURS
        for seed in SEEDS:
            rec = _fight(FRENCH, [MACK], (55000.0, 52000.0), seed=seed)["record"]
            assert all(hour["said"] != "The musketry rolls along the line." for hour in rec["timeline"])
        hold_down(monkeypatch, FUNB5_CORPS_GUNS_DOWN)
        field = _field(FRENCH, [MACK], (55000.0, 52000.0), hours=1)
        assert bf._quiet_hours(field)[2] == "The musketry rolls along the line."

    def test_with_the_seam_down_only_a_gun_corps_has_guns(self, monkeypatch):
        hold_down(monkeypatch, FUNB5_CORPS_GUNS_DOWN)
        rec = _fight(FRENCH + [MARMONT], [MACK], (58000.0, 52000.0))["record"]
        assert "line" not in rec["guns"] and all("own_guns" not in c for c in rec["sides"]["attacker"]["corps"])
        assert all(hour["guns"]["line"] == {} for hour in rec["timeline"])
        assert "guns" not in _fight(FRENCH, [MACK], (55000.0, 52000.0))["record"]
        # the first seam down takes every corps' guns with it (law 14: each needs the first)
        monkeypatch.undo()
        _down(monkeypatch, "the_guns_stand_back")
        assert "guns" not in _fight(FRENCH + [MARMONT], [MACK], (58000.0, 52000.0))["record"]


class TestTheCorpsGunsOnTheCard:
    """The card shows each corps' own guns; before the first hour it shows
    nothing of the enemy's."""
    CORPS_GUNS = True

    def test_each_corps_row_says_its_guns_and_the_enemys_are_struck(self, board):
        block = _order(board())["battle_hand"]
        assert block["state"] == "card"
        rows = {c["name"]: c for c in block["corps"]}
        assert rows["Marmont"]["battery"] is True and rows["Marmont"]["own_guns"] == 0
        for name, row in rows.items():
            if name != "Marmont":
                assert row["own_guns"] == max(1, round(row["men"] / 2500)), name
        line = block["record"]["guns"]["line"]
        assert line and all(guns[1] == 0 for guns in line.values())         # he attacks: the defender's are struck
        assert sum(guns[0] for guns in line.values()) > 0
        assert block["record"]["guns"]["edge"] == [] and block["record"]["guns"]["told"] == []
        assert "Smola" not in json.dumps(block)
        assert list(_floats(block["record"])) == []

    def test_the_stop_sends_both_sides_corps_guns_and_the_massing_words(self, board):
        client = board()
        block = _order(client)["battle_hand"]
        stop = _answer(client, "fight", card=_card_of(block))["battle_hand"]
        assert stop["state"] == "stop"
        for hour in stop["record"]["timeline"]:
            assert hour["guns"]["line"] and all(len(guns) == 2 for guns in hour["guns"]["line"].values())
        kind = next(k for k in stop["kinds"] if k["word"] == "guns")
        assert kind["does"] == bh.MASSING_SAYS_GUN_CORPS
        assert list(_floats(stop["record"])) == []


# ═══════════════════════════════════════════════════════════════════════
# 14. The review and the press (December 6): what each found, pinned
# ═══════════════════════════════════════════════════════════════════════

class TestTheReviewAndThePress:
    """December 6: three readers reviewed the guns on a frozen copy (the
    field, the map, the screens) and the real game was pressed for what a
    player sees. Each find kept is pinned here."""

    def test_the_mass_buttons_read_only_the_heart_the_player_can_see(self):
        """R1-2, the fog law: the buttons said "fresh", "worn" or "shaken" off
        the enemy's own morale, which the player never sees — three free looks
        at his hidden heart. A button reads what the field shows (his men lost,
        a flank, his neighbours gone, a charge, the guns) from an ordinary
        corps' dawn; his commander's own reading stays the true one."""
        field = _at_the_stop(army=MASS_A, edge=_senarmont_next_door())
        seen, true = field._heart_seen(1, "centre"), field._heart_left(1, "centre")
        assert seen == pytest.approx(true + 30.0)          # Mack's men began at 70, not the 100 a button supposes
        for row in field.rows[1]:
            row["morale"] = 100                            # a dawn nobody across the field can see ...
        assert field._heart_seen(1, "centre") == pytest.approx(seen)       # ... moves no button
        assert field._heart_left(1, "centre") == pytest.approx(seen)
        block = field._engaged(1, "centre")[0]
        block.lost += block.men0 // 5                      # what the day takes is seen
        hurt = field._heart_seen(1, "centre")
        assert hurt < seen and field._heart_left(1, "centre") == pytest.approx(hurt)
        for row in field.rows[1]:
            row["rout_at"] = 15                            # Habsburg Resolve: a gift the field names
        assert field._heart_seen(1, "centre") == pytest.approx(hurt + 10.0)

    def test_the_duel_warning_is_said_only_of_a_duel_being_fought(self):
        """R1-3: "his guns will not be answered meanwhile" was said when ours
        were not answering them anyway."""
        field = _at_the_stop(army=MASS_A, edge=_senarmont_next_door())
        smola = next(b for b in field._of(1) if b.at == bf.GUNS)
        smola.post = "left"                                # it fires on Marmont's part; Marmont fires on its
        assert field._left_unanswered(0, "right") == [("Marmont", "Smola")]
        field.massed[0] = "centre"                         # Marmont already turned on the centre: it answered nothing
        assert field._left_unanswered(0, "right") == []

    def test_a_part_his_men_cannot_be_sent_to_is_said_as_it_stands(self):
        """The press: "That part of the field is lost." stood under a part
        France had carried."""
        field = _at_the_stop(army=MASS_A, edge=_senarmont_next_door())
        for b in field._of(0):
            if b.at == "left":
                b.at = "centre"
        field.carried["left"] = 0
        assert field.cannot(0, "reserve", "left") == "That part of the field is yours: no enemy stands there."
        field.carried["left"] = 1
        assert field.cannot(0, "reserve", "left") == "That part of the field is lost."
        field.carried.pop("left")
        assert field.cannot(0, "reserve", "left") == "No line of yours stands there."

    def test_an_army_shaken_at_dawn_is_said_to_have_been(self):
        """The press: "Mack's army gave way in the first hour under its
        losses" — of 85 men lost; it came onto the field still shaken from a
        defeat two turns before, and the line gave no reason the player could
        see."""
        def why(morale):
            setup = _setup([NEY, DAVOUT, LANNES], [dict(MACK, morale=morale)], terrain="open")
            field = bf._Field(setup, (50400, 40000), (66000.0, 40000.0), (1.0, 1.0), random.Random(1),
                              (None, lambda own, his, lift=0: True))
            field.play()
            assert (field.gave_way, field.gave_way_hour) == (1, 1)
            return field.record()["why"]

        assert why(30) == "Mack's army was already shaken when the day began, and gave way in the first hour."
        assert why(70) == "Mack's army gave way in the first hour under its losses."

    def test_with_its_seam_down_the_shaken_army_is_said_as_fun_b4_said_it(self, monkeypatch):
        """SHAKEN, the press's fix of FUN-B1's words, behind its own seam: down,
        the line is FUN-B4's (the fingerprint's kept battles read again with it
        down, battle for battle)."""
        hold_down(monkeypatch, FUNB5_SEAMS_BY_ROW["SHAKEN"])
        setup = _setup([NEY, DAVOUT, LANNES], [dict(MACK, morale=30)], terrain="open")
        field = bf._Field(setup, (50400, 40000), (66000.0, 40000.0), (1.0, 1.0), random.Random(1),
                          (None, lambda own, his, lift=0: True))
        field.play()
        assert field.record()["why"] == "Mack's army gave way in the first hour under its losses."

    def test_the_forecast_counts_a_limbering_battery_from_the_hour_it_fires(self):
        """R1-5: a battery limbering at the stop fires an hour late, and the
        forecast (the button's "should bring them to breaking", a careful
        commander's sure thing) counted its guns from the first hour."""
        field = _at_the_stop(army=MASS_A, edge=_senarmont_next_door())
        assert field.halted == 3 and field._hours_massed(1) == 3
        hourly = field._massed_fear(0, "centre")
        assert field._massed_fear_over(0, "centre", 1) == hourly * 3       # nothing limbering: as it always was
        marmont = [b for b in field._of(0) if b.at == bf.GUNS]
        assert marmont and all(field._fires(b) for b in marmont)
        for b in marmont:
            b.limber = 4                                       # limbering at the stop: silent in the fourth hour
        fourth, fifth = field._massed_fear(0, "centre", hour=4), field._massed_fear(0, "centre", hour=5)
        assert fourth < fifth == hourly                         # the fourth hour: Senarmont's guns from next door alone
        late = field._massed_fear_over(0, "centre", 1)
        assert late == pytest.approx(fourth + 2 * fifth) and late < hourly * 3
        # a line between the two readings: worn to the old forecast, fresh to the true one
        heart = (late + hourly * 3) / 2 + bf.MASS_SURE
        field._heart_left = lambda side, part: heart
        assert not field._guns_can_break(0, "centre", 1)
        for b in marmont:
            b.limber = 0
        assert field._guns_can_break(0, "centre", 1)

    def test_a_battery_still_on_the_road_comes_up_where_the_card_put_it(self):
        """R1-7: the dawn post was written over the card's choice, and a
        battery still on the road came up behind the centre where the card had
        said the left — though the left was held by the hour it came."""
        short = _row("Ney", 8000, lead=True, nature="aggressive")
        attacker = [short, dict(DAVOUT, late=True), dict(MARMONT, post="left", late=True)]

        def laid():
            field = bf._Field(_setup(attacker, [SMALL_MACK], hand=BOTH), _bodies(attacker, [SMALL_MACK]),
                              (26600.0, 30000.0), (1.0, 1.0), random.Random(1), (None, None))
            row = next(r for r in field.rows[0] if r.get("battery"))
            return field, row, [b for b in field._of(0) if b.id in row["blocks"]]

        field, row, guns = laid()
        assert (row["chosen"], row["post"]) == ("left", "centre")     # at dawn his line holds the centre alone
        assert all(b.at == bf.OFF for b in guns)
        davout = next(b for b in field._of(0) if field.rows[0][b.corps]["name"] == "Davout")
        davout.at = "left"                                 # by the hour the guns come, the left is held
        field.hour = 6
        field._guns_come([(0, row)])
        assert row["post"] == "left" and {(b.at, b.post) for b in guns} == {(bf.GUNS, "left")}
        assert (field.events[-1]["part"], field.events[-1]["guns"]) == ("left", 1)
        # the left still unheld when they come: the nearest part his line holds
        field, row, guns = laid()
        field.hour = 6
        field._guns_come([(0, row)])
        assert row["post"] == "centre" and {(b.at, b.post) for b in guns} == {(bf.GUNS, "centre")}

    def test_one_gun_is_said_as_one_gun(self):
        """R1-4: a park of fewer men than one gun's crew is one gun — "Marmont's
        1 guns stay ... They only frighten ..."."""
        def card(guns):
            record = {"sides": {"attacker": {"corps": [
                {"name": "Marmont", "battery": 1, "guns": guns, "post": "centre", "next_door": 1,
                 "from": "Alsace", "edge": "own"}]}}, "guns": {"edge": []}}
            (row,) = bh._guns_on_card(record, "attacker", "Mack")
            return [c["does"] for c in row["choices"]]

        one = card(1)
        assert one[0].startswith("Marmont's one gun stays in Alsace and fires in ")
        assert "It only frightens Mack's men" in one[0] and one[0].endswith("Nothing can reach it: it loses no men.")
        assert one[1].startswith("Marmont's one gun stands behind your left. It fires over your men at Mack's line "
                                 "in front of it and at the centre, not on the far wing: it kills a little and "
                                 "frightens a lot, and its weight counts in the battle. His guns can silence it, "
                                 "and his horse can ride it down")
        assert not [line for line in one if "1 gun" in line or "They " in line or " them" in line or " their " in line]
        two = card(2)
        assert two[0].startswith("Marmont's 2 guns stay in Alsace and fire in ")
        assert "They only frighten Mack's men" in two[0] and two[0].endswith("Nothing can reach them: they lose no men.")
        assert "They fire over your men" in two[1] and "they kill a little and frighten a lot, and their weight" in two[1]


class TestTheDayEndedBeforeHeCame:
    """The press (December 6): a corps that marched to the battle and whose
    hour came after the day ended is listed on the end screen under "Did not
    come" — and Berthier said "Reinforcements from Davout bolstered Ney's
    position", the window said his forces arrived, and the book of incidents
    wrote a rescue for the man who never stood on the field."""

    def _fought(self, client, monkeypatch, march=66, ney=30000, mack=12):
        monkeypatch.setattr(CombatExecutor, "_calculate_arrival_score",
                            lambda self, corps, lead, world, rng=None: march if corps.name == "Davout" else 10)
        monkeypatch.setattr(CombatExecutor, "_arrival_threshold", lambda self, *args, **kwargs: 65)
        world = M.world
        world.get_marshal("Davout").location = "Munich"        # 66 against 65: the sixth hour
        world.get_marshal("Mack").morale = mack                # (12: his army gives way in the first hour)
        world.get_marshal("Ney").strength = ney                # ... and Ney is hard pressed: a rescue would count
        block = _order(client)["battle_hand"]
        reply = _stand_to_the_end(client, _answer(client, "leave", block))
        tableau = reply["battle_diorama"]
        record = tableau["battlefield"]
        davout = next(r for r in record["sides"]["attacker"]["corps"] if r["name"] == "Davout")
        told = reply.get("reinforcement_messages") or tableau.get("reinforcement_messages") or []
        report = reply.get("battle_report") or tableau.get("battle_report") or {}
        return world, record, davout, told, str(report.get("observation") or "")

    def test_no_surface_says_he_came_up(self, board, monkeypatch):
        from backend.game_logic import precedence
        world, record, davout, told, berthier = self._fought(board("down"), monkeypatch)
        assert record["gave_way"] == "defender" and record["ended"] < 6
        assert (davout["hour"], davout.get("off")) == (6, 1)           # the end screen: "Did not come"
        assert "Davout marched to support Ney, but the day ended before he came up." in told
        assert not [line for line in told if "Davout's forces arrived" in line]
        assert berthier and "Davout" not in berthier
        assert not [i for i in precedence.incidents(world, "Ney", "Davout") if i.get("kind") == "rescue"]
        # he did march: his province is the battle's, and the map's tally keeps him
        assert world.get_marshal("Davout").location == "Swabia"

    def test_with_its_seam_down_every_surface_says_what_fun_b4_said(self, board, monkeypatch):
        """LATE, the press's fix of FUN-B1's and FUN-B3's record, behind its own
        seam: down, nothing is marked — the window, Berthier and the book of
        incidents say he came up, as FUN-B4 said it (the road, read again with
        it down: FUN-B4's board on every turn of all three campaigns)."""
        from backend.game_logic import precedence
        hold_down(monkeypatch, FUNB5_SEAMS_BY_ROW["LATE"])
        world, record, davout, told, berthier = self._fought(board("down"), monkeypatch)
        assert (davout["hour"], davout.get("off")) == (6, 1)
        assert "Davout's forces arrived to reinforce Ney!" in told
        assert "Davout" in berthier
        assert [i for i in precedence.incidents(world, "Ney", "Davout") if i.get("kind") == "rescue"]

    def test_a_corps_that_came_up_in_time_is_said_to_have_come(self, board, monkeypatch):
        # (a good march, the second hour; Mack's men stand until the seventh)
        world, record, davout, told, berthier = self._fought(board("down"), monkeypatch, march=95, ney=60000, mack=90)
        assert davout["hour"] == 2 and not davout.get("off")
        assert "Davout's forces arrived to reinforce Ney!" in told
        assert "Davout" in berthier

    def test_the_mark_reads_a_day_fought_to_its_end_and_nothing_else(self):
        ctx = SimpleNamespace(field_setup={"fought": {"halted": 0, "record": {"sides": {
            "attacker": {"corps": [{"name": "Ney"}, {"name": "Davout", "off": 1}, {"name": "Lannes"}]},
            "defender": {"corps": [{"name": "Mack"}, {"name": "Kienmayer", "off": 1}]}}}}},
            attacker_reinforcements=[{"marshal": "Davout", "arrived": True}, {"marshal": "Lannes", "arrived": True},
                                     {"marshal": "Soult", "arrived": False}],
            defender_reinforcements=[{"marshal": "Kienmayer", "arrived": True}])
        CombatExecutor._day_ended_before_they_came(ctx)
        # (a corps that marched and never came: marked; one that came, or did not march: not)
        assert [r.get("day_ended") for r in ctx.attacker_reinforcements] == [True, None, None]
        assert [r.get("day_ended") for r in ctx.defender_reinforcements] == [True]
        ctx.field_setup["fought"]["halted"] = 3            # a look ahead stopped for a word: its hours are not run
        for row in ctx.attacker_reinforcements + ctx.defender_reinforcements:
            row.pop("day_ended", None)
        CombatExecutor._day_ended_before_they_came(ctx)
        assert not [r for r in ctx.attacker_reinforcements + ctx.defender_reinforcements if r.get("day_ended")]
