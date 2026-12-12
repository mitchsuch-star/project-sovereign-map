"""Row FUN, Session FUN-B3 — "the roads onto the field": the CLIENT's gate.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.2 and §6; `SYSTEMS_REFERENCE.md` §245.
The server's half — the field's law 12, the map's reading, the card, the fog,
the closed road — is `tests/test_funb3_the_roads_to_the_field.py`.

DRIVEN: the real battle window (`scenes/battle_field.tscn`, the scene `main.gd`
registers), headless, the scene run eight times faster. Three real
conversations of a battle with roads in it are had with the game first — the
opening ordered through the real `/command`, answered through the real
`/battle_hand`, FUN-B3's rules up (`tools/funb3_roads_walk.py`) — and the
window then plays them in eight shots by pressing the panel's OWN buttons:

    roads     the opening as the map has it, every hour watched — at 1600x900,
              with text at 130 %, in the player's own window (5120x1440 at 1.8)
              and in a small one (1600x900 at 200 %)
    seat      Davout, who comes up behind the line, sent to the centre
    behind    Davout at Munich comes up BEHIND Mack — at 1600x900, in the
              player's own window and in the small one

The claims are `funb2_hand_walk.check`'s — FUN-B2's, which read a battle with
roads in it as they read one without, and the roads' own (`_road_claims`,
`_mark_claims`, `_roads_played`) — read off the engine's own record of what the
window showed, never a picture.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb2_hand_walk as CHECKS  # noqa: E402
import funb3_roads_walk as WALK  # noqa: E402

SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"


def _gd(name: str) -> str:
    return (SCRIPTS / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    import backend.main as M
    from backend.commands import parse_preview
    from backend.commands.combat_executor import CombatExecutor
    import os
    prior = (M.world, M.game_state.get("world"), M.parser)
    floor = os.environ.get("INK_IRON_SAVE_DIR")      # the suite's save floor (conftest); the stage sets its own
    rolls = (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold)
    stage_dir = tmp_path_factory.mktemp("funb3_talks")
    try:
        manifest = WALK.stage(stage_dir)                         # raises the field for itself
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
    done = WALK.walk(stage_dir, tmp_path_factory.mktemp("funb3_walk"), time_scale=8.0)
    return {"floor": floor, "manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "engine": done["got"]["engine_errors"], "exit": done["got"]["exit"],
            "failed": done["failed"], "rolls": rolls}


def _blocks(job):
    return [step["answer"].get("battle_hand") for step in job["steps"]]


def _final(job):
    return next(step["answer"]["battle_diorama"]["battlefield"] for step in job["steps"]
                if (step["answer"].get("battle_diorama") or {}).get("battlefield"))


def _tableau(job):
    return next(step["answer"]["battle_diorama"] for step in job["steps"]
                if (step["answer"].get("battle_diorama") or {}).get("battlefield"))


SHOTS = ["roads__full", "roads__text_130", "seat__card", "behind__full", "roads__wide", "behind__wide",
         "roads__small", "behind__small", "horse__full", "horse__wide"]


class TestTheRoadsOnScreen:

    def test_the_stage_leaves_the_suites_pins_and_the_games_rolls_as_they_were(self, driven):
        import os
        assert driven["floor"] and os.environ.get("INK_IRON_SAVE_DIR") == driven["floor"]   # the save floor (FUNB6-36)
        from backend.commands.combat_executor import CombatExecutor
        from backend.game_logic import battle_field as bf
        assert os.environ.get("INK_IRON_FIELD") == "0"
        assert os.environ.get("SOVEREIGN_SCENARIO") == "none"
        assert os.environ.get("SOVEREIGN_SEED") == "historical"
        assert (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold) == driven["rolls"]
        assert bf.a_corps_comes_by_its_road() is True

    def test_three_conversations_were_had_with_the_game_the_roads_up(self, driven):
        assert set(driven["manifest"]) == set(WALK.SCENES) == {"roads", "seat", "behind", "horse"}
        for name, row in driven["manifest"].items():
            assert "error" not in row and row["why"], (name, row)
        roads = _final(driven["jobs"]["roads__full"])
        ours = {c["name"]: (c.get("road", ""), c.get("hour", 0)) for c in roads["sides"]["attacker"]["corps"]}
        assert ours["Ney"] == ("", 0) and ours["Davout"][0] == "own"
        assert sum(1 for road, _hour in ours.values() if road in ("left", "right")) >= 2
        behind = _final(driven["jobs"]["behind__full"])
        davout = next(c for c in behind["sides"]["attacker"]["corps"] if c["name"] == "Davout")
        assert davout["road"] == "behind" and davout["seat"] == "behind"
        assert davout["closes"] == 1 and "Mack's road back" in behind["why"]

    def test_the_engine_ran_clean(self, driven):
        assert driven["errors"] == [] and driven["engine"] == [] and driven["exit"] == 0
        assert list(driven["records"]) == SHOTS == [shot for shot, _scene, _change in WALK.WALK]
        assert all(not record.get("error") for record in driven["records"].values())

    def test_every_claim_of_the_walk_holds(self, driven):
        assert driven["failed"] == {}

    def test_every_press_sent_what_the_game_was_sent(self, driven):
        for shot, job in driven["jobs"].items():
            assert driven["records"][shot]["sent"] == [step["request"] for step in job["steps"][1:]], shot
        seat = driven["jobs"]["seat__card"]["steps"]
        assert seat[1]["request"]["action"] == "look"
        assert seat[1]["request"]["card"]["seats"]["Davout"] == "centre"

    def test_the_card_lays_our_corps_that_stand_and_marks_the_ones_on_the_road(self, driven):
        for shot in ("roads__full", "roads__wide", "roads__small", "behind__full", "behind__wide"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            card, block = record["rests"][0], _blocks(job)[0]
            told = block["record"]["blocks"]
            standing = {b for b, row in told.items() if row["at"] != "off"}
            assert standing and {told[b]["corps"] for b in standing} == {"Ney"}, shot
            assert all(card["blocks"][b][5] > 0.99 for b in standing), shot
            assert all(card["blocks"][b][5] < 0.01 for b in told if b not in standing), shot
            # each corps still on the road waits at an edge, named, with its hour —
            # wherever the sheet has the room (a mark gives way to a name and to a
            # block; on the smallest window the panel's rows say it)
            words = " | ".join(str(mark[0]) for mark in card["marks"].values())
            assert card["marks"], shot
            for corps in block["corps"]:
                if corps["road"] and card["sheet"][3] >= CHECKS.ROAD_MARKS_FROM_H:
                    # (a mark calls a corps what it is: "the Guard", "Murat's horse")
                    called = "the Guard" if corps["guard"] else corps["shown"]
                    assert called in words, (shot, called, words)
                    assert CHECKS_HOUR[corps["hour"]] + " hour" in words, (shot, words)
            assert "Ney" not in words                                # he stands on the field

    def test_a_mark_waits_at_the_edge_its_corps_comes_in_by(self, driven):
        record, job = driven["records"]["behind__wide"], driven["jobs"]["behind__wide"]
        card, block = record["rests"][0], _blocks(job)[0]
        sheet = card["sheet"]
        by_corps = {}
        for words, x, y, w, h in card["marks"].values():
            for corps in block["corps"]:
                if corps["shown"] in words:
                    by_corps[corps["name"]] = (x, y, w, h)
        mid_x, mid_y = sheet[0] + sheet[2] / 2.0, sheet[1] + sheet[3] / 2.0
        # Davout comes up behind Mack: the far edge (ours is the bottom, theirs the top)
        x, y, w, h = by_corps["Davout"]
        assert y < mid_y and abs((x + w / 2.0) - mid_x) < sheet[2] * 0.2
        # Lannes comes in on our right, Bernadotte on our left
        assert by_corps["Lannes"][0] > mid_x and by_corps["Bernadotte"][0] + by_corps["Bernadotte"][2] < mid_x
        roads = driven["records"]["roads__wide"]["rests"][0]
        davout = next(m for m in roads["marks"].values() if "Davout" in m[0])
        assert davout[2] > roads["sheet"][1] + roads["sheet"][3] / 2.0      # behind our own line: the near edge

    def test_a_closed_place_says_the_games_own_reason(self, driven):
        record, job = driven["records"]["behind__full"], driven["jobs"]["behind__full"]
        panel, block = record["rests"][0]["panel"], _blocks(job)[0]
        rows = {c["name"]: c for c in block["corps"]}
        by_seat = {b["seat"]: b for b in panel["buttons"] if b.get("seat")}
        for place in ("left", "centre", "right", "reserve"):
            button = by_seat[f"Davout|{place}"]
            assert not button["can"] and not button["on"]
            assert button["says"] == ("He comes onto the field behind Mack's line, so that is where he "
                                      "fights.")
        assert by_seat["Lannes|right"]["on"] and not by_seat["Lannes|left"]["can"]
        assert by_seat["Lannes|left"]["says"] == rows["Lannes"]["closed"] == (
            "He comes onto the field on your right, so that is where he fights.")
        assert by_seat["Ney|left"]["says"] == (
            "He opens the battle: his corps holds the whole front until the others come up.")
        # the place his road gives him says the road, and what the man does there
        assert by_seat["Lannes|right"]["says"].startswith(
            "Lannes comes up on your right in the second hour, from Franche-Comte. He presses")
        roads = driven["records"]["roads__full"]["rests"][0]["panel"]
        davout = {b["seat"]: b for b in roads["buttons"] if b.get("seat", "").startswith("Davout|")}
        assert davout["Davout|left"]["on"] and davout["Davout|centre"]["can"] and davout["Davout|right"]["can"]
        assert not davout["Davout|reserve"]["can"]
        assert davout["Davout|reserve"]["says"] == "He comes up behind your line and goes straight into it."
        assert davout["Davout|centre"]["says"].startswith("Davout comes up behind your line and goes in at the centre.")

    def test_the_card_says_each_road_and_cuts_no_line(self, driven):
        for shot in ("roads__full", "roads__wide", "behind__full", "behind__wide", "roads__text_130"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            panel, block = record["rests"][0]["panel"], _blocks(job)[0]
            lines = " ".join(panel["lines"])
            for corps in block["corps"]:
                if corps["road_says"]:
                    assert corps["road_says"] in lines, (shot, corps["name"])
            names = {f"{c['shown']} · " for c in block["corps"]}
            cut = [line for line in panel["clipped"] if not any(line.startswith(n) for n in names)
                   and not line.startswith(CHECKS.WARNED)]
            assert cut == [], (shot, cut)

    def test_a_corps_is_not_seen_before_its_hour_and_stands_on_the_field_from_it(self, driven):
        record, job = driven["records"]["roads__full"], driven["jobs"]["roads__full"]
        final = _final(job)
        hours = {int(row["hour"]): row for row in record["hours"] if row.get("mid")}
        assert sorted(hours) == list(range(1, final["ended"] + 1))
        for corps in final["sides"]["attacker"]["corps"]:
            if not corps.get("road"):
                continue
            for hour, played in hours.items():
                seen = [played["mid"]["blocks"][b][5] for b in corps["blocks"]]
                if hour < corps["hour"]:
                    assert max(seen) < 0.05, (corps["name"], hour)
                elif hour > corps["hour"]:
                    told = final["timeline"][hour - 1]["blocks"]
                    assert all(a > 0.5 for a, b in zip(seen, corps["blocks"]) if told[b][1] != 2), (
                        corps["name"], hour)

    def test_a_corps_behind_the_enemy_stands_behind_his_line(self, driven):
        for shot in ("behind__full", "behind__wide"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            final = _final(job)
            davout = next(c for c in final["sides"]["attacker"]["corps"] if c["name"] == "Davout")
            checked = 0
            for played in record["hours"]:
                hour = int(played["hour"])
                told = final["timeline"][hour - 1]
                if hour <= davout["hour"] or not played.get("mid") or not told.get("rear"):
                    continue
                shown = played["mid"]["blocks"]
                his = [shown[b][1] for b, state in told["blocks"].items()
                       if final["blocks"][b]["side"] == "defender" and state[2] in ("left", "centre", "right")
                       and state[1] != 2 and abs(shown[b][6]) < 0.1]
                ours = [shown[b][1] for b, state in told["blocks"].items()
                        if final["blocks"][b]["side"] == "attacker" and b not in told["rear"]
                        and state[2] in ("left", "centre", "right") and state[1] != 2 and abs(shown[b][6]) < 0.1]
                if not his or not ours:
                    continue
                for b in told["rear"]:
                    assert shown[b][1] < min(his) < max(ours), (shot, hour, b)   # ours at the bottom, theirs above
                    checked += 1
            assert checked >= 2, shot
            # ... and the panel says so of him
            said = [row for played in record["hours"] if played.get("mid")
                    for row in (played["mid"].get("panel") or {}).get("lines") or []]
            assert "Behind the enemy's line: his road back is closed" in said, shot

    def test_the_panel_says_where_and_when_each_corps_still_on_the_road_comes(self, driven):
        record = driven["records"]["roads__full"]
        first = next(row for row in record["hours"] if int(row["hour"]) == 1)
        lines = first["mid"]["panel"]["lines"]
        rows = dict(zip(lines[0::2], lines[1::2]))
        davout = next(does for name, does in rows.items() if name.startswith("Davout "))
        murat = next(does for name, does in rows.items() if name.startswith("Murat "))
        assert davout == "Comes up behind your line in the second hour"
        assert murat == "Comes up on your right in the fifth hour, and is held back"     # (every corps says its side)
        stop = next(r for r in record["rests"] if r["hand"] == "stop")
        assert "Still to come: Murat's horse, on your right in the fifth hour." in stop["panel"]["lines"]

    def test_a_gift_stands_by_its_commanders_name_in_the_hour_it_tells(self, driven):
        record, job = driven["records"]["roads__full"], driven["jobs"]["roads__full"]
        final = _final(job)
        lannes = next(c for c in final["sides"]["attacker"]["corps"] if c["name"] == "Lannes")
        assert lannes["gift"]["name"] == "Roland of the Army" and lannes["gift"]["at"] == "arrive"
        by_hour = {int(row["hour"]): row["mid"]["labels"]["attacker|Lannes"][0]
                   for row in record["hours"] if row.get("mid")}
        assert by_hour[lannes["hour"]].endswith(" · Roland of the Army")
        assert "Roland" not in by_hour[lannes["hour"] + 2]
        card = record["rests"][0]
        assert card["labels"]["attacker|Ney"][0] == "Ney · Bold · Bravest of the Brave"   # at work all day: said as it opens

    def test_a_mark_stands_through_its_corps_hour_and_no_longer(self, driven):
        """(The blind readers: with the mark gone as the blocks appeared, nothing
        said which edge they had come by. The review: a mark for a corps that
        never came stayed after the day had ended.)"""
        record, job = driven["records"]["roads__full"], driven["jobs"]["roads__full"]
        final = _final(job)
        gave = next((int(h["hour"]) for h in final["timeline"]
                     if any(e.get("t") == "give_way" for e in h["events"])), 99)
        rest = next(r for r in reversed(record["rests"]) if any(row.get("marks") for row in r.get("layouts") or []))
        in_its_hour = 0
        for row in rest["layouts"]:
            for key, _rect in (row.get("marks") or {}).items():
                hour = int(key.split("|")[1])
                assert int(row["hour"]) <= hour, (key, row["hour"])     # gone the hour after its corps came
                assert int(row["hour"]) < gave, (key, row["hour"])      # none once an army has given way
                in_its_hour += int(row["hour"]) == hour
        assert in_its_hour >= 1                                         # ... and it stood through that hour
        end = next(r for r in record["rests"] if r.get("what") == "end")
        assert not end.get("marks")                                     # the day is over: nobody is "to come"

    def test_a_mark_says_what_happens_at_its_edge(self, driven):
        card = driven["records"]["roads__full"]["rests"][0]
        words = [str(mark[0]) for mark in (card.get("marks") or {}).values()]
        assert words
        for text in words:
            assert text[0].isupper() and "\n" not in text, text
            assert re.fullmatch(r".+ comes? up here in the (second|third|fourth|fifth|sixth) hour", text), text
        assert any("the Guard" in text or "The Guard" in text for text in words)      # called what it is
        assert any("'s horse" in text for text in words)

    def test_the_horses_charge_is_seen_and_said(self, driven):
        """The user's word, November 29, 2026: "do cavalry behave differently?
        if not, assure they do"."""
        for shot in ("horse__full", "horse__wide"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            final = _final(job)
            charged = [(int(hour["hour"]), e) for hour in final["timeline"] for e in hour["events"]
                       if e.get("t") == "charge"]
            assert charged and charged[0][1]["corps"] == "Murat" and charged[0][1]["broke"] >= 1, shot
            shown = next(row for row in record["hours"] if int(row["hour"]) == charged[0][0] and row.get("mid"))
            assert shown["mid"]["said"].startswith("Murat's horse charges Mack's shaken "), shot
            assert shown["mid"]["said"].endswith("breaks and runs."), shot
            # the button said what the horse would do, before it was pressed
            stop = next(b for b in _blocks(job) if b and b.get("state") == "stop")
            says = [o["does"] for o in stop["offer"] if o["word"] == "horse" and o["ok"]]
            assert says and all("may break at once" in line or "will charge them when they waver" in line
                                for line in says), says

    def test_the_horse_rides_and_does_not_fire(self, driven):
        """The user's word at his own play, November 30, 2026: "they just shoot
        like normal units in the visual". A block of horse is given no volley
        in any hour; before the enemy its squadrons ride at him, and are seen
        out of the line in the hour's picture; the charge sends every squadron
        in at once; and the foot beside it still fires."""
        for shot in ("horse__full", "horse__wide"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            final = _final(job)
            horse = {b for b, row in final["blocks"].items() if row["arm"] == "cavalry"}
            assert horse, shot
            rode = charged = 0
            for played in record["hours"]:
                fx = (played.get("mid") or {}).get("fx")
                assert fx is not None, (shot, played["hour"])
                assert not horse & set(fx["volleys"]), (shot, played["hour"])            # never a volley
                assert any(b not in horse for b in fx["volleys"]), (shot, played["hour"])   # the foot fires
                for b in horse & set(fx["rides"]):
                    rode += 1
                    if fx["rides"][b] == 2:                 # by turns, twice: one is out at the hour's picture
                        assert fx["out"].get(b, 0) >= 1, (shot, played["hour"])
                if fx["charges"]:
                    charged += 1
                    late = played["late"]["fx"]
                    assert set(fx["charges"]) <= horse
                    for b in fx["charges"]:
                        assert late["out"][b] == late["of"][b] >= 1, (shot, played["hour"])   # all together
            assert rode >= 2 and charged >= 1, shot

    def test_the_end_counts_the_men_who_stood_on_the_field(self, driven):
        for shot in ("roads__full", "roads__wide", "roads__small"):
            record, job = driven["records"][shot], driven["jobs"][shot]
            tableau = _tableau(job)
            end = next(r for r in record["rests"] if r.get("what") == "end")
            ours = tableau["attacker"]
            assert ours["committed_total"] < ours["marched_total"]
            assert end["men"][0] == (f"{ours['committed_total']:,} men\nof {ours['marched_total']:,} "
                                     f"in their corps"), shot
            assert end["men"][1] == f"{tableau['defender']['committed_total']:,} men"
            assert end["said"].startswith(_final(job)["why"])


CHECKS_HOUR = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"]


class TestAClaimThatCannotFailIsNoClaim:
    """Each of the roads' claims, broken on a copy of the record, is named."""

    def _misses(self, driven, shot, change):
        job, record = driven["jobs"][shot], copy.deepcopy(driven["records"][shot])
        change(record, job)
        return CHECKS.check(job, record)

    def test_the_untouched_records_pass(self, driven):
        for shot in SHOTS:
            assert CHECKS.check(driven["jobs"][shot], copy.deepcopy(driven["records"][shot])) == [], shot

    def test_a_closed_place_that_can_be_pressed(self, driven):
        def change(record, _job):
            for button in record["rests"][0]["panel"]["buttons"]:
                if button.get("seat") == "Lannes|left":
                    button["can"] = True
        assert any("Lannes's place is his road's" in miss
                   for miss in self._misses(driven, "roads__full", change))

    def test_a_corps_on_the_road_drawn_on_the_card(self, driven):
        def change(record, job):
            told = _blocks(job)[0]["record"]["blocks"]
            off = next(b for b, row in told.items() if row["at"] == "off")
            record["rests"][0]["blocks"][off][5] = 1.0
        assert any("still on the road, is drawn on the card" in miss
                   for miss in self._misses(driven, "roads__full", change))

    def test_a_corps_with_no_mark(self, driven):
        def change(record, _job):
            record["rests"][0]["marks"] = {}
        assert any("no mark at the field's edge names him" in miss
                   for miss in self._misses(driven, "roads__full", change))

    def test_a_mark_over_a_name(self, driven):
        def change(record, _job):
            row = record["rests"][0]["layouts"][0]
            name = next(iter(row["names"].values()))
            row["marks"] = {"left|2": list(name)}
        assert any("lies over a commander's name" in miss
                   for miss in self._misses(driven, "roads__full", change))

    def test_a_block_seen_before_its_corps_has_come(self, driven):
        def change(record, job):
            final = _final(job)
            off = next(b for b, state in final["timeline"][0]["blocks"].items() if state[2] == "off")
            first = next(row for row in record["hours"] if int(row["hour"]) == 1)
            first["mid"]["blocks"][off][5] = 0.9
        assert any("is seen before its corps has come" in miss
                   for miss in self._misses(driven, "roads__full", change))

    def test_a_corps_behind_the_enemy_drawn_in_our_own_line(self, driven):
        def change(record, job):
            final = _final(job)
            for played in record["hours"]:
                told = final["timeline"][int(played["hour"]) - 1]
                if not played.get("mid") or not told.get("rear"):
                    continue
                ours = [played["mid"]["blocks"][b][1] for b, state in told["blocks"].items()
                        if final["blocks"][b]["side"] == "attacker" and b not in told["rear"]
                        and state[2] in ("left", "centre", "right")]
                for b in told["rear"]:
                    played["mid"]["blocks"][b][1] = max(ours)
        assert any("does not stand behind his line" in miss
                   for miss in self._misses(driven, "behind__full", change))

    def test_a_mark_that_still_waits_for_a_corps_that_has_come(self, driven):
        def change(record, _job):
            late = next(row for row in record["hours"] if int(row["hour"]) == 4 and row.get("mid"))
            late["mid"]["marks"] = {"back|2": ["Davout comes up here in the second hour", 0, 0, 10, 10]}
        assert any("a mark still waits for Davout" in miss
                   for miss in self._misses(driven, "roads__full", change))

    # the horse rides (the user's word, November 30, 2026)

    @staticmethod
    def _an_hour_the_horse_rode(record):
        return next(row for row in record["hours"] if ((row.get("mid") or {}).get("fx") or {}).get("rides"))

    def test_a_block_of_horse_that_fires(self, driven):
        def change(record, job):
            horse = next(b for b, row in _final(job)["blocks"].items() if row["arm"] == "cavalry")
            self._an_hour_the_horse_rode(record)["mid"]["fx"]["volleys"][horse] = 4
        assert any("is horse and fires a volley like foot" in miss
                   for miss in self._misses(driven, "horse__full", change))

    def test_a_block_of_horse_that_stands_idle_before_the_enemy(self, driven):
        def change(record, _job):
            self._an_hour_the_horse_rode(record)["mid"]["fx"]["rides"] = {}
        assert any("is horse before the enemy and does not ride at him" in miss
                   for miss in self._misses(driven, "horse__full", change))

    def test_a_charge_that_is_not_drawn(self, driven):
        def change(record, _job):
            for row in record["hours"]:
                fx = (row.get("mid") or {}).get("fx") or {}
                if fx.get("charges"):
                    fx["charges"] = []
        assert any("the charge of Murat's horse is not drawn" in miss
                   for miss in self._misses(driven, "horse__full", change))

    def test_a_charge_with_every_squadron_still_in_its_line(self, driven):
        def change(record, _job):
            for row in record["hours"]:
                if row.get("late"):
                    row["late"]["fx"]["out"] = {}
        assert any("is out of its line when the charge is looked at" in miss
                   for miss in self._misses(driven, "horse__full", change))

    def test_a_charge_that_was_never_looked_at(self, driven):
        def change(record, _job):
            for row in record["hours"]:
                row.pop("late", None)
        assert any("the charge was never looked at" in miss
                   for miss in self._misses(driven, "horse__full", change))

    def test_a_block_of_foot_that_fires_no_volley(self, driven):
        def change(record, _job):
            self._an_hour_the_horse_rode(record)["mid"]["fx"]["volleys"] = {}
        assert any("stands before the enemy and fires no volley" in miss
                   for miss in self._misses(driven, "horse__full", change))


class TestTheClientsSeams:

    def test_the_field_reads_the_road_off_the_record(self):
        text = _gd("battle_field.gd")
        for needle in ('func _road_edge(side: String, corps: Dictionary) -> String:',
                       'func _entry(side: String, corps: Dictionary, size: Vector2 = Vector2.ZERO) -> Vector2:',
                       'func _charge(entry: Dictionary, spots: Dictionary, hs: float) -> void:',
                       'func _day_over_at(i: int) -> bool:',
                       'func _rear_at(i: int) -> Array:', 'func _mark_rects(spots: Dictionary, taken: Array)',
                       'func _behind_y(i: int, his: String, part: String) -> float:', '"marks": marked'):
            assert needle in text, needle
        # the enemy's corps are never marked: the marks are laid for the side along the bottom alone
        body = text[text.index("func _mark_rects("):text.index("func _mark_size(")]
        assert "for corps in _corps_of(_low):" in body and "_corps_of(_other(_low))" not in body
        # ... and a mark stands on its own side of the lines, or it is not drawn
        assert "if its_side and _sheet_rect.grow(-1.0).encloses(r)" in body

    def test_the_horse_rides_where_the_foot_fires(self):
        """The user's word, November 30, 2026: "they just shoot like normal
        units in the visual". In the one function that lays an hour's smoke a
        block of horse is turned aside BEFORE a volley is laid for it — it
        rides instead; and the walk reads how the hour was drawn off the field
        itself."""
        text = _gd("battle_field.gd")
        fire = text[text.index("func _fire("):text.index("func _tell_events(")]
        assert fire.index('if b.arm == "cavalry":') < fire.index("var puff := Puff.new()")
        assert 'if b.arm == "cavalry":\n\t\t\t\t\t_ride_at_them(' in fire and "\t\t\t\t\tcontinue\n" in fire
        for needle in ('const STANCE_RIDES := {"press": 2, "hold": 1, "back": 0}',
                       "func _ride_at_them(id, side: String, part: String, doing: String, mood_before: int,",
                       "func _ride_reach(id, side: String, part: String, spots: Dictionary) -> Vector2:",
                       "func _charges_here(side: String, part: String) -> bool:",
                       "func fx_now() -> Dictionary:", "func pass_of(k: int) -> float:",
                       "func reach_of(k: int) -> float:", "tw.tween_callback(b.ride_out.bind(reach, 1, true))",
                       "b.rest()                 # no squadron left out of its line"):
            assert needle in text, needle
        # the dust is the horse's own: no flash in it
        puff = text[text.index("class Puff:"):text.index("class Trail:")]
        assert "var flash: float = 0.0 if dust else" in puff and "var tint: Color = BRASS if dust else SMOKE" in puff
        probe = (REPO / "tools" / "funb2_hand_probe.gd").read_text(encoding="utf-8")
        assert 'out["fx"] = (field.fx_now() as Dictionary).duplicate(true)' in probe
        assert '_shoot(late, "hour_%02d_charge" % _hour_seen)' in probe
        # ... and Help says what the screen shows
        entry = next(line for line in _gd("codex_terms.gd").splitlines() if '"The horse on the battlefield"' in line)
        assert "does not fire" in entry and "fights as any corps does" not in entry

    def test_the_card_closes_what_the_game_closes(self):
        text = _gd("battle_hand.gd")
        assert 'if str(corps.get("closed", "")) != "":\n\t\treturn str(corps.get("closed", ""))' in text
        assert 'var coming := str(_block.get("coming_line", ""))' in text
        assert ('_help.text = "Each corps comes onto the field from the side it marched from, in its own '
                'hour. " \\\n' in text)
        assert "said.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART" in text

    def test_the_walk_of_record_is_three_shapes_of_window(self):
        windows = {tuple(change.get("window") or (1600, 900)) + (change.get("scale", 1.0),)
                   for _shot, _scene, change in WALK.WALK}
        assert windows == {(1600, 900, 1.0), (5120, 1440, 1.8), (1600, 900, 2.0)}

    def test_the_older_walks_stage_the_battle_they_were_written_for(self):
        """FUN-B1's and FUN-B2's walks of record hold this session's rules down
        while they stage (`funb1_field_walk.before_the_roads`)."""
        one = (REPO / "tools" / "funb1_field_walk.py").read_text(encoding="utf-8")
        two = (REPO / "tools" / "funb2_hand_walk.py").read_text(encoding="utf-8")
        # (FUN-B6 holds its own field rule down on the same line: `before_the_share`)
        assert "with _quiet(), before_the_roads(not roads)" in one
        assert "with TestClient(M.app) as client, before_the_roads(not roads)" in two
        assert "roads=True, scenes=SCENES" in (REPO / "tools" / "funb3_roads_walk.py").read_text(encoding="utf-8")
