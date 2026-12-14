"""Row FUN, Session FUN-5 (December 2026) — the four seas and the straits.

The painted water is ONE connected body (`gen_port_anchors`: the ocean, the
Baltic, the Mediterranean and the Black Sea, 1.54M px). FUN-5 splits it into
four seas behind three marked lines — Gibraltar, the Dardanelles' narrows and
the mouth of the Kattegat (Skagen to the Swedish shore) — and writes, into the
registry (`europe.json`):

  seas            the four seas: id, name, a seed on open water, the plate's
                  points (where the sea map mode writes its name): `plates`,
                  ranked — the map draws the plate at the first one whose box
                  is on screen and clear of the panels — and `plate`, the
                  first (Row FUN, FUN-5, FUN5-16); after the hand-picked
                  points, up to SPREAD_MAX more spread over the sea's open
                  water (FUN5-19, `spread_points`)
  province_seas   every coastal province's sea(s): the seas whose water lies
                  along at least MIN_CONTACT_PX of its pixels (within TOUCH_R,
                  the lookup's shore gap — `gen_port_anchors`' own measure)
  straits         the seven straits (authored: the pair, the name, the sea)
                  and each one's icon point, the middle of the narrowest gap
                  between its two shores

The Sea of Marmara counts as the Black Sea's (the line is at the Dardanelles'
narrows); the Kattegat, the Sound and the Belt as the Baltic's.

    .venv/Scripts/python.exe -m tools.gen_seas --write
    .venv/Scripts/python.exe -m tools.gen_seas --check
    .venv/Scripts/python.exe -m tools.gen_seas --preview out.png

`--check` exits 1 when the registry differs from what the art derives, when a
sea's fill reaches another sea's seed (a line leaks), when a coastal or
mooring province has no sea, or when a voyage (`sea_links`) does not resolve
to exactly one sea. Dev-only (Pillow + numpy), like `gen_port_anchors`; the
suite pins the RESULT.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw

REPO = pathlib.Path(__file__).resolve().parents[1]
MAPS = REPO / "godot-client" / "project-sovereign" / "assets" / "maps"
REGISTRY = MAPS / "europe.json"
LOOKUP = MAPS / "europe_lookup.png"
VISUAL = MAPS / "europe_visual.png"

SEA_RB_MAX = 45        # gen_port_anchors: painted sea is R-B ~10-30
TOUCH_R = 4            # gen_port_anchors: contact across the lookup's shore gap
MIN_CONTACT_PX = 100   # gen_port_anchors: fewer is a corner touch, not a coast
LINE_WIDTH = 3
SPREAD_MAX = 6         # FUN5-19: points added per sea after the hand-picked ones
SPREAD_CELL = 8        # px: the grid the spread points are chosen on
SPREAD_MARGIN = 2      # cells: a spread point's block and its ring stay this sea's water
SPREAD_MIN_GAP = 120   # px: no spread point nearer than this to one already chosen

# id, name, seed (open water), plate points, ranked. Row FUN, FUN-5
# (FUN5-16): the press found one point per sea cannot serve every screen — at
# the player's 5120 x 1377 the Atlantic's plate at [360, 800] sat half under
# the desk card, at 1600 x 900 the Bay of Biscay's sits under the command
# window — so each sea names several points of its own water, spread over it
# (each one's plate box is wholly or nearly that sea's water: the search is
# recorded in the FUN-5 landing record), and the map takes the first one
# clear of the panels.
SEAS: List[Tuple[str, str, Tuple[int, int], Tuple[Tuple[int, int], ...]]] = [
    ("atlantic", "the Atlantic and the North Sea", (200, 700),
     ((480, 880), (360, 800), (270, 880), (400, 580), (480, 150), (900, 390))),
    ("baltic", "the Baltic", (1520, 380),
     ((1400, 380), (1520, 380), (1500, 250), (1240, 430), (1630, 150))),
    ("mediterranean", "the Mediterranean", (1000, 1330),
     ((1000, 1330), (1420, 1390), (1010, 1270), (710, 1300), (1720, 1480), (2030, 1440))),
    ("black_sea", "the Black Sea", (2080, 860), ((2080, 860), (2070, 910))),
]

# The marked lines between the seas, shore to shore (x0, y0, x1, y1).
LINES: Dict[str, Tuple[int, int, int, int]] = {
    "Gibraltar": (317, 1329, 317, 1345),
    "the Dardanelles": (1792, 1112, 1805, 1123),
    "the Kattegat": (1150, 266, 1200, 256),
}

# The seven straits (the user's rulings of December 12, 2026, and the plan's
# defaults): province names as the registry spells them, and their sea.
STRAITS: List[Tuple[str, str, str, str]] = [
    ("the Bosphorus", "Constantinople", "Anatolia", "black_sea"),
    ("the Dardanelles", "Rumelia", "Anatolia", "mediterranean"),
    ("the Strait of Messina", "Rome", "Naples", "mediterranean"),
    ("the Strait of Gibraltar", "Alentejo", "Morocco", "mediterranean"),
    ("the Strait of Bonifacio", "Corsica", "Cagliari", "mediterranean"),
    ("the Sound", "Jutland", "Scania", "baltic"),
    ("the Belt", "Schleswig", "Scania", "baltic"),
]

# Provinces whose sea the art cannot say, each with its reason. Estonia's
# lookup shape stops short of the painted Gulf of Finland (it has no port
# anchor either): its shore is the Baltic's, and DEF-7's Finland - Estonia
# voyage crosses that water.
OVERRIDES: Dict[str, List[str]] = {
    "Estonia": ["baltic"],
}

SCENARIO = MAPS / "europe_1805.json"


def _keys(arr: np.ndarray) -> np.ndarray:
    a = arr.astype(np.int64)
    return (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]


def load_art(lookup_path=LOOKUP, visual_path=VISUAL):
    key = _keys(np.array(Image.open(lookup_path).convert("RGB")))
    vis = np.array(Image.open(visual_path).convert("RGB")).astype(np.int64)
    water = (key == 0) & ((vis[:, :, 0] - vis[:, :, 2]) < SEA_RB_MAX)
    return key, water


def split_seas(water: np.ndarray):
    """{sea id -> bool mask}; raises when a line leaks (a seed's fill holds
    another sea's seed)."""
    h, w = water.shape
    img = Image.fromarray(np.where(water, 255, 0).astype(np.uint8), mode="L")
    draw = ImageDraw.Draw(img)
    for (x0, y0, x1, y1) in LINES.values():
        draw.line([(x0, y0), (x1, y1)], fill=0, width=LINE_WIDTH)
    for i, (sid, _name, seed, _plate) in enumerate(SEAS, start=1):
        if img.getpixel(seed) != 255:
            got = img.getpixel(seed)
            raise SystemExit(f"{sid}'s seed {seed} is not open water (it reads {got}: "
                             f"already filled by sea {got} = a leak, or land)")
        ImageDraw.floodfill(img, seed, i, thresh=0)
    filled = np.array(img)
    masks = {sid: filled == i for i, (sid, *_r) in enumerate(SEAS, start=1)}
    return masks


def _shift(mask: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """`mask` moved by (dy, dx), never wrapping round the canvas's edge (a
    roll would hand Lapland the Mediterranean off the bottom edge)."""
    h, w = mask.shape
    out = np.zeros_like(mask)
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = mask[ys, xs]
    return out


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy * dy + dx * dx > r * r:
                continue
            out |= _shift(mask, dy, dx)
    return out


def province_seas(key: np.ndarray, masks: dict, regions: dict) -> Dict[str, List[str]]:
    near = {sid: _dilate(m, TOUCH_R) for sid, m in masks.items()}
    out: Dict[str, List[str]] = {}
    for rid, r in regions.items():
        if not r.get("is_coastal"):
            continue
        c = r["lookup_color"]
        mine = key == ((c[0] << 16) | (c[1] << 8) | c[2])
        seas = [sid for sid, *_r in SEAS if int((mine & near[sid]).sum()) >= MIN_CONTACT_PX]
        out[rid] = list(OVERRIDES.get(r.get("name"), seas))
    return out


def strait_point(key: np.ndarray, regions: dict, a: str, b: str) -> List[int]:
    """The middle of the narrowest gap between two provinces' pixels."""
    def mask(name):
        r = next(v for v in regions.values() if v["name"] == name)
        c = r["lookup_color"]
        return key == ((c[0] << 16) | (c[1] << 8) | c[2])
    ma, mb = mask(a), mask(b)
    # shore pixels only (a pixel with a non-province neighbour)
    def edge(m):
        inner = m & _shift(m, 1, 0) & _shift(m, -1, 0) & _shift(m, 0, 1) & _shift(m, 0, -1)
        ys, xs = np.nonzero(m & ~inner)
        return np.stack([xs, ys], axis=1)
    ea, eb = edge(ma), edge(mb)
    best = (1e18, None, None)
    for i in range(0, len(ea), 512):
        chunk = ea[i:i + 512]
        d = ((chunk[:, None, :] - eb[None, :, :]) ** 2).sum(axis=2)
        j = int(np.argmin(d))
        ia, ib = divmod(j, d.shape[1])
        if d[ia, ib] < best[0]:
            best = (float(d[ia, ib]), chunk[ia], eb[ib])
    pa, pb = best[1], best[2]
    return [int(round((pa[0] + pb[0]) / 2)), int(round((pa[1] + pb[1]) / 2))]


def spread_points(mask: np.ndarray, chosen, k: int = SPREAD_MAX) -> List[List[int]]:
    """Row FUN, FUN-5 (FUN5-19): up to `k` more plate points on the sea's
    open water, each the farthest from every point already chosen (the
    hand-picked ones first), so that whatever part of a sea a view leaves
    clear of the panels holds a point. At 1600 x 900, zoomed out, the desk
    card covered every hand-picked point of the Baltic. A point's cell and
    the ring of SPREAD_MARGIN cells around it are wholly this sea's water."""
    h, w = mask.shape
    c = SPREAD_CELL
    hh, ww = h // c, w // c
    full = mask[:hh * c, :ww * c].reshape(hh, c, ww, c).all(axis=(1, 3))
    deep = full.copy()
    for dy in range(-SPREAD_MARGIN, SPREAD_MARGIN + 1):
        for dx in range(-SPREAD_MARGIN, SPREAD_MARGIN + 1):
            deep &= _shift(full, dy, dx)
    ys, xs = np.nonzero(deep)
    if not len(xs):
        return []
    cand = np.stack([xs * c + c // 2, ys * c + c // 2], axis=1).astype(np.int64)
    pts = np.array([list(p) for p in chosen], dtype=np.int64).reshape(-1, 2)
    best = ((cand[:, None, :] - pts[None, :, :]) ** 2).sum(axis=2).min(axis=1)
    out: List[List[int]] = []
    for _ in range(k):
        i = int(np.argmax(best))
        if best[i] < SPREAD_MIN_GAP ** 2:
            break
        p = cand[i]
        out.append([int(p[0]), int(p[1])])
        best = np.minimum(best, ((cand - p) ** 2).sum(axis=1))
    return out


def derive(registry: dict, lookup_path=LOOKUP, visual_path=VISUAL) -> dict:
    key, water = load_art(lookup_path, visual_path)
    masks = split_seas(water)
    regions = registry["regions"]
    by_name = {v["name"]: k for k, v in regions.items()}
    seas = [{"id": sid, "name": name, "seed": list(seed), "plate": list(plates[0]),
             "plates": [list(p) for p in plates] + spread_points(masks[sid], plates),
             "area_px": int(masks[sid].sum())}
            for sid, name, seed, plates in SEAS]
    for s in seas:
        for x, y in s["plates"]:
            if not masks[s["id"]][y, x]:
                raise SystemExit(f"{s['id']}'s plate point {[x, y]} is not on its own water")
    straits = []
    for name, a, b, sea in STRAITS:
        straits.append({"name": name, "between": [by_name[a], by_name[b]], "sea": sea,
                        "icon": strait_point(key, regions, a, b)})
    return {"seas": seas, "province_seas": province_seas(key, masks, regions),
            "straits": straits, "_masks": masks}


def problems(registry: dict, derived: dict, scenario: dict = None) -> List[str]:
    bad = []
    regions = registry["regions"]
    ps = derived["province_seas"]
    for rid, seas in ps.items():
        if not seas:
            bad.append(f"{regions[rid]['name']} is coastal but touches no sea")
    for a, b in registry.get("sea_links", []):
        ra, rb = f"Region_{int(a):03d}", f"Region_{int(b):03d}"
        common = set(ps.get(ra, [])) & set(ps.get(rb, []))
        if len(common) != 1:
            bad.append(f"voyage {regions[ra]['name']} - {regions[rb]['name']} shares seas {sorted(common)}")
    strait_pairs = {frozenset(s["between"]) for s in derived["straits"]}
    for s in derived["straits"]:
        a, b = s["between"]
        if b not in regions[a].get("adjacent", []):
            bad.append(f"{s['name']}: {regions[a]['name']} - {regions[b]['name']} is not a land link")
        for end in (a, b):
            if s["sea"] not in ps.get(end, []):
                bad.append(f"{s['name']}: {regions[end]['name']} does not touch {s['sea']}")
    for a, b in registry.get("sea_links", []):
        if frozenset((f"Region_{int(a):03d}", f"Region_{int(b):03d}")) in strait_pairs:
            bad.append(f"sea link {a}-{b} is also a strait")
    # every mooring (a port anchor) and every authored yard lies on a sea
    for rid, r in regions.items():
        if r.get("port_anchor") and not ps.get(rid):
            bad.append(f"{r['name']} has a port anchor but no sea")
    by_name = {v["name"]: k for k, v in regions.items()}
    for nation, block in (scenario or {}).get("navies", {}).items():
        for yard in (block.get("dockyards") or []):
            if not ps.get(by_name.get(yard, ""), []):
                bad.append(f"{nation}'s yard {yard} lies on no sea")
    return bad


def write(registry: dict, derived: dict) -> dict:
    for k in ("seas", "province_seas", "straits"):
        registry[k] = derived[k]
    return registry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--preview", default=None)
    ap.add_argument("--lookup", default=str(LOOKUP))
    ap.add_argument("--visual", default=str(VISUAL))
    ap.add_argument("--registry", default=str(REGISTRY))
    ap.add_argument("--out-registry", default=None)
    ap.add_argument("--scenario", default=str(SCENARIO))
    args = ap.parse_args(argv)
    reg_path = pathlib.Path(args.registry)
    registry = json.loads(reg_path.read_text(encoding="utf-8"))
    derived = derive(registry, args.lookup, args.visual)
    masks = derived.pop("_masks")
    for s in derived["seas"]:
        print(f"{s['id']:14s} {s['area_px']:>9,d} px  plate {s['plate']}")
    for s in derived["straits"]:
        print(f"{s['name']:26s} {s['sea']:14s} icon {s['icon']}")
    scenario = json.loads(pathlib.Path(args.scenario).read_text(encoding="utf-8"))
    bad = problems(registry, derived, scenario)
    if args.preview:
        vis = np.array(Image.open(args.visual).convert("RGB"))
        tint = {"atlantic": (40, 90, 200), "baltic": (40, 180, 160),
                "mediterranean": (200, 80, 60), "black_sea": (110, 40, 140)}
        out = vis.copy()
        for sid, m in masks.items():
            out[m] = (0.5 * out[m] + 0.5 * np.array(tint[sid])).astype(np.uint8)
        img = Image.fromarray(out)
        d = ImageDraw.Draw(img)
        for (x0, y0, x1, y1) in LINES.values():
            d.line([(x0, y0), (x1, y1)], fill=(255, 255, 0), width=LINE_WIDTH)
        for s in derived["straits"]:
            x, y = s["icon"]
            d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(255, 255, 255), width=2)
        img.save(args.preview)
    if args.check:
        current = {k: registry.get(k) for k in ("seas", "province_seas", "straits")}
        for k in current:
            if current[k] != derived[k]:
                bad.append(f"the registry's {k} differs from what the art derives (run --write)")
        for b in bad:
            print("FAIL", b)
        print("ok" if not bad else f"{len(bad)} failed")
        return 1 if bad else 0
    if args.write:
        for b in bad:
            print("FAIL", b)
        if bad:
            return 1
        out = pathlib.Path(args.out_registry or args.registry)
        out.write_text(json.dumps(write(registry, derived), indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
        print("wrote", out)
    else:
        for b in bad:
            print("WARN", b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
