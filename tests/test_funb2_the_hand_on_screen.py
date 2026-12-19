"""Row FUN, Session FUN-B2 — "the order of battle and the hand": the CLIENT's gate.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6; `SYSTEMS_REFERENCE.md` §244.
The server's half — the field's new laws, the road, the endpoint — is
`tests/test_funb2_the_hand_on_the_field.py`.

DRIVEN: the real battle window (`scenes/battle_field.tscn`, the scene `main.gd`
registers), headless, the scene run eight times faster. Seven real
conversations of a battle that WAITS are had with the game first — the opening
battle ordered through the real `/command`, answered through the real
`/battle_hand` (`tools/funb2_hand_walk.py`) — and the window then plays them in
twelve shots by pressing the panel's OWN buttons (`tools/funb2_hand_probe.gd`):

    the whole of it       a seat changed, a plan set and taken back, Fight, a
                          word at each stop, on to the end — in full · with
                          each round skipped by a click · with text at 130 %
    the Guard             kept for the second stop, sent in at the centre
    left to the marshal   from the card: the whole day in one press
    called off            from the card: the window closes, nothing happened
    broken off            at the first stop: the day ends there
    a click on the field  names the wing a word goes to
    the keyboard          Enter fights and goes on, digits give the words
    three shapes of window  the whole of it again in the player's own window
                          (5120x1440, the interface at 1.8: the panel stands
                          BESIDE the field) and in a small one (1600x900 at
                          200 %: the panel under the field wears its short
                          words) — that one with text at 130 % too

At every press the probe checks that what the window SENT is what the game was
sent when the conversation was recorded, and hands the window the game's own
answer the way `main.gd` does. The claims are `funb2_hand_walk.check`'s, read
off the engine's own record of what the window showed — never a picture.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb2_hand_walk as WALK  # noqa: E402
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"


def _gd(name: str) -> str:
    return read_gd(SCRIPTS / name, encoding="utf-8")


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    import backend.main as M
    from backend.commands import parse_preview
    import os
    prior = (M.world, M.game_state.get("world"), M.parser)
    floor = os.environ.get("INK_IRON_SAVE_DIR")      # the suite's save floor (conftest); the stage sets its own
    stage_dir = tmp_path_factory.mktemp("funb2_talks")
    try:
        manifest = WALK.stage(stage_dir, list(WALK.SCENES))      # raises the field for itself
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        parse_preview.invalidate()
        # the suite's pins, put back — and LEFT so (FUNB3-47: a monkeypatch set to "0" here and
        # then undone put back the "1" the stage had set; the next module of this lane staged its
        # board with the field up before any test's own pin)
        os.environ["INK_IRON_FIELD"] = "0"
        os.environ["SOVEREIGN_SCENARIO"] = "none"
        os.environ["SOVEREIGN_SEED"] = "historical"
        if floor is not None:                        # the save floor put back, never taken away (FUNB6-36)
            os.environ["INK_IRON_SAVE_DIR"] = floor
    done = WALK.walk(stage_dir, tmp_path_factory.mktemp("funb2_walk"), time_scale=8.0)
    talks = {name: json.loads((stage_dir / f"{name}.json").read_text(encoding="utf-8"))
             for name in WALK.SCENES if (stage_dir / f"{name}.json").exists()}
    return {"floor": floor, "manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "engine": done["got"]["engine_errors"], "exit": done["got"]["exit"],
            "failed": done["failed"], "talks": talks}


def _blocks(job):
    return [step["answer"].get("battle_hand") for step in job["steps"]]


def _final(job):
    return next(step["answer"]["battle_diorama"]["battlefield"] for step in job["steps"]
                if (step["answer"].get("battle_diorama") or {}).get("battlefield"))


class TestTheHandOnScreen:

    def test_the_stage_leaves_the_suites_pins_as_they_were(self, driven):
        import os
        assert driven["floor"] and os.environ.get("INK_IRON_SAVE_DIR") == driven["floor"]   # the save floor (FUNB6-36)
        assert os.environ.get("INK_IRON_FIELD") == "0"
        assert os.environ.get("SOVEREIGN_SCENARIO") == "none"
        assert os.environ.get("SOVEREIGN_SEED") == "historical"

    def test_seven_conversations_were_had_with_the_game(self, driven):
        assert set(driven["manifest"]) == set(WALK.SCENES) == {"hand", "guard", "leave", "cancel", "break",
                                                               "field", "keys"}
        for name, row in driven["manifest"].items():
            assert "error" not in row and row["why"], (name, row)
        # the whole of it meets BOTH stops and gives a word at each
        assert set(driven["manifest"]["hand"]["stops"]) == {1, 2}
        assert "2 word(s) given" in driven["manifest"]["hand"]["why"]
        assert set(driven["manifest"]["guard"]["stops"]) == {1, 2}
        assert driven["manifest"]["break"]["hours"] == 3
        assert driven["manifest"]["break"]["said_why"] == (
            "You broke off the attack after the third hour; neither army had left the field.")
        assert driven["manifest"]["cancel"]["hours"] is None

    def test_the_engine_ran_clean(self, driven):
        assert driven["errors"] == [] and driven["engine"] == [] and driven["exit"] == 0
        assert list(driven["records"]) == [shot for shot, _scene, _change in WALK.WALK]
        assert len(driven["records"]) == 13
        assert all(not record.get("error") for record in driven["records"].values())

    def test_every_claim_of_the_walk_holds(self, driven):
        assert driven["failed"] == {}

    def test_every_press_sent_what_the_game_was_sent(self, driven):
        """The buttons are the road: what the window sends for a press is the
        request the conversation was recorded with — the card whole with a
        seat change, the plan, Fight, a word and its wing, Go on."""
        for shot, job in driven["jobs"].items():
            sent = driven["records"][shot]["sent"]
            want = [step["request"] for step in job["steps"][1:]]
            assert sent == want, shot
        hand = driven["jobs"]["hand__full"]["steps"]
        assert [step["request"]["action"] for step in hand[1:5]] == ["look", "look", "look", "fight"]
        assert hand[1]["request"]["card"]["seats"]["Davout"] == "left"
        assert hand[2]["request"]["card"]["weight"] == "right" and hand[2]["request"]["card"]["mode"] == "attack"
        assert hand[3]["request"]["card"]["weight"] == ""

    def test_the_card_stands_before_the_first_hour_and_tells_nothing(self, driven):
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        card = record["rests"][0]
        block = _blocks(job)[0]
        assert card["hand"] == "card" and card["clock"] == "Before the first hour" and card["lost"] == ["0", "0"]
        assert card["banner"] == "" and not card["close"] and not card["replay"] and not card["skip_hint"]
        assert card["said"] == block["message"]
        panel = card["panel"]
        assert panel["head"] == "YOUR ORDER OF BATTLE"
        texts = [b["text"] for b in panel["buttons"]]
        assert texts[-3:] == ["Call it off", "Leave it to Ney", "Fight"]
        assert all(b["says"].strip() for b in panel["buttons"])       # every button says what it will do
        fight = next(b for b in panel["buttons"] if b["text"] == "Fight")
        # FUNB2-35: when it stops is read off the game's own stops — and a day can be over sooner
        assert fight["says"] == ("The battle begins with this order of battle. It stops for your word "
                                 "after hour 3 and after hour 6 — unless an army gives way first.")
        leave = next(b for b in panel["buttons"] if b["text"] == "Leave it to Ney")
        assert leave["says"] == ("Ney commands the whole day and spends the battle's points as the man he "
                                 "is — he may send in the Guard. You watch.")
        # FUNB2-31: nothing of the enemy's army is on the card — not in what the game
        # sent, and not laid on the field: our blocks stand, and our names alone
        assert all(row["side"] == "attacker" for row in block["record"]["blocks"].values())
        assert block["record"]["sides"]["defender"] == {"corps": [], "lead": ""}
        assert set(card["blocks"]) == set(block["record"]["blocks"])
        assert {row[5] for row in card["blocks"].values()} == {1.0}
        assert card["labels"] and all(key.startswith("attacker|") for key in card["labels"])

    def test_the_enemys_army_comes_with_the_first_hour(self, driven):
        """FUNB2-31: his blocks and his names are laid when the first hour's
        record brings them — at the first stop, and in a day left to the marshal
        from the card (the whole battle in one reply)."""
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        stop = next(r for r in record["rests"] if r["hand"] == "stop")
        told = _blocks(job)[stop["step"]]["record"]
        his = [b for b, row in told["blocks"].items() if row["side"] == "defender"]
        assert his and all(b in stop["blocks"] and stop["blocks"][b][5] > 0.5 for b in his)
        names = [f"defender|{corps['name']}" for corps in told["sides"]["defender"]["corps"]]
        assert names and all(name in stop["labels"] for name in names)
        first = record["hours"][0]["mid"]
        assert all(b in first["blocks"] for b in his) and all(name in first["labels"] for name in names)
        assert any(first["labels"][name][1] for name in names)          # ... and one of them is seen
        left = driven["records"]["leave__full"]
        final = _final(driven["jobs"]["leave__full"])
        mid = left["hours"][0]["mid"]
        assert all(b in mid["blocks"] for b in final["blocks"])
        assert all(f"{side}|{corps['name']}" in mid["labels"] for side in ("attacker", "defender")
                   for corps in final["sides"][side]["corps"])

    def test_an_answer_that_never_reaches_the_game_leaves_a_way_out(self, driven):
        """FUNB2-33: Fight pressed into a game that does not answer. Before it,
        Esc does not close a battle that waits; after it the panel says so, can
        be pressed again, and Esc puts the window away."""
        assert "card__unreached" not in driven["failed"], driven["failed"].get("card__unreached")
        record, job = driven["records"]["card__unreached"], driven["jobs"]["card__unreached"]
        assert record["sent"] == [job["steps"][1]["request"]] and job["steps"][1]["request"]["action"] == "fight"
        got = record["unreached"]
        assert got["esc_held_before"] is True
        assert got["panel"]["help"] == WALK.UNREACHED_LINE == (
            "Request failed to send. Press again, or press Esc to put the battle away.")
        assert got["panel"]["busy"] is False
        assert all(b["can"] for b in got["panel"]["buttons"] if b["answer"])
        assert got["closed_after"] is True and got["dismissed"] == 1 and got["hand_open_after"] is False

    def test_a_seat_changed_moves_the_corps_on_the_field(self, driven):
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        first, swapped = record["rests"][0], record["rests"][1]
        assert first["panel"]["seats"]["Davout"] == "right" and swapped["panel"]["seats"]["Davout"] == "left"
        assert swapped["panel"]["seats"]["Lannes"] == "right"          # the man who held it takes the place left
        rec = _blocks(job)[1]["record"]
        davout = [b for b, row in rec["blocks"].items() if row["corps"] == "Davout"]
        sheet = swapped["sheet"]
        for b in davout:
            assert first["blocks"][b][0] > sheet[0] + sheet[2] * 2 / 3          # was on the right third
            assert swapped["blocks"][b][0] < sheet[0] + sheet[2] / 3            # stands on the left third

    def test_the_rounds_stop_after_the_third_and_the_sixth_hour(self, driven):
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        stops = [r for r in record["rests"] if r["hand"] == "stop"]
        assert [r["hour"] for r in stops] == [3, 3, 6, 6]            # each stop twice: before and after its word
        assert [r["panel"]["head"] for r in stops] == [
            "HOUR 3 — THE BATTLE WAITS FOR YOUR WORD"] * 2 + ["HOUR 6 — THE BATTLE WAITS FOR YOUR WORD"] * 2
        hours = [row["hour"] for row in record["hours"]]
        assert hours == list(range(1, _final(job)["ended"] + 1))      # each hour once: none played again
        for r in stops:
            texts = [b["text"] for b in r["panel"]["buttons"]]
            assert texts[-3:] == ["Break off the attack", "Leave the rest to Ney", "Go on"]

    def test_a_word_given_is_shown_at_once(self, driven):
        """The stop waits until he goes on: the word already given is said on
        the panel, the points fall, and the wing stands as it was told."""
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        before, after = [r for r in record["rests"] if r["hand"] == "stop"][:2]
        block = _blocks(job)[after["step"]]
        assert block["given"] and all(line in " ".join(after["panel"]["lines"]) for line in block["given"])
        assert before["panel"]["purse"] == "Points to spend in this battle: 2"
        assert after["panel"]["purse"] == "Points to spend in this battle: 1"
        # the line under the field: the hour's own until a word is given, then the word
        assert before["said"] == block["record"]["timeline"][-1]["said"]
        assert after["said"] == block["given"][-1] == "You tell Ney to hold at the centre."
        word = job["steps"][after["step"]]["request"]["word"]
        assert word["word"] == "hold"
        who = block["record"]["hand"]["now"]["wings"]["attacker"][word["part"]][0]
        assert after["labels"][f"attacker|{who}"][0].endswith(" · holds")
        # ... and his line has stepped back from where it stood
        told = [b for b, st in block["record"]["timeline"][-1]["blocks"].items()
                if block["record"]["blocks"][b]["side"] == "attacker" and st[2] == word["part"]]
        assert told and all(after["blocks"][b][1] > before["blocks"][b][1] + 5.0 for b in told)

    def test_the_guard_goes_in_where_it_is_sent(self, driven):
        record, job = driven["records"]["guard__full"], driven["jobs"]["guard__full"]
        stops = [r for r in record["rests"] if r["hand"] == "stop"]
        sent = stops[-1]
        block = _blocks(job)[sent["step"]]
        assert block["given"] == ["You send in the Guard at the centre."]
        guard = [b for b, row in block["record"]["blocks"].items() if row["corps"] == "Napoleon"]
        sheet = sent["sheet"]
        for b in guard:
            x, y = sent["blocks"][b][0], sent["blocks"][b][1]
            assert sheet[0] + sheet[2] / 3 < x < sheet[0] + sheet[2] * 2 / 3          # the centre third
            assert y < stops[-2]["blocks"][b][1] - 20.0                               # up from where it waited
        final = _final(job)
        assert final["timeline"][6]["said"] == "You send in the Guard at the centre."
        assert record["hours"][6]["said"] == "You send in the Guard at the centre."

    def test_while_the_battle_waits_the_window_cannot_be_closed(self, driven):
        for shot, record in driven["records"].items():
            for rest in record["rests"]:
                if rest["what"] == "end":
                    continue
                assert rest["close_refused"] and rest["hand_open"] and rest["waiting"], (shot, rest["step"])

    def test_while_the_hours_play_the_panel_says_the_order_of_battle_as_it_stands(self, driven):
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        final = _final(job)
        row = record["hours"][1]["mid"]
        panel = row["panel"]
        assert panel["state"] == "round" and panel["head"] == "THE BATTLE GOES ON" and panel["buttons"] == []
        assert panel["help"] == "The battle goes on to the end of hour 3. It stops there for your word."
        lines = dict(zip(panel["lines"][0::2], panel["lines"][1::2]))
        assert len(lines) == len(final["sides"]["attacker"]["corps"])
        assert all(" men" in who for who in lines)
        assert any(does.endswith("— presses") for does in lines.values())
        assert "Held back" in lines.values()
        last = record["hours"][-1]["mid"]["panel"]
        assert last["help"] == "The battle goes on to its end."

    def test_one_plate_in_one_place_from_the_card_to_the_last_word(self, driven):
        record = driven["records"]["hand__full"]
        plates = {tuple(round(v) for v in r["panel"]["rect"]) for r in record["rests"] if r.get("panel")}
        plates |= {tuple(round(v) for v in row["mid"]["panel"]["rect"]) for row in record["hours"]
                   if (row.get("mid") or {}).get("panel")}
        sheets = {tuple(round(v) for v in r["sheet"]) for r in record["rests"] if r["what"] != "end"}
        assert len(plates) == 1 and len(sheets) == 1

    def test_a_click_skips_a_round_to_its_stop_and_no_further(self, driven):
        record, job = driven["records"]["hand__skip"], driven["jobs"]["hand__skip"]
        assert record["skipped_round_at_hour"] >= 1
        stops = [r for r in record["rests"] if r["hand"] == "stop"]
        assert [r["hour"] for r in stops] == [3, 3, 6, 6]
        assert all(r["waiting"] and not r["ended"] for r in stops)

    def test_left_to_the_marshal_from_the_card_the_whole_day_plays(self, driven):
        record, job = driven["records"]["leave__full"], driven["jobs"]["leave__full"]
        assert [r["hand"] for r in record["rests"] if r["what"] != "end"] == ["card"]
        assert [row["hour"] for row in record["hours"]] == list(range(1, _final(job)["ended"] + 1))
        assert record["sent"] == [job["steps"][1]["request"]]
        assert job["steps"][1]["request"]["action"] == "leave"

    def test_a_card_called_off_closes_the_window(self, driven):
        record = driven["records"]["cancel__card"]
        assert record["called_off"] and record["closed_after_call_off"]
        assert record["called_off_line"] == (
            "The attack is called off, Sire. Ney stands where he was; nothing was spent.")
        assert record["hours"] == []

    def test_an_attack_broken_off_ends_at_its_stop(self, driven):
        record, job = driven["records"]["break__full"], driven["jobs"]["break__full"]
        assert [row["hour"] for row in record["hours"]] == [1, 2, 3]
        end = record["rests"][-1]
        assert end["what"] == "end" and end["ended"] and end["hour"] == 3
        assert end["said"].startswith("You broke off the attack after the third hour")

    def test_a_click_on_the_field_names_the_wing(self, driven):
        job = driven["jobs"]["field__click"]
        press = job["steps"][2]["press"]
        assert press[1][0] == "field"
        assert driven["records"]["field__click"]["sent"][1] == job["steps"][2]["request"]

    def test_the_keyboard_fights_gives_a_word_and_goes_on(self, driven):
        job = driven["jobs"]["keys__full"]
        assert job["steps"][1]["press"] == [["key", "enter"]]
        assert [p[0] for p in job["steps"][2]["press"]] == ["key", "key"]
        assert job["steps"][3]["press"] == [["key", "enter"]]
        assert driven["records"]["keys__full"]["sent"][:3] == [step["request"] for step in job["steps"][1:4]]

    def test_at_130_per_cent_text_everything_still_stands_in_its_room(self, driven):
        record = driven["records"]["hand__text_130"]
        assert "hand__text_130" not in driven["failed"]
        for rest in record["rests"]:
            if rest.get("panel"):
                assert rest["panel_fits"], rest["step"]

    def test_close_closes_once_at_the_end(self, driven):
        for shot, record in driven["records"].items():
            if shot in ("cancel__card", "card__unreached"):
                continue
            assert record["closed"] and record["dismissed"] == 1, shot
            assert record["dismissed_before_close"] == 0, shot


class TestThreeShapesOfWindow:
    """Where the panel stands is the window's shape (`battle_field.gd` `_layout`):
    BESIDE the field where the window is wide (the player's own: 5120x1440 with
    the interface at 1.8 — the field keeps its whole height), UNDER the hour's
    line anywhere else; and on a small window the panel wears short words and
    carries the field's bottom row, so the field keeps 200 px or more."""

    def test_the_three_windows_were_walked(self, driven):
        views = {shot: driven["records"][shot]["view"] for shot in driven["records"]}
        assert views["hand__full"] == [1600.0, 900.0]
        assert views["hand__wide"] == [2844.0, 800.0]            # 5120x1440 at 1.8
        assert views["hand__small"] == views["hand__small_130"] == [800.0, 450.0]
        assert WALK.beside(views["hand__wide"])
        assert not WALK.beside(views["hand__full"]) and not WALK.beside(views["hand__small"])
        for shot in ("hand__wide", "hand__small", "hand__small_130"):
            assert shot not in driven["failed"], driven["failed"].get(shot)

    def test_on_the_players_window_the_panel_stands_beside_the_field(self, driven):
        record = driven["records"]["hand__wide"]
        rests = [r for r in record["rests"] if r["what"] != "end"]
        assert rests
        for rest in rests:
            panel, sheet = rest["panel"], rest["sheet"]
            assert panel["rect"][0] >= sheet[0] + sheet[2]             # right of the field
            assert abs(panel["rect"][1] - sheet[1]) <= 2.0             # from the field's own top
            assert panel["rect"][0] + panel["rect"][2] <= record["view"][0]
            assert 640.0 <= panel["rect"][2] <= 1000.0
            assert sheet[3] >= record["view"][1] * 0.6                 # the field keeps its height
            assert rest["speed_shown"] and panel["speed"] == ""        # the speed stays under the field
            assert rest["panel_fits"]                                  # nothing scrolls there
        card = rests[0]["panel"]
        assert card["head"] == "YOUR ORDER OF BATTLE" and card["purse"] == "Points to spend in this battle: 2"
        assert card["help_shown"] and card["help_lines"] == 2
        # every corps' row with what its man will do with the place, beside its buttons
        assert "He presses whatever stands before him." in card["lines"]
        assert "He holds his wing, and goes forward only with the odds." in card["lines"]
        stop = next(r for r in rests if r["hand"] == "stop")["panel"]
        assert stop["head"] == "HOUR 3 — THE BATTLE WAITS FOR YOUR WORD"
        assert [b["text"] for b in stop["buttons"]][-3:] == ["Break off the attack", "Leave the rest to Ney", "Go on"]

    def test_the_wings_stand_as_their_men_fight_them_on_the_players_window_too(self, driven):
        assert driven["records"]["hand__wide"]["stances_compared"] >= 30

    def test_on_a_small_window_the_panel_stands_under_the_field_in_short_words(self, driven):
        record = driven["records"]["hand__small"]
        rests = [r for r in record["rests"] if r["what"] != "end"]
        for rest in rests:
            panel, sheet = rest["panel"], rest["sheet"]
            assert panel["rect"][1] >= sheet[1] + sheet[3]             # under the field
            assert sheet[3] >= 199.0                                   # the field keeps its 200 px
            assert panel["rect"][2] < 900.0                            # a narrow panel
            assert not rest["speed_shown"] and panel["speed"] == "×1"  # the bottom row stands on the panel
            assert not rest["skip_hint"]
            foot, view = panel["foot"], record["view"]
            assert foot[1] + foot[3] <= view[1] + 1.0                  # its answers are in view
        card = rests[0]["panel"]
        assert card["purse"] == "Points: 2"
        assert [b["text"] for b in card["buttons"]][-3:] == ["Call it off", "Leave it to Ney", "Fight"]
        plan = [b["text"] for b in card["buttons"] if b["plan"]]
        assert plan == ["No plan", "Left", "Centre", "Right", "Attack", "Receive"]
        stop = next(r for r in rests if r["hand"] == "stop")["panel"]
        assert stop["head"] == "HOUR 3 — YOUR WORD" and stop["purse"] == "Points: 2"
        # (FUNB2-35: it read "Leave it to Ney" there — the card's whole-day button)
        assert [b["text"] for b in stop["buttons"]][-3:] == ["Break off", "Leave the rest", "Go on"]
        rest_of_it = next(b for b in stop["buttons"] if b["text"] == "Leave the rest")
        assert rest_of_it["says"].startswith("Ney commands the rest of the day")
        # short words on a button, the whole sentence still said by it
        short = next(b for b in stop["buttons"] if b["text"] == "Break off")
        assert short["says"].startswith("The battle ends now with the losses so far.")

    def test_the_small_window_with_text_at_130_keeps_its_answers_in_view(self, driven):
        """The tightest room there is: the help's line is let go there (each
        button still says what it will do), a row shows, the answers stand."""
        record = driven["records"]["hand__small_130"]
        rests = [r for r in record["rests"] if r["what"] != "end"]
        assert rests
        for rest in rests:
            panel = rest["panel"]
            assert panel["rows_room"] >= 28.0
            foot, view = panel["foot"], record["view"]
            assert foot[0] >= -1.0 and foot[0] + foot[2] <= view[0] + 1.0 and foot[1] + foot[3] <= view[1] + 1.0
            for button in panel["buttons"]:
                if button["answer"]:
                    rect = button["rect"]
                    assert rect[0] >= -1.0 and rect[0] + rect[2] <= view[0] + 1.0, (button["text"], rect)
            assert all(b["says"].strip() for b in panel["buttons"])
        assert any(not r["panel"]["help_shown"] for r in rests)

    def test_a_line_too_long_for_its_row_stands_under_it_and_none_is_cut(self, driven):
        """FUNB2-23, seen in the real game at 5120x1440 / 1.8: "The Guard: it
        stays held back, and goes in at your word alone (2 p" — cut off at the
        panel's edge. A corps' line stands beside its buttons where it fits and
        under them where it does not; no line of the card is cut."""
        note = "The Guard: it stays held back, and goes in at your word alone (2 points)."
        wide = next(r for r in driven["records"]["hand__wide"]["rests"] if r["hand"] == "card")["panel"]
        full = next(r for r in driven["records"]["hand__full"]["rests"] if r["hand"] == "card")["panel"]
        assert note in wide["lines"] and note in full["lines"]
        assert wide["under"] == [note]                       # 967 px of panel: under its buttons
        assert full["under"] == []                           # 1,180 px: beside them
        for panel in (wide, full):
            cut = [line for line in panel["clipped"] if " men" not in line and not line.startswith(WALK.WARNED)]
            assert cut == [], cut
        hand = _gd("battle_hand.gd")
        lay = hand.split("func _lay_card", 1)[1].split("\nfunc ", 1)[0]
        # (FUN-B3: on a narrow panel the line stands under its buttons whatever its length)
        assert "said.get_theme_font_size(\"font_size\")).x > beside):" in lay
        assert 'said.set_meta("under", true)' in lay
        fit = hand.split("func fit(", 1)[1].split("\nfunc ", 1)[0]
        assert "var resized: bool = absf(width - _fit_w) > 0.5" in fit
        assert 'tight == was_tight and not (resized and _state == "card")' in fit

    def test_the_layouts_figures_are_the_fields_own(self):
        field = _gd("battle_field.gd")
        assert "const HAND_BESIDE_MIN_W := 1500.0" in field and "const HAND_BESIDE_ASPECT := 2.2" in field
        assert "const HAND_MIN_SHEET_H := 200.0" in field
        assert (WALK.HAND_BESIDE_MIN_W, WALK.HAND_BESIDE_ASPECT) == (1500.0, 2.2)
        layout = field.split("func _layout", 1)[1].split("func _fit_verdict", 1)[0]
        assert ("var beside: bool = hand_up and view.x >= HAND_BESIDE_MIN_W "
                "and view.x >= view.y * HAND_BESIDE_ASPECT") in layout
        assert "var beside_w: float = clampf(view.x * 0.34, 640.0, 1000.0) if beside else 0.0" in layout
        assert "var folded: bool = hand_up and not beside" in layout
        assert "_btn_speed.visible = not folded" in layout
        panel = _gd("battle_hand.gd")
        assert "const NARROW_W := 900.0" in panel
        fit = panel.split("func fit(", 1)[1].split("\nfunc ", 1)[0]
        assert "var narrow: bool = width < NARROW_W" in fit
        assert "bare = room - fixed < BUTTON_H + 4.0" in fit and "_help.visible = not bare" in fit


class TestEachWingStandsAsItsCommanderFightsIt:
    """Law 8, drawn — what rule 2 of the measure is read from."""

    def test_the_walk_compared_every_wing_of_every_hour(self, driven):
        for shot in ("hand__full", "guard__full", "leave__full", "break__full"):
            assert driven["records"][shot]["stances_compared"] >= 30, shot

    def test_a_wing_that_presses_stands_nearer_the_enemy_than_one_that_holds(self, driven):
        record, job = driven["records"]["hand__full"], driven["jobs"]["hand__full"]
        final = _final(job)
        seen = 0
        for row in record["hours"][:6]:
            hour = row["hour"]
            told = final["timeline"][hour - 1]
            wings = told["wings"]["attacker"]
            ys = {}
            for part, (_who, doing) in wings.items():
                line = [row["mid"]["blocks"][b][1] for b, st in told["blocks"].items()
                        if final["blocks"][b]["side"] == "attacker" and st[2] == part]
                base = float(told["push"].get(part, 0)) / 100.0 * row["mid"]["sheet"][3] * WALK.GROUND_GIVEN
                ys[doing] = sum(line) / len(line) + base        # the ground gained taken out
            if "press" in ys and ("hold" in ys or "back" in ys):
                seen += 1
                other = ys.get("back", ys.get("hold"))
                assert ys["press"] < other - 0.04 * row["mid"]["sheet"][3], hour     # ours: nearer is higher up
        assert seen >= 4

    def test_the_figures_are_the_fields_own(self):
        field = _gd("battle_field.gd")
        assert 'const STANCE := {"press": 0.038, "hold": -0.022, "back": -0.052}' in field
        assert 'const STANCE_WORDS := {"press": "presses", "hold": "holds", "back": "gives ground"}' in field
        assert 'const STANCE_PUFFS := {"press": 6, "hold": 2, "back": 1}' in field
        assert (WALK.STANCE, WALK.STANCE_WORDS) == (
            {"press": 0.038, "hold": -0.022, "back": -0.052},
            {"press": "presses", "hold": "holds", "back": "gives ground"})
        assert "const LINE_AT := 0.35" in field and "const GROUND_GIVEN := 0.10" in field


class TestTheClaimsCanFail:
    """A claim that cannot fail is no claim: each is broken on a copy of the
    engine's own record and must be named."""

    def _miss(self, driven, shot, change):
        record = copy.deepcopy(driven["records"][shot])
        change(record)
        return WALK.check(driven["jobs"][shot], record)

    def _rest(self, record, hand, nth=0):
        return [r for r in record["rests"] if r.get("hand") == hand and r["what"] != "end"][nth]

    def test_a_card_over_the_field_or_out_of_the_window(self, driven):
        def change(record):
            card = self._rest(record, "card")
            card["panel"]["rect"][1] = card["sheet"][1] + 10.0
        misses = self._miss(driven, "hand__full", change)
        assert any("the panel lies over the field" in miss for miss in misses)

        def out(record):
            self._rest(record, "card")["panel"]["rect"][3] = 5000.0
        assert any("runs out of the window" in miss for miss in self._miss(driven, "hand__full", out))

    def test_words_that_do_not_fit_their_room(self, driven):
        def change(record):
            self._rest(record, "stop")["panel_fits"] = False
        assert any("do not fit the room" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_button_that_does_not_say_what_it_will_do(self, driven):
        def change(record):
            self._rest(record, "card")["panel"]["buttons"][0]["says"] = " "
        assert any("does not say what it will do" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_window_that_lets_itself_be_closed(self, driven):
        def change(record):
            self._rest(record, "stop")["close_refused"] = False
        assert any("let itself be closed" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_button_still_open_while_an_answer_is_on_its_way(self, driven):
        def change(record):
            self._rest(record, "card")["busy_after_press"] = False
        assert any("while an answer was on its way" in miss for miss in self._miss(driven, "hand__full", change))

    def test_the_enemy_laid_on_the_card(self, driven):
        def change(record):
            card = self._rest(record, "card")
            card["blocks"]["d0"] = [10.0, 10.0, 40.0, 20.0, 0, 1.0, 0.0]
        assert any("the enemy's block d0 is laid before the first hour" in miss
                   for miss in self._miss(driven, "hand__full", change))

        def named(record):
            self._rest(record, "card")["labels"]["defender|Mack"] = ["Mack", True, 0.0, 0.0, 80.0, 26.0]
        assert any("an enemy commander's name is laid before the first hour" in miss
                   for miss in self._miss(driven, "hand__full", named))

    def test_a_card_whose_record_carries_the_enemys_army(self, driven):
        job = copy.deepcopy(driven["jobs"]["hand__full"])
        card = job["steps"][0]["answer"]["battle_hand"]["record"]
        card["sides"]["defender"]["corps"] = [{"name": "Mack", "men": 52000}]
        misses = WALK.check(job, copy.deepcopy(driven["records"]["hand__full"]))
        assert any("the card's record carries the enemy's army" in miss for miss in misses)

    def test_an_enemy_block_or_name_that_never_came(self, driven):
        def gone(record):
            stop = self._rest(record, "stop")
            his = next(b for b in stop["blocks"] if b.startswith("d"))
            del stop["blocks"][his]
        assert any("has no block on the field at the stop" in miss for miss in self._miss(driven, "hand__full", gone))

        def unnamed(record):
            mid = record["hours"][0]["mid"]
            for key in [k for k in mid["labels"] if k.startswith("defender|")]:
                del mid["labels"][key]
        assert any("has no name on the field in hour 1" in miss for miss in self._miss(driven, "hand__full", unnamed))

    def test_a_window_with_no_way_out_when_the_game_does_not_answer(self, driven):
        def stuck(record):
            record["unreached"]["closed_after"] = False
        assert any("Esc did not put the window away" in miss for miss in self._miss(driven, "card__unreached", stuck))

        def silent(record):
            record["unreached"]["panel"]["help"] = ""
        assert any("the panel reads ''" in miss for miss in self._miss(driven, "card__unreached", silent))

        def loose(record):
            record["unreached"]["esc_held_before"] = False
        assert any("Esc put the window away while the battle waited" in miss
                   for miss in self._miss(driven, "card__unreached", loose))

    def test_the_wrong_place_marked_as_chosen(self, driven):
        def change(record):
            card = self._rest(record, "card")
            for button in card["panel"]["buttons"]:
                if button.get("seat", "").startswith("Ney|"):
                    button["on"] = button["seat"] == "Ney|left"
        assert any("Ney's row marks ['left'] as chosen" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_word_that_can_be_pressed_against_the_games_say(self, driven):
        def change(record):
            stop = self._rest(record, "stop")
            for button in stop["panel"]["buttons"]:
                if "Send in the Guard" in button["text"]:
                    button["can"] = not button["can"]
        assert any("Send in the Guard" in miss and "the game says" in miss
                   for miss in self._miss(driven, "hand__full", change))

    def test_a_word_given_and_not_said_on_the_stop(self, driven):
        def change(record):
            self._rest(record, "stop", 1)["panel"]["lines"] = []
        assert any("is not said on the stop" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_stop_whose_line_keeps_the_hours_words_after_a_word(self, driven):
        """Seen at the small window: "Ney's centre presses." under the field
        beside a name that already read "holds"."""
        def change(record):
            stop = self._rest(record, "stop", 1)
            stop["said"] = "Ney's centre presses."
        assert any("the line under the field at the stop reads" in miss
                   for miss in self._miss(driven, "hand__full", change))

    def test_a_panel_in_the_wrong_place_for_its_window(self, driven):
        def under(record):          # a wide window, and the panel under the field
            card = self._rest(record, "card")
            card["panel"]["rect"][0] = card["sheet"][0]
            card["panel"]["rect"][1] = card["sheet"][1] + card["sheet"][3] + 40.0
        assert any("on a wide window the panel does not stand beside the field" in miss
                   for miss in self._miss(driven, "hand__wide", under))

        def beside(record):         # a window that is not wide, and the panel beside the field
            card = self._rest(record, "card")
            card["panel"]["rect"][1] = card["sheet"][1]
        assert any("the panel does not stand under the field" in miss
                   for miss in self._miss(driven, "hand__full", beside))

    def test_two_speed_buttons_or_none(self, driven):
        def two(record):
            self._rest(record, "card")["speed_shown"] = True
        assert any("does not carry the one speed button" in miss for miss in self._miss(driven, "hand__small", two))

        def none(record):
            self._rest(record, "card")["speed_shown"] = False
        assert any("the speed button is not the field's own" in miss
                   for miss in self._miss(driven, "hand__wide", none))

    def test_a_line_of_the_card_cut_off_at_the_panels_edge(self, driven):
        def change(record):
            card = self._rest(record, "card")
            card["panel"]["clipped"] = ["He presses whatever stands before him."]
        assert any("is cut off at the panel's edge" in miss for miss in self._miss(driven, "hand__wide", change))

    def test_a_field_squeezed_under_the_panel(self, driven):
        def change(record):
            for rest in record["rests"]:
                if rest.get("sheet"):
                    rest["sheet"][3] = 148.0
        assert any("the field is squeezed to 148 px" in miss for miss in self._miss(driven, "hand__small", change))

    def test_the_guard_sent_to_the_centre_and_standing_on_a_wing(self, driven):
        def change(record):
            stop = self._rest(record, "stop", -1)
            job = driven["jobs"]["guard__full"]
            block = job["steps"][stop["step"]]["answer"]["battle_hand"]
            guard = next(b for b, row in block["record"]["blocks"].items() if row["corps"] == "Napoleon")
            stop["blocks"][guard][0] = stop["sheet"][0] + 5.0
        assert any("sent to the centre by a word, stands in the left" in miss
                   for miss in self._miss(driven, "guard__full", change))

    def test_a_field_or_a_panel_that_jumps(self, driven):
        def change(record):
            self._rest(record, "stop")["sheet"][3] += 40.0
        assert any("the field changed size" in miss for miss in self._miss(driven, "hand__full", change))

        def plate(record):
            self._rest(record, "stop")["panel"]["rect"][3] -= 40.0
        assert any("the panel changed its place or size" in miss for miss in self._miss(driven, "hand__full", plate))

    def test_an_hour_played_twice(self, driven):
        def change(record):
            record["hours"].insert(3, copy.deepcopy(record["hours"][1]))
        assert any("played twice or out of order" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_wing_that_presses_and_stands_where_it_was(self, driven):
        def change(record):
            job = driven["jobs"]["hand__full"]
            final = _final(job)
            row = record["hours"][1]
            told = final["timeline"][row["hour"] - 1]
            part = next(p for p, (_w, doing) in told["wings"]["attacker"].items() if doing == "press")
            for b, st in told["blocks"].items():
                if final["blocks"][b]["side"] == "attacker" and st[2] == part:
                    row["mid"]["blocks"][b][1] += 0.038 * row["mid"]["sheet"][3]
        assert any("its place is" in miss for miss in self._miss(driven, "hand__full", change))

    def test_a_name_that_does_not_say_what_its_man_does(self, driven):
        def change(record):
            row = record["hours"][1]["mid"]
            for key in row["labels"]:
                row["labels"][key][0] = row["labels"][key][0].replace(" · presses", "")
        assert any("presses, and his name reads" in miss for miss in self._miss(driven, "hand__full", change))

    def test_an_end_with_the_panel_still_up_or_no_way_out(self, driven):
        def change(record):
            end = record["rests"][-1]
            end["panel_shown"] = True
            end["close"] = False
        misses = self._miss(driven, "hand__full", change)
        assert any("the panel still stands at the end" in miss for miss in misses)
        assert any("no Close and Replay" in miss for miss in misses)

    def test_a_card_called_off_that_stays_up(self, driven):
        def change(record):
            record["closed_after_call_off"] = False
        assert any("did not close the window" in miss for miss in self._miss(driven, "cancel__card", change))

    def test_a_press_that_sends_something_else_is_the_probes_own_error(self):
        probe = (REPO / "tools" / "funb2_hand_probe.gd").read_text(encoding="utf-8")
        assert 'the window sent %s; the game was sent %s' in probe
        assert "JSON.stringify(_sorted(sent)) != JSON.stringify(_sorted(want))" in probe
        assert WALK.check({"steps": [], "scene": "hand"}, {"error": "step 2: the window sent {}"}) == [
            "step 2: the window sent {}"]


class TestTheHarness:

    def test_the_probe_drives_the_window_the_game_registers_as_the_game_does(self):
        probe = (REPO / "tools" / "funb2_hand_probe.gd").read_text(encoding="utf-8")
        assert 'load("res://scenes/battle_field.tscn")' in probe
        assert "_node.show_hand(block)" in probe and "_node.hand_final(tableau)" in probe
        assert "_node.hand_given.connect(func(body): _sent.append(body))" in probe
        assert "root.position = Vector2i(5200, 20)" in probe                  # parked off the desktop
        main = _gd("main.gd")
        result = main.split("func _on_battle_hand_result", 1)[1].split("\nfunc ", 1)[0]
        # the probe hands answers over by the same three rules
        assert "if _response_has_battle_hand_route(response):" in result
        assert "battle_diorama.hand_unreached(" in result and "_node.hand_unreached(" in probe
        assert "battle_diorama.hand_final(tableau)" in result
        assert "_close_battle_hand()" in result and "_on_command_result(response)" in result

    def test_the_parse_harness_knows_the_panel(self):
        check = (REPO / "tools" / "godot_parse_check.gd").read_text(encoding="utf-8")
        assert '"res://scripts/battle_hand.gd",' in check

    def test_the_panel_and_the_field_ask_the_game_nothing(self):
        """Golden rule 6: a view. What is pressed goes out as a signal; `main.gd`
        alone sends it."""
        for name in ("battle_hand.gd", "battle_field.gd", "battle_field_host.gd"):
            source = _gd(name)
            for banned in ("UiSettings.set_", "HTTPRequest", "api_client", "ApiClient",
                           "backend_url", "game_manager", "GameManager"):
                assert banned not in source, (name, banned)
        assert "signal act(body: Dictionary)" in _gd("battle_hand.gd")
        assert "signal hand_act(body: Dictionary)" in _gd("battle_field.gd")
        assert "signal hand_given(body: Dictionary)" in _gd("battle_field_host.gd")
        api = _gd("api_client.gd")
        assert 'func post_battle_hand(body: Dictionary, callback: Callable):' in api
        assert '_send_post("/battle_hand", body, callback)' in api

    def test_the_game_routes_the_card_first_and_holds_the_battles_reply(self):
        main = _gd("main.gd")
        routes = main.split("_pre_hud_response_routes = [", 1)[1].split("]", 1)[0]
        assert routes.index('"id": "battle_hand"') < routes.index('"id": "objection"')
        assert 'battle_diorama.hand_given.connect(_on_battle_hand_given)' in main
        given = main.split("func _on_battle_hand_given", 1)[1].split("\nfunc ", 1)[0]
        assert "api_client.post_battle_hand(body, _on_battle_hand_result)" in given
        result = main.split("func _on_battle_hand_result", 1)[1].split("\nfunc ", 1)[0]
        assert "_battle_hand_rest = response" in result
        assert 'if not ok and not response.has("action_summary"):' in result       # a request lost: he presses again
        watched = main.split("func _the_hand_battle_was_watched", 1)[1].split("\nfunc ", 1)[0]
        # FUNB2-24 (found pressing the real game: Close raised the battle again
        # and played it from its first hour): EVERY copy of the watched battle's
        # tableau in its reply is marked — the result's own and its log event's
        # (driven in the real game: `tests/test_dd_b_the_client_hands.py::
        # TestRowFunB2TheHandInTheRealGame`)
        assert "(_battle_hand_rest as Dictionary).duplicate(true)" in watched
        assert "_mark_watched(rest, (seen as Dictionary).duplicate())" in watched
        assert "_on_command_result(rest)" in watched
        mark = main.split("func _mark_watched", 1)[1].split("\nfunc ", 1)[0]
        assert 'str(key) in ["battle_diorama", "diorama"]' in mark
        assert '(value as Dictionary)["significant"] = false' in mark
        # ... the two places a reply's tableau is stashed to be raised read that mark
        assert main.count('if bool(payload.get("significant", false)):\n\t\t\tpending_diorama_data = payload') == 1
        assert main.count('if bool(diorama.get("significant", false)):\n\t\t\tpending_diorama_data = diorama') == 1
        dismissed = main.split("func _on_battle_diorama_dismissed", 1)[1].split("\nfunc ", 1)[0]
        assert dismissed.index("_the_hand_battle_was_watched()") < dismissed.index("_say_the_goals_held()")
        # the two answers that do not come through `_on_command_result`
        for handler in ("_on_objection_response", "_on_interrupt_response"):
            body = main.split(f"func {handler}", 1)[1].split("\nfunc ", 1)[0]
            assert "if _battle_hand_takes(response):" in body, handler
        swap = main.split("func _clear_pending_surfaces", 1)[1].split("\nfunc ", 1)[0]
        assert "_battle_hand_rest = null" in swap and "battle_diorama.end_hand()" in swap

    def test_a_battle_that_waits_cannot_be_closed_or_skipped_past(self):
        host = _gd("battle_field_host.gd")
        close = host.split("func _on_close_pressed", 1)[1].split("\nfunc ", 1)[0]
        assert "if _hand_open and not _hand_may_close:\n\t\treturn" in close
        # FUNB2-33: only an answer that never reached the game opens that way out
        assert host.count("_hand_may_close = true") == 1
        unreached = host.split("func hand_unreached", 1)[1].split("\nfunc ", 1)[0]
        assert "_hand_may_close = true" in unreached
        skip = host.split("func _skip_to_final", 1)[1].split("\nfunc ", 1)[0]
        assert "if _field_up and _hand_open:\n\t\t_field.skip_round()" in skip
        hidden = host.split("func _on_host_visibility", 1)[1].split("\nfunc ", 1)[0]
        assert "_hand_open = false" in hidden

    def test_the_order_card_says_what_will_happen(self):
        card = _gd("order_confirm_card.gd")
        assert 'if bool(day.get("hand", false)):' in card
        assert '" — you set your order of battle first, and hold "' in card
        assert '" to spend in it.[/color]")' in card

    def test_help_says_the_order_of_battle(self):
        terms = _gd("codex_terms.gd")
        entry = next(line for line in terms.split("\n") if line.lstrip().startswith('["Order of battle"'))
        for words in ("50,000 men or more", "a corps given a place changes with the corps that holds it",
                      "the Guard stays held back",
                      "a bold man presses whatever stands before him", "a careful man holds until he has the odds",
                      "after the third and the sixth hour", "send in the Guard (two points",
                      "the Guard goes in at your word alone", "Nothing has happened until you press Fight",
                      # (FUN-B4, November 30, 2026: a pitched battle of the turn that his marshal
                      # leads opens with his order of battle too — the sentence that said the
                      # marshal commands it went with that session)
                      "begins while the turn turns opens with your order of battle too"):
            assert words in entry, words
        assert "(see Order of battle)" in terms
        day = next(line for line in terms.split("\n") if line.lstrip().startswith('["The day\'s points"'))
        assert "a game saved before the battlefield" in day

    def test_the_panel_uses_the_palettes_tokens_only(self):
        panel = _gd("battle_hand.gd")
        assert "Color(" not in panel and "add_theme_font_size_override" not in panel
        for token in ("Utils.UI_POPUP_BG", "Utils.UI_GOLD", "Utils.UI_GOLD_BRIGHT", "Utils.UI_WARNING",
                      "Utils.UI_DISABLED_TEXT"):
            assert token in panel, token

    def test_the_first_frames_two_finds(self):
        """Seen in the first frame at 5120x1440: the card stood taller than the
        window and its own Fight was off the screen (a wrapping label that has
        no width yet asks a line for every word); and the engine's pressed face
        was too faint to find the chosen place by."""
        panel = _gd("battle_hand.gd")
        assert "_help.max_lines_visible = 2" in panel
        assert "func _flow_height(flow: Control, width: float) -> float:" in panel
        assert "func _choose(b: Button, on: bool) -> void:" in panel
        assert "face.bg_color = Utils.UI_GOLD" in panel
        field = _gd("battle_field.gd")
        layout = field.split("func _layout", 1)[1].split("func _fit_verdict", 1)[0]
        assert "_hand_room = minf(maxf(_hand_room, hand_want), most)" in layout       # the room never shrinks
        assert "hand_w, _hand_room))" in layout                                        # one plate, one size


class TestTheEnemysAttackOpensOnTheFieldFirst:
    """FUNB1-12 (`docs/BUG_FIXES.md`): the list of the enemy's turn names a
    battle's result and both sides' losses in its "Your battles" row before the
    player had opened the battle. The user, November 28, 2026: "Yes, open it
    first". A dramatic enemy attack on his corps opens on the field BEFORE the
    list — where the map plays the turn, after its march has shown the enemy
    coming and before its plaques tell the end."""

    MAIN = _gd("main.gd")

    def test_the_phases_battle_is_kept_apart_from_any_other(self):
        stash = self.MAIN.split("func _stash_diorama", 1)[1].split("\nfunc ", 1)[0]
        assert "_phase_battle = null            # FUNB1-12" in stash
        assert "_phase_battle = best" in stash and "pending_diorama_data = best" in stash

    def test_it_opens_before_the_list_on_both_roads(self):
        handler = self.MAIN.split("\nfunc _on_command_result(", 1)[1].split("\nfunc ", 1)[0]
        branch = handler.split('\t\tif response.has("enemy_phase"):\n', 1)[1]
        road = branch.split("_show_enemy_phase_dialog(response.enemy_phase, turn, wyw)", 1)[0]
        assert "elif pending_diorama_data != null and _phase_battle != null:" in road
        assert "_list_after_the_battle(response.enemy_phase, turn, wyw)" in road
        play = self.MAIN.split("func _pw_play_then_report", 1)[1].split("\nfunc ", 1)[0]
        assert "_pw_replay_then = _list_after_the_battle.bind(enemy_phase, turn, digest)" in play
        # ... between the march and the plaques
        march = play.index("await get_tree().create_timer(PW_REPLAY_MARCH_S).timeout")
        battle = play.index("if _phase_battle_opens_first():")
        plaques = play.index("_pw_replay_beat = 2")
        assert march < battle < plaques
        assert "await _the_battle_is_closed()" in play[battle:plaques]

    def test_the_list_waits_for_the_battle_window_to_close(self):
        after = self.MAIN.split("func _list_after_the_battle", 1)[1].split("\nfunc ", 1)[0]
        assert after.index("if _phase_battle_opens_first():") < after.index("await _the_battle_is_closed()") \
            < after.index("_show_enemy_phase_dialog(enemy_phase, turn, digest)")
        opens = self.MAIN.split("func _phase_battle_opens_first", 1)[1].split("\nfunc ", 1)[0]
        assert "is_same(pending_diorama_data, _phase_battle)" in opens
        assert "pending_diorama_data = null" in opens            # the chain does not raise it a second time
        assert "_phase_battle_watched = data" in opens
        assert "battle_diorama.show_diorama(data, true)" in opens
        closed = self.MAIN.split("func _the_battle_is_closed", 1)[1].split("\nfunc ", 1)[0]
        assert "await battle_diorama.dismissed" in closed
        assert "if not _day_parking and not battle_diorama.visible:" in closed

    def test_a_press_on_the_battle_does_not_end_the_maps_telling(self):
        entry = self.MAIN.split("func _input(event: InputEvent)", 1)[1].split("\nfunc ", 1)[0]
        assert "and not (battle_diorama != null and battle_diorama.visible)" in entry

    def test_the_lists_own_link_opens_a_watched_battle_as_it_ended(self):
        view = self.MAIN.split("func _on_view_field_requested", 1)[1].split("\nfunc ", 1)[0]
        assert "_the_same_battle(_phase_battle_watched, payload)" in view
        assert "battle_diorama.show_diorama(_day_fresh(payload), not seen)" in view
