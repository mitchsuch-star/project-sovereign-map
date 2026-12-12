"""Row FUN, Session FUN-4 — the turn diet's measure M1, read on the REAL client.

THE RULES, written December 8, 2026 BEFORE any data (the baseline included):

M1. A hands-off campaign on the historical seed, ten End Turns, every battle
    card left to its marshal (the playtest driver's policy, `settle_turn_cards`),
    at the user's own setup (Interface Scale 1.8 on 5120 x 1377):
    (a) every turn's REPORT is at most five lines: the lines of the End Turn
        box above its fold (the box's title is the window's, not a line), and
        the log prints no more than those five lines and one line that names
        where the full report is read;
    (b) besides the report box, a POPUP is a modal window (or a screen) that
        opens by itself between the End Turn press and the moment the main
        screen stands with no modal open; each opening counts once. The battle
        window is the battle itself: counted apart and reported, never a
        popup. The median turn has at most one popup, and at least 8 of the 10
        turns have at most one;
    (c) each turn's count and kinds are reported, and the count WITH the box
        beside it.
    The baseline (today's tree, before FUN-4) is read with this same tool and
    reported beside the after; neither run is re-rolled to suit the rule.

How a turn is played (the same every run): press End Turn (press it again when
the first press only asked, "corps stand in peril"); then, until the main
screen stands with no modal open, answer the topmost window as a player who
gives no orders would: a battle card -> "Leave it to <marshal>", the battle
played to its end (a press on the field) and Close; the report box -> Continue;
any other window -> the first of continue / close / dismiss / acknowledge / ok
/ later / proceed / insist / fight to the last (the client walks' own pick,
`tests/test_dd_b_the_client_hands.py::_ANSWERS`); a window with none of those
is closed with Escape and said in the record.

Usage (alone — never beside another window test; the machine kept awake):
    .venv/Scripts/python.exe tools/fun4_turn_walk.py --label baseline --out <dir>
Writes <dir>/walk.json (every turn's record) and <dir>/walk.md (the table).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import statistics
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import dd_b_play as P  # noqa: E402

ANSWERS = ("continue", "close", "dismiss", "acknowledge", "ok", "later", "proceed", "insist",
           "fight to the last")
REPORT = "enemy_phase"
BATTLE = "battle_diorama"
TURNS = 10
REPORT_MAX = 5
POPUP_MEDIAN_MAX = 1
POPUP_TURNS_AT_MOST_ONE = 8


def act(run: pathlib.Path, action: str, meant: str = "") -> dict:
    argv = ["act", "--out", str(run)] + (["--meant", meant] if meant else []) + [action]
    code = P.main(argv)
    if code != 0:
        raise RuntimeError(f"{action}: act returned {code}")
    n = P._next_n(run) - 1
    return json.loads((run / "state" / f"{n:04d}.json").read_text(encoding="utf-8"))


def modal(state: dict) -> list:
    return [p for p in state.get("open", {}).get("popups", []) if "(not modal)" not in p]


def surface(state: dict, name: str) -> dict:
    return next((s for s in state.get("surfaces", []) if s.get("name") == name), {})


def faces(state: dict, name: str) -> list:
    return [str(b["text"]) for b in surface(state, name).get("buttons", [])]


def battle_lines(state: dict) -> list:
    return [str(x) for x in surface(state, "BattleDiorama").get("lines", [])]


def pick_answer(state: dict):
    floor = int(state.get("modal_floor", -10 ** 6))
    live = [b for b in state.get("buttons", [])
            if int(b["layer"]) >= floor and not b.get("disabled") and b.get("kind") != "slider"]
    for word in ANSWERS:
        hit = next((b for b in live if b["text"].strip().lower().startswith(word)), None)
        if hit:
            return hit, live
    return None, live


def click_centre(run: pathlib.Path, rect) -> dict:
    return act(run, f"click_at {int(rect[0] + rect[2] / 2)} {int(rect[1] + rect[3] / 2)}")


def report_surface(state: dict) -> dict:
    """The End Turn box's surface: the one whose lines carry its title."""
    for s in state.get("surfaces", []):
        lines = [str(x) for x in s.get("lines", [])]
        if any(x.startswith("THE ENEMY'S MOVES") or x.startswith("ENEMY PHASE") for x in lines):
            return s
    return {}


def is_report_line(line: str) -> bool:
    """A line the rule counts: above the fold, so neither the window's title nor
    the fold's own link ("▸ +2 more · …" folded, "▾ Fold it again" open — the
    fold itself, not a line above it). FUN4-29: the first counts of December 8
    left the link in, against this docstring; `--recount` re-reads them."""
    if line.startswith("THE ENEMY'S MOVES") or line.startswith("ENEMY PHASE"):
        return False
    return not (line.startswith("▸") or line.startswith("▾"))


def box_lines(s: dict) -> list:
    """The box's lines as a reader meets them: every non-blank line of its texts,
    the window's title and the fold's own link left out."""
    out = []
    for text in s.get("lines", []):
        for line in str(text).split("\n"):
            line = line.strip()
            if line and is_report_line(line):
                out.append(line)
    return out


def recount(out: pathlib.Path) -> int:
    """Re-read a finished walk under `is_report_line` (no engine): each turn
    keeps what was counted first as `box_lines_as_first_counted`."""
    path = out / "walk.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    turns = data["turns"]
    for t in turns:
        first = t.get("box_lines_as_first_counted", t["box_lines"])
        t["box_lines_as_first_counted"] = first
        t["box_lines"] = [x for x in first if is_report_line(str(x))]
    v = verdict(turns)
    data["verdict"] = v
    data["recounted"] = "FUN4-29: the fold's own link left out, as the rule says"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    note = ("\nrecounted (FUN4-29): the fold's own link left out, as the rule says; first counted "
            f"{[len(t['box_lines_as_first_counted']) for t in turns]}\n")
    md = table(data.get("label", ""), turns, v) + note + (f"\nstopped: {data['error']}\n" if data.get("error") else "")
    (out / "walk.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


class Turn:
    def __init__(self, k: int):
        self.rec = {"turn": k, "popups": [], "screens": [], "battles": 0, "battle_cards": 0,
                    "box": None, "box_lines": [], "log_lines": 0, "log_unread": False,
                    "answers": [], "notes": [], "frames": {}, "label_before": "", "label_after": ""}
        self._open: set = set()

    def saw(self, state: dict) -> None:
        n = state.get("terminal_new_count")
        if isinstance(n, int) and n >= 0:
            self.rec["log_lines"] += n
        else:
            self.rec["log_unread"] = True
        now = set(modal(state))
        for name in sorted(now - self._open):
            if name == BATTLE:
                self.rec["battles"] += 1
            elif name == REPORT:
                self.rec["box"] = True
            else:
                self.rec["popups"].append(name)
        self._open = now
        for scr in state.get("open", {}).get("screens", []):
            if scr not in self.rec["screens"]:
                self.rec["screens"].append(scr)


def play_battle(run: pathlib.Path, state: dict, turn: Turn) -> dict:
    """A battle window: a card is left to its marshal; the day is played to its
    end by a press on the field, then Close (Escape if no Close comes)."""
    width, height = state["factor"]["logical_size"]
    on_field = f"click_at {int(width * 0.25)} {int(height * 0.36)}"
    leave = next((f for f in faces(state, "BattleDiorama") if f.startswith("Leave it to ")), None)
    if leave and "YOUR ORDER OF BATTLE" in battle_lines(state):
        turn.rec["battle_cards"] += 1
        turn.rec["answers"].append(f"battle card: {leave}")
        state = act(run, f"click {leave}")
        turn.saw(state)
    for _ in range(8):
        if "Close" in faces(state, "BattleDiorama") or BATTLE not in modal(state):
            break
        state = act(run, on_field)
        turn.saw(state)
    if BATTLE in modal(state):
        if "Close" in faces(state, "BattleDiorama"):
            turn.rec["answers"].append("battle: Close")
            state = act(run, "click Close")
        else:
            turn.rec["answers"].append("battle: Escape (no Close came)")
            state = act(run, "key Escape")
        turn.saw(state)
    return state


def play_turn(run: pathlib.Path, k: int) -> dict:
    turn = Turn(k)
    before = act(run, "look")
    turn.rec["label_before"] = str(before.get("turn", ""))
    state = act(run, "click End Turn", meant="end_turn")
    turn.saw(state)
    if not modal(state) and str(state.get("turn", "")) == turn.rec["label_before"]:
        turn.rec["notes"].append("the first press asked again")
        state = act(run, "click End Turn")
        turn.saw(state)
    stuck = 0
    for _ in range(40):
        m = modal(state)
        if not m and state.get("scene") == "main":
            break
        if BATTLE in m and not (REPORT in m and report_surface(state)):
            state = play_battle(run, state, turn)
            continue
        if REPORT in m:
            s = report_surface(state)
            if s and turn.rec["box_lines"] == []:
                turn.rec["box_lines"] = box_lines(s)
                turn.rec["frames"]["box"] = state.get("view", "")
        pick, live = pick_answer(state)
        if pick is None:
            stuck += 1
            turn.rec["notes"].append(f"no answer on {m}: {[b['text'] for b in live][:12]} -> Escape")
            state = act(run, "key Escape")
            turn.saw(state)
            if stuck >= 3:
                turn.rec["notes"].append("left standing after three Escapes")
                break
            continue
        turn.rec["answers"].append(f"{m}: {pick['text']}")
        state = click_centre(run, pick["rect"])
        turn.saw(state)
    after = act(run, "look")
    turn.rec["label_after"] = str(after.get("turn", ""))
    turn.rec["frames"]["after"] = after.get("view", "")
    log_clause(turn, after)
    return turn.rec


HEAD_TITLE = "What changed for you"
HEAD_DOOR = "The whole morning report"


def log_clause(turn: Turn, state: dict) -> None:
    """Rule (a)'s second half, as written: of the report, the log prints no more
    than its five lines and ONE line naming where the full report is read. Read
    from the log's tail at the turn's end: the lines between the report's title
    line and its door line (`main._say_the_head`). None when the tail does not
    hold the title (said in the record, never guessed)."""
    tail = [str(x) for x in (state.get("terminal_tail") or [])]
    turn.rec["log_tail"] = tail
    at = max((i for i, x in enumerate(tail) if HEAD_TITLE in x), default=None)
    if at is None:
        turn.rec["log_report_lines"] = None
        turn.rec["log_door"] = False
        return
    door = next((i for i in range(at + 1, len(tail)) if HEAD_DOOR in tail[i]), None)
    turn.rec["log_door"] = door is not None
    end = door if door is not None else len(tail)
    turn.rec["log_report_lines"] = sum(1 for x in tail[at + 1:end] if x.strip())


def verdict(turns: list) -> dict:
    counts = [len(t["popups"]) + len(t["screens"]) for t in turns]
    with_box = [c + (1 if t["box"] else 0) for c, t in zip(counts, turns)]
    report = [len(t["box_lines"]) for t in turns]
    log_report = [t.get("log_report_lines") for t in turns]
    log_ok = bool(turns) and all(n is not None and n <= REPORT_MAX and t.get("log_door")
                                 for n, t in zip(log_report, turns))
    return {
        "log_report_lines_per_turn": log_report,
        "log_door_per_turn": [bool(t.get("log_door")) for t in turns],
        "m1a_log_met": log_ok,
        "popups_per_turn": counts,
        "popups_with_box": with_box,
        "median_popups": statistics.median(counts) if counts else None,
        "turns_at_most_one": sum(1 for c in counts if c <= 1),
        "report_lines_per_turn": report,
        "log_lines_per_turn": [t["log_lines"] for t in turns],
        "battles_per_turn": [t["battles"] for t in turns],
        "m1a_met": bool(report) and all(n <= REPORT_MAX for n in report),
        "m1b_met": bool(counts) and statistics.median(counts) <= POPUP_MEDIAN_MAX
        and sum(1 for c in counts if c <= 1) >= POPUP_TURNS_AT_MOST_ONE,
    }


def table(label: str, turns: list, v: dict) -> str:
    rows = [f"# FUN-4 M1 — {label}", "",
            "| turn | report lines (box) | log lines | popups (kinds) | screens | battles (cards) | notes |",
            "|---|---|---|---|---|---|---|"]
    for t in turns:
        rows.append(f"| {t['label_before']} | {len(t['box_lines'])} | "
                    f"{t['log_lines']}{' (part unread)' if t['log_unread'] else ''} | "
                    f"{len(t['popups'])} ({', '.join(t['popups']) or '—'}) | {', '.join(t['screens']) or '—'} | "
                    f"{t['battles']} ({t['battle_cards']}) | {'; '.join(t['notes'])[:200]} |")
    rows += ["", f"median popups {v['median_popups']}, turns at most one {v['turns_at_most_one']}/{len(turns)}, "
             f"popups with the box {v['popups_with_box']}",
             f"the log's report lines {v.get('log_report_lines_per_turn')}, its door "
             f"{v.get('log_door_per_turn')} — the log clause: {'MET' if v.get('m1a_log_met') else 'MISSED'}",
             f"M1(a) report <= {REPORT_MAX} every turn: {'MET' if v['m1a_met'] else 'MISSED'}; "
             f"M1(b) median <= {POPUP_MEDIAN_MAX} and >= {POPUP_TURNS_AT_MOST_ONE}/10 at most one: "
             f"{'MET' if v['m1b_met'] else 'MISSED'}"]
    return "\n".join(rows) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label")
    ap.add_argument("--out", required=True)
    ap.add_argument("--recount", action="store_true",
                    help="re-read <out>/walk.json under the rule's count; no engine")
    ap.add_argument("--turns", type=int, default=TURNS)
    ap.add_argument("--scale", default="1.8")
    ap.add_argument("--window", default="5120x1377")
    ap.add_argument("--godot", default=P.GODOT_DEFAULT)
    args = ap.parse_args(argv)
    out = pathlib.Path(args.out).resolve()
    if args.recount:
        return recount(out)
    if not args.label:
        ap.error("--label is required for a walk")
    out.mkdir(parents=True, exist_ok=True)
    run = out / "run"
    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    env.update({"DD_B_UI_SCALE": args.scale, "DD_B_WINDOW": args.window, "INK_IRON_FIELD": "1"})
    log = (out / "start.log").open("w", encoding="utf-8")
    sup = subprocess.Popen([sys.executable, "-X", "utf8", str(REPO / "tools" / "dd_b_play.py"), "start",
                            "--road", "diplomacy", "--out", str(run), "--godot", args.godot],
                           cwd=str(REPO), env=env, stdout=log, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL)
    turns: list = []
    error = ""
    try:
        t0 = time.time()
        while not (run / "state" / "0000.json").is_file():
            if sup.poll() is not None:
                raise RuntimeError((out / "start.log").read_text(encoding="utf-8")[-3000:])
            if time.time() - t0 > 300:
                raise RuntimeError("the engine never booted")
            time.sleep(0.5)
        state = act(run, "look")
        texts = " ".join(str(b.get("text", "")) for b in state.get("buttons", []))
        if "Looks right" in texts:
            state = act(run, "click Looks right")
            texts = " ".join(str(b.get("text", "")) for b in state.get("buttons", []))
        begin = next((str(b["text"]) for b in state.get("buttons", [])
                      if str(b.get("text", "")).startswith("Begin")), "Begin")
        act(run, f"click {begin}")
        act(run, "key Escape")
        for k in range(1, args.turns + 1):
            rec = play_turn(run, k)
            turns.append(rec)
            (out / "walk.json").write_text(json.dumps({"label": args.label, "turns": turns}, indent=1,
                                                      ensure_ascii=False), encoding="utf-8")
            print(f"[fun4 walk] turn {k}: box {len(rec['box_lines'])} lines, log {rec['log_lines']}, "
                  f"popups {rec['popups']}, battles {rec['battles']}", flush=True)
    except Exception as exc:  # noqa: BLE001 - said in the record, never swallowed
        error = repr(exc)
        print("[fun4 walk] stopped:", error, flush=True)
    finally:
        try:
            if sup.poll() is None:
                P.main(["stop", "--out", str(run)])
                sup.wait(timeout=180)
        finally:
            if sup.poll() is None:
                sup.terminate()
                meta = run / "meta.json"
                if meta.is_file():
                    for pid in (json.loads(meta.read_text(encoding="utf-8")).get(k)
                                for k in ("engine_pid", "backend_pid")):
                        if pid:
                            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                                           stdin=subprocess.DEVNULL)
    v = verdict(turns)
    run_json = run / "run.json"
    result = {"label": args.label, "turns": turns, "verdict": v, "error": error,
              "run": json.loads(run_json.read_text(encoding="utf-8")) if run_json.is_file() else {}}
    (out / "walk.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "walk.md").write_text(table(args.label, turns, v) + (f"\nstopped: {error}\n" if error else ""),
                                 encoding="utf-8")
    print(table(args.label, turns, v))
    return 0 if not error else 1


if __name__ == "__main__":
    sys.exit(main())
