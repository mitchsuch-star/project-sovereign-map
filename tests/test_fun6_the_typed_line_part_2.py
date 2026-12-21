"""Row FUN, Session FUN-6 — the typed line, part 2 (December 19–20, 2026).

The eighteen rows S16-1 … S16-18 are closed in their own files
(`tests/test_s16_the_typed_line_answers.py::TestTheRowsFiled`,
`tests/test_s16_every_ship_action_has_a_button.py::TestTheRowsFiled`). This
file holds what the session built beside them and the siblings its sweep
found (golden rule 10):

  1. THE PLAIN ANSWERS (`backend/ai/plain_answers.py`) — the tables are true
     to the board; the kinds are the state desk's; first contact answers
     with no board at all.
  2. A STRAIT IS NO PROVINCE — the march (S16-5) and its siblings: a move,
     a scout, an attack, a bare attack, and the line under the command box.
  3. A BARE GENERAL ORDER ASKS FIRST — "retreat" (S16-8) and its sibling
     "defend", which spent an action and set no corps' stance (FUN6-2).
  4. THE FLEET WITH NO STATION (S16-17) — more wordings, and the posture
     orders still go through.
  5. A PAID ORDER'S READING (S16-18) — every work, keel, levy, commission
     and repair read with its gold or the game's own refusal, and the
     reading agrees with what `/command` then does.
  6. THE ROWS FILED — the lines FUN-6's closing measure (its blind set) could
     not answer: FUN6-8 … FUN6-13, homed at Session FUN-7, strict xfail.
"""
from __future__ import annotations

import contextlib
import io
import json

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.ai import plain_answers as PA
from backend.ai import state_desk
from backend.ai.first_contact import (FIRST_CONTACT_HELP_KINDS, answer_first_contact,
                                      first_contact_route)
from backend.commands import parse_preview as PP
from backend.commands.combat_executor import bare_general_order
from backend.commands.parser import CommandParser
from backend.game_logic import naval
from backend.models.world_state import WorldState

SHRUG = "I cannot answer that from the dispatches"


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


@pytest.fixture(scope="module")
def board():
    """The shipped 1805 board behind the real app and a mock parser (the
    shape of `tests/test_s16_the_typed_line_answers.py::board`)."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    prior = (M.world, M.game_state.get("world"), M.parser)
    with _quiet():
        M._reset_world_state()
        M.parser = CommandParser(use_real_llm=False)
    assert M.parser.llm.use_real_api is False, "a probe must never pay for a parse"
    snap = json.dumps(M.world.to_dict(), default=str)
    PP.invalidate()
    try:
        with TestClient(M.app) as client:
            yield client, snap
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        PP.invalidate()
        mp.undo()


@pytest.fixture()
def game(board):
    """(client, a fresh 1805 world) — every test its own board."""
    client, snap = board
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    return client, world


def _snapshot(world):
    out = {"ap": int(world.actions_remaining),
           "admin": int(getattr(world, "admin_actions_remaining", 0)),
           "gold": int(world.gold),
           "fleets": json.dumps({n: dict(r) for n, r in naval.iter_fleet_records(world)},
                                sort_keys=True, default=str)}
    for m in world.marshals.values():
        out["m:" + m.name] = (m.location, int(m.strength), str(getattr(m, "stance", "")),
                              bool(getattr(m, "strategic_order", None)),
                              bool(getattr(m, "retreating", False)))
    out["works"] = sorted((name, str((r.building_under_construction or {}).get("type")),
                           str(getattr(r, "watchtower", "")))
                          for name, r in world.regions.items())
    return out


def post(game, line):
    client, _world = game
    with _quiet():
        return client.post("/command", json={"command": line}).json()


def said(game, line, *, asks=False):
    """POST a line that moves nothing: the reply's words. `asks`: the reply is
    a question that stands (its dialogue is the one thing it leaves)."""
    _client, world = game
    before = _snapshot(world)
    reply = post(game, line)
    assert _snapshot(world) == before, f"{line!r} moved the board"
    if asks:
        assert reply.get("state") == "awaiting_clarification", (line, reply.get("message"))
    return str(reply.get("message") or "")


def reading(game, line):
    client, _world = game
    with _quiet():
        return client.get("/parse_preview", params={"line": line}).json()


def _text(read):
    return " · ".join(str(part.get("text") or "") for part in read.get("parts") or [])


# ═══════════════════════════════════════════════════════════════════════════
# 1. The plain answers
# ═══════════════════════════════════════════════════════════════════════════

class TestThePlainAnswers:

    def test_every_land_names_provinces_the_map_has(self, game):
        _client, world = game
        for key, land in PA.LANDS.items():
            missing = [n for n in land["provinces"] if world.get_region(n) is None]
            assert not missing, (key, missing)
            assert land["words"], key

    def test_every_kind_is_the_state_desks(self):
        assert PA.KINDS <= state_desk.STATE_KINDS

    def test_first_contact_takes_how_to_and_a_word_of_cheek(self):
        assert {"how_to", "cheek"} <= set(FIRST_CONTACT_HELP_KINDS)

    @pytest.mark.parametrize("line, kind", [
        ("how do I recruit", "how_to"), ("how do I make peace with Austria", "how_to"),
        ("you are a fool, Berthier", "cheek"), ("you're fired", "cheek"),
    ])
    def test_first_contact_answers_with_no_board(self, line, kind):
        route = first_contact_route(line)
        assert route is not None and route.get("kind") == kind, route
        answer = answer_first_contact(route["kind"], line, None)
        assert answer and len(answer) <= 700, answer

    @pytest.mark.parametrize("line, words", [
        ("what's going on in Germany", "no single province"),
        ("what is happening in Spain", "no single province"),
        ("why did I lose Paris", "Paris is ours"),
        ("is Davout safe", "Davout"),
        ("how do I make peace with Austria", "Austria"),
        ("you're fired, Berthier", "successor"),
    ])
    def test_the_siblings_are_answered(self, game, line, words):
        message = said(game, line)
        assert SHRUG not in message and words in message, message

    def test_a_province_given_up_by_treaty(self, game):
        """S16-1's other road: the record's treaty, named."""
        _client, world = game
        world.get_region("Lorraine").controller = "Austria"
        world.log_event({"type": "peace_ratified", "proposer_nation": "Austria",
                         "target_nation": "France", "territory_lost": ["Lorraine"]})
        message = said(game, "why did I lose Lorraine")
        assert "by treaty" in message and "Austria" in message, message

    def test_a_capture_with_no_battle_on_the_record_claims_none(self, game):
        _client, world = game
        world.get_region("Lorraine").controller = "Austria"
        world.log_event({"type": "region_captured", "region": "Lorraine", "captured_by": "Austria",
                         "captured_from": "France", "method": "secure"})
        message = said(game, "why did I lose Lorraine")
        assert "no battle" in message and "after a battle" not in message, message

    def test_a_worn_corps_is_never_promised_rest(self, game):
        """No morale comes back by standing still in this game: the answer
        names the most worn and says nothing of a rest it would not give."""
        message = said(game, "which of my guys is the tiredest")
        assert "standing still" not in message and "rests" not in message, message


# ═══════════════════════════════════════════════════════════════════════════
# 2. A strait is no province
# ═══════════════════════════════════════════════════════════════════════════

class TestAStraitIsNoProvince:

    @pytest.mark.parametrize("line, shores", [
        ("Ney, march to the Strait of Messina", ("Rome", "Naples")),
        ("Ney, move to the Strait of Messina", ("Rome", "Naples")),
        ("Ney, scout the Strait of Messina", ("Rome", "Naples")),
        ("Ney, attack the Strait of Messina", ("Rome", "Naples")),
        ("attack the Bosphorus", ("Constantinople", "Anatolia")),
        ("march Ney to the Dardanelles", ("Rumelia", "Anatolia")),
        ("Davout, hold the Strait of Gibraltar", ("Alentejo", "Morocco")),
    ])
    def test_every_road_answers_it_free(self, game, line, shores):
        message = said(game, line)
        assert "is no province" in message, message
        assert all(shore in message for shore in shores), message
        assert "is open" in message or "is closed" in message, message

    @pytest.mark.parametrize("line", ["Ney, march to the Strait of Messina",
                                      "Ney, attack the Bosphorus", "attack the Bosphorus",
                                      "Ney, scout the Strait of Messina"])
    def test_the_line_under_the_box_reads_it_as_the_game_does(self, game, line):
        read = reading(game, line)
        assert read["kind"] == "refusal" and int(read["ap"]) == 0, read
        assert "water, not a province" in _text(read), read

    def test_a_province_by_its_name_still_marches(self, game):
        _client, world = game
        reply = post(game, "Ney, march to Lorraine")
        assert "is no province" not in str(reply.get("message") or "")


# ═══════════════════════════════════════════════════════════════════════════
# 3. A bare general order asks first
# ═══════════════════════════════════════════════════════════════════════════

class TestABareGeneralOrderAsksFirst:

    @pytest.mark.parametrize("line, kind", [
        ("retreat", "retreat"), ("fall back", "retreat"), ("Retreat!", "retreat"),
        ("withdraw now", "retreat"), ("defend", "defend"),
        ("everyone retreat", ""), ("general retreat", ""), ("Ney, retreat", ""),
        ("retreat to Paris", ""),
    ])
    def test_which_lines_are_bare(self, line, kind):
        assert bare_general_order(line) == kind

    def test_a_bare_retreat_asks_and_yes_pulls_back(self, game):
        _client, world = game
        message = said(game, "retreat", asks=True)
        assert "Pull back the whole army" in message, message
        before = {m.name: m.location for m in world.get_player_marshals()}
        reply = post(game, "yes")
        after = {m.name: m.location for m in M.world.get_player_marshals()}
        assert before != after, reply.get("message")

    def test_cancel_leaves_the_army_where_it_stands(self, game):
        _client, world = game
        said(game, "fall back", asks=True)
        before = _snapshot(world)
        reply = post(game, "cancel")
        assert _snapshot(M.world) == before and "withdrawn" in str(reply.get("message"))

    def test_the_army_named_in_words_goes_at_once(self, game):
        _client, world = game
        reply = post(game, "everyone retreat")
        assert reply.get("state") != "awaiting_clarification"
        assert "General retreat ordered" in str(reply.get("message") or "")

    @pytest.mark.parametrize("line", ["defend", "defend all"])
    def test_a_general_defend_asks_and_spends_nothing(self, game, line):
        """FUN6-2: it spent an action and said "All forces take defensive
        positions", and set no corps' stance at all."""
        message = said(game, line, asks=True)
        assert "Put the whole army on the defensive" in message and "1 action each" in message

    def test_yes_to_defend_sends_each_corps_its_own_order(self, game):
        said(game, "defend", asks=True)
        reply = post(game, "yes")
        assert "corps by corps" in str(reply.get("message") or ""), reply.get("message")

    @pytest.mark.parametrize("line, warn", [("retreat", True), ("defend", True),
                                            ("everyone retreat", False)])
    def test_the_line_under_the_box_says_it_asks_first(self, game, line, warn):
        read = reading(game, line)
        assert ("asks first" in _text(read)) is warn, read


# ═══════════════════════════════════════════════════════════════════════════
# 4. The fleet with no station
# ═══════════════════════════════════════════════════════════════════════════

class TestTheFleetWithNoStation:

    @pytest.mark.parametrize("line", ["navy, set sail", "send the fleet out", "put the fleet to sea",
                                      "change the fleet's posture", "give the fleet an order"])
    def test_more_wordings_get_the_fleets_two_stations(self, game, line):
        message = said(game, line)
        assert "Blockade the enemy" in message and "Recall to home waters" in message, message
        assert "she is in home waters" in message, message

    def test_a_posture_named_still_goes_through(self, game):
        _client, world = game
        reply = post(game, "fleet, blockade the enemy")
        assert reply.get("success") is True, reply.get("message")
        assert naval.get_fleet(M.world, "France")["posture"] == "blockade"

    def test_a_fleet_told_to_move_keeps_its_answer(self, game):
        message = said(game, "Navy, move to the Strait of Messina")
        assert message.startswith("No order moves a fleet"), message


# ═══════════════════════════════════════════════════════════════════════════
# 5. A paid order's reading
# ═══════════════════════════════════════════════════════════════════════════

PAID = [
    "build naval yard in Corsica", "build ships", "lay down two ships",
    "build fortification in Lorraine", "build watchtower in Lorraine", "build market in Swabia",
    "recruit in Paris", "recruit in Lorraine", "commission Oudinot", "commission a marshal",
    "repair Paris", "build supply depot in Paris",
]


class TestAPaidOrdersReading:

    @pytest.mark.parametrize("line, words", [
        ("build fortification in Lorraine", "Build a fortification · Lorraine · 400 gold"),
        ("build watchtower in Lorraine", "Build a watchtower · Lorraine · 250 gold"),
        ("build ships", "Lay down a ship of the line · 400 gold"),
    ])
    def test_an_order_names_its_work_and_its_gold(self, game, line, words):
        read = reading(game, line)
        assert read["kind"] == "order" and words in _text(read), read

    @pytest.mark.parametrize("line, words", [
        ("build naval yard in Corsica", "1,200 gold — the treasury holds 800 gold"),
        ("build market in Swabia", "not our province"),
        ("recruit in Paris", "no marshal of ours stands within reach"),
        ("commission Oudinot", "Commission Oudinot · 3,500 gold — the treasury holds 800 gold"),
        ("commission a marshal", "Commission whom?"),
        ("repair Paris", "no war damage to repair in Paris"),
    ])
    def test_a_refusal_says_the_games_reason_and_costs_nothing(self, game, line, words):
        read = reading(game, line)
        assert read["kind"] == "refusal" and int(read["ap"]) == 0, read
        assert words in _text(read), read

    def test_two_keels_say_why_only_one(self, game):
        read = reading(game, "lay down two ships")
        assert "only 1 of the 2 — the yards allow 1 this turn" in _text(read), read

    @pytest.mark.parametrize("gold", [800, 6000])
    @pytest.mark.parametrize("line", PAID)
    def test_the_reading_agrees_with_the_game(self, game, line, gold):
        """A refusal under the box is a refusal from `/command`, and an order
        under the box is carried out — rich or poor."""
        _client, world = game
        world.gold = gold
        read = reading(game, line)
        reply = post(game, line)
        refused = reply.get("success") is False
        assert (read["kind"] == "refusal") is refused, (read, reply.get("message"))

    @pytest.mark.parametrize("line, words", [
        ("repair Paris", "No war damage to repair in Paris"),
        ("build watchtower in Swabia", "Cannot build in Swabia — not controlled by France"),
    ])
    def test_the_games_own_refusals_kept_their_words(self, game, line, words):
        """The watchtower's and the repair's gates became one function each
        (`watchtower_refusal`, `repair_refusal`); the game's words are as they were."""
        assert said(game, line) == words


# ═══════════════════════════════════════════════════════════════════════════
# 6. The rows filed — what FUN-6's closing measure could not answer
# ═══════════════════════════════════════════════════════════════════════════

def _row(ident):
    return pytest.mark.xfail(strict=True, reason=f"{ident}: OPEN, homed at Session FUN-7 "
                                                 f"(the typed line, part 3) — docs/BUG_FIXES.md")


# A reply that does not answer: the shrug, an order's question for a line that
# gave none, the manual's index, a failed parse.
NO_ANSWER = (SHRUG, "which marshal should act", "Which part, Sire?", "cannot make sense",
             "the instruction is unclear", "eludes me")


def _answers(message):
    return not any(mark in message for mark in NO_ANSWER)


class TestTheRowsFiled:
    """FUN-6's closing measure (a fresh blind set, `SYSTEMS_REFERENCE.md`
    §253.7) shrugged at 24 of its 86 questions and misread 3 as orders. Each
    line the game should answer is a row homed at Session FUN-7, and each test
    here is that row's own: strict xfail today — the day it passes, its marker
    comes off."""

    @_row("FUN6-8")
    @pytest.mark.parametrize("line", ["whats happening in swabia", "what's the enemy up to near Swabia"])
    def test_a_provinces_situation_names_what_stands_there(self, game, line):
        message = said(game, line)
        assert _answers(message) and "Mack" in message

    @_row("FUN6-8")
    @pytest.mark.parametrize("line", ["berthier what is the situation in tyrol",
                                      "do you see any austrian troops near munich",
                                      "any enemy armies close to Paris", "what are the threats to paris"])
    def test_a_question_about_a_place_is_no_order(self, game, line):
        assert _answers(said(game, line))

    @_row("FUN6-9")
    @pytest.mark.parametrize("line, name", [("how's massena doing in milan", "Massena"),
                                            ("How is Soult? he seemed grumpy last turn", "Soult"),
                                            ("is Davout in any danger?", "Davout"),
                                            ("can bernadotte be trusted", "Bernadotte"),
                                            ("is Murat being reckless again", "Murat"),
                                            ("how is morale", "morale")])
    def test_a_marshal_asked_in_other_words(self, game, line, name):
        message = said(game, line)
        assert _answers(message) and name.lower() in message.lower()

    @_row("FUN6-10")
    @pytest.mark.parametrize("line, court", [("will prussia attack me", "Prussia"),
                                             ("is Austria coming for me?", "Austria"),
                                             ("does Spain like me or not", "Spain"),
                                             ("are russia and austria allied", "Russia"),
                                             ("is a coalition forming against me", "coalition")])
    def test_a_courts_intent_and_ties_are_answered(self, game, line, court):
        message = said(game, line)
        assert _answers(message) and court.lower() in message.lower()

    @_row("FUN6-10")
    def test_should_i_worry_about_a_general_weighs_him(self, game):
        """Today: who he is and where he stands — never his men against ours."""
        message = said(game, "who is Mack and should i worry")
        assert "Mack" in message and any(ch.isdigit() for ch in message)

    @_row("FUN6-11")
    @pytest.mark.parametrize("line", ["how am i doing overall", "what's my biggest problem this turn",
                                      "how many action points are left", "which provinces do i hold in Italy",
                                      "what about the fleet, is it any use", "are the british blockading me?"])
    def test_the_turn_and_the_realm_in_other_words(self, game, line):
        assert _answers(said(game, line))

    @_row("FUN6-12")
    @pytest.mark.parametrize("line", ["how does supply work", "how do alliances work in this game",
                                      "how do i move a corps", "how do i move a corps to another province"])
    def test_a_rule_asked_is_a_short_answer(self, game, line):
        message = said(game, line)
        assert _answers(message) and len(message) <= 700 and "COMMAND REFERENCE" not in message

    @_row("FUN6-13")
    @pytest.mark.parametrize("line", ["tell me a joke", "tell me a joke berthier",
                                      "are you a real person berthier", "do you ever get tired of me",
                                      "berthier you old fool, did you sleep through the last battle",
                                      "lol i love napoleon"])
    def test_small_talk_is_answered_in_one_line(self, game, line):
        _client, world = game
        before = _snapshot(world)
        reply = post(game, line)
        assert _snapshot(world) == before
        message = str(reply.get("message") or "")
        assert reply.get("success") is True and _answers(message) and "What I CAN do today" not in message
