"""Row FUN, Session FUN-B2 — "the order of battle and the hand": have the real
conversation of a battle that waits with the real game, play it in the real
battle window by pressing the panel's own buttons, and check what the window
showed.

    .venv/Scripts/python.exe tools/funb2_hand_walk.py --stage <dir>
        orders the opening battle (Ney on Mack, the 1805 board the game holds,
        the field up) through the real `/command` and answers it through the
        real `/battle_hand`, once for each scene below; writes each
        conversation — what was pressed, what the window must send, what the
        game answered — to <dir>/<scene>.json (and manifest.json).
    .venv/Scripts/python.exe tools/funb2_hand_walk.py --walk <dir> --out <dir>
        [--windowed] [--size 1600x900] [--scale 1.0] [--time-scale 6]
        plays every scene in `scenes/battle_field.tscn`
        (tools/funb2_hand_probe.gd, one engine start), checks the claims below
        against the engine's own record, and writes <out>/walk_record.json
        (and a frame of the card, of every hour, of every stop and of the end,
        when a window renders).

The window is parked off the desktop (5200,20); nothing is typed or clicked on
the user's screen. THIS PARENT RUNS PLAIN.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECT = ROOT / "godot-client" / "project-sovereign"
PROBE = "../../tools/funb2_hand_probe.gd"
GODOT_DEFAULT = r"C:\Users\User\Downloads\Godot_v4.4.1-stable_win64.exe\Godot_v4.4.1-stable_win64.exe"
SEEDS = ("austerlitz", "marengo", "ulm", "jena", "wagram", "lodi", "historical")
ORDER = "Ney, attack Mack"
KNOWN_AT_QUIT = ("resources still in use at exit", "ObjectDB instances leaked at exit")
KEPT = ("success", "message", "battle_hand", "battle_diorama", "battle_hand_done")   # FUN-B4: the turn's battle
# The word in front of each of the staff's warnings on the card (`battle_hand.gd`
# WARNING_WORD — row FUN, FUN-4, December 8, 2026: it was a bare "! ").
WARNED = "Warning: "


def godot() -> str:
    return os.environ.get("GODOT_BIN") or GODOT_DEFAULT


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


# ── the conversations ───────────────────────────────────────────────────────

class Talk:
    """One battle that waits, answered as the panel's buttons answer it."""

    def __init__(self, M, client, snap, before=None, order=None):
        from backend.commands import parse_preview
        from backend.commands.parser import CommandParser
        from backend.models.world_state import WorldState
        self.client = client
        self.undo = None
        with _quiet():
            M._set_active_world(WorldState.from_dict(json.loads(snap)))
            M.parser = CommandParser(use_real_llm=False)
            if before is not None:
                self.undo = before(M)             # FUN-B3: the board set before the order
        parse_preview.invalidate()
        random.seed(1805)
        # (FUN-B4: a battle that comes in the turn is had by pressing End Turn)
        reply = self._post("/command", {"command": order or ORDER, "typed": True})
        self.block = reply.get("battle_hand") or {}
        self.steps = [{"answer": {k: reply[k] for k in KEPT if k in reply}}]
        self.seats = {c["name"]: c["seat"] for c in self.block.get("corps", [])}
        self.weight = self.mode = ""
        self.last = reply
        self.gun_places = {}
        self._read_guns()

    def _read_guns(self) -> None:
        """FUN-B5: the place of each gun corps the card asks about — read off every
        card the game sends, as the panel reads it (`battle_hand.gd` `show_card`)."""
        if self.block.get("state") == "card":
            self.gun_places = {g["name"]: g["place"] for g in self.block.get("guns") or []
                               if g.get("choices")}

    def _post(self, path, body):
        with _quiet():
            return self.client.post(path, json=body).json()

    @property
    def lead(self) -> str:
        return str(self.block.get("lead_shown", ""))

    def waits(self) -> bool:
        return bool(self.last.get("battle_hand"))

    def state(self) -> str:
        return str(self.block.get("state", "")) if self.waits() else ""

    def card(self) -> dict:
        card = {"seats": dict(self.seats), "weight": self.weight, "mode": self.mode}
        if self.gun_places:
            card["guns"] = dict(self.gun_places)      # FUN-B5: as the panel sends it (`_card`)
        return card

    def _say(self, press, body) -> dict:
        if self.block.get("battle_id"):
            # (FUN-B4: the window names its battle on every answer — `battle_hand.gd` `_on_act`)
            body = dict(body, battle_id=self.block["battle_id"])
        reply = self._post("/battle_hand", body)
        self.steps.append({"press": press, "request": body,
                           "answer": {k: reply[k] for k in KEPT if k in reply}})
        if reply.get("battle_hand"):
            self.block = reply["battle_hand"]
            self._read_guns()
            if self.block.get("state") == "card":
                # (FUN-B5: a gun corps brought up or sent back changes the roll of
                # corps — the card's seats are read again, as the panel reads them)
                self.seats = {c["name"]: c["seat"] for c in self.block.get("corps", [])}
        self.last = reply
        return reply

    def guns(self, corps, place):
        """FUN-B5: a gun corps is given its place on the card — "edge" (kept next
        door) or a part of the line it stands behind."""
        self.gun_places[corps] = place
        return self._say([["guns", corps, place]], {"action": "look", "card": self.card()})

    def seat(self, corps, place):
        """The panel's own rule: the card exchanges places — the corps that
        held the place takes the one left (the Guard never; a late corps'
        place is only where it goes in)."""
        rows = {c["name"]: c for c in self.block.get("corps", [])}
        was = self.seats.get(corps, "")
        if rows[corps].get("late"):
            self.seats[corps] = place
        else:
            other = next((name for name, c in rows.items()
                          if name != corps and not c.get("guard") and not c.get("late")
                          and self.seats.get(name) == place), None)
            assert other is not None and not rows[corps].get("guard"), (corps, place, self.seats)
            self.seats[other] = was
            self.seats[corps] = place
        return self._say([["seat", corps, place]], {"action": "look", "card": self.card()})

    def plan(self, weight, mode):
        press = ["plan", weight, (mode if weight else "")]
        self.weight, self.mode = weight, (mode if weight else "")
        return self._say([press], {"action": "look", "card": self.card()})

    def fight(self, by="buttons"):
        press = [["answer", "fight"]] if by == "buttons" else [["key", "enter"]]
        return self._say(press, {"action": "fight", "card": self.card()})

    def can(self, word, part) -> bool:
        return any(o["word"] == word and o["part"] == part and o["ok"] for o in self.block.get("offer", []))

    def does(self, part) -> str:
        """What the commander of our wing does as the stop stands ("press", "hold", ...)."""
        now = ((self.block.get("record") or {}).get("hand") or {}).get("now") or {}
        mine = str(self.block.get("player_side") or "attacker")       # FUN-B4: a defender's wings
        row = ((now.get("wings") or {}).get(mine) or {}).get(part) or ["", ""]
        return str(row[1])

    def first(self, *words):
        """The first of these words that can be given at this stop, with its wing."""
        for word in words:
            for part in ("left", "centre", "right"):
                if self.can(word, part):
                    return word, part
        return None

    def word(self, word, part, by="buttons"):
        if by == "field":
            press = [["kind", word], ["field", part]]
        elif by == "keys":
            kinds = [k["word"] for k in self.block.get("kinds", []) if k.get("parts")]
            # (FUN-B4: the wings are laid as the player sees them — a defender's own
            # left, the field's right, is the first digit)
            order = (("right", "centre", "left") if self.block.get("player_side") == "defender"
                     else ("left", "centre", "right"))
            press = [["key", str(kinds.index(word) + 1)],
                     ["key", str(order.index(part) + 1)]]
        else:
            press = [["kind", word], ["part", part]]
        return self._say(press, {"action": "word", "word": {"word": word, "part": part}})

    def go_on(self, by="buttons"):
        press = [["answer", "stand"]] if by == "buttons" else [["key", "enter"]]
        return self._say(press, {"action": "word", "word": {"word": "stand", "part": ""}})

    def break_off(self):
        return self._say([["answer", "break_off"]],
                         {"action": "word", "word": {"word": "break_off", "part": ""}})

    def leave(self):
        if self.state() == "card":
            return self._say([["answer", "leave"]], {"action": "leave", "card": self.card()})
        return self._say([["answer", "leave"]], {"action": "leave"})

    def cancel(self):
        return self._say([["answer", "cancel"]], {"action": "cancel"})

    def to_the_end(self):
        for _ in range(4):
            if not self.waits():
                break
            self.go_on()


def _scene_hand(talk: Talk) -> str:
    """The whole of it: a seat changed, a plan set and taken back, the first
    round, a word at each stop (a wing's own each time), on to the end."""
    talk.seat("Davout", "left")
    talk.plan("right", "attack")
    talk.plan("", "")
    talk.fight()
    said = []
    for wanted in (("horse", "reserve", "hold"), ("back", "hold")):
        if not talk.waits():
            break
        # a word to a wing goes to one that PRESSES first (the change is then
        # seen at once: a bold man told to hold steps back), each wing once
        pressing = [part for part in ("centre", "right", "left") if talk.does(part) == "press"]
        parts = pressing + [p for p in ("left", "centre", "right") if p not in pressing]
        pick = next(((w, p) for w in wanted for p in parts
                     if talk.can(w, p) and p not in [q for _w, q in said]), None)
        if pick:
            talk.word(*pick)
            said.append(pick)
        talk.go_on()
    talk.to_the_end()
    talk.words = said
    return f"a seat changed, a plan set and taken back, {len(said)} word(s) given: {said}"


def _scene_guard(talk: Talk) -> str:
    """The Guard, kept for the second stop and sent in at the centre."""
    talk.fight()
    talk.go_on()
    talk.words = []
    if talk.waits() and talk.can("guard", "centre"):
        talk.word("guard", "centre")
        talk.words = [("guard", "centre")]
    talk.to_the_end()
    return "no word at the first stop; the Guard sent in at the centre at the second"


def _scene_leave(talk: Talk) -> str:
    talk.leave()
    return "left to the lead from the card: the whole day in one press"


def _scene_cancel(talk: Talk) -> str:
    talk.cancel()
    return "called off from the card"


def _scene_break(talk: Talk) -> str:
    talk.fight()
    talk.break_off()
    return "the attack broken off at the first stop"


def _scene_field(talk: Talk) -> str:
    talk.fight()
    pick = talk.first("hold", "back")
    talk.word(pick[0], pick[1], by="field")
    talk.leave()
    return f"a wing named by a click on the field ({pick}), then the rest left to the lead"


def _scene_keys(talk: Talk) -> str:
    talk.fight(by="keys")
    pick = talk.first("hold", "back")
    talk.word(pick[0], pick[1], by="keys")
    talk.go_on(by="keys")
    talk.to_the_end()
    return f"the keyboard: Enter fights, digits give {pick}, Enter goes on"


SCENES = {
    "hand": _scene_hand,
    "guard": _scene_guard,
    "leave": _scene_leave,
    "cancel": _scene_cancel,
    "break": _scene_break,
    "field": _scene_field,
    "keys": _scene_keys,
}


def _stops_seen(talk: Talk) -> list:
    return [s["answer"]["battle_hand"]["stop"] for s in talk.steps
            if (s["answer"].get("battle_hand") or {}).get("state") == "stop"]


# what a scene's conversation must show to be kept (else the next seed is tried)
WANTED = {
    "hand": lambda talk: {1, 2} <= set(_stops_seen(talk)) and len(getattr(talk, "words", [])) == 2,
    "guard": lambda talk: {1, 2} <= set(_stops_seen(talk)) and getattr(talk, "words", []) == [("guard", "centre")],
}


def stage(out_dir: pathlib.Path, names, roads: bool = False, scenes=None, wanted=None,
          prepare=None, order=None, seeds=None, gun_corps: bool = False, share: bool = False) -> dict:
    """The conversations, had with the real `/command` and `/battle_hand`.
    Row FUN, FUN-B3: this walk is FUN-B2's — its conversations are staged with
    FUN-B3's rules held DOWN (`funb1_field_walk.before_the_roads`) unless
    `roads` is passed; `scenes` / `wanted` / `prepare` let the roads' own walk
    (`tools/funb3_roads_walk.py`) stage its scenes through this same road
    (`prepare[name](M)` sets the board before the order; it returns what to
    undo it with, or None). Row FUN, FUN-B4: `order` is the line that opens the
    conversation ("end turn" for a battle that comes in the turn), `seeds` the
    boards tried in turn. Row FUN, FUN-B5: the walks of record from before the
    guns are staged on the board they were written for — no gun corps on the
    map at the start (`INK_IRON_GUN_CORPS=0`, the suite's own pin) — unless
    `gun_corps` is passed (`tools/funb5_guns_walk.py`: the start as it ships).
    Every corps' own guns are in every walk's battles, as shipped. Row FUN,
    FUN-B6: the walks of record from before FUN-B6 stage with its battlefield
    rule held DOWN (`funb1_field_walk.before_the_share`) unless `share` is
    passed (`tools/funb6_card_walk.py`: the game as it ships)."""
    scenes = SCENES if scenes is None else scenes
    wanted = WANTED if wanted is None else wanted
    prepare = prepare or {}
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    from funb1_field_walk import before_the_roads, before_the_share
    os.environ["INK_IRON_FIELD"] = "1"
    os.environ["INK_IRON_GUN_CORPS"] = "1" if gun_corps else "0"
    os.environ["LLM_MODE"] = "mock"
    os.environ["INK_IRON_SAVE_DIR"] = tempfile.mkdtemp(prefix="funb2_walk_")
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START", "SOVEREIGN_SEED"):
        os.environ.pop(key, None)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    with _quiet():
        import backend.main as M
        from fastapi.testclient import TestClient
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    snaps = {}
    with TestClient(M.app) as client, before_the_roads(not roads), before_the_share(not share):
        for name in names:
            kept = None
            for seed in (seeds or SEEDS):
                if seed not in snaps:
                    with _quiet():
                        M._reset_world_state(seed=seed)
                    snaps[seed] = json.dumps(M.world.to_dict(), default=str)
                undo = None
                try:
                    talk = Talk(M, client, snaps[seed], before=prepare.get(name), order=order)
                    undo = talk.undo
                    if not talk.waits():
                        continue
                    why = scenes[name](talk)
                    if talk.waits() or not wanted.get(name, lambda t: True)(talk):
                        continue
                finally:
                    if undo is not None:
                        undo()
                kept = (seed, talk, why)
                break
            if kept is None:
                manifest[name] = {"error": f"no seed of {SEEDS} gave the conversation the scene is for"}
                continue
            seed, talk, why = kept
            tableau = talk.last.get("battle_hand_done") or talk.last.get("battle_diorama") or {}   # (FUN-B4)
            rec = tableau.get("battlefield") or {}
            (out_dir / f"{name}.json").write_text(
                json.dumps({"scene": name, "seed": seed, "why": why, "steps": talk.steps},
                           ensure_ascii=False), encoding="utf-8")
            manifest[name] = {"seed": seed, "why": why, "steps": len(talk.steps), "hours": rec.get("ended"),
                              "gave_way": rec.get("gave_way"), "said_why": rec.get("why"),
                              "stops": _stops_seen(talk)}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes)
WALK = (
    ("hand__full", "hand", {}),
    ("hand__skip", "hand", {"skip_rounds": True}),
    ("hand__text_130", "hand", {"text_size": 1.3, "skip_rounds": True}),
    ("guard__full", "guard", {}),
    ("leave__full", "leave", {}),
    ("cancel__card", "cancel", {}),
    ("break__full", "break", {}),
    ("field__click", "field", {"skip_rounds": True}),
    ("keys__full", "keys", {"skip_rounds": True}),
    # two more shapes of window, each shot in a window of its own: the player's
    # (5120x1440, the interface at 1.8 - the panel stands BESIDE the field) and
    # a small one (1600x900 at 200 % - the panel under the field wears its short
    # words and carries the field's bottom row), that one with text at 130 % too
    ("hand__wide", "hand", {"window": [5120, 1440], "scale": 1.8}),
    ("hand__small", "hand", {"window": [1600, 900], "scale": 2.0, "skip_rounds": True}),
    ("hand__small_130", "hand", {"window": [1600, 900], "scale": 2.0, "text_size": 1.3, "skip_rounds": True}),
    # FUNB2-33: Fight is pressed and its answer never reaches the game — the panel
    # says so, can be pressed again, and Esc now puts the window away
    ("card__unreached", "cancel", {"unreached": True}),
)

# what `main.gd` says when a battle's answer never reached the game (its
# BATTLE_UNREACHED_HINT after the request's own line)
UNREACHED_LINE = "Request failed to send. Press again, or press Esc to put the battle away."


def build_jobs(stage_dir: pathlib.Path, out_dir: pathlib.Path, scale=1.0, time_scale=6.0,
               frames=False, only=(), shots=None) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for shot, scene, change in (WALK if shots is None else shots):
        if only and shot not in only:
            continue
        source = stage_dir / f"{scene}.json"
        if not source.exists():
            continue
        talk = json.loads(source.read_text(encoding="utf-8"))
        job = {"id": shot, "scene": scene, "frames": str(out_dir.resolve()) if frames else "",
               "scale": scale, "time_scale": time_scale, "speed": "x1",      # text: the game's own default (115 %)
               "cap_s": 300, "skip_rounds": False, "steps": talk["steps"]}
        job.update(change)
        if job.get("unreached"):
            card = talk["steps"][0]["answer"]["battle_hand"]
            request = {"action": "fight", "card": {
                "seats": {c["name"]: c["seat"] for c in card["corps"]}, "weight": "", "mode": ""}}
            if card.get("battle_id"):
                request["battle_id"] = card["battle_id"]        # (FUN-B4: every answer names its battle)
            job["steps"] = [talk["steps"][0], {
                "press": [["answer", "fight"]], "request": request,
                "answer": {"unreached": True, "success": False, "message": UNREACHED_LINE}}]
        jobs.append(job)
    return jobs


def run(jobs: list, out_dir: pathlib.Path, windowed=False, size="1600x900", timeout=1500) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = (int(v) for v in size.lower().split("x"))
    result_path = out_dir / "result.json"
    if result_path.exists():
        result_path.unlink()
    spec_path = out_dir / "spec.json"
    spec_path.write_text(json.dumps({"result": str(result_path.resolve()), "window": [width, height],
                                     "jobs": jobs}), encoding="utf-8")
    log = out_dir / "engine.log"
    argv = [godot(), "--audio-driver", "Dummy"]
    argv += (["--windowed", "--resolution", size, "--position", "5200,20"] if windowed else ["--headless"])
    argv += ["--log-file", str(log.resolve()), "--path", str(PROJECT), "--script", PROBE]
    env = dict(os.environ, FUNB2_SPEC=str(spec_path.resolve()))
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
        engine = [line for line in lines if line.lstrip().startswith(("ERROR:", "WARNING:"))
                  and not any(known in line for known in KNOWN_AT_QUIT)]
    return {"exit": done.returncode, "results": results, "script_errors": errors, "engine_errors": engine}


# ── the claims ──────────────────────────────────────────────────────────────

def _hit(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _inside(rect, view, slack=1.0) -> bool:
    x, y, w, h = rect
    return x >= -slack and y >= -slack and x + w <= view[0] + slack and y + h <= view[1] + slack


def _when(rest) -> str:
    return f"at the {rest.get('hand') or rest.get('what')} of step {rest.get('step')}"


def _layout_claims(rest, out) -> None:
    """No commander's name lies over another or over a standing block — at the
    card, at a stop (the field as it stands after a word), at the end."""
    for row in rest.get("layouts") or []:
        names = sorted((row.get("names") or {}).items())
        for index, (key, rect) in enumerate(names):
            for other, o in names[index + 1:]:
                if _hit(rect, o):
                    out.append(f"the names of {key} and {other} lie over each other at hour {row['hour']} "
                               f"({_when(rest)})")
            if any(_hit(rect, block) for block in (row.get("blocks") or {}).values()):
                out.append(f"the name of {key} lies over a standing block at hour {row['hour']} ({_when(rest)})")


# where the panel stands (`battle_field.gd`: HAND_BESIDE_MIN_W, HAND_BESIDE_ASPECT)
HAND_BESIDE_MIN_W, HAND_BESIDE_ASPECT = 1500.0, 2.2


def beside(view) -> bool:
    """A window wide enough for the panel to stand BESIDE the field (the
    player's own, 5120x1440 at 1.8, is one): the field keeps its full height."""
    return view[0] >= HAND_BESIDE_MIN_W and view[0] >= view[1] * HAND_BESIDE_ASPECT


def _panel_claims(rest, view, out) -> None:
    panel = rest.get("panel")
    if not rest.get("panel_shown") or not panel:
        out.append(f"no panel stands {_when(rest)}")
        return
    if not _inside(panel["rect"], view):
        out.append(f"the panel runs out of the window {_when(rest)}: {panel['rect']} in {view}")
    sheet = rest["sheet"]
    rect = panel["rect"]
    if beside(view):
        # beside the field, from the field's own top: the field's bottom row
        # (the speed, the skip hint) stays under the field
        if rect[0] < sheet[0] + sheet[2] - 1.0 or abs(rect[1] - sheet[1]) > 2.0:
            out.append(f"on a wide window the panel does not stand beside the field {_when(rest)}: "
                       f"{rect} against the field {sheet}")
        if panel.get("speed") or rest.get("speed_shown") is False:
            out.append(f"beside the field the speed button is not the field's own ({_when(rest)})")
    else:
        # under the hour's line, carrying the field's bottom row
        if rect[1] < sheet[1] + sheet[3] - 1.0:
            out.append(f"the panel does not stand under the field {_when(rest)}: {rect} against {sheet}")
        if not panel.get("speed") or rest.get("speed_shown"):
            out.append(f"under the field the panel does not carry the one speed button ({_when(rest)})")
        elif _narrow(panel) and panel["speed"] not in ("×1", "×2"):
            out.append(f"a narrow panel's speed button reads {panel['speed']!r} ({_when(rest)})")
    plate = [panel["rect"][0] + 1.0, panel["rect"][1] + 1.0, panel["rect"][2] - 2.0, panel["rect"][3] - 2.0]
    if _hit(plate, sheet):
        out.append(f"the panel lies over the field {_when(rest)}")
    if sheet[3] < 199.0:
        out.append(f"the field is squeezed to {sheet[3]:.0f} px while the panel stands ({_when(rest)})")
    if not rest.get("panel_fits"):
        # a window too small for the card and the field's fair share: the rows
        # scroll inside the panel — its answers stay in view, and a row with them
        small = view[1] < SMALL_WINDOW_H
        foot = panel.get("foot") or [0, 0, 0, 0]
        # FUNB6-27 (row FUN, FUN-B6, December 7): a card that stands close and is
        # too full for its room even so scrolls on a window that is not small too
        # — the biggest army (six corps and two gun corps) with text at 130 %
        # asked 574 px of the 472 a 900-high window leaves it beside the field's
        # fair third (to fit, the field would shrink to a fifth of the window).
        # Its staff's warnings then stand first, where the card opens (below).
        overfull = bool(panel.get("close")) and bool(panel.get("first"))
        if not small and not overfull:
            out.append(f"the panel's words do not fit the room it was given {_when(rest)}")
        elif not _inside(foot, view) or not _hit(foot, panel["rect"]) or panel.get("rows_room", 0) < 28.0:
            out.append(f"on a small window the panel's answers are out of view, or no row shows ({_when(rest)}): "
                       f"foot {foot}, rows' room {panel.get('rows_room')}")
    if panel.get("first"):
        # FUNB6-27: a card whose rows scroll has the staff's warnings first in them
        warned = [n for n, line in enumerate(panel.get("lines") or []) if str(line).startswith(WARNED)]
        if warned != list(range(len(warned))):
            out.append(f"the card's rows scroll and its warnings do not stand first ({_when(rest)})")
    said = rest["rects"]["said"]
    if _hit(said, plate):
        out.append(f"the hour's line runs into the panel {_when(rest)}")
    for button in panel["buttons"]:
        if not str(button["says"]).strip():
            out.append(f"the button {button['text']!r} does not say what it will do ({_when(rest)})")
    if rest.get("close") or rest.get("replay"):
        out.append(f"Close or Replay shows while the battle waits ({_when(rest)})")
    if not rest.get("close_refused"):
        out.append(f"the window let itself be closed while the battle waited ({_when(rest)})")
    if not (rest.get("hand_open") and rest.get("waiting")):
        out.append(f"the window does not know the battle waits ({_when(rest)})")
    if rest.get("busy_after_press") is False:
        out.append(f"a button could still be pressed while an answer was on its way ({_when(rest)})")


def _narrow(panel) -> bool:
    """A panel under 900 units wide wears its short words (`battle_hand.gd` NARROW_W)."""
    return float((panel.get("rect") or [0, 0, 9999, 0])[2]) < 900.0


def _points_words(panel, block) -> str:
    left = block["points"][0]
    return f"Points: {left}" if _narrow(panel) else f"Points to spend in this battle: {left}"


def _card_claims(rest, block, view, out) -> None:
    panel = rest.get("panel") or {}
    if panel.get("state") != "card" or panel.get("head") != "YOUR ORDER OF BATTLE":
        out.append(f"the card is not the card ({panel.get('state')!r}, {panel.get('head')!r})")
    if rest.get("clock") != "Before the first hour" or rest.get("hour") != 0:
        out.append("the card does not stand before the first hour")
    if rest.get("said") != block.get("message"):
        out.append("the line over the card is not the card's own")
    want = {c["name"]: c["seat"] for c in block["corps"]}
    if panel.get("seats") != want:
        out.append(f"the card's seats are {panel.get('seats')}, the game's {want}")
    # each corps' row marks ONE place as chosen, and it is his place
    for name, seat in want.items():
        chosen = [b["seat"].split("|")[1] for b in panel.get("buttons", [])
                  if b.get("seat", "").split("|")[0] == name and b.get("on")]
        if chosen != ([seat] if seat in ("left", "centre", "right", "reserve") else []):
            out.append(f"{name}'s row marks {chosen} as chosen; his place is {seat!r}")
    # the Guard stays held back: its places in the line are closed, and say why
    for corps in block["corps"]:
        if not corps.get("guard"):
            continue
        for button in panel.get("buttons", []):
            name, _, place = button.get("seat", "").partition("|")
            if name == corps["name"] and place in ("left", "centre", "right"):
                reason = (button["says"] == corps["closed"] if corps.get("closed")
                          else button["says"].startswith("The Guard is your last reserve"))
                if button["can"] or not reason:
                    out.append(f"the Guard can be put in the line ({place}): {button['says']!r}")
    plan = (block.get("plan") or {})
    marked = [b["plan"] for b in panel.get("buttons", []) if b.get("plan") and b.get("on")]
    want_plan = ["|"] if not plan.get("weight") else [f"{plan['weight']}|{plan['mode']}"] * 2
    if sorted(marked) != sorted(want_plan):
        out.append(f"the plan's row marks {marked}; the game's plan is {plan}")
    answers = [b["answer"] for b in panel.get("buttons", []) if b.get("answer")]
    want_answers = (["cancel"] if block.get("can_cancel") else []) + ["leave", "fight"]
    if answers != want_answers:
        out.append(f"the card's answers are {answers}; they should be {want_answers} (the main one last)")
    if panel.get("purse") != _points_words(panel, block):
        out.append(f"the card's points read {panel.get('purse')!r}")
    # FUNB2-31: the card carries nothing of the enemy's army, and none of it is
    # laid on the field before the first hour; ours stands
    told = block["record"]
    mine = str(block.get("player_side") or "attacker")             # FUN-B4: the enemy may attack
    theirs = "defender" if mine == "attacker" else "attacker"
    if any(row.get("side") != mine for row in told["blocks"].values()) \
            or (told["sides"].get(theirs) or {}).get("corps") or told.get("timeline"):
        out.append("the card's record carries the enemy's army before the first hour")
    for block_id, row in rest["blocks"].items():
        if block_id not in told["blocks"]:
            out.append(f"the enemy's block {block_id} is laid before the first hour")
        elif told["blocks"][block_id].get("at") == "off":
            if row[5] > 0.01:                      # FUN-B3: a corps still on the road
                out.append(f"our block {block_id}, still on the road, is drawn on the card")
        elif row[5] < 0.99:
            out.append(f"our block {block_id} is not shown on the card")
    for key in rest.get("labels") or {}:
        if not key.startswith(f"{mine}|"):
            out.append(f"an enemy commander's name is laid before the first hour ({key})")
    for warning in block.get("warnings") or []:
        if not any(warning in line for line in panel.get("lines", [])):
            out.append(f"the staff's warning is not on the card: {warning!r}")
    _road_claims(rest, block, out)
    # FUNB2-23: on a panel that is not narrow no corps' line is cut off (the name's
    # own label keeps its tooltip: it is the one that may be)
    if not _narrow(panel):
        names = {f"{c['shown']} · " for c in block["corps"]}
        cut = [line for line in panel.get("clipped") or [] if not any(line.startswith(n) for n in names)
               and not line.startswith(WARNED)]
        if cut:
            out.append(f"a line of the card is cut off at the panel's edge: {cut[0]!r}")


def _stop_claims(rest, block, view, out) -> None:
    panel = rest.get("panel") or {}
    hour = int(block["hour"])
    head = f"HOUR {hour} — YOUR WORD" if _narrow(panel) else f"HOUR {hour} — THE BATTLE WAITS FOR YOUR WORD"
    if panel.get("state") != "stop" or panel.get("head") != head:
        out.append(f"the stop's head reads {panel.get('head')!r}")
    if rest.get("hour") != hour or rest.get("clock") != f"Hour {hour} of {block['record']['hours']}":
        out.append(f"the clock at the stop reads {rest.get('clock')!r}")
    if panel.get("purse") != _points_words(panel, block):
        out.append(f"the stop's points read {panel.get('purse')!r}, the game's {block['points']}")
    can = {b["text"]: b["can"] for b in panel.get("buttons", [])}
    by_answer = {b["answer"]: b["can"] for b in panel.get("buttons", []) if b.get("answer")}
    defends = str(block.get("player_side") or "") == "defender"
    # (FUN-B4: only the attacker can break off - a defender's stop offers it not at all)
    want_answers = ["leave", "stand"] if defends else ["break_off", "leave", "stand"]
    if list(by_answer) != want_answers:
        out.append(f"the stop's answers are {list(by_answer)}; they should be {want_answers}")
    n = 0
    for kind in block["kinds"]:
        if not kind.get("parts"):
            if kind["word"] != "leave" and by_answer.get(kind["word"]) is not bool(kind["ok"]):
                out.append(f"{kind['label']!r} can be pressed: {by_answer.get(kind['word'])}, "
                           f"the game says {kind['ok']}")
            continue
        n += 1
        text = f"{n}  {kind['label']} · {kind['price']} point{'' if kind['price'] == 1 else 's'}"
        if text not in can:
            out.append(f"the stop has no button {text!r}")
        elif can[text] is not bool(kind["ok"]):
            out.append(f"{text!r} can be pressed: {can[text]}, the game says {kind['ok']}")
    given = block.get("given") or []
    lines = " ".join(panel.get("lines", []))
    for line in given:
        if line not in lines:
            out.append(f"a word already given is not said on the stop: {line!r}")
    # the line under the field: the hour's own — and, once a word is given
    # here, that word (the hour's line is from before it)
    want_line = given[-1] if given else block["record"]["timeline"][-1]["said"]
    if rest.get("said") != want_line:
        out.append(f"the line under the field at the stop reads {rest.get('said')!r}; it should read {want_line!r}")
    # every block and every corps of the record stands on the field — the enemy's
    # came with the first hour (FUNB2-31)
    _all_laid(rest, block["record"], f"at the stop after hour {hour}", out)
    # a block a word has sent in stands where it went — in the line, in its third
    now = ((block["record"].get("hand") or {}).get("now") or {}).get("blocks") or {}
    last = block["record"]["timeline"][-1]["blocks"]
    sheet = rest["sheet"]
    # the field's parts left to right on the screen (a defender's field is drawn mirrored)
    order = ["right", "centre", "left"] if defends else ["left", "centre", "right"]
    for block_id, row in now.items():
        if row[2] == last[block_id][2] or row[2] not in order:
            continue
        x = rest["blocks"][block_id][0]
        third = int((x - sheet[0]) / (sheet[2] / 3.0))
        if order[max(0, min(2, third))] != row[2]:
            out.append(f"block {block_id}, sent to the {row[2]} by a word, stands in the {order[third]}")


def _all_laid(state, record, when, out) -> bool:
    """Every block of the record has its block on the field, every corps its name."""
    before = len(out)
    for block_id in record.get("blocks") or {}:
        if block_id not in (state.get("blocks") or {}):
            out.append(f"block {block_id} of the record has no block on the field {when}")
    for side in ("attacker", "defender"):
        for corps in ((record.get("sides") or {}).get(side) or {}).get("corps") or []:
            if f"{side}|{corps['name']}" not in (state.get("labels") or {}):
                out.append(f"{corps['name']} has no name on the field {when}")
    return len(out) == before


SMALL_WINDOW_H = 600.0       # under this height (the interface's own units) the card may scroll

# the field's own figures (`battle_field.gd`: LINE_AT, GROUND_GIVEN, STANCE)
LINE_AT, GROUND_GIVEN = 0.35, 0.10
STANCE = {"press": 0.038, "hold": -0.022, "back": -0.052}
STANCE_WORDS = {"press": "presses", "hold": "holds", "back": "gives ground"}


def _stance_claims(record, final, out, low: str = "attacker") -> None:
    """Law 8, drawn. In each hour's rest every wing of both armies stands as
    its commander fights it — a wing that presses nearer the enemy than its
    place, one that holds further off, one that gives ground further still —
    and the commander's name says what he does. Read off where the blocks
    stand: ours along the bottom (the attacker's), theirs along the top."""
    seen = 0
    over = False
    for row in record.get("hours") or []:
        hour = int(row.get("hour", 0))
        mid = row.get("mid") or {}
        if hour < 1 or hour > len(final["timeline"]) or not mid:
            continue
        told = final["timeline"][hour - 1]
        if any(e.get("t") in ("give_way", "pursue") for e in told.get("events") or []):
            over = True
        if over:
            continue                       # a beaten line has no stance: its ground is taken
        sheet_y, sheet_h = mid["sheet"][1], mid["sheet"][3]
        wings = told.get("wings") or {}
        high = "defender" if low == "attacker" else "attacker"
        # (FUN-B4: a field drawn for the defender has his line along the bottom, and the
        # ground the attacker gains moves both lines DOWN the screen)
        gain = 1.0 if low == "attacker" else -1.0
        for side, share, toward in ((low, 1.0 - LINE_AT, -1.0), (high, LINE_AT, 1.0)):
            said = {}
            for part, (who, doing) in (wings.get(side) or {}).items():
                base = sheet_y + sheet_h * share - gain * float(told["push"].get(part, 0)) / 100.0 * sheet_h * GROUND_GIVEN
                want = base + toward * STANCE.get(doing, 0.0) * sheet_h
                coming = {str(e.get("corps")) for e in told.get("events") or [] if e.get("t") == "arrive"}
                line = [mid["blocks"][b][1] for b, st in told["blocks"].items()
                        if final["blocks"][b]["side"] == side and st[2] == part and st[1] != 2
                        and abs(mid["blocks"][b][6]) < 0.1
                        and b not in (told.get("rear") or [])            # FUN-B3: behind the enemy's line
                        and final["blocks"][b]["corps"] not in coming]   # ... or on the march this hour
                for y in line:
                    seen += 1
                    if abs(y - want) > max(2.0, 0.008 * sheet_h):
                        out.append(f"hour {hour}: {who}'s {part} ({doing}) stands at {y:.0f}; "
                                   f"its place is {want:.0f}")
                        break
                said.setdefault(who, [])
                if doing in STANCE_WORDS:
                    said[who].append(STANCE_WORDS[doing])
            for who, words in said.items():
                label = (mid["labels"].get(f"{side}|{who}") or [""])[0]
                gift = _gift_of(final, side, who)          # FUN-B3: "... · presses · Roland of the Army"
                if gift and label.endswith(" · " + gift):
                    label = label[:-len(" · " + gift)]
                has = [w for w in STANCE_WORDS.values() if label.endswith(" · " + w)]
                if words and not (has and has[0] in words):
                    out.append(f"hour {hour}: {who} {words[0]}, and his name reads {label!r}")
                if not words and has:
                    out.append(f"hour {hour}: {who} fights evenly, and his name reads {label!r}")
        # ... and the panel under the field says the same of each of our corps
        panel = mid.get("panel") or {}
        if panel.get("state") == "round":
            lines = panel.get("lines") or []
            rows = dict(zip(lines[0::2], lines[1::2]))
            for part, (who, doing) in (wings.get(low) or {}).items():
                own = part if low == "attacker" or part == "centre" else ("right" if part == "left" else "left")
                where = "In the centre" if part == "centre" else f"On the {own}"
                want = where + (f" — {STANCE_WORDS[doing]}" if doing in STANCE_WORDS else "")
                shown = next((does for name, does in rows.items() if name.startswith(_shown(who) + " ")), None)
                # FUN-B3: "... — presses · Roland of the Army: he marches to the sound of the
                # guns, and comes up sooner." (the gift's name, and beside it what it does)
                gift = _gift_of(final, low, who, says=True)
                if shown is not None and gift and shown.endswith(" · " + gift):
                    shown = shown[:-len(" · " + gift)]
                # a corps on two parts of the line is said where most of its men stand
                if shown is not None and shown.startswith(where) and shown != want:
                    out.append(f"hour {hour}: the panel says {who} is {shown!r}; the day says {want!r}")
            if panel.get("buttons"):
                out.append(f"hour {hour}: a button stands on the panel while the hours play")
    record["stances_compared"] = seen


def _gift_of(final, side: str, who: str, says: bool = False) -> str:
    """A commander's gift by its name — and (`says`) with what it does beside it,
    as the panel's row reads."""
    for corps in ((final.get("sides") or {}).get(side) or {}).get("corps") or []:
        if corps.get("name") == who and isinstance(corps.get("gift"), dict):
            name = str(corps["gift"].get("name") or "")
            told = str(corps["gift"].get("says") or "")
            return (name + (": " + told if told else "")) if says else name
    return ""


# ── Row FUN, FUN-B3: the roads ──────────────────────────────────────────────

ROAD_MARKS_FROM_H = 240.0      # a sheet this tall (the interface's units) has room for every mark


def _road_claims(rest, block, out) -> None:
    """The card of a battle with roads in it (`battle_field` law 12): a corps
    whose road decides its place has every other place CLOSED, and the closed
    button says the game's own reason; a corps that comes up behind our line
    may be sent to any part of the line and not to the reserve; each corps of
    ours still on the road waits at an edge with its hour (where the sheet has
    the room), and no mark lies over a name, a standing block or another mark."""
    corps = [c for c in block.get("corps") or []]
    if not any(c.get("road") for c in corps):
        return
    panel = rest.get("panel") or {}
    by_row = {}
    for button in panel.get("buttons", []):
        name, _, place = button.get("seat", "").partition("|")
        if name:
            by_row.setdefault(name, {})[place] = button
    for c in corps:
        row = by_row.get(c["name"]) or {}
        if c.get("closed"):
            for place, button in row.items():
                if place == c.get("seat"):
                    continue
                if button["can"] or button["says"] != c["closed"]:
                    out.append(f"{c['name']}'s place is his road's, and {place!r} can be pressed or says "
                               f"{button['says']!r}")
        elif c.get("road"):
            if not all(row[p]["can"] or row[p]["on"] for p in ("left", "centre", "right") if p in row):
                out.append(f"{c['name']} comes up behind our line and a part of the line is closed to him")
            if "reserve" in row and row["reserve"]["can"]:
                out.append(f"{c['name']} comes up behind our line and can be held back")
    # where and when each corps comes is said on the card itself — on a narrow
    # panel too (found by pressing the real game at the small window)
    # (FUN-B5: a gun corps holds no place in the line and has no row among the
    # corps — its own row says when it comes and where it will stand, and
    # `funb5_guns_walk.py` reads that row)
    lines = " ".join(panel.get("lines") or [])
    for c in corps:
        if c.get("road_says") and not c.get("battery") and c["road_says"] not in lines:
            out.append(f"the card does not say {c['name']}'s road: {c['road_says']!r}")
    marks = rest.get("marks") or {}
    words = " ".join(str(m[0]) for m in marks.values())
    if rest["sheet"][3] >= ROAD_MARKS_FROM_H:
        for c in corps:
            # (a mark calls a corps what it is: "the Guard", "Murat's horse")
            called = "Guard" if c.get("guard") else c["shown"]
            if c.get("road") and called not in words:
                out.append(f"{c['name']} is still on the road and no mark at the field's edge names him "
                           f"(the marks: {sorted(str(m[0]) for m in marks.values())})")
    _mark_claims(rest, out)


def _mark_claims(rest, out) -> None:
    """No mark lies over a commander's name, a standing block or another mark
    — in any hour's rest (the field's own `layouts`)."""
    for row in rest.get("layouts") or []:
        marks = sorted((row.get("marks") or {}).items())
        for index, (key, rect) in enumerate(marks):
            for other, o in marks[index + 1:]:
                if _hit(rect, o):
                    out.append(f"the marks {key} and {other} lie over each other at hour {row['hour']} "
                               f"({_when(rest)})")
            if any(_hit(rect, block) for block in (row.get("blocks") or {}).values()):
                out.append(f"the mark {key} lies over a standing block at hour {row['hour']} ({_when(rest)})")
            if any(_hit(rect, name) for name in (row.get("names") or {}).values()):
                out.append(f"the mark {key} lies over a commander's name at hour {row['hour']} ({_when(rest)})")


def _roads_played(record: dict, final: dict, out: list) -> None:
    """The hours of a battle with roads in it, as they were played: a corps is
    not seen before its hour and stands on the field from it; a corps that
    came up behind the enemy stands BEHIND his line; a mark no longer waits for
    a corps that has come."""
    rows = [c for side in ("attacker", "defender")
            for c in ((final.get("sides") or {}).get(side) or {}).get("corps") or []]
    if not any(c.get("road") for c in rows):
        return
    side_of = {b: row["side"] for b, row in (final.get("blocks") or {}).items()}
    for played in record.get("hours") or []:
        hour = int(played.get("hour", 0))
        mid = played.get("mid") or {}
        if hour < 1 or hour > len(final["timeline"]) or not mid:
            continue
        told = final["timeline"][hour - 1]
        shown = mid.get("blocks") or {}
        for block_id, state in told["blocks"].items():
            if block_id in shown and state[2] == "off" and shown[block_id][5] > 0.05:
                out.append(f"hour {hour}: block {block_id} is seen before its corps has come")
        came = {str(e.get("corps")) for e in told.get("events") or [] if e.get("t") == "arrive"}
        for key, mark in (mid.get("marks") or {}).items():
            for c in rows:
                if c.get("road") and int(c.get("hour") or 0) < hour and _shown(c["name"]) in str(mark[0]):
                    out.append(f"hour {hour}: a mark still waits for {c['name']}, who came in hour {c['hour']}")
        if came:
            continue                               # the hour a corps comes in, it is on the march
        for block_id in told.get("rear") or []:
            if block_id not in shown or shown[block_id][5] < 0.5:
                continue
            foe = "defender" if side_of.get(block_id) == "attacker" else "attacker"
            his = [shown[b][1] for b, state in told["blocks"].items()
                   if side_of.get(b) == foe and state[2] in ("left", "centre", "right") and state[1] != 2
                   and b in shown and b not in (told.get("rear") or []) and abs(shown[b][6]) < 0.1]
            ours = [shown[b][1] for b, state in told["blocks"].items()
                    if side_of.get(b) == side_of.get(block_id) and state[2] in ("left", "centre", "right")
                    and state[1] != 2 and b in shown and b not in (told.get("rear") or [])
                    and abs(shown[b][6]) < 0.1]
            y = shown[block_id][1]
            if his and ours and not (min(his) < max(ours)) == (y < min(his)):
                out.append(f"hour {hour}: block {block_id} came up behind the enemy and does not stand "
                           f"behind his line (it stands at {y:.0f}; his line at {min(his):.0f}-{max(his):.0f})")


def _horse_played(record: dict, final: dict, out: list, skipped: bool = False) -> None:
    """The horse does not fire (the user's word, November 30, 2026: "they just
    shoot like normal units in the visual"). In every hour played, off the
    field's own record of how it drew the hour (`fx_now`): no block of horse is
    given a volley; a steady block of horse that stood in the line before the
    enemy as the hour began, and holds its place through it, RIDES at him —
    unless its wing gives ground; the charge the game records is drawn, its
    squadrons out of the line when the charge is looked at; and a block of foot
    or of guns before the enemy still fires."""
    blocks = final.get("blocks") or {}
    side_of = {b: row.get("side") for b, row in blocks.items()}
    horse = {b for b, row in blocks.items() if row.get("arm") == "cavalry"}
    timeline = final["timeline"]
    for played in record.get("hours") or []:
        hour = int(played.get("hour", 0))
        mid = played.get("mid") or {}
        fx = mid.get("fx")
        if hour < 1 or hour > len(timeline) or not isinstance(fx, dict):
            continue
        told = timeline[hour - 1]
        before = (timeline[hour - 2]["blocks"] if hour >= 2
                  else {b: [row.get("men", 0), 0, row.get("at", "off")] for b, row in blocks.items()})
        volleys, rides, charges = fx.get("volleys") or {}, fx.get("rides") or {}, fx.get("charges") or []
        shown = mid.get("blocks") or {}
        for part in ("left", "centre", "right"):
            there = [b for b, state in before.items() if state[2] == part and state[1] != 2]
            if len({side_of.get(b) for b in there}) < 2:
                continue                           # nobody stands face to face here
            for b in there:
                if b not in horse:
                    if not volleys.get(b):
                        out.append(f"hour {hour}: block {b} stands before the enemy and fires no volley")
                    continue
                if b in volleys:
                    out.append(f"hour {hour}: block {b} is horse and fires a volley like foot")
                now = told["blocks"].get(b) or [0, 2, ""]
                row = ((told.get("wings") or {}).get(side_of.get(b)) or {}).get(part) or ["", ""]
                turned = b in shown and abs(shown[b][6]) > 0.1          # onto a flank: it stands on end
                holds_its_place = now[2] == part and now[1] != 2 and b not in (told.get("rear") or [])
                if before[b][1] == 0 and holds_its_place and not turned and row[1] != "back" and not rides.get(b):
                    out.append(f"hour {hour}: block {b} is horse before the enemy and does not ride at him")
        for e in told.get("events") or []:
            if e.get("t") not in ("charge", "check"):
                continue
            for b in sorted(horse):
                now = told["blocks"].get(b) or [0, 2, ""]
                if side_of.get(b) != e.get("side") or now[2] != e.get("part") or now[1] == 2:
                    continue
                late = played.get("late") or {}
                if b not in charges:
                    out.append(f"hour {hour}: the charge of {e.get('corps')}'s horse is not drawn (block {b})")
                elif late and not ((late.get("fx") or {}).get("out") or {}).get(b):
                    out.append(f"hour {hour}: {e.get('corps')}'s horse charges and no squadron of block {b} "
                               f"is out of its line when the charge is looked at")
                elif not late and not skipped:
                    out.append(f"hour {hour}: {e.get('corps')}'s horse charges and the charge was never looked at")


def _shown(name: str) -> str:
    """A marshal's name as the screen shows it ("ArchdukeCharles" -> "Archduke Charles")."""
    out = ""
    for index, char in enumerate(str(name)):
        if index and char.isupper() and not name[index - 1].isupper():
            out += " "
        out += char
    return out


def check(job: dict, record: dict) -> list:
    out = []
    if record.get("error"):
        return [str(record["error"])]
    view = record.get("view") or [0, 0]
    steps = job["steps"]
    blocks = {i: s["answer"].get("battle_hand") for i, s in enumerate(steps)}
    final = next(((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama"))["battlefield"]
                  for s in steps
                  if ((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama") or {})
                      .get("battlefield"))), None)
    low = next((str(b.get("player_side") or "attacker") for b in
                (s["answer"].get("battle_hand") for s in steps) if b), "attacker")
    rests = [r for r in record.get("rests") or [] if r.get("what") != "end"]
    sheets = set()
    for rest in rests:
        block = blocks.get(int(rest.get("step", -1)))
        if not block:
            out.append(f"the window stood still at step {rest.get('step')} with no card or stop of the game's")
            continue
        _panel_claims(rest, view, out)
        _layout_claims(rest, out)
        if block["state"] == "card":
            _card_claims(rest, block, view, out)
        else:
            _stop_claims(rest, block, view, out)
        sheets.add(tuple(round(v) for v in rest["sheet"]))
    # the field keeps its size from the card to the day's end, and the panel its
    # place and size: nothing jumps between the card, a round and a stop
    plates = {tuple(round(v) for v in rest["panel"]["rect"]) for rest in rests if rest.get("panel")}
    for row in record.get("hours") or []:
        mid = row.get("mid") or {}
        if row.get("hand") in ("round", "last") and row.get("sheet"):
            sheets.add(tuple(round(v) for v in row["sheet"]))
        if mid.get("panel"):
            plates.add(tuple(round(v) for v in mid["panel"]["rect"]))
    if len(sheets) > 1:
        out.append(f"the field changed size while the battle was the player's: {sorted(sheets)}")
    if len(plates) > 1:
        out.append(f"the panel changed its place or size: {sorted(plates)}")
    if job.get("unreached"):
        got = record.get("unreached") or {}
        panel = got.get("panel") or {}
        if not got.get("esc_held_before"):
            out.append("Esc put the window away while the battle waited and the game was answering")
        if panel.get("help") != UNREACHED_LINE or panel.get("busy"):
            out.append(f"an answer that never reached the game: the panel reads {panel.get('help')!r} "
                       f"(busy: {panel.get('busy')})")
        if not any(b["can"] for b in panel.get("buttons", []) if b.get("answer") == "fight"):
            out.append("an answer that never reached the game: Fight cannot be pressed again")
        if not got.get("closed_after") or got.get("dismissed") != 1 or got.get("hand_open_after"):
            out.append("an answer that never reached the game: Esc did not put the window away "
                       f"(closed {got.get('closed_after')}, dismissed {got.get('dismissed')}, "
                       f"still the player's {got.get('hand_open_after')})")
        return out
    if job["scene"] == "cancel":
        if not record.get("called_off") or not record.get("closed_after_call_off"):
            out.append("a card called off did not close the window")
        return out
    if final is None:
        return out + ["the conversation has no battle at its end"]
    # the hours: each once, in order, and the watched ones never played again
    hours = [int(row.get("hour", 0)) for row in record.get("hours") or []]
    skipped = bool(job.get("skip_rounds"))
    if hours != sorted(set(hours)):
        out.append(f"an hour was played twice or out of order: {hours}")
    if not skipped and hours != list(range(1, int(final["ended"]) + 1)):
        out.append(f"the hours played are {hours}, the battle's are 1..{final['ended']}")
    for row in record.get("hours") or []:
        hour = int(row.get("hour", 0))
        if 1 <= hour <= len(final["timeline"]) and row.get("said") != final["timeline"][hour - 1]["said"]:
            out.append(f"hour {hour}'s line is not the record's: {row.get('said')!r}")
        if row.get("close") or row.get("banner"):
            out.append(f"hour {hour} already shows the result")
    laid = all([_all_laid(row.get("mid") or {}, final, f"in hour {row.get('hour')}", out)
                for row in record.get("hours") or [] if row.get("mid")])
    _roads_played(record, final, out)              # FUN-B3
    _horse_played(record, final, out, skipped)     # FUN-B3, the user's word (November 30): the horse rides
    for rest in rests:
        _mark_claims(rest, out)
    if not skipped and laid:
        _stance_claims(record, final, out, low)
    # the end
    end = next((r for r in record.get("rests") or [] if r.get("what") == "end"), None)
    if end is None:
        return out + ["the battle never came to its end on screen"]
    if not (end.get("ended") and end.get("close") and end.get("replay")):
        out.append("the end shows no Close and Replay")
    if end.get("hand_open") or end.get("waiting") or end.get("panel_shown"):
        out.append("the panel still stands at the end")
    if not str(end.get("said", "")).startswith(str(final.get("why", ""))):
        out.append(f"the end's line is not the record's why: {end.get('said')!r}")
    if not end.get("banner"):
        out.append("the end has no banner")
    _layout_claims(end, out)
    if not record.get("closed") or record.get("dismissed") != 1 or record.get("dismissed_before_close"):
        out.append(f"Close at the end: closed {record.get('closed')}, dismissed {record.get('dismissed')} "
                   f"(before it {record.get('dismissed_before_close')})")
    if skipped and "skipped_round_at_hour" not in record:
        out.append("no round was skipped by a click")
    return out


def walk(stage_dir: pathlib.Path, out_dir: pathlib.Path, windowed=False, size="1600x900",
         scale=1.0, time_scale=6.0, only=(), shots=None) -> dict:
    jobs = build_jobs(stage_dir, out_dir, scale=scale, time_scale=time_scale, frames=windowed, only=only,
                      shots=shots)
    got = run(jobs, out_dir, windowed=windowed, size=size)
    failed = {}
    for job in jobs:
        record = got["results"].get(job["id"])
        if record is None:
            failed[job["id"]] = ["the engine wrote no record of it"]
            continue
        misses = check(job, record)
        if misses:
            failed[job["id"]] = misses
    if got["engine_errors"]:
        failed["the engine's log"] = [f"an engine error: {line.strip()}" for line in got["engine_errors"]]
    record = {"size": size, "scale": scale, "time_scale": time_scale, "windowed": windowed,
              "shots": [job["id"] for job in jobs], "exit": got["exit"],
              "script_errors": got["script_errors"], "engine_errors": got["engine_errors"],
              "failed": failed,
              "view": {k: v.get("view") for k, v in got["results"].items()},
              "stances_compared": {k: v.get("stances_compared") for k, v in got["results"].items()},
              "frames": {k: len(v.get("frames") or []) for k, v in got["results"].items()}}
    (out_dir / "walk_record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return {"jobs": jobs, "got": got, "failed": failed, "record": record}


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
            for miss in misses[:12]:
                print(f"   {shot}: {miss}")
        for line in record["script_errors"][:8]:
            print("  ", line)
        print("stances compared:", record["stances_compared"], "| frames:", record["frames"])
        return 0 if not record["failed"] and not record["script_errors"] and record["exit"] == 0 else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
