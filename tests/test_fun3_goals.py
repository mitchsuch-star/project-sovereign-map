"""Row FUN, Session FUN-3 "goals" — its behaviour test (November 27, 2026;
`docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P1, §3 item 1, §5; `SYSTEMS_REFERENCE.md`
§242; the rules in `backend/game_logic/goal_ladder.py`).

The review measured one far goal — hold 45 titled provinces, then the Congress —
and nothing in between: the player could not say what to aim for this turn or in
five, and the Verdict at turn 44 was told only to a typed question. FUN-3 gives
France a ladder of thirteen goals, Ulm to Tilsit, each with a reward paid the
moment it is met, and puts the turn-44 board on the desk. Every condition reads a
system that already exists; the 1805 campaign's own `goals` block arms it, so an
unarmed world (the bare flag world, the tutorials, the legacy map) keeps its desk
byte for byte.
"""
from __future__ import annotations

import json
import os
import pathlib
import re

import pytest

from backend.game_logic import goal_ladder as GL
from backend.models.world_state import WorldState
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = pathlib.Path(__file__).resolve().parent.parent
SCENARIO = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe_1805.json")
CLIENT = REPO / "godot-client" / "project-sovereign"
LADDER = ["ulm", "vienna", "pressburg", "tilsit", "road", "rhine", "naples", "ports",
          "britain", "partition", "berlin", "warsaw", "congress"]
SEEDS = ["historical", "ulm", "austerlitz", "jena", "marengo", "eylau", "friedland",
         "wagram", "lodi", "rivoli"]


@pytest.fixture(scope="module")
def _booted():
    return WorldState.from_scenario(SCENARIO)


@pytest.fixture()
def world(_booted):
    return WorldState.from_dict(json.loads(json.dumps(_booted.to_dict(), default=str)))


def _scenario_data():
    with open(SCENARIO, encoding="utf-8") as fh:
        return json.load(fh)


def _peace_with(world, court, state="PEACE"):
    from backend.game_logic.diplomacy import set_diplomatic_state
    set_diplomatic_state(world, "France", court, state, "test")


def _ids(rows):
    return [r["goal"] for r in rows]


# ═══════════════════════════════════════════════════════════════════════
# 1. The block — authored in the 1805 file, checked by the validator
# ═══════════════════════════════════════════════════════════════════════

class TestTheBlock:

    def test_the_1805_file_authors_the_thirteen_goals_in_order(self):
        data = _scenario_data()
        block = data["goals"]
        assert block["owner"] == "France"
        assert [g["id"] for g in block["ladder"]] == LADDER

    def test_every_reward_is_gold_but_the_last_which_wins_the_campaign(self):
        """France opens at the authority ceiling (100): an authority reward would
        pay nothing on the boot board, so every reward in the file is gold."""
        ladder = _scenario_data()["goals"]["ladder"]
        for g in ladder[:-1]:
            assert g["reward"]["type"] == "gold" and 1000 <= g["reward"]["amount"] <= 6000, g["id"]
        assert ladder[-1]["reward"] == {"type": "none", "says": "it wins the campaign"}

    def test_the_validator_accepts_the_shipped_file(self):
        from backend.modding.validator import validate_scenario
        result = validate_scenario(_scenario_data(), check_adjacency=False)
        assert not [e for e in result.errors if str(e.path).startswith("goals")], result.errors

    @pytest.mark.parametrize("mutate, where", [
        (lambda b: b.update(extra=1), "goals.extra"),
        (lambda b: b["ladder"][0].update(colour="red"), "colour"),
        (lambda b: b["ladder"][0]["condition"].update(type="win_the_war"), "condition.type"),
        (lambda b: b["ladder"][1]["condition"].update(provinces=["Atlantis"]), "provinces"),
        (lambda b: b["ladder"][2]["condition"].update(court="Atlantis"), "court"),
        (lambda b: b["ladder"][0]["condition"].update(marshal="Nobody"), "marshal"),
        (lambda b: b["ladder"][11]["condition"].update(tag="Utopia"), "tag"),
        (lambda b: b["ladder"][0].update(opens=["nowhere"]), "opens"),
        (lambda b: b["ladder"][0].update(passes=["ulm"]), "passes"),
        (lambda b: b["ladder"][3].update(opens=["pressburg"]) or b["ladder"][2].update(opens=["tilsit"]), "loop"),
        (lambda b: b["ladder"][0]["reward"].update(amount=999999), "reward.amount"),
        (lambda b: b["ladder"][1].update(door={"kind": "teleport"}), "door"),
        (lambda b: b["ladder"][0].update(id="Bad Id"), ".id"),
        (lambda b: b["ladder"][0].update(opens=[{"not": "a name"}]), "opens"),   # the review, lane 1: never raises
    ])
    def test_the_validator_refuses_a_bad_shape(self, mutate, where):
        from backend.modding.validator import validate_scenario
        data = _scenario_data()
        mutate(data["goals"])
        result = validate_scenario(data, check_adjacency=False)
        found = [str(e) for e in result.errors if "goals" in str(e)]
        assert any(where in e for e in found), found

    def test_the_modding_format_documents_the_block(self):
        text = (REPO / "docs" / "MODDING_FORMAT.md").read_text(encoding="utf-8")
        assert "| `goals` |" in text


# ═══════════════════════════════════════════════════════════════════════
# 2. Armed only by the file — every unarmed world byte for byte
# ═══════════════════════════════════════════════════════════════════════

class TestArmedOnlyByTheFile:

    def test_the_bare_world_has_no_ladder_and_the_old_peace(self):
        from backend.game_logic import today
        bare = WorldState(player_nation="France")
        assert not GL.armed(bare)
        assert "goals" not in (bare.to_dict().get("moments") or {})
        assert set(today.peace(bare)) == {"text", "hint", "door", "tone"}
        assert GL.settle(bare, GL.WHERE_REPLY) == []
        assert GL.reading(bare) == {} and GL.score(bare) == {} and GL.answer_clause(bare) == ""

    def test_the_tutorials_author_no_ladder(self):
        maps = REPO / "godot-client" / "project-sovereign" / "assets" / "maps"
        for name in ("tutorial_1805.json", "tutorial_table_1805.json"):
            data = json.loads((maps / name).read_text(encoding="utf-8"))
            assert "goals" not in data, name

    def test_the_campaign_boots_armed_and_the_store_rides_the_save(self, world):
        assert GL.armed(world) and GL.owner(world) == "France"
        saved = world.to_dict()
        assert saved["moments"]["goals"]["block"]["owner"] == "France"
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_REPLY)
        again = WorldState.from_dict(json.loads(json.dumps(world.to_dict(), default=str)))
        assert GL.is_met(again, "ulm") and GL.armed(again)
        assert GL.reading(again)["now"]["id"] == "vienna"

    def test_a_world_whose_store_is_removed_keeps_the_old_peace(self, world):
        from backend.game_logic import today
        del world.moments["goals"]
        assert set(today.peace(world)) == {"text", "hint", "door", "tone"}


# ═══════════════════════════════════════════════════════════════════════
# 3. No goal is met at the boot, on any seed
# ═══════════════════════════════════════════════════════════════════════

class TestTheBoot:

    @pytest.mark.parametrize("seed", SEEDS)
    def test_no_goal_is_met_at_the_boot(self, seed):
        w = WorldState.from_scenario(SCENARIO, seed=seed)
        assert [g["id"] for g in GL.ladder(w) if GL.holds(w, g["id"])] == [], seed
        view = GL.reading(w)
        assert view["now"]["id"] == "ulm" and view["then"]["id"] == "vienna", seed

    def test_mack_boots_with_no_lost_battle_to_count_from(self, world):
        assert GL._state(world)["base"] == {"Mack": 0}


# ═══════════════════════════════════════════════════════════════════════
# 4. The conditions — each a read of a system that exists
# ═══════════════════════════════════════════════════════════════════════

class TestTheConditions:

    def test_beat_a_lost_battle_a_prisoner_or_a_corps_gone(self, world):
        assert not GL.holds(world, "ulm")
        world.marshals["Mack"].battles_lost += 1
        assert GL.holds(world, "ulm")
        world.marshals["Mack"].battles_lost -= 1
        world.marshals["Mack"].captured_by = "France"
        assert GL.holds(world, "ulm")
        world.marshals["Mack"].captured_by = ""
        world.fallen_marshals["Mack"] = {"nation": "Austria", "turn": 3, "cause": "battle"}
        assert GL.holds(world, "ulm")

    def test_beat_waits_while_his_day_of_battle_stands_open(self, world):
        """FUN3-2 (pressed in the real client, 5120×1377 at 1.8): Ney's attack on
        Mack opened the great battle of Swabia — its first clash booked Mack's
        loss (22,000 against 5,500) while the table said "NO WINNER YET", and
        the goal paid at once. A day of battle still standing keeps the goal
        open; it is met when the day closes."""
        ney, mack = world.marshals["Ney"], world.marshals["Mack"]
        world.battle_days = {"days": {"Mack": {"lead": "Ney", "enemy": "Mack", "our_ground": ney.location,
                                               "his_ground": mack.location, "awaits": "ours"}}}
        mack.battles_lost += 1
        assert not GL.holds(world, "ulm")
        assert GL.progress_words(world, GL.goal(world, "ulm")) == "the battle with him has no winner yet"
        assert GL.settle(world, GL.WHERE_REPLY) == []
        world.battle_days = {"days": {}}                 # the day closes
        assert [r["goal"] for r in GL.settle(world, GL.WHERE_REPLY)] == ["ulm"]

    def test_hold_by_france_or_a_satellite_never_an_ally(self, world):
        world.capture_region("Vienna", "Spain")        # France's ally, not her satellite
        assert not GL.holds(world, "vienna")
        world.capture_region("Vienna", "Holland")      # France's satellite
        assert GL.holds(world, "vienna")
        world.capture_region("Vienna", "France")
        assert GL.holds(world, "vienna")

    def test_out_of_war_a_peace_a_satellite_or_gone_never_a_truce(self, world):
        assert not GL.holds(world, "pressburg")
        _peace_with(world, "Austria", "ARMISTICE")
        assert not GL.holds(world, "pressburg")
        _peace_with(world, "Austria", "PEACE")
        assert GL.holds(world, "pressburg")
        assert GL.out_of_war(world, "France", "Holland")        # a satellite is out of any war

    def test_terms_reads_the_designs_latch(self, world):
        from backend.game_logic import imperial_designs as ID
        state = ID._state(world)
        state["terms"]["Austria"] = {"manner": "moderate", "turn": 5, "broken": False, "allied_turn": -1}
        assert not GL.holds(world, "partition")
        state["terms"]["Austria"] = {"manner": "partition", "turn": 5, "broken": False}
        assert GL.holds(world, "partition")
        state["terms"]["Austria"]["broken"] = True
        assert not GL.holds(world, "partition")

    def test_road_reads_the_proclamation(self, world):
        from backend.game_logic import imperial_designs as ID
        assert not GL.holds(world, "road")
        assert ID.proclaim(world, "rhine")["success"]
        assert GL.holds(world, "road")

    def test_clients_three_german_satellites_at_loyalty_forty(self, world):
        for court in ("Bavaria", "Hesse"):
            world.vassals[court] = {"lord": "France", "loyalty": 60, "autonomy": 1, "path": "treaty"}
        assert not GL.holds(world, "rhine")
        world.vassals["Saxony"] = {"lord": "France", "loyalty": 30, "autonomy": 1, "path": "treaty"}
        assert not GL.holds(world, "rhine")            # under the title line
        world.vassals["Saxony"]["loyalty"] = 40
        assert GL.holds(world, "rhine")

    def test_ports_reads_the_continents_count(self, world, monkeypatch):
        from backend.game_logic import imperial_designs as ID
        assert GL.progress_words(world, GL.goal(world, "ports")) == "10 of 13 shut"
        monkeypatch.setattr(ID, "ports_reading", lambda w, lord: {"shut": 13, "needed": 13, "total": 26, "gone": 0})
        assert GL.holds(world, "ports")

    def test_crown_a_state_raised_by_frances_house(self, world):
        world.nation_formations["DuchyOfWarsaw"] = {"id": "DuchyOfWarsaw", "template": "DuchyOfWarsaw",
                                                    "sponsor": "Russia", "turn": 20}
        assert not GL.holds(world, "warsaw")
        world.nation_formations["DuchyOfWarsaw"]["sponsor"] = "France"
        assert GL.holds(world, "warsaw")

    def test_imperial_peace_reads_the_ending(self, world, monkeypatch):
        from backend.game_logic import congress
        assert not GL.holds(world, "congress")
        monkeypatch.setattr(congress, "imperial_peace_signed", lambda w: True)
        assert GL.holds(world, "congress")

    def test_the_last_goal_is_met_when_the_imperial_peace_is_stamped(self, world):
        """The review, lane 3, asked whether `settle`'s "the campaign has ended"
        guard shuts the last goal out: it does not — the Imperial Peace is no
        terminal ending (`game_end.TERMINAL_CAUSES`), so the night's settle
        meets "The Congress of Paris" on the very turn it is signed."""
        from backend.game_logic import game_end
        game_end.record_ending(world, "victory", game_end.CAUSE_IMPERIAL_PEACE, detail={"route": "congress"})
        assert game_end.terminal_ending(world) is None
        rows = GL.settle(world, GL.WHERE_NIGHT)
        assert "congress" in _ids(rows)
        row = next(r for r in rows if r["goal"] == "congress")
        assert row["reward"] == ""                       # it pays nothing; it wins the campaign

    def test_a_peace_ratified_through_the_treaty_road_meets_the_goal(self, world):
        """The review, lane 3: the war's end read through the real ratifier
        (`WorldState._ratify_treaty`), not a crafted state."""
        from tests.test_vp1_the_roads_armed import _peace
        _peace(world, "Austria", [{"type": "territory_cede", "regions": ["Tyrol", "Carniola"], "to_nation": "France"}])
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert "pressburg" in _ids(rows)
        assert "partition" in _ids(rows)                 # two of her provinces ceded: a partition
        assert GL.is_closed(world, "ulm") and GL.is_closed(world, "vienna")

    def test_partition_is_open_while_the_war_is_on_once_vienna_falls(self, world):
        """The review, lanes 1 and 2: Partition stood behind Austria's peace
        and was shown only while at war with her — so never when it could be
        won. Vienna opens it; while the war is on it stands beside the peace."""
        world.marshals["Mack"].battles_lost += 1
        world.capture_region("Vienna", "France")
        GL.settle(world, GL.WHERE_REPLY)
        order = GL.order(world)
        assert order["now"]["id"] == "pressburg"
        assert "partition" in [g["id"] for g in order["also"]]
        assert "ALSO OPEN: " in GL.reading(world)["hint"] and "Partition Austria (3,000 gold)" in GL.reading(world)["hint"]

    def test_the_rhine_says_the_nearest_miss(self, world):
        """The review, lane 2: a satellite under the loyalty line counts for
        nothing yet, and the line says which, and how far."""
        world.vassals["Bavaria"] = {"lord": "France", "loyalty": 31, "autonomy": 1, "path": "treaty"}
        assert GL.progress_words(world, GL.goal(world, "rhine")) == "0 of 3 so far (Bavaria: loyalty 31 of 40)"


# ═══════════════════════════════════════════════════════════════════════
# 5. Settle — met once, paid at once, needless goals closed unpaid
# ═══════════════════════════════════════════════════════════════════════

class TestSettle:

    def test_a_goal_met_pays_its_gold_once(self, world):
        gold = world.gold
        world.marshals["Mack"].battles_lost += 1
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert _ids(rows) == ["ulm"] and rows[0]["reward"] == "2,000 gold"
        assert world.gold == gold + 2000
        assert GL.settle(world, GL.WHERE_REPLY) == [] and world.gold == gold + 2000
        assert rows[0]["next"] == "Take Vienna"

    def test_a_goal_met_early_pays_at_once_and_the_ladder_stays(self, world):
        from backend.game_logic import imperial_designs as ID
        gold = world.gold
        ID.proclaim(world, "rhine")
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert _ids(rows) == ["road"] and world.gold == gold + 1500
        assert GL.reading(world)["now"]["id"] == "ulm"

    def test_a_peace_closes_the_goals_it_makes_needless_unpaid(self, world):
        gold = world.gold
        _peace_with(world, "Austria")
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert _ids(rows) == ["pressburg"]
        assert rows[0]["closed"] == ["Beat Mack", "Take Vienna"]
        assert world.gold == gold + 4000
        assert GL.is_closed(world, "ulm") and GL.is_closed(world, "vienna")
        world.marshals["Mack"].battles_lost += 1        # a closed goal never pays later
        assert GL.settle(world, GL.WHERE_REPLY) == []
        assert GL.reading(world)["now"]["id"] == "tilsit"

    def test_the_pay_seam_down_meets_and_pays_nothing(self, world, monkeypatch):
        monkeypatch.setattr(GL, "goals_pay_their_rewards", lambda: False)
        gold = world.gold
        world.marshals["Mack"].battles_lost += 1
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert _ids(rows) == ["ulm"] and rows[0]["reward"] == "" and world.gold == gold

    def test_an_authority_reward_goes_through_the_one_writer(self, world):
        from backend.game_logic import standing
        GL.goal(world, "ulm")["reward"] = {"type": "authority", "amount": 10}
        standing.move(world, "France", -40, "law", law="a test")
        before = standing.payload(world, "France")["value"]
        world.marshals["Mack"].battles_lost += 1
        rows = GL.settle(world, GL.WHERE_REPLY)
        assert rows[0]["reward"] == "10 authority"
        assert standing.payload(world, "France")["value"] == before + 10
        moves = standing.payload(world, "France").get("moves") or []
        assert any("a goal met: Beat Mack" in str(m) for m in moves), moves

    def test_one_chronicle_row_a_goal_in_its_plain_words(self, world):
        from backend.campaign_log import format_event_oneliner
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_REPLY)
        rows = [e for e in world.event_log if e.get("type") == "imperial_design" and e.get("phase") == "goal"]
        assert len(rows) == 1 and rows[0]["told"] == "reply"
        assert format_event_oneliner(rows[0], "France", world) == \
            "Goal met: Beat Mack (2,000 gold paid). Next goal: take Vienna."

    def test_a_ladder_owned_by_a_court_the_player_does_not_command_pays_nothing(self, world):
        """The review, lane 1 (golden rule 5): the ladder is the player's
        content — a block owned by a computer court pays into no court's
        chest or books."""
        GL.store(world)["block"]["owner"] = "Austria"
        gold = dict(world.nation_gold)
        world.marshals["Mack"].battles_lost += 1
        assert GL.settle(world, GL.WHERE_REPLY) == []
        assert dict(world.nation_gold) == gold

    def test_a_corrupt_save_still_loads(self, world):
        """The review, lane 1: a hand-edited save's odd turn never breaks the load."""
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_REPLY)
        data = json.loads(json.dumps(world.to_dict(), default=str))
        data["moments"]["goals"]["state"]["met"]["ulm"]["turn"] = "not a turn"
        again = WorldState.from_dict(data)
        assert GL.is_met(again, "ulm") and GL._state(again)["met"]["ulm"]["turn"] == 0

    def test_nothing_settles_after_the_campaign_has_ended(self, world, monkeypatch):
        from backend.game_logic import game_end
        monkeypatch.setattr(game_end, "terminal_ending", lambda w: {"cause": "soil_or_sword"})
        world.marshals["Mack"].battles_lost += 1
        assert GL.settle(world, GL.WHERE_REPLY) == []


# ═══════════════════════════════════════════════════════════════════════
# 6. Told once — in the order's reply, or by the morning report
# ═══════════════════════════════════════════════════════════════════════

class TestToldOnce:

    def _client(self, world, monkeypatch):
        import backend.main as M
        from backend.commands.parser import CommandParser
        from fastapi.testclient import TestClient
        monkeypatch.setattr(M, "world", world)
        monkeypatch.setitem(M.game_state, "world", world)
        monkeypatch.setattr(M, "parser", CommandParser())
        return TestClient(M.app)

    def test_the_reply_of_the_order_carries_it_and_the_desk_moves(self, world, monkeypatch):
        client = self._client(world, monkeypatch)
        gold = world.gold
        world.marshals["Mack"].battles_lost += 1        # the battle the order fought
        reply = client.post("/command", json={"command": "status"}).json()
        met = reply.get("goals_met") or []
        assert [r["goal"] for r in met] == ["ulm"]
        assert met[0]["line"] == "Beat Mack (2,000 gold paid). Next goal: take Vienna."
        assert reply["desk"]["peace"]["goal"]["now"]["id"] == "vienna"
        assert int(reply["game_state"]["gold"]) == gold + 2000
        again = client.post("/command", json={"command": "status"}).json()
        assert "goals_met" not in again

    def test_a_reply_with_nothing_met_carries_no_key(self, world, monkeypatch):
        client = self._client(world, monkeypatch)
        reply = client.post("/command", json={"command": "status"}).json()
        assert "goals_met" not in reply

    def _candidates(self, world, event):
        from backend.game_logic import dispatch
        out = []
        dispatch._designs_candidate(world, event, lambda cls, identity="", **f: out.append((cls, f)))
        return out

    def test_a_goal_met_while_the_turn_turned_is_the_mornings(self, world):
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_NIGHT)
        event = [e for e in world.event_log if e.get("phase") == "goal"][-1]
        found = self._candidates(world, event)
        assert found and found[0][0] == "goal_met"
        assert found[0][1]["line"] == "a goal is met: Beat Mack (2,000 gold paid). Next goal: take Vienna."
        world.current_turn += 1                     # the next morning: never again
        assert self._candidates(world, event) == []

    def test_a_goal_told_in_a_reply_is_never_retold_by_the_morning(self, world):
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_REPLY)
        event = [e for e in world.event_log if e.get("phase") == "goal"][-1]
        assert self._candidates(world, event) == []

    def test_a_real_end_turn_tells_the_nights_goal_in_the_morning_report(self, world, monkeypatch):
        """The review, lane 3: the night road end to end — a real `end turn`,
        the goal paid at the turn's end, no `goals_met` on the reply, the line
        on the morning report's page."""
        client = self._client(world, monkeypatch)
        world.marshals["Mack"].battles_lost += 1      # lost while the turn turned
        gold = world.gold
        reply = client.post("/command", json={"command": "end turn"}).json()
        assert "goals_met" not in reply
        assert GL._state(world)["met"]["ulm"]["where"] == "night"
        assert world.gold >= gold + 2000 - 5000          # paid (the turn's own bills ride beside it)
        page = reply.get("morning_dispatch") or {}
        headline = page.get("headline") or {}
        said = [str(headline.get("text") or "")] + [str(s) for s in headline.get("sub_beats") or []]
        assert any("a goal is met: Beat Mack (2,000 gold paid). Next goal: take Vienna." in s for s in said), said

    def test_the_nights_goal_is_never_crowded_off_the_page(self):
        """The review, lane 3: on a morning of battles the 80 lost every slot
        to the 83–100 news, and the goal went untold — it rides beneath."""
        from backend.game_logic import dispatch
        assert "goal_met" in dispatch._rides_beneath_classes()

    def test_the_turns_end_settles_beside_the_designs(self, world):
        from backend.game_logic import game_end
        world.marshals["Mack"].battles_lost += 1
        game_end.process_end_of_turn(world, int(world.current_turn))
        assert GL.is_met(world, "ulm")
        assert GL._state(world)["met"]["ulm"]["where"] == "night"


# ═══════════════════════════════════════════════════════════════════════
# 7. The desk — NEXT GOAL and IF JUDGED TODAY under THE PEACE
# ═══════════════════════════════════════════════════════════════════════

class TestTheDesk:

    def test_the_peace_carries_the_next_goal_and_the_board(self, world):
        from backend.game_logic import today
        desk = today.desk(world)
        goal, board = desk["peace"]["goal"], desk["peace"]["score"]
        assert goal["line"] == "Beat Mack: not beaten yet · reward 2,000 gold · then: take Vienna"
        assert board["head"] == "IF JUDGED TODAY"
        assert board["line"] == "an empire contested (0 points; ascendant at 2)"
        assert board["hint"].startswith("History judges the reign at the end of turn 44 (Early July 1807)")
        assert desk["peace"]["text"].startswith("Win the peace: hold 45 titled provinces")

    def test_the_hover_lists_the_whole_ladder(self, world):
        hint = GL.reading(world)["hint"]
        assert hint.startswith("NEXT: Beat Mack — win a battle against Mack")
        assert "THEN: Take Vienna" in hint and "DONE: none yet" in hint
        for g in GL.ladder(world)[2:]:
            assert g["title"] in hint, g["id"]
        assert "Take Berlin (while at war with Prussia)" in hint

    def test_berlin_shows_only_while_at_war_with_prussia(self, world):
        _peace_with(world, "Austria")
        GL.settle(world, GL.WHERE_REPLY)
        order = GL.order(world)
        assert "berlin" not in [g["id"] for g in order["also"]]
        assert "berlin" in [g["id"] for g in order["later"]]
        _peace_with(world, "Prussia", "WAR")
        assert "berlin" in [g["id"] for g in GL.order(world)["also"]]

    def test_partition_shows_only_while_at_war_with_austria(self, world):
        _peace_with(world, "Austria")
        GL.settle(world, GL.WHERE_REPLY)
        assert "partition" in [g["id"] for g in GL.order(world)["later"]]
        _peace_with(world, "Austria", "WAR")
        assert "partition" in [g["id"] for g in GL.order(world)["also"]]

    def test_each_goal_has_a_door_the_desk_opens(self, world):
        doors = {g["id"]: GL._door(world, g) for g in GL.ladder(world)}
        assert doors["vienna"] == {"kind": "region", "region": "Vienna"}
        assert doors["pressburg"] == {"kind": "court", "nation": "Austria"}
        assert doors["road"] == {"kind": "designs"}
        assert doors["ports"] == {"kind": "ledger", "tab": 6}
        assert doors["congress"] == {"kind": "congress"}

    def test_ints_and_strings_only(self, world):
        from backend.game_logic import today
        peace = today.desk(world)["peace"]

        def walk(v):
            assert not isinstance(v, float), v
            if isinstance(v, dict):
                for x in v.values():
                    walk(x)
            elif isinstance(v, list):
                for x in v:
                    walk(x)
        walk(peace)

    def test_no_internal_name_reaches_the_words(self, world):
        view = GL.reading(world)
        text = view["line"] + view["hint"] + GL.answer_clause(world) + GL.score(world)["hint"]
        for raw in ("out_of_war", "pressburg", "DuchyOfWarsaw", "imperial_peace", "KingdomOfItaly", "_"):
            assert raw not in text, raw


# ═══════════════════════════════════════════════════════════════════════
# 8. The turn-44 board — the Verdict's own arithmetic, in parts
# ═══════════════════════════════════════════════════════════════════════

class TestTheBoard:

    def _check(self, world):
        from backend.game_logic import game_end
        inputs = game_end.verdict_inputs(world)
        parts = game_end.score_parts(inputs)
        assert sum(p["points"] for p in parts) == game_end.verdict_tier(world, inputs)["score"]
        return parts

    def test_the_parts_sum_to_the_verdicts_score(self, world):
        self._check(world)
        for name in ("Bohemia", "Moravia", "Tyrol", "Carniola", "Croatia"):
            world.capture_region(name, "France")
        parts = {p["key"]: p for p in self._check(world)}
        assert parts["land"]["points"] == 1 and parts["land"]["held"] == 33
        world.regions["Paris"].controller = "Austria"
        world.invalidate_active_nations_cache()
        parts = {p["key"]: p for p in self._check(world)}
        assert parts["capital"]["points"] == -2

    def test_the_board_names_the_parts_in_plain_words(self, world):
        hint = GL.score(world)["hint"]
        assert "Land: you hold 28 provinces (28 at the start): 0 points; the next point at 33 provinces" in hint
        assert "The war with Austria, war score 0: 0 points (+1 point at 25 or more, −1 at −25 or less)" in hint
        assert "Score 0: a reign of triumph at 5, the ascendant empire at 2, an empire contested at −1" in hint


# ═══════════════════════════════════════════════════════════════════════
# 9. The typed answer leads with the next goal (the sibling sweep)
# ═══════════════════════════════════════════════════════════════════════

class TestTheTypedAnswer:

    def test_what_is_my_goal_leads_with_the_next_goal(self, world):
        from backend.ai.first_contact import answer_first_contact
        answer = answer_first_contact("goal", "what is my goal", world)
        assert "Next goal: Beat Mack — win a battle against Mack" in answer
        assert "Then: take Vienna." in answer

    def test_a_world_with_no_ladder_answers_as_it_did(self, world):
        from backend.ai.first_contact import answer_first_contact
        del world.moments["goals"]
        assert "Next goal" not in answer_first_contact("goal", "what is my goal", world)

    def test_what_now_names_the_next_goal(self, world):
        """The review, lane 3: "what now?" — the most natural way to ask what to
        aim for — names the next goal after the matters to decide."""
        from backend.ai.question_desk import _answer_options
        answer = _answer_options(world, "France")
        assert "Next goal: Beat Mack: not beaten yet · reward 2,000 gold · then: take Vienna." in answer
        del world.moments["goals"]
        assert "Next goal" not in _answer_options(world, "France")

    def test_how_are_we_doing_says_the_board(self, world):
        """The review, lane 3: "how are we doing?" says the turn-44 board too."""
        from backend.ai.question_desk import _answer_winning
        answer = _answer_winning(world, "France")
        assert "If judged today: an empire contested (0 points; ascendant at 2) — history judges at turn 44." in answer
        del world.moments["goals"]
        assert "If judged today" not in _answer_winning(world, "France")

    def test_the_desks_first_open_line_names_the_two_new_lines(self, world):
        """The review, lane 3: the one place the card is taught names NEXT GOAL
        and IF JUDGED TODAY; a world with no ladder reads the old line."""
        from backend.game_logic import first_open
        line = first_open._line_desk(world)
        assert line.startswith("Three things stay in view, Sire: THE PEACE")
        assert "your NEXT GOAL and how you would be judged today" in line
        assert len(line) <= first_open.LINE_CAP              # the first-open lines' 220-character cap
        del world.moments["goals"]
        assert "NEXT GOAL" not in first_open._line_desk(world)


# ═══════════════════════════════════════════════════════════════════════
# 10. An old save gains the ladder — what was done before is not paid
# ═══════════════════════════════════════════════════════════════════════

class TestTheBackfill:

    def test_an_old_save_gains_the_ladder_with_nothing_paid(self, world):
        from backend import save_manager
        del world.moments["goals"]
        world.marshals["Mack"].battles_lost += 1
        world.capture_region("Vienna", "France")
        gold = world.gold
        save_manager._backfill_goals(world)
        assert GL.armed(world)
        state = GL._state(world)
        assert state["met"]["ulm"] == {"turn": world.current_turn, "paid": "", "where": "load"}
        assert state["met"]["vienna"]["where"] == "load"
        assert world.gold == gold
        assert GL.settle(world, GL.WHERE_REPLY) == []
        assert GL.reading(world)["now"]["id"] == "pressburg"

    def test_a_save_with_a_store_is_never_overwritten(self, world):
        from backend import save_manager
        world.marshals["Mack"].battles_lost += 1
        GL.settle(world, GL.WHERE_REPLY)
        before = json.dumps(GL.store(world), sort_keys=True)
        save_manager._backfill_goals(world)
        assert json.dumps(GL.store(world), sort_keys=True) == before


# ═══════════════════════════════════════════════════════════════════════
# 11. The client — the two lines, the box, the door, the Help entry
# ═══════════════════════════════════════════════════════════════════════

class TestTheClient:

    def _read(self, name):
        return read_gd(CLIENT / "scripts" / name, encoding="utf-8")

    def test_the_desk_card_draws_the_two_lines(self):
        text = self._read("desk_lines.gd")
        assert 'const GOAL_HEAD := "NEXT GOAL — "' in text
        assert '_goal = _make_line("GoalLine")' in text and '_score = _make_line("ScoreLine")' in text
        assert '"goal": _goal.text if _goal.visible else ""' in text
        assert '"score": _score.text if _score.visible else ""' in text
        assert 'str(board.get("head", "IF JUDGED TODAY")) + " — "' in text

    def test_the_folded_desk_falls_to_the_next_goal(self):
        body = self._read("desk_lines.gd").split("func _fill_one_line", 1)[1].split("\nfunc ", 1)[0]
        assert "_goal_part()" in body and "GOAL_HEAD +" in body

    def test_every_reply_road_tells_a_goal_once(self):
        text = self._read("main.gd")
        sync = text.split("func _sync_response_hud", 1)[1].split("\nfunc ", 1)[0]
        assert "_take_goals_met(response)" in sync
        body = text.split("func _take_goals_met", 1)[1].split("\nfunc ", 1)[0]
        assert "_goals_told.has(gid)" in body and "ToastLayer.say" in body
        # the review, lanes 2 and 3: the box waits for the reply's own report
        assert "_flush_goals_met.call_deferred()" in body and "add_output(" not in body
        flush = text.split("func _flush_goals_met", 1)[1].split("\nfunc ", 1)[0]
        assert "GOAL MET" in flush and "_goals_pending.clear()" in flush
        forget = text.split("func _ic_forget_the_board", 1)[1].split("\nfunc ", 1)[0]
        assert "_goals_told.clear()" in forget and "_goals_pending.clear()" in forget

    def test_the_folded_line_keeps_the_board_and_says_the_press(self):
        body = self._read("desk_lines.gd").split("func _fill_one_line", 1)[1].split("\nfunc ", 1)[0]
        assert "_score_part()" in body and "press_words(goal.get(\"door\", {}))" in body
        # pressed at 1600×900, scale 2.0: while a matter stands the slim bar
        # shows TO DECIDE, and its hover carries the next goal and the board
        tail = body.split("TO DECIDE (%d)", 1)[1]
        assert "tip.append(GOAL_HEAD + str(next_goal.get(\"line\", \"\")))" in tail

    def test_the_designs_door_opens_the_road_page(self):
        main = self._read("main.gd")
        door = main.split("func _ic_open_door", 1)[1].split("\nfunc ", 1)[0]
        assert '"designs":' in door and "_ic_open_designs()" in door
        assert "func open_designs() -> void:" in self._read("diplomacy_wizard.gd")

    def test_help_and_keys_has_a_goals_entry_in_its_place(self):
        text = self._read("codex_terms.gd")
        terms = re.findall(r'^\t\["([^"]+)", ', text, flags=re.M)
        assert "Goals" in terms
        at = terms.index("Goals")
        assert terms[at - 1] == "Glory and grievance" and terms[at + 1] == "Great battle"


# ═══════════════════════════════════════════════════════════════════════
# 12. The seam — down, the board plays as the commit before
# ═══════════════════════════════════════════════════════════════════════

class TestTheSeam:

    def test_the_seam_list_and_its_fold(self):
        import importlib
        from tests._fun3_seams import FUN3_SEAM_FUNCTIONS, FUN3_SEAMS_DOWN
        from tests._oct27_seams import OCT27_SEAMS_DOWN
        for _row, module, name in FUN3_SEAM_FUNCTIONS:
            fn = getattr(importlib.import_module(module), name)
            assert callable(fn) and fn() is True
        assert all(spec in OCT27_SEAMS_DOWN for spec in FUN3_SEAMS_DOWN)


# ═══════════════════════════════════════════════════════════════════════
# 13. The commit hook's first run (FUN3-26)
# ═══════════════════════════════════════════════════════════════════════

class TestTheHooksRow:
    """The commit hook's first run (FUN3-26): what the whole suite found that
    the touched families had not. The real-window walk of an army's task
    (`test_dd_b_the_client_hands`'s `TestRowIC13AnArmysTaskSpeaks`) drew a
    campaign seed whose mood roll stopped the order at Davout's question, and
    the lead's own line never reached the log: the client said the order's
    head before the question's window, never the lines already said."""

    def test_an_order_stopped_by_a_question_carries_the_lines_already_said(self, world, monkeypatch):
        """The server half: the men who went before the asker said their lines,
        and the reply carries them (`voices`) beside the order's head
        (`group.said`). The walk's seeded mood is forced here: a concern of
        MILD or more rises one level."""
        import backend.main as M
        from backend.commands import executor as executor_mod
        from backend.commands import objection_v2 as ov2
        from backend.commands import strategic_executor as se_mod
        from backend.commands import take_back as TB
        from backend.commands.objection_v2 import ConcernLevel
        from backend.commands.parser import CommandParser
        from backend.game_logic import own_voice
        from fastapi.testclient import TestClient

        def mood_up(concern, rng=None):
            return ConcernLevel(min(int(concern) + 1, 4)) if int(concern) >= 1 else concern

        for module in (executor_mod, se_mod, ov2):
            monkeypatch.setattr(module, "apply_mood_variance", mood_up)
        monkeypatch.setattr(M, "world", world)
        monkeypatch.setattr(M, "game_state", {"world": world})
        monkeypatch.setattr(M, "parser", CommandParser(use_real_llm=False))
        TB.new_board()
        try:
            client = TestClient(M.app)

            def say(text, **extra):
                return client.post("/command", json=dict({"command": text}, **extra)).json()

            assert say("form the Army of the Rhine with Davout, Soult and Bernadotte")["success"]
            listing = say("Army of the Rhine, take Swabia", list_first=True)["directive"]
            ticked = [row for row in listing["rows"] if row["ticked"]]
            reply = say(listing["line"], members=[row["marshal"] for row in ticked],
                        expect_ap=sum(int(row["ap"]) for row in ticked))
        finally:
            TB.new_board()
        assert reply.get("pending_objection"), reply.get("message")
        assert reply["group"]["asked"] is True
        assert "The order waits for Soult behind Davout's question." in reply["group"]["said"]
        heard = {voice["speaker"]: voice["says"] for voice in reply.get("voices") or []}
        his = [line for kind in ("ack", "object", "bolder", "careful", "remembers")
               for line in own_voice.pool("Bernadotte", "careful", kind)]
        assert heard.get("Bernadotte") in his, reply.get("voices")
        assert heard["Bernadotte"] not in reply["group"]["said"]   # the client says it from `voices`

    def test_the_client_says_the_lines_before_his_window_and_after_every_answer(self):
        """The client half: the question's road says the lines already said,
        after the order's head (`_say_reply_voices`, as `_display_result` does);
        and the objection's answer says the resumed order's lines on its
        defiance, refusal and failure arms too, which print their own words and
        never reach `_display_result`. The driven pin is
        `TestRowIC13AnArmysTaskSpeaks`, which holds on both roads now."""
        main = read_gd(CLIENT / "scripts" / "main.gd", encoding="utf-8")
        before = main.split("func _say_the_group_before_its_question", 1)[1].split("\nfunc ", 1)[0]
        assert before.index("_show_action_cost(info)") < before.index("_say_reply_voices(response)")
        answer = main.split("func _on_objection_response", 1)[1].split("\nfunc ", 1)[0]
        defiance = answer.split('if response.get("defiance", false):', 1)[1].split("return\n", 1)[0]
        assert defiance.index("_display_defiance_result(response)") < defiance.index("_say_reply_voices(response)")
        disobey = answer.split('if response.get("disobeyed", false):', 1)[1].split("_return_control_to_player()", 1)[0]
        assert "_say_reply_voices(response)" in disobey
        failure = answer.split("\n\telse:\n", 1)[1].split("_update_war_panel_visibility()", 1)[0]
        assert "_say_reply_voices(response)" in failure
