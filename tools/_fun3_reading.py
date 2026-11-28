"""Row FUN, Session FUN-3 — the blind reading's packet and its key (November 27, 2026).

THE RULE, written before any reader ran (the plan approved in Plan Mode,
`SYSTEMS_REFERENCE.md` §242): three fresh readers each get the desk's text — drawn
as the card draws it — for turns 1-10 of a commanded game on the historical seed
(`tools/playtest_scripts/commanded_full40.json`), and answer, per turn, "What is the
next goal France is aiming for?". The KEY is written by this tool, from the game's
own payload, BEFORE any reader runs: each turn's NEXT GOAL, and the list of the
ladder's goals. A reader meets the bar with 9 of 10 right and no answer naming a goal
not on the list; the bar is met when all three readers meet it. A second packet,
from a crafted game (Mack beaten on turn 3, Vienna taken on turn 6), is read too
when the commanded game never moves the ladder in ten turns — reported, not gated.

    .venv/Scripts/python.exe tools/_fun3_reading.py                 # play, then write packet + key
    .venv/Scripts/python.exe tools/_fun3_reading.py --from-digest D # re-render from a digest.jsonl
    .venv/Scripts/python.exe tools/_fun3_reading.py --crafted       # the crafted game's packet

Writes `docs/audits/fun3_client/reading_packet[_crafted].md` (the texts only — what
a reader is given), `READING_KEY[_CRAFTED].md` and `reading_key[_crafted].json`.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "audits" / "fun3_client"
RUN_DIR = ROOT / "tools" / "playtest_runs" / "fun3_reading"
SCRIPT = ROOT / "tools" / "playtest_scripts" / "commanded_full40.json"
SCENARIO = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"
TURNS = 10

READER_BRIEF = (
    "You are reading the 'desk' card of a strategy game about Napoleon's France, as the "
    "player sees it at the start of each of ten turns. Answer from the card's text alone.\n\n"
    "For EACH turn, answer one question: What is the next goal France is aiming for? "
    "Name it in a few words, as the card says it. If you cannot tell, say \"I cannot tell\".\n"
)


def _env(run_dir: pathlib.Path) -> dict:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = "0"
    env["LLM_MODE"] = "mock"
    env["INK_IRON_SAVE_DIR"] = str(run_dir / "_saves")
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START",
                "SOVEREIGN_SEED", "PYTHONIOENCODING", "INK_IRON_SEAMS"):
        env.pop(key, None)
    return env


def play() -> pathlib.Path:
    """The commanded game, ten turns, the desk recorded at each turn's head."""
    RUN_DIR.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "tools" / "playtest_driver.py"), "--name", "fun3_reading",
           "--fresh", "--out", str(RUN_DIR.parent), "--llm", "mock", "--script", str(SCRIPT),
           "--turns", str(TURNS), "--diplomacy", "accept", "--seed", "historical", "--record-desk"]
    log = RUN_DIR.parent / "fun3_reading.log"
    with log.open("w", encoding="utf-8") as fh:
        proc = subprocess.run(cmd, cwd=str(ROOT), env=_env(RUN_DIR), stdout=fh,
                              stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"the driver failed (exit {proc.returncode}); see {log}")
    return RUN_DIR / "digest.jsonl"


def desk_rows(digest: pathlib.Path) -> list:
    rows = []
    for line in digest.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("kind") == "desk":
            rows.append(row)
    return rows


def card(row: dict) -> str:
    """One turn's card, as `desk_lines.gd` draws it (the full card)."""
    lines = []
    if row.get("peace"):
        lines.append("THE PEACE — " + row["peace"])
    if row.get("goal"):
        lines.append("NEXT GOAL — " + row["goal"])
    if row.get("score"):
        lines.append(f"{row.get('score_head') or 'IF JUDGED TODAY'} — {row['score']}")
    if row.get("war"):
        lines.append("THE WAR — " + row["war"])
    decide = list(row.get("decide") or [])
    tiers = list(row.get("decide_tiers") or [])
    if decide:
        n = len(decide)
        lines.append(f"TO DECIDE — {n} matter{'s' if n != 1 else ''} · press one to go to it")
        shown = int(row.get("shown", 3) or 3)
        for i, text in enumerate(decide[:shown]):
            mark = "! " if i < len(tiers) and tiers[i] == 1 else ""
            lines.append(f"{i + 1}. {mark}{text}")
        hidden = n - shown + int(row.get("more", 0) or 0)
        if hidden > 0:
            lines.append(f"    + {hidden} more")
        if any(t == 1 for t in tiers[:shown]):
            lines.append("    ! can cost you when the turn ends")
    return "\n".join(lines)


def ladder_titles() -> list:
    data = json.loads(SCENARIO.read_text(encoding="utf-8"))
    return [str(g["title"]) for g in data["goals"]["ladder"]]


def write(rows: list, suffix: str, source: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = rows[:TURNS]
    packet = [READER_BRIEF]
    for i, row in enumerate(rows, 1):
        packet.append(f"\n--- TURN {i} ---\n{card(row)}")
    (OUT / f"reading_packet{suffix.lower()}.md").write_text("\n".join(packet) + "\n", encoding="utf-8")
    key = {"source": source, "turns": [{"turn": i, "game_turn": int(r.get("turn", i)),
                                        "next_goal": r.get("goal_now") or "",
                                        "then": r.get("goal_then") or ""} for i, r in enumerate(rows, 1)],
           "goals": ladder_titles(),
           "bar": "each reader 9 of 10 right, no answer naming a goal not on the list; all three readers"}
    (OUT / f"reading_key{suffix.lower()}.json").write_text(json.dumps(key, indent=2, ensure_ascii=False) + "\n",
                                                           encoding="utf-8")
    md = [f"# FUN-3 blind reading — the key{(' (' + suffix.strip('_').lower() + ')') if suffix else ''}",
          "", f"Written by `tools/_fun3_reading.py` from the game's own payload, before any reader ran. Source: {source}.",
          "", "**The bar:** " + key["bar"] + ".", "", "| Packet turn | Game turn | The next goal (the key) | Then |",
          "|---|---|---|---|"]
    for t in key["turns"]:
        md.append(f"| {t['turn']} | {t['game_turn']} | {t['next_goal']} | {t['then']} |")
    md += ["", "**The ladder's goals (an answer naming any other is a goal the game does not have):** "
           + " · ".join(key["goals"]) + "."]
    (OUT / f"READING_KEY{suffix}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote the packet and the key ({len(rows)} turns) to {OUT}")
    for t in key["turns"]:
        print(f"  turn {t['turn']} (game {t['game_turn']}): {t['next_goal']}  ->  {t['then']}")


def crafted() -> list:
    """The crafted game (reported, never gated): France idle, Mack beaten on turn 3
    and Vienna taken (and garrisoned) on turn 6 by direct edits — the desk read at
    each turn's head, as the commanded run records it."""
    os.environ.pop("SOVEREIGN_SCENARIO", None)
    os.environ["LLM_MODE"] = "mock"
    sys.path.insert(0, str(ROOT))
    import random
    from backend.commands.executor import CommandExecutor
    from backend.game_logic import goal_ladder, today
    from backend.game_logic.turn_manager import TurnManager
    from backend.models.world_state import WorldState
    world = WorldState.from_scenario(str(SCENARIO))
    tm = TurnManager(world, executor=CommandExecutor())
    rows = []
    for i in range(1, TURNS + 1):
        if i == 3:
            world.marshals["Mack"].battles_lost += 1
        if i == 6:
            world.capture_region("Vienna", "France")
            region = world.regions["Vienna"]
            region.garrison_strength = max(int(getattr(region, "garrison_strength", 0) or 0), 10000)
        goal_ladder.settle(world, goal_ladder.WHERE_REPLY)
        desk = today.desk(world) or {}
        peace = desk.get("peace") or {}
        goal = peace.get("goal") or {}
        board = peace.get("score") or {}
        rows.append({"turn": int(world.current_turn), "peace": peace.get("text", ""),
                     "goal": goal.get("line", ""), "goal_now": (goal.get("now") or {}).get("title", ""),
                     "goal_then": (goal.get("then") or {}).get("title", ""),
                     "score_head": board.get("head", ""), "score": board.get("line", ""),
                     "war": (desk.get("war") or {}).get("text", ""),
                     "decide": [r.get("text", "") for r in desk.get("decide") or []],
                     "decide_tiers": [int(r.get("tier", 0)) for r in desk.get("decide") or []],
                     "shown": int(desk.get("shown", 3)), "more": int(desk.get("more", 0))})
        random.seed(10_000 + i)
        tm.end_turn({"world": world})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-digest", default="")
    ap.add_argument("--crafted", action="store_true")
    args = ap.parse_args()
    if args.crafted:
        write(crafted(), "_CRAFTED", "a crafted game: France idle, Mack beaten on turn 3, Vienna taken on turn 6")
        return 0
    digest = pathlib.Path(args.from_digest) if args.from_digest else play()
    rows = desk_rows(digest)
    if len(rows) < TURNS:
        print(f"only {len(rows)} desk rows in {digest}", file=sys.stderr)
    write(rows, "", "the commanded game (commanded_full40.json), historical seed, turns 1-10")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
