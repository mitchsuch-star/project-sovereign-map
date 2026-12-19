"""The code-health ratchet (`docs/CODE_HEALTH_PLAN.md` §The ratchet pin;
landed with CODE-1 batch 1, Pre-Deploy S2, October 9, 2026).

Reads `tools/_code_health_census.py`'s own reading — the instrument, not a
grep, so a text mutation cannot satisfy it — and caps four numbers at the
reading the slice left. Each cap may only be LOWERED (edit the constant
when a slice brings the count down; a slice that raises one fails here).
The caps are the plan's gains; this is what keeps them from leaking back.

    levers               CODE-1 retires them in batches; done under 40
    functions over 500   CODE-2 splits them; done when the eight named are staged
    silent handlers      CODE-3 made every broad except speak (October 12,
                         2026): 367 -> 6, the residue named file by file
                         in TestEveryBroadExceptSpeaks
    CLAUDE.md bytes      CODE-4's diet; the cap is the dieted size, read
                         with CRLF folded to LF (CODE-X1, October 15,
                         2026: a fresh Windows worktree is CRLF on disk)
    main.gd lines        CODE-6 split the client's main.gd into a chain of
                         scripts (December 18, 2026): 18,729 -> 6,852 lines in
                         main.gd's own file, the rest in the layers it
                         extends (tests/test_code6_the_main_gd_chain.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import _code_health_census as census_tool  # noqa: E402

# ── the caps: the reading after CODE-1 batch 6 + CODE-2a (October 12, 2026), CODE-2b slices 1–3 + CODE-2c slices 1–2 (October 13); lower-only ──
LEVERS_CAP = 231
FUNCTIONS_OVER_500_CAP = 28
SILENT_HANDLERS_CAP = 6
LOGGING_ONLY_HANDLERS_CAP = 0  # T0-A TURN-4 (November 6, 2026): a broad except that only printed or logged now reports
CLAUDE_MD_BYTES_CAP = 62_000
STATUS_MD_BYTES_CAP = 200_000
MAIN_GD_LINES_CAP = 6_852  # CODE-6 (December 18, 2026): main.gd's own file, after the split


@pytest.fixture(scope="module")
def reading():
    return census_tool.census()


class TestTheRatchet:
    def test_levers_do_not_grow(self, reading):
        n = len(reading["levers"])
        assert n <= LEVERS_CAP, (
            f"{n} module-level flip levers, cap {LEVERS_CAP}: a new lever lands "
            "with its attribution and is retired the session after (CODE-1); "
            "retire one before adding one, or lower nothing")

    def test_functions_over_500_lines_do_not_grow(self, reading):
        n = sum(1 for length, _, _ in reading["functions"] if length > 500)
        assert n <= FUNCTIONS_OVER_500_CAP, (
            f"{n} functions over 500 lines, cap {FUNCTIONS_OVER_500_CAP}: "
            + ", ".join(name for length, _, name in reading["functions"] if length > 500))

    def test_silent_handlers_do_not_grow(self, reading):
        n = reading["except"]["silent"]
        assert n <= SILENT_HANDLERS_CAP, (
            f"{n} `except Exception` handlers that neither log nor re-raise, "
            f"cap {SILENT_HANDLERS_CAP} (CODE-3): " + str(reading["silent_by_file"].most_common(5)))

    def test_logging_only_handlers_do_not_return(self, reading):
        """T0-A TURN-4 (GR-54, the November 6, 2026 review): a broad except that
        only printed or logged counted as spoken but never reached
        `errors.report` or the `/debug errors` tally — fourteen sites, four in
        main.py. All speak now; the cap is 0 and only ever stays there."""
        n = reading["except"]["logs"]
        assert n <= LOGGING_ONLY_HANDLERS_CAP, (
            f"{n} `except Exception` handlers that print or log without reporting, "
            f"cap {LOGGING_ONLY_HANDLERS_CAP} (T0-A): route each through errors.report")

    def test_claude_md_stays_on_its_diet(self, reading):
        assert reading["claude_md_bytes"] <= CLAUDE_MD_BYTES_CAP, (
            f"CLAUDE.md is {reading['claude_md_bytes']} bytes, cap {CLAUDE_MD_BYTES_CAP}: "
            "history goes to docs/archive/, the Current Phase stays one screen (CODE-4)")

    def test_status_md_stays_on_its_diet(self, reading):
        assert reading["status_md_bytes"] <= STATUS_MD_BYTES_CAP

    def test_main_gd_stays_split(self, reading):
        assert reading["main_gd_lines"] <= MAIN_GD_LINES_CAP, (
            f"main.gd is {reading['main_gd_lines']} lines, cap {MAIN_GD_LINES_CAP} (CODE-6): a new "
            "function goes in the layer of the chain its theme names (the header of each "
            "main_*.gd says what it holds), never back into main.gd")


class TestTheCapsAreRealReadings:
    """A cap set above the reading is a pin that cannot fail; each cap must
    sit within a slice's reach of the number it guards."""

    def test_each_cap_is_near_its_reading(self, reading):
        levers = len(reading["levers"])
        funcs = sum(1 for length, _, _ in reading["functions"] if length > 500)
        silent = reading["except"]["silent"]
        assert LEVERS_CAP - levers <= 10, (levers, LEVERS_CAP)
        assert FUNCTIONS_OVER_500_CAP - funcs <= 2, (funcs, FUNCTIONS_OVER_500_CAP)
        assert SILENT_HANDLERS_CAP - silent <= 10, (silent, SILENT_HANDLERS_CAP)
        assert LOGGING_ONLY_HANDLERS_CAP - reading["except"]["logs"] <= 2
        assert CLAUDE_MD_BYTES_CAP - reading["claude_md_bytes"] <= 8_000
        assert MAIN_GD_LINES_CAP - reading["main_gd_lines"] <= 300, (reading["main_gd_lines"], MAIN_GD_LINES_CAP)


class TestTheInstrumentSeesWhatItCaps:
    """Sensitivity: the census must count the things the caps name."""

    def test_the_lever_regex_reads_a_lever(self):
        assert census_tool.LEVER_RE.search("THE_RULE_IS_SO = True\n")
        assert census_tool.LEVER_RE.search("SOME_FLAG: bool = False  # why\n")
        assert not census_tool.LEVER_RE.search("MAX_SAIL = 100\n")

    def test_the_reading_carries_every_key_the_caps_read(self, reading):
        for key in ("functions", "levers", "except", "silent_by_file",
                    "silent_sites", "report_calls",
                    "claude_md_bytes", "status_md_bytes", "main_gd_lines"):
            assert key in reading, key
        assert set(reading["except"]) <= {"silent", "reports", "logs", "reraise"}

    def test_a_handler_that_reports_is_spoken_and_a_namesake_is_not(self, tmp_path):
        """CODE-3: the census resolves `report` through the module's own
        imports — a function that merely shares the name does not count."""
        import ast
        spoken = ast.parse(
            "from backend.errors import report\n"
            "def f():\n    try:\n        g()\n    except Exception as exc:\n"
            "        report(exc, 'm.f: g')\n")
        fake = ast.parse(
            "def report(*a):\n    pass\n"
            "def f():\n    try:\n        g()\n    except Exception as exc:\n"
            "        report(exc, 'm.f: g')\n")
        path = tmp_path / "m.py"
        for tree, expect in ((spoken, 1), (fake, 0)):
            funcs, mods = census_tool.reporter_names(tree, path)
            handler = next(n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler))
            calls = census_tool.report_calls(handler, funcs, mods)
            assert sum(census_tool.is_site_string(census_tool.site_of(c)) for c in calls) == expect

    def test_a_site_must_be_words(self):
        import ast
        call = ast.parse("report(exc, '')").body[0].value
        assert not census_tool.is_site_string(census_tool.site_of(call))
        call = ast.parse("report(exc, f'{a}.b: c')").body[0].value
        assert census_tool.is_site_string(census_tool.site_of(call))


class TestTheByteCapsReadNoLineEndings:
    """CODE-X1 (October 15, 2026): the repo runs with `core.autocrlf=true`,
    so a fresh Windows checkout or worktree writes CRLF and CLAUDE.md weighed
    ~430 B more there than the same commit LF on disk — 62,383 B against the
    62,000 cap at a HEAD the main checkout read at 61,958. The caps read the
    LF-normalised bytes (`census_tool.text_bytes`)."""

    DOCS = ("CLAUDE.md", "docs/STATUS.md")

    def _copy(self, root: Path, eol: bytes) -> Path:
        (root / "docs").mkdir(parents=True)
        for rel in self.DOCS:
            lf = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
            (root / rel).write_bytes(lf.replace(b"\n", eol))
        return root

    def test_a_crlf_copy_reads_what_an_lf_copy_reads(self, tmp_path):
        lf = self._copy(tmp_path / "lf", b"\n")
        crlf = self._copy(tmp_path / "crlf", b"\r\n")
        for rel in self.DOCS:     # the copies really differ: a raw reading would move
            assert (crlf / rel).stat().st_size > (lf / rel).stat().st_size, rel
        assert census_tool.doc_bytes(crlf) == census_tool.doc_bytes(lf)

    def test_the_census_reading_is_unchanged_on_a_crlf_copy(self, reading, tmp_path):
        crlf = census_tool.doc_bytes(self._copy(tmp_path / "crlf", b"\r\n"))
        assert crlf == {k: reading[k] for k in ("claude_md_bytes", "status_md_bytes")}
        assert crlf["claude_md_bytes"] <= CLAUDE_MD_BYTES_CAP
        assert crlf["status_md_bytes"] <= STATUS_MD_BYTES_CAP


class TestEveryBroadExceptSpeaks:
    """CODE-3 (Pre-Deploy S7b, October 12, 2026): `except Exception` is
    allowed only through `backend/errors.py`. The residue below is the whole
    of what may stay silent, by file, each with its reason; a new silent
    handler anywhere else fails here by name."""

    RESIDUE = {
        # the console tee: logging writes to stderr, which IS the tee
        "backend/runtime_log.py": 5,
        # the reporter's own guard: the one handler that cannot report
        "backend/errors.py": 1,
    }

    def test_no_silent_handler_outside_the_residue(self, reading):
        outside = [s for s in reading["silent_sites"]
                   if s[0].replace("\\", "/") not in self.RESIDUE]
        assert outside == [], outside[:20]

    def test_the_residue_is_what_it_says(self, reading):
        by_file = {}
        for f, _line, _fn in reading["silent_sites"]:
            by_file[f.replace("\\", "/")] = by_file.get(f.replace("\\", "/"), 0) + 1
        for path, n in self.RESIDUE.items():
            assert by_file.get(path, 0) <= n, (path, by_file.get(path, 0))

    def test_every_report_names_its_site(self, reading):
        """A site is the words a log line and the tally are keyed on: a
        string literal, an f-string, or a `SaveError`'s own `.site`."""
        bad = [c for c in reading["report_calls"]
               if c[3] not in ("Constant", "JoinedStr", "Attribute")
               or (c[3] == "Constant" and not (c[2] or "").strip())]
        assert bad == [], bad[:10]

    def test_no_two_handlers_share_a_site(self, reading):
        from collections import Counter
        literal = Counter(c[2] for c in reading["report_calls"] if c[2])
        assert [s for s, n in literal.items() if n > 1] == []
