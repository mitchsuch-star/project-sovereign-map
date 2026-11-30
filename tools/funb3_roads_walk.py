"""Row FUN, Session FUN-B3 — "the roads onto the field": the walk of record.

Four real conversations had with the game through the real `/command` and
`/battle_hand` — FUN-B3's rules UP — and then played in the real battle window
by pressing the panel's own buttons (`tools/funb2_hand_walk.py`'s road and
probe; its claims read a battle with roads in it as they read one without):

  roads    the 1805 opening as the map has it: Ney on Mack from the Rhineland,
           the corps coming onto the field by their roads and in their hours;
           fought to the end with "Go on" at each stop.
  seat     the same card with Davout — who comes up behind Ney's line — sent to
           the centre; the corps whose roads decide their places stay; then
           left to Ney.
  behind   Davout stands at Munich, BEHIND Mack as Ney comes from the
           Rhineland, and every march arrives: he comes up behind Mack's line,
           and Mack's road back is closed.
  horse    the horse's rule (the user's word, November 29, 2026): every march
           arrives early, Murat's horse is loosed at the first stop it is
           offered, and it charges when the men before it waver — the charge
           seen and said in its hour.

What the claims read (on top of FUN-B2's, which hold for these battles too):
the card's closed places are closed and say the game's own reason; a corps
still on the road is not drawn, and waits at its edge with its hour; it is not
seen before its hour; a corps behind the enemy stands behind his line; no mark
lies over a name, a standing block or another mark; a mark no longer waits for
a corps that has come.

FOR PICTURES walk in a window at a slower clock (`--windowed --time-scale 1.5`):
at six or eight times the clock a 5120x1440 picture takes longer to save than
an hour to play, and hours go unpictured (FUNB3-46). The claims hold headless
at any clock.

    .venv/Scripts/python.exe tools/funb3_roads_walk.py --stage <dir>
    .venv/Scripts/python.exe tools/funb3_roads_walk.py --walk <dir> --out <out dir>
        [--windowed] [--time-scale 1.5] [--size 1600x900] [--scale 1.0] [--only shot,shot]

The window is parked off the desktop (`--position 5200,20`); nothing is typed
or clicked on the user's screen, and no port is opened (the game is the app,
in-process).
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

GODOT_DEFAULT = H.GODOT_DEFAULT


# ── the conversations ───────────────────────────────────────────────────────

def _scene_roads(talk) -> str:
    talk.fight()
    talk.to_the_end()
    return "the opening as the map has it: every hour watched, no word given"


def _scene_seat(talk) -> str:
    talk.seat("Davout", "centre")
    talk.leave()
    return "Davout, who comes up behind the line, sent to the centre; then left to the lead"


def _scene_behind(talk) -> str:
    talk.fight()
    talk.to_the_end()
    return "Davout comes up behind Mack's line from Munich: Mack's road back is closed"


def _scene_horse(talk) -> str:
    """The horse's rule (the user's word, November 29, 2026): Murat's horse,
    held back, is loosed at the first stop it is offered — where Mack's men are
    shaken if they are anywhere; before a steady line it charges as soon as
    they waver. The button says which, before it is pressed."""
    talk.fight()
    loosed = False
    for _ in range(4):
        if not talk.waits():
            break
        offers = [o for o in talk.block.get("offer", []) if o["word"] == "horse" and o["ok"]]
        ripe = [o for o in offers if "may break at once" in o["does"]]
        if (ripe or offers) and not loosed:
            talk.word("horse", (ripe or offers)[0]["part"])      # where his men are shaken, if anywhere
            loosed = True
        talk.go_on()
    return ("Murat's horse loosed at the first stop it can be: it charges when the men before it waver, and "
            "the charge is seen and said")


SCENES = {"roads": _scene_roads, "seat": _scene_seat, "behind": _scene_behind, "horse": _scene_horse}


def _final(talk) -> dict:
    tableau = talk.last.get("battle_diorama") or {}
    return tableau.get("battlefield") or {}


def _roads_of(talk) -> dict:
    return {row["name"]: row.get("road", "") for row in
            ((_final(talk).get("sides") or {}).get("attacker") or {}).get("corps") or []}


def _wanted_roads(talk) -> bool:
    roads = _roads_of(talk)
    return (len([r for r in roads.values() if r]) >= 3
            and any(r in ("left", "right") for r in roads.values())
            and "own" in roads.values())


def _wanted_behind(talk) -> bool:
    record = _final(talk)
    return (_roads_of(talk).get("Davout") == "behind"
            and any(hour.get("rear") for hour in record.get("timeline") or []))


def _wanted_horse(talk) -> bool:
    """The horse was loosed by the player's own word, and its charge was made
    and broke men (the hour's line is then the charge's)."""
    said = [step for step in talk.steps
            if ((step.get("request") or {}).get("word") or {}).get("word") == "horse"]
    return bool(said) and any(
        e.get("t") == "charge" and e.get("side") == "attacker" and e.get("corps") == "Murat"
        for hour in _final(talk).get("timeline") or [] for e in hour.get("events") or [])


WANTED = {"roads": _wanted_roads, "seat": _wanted_roads, "behind": _wanted_behind, "horse": _wanted_horse}


def _davout_behind_mack(M):
    """The board before the order: Davout at Munich, and every march arrives
    on the same good march (so the scene does not hang on a roll). Returns what
    puts the game's own rolls back."""
    from backend.commands.combat_executor import CombatExecutor
    M.world.get_marshal("Davout").location = "Munich"
    kept = (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold)
    CombatExecutor._calculate_arrival_score = lambda self, corps, lead, world, rng=None: 88
    CombatExecutor._arrival_threshold = lambda self, *args, **kwargs: 65

    def undo():
        CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold = kept
    return undo


def _the_horse_is_up(M):
    """The board before the order: every march arrives on a good march, so
    Murat's horse stands held back by the first stop. (Mack's men are left as
    the game has them: with their morale lowered his army gave way before the
    first stop, and there was no stop to loose the horse at.)"""
    from backend.commands.combat_executor import CombatExecutor
    kept = (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold)
    CombatExecutor._calculate_arrival_score = lambda self, corps, lead, world, rng=None: 88
    CombatExecutor._arrival_threshold = lambda self, *args, **kwargs: 65

    def undo():
        CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold = kept
    return undo


PREPARE = {"behind": _davout_behind_mack, "horse": _the_horse_is_up}


def stage(out_dir: pathlib.Path, names=None) -> dict:
    """The four conversations, FUN-B3's rules up."""
    return H.stage(out_dir, list(names or SCENES), roads=True, scenes=SCENES, wanted=WANTED,
                   prepare=PREPARE)


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes): three shapes of window — 1600x900,
# the player's (5120x1440, the interface at 1.8: the panel stands beside the
# field) and a small one (1600x900 at 200 %)
WALK = (
    ("roads__full", "roads", {}),
    ("roads__text_130", "roads", {"text_size": 1.3, "skip_rounds": True}),
    ("seat__card", "seat", {}),
    ("behind__full", "behind", {}),
    ("roads__wide", "roads", {"window": [5120, 1440], "scale": 1.8}),
    ("behind__wide", "behind", {"window": [5120, 1440], "scale": 1.8}),
    ("roads__small", "roads", {"window": [1600, 900], "scale": 2.0}),
    ("behind__small", "behind", {"window": [1600, 900], "scale": 2.0, "skip_rounds": True}),
    ("horse__full", "horse", {}),
    ("horse__wide", "horse", {"window": [5120, 1440], "scale": 1.8}),
)


def walk(stage_dir: pathlib.Path, out_dir: pathlib.Path, windowed=False, size="1600x900",
         scale=1.0, time_scale=6.0, only=()) -> dict:
    return H.walk(stage_dir, out_dir, windowed=windowed, size=size, scale=scale,
                  time_scale=time_scale, only=only, shots=WALK)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="")
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--walk", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--size", default="1600x900")
    ap.add_argument("--scale", type=float, default=1.0)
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
                    size=args.size, scale=args.scale, time_scale=args.time_scale,
                    only=tuple(s for s in args.only.split(",") if s))
        record = done["record"]
        print(f"{len(record['shots'])} shots | engine exit {record['exit']} | script errors "
              f"{len(record['script_errors'])} | shots with a claim that fails: {len(record['failed'])}")
        for shot, misses in record["failed"].items():
            for miss in misses[:14]:
                print(f"   {shot}: {miss}")
        for line in record["script_errors"][:8]:
            print("  ", line)
        print("stances compared:", record["stances_compared"], "| frames:", record["frames"])
        return 0 if not record["failed"] and not record["script_errors"] and record["exit"] == 0 else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
