"""Row FUN, Session FUN-5 (December 12, 2026) — THE SEA MADE PLAIN, the client.

The sea map (the fifth M mode) and the straits' marks, driven: the REAL game
map (`scenes/map.gd`) fed the boot board's own payloads (`GET /test`,
`GET /map_topology`) by `tools/fun5_sea_probe.gd`, at the player's own window
(5120 x 1377) and at 1600 x 900. The M key's cycle walks to "Sea"; every
strait's mark and every sea's plate is hovered with a real mouse motion and
its tooltip read back as drawn; a press on a mark shows the sea map, and in
the sea map opens the crossing; a world without the sea rows leaves the sea
mode and says so. The words are the backend's own rows (shown = applied):
the pins compare the tooltip with the row it was drawn from.

The probe's first run found FUN5 (the Atlantic's plate): "its straits are
closed to our armies" of a sea on which no strait lies — a sea's line names
its own straits now, or says none lies on it.
"""

import contextlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands.parser import CommandParser

_REPO = pathlib.Path(__file__).resolve().parents[1]
_PROJECT = _REPO / "godot-client" / "project-sovereign"
_PROBE = _REPO / "tools" / "fun5_sea_probe.gd"

_CANDIDATES = [
    os.environ.get("GODOT_BIN", ""),
    r"C:\Users\User\Downloads\Godot_v4.4.1-stable_win64.exe"
    r"\Godot_v4.4.1-stable_win64.exe",
    "godot",
    "godot4",
]

SETUPS = {"his": [5120, 1377], "small": [1600, 900]}


def _engine():
    for candidate in _CANDIDATES:
        if not candidate:
            continue
        if os.path.sep in candidate or "/" in candidate:
            if pathlib.Path(candidate).is_file():
                return candidate
            continue
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _flat(text):
    """The tooltip wraps a line at its spaces: read back, joined."""
    return re.sub(r"\s+", " ", str(text)).strip()


def _fits(rec):
    """FUN5-14: no drawn line is wider than its box (the press found a
    strait's "A strait between Constantinople and Anatolia: …" and a voyage's
    reason running off the box's right edge at the player's setup)."""
    fit = rec["fit"]
    assert fit["inner"] > 0, rec
    assert fit["widest"] <= fit["inner"] + 0.5, (fit, rec.get("lines"))


@pytest.fixture(scope="module")
def payloads():
    with pytest.MonkeyPatch.context() as mp:
        for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
            mp.delenv(key, raising=False)
        mp.setenv("LLM_MODE", "mock")
        with contextlib.redirect_stdout(io.StringIO()):
            M._reset_world_state()
        mp.setattr(M, "parser", CommandParser(use_real_llm=False))
        client = TestClient(M.app)
        with contextlib.redirect_stdout(io.StringIO()):
            test = client.get("/test").json()
            topology = client.get("/map_topology").json()
    gs = test["game_state"]
    overlay = gs["naval_overlay"]
    old = {k: v for k, v in overlay.items() if k not in ("seas", "straits", "crossings")}
    return {"game_state": gs, "topology": topology, "overlay": overlay, "old": old}


@pytest.fixture(scope="module")
def engine():
    found = _engine()
    if found is None:
        pytest.skip("Godot engine not on this machine — the driven pins skip, "
                    "and a skip is not a pass")
    return found


@pytest.fixture(scope="module")
def driven(engine, payloads, tmp_path_factory):
    base = tmp_path_factory.mktemp("fun5_sea")
    out = {}
    for setup, size in SETUPS.items():
        spec = base / f"spec_{setup}.json"
        spec.write_text(json.dumps({"topology": payloads["topology"],
                                    "game_state": payloads["game_state"],
                                    "old_overlay": payloads["old"], "size": size}),
                        encoding="utf-8")
        record = base / f"out_{setup}.json"
        log = base / f"godot_{setup}.log"
        proc = subprocess.run(
            [engine, "--headless", "--path", str(_PROJECT), "--log-file", str(log),
             "--script", str(_PROBE), "--", str(spec), str(record)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300, cwd=str(_PROJECT))
        assert record.is_file(), proc.stdout[-2000:] + proc.stderr[-2000:]
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        assert (text + proc.stdout + proc.stderr).count("SCRIPT ERROR") == 0, text[-3000:]
        got = json.loads(record.read_text(encoding="utf-8"))
        assert got["done"] is True and got["fatal"] == "", got.get("fatal")
        out[setup] = got
    return out


class TestTheBootBoardSendsTheSea:
    """The payload the client reads — the probe's input, pinned on its own."""

    def test_seven_straits_and_four_seas_ride_the_summary(self, payloads):
        overlay = payloads["overlay"]
        assert [s["name"] for s in overlay["straits"]] == [
            "the Belt", "the Bosphorus", "the Dardanelles", "the Sound",
            "the Strait of Bonifacio", "the Strait of Gibraltar", "the Strait of Messina"]
        assert [s["id"] for s in overlay["seas"]] == [
            "atlantic", "baltic", "mediterranean", "black_sea"]
        # at boot only the Bosphorus is open to France: no enemy fleet sails
        # the Black Sea; the Royal Navy holds the other three
        assert [s["name"] for s in overlay["straits"] if s["open"]] == ["the Bosphorus"]
        assert [s["commander"] for s in overlay["seas"]] == ["Britain", "Britain", "Britain", ""]

    def test_a_seas_line_names_its_own_straits(self, payloads):
        lines = {s["id"]: s["line"] for s in payloads["overlay"]["seas"]}
        assert lines["baltic"].endswith("The Belt and the Sound are closed to our armies.")
        assert lines["mediterranean"].endswith(
            "The Dardanelles, the Strait of Bonifacio, the Strait of Gibraltar and the "
            "Strait of Messina are closed to our armies.")
        assert lines["black_sea"].endswith("The Bosphorus is open to our armies.")
        # FUN5 (the probe's find): no strait lies on the Atlantic
        assert "strait" not in lines["atlantic"].split(".")[0]
        assert lines["atlantic"].endswith(
            "No strait lies on it: each crossing's dashed line on the map says whether our "
            "armies may cross it.")


@pytest.mark.parametrize("setup", list(SETUPS))
class TestTheSeaMap:

    def test_m_walks_to_the_sea(self, driven, setup):
        got = driven[setup]
        assert got["cycle"] == ["blended", "political", "terrain", "fear", "sea"]
        assert got["sea_available"] is True

    def test_the_marks_stand_in_every_mode_and_the_plates_in_the_sea(self, driven, setup):
        got = driven[setup]
        assert got["layer_start"] == {"straits": 7, "sea_plates": 0, "sea_mode": False}
        assert got["layer_sea"] == {"straits": 7, "sea_plates": 4, "sea_mode": True}
        assert got["layer_political"] == {"straits": 7, "sea_plates": 0, "sea_mode": False}

    def test_every_strait_hovered_says_its_verdict_and_why(self, driven, payloads, setup):
        rows = payloads["overlay"]["straits"]
        hovered = driven[setup]["straits"]
        assert len(hovered) == len(rows) == 7
        for i, (row, rec) in enumerate(zip(rows, hovered)):
            assert rec["drawn"] and rec["inside"], rec
            assert rec["hover_key"] == f"w:s{i}", rec
            lines = rec["lines"]
            name = row["name"][0].upper() + row["name"][1:]
            assert lines[0] == name, lines
            a, b = row["link_a"], row["link_b"]
            text = _flat(" ".join(lines))
            # the kind of crossing, under the name (wrapped to the box: FUN5-14);
            # FUN5-32 (M3, Dec 12): the sea it lies on, and the river only while
            # it is open ("crosses it like a river" over "is closed" read as a
            # contradiction)
            assert lines[1].startswith("A strait between "), lines
            assert (f"{name} A strait between {a} and {b}, on {row['sea_name']}: while it is "
                    f"open, an army crosses it like a river") in text
            _fits(rec)
            assert _flat(row["line"]) in text, (row["line"], lines)
            if row["open"]:
                assert " is open: " in row["line"]
            else:
                # a closed strait names who holds its sea, the figures, and a way through
                assert " is closed: " in row["line"] and "fighting strength" in row["line"]
                assert row["ways"] and _flat(row["ways"]) in text, (row["ways"], lines)
            assert lines[-1] == "Click — THE ADMIRALTY"

    def test_every_sea_hovered_says_who_holds_it(self, driven, payloads, setup):
        rows = payloads["overlay"]["seas"]
        hovered = driven[setup]["seas"]
        assert len(hovered) == len(rows) == 4
        for i, (row, rec) in enumerate(zip(rows, hovered)):
            assert rec["drawn"] and rec["inside"], rec
            assert rec["hover_key"] == f"w:p{i}", rec
            assert rec["lines"][0] == row["name"][0].upper() + row["name"][1:]
            assert _flat(row["line"]) in _flat(" ".join(rec["lines"])), (row["line"], rec["lines"])
            _fits(rec)

    def test_a_voyage_hovered_says_its_verdict_and_why(self, driven, payloads, setup):
        """FUN5-14: the Channel's dashed line, hovered by a real mouse over its
        open water — the verdict alone under the pair (the title names it),
        the reason with a capital, every line inside its box."""
        row = next(r for r in payloads["overlay"]["crossings"]
                   if {r["link_a"], r["link_b"]} == {"London", "Normandy"})
        assert row["verdict"] == "shut", row
        rec = driven[setup]["voyage"]
        assert rec["drawn"], rec
        assert rec["hover_key"] in ("l:London>Normandy", "l:Normandy>London"), rec
        lines = rec["lines"]
        assert lines[0] in ("London – Normandy", "Normandy – London"), lines
        head, reason = row["line"].split(" — ", 1)
        assert lines[1] == head.split(": ", 1)[1].capitalize(), (lines, row["line"])
        assert lines[1] == "Closed", lines
        text = _flat(" ".join(lines))
        assert _flat(reason[0].upper() + reason[1:]) in text, (reason, lines)
        assert reason.startswith("the Royal Navy holds the Atlantic and the North Sea, "
                                 "fighting strength "), reason
        assert lines[-1] == "Click — THE ADMIRALTY"
        _fits(rec)

    def test_a_fleet_hovered_says_its_strength_its_side_and_its_blockade(self, driven, payloads,
                                                                          setup):
        """FUN5-37/38 (M3's and M3b's readers): a fleet's piece, hovered by a
        real mouse — its ships "of the line" (not the period's "sail"), its
        fighting strength and the seas it counts in, an ally's four-fifths on
        our side, and what the blockade on it costs: the backend's own lines
        (shown = applied), every line inside its box."""
        rows = {f["nation"]: f for f in payloads["overlay"]["fleets"]}
        for nation in ("France", "Spain"):
            rec = driven[setup]["fleets"][nation]
            row = rows[nation]
            assert rec["drawn"], rec
            assert rec["hover_key"] == "s:" + nation, rec
            lines = rec["lines"]
            assert lines[1] == f"{row['ships']} ships of the line · readiness {row['readiness']}", lines
            text = _flat(" ".join(lines))
            assert row["counts_line"] and _flat(row["counts_line"]) in text, (row["counts_line"], lines)
            assert row["blockaded_by"] == "Britain", row
            assert row["blockade_line"] and _flat(row["blockade_line"]) in text, (row, lines)
            assert "sail of the line" not in text, lines
            _fits(rec)
        assert "On our side, as an ally, it counts at four-fifths: 15.6." in rows["Spain"]["counts_line"]
        assert rows["France"]["blockade_line"] == (
            "Blockaded by the Royal Navy: our trade is halved, and our yards build one ship a "
            "turn, not two."), rows["France"]

    def test_a_panel_over_a_plate_moves_it_to_clear_water(self, driven, payloads, setup):
        """FUN5-16: the press found the Atlantic's plate half under the desk
        card at the player's setup and under the command window at 1600 x 900.
        With a panel over it, the plate stands at another of its sea's points,
        clear of the panel and on the map, and its hover follows it; the panel
        lifted, it is back at its first point."""
        for sea in payloads["overlay"]["seas"]:
            assert sea["plates"][0] == sea["plate"], sea
        assert len(next(s for s in payloads["overlay"]["seas"]
                        if s["id"] == "atlantic")["plates"]) >= 2
        rec = driven[setup]["dodge"]
        assert rec["after"] != rec["before"], rec
        assert rec["clear"] and rec["on_screen"], rec
        assert rec["hover_key"] == "w:p0", rec
        assert rec["back"] == rec["before"], rec

    def test_a_plate_never_stands_cut_in_two(self, driven, setup):
        """FUN5-18: the press at the player's setup found the Baltic's plate
        half under the top bar with the Belt's mark through it — "the least
        covered" of its points. FUN5-19: at 1600 x 900, zoomed out, the desk
        card covers all of the Baltic but a strip, and the plate's first point
        left "o our 0" peeking from under the card. With every point covered
        but one, and that one only half, no part of the plate is on the
        screen and none of it is hovered (it stands at a point off the screen
        that no panel touches, or is not drawn); with its every point off the
        screen it stands at its first, as any name off the screen."""
        rec = driven[setup]["half"]
        assert "fatal" not in rec, rec
        if rec["drawn"]:
            assert rec["off_view"] and not rec["touches_panel"], rec
        assert rec["hover_at_half"] == "", rec
        assert rec["far_at_first"], rec

    def test_the_sea_map_says_each_strait_s_verdict_and_why(self, driven, payloads, setup):
        """FUN5-32 (M3's blind reading, Dec 12): all six readers named every
        sea's holder, but none could give a reason for the four straits the
        pictures did not hover — the map showed a name and a coloured ring
        ("red, I assume closed") — and all six asked which sea the Strait of
        Gibraltar answers to. In the sea map each strait wears, under its
        name, open or closed and why: the backend's own line (shown =
        applied)."""
        rows = payloads["overlay"]["straits"]
        drawn = driven[setup]["apart"]["texts"]
        assert len(drawn) == len(rows) == 7
        for row, text in zip(rows, drawn):
            name = row["name"][0].upper() + row["name"][1:]
            assert text == name + "\n" + row["short"], (text, row)

    def test_a_strait_s_label_stands_clear_of_a_panel(self, driven, setup):
        """FUN5-34 (the M3 re-press at 1600 x 900, Dec 12): once FUN5-32 gave
        each strait's label its verdict, a second line, the war list covered
        the second line of the Bosphorus's and the Dardanelles' labels ("Open:
        no enemy fleet sails the Black Sea" cut in half). A panel laid from the
        middle of the Bosphorus's label to the screen's corner: every strait's
        mark and label stand clear of it, the Bosphorus on its strait (its
        label steps round the mark); the panel lifted, it stands as it stood."""
        rec = driven[setup]["strait_under_panel"]
        assert rec["panel_seen"] and rec["natural_under"], rec   # the panel lay over it
        assert rec["under"] == [], rec
        assert rec["moved"] <= rec["step"], rec
        # its label stands on another side, or further out (FUN5-36)
        assert (rec["side"], rec["push"]) != (rec["side_before"], rec["push_before"]), rec
        assert rec["back"], rec

    def test_no_strait_covers_another(self, driven, setup):
        """FUN5-20: at 1600 x 900, zoomed out, the Sound's name covered the
        Belt's mark (the two stand some sixty pixels apart there). At the
        widest view, in the sea mode, no strait's mark or name covers
        another's — and there, drawn at their straits, two would meet (the
        case is exercised)."""
        rec = driven[setup]["apart"]
        assert rec["overlaps"] == [], rec
        assert rec["meet_where_they_stand"], rec

    def test_no_strait_covers_a_sea_s_plate(self, driven, setup):
        """FUN5-36 (the M3 re-press at 1600 x 900, Dec 12): the Bosphorus's
        name stood over the Black Sea's plate, its fleets cut in half, and
        the Strait of Bonifacio's name took the Mediterranean's place, whose
        plate then stood over Massena's name. The plates stand first, and a
        strait's name finds its room round its own mark — a side, a corner,
        a little further out with a line to it — and stands on no other
        strait's mark. In a sweep of 72 views (four zooms, nine places, the
        panels away and where the press found them) every plate is drawn and
        no strait's mark or name meets one; where a name has no room at all
        it is not drawn at that view (as the map's names hide), never at the
        whole map; and at the whole map with the press's panels every name
        stands, clear of the plates and the panels."""
        rec = driven[setup]["apart"]
        assert rec["plates"] == 4, rec
        assert rec["plate_overlaps"] == [] and rec["hidden"] == [], rec
        sweep = driven[setup]["label_sweep"]
        assert sweep["views"] == 72, sweep
        assert sweep["missing_plates"] == [], sweep
        assert sweep["on_plate"] == [], sweep
        assert sweep["on_strait"] == [], sweep   # no name on another strait's mark
        assert [h for h in sweep["hidden"] if " z1.0 " in h] == [], sweep
        crowded = driven[setup]["apart_crowded"]
        assert crowded["panels"] == 4 and crowded["plates"] == 4, crowded
        assert crowded["strait_on_plate"] == [] and crowded["plate_on_panel"] == [], crowded
        assert crowded["strait_on_panel"] == [] and crowded["hidden"] == [], crowded

    def test_a_plate_stands_clear_of_the_pieces(self, driven, setup):
        """FUN5-21: with the desk card put away at 1600 x 900 the Baltic's
        plate stood over a fleet's "10" and a marshal's name — in the sea mode
        the fleets are what a player reads. A piece under a plate moves the
        plate to another of its points, clear of the piece; the piece gone,
        it is back."""
        rec = driven[setup]["plate_pieces"]
        assert "fatal" not in rec, rec
        assert rec["before_drawn"], rec
        assert rec["moved"] and rec["clear_of_piece"], rec
        assert rec["back"], rec
        # where every point covers some piece, the one that covers the least
        assert rec["least_at_after"], rec
        # ...and a fleet's count is such a piece (the Baltic's plate, moved
        # off the "10", stood over Russia's "18" — the counts live apart)
        assert rec["sails"] > 0 and rec["sails_seen"] == rec["sails"], rec

    def test_the_hover_box_never_stands_under_a_panel(self, driven, setup):
        """FUN5-22: at 1600 x 900 the Bosphorus's hover box stood under the war
        list — its reason and its "Click" cut off. A panel where the box would
        usually stand: the box stands clear of it, whole and off the cursor;
        the panel lifted, it is back. Every corner of the cursor covered: the
        box slides out from under the panel."""
        rec = driven[setup]["under_panel"]
        assert rec["drawn"], rec
        assert not rec["under_panel"] and not rec["on_cursor"] and rec["on_screen"], rec
        assert rec["back"], rec
        assert rec["slid_clear"] and rec["slid_on_screen"], rec

    def test_a_strait_mark_stands_aside_from_a_man_on_it(self, driven, setup):
        """FUN5-17: the press at 1600 x 900 clicked Murat in Constantinople and
        THE ADMIRALTY opened — the Bosphorus's mark, drawn over the map, sat on
        his piece and took the click. Where a piece stands on a strait's mark,
        the mark stands beside it; the cursor on the man names the man, and on
        the mark names the strait — in the sea map and the political."""
        for mode in ("sea", "political"):
            rec = driven[setup][f"cover_{mode}"]
            assert "fatal" not in rec, rec
            assert rec["key"], rec
            assert rec["clear"], rec
            assert rec["covers"] == [], rec   # no name, tag or chip under it either
            assert rec["piece_hover"] == "Murat", rec
            assert rec["mark_key"] == "w:" + rec["key"], rec
        # the pin bites: at the small setup the mark, left at its strait,
        # covers him
        if setup == "small":
            assert driven[setup]["cover_sea"]["covered_at_strait"], driven[setup]["cover_sea"]

    def test_nothing_stands_under_a_mark(self, driven, setup):
        """FUN5-28, FUN5-29, FUN5-30: the press at the player's setup read "7k"
        for Constantinople's "17k" (the Bosphorus's mark on the garrison chip
        the layout had moved), "M⊛T" for Murat (the Ottoman envoy's turn mark
        on his name), and "The Bosphorus" over "OTTOMAN EMPIRE" (the label
        layer still held the marks' boxes of the view before the whole sheet).
        The crowding, its marks set close in on the city, then the whole
        sheet: the label layer holds the marks' boxes as they stand there, and
        no name, chip or place name stands under a mark — in the sea map and
        the political."""
        for mode in ("sea", "political"):
            rec = driven[setup][f"marks_clear_{mode}"]
            assert "fatal" not in rec, rec
            assert rec["fresh"], rec
            assert rec["marks"] >= 8, rec   # seven straits and the envoy's
            assert rec["stale"] is False, rec
            assert rec["stale_with_the_envoy"] is False, rec
            assert rec["under"] == [], rec
            assert rec["names_under"] == [], rec
        # the case is exercised: at the whole sheet a mark stands elsewhere
        # than close in (the boxes sent there would be stale)
        assert driven[setup]["marks_clear_sea"]["marks_moved"], driven[setup]["marks_clear_sea"]

    def test_a_press_shows_the_sea_map_then_opens_the_crossing(self, driven, payloads, setup):
        got = driven[setup]
        assert got["press_hover"]["hover_key"] == "w:s0"
        # in the political mode the hover says what a press will do
        assert got["press_hover"]["lines"][-1] == "Click — the sea map: who holds each sea"
        _fits(got["press_hover"])
        assert got["after_first_press"] == "sea" and got["said_on_press"] == ["sea"]
        first = payloads["overlay"]["straits"][0]
        assert got["crossings_pressed"] == [[first["link_a"], first["link_b"]]]
        assert got["after_second_press"] == "sea"

    def test_a_world_without_the_sea_rows_leaves_the_sea_mode(self, driven, setup):
        got = driven[setup]
        assert got["old_mode"] == "blended" and got["old_said"] == ["blended"]
        assert got["old_layer"] == {"straits": 0, "sea_plates": 0, "sea_mode": False}
        assert "sea" not in got["old_cycle"]
        assert set(got["old_cycle"]) == {"blended", "political", "terrain", "fear"}


def test_the_probe_is_named_for_the_parse_check():
    check = (_REPO / "tools" / "godot_parse_check.gd").read_text(encoding="utf-8")
    assert "res://../../tools/fun5_sea_probe.gd" in check
    assert "res://../../tools/fun5_log_probe.gd" in check


def _gd_func(src: str, name: str) -> str:
    m = re.search(r"^func " + re.escape(name) + r"\(.*?(?=^\S)", src + "\nend", re.M | re.S)
    assert m, name
    return "\n".join(line.split("#", 1)[0] for line in m.group(0).splitlines())


def test_the_review_s_client_rows_on_the_map():
    """FUN5-66 – FUN5-69 (the review of December 12, the client reader).
    FUN5-66: a turn's mark under the cursor returned before the strait's mark
    let go, so a strait lit a moment ago stayed lit under it; and a mark
    whose row the payload no longer held lit while the province under it
    took the hover. FUN5-67: the straits' and plates' spots were keyed on the
    view, so a pan searched them all again every frame; a moving view keeps
    the spots (WORLD points), a settled one reads them again. FUN5-68: a
    hidden panel's empty rect counted as a panel. FUN5-69: a fleet re-placed
    by the naval overlay alone moved under a mark that kept its old spot."""
    scenes = _PROJECT / "scenes"
    base = (scenes / "map_renderer_base.gd").read_text(encoding="utf-8")
    hover = _gd_func(base, "_refresh_hover_state")
    turn = hover[hover.index("if mark_hit >= 0:"):hover.index("var sea_hit")]
    assert 'order_layer.set_sea_mark_hover("")' in turn and turn.index("set_sea_mark_hover") < turn.index("return")
    sea = hover[hover.index("var sea_hit"):]
    assert "if hovered_sea_mark.is_empty():\n\t\t\tsea_hit = \"\"" in sea
    assert sea.index("hovered_sea_mark = _sea_mark_row(sea_hit)") < sea.index("set_sea_mark_hover(sea_hit)")
    fleets = _gd_func(base, "_update_fleet_pieces")
    assert fleets.rstrip().endswith("order_layer.queue_redraw()")
    assert "piece_layout_version += 1" in fleets
    layer = (scenes / "map_order_layer.gd").read_text(encoding="utf-8")
    assert "if rect is Rect2 and (rect as Rect2).has_area():" in _gd_func(layer, "_local_ui_rects")
    key = _gd_func(layer, "_spots_key")
    assert "if _view_moving() and held.size() > 1 and held[1] is Transform2D:" in key
    assert "view = held[1] as Transform2D" in key
    moving = _gd_func(layer, "_view_moving")
    assert 'bool(_renderer.get("is_panning"))' in moving and "is_zoom_settled()" in moving
    assert "var key: Array = _spots_key(xform, _strait_spots_key)" in _gd_func(layer, "_strait_world")
    assert "var key: Array = _spots_key(xform, _plate_spots_key)" in _gd_func(layer, "_plate_world")
    assert "if _spots_held and not _view_moving():" in _gd_func(layer, "_process")
