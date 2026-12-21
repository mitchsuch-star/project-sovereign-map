"""CODE-6 (December 18, 2026): the client's main.gd is a chain of scripts, and
every pin reads it whole.

`main.gd` had grown to 18,729 lines: one script holding every route's result
rendering, every popup's stash-and-raise tail, the command line and the
screens. It is now nine files (`docs/CODE_HEALTH_PLAN.md` §CODE-6), each
`extends` the one below it, and `main.gd` is still the scene's script, on top:

    main_state.gd     every constant, variable and scene node
    main_window.gd    the command window and its frame
    main_render.gd    what a reply says
    main_road.gd      the command line
    main_orders.gd    orders on the map
    main_return.gd    what waits while a card is up, and how control comes back
    main_desk.gd      the desk and the turn
    main_screens.gd   screens, panels and dialogs
    main.gd           the engine's callbacks and the handlers that call one another

Every function moved whole, byte for byte, so nothing the player sees changed.
This file pins what keeps the chain loadable (a parent script cannot see its
child's functions, so no layer may name one above it; the engine's callbacks
stay on top; every member lives at the bottom) and that no test or tool reads
main.gd's text but through `tests/_main_gd.py`, which reads the whole chain.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from tests._main_gd import MAIN_GD, REPO, SCRIPTS, chain_paths, gd_files, home_of, main_gd_text, read_gd

CHAIN = ["main_state.gd", "main_window.gd", "main_render.gd", "main_road.gd", "main_orders.gd",
         "main_return.gd", "main_desk.gd", "main_screens.gd", "main.gd"]
LAYERS = CHAIN[:-1]

# Godot calls these on the scene's script. `_notification`, `_init` and
# `_static_init` run on EVERY level of a chain, the rest only on the top one
# that defines them, so a copy in a lower layer would run twice or never.
ENGINE_CALLBACKS = ("_init", "_static_init", "_ready", "_process", "_physics_process", "_input",
                    "_unhandled_input", "_unhandled_key_input", "_shortcut_input", "_gui_input",
                    "_notification", "_enter_tree", "_exit_tree", "_draw", "_get_configuration_warnings")

_FUNC = re.compile(r"^(?:static\s+)?func\s+([A-Za-z_]\w*)\s*\(", re.M)
_MEMBER = re.compile(r"^(?:var|const|signal|enum|class|class_name)\s|^@(?:onready|export)", re.M)


def _text(name: str) -> str:
    return (SCRIPTS / name).read_text(encoding="utf-8")


def _code_only(text: str) -> str:
    """GDScript with its comments and string literals blanked out, line
    breaks kept: a function named inside a string or a comment is no call."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "#":
            j = text.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
            continue
        if text.startswith('"""', i) or text.startswith("'''", i):
            j = text.find(text[i:i + 3], i + 3)
            j = n if j == -1 else j + 3
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _names_used(code: str) -> set[str]:
    """Every bare identifier, and every `self.<identifier>`: what the script
    itself must be able to see. `other.<identifier>` is another object's."""
    used = set()
    for m in re.finditer(r"[A-Za-z_]\w*", code):
        s = m.start()
        if s > 0 and code[s - 1] == "." and not re.search(r"(?:^|[^\w.])self\.$", code[max(0, s - 6):s]):
            continue
        used.add(m.group(0))
    return used


class TestTheChain:
    def test_the_chain_runs_from_main_state_up_to_main_gd(self):
        assert [p.name for p in chain_paths()] == CHAIN
        assert _text("main_state.gd").splitlines()[0] == "extends Control"
        for below, above in zip(CHAIN, CHAIN[1:]):
            assert _text(above).splitlines()[0] == f'extends "res://scripts/{below}"', above

    def test_the_scene_still_runs_main_gd(self):
        scene = (SCRIPTS.parent / "scenes" / "main.tscn").read_text(encoding="utf-8")
        assert 'path="res://scripts/main.gd"' in scene
        for layer in LAYERS:
            assert layer not in scene, f"{layer} is a layer of main.gd, never a scene's script"

    def test_every_layer_has_its_uid_beside_it(self):
        """Godot 4.4 names a script by its `.uid`; the repo keeps one beside
        every script, and a layer is a script."""
        for name in CHAIN:
            uid = SCRIPTS / f"{name}.uid"
            assert uid.is_file(), f"{name}.uid is missing: run the editor's import once"
            assert uid.read_text(encoding="utf-8").startswith("uid://"), name

    def test_the_parse_harness_loads_every_layer(self):
        """XR-1: every script a slice touches is parsed by the harness, and the
        committed report says each parsed and loaded."""
        harness = (REPO / "tools" / "godot_parse_check.gd").read_text(encoding="utf-8")
        listed = harness.split("const SETTLEMENT_CRITICAL_SCRIPTS = [", 1)[1].split("]", 1)[0]
        report = json.loads((REPO / "tools" / "godot_parse_report.json").read_text(encoding="utf-8"))
        rows = {r["path"].rsplit("/", 1)[-1]: r for r in report["scripts"]
                if r["path"].startswith("res://scripts/")}
        for name in CHAIN:
            assert f'"res://scripts/{name}"' in listed, f"{name} is not in the parse harness"
            row = rows.get(name)
            assert row is not None, f"{name} is not in tools/godot_parse_report.json"
            assert row.get("parse_ok") and row.get("load_ok"), (name, row)
        from tests.test_godot_parse_harness import SETTLEMENT_CRITICAL_SCRIPTS
        for name in CHAIN:
            assert name in SETTLEMENT_CRITICAL_SCRIPTS, f"{name} escapes the stale-report guard"


class TestTheRulesThatKeepItLoadable:
    def test_the_engine_callbacks_stay_in_main_gd(self):
        for name in LAYERS:
            defined = set(_FUNC.findall(_text(name)))
            assert not defined & set(ENGINE_CALLBACKS), (name, sorted(defined & set(ENGINE_CALLBACKS)))
        top = set(_FUNC.findall(_text("main.gd")))
        assert {"_ready", "_process", "_input", "_unhandled_input"} <= top

    def test_every_member_lives_in_main_state_gd(self):
        """One place for what the controller remembers: every layer sees it,
        and no layer can declare a name another already has."""
        assert len(_MEMBER.findall(_text("main_state.gd"))) > 400
        assert not _FUNC.findall(_text("main_state.gd")), "main_state.gd holds members only"
        for name in CHAIN[1:]:
            found = [line for line in _text(name).splitlines() if _MEMBER.match(line)]
            assert not found, (name, found[:5])

    def test_no_function_is_defined_twice_in_the_chain(self):
        """A second `func x(` higher up would silently replace the first."""
        seen: dict[str, str] = {}
        twice = []
        for name in CHAIN:
            for func in _FUNC.findall(_text(name)):
                if func in seen:
                    twice.append((func, seen[func], name))
                seen[func] = name
        assert not twice, twice

    def test_no_layer_names_a_function_of_a_layer_above_it(self):
        """A parent script cannot see its child's functions: Godot refuses to
        parse the call (or the `Callable`), and the whole client fails to
        load. So a function sinks to the lowest layer that calls it."""
        homes: dict[str, int] = {}
        for i, name in enumerate(CHAIN):
            for func in _FUNC.findall(_text(name)):
                homes[func] = i
        reach_up = []
        for i, name in enumerate(LAYERS):
            used = _names_used(_code_only(_text(name)))
            for func in sorted(used):
                if homes.get(func, -1) > i:
                    reach_up.append((name, func, CHAIN[homes[func]]))
        assert not reach_up, reach_up

    def test_the_rule_reader_sees_a_call_and_skips_a_string(self):
        """The two scanners above are not vacuous."""
        code = _code_only('func a():\n\tb()\n\tvar s = "c()" # d()\n\tself.e()\n\tother.f()\n\tg.connect(h)\n')
        used = _names_used(code)
        assert {"b", "e", "h"} <= used
        assert not {"c", "d", "f"} & used


class TestTheReader:
    def test_the_reader_reads_every_layer_bottom_to_top(self):
        text = main_gd_text()
        assert text == "\n".join(_text(name) for name in CHAIN)
        assert read_gd(MAIN_GD) == text
        assert read_gd(SCRIPTS / "top_bar.gd") == _text("top_bar.gd")
        assert home_of("_ready") == MAIN_GD
        assert home_of("add_output").name in LAYERS

    def test_a_census_walks_main_gd_as_the_one_file_it_was(self):
        raw = {p.name for p in SCRIPTS.glob("*.gd")}
        folded = {p.name for p in gd_files(SCRIPTS)}
        assert set(CHAIN) <= raw
        assert folded == raw - set(LAYERS)
        assert "main_menu.gd" in folded, "a script named main_*.gd outside the chain is its own file"


# ── CODE6-1, CODE6-2: the driven session answers a battle as a person would ──

_DRIVER = REPO / "tools" / "mode_c_driven_session.gd"


def _driver_words(const: str) -> list[str]:
    src = _DRIVER.read_text(encoding="utf-8")
    body = src.split(f"const {const} := [", 1)[1].split("]", 1)[0]
    body = "\n".join(line.split("#", 1)[0] for line in body.splitlines())
    return re.findall(r'"([^"]*)"', body)


def _driver_choice(labels: list[str]):
    """`_choose` in tools/mode_c_driven_session.gd, on its own two lists:
    a label holding a NEVER_PRESS word is never pressed; of the rest, the
    first that BEGINS with a PREFER_PRESS word (in that list's order) wins,
    else the first."""
    never, prefer = _driver_words("NEVER_PRESS"), _driver_words("PREFER_PRESS")
    allowed = [b for b in labels if b.strip() and not any(w in b.strip().lower() for w in never)]
    for word in prefer:
        for b in allowed:
            if b.strip().lower().startswith(word):
                return b
    return allowed[0] if allowed else None


class TestTheDrivenSessionAnswersABattleAsAPersonWould:
    """The gate's driven session (`tools/mode_c_driven_session.py`) stopped at
    turn 2 of 5 on the battle card, and its length hung on the frame rate while
    a battle played. Both were the driver's, found while measuring the split."""

    def test_codesix_1_the_battle_card_is_left_to_its_marshal(self):
        card = ["Left", "Centre", "Right", "Fight", "Leave it to Ney", "Call it off"]
        assert _driver_choice(card) == "Leave it to Ney"
        assert _driver_choice(["Go on", "Leave the rest to Ney", "Call it off"]) == "Leave the rest to Ney"
        assert _driver_choice(["Left", "Centre", "Right", "Fight"]) == "Fight"

    def test_codesix_2_a_battles_speed_switch_is_never_pressed(self):
        for labels in (["Speed ×1"], ["Speed ×2"], ["×1"], ["×2"]):
            assert _driver_choice(labels) is None, labels      # nothing to press: Escape, the battle's skip
        assert _driver_choice(["Speed ×2", "Close"]) == "Close"


# ── the row CODE-6 filed, homed at FUN-6's head (docs/BUG_FIXES.md §"CODE-6") ──

class TestTheRowsFiled:
    """A strict expected failure per open row: the day the row is fixed the
    test passes, the marker must come off, and the row closes with it."""

    def test_codesix_3_main_gd_names_every_colour(self):
        """UI-6's house rule — no raw colour in the code — read only the old
        main.gd from UI-6's banner to its end; read over the whole chain
        (tests/test_ui6_interaction.py since CODE-6) it met the chip fill
        "233043" five times, a colour with no name in Utils. CLOSED at FUN-6's
        head (December 19, 2026): Utils names it `COLOR_CHIP_BG` and the five
        read the name."""
        from tests._godot_scenes import code_lines
        assert re.findall(r'"#?[0-9a-fA-F]{6}"', code_lines(main_gd_text())) == []
        assert 'const COLOR_CHIP_BG := "233043"' in (SCRIPTS / "utils.gd").read_text(encoding="utf-8")

    def test_codesix_3_no_script_hands_the_chip_fill_over_raw(self):
        """CODE6-3's siblings (golden rule 10): thirteen more calls in six other
        scripts handed "233043" to a chip raw; they read `Utils.COLOR_CHIP_BG`
        now. A script may still keep the fill under a name of its own (a
        `const`), never inline in a call or a `var`."""
        raw = []
        for p in sorted(SCRIPTS.glob("*.gd")):
            if p.name == "utils.gd":
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
                if '"233043"' in line and not re.match(r"\s*const ", line):
                    raw.append(f"{p.name}:{n}")
        assert raw == []


# ── no test or tool reads main.gd's text but through tests/_main_gd.py ──────

_MAIN_LITERAL = re.compile(r"(^|[/\\])main\.gd$")
# Read main.gd's own file by design: the reader itself, the split's record (it
# reads the one file it split), and this file (it pins each layer AS a file).
_RAW_ALLOWED = {"tests/_main_gd.py", "tools/code6_split_main.py", "tests/test_code6_the_main_gd_chain.py"}


_TEXT_CALLS = ("read_gd", "main_gd_text", "read_text", "read", "readlines", "splitlines")


def _raw_main_reads(path: Path) -> list[int]:
    """Line numbers of `<p>.read_text()` / `.read_bytes()` / `open(<p>)` whose
    path names main.gd: a "main.gd" literal, or a name the module or the
    function itself binds to one. (A helper handed "main.gd" by its caller
    is out of this finder's sight; the session that split the file read
    every test's reads at run time once — the landing record.)"""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))

    def names_main(expr, bound) -> bool:
        if isinstance(expr, ast.Call) and (
                (isinstance(expr.func, ast.Name) and expr.func.id in _TEXT_CALLS) or
                (isinstance(expr.func, ast.Attribute) and expr.func.attr in _TEXT_CALLS)):
            return False          # a text, not a path
        for n in ast.walk(expr):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and _MAIN_LITERAL.search(n.value.strip()):
                return True
            # a census's walk: main.gd stands in it for its whole chain
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "gd_files":
                return True
            if isinstance(n, ast.Name) and n.id in bound:
                return True
            # a module's constant read through its module: `G.MAIN_GD` (never `os.path`)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.attr.isupper() \
                    and (n.attr in bound or n.attr == "MAIN_GD"):
                return True
        return False

    def bind(nodes, bound) -> set[str]:
        out = set(bound)
        while True:
            before = len(out)
            for n in nodes:
                if isinstance(n, ast.Assign) and names_main(n.value, out):
                    out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
                elif isinstance(n, ast.AnnAssign) and n.value is not None and isinstance(n.target, ast.Name) \
                        and names_main(n.value, out):
                    out.add(n.target.id)
                elif isinstance(n, (ast.For, ast.comprehension)) and names_main(n.iter, out):
                    out |= {t.id for t in ast.walk(n.target) if isinstance(t, ast.Name)}
            if len(out) == before:
                return out

    def reads(nodes, bound) -> list[int]:
        found = []
        for n in nodes:
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in ("read_text", "read_bytes") and names_main(f.value, bound):
                found.append(n.lineno)
            elif n.args and ((isinstance(f, ast.Name) and f.id == "open") or
                             (isinstance(f, ast.Attribute) and f.attr == "open" and isinstance(f.value, ast.Name)
                              and f.value.id in ("io", "codecs"))) and names_main(n.args[0], bound):
                found.append(n.lineno)
        return found

    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    inside = {id(m) for fn in funcs for m in ast.walk(fn)}
    module_nodes = [n for n in ast.walk(tree) if id(n) not in inside]
    module_bound = bind(module_nodes, set())
    hits = reads(module_nodes, module_bound)
    for fn in funcs:
        nodes = list(ast.walk(fn))
        hits += reads(nodes, bind(nodes, module_bound))
    return sorted(set(hits))


class TestNoRawReads:
    def test_no_test_or_tool_reads_main_gd_but_through_the_reader(self):
        files = sorted(list((REPO / "tests").glob("*.py")) + list((REPO / "tools").rglob("*.py")))
        assert len(files) > 1000
        raw = []
        for path in files:
            rel = path.relative_to(REPO).as_posix()
            if rel in _RAW_ALLOWED or "main.gd" not in path.read_text(encoding="utf-8-sig", errors="replace"):
                continue
            for line in _raw_main_reads(path):
                raw.append(f"{rel}:{line}")
        assert not raw, ("these read main.gd's own text, which is now one layer of nine — "
                         "use tests._main_gd.read_gd: " + ", ".join(raw))

    def test_the_raw_read_finder_finds_each_shape(self, tmp_path):
        probe = tmp_path / "probe.py"
        probe.write_text(
            "from pathlib import Path\n"
            "MAIN = Path('x') / 'main.gd'\n"
            "a = MAIN.read_text(encoding='utf-8')\n"
            "def f():\n"
            "    p = 'scripts/main.gd'\n"
            "    with open(p, encoding='utf-8') as fh:\n"
            "        return fh.read()\n"
            "b = (Path('scripts') / 'top_bar.gd').read_text()\n"
            "for q in gd_files(Path('scripts')):\n"
            "    c = q.read_text(encoding='utf-8')\n"
            "    d = read_gd(q, encoding='utf-8')\n"
            "e = [read_gd(r) for r in sorted(gd_files())]\n"
            "f = [r.read_text() for r in sorted(gd_files())]\n",
            encoding="utf-8")
        assert _raw_main_reads(probe) == [3, 6, 10, 13]
