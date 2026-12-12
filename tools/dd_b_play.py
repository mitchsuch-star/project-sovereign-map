"""DD-B "The fresh-eyes campaign" — the player's hands (Pre-Deploy S13,
Slice 1, October 14, 2026).

A player of DD-B sees exactly what a player sees and acts only as a player
can: one action at a time on the REAL client (`tools/dd_b_client.gd`) at
5120x1440, against a sandboxed backend.

    .venv/Scripts/python.exe tools/dd_b_play.py start --road conquest --out <run>
        Starts a sandboxed backend (`uxr3_action_probe.start_backend`: an
        unused port from 8006, never 8005, `<run>/saves`, the mock parser, the
        historical seed), then the ONE engine. Prints the title screen, then
        SUPERVISES: it stays up until the engine exits (run it in the
        background), then stops the backend and writes `<run>/run.json`.
    .venv/Scripts/python.exe tools/dd_b_play.py act --out <run> [--meant "<what you meant>"] "<action>"
        Writes `<run>/inbox/NNNN.json` and waits for the engine's state
        (120 s). Prints the view JPEG's path and a compact summary: the open
        surfaces and their lines, any popup's title and buttons, the command
        window's new lines, the turn. A typed line needs `--meant`: the
        family of order you meant (attack, move, hold, …, question, or
        "other: <your words>") and the marshal, if one ("attack Ney").
        Actions: type <text> | draft <text> (typed, NOT sent: the read-back) | click <words> | click#N <words> |
        ctrlclick <words> | click_at <x> <y> | ctrlclick_at <x> <y> | key <K> | scroll <x> <y> up|down <n> | look |
        click_mark <Marshal> (his standing order's mark on the map: opens the order's card) |
        rightclick_at <x> <y> (the right button: with a corps selected, a province's march card) |
        clickshots <x> <y> [n] [gap_ms] (a click, then frames while the board moves) |
        hover <x> <y> (the cursor at rest, nothing pressed) |
        whover <x> <y> | wclick <x> <y> | wrclick <x> <y> (row FUN, FUN-1: the same gestures by a
        REAL mouse's road — window pixels through `Input.parse_input_event`, divided back by the
        Interface Scale; every other verb hands the viewport logical points) |
        fail_next <endpoint> <n> (row FUN, FUN-4: the next n requests to that endpoint are answered
        as timed out, unsent — a lost read met on purpose)
    .venv/Scripts/python.exe tools/dd_b_play.py crop --out <run> --n N --rect X Y W H
        A JPEG crop of frame N's full PNG (logical px), for reading small text.
    .venv/Scripts/python.exe tools/dd_b_play.py row --out <run> --n N --severity P1|P2|P3 \
        --did "..." --expected "..." --saw "..."
        Files a confusion in `<run>/rows.json` against action N (its turn and
        frame are read off the state).
    .venv/Scripts/python.exe tools/dd_b_play.py stop --out <run>
        Quits the engine (the supervisor then stops the backend and writes
        `<run>/run.json`: the turn reached, the actions, the durations, the
        engine's SCRIPT ERROR lines).
    .venv/Scripts/python.exe tools/dd_b_play.py judge --out <run>
        Every typed line and its reply, classified by the ONE judge
        (`tools/_score_probes.py`'s regexes, read through
        `unrehearsed_census.classify_order`): `<run>/judge.json`. A `misread`
        or an `executed_when_refusal_meant` is a P1 row by itself. A line the
        engine never sent (typed under a modal) is listed under `unsent`.

Rails: never two engines (start refuses while any Godot runs — with
`--beside-headless`, the suite's road, while any WINDOWED one runs: a headless
engine has no window, GPU or focus to contend for; a measure never passes
it, its settle timing is the reason for the rail); never the player's 8005;
the engine's UiSettings are in memory only.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import pathlib
import re
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
PROJECT = REPO / "godot-client" / "project-sovereign"
CLIENT = REPO / "tools" / "dd_b_client.gd"
GODOT_DEFAULT = (r"C:\Users\User\Downloads\Godot_v4.4.1-stable_win64.exe"
                 r"\Godot_v4.4.1-stable_win64.exe")
WINDOW = "5120x1440"
PARKED = "5200,20"
ROADS = {
    "conquest": "win the war in the field; take Vienna",
    "diplomacy": "end the war at the table before fighting it out; make the peace or the alliances you need",
    "sea": "make the navy count: break the blockade, raise Ireland, or carry the war across the Channel",
}
ACT_TIMEOUT_S = 120
BOOT_TIMEOUT_S = 240
# The families a typed line may be MEANT as (the judge's ACTION_WORDS keys,
# plus a question and the free "other: …").
GENERIC_FAMILIES = ("attack", "move", "hold", "scout", "fortify", "drill", "retreat", "recruit",
                    "build", "repair", "garrison", "support", "pursue", "diplomacy", "declare_war",
                    "naval_build", "naval_posture", "naval_land", "end_turn", "question")
SCRIPT_ERROR_RX = re.compile(r"SCRIPT ERROR|Parse Error|Invalid call|Invalid access|Invalid get|"
                             r"Invalid set|Attempt to call|Nonexistent function", re.I)
# S14E-X202 (S14f part 2, the closing re-play): the engine's own plain
# "ERROR: …" lines — "Lambda capture at index 0 was freed", "Cannot clear the
# font", "N resources still in use at exit" — carry no script name, so
# SCRIPT_ERROR_RX never counted them (21 in one run, `n_script_errors` 0).
# They are counted APART (`n_engine_errors`): the measure's metric
# (`n_script_errors`) is unchanged.
ENGINE_ERROR_RX = re.compile(r"^\s*ERROR:")

sys.path.insert(0, str(REPO / "tools"))


# ── plumbing ────────────────────────────────────────────────────────────────

def _read(path: pathlib.Path):
    # S14e (October 24, 2026): the engine writes `<name>.tmp` and renames it
    # into place; on Windows the reader can see the file an instant before
    # the rename releases it (PermissionError, once in 456 actions of the
    # conquest road). A short retry, never a swallowed error.
    last = None
    for _ in range(25):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (PermissionError, json.JSONDecodeError) as e:
            last = e
            time.sleep(0.1)
    raise last


def _write(path: pathlib.Path, value) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _godot_command_lines():
    """One entry per Godot process on the machine: its command line, '' where
    Windows will not show it. None when the listing itself could not be made."""
    script = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -like '*godot*' } | "
              "ForEach-Object { 'GODOT ' + $_.CommandLine }")
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except Exception as exc:
        print(f"[dd_b_play] the engines' command lines could not be read ({exc}); "
              "counting every engine", file=sys.stderr)
        return None
    if proc.returncode != 0:
        print(f"[dd_b_play] the engines' command lines could not be read (exit {proc.returncode}); "
              "counting every engine", file=sys.stderr)
        return None
    return [line[len("GODOT "):] for line in proc.stdout.splitlines() if line.startswith("GODOT ")]


def _godot_running(windowed_only: bool = False) -> int:
    """The Godot engines running on this machine.

    `windowed_only` (November 10, 2026) leaves out the engines started
    `--headless`: they open no window and take neither the GPU nor the focus,
    and the suite runs its headless harnesses beside the window lane
    (`tests/conftest.py`, ENGINE_LANES). The rail fails CLOSED: an engine
    whose command line cannot be read counts, and when the listing cannot be
    made at all the answer is the plain count."""
    if windowed_only:
        lines = _godot_command_lines()
        if lines is not None:
            return sum(1 for line in lines if "--headless" not in line)
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=30,
                             stdin=subprocess.DEVNULL).stdout
    except Exception:
        return 0
    return sum(1 for line in out.splitlines() if "godot" in line.lower())


def _engine_path(arg: str | None) -> str:
    for cand in (arg, os.environ.get("GODOT_BIN"), GODOT_DEFAULT):
        if cand and pathlib.Path(cand).is_file():
            return cand
    raise SystemExit("no Godot engine found (pass --godot)")


def _families() -> set:
    import _score_probes as judge
    return set(judge.ACTION_WORDS) | {"question"}


def _parse_meant(meant: str) -> dict:
    """'attack Ney' -> {action: attack, marshal: Ney}; 'question';
    'other: my words' -> {action: other, words: …}."""
    m = (meant or "").strip()
    if m.lower().startswith("other"):
        return {"action": "other", "marshal": "", "words": m.split(":", 1)[-1].strip()}
    parts = m.split(None, 1)
    fam = parts[0].lower().replace("-", "_") if parts else ""
    fam = {"declare": "declare_war", "endturn": "end_turn", "end": "end_turn"}.get(fam, fam)
    who = parts[1].strip() if len(parts) > 1 else ""
    if fam == "end_turn" and who.lower() in ("turn",):
        who = ""
    return {"action": fam, "marshal": who}


# ── start / supervise ───────────────────────────────────────────────────────

def cmd_start(args) -> int:
    import uxr3_action_probe as AP
    run = pathlib.Path(args.out).resolve()
    if (run / "state").is_dir() and any((run / "state").glob("*.json")):
        raise SystemExit(f"{run} already holds a run — choose a fresh --out")
    n = _godot_running(windowed_only=bool(getattr(args, "beside_headless", False)))
    # Row OC's hook (November 18, 2026; BUG_FIXES OC-X3): a sibling lane's
    # headless engine that is starting or exiting shows Windows a blank
    # command line for an instant, and the rail fails CLOSED on it (two setup
    # errors in a loaded run, no second window open) — so a count is re-read
    # three times, two seconds apart, before it refuses; a second engine that
    # stays is refused as before.
    for _ in range(3):
        if not n:
            break
        time.sleep(2)
        n = _godot_running(windowed_only=bool(getattr(args, "beside_headless", False)))
    if n:
        raise SystemExit(f"refused: {n} Godot process(es) already running — never two engines at once")
    run.mkdir(parents=True, exist_ok=True)
    for sub in ("inbox", "frames", "state"):
        (run / sub).mkdir(exist_ok=True)
    godot = _engine_path(args.godot)
    backend, port = AP.start_backend(run, args.port)
    if port == 8005:
        AP.stop_backend(backend)
        raise SystemExit("refused: never the player's 8005")
    env = dict(os.environ, SOVEREIGN_PORT=str(port), DD_B_RUN=str(run))
    env.pop("PYTHONIOENCODING", None)
    log = (run / "engine.log").open("w", encoding="utf-8")
    t0 = time.time()
    # Row PW: DD_B_WINDOW=WxH stands the run at another window (a maximised
    # game on this monitor is 5120 x 1377 — the title bar and the taskbar
    # taken off — which is where a player's windows are really measured).
    window = os.environ.get("DD_B_WINDOW", "").strip() or WINDOW
    if not re.fullmatch(r"\d{3,5}x\d{3,5}", window):
        raise SystemExit(f"DD_B_WINDOW wants WIDTHxHEIGHT, e.g. 5120x1377 — got {window!r}")
    env["DD_B_WINDOW"] = window
    # Row IC: DD_B_VERBOSE=1 runs the engine with --verbose, so its exit names
    # every object and resource still alive ("N resources still in use at
    # exit" says only how many). A diagnosis aid: the log grows very long.
    wordy = ["--verbose"] if os.environ.get("DD_B_VERBOSE", "").strip() == "1" else []
    engine = subprocess.Popen(
        [godot, "--audio-driver", "Dummy", "--windowed", "--resolution", window,
         "--position", PARKED, "--path", str(PROJECT), "--script", str(CLIENT)] + wordy,
        cwd=str(PROJECT), env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    meta = {"road": args.road, "brief": ROADS.get(args.road, ""), "port": port,
            "backend_pid": backend.pid, "engine_pid": engine.pid, "godot": godot,
            "started": _dt.datetime.now().isoformat(timespec="seconds"), "window": window}
    _write(run / "meta.json", meta)
    try:
        boot = run / "state" / "0000.json"
        while time.time() - t0 < BOOT_TIMEOUT_S and not boot.is_file() and engine.poll() is None:
            time.sleep(0.5)
        if boot.is_file():
            print(f"started: backend on {port} (pid {backend.pid}), engine pid {engine.pid}")
            print(summary(run, 0))
        else:
            print(f"the engine wrote no boot state (exit {engine.poll()}); see {run / 'engine.log'}")
        sys.stdout.flush()
        if args.no_supervise:
            return 0
        engine.wait()
    finally:
        if not args.no_supervise:
            _close(run, backend, engine, t0)
    return 0


def _close(run: pathlib.Path, backend, engine, t0: float) -> None:
    import uxr3_action_probe as AP
    if engine.poll() is None:
        engine.terminate()
        try:
            engine.wait(timeout=20)
        except subprocess.TimeoutExpired:
            engine.kill()
    AP.stop_backend(backend)
    _write(run / "run.json", run_record(run, time.time() - t0, engine.returncode))
    print(f"closed: {run / 'run.json'}")


def run_record(run: pathlib.Path, wall_s: float | None = None, exit_code=None) -> dict:
    states = sorted((run / "state").glob("[0-9][0-9][0-9][0-9].json"))
    actions = []
    turn = ""
    for p in states:
        s = _read(p)
        req = {}
        inbox = run / "inbox" / p.name
        if inbox.is_file():
            req = _read(inbox)
        if s.get("turn"):
            turn = s["turn"]
        actions.append({"n": s.get("n"), "action": s.get("action"), "meant": req.get("meant", ""),
                        "ok": s.get("ok"), "error": s.get("error", ""), "turn": s.get("turn", ""),
                        "durations_ms": s.get("durations_ms", {})})
    errors = []
    engine_errors = []
    log = run / "engine.log"
    if log.is_file():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if SCRIPT_ERROR_RX.search(line):
                errors.append(line.strip()[:400])
            elif ENGINE_ERROR_RX.search(line):
                engine_errors.append(line.strip()[:400])
    meta = _read(run / "meta.json") if (run / "meta.json").is_file() else {}
    return {"road": meta.get("road"), "port": meta.get("port"), "turn_reached": turn,
            "turn_number": _turn_number(turn), "actions": actions, "n_actions": len(actions),
            "wall_s": round(wall_s, 1) if wall_s else None, "engine_exit": exit_code,
            "script_errors": errors, "n_script_errors": len(errors),
            "engine_errors": engine_errors, "n_engine_errors": len(engine_errors)}


def _turn_number(turn: str) -> int | None:
    m = re.search(r"Turn\s+(\d+)", turn or "", re.I)
    return int(m.group(1)) if m else None


# ── act ─────────────────────────────────────────────────────────────────────

def _next_n(run: pathlib.Path) -> int:
    nums = [int(p.stem) for p in (run / "inbox").glob("[0-9][0-9][0-9][0-9].json")]
    return (max(nums) + 1) if nums else 1


def _engine_alive(run: pathlib.Path) -> bool:
    if (run / "run.json").is_file():
        return False
    meta = run / "meta.json"
    if not meta.is_file():
        return False
    pid = int(_read(meta).get("engine_pid", 0))
    if pid <= 0:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             timeout=30, stdin=subprocess.DEVNULL).stdout
    except Exception:
        return True
    return str(pid) in out


def cmd_act(args) -> int:
    run = pathlib.Path(args.out).resolve()
    if not (run / "meta.json").is_file():
        raise SystemExit(f"no run at {run} (start it first)")
    action = " ".join(args.action).strip()
    if not action:
        raise SystemExit("act wants an action")
    verb = action.split()[0].lower()
    meant = (args.meant or "").strip()
    if verb == "type":
        if not meant:
            raise SystemExit("a typed line needs --meant: what you meant, as one of "
                             + ", ".join(GENERIC_FAMILIES)
                             + ", or \"other: <your words>\" — with the marshal if one "
                             "(e.g. --meant \"attack Ney\")")
        fam = _parse_meant(meant)["action"]
        if fam not in _families() and fam != "other":
            raise SystemExit(f"--meant: unknown family {fam!r}; use one of "
                             + ", ".join(GENERIC_FAMILIES) + ", or \"other: <your words>\"")
    n = _next_n(run)
    prev = run / "state" / f"{n - 1:04d}.json"
    t0 = time.time()
    while n > 1 and not prev.is_file() and time.time() - t0 < ACT_TIMEOUT_S:
        if not _engine_alive(run):
            break
        time.sleep(0.25)
    _write(run / "inbox" / f"{n:04d}.json",
           {"n": n, "action": action, "meant": meant,
            "written": _dt.datetime.now().isoformat(timespec="seconds")})
    state = run / "state" / f"{n:04d}.json"
    t0 = time.time()
    while not state.is_file():
        if time.time() - t0 > ACT_TIMEOUT_S:
            print(f"#{n:04d} {action}: no state after {ACT_TIMEOUT_S} s — the game is still working. "
                  f"Run `act --out {args.out} look` to wait for it and see the screen.")
            return 1
        if not _engine_alive(run) and not state.is_file():
            time.sleep(1.0)
            if not state.is_file():
                print(f"#{n:04d} {action}: THE GAME IS GONE (the engine exited). "
                      f"Last lines of the engine log:\n" + _log_tail(run, 25))
                return 2
        time.sleep(0.2)
    s = _read(state)
    with (run / "actions.log").open("a", encoding="utf-8", newline="\n") as f:
        f.write("\t".join([f"{n:04d}", _dt.datetime.now().isoformat(timespec="seconds"),
                           f"{time.time() - t0:.1f}s", action, meant,
                           "ok" if s.get("ok") else "ERROR: " + str(s.get("error", ""))]) + "\n")
    print(summary(run, n))
    return 0


def _log_tail(run: pathlib.Path, k: int) -> str:
    log = run / "engine.log"
    if not log.is_file():
        return "(no engine log)"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-k:])


def _new_script_errors(run: pathlib.Path) -> list:
    log = run / "engine.log"
    mark = run / "engine_log_offset.txt"
    if not log.is_file():
        return []
    start = int(mark.read_text()) if mark.is_file() else 0
    data = log.read_bytes()
    mark.write_text(str(len(data)))
    fresh = data[start:].decode("utf-8", errors="replace").splitlines()
    return [ln.strip()[:300] for ln in fresh if SCRIPT_ERROR_RX.search(ln)]


# ── the summary ─────────────────────────────────────────────────────────────

def _sig(sf: dict) -> str:
    return json.dumps([sf.get("lines", []), [(b.get("text"), b.get("disabled")) for b in sf.get("buttons", [])],
                       sf.get("scroll", [])], ensure_ascii=False)


def _centre(rect) -> str:
    return f"({int(rect[0] + rect[2] / 2)},{int(rect[1] + rect[3] / 2)})"


def _button_label(b: dict) -> str:
    text = (b.get("text") or "").replace("\n", " ").strip()
    kind = b.get("kind")
    if kind == "slider":
        r = b["rect"]
        return (f"[slider {b.get('value')} of {b.get('range')}, track x {int(r[0])}..{int(r[0] + r[2])}"
                f" at y {int(r[1] + r[3] / 2)}]")
    if kind == "icon":
        # S14G-I1 (Pre-Deploy S14h part 2, October 26, 2026): a bracketed glyph
        # link ([+], [-]) has no text; the engine lists it by its glyph, the
        # line it stands on and its measured rect, so `click +` / `click + gold`
        # names it and `click_at` has its centre.
        line = (b.get("on_line") or "").replace("\n", " ")[:60]
        return f"[icon: {b.get('glyph', '')}{' ' + line if line else ''} @{_centre(b['rect'])}]"
    if not text:
        text = "icon" + (f": {b['tooltip'][:60]}" if b.get("tooltip") else "") + f" @{_centre(b['rect'])}"
    if kind == "link":
        out = f"<{text}>"
    elif kind == "chip":
        out = "{" + text + "}"
    else:
        out = f"[{text}]"
    if b.get("disabled"):
        out += "(disabled" + (f": {b['tooltip'][:90]}" if b.get("tooltip") else "") + ")"
    if b.get("toggled") is True:
        out += "(on)"
    return out


def summary(run: pathlib.Path, n: int, width: int = 14000, live: bool = True) -> str:
    s = _read(run / "state" / f"{n:04d}.json")
    prev = None
    if n > 0 and (run / "state" / f"{n - 1:04d}.json").is_file():
        prev = _read(run / "state" / f"{n - 1:04d}.json")
    prev_sigs = {}
    if prev:
        for sf in prev.get("surfaces", []):
            prev_sigs[(sf["name"], sf["layer"])] = _sig(sf)
    out = []
    head = f"#{n:04d}  {s.get('action', '')}  ->  " + ("ok" if s.get("ok") else "ERROR: " + str(s.get("error", "")))
    out.append(head)
    if s.get("note"):
        out.append(f"  ({s['note']})")
    if s.get("candidates"):
        out.append("  candidates: " + " | ".join(
            f"#{i + 1} {_button_label(c)} on {c.get('surface')} @{_centre(c['rect'])}"
            for i, c in enumerate(s["candidates"][:20])))
    # Row PW (November 18, 2026 — "some screens bobble up and down"): a window
    # that moved AFTER it opened, while this action settled, and what moved.
    moves = s.get("settle_moves") or []
    if moves:
        by_what: dict = {}
        for m in moves:
            by_what.setdefault(m.get("what"), []).append(m)
        out.append(f"  MOVED WHILE SETTLING ({len(moves)}): " + " | ".join(
            f"{what} x{len(rows)} (frame {rows[0].get('frame')}: {rows[0].get('from')} -> {rows[-1].get('to')})"
            for what, rows in list(by_what.items())[:6]))
    # Row PW part 2: the enemy's moves were played on the map before the report opened.
    replay = s.get("replay") or {}
    if replay:
        out.append(f"  PLAYED ON THE MAP: {replay.get('moved', 0)} piece(s) marched; changed hands "
                   f"{replay.get('changed') or []}; plaques {replay.get('plaques') or []}"
                   + ("; skipped" if replay.get("skipped") else "")
                   + f"; frames {s.get('replay_frames') or []}")
    # Row PW ("a popup bigger than screen"): a window that reaches past the view.
    beyond = s.get("off_screen") or []
    if beyond:
        out.append(f"  PAST THE SCREEN ({len(beyond)}): " + " | ".join(
            f"{b.get('what')} {b.get('rect')} past {b.get('past')}" for b in beyond[:6]))
    f = s.get("factor", {})
    k = float(f.get("logical_per_view_px") or 0)
    out.append(f"view: {run / s.get('view', '')}   (a view-JPEG pixel x {k} = logical px; if your viewer "
               f"shows it 2000 px wide, x {round(k * 2560 / 2000, 4)}; screen {f.get('logical_size')} logical)")
    cl = s.get("command_line") or {}
    line = f"turn: {s.get('turn', '-')}"
    if cl:
        line += f"   command line: {cl.get('text', '')!r}" + (" (focused)" if cl.get("focused") else "") + \
                ("" if cl.get("editable", True) else " (disabled)")
    out.append(line)
    o = s.get("open", {})
    out.append("open: " + ", ".join(
        [f"screens={o.get('screens', [])}", f"pinned={o.get('pinned') or '-'}",
         f"popups={o.get('popups', [])}", f"region_panel={'yes' if o.get('region_panel') else 'no'}"]
        + ([f"other={o.get('other')}"] if o.get("other") else [])))
    reply = s.get("reply")
    if reply:
        out.append("reply: " + ("ok " if reply.get("success") else "") + str(reply.get("message", ""))[:1500])
    for sf in s.get("surfaces", []):
        key = (sf["name"], sf["layer"])
        tag = f"── {sf['name']} (layer {sf['layer']})" + ("" if sf.get("above_floor", True) else " [under a modal]")
        if sf.get("scroll"):
            tag += " [scrolled " + ", ".join(f"{int(v)} of {int(m)} px" for v, m in sf["scroll"]) + "]"
        if prev is not None and prev_sigs.get(key) == _sig(sf):
            out.append(tag + ": unchanged")
            continue
        out.append(tag + " ──")
        budget = 2600
        for ln in sf.get("lines", []):
            ln = ln.replace("\n", " / ")
            if len(ln) > 400:
                ln = ln[:400] + " …"
            if budget - len(ln) < 0:
                out.append("   … (more in the state file)")
                break
            budget -= len(ln)
            out.append("   " + ln)
        if sf.get("buttons"):
            labels = [_button_label(b) for b in sf["buttons"]]
            text = "  ".join(labels)
            if len(text) > 1800:
                text = text[:1800] + " …"
            out.append("   controls: " + text)
    new = s.get("terminal_new") or []
    if new:
        out.append("── command window, new lines ──")
        if len(new) > 80:
            out.append(f"   … ({len(new) - 80} earlier new lines: scroll the command window up, or read "
                       f"terminal_new in the state file)")
        for ln in new[-80:]:
            out.append("   " + ln[:600])
    elif s.get("terminal_tail"):
        out.append("── command window, last lines ──")
        for ln in s["terminal_tail"][-4:]:
            out.append("   " + ln[:300])
    m = s.get("map") or []
    pm = (prev or {}).get("map") or []
    if m:
        if prev is not None and [r["text"] for r in m] == [r["text"] for r in pm]:
            out.append(f"map: unchanged ({len(m)} labels)")
        else:
            places = [r for r in m if str(r.get("kind", "")).startswith("place")]
            pieces = [r for r in m if not str(r.get("kind", "")).startswith("place")]
            if places:
                out.append("map names: " + "  ".join(f"{r['text']}{_centre(r['rect'])}" for r in places[:90]))
            if pieces:
                out.append("map pieces: " + "  ".join(f"{r['text']}{_centre(r['rect'])}" for r in pieces[:60]))
    errs = _new_script_errors(run) if live else []
    if errs:
        out.append(f"engine: {len(errs)} new SCRIPT ERROR line(s): " + " || ".join(errs[:3]))
    text = "\n".join(out)
    if len(text) > width:
        text = text[:width] + "\n… (the rest is in " + str(run / "state" / f"{n:04d}.json") + ")"
    return text


# ── crop / row ──────────────────────────────────────────────────────────────

def cmd_crop(args) -> int:
    from PIL import Image
    run = pathlib.Path(args.out).resolve()
    s = _read(run / "state" / f"{args.n:04d}.json")
    k = float(s.get("factor", {}).get("physical_per_logical", 1.0))
    x, y, w, h = args.rect
    img = Image.open(run / "frames" / f"{args.n:04d}.png").convert("RGB")
    box = (int(x * k), int(y * k), int((x + w) * k), int((y + h) * k))
    crops = run / "crops"
    crops.mkdir(exist_ok=True)
    path = crops / f"{args.n:04d}_{int(x)}_{int(y)}_{int(w)}x{int(h)}.jpg"
    img.crop(box).save(path, quality=90)
    print(path)
    return 0


def cmd_row(args) -> int:
    run = pathlib.Path(args.out).resolve()
    st = run / "state" / f"{args.n:04d}.json"
    if not st.is_file():
        raise SystemExit(f"no action {args.n} in {run}")
    s = _read(st)
    rows_path = run / "rows.json"
    rows = _read(rows_path) if rows_path.is_file() else []
    row = {"id": len(rows) + 1, "source": "player", "turn": s.get("turn", ""),
           "turn_number": _turn_number(s.get("turn", "")), "action": args.n,
           "action_text": s.get("action", ""), "frame": s.get("view", ""),
           "did": args.did, "expected": args.expected, "saw": args.saw, "severity": args.severity}
    rows.append(row)
    _write(rows_path, rows)
    print(f"row {row['id']} filed ({args.severity}) against #{args.n:04d}")
    return 0


# ── stop ────────────────────────────────────────────────────────────────────

def cmd_stop(args) -> int:
    run = pathlib.Path(args.out).resolve()
    if (run / "run.json").is_file():
        print(f"already closed: {run / 'run.json'}")
        return 0
    if _engine_alive(run):
        n = _next_n(run)
        _write(run / "inbox" / f"{n:04d}.json", {"n": n, "action": "quit", "meant": ""})
    t0 = time.time()
    while not (run / "run.json").is_file() and time.time() - t0 < 120:
        time.sleep(0.5)
    if not (run / "run.json").is_file():
        # No supervisor (a --no-supervise start): close by hand.
        import uxr3_action_probe as AP  # noqa: F401
        meta = _read(run / "meta.json")
        for pid in (meta.get("engine_pid"), meta.get("backend_pid")):
            if pid:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                               stdin=subprocess.DEVNULL)
        _write(run / "run.json", run_record(run))
    print(json.dumps({k: v for k, v in _read(run / "run.json").items() if k != "actions"}, indent=1))
    return 0


# ── the judge ───────────────────────────────────────────────────────────────

def judge_run(run: pathlib.Path) -> dict:
    import unrehearsed_census as C
    rows = []
    unsent = []
    for st in sorted((run / "state").glob("[0-9][0-9][0-9][0-9].json")):
        s = _read(st)
        action = str(s.get("action", ""))
        if not action.lower().startswith("type "):
            continue
        if s.get("ok") is False:
            # S14e (October 24, 2026): a line typed while a modal held the
            # command line never reached the game (`_act_type` refuses before
            # any key: "the command line is not taking orders now"). It is
            # nothing for the judge — the conquest road's twelve read as
            # shrugs and honest refusals — and it is recorded apart.
            unsent.append({"n": s.get("n"), "turn": s.get("turn", ""), "line": action[5:],
                           "error": str(s.get("error", ""))[:200],
                           "popups": [x for x in (s.get("open") or {}).get("popups", [])
                                      if "(not modal)" not in str(x)]})
            continue
        inbox = run / "inbox" / st.name
        req = _read(inbox) if inbox.is_file() else {}
        meant = _parse_meant(req.get("meant", ""))
        reply = s.get("reply")
        if not reply:
            reply = {"message": "\n".join(s.get("terminal_new") or []), "success": None}
        if meant["action"] == "question":
            cls = C.classify_question(reply)
        elif meant["action"] == "other":
            cls = "unjudged_other"
        else:
            cls = C.classify_order({"action": meant["action"], "marshal": meant["marshal"]}, reply)
        rows.append({"n": s.get("n"), "turn": s.get("turn", ""), "line": action[5:],
                     "meant": req.get("meant", ""), "class": cls,
                     "success": reply.get("success"), "reply": str(reply.get("message", ""))[:600]})
    counts: dict = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    p1 = [r for r in rows if r["class"] in C.PROXY_CLASSES]
    return {"lines": len(rows), "classes": counts, "p1": p1, "rows": rows,
            "unsent": unsent, "n_unsent": len(unsent)}


def cmd_judge(args) -> int:
    run = pathlib.Path(args.out).resolve()
    record = judge_run(run)
    _write(run / "judge.json", record)
    print(json.dumps({"lines": record["lines"], "classes": record["classes"],
                      "p1": [(r["n"], r["line"], r["class"]) for r in record["p1"]],
                      "unsent": [(r["n"], r["line"], r["popups"]) for r in record["unsent"]]}, indent=1,
                     ensure_ascii=False))
    return 0


def merged_rows(run: pathlib.Path) -> list:
    """The player's rows, with the judge's P1s merged in: a judged line the
    player also filed raises that row to P1 and names the class; any other
    judged P1 is a row by itself."""
    rows = _read(run / "rows.json") if (run / "rows.json").is_file() else []
    rows = [dict(r) for r in rows]
    record = judge_run(run)
    for j in record["p1"]:
        mine = [r for r in rows if r.get("action") == j["n"]]
        if mine:
            for r in mine:
                r["judge"] = j["class"]
                r["severity_player"] = r.get("severity")
                r["severity"] = "P1"
            continue
        st = _read(run / "state" / f"{j['n']:04d}.json")
        rows.append({"id": len(rows) + 1, "source": "judge", "turn": j["turn"],
                     "turn_number": _turn_number(j["turn"]), "action": j["n"],
                     "action_text": "type " + j["line"], "frame": st.get("view", ""),
                     "did": f"typed {j['line']!r}, meaning {j['meant']!r}",
                     "expected": f"the order read as {j['meant']!r}",
                     "saw": j["reply"], "severity": "P1", "judge": j["class"]})
    return rows


def cmd_export(args) -> int:
    """The run's records into the repository (`docs/audits/dd_b/<road>/`):
    actions.log, rows.json (the judge's P1s merged), run.json, judge.json,
    meta.json, the player's notes, every action's summary, and each cited
    frame as a JPEG crop (1600 wide) — never the full PNGs."""
    import shutil
    from PIL import Image
    run = pathlib.Path(args.out).resolve()
    dest = (REPO / args.to).resolve() if not pathlib.Path(args.to).is_absolute() else pathlib.Path(args.to)
    (dest / "frames").mkdir(parents=True, exist_ok=True)
    for name in ("actions.log", "run.json", "meta.json", "player_notes.md"):
        if (run / name).is_file():
            text = (run / name).read_text(encoding="utf-8").replace("\r\n", "\n")
            if name == "meta.json":
                meta = json.loads(text)
                meta.pop("godot", None)
                text = json.dumps(meta, indent=1, ensure_ascii=False)
            (dest / name).write_text(text, encoding="utf-8", newline="\n")
    judged = judge_run(run)
    _write(dest / "judge.json", judged)
    rows = merged_rows(run)
    _write(dest / "rows.json", rows)
    states = sorted(int(p.stem) for p in (run / "state").glob("[0-9][0-9][0-9][0-9].json"))
    with (dest / "summaries.md").open("w", encoding="utf-8", newline="\n") as f:
        for n in states:
            text = summary(run, n, live=False).replace(str(run), "<run>")
            f.write("```\n" + text + "\n```\n\n")
    cited = sorted({int(r["action"]) for r in rows if r.get("action") is not None})
    for n in cited:
        src = run / "frames" / f"{n:04d}_view.jpg"
        if not src.is_file():
            continue
        with Image.open(src) as im:
            w, h = im.size
            im.convert("RGB").resize((1600, int(h * 1600 / w)), Image.LANCZOS).save(
                dest / "frames" / f"{n:04d}.jpg", quality=72)
    for crop in sorted((run / "crops").glob("*.jpg")) if (run / "crops").is_dir() else []:
        n = int(crop.name[:4]) if crop.name[:4].isdigit() else -1
        if n in cited:
            shutil.copyfile(crop, dest / "frames" / ("crop_" + crop.name))
    print(f"exported {len(states)} actions, {len(rows)} rows, {len(cited)} frames -> {dest}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--road", required=True, choices=sorted(ROADS))
    p.add_argument("--out", required=True)
    p.add_argument("--port", type=int, default=8006)
    p.add_argument("--godot")
    p.add_argument("--no-supervise", action="store_true", help="return after the boot (tests)")
    p.add_argument("--beside-headless", action="store_true",
                   help="count WINDOWED engines only: headless ones may run beside this one "
                        "(the suite's lanes; a measure leaves this off)")
    p.set_defaults(fn=cmd_start)
    p = sub.add_parser("act")
    p.add_argument("--out", required=True)
    p.add_argument("--meant", default="")
    p.add_argument("action", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_act)
    p = sub.add_parser("crop")
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--rect", type=float, nargs=4, required=True, metavar=("X", "Y", "W", "H"))
    p.set_defaults(fn=cmd_crop)
    p = sub.add_parser("row")
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--severity", required=True, choices=["P1", "P2", "P3"])
    p.add_argument("--did", required=True)
    p.add_argument("--expected", required=True)
    p.add_argument("--saw", required=True)
    p.set_defaults(fn=cmd_row)
    p = sub.add_parser("stop")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_stop)
    p = sub.add_parser("judge")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_judge)
    p = sub.add_parser("export")
    p.add_argument("--out", required=True)
    p.add_argument("--to", required=True)
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("summary")
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, required=True)
    p.set_defaults(fn=lambda a: print(summary(pathlib.Path(a.out).resolve(), a.n)) or 0)
    args = ap.parse_args(argv)
    # S14c part 4: run in the background (as `start` must be) stdout is a file
    # in the Windows code page, and the first summary's "—" raised mid-print —
    # the supervisor's `finally` then closed the engine and the backend.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
