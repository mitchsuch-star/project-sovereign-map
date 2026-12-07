"""Row FUN, Session FUN-B5 — the guns on the MAP (December 5, 2026).

The user's question once the gun corps stood: "does the ai effectivley fight
these battles are there cheese methods or faults". Fourteen fresh campaigns
(443 battles) and the trial tool (`tools/_funb5_measure.py`) answered it, and
six map rules and one telling came of the answer — and a seventh rule on
December 6, when the real game was pressed for cheap tricks — each behind its own switch
(`tests/_funb5_seams.py`, FUNB5_MAP_SEAMS_BY_ROW):

    COVER   an attack named at a gun corps falls on the army standing with it
    FOLLOW  a gun corps is never driven off a field by itself
    HOME    guns that came to a battle from next door keep their own province
    FLOOR   a whole gun corps (3,000) is no "broken remnant under 5,000"
    PARK    a gun park holds 60 guns; a levy that does not fit is refused
    KEEP    a court never ships its gun corps, nor leaves it alone by the enemy
    ROAD    a gun corps standing alone closes no road to a beaten army

and on the battlefield (law 14 (g), `battle_field._Field.play`): an army with
no man left has left the field, and is said to be destroyed.

The suite begins every 1805 board WITHOUT the gun corps and so with every one
of these rules down (`tests/conftest.py`); the tests here raise them.
"""
from __future__ import annotations

import contextlib
import io
import json
import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.ai import enemy_ai as AI
from backend.commands import combat_executor as CE
from backend.commands import parse_preview as PP
from backend.commands.parser import CommandParser
from backend.notifications import FORCED_RETREAT_ORDER_VOIDED
from backend.game_logic import battle_field as bf
from backend.game_logic import naval
from backend.game_logic import own_order
from backend.models import world_state as WS
from backend.models.marshal import StrategicOrder
from backend.models.world_state import WorldState
from tests._funb5_seams import (FUNB5_MAP_SEAM_FUNCTIONS, FUNB5_MAP_SEAMS_BY_ROW, FUNB5_MAP_SEAMS_DOWN,
                                FUNB5_SEAMS_BY_ROW)
from tests._oct27_seams import OCT27_SEAMS_DOWN


@pytest.fixture(autouse=True)
def _fun_b5s_own_map(monkeypatch):
    """Row FUN, FUN-B6 (December 6-7, 2026). This file pins the gun corps on
    the map AS FUN-B5 BUILT IT.
    FUN-B6's seams (December 6-7, 2026 — of the decisive blow, the general
    and Ulm only the gun corps' share and the cover of a retreat stayed; the
    rest was measured, missed its marks and was taken out) are held down here
    too: their own promises are read in `tests/test_funb6_a_further_gun_corps.py`
    and `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    from tests._oct27_seams import hold_down
    hold_down(monkeypatch, FUNB6_SEAMS_DOWN)


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app with the gun corps standing
    (the rolled seed): the client and the opening board's snapshot."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START", "INK_IRON_GUN_CORPS"):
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
    """A fresh copy of the opening board (the field up, the map's gun rules
    up, the dice set): `(client, world)`. The suite pins the start's switch
    down for every test (`conftest._no_gun_corps_at_the_start`), and the six
    map rules fall with it — so it is raised here."""
    monkeypatch.setenv("INK_IRON_FIELD", "1")
    monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
    client, snap = road
    with _quiet():
        M._set_active_world(WorldState.from_dict(json.loads(snap)))
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    random.seed(1805)
    return client, M.world


def _down(monkeypatch, name):
    assert callable(getattr(WS, name)), name
    monkeypatch.setattr(WS, name, lambda: False)


def _combat():
    return M.executor._combat


def _order(client, line):
    with _quiet():
        return client.post("/command", json={"command": line, "typed": True}).json()


def _an_austrian_line_corps(world, but=("Mack",)):
    """An Austrian corps that is no gun corps and not `but` — moved by the tests."""
    return next(m for m in sorted(world.marshals.values(), key=lambda m: m.name)
                if m.nation == "Austria" and not getattr(m, "artillery", False)
                and m.name not in but and m.strength > 0)


class _Dice:
    """A battle stream that always rolls `value`."""

    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value

    def randint(self, low, high):
        return low

    def uniform(self, low, high):
        return low


# ═══════════════════════════════════════════════════════════════════════
# 1. The switches
# ═══════════════════════════════════════════════════════════════════════

class TestTheSwitches:

    def test_seven_map_rules_each_behind_its_own_function(self, monkeypatch):
        assert list(FUNB5_MAP_SEAMS_BY_ROW) == ["COVER", "FOLLOW", "HOME", "FLOOR", "PARK", "KEEP", "ROAD"]
        monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
        names = [name for _row, _module, name in FUNB5_MAP_SEAM_FUNCTIONS]
        assert len(names) == len(set(names)) == 7
        for row, module, name in FUNB5_MAP_SEAM_FUNCTIONS:
            assert module == "backend.models.world_state", row
            assert getattr(WS, name)() is True, name
        for name in names:                       # each is held down alone
            with monkeypatch.context() as held:
                held.setattr(WS, name, lambda: False)
                assert [getattr(WS, other)() for other in names] == [other != name for other in names]

    def test_they_fall_with_the_start_so_every_older_board_plays_without_them(self, monkeypatch):
        """The suite's pin (`INK_IRON_GUN_CORPS=0`) and a tool's
        `--seam …the_gun_corps_stand=False` both hold all seven down."""
        names = [name for _row, _module, name in FUNB5_MAP_SEAM_FUNCTIONS]
        monkeypatch.setenv("INK_IRON_GUN_CORPS", "0")
        assert not any(getattr(WS, name)() for name in names)
        monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
        assert all(getattr(WS, name)() for name in names)
        monkeypatch.setattr(WS, "the_gun_corps_stand", lambda: False)
        assert not any(getattr(WS, name)() for name in names)

    def test_they_are_registered_apart_from_the_ten_the_road_was_proved_with(self):
        assert not set(FUNB5_MAP_SEAMS_BY_ROW) & set(FUNB5_SEAMS_BY_ROW)
        assert len(FUNB5_MAP_SEAMS_DOWN) == 7
        assert set(FUNB5_MAP_SEAMS_DOWN) <= set(OCT27_SEAMS_DOWN)

    def test_the_suite_itself_runs_with_them_down(self):
        assert not any(getattr(WS, name)() for _row, _module, name in FUNB5_MAP_SEAM_FUNCTIONS)


# ═══════════════════════════════════════════════════════════════════════
# 2. COVER: the attack falls on the army standing with the guns
# ═══════════════════════════════════════════════════════════════════════

class TestTheLineCoversItsGuns:

    def test_an_attack_named_at_the_guns_is_answered_by_the_line(self, board):
        _client, world = board
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        assert smola.location == mack.location == "Swabia" and smola.artillery
        assert CE.covering_ally(world, smola) is mack
        assert CE.answering_defender(world, smola) is mack
        assert AI.priced_defender(world, smola) is mack       # the courts' own odds read the same man

    def test_a_target_that_is_no_gun_corps_is_covered_only_as_it_always_was(self, board):
        _client, world = board
        mack = world.marshals["Mack"]
        assert CE.covering_ally(world, mack) is None
        assert CE.answering_defender(world, mack) is mack

    def test_guns_with_no_line_beside_them_answer_for_themselves(self, board):
        _client, world = board
        smola = world.marshals["Smola"]
        for m in world.marshals.values():
            if m.nation == "Austria" and m.location == "Swabia" and m.name != "Smola":
                m.location = "Vienna"
        assert CE.line_beside_the_guns(world, smola) == []
        assert CE.covering_ally(world, smola) is None
        assert CE.answering_defender(world, smola) is smola

    def test_the_line_is_any_corps_of_its_nation_there_that_is_no_gun_corps(self, board):
        _client, world = board
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        other = _an_austrian_line_corps(world)
        other.location = "Swabia"
        other.strength = mack.strength - 1000
        assert {m.name for m in CE.line_beside_the_guns(world, smola)} == {"Mack", other.name}
        assert CE.covering_ally(world, smola) is mack                      # the strongest
        ney = world.marshals["Ney"]                                        # an enemy standing there is no line
        ney.location = "Swabia"
        assert ney not in CE.line_beside_the_guns(world, smola)
        mack.broken = True                                                 # a broken corps is no line
        assert CE.covering_ally(world, smola) is other
        other.captured_by = "France"
        assert CE.covering_ally(world, smola) is None

    def test_a_corps_that_was_not_driven_back_today_covers_before_one_that_was(self, board):
        _client, world = board
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        other = _an_austrian_line_corps(world)
        other.location, other.strength = "Swabia", 9000
        mack.retreated_this_turn = True
        assert CE.covering_ally(world, smola) is other
        other.retreated_this_turn = True            # a beaten army's guns are no softer than the army
        assert CE.covering_ally(world, smola) is mack

    def test_guns_driven_back_today_are_still_covered_by_the_old_rule_first(self, board):
        _client, world = board
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        smola.retreated_this_turn = True
        assert CE.covering_ally(world, smola) is mack

    def test_with_the_seam_down_the_guns_are_a_target_like_any_other(self, board, monkeypatch):
        _client, world = board
        smola = world.marshals["Smola"]
        _down(monkeypatch, "the_line_covers_its_guns")
        assert CE.line_before_the_guns(world, smola) is None
        assert CE.covering_ally(world, smola) is None
        assert CE.answering_defender(world, smola) is smola

    def test_the_real_attack_is_fought_against_the_line_and_says_so(self, board):
        client, world = board
        reply = _order(client, "Ney, attack Smola")
        block = reply.get("battle_hand")
        assert block, reply.get("message")
        with _quiet():
            reply = client.post("/battle_hand", json={"action": "leave", "battle_id": block["battle_id"]}).json()
        for _ in range(8):                           # (stand at every stop the day still has)
            again = reply.get("battle_hand")
            if not again or again.get("battle_id") != block["battle_id"]:
                break
            with _quiet():
                reply = client.post("/battle_hand", json={"action": "word", "battle_id": again["battle_id"],
                                                          "word": {"word": "stand", "part": ""}}).json()
        told = json.dumps(reply, default=str)
        assert "Smola's guns stand behind Mack's line: the attack falls on Mack." in told
        fought = [e for e in world.event_log if e.get("type") == "battle"] if hasattr(world, "event_log") else []
        assert all("Smola" != e.get("defender") for e in fought)

    def test_a_salvo_named_at_the_guns_falls_on_the_line(self, board):
        """The review (R2-1): a bombardment took the road around the rule — the
        shells fell on the gun corps itself while the army stood beside it."""
        client, world = board
        marmont, smola, mack = world.marshals["Marmont"], world.marshals["Smola"], world.marshals["Mack"]
        marmont.location = "Franche-Comte"                  # one province from Swabia
        men = mack.strength
        reply = _order(client, "Marmont, bombard Smola")
        said = str(reply.get("message") or "")
        assert reply.get("success"), said
        assert "Smola's guns stand behind Mack's line: the salvo falls on Mack." in said
        assert "BOMBARDMENT: Marmont \u2192 Mack" in said and mack.strength < men

    def test_with_the_seam_down_the_salvo_falls_on_the_guns(self, board, monkeypatch):
        client, world = board
        world.marshals["Marmont"].location = "Franche-Comte"
        _down(monkeypatch, "the_line_covers_its_guns")
        said = str(_order(client, "Marmont, bombard Smola").get("message") or "")
        assert "BOMBARDMENT: Marmont \u2192 Smola" in said and "the salvo falls on" not in said

    def test_stray_shells_find_the_guns_behind_the_line_by_their_own_men(self, board, monkeypatch):
        """Found while testing R2-1 (December 6): a salvo on Mack (52,000) took
        750 of the 3,000 men of Smola's gun corps beside him — a stray hit was a
        share of the TARGET's raw damage, whatever the corps it fell on."""
        _client, world = board
        marmont, smola, mack = world.marshals["Marmont"], world.marshals["Smola"], world.marshals["Mack"]
        marmont.location = "Franche-Comte"
        snap = {m.name: (m.strength, m.morale) for m in world.marshals.values()}

        def salvo():
            for m in world.marshals.values():
                m.strength, m.morale = snap[m.name]
            marmont.bombardments_this_turn = 0
            mack_men = mack.strength
            with _quiet():
                result = _combat()._execute_bombardment(marmont, mack, world, {"world": world}, rng=_Dice(0.0))
            assert result["success"], result.get("message")
            hit = {row["name"]: row["casualties"] for row in result["bombardment_result"]["collateral"]}
            return mack_men, hit

        mack_men, covered = salvo()                 # (the dice: every stray shell falls, at its least)
        with monkeypatch.context() as held:
            held.setattr(WS, "the_line_covers_its_guns", lambda: False)
            _men, bare = salvo()
        assert bare["Smola"] > 600                                          # a fifth of the guns, and more
        assert covered["Smola"] == pytest.approx(bare["Smola"] * snap["Smola"][0] / mack_men, abs=2)
        assert {name: men for name, men in covered.items() if name != "Smola"} == {
            name: men for name, men in bare.items() if name != "Smola"}      # every corps of the line as before

    def test_a_remnant_is_no_line_to_cover_the_guns(self, board):
        """The review (R2-2): fifty men left beside the guns took every attack
        on them and lost it, and the guns stood untouched. A line is a corps
        that counts (WS-R7's floor, 1,000 men)."""
        _client, world = board
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        for m in world.marshals.values():
            if m.nation == "Austria" and m.location == "Swabia" and m.name not in ("Mack", "Smola"):
                m.location = "Vienna"
        mack.strength = 999
        assert CE.line_beside_the_guns(world, smola) == []
        assert CE.covering_ally(world, smola) is None and CE.answering_defender(world, smola) is smola
        mack.strength = 1000
        assert CE.covering_ally(world, smola) is mack


# ═══════════════════════════════════════════════════════════════════════
# 3. FOLLOW and HOME: the guns go where their line goes
# ═══════════════════════════════════════════════════════════════════════

def _ctx(world, attacker, defender, atk, dfn, battle="Swabia", atk_won=True, def_won=False):
    return SimpleNamespace(world=world, marshal=attacker, enemy_marshal=defender,
                           atk_participants=list(atk), def_participants=list(dfn),
                           atk_won=atk_won, def_won=def_won, battle_region_name=battle,
                           is_coordinated_battle=True, forced_retreat_msg="")


def _hold(marshal, region):
    return StrategicOrder(command_type="HOLD", target=region, target_type="region", started_turn=1,
                          original_command=f"{marshal.name}, hold {region}", issued_turn=1)


class TestTheGunsGoWithTheirLine:

    def _beaten(self, board):
        """Mack driven from Swabia to Munich; Smola still stands in Swabia."""
        _client, world = board
        ney, mack, smola = world.marshals["Ney"], world.marshals["Mack"], world.marshals["Smola"]
        for m in world.marshals.values():           # no other Austrian corps in Swabia
            if m.nation == "Austria" and m.location == "Swabia" and m.name not in ("Mack", "Smola"):
                m.location = "Vienna"
        mack.location, mack.retreated_this_turn = "Munich", True
        return world, ney, mack, smola, {"Ney": "Rhineland", "Mack": "Swabia"}

    def test_when_the_lead_is_driven_off_his_guns_go_with_him(self, board):
        world, ney, mack, smola, stood = self._beaten(board)
        men = smola.strength
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {})
        assert smola.location == "Munich"
        assert smola.retreated_this_turn and smola.moved_this_turn
        assert smola.strength == men and not smola.captured_by       # a march, not a rout: no man lost, no fate
        assert "guns limber up and go with the army" in said and said.startswith("\n")
        assert any(e.get("type") == "retreat" and e.get("marshal") == "Smola" and e.get("to") == "Munich"
                   and not e.get("forced") for e in world.event_log)

    def test_guns_that_were_no_corps_of_the_battle_go_too(self, board):
        """Driven back earlier today, a gun corps takes no part in the next
        battle in its province — and is not left behind by it either."""
        world, ney, mack, smola, stood = self._beaten(board)
        with _quiet():
            _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack]), stood, {})
        assert smola.location == "Munich"

    def test_while_a_corps_of_its_line_still_stands_there_the_guns_stay(self, board):
        world, ney, mack, smola, stood = self._beaten(board)
        other = _an_austrian_line_corps(world)
        other.location = "Swabia"
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {})
        assert smola.location == "Swabia" and said == ""

    def test_the_side_that_won_moves_no_gun(self, board):
        world, ney, mack, smola, stood = self._beaten(board)
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(
                _ctx(world, ney, mack, [ney], [mack, smola], atk_won=False, def_won=True), stood, {})
        assert smola.location == "Swabia" and said == ""

    def test_left_alone_with_its_lead_gone_from_the_board_it_is_driven_off_as_any_corps(self, board, monkeypatch):
        world, ney, mack, smola, stood = self._beaten(board)
        mack.location, mack.retreated_this_turn, mack.strength = "Swabia", False, 0     # the lead was destroyed
        smola.morale = 5
        seen = []
        monkeypatch.setattr(type(_combat()), "_apply_forced_retreat_or_break",
                            lambda self, marshal, enemy, world, **kw: seen.append((marshal.name, enemy.name)) or "x")
        monkeypatch.setattr(type(_combat()), "_tell_orders_taken", lambda self, world: "")
        said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {})
        assert seen == [("Smola", "Ney")] and said == "\nx"
        smola.morale, seen[:] = 90, []              # ...and stands where its heart holds
        assert _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {}) == ""
        assert seen == []

    def _lead_gone(self, board):
        """The fresh campaigns' case (December 6: Tyrol, turn 3): the lead is
        destroyed where he stood, a second corps of the line fought beside him
        and was driven to Munich, and the guns stand on the field."""
        world, ney, mack, smola, stood = self._beaten(board)
        mack.location, mack.retreated_this_turn, mack.strength = "Swabia", False, 0
        other = _an_austrian_line_corps(world)
        other.location, other.retreated_this_turn = "Munich", True
        smola.morale = 90
        return world, ney, mack, smola, other, stood

    def test_with_its_lead_gone_the_guns_go_with_the_corps_of_the_line_that_was_driven_off(self, board):
        world, ney, mack, smola, other, stood = self._lead_gone(board)
        men = smola.strength
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, other]), stood, {})
        assert smola.location == "Munich" and smola.retreated_this_turn and smola.moved_this_turn
        assert smola.strength == men and not smola.captured_by       # the same march: no man lost, no fate
        assert "Smola's guns limber up and go with the army" in said

    def test_they_go_with_the_strongest_of_the_corps_driven_off(self, board):
        world, ney, mack, smola, other, stood = self._lead_gone(board)
        second = _an_austrian_line_corps(world, but=("Mack", other.name))
        second.location, second.retreated_this_turn = "Tyrol", True
        second.strength, other.strength = 30000, 12000
        with _quiet():
            _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, other, second]), stood, {})
        assert smola.location == "Tyrol"

    def test_a_corps_that_is_broken_taken_or_was_not_driven_is_no_line_to_go_with(self, board, monkeypatch):
        world, ney, mack, smola, other, stood = self._lead_gone(board)
        monkeypatch.setattr(type(_combat()), "_apply_forced_retreat_or_break",
                            lambda self, marshal, enemy, world, **kw: "x")
        monkeypatch.setattr(type(_combat()), "_tell_orders_taken", lambda self, world: "")
        for spoil in ({"broken": True}, {"captured_by": "France"}, {"retreated_this_turn": False}, {"strength": 0}):
            saved = {key: getattr(other, key) for key in spoil}
            for key, value in spoil.items():
                setattr(other, key, value)
            said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, other]), stood, {})
            assert smola.location == "Swabia" and said == "", spoil       # its heart holds: it stands
            for key, value in saved.items():
                setattr(other, key, value)

    def test_a_corps_that_was_no_part_of_the_battle_is_not_followed(self, board):
        """A corps driven off in an EARLIER battle today is not this battle's
        line: the guns are not sent after it by a battle it did not fight."""
        world, ney, mack, smola, other, stood = self._lead_gone(board)
        said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack]), stood, {})
        assert smola.location == "Swabia" and said == ""

    def test_the_rout_loop_leaves_the_guns_to_that_rule(self, board):
        world, ney, mack, smola, _stood = self._beaten(board)
        ctx = _ctx(world, ney, mack, [ney], [mack, smola])
        assert _combat()._guns_wait_on_their_line(ctx, smola) is True          # on the field: FOLLOW settles it
        assert _combat()._guns_wait_on_their_line(ctx, mack) is False          # a line corps: the old loop
        marmont = world.marshals["Marmont"]                                    # next door, in its own province
        assert marmont.location == "Lorraine"
        ctx = _ctx(world, ney, mack, [ney, marmont], [mack])
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is True        # HOME: it keeps its ground

    def test_guns_beside_a_lead_who_attacked_from_next_door_wait_on_him(self, board):
        world, ney, mack, _smola, _stood = self._beaten(board)
        marmont = world.marshals["Marmont"]
        marmont.location = ney.location                                        # the lead's own province
        ctx = _ctx(world, ney, mack, [ney, marmont], [mack], atk_won=False)
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is True
        ney_from = ney.location
        ney.location, ney.retreated_this_turn = "Lorraine", True               # Ney driven back from his province
        for m in world.marshals.values():                                      # ...and none of the line left there
            if m.nation == "France" and m.location == ney_from and not getattr(m, "artillery", False):
                m.location = "Paris"
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(ctx, {"Ney": ney_from, "Mack": "Swabia"}, {})
        assert marmont.location == "Lorraine" and "Marmont's guns limber up and go with the army" in said

    def test_the_march_is_a_beaten_armys_out_of_its_works_its_order_broken(self, board):
        """The review (R2-3): a gun corps that followed its beaten army kept its
        works, its drill and its order — and a hold on the province it left
        walked it back there alone the next turn."""
        world, ney, mack, smola, stood = self._beaten(board)
        smola.fortified, smola.defense_bonus, smola.turns_fortified = True, 2, 3
        smola.drilling, smola.shock_bonus = True, 2
        smola.strategic_order = _hold(smola, "Swabia")
        smola.holding_position, smola.hold_region = True, "Swabia"
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {})
        assert smola.location == "Munich"
        assert (smola.fortified, smola.defense_bonus, smola.turns_fortified) == (False, 0, 0)
        assert (smola.drilling, smola.shock_bonus) == (False, 0)
        assert smola.strategic_order is None and not smola.holding_position and smola.hold_region == ""
        assert "order is cancelled" not in said                  # the enemy's order: nothing is told

    def test_the_players_guns_say_their_order_is_broken(self, board):
        world, ney, mack, _smola, _stood = self._beaten(board)
        marmont = world.marshals["Marmont"]
        ney_from = ney.location
        marmont.location = ney_from
        marmont.strategic_order = _hold(marmont, ney_from)
        ctx = _ctx(world, ney, mack, [ney, marmont], [mack], atk_won=False)
        ney.location, ney.retreated_this_turn = "Lorraine", True
        for m in world.marshals.values():
            if m.nation == "France" and m.location == ney_from and not getattr(m, "artillery", False):
                m.location = "Paris"
        with _quiet():
            said = _combat()._the_guns_go_with_their_line(ctx, {"Ney": ney_from, "Mack": "Swabia"}, {})
        assert marmont.location == "Lorraine" and marmont.strategic_order is None
        assert "Marmont's guns limber up and go with the army to Lorraine. Marmont's HOLD order is cancelled." in said
        told = [n for n in world.notifications.get_pending() if n.get("type") == FORCED_RETREAT_ORDER_VOIDED]
        assert [n["details"]["marshal"] for n in told] == ["Marmont"]

    def test_a_man_on_his_own_keeps_his_task_on_the_march(self, board, monkeypatch):
        world, ney, mack, smola, stood = self._beaten(board)
        order = smola.strategic_order = _hold(smola, "Swabia")
        smola.fortified = True
        seen = []
        monkeypatch.setattr(own_order, "keeps_task", lambda m: m.name == "Smola")
        monkeypatch.setattr(own_order, "after_retreat", lambda w, m: seen.append(m.name))
        with _quiet():
            _combat()._the_guns_go_with_their_line(_ctx(world, ney, mack, [ney], [mack, smola]), stood, {})
        assert smola.location == "Munich" and smola.strategic_order is order and seen == ["Smola"]
        assert not smola.fortified                                # his works are left all the same

    def test_guns_beside_a_lead_read_where_he_stood_before_his_own_retreat(self, board, monkeypatch):
        """The review (R2-4): the rout loop runs after the lead's own retreat
        has moved him — with one of the two seams held down alone, guns that
        stood beside him fell into the other rule."""
        world, ney, mack, _smola, _stood = self._beaten(board)
        marmont = world.marshals["Marmont"]
        ney_from = ney.location
        marmont.location = ney_from
        ctx = _ctx(world, ney, mack, [ney, marmont], [mack], atk_won=False)
        ney.location, ney.retreated_this_turn = "Lorraine", True        # his own retreat has moved him
        _down(monkeypatch, "guns_next_door_keep_their_ground")
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is False  # read where he stands now
        ctx._guns_stood = {"Ney": ney_from, "Mack": "Swabia"}            # stage 16 keeps where he stood
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is True   # FOLLOW settles them

    def test_with_the_seams_down_the_guns_are_routed_as_any_corps_of_the_battle(self, board, monkeypatch):
        world, ney, mack, smola, stood = self._beaten(board)
        marmont = world.marshals["Marmont"]
        _down(monkeypatch, "the_guns_go_with_their_line")
        ctx = _ctx(world, ney, mack, [ney, marmont], [mack, smola])
        assert _combat()._guns_wait_on_their_line(ctx, smola) is False
        assert _combat()._the_guns_go_with_their_line(ctx, stood, {}) == "" and smola.location == "Swabia"
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is True        # HOME still stands by itself
        _down(monkeypatch, "guns_next_door_keep_their_ground")
        assert _combat()._guns_wait_on_their_line(ctx, marmont) is False


# ═══════════════════════════════════════════════════════════════════════
# 4. FLOOR: a whole gun corps is no broken remnant
# ═══════════════════════════════════════════════════════════════════════

class TestAGunCorpsIsNoRemnant:

    def _cornered(self, board):
        """Smola on Austria's own ground (Vienna), Ney in the next province: a
        road home lies open, so nothing but his corps' SIZE can call the fate
        down. (Where he boots, on Bavaria's soil, his one road is at-war
        ground — the fate's other trigger, and the base game's own.)"""
        _client, world = board
        smola, ney = world.marshals["Smola"], world.marshals["Ney"]
        smola.location = "Vienna"
        ney.location = sorted(world.get_region("Vienna").adjacent_regions)[0]
        with _quiet():
            road = world.get_safe_retreat_destination("Smola", ney.location)
        assert road and world.get_region(road).controller == "Austria", road
        assert smola.strength == 3000 < CE.CombatExecutor.MARSHAL_FATE_STRENGTH_FLOOR
        return world, smola, ney

    def test_driven_back_whole_it_takes_the_road_and_meets_no_fate(self, board):
        world, smola, ney = self._cornered(board)
        with _quiet():
            assert _combat()._check_marshal_fate(smola, ney, world, rng=_Dice(0.99)) is None
        assert not smola.captured_by and smola.strength == 3000

    def test_under_half_its_batch_it_is_a_remnant_like_any_other(self, board):
        world, smola, ney = self._cornered(board)
        smola.strength = WS.GUN_CORPS_REMNANT_MEN - 1
        with _quiet():
            said = _combat()._check_marshal_fate(smola, ney, world, rng=_Dice(0.99))
        assert said and smola.captured_by == "France"

    def test_a_line_corps_keeps_the_old_floor(self, board):
        world, _smola, ney = self._cornered(board)
        other = _an_austrian_line_corps(world)
        other.location, other.strength, other.personality = "Vienna", 3000, "cautious"
        with _quiet():
            said = _combat()._check_marshal_fate(other, ney, world, rng=_Dice(0.99))
        assert said and other.captured_by == "France"

    def test_with_the_seam_down_a_gun_corps_of_3000_is_taken_on_a_bad_roll(self, board, monkeypatch):
        world, smola, ney = self._cornered(board)
        _down(monkeypatch, "a_gun_corps_is_no_remnant")
        with _quiet():
            said = _combat()._check_marshal_fate(smola, ney, world, rng=_Dice(0.99))
        assert said and smola.captured_by == "France"


# ═══════════════════════════════════════════════════════════════════════
# 4b. ROAD: a gun corps standing alone closes no road (December 6, 2026)
# ═══════════════════════════════════════════════════════════════════════

class TestALoneGunCorpsClosesNoRoad:
    """The real game, pressed for cheap tricks (`tools/_funb5_austerlitz.py
    --cork`): Marmont's 3,000 guns marched alone onto Mack's one road took his
    52,000 whole on their first defeat, 7 openings of 7, and nobody fell on the
    cork. Guns with no line to stand behind hold no ground."""

    def _corked(self, board, with_him=()):
        """The opening: Mack at Swabia, French corps on every road but Munich
        (Nassau is a neutral court's and closed). Marmont's guns — and
        `with_him` — are put on Munich."""
        _client, world = board
        assert world.marshals["Mack"].location == "Swabia"
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") == "Munich"
        for name in ("Marmont",) + tuple(with_him):
            world.marshals[name].location = "Munich"
        world._marshal_index_dirty = True
        return world, world.marshals["Mack"], world.marshals["Soult"]

    def test_guns_alone_on_his_last_road_do_not_close_it(self, board):
        world, _mack, _soult = self._corked(board)
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") == "Munich"

    def test_a_corps_of_the_line_beside_the_guns_closes_it(self, board):
        world, _mack, _soult = self._corked(board, with_him=("Bernadotte",))
        assert any(m.location == "Franconia" and m.strength > 0 for m in world.marshals.values()
                   if m.nation in ("France", "Bavaria"))          # (the road he left is still held)
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") is None

    def test_the_guns_turn_him_from_no_road_he_goes_where_he_would_with_nobody_there(self, board):
        """The rule's first form kept the gun-held province as his LAST road:
        with another road open he then took that one — into France — and the
        cork still caught him. Two roads open here; he takes the homeward one
        whether the guns stand on it or not."""
        _client, world = board
        for m in world.marshals.values():
            if m.location == "Franche-Comte":
                m.location = "Lorraine"
        world._marshal_index_dirty = True
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") == "Munich"
        world.marshals["Marmont"].location = "Munich"
        world._marshal_index_dirty = True
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") == "Munich"
        world.marshals["Bernadotte"].location = "Munich"          # (a corps of the line: now he is turned)
        world._marshal_index_dirty = True
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") == "Franche-Comte"

    def test_a_neutral_courts_frontier_stays_closed_though_only_guns_stand_there(self, board):
        world, _mack, _soult = self._corked(board, with_him=("Bernadotte",))
        nassau = world.get_region("Nassau")
        assert nassau.controller not in ("Austria", "France") and not world.is_at_war("Austria", nassau.controller)
        world.marshals["Marmont"].location = "Nassau"             # (put there by hand: the guns alone)
        world._marshal_index_dirty = True
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") is None

    def test_beaten_with_guns_alone_behind_him_he_is_not_taken_as_a_ringed_army(self, board):
        """The ring was the fate's "captured outright"; with a road through the
        guns it is the roll every cornered army has — and on a good roll he
        slips away down it."""
        world, mack, soult = self._corked(board)
        with _quiet():
            assert _combat()._check_marshal_fate(mack, soult, world, rng=_Dice(0.0)) is None
        assert not mack.captured_by and mack.strength > 0

    def test_a_ring_with_a_corps_of_the_line_in_it_still_takes_him(self, board):
        world, mack, soult = self._corked(board, with_him=("Bernadotte",))
        with _quiet():
            said = _combat()._check_marshal_fate(mack, soult, world, rng=_Dice(0.0))
        assert said and mack.captured_by == "France"

    def test_with_the_seam_down_any_corps_with_men_closes_a_road(self, board, monkeypatch):
        world, mack, soult = self._corked(board)
        _down(monkeypatch, "a_lone_gun_corps_closes_no_road")
        with _quiet():
            assert world.get_safe_retreat_destination("Mack", "Lorraine") is None
            said = _combat()._check_marshal_fate(mack, soult, world, rng=_Dice(0.0))
        assert said and mack.captured_by == "France"


# ═══════════════════════════════════════════════════════════════════════
# 5. PARK: a gun park has a ceiling
# ═══════════════════════════════════════════════════════════════════════

class TestAGunParkHasACeiling:

    def test_a_levy_must_fit_under_sixty_guns(self, board):
        _client, world = board
        marmont, soult = world.marshals["Marmont"], world.marshals["Soult"]
        assert (WS.GUN_CORPS_MAX_MEN, WS.ARTILLERY_RECRUIT_AMOUNT) == (6000, 3000)
        for men, full in ((1200, False), (3000, False), (3001, True), (6000, True), (29000, True)):
            marmont.strength = men
            assert WS.gun_park_is_full(marmont) is full, men
        soult.strength = 90000
        assert WS.gun_park_is_full(soult) is False                  # no ceiling for a line corps
        marmont.strength = 6000
        assert WS.gun_park_refusal(marmont) == ("Marmont's gun park is full: it has 60 guns, a levy brings "
                                                "30 more, and a gun corps holds 60 at most.")
        marmont.strength = 3000
        assert WS.gun_park_refusal(marmont) == ""

    def test_the_named_order_is_refused_before_anything_is_spent(self, board):
        client, world = board
        marmont = world.marshals["Marmont"]
        marmont.strength = 6000
        gold, pool = world.nation_gold["France"], dict(world.manpower_pools["France"])
        reply = _order(client, "Marmont, recruit")
        assert reply["success"] is False
        assert reply["message"].startswith("Marmont's gun park is full: it has 60 guns")
        assert (marmont.strength, world.nation_gold["France"]) == (6000, gold)
        assert dict(world.manpower_pools["France"]) == pool

    def test_the_levys_own_selector_passes_a_full_park_over(self, board):
        _client, world = board
        marmont = world.marshals["Marmont"]
        ready, passed = world.ready_marshals_near("Lorraine", for_levy=True)
        assert "Marmont" in [m.name for m, _distance in ready]
        marmont.strength = 6000
        ready, passed = world.ready_marshals_near("Lorraine", for_levy=True)
        assert "Marmont" not in [m.name for m, _distance in ready]
        assert "Marmont (his gun park is full)" in passed
        ready, _passed = world.ready_marshals_near("Lorraine")       # a battle's pick still finds him
        assert "Marmont" in [m.name for m, _distance in ready]

    def test_the_remedy_names_the_full_park_and_the_way_on(self, board):
        client, world = board
        world.marshals["Marmont"].strength = 6000
        reply = _order(client, "recruit artillery")
        assert reply["success"] is False
        assert "Marmont's gun park is full (60 guns)." in reply["message"]
        assert "Commission Senarmont" in reply["message"] and "another corps of guns" in reply["message"]
        assert "'Marmont, recruit artillery'" not in reply["message"]      # no order that would be refused

    def test_the_courts_pass_a_full_park_over_too(self, board, monkeypatch):
        _client, world = board
        smola = world.marshals["Smola"]
        smola.location = "Vienna"                                    # (a court levies on its own ground)
        smola.strength, smola.starting_strength = 6000, 20000        # by its ratio the weakest corps Austria has
        world.manpower_pools.setdefault("Austria", {})["artillery"] = 30000
        ai = AI.EnemyAI(M.executor)
        with _quiet():
            assert getattr(ai._find_weakest_marshal_for_admin("Austria", world), "name", None) != "Smola"
        _down(monkeypatch, "a_gun_park_has_a_ceiling")
        with _quiet():
            assert ai._find_weakest_marshal_for_admin("Austria", world).name == "Smola"

    def test_with_the_seam_down_there_is_no_ceiling(self, board, monkeypatch):
        _client, world = board
        marmont = world.marshals["Marmont"]
        marmont.strength = 29000
        _down(monkeypatch, "a_gun_park_has_a_ceiling")
        assert WS.gun_park_is_full(marmont) is False and WS.gun_park_refusal(marmont) == ""


# ═══════════════════════════════════════════════════════════════════════
# 6. KEEP: the courts keep their guns with the line
# ═══════════════════════════════════════════════════════════════════════

class TestTheCourtsKeepTheirGunsWithTheLine:

    def test_a_court_never_ships_its_gun_corps(self, board, monkeypatch):
        _client, world = board
        with _quiet():
            assert naval.find_ai_expedition(world, "Britain") is None
        _down(monkeypatch, "the_courts_keep_their_guns_with_the_line")
        with _quiet():
            sent = naval.find_ai_expedition(world, "Britain")
        assert sent and sent["marshal"] == "Shrapnel"                # what the trials' campaigns saw, turn 3

    def test_guns_alone_beside_an_enemy_corps_are_exposed(self, board, monkeypatch):
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        smola = world.marshals["Smola"]
        assert world.marshals["Ney"].location in world.get_region("Swabia").adjacent_regions
        assert ai._guns_stand_alone_beside_the_enemy(smola, "Austria", world) is False      # Mack stands with it
        for m in world.marshals.values():
            if m.nation == "Austria" and m.location == "Swabia" and m.name != "Smola":
                m.location = "Vienna"
        world._marshal_index_dirty = True
        ai._marshal_index_turn = None
        assert ai._guns_stand_alone_beside_the_enemy(smola, "Austria", world) is True
        _down(monkeypatch, "the_courts_keep_their_guns_with_the_line")
        assert ai._guns_stand_alone_beside_the_enemy(smola, "Austria", world) is False

    def test_a_post_alone_beside_the_enemy_scores_sixty_worse(self, board, monkeypatch):
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        smola = world.marshals["Smola"]
        for m in world.marshals.values():
            if m.nation == "Austria" and m.location == "Swabia" and m.name != "Smola":
                m.location = "Vienna"
        world._marshal_index_dirty = True
        ai._marshal_index_turn = None
        with _quiet():
            up = ai._score_artillery_position("Swabia", smola, "Austria", world)
        _down(monkeypatch, "the_courts_keep_their_guns_with_the_line")
        with _quiet():
            down = ai._score_artillery_position("Swabia", smola, "Austria", world)
        assert down - up == AI.GUNS_ALONE_BESIDE_THE_ENEMY == 60

    def test_engaged_guns_with_their_line_beside_them_give_no_order_of_their_own(self, board, monkeypatch):
        """The trials' campaigns, Wagram, turn 7: the engagement rung priced
        every Austrian corps in Hungary and sent the gun corps in by itself -
        1,813 men, their heart at 15, on 12,177. Not a man was left."""
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        smola, mack = world.marshals["Smola"], world.marshals["Mack"]
        world.marshals["Ney"].location = "Swabia"                    # an enemy corps in the guns' own province
        world._marshal_index_dirty = True
        ai._marshal_index_turn = None
        assert ai._engaged_guns_wait_on_their_line(smola, world) is True
        assert ai._engaged_guns_wait_on_their_line(mack, world) is False        # a line corps keeps its own rung
        with _quiet():
            assert ai._evaluate_marshal(smola, "Austria", world) == (None, 999)
            led = ai._evaluate_marshal(mack, "Austria", world)
        assert led[1] == 0 and led[0]["marshal"] == "Mack"                      # ... and the line's rung answers
        _down(monkeypatch, "the_courts_keep_their_guns_with_the_line")
        assert ai._engaged_guns_wait_on_their_line(smola, world) is False
        with _quiet():
            order, rung = ai._evaluate_marshal(smola, "Austria", world)
        assert rung == 0 and order["marshal"] == "Smola"                        # the old rung: an order of its own

    def test_engaged_guns_with_no_line_beside_them_keep_the_rung_they_had(self, board):
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        smola = world.marshals["Smola"]
        for m in world.marshals.values():
            if m.nation == "Austria" and m.location == "Swabia" and m.name != "Smola":
                m.location = "Vienna"
        world.marshals["Ney"].location = "Swabia"
        world._marshal_index_dirty = True
        ai._marshal_index_turn = None
        assert ai._engaged_guns_wait_on_their_line(smola, world) is False
        with _quiet():
            order, rung = ai._evaluate_marshal(smola, "Austria", world)
        assert rung == 0 and order["marshal"] == "Smola"
        assert order["action"] != "attack"                                      # 3,000 gunners before a corps: it goes


def _moved(ai, world):
    """The board was moved by hand: the marshal indexes are read again."""
    world._marshal_index_dirty = True
    ai._marshal_index_turn = None


class TestTheGunsMarchWithTheirArmy:
    """KEEP, December 6, 2026 — the fault the trials' campaigns left open:
    "the enemy's gun corps drift away from their armies" (Prussia's sat in
    Berlin to the end while Brunswick's 57,916 men stood two provinces off;
    Britain's left Moore in London for Cornwall on turn 3). Shares of turns a
    gun corps stood with a corps of its line, before: Russia 34 in 100,
    Prussia 66, Britain 18."""

    @pytest.fixture
    def russia(self, board):
        """Russia's opening, far from any enemy: Kutaisov's guns and Kutuzov's
        38,000 in Podolia; Buxhowden's 32,000 in Volhynia, two provinces off
        (through Lithuania)."""
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        guns = world.marshals["Kutaisov"]
        assert (guns.location, world.marshals["Kutuzov"].location, world.marshals["Buxhowden"].location) == (
            "Podolia", "Podolia", "Volhynia")
        assert world.find_path("Podolia", "Volhynia", passable_for="Russia") == ["Podolia", "Lithuania", "Volhynia"]
        return ai, world, guns

    def test_with_its_army_beside_it_the_guns_have_no_march_to_make(self, russia):
        ai, world, guns = russia
        assert ai._guns_stand_with_their_army(guns, "Russia", world) is True
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None

    def test_left_behind_they_take_the_road_to_their_army(self, russia):
        ai, world, guns = russia
        world.marshals["Kutuzov"].location = "Volhynia"                  # the army marches off; the guns are left
        _moved(ai, world)
        assert ai._guns_stand_with_their_army(guns, "Russia", world) is False
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Lithuania"
        with _quiet():
            assert ai._evaluate_marshal(guns, "Russia", world) == (
                {"marshal": "Kutaisov", "action": "move", "target": "Lithuania"}, 2)

    def test_the_march_is_a_real_order_and_brings_them_up_in_two_turns(self, russia):
        """Through the court's own turn (the same executor as the player's):
        the guns are in Lithuania after one phase and with their army after
        the next."""
        ai, world, guns = russia
        world.marshals["Kutuzov"].location = "Volhynia"
        _moved(ai, world)
        with _quiet():
            order, rung = ai._evaluate_marshal(guns, "Russia", world)
            done = M.executor.execute({"command": order}, {"world": world})
        assert rung == 2 and done.get("success") is True, done.get("message")
        assert guns.location == "Lithuania"
        guns.moved_this_turn = False                                     # the next turn
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Volhynia"

    def test_dug_in_guns_leave_their_works_first(self, russia):
        ai, world, guns = russia
        world.marshals["Kutuzov"].location = "Volhynia"
        guns.fortified = True
        _moved(ai, world)
        with _quiet():
            assert ai._evaluate_marshal(guns, "Russia", world) == ({"marshal": "Kutaisov", "action": "unfortify"}, 2)

    def test_a_remnant_beside_them_is_no_army_and_half_an_army_is(self, russia):
        ai, world, guns = russia
        world.marshals["Kutuzov"].strength = 4000                        # a remnant beside the guns; 32,000 two provinces off
        _moved(ai, world)
        assert ai._guns_stand_with_their_army(guns, "Russia", world) is False
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Lithuania"
        world.marshals["Kutuzov"].strength = 16000                       # half the largest body in reach: an army
        _moved(ai, world)
        assert ai._guns_stand_with_their_army(guns, "Russia", world) is True
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None

    def test_no_army_within_six_provinces_no_march(self, russia):
        ai, world, guns = russia
        assert world.get_distance("Podolia", "Naples") > AI.GUNS_MARCH_REACH == 6
        for name in ("Kutuzov", "Buxhowden"):
            world.marshals[name].location = "Naples"
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None

    def test_they_never_march_into_a_province_where_the_enemy_stands(self, russia):
        ai, world, guns = russia
        world.marshals["Kutuzov"].location = "Volhynia"
        world.marshals["Ney"].location = "Lithuania"                     # the enemy on the road
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None

    def test_nor_to_stand_alone_beside_the_enemy_with_their_army_still_a_march_away(self, russia):
        """Carniola is three provinces off, through Moravia and Hungary. With
        an enemy corps in Vienna (beside Moravia) the guns do not step into
        Moravia by themselves; with the army in Hungary — the province beside
        Moravia — they do: there they are covered, or fire in from next door."""
        ai, world, guns = russia
        assert world.find_path("Podolia", "Carniola", passable_for="Russia") == [
            "Podolia", "Moravia", "Hungary", "Carniola"]
        assert "Vienna" in world.get_region("Moravia").adjacent_regions
        for name in ("Kutuzov", "Buxhowden"):
            world.marshals[name].location = "Carniola"
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Moravia"      # no enemy near: the road is taken
        world.marshals["Ney"].location = "Vienna"
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None
        for name in ("Kutuzov", "Buxhowden"):
            world.marshals[name].location = "Hungary"
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Moravia"

    def test_a_court_never_ships_its_guns_to_an_army_over_the_sea(self, board):
        _client, world = board
        ai = AI.EnemyAI(M.executor)
        guns = world.marshals["Shrapnel"]
        assert naval.is_sea_link(world, "London", "Normandy")
        world.marshals["Moore"].location = "Normandy"
        _moved(ai, world)
        assert ai._guns_stand_with_their_army(guns, "Britain", world) is False
        assert ai._guns_march_to_their_army(guns, "Britain", world) is None

    def test_guns_that_stand_with_their_line_are_not_walked_off_alone(self, russia):
        """The rungs below the gunner's own (supply, a better post, a walk-in,
        a threatened ally, the stagnation breaker) each marched a gun corps
        off by itself: Prussia's into Hanover on turn 15 of the trials'
        campaign, its army a province behind. Such a march is no order now."""
        ai, world, guns = russia
        away = {"marshal": "Kutaisov", "action": "move", "target": "Moravia"}
        assert ai._guns_keep_to_their_line(guns, world) is True
        assert ai._guns_would_leave_their_line(guns, away, 7, world) is True
        assert ai._guns_would_leave_their_line(guns, away, 3, world) is True
        assert ai._guns_would_leave_their_line(guns, away, 2, world) is False         # the gunner's own rungs
        assert ai._guns_would_leave_their_line(guns, away, 1, world) is False         # the road home, the recovery
        assert ai._guns_would_leave_their_line(
            guns, {"marshal": "Kutaisov", "action": "fortify"}, 5, world) is False     # it digs in where it stands
        assert ai._guns_would_leave_their_line(
            guns, {"marshal": "Kutaisov", "action": "attack", "target": "Ney"}, 4, world) is False   # it fires
        assert ai._guns_would_leave_their_line(
            guns, {"marshal": "Kutaisov", "action": "move", "target": "Volhynia"}, 7, world) is False  # to its line
        kutuzov = world.marshals["Kutuzov"]
        assert ai._guns_would_leave_their_line(kutuzov, {"marshal": "Kutuzov", "action": "move", "target": "Moravia"},
                                               7, world) is False                    # a corps of the line marches
        kutuzov.location = "Volhynia"
        _moved(ai, world)
        assert ai._guns_would_leave_their_line(guns, away, 7, world) is False         # left alone: its own rungs move it

    def test_the_courts_turn_drops_such_a_march_and_asks_the_tree_again(self, russia, monkeypatch):
        ai, world, guns = russia
        asked = []

        def tree(marshal, nation, _world):
            if marshal.name != "Kutaisov":
                return None, 999
            asked.append(set(ai._excluded_orders or ()))
            if ("move", "Moravia") in (ai._excluded_orders or ()):
                return {"marshal": "Kutaisov", "action": "fortify"}, 5
            return {"marshal": "Kutaisov", "action": "move", "target": "Moravia"}, 7

        monkeypatch.setattr(ai, "_evaluate_marshal", tree)
        ai._excluded_orders = frozenset()
        ai._current_world = world                                        # what the court's phase sets before it asks
        with _quiet():
            who, order, rung = ai._select_next_marshal_action(
                world.get_marshals_by_nation("Russia"), "Russia", world, {})
        assert (who.name, order, rung) == ("Kutaisov", {"marshal": "Kutaisov", "action": "fortify"}, 5)
        assert asked == [set(), {("move", "Moravia")}]

    def test_guns_driven_back_rally_with_their_army_not_at_a_refuge_of_their_own(self, russia):
        """The fresh campaigns (December 6): Smola, recovering at Tyrol, was
        held there by the recovery rung while the Archdukes marched on, and
        fell alone to Deroy on turn 5."""
        ai, world, guns = russia
        guns.retreat_recovery = 1
        world.marshals["Kutuzov"].location = "Volhynia"                  # the army marches on
        _moved(ai, world)
        with _quiet():
            assert ai._evaluate_marshal(guns, "Russia", world) == (
                {"marshal": "Kutaisov", "action": "move", "target": "Lithuania"}, 1)

    def test_guns_recovering_behind_their_line_are_not_marched_off_to_a_refuge(self, russia):
        ai, world, guns = russia
        guns.retreat_recovery = 1
        guns._recovery_destination = "Ukraine"                           # a refuge of its own, no Russian corps there
        assert "Ukraine" in world.get_region("Podolia").adjacent_regions
        refuge = {"marshal": "Kutaisov", "action": "move", "target": "Ukraine"}
        with _quiet():
            assert ai._get_recovery_action(guns, world, "Russia") == refuge          # what the recovery rung says
            assert ai._evaluate_marshal(guns, "Russia", world) == ({"marshal": "Kutaisov", "action": "wait"}, 1)
        assert guns._recovery_destination is None                        # assigned, never deleted (the save reads it)
        assert "_recovery_destination" in vars(guns)

    def test_a_refuge_where_a_corps_of_their_line_stands_is_a_march_to_their_line(self, russia):
        ai, world, guns = russia
        guns.retreat_recovery = 1
        guns._recovery_destination = "Ukraine"
        world.marshals["Buxhowden"].location = "Ukraine"
        _moved(ai, world)
        refuge = {"marshal": "Kutaisov", "action": "move", "target": "Ukraine"}
        assert ai._guns_rally_with_their_army(guns, "Russia", world, dict(refuge)) == refuge

    def test_the_recovery_of_every_other_corps_is_its_own(self, russia):
        ai, world, guns = russia
        kutuzov = world.marshals["Kutuzov"]
        refuge = {"marshal": "Kutuzov", "action": "move", "target": "Ukraine"}
        assert ai._guns_rally_with_their_army(kutuzov, "Russia", world, refuge) is refuge
        guns.fortified = True                                            # guns behind their works wait there
        wait = {"marshal": "Kutaisov", "action": "wait"}
        assert ai._guns_rally_with_their_army(guns, "Russia", world, wait) is wait

    def test_the_last_corps_of_the_line_does_not_march_off_from_its_guns_with_the_enemy_beside(self, russia):
        """The fresh campaigns (December 6): Smola's guns fired from beside the
        Archduke John at Tyrol; John then marched to Carniola and Deroy fell on
        the guns alone."""
        ai, world, guns = russia
        kutuzov = world.marshals["Kutuzov"]
        away = {"marshal": "Kutuzov", "action": "move", "target": "Lithuania"}
        assert ai._line_would_leave_its_guns(kutuzov, away, 7, world) is False        # no enemy near: he marches, they follow
        assert "Moravia" in world.get_region("Podolia").adjacent_regions
        world.marshals["Ney"].location = "Moravia"                                    # an enemy corps beside the guns
        _moved(ai, world)
        assert ai._line_would_leave_its_guns(kutuzov, away, 7, world) is True
        assert ai._line_would_leave_its_guns(kutuzov, away, 3, world) is True
        assert ai._line_would_leave_its_guns(kutuzov, away, 2, world) is False        # the rungs that save his corps
        assert ai._line_would_leave_its_guns(kutuzov, away, 1, world) is False        # the road home, his recovery
        assert ai._line_would_leave_its_guns(
            kutuzov, {"marshal": "Kutuzov", "action": "attack", "target": "Ney"}, 4, world) is False   # he fights
        assert ai._line_would_leave_its_guns(
            kutuzov, {"marshal": "Kutuzov", "action": "fortify"}, 5, world) is False   # he digs in beside them
        assert ai._line_would_leave_its_guns(
            guns, {"marshal": "Kutaisov", "action": "move", "target": "Lithuania"}, 7, world) is False  # the guns' own gate
        world.marshals["Buxhowden"].location = "Podolia"                              # another corps stays beside them
        _moved(ai, world)
        assert ai._line_would_leave_its_guns(kutuzov, away, 7, world) is False
        world.marshals["Buxhowden"].broken = True                                     # ...a broken corps is no line
        assert ai._line_would_leave_its_guns(kutuzov, away, 7, world) is True

    def test_a_corps_with_no_gun_corps_beside_it_marches_as_it_did(self, russia):
        ai, world, guns = russia
        world.marshals["Ney"].location = "Lithuania"                                  # beside Volhynia; no guns there
        _moved(ai, world)
        buxhowden = world.marshals["Buxhowden"]
        assert "Lithuania" in world.get_region("Volhynia").adjacent_regions
        assert ai._line_would_leave_its_guns(
            buxhowden, {"marshal": "Buxhowden", "action": "move", "target": "Podolia"}, 7, world) is False

    def test_the_courts_turn_drops_a_march_that_leaves_the_guns_and_asks_the_tree_again(self, russia, monkeypatch):
        ai, world, guns = russia
        world.marshals["Ney"].location = "Moravia"
        _moved(ai, world)
        asked = []

        def tree(marshal, nation, _world):
            if marshal.name != "Kutuzov":
                return None, 999
            asked.append(set(ai._excluded_orders or ()))
            if ("move", "Lithuania") in (ai._excluded_orders or ()):
                return {"marshal": "Kutuzov", "action": "fortify"}, 5
            return {"marshal": "Kutuzov", "action": "move", "target": "Lithuania"}, 7

        monkeypatch.setattr(ai, "_evaluate_marshal", tree)
        ai._excluded_orders = frozenset()
        ai._current_world = world
        with _quiet():
            who, order, rung = ai._select_next_marshal_action(
                world.get_marshals_by_nation("Russia"), "Russia", world, {})
        assert (who.name, order, rung) == ("Kutuzov", {"marshal": "Kutuzov", "action": "fortify"}, 5)
        assert asked == [set(), {("move", "Lithuania")}]

    def test_with_the_seam_down_the_courts_move_their_guns_as_they_did(self, russia, monkeypatch):
        ai, world, guns = russia
        world.marshals["Kutuzov"].location = "Volhynia"
        _moved(ai, world)
        assert ai._guns_march_to_their_army(guns, "Russia", world) == "Lithuania"
        refuge = {"marshal": "Kutaisov", "action": "move", "target": "Ukraine"}
        assert ai._guns_rally_with_their_army(guns, "Russia", world, refuge) == {
            "marshal": "Kutaisov", "action": "move", "target": "Lithuania"}
        _down(monkeypatch, "the_courts_keep_their_guns_with_the_line")
        assert ai._guns_march_to_their_army(guns, "Russia", world) is None
        assert ai._guns_rally_with_their_army(guns, "Russia", world, refuge) is refuge
        assert ai._guns_stand_with_their_army(guns, "Russia", world) is False
        world.marshals["Kutuzov"].location = "Podolia"
        world.marshals["Ney"].location = "Moravia"
        _moved(ai, world)
        assert ai._line_would_leave_its_guns(
            world.marshals["Kutuzov"], {"marshal": "Kutuzov", "action": "move", "target": "Lithuania"}, 7, world) is False
        assert ai._guns_keep_to_their_line(guns, world) is False
        assert ai._guns_would_leave_their_line(
            guns, {"marshal": "Kutaisov", "action": "move", "target": "Moravia"}, 7, world) is False


# ═══════════════════════════════════════════════════════════════════════
# 7. The field: an army with no man left has left it
# ═══════════════════════════════════════════════════════════════════════

def _row(name, men, lead=False, arm="infantry", nature="", morale=90, nation="France", **more):
    row = {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature, "nature_shown": "",
           "morale": morale, "rout_at": 25, "lead": lead, "sovereign": False, "late": False}
    row.update(more)
    return row


def _wiped_out(seed=1):
    """A lone corps of 3,000 before 60,000, its losses priced at 1.8 (the
    kept battle this rule came from: Kutaisov's 5,453 at Bohemia before
    42,161, priced 1.798), and a morale law that never sends anyone off: the
    day's price is more men than the corps has."""
    attacker = [_row("Ney", 60000, lead=True, nature="aggressive")]
    defender = [_row("Kutaisov", 3000, lead=True, arm="artillery", nature="cautious", nation="Russia")]
    setup = {"hours": 8, "block_men": 8000, "region": "Bohemia", "terrain": "plains",
             "attacker": attacker, "defender": defender}
    stands = (lambda own, his: False, lambda own, his: False)
    return bf.fight(setup, (60000, 3000), (60000.0, 3000.0), (0.7, 1.8), rng=random.Random(seed), routs=stands)


class TestAnArmyWithNoManLeftHasLeftTheField:

    def test_it_is_shown_leaving_and_said_to_be_destroyed(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        fought = _wiped_out()
        record = fought["record"]
        assert fought["defender"] == 3000
        assert record["gave_way"] == "defender"
        last = record["timeline"][-1]
        assert record["ended"] == last["hour"] < 8                      # the day ends there: nobody is chased
        gone = [e for hour in record["timeline"] for e in hour["events"] if e.get("t") == "give_way"]
        assert gone == [{"t": "give_way", "side": "defender", "dead": 1}]
        assert not [e for hour in record["timeline"] for e in hour["events"] if e.get("t") in ("pursue", "night")]
        assert "Kutaisov's army is destroyed: not a man of it is left on the field." in json.dumps(last)
        assert record["why"].startswith("Kutaisov's army was destroyed in the ")
        assert "Night falls" not in json.dumps(record)

    def test_on_any_dice(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        for seed in (2, 3, 5, 8, 13):
            record = _wiped_out(seed)["record"]
            assert record["gave_way"] == "defender" and "was destroyed" in record["why"], seed

    def test_an_army_with_men_left_at_night_has_not_left(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        attacker = [_row("Ney", 30000, lead=True, nature="aggressive")]
        defender = [_row("Mack", 30000, lead=True, nature="literal", nation="Austria")]
        setup = {"hours": 8, "block_men": 8000, "region": "Swabia", "terrain": "plains",
                 "attacker": attacker, "defender": defender}
        stands = (lambda own, his: False, lambda own, his: False)
        record = bf.fight(setup, (30000, 30000), (30000.0, 30000.0), (1.0, 1.0),
                          rng=random.Random(1), routs=stands)["record"]
        assert record["gave_way"] == "" and record["ended"] == 8

    def test_with_the_guns_law_down_the_day_is_fun_b4s(self, monkeypatch):
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        monkeypatch.setattr(bf, "the_guns_stand_back", lambda: False)
        record = _wiped_out()["record"]
        assert record["gave_way"] == "" and record["ended"] == 8
        assert "destroyed" not in json.dumps(record)
