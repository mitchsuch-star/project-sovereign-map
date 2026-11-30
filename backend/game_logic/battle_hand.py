"""Row FUN, Session FUN-B2 — "the order of battle and the hand": the road.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3.4, §6 (the review the user
adopted) and the plan he approved in Plan Mode on November 28, 2026; the rules
`docs/SYSTEMS_REFERENCE.md` §244. The field's own half — who commands a part,
the pace, the card's seats, the plan, the stops and the words — is
`battle_field` (its laws 8 to 11). This module is the ROAD: how a key battle
the player orders waits for his card and his words, and how it is then fought.

HOW A BATTLE WAITS (the user's answer: "Three rounds"). Nothing is suspended.
The attack is fought AHEAD on a copy of the world — the whole attack road, the
one executor, the same dice — and what the copy fought is shown: first the
card (who stands where, as filled in), then each round up to the next stop.
Each answer fights the day ahead again FROM THE START with every answer so far
(`battle_field` law 11: the same dice give the same first rounds). When the day
runs to its end ahead, the REAL attack is run — once, through the one executor,
with the whole hand — and that is the battle applied. Until then nothing in the
game has changed: the card can be called off free, and what the world would
save is the board from before the order (a save itself is refused meanwhile).

NOTHING ELSE MOVES THE BOARD WHILE IT WAITS (the review, FUNB2-30). Every look
fights on a fresh copy of the world as it stands, so anything done between two
looks would make the rounds already watched another battle's. The gate stands
at the door (`main.serialize_state_mutations`): every POST is answered with the
refusal and the card again but the few in `OPEN_POSTS`; the command line's own
gate (`executor._exec_pending_gates`) lets a free read through and no order.

Measured before it was built (`docs/SYSTEMS_REFERENCE.md` §244.3): an attack
fought ahead on a deep copy leaves the real world byte for byte as it was, and
the real attack then gives the same battle and the same world — on a rolled
seed (the battle's streams are keyed on what the copy carries) and on the
historical seed (the module `random` state is held at the first look and put
back before every run).

WHAT IT KEEPS BESIDE THE WORLD: `world._pending_battle` — in memory only, like
`_pending_group` and `_pending_relay`; never in `to_dict`, never on a copy.

WHO GETS THE HAND: the player's own order to attack — typed, clicked, or
pressed after an objection or the muster's question — where the field fights
and the battle is a KEY one (`battle_day.key_bar`, 50,000 men). A marshal's
own attack (a march's arrival, a deed of his own, a defiance), the cavalry's
charge and every enemy attack are fought as filled in, each lead spending the
battle's points as the man he is (the user's answer: "Marshal commands"; the
hand there is Session FUN-B4's).
"""
from __future__ import annotations

import copy
import random
from contextvars import ContextVar
from typing import Any, Dict, List, Optional

from backend.errors import report
from backend.game_logic import battle_field as _field

RESULT_KEY = "battle_hand"
PLACES = _field.PARTS + (_field.RESERVE,)
ACTIONS = ("look", "fight", "word", "leave", "cancel")
# what the first order carried and the real run must carry again (never
# `_raw_input`: it re-arms asks the first order already passed)
CARRIED_FLAGS = ("_army_order", "_in_a_list", "held_back", "_auto_assigned",
                 "_auto_assign_explanation", "_target_disclosure", "_target_disclosure_fought")
HAND_KEYS = ("ask", "card", "final", "seats", "weight", "mode", "words", "leave")

WAITS = "A battle waits for your word, Sire: fight it, or call it off, before anything else."
NOTHING_WAITS = "No battle is waiting for your word."

# The POSTs that pass while a battle waits, each with why — everything else is
# answered at the door with the refusal and the card again (FUNB2-30).
OPEN_POSTS = {
    "/battle_hand": "the battle's own answers",
    "/command": "its own gate: an order is refused with the card again, a free read is answered",
    "/new_game": "another board: the battle that waited goes with the old one",
    "/load": "another board: the battle that waited goes with the old one",
    "/first_open": "a line of help marked read",
    "/notifications/dismiss": "a notice put away",
    "/diplomatic_preview": "a reading",
    "/config/llm": "the parser's setting",
    "/delete_save": "a file on the disk",
}

# True while an attack is being fought AHEAD on a copy — for the one or two
# instruments that keep every battle fought and must not keep these.
_LOOKING: ContextVar[bool] = ContextVar("a_battle_is_fought_ahead", default=False)


def looking_ahead() -> bool:
    return bool(_LOOKING.get())


# ═══════════════════════════════════════════════════════════════════════
# The record beside the world
# ═══════════════════════════════════════════════════════════════════════

def pending(world) -> Optional[Dict[str, Any]]:
    """The battle that waits for the player's word, or None."""
    rec = getattr(world, "_pending_battle", None) if world is not None else None
    return rec if isinstance(rec, dict) else None


def waits(world) -> bool:
    return pending(world) is not None


def waits_line(world) -> str:
    """What every other order is told while a battle waits — naming only what
    can still be done with it (FUNB2-32: at a stop, and after an objection
    overruled, the line said "call it off", which the battle no longer offers)."""
    rec = pending(world)
    if rec is None:
        return NOTHING_WAITS
    if rec.get("fought"):
        return "A battle waits for your word, Sire: give it, or go on, before anything else."
    if rec.get("committed"):
        return (f"A battle waits for your word, Sire: fight it, or leave it to "
                f"{_shown(rec.get('marshal'))}, before anything else.")
    return WAITS


def clear(world) -> None:
    if world is not None:
        world._pending_battle = None


def current_block(world) -> Optional[Dict[str, Any]]:
    """The card or the stop the waiting battle stands at, as last shown — for a
    refusal that must show it again. None when no battle waits."""
    rec = pending(world)
    if rec is None or not isinstance(rec.get("look"), dict):
        return None
    try:
        return _block(world, rec, rec["look"])
    except Exception as exc:
        report(exc, "battle_hand.current_block")
        return None


def refusal(world) -> Dict[str, Any]:
    """What every other order is told while a battle waits: the plain line, and
    the card again (a client that lost the battle window is shown it)."""
    out: Dict[str, Any] = {"success": False, "message": waits_line(world), "awaiting_response": True,
                           "battle_waits": True}
    block = current_block(world)
    if block:
        out[RESULT_KEY] = block
    return out


# ═══════════════════════════════════════════════════════════════════════
# The hand on the field's setup (`combat_executor._field_for`)
# ═══════════════════════════════════════════════════════════════════════

def lay(ctx, setup: Dict[str, Any]) -> None:
    """Lay the hand on the field's setup (`battle_field` law 9): in a KEY
    battle both commanders hold the battle's points (`battle_day.points_for` —
    the game's own figure) and the player's order brings his card and words.
    A battle under the key bar gets none and is FUN-B1's, byte for byte."""
    command = ctx.command if isinstance(getattr(ctx, "command", None), dict) else {}
    catch = command.get("_hand_catch")
    if isinstance(catch, dict):
        catch["setup"] = setup                      # what a look-ahead reads the field from
    if not _field.the_hand_is_given():
        return
    from backend.game_logic import battle_day
    world = ctx.world
    # the game's own figure for the men engaged (the one the key bar has always
    # read, and the great battle's name): both leads and every corps that came
    men = int(getattr(ctx, "total_engaged_strength", 0) or 0)
    if men <= 0:
        men = sum(int(row.get("men") or 0) for side in _field.SIDES for row in setup.get(side) or [])
    if men < int(battle_day.key_bar(world)):
        return
    hand = {"attacker": {"points": int(battle_day.points_for(ctx.marshal))},
            "defender": {"points": int(battle_day.points_for(ctx.enemy_marshal))}}
    mine = command.get("_hand")
    if isinstance(mine, dict) and getattr(ctx.marshal, "nation", None) == getattr(
            world, "player_nation", None):
        hand["attacker"].update({key: mine[key] for key in HAND_KEYS if key in mine})
    setup["hand"] = hand


# ═══════════════════════════════════════════════════════════════════════
# The look-ahead
# ═══════════════════════════════════════════════════════════════════════

def eligible(marshal, world, command) -> bool:
    """Is this attack the player's own order, of a kind that can wait for him?"""
    if not isinstance(command, dict) or world is None or marshal is None:
        return False
    if command.get("_strategic_execution") or command.get("_autonomous_execution"):
        return False                                 # a march's own attack runs inside the turn
    if command.get("_hand") is not None or command.get("_hand_off") or command.get("_dry"):
        return False
    if getattr(marshal, "nation", None) != getattr(world, "player_nation", None):
        return False
    if not _field.the_hand_is_given() or not _field.fights(world) or waits(world):
        return False
    from backend.commands.combat_executor import _attack_is_unordered
    if _attack_is_unordered(command):
        return False
    from backend.game_logic import battle_day
    return not battle_day.open_days(world)          # an old save's open day keeps its own table


def _hand_of(rec: Dict[str, Any]) -> Dict[str, Any]:
    """The player's hand as the field reads it, from the record."""
    hand: Dict[str, Any] = {"ask": True}
    card = rec.get("card") or {}
    if card.get("seats"):
        hand["seats"] = dict(card["seats"])
    if card.get("weight"):
        hand["weight"], hand["mode"] = str(card["weight"]), str(card.get("mode") or "attack")
    if rec.get("leave"):
        hand["leave"] = int(rec["leave"])
    if not rec.get("fought") and not rec.get("leave"):
        hand["card"] = True                          # still at the card: lay the field, fight nothing
    else:
        hand["words"] = [list(word) for word in rec.get("words") or []]
    return hand


def _twin(world):
    """A deep copy of the world to fight ahead on — without the battle that waits."""
    kept, world._pending_battle = getattr(world, "_pending_battle", None), None
    try:
        return copy.deepcopy(world)
    finally:
        world._pending_battle = kept


def _run(combat, world, game_state, rec: Dict[str, Any], hand: Dict[str, Any]) -> Dict[str, Any]:
    """Fight the attack AHEAD on a deep copy of the world, and leave no trace:
    the copy is thrown away, and what an attack writes outside the world is
    put back — the module `random` state, Berthier's rotation of observations,
    the executor's square notice. Returns {"result": the copy's result,
    "field": the field's own record, or None}.

    A look ahead never breaks the order (FUNB2-34): where the copy cannot be
    made or the fight ahead raises, no field comes back — the order is then
    fought as an order (`before_the_attack`), or with the hand so far (`answer`)."""
    from backend.game_logic import battle_report as _battle_report
    from backend.game_logic.campaign_variance import serve_campaign
    from backend.utils.quiet import quiet
    try:
        twin = _twin(world)
        serve_campaign(twin)
    except Exception as exc:
        report(exc, "battle_hand._run: the copy of the world")
        return {"result": {}, "field": None, "halted": 0, "region": ""}
    executor = getattr(combat, "_executor", None)
    square = (getattr(executor, "_pending_square_break", None),
              getattr(executor, "_pending_square_break_msg", ""))
    seen = _battle_report.hold_rotation()
    catch: Dict[str, Any] = {}
    command = dict(rec["command"], _hand=hand, _dry=True, _hand_catch=catch)
    result: Any = None
    looking = _LOOKING.set(True)
    random.setstate(rec["dice"])
    try:
        with quiet():
            result = combat._execute_attack(
                twin.marshals[rec["marshal"]], rec["target"], twin,
                dict(game_state or {}, world=twin),
                skip_reckless_popup=bool(rec.get("skip_reckless_popup")), command=command)
    except Exception as exc:                         # a look-ahead must never break the order
        report(exc, "battle_hand._run: the look-ahead")
    finally:
        _LOOKING.reset(looking)
        random.setstate(rec["dice"])
        _battle_report.put_back_rotation(seen)
        if executor is not None:
            executor._pending_square_break, executor._pending_square_break_msg = square
    setup = catch.get("setup") if isinstance(catch.get("setup"), dict) else {}
    fought = setup.get("fought")
    return {"result": result if isinstance(result, dict) else {},
            "field": fought.get("record") if isinstance(fought, dict) else None,
            "halted": int((fought or {}).get("halted") or 0) if isinstance(fought, dict) else 0,
            "region": str(setup.get("region") or "")}


def _asks(record: Optional[Dict[str, Any]]) -> bool:
    """Did the field keep a hand for the player's side (a key battle he commands)?"""
    hand = (record or {}).get("hand") if isinstance(record, dict) else None
    return isinstance(hand, dict) and hand.get("asks") == "attacker"


def before_the_attack(combat, marshal, target, world, game_state,
                      skip_reckless_popup: bool, command) -> Optional[Dict[str, Any]]:
    """The hook on `_execute_attack` (its second decorator). None: the attack
    runs now, as it always did. A result: the battle WAITS — nothing was
    fought and nothing has changed; the result carries the card."""
    if isinstance(command, dict) and command.get("_hand") is not None and not command.get("_dry"):
        rec = pending(world)
        if rec is not None:
            random.setstate(rec["dice"])             # the REAL run: on the dice the looks used
            clear(world)
        return None
    if not eligible(marshal, world, command):
        return None
    rec: Dict[str, Any] = {
        "marshal": str(marshal.name), "target": target,
        "skip_reckless_popup": bool(skip_reckless_popup),
        "command": dict(command), "dice": random.getstate(),
        "turn": int(getattr(world, "current_turn", 0) or 0),
        "card": {}, "words": [], "fought": False, "leave": 0, "stop": 0,
        # an order pressed through an objection has already cost the marshal's trust
        "committed": bool(command.get("_pressed")),
    }
    look = _run(combat, world, game_state, rec, _hand_of(rec))
    if not _asks(look["field"]):
        return None                                  # no key battle on a field: fought as before
    # every later run carries what the real one will (and no raw text)
    rec["command"] = _real_command(rec, command)
    rec["look"] = look
    world._pending_battle = rec
    block = _block(world, rec, look)
    return {"success": True, "requires_input": True, "no_action_cost": True,
            RESULT_KEY: block, "message": block["message"]}


def _real_command(rec: Dict[str, Any], first: Dict[str, Any]) -> Dict[str, Any]:
    command = {"marshal": rec["marshal"], "action": "attack", "target": rec["target"],
               "_muster_confirmed": True}
    for key in CARRIED_FLAGS:
        if key in first:
            command[key] = first[key]
    return command


# ═══════════════════════════════════════════════════════════════════════
# What the client is shown
# ═══════════════════════════════════════════════════════════════════════

def _shown(name: Any) -> str:
    from backend.display_names import humanize_entity_name
    return humanize_entity_name(str(name or ""))


# What a man does with the wing he is given — one plain line a nature (the
# field's law 8, said before the press: golden rule 11).
WING_LINES = {
    "aggressive": "He presses whatever stands before him.",
    "cautious": "He holds his wing, and goes forward only with the odds.",
    "literal": "He does what the plan says, and no more.",
}
WORD_LABELS = {
    "reserve": "Send the reserve", "guard": "Send in the Guard", "horse": "Loose the horse",
    "guns": "Mass the guns", "hold": "Tell a wing to hold", "back": "Tell a wing to give ground",
}
# (FUNB2-35: these said "the wing you choose" — and the centre is one of the choices)
WORD_SAYS = {
    "reserve": "The men held back go in where you choose — left, centre or right — now, and all at once.",
    "guard": ("The Guard goes in where you choose — left, centre or right — and the enemy's "
              "commander loses heart."),
    "horse": "The horse held back charges where you choose — left, centre or right.",
    "guns": "Your guns move to where you choose — left, centre or right — and fire from there.",
    "hold": ("The part of your line you choose holds: fewer of its men fall, more fall elsewhere "
             "in your line."),
    "back": ("The part of your line you choose gives ground: far fewer of its men fall, more fall "
             "elsewhere, and the enemy gains ground there."),
}

def _nature_key(marshal) -> str:
    raw = getattr(marshal, "personality", "")
    return str(getattr(raw, "value", raw) or "").lower()


# ── Row FUN, FUN-B3: the roads on the card (`battle_field` law 12) ─────────

def road_fixes_the_place(row: Dict[str, Any]) -> bool:
    """Does this corps' road decide its place? One that comes in on a flank or
    behind the enemy, and the horse and the Guard that come into the reserve —
    not a corps that comes up behind its own line and goes in where it is sent
    (the user's answer in Plan Mode: "No, it fights where it comes in")."""
    road = str(row.get("road") or "")
    if not road:
        return False
    return road != _field.ROAD_OWN or str(row.get("seat") or "") == _field.RESERVE


def _hour_said(row: Dict[str, Any]) -> str:
    return f"in the {_field._ordinal(int(row.get('hour') or 0))} hour"


def _road_note(row: Dict[str, Any], enemy: str) -> str:
    """ "Comes up on your right in the fourth hour, from Lorraine." — where a
    corps of ours comes onto the field, when, and from which province."""
    road, when = str(row.get("road") or ""), _hour_said(row)
    whence = f", from {row['from']}" if row.get("from") else ""
    held_back = str(row.get("seat") or "") == _field.RESERVE
    if road == _field.ROAD_BEHIND:
        # `closes`: the map says his road back runs through the province this
        # corps came from — closed to him while the corps stands behind his line
        # (kept short: a line that does not fit beside its buttons goes under them,
        # and a card of six corps then outgrew its room at 1600x900)
        closes = bool(row.get("closes"))
        if held_back:
            return (f"Comes up behind {enemy}'s line {when}{whence}, is held back there, and closes his "
                    f"road back." if closes else
                    f"Comes up behind {enemy}'s line {when}{whence}, and is held back there.")
        return (f"Comes up behind {enemy}'s line {when}{whence}, and closes his road back." if closes
                else f"Comes up behind {enemy}'s line {when}{whence}.")
    if road in (_field.ROAD_LEFT, _field.ROAD_RIGHT):
        if held_back:
            return f"Comes up on your {road} {when}{whence}, and is held back."
        return f"Comes up on your {road} {when}{whence}."
    if held_back:
        return f"Comes up behind your line {when}{whence}, and is held back."
    return f"Comes up behind your line {when}{whence}."


def _closed_by_the_road(row: Dict[str, Any], marching: bool, enemy: str) -> str:
    """Why the card's other places are closed to this corps — "" where they
    are open. Said on the closed button before it is pressed."""
    road = str(row.get("road") or "")
    held_back = str(row.get("seat") or "") == _field.RESERVE
    if road and held_back:
        if row.get("sovereign"):
            return (f"The Guard comes up behind {enemy}'s line, and is held back there until you "
                    f"send it in." if road == _field.ROAD_BEHIND else
                    "The Guard comes up after the battle has begun, and is held back.")
        return (f"The horse comes up behind {enemy}'s line, and is held back there until you loose it."
                if road == _field.ROAD_BEHIND else
                "The horse comes up after the battle has begun, and is held back until you loose it.")
    if road == _field.ROAD_BEHIND:
        return f"He comes onto the field behind {enemy}'s line, so that is where he fights."
    if road in (_field.ROAD_LEFT, _field.ROAD_RIGHT):
        return f"He comes onto the field on your {road}, so that is where he fights."
    if road:
        return ""                                    # behind our own line: where the card sends him
    if marching and row.get("lead"):
        return "He opens the battle: his corps holds the whole front until the others come up."
    return ""


def _plans(lead: str, stops: List[int]) -> List[Dict[str, str]]:
    """The plan's choices, each with what it will do — in everyday words."""
    at = " and ".join(f"the {_field._ordinal(h)}" for h in stops) or "the stops"
    out = [{"weight": "", "mode": "", "label": "No plan",
            "does": (f"The men you hold back wait for your word, at {at} hour. After the last "
                     f"stop {lead} brings in what is left, his own way.")}]
    for part in _field.PARTS:
        where = "at the centre" if part == "centre" else f"on the {part}"
        out.append({"weight": part, "mode": "attack", "label": f"Attack {where}",
                    "does": (f"The men you hold back go in {where} from the second hour, a part "
                             f"each hour. A man who goes to the letter presses there.")})
        out.append({"weight": part, "mode": "receive", "label": f"Receive, then strike {where}",
                    "does": (f"Men who go to the letter hold. The men you hold back go in {where} "
                             f"when the enemy there wavers — or sooner, to mend your own line; "
                             f"or late in the day.")})
    return out


def _kinds(offer: List[Dict[str, Any]], commanders: Dict[str, str]) -> List[Dict[str, Any]]:
    """The stop's words as the screen lays them: each word once, with the
    wings it can go to; then the words that need no wing."""
    out: List[Dict[str, Any]] = []
    for word in _field.WORDS_TO_A_PART:
        rows = [dict(o) for o in offer if o.get("word") == word]
        if not rows:
            continue
        for row in rows:
            part = str(row.get("part") or "")
            who = commanders.get(part, "")
            row["place"] = part.capitalize() + (f" — {who}" if who else "")
        ok = any(row.get("ok") for row in rows)
        whys = {str(row.get("why") or "") for row in rows}
        # closed everywhere for ONE reason: that reason; for several: each part's own
        # (FUNB2-35: it said only "It cannot be given now.")
        why = "" if ok else (whys.pop() if len(whys) == 1 else " ".join(
            f"{str(row.get('part') or '').capitalize()}: {row.get('why')}" for row in rows if row.get("why")))
        out.append({"word": word, "label": WORD_LABELS[word], "price": int(rows[0].get("price") or 0),
                    "ok": 1 if ok else 0, "why": why,
                    "does": WORD_SAYS[word], "parts": rows})
    for word in ("break_off", "stand", "leave"):
        row = next((dict(o) for o in offer if o.get("word") == word), None)
        if row is not None:
            out.append(dict(row, parts=[]))
    return out


def _held_back(record: Dict[str, Any]) -> str:
    """ "Held back: Lannes (13,500 men), Murat's horse, the Guard." — or ""."""
    timeline = record.get("timeline") or []
    blocks = record.get("blocks") or {}
    # as the field stands at the stop — after the words already given there
    now = ((((record.get("hand") or {}).get("now") or {}).get("blocks"))
           or (timeline[-1].get("blocks") if timeline else None) or {})
    corps = {str(row.get("name")): row for row in
             ((record.get("sides") or {}).get("attacker") or {}).get("corps") or []}
    men: Dict[str, int] = {}
    for block_id, block in blocks.items():
        if block.get("side") != "attacker":
            continue
        where = (now.get(block_id) or [0, 0, block.get("at")])[2]
        if where == _field.RESERVE:
            name = str(block.get("corps") or "")
            men[name] = men.get(name, 0) + int((now.get(block_id) or [block.get("men")])[0] or 0)
    said = []
    for name, count in men.items():
        row = corps.get(name) or {}
        if row.get("sovereign"):
            said.append(f"the Guard ({count:,} men)")
        elif row.get("arm") == "cavalry":
            said.append(f"{_shown(name)}'s horse ({count:,} men)")
        else:
            said.append(f"{_shown(name)} ({count:,} men)")
    return ("Held back: " + _field._listed(said) + ".") if said else "No one is held back."


def _hide_what_has_not_come(record: Dict[str, Any]) -> None:
    """FUN-B3 (the fog law, at a STOP): an enemy corps that has not yet come
    onto the field is not in what the game sends — no row, no block, in no
    hour's frame. The look ahead fights on the whole world and its record
    names every corps that WILL come, with its men and its hour; the player
    is told of an enemy corps when it stands on the field, and not before.
    (FUN-B2's stop sent a late enemy corps' row with its men and "late: 6".)"""
    blocks = record.get("blocks") or {}
    timeline = record.get("timeline") or []
    hand = record.get("hand") if isinstance(record.get("hand"), dict) else {}
    now = (hand.get("now") or {}).get("blocks") or (timeline[-1].get("blocks") if timeline else {}) or {}
    unseen = {block_id for block_id, block in blocks.items()
              if block.get("side") == "defender"
              and str((now.get(block_id) or [0, 0, block.get("at")])[2]) == _field.OFF}
    if not unseen:
        return
    record["blocks"] = {block_id: block for block_id, block in blocks.items() if block_id not in unseen}
    for frame in timeline:
        if isinstance(frame.get("blocks"), dict):
            frame["blocks"] = {block_id: state for block_id, state in frame["blocks"].items()
                               if block_id not in unseen}
    if isinstance((hand.get("now") or {}).get("blocks"), dict):
        hand["now"]["blocks"] = {block_id: state for block_id, state in hand["now"]["blocks"].items()
                                 if block_id not in unseen}
    sides = record.get("sides") or {}
    theirs = dict(sides.get("defender") or {})
    theirs["corps"] = [row for row in theirs.get("corps") or []
                       if not row.get("blocks") or any(i not in unseen for i in row["blocks"])]
    record["sides"] = dict(sides, defender=theirs)


def _still_to_come(record: Dict[str, Any]) -> List[str]:
    """ "Murat's horse, from your right in the fifth hour" — our own corps
    still on the road at a stop, soonest first (the field's `coming`)."""
    hand = record.get("hand") if isinstance(record.get("hand"), dict) else {}
    rows = {str(row.get("name")): row for row in
            ((record.get("sides") or {}).get("attacker") or {}).get("corps") or []}
    said: List[str] = []
    for coming in hand.get("coming") or []:
        row = rows.get(str(coming.get("name"))) or {}
        who = _shown(coming.get("name"))
        if row.get("sovereign") and not row.get("lead"):
            who = "the Guard"
        elif row.get("arm") == "cavalry":
            who = f"{who}'s horse"
        elif row.get("arm") == "artillery":
            who = f"{who}'s guns"
        road, when = str(coming.get("road") or ""), f"in the {_field._ordinal(int(coming.get('hour') or 0))} hour"
        if road == _field.ROAD_BEHIND:
            said.append(f"{who}, behind the enemy's line {when}")
        elif road in (_field.ROAD_LEFT, _field.ROAD_RIGHT):
            said.append(f"{who}, on your {road} {when}")
        else:
            said.append(f"{who}, behind your line {when}")
    return said


def _block(world, rec: Dict[str, Any], look: Dict[str, Any]) -> Dict[str, Any]:
    """The `battle_hand` block: the card (state "card"), or a round fought and
    the stop it waits at (state "stop"). Fog: the enemy's line is not laid
    before the first hour — neither side sees the other's card."""
    from backend.display_names import nature_of
    from backend.game_logic import precedence
    record = copy.deepcopy(look["field"] or {})
    hand = record.get("hand") or {}
    at_card = not rec.get("fought")
    tableau = (look.get("result") or {}).get("battle_diorama")
    tableau = tableau if isinstance(tableau, dict) else {}
    lead = world.get_marshal(rec["marshal"])
    sides = record.get("sides") or {}
    foe_name = str((sides.get("defender") or {}).get("lead") or "")
    foe = world.get_marshal(foe_name) if foe_name else None
    if at_card:
        # the card names the enemy the ORDER named — never a commander the look
        # ahead found leading the defence (FUNB2-31)
        named = world.get_marshal(rec["target"]) if isinstance(rec.get("target"), str) else None
        if named is not None:
            foe_name, foe = str(named.name), named
    region = str(tableau.get("region") or look.get("region") or "")
    name = str(tableau.get("battle_name") or "") or f"The battle at {_shown(region)}"
    corps: List[Dict[str, Any]] = []
    joining = []
    for row in (sides.get("attacker") or {}).get("corps") or []:
        man = world.get_marshal(row.get("name"))
        nature = nature_of(man, world) if man is not None else {}
        if man is not None and not row.get("lead"):
            joining.append(man)
        notes = []
        if row.get("sovereign") and not row.get("lead"):
            notes.append("The Guard: it stays held back, and goes in at your word alone (2 points).")
        if row.get("arm") == "cavalry":
            notes.append("Horse.")
        elif row.get("arm") == "artillery":
            notes.append("Guns.")
        marching = any(other.get("road") for other in (sides.get("attacker") or {}).get("corps") or [])
        road = str(row.get("road") or "")
        closed = _closed_by_the_road(row, marching, _shown(foe_name))
        if row.get("late") and not road:
            notes.append(f"Comes up late: he goes in at the {_field._ordinal(int(row['late']))} hour.")
        gift = row.get("gift") if isinstance(row.get("gift"), dict) else {}
        corps.append({
            "name": str(row.get("name") or ""), "shown": _shown(row.get("name")),
            "nature": str(nature.get("nature") or row.get("nature") or ""),
            "wing_line": (WING_LINES.get(_nature_key(man), "") if man is not None
                          and not (row.get("sovereign") and not row.get("lead")) else ""),
            "men": int(row.get("men") or 0), "arm": str(row.get("arm") or ""),
            "seat": str(row.get("seat") or ""), "late": int(row.get("late") or 0),
            "guard": bool(row.get("sovereign")) and not row.get("lead"), "lead": bool(row.get("lead")),
            "blocks": len(row.get("blocks") or []),
            "note": " ".join(notes),
            # FUN-B3 (law 12): the road he comes by and his hour; the province he
            # marched from (ours alone ever carry one); his whole corps where only
            # a part of it fights; why the card's other places are closed to him
            "road": road, "hour": int(row.get("hour") or 0), "from": str(row.get("from") or ""),
            "whole": int(row.get("whole") or 0), "closed": closed,
            "road_says": _road_note(row, _shown(foe_name)) if road else "",
            "gift_says": (f"{gift.get('name')}: {gift.get('says')}" if gift.get("says") else ""),
            "title": str(row.get("title") or ""),
        })
    warnings: List[str] = []
    try:
        # one man a line, each the court's own sentence WHOLE (FUNB2-25, seen in the
        # real game: the joined line was cut at every ";" and a rival's sentence has
        # one of its own — "! a support order beside him is resented." stood alone)
        for man in (joining if lead is not None else []):
            line = str(precedence.order_card_line(world, lead, [man]) or "").strip()
            if line:
                warnings.append(line.rstrip(".") + ".")
    except Exception as exc:
        report(exc, "battle_hand._block: the court's line")
    if at_card:
        # FUNB2-31 (the review): before the first hour the card tells NOTHING of
        # the enemy's army — on the screen, and in what the game sends. The look
        # ahead fights on the whole world, and its record named every enemy corps
        # with its men, the ones still on the road among them; a card can be
        # called off free, so that was a free count of an army the map may show
        # only in part. His blocks and his corps come with the first hour (the
        # window lays them as they come: `battle_field.gd` `_lay_more`).
        record["blocks"] = {block_id: block for block_id, block in (record.get("blocks") or {}).items()
                            if block.get("side") != "defender"}
        record["sides"] = dict(sides, defender={"corps": [], "lead": ""})
        record["timeline"] = []
        record["why"] = ""
    else:
        _hide_what_has_not_come(record)
        # (the review) the day is not over: nothing says yet how it went — the look
        # ahead's line would name a winner off a battle half fought — and an enemy
        # corps' whole strength is the end screen's figure, not a stop's
        record["why"] = ""
        for theirs in ((record.get("sides") or {}).get("defender") or {}).get("corps") or []:
            theirs.pop("whole", None)
    # his points left are his own until the day is over (the last reply's record
    # tells them, as every fought battle's does)
    if isinstance(hand.get("points"), dict):
        hand["points"].pop("defender", None)
    points = (hand.get("points") or {}).get("attacker") or [0, 0]
    lead_shown = _shown(rec["marshal"])
    out: Dict[str, Any] = {
        "state": "card" if at_card else "stop",
        "battle_name": name,
        "region": region, "turn": int(rec.get("turn") or 0),
        "attacker_nation": str(getattr(lead, "nation", "") or ""),
        "defender_nation": str(getattr(foe, "nation", "") or ""),
        "lead": rec["marshal"], "lead_shown": lead_shown,
        "enemy": foe_name, "enemy_shown": _shown(foe_name),
        "points": [int(points[0]), int(points[1])],
        "stops": [int(h) for h in hand.get("stops") or []],
        "corps": corps,
        "plan": {"weight": str((rec.get("card") or {}).get("weight") or ""),
                 "mode": str((rec.get("card") or {}).get("mode") or "")},
        "warnings": warnings,
        "can_cancel": bool(at_card and not rec.get("committed")),
        "record": record,
    }
    if at_card:
        out["plans"] = _plans(lead_shown, out["stops"])
        out["message"] = (f"A pitched battle. Set your order of battle, Sire — it is filled in as "
                          f"{lead_shown} would have it — then fight.")
    else:
        hour = int(look.get("halted") or 0)
        timeline = record.get("timeline") or []
        wings = ((timeline[-1].get("wings") if timeline else None) or {}).get("attacker") or {}
        commanders = {part: _shown(row[0]) for part, row in wings.items()
                      if isinstance(row, (list, tuple)) and row}
        offer = list(hand.get("offer") or [])
        index = int(rec.get("stop") or 0)
        out["stop"] = index
        out["hour"] = hour
        # the round this stop closes: the hours after `from_hour`, up to `hour`
        out["from_hour"] = int(out["stops"][index - 2]) if 2 <= index <= len(out["stops"]) + 1 else 0
        out["offer"] = offer
        out["kinds"] = _kinds(offer, commanders)
        out["held"] = _held_back(record)
        # FUN-B3: our own corps still on the road, soonest first
        out["coming"] = _still_to_come(record)
        out["coming_line"] = ("Still to come: " + "; ".join(out["coming"]) + ".") if out["coming"] else ""
        # the words he has given at THIS stop so far (it waits until he goes on)
        out["given"] = [line for line in (
            _field._word_line(word, 0, lead_shown, _shown(word.get("corps")))
            for word in hand.get("said") or []
            if word.get("side") == "attacker" and word.get("yours")
            and int(word.get("hour") or 0) == hour) if line]
        out["message"] = (f"The {_field._ordinal(hour)} hour. The battle waits for your word, Sire: "
                          f"{_points_said(int(points[0]))}.")
    return out


def _points_said(n: int) -> str:
    return "no point is left" if n <= 0 else ("1 point is left" if n == 1 else f"{n} points are left")


# ═══════════════════════════════════════════════════════════════════════
# The player's answers (`POST /battle_hand`)
# ═══════════════════════════════════════════════════════════════════════

def _clean_card(rec: Dict[str, Any], card: Any) -> Dict[str, Any]:
    """The card as given, kept to what the field knows: a seat for corps that
    are on this field, a part for the weight, attack or receive."""
    card = card if isinstance(card, dict) else {}
    rows = {str(row.get("name")): row for row in
            ((((rec.get("look") or {}).get("field") or {}).get("sides") or {}).get("attacker") or {})
            .get("corps") or []}
    seats: Dict[str, str] = {}
    for name, seat in (card.get("seats") or {}).items() if isinstance(card.get("seats"), dict) else ():
        row = rows.get(str(name))
        if row is None or str(seat) not in PLACES:
            continue
        # FUN-B3 (law 12): a corps whose road decides its place takes no other,
        # and one that comes up behind our line goes straight into the line
        if road_fixes_the_place(row) or (row.get("road") and str(seat) == _field.RESERVE):
            continue
        seats[str(name)] = str(seat)
    weight = str(card.get("weight") or "")
    mode = str(card.get("mode") or "")
    if weight not in _field.PARTS:
        weight, mode = "", ""
    elif mode not in ("attack", "receive"):
        mode = "attack"
    return {"seats": seats, "weight": weight, "mode": mode}


def answer(world, game_state, combat, body: Dict[str, Any]) -> Dict[str, Any]:
    """One answer of the player's to the battle that waits. Returns ONE of
    {"refused": line} · {"cancelled": line} · {"block": the next card or stop}
    · {"run": the command of the real attack} (the caller runs it through the
    one executor: the day has been fought ahead to its end)."""
    rec = pending(world)
    if rec is None:
        return {"refused": NOTHING_WAITS}
    action = str((body or {}).get("action") or "").lower()
    if action not in ACTIONS:
        return {"refused": "That is no answer to a battle: fight, give a word, leave it, or call it off."}
    lead = _shown(rec["marshal"])
    if action == "cancel":
        if rec.get("fought") or rec.get("committed"):
            return {"refused": ("The battle is joined: it cannot be called off now." if rec.get("fought")
                                else f"{lead} has his order already: fight it, or leave it to him.")}
        clear(world)
        return {"cancelled": f"The attack is called off, Sire. {lead} stands where he was; nothing was spent."}
    if action == "look":
        if rec.get("fought"):
            return {"refused": "The battle is joined: the order of battle stands."}
        rec["card"] = _clean_card(rec, (body or {}).get("card"))
    elif action == "fight":
        if rec.get("fought"):
            return {"refused": "The battle is already joined."}
        if isinstance((body or {}).get("card"), dict):
            rec["card"] = _clean_card(rec, body.get("card"))
        rec["fought"] = True
    elif action == "leave":
        if isinstance((body or {}).get("card"), dict) and not rec.get("fought"):
            rec["card"] = _clean_card(rec, body.get("card"))
        # the field's own count (`_left_from`): 1 from the card; k + 1 at stop k —
        # the hours he watched stay his, the lead commands from the hour after
        rec["leave"] = (int(rec.get("stop") or 0) + 1) if rec.get("fought") else 1
        rec["fought"] = True
    else:                                            # a word, at the stop the day waits at
        if not rec.get("fought") or not rec.get("stop"):
            return {"refused": "The battle is not at a stop: there is no word to give yet."}
        word = (body or {}).get("word") if isinstance((body or {}).get("word"), dict) else {}
        kind, part = str(word.get("word") or ""), str(word.get("part") or "")
        offer = (((rec.get("look") or {}).get("field") or {}).get("hand") or {}).get("offer") or []
        row = next((o for o in offer if o.get("word") == kind and str(o.get("part") or "") == part), None)
        if row is None or kind == "leave":
            return {"refused": "That word is not offered at this stop."}
        if not row.get("ok"):
            return {"refused": str(row.get("why") or "That word cannot be given now.")}
        rec["words"] = list(rec.get("words") or []) + [[int(rec["stop"]), kind, part]]
    look = _run(combat, world, game_state, rec, _hand_of(rec))
    rec["look"] = look
    if not _asks(look["field"]):
        # the battle is gone from under the card (it cannot be, with nothing else
        # allowed to act meanwhile): let the order run as an order
        return {"run": dict(rec["command"], _hand=dict(_hand_of(rec), final=True))}
    hand = (look["field"] or {}).get("hand") or {}
    if not rec.get("fought"):
        return {"block": _block(world, rec, look)}
    halted = int(look.get("halted") or 0)
    if halted and halted in (hand.get("stops") or []):
        rec["stop"] = list(hand["stops"]).index(halted) + 1
        rec["shown"] = len((look["field"] or {}).get("timeline") or [])
        return {"block": _block(world, rec, look)}
    return {"run": dict(rec["command"], _hand=dict(_hand_of(rec), final=True))}
