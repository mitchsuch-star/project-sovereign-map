"""Row FUN, Session FUN-B6 — the walk of record for what FUN-B6 left on the card
(December 7, 2026; `docs/SYSTEMS_REFERENCE.md` §248).

Real conversations had with the game through the real `/command` and
`/battle_hand`, the game AS IT SHIPS — every rule of the field up, FUN-B6's
share among them, each great power's gun corps on the map as a campaign of 1805
begins — then played in the real battle window by pressing the panel's own
buttons (`tools/funb5_guns_walk.py` and `tools/funb2_hand_walk.py`: every claim
of FUN-B2's to FUN-B5's walks is read on these battles too):

  cover    "Ney, attack Smola" on the 1805 opening: Smola's gun corps stands
           behind Mack's line, so the attack falls on Mack (FUN-B5 COVER). The
           card says so first, in the battle's own sentence — "Smola's guns
           stand behind Mack's line: the attack falls on Mack." — and speaks of
           Mack's line and men (FUN-B6, the sibling sweep). Marmont kept next
           door; the day watched to its end.
  twoguns  "Ney, attack Mack" with a second French gun corps commissioned from
           the bench (Senarmont, 24 guns — any player may raise him) standing in
           Lorraine beside Marmont: both kept next door, both firing in from the
           same side. Each "From next door" says its own share (FUN-B6 SHARE:
           Marmont about half as much as guns on the field, Senarmont about an
           eighth, "since Marmont's guns already fire in from that side"), and
           on the field both are drawn at that edge, named, apart.

What the claims read, on top of FUN-B2's and FUN-B5's — off the engine's own
record of what the window showed, never a picture:

  the cover   every card of the cover battle carries the line, first of the
              staff's lines, whole (never cut) where the window is not small.
  the share   the two buttons say each its own share, as the game sent them.
  apart       two gun corps next door at one edge are drawn apart in every hour:
              neither lies over the other.
  one face    a card stands as it stood at its first face (FUNB6-17: the panel
              asks the same room at every face of the same card) — FUN-B2's
              "the panel changed its place or size" reads it too.

The window is parked off the desktop; nothing is typed or clicked on the
user's screen, and no port is opened (the game is the app, in-process). Run
from the suite (`tests/test_funb6_the_card_on_screen.py`) or by hand:

    .venv/Scripts/python.exe tools/funb6_card_walk.py --stage <dir>
    .venv/Scripts/python.exe tools/funb6_card_walk.py --walk <dir> --out <out dir> [--only shot,shot]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import funb2_hand_walk as H  # noqa: E402
import funb5_guns_walk as G  # noqa: E402

GODOT_DEFAULT = H.GODOT_DEFAULT
COVER_LINE = "Smola's guns stand behind Mack's line: the attack falls on Mack."
WARNED = H.WARNED          # the word in front of each of the staff's warnings
SHARE_FIRST = ("Senarmont's guns, firing in from the same side, frighten about an eighth as much as guns "
               "on the field.")
SHARE_SECOND = ("about an eighth as much as guns on the field, since Marmont's guns already fire in from "
                "that side")


# ── the conversations ───────────────────────────────────────────────────────

def _scene_cover(talk) -> str:
    talk.guns("Marmont", "edge")
    talk.fight()
    talk.to_the_end()
    return "Ney sent at Smola's guns: the attack falls on Mack's line; Marmont kept next door; every hour watched"


def _scene_twoguns(talk) -> str:
    talk.guns("Marmont", "edge")
    talk.guns("Senarmont", "edge")
    talk.fight()
    talk.to_the_end()
    return "Marmont's and Senarmont's guns both kept next door, firing in from the same side; every hour watched"


SCENES = {"cover": _scene_cover, "twoguns": _scene_twoguns}


def _edge_names(record: dict) -> list:
    return [str(g.get("corps") or "") for g in (record.get("guns") or {}).get("edge") or []]


def _wanted_cover(talk) -> bool:
    card = G._first_card(talk)
    record = G._final(talk)
    return ((card.get("warnings") or [""])[0] == COVER_LINE and card.get("enemy") == "Smola"
            and ((record.get("sides") or {}).get("defender") or {}).get("lead") == "Mack"
            and "Marmont" in _edge_names(record))


def _wanted_twoguns(talk) -> bool:
    card = G._first_card(talk)
    record = G._final(talk)
    return (bool(G._gun_row(card, "Marmont")) and bool(G._gun_row(card, "Senarmont"))
            and {"Marmont", "Senarmont"} <= set(_edge_names(record)))


WANTED = {"cover": _wanted_cover, "twoguns": _wanted_twoguns}


def _senarmont_beside_marmont(M):
    """The board before the order: Senarmont commissioned from France's bench
    (the game's own commission, its price paid from a purse topped up for it)
    and standing in Lorraine beside Marmont; every march answers on the same
    good roll, so the scene does not hang on one. Returns what puts the game's
    own rolls back."""
    from backend.commands.combat_executor import CombatExecutor
    from backend.game_logic.recruitment import commission_marshal, find_candidate
    world = M.world
    candidate = find_candidate(world, "France", "Senarmont")
    if candidate is None:
        raise RuntimeError("Senarmont is not on France's bench")
    world.nation_gold["France"] = int(world.nation_gold.get("France", 0)) + int(candidate.get("cost", 0))
    commission_marshal(world, "France", candidate)
    world.get_marshal("Senarmont").location = "Lorraine"
    kept = (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold)
    CombatExecutor._calculate_arrival_score = lambda self, corps, lead, world, rng=None: 88
    CombatExecutor._arrival_threshold = lambda self, *args, **kwargs: 65

    def undo():
        CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold = kept
    return undo


PREPARE = {"twoguns": _senarmont_beside_marmont}
ORDERS = {"cover": "Ney, attack Smola"}


def stage(out_dir: pathlib.Path, names=None) -> dict:
    """The conversations — the game as it ships: every rule of the field up,
    FUN-B6's share among them, the gun corps on the map."""
    names = list(names or SCENES)
    manifest = {}
    for order in sorted({ORDERS.get(name, H.ORDER) for name in names}):
        batch = [name for name in names if ORDERS.get(name, H.ORDER) == order]
        manifest.update(H.stage(out_dir, batch, roads=True, scenes=SCENES, wanted=WANTED, prepare=PREPARE,
                                order=order, seeds=G.SEEDS, gun_corps=True, share=True))
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes). With no text size given a job takes
# the game's own default (115 %, the player's): "his" is his window and
# interface (5120x1440 at 1.8), "full" 1600x900, "small" 1600x900 at 200 %.
WALK = (
    ("cover__full", "cover", {}),
    ("cover__his", "cover", {"window": [5120, 1440], "scale": 1.8}),
    ("cover__small", "cover", {"window": [1600, 900], "scale": 2.0, "skip_rounds": True}),
    ("cover__text_130", "cover", {"text_size": 1.3, "skip_rounds": True}),
    ("twoguns__full", "twoguns", {}),
    ("twoguns__his", "twoguns", {"window": [5120, 1440], "scale": 1.8}),
    ("twoguns__small", "twoguns", {"window": [1600, 900], "scale": 2.0, "skip_rounds": True}),
    ("twoguns__text_130", "twoguns", {"text_size": 1.3, "skip_rounds": True}),
)


def _cards(record: dict) -> list:
    return [r for r in record.get("rests") or [] if (r.get("panel") or {}).get("state") == "card"]


def _overlap(a, b) -> bool:
    return (a[0] < b[0] + b[2] - 0.5 and b[0] < a[0] + a[2] - 0.5
            and a[1] < b[1] + b[3] - 0.5 and b[1] < a[1] + a[3] - 0.5)


def card_claims(job: dict, record: dict) -> list:
    out: list = []
    if record.get("error"):
        return out
    cards = _cards(record)
    if not cards:
        return ["no card stood on screen"]
    small = job["id"].endswith("__small")
    # one face: the same card asks the same room at every face (FUNB6-17)
    wants = {tuple(round(float(v)) for v in (rest.get("panel_wants") or [])) for rest in cards}
    closes = {bool((rest.get("panel") or {}).get("close")) for rest in cards}
    if len(wants) > 1 or len(closes) > 1:
        out.append(f"the card asked a different room at another face: wants {sorted(wants)}, close {closes}")
    if job["scene"] == "cover":
        for rest in cards:
            panel = rest["panel"]
            warned = [line for line in panel.get("lines") or [] if str(line).startswith(WARNED)]
            if not warned or warned[0] != WARNED + COVER_LINE:
                out.append(f"the card does not say first who the attack falls on: {warned[:2]}")
            elif not small and (WARNED + COVER_LINE) in (panel.get("clipped") or []):
                out.append("the line on who the attack falls on is cut off")
    if job["scene"] == "twoguns":
        says = {}
        for rest in cards:
            for button in (rest.get("panel") or {}).get("buttons") or []:
                name, _bar, spot = str(button.get("guns") or "").partition("|")   # (the card's own mark)
                if name and spot == "edge":
                    says[name] = str(button.get("says") or "")
        if not says.get("Marmont", "").endswith(SHARE_FIRST):
            out.append(f"Marmont's From next door does not name the guns behind his: {says.get('Marmont')!r}")
        if SHARE_SECOND not in says.get("Senarmont", ""):
            out.append(f"Senarmont's From next door does not say his own share: {says.get('Senarmont')!r}")
        for played in record.get("hours") or []:
            drawn = ((played.get("mid") or {}).get("guns") or {}).get("edge") or {}
            units = [(gid, unit) for gid, unit in drawn.items() if unit.get("shown")]
            for i, (gid, unit) in enumerate(units):
                for other_id, other in units[i + 1:]:
                    if _overlap(unit["rect"], other["rect"]):
                        out.append(f"hour {played.get('hour')}: two gun corps next door are drawn one over "
                                   f"the other ({gid} {unit['rect']}, {other_id} {other['rect']})")
    return out


def walk(stage_dir: pathlib.Path, out_dir: pathlib.Path, windowed=False, size="1600x900",
         scale=1.0, time_scale=6.0, only=()) -> dict:
    done = H.walk(stage_dir, out_dir, windowed=windowed, size=size, scale=scale,
                  time_scale=time_scale, only=only, shots=WALK)
    for job in done["jobs"]:
        record = done["got"]["results"].get(job["id"])
        if record is None:
            continue
        misses = G.gun_claims(job, record) + card_claims(job, record)
        if misses:
            done["failed"].setdefault(job["id"], []).extend(misses)
    done["record"]["failed"] = done["failed"]
    (out_dir / "walk_record.json").write_text(json.dumps(done["record"], indent=1), encoding="utf-8")
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="")
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--walk", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--time-scale", type=float, default=6.0)
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.stage:
        manifest = stage(pathlib.Path(args.stage), [n for n in args.scenes.split(",") if n])
        print(json.dumps(manifest, indent=1, ensure_ascii=False))
        return 0 if all("error" not in row for row in manifest.values()) else 1
    if args.walk:
        done = walk(pathlib.Path(args.walk), pathlib.Path(args.out), windowed=args.windowed,
                    time_scale=args.time_scale, only=tuple(s for s in args.only.split(",") if s))
        record = done["record"]
        print(f"{len(record['shots'])} shots | engine exit {record['exit']} | script errors "
              f"{len(record['script_errors'])} | shots with a claim that fails: {len(record['failed'])}")
        for shot, misses in record["failed"].items():
            for miss in misses[:16]:
                print(f"   {shot}: {miss}")
        for line in record["script_errors"][:10]:
            print("  ", line)
        return 0 if not record["failed"] and record["exit"] == 0 else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
