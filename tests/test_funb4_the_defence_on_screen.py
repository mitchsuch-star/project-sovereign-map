"""Row FUN, Session FUN-B4 — "the hand on the defence": the CLIENT's gate.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4 and §6; `SYSTEMS_REFERENCE.md` §246.
The server's half — the turn fought ahead, the door, the card for either side,
the turn going on — is `tests/test_funb4_the_hand_on_the_defence.py`.

DRIVEN: the real battle window (`scenes/battle_field.tscn`, the scene `main.gd`
registers), headless, the scene run eight times faster. Real conversations are
had with the game first — End Turn pressed through the real `/command` as turn
2 of the 1805 campaign turns (Archduke Charles falls on Massena and Teulie at
Milan, the one battle of France's in that turn), answered through the real
`/battle_hand`, every rule of the field up (`tools/funb4_defence_walk.py`) —
and the window then plays them in seven shots by pressing the panel's OWN
buttons:

    defence   fought, a word at the first stop — at 1600x900, with text at
              130 %, in the player's own window (5120x1440 at 1.8) and in a
              small one (1600x900 at 200 %)
    plan      a plan set in his own frame, then left to Massena
    leave     left to Massena from the card
    keys      the keyboard: Enter fights, a digit names his own wing

The claims are `funb2_hand_walk.check`'s — which read a defence as they read an
attack (his line at the foot, his enemy's army absent from the card, no break
off at a stop, his own left first on every row of buttons) — read off the
engine's own record of what the window showed, never a picture; and this
file's own, below.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb4_defence_walk as WALK  # noqa: E402

SHOTS = ["defence__full", "defence__text_130", "defence__wide", "defence__small", "plan__card",
         "leave__full", "keys__full"]


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    import backend.main as M
    from backend.commands import parse_preview
    from backend.game_logic import battle_field as bf
    import os
    prior = (M.world, M.game_state.get("world"), M.parser)
    floor = os.environ.get("INK_IRON_SAVE_DIR")      # the suite's save floor (conftest); the stage sets its own
    seam = bf.the_hand_reaches_the_turn
    stage_dir = tmp_path_factory.mktemp("funb4_talks")
    try:
        manifest = WALK.stage(stage_dir)                         # raises the field for itself
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        parse_preview.invalidate()
        # the suite's pins, put back — and LEFT so (FUNB3-47)
        os.environ["INK_IRON_FIELD"] = "0"
        os.environ["SOVEREIGN_SCENARIO"] = "none"
        os.environ["SOVEREIGN_SEED"] = "historical"
        if floor is not None:                        # the save floor put back, never taken away (FUNB6-36)
            os.environ["INK_IRON_SAVE_DIR"] = floor
    done = WALK.walk(stage_dir, tmp_path_factory.mktemp("funb4_walk"), time_scale=8.0)
    return {"floor": floor, "manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "engine": done["got"]["engine_errors"], "exit": done["got"]["exit"],
            "failed": done["failed"], "seam": seam,
            "stances": done["record"]["stances_compared"]}


def _record(driven, shot):
    records = driven["records"]
    if isinstance(records, dict):
        return records[shot]
    return next(r for r in records if r.get("id") == shot)


def _card_rest(driven, shot):
    return next(r for r in _record(driven, shot).get("rests") or []
                if (r.get("panel") or {}).get("state") == "card")


class TestTheDefenceOnScreen:

    def test_the_stage_leaves_the_suites_pins_and_the_seam_as_they_were(self, driven):
        import os
        assert driven["floor"] and os.environ.get("INK_IRON_SAVE_DIR") == driven["floor"]   # the save floor (FUNB6-36)
        from backend.game_logic import battle_field as bf
        assert os.environ.get("INK_IRON_FIELD") == "0"
        assert os.environ.get("SOVEREIGN_SCENARIO") == "none"
        assert os.environ.get("SOVEREIGN_SEED") == "historical"
        assert bf.the_hand_reaches_the_turn is driven["seam"] and bf.the_hand_reaches_the_turn() is True

    def test_four_conversations_were_had_with_the_game_each_a_defence_of_the_turn(self, driven):
        manifest = driven["manifest"]
        assert set(manifest) == set(WALK.SCENES) and not any("error" in row for row in manifest.values())
        for job in driven["jobs"].values():
            first = job["steps"][0]["answer"]["battle_hand"]
            assert first["player_side"] == "defender" and first["in_turn"] is True
            assert first["lead"] == "Massena" and first["enemy"] == "ArchdukeCharles"
            assert [c["name"] for c in first["corps"]] == ["Massena", "Teulie"]
            last = job["steps"][-1]["answer"]
            assert last.get("battle_hand_done") and not last.get("battle_hand")      # the turn's own reply

    def test_every_shot_holds_every_claim(self, driven):
        assert driven["exit"] == 0 and not driven["errors"], driven["errors"][:4]
        assert set(driven["jobs"]) == set(SHOTS)
        assert driven["failed"] == {}, driven["failed"]

    def test_his_line_stands_at_the_foot_and_every_stance_is_read(self, driven):
        """The stance claims read the field as drawn for the DEFENDER (`low`): his
        wings along the bottom, the attacker's along the top, the ground the
        attacker gains moving both down the screen — and they found every block
        where its commander's nature puts it."""
        for shot in ("defence__full", "defence__wide", "defence__small", "plan__card", "leave__full"):
            assert int(driven["stances"].get(shot) or 0) >= 40, (shot, driven["stances"].get(shot))

    def test_his_own_left_is_the_first_place_on_every_row(self, driven):
        """The card's places, laid as he sees them: his Left is the field's right."""
        for shot in ("defence__full", "defence__wide", "defence__small"):
            buttons = _card_rest(driven, shot)["panel"]["buttons"]
            seats = [(b["text"], b["seat"].split("|")[1]) for b in buttons if b.get("seat", "").startswith("Massena|")]
            assert seats == [("Left", "right"), ("Centre", "centre"), ("Right", "left"), ("Reserve", "reserve")], shot
            plans = [(b["text"], b["plan"]) for b in buttons if b.get("plan") and b["plan"].endswith("|attack")
                     and b["plan"].split("|")[0]]
            assert [p for _t, p in plans] == ["right|attack", "centre|attack", "left|attack"], shot
            assert plans[0][0] in ("Left", "Weight: left"), shot

    def test_a_battle_of_the_turn_cannot_be_called_off(self, driven):
        for shot in SHOTS:
            rest = _card_rest(driven, shot)
            answers = [b["answer"] for b in rest["panel"]["buttons"] if b.get("answer")]
            assert answers == ["leave", "fight"], (shot, answers)

    def test_the_card_names_who_falls_on_whom_in_one_line(self, driven):
        """(seen walking it: on the small window a second line under the field
        took the card's rows' room — the line is one line)"""
        rest = _card_rest(driven, "defence__small")
        assert rest["said"] == "Archduke Charles falls on Massena at Milan. You defend: set your order of battle, then fight."
        assert rest["panel"]["rows_room"] > 40

    def test_the_panel_names_his_wings_in_his_own_frame_while_the_hours_play(self):
        """`battle_field.gd` `_status_rows`: "On the left" is the player's own left
        (FUN-B4 found it said in the field's frame for a defence since FUN-B1)."""
        source = (REPO / "godot-client" / "project-sovereign" / "scripts" / "battle_field.gd").read_text(encoding="utf-8")
        rows = source.split("func _status_rows(", 1)[1].split("\nfunc ", 1)[0]
        assert '("On the " + _own_part(place))' in rows
        own = source.split("func _own_part(", 1)[1].split("\nfunc ", 1)[0]
        assert "if _mirror and part in" in own
