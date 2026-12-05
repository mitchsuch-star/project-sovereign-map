"""Row FUN, Session FUN-B4 — "the hand on the defence": the walk of record.

Real conversations had with the game through the real `/command` ("end turn")
and `/battle_hand` — every rule of the field up, FUN-B4's among them — and then
played in the real battle window by pressing the panel's own buttons
(`tools/funb2_hand_walk.py`'s road and probe, whose claims read a defence as
they read an attack: the player's side, his own left and right, no break-off).

The board: the 1805 campaign on the default seed after its first turn (left to
the marshals), Bernadotte drawn back to Lorraine — so that as turn 2 turns ONE
pitched battle of France's comes: Archduke Charles falls on Massena and Teulie
at Milan. (With Bernadotte in Franconia a second card follows the first in the
same turn — read on the server by `tests/test_funb4_the_hand_on_the_defence.py`;
the real-game walks of `tests/test_dd_b_the_client_hands.py` leave such a card to
its marshal without reading it, and this walk's probe plays one battle a
conversation.)

  defence  fought: at the first stop a word to a wing of his where one can be
           given, then on to the end.
  plan     the card with a plan set in his own frame (the weight on his left —
           the field's right), then left to Massena.
  leave    left to Massena from the card: the whole day in one press.
  keys     the keyboard: Enter fights, digits give a word to a wing, Enter
           goes on.

FOR PICTURES walk in a window at a slower clock (`--windowed --time-scale 1.5`).
The claims hold headless at any clock.

    .venv/Scripts/python.exe tools/funb4_defence_walk.py --stage <dir>
    .venv/Scripts/python.exe tools/funb4_defence_walk.py --walk <dir> --out <out dir>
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
ORDER = "end turn"
SEEDS = ("historical",)


# ── the conversations ───────────────────────────────────────────────────────

def _scene_defence(talk) -> str:
    talk.fight()
    said = []
    for wanted in (("hold", "back", "reserve"), ()):
        if not talk.waits():
            break
        pick = talk.first(*wanted) if wanted else None
        if pick:
            talk.word(*pick)
            said.append(pick)
        talk.go_on()
    talk.to_the_end()
    talk.words = said
    return f"the defence fought: {len(said)} word(s) given at the first stop: {said}"


def _scene_plan(talk) -> str:
    talk.plan("right", "attack")                   # his own left: the field's right
    talk.leave()
    return "a plan set in his own frame (the weight on his left: the field's right), then left to Massena"


def _scene_leave(talk) -> str:
    talk.leave()
    return "left to Massena from the card: the whole day in one press"


def _scene_keys(talk) -> str:
    talk.fight(by="keys")
    pick = talk.first("hold", "back")
    if pick:
        talk.word(pick[0], pick[1], by="keys")
    talk.go_on(by="keys")
    talk.to_the_end()
    talk.words = [pick] if pick else []
    return f"the keyboard: Enter fights, digits give {pick}, Enter goes on"


SCENES = {"defence": _scene_defence, "plan": _scene_plan, "leave": _scene_leave, "keys": _scene_keys}


def _defends(talk) -> bool:
    block = next((s["answer"].get("battle_hand") for s in talk.steps if s["answer"].get("battle_hand")), {})
    return (block.get("player_side") == "defender" and block.get("in_turn") is True
            and len(block.get("corps") or []) >= 2)


WANTED = {
    "defence": lambda talk: _defends(talk) and len(getattr(talk, "words", [])) >= 1
    and {1, 2} <= set(H._stops_seen(talk)),
    "plan": _defends,
    "leave": _defends,
    # (the review: a staging where no word could be given at the first stop pressed
    # no digit, and the keys' claims then read nothing of his own wing's number)
    "keys": lambda talk: _defends(talk) and {1} <= set(H._stops_seen(talk))
    and len(getattr(talk, "words", [])) == 1,
}


def _turn_two_at_milan(M):
    """The board before End Turn: turn 1 left to the marshals (the seam down,
    which is the turn every card left to its marshal gives — rule 1(b)), and
    Bernadotte drawn back to Lorraine, so that ONE battle of France's comes in
    turn 2: Charles on Massena and Teulie at Milan."""
    from backend.game_logic import battle_field as bf
    kept = bf.the_hand_reaches_the_turn
    bf.the_hand_reaches_the_turn = lambda: False
    try:
        with H._quiet():
            M.executor.execute({"success": True, "command": {"action": "end_turn"}}, M.game_state)
    finally:
        bf.the_hand_reaches_the_turn = kept
    M.world.get_marshal("Bernadotte").location = "Lorraine"
    import random
    random.seed(1805)
    return None


PREPARE = {name: _turn_two_at_milan for name in SCENES}


def stage(out_dir: pathlib.Path, names=None) -> dict:
    """The conversations, every rule of the field up."""
    return H.stage(out_dir, list(names or SCENES), roads=True, scenes=SCENES, wanted=WANTED,
                   prepare=PREPARE, order=ORDER, seeds=SEEDS)


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes): three shapes of window — 1600x900,
# the player's (5120x1440, the interface at 1.8: the panel stands beside the
# field) and a small one (1600x900 at 200 %)
WALK = (
    ("defence__full", "defence", {}),
    ("defence__text_130", "defence", {"text_size": 1.3, "skip_rounds": True}),
    ("defence__wide", "defence", {"window": [5120, 1440], "scale": 1.8}),
    ("defence__small", "defence", {"window": [1600, 900], "scale": 2.0}),
    ("plan__card", "plan", {}),
    ("leave__full", "leave", {}),
    ("keys__full", "keys", {"skip_rounds": True}),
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
