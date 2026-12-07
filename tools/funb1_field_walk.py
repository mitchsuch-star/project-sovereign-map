"""Row FUN, Session FUN-B1 — "the field fights": stage real battles on the field,
play them in the real battle window, and check what the window showed.

    .venv/Scripts/python.exe tools/funb1_field_walk.py --stage <dir>
        fights the scenes below on the 1805 board — a campaign the game holds,
        the field up — through the real attack road, and writes each tableau
        payload (and manifest.json: the dice kept, and why) to <dir>.
    .venv/Scripts/python.exe tools/funb1_field_walk.py --walk <dir> --out <dir>
        [--windowed] [--size 1600x900] [--scale 1.0] [--time-scale 8]
        plays every shot of the walk in `scenes/battle_field.tscn`
        (tools/funb1_field_probe.gd, one engine start), checks the claims below
        against the engine's own record, and writes <out>/walk_record.json
        (and a frame of each shot's end, when a window renders).
    .venv/Scripts/python.exe tools/funb1_field_walk.py --play <payload.json> --out <dir>
        [--windowed] [--size ...] [--scale ...] [--time-scale ...] [--shots 1,4,8]
        [--skip-at S] [--mode acts|brief|final] [--settled]
        one payload, for looking at.

The scenes borrow the boards of row BA's stage (`tools/ba1_stage_battles.py`:
corps placed by hand on the shipped 1805 board) and fight them as the server
does: the campaign served, the day settled. Each tries ambient dice in order
and keeps the first battle that shows what the scene is for.

The window is parked off the desktop (5200,20); nothing is typed or clicked on
the user's screen. THIS PARENT RUNS PLAIN.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import pathlib
import random
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECT = ROOT / "godot-client" / "project-sovereign"
PROBE = "../../tools/funb1_field_probe.gd"
GODOT_DEFAULT = r"C:\Users\User\Downloads\Godot_v4.4.1-stable_win64.exe\Godot_v4.4.1-stable_win64.exe"
DICE_TRIED = 60
ABSENT = ("failed_arrive", "refused", "out_of_reach")

# the pace the field promises (the scene's own seconds, at speed x1)
SMALL_BATTLE_S = 12.0        # "a small battle plays in about ten seconds"
GREAT_BATTLE_S = 34.0
MID_SHOTS_S = (0.5, 4.5, 8.0)  # the scene's own seconds into a battle played in full
KNOWN_AT_QUIT = ("resources still in use at exit", "ObjectDB instances leaked at exit")


def godot() -> str:
    return os.environ.get("GODOT_BIN") or GODOT_DEFAULT


# ── the scenes ──────────────────────────────────────────────────────────────

def _beats(payload, kind):
    return [beat for act in ((payload.get("script") or {}).get("acts") or [])
            for beat in (act.get("beats") or []) if beat.get("kind") == kind]


def _rec(payload):
    rec = payload.get("battlefield")
    return rec if isinstance(rec, dict) and rec.get("timeline") else None


def _day(payload):
    day = payload.get("day")
    return day if isinstance(day, dict) and day else None


def _gave_way_hour(rec) -> int:
    for hour in rec.get("timeline") or []:
        if any(e.get("t") == "give_way" for e in hour.get("events") or []):
            return int(hour.get("hour", 0))
    return 0


def _want_ulm(payload):
    rec = _rec(payload)
    if rec is None or _day(payload) or payload.get("player_side") != "attacker":
        return ""
    chased = [b for b in _beats(payload, "pursue") if int(b.get("damage") or 0) > 0]
    corps = rec["sides"]["attacker"]["corps"]
    held = [b for b in rec["blocks"].values() if b["side"] == "attacker" and b["at"] == "reserve"]
    away = [c for c in payload["attacker"]["contingents"] if c.get("status") in ABSENT]
    if rec.get("gave_way") != "defender" or not chased or len(corps) < 3 or not held or not away:
        return ""
    return (f"a great battle won: {len(corps)} corps on the field, {len(held)} block(s) held in "
            f"reserve, {away[0]['name']} did not come, the enemy gave way in hour "
            f"{_gave_way_hour(rec)} and was chased ({chased[0]['damage']:,} more)")


def _want_small(payload):
    rec = _rec(payload)
    if rec is None or _day(payload) or (payload.get("script") or {}).get("form") != "brief":
        return ""
    return f"an ordinary exchange ({payload.get('outcome', '')}): the brief pace"


def _want_repulse(payload):
    rec = _rec(payload)
    if rec is None or _day(payload) or payload.get("player_side") != "defender":
        return ""
    if rec.get("gave_way") != "attacker":
        return ""
    return ("the enemy's attack thrown back: our line along the bottom, the field mirrored, "
            f"his army gives way in hour {_gave_way_hour(rec)}")


def _want_watched(payload):
    rec = _rec(payload)
    if rec is None or payload.get("player_side"):
        return ""
    return "another court's battle, seen in full: the attacker along the bottom"


def _want_day(payload):
    rec, day = _rec(payload), _day(payload)
    if rec is None or day is None or not day.get("open") or day.get("awaits") != "ours":
        return ""
    if rec.get("gave_way") or not (day.get("chips") or []) or payload.get("player_side") != "defender":
        return ""
    return (f"a day of battle as a game saved before FUN-B2 holds it — the enemy's attack on our "
            f"corps, neither line broken: the day hangs, awaiting our word ({len(day['chips'])} chips)")


def _want_night(payload):
    """Row FUN, FUN-B2: a battle fought on the field is the whole day — it opens none."""
    rec = _rec(payload)
    if rec is None or _day(payload) or payload.get("player_side") != "defender":
        return ""
    if rec.get("gave_way"):
        return ""
    return ("the enemy's attack on our corps, neither line broken: night falls and the battle "
            "ends on the field — no table and no day's menu after it")


def _board_repulse(STAGE, world, executor):
    """The enemy's turn: the Archduke John, from the Tyrol, falls on Lannes at
    Munich, where Davout stands beside him — a weak attack on two corps."""
    STAGE._place(world, Lannes="Munich", Davout="Munich", ArchdukeJohn="Tyrol",
                 Bernadotte="Lorraine", Massena="Franche-Comte", Murat="Lorraine",
                 ArchdukeCharles="Vienna")
    world.calculate_visibility()         # the fog of the corps' new stations (as `_stage_defence`)
    return "ArchdukeJohn", "Lannes"


# name -> (the board: one of row BA's stage scenes by name, or a function here;
#          what the battle must show[; True: fought under the rule from before
#          FUN-B2, when a field battle that decided nothing opened a day — what
#          a game saved then still holds, and the window still plays])
SCENES = {
    "ulm": ("ulm_full", _want_ulm),
    "small": ("ordinary_brief", _want_small),
    "repulse": (_board_repulse, _want_repulse),
    "watched": ("observed_full", _want_watched),
    "day": ("defeat_defending", _want_day, True),
    "night": ("defeat_defending", _want_night),
}


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


@contextlib.contextmanager
def before_the_roads(down: bool = True):
    """Row FUN, FUN-B3 (November 29, 2026): this walk's battles are staged as
    FUN-B1 and FUN-B2 fought them — FUN-B3's rules (a corps comes by its road
    and in its own hour, the one men figure, the gifts ...) are held DOWN while
    a scene is fought, and put back after (the tests stage in-process). So the
    walks of record keep reading the battle they were written for, on the
    screen as it ships; the roads have their own walk (`tools/funb3_roads_walk.
    py`, which stages with `down=False`: the rules as shipped)."""
    if not down:
        yield
        return
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from backend.game_logic import battle_field
    from tests._funb3_seams import FUNB3_SEAM_FUNCTIONS
    kept = {name: getattr(battle_field, name) for _row, _module, name in FUNB3_SEAM_FUNCTIONS}
    for name in kept:
        setattr(battle_field, name, lambda: False)
    try:
        yield
    finally:
        for name, value in kept.items():
            setattr(battle_field, name, value)


@contextlib.contextmanager
def before_the_share(down: bool = True):
    """Row FUN, FUN-B6 (December 7, 2026): the walks of record from before
    FUN-B6 stage their battles as their sessions fought them — FUN-B6's
    battlefield rule (a further gun corps at one edge tells less,
    `tests/_funb6_seams.py`) held DOWN while a scene is fought, and put back
    after (the plan the user approved: "FUN-B1's to FUN-B5's tests run with the
    new switches down and still prove those sessions")."""
    if not down:
        yield
        return
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from backend.game_logic import battle_field
    from tests._funb6_seams import FUNB6_SEAM_FUNCTIONS
    kept = {name: getattr(battle_field, name) for _row, module, name in FUNB6_SEAM_FUNCTIONS
            if module == battle_field.__name__}
    for name in kept:
        setattr(battle_field, name, lambda: False)
    try:
        yield
    finally:
        for name, value in kept.items():
            setattr(battle_field, name, value)


def fight(name: str, dice: int, roads: bool = False):
    """One scene on one throw of the ambient dice: (payload, why it is kept).
    `roads`: FUN-B3's rules up (default: held down — `before_the_roads`)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import ba1_stage_battles as STAGE
    from backend.game_logic import battle_field, campaign_variance, first_open
    board, wanted = SCENES[name][:2]
    old_day = len(SCENES[name]) > 2 and bool(SCENES[name][2])
    world, executor = STAGE._board()
    campaign_variance.serve_campaign(world)
    first_open.seen(world)["battle_day"] = int(getattr(world, "current_turn", 0) or 0) - 1
    if not battle_field.fights(world):
        raise RuntimeError("the field is down: stage with INK_IRON_FIELD=1")
    random.seed(dice)
    staged = (STAGE.SCENES[board][0](world, executor) if isinstance(board, str)
              else board(STAGE, world, executor))
    if staged is None:
        return None, ""
    attacker, target = staged
    kept = battle_field.a_field_battle_opens_no_day
    if old_day:
        # the rule from before FUN-B2 (its seam held down): a field battle
        # that hangs opens the old table's day
        battle_field.a_field_battle_opens_no_day = lambda: False
    try:
        with _quiet(), before_the_roads(not roads), before_the_share():
            result = executor._execute_attack(world.marshals[attacker], target, world,
                                              {"world": world, "executor": executor})
    finally:
        battle_field.a_field_battle_opens_no_day = kept
    if not isinstance(result, dict) or not isinstance(result.get("battle_diorama"), dict):
        return None, ""
    STAGE._settle(world, executor, result)          # the server's own road after a battle
    payload = result.get("battle_diorama")
    if not isinstance(payload, dict):
        return None, ""
    return payload, wanted(payload)


def stage(out_dir: pathlib.Path, names, roads: bool = False) -> dict:
    """Fight each scene on a served 1805 board with the field up."""
    os.environ["INK_IRON_FIELD"] = "1"
    os.environ.setdefault("LLM_MODE", "mock")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name in names:
        kept = None
        for dice in range(DICE_TRIED):
            payload, why = fight(name, dice, roads=roads)
            if payload is not None and why:
                kept = (dice, payload, why)
                break
        if kept is None:
            manifest[name] = {"error": f"no battle in {DICE_TRIED} throws showed what the scene is for"}
            continue
        dice, payload, why = kept
        (out_dir / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        rec = payload["battlefield"]
        manifest[name] = {"dice": dice, "why": why, "outcome": payload.get("outcome"),
                          "hours": rec.get("ended"), "gave_way": rec.get("gave_way"),
                          "day": bool(payload.get("day")), "said_why": rec.get("why")}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes)
WALK = (
    ("ulm__full", "ulm", {}),
    ("ulm__skip", "ulm", {"skip_at": 4.0}),
    ("ulm__skip_then_replay", "ulm", {"skip_at": 2.0, "replay_at_end": True}),
    ("ulm__settled", "ulm", {"cinematic": False}),
    ("ulm__speed_x2", "ulm", {"speed": "x2"}),
    ("ulm__last_frame_only", "ulm", {"mode": "final"}),
    ("ulm__reduce_motion", "ulm", {"reduce_motion": True}),
    ("ulm__text_130", "ulm", {"text_size": 1.3, "cinematic": False}),
    ("ulm__no_record", "ulm", {"strip": True}),
    ("small__full", "small", {}),
    ("repulse__full", "repulse", {}),
    ("watched__full", "watched", {}),
    ("day__full", "day", {}),
    ("day__settled", "day", {"cinematic": False}),
    ("night__full", "night", {}),
    ("night__settled", "night", {"cinematic": False}),
)


def build_jobs(payload_dir: pathlib.Path, out_dir: pathlib.Path, scale=1.0, time_scale=8.0,
               frames=False, only=()) -> list:
    """The walk's jobs over the staged payloads (a scene not staged is left out)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for shot, scene, change in WALK:
        if only and shot not in only:
            continue
        source = payload_dir / f"{scene}.json"
        if not source.exists():
            continue
        payload_path = source
        if change.get("strip"):
            payload = json.loads(source.read_text(encoding="utf-8"))
            payload.pop("battlefield", None)
            payload_path = out_dir / f"{scene}__no_record.json"
            payload_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        job = {"id": shot, "scene": scene, "payload": str(payload_path.resolve()),
               "frames": str(out_dir.resolve()) if frames else "", "scale": scale,
               "time_scale": time_scale, "cinematic": True, "mode": "acts", "speed": "x1",
               "reduce_motion": False, "shots": [], "skip_at": -1.0, "replay_at_end": False,
               "close_at_end": True, "cap_s": 150}
        job.update({k: v for k, v in change.items() if k != "strip"})
        job["stripped"] = bool(change.get("strip"))
        if frames:
            job["frame_at_end"] = True          # the end of every shot is kept as a picture
            if shot.endswith("__full") or shot.endswith("__speed_x2"):
                job["shots"] = list(MID_SHOTS_S)   # ... and a battle played in full, mid-fight
        jobs.append(job)
    return jobs


def run(jobs: list, out_dir: pathlib.Path, windowed=False, size="1600x900", timeout=900) -> dict:
    """Play the jobs in one engine start; the engine's own record, by shot id."""
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = (int(v) for v in size.lower().split("x"))
    result_path = out_dir / "result.json"
    if result_path.exists():
        result_path.unlink()
    spec = {"result": str(result_path.resolve()), "window": [width, height], "jobs": jobs}
    spec_path = out_dir / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    log = out_dir / "engine.log"
    argv = [godot(), "--audio-driver", "Dummy"]
    argv += (["--windowed", "--resolution", size, "--position", "5200,20"] if windowed else ["--headless"])
    argv += ["--log-file", str(log.resolve()), "--path", str(PROJECT), "--script", PROBE]
    env = dict(os.environ, FUNB1_SPEC=str(spec_path.resolve()))
    done = subprocess.run(argv, env=env, cwd=str(PROJECT), capture_output=True, text=True,
                          timeout=timeout, stdin=subprocess.DEVNULL)
    results = {}
    if result_path.exists():
        for row in json.loads(result_path.read_text(encoding="utf-8")).get("results") or []:
            results[str(row.get("id"))] = row
    errors, engine = [], []
    if log.exists():
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        errors = [line for line in lines if "SCRIPT ERROR" in line or "Parse Error" in line]
        # the engine's own plain "ERROR: ..." and "WARNING: ..." lines carry no script's
        # name (FUNB1-7: a locket drawn at no size); the two at quit are older than this work
        engine = [line for line in lines if line.lstrip().startswith(("ERROR:", "WARNING:"))
                  and not any(known in line for known in KNOWN_AT_QUIT)]
    return {"exit": done.returncode, "results": results, "script_errors": errors,
            "engine_errors": engine}


# ── the claims ──────────────────────────────────────────────────────────────

def _n(text) -> int:
    return int(str(text).replace(",", "") or 0)


def _inside(rect, view, slack=1.0) -> bool:
    x, y, w, h = rect
    return x >= -slack and y >= -slack and x + w <= view[0] + slack and y + h <= view[1] + slack


def _covers(state, view, out, when) -> None:
    """FUNB1-6: the field covers the whole window — nothing of the game behind
    it (the log, where the battle's report is already written) can be read."""
    x, y, w, h = state.get("backdrop") or [0, 0, 0, 0]
    whole = abs(x) <= 1 and abs(y) <= 1 and abs(w - view[0]) <= 1 and abs(h - view[1]) <= 1
    if not (whole and state.get("backdrop_alpha") == 1.0 and state.get("backdrop_shown")):
        out.append(f"the field does not cover the window {when}: its desk is {[x, y, w, h]} "
                   f"(alpha {state.get('backdrop_alpha')}) in {view}")


def _field_end_claims(job, payload, state, view, out) -> None:
    """The day's end on the field: its words, its figures, and everything in its place."""
    rec = payload["battlefield"]
    low = "defender" if payload.get("player_side") == "defender" else "attacker"
    high = "attacker" if low == "defender" else "defender"
    _covers(state, view, out, "at the end")
    if not (state.get("ended") and state.get("close") and state.get("replay")):
        out.append("the end shows no Close and Replay")
    if state.get("skip_hint"):
        out.append("the skip hint still stands at the end")
    if not state.get("banner") or not state.get("verdict"):
        out.append("the end has no banner or no verdict")
    want = [f"{int(payload[low]['casualties_total']):,}", f"{int(payload[high]['casualties_total']):,}"]
    if state.get("lost") != want:
        out.append(f"the losses at the end read {state.get('lost')}, the battle's own are {want}")
    if state.get("low") != low:
        out.append(f"the side along the bottom is {state.get('low')}, not {low}")
    said = str(state.get("said", ""))
    if str(rec.get("why", "")) not in said:
        out.append("the end does not say what decided the day")
    for beat in _beats(payload, "pursue"):
        if int(beat.get("damage") or 0) > 0 and str(beat.get("text", "")) not in said:
            out.append("the end does not say what the pursuit added")
    sx, sy, sw, sh = state["sheet"]
    if sh < 80 or sw < 200:
        out.append(f"the field is {sw:.0f} by {sh:.0f}: too small to read")
    for block, (x, y, w, h, _mood, alpha, rot) in state["blocks"].items():
        if alpha > 0.01 and not (sx - 1 <= x <= sx + sw + 1 and sy - 1 <= y <= sy + sh + 1):
            out.append(f"block {block} stands off the field at the end ({x:.0f}, {y:.0f})")
        # FUNB2-22: ... and no block's body runs over the sheet's edge (a broken
        # block's tilted corner lay over the hour's line under the field)
        half = (abs(math.sin(rot)) * w + abs(math.cos(rot)) * h) / 2.0
        if alpha > 0.01 and not (sy - 1 <= y - half and y + half <= sy + sh + 1):
            out.append(f"block {block}'s body runs over the field's edge at the end "
                       f"({y - half:.0f} to {y + half:.0f}; the field is {sy:.0f} to {sy + sh:.0f})")
    for key, (_text, shown, x, y, w, h, _dead) in state["labels"].items():
        if shown and not (sx - 1 <= x and x + w <= sx + sw + 3 and sy - 1 <= y and y + h <= sy + sh + 1):
            out.append(f"the name of {key} hangs off the field at the end")
    named = [(key, x, y, w, h) for key, (_text, shown, x, y, w, h, _dead) in state["labels"].items()
             if shown]
    for index, (key, x, y, w, h) in enumerate(named):
        for other, ox, oy, ow, oh in named[index + 1:]:
            if x < ox + ow and ox < x + w and y < oy + oh and oy < y + h:
                out.append(f"the names of {key} and {other} lie over each other at the end")
    rects = state["rects"]
    for name in ("clock", "said", "verdict", "close", "replay", "lost_low", "lost_high",
                 "side_low", "side_high", "banner") + (() if state.get("banner_in_row") else ("title",)):
        if not _inside(rects[name], view):
            out.append(f"'{name}' runs off the window at the end: {rects[name]} in {view}")
    if rects["verdict"][1] + rects["verdict"][3] > rects["close"][1] + 1.0:
        out.append("the verdict runs under the buttons")
    if rects["said"][1] + rects["said"][3] > rects["verdict"][1] + 3.0:
        out.append("the line that says why runs into the verdict")
    if sy < rects["clock"][1] + rects["clock"][3] - 1.0:
        out.append("the field runs under the clock")
    # FUNB1-9 (seen at 1600x900, Interface Scale 2.0): the banner covers nothing —
    # on the field it lies over no name; else it takes the battle's name's place
    # at the head, above the clock
    bx, by, bw, bh = rects["banner"]
    crowned = bool(state.get("banner_in_row"))
    if crowned:
        if state.get("title_shown") or by + bh > rects["clock"][1] + 4.0 or by + bh > sy + 1.0:
            out.append("the banner at the head does not stand in the battle's name's place")
    else:
        if not (sx - 1 <= bx and bx + bw <= sx + sw + 1 and sy - 1 <= by and by + bh <= sy + sh + 1):
            out.append("the banner hangs off the field")
        for key, x, y, w, h in named:
            if x < bx + bw and bx < x + w and y < by + bh and by < y + h:
                out.append(f"the banner lies over the name of {key}")
    # ... the battle's name lies over neither side's losses ...
    for mid in (("banner", "clock") if crowned else ("title", "clock")):
        mx, my, mw, mh = rects[mid]
        for side in ("side_low", "lost_low", "side_high", "lost_high"):
            x, y, w, h = rects[side]
            if x < mx + mw and mx < x + w and y < my + mh and my < y + h:
                out.append(f"'{mid}' lies over '{side}' in the head")
    # ... and the end's words are whole: the game's own reasons are among them
    if not state.get("verdict_fits"):
        out.append("the end's words are cut off under the field")
    if payload.get("why") and "Why:" not in str(state.get("verdict", "")):
        out.append("the end does not give the game's own reasons (the 'Why:' line)")


def _hit(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _when(hour) -> str:
    return "before the first hour" if int(hour) == 0 else f"at the end of hour {int(hour)}"


def _layout_claims(record, opened, out) -> None:
    """FUNB1-29, seen in the frames at 5120x1440: "Murat · Bold" cut off by the
    Emperor's locket before the first hour, and standing on his own waiting
    block from the second. Only the END's frame had a claim to read it. At
    every hour's rest no commander's name lies over another or over a standing
    block — read off the field's own layout of its hours — and as the window
    opens it stands each name where that layout says."""
    layouts = record.get("layouts")
    if not layouts:
        out.append("the field gave no layout of its hours")
        return
    # a window raised settled shows the last hour alone (the end's own sheet is
    # smaller: its earlier hours are never seen on it — Replay lays the day's)
    for row in (layouts[-1:] if opened.get("ended") else layouts):
        names = sorted((row.get("names") or {}).items())
        for index, (key, rect) in enumerate(names):
            for other, o in names[index + 1:]:
                if _hit(rect, o):
                    out.append(f"the names of {key} and {other} lie over each other {_when(row['hour'])}")
            if any(_hit(rect, block) for block in (row.get("blocks") or {}).values()):
                out.append(f"the name of {key} lies over a standing block {_when(row['hour'])}")
    at = layouts[-1] if opened.get("ended") else layouts[0]
    for key, (_text, shown, x, y, _w, _h, _dead) in sorted((opened.get("labels") or {}).items()):
        want = (at.get("names") or {}).get(key)
        if bool(shown) != (want is not None) or (
                want is not None and max(abs(x - want[0]), abs(y - want[1])) > 1.0):
            out.append(f"the name of {key} does not stand where the field's layout puts it as the window opens")


def _opening_claims(payload, state, out) -> None:
    """Before the first hour: whose line is along the bottom, and which way the field faces."""
    rec = payload["battlefield"]
    low = "defender" if payload.get("player_side") == "defender" else "attacker"
    ys = {"attacker": [], "defender": []}
    xs = {"left": [], "right": []}
    for block, row in rec["blocks"].items():
        spot = state["blocks"].get(block)
        if spot is None or spot[5] <= 0.01:
            continue
        ys[row["side"]].append(spot[1])
        if row["at"] in xs:
            xs[row["at"]].append(spot[0])
    mean = lambda values: sum(values) / len(values)             # noqa: E731
    high = "attacker" if low == "defender" else "defender"
    if not ys[low] or not ys[high] or mean(ys[low]) <= mean(ys[high]):
        out.append(f"the {low}'s line is not along the bottom before the first hour")
    if xs["left"] and xs["right"]:
        faces_right = mean(xs["left"]) < mean(xs["right"])
        if faces_right != (low == "attacker"):
            out.append("the field is not turned to the viewer's own left and right")


def check(job: dict, payload: dict, record: dict) -> list:
    """Every claim of one shot that does NOT hold (empty: the shot is sound)."""
    out = []
    if record.get("error"):
        return [f"the engine: {record['error']}"]
    view = record.get("view") or [0, 0]
    end = record.get("end") or {}
    rec = None if job.get("stripped") else _rec(payload)
    if not (record.get("closed") and record.get("dismissed") == 1
            and record.get("dismissed_before_close") == 0):
        out.append("Close did not close the window exactly once")
    if rec is None:
        # an old payload (no record): the table, exactly as before
        if record.get("opened_field") or end.get("field_up"):
            out.append("a payload with no record was laid on the field")
        if not end.get("final") or not end.get("tray_visible"):
            out.append("the table did not settle")
        return out
    day = _day(payload)
    settled_open = (not job.get("cinematic", True) or job.get("mode") == "final"
                    or job.get("reduce_motion"))
    hours = [row.get("hour") for row in record.get("hours") or []]
    ended = int(rec["ended"])
    if day is not None and settled_open:
        # a day's settled raise: the table with the day's lines, at once
        if record.get("opened_field") or end.get("field_up"):
            out.append("a day raised settled was laid on the field")
        if not (end.get("final") and end.get("tray_visible") and end.get("acts")):
            out.append("the day's table did not stand")
        if not end.get("day_room", 0) > 0:
            out.append("the day's panel has no room on the table")
        return out
    if not record.get("opened_field"):
        return out + ["the field was not laid for a battle that carries its record"]
    opened = record.get("opened") or {}
    if opened.get("tray_visible"):
        out.append("the table shows under the field")
    _layout_claims(record, opened, out)
    if settled_open:
        if not record.get("opened_final") or not opened.get("ended") or hours != [ended]:
            out.append(f"a settled raise did not open on the last frame (hours seen {hours})")
        _field_end_claims(job, payload, opened, view, out)
        _field_end_claims(job, payload, end, view, out)
        return out
    if record.get("opened_final") or opened.get("ended") or opened.get("banner"):
        out.append("a fresh battle opened on its result")
    if opened.get("lost") != ["0", "0"] or opened.get("clock") != "Before the first hour":
        out.append("a fresh battle did not open before the first hour")
    _covers(opened, view, out, "as it opens")
    for row in record.get("hours") or []:
        _covers(row, view, out, f"in hour {row.get('hour')}")
    _opening_claims(payload, opened, out)
    rows = record.get("hours") or []
    skipped = job.get("skip_at", -1.0) >= 0.0
    if job.get("replay_at_end"):
        # ... the end at once, then Replay plays the whole battle from the start
        before = record.get("before_replay") or {}
        if not before.get("ended"):
            out.append("Replay was pressed before the battle had ended")
        cut = max(i for i, h in enumerate(hours) if h == 0)
        rows, hours = rows[cut:], hours[cut:]
        skipped = False
    if skipped:
        after = record.get("after_skip") or {}
        played = hours[:-1] if hours and hours[-1] == ended else hours   # ... then the last frame
        if played != list(range(0, len(played))) or len(played) > ended:
            out.append(f"the hours before the skip are {hours}")
        if not after.get("ended") or not after.get("banner"):
            out.append("a skip did not give the day's end at once")
        else:
            _field_end_claims(job, payload, after, view, out)
    else:
        if hours != list(range(0, ended + 1)):
            out.append(f"the hours played are {hours}, the battle's are 0..{ended}")
        for row in rows:
            hour = int(row.get("hour", 0))
            if hour < 1:
                continue
            told = rec["timeline"][hour - 1]
            if row.get("clock") != f"Hour {hour} of {rec['hours']}":
                out.append(f"hour {hour}'s clock reads {row.get('clock')!r}")
            if row.get("said") != told.get("said"):
                out.append(f"hour {hour}'s line is not the record's")
            if row.get("banner") or row.get("close"):
                out.append(f"hour {hour} already shows the result")
            # FUNB1-22 (the review): a line of two rows of words on a narrow window
            said, speed = row["rects"]["said"], row["rects"]["speed"]
            if said[1] + said[3] > speed[1] + 1.0:
                out.append(f"hour {hour}'s line runs into the buttons under it")
        counts = [[_n(v) for v in row.get("lost", ["0", "0"])] for row in rows]
        for earlier, later in zip(counts, counts[1:]):
            if later[0] < earlier[0] or later[1] < earlier[1]:
                out.append(f"a side's losses fell between two hours: {earlier} then {later}")
        chased = [b for b in _beats(payload, "pursue") if int(b.get("damage") or 0) > 0]
        told = record.get("pursuit") or []
        if job.get("replay_at_end"):
            told = told[-len(chased):] if chased else []
        if [str(row.get("said")) for row in told] != [str(b.get("text")) for b in chased]:
            out.append(f"the pursuit told {len(told)} beat(s), the battle has {len(chased)}")
        if any(row.get("clock") != "The pursuit" for row in told):
            out.append("the clock does not say 'The pursuit' while it is told")
    if day is not None:
        # a day of battle: the clash on the field, then the table with the day's lines
        if end.get("field_up") or not (end.get("final") and end.get("tray_visible") and end.get("acts")):
            out.append("after the field, the day's table did not stand")
        if not end.get("day_room", 0) > 0:
            out.append("the day's panel has no room on the table")
        return out
    _field_end_claims(job, payload, end, view, out)
    return out


def check_pace(records: dict, payloads: dict) -> list:
    """The claims that read two shots together: how long a battle takes."""
    out = []
    full, fast = records.get("ulm__full"), records.get("ulm__speed_x2")
    if full and full.get("settled_at", 0) > GREAT_BATTLE_S:
        out.append(f"a great battle took {full['settled_at']} s (the bar: {GREAT_BATTLE_S})")
    if full and fast and not fast.get("settled_at", 99) <= full.get("settled_at", 0) * 0.6:
        out.append(f"speed x2 took {fast.get('settled_at')} s against {full.get('settled_at')} s")
    small = records.get("small__full")
    if small and small.get("settled_at", 99) > SMALL_BATTLE_S:
        out.append(f"a small battle took {small['settled_at']} s (the bar: {SMALL_BATTLE_S})")
    return out


def walk(payload_dir: pathlib.Path, out_dir: pathlib.Path, windowed=False, size="1600x900",
         scale=1.0, time_scale=8.0, only=()) -> dict:
    """Stage nothing: play the walk over staged payloads and judge it."""
    jobs = build_jobs(payload_dir, out_dir, scale=scale, time_scale=time_scale, frames=windowed,
                      only=only)
    got = run(jobs, out_dir, windowed=windowed, size=size)
    payloads = {job["id"]: json.loads(pathlib.Path(job["payload"]).read_text(encoding="utf-8"))
                for job in jobs}
    failed = {}
    for job in jobs:
        record = got["results"].get(job["id"])
        if record is None:
            failed[job["id"]] = ["the engine wrote no record of it"]
            continue
        misses = check(job, payloads[job["id"]], record)
        if misses:
            failed[job["id"]] = misses
    pace = check_pace(got["results"], payloads)
    if pace:
        failed["the pace"] = pace
    if got["engine_errors"]:
        failed["the engine's log"] = [f"an engine error: {line.strip()}" for line in got["engine_errors"]]
    record = {"size": size, "scale": scale, "time_scale": time_scale, "windowed": windowed,
              "shots": [job["id"] for job in jobs], "exit": got["exit"],
              "script_errors": got["script_errors"], "engine_errors": got["engine_errors"],
              "failed": failed,
              "settled_at": {k: v.get("settled_at") for k, v in got["results"].items()},
              "view": {k: v.get("view") for k, v in got["results"].items()}}
    (out_dir / "walk_record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return {"jobs": jobs, "got": got, "failed": failed, "record": record}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="")
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--walk", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--play", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--size", default="1600x900")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--time-scale", type=float, default=8.0)
    ap.add_argument("--shots", default="")
    ap.add_argument("--skip-at", type=float, default=-1.0)
    ap.add_argument("--mode", default="acts")
    ap.add_argument("--settled", action="store_true")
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
            for miss in misses:
                print(f"   {shot}: {miss}")
        for line in record["script_errors"][:8]:
            print("  ", line)
        print("took (scene seconds):", record["settled_at"])
        return 0 if not record["failed"] and not record["script_errors"] and record["exit"] == 0 else 1
    if args.play:
        out = pathlib.Path(args.out)
        shots = [float(s) for s in args.shots.split(",") if s]
        job = {"id": "play", "payload": str(pathlib.Path(args.play).resolve()),
               "frames": str(out.resolve()) if args.windowed else "", "scale": args.scale,
               "time_scale": args.time_scale, "cinematic": not args.settled, "mode": args.mode,
               "speed": "x1", "reduce_motion": False, "shots": shots, "skip_at": args.skip_at,
               "replay_at_end": False, "close_at_end": True, "cap_s": 150}
        got = run([job], out, windowed=args.windowed, size=args.size)
        result = got["results"].get("play") or {}
        print("exit", got["exit"], "| script errors", len(got["script_errors"]),
              "| hours seen", [h.get("hour") for h in result.get("hours", [])],
              "| error", result.get("error"))
        for line in got["script_errors"][:8]:
            print("  ", line)
        return 0 if got["exit"] == 0 and not got["script_errors"] else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
