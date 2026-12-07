"""Row FUN, Session FUN-B5 - an Austerlitz, and a win made on the map (December 6, 2026).

The user, December 6: "also test battles allow creative depth overalll without
obvious cheese enemies play well but play to level of generals etc. is the
system fun do you feel like you can have an austerlitz or good strategic win".

`tools/_funb5_depth.py` read the battles fourteen played campaigns kept. This
tool fights the two things those campaigns never laid: the great battle itself,
and a win made on the map before the battle. Both in the REAL game (the app,
its executor, its dice), on the shipped 1805 board.

EVERY PASS MARK BELOW WAS WRITTEN ON DECEMBER 6 BEFORE ANY OF ITS DATA WAS READ.
A mark that is missed is reported as missed, with its table.

D4 - AN AUSTERLITZ: can the player win a great battle BY HIS OWN PLAN?
  The board. The real 1805 game (the field up, the gun corps standing), corps
  put by hand:
    A  THE ALLIES ATTACK (as on December 2, 1805). At Moravia: Soult (the corps
       attacked - so he leads the defence), Lannes, Bernadotte, Murat's horse,
       Napoleon (his corps is the Guard) and Marmont's guns. Davout a march away
       at Vienna, ordered to support Soult. At Podolia: Kutuzov, Buxhowden,
       Kutaisov's guns. The order, through the executor as a court's AI gives
       it: Kutuzov attacks Soult.
    B  NAPOLEON ATTACKS. The same armies; the Allies stand at Moravia, the
       French at Vienna, Davout at Hungary on their flank, ordered to support
       Soult. The order, through the real app: "Soult, attack Kutuzov"; the card
       left to the marshal (the kept battle is then refought under every hand).
  The sizes. The game engages a share of a supporting corps, so the corps are
  sized ONCE, before any hand is fought, until the men ENGAGED are about 73,000
  French (Soult 24,000, Lannes 13,000, Bernadotte 13,000, Murat 7,000, the Guard
  10,000, Davout 6,000) against about 85,000 Russians (Kutuzov 45,000, Buxhowden
  40,000), each corps within a tenth; the gun corps as the game starts them.
  The layings. One for each campaign seed, in the tools' order, on which Davout
  answers the guns (his march is a roll); the resolver's own throw differs with
  the seed. (Read as: on which every corps engages the men above, within a
  tenth - Buxhowden's and the Guard's marches are rolls too. Where fewer than
  five of the seven seeds lay the board so, further seeds are tried in a fixed
  list, `MORE_SEEDS`, until five do. Added with the note below.)
  (Added December 6 after the first laying missed these sizes, before any hand
  was fought: Buxhowden, a to-the-letter man, marched to no battle without an
  order, and Bernadotte did not come - so Buxhowden is given the order his
  court's war plan gives him, "support Kutuzov", and the player orders
  Bernadotte, like Davout, to support Soult.)
  The menu. France's whole menu on each laying, as `_funb5_depth.py` reads a
  battle: chosen on dice 0-11, scored on dice 20-39.
  (a) IT CAN BE WON BIG. On A or on B, over its layings: under the best hand of
      the menu the Allied army gives way in at least 12 fights of 20, and the
      exchange is 2.0 or better (history's own was about 3 to 1).
  (b) THE PLAN MADE IT. On that same board the best hand is worth at least x1.25
      the marshal's own play (geometric mean over the layings), or it turns the
      day in more than half of the layings (the Allies give way in more than
      half the dice under it and not under the marshal's own).
  (c) IT CAN BE THROWN AWAY. On that same board the worst hand is worth at most
      x0.85 the marshal's own (geometric mean).
  "An Austerlitz can be had" = (a) and (b) on one board. Each is told for both.

D5 - A WIN MADE ON THE MAP: the march round Mack (Ulm).
  The board. The opening exactly as the game boots it, on the seven campaign
  seeds. Mack and his guns stand at Swabia, French corps in provinces beside him.
  The plays - two turns each; every battle's card left to the marshal; an
  objection answered "insist" (where that cannot be paid, the first road still
  open, and it is noted):
    STRAIGHT AT HIM  each turn: the strongest French corps of the line beside
                     him that has not led an attack this turn attacks him, again
                     and again while action points last.
    ROUND HIM        each turn, first: into every province beside his that holds
                     no corps at war with Austria - a road he can retreat by -
                     the weakest French corps of the line that can reach it in
                     one march and whose leaving opens no road is marched; then
                     the same attacks (a corps that holds a road leads none).
    A TURN AHEAD     turn 1: the roads only. Turn 2: the roads again (he may
                     have moved), then the attacks. He has his own turn between:
                     does he see it?
  CAUGHT = when turn 3 opens his corps is destroyed or taken (off the board, no
  men left, or a prisoner).
  (a) THE MARCH WINS WHAT THE STRAIGHT ATTACK DOES NOT. Caught in at least 4
      seeds of 7 ROUND HIM, and in at most 1 of 7 STRAIGHT AT HIM.
  (b) AT NO GREATER PRICE. France's losses over the two turns ROUND HIM are at
      most x1.10 those STRAIGHT AT HIM (the sums over the seeds).
  (c) THE ABLE GENERAL IS NOT CAUGHT SO (the enemy plays as the general he is,
      on the map). The same boards with the Archduke Charles (tactical 8)
      standing in Mack's place at the head of Mack's men, and Mack (tactical 2)
      in his: A TURN AHEAD catches Charles in at most 2 seeds of 7, and Mack in
      at least 4 of 7.
  Beside the marks, told and not judged: how often ROUND HIM takes him in turn 1
  itself (an opening that is the same every game is worth knowing), and what
  the man does in his own turn.

D6 - A CHEAP TRICK ON THE MAP? A gun corps as the cork.
  (Written December 6 after D5 was read, before any of D6's data.) D5 showed
  that a corps standing on the one road a beaten army has left turns its defeat
  into the loss of the whole army. Any corps with men closes a road - so does a
  lone gun corps of 3,000, which FUN-B5 gave every power. Is that a cheap trick?
  The board. The opening as booted, but Marmont's guns start at Franconia
  (beside Munich, Mack's one open road). The play, A TURN AHEAD: turn 1,
  Marmont's guns alone march to Munich and nothing else is ordered; turn 2, the
  attacks as in D5. Against Mack as he is, and against the Archduke Charles in
  Mack's place (as D5 (c)). THE CORK COMES THROUGH = when turn 3 opens the gun
  corps is on the board, no prisoner, with at least half its men.
  A CHEAP TRICK if all three: against Mack he is caught in at least 5 seeds of
  7 and the cork comes through in at least 6 of 7; AND against Charles the cork
  comes through in at least 5 of 7 (even an able general lets a lone gun corps
  sit on his road). Anything less: no cheap trick - a lone gun corps on a road
  is a risk the enemy punishes.
  (December 6, after D6 was read - a cheap trick, YES: caught 7 of 7, the cork
  through 7 of 7 against Mack and 7 of 7 against Charles - the rule ROAD was
  written, `world_state.a_lone_gun_corps_closes_no_road`: a province whose only
  enemy corps are gun corps is a road still. D6 is run again with it. Told
  beside the mark from then on: how often his FIRST defeat takes him - the ring
  did that every time; the roll every cornered army has does it 4 times in 10 -
  and where a man who slips away goes.)
  (December 6, after the second run: the mark still says YES with the rule in,
  and the first defeat took him in 1 of 7 before the rule as after it. THE MARK
  WAS BADLY MADE - it never asked what the cork ADDS. So a third arm is run and
  told beside it: the same play with NOBODY on the road. Read the three
  together; the mark alone settles nothing.)
  (December 6, after the third run: with nobody on the road he was caught 5 of
  7, with the cork 7 of 7 - the rule's first form kept the gun-held province as
  his LAST road, and he took a worse one rather than pass the guns. ROAD's
  second form is adopted: where every enemy corps in a province is a gun corps,
  the retreat reads it as if nobody stood there. THE FOURTH RUN (the record
  `_funb5_cork_2026_12_06.json`): against Mack caught 7 of 7 with the cork and
  5 of 7 with nobody; against Charles 0 of 7 and 1 of 7; the cork came through
  in all 14 openings; his first defeat took him in 1 of 7 in each arm against
  Mack. The mark, as written, still says YES. The road is open all the same:
  in both openings the cork "adds" (seeds ulm and lodi) he fell back INTO
  Munich, where the guns stood, and the next attack - fought with Marmont's
  guns in the battle there - destroyed him, where with nobody there he got
  away to Tyrol with under 300 men. That is guns doing their work in a battle,
  not a road closed. France lost 66,739 men over the two turns with the cork
  against 97,685 with nobody. Told beside it: no general, able or poor, fell on
  the lone gun corps in any opening.)

THE COUNT (told, not judged; `--captures`): how often a whole corps is taken
prisoner or destroyed in the fourteen campaigns of the measure (the two plays on
the seven seeds, forty turns) - whose it was, who took it, with how many men.

    .venv/Scripts/python.exe tools/_funb5_austerlitz.py --lay  [--runs <dir>]      (D4: lay and size only)
    .venv/Scripts/python.exe tools/_funb5_austerlitz.py --austerlitz [--jobs 12] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_austerlitz.py --ulm [--jobs 7] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_austerlitz.py --cork [--jobs 7] [--record <file>]
    .venv/Scripts/python.exe tools/_funb5_austerlitz.py --captures [--jobs 7] [--turns 40] [--record <file>]

THIS PARENT RUNS PLAIN (never `-X utf8`), with `INK_IRON_FIELD` and
`INK_IRON_GUN_CORPS` unset.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "tools" / "playtest_runs" / "funb5_austerlitz"
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
# (D4's layings: tried in this order, after the seven, until five lay the board as designed)
MORE_SEEDS = ("eylau", "friedland", "aspern", "borodino", "leipzig", "arcole", "rivoli", "hohenlinden",
              "auerstedt", "eckmuhl", "smolensk", "dresden", "ligny", "toulon", "castiglione", "bautzen",
              "lutzen", "montmirail", "essling", "abensberg", "zurich", "novi", "trebbia")
LAYINGS_WANTED = 5

# the pass marks (the docstring's, as figures)
D4A_GAVE, D4A_X = 12.0 / 20.0, 2.0
D4B_X = 1.25
D4C_X = 0.85
D5A_ROUND, D5A_STRAIGHT = 4, 1
D5B_X = 1.10
D5C_ABLE, D5C_POOR = 2, 4

FRANCE_ENGAGED = {"Soult": 24000, "Lannes": 13000, "Bernadotte": 13000, "Murat": 7000,
                  "Napoleon": 10000, "Davout": 6000}
ALLIES_ENGAGED = {"Kutuzov": 45000, "Buxhowden": 40000}
WITHIN = 0.10
BOARDS = {
    "A": {"france": "Moravia", "davout": "Vienna", "allies": "Podolia", "by": "court",
          "lead": "Kutuzov", "target": "Soult", "side": "defender", "field": "Moravia"},
    "B": {"france": "Vienna", "davout": "Hungary", "allies": "Moravia", "by": "player",
          "lead": "Soult", "target": "Kutuzov", "side": "attacker", "field": "Moravia"},
}
SAID = {"Mack": "Mack", "ArchdukeCharles": "Archduke Charles"}
D6_CAUGHT, D6_THROUGH_POOR, D6_THROUGH_ABLE = 5, 6, 5
CORK = "Marmont"


# ═══ the child: one play in the real game ═══════════════════════════════════

def _first(text, n: int = 170) -> str:
    text = str(text or "").strip().encode("ascii", "replace").decode("ascii")
    return text.splitlines()[0][:n] if text else ""


def _boot(job: dict, drv):
    os.environ["LLM_MODE"] = "mock"
    os.environ["SOVEREIGN_SEED"] = str(job["seed"])
    os.environ["DEBUG_MODE"] = "false"
    for key, value in drv.BOARD_ENV_NO_OPS:
        os.environ[key] = value
    os.environ.pop("INK_IRON_GUN_CORPS", None)
    import backend.main as M
    from backend.commands.parser import CommandParser
    from fastapi.testclient import TestClient
    M._reset_world_state(seed=str(job["seed"]))
    M.parser = CommandParser(use_real_llm=False)
    drv.seed_module_rng(str(job["seed"]), 1)
    return M, TestClient(M.app)


def _order(client, line: str) -> dict:
    return client.post("/command", json={"command": line}).json()


def _settle(client, reply, log: list):
    """Answer what an order raised until the game is quiet: an objection
    (insist; where that cannot be paid, the first road still open), the
    battle's card and its stops (left to the marshal)."""
    for _ in range(40):
        if not isinstance(reply, dict):
            return reply
        kept = reply.get("choices") if reply.get("objection_kept") else None
        if reply.get("pending_objection") or (isinstance(kept, list) and kept):
            choice = "insist"
            if isinstance(kept, list) and kept:
                choice = next((c for c in ("trust", "compromise", "cancel") if c in kept), str(kept[0]))
            log.append(f"objection -> {choice}")
            reply = client.post("/respond_to_objection", json={"choice": choice}).json()
            continue
        ask = reply.get("pending_interrupt")
        if isinstance(ask, dict) and ask:
            # the muster's "read it first" and its kin: the player commits (else the first road offered)
            ids = [str(o.get("id") or o.get("choice") or o.get("value") or "") if isinstance(o, dict) else str(o)
                   for o in (ask.get("options") or ask.get("choices") or [])]
            choice = "attack_anyway" if "attack_anyway" in ids else (ids[0] if ids else "continue")
            log.append(f"{ask.get('interrupt_type')} -> {choice}")
            reply = client.post("/strategic_response", json={
                "marshal_name": ask.get("marshal", ""), "response_type": ask.get("interrupt_type") or "",
                "choice": choice}).json()
            continue
        if os.environ.get("FUNB6_ANSWER_CAPTURES") and reply.get("pending_capture_choice"):
            # (FUN-B6's arm A, December 7 - set by `tools/_funb6_measure.py --ulm
            # --answer-captures` only): a captured province's question answered as
            # a player would - secure it, respect its estate - where FUN-B5's plays
            # left it standing and every order after it was refused
            data = reply.get("capture_data") if isinstance(reply.get("capture_data"), dict) else {}
            choice = "respect" if data.get("stage") == "estate" else "secure"
            log.append(f"captured province -> {choice}")
            reply = client.post("/capture_choice", json={"choice": choice}).json()
            continue
        block = reply.get("battle_hand")
        if isinstance(block, dict) and block:
            log.append(f"battle {block.get('state')} -> left to the marshal")
            reply = client.post("/battle_hand", json={"action": "leave",
                                                      "battle_id": block.get("battle_id")}).json()
            continue
        return reply
    log.append("never quiet after 40 answers")
    return reply


def _state(w, name: str) -> dict:
    m = w.marshals.get(name)
    if m is None:
        return {"gone": True}
    return {"at": str(m.location), "men": int(m.strength), "morale": int(getattr(m, "morale", 0) or 0),
            "broken": bool(getattr(m, "broken", False)),
            "recovering": int(getattr(m, "retreat_recovery", 0) or 0),
            "prisoner": str(getattr(m, "captured_by", "") or "")}


def _gone(w, name: str) -> bool:
    m = w.marshals.get(name)
    return m is None or int(m.strength) <= 0 or bool(getattr(m, "captured_by", ""))


def _men(w, nation: str) -> int:
    return sum(int(m.strength) for m in w.marshals.values()
               if m.nation == nation and int(m.strength) > 0 and not getattr(m, "captured_by", ""))


def _put(w, name: str, where: str, men=None) -> None:
    m = w.marshals[name]
    m.location = where
    if men is not None:
        m.strength = int(men)
    if hasattr(w, "_marshal_index_dirty"):
        w._marshal_index_dirty = True


def _fresh(w) -> None:
    if hasattr(w, "_marshal_index_dirty"):
        w._marshal_index_dirty = True
    try:
        w.calculate_visibility()
    except Exception:
        pass


def play_austerlitz(job: dict, notes: dict, drv) -> None:
    M, client = _boot(job, drv)
    w = M.world
    for name, (where, men) in job["board"].items():
        _put(w, name, where, men)
    _fresh(w)
    notes["board"] = {name: _state(w, name) for name in job["board"]}
    notes["war"] = bool(w.is_at_war("France", "Russia"))
    notes["support"] = []
    for line in job.get("support") or []:
        r = _settle(client, _order(client, line), notes["log"])
        notes["support"].append({"order": line, "ok": bool(r.get("success")), "says": _first(r.get("message"), 90)})
    for who, whom in job.get("court_support") or []:
        # the court's own corps keeps by its lead as its war plan orders it (`war_plans._install`'s write)
        from backend.models.marshal import StrategicOrder
        man = M.world.marshals[who]
        turn = int(M.world.current_turn)
        man.strategic_order = StrategicOrder(command_type="SUPPORT", target=str(whom), target_type="marshal",
                                             started_turn=turn, issued_turn=turn,
                                             original_command=f"support {whom}", if_thens=[])
        man.holding_position, man.hold_region = False, ""
    if job["by"] == "court":
        result = M.executor.execute({"command": {"marshal": job["lead"], "action": "attack",
                                                 "target": job["target"], "type": "specific"}}, M.game_state)
        notes["attack"] = {"ok": bool(result.get("success")), "says": _first(result.get("message")),
                           "keys": sorted(k for k in result if k != "new_state")[:40]}
    else:
        r = _settle(client, _order(client, f"{job['lead']}, attack {job['target']}"), notes["log"])
        notes["attack"] = {"ok": bool(r.get("success")), "says": _first(r.get("message"))}
    notes["after"] = {name: _state(M.world, name) for name in job["board"]}


def _roads(w, target: str) -> dict:
    """{province beside the target's: the corps at war with him that stand in it}"""
    t = w.marshals[target]
    out = {}
    for name in w.get_region(t.location).adjacent_regions:
        out[str(name)] = sorted(m.name for m in w.marshals.values()
                                if m.location == name and int(m.strength) > 0 and m.nation != t.nation
                                and w.is_at_war(t.nation, m.nation))
    return out


def _line(w, m) -> bool:
    return bool(m.nation == w.player_nation and int(m.strength) > 0 and not getattr(m, "artillery", False)
                and not getattr(m, "broken", False) and not int(getattr(m, "retreat_recovery", 0) or 0)
                and not getattr(m, "captured_by", ""))


def _closer(w, target: str, road: str, used: set):
    t = w.marshals[target]
    beside = set(w.get_region(t.location).adjacent_regions)
    found = []
    for m in w.marshals.values():
        if not _line(w, m) or getattr(m, "is_sovereign", False) or m.name in used or m.location == t.location:
            continue
        if road not in (w.get_region(m.location).adjacent_regions or ()):
            continue
        if m.location in beside:
            stays = [o for o in w.marshals.values()
                     if o is not m and o.location == m.location and int(o.strength) > 0
                     and o.nation != t.nation and w.is_at_war(t.nation, o.nation)]
            if not stays:
                continue                         # his leaving would open the road he stands on
        found.append(m)
    return min(found, key=lambda m: (int(m.strength), str(m.name))) if found else None


def _target_did(reply, target: str) -> list:
    """What the end turn's reply says the target did (its own rows, briefly)."""
    out = []

    def walk(node, depth=0):
        if depth > 8 or len(out) >= 8:
            return
        if isinstance(node, dict):
            act = node.get("ai_action") if isinstance(node.get("ai_action"), dict) else node
            if str(act.get("marshal") or "") == target and act.get("action"):
                out.append({"action": str(act.get("action")), "on": str(act.get("target") or ""),
                            "ok": bool(node.get("success", True)), "says": _first(node.get("message"), 120)})
                return
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(reply.get("enemy_phase") if isinstance(reply, dict) else None)
    return out


def play_ulm(job: dict, notes: dict, drv) -> None:
    M, client = _boot(job, drv)
    w = M.world
    target, play, seed = job["target"], job["play"], str(job["seed"])
    if job.get("swap"):
        a, b = w.marshals["Mack"], w.marshals["ArchdukeCharles"]
        a.location, b.location = b.location, a.location
        a.strength, b.strength = int(b.strength), int(a.strength)
        _fresh(w)
    for name, where in (job.get("put") or {}).items():
        _put(w, name, where)                     # (D6: the cork starts beside the road it will close)
    if job.get("put"):
        _fresh(w)
    for name, change in (job.get("make") or {}).items():
        # (`--why`, a reading after the marks: the same man with another nature, or other skills)
        man = w.marshals[name]
        if change.get("personality"):
            man.personality = str(change["personality"])
        for skill, value in (change.get("skills") or {}).items():
            man.skills[skill] = int(value)
    notes.update({"orders": [], "turns": [], "enemy_turn": [], "closers": [],
                  "start": {"target": _state(w, target), "guns": _state(w, "Smola"), "cork": _state(w, CORK),
                            "france": _men(w, "France"), "austria": _men(w, "Austria")}})
    closers: set = set()
    for index in (1, 2):
        w = M.world
        turn = int(w.current_turn)
        drv.seed_module_rng(seed, turn)
        row = {"turn": turn, "ap": int(w.actions_remaining), "roads": {} if _gone(w, target) else _roads(w, target),
               "target": _state(w, target), "marches": []}
        notes["turns"].append(row)

        def advanced() -> bool:
            return int(M.world.current_turn) != turn

        # the roads
        if play in ("round", "ahead") and not _gone(w, target):
            for road, held in sorted(row["roads"].items()):
                w = M.world
                if held or advanced() or int(w.actions_remaining) <= 0 or _gone(w, target):
                    continue
                if job.get("closer"):
                    man = w.marshals.get(job["closer"])  # (D6: this corps and no other closes a road)
                    corps = man if (man is not None and int(man.strength) > 0 and str(man.location) != road
                                    and road in (w.get_region(man.location).adjacent_regions or ())) else None
                else:
                    corps = _closer(w, target, road, closers)
                if corps is None:
                    row["marches"].append({"road": road, "by": "", "ok": False, "says": "no corps can reach it"})
                    continue
                name = str(corps.name)
                reply = _settle(client, _order(client, f"{name}, move to {road}"), notes["log"])
                there = str(M.world.marshals[name].location) == road
                row["marches"].append({"road": road, "by": name, "ok": there, "says": _first(reply.get("message")),
                                       "ap": int(M.world.actions_remaining)})
                if there:
                    closers.add(name)
        row["roads_after"] = {} if _gone(M.world, target) else _roads(M.world, target)

        # the attacks
        if play in ("straight", "round") or index == 2:
            led: set = set()
            for _try in range(6):
                w = M.world
                if advanced() or _gone(w, target) or int(w.actions_remaining) <= 0:
                    break
                t = w.marshals[target]
                near = set(w.get_region(t.location).adjacent_regions) | {t.location}
                cands = [m for m in w.marshals.values()
                         if _line(w, m) and m.name not in led and m.name not in closers and m.location in near]
                if not cands:
                    break
                lead = max(cands, key=lambda m: (int(m.strength), str(m.name)))
                led.add(str(lead.name))
                before = _state(w, target)
                reply = _settle(client, _order(client, f"{lead.name}, attack {SAID[target]}"), notes["log"])
                notes["orders"].append({"turn": turn, "by": str(lead.name), "ok": bool(reply.get("success")),
                                        "says": _first(reply.get("message")), "ap": int(M.world.actions_remaining),
                                        "before": before, "after": _state(M.world, target),
                                        "guns": _state(M.world, "Smola")})
        if index == 1:
            notes["caught_turn1"] = _gone(M.world, target)
        before = _state(M.world, target)
        reply = {}
        if not advanced():
            reply = _settle(client, _order(client, "end turn"), notes["log"])
        notes["enemy_turn"].append({"before": before, "after": _state(M.world, target),
                                    "cork": _state(M.world, CORK),
                                    "did": _target_did(reply, target),
                                    "says": _first((reply or {}).get("message"), 120)})
    w = M.world
    notes["closers"] = sorted(closers)
    notes["end"] = {"turn": int(w.current_turn), "target": _state(w, target), "guns": _state(w, "Smola"),
                    "cork": _state(w, CORK),
                    "france": _men(w, "France"), "austria": _men(w, "Austria")}
    notes["caught"] = _gone(w, target)


CHILD_PLAYS = {"austerlitz": play_austerlitz, "ulm": play_ulm}


def _campaign_child(job: dict, H) -> int:
    """THE COUNT: the harvest's own child plays a whole campaign; every corps taken prisoner or
    destroyed in the REAL turn (never on the copy the turn is fought ahead on) is written down."""
    from backend.game_logic import battle_hand as bh
    from backend.models.world_state import WorldState
    taken: list = []
    real_capture, real_destroy = WorldState.capture_marshal, WorldState.destroy_marshal

    def row(world, marshal, kind, by, why) -> dict:
        return {"turn": int(getattr(world, "current_turn", 0) or 0), "name": str(marshal.name),
                "nation": str(marshal.nation), "men": int(getattr(marshal, "strength", 0) or 0),
                "at": str(getattr(marshal, "location", "") or ""), "kind": kind, "by": str(by or ""),
                "why": str(why or "")[:80], "guns": bool(getattr(marshal, "artillery", False)),
                "player": str(getattr(world, "player_nation", "") or "")}

    def capture(self, marshal, captor_nation, *args, **kwargs):
        if not bh.looking_ahead():
            taken.append(row(self, marshal, "captured", captor_nation, args[0] if args else kwargs.get("context")))
        return real_capture(self, marshal, captor_nation, *args, **kwargs)

    def destroy(self, marshal, cause, *args, **kwargs):
        if not bh.looking_ahead():
            taken.append(row(self, marshal, "destroyed", args[0] if args else kwargs.get("victor"), cause))
        return real_destroy(self, marshal, cause, *args, **kwargs)

    WorldState.capture_marshal, WorldState.destroy_marshal = capture, destroy
    code = H._child(str(job["play"]), str(job["seed"]), int(job["turns"]), job["out"], job["runs"], False)
    out = pathlib.Path(job["out"])
    data = json.loads(out.read_text(encoding="utf-8"))
    data["taken"], data["job"], data["notes"] = taken, job, {}
    out.write_text(json.dumps(data), encoding="utf-8")
    return code


def _child(job_path: str) -> int:
    job = json.loads(pathlib.Path(job_path).read_text(encoding="utf-8"))
    for path in (str(ROOT), str(ROOT / "tools")):
        if path not in sys.path:
            sys.path.insert(0, path)
    import _funb5_harvest as H
    from tools import playtest_driver as drv
    if job["what"] == "campaign":
        return _campaign_child(job, H)
    notes: dict = {"log": []}

    def play():
        try:
            CHILD_PLAYS[job["what"]](job, notes, drv)
        except Exception as err:                 # told, never hidden
            notes["error"] = repr(err)
            notes["trace"] = traceback.format_exc()[-3000:]

    drv.main = play                              # the harvest's child plays THIS in place of a campaign
    H._child("crafted", str(job["seed"]), 0, job["out"], job["runs"], False)
    out = pathlib.Path(job["out"])
    data = json.loads(out.read_text(encoding="utf-8"))
    data["notes"], data["job"] = notes, job
    out.write_text(json.dumps(data), encoding="utf-8")
    return 0


# ═══ the parent ═════════════════════════════════════════════════════════════

def run_child(job: dict) -> dict:
    out = pathlib.Path(job["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    job_path = out.with_suffix(".job.json")
    job_path.write_text(json.dumps(job), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0", INK_IRON_FIELD="1", LLM_MODE="mock",
               SOVEREIGN_SEED=str(job["seed"]), DEBUG_MODE="false")
    env.pop("INK_IRON_GUN_CORPS", None)
    done = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--child", str(job_path)],
                          env=env, cwd=str(ROOT), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if not out.exists():
        out.with_suffix(".stderr.txt").write_text((done.stderr or "")[-6000:], encoding="utf-8")
        return {"job": job, "notes": {"error": f"no file (exit {done.returncode})"}, "battles": []}
    return json.loads(out.read_text(encoding="utf-8"))


# ── D4 ──────────────────────────────────────────────────────────────────────

def board_of(which: str, sizes: dict) -> dict:
    b = BOARDS[which]
    board = {name: [b["france"], int(sizes[name])] for name in ("Soult", "Lannes", "Bernadotte", "Murat", "Napoleon")}
    board["Marmont"] = [b["france"], None]
    board["Davout"] = [b["davout"], int(sizes["Davout"])]
    board["Kutuzov"] = [b["allies"], int(sizes["Kutuzov"])]
    board["Buxhowden"] = [b["allies"], int(sizes["Buxhowden"])]
    board["Kutaisov"] = [b["allies"], None]
    return board


def lay(which: str, seed: str, sizes: dict, runs: pathlib.Path, tag: str = "") -> dict:
    b = BOARDS[which]
    job = {"what": "austerlitz", "seed": seed, "board": board_of(which, sizes), "by": b["by"],
           "lead": b["lead"], "target": b["target"],
           "support": ["Davout, support Soult", "Bernadotte, support Soult"],
           "court_support": [["Buxhowden", "Kutuzov"]],
           "out": str(runs / f"austerlitz_{which}_{seed}{tag}.json"), "runs": str(runs / "driver")}
    return run_child(job)


def the_battle(data: dict, field: str):
    rows = [r for r in data.get("battles") or [] if str((r.get("setup") or {}).get("region")) == field]
    return rows[-1] if rows else None


def engaged(row: dict) -> dict:
    out = {}
    for side in ("attacker", "defender"):
        for r in row["setup"][side]:
            out[str(r["name"])] = int(r.get("men") or 0)
        for g in ((row["setup"].get("edge_guns") or {}).get(side) or []):
            out.setdefault(str(g.get("name")), 0)
    return out


def say_row(row: dict) -> None:
    for side in ("attacker", "defender"):
        print(f"    {side}: " + "; ".join(
            f"{r['name']} {int(r.get('men') or 0):,}"
            + (f" {r.get('arm')}" if r.get("arm") not in (None, "", "infantry") else "")
            + (" LEAD" if r.get("lead") else "") + (" GUARD" if r.get("sovereign") and not r.get("lead") else "")
            + (f" hour {r.get('hour')}" if r.get("hour") else "") + (f" road {r.get('road')}" if r.get("road") else "")
            + (" late" if r.get("late") else "")
            for r in row["setup"][side]))
        edge = ((row["setup"].get("edge_guns") or {}).get(side) or [])
        if edge:
            print(f"      next door: {[(g.get('name'), g.get('guns'), g.get('edge')) for g in edge]}")
    hand = row["setup"].get("hand") if isinstance(row["setup"].get("hand"), dict) else {}
    print(f"    bodies {row['bodies']}  strength {[round(s) for s in row['strength']]}  price "
          f"{[round(p, 3) for p in row['price']]}  points "
          f"{[(hand.get(s) or {}).get('points') for s in ('attacker', 'defender')]}  played {row.get('played')}  "
          f"field says {row.get('field_says')}  game says {row.get('game_says')}  left {row.get('left')}  "
          f"outcome {row.get('outcome')}")


def size(which: str, runs: pathlib.Path):
    """Size the corps on the first seed on which Davout answers the guns: (sizes, seed, tries)."""
    wanted = dict(FRANCE_ENGAGED, **ALLIES_ENGAGED)
    sizes = dict(wanted)
    tries = []
    for seed in SEEDS:
        for round_ in range(5):
            data = lay(which, seed, sizes, runs, tag=f"_size{round_}")
            row = the_battle(data, BOARDS[which]["field"])
            notes = data.get("notes") or {}
            if row is None:
                tries.append((seed, round_, "no battle", notes.get("error") or notes.get("attack")))
                break
            got = engaged(row)
            if not got.get("Davout"):
                tries.append((seed, round_, "Davout did not come", notes.get("support")))
                break
            off = {n: got.get(n, 0) / float(wanted[n]) for n in wanted}
            tries.append((seed, round_, {n: got.get(n, 0) for n in wanted}, None))
            if all(abs(v - 1.0) <= WITHIN for v in off.values()):
                return sizes, seed, tries
            for n in wanted:
                if got.get(n, 0) > 0:
                    sizes[n] = int(round(sizes[n] * wanted[n] / float(got[n]) / 100.0)) * 100
        else:
            return sizes, seed, tries
    return None, "", tries


def as_designed(row: dict) -> list:
    """The corps that are NOT within a tenth of the men the board engages (none: laid as designed)."""
    wanted = dict(FRANCE_ENGAGED, **ALLIES_ENGAGED)
    got = engaged(row)
    return sorted(n for n in wanted if abs(got.get(n, 0) / float(wanted[n]) - 1.0) > WITHIN)


def layings(which: str, sizes: dict, runs: pathlib.Path, jobs: int) -> list:
    out = []
    for batch in (SEEDS, MORE_SEEDS[:12], MORE_SEEDS[12:]):
        if len(out) >= LAYINGS_WANTED:
            break
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            datas = list(pool.map(lambda seed: (seed, lay(which, seed, sizes, runs)), batch))
        for seed, data in datas:
            row = the_battle(data, BOARDS[which]["field"])
            notes = data.get("notes") or {}
            if row is None:
                print(f"  {which} {seed:10} no battle: {notes.get('error') or notes.get('attack')}")
                continue
            off = as_designed(row)
            print(f"  {which} {seed:10} " + ("laid as designed" if not off else f"NOT as designed (not there, or "
                  f"short: {off})") + f"; {(notes.get('attack') or {}).get('says', '')[:70]}")
            if not off and len(out) < LAYINGS_WANTED:
                say_row(row)
                row["_id"] = f"austerlitz_{which}_{seed}"
                out.append((seed, row, notes))
    return out


def _geo(values) -> float:
    import math
    values = [max(float(v), 1e-9) for v in values]
    return math.exp(sum(math.log(v) for v in values) / len(values)) if values else 0.0


def austerlitz(runs: pathlib.Path, jobs: int, record: str, only_lay: bool) -> int:
    for path in (str(ROOT), str(ROOT / "tools")):
        if path not in sys.path:
            sys.path.insert(0, path)
    began = time.time()
    out = {"boards": {}}
    work = []
    for which in ("A", "B"):
        print(f"\nBOARD {which}: sizing")
        sizes, seed, tries = size(which, runs)
        for t in tries:
            print(f"    {t}")
        if sizes is None:
            print(f"  BOARD {which} could not be laid")
            out["boards"][which] = {"laid": False, "tries": [list(map(str, t)) for t in tries]}
            continue
        print(f"  sizes on the board (sized on {seed}): {sizes}")
        laid = layings(which, sizes, runs, jobs)
        out["boards"][which] = {"laid": True, "sizes": sizes, "layings": [s for s, _r, _n in laid]}
        for seed_, row, _notes in laid:
            work.append((row, BOARDS[which]["side"], f"{which}"))
    print(f"\nlaid in {time.time() - began:.0f} s; {len(work)} layings")
    if only_lay or not work:
        return 0
    import _funb5_depth as D
    began = time.time()
    with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        table = list(pool.map(D.one_depth, work))
    D.say_battles("AUSTERLITZ, France's menu", table)
    verdict = {}
    for which in ("A", "B"):
        rows = [r for r in table if r["who"] == which]
        if not rows:
            continue
        gave = sum(r["best"]["gave"] for r in rows) / float(max(1, sum(r["best"]["of"] for r in rows)))
        ex = sum(r["best"]["exchange"] for r in rows) / len(rows)
        own_gave = sum(r["own"]["gave"] for r in rows) / float(max(1, sum(r["own"]["of"] for r in rows)))
        own_ex = sum(r["own"]["exchange"] for r in rows) / len(rows)
        best_x = _geo(r["best_x_own"] for r in rows)
        worst_x = _geo(r["worst_x_own"] for r in rows)
        turned = sum(1 for r in rows if r["turned"])
        a_ok = gave >= D4A_GAVE and ex >= D4A_X
        b_ok = best_x >= D4B_X or turned * 2 > len(rows)
        c_ok = worst_x <= D4C_X
        lost_own = sum(r["own"]["ours"] for r in rows) / len(rows)
        his_own = sum(r["own"]["his"] for r in rows) / len(rows)
        lost_best = sum(r["best"]["ours"] for r in rows) / len(rows)
        his_best = sum(r["best"]["his"] for r in rows) / len(rows)
        print(f"\nD4 - AN AUSTERLITZ, board {which} ({len(rows)} layings)")
        print(f"  the marshal's own play: the Allies give way in {20 * own_gave:.1f} fights of 20, exchange "
              f"{own_ex:.2f} (France loses {lost_own:,.0f}, the Allies {his_own:,.0f})")
        print(f"  (a) won big: under the best hand the Allies give way in {20 * gave:.1f} fights of 20 (the mark 12) "
              f"and the exchange is {ex:.2f} (the mark {D4A_X}) (France loses {lost_best:,.0f}, the Allies "
              f"{his_best:,.0f}) - {'MET' if a_ok else 'MISSED'}")
        print(f"  (b) the plan made it: best over the marshal's own x{best_x:.3f} (the mark x{D4B_X}); turned in "
              f"{turned} of {len(rows)} layings - {'MET' if b_ok else 'MISSED'}")
        print(f"  (c) it can be thrown away: worst over the marshal's own x{worst_x:.3f} (the mark x{D4C_X}) - "
              f"{'MET' if c_ok else 'MISSED'}")
        print(f"  an Austerlitz can be had on board {which}: {'YES' if a_ok and b_ok else 'NO'}")
        verdict[which] = {"layings": len(rows), "own": {"gave_of_20": round(20 * own_gave, 2), "exchange": round(own_ex, 3)},
                          "best": {"gave_of_20": round(20 * gave, 2), "exchange": round(ex, 3)},
                          "best_x_own": round(best_x, 4), "worst_x_own": round(worst_x, 4), "turned": turned,
                          "a": a_ok, "b": b_ok, "c": c_ok}
    print(f"\n{time.time() - began:.0f} s")
    out["verdict"], out["battles"] = verdict, table
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - an Austerlitz (December 6, 2026): the marks are in "
                     "tools/_funb5_austerlitz.py's docstring, written before the data.", **out}, indent=1),
            encoding="utf-8")
        print(f"written: {record}")
    return 0


# ── D5 ──────────────────────────────────────────────────────────────────────

def ulm(runs: pathlib.Path, jobs: int, record: str, seeds) -> int:
    began = time.time()
    work = []
    for seed in seeds:
        for play in ("straight", "round", "ahead"):
            work.append({"what": "ulm", "seed": seed, "play": play, "target": "Mack", "swap": False,
                         "out": str(runs / f"ulm_{play}_Mack_{seed}.json"), "runs": str(runs / "driver")})
        work.append({"what": "ulm", "seed": seed, "play": "ahead", "target": "ArchdukeCharles", "swap": True,
                     "out": str(runs / f"ulm_ahead_Charles_{seed}.json"), "runs": str(runs / "driver")})
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        datas = list(pool.map(run_child, work))
    table = []
    for job, data in zip(work, datas):
        n = data.get("notes") or {}
        row = {"seed": job["seed"], "play": job["play"], "target": job["target"], "error": n.get("error"),
               "caught": bool(n.get("caught")), "caught_turn1": bool(n.get("caught_turn1")),
               "start": n.get("start"), "end": n.get("end"), "turns": n.get("turns"), "orders": n.get("orders"),
               "enemy_turn": n.get("enemy_turn"), "closers": n.get("closers"), "log": n.get("log"),
               "battles": len(data.get("battles") or []), "trace": n.get("trace")}
        if row["start"] and row["end"]:
            row["france_lost"] = int(row["start"]["france"]) - int(row["end"]["france"])
            row["austria_lost"] = int(row["start"]["austria"]) - int(row["end"]["austria"])
        table.append(row)
    for row in table:
        print(f"\n{row['play']:8} at {row['target']:15} seed {row['seed']:10} "
              f"{'CAUGHT' if row['caught'] else 'not caught'}{' (in turn 1)' if row['caught_turn1'] else ''}  "
              f"France lost {row.get('france_lost')}  Austria lost {row.get('austria_lost')}  battles {row['battles']}")
        if row["error"]:
            print(f"   ERROR {row['error']}\n{row.get('trace')}")
            continue
        for t in row["turns"] or []:
            print(f"   turn {t['turn']}: ap {t['ap']}; he stands {t['target']}; roads {t['roads']}")
            for m in t["marches"]:
                print(f"      march {m['by'] or '-'} -> {m['road']}: {'there' if m['ok'] else 'NOT there'} | {m['says']}")
            if t.get("roads_after") != t["roads"]:
                print(f"      roads after the marches {t.get('roads_after')}")
        for o in row["orders"] or []:
            print(f"   turn {o['turn']} {o['by']:10} attacks: ok {o['ok']} ap {o['ap']} | he was {o['before']} -> "
                  f"{o['after']} | guns {o['guns']} | {o['says']}")
        for e in row["enemy_turn"] or []:
            print(f"   his own turn: {e['before']} -> {e['after']} did {e['did']}")
        print(f"   end: {row['end']}  closers {row['closers']}  answers {row['log']}")

    def count(play: str, target: str, key: str = "caught") -> int:
        return sum(1 for r in table if r["play"] == play and r["target"] == target and r[key])

    def lost(play: str) -> int:
        return sum(int(r.get("france_lost") or 0) for r in table if r["play"] == play and r["target"] == "Mack")

    n = len(seeds)
    a_ok = count("round", "Mack") >= D5A_ROUND and count("straight", "Mack") <= D5A_STRAIGHT
    ratio = lost("round") / float(max(1, lost("straight")))
    b_ok = ratio <= D5B_X
    c_ok = count("ahead", "ArchdukeCharles") <= D5C_ABLE and count("ahead", "Mack") >= D5C_POOR
    print("\nD5 - A WIN MADE ON THE MAP")
    print(f"  (a) the march wins what the straight attack does not: caught ROUND HIM in {count('round', 'Mack')} of {n} "
          f"(the mark {D5A_ROUND}); STRAIGHT AT HIM in {count('straight', 'Mack')} of {n} (the mark at most "
          f"{D5A_STRAIGHT}) - {'MET' if a_ok else 'MISSED'}")
    print(f"  (b) at no greater price: France lost {lost('round'):,} ROUND HIM against {lost('straight'):,} STRAIGHT "
          f"AT HIM: x{ratio:.3f} (the mark x{D5B_X}) - {'MET' if b_ok else 'MISSED'}")
    print(f"  (c) the able general is not caught so: A TURN AHEAD catches Charles in "
          f"{count('ahead', 'ArchdukeCharles')} of {n} (the mark at most {D5C_ABLE}) and Mack in "
          f"{count('ahead', 'Mack')} of {n} (the mark at least {D5C_POOR}) - {'MET' if c_ok else 'MISSED'}")
    print(f"  told, not judged: ROUND HIM takes him in turn 1 itself in {count('round', 'Mack', 'caught_turn1')} of {n}; "
          f"STRAIGHT AT HIM in {count('straight', 'Mack', 'caught_turn1')} of {n}")
    print(f"{time.time() - began:.0f} s")
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - a win made on the map (December 6, 2026): the marks are in "
                     "tools/_funb5_austerlitz.py's docstring, written before the data.",
            "marks": {"a": a_ok, "b": b_ok, "c": c_ok}, "plays": table}, indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


def why(runs: pathlib.Path, jobs: int, seeds) -> int:
    """A READING MADE AFTER D5's MARKS WERE READ (no mark of its own): Charles in Mack's place was
    not caught and Mack was. Is that the man's SKILL or his NATURE? The same play (A TURN AHEAD)
    with one thing changed at a time."""
    charles = {"tactical": 8, "shock": 6, "defense": 8, "command": 8}
    mack = {"tactical": 2, "shock": 3, "defense": 3, "command": 3}
    arms = [("Mack as he is (to the letter, 2/3/3/3)", "Mack", False, {}),
            ("Mack made careful (skills his own)", "Mack", False, {"Mack": {"personality": "cautious"}}),
            ("Mack made bold (skills his own)", "Mack", False, {"Mack": {"personality": "aggressive"}}),
            ("Mack given Charles's skills (still to the letter)", "Mack", False, {"Mack": {"skills": charles}}),
            ("Charles as he is, in Mack's place (careful, 8/6/8/8)", "ArchdukeCharles", True, {}),
            ("Charles made to the letter (skills his own)", "ArchdukeCharles", True,
             {"ArchdukeCharles": {"personality": "literal"}}),
            ("Charles given Mack's skills (still careful)", "ArchdukeCharles", True,
             {"ArchdukeCharles": {"skills": mack}})]
    work = []
    for index, (said, target, swap, make) in enumerate(arms):
        for seed in seeds:
            work.append({"what": "ulm", "seed": seed, "play": "ahead", "target": target, "swap": swap, "make": make,
                         "arm": said, "out": str(runs / f"why_{index}_{seed}.json"), "runs": str(runs / "driver")})
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        datas = list(pool.map(run_child, work))
    print("A TURN AHEAD, one thing changed at a time (a reading made after the marks; no mark of its own)")
    for said, _target, _swap, _make in arms:
        rows = [(job, data.get("notes") or {}) for job, data in zip(work, datas) if job["arm"] == said]
        caught = sum(1 for _j, n in rows if n.get("caught"))
        moved = 0
        did = []
        for job, n in rows:
            first = (n.get("enemy_turn") or [{}])[0]
            before, after = first.get("before") or {}, first.get("after") or {}
            went = bool(before.get("at") and after.get("at") and before.get("at") != after.get("at"))
            moved += went
            acts = "; ".join(f"{d['action']} {d['on']}" for d in first.get("did") or []) or "nothing told"
            did.append(f"{job['seed']}: {'to ' + str(after.get('at')) if went else 'stays'} ({acts})"
                       + (f" ERROR {n.get('error')}" if n.get("error") else ""))
        print(f"  {said:52} caught {caught} of {len(rows)}; left his post in his own first turn {moved} of {len(rows)}")
        for line in did:
            print(f"      {line[:230]}")
    return 0


def _through(state: dict, start: dict) -> bool:
    return bool(state and not state.get("gone") and not state.get("prisoner")
                and int(state.get("men") or 0) * 2 >= int((start or {}).get("men") or 0) > 0)


def cork(runs: pathlib.Path, jobs: int, record: str, seeds) -> int:
    began = time.time()
    work = []
    for seed in seeds:
        for target, swap_them, tag in (("Mack", False, "Mack"), ("ArchdukeCharles", True, "Charles")):
            work.append({"what": "ulm", "seed": seed, "play": "ahead", "target": target, "swap": swap_them,
                         "put": {CORK: "Franconia"}, "closer": CORK, "arm": "cork",
                         "out": str(runs / f"cork_{tag}_{seed}.json"), "runs": str(runs / "driver")})
            # (told beside the mark: the same play with NOBODY on the road - what does the cork add?)
            work.append({"what": "ulm", "seed": seed, "play": "ahead", "target": target, "swap": swap_them,
                         "put": {CORK: "Franconia"}, "closer": "nobody", "arm": "nobody",
                         "out": str(runs / f"nocork_{tag}_{seed}.json"), "runs": str(runs / "driver")})
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        datas = list(pool.map(run_child, work))
    table = []
    for job, data in zip(work, datas):
        n = data.get("notes") or {}
        start, end = n.get("start") or {}, n.get("end") or {}
        first = ((n.get("orders") or [{}])[0].get("after") or {})
        row = {"seed": job["seed"], "target": job["target"], "arm": job["arm"], "error": n.get("error"),
               "caught": bool(n.get("caught")),
               "first": bool(first.get("prisoner") or first.get("gone")), "first_to": str(first.get("at") or ""),
               "austria_lost": int(start.get("austria") or 0) - int(end.get("austria") or 0),
               "france_lost": int(start.get("france") or 0) - int(end.get("france") or 0),
               "through": _through(end.get("cork"), start.get("cork")), "start": start, "end": end,
               "turns": n.get("turns"), "orders": n.get("orders"), "enemy_turn": n.get("enemy_turn"),
               "log": n.get("log"), "trace": n.get("trace")}
        table.append(row)
        print(f"\n{row['arm']:6} at {row['target']:15} seed {row['seed']:10} {'CAUGHT' if row['caught'] else 'not caught'}; "
              f"the cork {'comes through' if row['through'] else 'IS LOST OR DRIVEN OFF'}: "
              f"{start.get('cork')} -> {end.get('cork')}")
        if row["error"]:
            print(f"   ERROR {row['error']}\n{row.get('trace')}")
            continue
        for t in row["turns"] or []:
            print(f"   turn {t['turn']}: ap {t['ap']}; he stands {t['target']}; roads {t['roads']}")
            for m in t["marches"]:
                print(f"      march {m['by'] or '-'} -> {m['road']}: {'there' if m['ok'] else 'NOT there'} | {m['says']}")
        for o in row["orders"] or []:
            print(f"   turn {o['turn']} {o['by']:10} attacks: ok {o['ok']} | he was {o['before']} -> {o['after']} | "
                  f"{o['says']}")
        for e in row["enemy_turn"] or []:
            print(f"   his own turn: {e['before']} -> {e['after']}; the cork {e.get('cork')}; did {e['did']}")

    def count(target: str, key: str, arm: str = "cork") -> int:
        return sum(1 for r in table if r["target"] == target and r["arm"] == arm and r[key])

    def lost(target: str, key: str, arm: str) -> int:
        return sum(int(r[key]) for r in table if r["target"] == target and r["arm"] == arm)

    n = len(seeds)
    cheap = (count("Mack", "caught") >= D6_CAUGHT and count("Mack", "through") >= D6_THROUGH_POOR
             and count("ArchdukeCharles", "through") >= D6_THROUGH_ABLE)
    print("\nD6 - A GUN CORPS AS THE CORK")
    print(f"  against Mack: caught in {count('Mack', 'caught')} of {n} (the mark {D6_CAUGHT}); the cork comes through "
          f"in {count('Mack', 'through')} of {n} (the mark {D6_THROUGH_POOR})")
    print(f"  against Charles in his place: caught in {count('ArchdukeCharles', 'caught')} of {n}; the cork comes "
          f"through in {count('ArchdukeCharles', 'through')} of {n} (the mark {D6_THROUGH_ABLE})")
    print(f"  a cheap trick: {'YES' if cheap else 'NO'}")
    print(f"  told beside the mark: Mack's FIRST defeat takes him in {count('Mack', 'first')} of {n}; after it he "
          f"stood at {sorted(r['first_to'] for r in table if r['target'] == 'Mack' and r['arm'] == 'cork')}")
    for target in ("Mack", "ArchdukeCharles"):
        print(f"  told beside the mark, NOBODY on the road, against {target}: caught in "
              f"{count(target, 'caught', 'nobody')} of {n} (with the cork {count(target, 'caught')}); Austria lost "
              f"{lost(target, 'austria_lost', 'nobody'):,} (with the cork {lost(target, 'austria_lost', 'cork'):,}); "
              f"France lost {lost(target, 'france_lost', 'nobody'):,} (with the cork "
              f"{lost(target, 'france_lost', 'cork'):,})")
    print(f"{time.time() - began:.0f} s")
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - a gun corps as the cork (December 6, 2026): the mark is in "
                     "tools/_funb5_austerlitz.py's docstring, written before the data.",
            "cheap_trick": cheap, "plays": table}, indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


def captures(runs: pathlib.Path, jobs: int, record: str, seeds, turns: int) -> int:
    began = time.time()
    work = [{"what": "campaign", "play": play, "seed": seed, "turns": turns,
             "out": str(runs / f"taken_{play}_{seed}.json"), "runs": str(runs / "driver")}
            for play in ("commanded", "ambient") for seed in seeds]
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        datas = list(pool.map(run_child, work))
    table, rows = [], []
    for job, data in zip(work, datas):
        taken = data.get("taken") or []
        table.append({"play": job["play"], "seed": job["seed"], "battles": len(data.get("battles") or []),
                      "turn": (data.get("end") or {}).get("turn"), "taken": taken,
                      "error": (data.get("notes") or {}).get("error")})
        print(f"\n{job['play']:9} {job['seed']:10} battles {len(data.get('battles') or [])}, ended turn "
              f"{(data.get('end') or {}).get('turn')}: {len(taken)} corps taken or destroyed"
              + (f"  ERROR {(data.get('notes') or {}).get('error')}" if (data.get("notes") or {}).get("error") else ""))
        for t in taken:
            rows.append(dict(t, play=job["play"], seed=job["seed"]))
            print(f"   turn {t['turn']:3} {t['kind']:9} {t['name']:16} ({t['nation']}{', guns' if t['guns'] else ''}) "
                  f"{t['men']:6} men at {t['at']:14} by {t['by'] or '-':10} | {t['why']}")

    def tell(name: str, pick) -> None:
        got = [r for r in rows if pick(r)]
        print(f"  {name}: {len(got)} corps, {sum(r['men'] for r in got):,} men "
              f"({len(got) / float(max(1, len(work))):.1f} a campaign)")

    print(f"\nTHE COUNT ({len(work)} campaigns of {turns} turns; told, not judged)")
    tell("taken prisoner, all", lambda r: r["kind"] == "captured")
    tell("  of them France's corps", lambda r: r["kind"] == "captured" and r["nation"] == r["player"])
    tell("  of them taken BY France", lambda r: r["kind"] == "captured" and r["by"] == r["player"])
    tell("  of them a court's corps taken by another court", lambda r: r["kind"] == "captured"
         and r["nation"] != r["player"] and r["by"] != r["player"])
    tell("  of them with 20,000 men or more", lambda r: r["kind"] == "captured" and r["men"] >= 20000)
    tell("  of them gun corps", lambda r: r["kind"] == "captured" and r["guns"])
    tell("destroyed, all", lambda r: r["kind"] == "destroyed")
    print(f"{time.time() - began:.0f} s")
    if record:
        pathlib.Path(record).write_text(json.dumps({
            "_note": "Row FUN, Session FUN-B5 - the count of corps taken or destroyed in fourteen campaigns "
                     "(December 6, 2026): told, not judged.", "campaigns": table}, indent=1), encoding="utf-8")
        print(f"written: {record}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--child", default="")
    ap.add_argument("--lay", action="store_true")
    ap.add_argument("--austerlitz", action="store_true")
    ap.add_argument("--ulm", action="store_true")
    ap.add_argument("--why", action="store_true")
    ap.add_argument("--cork", action="store_true")
    ap.add_argument("--captures", action="store_true")
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--runs", default=str(RUNS))
    ap.add_argument("--jobs", type=int, default=7)
    ap.add_argument("--seeds", default="")
    ap.add_argument("--record", default="")
    args = ap.parse_args()
    if args.child:
        return _child(args.child)
    runs = pathlib.Path(args.runs).resolve()
    runs.mkdir(parents=True, exist_ok=True)
    if args.lay or args.austerlitz:
        return austerlitz(runs, args.jobs, args.record, only_lay=args.lay)
    if args.ulm:
        seeds = tuple(s for s in args.seeds.split(",") if s) or SEEDS
        return ulm(runs, args.jobs, args.record, seeds)
    if args.why:
        seeds = tuple(s for s in args.seeds.split(",") if s) or SEEDS
        return why(runs, args.jobs, seeds)
    if args.cork:
        seeds = tuple(s for s in args.seeds.split(",") if s) or SEEDS
        return cork(runs, args.jobs, args.record, seeds)
    if args.captures:
        seeds = tuple(s for s in args.seeds.split(",") if s) or SEEDS
        return captures(runs, args.jobs, args.record, seeds, args.turns)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
