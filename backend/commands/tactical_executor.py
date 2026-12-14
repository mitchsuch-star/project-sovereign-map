"""
Tactical Executor — Tactical state actions (R13A)

Extracted from executor.py: _execute_defend, _execute_wait, _execute_drill,
_execute_fortify, _auto_break_square, _execute_unfortify, _get_stance_change_cost,
_execute_stance_change, _execute_restrain.
"""
from typing import Dict
from backend.models.marshal import Stance
from backend.display_names import action_display_name as _action_display_name
from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend.display_names import (STRATEGIC_ORDER_DISPLAY,
                                   get_strategic_display,
                                   humanize_entity_name)


from backend.commands.strategic import clear_order_bound_interrupt  # NPC-2
from backend.errors import report


# CQ-22 (Score Finish Step 3 / SR-7a, October 2, 2026 — §6 row 5 ruled the
# direction): ONE STANCE RULE FOR DRILL ON EVERY ROAD. The stance gate lived
# only in the player's pre-objection battery; the executor — the AI's road,
# and the player's strategic/autonomous executions that skip the battery —
# never had it, so the AI drilled in AGGRESSIVE stance while the player could
# not (CN-4 measured it and left it, because flipping it moved the series).
# Now `_execute_drill` reads the gate, and the AI's two drill rungs (P6's
# shock drill, P4.9's heal) ask the same predicate before ordering one, so
# the AI never orders a drill the executor refuses. False = the asymmetry,
# byte for byte (the flip arm of tools/_step3_series_arms.py).
ONE_STANCE_RULE_FOR_DRILL = True


def _aggressive_stance_refusal(marshal, verb: str):
    """The stance gate the player's road has always applied to drill and
    fortify BEFORE the executor ran (the pre-objection battery), in its own
    words — now the first gate of both predicates, so the chip, the typed
    road and the executor say one thing."""
    if getattr(marshal, 'stance', Stance.NEUTRAL) == Stance.AGGRESSIVE:
        return (f"{marshal.name} cannot {verb} while in AGGRESSIVE stance. "
                f"The troops are ready to attack, not dig trenches!",
                "aggressive stance — change stance first")
    return None


def drill_refusal(world, marshal, *, stance_gate: bool = True):
    """CN-4: why `<marshal>, drill` would be refused — `(sentence, short)`,
    or `("", "")` when the drill would begin. ONE predicate for the three
    readers that used to keep their own copies: the pre-objection battery
    (the player's road), `_execute_drill`, and the payload, which ships
    `short` so the Drill chips (the region panel, the Generals screen) dim
    with the reason instead of offering an order that is refused. The gates
    run in the order the player's road has always met them: stance, then
    the executor's own.

    ⚠ `stance_gate=False` is the EXECUTOR's call, deliberately. The stance
    gate lived only in the player's pre-objection battery; the executor —
    the AI's road, and the player's strategic/autonomous executions that
    skip the battery — never had it. Giving it to the executor moved
    BASELINE_SERIES (measured, CN-4), so this UX slice leaves that road's
    behaviour exactly as it was and files the asymmetry (BUG_FIXES CQ-22).

    Measured before: `Murat, drill` and `Bernadotte, drill` were enabled
    chips that answered "cannot drill with enemy forces nearby"; every
    fortified marshal's Drill chip answered "fortified and cannot drill".
    PURE — the square break the executor performs first is not a gate.
    Fog-safe: a player marshal's neighbours are read through
    `get_visible_enemies`, exactly as the executor read them."""
    name = marshal.name
    stance = _aggressive_stance_refusal(marshal, "drill") if stance_gate else None
    if stance:
        return stance
    if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
        return (f"{name} is already engaged in drill exercises.",
                "already drilling")
    if getattr(marshal, 'fortified', False):
        return (f"{name} is fortified and cannot drill. Abandon fortification first.",
                "fortified — unfortify first")
    if getattr(marshal, 'retreating', False):
        return (f"{name} is recovering from retreat and cannot drill yet.",
                "recovering from retreat")
    # Enemies at the current location — nation-aware, so enemies drill too.
    enemy_here = world.get_enemy_at_location_for_nation(marshal.location, marshal.nation)
    if enemy_here and enemy_here.strength > 0:
        shown = humanize_entity_name(enemy_here.name)
        # SRX-16 (the session exit of September 28, 2026): the printed name.
        return (f"{name} cannot drill with enemy forces ({humanize_entity_name(enemy_here.name)}) "
                f"present at {marshal.location}!",
                f"{shown} stands here")
    # Enemies in adjacent regions — fog-filtered for the player (P2-2).
    current_region = world.get_region(marshal.location)
    if current_region:
        is_player = marshal.nation == world.player_nation
        enemies = (world.get_visible_enemies(marshal.nation) if is_player
                   else world.get_enemies_of_nation(marshal.nation))
        for adj_name in current_region.adjacent_regions:
            for enemy in enemies:
                if enemy.location == adj_name and enemy.strength > 0:
                    # SRX-16: the laws arm (turn 8) printed "ArchdukeCharles is
                    # at Rhineland" — the long form read the key.
                    return (f"{name} cannot drill with enemy forces nearby! "
                            f"{humanize_entity_name(enemy.name)} is at {adj_name}, "
                            f"just one region away.",
                            f"{humanize_entity_name(enemy.name)} is at {adj_name}, "
                            f"one region away")
    return "", ""


def fortify_refusal(world, marshal):
    """CN-4: why `<marshal>, fortify` would be refused — `(sentence, short)`,
    or `("", "")` when the works would begin (the AP a neutral stance costs
    is a resource, not a gate on the order, and is left to the executor).
    ONE predicate for the pre-objection battery, `_execute_fortify` and the
    payload, in the order the player's road has always met the gates:
    stance, engagement, then the executor's own. Measured before: a marshal
    standing with an enemy (Ney and Davout beside Archduke Charles) had an
    enabled Fortify chip that answered "cannot fortify while engaged with
    enemy forces", and the aggressive-stance refusal existed twice, in two
    wordings, one per road. PURE."""
    name = marshal.name
    stance = _aggressive_stance_refusal(marshal, "fortify")
    if stance:
        return stance
    # Engaged: an enemy at war stands on the same ground.
    enemies_in_region = [
        m for m in world.marshals.values()
        if m.location == marshal.location
        and m.nation != marshal.nation
        and m.strength > 0
        and world.is_at_war(marshal.nation, m.nation)
    ]
    if enemies_in_region:
        # The session exit of September 28, 2026 (its residue, SRX-16): the
        # long refusal printed the roster KEYS ("Enemy present:
        # ArchdukeCharles, ArchdukeJohn") while its own short form below
        # already read the printed name; both read it now.
        enemy_names = [humanize_entity_name(e.name) for e in enemies_in_region]
        return (f"{name} cannot fortify while engaged with enemy forces! "
                f"Enemy present: {', '.join(enemy_names)}. "
                f"Attack or retreat first.",
                f"{humanize_entity_name(enemy_names[0])} stands here — attack "
                f"or retreat first")
    if getattr(marshal, 'fortified', False):
        current_bonus = int(getattr(marshal, 'defense_bonus', 0) * 100)
        return (f"{name} is already fortified at {marshal.location} (+{current_bonus}% defense).",
                "already fortified")
    if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
        return (f"{name} is engaged in drill exercises and cannot fortify.",
                "drilling — the works wait for the drill")
    if getattr(marshal, 'retreating', False):
        return (f"{name} is recovering from retreat and cannot fortify yet.",
                "recovering from retreat")
    return "", ""


# AAR-23 (CRT-7, Score Mandate Chunk 3 SR-3a part (ii), Sept 26 2026): the
# insist arm of a fortify objection charged 2 actions — the executor's own
# auto-shift from NEUTRAL to DEFENSIVE — and said so only AFTER the fact,
# eating the action another corps needed. ONE source for what insisting
# costs, read by the objection payload (the dialog's button and the typed
# route's sentence). Lever False leaves the payload without the terms.


def insist_terms(world, marshal, action: str):
    """`(ap_cost, note)` for carrying out `action` as ordered — the figure
    `_execute_fortify` charges, with the reason when it is more than the
    order's own price. `(1, "")` for every order that costs its face value;
    `(2, "he must first go defensive")` for a fortify from NEUTRAL, which is
    exactly the executor's auto-shift and its message. ACH-X10: `(2, "he
    must first abandon his aggressive posture")` for a defend from
    AGGRESSIVE — `_execute_defend`'s two-step shift, which the popup never
    quoted."""
    try:
        base = int(world.get_action_cost(action)) if world is not None else 1
    except Exception as exc:
        report(exc, "tactical_executor.insist_terms: int / world.get_action_cost")
        base = 1
    stance = getattr(marshal, "stance", Stance.NEUTRAL)
    if action == "fortify" and stance == Stance.NEUTRAL:
        return (base + 1, "he must first go defensive")
    if action == "defend" and stance == Stance.AGGRESSIVE:
        return (stance_change_cost(stance, Stance.DEFENSIVE),
                "he must first abandon his aggressive posture")
    return (base, "")


def answer_terms(world, marshal, order):
    """SFR-D3 (SF-RR4, October 21, 2026): what TRUSTING him — or taking the
    compromise — costs, the Insist arm's twin. The answer gate charges each
    answer's order at `order_price`, but only Insist ever said so: on the
    boot "Davout, attack Mack" → "(Trust him and he will fortify current
    position instead.)" took two actions (the auto-shift to DEFENSIVE
    first) and the next order met "Not enough actions! Need 1, have 0".
    `(price, note)` — the note only when the order costs more than its face
    value, in the executor's own words; `(0, "")` with no order."""
    order = order or {}
    action = str(order.get("action") or "").lower()
    if not action:
        return (0, "")
    price = int(order_price(world, marshal, order))
    try:
        face = int(world.get_action_cost(action)) if world is not None else price
    except Exception as exc:
        report(exc, "tactical_executor.answer_terms: int / world.get_action_cost")
        face = price
    if price <= face:
        return (price, "")
    if action in ("fortify", "defend"):
        return (price, insist_terms(world, marshal, action)[1])
    if action == "stance_change":
        return (price, "the stance swings across, through neutral")
    if action == "move":
        return (price, "the province is beyond one step, so it is a march")
    return (price, "")


# The words a stance order names, as the executor's pre-objection AP check
# reads them.
_STANCE_WORDS = {
    "neutral": Stance.NEUTRAL, "defensive": Stance.DEFENSIVE,
    "defense": Stance.DEFENSIVE, "defend": Stance.DEFENSIVE,
    "aggressive": Stance.AGGRESSIVE, "attack": Stance.AGGRESSIVE,
    "offense": Stance.AGGRESSIVE,
}


def stance_refusal(marshal, target_stance) -> tuple:
    """Row IC, Session 2 (IC-7): why `<marshal>` cannot take the posture
    `target_stance` — ``(sentence, short, reckless)``: the executor's own
    sentence, the SHORT plain words a greyed button shows, and whether it is
    his horsemen's blood (the reply then carries his recklessness). All empty
    when he can. ONE reader: `_execute_stance_change` refuses with it and the
    "Posture" buttons read it (`state_probe.button_refusal`), so a button
    cannot offer what the order refuses. PURE."""
    current = getattr(marshal, "stance", Stance.NEUTRAL)
    if current == target_stance:
        return (f"{marshal.name} is already in {target_stance.value.upper()} stance.",
                "already in that posture", False)
    if getattr(marshal, "drilling", False) or getattr(marshal, "drilling_locked", False):
        return (f"{marshal.name} is engaged in drill exercises and cannot change stance.",
                "drilling — no change of posture", False)
    if getattr(marshal, "retreating", False) and target_stance == Stance.AGGRESSIVE:
        return (f"{marshal.name} is recovering from retreat and cannot adopt aggressive stance.",
                "recovering from a retreat — he cannot take the attacking posture", False)
    can_use, block_reason = marshal.can_use_stance(target_stance.value)
    if not can_use:
        return (str(block_reason), "his horsemen's blood is up — they will not hold back", True)
    return ("", "", False)


RESTRAIN_AT = 3      # the recklessness at which his attack asks "charge or restrain?"


def restrain_refusal(world, marshal, target_name: str) -> tuple:
    """Row IC, Session 2 (IC-7): why an attack HELD BACK from the glorious
    charge — "<marshal>, attack <enemy>, held back", the restraint the player
    starts — cannot be held back: ``(sentence, short)``, both empty when it
    can. It is the answer "restrain" to the question his attack would ask,
    given beforehand, so it stands only where that question would be asked: a
    reckless horseman at exactly `RESTRAIN_AT` (below it no charge is in
    question — the attack goes as an attack; above it nothing holds him),
    against an enemy at war with us, in our sight and within his reach, in a
    state that could attack at all. ONE reader: the attack itself
    (`CombatExecutor._execute_attack`, the `held_back` flag), the read-back
    and the card's "Attack, held back". PURE."""
    name = getattr(marshal, "name", "The marshal")
    if not getattr(marshal, "is_reckless_cavalry", False):
        return (f"{name} has no cavalry that would charge unasked — there is no charge to "
                f"hold back. Order the attack.",
                "no cavalry that would charge unasked — order the attack")
    blood = int(getattr(marshal, "recklessness", 0) or 0)
    if blood < RESTRAIN_AT:
        return (f"{name}'s cavalry is not about to charge unasked — no charge is in question. "
                f"Order the attack.", "his cavalry is not about to charge — order the attack")
    if blood > RESTRAIN_AT:
        return (f"{name}'s cavalry is past holding back — it will charge whatever it is told.",
                "his cavalry is past holding back — it will charge")
    foe = world.get_marshal(str(target_name or "")) if world is not None else None
    seen = set()
    if foe is not None:
        try:
            seen = {e.name for e in world.get_visible_enemies(marshal.nation)}
        except Exception as exc:
            report(exc, "tactical_executor.restrain_refusal: world.get_visible_enemies")
    if (foe is None or foe.name not in seen or int(getattr(foe, "strength", 0) or 0) <= 0
            or not world.is_at_war(marshal.nation, foe.nation)):
        return ("Name an enemy in sight for him to attack, held back from the charge.",
                "name an enemy in sight")
    gap = world.get_distance(marshal.location, foe.location)
    if not isinstance(gap, int) or gap > int(getattr(marshal, "movement_range", 1) or 1):
        return (f"{foe.name} is beyond {name}'s reach.", "beyond his reach")
    from backend.commands.state_probe import order_state_refusal
    state = order_state_refusal(world, marshal, "attack")
    if state:
        return (f"{name} cannot attack: {state}.", state)
    return ("", "")


def square_refusal(marshal) -> tuple:
    """Row IC, Session 2 (IC-7): why `<marshal>` cannot form square —
    ``(sentence, short)``, both empty when he can. ONE reader: the executor's
    pre-validation, `_execute_form_square` and the read-back refuse with it,
    and the "Form square" button reads it. PURE."""
    if getattr(marshal, "square_formation", False):
        return (f"{marshal.name} is already in square formation.", "already in square")
    if getattr(marshal, "cavalry", False):
        return (f"{marshal.name}'s cavalry cannot form an infantry square!",
                "cavalry cannot form an infantry square")
    if getattr(marshal, "artillery", False):
        return (f"{marshal.name}'s artillery cannot form an infantry square!",
                "artillery cannot form an infantry square")
    if getattr(marshal, "broken", False):
        return (f"{marshal.name}'s troops are broken and cannot form square.",
                "broken — he cannot form square")
    if getattr(marshal, "retreating", False):
        return (f"{marshal.name} is retreating and cannot form square.",
                "retreating — he cannot form square")
    if int(getattr(marshal, "retreat_recovery", 0) or 0) > 0:
        return (f"{marshal.name} is recovering from retreat and cannot form square.",
                "recovering from a retreat — he cannot form square")
    if getattr(marshal, "drilling", False) or getattr(marshal, "drilling_locked", False):
        return (f"{marshal.name} is drilling and cannot form square.",
                "drilling — he cannot form square")
    return ("", "")


def stance_change_cost(current_stance, target_stance) -> int:
    """The actions a stance change takes: any → NEUTRAL free, NEUTRAL → either
    stance 1, DEFENSIVE ↔ AGGRESSIVE 2. ONE source — `_get_stance_change_cost`
    reads it."""
    if current_stance == target_stance or target_stance == Stance.NEUTRAL:
        return 0
    if current_stance == Stance.NEUTRAL:
        return 1
    return 2


def order_price(world, marshal, order) -> int:
    """ACH-X10: the actions carrying out the tactical `order` takes from this
    marshal now — each verb at the figure its executor charges: the free
    verbs nothing, a stance change its steps, a defend from AGGRESSIVE and a
    fortify from NEUTRAL two (`insist_terms`), a cautious marshal's unfortify
    and a counter-punch's strike nothing, a move beyond his reach the march
    it becomes (`movement_executor`'s upgrade); the rest their table price.
    An administrative verb's price is on the administrative pool. Read by
    the objection's answer gate before the answer is recorded."""
    order = order or {}
    action = str(order.get("action") or "").lower()
    if action in ("wait", "retreat", "break_square"):
        return 0
    stance = getattr(marshal, "stance", Stance.NEUTRAL)
    if action == "stance_change":
        target = _STANCE_WORDS.get(
            str(order.get("target_stance") or order.get("target") or "").lower())
        if target is not None:
            return stance_change_cost(stance, target)
    if action in ("defend", "fortify"):
        return int(insist_terms(world, marshal, action)[0])
    if action == "unfortify" and unfortify_is_free(marshal):
        return 0
    if action == "attack" and getattr(marshal, "has_counter_punch", lambda: False)():
        return 0
    if action == "move" and order.get("target"):
        distance = world.get_distance(marshal.location, order["target"])
        if distance is not None and distance > getattr(marshal, "movement_range", 1):
            return int(marshal.strategic_order_ap(order_type="MOVE_TO"))
    return int(world.get_action_cost(action))


def unfortify_is_free(marshal) -> bool:
    """Phase 2.8 Free Unfortify: a cautious marshal breaks camp for no
    action. ONE source (AAR-25, Score Mandate Chunk 3 reserve): the executor
    charges by it and the dispatch's counter-punch note quotes it. (The
    note's first, unshipped draft priced breaking camp at "(1 action)" —
    while every marshal who can earn a counter-punch is cautious and pays
    nothing.)"""
    return getattr(marshal, "personality", "") == "cautious"


def unfortify_refusal(marshal):
    """CX-R2: why `<marshal>, unfortify` would be refused — `(sentence,
    short)`, or `("", "")` when the works would be abandoned. The one gate
    `_execute_unfortify` has, shared with the payload so the completer stops
    offering `unfortify` to a marshal who has nothing to abandon (measured:
    offered to all eight corps on the 1805 boot, refused 8 of 8). PURE."""
    if not getattr(marshal, 'fortified', False):
        return (f"{marshal.name} is not currently fortified.", "not fortified")
    return "", ""


def defend_refusal(marshal):
    """CX-R2: why `<marshal>, defend` would be refused — `(sentence, short)`,
    or `("", "")` when the defence would change something. ONE predicate for
    the pre-objection battery (which held two copies of the second gate, in
    two wordings) and `_execute_defend`, shared with the payload: fortify
    shifts a marshal to DEFENSIVE, so every fortified marshal's `defend` was
    an offer the executor refused. The AP a stance change costs is a
    resource, left to the executor. PURE."""
    if getattr(marshal, 'drilling', False) and getattr(marshal, 'drilling_locked', False):
        return (f"{marshal.name} is locked in drill formation and cannot change "
                f"to defensive stance. Only RETREAT is allowed.",
                "locked in drill")
    if (getattr(marshal, 'stance', Stance.NEUTRAL) == Stance.DEFENSIVE
            and getattr(marshal, 'fortified', False)):
        current_bonus = int(getattr(marshal, 'defense_bonus', 0) * 100)
        return (f"{marshal.name} is already defending and fortified at "
                f"{marshal.location} (+{current_bonus}% defense). "
                f"No further defensive action needed.",
                "already defending and fortified")
    return "", ""


def order_refusal_response(world, marshal, verb: str, *,
                           stance_gate: bool = True):
    """CN-4: the refusal response for `drill` / `fortify`, or None — built
    from the predicate, with the stance gate's `stance` and `suggestion`
    keys (the player's road always carried them). The pre-objection battery
    and both executors return this, so the typed road and the chip read one
    refusal; `_execute_drill` passes `stance_gate=False` (see
    `drill_refusal`)."""
    if verb == "drill":
        sentence, _short = drill_refusal(world, marshal, stance_gate=stance_gate)
    else:
        sentence, _short = fortify_refusal(world, marshal)
    if not sentence:
        return None
    response = {"success": False, "message": sentence}
    from backend.commands import remedy as _remedy
    if (stance_gate or verb == "fortify") and _aggressive_stance_refusal(marshal, verb):
        response["stance"] = "aggressive"
        response["suggestion"] = (f"Change stance first: '{marshal.name} "
                                  f"defensive' or '{marshal.name} neutral'")
        # CF-4: the stance change is one known verb — `neutral`, the free
        # one, which both the drill and the works accept.
        _remedy.stamp(response, marshal.name, "neutral")
    elif _short == "fortified — unfortify first":
        # CF-4: the drill's fortified arm names its remedy too.
        _remedy.stamp(response, marshal.name, "unfortify")
    return response


def _square_break_infinitive(action_name) -> str:
    """FA-93 + FA-N50: "breaks formation TO ___", in the infinitive.

    Measured before this: `[Square broken — Ney breaks formation to
    attacks]`, `to moves to`, `to fortifies`, `to recruits`, `to garrisons`,
    `to drills`, `to charges` — and from the strategic path the raw enum,
    `to MOVE TO` and `to PURSUE`.

    ⚠ The two rows want OPPOSITE frames and exactly one can survive. FA-93's
    second option ("breaks formation AND {display}") would ship "breaks
    formation and March" the moment FA-N50 routes the strategic types
    through `STRATEGIC_ORDER_DISPLAY`, whose values are infinitive/noun
    forms. So the "to" frame is kept and BOTH sides are given an infinitive
    here — the strategic enums through the shared display map, everything
    else through a closed map scoped to this seam, deliberately NOT a second
    same-shaped table in `display_names` where a future caller could reach
    for the wrong one.
    """
    if not action_name:
        return "to act"
    key = str(action_name)
    if key in STRATEGIC_ORDER_DISPLAY:
        return f"to {get_strategic_display(key).lower()}"
    return "to " + {
        "attack": "attack",
        "move": "march",
        "fortify": "fortify",
        "drill": "drill",
        "recruit": "recruit",
        "garrison": "garrison",
        "stance_change": "change stance",
        "charge": "charge",
        "bombardment": "bombard",
    }.get(key, "act")


def fortify_growth_words(instant_bonus: float, fortify_rate: float,
                         max_fortify: float) -> str:
    """S14G-M1 (Pre-Deploy S14h part 2, October 26, 2026): what a fortification
    WILL do, in the figures the tick (`_process_tactical_states`) applies - the
    order's reply read "+2% (grows +2% per turn, max 12%)" while the first dawn
    gave the front-load, +5% more (`FORTIFY_FRONT_LOAD`, the tick's own
    constant), so the dispatch read "+7% defense" against a promise of 2%.

    "+2% now, +5% more at the next dawn, then +2% a turn, max 12%"; where the
    front-load alone reaches the cap (the Iron Marshal: 7% now, 12% at dawn) it
    says "12% at dawn" and stops. Whole percents, the way the tick prints them.
    """
    from backend.models.world_state import FORTIFY_FRONT_LOAD
    now = int(round((0.02 + instant_bonus) * 100))
    cap = int(round(max_fortify * 100))
    front = int(round(FORTIFY_FRONT_LOAD * 100))
    rate = int(round(fortify_rate * 100))
    if now >= cap:
        return f"+{now}% now, already at the max ({cap}%)"
    if now + front >= cap:
        return f"+{now}% now, {cap}% at dawn (the max)"
    return (f"+{now}% now, +{front}% more at the next dawn, then +{rate}% a "
            f"turn, max {cap}%")


class TacticalExecutor:
    """Handles tactical state actions: defend, wait, drill, fortify, stance, restrain."""

    def __init__(self, parent_executor):
        self._executor = parent_executor

    def _execute_defend(self, marshal, world, game_state,
                        strategic_execution: bool = False) -> Dict:
        """
        Smart defend - context-aware defensive behavior.

        Maps "defend" to appropriate action based on current stance:
        - If NEUTRAL → change to DEFENSIVE stance (1 action)
        - If DEFENSIVE and not fortified → execute fortify
        - If DEFENSIVE and already fortified → return info message
        - If AGGRESSIVE → change to DEFENSIVE stance (2 actions)

        This makes "defend" an intuitive command that always moves
        the marshal toward a more defensive posture.
        """
        # CX-R2: the two refusals, from the predicate the payload ships — a
        # locked drill (turn 2), or a marshal already DEFENSIVE and fortified.
        # Read BEFORE the drill is cancelled below; the two states cannot
        # coincide (drill and fortify refuse each other), so the order is
        # the one this function always had.
        _sentence, _short = defend_refusal(marshal)
        if _sentence:
            refusal = {"success": False, "message": _sentence}
            if _short == "locked in drill":
                refusal["drilling_locked"] = True
            return refusal

        # ════════════════════════════════════════════════════════════
        # DRILL STATE CHECK: a drill not yet locked is cancelled
        # ════════════════════════════════════════════════════════════
        drill_cancelled_message = ""
        if getattr(marshal, 'drilling', False):
            # Turn 1: Can defend but drill is cancelled
            marshal.drilling = False
            marshal.drill_complete_turn = -1
            drill_cancelled_message = (f"Drill broken off: {marshal.name}'s men scattered "
                                       f"before the drill was done.\n\n")

        # ════════════════════════════════════════════════════════════
        # SMART DEFEND: Context-aware routing based on stance
        # ════════════════════════════════════════════════════════════
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)

        # Case 1: Already in DEFENSIVE stance (and, by the refusal above,
        # not yet fortified) — execute fortify
        if current_stance == Stance.DEFENSIVE:
            command = {"marshal": marshal.name}
            if strategic_execution:   # CC-4 / D7: carried by a standing order
                command["_strategic_execution"] = True
            fortify_result = self._execute_fortify(command, game_state)

            # Prepend drill cancelled message if applicable
            if drill_cancelled_message and fortify_result.get("success"):
                fortify_result["message"] = drill_cancelled_message + fortify_result.get("message", "")
                fortify_result["drill_cancelled"] = True

            return fortify_result

        # Case 2: In NEUTRAL or AGGRESSIVE stance - change to DEFENSIVE
        action_cost = self._get_stance_change_cost(current_stance, Stance.DEFENSIVE)

        # Check if player has enough actions (CC-4 / D7: not when a standing
        # order carries the defend — the order was paid)
        if (action_cost > 0 and marshal.nation == world.player_nation
                and not strategic_execution and world.actions_remaining < action_cost):
            return {
                "success": False,
                "message": f"Switching {marshal.name} to defensive stance requires {_plural(int(action_cost), 'action')}, "
                          f"but only {world.actions_remaining} remaining."
            }

        # Execute the stance change
        old_stance = current_stance
        marshal.stance = Stance.DEFENSIVE

        # Build message
        if old_stance == Stance.AGGRESSIVE:
            defend_message = f"{marshal.name} abandons aggressive posture and shifts to DEFENSIVE stance. "
            defend_message += f"Effect: -10% attack, +15% defense. (Cost: {action_cost} actions)"
        else:
            defend_message = f"{marshal.name} shifts to DEFENSIVE stance at {marshal.location}. "
            defend_message += "Effect: -10% attack, +15% defense."

        if drill_cancelled_message:
            defend_message = drill_cancelled_message + defend_message

        events = [{
            "type": "stance_change",
            "marshal": marshal.name,
            "from_stance": old_stance.value,
            "to_stance": "defensive",
            "action_cost": action_cost
        }]

        # Add drill_cancelled event if drill was interrupted
        if drill_cancelled_message:
            events.insert(0, {
                "type": "drill_cancelled",
                "marshal": marshal.name,
                "reason": "defend"
            })

        return {
            "success": True,
            "message": defend_message,
            "drill_cancelled": bool(drill_cancelled_message),
            "variable_action_cost": action_cost,  # Variable cost based on stance transition
            "events": events,
            "new_state": game_state
        }

    def _execute_wait(self, marshal, world, game_state) -> Dict:
        """
        Execute a wait order - free action (costs 0 actions).

        "Wait" means the marshal passes their turn without acting.
        This is useful when:
        - Conserving actions for other marshals
        - Waiting for a better tactical moment
        - Maintaining position without committing

        Unlike defend/hold, wait does NOT change stance or provide bonuses.
        The marshal simply does nothing this action.
        """
        # Wait is always successful and costs nothing
        wait_message = f"{marshal.name} holds position at {marshal.location}, awaiting further orders."

        # Add context about current stance
        current_stance = getattr(marshal, 'stance', None)
        if current_stance:
            stance_name = current_stance.value if hasattr(current_stance, 'value') else str(current_stance)
            wait_message += f" (Current stance: {stance_name})"

        return {
            "success": True,
            "message": wait_message,
            "variable_action_cost": 0,  # FREE ACTION - costs nothing
            "events": [{
                "type": "wait",
                "marshal": marshal.name,
                "location": marshal.location,
                "action_cost": 0
            }],
            "new_state": game_state
        }

    def _execute_drill(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute drill order - 2-turn commitment for +20% attack bonus.

        Turn N: Order drill → drilling = True
        Turn N+1: Locked (drilling_locked = True, cannot receive orders)
        Turn N+2+: drill_complete_turn reached → shock_bonus = 2 (+20% attack)

        The bonus persists until the marshal enters combat (first attack clears it).
        """
        from backend.models.world_state import WorldState
        marshal_name = command.get("marshal")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        # Use fuzzy matching for marshal lookup
        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # Auto-break square formation (Session 67)
        self._auto_break_square(marshal, "drill")

        # CN-4: the gates live in `drill_refusal` (via the one response
        # builder), so the Drill chips dim with this very reason. CQ-22
        # (SR-7a): the stance gate is read here too — ONE rule on every
        # road (lever down = the road without it, as CN-4 shipped it).
        refusal = order_refusal_response(world, marshal, "drill",
                                         stance_gate=ONE_STANCE_RULE_FOR_DRILL)
        if refusal:
            return refusal

        # MC-1: Soult's "Drillmaster of Boulogne" — drill completes in ONE
        # turn and NEVER enters the drilling_locked unorderable state.
        # Timeline: Turn N order → End N completes → Turn N+1 ready. He keeps
        # the -25% defense exposure for exactly one enemy phase (drilling is
        # True until the end-of-turn tick); the payoff is unchanged (+20%
        # attack, one charge, consumed). Completion is the Drillmaster branch
        # of _process_tactical_states.
        is_drillmaster = (hasattr(marshal, 'ability')
                          and marshal.ability.get("name") == "Drillmaster of Boulogne")

        # Start drilling - will be locked next turn (Drillmaster: completes instead)
        marshal.drilling = True
        marshal.drilling_locked = False  # Not locked yet (locked on turn advance)
        # Timeline: Turn N order → End N locks → Turn N+1 locked → End N+1 completes → Turn N+2 ready
        marshal.drill_complete_turn = (
            world.current_turn if is_drillmaster else world.current_turn + 1
        )

        if is_drillmaster:
            # Review fix: the executor's drill guard still refuses
            # stance_change while drilling (all marshals, the ordering
            # turn) — the copy must not over-promise past that.
            message = (
                f"{marshal.name} drills his corps with Boulogne-camp precision at "
                f"{marshal.location}. Sharpen today, strike tomorrow — bonus ready "
                f"turn {world.current_turn + 1}, and he remains at your orders "
                f"(though he cannot shift stance until the drill ends tonight)."
            )
        else:
            message = (
                f"{marshal.name} begins intensive drill exercises at {marshal.location}. "
                f"Troops will be locked in training next turn, "
                f"bonus ready turn {marshal.drill_complete_turn + 1}."
            )

        return {
            "success": True,
            "message": message,
            "events": [{
                "type": "drill_started",
                "marshal": marshal.name,
                "location": marshal.location,
                "complete_turn": int(marshal.drill_complete_turn),
                "ready_turn": int(marshal.drill_complete_turn + 1)
            }],
            "new_state": game_state
        }

    def _execute_fortify(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute fortify order - Defensive lockdown with growing defense bonus.

        REQUIRES DEFENSIVE STANCE:
        - If AGGRESSIVE: Block with error message
        - If NEUTRAL: Auto-transition to DEFENSIVE first (+1 action cost)
        - If DEFENSIVE: Execute fortify

        While fortified:
        - Cannot move or attack
        - Starts at +2% defense, +5% more at the first dawn (FORTIFY_FRONT_LOAD), then +2% a turn (max 12%)
        - Permanent until ordered to un-fortify
        """
        from backend.models.world_state import WorldState
        marshal_name = command.get("marshal")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        # Use fuzzy matching for marshal lookup
        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # Auto-break square formation (Session 67) — fortify replaces square
        self._auto_break_square(marshal, "fortify")

        # CN-4: the gates live in `fortify_refusal` (via the one response
        # builder), so the Fortify chips dim with this very reason and the
        # typed road, the AI's road and the chip read one refusal.
        refusal = order_refusal_response(world, marshal, "fortify")
        if refusal:
            return refusal

        # ════════════════════════════════════════════════════════════
        # STANCE CHECK: Fortify requires defensive stance
        # ════════════════════════════════════════════════════════════
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)
        stance_transition_cost = 0
        stance_message = ""

        # CC-4 / D7: a fortify a standing order carries out ("march to X then
        # fortify", done on arrival) was paid with the order — the turn's
        # actions are not asked again, and the reply quotes no price.
        # S15H-4: a fortify the Trust arm of a strategic objection carries out is
        # paid by the arm (1, WO-37 — `meta_executor.trust_arm_pays_the_fortify`)
        _carried = bool(isinstance(command, dict)
                        and (command.get("_strategic_execution") or command.get("_arm_paid")))
        if current_stance == Stance.NEUTRAL:
            # Auto-transition to defensive (costs 1 extra action)
            stance_transition_cost = 1
            total_cost = 1 + stance_transition_cost  # fortify + stance change

            # Check if player has enough actions
            if (marshal.nation == world.player_nation and not _carried
                    and world.actions_remaining < total_cost):
                return {
                    "success": False,
                    "message": f"Fortifying from neutral stance requires {total_cost} actions "
                              f"(1 for stance change + 1 for fortify), but only {world.actions_remaining} remaining."
                }

            # Execute stance change first
            marshal.stance = Stance.DEFENSIVE
            stance_message = ("He took the Defensive stance first. " if _carried else
                              "He took the Defensive stance first — 2 actions: 1 for the stance, 1 to fortify. ")

        # ════════════════════════════════════════════════════════════
        # PERSONALITY-SPECIFIC FORTIFY (Phase 2.8)
        # ════════════════════════════════════════════════════════════
        from backend.models.personality_modifiers import (
            get_max_fortify_bonus, get_fortify_rate, get_instant_fortify_bonus
        )

        personality = getattr(marshal, 'personality', 'unknown')
        max_fortify = get_max_fortify_bonus(personality)
        fortify_rate = get_fortify_rate(personality)
        instant_bonus = get_instant_fortify_bonus(personality)

        # Enter fortified state
        marshal.fortified = True
        # Base +2% plus instant bonus (Davout gets +5% instant = +7% total on first fortify)
        base_bonus = 0.02
        marshal.defense_bonus = base_bonus + instant_bonus

        # Build message with personality-specific info
        personality_message = ""
        from backend.display_names import NATURE_WORDS     # (the nature's own word)
        if personality == "cautious":
            # "Iron Marshal" is Davout's epithet, not the cautious kit's
            # name — live it captioned Archduke John's and Moore's fortify
            # lines (the July-9 misattribution class, three missed sites).
            _kit_label = "Iron Marshal" if marshal.name == "Davout" else NATURE_WORDS["cautious"][0]
            personality_message = f" ({_kit_label}: +{int(instant_bonus * 100)}% instant, +{int(fortify_rate * 100)}%/turn, max {int(max_fortify * 100)}%)"
        elif personality == "aggressive":
            personality_message = f" ({NATURE_WORDS['aggressive'][0]}: max {int(max_fortify * 100)}% only)"

        current_bonus_pct = int(marshal.defense_bonus * 100)

        message = stance_message + f"{marshal.name} fortifies position at {marshal.location}. "
        # S14G-M1: the promise is the tick's own schedule (the front-load
        # constant and the cap), not a rate the first dawn does not follow.
        message += (f"Defense bonus: {fortify_growth_words(instant_bonus, fortify_rate, max_fortify)}"
                    f"{personality_message}. ")
        message += "Cannot move or attack while fortified. Use 'unfortify' to become mobile."

        events = [{
            "type": "fortified",
            "marshal": marshal.name,
            "location": marshal.location,
            "defense_bonus": current_bonus_pct,  # Display as percentage
            "personality_bonus": personality_message
        }]

        # Add stance change event if transitioned
        if stance_transition_cost > 0:
            events.insert(0, {
                "type": "stance_change",
                "marshal": marshal.name,
                "from_stance": "neutral",
                "to_stance": "defensive",
                "action_cost": stance_transition_cost,
                "auto_transition": True
            })

        # Return with variable action cost if stance transition occurred
        result = {
            "success": True,
            "message": message,
            "events": events,
            "new_state": game_state
        }

        if stance_transition_cost > 0:
            # Total cost = fortify (1) + stance change (1) = 2
            # But main execute() will add 1 for fortify, so we signal extra 1
            result["variable_action_cost"] = 1 + stance_transition_cost

        return result

    # ════════════════════════════════════════════════════════════════════════
    # SQUARE FORMATION (Phase 7b, Session 67) — Tactical Triangle Part A
    # ════════════════════════════════════════════════════════════════════════

    def _auto_break_square(self, marshal, action_name: str = "") -> str:
        """Auto-break square formation when marshal takes an active action.

        Called at the TOP of _execute_attack, _execute_move, _execute_fortify,
        _execute_drill, _execute_recruit, _execute_garrison, _execute_stance_change,
        _execute_glorious_charge. NOT called for form_square, break_square, wait, end_turn.

        Returns message string if square was broken, empty string otherwise.
        """
        if not getattr(marshal, 'square_formation', False):
            return ""
        marshal.square_formation = False
        # FA-27 (slice 4, Sept 4 2026): a square broken by the corps' own
        # action is not re-formed next phase — P2.5's break arm always set
        # this cooldown, and this seam (the one the thrash actually ran
        # through) never did. The field decrements for every marshal in
        # `_process_tactical_states`.
        if action_name not in ("recruit", "garrison"):
            # R1-3 (slice-4 review round): an administrative act — a recruit
            # into the corps, a garrison detached from it — is not a tactical
            # choice to leave the square; the two-turn cooldown is for the
            # corps' own strike or march.
            marshal.ai_square_cooldown = max(
                int(getattr(marshal, 'ai_square_cooldown', 0) or 0), 2)
        # Cancel any strategic order (breaking formation to act) — a man on his
        # own keeps his task (row IC, Session 4b: the square broken is his own act)
        from backend.game_logic import own_order as _own_order
        if getattr(marshal, 'strategic_order', None) and not _own_order.keeps_task(marshal):
            marshal.strategic_order = None
            clear_order_bound_interrupt(marshal)  # NPC-2
            # [7A-6] Clear holding state when square break cancels strategic order
            marshal.holding_position = False
            marshal.hold_region = ""
        # FUN-5 (FUN4-60): plain words, no bracketed tag.
        msg = (f"\n{humanize_entity_name(marshal.name)} breaks formation "
               f"{_square_break_infinitive(action_name)}: his men are no longer in square.")
        # Store for execute() to prepend to result message
        # FA-N47: keyed to the MARSHAL, not parked as a bare string on
        # the shared executor. The enemy AI runs NESTED inside the
        # player's end-turn frame (measured depth 2, with Mack's own
        # square breaking there), so an unkeyed notice emitted at the
        # outermost frame would prepend an ENEMY marshal's line to the
        # PLAYER's end-turn message — wrong-side copy the enemy-phase
        # surface deliberately never renders.
        self._executor._pending_square_break = {
            "marshal": marshal.name,
            "nation": getattr(marshal, "nation", ""),
            "message": msg,
        }
        # FA-N47: keyed to the MARSHAL, not parked as a bare string on the
        # shared executor — see `CommandExecutor._attach_square_break` for
        # why an unkeyed notice put an enemy marshal's line on the player's
        # end-turn message. The old field is kept in step for any reader
        # that still looks at it.
        self._executor._pending_square_break = {
            "marshal": marshal.name,
            "nation": getattr(marshal, "nation", ""),
            "message": msg,
        }
        self._executor._pending_square_break_msg = msg
        return msg

    def _execute_unfortify(self, command: Dict, game_state: Dict) -> Dict:
        """
        Remove fortification from a marshal.

        DAVOUT FREE UNFORTIFY (Phase 2.8):
        - Davout (cautious) can unfortify for free
        - Other marshals pay 1 action
        """
        from backend.models.world_state import WorldState
        marshal_name = command.get("marshal")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        _sentence, _short = unfortify_refusal(marshal)
        if _sentence:
            return {"success": False, "message": _sentence}

        # ════════════════════════════════════════════════════════════
        # DAVOUT FREE UNFORTIFY (Phase 2.8)
        # Cautious marshals can efficiently break camp
        # ════════════════════════════════════════════════════════════
        is_free_unfortify = unfortify_is_free(marshal)

        # Remove fortification
        marshal.fortified = False
        marshal.defense_bonus = 0
        marshal.turns_fortified = 0  # Reset display counter
        # V2-27: Do NOT reset cumulative_fortification_turns — it persists through
        # unfortify/refortify cycles to prevent decay timer reset exploit

        # Build message with ability note
        if is_free_unfortify:
            message = f"{marshal.name} efficiently breaks camp. (Free Unfortify: no action cost) "
            message += "Army is now mobile."
        else:
            message = f"{marshal.name} abandons fortified position at {marshal.location}. "
            message += "Army is now mobile."

        result = {
            "success": True,
            "message": message,
            "events": [{
                "type": "unfortified",
                "marshal": marshal.name,
                "location": marshal.location,
                "free_ability": is_free_unfortify
            }],
            "new_state": game_state
        }

        # Mark as free action for Davout
        if is_free_unfortify:
            result["free_action"] = True

        return result

    def _get_stance_change_cost(self, current_stance: Stance, target_stance: Stance) -> int:
        """
        Calculate action cost for stance transition.

        Action Costs:
        - Any → Neutral: FREE (0 actions)
        - Neutral → Defensive: 1 action
        - Neutral → Aggressive: 1 action
        - Defensive ↔ Aggressive: 2 actions (must go through neutral mentally)

        Args:
            current_stance: Marshal's current stance
            target_stance: Target stance to transition to

        Returns:
            Action cost (0, 1, or 2) — `stance_change_cost`, the one source.
        """
        return stance_change_cost(current_stance, target_stance)

    def _execute_stance_change(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute stance change order.

        Stance transitions affect combat modifiers:
        - NEUTRAL: 0% attack, 0% defense (default)
        - DEFENSIVE: -10% attack, +15% defense
        - AGGRESSIVE: +15% attack, -10% defense

        The action cost is calculated dynamically:
        - Any → Neutral: FREE
        - Neutral → Def/Agg: 1 action
        - Def ↔ Agg: 2 actions
        """
        from backend.models.world_state import WorldState
        marshal_name = command.get("marshal")
        # Support both "target_stance" and "target" as parameter names
        # (AI uses "target", player commands may use "target_stance")
        # Parse results may have None fields — guard before .lower()/.strip()
        target_stance_str = command.get("target_stance") or command.get("target")
        if not target_stance_str:
            return {
                "success": False,
                "message": "No stance specified. Valid stances: neutral, defensive, aggressive"
            }
        target_stance_str = target_stance_str.lower()
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        # Use fuzzy matching for marshal lookup
        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # Auto-break square formation (Session 67)
        self._auto_break_square(marshal, "stance_change")

        # Parse target stance
        stance_map = {
            "neutral": Stance.NEUTRAL,
            "defensive": Stance.DEFENSIVE,
            "defense": Stance.DEFENSIVE,
            "defend": Stance.DEFENSIVE,
            "aggressive": Stance.AGGRESSIVE,
            "attack": Stance.AGGRESSIVE,
            "offense": Stance.AGGRESSIVE,
        }
        target_stance = stance_map.get(target_stance_str)

        if not target_stance:
            return {
                "success": False,
                "message": f"Unknown stance: '{target_stance_str}'. Valid stances: neutral, defensive, aggressive"
            }

        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)

        # Already in it; drilling; recovering (no aggressive stance); and the
        # CAVALRY RECKLESSNESS CHECK (Phase 3: high recklessness blocks the
        # defensive and neutral stances) — ONE reader with the "Posture"
        # buttons (row IC, IC-7: `stance_refusal`).
        _sentence, _short, _reckless = stance_refusal(marshal, target_stance)
        if _sentence:
            _refused = {"success": False, "message": _sentence}
            if _reckless:
                _refused["recklessness"] = getattr(marshal, 'recklessness', 0)
            return _refused

        # Calculate action cost
        action_cost = self._get_stance_change_cost(current_stance, target_stance)

        # Check if player has enough actions (for non-free transitions)
        if action_cost > 0 and marshal.nation == world.player_nation and world.actions_remaining < action_cost:
            return {
                "success": False,
                "message": f"Stance change requires {_plural(int(action_cost), 'action')}, but only {world.actions_remaining} remaining."
            }

        # Execute the stance change
        old_stance = current_stance
        marshal.stance = target_stance

        # Build descriptive message
        stance_effects = {
            Stance.NEUTRAL: "balanced posture (no modifiers)",
            Stance.DEFENSIVE: "-10% attack, +15% defense",
            Stance.AGGRESSIVE: "+15% attack, -10% defense"
        }

        # T0-C (CMDFEEL-2, GR-22): a place named with the stance ("take up a
        # defensive position in Lorraine") is where he stands — the exit
        # predicate refused any other province by name — and the reply says so.
        _named_place = command.get("target") if command.get("target_stance") else None
        _at = ""
        if (_named_place and isinstance(_named_place, str)
                and _named_place.strip().lower() == str(marshal.location or "").strip().lower()):
            _at = f" at {marshal.location}"
        message = f"{marshal.name} shifts from {old_stance.value.upper()} to {target_stance.value.upper()} stance{_at}. "
        message += f"Effect: {stance_effects[target_stance]}."

        if action_cost == 0:
            message += " (Free action)"
        elif action_cost == 2:
            message += f" (Cost: {action_cost} actions - major tactical shift)"

        # NOTE: Action consumption is handled by the main execute() method
        # We return a special flag to indicate variable action cost
        return {
            "success": True,
            "message": message,
            "variable_action_cost": action_cost,  # Special: variable cost
            "events": [{
                "type": "stance_change",
                "marshal": marshal.name,
                "from_stance": old_stance.value,
                "to_stance": target_stance.value,
                "action_cost": action_cost
            }],
            "new_state": game_state
        }

    # ════════════════════════════════════════════════════════════
    # CAVALRY RECKLESSNESS SYSTEM (Phase 3)
    # ════════════════════════════════════════════════════════════

    def _execute_restrain(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute restrain - choose normal attack instead of Glorious Charge.

        This is used when the player types 'restrain' to respond to a
        Glorious Charge popup with a normal attack instead.
        """
        from backend.models.world_state import WorldState
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Game state error in _execute_restrain: world state unavailable"}

        # Look for marshal with pending charge
        from backend.commands.combat_executor import pending_glorious_charge_marshal
        if pending_glorious_charge_marshal(world) is not None:
            # Found pending charge - route to respond handler
            return self._executor._combat.respond_to_glorious_charge("restrain", world)

        return {
            "success": False,
            "message": "No pending Glorious Charge to restrain. Use 'attack' for normal attacks."
        }
