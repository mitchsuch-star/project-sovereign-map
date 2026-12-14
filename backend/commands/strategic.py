"""
Strategic Command Execution for Phase 5.2-C

Handles multi-turn strategic orders: MOVE_TO, PURSUE, HOLD, SUPPORT
Called from turn_manager.py at START of player's turn (BEFORE advance_turn).

TIMING: Runs after enemy AI phase so battles_this_turn is populated
for cannon fire detection. advance_turn() clears battles afterward.

IMPORTANT PATTERNS:
- Cavalry (movement_range=2) moves 2 regions per turn
- Infantry (movement_range=1) moves 1 region per turn
- _strategic_execution=True skips action cost + objections in executor
- _sortie=True prevents advancing on victory (HOLD sally mechanic)
- LITERAL personality NEVER interrupts for cannon fire (THE GROUCHY MOMENT)

All actions go through executor.execute() with _strategic_execution=True
to maintain the Building Blocks principle.
"""

from typing import Dict, List, Optional, Tuple

from backend.display_names import plural as _plural_lv9  # LV-9 (row EP F2)

# NP-V: who SAYS an interrupt line — the marshal himself, or Berthier when
# the marshal is the sovereign (the Emperor never addresses the player).
from backend.game_logic.marshal_voice import interrupt_speaker
from backend.display_names import humanize_entity_name as _shown_name  # NPC-12: an enemy marshal's display name in prose
from backend.display_names import order_target_display  # EG-X1: an order's target in prose
from backend import errors as _errors


# SR-6b RS-29: False = the plural phrase.
A_SUPPORT_ORDER_IS_SINGULAR = True


def _supply_warning(world, marshal) -> str:
    """DDB-44: the march's step report says the supply it outruns where it
    stops (`movement_executor.supply_warning_line`, the move's own line)."""
    from backend.commands.movement_executor import supply_warning_line
    return supply_warning_line(world, marshal)


def a_support_order_halts_before_the_friends_foe() -> bool:
    """The approach rule (row BA, BA-4; ruled IN — BATTLE_DIORAMA_SPEC.md
    §15.14 ruling 14) seam: a SUPPORT order whose next step is barred by a
    corps the FRIEND can strike halts at the approach and joins the friend's
    next attack there — the arm the order already had when the foe held the
    friend's own province (DDB-20). On the opening board Murat's road to Ney
    runs through Mack: the order stopped him on "Odds unfavorable. Your
    orders?", and of that question's four answers one kept the order — a
    corps like Murat could not be committed by an order at all. Down (False):
    DDB-20's arm alone (the foe on the friend's own province)."""
    return True


def a_road_round_keeps_to_open_frontiers() -> bool:
    """BA2-X10 (row BA, BA-4) seam: a road plotted ROUND a corps (a literal
    man's reroute, "Go Around", the compromise's safe road —
    `plot_route(avoid_is_law=True)`) keeps to provinces the corps may enter,
    for a court as for the player, and has no terrain-only fallback: where no
    such road goes round there is none, and the order ends at the approach
    and says so. The reroute's last rung dropped the frontier law: Soult's
    road round Mack began at Dresden (Saxony, at peace, its frontier shut) —
    the order was taken, the first march refused without a word, and the
    reply still promised an arrival. Down (False): the ladder as it was."""
    return True


def support_stands_at_approach(order, ally, blocked_region, world=None) -> bool:
    """DDB-20 (Pre-Deploy S13b part 2): a SUPPORT whose next step is the
    supported marshal's own contested field stays standing at the approach
    and joins his next attack as a reinforcement — never "reached the
    approach" and cleared. The series attribution holds it down here.

    Row BA, BA-4 (the approach rule): with `world` in hand the same holds
    where the corps that bars the step stands within the FRIEND's own attack
    reach (`movement_range` provinces — the attack's range rule): the very
    corps the friend is to attack. ONE predicate for the order's first step,
    its per-turn tick and its quote; without `world`, or with
    `a_support_order_halts_before_the_friends_foe` down, DDB-20's alone."""
    if not (order is not None and ally is not None
            and getattr(order, "command_type", "") == "SUPPORT"):
        return False
    if ally.location == blocked_region:
        return True
    if world is None or not a_support_order_halts_before_the_friends_foe():
        return False
    if not _the_corps_there_is_seen(world, ally, blocked_region):
        return False
    distance = world.get_distance(ally.location, blocked_region)
    reach = max(1, int(getattr(ally, "movement_range", 1) or 1))
    return distance is not None and 0 < int(distance) <= reach


def _the_corps_there_is_seen(world, ally, region) -> bool:
    """The session's review (lane 1): the approach rule is the player's
    reading of his friend's field, and its quote names a corps on the road
    only where the player SEES him (`order_quotes.visible_foe_on_road`). The
    order halted for any corps there: where he stood unseen the card said
    nothing, the order then halted, and its reply named the province of a
    corps no surface showed. The rule now asks what the quote asks. Unseen,
    the step meets him as it always did — the question is the discovery. A
    court reads the board whole, as it does everywhere (and issues no support
    order)."""
    nation = getattr(ally, "nation", None)
    if nation != getattr(world, "player_nation", None):
        return True
    return bool(world.get_visible_enemies_in_region(region, nation))


def the_clock_starts_at_the_approach(order, world) -> None:
    """The session's review (lane 1): a TIMED support order counts from the
    turn the corps reaches his friend (`count_order_turns`) — and a corps
    halted at the approach never does: "support Ney for 3 turns" held him
    for as long as Ney sat still. Standing at the approach IS the support (he
    joins the next attack from there), so the clock starts at his first stand
    there. With the approach rule down, DDB-20's arm as it was: no clock."""
    if (a_support_order_halts_before_the_friends_foe()
            and getattr(order, "arrived_turn", None) is None):
        order.arrived_turn = int(world.current_turn)


def _strategic_command_flavor(cmd_type: str) -> str:
    """Convert internal command type to player-facing flavor text."""
    # SR-6b RS-29 (Score Finish Step 2, Oct 2 2026): "reinforcement orders
    # stands and resumes" — the SUPPORT phrase was plural while every
    # consumer conjugates for one order.
    return {
        "MOVE_TO": "his march",
        "PURSUE": "the pursuit",
        "HOLD": "his position",
        "SUPPORT": "his support order" if A_SUPPORT_ORDER_IS_SINGULAR else "reinforcement orders",
    }.get(cmd_type, "his orders")


# ════════════════════════════════════════════════════════════════════════════
# SR-2e AAR-10 (Score Mandate, September 26, 2026) — A MARCH KEEPS ITS TAIL.
#
# The Creative AAR: Massena's `march to Vienna` vanished after he reinforced
# Soult at Bohemia and "withdrew to Tyrol after the battle" — the A-C2 step
# cleared every arriving reinforcer's standing order ("its path is now
# invalid", MULTI_MARSHAL_SPEC). The premise is obsolete: an emptied path is
# re-plotted from wherever he stands (`_execute_strategic_turn`). So the order
# is KEPT through the battle — his order-bound question is spent (he has just
# fought at or beside the ground it asked about) — and the end-turn pass does
# not march him again the turn he answered the guns: a corps moves once a
# turn, and without the skip he heard his own battle as cannon fire. The AI's
# road-home rung (P1.2) takes the same skip (GR5).
# ════════════════════════════════════════════════════════════════════════════


def kept_order_line(marshal, order) -> str:
    """The battle reply's line for a reinforcer whose standing order stood
    through the battle: where he stands and what resumes next turn."""
    from backend.display_names import humanize_entity_name as _hum
    flavor = _strategic_command_flavor(getattr(order, "command_type", ""))
    target = _hum(str(getattr(order, "target", "") or ""))
    what = f"{flavor} to {target}" if (target and getattr(
        order, "command_type", "") in ("MOVE_TO", "HOLD")) else flavor
    if getattr(marshal, "artillery", False):
        return (f"{marshal.name}'s guns fired in support from "
                f"{marshal.location}; {what} stands and resumes next turn.")
    return (f"{marshal.name} answered the guns and stands at "
            f"{marshal.location}; {what} stands and resumes next turn.")


# ════════════════════════════════════════════════════════════════════════════
# SR-2e AAR-8 (Score Mandate, September 26, 2026) — A QUESTION THE PLAYER
# CANNOT ANSWER IS NEVER SHIPPED.
#
# The Creative AAR: the end-turn reports carried "Marmont: 'Enemy holds
# Provence — destination blocked. How shall I proceed?' [REQUIRES INPUT]"
# while `/strategic_response` answered "Marmont has no pending interrupt".
# Measured: the pass asks a halted marshal's question and stores it; a
# colleague's battle LATER in the same pass recruits him as a reinforcer,
# which spends the question (`clear_order_bound_interrupt`) — and the row was
# already on the list. Other seams clear a question after its row too (the
# SUPPORT cancellation and the retreats in `advance_turn`, captures, the road
# home, the autonomous marshals' battles). So every `requires_input` row is
# re-read against the marshal's stored question where the rows are shipped:
# a live row is one whose marshal still holds a question of its type — a
# standalone decision, or an order-bound one whose order still stands (the
# Ledger's `_is_halted` rule). A dead row is REPLACED (a new dict — the
# stored interrupt is the same object as the row) by one that says the
# question was overtaken. The rule: a question row is answerable.
# ════════════════════════════════════════════════════════════════════════════


def question_row_is_live(world, row) -> bool:
    """AAR-8: is this `requires_input` row's question still the marshal's?"""
    marshal = world.get_marshal(str(row.get("marshal") or "")) \
        if hasattr(world, "get_marshal") else None
    if marshal is None:
        return False
    stored = getattr(marshal, "pending_interrupt", None)
    if not isinstance(stored, dict):
        return False
    row_type = row.get("interrupt_type") or row.get("interrupt")
    stored_type = stored.get("interrupt_type") or stored.get("interrupt")
    if row_type and stored_type and row_type != stored_type:
        return False
    if stored_type in STANDALONE_DECISION_TYPES:
        return True
    return bool(getattr(marshal, "strategic_order", None))


def overtaken_question_row(world, row) -> Dict:
    """The honest row that replaces a question no stored interrupt backs."""
    name = str(row.get("marshal") or "")
    marshal = world.get_marshal(name) if hasattr(world, "get_marshal") else None
    order = getattr(marshal, "strategic_order", None) if marshal else None
    where = getattr(marshal, "location", "") if marshal else ""
    if marshal is not None and getattr(marshal, "reinforced_this_turn", False):
        cause = "he answered a colleague's guns"
    else:
        cause = "events overtook it"
    if order is not None:
        tail = (f"{_strategic_command_flavor(order.command_type).capitalize()} "
                f"stands.")
    else:
        tail = "He awaits your next word."
    where_clause = f" and stands at {where}" if where else ""
    return {
        "marshal": name,
        "command": str(row.get("command") or ""),
        "order_status": "overtaken",
        "requires_input": False,
        "destination": str(row.get("destination") or ""),
        "turns_remaining": 0,
        "message": (f"{name}'s question was overtaken this turn — {cause}"
                    f"{where_clause}. {tail}"),
    }


def reconcile_question_rows(world, reports):
    """AAR-8: replace every `requires_input` row whose question the marshal
    no longer holds. Returns a new list; every other row is untouched."""
    if not reports:
        return reports
    out = []
    for row in reports:
        if (isinstance(row, dict) and row.get("requires_input")
                and not question_row_is_live(world, row)):
            out.append(overtaken_question_row(world, row))
        else:
            out.append(row)
    return out


# Aug 8 2026 tutorial live report (TUT-F4a): interrupts raised BY a strategic
# order are meaningless once that order is gone, and a stale one hijacks the
# player's next command — the School of War's own "attack that name" advice
# was consumed as a cannon_fire answer and refused with "no active strategic
# order". The executor's override-cancel clears these WITH the order it kills;
# `last_stand` and `muster_confirm` are standalone player decisions and are
# NEVER cleared this way (dropping them strands the marshal / the attack).
ORDER_BOUND_INTERRUPT_TYPES = frozenset({
    "contact", "contact_bad_odds", "cannon_fire",
    "destination_blocked", "combat_stalemate",
})

# The complement: a decision the player owes a marshal that no order raised
# and no order can retire. `last_stand` (W6-7) and `muster_confirm` (W6-4).
STANDALONE_DECISION_TYPES = frozenset({"last_stand", "muster_confirm"})

# FA-16 (slice 2, Sept 4 2026): a standalone decision stays live. Before the
# slice an order-free parked decision was invisible to the end-turn
# processor, never re-validated, and a fresh order to the cornered marshal
# simply executed over it.

# FA-16 review round (Sept 4 2026, reviews R1-F3 / R2-F1 / R3): the verbs
# that may reach a marshal whose last stand is unanswered. `cancel` names
# the question (FA-N13's graceful arm); the rest are not orders at all.
STANDING_DECISION_EXEMPT_ACTIONS = frozenset(
    {"cancel", "status", "help", "unknown", "debug", "cheat"})

# The P4 rung's futility brake has always been the literal 3; P0 reads it
# too now (FA-N72's non-stub half), so the number lives in one place.
ATTACK_FUTILITY_LIMIT = 3


# ── FA-49: what each button on an interrupt popup COSTS ────────────────────
#
# The cautious cannon-fire ask offers three buttons and states no price, and
# two of them are charged: continuing the order costs 2 trust, abandoning it
# to hold costs 3, and running for the guns is free. Measured over the
# archived campaigns the ask fires 19 times, every other turn per marshal,
# so a player who answers it a dozen times has paid up to 36 trust without a
# figure ever appearing on screen.
#
# ⚠ DERIVED, never a static table. The blocked-path family charges
# `0 if is_first_step else -3` (below), and the three builders that set
# `is_first_step: True` live in `strategic_executor.py` — a hard-coded table
# emitted from this file alone would have printed "−3" on an interrupt that
# charges nothing, which is a NEW shown-vs-applied of exactly the class the
# row exists to close.
# ── FA-S16-D1, RULED September 6, 2026: obeying a standing order is FREE ──
#
# The three prices were `investigate` 0 (ABANDONS the order and marches to
# the guns), `continue_order` −2 (the order STANDS), `hold_position` −3
# (abandons it and does nothing). So obeying was the second-most expensive
# answer and the only free one threw the order away.
#
# ⚠ THE ARGUMENT IS RECURRENCE, NOT INVERSION. "Obedience must not cost more
# than abandonment" does not survive contact with the rest of the game: the
# objection channel charges −10 to insist and pays +3 to defer, so a price
# for having your way is house idiom, and five other arms charge −3 for
# abandoning an order. What indicts THIS number is that it is **the only
# RECURRING trust charge in the game**. The re-ask guard is
# `ignored_turn >= current_turn - 1`, so the same order is asked again every
# second turn, and continuing is the only answer that keeps the order alive
# to be asked again — up to ceil(N/2) payments on ONE standing order.
# Measured on the boot roster: Bernadotte starts at trust 40 and reaches
# `check_redemption_threshold`'s gate on his TENTH act of obedience. A
# one-off overrule charge is idiom. A metronome is not.
#
# It also matches the sibling exactly: `_respond_combat_stalemate` prices
# `continue_order` at 0 with `"order_cleared": False`, same popup family,
# same "Continue as Ordered" label.
#
# ⚠ DISSENT, recorded at the constant. If 0 ever feels wrong, do NOT re-tune
# it. Re-open as **"charge once per ORDER, not once per ask"** — an
# order-scoped latch, which keeps the resentment idiom and kills the bleed,
# at the cost of one serialized field on `StrategicOrder`.
CANNON_FIRE_CONTINUE_TRUST = 0    # FA-S16-D1: obedience is free
CANNON_FIRE_HOLD_TRUST = -3       # abandoning the order to stand still
BLOCKED_PATH_ABANDON_TRUST = -3   # …and 0 when the order has not begun
# FA-S16-D5 (slice 17, Sept 11 2026): the stalemate popup's two paying arms.
# Hold and cancel both abandon a live order after an inconclusive field —
# the price the cannon-fire hold pays. Extracted from the two bare −3
# literals in `_respond_combat_stalemate`, so the quote on the button and
# the charge behind it are ONE number; `repeated_combat` answers through
# the same responder and is quoted alike. Continue is free (FA-S16-D1).
STALEMATE_ABANDON_TRUST = -3
# FA-D6 (slice 17, Phase 2): the treaty's road-home order is literal by
# nature — cannon fire never redirects or interrupts it (before, it was an
# ordinary order, abandoned for any stake battle).
# FA-S17-9 (slice 17, Phase 4): the cold trail is an outcome — a pursuit that loses its quarry
# ends with a verdict — the trail went cold, and where he was making for —
# instead of the bare intelligence refusal the ISSUANCE gate uses for an
# order it never accepted. Measured: emperor-historical turn 13 accepted a
# pursuit on a real sighting and turn 14 cancelled it with the same sentence
# the issuance gate prints, so the player could not tell a refused order from
# an order that had been running.
# FA-S17-13 (slice 17, Phase 4): the peaceful court gets ONE answer for one
# state. A
# hostile verb aimed at a court France is at PEACE with got four different
# replies — `march` named the road ("Secure open borders or declare war to
# pass"), the in-range attack staged the war-purpose declaration, `pursue`
# refused flat with a raw scenario key ("Cannot pursue ArchdukeCharles — not
# at war with Austria", ~70 times across the Phase-3 accept arms), and
# `charge` misstated the cause entirely ("Cannot find target 'Mack' for
# Glorious Charge" — the marshal exists; the war does not). The two dishonest
# arms now read the sentence the march arm already used.


def hostile_verb_at_peace(world, marshal, enemy, verb: str) -> str:
    """FA-S17-13: the one sentence for `verb` aimed at a court at peace.

    Returns '' when the pair IS at war (or the state is unreadable), so a
    caller may use it as the whole predicate. The wording follows the
    movement refusal that already got this right — name the state, name the
    two roads out — and humanizes the marshal's name (NPC-12's class, which
    is why the pursue arm printed `ArchdukeCharles`).
    """
    if enemy is None or marshal is None:
        return ""
    from backend.display_names import humanize_entity_name
    nation = str(getattr(enemy, "nation", "") or "")
    own = str(getattr(marshal, "nation", "") or "")
    if not nation or not own or nation == own:
        return ""
    try:
        if world.is_at_war(own, nation):
            return ""
    except Exception as exc:
        _errors.report(exc, "strategic.hostile_verb_at_peace: world.is_at_war")
        return ""
    key = world._make_diplo_key(own, nation)
    state = str((getattr(world, "diplomatic_states", {}) or {}).get(key, "PEACE"))
    who = humanize_entity_name(getattr(enemy, "name", "") or "")
    if state == "ARMISTICE":
        turns = int((getattr(world, "armistice_cooldowns", {}) or {}).get(key, 1))
        return (f"We hold an armistice with {nation}, Sire — {who} may not be "
                f"touched for {_plural_lv9(int(turns), 'more turn')}. Let it lapse, or break it "
                f"by declaring war.")
    return (f"We are not at war with {nation}, Sire — {who} may not be "
            f"attacked while the peace holds. Declare war on {nation} first, "
            f"or leave him be.")


def _continue_order_verb(command_type) -> str:
    """"…reluctantly ___, ignoring cannon fire at X."

    `_strategic_command_flavor` returns a NOUN phrase and belongs in the
    "abandoning {flavor}" frame; this is its finite-verb sibling for the
    frame where the order CONTINUES. Every value in the flavor map is
    ungrammatical in a verb slot, not merely two of them.
    """
    return {
        "MOVE_TO": "continues his march",
        "PURSUE": "presses the pursuit",
        "HOLD": "holds his position",
        "SUPPORT": "keeps to his reinforcement orders",
    }.get(str(command_type or ""), "obeys his standing order")


def interrupt_option_costs(interrupt: Optional[Dict],
                           world=None) -> Dict[str, int]:
    """The trust price of each option on ONE interrupt, derived from the
    interrupt's own fields.

    Reads `interrupt_type` and `is_first_step` off the dict the builders
    already produce, so it cannot drift from them the way a table beside
    them would. Options that cost nothing are OMITTED rather than reported
    as 0 — a free button should say nothing, not "(trust 0)".
    """
    if not isinstance(interrupt, dict):
        return {}
    # FA-S16-D1: a sovereign pays nothing, so he is quoted nothing.
    # `SovereignTrust.modify` returns 0 and moves nothing, and the QUOTE runs
    # BEFORE the answer, so the applied-delta fix above cannot reach it — the
    # button would still have read "(trust -3)" for an Emperor who cannot be
    # charged. `world` is optional so every existing caller keeps working.
    if world is not None:
        holder = getattr(world, "marshals", {}).get(
            str(interrupt.get("marshal") or ""))
        trust = getattr(holder, "trust", None)
        if trust is not None and type(trust).__name__ == "SovereignTrust":
            return {}
    kind = str(interrupt.get("interrupt_type") or "")
    options = [str(o) for o in (interrupt.get("options") or [])
               if isinstance(o, (str, bytes))]
    first_step = bool(interrupt.get("is_first_step"))
    costs: Dict[str, int] = {}
    if kind == "cannon_fire":
        costs["continue_order"] = CANNON_FIRE_CONTINUE_TRUST
        costs["hold_position"] = CANNON_FIRE_HOLD_TRUST
    elif kind in ("blocked_path", "enemy_contact", "attack_on_arrival"):
        if not first_step:
            for option in ("hold_position", "cancel_order"):
                costs[option] = BLOCKED_PATH_ABANDON_TRUST
    elif kind in ("combat_stalemate", "repeated_combat"):
        # FA-S16-D5: priced from the constant the responder charges.
        for option in ("hold_position", "cancel_order"):
            costs[option] = STALEMATE_ABANDON_TRUST
    return {k: v for k, v in costs.items() if k in options and v}


def last_stand_question_line(marshal) -> str:
    """The ONE sentence every surface uses to name the two answers."""
    return (f"{marshal.name} is cornered at {marshal.location} and awaits "
            f"your word, Sire — 'fight to the last' or 'attempt a breakout'.")


def standing_last_stand_refusal(marshal, action: Optional[str] = None) -> Optional[Dict]:
    """FA-16: the free refusal for ANY order to a marshal whose last stand
    is unanswered, or None when nothing is parked / the verb is exempt.

    Review round (Sept 4 2026). Slice 2 sited this refusal under the
    executor's `should_check_objection`, whose predicate excludes strategic
    commands — the very `march`/`hold`/`pursue` the landing record named as
    its measured defect — and whose action list omits `charge`/`bombard`/
    `garrison`/`unfortify`. Three reviewers reproduced the bypass
    independently: a march overwrote the ask with a `contact_bad_odds`
    question and orphaned the rail row; a co-located pursue ran the attack
    at once and FA-1's "no word came" resolution fired in the PLAYER phase
    on the player's own typed order. The refusal is now one function, read
    by the executor ABOVE the objection predicate for every marshal-bearing
    verb, by the un-addressed general retreat / bare attack / auto-scout
    rosters, and by Berthier's parse-recovery line.
    """
    if marshal is None:
        return None
    if action in STANDING_DECISION_EXEMPT_ACTIONS:
        return None
    pending = standalone_decision(marshal)
    if not pending or pending.get("interrupt_type") != "last_stand":
        return None
    return {
        "success": False,
        "no_action_cost": True,
        "last_stand_pending": True,
        "message": (last_stand_question_line(marshal)
                    + " No other order can reach him until you decide."),
    }


def pending_marshal_decisions(world) -> List[str]:
    """Names of the player's marshals whose last stand is unanswered — the
    question the enemy phase decides FOR him if the turn ends (FA-1).

    Review round (R1-F5): UX23 built the end-turn soft-stop for envoys;
    the marshal had none. Rides beside `pending_lapsing_count` on every
    response so the client can warn before sending `end turn`.
    """
    names: List[str] = []
    for marshal in world.get_player_marshals():
        pending = standalone_decision(marshal)
        if (pending and pending.get("interrupt_type") == "last_stand"
                and marshal.strength > 0
                and not getattr(marshal, "captured_by", "")):
            names.append(marshal.name)
    return sorted(names)


def _province_seen(world, location: str) -> bool:
    """PARTIAL-or-better in the player's intel store (the `get_visible_enemies`
    rule), so a retirement reason never names an unscouted province."""
    try:
        from backend.models.intel import PARTIAL
        return bool(world.get_region_intel(location).visibility_at_least(PARTIAL))
    except Exception as exc:
        _errors.report(exc, "strategic._province_seen: import backend.models.intel")
        return False


def current_besieger(marshal, world, exclude: str = ""):
    """The at-war corps ON or NEXT to `marshal` that the player can see —
    co-located first, then the strongest — or None.

    Review round (R1-F4): a last stand is "fight or break out", not "fight
    MACK". When the man who asked it has drawn off and another stands on
    the marshal, the question is still exactly as live; keying liveness to
    the named enemy retired it, discarded the player's word, and the next
    defeat re-asked — or decided — the identical question.
    """
    region = world.get_region(marshal.location)
    adjacent = set(getattr(region, "adjacent_regions", None) or []) if region else set()
    best = None
    for enemy in world.get_visible_enemies(marshal.nation):
        if enemy.name == exclude:
            continue
        # (`get_visible_enemies` already restricts to courts AT WAR with
        # the marshal's nation and to living corps; only the ground is
        # checked here.)
        if getattr(enemy, "captured_by", ""):
            continue
        if enemy.location != marshal.location and enemy.location not in adjacent:
            continue
        key = (enemy.location == marshal.location, int(enemy.strength), enemy.name)
        if best is None or key > best[0]:
            best = (key, enemy)
    return best[1] if best else None


def muster_is_live(marshal, world, pending: Optional[Dict] = None) -> Tuple[bool, str]:
    """Is a parked muster still the question it was when it was asked?

    Review round (R2-F5): the record said the muster "re-validates itself"
    through the re-issued attack. Half true — a target who marched away
    answered `attack_anyway` with a pursuit refusal ("No intelligence on
    Mack's position"), and a DESTROYED target answered it with an objection
    about a man who no longer exists (objection runs before target
    validation on the re-issue). Same shape as `last_stand_is_live`, same
    retirement copy. A REGION target (a garrison assault) is left to the
    re-issue's own validation.
    """
    from backend.display_names import humanize_entity_name as _hum

    pending = pending or standalone_decision(marshal)
    if not pending or pending.get("interrupt_type") != "muster_confirm":
        return False, "no muster is pending"
    if marshal.strength <= 0 or getattr(marshal, "captured_by", ""):
        return False, f"{marshal.name} no longer stands in the field"
    target_key = pending.get("target") or ""
    target = world.get_marshal(target_key) if target_key else None
    if target is None and target_key and world.get_region(target_key) is not None:
        return True, ""
    label = _hum(target_key) if target_key else "the enemy"
    if (target is None or getattr(target, "strength", 0) <= 0
            or getattr(target, "captured_by", "")):
        return False, f"{label} no longer stands in the field"
    if not world.is_at_war(marshal.nation, target.nation):
        return False, f"we are no longer at war with {target.nation}"
    # DDB-X23 (Pre-Deploy S13b part 3, found by DDB-R2's sweep): the parked
    # attack is still live while the target stands within the LEAD's reach —
    # the attack's own range check (`movement_range`), not adjacency: a
    # cavalryman's committed charge two provinces off was retired as "marched
    # away" from a muster that had not moved.
    try:
        _dist = world.get_distance(marshal.location, target.location)
    except Exception as exc:
        _errors.report(exc, "strategic.muster_is_live: world.get_distance")
        _dist = None
    _reach = int(getattr(marshal, "movement_range", 1) or 1)
    if (target.location != marshal.location
            and (_dist is None or _dist < 0 or _dist > _reach)):
        # Fog-honest: name the province only if the player can see it.
        if _province_seen(world, target.location):
            return False, f"{label} has marched to {target.location}"
        return False, f"{label} has slipped out of contact"
    if target.name not in {m.name for m in world.get_visible_enemies(marshal.nation)}:
        return False, f"{label} has slipped out of contact"
    return True, ""


def standalone_decision(marshal) -> Optional[Dict]:
    """The parked player decision on `marshal`, or None.

    A decision is the interrupt dict itself when its type is standalone
    (never order-bound). Order-bound interrupts return None here: they are
    `clear_order_bound_interrupt`'s business, not this seam's.
    """
    pending = getattr(marshal, "pending_interrupt", None)
    if (isinstance(pending, dict)
            and pending.get("interrupt_type") in STANDALONE_DECISION_TYPES):
        return pending
    return None


def last_stand_is_live(marshal, world, pending: Optional[Dict] = None) -> Tuple[bool, str]:
    """Is a parked last stand still the question it was when it was asked?

    FA-16 (slice 2, Sept 4 2026). The ask is raised at one moment — beaten,
    cornered at a province, by a named enemy — and it used to be answered
    whenever the player got round to it, against whatever that enemy was
    doing by then. Measured: Ney's turn-16 question was answered on turn 22
    with "fight to the last", and `_resolve_last_stand_fight` bled Archduke
    Charles by 7,500 men from Milan — NOT adjacent to Ney — before taking
    Ney prisoner in a province the enemy had long since left.

    A question stays live only while every premise holds: the marshal still
    stands, at the province he was cornered in; the enemy who cornered him
    still stands, is still an enemy, and is still ON him or NEXT to him.
    When any premise fails the caller retires the question with the reason,
    and the marshal simply awaits orders — the road opened by itself.

    Returns (live, reason) where `reason` is the player-facing clause
    explaining why the question is overtaken (empty when live).
    """
    from backend.display_names import humanize_entity_name as _hum

    pending = pending or standalone_decision(marshal)
    if not pending or pending.get("interrupt_type") != "last_stand":
        return False, "no last stand is pending"
    if marshal.strength <= 0 or getattr(marshal, "captured_by", ""):
        return False, f"{marshal.name} no longer stands in the field"
    asked_at = pending.get("location")
    if asked_at and asked_at != marshal.location:
        return False, f"{marshal.name} has marched clear of {asked_at}"
    enemy_key = pending.get("enemy") or ""
    enemy = world.get_marshal(enemy_key) if enemy_key else None
    enemy_label = _hum(enemy_key) if enemy_key else "the enemy"
    region = world.get_region(marshal.location)
    adjacent = set(getattr(region, "adjacent_regions", None) or []) if region else set()
    reason = ""
    if (enemy is None or getattr(enemy, "strength", 0) <= 0
            or getattr(enemy, "captured_by", "")):
        reason = f"{enemy_label} no longer stands in the field"
    elif not world.is_at_war(marshal.nation, enemy.nation):
        reason = f"we are no longer at war with {enemy.nation}"
    elif enemy.location != marshal.location and enemy.location not in adjacent:
        # Fog-honest (review round): `get_marshal` is omniscient, and the
        # reason used to name a province the player had never scouted.
        reason = (f"{enemy_label} has drawn off to {enemy.location}"
                  if _province_seen(world, enemy.location)
                  else f"{enemy_label} has drawn off out of sight")
    if not reason:
        return True, ""
    # Review round (R1-F4): the man who asked it is gone, but the question
    # is about the marshal's OWN fate — if another at-war corps stands on
    # or beside him, it is exactly as live, keyed to that corps now.
    besieger = current_besieger(marshal, world, exclude=enemy_key)
    if besieger is not None:
        pending["enemy"] = besieger.name
        pending["enemy_nation"] = besieger.nation
        return True, ""
    return False, reason


def pursue_known_location(world, marshal, enemy):
    """NPC-5: where the ORDER-GIVER believes the quarry is.

    Fog for the player, live truth for the AI. The gate on `player_nation`
    is load-bearing, not a courtesy: enemy planners are deliberately
    omniscient throughout, and routing them through the PLAYER's intel store
    would both blind them and make an AI's pursuit depend on what France
    happens to have scouted.

    Returns None when the player has never seen him.

    THE SINGLE SOURCE, and it lives here rather than on the executor for the
    reason NPC-2 already made about `clear_order_bound_interrupt`: the first
    cut of this fix corrected ONE of five destination-resolution sites, and
    the four it missed are all in this module's per-turn processor — the
    HOTTER path, run on every turn of a pursuit. Measured before the lift: a
    player's pursuit was re-plotted to a province his intel called
    `unknown`, because the reroute read the quarry's true location. Five
    copies of a rule is how the rule dies.

    RR6-X3: "where the player believes he is" is ONE rule, the desk's and the
    map's — `intel_surfaces.last_seen` (in sight now, else the newest sighting,
    the dialog's included). The order used to read the store's snapshots alone
    and answered "No intelligence" one line after the desk placed the man.
    """
    if enemy is None:
        return None
    if marshal.nation != getattr(world, "player_nation", None):
        return enemy.location
    from backend.game_logic.intel_surfaces import last_seen
    seen = last_seen(world, marshal.nation, enemy.name)
    return seen["location"] if seen else None


# ── FA slice 5 "The Road Law" (September 4, 2026) ─────────────────────────
# Four marching verbs × two seams (issuance in strategic_executor.py, the
# per-turn tick here) each owned a private copy of route-plotting, and only
# the per-turn `_get_personality_aware_path` obeyed the movement law (PF-8's
# `passable_for`). Measured on the shipped board: issuance plotted the
# terrain-cheapest road through a neutral's closed frontier, charged 2 AP and
# refused the first hop silently (FA-13); a route whose last leg the Royal
# Navy holds SHUT was accepted with a route and no warning (FA-46); HOLD
# re-plotted raw every turn, discarding every reroute (FA-N11) and dying
# "Cannot reach X" past a closed border with a legal all-French corridor on
# the map (FA-N12/FA-N49); SUPPORT re-stalled "could not move toward" forever
# (FA-N41). `plot_route` is the ONE ladder every seam plots by;
# `issuance_road_refusal` reads its verdict before an AP is charged;
# `_stall_verdict` is PF-8's stall idiom, one copy for MOVE_TO/HOLD/SUPPORT.
# The rules: issuance plots lawful-first and refuses at 0 AP; the three
# re-plots and the compromise obey the law; `_get_personality_aware_path`
# delegates (one seam); HOLD keeps `order.path` and its stall speaks; SUPPORT
# reroutes-or-breaks with the reason; a road whose first step is not adjacent
# re-plots; a per-hop step never mints a NEW order.
# CRT-11 / RS-8 rider (P4, Oct 3, 2026): an EXPLICIT order's bad-odds
# interrupt names the muster too — the PC-8 note the inferred modal has
# carried since Aug 3. The marshal's own read stays solo. False = the
# bare "Odds unfavorable" line, as shipped.
THE_EXPLICIT_INTERRUPT_NAMES_THE_MUSTER = True


def region_is_adjacent(world, here: str, there: str) -> bool:
    """One road-step: `there` is walkable from `here` (sea links included —
    the registry's `adjacent` IS walkability)."""
    region = world.get_region(here) if here else None
    return bool(region) and there in (getattr(region, "adjacent_regions", None) or [])


def enemy_occupied_regions(world, nation: str, marshal=None,
                           fog_aware: bool = False) -> List[str]:
    """Provinces with an enemy of `nation` standing on them — fog-honest for
    the player (PARTIAL+ only), omniscient for the AI (Session 34B). ONE
    source: the processor's cautious avoid-set and the executor's issuance
    scan (which used to duplicate this loop inline) both read it."""
    from backend.models.intel import FULL, PARTIAL
    if marshal is not None and not fog_aware:
        fog_aware = (marshal.nation == world.player_nation)
    found = []
    for region_name in world.regions:
        if fog_aware:
            intel = world.get_region_intel(region_name)
            if intel.visibility not in (FULL, PARTIAL):
                continue
        if world.get_enemies_in_region(region_name, nation):
            found.append(region_name)
    return found


def plot_route(world, marshal, destination: str, *, use_weighted: bool,
               avoid_regions=None, avoid_is_law: bool = False,
               want_verdict: bool = False):
    """THE road-plotting seam. Returns ``(path_without_start, verdict)``.

    The ladder — a PLAYER corps prefers a corridor it may lawfully walk (own,
    allied, open-border or at-war soil, `_region_passable_for`); the AI keeps
    omniscient routing (`passable_for=None`, `_pf` is None):

        avoid + lawful → lawful → terrain-only            (avoid_is_law False)
        avoid + lawful → avoid + terrain-only             (avoid_is_law True:
                                                           a REROUTE must still
                                                           avoid what it fled)

    The terrain-only fallback keeps PF-8's contract — the order still forms
    and the stall seam says why — and is what `issuance_road_refusal` reads
    to refuse BEFORE an AP is charged. `verdict` (player only, on request)
    describes the road actually returned, so shown = applied:

        legal · blocker_region / blocker_controller (the first closed
        intermediate) · closed_destination · naval_leg / naval_check (the
        first sea leg `crossing_check` refuses — SHUT, or NV-4's defended
        shore; the pathfinders are edge-blind to sail).
    """
    pathfinder = world.find_weighted_path if use_weighted else world.find_path
    player = marshal.nation == world.player_nation
    _pf = marshal.nation if player else None
    # S14G-33 / S14G-X159 (Pre-Deploy S14h part 2, October 26, 2026): EVERY
    # rung names the corps's nation as the MOVER, the AI's omniscient road
    # (`_pf` None) and the player's terrain-only fallback included, so a TIE
    # between roads of one length goes to own or allied soil
    # (`WorldState.foreign_soil_edge_cost`, the one seam) on both sides - the
    # PF-8 lawful filter (`passable_for`) stays the player's alone. Held down
    # (the seam at 0.0) every road is today's, byte for byte.
    _mover = marshal.nation
    avoid = list(avoid_regions or [])
    path = None
    if avoid_is_law and a_road_round_keeps_to_open_frontiers():
        # BA2-X10: a road ROUND a corps is lawful or it is no road — for a
        # court too (`_region_passable_for` is the move's own rule, asked of
        # any nation), and with no terrain-only rung behind it.
        path = pathfinder(marshal.location, destination, avoid_regions=avoid,
                          passable_for=_mover, mover_nation=_mover)
        if not path:
            return None, None
        road = [r for r in path if r != marshal.location]
        if not want_verdict or not player:
            return road, None
        return road, road_verdict(world, marshal, destination, road)
    if avoid:
        path = pathfinder(marshal.location, destination,
                          avoid_regions=avoid, passable_for=_pf, mover_nation=_mover)
    if not path and not avoid_is_law:
        path = pathfinder(marshal.location, destination, passable_for=_pf,
                          mover_nation=_mover)
    if not path and _pf:
        if avoid_is_law:
            path = pathfinder(marshal.location, destination, avoid_regions=avoid,
                              mover_nation=_mover)
        else:
            path = pathfinder(marshal.location, destination, mover_nation=_mover)
    if not path:
        return None, None
    road = [r for r in path if r != marshal.location]
    if not want_verdict or not player:
        return road, None
    return road, road_verdict(world, marshal, destination, road)


def road_verdict(world, marshal, destination: str, road) -> Dict:
    """`plot_route`'s verdict on a plotted road (player only) — the first
    closed intermediate, the closed destination, the first barred sea leg.
    CC-3: ONE body for the single road and `march_roads`' every-destination
    pass."""
    nation, here = marshal.nation, marshal.location
    blocker = next((r for r in road[:-1]
                    if not world._region_passable_for(
                        r, nation, mover_location=here)), None)
    blocker_region = world.regions.get(blocker) if blocker else None
    naval_leg = None
    naval_check = None
    if getattr(world, "fleets", None):
        # Row FUN, FUN-5: a strait is a crossing the gate judges too.
        from backend.game_logic.naval import crossing_check, is_gated_crossing
        prev = here
        for step in road:
            if is_gated_crossing(world, prev, step):
                check = crossing_check(
                    world, nation, prev, step,
                    mover_strength=int(getattr(marshal, "strength", 0) or 0))
                if not check.get("allowed", True):
                    naval_leg, naval_check = (prev, step), check
                    break
            prev = step
    # A march to where a VISIBLE enemy stands is an attack in the making, not
    # an entry — the first-step-blocked flow owns it (aggressive fights,
    # cautious asks), whatever flag flies over the province. Fog decides
    # visibility (`get_visible_enemies_in_region`, PARTIAL+): an unseen enemy
    # on closed soil neither opens the road nor leaks by opening it.
    closed_destination = (
        not world._region_passable_for(destination, nation, mover_location=here)
        and not world.get_visible_enemies_in_region(destination, nation))
    verdict = {
        "legal": blocker is None,
        "blocker_region": blocker,
        "blocker_controller": ((blocker_region.controller if blocker_region else None)
                               or "neutral"),
        "closed_destination": closed_destination,
        "naval_leg": naval_leg,
        "naval_check": naval_check,
    }
    return verdict


def issuance_road_refusal(world, marshal, destination: str, strategic_type: str,
                          verdict) -> Optional[Dict]:
    """Read `plot_route`'s verdict at ISSUANCE and refuse, at 0 AP, what the
    per-turn march would only have stalled on a turn later (player only):

    * a MOVE_TO/HOLD whose DESTINATION is closed soil (the tactical `move`
      already refused this — the strategic verb accepted it, marched a turn
      and died "Cannot reach X");
    * no lawful corridor at all (S5-D2's own refusal, in its own words);
    * a sea leg the crossing gate refuses (FA-46 — a route "→ London" with
      the Royal Navy at 1.9× used to be announced with no naval word in it).
    """
    if verdict is None or marshal.nation != world.player_nation:
        return None
    if strategic_type in ("MOVE_TO", "HOLD") and verdict.get("closed_destination"):
        region = world.regions.get(destination)
        controller = (getattr(region, "controller", None) or "neutral")
        state = world.get_diplomatic_state(marshal.nation, controller)
        return {
            "success": False,
            "message": closed_border_sentence(destination, controller, state),
            "blocked_diplomatic": controller,
            "blocked_state": state,
            "variable_action_cost": 0,
        }
    if not verdict.get("legal", True):
        return no_open_road_refusal(world, marshal.nation, destination,
                                    verdict.get("blocker_region"),
                                    verdict.get("blocker_controller") or "neutral")
    check = verdict.get("naval_check")
    if check is not None:
        leg = verdict.get("naval_leg") or ("", "")
        return {
            "success": False,
            "message": check.get("message") or (
                # FUN5-61: the closed crossing in the map's words
                f"The crossing from {leg[0]} to {leg[1]} is closed to our "
                f"armies — an enemy fleet holds the water on the road to "
                f"{destination}."),
            "blocked_naval": check.get("coverer"),
            "naval_ratio": check.get("ratio"),
            # Row FUN, FUN-1: the leg and its verdict, so the order card can
            # offer the landing that crosses it as a button.
            "naval_leg": [str(leg[0] or ""), str(leg[1] or "")],
            "naval_verdict": str(check.get("verdict") or ""),
            # Row FUN, FUN-5: a strait is crossed like a river — its card
            # offers no landing (`main.py`'s march quote reads this).
            "naval_kind": str(check.get("kind") or ""),
            "variable_action_cost": 0,
        }
    return None


def closed_border_sentence(destination: str, controller: str, state: str) -> str:
    """Row FUN, FUN-1 (November 25, 2026): the ONE plain sentence for a march
    into a court's closed soil — the typed move and the march order read it.
    It used to read "(diplomatic state: PEACE). Open borders or higher
    required" — the engine's own key and no word of where to get them."""
    shown = _court_in_sentence(controller)
    if str(state or "").upper() == "ARMISTICE":
        # The review (FUN-1, lane B): open borders is proposed only from PEACE;
        # under an armistice the way through is the peace itself, or war.
        return (f"Cannot enter {destination} — it belongs to {shown}, and the "
                f"armistice keeps our armies out of their land until it becomes "
                f"a peace, or until we declare war again.")
    return (f"Cannot enter {destination} — it belongs to {shown}, whose border "
            f"is closed to our armies while we are at peace. Ask {shown} for "
            f"open borders in Diplomacy, or declare war to pass.")


def _court_in_sentence(controller: str) -> str:
    from backend.display_names import display_nation_in_sentence
    return (display_nation_in_sentence(controller)
            if controller and controller != "neutral" else "a neutral court")


def border_can_be_opened(state: str) -> bool:
    """Row FUN, FUN-1: open borders is proposed from PEACE only
    (`diplomacy.validate_transition`) — the card offers it only then."""
    return str(state or "PEACE").upper() == "PEACE"


def no_open_road_refusal(world, nation: str, destination: str, blocker,
                         blk_ctrl: str) -> Dict:
    """Row FUN, FUN-1 (November 25, 2026): the ONE refusal for a road that
    crosses a court's closed border — the march order's issuance, the road law
    (`_march_road_from_path`) and the strategic executor read it (it was three
    copies of "…'s closed frontier at … Secure passage", the court's raw key
    and the old "Sire"). It names the court so the card can offer its
    open-borders proposal (`blocked_diplomatic`, with `blocked_state`)."""
    state = (world.get_diplomatic_state(nation, blk_ctrl)
             if blk_ctrl and blk_ctrl != "neutral" else "PEACE")
    shown = _court_in_sentence(blk_ctrl)
    way = (f"Ask {shown} for open borders in Diplomacy, declare war, or name a "
           f"province we can reach." if border_can_be_opened(state) else
           f"The armistice keeps us out until it becomes a peace; declare war, "
           f"or name a province we can reach.")
    return {
        "success": False,
        "message": (f"There is no open road to {destination} — every route "
                    f"crosses the closed border of {shown} at {blocker}. {way}"),
        "blocked_diplomatic": blk_ctrl if blk_ctrl and blk_ctrl != "neutral" else None,
        "blocked_state": state,
        "variable_action_cost": 0,
    }


# ════════════════════════════════════════════════════════════════════════════
# SR-2e CRT-4 (Score Mandate, September 26, 2026) — THE ROAD LAW IS READ WHERE
# IT IS QUOTED AND WHERE IT IS TAKEN.
#
# Measured at `POST /command` on the shipped boot (1,000 cells): the desk's
# `can Davout reach London` answered "Yes, Sire — … in 6 turns" across the
# crossing the Royal Navy bars, and so on for 33 destinations × all 8 French
# marshals (21 closed frontiers, 12 sea legs) — it asked `find_path`, which
# checks neither the destination nor the water, while the march plots
# lawful-first and reads `issuance_road_refusal`. Its turn count was the road's
# province count, blind to the march's own clock (the first `range` steps are
# taken on the order, the issuing turn's tick is skipped, then `range` a
# turn): 126 of 472 accepted marches misquoted (Murat → Orleanais "2", arrives
# on the order). And `move to <X>` — the march one verb over — let a cautious
# marshal OBJECT to a crossing the march refuses free (the objection battery
# asked only the direct-pair probe).
#
# ONE road reader (`march_road`), ONE state reader (`march_state_refusal`),
# ONE arrival law (`march_turns`); the strategic executor, the `move to`
# belt, the pre-objection battery and the desk all read them.
# ════════════════════════════════════════════════════════════════════════════


def march_road(world, marshal, dest: str, strategic_type: str = "MOVE_TO"):
    """CRT-4: the road `<marshal>, march to <dest>` would walk, and its
    refusal — `(road, refusal, kind)`: `road` is the provinces ahead (his own
    stripped), `refusal` the dict the march returns (None when it would
    march), `kind` one of None / "no_path" / "road" / "closed_frontier".

    The strategic issuance's own steps, in its order: the weighted road for a
    march or a hold, the cautious man's avoid-set, `plot_route`'s lawful-first
    ladder (the verdict read for the player only), `issuance_road_refusal`,
    and S5-D2's closed-frontier refusal. PURE (reads the world, writes
    nothing)."""
    use_weighted = strategic_type in ("MOVE_TO", "HOLD")
    avoid = None
    if getattr(marshal, "personality", "") == "cautious":
        avoid = enemy_occupied_regions(world, marshal.nation, marshal=marshal)
    path, verdict = plot_route(
        world, marshal, dest, use_weighted=use_weighted, avoid_regions=avoid,
        want_verdict=(marshal.nation == world.player_nation))
    finder = world.find_weighted_path if use_weighted else world.find_path
    return _march_road_from_path(
        world, marshal, dest, strategic_type, path, verdict,
        lambda: bool(finder(marshal.location, dest, passable_for=marshal.nation)))


def march_roads(world, marshal, strategic_type: str = "MOVE_TO"):
    """CC-3 "Select, click, Enter" (row CC, Rule 8): `march_road` for EVERY
    province at once — ``{dest: (road, refusal, kind)}`` — the map's ETA tint
    for a selected corps. `plot_route`'s ladder is run as ONE pathfinding
    pass per rung (`WorldState.weighted_paths_from`) instead of a search per
    destination, and the cautious man's avoid-set is computed ONCE; the
    verdict and the refusals are `march_road`'s own bodies
    (`road_verdict`, `_march_road_from_path`). Weighted roads only (a march or
    a hold). PURE. Pinned equal to `march_road` for every province in
    `tests/test_cc3_select_click_enter.py`."""
    if strategic_type not in ("MOVE_TO", "HOLD"):
        raise ValueError("march_roads plots weighted roads only (a march or a hold)")
    player = marshal.nation == world.player_nation
    pf = marshal.nation if player else None
    here = marshal.location
    avoid = []
    if getattr(marshal, "personality", "") == "cautious":
        avoid = list(enemy_occupied_regions(world, marshal.nation, marshal=marshal) or [])
    # `plot_route`'s ladder (avoid_is_law False): avoid + lawful → lawful →
    # terrain-only; the first rung that reaches a province gives its road.
    # S14G-X159: `plot_route`'s mover on every rung (the same tie rule).
    mover = marshal.nation
    rungs = []
    if avoid:
        rungs.append(world.weighted_paths_from(here, avoid_regions=avoid, passable_for=pf,
                                               mover_nation=mover))
    rungs.append(world.weighted_paths_from(here, passable_for=pf, mover_nation=mover))
    if pf:
        rungs.append(world.weighted_paths_from(here, mover_nation=mover))
    # The closed-frontier check's lawful search (`passable_for` = his nation):
    # the lawful rung itself for the player; never asked for anyone else.
    lawful = {"roads": rungs[-2] if pf else None}

    def lawful_road_exists(dest):
        if lawful["roads"] is None:
            lawful["roads"] = world.weighted_paths_from(here, passable_for=marshal.nation)
        return bool(lawful["roads"].get(dest))

    out = {}
    for dest in world.regions:
        path = None
        for rung in rungs:
            path = rung.get(dest)
            if path:
                break
        road = [r for r in path if r != here] if path else None
        verdict = road_verdict(world, marshal, dest, road) if road and player else None
        out[dest] = _march_road_from_path(
            world, marshal, dest, strategic_type, road, verdict,
            lambda d=dest: lawful_road_exists(d))
    return out


def _march_road_from_path(world, marshal, dest: str, strategic_type: str,
                          path, verdict, lawful_road_exists):
    """`march_road` after the road is plotted — the no-path refusal, the
    issuance refusal on the verdict, S5-D2's closed frontier. ONE body for the
    single road and `march_roads`. `path` is `plot_route`'s road (his own
    province stripped); `lawful_road_exists()` asks for a road through lawful
    soil only (called only where the road crosses closed soil)."""
    if not path:
        return None, {
            "success": False,
            "message": f"No path from {marshal.location} to {dest}.",
        }, "no_path"
    road = [r for r in path if r != marshal.location]
    if verdict is not None:
        refusal = issuance_road_refusal(world, marshal, dest, strategic_type,
                                        verdict)
        if refusal is not None:
            return None, refusal, "road"
    if marshal.nation == world.player_nation and road and any(
            r != dest and not world._region_passable_for(
                r, marshal.nation, mover_location=marshal.location)
            for r in road):
        if not lawful_road_exists():
            blocker = next(
                r for r in road
                if r != dest and not world._region_passable_for(
                    r, marshal.nation, mover_location=marshal.location))
            blk = world.regions.get(blocker)
            blk_ctrl = blk.controller if blk else "neutral"
            # Row FUN, FUN-1 (the review's sibling sweep): the one refusal
            return None, no_open_road_refusal(world, marshal.nation, dest, blocker,
                                              blk_ctrl or "neutral"), "closed_frontier"
    return road, None, None


def nearest_lawful_marcher(world, dest: str, *, strategic_type: str = "MOVE_TO"):
    """RS-11 (Oct 3, 2026): the marshal of ours with the shortest road the
    march law allows to ``dest`` — ``(marshal, road, None)`` — or, when no
    corps can march there, ``(None, None, refusal)`` with the first refusal
    `march_road` gave (the closest man's). Reads `march_road` (CRT-4's ONE
    issuance reader) for every field marshal standing, free and elsewhere;
    ties keep the roster's order. PURE."""
    best = None
    first_refusal = None
    for marshal in world.get_player_marshals():
        if getattr(marshal, "captured_by", "") or int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        if marshal.location == dest:
            continue
        road, refusal, _kind = march_road(world, marshal, dest, strategic_type)
        if road is None:
            if first_refusal is None and refusal is not None:
                first_refusal = refusal
            continue
        if best is None or len(road) < len(best[1]):
            best = (marshal, road)
    if best is None:
        return None, None, first_refusal
    return best[0], best[1], None


# CRT-9 (RS-4 / CQ-28): the fortified and drill-locked arms of the state
# probe. False restores the pre-slice probe (and the taken-and-stalled march).
THE_STATE_SPEAKS_FIRST = True


def march_state_refusal(world, marshal) -> Optional[str]:
    """CRT-4: why `<marshal>, march to <X>` would be refused before any road
    is read — the executor's own sentences (recovering, broken, engaged) and
    the action pre-check's figures. None when the order would be taken. PURE."""
    from backend.display_names import humanize_entity_name, plural
    if (marshal.in_retreat_recovery()):
        turns_left = max(1, int(getattr(marshal, 'retreat_recovery', 0) or 0))
        return (f"{marshal.name} is recovering from retreat "
                f"({plural(int(turns_left), 'turn')} remaining) and cannot "
                f"accept strategic orders.")
    if getattr(marshal, 'broken', False):
        return (f"{marshal.name}'s army is broken and cannot accept strategic "
                f"orders. Rally them first.")
    # RS-4 / CQ-28 — CRT-9 "the state speaks first" (SF-CMD-1 part (ii),
    # Oct 3, 2026): the fortified and drill-locked arms the probe lacked. A
    # fortified corps took a march it could never make (2 actions, "could
    # not advance" every turn, the ledger holding it forever); a drill-
    # locked one took a standing order the lock refuses to every tactical
    # order. Refused free at issuance, by the executor's own words.
    if THE_STATE_SPEAKS_FIRST:
        if getattr(marshal, 'fortified', False):
            return (f"{humanize_entity_name(marshal.name)} is fortified at "
                    f"{marshal.location} and cannot march from his works — "
                    f"'{humanize_entity_name(marshal.name)}, unfortify' first.")
        if getattr(marshal, 'drilling_locked', False) or getattr(marshal, 'drilling', False):
            return (f"{humanize_entity_name(marshal.name)} is locked in drill "
                    f"exercises this turn and cannot receive a standing order.")
    enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
    if enemies_here:
        names = ", ".join(humanize_entity_name(e.name) for e in enemies_here)
        return (f"{humanize_entity_name(marshal.name)} is engaged with {names} "
                f"and cannot begin a strategic march. Deal with the "
                f"engagement first.")
    need = int(marshal.strategic_order_ap(order_type="MOVE_TO"))
    have = int(getattr(world, "actions_remaining", 0) or 0)
    if have < need:
        if have <= 0:
            return f"a march costs {plural(need, 'action')} and none remain today."
        return (f"a march costs {plural(need, 'action')} and only "
                f"{plural(have, 'action')} {'remains' if have == 1 else 'remain'} "
                f"today.")
    return None


def march_turns(road_len: int, movement_range: int) -> int:
    """CRT-4: end turns until a march just ordered stands at its end. The
    order itself takes the first `range` provinces, the issuing turn's tick
    is skipped (its first step is already taken), then `range` a turn:
    0 when the road is within reach, else 1 + ceil((L − r) / r). Measured
    against the driven arrival on a quiet board: 32 of 32."""
    length = max(0, int(road_len))
    reach = max(1, int(movement_range or 1))
    if length <= reach:
        return 0
    return 1 + -(-(length - reach) // reach)


# ════════════════════════════════════════════════════════════════════════════
# S14E-22 (Pre-Deploy S14f part 2, October 25, 2026) — A DETOUR IS SAID BEFORE
# IT IS WALKED.
#
# The DD-B conquest run (turn 19, action 424): "Soult, march to Vienna" with
# Bohemia and Dresden Austrian under the truce was accepted at once and the
# reply printed "Route: Berlin → Brandenburg → Posen → Silesia → Podolia →
# Moravia → Vienna" only afterwards — six provinces through two foreign courts
# for a direct road of two, one action spent and a step already walked.
# `march_road` plots the lawful corridor (the PF-8 ladder) and refuses only a
# closed destination, no corridor at all or a barred sea leg; a long or
# foreign-soil detour passed unflagged. Previews existed on other roads (the
# desk, the province panel, the map card) but the typed order — the one verb
# that commits — said nothing.
#
# `march_detour_reading` is the ONE reader: the typed order's free ask
# (`strategic_executor.march_detour_ask`, on the pursuit ask's clarification
# channel) and the march quote's `detour` rider print its sentence, so what is
# asked is what the card said. PURE; the player's corps only (Golden Rule 5 —
# the AI's omniscient routing is a different road and is not read here).
# ════════════════════════════════════════════════════════════════════════════

# The lawful road must run at least this many times the direct road to ask on
# length alone (the row: "at least twice the direct road").
DETOUR_ASKS_AT_TIMES_THE_DIRECT_ROAD = 2

# Soil a corps may cross without it being a foreign court's gift: its own, an
# ally's, a satellite's, and an enemy's (the war is the reason it is there).
_OWN_ALLIED_OR_ENEMY_SOIL = ("WAR", "ALLIANCE", "DEFENSIVE_ALLIANCE", "VASSAL")


def march_detour_reading(world, marshal, dest: str, road,
                         strategic_type: str = "MOVE_TO") -> Optional[Dict]:
    """S14E-22: the detour a lawful `road` to `dest` makes round a direct road
    the diplomacy shuts — or None when the march is not a detour worth asking
    about. `road` is `march_road`'s road (his own province stripped).
    `strategic_type` names the order whose road it is (S14E-X87): the direct
    road is plotted by the finder the issuance itself uses — weighted for a
    march or a hold, breadth-first for a support, a follow or a pursuit
    (`march_road`'s own choice) — so the same order reads the same way.

    A detour when the DIRECT road (the order's own finder, diplomacy-blind)
    crosses a province the corps may not enter (the first such province is
    `via`) and the lawful road is not that road. It asks when the lawful road
    is at least
    `DETOUR_ASKS_AT_TIMES_THE_DIRECT_ROAD` times the direct, or when it leaves
    own and allied soil — crosses (or ends on) soil of a court that is not
    ours, an ally, a vassal or an enemy at war (an open-borders or
    non-aggression court). A cautious man's own going-round-the-enemy is not
    the diplomacy's detour: an OPEN direct road never reads here.

    Returns `{via, closed_by, state, direct, lawful, turns, courts, foreign}`
    with `courts` the courts of the road's intermediate provinces (not ours,
    in order) and `foreign` the open-borders courts it crosses."""
    nation = getattr(marshal, "nation", None)
    if not nation or nation != getattr(world, "player_nation", None) or not road:
        return None
    here = marshal.location
    finder = (world.find_weighted_path if strategic_type in ("MOVE_TO", "HOLD")
              else world.find_path)
    direct = finder(here, dest)
    if not direct:
        return None
    direct = [r for r in direct if r != here]
    road = list(road)
    if not direct or direct == road:
        return None
    via = next((r for r in direct[:-1]
                if not world._region_passable_for(r, nation, mover_location=here)), None)
    if via is None:
        return None
    closed_region = world.regions.get(via)
    closed_by = (getattr(closed_region, "controller", None) or "")

    def _controller(name):
        region = world.regions.get(name)
        return getattr(region, "controller", None) or ""

    courts: List[str] = []
    for name in road[:-1]:
        holder = _controller(name)
        if holder and holder != nation and holder not in courts:
            courts.append(holder)
    foreign: List[str] = []
    for name in road:
        holder = _controller(name)
        if (holder and holder != nation and holder not in foreign
                and world.get_diplomatic_state(nation, holder) not in _OWN_ALLIED_OR_ENEMY_SOIL):
            foreign.append(holder)
    long_enough = len(road) >= DETOUR_ASKS_AT_TIMES_THE_DIRECT_ROAD * len(direct)
    if not (long_enough or foreign):
        return None
    return {
        "via": via,
        "closed_by": closed_by,
        "state": (world.get_diplomatic_state(nation, closed_by) if closed_by else "PEACE"),
        "direct": int(len(direct)),
        "lawful": int(len(road)),
        "turns": int(march_turns(len(road), getattr(marshal, "movement_range", 1))),
        "courts": courts,
        "foreign": foreign,
    }


def march_detour_sentence(dest: str, reading: Dict) -> str:
    """S14E-22: the detour in the order's own words — "The direct road to
    Vienna via Dresden is closed by the truce with Austria; the lawful road is
    6 provinces, 6 turns, through Prussia and Russia." (a road that arrives
    this very turn says so instead of a clock). The ask appends its question
    and the march quote carries the sentence as the `detour` rider."""
    from backend.display_names import display_nation, humanize_entity_name
    court = display_nation(reading["closed_by"]) if reading["closed_by"] else "a closed court"
    if reading["state"] == "ARMISTICE":
        shut = f"closed by the truce with {court}"
    else:
        shut = f"closed — {court} keeps its frontier shut"
    turns = int(reading["turns"])
    clock = "he arrives this turn" if turns <= 0 else _plural_lv9(turns, "turn")
    names = [display_nation(c) for c in reading["courts"]]
    if not names:
        through = ""
    elif len(names) == 1:
        through = f", through {names[0]}"
    else:
        through = f", through {', '.join(names[:-1])} and {names[-1]}"
    return (f"The direct road to {humanize_entity_name(dest)} via "
            f"{humanize_entity_name(reading['via'])} is {shut}; the lawful road is "
            f"{_plural_lv9(int(reading['lawful']), 'province')}, {clock}{through}.")


# ════════════════════════════════════════════════════════════════════════════
# S14G-11 (Pre-Deploy S14h part 1, October 26, 2026) — GUARDED GROUND IS SAID
# BEFORE IT IS CROSSED.
#
# The DD-B conquest run (turn 10, action 251): "Soult, march to Flanders"
# answered "Route: Dresden → Berlin → Brunswick → Amsterdam → Flanders" and
# said nothing else; Prussia had taken up Armed Neutrality the same turn, and
# on turn 13 "Prussia seethes: France's columns cross Brunswick in defiance of
# its declared neutrality" — −25 (the Ansbach trap, NATION_AGENDAS_SPEC §5.9),
# the relation at −32, a courting mission undone, an Open Borders signed on turn
# 2 notwithstanding (it is not an exemption: the trap reads war, armistice,
# alliance, lord and client, and one's own soil — `agendas.guarded_provinces_for`).
# `march_detour_reading` returns None unless the direct road is CLOSED, and a
# guarded province is open ground, so no ask reached it.
#
# `march_guard_reading` is the ONE reader: the typed order's free ask
# (`strategic_executor.march_guard_ask`), the reply's rider and the march quote's
# `guard` rider print its sentence, and the sentence is the trap's own clause
# (`agendas.guard_ground_clause`: the design's provinces and the constant the
# trap charges). PURE; the player's corps only — the AI's column pays the trap as
# before (Rule 5: the trap itself is the shared seam, `agendas.guarded_provinces_for`).
# ════════════════════════════════════════════════════════════════════════════


def march_guard_reading(world, marshal, dest: str, road,
                        strategic_type: str = "MOVE_TO") -> Optional[Dict]:
    """S14G-11: the guarded ground a lawful `road` to `dest` crosses — or None.

    `road` is `march_road`'s road (his own province stripped): the intermediate
    provinces AND the destination. A province counts when an ACTIVE
    guard_neutrality design guards it and the trap WOULD fire on this corps'
    nation standing there (`agendas.guarded_provinces_for` — open war or
    armistice, an ally, a lord or client and one's own soil are exempt; Open
    Borders is not) and the pair's latch is not already running
    (`agendas.violation_on_cooldown` — a court that was paid inside the window
    is not asked about again for a −25 the trap will not charge). The player's
    corps only: the AI's road is not read here.

    Returns `{provinces, holder, penalty, design_title, clause, groups}` for
    the FIRST guard-holder on the road, `groups` holding one such dict per
    holder (`provinces` in road order), or None."""
    nation = getattr(marshal, "nation", None)
    if not nation or nation != getattr(world, "player_nation", None) or not road:
        return None
    from backend.game_logic import agendas
    guarded = agendas.guarded_provinces_for(world, nation)
    if not guarded:
        return None
    by_holder: Dict[str, List[str]] = {}
    for name in road:
        holder = guarded.get(name)
        if holder and name not in by_holder.setdefault(holder, []):
            by_holder[holder].append(name)
    groups: List[Dict] = []
    for holder, provinces in by_holder.items():
        if not provinces or agendas.violation_on_cooldown(world, nation, holder):
            continue
        view = agendas.get_active_agenda(holder, world)
        title = str(getattr(view, "title", "") or "")
        groups.append({
            "provinces": list(provinces),
            "holder": holder,
            "penalty": int(agendas.AGENDA_VIOLATION_RELATION_PENALTY),
            "design_title": title,
            "court": agendas.guard_court_name(world, holder),
            "clause": agendas.guard_ground_clause(world, holder, provinces, title),
        })
    if not groups:
        return None
    return {**groups[0], "groups": groups}


def march_guard_sentence(reading: Dict) -> str:
    """S14G-11: the guarded ground in the order's own words — "Berlin and
    Brunswick are Prussia's guarded ground (Armed Neutrality) — standing in
    them costs −25 with Prussia." (one such sentence per guard-holder on the
    road). The ask appends its question, the reply carries it after the route
    and the march quote carries it as the `guard` rider."""
    return " ".join(str(g["clause"]).rstrip(".") + "."
                    for g in (reading.get("groups") or [reading]))


def march_guard_round_sentence(reading: Dict) -> str:
    """S14G-11: the reply's note for an answered "go round" - "The road goes
    round the guarded ground at Berlin and Brunswick, and Prussia is not
    offended." Names the provinces the first road crossed (the ask's own)."""
    from backend.display_names import humanize_entity_name
    groups = reading.get("groups") or [reading]
    names = [humanize_entity_name(p) for g in groups for p in g["provinces"]]
    listed = (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else names[0]
    courts = []
    for g in groups:
        if g["court"] not in courts:
            courts.append(g["court"])
    who = (", ".join(courts[:-1]) + " and " + courts[-1]) if len(courts) > 1 else courts[0]
    be = "are" if len(courts) > 1 else "is"
    return (f"The road goes round the guarded ground at {listed}, "
            f"and {who} {be} not offended.")


def march_guard_round_road(world, marshal, dest: str, strategic_type: str = "MOVE_TO"):
    """S14G-11: the lawful road round every province the trap would charge —
    the order's own finder over the board minus the guarded ground, lawful
    soil only — `(road, turns)` with the road as `march_road` returns it (his
    own province stripped), or None when the destination itself is guarded or
    no lawful road avoids the guarded provinces (the ask then offers no "go
    round"). PURE."""
    nation = getattr(marshal, "nation", None)
    if not nation or nation != getattr(world, "player_nation", None) or not dest:
        return None
    from backend.game_logic import agendas
    guarded = agendas.guarded_provinces_for(world, nation)
    if not guarded or dest in guarded:
        return None
    here = marshal.location
    finder = (world.find_weighted_path if strategic_type in ("MOVE_TO", "HOLD")
              else world.find_path)
    path = finder(here, dest, avoid_regions=list(guarded), passable_for=nation)
    road = [r for r in (path or []) if r != here]
    if not road:
        return None
    verdict = road_verdict(world, marshal, dest, road)
    if not verdict.get("legal", True) or verdict.get("naval_check") is not None:
        return None
    return road, int(march_turns(len(road), getattr(marshal, "movement_range", 1)))


def pick_contact_enemy(order, enemies):
    """CR-7-6 — which of the enemies met does an order engage?  The man the
    arrival tail NAMED (`StrategicOrder.arrival_target`) when he stands among
    them; otherwise the first, exactly as every contact seam picked before.
    ONE rule for the first-step blocked seam, the mid-path blocked seam and
    the arrival handler."""
    if not enemies:
        return None
    wanted = getattr(order, "arrival_target", None) if order is not None else None
    if wanted:
        for enemy in enemies:
            if getattr(enemy, "name", None) == wanted:
                return enemy
    return enemies[0]


def resolve_order_destination(world, marshal, order):
    """The destination a standing order should aim at, fog included.

    Shared by the four `_handle_blocked_path` personality arms and the
    `go_around` response handler. An ALLY's position is our own
    intelligence, so SUPPORT keeps the direct read; an enemy's is not.
    """
    destination = order.target_snapshot_location or order.target
    if destination and destination not in world.regions:
        target_marshal = world.get_marshal(destination)
        if target_marshal:
            if target_marshal.nation == marshal.nation:
                destination = target_marshal.location
            else:
                destination = pursue_known_location(
                    world, marshal, target_marshal)
    return destination


def _combat_carry(result) -> Dict:
    """WO-33 (slice 12): the keys a strategic-report row carries for the
    battle it reports — Berthier's `battle_report` and the executor's
    cleaned result as `battle_details` (the HOLD sally's own key), with
    `new_state` stripped (the standing serialization rule: it holds the
    WorldState and would drop the whole report on the wire)."""
    if not isinstance(result, dict):
        return {"battle_report": None, "battle_details": None}
    cleaned = {k: v for k, v in result.items() if k != "new_state"}
    return {"battle_report": cleaned.get("battle_report"),
            "battle_details": cleaned,
            # FA-N10 (slice 3, Sept 4 2026): the ONE key both strategic-report
            # renderers actually print (`main.gd::_show_strategic_reports`,
            # `strategic_report_popup.gd::_format_report`). Neither reads
            # `battle_report` or `battle_details`, so a battle fought under a
            # standing order reached the player with no casualties at all.
            "battle_message": cleaned.get("message", ""),
            # FA slice 3 review round (R2-F2/F7): the tableau and the
            # war-purpose triad live at the ROW level too — the client's
            # diorama stash and the deferred-dialogue raise read the row,
            # not `battle_details` (which no renderer reads).
            **{k: cleaned[k] for k in ("battle_diorama", "diplomatic_dialogue",
                                        "awaiting_diplomatic_response",
                                        "war_purpose_popup")
               if cleaned.get(k) is not None}}


# ═══════════════════════════════════════════════════════════════════════════
# FA slice 3 (September 4, 2026) — "THE ORDER TELLS THE TRUTH"
#
# Eleven sites in this file and strategic_executor.py execute an attack for
# a standing order, and exactly ONE of them (`_execute_hold_bombardment`)
# read the executor's answer before narrating it. The other ten narrated
# whatever came back — so an attack the executor REFUSED (the NV-4 crossing
# gate is the reachable one: an enemy on the far shore of the Channel) was
# reported as "the battle was inconclusive" with a stalemate interrupt
# (FA-14/15/19), as "sallies forth to attack Moore" every turn with the
# refusal printed underneath (FA-N40/N26), as "attacks Moore … Assault
# failed — orders cancelled" (the answered contact), as "Moore spotted at
# London! Engaging!" over a PURSUE left standing (the FA-20 family), and as a
# pursuit COMPLETED "— and I trust the next order has more fire in it". One
# predicate, read at every one of them.
# ═══════════════════════════════════════════════════════════════════════════

# FA slice 3 REVIEW ROUND (Sept 4 2026):
#   cannon fire reads the answer — the two cannon-fire arms act with the
#     order STANDING and abandon it only for a battle fought or a march made
#     (R1-F1/F2, R2-F3: a refused attack destroyed a live order for nothing,
#     and a recklessness-3 cavalryman armed a charge popup nothing could
#     answer);
#   the answered contact reads the board — it is re-validated, keyed on a
#     fought battle, and never minted into a pursuit (R1-F3/F4, R2-F4).

# FA-S16-D2, RULED September 6, 2026 — cannon fire reads the flags: the guns
# a marshal has a REASON to march to (no longer a nation-blind scan).


# SR-2e AAR-9 (Score Mandate, September 26, 2026): cannon fire for a war
# France is not in. The Creative AAR: Massena, marching to Provence under the
# French peace, "hears cannon fire! Abandoning orders — rushing to Munich!"
# for a Bavaria-vs-Austria battle (turns 15 and 17). `_cannon_fire_concerns`
# asks whether France has a STAKE (an ally is a stake), never whether France
# may lawfully JOIN — so the aggressive arm abandoned a standing order for a
# war France was not party to, and its fail-open arm read a participant the
# enemy phase had destroyed (his battle row outlives him) as a reason to go.
# The redirect now requires a battle France can lawfully join; any other
# battle his nation has a stake in gets at most the ask (the NPC-2 arm), and
# the ask says whose war it is. The rule: the guns must be our war.


def _cannon_fire_nation(world, name) -> Optional[str]:
    """The nation a battle participant fought for: a live marshal's, a
    garrison's province owner (`<region>_garrison`), or — for a man the
    enemy phase destroyed while his battle row stood — his tombstone's."""
    who = world.marshals.get(name)
    if who is not None:
        return getattr(who, "nation", None)
    text = str(name or "")
    if text.endswith("_garrison"):
        owner = world.regions.get(text[:-len("_garrison")])
        return getattr(owner, "controller", None) if owner else None
    fallen = (getattr(world, "fallen_marshals", None) or {}).get(text)
    if isinstance(fallen, dict):
        return fallen.get("nation")
    return None


def cannon_fire_is_lawful(world, marshal, battle) -> bool:
    """AAR-9: may `marshal` abandon a standing order for this battle? Only
    when it is a war his nation is IN: a participant resolves to a nation
    `marshal.nation` is at war with, or a war enemy of his still stands on
    the field. An ally's battle in a third-party war, a neutral's, a truce's
    — none of them is his to join. Reads `marshal.nation` (GR5)."""
    nation = getattr(marshal, "nation", "")
    for side in (battle.get("attacker"), battle.get("defender")):
        other = _cannon_fire_nation(world, side)
        if other and other != nation and world.is_at_war(nation, other):
            return True
    location = battle.get("location")
    if location and world.get_enemies_in_region(location, nation):
        return True
    return False


def cannon_fire_war_clause(world, marshal, battle) -> str:
    """The ask's clause for a battle that is not his nation's war: "Bavaria
    and Austria are at war; France is not in it." Empty when the two courts
    cannot both be named."""
    from backend.display_names import display_nation
    names = []
    for side in (battle.get("attacker"), battle.get("defender")):
        other = _cannon_fire_nation(world, side)
        if other and other not in names:
            names.append(other)
    if len(names) != 2:
        return ""
    ours = display_nation(getattr(marshal, "nation", ""))
    return (f"{display_nation(names[0])} and {display_nation(names[1])} "
            f"are at war; {ours} is not in it.")


def _cannon_fire_concerns(world, marshal, battle) -> bool:
    """Does this battle concern `marshal`'s nation at all?

    `_check_interrupts` scanned every battle within two provinces and skipped
    only the ones the marshal was himself IN — no nation term anywhere.
    Measured: a French marshal was interrupted, and charged trust, over a
    battle between two courts France had no stake in.

    Sited HERE and not in `get_battles_within_range` — which has exactly one
    caller in the backend, this one — because the question is about a
    MARSHAL, not a location.

    ⚠ It reads `marshal.nation`, never `world.player_nation`. GR5: the AI
    never reaches this seam today, but a predicate that hard-codes France is
    a trap for the day it does.

    ⚠ FAIL OPEN on a participant whose nation cannot be resolved. To be exact
    about what that buys: on the shipped board it buys nothing. A garrison
    row is always `f"{region}_garrison"` and always resolves its owner —
    measured, 0 of 385 recorded battles carry an unresolvable name and 0 of
    110 organic asks reach the branch. A friendly fortress is already covered
    by the own-soil arm and an enemy storming one by the WAR arm. This clause
    is robustness against a producer nobody has enumerated, and nothing else.
    """
    nation = getattr(marshal, "nation", "")
    region = world.regions.get(battle.get("location"))
    controller = getattr(region, "controller", None) if region else None
    if controller == nation:
        return True                      # our own soil
    # A satellite's soil is our business too: two neutrals fighting inside
    # Holland is silenced by a participants-only reading, because neither of
    # them is the vassal.
    if controller and world.get_diplomatic_state(nation, controller) == "VASSAL":
        return True
    for side in (battle.get("attacker"), battle.get("defender")):
        who = world.marshals.get(side)
        if who is None:
            name = str(side or "")
            owner = (world.regions.get(name[:-len("_garrison")])
                     if name.endswith("_garrison") else None)
            other = getattr(owner, "controller", None) if owner else None
            if other is None:
                # SR-2e AAR-9: a man the enemy phase destroyed is not
                # unknowable — his tombstone keeps his nation, and his
                # battle row outlives him until the turn advances.
                other = _cannon_fire_nation(world, name)
            if other is None:
                return True              # FAIL OPEN — see the docstring
        else:
            other = getattr(who, "nation", None)
        if not other or other == nation:
            return True
        state = world.get_diplomatic_state(nation, other)
        if state in ("WAR", "VASSAL") or world.are_allies(nation, other):
            return True
    return False


# ════════════════════════════════════════════════════════════════════════════
# S14G-2 + S14G-D2 (Pre-Deploy S14h part 1, October 26, 2026) — THE AGGRESSIVE
# MAN'S INTERRUPT IS SAID AT THE ORDER, NOT ONLY AT THE TURN CHANGE.
#
# `_check_interrupts` runs for every order type before the order's own
# handler; for an aggressive marshal a lawful battle (a war his nation is IN)
# within two provinces REDIRECTS him — the order is dropped and he rushes to
# the guns. DDB-D1 / "personality is character, not situation": the deed is
# KEPT (S14G-D2, ruled as recommended). What was wrong was the silence: the
# MOVE_TO / HOLD / SUPPORT / FOLLOW replies, the standing quote and the End
# Turn gate said nothing, and the player found Massena (22,000, morale 36%)
# gone alone to Kutuzov's 33,000 at the turn change (conquest #7, turn 6).
# ONE fragment of words, read by every surface: the reply, the quote (its
# `terms`), the gate — shown == applied. The mechanic is untouched, so there
# is no behaviour seam; the sentence is player-only text.
# ════════════════════════════════════════════════════════════════════════════

CANNON_FIRE_RANGE = 2   # provinces: `_check_interrupts` reads it, the sentence says it
_RANGE_WORDS = {1: "one", 2: "two", 3: "three"}
AGGRESSIVE_INTERRUPT_TERMS = (
    f"any battle within {_RANGE_WORDS.get(CANNON_FIRE_RANGE, str(CANNON_FIRE_RANGE))} "
    f"provinces in a war of ours")
_STANDING_ORDER = object()   # "read the order the marshal holds now"


def aggressive_interrupt_applies(world, marshal, order=_STANDING_ORDER) -> bool:
    """S14G-2: will `_check_interrupts` drop this marshal's order for a
    lawful battle? The persona gates it reads: aggressive (a literal man
    never is, a cautious / balanced one is asked, never rushed), the player's
    own marshal (the only roster `process_strategic_orders` walks), and not
    on the treaty's road home (FA-D6). `order` is the order in question — a
    NEW typed order is never a road-home one (pass None); omitted, the order
    he holds now. PURE.

    Row IC, Session 2b: a man on his TASK TO PROVE HIMSELF keeps to it — he
    drops it for no distant battle (he joins only the friend his task names),
    so every reader of this gate — the interrupt itself, the order's reply,
    the End Turn warning and the desk's row — says nothing of him."""
    if getattr(marshal, "personality", "") != "aggressive":
        return False
    if getattr(marshal, "nation", None) != getattr(world, "player_nation", None):
        return False
    from backend.game_logic import trial as _trial
    if _trial.on_trial(marshal):
        return False
    standing = (getattr(marshal, "strategic_order", None)
                if order is _STANDING_ORDER else order)
    # Row IC, Session 3 (§6.5, D30): nor a task ON HIS OWN — the order in
    # question, whether read off him or handed in (the End Turn reading and the
    # desk pass his standing order itself).
    if getattr(standing, "own", None) is not None:
        return False
    # Row IC, Session 3b: nor the FOLLOW order of a man in an army's task —
    # the order in question, read off him or handed in.
    from backend.commands import army_task as _army_task
    if _army_task.following(world, marshal, standing) is not None:
        return False
    from backend.game_logic.withdrawal import is_road_home_order
    return not is_road_home_order(standing)


def aggressive_interrupt_clause(world, marshal, order=_STANDING_ORDER) -> str:
    """S14G-2: the sentence the order's reply (MOVE_TO, HOLD, SUPPORT, FOLLOW,
    PURSUE) carries for an aggressive marshal — with its leading space, so it
    appends — and '' for every other man. The quote reads the same words
    (`.strip()`), the gate's line reads `AGGRESSIVE_INTERRUPT_TERMS`."""
    if not aggressive_interrupt_applies(world, marshal, order):
        return ""
    return f" He will drop this order for {AGGRESSIVE_INTERRUPT_TERMS}."


def own_province_march_refusal(marshal, dest: str) -> str:
    """S14G-4: the one sentence for a march ordered to the province the corps
    already stands in — the typed order's free refusal (`_strategic_path`) and
    the quote's `refusal` read it. The plain `move` says "is already in"."""
    return f"{_shown_name(marshal.name)} already stands at {dest} — nothing spent."


def support_terms_clause(marshal_name: str, ally_target: str, *, timed: bool) -> str:
    """S14G-3: what a SUPPORT order DOES, in one sentence with its leading
    space — the reply and the quote read it. A plain support goes to the ally
    now (and follows him there every tick until it arrives) and lapses of
    itself, on arrival or after, once he is out of danger — for EVERY
    supporter alike, whatever his name sorts after; `follow` is the order
    that stays at his side. A TIMED support holds for the term named."""
    ally = _shown_name(ally_target)
    follow = f"'{_shown_name(marshal_name)}, follow {ally}' keeps him at {ally}'s side"
    if timed:
        return (f" He goes to {ally} now and holds the order for the term you "
                f"named; {follow} until you cancel it.")
    return (f" He goes to {ally} now and stays only while {ally} is in danger — "
            f"the order lapses of itself once {ally} is out of danger; {follow}. "
            f"Name a duration to hold him to it.")


# Score Finish Step 3 (Oct 2 2026) — combat legibility C1, RS-13's family:
# the attack an answered contact question commits to prints its muster
# (the question itself carries only the odds word). False = the re-issue
# rides `_strategic_execution` alone and opens straight onto the combat
# lines, as shipped.
THE_ANSWERED_CONTACT_PRINTS_ITS_MUSTER = True


def fought_battle_victor(result, marshal_name: str) -> Optional[str]:
    """The victor a FOUGHT battle in `result` names: the winner's name, ""
    for a battle with no victor (a stalemate), None when no battle was
    fought at all — a refusal, a staged dialogue, a minted order.

    Review round (R1-F3/F4): the answered contact read `success` alone and
    called a war-purpose staging and a PURSUE it had just minted "Assault
    failed — orders cancelled".
    """
    if not isinstance(result, dict):
        return None
    for event in result.get("events") or []:
        if not isinstance(event, dict):
            continue
        if event.get("type") == "battle":
            return str(event.get("victor") or "")
        if event.get("type") == "glorious_charge":
            return marshal_name if event.get("attacker_won") else ""
    br = result.get("battle_result")
    if isinstance(br, dict):
        return str(br.get("victor") or "")
    return None


def contact_is_live(marshal, world, pending: Dict) -> Tuple[bool, str]:
    """Is an order-bound contact question still the question it was?

    Review round (R1-F3/F4): the order-bound asks (`contact`,
    `contact_bad_odds`, `destination_blocked`) had no liveness check and
    `end turn` never required them answered, so the question survived the
    enemy phase that moved the blocker away — and the answer `attack`
    then fought a man two provinces off (through the executor's
    attack-to-pursuit upgrade) or a court France had made peace with. The
    named enemy must still stand, at war with us, on or beside the marshal.
    """
    from backend.display_names import humanize_entity_name as _hum

    enemy_key = pending.get("enemy") or ""
    enemy = world.get_marshal(enemy_key) if enemy_key else None
    label = _hum(enemy_key) if enemy_key else "the enemy"
    if (enemy is None or getattr(enemy, "strength", 0) <= 0
            or getattr(enemy, "captured_by", "")):
        return False, f"{label} no longer stands in the field"
    if not world.is_at_war(marshal.nation, enemy.nation):
        return False, f"we are no longer at war with {enemy.nation}"
    region = world.get_region(marshal.location)
    adjacent = set(getattr(region, "adjacent_regions", None) or []) if region else set()
    if enemy.location != marshal.location and enemy.location not in adjacent:
        if _province_seen(world, enemy.location):
            return False, f"{label} has marched to {enemy.location}"
        return False, f"{label} has slipped out of contact"
    return True, ""


def retract_order_log(world, marshal_name: str, order_type: str) -> bool:
    """Review round (R1-F6): a first step refused at 0 AP leaves no order —
    and no campaign-log row saying one was given. Pops the most recent
    `strategic_order` event this turn for this marshal and order type."""
    log = getattr(world, "event_log", None)
    if not isinstance(log, list):
        return False
    turn = getattr(world, "current_turn", None)
    for i in range(len(log) - 1, -1, -1):
        ev = log[i]
        if (isinstance(ev, dict) and ev.get("type") == "strategic_order"
                and ev.get("marshal") == marshal_name
                and ev.get("order_type") == order_type
                and ev.get("turn") == turn):
            del log[i]
            return True
    return False


def attack_was_refused(result) -> bool:
    """True when the executor REFUSED a strategic attack — no battle happened.

    A refusal is `success: False` with no battle of any shape: no `battle` or
    `glorious_charge` event and no `battle_result`. A FOUGHT battle that was
    lost is `success: True` with events, and the FA-N3 fixtures that call
    `_handle_combat_result` with event-only dicts carry no `success` key at
    all — so the test is `is False`, never `not success` (the filed FA-14
    fix_shape, which reds six green pins).
    """
    if not isinstance(result, dict) or result.get("success") is not False:
        return False
    events = result.get("events") or []
    if isinstance(events, dict):
        events = [events]
    for event in events:
        if (isinstance(event, dict)
                and event.get("type") in ("battle", "glorious_charge")):
            return False
    if result.get("battle_result"):
        return False
    return True


def refusal_reason(result) -> str:
    """The executor's own sentence for a refusal, never a battle word."""
    message = ""
    if isinstance(result, dict):
        message = str(result.get("message") or "").strip()
    return message or "the attack could not be made"


def refusal_keys(result) -> Dict:
    """The structured refusal keys a report row carries so the client and the
    digest can tell a barred crossing from a closed border."""
    keys: Dict = {}
    if isinstance(result, dict):
        for key in ("blocked_naval", "naval_ratio", "blocked_diplomatic"):
            if result.get(key) is not None:
                keys[key] = result[key]
    return keys


def strike_crossing_verdict(world, marshal, region: str):
    """The executor's OWN crossing predicate, asked BEFORE an order commits
    to a fight across water: `crossing_check_reach`, exactly as
    `_execute_attack` asks it. Returns the blocking verdict dict when the
    strike would be refused, None when it may proceed (or there is no naval
    layer). Both contact producers and the HOLD sally read this, so an
    enemy standing on the far shore of a SHUT crossing is never offered as
    something to attack, ask about, or sally against.
    """
    if not getattr(world, "fleets", None) or not region:
        return None
    if region == getattr(marshal, "location", None):
        return None
    from backend.game_logic.naval import crossing_check_reach
    verdict = crossing_check_reach(
        world, marshal.nation, marshal.location, region,
        int(getattr(marshal, "strength", 0) or 0))
    if verdict.get("allowed", True):
        return None
    return verdict


def verdict_as_refusal(verdict) -> Dict:
    """Shape a crossing verdict like the executor's own refusal dict."""
    return {
        "success": False,
        "message": verdict.get("message", "the crossing is barred"),
        "blocked_naval": verdict.get("coverer"),
        "naval_ratio": verdict.get("ratio"),
    }


def clear_order_bound_interrupt(marshal) -> bool:
    """NPC-2: the question dies with the order that raised it.

    TUT-F4a wrote this rule, but only as an inline block inside
    `executor.py`'s objection branch — which is gated on
    `should_check_objection`, and that predicate EXCLUDES
    `is_strategic_command`. So the rule was unreachable for exactly the
    commands that raise these interrupts: issuing a fresh strategic order
    left the old order's question armed, and `main.py`'s interrupt router
    then answered the NEXT line naming that marshal with it. Measured:
    after `Ney, march to Frankfurt` replaced a Swabia order,
    `strategic_order.target == "Frankfurt"` while `pending_interrupt` still
    held `{contact_bad_odds, enemy: Mack, location: Swabia}` — which both
    froze the new order at step 0a and was the ammunition NPC-1 needed to
    fight the wrong enemy.

    One helper, called at every seam that ends an order's life, rather than
    a widened gate — a gate is what drifted. Standalone DECISIONS
    (`last_stand`, `muster_confirm`) are never dropped: they are not bound
    to an order, and discarding one strands the marshal.

    Returns True when something was cleared (for callers that log).
    """
    pending = getattr(marshal, "pending_interrupt", None)
    if pending and pending.get("interrupt_type") in ORDER_BOUND_INTERRUPT_TYPES:
        marshal.pending_interrupt = None
        return True
    return False


# F1b fix: the strategic "attack anyway" interrupt handler rebuilds a fresh result
# dict and previously surfaced only `message`, silently dropping the top-level combat
# fields the direct /command attack path preserves. Carry the player-facing extras
# (reinforcement narration, battle report, capture prompt) onto the returned dict so
# the interrupt path is as legible as a direct attack.
_COMBAT_PASSTHROUGH_FIELDS = (
    "reinforcement_messages",
    "reinforcement_results",
    "coordination_tutorial",
    "battle_report",
    "bombardment_advisory",
    "pending_capture_choice",
    "capture_data",
    # Slice-9 review R1-3: a failed reinforcer's redemption question staged
    # on the inner attack result (FA-N1) was dropped by this allowlist on
    # the PURSUE first step and every interrupt-resolved battle — latched
    # and invisible until the next turn's poll. The key rides; main.py
    # stamps the state at the boundary (never `state` itself, which a
    # capture prompt would misroute).
    "redemption_event",
    # ────────────────────────────────────────────────────────────────────
    # CA8-25 (creative audit, Aug 4 2026): the diorama was BUILT AND THEN
    # DISCARDED on the interrupt-resolved routes.
    #
    # The audit filed this as "no diorama is built" for the `press on`
    # resolution — the played campaign's LARGEST battle, 82,072 men massed.
    # That is not what happens: every `attack_anyway` arm re-enters
    # `_execute_attack`, which sets `battle_diorama` on its result exactly
    # as it does for a normal attack. The `muster_confirm` route returns
    # that result verbatim and the payload survives; the blocked-path arms
    # here rebuild a FRESH dict through this allowlist — which deliberately
    # rewrites `message`/`order_cleared`, so returning the inner result raw
    # is not an option — and the allowlist simply never carried it.
    #
    # One tuple entry, no new machinery: the biggest battle a player can
    # fight stops being the one battle they cannot look at.
    # ────────────────────────────────────────────────────────────────────
    "battle_diorama",
    # ────────────────────────────────────────────────────────────────────
    # FA-N42 + FA-N48 (slice 3, Sept 4 2026): the first-step auto-attack's
    # success branch rebuilt a FRESH dict and dropped every one of these.
    # `events` is what `_build_result_response` pops to the top level (no
    # battle event → no diorama stash, no campaign-log row); the war-purpose
    # triad is the HARD STOP `_attach_staged_war_purpose` stamps — dropped
    # here, the client never rendered the question and the next `end turn`
    # was refused with "nothing was relayed". The copy-only-non-None rule
    # keeps every battle that stages no dialogue byte-identical.
    # ────────────────────────────────────────────────────────────────────
    "events",
    "diplomatic_dialogue",
    "awaiting_diplomatic_response",
    "war_purpose_popup",
    # Row FUN, FUN-B2: a key battle pressed through an objection waits for the
    # player's card — the card rides every road that rebuilds the result.
    "battle_hand",
)


def _carry_combat_fields(out: dict, inner: dict) -> dict:
    """Copy allowlisted top-level combat fields from an inner attack result."""
    if isinstance(inner, dict):
        for key in _COMBAT_PASSTHROUGH_FIELDS:
            if inner.get(key) is not None:
                out[key] = inner[key]
    return out


def order_is_timed(order) -> bool:
    """A timed order is one carrying a `max_turns` condition that is not a
    CR-7-9 `require_all` conjunction (those count their arms, not turns)."""
    condition = getattr(order, "condition", None)
    return (condition is not None
            and getattr(condition, "max_turns", None) is not None
            and not getattr(condition, "require_all", False))


# CRT-4-X1 (SR-6a, Score Finish Step 2, Oct 2 2026): ONE clock for every
# ETA surface. The road's length was the count on the dispatch, the report
# rows and the Ledger (a cavalry corps overstated: Murat -> Normandy read 5
# where 3 were driven), and the relay's ceil(len / range) forgot that the
# issuing turn's tick is skipped (one short on a just-issued march). The
# clock is `march_turns`'s: end turns until he stands at the end —
# ceil(steps / range), +1 on a surface read BEFORE the issuing turn's
# skipped tick (the Ledger, the relay, the desk) for an order issued that
# turn. The report rows are read AT the tick and take no +1. Lever False =
# the road's length everywhere, byte for byte.
ONE_CLOCK = True


def order_turns_remaining(order, current_turn: int, *,
                          including_current: bool = True,
                          movement_range: int = 1,
                          before_tick: bool = False,
                          location: Optional[str] = None) -> int:
    """LV-D3 (row EP F3): ONE arithmetic for "how much of this order is
    left" — the strategic report at the tick and the morning dispatch's
    MARSHAL STATUS (which inherited the retired recap modal's lines) must
    agree. A timed order counts its turns (`count_order_turns`); any other
    order counts the END TURNS until the man stands at the end of his road
    (CRT-4-X1: ceil(steps / `movement_range`), +1 when `before_tick` and the
    order was issued this turn — that turn's tick is skipped).

    ``including_current`` is the timer's own knob: True at the tick (the turn
    being closed counts), False on a start-of-turn surface (the dispatch, the
    Ledger), where that turn is still to play.

    ``location`` (CC-X16): the man's province — a start-of-turn surface
    passes it and counts `remaining_road`, the road the map's arrow draws (a
    victory's advance leaves the province he stands in at the road's head;
    the tick strips it before it walks, so the count must too).
    """
    if order_is_timed(order):
        return max(0, int(order.condition.max_turns)
                   - count_order_turns(order, int(current_turn),
                                       including_current=including_current))
    road = (remaining_road(order, location) if location is not None
            else getattr(order, "path", None))
    return road_turns_remaining(order, current_turn, road,
                                movement_range=movement_range, before_tick=before_tick)


def road_turns_remaining(order, current_turn: int, road, *,
                         movement_range: int = 1,
                         before_tick: bool = False) -> int:
    """The one clock's ROAD arm (extracted from `order_turns_remaining`, its
    body unchanged): the end turns until the man stands at the end of `road`
    — ceil(steps / `movement_range`), +1 when `before_tick` and the order
    was issued this turn (that turn's tick is skipped). CC-5's arrow reads
    it over the road it draws (`remaining_road`), a timed order's road
    included."""
    steps = len(road) if road else 0
    if not ONE_CLOCK or steps <= 0:
        return steps
    reach = max(1, int(movement_range or 1))
    ticks = -(-steps // reach)
    issued = getattr(order, "issued_turn", None)
    if before_tick and issued is not None and int(issued) == int(current_turn):
        ticks += 1
    return int(ticks)


def remaining_road(order, location: str) -> List[str]:
    """CC-5 "The war table": the road a standing order has still to walk —
    `order.path` (the road the order pops as he marches, persisted for the
    Ledger) with any province he already stands in stripped from its head.
    A victory's advance or a pursuit's first blow leaves that head stale
    (Ney at Swabia, `path == ["Swabia"]`); the tick strips it before it
    walks (`_execute_move_to`), and so does the map. PURE."""
    road = [str(r) for r in (getattr(order, "path", None) or [])]
    while road and road[0] == location:
        road.pop(0)
    return road


def quarry_fate(world, order) -> Optional[str]:
    """CC-X9: "destroyed" or "taken prisoner" when the man a PURSUE hunts is
    off the board, else None — ONE rule for the pursuit's tick
    (`_execute_pursue`), the order pass's early check and the Orders tab.
    A W6-7 prisoner stays in `world.marshals` at strength 0 with
    `captured_by` set (the Aug 30, 2026 review's distinction). PURE."""
    if order is None or getattr(order, "command_type", None) != "PURSUE":
        return None
    target = world.get_marshal(getattr(order, "target", "") or "")
    if target is not None and int(getattr(target, "strength", 0) or 0) > 0:
        return None
    if target is not None and getattr(target, "captured_by", ""):
        return "taken prisoner"
    return "destroyed"


def pursuit_over(quarry: str, fate: str) -> str:
    """FUN4-54 (the press of December 8): the sentence a pursuit ends on when
    its quarry is off the board — ONE wording for the pursuit's tick and the
    order pass's early check. "Mack destroyed" alone, shown after the
    pursuer's name and before his own quoted line, read "Ney: Mack destroyed
    Ney: ..." — as if Mack had destroyed Ney. The Orders tab's own line
    (`ledger`: "... — the pursuit ends at the turn's end") is its sibling."""
    return f"{quarry} {fate} — the pursuit is over."


_ORDER_DONE_TITLES = {
    "MOVE_TO": "{name} arrived",
    "PURSUE": "{name}'s pursuit is over",
    "HOLD": "{name}'s hold is over",
    "SUPPORT": "{name}'s support is over",
}


def _order_done_notice(marshal, cmd_type: str, reason: str):
    """FUN4-54 (the press of December 8): the rail's notice for an order
    carried out, in plain words for its kind (rule 11). It said "Ney has
    completed their PURSUE order — arrived at Bavaria." of every order — the
    raw key, and "arrived" of a pursuit, a hold and a support. The message is
    the order's own closing sentence, and where he stands when it does not
    name the place."""
    name = str(getattr(marshal, "name", "") or "")
    where = str(getattr(marshal, "location", "") or "")
    title = _ORDER_DONE_TITLES.get(str(cmd_type or ""), "{name}'s order is carried out").format(name=name)
    said = " ".join(str(reason or "").split())
    if said and said[-1] not in ".!?":
        said += "."
    said = said[:1].upper() + said[1:]
    if where and where not in said:
        said = f"{said} {name} is at {where}.".strip()
    return title, said


def order_arrival_matches(order, arrival=None) -> bool:
    """CC-X20 (CC-4's sweep): a standing order is IDENTICAL to a new one only
    if what it does on arrival matches too — the attack on arrival and its
    object (CR-7-6), the arrival verb (D7). `arrival` is the new order's own
    (a parse, or a quote's); a missing key reads as none. Before this the
    F10 no-op compared type and target alone, so `march to X then attack
    Mack` (or `then fortify`) over a standing `march to X` was "already
    carrying out that order" and the tail was lost. ONE rule for the
    executor's F10, `order_quotes._standing_quote` and `march_reach`."""
    arrival = arrival or {}
    # D8, then row IC (IC-9): the if-thens compare by what they do, not their
    # words — and a USED line is no longer part of what the order does.
    from backend.commands import if_thens as _if_thens

    return (bool(getattr(order, "attack_on_arrival", False))
            == bool(arrival.get("attack_on_arrival", False))
            and (getattr(order, "arrival_target", None) or None)
            == (arrival.get("arrival_target") or None)
            and (getattr(order, "arrival_verb", None) or None)
            == (arrival.get("arrival_verb") or None)
            and _if_thens.same_watch(_if_thens.unused(order),
                                     arrival.get("if_thens") or []))


def if_then_issue_note(world, marshal, order, replaced=None) -> str:
    """Row IC (IC-9; grown from CC-4 / D8's `contingency_issue_note`): what the
    player is told when an order is given with if-thens — each line in the one
    phrase every surface uses, when they are read, and the warnings: a
    fortified man leaves his works when a line moves him, a march the hold
    stops, a line that is true already."""
    from backend.commands import if_thens as _if_thens
    all_lines = _if_thens.lines(order)
    if not all_lines:
        return ""
    said = [_if_thens.describe(line, _shown_name) for line in all_lines]
    if len(said) == 1:
        note = (f" {marshal.name}'s exact order — {said[0]}. He carries it out by himself, "
                f"at no cost, as a turn ends — from next turn on, and once.")
    else:
        numbered = "; ".join(f"({n}) {text}" for n, text in enumerate(said, 1))
        note = (f" {marshal.name}'s exact orders — {numbered}. As a turn ends he carries out "
                f"the first that has come true, at no cost — from next turn on, each line once.")
    if getattr(marshal, "fortified", False) and any(
            line.get("then") in ("attack", "fall_back", "march", "join") for line in all_lines):
        note += " He is fortified: when it fires he leaves his works."
    if (replaced is not None and getattr(order, "command_type", None) == "HOLD"
            and getattr(replaced, "command_type", None) in ("MOVE_TO", "PURSUE")):
        note += (f" This stops his {'march to' if replaced.command_type == 'MOVE_TO' else 'pursuit of'} "
                 f"{order_target_display(replaced.target)}.")
    for number, line in enumerate(all_lines, 1):
        if line.get("then") == "join":
            continue
        if _if_thens.happened(world, marshal, line) is not None:
            which = "That" if len(all_lines) == 1 else f"Line {number}"
            note += (f" {which} is true already — he acts on it as next turn ends, "
                     f"if it still holds.")
            break
    return note


ARRIVAL_VERB_DONE = {"fortify": "fortifies", "drill": "drills his men",
                     "defend": "takes up a defensive stance", "hold": "holds it"}


def _arrived_on_the_first_step(marshal, order) -> bool:
    """A march to a province that its first step finished.

    SFR-D21 (SF-RR3, October 21, 2026): a one-step march arrived at once,
    but the issuing turn's tick skipped it ("Soult is marching to Swabia (0
    turns remaining)") and the order stood a whole turn more — where the
    cannon-fire question found it. Such a march is completed at its issuing
    turn's tick by the arrival handler the next tick would have run. An
    attack on arrival keeps its turn (the attack is the order's business,
    not its arrival), and a march on a man is read against the man."""
    return (order.command_type == "MOVE_TO"
            and not order.path
            and marshal.location == order.target
            and not getattr(order, "attack_on_arrival", False)
            and getattr(order, "target_type", "region") != "marshal")


def _countdown_clause(remaining: int) -> str:
    """" (2 turns remaining)" — or nothing when nothing remains (SFR-D21:
    an order with no turn left never reads "(0 turns remaining)")."""
    if remaining <= 0:
        return ""
    from backend.display_names import plural as _plural
    return f" ({_plural(remaining, 'turn')} remaining)"


def run_arrival_verb(executor, marshal, world, game_state) -> Optional[Dict]:
    """CC-4 / D7: the TACTICAL verb a march carries ("then fortify | drill |
    defend"), done where he stands — through the executor with
    `_strategic_execution`, so it is free (the march was paid once) and is
    not asked again (an explicitly typed arrival is never re-asked — the
    `_inferred_attack_gate` rule). Returns {"ok", "verb", "message",
    "result"}; None when the order carries no tactical verb (`hold` is
    `install_arrival_hold`'s). The caller ends the march."""
    order = getattr(marshal, "strategic_order", None)
    verb = getattr(order, "arrival_verb", None) if order is not None else None
    if not verb or verb == "hold":
        return None
    where = marshal.location
    result = executor.execute(
        {"command": {"marshal": marshal.name, "action": verb,
                     "_strategic_execution": True}},
        game_state)
    ok = bool(isinstance(result, dict) and result.get("success"))
    if ok:
        message = f"{marshal.name} arrives at {where} and {ARRIVAL_VERB_DONE[verb]}."
    else:
        reason = str((result or {}).get("message") or "the order cannot be carried out")
        message = f"{marshal.name} arrives at {where} but cannot {verb} — {reason}"
    cleaned = ({k: v for k, v in result.items() if k != "new_state"}
               if isinstance(result, dict) else None)
    return {"ok": ok, "verb": verb, "message": message, "result": cleaned}


def install_arrival_hold(marshal, world, original_command: str = "", carried=None) -> None:
    """CC-4 / D7: "march to X then hold" — the march, ended, becomes a
    standing HOLD where he stands, given this turn (its first tick is the
    next turn's); a literal marshal is immovable at once, as stage 9 makes
    him when the hold is typed at his feet.

    Row IC (IC-9): a march that carried if-thens hands its UNUSED lines to
    the hold it becomes ("a fall back or a march carries them, and he holds
    there on arrival"). `carried` is that list when the caller has already
    ended the march (the order pass completes it first, which clears the
    order); None reads them from the order he still carries."""
    from backend.commands import if_thens as _if_thens
    from backend.models.marshal import StrategicOrder
    where = str(marshal.location or "")
    if carried is None:
        carried = _if_thens.unused(getattr(marshal, "strategic_order", None))
    carried = [dict(line) for line in carried]
    marshal.strategic_order = StrategicOrder(
        command_type="HOLD", target=where, target_type="region",
        started_turn=int(world.current_turn), issued_turn=int(world.current_turn),
        original_command=str(original_command or ""), if_thens=carried)
    if getattr(marshal, "personality", "") == "literal":
        marshal.holding_position = True
        marshal.hold_region = where
    clear_order_bound_interrupt(marshal)


def _hold_with_the_rest(marshal, world, original_command: str, carried, row: Dict) -> None:
    """Row IC, Session 2 (the review, S4): a march that carried if-thens and
    has ARRIVED — whatever it did on arrival — leaves him holding that ground
    with the lines still unused ("a march carries them, and he holds there on
    arrival"). They used to go with the march, in silence, unless it ended in
    "then hold". Nothing happens for a march that carried none."""
    carried = [dict(line) for line in (carried or [])]
    if not carried or getattr(marshal, "strategic_order", None) is not None:
        return
    install_arrival_hold(marshal, world, original_command, carried=carried)
    from backend.commands import if_thens as _if_thens
    said = (f" He holds {marshal.location} with the rest of his exact orders "
            f"({_if_thens.left_words(marshal.strategic_order)}).")
    for key in ("message", "reason"):
        if isinstance(row, dict) and isinstance(row.get(key), str):
            row[key] += said


def support_friend_fallen(world, order) -> bool:
    """CC-X19 (CC-X9's sweep): True when the friend a SUPPORT (or a FOLLOW)
    stands by is off the board — the rule `_execute_support` breaks on ("X
    has fallen"), read by the order pass's early check and the Orders tab
    too. PURE."""
    if order is None or getattr(order, "command_type", None) != "SUPPORT":
        return False
    ally = world.get_marshal(getattr(order, "target", "") or "")
    return ally is None or int(getattr(ally, "strength", 0) or 0) <= 0


# CC-5: the order types the war table draws, as the map names them.
STANDING_ROAD_KINDS = {"MOVE_TO": "march", "PURSUE": "pursue", "HOLD": "hold",
                       "SUPPORT": "support"}


def standing_order_road(world, marshal) -> Dict:
    """CC-5 "The war table": a standing order of OURS as the map's arrow
    draws it — ``{kind, target, target_shown, dest, road, turns, holds_for,
    halted, friend, cancel_ap, cancel_trust}``, or ``{}`` for none.

    Read from what the order already carries — no pathfinding (Rule 8): the
    road is `remaining_road`; the clock is the one the morning dispatch reads
    (`road_turns_remaining` over that road, a start-of-turn reading);
    `holds_for` is a timed order's own count (`order_turns_remaining`); the
    halt is the Ledger's (FA-N36). A pursuit's road runs to where OUR
    intelligence last placed the quarry (`_execute_pursue` paths on the
    intel store), never to where he stands. The price and the trust of a
    cancel are the cancel's own (`get_action_cost("cancel")`,
    `strategic_executor.cancel_trust_change`). Only the player's corps carry
    it: `tactical_state` is player-only — the fog boundary."""
    order = getattr(marshal, "strategic_order", None)
    if order is None:
        return {}
    kind = STANDING_ROAD_KINDS.get(str(getattr(order, "command_type", "") or ""))
    if kind is None:
        return {}
    if quarry_fate(world, order) or support_friend_fallen(world, order):
        # CC-X9 / CC-X19: an order whose man is off the board is over — no
        # arrow runs to a fallen man's ground (the tick ends the order).
        return {}
    if kind == "support" and getattr(order, "standing_follow", False):
        kind = "follow"
    location = str(marshal.location or "")
    road = remaining_road(order, location)
    target = str(getattr(order, "target", "") or "")
    friend = ""
    if kind == "march":
        dest = str(getattr(order, "target_snapshot_location", None) or target)
    elif kind == "hold":
        dest = target if world.get_region(target) is not None else location
    elif kind in ("support", "follow"):
        ally = world.get_marshal(target)
        if (ally is not None and ally.nation == marshal.nation
                and not getattr(ally, "captured_by", "")
                and int(getattr(ally, "strength", 0) or 0) > 0):
            friend = ally.name
            dest = str(ally.location or "")
        else:
            dest = road[-1] if road else location
    else:   # pursue: the last ground our intelligence gave him
        dest = road[-1] if road else ""
    reach = max(1, int(getattr(marshal, "movement_range", 1) or 1))
    turn = int(getattr(world, "current_turn", 0) or 0)
    holds_for = 0
    if order_is_timed(order):
        holds_for = int(order_turns_remaining(order, turn, including_current=False,
                                              movement_range=reach, before_tick=True))
    from backend.commands.strategic_executor import cancel_trust_change
    from backend.game_logic.ledger import _is_halted
    return {
        "kind": kind,
        "target": target,
        "target_shown": _shown_name(target) if target else "",
        "dest": dest,
        "road": road,
        "turns": int(road_turns_remaining(order, turn, road, movement_range=reach,
                                          before_tick=True)),
        "holds_for": int(holds_for),
        "halted": bool(_is_halted(marshal)),
        "friend": friend,
        "cancel_ap": int(world.get_action_cost("cancel")),
        "cancel_trust": int(cancel_trust_change(order, turn)),
        # CC-4 / D7: what the march does on arrival ("" for none) — the
        # badge reads "Moravia · 3 turns · then fortify".
        "then": str(getattr(order, "arrival_verb", None) or ""),
        # CC-4 / D8, then row IC (IC-9): the order's if-thens — the card's
        # sentence, the badge's man ("holds Rhineland · if Mack comes") and
        # how many are left ("2 of 3 left"); "" for none.
        **_watch_keys(order),
        # Row IC, Session 2b: the order of a man on his TASK TO PROVE HIMSELF
        # — the trial's own words ("On a task to prove himself — 2 turns
        # left: marches on Tyrol as this turn ends"); "" for any other order.
        # The card then offers no cancel and no change: he takes no orders.
        "trial": _trial_words(marshal),
        # ... and the place his task marches on as THIS turn ends ("" for
        # none): the map's badge then says "marches on Bohemia as this turn
        # ends" — "holds Franconia" over a man about to march read as a
        # contradiction to two of three blind readers.
        "goes_for": (_shown_name(str(getattr(order, "opening_take", None) or ""))
                     if _trial_words(marshal) and getattr(order, "opening_take", None) else ""),
    }


def _trial_words(marshal) -> str:
    """Row IC, Session 2b: `trial.status_words` ("" for a man on no task)."""
    from backend.game_logic import trial as _trial
    return _trial.status_words(marshal) if _trial.on_trial(marshal) else ""


def _watch_keys(order) -> Dict:
    """CC-4 / D8, then row IC (IC-9): the order road's watch keys — `watch`,
    the if-thens still unused in the ONE phrase each (`if_thens.describe`),
    `watch_who`, whom the first of them watches for, `watch_short`, the map
    badge's few words (`if_thens.badge_words`: the first line's own IF and how
    many more wait), and `watch_left`, the count ("2 of 3 left"; "" for a
    single line)."""
    from backend.commands import if_thens as _if_thens
    live = _if_thens.unused(order)
    if not live:
        return {"watch": "", "watch_who": "", "watch_short": "",
                "watch_left": _if_thens.left_words(order)}
    first = live[0]
    who = first.get("who") or first.get("friend") or ""
    return {"watch": "; ".join(_if_thens.describe(line, _shown_name) for line in live),
            "watch_who": (_shown_name(who) if who else
                          (str(first.get("place")) if first.get("place") else "the enemy")),
            "watch_short": _if_thens.badge_words(order, _shown_name),
            "watch_left": (_if_thens.left_words(order)
                           if len(_if_thens.lines(order)) > 1 else "")}


def order_eta_phrase(order, current_turn: int, *, movement_range: int = 1,
                     location: Optional[str] = None) -> str:
    """LV-D3: the dispatch's clause for a standing order — "" when there is
    nothing to say, else " — arrives next turn" / " — 3 turns out" /
    " — holds 2 more turns" and the pursuit/support variants. Start-of-turn
    reading (the turn is still to play; CRT-4-X1: read before the tick, on
    the one clock). ``location`` — CC-X16, see `order_turns_remaining`."""
    remaining = order_turns_remaining(order, current_turn, including_current=False,
                                      movement_range=movement_range,
                                      before_tick=True, location=location)
    cmd = getattr(order, "command_type", "")
    if order_is_timed(order):
        if remaining <= 0:
            return ""
        return f" — holds {remaining} more turn{'s' if remaining != 1 else ''}"
    if remaining <= 0:
        return ""
    if cmd == "PURSUE":
        return " — closes next turn" if remaining == 1 else f" — {remaining} turns behind him"
    if cmd == "SUPPORT":
        return " — joins him next turn" if remaining == 1 else f" — {remaining} turns out"
    return " — arrives next turn" if remaining == 1 else f" — {remaining} turns out"


def count_order_turns(order, current_turn: int, *, including_current: bool = True) -> int:
    """CR-7-9 — THE timer rule, read by the checker AND the Strategic Ledger.

    A HOLD (or any non-SUPPORT order) counts the turn it was given: the
    enemy phase of that turn is fought with him already holding, and the
    strategic tick that reads the timer runs at that turn's end, before the
    counter advances — so `hold for 1 turn` ends with the turn it was given,
    exactly as the Ledger's "1 turn(s) remaining" promised.

    A SUPPORT counts from the turn AFTER he reaches the ally: the enemy phase
    precedes the strategic tick that lands him, so the arrival turn gave no
    support — `support Davout for 3 turns` is three enemy phases at his side.

    ``including_current`` True = the tick (the turn being closed counts);
    False = the Ledger at the start of a turn (that turn is still to play), so
    ``max_turns − count`` is the end-turns left and is ≥ 1 on every live order.
    """
    current = int(current_turn)
    if order.command_type == "SUPPORT":
        if order.arrived_turn is None:
            return 0
        counted = current - int(order.arrived_turn)          # arrival turn excluded
    else:
        counted = current - int(order.started_turn) + 1      # issuing turn included
    if not including_current:
        counted -= 1
    return max(0, counted)


class StrategicOrderProcessor:
    """
    Executes strategic orders during turn processing.

    Usage:
        processor = StrategicOrderProcessor(command_executor)
        reports = processor.process_strategic_orders(world, game_state)
    """

    def __init__(self, command_executor):
        """
        Args:
            command_executor: CommandExecutor instance for action execution
        """
        self.executor = command_executor

    @staticmethod
    def _attach_redemption_if_needed(result: Dict, marshal, world) -> Dict:
        """Check redemption threshold after a trust penalty and attach to result."""
        if not (marshal and world and hasattr(world, 'disobedience_system')):
            return result
        event = world.disobedience_system.check_redemption_threshold(marshal, world)
        if event:
            result["redemption_event"] = event
            result["state"] = "awaiting_redemption_choice"
        return result

    def process_strategic_orders(self, world, game_state: Dict) -> List[Dict]:
        """
        Process strategic orders for all player marshals.

        Called at START of player's turn, AFTER enemy phase, BEFORE advance_turn().
        This timing ensures we can see battles_this_turn for cannon fire detection.

        Returns:
            List of reports for UI display
        """
        from backend.display_names import (
            humanize_entity_name as _hum,
        )

        reports = []

        print(f"[STRATEGIC] Processing orders for turn {world.current_turn}")

        # Process in deterministic order (alphabetical by name)
        marshals_with_orders = sorted(
            [m for m in world.marshals.values()
             if m.nation == world.player_nation and m.in_strategic_mode],
            key=lambda m: m.name
        )

        # Two-pass processing to prevent alphabetical starvation:
        # Pass 1: Execute all non-interrupting orders (movement, holds, etc.)
        # Pass 2: Check for interrupts and present the first one
        deferred_marshals = []

        # Row IC (IC-9) — EXACT ORDERS: the if-thens, read on ONE board (as
        # the enemy left it) and carried out by rank, before any standing
        # order moves a corps. A man whose line fired has done his one thing
        # this turn; only a fresh march it gave him is walked below.
        acted_on_a_line = self._if_thens_pass(world, game_state, marshals_with_orders, reports)

        for marshal in marshals_with_orders:
            # GE-1 verification round: the Emperor killed in his OWN
            # standing order ends the war inside this pass — no later
            # order marches after him (Soult fought a whole new battle,
            # counted on the end screen, after the Emperor had fallen).
            if getattr(world, "game_over", False):
                break
            order = marshal.strategic_order

            # ═══════════════════════════════════════════════════════════
            # PHASE M: Skip dead marshals and clear their orders
            # ═══════════════════════════════════════════════════════════
            if marshal.strength <= 0:
                marshal.strategic_order = None
                # [7A-2] Clear holding state on dead marshal
                marshal.holding_position = False
                marshal.hold_region = ""
                # [7A-8] Clear pending interrupt on dead marshal
                marshal.pending_interrupt = None
                print(f"[STRATEGIC] {marshal.name}: SKIP - marshal defeated, order cleared")
                continue

            # FA-S17-3 (slice 17, Phase 3, September 11 2026): the roster is
            # taken once, but an EARLIER corps' step this pass can consume a
            # later corps' order — measured on the tyrant/austerlitz board at
            # world turn 7: Bernadotte's PURSUE beat Mack at Bohemia and his
            # advance into Hungary took the co-located Ney along, whose fresh
            # MOVE_TO the attack-movement cleared; the loop then printed
            # `order.command_type` on None, the end turn raised, and the turn
            # could not be ended at all (the driver's run BLOCKED). The loop's
            # own read above is FRESH — it happens when the loop reaches this
            # marshal, after the earlier steps — so the missing piece was the
            # None check, not a re-read (a re-read was measured INERT by the
            # sweep and removed); a consumed order is reported, never
            # dereferenced (pass 2's `_execute_strategic_turn` already
            # guards `not order`).
            if order is None:
                print(f"[STRATEGIC] {marshal.name}: SKIP - order consumed by an earlier step this pass")
                reports.append({
                    "marshal": marshal.name,
                    "command": "",
                    "order_status": "consumed",
                    "destination": "",
                    "turns_remaining": 0,
                    "message": (f"{marshal.name}'s standing order was overtaken this turn — "
                                f"he marched with a colleague's action and stands at "
                                f"{marshal.location}, awaiting your next word."),
                })
                continue

            print(f"[STRATEGIC] {marshal.name}: {order.command_type} -> {order.target} "
                  f"(issued turn {getattr(order, 'issued_turn', '?')})")

            # Row IC, Session 3 (IC-10): a task ON HIS OWN is carried out by
            # its own pass, FIRST of all when the turn ends (`own_order.
            # the_pass`, D6) — never here: no march of the order's own, no
            # sally, no cannon-fire redirect, no stalemate question (D30). His
            # if-thens were read above, on a night he waited.
            if getattr(order, "own", None) is not None:
                continue
            # Row IC, Session 3b: nor the FOLLOW order of a man in an army's
            # task — he moved in that same pass, right after his commander and
            # before the enemy (`army_task.followers_night`).
            from backend.commands import army_task as _army_task
            if _army_task.following(world, marshal) is not None:
                continue

            # CC-X9: a pursuit whose quarry is off the board ends NOW. The
            # issuing-turn skip below, the recovery / wound pauses and the
            # reinforcement skip all pass over `_execute_pursue`'s own check,
            # so a first-step kill left "Pursue Archduke John (tracking)" on
            # the Orders tab a turn after John's corps was destroyed (the
            # user's live campaign, turn 6).
            _fate = quarry_fate(world, order)
            if _fate:
                reports.append(self._complete_order(
                    marshal, world, pursuit_over(_hum(order.target), _fate)))
                continue
            # CC-X19: the support's sibling — a friend off the board breaks
            # it now, on `_execute_support`'s own words.
            if support_friend_fallen(world, order):
                reports.append(self._break_order(
                    marshal, world, f"{order_target_display(order.target)} has fallen"))
                continue

            # CC-4 / D8, then row IC (IC-9): a man whose if-then fired (the
            # sub-pass above — after the enemy phase, BEFORE the issuing-turn
            # skip, the sally and the cannon interrupt) is done for this turn:
            # one thing a turn. A fall back or a march leaves him a fresh
            # road, walked by the rest of this pass this very tick.
            if marshal.name in acted_on_a_line:
                # Row IC, Session 2b (the review, IC2B-V7): a man on his task
                # whose line fired tonight has done his one thing — the take
                # announced for tonight is DROPPED and said, never run a night
                # late (`trial.drop_take`; a no-op for every other man).
                from backend.game_logic import trial as _trial_take
                _dropped = _trial_take.drop_take(
                    marshal, "he carried out a line of his orders instead")
                if _dropped is not None:
                    reports.append(_dropped)
            if marshal.name in acted_on_a_line and not acted_on_a_line[marshal.name]:
                continue

            # Row IC, Session 2b — the TAKE of a man on his task to prove
            # himself (`StrategicOrder.opening_take`): run ONCE, tonight, at
            # no cost, the way a fired if-then attacks — BEFORE the
            # issuing-turn skip, because the night his task is given is its
            # first night — then cleared; his hold stands where he ends
            # (`trial.run_take`, which takes one last look with the
            # proposal's own reader and says why when he stays put).
            if getattr(order, "opening_take", None):
                from backend.game_logic import trial as _trial
                if _trial.on_trial(marshal):
                    reports.append(_trial.run_take(
                        self.executor, marshal, order, world, game_state))
                    continue
                order.opening_take = None   # no task carries it: an orphan is dropped

            # Skip orders issued THIS turn — first step already executed by executor.py
            issued = getattr(order, 'issued_turn', None)
            if (issued is not None and issued == world.current_turn
                    and _arrived_on_the_first_step(marshal, order)):
                # SFR-D21: the march is done — completed at this tick by the
                # arrival handler the next tick would have run.
                reports.append(self._handle_move_to_arrival(marshal, world, game_state))
                continue
            if issued is not None and issued == world.current_turn:
                print(f"[STRATEGIC] {marshal.name}: SKIP - order issued this turn")
                # CR-7-9: the issuing turn's tick COUNTS — a `hold for 1
                # turn` given this turn ends with it, as the Ledger's
                # "1 turn(s) remaining" promised; the first step stays
                # un-repeated (the skip below), the condition is read.
                progress_note = ""
                if order.condition:
                    met, reason = self._check_condition(marshal, order.condition, world)
                    if met:
                        reports.append(self._complete_order(marshal, world, reason))
                        continue
                    progress_note = reason or ""
                # Emit a status report so the player knows the order is active
                # LV-D3: ONE arithmetic with the dispatch's MARSHAL STATUS
                # (order_turns_remaining) — the two surfaces cannot drift.
                timed = order_is_timed(order)
                remaining = order_turns_remaining(
                    order, int(world.current_turn),
                    movement_range=getattr(marshal, "movement_range", 1))

                # Context-appropriate message based on order type and position
                # LV-4 / LV-9 (row EP F2): "(2 turn(s) remaining)" was the
                # engine's hedge in the player's report; the plural agrees
                # with the count now (one source, display_names.plural).
                from backend.display_names import plural as _plural
                _left = _countdown_clause(remaining)
                if order.command_type == "HOLD":
                    if marshal.location == order.target or not order.target:
                        msg = f"{marshal.name} is holding position at {marshal.location}."
                        if timed:
                            msg = (f"{marshal.name} is holding position at {marshal.location}"
                                   f"{_left}.")
                    else:
                        msg = f"{marshal.name} is marching to hold {order_target_display(order.target)}{_left}."
                elif order.command_type == "PURSUE":
                    # N27 (CA9): `order.target` is a raw marshal KEY, so
                    # this printed the camelCase key rather than the man.
                    # Same family as the already-filed N42 / S5-2.
                    msg = (f"{marshal.name} is pursuing "
                           f"{_hum(order.target)}"
                           f"{_left}.")
                elif order.command_type == "SUPPORT":
                    msg = (f"{marshal.name} is moving to support "
                           f"{_hum(order.target)}"
                           f"{_left}.")
                else:  # MOVE_TO
                    msg = f"{marshal.name} is marching to {order_target_display(order.target)}{_left}."

                if progress_note:
                    msg = f"{progress_note} {msg}"
                reports.append({
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "active",
                    "destination": order.target,
                    "turns_remaining": int(remaining),
                    "message": msg,
                })
                continue

            # SR-2e AAR-10: he answered the guns this turn — a corps moves
            # once a turn, and the battle he fought is not cannon fire to
            # him. His order stands; the march resumes next turn.
            if getattr(marshal, "reinforced_this_turn", False):
                print(f"[STRATEGIC] {marshal.name}: SKIP - reinforced a battle this turn")
                reports.append({
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "active",
                    "destination": order.target,
                    "turns_remaining": int(order_turns_remaining(
                        order, int(world.current_turn),
                        movement_range=getattr(marshal, "movement_range", 1))),
                    "message": (f"{marshal.name} answered the guns this turn "
                                f"and stands at {marshal.location}; "
                                f"{_strategic_command_flavor(order.command_type)} "
                                f"resumes next turn."),
                })
                continue

            # Check if this marshal would trigger an interrupt (new or pending)
            has_pending = getattr(marshal, 'pending_interrupt', None)
            new_interrupt = self._check_interrupts(marshal, world)
            if has_pending or new_interrupt:
                # Defer interrupt processing — execute non-interrupting marshals first
                deferred_marshals.append(marshal)
                continue

            report = self._execute_strategic_turn(marshal, world, game_state)
            if report:
                reports.append(report)

        # Pass 2: Process deferred marshals with interrupts.
        # FA-68 (slice 3, Sept 4 2026): this used to `break` after the first
        # report that required input, so a SECOND marshal raising a question
        # in the same end turn was never executed — no movement, no row, no
        # `pending_interrupt` stored — and the cannon fire he heard was gone
        # by next turn (`clear_turn_battles`). `_check_interrupts` is pure
        # and idempotent (probed), each marshal's step 2 latches his OWN
        # question, and the client queues every `requires_input` row, so the
        # break protected nothing.
        for marshal in deferred_marshals:
            if getattr(world, "game_over", False):
                break
            report = self._execute_strategic_turn(marshal, world, game_state)
            if report:
                reports.append(report)

        # Pass 3 (FA-16): the decisions no order raised.
        reports.extend(self._standalone_decision_rows(world))

        # SR-2e AAR-8: a question a later step of this pass spent (a
        # colleague's battle recruited him) is not shipped as a question.
        reports = reconcile_question_rows(world, reports)

        # LV-4 (row EP F2, Sept 25 2026): every row carries the order's
        # printed name beside the enum the client keyed on ("Ney (MOVE_TO)"
        # was the engine leaking onto the recap). ONE source, at the single
        # return, so no producer above can forget it; a row without an
        # order (consumed / retired / a standalone decision) carries "".
        # `turns_remaining` is already an int on every producer above —
        # the client's "2.0" came from a JSON float rendered raw.
        from backend.display_names import get_strategic_display
        for _row in reports:
            if not isinstance(_row, dict):
                continue
            _cmd = str(_row.get("command") or "")
            _row.setdefault("command_display",
                            get_strategic_display(_cmd) if _cmd else "")
            if "turns_remaining" in _row and _row["turns_remaining"] is not None:
                _row["turns_remaining"] = int(_row["turns_remaining"])

        return reports

    def _standalone_decision_rows(self, world) -> List[Dict]:
        """FA-16 (slice 2, Sept 4 2026): surface, or retire, the parked
        decision of every ORDER-FREE player marshal.

        The processor's roster is `in_strategic_mode` marshals only, so a
        marshal whose last stand was parked by tactical combat with no
        standing order never reached step 0a — the filed fix at `if not
        order: return None` was unreachable by construction (measured: the
        ask surfaced only on the SECOND end turn after the player happened
        to give him a strategic order). And nothing ever asked whether the
        question was still true: Ney's turn-16 question was answered on turn
        22 against an enemy three provinces away.

        A live question rides the same `requires_input` row shape step 0a
        emits — the client's report flow queues it, `main.py` promotes it
        for headless clients, the driver answers it — so no `.gd` changes.
        A dead one is retired here with its reason, and the rail row goes
        with it (FA-N68's helper). `muster_confirm` is re-validated the
        same way (review round R2-F5 — the first cut said its answer
        "re-validates itself", and it did not: see `muster_is_live`).
        """
        rows: List[Dict] = []
        from backend.notifications import dismiss_marshal_ask
        for marshal in sorted(world.get_player_marshals(), key=lambda m: m.name):
            if marshal.in_strategic_mode:
                continue  # step 0a owns the order-bound roster
            pending = standalone_decision(marshal)
            if not pending:
                continue
            if marshal.strength <= 0 or getattr(marshal, "captured_by", ""):
                # Hazard-4 idiom (PC15-4): nobody can act on a question
                # about a man who no longer stands.
                marshal.pending_interrupt = None
                dismiss_marshal_ask(world, marshal.name)
                continue
            kind = pending.get("interrupt_type")
            if kind == "last_stand":
                live, reason = last_stand_is_live(marshal, world, pending)
                if not live:
                    marshal.pending_interrupt = None
                    dismiss_marshal_ask(world, marshal.name)
                    print(f"[STRATEGIC] {marshal.name}: last stand retired — {reason}")
                    rows.append({
                        "marshal": marshal.name,
                        "command": "Last stand",
                        "order_status": "retired",
                        "decision_retired": True,
                        "message": (f"{marshal.name}'s question is overtaken, "
                                    f"Sire — {reason}. He awaits new orders."),
                    })
                    continue
            elif kind == "muster_confirm":
                live, reason = muster_is_live(marshal, world, pending)
                if not live:
                    marshal.pending_interrupt = None
                    print(f"[STRATEGIC] {marshal.name}: muster retired — {reason}")
                    rows.append({
                        "marshal": marshal.name,
                        "command": "Muster",
                        "order_status": "retired",
                        "decision_retired": True,
                        "message": (f"{marshal.name}'s muster is overtaken, "
                                    f"Sire — {reason}. He stands down."),
                    })
                    continue
            rows.append({
                "marshal": marshal.name,
                "command": "Last stand" if kind == "last_stand" else "Muster",
                "order_status": "awaiting_response",
                "requires_input": True,
                "interrupt_type": kind,
                "message": (pending.get("message")
                            or f"{marshal.name} awaits your word, Sire."),
                "options": list(pending.get("options") or []),
                "pending_interrupt": pending,
            })
        return rows

    # ══════════════════════════════════════════════════════════════════════════
    # INTERRUPT RESPONSE HANDLING (Phase D)
    # ══════════════════════════════════════════════════════════════════════════

    def handle_response(self, marshal_name: str, response_type: str,
                        choice: str, world, game_state: Dict) -> Dict:
        """The ONE seam every answer to a marshal's question passes (both
        `main.py` roads — the answer endpoint and the typed answer).

        S14G-4 (Pre-Deploy S14h part 1, October 26, 2026): the end-turn
        dispatch is built AFTER the advance has raised a corps' interrupt, so
        its row reads "HALTED at Orleanais — awaiting your word"; "Continue
        as Ordered" then marched him on and the stored line stayed on the
        page for ever. A SUCCESSFUL answer now marks the stored line answered
        ("HALTED at Orleanais — answered: continued") —
        `dispatch.mark_interrupt_answered`; S14E-30 (the dispatch shows BEFORE
        the question) is untouched. The answer itself is
        `_handle_response_body`, unchanged."""
        result = self._handle_response_body(
            marshal_name, response_type, choice, world, game_state)
        try:
            if isinstance(result, dict) and result.get("success"):
                from backend.game_logic.dispatch import mark_interrupt_answered
                mark_interrupt_answered(world, marshal_name, choice)
        except Exception as exc:
            _errors.report(exc, "strategic.handle_response: dispatch.mark_interrupt_answered")
        return result

    def _handle_response_body(self, marshal_name: str, response_type: str,
                              choice: str, world, game_state: Dict) -> Dict:
        """
        Process player's response to a strategic interrupt.

        Args:
            marshal_name: Name of the marshal with pending interrupt
            response_type: "cannon_fire", "blocked_path", "ally_moving"
            choice: Player's chosen option
            world: WorldState
            game_state: Game state dict

        Returns:
            Result dict with action taken, trust changes, order state
        """
        marshal = world.get_marshal(marshal_name)
        if not marshal:
            return {"success": False, "message": f"Marshal '{marshal_name}' not found."}

        pending = getattr(marshal, 'pending_interrupt', None)
        if not pending:
            return {"success": False,
                    "message": f"{marshal_name} has no pending interrupt."}

        # ════════════════════════════════════════════════════════════
        # W6-4 MUSTER CONFIRM (EXP-C1 + E-CA-4): a gated DIRECT attack —
        # no strategic order exists, so this branch runs BEFORE the
        # order requirement below. attack_anyway re-issues the same
        # attack with the confirmed flag (normal AP charge applies on
        # the resolved attack); cancel stands the marshal down free.
        # ════════════════════════════════════════════════════════════
        if pending.get("interrupt_type") == "muster_confirm":
            valid = pending.get("options", [])
            if choice not in valid:
                return {"success": False,
                        "message": f"Invalid choice '{choice}'. Valid: {', '.join(valid)}"}
            # Review round (R2-F5): the target may have marched, died or
            # slipped out of sight since the muster was read — retire the
            # question with the reason rather than re-issue an attack that
            # objects about a ghost.
            live, reason = muster_is_live(marshal, world, pending)
            if not live:
                marshal.pending_interrupt = None
                return {"success": True, "no_action_cost": True,
                        "decision_retired": True,
                        "message": (f"{marshal.name}'s muster is overtaken, "
                                    f"Sire — {reason}. He stands down.")}
            marshal.pending_interrupt = None
            attack_target = pending.get("target", "")
            if choice == "cancel_order":
                # S14D-X4 (October 23, 2026): the Cancel road names the free
                # preview, as the resolved road does (`what_if_line`).
                _foe = world.get_marshal(attack_target) if attack_target else None
                _preview_line = ""
                if _foe is not None:
                    from backend.commands.combat_executor import what_if_line
                    _preview_line = "\n" + what_if_line(marshal, _foe)
                return {
                    "success": True,
                    "no_action_cost": True,
                    "message": (
                        f"{marshal.name} stands down, Sire — the attack on "
                        f"{attack_target} is called off." + _preview_line
                    ),
                }
            # attack_anyway — the player has seen the muster and commits.
            return self.executor.execute(
                {"success": True,
                 "command": {"marshal": marshal.name, "action": "attack",
                             "target": attack_target,
                             "_muster_confirmed": True}},
                game_state)

        # ════════════════════════════════════════════════════════════
        # W6-7 LAST STAND (EXP-M1): a cornered aggressive marshal awaits
        # the player's word — fight to the last (one final defense at
        # +25%, the pursuit halted, survivors captured after) or attempt
        # a breakout (the escape roll at −10%). No strategic order is
        # involved, so this branch runs BEFORE the order requirement.
        # ════════════════════════════════════════════════════════════
        if pending.get("interrupt_type") == "last_stand":
            valid = pending.get("options", [])
            if choice not in valid:
                return {"success": False,
                        "message": f"Invalid choice '{choice}'. Valid: {', '.join(valid)}"}
            from backend.notifications import dismiss_marshal_ask
            # FA-16 (slice 2): the question is answered against the enemy
            # who asked it, where he asked it — or not at all. A stale ask
            # is retired here rather than fought through.
            live, reason = last_stand_is_live(marshal, world, pending)
            if not live:
                marshal.pending_interrupt = None
                dismiss_marshal_ask(world, marshal.name)
                return {"success": True, "no_action_cost": True,
                        "decision_retired": True,
                        "message": (f"{marshal.name}'s question is overtaken, "
                                    f"Sire — {reason}. He awaits new orders.")}
            marshal.pending_interrupt = None
            # PC-9: the rail notice exists only to make an UNANSWERED last
            # stand visible. It was never retired when the player answered,
            # so a turn-3 alert was still sitting in the tray at turn 42 —
            # for a marshal whose fate had been decided 39 turns earlier.
            # FA-N68: one helper now, shared with every other road a
            # question can end on.
            dismiss_marshal_ask(world, marshal.name)
            enemy = world.get_marshal(pending.get("enemy", ""))
            combat = self.executor._combat
            # DDB-16 (Pre-Deploy S13b part 2): every answer names its fate
            # (`last_stand_fate`: fallen / escaped / captured) and the client
            # prints it on its own line — the answer's result never reached
            # the window for Lannes, Ney or Murat.
            if choice == "fight_to_the_last":
                msg = combat._resolve_last_stand_fight(marshal, enemy, world)
                return {"success": True, "no_action_cost": True,
                        "last_stand_fate": "fallen",
                        "message": msg}
            # attempt_breakout — the escape roll at −10%.
            import random
            # WS-11 (row BA): the breakout's own dice, so a reload answers the
            # same question with the same roll (None on the `historical` seed).
            from backend.commands.combat_executor import battle_dice
            _breakout_rng = battle_dice(world, marshal, pending.get("enemy", ""),
                                        marshal.location, kind="breakout")
            escape_chance = (combat.MARSHAL_FATE_ESCAPE_CHANCE
                             - combat.LAST_STAND_BREAKOUT_PENALTY)
            if (_breakout_rng if _breakout_rng is not None else random).random() < escape_chance:
                # NP-4 (NAPOLEON_SPEC §7.0): the Emperor's breakout is the
                # Guard's — success still burns GUARD_ESCAPE_TOLL of the
                # corps. The squares die so the berline gets out.
                toll_note = ""
                if getattr(marshal, "is_sovereign", False):
                    toll = int(marshal.strength * combat.GUARD_ESCAPE_TOLL)
                    # GE-1 verification round: a SPENT Guard (the question's
                    # own word — "men cannot buy another road") has no toll
                    # left to pay. Paying it anyway rubbled the corps to 0
                    # under the words "cuts his way out", and the next
                    # attrition sweep handed a standing, zero-strength
                    # Emperor to whatever court the fallback found.
                    # GE-D2 (GE-V): the SPENT floor is the one the toll
                    # respects — the same line `_check_marshal_fate` asks at.
                    if (int(marshal.strength) - toll
                            < int(getattr(combat, "GUARD_SPENT_FLOOR",
                                          getattr(combat, "GUARD_RUBBLE_FLOOR", 50)))):
                        toll_note = (" The Guard is spent — the Emperor cuts "
                                     "his way out with the last of his escort.")
                    else:
                        if toll > 0:
                            marshal.take_casualties(toll)
                        toll_note = (f" The Guard bought the road with its own "
                                     f"ranks — {toll:,} men fall covering the "
                                     f"escape.")
                # Aug 30, 2026 review: NOT `_apply_forced_retreat_or_break`.
                # This interrupt is only ever raised for an ENCIRCLED marshal
                # (the producer sets it when `get_safe_retreat_destination`
                # returns None), so that call asked the same question again,
                # got the same None, and shattered the army to 3-10% — a won
                # roll paying the toll AND the rout, under the words "cuts his
                # way out".
                msg = combat.apply_successful_breakout(marshal, enemy, world)
                return {"success": True, "no_action_cost": True,
                        "last_stand_fate": "escaped",
                        "message": (f"{marshal.name} cuts his way out!"
                                    f"{toll_note} {msg}")}
            msg = combat._capture_marshal(
                marshal, getattr(enemy, "nation", "") or
                pending.get("enemy_nation", ""), world,
                context="failed_breakout")
            return {"success": True, "no_action_cost": True,
                    "last_stand_fate": "captured",
                    "message": (f"The breakout fails — {msg}")}

        order = marshal.strategic_order
        if not order:
            marshal.pending_interrupt = None
            return {"success": False,
                    "message": f"{marshal_name} has no active strategic order."}

        # Validate choice against stored options
        valid_options = pending.get("options", [])
        if choice not in valid_options:
            return {"success": False,
                    "message": f"Invalid choice '{choice}'. Valid: {', '.join(valid_options)}"}

        # Clear pending interrupt before processing
        marshal.pending_interrupt = None

        # Route to appropriate handler
        interrupt_type = pending.get("interrupt_type", response_type)

        if interrupt_type == "cannon_fire":
            return self._respond_cannon_fire(marshal, order, choice, pending, world, game_state)
        elif interrupt_type in ("contact", "contact_bad_odds", "destination_blocked"):
            return self._respond_blocked_path(marshal, order, choice, pending, world, game_state)
        elif interrupt_type == "ally_moving":
            return self._respond_ally_moving(marshal, order, choice, pending, world, game_state)
        elif interrupt_type in ("combat_stalemate", "repeated_combat"):
            return self._respond_combat_stalemate(marshal, order, choice, pending, world, game_state)
        else:
            return {"success": False,
                    "message": f"Unknown interrupt type: {interrupt_type}"}

    @staticmethod
    def _abandon_for_the_guns(marshal) -> None:
        """The cannon-fire abandonment, taken only once the guns were
        actually answered (review round R1-F1)."""
        marshal.strategic_order = None
        clear_order_bound_interrupt(marshal)  # NPC-2
        marshal.holding_position = False
        marshal.hold_region = ""

    def _respond_cannon_fire(self, marshal, order, choice, pending,
                             world, game_state) -> Dict:
        """Handle player response to cannon fire interrupt."""
        battle_location = pending.get("battle_location", "unknown")
        trust_change = 0

        if choice == "investigate":
            # Cancel current order, attack or move toward battle
            cmd_flavor = _strategic_command_flavor(order.command_type)
            # FA slice 3 review round (R1-F1): abandoned only for a battle
            # fought or a march made — see `_abandon_for_the_guns`.

            # Distance-based: attack if adjacent with enemy, otherwise move
            is_cavalry = getattr(marshal, 'cavalry', False)
            attack_range = getattr(marshal, 'movement_range', 1) if is_cavalry else 1
            path_to_battle = world.find_path(marshal.location, battle_location)
            distance = len(path_to_battle) - 1 if path_to_battle else 999

            enemies_at_battle = [
                m for m in world.get_enemies_of_nation(marshal.nation)
                if m.location == battle_location and m.strength > 0
            ]

            print(f"[CANNON FIRE INVESTIGATE] {marshal.name}: distance={distance}, "
                  f"attack_range={attack_range}, enemies={[e.name for e in enemies_at_battle]}")
            print(f"[CANNON FIRE INVESTIGATE] {marshal.name}: Location BEFORE = {marshal.location}")

            if distance <= attack_range and enemies_at_battle:
                # Within range — attack!
                action_result = self.executor.execute(
                    {"command": {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": enemies_at_battle[0].name,
                        "_strategic_execution": True
                    }},
                    game_state
                )
                action_msg = action_result.get("message", "")
                print(f"[CANNON FIRE INVESTIGATE] {marshal.name}: Location AFTER = {marshal.location}")
                if attack_was_refused(action_result):
                    return {
                        "success": True,
                        "no_action_cost": True,
                        "message": (f"{marshal.name} cannot reach the guns at "
                                    f"{battle_location} — {refusal_reason(action_result)} "
                                    f"{cmd_flavor.capitalize()} continues."),
                        "order_cleared": False,
                        "trust_change": trust_change,
                        "action_taken": "attack_refused",
                        **refusal_keys(action_result),
                    }
                self._abandon_for_the_guns(marshal)
                return _carry_combat_fields({
                    "success": True,
                    "message": f"{marshal.name} abandons {cmd_flavor} and "
                               f"charges into battle at {battle_location}! {action_msg}".strip(),
                    "order_cleared": True,
                    "trust_change": trust_change,
                    "action_taken": "attack",
                    "action_events": action_result.get("events", []),
                }, action_result)
            else:
                # Too far to attack — move step-by-step toward battle
                steps = min(attack_range, distance) if distance < 999 else 0
                moved_to = None
                for i in range(steps):
                    if not path_to_battle or len(path_to_battle) < 2:
                        break
                    next_step = path_to_battle[1 + i]
                    # Check for enemies blocking the step
                    enemies_blocking = world.get_enemies_in_region(next_step, marshal.nation)
                    if enemies_blocking:
                        break
                    move_result = self.executor.execute(
                        {"command": {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": next_step,
                            "_strategic_execution": True
                        }},
                        game_state
                    )
                    if move_result.get("success"):
                        moved_to = next_step
                    else:
                        break

                print(f"[CANNON FIRE INVESTIGATE] {marshal.name}: Location AFTER = {marshal.location}")
                if moved_to:
                    self._abandon_for_the_guns(marshal)
                    msg = (f"{marshal.name} abandons {cmd_flavor} and "
                           f"rushes toward the guns at {battle_location}! "
                           f"Moved to {moved_to}.")
                else:
                    # No step could be made: the order stands.
                    return {
                        "success": True,
                        "no_action_cost": True,
                        "message": (f"{marshal.name} turns toward {battle_location} but "
                                    f"cannot advance — {cmd_flavor.capitalize()} continues."),
                        "order_cleared": False,
                        "trust_change": trust_change,
                        "action_taken": "investigate_refused",
                    }
                return {
                    "success": True,
                    "message": msg,
                    "order_cleared": True,
                    "trust_change": trust_change,
                    "action_taken": "investigate"
                }

        elif choice == "continue_order":
            # Resume strategic order — marshal ignores cannon fire
            # FA-S16-D1: the CHARGE reads the same constant the QUOTE does.
            # They were two separate literals, so editing one would have made
            # the button lie.
            trust_change = CANNON_FIRE_CONTINUE_TRUST
            if hasattr(marshal, 'trust'):
                # …and `trust_change` is what was APPLIED, not what was asked
                # for. `Trust.modify` returns the real delta, so a clamp at
                # 0 or 100 — and `SovereignTrust.modify`, which always
                # returns 0 — can no longer be reported as a payment the
                # marshal never made. Measured: Napoleon's popup read
                # "Continue as Ordered (trust -2)" and charged nothing.
                trust_change = marshal.trust.modify(trust_change)

            # Suppress cannon fire re-trigger for 1 turn (prevents infinite loop)
            marshal.cannon_fire_ignored_turn = world.current_turn

            # Execute one movement step so the marshal actually progresses
            move_result = self._execute_movement_step(marshal, world, game_state)
            move_msg = move_result.get("message", "") if move_result else ""

            return self._attach_redemption_if_needed({
                "success": True,
                # FA-52: "continues the march" regardless of the order.
                # This was the ONLY arm in the function that did not read the
                # order's own type — measured, a marshal under a HOLD was
                # told he "reluctantly continues the march" and then, in the
                # same sentence, that he fortified where he stood.
                #
                # ⛔ AND THE FIRST FIX OF IT WAS WORSE. Slice 16b dropped
                # `_strategic_command_flavor` straight into the verb slot,
                # and that function returns a NOUN phrase ("his march", "his
                # position"), so the sentence the player actually read was
                # **"Davout reluctantly his march, ignoring cannon fire at
                # Swabia."** The slice's own pin was GREEN on it, because it
                # only asserted the OLD string was absent. A finite verb is
                # needed, for all four order types.
                "message": f"{marshal.name} reluctantly "
                           f"{_continue_order_verb(order.command_type)}, "
                           f"ignoring cannon fire at {battle_location}. "
                           f"{move_msg}".strip(),
                "order_cleared": False,
                "trust_change": trust_change,
                "action_taken": "continue_order",
                "movement_executed": bool(move_result and move_result.get("success"))
            }, marshal, world)

        elif choice == "hold_position":
            # Cancel order, stay put
            cmd_flavor = _strategic_command_flavor(order.command_type)
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            # FA-S16-D1: the hold arm reads its constant too. It was the same
            # two-literal drift the continue arm had — the button quoted `CANNON_FIRE_HOLD_TRUST` while a separate `-3` did the charging, so
            # editing one would have made the other lie. Found by the sweep:
            # a mutation on the constant alone was INERT.
            trust_change = CANNON_FIRE_HOLD_TRUST
            if hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} halts and holds position, "
                           f"abandoning {cmd_flavor}.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "hold_position"
            }, marshal, world)

        return {"success": False, "message": f"Unknown cannon_fire choice: {choice}"}

    def _respond_blocked_path(self, marshal, order, choice, pending,
                              world, game_state) -> Dict:
        """Handle player response to blocked path (enemy contact)."""
        enemy_name = pending.get("enemy", "unknown")
        blocked_region = pending.get("location", "unknown")
        trust_change = 0

        if choice in ("attack", "attack_anyway"):
            # FA slice 3 review round (R1-F3/F4): the question may be STALE
            # — the enemy phase moved the blocker, or a peace was signed —
            # and the answer used to fight whoever the executor could find.
            live, reason = contact_is_live(marshal, world, pending)
            if not live:
                return {
                    "success": True,
                    "no_action_cost": True,
                    "decision_retired": True,
                    "message": (f"{marshal.name}'s contact is overtaken, Sire — "
                                f"{reason}. "
                                f"{_strategic_command_flavor(order.command_type).capitalize()} "
                                f"continues."),
                    "order_cleared": False,
                    "trust_change": 0,
                    "action_taken": "contact_retired",
                }
            # Attack the blocking enemy
            _contact_cmd = {
                "marshal": marshal.name,
                "action": "attack",
                "target": enemy_name,
                "_strategic_execution": True,
            }
            if THE_ANSWERED_CONTACT_PRINTS_ITS_MUSTER:
                # the player has seen the odds word and commits: the muster
                # block rides the battle, the confirm popup stays off
                _contact_cmd["_muster_confirmed"] = True
            result = self.executor.execute({"command": _contact_cmd}, game_state)
            if attack_was_refused(result):
                # FA-15 (slice 3): the answered 'attack' the executor REFUSED
                # read "Davout attacks Moore. <barred>. Assault failed —
                # orders cancelled" — a battle that never happened, charged a
                # failed attempt. The refusal ends the order, says why, and
                # touches no combat record.
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2
                marshal.holding_position = False
                marshal.hold_region = ""
                return {
                    "success": True,
                    "message": (f"{marshal.name} cannot attack {_shown_name(enemy_name)} — "
                                f"{refusal_reason(result)} "
                                f"{_strategic_command_flavor(order.command_type).capitalize()} "
                                f"ends; he awaits new orders."),
                    "order_cleared": True,
                    "trust_change": 0,
                    "action_taken": "attack_refused",
                    **refusal_keys(result),
                }

            combat_success = result.get("success", False)
            combat_msg = result.get("message", "")
            cmd_flavor = _strategic_command_flavor(order.command_type)

            victor = fought_battle_victor(result, marshal.name)
            if victor is None:
                # Not an assault at all — a staged dialogue, a minted
                # order. The executor's own sentence; the order stands;
                # no attempt is charged.
                return _carry_combat_fields({
                    "success": True,
                    "no_action_cost": True,
                    "message": (f"{marshal.name} cannot bring {_shown_name(enemy_name)} to "
                                f"battle — {combat_msg}").strip(),
                    "order_cleared": False,
                    "trust_change": 0,
                    "action_taken": "attack_not_made",
                }, result)
            if victor == "":
                # A stalemate: the FA-34 ruling — the order stands, one
                # attempt charged, the next contact asks again (R2-F4:
                # this arm used to cancel where `continue_order` kept).
                order.combat_attempts = getattr(order, 'combat_attempts', 0) + 1
                order.last_combat_enemy = enemy_name
                order.last_combat_turn = world.current_turn
                return _carry_combat_fields({
                    "success": True,
                    "message": (f"{marshal.name} attacks {_shown_name(enemy_name)}. {combat_msg} "
                                f"The assault was inconclusive — {cmd_flavor} continues."),
                    "order_cleared": False,
                    "trust_change": 0,
                    "action_taken": "attack",
                }, result)
            battle_victor = victor
            if combat_success and battle_victor == marshal.name:
                # Victory — reset attempts, continue order
                order.combat_attempts = 0
                return _carry_combat_fields({
                    "success": True,
                    "message": f"{marshal.name} attacks {_shown_name(enemy_name)} and wins! "
                               f"Continuing {_strategic_command_flavor(order.command_type)}. {combat_msg}",
                    "order_cleared": False,
                    "trust_change": 0,
                    "action_taken": "attack"
                }, result)
            else:
                # GE-1 review round: the fight that ended the war (the
                # Emperor killed in this assault) is the last word — no
                # "orders cancelled, marshal awaits new instructions" for a
                # sovereign who is dead, on a campaign that is over.
                from backend.game_logic import game_end as _ge_last
                if _ge_last.terminal_ending(world) is not None:
                    marshal.strategic_order = None
                    return _carry_combat_fields({
                        "success": True,
                        "message": f"{marshal.name} attacks {_shown_name(enemy_name)}. {combat_msg}",
                        "order_cleared": True,
                        "trust_change": 0,
                        "action_taken": "attack"
                    }, result)
                # Loss or stalemate — increment attempts, break order
                order.combat_attempts = getattr(order, 'combat_attempts', 0) + 1
                order.last_combat_enemy = enemy_name
                order.last_combat_turn = world.current_turn
                marshal.strategic_order = None
                # [7A-2] Clear holding state
                marshal.holding_position = False
                marshal.hold_region = ""
                return _carry_combat_fields({
                    "success": True,
                    "message": f"{marshal.name} attacks {_shown_name(enemy_name)}. {combat_msg} "
                               f"Assault failed — orders cancelled, marshal awaits new instructions.",
                    "order_cleared": True,
                    "trust_change": 0,
                    "action_taken": "attack"
                }, result)

        elif choice == "go_around":
            # Recalculate path avoiding ALL enemy regions (not just the one)
            # NPC-5 (review round): ONE source, shared with the
            # executor's first-step copy — see `resolve_order_destination`.
            destination = resolve_order_destination(world, marshal, order)
            enemy_regions = self._get_enemy_occupied_regions(
                marshal.nation, world, marshal=marshal)
            # MOVE_TO and HOLD use weighted pathfinding for terrain-aware rerouting
            use_weighted = (order.command_type in ("MOVE_TO", "HOLD"))
            # FA slice 5: a reroute prefers a lawful corridor and must
            # still AVOID what it fled (it used to be terrain-only).
            new_path, _ = plot_route(
                world, marshal, destination, use_weighted=use_weighted,
                avoid_regions=enemy_regions, avoid_is_law=True)
            if new_path:
                order.path = list(new_path)
                # Execute one movement step along the new path
                move_result = self._execute_movement_step(marshal, world, game_state)
                move_msg = move_result.get("message", "") if move_result else ""
                return {
                    "success": True,
                    "message": f"{marshal.name} reroutes around {blocked_region}. {move_msg}".strip(),
                    "order_cleared": False,
                    "trust_change": 0,
                    "action_taken": "go_around",
                    "movement_executed": bool(move_result and move_result.get("success"))
                }
            else:
                # No safe path exists — break order
                marshal.strategic_order = None
                # [7A-2] Clear holding state
                marshal.holding_position = False
                marshal.hold_region = ""
                return {
                    "success": True,
                    "message": f"No safe route around {blocked_region}. "
                               f"Orders cancelled.",
                    "order_cleared": True,
                    "trust_change": 0,
                    "action_taken": "go_around_failed"
                }

        elif choice == "hold_position":
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            # First-step cancel = 0 trust penalty (order never really started)
            is_first_step = pending.get("is_first_step", False)
            trust_change = 0 if is_first_step else -3
            if trust_change != 0 and hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} holds position, "
                           f"abandoning {_strategic_command_flavor(order.command_type)}.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "hold_position"
            }, marshal, world)

        elif choice == "cancel_order":
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            # First-step cancel = 0 trust penalty (order never really started)
            is_first_step = pending.get("is_first_step", False)
            trust_change = 0 if is_first_step else -3
            if trust_change != 0 and hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} cancels {_strategic_command_flavor(order.command_type)}.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "cancel_order"
            }, marshal, world)

        return {"success": False, "message": f"Unknown blocked_path choice: {choice}"}

    def _respond_ally_moving(self, marshal, order, choice, pending,
                             world, game_state) -> Dict:
        """Handle player response to supported ally moving."""
        ally_name = pending.get("ally", order.target)
        trust_change = 0

        if choice == "follow":
            # Update path to ally's new location and execute movement
            ally = world.get_marshal(ally_name)
            if ally:
                new_path = self._get_personality_aware_path(
                    marshal, ally.location, world)
                if new_path:
                    order.path = new_path
                    # Execute one movement step along the new path
                    move_result = self._execute_movement_step(marshal, world, game_state)
                    move_msg = move_result.get("message", "") if move_result else ""
                    return {
                        "success": True,
                        "message": f"{marshal.name} adjusts course to follow "
                                   f"{ally_name} to {ally.location}. {move_msg}".strip(),
                        "order_cleared": False,
                        "trust_change": 0,
                        "action_taken": "follow",
                        "movement_executed": bool(move_result and move_result.get("success"))
                    }
            return {
                "success": True,
                "message": f"{marshal.name} cannot reach {ally_name}. "
                           f"Holding position.",
                "order_cleared": False,
                "trust_change": 0,
                "action_taken": "follow_failed"
            }

        elif choice == "hold_current":
            # Pause — wait for ally to return or new orders
            return {
                "success": True,
                "message": f"{marshal.name} holds current position, "
                           f"awaiting {ally_name}'s return.",
                "order_cleared": False,
                "trust_change": 0,
                "action_taken": "hold_current"
            }

        elif choice == "cancel_support":
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            trust_change = -3
            if hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} abandons reinforcement orders for {ally_name}.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "cancel_support"
            }, marshal, world)

        return {"success": False, "message": f"Unknown ally_moving choice: {choice}"}

    def _respond_combat_stalemate(self, marshal, order, choice, pending,
                                   world, game_state) -> Dict:
        """Handle player response to combat stalemate or repeated combat interrupt."""
        enemy_name = pending.get("enemy", pending.get("target", order.target))

        if choice in ("continue_order", "attack_again"):
            # FA-34 (slice 3, Sept 4 2026): the client labels this button
            # "Continue as Ordered" and it CANCELLED the order — the one
            # free-looking answer was the one that threw the march away
            # (measured: the same "march to London" re-issued three turns
            # later created a fresh order). The order now STANDS; the loop
            # guard it was pretending to be already exists —
            # `order.combat_attempts` + `_should_auto_attack` stop a free
            # re-attack on the same man, and the next contact asks with the
            # "Previous assault was inconclusive" copy.
            return {
                "success": True,
                "message": (f"{marshal.name} presses on — "
                            f"{_strategic_command_flavor(order.command_type)} "
                            f"continues."),
                "order_cleared": False,
                "trust_change": 0,
                "action_taken": choice
            }

        elif choice == "hold_position":
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            trust_change = STALEMATE_ABANDON_TRUST   # FA-S16-D5: the quoted number
            if hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} holds position after the engagement with {_shown_name(enemy_name)}.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "hold_position"
            }, marshal, world)

        elif choice == "cancel_order":
            marshal.strategic_order = None
            # [7A-2] Clear holding state
            marshal.holding_position = False
            marshal.hold_region = ""
            trust_change = STALEMATE_ABANDON_TRUST   # FA-S16-D5: the quoted number
            if hasattr(marshal, 'trust'):
                trust_change = marshal.trust.modify(trust_change)
            return self._attach_redemption_if_needed({
                "success": True,
                "message": f"{marshal.name} abandons the order and awaits new instructions.",
                "order_cleared": True,
                "trust_change": trust_change,
                "action_taken": "cancel_order"
            }, marshal, world)

        return {"success": False, "message": f"Unknown combat_stalemate choice: {choice}"}

    # ══════════════════════════════════════════════════════════════════════════
    # CORE EXECUTION FLOW
    # ══════════════════════════════════════════════════════════════════════════

    def _retire_dead_decision(self, marshal, world, order) -> Optional[Dict]:
        """Step 0a's liveness arm for a standalone decision parked on an
        ORDERED marshal: retire a dead one with its reason (the order
        stands and resumes next turn), or None when it is live / absent."""
        pending = standalone_decision(marshal)
        if not pending:
            return None
        # `standalone_decision` guarantees one of the two standalone types
        # (an order-bound interrupt returns None above) — the sweep found
        # a third arm here unreachable, so there is none.
        kind = pending.get("interrupt_type")
        if kind == "last_stand":
            live, reason = last_stand_is_live(marshal, world, pending)
            noun = "question"
        else:
            live, reason = muster_is_live(marshal, world, pending)
            noun = "muster"
        if live:
            return None
        from backend.notifications import dismiss_marshal_ask
        marshal.pending_interrupt = None
        if kind == "last_stand":
            dismiss_marshal_ask(world, marshal.name)
        print(f"[STRATEGIC] {marshal.name}: {kind} retired under a standing order — {reason}")
        return {
            "marshal": marshal.name,
            "command": order.command_type,
            "order_status": "retired",
            "decision_retired": True,
            "message": (f"{marshal.name}'s {noun} is overtaken, Sire — {reason}. "
                        f"His standing order resumes next turn."),
        }

    def _execute_strategic_turn(self, marshal, world, game_state) -> Optional[Dict]:
        """Execute one turn of a marshal's strategic order — and say what the
        step cost the Descent camp (S14E-X115, the sweep of S14E-13): a standing
        march's step out of the camp provinces resets the staging count at the
        turn's end tick exactly as the order's first step does, and the turn
        report said only "marches to X"."""
        origin = marshal.location
        report = self._strategic_turn_step(marshal, world, game_state)
        if (isinstance(report, dict) and isinstance(report.get("message"), str)
                and marshal.location != origin):
            from backend.commands.movement_executor import (
                campaign_pay_note, camp_leave_note, front_note)
            report["message"] += camp_leave_note(
                world, marshal, [marshal.location], origin)
            # S14E-X67: and the campaign pay the new stop draws (said once,
            # at the step that steps onto allied or neutral soil).
            report["message"] += campaign_pay_note(
                world, marshal, marshal.location, origin)
            # S14G-7: and the front the new stop is, if it is one - the per-turn
            # march says it as the order's own first step does.
            report["message"] += front_note(world, marshal, marshal.location)
        return report

    def _strategic_turn_step(self, marshal, world, game_state) -> Optional[Dict]:
        """Execute one turn of a marshal's strategic order."""
        order = marshal.strategic_order
        if not order:
            return None

        # 0a. If marshal has a pending interrupt awaiting player response, skip execution
        if getattr(marshal, 'pending_interrupt', None):
            # Review round (R1-F3 / R2-F4): an ORDERED marshal's parked
            # decision was re-surfaced here every turn and never
            # re-validated — pass 3 skips him (`in_strategic_mode`), so a
            # dead question froze a live order behind a stale popup. The
            # standalone types take the same liveness pass 3 runs.
            retired = self._retire_dead_decision(marshal, world, order)
            if retired is not None:
                return retired
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "order_status": "awaiting_response",
                "requires_input": True,
                "interrupt_type": marshal.pending_interrupt.get("interrupt_type"),
                # FA-N60 (slice 3): the question's OWN line when the stored
                # ask carries one — the popup body is what the marshal said,
                # not a placeholder.
                "message": (marshal.pending_interrupt.get("message")
                            or f"{marshal.name} awaits your orders."),
                "options": marshal.pending_interrupt.get("options", []),
                "pending_interrupt": marshal.pending_interrupt,
            }

        # 0b. Block execution during retreat recovery (MOVE_TO always allowed — movement isn't blocked)
        recovery = getattr(marshal, 'retreat_recovery', 0)
        if recovery > 0:
            should_pause = True
            if order.command_type in ("MOVE_TO", "SUPPORT"):
                should_pause = False  # Movement-based orders continue during recovery
                print(f"[STRATEGIC] {marshal.name}: {order.command_type} continues despite recovery (movement allowed)")
            # PURSUE and HOLD pause (need to attack/fortify)

            if should_pause:
                print(f"[STRATEGIC] {marshal.name}: PAUSED - retreat recovery ({recovery} turns left)")
                return {
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "paused",
                    "message": f"{marshal.name} is recovering from retreat "
                               f"({_plural_lv9(int(recovery), 'turn')} remaining). Order paused."
                }

        # VP-M1 "The Fortunes of War" (GE-D1, Sept 25, 2026): a WOUNDED man
        # keeps a march (MOVE_TO / SUPPORT — the corps marches under its
        # colonels) but a PURSUE or a HOLD, which must attack or fortify,
        # pauses until he is fit, exactly as the recovery pause above.
        from backend.game_logic.fortunes_of_war import is_wounded as _is_wounded
        if (_is_wounded(marshal, world)
                and order.command_type not in ("MOVE_TO", "SUPPORT")):
            _left = max(1, int(getattr(marshal, "wounded_until_turn", 0) or 0)
                        - int(getattr(world, "current_turn", 0) or 0))
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "order_status": "paused",
                "message": f"{marshal.name} is wounded "
                           f"({_plural_lv9(_left, 'turn')} until he is fit to lead). "
                           f"Order paused.",
            }

        # [7A-7] Removed dead code: aggressive HOLD expiry was duplicated here
        # and in _execute_hold(). The _execute_hold handler handles all personalities.

        # 1b. Check conditions first (until_arrives, until_relieved, etc.)
        progress_note = ""
        if order.condition:
            met, reason = self._check_condition(marshal, order.condition, world)
            if met:
                return self._complete_order(marshal, world, reason)
            progress_note = reason or ""   # CR-7-9: an all-of arm that landed

        # 2. Check for interrupts (cannon fire — LITERAL NEVER INTERRUPTS)
        interrupt = self._check_interrupts(marshal, world)
        if interrupt:
            response = self._handle_interrupt(marshal, interrupt, world, game_state)
            if response:
                # Store pending interrupt if it requires player input
                # Only set if handler didn't already set it (e.g., _handle_combat_result sets it directly)
                if response.get("requires_input") and not getattr(marshal, 'pending_interrupt', None):
                    marshal.pending_interrupt = response
                return response

        # 3. Execute command-specific logic
        handlers = {
            "MOVE_TO": self._execute_move_to,
            "PURSUE": self._execute_pursue,
            "HOLD": self._execute_hold,
            "SUPPORT": self._execute_support,
        }

        handler = handlers.get(order.command_type)
        if handler:
            result = handler(marshal, world, game_state)
            if progress_note and isinstance(result, dict) and result.get("message"):
                result["message"] = f"{progress_note} {result['message']}"
            # Store pending interrupt if handler result requires player input
            # Only set if handler didn't already set it (e.g., _handle_combat_result sets it directly)
            if result and result.get("requires_input") and not getattr(marshal, 'pending_interrupt', None):
                marshal.pending_interrupt = result
            return result

        return {
            "marshal": marshal.name,
            "command": order.command_type,
            "order_status": "error",
            "message": f"Unknown strategic command: {order.command_type}"
        }

    # ══════════════════════════════════════════════════════════════════════════
    # MOVE_TO HANDLER
    # ══════════════════════════════════════════════════════════════════════════

    def _execute_move_to(self, marshal, world, game_state) -> Dict:
        """
        Execute one turn of MOVE_TO.

        Moves marshal along path toward destination.
        Cavalry moves 2 regions/turn, infantry moves 1.
        """
        order = marshal.strategic_order

        # Determine destination (marshal snapshot or region)
        destination = order.target_snapshot_location or order.target

        # Check arrival
        if marshal.location == destination:
            return self._handle_move_to_arrival(marshal, world, game_state)

        # Check if engaged with enemy in CURRENT region (e.g., after advancing into enemy on victory)
        enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
        if enemies_here:
            return self._handle_blocked_path(
                marshal, enemies_here, marshal.location, world, game_state)

        # Ensure path exists (calculate or recalculate if empty)
        if not order.path or order.path[0] == marshal.location:
            # Strip current location from path if present
            while order.path and order.path[0] == marshal.location:
                order.path.pop(0)

            if not order.path:
                new_path = self._get_personality_aware_path(
                    marshal, destination, world, use_weighted=True)
                if new_path:
                    order.path = new_path
                else:
                    return self._break_order(marshal, world,
                                             f"No path to {destination}")

        if (order.path and not region_is_adjacent(world, marshal.location, order.path[0])):
            # FA slice 5: a road whose first step is not one march away is
            # STALE (a forced retreat, a stored reroute from another province)
            # — handing it to `move` used to reach the auto-upgrade, which
            # minted a NEW order to path[0] and silently lost the destination.
            new_path = self._get_personality_aware_path(
                marshal, destination, world, use_weighted=True)
            if new_path:
                order.path = new_path
            else:
                return self._break_order(marshal, world,
                                         f"No path to {destination}")

        if not order.path:
            return self._break_order(marshal, world, f"No path to {destination}")

        # Move up to movement_range regions
        regions_to_move = getattr(marshal, 'movement_range', 1)
        moves_made = []
        last_fail = None  # PF-8: remember why the last step failed (for feedback)
        print(f"[STRATEGIC MOVE] {marshal.name}: {marshal.location} -> {destination}, "
              f"cavalry={getattr(marshal, 'cavalry', False)}, "
              f"movement_range={regions_to_move}, path={order.path}")

        for _ in range(regions_to_move):
            if not order.path:
                break

            if marshal.location == destination:
                break

            next_region = order.path[0]

            # Check for enemies blocking the next region
            enemies = world.get_enemies_in_region(next_region, marshal.nation)
            if enemies:
                if not moves_made:  # First move blocked
                    blocked_result = self._handle_blocked_path(
                        marshal, enemies, next_region, world, game_state)
                    # If literal reroute, try to move on the new path this turn
                    if blocked_result and blocked_result.get("action") == "reroute":
                        if order.path:
                            rerouted_next = order.path[0]
                            rerouted_enemies = world.get_enemies_in_region(
                                rerouted_next, marshal.nation)
                            if not rerouted_enemies:
                                move_result = self.executor.execute(
                                    {"command": {
                                        "marshal": marshal.name,
                                        "action": "move",
                                        "target": rerouted_next,
                                        "_strategic_execution": True
                                    }}, game_state)
                                if move_result.get("success"):
                                    order.path.pop(0)
                                    moves_made.append(rerouted_next)
                                    blocked_result["message"] += (
                                        f" Moves to {rerouted_next}.")
                                    blocked_result["regions_moved"] = moves_made
                    return blocked_result
                else:
                    break  # Moved some, stop at blockage

            # Execute move through executor (skip objections + action cost)
            result = self.executor.execute(
                {"command": {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": next_region,
                    "_strategic_execution": True
                }},
                game_state
            )

            if result.get("success"):
                order.path.pop(0)
                moves_made.append(next_region)
                print(f"[STRATEGIC] {marshal.name}: moved -> {next_region} "
                      f"(path remaining: {order.path})")
            else:
                last_fail = result  # PF-8: preserve the reason (e.g. diplomatic block)
                break

        # Transit intel: regions passed through but not ended at get PARTIAL
        if len(moves_made) > 1 and marshal.nation == world.player_nation:
            for transit_region in moves_made[:-1]:
                world.update_intel_from_transit(transit_region, world.current_turn)

        # Check if we arrived after moving
        if marshal.location == destination:
            return self._handle_move_to_arrival(marshal, world, game_state)

        if moves_made:
            remaining = len(order.path)
            # CRT-4-X1: the row's count is the ONE clock (end turns, range-
            # aware); the sentence keeps the road's length as a fact.
            turns_left = order_turns_remaining(
                order, int(world.current_turn),
                movement_range=getattr(marshal, "movement_range", 1))
            return {
                "marshal": marshal.name,
                "command": "MOVE_TO",
                "order_status": "continues",
                "regions_moved": moves_made,
                "destination": destination,
                "turns_remaining": int(turns_left),
                "message": f"{marshal.name} marches to {moves_made[-1]}. "
                           f"{_plural_lv9(int(remaining), 'region')} to {destination}."
                           + _supply_warning(world, marshal)  # DDB-44
            }

        # PF-8: a stall on a DIPLOMATIC block used to return a content-free
        # "could not advance" and re-stall silently every turn. Say why — and
        # stop the eternal re-stall. First try one passability-aware reroute; if
        # that still can't take a first step, break the order with the reason.
        # DEF-5 naval §4.1 (the same idiom): a march stalled at a covered
        # strait breaks with the honest naval reason. FA slice 5: ONE copy,
        # `_stall_verdict`, shared with HOLD and SUPPORT.
        stalled = self._stall_verdict(
            marshal, order, world, last_fail, destination,
            verb="MOVE_TO", allow_reroute=True, use_weighted=True)
        if stalled is not None:
            return stalled

        return {
            "marshal": marshal.name,
            "command": "MOVE_TO",
            "order_status": "error",
            "message": f"{marshal.name} could not advance toward {destination}."
        }

    def _stall_verdict(self, marshal, order, world, last_fail, destination,
                       *, verb: str, allow_reroute: bool, use_weighted: bool,
                       toward: str = None, lapse_note: str = "") -> Optional[Dict]:
        """PF-8's stall idiom — ONE copy for MOVE_TO, HOLD and SUPPORT (FA
        slice 5). A step refused on a DIPLOMATIC block tries one lawful
        reroute, else BREAKS the order naming the reason; a step refused at a
        covered strait breaks at the water's edge (the pathfinders are
        edge-blind, so a reroute would plan the same crossing again). Returns
        None when the stall was neither — the caller keeps its own fallback.
        `lapse_note` lets SUPPORT say that its march-to-the-guns
        authorization lapses with the order. MOVE_TO's output is byte-for-
        byte what its inline copy produced."""
        toward = toward or destination
        if last_fail is not None and last_fail.get("blocked_diplomatic"):
            if allow_reroute:
                reroute = self._get_personality_aware_path(
                    marshal, destination, world, use_weighted=use_weighted)
                if reroute and len(reroute) > 1:
                    first_step = reroute[1] if reroute[0] == marshal.location else reroute[0]
                    if not world.get_enemies_in_region(first_step, marshal.nation) \
                            and world._region_passable_for(
                                first_step, marshal.nation,
                                mover_location=marshal.location):
                        order.path = reroute[1:] if reroute[0] == marshal.location else reroute
                        return {
                            "marshal": marshal.name,
                            "command": verb,
                            "order_status": "continues",
                            "destination": destination,
                            "message": (f"{marshal.name} reroutes around "
                                        f"{last_fail.get('blocked_diplomatic')} territory "
                                        f"toward {toward}."),
                        }
            reason = last_fail.get("message") or (
                f"the road to {toward} is blocked by "
                f"{last_fail.get('blocked_diplomatic')} territory")
            return self._break_order(
                marshal, world,
                f"{marshal.name}'s march halts — {reason} "
                f"Secure open borders or declare war to pass.{lapse_note}")

        if last_fail is not None and last_fail.get("blocked_naval"):
            reason = last_fail.get("message") or (
                f"an enemy fleet holds the crossing toward {toward}")
            return self._break_order(
                marshal, world,
                f"{marshal.name}'s march halts at the water's edge — {reason}{lapse_note}")
        return None

    def _inferred_attack_gate(self, marshal, target, game_state,
                              allow_reroute=False):
        """CR-5 Phase 3 (COMMAND_ROBUSTNESS_SPEC §6.3c, "TWO SEAMS, not one"):
        for a DELEGATION-INFERRED order, block a fortification-blind auto-attack
        on a dug-in superior force behind the SAME one-modal bad-odds confirm the
        adjacent first-step case uses. Returns an interrupt result dict (and
        latches ``marshal.pending_interrupt`` so the per-turn processor surfaces
        it) when the gate fires; None otherwise.

        ``allow_reroute``: whether "go_around" is offered. At a co-located /
        attack-ON-arrival seam the marshal is ALREADY at the target's location,
        so rerouting "around" it is nonsensical (an empty reroute that loops back
        into this very gate) — those callers leave it False; only the mid-path
        blocked seam (marshal still en route) passes True.

        Explicitly-typed orders are NEVER gated — the player named the attack.
        Single source for every attack-on-arrival seam in this processor."""
        order = marshal.strategic_order
        if order is None or not getattr(order, "delegation_inferred", False):
            return None
        from backend.commands.objection_v2 import inferred_attack_favorable
        if inferred_attack_favorable(marshal, target, game_state):
            return None
        from backend.commands.delegation import describe_inferred_bad_odds
        # Track contact so _handle_blocked_path's top-level same-enemy suppression
        # (which prevents an infinite interrupt loop when a persistent enemy
        # blocks the path) also covers a gate-produced interrupt.
        world = game_state.get("world") if isinstance(game_state, dict) else None
        if world is not None:
            order.last_contact_enemy = target.name
            order.last_contact_turn = world.current_turn
        if allow_reroute:
            options = ["attack_anyway", "go_around", "hold_position",
                       "cancel_order"]
        else:
            options = ["attack_anyway", "hold_position", "cancel_order"]
        # PC-8: the marshal's read stays solo; Berthier names the muster.
        gate_msg = describe_inferred_bad_odds(
            marshal.name, target.name,
            self.executor._combat._bad_odds_muster_note(
                marshal, target, world))
        marshal.pending_interrupt = {
            # The frontend interrupt popup answers via /strategic_response, which
            # needs the marshal name; the SYNCHRONOUS response.pending_interrupt
            # path (main.gd) reads it from this stored dict (the enemy-phase
            # report list carries it at top level). Without it the popup sends
            # the literal "Marshal" and handle_response 404s. Serialized with the
            # dict, so a save/load mid-interrupt keeps it.
            "marshal": marshal.name,
            "interrupt_type": "contact_bad_odds",
            "enemy": target.name,
            "location": marshal.location,
            "is_first_step": False,
            "options": options,
            # FA-N60 (slice 3): the popup reads THIS dict on the synchronous
            # route and after /load — without the line it rendered "Awaiting
            # your orders, Sire." while the marshal's real sentence was
            # thrown away.
            "message": gate_msg,
        }
        return {
            "marshal": marshal.name,
            "command": order.command_type,
            "order_status": "awaiting_response",
            "requires_input": True,
            "interrupt_type": "contact_bad_odds",
            "enemy": target.name,
            "location": marshal.location,
            "message": gate_msg,
            "options": options,
        }

    def _if_thens_pass(self, world, game_state, marshals, reports: List[Dict]) -> Dict[str, bool]:
        """Row IC (IC-9): the if-thens of every standing order of ours, for
        this turn — `{marshal name: walks}` for each man whose line fired
        (`walks` True when the line gave him a fresh march for the pass to
        walk this tick).

        * A line that names a friend who is gone, or a place to fall back on
          that the enemy holds, is STRUCK — said once, in the report (§12).
        * A man given an order by hand this turn sleeps: one thing a turn (§7).
        * Every man's lines are READ FIRST, on the board the enemy left — one
          frozen board, so one man's act cannot make another's line true —
          and then carried out in the order of rank (§12: "Two literal men's
          lines fire together: carried out by rank").
        """
        from backend.commands import if_thens as _if_thens
        turn = int(world.current_turn)
        held = [m for m in marshals
                if int(getattr(m, "strength", 0) or 0) > 0
                and _if_thens.lines(getattr(m, "strategic_order", None))]
        if not held:
            return {}
        readings = []
        for marshal in held:
            order = marshal.strategic_order
            for line in _if_thens.lines(order):
                why = _if_thens.struck(world, marshal, line)
                if why:
                    line["used"] = True
                    line["struck"] = why
                    said = ""
                    try:
                        # Row IC, Session 4 (IC-13): HIS line beside the
                        # staff's plain sentence (a literal man's own bank).
                        from backend.game_logic import own_voice as _voice
                        if getattr(marshal, "personality", "") == "literal":
                            said = _voice.speak(world, marshal, "broken")
                    except Exception as exc:
                        _errors.report(exc, "strategic._if_thens_pass: the broken line's voice")
                    reports.append({
                        "marshal": marshal.name, "command": order.command_type,
                        "order_status": "continues", "action": "if_then_struck",
                        "reason": why,
                        "message": (f"{marshal.name}'s orders are broken — "
                                    f"'{_if_thens.describe(line, _shown_name)}' can no longer "
                                    f"be carried out: {why}."),
                        **({"says": said, "speaker": marshal.name} if said else {}),
                    })
            if int(getattr(marshal, "last_ordered_turn", -1) or -1) == turn:
                continue      # he was given an order by hand today: his lines sleep
            from backend.game_logic import own_order as _own
            if _own.acted_tonight(marshal, world):
                continue      # row IC, Session 3: on his own, he acted tonight — one thing a turn
            hit = _if_thens.ready(world, marshal, order)
            if hit is not None:
                readings.append((marshal, hit))
        if not readings:
            return {}
        try:
            from backend.game_logic import precedence as _court
            seats = {m.name: n for n, m in enumerate(
                _court.order_of_precedence(world, world.player_nation))}
        except Exception as exc:
            _errors.report(exc, "strategic._if_thens_pass: order_of_precedence")
            seats = {}
        readings.sort(key=lambda pair: (seats.get(pair[0].name, len(seats)), pair[0].name))
        acted: Dict[str, bool] = {}
        for marshal, hit in readings:
            if getattr(world, "game_over", False):
                break
            order = marshal.strategic_order
            if order is None or int(getattr(marshal, "strength", 0) or 0) <= 0:
                continue
            row = self._fire_if_then(marshal, order, hit, world, game_state)
            if row is None:
                continue
            reports.append(row)
            fresh = marshal.strategic_order
            acted[marshal.name] = bool(
                row.get("then") in ("fall_back", "march") and fresh is not None
                and fresh.command_type == "MOVE_TO" and row.get("action") == "contingency_fired")
        return acted

    def _fire_if_then(self, marshal, order, hit: Dict, world, game_state) -> Optional[Dict]:
        """Row IC (IC-9; grown from CC-4 / D8's `_fire_contingency`): ONE
        if-then of a standing order, carried out — at no cost, unasked (the
        objection was asked when the order was given). `hit` is
        `if_thens.ready`'s reading: the line, what came true, the enemy that
        tripped it.

            attack     he attacks that enemy (failing him, the weakest in his
                       reach), a fortified man leaving his works first;
            fall back  the order becomes the march to the named province
            / march    (`march_road`), walked this very tick by the pass —
                       never for a road that is not there;
            dig in     he fortifies where he stands; a march so stopped becomes
                       the hold of that ground.

        The line is USED once it fires, whatever comes of it. While unused
        lines remain the order STANDS and carries them (a hold where he now
        stands; the fresh march, which becomes a hold on arrival); when the
        last line has fired the order ends as CC-4's did. The report row, or
        None when the line can no longer be carried out as read (an attack
        whose enemy is gone: the line waits)."""
        from backend.commands import if_thens as _if_thens
        from backend.models.marshal import StrategicOrder
        line = hit["line"]
        then = str(line.get("then") or "")
        came = str(hit.get("came") or "")
        target = hit.get("target")
        if then == "attack":
            # The board may have moved under the reading (a higher man's line
            # struck first): the enemy is read again, by the line's own rule.
            target = _if_thens.attack_target(world, marshal, line, {"enemy": hit.get("enemy")})
            if target is None:
                return None
        line["used"] = True
        left = _if_thens.unused(order)
        original = getattr(order, "original_command", "") or ""
        kind = order.command_type
        said = _if_thens.left_words(order) if len(_if_thens.lines(order)) > 1 else ""
        tail = f" ({said})" if said else ""

        def _stands(message: str, **extra) -> Dict:
            """The row of a line that fired while the order stands."""
            row = {"marshal": marshal.name, "command": kind, "order_status": "continues",
                   "reason": message, "message": message + tail,
                   "action": "contingency_fired", "then": then}
            row.update(extra)
            return row

        if then in ("fall_back", "march"):
            place = str(line.get("to") or "")
            verb = "fall back" if then == "fall_back" else "march"
            road, refusal, _kind = march_road(world, marshal, place)
            if refusal is not None or not road:
                why = str((refusal or {}).get("message") or f"there is no road to {place}")
                broken = self._break_order(
                    marshal, world, f"{came} — {marshal.name} cannot {verb} to {place}: {why}")
                broken.update({"action": "contingency_refused", "then": then})
                return broken
            leaves = ""
            if getattr(marshal, "fortified", False):
                self.executor.execute(
                    {"command": {"marshal": marshal.name, "action": "unfortify",
                                 "_strategic_execution": True}}, game_state)
                leaves = "leaves his works and "
            done = ("falls back" if then == "fall_back" else "marches")
            message = f"{came} — {marshal.name} {leaves}{done} to {place}, as you ordered."
            if left:
                row = _stands(message)
                if kind == "HOLD":
                    marshal.holding_position = False
                    marshal.hold_region = ""
            else:
                row = self._complete_order(marshal, world, message)
                row.update({"action": "contingency_fired", "then": then})
            marshal.strategic_order = StrategicOrder(
                command_type="MOVE_TO", target=place, target_type="region",
                started_turn=int(world.current_turn), original_command=original,
                path=list(road), if_thens=[dict(x) for x in left],
                arrival_verb=("hold" if left else None))
            clear_order_bound_interrupt(marshal)
            return row

        if then == "dig_in":
            result = self.executor.execute(
                {"command": {"marshal": marshal.name, "action": "fortify",
                             "_strategic_execution": True}}, game_state)
            ok = bool(isinstance(result, dict) and result.get("success"))
            if ok:
                message = f"{came} — {marshal.name} digs in at {marshal.location}, as you ordered."
            else:
                why = str((result or {}).get("message") or "he cannot fortify here")
                message = f"{came} — {marshal.name} cannot dig in: {why}"
            if kind != "HOLD":
                # a march, a pursuit or a support stopped by its own line: he
                # holds the ground he dug in on, with what is left of his lines
                where = str(marshal.location or "")
                marshal.strategic_order = StrategicOrder(
                    command_type="HOLD", target=where, target_type="region",
                    started_turn=int(world.current_turn), issued_turn=int(world.current_turn),
                    original_command=original, if_thens=[dict(x) for x in _if_thens.lines(order)])
                if getattr(marshal, "personality", "") == "literal":
                    marshal.holding_position = True
                    marshal.hold_region = where
                clear_order_bound_interrupt(marshal)
            row = _stands(message)
            if not ok:
                row["action"] = "contingency_refused"
            return row

        # then == "attack"
        leaves = ""
        if getattr(marshal, "fortified", False):
            self.executor.execute(
                {"command": {"marshal": marshal.name, "action": "unfortify",
                             "_strategic_execution": True}}, game_state)
            leaves = "leaves his works and "
        result = self.executor.execute(
            {"command": {"marshal": marshal.name, "action": "attack",
                         "target": target.name, "_strategic_execution": True}},
            game_state)
        if attack_was_refused(result):
            broken = self._break_order(
                marshal, world,
                f"{came} — {marshal.name} cannot attack: {refusal_reason(result)}")
            broken.update({"action": "contingency_refused", "then": then, **refusal_keys(result)})
            return broken
        message = f"{came} — {marshal.name} {leaves}attacks, as you ordered."
        still = marshal.strategic_order      # the battle may have cleared or replaced it
        if left and still is order:
            if kind == "HOLD":
                # he may have advanced with the victory: the hold is of the
                # ground he now stands on, with what is left of his lines
                where = str(marshal.location or "")
                order.target = where
                if getattr(marshal, "hold_region", ""):
                    marshal.hold_region = where
            row = _stands(message)
        else:
            if still is order:
                row = self._complete_order(marshal, world, message)
            else:
                row = {"marshal": marshal.name, "command": kind, "order_status": "completed",
                       "reason": message, "message": message}
            row.update({"action": "contingency_fired", "then": then})
        row.update({"target": target.name, **_combat_carry(result)})
        return row

    def _handle_move_to_arrival(self, marshal, world, game_state) -> Dict:
        """Handle arrival at MOVE_TO destination."""
        order = marshal.strategic_order

        # Check attack_on_arrival
        if order.attack_on_arrival:
            enemies = world.get_enemies_in_region(marshal.location, marshal.nation)
            if enemies:
                target = pick_contact_enemy(order, enemies)  # CR-7-6
                # CR-5 Phase 3: an inferred attack-on-arrival into a fortified
                # superior force routes through the one-modal confirm before it
                # commits (§6.3c). Explicit orders fall straight through.
                gate = self._inferred_attack_gate(marshal, target, game_state)
                if gate is not None:
                    return gate
                result = self.executor.execute(
                    {"command": {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": target.name,
                        "_strategic_execution": True
                    }},
                    game_state
                )

                if attack_was_refused(result):
                    # FA slice 3 review round (R3-S1): the THIRTEENTH
                    # order-driven attack seam, unread by slice 3 and filed by
                    # its own census among the "answer arms". Fed a refusal it
                    # narrated "arrives at X and attacks Y!" and consumed the
                    # order — FA-14 exactly. `attack_on_arrival` is stamped by
                    # the typed out-of-range `attack <marshal>` route, so this
                    # is a player path. The refusal breaks the order with its
                    # reason, like every other seam.
                    broken = self._break_order(
                        marshal, world,
                        f"{marshal.name} arrives at {marshal.location} but cannot "
                        f"attack {_shown_name(target.name)} — {refusal_reason(result)}")
                    broken.update({"action": "attack_refused", **refusal_keys(result)})
                    return broken
                msg = f"{marshal.name} arrives at {marshal.location} and attacks {_shown_name(target.name)}!"
                # Row IC, Session 4 (IC-13; the census): the completion line is
                # SAID (recorded) by `_complete_order` — so it is the line shown.
                done = self._complete_order(marshal, world, msg)
                msg = str((done or {}).get("message") or msg)
                # Strip new_state to avoid circular reference in JSON serialization
                cleaned_result = {k: v for k, v in result.items() if k != "new_state"} if result else None
                return {
                    "marshal": marshal.name,
                    "command": "MOVE_TO",
                    "action": "attack_on_arrival",
                    "target": target.name,
                    "combat_result": cleaned_result,
                    "order_status": "completed",
                    "message": msg,
                    # R2-F7: the fought battle's tableau and report ride the row.
                    **_combat_carry(result),
                }

        # CC-4 / D7 (CF-5): the march's arrival verb, done on arrival — it
        # used to be handed back "give it when he arrives", and the march
        # ended "I await further instruction".
        verb = getattr(order, "arrival_verb", None)
        if verb == "hold":
            from backend.commands import if_thens as _if_thens
            original = getattr(order, "original_command", "") or ""
            # Row IC (IC-9): read BEFORE the march is completed (which clears
            # the order) — the lines it carried go on to the hold.
            carried = _if_thens.unused(order)
            row = self._complete_order(
                marshal, world,
                f"{marshal.name} arrives at {marshal.location} and holds it."
                + _supply_warning(world, marshal))
            install_arrival_hold(marshal, world, original, carried=carried)
            row["action"] = "hold_on_arrival"
            return row
        if verb:
            from backend.commands import if_thens as _if_thens
            carried = _if_thens.unused(order)
            original = getattr(order, "original_command", "") or ""
            done = run_arrival_verb(self.executor, marshal, world, game_state)
            if not done["ok"]:
                broken = self._break_order(marshal, world, done["message"])
                broken.update({"action": f"{verb}_refused"})
                return broken
            row = self._complete_order(marshal, world,
                                       done["message"] + _supply_warning(world, marshal))
            row["action"] = f"{verb}_on_arrival"
            _hold_with_the_rest(marshal, world, original, carried, row)
            return row

        # Check if this was a marshal target
        if order.target_type == "marshal" and order.target_snapshot_location:
            target_marshal = world.get_marshal(order.target)
            if target_marshal and target_marshal.location == marshal.location:
                message = (f"{marshal.name} arrives at {marshal.location}. "
                           f"{order_target_display(order.target)} is here.")
            else:
                current = target_marshal.location if target_marshal else "unknown"
                message = (f"{marshal.name} arrives at {marshal.location}. "
                           f"{order_target_display(order.target)} has moved on - now at {current}.")
        else:
            message = f"{marshal.name} arrives at {order_target_display(order.target)}."
        message += _supply_warning(world, marshal)  # DDB-44

        from backend.commands import if_thens as _if_thens
        carried = _if_thens.unused(order)
        original = getattr(order, "original_command", "") or ""
        row = self._complete_order(marshal, world, message)
        _hold_with_the_rest(marshal, world, original, carried, row)
        return row

    # ══════════════════════════════════════════════════════════════════════════
    # PURSUE HANDLER
    # ══════════════════════════════════════════════════════════════════════════

    def _pursuit_engagement(self, marshal, world, target, result) -> Dict:
        """FA slice 3: the four PURSUE attack seams completed the pursuit with
        whatever the executor said — a REFUSED attack (the crossing gate)
        "completed" it with the refusal as the reason and the aggressive
        completion line appended: "…barred… 'Done — and I trust the next order
        has more fire in it.'" A refusal ends the pursuit with its reason
        instead; a fought battle completes it as it always did."""
        if attack_was_refused(result):
            reason = refusal_reason(result)
            if result.get("blocked_naval"):
                text = (f"{marshal.name}'s pursuit halts at the water's edge — "
                        f"{reason}")
            else:
                text = f"{marshal.name} cannot engage {_shown_name(target.name)} — {reason}"
            broken = self._break_order(marshal, world, text)
            broken.update({"action": "attack_refused", "target": target.name,
                           **refusal_keys(result)})
            return broken
        # FUN4-47 (the sibling sweep of FUN4-46, December 8, 2026): the
        # pursuit's battle rides its row as every other order's does (WO-33,
        # R2-F7: `_combat_carry` — the report, the tableau, the events, the
        # war-purpose triad), and the order's own words say what he did. The
        # row carried the battle's combat text as its message and nothing
        # else, so the turn's report found no battle of his and said "none of
        # your corps fought", and a renderer printing `battle_message` beneath
        # the message would have printed the combat text twice.
        place = next((str(e.get("location") or e.get("region_name") or "")
                      for e in (result.get("events") or [])
                      if isinstance(e, dict) and e.get("type") == "battle"), "") or str(target.location or "")
        row = self._complete_order(
            marshal, world,
            f"{marshal.name} catches up with {_shown_name(target.name)} at {place} and attacks!")
        row.update({"target": target.name, **_combat_carry(result)})
        if not row.get("battle_message"):
            row["battle_message"] = f"Engaged {_shown_name(target.name)}."
        return row

    def _execute_pursue(self, marshal, world, game_state) -> Dict:
        """
        Execute one turn of PURSUE.

        Dynamically tracks enemy each turn (recalculates path).
        Attacks when in same region. Completes when target destroyed.

        FOG OF WAR (Session 34B): PURSUE reads the target's location from the
        intel store (last known position), NOT from raw marshal data. This is
        the core fog change. Pathfinding heads toward last known location.
        Physical co-location checks (same region) use real data because the
        marshal is physically there — that's a discovery, not intelligence.
        """
        from backend.display_names import humanize_entity_name

        order = marshal.strategic_order
        target = world.get_marshal(order.target)

        # ═══════════════════════════════════════════════════════════
        # FOG OF WAR: Resolve target location from intel store
        # Real target object used for co-location and combat only
        # ═══════════════════════════════════════════════════════════
        is_player_marshal = (marshal.nation == world.player_nation)
        if is_player_marshal:
            # RR6-X3: the one sighting rule — what the order was issued on.
            from backend.game_logic.intel_surfaces import last_seen
            _seen = last_seen(world, marshal.nation, order.target)
            last_known = ((_seen["location"], int(_seen["intel_turn"]), _seen["visibility"])
                          if _seen else None)
        else:
            # AI is omniscient (spec §9.1)
            last_known = (target.location, world.current_turn, "full") if target and target.strength > 0 else None

        # ═══════════════════════════════════════════════════════════
        # PHASE M: Cautious PURSUE ratio check
        # Auto-cancel if odds drop below threshold
        # Uses real data — this is a MECHANIC decision, not display
        # ═══════════════════════════════════════════════════════════
        if order.condition and order.condition.auto_cancel_below_ratio:
            if target and target.strength > 0:
                ratio = marshal.strength / max(target.strength, 1)
                threshold = order.condition.auto_cancel_below_ratio
                if ratio < threshold:
                    marshal.strategic_order = None
                    # [7A-2] Clear holding state
                    marshal.holding_position = False
                    marshal.hold_region = ""
                    return {
                        "success": True,
                        "marshal": marshal.name,
                        "order_status": "cancelled",
                        "message": f"{marshal.name} breaks off pursuit of {order_target_display(order.target)} — the odds have turned against us.",
                        "ratio_cancelled": True,
                    }

        # Fix 13: Break PURSUE if peace signed with target's nation
        if target and not world.is_at_war(marshal.nation, target.nation):
            return self._break_order(marshal, world,
                                     f"Peace with {target.nation} — pursuit cancelled")

        # Target destroyed — or TAKEN. Aug 30, 2026 review: `strength <= 0`
        # is satisfied by two different fates, and the project distinguishes
        # them everywhere else — a W6-7 prisoner stays in `world.marshals` at
        # strength 0 with `captured_by` set. So a marshal who ran his quarry
        # down and captured him was told the man was "destroyed", and the
        # sentence interpolated `order.target`, which is the raw scenario KEY
        # ("ArchdukeCharles"), the exact NPC-12 shape.
        _fate = quarry_fate(world, order)   # CC-X9: the one rule
        if _fate:
            from backend.display_names import humanize_entity_name
            _quarry = humanize_entity_name(
                getattr(target, "name", None) or str(order.target))
            return self._complete_order(marshal, world,
                                        pursuit_over(_quarry, _fate))

        # ═══════════════════════════════════════════════════════════
        # FOG OF WAR: No intelligence on target -> reject PURSUE
        # Player marshal with zero intel cannot pursue
        # ═══════════════════════════════════════════════════════════
        if is_player_marshal and not last_known:
            _quarry_name = humanize_entity_name(str(order.target))
            # FA-S17-9: he WAS given this order on a sighting; say that
            # the trail went cold, and from where, so a running order's
            # end reads differently from an order never accepted.
            _from = ((order.path[-1] if getattr(order, "path", None) else "")
                     or marshal.location)
            return self._break_order(marshal, world,
                f"The trail has gone cold, Sire — {_quarry_name} was last "
                f"making for {_from}, and {marshal.name} has no further "
                f"word of him. Scout for him to take up the chase again.")

        # Same region? Engage and complete (physical encounter — real data).
        if marshal.location == target.location:
            # Already fought this target recently — order is done
            if not self._should_auto_attack(marshal, target, world):
                return self._complete_order(marshal, world,
                    f"{marshal.name} engaged {_shown_name(target.name)} — pursuit complete")

            # CR-5 Phase 3: gate an inferred assault on a fortified superior
            # force behind the one-modal confirm (§6.3c).
            gate = self._inferred_attack_gate(marshal, target, game_state)
            if gate is not None:
                return gate

            result = self.executor.execute(
                {"command": {
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": target.name,
                    "_strategic_execution": True
                }},
                game_state
            )

            # Combat happened — pursuit is complete regardless of outcome
            # (a REFUSED attack is not combat — see the helper).
            return self._pursuit_engagement(marshal, world, target, result)

        # Check if engaged with a different enemy in current region
        enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
        if enemies_here:
            # Filter out the pursuit target — we handle that above
            non_target_enemies = [e for e in enemies_here if e.name != order.target]
            if non_target_enemies:
                return self._handle_blocked_path(
                    marshal, non_target_enemies, marshal.location, world, game_state)

        # ═══════════════════════════════════════════════════════════
        # FOG OF WAR: Pathfind toward last known location (not real location)
        # Player marshals head toward intel; AI uses real position
        # ═══════════════════════════════════════════════════════════
        pursue_destination = last_known[0] if last_known else target.location
        path = self._get_personality_aware_path(marshal, pursue_destination, world)
        if path:
            order.path = list(path)  # Persist for ledger display
        if not path:
            return self._break_order(marshal, world,
                                     f"Cannot reach {order_target_display(order.target)}")

        # Move up to movement_range
        regions_to_move = getattr(marshal, 'movement_range', 1)
        moves_made = []
        last_fail = None  # PF-8: remember why the last pursue step failed

        for _ in range(regions_to_move):
            if not path:
                break

            next_region = path[0]

            # Check for enemies blocking the path (omniscient — physical encounter)
            enemies = world.get_enemies_in_region(next_region, marshal.nation)
            blocking = [e for e in enemies if e.name != order.target]

            # If this is the target's REAL region, don't treat other enemies as blockers
            is_target_region = (next_region == target.location)

            if blocking and not is_target_region:
                if not moves_made:
                    blocked_result = self._handle_blocked_path(
                        marshal, blocking, next_region, world, game_state)
                    # If literal reroute, try to move on the new path this turn
                    if blocked_result and blocked_result.get("action") == "reroute":
                        if order.path:
                            rerouted_next = order.path[0]
                            rerouted_enemies = world.get_enemies_in_region(
                                rerouted_next, marshal.nation)
                            if not rerouted_enemies:
                                move_result = self.executor.execute(
                                    {"command": {
                                        "marshal": marshal.name,
                                        "action": "move",
                                        "target": rerouted_next,
                                        "_strategic_execution": True
                                    }}, game_state)
                                if move_result.get("success"):
                                    order.path.pop(0)
                                    moves_made.append(rerouted_next)
                                    blocked_result["message"] += (
                                        f" Moves to {rerouted_next}.")
                                    blocked_result["regions_moved"] = moves_made
                    return blocked_result
                break

            # Target's region — pursuit complete, attack if personality allows
            if is_target_region and enemies:
                personality = getattr(marshal, 'personality', 'balanced')
                attack_on_arrival = getattr(order, 'attack_on_arrival', False)
                if personality == "aggressive" or attack_on_arrival:
                    # CR-5 Phase 3: gate an inferred assault on a fortified
                    # superior force behind the one-modal confirm (§6.3c).
                    gate = self._inferred_attack_gate(marshal, target, game_state)
                    if gate is not None:
                        return gate
                    attack_result = self.executor.execute(
                        {"command": {
                            "marshal": marshal.name,
                            "action": "attack",
                            "target": target.name,
                            "_strategic_execution": True
                        }},
                        game_state
                    )
                    return self._pursuit_engagement(marshal, world, target, attack_result)
                else:
                    # Cautious/literal: found the enemy, pursuit complete
                    return self._complete_order(marshal, world,
                        f"{marshal.name} has located {_shown_name(target.name)} at {next_region} and awaits orders")

            result = self.executor.execute(
                {"command": {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": next_region,
                    "_strategic_execution": True
                }},
                game_state
            )

            if result.get("success"):
                path.pop(0)
                moves_made.append(next_region)

                # Did we catch up? Physical encounter — real data.
                if marshal.location == target.location:
                    if self._should_auto_attack(marshal, target, world):
                        # CR-5 Phase 3: gate an inferred assault (§6.3c).
                        gate = self._inferred_attack_gate(marshal, target, game_state)
                        if gate is not None:
                            return gate
                        attack_result = self.executor.execute(
                            {"command": {
                                "marshal": marshal.name,
                                "action": "attack",
                                "target": target.name,
                                "_strategic_execution": True
                            }},
                            game_state
                        )
                        return self._pursuit_engagement(marshal, world, target, attack_result)
                    # Already fought recently — pursuit still complete
                    return self._complete_order(marshal, world,
                        f"{marshal.name} has engaged {_shown_name(target.name)} — pursuit complete")
            else:
                # Move failed — if target is in this region, pursuit complete
                if next_region == target.location:
                    personality = getattr(marshal, 'personality', 'balanced')
                    attack_on_arrival = getattr(order, 'attack_on_arrival', False)
                    if personality == "aggressive" or attack_on_arrival:
                        if self._should_auto_attack(marshal, target, world):
                            # CR-5 Phase 3: gate an inferred assault (§6.3c).
                            gate = self._inferred_attack_gate(marshal, target, game_state)
                            if gate is not None:
                                return gate
                            attack_result = self.executor.execute(
                                {"command": {
                                    "marshal": marshal.name,
                                    "action": "attack",
                                    "target": target.name,
                                    "_strategic_execution": True
                                }},
                                game_state
                            )
                            return self._pursuit_engagement(marshal, world, target, attack_result)
                    # Found target — pursuit complete
                    return self._complete_order(marshal, world,
                        f"{marshal.name} has located {_shown_name(target.name)} at {next_region} and awaits orders")
                last_fail = result  # PF-8: preserve the reason (e.g. diplomatic block)
                break

        # Transit intel: regions passed through but not ended at get PARTIAL
        if len(moves_made) > 1 and marshal.nation == world.player_nation:
            for transit_region in moves_made[:-1]:
                world.update_intel_from_transit(transit_region, world.current_turn)

        # ═══════════════════════════════════════════════════════════
        # FOG OF WAR: Empty arrival — target not at last known location
        # Marshal arrived at the intel destination but target moved
        # ═══════════════════════════════════════════════════════════
        if moves_made and is_player_marshal and marshal.location == pursue_destination:
            # Arrived at last-known position but target isn't here
            if marshal.location != target.location:
                # Check adjacent for enemies (physical presence = mini-refresh)
                region = world.get_region(marshal.location)
                enemies_adjacent = []
                if region:
                    for adj in region.adjacent_regions:
                        adj_enemies = world.get_enemies_in_region(adj, marshal.nation)
                        enemies_adjacent.extend(adj_enemies)

                intel_age = world.current_turn - last_known[1] if last_known else 0

                if not enemies_adjacent:
                    # No enemies nearby — auto-cancel, log target_not_found
                    target_not_found_event = {
                        "type": "target_not_found",
                        "marshal": marshal.name,
                        "target": order.target,
                        "region": marshal.location,
                        "intel_age": int(intel_age),
                    }
                    if hasattr(world, '_last_tactical_events'):
                        world._last_tactical_events.append(target_not_found_event)
                    return self._break_order(marshal, world,
                        f"{marshal.name} arrives at {marshal.location} but finds no sign of "
                        f"{order_target_display(order.target)}. Last intelligence was {_plural_lv9(int(intel_age), 'turn')} old. "
                        f"Awaiting orders, Sire.")
                # Enemies adjacent — existing personality contact vectors handle
                # The marshal stays in position; PURSUE continues with fresh intel next turn

        if moves_made:
            # Use pursue_destination for distance (what the marshal is heading toward)
            distance = world.get_distance(marshal.location, pursue_destination)
            return {
                "marshal": marshal.name,
                "command": "PURSUE",
                "order_status": "continues",
                "regions_moved": moves_made,
                "target": order.target,
                "target_location": pursue_destination,
                "distance": int(distance),
                "message": f"{marshal.name} pursues {order_target_display(order.target)}. "
                           f"{_plural_lv9(int(distance), 'region')} away."
            }

        # PF-8: a PURSUE stalled on a DIPLOMATIC block used to return a
        # content-free "could not advance" and re-stall silently every turn. Say
        # why and break the order (mirrors the MOVE_TO stall-feedback). Pursuit
        # doesn't pick scenic reroutes, so there is no reroute step here — a
        # closed border simply ends the chase with a clear reason.
        if last_fail is not None and last_fail.get("blocked_diplomatic"):
            reason = last_fail.get("message") or (
                f"the road to {order_target_display(order.target)} is blocked by "
                f"{last_fail.get('blocked_diplomatic')} territory")
            return self._break_order(
                marshal, world,
                f"{marshal.name}'s pursuit halts — {reason} "
                f"Secure open borders or declare war to pass.")

        # DEF-5 naval §4.1: a pursuit ends at a covered strait with the
        # honest reason (the quarry has the sea at its back).
        if last_fail is not None and last_fail.get("blocked_naval"):
            reason = last_fail.get("message") or (
                f"an enemy fleet holds the crossing toward {order_target_display(order.target)}")
            return self._break_order(
                marshal, world,
                f"{marshal.name}'s pursuit halts at the water's edge — {reason}")

        return {
            "marshal": marshal.name,
            "command": "PURSUE",
            "order_status": "error",
            "message": f"{marshal.name} could not advance toward {order_target_display(order.target)}."
        }

    # ══════════════════════════════════════════════════════════════════════════
    # HOLD HANDLER
    # ══════════════════════════════════════════════════════════════════════════

    def _execute_hold(self, marshal, world, game_state) -> Dict:
        """
        Execute one turn of HOLD.

        Personality-specific behavior:
        - AGGRESSIVE: Sally out to attack adjacent enemies, RETURN after
        - CAUTIOUS: Auto-fortify, passive defense
        - LITERAL: Immovable (+15% defense via holding_position), NEVER leaves
        - SOVEREIGN: holds, and only holds — see below.
        """
        order = marshal.strategic_order
        personality = marshal.personality
        hold_position = order.target

        # ═══════════════════════════════════════════════════════════
        # PHASE M: Timed HOLD expiry check
        # Auto-expire after max_turns (compromise from objection)
        # ═══════════════════════════════════════════════════════════
        if (order.condition and order.condition.max_turns
                and not getattr(order.condition, "require_all", False)):
            # CR-7-9: counts the turn being closed, like `_turns_active`; an
            # all-of timer is one arm of several and never expires alone.
            issued_turn = order.issued_turn or order.started_turn
            turns_elapsed = world.current_turn - issued_turn + 1
            if turns_elapsed >= order.condition.max_turns:
                marshal.strategic_order = None
                marshal.holding_position = False
                marshal.hold_region = ""
                # Personality-appropriate expiry message
                if personality == "aggressive":
                    msg = f"{marshal.name} grows restless and abandons the position at {hold_position}."
                elif personality == "cautious":
                    msg = f"{marshal.name} has held {hold_position} for the agreed duration. Awaiting new orders."
                elif personality == "literal":
                    msg = f"{marshal.name} reports: Hold order complete. {order.condition.max_turns} turns elapsed at {hold_position}."
                else:
                    msg = f"{marshal.name} completes the timed hold at {hold_position}. Ready for new orders."
                return {
                    "success": True,
                    "marshal": marshal.name,
                    "order_status": "expired",
                    "message": msg,
                    "timed_expiry": True,
                }

        # Not at hold position yet? Move there first
        if marshal.location != hold_position:
            # Check if engaged with enemy in current region
            enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
            if enemies_here:
                return self._handle_blocked_path(
                    marshal, enemies_here, marshal.location, world, game_state)

            # Use weighted pathfinding — march to hold position avoids expensive terrain
            last_fail = None  # FA slice 5: the step's refusal, for the stall verdict
            # FA slice 5 (FA-N11/N12/N49): HOLD used to re-plot its road
            # from scratch every turn, terrain-only — every reroute a
            # literal marshal made was thrown away on the next tick and a
            # lawful corridor was never chosen. Keep `order.path`; re-plot
            # (lawful-first, cautious fog-aware — the MOVE_TO idiom) only
            # when it is empty or its first step is not one march away.
            path = list(order.path or [])
            while path and path[0] == marshal.location:
                path.pop(0)
            if not path or not region_is_adjacent(world, marshal.location, path[0]):
                path = self._get_personality_aware_path(
                    marshal, hold_position, world, use_weighted=True) or []
            if path:
                order.path = path  # Persist path on order for UI/reroute
                if path:
                    # Move up to movement_range (cavalry moves 2, infantry 1)
                    regions_to_move = getattr(marshal, 'movement_range', 1)
                    moves_made = []

                    for _ in range(regions_to_move):
                        if not path:
                            break
                        if marshal.location == hold_position:
                            break

                        next_region = path[0]
                        enemies = world.get_enemies_in_region(next_region, marshal.nation)
                        if enemies:
                            if not moves_made:
                                return self._handle_blocked_path(
                                    marshal, enemies, next_region, world, game_state)
                            break

                        result = self.executor.execute(
                            {"command": {
                                "marshal": marshal.name,
                                "action": "move",
                                "target": next_region,
                                "_strategic_execution": True
                            }},
                            game_state
                        )

                        if result.get("success"):
                            path.pop(0)
                            moves_made.append(next_region)
                        else:
                            last_fail = result  # FA slice 5: keep the reason
                            break

                    if marshal.location == hold_position:
                        # Arrived, will execute hold behavior next turn
                        return {
                            "marshal": marshal.name,
                            "command": "HOLD",
                            "action": "arriving",
                            "location": marshal.location,
                            "order_status": "continues",
                            "message": f"{marshal.name} arrives at {hold_position} to hold."
                        }
                    elif moves_made:
                        distance = world.get_distance(marshal.location, hold_position)
                        return {
                            "marshal": marshal.name,
                            "command": "HOLD",
                            "action": "moving_to_position",
                            "order_status": "continues",
                            "message": f"{marshal.name} moves toward {hold_position}. "
                                       f"{_plural_lv9(int(distance), 'region')} away."
                        }

            # FA-N12/N49: a stall at a closed border reroutes once or
            # breaks WITH its reason — never the bare "Cannot reach".
            stalled = self._stall_verdict(
                marshal, order, world, last_fail, hold_position,
                verb="HOLD", allow_reroute=True, use_weighted=True)
            if stalled is not None:
                return stalled
            return self._break_order(marshal, world,
                                     f"Cannot reach {hold_position}")

        # ═══════════════════════════════════════════════════════════════
        # AT HOLD POSITION — Check unit type first
        # ═══════════════════════════════════════════════════════════════

        # Artillery HOLD: auto-bombard adjacent enemies instead of sally/fortify
        if getattr(marshal, 'artillery', False):
            return self._execute_hold_bombardment(marshal, world, game_state)

        # ═══════════════════════════════════════════════════════════════
        # AT HOLD POSITION — Personality-specific behavior
        # ═══════════════════════════════════════════════════════════════

        if personality == "literal":
            # IMMOVABLE: +15% defense, never leaves, never sallies
            marshal.holding_position = True
            marshal.hold_region = marshal.location
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_immovable",
                "location": marshal.location,
                "order_status": "continues",
                "message": f"{marshal.name} holds {marshal.location} to the letter: "
                           f"Immovable adds 15% to his defence while he holds."
            }

        elif personality == "cautious":
            # Auto-fortify if not already at max
            if not getattr(marshal, 'fortified', False):
                fortify_result = self.executor.execute(
                    {"command": {
                        "marshal": marshal.name,
                        "action": "fortify",
                        "_strategic_execution": True
                    }},
                    game_state
                )
                # CC-X23: the works are said only when they are raised — a
                # refused fortify was narrated "fortifies" every turn.
                if not (isinstance(fortify_result, dict) and fortify_result.get("success")):
                    why = str((fortify_result or {}).get("message")
                              or "the works could not be raised")
                    return {
                        "marshal": marshal.name,
                        "command": "HOLD",
                        "action": "hold_active",
                        "location": marshal.location,
                        "order_status": "continues",
                        "message": f"{marshal.name} holds {marshal.location} — {why}",
                    }

            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_fortify",
                "location": marshal.location,
                "order_status": "continues",
                "message": f"{marshal.name} fortifies {marshal.location}."
            }

        elif getattr(marshal, "is_sovereign", False):
            # ⚠ NP promise audit (Aug 15, 2026). Before this arm the
            # sovereign fell through to the `else:  # aggressive` branch
            # below and SALLIED OUT unordered: reproduced through the real
            # player path — "Napoleon, hold Paris" answered "Holding
            # position", and the next turn reported *"Napoleon sallies
            # forth to attack Mack, then returns to Paris!"* with the Guard
            # down 10,000 → 9,737. The Emperor committed his army to a
            # battle the player never ordered, on a verb whose whole
            # meaning is "stay put", and the loss path from there runs into
            # §7's capture machinery.
            #
            # This is exactly the class §3.1's mandated sweep exists to
            # find — an `else:` arm authored for another personality that a
            # sovereign silently executes. He is the player's own hand
            # (§2 pillar 1): HOLD means hold. He keeps the ordinary
            # defensive posture without the literal's Immovable bonus,
            # which is a marshal's trait, not a rule of the game.
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_position",
                "location": marshal.location,
                "order_status": "continues",
                "message": (f"The Emperor holds {marshal.location}. "
                            f"He will not move until you say so.")
            }

        else:  # aggressive (and balanced/loyal)
            # Evaluate ALL adjacent enemies to find best sally target
            # Priority: best strength ratio → lowest morale (tiebreaker)
            region = world.get_region(marshal.location)
            sally_candidates = []
            if region:
                for adj_name in region.adjacent_regions:
                    for enemy in world.get_enemies_in_region(adj_name, marshal.nation):
                        ratio = marshal.strength / max(1, enemy.strength)
                        if (ratio >= 1.0
                                and self._should_auto_attack(marshal, enemy, world)
                                # FA-N40 (slice 3): a shore the executor will
                                # refuse is not a sally target — the same
                                # predicate `_execute_attack` applies, asked
                                # first, so the sortie is never re-attempted
                                # every turn against the Royal Navy.
                                and strike_crossing_verdict(world, marshal, adj_name) is None):
                            sally_candidates.append((enemy, adj_name, ratio))

            if sally_candidates:
                # Best ratio first (easiest kill), then lowest morale (most likely to break)
                sally_candidates.sort(key=lambda c: (-c[2], c[0].morale))
                enemy, adj_name, ratio = sally_candidates[0]

                # SALLY: Attack adjacent enemy directly, then return if advanced.
                #
                # IMPORTANT: Do NOT try move→attack→return pattern here!
                # The executor blocks move() into enemy-occupied regions, so
                # the move always fails silently, combat_result stays None,
                # and battle details never reach the frontend. This bug was
                # found 4 times before the root cause was identified.
                # The executor's _execute_attack() already handles attacking
                # adjacent enemies from the marshal's current position.
                combat_result = self.executor.execute(
                    {"command": {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": enemy.name,
                        "_strategic_execution": True,
                        "_sortie": True
                    }},
                    game_state
                )

                if attack_was_refused(combat_result):
                    # FA-N40 / FA-N26 (slice 3): a REFUSED sortie was narrated
                    # "sallies forth to attack Moore, then returns to
                    # Normandy!" every turn, with the refusal printed under
                    # it as the battle line. The artillery twin
                    # (`_execute_hold_bombardment`) had the honest arm;
                    # this is that arm.
                    return {
                        "marshal": marshal.name,
                        "command": "HOLD",
                        "action": "hold_active",
                        "location": marshal.location,
                        "order_status": "continues",
                        "message": (f"{marshal.name} holds {marshal.location} — "
                                    f"{refusal_reason(combat_result)}"),
                        **refusal_keys(combat_result),
                    }

                # Step 3: Return to hold position
                if marshal.location != hold_position:
                    self.executor.execute(
                        {"command": {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": hold_position,
                            "_strategic_execution": True
                        }},
                        game_state
                    )
                # CC-X24 (CC-X23's sweep): "then returns to X" only if he did.
                back_at = str(marshal.location or "")

                # Extract combat details for UI display
                # CRITICAL: Strip new_state from combat_result — contains circular
                # references (WorldState) that crash JSON serialization and silently
                # drop the entire strategic_reports from the API response.
                sally_outcome = ""
                battle_message = ""
                cleaned_combat = None
                is_glorious_charge = False
                if combat_result:
                    cleaned_combat = {k: v for k, v in combat_result.items() if k != "new_state"}
                    is_glorious_charge = cleaned_combat.get("glorious_charge", False)
                    for evt in cleaned_combat.get("events", []):
                        if evt.get("type") == "battle":
                            sally_outcome = evt.get("outcome", "")
                            break
                        elif evt.get("type") == "glorious_charge":
                            sally_outcome = "victory" if evt.get("attacker_won") else "defeat"
                            break
                    battle_message = cleaned_combat.get("message", "")

                sally_action = "glorious_charge_sally" if is_glorious_charge else "sally"
                after = (f", then returns to {hold_position}!" if back_at == hold_position
                         else f" — and stands at {back_at}, short of {hold_position}.")
                sally_msg = (f"{marshal.name} leads a GLORIOUS CHARGE against "
                             f"{_shown_name(enemy.name)}{after}"
                             if is_glorious_charge else
                             f"{marshal.name} sallies forth to attack "
                             f"{_shown_name(enemy.name)}{after}")

                return {
                    "marshal": marshal.name,
                    "command": "HOLD",
                    "action": sally_action,
                    "target": enemy.name,
                    "outcome": sally_outcome,
                    "battle_message": battle_message,
                    "battle_details": cleaned_combat,
                    # WO-33: uniform with the combat rows.
                    "battle_report": (cleaned_combat or {}).get("battle_report"),
                    "glorious_charge": is_glorious_charge,
                    "returned_to": back_at,
                    "order_status": "continues",
                    "message": sally_msg
                }

            # No sally opportunity — hold actively
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_active",
                "location": marshal.location,
                "order_status": "continues",
                "message": f"{marshal.name} holds {marshal.location}, ready to strike."
            }

    # ══════════════════════════════════════════════════════════════════════════
    # ARTILLERY HOLD BOMBARDMENT
    # ══════════════════════════════════════════════════════════════════════════

    def _execute_hold_bombardment(self, marshal, world, game_state) -> Dict:
        """
        Artillery-specific HOLD: auto-bombard adjacent enemies.

        Replaces personality-specific HOLD behavior for artillery marshals.
        Fires once per turn (cautious), free (strategic execution), picks
        target by personality-based priority.

        See BOMBARDMENT_SPEC.md §9.
        """
        order = marshal.strategic_order
        hold_position = order.target or marshal.location
        personality = getattr(marshal, 'personality', 'cautious')

        # Check if enemy is in same region — HOLD breaks
        enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
        if enemies_here:
            enemy_names = ", ".join(e.name for e in enemies_here[:3])
            marshal.strategic_order = None
            marshal.holding_position = False
            marshal.hold_region = ""
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_broken_contact",
                "order_status": "cancelled",
                "message": f"{marshal.name} reports: enemy forces ({enemy_names}) have "
                           f"entered {marshal.location}! Requesting orders."
            }

        # Check if already fired max this turn (strategic + manual share limit)
        if getattr(marshal, 'bombardments_this_turn', 0) >= 2:
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_artillery_spent",
                "order_status": "continues",
                "message": f"{marshal.name}'s guns have already fired today. Maintaining position at {hold_position}."
            }

        # Find adjacent enemies
        region = world.get_region(marshal.location)
        if not region:
            return self._hold_no_targets(marshal, hold_position)

        targets = []
        for adj_name in region.adjacent_regions:
            for enemy in world.get_enemies_in_region(adj_name, marshal.nation):
                if enemy.strength > 0 and not getattr(enemy, 'broken', False) and not getattr(enemy, 'retreating', False):
                    targets.append(enemy)

        if not targets:
            return self._hold_no_targets(marshal, hold_position)

        # Select target by personality
        if personality == "cautious":
            # Crack forts first, then biggest army
            targets.sort(key=lambda t: (-getattr(t, 'defense_bonus', 0), -t.strength))
        elif personality == "aggressive":
            # Finish the weak first
            targets.sort(key=lambda t: t.strength)
        else:  # literal
            # Same target as last time if possible
            locked = getattr(order, 'bombardment_target', None)
            if locked:
                locked_targets = [t for t in targets if t.name == locked]
                if locked_targets:
                    targets = locked_targets

        target = targets[0]

        # Store target lock for consistency
        order.bombardment_target = target.name

        # Fire via executor (strategic execution = free, no AP cost)
        result = self.executor.execute(
            {"command": {
                "marshal": marshal.name,
                "action": "attack",
                "target": target.name,
                "_strategic_execution": True,
            }},
            game_state
        )

        # Build report — strip new_state to prevent serialization crash
        cleaned = {k: v for k, v in result.items() if k != "new_state"} if result else {}

        # Check if executor succeeded (could fail if marshal is broken, acted, etc.)
        if not cleaned.get("success"):
            return {
                "marshal": marshal.name,
                "command": "HOLD",
                "action": "hold_artillery_ready",
                "order_status": "continues",
                "message": f"{marshal.name} maintains readiness at {hold_position}. "
                           f"{cleaned.get('message', 'Unable to fire.')}",
            }

        # Extract bombardment details for the strategic report
        bombardment_result = cleaned.get("bombardment_result")
        bombardment_advisory = cleaned.get("bombardment_advisory")
        battle_message = cleaned.get("message", "")

        report = {
            "marshal": marshal.name,
            "command": "HOLD",
            "action": "hold_bombardment",
            "target": target.name,
            "order_status": "continues",
            "battle_details": cleaned,
            # WO-33: uniform with the combat rows.
            "battle_report": cleaned.get("battle_report"),
            "message": f"{marshal.name}'s guns bombard {_shown_name(target.name)}'s position from {hold_position}. {battle_message}".strip(),
        }

        # Pass through bombardment_result and advisory for frontend
        if bombardment_result:
            report["bombardment_result"] = bombardment_result
        if bombardment_advisory:
            report["bombardment_advisory"] = bombardment_advisory

        return report

    def _hold_no_targets(self, marshal, hold_position: str) -> Dict:
        """Return status when artillery HOLD has no valid targets."""
        return {
            "marshal": marshal.name,
            "command": "HOLD",
            "action": "hold_artillery_ready",
            "order_status": "continues",
            "message": f"{marshal.name} maintains readiness at {hold_position}. No targets in range."
        }

    # ══════════════════════════════════════════════════════════════════════════
    # SUPPORT HANDLER
    # ══════════════════════════════════════════════════════════════════════════

    @staticmethod
    def _support_ally_is_safe(world, marshal, ally) -> bool:
        """S14G-3: the SUPPORT lapse's one reading of "the ally is safe" — no
        enemy the supporter's own side can see in the ally's province or the
        ones beside it. FOG OF WAR (Session 34B): the player's reading is the
        fog-honest one (`get_visible_enemies_in_region`); a hidden enemy
        cannot be assessed, and fog filters information, not mechanics. The
        co-located arm and the arrival arm (`_support_lapses_on_arrival`) both
        read this."""
        ally_safe = True
        is_player_support = (marshal.nation == world.player_nation)
        region = world.get_region(ally.location)
        if region:
            for adj in region.adjacent_regions:
                if is_player_support:
                    if world.get_visible_enemies_in_region(adj, ally.nation):
                        ally_safe = False
                        break
                else:
                    if world.get_enemies_in_region(adj, ally.nation):
                        ally_safe = False
                        break
            # Also check current region
            if is_player_support:
                if world.get_visible_enemies_in_region(ally.location, ally.nation):
                    ally_safe = False
            else:
                if world.get_enemies_in_region(ally.location, ally.nation):
                    ally_safe = False
        return ally_safe

    def _support_lapses_on_arrival(self, marshal, order, ally, world) -> Optional[Dict]:
        """S14G-3 (Pre-Deploy S14h part 1, October 26, 2026) — THE SEAM. A
        plain SUPPORT whose supporter has just ARRIVED beside an ally who is
        out of danger completes on the SAME tick ("{ally} is secure") — the
        rule the co-located arm applies at its own tick, applied after the
        follow move too, so the order lapses the same way for every
        supporter whatever his name (the alphabetical pass made it depend on
        whether the ally had already marched). Not for a named duration
        (`max_turns`: the term is honoured) nor a FOLLOW (`standing_follow`:
        the order that stays). Returns the completion row, or None when the
        order continues. Patched to return None, today's behaviour returns
        byte for byte (the order stands and is evaluated a tick later)."""
        if marshal.location != ally.location:
            return None
        if order.condition and order.condition.max_turns:
            return None
        if getattr(order, "standing_follow", False):
            return None
        if not self._support_ally_is_safe(world, marshal, ally):
            return None
        return self._complete_order(marshal, world, f"{ally.name} is secure")

    def _execute_support(self, marshal, world, game_state) -> Dict:
        """
        Execute one turn of SUPPORT.

        Moves to ally's location. Follows if ally moves.
        Cautious asks before following a moving ally.
        Completes when ally is safe or battle won.
        """
        order = marshal.strategic_order
        ally = world.get_marshal(order.target)

        # Fix 13: Break SUPPORT if war declared with ally's nation
        if ally and world.is_at_war(marshal.nation, ally.nation):
            return self._break_order(marshal, world,
                                     f"War with {ally.nation} — support cancelled")

        # Ally destroyed?  (CC-X19: the one rule, `support_friend_fallen`)
        if support_friend_fallen(world, order):
            return self._break_order(marshal, world,
                                     f"{order_target_display(order.target)} has fallen")

        # With ally?
        if marshal.location == ally.location:
            # Record arrival turn for timed SUPPORT (so timer counts from arrival, not issuance)
            if order.arrived_turn is None:
                order.arrived_turn = world.current_turn

            # Check if battle_won condition met
            if order.condition and order.condition.until_battle_won:
                if getattr(ally, 'last_combat_result', None) == "victory":
                    return self._complete_order(marshal, world,
                                                f"{ally.name} won the battle!")

            # Check if ally is safe (no adjacent enemies the player can see)
            # FOG OF WAR (Session 34B): Only report enemies the player can see.
            # If enemies are hidden in fog, SUPPORT cannot assess safety.
            # Fog filters information, not mechanics.
            # S14G-3: the reading is one helper, `_support_ally_is_safe` — the
            # arrival lapse below reads the very same rule.
            ally_safe = self._support_ally_is_safe(world, marshal, ally)

            # Only auto-complete on ally_safe if no explicit max_turns set.
            # When player said "support for N turns", honor the full duration.
            has_explicit_duration = (order.condition and order.condition.max_turns)
            # AO (October 17, 2026): a FOLLOW (`standing_follow`) never
            # lapses on "secure" — it stands until cancelled, or until the
            # friend leaves the field (the arms above).
            if ally_safe and not has_explicit_duration and not getattr(order, "standing_follow", False):
                return self._complete_order(marshal, world,
                                            f"{ally.name} is secure")

            # Stay with ally
            return {
                "marshal": marshal.name,
                "command": "SUPPORT",
                "action": "supporting",
                "ally": ally.name,
                "location": marshal.location,
                "order_status": "continues",
                "message": (f"{marshal.name} marches with {ally.name} at {ally.location}."
                            if getattr(order, "standing_follow", False)
                            else f"{marshal.name} supports {ally.name} at {ally.location}.")
            }

        # Not with ally — move toward them

        # Check if engaged with enemy in current region
        enemies_here = world.get_enemies_in_region(marshal.location, marshal.nation)
        if enemies_here:
            return self._handle_blocked_path(
                marshal, enemies_here, marshal.location, world, game_state)

        # Auto-follow: when ally is moving, SUPPORT silently follows.
        # No popup — supporting marshal just tracks ally's position each turn.
        # This replaces the old cautious "ally_moving" interrupt that created
        # annoying repeated popups every turn.

        # Move toward ally
        path = self._get_personality_aware_path(marshal, ally.location, world)
        if not path:
            return self._break_order(marshal, world,
                                     f"Cannot reach {ally.name}")

        order.path = path  # Fix 1: Persist path on order for UI/reroute
        regions_to_move = getattr(marshal, 'movement_range', 1)
        moves_made = []
        last_fail = None  # FA slice 5 (FA-N41): the step's refusal, kept

        for _ in range(regions_to_move):
            if not path:
                break

            next_region = path[0]
            enemies = world.get_enemies_in_region(next_region, marshal.nation)

            if enemies:
                # DDB-20 (Pre-Deploy S13b part 2): the ally's own contested
                # field — the supporter stands at its approach, his order
                # standing, and joins the ally's next attack as a
                # reinforcement (never "reached the approach" and cleared).
                if support_stands_at_approach(order, ally, next_region, world):
                    order.path = []
                    the_clock_starts_at_the_approach(order, world)
                    return {
                        "marshal": marshal.name,
                        "command": "SUPPORT",
                        "action": "supporting",
                        "ally": ally.name,
                        "location": marshal.location,
                        "order_status": "continues",
                        # BA-4: the approach is to the province the foe holds —
                        # the friend's own (DDB-20) or one within his reach.
                        "message": (f"{marshal.name} stands at {marshal.location}, "
                                    f"at the approach to {next_region} — he joins "
                                    f"{ally.name}'s next attack there."),
                    }
                if not moves_made:
                    return self._handle_blocked_path(
                        marshal, enemies, next_region, world, game_state)
                break

            result = self.executor.execute(
                {"command": {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": next_region,
                    "_strategic_execution": True
                }},
                game_state
            )

            if result.get("success"):
                order.path.pop(0)
                path = order.path  # Keep local ref in sync
                moves_made.append(next_region)

                if marshal.location == ally.location:
                    break
            else:
                last_fail = result  # FA slice 5 (FA-N41): keep the reason
                break

        # Transit intel: regions passed through but not ended at get PARTIAL
        if len(moves_made) > 1 and marshal.nation == world.player_nation:
            for transit_region in moves_made[:-1]:
                world.update_intel_from_transit(transit_region, world.current_turn)

        if moves_made:
            # Record arrival if we reached the ally this turn
            if marshal.location == ally.location and order.arrived_turn is None:
                order.arrived_turn = world.current_turn

            # S14G-3 (Pre-Deploy S14h part 1, October 26, 2026): a plain support
            # that has ARRIVED beside a friend who is out of danger is over on
            # THIS tick. The "ally is safe" lapse lived only in the co-located
            # branch above, read at the supporter's own tick — and the player's
            # corps are processed ALPHABETICALLY, so a supporter sorting before
            # the ally found him still at home and lapsed, while one sorting
            # after found him gone, followed him, and (arriving) was only
            # evaluated a tick later, by which time the ally had gone again: Ney
            # followed the Emperor's seven-turn road home while Davout and Lannes
            # stopped. THE SEAM `_support_lapses_on_arrival` (None = today).
            lapsed = self._support_lapses_on_arrival(marshal, order, ally, world)
            if lapsed is not None:
                lapsed["regions_moved"] = moves_made
                lapsed["message"] = (f"{marshal.name} moves to support {ally.name}. "
                                     f"{lapsed['message']}")
                return lapsed

            distance = world.get_distance(marshal.location, ally.location)
            return {
                "marshal": marshal.name,
                "command": "SUPPORT",
                "order_status": "continues",
                "regions_moved": moves_made,
                "ally": ally.name,
                "distance": int(distance),
                "message": (f"{marshal.name} follows {ally.name}. "
                            if getattr(order, "standing_follow", False)
                            else f"{marshal.name} moves to support {ally.name}. ")
                           + f"{_plural_lv9(int(distance), 'region')} away."
            }

        # FA-N41: PF-8's stall idiom never reached SUPPORT — a first step
        # refused at a closed border or a covered strait re-stalled
        # "could not move toward" every turn, for ever, the order (and
        # the W6-4 march-to-the-guns authorization it carries) standing.
        stalled = self._stall_verdict(
            marshal, order, world, last_fail, ally.location,
            verb="SUPPORT", allow_reroute=True, use_weighted=False,
            toward=ally.name,
            lapse_note=(f" The standing authorization to march to "
                        f"{ally.name}'s guns lapses with it."))
        if stalled is not None:
            return stalled
        return {
            "marshal": marshal.name,
            "command": "SUPPORT",
            "order_status": "error",
            "message": f"{marshal.name} could not move toward {ally.name}."
        }

    # ══════════════════════════════════════════════════════════════════════════
    # MOVEMENT HELPER (used by interrupt response handlers)
    # ══════════════════════════════════════════════════════════════════════════

    def _execute_movement_step(self, marshal, world, game_state) -> Optional[Dict]:
        """
        Execute one movement step for a marshal's current strategic order.

        Called after interrupt responses (continue_order, go_around) to ensure
        the marshal actually progresses rather than staying stuck in place.
        Returns the movement handler result with "success" key normalized.
        """
        order = marshal.strategic_order
        if not order:
            return None

        handlers = {
            "MOVE_TO": self._execute_move_to,
            "PURSUE": self._execute_pursue,
            "HOLD": self._execute_hold,
            "SUPPORT": self._execute_support,
        }
        handler = handlers.get(order.command_type)
        if handler:
            result = handler(marshal, world, game_state)
            if result:
                # Normalize: strategic handlers use order_status, not success
                status = result.get("order_status", "")
                if "success" not in result:
                    result["success"] = status in ("continues", "completed")
            return result
        return None

    # ══════════════════════════════════════════════════════════════════════════
    # INTERRUPT SYSTEM (Cannon Fire Detection)
    # ══════════════════════════════════════════════════════════════════════════

    def _check_interrupts(self, marshal, world) -> Optional[Dict]:
        """
        Check for events that interrupt strategic execution.

        ═══════════════════════════════════════════════════════════════════
        THE GROUCHY MOMENT: Literal personality NEVER interrupts
        This is THE defining characteristic — he follows orders EXACTLY.
        Even when cannon fire is heard 2 regions away at Waterloo...
        ═══════════════════════════════════════════════════════════════════
        """
        personality = marshal.personality

        # LITERAL NEVER GETS INTERRUPTED BY CANNON FIRE
        if personality == "literal":
            return None

        # Row IC, Session 2b: a man on his task to prove himself is not
        # pulled off it by a distant battle and asks the Emperor nothing —
        # he takes no orders. (He helps only the friend his task names, by
        # its own line: `if_thens.join_line`.)
        from backend.game_logic import trial as _trial
        if _trial.on_trial(marshal):
            return None
        # Row IC, Session 3 (§6.5, D30): a man ON HIS OWN does not leave his
        # task for distant cannon fire (his own pass never reaches here; this
        # guards every other reader of the gate).
        from backend.game_logic import own_order as _own
        if _own.on_his_own(marshal):
            return None
        # Row IC, Session 3b: nor a man who FOLLOWS the commander of an army's
        # task — the army moves as one; he reaches the commander's battles by
        # the arrival roll, and leaves for no battle elsewhere.
        from backend.commands import army_task as _army_task
        if _army_task.following(world, marshal) is not None:
            return None

        # FA-D6 (slice 17, Phase 2): the treaty's road home is literal by
        # nature. It was an ORDINARY order to this system, so an aggressive
        # corps abandoned it for any battle within two provinces that
        # concerned his nation and wandered deeper into the country it was
        # leaving (measured: a stake battle one province over redirected a
        # road-home MOVE_TO on the shipped board). The order the peace
        # issued is not the marshal's to drop.
        from backend.game_logic.withdrawal import is_road_home_order
        if is_road_home_order(getattr(marshal, "strategic_order", None)):
            return None

        # Skip cannon fire if marshal recently chose "continue" (suppress for 1 turn)
        ignored_turn = getattr(marshal, 'cannon_fire_ignored_turn', None)
        if ignored_turn is not None and ignored_turn >= world.current_turn - 1:
            return None

        # Check for nearby battles (cannon fire)
        # S14G-2: the range is one constant (`CANNON_FIRE_RANGE`) — the order's
        # reply, the quote and the End Turn gate say "two provinces" from it.
        nearby_battles = world.get_battles_within_range(
            marshal.location, CANNON_FIRE_RANGE)

        for battle in nearby_battles:
            # Skip battles we're involved in
            if (battle.get("attacker") == marshal.name or
                    battle.get("defender") == marshal.name):
                continue

            # FA-S16-D2: …and battles his nation has no stake in. He can
            # hear the guns; he has no reason to abandon an order for them.
            if not _cannon_fire_concerns(world, marshal, battle):
                continue

            # SR-2e AAR-9: only a war his nation is in may pull him off
            # his order; any other battle it has a stake in is at most asked.
            lawful = cannon_fire_is_lawful(world, marshal, battle)
            if personality == "aggressive" and lawful:
                # Aggressive rushes toward battle
                return {
                    "type": "cannon_fire",
                    "action": "redirect",
                    "battle_location": battle["location"],
                    "message": f"Cannon fire at {battle['location']}! "
                               f"Rushing to join!"
                }
            else:
                # Cautious (and balanced/loyal) asks player — and an
                # aggressive marshal asks too when the war is not ours.
                clause = ("" if lawful else
                          cannon_fire_war_clause(world, marshal, battle))
                return {
                    "type": "cannon_fire",
                    "action": "ask",
                    "battle_location": battle["location"],
                    "not_our_war": (not lawful),
                    "war_clause": clause,
                    "message": (f"Cannon fire heard from {battle['location']}. "
                                + (f"{clause} " if clause else "")
                                + "Investigate?")
                }

        return None

    def _handle_interrupt(self, marshal, interrupt, world, game_state) -> Optional[Dict]:
        """Handle an interrupt event."""
        if interrupt["type"] == "cannon_fire":
            order = marshal.strategic_order

            if interrupt["action"] == "redirect":
                # Aggressive auto-redirects — cancel current order, move/attack toward battle
                battle_loc = interrupt["battle_location"]
                cmd_type = order.command_type if order else "unknown"
                # FA slice 3 review round (R1-F1/F2, R2-F3): the order is
                # no longer cleared HERE. Clearing it before the attack meant
                # a REFUSED attack (an engaged corps, a shut crossing) destroyed
                # a live order for nothing — and, with `in_strategic_mode`
                # False, a recklessness-3 cavalryman armed a CHARGE popup the
                # end-turn wire cannot carry (WO-25's shape). The order stands
                # while the executor answers; it is abandoned below only for a
                # battle actually fought or a march actually made.

                # Distance-based response: attack if in range, otherwise move toward
                is_cavalry = getattr(marshal, 'cavalry', False)
                attack_range = getattr(marshal, 'movement_range', 1) if is_cavalry else 1
                path_to_battle = world.find_path(marshal.location, battle_loc)
                distance = len(path_to_battle) - 1 if path_to_battle else 999

                enemies_at_battle = [
                    m for m in world.get_enemies_of_nation(marshal.nation)
                    if m.location == battle_loc and m.strength > 0
                ]

                print(f"[STRATEGIC INTERRUPT] {marshal.name}: Cannon fire at {battle_loc}")
                print(f"[STRATEGIC INTERRUPT]   Distance={distance}, cavalry={is_cavalry}, "
                      f"attack_range={attack_range}")
                print(f"[STRATEGIC INTERRUPT]   Enemies present={bool(enemies_at_battle)}")

                action_taken = "redirect"
                action_result = {}

                if distance <= attack_range and enemies_at_battle:
                    # Within attack range AND enemy present — ATTACK
                    print(f"[STRATEGIC INTERRUPT] {marshal.name}: Within attack range, attacking!")
                    action_taken = "attack"
                    action_result = self.executor.execute(
                        {"command": {
                            "action": "attack",
                            "marshal": marshal.name,
                            "target": enemies_at_battle[0].name,
                            "_strategic_execution": True,
                        }},
                        game_state
                    )
                elif distance > 0 and path_to_battle and len(path_to_battle) > 1:
                    # Move toward battle (one step for infantry, up to movement_range for cavalry)
                    steps = min(attack_range, len(path_to_battle) - 1)
                    print(f"[STRATEGIC INTERRUPT] {marshal.name}: Rushing toward battle "
                          f"({distance} away, {_plural_lv9(int(steps), 'step')})")
                    action_taken = "move"
                    for i in range(steps):
                        next_region = path_to_battle[1 + i]
                        step_result = self.executor.execute(
                            {"command": {
                                "marshal": marshal.name,
                                "action": "move",
                                "target": next_region,
                                "_strategic_execution": True,
                            }},
                            game_state
                        )
                        if not step_result.get("success"):
                            # SR-2e AAR-9 rider: a refused FIRST step names
                            # its own reason — the loop used to keep only
                            # successes, so every refusal was reported as
                            # "no road leads there" (false beside a road
                            # the movement law had closed).
                            if (not action_result):
                                action_result = step_result
                            break
                        action_result = step_result

                # Extract only safe serializable fields from action result
                action_success = action_result.get("success", False)
                action_events = action_result.get("events", [])
                action_msg = action_result.get("message", "")

                flavor = _strategic_command_flavor(cmd_type) if order else "his orders"
                answered = ((action_taken == "attack"
                             and not attack_was_refused(action_result))
                            or (action_taken == "move" and action_success))
                if not answered:
                    # The guns go unanswered; the order STANDS.
                    reason = (refusal_reason(action_result) if action_result
                              else "no road leads there.")
                    return {
                        "marshal": marshal.name,
                        "command": cmd_type,
                        "interrupt": "cannon_fire",
                        "interrupt_type": "cannon_fire",
                        "action_taken": ("attack_refused" if action_taken == "attack"
                                         else "redirect_refused"),
                        "action_success": False,
                        "action_events": [],
                        "battle_location": battle_loc,
                        "to": battle_loc,
                        "order_status": "continues",
                        "message": (f"{marshal.name} hears cannon fire at {battle_loc} "
                                    f"but cannot answer it — {reason} "
                                    f"{flavor.capitalize()} continues."),
                        **refusal_keys(action_result),
                    }
                # The abandonment is real: a battle fought or a march made.
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2
                marshal.holding_position = False
                marshal.hold_region = ""
                row = {
                    "marshal": marshal.name,
                    "command": cmd_type,
                    "interrupt": "cannon_fire",
                    "interrupt_type": "cannon_fire",
                    "action_taken": action_taken,
                    "action_success": action_success,
                    "action_events": action_events,
                    "battle_location": battle_loc,
                    "to": battle_loc,
                    "order_status": "interrupted",
                    "message": f"{marshal.name} hears cannon fire! "
                               f"Abandoning orders — rushing to {battle_loc}! "
                               f"{action_msg}".strip(),
                }
                if action_taken == "attack":
                    # R2-F3: the fighting redirect carried only
                    # `action_events` — no report, no tableau.
                    row.update(_combat_carry(action_result))
                return row

            else:
                # Cautious asks player (and, since SR-2e AAR-9, an aggressive
                # marshal whose guns are not our war — the ask names whose).
                _clause = str(interrupt.get("war_clause") or "")
                return {
                    "marshal": marshal.name,
                    "command": order.command_type if order else "unknown",
                    "interrupt": "cannon_fire",
                    "requires_input": True,
                    "interrupt_type": "cannon_fire",
                    "battle_location": interrupt["battle_location"],
                    "not_our_war": bool(interrupt.get("not_our_war")),
                    "message": (f"{interrupt_speaker(marshal)}: 'Cannon fire at "
                                f"{interrupt['battle_location']}, Sire."
                                + (f" {_clause}" if _clause else "")
                                + " Investigate?'"),
                    "options": ["investigate", "continue_order", "hold_position"]
                }

        return None

    # ══════════════════════════════════════════════════════════════════════════
    # CONDITION CHECKING
    # ══════════════════════════════════════════════════════════════════════════

    # CR-7-9: the arms of a condition, read by ONE function. The labels are the
    # personality-voiced completion lines the game has always spoken; the
    # `fact` is the plain clause the all-of progress beat uses ("Davout has
    # arrived") — a timer that lands early must not say "abandons".
    _ARM_KEYS = ("max_turns", "until_marshal_arrives", "until_marshal_destroyed",
                 "until_relieved", "until_battle_won")

    def _turns_active(self, order, world) -> int:
        """Turns the order has been in force INCLUDING the turn being closed
        (`count_order_turns`, the one rule the Ledger reads too)."""
        return count_order_turns(order, int(world.current_turn), including_current=True)

    def _condition_arms(self, marshal, condition, world):
        """[(key, met, label, fact)] for every arm the condition carries, in the
        fixed evaluation order (timer, arrival, destruction, relief, battle)."""
        order = marshal.strategic_order
        personality = getattr(marshal, 'personality', 'balanced')
        arms = []
        if condition.max_turns is not None:
            turns_active = self._turns_active(order, world)
            met = turns_active >= condition.max_turns
            label = ""
            if met:
                if order.command_type == "HOLD":
                    location = order.target or marshal.location
                    if personality == "aggressive":
                        label = f"{marshal.name} grows restless and abandons {location}."
                    elif personality == "cautious":
                        label = f"{marshal.name} has held {location} for the agreed duration. Awaiting new orders."
                    elif personality == "literal":
                        label = f"{marshal.name} reports: Hold order complete. {condition.max_turns} turns elapsed at {location}."
                    else:
                        label = f"{marshal.name} completes the timed hold at {location}."
                else:
                    label = f"Order complete after {_plural_lv9(int(condition.max_turns), 'turn')}"
            arms.append(("max_turns", met, label,
                         f"The agreed {_plural_lv9(int(condition.max_turns), 'turn')} "
                         f"{'has' if int(condition.max_turns) == 1 else 'have'} passed."))
        if condition.until_marshal_arrives:
            target = world.get_marshal(condition.until_marshal_arrives)
            met = bool(target and target.location == marshal.location)
            ally_name = condition.until_marshal_arrives
            label = ""
            if met:
                if personality == "aggressive":
                    label = f"Finally! {ally_name} has arrived. Now we can take the fight to them!"
                elif personality == "cautious":
                    label = f"{ally_name} has arrived. Position secured, Sire."
                elif personality == "literal":
                    label = f"{marshal.name} reports: {ally_name} arrived as specified. Hold order complete."
                else:
                    label = f"{ally_name} has arrived. {marshal.name} awaits new orders."
            arms.append(("until_marshal_arrives", met, label, f"{ally_name} has arrived."))
        if condition.until_marshal_destroyed:
            target = world.get_marshal(condition.until_marshal_destroyed)
            met = (not target) or target.strength <= 0
            enemy_name = condition.until_marshal_destroyed
            label = ""
            if met:
                if personality == "aggressive":
                    label = f"{_shown_name(enemy_name)} is finished! The hunt was glorious!"
                elif personality == "cautious":
                    label = f"{_shown_name(enemy_name)} has been eliminated. Threat neutralized."
                elif personality == "literal":
                    label = f"{marshal.name} reports: Target ({_shown_name(enemy_name)}) destroyed. Order complete."
                else:
                    label = f"{_shown_name(enemy_name)} destroyed. {marshal.name} awaits new orders."
            arms.append(("until_marshal_destroyed", met, label, f"{_shown_name(enemy_name)} is destroyed."))
        if condition.until_relieved:
            marshals_here = world.get_marshals_in_region(marshal.location)
            allies = [m for m in marshals_here
                      if m.nation == marshal.nation and m.name != marshal.name]
            met = bool(allies)
            label = ""
            fact = "He is relieved."
            if met:
                relief_name = allies[0].name
                fact = f"{relief_name} has relieved him."
                if personality == "aggressive":
                    label = f"About time! {relief_name} takes over. Free to hunt!"
                elif personality == "cautious":
                    label = f"Relieved by {relief_name}. Orderly handover complete."
                elif personality == "literal":
                    label = f"{marshal.name} reports: Relieved by {relief_name}. Awaiting new orders."
                else:
                    label = f"Relieved by {relief_name}. {marshal.name} ready for new orders."
            arms.append(("until_relieved", met, label, fact))
        if condition.until_battle_won:
            battle_ending_results = ("victory", "stalemate")
            # CR-7-4 item 5: a battle fought BEFORE the order was issued is not
            # this order's battle. The order-scoped result is read first (the
            # order-driven combat seam writes it); the marshal-scoped result
            # counts only when his `last_combat_turn` is on or after the turn
            # the order started — every tactical seam stamps it now. A legacy
            # save with a result and no turn reads as stale (fails closed).
            since = getattr(order, "started_turn", None)

            def _fought_since(m) -> bool:
                turn = getattr(m, "last_combat_turn", None)
                return since is None or (turn is not None and turn >= since)

            met = False
            label = ""
            fact = "The battle is decided."
            combat_result = getattr(order, "last_combat_result", None)
            if combat_result not in battle_ending_results and _fought_since(marshal):
                combat_result = getattr(marshal, 'last_combat_result', None)
            if combat_result in battle_ending_results:
                met = True
                label = "Victory achieved!" if combat_result == "victory" else "Battle concluded (stalemate)."
                fact = "The battle is won." if combat_result == "victory" else "The battle is concluded."
            elif order.command_type == "SUPPORT":
                # For SUPPORT, also check ally's combat
                ally = world.get_marshal(order.target)
                if ally and _fought_since(ally):
                    ally_result = getattr(ally, 'last_combat_result', None)
                    if ally_result in battle_ending_results:
                        met = True
                        label = f"{ally.name} won the battle!" if ally_result == "victory" else f"Battle at {ally.location} concluded."
                        fact = label
            arms.append(("until_battle_won", met, label, fact))
        cap = getattr(condition, "cap_turns", None)
        if cap is not None:
            # CC-X7: a Compromise's agreed timer on an all-of order — never
            # one of the arms to wait for; `_check_condition` lets it end the
            # order on its own.
            met = self._turns_active(order, world) >= int(cap)
            agreed = _plural_lv9(int(cap), 'turn')
            arms.append(("cap_turns", met,
                         (f"{marshal.name} has given the agreed {agreed} — "
                          f"the order ends there." if met else ""),
                         f"The agreed {agreed} {'has' if int(cap) == 1 else 'have'} passed."))
        return arms

    def _check_condition(self, marshal, condition, world) -> Tuple[bool, str]:
        """(met, line). Any-of (the default): the first met arm ends the order
        on its own line. All-of (`require_all`, CR-7-9): a newly met arm is
        LATCHED on `order.condition_progress` and reported as progress —
        `(False, note)` — and the order ends when every arm has landed, on the
        line of the arm that closed the set. CC-X7: an agreed cap
        (`cap_turns`) ends it on its own, whichever comes first."""
        arms = self._condition_arms(marshal, condition, world)
        for key, met, label, _fact in arms:
            if key == "cap_turns" and met:
                return (True, label)
        arms = [arm for arm in arms if arm[0] != "cap_turns"]
        if not arms:
            return (False, "")
        if not getattr(condition, "require_all", False):
            for _key, met, label, _fact in arms:
                if met:
                    return (True, label)
            return (False, "")
        order = marshal.strategic_order
        progress = list(getattr(order, "condition_progress", None) or [])
        newly = [(key, label, fact) for key, met, label, fact in arms
                 if met and key not in progress]
        progress.extend(key for key, _l, _f in newly)
        if order is not None:
            order.condition_progress = progress
        if all(key in progress for key, _m, _l, _f in arms):
            closing = newly[-1][1] if newly else ""
            return (True, (f"{closing} " if closing else "")
                    + f"With that, every condition of {marshal.name}'s order is met.")
        if newly:
            from backend.ai.condition_grammar import describe_condition
            waiting = describe_condition(condition, progress=progress, only_unmet=True)
            facts = " ".join(fact for _k, _l, fact in newly)
            return (False, f"{facts} {marshal.name} holds on — {waiting} as well.")
        return (False, "")

    # ══════════════════════════════════════════════════════════════════════════
    # HELPER METHODS
    # ══════════════════════════════════════════════════════════════════════════

    def _complete_order(self, marshal, world, reason: str) -> Dict:
        """Complete a strategic order successfully."""
        order = marshal.strategic_order
        cmd_type = order.command_type if order else "unknown"
        target = order.target if order else ""
        print(f"[STRATEGIC] {marshal.name}: ORDER COMPLETE - {reason}")
        marshal.strategic_order = None

        # Clear holding_position if HOLD order completes
        if cmd_type == "HOLD":
            marshal.holding_position = False
            marshal.hold_region = ""

        # Literal gets trust bonus for completing orders precisely
        is_literal = marshal.personality == "literal"
        completion_msg = reason
        if is_literal:
            marshal.trust.modify(5)
            # W6-5 §7.2.2: the completion report quotes the order's own
            # words — "The order was 'march to Swabia'. Swabia is reached."
            original = getattr(order, "original_command", "") if order else ""
            if original:
                from backend.game_logic.marshal_voice import literal_completion
                completion_msg = literal_completion(
                    original, reason, marshal.name, int(world.current_turn),
                    marshal=(marshal if marshal.nation == getattr(
                        world, 'player_nation', 'France') else None))
        elif getattr(marshal, 'nation', '') == getattr(world, 'player_nation',
                                                       'France'):
            # Marshal Voice Tier 1: aggressive/cautious completion reports
            # carry one register line after the plain reason (GR6,
            # display-only; unknown personalities pass through unchanged).
            from backend.game_logic.marshal_voice import personality_completion
            completion_msg = personality_completion(
                marshal.personality, reason, marshal.name,
                int(world.current_turn), marshal=marshal)

        # Notification: strategic order complete (player marshals only)
        if getattr(marshal, 'nation', '') == getattr(world, 'player_nation', 'France'):
            from backend.notifications import (
                create_notification, NotificationPriority, STRATEGIC_ORDER_COMPLETE,
            )
            title, message = _order_done_notice(marshal, cmd_type, reason)
            world.notifications.add(create_notification(
                notification_type=STRATEGIC_ORDER_COMPLETE,
                priority=NotificationPriority.HIGH,
                title=title,
                message=message,
                turn_created=int(world.current_turn),
                details={"marshal": marshal.name, "order_type": cmd_type, "target": target},
            ))

        return {
            "marshal": marshal.name,
            "command": cmd_type,
            "order_status": "completed",
            "reason": reason,
            "message": completion_msg,
            "precision_bonus": is_literal
        }

    def _break_order(self, marshal, world, reason: str) -> Dict:
        """Break a strategic order (could not complete)."""
        order = marshal.strategic_order
        cmd_type = order.command_type if order else "unknown"
        print(f"[STRATEGIC] {marshal.name}: ORDER CANCELLED - {reason}")
        marshal.strategic_order = None

        # Clear holding_position if HOLD order breaks
        if cmd_type == "HOLD":
            marshal.holding_position = False
            marshal.hold_region = ""

        return {
            "marshal": marshal.name,
            "command": cmd_type,
            "order_status": "breaks",
            "reason": reason,
            "message": f"Order cancelled: {reason}"
        }

    def _handle_blocked_path(self, marshal, enemies, blocked_region,
                             world, game_state) -> Dict:
        """Handle enemy blocking the path.

        IMPORTANT: If the player already responded to this same enemy blocking
        this same turn (or the previous turn), don't re-ask — just hold.
        Without this, contact interrupts loop infinitely every turn when
        a persistent enemy blocks a SUPPORT/MOVE_TO path.

        Session 36: Fog-discovery messages. When blocked region is below FULL
        visibility, use discovery language ("Enemy forces discovered ahead!")
        instead of standard language ("Enemy at region"). This makes existing
        contact interrupts feel like genuine discoveries in fog.
        """
        from backend.models.intel import FULL as FULL_VIS

        personality = marshal.personality
        order = marshal.strategic_order
        enemy = pick_contact_enemy(order, enemies)  # CR-7-6

        # Session 36: Check if this is a fog discovery (region below FULL visibility)
        is_fog_discovery = False
        if hasattr(world, 'get_region_intel'):
            region_intel = world.get_region_intel(blocked_region)
            is_fog_discovery = (region_intel.visibility != FULL_VIS)

        # Suppress re-asking about the same enemy (prevents infinite interrupt loop)
        last_contact_enemy = getattr(order, 'last_contact_enemy', None)
        last_contact_turn = getattr(order, 'last_contact_turn', None)
        if (last_contact_enemy == enemy.name and
                last_contact_turn is not None and
                world.current_turn - last_contact_turn <= 1):
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "order_status": "continues",
                "action": "blocked",
                "message": f"{marshal.name} holds position — {_shown_name(enemy.name)} "
                           f"still blocks the path at {blocked_region}."
            }

        # FA-15 (slice 3, Sept 4 2026): an enemy on the FAR SHORE of a shut
        # crossing used to reach the personality arms below — the aggressive
        # arm attacked across the water (refused, then narrated as a battle),
        # the cautious arm ASKED and offered a dead 'attack'. The honest
        # `blocked_naval` break in `_execute_move_to` was unreachable
        # whenever an enemy held the far shore, which for London is always.
        # The executor's own predicate, asked first: a shore it will refuse
        # is never attacked, asked about, or rerouted around.
        _verdict = strike_crossing_verdict(world, marshal, blocked_region)
        if _verdict is not None:
            _refusal = verdict_as_refusal(_verdict)
            broken = self._break_order(
                marshal, world,
                f"{marshal.name}'s {_strategic_command_flavor(order.command_type)} "
                f"halts at the water's edge — {refusal_reason(_refusal)}")
            broken.update({"action": "attack_refused", **refusal_keys(_refusal)})
            return broken

        if personality == "literal":
            # NPC-5 (review round): ONE source, shared with the
            # executor's first-step copy — see `resolve_order_destination`.
            destination = resolve_order_destination(world, marshal, order)

            # Session 37: If enemy is AT the destination, don't reroute — halt
            # and report. Rerouting around the destination itself is nonsensical.
            if blocked_region == destination:
                order.last_contact_enemy = enemy.name
                order.last_contact_turn = world.current_turn
                if is_fog_discovery:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces discovered at "
                           f"{blocked_region}! Cannot proceed to destination. "
                           f"Awaiting orders.'")
                else:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces hold {blocked_region} "
                           f"— destination blocked. Awaiting orders.'")
                return {
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "awaiting_response",
                    "requires_input": True,
                    "interrupt_type": "destination_blocked",
                    "enemy": enemy.name,
                    "location": blocked_region,
                    "fog_discovery": is_fog_discovery,
                    "message": msg,
                    "options": ["attack", "go_around", "hold_position",
                                "cancel_order"]
                }

            # Reroute silently around ALL enemy regions (mid-path only)
            enemy_regions = self._get_enemy_occupied_regions(
                marshal.nation, world, marshal=marshal)
            # Always include the just-discovered blocked region even if fog
            # doesn't reflect it yet (physical encounter is authoritative)
            if blocked_region not in enemy_regions:
                enemy_regions.append(blocked_region)
            # MOVE_TO and HOLD use weighted pathfinding for terrain-aware rerouting
            use_weighted = (order.command_type in ("MOVE_TO", "HOLD"))
            # FA slice 5: a reroute prefers a lawful corridor and must
            # still AVOID what it fled (it used to be terrain-only).
            new_path, _ = plot_route(
                world, marshal, destination, use_weighted=use_weighted,
                avoid_regions=enemy_regions, avoid_is_law=True)
            if new_path:
                order.path = list(new_path)
                # Session 36: Discovery vs standard reroute message
                if is_fog_discovery:
                    msg = (f"{marshal.name} discovers enemy forces and adjusts "
                           f"route to avoid {blocked_region}.")
                else:
                    msg = (f"{marshal.name} adjusts route to avoid "
                           f"enemy at {blocked_region}.")
                return {
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "action": "reroute",
                    "avoiding": blocked_region,
                    "order_status": "continues",
                    "fog_discovery": is_fog_discovery,
                    "message": msg,
                }
            return self._break_order(marshal, world,
                                     f"Path blocked at {blocked_region}, no alternate route")

        elif personality == "aggressive":
            # NPC-5 (review round): ONE source, shared with the
            # executor's first-step copy — see `resolve_order_destination`.
            destination = resolve_order_destination(world, marshal, order)

            # Session 37: If enemy is AT the destination, auto-attack or
            # ask player without go_around (can't reroute around destination)
            if blocked_region == destination:
                # CR-5 Phase 3: an INFERRED order uses fortification/terrain-
                # aware odds so it cannot silently assault a dug-in superior
                # force at the destination; explicit orders keep the raw ratio.
                # go_around is not valid at a destination, so this keeps the
                # destination_blocked interrupt rather than the generic gate.
                inferred = getattr(order, "delegation_inferred", False)
                if inferred:
                    from backend.commands.objection_v2 import inferred_attack_favorable
                    favorable = inferred_attack_favorable(marshal, enemy, game_state)
                else:
                    favorable = (marshal.strength / max(1, enemy.strength)) >= 0.7
                if favorable and self._should_auto_attack(marshal, enemy, world):
                    result = self.executor.execute(
                        {"command": {
                            "marshal": marshal.name,
                            "action": "attack",
                            "target": enemy.name,
                            "_strategic_execution": True
                        }},
                        game_state
                    )
                    return self._handle_combat_result(
                        marshal, enemy, result, world, game_state)
                # Bad odds at destination — ask without go_around. An inferred
                # order names the marshal's reading (§6.3c legibility, Acc #7).
                order.last_contact_enemy = enemy.name
                order.last_contact_turn = world.current_turn
                if inferred:
                    from backend.commands.delegation import describe_inferred_bad_odds
                    # PC-8: solo read, mustered addendum.
                    msg = describe_inferred_bad_odds(
                        marshal.name, enemy.name,
                        self.executor._combat._bad_odds_muster_note(
                            marshal, enemy, world))
                elif getattr(order, "combat_attempts", 0) > 0:
                    # FA slice 3 review round (R1-F5): after `continue_order`
                    # this arm said "Odds unfavorable" at 6:1 — only the
                    # mid-path twin carried the inconclusive-assault copy.
                    msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} still holds "
                           f"{blocked_region}. Previous assault was inconclusive. "
                           f"Orders?'")
                elif is_fog_discovery:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces discovered at "
                           f"{blocked_region}! Destination held by {_shown_name(enemy.name)}. "
                           f"Odds unfavorable — awaiting orders.'")
                else:
                    msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} holds {blocked_region} "
                           f"— destination blocked. Odds unfavorable.'")
                if not inferred and THE_EXPLICIT_INTERRUPT_NAMES_THE_MUSTER:
                    msg += self.executor._combat._bad_odds_muster_note(
                        marshal, enemy, world)
                return {
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "awaiting_response",
                    "requires_input": True,
                    "interrupt_type": "destination_blocked",
                    "enemy": enemy.name,
                    "location": blocked_region,
                    "fog_discovery": is_fog_discovery,
                    "message": msg,
                    "options": ["attack_anyway", "hold_position",
                                "cancel_order"]
                }

            # CR-5 Phase 3: an inferred order's assault on a fortified superior
            # force routes through the one-modal confirm (§6.3c) before the
            # fortification-blind raw ratio below can auto-commit it. Explicit
            # orders keep the raw-ratio path. The marshal is still en route here
            # (blocked mid-path, not at the destination), so go_around is valid.
            gate = self._inferred_attack_gate(marshal, enemy, game_state,
                                              allow_reroute=True)
            if gate is not None:
                return gate
            ratio = marshal.strength / max(1, enemy.strength)
            if ratio >= 0.7 and self._should_auto_attack(marshal, enemy, world):
                # Auto-attack — favorable enough odds
                result = self.executor.execute(
                    {"command": {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": enemy.name,
                        "_strategic_execution": True
                    }},
                    game_state
                )
                return self._handle_combat_result(
                    marshal, enemy, result, world, game_state)

            # Bad odds or previous failed attempt — ask player
            if order.combat_attempts > 0:
                msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} still blocks the path. "
                       f"Previous assault was inconclusive. Orders?'")
            else:
                # Session 36: Discovery prefix for fogged regions
                if is_fog_discovery:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces discovered ahead! "
                           f"{_shown_name(enemy.name)} blocks the path at {blocked_region}. "
                           f"Odds unfavorable.'")
                else:
                    msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} blocks the path. "
                           f"Odds unfavorable.'")
            if THE_EXPLICIT_INTERRUPT_NAMES_THE_MUSTER:
                msg += self.executor._combat._bad_odds_muster_note(
                    marshal, enemy, world)
            # Track contact to prevent infinite interrupt loop next turn
            order.last_contact_enemy = enemy.name
            order.last_contact_turn = world.current_turn
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "order_status": "awaiting_response",
                "requires_input": True,
                "interrupt_type": "contact_bad_odds",
                "enemy": enemy.name,
                "location": blocked_region,
                "fog_discovery": is_fog_discovery,
                "message": msg,
                "options": ["attack_anyway", "go_around", "hold_position",
                            "cancel_order"]
            }

        else:  # cautious (and balanced/loyal) — always ask
            # NPC-5 (review round): ONE source, shared with the
            # executor's first-step copy — see `resolve_order_destination`.
            destination = resolve_order_destination(world, marshal, order)

            # Track contact to prevent infinite interrupt loop next turn
            order.last_contact_enemy = enemy.name
            order.last_contact_turn = world.current_turn

            # Session 37: If enemy is AT the destination, no go_around option
            if blocked_region == destination:
                if getattr(order, "combat_attempts", 0) > 0:
                    # FA slice 3 review round (R1-F5): the cautious twin of
                    # the inconclusive-assault copy.
                    msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} still holds "
                           f"{blocked_region}. Previous assault was inconclusive. "
                           f"How shall I proceed?'")
                elif is_fog_discovery:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces discovered at "
                           f"{blocked_region}! Destination held. "
                           f"How shall I proceed?'")
                else:
                    msg = (f"{interrupt_speaker(marshal)}: 'Enemy holds {blocked_region} "
                           f"— destination blocked. How shall I proceed?'")
                return {
                    "marshal": marshal.name,
                    "command": order.command_type,
                    "order_status": "awaiting_response",
                    "requires_input": True,
                    "interrupt_type": "destination_blocked",
                    "enemy": enemy.name,
                    "location": blocked_region,
                    "fog_discovery": is_fog_discovery,
                    "message": msg,
                    "options": ["attack", "hold_position",
                                "cancel_order"]
                }

            # Session 36: Discovery vs standard contact message
            if is_fog_discovery:
                msg = (f"{interrupt_speaker(marshal)}: 'Enemy forces discovered at "
                       f"{blocked_region}! How shall I proceed?'")
            else:
                msg = (f"{interrupt_speaker(marshal)}: 'Enemy at {blocked_region}. "
                       f"How shall I proceed?'")
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "order_status": "awaiting_response",
                "requires_input": True,
                "interrupt_type": "contact",
                "enemy": enemy.name,
                "location": blocked_region,
                "fog_discovery": is_fog_discovery,
                "message": msg,
                "options": ["attack", "go_around", "hold_position",
                            "cancel_order"]
            }

    def _handle_combat_result(self, marshal, enemy, result,
                              world, game_state) -> Dict:
        """Handle combat result during strategic execution.

        WO-33 (slice 12): every row this returns carries the battle it
        reports — `battle_report` (Berthier's after-action report) and
        `battle_details` (the executor's cleaned result) — the same keys
        the HOLD sally and the artillery HOLD already ship. The pursue arms
        kept only the message, so a real battle fought during end-turn
        strategic processing reached the client and every digest reader
        with no report at any depth (the CA8-25 class, one seam over).
        """
        order = marshal.strategic_order
        if attack_was_refused(result):
            # FA-14 / FA-19 (slice 3, Sept 4 2026): the executor REFUSED the
            # attack — no battle, nobody lost a man — and this function used
            # to fall into its stalemate arm: "attacked Moore during march
            # but the battle was inconclusive", a `combat_stalemate`
            # interrupt, `combat_attempts` charged, `in_combat_this_turn`
            # and `last_combat_result` overwritten. None of that now: the
            # refusal ends the order with the executor's own reason (the
            # PF-8 / DEF-5 water's-edge idiom — the pathfinder is edge-blind,
            # a reroute would plan the same crossing), and touches no combat
            # record.
            reason = refusal_reason(result)
            if not order:
                return {
                    "marshal": marshal.name,
                    "command": "unknown",
                    "action": "attack_refused",
                    "order_status": "breaks",
                    "message": f"{marshal.name} cannot attack {_shown_name(enemy.name)} — {reason}",
                    **refusal_keys(result),
                }
            flavor = _strategic_command_flavor(order.command_type)
            if result.get("blocked_naval"):
                text = f"{marshal.name}'s {flavor} halts at the water's edge — {reason}"
            else:
                text = f"{marshal.name} cannot attack {_shown_name(enemy.name)} — {reason}"
            broken = self._break_order(marshal, world, text)
            broken.update({"action": "attack_refused", "target": enemy.name,
                           **refusal_keys(result)})
            return broken

        carry = _combat_carry(result)
        if not order:
            # Order was cleared (e.g., by break during combat)
            return {
                "marshal": marshal.name,
                "command": "unknown",
                "action": "combat",
                "order_status": "breaks",
                "message": f"{marshal.name} engaged {_shown_name(enemy.name)}.",
                **carry,
            }

        # ══════════════════════════════════════════════════════════════
        # FA-N3 — DERIVE THE OUTCOME FROM THE VICTOR, NOT FROM A WORD
        # NOTHING EVER WRITES.
        #
        # Both prior reads were production-dead, so EVERY battle fought
        # under a standing strategic order fell through to the stalemate
        # arm below:
        #
        #   (a) `events[0]["outcome"]` — `combat.py` assigns exactly six
        #       outcome words (`attacker_victory`, `defender_victory`,
        #       `attacker_tactical_victory`, `defender_tactical_victory`,
        #       `mutual_destruction`, `stalemate`). None of them is the
        #       literal "victory" or "defeat" the arms below compare
        #       against, so the read could never satisfy them.
        #   (b) `result["battle_result"]` — `_execute_attack` returns no
        #       such top-level key. Measured: its result keys are
        #       action_info / action_summary / battle_diorama / battle_name
        #       / battle_report / events / message / reinforcement_* /
        #       success.
        #
        # Measured on the shipped 1805 boot: Ney with a standing MOVE_TO
        # ANNIHILATED Mack at Frankfurt — defender strength 0,
        # `enemy_destroyed`, event outcome `attacker_victory`, victor
        # `Ney` — and this function reported "the battle was inconclusive.
        # Continue move to?", mounted a `combat_stalemate` interrupt, and
        # charged the order a failed `combat_attempts` for a total
        # victory. The core multi-turn loop of the game ("march to Vienna
        # and fight through whatever stands in the way") could not report
        # its own outcome.
        #
        # `_respond_blocked_path` reads the victor rather than the outcome
        # word, and this is that idiom in the one place that lacked it —
        # though not a claim that the sibling is complete: it handles
        # neither no-victor shape, and closing that gap is FA-14's slice.
        # The marshal is always the ATTACKER here — both callers
        # execute `action: attack` for him — so victor == his name is a
        # win, a different victor is a defeat, and no victor (stalemate or
        # mutual destruction) is a draw.
        #
        # The scan looks for the battle event rather than trusting index
        # 0, and honours the `glorious_charge` event's own `attacker_won`
        # flag the way the HOLD sally arm above already does — a charge
        # names a winner, not a victor.
        # ══════════════════════════════════════════════════════════════
        outcome = "unknown"
        events = result.get("events", [])
        if not isinstance(events, list):
            events = [events] if events else []
        victor = ""
        outcome_word = ""
        for event in events:
            if not isinstance(event, dict):
                continue
            if event.get("type") == "glorious_charge":
                outcome = "victory" if event.get("attacker_won") else "defeat"
                break
            if event.get("type") == "battle" or "victor" in event:
                victor = str(event.get("victor") or "")
                outcome_word = str(event.get("outcome") or "")
                break
        if outcome == "unknown":
            if not victor:
                victor = str((result.get("battle_result") or {}).get("victor") or "")
            if victor and victor == marshal.name:
                outcome = "victory"
            elif victor:
                outcome = "defeat"
            elif outcome_word:
                # A battle event that names its outcome but NOT its victor.
                # There is exactly one such shape and the first cut of this
                # fix missed it: `combat_executor`'s `auto_kill_event` (the
                # auto-bombardment kill) is `type: "battle"`,
                # `outcome: "attacker_victory"`, and carries no `victor` key
                # at all — so a corps annihilated by artillery under a
                # standing order still reported a draw. The marshal is
                # always the ATTACKER at this seam, so the attacker/defender
                # half of combat.py's vocabulary IS the answer.
                if outcome_word.startswith("attacker"):
                    outcome = "victory"
                elif outcome_word.startswith("defender"):
                    outcome = "defeat"
                else:  # stalemate, mutual_destruction
                    outcome = "stalemate"
            else:
                # No battle at all. This is an attack the executor REFUSED —
                # reachable, e.g. through the NV-4 crossing gate — and it is
                # narrated below as an inconclusive battle, which is a lie.
                # That lie is FA-14's row (its `not result.get("success")`
                # guard belongs at the head of this function) with FA-N26 and
                # FA-N40 as its narration siblings; it is UNCHANGED here, and
                # named rather than silently inherited.
                outcome = "stalemate"

        # Record combat for loop prevention
        order.last_combat_enemy = enemy.name
        order.last_combat_turn = world.current_turn
        order.last_combat_result = outcome

        # Track failed attempts — stalemate increments, victory resets
        if outcome == "victory":
            order.combat_attempts = 0
        elif outcome != "defeat":  # stalemate/unknown
            order.combat_attempts = getattr(order, 'combat_attempts', 0) + 1

        # Update marshal tracking
        marshal.in_combat_this_turn = True
        marshal.last_combat_turn = world.current_turn
        marshal.last_combat_location = marshal.location

        if outcome == "victory":
            marshal.last_combat_result = "victory"
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "action": "combat",
                "target": enemy.name,
                "outcome": "victory",
                "order_status": "continues",
                "message": f"{marshal.name} defeats {_shown_name(enemy.name)}! Continuing.",
                **carry,
            }

        elif outcome == "defeat":
            marshal.last_combat_result = "defeat"
            broken = self._break_order(marshal, world,
                                       f"Defeated by {_shown_name(enemy.name)}")
            broken.update({"action": "combat", "target": enemy.name,
                           "outcome": "defeat", **carry})
            return broken

        else:  # stalemate / unknown
            marshal.last_combat_result = "stalemate"
            # FA-34 (slice 3): "Continue move to?" was the raw enum; the
            # flavor helper the answer arms already use says "his march".
            stalemate_msg = (
                f"{marshal.name} attacked {_shown_name(enemy.name)} during "
                f"{_strategic_command_flavor(order.command_type)} but the "
                f"battle was inconclusive. Continue "
                f"{_strategic_command_flavor(order.command_type)}?")
            marshal.pending_interrupt = {
                # See the contact_bad_odds builder above — the popup needs the
                # marshal name to answer via /strategic_response.
                "marshal": marshal.name,
                "interrupt_type": "combat_stalemate",
                "enemy": enemy.name,
                "location": marshal.location,
                "is_first_step": False,
                "options": ["continue_order", "hold_position", "cancel_order"],
                # FA-N60: the popup renders THIS dict's message on the
                # synchronous route and after /load.
                "message": stalemate_msg,
            }
            return {
                "marshal": marshal.name,
                "command": order.command_type,
                "action": "combat",
                "target": enemy.name,
                "outcome": "stalemate",
                "requires_input": True,
                "pending_interrupt": marshal.pending_interrupt,
                "interrupt_type": "combat_stalemate",
                "message": stalemate_msg,
                "options": ["continue_order", "hold_position", "cancel_order"],
                **carry,
            }

    def _should_auto_attack(self, marshal, enemy, world) -> bool:
        """Combat loop prevention: Don't auto-attack same enemy after failed attempt."""
        order = marshal.strategic_order
        if not order:
            return True

        # After any failed auto-attack (stalemate), stop auto-attacking this enemy
        # Player must explicitly choose to re-engage via the interrupt popup
        if (order.last_combat_enemy == enemy.name and
                order.combat_attempts > 0):
            return False

        if (order.last_combat_enemy == enemy.name and
                order.last_combat_turn is not None and
                world.current_turn - order.last_combat_turn <= 1):
            return False
        return True

    def _get_enemy_occupied_regions(self, nation: str, world,
                                     fog_aware: bool = False,
                                     marshal=None) -> List[str]:
        """Get list of regions with enemies (for cautious pathfinding).

        FOG OF WAR (Session 34B): When fog_aware=True, only includes regions
        where the player has PARTIAL+ visibility confirming enemy presence.
        Cautious marshals can only avoid enemies they know about.
        When fog_aware=False (default), omniscient — used by AI.

        If marshal is provided and fog_aware is not explicitly set by caller,
        fog_aware is derived automatically: True for player marshals, False for AI.
        This prevents callers from forgetting to pass fog_aware.
        """
        return enemy_occupied_regions(world, nation, marshal=marshal,
                                      fog_aware=fog_aware)

    def _get_personality_aware_path(self, marshal, destination, world,
                                     use_weighted: bool = False) -> Optional[List[str]]:
        """
        Shared pathfinding helper — personality determines route strategy.

        - Cautious: Avoids enemy-occupied regions
        - Literal: Direct path (blocked path handled by _handle_blocked_path reroute)
        - Aggressive: Direct path (will fight through blockages)

        FOG OF WAR (Session 34B): Cautious player marshals only avoid
        VISIBLE enemies (PARTIAL+). If an enemy is fogged, the cautious
        marshal doesn't know to avoid it — walking into a trap is a fog moment.
        AI marshals use omniscient pathfinding (fog_aware=False).

        Args:
            use_weighted: If True, use Dijkstra (terrain-aware) instead of BFS.
                          Used by MOVE_TO for attrition-optimized routes.
                          PURSUE stays on BFS (chasing doesn't pick scenic routes).

        Returns path excluding start location, or None if no path exists.
        """
        personality = getattr(marshal, 'personality', 'balanced')
        # FA slice 5: ONE ladder (`plot_route`) — the arm below is the
        # prior inline copy it reproduces byte-for-byte (pinned).
        avoid = None
        if personality == "cautious":
            avoid = self._get_enemy_occupied_regions(
                marshal.nation, world, marshal=marshal)
        road, _ = plot_route(world, marshal, destination,
                             use_weighted=use_weighted, avoid_regions=avoid)
        return road or None
