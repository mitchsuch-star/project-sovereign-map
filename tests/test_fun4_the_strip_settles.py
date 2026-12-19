"""Row FUN, Session FUN-4 (December 8, 2026) — FUN4-51, THE STRIP'S EMPTY LINE.

The press of December 8 at the player's own setup (5120 x 1377, Interface
Scale 1.8, text at 115 %): on turn 2 the strip of what is coming stood twice
as tall as its one line of chips — an empty line under "Soult reaches
Franconia in 2 turns · History judges in 43 turns" — from the turn's start
until some other change fitted it again (86 px where its chips take 47).

A traced replay of that press found the cause in the engine's own rules: a
flow container's minimum height is its LAST sort's, and a Control's
`minimum_size_changed` fires only for a change against the minimum it last
REPORTED. The refill shrank the strip to its widest chip for a moment
(`reset_size()`), its chips sorted onto two lines in passing, the caller's fit
read that height and set it; the chips then sorted back onto one line and the
minimum came back to the value it had last reported — no signal, no fit.

The fix: the strip says `laid_out` after every sort of its chips and the
caller fits on it (`main._fun4_fit_strip`), and the refill no longer shrinks
the strip. The driven arm makes the cause happen on purpose, headless
(tools/fun4_strip_probe.gd): `listen` settles on one line; `deaf` — the
caller as it stood before the fix — keeps the empty line (the arm that proves
the probe still meets the fault).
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
_PROBE = _REPO / "tools" / "fun4_strip_probe.gd"
_STRIP = _PROJECT / "scripts" / "coming_strip.gd"
_MAIN = _PROJECT / "scripts" / "main.gd"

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
    assert m, name
    return m.group(0)


class TestTheStripIsFittedAfterEverySort:

    def test_the_strip_says_its_chips_have_sorted(self):
        src = _STRIP.read_text(encoding="utf-8")
        assert re.search(r"^signal laid_out\s*$", src, re.M)
        assert "_row.sort_children.connect(_on_chips_sorted)" in src
        assert "laid_out.emit()" in _func(src, "_on_chips_sorted")

    def test_the_refill_no_longer_shrinks_the_strip(self):
        body = _func(_STRIP.read_text(encoding="utf-8"), "_rebuild")
        code = "\n".join(line.split("#", 1)[0] for line in body.splitlines())
        assert "reset_size()" not in code

    def test_the_caller_fits_on_it(self):
        build = _func(read_gd(_MAIN, encoding="utf-8"), "_fun4_build_strip")
        assert "_coming_strip.laid_out.connect(_fun4_queue_fit_strip)" in build
        assert "_coming_strip.minimum_size_changed.connect(_fun4_queue_fit_strip)" in build


@pytest.fixture(scope="module")
def engine():
    found = _engine()
    if found is None:
        pytest.skip("Godot engine not on this machine — the driven pins skip, "
                    "and a skip is not a pass")
    return found


def _run(engine, mode, out):
    proc = subprocess.run(
        [engine, "--headless", "--path", str(_PROJECT), "--script", str(_PROBE), "--",
         str(out), mode],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120, cwd=str(_PROJECT))
    assert out.is_file(), proc.stdout[-2000:] + proc.stderr[-2000:]
    assert (proc.stdout + proc.stderr).count("SCRIPT ERROR") == 0, proc.stderr[-2000:]
    got = json.loads(out.read_text(encoding="utf-8"))
    assert got["done"] is True and got["mode"] == mode
    return {s["tag"]: s for s in got["states"]}, got


class TestTheEmptyLineIsGone:

    def test_the_strip_settles_on_its_one_line(self, engine, tmp_path):
        states, got = _run(engine, "listen", tmp_path / "listen.json")
        assert got["listens"] is True
        # the cause made to happen: the chips really sorted onto two lines in passing
        assert states["in passing"]["lines"] == 2
        assert states["shown"]["lines"] == 1
        settled = states["settled"]
        assert settled["lines"] == 1
        assert abs(settled["height"] - settled["want"]) <= 1.0, settled
        assert settled["height"] == states["shown"]["height"]

    def test_the_caller_before_the_fix_still_meets_the_fault(self, engine, tmp_path):
        """Sensitive: without `laid_out` the strip keeps the passing sort's
        height over one line of chips — if an engine upgrade ends that, this
        arm says so (and the fit on `laid_out` stays: it costs one fit)."""
        states, got = _run(engine, "deaf", tmp_path / "deaf.json")
        assert got["listens"] is False
        settled = states["settled"]
        assert settled["lines"] == 1
        assert settled["height"] > settled["want"] + 10.0, settled
