"""Row FUN, Session FUN-5 (December 2026) — the city moves into Europe.

The 1805 map drew Constantinople on the ASIAN shore of the Bosphorus (the
lookup's green province south of the Sea of Marmara and east of the strait),
so the strait a player crossed was Rumelia -> Constantinople, inside Europe,
and Asia began at the city's back door — the FUN1-11 report. The user's
ruling of December 12, 2026 ("Redraw the city into Europe"): the eastern tip
of Rumelia by the Bosphorus becomes Constantinople, and the old Asian
province joins Anatolia. The Bosphorus then lies between Constantinople and
Anatolia, and the Dardanelles between Rumelia and Anatolia.

One-off, kept for the record (`--check` says whether the tree holds it):

    .venv/Scripts/python.exe -m tools.fun5_redraw_constantinople --write
    .venv/Scripts/python.exe -m tools.fun5_redraw_constantinople --check

What `--write` does, from the tree as it stood at FUN-4 (76ab6b2b's map):

1. The lookup (`europe_lookup.png`): the old Constantinople's pixels and the
   black line the old border drew between it and Anatolia (only where the
   painting is land — the coast keeps its water) take Anatolia's colour;
   Rumelia's pixels east of `CUT_X` take Constantinople's colour. The
   painting (`europe_visual.png`) draws no borders, so nothing in it moves.
2. The registry (`europe.json`): the three provinces' anchors and radius by
   the rule every province's follows (the centroid of its pixels;
   max(20, int(sqrt(area / pi)))), their land links (Rumelia: Croatia,
   Constantinople, Anatolia; Constantinople: Rumelia, Anatolia; Anatolia:
   Karaman, Trebizond, Constantinople, Rumelia), the sea link
   Constantinople - Rumelia removed, and a dated note in
   `adjacency_derivation`. The JSON is re-written in the file's own format
   (indent 2, UTF-8, a closing newline), so only the changed values differ.

Port anchors are `tools/gen_port_anchors.py`'s (run `--write`, `--audit` and
`--check` after this one); never re-derive adjacency
(`build_region_key_from_psd.py --adjacency-only` clobbers the authored
links).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
import zlib

import numpy as np
from PIL import Image

REPO = pathlib.Path(__file__).resolve().parents[1]
MAPS = REPO / "godot-client" / "project-sovereign" / "assets" / "maps"
LOOKUP = MAPS / "europe_lookup.png"
VISUAL = MAPS / "europe_visual.png"
REGISTRY = MAPS / "europe.json"

RUMELIA = "Region_105"
CONSTANTINOPLE = "Region_083"
ANATOLIA = "Region_002"
CROATIA = "Region_033"
KARAMAN = "Region_004"
TREBIZOND = "Region_017"

# Rumelia's pixels at x >= CUT_X become the city: the tip that stands on the
# Bosphorus's European shore (about 750 px), ten pixels clear of Croatia's
# coast so the city never borders it.
CUT_X = 1870
# The painting's open water: its blue-grey reads red - blue < SEA_RB.
SEA_RB = 45
# The old border line between the old Constantinople and Anatolia is filled
# where a black pixel has both within this many pixels and the painting is land.
SEAM_REACH = 2

NOTE_KEY = "fun5_redraw"
NOTE = ("Dec 12, 2026 FUN-5 'the sea made plain' (the user's ruling: 'Redraw the city into Europe'): "
        "Rumelia's tip east of x=1870 on the Bosphorus's European shore became Constantinople; the old "
        "Asian Constantinople and its border line joined Anatolia (tools/fun5_redraw_constantinople.py). "
        "Land links: Rumelia {Croatia, Constantinople, Anatolia}, Constantinople {Rumelia, Anatolia}, "
        "Anatolia {Karaman, Trebizond, Constantinople, Rumelia}; sea link Constantinople-Rumelia "
        "removed. Anchors and radius by the build rule (centroid; max(20, sqrt(area/pi))).")


def _key(rgb) -> int:
    return (int(rgb[0]) << 16) | (int(rgb[1]) << 8) | int(rgb[2])


def _keys(arr: np.ndarray) -> np.ndarray:
    a = arr.astype(np.int64)
    return (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]


def _write_png(path: pathlib.Path, rgb: np.ndarray) -> None:
    """The build tool's encoder (RGB, 8 bit, filter 0, zlib 9)."""
    h, w, _ = rgb.shape

    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data
                + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))
    raw = bytearray()
    flat = rgb.astype(np.uint8).tobytes()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += flat[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                     + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def _anchor(mask: np.ndarray) -> tuple[list[int], int]:
    ys, xs = np.nonzero(mask)
    n = int(len(xs))
    cx, cy = int(xs.sum() // n), int(ys.sum() // n)
    return [cx, cy], max(20, int((n / 3.14159) ** 0.5))


def redraw(lookup: np.ndarray, visual: np.ndarray, regions: dict) -> np.ndarray:
    out = lookup.copy()
    keys = _keys(lookup)
    col = {rid: regions[rid]["lookup_color"] for rid in (RUMELIA, CONSTANTINOPLE, ANATOLIA)}
    old_city = keys == _key(col[CONSTANTINOPLE])
    anatolia = keys == _key(col[ANATOLIA])
    rumelia = keys == _key(col[RUMELIA])
    if not old_city.any() or not rumelia.any():
        raise SystemExit("the lookup does not hold the pre-FUN-5 map (no old Constantinople)")
    vis = visual.astype(np.int64)
    land = (vis[:, :, 0] - vis[:, :, 2]) >= SEA_RB
    black = keys == 0
    # the old border line: a black land pixel with both sides within reach
    near_city = np.zeros_like(old_city)
    near_anat = np.zeros_like(anatolia)
    for dy in range(-SEAM_REACH, SEAM_REACH + 1):
        for dx in range(-SEAM_REACH, SEAM_REACH + 1):
            near_city |= np.roll(np.roll(old_city, dy, 0), dx, 1)
            near_anat |= np.roll(np.roll(anatolia, dy, 0), dx, 1)
    seam = black & land & near_city & near_anat
    out[old_city | seam] = col[ANATOLIA]
    tip = rumelia & (np.arange(lookup.shape[1])[None, :] >= CUT_X)
    out[tip] = col[CONSTANTINOPLE]
    return out


def _region_edits(regions: dict, new_lookup: np.ndarray) -> dict:
    keys = _keys(new_lookup)
    edits = {}
    for rid in (RUMELIA, CONSTANTINOPLE, ANATOLIA):
        anchor, radius = _anchor(keys == _key(regions[rid]["lookup_color"]))
        edits[rid] = {"anchor": anchor, "radius": radius}
    return edits


ADJ = {
    RUMELIA: [CROATIA, CONSTANTINOPLE, ANATOLIA],
    CONSTANTINOPLE: [RUMELIA, ANATOLIA],
    ANATOLIA: [KARAMAN, TREBIZOND, CONSTANTINOPLE, RUMELIA],
}


def apply_registry(reg: dict, edits: dict) -> dict:
    regions = reg["regions"]
    for rid, e in edits.items():
        r = regions[rid]
        for k in ("anchor", "unit_anchor", "label_anchor", "garrison_anchor", "building_anchor"):
            r[k] = list(e["anchor"])
        r["radius"] = int(e["radius"])
    for rid, adj in ADJ.items():
        # the links already listed keep their order; a new one is appended
        old = list(regions[rid].get("adjacent") or [])
        regions[rid]["adjacent"] = [a for a in old if a in adj] + [a for a in adj if a not in old]
    bos = {int(CONSTANTINOPLE.split("_")[1]), int(RUMELIA.split("_")[1])}
    reg["sea_links"] = [p for p in reg["sea_links"] if set(int(x) for x in p) != bos]
    reg["adjacency_derivation"][NOTE_KEY] = NOTE
    return reg


def check(lookup: np.ndarray, reg: dict) -> list[str]:
    """What must hold once the redraw is in the tree."""
    regions = reg["regions"]
    keys = _keys(lookup)
    bad = []
    city = keys == _key(regions[CONSTANTINOPLE]["lookup_color"])
    ys, xs = np.nonzero(city)
    if not len(xs):
        return ["no Constantinople pixels"]
    if xs.min() < CUT_X or xs.max() > 1910:
        bad.append(f"Constantinople spans x {xs.min()}..{xs.max()} (the European tip is {CUT_X}..1910)")
    if len(xs) > 1500:
        bad.append(f"Constantinople has {len(xs)} px (the tip is ~750)")
    for rid, adj in ADJ.items():
        if sorted(regions[rid]["adjacent"]) != sorted(adj):
            bad.append(f"{regions[rid]['name']} adjacent {regions[rid]['adjacent']} != {adj}")
    bos = {int(CONSTANTINOPLE.split("_")[1]), int(RUMELIA.split("_")[1])}
    if any(set(int(x) for x in p) == bos for p in reg["sea_links"]):
        bad.append("the sea link Constantinople-Rumelia is still there")
    for rid in (RUMELIA, CONSTANTINOPLE, ANATOLIA):
        anchor, radius = _anchor(keys == _key(regions[rid]["lookup_color"]))
        r = regions[rid]
        if r["anchor"] != anchor or r["radius"] != radius:
            bad.append(f"{r['name']} anchor/radius {r['anchor']}/{r['radius']} != {anchor}/{radius}")
    if NOTE_KEY not in reg.get("adjacency_derivation", {}):
        bad.append("no fun5_redraw note")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--lookup", default=str(LOOKUP))
    ap.add_argument("--visual", default=str(VISUAL))
    ap.add_argument("--registry", default=str(REGISTRY))
    ap.add_argument("--out-lookup", default=None)
    ap.add_argument("--out-registry", default=None)
    args = ap.parse_args(argv)
    lookup = np.array(Image.open(args.lookup).convert("RGB"))
    reg = json.loads(pathlib.Path(args.registry).read_text(encoding="utf-8"))
    if args.check:
        bad = check(lookup, reg)
        for b in bad:
            print("FAIL", b)
        print("ok" if not bad else f"{len(bad)} failed")
        return 1 if bad else 0
    if not args.write:
        ap.error("--write or --check")
    visual = np.array(Image.open(args.visual).convert("RGB"))
    new = redraw(lookup, visual, reg["regions"])
    edits = _region_edits(reg["regions"], new)
    reg = apply_registry(reg, edits)
    out_lookup = pathlib.Path(args.out_lookup or args.lookup)
    out_registry = pathlib.Path(args.out_registry or args.registry)
    _write_png(out_lookup, new)
    out_registry.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8", newline="\n")
    for rid, e in edits.items():
        print(reg["regions"][rid]["name"], e)
    bad = check(new, reg)
    print("check:", "ok" if not bad else bad)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
