"""UXR-2 Slice C — the six screens resize and remember, DRIVEN (Pre-Deploy S9,
October 12, 2026).

The layout law's done-when, measured on the real `main.tscn` with real mouse
events (`tools/uxr2_grip_harness.gd`): each top-bar screen's grip sits on its
panel's corner, a drag resizes the panel about its centre without closing the
screen, the size is stored and returns on the next open, a double-click
restores the authored size, a click that does not move stores nothing; a
screen grown wider than the viewport is refit when the Interface Scale rises
under it; Reset layout forgets every stored size.

SKIPS when the Godot engine is absent (a skip is not a pass).
"""
from __future__ import annotations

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
_HARNESS = _REPO / "tools" / "uxr2_grip_harness.gd"
SCREENS = ("ledger", "generals", "dispatch", "event_log", "gazette", "diplomatic_ledger")
DRAG = (80.0, -60.0)   # the harness's drag: +80 right, −60 up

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


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    engine = _engine()
    if engine is None:
        pytest.skip("Godot engine not on this machine — the driven pins skip, "
                    "and a skip is not a pass")
    out = tmp_path_factory.mktemp("uxr2") / "grips.json"
    # A port nothing listens on: the harness stubs the API, and refuses to
    # run against the player's live 8005 if a request ever slips past it.
    env = dict(os.environ, UXR2_OUT=str(out), SOVEREIGN_PORT="8993")
    # A REAL window, parked past the desktop as the IQ-10 capture parks it:
    # a headless root viewport is 64x64, where every panel sits at its
    # minimum and no grip has room to move anything.
    proc = subprocess.run(
        [engine, "--audio-driver", "Dummy", "--windowed", "--resolution", "1600x900",
         "--position", "5200,20", "--path", str(_PROJECT), "--script", str(_HARNESS)],
        capture_output=True, text=True, timeout=300, env=env, cwd=str(_PROJECT),
        stdin=subprocess.DEVNULL)
    if not out.is_file():
        pytest.fail(f"the harness wrote nothing (exit {proc.returncode}):\n"
                    f"{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data.get("fatal") == "", data.get("fatal")
    assert data["viewport"][0] >= 1200 and data["viewport"][1] >= 700, (
        "the harness did not get its 1600x900 window", data["viewport"])
    return data


def _near(a, b, tol=2.0):
    return all(abs(float(x) - float(y)) <= tol for x, y in zip(a, b))


@pytest.mark.parametrize("screen", SCREENS)
class TestEachScreenResizesAndRemembers:
    def test_the_grip_sits_on_the_corner(self, driven, screen):
        r = driven["screens"][screen]
        assert r.get("open") and r.get("grip") and r.get("grip_visible"), r
        assert r["grip_gap"] < 2.0, r

    def test_a_drag_resizes_about_the_centre_and_keeps_the_screen_open(self, driven, screen):
        r = driven["screens"][screen]
        aw, ah = r["authored"]
        want = (aw + 2 * DRAG[0], ah + 2 * DRAG[1])
        assert _near(r["after_drag"], want), (r["authored"], r["after_drag"], want)
        assert r["open_after_drag"], "the press reached the close-on-click overlay"
        assert r["grip_gap_after"] < 2.0, "the grip did not follow the corner"

    def test_the_size_is_stored_and_returns_on_the_next_open(self, driven, screen):
        r = driven["screens"][screen]
        assert r["stored"] and _near(r["stored_size"], r["after_drag"]), r
        assert r["closed"], r
        assert _near(r["reopened"], r["after_drag"]), (r["after_drag"], r["reopened"])

    def test_a_double_click_restores_the_authored_size(self, driven, screen):
        r = driven["screens"][screen]
        assert _near(r["after_double_click"], r["authored"]), r
        assert r["stored_after_double_click"] is False
        assert r["open_after_double_click"], "the double-click closed the screen"

    def test_a_click_that_does_not_move_stores_nothing(self, driven, screen):
        assert driven["screens"][screen]["stored_after_click"] is False


class TestTheWarHudGrip:
    """Slice D: the war-status panel's hidden 6-px edge band became a visible
    grip on its top-left corner; its width is remembered."""

    def test_the_grip_sits_on_the_top_left_corner(self, driven):
        assert driven.get("ws_grip") is True, driven.get("ws_error")
        assert driven["ws_grip_gap"] < 2.0

    def test_a_drag_left_widens_it_and_the_width_is_remembered(self, driven):
        before, after = driven["ws_before"], driven["ws_after_drag"]
        assert abs(after[0] - (before[0] + 80.0)) <= 2.0, (before, after)
        assert driven["ws_stored"] is True
        assert abs(driven["ws_after_reshow"][0] - after[0]) <= 2.0

    def test_a_double_click_returns_the_fraction(self, driven):
        assert abs(driven["ws_after_dbl"][0] - driven["ws_before"][0]) <= 2.0
        assert driven["ws_stored_after_dbl"] is False


class TestTheRefitRoadAndTheReset:
    def test_a_wide_screen_is_refit_when_the_scale_rises_under_it(self, driven):
        assert driven["refit_before"][0] > driven["refit_view"][0], (
            "the staging did not grow the panel past the new viewport", driven)
        assert driven["refit_inside"], (driven["refit_view"], driven["refit_rect"])
        assert driven["refit_grip_gap"] < 2.0

    def test_reset_layout_forgets_every_stored_size(self, driven):
        assert driven["stored_before_reset"] is True
        assert driven["stored_after_reset"] is False
        # the authored rect, as the clamp fits it to the viewport the reset
        # leaves (Reset layout returns the scale to the derivation too)
        aw, ah = driven["ledger_authored"]
        vw, vh = driven["reset_view"]
        # SF-RR5 (October 21, 2026), re-seated consciously: a panel taller than
        # the centred band (vh - 88, the bar's 44 px kept twice) stands in the
        # band below the bar instead — 44 at the top, CLAMP_EDGE 12 at the foot
        # (`Utils.clamp_centered_panel`, SYSTEMS_REFERENCE §140.2). This
        # board's ledger is one: 554 → 586 in a 642-px window.
        # Session UI-3 (November 12, 2026): the books open at a share of the
        # view (`Utils.BOOK_SHARE` 0.62 x 0.85, capped `BOOK_MAX` 1100 x 1000) —
        # the default a reset returns to, the SCENE's authored rect its floor.
        # `ledger_authored` is now the size the ledger opened at (the share of
        # the 1600x900 window), so the scene's own rect is read here.
        scene = (_PROJECT / "scenes" / "strategic_ledger.tscn").read_text(encoding="utf-8")
        block = scene.split('[node name="PanelContainer"', 1)[1].split("[node ", 1)[0]
        off = {k: float(v) for k, v in re.findall(r"offset_(left|right|top|bottom) = (-?[0-9.]+)", block)}
        sw, sh = off["right"] - off["left"], off["bottom"] - off["top"]
        aw, ah = max(sw, min(0.62 * vw, 1100.0)), max(sh, min(0.85 * vh, 1000.0))
        # Session UI-4 (November 12, 2026): the band clears the top bar's drawn
        # strip (its growth: 2 px at the shipped 115 %), and a Container grows to
        # its content's minimum (the ledger's tab row on this small logical view)
        g = float(driven.get("reset_top_bar_growth", 0.0))
        h = min(ah, max(240.0, vh - 88.0 - 2.0 * g))
        if ah > h and vh - 56.0 - g > h:
            h = min(ah, vh - 56.0 - g)
        min_w = float((driven.get("ledger_min_after_reset") or [0.0, 0.0])[0])
        want = (max(min(aw, max(320.0, vw - 24.0)), min_w), h)
        assert _near(driven["ledger_after_reset"], want), (driven["ledger_after_reset"], want)

    def test_the_command_window_keeps_its_grip(self, driven):
        assert driven["terminal_grip"] is True


class TestTheTextSizeSlider:
    """UXR-D1 (Pre-Deploy S9b): the Settings slider, DRIVEN on the live war
    room — a click on it re-themes every named size at once (the command
    line's LineEdit 16 → 24, the output's RichTextLabel 16 → 24, a Caption
    14 → 21) and stores 1.5; Reset layout from the panel returns 16 / 14 and
    stores 1.0."""

    def test_the_slider_is_in_settings_with_its_range(self, driven):
        ts = driven["text_size"]
        assert "error" not in ts, ts
        assert ts["range"] == [1.0, 1.75]

    def test_a_click_rethemes_every_family_live_and_stores_it(self, driven):
        before, after = driven["text_size"]["before"], driven["text_size"]["at_150"]
        # Session UI-4: the war room boots at the shipped 115 % (16 → 18, 14 → 16)
        assert (before["line_edit"], before["rich"], before["caption"]) == (18, 18, 16)
        assert (after["line_edit"], after["rich"], after["caption"]) == (24, 24, 21)
        assert after["stored"] == 1.5

    def test_reset_layout_returns_the_text_to_one_hundred(self, driven):
        reset = driven["text_size"]["after_reset"]
        # Session UI-4: Reset layout returns the shipped 115 %
        assert (reset["line_edit"], reset["rich"], reset["caption"]) == (18, 18, 16)
        assert reset["stored"] == 1.15
        assert reset["terminal"] == driven["text_size"]["before"]["terminal"]

    def test_the_command_window_keeps_its_width_floor_on_its_input_row(self, driven):
        """UXR-X21: the stats line wraps (an HFlowContainer), so the command
        window's width floor is its input row, not a 513-px stats line — at
        150 % the window grows by the input row's growth, not by 40 %."""
        main_src = read_gd(_PROJECT / "scripts" / "main.gd", encoding="utf-8")
        bar_max = float(re.search(r"^const BAR_MAX_WIDTH := ([0-9.]+)", main_src, re.M).group(1))
        bar_share = float(re.search(r"^const BAR_WIDTH_SHARE := ([0-9.]+)", main_src, re.M).group(1))
        for key in ("before", "at_150"):
            reading = driven["text_size"][key]
            rows = reading["rows_min_width"]
            assert rows["StatusSection"] < rows["InputSection"], (key, rows)
            # drawn at the width it was asked for, or at the input row's floor
            # (plus the panel's chrome — margins and stylebox, under 70 px)
            floor = max(rows["InputSection"], rows["TitleRow"]) + 70.0
            if reading.get("desk_mode") == "bar":
                # RE-POINTED (Session UI-6): this phase stands on an 888 x 500
                # logical view — the compact one — where the window is the slim
                # bar: its width is the bar's own (BAR_MAX_WIDTH, or the view's
                # BAR_WIDTH_SHARE), the stored size untouched, and its input row
                # still fits inside it.
                want = min(bar_max, float(int(reading["view"][0] * bar_share)))
                assert abs(reading["terminal"][0] - want) <= 1.0, (key, want, reading)
                assert rows["InputSection"] <= reading["terminal"][0], (key, reading)
                continue
            assert reading["terminal"][0] <= max(reading["requested"][0], floor) + 1.0, (key, reading)


def _lum(hexstr: str) -> float:
    r, g, b = (int(hexstr[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class TestTheHighContrastToggle:
    """UXR-D2 (Pre-Deploy S9b): the Settings toggle, DRIVEN on the live war
    room — on, a scene-authored grey (main.tscn's header label), a code-built
    hint and the BBCode tokens all rise; off, every one returns exactly."""

    def test_the_toggle_is_in_settings(self, driven):
        assert driven["contrast"]["before"]["toggle"] is True

    def test_on_every_dim_class_rises(self, driven):
        before, on = driven["contrast"]["before"], driven["contrast"]["on"]
        assert driven["contrast"]["stored_on"] is True
        for key in ("scene_grey", "hint_grey", "info", "dimmed", "dim"):
            assert _lum(on[key]) > _lum(before[key]) + 0.02, (key, before[key], on[key])
        # none stays under the floor step (a0a0a8)
        for key in ("dimmed", "dim"):
            assert _lum(on[key]) >= _lum("a0a0a8") - 1e-6, (key, on[key])

    def test_off_restores_every_one(self, driven):
        before, off = driven["contrast"]["before"], driven["contrast"]["off"]
        for key in ("scene_grey", "hint_grey", "info", "dimmed", "dim"):
            assert off[key] == before[key], (key, before[key], off[key])
