"""Row FUN, S16 (December 15–16, 2026) — the typed line answers.

All four reading panels of December 15 said the same thing first: a plain
typed question gets a shrug. This file holds what S16 did about it, each line
said to the real game down the real `/command` road on the shipped 1805 board
with the keyless reader — a question must be answered and must leave the board
exactly as it was; an order must do what it says and nothing else.

  1. THE NAVY IN PLAIN WORDS — "bring the navy home" (it marched a marshal to
     Porto), "call the fleet home" (refused as "intelligence, not an order"),
     "build some warships", "Navy, blockade Britain" ("did you mean Ney?"),
     "Navy, move to the Strait of Messina", a court's strength named without
     its fleet, "build ships at Brest", and a space lost in a refusal.
  2. QUESTIONS THAT ALREADY HAD AN ANSWER — "how am I doing", "am I going to
     lose", "is Austria weak", "what is AP", "what is DP" (which, spelled out,
     opened Talleyrand's assessment and MOVED the board), "what is my goal",
     and a word of thanks.
  3. OUR OWN MARSHALS, AND A NAME BY ITSELF — "who is Ney", "tell me about
     Ney", "how is Davout", "is Davout ok", off the Generals screen's own
     card; "tell me about Austria", "tell me about Swabia".
  4. THREE ORDER READINGS — a word of haste is never part of a place's name
     ("to Bern Asap"), a look is a reconnaissance, and men asked for a named
     marshal are a levy for him.
  5. THE BLIND SET'S WORDINGS — a hundred fresh questions written blind
     (December 16): the reader shrugged at 33 of the 85 real ones, and for
     most of those a desk already had the answer under another wording —
     "whats my goal", "which marshals are idle", "what threatens Paris",
     "Lannes strength?", "how close is Vienna", "what's a coalition"; and
     two corps were "corpses".
  6. THE ROWS FILED — the lines S16 did not answer, each with its row
     (`docs/BUG_FIXES.md`, S16-1 … S16-16), CLOSED at Session FUN-6.

The proof rows are `tools/_sweep_s16_the_typed_line.json`.
"""
from __future__ import annotations

import contextlib
import io
import json

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.ai import clause_guards as CG
from backend.ai import dd0_rewrites as DD
from backend.ai.first_contact import (FIRST_CONTACT_HELP_KINDS, answer_first_contact,
                                      first_contact_route)
from backend.ai.llm_client import _question_subjects
from backend.ai.strategic_parser import _clean_target_text
from backend.commands import parse_preview as PP
from backend.commands.executor import CommandExecutor
from backend.commands.naval_executor import _named_yard_clause
from backend.commands.parser import CommandParser
from backend.game_logic import diplomacy, naval
from backend.game_logic.marshal_overview import _build_marshal_card
from backend.models.world_state import WorldState

SHRUG = "I cannot answer that from the dispatches"
GENERALS = "the Generals screen (press G"
AT_YOUR_SERVICE = ('Berthier inclines his head. "At your service, Sire. The staff is ready '
                   'for your next order."')


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


@pytest.fixture(scope="module")
def board():
    """The shipped 1805 board behind the real app and a mock parser (the shape
    of `tests/test_s16_the_typed_line_is_quick.py::board`): booted once, read
    back from its own save for every test, and the three seams restored."""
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
           "fleets": {n: dict(r) for n, r in naval.iter_fleet_records(world)},
           "dialogue": (world.pending_diplomatic_dialogue or {}).get("type")}
    for m in world.marshals.values():
        out["m:" + m.name] = (m.location, int(m.strength), bool(getattr(m, "strategic_order", None)),
                              bool(getattr(m, "retreating", False)))
    return out


def post(game, line):
    client, _world = game
    with _quiet():
        return client.post("/command", json={"command": line}).json()


def said(game, line):
    """POST a line that is NOT an order: the reply's words, the board unmoved."""
    _client, world = game
    before = _snapshot(world)
    reply = post(game, line)
    assert _snapshot(world) == before, f"{line!r} moved the board"
    return str(reply.get("message") or "")


def ask(game, line):
    """A question: answered (success), free, the board unmoved."""
    _client, world = game
    before = _snapshot(world)
    reply = post(game, line)
    assert _snapshot(world) == before, f"{line!r} moved the board"
    assert reply.get("success") is True, (line, reply.get("message"))
    message = str(reply.get("message") or "")
    assert SHRUG not in message, (line, message[:200])
    return message


def _posture(world):
    return str((naval.get_fleet(world, "France") or {}).get("posture"))


def _where(world):
    return {m.name: m.location for m in world.marshals.values()}


# ═══════════════════════════════════════════════════════════════════════════
# 1. The navy in plain words
# ═══════════════════════════════════════════════════════════════════════════

BROUGHT_HOME = [
    "bring the navy home",                  # it marched a marshal to Porto
    "bring the fleet back to port",
    "call the fleet home",                  # "that is intelligence, not an order"
    "Admiral, call the fleet home",
    "send the fleet home",
    "order the navy back to port",
    "recall the navy",                      # the fleet's other everyday names
    "station the squadron in home waters",
    "recall the fleet",                     # the older wording, the control
]


class TestTheNavyInPlainWords:

    @pytest.mark.parametrize("line", BROUGHT_HOME)
    def test_the_fleet_is_brought_home_and_no_marshal_marches(self, game, line):
        _client, world = game
        assert post(game, "Navy, blockade Britain")["success"] is True
        assert _posture(world) == "blockade"
        where, orders_left = _where(world), int(world.actions_remaining)
        reply = post(game, line)
        assert reply["success"] is True, (line, reply["message"])
        assert _posture(world) == "guard", line
        assert "The fleet returns to home waters on guard" in reply["message"], reply["message"]
        assert _where(world) == where, f"{line!r} marched a corps"
        assert not [m.name for m in world.get_player_marshals() if getattr(m, "strategic_order", None)]
        assert int(world.actions_remaining) == orders_left - 1     # the signal's one order

    def test_a_fleet_already_home_is_told_so_and_nothing_is_spent(self, game):
        message = said(game, "call the fleet home")
        assert message.startswith("The fleet already lies at guard, Sire"), message
        assert "intelligence, not an order" not in message

    def test_a_march_to_porto_is_still_a_march(self, game):
        """The control: Porto is a province, and a marshal named for it marches
        (here he is turned back at Portugal's closed border)."""
        _client, world = game
        message = said(game, "Ney, march to Porto")
        assert "Porto" in message and "Portugal" in message, message
        assert _posture(world) == "guard"

    @pytest.mark.parametrize("line,order", [
        ("call the fleet home", True),
        ("Admiral, call the fleet home", True),
        ("order the navy back to port", True),
        ("please take the fleet home", True),
        ("Ney holds, and then pull the squadron back to port", True),
        # a REPORT names somebody else's ships: never an order of ours
        ("the British order the fleet into our home waters", False),
        ("Britain sends her navy into our home waters", False),
        ("they say the fleet lies in home waters", False),
    ])
    def test_an_order_begins_a_clause_and_a_report_does_not(self, line, order):
        assert naval.sentence_is_an_order(line) is order, line

    def test_warships_are_ships(self, game):
        _client, world = game
        admin, gold = int(world.admin_actions_remaining), int(world.gold)
        reply = post(game, "build some warships")
        assert reply["success"] is True, reply["message"]
        assert reply["message"].startswith("A keel is laid at "), reply["message"]
        assert "Specify a region" not in reply["message"]
        assert int(world.admin_actions_remaining) == admin - 1 and int(world.gold) < gold

    def test_the_navy_is_addressed_by_its_name(self, game):
        _client, world = game
        reply = post(game, "Navy, blockade Britain")
        assert reply["success"] is True, reply["message"]
        assert _posture(world) == "blockade"
        assert reply["message"].startswith("The fleet is ordered to blockade stations"), reply["message"]
        assert "did you mean" not in reply["message"].lower()

    def test_a_mistyped_marshal_is_still_caught(self, game):
        """The control for the one above: a name that is nobody's still gets
        the question, on a land order."""
        message = said(game, "Nay, attack Mack")
        assert "There is no 'Nay' in the order of battle" in message and "did you mean Ney" in message

    def test_no_order_moves_a_fleet(self, game):
        message = ask(game, "Navy, move to the Strait of Messina")
        assert message.startswith("No order moves a fleet, Sire."), message
        assert "not found" not in message and "Did you mean" not in message

    @pytest.mark.parametrize("line", ["how strong is Britain", "where is the British fleet"])
    def test_a_courts_strength_is_its_fleet_too(self, game, line):
        _client, world = game
        ships = int(naval.get_fleet(world, "Britain")["ships"])
        message = ask(game, line)
        assert " At sea, the Royal Navy — " in message, message
        assert f"{ships} ships" in message
        assert "A fleet is never moved" in message

    @pytest.mark.parametrize("court", ["Bavaria", "Austria"])
    def test_a_court_with_no_ships_gets_no_clause(self, game, court):
        """Bavaria keeps no admiralty; Austria keeps one with no ship in it."""
        _client, world = game
        assert not int((naval.get_fleet(world, court) or {}).get("ships", 0) or 0)
        assert naval.get_fleet(world, "Austria") is not None
        message = ask(game, f"how strong is {court}")
        assert message.startswith(f"Sire — {court}:") and "At sea" not in message, message

    def test_a_port_is_known_by_its_province(self, game):
        reply = post(game, "build ships at Brest")
        assert reply["success"] is True, reply["message"]
        assert reply["message"].startswith("A keel is laid at Brittany, where Brest lies — one fleet"), reply["message"]

    def test_a_port_in_a_province_that_is_no_yard_of_ours_says_so(self, game):
        _client, world = game
        clause = _named_yard_clause({"raw_command": "build ships at Cherbourg"}, world,
                                    ["Bordelais", "Brittany"], "Bordelais")
        assert clause == ("Bordelais — Cherbourg lies in Normandy, which is no yard of ours, and the "
                          "fleet is one whichever yard lays her keel")
        assert _named_yard_clause({"raw_command": "build ships"}, world, ["Bordelais"], "Bordelais") == "Bordelais"

    def test_the_admiraltys_prompt_keeps_its_space(self, game):
        """S16's own slip: "Recall to homewaters"."""
        _client, world = game
        result = CommandExecutor()._naval._execute_set_fleet_posture(
            {"action": "set_fleet_posture"}, {"world": world})
        assert result["success"] is False
        assert result["message"].endswith("or Recall to home waters."), result["message"]


# ═══════════════════════════════════════════════════════════════════════════
# 2. Questions that already had an answer
# ═══════════════════════════════════════════════════════════════════════════

class TestQuestionsThatAlreadyHadAnAnswer:

    @pytest.mark.parametrize("line", [
        "how am I doing", "am I going to lose", "am I losing", "are we losing",
        "will we win this war", "who is losing", "how am I doing?",
    ])
    def test_the_worried_side_of_am_i_winning(self, game, line):
        winning = ask(game, "am I winning")
        assert winning.startswith("War score, Sire") and "If judged today" in winning, winning
        assert ask(game, line) == winning, line

    def test_how_do_i_win_is_still_the_goal(self, game):
        message = ask(game, "how do I win")
        assert not message.startswith("War score") and "goal" in message.lower(), message

    @pytest.mark.parametrize("line", ["what is my goal", "what are my goals", "what's my goal?"])
    def test_what_is_my_goal(self, game, line):
        message = ask(game, line)
        assert message.startswith('Berthier unrolls the map. "Next goal: '), message

    def test_my_gold_is_not_my_goal(self, game):
        _client, world = game
        message = ask(game, "what is my gold")
        assert message.startswith(f"The treasury holds {int(world.gold):,} gold, Sire."), message

    def test_is_austria_weak_is_how_strong_is_austria(self, game):
        strong = ask(game, "how strong is Austria")
        assert strong.startswith("Sire — Austria:"), strong
        for line in ("is Austria weak", "is Austria powerful"):
            assert ask(game, line) == strong, line
        # FUN-6 (S16-14): "weaker than us" weighs Austria against us — its own
        # answer, pinned by `TestTheRowsFiled::test_a_court_weighed_against_us`
        assert ask(game, "is Austria weaker than us") != strong

    def test_a_threat_keeps_its_own_answer(self, game):
        stance = ask(game, "is Austria hostile")
        assert stance.startswith("Austria is at war with us"), stance
        assert ask(game, "is Austria a threat") == stance
        assert ask(game, "is Austria dangerous") == stance

    @pytest.mark.parametrize("line", ["what is AP", "what are actions", "what's an action point",
                                      "what is an AP?", "what does AP mean"])
    def test_what_is_ap(self, game, line):
        _client, world = game
        book = world.get_action_summary()
        message = ask(game, line)
        assert message.startswith("AP is short for action points, Sire — the orders you may give in a day. "), message
        assert message.endswith(
            f" Today {book['actions_remaining']} of {book['max_actions']} orders remain, and "
            f"{book['admin_actions_remaining']} of {book['max_admin_actions']} administrative actions."), message

    def test_the_desk_itself_reads_the_short_names(self):
        """The classifier's own arm (the read-back and a question asked in a
        longer line reach it without the reader's first step)."""
        from backend.ai.state_desk import classify_state_question
        for line, key in (("what is AP", "ap"), ("what are actions", "ap"), ("what is DP", "dp"),
                          ("what are diplomatic points?", "dp")):
            assert classify_state_question(line, ROSTER, ["Mack"], ["Swabia"], ["Austria"]) == {
                "kind": "rule", "subject": key, "subject_type": "rule", "named": True}, line
        found = classify_state_question("how many AP do I have", ROSTER, ["Mack"], ["Swabia"], ["Austria"])
        assert not (found or {}).get("named")

    def test_the_count_is_todays(self, game):
        assert post(game, "Ney, scout Swabia")["success"] is True
        assert " Today 3 of 4 orders remain, " in ask(game, "what is AP")

    def test_how_many_ap_is_still_the_count(self, game):
        message = ask(game, "how many AP do I have")
        assert not message.startswith("AP is short for"), message

    @pytest.mark.parametrize("line", ["what is DP", "what does DP mean", "what are diplomatic points",
                                      "what is a diplomatic point", "what are DPs?"])
    def test_what_is_dp_and_the_board_is_not_moved(self, game, line):
        """"what are diplomatic points" opened Talleyrand's assessment — a
        dialogue on the board — because "diplomatic" holds "diplomat"."""
        _client, world = game
        message = ask(game, line)                       # the board unmoved: no dialogue opened
        assert message.startswith("DP is short for diplomatic points, Sire. "), message
        assert f"carries one turn, to at most {diplomacy.DP_BANK_CAP}." in message
        ceiling = int(diplomacy.displayed_dp_ceiling(world, "France"))
        assert message.endswith(f" Today Talleyrand holds {int(world.diplomatic_points)} of {ceiling}."), message
        assert not world.pending_diplomatic_dialogue

    def test_talleyrand_asked_by_name_is_still_his_desk(self, game):
        reply = post(game, "Talleyrand, what about Austria?")
        assert reply["success"] is True
        assert not str(reply["message"]).startswith("DP is short")

    @pytest.mark.parametrize("line", [
        "thanks", "thank you", "thank you, that will be all", "ok thanks", "thanks Berthier",
        "good work", "that will be all", "merci", "Thank you very much.",
    ])
    def test_a_word_of_thanks(self, game, line):
        assert first_contact_route(line) == {"kind": "thanks", "asked": line}
        assert ask(game, line) == AT_YOUR_SERVICE

    def test_thanks_answers_with_no_board(self):
        assert "thanks" in FIRST_CONTACT_HELP_KINDS
        assert answer_first_contact("thanks", "thanks", None) == AT_YOUR_SERVICE

    @pytest.mark.parametrize("line", ["Ney, attack Mack, thank you", "thanks for nothing, Ney attack Mack",
                                      "thank Ney for me", "Ney, scout Swabia. Thanks."])
    def test_an_order_that_says_thanks_is_still_an_order(self, line):
        found = first_contact_route(line)
        assert found is None or found["kind"] != "thanks", line

    def test_an_order_with_thanks_is_carried_out(self, game):
        reply = post(game, "Ney, scout Swabia, thank you")
        assert reply["success"] is True and "Ney scouts Swabia" in reply["message"], reply["message"]


# ═══════════════════════════════════════════════════════════════════════════
# 3. Our own marshals, and a name by itself
# ═══════════════════════════════════════════════════════════════════════════

def _card(world, name):
    return _build_marshal_card(world.marshals[name], world)


class TestOurOwnMarshals:

    @pytest.mark.parametrize("line", [
        "who is Ney", "who's Ney?", "tell me about Ney", "describe Ney", "what is Ney like",
        "tell me about Marshal Ney", "what about Ney", "what do we know about Ney",
    ])
    def test_who_is_he_is_his_generals_card(self, game, line):
        _client, world = game
        card = _card(world, "Ney")
        message = ask(game, line)
        assert message.startswith(f"Ney is {card['nature']}, Sire — "), message
        assert card["nature"] in ("Bold", "Careful", "To the letter")
        assert " He commands infantry." in message
        assert f" His gift is {card['ability_name']}: " in message
        assert f" Today: {card['strength']:,} men at Rhineland, morale {card['morale']}." in message
        assert f" His trust in you is {card['trust_value']} of 100 ({card['trust_label']})." in message
        assert message.endswith(f" His whole card is on {GENERALS}, or Alt+G while you type)."), message

    @pytest.mark.parametrize("line", ["how is Davout", "how's Davout", "how is Davout doing",
                                      "how is Marshal Davout today"])
    def test_how_is_he_leads_with_his_condition(self, game, line):
        _client, world = game
        card = _card(world, "Davout")
        message = ask(game, line)
        assert message.startswith(
            f"Davout is in good order, Sire — {card['strength']:,} men at Rhineland, morale {card['morale']}."), message
        assert f" He is {card['nature']}: " in message and GENERALS in message

    @pytest.mark.parametrize("line", ["is Davout ok", "is Davout okay?", "is Davout all right",
                                      "is Davout in good shape"])
    def test_is_he_ok_is_a_plain_yes(self, game, line):
        assert ask(game, line).startswith("Yes, Sire — Davout is in good order: ")

    def test_a_wounded_man_is_not_ok(self, game):
        _client, world = game
        world.marshals["Ney"].wounded_until_turn = int(world.current_turn) + 3
        until = int(world.current_turn) + 3
        assert ask(game, "is Ney ok").startswith(f"No, Sire — Ney is wounded until turn {until}: ")
        assert ask(game, "how is Ney").startswith(f"Ney is wounded until turn {until}, Sire — ")
        assert f"morale 100 — wounded until turn {until}." in ask(game, "who is Ney")

    @pytest.mark.parametrize("line", ["is Ney wounded", "is Ney hurt", "is Ney in trouble"])
    def test_asked_from_the_worried_side_there_is_no_yes_or_no(self, game, line):
        """"is Ney hurt" — "Yes, Sire — Ney is in good order" would read the
        wrong way round."""
        message = ask(game, line)
        assert message.startswith("Ney is in good order, Sire — "), message

    @pytest.mark.parametrize("change,words", [
        (lambda m: setattr(m, "broken", True), "broken — his corps takes no orders until it rallies"),
        (lambda m: setattr(m, "morale", 40), "low in morale"),
        (lambda m: setattr(m, "strength", 9000), "badly thinned — under half the men he began with"),
        (lambda m: setattr(m, "morale", 60), "shaken"),
    ])
    def test_how_he_is_is_read_off_his_card(self, game, change, words):
        _client, world = game
        change(world.marshals["Ney"])
        assert ask(game, "is Ney ok").startswith(f"No, Sire — Ney is {words}: ")
        assert ask(game, "how is Ney").startswith(f"Ney is {words}, Sire — ")

    def test_a_grievance_is_named(self, game):
        _client, world = game
        world.marshals["Ney"].jealous_of = "Davout"
        assert " He nurses a grievance against Davout." in ask(game, "who is Ney")
        assert " He nurses a grievance against Davout." in ask(game, "how is Ney")

    def test_a_prisoner_is_a_prisoner(self, game):
        _client, world = game
        ney = world.marshals["Ney"]
        ney.captured_by, ney.captured_turn = "Austria", 1
        for line in ("who is Ney", "how is Ney", "tell me about Ney"):
            message = ask(game, line)
            assert message.startswith("Ney is a prisoner of Austria, Sire, since turn 1 — "), message

    def test_the_emperor_is_yourself(self, game):
        message = ask(game, "who is Napoleon")
        assert message.startswith("Napoleon is yourself, Sire: his orders are your own will"), message
        assert "trust in you" not in message
        assert ask(game, "how is the Emperor").startswith("Napoleon is in good order, Sire — ")

    def test_tell_me_about_a_name_is_a_question_and_tell_him_to_is_an_order(self, game):
        subjects = _question_subjects(M.get_llm_game_state())
        assert CG.is_question("tell me about Ney", subjects) is True
        assert CG.is_question("describe Marshal Ney", subjects) is True
        assert CG.is_question("tell me about Austria", subjects) is True
        assert CG.is_question("tell Ney to attack Mack", subjects) is False
        assert CG.is_question("tell me about the weather", subjects) is False
        assert CG.is_question("tell me about Ney", None) is False        # no roster, no reading
        _client, world = game
        reply = post(game, "tell Ney to attack Mack")       # the order is carried to the field
        assert reply["success"] is True, reply["message"]
        assert "Mack" in reply["message"] and "Ney is " not in reply["message"][:40], reply["message"][:200]
        # (the suite holds the battle card's seam down: the battle is fought at once)
        assert int(world.actions_remaining) < 4 or "A pitched battle" in reply["message"]

    def test_the_older_answers_keep_their_own(self, game):
        assert ask(game, "how is Ney's morale").startswith("Ney's morale is 100")
        assert ask(game, "is Ney fortified").startswith("No, Sire — Ney — ")
        assert "awaits orders at Rhineland" in ask(game, "what is Ney doing")
        assert GENERALS not in ask(game, "how is Ney's morale")

    def test_an_enemy_commander_by_his_name(self, game):
        who = ask(game, "who is Mack")
        assert who.startswith("Mack commands for Austria, Sire — against us."), who
        for line in ("tell me about Mack", "describe Mack", "what about Mack"):
            assert ask(game, line) == who, line


class TestANameByItself:

    @pytest.mark.parametrize("line", ["tell me about Austria", "who is Austria", "what about Austria",
                                      "tell me about the Austrians", "describe Austria", "how about Austria?"])
    def test_a_court_is_how_it_stands_and_what_it_fields(self, game, line):
        stance = ask(game, "what is our relation with Austria")
        field = ask(game, "how strong is Austria")
        assert stance.startswith("Austria is at war with us") and field.startswith("Sire — Austria: ")
        assert ask(game, line) == f"{stance} In the field — {field[len('Sire — '):]}", line

    def test_a_sea_power_keeps_its_fleet(self, game):
        message = ask(game, "tell me about Britain")
        assert message.startswith("Britain is at war with us") and " At sea, the Royal Navy — " in message

    def test_our_own_court_is_our_army(self, game):
        assert ask(game, "tell me about France").startswith("The army stands at ")

    @pytest.mark.parametrize("line", ["tell me about Swabia", "what is Swabia", "what about Swabia",
                                      "describe Swabia"])
    def test_a_province_is_what_stands_in_it(self, game, line):
        there = ask(game, "what is in Swabia")
        assert there.startswith("Swabia (Bavaria): "), there
        assert ask(game, line) == there, line

    @pytest.mark.parametrize("line", ["what about attack Mack", "how about attack Mack"])
    def test_a_musing_about_an_order_is_still_a_musing(self, game, line):
        """"what about <a name>" is answered; "what about <an order>" keeps
        the what-if — nothing fought, nothing spent."""
        assert ask(game, line).startswith("Were you to give the order, Sire:")

    def test_more_than_a_name_is_not_answered_as_the_name(self, game):
        """"what about Mack's army" asks more than who Mack is: the name's own
        answer would answer a question nobody asked. Only a name and nothing
        else is let past the musing's gate."""
        from backend.ai.state_desk import classify_state_question
        assert classify_state_question("what about Mack's army", ROSTER, ["Mack"], ["Swabia"], ["Austria"]) is None
        assert classify_state_question("what about Mack", ROSTER, ["Mack"], ["Swabia"], ["Austria"]) == {
            "kind": "who_is", "subject": "Mack", "subject_type": "enemy"}
        assert "Mack commands for Austria" not in said(game, "what about Mack's army")

    def test_a_musing_with_no_name_in_it_is_left_alone(self, game):
        for line in ("what about retreat", "how about retreat"):
            _client, world = game
            message = said(game, line)
            assert "falling back" not in message
            assert not [m.name for m in world.get_player_marshals() if m.retreating]


# ═══════════════════════════════════════════════════════════════════════════
# 4. Three order readings
# ═══════════════════════════════════════════════════════════════════════════

HASTE = ["asap", "quickly", "in haste", "double quick", "as soon as possible", "pronto",
         "at once", "immediately", "now", "with all speed"]
ROSTER = ["Ney", "Davout", "Soult", "Lannes", "Murat", "Bernadotte", "Massena", "Napoleon", "Marmont"]


class TestAWordOfHasteIsNoPlace:

    @pytest.mark.parametrize("haste", HASTE)
    def test_the_march_goes_to_the_place_and_says_so(self, game, haste):
        """"murat should head for Bern asap" was carried out — and printed —
        as a march "to Bern Asap"."""
        _client, world = game
        reply = post(game, f"murat should head for Bern {haste}")
        assert reply["success"] is True, reply["message"]
        assert reply["message"].startswith("Murat begins march to Bern. "), reply["message"]
        assert world.marshals["Murat"].location == "Bern"

    @pytest.mark.parametrize("tail", HASTE + ["today", "right away", "post-haste", "without delay",
                                              "as fast as you can", "this turn", "swiftly"])
    def test_the_target_never_keeps_the_haste(self, tail):
        assert _clean_target_text(f"bern {tail}") == "bern", tail

    def test_a_name_is_not_cut(self):
        assert _clean_target_text("fast") == "fast"             # nothing before it: not a tail
        assert _clean_target_text("belfast") == "belfast"
        assert _clean_target_text("east prussia") == "east prussia"
        assert _clean_target_text("bern quickly now") == "bern"

    def test_the_everyday_words_are_set_aside_before_the_reading(self):
        for tail in ("asap", "ASAP.", "as soon as possible", "as fast as you can", "pronto", "on the double"):
            assert DD.strip_please_and_urgency(f"murat should head for Bern {tail}") == "murat should head for Bern", tail
        # the older rules' own lines are still theirs
        aside = "Lannes — Rhineland, double quick"
        assert DD.strip_please_and_urgency(aside) == aside
        assert DD.strip_please_and_urgency("Ney, march to Bern") == "Ney, march to Bern"


class TestALookIsAReconnaissance:

    @pytest.mark.parametrize("line", [
        "send Ney to have a look at Swabia", "send Ney to take a look at Swabia",
        "have Ney look at Swabia", "tell Ney to look over Swabia", "get Ney to have a good look at Swabia",
    ])
    def test_the_marshal_scouts_and_stays_where_he_is(self, game, line):
        _client, world = game
        reply = post(game, line)
        assert reply["success"] is True, (line, reply["message"])
        assert reply["message"].startswith("Ney scouts Swabia: "), reply["message"]
        assert world.marshals["Ney"].location == "Rhineland"
        assert int(world.actions_remaining) == 3

    def test_send_him_there_is_still_a_march(self, game):
        _client, world = game
        message = said(game, "send Ney to Swabia")
        assert message.startswith("Cannot move into Swabia - enemy forces present!"), message

    def test_the_rewrite_reads_only_a_look(self):
        assert DD.rewrite_send_to_look("send Ney to have a look at Swabia", ROSTER) == "Ney, scout Swabia"
        assert DD.rewrite_send_to_look("send marshal ney to take a look at the Tyrol", ROSTER) == "Ney, scout Tyrol"
        for line in ("send Ney to Swabia", "send Ney to attack Swabia", "Ney, look to your flank",
                     "send Zorglub to have a look at Swabia"):
            assert DD.rewrite_send_to_look(line, ROSTER) == line, line

    @pytest.mark.parametrize("line", ["send someone to look at Tyrol", "send somebody to have a look at Tyrol",
                                      "send a patrol to look at Tyrol"])
    def test_someone_is_whoever_the_scout_order_picks(self, game, line):
        """"send someone to look at Tyrol" asked "which marshal should act?"
        while a bare "scout Tyrol" picked one — the same order."""
        _client, world = game
        assert DD.rewrite_send_to_look(line, ROSTER) == "scout Tyrol"
        reply = post(game, line)
        assert reply["success"] is True, (line, reply["message"])
        assert " scouts Tyrol: " in reply["message"], reply["message"]
        assert int(world.actions_remaining) == 3


class TestMenForANamedMarshal:

    @pytest.mark.parametrize("line", ["get Lannes some more men", "get Lannes more men",
                                      "give Lannes 3,000 infantry", "send Lannes fresh troops",
                                      "find Marshal Lannes some recruits"])
    def test_it_is_a_levy_for_him(self, game, line):
        _client, world = game
        world.gold = 5000
        lannes = world.marshals["Lannes"]
        men, where = int(lannes.strength), lannes.location
        reply = post(game, line)
        assert reply["success"] is True, (line, reply["message"])
        assert reply["message"].startswith("Lannes recruits 3,000 infantry at "), reply["message"]
        assert int(lannes.strength) == men + 3000 and lannes.location == where

    def test_with_an_empty_treasury_it_is_refused_as_a_levy(self, game):
        message = said(game, "get Lannes some more men")
        assert message.startswith("Lannes's infantry levy: ") and "cannot parse" not in message, message

    def test_the_quantity_words_may_stack(self, game):
        message = said(game, "get me some more men")
        assert "cannot parse" not in message and "interpret" not in message, message
        assert "reinforcements" in message

    def test_a_place_after_his_name_is_a_march(self, game):
        _client, world = game
        reply = post(game, "get Lannes to Bern")
        assert reply["success"] is True and world.marshals["Lannes"].location == "Bern", reply["message"]

    def test_a_letter_is_no_levy(self, game):
        message = said(game, "send Lannes a letter")
        assert "levy" not in message and "recruits" not in message, message

    def test_the_troops_asked_for_are_no_words_an_order_begins_on(self, game):
        """The levy's quantity and troop words ("some", "more", "cavalry",
        "guns") are what is ASKED FOR, never where an order begins. Read as
        that by the addressee rule's word list (the wider run of December 16)
        they made "the cavalry, attack Mack" name nobody — and a marshal
        nobody chose fought the battle."""
        from backend.ai.routed_order_words import ROUTED_ORDER_WORDS
        for word in ("some", "more", "new", "extra", "fresh", "additional", "cavalry", "infantry",
                     "artillery", "guns", "horse", "foot", "recruits", "batteries"):
            assert word not in ROUTED_ORDER_WORDS, word
        assert {"get", "send", "find", "fetch", "give", "bring"} <= ROUTED_ORDER_WORDS
        assert CG.address_of("the cavalry, attack Mack", ROSTER) == "cavalry"
        _client, world = game
        before = _snapshot(world)
        reply = post(game, "the cavalry, attack Mack")
        assert reply.get("success") is False and _snapshot(world) == before, reply.get("message")


# ═══════════════════════════════════════════════════════════════════════════
# 5. The blind set's wordings (December 16, 2026)
# ═══════════════════════════════════════════════════════════════════════════

PLACES = ["Paris", "Lorraine", "Rhineland", "Vienna", "Swabia", "Milan", "Franche-Comte"]


class TestTheBlindSetsWordings:
    """A hundred fresh questions, written blind by two helpers who had seen
    only a description of the game, were put to the reader on December 16:
    it shrugged at 33 of the 85 real ones. For the lines here a desk already
    HAD the answer under another wording (`dd0_rewrites.rewrite_plain_question`
    and `repair_question_contractions`; the measure is in
    `docs/audits/LOCAL_PARSER_FEASIBILITY_2026_09_20.md`)."""

    @pytest.mark.parametrize("line, words", [
        ("whats my first goal", "Next goal"),
        ("wheres Ney", "Marshal Ney stands at Rhineland"),
        ("whats Ney doing", "Marshal Ney awaits orders at Rhineland"),
        ("whats morale", "Morale is the corps's heart"),
        ("why cant I attack Bernadotte is at 0 ap", "Bernadotte can attack today"),
        ("why wont Ney listen to me", "Ney's trust stands at 75 of 100"),
        ("why doesnt Ney obey", "Ney's trust stands at 75 of 100"),
    ])
    def test_a_question_typed_without_its_apostrophe(self, game, line, words):
        assert words in ask(game, line)

    def test_only_a_question_has_its_apostrophes_put_back(self):
        assert DD.repair_question_contractions("whats my goal") == "what's my goal"
        assert DD.repair_question_contractions("Wheres Ney") == "Where's Ney"
        assert DD.repair_question_contractions("why wont he, and why cant he") == "why won't he, and why can't he"
        assert DD.repair_question_contractions("why doesnt it work") == "why doesn't it work"
        assert DD.repair_question_contractions("hows Ney and whos Mack") == "how's Ney and who's Mack"
        # an order is nobody's question: it is left exactly as typed
        for order in ("Ney, dont attack Mack", "dont attack", "Ney wont wait: attack Mack", "cant"):
            assert DD.repair_question_contractions(order) == order

    @pytest.mark.parametrize("line, words", [
        ("what just happened", "The campaign has just opened"),
        ("what has just happened?", "The campaign has just opened"),
        ("which marshals are idle", "Ney at Rhineland"),
        ("which of my generals are free right now?", "Ney at Rhineland"),
        ("who has no orders", "Ney at Rhineland"),
        ("which marshals have no orders", "Ney at Rhineland"),
        ("do I have enough money", "The treasury holds 800 gold"),
        ("how much gold do I make each turn", "Net +"),
        ("how much money do we earn per turn?", "Net +"),
        ("can I see any enemies right now", "Mack at Swabia"),
        ("are there any enemies in sight", "Mack at Swabia"),
        ("what enemies can I see", "Mack at Swabia"),
        ("anyone angry at me?", "No marshal of ours nurses a grievance"),
        ("who is upset with me", "No marshal of ours nurses a grievance"),
        ("which marshal is best for attacking Mack", "For an assault, Ney"),
        ("who is best to attack", "For an assault, Ney"),
        ("am I blockaded", "The blockade costs us 175 gold a turn"),
        ("are my ports blockaded?", "The blockade costs us 175 gold a turn"),
    ])
    def test_a_plain_wording_of_a_question_the_desk_answers(self, game, line, words):
        assert words in ask(game, line)

    def test_a_blockade_asked_of_by_its_court(self, game):
        """And the reply is a sentence: the ledger's note is a clause, and it
        ended the reply as "… 90 more. trade halved by enemy ships"."""
        assert ask(game, "has Britain blockaded any of my ports") == (
            "The blockade costs us 175 gold a turn in trade, Sire (trade halved by enemy ships), "
            "and the Admiralty 90 more.")

    def test_a_rule_asked_with_what_happens_after_it(self, game):
        message = ask(game, "whats trust and what happens if it gets low")
        assert message.startswith("Trust is a marshal's confidence in you")
        assert DD.rewrite_plain_question("what is trust and what happens if it gets low", ROSTER, PLACES) == "what is trust"
        assert DD.rewrite_plain_question("what is morale and how does it work", ROSTER, PLACES) == "what is morale"

    @pytest.mark.parametrize("line, words", [
        ("Lannes strength?", "Marshal Lannes commands 18,000 men"),
        ("Soult's men?", "Marshal Soult commands 30,000 men"),
        ("what's Lannes's strength", "Marshal Lannes commands 18,000 men"),
        ("Ney morale", "Ney's morale is 100"),
        ("what's Massena doing in Italy", "Marshal Massena awaits orders at Milan"),
        ("what is Massena up to in Italy", "Marshal Massena awaits orders at Milan"),
    ])
    def test_a_marshal_asked_of_tersely_or_with_a_place_after_him(self, game, line, words):
        assert words in ask(game, line)

    @pytest.mark.parametrize("line, words", [
        ("do I see any enemy near Lorraine", "enemy corps within a march of Lorraine, Sire: Mack of Austria at Swabia"),
        ("are there enemies near Rhineland", "enemy corps within a march of Rhineland, Sire: Mack of Austria at Swabia"),
        ("what threatens Paris", "No enemy corps in our sight stands at or beside Paris"),
        ("is anything threatening Paris", "No enemy corps in our sight stands at or beside Paris"),
        ("is anything dangerous near Paris", "it looks safe today"),
        ("is there danger near Paris", "it looks safe today"),
        ("how close is Vienna", "Vienna lies 7 marches from Paris"),
        ("how near is Vienna?", "Vienna lies 7 marches from Paris"),
    ])
    def test_a_province_asked_of_in_plain_words(self, game, line, words):
        assert words in ask(game, line)

    def test_two_corps_are_never_corpses(self, game):
        from backend.display_names import plural
        assert "corpses" not in ask(game, "how many enemies are near Lorraine")
        assert plural(2, "enemy corps") == "2 enemy corps" and plural(1, "enemy corps") == "1 enemy corps"
        assert plural(3, "wounded man") == "3 wounded men"
        assert plural(2, "naval yard") == "2 naval yards" and plural(2, "march") == "2 marches"

    @pytest.mark.parametrize("line, words", [
        ("what's a coalition", "A coalition forms when"),
        ("what's a fort", "A fortification"),
        ("what's morale", "Morale is the corps's heart"),
        ("why won't Ney listen to me", "Ney's trust stands at 75 of 100"),
        ("why won't my marshals obey me", "Their trust, Sire: Bernadotte 40"),
        ("why wont my marshal obey me", "Their trust, Sire: Bernadotte 40"),
    ])
    def test_three_wordings_the_state_desk_now_reads(self, game, line, words):
        assert words in ask(game, line)

    @pytest.mark.parametrize("line", [
        "Ney, march to Lorraine", "Ney, attack Mack", "scout Swabia", "end turn",
        # the WHOLE line must be the question: more than it, and it is left as typed
        "which marshals are idle and where", "do I have enough money to recruit",
        "what just happened to Ney", "is anyone angry at me about Spain", "how close is Vienna to Paris",
        "Lannes strength and morale", "Ney, strength", "what is Massena doing", "how far is Vienna",
        "is Paris safe", "who is idle", "what happened last turn",
    ])
    def test_an_order_and_a_longer_question_are_left_as_typed(self, line):
        assert DD.rewrite_plain_question(line, ROSTER, PLACES) == line

    def test_the_table_says_each_wording_in_the_desks_own_words(self):
        """The rewrite itself, row by row (the replies above are the proof it lands)."""
        said_as = lambda line: DD.rewrite_plain_question(line, ROSTER, PLACES)  # noqa: E731
        assert said_as("what just happened") == "what happened"
        assert said_as("which marshals are idle") == "who is idle"
        assert said_as("do we have enough gold?") == "how much gold do I have"
        assert said_as("how much gold do I make a turn") == "what is my income"
        assert said_as("do we see any enemies") == "where is the enemy"
        assert said_as("is anybody mad at me") == "is anyone unhappy"
        assert said_as("which general is best at storming a fort") == "who is my best attacker"
        assert said_as("are we under blockade") == "is there a blockade"
        assert said_as("ney's numbers") == "how strong is Ney"
        assert said_as("marshal ney morale?") == "how is Ney's morale"
        assert said_as("what's ney doing over in swabia") == "what is Ney doing"
        assert said_as("can we see any enemy close to the rhineland") == "how many enemies are near Rhineland"
        assert said_as("who is threatening franche-comte") == "who is threatening Franche-Comte"
        assert said_as("is there any danger around milan?") == "is Milan safe"
        assert said_as("how near is paris") == "how far is Paris"
        assert said_as("is anything threatening Paris") == "who is threatening Paris"
        # a province the board does not know is nobody's row
        assert said_as("how close is Atlantis") == "how close is Atlantis"
        assert said_as("what threatens Narnia") == "what threatens Narnia"

    def test_another_boards_names_are_read_afresh(self):
        """The rows are compiled once for a board's names and kept (the
        read-back asks on every keystroke) — and compiled again for another's."""
        assert DD.rewrite_plain_question("how close is Vienna", ROSTER, ["Paris"]) == "how close is Vienna"
        assert DD.rewrite_plain_question("how close is Vienna", ROSTER, PLACES) == "how far is Vienna"
        assert DD.rewrite_plain_question("Lannes strength?", ["Ney"], PLACES) == "Lannes strength?"
        assert DD.rewrite_plain_question("Lannes strength?", ROSTER, PLACES) == "how strong is Lannes"

    def test_a_board_with_no_names_rewrites_nothing(self):
        """No roster and no map (a world before its board is read): a row that
        wants a name has none to find, and never answers for an empty one."""
        for line in (" morale", " strength?", "what is  strength", "how close is  ?", "what threatens  "):
            assert DD.rewrite_plain_question(line, [], []) == line

    def test_the_rewrites_ride_the_parsers_own_list(self):
        rows = DD.apply_all("whats my first goal", ROSTER, ["Mack"], PLACES)
        assert [r[0] for r in rows] == ["repair_question_contractions"]
        rows = DD.apply_all("whats Massena doing in Italy", ROSTER, ["Mack"], PLACES)
        assert [r[0] for r in rows] == ["repair_question_contractions", "rewrite_plain_question"]
        assert rows[-1][2] == "what is Massena doing"


# ═══════════════════════════════════════════════════════════════════════════
# 6. The rows filed (docs/BUG_FIXES.md, S16-1 … S16-16), CLOSED at Session
#    FUN-6 (December 19–20, 2026): each test is its row's done-when, its
#    strict-xfail marker off. More lines and the siblings are pinned in
#    `tests/test_fun6_the_typed_line_part_2.py`.
# ═══════════════════════════════════════════════════════════════════════════

class TestTheRowsFiled:
    """Each is the row's own behaviour test, closed at Session FUN-6."""

    def test_why_did_i_lose_a_province(self, game):
        """S16-1: from the record — who took it, when, by a battle or not —
        or plainly that the record holds no loss of it."""
        _client, world = game
        message = said(game, "why did I lose Swabia")
        assert SHRUG not in message and "never ours" in message, message
        # a loss crafted on the record: Lorraine taken by Austria
        world.get_region("Lorraine").controller = "Austria"
        world.log_event({"type": "battle", "location": "Lorraine", "outcome": "attacker_victory",
                         "attacker_nation": "Austria", "defender_nation": "France"})
        world.log_event({"type": "region_captured", "region": "Lorraine", "captured_by": "Austria",
                         "captured_from": "France", "method": "secure"})
        message = said(game, "why did I lose Lorraine")
        turn = int(world.current_turn)
        assert "Austria" in message and f"turn {turn}" in message and "after a battle" in message, message

    def test_what_is_going_on_in_a_country(self, game):
        """S16-2: Italy is no single province — named, with what stands there."""
        message = said(game, "what is going on in Italy")
        assert SHRUG not in message and "Milan" in message and "Massena" in message, message

    def test_which_marshal_should_i_use(self, game):
        """S16-3: "for what?" with the choices, each with a man by name."""
        message = said(game, "which marshal should I use")
        assert SHRUG not in message and "For what" in message, message
        assert sum(name in message for name in ROSTER) >= 2, message

    def test_a_cheeky_line_is_answered_in_character(self, game):
        """S16-4: a reply in one line, free, in Berthier's own voice."""
        _client, world = game
        before = _snapshot(world)
        reply = post(game, "you are a fool, Berthier")
        assert _snapshot(world) == before
        assert reply.get("success") is True, reply.get("message")
        message = str(reply.get("message") or "")
        assert "Berthier" in message and "\n" not in message.strip(), message

    def test_a_strait_named_as_a_place_to_march_to(self, game):
        """S16-5: no province — its two shores, and open or closed to us."""
        message = said(game, "Ney, march to the Strait of Messina")
        assert "could not make out a destination" not in message and "Strait of Messina" in message
        assert "Rome" in message and "Naples" in message, message
        assert "is closed" in message or "is open" in message, message

    @pytest.mark.parametrize("line, words", [
        ("how do I recruit", "recruit"), ("how do I move", "march"),
        ("how do I get gold", "gold"), ("how do I end my turn", "End Turn"),
    ])
    def test_how_do_i_recruit_is_a_short_answer(self, game, line, words):
        """S16-6: two or three sentences naming the order and the button."""
        message = said(game, line)
        assert len(message) <= 700 and words.lower() in message.lower(), message

    def test_how_do_i_make_peace_names_the_way(self, game):
        """S16-6: the Diplomacy button, the court, the offer."""
        message = said(game, "how do I make peace")
        assert len(message) <= 700 and "Diplomacy" in message and "END THE WAR" in message, message

    def test_an_allys_corps_is_not_behind_the_fog(self, game):
        """S16-7: a court at peace — the desk says what the map shows."""
        _client, world = game
        assert not world.is_at_war("France", "Bavaria")
        message = said(game, "how strong is Bavaria")
        assert "last reported" not in message and "no word of" not in message
        from backend.game_logic.intel_surfaces import in_sight
        shown = [m.name for m in world.marshals.values()
                 if m.nation == "Bavaria" and int(m.strength) > 0 and in_sight(world, "France", m)]
        assert shown and any(name in message for name in shown), (shown, message)

    def test_a_bare_retreat_asks_before_the_whole_army_falls_back(self, game):
        """S16-8: one question naming the corps it would pull back; nothing
        moves until it is answered."""
        _client, world = game
        before = _snapshot(world)
        reply = post(game, "retreat")
        assert reply.get("state") == "awaiting_clarification", reply.get("message")
        assert not [m.name for m in world.get_player_marshals() if m.retreating]
        after = _snapshot(world)
        assert after.pop("dialogue") == "command_clarification"  # the question stands
        before.pop("dialogue")
        assert after == before
        message = str(reply.get("message") or "")
        assert "Ney" in message and "'Ney, retreat'" in message, message

    @pytest.mark.parametrize("line, words", [
        ("is Ney safe", "Ney"), ("where are my allies", "Bavaria"),
        ("what should my goal be", "goal"),
    ])
    def test_three_more_plain_questions(self, game, line, words):
        message = said(game, line)
        assert SHRUG not in message and words.lower() in message.lower(), message

    # ── the blind set of December 16: the lines that need an answer WRITTEN ──

    @pytest.mark.parametrize("line", ["what is fog of war", "what does fog of war mean here",
                                      "why can't I see the enemy army"])
    def test_what_fog_of_war_is(self, game, line):
        """S16-10: what is seen, what a scout or a watchtower adds."""
        message = said(game, line)
        assert SHRUG not in message and "scout" in message and "watchtower" in message, message

    @pytest.mark.parametrize("line, natures", [
        ("what does Bold mean for a marshal", ["Bold"]),
        ("what does Bold vs Careful actually do", ["Bold", "Careful"]),
        ("what do the natures mean", ["Bold", "Careful", "To the letter"]),
    ])
    def test_what_a_marshals_nature_means(self, game, line, natures):
        """S16-11: what each nature asked of does in play, from the figures the
        game applies (`personality_modifiers`), and which of ours have it."""
        message = said(game, line)
        assert SHRUG not in message, message
        for nature in natures:
            assert f"{nature} —" in message, (nature, message)
        assert "%" in message and "Ours:" in message, message

    @pytest.mark.parametrize("line", ["how are my supplies", "are my troops getting enough supply"])
    def test_whether_the_army_is_fed(self, game, line):
        """S16-12: where the province cannot feed them and what it costs, or
        that every corps is fed."""
        message = said(game, line)
        assert SHRUG not in message, message
        assert "short of supply" in message or "is fed" in message, message

    @pytest.mark.parametrize("line, side", [("who is the weakest enemy general", "foe"),
                                            ("which of my guys is the tiredest", "ours")])
    def test_the_weakest_and_the_most_worn(self, game, line, side):
        """S16-13: named; the enemy's side through the fog."""
        _client, world = game
        message = said(game, line)
        assert SHRUG not in message, message
        if side == "ours":
            assert any(name in message for name in ROSTER), message
        else:
            from backend.game_logic.intel_surfaces import in_sight
            seen = [m.name for m in world.marshals.values()
                    if world.is_at_war("France", m.nation) and in_sight(world, "France", m)]
            hidden = [m.name for m in world.marshals.values()
                      if world.is_at_war("France", m.nation) and m.name not in seen]
            assert any(name in message for name in seen), message
            assert not any(name in message for name in hidden), message

    @pytest.mark.parametrize("line", ["is Austria stronger than me", "how strong is Austria compared to me"])
    def test_a_court_weighed_against_us(self, game, line):
        """S16-14: our army's size beside what is seen of theirs."""
        _client, world = game
        ours = f"{sum(int(m.strength) for m in world.get_player_marshals()):,}"
        message = said(game, line)
        assert SHRUG not in message and ours in message and "Austria" in message, message

    @pytest.mark.parametrize("line", ["any forts in Rhineland?", "any forts in rhineland",
                                      "is Rhineland fortified"])
    def test_whether_a_province_has_a_fort(self, game, line):
        """S16-15: whether there is one, and its state."""
        message = said(game, line)
        assert SHRUG not in message and "Rhineland" in message and "fortification" in message, message

    def test_who_threatens_me(self, game):
        """S16-16: the enemy in view that can reach our soil or corps."""
        message = said(game, "who threatens me")
        assert SHRUG not in message and "Mack" in message, message
