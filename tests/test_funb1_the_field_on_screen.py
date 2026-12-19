"""Row FUN, Session FUN-B1 — "the field fights": the CLIENT's gate.

`docs/GAMEPLAY_REVIEW_2026_11_28.md` §3 and §6; `SYSTEMS_REFERENCE.md` §243.
The backend half — the field itself — is `tests/test_funb1_the_field_fights.py`.

DRIVEN: the real battle window (`scenes/battle_field.tscn`, the scene `main.gd`
registers), headless, the scene run eight times faster. Six battles are
fought fresh on the 1805 board — a campaign the game holds, the field raised,
through the real attack road (`tools/funb1_field_walk.py`: the boards are row
BA's) — and the window plays them in sixteen shots:

    a great battle won          in full · skipped · skipped then replayed ·
                                raised settled · at speed x2 · "last frame
                                only" · reduce motion · text at 130 % · and the
                                same payload with no record (the table plays)
    a small battle              in full (the brief pace)
    the enemy's attack thrown   in full (our line along the bottom; mirrored)
    back
    another court's battle      in full
    a day of battle             in full (the field, then the table and its
                                menu) · raised settled (the table at once) —
                                fought under the rule from before FUN-B2: what
                                a game saved then still holds
    the enemy's attack, neither in full · raised settled (row FUN, FUN-B2: a
    line broken                 battle on the field opens no day — it ends on
                                the field at nightfall, no table after it)

The claims are `funb1_field_walk.check`'s, read off the engine's own record of
what the window showed — never a picture.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb1_field_walk as WALK  # noqa: E402
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    mp = pytest.MonkeyPatch()
    mp.setenv("INK_IRON_FIELD", "1")        # the suite holds the field down; the stage raises it
    mp.setenv("LLM_MODE", "mock")
    try:
        payload_dir = tmp_path_factory.mktemp("funb1_payloads")
        manifest = WALK.stage(payload_dir, list(WALK.SCENES))
    finally:
        mp.undo()
    done = WALK.walk(payload_dir, tmp_path_factory.mktemp("funb1_walk"), time_scale=8.0)
    payloads = {job["id"]: json.loads(Path(job["payload"]).read_text(encoding="utf-8"))
                for job in done["jobs"]}
    return {"manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "exit": done["got"]["exit"], "failed": done["failed"], "payloads": payloads}


class TestTheFieldOnScreen:

    def test_the_stage_does_not_leave_the_field_raised(self, driven):
        import os
        assert os.environ.get("INK_IRON_FIELD") == "0"

    def test_six_battles_were_fought_for_it(self, driven):
        assert set(driven["manifest"]) == set(WALK.SCENES) == {"ulm", "small", "repulse", "watched", "day",
                                                               "night"}
        for name, row in driven["manifest"].items():
            assert "error" not in row and row["why"], name
        assert driven["manifest"]["ulm"]["gave_way"] == "defender"
        assert driven["manifest"]["repulse"]["gave_way"] == "attacker"
        # the one scene fought under the rule from before FUN-B2 (an old save's day) ...
        assert driven["manifest"]["day"]["day"] is True and driven["manifest"]["day"]["gave_way"] == ""
        assert WALK.SCENES["day"][2] is True and len(WALK.SCENES["night"]) == 2
        # ... and the same board under today's: no line broken, and no day opened
        assert driven["manifest"]["night"]["day"] is False and driven["manifest"]["night"]["gave_way"] == ""

    def test_the_engine_ran_clean(self, driven):
        assert driven["errors"] == [] and driven["exit"] == 0
        assert list(driven["records"]) == [shot for shot, _scene, _change in WALK.WALK]
        assert len(driven["records"]) == 16
        assert all(not record.get("error") for record in driven["records"].values())

    def test_every_claim_of_the_walk_holds(self, driven):
        assert driven["failed"] == {}

    def test_a_fresh_battle_tells_nothing_of_its_result_before_it_is_watched(self, driven):
        """The review's finding: the result was told before the show."""
        for shot in ("ulm__full", "small__full", "repulse__full", "watched__full", "day__full", "night__full"):
            record = driven["records"][shot]
            opened = record["opened"]
            assert record["opened_field"] and not record["opened_final"], shot
            assert opened["banner"] == "" and opened["verdict"] == "" and not opened["close"], shot
            assert opened["lost"] == ["0", "0"] and opened["clock"] == "Before the first hour", shot
            assert opened["skip_hint"] and opened["skip_words"].startswith("click anywhere to skip"), shot
            for row in record["hours"]:
                assert row["banner"] == "" and not row["close"], (shot, row["hour"])

    def test_the_hours_play_in_order_and_the_count_ends_on_the_battles_own(self, driven):
        record, payload = driven["records"]["ulm__full"], driven["payloads"]["ulm__full"]
        rec = payload["battlefield"]
        assert [row["hour"] for row in record["hours"]] == list(range(0, rec["ended"] + 1))
        end = record["end"]
        assert end["lost"] == [f"{payload['attacker']['casualties_total']:,}",
                               f"{payload['defender']['casualties_total']:,}"]
        assert end["banner"] and end["close"] and end["replay"] and not end["skip_hint"]

    def test_the_pursuit_is_played_not_added_at_the_end(self, driven):
        """FUNB1-3: Murat's 5,000 are an existing rule applied after the battle;
        the count used to jump by them at the end with nothing shown."""
        record, payload = driven["records"]["ulm__full"], driven["payloads"]["ulm__full"]
        (beat,) = [b for b in WALK._beats(payload, "pursue") if int(b.get("damage") or 0) > 0]
        (told,) = record["pursuit"]
        assert told["clock"] == "The pursuit" and told["said"] == beat["text"]
        before = WALK._n(told["lost"][1])
        assert WALK._n(record["end"]["lost"][1]) - before >= int(beat["damage"]) - 5
        assert beat["text"] in record["end"]["said"]

    def test_a_skip_gives_the_end_at_once_and_replay_plays_it_all_again(self, driven):
        skipped = driven["records"]["ulm__skip"]
        assert skipped["after_skip"]["ended"] and skipped["after_skip"]["banner"]
        assert skipped["skipped_at_hour"] < driven["payloads"]["ulm__skip"]["battlefield"]["ended"]
        again = driven["records"]["ulm__skip_then_replay"]
        hours = [row["hour"] for row in again["hours"]]
        ended = driven["payloads"]["ulm__skip_then_replay"]["battlefield"]["ended"]
        assert again["replayed"] and hours[-(ended + 1):] == list(range(0, ended + 1))

    def test_the_settings_are_kept(self, driven):
        """Last frame only, reduce motion, a settled raise: the field's last
        frame at once. Speed x2: half the time. Text at 130 %: nothing off the
        window (the walk's layout claims)."""
        for shot in ("ulm__settled", "ulm__last_frame_only", "ulm__reduce_motion", "ulm__text_130"):
            record = driven["records"][shot]
            assert record["opened_field"] and record["opened_final"], shot
            assert record["opened"]["ended"] and record["opened"]["banner"], shot
        full, fast = driven["records"]["ulm__full"], driven["records"]["ulm__speed_x2"]
        assert fast["settled_at"] <= full["settled_at"] * 0.6
        assert fast["opened"]["speed_words"] == "Speed ×2" and full["opened"]["speed_words"] == "Speed ×1"

    def test_a_small_battle_plays_in_about_ten_seconds(self, driven):
        """The session's own bar (the review, §6)."""
        assert driven["payloads"]["small__full"]["script"]["form"] == "brief"
        assert 6.0 <= driven["records"]["small__full"]["settled_at"] <= WALK.SMALL_BATTLE_S
        assert driven["records"]["ulm__full"]["settled_at"] <= WALK.GREAT_BATTLE_S

    def test_the_players_line_is_along_the_bottom_whichever_side_he_fought(self, driven):
        assert driven["payloads"]["repulse__full"]["player_side"] == "defender"
        assert driven["records"]["repulse__full"]["opened"]["low"] == "defender"
        assert driven["records"]["ulm__full"]["opened"]["low"] == "attacker"
        assert not driven["payloads"]["watched__full"]["player_side"]
        assert driven["records"]["watched__full"]["opened"]["low"] == "attacker"
        # ... and his losses are the left-hand figure
        payload, end = driven["payloads"]["repulse__full"], driven["records"]["repulse__full"]["end"]
        assert end["lost"][0] == f"{payload['defender']['casualties_total']:,}"
        assert end["sides"][0].startswith("FRANCE")

    def test_a_battle_neither_line_broke_ends_on_the_field(self, driven):
        """Row FUN, FUN-B2: the field's eight hours ARE the day — a battle
        fought on it opens none. Night falls, the field stands with its end's
        words, and no table with a day's menu follows it."""
        payload = driven["payloads"]["night__full"]
        assert "day" not in payload and payload["battlefield"]["gave_way"] == ""
        played = driven["records"]["night__full"]
        assert played["opened_field"] and played["hours"][-1]["hour"] == payload["battlefield"]["ended"] == 8
        end = played["end"]
        assert end["field_up"] and not end["tray_visible"] and end["day_room"] == 0 and not end["acts"]
        assert end["ended"] and end["close"] and end["replay"] and end["banner"]
        assert end["said"].startswith(payload["battlefield"]["why"])
        settled = driven["records"]["night__settled"]
        assert settled["opened_field"] and settled["opened_final"] and settled["end"]["field_up"]

    def test_a_day_of_battle_plays_its_clash_then_stands_its_table(self, driven):
        """What a game saved before FUN-B2 still holds — a day left open by a
        field battle (the scene is fought under that rule: `WALK.SCENES["day"]`):
        the window still plays its clash on the field and then stands the
        table with the day's lines and its menu."""
        assert driven["payloads"]["day__full"]["day"]["open"]
        played = driven["records"]["day__full"]
        assert played["opened_field"] and played["hours"][-1]["hour"] == 8
        assert not played["end"]["field_up"] and played["end"]["tray_visible"]
        assert played["end"]["day_room"] > 0 and played["end"]["acts"]
        settled = driven["records"]["day__settled"]
        assert not settled["opened_field"] and settled["end"]["day_room"] > 0

    def test_a_payload_with_no_record_plays_the_table_as_before(self, driven):
        record = driven["records"]["ulm__no_record"]
        assert "battlefield" not in driven["payloads"]["ulm__no_record"]
        assert not record["opened_field"] and not record["end"]["field_up"]
        assert record["end"]["final"] and record["end"]["acts"] and record["hours"] == []

    def test_close_closes_once(self, driven):
        for shot, record in driven["records"].items():
            assert record["closed"] and record["dismissed"] == 1, shot
            assert record["dismissed_before_close"] == 0, shot

    def test_no_name_lies_over_another_or_over_a_block_in_any_hour(self, driven):
        """FUNB1-29, seen in the frames at 5120x1440: before the first hour
        "Murat · Bold" was cut off by the Emperor's locket, and from the second
        hour it stood on his own waiting block. Only the END's frame had a
        claim to read it. Read here off the field's own layout of every hour's
        rest, for every battle played fresh — and each name whole on the sheet."""
        for shot in ("ulm__full", "small__full", "repulse__full", "watched__full", "day__full", "night__full"):
            record = driven["records"][shot]
            rec = driven["payloads"][shot]["battlefield"]
            layouts = record["layouts"]
            assert [row["hour"] for row in layouts] == list(range(0, len(rec["timeline"]) + 1)), shot
            sx, sy, sw, sh = record["opened"]["sheet"]
            for row in layouts:
                names = sorted(row["names"].items())
                assert names and row["blocks"], (shot, row["hour"])
                for index, (key, rect) in enumerate(names):
                    where = (shot, row["hour"], key)
                    assert not any(WALK._hit(rect, other) for _k, other in names[index + 1:]), where
                    assert not any(WALK._hit(rect, block) for block in row["blocks"].values()), where
                    x, y, w, h = rect
                    assert sx - 1 <= x and x + w <= sx + sw + 1 and sy - 1 <= y and y + h <= sy + sh + 1, where

    def test_a_commanders_name_stands_by_the_larger_body_of_his_men(self, driven):
        """FUNB1-29: a name stood at the middle of ALL a corps' blocks — between
        the line and the reserve when one block had been sent in and one waited
        (on top of the one that waited), between the wings when it stood on
        both (in the centre, over another's name). It stands by the largest
        body of his standing men; where two are as large, by the one in the line."""
        def gap(row, key, ids):
            x, y, w, h = row["names"][key]
            return min(abs(x + w / 2.0 - (row["blocks"][b][0] + row["blocks"][b][2] / 2.0))
                       + abs(y + h / 2.0 - (row["blocks"][b][1] + row["blocks"][b][3] / 2.0)) for b in ids)

        seen = {"split": 0, "by_the_line": 0}
        for shot in ("ulm__full", "repulse__full", "watched__full", "day__full", "small__full"):
            record = driven["records"][shot]
            rec = driven["payloads"][shot]["battlefield"]
            for row in record["layouts"][1:]:
                told = rec["timeline"][row["hour"] - 1]["blocks"]
                for side in ("attacker", "defender"):
                    for corps in rec["sides"][side]["corps"]:
                        key = f"{side}|{corps['name']}"
                        bodies = {}
                        for block in corps["blocks"]:
                            if block in row["blocks"] and told[block][2] in ("left", "centre", "right", "reserve"):
                                bodies.setdefault(told[block][2], []).append(block)
                        if "reserve" not in bodies or len(bodies) < 2 or key not in row["names"]:
                            continue
                        seen["split"] += 1
                        most = max(len(ids) for ids in bodies.values())
                        line = [b for part, ids in bodies.items() if part != "reserve" and len(ids) == most
                                for b in ids]
                        where = (shot, row["hour"], key)
                        if line:
                            seen["by_the_line"] += 1
                            assert gap(row, key, line) < gap(row, key, bodies["reserve"]), where
                        else:
                            rest = [b for part, ids in bodies.items() if part != "reserve" for b in ids]
                            assert gap(row, key, bodies["reserve"]) < gap(row, key, rest), where
        assert seen["split"] >= 1 and seen["by_the_line"] >= 1, seen     # the walk does meet the case


class TestTheClaimsCanFail:
    """A claim that cannot fail is no claim: each is broken on a copy of the
    engine's own record and must be named."""

    def _miss(self, driven, shot, change):
        record = copy.deepcopy(driven["records"][shot])
        change(record)
        return WALK.check(driven["jobs"][shot], driven["payloads"][shot], record)

    def test_a_count_that_does_not_end_on_the_battles_own(self, driven):
        def change(record):
            record["end"]["lost"] = ["1", "2"]
        assert any("losses at the end" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_result_shown_before_the_first_hour(self, driven):
        def change(record):
            record["opened"]["banner"] = "A FIELD IS WON"
        assert any("opened on its result" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_an_hour_out_of_order(self, driven):
        def change(record):
            record["hours"][2], record["hours"][3] = record["hours"][3], record["hours"][2]
        assert any("the hours played" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_block_off_the_field_and_a_name_over_another(self, driven):
        def change(record):
            end = record["end"]
            first = sorted(end["blocks"])[0]
            end["blocks"][first][0] = end["sheet"][0] + end["sheet"][2] + 400.0
            end["blocks"][first][5] = 1.0
            shown = [key for key, row in end["labels"].items() if row[1]]
            end["labels"][shown[1]][2:4] = end["labels"][shown[0]][2:4]
        misses = self._miss(driven, "ulm__full", change)
        assert any("stands off the field" in miss for miss in misses)
        assert any("lie over each other" in miss for miss in misses)

    def test_a_broken_block_whose_corner_runs_over_the_fields_edge(self, driven):
        """Row FUN, FUN-B2 (FUNB2-22), seen in a frame laid for the readers:
        when the army along the bottom broke, its blocks' tilted corners lay
        over the hour's line under the field. A broken block stays on the sheet."""
        field = (REPO / "godot-client" / "project-sovereign" / "scripts" / "battle_field.gd").read_text(
            encoding="utf-8")
        assert "const BROKEN_TILT := 0.21" in field
        assert "rear_y = clampf(rear_y, _sheet_rect.position.y + half, _sheet_rect.end.y - half)" in field
        # every broken block of every battle walked stands whole on the sheet at the end
        broken = 0
        for shot, record in driven["records"].items():
            end = record.get("end") or {}
            if not end.get("field_up") or not end.get("blocks"):
                continue
            top, height = end["sheet"][1], end["sheet"][3]
            for _block, (_x, y, w, h, mood, alpha, rot) in end["blocks"].items():
                if mood != 2 or alpha <= 0.01:
                    continue
                broken += 1
                half = (abs(math.sin(rot)) * w + abs(math.cos(rot)) * h) / 2.0
                assert top - 1 <= y - half and y + half <= top + height + 1, shot
        assert broken >= 4

        def change(record):
            end = record["end"]
            block = next(b for b, row in end["blocks"].items() if row[5] > 0.01)
            end["blocks"][block][1] = end["sheet"][1] + end["sheet"][3] - 2.0
        assert any("body runs over the field's edge" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_the_wrong_side_along_the_bottom(self, driven):
        def change(record):
            for state in (record["opened"], record["end"]):
                state["low"] = "attacker"
        assert any("along the bottom" in miss for miss in self._miss(driven, "repulse__full", change))

    def test_a_pursuit_not_told(self, driven):
        def change(record):
            record["pursuit"] = []
        assert any("the pursuit told" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_day_left_on_the_field(self, driven):
        def change(record):
            record["end"]["field_up"] = True
        assert any("the day's table did not stand" in miss for miss in self._miss(driven, "day__full", change))

    def test_a_field_that_does_not_cover_the_window(self, driven):
        """FUNB1-6, found in the real game: the log — the battle's report
        already written in it — stood readable beside the field."""
        def change(record):
            for state in [record["opened"], record["end"]] + record["hours"]:
                state["backdrop"] = [0.0, 0.0, 0.0, 0.0]
        misses = self._miss(driven, "ulm__full", change)
        assert any("does not cover the window as it opens" in miss for miss in misses)
        assert any("does not cover the window at the end" in miss for miss in misses)
        assert any("does not cover the window in hour 3" in miss for miss in misses)

    def test_a_banner_over_a_name_and_a_name_of_the_battle_over_the_losses(self, driven):
        """FUNB1-9, seen at 1600x900 with the interface at 200 %."""
        def change(record):
            end = record["end"]
            end["banner_in_row"] = False
            shown = [key for key, row in end["labels"].items() if row[1]]
            end["rects"]["banner"] = [end["labels"][shown[0]][2], end["labels"][shown[0]][3], 300.0, 40.0]
            end["rects"]["title"] = list(end["rects"]["lost_low"])
            end["verdict_fits"] = False
            end["verdict"] = "Berthier: a line with no reasons in it"
        misses = self._miss(driven, "ulm__full", change)
        assert any("the banner lies over the name of" in miss for miss in misses)
        assert any("'title' lies over 'lost_low' in the head" in miss for miss in misses)
        assert any("the end's words are cut off" in miss for miss in misses)
        assert any("the 'Why:' line" in miss for miss in misses)

    def test_an_hours_line_run_into_the_buttons(self, driven):
        def change(record):
            row = record["hours"][3]
            row["rects"]["said"][3] = row["rects"]["speed"][1] - row["rects"]["said"][1] + 30.0
        assert any("line runs into the buttons" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_banner_at_the_head_beside_the_battles_name(self, driven):
        def change(record):
            end = record["end"]
            end["banner_in_row"] = True
            end["title_shown"] = True
        assert any("the battle's name's place" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_name_over_another_or_over_a_block_in_an_hour_before_the_end(self, driven):
        """FUNB1-29: the claim reads every hour's rest, not the end's alone —
        and the window's own names against the layout as it opens."""
        def change(record):
            row = record["layouts"][2]
            names = sorted(row["names"])
            row["names"][names[1]] = list(row["names"][names[0]])
            first = record["layouts"][0]
            first["names"][sorted(first["names"])[2]] = list(first["blocks"][sorted(first["blocks"])[0]])
            shown = [key for key, label in record["opened"]["labels"].items() if label[1]]
            record["opened"]["labels"][shown[0]][2] += 40.0
        misses = self._miss(driven, "ulm__full", change)
        assert any("lie over each other at the end of hour 2" in miss for miss in misses)
        assert any("lies over a standing block before the first hour" in miss for miss in misses)
        assert any("does not stand where the field's layout puts it as the window opens" in miss
                   for miss in misses)

    def test_a_field_that_gives_no_layout_of_its_hours(self, driven):
        def change(record):
            record.pop("layouts")
        assert any("gave no layout of its hours" in miss for miss in self._miss(driven, "ulm__full", change))

    def test_a_settled_raise_is_read_on_its_last_hour_alone(self, driven):
        """A window raised settled shows the end's own, smaller sheet: the hours
        before the last are never seen on it (Replay lays the day's sheet)."""
        def change(record):
            row = record["layouts"][0]
            names = sorted(row["names"])
            row["names"][names[1]] = list(row["names"][names[0]])
        assert self._miss(driven, "ulm__settled", change) == []

        def change_last(record):
            row = record["layouts"][-1]
            names = sorted(row["names"])
            row["names"][names[1]] = list(row["names"][names[0]])
        assert any("lie over each other at the end of hour" in miss
                   for miss in self._miss(driven, "ulm__settled", change_last))

    def test_an_engine_error_fails_the_walk(self):
        """FUNB1-7: the engine's own plain lines carry no script's name — the
        walk reads them, and passes over the two at quit that are older."""
        lines = ["Godot Engine",
                 'ERROR: Condition "p_size <= 0" is true. Returning: false',
                 "WARNING: Nodes with non-equal opposite anchors will have their size overridden",
                 "WARNING: ObjectDB instances leaked at exit (run with --verbose for details).",
                 "ERROR: 4 resources still in use at exit (run with --verbose for details)."]
        engine = [line for line in lines if line.lstrip().startswith(("ERROR:", "WARNING:"))
                  and not any(known in line for known in WALK.KNOWN_AT_QUIT)]
        assert len(engine) == 2 and "p_size" in engine[0] and "anchors" in engine[1]
        source = (REPO / "tools" / "funb1_field_walk.py").read_text(encoding="utf-8")
        assert 'line.lstrip().startswith(("ERROR:", "WARNING:"))' in source
        assert "not any(known in line for known in KNOWN_AT_QUIT)" in source
        assert "an engine error: " in source

    def test_the_pace(self, driven):
        records = copy.deepcopy(driven["records"])
        records["small__full"]["settled_at"] = 19.0
        records["ulm__speed_x2"]["settled_at"] = records["ulm__full"]["settled_at"]
        misses = WALK.check_pace(records, driven["payloads"])
        assert any("a small battle took" in miss for miss in misses)
        assert any("speed x2 took" in miss for miss in misses)


class TestTheHarness:

    def test_the_probe_reads_the_window_the_game_registers(self):
        probe = (REPO / "tools" / "funb1_field_probe.gd").read_text(encoding="utf-8")
        assert 'load("res://scenes/battle_field.tscn")' in probe
        assert "_node.show_diorama(payload, bool(_job.get(\"cinematic\", true)))" in probe
        main = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        assert 'dialog_manager.register("battle_diorama", "res://scenes/battle_field.tscn")' in main

    def test_the_window_is_parked_off_the_desktop(self):
        probe = (REPO / "tools" / "funb1_field_probe.gd").read_text(encoding="utf-8")
        assert "root.position = Vector2i(5200, 20)" in probe and "root.mode = Window.MODE_WINDOWED" in probe

    def test_the_parse_harness_knows_the_field(self):
        check = (REPO / "tools" / "godot_parse_check.gd").read_text(encoding="utf-8")
        for path in ("res://scripts/battle_field.gd", "res://scripts/battle_field_host.gd",
                     "res://scenes/battle_field.tscn"):
            assert path in check, path

    def test_the_field_is_display_only(self):
        """Golden rule 6: it is fed the tableau's payload; it writes no setting
        but the battle speed the table's own button keeps, and asks no server."""
        for name in ("battle_field.gd", "battle_field_host.gd"):
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            for banned in ("UiSettings.set_", "HTTPRequest", "api_client", "ApiClient",
                           "backend_url", "game_manager", "GameManager"):
                assert banned not in source, (name, banned)
        assert "_host.keep_battle_speed(" in (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")

    def test_the_field_covers_the_whole_window(self):
        """FUNB1-6: sized by the layout, to the view — not anchored and left at nothing."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        layout = field.split("func _layout", 1)[1].split("\nfunc ", 1)[0]
        assert "\tsize = view\n" in layout and "_backdrop.size = view" in layout
        build = field.split("func _build", 1)[1].split("\nfunc ", 1)[0]
        assert "set_anchors_preset" not in build and "set_anchors_and_offsets_preset" not in build
        assert "const BACKDROP := Color(0.075, 0.062, 0.050, 1.0)" in field       # opaque

    def test_a_locket_is_sized_before_it_is_drawn(self):
        """FUNB1-7: the engine's "p_size <= 0" line, once a battle, in the real game's log."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        tag = field.split("func _tag", 1)[1].split("\nfunc ", 1)[0]
        assert tag.index("box.add_child(locket)") < tag.index("locket.setup(marshal, TAG_DIAMETER, false, sovereign)")
        assert '"diameter": TAG_DIAMETER}' in tag

    def test_a_battle_watched_from_the_list_is_not_played_twice(self):
        """FUNB1-8, seen in the real game: Charles's attack at Milan, watched
        from the enemy's list, was played again from its first hour after
        Continue. It comes up as it ended."""
        main = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        view = main.split("func _on_view_field_requested", 1)[1].split("\nfunc ", 1)[0]
        assert "_the_same_battle(pending_diorama_data, payload)" in view
        assert view.index("_day_settled_for = pending_diorama_data") < view.index("battle_diorama.show_diorama(")
        same = main.split("func _the_same_battle", 1)[1].split("\nfunc ", 1)[0]
        assert 'for key in ["battle_name", "turn", "region"]:' in same and "is_same(a, b)" in same

    def test_the_end_adapts_to_a_small_window(self):
        """FUNB1-9: the banner on the field only where it covers nothing, the
        end's words by what tells most, the broken blocks by their share of the
        sheet's width."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        end = field.split("func _show_end", 1)[1].split("\nfunc ", 1)[0]
        assert "if _banner_covers_the_field():" in end and "_banner_in_row = true" in end
        fit = field.split("func _fit_verdict", 1)[1].split("\nfunc ", 1)[0]
        assert "for k in range(_tiers.size(), -1, -1):" in fit
        assert "const MIN_SHEET_SHARE := 0.33" in field
        assert "_sheet_rect.position.x + float(_last_x.get(id, 0.5)) * _sheet_rect.size.x" in field

    def test_the_reviews_three_finds_on_the_screen(self):
        """The review, the screen's lane. FUNB1-22: the hour's line is given the
        room of the longest line the day will say (two rows of words on a
        narrow window ran into the buttons). FUNB1-23: a window resized while
        the day plays ends the hour's moves where they stand in the new layout.
        FUNB1-24: a window hidden by another road than Close stops its field."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        layout = field.split("func _layout", 1)[1].split("func _fit_verdict", 1)[0]
        assert "_said.text = _longest_line()" in layout and "_said.text = said_now" in layout
        assert "func _longest_line() -> String:" in field
        refit = field.split("func refit", 1)[1].split("func _longest_line", 1)[0]
        assert "tw.kill()" in refit and "_live.clear()" in refit and "_show_end(_ended)" in refit
        apply_ = field.split("func _apply", 1)[1].split("func _lost_at", 1)[0]
        assert "elif _after_now > 0 and _after_now <= _after.size():" in apply_
        host = (SCRIPTS / "battle_field_host.gd").read_text(encoding="utf-8")
        assert "visibility_changed.connect(_on_host_visibility)" in host
        hidden = host.split("func _on_host_visibility", 1)[1].split("func _field_done", 1)[0]
        assert "if not visible:" in hidden and "_field_stop()" in hidden
        done = host.split("func _field_done", 1)[1].split("func _field_stop", 1)[0]
        assert "if not _field_up or not visible:" in done

    def test_two_older_walks_know_the_window_by_either_script(self):
        """FUNB1-20 (the sibling sweep): they found the battle window by the
        table's script alone and would have left the field standing over their
        next frame."""
        for name in ("au3a_mode_c_walk.gd", "re5_mode_c_walk.gd"):
            source = (REPO / "tools" / name).read_text(encoding="utf-8")
            assert 'ends_with("battle_diorama.gd")' in source and 'ends_with("battle_field_host.gd")' in source, name

    def test_a_runs_record_says_whether_the_field_fought(self):
        """FUNB1-21 (the sibling sweep): a run by hand fights on the field and a
        run of the suite does not; the driver's record carries the switch."""
        sys.path.insert(0, str(REPO / "tools"))
        import playtest_driver as DRIVER
        assert "INK_IRON_FIELD" in DRIVER.BOARD_ENV_KEYS
        assert DRIVER.board_env_snapshot()["INK_IRON_FIELD"] == "0"       # the suite's pin, as recorded
        notes = (REPO / "docs" / "PLAYTESTING.md").read_text(encoding="utf-8")
        assert "INK_IRON_FIELD" in notes and "ba1_stage_battles.py" in notes

    def test_the_colours_stay_upright_and_no_name_lies_over_another(self):
        """Seen in the walk's frames: a flanking block's tricolour drawn on its
        side read as another flag; two corps side by side wrote one name over
        the other."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        assert "draw_set_transform(Vector2.ZERO, -rotation, Vector2.ONE)" in field
        assert "NOTIFICATION_LOCAL_TRANSFORM_CHANGED" in field
        tags = field.split("func _tag_rects", 1)[1].split("\nfunc ", 1)[0]
        assert "_clear_of(r, solid, 1.0) and _clear_of(r, placed, 2.0)" in tags

    def test_where_a_name_stands_is_worked_out_apart_from_moving_it(self):
        """FUNB1-29: the rule is one function that moves nothing (`_tag_rects`);
        the window places by it, and the walk reads every hour through it."""
        field = (SCRIPTS / "battle_field.gd").read_text(encoding="utf-8")
        place = field.split("func _place_tags", 1)[1].split("\nfunc ", 1)[0]
        assert "var rects := _tag_rects(spots)" in place
        hours = field.split("func layouts", 1)[1].split("\nfunc ", 1)[0]
        assert "var rects := _tag_rects(spots)" in hours and "_last_x = keep" in hours
        body = field.split("func _named_by", 1)[1].split("\nfunc ", 1)[0]
        assert "for body in [1, 0, 2, 3]:" in body and "if men.size() > best.size():" in body
        probe = (REPO / "tools" / "funb1_field_probe.gd").read_text(encoding="utf-8")
        assert '_record["layouts"] = _field().layouts()' in probe
