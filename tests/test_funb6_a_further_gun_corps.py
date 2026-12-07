"""Row FUN, Session FUN-B6 — "the decisive blow, the general, and Ulm"
(December 6-7, 2026): the battlefield half, and the record of what went.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §13 (the landing record; the
proposal is §12); the rules `docs/SYSTEMS_REFERENCE.md` §248; the field's law
14 as amended (`backend/game_logic/battle_field.py`). The user's question of
December 6: "is the system fun do you feel like you can have an austerlitz or
good strategic win". The plan he approved in Plan Mode that day built R1 "the
decisive blow", R2 "the general is the man" and R3 "earn Ulm", each behind its
own switch, and measured them against marks written before the data
(`tools/_funb6_measure.py`). Each missed its point or broke a guard after
tuning on dice 0-11, and the plan's own rule took it out, code and switch.
What stayed of the battlefield: A FURTHER GUN CORPS TELLS LESS — of a side's
gun corps firing in from next door at one edge, the largest counts in full and
each after it `SHARE_STEP` of the one before; the card's "From next door"
says each gun corps' own share; and the chase's hour line names the horse that
rides the beaten army down (RIDERS — FUNB6-23's sibling, a defect of FUN-B1's;
words only). The map half (only a corps of the line covers a
retreat, and every surface saying who stands in a named man's place) is
`tests/test_funb6_the_cover_of_a_retreat.py`.

The suite holds the field DOWN (`tests/conftest.py`); the tests here call the
field and the card directly (`battle_field._Field`, `fight`,
`battle_hand._guns_on_card`), so no test here reads that pin. Those files hold THIS session's
seams down and so keep proving that with them down a battle is the battle each
of those sessions built.
"""
from __future__ import annotations

import importlib
import json
import os
import random
import sys
from pathlib import Path

from backend.game_logic import battle_field as bf
from backend.models import world_state as WS
from tests._funb6_seams import (FUNB6_FIELD_SEAMS_DOWN, FUNB6_SEAM_FUNCTIONS, FUNB6_SEAMS_BY_ROW,
                                FUNB6_SEAMS_DOWN, FUNB6_TAKEN_OUT)
from tests._oct27_seams import OCT27_SEAMS_DOWN, hold_down

REPO = Path(__file__).resolve().parents[1]
SEEDS = (1, 2, 3, 5, 8, 13)
VERDICT = REPO / "tools" / "_funb6_verdict_2026_12_07.json"


def _row(name, men, lead=False, arm="infantry", nature="", morale=90, nation="France", skill=None):
    row = {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature,
           "nature_shown": "", "morale": morale, "rout_at": 25, "lead": lead,
           "sovereign": False, "late": False}
    if skill is not None:
        row["skill"] = int(skill)
    return row


AU = {"nation": "Austria", "morale": 70}
RU = {"nation": "Russia", "morale": 80}
NEY = _row("Ney", 24000, lead=True, nature="aggressive", skill=5)
SOULT = _row("Soult", 26000, lead=True, nature="literal", skill=9)
DAVOUT = _row("Davout", 15600, nature="cautious", skill=8)
LANNES = _row("Lannes", 12800, nature="aggressive", skill=7)
MURAT = _row("Murat", 9200, arm="cavalry", nature="aggressive", skill=4)
GUARD = dict(_row("Napoleon", 8000, nature="aggressive", skill=10), sovereign=True)
MARMONT = _row("Marmont", 3000, arm="artillery", nature="cautious", skill=6)
MACK = _row("Mack", 46000, lead=True, nature="literal", skill=2, **AU)
JOHN = _row("ArchdukeJohn", 18000, nature="cautious", skill=3, **AU)
SMOLA = _row("Smola", 3000, arm="artillery", nature="cautious", skill=4, **AU)
KUTUZOV = _row("Kutuzov", 40000, lead=True, nature="cautious", skill=7, **RU)
BUXHOWDEN = _row("Buxhowden", 30000, nature="literal", skill=3, **RU)
BOTH = {"attacker": {"points": 3}, "defender": {"points": 3}}
EDGE = {"attacker": [{"name": "Marmont", "nation": "France", "men": 3000, "guns": 30, "edge": "own", "seen": 1},
                     {"name": "Senarmont", "nation": "France", "men": 2400, "guns": 24, "edge": "own", "seen": 1},
                     {"name": "Eble", "nation": "France", "men": 2000, "guns": 20, "edge": "left", "seen": 1}]}


def _law(morale, rout_at, body):
    """A plain morale law of the resolver's shape (as the fingerprint tools)."""
    def rout(own, his, lift=0):
        own, his = float(own), float(his)
        if his > own * 1.5:
            return False
        loss = 400.0 * own / max(int(body), 1) + (10.0 if own > his * 1.5 else 0.0)
        return morale + lift - loss <= rout_at
    return rout


def _setup(attacker, defender, hand=None, edge=None):
    setup = {"hours": 8, "block_men": 8000, "region": "Swabia", "terrain": "plains",
             "attacker": [dict(r) for r in attacker], "defender": [dict(r) for r in defender]}
    if hand is not None:
        setup["hand"] = json.loads(json.dumps(hand))
    if edge is not None:
        setup["edge_guns"] = json.loads(json.dumps(edge))
    return setup


def _bodies(attacker, defender):
    return (sum(r["men"] for r in attacker), sum(r["men"] for r in defender))


def _routs(attacker, defender):
    bodies = _bodies(attacker, defender)
    return (_law(attacker[0]["morale"], attacker[0]["rout_at"], bodies[0]),
            _law(defender[0]["morale"], defender[0]["rout_at"], bodies[1]))


def _fight(attacker, defender, strength, seed=1, hand=None, edge=None):
    setup = _setup(attacker, defender, hand=hand, edge=edge)
    return bf.fight(setup, _bodies(attacker, defender), strength, (1.0, 1.0), rng=random.Random(seed),
                    routs=_routs(attacker, defender))


def _field(attacker, defender, strength, edge=None):
    """The field itself, laid and not yet fought — for what a record does not carry."""
    setup = _setup(attacker, defender, edge=edge)
    return bf._Field(setup, _bodies(attacker, defender), strength, (1.0, 1.0), random.Random(1), (None, None))


def _floats(obj, path="record"):
    if isinstance(obj, float):
        yield path
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield from _floats(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for i, value in enumerate(obj):
            yield from _floats(value, f"{path}[{i}]")


# ═══════════════════════════════════════════════════════════════════════
# 1. The seams, the rules that went, and the battle they leave alone
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeams:

    def test_four_rules_each_behind_its_own_function(self, monkeypatch):
        assert [row for row, _m, _n in FUNB6_SEAM_FUNCTIONS] == list(FUNB6_SEAMS_BY_ROW) == [
            "SHARE", "SCREEN", "RIDERS", "GAVEWAY"]
        for row, module, name in FUNB6_SEAM_FUNCTIONS:
            assert FUNB6_SEAMS_BY_ROW[row] == [f"{module}:{name}=False"]
            assert callable(getattr(importlib.import_module(module), name))
        # the share, the chase's words and the day's sentence ship up; the cover
        # of a retreat ships up and is read off the environment, where the suite
        # holds it down
        from backend.game_logic import combat as CB
        assert bf.a_further_gun_corps_tells_less() is True and bf.the_chase_names_its_horse() is True
        assert CB.the_day_says_who_gave_way() is True
        assert len(FUNB6_FIELD_SEAMS_DOWN) == 2 and len(FUNB6_SEAMS_DOWN) == 4
        assert os.environ.get("INK_IRON_RETREAT_COVER") == "0" and WS.only_a_corps_covers_a_retreat() is False
        monkeypatch.delenv("INK_IRON_RETREAT_COVER")
        assert WS.only_a_corps_covers_a_retreat() is True

    def test_the_rules_the_measure_missed_are_gone_code_and_switch(self):
        """The plan: "A rule that misses its point or breaks a guard after tuning
        on dice 0-11 is taken out, code and switch, and said." R1 (weight, the
        broken line, the chase), R2 (the eye) and R3 (the road home and its line)
        missed (`tools/_funb6_measure.py`'s docstring, THE OUTCOME): nothing of
        them is left — no seam, no figure, no line, no pin."""
        assert {row for row, _m, _n in FUNB6_TAKEN_OUT} == {"EYE", "WEIGHT", "LINE", "CHASE", "WAYHOME", "TOLD"}
        for _row_id, module, name in FUNB6_TAKEN_OUT:
            assert not hasattr(importlib.import_module(module), name), f"{module}.{name}"
        for figure in ("EYE_ABLE", "EYE_POOR", "EYE_LATE", "WEIGHT_NERVE", "WEIGHT_CAP", "LINE_SHOCK", "CHASE_HAUL"):
            assert not hasattr(bf, figure), figure
        from backend.game_logic import battle_hand
        assert not hasattr(battle_hand, "EYE_LINES") and not hasattr(battle_hand, "LEFT_EYE_LINES")
        sources = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in (
            "backend/commands/order_quotes.py", "backend/commands/combat_executor.py", "backend/ai/enemy_ai.py",
            "backend/models/world_state.py", "godot-client/project-sovereign/scripts/battle_hand.gd",
            "godot-client/project-sovereign/scripts/order_confirm_card.gd",
            "godot-client/project-sovereign/scripts/region_panel.gd", "tests/conftest.py")}
        for rel, text in sources.items():
            for gone in ("INK_IRON_ROAD_HOME", "INK_IRON_ROAD_TOLD", "road_line", "retreat_road_line", "eye_line"):
                assert gone not in text, f"{gone} in {rel}"

    def test_the_measure_said_so(self):
        """The verdict, read on the tree as built for R1, R2 and R3 and on the
        tree as it ships for the share and the guards of every rule."""
        record = json.loads(VERDICT.read_text(encoding="utf-8"))
        assert record["R1"]["taken_out"] is True and record["R2"]["taken_out"] is True
        assert record["R3"]["taken_out"] is True
        assert record["SHARE"]["kept"] is True
        every = record["every_as_it_ships"]
        assert every["band"] is True and every["rule1"] is True and every["rule2"] is True
        # the misses, as the records hold them
        built = record["R1"]["readings"]["as built"]
        assert built["point"]["met"] is False and built["answered"]["kept_on"] == 0
        tuned = record["R1"]["readings"]["LINE_SHOCK=80"]
        assert tuned["point"]["met"] is True and tuned["answered"]["met"] is False
        assert record["R2"]["readings"]["as built"]["a"] is False
        assert record["R3"]["readings"]["F (ALL)"]["point"] is False
        assert record["R3"]["readings"]["A (captures answered)"]["able"] is False

    def test_every_recorded_board_replays_with_them_down(self):
        assert set(FUNB6_SEAMS_DOWN) <= set(OCT27_SEAMS_DOWN)
        conftest = (REPO / "tests" / "conftest.py").read_text(encoding="utf-8")
        assert 'os.environ["INK_IRON_RETREAT_COVER"] = "0"' in conftest
        assert 'monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")' in conftest

    def test_the_files_that_pin_a_battle_as_their_session_built_it_hold_them_down(self):
        for name in ("test_funb1_the_field_fights.py", "test_funb2_the_hand_on_the_field.py",
                     "test_funb3_the_roads_to_the_field.py", "test_funb4_the_hand_on_the_defence.py",
                     "test_funb5_the_guns.py", "test_funb5_the_guns_on_the_map.py"):
            text = (REPO / "tests" / name).read_text(encoding="utf-8")
            assert "FUNB6_SEAMS_DOWN" in text, name

    def test_the_driver_records_the_cover_a_run_was_made_on(self):
        sys.path.insert(0, str(REPO / "tools"))
        import playtest_driver as DRIVER
        assert "INK_IRON_RETREAT_COVER" in DRIVER.BOARD_ENV_KEYS            # it moves who stands in a battle
        assert DRIVER.board_env_snapshot()["INK_IRON_RETREAT_COVER"] == "0"  # the suite's pin, as recorded
        assert "INK_IRON_ROAD_HOME" not in DRIVER.BOARD_ENV_KEYS

    def test_with_the_seams_down_every_recorded_fight_is_fun_b5s(self, monkeypatch):
        """The plan's first step, kept: FUN-B5's battlefield AS COMMITTED
        (87faa043) fought FUN-B5's 114 crafted battles and six more for the paths
        the session touched, on six seeds each (`tools/_funb6_fingerprint.py`);
        today's module with the battlefield seam down fights every one of them
        the same — the losses, the hours, the lines, the offers, to the last
        key."""
        sys.path.insert(0, str(REPO / "tools"))
        import _funb6_fingerprint as FP
        record = json.loads(FP.RECORD.read_text(encoding="utf-8"))
        assert record["commit"] == "87faa043" and len(record["fights"]) == 150
        hold_down(monkeypatch, FUNB6_FIELD_SEAMS_DOWN)
        now = FP.fight_all(bf)
        assert [name for name in record["fights"] if record["fights"][name] != now.get(name)] == []
        assert {name: row["battles"] for name, row in record["kept"].items()} == {
            "funb1_measure": 499, "funb2_measure": 397, "funb3_measure": 412, "funb5_final": 430}


# ═══════════════════════════════════════════════════════════════════════
# 2. A further gun corps tells less (law 14, amended)
# ═══════════════════════════════════════════════════════════════════════

class TestAFurtherGunCorpsTellsLess:

    def test_the_figure_is_the_one_the_measure_picked(self):
        """Tuned on dice 0-11 (0.5 as built and 0.35: a second gun corps next door
        still added more than the first; 0.25 the largest value tried that did
        not) and judged on dice 20-39 — for France and for the courts."""
        assert bf.SHARE_STEP == 0.25 and bf.EDGE_SHARE == 0.5
        sides = json.loads(VERDICT.read_text(encoding="utf-8"))["SHARE"]["as_it_ships"]["sides"]
        for who in ("france", "courts"):
            assert sides[who]["two_x_one"] < sides[who]["one_x_none"], who
            assert sides[who]["scored"]["met"] is True and sides[who]["chosen"]["met"] is True, who

    def test_the_largest_counts_in_full_each_after_it_less(self, monkeypatch):
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0), edge=EDGE)
        shares = {gun["name"]: gun["share"] for gun in field.edge_guns[0]}
        assert shares == {"Marmont": bf.EDGE_SHARE, "Senarmont": bf.EDGE_SHARE * bf.SHARE_STEP,
                          "Eble": bf.EDGE_SHARE}                 # alone at its edge: in full
        hold_down(monkeypatch, FUNB6_SEAMS_BY_ROW["SHARE"])
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0), edge=EDGE)
        assert {gun["share"] for gun in field.edge_guns[0]} == {bf.EDGE_SHARE}

    def test_a_third_tells_less_again_and_ties_go_by_name(self):
        third = {"name": "Drouot", "nation": "France", "men": 2400, "guns": 24, "edge": "own", "seen": 1}
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0),
                       edge={"attacker": EDGE["attacker"] + [third]})
        shares = {gun["name"]: gun["share"] for gun in field.edge_guns[0]}
        # Drouot and Senarmont both bring 24 guns: the name decides, every time
        assert shares["Marmont"] == bf.EDGE_SHARE
        assert shares["Drouot"] == bf.EDGE_SHARE * bf.SHARE_STEP
        assert shares["Senarmont"] == bf.EDGE_SHARE * bf.SHARE_STEP ** 2

    def test_the_guns_that_bear_and_the_fear_of_massed_guns_read_the_share(self, monkeypatch):
        """The fire on a part (`_guns_now_on`, which the hour's fire reads) and the
        fear of guns massed on it (`_massed_fear`) both count a further gun corps
        at its share — Marmont's 30 in full and Senarmont's 24 at a quarter of
        that: 15 + 3 on the centre they both aim at, where FUN-B5 counted 27."""
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0), edge=EDGE)
        aims = {gun["name"]: field._edge_aim(0, gun) for gun in field.edge_guns[0]}
        assert aims["Marmont"] == aims["Senarmont"] == "centre"
        up = (field._guns_now_on(0, "centre"), field._massed_fear(0, "centre"))
        assert up[0] == 30 * bf.EDGE_SHARE + 24 * bf.EDGE_SHARE * bf.SHARE_STEP == 18.0
        hold_down(monkeypatch, FUNB6_SEAMS_BY_ROW["SHARE"])
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0), edge=EDGE)
        down = (field._guns_now_on(0, "centre"), field._massed_fear(0, "centre"))
        assert down[0] == (30 + 24) * bf.EDGE_SHARE == 27.0
        assert up[1] < down[1]

    def test_nothing_of_it_reaches_the_record_but_whole_numbers(self):
        fought = _fight([NEY, DAVOUT, LANNES], [MACK, JOHN], (70000.0, 64000.0), hand=BOTH, edge=EDGE)
        assert list(_floats(fought)) == []


# ═══════════════════════════════════════════════════════════════════════
# 3. The card says each gun corps' share (golden rule 11)
# ═══════════════════════════════════════════════════════════════════════

NEXT_DOOR = [{"corps": "Marmont", "edge": "own", "guns": 30, "from": "Lorraine", "answered": 1, "hour": 2},
             {"corps": "Senarmont", "edge": "own", "guns": 24, "from": "Alsace", "answered": 1, "hour": 2}]


def _card_guns(record):
    from backend.game_logic import battle_hand as H
    return {gun["name"]: {choice["place"]: choice["does"] for choice in gun["choices"]}
            for gun in H._guns_on_card(record, "attacker", "Mack")}


def _next_door_record(rows):
    return {"sides": {"attacker": {"corps": []}},
            "guns": {"edge": [dict(row, side="attacker", id=f"ae{i}") for i, row in enumerate(rows)]}}


class TestTheCardSaysEachShare:
    """Found by the session's own sweep of what the player reads (December 7):
    the card's "From next door" said of every gun corps there that it frightens
    "about half as much as guns on the field" — with the share up a second one
    firing in from the same side frightens a quarter of that. Each button says
    its own share now, in the field's own order (most guns, then name)."""

    def test_each_says_its_own_share_as_the_field_counts_it(self):
        does = _card_guns(_next_door_record(NEXT_DOOR))
        assert does["Marmont"]["edge"] == (
            "Marmont's 30 guns stay in Lorraine and fire in behind your line from the first hour. They only "
            "frighten Mack's men — about half as much as guns on the field — and add no weight to the battle. "
            "Nothing can reach them: they lose no men. Senarmont's guns, firing in from the same side, "
            "frighten about an eighth as much as guns on the field.")
        assert does["Senarmont"]["edge"] == (
            "Senarmont's 24 guns stay in Alsace and fire in behind your line from the first hour. They only "
            "frighten Mack's men — about an eighth as much as guns on the field, since Marmont's guns already "
            "fire in from that side — and add no weight to the battle. Nothing can reach them: they lose no men.")
        from backend.game_logic.battle_hand import _part_said
        field = _field([NEY, DAVOUT], [MACK, JOHN], (60000.0, 60000.0), edge={"attacker": [
            dict(row, name=row["corps"], nation="France", men=row["guns"] * 100, seen=1) for row in NEXT_DOOR]})
        shares = {gun["name"]: gun["share"] for gun in field.edge_guns[0]}
        assert _part_said(shares["Marmont"]) == "about half as much"
        assert _part_said(shares["Senarmont"]) == "about an eighth as much"

    def test_one_alone_and_the_share_down_say_fun_b5s_words(self, monkeypatch):
        fun_b5 = ("about half as much as guns on the field — and add no weight to the battle. Nothing can "
                  "reach them: they lose no men.")
        assert _card_guns(_next_door_record(NEXT_DOOR[:1]))["Marmont"]["edge"].endswith(fun_b5)
        hold_down(monkeypatch, FUNB6_SEAMS_BY_ROW["SHARE"])
        for name, does in _card_guns(_next_door_record(NEXT_DOOR)).items():
            assert does["edge"].endswith(fun_b5), name

    def test_a_gun_corps_brought_next_door_says_the_one_it_puts_behind_it(self):
        """Senarmont next door, Marmont on the field: Marmont's "From next door"
        would put Senarmont's guns behind his, and the button says so; Senarmont,
        alone next door as the card stands, frightens at half."""
        record = _next_door_record(NEXT_DOOR[1:])
        record["sides"]["attacker"]["corps"] = [
            {"name": "Marmont", "battery": True, "post": "centre", "guns": 30, "edge": "own", "from": "Lorraine",
             "next_door": 1, "hour": 2, "men": 3000, "arm": "artillery"}]
        does = _card_guns(record)
        assert does["Marmont"]["edge"].endswith(
            "Senarmont's guns, firing in from the same side, frighten about an eighth as much as guns on the field.")
        assert "about half as much as guns on the field — and add no weight" in does["Senarmont"]["edge"]

    def test_the_rows_keep_one_order_at_every_face(self):
        """FUNB6-25 (the walk of two gun corps, December 7): the card listed the
        batteries on the field first and the gun corps next door after them, so
        a row moved when its own button was pressed — from under the player's
        hand. One order at every face now: the field's own (most guns, then name)."""
        from backend.game_logic import battle_hand as H
        both_next_door = _next_door_record(NEXT_DOOR)
        senarmont_on_the_field = _next_door_record(NEXT_DOOR[:1])
        senarmont_on_the_field["sides"]["attacker"]["corps"] = [
            {"name": "Senarmont", "battery": True, "post": "right", "guns": 24, "edge": "own", "from": "Alsace",
             "next_door": 1, "hour": 2, "men": 2400, "arm": "artillery"}]
        for record in (both_next_door, senarmont_on_the_field):
            assert [gun["name"] for gun in H._guns_on_card(record, "attacker", "Mack")] == ["Marmont", "Senarmont"]
        level = [dict(NEXT_DOOR[1], corps="Augereau", guns=30), NEXT_DOOR[0]]       # equal guns: by name
        assert [gun["name"] for gun in H._guns_on_card(_next_door_record(level), "attacker", "Mack")] == [
            "Augereau", "Marmont"]


# ═══════════════════════════════════════════════════════════════════════
# 4. The whole of it: whole numbers
# ═══════════════════════════════════════════════════════════════════════

class TestTheChaseNamesItsHorse:
    """FUNB6-23's sibling (the sweep of the session's chase line, December 7):
    FUN-B1's chase line put the army's lead's name on whatever horse rode —
    "Ney's horse rides down the beaten army" of Murat's cavalry. With RIDERS up
    it names the horse as every line names a corps; words only."""

    BESSIERES = _row("Bessieres", 6000, arm="cavalry", nature="cautious", skill=6)
    LIECHTENSTEIN = _row("Liechtenstein", 9000, arm="cavalry", nature="aggressive", skill=4, **AU)
    CASES = {"under_ney": ([NEY, DAVOUT, LANNES, MURAT], [MACK, JOHN], (90000.0, 50000.0)),
             "the_courts_too": ([NEY, DAVOUT], [MACK, JOHN, LIECHTENSTEIN], (40000.0, 90000.0)),
             "murat_leads": ([dict(MURAT, lead=True), DAVOUT], [MACK], (60000.0, 40000.0))}

    @staticmethod
    def _chase(fought):
        return [hour["said"] for hour in fought["record"]["timeline"]
                if any(e.get("t") == "pursue" and e.get("horse") for e in hour["events"])]

    def _both(self, monkeypatch, case, seed=1):
        army, foe, strength = case
        up = _fight(army, foe, strength, seed=seed, hand=BOTH)
        with monkeypatch.context() as patch:
            patch.setattr(bf, "the_chase_names_its_horse", lambda: False)
            down = _fight(army, foe, strength, seed=seed, hand=BOTH)
        return up, down

    def test_the_horse_that_rides_is_named(self, monkeypatch):
        said = {name: [self._chase(f)[0] for f in self._both(monkeypatch, case)] for name, case in self.CASES.items()}
        assert said["under_ney"] == ["Murat's horse rides down the beaten army.",
                                     "Ney's horse rides down the beaten army."]
        assert said["the_courts_too"] == ["Liechtenstein's horse rides down the beaten army.",
                                          "Mack's horse rides down the beaten army."]
        # where the horse is the lead's own, the line was right and stays so
        assert said["murat_leads"] == ["Murat's horse rides down the beaten army."] * 2

    def test_two_corps_of_horse_ride_together(self):
        fought = _fight([NEY, DAVOUT, MURAT, self.BESSIERES], [MACK, JOHN], (90000.0, 50000.0), seed=1, hand=BOTH)
        assert self._chase(fought)[0] == "Murat's horse and Bessieres's horse ride down the beaten army."

    def test_words_only(self, monkeypatch):
        """Up or down, every figure, block, event and hour of the battle is the
        same; only the chase's line differs."""
        def without_lines(fought):
            copy = json.loads(json.dumps(fought))
            for hour in copy["record"]["timeline"]:
                hour.pop("said", None)
            return copy
        for case in self.CASES.values():
            for seed in SEEDS:
                up, down = self._both(monkeypatch, case, seed=seed)
                assert without_lines(up) == without_lines(down), (case[0][0]["name"], seed)


class TestTheWholeBattle:

    def test_no_float_reaches_the_record(self):
        cases = [([NEY, DAVOUT, LANNES, MURAT, GUARD, MARMONT], [MACK, JOHN, SMOLA], (90000.0, 70000.0), None),
                 ([SOULT, DAVOUT, MURAT], [KUTUZOV, BUXHOWDEN], (60000.0, 72000.0), None),
                 ([NEY, DAVOUT, LANNES], [MACK, JOHN], (70000.0, 64000.0), EDGE)]
        for army, foe, strength, edge in cases:
            for seed in SEEDS:
                fought = _fight(army, foe, strength, seed=seed, hand=BOTH, edge=edge)
                assert list(_floats(fought)) == [], (army[0]["name"], seed)
