"""Row FUN, Session FUN-5 (December 12, 2026) — FUN4-59, THE LOG NEVER STARTS
MID-SENTENCE.

M2's third reading of FUN-4 (December 8): a blind reader gave a court's
figures to a marshal — "One marshal's refusal cost him 10 loyalty (82 to
72)". The log behind the box began mid-sentence, "as a refusal: loyalty −10
(82 → 72); bond 0 → −20 (−1 a turn). Nothing is charged.", its subject
("Switzerland's petition for relief went unanswered and lapses") above the
window's top edge. The log follows its newest line, and the pad under its
text put the end of the scroll on the start of a visual LINE (UXR3-F3): the
top edge could open any wrapped paragraph in its middle. Measured before the
fix with the real main.tscn (tools/fun5_log_probe.gd): at the player's own
setup 37 of 40 followed views and 14 of 14 wheel stops stood mid-paragraph;
at 1600 x 900, 10 of 40.

The fix (`Utils.log_end_pad`, `log_follow_stop`, `log_wheel_stop`): the end
of the scroll and every wheel stop rest on the start of a PARAGRAPH; the log
follows to the newest paragraph's start when that paragraph alone is taller
than the window (its first line at the top, the rest read on with the
wheel); a wheel stop takes a line's start only inside a paragraph taller
than the window. And FUN5-1, found by the same probe: a typed order's tall
reply opened on its SECOND line (`_begin_reply` counted the paragraph after
the reply's first).

FUN5-24, found by the press at 1600 x 900: the log shows three lines there,
so most of a turn's paragraphs are taller than the window, and a wheel stop
inside one (the line start kept for them) opened the window mid-sentence on
three of six stops. Whenever the top edge stands inside a paragraph, a head
over the top line now shows the paragraph's opening words, and a notch never
travels past a line the head covers (`Utils.log_head_px`, `log_reach`).

The siblings (golden rule 10): a figure in a log line names its owner —
"Switzerland's loyalty −10 (82 → 72); its bond with us 0 → −20" — so a line
read alone still says whose it is (`vassal`, `campaign_log`, the flag).
"""

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

_REPO = pathlib.Path(__file__).resolve().parents[1]
_PROJECT = _REPO / "godot-client" / "project-sovereign"
_PROBE = _REPO / "tools" / "fun5_log_probe.gd"
_MAIN = _PROJECT / "scripts" / "main.gd"
_UTILS = _PROJECT / "scripts" / "utils.gd"

_CANDIDATES = [
    os.environ.get("GODOT_BIN", ""),
    r"C:\Users\User\Downloads\Godot_v4.4.1-stable_win64.exe"
    r"\Godot_v4.4.1-stable_win64.exe",
    "godot",
    "godot4",
]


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


def _func(src, name):
    """The body of one GDScript function, to the next top-level line."""
    m = re.search(r"^func " + re.escape(name) + r"\(.*?(?=^\S)", src + "\nend", re.M | re.S)
    if m is None:
        m = re.search(r"^static func " + re.escape(name) + r"\(.*?(?=^\S)", src + "\nend", re.M | re.S)
    assert m, name
    return m.group(0)


def _code(body):
    return "\n".join(line.split("#", 1)[0] for line in body.splitlines())


class TestTheLogRestsOnAParagraph:

    def test_the_end_of_the_scroll_is_a_paragraphs_start(self):
        snap = _code(_func(read_gd(_MAIN, encoding="utf-8"), "_snap_output_to_a_whole_line"))
        assert "Utils.log_end_pad(output_display, output_scroll.size.y)" in snap
        assert "get_line_offset" not in snap

    def test_the_log_follows_to_the_follow_stop(self):
        src = read_gd(_MAIN, encoding="utf-8")
        for name in ("add_output", "_scroll_output_to_end", "_resnap_output"):
            body = _code(_func(src, name))
            assert "_output_follow_px()" in body, name
            assert "max_value" not in body, name

    def test_a_wheel_notch_stops_on_a_paragraph(self):
        body = _code(_func(read_gd(_MAIN, encoding="utf-8"), "_on_output_wheel"))
        assert "Utils.log_wheel_stop(output_display" in body

    def test_a_reply_begins_at_its_own_first_paragraph(self):
        body = _code(_func(read_gd(_MAIN, encoding="utf-8"), "_begin_reply"))
        assert "get_paragraph_count() - 1" in body

    def test_the_head_is_drawn_and_follows_the_scroll(self):
        """FUN5-24: drawn on the log's own `draw` (after its text), redrawn
        wherever the scroll stops; a notch's reach is the head's."""
        src = read_gd(_MAIN, encoding="utf-8")
        assert "output_display.draw.connect(_draw_output_head)" in src
        assert "value_changed.connect(_on_output_scrolled)" in src
        assert "output_display.queue_redraw()" in _code(_func(src, "_on_output_scrolled"))
        head = _code(_func(src, "_draw_output_head"))
        assert "Utils.log_head_px(output_display, top)" in head
        assert "Utils.fit_words(" in head and "Utils.UI_LOG_HEAD_BAND" in head
        utils = _UTILS.read_text(encoding="utf-8")
        assert _code(_func(utils, "log_wheel_stop")).count("log_reach(label, at, float(s), view_h)") == 2
        assert "log_head_px(label, maxf(at, to))" in _code(_func(utils, "log_reach"))

    def test_the_walks_are_binary_searches(self):
        """Scale: the scrollback never makes a snap slower (the old walk read
        every line's offset, each itself a walk over the paragraphs)."""
        utils = _UTILS.read_text(encoding="utf-8")
        body = _code(_func(utils, "_log_first_at_or_after"))
        assert "(lo + hi) >> 1" in body
        assert "_log_first_at_or_after(" in _code(_func(utils, "log_starts"))


@pytest.fixture(scope="module")
def engine():
    found = _engine()
    if found is None:
        pytest.skip("Godot engine not on this machine — the driven pins skip, "
                    "and a skip is not a pass")
    return found


def _run(engine, out, setup, mode="shipped"):
    proc = subprocess.run(
        [engine, "--headless", "--path", str(_PROJECT), "--script", str(_PROBE), "--",
         str(out), setup, mode],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=240, cwd=str(_PROJECT))
    assert out.is_file(), proc.stdout[-2000:] + proc.stderr[-2000:]
    assert (proc.stdout + proc.stderr).count("SCRIPT ERROR") == 0, proc.stderr[-2000:]
    got = json.loads(out.read_text(encoding="utf-8"))
    assert got["done"] is True and got["fatal"] == "", got.get("fatal")
    assert got["setup"] == setup and got["mode"] == mode
    return got


@pytest.fixture(scope="module")
def shipped(engine, tmp_path_factory):
    base = tmp_path_factory.mktemp("fun5_log")
    return {setup: _run(engine, base / f"{setup}.json", setup)
            for setup in ("his", "small")}


def _cut(rows, allow_tall):
    return [r for r in rows if not r["at_start"] and not (allow_tall and r["tall"])]


@pytest.mark.parametrize("setup", ["his", "small"])
class TestTheProbe:

    def test_the_followed_log_opens_on_a_whole_paragraph(self, shipped, setup):
        got = shipped[setup]
        follow = got["follow"]
        assert len(follow) == 40
        assert _cut(follow, allow_tall=False) == []
        # the newest line is in view — unless the newest paragraph alone is
        # taller than the window, which then shows its first line
        assert [r for r in follow if not r["newest_shown"] and not r["newest_tall"]] == []

    def test_every_wheel_stop_is_a_paragraphs_start(self, shipped, setup):
        wheel = shipped[setup]["wheel"]
        assert len(wheel) == 14
        assert _cut(wheel, allow_tall=True) == []
        tops = [r["top"] for r in wheel]
        assert tops[0] < tops[5] or tops[5] < tops[0]   # the wheel moved the log
        assert all(b <= a for a, b in zip(tops[:6], tops[1:6]))   # up goes up
        assert all(b >= a for a, b in zip(tops[6:], tops[7:]))    # down goes down

    def test_a_touchpads_small_steps_move_the_log_as_one_notch(self, shipped, setup):
        """FUN5-65 (the review of December 12): a touchpad sends a stream of
        small steps, and each one moved the top edge a whole paragraph (the
        stop nearest a tiny travel is the next paragraph's start) — twenty
        such steps, one notch in all, ran twenty paragraphs up the log. They
        are summed to a notch and move as one: to where a notch stops."""
        touch = shipped[setup]["touch"]
        tops = touch["tops"]
        assert len(tops) == 20
        assert touch["one_notch"] < touch["from"], touch   # a notch from there does move
        assert tops[:-1] == [touch["from"]] * 19, tops     # nothing moves before a notch's worth
        assert abs(tops[-1] - round(touch["one_notch"])) <= 1.0, (tops[-1], touch["one_notch"])

    def test_a_resized_window_re_snaps_on_a_paragraph(self, shipped, setup):
        assert _cut(shipped[setup]["resized"], allow_tall=False) == []

    def test_a_tall_reply_opens_on_its_first_line(self, shipped, setup):
        got = shipped[setup]
        assert got["reply_held"] is True
        assert got["reply"]["at_start"] is True
        assert got["reply"]["text"] == "Line 1 of the long reply, Sire."

    # ── FUN5-24: a long paragraph keeps its start in view ────────────────

    def test_a_head_names_the_paragraph_the_top_edge_stands_inside(self, shipped, setup):
        """Wherever the top edge stands inside a paragraph, the head over the
        top line holds that paragraph's words — computed AND drawn (the draw
        follows the scroll) — and on a paragraph's start there is none."""
        got = shipped[setup]
        rows = got["follow"] + got["wheel"] + got["resized"] + got["tall"] + [got["reply"]]
        for r in rows:
            if r["at_start"]:
                assert (r["head"], r["head_drawn"], r["head_px"]) == ("", "", 0.0), r["tag"]
            else:
                assert r["head"] != "" and r["head"] == r["para_head"], r["tag"]
                assert r["head_drawn"] == r["head"], r["tag"]
                assert r["head_px"] > 0.0, r["tag"]

    def test_a_walk_through_a_long_paragraph_keeps_its_subject_in_view(self, shipped, setup):
        """The press's case: inside the lapsed petition's paragraph, taller
        than the window, the head says whose figures they are — and between
        two stops no line hides under the head (going down, the line the new
        head covers was read whole at the stop before; going up, the line the
        old head covered is in view)."""
        tall = shipped[setup]["tall"]
        inside = [r for r in tall if r["tall"] and not r["at_start"]]
        assert len(inside) >= 2, [r["tag"] for r in tall]
        assert all(r["head"].startswith("Switzerland's petition for relief went unanswered")
                   for r in inside), [r["head"][:60] for r in inside]
        moved = 0
        for a, b in zip(tall, tall[1:]):
            v = a["view_h"]
            if b["top"] > a["top"]:
                assert b["top"] + b["head_px"] <= a["top"] + v + 1.0, (a["tag"], b["tag"])
                moved += 1
            elif b["top"] < a["top"]:
                assert b["top"] + v >= a["top"] + a["head_px"] - 1.0, (a["tag"], b["tag"])
                moved += 1
        assert moved >= 4

    def test_berthiers_lines_name_the_owner_of_the_other_sides_rows(self, shipped, setup):
        """FUN5-27 (the press, December 12): "Attack: Murat (Bold nature
        +15%, Square formation (vs cavalry) -40%)" put the enemy's square on
        Murat's own line with no owner. The other side's rows now carry its
        name; a side's own rows read as they came."""
        assert shipped[setup]["row_labels"] == {
            "Square formation (vs cavalry)": "Abdurrahman's square vs cavalry",
            "Square formation (vs artillery)": "Abdurrahman's packed square, a target for guns",
            "Artillery overwatch": "guns firing in for Abdurrahman from next door",
            "Bold nature": "Bold nature",
            "Terrain (Hills)": "Terrain (Hills)",
            "Square formation": "Square formation",
        }
        for name in ("main.gd", "enemy_phase_dialog.gd"):
            src = read_gd(_PROJECT / "scripts" / name, encoding="utf-8")
            assert src.count('Utils.battle_row_label(str(m.get("label", "")), def_name)') == 1, name
            assert src.count('Utils.battle_row_label(str(m.get("label", "")), atk_name)') == 1, name

    def test_the_wheels_reach_leaves_no_line_unread(self, shipped, setup):
        """The rule itself, walked over the whole log with the press's window
        (three and a half lines): every notch moves, up to the top and down
        to the end, and no line is skipped under a head."""
        got = shipped[setup]
        reach = got["reach"]
        assert any(s["inside"] for s in reach)
        assert any(s["to"] <= 1.0 for s in reach)
        assert any(s["to"] >= got["reach_end"] - 1.0 for s in reach)
        for s in reach:
            a, b, v = s["at"], s["to"], s["view_h"]
            if b > a:
                assert b + s["head_to"] <= a + v + 1.0, s
            elif b < a:
                assert b + v >= a + s["head_at"] - 1.0, s
            else:
                assert a <= 1.0 or a >= got["reach_end"] - 1.0, s


@pytest.mark.parametrize("setup", ["his", "small"])
def test_the_old_line_snap_still_meets_the_fault(engine, tmp_path, setup):
    """Sensitive: the whole-LINE pad as it stood before FUN-5, re-applied after
    every line, still opens wrapped paragraphs in their middle — if a change
    to the log's text or width ends that, this arm says so."""
    got = _run(engine, tmp_path / f"line_{setup}.json", setup, "line")
    assert len(_cut(got["follow"], allow_tall=True)) >= 5


# ── the siblings: a figure names its owner ───────────────────────────────

def test_a_lapsed_petitions_figures_name_the_court():
    from backend.game_logic import vassal as V
    src = pathlib.Path(V.__file__).read_text(encoding="utf-8")
    # FUN5-63 (December 12): re-seated — the helper says "its" where the court
    # stands just before it, and names the court where none does (below).
    assert "{owner}'s" in src and 'if owner else "its"' in src
    assert 'f"{whose} bond with us {relation_before} → {relation_after} "' in src
    assert "{verb}: {vd}'s loyalty " in src
    assert "{vd_cap}'s loyalty +{gain}" in src
    assert "{vd_cap} is shown the flag: its loyalty" in src
    from backend import campaign_log as CL
    log_src = pathlib.Path(CL.__file__).read_text(encoding="utf-8")
    assert log_src.count("its bond with us ") == 2
    assert "tail = (f\": its loyalty {ctx.event.get('loyalty_before')} → \"" in log_src
    assert "f\"its loyalty {petition.get('loyalty_before')} → \"" in log_src


def test_a_loyalty_line_splits_its_total_and_its_bond_says_what_it_counts():
    """FUN5-33 (M4's second reading, Dec 12): under "Switzerland's loyalty −10
    (100 → 90); its bond with us 0 → −20 (−1 a turn)" the turn's line read
    "Switzerland loyalty 87 (-13): refused petition, satellite drift,
    relations with the lord" — all three readers asked where the other 3
    went, and one read "(−1 a turn)" as the bond moving. The line splits its
    total when its named causes make the whole move; the bond's figure says
    what it counts; "the lord" is said in plain words."""
    from backend.game_logic import vassal as V
    from backend.game_logic.turn_manager import _thread_petition_lapses
    import contextlib
    import io
    from backend.models.world_state import WorldState

    with contextlib.redirect_stdout(io.StringIO()):
        w = WorldState.from_scenario(str(_PROJECT / "assets" / "maps" / "europe_1805.json"),
                                     seed="historical")
    swiss = "Switzerland"
    assert w.vassals[swiss]["lord"] == "France"
    w.vassals[swiss]["loyalty"] = 90
    w.nation_relations[w._make_diplo_key(swiss, "France")] = -20
    ticks = [e for e in V.process_vassal_loyalty(w)
             if e.get("type") == "vassal_loyalty" and e.get("vassal") == swiss]
    assert len(ticks) == 1, ticks
    tick = ticks[0]
    assert tick["causes"] == [["satellite drift", -2], ["its bond with us", -1]], tick
    # (the first fall of a downturn carries the hint after a dash)
    assert tick["message"].split(" — ")[0] == (
        "Switzerland loyalty 87 (-3): satellite drift −2, its bond with us −1"), tick
    lapse = {"vassal": swiss, "lord": "France", "subject": "relief", "region": None,
             "result": {"outcome": "unanswered", "penalty": True,
                        "loyalty_before": 100, "loyalty_after": 90,
                        "relation_before": 0, "relation_after": -20, "message": "…"}}
    events = _thread_petition_lapses(w, [tick], [lapse])
    line = next(e for e in events if e.get("type") == "vassal_loyalty")["message"]
    assert line.split(" — ")[0] == ("Switzerland loyalty 87 (-13): refused petition −10, "
                    "satellite drift −2, its bond with us −1"), line
    assert V._bond_line(0, -20) == "its bond with us 0 → -20 (-1 loyalty a turn)"
    # a split that does not add up to the move is never shown: the names alone
    assert V.loyalty_causes_words([["its bond with us", -3], ["satellite drift", -2]], -3) == \
        "its bond with us, satellite drift"
    src = pathlib.Path(V.__file__).read_text(encoding="utf-8")
    for old in ('"relations with the lord"', '"the lord\'s victories"', '"the lord\'s defeats"'):
        assert old not in src, old


def test_the_review_s_client_rows_on_the_log():
    """FUN5-64, FUN5-70, FUN5-71 (the review of December 12, the client
    reader). FUN5-64: UI6-X32's rule — a hidden log is never measured; the
    follow read its layout with no guard (`add_output`, `_resnap_output`).
    FUN5-70: the head's parse was keyed on the characters and paragraphs, so
    a trim that cut as many as an append added kept the old parse. FUN5-71:
    the boot help named "Who fears you" and "Sea" on a world whose M key
    skips them."""
    main = read_gd(_MAIN, encoding="utf-8")
    follow = _code(_func(main, "_output_follow_px"))
    assert "if not output_scroll.is_visible_in_tree():\n\t\treturn _output_end_px()" in follow
    assert follow.index("is_visible_in_tree():") < follow.index("return Utils.log_follow_stop(")
    head = _code(_func(main, "_output_head"))
    assert "var key: int = _output_version" in head
    assert "get_total_character_count" not in head
    assert "_output_version += 1" in _code(_func(main, "add_output"))
    assert "_output_version += 1" in _code(_func(main, "_trim_old_messages"))
    assert main.count("_output_version += 1") == 3
    boot = _code(_func(main, "_print_boot_help"))
    assert "if _boot_view_shown(str(view)):" in boot
    shown = _code(_func(main, "_boot_view_shown"))
    assert 'map_area.map_fill_mode_available(view)' in shown
    assert '_boot_board.get("court_fear", {})' in shown and '_boot_board.get("naval_overlay", {})' in shown
    assert main.count("_boot_board = response.game_state if response.get(\"game_state\") is Dictionary else {}") == 2


def test_an_honoured_petitions_bond_names_its_court():
    """FUN5-63 (the review of December 12): a petition honoured by our own
    cede read "Tyrol has already passed to the Kingdom of Italy by our own
    hand — the petition is honoured: its bond with us 0 → 20" — "its" stood
    after "the petition", not the court. The court is named."""
    from backend.game_logic import vassal as V
    from backend.models.world_state import WorldState
    w = WorldState.from_scenario(
        str(pathlib.Path("godot-client") / "project-sovereign" / "assets" / "maps" / "europe_1805.json"))
    r = V._honour_fulfilled(w, "KingdomOfItaly", "France", {"region": "Tyrol"}, "unanswered")
    assert r["message"] == (
        "Tyrol has already passed to the Kingdom of Italy by our own hand — the petition is "
        "honoured: the Kingdom of Italy's bond with us 0 → 20 (+1 loyalty a turn). "
        "Nothing more is charged."), r["message"]
