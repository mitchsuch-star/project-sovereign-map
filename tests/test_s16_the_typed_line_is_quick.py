"""Row FUN, S16 (December 15, 2026) — the typed line is quick.

S16's wide run failed `test_parse_preview.py::TestTheCost::
test_a_warm_reading_is_fast` on "everyone fortify": 1.0 s for a read-back whose
bar is 0.5 s. The cause was not the sea rows. The parser reads a line with
several hundred regular expressions written inline, which leans on the `re`
module's own cache of compiled patterns, and CPython keeps 512. One order asks
for more than that (535 different patterns for "Soult, support Davout", 555 for
"everyone fortify"), and a cache one pattern too small throws out exactly what
the next reading needs: every reading compiled hundreds of patterns again. It
was so at the commit before S16 too (0.57 s for the same line — the bar's own
edge); the session's new sea questions added nineteen patterns and tipped it.

`backend/__init__.py` gives the cache room. These pins hold the EFFECT, never
the attribute: a line read a second time compiles nothing — alone, among other
lines, and after a long evening of different lines.

Measured on the shipped board, one process, warm: "everyone fortify" 0.088 s
(1.02 s before the fix, 0.57 s before the session), "Soult, support Davout"
0.035 s (0.226 s, 0.054 s); the whole 800-line corpus asks for 2,037 different
patterns.
"""
import contextlib
import io
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import parse_preview as PP
from backend.commands.parser import CommandParser
from backend.models.world_state import WorldState

REPO = Path(__file__).resolve().parents[1]
CORPUS = REPO / "tests" / "data" / "parser_golden_corpus.json"

#: An order, an order to every corps (nine readings in one), a standing order,
#: a question, a question about the sea, and a line the game does not know.
LINES = [
    "Ney, attack Mack",
    "Soult, support Davout",
    "Ney, march to Vienna",
    "everyone fortify",
    "Murat, pursue Mack",
    "Lannes, scout Swabia",
    "where is Mack",
    "how do I move the fleet to the strait",
    "why is the Strait of Messina closed",
    "build ships",
    "Zorglub, attack Mack",
]


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


@pytest.fixture(scope="module")
def board():
    """The shipped 1805 board behind the real app and a mock parser."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    prior = (M.world, M.game_state.get("world"), M.parser)
    with _quiet():
        M._reset_world_state()
        M.parser = CommandParser(use_real_llm=False)
    snap = json.dumps(M.world.to_dict(), default=str)
    PP.invalidate()
    try:
        with TestClient(M.app) as client:
            yield client, snap
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        PP.invalidate()
        mp.undo()


def _fresh(snap):
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    PP.invalidate()
    return world


def _read(client, line):
    with _quiet():
        return client.get("/parse_preview", params={"line": line}).json()


class _Watch:
    """Counts what Python COMPILES (a pattern found in its cache is not
    compiled) and what the reading ASKS for."""

    def __init__(self, monkeypatch):
        self.compiled = []
        self.asked = set()
        real_compile = re._compiler.compile
        real_ask = re._compile

        def compiling(pattern, flags=0):
            self.compiled.append(pattern if isinstance(pattern, str) else repr(pattern))
            return real_compile(pattern, flags)

        def asking(pattern, flags):
            if isinstance(pattern, str):
                self.asked.add((pattern, int(flags)))
            return real_ask(pattern, flags)

        monkeypatch.setattr(re._compiler, "compile", compiling)
        monkeypatch.setattr(re, "_compile", asking)


class TestASecondReadingCompilesNothing:

    def test_one_order_asks_for_more_patterns_than_python_keeps_by_itself(self, board, monkeypatch):
        """Why the room is needed at all. Should the parser one day read a line
        with fewer than Python's own 512, this pin says so and the room in
        `backend/__init__.py` may go — the pins below do not care."""
        client, snap = board
        _fresh(snap)
        watch = _Watch(monkeypatch)
        _read(client, "everyone fortify")
        assert len(watch.asked) > 512, len(watch.asked)

    @pytest.mark.parametrize("line", LINES)
    def test_the_same_line_twice(self, board, monkeypatch, line):
        client, snap = board
        _fresh(snap)
        _read(client, line)
        watch = _Watch(monkeypatch)
        _read(client, line)
        assert watch.compiled == [], (line, len(watch.compiled), watch.compiled[:3])

    def test_a_line_among_other_lines(self, board, monkeypatch):
        """The player's own evening: one line, then others, then the first
        again. Together these ask for more patterns than Python keeps by
        itself, which is what made every one of them slow."""
        client, snap = board
        _fresh(snap)
        for line in LINES:
            _read(client, line)
        watch = _Watch(monkeypatch)
        for line in LINES:
            _read(client, line)
        assert len(watch.asked) > 512, len(watch.asked)
        assert watch.compiled == [], (len(watch.compiled), watch.compiled[:3])

    def test_after_a_long_evening_of_different_lines(self, board, monkeypatch):
        """Every third line of the golden corpus (some 270 different lines,
        well over a thousand different patterns), then the first forty of them
        again: none of the forty compiles anything, so the room holds a long
        sitting and not only one line."""
        client, snap = board
        _fresh(snap)
        entries = json.loads(CORPUS.read_text(encoding="utf-8"))["entries"]
        evening = [str(e["utterance"]) for e in entries if e.get("utterance")][::3]
        assert len(evening) >= 250
        seen = _Watch(monkeypatch)
        for line in evening:
            _read(client, line)
        assert len(seen.asked) > 1000, len(seen.asked)
        seen.compiled.clear()
        for line in evening[:40]:
            _read(client, line)
        assert seen.compiled == [], (len(seen.compiled), seen.compiled[:3])
