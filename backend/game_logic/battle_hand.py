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
and the battle is a KEY one (`battle_day.key_bar`, 50,000 men). The cavalry's
charge is fought as filled in, each lead spending the battle's points as the
man he is.

ROW FUN, SESSION FUN-B4 — "the hand on the defence" (November 30, 2026;
`docs/SYSTEMS_REFERENCE.md` §246; the seam `battle_field.the_hand_reaches_
the_turn`). A KEY battle that begins WHILE THE TURN TURNS and that the
player's marshal LEADS — as attacker (his march's arrival, his task, his own
initiative) or as DEFENDER (the enemy falls on him) — waits for his card too:

  1. End Turn first fights the WHOLE turn AHEAD on a copy of the board
     (`through_the_turn`, around `MetaExecutor._execute_end_turn`). Every
     outermost attack of the turn is a DOOR, counted in the order the turn
     fights them (`at_the_door`). At a door where the player's nation leads a
     side, a look fights the battle on a copy (`_run`); where the field keeps a
     hand for him the turn fought ahead STOPS there (`_TheTurnHalts`, raised
     only on the copy): the board at the door, the dice, Berthier's rotation,
     the notes and the executor's stamps at the door are KEPT, and the card is
     shown. Nothing of the turn has happened.
  2. Each answer fights that battle again from the kept door (`_run` reads the
     kept board), as FUN-B2's answers do for an order.
  3. After his last word the hand is FILED under its door (`world._turn_
     hands`, in memory only, with the battle's identity) and End Turn is
     pressed again: the turn is fought ahead again with every hand filed — to
     the next battle of his (its card) — or to its end, and then the REAL turn
     runs ONCE on the real board, every filed hand laid at its door. The real
     turn never stops; a door it finds no hand for is the marshal's day, and
     says so in the log.
  4. "Leave it to <marshal>" from an untouched card files no hand at all: the
     turn is the turn with the seam down, board for board.

The hand rides a SIDE CHANNEL at a turn's door (`_DOOR`), never a key on the
door's own order — an AI's attack and a strategic march reach the attack with
their own command, or with none. Two flags: `_LOOKING` — "this fight is not
the campaign's" (raised by every look and by the turn fought ahead; the
harvest reads it) — and `_NESTED` — "inside one battle's look" (raised by
`_run` alone; the door logic stands aside while it is up).
"""
from __future__ import annotations

import copy
import random
from contextvars import ContextVar
from typing import Any, Dict, List, Optional, Tuple

from backend.errors import report
from backend.game_logic import battle_field as _field

RESULT_KEY = "battle_hand"
PLACES = _field.PARTS + (_field.RESERVE,)
ACTIONS = ("look", "fight", "word", "leave", "cancel")
# what the first order carried and the real run must carry again (never
# `_raw_input`: it re-arms asks the first order already passed)
CARRIED_FLAGS = ("_army_order", "_in_a_list", "held_back", "_auto_assigned",
                 "_auto_assign_explanation", "_target_disclosure", "_target_disclosure_fought")
# (FUN-B5: `guns` — the card's place for each of the player's gun corps: a part
# of his line to stand behind, or `battle_field.NEXT_DOOR` for one that answered
# the call and is kept in its province; read by `combat_executor._field_guns`)
HAND_KEYS = ("ask", "card", "final", "seats", "weight", "mode", "words", "leave", "guns")
GUN_PLACES = _field.PARTS + (_field.NEXT_DOOR,)

WAITS = "A battle waits for your word, Sire: fight it, or call it off, before anything else."
NOTHING_WAITS = "No battle is waiting for your word."
# FUN-B4: what a battle that came in the turn answers to "call it off"
NO_CALLING_OFF = ("The enemy is upon {lead}: this battle cannot be called off. "
                  "Fight it, or leave it to {lead}.")
NO_CALLING_OFF_OURS = ("{lead} has already gone in: this battle cannot be called off. "
                       "Fight it, or leave it to him.")
OTHER_BATTLE = "That battle is over, Sire: this one waits for your word."

# What lives beside the world in memory and never rides a copy of it (FUN-B2's
# waiting battle; FUN-B4's filed hands and the last turn's reply kept for a
# retry): each holds a copy of the board, an executor, or both.
IN_MEMORY = ("_pending_battle", "_turn_hands", "_turn_reply_kept")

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
# instruments that keep every battle fought and must not keep these. FUN-B4:
# raised too while a whole turn is fought ahead (`through_the_turn`).
_LOOKING: ContextVar[bool] = ContextVar("a_battle_is_fought_ahead", default=False)
# FUN-B4: True inside ONE battle's look (`_run`) — the turn's door logic stands
# aside while it is up (a look neither counts a door nor stops the turn).
_NESTED: ContextVar[bool] = ContextVar("one_battle_is_looked_at", default=False)
# FUN-B4: the turn being fought — {"ahead", "world", "hands", "doors", "fought"};
# set only inside `through_the_turn`.
_TURN: ContextVar[Optional[Dict[str, Any]]] = ContextVar("the_turn_and_its_hands", default=None)
# FUN-B4: the door being fought — {"hand", "catch", "side", "used", "ordinal"};
# the side channel `lay` reads the hand from (and an attack inside the door's
# own attack — the reckless charge that falls through — is no new door).
_DOOR: ContextVar[Optional[Dict[str, Any]]] = ContextVar("the_door_being_fought", default=None)


class _TheTurnHalts(BaseException):
    """FUN-B4: raised at the door of a key battle the player's marshal leads,
    in a turn fought AHEAD on a copy of the board — the look ahead ends there.
    A BaseException, so the turn's `except Exception` guards (a court's turn,
    the advance's rollback, the night's plans) let it through to
    `through_the_turn`, the one place that catches it. Raised only where the
    world is that look ahead's own copy (`at_the_door`)."""

    def __init__(self, rec: Dict[str, Any]):
        super().__init__("a pitched battle waits for the player's card")
        self.rec = rec


def looking_ahead() -> bool:
    return bool(_LOOKING.get())


# ── what a battle reads outside the board (FUN-B4) ─────────────────────────
# The module dice (the `historical` seed draws from them), Berthier's rotation
# of remarks, the sightings counter, the glory note and the executor's stamps
# (`_current_sortie` stops a sortie's advance; the square notice). A look and a
# turn fought ahead put every one back; a battle waiting for the card keeps its
# door's own, and every answer fights from them.
_STAMPS = ("_current_sortie", "_pending_square_break", "_pending_square_break_msg")


def _hold_process(executor=None) -> Dict[str, Any]:
    from backend.game_logic import battle_report as _battle_report
    from backend.game_logic import intel_surfaces as _intel_surfaces
    from backend.game_logic import jealousy as _jealousy
    held: Dict[str, Any] = {
        "dice": random.getstate(),
        "rotation": _battle_report.hold_rotation(),
        "scans": list(_intel_surfaces.SIGHTINGS_SCANS),
        "glory": list(_jealousy._GLORY_PLACE),
    }
    if executor is not None:
        held["stamps"] = {key: copy.copy(getattr(executor, key)) for key in _STAMPS
                          if hasattr(executor, key)}
    return held


def _put_back_process(held: Dict[str, Any], executor=None) -> None:
    from backend.game_logic import battle_report as _battle_report
    from backend.game_logic import intel_surfaces as _intel_surfaces
    from backend.game_logic import jealousy as _jealousy
    random.setstate(held["dice"])
    _battle_report.put_back_rotation(held["rotation"])
    _intel_surfaces.SIGHTINGS_SCANS[:] = list(held["scans"])
    _jealousy._GLORY_PLACE[:] = list(held["glory"])
    if executor is not None:
        for key, value in (held.get("stamps") or {}).items():
            setattr(executor, key, copy.copy(value))


def _hold_tally() -> tuple:
    """The error log's counters (a look ahead's own reports must not spend the
    real turn's one warning with its stack)."""
    from backend import errors as _errors
    with _errors._LOCK:
        return (_errors._TALLY.copy(), dict(_errors._FIRST), set(_errors._SPOKEN))


def _put_back_tally(held: tuple) -> None:
    from backend import errors as _errors
    with _errors._LOCK:
        _errors._TALLY.clear()
        _errors._TALLY.update(held[0])
        _errors._FIRST.clear()
        _errors._FIRST.update(held[1])
        _errors._SPOKEN.clear()
        _errors._SPOKEN.update(held[2])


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
                f"{_shown(rec.get('lead') or rec.get('marshal'))}, before anything else.")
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

def _players_side_of(ctx) -> str:
    """The side the player's nation leads in this attack — "attacker",
    "defender" — or "" (an attack between two other courts)."""
    player = getattr(ctx.world, "player_nation", None)
    if player and getattr(ctx.marshal, "nation", None) == player:
        return "attacker"
    if player and getattr(getattr(ctx, "enemy_marshal", None), "nation", None) == player:
        return "defender"
    return ""


def lay(ctx, setup: Dict[str, Any]) -> None:
    """Lay the hand on the field's setup (`battle_field` law 9): in a KEY
    battle both commanders hold the battle's points (`battle_day.points_for` —
    the game's own figure) and the player's order brings his card and words.
    A battle under the key bar gets none and is FUN-B1's, byte for byte.

    FUN-B4: at a turn's door the hand comes by the side channel (`_DOOR`) and
    is laid on the side the player's nation leads — attacker or defender."""
    command = ctx.command if isinstance(getattr(ctx, "command", None), dict) else {}
    door = _DOOR.get()
    if door is not None and door.get("used"):
        door = {}                                    # (one battle a door: a second gets no hand)
    catch = door.get("catch") if door is not None else command.get("_hand_catch")
    if isinstance(catch, dict):
        catch["setup"] = setup                      # what a look-ahead reads the field from
    if not _field.the_hand_is_given():
        return
    from backend.game_logic import battle_day
    world = ctx.world
    side = _players_side_of(ctx)
    # the game's own figure for the men engaged (the one the key bar has always
    # read, and the great battle's name): both leads and every corps that came.
    # (FUN-B4 measured counting the corps standing in the province too: France's
    # forty-turn result on the historical seed fell from 28 to 18, below the
    # 23-28 guard — `tools/_funb4_band_count_2026_11_30.json` — so it was not kept.)
    men = int(getattr(ctx, "total_engaged_strength", 0) or 0)
    if men <= 0:
        men = sum(int(row.get("men") or 0) for name in _field.SIDES for row in setup.get(name) or [])
    if men < int(battle_day.key_bar(world)):
        return
    hand = {"attacker": {"points": int(battle_day.points_for(ctx.marshal))},
            "defender": {"points": int(battle_day.points_for(ctx.enemy_marshal))}}
    if door is not None:
        mine = door.get("hand")
        if isinstance(mine, dict) and side:
            hand[side].update({key: mine[key] for key in HAND_KEYS if key in mine})
        if door:
            door["used"] = True
    else:
        mine = command.get("_hand")
        if isinstance(mine, dict) and side == "attacker":
            hand["attacker"].update({key: mine[key] for key in HAND_KEYS if key in mine})
    setup["hand"] = hand


# ═══════════════════════════════════════════════════════════════════════
# The look-ahead
# ═══════════════════════════════════════════════════════════════════════

def eligible(marshal, world, command) -> bool:
    """Is this attack the player's own order, of a kind that can wait for him?"""
    if not isinstance(command, dict) or world is None or marshal is None:
        return False
    if _TURN.get() is not None or _NESTED.get():
        return False                                 # FUN-B4: an attack inside the turn is its door's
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
    if card.get("guns"):
        hand["guns"] = dict(card["guns"])            # FUN-B5: where each of his gun corps stands
    if rec.get("leave"):
        hand["leave"] = int(rec["leave"])
    if not rec.get("fought") and not rec.get("leave"):
        hand["card"] = True                          # still at the card: lay the field, fight nothing
    else:
        hand["words"] = [list(word) for word in rec.get("words") or []]
    return hand


def _twin(world):
    """A deep copy of the world to fight ahead on — without what lives beside
    it in memory (the battle that waits, the turn's filed hands: `IN_MEMORY`)."""
    kept = {name: getattr(world, name, None) for name in IN_MEMORY}
    for name in IN_MEMORY:
        setattr(world, name, None)
    try:
        return copy.deepcopy(world)
    finally:
        for name, value in kept.items():
            setattr(world, name, value)


def _run(combat, world, game_state, rec: Dict[str, Any], hand: Dict[str, Any]) -> Dict[str, Any]:
    """Fight the attack AHEAD on a deep copy of the world, and leave no trace:
    the copy is thrown away, and what an attack writes outside the world is
    put back — the module `random` state, Berthier's rotation of observations,
    the sightings counter, the glory note, the executor's stamps (the square
    notice, the sortie). Returns {"result": the copy's result, "field": the
    field's own record, or None}.

    FUN-B4: a battle that came in the turn (`rec["in_turn"]`) is fought from
    the board KEPT at its door, by the door's own combat object, on the door's
    own order (None stays None) and from the door's own dice, rotation, notes
    and stamps; its hand rides the side channel (`_DOOR`).

    A look ahead never breaks the order (FUNB2-34): where the copy cannot be
    made or the fight ahead raises, no field comes back — the order is then
    fought as an order (`before_the_attack`), or with the hand so far (`answer`)."""
    from backend.game_logic.campaign_variance import serve_campaign
    from backend.utils.quiet import quiet
    turn_card = bool(rec.get("in_turn"))
    if turn_card:
        world, combat, game_state = rec["kept"], rec["combat"], rec.get("game_state") or {}
    try:
        twin = _twin(world)
        serve_campaign(twin)
    except Exception as exc:
        report(exc, "battle_hand._run: the copy of the world")
        return {"result": {}, "field": None, "halted": 0, "region": ""}
    executor = getattr(combat, "_executor", None)
    held = _hold_process(executor)
    catch: Dict[str, Any] = {}
    door = None
    if turn_card:
        command = copy.deepcopy(rec["command"])
        door = _DOOR.set({"hand": hand, "catch": catch, "side": rec.get("side"), "used": False})
    else:
        command = dict(rec["command"], _hand=hand, _dry=True, _hand_catch=catch)
    result: Any = None
    looking, nested = _LOOKING.set(True), _NESTED.set(True)
    if turn_card:
        _put_back_process(rec["process"], executor)          # the door's own dice, rotation, notes, stamps
    else:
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
        _NESTED.reset(nested)
        _LOOKING.reset(looking)
        if door is not None:
            _DOOR.reset(door)
        _put_back_process(held, executor)
        if not turn_card:
            random.setstate(rec["dice"])                       # FUN-B2: the dice stay at the order's
    setup = catch.get("setup") if isinstance(catch.get("setup"), dict) else {}
    fought = setup.get("fought")
    return {"result": result if isinstance(result, dict) else {},
            "field": fought.get("record") if isinstance(fought, dict) else None,
            "halted": int((fought or {}).get("halted") or 0) if isinstance(fought, dict) else 0,
            "region": str(setup.get("region") or "")}


def _asks(record: Optional[Dict[str, Any]]) -> str:
    """Did the field keep a hand for the player's side (a key battle he
    commands)? The side it keeps it for — "attacker", or (FUN-B4) "defender"
    — or "". Only the player's side ever carries `ask`."""
    hand = (record or {}).get("hand") if isinstance(record, dict) else None
    asks = str(hand.get("asks") or "") if isinstance(hand, dict) else ""
    return asks if asks in _field.SIDES else ""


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
        # FUN-B4: the side the player leads, his lead, and the battle's name on
        # every block and answer (the order's own attack: his, from the front)
        "side": "attacker", "lead": str(marshal.name),
        "battle_id": f"order-{int(getattr(world, 'current_turn', 0) or 0)}-{marshal.name}",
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


# ── Row FUN, FUN-B5: the guns on the card (`battle_field` law 14) ──────────

EDGE_WORDS = {"own": "behind your line", "left": "on your left", "right": "on your right"}
MASSING_SAYS = ("Every gun of yours that can reach — on the field and next door — turns all its fire "
                "on the part of his line you choose, until the next stop. His men there lose heart "
                "faster; the rest of his line goes without your guns' fire meanwhile. No gun moves.")
# (the user's word, December 5: "give all units some guns just make the main gun
# units do more") — with every corps' own guns on the field, the word is the GUN
# CORPS' alone, and both sentences say so
MASSING_SAYS_GUN_CORPS = ("Every gun corps of yours that can reach — on the field and next door — turns all "
                          "its fire on the part of his line you choose, until the next stop. His men there "
                          "lose heart faster; the rest of his line goes without that fire meanwhile. No gun "
                          "moves, and each corps' own guns fire on as before.")
NO_GUN_CORPS_SAYS = ("A gun corps turns all its fire on one part of his line. Each corps' own guns stay "
                     "with it and fire at the men in front of them.")


def _corps_bring_guns() -> bool:
    return bool(_field.the_guns_stand_back() and _field.every_corps_brings_guns())


def _gun_rows(record: Optional[Dict[str, Any]], side: str) -> Dict[str, Dict[str, Any]]:
    """One side's gun corps in a look's field, by name: the batteries on the
    field or coming to it (the corps' own rows), and the gun corps next door
    (`record["guns"]["edge"]`) — each with `place`: the part it stands behind,
    or `battle_field.NEXT_DOOR`; and `answered`: the card may move it between
    the two (it answered the call from a province beside the battle's)."""
    record = record if isinstance(record, dict) else {}
    out: Dict[str, Dict[str, Any]] = {}
    for row in ((record.get("sides") or {}).get(side) or {}).get("corps") or []:
        if row.get("battery"):
            out[str(row.get("name"))] = dict(row, place=str(row.get("post") or ""),
                                             answered=1 if row.get("next_door") else 0)
    for gun in (record.get("guns") or {}).get("edge") or []:
        if gun.get("side") == side and gun.get("corps"):
            out[str(gun["corps"])] = dict(gun, name=str(gun["corps"]), place=_field.NEXT_DOOR,
                                          answered=1 if gun.get("answered") else 0)
    return out


def _gun_places(look: Optional[Dict[str, Any]], side: str) -> Dict[str, str]:
    """{gun corps: the place it has} on one side of a look's field."""
    return {name: str(row.get("place") or "") for name, row in _gun_rows((look or {}).get("field"), side).items()}


def _part_said(share: float) -> str:
    """A share of a gun on the field, in everyday words."""
    return ("as much" if share >= 0.9 else "about three quarters as much" if share >= 0.63
            else "about half as much" if share >= 0.42 else "about a third as much" if share >= 0.29
            else "about a quarter as much" if share >= 0.19 else "about an eighth as much" if share >= 0.09
            else "less than a tenth as much")


def _next_door_rank(rows: Dict[str, Dict[str, Any]], name: str) -> Tuple[List[str], List[str]]:
    """FUN-B6 SHARE (`battle_field.a_further_gun_corps_tells_less`): of a side's
    gun corps firing in from one edge, the largest counts in full and each after
    it `SHARE_STEP` of the one before, in the field's own order (`_edge_guns`:
    most guns, then name). For one gun corps of the card, as the card stands:
    the others next door at its edge that come before it, and those that come
    after it — ([], []) with the seam down."""
    if not _field.a_further_gun_corps_tells_less():
        return [], []
    row = rows.get(name) or {}
    edge = str(row.get("edge") or "own")
    key = (-int(row.get("guns") or 0), str(name))
    at = sorted((-int(other.get("guns") or 0), str(other_name)) for other_name, other in rows.items()
                if other_name != name and str(other.get("place") or "") == _field.NEXT_DOOR
                and str(other.get("edge") or "own") == edge)
    return [k[1] for k in at if k < key], [k[1] for k in at if k > key]


def _guns_on_card(record: Dict[str, Any], mine: str, enemy: str) -> List[Dict[str, Any]]:
    """The card's guns (the user's answer: "I choose on the card"): each of
    the player's gun corps with the place it has as the card is filled in, the
    places it may take, and what each will DO — said before it is pressed
    (golden rule 11), in his own frame. One that answered the call from next
    door may be kept there or brought up behind a part of his line; one that
    stands in the battle's province chooses its part; one that did not answer
    fires from where it stands, and the card says so."""
    side = _field.SIDES.index(mine)
    out: List[Dict[str, Any]] = []
    rows = _gun_rows(record, mine)
    # FUNB6-25 (the walk of the two gun corps, December 7): the rows stand in ONE
    # order at every face of the card — the field's own (most guns, then name:
    # the first is the one that counts in full next door). In the look's order
    # (batteries on the field first, then those next door) a row moved when its
    # own button was pressed, from under the player's hand.
    for name, row in sorted(rows.items(), key=lambda item: (-int(item[1].get("guns") or 0), str(item[0]))):
        who = f"{_shown(name)}'s"
        guns = int(row.get("guns") or 0)
        place = str(row.get("place") or "")
        answered = bool(row.get("answered"))
        next_door = place == _field.NEXT_DOOR
        province = str(row.get("from") or "")
        hour = int(row.get("hour") or 0)
        when = f"in the {_field._ordinal(hour)} hour" if hour else "from the first hour"
        edge = EDGE_WORDS.get(str(row.get("edge") or "own"), EDGE_WORDS["own"])
        # (the review, R1-4: a park of fewer men than one gun's crew is one gun —
        # "Marmont's 1 guns stay" — so the words agree with the count)
        one = guns == 1
        n = "one gun" if one else f"{guns} guns"
        s = "s" if one else ""
        they, them, their = ("It", "it", "its") if one else ("They", "them", "their")
        choices: List[Dict[str, str]] = []
        if answered or next_door:
            stay = (f"stay{s} in {province}" if province
                    else f"stay{s} in {'its' if one else 'their'} own province")
            # FUN-B6 SHARE: a second gun corps of his firing in from the same side
            # counts a quarter of the first, and the button says so — of its own
            # guns, and of each gun corps of his that would fire in behind it there
            # (nothing with the seam down, or with no other gun corps of his next
            # door on that side)
            before, after = _next_door_rank(rows, name)
            as_much = _part_said(_field.EDGE_SHARE * _field.SHARE_STEP ** len(before))
            since = f", since {_shown(before[0])}'s guns already fire in from that side" if before else ""
            behind = "".join(
                f" {_shown(other)}'s guns, firing in from the same side, frighten "
                f"{_part_said(_field.EDGE_SHARE * _field.SHARE_STEP ** (len(before) + 1 + i))} "
                f"as guns on the field." for i, other in enumerate(after))
            choices.append({
                "place": _field.NEXT_DOOR, "label": "From next door",
                "does": (f"{who} {n} {stay} and fire{s} in {edge} from the first hour. "
                         f"{they} only frighten{s} {enemy}'s men — {as_much} as guns on the field{since} — "
                         f"and add{s} no weight to the battle. Nothing can reach {them}: "
                         f"{they.lower()} lose{'s' if one else ''} no men.{behind}")})
        if answered or not next_door:
            comes = f"come{s} onto the field {when} and stand{s}" if hour else f"stand{s}"
            # (the game's own rule for guns that answer a call: they fire and go
            # back — the corps is in its own province again when the battle is done)
            back = f" After the battle the corps is back in {province}." if (answered and province) else ""
            for part in (_field.PARTS if side == 0 else tuple(reversed(_field.PARTS))):
                wing = _field._wing(side, part)
                reach = ((f"in front of {them} and on both wings") if part == "centre"
                         else f"in front of {them} and at the centre, not on the far wing")
                choices.append({
                    "place": part, "label": f"Behind the {wing}",
                    "does": (f"{who} {n} {comes} behind your {wing}. {they} fire{s} over your men at "
                             f"{enemy}'s line {reach}: {they.lower()} kill{s} a little and frighten{s} "
                             f"a lot, and {their} weight counts in the battle. His guns can silence "
                             f"{them}, and his horse can ride {them} down if your line there is driven "
                             f"off.{back}")})
        if next_door:
            whence = f"from {province}" if province else "from the next province"
            says = (f"Fires in {edge} from the first hour, {whence}." if answered else
                    f"Fires in {edge} from the first hour, {whence}. It did not answer the call "
                    f"to this battle, so it cannot be brought up.")
        else:
            wing = _field._wing(side, place) if place in _field.PARTS else "centre"
            says = (f"Comes up {when} and stands behind your {wing}." if hour
                    else f"Stands behind your {wing}.")
        out.append({
            "name": name, "shown": _shown(name), "guns": guns, "place": place,
            "answered": answered, "edge": str(row.get("edge") or ""),
            "from": str(row.get("from") or ""), "hour": hour,
            # (one place alone is no choice; and with the place's seam down the
            # card asks nothing — each gun corps stands where the field puts it)
            "says": says,
            "choices": choices if (len(choices) > 1 and _field.the_guns_place_is_chosen()) else [],
        })
    return out


def _plans(lead: str, stops: List[int], side: int = 0) -> List[Dict[str, str]]:
    """The plan's choices, each with what it will do — in everyday words, in
    the player's own frame (FUN-B4: a defender's left is the field's right);
    the `weight` stays the field's own part name."""
    at = " and ".join(f"the {_field._ordinal(h)}" for h in stops) or "the stops"
    out = [{"weight": "", "mode": "", "label": "No plan",
            "does": (f"The men you hold back wait for your word, at {at} hour. After the last "
                     f"stop {lead} brings in what is left, his own way.")}]
    for part in _field.PARTS:
        where = _field._where(side, part)
        out.append({"weight": part, "mode": "attack", "label": f"Attack {where}",
                    "does": (f"The men you hold back go in {where} from the second hour, a part "
                             f"each hour. A man who goes to the letter presses there.")})
        out.append({"weight": part, "mode": "receive", "label": f"Receive, then strike {where}",
                    "does": (f"Men who go to the letter hold. The men you hold back go in {where} "
                             f"when the enemy there wavers — or sooner, to mend your own line; "
                             f"or late in the day.")})
    return out


def _kinds(offer: List[Dict[str, Any]], commanders: Dict[str, str], side: int = 0) -> List[Dict[str, Any]]:
    """The stop's words as the screen lays them: each word once, with the
    wings it can go to; then the words that need no wing. FUN-B4: each wing is
    named in the player's own frame, and laid left to right as he sees them
    (the `part` sent back stays the field's own name)."""
    out: List[Dict[str, Any]] = []
    for word in _field.WORDS_TO_A_PART:
        rows = [dict(o) for o in offer if o.get("word") == word]
        if not rows:
            continue
        if side == 1:
            rows.reverse()                           # his own left first
        for row in rows:
            part = str(row.get("part") or "")
            who = commanders.get(part, "")
            row["place"] = (_field._wing(side, part).capitalize() if part else "") + (f" — {who}" if who else "")
        ok = any(row.get("ok") for row in rows)
        whys = {str(row.get("why") or "") for row in rows}
        # closed everywhere for ONE reason: that reason; for several: each part's own
        # (FUNB2-35: it said only "It cannot be given now.")
        why = "" if ok else (whys.pop() if len(whys) == 1 else " ".join(
            f"{_field._wing(side, str(row.get('part') or '')).capitalize()}: {row.get('why')}"
            for row in rows if row.get("why")))
        # FUN-B5 (law 14): guns MASSED turn their fire and do not move — the
        # word's own sentence says so (each part's row says whose guns, and what
        # it leaves unanswered: `battle_field._offer`)
        does = MASSING_SAYS if (word == "guns" and any(row.get("mass") for row in rows)) else WORD_SAYS[word]
        if word == "guns" and _corps_bring_guns():
            # every corps brings its own guns: the word is the gun corps' alone — and
            # with none in this battle the button says what it would be for
            massing = any(row.get("mass") for row in rows)
            no_gun_corps = (not massing) and (not ok) and why == _field.NO_GUN_CORPS
            does = (MASSING_SAYS_GUN_CORPS if massing else NO_GUN_CORPS_SAYS if no_gun_corps else does)
        out.append({"word": word, "label": WORD_LABELS[word], "price": int(rows[0].get("price") or 0),
                    "ok": 1 if ok else 0, "why": why,
                    "does": does, "parts": rows})
    for word in ("break_off", "stand", "leave"):
        row = next((dict(o) for o in offer if o.get("word") == word), None)
        if row is not None:
            out.append(dict(row, parts=[]))
    return out


def _held_back(record: Dict[str, Any], mine: str = "attacker") -> str:
    """ "Held back: Lannes (13,500 men), Murat's horse, the Guard." — or "".
    Of the player's own side (FUN-B4: the defender's too)."""
    timeline = record.get("timeline") or []
    blocks = record.get("blocks") or {}
    # as the field stands at the stop — after the words already given there
    now = ((((record.get("hand") or {}).get("now") or {}).get("blocks"))
           or (timeline[-1].get("blocks") if timeline else None) or {})
    corps = {str(row.get("name")): row for row in
             ((record.get("sides") or {}).get(mine) or {}).get("corps") or []}
    men: Dict[str, int] = {}
    for block_id, block in blocks.items():
        if block.get("side") != mine:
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


def _hide_what_has_not_come(record: Dict[str, Any], theirs: str = "defender") -> None:
    """FUN-B3 (the fog law, at a STOP): an enemy corps that has not yet come
    onto the field is not in what the game sends — no row, no block, in no
    hour's frame. The look ahead fights on the whole world and its record
    names every corps that WILL come, with its men and its hour; the player
    is told of an enemy corps when it stands on the field, and not before.
    (FUN-B2's stop sent a late enemy corps' row with its men and "late: 6".)
    FUN-B4: the enemy is the ATTACKER when the player defends."""
    blocks = record.get("blocks") or {}
    timeline = record.get("timeline") or []
    hand = record.get("hand") if isinstance(record.get("hand"), dict) else {}
    now = (hand.get("now") or {}).get("blocks") or (timeline[-1].get("blocks") if timeline else {}) or {}
    unseen = {block_id for block_id, block in blocks.items()
              if block.get("side") == theirs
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
    side = dict(sides.get(theirs) or {})
    side["corps"] = [row for row in side.get("corps") or []
                     if not row.get("blocks") or any(i not in unseen for i in row["blocks"])]
    record["sides"] = dict(sides, **{theirs: side})


def _still_to_come(record: Dict[str, Any], mine: str = "attacker") -> List[str]:
    """ "Murat's horse, from your right in the fifth hour" — our own corps
    still on the road at a stop, soonest first (the field's `coming`)."""
    hand = record.get("hand") if isinstance(record.get("hand"), dict) else {}
    rows = {str(row.get("name")): row for row in
            ((record.get("sides") or {}).get(mine) or {}).get("corps") or []}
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
    # FUN-B4: the player's own side (a defender's too), and — for a battle that
    # came in the turn — the names read off the board KEPT at its door (the live
    # board is still the board from before the turn)
    mine = str(rec.get("side") or "attacker")
    theirs = "defender" if mine == "attacker" else "attacker"
    side_index = _field.SIDES.index(mine)
    if rec.get("in_turn") and rec.get("kept") is not None:
        world = rec["kept"]
    lead_name = str(rec.get("lead") or rec["marshal"])
    lead = world.get_marshal(lead_name)
    sides = record.get("sides") or {}
    foe_name = str((sides.get(theirs) or {}).get("lead") or "")
    foe = world.get_marshal(foe_name) if foe_name else None
    if at_card:
        # the card names the enemy the ORDER named — never a commander the look
        # ahead found leading the defence (FUNB2-31); a defender's card names
        # the man who falls on him
        named_name = rec["target"] if mine == "attacker" else rec["marshal"]
        named = world.get_marshal(named_name) if isinstance(named_name, str) else None
        if named is not None:
            foe_name, foe = str(named.name), named
    # FUN-B6 (December 7 — the sibling sweep of SCREEN): an attack named at a gun
    # corps falls on the line in front of it (FUN-B5 COVER), and one named at a
    # man who fell back today on the corps that covers his retreat — the battle's
    # own reading (`combat_executor.why_another_stands`). The card still names the
    # order's enemy (FUNB2-31); it says first who will stand and why, in the
    # battle's own words, and speaks of HIS line and men — where the player sees
    # him (the one sighting rule, `intel_surfaces.in_sight`).
    facing, cover_said = foe_name, ""
    if at_card and mine == "attacker" and foe is not None:
        from backend.commands.combat_executor import why_another_stands
        from backend.game_logic.intel_surfaces import in_sight
        stands, why = why_another_stands(world, foe)
        if why and in_sight(world, str(getattr(world, "player_nation", "") or ""), stands):
            facing = str(stands.name)
            cover_said = (f"{_shown(foe_name)}'s guns stand behind {_shown(facing)}'s line: the attack "
                          f"falls on {_shown(facing)}." if why == "guns" else
                          f"{_shown(facing)} steps forward to cover {_shown(foe_name)}'s retreat: the "
                          f"attack falls on {_shown(facing)}.")
    region = str(tableau.get("region") or look.get("region") or "")
    name = str(tableau.get("battle_name") or "") or f"The battle at {_shown(region)}"
    corps: List[Dict[str, Any]] = []
    joining = []
    for row in (sides.get(mine) or {}).get("corps") or []:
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
        marching = any(other.get("road") for other in (sides.get(mine) or {}).get("corps") or [])
        road = str(row.get("road") or "")
        closed = _closed_by_the_road(row, marching, _shown(facing))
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
            # FUN-B5 (law 14): a battery holds no place in the line — its place is
            # the card's guns item (`guns`, below), never one of the seats
            "battery": bool(row.get("battery")),
            # ... and every corps' own guns (0 for a gun corps — its guns are the
            # card's guns item — and with that seam down)
            "own_guns": int(row.get("own_guns") or 0),
            "blocks": len(row.get("blocks") or []),
            "note": " ".join(notes),
            # FUN-B3 (law 12): the road he comes by and his hour; the province he
            # marched from (ours alone ever carry one); his whole corps where only
            # a part of it fights; why the card's other places are closed to him
            "road": road, "hour": int(row.get("hour") or 0), "from": str(row.get("from") or ""),
            "whole": int(row.get("whole") or 0), "closed": closed,
            "road_says": _road_note(row, _shown(facing)) if road else "",
            "gift_says": (f"{gift.get('name')}: {gift.get('says')}" if gift.get("says") else ""),
            "title": str(row.get("title") or ""),
        })
    warnings: List[str] = [cover_said] if cover_said else []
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
        # FUN-B4: when the player defends, the enemy is the ATTACKER.
        record["blocks"] = {block_id: block for block_id, block in (record.get("blocks") or {}).items()
                            if block.get("side") != theirs}
        record["sides"] = dict(sides, **{theirs: {"corps": [], "lead": ""}})
        record["timeline"] = []
        record["why"] = ""
        if isinstance(record.get("guns"), dict):
            # FUN-B5: ...nor of his guns next door (they are seen when they fire),
            # nor of the guns his corps bring (`line`: his own figure is struck)
            ours = _field.SIDES.index(mine)
            line = {str(part): [int(guns[side]) if side == ours else 0 for side in (0, 1)]
                    for part, guns in (record["guns"].get("line") or {}).items()
                    if isinstance(guns, (list, tuple)) and len(guns) == 2}
            record["guns"] = {"edge": [gun for gun in record["guns"].get("edge") or []
                                       if gun.get("side") != theirs], "told": []}
            if line:
                record["guns"]["line"] = line
    else:
        _hide_what_has_not_come(record, theirs)
        # (the review) the day is not over: nothing says yet how it went — the look
        # ahead's line would name a winner off a battle half fought — and an enemy
        # corps' whole strength is the end screen's figure, not a stop's
        record["why"] = ""
        for row in ((record.get("sides") or {}).get(theirs) or {}).get("corps") or []:
            row.pop("whole", None)
    # his points left are his own until the day is over (the last reply's record
    # tells them, as every fought battle's does)
    if isinstance(hand.get("points"), dict):
        hand["points"].pop(theirs, None)
    points = (hand.get("points") or {}).get(mine) or [0, 0]
    lead_shown = _shown(lead_name)
    nations = {mine: str(getattr(lead, "nation", "") or ""), theirs: str(getattr(foe, "nation", "") or "")}
    out: Dict[str, Any] = {
        "state": "card" if at_card else "stop",
        "battle_name": name,
        "region": region, "turn": int(rec.get("turn") or 0),
        "attacker_nation": nations["attacker"],
        "defender_nation": nations["defender"],
        # FUN-B4: which side is his (the window lays his own line at the foot),
        # the battle's name on every answer, and whether it came in the turn
        "player_side": mine,
        "battle_id": str(rec.get("battle_id") or ""),
        "in_turn": bool(rec.get("in_turn")),
        "lead": lead_name, "lead_shown": lead_shown,
        "enemy": foe_name, "enemy_shown": _shown(foe_name),
        "points": [int(points[0]), int(points[1])],
        "stops": [int(h) for h in hand.get("stops") or []],
        "corps": corps,
        "plan": {"weight": str((rec.get("card") or {}).get("weight") or ""),
                 "mode": str((rec.get("card") or {}).get("mode") or "")},
        "warnings": warnings,
        "can_cancel": bool(at_card and not rec.get("committed") and not rec.get("in_turn")),
        "record": record,
    }
    if at_card:
        out["plans"] = _plans(lead_shown, out["stops"], side_index)
        # FUN-B5 (law 14): his own gun corps, the place each has and may take
        out["guns"] = _guns_on_card(record, mine, _shown(facing))
        # (FUN-B4: one line under the field, as FUN-B2's card says it — on a small
        # window a second line took the card's rows' room, and the panel then grew
        # at the first stop; that the card is filled in as the marshal would have
        # it is the panel's and its Leave button's to say)
        # (rule 4's readers, November 30: "the card never says outright that I am the
        # defender" — it says so now; and in the game's own words, not a courtier's)
        if rec.get("in_turn") and mine == "defender":
            out["message"] = (f"{_shown(foe_name)} falls on {lead_shown} at {_shown(region)}. "
                              f"You defend: set your order of battle, then fight.")
        elif rec.get("in_turn"):
            out["message"] = (f"{lead_shown} attacks {_shown(foe_name)} at {_shown(region)}. "
                              f"Set your order of battle, then fight.")
        else:
            out["message"] = (f"A pitched battle. Set your order of battle, Sire — it is filled in as "
                              f"{lead_shown} would have it — then fight.")
    else:
        hour = int(look.get("halted") or 0)
        timeline = record.get("timeline") or []
        wings = ((timeline[-1].get("wings") if timeline else None) or {}).get(mine) or {}
        commanders = {part: _shown(row[0]) for part, row in wings.items()
                      if isinstance(row, (list, tuple)) and row}
        offer = list(hand.get("offer") or [])
        index = int(rec.get("stop") or 0)
        out["stop"] = index
        out["hour"] = hour
        # the round this stop closes: the hours after `from_hour`, up to `hour`
        out["from_hour"] = int(out["stops"][index - 2]) if 2 <= index <= len(out["stops"]) + 1 else 0
        out["offer"] = offer
        out["kinds"] = _kinds(offer, commanders, side_index)
        out["held"] = _held_back(record, mine)
        # FUN-B3: our own corps still on the road, soonest first
        out["coming"] = _still_to_come(record, mine)
        out["coming_line"] = ("Still to come: " + "; ".join(out["coming"]) + ".") if out["coming"] else ""
        # the words he has given at THIS stop so far (it waits until he goes on)
        out["given"] = [line for line in (
            _field._word_line(word, side_index, lead_shown, _shown(word.get("corps")), _shown(foe_name))
            for word in hand.get("said") or []
            if word.get("side") == mine and word.get("yours")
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
    mine = str(rec.get("side") or "attacker")                  # FUN-B4: a defender's corps too
    rows = {str(row.get("name")): row for row in
            ((((rec.get("look") or {}).get("field") or {}).get("sides") or {}).get(mine) or {})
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
        if row.get("battery"):
            continue                                 # FUN-B5: a battery holds no place in the line
        seats[str(name)] = str(seat)
    weight = str(card.get("weight") or "")
    mode = str(card.get("mode") or "")
    if weight not in _field.PARTS:
        weight, mode = "", ""
    elif mode not in ("attack", "receive"):
        mode = "attack"
    out = {"seats": seats, "weight": weight, "mode": mode}
    # FUN-B5 (law 14): the guns' places — his own gun corps of this battle alone;
    # a part of his line for a battery, or for one that answered the call from
    # next door; "next door" only for one that answered the call
    guns: Dict[str, str] = {}
    known = _gun_rows((rec.get("look") or {}).get("field"), mine)
    for name, place in (card.get("guns") or {}).items() if isinstance(card.get("guns"), dict) else ():
        row = known.get(str(name))
        if row is None or str(place) not in GUN_PLACES:
            continue
        if not row.get("answered") and (str(place) == _field.NEXT_DOOR) != (row.get("place") == _field.NEXT_DOOR):
            continue                                 # it did not answer the call: it stays where it is
        guns[str(name)] = str(place)
    if guns:
        out["guns"] = guns
    return out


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
    # FUN-B4: an answer that names another battle (a double press, a retry that
    # outlived its battle) is refused with the card that waits — never given to it
    named = str((body or {}).get("battle_id") or "")
    if named and named != str(rec.get("battle_id") or ""):
        return {"refused": OTHER_BATTLE}
    lead = _shown(rec.get("lead") or rec["marshal"])
    if action == "cancel" and rec.get("in_turn"):
        return {"refused": (NO_CALLING_OFF if rec.get("side") == "defender"
                            else NO_CALLING_OFF_OURS).format(lead=lead)}
    if action == "cancel":
        if rec.get("fought") or rec.get("committed"):
            return {"refused": ("The battle is joined: it cannot be called off now." if rec.get("fought")
                                else f"{lead} has his order already: fight it, or leave it to him.")}
        clear(world)
        return {"cancelled": f"The attack is called off, Sire. {lead} stands where he was; nothing was spent."}
    if action == "look":
        if rec.get("fought"):
            return {"refused": "The battle is joined: the order of battle stands."}
        # (FUN-B4, the check of the review's fixes: a look that sends no card — the
        # client asking what stands after a lost reply — keeps the card he laid;
        # only a card sent replaces it, as for "fight" and "leave")
        if isinstance((body or {}).get("card"), dict):
            rec["card"] = _clean_card(rec, body.get("card"))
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
        # allowed to act meanwhile): let the order run as an order — and a
        # battle of the turn goes to its marshal, and the turn goes on (FUN-B4)
        if rec.get("in_turn"):
            return _file(world, rec, look, hand=None)
        return {"run": dict(rec["command"], _hand=dict(_hand_of(rec), final=True))}
    hand = (look["field"] or {}).get("hand") or {}
    if not rec.get("fought"):
        return {"block": _block(world, rec, look)}
    halted = int(look.get("halted") or 0)
    if halted and halted in (hand.get("stops") or []):
        rec["stop"] = list(hand["stops"]).index(halted) + 1
        rec["shown"] = len((look["field"] or {}).get("timeline") or [])
        return {"block": _block(world, rec, look)}
    if rec.get("in_turn"):
        # FUN-B4: his last word is given — the hand is filed under its door, and
        # the turn goes on (`main.post_battle_hand` presses End Turn again)
        untouched = rec.get("leave") == 1 and _card_is_untouched(rec)
        return _file(world, rec, look, hand=None if untouched else dict(_hand_of(rec), final=True))
    return {"run": dict(rec["command"], _hand=dict(_hand_of(rec), final=True))}


# ═══════════════════════════════════════════════════════════════════════
# Row FUN, Session FUN-B4: the hand on the defence — the turn's road
# ═══════════════════════════════════════════════════════════════════════

def _timeline_sig(record: Optional[Dict[str, Any]]) -> str:
    """A battle's hours as fought — to tell the battle shown from the battle applied."""
    import hashlib
    import json
    timeline = (record or {}).get("timeline") if isinstance(record, dict) else None
    text = json.dumps(timeline or [], sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _seats_of(look: Optional[Dict[str, Any]], side: str) -> Dict[str, str]:
    """{corps: the place it stands in at dawn} on one side of a look's field."""
    record = (look or {}).get("field") or {}
    return {str(row.get("name")): str(row.get("seat") or "")
            for row in ((record.get("sides") or {}).get(side) or {}).get("corps") or []}


def _card_is_untouched(rec: Dict[str, Any]) -> bool:
    """Is the card as it was filled in — every corps in the place the MARSHAL
    gave it (the door's first look, `rec["dawn"]`), and no plan? Then "Leave it
    to <marshal>" is his own day, and no hand at all is filed (the turn is the
    turn with the seam down). (The review, FUNB4: read off the LAST look, the
    card was compared with itself — a card whose places he changed and then
    left to the marshal filed no hand, and his order of battle was lost.)"""
    card = rec.get("card") or {}
    if card.get("weight"):
        return False
    dawn = rec.get("dawn") if isinstance(rec.get("dawn"), dict) else {}
    if not all(dawn.get(str(name)) == str(seat) for name, seat in (card.get("seats") or {}).items()):
        return False
    # FUN-B5: ...and every gun corps where the marshal put it (the door's first look)
    dawn_guns = rec.get("dawn_guns") if isinstance(rec.get("dawn_guns"), dict) else {}
    return all(dawn_guns.get(str(name)) == str(place) for name, place in (card.get("guns") or {}).items())


def _file(world, rec: Dict[str, Any], look: Dict[str, Any], hand: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """File the hand of a battle that came in the turn under its door (or no
    hand: the marshal's day), with the battle's identity and the hours its last
    look fought — and let the battle go. The caller presses End Turn again."""
    record = getattr(world, "_turn_hands", None)
    if not isinstance(record, dict):
        record = {"turn": int(getattr(world, "current_turn", 0) or 0), "hands": {}}
        world._turn_hands = record
    record["hands"][int(rec["ordinal"])] = {
        "hand": hand, "identity": rec.get("identity"), "battle_id": str(rec.get("battle_id") or ""),
        "timeline": _timeline_sig(look.get("field")), "side": rec.get("side"),
    }
    record["last_filed"] = int(rec["ordinal"])
    clear(world)
    return {"turn": True, "battle_id": str(rec.get("battle_id") or "")}


def _door_side(marshal, target, world) -> str:
    """The side the player's nation leads at this door — "attacker" (his
    marshal attacks), "defender" (an enemy falls on a corps of his) — or ""."""
    player = getattr(world, "player_nation", None)
    if not player:
        return ""
    if getattr(marshal, "nation", None) == player:
        return "attacker"
    foe = world.get_marshal(target) if isinstance(target, str) else target
    if foe is not None and getattr(foe, "nation", None) == player:
        return "defender"
    if isinstance(target, str) and target in (getattr(world, "regions", None) or {}):
        if any(getattr(m, "nation", None) == player for m in world.get_marshals_in_region(target)):
            return "defender"                        # an attack on a province where his corps stand
    return ""


def _door_identity(marshal, target, world, side: str) -> List[Any]:
    """What names a battle at its door: who attacks, whom, which side is his,
    the turn, and how many battles the turn has fought before it."""
    battles = getattr(world, "battles_this_turn", None)
    return [str(getattr(marshal, "name", "") or ""),
            target if isinstance(target, str) else str(getattr(target, "name", target) or ""),
            side, int(getattr(world, "current_turn", 0) or 0),
            len(battles) if isinstance(battles, (list, dict)) else 0]


def at_the_door(combat, marshal, target, world, game_state, skip_reckless_popup, command):
    """The turn's door (the `_execute_attack` wrapper, after FUN-B2's hook).

    Inside a turn (`through_the_turn`), every OUTERMOST attack is a door,
    counted in the order the turn fights them. Returns the door to fight this
    attack under — `_DOOR`'s value: its filed hand, if any — or None (outside a
    turn, inside a look, an attack inside a door's own attack).

    In the turn fought AHEAD, at a door where the player's nation leads a side
    and no hand is filed, a look asks the field: where it keeps a hand for him
    (a key battle), the board, the dice and the process state at the door are
    kept and the turn STOPS (`_TheTurnHalts`, raised only where the world is the
    look ahead's own copy). The real turn never stops: a key battle it finds no
    hand for is the marshal's day, and the log says so."""
    turn = _TURN.get()
    if turn is None or _NESTED.get() or _DOOR.get() is not None or world is None:
        return None
    if world is not turn.get("world"):
        return None
    turn["doors"] = int(turn.get("doors") or 0) + 1
    ordinal = turn["doors"]
    door: Dict[str, Any] = {"hand": None, "catch": None, "side": "", "used": False, "ordinal": ordinal}
    try:
        side = _door_side(marshal, target, world)
        if not side:
            return door
        door["side"] = side
        identity = _door_identity(marshal, target, world, side)
        filed = (turn.get("hands") or {}).get(ordinal)
        if filed is not None:
            if filed.get("identity") == identity:
                door["hand"], door["filed"] = filed.get("hand"), filed
            else:
                # (the review: only the log said so — the reply's `hand_mismatch`
                # stayed silent, and rule 2's instrument with it)
                turn["mismatch"] = True
                report(RuntimeError(f"door {ordinal}: {identity} is not {filed.get('identity')}"),
                       "battle_hand.at_the_door: a filed hand does not fit its door")
            return door
        if not turn.get("ahead"):
            return door                              # the real turn never stops
        rec = _door_record(combat, marshal, target, world, game_state, skip_reckless_popup,
                           command, side, ordinal, identity)
        look = _run(combat, world, game_state, rec, _hand_of(rec))
        if _asks(look["field"]) != side:
            return door
        rec["kept"] = _twin(world)                   # the board as it stands at the door
        rec["look"] = look
        rec["dawn"] = _seats_of(look, side)          # the places the marshal gives (the card untouched)
        rec["dawn_guns"] = _gun_places(look, side)   # FUN-B5: ...and where he puts his guns
        rec["lead"] = str((((look["field"] or {}).get("sides") or {}).get(side) or {}).get("lead")
                          or rec["lead"])
    except Exception as exc:                         # a door must never break the turn
        report(exc, "battle_hand.at_the_door")
        return door
    raise _TheTurnHalts(rec)


def _door_record(combat, marshal, target, world, game_state, skip_reckless_popup, command,
                 side: str, ordinal: int, identity: List[Any]) -> Dict[str, Any]:
    """The waiting battle's record for a door of the turn (FUN-B2's shape, plus
    the kept door: its combat object, its own order, its process state)."""
    executor = getattr(combat, "_executor", None)
    turn_no = int(getattr(world, "current_turn", 0) or 0)
    return {
        "in_turn": True, "ordinal": int(ordinal), "identity": identity, "side": side,
        "battle_id": f"turn-{turn_no}-{int(ordinal)}",
        "marshal": str(marshal.name),
        "target": target if isinstance(target, str) else str(getattr(target, "name", target) or ""),
        "lead": str(marshal.name) if side == "attacker" else (
            target if isinstance(target, str) else str(getattr(target, "name", "") or "")),
        "skip_reckless_popup": bool(skip_reckless_popup),
        "command": copy.deepcopy(command), "dice": random.getstate(),
        "process": _hold_process(executor), "combat": combat, "kept": world,
        "game_state": {key: value for key, value in (game_state or {}).items() if key != "world"},
        "turn": turn_no,
        "card": {}, "words": [], "fought": False, "leave": 0, "stop": 0,
        # the enemy is upon him, or his marshal has gone in: no calling it off
        "committed": True,
    }


def enter_door(door: Dict[str, Any]):
    return _DOOR.set(door)


def leave_door(token, door: Dict[str, Any], result) -> None:
    """The door's attack is done: the side channel is closed, and a battle
    fought with a filed hand is kept for the reply (the window plays the last
    one to its end, and none is shown twice)."""
    _DOOR.reset(token)
    turn = _TURN.get()
    if turn is None or not door.get("filed") or not isinstance(result, dict):
        return
    tableau = result.get("battle_diorama")
    if isinstance(tableau, dict) and isinstance(tableau.get("battlefield"), dict):
        turn.setdefault("fought", {})[int(door["ordinal"])] = tableau


def the_turn_may_wait(world) -> bool:
    """May this End Turn stop for a battle? The seam, the hand, a played
    campaign whose field fights; not inside a look or another turn, not over a
    war that is over, a close that failed, a battle that already waits, a
    question that blocks the turn, or an old save's open day."""
    if world is None or not _field.the_hand_reaches_the_turn() or not _field.the_hand_is_given():
        return False
    if _TURN.get() is not None or _LOOKING.get() or _NESTED.get():
        return False
    if getattr(world, "game_over", False) or getattr(world, "_advance_failed", False) or waits(world):
        return False
    if not _field.fights(world):
        return False
    try:
        if world.dialogue_manager.is_hard_stop():
            return False
        from backend.game_logic import battle_day, game_end
        if game_end.terminal_ending(world) is not None or battle_day.open_days(world):
            return False
    except Exception as exc:
        report(exc, "battle_hand.the_turn_may_wait")
        return False
    return True


def _turn_record(world, meta, command) -> Dict[str, Any]:
    """The turn's own record beside the world (in memory only): the hands
    filed so far, the End Turn order as it was pressed, and the process state
    as it stood at the turn's FIRST press — every turn fought ahead, and the
    real one, start from it."""
    record = getattr(world, "_turn_hands", None)
    turn_no = int(getattr(world, "current_turn", 0) or 0)
    if isinstance(record, dict) and record.get("turn") == turn_no and record.get("process"):
        return record
    same_turn = isinstance(record, dict) and record.get("turn") == turn_no
    record = {"turn": turn_no, "hands": dict(record.get("hands") or {}) if same_turn else {},
              "last_filed": record.get("last_filed") if same_turn else None,
              "command": copy.deepcopy(command) if isinstance(command, dict) else {"action": "end_turn"},
              "process": _hold_process(getattr(meta, "_executor", None))}
    world._turn_hands = record
    return record


def keep_reply(world, battle_id: str, response: Dict[str, Any]) -> None:
    """The turn's reply, kept for its last answer's battle: a client whose
    reply was lost on the way and sends that answer again is given it again."""
    if world is not None and battle_id and isinstance(response, dict):
        world._turn_reply_kept = {"battle_id": str(battle_id), "response": response}


def kept_reply(world, battle_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """The kept reply of the battle `battle_id`'s last word — the turn's, or
    (a turn of two such battles) the next battle's card, given again only while
    that battle still waits at its card."""
    kept = getattr(world, "_turn_reply_kept", None) if world is not None else None
    if not battle_id or not isinstance(kept, dict) or kept.get("battle_id") != str(battle_id):
        return None
    response = kept.get("response")
    if waits(world):
        card = (response or {}).get(RESULT_KEY) if isinstance(response, dict) else None
        now = pending(world) or {}
        if not isinstance(card, dict) or str(card.get("battle_id") or "") != str(now.get("battle_id") or "") \
                or now.get("fought"):
            return None
    return response


def _look_ahead(body, meta, command, game_state, world, record):
    """Fight the whole turn AHEAD on a copy of the board, every filed hand at
    its door, from the turn's own start; put back everything it moved outside
    the board. Returns (the waiting battle's record or None, the turn fought)."""
    from backend.game_logic.campaign_variance import serve_campaign
    from backend.utils.quiet import quiet
    executor = getattr(meta, "_executor", None)
    held, tally = _hold_process(executor), _hold_tally()
    turn: Dict[str, Any] = {"ahead": True, "world": None, "hands": record["hands"], "doors": 0, "fought": {}}
    halted = None
    try:
        twin = _twin(world)
        serve_campaign(twin)
        turn["world"] = twin
    except Exception as exc:
        report(exc, "battle_hand._look_ahead: the copy of the world")
        return None, turn
    tokens = (_TURN.set(turn), _LOOKING.set(True))
    _put_back_process(record["process"], executor)
    try:
        with quiet():
            body(meta, copy.deepcopy(command), dict(game_state or {}, world=twin))
    except _TheTurnHalts as stop:
        halted = stop.rec
    except Exception as exc:                          # the turn fought ahead failed: no card
        _put_back_tally(tally)                        # the look's own lines are not the game's,
        report(exc, "battle_hand._look_ahead: the turn fought ahead")
        tally = _hold_tally()                         # but its failure is, and stays told
    finally:
        _LOOKING.reset(tokens[1])
        _TURN.reset(tokens[0])
        _put_back_process(held, executor)
        _put_back_tally(tally)
    return halted, turn


def _check_shown(record, turn, ordinal) -> None:
    """Is the battle this pass fought at door `ordinal` the one the player was
    shown last (its hours)? If not: `turn["mismatch"]` and the log's line."""
    tableau = (turn.get("fought") or {}).get(int(ordinal))
    filed = (record.get("hands") or {}).get(int(ordinal)) or {}
    if tableau is not None and filed.get("timeline") and filed.get("hand") is not None:
        if _timeline_sig(tableau.get("battlefield")) != filed["timeline"]:
            turn["mismatch"] = True
            report(RuntimeError(f"door {ordinal}: the battle applied is not the battle shown"),
                   "battle_hand: the battle shown and the battle applied differ")


def _the_battle_just_given(record, turn) -> Optional[Dict[str, Any]]:
    """The battle whose last word was the last given, as this pass fought it —
    and the log's line if it is not the battle the player last watched."""
    last = record.get("last_filed")
    if last is None:
        return None
    _check_shown(record, turn, last)
    return (turn.get("fought") or {}).get(int(last))


def through_the_turn(body, meta, command, game_state) -> Dict[str, Any]:
    """End Turn (`MetaExecutor._execute_end_turn`, wrapped). With the seam up
    in a played campaign: the turn is fought ahead; where it stops at a key
    battle the player's marshal leads, the battle waits and its card is the
    reply (nothing of the turn has happened); else the REAL turn runs once,
    every filed hand laid at its door. Otherwise the turn runs as it always did."""
    world = (game_state or {}).get("world") if isinstance(game_state, dict) else None
    if not the_turn_may_wait(world):
        return body(meta, command, game_state)
    record = _turn_record(world, meta, command)
    halted, ahead = _look_ahead(body, meta, command, game_state, world, record)
    done = _the_battle_just_given(record, ahead)
    if halted is not None:
        world._pending_battle = halted
        block = _block(world, halted, halted["look"])
        reply: Dict[str, Any] = {"success": True, "requires_input": True, "no_action_cost": True,
                                 RESULT_KEY: block, "message": block["message"]}
        if done is not None:
            reply["battle_hand_done"] = done           # the battle just given: played to its end first
        if ahead.get("mismatch"):
            reply["hand_mismatch"] = True
        return reply
    executor = getattr(meta, "_executor", None)
    _put_back_process(record["process"], executor)  # the turn's own start, as at its first press
    turn: Dict[str, Any] = {"ahead": False, "world": world, "hands": record["hands"], "doors": 0, "fought": {}}
    token = _TURN.set(turn)
    try:
        result = body(meta, command, game_state)
    finally:
        _TURN.reset(token)
        world._turn_hands = None
    for ordinal in sorted(record.get("hands") or {}):
        # every battle he fought by hand, not the last alone — and one that found
        # no door in the real turn is said too (the review)
        _check_shown(record, turn, ordinal)
        if (record["hands"][ordinal] or {}).get("hand") is not None and int(ordinal) not in turn["fought"]:
            turn["mismatch"] = True
            report(RuntimeError(f"door {ordinal}: the battle fought by hand found no door in the real turn"),
                   "battle_hand: a battle fought by hand found no door in the real turn")
    if isinstance(result, dict) and turn["fought"]:
        result["hand_battles"] = [turn["fought"][key] for key in sorted(turn["fought"])]
        last = record.get("last_filed")
        if last is not None and turn["fought"].get(int(last)) is not None:
            result["battle_hand_done"] = turn["fought"][int(last)]
    if isinstance(result, dict) and (turn.get("mismatch") or ahead.get("mismatch")):
        result["hand_mismatch"] = True               # the log has the line; a test reads this
    return result
