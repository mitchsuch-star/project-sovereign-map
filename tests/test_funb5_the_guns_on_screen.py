"""Row FUN, Session FUN-B5 — "the guns": the CLIENT's gate.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §12; `SYSTEMS_REFERENCE.md` §247. The
server's half — the battery and its range, the guns next door, the place, the
massing, the duel, the horse, the square, each corps' own guns, the start — is
`tests/test_funb5_the_guns.py`.

DRIVEN: the real battle window (`scenes/battle_field.tscn`, the scene `main.gd`
registers), headless, the scene run eight times faster. Real conversations are
had with the game first — through the real `/command` and `/battle_hand`, every
rule of the field up and each great power's gun corps standing on the map as a
campaign of 1805 begins (`tools/funb5_guns_walk.py`) — and the window then
plays them in fifteen shots by pressing the panel's OWN buttons:

    nextdoor   Ney on Mack, Marmont's gun corps kept in Lorraine: it fires in
               from the edge of the field, and is massed at the first stop
    broughtup  the same card, Marmont brought up behind the right: his battery
               comes onto the field in its hour and duels Smola's
    centre     Marmont behind the centre, the day left to Ney
    defence    a battle that falls on the player with his battery in the
               province (turn 2, Milan): the card asks only which part
    ridden     Murat's horse comes up behind Mack's line and rides Smola's
               guns down — the day of seven corps, the fullest card there is
    silenced   Marmont's park at its 60 guns, behind the centre straight across
               from Smola's and massed there: the heavier fire silences Smola's
               (December 6: the duel was slowed, and two equal batteries hurt
               neither — so the brought-up battle no longer shows a silence)

each at 1600x900, most of them also in the player's own window (5120x1440 at
1.8) and in a small one (1600x900 at 200 %), one with text at 130 %.

The claims are `funb2_hand_walk.check`'s (FUN-B2's, FUN-B3's and FUN-B4's hold
for a battle with guns in it) and `funb5_guns_walk.gun_claims` — every battery
drawn behind its own line, every gun corps next door at its own side's edge
with its name, every shot the record tells drawn from its guns to the part it
hits, the line under the guns marked, every corps' own guns drawn and fired,
the cannon heard, a silenced battery and one ridden down saying so, and no
gun, no gun's name and no word by a line lying over a block, a name or a mark
— read off the engine's own record of what the window showed, never a
picture; and this file's own, below.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb5_guns_walk as WALK  # noqa: E402

SHOTS = [shot for shot, _scene, _change in WALK.WALK]
FULL = ("nextdoor__full", "broughtup__full", "centre__card", "defence__full", "ridden__full", "silenced__full")
WIDE = ("nextdoor__wide", "broughtup__wide", "defence__wide", "ridden__wide", "silenced__wide")
SMALL = ("nextdoor__small", "broughtup__small", "defence__small")


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    import os

    import backend.main as M
    from backend.commands import parse_preview
    prior = (M.world, M.game_state.get("world"), M.parser)
    floor = os.environ.get("INK_IRON_SAVE_DIR")      # the suite's save floor (conftest); the stage sets its own
    stage_dir = tmp_path_factory.mktemp("funb5_talks")
    try:
        manifest = WALK.stage(stage_dir)             # raises the field and the gun corps' start for itself
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        parse_preview.invalidate()
        # the suite's pins, put back — and LEFT so (FUNB3-47)
        os.environ["INK_IRON_FIELD"] = "0"
        os.environ["INK_IRON_GUN_CORPS"] = "0"
        os.environ["SOVEREIGN_SCENARIO"] = "none"
        os.environ["SOVEREIGN_SEED"] = "historical"
        if floor is not None:                        # the save floor put back, never taken away (FUNB6-36)
            os.environ["INK_IRON_SAVE_DIR"] = floor
    done = WALK.walk(stage_dir, tmp_path_factory.mktemp("funb5_walk"), time_scale=8.0)
    return {"floor": floor, "manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "exit": done["got"]["exit"], "failed": done["failed"],
            "stances": done["record"]["stances_compared"], "seen": done["record"]["guns_seen"]}


def _record(driven, shot):
    records = driven["records"]
    if isinstance(records, dict):
        return records[shot]
    return next(r for r in records if r.get("id") == shot)


def _cards(driven, shot):
    return [r for r in _record(driven, shot).get("rests") or [] if (r.get("panel") or {}).get("state") == "card"]


def _end(driven, shot):
    return next(r for r in _record(driven, shot).get("rests") or [] if r.get("what") == "end")


def _hours(driven, shot):
    return [(int(h["hour"]), h["mid"]) for h in _record(driven, shot).get("hours") or [] if h.get("mid")]


def _first_card(job) -> dict:
    return next(s["answer"]["battle_hand"] for s in job["steps"] if s["answer"].get("battle_hand"))


def _final(job) -> dict:
    return next((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama"))["battlefield"]
                for s in job["steps"]
                if ((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama") or {})
                    .get("battlefield")))


def _gun_buttons(rest):
    return [(b["text"], b["guns"].split("|")[1], bool(b["on"])) for b in rest["panel"]["buttons"] if b.get("guns")]


def _row_button_heights(rest):
    return [b["rect"][3] for b in rest["panel"]["buttons"] if b.get("seat") or b.get("guns") or b.get("plan")]


class TestTheGunsOnScreen:

    def test_the_stage_leaves_the_suites_pins_as_they_were(self, driven):
        import os
        assert driven["floor"] and os.environ.get("INK_IRON_SAVE_DIR") == driven["floor"]   # the save floor (FUNB6-36)
        assert os.environ.get("INK_IRON_FIELD") == "0"
        assert os.environ.get("INK_IRON_GUN_CORPS") == "0"
        assert os.environ.get("SOVEREIGN_SCENARIO") == "none"
        assert os.environ.get("SOVEREIGN_SEED") == "historical"

    def test_six_conversations_were_had_with_the_game_each_with_a_gun_corps(self, driven):
        """Each is the game's own battle, found on the first campaign seed that
        gives it (`funb5_guns_walk.WANTED`): the card asks where Marmont's gun
        corps goes, and the day holds what the scene is there to show."""
        manifest = driven["manifest"]
        assert set(manifest) == set(WALK.SCENES) and not any("error" in row for row in manifest.values()), manifest
        by_scene = {scene: driven["jobs"][shot] for shot, scene, _change in WALK.WALK}
        for scene, job in by_scene.items():
            card = _first_card(job)
            (gun,) = card["guns"]
            assert gun["name"] == "Marmont" and gun["guns"] >= 25, (scene, gun)
            assert [c["name"] for c in card["corps"] if c.get("battery")] == ["Marmont"], scene
            # every other corps brings guns of its own (the user's word, December 5)
            assert all(int(c.get("own_guns") or 0) >= 1 for c in card["corps"] if not c.get("battery")), scene
            want = ["edge", "left", "centre", "right"] if scene != "defence" else ["right", "centre", "left"]
            assert [c["place"] for c in gun["choices"]] == want, (scene, gun["choices"])
        for scene in ("nextdoor", "ridden"):
            (edge,) = _final(by_scene[scene])["guns"]["edge"]
            assert (edge["corps"], edge["side"], edge["guns"]) == ("Marmont", "attacker", 30), scene
        events = {scene: [e["t"] for hour in _final(job)["timeline"] for e in hour["events"]]
                  for scene, job in by_scene.items()}
        assert "silence" in events["silenced"] and "ridden" in events["ridden"]
        assert _first_card(by_scene["silenced"])["guns"][0]["guns"] == 60      # a full park
        assert _first_card(by_scene["defence"])["player_side"] == "defender"
        assert len([c for c in _first_card(by_scene["ridden"])["corps"] if not c.get("battery")]) == 6

    def test_every_shot_holds_every_claim(self, driven):
        assert driven["exit"] == 0 and not driven["errors"], driven["errors"][:4]
        assert set(driven["jobs"]) == set(SHOTS)
        assert driven["failed"] == {}, driven["failed"]

    def test_every_stance_is_read_in_a_battle_with_guns(self, driven):
        """FUN-B2's stance claims found every wing where its commander's nature
        puts it — with batteries behind the lines and gun corps at the edges."""
        for shot in FULL + WIDE + SMALL:
            assert int(driven["stances"].get(shot) or 0) >= 40, (shot, driven["stances"].get(shot))

    def test_the_guns_are_seen_firing_and_what_they_fire_on_is_marked(self, driven):
        """What the gun claims compared, counted: shots drawn from a gun corps to
        the part it hits, lines marked as under the guns, each corps' own guns
        fired at the line in front."""
        for shot in FULL + WIDE + SMALL:
            seen = driven["seen"][shot]
            assert seen["shots"] >= 10 and seen["bands"] >= 10 and seen["own"] >= 30, (shot, seen)

    def test_the_range_is_drawn_a_battery_hits_the_part_beside_its_own(self, driven):
        """"They don't need to be in the same space" (the user, December 4): in
        every battle walked some shot of a battery is drawn landing in a part it
        does not stand behind."""
        for shot in FULL + WIDE + SMALL:
            assert driven["seen"][shot]["beside"] >= 6, (shot, driven["seen"][shot])

    def test_a_line_that_gives_way_is_fired_on_no_more_by_the_hours_picture(self, driven):
        """Found at the player's own window (December 6): in the eighth hour a
        gun corps' line of fire was drawn the hour through to the ground Mack's
        broken line had held — Lannes's men stood there by the hour's end, and
        Marmont's guns read as firing on their own side. Now such fire is seen
        as the hour opens and ends as the line gives way (`battle_field.gd`
        FIRE_ON_BREAKING). The claim is `test_every_shot_holds_every_claim`'s;
        here, that it was read at all."""
        for shot in ("nextdoor__full", "nextdoor__wide", "nextdoor__small", "broughtup__full",
                     "centre__card", "ridden__full", "silenced__full"):
            assert driven["seen"][shot]["broke"] >= 1, (shot, driven["seen"][shot])

    def test_guns_next_door_are_drawn_at_the_edge_in_every_hour(self, driven):
        for shot in ("nextdoor__full", "nextdoor__wide", "nextdoor__small", "ridden__full", "ridden__wide"):
            assert driven["seen"][shot]["edge"] == 8, (shot, driven["seen"][shot])     # one gun corps, eight hours
        for shot in ("broughtup__full", "defence__full"):
            assert driven["seen"][shot]["edge"] == 0, shot

    def test_the_card_asks_where_the_gun_corps_goes_in_his_own_words(self, driven):
        first = _cards(driven, "nextdoor__full")[0]
        assert [(text, place) for text, place, _on in _gun_buttons(first)] == [
            ("From next door", "edge"), ("Behind the left", "left"), ("Behind the centre", "centre"),
            ("Behind the right", "right")]
        # (the place marked is the one the game gave: Ney's own choice of it)
        given = _first_card(driven["jobs"]["nextdoor__full"])["guns"][0]["place"]
        assert [place for _text, place, on in _gun_buttons(first) if on] == [given]
        # ... pressed: kept next door — the card comes back with that place marked
        after = _cards(driven, "nextdoor__full")[-1]
        assert [place for _text, place, on in _gun_buttons(after) if on] == ["edge"]
        assert after["panel"]["guns"] == {"Marmont": "edge"}
        # a small window: the short words
        small = _cards(driven, "nextdoor__small")[0]
        assert [text for text, _place, _on in _gun_buttons(small)] == [
            "Next door", "Behind left", "Behind centre", "Behind right"]
        # a defence: a battery in the province chooses only its part — his own left first
        mine = _cards(driven, "defence__full")[0]
        assert [(text, place) for text, place, _on in _gun_buttons(mine)] == [
            ("Behind the left", "right"), ("Behind the centre", "centre"), ("Behind the right", "left")]
        for shot in FULL + WIDE + SMALL:
            for rest in _cards(driven, shot):
                assert sum(1 for _t, _p, on in _gun_buttons(rest) if on) == 1, shot
                assert "Each corps' own guns" in rest["panel"]["lines"], shot

    def test_massed_guns_are_marked_on_the_line_they_fall_on(self, driven):
        """"Mass the guns" at a stop: in every hour the game's record has the
        player's guns massed on a part, the enemy's line there is marked as under
        MASSED guns and the words by it say so with their number; in every other
        hour no line is."""
        for shot, mine in (("nextdoor__full", "attacker"), ("nextdoor__wide", "attacker"),
                           ("defence__full", "defender"), ("defence__wide", "defender")):
            his = "defender" if mine == "attacker" else "attacker"
            timeline = _final(driven["jobs"][shot])["timeline"]
            massed_hours = worded = 0
            for hour, mid in _hours(driven, shot):
                told = timeline[hour - 1]["guns"]
                massed = told.get("massed") or {}
                # (either army may mass: a side's massed guns fall on the OTHER side's line)
                may = {f"{'defender' if side == 'attacker' else 'attacker'}|{part}" for side, part in massed.items()}
                bands = {b["key"]: bool(b.get("massed")) for b in mid["guns"]["bands"]}
                assert {key for key, on in bands.items() if on} <= may, (shot, hour, bands, massed)
                part = massed.get(mine)
                if not part:
                    continue
                massed_hours += 1
                assert bands.get(f"{his}|{part}") is True, (shot, hour, bands)
                guns = told["under"][part][0 if his == "attacker" else 1]
                words = (mid["guns"]["under"].get(f"{his}|{part}") or {}).get("words")
                if words is not None:
                    worded += 1
                    assert words == WALK._under_words(int(guns), True) and "massed" in words, (shot, hour, words)
            assert massed_hours >= 2 and worded >= 2, (shot, massed_hours, worded)

    def test_a_silenced_battery_and_one_ridden_down_say_so(self, driven):
        """What became of the guns, off the game's own record: at the day's end a
        battery the record has silenced reads "silenced" by its name, one ridden
        down "ridden down", a battery still firing neither — and the line under
        the field says each fate in the game's own sentence."""
        seen = {WALK.GUN_SILENT: 0, WALK.GUN_RIDDEN: 0}
        for shot in ("silenced__full", "silenced__wide", "ridden__full", "ridden__wide"):
            final = _final(driven["jobs"][shot])
            end = _end(driven, shot)
            for block_id, (_post, state, _hurt) in final["timeline"][-1]["guns"]["at"].items():
                if int(state) not in (WALK.GUN_FIRES, WALK.GUN_SILENT, WALK.GUN_RIDDEN):
                    continue
                row = final["blocks"][block_id]
                corps = next(c for c in final["sides"][row["side"]]["corps"] if c["name"] == row["corps"])
                words = end["guns"]["names"][f"{row['side']}|{row['corps']}"]["words"]
                guns = f"{corps['guns']} guns"
                if int(state) == WALK.GUN_SILENT:
                    seen[WALK.GUN_SILENT] += 1
                    assert words.endswith(f"{guns} · silenced"), (shot, words)
                elif int(state) == WALK.GUN_RIDDEN:
                    seen[WALK.GUN_RIDDEN] += 1
                    assert words.endswith(f"{guns} · ridden down") or words.endswith(f"{guns} · taken"), (shot, words)
                elif int(state) == WALK.GUN_FIRES:
                    assert words.endswith(guns), (shot, words)
            told = final["guns"]["told"]
            assert told and all(line in end["said"] for line in told), (shot, told, end["said"])
        assert seen[WALK.GUN_SILENT] >= 2 and seen[WALK.GUN_RIDDEN] >= 2, seen

    def test_no_gun_fires_in_an_hour_of_the_chase(self, driven):
        """Mack's army gives way on the day Murat rides the guns down: in the hours
        of the chase that follow no shot is drawn and no cannon is heard."""
        timeline = _final(driven["jobs"]["ridden__full"])["timeline"]
        gave = next(int(hour["hour"]) for hour in timeline if any(e["t"] == "give_way" for e in hour["events"]))
        chased = 0
        for hour, mid in _hours(driven, "ridden__full"):
            fx = mid.get("fx") or {}
            if hour > gave:
                chased += 1
                assert not fx.get("shots") and not fx.get("own") and not fx.get("cannon"), (hour, fx)
            else:
                assert fx.get("cannon") is True, hour
        assert chased >= 1

    def test_a_card_too_full_for_its_room_stands_close_and_keeps_every_word(self, driven):
        """Seen at 1600x900: the day of seven corps with two warnings asked 531 px
        of the 476 it had, and its warnings were under the fold; with text at
        130 % a day of six asked 513 of 472. Such a card sets the buttons of its
        rows lower and its warnings side by side — every word stays, and it
        fits. A card with room is left as it was; so is every card in the
        player's own window, where the panel takes what it asks and no more."""
        for shot in ("ridden__full", "broughtup__text_130"):
            for rest in _cards(driven, shot):
                assert rest["panel"]["close"] is True and rest["panel_fits"] is True, (shot, rest["panel_wants"])
                assert rest["panel"]["clipped"] == [], shot
        for shot in ("nextdoor__full", "broughtup__full", "centre__card", "defence__full") + WIDE:
            for rest in _cards(driven, shot):
                assert rest["panel"]["close"] is False and rest["panel_fits"] is True, (shot, rest["panel_wants"])
                assert rest["panel"]["help_lines"] == 2, shot
        # the close card's rows are lower than an open card's — and no lower than a button may be
        close = _row_button_heights(_cards(driven, "ridden__full")[0])
        open_ = _row_button_heights(_cards(driven, "nextdoor__full")[0])
        assert 30.0 <= max(close) < max(open_), (max(close), max(open_))
        # both warnings of the seven-corps day are on the card, each behind the card's own word
        # (FUN4-65, row FUN, FUN-4: "Warning: ", where it was a bare "! ")
        lines = _cards(driven, "ridden__full")[0]["panel"]["lines"]
        assert WALK.H.WARNED + "Murat ranks above Ney and will resent serving under him." in lines
        assert WALK.H.WARNED + "Bernadotte ranks above Ney and will resent serving under him." in lines
        # the player's own window: the panel takes what the card asks, not the whole column
        # (a road's line just set under its buttons asked a line for every letter)
        for shot in ("nextdoor__wide", "ridden__wide"):
            rest = _cards(driven, shot)[0]
            assert rest["panel"]["under"], shot              # (lines stand under their buttons there)
            wants, given = rest["panel_wants"]
            assert abs(wants - given) <= 1.0, (shot, wants, given)

    def test_the_card_stands_close_by_one_rule_decided_once(self):
        """`battle_hand.gd` `fit`: the card is laid OPEN for its width and room,
        measured, and laid close only if it does not fit — decided once for a
        card, a width and a room, never off the rows as they happen to stand; and
        a line that wraps is counted for the width it will have (`_row_height`)."""
        source = (REPO / "godot-client" / "project-sovereign" / "scripts" / "battle_hand.gd").read_text(encoding="utf-8")
        fit = source.split("func fit(", 1)[1].split("\nfunc ", 1)[0]
        assert "if asked != _close_for:" in fit and "_close = true" in fit
        assert fit.index("_close = false") < fit.index("_close = true")
        row = source.split("func _row_height(", 1)[1].split("\nfunc ", 1)[0]
        assert 'has_meta("wraps")' in row and "_wrapped_height(" in row
        assert "Color(" not in source
