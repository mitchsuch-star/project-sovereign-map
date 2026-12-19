"""main.gd's source as ONE text: the scene's script and every script it extends
(CODE-6, December 18, 2026).

The client's `main.gd` was split into a chain of scripts, each `extends` the one
below it, `main.gd` on top and still the scene's script (`docs/CODE_HEALTH_PLAN.md`
§CODE-6). Every function moved whole, so what a pin reads is the same text, now
in nine files. A pin or a tool that reads main.gd's source reads it through
here, so "must contain" still finds the line wherever it now stands, and "must
not contain" still searches everywhere the line could be:

    from tests._main_gd import main_gd_text, read_gd
    assert "func _display_result(" in main_gd_text()
    src = read_gd(SCRIPTS / "main.gd")     # main.gd: the whole chain
    src = read_gd(SCRIPTS / "top_bar.gd")  # any other file: its own text

The chain is read off the files themselves — main.gd's `extends` line, then the
next file's, down to the one that `extends Control` — so a new layer needs no
edit here. The text runs bottom to top (main_state.gd first: the constants and
variables, as the old file opened; main.gd last), each file whole, one blank
line between them. `read_gd` takes `read_text`'s own arguments, so a read
re-pointed here keeps its encoding and its error rule.

`tests/test_code6_the_main_gd_chain.py` pins that no test or tool reads
main.gd's text any other way.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"
MAIN_GD = SCRIPTS / "main.gd"

# a layer's first line: `extends "res://scripts/<the layer below>.gd"`
_EXTENDS = re.compile(r'\Aextends\s+"res://scripts/([A-Za-z0-9_]+\.gd)"')


def chain_paths(main_gd: Path | str = MAIN_GD) -> list[Path]:
    """main.gd and every script it extends, bottom (main_state.gd) to top
    (main.gd). A main.gd that `extends Control` itself is a chain of one."""
    path = Path(main_gd)
    out = [path]
    while True:
        with open(path, encoding="utf-8") as fh:
            head = fh.readline().lstrip("﻿")
        m = _EXTENDS.match(head)
        if not m:
            break
        path = path.parent / m.group(1)
        if path in out:
            raise RuntimeError(f"main.gd's chain loops back to {path.name}")
        out.append(path)
    return list(reversed(out))


def is_main_gd(path: Path | str) -> bool:
    """Is this path the client's main.gd (in this tree or a copy of it)?"""
    p = Path(path)
    return p.name == "main.gd" and p.parent.name == "scripts"


def main_gd_text(main_gd: Path | str = MAIN_GD, encoding: str = "utf-8",
                 errors: str | None = None) -> str:
    """The whole chain's source, bottom to top, as `read_text` reads a file
    (universal newlines: CRLF on disk reads as LF)."""
    return "\n".join(p.read_text(encoding=encoding, errors=errors)
                     for p in chain_paths(main_gd))


def read_gd(path: Path | str, encoding: str = "utf-8", errors: str | None = None) -> str:
    """`Path(path).read_text(encoding, errors)` — except that main.gd reads as
    the whole chain (`main_gd_text`)."""
    if is_main_gd(path):
        return main_gd_text(path, encoding=encoding, errors=errors)
    return Path(path).read_text(encoding=encoding, errors=errors)


def gd_files(directory: Path | str = SCRIPTS, recursive: bool = False) -> list[Path]:
    """Every `.gd` under `directory`, sorted, with main.gd's chain folded into
    main.gd: the layers below it are left out, because `read_gd(main.gd)`
    reads them. A census of the scripts' TEXT walks this, so main.gd is one
    file to it, as it always was. A census of the files AS files (a `.uid`
    each, a line each in the parse harness) walks the folder itself."""
    directory = Path(directory)
    found = sorted(directory.rglob("*.gd") if recursive else directory.glob("*.gd"))
    layers = set()
    for p in found:
        if is_main_gd(p):
            layers.update(q for q in chain_paths(p) if q != p)
    return [p for p in found if p not in layers]


def home_of(func: str, main_gd: Path | str = MAIN_GD) -> Path:
    """The file of the chain that defines `func <func>(` — for the pin that must
    name the file a line lives in."""
    pattern = re.compile(r"^(?:static )?func " + re.escape(func) + r"\(", re.M)
    found = [p for p in chain_paths(main_gd) if pattern.search(p.read_text(encoding="utf-8"))]
    if len(found) != 1:
        raise LookupError(f"func {func} is defined in {len(found)} files of main.gd's chain")
    return found[0]
