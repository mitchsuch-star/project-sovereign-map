"""Row FUN, Session FUN-5 (December 12, 2026) — the registry's sea pass.

Three edits to `europe.json`, each a ruling of the FUN-5 plan (kept for the
record, like `tools/fun5_redraw_constantinople.py`; `--check` exits 1 when
any is missing):

  * Cyprus sails to Karaman, not Trebizond. Trebizond's shore is the Black
    Sea's alone (`tools/gen_seas.py`), Cyprus's the Mediterranean's: the old
    voyage crossed no one sea — it ran from the Levant over the Anatolian
    plateau. Karaman, the south coast, faces Cyprus across the water.
  * Corsica - Cagliari leaves the voyages: it is the Strait of Bonifacio
    (`gen_seas.STRAITS`), crossed like a river.
  * Stralsund - Pomerania leaves the voyages: a plain road. The 1805 rename
    (DEF-14) left Swedish Pomerania an island in the registry, but the two
    touch along 69 px of painted land and the French took Stralsund by land
    in 1807.

    .venv/Scripts/python.exe -m tools.fun5_sea_pass --write
    .venv/Scripts/python.exe -m tools.fun5_sea_pass --check

The JSON is written in the file's own format (indent 2, ensure_ascii off, a
trailing newline, LF) — the re-write of an untouched registry is byte-equal.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
REGISTRY = REPO / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe.json"
NOTE_KEY = "fun5_sea_pass"
NOTE = ("December 12, 2026 (Row FUN, FUN-5): Cyprus - Trebizond re-pointed to Cyprus - "
        "Karaman (the voyage crossed no one sea); Corsica - Cagliari left the voyages "
        "(the Strait of Bonifacio); Stralsund - Pomerania left the voyages (a plain road).")

CYPRUS, TREBIZOND, KARAMAN = "Cyprus", "Trebizond", "Karaman"
NOT_VOYAGES = (("Corsica", "Cagliari"), ("Stralsund", "Pomerania"))


def _ids(reg: dict) -> dict:
    return {v["name"]: k for k, v in reg["regions"].items()}


def _num(rid: str) -> int:
    return int(rid.split("_")[1])


def apply(reg: dict) -> dict:
    ids = _ids(reg)
    regions = reg["regions"]
    cy, tr, ka = ids[CYPRUS], ids[TREBIZOND], ids[KARAMAN]
    regions[cy]["adjacent"] = [ka if a == tr else a for a in regions[cy]["adjacent"]]
    regions[tr]["adjacent"] = [a for a in regions[tr]["adjacent"] if a != cy]
    if cy not in regions[ka]["adjacent"]:
        regions[ka]["adjacent"].append(cy)
    links = []
    for pair in reg["sea_links"]:
        s = {int(x) for x in pair}
        if s == {_num(cy), _num(tr)}:
            pair = [_num(cy), _num(ka)]
        elif any(s == {_num(ids[a]), _num(ids[b])} for a, b in NOT_VOYAGES):
            continue
        links.append(pair)
    reg["sea_links"] = links
    reg["adjacency_derivation"][NOTE_KEY] = NOTE
    return reg


def check(reg: dict) -> list:
    ids = _ids(reg)
    regions = reg["regions"]
    cy, tr, ka = ids[CYPRUS], ids[TREBIZOND], ids[KARAMAN]
    bad = []
    links = [{int(x) for x in p} for p in reg["sea_links"]]
    if regions[cy]["adjacent"] != [ka] or cy in regions[tr]["adjacent"] or cy not in regions[ka]["adjacent"]:
        bad.append("Cyprus's road is not Karaman's alone")
    if {_num(cy), _num(ka)} not in links or {_num(cy), _num(tr)} in links:
        bad.append("the Cyprus voyage is not Cyprus - Karaman")
    for a, b in NOT_VOYAGES:
        if {_num(ids[a]), _num(ids[b])} in links:
            bad.append(f"{a} - {b} is still a voyage")
        if ids[b] not in regions[ids[a]]["adjacent"]:
            bad.append(f"{a} - {b} lost its road")
    if NOTE_KEY not in reg.get("adjacency_derivation", {}):
        bad.append("the pass's note is missing")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--registry", default=str(REGISTRY))
    ap.add_argument("--out-registry", default=None)
    args = ap.parse_args(argv)
    path = pathlib.Path(args.registry)
    reg = json.loads(path.read_text(encoding="utf-8"))
    if args.write:
        reg = apply(reg)
        out = pathlib.Path(args.out_registry or args.registry)
        out.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
        print("wrote", out)
    bad = check(reg)
    for b in bad:
        print("FAIL", b)
    print("ok" if not bad else f"{len(bad)} failed")
    return 1 if (bad and (args.check or args.write)) else 0


if __name__ == "__main__":
    sys.exit(main())
