"""Row FUN, Session FUN-B3 — FUN-B1's judge, read with named seams of the field
held DOWN in this process.

`tools/_funb1_measure.py --judge` fights the kept battles in its own process,
so a seam set here holds for the whole reading. Used for rule 1 (a) of
`tools/_funb3_measure.py`: the kept 499 must come back as FUN-B2's reading
EXACTLY with the horse's rule down — that rule changes any battle with horse
in it by design, and is judged on its own (rule 4).

    .venv/Scripts/python.exe tools/_funb3_judge.py --down=the_horse_charges --judge --fights 10
    .venv/Scripts/python.exe tools/_funb3_judge.py --down=the_horse_charges --judge --fights 10 --runs <folder>

Every other argument is `tools/_funb1_measure.py`'s own. THIS PARENT RUNS PLAIN
(never `-X utf8`).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    down = [arg.split("=", 1)[1] for arg in sys.argv[1:] if arg.startswith("--down=")]
    sys.argv = [sys.argv[0]] + [arg for arg in sys.argv[1:] if not arg.startswith("--down=")]
    for path in (str(ROOT), str(ROOT / "tools")):
        if path not in sys.path:
            sys.path.insert(0, path)
    from backend.game_logic import battle_field as bf
    for name in down:
        assert callable(getattr(bf, name, None)), name
        setattr(bf, name, lambda: False)
    import _funb1_measure as B1
    return B1.main()


if __name__ == "__main__":
    raise SystemExit(main())
