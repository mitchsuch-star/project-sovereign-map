"""
Strategic Executor for Project Sovereign
Handles strategic order execution: MOVE_TO, PURSUE, HOLD, SUPPORT, cancel, objections.

Extracted from executor.py in R11 (Architecture Refactoring Session 11).
"""
import random
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from backend.ai.generic_targets import is_generic_target
from backend.ai.strategic_parser import unmapped_terrain_noun
from backend.ai.strategic_parser import march_slot_is_empty  # CX3-R2
from backend.ai.strategic_parser import march_verb_stands_alone  # UI6-X72

# CX3-R2 (Score Finish Step 7 slice 8, October 4, 2026): a march with an
# EMPTY destination slot asks where, free, as `move to` does. False = the
# pre-slice generic resolution (the nearest enemy province, priced).
A_BARE_MARCH_ASKS_WHERE = True
# NP-V: who SAYS an interrupt line (see marshal_voice.interrupt_speaker).
from backend.game_logic.marshal_voice import interrupt_speaker
from backend.ai.nation_names import (
    nation_not_a_province_message,
    resolve_typed_nation,
)
from backend.models.world_state import WorldState
from backend.commands.objection_v2 import (
    ConcernLevel, evaluate_strategic_situation, apply_mood_variance,
    get_trust_tier, get_objection_tone, get_insist_penalty,
    calculate_trust_gain, COMPROMISE_TRUST_GAIN,
    concern_to_legacy_severity,
)
from backend.display_names import action_display_name as _action_display_name, get_strategic_display, humanize_entity_name
from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend.game_logic.siege_diorama import with_bombardment_tableau as _with_bombardment_tableau  # BA-2
from backend.commands.strategic import clear_order_bound_interrupt  # NPC-2
from backend.commands.strategic import (  # S14G-2 / S14G-3: the order's terms, said at the order
    aggressive_interrupt_clause as _aggressive_interrupt_clause,
    support_terms_clause as _support_terms_clause,
)
# FA-54: ONE grounding note, shared by the tactical and strategic routes,
# so `move` and `march` can never again disagree about disclosing the
# same substitution.
from backend.commands.movement_executor import destination_grounding_note
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose
from backend.display_names import humanize_entity_name as _shown_name  # NPC-12: an enemy marshal's display name in prose

# FA-N57 (slice 17, Sept 11 2026): the "is in square formation" Berthier
# advisory read the LIVE `square_formation` 1,142 lines AFTER this very
# function had auto-broken the square — production-dead since Session 67
# while its `fortified` sibling one line up was live. The square advisory
# reads the PRE-break state and states the consequence.
# NPC-18 (Score Finish Step 7 slice 5a): "the Emperor" is the sovereign
# as a referent on the support road, and the refusal lists him by his
# title. Flip lever: False restores "Cannot find marshal 'Emperor'".
THE_EMPEROR_IS_A_REFERENT = True
# PC15-13 (Score Finish Step 7 slice 5b): the march road's unknown
# destination is answered with the roads out of the marshal's province
# (the tactical road's answer). Lever down: no `near` (string guesses).
THE_MARCH_ROAD_READS_ITS_ROADS = True

# AAR-31 (CRT-7, Score Mandate Chunk 3 SR-3a part (ii), Sept 26 2026): a
# strategic objection names its order and its object — the builder read
# `move_to` / `pursue` where its arms asked for `move` / `attack`, so a
# cautious marshal's objection to `march to Provence` was "I have concerns
# about this order, Sire" (measured: Marmont, turn 13 of the Creative AAR).
# The rule: the objection names its concern.

# CRT-2 (Score Mandate Chunk 3, SR-3b, September 26, 2026): A HOLD THE GAME
# PLACED IS NO READING. A bare `Ney, hold` holds his own province (Bug #7's
# default), and FA-54's grounding note then claimed a substitution that never
# happened — "Ney will hold Rhineland. (Our maps read Rhineland as the
# province nearest your order, Sire.)" — on every bare hold, measured on the
# pre-slice tree. A note that fires when no name was typed teaches the player
# to skip the one that matters (CQ-29's). The note is kept for a hold that
# NAMED a province (`Soult, hold Mainz` still discloses Maine). The rule:
# the default hold reads no name.

# WO-D11 copy half (SR-6b, Oct 2 2026): a strategic first step that captures
# a province used to report only " Moves to X." — the movement executor's
# capture sentence (and the estate forfeit it names) never reached the line
# the player reads. False = the bare first-step message.
THE_MARCH_REPORTS_ITS_CAPTURE = True

# RS-5 backstop (Score Finish Step 2 reserve, Oct 2 2026): the strategic
# objection was cleared BEFORE the Trust arm re-executed, and the authority
# tracker recorded a "trust" answer — so when the preferred order was
# REFUSED ("No intelligence on Kutuzov's position"), the question was gone,
# "Insist" answered "No objection pending", and the player's original order
# was never issued. A refused Trust now keeps the objection on the desk and
# the tracker unmoved. False = the cleared question, as shipped.
A_REFUSED_TRUST_KEEPS_THE_OBJECTION = True

# NPC-D4 (the same reserve): `attack <marshal>` at range silently became a
# multi-turn PURSUE announced as an attack that happened to move. The
# auto-upgrade now states its own terms at issue time. False = the bare line.
THE_PURSUIT_STATES_ITS_TERMS = True


def objection_already_answered(command) -> bool:
    """SFR-D22 (SF-RR4, October 21, 2026): trusting a strategic objection
    whose preferred order is itself strategic (an aggressive marshal's
    PURSUE) re-entered the command carrying `objection_response:
    "preferred"` — the L2 marker meant "skip re-evaluation", but stage 7 read
    any response as an answer to handle, found no proposal on the nested
    command and declined it: "Ney is spared the order — the Pursue order is
    not issued", an order spent, Ney idle at Rhineland and his +3 trust paid
    twice. The nested command now carries `_objection_answered`, and stage 7
    lets it straight through to its order."""
    return bool((command or {}).get("_objection_answered"))


def _detour_ask_verb(strategic_type: str, parsed) -> str:
    """S14E-X87: the word the detour ask names - the player's own verb for the
    order's type ("march", "hold", "support", "follow" - the SUPPORT that
    stands, AO - or "pursue")."""
    if strategic_type == "SUPPORT":
        return "follow" if (parsed or {}).get("standing_follow") else "support"
    return {"HOLD": "hold", "PURSUE": "pursue"}.get(strategic_type, "march")


def march_detour_ask(ctx, dest: str):
    """S14E-22 (Pre-Deploy S14f part 2, October 25, 2026): a typed PLAYER
    `march to` whose lawful road is a long or foreign-soil detour round a
    direct road the diplomacy shuts asks FIRST, at no cost, on the pursuit
    ask's free channel (`clarification_kind: march_detour_ask`; a typed
    `hold <province>` marches the same road and asks in the same words, with
    "hold" for "march" - S14E-X83 - and a typed `support`, `follow` or
    `pursue` walks the breadth-first road and asks in the same words with its
    own verb - S14E-X87):

        "The direct road to Vienna via Dresden is closed by the truce with
        Austria; the lawful road is 6 provinces, 6 turns, through Prussia and
        Russia — march, or cancel?"

    `march` re-issues the player's own words with `_march_confirmed` (the
    order is issued as it always was — one price, one road); `cancel` spends
    nothing (CR-2's grammar, `clarification`). The same reading
    (`strategic.march_detour_reading`) prints on the march quote's `detour`
    rider. Returns the clarification response, or None.

    Typed player orders only (the command carries the typed line): the AI's
    side, the Staff's army order, a delegation-inferred order, a strategic
    execution, an order answered through an objection (the ask came first)
    and the answered ask itself keep today's road. A standing order's later
    re-plots never come through here (the per-turn processor reads
    `march_road` directly)."""
    pre = _typed_march_preamble(ctx, "_march_confirmed")
    if pre is None:
        return None
    verb, raw = pre
    world, marshal = ctx.world, ctx.marshal
    from backend.commands.strategic import march_detour_reading, march_detour_sentence
    reading = march_detour_reading(world, marshal, dest, ctx.path, ctx.strategic_type)
    if reading is None:
        return None
    ap = int(marshal.strategic_order_ap(order_type=ctx.strategic_type))
    if int(getattr(world, "actions_remaining", 0) or 0) < ap:
        return None
    sentence = march_detour_sentence(dest, reading).rstrip(".")
    # S14G-11 (Pre-Deploy S14h part 1, October 26, 2026): a detour that also
    # crosses guarded ground says so in the SAME question - one question, one
    # answer; "march" confirms both (the flag below), "go round" takes the
    # road round the guarded provinces (see `march_guard_ask`).
    guard_options, guard_tail, guard_flags = _guard_ask_parts(ctx, dest, raw, verb, ap)
    if guard_tail:
        sentence += ". " + guard_tail.rstrip(".")
    question = (f"{verb}, go round or cancel?" if len(guard_options) > 0
                else f"{verb}, or cancel?")
    return {
        "success": True,
        "free_action": True,
        "state": "awaiting_clarification",
        "type": "clarification",
        "clarification_kind": "march_detour_ask",
        "strategic_type": ctx.strategic_type,
        # A command-level question is the chief of staff's (the popup titles
        # from this field: "BERTHIER ASKS:").
        "marshal": "Berthier",
        "message": f"{sentence} — {question}",
        "original_command": raw,
        "interpreted_target": dest,
        "interpretation_reason": "detour",
        "options": [{
            "label": f"{verb.capitalize()} ({_plural(ap, 'action')})",
            "value": "specify",
            "target": dest,
            # The answer re-issues the order as typed; the flag keeps the ask
            # from asking twice.
            "command": raw,
            "aliases": [verb, f"{verb} anyway", f"{verb} on", "go", "send him"],
            "flags": {"_march_confirmed": True, **guard_flags},
        }] + guard_options,
        "action_summary": world.get_action_summary(),
        "game_state": world.get_filtered_game_state_summary(),
    }


def _typed_march_preamble(ctx, confirmed_flag: str):
    """The typed PLAYER order the road asks (S14E-22's detour ask, S14G-11's
    guard ask) are made of - `(verb, raw)`, or None when the order is not one
    of those: not a march, a hold, a support or a pursuit, no typed line, a
    delegation-inferred order, the attack-out-of-reach upgrade (the pursuit
    ask was that road's one question), an answered ask (`confirmed_flag`), a
    strategic or autonomous execution, the Staff's army order, an order
    answered through an objection, or a corps that is not the player's. ONE
    list of exclusions for both asks, so they cannot drift."""
    cmd = ctx.command if isinstance(ctx.command, dict) else {}
    parsed = ctx.parsed_command if isinstance(ctx.parsed_command, dict) else {}
    # A typed `hold <province>` marches first and holds there: the same
    # weighted road, the same detour (the sweep, S14E-X83). A support, a
    # follow and a pursuit walk the breadth-first road - the reading plots the
    # direct road with the order's own finder (S14E-X87).
    if ctx.strategic_type not in ("MOVE_TO", "HOLD", "SUPPORT", "PURSUE"):
        return None
    verb = _detour_ask_verb(ctx.strategic_type, parsed)
    raw = str(parsed.get("raw_input") or cmd.get("raw_input") or "").strip()
    if (not raw or parsed.get("delegation_inferred")
            # The attack-out-of-reach upgrade (`_attack_upgrade`): the pursuit
            # ask (DDB-R1) was that road's one question - never a second.
            or parsed.get("_attack_upgrade")
            or cmd.get(confirmed_flag) or cmd.get("_strategic_execution")
            or cmd.get("_autonomous_execution") or cmd.get("_jealousy_autonomous")
            or cmd.get("_army_order") or cmd.get("objection_response")
            or objection_already_answered(cmd)):
        return None
    if ctx.marshal.nation != getattr(ctx.world, "player_nation", None):
        return None
    return verb, raw


def _guard_round_command(ctx, raw: str) -> str:
    """The answered "go round"'s command: the player's own words (the order
    re-parses exactly as typed - a tail like "then attack Mack" survives) with
    the first gap doubled, so a button click that re-sends the option's
    command verbatim is told apart from "march" (`interpret_clarification_
    answer` matches a flagged option by its command text; two options with one
    text would always resolve to the first). Whitespace is not a token to any
    parser; the gap after the marshal's name is the one the grammar never
    reads."""
    head, comma, rest = raw.partition(",")
    if comma:
        # "Soult, march ..." doubles the gap after the comma; "Soult,march ..."
        # gains the one it lacks - either way a text no other option carries.
        return head + comma + " " + rest
    first, space, rest = raw.partition(" ")
    return (first + space + " " + rest) if space else raw


def _guard_ask_parts(ctx, dest: str, raw: str, verb: str, ap: int):
    """S14G-11: `(options, sentence, flags)` for the guard half of an ask -
    the "go round" option (when a lawful road avoiding every guarded province
    exists), the guarded-ground sentence (`strategic.march_guard_sentence`),
    and the flags an answered ask must carry so it is never asked twice. Three
    empties when the road crosses no guarded ground."""
    from backend.commands.strategic import (
        march_guard_reading, march_guard_round_road, march_guard_sentence)
    reading = march_guard_reading(ctx.world, ctx.marshal, dest, ctx.path, ctx.strategic_type)
    if reading is None:
        return [], "", {}
    flags = {"_guard_confirmed": True}
    around = march_guard_round_road(ctx.world, ctx.marshal, dest, ctx.strategic_type)
    options: List[Dict] = []
    if around is not None:
        road, turns = around
        options.append({
            "label": f"Go round ({_plural(ap, 'action')}, {_plural(len(road), 'province')})",
            "value": "specify",
            "target": f"{dest} (round)",
            "command": _guard_round_command(ctx, raw),
            "aliases": ["go round", "go around", "round", "around", "avoid",
                        "go round it", "the long way"],
            "flags": {"_march_confirmed": True, "_guard_confirmed": True,
                      "_guard_go_round": True},
        })
    return options, march_guard_sentence(reading), flags


def march_guard_ask(ctx, dest: str):
    """S14G-11 (Pre-Deploy S14h part 1, October 26, 2026): a typed PLAYER
    order whose lawful road crosses ground an ACTIVE guard_neutrality design
    guards - Prussia's Armed Neutrality: Hanover, Westphalia, Brunswick, Berlin,
    Brandenburg - asks FIRST, at no cost, on the detour ask's own free channel
    (`clarification_kind: march_guard_ask`, the same popup and the same typed
    grammar), because the Ansbach trap charges -25 with the guard-holder for a
    column standing there and the reply said only "Route: ...":

        "Berlin and Brunswick are Prussia's guarded ground (Armed Neutrality)
        - standing in them costs -25 with Prussia - march, go round or cancel?"

    `march` re-issues the player's own words with `_guard_confirmed` (the order
    is issued as it always was and its reply carries the sentence after the
    route); `go round` re-issues them with `_guard_go_round` (the road is the
    pathfinder's over the board minus the guarded provinces, offered only when
    one exists); `cancel` spends nothing. The reading is the order's own
    (`strategic.march_guard_reading` over `agendas.guarded_provinces_for` - the
    very map the trap reads, Open Borders being no exemption). Typed player
    orders only, the same exclusions as the detour ask (`_typed_march_preamble`);
    a detour that also crosses guarded ground carries the sentence in ITS
    question (`march_detour_ask`) - one question, never two. Returns the
    clarification response, or None."""
    pre = _typed_march_preamble(ctx, "_guard_confirmed")
    if pre is None:
        return None
    verb, raw = pre
    world, marshal = ctx.world, ctx.marshal
    ap = int(marshal.strategic_order_ap(order_type=ctx.strategic_type))
    if int(getattr(world, "actions_remaining", 0) or 0) < ap:
        return None
    options, sentence, flags = _guard_ask_parts(ctx, dest, raw, verb, ap)
    if not sentence:
        return None
    question = f"{verb}, go round or cancel?" if options else f"{verb}, or cancel?"
    return {
        "success": True,
        "free_action": True,
        "state": "awaiting_clarification",
        "type": "clarification",
        "clarification_kind": "march_guard_ask",
        "strategic_type": ctx.strategic_type,
        "marshal": "Berthier",
        "message": f"{sentence.rstrip('.')} — {question}",
        "original_command": raw,
        "interpreted_target": dest,
        "interpretation_reason": "guarded_ground",
        "options": [{
            "label": f"{verb.capitalize()} ({_plural(ap, 'action')})",
            "value": "specify",
            "target": dest,
            "command": raw,
            "aliases": [verb, f"{verb} anyway", f"{verb} on", "go", "send him"],
            "flags": {"_guard_confirmed": True},
        }] + options,
        "action_summary": world.get_action_summary(),
        "game_state": world.get_filtered_game_state_summary(),
    }


def strategic_trust_clause(world, options) -> str:
    """SFR-D22: what TRUSTING him does, in the sentence of the strategic
    objection — the tactical route's "(Trust him and he will … instead.)"
    clause (VP-R1 (d)), which this route never carried: "Give me a battle
    of my own." named no alternative while its Trust arm sent Ney after
    Archduke John. A marshal who proposes nothing has the order not issued,
    and says so."""
    preferred = next((o for o in options or [] if o.get("type") == "preferred"), None)
    if preferred is None:
        return ""
    if str(preferred.get("action") or "").lower() in ("", "cancel"):
        return "(Trust him and the order is not issued.)"
    desc = world.disobedience_system.describe_alternative(preferred, world)
    return f"(Trust him and he will {desc} instead.)" if desc else ""


def _capture_tail(move_result) -> str:
    """The capture sentence(s) a first-step move stamped on its result."""
    if not THE_MARCH_REPORTS_ITS_CAPTURE:
        return ""
    return str((move_result or {}).get("capture_note") or "")


def cancel_trust_change(order, current_turn: int) -> int:
    """The trust a cancelled standing order costs its marshal: −3 once he is
    on the road, nothing on the turn it was given (a first-step cancel).
    ONE rule for `_execute_cancel` and the war table's arrow card (CC-5),
    which says the price before the click."""
    if order is None:
        return 0
    return 0 if int(getattr(order, "started_turn", -1)) == int(current_turn) else -3


def typed_condition(parsed_command):
    """CC-X7: the condition the player TYPED, read off the parse — the ONE
    builder for the order's creation (stage 8) and the Compromise rebuild,
    which used to rebuild the order with the agreed term alone."""
    from backend.models.marshal import StrategicCondition
    cond_dict = (parsed_command or {}).get("strategic_condition")
    if not cond_dict or not isinstance(cond_dict, dict):
        return None
    return StrategicCondition(
        max_turns=cond_dict.get("max_turns"),
        until_marshal_arrives=cond_dict.get("until_marshal_arrives"),
        until_marshal_destroyed=cond_dict.get("until_marshal_destroyed"),
        until_relieved=cond_dict.get("until_relieved", False),
        until_battle_won=cond_dict.get("until_battle_won", False),
        require_all=bool(cond_dict.get("require_all", False)),  # CR-7-9
    )


def merge_agreed_term(condition, compromise_data):
    """CC-X7: a Compromise's agreed term merged with the typed condition,
    WHICHEVER COMES FIRST. An any-of condition takes the agreed timer as
    `max_turns` (the earlier of the two); an all-of one carries it as
    `cap_turns`, which ends the order on its own. A ratio floor keeps the
    higher of two floors (the one that breaks off sooner). With no typed
    condition this is the term alone, exactly as before."""
    import dataclasses
    from backend.models.marshal import StrategicCondition
    turns = (compromise_data or {}).get("max_turns")
    ratio = (compromise_data or {}).get("auto_cancel_below_ratio")
    if not turns and not ratio:
        return condition
    merged = (dataclasses.replace(condition) if condition is not None
              else StrategicCondition())
    if ratio:
        floor = merged.auto_cancel_below_ratio
        merged.auto_cancel_below_ratio = ratio if floor is None else max(floor, ratio)
    if turns:
        if merged.require_all:
            cap = merged.cap_turns
            merged.cap_turns = int(turns) if cap is None else min(int(cap), int(turns))
        else:
            mine = merged.max_turns
            merged.max_turns = int(turns) if mine is None else min(int(mine), int(turns))
    return merged


def order_from_parsed(parsed_command, *, strategic_type, target, target_type,
                      world, path, condition, snapshot=None,
                      objection_resolved=False):
    """CC-X7: the ONE constructor for an order built from a parse — stage 8's
    and the Compromise rebuild's. The rebuild was a twelve-keyword copy that
    dropped every field it was not taught (CR-7-6's arrival object once, AO's
    `standing_follow` until this slice); a field added here reaches both."""
    from backend.models.marshal import StrategicOrder
    parsed = parsed_command or {}
    return StrategicOrder(
        command_type=strategic_type,
        target=target or "generic",
        target_type=target_type,
        started_turn=world.current_turn,
        # CR-5 Phase 4: for a delegation-inferred order the RECORD is the
        # player's verbatim phrase ("Ney, deal with Mack"), not the synthetic
        # reissue the router re-parsed — rider (d) "words become the record"
        # (§6.4). Falls back to raw_input for every explicit order.
        original_command=(parsed.get("delegation_phrase")
                          or parsed.get("raw_input", "")),
        path=path,
        condition=condition,
        target_snapshot_location=snapshot,
        attack_on_arrival=parsed.get("attack_on_arrival", False),
        # CR-7-6: the man the arrival tail named (None for a bare tail).
        arrival_target=parsed.get("arrival_target"),
        # CR-5 Phase 4: tag orders the CR-5 router inferred from a delegation
        # verb so ONLY they get the fortification-aware bad-odds gate.
        delegation_inferred=parsed.get("delegation_inferred", False),
        issued_turn=world.current_turn,
        # AO: "follow <friend>" — the SUPPORT that stands (never lapses on
        # "secure"); read off the strategic parser's own flag.
        standing_follow=bool(parsed.get("standing_follow", False)),
        # CC-4 / D7: what the march does on arrival ("then fortify").
        arrival_verb=(parsed.get("arrival_verb")
                      if strategic_type == "MOVE_TO" else None),
        # CC-4 / D8, then row IC (IC-9): the order's if-thens ("if Mack
        # advances …"), each stamped with the turn it was written (a line is
        # live from the turn after) and unused. The parser settled which lines
        # this man's order of this type takes (`if_thens.settle`).
        if_thens=[{**dict(line), "used": False, "written": int(world.current_turn)}
                  for line in (parsed.get("if_thens") or []) if isinstance(line, dict)],
        objection_resolved=objection_resolved,
    )


def strategic_answer_price(choice: str, quoted: Dict, order_ap: int) -> int:
    """ACH-F3: the actions an answer to a strategic objection costs — the
    price its button quotes (`_build_strategic_options`' `ap_cost`, the
    figure the objection's tail charges: WO-37). Trust is 1 whether or not
    a preferred option is quoted (every trust arm charges 1); an unquoted
    Insist or Compromise is the order's own price."""
    if choice == "trust":
        return int((quoted.get("preferred") or {}).get("ap_cost", 1))
    if choice in ("insist", "compromise", "word"):
        # AU-3a: the Word gives the order as given — the insistence's actions
        key = "compromise" if choice == "compromise" else "proceed"
        return int((quoted.get(key) or {}).get("ap_cost", order_ap))
    return 0


# AU-3a: the strategic order's first step as the order a battle can answer
# (`vindication.order_can_be_judged`) — a pursuit of its marshal, a march on
# its province; HOLD and SUPPORT are not judged (no battle is theirs to lose)
_WORD_JUDGED = {"PURSUE": "pursue", "MOVE_TO": "move"}


def _defiant_verb(action: str) -> str:
    """Slice 17 review round (L2-11): the defiance notice's SECOND clause
    needs an infinitive ("chose to attack") and ACTION_DISPLAY is third
    person ("attacks"). The fallback table yields three verbs; anything
    else still reads through the display map."""
    return {"attack": "attack", "bombardment": "bombard", "fortify": "fortify"}.get(
        str(action or ""), _action_display_name(action))


def a_defiance_names_the_order_in_words() -> bool:
    """BA-6's review (BA6-R6; GRD-31 made a defied PURSUE newly reach it): the
    strategic road's defiance sentence names the order it defied as a verb in
    words ("Davout fortifies instead of pursuing!") - it printed the raw enum
    ("instead of PURSUE", "instead of MOVE TO"). Down (False): the raw name."""
    return True


_ORDER_GERUND = {"MOVE_TO": "marching", "PURSUE": "pursuing", "HOLD": "holding",
                 "SUPPORT": "supporting"}


def _the_order_in_words(order_type: str) -> str:
    if a_defiance_names_the_order_in_words():
        return _ORDER_GERUND.get(str(order_type or ""), "obeying")
    return _action_display_name(order_type)


def order_verb_display(order_or_action: str) -> str:
    """FA-N70 (slice 17): an ORDER enum ("MOVE_TO") reads through the R7
    single source as a lower-case verb ("march"); anything else is an action
    name and reads through `ACTION_DISPLAY`. Two player sentences printed
    the raw enum — `form square`'s "Strategic order (MOVE_TO) cancelled" and
    the defiance notification's "defied your order to MOVE_TO"."""
    from backend.display_names import STRATEGIC_ORDER_DISPLAY
    key = str(order_or_action or "")
    if key in STRATEGIC_ORDER_DISPLAY:
        return get_strategic_display(key).lower()
    return _action_display_name(key)


def foreign_support_refusal(world, marshal, foreigner, verb: str = "support") -> Dict:
    """UI6-X17: the free answer to SUPPORT / follow aimed at a FOREIGN
    commander — his name and side are public (the doctrine), nothing of
    where he stands. At war, the pursuit is his road; at peace (an ally, a
    neutral), "We are not at war with <court>" and no road is taught — the
    pursuit the old line taught is refused at peace."""
    from backend.game_logic.formations import formed_display_name
    shown = humanize_entity_name(foreigner.name)
    court = formed_display_name(world, foreigner.nation)
    actor = humanize_entity_name(marshal.name)
    if world.is_at_war(marshal.nation, foreigner.nation):
        return {
            "success": False,
            "message": (f"{shown} serves {court}, an enemy of ours, Sire — {verb} "
                        f"is for your own marshals."),
            "suggestion": f"To chase him: '{actor}, pursue {shown}'.",
            "variable_action_cost": 0,
        }
    return {
        "success": False,
        "message": (f"We are not at war with {court}, Sire — {shown} serves "
                    f"{court}, and {verb} is for your own marshals."),
        "variable_action_cost": 0,
    }


def _resolve_region_from_phrase(world, phrase: str, actor_nation: str = ""):
    """Best-effort resolve a messy MOVE_TO/HOLD target phrase to a real region.

    F4 (playtest): the parser/LLM occasionally returns an unparsed phrase
    ("On Archduke John At Tyrol" from "march on Archduke John at Tyrol")
    instead of a bare region, which used to leak verbatim into "No path from
    X to <raw>". Prefer an explicit REGION name appearing in the phrase
    (longest wins — 'Ile-de-France' beats 'France'); fall back to a MARSHAL
    named in the phrase -> that marshal's current location. Returns a region
    name or None.
    """
    if not phrase:
        return None
    lowered = phrase.lower()
    best = None
    for region_name in world.regions:
        rl = region_name.lower()
        # UI6-X31 (Session UI-6, November 13, 2026): a province is named as a
        # WORD of the phrase, never as a fragment of another word — "Davout,
        # hold BernardimFreire" read the Portuguese commander's key as
        # "Bern" and marched to Bern, the commander's name read as a
        # destination (and "hold Bernadotte" did the same to our own man).
        if (len(rl) >= 4 and (best is None or len(region_name) > len(best))
                and re.search(r"(?<![a-z])" + re.escape(rl) + r"(?![a-z])", lowered)):
            best = region_name
    if best is not None:
        return best
    # CA8-28: the marshal fallback used to scan EVERY marshal in the world, so
    # "march to <a fogged Ottoman army>" answered with that army's province —
    # a free intel read (R5). Scope it to marshals the ordering nation may
    # legitimately see: its own, and enemies fog already reveals.
    visible = _visible_marshal_names(world, actor_nation)
    for marshal in world.marshals.values():
        name = getattr(marshal, "name", "")
        if (name and name in visible
                and re.search(r"(?<![a-z])" + re.escape(name.lower()) + r"(?![a-z])", lowered)):
            return marshal.location
    return None


def _foreign_commander_named(world, phrase: str, actor_nation: str):
    """UI6-X20: the foreign commander `phrase` IS (his roster key or the name
    the map prints, whole and case-insensitive — never a substring), or None.
    A prisoner, or a name that is also a province, is no commander here."""
    low = str(phrase or "").strip().lower()
    if not low:
        return None
    for m in (getattr(world, "marshals", None) or {}).values():
        if getattr(m, "nation", None) == actor_nation:
            continue
        if low not in (str(m.name).lower(), humanize_entity_name(m.name).lower()):
            continue
        if getattr(m, "captured_by", "") or m.name in (getattr(world, "regions", None) or {}):
            return None
        return m
    return None


def _visible_marshal_names(world, actor_nation: str) -> set:
    """Marshal names `actor_nation` may resolve a destination against (R5).

    VISIBILITY, not war status. The first cut of this guard used
    `get_visible_enemies`, which is war-gated — so an ALLIED marshal the
    player is rendering on his own map at full visibility stopped being a
    legal destination and "Davout, march to join Deroy" degraded from a real
    order to a shrug. Reading the fog directly subsumes `get_visible_enemies`
    (identical PARTIAL line) and admits exactly the set already published in
    the filtered game-state summary, so it reveals nothing new: a PARTIAL
    region puts the marshal's name AND location into that payload already.
    """
    from backend.models.intel import PARTIAL
    names = set()
    for m in world.marshals.values():
        name = getattr(m, "name", "")
        if not name:
            continue
        if getattr(m, "nation", None) == actor_nation:
            names.add(name)
        elif actor_nation:
            intel = world.get_region_intel(getattr(m, "location", ""))
            if intel is not None and intel.visibility_at_least(PARTIAL):
                names.add(name)
    return names


# CODE-2b (October 2026): what the stages of `StrategicExecutor._execute_strategic_command`
# share. Built once at the driver's head, never on the wire. The parameters
# are init fields; every other field is set by the stage that first assigns
# it — `slots` with no default, so a read before any assignment raises as
# the local it replaced did.
_NEXT_STAGE = object()


def each_aggressive_man_objects_in_his_own_voice() -> bool:
    """GRD-17's objection half (ruled November 17, 2026, row MC / session
    BA-6, under the user's "make sure the pecking order and their
    relationships is engaging" and "make decisions yourself"): the four
    aggressive marshals of 1805 each object to sitting still in his own voice
    - the real man's character - where all four said "I would rather attack
    than sit idle." The lines that carry a reading (EXTREME's "We outnumber
    them", STRONG's "we have the advantage") are unchanged. A marshal with no
    voice of his own keeps the old line. Down (False): the one line."""
    return True


# GRD-17: the idle-order objection, in each man's own voice. Ney the bravest
# of the brave, who led from the front; Murat, the cavalryman who could not
# keep still; Lannes, the one marshal who spoke to the Emperor as a friend
# and said what he thought; Massena, the old smuggler who fed on the enemy's
# country and never let an army sit.
IDLE_OBJECTION_VOICES = {
    "Ney": "Dig in, Sire? Give me the drums and the column — I will take them in front.",
    "Murat": "Horses were not bred to stand in a field, Sire. Let me ride at them!",
    "Lannes": "We sit while they gather? Strike now, Sire, or we pay twice for it later.",
    "Massena": "An army that sits, rots. Give me leave to fall on them and feed on their country.",
}


@dataclass(slots=True, repr=False, eq=False)
class StrategicCommandContext:
    parsed_command: Any
    command: Any
    game_state: Any
    world: Any = field(init=False)
    marshal: Any = field(init=False)
    strategic_type: Any = field(init=False)
    target: Any = field(init=False)
    target_type: Any = field(init=False)
    snapshot: Any = field(init=False)
    was_in_square: Any = field(init=False)
    is_generic: Any = field(init=False)
    msg: Any = field(init=False)
    _hold_placed_by_the_game: Any = field(init=False)
    path: Any = field(init=False)
    pursue_sighted_at: Any = field(init=False)
    condition: Any = field(init=False)
    order: Any = field(init=False)
    first_step_msg: Any = field(init=False)
    capture_tail: Any = field(init=False)
    movement_range: Any = field(init=False)
    first_step_attack_result: Any = field(init=False)
    remaining: Any = field(init=False)
    contingency_note: Any = field(init=False)   # CC-4 / D8: stage 8 → stage 10
    # S14E-13: where the corps stood when the first step began (the camp line
    # names a camp province he LEFT; the reply is built after he has moved).
    origin_location: Any = field(init=False)
    # S14E-13's sweep: what the first step costs the corps as it stood
    # (Iron Resolve stacks), read before the step.
    departure_msg: Any = field(init=False)
    # S14G-11: the guarded-ground rider the reply carries after the route
    # (stage 6 → stage 10): the sentence of a march made anyway, or the note
    # of a "go round" - '' when the road crosses no guarded ground.
    guard_rider: Any = field(init=False)


class StrategicExecutor:
    """Strategic order execution: MOVE_TO, PURSUE, HOLD, SUPPORT, cancel, objections.

    Extracted from CommandExecutor (R11 — Session 11).
    Access non-strategic executor methods via self._executor.X
    """

    def __init__(self, parent_executor):
        """Initialize with reference to parent CommandExecutor for shared state access."""
        self._executor = parent_executor

    # ════════════════════════════════════════════════════════════════════
    # CA8-28 — the strategic verbs get the tactical path's fuzzy answers.
    # ════════════════════════════════════════════════════════════════════

    def _suggest_region_for_phrase(self, phrase: str, world, near=None):
        """A last fuzzy pass over an unresolved MOVE_TO/HOLD destination.

        Returns `(corrected_region_name, None)` for a confident typo fix,
        `(None, error_dict)` for a "Did you mean…?" / "Nearby: …" answer, or
        `(None, None)` to leave the caller's existing copy alone.

        TWO GUARDS, both load-bearing:

        1. **Only single tokens.** `_resolve_region_from_phrase` above exists
           for PHRASES ("march on Archduke John at Tyrol", "the Bavarian
           frontier"); a fuzzy matcher aimed at a whole sentence is how the
           PARSE-NEG family got in. A single word that is not a province is a
           misspelling, and misspellings are what fuzzy matching is for.

        2. **`_plausible_name_typo` gates the silent auto-correct.** The
           tactical chokepoint returns `(region, None)` — no error, no prompt —
           for `Pass`→Nassau, `Line`→Berlin, `Guns`→Brunswick, `Rear`→Bearn.
           Accepting that here would give "Ney, hold the pass" a real 2-AP
           standing HOLD on a province 200km away: the exact defect PARSE-NEG
           landed to kill, and the pin that covers it CANNOT see this — it
           calls `CommandParser.parse` and never builds an executor, so the
           parser's target stays "Pass" in both arms and the test passes while
           the order is created. Same for the golden corpus.
        """
        from backend.commands.parser import _plausible_name_typo

        token = (phrase or "").strip()
        if not token or len(token.split()) != 1:
            return (None, None)

        # PC15-13 (Score Finish Step 7 slice 5b): the march road names the
        # roads out of the marshal's province, as the tactical road does —
        # 'Ney, march to Alsace' answered "Nearby: Wales, Andalusia,
        # Balearics" while 'Ney, move to Alsace' named Rhineland's roads.
        region, err = self._executor._fuzzy_match_region(
            token, world, near=near if THE_MARCH_ROAD_READS_ITS_ROADS else None)
        if region is not None:
            name = getattr(region, "name", "")
            return (name, None) if _plausible_name_typo(token, name) else (None, None)
        # A nation was already answered by the caller's own IGR-A3 arm.
        if err and err.get("nation_named"):
            return (None, None)
        # WO-2 (slice 2): the backstop now demotes an implausible
        # auto-correct to a "Did you mean…?" error instead of silently
        # returning the region. On THIS path even that suggestion must not
        # leak — CA8-28's rule is that ordinary English never becomes a
        # province, not even as a guess ("the pass" must not print
        # Nassau's name) — so the DEMOTED class is swallowed exactly as
        # the silent implausible correction was above. Native suggest-band
        # errors keep flowing: "Venetia" → "Did you mean 'Vienna'?" is the
        # same-answer-whatever-the-verb behaviour CA8-28 itself pinned.
        if err and err.get("implausible_correction"):
            return (None, None)
        return (None, err)

    def _closest_marshal_name(self, typed: str, candidates) -> Optional[str]:
        """The nearest name in `candidates` to what the player typed, or None.

        CA8-28's other two messages. `Cannot find 'Mak' to pursue.` offered
        nothing at all and `Cannot find marshal 'Davot' to support.` offered an
        unranked dump of the whole roster — neither is the tactical path's
        "Did you mean…?". Same `_plausible_name_typo` gate as the region arm,
        for the same reason: it must not turn an ordinary English word into a
        confident guess at a person.
        """
        from backend.commands.parser import _plausible_name_typo

        token = (typed or "").strip()
        names = [n for n in candidates if n]
        if not token or not names:
            return None
        # F11 (CA9): the single-TOKEN gate is CA8-28's discipline for the
        # REGION arm — aiming a fuzzy matcher at a sentence is how that
        # family of defects got in. A marshal is different: this map has
        # multi-word display names, so "Archduke Charles" (which is what
        # the player reads on every screen) could never match the key
        # `ArchdukeCharles`, and `pursue` had ZERO tolerance while
        # `attack` was fully tolerant.
        #
        # The discipline survives intact, because `_plausible_name_typo`
        # is the real gate and it already answers correctly:
        # ("Archduke Charles", "ArchdukeCharles") is True at edit distance
        # 1, while the bare surname "Charles" is False. So the relaxation
        # admits the display name and nothing else — a phrase is still
        # bounded to a short one, since a fuzzy match on a sentence is
        # what the token gate existed to prevent.
        if len(token.split()) > 3:
            return None
        result = self._executor.fuzzy_matcher.match_with_context(token, names)
        match = result.get("match") or ""
        if result.get("action") in ("exact", "auto_correct", "suggest") and match:
            return match if _plausible_name_typo(token, match) else None
        return None

    def _generate_mild_concern_message(self, marshal, action: str, order: Dict) -> str:
        """
        Generate flavor text for MILD concerns (turn log display).

        Args:
            marshal: The marshal with the concern
            action: The action being ordered
            order: Full order dict

        Returns:
            Flavor message string
        """
        personality = getattr(marshal, 'personality', 'balanced').lower()

        # Personality-specific mild concern messages
        if personality == 'aggressive':
            if action in ('defend', 'fortify', 'hold', 'wait'):
                return f"{marshal.name} grumbles about defensive orders but complies."
            elif action == 'retreat':
                return f"{marshal.name} bristles at the retreat order but obeys."
            elif action == 'drill':
                return f"{marshal.name} would rather be fighting but begins drill exercises."

        elif personality == 'cautious':
            if action == 'attack':
                return f"{marshal.name} notes the risks but prepares the attack."
            elif action == 'move':
                return f"{marshal.name} expresses caution about the route but proceeds."
            elif action == 'stance_change':
                return f"{marshal.name} hesitates at the aggressive posture but complies."

        # Default mild message
        return f"{marshal.name} hesitates briefly but follows orders."

    def _generate_objection_message(
        self,
        marshal,
        action: str,
        order: Dict,
        concern: 'ConcernLevel',
        tone: str,
        world=None,
    ) -> str:
        """
        Generate objection message for MODERATE+ concerns based on tone.

        Args:
            marshal: The marshal objecting
            action: The action being ordered
            order: Full order dict
            concern: ConcernLevel (MODERATE, STRONG, EXTREME)
            tone: Tone string from trust tier ("defiant", "challenging", "firm", "respectful")

        Returns:
            Objection message string
        """
        personality = getattr(marshal, 'personality', 'balanced').lower()

        # Tone modifiers for message prefix
        tone_prefix = {
            "defiant": f"{marshal.name} refuses outright:",
            "challenging": f"{marshal.name} challenges the order:",
            "firm": f"{marshal.name} firmly objects:",
            "respectful": f"{marshal.name} respectfully raises concerns:",
        }
        prefix = tone_prefix.get(tone, f"{marshal.name} objects:")

        # AAR-31 (CRT-7, Score Mandate Chunk 3 SR-3a part (ii), Sept 26
        # 2026): the strategic road hands this builder its ORDER TYPE
        # lowercased — `move_to`, `pursue` — while every personality arm
        # below asks for `move` and `attack`, so a cautious marshal's
        # objection to `march to Provence` fell to "I have concerns about
        # this order, Sire" with no road, enemy or odds named. The type is
        # read as the verb it is, and the default names the order.
        action = {"move_to": "move", "pursue": "attack"}.get(action, action)

        # Personality + action specific messages
        if personality == 'aggressive':
            if action in ('defend', 'fortify', 'hold', 'wait'):
                if concern == ConcernLevel.EXTREME:
                    return f"{prefix} 'We outnumber them! Let me attack!'"
                elif concern == ConcernLevel.STRONG:
                    return f"{prefix} 'Sire, we have the advantage. Let me strike!'"
                else:
                    own = (IDLE_OBJECTION_VOICES.get(str(getattr(marshal, "name", "")))
                           if each_aggressive_man_objects_in_his_own_voice() else None)
                    return f"{prefix} '{own or 'I would rather attack than sit idle.'}'"
            elif action == 'retreat':
                return f"{prefix} 'Retreat? We can still fight!'"
            elif action == 'support':
                # FA slice 7 review round (R3-14): the SUPPORT objection fell
                # to the generic line for every one of the twelve verbs the
                # slice routed into it.
                return (f"{prefix} 'March to another man's guns, Sire? "
                        f"Give me a battle of my own.'")

        elif personality == 'cautious':
            if action == 'support':
                return (f"{prefix} 'That road runs through enemy country, "
                        f"Sire — I would sooner hold what we have.'")
            if action == 'attack':
                # AAR24-X3 (Chunk 4 reserve): a garrison assault names its
                # price — the assault's own reckoning, a count only at FULL —
                # where the line said "the enemy is too strong" with none.
                from backend.commands.objection_v2 import garrison_objection_quote
                priced = garrison_objection_quote(marshal, order, world)
                if priced:
                    return f"{prefix} '{priced}'"
                if concern == ConcernLevel.EXTREME:
                    return f"{prefix} 'This is suicide! The odds are hopeless!'"
                elif concern == ConcernLevel.STRONG:
                    return f"{prefix} 'Sire, the enemy is too strong. We need reinforcements.'"
                else:
                    return f"{prefix} 'The odds are not in our favor. Perhaps we should reconsider.'"
            elif action == 'move':
                road = self._road_concern(marshal, order)
                return (f"{prefix} 'That road{road} runs through enemy "
                        f"country, Sire. It is dangerous.'")

        # Default objection message
        # AAR-31: name the order and its object, whatever the pairing —
        # a reasonless objection is the one thing this line must not be.
        target = str((order or {}).get("target") or "").strip()
        shown_target = humanize_entity_name(target) if target else ""
        verb = {
            "move": "a march", "attack": "an attack", "hold": "a hold",
            "support": "a support march", "retreat": "a retreat",
            "scout": "a reconnaissance", "defend": "a defence",
            "fortify": "the works", "drill": "the drill", "wait": "a wait",
        }.get(action, action.replace("_", " ") or "this order")
        object_clause = ""
        if shown_target and shown_target.lower() not in ("generic", "none"):
            object_clause = (f" on {shown_target}" if action == "attack"
                             else f" to {shown_target}" if action in ("move", "support")
                             else f" at {shown_target}")
        if personality == 'cautious':
            return (f"{prefix} '{verb.capitalize()}{object_clause}, Sire? "
                    f"The odds and the ground are against it — I would "
                    f"sooner hold what we have.'")
        if personality == 'aggressive':
            return (f"{prefix} '{verb.capitalize()}{object_clause}, Sire? "
                    f"There is no battle in it. Give me the enemy.'")
        return (f"{prefix} '{verb.capitalize()}{object_clause}, Sire — I "
                f"have my doubts about that order, and I say so plainly.'")

    def _road_concern(self, marshal, order: Dict) -> str:
        """AAR-31: " to <destination>" for a march objection, so the road is
        named — never the enemy behind the fog (the objection is the
        marshal's judgement of a route, not intelligence)."""
        target = str((order or {}).get("target") or "").strip()
        if not target or target.lower() in ("generic", "none"):
            return ""
        return f" to {humanize_entity_name(target)}"

    def _resolve_generic_target(self, marshal, strategic_type: str, target: str,
                                world, parsed_command: dict) -> dict:
        """
        Resolve a generic/vague target for any strategic command type.

        Returns:
            {"resolved": True, "target": str, "target_type": str} on success,
            {"needs_clarification": True, "response": dict} for literal marshals,
            {"resolved": False} if no resolution possible.
        """
        is_literal = getattr(marshal, 'personality', '') == 'literal'

        # ── PURSUE: nearest enemy marshal ────────────────────────────
        if strategic_type == "PURSUE":
            # R5: Fog-filtered for player, omniscient for AI
            if marshal.nation == world.player_nation:
                enemies = world.get_visible_enemies(marshal.nation)
            else:
                enemies = world.get_enemies_of_nation(marshal.nation)
            enemies = [e for e in enemies if e.strength > 0]
            nearest, alternatives = self._find_nearest_enemy(marshal, enemies, world)

            if not nearest:
                # WS-R2: a foe in sight that no road reaches is not "no foe in sight".
                return {"resolved": False, "cut_off": sorted(e.name for e in enemies)}

            if is_literal:
                return self._build_clarification(
                    marshal, strategic_type, nearest.name, "nearest enemy",
                    [e.name for e in enemies if e.name != nearest.name][:2],
                    world, f"You wish me to pursue {nearest.name}, Sire?"
                )
            return {"resolved": True, "target": nearest.name, "target_type": "marshal"}

        # ── SUPPORT: most threatened ally ────────────────────────────
        if strategic_type == "SUPPORT":
            allies = [m for m in world.marshals.values()
                      if m.nation == marshal.nation
                      and m.name != marshal.name
                      and m.strength > 0
                      and not getattr(m, 'administrative', False)]

            if not allies:
                return {"resolved": False}

            def threat_level(ally):
                threats = len(world.get_enemies_in_region(ally.location, ally.nation))
                region = world.get_region(ally.location)
                if region:
                    for adj in region.adjacent_regions:
                        threats += len(world.get_enemies_in_region(adj, ally.nation))
                return threats

            most_threatened = max(allies, key=threat_level)
            alt_names = [a.name for a in allies if a.name != most_threatened.name][:2]

            if is_literal:
                return self._build_clarification(
                    marshal, strategic_type, most_threatened.name, "most threatened ally",
                    alt_names, world,
                    f"You wish me to support {most_threatened.name}, Sire?"
                )
            return {"resolved": True, "target": most_threatened.name, "target_type": "marshal"}

        # ── MOVE_TO: nearest enemy region ────────────────────────────
        if strategic_type == "MOVE_TO":
            # R5: Fog-filtered for player, omniscient for AI
            if marshal.nation == world.player_nation:
                enemies = world.get_visible_enemies(marshal.nation)
            else:
                enemies = world.get_enemies_of_nation(marshal.nation)
            enemies = [e for e in enemies if e.strength > 0]
            nearest, _ = self._find_nearest_enemy(marshal, enemies, world)

            if not nearest:
                # WS-R2: a foe in sight that no road reaches is not "no foe in sight".
                return {"resolved": False, "cut_off": sorted(e.name for e in enemies)}

            target_region = nearest.location
            alt_regions = list(set(
                e.location for e in enemies if e.location != target_region
            ))[:2]

            if is_literal:
                return self._build_clarification(
                    marshal, strategic_type, target_region, "nearest enemy position",
                    alt_regions, world,
                    f"You wish me to march to {target_region}, Sire?"
                )
            return {"resolved": True, "target": target_region, "target_type": "region"}

        # ── HOLD: current location (already handled elsewhere, but be safe)
        if strategic_type == "HOLD":
            return {"resolved": True, "target": marshal.location, "target_type": "region"}

        return {"resolved": False}

    def _find_nearest_enemy(self, marshal, enemies, world):
        """Find nearest enemy by path distance. Returns (nearest_marshal, all_enemies)."""
        nearest = None
        nearest_dist = 999
        for e in enemies:
            p = world.find_path(marshal.location, e.location)
            if p and len(p) - 1 < nearest_dist:
                nearest = e
                nearest_dist = len(p) - 1
        return nearest, enemies

    def _build_clarification(self, marshal, strategic_type: str, interpreted: str,
                             reason: str, alternatives: list, world, message: str) -> dict:
        """Build a clarification response for literal marshals."""
        # CR-2: options carry the full reissue command so the popup and
        # typed answers resolve identically
        from backend.commands.clarification import strategic_reissue_command

        options = [{
            "label": f"Yes, {interpreted}",
            "value": "confirm",
            "target": interpreted,
            "command": strategic_reissue_command(
                marshal.name, strategic_type, interpreted),
        }]
        for alt in alternatives:
            options.append({
                "label": f"No, {alt}",
                "value": "specify",
                "target": alt,
                "command": strategic_reissue_command(
                    marshal.name, strategic_type, alt),
            })
        options.append({"label": "Cancel", "value": "cancel"})

        return {
            "needs_clarification": True,
            "response": {
                "success": True,
                "free_action": True,
                "state": "awaiting_clarification",
                "type": "clarification",
                "strategic_type": strategic_type,
                "marshal": marshal.name,
                "message": message,
                "interpreted_target": interpreted,
                "interpretation_reason": reason,
                "alternatives": alternatives,
                "options": options,
                "action_summary": world.get_action_summary(),
                "game_state": world.get_filtered_game_state_summary()
            }
        }

    # ════════════════════════════════════════════════════════════════════════
    # STRATEGIC COMMAND HANDLER (Phase 5.2)
    # Creates StrategicOrder on marshal & executes first step immediately.
    # ════════════════════════════════════════════════════════════════════════

    # FA-S17-9 (slice 17, Phase 4, September 12 2026) flip lever: the PURSUE
    # acceptance line quotes the sighting the road was plotted from. False =
    # the prior line, re-resolved after the first step (and reading
    # "(at unknown)" whenever that step lost the quarry).
    PURSUIT_QUOTES_THE_SIGHTING = True

    def _pursue_known_location(self, world, marshal, enemy):
        """Thin delegate to the single source in `strategic.py`.

        Review round, August 16 2026: the first cut of NPC-5 defined this
        rule HERE, on the executor, and fixed one of five
        destination-resolution sites. The other four live in the per-turn
        processor — the hotter path — and kept reading the quarry's true
        location, so a player's pursuit was still re-plotted through
        provinces his intel called `unknown`. The rule moved to the module
        that owns the order lifecycle; this stays only so the existing call
        sites and pins keep one name.
        """
        from backend.commands.strategic import pursue_known_location
        return pursue_known_location(world, marshal, enemy)

    def _execute_strategic_command(self, parsed_command: Dict, command: Dict, game_state: Dict) -> Optional[Dict]:
        """
        Handle a strategic command: create StrategicOrder and execute first step.

        Returns result dict if handled, None to fall through to tactical routing.

        CODE-2b (October 2026): a driver of named stages behind one
        `StrategicCommandContext`. A stage returns `_NEXT_STAGE` to continue or the
        result to stop; nothing on the context reaches the wire.

         1. `_strategic_open` — The world and the marshal found; the broken and
            the routed refuse (7A-1, FA-9); the state speaks first (CRT-9); an
            identical order already carried is a no-op (F10).
         2. `_strategic_square_and_engagement` — The square's state noted (it
            breaks at stage 7, CC-X8); guns cannot chase; no order while
            engaged; a marshal never targets himself.
         3. `_strategic_generic_target` — A bare march asks where (CX3-R2); a
            generic target resolved.
         4. `_strategic_validate_target` — SUPPORT names a friendly marshal;
            PURSUE an enemy one, at war and sighted.
         5. `_strategic_hold` — HOLD defaults to where he stands (CRT-2
            remembers the game placed it); a redundant HOLD refused.
         6. `_strategic_path` — The road for MOVE_TO, PURSUE, SUPPORT and HOLD,
            from where our scouts saw the quarry (FA-S17-9).
         7. `_strategic_objection` — The square breaks (CC-X8: only once every
            refusal has passed); the V2a objection check, before any order
            exists.
         8. `_strategic_create_order` — The condition, the `StrategicOrder`,
            the old order cancelled, the event logged.
         9. `_strategic_first_step` — The first step at once: PURSUE in the
            same province, the march's first leg, SUPPORT already beside its
            friend.
        10. `_strategic_response` — The reply's road, the grounding note
            (FA-54), the MOVE_TO lines.
        11. `_strategic_cost_and_reply` — The condition echoed (CR-7-4), the
            order priced (SR-2e), the acknowledgement, the reply.
        """
        ctx = StrategicCommandContext(
            parsed_command=parsed_command,
            command=command,
            game_state=game_state,
        )
        for stage in (
                self._strategic_open,
                self._strategic_square_and_engagement,
                self._strategic_generic_target,
                self._strategic_validate_target,
                self._strategic_hold,
                self._strategic_path,
                self._strategic_objection,
                self._strategic_create_order,
                self._strategic_first_step,
                self._strategic_response,
        ):
            result = stage(ctx)
            if result is not _NEXT_STAGE:
                return result
        return self._strategic_cost_and_reply(ctx)

    def _strategic_open(self, ctx: StrategicCommandContext):
        """Stage 1 of `_execute_strategic_command`: The world and the marshal
        found; the broken and the routed refuse (7A-1, FA-9); the state speaks
        first (CRT-9); an identical order already carried is a no-op (F10)."""
        from backend.models.marshal import StrategicOrder, StrategicCondition

        ctx.world: WorldState = ctx.game_state.get("world")
        if not ctx.world:
            return None

        marshal_name = ctx.command.get("marshal")
        if not marshal_name:
            return None

        ctx.marshal = ctx.world.get_marshal(marshal_name)
        if not ctx.marshal:
            return None

        # [7A-1] Broken/retreating marshals cannot accept strategic orders.
        # FA-9, slice 17 review round (L1-2): the WHOLE recovery window —
        # on the rout turn itself (`retreating` set, the stage not yet
        # ticked) a PURSUE was accepted and its first step attacked and
        # annexed under strategic execution, while `attack` was refused.
        if (ctx.marshal.in_retreat_recovery()):
            turns_left = max(1, int(getattr(ctx.marshal, 'retreat_recovery', 0) or 0))
            return {
                "success": False,
                "message": f"{ctx.marshal.name} is recovering from retreat ({_plural(int(turns_left), 'turn')} remaining) and cannot accept strategic orders."
            }
        # RS-4 / CQ-28 — CRT-9 (Oct 3, 2026): the standing-order road reads
        # the state probe's fortified and drill-locked arms for the PLAYER's
        # own orders (the AI's rungs unfortify before they march — P0 — and
        # never drill a corps they then order; scoped to keep the ambient
        # series untouched and recorded as such). HOLD is exempt: a
        # fortified corps may be told to hold where it stands.
        from backend.commands.strategic import THE_STATE_SPEAKS_FIRST as _speaks
        if (_speaks and ctx.marshal.nation == getattr(ctx.world, "player_nation", None)
                and str(ctx.parsed_command.get("strategic_type") or "").upper() not in ("HOLD", "SUPPORT")):
            if getattr(ctx.marshal, 'fortified', False):
                from backend.display_names import humanize_entity_name as _hn
                # CF-4: the remedy on the ↳ slot; the march re-offered once
                # it is sent.
                from backend.commands import remedy as _remedy
                return _remedy.stamp({
                    "success": False,
                    "message": (f"{_hn(ctx.marshal.name)} is fortified at {ctx.marshal.location} "
                                f"and cannot march from his works — '{_hn(ctx.marshal.name)}, "
                                f"unfortify' first. Nothing spent."),
                }, ctx.marshal.name, "unfortify")
            if getattr(ctx.marshal, 'drilling_locked', False) or getattr(ctx.marshal, 'drilling', False):
                from backend.display_names import humanize_entity_name as _hn
                return {
                    "success": False,
                    "message": (f"{_hn(ctx.marshal.name)} is locked in drill exercises this "
                                f"turn and cannot receive a standing order. Nothing spent."),
                }
        if getattr(ctx.marshal, 'broken', False):
            return {
                "success": False,
                "message": f"{ctx.marshal.name}'s army is broken and cannot accept strategic orders. Rally them first."
            }

        ctx.strategic_type = ctx.parsed_command.get("strategic_type")
        ctx.target = ctx.command.get("target")
        ctx.target_type = ctx.command.get("target_type", "region")
        ctx.snapshot = ctx.parsed_command.get("target_snapshot_location")

        # F10: re-issuing an IDENTICAL standing order should not re-charge AP or
        # log a duplicate event — the marshal is already carrying it out. Detect a
        # matching active order (same type + target, no new condition) and no-op.
        existing_order = getattr(ctx.marshal, 'strategic_order', None)
        has_new_condition = bool(
            ctx.parsed_command.get("strategic_condition")
            or ctx.parsed_command.get("condition")
            or ctx.command.get("strategic_condition"))
        from backend.commands.strategic import order_arrival_matches
        if (existing_order is not None and not has_new_condition
                and not getattr(existing_order, 'condition', None)
                and getattr(existing_order, 'command_type', None) == ctx.strategic_type
                and str(getattr(existing_order, 'target', '') or '').lower()
                == str(ctx.target or '').lower()
                # CC-X20: and what it does on arrival (the attack, the verb).
                and order_arrival_matches(existing_order, ctx.parsed_command)):
            return {
                "success": True,
                "message": f"{ctx.marshal.name} is already carrying out that order. No change.",
                "variable_action_cost": 0,
            }
        return _NEXT_STAGE

    def _strategic_square_and_engagement(self, ctx: StrategicCommandContext):
        """Stage 2 of `_execute_strategic_command`: The square's state noted
        (it breaks at stage 7, CC-X8); guns cannot chase; no order while
        engaged; a marshal never targets himself."""
        # Auto-break square formation (Session 67: "any strategic command breaks square")
        # FA-N57: remember the PRE-break state — the SUPPORT advisory below
        # reads it, because after the break the live attribute is always False.
        # CC-X8 (row CC, CC-2): the break itself waits for stage 7 — every
        # refusal from here to the road (engaged, the target, the hold, no
        # road) used to leave a squared corps OUT of square for an order the
        # game then refused. Stages 3-6 read no square state.
        ctx.was_in_square = bool(getattr(ctx.marshal, 'square_formation', False))

        print(f"[STRATEGIC] Creating {ctx.strategic_type} order for {ctx.marshal.name} -> {ctx.target}")

        # ── Artillery PURSUE block: guns can't chase ──
        if ctx.strategic_type == "PURSUE" and getattr(ctx.marshal, 'artillery', False):
            return {
                "success": False,
                "message": f"{ctx.marshal.name}'s artillery cannot pursue. Guns must be repositioned manually — try 'move to' instead."
            }

        # ── Engagement check: cannot issue strategic orders while engaged ──
        # Exceptions:
        #   - PURSUE targeting an enemy in THIS region (or generic, which resolves to one here)
        #   - HOLD current region: defending where you stand is always valid
        enemies_here = ctx.world.get_enemies_in_region(ctx.marshal.location, ctx.marshal.nation)
        if enemies_here:
            holding_here = (
                ctx.strategic_type == "HOLD" and
                (not ctx.target or ctx.target == "generic" or ctx.target == ctx.marshal.location)
            )
            pursuing_local = (
                ctx.strategic_type == "PURSUE" and (
                    not ctx.target or ctx.target == "generic" or
                    any(e.name.lower() == ctx.target.lower() for e in enemies_here)
                )
            )
            # DDB-20 (Pre-Deploy S13b part 2): SUPPORT of a marshal on this
            # same field is exempt — the muster advises it ("order him to
            # support"), and the gate refused it outright.
            _ally = (ctx.world.get_marshal(ctx.target)
                     if ctx.strategic_type == "SUPPORT" and ctx.target else None)
            supporting_local = (
                _ally is not None and _ally.nation == ctx.marshal.nation
                and _ally.location == ctx.marshal.location)
            if not holding_here and not pursuing_local and not supporting_local:
                # S5-2: humanize marshal keys so player copy never shows a raw
                # camelCase name; the spaced form still resolves on re-issue
                # (CR-5 _resolve_target handles spaced names).
                enemy_names = [e.name for e in enemies_here]
                enemy_display = [humanize_entity_name(n) for n in enemy_names]
                m_display = humanize_entity_name(ctx.marshal.name)
                from backend.commands.movement_executor import attack_preview_hint_for
                return {
                    "success": False,
                    "message": f"{m_display} is engaged with {', '.join(enemy_display)} and cannot begin a strategic march. Deal with the engagement first.",
                    "engaged_with": enemy_names,
                    # S14E-X144: the quoted attack is taught with its free preview.
                    "suggestion": (f"Try: '{m_display}, attack {enemy_display[0]}' or "
                                   f"'{m_display}, retreat'. "
                                   + attack_preview_hint_for(m_display, enemy_display[0]))
                }

        # ── Self-targeting validation ────────────────────────────────
        if ctx.target and ctx.target.lower() == ctx.marshal.name.lower():
            return {
                "success": False,
                "message": f"{ctx.marshal.name} cannot target themselves!"
            }
        return _NEXT_STAGE

    def _strategic_generic_target(self, ctx: StrategicCommandContext):
        """Stage 3 of `_execute_strategic_command`: A bare march asks where
        (CX3-R2); a generic target resolved."""
        # ── Resolve generic/vague targets for ALL strategic types ────
        # The sentinel set is shared with the parser seam (backend/ai/
        # generic_targets.py) so the tactical and strategic paths cannot
        # disagree about what "no specific target" means — they did, and the
        # tactical side rejected the very value the prompt tells the model to
        # produce.
        ctx.is_generic = is_generic_target(ctx.target) or ctx.target_type == "generic"
        # CX3-R2: "Ney, march to" named no destination — ask, free (the
        # player's own order only; an AI rung always names its province).
        if (A_BARE_MARCH_ASKS_WHERE and ctx.is_generic and ctx.strategic_type == "MOVE_TO"
                and ctx.marshal.nation == getattr(ctx.world, "player_nation", None)
                and not ctx.command.get("_strategic_execution")
                and (march_slot_is_empty(ctx.parsed_command.get("raw_input"))
                     or march_verb_stands_alone(ctx.parsed_command.get("raw_input")))):
            from backend.commands.clarification import (
                build_move_destination_clarification)
            ask = build_move_destination_clarification(
                ctx.world, ctx.marshal, str(ctx.parsed_command.get("raw_input") or ""),
                verb="march to", strategic_type="MOVE_TO")
            if ask is not None:
                return ask
            return {"success": False, "free_action": True,
                    "message": (f"Where shall {ctx.marshal.name} march, Sire? He stands at "
                                f"{humanize_entity_name(ctx.marshal.location)}. Name a destination.")}
        if ctx.is_generic:
            resolution = self._resolve_generic_target(
                ctx.marshal, ctx.strategic_type, ctx.target, ctx.world, ctx.parsed_command
            )
            if resolution.get("needs_clarification"):
                return resolution["response"]
            if resolution.get("resolved"):
                ctx.target = resolution["target"]
                ctx.target_type = resolution["target_type"]
                print(f"[STRATEGIC] Generic resolved -> {ctx.target} ({ctx.target_type})")
            elif (ctx.strategic_type in ("MOVE_TO", "PURSUE")
                    and ctx.marshal.nation == getattr(ctx.world, "player_nation", None)
                    and not ctx.command.get("_strategic_execution")):
                # UI6-X63: no foe in sight to resolve a bare march or pursuit to —
                # "Ney, march" spent 2 AP on "Ney begins march to None". Ask, free,
                # naming no man (the fog: nothing of anyone out of sight).
                where = humanize_entity_name(ctx.marshal.location)
                # WS-R2 (row FR, Session FR-2 — the weak-spot readers' find 2):
                # the finder answered none for "no foe in sight" and for "no road
                # reaches the foes in sight" alike. The second — a map whose
                # provinces do not all connect (a mod's island; the shipped map
                # connects every province) — now says so, naming the foes the
                # player sees (fog-true: they are in sight).
                cut_off = [humanize_entity_name(n) for n in (resolution.get("cut_off") or [])]
                if cut_off:
                    foes = " or ".join(cut_off[:2])
                    text = (f"No road reaches {foes} from {where}, Sire — name a destination "
                            f"{ctx.marshal.name} can march to.")
                elif ctx.strategic_type == "MOVE_TO":
                    text = (f"Where shall {ctx.marshal.name} march, Sire? No foe is in sight to "
                            f"march on - name a destination. He stands at {where}.")
                else:
                    text = (f"Whom shall {ctx.marshal.name} pursue, Sire? No foe is in sight - "
                            f"name the one to pursue. He stands at {where}.")
                return {"success": False, "free_action": True, "variable_action_cost": 0,
                        "message": text}
        return _NEXT_STAGE

    def _strategic_validate_target(self, ctx: StrategicCommandContext):
        """Stage 4 of `_execute_strategic_command`: SUPPORT names a friendly
        marshal; PURSUE an enemy one, at war and sighted."""
        # ── Validate target ───────────────────────────────────────────
        # SUPPORT must target a friendly marshal, not a region
        if ctx.strategic_type == "SUPPORT":
            # Self-SUPPORT guard (Phase 7 audit finding)
            if ctx.target and ctx.target.lower() == ctx.marshal.name.lower():
                return {
                    "success": False,
                    "message": f"Berthier pauses. 'Sire, {ctx.marshal.name} cannot be ordered to support himself. SUPPORT coordinates with a different marshal.'",
                    "suggestion": "Available French marshals: " + ", ".join(
                        m.name for m in ctx.world.marshals.values()
                        if m.nation == ctx.marshal.nation and m.name != ctx.marshal.name
                    )
                }
            # NPC-18 (Score Finish Step 7 slice 5a): "the Emperor" is the
            # sovereign as a REFERENT too — `Ney, support the Emperor` answered
            # "Cannot find marshal 'Emperor'" while `support Napoleon` worked.
            if THE_EMPEROR_IS_A_REFERENT and ctx.target:
                _word = ctx.target.strip().lower()
                if _word.startswith("the "):
                    _word = _word[4:]
                if _word in ("emperor", "his majesty"):
                    _sov = next((m.name for m in ctx.world.marshals.values()
                                 if m.nation == ctx.marshal.nation
                                 and getattr(m, "is_sovereign", False)
                                 and not getattr(m, "captured_by", "")), None)
                    if _sov:
                        ctx.target = _sov
            ally = ctx.world.get_marshal(ctx.target)
            if not ally:
                # Check if it's a region name (Bug #4)
                region = ctx.world.get_region(ctx.target) if ctx.target else None
                if region:
                    return {
                        "success": False,
                        "message": f"{ctx.target} is a region, not a marshal. SUPPORT targets a friendly marshal.",
                        "suggestion": f"Try: '{ctx.marshal.name}, support Davout' — SUPPORT targets a friendly marshal, not a region."
                    }
                roster = [m.name for m in ctx.world.marshals.values()
                          if m.nation == ctx.marshal.nation and m.name != ctx.marshal.name]
                # CA8-28: rank it. An unranked roster dump is not the tactical
                # path's "Did you mean…?", and "support Davot" is a typo, not a
                # request for the army list.
                near = self._closest_marshal_name(ctx.target, roster)
                ctx.msg = f"Cannot find marshal '{ctx.target}' to support."
                if near:
                    ctx.msg += f" Did you mean '{near}'?"
                # NPC-18: the sovereign is listed by his title, not as a marshal.
                _listed = [("the Emperor" if THE_EMPEROR_IS_A_REFERENT and getattr(
                    ctx.world.get_marshal(n), "is_sovereign", False) else n) for n in roster]
                return {
                    "success": False,
                    "message": ctx.msg,
                    "suggestion": "Available French marshals: " + ", ".join(_listed),
                    "variable_action_cost": 0,
                }
            if ally.nation != ctx.marshal.nation:
                # UI6-X17 (Session UI-6, November 13, 2026): say what is true.
                # "support Hohenlohe" answered "Hohenlohe is an enemy! Use
                # PURSUE instead" with France at PEACE with Prussia (and the
                # pursuit it taught is refused at peace). A foreign commander,
                # at peace or at war, is no friend to support.
                return foreign_support_refusal(
                    ctx.world, ctx.marshal, ally,
                    "follow" if ctx.parsed_command.get("standing_follow") else "support")
            # FA slice 7 review round (R2-5): "Davout, support Ney" with Ney
            # in Austrian hands created a SUPPORT order marching toward the
            # captor's capital, 2 AP.
            if getattr(ally, "captured_by", "") or ally.strength <= 0:
                from backend.game_logic.formations import formed_display_name
                _captor = getattr(ally, "captured_by", "")
                _why = (f"is a prisoner of {formed_display_name(ctx.world, _captor)}"
                        if _captor else "has no corps in the field")
                return {
                    "success": False,
                    "message": (f"{marshal_title(ctx.world, ally.name, start=True)} {_why}, Sire — there is no "
                                f"one to support until his release."),
                    "variable_action_cost": 0,
                }
            ctx.target_type = "marshal"

        # PURSUE must target an enemy marshal
        if ctx.strategic_type == "PURSUE":
            enemy = ctx.world.get_marshal(ctx.target)
            if not enemy and ctx.target:
                # CA9-F11 (review round): the first cut relaxed
                # `_closest_marshal_name`'s phrase gate — but that helper
                # only ever fed a "Did you mean…?" SUGGESTION, so
                # `pursue Archduke Charles` (the name printed on every
                # screen) still created no order at all, while `attack`
                # accepted it. The row was recorded as closed and was not.
                #
                # Scoped to an EXACT DISPLAY-NAME match, deliberately —
                # not to fuzzy correction. CA8-28 ruled that the strategic
                # arms SUGGEST rather than auto-correct a typo, and that
                # the suggestion is fog-scoped because a ranked guess at a
                # hidden army is free intelligence. Neither is crossed
                # here: "Archduke Charles" is not a typo, it is the name
                # the game prints on every screen, and the player supplied
                # it, so resolving it reveals nothing they did not type.
                # `pursue Macck` still gets the fog-limited suggestion.
                _typed = str(ctx.target).strip().lower()
                for _m in ctx.world.marshals.values():
                    if _m.nation == ctx.marshal.nation:
                        continue
                    if humanize_entity_name(_m.name).lower() == _typed:
                        print(f"[STRATEGIC] PURSUE '{ctx.target}' -> "
                              f"'{_m.name}' (display name)")
                        ctx.target = _m.name
                        enemy = _m
                        break
            # UI6-X71: a word two commanders share ("pursue the Archduke") is its
            # ONE bearer in sight, as the attack road reads it (UI6-X61); none in
            # sight, or several, keeps the free refusal below. The player's own
            # order only; fog-honest (`unique_bearer_in_sight` counts men in sight).
            if (not enemy and ctx.target
                    and ctx.marshal.nation == getattr(ctx.world, "player_nation", None)
                    and not ctx.command.get("_strategic_execution")):
                from backend.commands.combat_executor import (
                    shared_name_word_in, unique_bearer_in_sight)
                _word = re.sub(r"^the\s+", "", str(ctx.target).strip(), flags=re.IGNORECASE)
                # a word two commanders SHARE only - a unique surname ("pursue
                # Charles") stays CA8-28's exact refusal
                _word = (shared_name_word_in(_word, ctx.world, ctx.marshal)
                         if _word and len(_word.split()) == 1 else "")
                _bearer = unique_bearer_in_sight(ctx.world, ctx.marshal, _word) if _word else None
                if _bearer is not None:
                    print(f"[STRATEGIC] PURSUE '{ctx.target}' -> '{_bearer.name}' (the one in sight)")
                    ctx.target = _bearer.name
                    enemy = _bearer
            # FA slice 7 (NPC-19): `Ney, pursue Mack` accepted a 2-AP chase of
            # a man in our own cells — the named arm read no captivity.
            from backend.commands import prisoners as _prisoners
            if (enemy is not None and getattr(enemy, "captured_by", "")):
                return _prisoners.prisoner_refusal(ctx.world, enemy, ctx.marshal.nation)
            if not enemy:
                # Check if it's a region
                region = ctx.world.get_region(ctx.target) if ctx.target else None
                if region:
                    # PURSUE a region doesn't make sense — convert to MOVE_TO
                    print(f"[STRATEGIC] PURSUE region '{ctx.target}' -> converting to MOVE_TO")
                    ctx.strategic_type = "MOVE_TO"
                    ctx.target_type = "region"
                else:
                    # CA8-28: the barest of the three — no suggestion at all.
                    # Suggest only from enemies fog already reveals (R5); a
                    # ranked guess at a hidden army is free intelligence.
                    visible = [getattr(e, "name", "") for e in
                               ctx.world.get_visible_enemies(ctx.marshal.nation)]
                    near = self._closest_marshal_name(ctx.target, visible)
                    ctx.msg = f"Cannot find '{ctx.target}' to pursue."
                    if near:
                        ctx.msg += f" Did you mean '{near}'?"
                    return {
                        "success": False,
                        "message": ctx.msg,
                        "variable_action_cost": 0,
                    }
            else:
                # PT-5 FIX: Check war status BEFORE order creation to prevent AP waste
                if not ctx.world.is_at_war(ctx.marshal.nation, enemy.nation):
                    diplo_state = ctx.world.get_diplomatic_state(ctx.marshal.nation, enemy.nation)
                    if diplo_state == "ARMISTICE":
                        diplo_key = ctx.world._make_diplo_key(ctx.marshal.nation, enemy.nation)
                        # SRX-16 (the session exit of September 28, 2026),
                        # found in passing: the attack road's truce refusal
                        # was moved onto the truce's own clock by SR-3a
                        # (ii)'s CRT-7 rider (`ARMISTICE_DURATION -
                        # armistice_turns`, the rule the truce expires by);
                        # this pursue-road sibling still read the
                        # war-entry floor in `armistice_cooldowns`. It reads
                        # the same clock now, and prints the names.
                        from backend.display_names import display_nation
                        from backend.game_logic.diplomacy import ARMISTICE_DURATION
                        elapsed = int((getattr(ctx.world, "armistice_turns", {}) or {})
                                      .get(diplo_key, 0) or 0)
                        turns_left = int(max(0, ARMISTICE_DURATION - elapsed))
                        unit = "turn" if turns_left == 1 else "turns"
                        return {
                            "success": False,
                            "message": (f"Cannot pursue {humanize_entity_name(enemy.name)} — "
                                        f"armistice with {display_nation(enemy.nation)} "
                                        f"({turns_left} {unit} remaining)."),
                            "variable_action_cost": 0,
                        }
                    else:
                        # FA-S17-13: one answer for one state, and it names
                        # the road (this arm used to refuse flat, with the
                        # raw scenario key).
                        from backend.commands.strategic import hostile_verb_at_peace
                        _one = hostile_verb_at_peace(ctx.world, ctx.marshal, enemy, "pursue")
                        return {
                            "success": False,
                            "message": _one or (
                                f"Cannot pursue {_shown_name(enemy.name)} — not at war "
                                f"with {enemy.nation}."),
                            "variable_action_cost": 0,
                        }
                # NPC-5: refuse UP FRONT when we have never seen him. The
                # order used to be accepted, priced, and answered with the
                # quarry's LIVE province — intelligence the player has not
                # got — and then cancelled two turns later for want of
                # exactly that intelligence. Accepting an order we already
                # know we cannot execute, and paying for the privilege with
                # a fog leak, is the worst of both.
                _unseen = self._pursue_known_location(ctx.world, ctx.marshal, enemy)
                if _unseen is None and ctx.marshal.nation == ctx.world.player_nation:
                    return {
                        "success": False,
                        "message": (
                            f"No intelligence on "
                            f"{humanize_entity_name(enemy.name)}'s position, "
                            f"Sire. Scout for him before {ctx.marshal.name} can "
                            f"give chase."),
                        "variable_action_cost": 0,
                    }
                ctx.target_type = "marshal"
        return _NEXT_STAGE

    def _strategic_hold(self, ctx: StrategicCommandContext):
        """Stage 5 of `_execute_strategic_command`: HOLD defaults to where he
        stands (CRT-2 remembers the game placed it); a redundant HOLD
        refused."""
        # ── HOLD: default target to current location (Bug #7) ─────────
        # CRT-2: remember that the GAME placed it — no name was read: the
        # strategic parser's own default, a deictic the executor resolved
        # above ("here", "our lines" — `is_generic`), or this default.
        ctx._hold_placed_by_the_game = bool(
            ctx.parsed_command.get("target_placed_by_the_game")
            or (ctx.strategic_type == "HOLD" and ctx.is_generic))
        if ctx.strategic_type == "HOLD" and (not ctx.target or ctx.target == "generic"):
            ctx.target = ctx.marshal.location
            ctx.target_type = "region"
            ctx._hold_placed_by_the_game = True

        # ── CC-4 / D8, then row IC (IC-9): an if-then that moves him must
        # have a road (refused now, free, rather than failing when Mack is at
        # the door). Read for a HOLD, where he will stand when it fires; a
        # march's lines are judged from wherever he then is.
        for _line in (ctx.parsed_command.get("if_thens") or []
                      if ctx.strategic_type == "HOLD" else []):
            if _line.get("then") not in ("fall_back", "march"):
                continue
            from backend.commands.strategic import march_road
            _place = str(_line.get("to") or "")
            _verb = "fall back" if _line.get("then") == "fall_back" else "march"
            _stands_at = ctx.target if ctx.target and ctx.target != "generic" else ctx.marshal.location
            if _place == _stands_at:
                return {
                    "success": False,
                    "message": (f"{ctx.marshal.name} already stands at {_place}, Sire — name "
                                f"the province he should {_verb} to. Nothing spent."),
                    "variable_action_cost": 0,
                }
            _road, _refusal, _kind = march_road(ctx.world, ctx.marshal, _place)
            if _place != ctx.marshal.location and (_refusal is not None or not _road):
                _why = str((_refusal or {}).get("message") or f"there is no road to {_place}")
                return {
                    "success": False,
                    "message": (f"{ctx.marshal.name} could not {_verb} to {_place} when it "
                                f"fires — {_why} Nothing spent."),
                    "variable_action_cost": 0,
                }

        # ── HOLD: Check if already holding the same location ──────────
        # Block redundant HOLD orders to prevent accidental AP waste
        if ctx.strategic_type == "HOLD":
            existing_order = ctx.marshal.strategic_order
            if existing_order and existing_order.command_type == "HOLD":
                existing_target = existing_order.target or ctx.marshal.location
                new_target = ctx.target or ctx.marshal.location
                from backend.commands.strategic import order_arrival_matches
                # CC-4 / D8: a hold that watches is not the hold he holds.
                if (existing_target == new_target
                        and order_arrival_matches(existing_order, ctx.parsed_command)):
                    return {
                        "success": False,
                        "message": f"{ctx.marshal.name} is already holding {existing_target}. No action needed.",
                        "already_holding": True,
                        "variable_action_cost": 0,  # Don't consume AP
                    }
        return _NEXT_STAGE

    def _strategic_path(self, ctx: StrategicCommandContext):
        """Stage 6 of `_execute_strategic_command`: The road for MOVE_TO,
        PURSUE, SUPPORT and HOLD, from where our scouts saw the quarry
        (FA-S17-9)."""
        # ── Build path for movement orders ────────────────────────────
        ctx.path = []
        ctx.guard_rider = ""   # S14G-11: set below once the road is plotted
        # FA-S17-9 (Phase 4): the province the PURSUE road is plotted from —
        # what our own scouts saw at issuance. The acceptance line used to
        # re-resolve this AFTER the first step, and the first step's own
        # visibility refresh can lose the quarry, so an order the fog gate had
        # just ACCEPTED on a real sighting announced itself "(at unknown)".
        ctx.pursue_sighted_at = None
        if ctx.strategic_type in ("MOVE_TO", "PURSUE", "SUPPORT", "HOLD"):
            dest = None
            if ctx.strategic_type == "MOVE_TO":
                dest = ctx.target
            elif ctx.strategic_type == "PURSUE":
                enemy = ctx.world.get_marshal(ctx.target)
                # NPC-5: the road we plot is to where we BELIEVE he is.
                dest = self._pursue_known_location(ctx.world, ctx.marshal, enemy)
                ctx.pursue_sighted_at = dest  # FA-S17-9
            elif ctx.strategic_type == "SUPPORT":
                ally = ctx.world.get_marshal(ctx.target)
                dest = ally.location if ally else None
            elif ctx.strategic_type == "HOLD":
                dest = ctx.target

            # F4 (playtest): resolve a messy destination phrase to a real
            # region before pathfinding, and never leak an unresolved phrase.
            if (ctx.strategic_type in ("MOVE_TO", "HOLD")
                    and dest and dest not in ctx.world.regions):
                resolved = _resolve_region_from_phrase(
                    ctx.world, dest, getattr(ctx.marshal, "nation", ""))
                if resolved is None:
                    # IGR-A3: "Ney, march to Austria" reaches HERE, not the
                    # tactical region chokepoint — so the strategic verbs need
                    # the same honest answer, or a named court reads as an
                    # unintelligible phrase.
                    nation = resolve_typed_nation(dest, ctx.world)
                    if nation:
                        return {
                            "success": False,
                            "message": nation_not_a_province_message(nation, ctx.world),
                            "nation_named": nation,
                            "variable_action_cost": 0,
                        }
                    # UI6-X20 (Session UI-6, November 13, 2026): a FOREIGN
                    # commander whom the phrase scan could not place (out of
                    # sight — `_visible_marshal_names`) is answered as the
                    # tactical road answers him: named, never placed. "Davout,
                    # hold Kutuzov" said "Region 'Kutuzov' not found. From
                    # Rhineland the roads lead to: …", reading his name as a
                    # misspelt province.
                    _foreign = (_foreign_commander_named(ctx.world, dest, ctx.marshal.nation)
                                if ctx.marshal.nation == ctx.world.player_nation else None)
                    if _foreign is not None:
                        from backend.commands.movement_executor import commander_not_a_province
                        return commander_not_a_province(
                            ctx.world, ctx.marshal, _foreign,
                            "hold" if ctx.strategic_type == "HOLD" else "march to")
                    # CA8-28: the same misspelling got a suggestion or a shrug
                    # depending on the VERB — "move to Venetia" answered "Did
                    # you mean 'Vienna'?" (the tactical path owns both fuzzy
                    # arms) while "march to Venetia" answered "I could not make
                    # out a destination". The split is deliberate at the keyword
                    # layer and accidental here: this branch never had a fuzzy
                    # pass at all. It runs AFTER the phrase scan and AFTER the
                    # nation arm, so "march on Archduke John at Tyrol" and
                    # "march to Austria" keep their existing answers.
                    # T0-C (CMDFEEL-7, GR-27): a terrain noun the map does not
                    # draw ("hold the passes") is answered as such, below —
                    # never fuzzed into "Posen" or "Paris" first.
                    # Row FUN, FUN-6 (S16-5): a strait named as the place to
                    # march to is answered by name — no province, its two
                    # shores, open or closed to us — never fuzzed, never
                    # "I could not make out a destination".
                    from backend.ai.sea_desk import strait_is_no_province
                    _strait = strait_is_no_province(ctx.world, ctx.marshal, dest)
                    if _strait:
                        return {"success": False, "message": _strait, "variable_action_cost": 0}
                    _terrain_first = unmapped_terrain_noun(dest)
                    typo_fix, typo_err = ((None, None) if _terrain_first
                                          else self._suggest_region_for_phrase(
                                              dest, ctx.world,
                                              near=getattr(ctx.marshal, "location", None)))
                    if typo_fix is not None:
                        resolved = typo_fix
                    elif typo_err is not None:
                        return {**typo_err, "variable_action_cost": 0}
                    else:
                        # Aug 30, 2026 review: the shrug was misleading for a
                        # whole family of perfectly clear orders — "Ney, hold
                        # the mountain pass" names a destination plainly, and
                        # the map simply has no province for it. Saying so is
                        # true; "I could not make out a destination" is not,
                        # and it sent the player looking for a typo he had not
                        # made. The refusal itself stands (CA8-28's negative
                        # control: never invent a hold somewhere else and
                        # charge 2 AP for it).
                        terrain = unmapped_terrain_noun(dest)
                        _one_name = (dest or "").strip()
                        if terrain:
                            message = (
                                f"The map knows no {terrain} by that name, Sire "
                                f"- the campaign is fought province by province. "
                                f"Name one (e.g. '{ctx.marshal.name}, hold "
                                f"{ctx.marshal.location}')."
                            )
                        elif (THE_MARCH_ROAD_READS_ITS_ROADS and _one_name
                              and len(_one_name.split()) == 1):
                            # PC15-13 / CX3-X3: a single name the map lacks
                            # ("Jena", once auto-corrected to Vienna) is a
                            # destination plainly given — the roads out of his
                            # province, never "I could not make out" (the
                            # CA8-28 swallow above still keeps every guess out).
                            message = self._executor._no_guess_answer(
                                _one_name, ctx.world, ctx.marshal.location)["message"]
                        else:
                            message = (
                                f"I could not make out a destination in that order, "
                                f"Sire - name a province (e.g. '{ctx.marshal.name}, move "
                                f"to {ctx.marshal.location}')."
                            )
                        return {
                            "success": False,
                            "message": message,
                            "variable_action_cost": 0,
                        }
                dest = resolved

            # S14G-4 (Pre-Deploy S14h part 1, October 26, 2026): "Napoleon, march
            # to Flanders" with the corps ALREADY at Flanders was accepted — the
            # road stage below is skipped for a destination he stands in, and
            # nothing refused it: 1 action charged, a MOVE_TO with an empty path
            # created (it "arrived" on the next tick) and any standing order
            # silently replaced (sea #2, turn 3, action 38). The plain `move`
            # refuses the same order ("is already in"). Refused here, free,
            # before an order exists or one is replaced. HOLD on the own
            # province is "hold here" and stays legal; PURSUE / SUPPORT read the
            # same province as their own business. A march that carries a verb
            # for its arrival ("then fortify", "then attack Mack") keeps the
            # verb's business and is left alone.
            if (ctx.strategic_type == "MOVE_TO" and dest
                    and dest == ctx.marshal.location
                    and not ctx.parsed_command.get("arrival_verb")
                    and not ctx.parsed_command.get("attack_on_arrival")):
                from backend.commands.strategic import own_province_march_refusal
                return {
                    "success": False,
                    "message": own_province_march_refusal(ctx.marshal, dest),
                    "variable_action_cost": 0,
                }
            # T0-C (CMDFEEL-1, GR-21): the same march WITH an attack leg
            # ("Lannes, march to Franche-Comte and attack Mack", Lannes at
            # Franche-Comte) walked past the refusal above, skipped the road
            # stage for a destination he stands in, and stood a MOVE_TO with an
            # EMPTY path at 2 AP whose arrival attack nobody was told of. The
            # null march is refused free as the plain one is, and the leg is
            # handed back as the order it is — the attack (the man in his
            # province) or the pursuit (a man elsewhere) — offered, never
            # sent (CR-7-8's rule; `remedy_command`).
            if (ctx.strategic_type == "MOVE_TO" and dest
                    and dest == ctx.marshal.location
                    and ctx.parsed_command.get("attack_on_arrival")):
                return self._null_march_with_an_attack_leg(ctx, dest)

            if dest and dest != ctx.marshal.location:
                # Personality-aware pathfinding (cautious avoids enemies)
                # MOVE_TO and HOLD use weighted (Dijkstra) pathfinding for terrain-aware routes
                # PURSUE/SUPPORT stay on BFS (chasing/supporting doesn't pick scenic routes)
                use_weighted = (ctx.strategic_type in ("MOVE_TO", "HOLD"))
                pathfinder = ctx.world.find_weighted_path if use_weighted else ctx.world.find_path
                personality = getattr(ctx.marshal, 'personality', 'balanced')
                import backend.commands.strategic as _road
                # SR-2e CRT-4: the ONE road reader the desk, the `move
                # to` belt and the objection battery read too.
                ctx.path, _march_refusal, _march_kind = _road.march_road(
                    ctx.world, ctx.marshal, dest, ctx.strategic_type)
                if _march_refusal is not None:
                    if _march_kind == "road":
                        _march_refusal = dict(_march_refusal)
                        _march_refusal["message"] = (
                            str(_march_refusal.get("message") or "")
                            + destination_grounding_note(
                                ctx.parsed_command.get("raw_input"), dest))
                    return _march_refusal
                ctx.path = [ctx.marshal.location] + list(ctx.path or [])
                if not ctx.path:
                    return {
                        "success": False,
                        "message": f"No path from {ctx.marshal.location} to {dest}.",
                    }
                # Strip start location
                ctx.path = [r for r in ctx.path if r != ctx.marshal.location]

                # ── S5-D2: issuance-time passability honesty ──────────────
                # The route above ignores diplomacy. PF-8's per-turn march
                # prefers passable corridors and, failing that, stalls at the
                # closed border and reroutes-or-breaks — but by then the player
                # has already paid 2 AP. If NO passable corridor reaches the
                # destination (an intermediate neutral we may not cross with no
                # way around), say so NOW and charge nothing. Diplomacy is
                # un-fogged, so this is safe to surface. The stall handoff for
                # reachable/partial routes is unchanged.
                if (ctx.marshal.nation == ctx.world.player_nation and ctx.path
                        and any(
                            r != dest
                            and not ctx.world._region_passable_for(
                                r, ctx.marshal.nation,
                                mover_location=ctx.marshal.location)
                            for r in ctx.path)):
                    if not pathfinder(ctx.marshal.location, dest,
                                      passable_for=ctx.marshal.nation):
                        blocker = next(
                            r for r in ctx.path
                            if r != dest
                            and not ctx.world._region_passable_for(
                                r, ctx.marshal.nation,
                                mover_location=ctx.marshal.location))
                        blk = ctx.world.regions.get(blocker)
                        blk_ctrl = blk.controller if blk else "neutral"
                        # Row FUN, FUN-1 (the review's sibling sweep): the one refusal
                        from backend.commands.strategic import no_open_road_refusal
                        return no_open_road_refusal(ctx.world, ctx.marshal.nation, dest,
                                                    blocker, blk_ctrl or "neutral")
                # S14G-11 (Pre-Deploy S14h part 1, October 26, 2026): the
                # road the player's order walks may cross ground an ACTIVE
                # guard_neutrality design guards (the Ansbach trap: -25 with
                # the guard-holder, Open Borders no exemption). An answered
                # "go round" takes the road round it; any other order of the
                # player's carries the guarded-ground sentence after its
                # route (`_strategic_response`) - read through the ONE reader
                # (`strategic.march_guard_reading`), None for the AI's corps.
                from backend.commands.strategic import (
                    march_guard_reading, march_guard_round_road,
                    march_guard_round_sentence, march_guard_sentence)
                _guard = march_guard_reading(
                    ctx.world, ctx.marshal, dest, ctx.path, ctx.strategic_type)
                if (_guard is not None and isinstance(ctx.command, dict)
                        and ctx.command.get("_guard_go_round")):
                    _round = march_guard_round_road(
                        ctx.world, ctx.marshal, dest, ctx.strategic_type)
                    if _round is not None:
                        ctx.path = list(_round[0])
                        ctx.guard_rider = " " + march_guard_round_sentence(_guard)
                        _guard = None
                    # the answered button's command carries a doubled first gap
                    # (`_guard_round_command`): the order, its echo and its
                    # record keep the player's own words.
                    _typed = (ctx.parsed_command.get("raw_input")
                              if isinstance(ctx.parsed_command, dict) else None)
                    if isinstance(_typed, str):
                        ctx.parsed_command["raw_input"] = _typed.replace("  ", " ", 1)
                # S14E-22: a typed march whose lawful road is a long or
                # foreign-soil detour round a shut direct road asks FIRST —
                # free, before the square breaks (stage 7) or anything is
                # spent — and prints the road it would walk.
                _detour_ask = march_detour_ask(ctx, dest)
                if _detour_ask is not None:
                    return _detour_ask
                # S14G-11: and so does one whose road crosses guarded ground.
                _guard_ask = march_guard_ask(ctx, dest)
                if _guard_ask is not None:
                    return _guard_ask
                if _guard is not None:
                    ctx.guard_rider = " " + march_guard_sentence(_guard)
        return _NEXT_STAGE

    def _null_march_with_an_attack_leg(self, ctx: StrategicCommandContext, dest: str) -> Dict:
        """T0-C (CMDFEEL-1, GR-21): the free refusal of a march to the province
        the corps stands in when the sentence carried an attack leg — the
        plain march's own sentence, then the leg named and handed back as the
        order that does it: `attack` when the man stands in his province,
        `pursue` when he stands elsewhere, and the plain fact when no man was
        named and none is there."""
        from backend.commands.strategic import own_province_march_refusal, pick_contact_enemy
        wanted = ctx.parsed_command.get("arrival_target") or None
        here = [e for e in ctx.world.get_enemies_in_region(ctx.marshal.location, ctx.marshal.nation)
                if getattr(e, "strength", 0) > 0]
        verb, target = None, None
        if wanted and any(getattr(e, "name", None) == wanted for e in here):
            verb, target = "attack", wanted
        elif wanted:
            verb, target = "pursue", wanted
        elif here:
            verb, target = "attack", getattr(pick_contact_enemy(None, here), "name", None)
        message = own_province_march_refusal(ctx.marshal, dest)
        remedy = ""
        if verb and target:
            shown = humanize_entity_name(target)
            remedy = f"{ctx.marshal.name}, {verb} {shown}"
            if verb == "attack":
                message += f" {shown} stands there — the attack is the order: '{remedy}'."
            else:
                message += (f" {shown} is not there to attack — the pursuit is the "
                            f"order: '{remedy}'.")
        else:
            message += " No enemy stands there to attack; name the man to pursue."
        from backend.ai import parse_trace as _ptrace
        _ptrace.decide("strategic", "null_march_attack_leg", remedy or "none")
        return {
            "success": False,
            "message": message,
            "variable_action_cost": 0,
            "null_march_attack_leg": True,
            **({"remedy_command": remedy} if remedy else {}),
        }

    @staticmethod
    def _arrival_leg_clause(ctx: StrategicCommandContext) -> str:
        """T0-C (CMDFEEL-1, GR-21): the march's second leg, said in the reply
        (CR-7's relay rule — nothing a sentence carries goes unnamed): " On
        arrival he attacks Mack." / " … attacks whatever enemy stands there." /
        " On arrival he fortifies." '' for a plain march, and '' when the
        first step already fought or finished it (the reply's own line says)."""
        order = getattr(ctx, "order", None)
        if order is None or getattr(ctx, "first_step_attack_result", None) is not None:
            return ""
        if getattr(ctx.marshal, "strategic_order", None) is not order:
            return ""   # carried out on its first step
        if getattr(order, "attack_on_arrival", False):
            wanted = getattr(order, "arrival_target", None)
            whom = humanize_entity_name(wanted) if wanted else "whatever enemy stands there"
            return f" On arrival he attacks {whom}."
        verb = getattr(order, "arrival_verb", None)
        if verb:
            from backend.commands.strategic import ARRIVAL_VERB_DONE
            return f" On arrival he {ARRIVAL_VERB_DONE.get(verb, verb)}."
        return ""

    def _strategic_objection(self, ctx: StrategicCommandContext):
        """Stage 7 of `_execute_strategic_command`: The V2a objection check,
        before any order exists."""
        # CC-X8: the square breaks HERE, once every refusal of stages 2-6 has
        # passed — the objection reads the broken square exactly as before.
        self._executor._auto_break_square(ctx.marshal, ctx.strategic_type or "strategic order")
        if objection_already_answered(ctx.command):
            return _NEXT_STAGE
        # ── Strategic objection check (V2a) ───────────────────────────
        # Check if marshal objects to this strategic command BEFORE creating order
        # Uses V2 evaluate_strategic_situation() (deterministic ConcernLevel triggers)

        # Check for objection response (post-objection execution)
        objection_response = ctx.command.get("objection_response")

        # ═══════════════════════════════════════════════════════════════════════════
        # V2a STRATEGIC OBJECTION CHECK
        # ═══════════════════════════════════════════════════════════════════════════
        # Uses deterministic ConcernLevel evaluation (same as tactical path).
        # Per-marshal popup cap: max 1 popup per marshal per turn.
        # Trust affects consequences (tone, insist penalty), not trigger.
        #
        # Flow:
        #   1. User issues command → V2 evaluates → concern >= MODERATE → popup
        #   2. Frontend shows popup → user chooses trust/insist/compromise
        #   3. Frontend calls /respond_to_objection
        #   4. handle_objection_response() finds pending_strategic_objection
        #   5. Routes to _handle_strategic_objection_from_endpoint()
        #   6. Re-executes strategic command with objection_response set
        # ═══════════════════════════════════════════════════════════════════════════
        if not objection_response:
            # Bypass checks (already handled by V2 evaluators for literal/etc.)
            should_check = True
            if getattr(ctx.marshal, 'retreat_recovery', 0) > 0:
                should_check = False
            if ctx.marshal.nation != ctx.world.player_nation:
                should_check = False
            # NP-1 (NAPOLEON_SPEC §4.2): the sovereign never objects to his
            # own strategic will (objection_v2's head guard is the belt).
            if getattr(ctx.marshal, 'is_sovereign', False):
                should_check = False
            # AO (REFORMS_SPEC §5a): a member of the Staff's ARMY ORDER
            # marches on the Emperor's authority — the doubt is named in the
            # reply, never asked (the gate chose who marches, by band).
            if ctx.command.get("_army_order"):
                should_check = False

            if should_check:
                # V2 evaluation: deterministic concern level + mood variance
                base_concern = evaluate_strategic_situation(
                    ctx.marshal, ctx.strategic_type, ctx.target, ctx.path, ctx.game_state
                )

                # V2b: Vindication escalation/de-escalation (same as tactical path)
                vindication_shifted = base_concern
                v_score = getattr(ctx.marshal, 'vindication_score', 0)
                if v_score > 0 and base_concern != ConcernLevel.NONE:
                    new_val = min(base_concern.value + 1, ConcernLevel.EXTREME.value)
                    vindication_shifted = ConcernLevel(new_val)
                elif v_score < 0 and base_concern != ConcernLevel.NONE:
                    new_val = max(base_concern.value - 1, ConcernLevel.MILD.value)
                    vindication_shifted = ConcernLevel(new_val)
                # WS-16: the mood is the campaign's where a campaign is played.
                from backend.game_logic import campaign_variance as _cv
                _mood = _cv.temper_rng(ctx.world, "mood", ctx.marshal.name,
                                       ctx.strategic_type, ctx.target,
                                       *_cv.order_mark(ctx.command, ctx.parsed_command))
                strategic_concern = apply_mood_variance(
                    vindication_shifted, **({"rng": _mood} if _mood is not None else {}))
                # Track last objection turn for vindication decay
                if base_concern != ConcernLevel.NONE:
                    ctx.marshal.last_objection_turn = ctx.world.current_turn

                if strategic_concern == ConcernLevel.MILD:
                    # MILD: Flavor text in turn log, order proceeds
                    if ctx.marshal.name not in [c.get("marshal") for c in ctx.world.mild_concerns_this_turn]:
                        ctx.world.mild_concerns_this_turn.append({
                            "marshal": ctx.marshal.name,
                            "message": self._generate_mild_concern_message(
                                ctx.marshal, ctx.strategic_type.lower(), ctx.command
                            ),
                            "concern_level": "MILD",
                            "action": ctx.strategic_type,
                        })

                elif strategic_concern >= ConcernLevel.MODERATE:
                    # Per-marshal cap: max 1 popup per marshal per turn
                    if ctx.marshal.name in ctx.world.objection_popups_this_turn:
                        # Downgrade to MILD
                        if ctx.marshal.name not in [c.get("marshal") for c in ctx.world.mild_concerns_this_turn]:
                            ctx.world.mild_concerns_this_turn.append({
                                "marshal": ctx.marshal.name,
                                "message": self._generate_mild_concern_message(
                                    ctx.marshal, ctx.strategic_type.lower(), ctx.command
                                ),
                                "concern_level": "MILD",
                                "action": ctx.strategic_type,
                                "downgraded_from": strategic_concern.name,
                            })
                    else:
                        # Show popup
                        ctx.world.objection_popups_this_turn.add(ctx.marshal.name)

                        # V2 trust consequences
                        trust_tier = get_trust_tier(ctx.marshal.trust.value)
                        tone = get_objection_tone(trust_tier)
                        insist_penalty = get_insist_penalty(trust_tier)
                        # WO-D9: damped at the QUOTE (see executor.py).
                        from backend.models.authority import (
                            damp_objection_trust_gain,
                            objection_trust_modifier,
                        )
                        trust_gain = damp_objection_trust_gain(
                            ctx.world,
                            calculate_trust_gain(strategic_concern, trust_tier))
                        legacy_severity = concern_to_legacy_severity(strategic_concern)

                        # Generate alternatives using V1 personality helpers
                        from backend.commands.disobedience import check_strategic_objection
                        v1_objection = check_strategic_objection(
                            ctx.marshal, ctx.strategic_type, ctx.target, ctx.path, ctx.world, ctx.game_state
                        )
                        # Extract options from V1 if available, otherwise build minimal
                        v1_options = v1_objection.get("options", []) if v1_objection else []

                        # V2b: Relationship-based SUPPORT — generate options if V1 didn't
                        from backend.commands.objection_v2 import (
                            _evaluate_relationship_support, RELATIONSHIP_SUPPORT_MESSAGES
                        )
                        relationship_concern = ConcernLevel.NONE
                        if ctx.strategic_type == "SUPPORT":
                            relationship_concern = _evaluate_relationship_support(
                                ctx.marshal, ctx.target, ctx.game_state
                            )
                        if relationship_concern >= ConcernLevel.MODERATE and not v1_options:
                            # Build relationship-specific options with timed SUPPORT compromise
                            #
                            # PT-C2, found by the verification fleet: these
                            # three used the type names `insist`/`trust`/
                            # `compromise` while `_setup_strategic_buttons`
                            # matches on `proceed`/`preferred`, and they
                            # carried NO `trust_change` and NO `ap_cost` at
                            # all — so Insist and Trust rendered with no
                            # numbers whatsoever and Compromise fell back to
                            # the client's own literals. Same names, same
                            # derived numbers as every other strategic
                            # objection.
                            from backend.commands.objection_v2 import (
                                COMPROMISE_TRUST_GAIN as _CTG,
                                calculate_trust_gain as _ctg,
                                get_insist_penalty as _gip,
                                get_trust_tier as _gtt,
                            )
                            _tier = _gtt(ctx.marshal.trust.value)
                            # SR-2e: the order's own price, from the one
                            # source the charge reads (a SUPPORT is one
                            # action — the button said 2 for everyone
                            # but a literal marshal).
                            _support_ap = ctx.marshal.strategic_order_ap(
                                order_type="SUPPORT")
                            v1_options = [
                                {
                                    "type": "proceed",
                                    "text": f"Insist: SUPPORT {ctx.target} as ordered",
                                    # Review-fleet fix: quote the values
                                    # the objection dict CARRIES (`:896`,
                                    # `:897`), not a re-derivation — the
                                    # handler reads those, and this arm was
                                    # banding on `relationship_concern`
                                    # while the engine paid
                                    # `strategic_concern`.
                                    "trust_change": insist_penalty,
                                    "ap_cost": _support_ap,
                                },
                                {
                                    "type": "preferred",
                                    # WO-21: it does not cancel — the order
                                    # does not exist yet (this objection
                                    # returns before StrategicOrder is
                                    # built). Trusting him means it is
                                    # never issued, and the button now
                                    # says so.
                                    "text": "Trust: Do not issue the SUPPORT order",
                                    "action": "cancel",
                                    "target": ctx.target,
                                    "trust_change": trust_gain,
                                    "ap_cost": 1,
                                },
                                {
                                    "type": "compromise",
                                    "text": "Compromise: Timed SUPPORT (3 turns)",
                                    "compromise": {"max_turns": 3},
                                    "trust_change": _CTG,
                                    "ap_cost": _support_ap,
                                },
                            ]

                        # Fallback: If V2 triggered MODERATE+ but V1 produced no options,
                        # build default insist/trust/compromise with aggressive preferred chain
                        if not v1_options and strategic_concern >= ConcernLevel.MODERATE:
                            from backend.commands.disobedience import (
                                _build_strategic_options, _get_aggressive_preferred,
                                _get_cautious_preferred, fallback_offers_his_counsel)
                            # S15H-3: the cautious marshal's counsel too (the seam held
                            # down: the aggressive chain alone, every other popup bare)
                            preferred = (_get_aggressive_preferred(ctx.marshal, ctx.world) if ctx.marshal.personality == 'aggressive'
                                         else _get_cautious_preferred(ctx.marshal, ctx.world)
                                         if ctx.marshal.personality == 'cautious' and fallback_offers_his_counsel() else None)
                            compromise = {"action": ctx.strategic_type.lower(), "max_turns": 3}
                            display_type = get_strategic_display(ctx.strategic_type)
                            v1_options = _build_strategic_options(
                                ctx.marshal,
                                preferred,
                                compromise,
                                f"Proceed with {display_type}",
                                f"Accept: Timed {display_type} (3 turns)",
                                ctx.strategic_type,
                                # PT-C2: this is the one site that knows the
                                # real concern, so it hands it over rather
                                # than letting the builder assume the floor.
                                concern=strategic_concern,
                            )

                        # V2b: Use relationship message if this is a relationship-triggered SUPPORT objection
                        if (relationship_concern >= ConcernLevel.MILD
                                and ctx.strategic_type == "SUPPORT"
                                and relationship_concern >= strategic_concern):
                            rel_msg_template = RELATIONSHIP_SUPPORT_MESSAGES.get(
                                relationship_concern, ""
                            )
                            if rel_msg_template:
                                message = f'"{ctx.marshal.name}: {rel_msg_template.format(target=ctx.target)}"'
                            else:
                                message = self._generate_objection_message(
                                    ctx.marshal, ctx.strategic_type.lower(), ctx.command,
                                    strategic_concern, tone
                                )
                        else:
                            message = self._generate_objection_message(
                                ctx.marshal, ctx.strategic_type.lower(), ctx.command,
                                strategic_concern, tone
                            )

                        # WO-D9: the three v1_options producers above
                        # (`:986`, `:1018`, `:1062`) each mint the trust arm's
                        # label from an UNDAMPED `calculate_trust_gain`, while
                        # the handler pays `objection["trust_gain"]`. One
                        # normalisation here — rather than three patches, or
                        # threading `world` through _build_strategic_options'
                        # eight call sites — keeps the button and the payment
                        # the same number, which is the whole point of damping
                        # at the quote.
                        for _opt in v1_options:
                            if _opt.get("type") == "preferred":
                                _opt["trust_change"] = trust_gain

                        # SFR-D22: the sentence names what trusting him does.
                        _trust_clause = strategic_trust_clause(ctx.world, v1_options)
                        if _trust_clause:
                            message = f"{message} {_trust_clause}"

                        objection = {
                            # V2 fields
                            "type": "strategic",
                            "concern_level": strategic_concern.name,
                            "trust_tier": trust_tier.name,
                            "tone": tone,
                            "insist_penalty": insist_penalty,
                            "trust_gain": trust_gain,
                            "compromise_gain": COMPROMISE_TRUST_GAIN,
                            # AU-2a: the stakes told in figures (see executor.py)
                            "stake_line": __import__("backend.game_logic.standing",
                                                     fromlist=["insist_stake_line"]).insist_stake_line(),
                            # WO-D12 — see executor.py. Display-only.
                            "trust_gain_modifier": (
                                objection_trust_modifier(ctx.world)),
                            "should_object": True,
                            # Backward compat fields
                            "severity": legacy_severity,
                            "message": message,
                            "marshal": ctx.marshal.name,
                            "personality": ctx.marshal.personality,
                            "reason": f"v2_{ctx.marshal.personality}_{ctx.strategic_type.lower()}",
                            "options": v1_options,
                            # Data for response handling
                            "original_command": ctx.command.copy(),
                            "parsed_command": ctx.parsed_command.copy(),
                            "strategic_type": ctx.strategic_type,
                            "path": ctx.path,
                            "target": ctx.target,
                            "marshal_name": ctx.marshal.name,
                        }
                        # AU-3a: the Word on this road too (its own key — the
                        # options list keeps its three types)
                        from backend.game_logic import standing as _standing
                        _word_offer = _standing.word_offer(ctx.world, ctx.marshal)
                        if _word_offer:
                            objection["word"] = _word_offer

                        # CRITICAL: Store on world for /respond_to_objection endpoint
                        ctx.world.pending_strategic_objection = objection

                        return {
                            "success": True,
                            "pending_objection": True,
                            "objection": objection,
                            "message": message,
                            "marshal": ctx.marshal.name,
                            "personality": ctx.marshal.personality,
                            "concern_level": strategic_concern.name,
                            "tone": tone,
                            "severity": legacy_severity,
                            "trust": int(ctx.marshal.trust.value),
                            "trust_label": ctx.marshal.trust.get_label(),
                            "vindication": ctx.world.vindication_tracker.get_vindication_data(ctx.marshal.name).get("score", 0),
                            "authority": int(ctx.world.authority_tracker.authority),
                        }

        else:
            # Post-objection: Handle the response
            result = self._handle_strategic_objection_response(
                ctx.marshal, ctx.command, ctx.parsed_command, objection_response, ctx.world, ctx.game_state, ctx.path, ctx.target, ctx.strategic_type
            )
            if result is not None:
                return result
        return _NEXT_STAGE

    def _strategic_create_order(self, ctx: StrategicCommandContext):
        """Stage 8 of `_execute_strategic_command`: The condition, the
        `StrategicOrder`, the old order cancelled, the event logged."""
        # ── Build condition ───────────────────────────────────────────
        ctx.condition = typed_condition(ctx.parsed_command)

        # ── Create StrategicOrder (CC-X7: the one constructor) ────────
        ctx.order = order_from_parsed(
            ctx.parsed_command, strategic_type=ctx.strategic_type,
            target=ctx.target, target_type=ctx.target_type, world=ctx.world,
            path=ctx.path, condition=ctx.condition, snapshot=ctx.snapshot)
        # CC-4 / D8, then row IC (IC-9): the if-thens' note, read while the
        # order it replaces is still his (a march it stops is named).
        from backend.commands.strategic import if_then_issue_note
        ctx.contingency_note = if_then_issue_note(
            ctx.world, ctx.marshal, ctx.order, replaced=ctx.marshal.strategic_order)
        # CR-7-4 item 5: `until the battle is won` read the MARSHAL-scoped
        # `last_combat_result`, which a battle fought BEFORE this order left
        # standing — so the hold completed on its first tick. A new order
        # starts with no battle behind it; `_check_condition` also gates the
        # read on `last_combat_turn >= started_turn` for legacy saves.
        ctx.marshal.last_combat_result = None

        # Cancel any existing strategic order
        if ctx.marshal.strategic_order:
            print(f"[STRATEGIC] {ctx.marshal.name}'s previous order cancelled by new order")
            # Clear HOLD state if previous order was HOLD (mirrors pattern at line 937)
            if ctx.marshal.strategic_order.command_type == "HOLD":
                ctx.marshal.holding_position = False
                ctx.marshal.hold_region = ""
        ctx.marshal.strategic_order = ctx.order
        clear_order_bound_interrupt(ctx.marshal)  # NPC-2

        # Log strategic order event
        ctx.world.log_event({
            "type": "strategic_order",
            "marshal": ctx.marshal.name,
            "order_type": ctx.strategic_type,
            "destination": ctx.target or "",
        })

        print(f"[STRATEGIC] Order created: {ctx.strategic_type} -> {ctx.target}, path={ctx.path}")
        return _NEXT_STAGE

    def _arrive_on_the_first_step(self, ctx: StrategicCommandContext) -> str:
        """CC-4 / D7: a march that arrives on its first step does its arrival
        verb at once, free (the march was paid); the march is carried out —
        or, for `hold`, becomes the standing HOLD where he stands. Returns the
        sentence the reply carries."""
        from backend.commands.strategic import (
            ARRIVAL_VERB_DONE, install_arrival_hold, run_arrival_verb)
        marshal, order = ctx.marshal, ctx.order
        verb = getattr(order, "arrival_verb", None)
        if verb == "hold":
            install_arrival_hold(marshal, ctx.world, order.original_command)
            return f" Arrives and holds {marshal.location}."
        done = run_arrival_verb(self._executor, marshal, ctx.world, ctx.game_state)
        if marshal.strategic_order is order:
            from backend.commands import if_thens as _if_thens
            _carried = _if_thens.unused(order)
            marshal.strategic_order = None   # the march is carried out
            clear_order_bound_interrupt(marshal)   # NPC-2: its question goes with it
            if _carried:
                # (the review, S4) a march's if-thens stay with him: he holds
                # where he arrived, with the lines still unused.
                install_arrival_hold(marshal, ctx.world, order.original_command, carried=_carried)
        if done is None:
            return ""
        if done["ok"]:
            return f" Arrives and {ARRIVAL_VERB_DONE[verb]}."
        reason = str((done.get("result") or {}).get("message") or "").strip()
        return f" Arrives, but cannot {verb}" + (f" — {reason}" if reason else ".")

    def _strategic_first_step(self, ctx: StrategicCommandContext):
        """Stage 9 of `_execute_strategic_command`: The first step at once:
        PURSUE in the same province, the march's first leg, SUPPORT already
        beside its friend."""
        # ── Execute first step immediately ────────────────────────────
        # Cavalry (movement_range=2) moves UP TO movement_range regions per step
        ctx.first_step_msg = ""
        ctx.origin_location = ctx.marshal.location  # S14E-13: before the first step
        from backend.commands.movement_executor import departure_note
        ctx.departure_msg = departure_note(ctx.marshal)
        ctx.capture_tail = ""  # WO-D11 copy half: the capture rides the march's own line
        ctx.movement_range = getattr(ctx.marshal, 'movement_range', 1)
        print(f"[STRATEGIC INIT] {ctx.marshal.name}: Path = {ctx.path}, movement_range = {ctx.movement_range}")
        print(f"[STRATEGIC INIT] {ctx.marshal.name}: Executing first step from {ctx.marshal.location}...")

        # ── PURSUE: target in same region → personality-aware immediate response ──
        pursue_handled = False
        # FA slice 3 review round (R2-F1): both PURSUE first-step arms folded
        # only the message into the order's reply — the battle's events,
        # report, tableau and CAPTURE PROMPT were dropped (measured: a first
        # step that captured Bohemia replied with `events: []`, and the
        # plunder/secure modal arrived one swallowed command late).
        ctx.first_step_attack_result = None
        if ctx.strategic_type == "PURSUE":
            enemy_m = ctx.world.get_marshal(ctx.target)
            if enemy_m and enemy_m.strength > 0 and ctx.marshal.location == enemy_m.location:
                pursue_handled = True
                personality = getattr(ctx.marshal, 'personality', 'balanced')
                if personality == "aggressive" or ctx.order.attack_on_arrival:
                    # CR-5 Phase 4: a delegation-inferred assault on a dug-in
                    # superior force routes through the one-modal confirm before
                    # it commits (§6.3c). Explicit/typed orders fall straight
                    # through (gate returns None) — the player named the attack.
                    _gate = self._inferred_first_step_gate(
                        ctx.marshal, enemy_m, ctx.game_state)
                    if _gate is not None:
                        return _gate
                    attack_result = self._executor.execute(
                        {"command": {"marshal": ctx.marshal.name, "action": "attack",
                                     "target": ctx.target, "_strategic_execution": True}},
                        ctx.game_state)
                    from backend.commands.strategic import attack_was_refused
                    if attack_was_refused(attack_result):
                        # FA-20 family (slice 3): no "Engaging!" over a refusal,
                        # and no PURSUE left standing on one.
                        return self._first_step_refusal(ctx.marshal, attack_result, ctx.target, ctx.world)
                    combat_msg = attack_result.get("message", "")
                    ctx.first_step_attack_result = attack_result
                    ctx.first_step_msg = f" They're right here! Engaging!\n\n{combat_msg}"
                else:
                    ctx.first_step_msg = (f" {ctx.target} is right here in {ctx.marshal.location}!"
                                      f" Awaiting the right moment to strike.")

        if not pursue_handled and ctx.strategic_type == "MOVE_TO" and ctx.path:
            steps = min(ctx.movement_range, len(ctx.path))
            moved_regions = []
            print(f"[STRATEGIC INIT] {ctx.marshal.name}: MOVE_TO first step, {_plural(int(steps), 'step')} max")
            for i in range(steps):
                if not ctx.order.path:
                    break
                next_region = ctx.order.path[0]
                enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                if enemies:
                    print(f"[STRATEGIC INIT] {ctx.marshal.name}: First step BLOCKED by enemies at {next_region}")
                    if not moved_regions:
                        # First step blocked — personality-based response
                        blocked_result = self._handle_first_step_blocked(
                            ctx.marshal, enemies, next_region, ctx.world, ctx.game_state)
                        if blocked_result is not None:
                            return blocked_result  # Interrupt or combat result
                        # Literal reroute succeeded — continue with new path
                        ctx.first_step_msg = f" Adjusting route to avoid {next_region}."
                        # Re-check path after reroute
                        if ctx.order.path:
                            next_region = ctx.order.path[0]
                            enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                            if enemies:
                                break  # Still blocked after reroute
                        else:
                            break  # No path left
                    else:
                        break  # Mid-march block, stop here
                print(f"[STRATEGIC INIT] {ctx.marshal.name}: Moving {ctx.marshal.location} -> {next_region}")
                move_result = self._executor.execute(
                    {"command": {
                        "marshal": ctx.marshal.name,
                        "action": "move",
                        "target": next_region,
                        "_strategic_execution": True
                    }},
                    ctx.game_state
                )
                if move_result.get("success"):
                    ctx.order.path.pop(0)
                    moved_regions.append(next_region)
                    ctx.capture_tail += _capture_tail(move_result)
                    print(f"[STRATEGIC INIT] {ctx.marshal.name}: Moved to {next_region} OK")
                else:
                    print(f"[STRATEGIC INIT] {ctx.marshal.name}: Move FAILED - {move_result.get('message', '?')}")
                    break
            if not moved_regions:
                print(f"[STRATEGIC INIT] {ctx.marshal.name}: First step SKIPPED - no regions moved")
            if moved_regions:
                if len(moved_regions) > 1:
                    ctx.first_step_msg = f" Cavalry charges through {' -> '.join(moved_regions)}."
                else:
                    ctx.first_step_msg = f" Moves to {moved_regions[0]}."
                # CC-4 / D7: a march that ARRIVES on its first step does its
                # arrival verb now — the tick skips the order's issuing turn,
                # so the verb would otherwise come a turn late.
                if not ctx.order.path and getattr(ctx.order, "arrival_verb", None):
                    ctx.first_step_msg += self._arrive_on_the_first_step(ctx)

        elif ctx.strategic_type == "HOLD":
            # If already at target, set holding immediately
            if ctx.marshal.location == (ctx.target or ctx.marshal.location):
                if ctx.marshal.personality == "literal":
                    ctx.marshal.holding_position = True
                    ctx.marshal.hold_region = ctx.marshal.location
                    ctx.first_step_msg = " He holds to the letter: Immovable adds 15% to his defence."
                else:
                    ctx.first_step_msg = " Holding position."
            elif ctx.path:
                steps = min(ctx.movement_range, len(ctx.path))
                moved_regions = []
                for i in range(steps):
                    if not ctx.order.path:
                        break
                    next_region = ctx.order.path[0]
                    enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                    if enemies:
                        if not moved_regions:
                            # First step blocked — personality-based response
                            blocked_result = self._handle_first_step_blocked(
                                ctx.marshal, enemies, next_region, ctx.world, ctx.game_state)
                            if blocked_result is not None:
                                return blocked_result
                            # Literal reroute — continue with new path
                            ctx.first_step_msg = f" Adjusting route to avoid {next_region}."
                            if ctx.order.path:
                                next_region = ctx.order.path[0]
                                enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                                if enemies:
                                    break
                            else:
                                break
                        else:
                            break
                    move_result = self._executor.execute(
                        {"command": {
                            "marshal": ctx.marshal.name,
                            "action": "move",
                            "target": next_region,
                            "_strategic_execution": True
                        }},
                        ctx.game_state
                    )
                    if move_result.get("success"):
                        ctx.order.path.pop(0)
                        moved_regions.append(next_region)
                        ctx.capture_tail += _capture_tail(move_result)
                    else:
                        break
                if moved_regions:
                    ctx.first_step_msg = f" Marching to {ctx.target}."

        elif not pursue_handled and ctx.strategic_type == "PURSUE" and ctx.path:
            steps = min(ctx.movement_range, len(ctx.path))
            moved_regions = []
            for i in range(steps):
                if not ctx.order.path:
                    break
                next_region = ctx.order.path[0]
                enemies_blocking = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                # Allow moving into target's region (that's the point of PURSUE)
                blocking = [e for e in enemies_blocking if e.name != ctx.target]
                if blocking:
                    if not moved_regions:
                        # First step blocked by non-target enemy
                        blocked_result = self._handle_first_step_blocked(
                            ctx.marshal, blocking, next_region, ctx.world, ctx.game_state)
                        if blocked_result is not None:
                            return blocked_result
                        # Literal reroute — continue
                        ctx.first_step_msg = f" Adjusting route to avoid {next_region}."
                        if ctx.order.path:
                            next_region = ctx.order.path[0]
                            enemies_blocking = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                            blocking = [e for e in enemies_blocking if e.name != ctx.target]
                            if blocking:
                                break
                        else:
                            break
                    else:
                        break
                move_result = self._executor.execute(
                    {"command": {
                        "marshal": ctx.marshal.name,
                        "action": "move",
                        "target": next_region,
                        "_strategic_execution": True
                    }},
                    ctx.game_state
                )
                if move_result.get("success"):
                    ctx.order.path.pop(0)
                    moved_regions.append(next_region)
                    ctx.capture_tail += _capture_tail(move_result)
                else:
                    # Move failed — check if target is in this region (PURSUE should attack)
                    enemy_m = ctx.world.get_marshal(ctx.target)
                    if enemy_m and next_region == enemy_m.location:
                        personality = getattr(ctx.marshal, 'personality', 'balanced')
                        attack_on_arrival = getattr(ctx.order, 'attack_on_arrival', False)
                        if personality == "aggressive" or attack_on_arrival:
                            # CR-5 Phase 4: gate an inferred assault on a dug-in
                            # superior force (§6.3c); explicit orders fall through.
                            _gate = self._inferred_first_step_gate(
                                ctx.marshal, enemy_m, ctx.game_state)
                            if _gate is not None:
                                return _gate
                            attack_result = self._executor.execute(
                                {"command": {"marshal": ctx.marshal.name, "action": "attack",
                                             "target": ctx.target, "_strategic_execution": True}},
                                ctx.game_state)
                            from backend.commands.strategic import attack_was_refused
                            if attack_was_refused(attack_result):
                                # FA-20 family (slice 3): "spotted at London!
                                # Engaging!" was printed over the crossing
                                # refusal with the PURSUE left standing.
                                return self._first_step_refusal(
                                    ctx.marshal, attack_result, ctx.target, ctx.world)
                            combat_msg = attack_result.get("message", "")
                            ctx.first_step_attack_result = attack_result
                            ctx.first_step_msg = f" {humanize_entity_name(ctx.target)} spotted at {next_region}! Engaging!\n\n{combat_msg}"
                        else:
                            ctx.first_step_msg = f" {humanize_entity_name(ctx.target)} spotted at {next_region}. Preparing to engage."
                    break
            if moved_regions:
                ctx.order.path = []  # PURSUE recalculates each turn
                if len(moved_regions) > 1:
                    ctx.first_step_msg = f" Cavalry charges through {' -> '.join(moved_regions)}."
                else:
                    ctx.first_step_msg = f" Moves to {moved_regions[0]}."
                # Check if caught up
                enemy_m = ctx.world.get_marshal(ctx.target)
                if enemy_m and ctx.marshal.location == enemy_m.location:
                    ctx.first_step_msg += f" {ctx.target} found here!"

        elif ctx.strategic_type == "SUPPORT" and ctx.path:
            steps = min(ctx.movement_range, len(ctx.path))
            moved_regions = []
            for i in range(steps):
                if not ctx.order.path:
                    break
                next_region = ctx.order.path[0]
                enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                if enemies:
                    if not moved_regions:
                        # First step blocked
                        blocked_result = self._handle_first_step_blocked(
                            ctx.marshal, enemies, next_region, ctx.world, ctx.game_state)
                        if blocked_result is not None:
                            return blocked_result
                        # Literal reroute — continue
                        ctx.first_step_msg = f" Adjusting route to avoid {next_region}."
                        if ctx.order.path:
                            next_region = ctx.order.path[0]
                            enemies = ctx.world.get_enemies_in_region(next_region, ctx.marshal.nation)
                            if enemies:
                                break
                        else:
                            break
                    else:
                        break
                move_result = self._executor.execute(
                    {"command": {
                        "marshal": ctx.marshal.name,
                        "action": "move",
                        "target": next_region,
                        "_strategic_execution": True
                    }},
                    ctx.game_state
                )
                if move_result.get("success"):
                    ctx.order.path.pop(0)
                    moved_regions.append(next_region)
                    ctx.capture_tail += _capture_tail(move_result)
                else:
                    break
            if moved_regions:
                if len(moved_regions) > 1:
                    ctx.first_step_msg = f" Cavalry charges through {' -> '.join(moved_regions)}."
                else:
                    ctx.first_step_msg = f" Moves to {moved_regions[0]}."
            # Record arrival if first step reached ally
            ally_m = ctx.world.get_marshal(ctx.target)
            if ally_m and ctx.marshal.location == ally_m.location and ctx.order.arrived_turn is None:
                ctx.order.arrived_turn = ctx.world.current_turn

        # ── SUPPORT already co-located: set arrived_turn immediately ──
        if ctx.strategic_type == "SUPPORT" and ctx.order.arrived_turn is None:
            ally_m = ctx.world.get_marshal(ctx.target)
            if ally_m and ctx.marshal.location == ally_m.location:
                ctx.order.arrived_turn = ctx.world.current_turn
        return _NEXT_STAGE

    @staticmethod
    def _march_arrival_clause(ctx: StrategicCommandContext, joins: bool = False) -> str:
        """S14G-33 (Pre-Deploy S14h part 2, October 26, 2026): the typed
        march's clock, said in the reply - " Arrives in 3 turns." The reply
        printed the road and never the days: the player counted them off the
        route (a three-hop road to Paris read as one march), while the card
        and the desk before the order already said it. ONE arrival law
        (`strategic.march_turns`, the quote's own): the road remaining after
        the first step is `ctx.order.path`; the order's issuing turn's tick is
        skipped and `range` provinces are walked a turn after it, so the end
        turns to the road's end are `march_turns(remaining + range, range)` =
        1 + ceil(remaining / range) - the quote's `march_turns(len(road), range)`
        by construction. '' when the corps arrived on its first step (the
        reply's "Moves to X." already says so).

        S14G-X161: a SUPPORT or a follow says it in the order card's own
        words ("joins him in N turns", `order_confirm_card._clock`) - `joins`
        - and a HOLD with a road to its ground says "Arrives" like a march."""
        remaining = len(getattr(ctx.order, "path", None) or [])
        if remaining <= 0:
            return ""
        from backend.commands.strategic import march_turns
        reach = max(1, int(getattr(ctx, "movement_range", 1) or 1))
        turns = int(march_turns(remaining + reach, reach))
        if joins:
            return f" Joins him in {_plural(turns, 'turn')}."
        return f" Arrives in {_plural(turns, 'turn')}."

    def _strategic_response(self, ctx: StrategicCommandContext):
        """Stage 10 of `_execute_strategic_command`: The reply's road, the
        grounding note (FA-54), the MOVE_TO lines."""
        # ── Build response ────────────────────────────────────────────
        ctx.first_step_msg = f"{ctx.first_step_msg}{ctx.capture_tail}"
        # DDB-44 (Pre-Deploy S13b part 2): where the march's first step stops,
        # the supply it outruns — as a move says it.
        if ctx.first_step_msg.startswith((" Moves to ", " Cavalry charges through ")):
            from backend.commands.movement_executor import (
                campaign_pay_note, camp_leave_note, front_note, supply_warning_line)
            ctx.first_step_msg += supply_warning_line(ctx.world, ctx.marshal)
            # S14E-13: and the Descent camp it leaves, if it leaves one — the
            # stop the march made, from where it began.
            ctx.first_step_msg += camp_leave_note(
                ctx.world, ctx.marshal, [ctx.marshal.location],
                ctx.origin_location)
            # S14E-X67: and the campaign pay the stop draws, if it draws any.
            ctx.first_step_msg += campaign_pay_note(
                ctx.world, ctx.marshal, ctx.marshal.location,
                ctx.origin_location)
            # S14G-7: and the front it stops on - an ally's province whose war
            # a truce of ours leaves running ('' on any other stop).
            ctx.first_step_msg += front_note(
                ctx.world, ctx.marshal, ctx.marshal.location)
            if ctx.departure_msg:
                ctx.first_step_msg += f"\n{ctx.departure_msg}"
        ctx.remaining = len(ctx.order.path) if ctx.order.path else 0
        route_str = " → ".join([ctx.marshal.location] + (ctx.order.path or []))  # LV-19: one arrow

        # FA-54: the strategic route was SILENT about an auto-corrected
        # destination while the tactical route disclosed the identical
        # substitution — the CA8-28 two-routes shape one level down, and
        # `march` is the common verb. Same note, same words, built by the
        # one shared helper so the two routes cannot drift again.
        _ground = destination_grounding_note(
            ctx.parsed_command.get("raw_input"), ctx.target)
        # S14G-11: the guarded ground the road crosses, said after the route
        # (the sentence of a march made anyway, or a "go round"'s note) -
        # '' when the road crosses none or the corps is the AI's.
        _guard_rider = getattr(ctx, "guard_rider", "") or ""

        if ctx.strategic_type == "MOVE_TO":
            if ctx.remaining == 0:
                # Adjacent move — skip redundant route description
                ctx.msg = (f"{ctx.marshal.name} begins march to {ctx.target}."
                       f"{_guard_rider}{ctx.first_step_msg}{_ground}")
            else:
                # S14G-33: and the clock - "Arrives in 3 turns." - after the
                # route and S14G-11's guarded-ground rider (which stays the
                # sentence right after "Route:"), before the first step.
                ctx.msg = (f"{ctx.marshal.name} begins march to {ctx.target}. "
                       f"Route: {route_str}.{_guard_rider}"
                       f"{self._march_arrival_clause(ctx)}"
                       f"{ctx.first_step_msg}{_ground}")
            # T0-C (CMDFEEL-1): the second leg, named.
            ctx.msg += self._arrival_leg_clause(ctx)
            # S14G-2: the aggressive man's interrupt, said at the order.
            ctx.msg += _aggressive_interrupt_clause(ctx.world, ctx.marshal, ctx.order)
        elif ctx.strategic_type == "PURSUE":
            enemy_m = ctx.world.get_marshal(ctx.target)
            # NPC-5: the acceptance line must not tell the player where the
            # quarry actually is — only where his own scouts last saw him.
            # NPC-12: and it must spell his name the way every other surface
            # does ("Archduke Charles"), not as the internal key.
            # FA-S17-9: quote the sighting the road was plotted from, never
            # a re-resolution taken after the first step has already moved us.
            loc = ctx.pursue_sighted_at if self.PURSUIT_QUOTES_THE_SIGHTING else None
            if not loc:
                loc = (self._pursue_known_location(ctx.world, ctx.marshal, enemy_m)
                       or "unknown")
            ctx.msg = (f"{ctx.marshal.name} pursues {humanize_entity_name(ctx.target)} "
                   f"(at {loc}).{_guard_rider}{ctx.first_step_msg}")
            _upgraded = (bool(ctx.parsed_command.get("attack_on_arrival"))
                         and str((ctx.parsed_command.get("command") or {}).get("action") or "") == "attack")
            if THE_PURSUIT_STATES_ITS_TERMS and _upgraded:
                # NPC-D4: the upgrade announces what it IS — a standing
                # order with a pace, a road, an interrupt and a lapse.
                from backend.commands.strategic import march_turns
                _steps = len(ctx.order.path or [])
                _turns = march_turns(_steps, ctx.movement_range) if _steps else 0
                _pace = (f"{ctx.movement_range} province"
                         f"{'s' if ctx.movement_range != 1 else ''} a turn")
                _road = (f" — about {_turns} turn{'s' if _turns != 1 else ''} to {loc}"
                         if _turns and loc != "unknown" else "")
                ctx.msg += (f" A standing order, not a single attack: he closes {_pace}"
                        f"{_road}, attacks on arrival, may be diverted by an "
                        f"interrupt, and stands down if intelligence on him lapses. "
                        f"'{ctx.marshal.name}, cancel' recalls him.")
            else:
                # S14G-X13: the typed PURSUE of an aggressive man is the same
                # standing order the interrupt drops — said here as at every
                # other order (the upgraded line above names it in its own words).
                ctx.msg += _aggressive_interrupt_clause(ctx.world, ctx.marshal, ctx.order)
        elif ctx.strategic_type == "HOLD":
            hold_loc = ctx.target or ctx.marshal.location
            # A HOLD is a STANDING order, and the CR-5 rider-(d)
            # verbatim quote rides beside it — measured, `Soult, hold
            # Mainz` printed `Soult will hold Maine. Marching to Maine.
            # "Soult, hold Mainz."`, the player's own words and the
            # substituted province contradicting each other in one
            # sentence.
            # S14G-X161: and the clock of the road to its ground, after the
            # guarded-ground rider, before the first step ('' with no road).
            ctx.msg = (f"{ctx.marshal.name} will hold {hold_loc}.{_guard_rider}"
                   f"{self._march_arrival_clause(ctx)}{ctx.first_step_msg}"
                   + ("" if (ctx._hold_placed_by_the_game)
                      else destination_grounding_note(
                          ctx.parsed_command.get("raw_input"), hold_loc))
                   # CC-4 / D8: the watch, and its warnings.
                   + (getattr(ctx, "contingency_note", "") or "")
                   # S14G-2: the aggressive man's interrupt, said at the order.
                   + _aggressive_interrupt_clause(ctx.world, ctx.marshal, ctx.order))
        elif ctx.strategic_type == "SUPPORT" and getattr(ctx.order, "standing_follow", False):
            # AO (October 17, 2026): the SUPPORT that stands — the follow.
            ally_m = ctx.world.get_marshal(ctx.target)
            loc = ally_m.location if ally_m else "unknown"
            shown_ally = humanize_entity_name(ctx.target)
            # S14G-X161: and the clock of the road to him (the card's words).
            ctx.msg = (f"{ctx.marshal.name} follows {shown_ally} (at {loc})."
                       f"{_guard_rider}{self._march_arrival_clause(ctx, joins=True)}"
                       f"{ctx.first_step_msg}"
                       f" {ctx.marshal.name} marches where {shown_ally} marches and to his "
                       f"guns, turn after turn; the order stands until you cancel it or "
                       f"{shown_ally} leaves the field.")
            # S14G-2: the aggressive man's interrupt, said at the order.
            ctx.msg += _aggressive_interrupt_clause(ctx.world, ctx.marshal, ctx.order)
            if getattr(ctx.marshal, 'fortified', False):
                ctx.msg += (
                    f"\n\nBerthier: \"Sire, {ctx.marshal.name} is ordered to follow {ctx.target} "
                    f"but is fortified — he cannot march from his works. Consider unfortifying.\""
                )
        elif ctx.strategic_type == "SUPPORT":
            ally_m = ctx.world.get_marshal(ctx.target)
            loc = ally_m.location if ally_m else "unknown"
            # NPC-12: the SUPPORT sibling four lines below the PURSUE line —
            # the exact pair a source-grep pin could not tell apart, and the
            # reason the previous fix of this class left this one raw. (An
            # ally's location is our own intelligence; no fog arm needed.)
            # S14G-X161: and the clock of the road to him (the card's words).
            ctx.msg = (f"{ctx.marshal.name} moves to support "
                   f"{humanize_entity_name(ctx.target)} (at {loc})."
                   f"{_guard_rider}{self._march_arrival_clause(ctx, joins=True)}"
                   f"{ctx.first_step_msg}")
            # W6-4 §6.3: confirm the standing-orders doctrine — a SUPPORT
            # order authorizes even a literal marshal to march to the guns.
            # CA9-F8 (the COPY half; the mechanic is out of scope and
            # untouched). W6-4 §6.3 confirms the standing-orders doctrine,
            # but the code scopes it THREE ways and this sentence stated it
            # flat:
            #   1. the Grouchy Rule reads the order only when its target is
            #      the battle's PRIMARY — the man leading. Ney fighting as
            #      somebody else's reinforcement does not count, which is
            #      the one refusal in the played campaign that WAS this
            #      defect (T6/Tyrol).
            #   2. arrival is still a roll: the order buys a lower
            #      threshold and a bonus on the score, not a guarantee.
            #   3. the order auto-completes the first turn the ally is
            #      safe, unless the player named a duration.
            ctx.msg += (
                f" {ctx.marshal.name} holds your written order: when {ctx.target} "
                f"leads a battle within reach, he will march to the guns."
            )
            # S14G-3 (Pre-Deploy S14h part 1, October 26, 2026): the reply says
            # what the order DOES — he goes to the ally now and stays only while
            # the ally is in danger, the order lapsing of itself once he is out
            # of it ("name a duration" holds him to it; "follow" keeps him at
            # his side). It used to say only that the order lapses, and a
            # supporter far from his ally followed him home across Europe.
            # ONE helper (`strategic.support_terms_clause`): the quote reads it.
            ctx.msg += _support_terms_clause(
                ctx.marshal.name, ctx.target,
                timed=bool(ctx.condition and getattr(ctx.condition, "max_turns", None)))
            # S14G-2: the aggressive man's interrupt, said at the order.
            ctx.msg += _aggressive_interrupt_clause(ctx.world, ctx.marshal, ctx.order)
            # A-M3: Berthier advisory — fortified/square marshal cannot reinforce
            if getattr(ctx.marshal, 'fortified', False):
                ctx.msg += (
                    f"\n\nBerthier: \"Sire, {ctx.marshal.name} is ordered to support {ctx.target} "
                    f"but is fortified — they cannot march to reinforce from their current "
                    f"position. Consider unfortifying, or rely on the co-location coordination bonus.\""
                )
            elif ctx.was_in_square:
                # FA-N57: the CONSEQUENCE, not the old sentence on the captured
                # state — "they cannot march to reinforce" (he can) and
                # "consider breaking square first" (it is already broken) are
                # both false once the auto-break above has run.
                ctx.msg += (
                    f"\n\nBerthier: \"Sire, {ctx.marshal.name} has broken square to take up "
                    f"the order — he marches to {ctx.target}'s aid, but the anti-cavalry "
                    f"formation is gone.\""
                )
        else:
            ctx.msg = f"{ctx.marshal.name} received the order to {order_verb_display(ctx.strategic_type)}.{ctx.first_step_msg}"
        # Row IC (IC-9): a literal man's march, pursuit or support may carry
        # if-thens too — said at the order, as the hold says its own above.
        if ctx.strategic_type != "HOLD":
            ctx.msg += (getattr(ctx, "contingency_note", "") or "")
        return _NEXT_STAGE

    def _strategic_cost_and_reply(self, ctx: StrategicCommandContext):
        """Stage 11 of `_execute_strategic_command`: The condition echoed
        (CR-7-4), the order priced (SR-2e), the acknowledgement, the reply."""
        # CR-7-4 item 6 — THE ECHO. The confirmation used to be byte-identical
        # across six different conditions (this block named four and was
        # appended where the player never read it); it now names EVERY
        # accepted condition from the ONE sentence the Strategic Ledger
        # renders (`condition_grammar.describe_condition`), and says how a
        # clause was read ("'for three turns' read as for 3 turns") or that
        # it could not be ("'unless attacked' is not a clause I can hold").
        cond_str = ""
        if ctx.condition:
            from backend.ai.condition_grammar import describe_condition
            described = describe_condition(ctx.condition)
            if described:
                cond_str = f" ({described})"
        _condition_notes = [str(n) for n in (ctx.parsed_command.get("condition_notes") or []) if n]
        if _condition_notes:
            cond_str += " Berthier: \"" + ". ".join(_condition_notes) + ".\""

        # Strategic commands cost 2 actions (1 for literal — they follow orders efficiently)
        # Auto-upgrades (e.g., attack→PURSUE) cost 1 (player didn't ask for strategic)
        # NP-1: 1 for the sovereign — his orders are the player's own will
        # (NAPOLEON_SPEC §4.2; matches the executor.py pre-check).
        is_literal = getattr(ctx.marshal, 'personality', '') == 'literal'
        is_sovereign = getattr(ctx.marshal, 'is_sovereign', False)
        is_auto_upgrade = ctx.parsed_command.get("auto_upgrade", False)
        # NP-V: single source on the marshal (GR1).
        # SR-2e: the order's type prices it (a SUPPORT is one action).
        strategic_cost = ctx.marshal.strategic_order_ap(
            auto_upgrade=bool(is_auto_upgrade), order_type=ctx.strategic_type)

        # W6-5 The Literal Doctrine (§7.2.2 + §7.2.5): a literal marshal
        # acknowledges by quoting the order's own words (the verbatim text
        # already rides order.original_command — rider-(d) substrate), and
        # the precision reward is captioned so the discount reads as
        # doctrine, not accounting.
        # Row IC, Session 4 (IC-13): the man whose line this is — so it is
        # never one of his last three (`said_lately`). A French marshal only.
        _man = ctx.marshal if ctx.marshal.nation == ctx.world.player_nation else None
        _in_list = bool(isinstance(ctx.command, dict) and ctx.command.get("_in_a_list")) \
            and _man is not None
        _has_lines = bool(list(getattr(ctx.order, "if_thens", None) or []))
        _list_voices = []
        if is_literal:
            from backend.game_logic.marshal_voice import literal_ack
            original = getattr(ctx.order, "original_command", "") or ""
            # Given EXACT orders he answers with his own "exact" line (below —
            # the line his read-back showed); the verbatim quote is not said too.
            if original and not (_has_lines and _man is not None):
                _lit = literal_ack(original, int(ctx.world.current_turn), marshal=_man)
                if _in_list:
                    _list_voices.append({"speaker": _man.name, "says": _lit})
                else:
                    ctx.msg += " " + _lit
            if not is_auto_upgrade:
                ctx.msg += (f" (1 action — {ctx.marshal.name} executes precise orders "
                        f"with fewer couriers.)")
        else:
            # Marshal Voice Tier 1 (position 9): aggressive/cautious
            # marshals answer a standing order in their own register —
            # the seam the literal has owned since W6-5. Deterministic
            # rotation (GR6), display-only, player marshals only (the AI
            # issues orders through internal paths that skip this
            # message builder anyway).
            from backend.game_logic.marshal_voice import personality_ack
            _ack = personality_ack(
                getattr(ctx.marshal, "personality", ""), ctx.strategic_type,
                int(ctx.world.current_turn), len(str(ctx.target or "")),
                marshal_name=ctx.marshal.name, marshal=_man)
            if _ack and ctx.marshal.nation == ctx.world.player_nation:
                if _in_list:
                    _bare = _ack.strip()
                    if len(_bare) >= 2 and _bare[0] == '"' and _bare[-1] == '"':
                        _bare = _bare[1:-1]
                    _list_voices.append({"speaker": ctx.marshal.name, "says": _bare})
                else:
                    ctx.msg += f" {ctx.marshal.name}: {_ack}"
            # NP-1: the sovereign's discount is captioned like the
            # literal's, so 1 AP reads as doctrine, not accounting.
            if is_sovereign and not is_auto_upgrade:
                ctx.msg += " (1 action — the Emperor commands in his own name.)"
            if ctx.strategic_type == "HOLD" and strategic_cost == 2:
                # PF-6: a tactical-sounding "hold your ground" is upgraded
                # to a 2-AP standing strategic HOLD for a non-literal
                # marshal. Announce the upgrade inline (the V2-58 pricing
                # stands — do NOT re-price) and name the 1-AP tactical
                # alternative so the player can opt out.
                ctx.msg += (" (2 actions — a standing strategic order to hold this "
                        "ground turn after turn. For a single-turn tactical "
                        "hold, order 'defend' for 1 action.)")

        _reply = {
            "success": True,
            "message": ctx.msg + cond_str,
            "strategic_order": True,
            "strategic_type": ctx.strategic_type,
            "target": ctx.target,
            "path": ctx.order.path,
            "remaining_regions": ctx.remaining,
            "variable_action_cost": strategic_cost,
        }
        if ctx.first_step_attack_result is not None:
            from backend.commands.strategic import _carry_combat_fields
            _carry_combat_fields(_reply, ctx.first_step_attack_result)
        # Row IC, Session 4 (IC-13; the review): a man who follows orders to
        # the letter, GIVEN exact orders (if-thens), says the line the read-back
        # showed him saying (`own_voice` "exact") — said here, so it is the same
        # line and it is remembered. The verbatim quote of the order above is
        # the staff's sentence; this is his.
        try:
            if (is_literal and _man is not None
                    and list(getattr(ctx.order, "if_thens", None) or [])):
                from backend.game_logic import own_voice as _own_voice
                _said = _own_voice.speak(ctx.world, _man, "exact")
                if _said:
                    _reply["voices"] = [{"speaker": _man.name, "says": _said}]
            if _list_voices:
                _reply["voices"] = list(_reply.get("voices") or []) + _list_voices
        except Exception as exc:
            from backend.errors import report as _report_error
            _report_error(exc, "strategic_executor: the exact order's voice")
        return _reply

    def _handle_strategic_objection_response(
        self,
        marshal,
        command: Dict,
        parsed_command: Dict,
        response: str,
        world,
        game_state: Dict,
        path: List[str],
        target: str,
        strategic_type: str
    ) -> Optional[Dict]:
        """
        Handle player's response to a strategic objection.

        Args:
            marshal: The objecting marshal
            command: Original command dict
            parsed_command: Parsed command dict
            response: "proceed", "preferred", or "compromise"
            world: WorldState
            game_state: Full game state dict
            path: Calculated path for movement
            target: Target of the order
            strategic_type: "HOLD", "PURSUE", "MOVE_TO", "SUPPORT"

        Returns:
            Result dict or None to continue normal processing
        """
        from backend.models.marshal import StrategicOrder, StrategicCondition

        # Get trust and preferred/compromise data from command
        preferred_action = command.get("preferred_action")
        compromise_data = command.get("compromise")
        personality = getattr(marshal, 'personality', 'balanced')

        # V2: Read scaled trust values from the stored objection data
        v2_insist_penalty = command.get("v2_insist_penalty", -10)
        v2_trust_gain = command.get("v2_trust_gain", 3)
        v2_compromise_gain = command.get("v2_compromise_gain", COMPROMISE_TRUST_GAIN)

        if response == "proceed":
            # ═══════════════════════════════════════════════════════════
            # PROCEED (insist): Execute original order, V2 scaled penalty
            # ═══════════════════════════════════════════════════════════
            if hasattr(marshal, 'modify_trust'):
                marshal.modify_trust(v2_insist_penalty)

            # Continue with normal strategic order creation
            # Return None to let flow continue
            return None

        elif response == "preferred":
            # ═══════════════════════════════════════════════════════════
            # PREFERRED (trust): Execute marshal's action, V2 scaled gain, 1 AP
            #
            # WO-21: the credit used to be applied HERE, above every bail
            # below it, so a press that executed nothing still paid the
            # marshal. It now fires only on the arm that actually resolves
            # — the same shown=applied law every other channel obeys.
            # ═══════════════════════════════════════════════════════════
            pref_action = (preferred_action or {}).get("action")
            pref_target = (preferred_action or {}).get("target")
            pref_strategic_type = (preferred_action or {}).get("strategic_type")

            if not pref_action or pref_action == "cancel":
                # ═══════════════════════════════════════════════════════
                # WO-21 — TRUSTING A MARSHAL WHO PROPOSED NOTHING means the
                # order is not issued. That is the only coherent reading of
                # a button the client renders unconditionally ("Trust X's
                # Judgment", objection_dialog.gd), and it is exactly what
                # the relationship-SUPPORT arm already spells out in words
                # — its preferred entry carries `"action": "cancel"`.
                #
                # NOT routed through `_execute_cancel`: there is nothing to
                # cancel. The objection returns from
                # `_execute_strategic_command` BEFORE the StrategicOrder is
                # constructed, so a real cancel would either no-op or —
                # worse — cancel an UNRELATED standing order and charge its
                # own -3 trust. It is a decline to issue, and it says so.
                #
                # Before this slice both shapes fell through to the tactical
                # dispatch and returned raw internal text ("Unknown action:
                # None" / "Unknown action: cancel") having already banked
                # the trust and charged nothing.
                # ═══════════════════════════════════════════════════════
                if hasattr(marshal, 'modify_trust'):
                    marshal.modify_trust(v2_trust_gain)
                _display = get_strategic_display(strategic_type or "order")
                return {
                    "success": True,
                    "message": (f"{marshal.name} is spared the order — the "
                                f"{_display} order is not issued."),
                    "variable_action_cost": 1,
                    "trust_change": v2_trust_gain,
                    "order_cleared": True,
                }

            if pref_strategic_type:
                # Preferred is another strategic command (PURSUE)
                new_parsed = {
                    "command": {
                        "marshal": marshal.name,
                        "action": pref_action,
                        "target": pref_target,
                        "objection_response": "preferred",  # L2 fix: skip re-evaluation
                        "_objection_answered": True,  # SFR-D22: ... and stage 7's answer handler
                    },
                    "is_strategic": True,
                    "strategic_type": pref_strategic_type,
                }
                result = self._execute_strategic_command(new_parsed, new_parsed["command"], game_state)
                if result:
                    result["variable_action_cost"] = 1
                    # WO-21: credit only what executed.
                    if result.get("success") and hasattr(marshal, 'modify_trust'):
                        marshal.modify_trust(v2_trust_gain)
                        result["trust_change"] = v2_trust_gain
                return result

            else:
                # Preferred is tactical (attack, stance, drill, fortify)
                tactical_cmd = {
                    "marshal": marshal.name,
                    "action": pref_action,
                    "target": pref_target,
                }
                # Use _execute_post_objection to bypass re-entrant objection checks
                parsed_for_post = {"command": tactical_cmd}
                # WO-37: `charge_ap=False` — the trust arm is priced at 1 AP
                # on the button, and the caller charges it. Letting the
                # dispatch ALSO charge the action's own cost took 2 AP for a
                # preferred `drill` and 3 for a preferred `fortify`, while
                # `action_info` reported 1.
                result = self._executor._execute_post_objection(
                    parsed_for_post, game_state, marshal.name, charge_ap=False)
                result["variable_action_cost"] = 1
                # WO-21: credit only what executed.
                if result.get("success") and hasattr(marshal, 'modify_trust'):
                    marshal.modify_trust(v2_trust_gain)
                    result["trust_change"] = v2_trust_gain
                return result

        elif response == "compromise":
            # ═══════════════════════════════════════════════════════════
            # COMPROMISE: Execute modified order, V2 flat +3, 2 AP
            #
            # WO-21: same law as the trust arm — the credit moves below
            # every bail. There are TWO here, and the row named neither:
            # "No compromise available" (reachable before this slice
            # whenever the option list had no preferred entry, because the
            # lift was positional) and "No safe path available", which is
            # reachable on any cautious safe-path compromise when the
            # pathfinder finds nothing. Both used to keep the +3.
            # ═══════════════════════════════════════════════════════════
            if not compromise_data:
                return {
                    "success": False,
                    "message": "No compromise available",
                    "variable_action_cost": 0,
                }

            # Build modified strategic order based on compromise type: the
            # Ney HOLD compromise (a timed hold), the Davout PURSUE compromise
            # (auto-cancel below a ratio). CC-X7: the condition the player
            # TYPED is kept and the agreed term merged with it, whichever
            # comes first — it was discarded (Insist kept it, Compromise did
            # not).
            typed = typed_condition(parsed_command)
            condition = merge_agreed_term(typed, compromise_data)

            # Davout (cautious) compromise: safe path for MOVE_TO, HOLD, SUPPORT
            if compromise_data.get("safe_path"):
                # Recalculate path avoiding enemies
                # MOVE_TO and HOLD use weighted pathfinding for terrain-aware routes
                # [7A-4] Fog-aware: only avoid visible enemies
                from backend.models.intel import FULL, PARTIAL
                enemy_occupied = set()
                for rn in world.regions:
                    intel = world.get_region_intel(rn)
                    if intel.visibility in (FULL, PARTIAL):
                        if world.get_enemies_in_region(rn, marshal.nation):
                            enemy_occupied.add(rn)

                dest = path[-1] if path else target
                use_weighted = (strategic_type in ("MOVE_TO", "HOLD"))
                import backend.commands.strategic as _road
                # FA slice 5: the compromise route prefers a lawful
                # corridor and must avoid what the marshal objected to.
                safe_path, _ = _road.plot_route(
                    world, marshal, dest, use_weighted=use_weighted,
                    avoid_regions=list(enemy_occupied), avoid_is_law=True)
                if safe_path:
                    path = list(safe_path)
                else:
                    return {
                        "success": False,
                        "message": "No safe path available",
                        "variable_action_cost": 0,
                    }

            # WO-21: the compromise is real and about to be issued — NOW
            # the marshal is paid. Every bail above this line used to keep
            # the credit.
            if hasattr(marshal, 'modify_trust'):
                marshal.modify_trust(v2_compromise_gain)

            # Create the modified strategic order — CC-X7: the ONE
            # constructor (the 12-kwarg copy here ate CR-7-6's arrival object
            # once and AO's `standing_follow` until this slice).
            order = order_from_parsed(
                parsed_command, strategic_type=strategic_type, target=target,
                target_type=command.get("target_type", "region"), world=world,
                path=path, condition=condition,
                snapshot=parsed_command.get("target_snapshot_location"),
                objection_resolved=True)
            marshal.last_combat_result = None  # CR-7-4 item 5 (see the primary site)

            # Apply the order
            marshal.strategic_order = order
            clear_order_bound_interrupt(marshal)  # NPC-2

            # For HOLD, set holding position
            if strategic_type == "HOLD":
                hold_location = target or marshal.location
                if marshal.location == hold_location:
                    if personality == "literal":
                        marshal.holding_position = True
                        marshal.hold_region = hold_location

            # ── Execute first step immediately (same as normal strategic path) ──
            # Without this, compromise orders lose a turn sitting idle.
            first_step_msg = ""
            capture_tail = ""
            if order.path:
                movement_range = getattr(marshal, 'movement_range', 1)
                steps = min(movement_range, len(order.path))
                moved_regions = []
                for _i in range(steps):
                    if not order.path:
                        break
                    next_region = order.path[0]
                    enemies = world.get_enemies_in_region(next_region, marshal.nation)
                    if enemies:
                        if not moved_regions:
                            blocked_result = self._handle_first_step_blocked(
                                marshal, enemies, next_region, world, game_state)
                            if blocked_result is not None:
                                return blocked_result
                            first_step_msg = f" Adjusting route to avoid {next_region}."
                            if order.path:
                                next_region = order.path[0]
                                enemies = world.get_enemies_in_region(next_region, marshal.nation)
                                if enemies:
                                    break
                            else:
                                break
                        else:
                            break
                    move_result = self._executor.execute(
                        {"command": {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": next_region,
                            "_strategic_execution": True,
                        }},
                        game_state
                    )
                    if move_result.get("success"):
                        order.path.pop(0)
                        moved_regions.append(next_region)
                        capture_tail += _capture_tail(move_result)
                    else:
                        break
                if moved_regions:
                    if len(moved_regions) > 1:
                        first_step_msg = f" Cavalry charges through {' -> '.join(moved_regions)}."
                    else:
                        first_step_msg = f" Moves to {moved_regions[0]}."

                # SUPPORT: if first step reached ally, record arrival
                if strategic_type == "SUPPORT":
                    ally = world.get_marshal(target)
                    if ally and marshal.location == ally.location and order.arrived_turn is None:
                        order.arrived_turn = world.current_turn

            # Build success message — CC-X7: it names the AGREED term (read
            # off the compromise, not the merged condition, so a typed timer
            # under a safe-path compromise is not reported as the bargain) and
            # the typed condition kept beside it.
            first_step_msg = f"{first_step_msg}{capture_tail}"
            agreed_turns = compromise_data.get("max_turns")
            if agreed_turns:
                if strategic_type == "SUPPORT":
                    # CC-X18: a FOLLOW kept its standing through the rebuild
                    # now, and the reply says which order it is.
                    verb = ("follow" if parsed_command.get("standing_follow")
                            else "support")
                    msg = f"{marshal.name} agrees to {verb} {target} for {agreed_turns} turns."
                elif strategic_type == "HOLD":
                    msg = f"{marshal.name} agrees to hold position for {agreed_turns} turns."
                else:
                    msg = (f"{marshal.name} agrees to carry out the order for "
                           f"{_plural(int(agreed_turns), 'turn')}.")
            elif compromise_data.get("auto_cancel_below_ratio"):
                msg = f"{marshal.name} will pursue cautiously, breaking off if odds turn against us."
            elif compromise_data.get("safe_path"):
                msg = f"{marshal.name} will take a safer route to {target}."
            else:
                msg = f"{marshal.name} agrees to the compromise."
            if typed is not None:
                import dataclasses
                from backend.ai.condition_grammar import describe_condition
                echoed = typed
                if (agreed_turns and typed.max_turns is not None
                        and int(typed.max_turns) >= int(agreed_turns)):
                    # A typed timer the agreed one outruns is not said as if
                    # it still bound him ("for 5 turns" under a 3-turn term).
                    echoed = dataclasses.replace(typed, max_turns=None)
                kept = describe_condition(echoed)
                if kept:
                    merged_term = (agreed_turns
                                   or compromise_data.get("auto_cancel_below_ratio"))
                    suffix = (", whichever comes first"
                              if merged_term and "whichever comes first" not in kept
                              else "")
                    msg += f" Your condition stands — {kept}{suffix}."
            msg += first_step_msg

            return {
                "success": True,
                "message": msg,
                "strategic_order_created": True,
                "strategic_type": strategic_type,
                "target": target,
                "path": order.path,  # Updated path after first-step movement
                # SR-2e: the compromise is the same order, modified — it is
                # charged the order's own price (a SUPPORT is one action),
                # the figure its button quotes (`_build_strategic_options`).
                "variable_action_cost": int(marshal.strategic_order_ap(
                    order_type=strategic_type)),
                "trust_change": v2_compromise_gain,
                "compromise_applied": True,
            }

        # Unknown response
        return {
            "success": False,
            "message": f"Unknown objection response: {response}",
            "variable_action_cost": 0,
        }

    def _inferred_first_step_gate(self, marshal, enemy, game_state) -> Optional[Dict]:
        """CR-5 Phase 4 (COMMAND_ROBUSTNESS_SPEC §6.3c): the fortification-aware
        bad-odds gate for the two first-step PURSUE auto-attack seams that
        ``_handle_first_step_blocked`` does NOT cover — the enemy CO-LOCATED at
        order creation, and the move-failed-at-target case. Phase 3 gated the
        per-turn processor + the first-step-BLOCKED path; these two creation-turn
        seams produced an ungated assault the moment a tagged order became
        reachable (Phase 4). Mirrors ``_handle_first_step_blocked``'s aggressive
        branch and the per-turn ``_inferred_attack_gate``: single-source odds via
        ``inferred_attack_favorable``, single-source copy via
        ``describe_inferred_bad_odds``.

        Returns a one-modal ``contact_bad_odds`` interrupt when a
        delegation-inferred order would give battle to a dug-in superior force,
        else None (favorable odds, OR an explicit/untagged order — the player
        named the attack, so it stays gate-free)."""
        order = getattr(marshal, "strategic_order", None)
        if order is None or not getattr(order, "delegation_inferred", False):
            return None
        from backend.commands.objection_v2 import inferred_attack_favorable
        if inferred_attack_favorable(marshal, enemy, game_state):
            return None
        from backend.commands.delegation import describe_inferred_bad_odds
        world = game_state.get("world") if isinstance(game_state, dict) else None
        if world is not None:
            # Track contact so the per-turn same-enemy suppression also covers a
            # gate-produced interrupt (mirrors _inferred_attack_gate).
            order.last_contact_enemy = enemy.name
            order.last_contact_turn = world.current_turn
        # The marshal is AT the enemy (co-located / move-failed), so "go_around"
        # is nonsensical — it would empty-reroute and loop back into this gate.
        marshal.pending_interrupt = {
            # The frontend answers the interrupt via /strategic_response and reads
            # the marshal from response.pending_interrupt (this stored dict) on the
            # synchronous first-step path; without it the popup sends "Marshal" and
            # handle_response 404s. (CR-5 audit fix, July 7 2026.)
            "marshal": marshal.name,
            "interrupt_type": "contact_bad_odds",
            "enemy": enemy.name,
            "location": marshal.location,
            "is_first_step": True,
            "options": ["attack_anyway", "hold_position", "cancel_order"],
        }
        # PC-8: the marshal's read stays solo; Berthier names the muster.
        gate_msg = describe_inferred_bad_odds(
            marshal.name, enemy.name,
            self._executor._combat._bad_odds_muster_note(
                marshal, enemy, world))
        # FA-N60: the stored ask carries its own line.
        marshal.pending_interrupt["message"] = gate_msg
        return {
            "success": True,
            "requires_input": True,
            "pending_interrupt": marshal.pending_interrupt,
            "message": gate_msg,
            "strategic_order": True,
            "strategic_type": order.command_type,
            "first_step_interrupt": True,
            # Match the sibling first-step interrupts (order issued, 1 AP charged
            # explicitly — never rely on the reissued base action's cost mapping).
            "variable_action_cost": 1,
        }

    def _first_step_refusal(self, marshal, refusal: Dict, enemy_name: str,
                            world=None) -> Dict:
        """FA-20 (slice 3, Sept 4 2026): a strategic attack the executor
        REFUSED at the order's FIRST step ends the order it just created.

        The order was assigned before the first step executed, and the
        aggressive arm returned the raw refusal dict without clearing it —
        so the player read an honest refusal, 0 AP, while a MOVE_TO stood on
        the marshal (listed in the Orders ledger) and fired at the next end
        turn into the FA-14 phantom battle. The literal arm always cleared;
        this is that discipline for every arm.
        """
        from backend.commands.strategic import (
            attack_was_refused, refusal_keys, refusal_reason)
        assert attack_was_refused(refusal) or refusal.get("success") is False
        _order = marshal.strategic_order
        marshal.strategic_order = None
        clear_order_bound_interrupt(marshal)  # NPC-2
        if world is not None and _order is not None:
            # Review round (R1-F6): "ordered to move to London" was logged
            # BEFORE the first step and survived the refusal.
            from backend.commands.strategic import retract_order_log
            retract_order_log(world, marshal.name, _order.command_type)
        marshal.holding_position = False
        marshal.hold_region = ""
        return {
            "success": False,
            "message": (f"{marshal.name} cannot engage {_shown_name(enemy_name)} — "
                        f"{refusal_reason(refusal)} No order stands."),
            "order_cleared": True,
            "first_step_blocked": True,
            "attack_refused": True,
            "variable_action_cost": 0,
            **refusal_keys(refusal),
        }

    def _handle_first_step_blocked(self, marshal, enemies, blocked_region,
                                   world, game_state) -> Optional[Dict]:
        """
        Handle enemy blocking path on first step of strategic command.

        Personality-based response:
        - AGGRESSIVE: Auto-attack if odds >= 0.7 — the deed is his: the
          muster at the battle's head, the deed named in the reply and the
          log, a laurel and +2 trust on a win, −5 trust on a loss
          (S14E-D1 as RE-RULED by the user, October 25, 2026); below 0.7
          the bad-odds ask
        - CAUTIOUS / BALANCED / LOYAL: Always ask (the muster shown, S14E-X1)
        - LITERAL: Silently reroute

        Returns:
            Dict with interrupt data if player input needed, None if handled automatically
        """
        personality = getattr(marshal, 'personality', 'balanced')
        order = marshal.strategic_order
        # CR-7-6: the named quarry when he stands among the blockers.
        from backend.commands.strategic import pick_contact_enemy
        enemy = pick_contact_enemy(order, enemies)

        # FA-15 / FA-20 (slice 3, Sept 4 2026): the executor's own crossing
        # predicate, asked BEFORE any personality arm. The cautious arm used
        # to ASK "Enemy at London. How shall I proceed?" and offer an
        # 'attack' the executor would refuse; the aggressive arm attacked,
        # was refused, and left the order standing. A shore the executor
        # refuses ends the order here, at 0 AP, with the reason.
        from backend.commands.strategic import (
            strike_crossing_verdict, verdict_as_refusal)
        _verdict = strike_crossing_verdict(world, marshal, blocked_region)
        if _verdict is not None:
            return self._first_step_refusal(
                marshal, verdict_as_refusal(_verdict), enemy.name, world)

        # DDB-20 (Pre-Deploy S13b part 2): a SUPPORT whose next step is the
        # supported marshal's own contested field stays standing at the
        # approach and joins his next attack as a reinforcement (the
        # muster's "marches under your written support order"). It was
        # cleared at contact for 1 AP, so the next muster read him "awaits
        # explicit orders" again (diplomacy-first #11).
        from backend.commands import strategic as _strategic_seams
        _ally = (world.get_marshal(order.target)
                 if order is not None and order.command_type == "SUPPORT" else None)
        # Row BA, BA-4 (the approach rule): and where the corps that bars the
        # step stands within the friend's own reach — the very corps he is to
        # attack. No question is raised: before it, Murat's order to support
        # Ney stopped on "Mack blocks the path at Swabia. Odds unfavorable."
        if _strategic_seams.support_stands_at_approach(order, _ally, blocked_region, world):
            order.path = []
            _strategic_seams.the_clock_starts_at_the_approach(order, world)
            return {
                "success": True,
                "message": (f"{marshal.name} stands at {marshal.location}, at the "
                            f"approach to {blocked_region} — he joins "
                            f"{_shown_name(_ally.name)}'s next attack there."),
                "order_status": "continues",
                "first_step_blocked": True,
                "variable_action_cost": 1,
            }

        if personality == "literal":
            # Silently reroute around ALL enemy regions.
            # NPC-5 companion (not in the filed row, found by the recon pass):
            # `target_snapshot_location` is None for EVERY pursue
            # (strategic_parser: "PURSUE tracks dynamically"), so this branch
            # is the live read again — it both pathfinds the reroute and
            # PRINTS the province below. Left alone, the reroute would
            # silently re-aim at the live province the fix above stopped
            # aiming at. An ALLY's location is our own intelligence, so the
            # helper returns it unchanged for SUPPORT.
            from backend.commands.strategic import resolve_order_destination
            destination = resolve_order_destination(world, marshal, order)
            # F5 fix: if the blocked region IS the destination, the marshal has
            # reached the contested objective — rerouting to "avoid" the very place
            # it was ordered to march to is self-contradictory ("march to Swabia ...
            # Adjusting route to avoid Swabia") and left the marshal stuck in place.
            # A literal marshal stops at contact and reports instead of improvising.
            if blocked_region == destination:
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2
                marshal.holding_position = False
                marshal.hold_region = ""
                return {
                    "success": True,
                    "message": (f"{marshal.name} reaches the approach to {destination}, "
                                f"but {_shown_name(enemy.name)}'s forces hold it. Orders complete — "
                                f"awaiting instructions to attack or hold."),
                    "order_cleared": True,
                    "first_step_blocked": True,
                    "variable_action_cost": 1,
                }
            # [7A-5] Note: literal reroute is REACTIVE (marshal already encountered
            # enemy on their path). Rerouting around known contacts is legitimate
            # even without fog visibility. The fog-aware fix applies to proactive
            # avoidance (cautious initial path planning), not reactive rerouting.
            enemy_regions = [
                rn for rn in world.regions
                if world.get_enemies_in_region(rn, marshal.nation)
            ]
            # MOVE_TO and HOLD use weighted pathfinding for terrain-aware rerouting
            use_weighted = (order.command_type in ("MOVE_TO", "HOLD"))
            import backend.commands.strategic as _road
            # FA slice 5: a reroute prefers a lawful corridor and must
            # still AVOID what it fled (it used to be terrain-only).
            new_path, _ = _road.plot_route(
                world, marshal, destination, use_weighted=use_weighted,
                avoid_regions=enemy_regions, avoid_is_law=True)
            if new_path:
                order.path = list(new_path)
                # Return None — handled automatically, continue with normal flow
                return None  # Caller will set first_step_msg for reroute
            else:
                # No alternate route — break order (paired hold-clear, same as
                # the reached-objective arm above; audit 2026-07-09 fix 2.3)
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2
                marshal.holding_position = False
                marshal.hold_region = ""
                # BA2-X10: the road round keeps to ground he may enter; where
                # none goes round, the order ends at the approach and SAYS so
                # (the first 40 characters stay the quote's own refusal).
                if _road.a_road_round_keeps_to_open_frontiers():
                    _no_road = (f"Path blocked at {blocked_region}, no alternate route: no road "
                                f"round it lies over ground {marshal.name} may enter. He halts at "
                                f"{marshal.location}, at the approach, and awaits new orders.")
                else:
                    _no_road = (f"Path blocked at {blocked_region}, no alternate route. "
                                f"{marshal.name} awaits new orders.")
                return {
                    "success": False,
                    "message": _no_road,
                    "order_cleared": True,
                    "first_step_blocked": True,
                    "variable_action_cost": 1,
                }

        elif personality == "aggressive":
            # CR-5 Phase 3 LETHAL SEAM (COMMAND_ROBUSTNESS_SPEC §6.3c;
            # CR5_IMPLEMENTATION_BRIEF Appendix B). An aggressive marshal never
            # self-objects to an attack, so for a DELEGATION-INFERRED order the
            # raw strength ratio is FORTIFICATION-BLIND — 42k vs a FORTIFIED 54k
            # reads as "favorable" (0.78 >= 0.7) and would auto-attack below via
            # _strategic_execution (which bypasses the objection/AP gate). For an
            # inferred order the odds read is fortification/terrain-aware and a
            # bad read routes through the one-modal bad-odds confirm below.
            # Explicitly-TYPED orders keep the legacy raw-ratio behavior — the
            # player named the attack (gate-free).
            inferred = getattr(order, "delegation_inferred", False)
            if inferred:
                from backend.commands.objection_v2 import inferred_attack_favorable
                favorable = inferred_attack_favorable(marshal, enemy, game_state)
            else:
                favorable = (marshal.strength / max(1, enemy.strength)) >= 0.7

            # S14E-D1 RE-RULED by the user (October 25, 2026 — "making him ask
            # is removing fun friction"): the deed stays his. Part 1's ask-first
            # build (S14E-1, the sea road's P1) took the easy half of what the
            # player filed; the silence was the bug, not the temperament. So an
            # aggressive marshal fights at favourable odds as before — but the
            # muster block rides the battle's head (`_muster_confirmed`), the
            # reply and the campaign log name the deed as HIS, and it has teeth
            # both ways (`_initiative_deed`: a laurel and +2 trust on a win, −5
            # trust on a loss, nothing on a stalemate — the V2b defiance
            # outcomes' own magnitudes). Every other personality keeps the ask.
            if favorable:
                # Auto-attack — favorable odds: the deed is his.
                _is_player = (marshal.nation == getattr(world, "player_nation", None))
                _logged_before = len(getattr(world, "event_log", []) or [])
                _deed_cmd = {
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": enemy.name,
                    "_strategic_execution": True,
                }
                if _is_player:
                    # the muster block rides the battle's head, the gate off —
                    # the answered contact's own idiom; and the laurel of
                    # initiative is ARMED for the glory chokepoint to award
                    from backend.game_logic import jealousy as _jealousy
                    _deed_cmd["_muster_confirmed"] = True
                    _jealousy.arm_initiative_laurel(world, marshal)
                result = self._executor.execute({"command": _deed_cmd}, game_state)
                # Return attack result — order continues or breaks based on combat
                from backend.commands.strategic import (
                    _carry_combat_fields, attack_was_refused)
                if attack_was_refused(result):
                    # FA-20: a refused first step ends the order it created.
                    return self._first_step_refusal(marshal, result, enemy.name, world)
                combat_msg = result.get("message", "")
                if result.get("success"):
                    # FA-N42 / FA-N48: the fought battle reaches the client
                    # WHOLE — report, diorama, events, capture prompt and the
                    # war-purpose triad — through the same allowlist the
                    # interrupt route has carried since F1b / CA8-25.
                    deed = self._initiative_deed(
                        marshal, enemy, blocked_region, world, result,
                        combat_msg, _logged_before, player=_is_player)
                    return _carry_combat_fields({
                        "success": True,
                        "message": deed["message"],
                        "strategic_order": True,
                        "strategic_type": order.command_type,
                        "first_step_combat": True,
                        "first_step_initiative": deed["record"],
                    }, result)
                return result

            # Bad odds — ask player (one modal). An INFERRED order names the
            # marshal's reading (§6.3c legibility, Acc #7); an explicit order
            # keeps the generic contact message.
            marshal.pending_interrupt = {
                # Marshal name for the /strategic_response answer path (see the
                # co-located builder above). CR-5 audit fix.
                "marshal": marshal.name,
                "interrupt_type": "contact_bad_odds",
                "enemy": enemy.name,
                "location": blocked_region,
                "is_first_step": True,
                "options": ["attack_anyway", "go_around", "hold_position", "cancel_order"]
            }
            if inferred:
                from backend.commands.delegation import describe_inferred_bad_odds
                # PC-8: the marshal's read stays solo; Berthier names the muster.
                bad_odds_msg = describe_inferred_bad_odds(
                    marshal.name, enemy.name,
                    self._executor._combat._bad_odds_muster_note(
                        marshal, enemy, world))
            else:
                bad_odds_msg = (f"{interrupt_speaker(marshal)}: '{_shown_name(enemy.name)} blocks the path at "
                                f"{blocked_region}. Odds unfavorable. Your orders?'")
                # CRT-11 / RS-8 rider (P4): the marshal's read stays solo (his
                # corps against the foe), and Berthier names the muster — the
                # same PC-8 note the inferred modal has carried since Aug 3.
                # An explicit "march on Swabia and destroy Mack" was decided
                # on "Odds unfavorable" while the battle it would start drew
                # 85,000 men against 52,000.
                from backend.commands import strategic as _strategic_mod
                if _strategic_mod.THE_EXPLICIT_INTERRUPT_NAMES_THE_MUSTER:
                    # S14E-X2: the solo figure when nobody would answer.
                    bad_odds_msg += self._executor._combat._contact_muster_note(
                        marshal, enemy, world)
            # FA-N60: the stored ask carries its own line (the synchronous
            # popup and the /load restore read THIS dict).
            marshal.pending_interrupt["message"] = bad_odds_msg
            return {
                "success": True,
                "requires_input": True,
                "pending_interrupt": marshal.pending_interrupt,
                "message": bad_odds_msg,
                "strategic_order": True,
                "strategic_type": order.command_type,
                "first_step_interrupt": True,
                "variable_action_cost": 1,
            }

        else:  # cautious, balanced, loyal — always ask
            # S14E-X1 (S14E-1's sweep): this ask named no muster while the
            # bad-odds ask beside it did — the one builder now carries
            # Berthier's note on every first-step ask.
            return self._first_step_contact_ask(
                marshal, order, enemy, blocked_region, world)

    def _initiative_deed(self, marshal, enemy, blocked_region, world, result,
                         combat_msg: str, logged_before: int, *, player: bool) -> Dict:
        """S14E-D1 re-ruled (October 25, 2026): the aggressive marshal's own
        deed — he gave battle on the road at favourable odds without an
        order. The reply names it as his ("Massena engages him on the road,
        on his own judgment."), the campaign log's battle row carries
        `initiative` (its one-liner: "— on his own judgment, on the road"),
        and it has teeth, the V2b defiance outcomes' own magnitudes
        (`defiance.py`: a marshal proved right +2 trust, proved wrong −5):
        a WIN takes the laurel of initiative (`jealousy.arm_initiative_laurel`
        → the chokepoint awards it, +1 glory beyond the battle's own) and
        +2 trust; a LOSS −5
        trust; a stalemate nothing. The Emperor's authority is untouched —
        no order of his was disobeyed, a gap was filled. Player only: an AI
        marshal's deed is the old line and no teeth (Rule 5).
        Returns {message, record}."""
        shown_enemy = _shown_name(enemy.name)
        if not player:
            return {
                "message": (f"{interrupt_speaker(marshal)}: '{shown_enemy} bars the way!' "
                            f"Engaging!\n\n{combat_msg}"),
                "record": None,
            }
        from backend.commands.strategic import fought_battle_victor
        from backend.display_names import humanize_entity_name
        name = humanize_entity_name(marshal.name)
        # the log's battle row is his deed
        for ev in (getattr(world, "event_log", []) or [])[logged_before:]:
            if (isinstance(ev, dict) and ev.get("type") == "battle"
                    and ev.get("attacker") == marshal.name):
                ev["initiative"] = True
        victor = fought_battle_victor(result, marshal.name)
        record = {"marshal": marshal.name, "enemy": enemy.name, "location": blocked_region,
                  "outcome": "none", "trust_change": 0, "glory": 0}
        teeth = ""
        from backend.game_logic import jealousy as _jealousy
        awarded = int(_jealousy.take_initiative_laurel_awarded(world))
        if victor == marshal.name:
            record["glory"] = awarded
            record["trust_change"] = int(marshal.modify_trust(+2))
            record["outcome"] = "won"
            laurel = (f"+{record['glory']} glory, " if record["glory"] else "")
            teeth = (f"Berthier: the initiative was his and so is the laurel — "
                     f"{laurel}+2 trust.")
        elif victor:
            record["trust_change"] = int(marshal.modify_trust(-5))
            record["outcome"] = "lost"
            teeth = ("Berthier: he gave battle on the road without your word and "
                     "lost it — −5 trust.")
        elif victor == "":
            record["outcome"] = "stalemate"
            teeth = ("Berthier: an inconclusive affair of his own making — nothing "
                     "gained, nothing charged.")
        message = (f"{interrupt_speaker(marshal)}: '{shown_enemy} bars the way at "
                   f"{blocked_region}, Sire — I can take him.' {name} engages him on "
                   f"the road, by his own judgment.\n\n{combat_msg}")
        if teeth:
            message += f"\n\n{teeth}"
        return {"message": message, "record": record}

    def _first_step_contact_ask(self, marshal, order, enemy, blocked_region,
                                world) -> Dict:
        """The ONE first-step contact ask (`interrupt_type: contact`) for the
        cautious, balanced and loyal arms — the marshal's line, then
        Berthier's muster (S14E-X1: the same ladder the bad-odds ask and the
        attack preview read, so the three cannot drift), the options by the
        board, 1 action (the order's own, as every arm's). FA-15 side finding
        (slice 3): no `go_around` when the blocked province IS the
        destination (rerouting "around" the objective is nonsensical and
        re-asks at once).
        """
        from backend.commands import strategic as _strategic_mod
        from backend.commands.strategic import resolve_order_destination
        destination = resolve_order_destination(world, marshal, order)
        at_destination = (blocked_region == destination)
        if at_destination:
            contact_msg = (f"{interrupt_speaker(marshal)}: 'Enemy holds "
                           f"{blocked_region} — destination blocked. How shall "
                           f"I proceed, Sire?'")
        else:
            contact_msg = (f"{interrupt_speaker(marshal)}: 'Enemy at "
                           f"{blocked_region}. How shall I proceed, Sire?'")
        if at_destination:
            contact_options = ["attack", "hold_position", "cancel_order"]
        else:
            contact_options = ["attack", "go_around", "hold_position",
                               "cancel_order"]
        # The muster shown: Berthier names who would answer the guns and
        # the figure they make together (PC-8's note; the bad-odds ask has
        # carried it since Aug 3, the explicit one since CRT-11).
        if _strategic_mod.THE_EXPLICIT_INTERRUPT_NAMES_THE_MUSTER:
            contact_msg += self._executor._combat._contact_muster_note(
                marshal, enemy, world)
        marshal.pending_interrupt = {
            # Marshal name for the /strategic_response answer path (see the
            # co-located builder above). CR-5 audit fix.
            "marshal": marshal.name,
            "interrupt_type": "contact",
            "enemy": enemy.name,
            "location": blocked_region,
            "is_first_step": True,
            "options": contact_options,
            # FA-N60: the stored ask carries its own line.
            "message": contact_msg,
        }
        return {
            "success": True,
            "requires_input": True,
            "pending_interrupt": marshal.pending_interrupt,
            "message": contact_msg,
            "strategic_order": True,
            "strategic_type": order.command_type,
            "first_step_interrupt": True,
            "variable_action_cost": 1,
        }

    def _execute_cancel(self, command: Dict, game_state: Dict) -> Dict:
        """
        Cancel a marshal's active strategic order.

        Costs 1 action. Applies -3 trust.
        If no active order, returns error (no cost).
        """
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "Game state error in _execute_cancel: world state unavailable"}

        from backend.game_logic import trial as _trial
        marshal_name = command.get("marshal")
        if not marshal_name:
            # Try to find a marshal with an active strategic order (never a
            # man on his task to prove himself: his order is not ours to end)
            for m in world.marshals.values():
                if (m.nation == world.player_nation and m.in_strategic_mode
                        and not _trial.on_trial(m)):
                    marshal_name = m.name
                    break
            if not marshal_name:
                return {"success": False,
                        "message": "No marshal has an active strategic order to cancel."}

        marshal = world.get_marshal(marshal_name)
        if not marshal:
            return {"success": False, "message": f"Marshal '{marshal_name}' not found."}

        # Row IC, Session 2b: a man on his task to prove himself takes NO
        # orders until it ends — the user's ruling: there is no call-back.
        # Refused free, in the trial's own words (the typed road is refused
        # earlier, at `trial.order_refusal`; this is the button's road and
        # the belt for any other caller).
        if _trial.on_trial(marshal) and marshal.nation == world.player_nation:
            return {"success": False, "no_action_cost": True,
                    "message": _trial.refusal_words(marshal),
                    "trial": _trial.payload(marshal)}
        # Row IC, Session 3 (§6.3): a man ON HIS OWN is stood down — free (the
        # actions come back the turn it was given; 3 of his trust if you
        # recall him in the middle of his task) — `own_order.stand_down`.
        from backend.game_logic import own_order as _own
        if _own.on_his_own(marshal) and marshal.nation == world.player_nation:
            return _own.stand_down(world, marshal)

        if not marshal.in_strategic_mode and not getattr(marshal, 'pending_interrupt', None):
            # Graceful cancel — may be canceling from a clarification popup
            # (before order was created) or just no active order
            return {"success": True, "no_action_cost": True,
                    "message": f"{marshal.name} awaits further orders."}

        old_order = marshal.strategic_order
        if old_order is None:
            # FA-N13 (slice 2, Sept 4 2026): no march to cancel. This arm used
            # to fall into the cancel body because a PARKED DECISION is a
            # `pending_interrupt` too — so "Ney, halt" on a cornered marshal
            # destroyed his last-stand question, charged 1 AP and -3 trust,
            # printed "Standing down", and left the rail telling the player
            # to answer a question that no longer existed. A decision is not
            # an order; cancelling nothing is free, and the standing question
            # is NAMED so the player knows what he is still owed.
            from backend.commands.strategic import standalone_decision
            standing = standalone_decision(marshal)
            clear_order_bound_interrupt(marshal)  # a stale bound ask dies free
            if standing and standing.get("interrupt_type") == "last_stand":
                msg = (f"{marshal.name} has no march to cancel, Sire — he is "
                       f"cornered at {marshal.location} and awaits your word: "
                       f"'fight to the last' or 'attempt a breakout'.")
            elif standing:
                msg = (f"{marshal.name} has no march to cancel, Sire — he "
                       f"awaits your word on the attack: 'attack anyway' or "
                       f"'cancel order'.")
            else:
                msg = f"{marshal.name} awaits further orders."
            return {"success": True, "no_action_cost": True, "message": msg}

        # Get order details for flavorful message
        old_command = old_order.command_type
        old_target = old_order.target

        # Cancel the order — and the question it raised (NPC-2). A standalone
        # decision survives the order's death, by the helper's own rule.
        marshal.strategic_order = None
        clear_order_bound_interrupt(marshal)

        # Clear HOLD state if applicable
        if getattr(marshal, 'holding_position', False):
            marshal.holding_position = False
            marshal.hold_region = ""

        # Trust penalty: -3 for mid-march, 0 for first-step cancel (CC-5:
        # one rule, read by the war table's arrow card as well).
        trust_change = cancel_trust_change(old_order, world.current_turn)
        if trust_change != 0 and hasattr(marshal, 'trust'):
            marshal.trust.modify(trust_change)

        # Flavorful message varies by order type
        if old_command == "MOVE_TO":
            msg = f"{marshal.name} halts his march and awaits new orders."
        elif old_command == "PURSUE":
            msg = f"{marshal.name} breaks off the pursuit."
        elif old_command == "HOLD":
            msg = f"{marshal.name} abandons the position."
        elif old_command == "SUPPORT":
            msg = f"{marshal.name} breaks off from supporting {old_target}."
        else:
            msg = f"{marshal.name} acknowledges. Standing down."

        _reply = {
            "success": True,
            "message": msg,
            "trust_change": trust_change,
            "order_cleared": True,
        }
        # R3-1(b) (slice-9 review): the mid-march -3 had no checker on its
        # path; the question rides the cancel's own reply.
        if trust_change != 0:
            from backend.commands.disobedience import stage_redemption
            stage_redemption(world, marshal, result=_reply)
        return _reply

    @staticmethod
    def _word_refusal(world, marshal, objection: Dict, choice: str, valid: List[str]) -> Optional[Dict]:
        """AU-3a: the Word re-quoted at the answer — refused under the
        purchases' floor with its reason, the objection kept (it lapses at the
        turn's end, as every strategic objection does); None when it may land."""
        from backend.game_logic import standing
        offer = standing.word_offer(world, marshal)
        if offer and not offer.get("refusal"):
            return None
        from backend.commands.dialogue_routing import word_answer_refusal
        return word_answer_refusal(world, marshal.name, str(offer.get("refusal") or "the word is not offered"),
                                   [c for c in valid if c != "word"], lapses=True,
                                   pending_strategic_objection=objection)

    @staticmethod
    def _give_word(world, marshal, objection: Dict) -> str:
        """AU-3a: "By my word" on the strategic road — the price paid through
        `standing.buy` (his trust tier, the recency rise) and the verdict
        stamped on the order's first step (`_WORD_JUDGED`), the road's first
        vindication: a field lost within three turns costs trust −5 and
        authority −3 (§6.5 reading 2). Returns the quote line said."""
        from backend.game_logic import standing
        paid = standing.buy(world, str(getattr(world, "player_nation", "") or ""), standing.word_base(marshal),
                            "word_given", party=marshal.name, marshal=marshal.name)
        action = _WORD_JUDGED.get(str(objection.get("strategic_type") or ""))
        order = ({"action": action, "target": objection.get("target"), "marshal": marshal.name}
                 if action else {"action": "hold", "marshal": marshal.name})
        world.vindication_tracker.record_choice(marshal.name, "word", dict(objection.get("original_command") or {}),
                                                None, executed_order=order, turn=world.current_turn)
        return f"By your word: {str(paid.get('line') or '').strip()}"

    def _handle_strategic_objection_from_endpoint(self, choice: str, game_state: Dict) -> Dict:
        """
        Handle strategic objection response from /respond_to_objection endpoint.

        Maps frontend choices ("trust", "insist", "compromise") to strategic
        response types ("preferred", "proceed", "compromise") and re-executes
        the strategic command with objection_response set.

        Args:
            choice: 'trust', 'insist', or 'compromise'
            game_state: Current game state dict with 'world' key

        Returns:
            Result dict with execution outcome
        """
        world: WorldState = game_state.get("world")
        objection = world.pending_strategic_objection

        # DDB-41 (Pre-Deploy S13b part 2): Cancel withdraws the order at no
        # cost — no trust, no action.
        if choice in ("cancel", "withdraw"):
            _who = (objection or {}).get("marshal_name", "")
            world.pending_strategic_objection = None
            return {"success": True, "objection_withdrawn": True,
                    "no_action_cost": True,
                    "message": (f"The order to {_who} is withdrawn, Sire — "
                                f"nothing is spent.")}

        # Map frontend choice to strategic response
        choice_mapping = {
            "trust": "preferred",
            "insist": "proceed",
            "compromise": "compromise",
            "word": "proceed",           # AU-3a: "By my word" — the order as given
        }
        strategic_response = choice_mapping.get(choice, "proceed")

        # Get stored objection data
        marshal_name = objection.get("marshal_name")
        original_command = objection.get("original_command", {})
        parsed_command = objection.get("parsed_command", {})
        strategic_type = objection.get("strategic_type")
        path = objection.get("path", [])
        target = objection.get("target")

        # Get the marshal
        marshal = world.get_marshal(marshal_name)
        if not marshal:
            world.pending_strategic_objection = None
            return {
                "success": False,
                "message": f"Marshal {marshal_name} not found"
            }

        # ══════════════════════════════════════════════════════════════
        # WO-21 — the options are lifted BY TYPE, the way the client reads
        # them. They used to be lifted by POSITION out of a list whose
        # middle entry is optional: `_build_strategic_options` appends
        # `preferred` only `if preferred` (disobedience.py), so a marshal
        # who proposes no alternative — every non-aggressive marshal
        # reaching the fallback — produced `[proceed, compromise]`, and
        # `options[1]` handed the COMPROMISE dict to the trust arm while
        # `options[2]` did not exist.
        #
        # Measured on the shipped 1805 boot: pressing Trust credited the
        # marshal (+2..+5 by tier), charged 0 AP, executed nothing, and
        # answered "Unknown action: None"; pressing Compromise credited +3
        # and answered "No compromise available". `objection_dialog.gd`
        # keyed on `type` all along and rendered both buttons — the CA9
        # through-line, two implementations of one rule with only one
        # maintained.
        # ══════════════════════════════════════════════════════════════
        _quoted = {o.get("type"): o for o in (objection.get("options") or [])
                   if isinstance(o, dict)}

        # ══════════════════════════════════════════════════════════════
        # WO-21 — the strategic route validates the press, as the tactical
        # route already did.
        #
        # `handle_objection_response` returns to this function at
        # `meta_executor.py:1615`, BEFORE the tactical path's own
        # `valid_choices` guard, which refuses an impossible answer in
        # Berthier's voice ("'compromise' is not one of the roads open").
        # The tactical route knew how to reject the very press that broke
        # this one. Refuse here, in the same words, BEFORE the trust
        # credits and before the objection is cleared below — a refusal
        # that also cleared the question would strand the player with no
        # valid arm left to press.
        # ══════════════════════════════════════════════════════════════
        _valid_choices = ["trust", "insist"]
        if _quoted.get("compromise", {}).get("compromise"):
            _valid_choices.append("compromise")
        from backend.commands.dialogue_routing import word_is_open
        if word_is_open(objection):
            _valid_choices.append("word")      # AU-3a: while its price may land
        elif choice == "word":
            _closed = self._word_refusal(world, marshal, objection, choice, _valid_choices)
            if _closed is not None:
                return _closed                 # AU-3a: the floor's reason, the objection kept
        if choice not in _valid_choices:
            from backend.commands.dialogue_routing import format_answer_words
            return {
                "success": False,
                "message": (
                    f"{marshal_name} awaits your answer, Sire — "
                    f"'{choice}' is not one of the roads open. Reply "
                    f"{format_answer_words(_valid_choices)}."),
                "choices": list(_valid_choices),
            }

        # ACH-F3 (the user's ruling, October 19, 2026): an answer the pool
        # cannot pay is refused, in the typed road's words, and the
        # objection stands — before the trust, the authority, the defiance
        # roll and the order. A strategic objection blocks nothing, so the
        # pool can fall while it waits; the tail below charged what was left
        # (the 2-action PURSUE stood for 1, every answer for nothing at an
        # empty pool). The gate is the price the pressed button quotes.
        _order_ap = int(marshal.strategic_order_ap(order_type=strategic_type))
        _price = strategic_answer_price(choice, _quoted, _order_ap)
        if world.actions_remaining < _price:
            from backend.commands.dialogue_routing import unpayable_answer_refusal
            _have = int(world.actions_remaining)
            # The sentence names the order the pressed answer would give:
            # his own for Trust (none when he proposed nothing), ours else.
            _pref = _quoted.get("preferred") or {}
            _named, _named_parse = (
                (({"marshal": marshal_name, "action": _pref.get("action"),
                   "target": _pref.get("target")} if _pref.get("action") else {}),
                 {"is_strategic": bool(_pref.get("strategic_type")),
                  "strategic_type": _pref.get("strategic_type")})
                if choice == "trust" else (original_command, parsed_command))
            return unpayable_answer_refusal(
                world, marshal_name, _price, _have, _named, _named_parse,
                [c for c in _valid_choices
                 if strategic_answer_price(c, _quoted, _order_ap) <= _have],
                lapses=True, pending_strategic_objection=objection)
        _word = self._word_refusal(world, marshal, objection, choice, _valid_choices) if choice == "word" else None
        if _word is not None:
            return _word

        # Add objection response and preferred/compromise data to command
        original_command["objection_response"] = strategic_response
        original_command["preferred_action"] = _quoted.get("preferred")
        # The inner "compromise" dict — the entry has type/text/compromise structure.
        original_command["compromise"] = (
            _quoted.get("compromise") or {}).get("compromise")

        # V2: Pass scaled trust values through to response handler
        # ══════════════════════════════════════════════════════════════
        # PT-C2, completed by the review fleet. The eight V1 objection
        # sites in `disobedience.py` build a dict with NO `insist_penalty`
        # and NO `trust_gain`, so these two defaulted to -10 / +3 while
        # `_build_strategic_options` had begun quoting the tier-scaled
        # values on the buttons — the same shown-vs-applied split PT-C2
        # was landed to close, moved one dict over.
        #
        # Where the objection states its own values they still win. Where
        # it does not, the BUTTON the player pressed is the source of
        # truth, which is the only reading under which the quote cannot
        # be wrong.
        # ══════════════════════════════════════════════════════════════
        original_command["v2_insist_penalty"] = 0 if choice == "word" else objection.get(
            "insist_penalty",
            _quoted.get("proceed", {}).get("trust_change", -10))     # AU-3a: the Word costs no trust
        original_command["v2_trust_gain"] = objection.get(
            "trust_gain", _quoted.get("preferred", {}).get("trust_change", 3))
        original_command["v2_compromise_gain"] = objection.get("compromise_gain", COMPROMISE_TRUST_GAIN)

        # Clear the pending strategic objection BEFORE re-execution
        world.pending_strategic_objection = None

        # RS-5 backstop: snapshot the tracker so a REFUSED Trust can put it
        # back exactly (record_response moves authority and the window).
        _tracker_before = world.authority_tracker.snapshot()   # AU-1: the whole store, the ring with it

        # Record response in authority tracker (V2b: enriched with turn)
        authority_event = world.authority_tracker.record_response(choice, world.current_turn)
        _word_line = self._give_word(world, marshal, objection) if choice == "word" else ""

        # ════════════════════════════════════════════════════════════
        # C1 fix: V2b STRATEGIC DEFIANCE CHECK
        # Mirror of tactical defiance (Step 17): after "insist" + MODERATE+
        # ════════════════════════════════════════════════════════════
        concern_level_str = objection.get("concern_level", "NONE")
        concern_level_val = ConcernLevel[concern_level_str] if concern_level_str in ConcernLevel.__members__ else ConcernLevel.NONE

        if choice == "insist" and marshal and concern_level_val >= ConcernLevel.MODERATE:
            from backend.commands.defiance import (
                calculate_defiance_chance, get_defiant_action,
                defiance_succeeded, apply_defiance_outcome
            )
            from backend.notifications import (
                create_notification, NotificationPriority, MARSHAL_DEFIED_ORDER
            )

            # Apply insist trust penalty up front (normally done by
            # _handle_strategic_objection_response, but defiance may return early).
            # Track via flag so we can skip it in the fallthrough path.
            v2_insist_penalty = original_command.get("v2_insist_penalty", -10)
            _trust_penalty_applied = False
            if hasattr(marshal, 'modify_trust'):
                marshal.modify_trust(v2_insist_penalty)
                _trust_penalty_applied = True

            # WS-16: the chance's variance and the roll are the campaign's where
            # a campaign is played (the tactical road's twin, `meta_executor`).
            from backend.game_logic import campaign_variance as _cv
            _ws16_who = (marshal_name, strategic_type, (original_command or {}).get("target"),
                         *_cv.order_mark(original_command, parsed_command))
            _chance_rng = _cv.temper_rng(world, "defiance_chance", *_ws16_who)
            _roll_rng = _cv.temper_rng(world, "defiance_roll", *_ws16_who)

            # N7 fix: No defiance if marshal is broken/retreating (stale objection via save/load)
            if getattr(marshal, 'broken', False) or getattr(marshal, 'retreating', False):
                defiance_chance = 0.0
            else:
                defiance_chance = calculate_defiance_chance(
                    marshal, concern_level_val, world,
                    **({"rng": _chance_rng} if _chance_rng is not None else {}))
            defiance_roll = (_roll_rng if _roll_rng is not None else random).random()

            if defiance_roll < defiance_chance:
                # ═══ STRATEGIC DEFIANCE FIRES ═══
                print(f"  [DEFIANCE] {marshal_name} defies strategic order ({strategic_type})! "
                      f"(roll={defiance_roll:.2f} < chance={defiance_chance:.2f})")

                original_action = strategic_type  # e.g., "HOLD", "SUPPORT", "PURSUE"
                defiant_action = get_defiant_action(marshal, original_action)

                if defiant_action is None:
                    defiant_action = "wait"

                # N3 fix: AP follows action taken — defiant action is always tactical (1 AP)
                # The marshal ignores the strategic order and does their own thing.
                defiance_free_actions = ["retreat", "break_square"]
                _defiance_spent = (world.spend_actions(defiant_action)["action_cost"]
                                   if defiant_action not in defiance_free_actions else 0)

                pre_battle_strength = marshal.strength

                if defiant_action == "bombardment":
                    nearest = world.find_nearest_enemy(marshal.location)
                    if nearest and nearest[1] <= 2:
                        defiant_execution = _with_bombardment_tableau(world, self._executor._combat._execute_bombardment(
                            marshal, nearest[0], world, game_state
                        ), marshal, nearest[0])  # BA-2: a standalone bombardment carries its tableau
                    else:
                        defiant_action = "wait"
                        defiant_execution = self._executor._execute_wait(marshal, world, game_state)
                elif defiant_action == "attack":
                    nearest = world.find_nearest_enemy(marshal.location)
                    if nearest:
                        # WO slice 17 review round: a defiance is an attack
                        # the player did not order — stamped so it never
                        # arms a charge popup nor stages a war decision.
                        defiant_execution = self._executor._combat._execute_attack(
                            marshal, nearest[0].name, world, game_state,
                            command={"_defiance": True})
                    else:
                        defiant_action = "wait"
                        defiant_execution = self._executor._execute_wait(marshal, world, game_state)
                    if not defiant_execution.get("success"):
                        defiant_action = "wait"
                        defiant_execution = self._executor._execute_wait(marshal, world, game_state)
                elif defiant_action == "fortify":
                    defiant_execution = self._executor._execute_fortify(
                        {"marshal": marshal_name}, game_state
                    )
                    if not defiant_execution.get("success"):
                        defiant_action = "wait"
                        defiant_execution = self._executor._execute_wait(marshal, world, game_state)
                else:
                    defiant_execution = self._executor._execute_wait(marshal, world, game_state)

                # Evaluate outcome
                battle_result = defiant_execution.get("battle_result") or defiant_execution.get("bombardment_result")
                outcome = defiance_succeeded(marshal, defiant_action, battle_result, pre_battle_strength)

                # Apply outcome table
                outcome_result = apply_defiance_outcome(marshal, outcome, world)

                # Redemption check: insist penalty or defiance outcome may push trust <= 20
                _strat_redemption = world.disobedience_system.check_redemption_threshold(marshal, world)

                # M3 fix: register defensive vindication for deferred evaluation
                if defiant_action == "fortify" and defiant_execution.get("success"):
                    world.vindication_tracker.pending_defensive_vindication[marshal_name] = {
                        "turn": world.current_turn,
                        "source": "defiance",
                    }

                # Fire notification
                world.notifications.add(create_notification(
                    MARSHAL_DEFIED_ORDER,
                    NotificationPriority.HIGH,
                    f"{marshal_name} refused your order!",
                    # FA-N70 (the unfiled third site): `strategic_type` is the
                    # raw order enum here — through the R7 source, not ACTION_DISPLAY.
                    f"{marshal_name} refused your order to {order_verb_display(strategic_type)} "
                    f"and chose to {_defiant_verb(defiant_action)} instead.",
                    world.current_turn,
                ))

                # Log campaign event
                world.log_event({
                    "type": "defiance",
                    "marshal": marshal_name,
                    "original_action": strategic_type,
                    "defiance_action": defiant_action,
                    "outcome": outcome_result["outcome_type"],
                    "turn": world.current_turn,
                })

                # Build response
                action_desc = _action_display_name(defiant_action)
                defiance_message = (
                    f"Despite your insistence, {marshal_name} {action_desc} instead of "
                    f"{_the_order_in_words(strategic_type)}!\n\n"
                    f"{outcome_result['berthier_text']}"
                )
                if defiant_execution.get("message"):
                    defiance_message += f"\n\n{defiant_execution['message']}"

                result = {
                    "success": True,
                    "message": defiance_message,
                    "objection_resolved": True,
                    "choice": choice,
                    "disobeyed": False,
                    "defiance": True,
                    "defiance_action": defiant_action,
                    "defiance_outcome": outcome_result["outcome_type"],
                    "trust_change": v2_insist_penalty + outcome_result["trust_change"],
                    "authority_change": outcome_result["authority_change"],
                    "berthier_text": outcome_result["berthier_text"],
                    "events": defiant_execution.get("events", []),
                    # ACH-1: the action the defiance took, said (the tactical
                    # arm's twin) — the fallback carried no `cost`.
                    "action_info": world.get_action_info(_defiance_spent),
                    "action_summary": world.get_action_summary(),
                    "new_state": game_state,
                }
                if defiant_execution.get("battle_report"):
                    result["battle_report"] = defiant_execution["battle_report"]
                if authority_event:
                    result["authority_event"] = authority_event
                if _strat_redemption:
                    result["redemption_event"] = _strat_redemption
                    result["state"] = "awaiting_redemption_choice"
                return result

            else:
                # ═══ STRATEGIC DEFIANCE ROLL FAILS — marshal obeys reluctantly ═══
                print(f"  [DEFIANCE] Strategic roll failed for {marshal_name} "
                      f"(roll={defiance_roll:.2f} >= chance={defiance_chance:.2f})")
                from backend.commands.defiance import (
                    apply_defiance_outcome,
                    describe_reluctant_obedience_cost,
                )
                outcome_result = apply_defiance_outcome(marshal, "failed_roll", world)
                # PT-C1, the strategic twin: the same undisclosed surcharge,
                # the same silence. `_display_defiance_result` is unreachable
                # here too — this branch sets no `"defiance"` key.
                _failed_roll_berthier = (
                    outcome_result["berthier_text"] + " "
                    + describe_reluctant_obedience_cost(
                        int(v2_insist_penalty or 0)
                        + int(outcome_result["trust_change"])))

            # Trust penalty was already applied above — zero out to prevent
            # _handle_strategic_objection_response from applying it again.
            if _trust_penalty_applied:
                original_command["v2_insist_penalty"] = 0
        else:
            _failed_roll_berthier = None

        # Re-execute the strategic command with objection_response
        result = self._handle_strategic_objection_response(
            marshal=marshal,
            command=original_command,
            parsed_command=parsed_command,
            response=strategic_response,
            world=world,
            game_state=game_state,
            path=path,
            target=target,
            strategic_type=strategic_type
        )

        # If _handle_strategic_objection_response returns None, it means "proceed"
        # In that case, we need to continue with strategic order creation
        if result is None:
            # Rebuild parsed_command with objection_response
            parsed_command["command"] = original_command
            parsed_command["command"]["objection_response"] = strategic_response

            # Execute the strategic command (this will skip objection check)
            result = self._execute_strategic_command(parsed_command, original_command, game_state)

        # RS-5 backstop: a Trust whose preferred order the executor REFUSED
        # (no battle fought, nothing issued) keeps the objection on the desk
        # — the player may still Insist on the order he gave — and the
        # authority tracker records nothing, because nothing happened.
        if (A_REFUSED_TRUST_KEEPS_THE_OBJECTION
                and strategic_response == "preferred"
                and isinstance(result, dict)
                and result.get("success") is False
                and not result.get("battle_report")
                and not result.get("pending_objection")
                and world.pending_strategic_objection is None):
            world.pending_strategic_objection = objection
            world.authority_tracker.restore(_tracker_before)   # AU-1: no phantom move, the ring as it was
            result["objection_kept"] = True
            result["pending_strategic_objection"] = objection
            result["message"] = (
                f"{result.get('message', '')} The objection stands — "
                f"'insist' presses your original order, or give {marshal.name} "
                f"another.").strip()

        # Append failed-roll Berthier text if defiance roll failed
        if _failed_roll_berthier and result and result.get("message"):
            result["message"] = result["message"] + "\n\n" + _failed_roll_berthier
        if _word_line and isinstance(result, dict):
            result["message"] = f"{result.get('message', '')}\n{_word_line}".strip()   # AU-3a: the Word's price said

        if not result:
            result = {
                "success": False,
                "message": "Failed to process strategic objection response"
            }

        # ════════════════════════════════════════════════════════════
        # AP CONSUMPTION for strategic objection response (non-defiance)
        # Defiance consumes AP in the defiance block above.
        #
        # WO-37: this used to read "Trust → tactical preferred goes through
        # execute() which already consumed AP" and gate on
        # `_ap_consumed_by_execute` — a flag NOTHING in the codebase ever
        # set, so the tactical-preferred path was charged twice: once inside
        # `_execute_post_objection` and once here. The dead flag is gone;
        # the dispatch is now told not to charge (`charge_ap=False`) and
        # every arm is charged exactly once, here, at the price its button
        # quoted.
        # ════════════════════════════════════════════════════════════
        if result.get("success") and not result.get("pending_objection"):
            variable_cost = result.get("variable_action_cost", 2)
            if variable_cost > 0:
                # ACH-1: the reply says what the charge took, not the price
                # asked. ACH-F3: an answer the pool cannot pay was refused at
                # the head, so the clamp is a belt that no longer binds.
                _charge = world.spend_actions(strategic_type or "strategic",
                                              min(variable_cost, world.actions_remaining))
                result["action_info"] = world.get_action_info(_charge["action_cost"])

        # M2 fix: pass through authority threshold event if one crossed
        if authority_event and isinstance(result, dict):
            result["authority_event"] = authority_event

        # Redemption check: proceed penalty, failed_roll -3, or strategic response
        # trust change may have crossed threshold
        if result and isinstance(result, dict) and not result.get("redemption_event"):
            _final_redemption = world.disobedience_system.check_redemption_threshold(marshal, world)
            if _final_redemption:
                result["redemption_event"] = _final_redemption
                result["state"] = "awaiting_redemption_choice"

        return result
