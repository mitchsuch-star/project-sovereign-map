"""Row FUN, Session FUN-B6 — "the decisive blow, the general, and Ulm"
(December 7, 2026): the map half — only a corps of the line covers a retreat.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §13 (the landing record); the rule
`docs/SYSTEMS_REFERENCE.md` §248. R3 "earn Ulm" (a beaten army's road home, and
the read-back saying it) was built, measured against marks written before the
data, missed them on both its arms and was taken out with its switch
(`tests/test_funb6_a_further_gun_corps.py` pins that nothing of it is left). The
sibling sweep of its retreat rule found a defect of FUN-B5's, and that fix
stays (SCREEN, `world_state.only_a_corps_covers_a_retreat`, read by
`combat_executor.covering_ally`): the old ALLY COVERS RETREAT rule put in a
beaten corps' place any man of his nation who stood in his province and had not
fallen back too — a gun corps, a remnant, a broken corps. Smola's 3,000 guns
"stepped forward" for Mack's beaten army and fought as a line of foot, though an
attack NAMED at the guns falls on Mack's line (FUN-B5 COVER): whichever man the
attacker named, the guns fought. Up, only a corps of the line covers a retreat.
The swap, every quote of the battle and the courts' odds read the one rule
(`answering_defender`, `enemy_ai.priced_defender`).

The same sweep found the words wrong where another man stands (`TestEverySurfaceSaysWhoStands`):
the read-back and the Trust arm said "covering Smola's retreat" for an attack
named at Smola's guns (FUN-B5's), and the battle card spoke of the named man's
line and said nothing of who would stand. One reading now
(`combat_executor.why_another_stands`), said on every surface.

The suite holds it DOWN through the environment (`INK_IRON_RETREAT_COVER=0`,
`tests/conftest.py`) so every board recorded before the session reads as
recorded; the tests here raise it for themselves.
"""
from __future__ import annotations

import contextlib
import io
import json
import random

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands.parser import CommandParser
from backend.models.world_state import WorldState


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app (the rolled seed: Mack in
    Swabia with Smola's guns beside him — FUN-B5; the suite pins the gun
    corps' start down, so it is raised here, as FUN-B5's map tests raise it)."""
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
    """A fresh copy of the opening board, the field and the cover of a retreat
    up, the gun corps standing as they ship, the dice set. Returns the world."""
    monkeypatch.setenv("INK_IRON_FIELD", "1")
    monkeypatch.delenv("INK_IRON_GUN_CORPS", raising=False)
    monkeypatch.setenv("INK_IRON_RETREAT_COVER", "1")
    _client, snap = road
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    random.seed(1805)
    return world


class TestOnlyACorpsCoversARetreat:

    def test_his_own_guns_never_cover_him(self, board, monkeypatch):
        from backend.commands.combat_executor import answering_defender, covering_ally
        world = board
        mack, smola = world.get_marshal("Mack"), world.get_marshal("Smola")
        mack.retreated_this_turn = True
        assert sorted(m.name for m in world.marshals.values()
                      if m.location == mack.location and m.nation == mack.nation) == ["Mack", "Smola"]
        assert smola.artillery
        assert covering_ally(world, mack) is None and answering_defender(world, mack) is mack
        assert answering_defender(world, smola) is mack       # named at the guns: Mack (FUN-B5 COVER)
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        assert covering_ally(world, mack) is smola            # down: the old rule

    def test_nor_a_remnant_nor_a_broken_corps(self, board, monkeypatch):
        from backend.commands.combat_executor import covering_ally
        world = board
        mack, john = world.get_marshal("Mack"), world.get_marshal("ArchdukeJohn")
        mack.retreated_this_turn = True
        world.get_marshal("Smola").location = "Vienna"         # (the guns apart)
        john.location = mack.location
        john.strength = 500
        assert covering_ally(world, mack) is None
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        assert covering_ally(world, mack) is john
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "1")
        john.strength = 20000
        john.broken = True
        assert covering_ally(world, mack) is None
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        assert covering_ally(world, mack) is john

    def test_a_corps_of_the_line_still_covers(self, board):
        from backend.commands.combat_executor import answering_defender, covering_ally
        world = board
        mack, john = world.get_marshal("Mack"), world.get_marshal("ArchdukeJohn")
        mack.retreated_this_turn = True
        john.location = mack.location
        john.strength = max(int(john.strength), 20000)
        assert covering_ally(world, mack) is john             # (Smola beside them changes nothing)
        assert answering_defender(world, mack) is john

    def test_a_man_who_fell_back_too_covers_no_one(self, board):
        from backend.commands.combat_executor import covering_ally
        world = board
        mack, john = world.get_marshal("Mack"), world.get_marshal("ArchdukeJohn")
        mack.retreated_this_turn = True
        john.location = mack.location
        john.strength = max(int(john.strength), 20000)
        john.retreated_this_turn = True
        assert covering_ally(world, mack) is None

    def test_the_courts_odds_read_the_same_man(self, board, monkeypatch):
        from backend.ai.enemy_ai import priced_defender
        world = board
        mack, smola = world.get_marshal("Mack"), world.get_marshal("Smola")
        mack.retreated_this_turn = True
        assert priced_defender(world, mack) is mack
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        assert priced_defender(world, mack) is smola

    def test_the_courts_reckon_a_man_his_guns_cannot_cover_as_exposed(self, board, monkeypatch):
        """FUNB6-24 (the review): a court's own reckoning of an exposed target
        (`EnemyAI._evaluate_target_ratio`, +30% on a man who fell back today
        with no one to cover him) built its own list of the old rule, so Mack
        beside his own guns read covered there while the battle found him
        exposed. With SCREEN up it reads the ONE rule; down, the old list."""
        from backend.ai.enemy_ai import EnemyAI
        world = board
        mack, john = world.get_marshal("Mack"), world.get_marshal("ArchdukeJohn")
        mack.retreated_this_turn = True
        ai = EnemyAI(M.executor)
        exposed = ai._evaluate_target_ratio(1.0, mack, world)        # only Smola's guns beside him
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        covered_by_the_guns = ai._evaluate_target_ratio(1.0, mack, world)
        assert exposed == pytest.approx(covered_by_the_guns * 1.30)
        # a corps of the line covers him either way: no +30% up or down
        john.location = mack.location
        john.strength = max(int(john.strength), 20000)
        assert ai._evaluate_target_ratio(1.0, mack, world) == pytest.approx(covered_by_the_guns)
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "1")
        assert ai._evaluate_target_ratio(1.0, mack, world) == pytest.approx(covered_by_the_guns)


def _post(client, command):
    with _quiet():
        return client.post("/command", json={"command": command, "typed": True}).json()


def _call_off(client, block):
    with _quiet():
        client.post("/battle_hand", json={"action": "cancel", "battle_id": (block or {}).get("battle_id", "")})


def _john_covers(world):
    """Mack fell back today and the Archduke John's corps stands beside him;
    Smola's guns are elsewhere."""
    mack, john = world.get_marshal("Mack"), world.get_marshal("ArchdukeJohn")
    mack.retreated_this_turn = True
    john.location = mack.location
    john.strength = max(int(john.strength), 20000)
    world.get_marshal("Smola").location = "Vienna"
    return mack, john


def _card_words(block):
    return " ".join([str(c.get("road_says") or "") + " " + str(c.get("closed") or "") for c in block["corps"]]
                    + [str(ch.get("does") or "") for g in block.get("guns") or [] for ch in g.get("choices") or []])


class TestEverySurfaceSaysWhoStands:
    """The sibling sweep of the cover (December 7) found the words that name the
    man who stands in another's place wrong or missing. FUN-B5's: the read-back
    and the Trust arm's words said "covering Smola's retreat" for an attack named
    at Smola's guns, which had fallen back from nothing (the line in front of
    them takes the attack, FUN-B5 COVER). And the battle card spoke of the named
    man's line and men while another would stand, and said nothing of him. ONE
    reading now (`combat_executor.why_another_stands`, as the battle's own stage
    9 reads it); each surface says why in plain words, the card in the battle's
    own sentence."""

    def test_the_one_reading(self, board):
        from backend.commands.combat_executor import why_another_stands
        world = board
        mack, smola = world.get_marshal("Mack"), world.get_marshal("Smola")
        assert why_another_stands(world, mack) == (mack, "")
        assert why_another_stands(world, smola) == (mack, "guns")
        smola.retreated_this_turn = mack.retreated_this_turn = True        # his line fell back too
        assert why_another_stands(world, smola) == (mack, "guns")
        smola.retreated_this_turn = mack.retreated_this_turn = False
        _mack, john = _john_covers(world)
        assert why_another_stands(world, mack) == (john, "retreat")

    def test_a_gun_corps_that_fell_back_alone_is_covered_as_a_retreat(self, board):
        """(the review) Smola fell back today and Mack's corps did not: Mack
        steps forward to cover the retreat — stage 9's retreat sentence, and
        every surface says "retreat", which here is true."""
        from backend.commands.combat_executor import why_another_stands
        world = board
        mack, smola, ney = (world.get_marshal(name) for name in ("Mack", "Smola", "Ney"))
        smola.retreated_this_turn = True
        assert why_another_stands(world, smola) == (mack, "retreat")
        ce = M.executor._combat
        with _quiet():
            head = ce._format_muster_lines(ce._build_muster_preview(ney, smola, world, {"world": world})).splitlines()[0]
        assert "vs Mack (" in head and "), covering Smola's retreat, at Swabia" in head
        assert (world.disobedience_system.describe_alternative({"action": "attack", "target": "Smola"}, world)
                == "attack Mack at Swabia as he covers Smola's retreat")

    def test_the_guns_reason_does_not_hang_on_the_screen(self, board, monkeypatch):
        """(the review) An attack named at the guns falls on their line with
        SCREEN down too: FUN-B5's COVER is not SCREEN's."""
        from backend.commands.combat_executor import why_another_stands
        world = board
        mack, smola = world.get_marshal("Mack"), world.get_marshal("Smola")
        monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")
        assert why_another_stands(world, smola) == (mack, "guns")
        assert (world.disobedience_system.describe_alternative({"action": "attack", "target": "Smola"}, world)
                == "attack Mack's line in front of Smola's guns at Swabia")

    def test_the_read_back(self, board):
        world = board
        ce = M.executor._combat
        ney, smola, mack = (world.get_marshal(name) for name in ("Ney", "Smola", "Mack"))
        with _quiet():
            said = ce._format_muster_lines(ce._build_muster_preview(ney, smola, world, {"world": world}))
        head = said.splitlines()[0]
        assert "vs Mack (" in head and "), the line in front of Smola's guns, at Swabia" in head
        assert "retreat" not in head
        _john_covers(world)
        with _quiet():
            said = ce._format_muster_lines(ce._build_muster_preview(ney, mack, world, {"world": world}))
        head = said.splitlines()[0]
        assert "vs Archduke John (" in head and "), covering Mack's retreat, at Swabia" in head

    def test_the_trust_arms_words(self, board):
        world = board
        alternative = world.disobedience_system.describe_alternative
        assert (alternative({"action": "attack", "target": "Smola"}, world)
                == "attack Mack's line in front of Smola's guns at Swabia")
        _john_covers(world)
        assert (alternative({"action": "attack", "target": "Mack"}, world)
                == "attack Archduke John at Swabia as he covers Mack's retreat")

    def test_the_card_says_who_stands_and_speaks_of_his_line(self, road, board):
        client, _snap = road
        block = _post(client, "Ney, attack Smola").get("battle_hand")
        try:
            assert block and block["state"] == "card"
            assert block["enemy"] == "Smola"                         # the order's enemy (FUNB2-31)
            assert block["warnings"][0] == "Smola's guns stand behind Mack's line: the attack falls on Mack."
            told = _card_words(block)
            assert "Mack's line" in told and "Mack's men" in told
            assert "Smola's line" not in told and "Smola's men" not in told
        finally:
            _call_off(client, block)

    def test_the_card_says_who_covers_a_retreat(self, road, board):
        client, _snap = road
        _john_covers(board)
        block = _post(client, "Ney, attack Mack").get("battle_hand")
        try:
            assert block and block["enemy"] == "Mack"
            assert block["warnings"][0] == ("Archduke John steps forward to cover Mack's retreat: "
                                            "the attack falls on Archduke John.")
            told = _card_words(block)
            assert "Archduke John's line" in told and "Mack's line" not in told
        finally:
            _call_off(client, block)

    def test_where_the_named_man_stands_himself_the_card_is_as_it_was(self, road, board):
        client, _snap = road
        block = _post(client, "Ney, attack Mack").get("battle_hand")
        try:
            assert block and not any("falls on" in line for line in block["warnings"])
            assert "Mack's line" in _card_words(block)
        finally:
            _call_off(client, block)

    def test_a_man_out_of_sight_is_not_named(self, road, board, monkeypatch):
        from backend.game_logic import intel_surfaces
        client, _snap = road
        monkeypatch.setattr(intel_surfaces, "in_sight", lambda *args, **kwargs: False)
        block = _post(client, "Ney, attack Smola").get("battle_hand")
        try:
            assert block and not any("falls on" in line for line in block["warnings"])
            told = _card_words(block)
            assert "Smola's line" in told and "Mack's line" not in told
        finally:
            _call_off(client, block)

    @staticmethod
    def _left_to_the_marshal(client, block) -> str:
        """The day the card leads to, left to its marshal (standing at every
        stop it still has): everything the game said, as one text."""
        with _quiet():
            reply = client.post("/battle_hand", json={"action": "leave", "battle_id": block["battle_id"]}).json()
        for _ in range(8):
            again = reply.get("battle_hand")
            if not again or again.get("battle_id") != block["battle_id"]:
                break
            with _quiet():
                reply = client.post("/battle_hand", json={"action": "word", "battle_id": again["battle_id"],
                                                          "word": {"word": "stand", "part": ""}}).json()
        return json.dumps(reply, default=str, ensure_ascii=False)

    def test_the_card_says_what_the_battle_will_say(self, road, board):
        """The card's guns line is the battle's own sentence (stage 9's
        `covering_message`): left to Ney, the day says the same."""
        client, _snap = road
        block = _post(client, "Ney, attack Smola").get("battle_hand")
        assert block, "no card"
        assert block["warnings"][0] in self._left_to_the_marshal(client, block)

    def test_the_card_says_what_the_battle_will_say_of_a_retreat(self, road, board):
        """(the review) The retreat line is the battle's own clause ("Archduke
        John steps forward to cover Mack's retreat." — FUN-5 took its tag) with
        the consequence said plainly after it — the battle says the clause too."""
        client, _snap = road
        _john_covers(board)
        block = _post(client, "Ney, attack Mack").get("battle_hand")
        assert block, "no card"
        clause, consequence = block["warnings"][0].split(": ", 1)
        assert clause == "Archduke John steps forward to cover Mack's retreat"
        assert consequence == "the attack falls on Archduke John."
        assert clause + "." in self._left_to_the_marshal(client, block)   # FUN-5

    def test_the_defenders_card_names_no_one_in_another_mans_place(self, road, board, monkeypatch):
        """(the review) The card reads who stands only on his own attack: on the
        defence the order's enemy is the man who falls on him, and no reading of
        a stand-in for the ENEMY's side is made. Proven with the reading forced:
        it is never asked on the defence, and is said on the attack."""
        from backend.commands import combat_executor as CE
        client, _snap = road
        asked = []
        mack = board.get_marshal("Mack")

        def forced(world, enemy):
            asked.append(str(enemy.name))
            return mack, "guns"
        monkeypatch.setattr(CE, "why_another_stands", forced)
        reply = _post(client, "end turn")
        if not reply.get("battle_hand"):             # "corps stand in peril: press End Turn again"
            reply = _post(client, "end turn")
        defence = reply.get("battle_hand")
        assert defence and defence["player_side"] == "defender", reply.get("message")
        assert not any("falls on" in line for line in defence["warnings"]) and asked == []
        # on a fresh copy of the board, the same forced reading IS said on his own
        # attack: the patch reaches the card, so the silence above is the gate's
        _client, snap = road
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(snap)))
            M.parser = CommandParser(use_real_llm=False)
        PP.invalidate()
        attack = _post(client, "Ney, attack Mack").get("battle_hand")
        try:
            assert attack and attack["player_side"] == "attacker" and asked == ["Mack"]
            assert attack["warnings"][0].endswith("the attack falls on Mack.")
        finally:
            _call_off(client, attack)
