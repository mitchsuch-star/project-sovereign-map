"""Row FUN, Session FUN-B4 — "the hand on the defence" (November 30, 2026).
`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6 (§11 the landing record); the
plan the user approved that day; `SYSTEMS_REFERENCE.md` §246.

A pitched battle (50,000 men or more) that begins WHILE THE TURN TURNS and that
the player's marshal LEADS — the enemy falls on a corps of his, or his marshal
attacks at the end of a march, on his task or on his own — opens with his card
and stops for his words, as a battle he orders does (FUN-B2). End Turn fights
the turn ahead on a copy of the board and stops at that battle's door; after
his last word the turn goes on — to the next such battle's card, or to its end,
and then the real turn runs once with every hand at its door.

1. The seam, the hold-list, and the count measured and not kept.
2. The defender's field (no world): no break-off; his own left and right.
3. The turn waits — on a served 1805 board: the card, nothing else moves, no
   calling it off, the turn goes on, two battles in one turn, the battle named
   on every answer, a lost reply given again.
4. The turn is the turn: "Leave it" is the turn with the seam down, board for
   board (rule 1(b)); a turn fought ahead leaves no trace and writes no save.
5. The battle shown is the battle applied (rule 2).
6. The door, alone: the real turn never stops; a halt only on the look-ahead's
   copy; no door inside a look; when a turn may wait.
7. The old roads stand: FUN-B2's card for an order; an enemy attack outside a
   turn is no door.
8. The instruments: the driver settles the turn's cards; the release smoke
   answers one; the harvest keeps only the battles applied.
9. What the screen and Help & Keys say (the client's source; the window's own
   claims are `tests/test_funb4_the_defence_on_screen.py`).

The suite holds the field DOWN (`tests/conftest.py`, INK_IRON_FIELD=0); every
road test here raises it for itself.
"""
from __future__ import annotations

import contextlib
import io
import json
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands.parser import CommandParser
from backend.game_logic import battle_field as bf
from backend.game_logic import battle_hand as bh
from backend.game_logic import battle_report
from backend.game_logic import intel_surfaces
from backend.game_logic import jealousy
from backend.models.world_state import WorldState
from tests._funb4_seams import FUNB4_SEAM_FUNCTIONS, FUNB4_SEAMS_BY_ROW, FUNB4_SEAMS_DOWN, FUNB4_SHIPPED_UP
from tests._oct27_seams import OCT27_SEAMS_DOWN, hold_down
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends


@pytest.fixture(autouse=True)
def _fun_b4s_own_defence(monkeypatch):
    """Row FUN, FUN-B6 (December 6-7, 2026). This file pins the hand on the
    defence AS FUN-B4 BUILT IT.
    FUN-B6's seams (December 6-7, 2026 — of the decisive blow, the general
    and Ulm only the gun corps' share and the cover of a retreat stayed; the
    rest was measured, missed its marks and was taken out) are held down here
    too: their own promises are read in `tests/test_funb6_a_further_gun_corps.py`
    and `tests/test_funb6_the_cover_of_a_retreat.py`."""
    from tests._funb6_seams import FUNB6_SEAMS_DOWN
    hold_down(monkeypatch, FUNB6_SEAMS_DOWN)

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _post(client, path, body):
    with _quiet():
        return client.post(path, json=body).json()


def _plain(obj):
    return f"<{type(obj).__name__}>"


def _state(world) -> str:
    """The whole board as it would be saved — each notice's id (a uuid4, drawn
    afresh on every run of the same turn) set aside."""
    state = json.loads(json.dumps(world.to_dict(), sort_keys=True, default=_plain))
    for row in state.get("notifications") or []:
        if isinstance(row, dict) and "id" in row:
            row["id"] = "-"
    state.pop("saved_at", None)
    return json.dumps(state, sort_keys=True)


def _end_turn(client):
    return _post(client, "/command", {"command": "end turn", "typed": True})


def _answer(client, action, block=None, **body):
    payload = dict({"action": action}, **body)
    if block is not None:
        payload["battle_id"] = block.get("battle_id")
    return _post(client, "/battle_hand", payload)


def _settle(client, reply, how="leave"):
    """Answer every card and stop of the turn until the turn's own reply."""
    for _ in range(40):
        block = reply.get("battle_hand")
        if not block:
            return reply
        if how == "leave":
            reply = _answer(client, "leave", block)
        elif block.get("state") == "card":
            reply = _answer(client, "fight", block)
        else:
            reply = _answer(client, "word", block, word={"word": "stand", "part": ""})
    raise AssertionError("the turn never came back from its cards")


# ═══════════════════════════════════════════════════════════════════════
# 1. The seam
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeam:

    def test_the_seam_is_a_function_and_ships_up(self):
        assert FUNB4_SHIPPED_UP == ("TURN",) and set(FUNB4_SEAMS_BY_ROW) == {"TURN"}
        for _row, module, name in FUNB4_SEAM_FUNCTIONS:
            owner = __import__(module, fromlist=[name])
            assert callable(getattr(owner, name)) and getattr(owner, name)() is True

    def test_every_recorded_board_replays_with_it_down(self):
        assert set(FUNB4_SEAMS_DOWN) <= set(OCT27_SEAMS_DOWN)
        for name in ("test_funb2_the_hand_on_the_field.py", "test_funb3_the_roads_to_the_field.py"):
            assert "FUNB4_SEAMS_DOWN" in (REPO / "tests" / name).read_text(encoding="utf-8"), name

    def test_the_count_was_measured_and_not_kept(self):
        """The approved plan's decision 1 (the 50,000 count taking in the corps
        standing in the province): kept only inside 23–28 on all three runs. It
        read 18 / 28 / 28, so its code went (golden rule 9) and the record stays."""
        record = json.loads((REPO / "tools" / "_funb4_band_count_2026_11_30.json").read_text(encoding="utf-8"))
        assert record["arms"]["ALL"]["CMD-H"] == 18 and record["arms"]["ALL"]["_holds"] is False
        assert record["arms"]["B3"]["_reproduces"] is True
        assert record["_verdict"].startswith("THE COUNT IS NOT KEPT")
        assert not hasattr(bf, "a_pitched_battle_counts_every_corps")
        assert "_engaged_men" not in (REPO / "backend" / "game_logic" / "battle_hand.py").read_text(encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════
# 2. The defender's field
# ═══════════════════════════════════════════════════════════════════════

def _row(name, men, lead=False, arm="infantry", nature="", nation="France", sovereign=False):
    return {"name": name, "nation": nation, "men": men, "arm": arm, "nature": nature,
            "nature_shown": "", "morale": 90, "rout_at": 25, "lead": lead,
            "sovereign": sovereign, "late": False}


def _defence(seed=3):
    """Charles falls on Massena; the player commands the DEFENCE and has not
    yet spoken at the first stop."""
    setup = {"hours": 8, "block_men": 8000, "region": "Milan", "terrain": "plains",
             "attacker": [_row("ArchdukeCharles", 70000, lead=True, nature="cautious", nation="Austria")],
             "defender": [_row("Massena", 26000, lead=True, nature="aggressive"),
                          _row("Teulie", 9000, nature="literal")],
             "hand": {"attacker": {"points": 2}, "defender": {"points": 2, "ask": True}}}
    return bf.fight(setup, (70000, 35000), (70000.0, 40000.0), (1.0, 1.0), rng=random.Random(seed))


class TestTheDefendersField:

    def test_the_field_keeps_the_hand_for_the_defender(self):
        record = _defence()["record"]
        assert record["hand"]["asks"] == "defender" and record["hand"]["halted"] == 3
        assert bh._asks(record) == "defender"

    def test_a_defenders_stop_offers_no_break_off(self):
        """Only the attacker can break off: the defender's stop does not offer a
        word he can never give."""
        words = {row["word"] for row in _defence()["record"]["hand"]["offer"]}
        assert "break_off" not in words and {"stand", "leave", "reserve"} <= words

    def test_the_wings_are_named_in_his_own_frame_and_laid_as_he_sees_them(self):
        offer = [{"word": "reserve", "part": part, "ok": 1, "why": "", "price": 1}
                 for part in bf.PARTS]
        kinds = bh._kinds(offer, {"left": "Massena", "right": "Teulie"}, side=1)
        places = [row["place"] for row in kinds[0]["parts"]]
        parts = [row["part"] for row in kinds[0]["parts"]]
        # the field's right is his own left, and is laid first; the wire keeps the field's name
        assert parts == ["right", "centre", "left"]
        assert places == ["Left — Teulie", "Centre", "Right — Massena"]
        attacker = bh._kinds(offer, {}, side=0)
        assert [row["place"] for row in attacker[0]["parts"]] == ["Left", "Centre", "Right"]

    def test_the_plans_say_his_own_left(self):
        plans = {(p["weight"], p["mode"]): p for p in bh._plans("Massena", [3, 6], side=1)}
        assert plans[("left", "attack")]["label"] == "Attack on the right"
        assert plans[("right", "receive")]["label"] == "Receive, then strike on the left"
        assert bh._plans("Ney", [3, 6])[1]["label"] == "Attack on the left"   # the attacker's as before


# ═══════════════════════════════════════════════════════════════════════
# 3. The turn waits — a served 1805 board, the field raised
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def road():
    """The shipped 1805 board behind the real app, on the default seed and on a
    rolled one (austerlitz), the field raised for this module."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    mp.setenv("INK_IRON_FIELD", "1")
    prior = (M.world, M.game_state.get("world"), M.parser)
    snaps = {}
    with _quiet():
        for seed in ("historical", "austerlitz"):
            M._reset_world_state(seed=seed)
            snaps[seed] = json.dumps(M.world.to_dict(), default=str)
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
    """`board(seed)` lays a fresh copy of that opening board (the field up, the
    dice set) and returns the client; the default seed is laid at once."""
    monkeypatch.setenv("INK_IRON_FIELD", "1")
    client, snaps = road

    def lay(seed="historical"):
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(snaps[seed])))
            M.parser = CommandParser(use_real_llm=False)
        PP.invalidate()
        random.seed(1805)
        return client

    lay()
    return lay


class TestTheTurnWaits:

    def test_a_key_battle_the_enemy_brings_waits_for_the_players_card(self, board):
        """The pin FUN-B2 homed (a strict xfail in `test_funb2_the_hand_on_the_
        field.py` until today), promoted and driven through End Turn: Charles
        falls on Massena at Milan as turn 1 turns — and the battle waits for the
        player's card. Nothing of the turn has happened."""
        client = board()
        before = _state(M.world)
        reply = _end_turn(client)
        block = reply.get("battle_hand")
        assert reply.get("success") is True and isinstance(block, dict), reply.get("message")
        assert block["state"] == "card" and block["in_turn"] is True and block["player_side"] == "defender"
        assert block["lead"] == "Massena" and block["enemy"] == "ArchdukeCharles"
        assert block["battle_id"].startswith("turn-1-") and block["can_cancel"] is False
        assert "falls on Massena" in block["message"] and "turn_ended" not in reply
        assert bh.waits(M.world) and int(M.world.current_turn) == 1
        # the board as it stood: nothing of the turn happened — the one line written is
        # the order's own history line, as every typed End Turn writes it (seam down too)
        after = json.loads(_state(M.world))
        history = after.pop("command_history")
        was = json.loads(before)
        assert was.pop("command_history") == history[:-1] and history[-1]["action"] == "end_turn"
        assert after == was

    def test_the_card_tells_nothing_of_the_attackers_army(self, board):
        block = _end_turn(board())["battle_hand"]
        record = block["record"]
        assert all(b.get("side") != "attacker" for b in record["blocks"].values())
        assert record["sides"]["attacker"] == {"corps": [], "lead": ""}
        assert [c["name"] for c in block["corps"]] == ["Massena"]
        assert "attacker" not in (record.get("hand") or {}).get("points", {})

    def test_everything_else_waits(self, board):
        client = board()
        block = _end_turn(client)["battle_hand"]
        for line in ("Ney, drill", "end turn"):
            refused = _post(client, "/command", {"command": line, "typed": True})
            assert refused.get("success") is False and refused["battle_hand"]["battle_id"] == block["battle_id"], line
        saved = _post(client, "/save", {"filename": "funb4_mid_wait"})
        assert saved.get("success") is False and saved.get("battle_hand")
        assert int(M.world.current_turn) == 1 and bh.waits(M.world)

    def test_the_cheat_waits_too(self, board, monkeypatch):
        """FUN-B2 lets the cheat pass while an ORDER waits; a battle of the turn
        refuses it (the review): the turn it waits in is fought again from the
        board as it stands, and a cheat would move that board."""
        called = []
        monkeypatch.setattr(type(M.executor._meta), "_execute_cheat",
                            lambda self, command, game_state: (called.append(dict(command)),
                                                               {"success": True, "message": "done"})[1])
        client = board()
        _post(client, "/command", {"command": "cheat give_dp 1", "typed": True})
        assert len(called) == 1                                # the typed road reaches the cheat
        block = _end_turn(client)["battle_hand"]
        refused = _post(client, "/command", {"command": "cheat give_dp 1", "typed": True})
        assert refused.get("success") is False and refused["battle_hand"]["battle_id"] == block["battle_id"]
        assert len(called) == 1 and bh.waits(M.world)

    def test_it_cannot_be_called_off(self, board):
        client = board()
        block = _end_turn(client)["battle_hand"]
        refused = _answer(client, "cancel", block)
        assert refused.get("success") is False and "cannot be called off" in refused["message"]
        assert "Massena" in refused["message"] and bh.waits(M.world)

    def test_the_turn_goes_on_after_his_last_word(self, board):
        client = board()
        block = _end_turn(client)["battle_hand"]
        reply = _answer(client, "leave", block)
        assert reply.get("success") is True and not reply.get("battle_hand")
        assert reply.get("turn_ended") == 1 and int(M.world.current_turn) == 2
        assert len(reply["hand_battles"]) == 1 and reply["battle_hand_done"]["region"] == "Milan"
        assert reply["battle_hand_done"]["battlefield"]["timeline"]   # the whole day, played on to its end
        assert not bh.waits(M.world) and getattr(M.world, "_turn_hands", None) is None
        assert reply.get("morning_dispatch") is not None or reply.get("events")

    def test_two_battles_in_one_turn_come_one_after_another(self, board):
        client = board()
        _settle(client, _end_turn(client))                     # turn 1 (one card)
        first = _end_turn(client)["battle_hand"]               # turn 2: Milan, then Franconia
        assert first["battle_id"].startswith("turn-2-") and first["region"] == "Milan"
        middle = _answer(client, "leave", first)
        second = middle["battle_hand"]
        assert second["battle_id"] != first["battle_id"] and second["region"] == "Franconia"
        assert middle["battle_hand_done"]["region"] == "Milan"          # the first played on to its end first
        assert "turn_ended" not in middle and int(M.world.current_turn) == 2
        last = _answer(client, "leave", second)
        assert last.get("turn_ended") == 2 and len(last["hand_battles"]) == 2
        assert [t["region"] for t in last["hand_battles"]] == ["Milan", "Franconia"]
        assert last["battle_hand_done"]["region"] == "Franconia"

    def test_an_answer_for_another_battle_is_refused_with_the_card_that_waits(self, board):
        """The panel takes no second press before its answer, so the client sends
        an answer again only after its reply was lost ("Press again"): while the
        next battle still waits at its card, that reply is given again — with the
        end of the battle just given, which would otherwise go unseen (the review).
        Once the next battle is fought, an answer for the first is refused."""
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        middle = _answer(client, "leave", first)
        second = middle["battle_hand"]
        again = _answer(client, "leave", first)                # the reply was lost: sent again
        assert again.get("success") is True and again["battle_hand"]["battle_id"] == second["battle_id"]
        assert again["battle_hand_done"]["region"] == "Milan" and bh.waits(M.world)
        _answer(client, "fight", second)                       # the second battle is fought
        stray = _answer(client, "leave", first)
        assert stray.get("success") is False and stray["message"] == bh.OTHER_BATTLE
        assert stray["battle_hand"]["battle_id"] == second["battle_id"] and bh.waits(M.world)

    def test_a_lost_reply_is_given_again_and_the_turn_is_not_ended_twice(self, board):
        client = board()
        block = _end_turn(client)["battle_hand"]
        reply = _answer(client, "leave", block)
        again = _answer(client, "leave", block)                # the same answer, sent again
        assert again.get("turn_ended") == reply.get("turn_ended") == 1
        assert int(M.world.current_turn) == 2

    def test_a_battle_put_away_unreached_asks_once_what_stands(self, board):
        """(the review) The client puts away the window of a battle of the turn
        whose answer never reached the game, and asks ONCE with "look" what
        stands: the game had applied it — the turn's reply comes (the battle's
        end, then the report), as the lost reply would have brought it."""
        client = board()
        block = _end_turn(client)["battle_hand"]
        reply = _answer(client, "leave", block)                # applied; its reply lost on the way
        asked = _answer(client, "look", block)
        assert asked.get("turn_ended") == reply.get("turn_ended") == 1 and asked.get("battle_hand_done")
        source = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        tail = source.split("func _on_battle_diorama_dismissed(", 1)[1].split("\nfunc ", 1)[0]
        assert 'put_away.begins_with("turn-")' in tail and '"action": "look"' in tail
        host = (SCRIPTS / "battle_field_host.gd").read_text(encoding="utf-8")
        assert "_put_away_battle = _hand_battle_id" in host.split("func _on_close_pressed(", 1)[1].split("\nfunc ", 1)[0]

    def test_a_look_that_sends_no_card_keeps_the_card_he_laid(self, board):
        """(the check of the review's fixes) The client asks what stands after a
        lost reply with a 'look' that sends no card: the card he laid stays as he
        laid it — only a card sent replaces it."""
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        _answer(client, "look", first, card={"weight": "centre", "mode": "receive"})
        asked = _answer(client, "look", first)
        assert asked.get("success") is True and asked["battle_hand"]["battle_id"] == first["battle_id"]
        card = bh.pending(M.world)["card"]
        assert card["weight"] == "centre" and card["mode"] == "receive"
        _answer(client, "look", first, card={})                # a card sent, empty: it replaces it
        assert bh.pending(M.world)["card"]["weight"] == ""

    def test_a_question_the_turn_raised_rides_the_turns_reply(self, board, monkeypatch):
        """After the last word, a question the turn raised — a capture choice when
        an occupation completes in the night (`meta_executor`, Phase 6.2.F) — is
        returned whole, as a typed End Turn returns it (`/command`'s stage 13),
        never dropped by the ordinary reply's build; and kept for a lost reply."""
        board()
        capture = {"region": "Bavaria", "marshal": "Ney"}
        monkeypatch.setattr(M, "_execute_through_the_day", lambda parsed: {
            "success": True, "message": "The turn turns.", "turn_ended": 1,
            "pending_capture_choice": True, "capture_data": capture})
        reply = M._the_turn_goes_on("turn-1-1")
        assert reply.get("pending_capture_choice") is True and reply.get("capture_data") == capture
        assert reply.get("turn_ended") == 1
        assert bh.kept_reply(M.world, "turn-1-1") is reply


# ═══════════════════════════════════════════════════════════════════════
# 4. The turn is the turn
# ═══════════════════════════════════════════════════════════════════════

def _process():
    from backend import errors
    return (random.getstate(), battle_report.hold_rotation(), list(intel_surfaces.SIGHTINGS_SCANS),
            list(jealousy._GLORY_PLACE), errors._TALLY.copy(), set(errors._SPOKEN),
            getattr(M.executor, "_pending_square_break", None), getattr(M.executor, "_current_sortie", None))


class TestTheTurnIsTheTurn:

    @pytest.mark.parametrize("seed", ["historical", "austerlitz"])
    def test_leave_is_the_turn_with_the_seam_down_board_for_board(self, board, monkeypatch, seed):
        """Rule 1(b): every card answered "Leave it to <marshal>" — three turns,
        their cards among them — is the turn with the seam down, board for board
        and dice for dice."""
        client = board(seed)
        up = []
        for _ in range(3):
            _settle(client, _end_turn(client))
            up.append((_state(M.world), random.getstate()))
        client = board(seed)
        hold_down(monkeypatch, FUNB4_SEAMS_DOWN)
        down = []
        for _ in range(3):
            reply = _end_turn(client)
            assert not reply.get("battle_hand")
            down.append((_state(M.world), random.getstate()))
        assert [u[0] == d[0] for u, d in zip(up, down)] == [True, True, True]
        assert [u[1] == d[1] for u, d in zip(up, down)] == [True, True, True]

    def test_the_turn_fought_ahead_is_the_real_turn(self, board, monkeypatch):
        """Rule 1(a) on the built road (the review): with no battle asking for a
        card, the turn fought ahead on its copy ends on the very board the real
        turn then ends on — each notice's id (a fresh uuid4 on any run) aside."""
        board()
        monkeypatch.setattr(bh, "_asks", lambda record: "")    # no door of this turn stops it
        meta = M.executor._meta
        real_body = type(meta)._execute_end_turn.__wrapped__
        boards = []

        def body(meta_, command_, game_state_):
            out = real_body(meta_, command_, game_state_)
            boards.append((game_state_["world"] is M.world, _state(game_state_["world"])))
            return out

        bh.through_the_turn(body, meta, {"action": "end_turn"}, M.game_state)
        assert [real for real, _board in boards] == [False, True]
        assert boards[0][1] == boards[1][1]

    def test_a_turn_fought_ahead_leaves_no_trace_outside_the_board(self, board):
        """The turn fought ahead, alone (`_look_ahead`, the undecorated End Turn
        on a copy): it stops at Charles's attack on Massena, and the board, the
        dice, Berthier's rotation, the sightings counter, the glory note, the
        error log's counters and the executor's stamps are as they were."""
        board()
        meta = M.executor._meta
        body = type(meta)._execute_end_turn.__wrapped__
        command = {"action": "end_turn"}
        record = bh._turn_record(M.world, meta, command)
        before, board_before = _process(), _state(M.world)
        halted, ahead = bh._look_ahead(body, meta, command, M.game_state, M.world, record)
        assert halted is not None and halted["side"] == "defender" and halted["lead"] == "Massena"
        assert ahead["world"] is not M.world and ahead["doors"] >= 1
        assert _process() == before and _state(M.world) == board_before

    def test_a_halted_end_turn_leaves_the_dice_and_the_rotation(self, board):
        """Through the real door: what the reply's own build moves (a sightings
        count, the executor's per-order stamps — as any End Turn's reply does)
        aside, nothing outside the board moves."""
        client = board()
        before = _process()
        assert _end_turn(client).get("battle_hand")
        after = _process()
        assert after[:2] == before[:2] and after[3:6] == before[3:6]

    def test_a_turn_fought_ahead_writes_no_save(self, board, monkeypatch):
        import backend.save_manager as SM
        written = []
        real = SM._autosave
        monkeypatch.setattr(SM, "_autosave", lambda world: (written.append(int(world.current_turn)), real(world))[1])
        client = board()
        _settle(client, _end_turn(client))                     # a card, then the turn
        _settle(client, _end_turn(client))                     # two cards, then the turn
        assert written == [2, 3]                               # once a turn: the real one


# ═══════════════════════════════════════════════════════════════════════
# 5. The battle shown is the battle applied
# ═══════════════════════════════════════════════════════════════════════

class TestTheBattleShownIsTheBattleApplied:

    def test_his_words_are_the_battle_applied(self, board):
        """Fought by his hand — the reserve or the Guard sent in at the first stop
        where it can be — the battle the turn applies is the one he watched: no
        mismatch is found, and every hour he watched is an hour of it."""
        client = board()
        reply = _end_turn(client)
        reply = _answer(client, "fight", reply["battle_hand"])
        watched = []
        spoke = False
        for _ in range(12):
            block = reply.get("battle_hand")
            if not block:
                break
            watched = [frame.get("said") for frame in block["record"]["timeline"]]
            word = None
            if not spoke:
                for kind in block.get("kinds") or []:
                    if kind["word"] in ("guard", "reserve") and kind["ok"]:
                        part = next((p for p in kind["parts"] if p.get("ok")), None)
                        if part is not None:
                            word = {"word": kind["word"], "part": part["part"]}
                            break
            spoke = spoke or word is not None
            reply = _answer(client, "word", block, word=word or {"word": "stand", "part": ""})
        assert reply.get("turn_ended") == 1 and not reply.get("hand_mismatch")
        applied = [frame.get("said") for frame in reply["battle_hand_done"]["battlefield"]["timeline"]]
        assert watched and applied[:len(watched)] == watched
        said = reply["battle_hand_done"]["battlefield"]["hand"]["said"]
        assert any(w.get("yours") and w.get("side") == "defender" and w.get("word") != "stand"
                   for w in said) == spoke
        assert not any(w.get("yours") and w.get("side") == "attacker" for w in said)   # his are the defence's

    def test_every_battle_of_a_two_battle_turn_is_read_against_what_he_was_shown(self, board):
        """The real turn reads EVERY battle he fought by hand against the hours he
        was shown — not the last alone (the review): a first battle whose filed
        hours were not the ones applied is caught too."""
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        second = _answer(client, "fight", first)
        while second.get("battle_hand", {}).get("battle_id") == first["battle_id"]:
            second = _answer(client, "word", second["battle_hand"], word={"word": "stand", "part": ""})
        record = M.world._turn_hands
        ordinal = int(first["battle_id"].rsplit("-", 1)[1])
        assert record["hands"][ordinal]["hand"] is not None
        record["hands"][ordinal]["timeline"] = "not-the-hours-shown"
        last = _settle(client, second, how="leave")
        assert last.get("turn_ended") == 2 and len(last["hand_battles"]) == 2
        assert last.get("hand_mismatch") is True

    def test_an_untouched_card_left_to_the_marshal_files_no_hand(self, board):
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        _answer(client, "leave", first)                        # the second card now waits
        record = M.world._turn_hands
        filed = record["hands"][record["last_filed"]]
        assert filed["hand"] is None and filed["battle_id"] == first["battle_id"]

    def test_his_places_changed_and_left_to_the_marshal_are_filed(self, board):
        """(the review) A card whose PLACES he changed — no plan — then left to the
        marshal files his order of battle: the untouched card is read against the
        places the marshal gave at the door, never against itself (it was, and his
        order was lost). Put back as it was, it is untouched again."""
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        rows = [c for c in first["corps"] if not c.get("road")]
        assert len(rows) >= 2 and rows[0]["seat"] != rows[1]["seat"], first["corps"]
        seats = {c["name"]: c["seat"] for c in first["corps"]}
        given = dict(seats, **{rows[0]["name"]: rows[1]["seat"], rows[1]["name"]: rows[0]["seat"]})
        rec = bh.pending(M.world)
        assert bh._card_is_untouched(dict(rec, card={"seats": seats}))
        assert not bh._card_is_untouched(dict(rec, card={"seats": given}))
        _answer(client, "leave", first, card={"seats": given, "weight": "", "mode": ""})
        record = M.world._turn_hands
        filed = record["hands"][record["last_filed"]]
        assert filed["hand"] is not None and filed["hand"]["leave"] == 1 and filed["hand"]["final"]
        assert filed["hand"]["seats"][rows[0]["name"]] == rows[1]["seat"]

    def test_his_order_of_battle_left_to_the_marshal_is_filed(self, board):
        client = board()
        _settle(client, _end_turn(client))
        first = _end_turn(client)["battle_hand"]
        _answer(client, "leave", first, card={"weight": "centre", "mode": "receive"})
        record = M.world._turn_hands
        filed = record["hands"][record["last_filed"]]
        assert filed["hand"]["leave"] == 1 and filed["hand"]["weight"] == "centre" and filed["hand"]["final"]


# ═══════════════════════════════════════════════════════════════════════
# 6. The door, alone
# ═══════════════════════════════════════════════════════════════════════

class TestTheDoor:

    def _turn(self, world, ahead):
        return bh._TURN.set({"ahead": ahead, "world": world, "hands": {}, "doors": 0, "fought": {}})

    def test_outside_a_turn_no_attack_is_a_door(self, board):
        board()
        ney = M.world.get_marshal("Ney")
        assert bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {}) is None

    def test_the_real_turn_never_stops(self, board):
        board()
        ney = M.world.get_marshal("Ney")
        token = self._turn(M.world, ahead=False)
        try:
            door = bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {})
        finally:
            bh._TURN.reset(token)
        assert door is not None and door["side"] == "attacker" and door["hand"] is None and door["ordinal"] == 1

    def test_a_halt_only_on_the_look_aheads_own_copy(self, board):
        board()
        ney = M.world.get_marshal("Ney")
        token = self._turn(object(), ahead=True)               # the look-ahead's copy is another board
        try:
            assert bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {}) is None
        finally:
            bh._TURN.reset(token)

    def test_no_door_inside_a_look_or_inside_a_door(self, board):
        board()
        ney = M.world.get_marshal("Ney")
        token = self._turn(M.world, ahead=False)
        try:
            nested = bh._NESTED.set(True)
            try:
                assert bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {}) is None
            finally:
                bh._NESTED.reset(nested)
            inside = bh._DOOR.set({"hand": None})
            try:
                assert bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {}) is None
            finally:
                bh._DOOR.reset(inside)
        finally:
            bh._TURN.reset(token)

    def test_one_battle_a_door(self, board):
        """The side channel gives the filed hand to ONE battle at its door (the
        review): a second field battle laid inside the same door — the reckless
        charge that falls through — is fought with no hand of his."""
        from types import SimpleNamespace
        board()
        massena, charles = M.world.get_marshal("Massena"), M.world.get_marshal("ArchdukeCharles")
        ctx = SimpleNamespace(command={}, world=M.world, marshal=charles, enemy_marshal=massena,
                              total_engaged_strength=90_000)
        door = {"hand": {"ask": True, "leave": 1, "final": True}, "catch": None, "side": "defender",
                "used": False, "ordinal": 1}
        token = bh._DOOR.set(door)
        try:
            first, second = {}, {}
            bh.lay(ctx, first)
            bh.lay(ctx, second)
        finally:
            bh._DOOR.reset(token)
        assert first["hand"]["defender"].get("leave") == 1 and door["used"] is True
        assert not {"ask", "leave", "final"} & set(second["hand"]["defender"])
        assert "points" in second["hand"]["defender"]

    def test_a_filed_hand_that_does_not_fit_its_door_is_not_laid(self, board):
        """...and the turn says so on its reply (`hand_mismatch` — the review: only
        the log said it, so rule 2's instrument could not see it)."""
        board()
        ney = M.world.get_marshal("Ney")
        turn = {"ahead": False, "world": M.world, "doors": 0, "fought": {},
                "hands": {1: {"hand": {"ask": True}, "identity": ["Mack", "Ney", "defender", 1, 0]}}}
        token = bh._TURN.set(turn)
        try:
            door = bh.at_the_door(M.executor._combat, ney, "Mack", M.world, M.game_state, False, {})
        finally:
            bh._TURN.reset(token)
        assert door["hand"] is None and "filed" not in door and turn.get("mismatch") is True

    def test_a_battle_fought_by_hand_that_finds_no_door_is_a_mismatch(self, board, monkeypatch):
        """A hand filed for a door the real turn never reaches is said on the
        turn's reply (`hand_mismatch`) and in the log — never silently lost."""
        board()
        meta = M.executor._meta
        record = bh._turn_record(M.world, meta, {"action": "end_turn"})
        record["hands"][99] = {"hand": {"ask": True, "final": True}, "identity": ["x", "y", "defender", 1, 0],
                               "battle_id": "turn-1-99", "timeline": "abc", "side": "defender"}
        monkeypatch.setattr(bh, "_asks", lambda look: "")       # no card stops the turn fought ahead
        result = bh.through_the_turn(lambda _m, _c, _g: {"success": True, "turn_ended": 1},
                                     meta, {"action": "end_turn"}, M.game_state)
        assert result.get("hand_mismatch") is True

    def test_when_a_turn_may_wait(self, board, monkeypatch):
        board()
        assert bh.the_turn_may_wait(M.world)
        assert not bh.the_turn_may_wait(None)
        monkeypatch.setattr(M.world, "game_over", True)
        assert not bh.the_turn_may_wait(M.world)
        monkeypatch.setattr(M.world, "game_over", False)
        monkeypatch.setattr(M.world, "_advance_failed", True, raising=False)
        assert not bh.the_turn_may_wait(M.world)            # a resumed close: no card
        monkeypatch.setattr(M.world, "_advance_failed", False, raising=False)
        monkeypatch.setenv("INK_IRON_FIELD", "0")
        assert not bh.the_turn_may_wait(M.world)            # no field: the one throw
        monkeypatch.setenv("INK_IRON_FIELD", "1")
        hold_down(monkeypatch, FUNB4_SEAMS_DOWN)
        assert not bh.the_turn_may_wait(M.world)

    def test_the_halt_passes_every_except_exception(self):
        """The stop is a BaseException, so the turn's many `except Exception`
        guards let it through — and nothing in `backend/` may catch it: no bare
        `except:`, no `except BaseException`, no `suppress(BaseException)`, no
        `return` in a `finally` (which would swallow it too). The one handler
        that names it is `_look_ahead`'s."""
        import ast
        assert issubclass(bh._TheTurnHalts, BaseException) and not issubclass(bh._TheTurnHalts, Exception)
        swallow = ("BaseException", "_TheTurnHalts", "GeneratorExit", "KeyboardInterrupt", "SystemExit")
        found = []
        for path in sorted((REPO / "backend").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            rel = path.relative_to(REPO).as_posix()
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    kinds = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
                    names = ["<bare>" if k is None else getattr(k, "id", getattr(k, "attr", "?")) for k in kinds]
                    if any(n == "<bare>" or n in swallow for n in names):
                        found.append((rel, names))
                elif isinstance(node, ast.Try) and node.finalbody:
                    stack = list(node.finalbody)
                    while stack:
                        inner = stack.pop()
                        if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                            continue
                        if isinstance(inner, ast.Return):
                            found.append((rel, ["return in finally"]))
                        stack.extend(ast.iter_child_nodes(inner))
                elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "suppress":
                    if any(ast.unparse(a) in swallow for a in node.args):
                        found.append((rel, ["suppress(BaseException)"]))
        assert found == [("backend/game_logic/battle_hand.py", ["_TheTurnHalts"])], found

    def test_a_turn_fought_ahead_that_fails_is_told_once_and_the_real_turn_runs(self, board):
        """A failure of the turn fought ahead brings no card: it is told once in
        the error log — and stays told, while the look's own lines are put back
        — and the real turn then runs once, as it always did."""
        from backend import errors
        board()
        meta = M.executor._meta
        site = "battle_hand._look_ahead: the turn fought ahead"
        before = errors._TALLY.get(site, 0)
        calls = []

        def body(_meta, _command, game_state):
            calls.append(game_state["world"] is M.world)
            if game_state["world"] is not M.world:
                errors.report(RuntimeError("a line of the look's own"), "funb4 test: inside the look")
                raise RuntimeError("the turn fought ahead breaks")
            return {"success": True, "turn_ended": 1}

        result = bh.through_the_turn(body, meta, {"action": "end_turn"}, M.game_state)
        assert calls == [False, True] and result == {"success": True, "turn_ended": 1}
        assert errors._TALLY.get(site, 0) == before + 1
        assert "funb4 test: inside the look" not in errors._TALLY
        assert not bh.waits(M.world) and getattr(M.world, "_turn_hands", None) is None


# ═══════════════════════════════════════════════════════════════════════
# 7. The old roads stand
# ═══════════════════════════════════════════════════════════════════════

class TestTheOldRoadsStand:

    def test_an_order_still_gets_fun_b2s_card(self, board):
        client = board("austerlitz")
        reply = _post(client, "/command", {"command": "Ney, attack Mack", "typed": True})
        block = reply.get("battle_hand")
        assert isinstance(block, dict) and block["state"] == "card"
        assert block["in_turn"] is False and block["player_side"] == "attacker" and block["can_cancel"] is True
        assert block["battle_id"].startswith("order-")
        called = _answer(client, "cancel", block)
        assert called.get("battle_called_off") and not bh.waits(M.world)

    def test_an_enemy_attack_outside_the_turn_is_no_door(self, board):
        board("austerlitz")
        with _quiet():
            result = M.executor.execute({"success": True, "command": {"marshal": "Mack", "action": "attack",
                                                                     "target": "Ney"}}, M.game_state)
        assert not result.get("battle_hand") and not bh.waits(M.world)


# ═══════════════════════════════════════════════════════════════════════
# 8. The instruments
# ═══════════════════════════════════════════════════════════════════════

class TestTheInstruments:

    def test_the_driver_settles_the_turns_cards(self):
        import sys
        sys.path.insert(0, str(REPO / "tools"))
        import playtest_driver as PD

        class _T:
            def __init__(self):
                self.sent = []
                self.replies = [{"success": True, "battle_hand": {"state": "card", "battle_id": "turn-3-2"}},
                                {"success": True, "turn_ended": 3}]

            def post(self, path, body):
                self.sent.append((path, body))
                return self.replies.pop(0)

        class _D:
            def __init__(self):
                self.popups = []

            def popup(self, key, summary, answer):
                self.popups.append((key, answer))

        answerer = PD.Answerer.__new__(PD.Answerer)
        answerer.policy = {}
        transport, digest = _T(), _D()
        first = {"success": True, "battle_hand": {"state": "card", "battle_id": "turn-3-1"}}
        final = PD.settle_turn_cards(transport, digest, answerer, first)
        assert final == {"success": True, "turn_ended": 3}
        assert [body["battle_id"] for _path, body in transport.sent] == ["turn-3-1", "turn-3-2"]
        assert {body["action"] for _path, body in transport.sent} == {"leave"}
        assert digest.popups == [("battle_hand", "leave"), ("battle_hand", "leave")]

    def test_the_release_smoke_answers_a_battle_of_the_turn(self):
        text = (REPO / "tools" / "release_smoke.py").read_text(encoding="utf-8")
        assert '/battle_hand"' in text and '"action": "leave"' in text and '"battle_id"' in text

    def test_the_harvest_keeps_only_the_battles_the_turn_applied(self, board, monkeypatch):
        """A turn fought ahead raises `looking_ahead()`, so the instruments that
        keep every battle fought (`tools/_funb1_measure.py`) keep only the ones
        the real turn applied: as many as the same turn with the seam down."""
        kept = []
        real = bf.fight

        def counting(*a, **k):
            if not bh.looking_ahead():
                kept.append(1)
            return real(*a, **k)

        monkeypatch.setattr(bf, "fight", counting)
        client = board()
        _settle(client, _end_turn(client))
        up = len(kept)
        kept.clear()
        client = board()
        hold_down(monkeypatch, FUNB4_SEAMS_DOWN)
        _end_turn(client)
        assert up == len(kept) and up >= 1


# ═══════════════════════════════════════════════════════════════════════
# 9. What the screen and Help & Keys say
# ═══════════════════════════════════════════════════════════════════════

class TestTheScreenAndTheWords:

    def test_the_window_reads_the_side_and_the_battle_from_the_block(self):
        host = (SCRIPTS / "battle_field_host.gd").read_text(encoding="utf-8")
        show = host.split("func show_hand(", 1)[1].split("\nfunc ", 1)[0]
        assert '"player_side": "attacker"' not in show
        assert 'str(block.get("player_side", "")) == "defender"' in show
        assert "battle_id != _hand_battle_id" in show and "var _hand_battle_id" in host

    def test_the_card_names_his_own_left_and_answers_name_their_battle(self):
        hand = (SCRIPTS / "battle_hand.gd").read_text(encoding="utf-8")
        assert "func _own(part: String)" in hand and "func _view_parts()" in hand
        assert "for p in _view_parts() + [\"reserve\"]" in hand
        act = hand.split("func _on_act(", 1)[1].split("\nfunc ", 1)[0]
        assert 'body["battle_id"]' in act

    def test_the_battle_just_given_plays_on_and_none_is_shown_twice(self):
        main = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        result = main.split("func _on_battle_hand_result(", 1)[1].split("\nfunc ", 1)[0]
        assert result.index('response.get("battle_hand_done")') < result.index("_response_has_battle_hand_route")
        assert "battle_diorama.hand_final(done)" in result
        watched = main.split("func _the_hand_battle_was_watched(", 1)[1].split("\nfunc ", 1)[0]
        assert 'rest.get("hand_battles", [])' in watched and 'rest.get("battle_hand_done")' in watched
        assert '(value as Dictionary)["watched"] = true' in main
        assert 'if bool(p.get("watched", false)):' in main
        # (the review) "View the field" on the enemy's list brings a battle he fought
        # by hand up as it ended — never from its first hour again
        view = main.split("func _on_view_field_requested(", 1)[1].split("\nfunc ", 1)[0]
        assert 'bool(payload.get("watched", false))' in view and "not seen)" in view

    def test_help_and_keys_says_the_turns_battles_wait_for_the_card(self):
        codex = (SCRIPTS / "codex_terms.gd").read_text(encoding="utf-8")
        entry = codex.split('["Order of battle", "', 1)[1].split('"],', 1)[0]
        assert "begins while the turn turns opens with your order of battle too" in entry
        assert "cannot be called off" in entry and "left and right are your own" in entry
        assert "an enemy's attack are commanded by the marshal on the field" not in entry
        assert "Every corps that fights counts" not in entry          # the count was not kept
        great = codex.split('["Great battle", "', 1)[1].split('"],', 1)[0]
        assert "or that your marshal leads while the turn turns" in great
