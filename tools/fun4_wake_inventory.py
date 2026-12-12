"""Row FUN, Session FUN-4 — the wake's inventory, re-read (December 8, 2026).

`backend/game_logic/wake.py` names, of the game's systems, the ones that put a
line on a surface the player sees every turn without asking (the top bar's
chips, the strip, the notice rail) before they touch France. This tool reads
that inventory again on a hands-off campaign: the 1805 boot and ten End Turns on
one seed, every battle card left to its marshal, nothing else answered.

For each turn and each system it prints:
  touch   what the system's predicate reads ("" = it has not touched France)
  lines   the every-turn surfaces that carry its lines, as the server sends
          them (before the client hides a sleeping system's): `chip:admiralty`
          (the naval overlay's player summary is active), `chip:threat` (the
          displayed threat is 30 or more — the top bar shows it from 30),
          `notice:<type>` (a rail notice of the system's types), `strip:<n>`
          (n rows of the strip of what is coming)
  state   asleep / awake (the store), and WOKE on the turn its line was said
A row "asleep" with lines is a line FUN-4 holds back until the system wakes.

Usage:  .venv/Scripts/python.exe tools/fun4_wake_inventory.py [--seed historical] [--turns 10]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.pop("SOVEREIGN_SCENARIO", None)
os.environ["LLM_MODE"] = "mock"      # a measure never calls the paid parser

SCENARIO = REPO / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"


def _surfaces(world, reply, system):
    from backend.game_logic import coalition, naval, wake
    spec = wake.SYSTEMS[system]
    out = []
    if "admiralty" in spec["chips"]:
        summary = (naval.map_naval_overlay(world) or {}).get("player_summary") or {}
        if summary.get("active"):
            out.append("chip:admiralty")
    if "threat" in spec["chips"] and int(coalition.displayed_threat(world)) >= 30:
        out.append("chip:threat")
    types = {str(n.get("type") or "") for n in (reply or {}).get("notifications") or [] if isinstance(n, dict)}
    out += [f"notice:{t}" for t in spec["notices"] if t in types]
    strip = [r for r in (reply or {}).get("coming") or [] if r.get("system") in spec["strip"]]
    if strip:
        out.append(f"strip:{len(strip)}")
    return out


def _row(world, reply, turn_label, woke):
    from backend.game_logic import wake
    asleep = set(wake.asleep(world))
    lines = []
    for system in wake.ORDER:
        touch = wake._test(world, system, int(world.current_turn) - 1)
        state = "WOKE" if system in woke else ("asleep" if system in asleep else "awake")
        surfaces = _surfaces(world, reply, system)
        lines.append(f"| {turn_label} | {system} | {touch or '—'} | {', '.join(surfaces) or '—'} | {state} |")
    return lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="historical")
    ap.add_argument("--turns", type=int, default=10)
    args = ap.parse_args()
    from fastapi.testclient import TestClient

    with contextlib.redirect_stdout(io.StringIO()):      # the server's banner is not the table
        import backend.main as M
        from backend.commands.parser import CommandParser
        from backend.models.world_state import WorldState
        world = WorldState.from_scenario(str(SCENARIO), seed=args.seed)
    M.world = world
    M.game_state["world"] = world
    M.parser = CommandParser(use_real_llm=False)
    client = TestClient(M.app)
    out = [f"# FUN-4 wake inventory — seed {args.seed}, {args.turns} turns", "",
           "| turn | system | touch | lines on every-turn surfaces | state |", "|---|---|---|---|---|"]
    with contextlib.redirect_stdout(io.StringIO()):
        reply = client.get("/test").json()
    out += _row(world, reply, "boot", set())
    for _ in range(args.turns):
        with contextlib.redirect_stdout(io.StringIO()):
            reply = client.post("/command", json={"command": "end turn"}).json()
            hops = 0
            while isinstance(reply, dict) and reply.get("battle_hand") and hops < 20:
                answer = {"action": "leave"}
                if reply["battle_hand"].get("battle_id"):
                    answer["battle_id"] = reply["battle_hand"]["battle_id"]
                reply = client.post("/battle_hand", json=answer).json()
                hops += 1
        head = reply.get("turn_head") or {}
        woke = {str(r.get("system") or "") for r in (head.get("lines") or []) + (head.get("rest") or [])
                if r.get("kind") == "woke"}
        out += _row(world, reply, f"t{int(world.current_turn) - 1}", woke)
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
