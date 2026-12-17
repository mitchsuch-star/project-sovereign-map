"""
Command Parser for Project Sovereign
Converts natural language commands into validated, executable orders
"""

import re
from typing import Dict, List, Optional
from backend.ai import parse_trace as _ptrace  # DD-0 S3: the parse trace (no-op outside a request)
from backend.ai.llm_client import (
    STAND_STILL_ALTERNATION,
    repair_leading_verb_typo,
    strip_leading_filler,
    LLMClient,
    ADDRESS_TOKEN_RE,
    ADDRESS_NON_NAME_WORDS,
    DIPLOMAT_ADDRESS_NAMES,
    SUPPORT_OBJECT_PREFIX_RE,
    CONDITION_CLAUSE_RE,
)
from backend.ai.attack_vocabulary import (IDIOM_FILLER_WORDS,
                                          SECOND_ORDER_BATTLE_VERBS,
                                          LeveredPattern,
                                          guard_attack_verb_forms,
                                          levered_arrival_pattern)
from backend.ai.clause_guards import (
    HONORIFIC,
    is_question,
    compound_pronoun_reading,
    consequence_as_then,
    strip_condition_clauses,
    strip_deferred_clauses,
    strip_negated_clauses,
    strip_reason_clauses,
)
from backend.ai.llm_client import foe_names_for_guards
from backend.ai.validation import (
    META_ACTIONS,
    NEVER_STRATEGIC_ACTIONS,
    NON_ORDER_ACTIONS,
    PARSER_ONLY_META,
)
from backend.ai.generic_targets import normalize_target
from backend.ai.routed_order_words import ROUTED_ORDER_WORDS
from backend.ai.recruit_arm import extract_requested_arm
from backend.ai.nation_names import resolve_typed_nation
from backend.ai.strategic_parser import (
    detect_strategic_command, _nation_demonyms, demonym_to_nation,
    clause_can_carry_an_arrival, clause_is_a_standing_order,
    ARRIVAL_VERB_TAIL_RE, ARRIVAL_VERBS, clause_can_carry_an_arrival_verb,
)
from backend.utils.fuzzy_matcher import FuzzyMatcher
from backend.errors import report

# CR-0: split camelCase scenario keys ("ArchdukeCharles") into their typed
# word forms when building skip-word sets (mirrors llm_client)
_CAMEL_SPLIT_RE = re.compile(r'(?<=[a-z])(?=[A-Z])')

# Aug 30, 2026 review: actions that are a READ or a housekeeping verb, never an
# order to a marshal. A parse that resolves to one of these must never be
# stamped `is_strategic` — the executor intercepts on that flag alone and would
# create (and begin) a real standing order off a question or a status query.
# Deliberately NOT the parser's `meta_actions` list, which also holds genuine
# orders (charge, restrain, build, repair, recruit); and deliberately NOT the
# executor's `free_actions`, which holds order-shaped verbs (retreat, wait)
# whose long-standing strategic upgrade is out of scope here.
# FA slice 7 (FA-N9): the set now lives in validation.NON_ORDER_ACTIONS —
# ONE list, read by llm_client's LLM-fallback gate too. This name is kept
# for the Aug-30 pin and every reader below.
_NON_ORDER_ACTIONS = NON_ORDER_ACTIONS

# FA slice 7: administrative verbs never march (the strategic gate reads
# NEVER_STRATEGIC_ACTIONS); a bare retreat is a retreat ("Ney, fall back" is
# not a MOVE_TO toward the enemy); the admiral is an addressee ("Villeneuve,
# order the diversion" accepts the admiral).
# SF-V8 (Oct 3, 2026): a routed order word ("land") is never fuzzy-read as a
# marshal's name ("Lannes") in the word scan. False = the hand skip list alone.
A_ROUTED_WORD_IS_NEVER_A_NAME = True
# SF-V4: the attack verbs whose next word is the order's TARGET (object
# position) — never read as an unknown executor by the word scan.
from backend.ai.attack_vocabulary import BATTLE_VERB_RE as _BV, CAPTURE_VERB_RE as _CV
from backend.display_names import humanize_entity_name, marshal_title  # SF5-X3: the ONE style for a marshal in prose
_OBJECT_OF_ATTACK_RE = re.compile(
    '(?:' + _BV.pattern + ')|(?:' + _CV.pattern + ')', re.IGNORECASE)
_NAVAL_META_VERBS = frozenset({"build_fleet", "set_fleet_posture", "naval_diversion"})
#: The fleet addressed by its everyday names ("Navy, blockade Britain") — read
#: as the admiral is, and only for a naval verb (`_names_the_admiral`).
FLEET_ADDRESS_WORDS = frozenset({
    "navy", "the navy", "fleet", "the fleet", "admiral", "the admiral",
    "admiralty", "the admiralty", "squadron", "the squadron"})

# CR-2: sequential compound orders — "attack Bern, then hold your positions".
# The second clause used to leak into target extraction and strategic
# detection (phantom region "Your Positions" + a stray HOLD upgrade).
# CR-7-1: the boundary consumes an optional leading "and". It used to stay on
# the head ("Ney, scout Swabia and"), and when the tail was an attack verb the
# arrival exemption then parsed the whole sentence and read the phantom
# destination "Swabia And" (`in world.regions` → False).
_SEQUEL_SPLIT_RE = re.compile(r'[,;]?\s+(?:and\s+)?then\b\s+', re.IGNORECASE)
# A tail that STARTS with an attack verb is the long-standing
# attack-on-arrival hint ("march to Vienna then attack" / "... then attack
# Mack" / "... then engage the Austrians") — never split those.
# Adversarial-review fix: the first cut only exempted BARE verbs, which
# silently downgraded every named-object form to a plain MOVE_TO
# (strategic_parser._detect_attack_on_arrival matches "then attack" with
# ANY suffix, and _extract_target_text already strips the tail cleanly).
# CRT-11 / RS-8 (Oct 3, 2026): every battle and capture verb, built from
# `attack_vocabulary` ("march on Swabia and destroy Mack" lost its tail).
_ATTACK_ON_ARRIVAL_TAIL_RE = levered_arrival_pattern(
    r'^(?:{verbs})\b', re.IGNORECASE)
# FA-7. "Ney, wait for Davout then attack Mack" fought Mack immediately: the
# exemption above refuses to split ANY tail beginning with an attack verb, so
# the whole sentence stayed one parse and `attack` outranked `wait`. But
# attack-on-arrival is a MOVEMENT idiom — it means "march there and hit
# whatever you find". A first clause that orders the marshal to STAND STILL
# cannot carry an arrival, so the exemption has nothing to protect.
#
# CC-X6 (S13c part 4, CC-4): `until` USED to be excluded here as "the one
# condition the engine implements" — but the engine implements the HOLD and
# its condition, never the attack: a HOLD / SUPPORT does not read
# `attack_on_arrival`, so "Ney, hold until Davout arrives then attack" was a
# hold that dropped its attack in silence. It splits now, like every compound.
# FA slice 7 review round (R1-2): ONE stand-still vocabulary, shared with
# the mock chain's wait arm — the slice taught "stay here" / "rest your men"
# / "stand your ground" to the chain alone, and "Ney, stay here, then attack
# Mack" FOUGHT because this gate never saw the first clause as a halt.
_STAND_FAST_FIRST_CLAUSE_RE = re.compile(
    r'\b(?:' + STAND_STILL_ALTERNATION + r')\b', re.IGNORECASE)

# ── CR-7-1: the tail stops eating the head ──────────────────────────────────
# FA-7's exemption above answered "which heads were REPORTED" (the stand-still
# vocabulary) instead of "can this head carry the tail". Every head outside
# that list was still eaten — and the tail does not get DROPPED, it REPLACES
# the head: measured at POST /command on the 1805 boot, `Ney, fortify then
# attack Mack` marched Rhineland→Swabia, fought, lost 1,950 men, was not
# fortified, spent 1 AP and said nothing, at confidence 0.95 (no model is
# ever consulted). 40 of 40 non-movement shapes (10 heads × 4 tail forms).
#
# The rule is inverted from a negative enumeration to a positive one: a tail
# may fuse onto a head ONLY IF that head can CARRY an arrival. attack-on-
# arrival is a MOVEMENT idiom ("march there and hit whatever you find"), so
# the exemption survives when clause 1 is a marching order with a destination
# — a MOVE_TO / PURSUE keyword from the ONE strategic routing table
# (`strategic_parser.clause_can_carry_an_arrival`, the two order types whose
# executor reads the flag). Everything else keeps its own order and the tail
# lands in the existing `dropped_sequel` note. The rule: the tail fuses only
# onto a march (pinned by test_cr7_1_the_tail_stops_eating_the_head.py).
# CC-X6: the second arm — a standing order carrying `until` — is gone; the
# HOLD / SUPPORT it fused onto never read the flag (see above), so the tail
# is reported and judged by the relay like any other.


def _head_can_carry_arrival(first: str) -> bool:
    """CR-7-1 — may an attack tail fuse onto this head?  See the rule above.
    UI6-X55: a RETREAT head ("fall back to Lorraine then attack Mack") is not a
    march - fused, the retreat was silently replaced by a 2-AP march."""
    return clause_can_carry_an_arrival(first) and not _RETREAT_HEAD_RE.search(first)


_RETREAT_HEAD_RE = re.compile(r"\b(?:retreat|fall\s+back|withdraw|retire|pull\s+back)\b",
                              re.IGNORECASE)


def _head_carries_its_arrival(first: str) -> bool:
    """UI6-X73: `first` already holds a fused arrival — a boundary inside it
    ("then", ";", "and", a comma before a verb) whose tail the fuse rule took
    ("march to Lorraine then attack Mack"). A march carries ONE arrival."""
    for pattern in (_SEQUEL_SPLIT_RE, _SEMICOLON_SPLIT_RE, _AND_VERB_SPLIT_RE,
                    _COMMA_VERB_SPLIT_RE):
        for inner in pattern.finditer(first):
            head, tail = first[:inner.start()].strip().rstrip(',;'), first[inner.end():].strip()
            if head and tail and _tail_fuses_onto_head(head, tail):
                return True
    return False


def _third_order_behind_the_arrival(command_text: str, first_match):
    """UI6-X73: `(head, third)` when an `and <verb>` boundary at or after
    `first_match` follows a head that ALREADY carries its arrival — the head
    keeps its march and its one arrival, the third order rides the relay —
    else None (the two-clause arrival idiom, whole)."""
    for match in _AND_VERB_SPLIT_RE.finditer(command_text, first_match.start()):
        first = command_text[:match.start()].strip().rstrip(',;')
        tail = command_text[match.end():].strip()
        if first and tail and _head_carries_its_arrival(first):
            return (first, tail)
    return None


def _tail_fuses_onto_head(first: str, tail: str) -> bool:
    """The ONE fuse rule the three split gates read: an attack tail onto a
    head that can carry an arrival (CR-7-1), and — CC-4 / D7 — an arrival
    VERB ("then fortify | hold | drill | defend") onto a march with a
    destination, which carries it as `arrival_verb` and does it on arrival.
    Before D7 that tail was split off and told "give it when he arrives"."""
    if _ATTACK_ON_ARRIVAL_TAIL_RE.match(tail) and _head_can_carry_arrival(first):
        return True
    # The verb is read as the tail's FIRST clause, whole ("hold it" fuses,
    # "hold Bavaria" does not): a third clause behind it is still split off
    # by the caller's re-scan and reported.
    first_clause = re.split(r'\s*[,;]\s*|\s+(?:and\s+)?then\s+|\s+and\s+',
                            tail.strip(), maxsplit=1)[0]
    return bool(ARRIVAL_VERB_TAIL_RE.match(first_clause)
                and clause_can_carry_an_arrival_verb(first)
                and not _RETREAT_HEAD_RE.search(first))


# CR-7-1 rider (CQ-9): "move to" / "go to" are the TACTICAL move by design
# (strategic_parser's header; `test_strategic_parser::test_move_is_not_
# strategic`), and the executor already auto-upgrades a distant one to a
# standing MOVE_TO (`movement_executor._execute_move`). Bare, they stay so —
# pricing every adjacent `move to` at a standing order's 2 AP is not this
# row's to decide. But a tactical move cannot carry an arrival: `Ney, move
# to Swabia then attack Mack` had the tail replace the head and FIGHT from
# Rhineland, while the same sentence with `march to` is the engine's one
# supported two-step order. An attack tail is what makes the sentence a
# march, so the head is promoted to the march idiom before any reader sees
# it — the CR-4 / NP-1 raw-string precedent: the fast parser, the split gate
# and detect_strategic_command then agree by construction. A head that is
# already a standing order ("move to reinforce Ney" = SUPPORT) is left alone.
_ARRIVAL_TAIL_RE = levered_arrival_pattern(
    r'(?:[,;]?\s+(?:and\s+)?then\s+|\s+and\s+|[;,]\s*)(?:{verbs})\b',
    re.IGNORECASE)
# SF-CMD-1 W2 (Oct 3, 2026): the plain movement verbs with a destination
# preposition promote too — "ride to Swabia and attack Mack" was a tactical
# move refused at the enemy's door with its tail dropped.
_TACTICAL_MOVE_HEAD_RE = re.compile(
    r'\b(?:move|go|ride|head|proceed|travel|push|advance)\s+(?:to|for|toward|towards)\b'
    # T0-C (CMDFEEL-7, GR-27): the men as the object — "bring the Army of
    # Italy to Piedmont and hold the passes" is a march with an arrival
    # verb; the whole object phrase is what "march to" replaces.
    r'|\b(?:bring|take|lead|send|get|shift|transfer)\s+(?:(?:the|your|his|our|my)\s+)?'
    r'(?:(?:whole|entire|grande)\s+)?'
    r'(?:arm[eé]e|army|corps|men|troops|column|division|horse|cavalry|guard|guns|infantry)'
    r'(?:\s+of\s+[A-Za-z]+)?\s+(?:up\s+|down\s+|over\s+|across\s+|back\s+)?(?:to|for|toward|towards)\b',
    re.IGNORECASE)


# CC-X22 (CC-4's sweep): the arrival VERB promotes the head as the attack
# tail does — `Ney, move to Bohemia then fortify` relayed its verb while
# `march to Bohemia then fortify` carried it (D7). The boundary is the fuse's
# own, and the tail's first clause must be what the fuse accepts.
_ARRIVAL_VERB_BOUNDARY_RE = re.compile(
    r'(?:[,;]?\s+(?:and\s+)?then\s+|\s+and\s+|[;,]\s*)(?=(?:'
    + "|".join(ARRIVAL_VERBS) + r')\b)', re.IGNORECASE)


def _arrival_verb_boundary(command_text: str):
    """CC-X22: the boundary before an arrival-verb tail the fuse would take
    (its first clause a bare `fortify | hold | drill | defend`), else None."""
    for boundary in _ARRIVAL_VERB_BOUNDARY_RE.finditer(command_text):
        first = re.split(r'\s*[,;]\s*|\s+(?:and\s+)?then\s+|\s+and\s+',
                         command_text[boundary.end():].strip(), maxsplit=1)[0]
        if ARRIVAL_VERB_TAIL_RE.match(first):
            return boundary
    return None


def promote_tactical_move_with_arrival_tail(command_text: str) -> str:
    """CR-7-1 rider — `move to X <boundary> attack Y` → `march to X …`.

    Returns the text unchanged unless BOTH hold: the sentence carries an
    attack-on-arrival tail (or, CC-X22, an arrival verb's), and the head
    before that tail is a tactical `move to` / `go to` that is not already
    a standing order.
    """
    attack_tail = _ARRIVAL_TAIL_RE.search(command_text)
    tail = attack_tail or _arrival_verb_boundary(command_text)
    if not tail:
        return command_text
    head = command_text[:tail.start()]
    verb = _TACTICAL_MOVE_HEAD_RE.search(head)
    if not verb or clause_is_a_standing_order(head):
        return command_text
    # CC-X22: the verb must follow the DESTINATION itself — in `move to
    # Lorraine and Davout, hold` the `hold` is Davout's order, not Ney's.
    if not attack_tail and re.search(r"[,;]|\s(?:and|then)\s", command_text[verb.end():tail.start()]):
        return command_text
    return command_text[:verb.start()] + "march to" + command_text[verb.end():]


# ── FA-50: the compound shapes `then` never covered ─────────────────────────
# The split fired only on the literal word "then" (a `;` was consumed merely
# as an optional PREFIX to it), so every other way of writing two orders on
# one line went unsplit — and the title's "silently drop the second clause"
# is the kinder half of what happened. Measured on the 1805 boot, in 9 of 14
# compound shapes the SECOND clause's action and target were executed BY THE
# FIRST MARSHAL, in place of the order actually given, at 2 AP, reported as
# success: `Ney, attack Mack and hold Rhineland` made Ney HOLD, and
# `Ney, attack Mack and march to Vienna` marched him to Vienna.
#
# Two patterns, because they need different evidence.
_SEMICOLON_SPLIT_RE = re.compile(r'\s*;\s*')
# `and <Marshal>, <verb>` — a second marshal named outright. DDB-47 (Pre-Deploy
# S13b part 4): an order verb must follow the name, as the comma template
# requires — "Soult, march to Rhineland to join Ney and Davout" split at "and
# Davout" and left "Davout" on the line as a second order; a name with no
# order after it is the sentence's object, never a boundary.
_AND_MARSHAL_SPLIT_RE_TEMPLATE = (r'\s+and\s+(?=(?:{honorific})?(?:{names})\b'
                                  r'\s*[,:]?\s*(?:{verbs})\b)')
# SF-CMD-1 W5 / CRT-11: `, <Marshal> <verb>` — the comma before a second
# marshal and his verb (the ADDRESS comma "Ney, attack" has no name after
# it; "Ney, Davout, attack" is the collective address, read elsewhere).
_COMMA_MARSHAL_SPLIT_RE_TEMPLATE = r'\s*,\s*(?=(?:{honorific})?(?:{names})\s+(?:{verbs})\b)'
_COLLECTIVE_ADDRESS_WORDS = (
    r"(?:everyone|everybody|all\s+of\s+you|both\s+of\s+you|each\s+of\s+you|all|both|each)")


def _split_collective_address(command_text: str, game_state=None):
    """"Ney, Davout, Soult: everyone converge on Swabia" -> ("Ney, converge on
    Swabia", "Davout, Soult: converge on Swabia") — the first man takes the
    order, the rest ride the relay. Two or more marshals of ours, in a comma
    list, closed by a colon or a comma, else None."""
    names = _player_marshal_names(game_state)
    if not names or not command_text:
        return None
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    m = re.match(
        r"^\s*(?P<list>(?:(?:" + HONORIFIC + r")?(?:" + alt + r"))(?:\s*(?:,|and|&)\s*"
        r"(?:" + HONORIFIC + r")?(?:" + alt + r"))+)\s*[:,]\s*(?P<collective>" + _COLLECTIVE_ADDRESS_WORDS
        + r"\s*,?\s*)?(?P<rest>[A-Za-z].+)$", command_text, flags=re.IGNORECASE)
    if not m:
        return None
    rest = m.group("rest").strip()
    # FA-50's own gate: "Ney, Davout, attack Mack" is ONE order whose second
    # man the muster seats (the address comma is never a boundary — CR-7-3's
    # pin). The collective march needs the collective WORD ("everyone", "all
    # of you") or the converge verb; nothing else is split here.
    if not m.group("collective") and not re.match(r"^converge\b", rest, re.I):
        return None
    listed = re.split(r"\s*(?:,|\band\b|&)\s*", m.group("list"))
    found = []
    for item in listed:
        item = re.sub(r"^(?:" + HONORIFIC + r")", "", item.strip(), flags=re.I)
        hit = next((n for n in names if n.lower() == item.lower()), None)
        if hit and hit not in found:
            found.append(hit)
    if len(found) < 2:
        return None
    first = f"{found[0]}, {rest}"
    tail = ", ".join(found[1:]) + f": {rest}"
    return (first, tail)
# ═══════════════════════════════════════════════════════════════════════
# CQ-8 / CQ-38 (Score Finish Step 7 slice 5a) — THE SECOND NAME IS HEARD.
# The decided rule (BUG_FIXES CQ-8): the order runs exactly as today, and the
# named marshal's own order is handed back through CR-7-3's relay for the
# player's seal, priced, never sent by the game; a second marshal the muster
# already counts as marching is acknowledged in one clause, not relayed.
# FA-50's gate stands: "Ney and Davout, attack Mack" is still ONE order the
# muster seats — the second name rides beside it. Flip lever: False restores
# the silent second name.
# ═══════════════════════════════════════════════════════════════════════
THE_SECOND_NAME_IS_HEARD = True
# SF7-X10 (Score Finish Step 7 slice 5b): the parser's fuzzy target scan
# blanks a condition clause as it blanks a reason clause — a condition's
# foe is never the order's target. Flip lever: False = the reason clause only.
A_BLANKED_CLAUSE_NAMES_NO_TARGET = True
SECOND_NAME_SUPPORT_ACTIONS = frozenset({"attack", "charge", "pursue", "bombard"})
_REWARD_SECOND_NAME_VERBS = r"(?:grant|give|award|pay|endow|pension)"


def _split_second_name(command_text: str, game_state=None):
    """{"first_text", "order", "first", "second", "kind"} for an address of
    two or more of our marshals ("Ney and Soult, attack Mack") or a reward
    naming two ("grant Ney and Murat a rente"), else None. `order` is the
    second man's default order (the same order, re-addressed); the success
    path swaps in his support of the first when the order is an attack."""
    names = _player_marshal_names(game_state)
    if not names or not command_text:
        return None
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    one = r"(?:" + HONORIFIC + r")?(?:" + alt + r")"
    # S14E-X143 / S14E-X174: the comma may be left out when the rest of the
    # line starts with an order the router knows ("Ney and Davout stop",
    # "Ney and Davout fortify", "Ney and Davout attack Mack") - the same
    # address as "Ney and Davout, stop". The verbs are the router's own
    # (`ROUTED_ORDER_WORDS`, via `clause_guards.order_verb_re`), so a list
    # followed by a word that is no order is read as before. S14E-X180: a
    # filler or modal between the list and the verb ("Ney and Davout will
    # fortify", "... both fortify", "... please fortify") is dropped from the
    # order, as the single address drops it ("Ney will fortify").
    from backend.ai.clause_guards import order_verb_re
    m = re.match(
        r"^\s*(?P<list>" + one + r"(?:\s*(?:,|\band\b|&)\s*" + one + r")+)"
        r"(?:\s*[:,]\s*|\s+(?:(?:please|kindly|now|both|together|will|shall|must|should)\s+)*"
        r"(?=" + order_verb_re().pattern + r"))"
        r"(?P<rest>[A-Za-z].+)$", command_text, flags=re.IGNORECASE)
    if m:
        rest = m.group("rest").strip()
        if re.match(r"^" + _COLLECTIVE_ADDRESS_WORDS, rest, flags=re.IGNORECASE):
            return None
        found = []
        for item in re.split(r"\s*(?:,|\band\b|&)\s*", m.group("list")):
            item = re.sub(r"^(?:" + HONORIFIC + r")", "", item.strip(), flags=re.I)
            hit = next((n for n in names if n.lower() == item.lower()), None)
            if hit and hit not in found:
                found.append(hit)
        if len(found) < 2:
            return None
        return {"first_text": f"{found[0]}, {rest}",
                "order": f"{found[1]}, {rest}",
                "first": found[0], "second": found[1],
                "others": found[2:], "kind": "address"}
    r = re.search(
        r"\b" + _REWARD_SECOND_NAME_VERBS + r"\s+(?P<a>" + one + r")\s*(?:\band\b|&|,)\s*"
        r"(?P<b>" + one + r")\b", command_text, flags=re.IGNORECASE)
    if r:
        def _name(token):
            token = re.sub(r"^(?:" + HONORIFIC + r")", "", token.strip(), flags=re.I)
            return next((n for n in names if n.lower() == token.lower()), None)
        first, second = _name(r.group("a")), _name(r.group("b"))
        if not first or not second or first == second:
            return None
        span = command_text[r.start("a"):r.end("b")]
        return {"first_text": command_text.replace(span, r.group("a"), 1),
                "order": command_text.replace(span, r.group("b"), 1),
                "first": first, "second": second, "others": [],
                "kind": "reward"}
    return None


def _second_from_live(command: dict, extras):
    """The second name a LIVE reading carried (`second_marshals`): his
    support of the first beside an attack, else the same verb re-addressed."""
    first = str(command.get("marshal") or "")
    extras = [str(e) for e in (extras or []) if e and str(e) != first]
    if not first or not extras:
        return None
    action = str(command.get("action") or "")
    target = str(command.get("target") or "")
    order = (f"{extras[0]}, support {first}" if action in SECOND_NAME_SUPPORT_ACTIONS
             else f"{extras[0]}, {action} {target}".strip())
    return {"first_text": "", "order": order, "first": first,
            "second": extras[0], "others": extras[1:], "kind": "live"}


def second_name_note(second: dict) -> str:
    """The parser's half of the second name's sentence: who took the order,
    and that the second man's own waits. main.py splices in what became of
    him once the order has run — relayed with its price, or already marching
    (`relay.splice_second_name` / the `waits behind it.` splice
    `relay.append_note` reads) — and a clause for each further name."""
    named = [second["second"]] + list(second.get("others") or [])
    who = (named[0] if len(named) == 1
           else ", ".join(named[:-1]) + " and " + named[-1])
    return (f'You named {who} beside {second["first"]}, Sire — '
            f'{second["first"]} takes the order; '
            f'{second["second"]}\'s own waits behind it.')


# ═══════════════════════════════════════════════════════════════════════
# NPC-10 (Score Finish Step 7 slice 5a) — TALKS ARE NOT A HOLD. "I will hold
# talks with Prussia myself" became "Napoleon, hold talks with Prussia" and
# then a HOLD on the province "Talks" ("Region 'Talks' not found. Did you
# mean 'Wales'?"); "hold talks with Prussia" asked "Which marshal shall hold
# Talks, Sire?". To hold talks, a parley or a conference with a court is to
# negotiate with it — the game's own diplomatic reading. Flip lever: False.
# ═══════════════════════════════════════════════════════════════════════
TALKS_ARE_NOT_A_HOLD = True
_HOLD_TALKS_RE = re.compile(
    r"\bhold(?:ing)?\s+(?:(?:a|the)\s+)?(?:talks|negotiations|parleys?|"
    r"conferences?|discussions|councils?|court)\s+with\b", re.IGNORECASE)


def rewrite_hold_talks(command_text: str) -> str:
    if not TALKS_ARE_NOT_A_HOLD or not command_text:
        return command_text
    return _HOLD_TALKS_RE.sub("negotiate with", command_text)


# ═══════════════════════════════════════════════════════════════════════
# NP-X9 (Score Finish Step 7 slice 5a) — THE INFLECTED ORDER IS THE ORDER.
# "Ney moves to Lorraine", "Napoleon moves to Rhineland" and "the Emperor
# moves to Rhineland" each shrugged (the movement keyword was "move "; the
# Emperor-lead arm kept the inflection: "Napoleon, moves to Rhineland"). One
# of OUR marshals (or the Emperor's title) at the head, then a third-person
# order verb, is restated in the imperative before any reader. An ENEMY
# name at the head stays narration (WO-1's `_NARRATION_NEXT_WORDS`); a line
# ending in "?" is left to the question guard. Flip lever: False.
# ═══════════════════════════════════════════════════════════════════════
THE_ORDER_VERB_LOSES_ITS_INFLECTION = True


def rewrite_inflected_order(command_text: str, game_state, sovereign: str = "") -> str:
    if not THE_ORDER_VERB_LOSES_ITS_INFLECTION or not command_text:
        return command_text
    if command_text.rstrip().endswith("?"):
        return command_text
    names = list(_player_marshal_names(game_state))
    heads = [re.escape(n) for n in sorted(names, key=len, reverse=True)]
    if sovereign:
        heads.append(r"(?:the\s+)?emperor")
    if not heads:
        return command_text
    # DD0-9 / the ledger's honorific row (October 10, 2026): "Marshal Ney
    # moves to Lorraine", "Marshal Soult will relocate his corps to
    # Nivernais", "Davout will cover …" — the honorific and the modal are
    # read through; the inflection or the modal is dropped.
    m = re.match(
        r"^\s*(?:(?:marshal|general|gen\.)\s+)?(?P<name>" + "|".join(heads) + r")\s+"
        r"(?:(?:will|shall|is\s+to|should|must)\s+(?P<modal>" + _INFLECTED_ORDER_VERBS + r")\b"
        r"|(?P<y>fortif)ies|(?P<verb>" + _INFLECTED_ORDER_VERBS + r")(?:es|s))\b",
        command_text, flags=re.IGNORECASE)
    if not m:
        return command_text
    base = "fortify" if m.group("y") else (m.group("verb") or m.group("modal"))
    return f"{m.group('name')}, {base}{command_text[m.end():]}"


# A bare `and <verb>` cannot be split on sight: "defend and hold belgium",
# "secure and hold vienna", "Ney, defend and hold" and "Ney, fortify and
# hold position" are all LEGITIMATE single orders, pinned in the corpus and
# in test_systems_audit_v2_session5. The discriminator is measurable, not
# stylistic — see `_and_clause_is_a_second_order`.
_SECOND_ORDER_VERBS = (
    r'attack|assault|engage|storm|charge|bombard|retreat'
    r'|fall\s+back|pull\s+back'     # UI6-X58: "defend and fall back" is two orders
    r'|withdraw|move|march|advance|scout|hold|defend|fortify|entrench'
    r'|drill|wait|garrison|recruit|build|repair|support|reinforce'
    r'|pursue|chase|blockade')
# CRT-11 / RS-8: the battle verbs that always name a foe join the list —
# "Ney, fortify and destroy Mack" FOUGHT with the fortify swallowed, because
# no list here knew "destroy" (CR-7-1's swallow, one verb over).
_SECOND_ORDER_VERBS_WIDE = (_SECOND_ORDER_VERBS + "|"
                            + "|".join(sorted(SECOND_ORDER_BATTLE_VERBS)))


def _second_order_verbs() -> str:
    """The order-verb alternation the split readers use (CRT-11's lever)."""
    import backend.ai.attack_vocabulary as _av
    return (_SECOND_ORDER_VERBS_WIDE if _av.THE_DESTROY_CLAUSE_IS_HEARD
            else _SECOND_ORDER_VERBS)


# UI6-X33/X34: "so" / "therefore" / "thus" / "hence" before an order verb
# join two orders as "and" does ("fortify Kutuzov so attack Mack").
_BARE_RETREAT_TAIL_RE = re.compile(
    r"(?:retreat|fall\s+back|withdraw|retire|pull\s+back)(?:\s+(?:to|toward|towards|from)\s+[^,;]+)?",
    re.IGNORECASE)
_AND_VERB_SPLIT_RE = LeveredPattern(
    r'\s+(?:and|so|therefore|thus|hence)\s+(?=(?:' + _SECOND_ORDER_VERBS_WIDE + r')\b)',
    r'\s+(?:and|so|therefore|thus|hence)\s+(?=(?:' + _SECOND_ORDER_VERBS + r')\b)',
    re.IGNORECASE)
# SF-CMD-1 W5 / CRT-11: the second name is heard at a comma.
THE_SECOND_NAME_IS_HEARD_AT_A_COMMA = True


def _comma_name_verb_split_re(game_state):
    r"""`,\s*(?=<one of our marshals>\s+<order verb>)` for the live roster,
    or None off a cold parse."""
    if not THE_SECOND_NAME_IS_HEARD_AT_A_COMMA:
        return None
    roster = []
    if isinstance(game_state, dict) and isinstance(game_state.get("marshals"), dict):
        roster = [str(n) for n in game_state["marshals"] if n]
    if not roster:
        return None
    names = "|".join(re.escape(n) for n in sorted(roster, key=len, reverse=True))
    return re.compile(
        r'\s*,\s*(?=(?:' + HONORIFIC + r')?(?:' + names + r')\s+(?:'
        + _second_order_verbs() + r')\b)',
        re.IGNORECASE)
# CR-7-3 (CQ-10): the BARE COMMA before an order verb is the fifth boundary.
# `Ney, fortify, attack Mack` had no boundary at all, so the swallow CR-7-1
# closed on four tail forms survived on this one, and `march to Swabia,
# attack Mack` lost its arrival. A comma is ALSO the address separator
# ("Ney, attack Mack"), so this pattern is only ever a candidate: the
# caller's `fast_parse(head)` gate (FA-50's own) refuses a bare name as a
# head, which is what keeps every address form whole.
_COMMA_VERB_SPLIT_RE = LeveredPattern(
    r',\s*(?=(?:' + _SECOND_ORDER_VERBS_WIDE + r')\b)',
    r',\s*(?=(?:' + _SECOND_ORDER_VERBS + r')\b)', re.IGNORECASE)
# A head must OPEN with an order verb once its address is stripped —
# "the Guard, attack Mack" (a unit whose name is a verb) and "should Mack
# advance, fortify" (an inversion the guards refuse) are not heads. The
# comma arm is conservative by design: a head it does not recognise is
# simply not split, which is the pre-CR-7-3 behaviour.
_HEAD_VERB_TAIL = (
    r'|unfortify|form|stand|stay|rest|dig|secure|cancel|halt|go|wait|take'
    + r'|fall|pull|retire|press|proceed|head|make|deploy|relocate|journey|travel'
    + r'|hunt|track|follow|give|link|come|rally|shore|combine|assist|aid|bolster'
    + r'|join|cover|screen|shield|protect|guard|lay|land|set|order|propose|declare'
    + r'|offer|sponsor|invest|release|cede|assess|gather|grant|revoke|endow|buy'
    + r'|purchase|hire')
_HEAD_VERB_ALTERNATION = _SECOND_ORDER_VERBS + _HEAD_VERB_TAIL
_HEAD_VERB_ALTERNATION_WIDE = _SECOND_ORDER_VERBS_WIDE + _HEAD_VERB_TAIL
_HEAD_OPENS_SRC = (
    r"^\s*(?:(?:" + HONORIFIC + r")?[A-Za-z][A-Za-z'’-]*"
    r"(?:\s+and\s+(?:" + HONORIFIC + r")?[A-Za-z][A-Za-z'’-]*)?\s*,\s*)?"
    r"(?:{alternation})\b")
_HEAD_OPENS_WITH_A_VERB_RE = LeveredPattern(
    _HEAD_OPENS_SRC.replace("{alternation}", _HEAD_VERB_ALTERNATION_WIDE),
    _HEAD_OPENS_SRC.replace("{alternation}", _HEAD_VERB_ALTERNATION),
    re.IGNORECASE)
# The hold IDIOMS. These are one order, not two, and `llm_client`'s own hold
# branch enumerates them verbatim — "defend and hold", "fortify and hold",
# "secure and hold". `defend and hold belgium` and `Ney, fortify and hold
# position` are pinned in the golden corpus and in
# test_systems_audit_v2_session5; splitting them would turn a single order
# into an order plus a warning about a clause the player never meant to give.
# A drift pin holds this list against `llm_client`'s.
_HOLD_IDIOM_RE = re.compile(r'\b(?:defend|fortify|secure)\s+and\s+hold\b',
                            re.IGNORECASE)


def sequel_note(tail: str) -> str:
    """CR-7-3: the ONE sentence the parser attaches for a dropped tail. It
    states the rule and names the tail; what happens to the tail next — on
    the line for the player's seal, held back for its moment, or refused as
    a contradiction — is `backend.commands.relay`'s sentence, appended by
    main.py once the head has executed. (Before CR-7-3 this read "must
    follow as its own command", which invited a contradictory tail to be
    re-sent as-is — the user's note of September 22, 2026.)"""
    return (f'One order at a time, Sire — I have relayed the first. '
            f'"{tail}" waits behind it.')


def _is_telegraph_head(first: str, game_state) -> bool:
    """DD-0 S4: `<our marshal>[,:]? (to )?<a province the map knows>` and
    nothing else — the telegraph (S3b's separators, W7's "Ney to Swabia")."""
    names = _player_marshal_names(game_state)
    places = _game_state_dict_p(game_state, "map_data")
    if not names or not places:
        return False
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    m = re.match(r"^\s*(?:(?:marshal|general|prince)\s+)?(?:" + alt + r")\s*[,:]?\s*(?:to\s+)?"
                 r"(?P<place>[A-Za-z][\w'’ -]*?)\s*[.!]*$", first, flags=re.IGNORECASE)
    if not m:
        return False
    typed = m.group("place").strip().lower()
    return any(str(p).lower() == typed for p in places)


def _own_names(world) -> list:
    """Row IC, Session 3: the names of our men on their own."""
    if world is None:
        return []
    try:
        from backend.game_logic import own_order as _own
        return [m.name for m in _own.men(world)]
    except Exception as exc:
        report(exc, "parser._own_names")
        return []


def _attach_own(result, world, marks, risk_words, second):
    """Row IC, Session 3 (§8.2): the parse of a task ON HIS OWN carries `own` —
    {kind: "give", task, target, risk, second, marks}. ON HIS OWN when the line
    says so (a mark of judgement — then always, and a man who cannot be set is
    told why), or when a how-bold word rides a task to a bold or careful man
    who may be set on his own now (else the word stays "Not taken", as for an
    exact order, and the read-back says why)."""
    if not (isinstance(result, dict) and result.get("success") and world is not None
            and hasattr(world, "get_marshal") and hasattr(world, "get_region")):
        return result
    command = result.get("command") if isinstance(result.get("command"), dict) else None
    if not command or not command.get("marshal"):
        return result
    from backend.ai import task_words as _tw
    from backend.game_logic import own_order as _own
    words = [str(w).lower() for w in (risk_words or [])]
    step = 0
    for word in words:
        if word in _tw.BOLDER_WORDS:
            step = 1
        elif word in _tw.CAREFUL_WORDS:
            step = -1
    task, target = _own.task_of_parse(world, result)
    marshal = world.get_marshal(str(command.get("marshal")))
    if marshal is None:
        return result
    if not marks:
        # a how-bold word alone makes a STANDING task his own (or a take of a
        # place) — never a one-turn attack on a man ("Ney, attack Mack only at
        # good odds" stays the attack, the words not taken)
        if not words or not task:
            return result
        if not result.get("is_strategic") and task != "take":
            return result
        if _own.why_not(world, marshal, task, replacing=_own.on_his_own(marshal)):
            return result
    result["own"] = {"kind": "give", "task": task, "target": target, "risk": step,
                     "second": second or "", "marks": list(marks or []), "words": words}
    if words:
        result["own_risk_words"] = words
        result.pop("risk_words", None)
    return result


def _player_marshal_names(game_state) -> list:
    world = (game_state or {}).get("world")
    player = getattr(world, "player_nation", None)
    return [name for name, m in (getattr(world, "marshals", {}) or {}).items()
            if getattr(m, "nation", None) == player]


def _game_state_dict_p(game_state, key: str) -> dict:
    """The parser's copy of `llm_client._game_state_dict` (a real dict or {})."""
    if not isinstance(game_state, dict):
        return {}
    value = game_state.get(key)
    return value if isinstance(value, dict) else {}


def _tail_names_a_foe(tail: str, game_state) -> bool:
    """UI6-X41: the tail names an enemy commander (his NAME is public, the
    fog keeps only his place) - so it carries its own object even where the
    fast layer binds nothing for a man out of sight."""
    lowered = tail.lower()
    return any(re.search(r'\b' + re.escape(f.lower()) + r'\b', lowered)
               for f in foe_names_for_guards(game_state) if f)


def _split_sequential_orders(command_text: str, game_state=None):
    """Split "<first order>, then <second order>" into (first, tail), or
    None when the command is not a sequential compound.

    FA-50 widens the boundary from `then` alone to `;` and to `and` before a
    second marshal. The bare `and <verb>` arm is decided by the caller,
    which alone can trial-parse both clauses.
    """
    match = _SEQUEL_SPLIT_RE.search(command_text)
    if not match:
        match = _SEMICOLON_SPLIT_RE.search(command_text)
    if not match:
        names = _player_marshal_names(game_state)
        if names:
            pattern = _AND_MARSHAL_SPLIT_RE_TEMPLATE.format(
                honorific=HONORIFIC,
                names="|".join(re.escape(n) for n in sorted(names, key=len,
                                                            reverse=True)),
                verbs=_second_order_verbs())
            match = re.search(pattern, command_text, re.IGNORECASE)
            # SF-CMD-1 W5 / CRT-11 (Oct 3, 2026): ", Davout support him" —
            # a comma before a SECOND marshal of ours and an order verb is
            # the same boundary as "and Davout". The head keeps its man; the
            # tail rides the relay, where "him" is the man the head addressed
            # (`context_carryover._last_addressed_marshal`).
            if not match and THE_SECOND_NAME_IS_HEARD_AT_A_COMMA:
                pattern = _COMMA_MARSHAL_SPLIT_RE_TEMPLATE.format(
                    honorific=HONORIFIC,
                    names="|".join(re.escape(n) for n in sorted(names, key=len,
                                                                reverse=True)),
                    verbs=_second_order_verbs())
                match = re.search(pattern, command_text, re.IGNORECASE)
    if not match:
        return None
    first = command_text[:match.start()].strip().rstrip(',;')
    tail = command_text[match.end():].strip()
    if not first or not tail:
        return None
    # CR-7-1: an attack tail fuses onto a head that can carry an arrival,
    # and onto nothing else (`_head_can_carry_arrival`, the positive rule);
    # CC-4 / D7: an arrival verb onto a march (`_tail_fuses_onto_head`).
    if _tail_fuses_onto_head(first, tail):
        # CR-7-3: a THIRD clause behind the arrival tail was lost in silence
        # ("march to Swabia then attack Mack then fortify" → the fortify
        # vanished). Re-scan the tail for the next boundary: the arrival
        # idiom keeps its two clauses and whatever lies past them is the
        # sequel that is reported.
        rest = _SEQUEL_SPLIT_RE.search(tail)
        if not rest:
            rest = _SEMICOLON_SPLIT_RE.search(tail)
        if not rest:
            rest = _COMMA_VERB_SPLIT_RE.search(tail)
        if rest and tail[:rest.start()].strip() and tail[rest.end():].strip():
            head = command_text[:match.end()] + tail[:rest.start()]
            return (head.strip().rstrip(',;'), tail[rest.end():].strip())
        return None
    return (first, tail)


# ══════════════════════════════════════════════════════════════════════════
# NP-1 — THE EMPEROR'S HAND (NAPOLEON_SPEC.md §4.1)
# Sovereign address normalization: orders to the sovereign are the player's
# own will, so they accept first-person phrasing. A raw-string rewrite at
# the TOP of parse (the CR-4 precedent) so the fast parser, the LLM, fuzzy
# matching and detect_strategic_command all agree by construction. Fires
# ONLY when a sovereign exists in the player roster — every other world
# parses byte-identically (the NP dormancy pin).
# ══════════════════════════════════════════════════════════════════════════

# The ONE military/movement verb set both no-comma arms gate on. Kept as
# a single source so the Emperor-lead and first-person forms can never
# drift apart (they did: the lead arm shipped with no verb requirement at
# all — see below).
# NP-V follow-up: EVERY verb here must be one the parser can actually act
# on, or the rewrite binds the Emperor to an order the executor then
# refuses — the advisory-diverges-from-executor shape this project keeps
# fighting. Measured at the endpoint, which retired four: `ride` and
# `advance` (both shipped in the NP-1 list and neither parses) and
# `take`/`besiege` (added, then measured, then dropped).
#
# ⚠ The spec's own worked example — §4.1 "the Emperor will take Vienna" —
# therefore does NOT rewrite, because `take` is not a verb this game has.
# The spec is wrong there, not the code; recorded in §15.8.
#
# `test_every_sovereign_order_verb_actually_parses` is the standing guard.
_SOVEREIGN_ORDER_VERBS = (
    r"attack|march|move|withdraw|retreat|fortify|"
    r"hold|scout|charge|bombard|defend|pursue|assault|storm|drill|"
    r"seize|garrison|reinforce|support")
# S3b (October 10, 2026): the inflected / modal rewrite also reads these —
# they need an object to parse ("advances ON Munich", "relocates his corps
# TO Nivernais"), so they are not in the bare-verb constant the SF-CMD-2 pin
# walks for every marshal.
_INFLECTED_ORDER_VERBS = (_SOVEREIGN_ORDER_VERBS + r"|relocate|advance|proceed|cover|head|go|entrench"
                          # DD0-18 (c) (S4 part 4, October 11, 2026): the fifth
                          # set's inflected register — "Murat rides to Nivernais",
                          # "Massena digs in at Milan", "Davout stands fast at
                          # Rhineland", "Lannes forms square against …", and the
                          # sixth set's "takes his men to", "gallops to", "stays
                          # at", "falls upon", "engages".
                          r"|ride|dig|stand|form|retire|gallop|stay|take|fall|engage|shift")
_SOVEREIGN_MODALS = r"(?:(?:will|shall|must|am\s+going\s+to)\s+)?"

# "(the) Emperor, attack Vienna" — today this hard-errors
# "Marshal 'Emperor' not found".
_SOVEREIGN_EMPEROR_COMMA_RE = re.compile(
    r"^\s*(?:the\s+)?emperor\s*[,:]\s*", re.IGNORECASE)
# "the Emperor will march to Swabia" — the no-comma form.
#
# NP-V follow-up: this arm originally required only the article and NO
# verb, so ANY sentence opening "the Emperor …" was rewritten into an
# order — including one about a DIFFERENT sovereign. Measured:
#   "the Emperor of Austria demands Venetia"
#       -> "Napoleon, of Austria demands Venetia"
#   "the Emperor is displeased"  -> "Napoleon, is displeased"
# It now gates on the same verb set as the first-person arm, so a title
# ("the Emperor of Austria") and a remark ("the Emperor is displeased")
# both pass through untouched.
# The modal is CONSUMED, not carried, so this arm strips to the verb
# exactly as the first-person arm does — otherwise "the Emperor will take
# Vienna" rewrote to "Napoleon, will take Vienna" and the parser, which
# has no "will take" verb, dropped the whole order.
_SOVEREIGN_EMPEROR_LEAD_RE = re.compile(
    r"^\s*the\s+emperor\s+" + _SOVEREIGN_MODALS
    + r"(?=(?:" + _SOVEREIGN_ORDER_VERBS + r")(?:e?s)?\b)",
    re.IGNORECASE)
# T0-C (CMDFEEL-6, GR-26): the SUBJECT forms. The possessive — "the
# Emperor's corps will move to Orleanais" — consumes the men and the modal
# and gates on the same verb set as the lead arm; the narration verb — "the
# Emperor orders a general attack on Swabia" — consumes the verb and the
# article, and the function gates the rest on an order verb (so "the Emperor
# orders his dinner" passes untouched). "the Emperor orders Ney to attack
# Mack" is the tell idiom ("order Ney to attack Mack") and is handed to it.
_SOVEREIGN_EMPEROR_POSSESSIVE_RE = re.compile(
    r"^\s*the\s+emperor['’]s\s+(?:own\s+)?"
    r"(?:corps|army|men|troops|guard|column|division|command|cavalry|horse|guns|infantry)\s+"
    + _SOVEREIGN_MODALS
    + r"(?=(?:" + _SOVEREIGN_ORDER_VERBS + r")(?:e?s)?\b)",
    re.IGNORECASE)
_SOVEREIGN_EMPEROR_ORDERS_RE = re.compile(
    r"^\s*the\s+emperor\s+(?:orders|commands|directs|decrees|has\s+ordered|will\s+order)\s+"
    r"(?:(?:an?|the)\s+)?",
    re.IGNORECASE)
_SOVEREIGN_ORDERS_A_MAN_RE = re.compile(
    r"^\s*(?:" + HONORIFIC + r")?[A-Z][A-Za-z'’-]+\s+to\s+[a-z]", re.IGNORECASE)
# Leading first person with a military/movement verb ONLY (gate b) —
# "I will march to Ulm", "I'll attack Vienna", "I ride for the Rhine".
# Diplomacy keeps its verbs (no "I offer/I propose" forms rewrite).
_SOVEREIGN_FIRST_PERSON_RE = re.compile(
    r"^\s*i(?:['’]ll)?\s+" + _SOVEREIGN_MODALS
    + r"(?P<verb>" + _SOVEREIGN_ORDER_VERBS + r")\b",
    re.IGNORECASE)
# "march to Ulm myself" / "scout Bavaria in person" — trailing marker.
#
# ⚠ NP promise audit (Aug 15, 2026): this arm shipped with NO verb gate —
# the third sibling of the defect §15.8 item 3 fixed for the Emperor-lead
# arm, left live here. §4.1's gate (b) is "military/movement verbs only;
# diplomacy keeps its verbs", and without it every trailing-"myself"
# sentence became an order to the Emperor:
#   "I will offer an alliance to Prussia myself"
#       -> "Napoleon, I will offer an alliance to Prussia"
#   "review the terms myself"     -> "Napoleon, review the terms"
# Measured at the mock layer the outcomes happened to be unchanged (the
# keyword parser ignores the prefix), so nothing complained — but the
# rewrite runs UPSTREAM OF BOTH PARSERS, so in live mode the LLM is handed
# a marshal-addressed diplomatic sentence and invited to make it a
# marshal's order. The body must contain a real order verb, exactly as the
# other two arms require.
_SOVEREIGN_SELF_MARKER_RE = re.compile(
    r"\b(?:myself|in\s+person)\s*[.!]?\s*$", re.IGNORECASE)
# ───────────────────────────────────────────────────────────────────────────
# SF-CMD-2's head (Score Finish Step 7, October 4, 2026) — NPC-9 / NP-X1: A
# REFLEXIVE IS NEVER A PLACE. The marker above is `$`-anchored, so a "myself"
# mid-sentence was never consumed: `I will march to Lorraine myself and attack
# Mack` marched the Emperor to "Lorraine Myself" for an action, and `I will
# take the field myself and march to Lorraine` asked which marshal. And the
# strip lived only inside the sovereign normaliser, so on a board with no
# Emperor `Ney, march to Lorraine myself` took a 2-action march on "Lorraine
# Myself" (all measured at `POST /command`). The marker is read ANYWHERE now:
# with an Emperor on the board the first-person line is his (the normaliser's
# own arms); on every board the reflexive is taken out of the line after that,
# so it never reaches a destination; with no Emperor the first person is
# nobody's and the ordinary ask follows ("Which marshal shall march to
# Lorraine?"). Lever down: the `$`-anchored marker, the sovereign-only strip.
# ───────────────────────────────────────────────────────────────────────────
A_REFLEXIVE_IS_NEVER_A_PLACE = True
_SELF_MARKER_ANYWHERE_RE = re.compile(
    r"\s*,?\s*\b(?:by\s+)?(?:myself|in\s+person)\b(?:\s*[.!]+(?=\s*$))?",
    re.IGNORECASE)


def strip_self_markers(text: str) -> str:
    """NPC-9 / NP-X1: every reflexive self-marker taken out of the line."""
    if not A_REFLEXIVE_IS_NEVER_A_PLACE or not text:
        return text
    if not _SELF_MARKER_ANYWHERE_RE.search(text):
        return text
    out = _SELF_MARKER_ANYWHERE_RE.sub("", text)
    out = re.sub(r"\s+([,;:.!?])", r"\1", re.sub(r"\s{2,}", " ", out)).strip()
    return out or text
_SOVEREIGN_BODY_HAS_VERB_RE = re.compile(
    r"\b(?:" + _SOVEREIGN_ORDER_VERBS + r")(?:e?s|ing|ed)?\b", re.IGNORECASE)


def _find_player_sovereign(world=None) -> Optional[str]:
    """The player roster's standing sovereign marshal name, or None.

    Read from the live world (the CR-0 discipline). NP-X10 (Score Finish
    Step 7 slice 5a): the `game_state` fallback was production-dead — it read
    a `personality` key the LLM game-state marshals dict never carries, so it
    returned None even when it ran — and is deleted. No world, no sovereign.
    """
    if world is not None:
        player_nation = getattr(world, "player_nation", None)
        for m in getattr(world, "marshals", {}).values():
            # NP-V (adversarial review P1, reproduced through /command): a
            # CAPTURED sovereign must not resolve here. The PC15-4
            # lost-marshal guard runs upstream in main.py and keys on a
            # leading comma-address, so it never sees "I fortify" /
            # "Emperor, fortify" / "march to X myself" — the prisoner
            # accepted orders, was charged AP, and (worse) came home from
            # captivity fortified and locked in a stance he never chose.
            # `context_carryover._player_sovereign_name` already filtered
            # this; the two seams now agree.
            if (m.nation == player_nation
                    and getattr(m, "is_sovereign", False)
                    and not getattr(m, "captured_by", "")):
                return m.name
        return None
    return None


# SF-CMD-1 W6 — the epithets. The two the player learns from history and
# from the game's own card; the authored `ability.name` of every marshal of
# ours joins them at parse time (names only — Golden Rule 6).
EPITHETS_RESOLVE = True
MARSHAL_EPITHETS = {
    "iron marshal": "Davout",
    "the iron marshal": "Davout",
    "bravest of the brave": "Ney",
    "the bravest of the brave": "Ney",
}
_EPITHET_HEAD_RE = re.compile(
    # S4 part 3: the epithet under a modal too — "The bravest of the brave is
    # to go at the Austrians" (the fourth set) → "Ney, go at the Austrians".
    r"^\s*(?P<epithet>[A-Za-z][\w'’ -]{3,40}?)\s*(?:[,:]|\s+(?:will|shall|is\s+to|should|must)\s+)\s*(?=\S)")


def _epithet_table(game_state, world) -> Dict[str, str]:
    table = dict(MARSHAL_EPITHETS)
    marshals = {}
    if world is not None:
        marshals = getattr(world, "marshals", None) or {}
    for name, m in marshals.items():
        if getattr(m, "nation", None) != getattr(world, "player_nation", None):
            continue
        ability = getattr(m, "ability", None) or {}
        title = str(ability.get("name") or "").strip().lower() if isinstance(ability, dict) else ""
        if title and title not in table:
            table[title] = name
            table["the " + title] = name
    return table


def rewrite_epithets(command_text: str, game_state, world) -> str:
    """"Iron Marshal, dig in" -> "Davout, dig in"; the epithet must be the
    ADDRESS (head + comma) so a sentence that merely mentions it is left
    alone. Only our own marshals' names are substituted."""
    if not EPITHETS_RESOLVE or not command_text:
        return command_text
    out = command_text
    m = _EPITHET_HEAD_RE.match(out)
    if m:
        key = re.sub(r"\s+", " ", m.group("epithet").strip().lower())
        name = _epithet_table(game_state, world).get(key)
        if name:
            out = f"{name}, {out[m.end():]}"
    # DD0-13 (S4 part 3, October 10, 2026): the epithet as the OBJECT —
    # "Murat will support the Iron Marshal" → "Murat, support Davout". Only
    # the two historical epithets (never an ability's name, which may be a
    # common phrase), and never at the head (the address rule above).
    for key, name in MARSHAL_EPITHETS.items():
        if key.startswith("the "):
            continue
        out = re.sub(r"(?<!^)\b(?:the\s+)?" + re.escape(key) + r"\b", name, out, flags=re.IGNORECASE)
    return out


# SF-CMD-1 (ii), the fresh census — the plain attack forms.
PLAIN_ATTACK_FORMS_RESOLVE = True
# SF7-X43 (Score Finish Step 7's exit, October 5, 2026): the period's idiom
# for a subsidy — "Have Talleyrand back Prussia's quarrel with Austria - a
# couple of hundred gold a turn" — answered "Sire, I await your instructions
# regarding Prussia" (SF-V9's HOLD arm, the one blind order still unread).
# Backing (bankrolling, funding, financing) a court's quarrel, cause, claim
# or grievance WITH or AGAINST another court is `sponsor <court> against
# <court>` — the verb's own executor then prices it and answers for the
# design it would arm. Only when both are courts the world knows; the tail
# (the sum) rides on. False = the shrug.
A_BACKED_QUARREL_IS_A_SPONSORSHIP = True
_BACKED_QUARREL_RE = re.compile(
    r"^\s*(?:(?:have|get|let)\s+talleyrand\s+|talleyrand,\s*)?"
    r"(?:back|bankroll|fund|finance)\s+(?P<recipient>[A-Za-z][\w' -]{2,30}?)'s\s+"
    r"(?:quarrel|cause|claim|grievance|feud|war|designs?)\s+(?:with|against|on)\s+"
    r"(?P<aim>[A-Za-z][\w' -]{2,30}?)(?P<tail>\s*(?:[-,;:].*)?)$",
    re.IGNORECASE)


def _known_court(world, phrase: str):
    """The court key a phrase names (its key or its display name, any
    case), or None."""
    if world is None or not phrase:
        return None
    from backend.display_names import display_nation
    wanted = re.sub(r"^the\s+", "", phrase.strip().lower())
    try:
        courts = list(world.get_active_nations())
    except Exception as exc:
        report(exc, "parser._known_court: list / world.get_active_nations")
        return None
    for court in courts:
        shown = re.sub(r"^the\s+", "", str(display_nation(court)).lower())
        if wanted in (str(court).lower(), shown):
            return court
    return None


def rewrite_plain_attack_forms(command_text: str, game_state):
    """"hit Mack" -> "attack Mack" when Mack is a foe the parser knows; "send
    Murat after Mack" -> "Murat, pursue Mack" when Murat is ours. Anything
    else is untouched. Returns (text, changed)."""
    if not PLAIN_ATTACK_FORMS_RESOLVE or not command_text:
        return command_text, False
    enemies = []
    ours = []
    if isinstance(game_state, dict):
        if isinstance(game_state.get("enemies"), dict):
            enemies = [str(n) for n in game_state["enemies"]]
        if isinstance(game_state.get("marshals"), dict):
            ours = [str(n) for n in game_state["marshals"]]
    world = game_state.get("world") if isinstance(game_state, dict) else None
    if world is not None:
        try:
            enemies = [m.name for m in world.marshals.values()
                       if m.nation != world.player_nation] or enemies
        except Exception as exc:
            report(exc, "parser.rewrite_plain_attack_forms: world.marshals.values")
    text = command_text
    changed = False
    from backend.ai.llm_client import name_match_patterns
    def _forms(n):
        return sorted({p for p in name_match_patterns(n)} | {n}, key=len, reverse=True)
    if A_BACKED_QUARREL_IS_A_SPONSORSHIP:
        bq = _BACKED_QUARREL_RE.match(text)
        if bq:
            recipient = _known_court(world, bq.group("recipient"))
            aim = _known_court(world, bq.group("aim"))
            if recipient and aim and recipient != aim:
                return f"sponsor {recipient} against {aim}{bq.group('tail')}", True
    m = re.match(r"^\s*pledge\s+(?:france|us|ourselves|the empire)\s+to\s+(?:defend|protect|guarantee|stand by)\s+"
                 r"(?P<court>[A-Za-z][\w' -]{2,30}?)(?:'s\s+(?:borders|independence|frontiers?|soil))?\s*[.!]*$", text, re.I)
    if m:
        return f"guarantee {m.group('court').strip()}", True
    for foe in enemies:
        for form in _forms(foe):
            new = re.sub(r"\b(?:hit|smash|strike at|strike)\s+(?:the\s+)?" + re.escape(form) + r"\b",
                         "attack " + form, text, count=1, flags=re.I)
            if new != text:
                text, changed = new, True
                break
        if changed:
            break
    # (DD-0 S4 tried "hit / smash the <demonym>" → "attack the <demonym>" here
    # and withdrew it: `tests/test_iq9_keyless_parser_gate.py` pins "Ney, hit
    # the Prussians hard" as a phrasing the keyless gate hands to the LIVE
    # parser, and that gate is the authority. "hit the Austrians" stays the
    # keyed arm's line.)
    for name in ours:
        for form in _forms(name):
            m = re.match(r"^\s*send\s+" + re.escape(form) + r"\s+after\s+(?P<foe>.+)$", text, re.I)
            if m:
                text, changed = f"{name}, pursue {m.group('foe')}", True
                break
        if changed and text.startswith(name + ","):
            break
    return text, changed


# ── RS-11 (Oct 3, 2026): "take <province>" is an OBJECTIVE ──────────────────
# "Bernadotte, take Bohemia", "take Tyrol", "Iron Marshal, take Swabia" and
# "go and take Bohemia" shrugged keyless ("take" is deliberately NOT a parse-
# seam verb — `attack_vocabulary`'s pinned exclusion: "take care of X", "what
# would it take"). The narrow rule reads "take" only when its object is a
# PROVINCE or a foe on the board, and resolves the objective to a marshal and
# a road the march law allows:
#   * a foe at war  -> "attack <him>" (out of range, the attack road's own
#     pursuit upgrade carries him);
#   * a hostile province (held by a court at war with us, or a foe we can see
#     stands on it) within the marshal's reach -> "capture <it>", the capture
#     verbs' own attack road; beyond his reach -> "march to <it> and attack",
#     a standing march with the attack on arrival, its road read by the march
#     law at issuance (CRT-4) and refused free when there is none;
#   * any other province -> "march to <it>".
# No marshal named: the man in reach takes it (the bare-attack pick, S5-D1),
# else the man with the shortest lawful road (`strategic.nearest_lawful_
# marcher`), named in the reply. "take care of", "take the field" and "what
# would it take" never match: their object is no province and no foe.
TAKE_IS_AN_OBJECTIVE = True
_TAKE_TAIL = (r"take\s+(?:the\s+(?:province|city|town|fortress|capital|citadel|region)\s+of\s+)?"
              r"(?P<obj>[A-Za-z][\w'’ -]*?)(?:\s+(?:prisoner|captive|alive))?"
              r"(?P<rest>\s*(?:[,;].*|\s+(?:and|then)\s+.*)?)\s*[.!]*$")
_TAKE_RE = re.compile(
    r"^(?P<head>\s*(?:(?P<addr>(?:" + HONORIFIC + r")?[A-Za-z][\w'’-]*"
    r"(?:\s+[A-Za-z][\w'’-]*)?)\s*[,:]\s*)?)"
    r"(?:(?:please|now|go\s+and|go|then)\s+)?" + _TAKE_TAIL,
    re.IGNORECASE)


def _take_object(world, obj: str, player: Optional[str]):
    """``("province", name)`` / ``("foe", name)`` / ``(None, None)``."""
    obj = (obj or "").strip()
    if not obj:
        return None, None
    for name in (getattr(world, "regions", None) or {}):
        if name.lower() == obj.lower():
            return "province", name
    # a court is not a province: the capture road's own answer names its
    # provinces ("Bavaria is a nation, not a province …")
    if resolve_typed_nation(obj, world):
        return "nation", obj
    from backend.ai.llm_client import name_match_patterns
    for marshal in (getattr(world, "marshals", None) or {}).values():
        if getattr(marshal, "nation", None) == player:
            continue
        forms = {marshal.name.lower()} | {f.lower() for f in name_match_patterns(marshal.name)}
        if obj.lower() in forms:
            try:
                at_war = world.is_at_war(player, marshal.nation)
            except Exception as exc:
                report(exc, "parser._take_object: world.is_at_war")
                at_war = False
            return ("foe", marshal.name) if at_war else (None, None)
    return None, None


def _province_is_hostile(world, province: str, player: Optional[str]) -> bool:
    region = (getattr(world, "regions", None) or {}).get(province)
    controller = getattr(region, "controller", None)
    try:
        if controller and controller != player and world.is_at_war(player, controller):
            return True
        return any(e.location == province and int(e.strength) > 0
                   for e in world.get_visible_enemies(player))
    except Exception as exc:
        report(exc, "parser._province_is_hostile: world.is_at_war")
        return False


# ───────────────────────────────────────────────────────────────────────────
# SF-CMD-2's head (Score Finish Step 7, October 4, 2026) — CQ-33: THE GUARD
# MARCHES WITH THE EMPEROR. "with the Guard" is company, not an order: the
# hold family's bare "guard" keyword claimed the NOUN, so `Ney, move to Paris
# with the Guard` and `Ney, scout Swabia with the guard` each became a 2-action
# standing HOLD at Rhineland (measured at `POST /command` on a fresh 1805
# boot), and `recruit 5000 men for the guard` asked "which marshal shall
# hold". The Guard is the Emperor's own corps (the scenario names it so), so
# the phrase is removed BEFORE any reader and the sentence's own verb runs; a
# marshal who is not the Emperor is told the Guard is not his to take. "for
# the Guard" on a levy names the Emperor's corps as the recipient. A sentence
# left with no verb gets the ordinary ask — never a HOLD. `Ney, guard Paris`
# and `guard home waters` (the verb) are untouched. Lever down: the phrase
# reaches the readers as before.
# ───────────────────────────────────────────────────────────────────────────
THE_GUARD_MARCHES_WITH_THE_EMPEROR = True
_GUARD_WORDS = r"(?:the\s+|his\s+|my\s+|our\s+|your\s+)?(?:imperial\s+|old\s+|young\s+)?guards?\b"
_GUARD_COMPANION_RE = re.compile(
    r"\s*,?\s*\b(?:together\s+with|along\s+with|alongside|beside|with)\s+"
    + _GUARD_WORDS, re.IGNORECASE)
_GUARD_BENEFICIARY_RE = re.compile(r"\s*\bfor\s+" + _GUARD_WORDS, re.IGNORECASE)
_LEVY_VERB_RE = re.compile(r"\b(?:recruit|raise|levy|enlist|conscript|draft)\w*\b",
                           re.IGNORECASE)
_LEADING_ADDRESS_NAME_RE = re.compile(
    r"^\s*(?:marshal\s+|general\s+)?(?P<name>[A-Za-z][\w'’-]*(?:\s+[A-Za-z][\w'’-]*)?)\s*[,:]",
    re.IGNORECASE)
GUARD_COMPANION_NOTE = ("The Guard marches with the Emperor alone, Sire — {marshal} "
                        "goes with his own corps.")


def rewrite_guard_company(command_text: str, game_state, world):
    """CQ-33: `(text, note, changed)` — the line with "with the Guard" taken
    out (and "for the Guard" on a levy pointed at the Emperor's corps); the
    note names the Guard's commander when the addressee is someone else."""
    if not THE_GUARD_MARCHES_WITH_THE_EMPEROR or not command_text:
        return command_text, None, False
    text = command_text
    note = None
    sovereign = _find_player_sovereign(world)
    if _GUARD_COMPANION_RE.search(text):
        text = _GUARD_COMPANION_RE.sub("", text)
        head = _LEADING_ADDRESS_NAME_RE.match(text)
        roster = {n.lower(): n for n in _player_marshal_names(game_state)}
        if head:
            words = head.group("name").strip()
            named = roster.get(words.lower()) or roster.get(words.split()[-1].lower())
            if named and named != sovereign:
                note = GUARD_COMPANION_NOTE.format(marshal=named)
    if _GUARD_BENEFICIARY_RE.search(text) and _LEVY_VERB_RE.search(text):
        text = _GUARD_BENEFICIARY_RE.sub(f" with {sovereign}" if sovereign else "", text)
    if text == command_text:
        return command_text, None, False
    text = re.sub(r"\s+([,;:.!?])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()
    return text, note, True


def rewrite_take_objective(command_text: str, game_state, world):
    """RS-11 — ``(text, note)``: "take <province|foe>" restated as the order
    the objective resolves to (see the rule above), and the note naming the
    man the game chose when the line named none. ``(text, None)`` when the
    line is not a take objective."""
    if (not TAKE_IS_AN_OBJECTIVE or not command_text
            or not re.search(r"\btake\b", command_text, re.IGNORECASE)):
        return command_text, None
    if world is None and isinstance(game_state, dict):
        world = game_state.get("world")
    if world is None or not isinstance(getattr(world, "marshals", None), dict):
        return command_text, None
    player = getattr(world, "player_nation", None)
    ours = {m.name.lower(): m for m in world.marshals.values()
            if getattr(m, "nation", None) == player}
    m = _TAKE_RE.match(command_text)
    no_comma_addr = None
    if not m and ours:
        names = "|".join(re.escape(n) for n in sorted(
            (mm.name for mm in ours.values()), key=len, reverse=True))
        m = re.match(r"^(?P<head>\s*(?P<addr>" + names + r")\s+)" + _TAKE_TAIL,
                     command_text, re.IGNORECASE)
        if m:
            no_comma_addr = m.group("addr")
    if not m:
        return command_text, None
    kind, obj = _take_object(world, m.group("obj"), player)
    if kind is None:
        return command_text, None
    rest = m.group("rest") or ""
    addr = (m.group("addr") or "").strip()
    head = m.group("head") or ""
    if no_comma_addr:
        head = f"{no_comma_addr}, "
    marshal = None
    if addr:
        key = re.sub("^" + HONORIFIC, "", addr, flags=re.IGNORECASE).strip().lower()
        marshal = ours.get(key)
        if marshal is None:
            resolved = rewrite_epithets(f"{addr}, hold", game_state, world)
            marshal = ours.get(resolved.split(",", 1)[0].strip().lower())
        if marshal is None:
            # a name nobody has: the verb alone is restated, and the
            # unknown-name refusal answers it (CX-R1 / CR-2)
            return f"{head}capture {obj}{rest}", None
        head = f"{marshal.name}, "
    if kind == "foe":
        return f"{head}attack {obj}{rest}", None
    if kind == "nation":
        return f"{head}capture {obj}{rest}", None
    hostile = _province_is_hostile(world, obj, player)
    if marshal is not None:
        if hostile and world.get_distance(marshal.location, obj) <= marshal.movement_range:
            return f"{head}capture {obj}{rest}", None
        tail = " and attack" if hostile else ""
        return f"{head}march to {obj}{tail}{rest}", None
    # no marshal named: the man in reach (S5-D1's pick), else the shortest
    # lawful road
    if hostile and any(
            int(mm.strength) > 0 and not getattr(mm, "captured_by", "")
            and world.get_distance(mm.location, obj) <= mm.movement_range
            for mm in ours.values()):
        return f"capture {obj}{rest}", None
    from backend.commands.strategic import nearest_lawful_marcher
    chosen, road, _refusal = nearest_lawful_marcher(world, obj)
    if chosen is None:
        return command_text, None
    tail = " and attack" if hostile else ""
    note = (f"{chosen.name} has the shortest open road to {obj}, Sire "
            f"({len(road)} march{'es' if len(road) != 1 else ''}).")
    return f"{chosen.name}, march to {obj}{tail}{rest}", note


# SF-CMD-1 W7 — "Emperor to Rhineland": the telegraphic march.
TELEGRAPHIC_MARCH_RESOLVES = True


def rewrite_telegraphic_march(command_text: str, game_state, world,
                              sovereign_name: Optional[str]) -> str:
    """"<roster name> to <province>" and "(the) Emperor to <province>" ->
    "<Name>, move to <province>". Anchored at both ends: the head must be a
    marshal of ours (or the sovereign's title) and the tail a province the
    map knows, with nothing else in the sentence."""
    if not TELEGRAPHIC_MARCH_RESOLVES or not command_text:
        return command_text
    # DD0-9 (October 10, 2026): the telegraph's other separators — "Marshal
    # Ney: Brabant.", "Murat — Swabia. Go.", "ney frankfurt", "Lannes:
    # Swabia, via the shortest road" — and a trailing "go". Case-sensitive on
    # purpose: the optional second word of `who` is a Capitalised surname
    # ("Archduke John"), never the lowercase "to" of "Emperor to Rhineland".
    m = re.match(r"^\s*(?:[Tt]he\s+)?(?:[Mm]arshal\s+)?(?P<who>[A-Za-z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?)"
                 r"(?:\s+to\s+|\s*[:—–-]+\s*|\s+)"
                 r"(?P<where>[A-Za-z][\w'’ -]{2,40}?)"
                 r"\s*(?:[.,;]\s*(?:[Gg]o|[Nn]ow|via\s+the\s+shortest\s+road|with\s+all\s+speed)\.?)?\s*[.!]*$",
                 command_text)
    if not m:
        return command_text
    who, where = m.group("who").strip(), m.group("where").strip()
    regions = {}
    if isinstance(game_state, dict) and isinstance(game_state.get("map_data"), dict):
        regions = game_state["map_data"]
    elif world is not None:
        regions = getattr(world, "regions", None) or {}
    region = next((r for r in regions if r.lower() == where.lower()), None)
    if not region:
        return command_text
    name = None
    if who.lower() in ("emperor", "napoleon") and sovereign_name:
        name = sovereign_name
    else:
        roster = []
        if isinstance(game_state, dict) and isinstance(game_state.get("marshals"), dict):
            roster = list(game_state["marshals"])
        for cand in roster:
            if who.lower() == str(cand).lower() or who.lower() == str(cand).lower().split()[-1]:
                name = str(cand)
                break
    if not name:
        return command_text
    return f"{name}, move to {region}"


def normalize_sovereign_address(command_text: str,
                                sovereign_name: str) -> str:
    """Rewrite sovereign-address forms to a canonical marshal address.

    Order of rules matters:
      1. Emperor forms first — "Emperor," IS a leading address token today
         (a failed name attempt), so they must run before the gate below.
      2. An explicit address token always wins (gate a: "Ney, I want you
         to move to Lorraine" is Ney's order — corpus row pinned).
      3. The question detector runs before the first-person arm (gate c:
         "Can I attack Vienna?" stays help) — structurally redundant since
         an interrogative lead never matches the first-person regex, but
         kept as the belt the spec names.
    """
    if not sovereign_name or not command_text:
        return command_text

    # The trailing self-marker is CONSUMED, not carried. Live-drive
    # finding (NP-V): keeping it produced the phantom province "Bavaria
    # Myself" — the destination extraction reads to end-of-string and
    # never consults the fuzzy skip lists, so the reflexive-word guards
    # below could not save it. The raw phrasing still survives on the
    # order's `original_command` (rider (d)'s record seam).
    #
    # ⚠ NP promise audit (Aug 15, 2026): that fix stripped the marker
    # inside its OWN arm only, and the two arms above it return first — so
    # the phantom came straight back the moment a player COMBINED the
    # forms, which is the more natural phrasing of the two:
    #   "I will march to Swabia myself"        -> target 'Swabia Myself'
    #   "the Emperor will march to Swabia myself" -> target 'Swabia Myself'
    # Strip once, up front, so every arm below is marker-free. If no arm
    # fires the ORIGINAL text is returned untouched — a sentence we do not
    # rewrite never silently loses a word.
    text = command_text
    if A_REFLEXIVE_IS_NEVER_A_PLACE:
        marker = _SELF_MARKER_ANYWHERE_RE.search(command_text)
        if marker:
            stripped = strip_self_markers(command_text)
            if stripped and stripped != command_text:
                text = stripped
    else:
        marker = _SOVEREIGN_SELF_MARKER_RE.search(command_text)
        if marker:
            stripped = command_text[:marker.start()].rstrip().rstrip(",")
            if stripped:
                text = stripped

    match = _SOVEREIGN_EMPEROR_COMMA_RE.match(text)
    if match:
        return f"{sovereign_name}, {text[match.end():]}"
    match = _SOVEREIGN_EMPEROR_LEAD_RE.match(text)
    if match:
        return f"{sovereign_name}, {text[match.end():]}"
    # T0-C (CMDFEEL-6, GR-26): the title in SUBJECT position — "The Emperor's
    # corps will move to Orleanais" (the possessive: his men are him), "The
    # Emperor orders a general attack on Swabia" (the narration verb; the
    # order after it must carry an order verb, the lead arm's own gate). Both
    # fell through to name resolution as Marshal "Emperor's" / "Emperor".
    match = _SOVEREIGN_EMPEROR_POSSESSIVE_RE.match(text)
    if match:
        return f"{sovereign_name}, {text[match.end():]}"
    match = _SOVEREIGN_EMPEROR_ORDERS_RE.match(text)
    if match:
        rest = text[match.end():]
        if _SOVEREIGN_ORDERS_A_MAN_RE.match(rest):
            # "the Emperor orders Ney to attack Mack" — the tell idiom's own
            # shape ("order Ney to attack Mack"), read by the parser as such.
            return f"order {rest}"
        if _SOVEREIGN_BODY_HAS_VERB_RE.search(rest):
            return f"{sovereign_name}, {rest}"
    if _leading_addressed_token(text):
        # Gate (a): an address token always wins — this stays HIS order.
        # But the marker still must not survive into the destination:
        # "Ney, march to Swabia myself" was parsing to the phantom
        # province 'Swabia Myself'. NP-1 claimed this family closed by
        # adding "myself" to both fuzzy skip lists; it is not, because the
        # destination extraction reads to end-of-string and never consults
        # them (NP-V's own note). Scoped to sovereign worlds, so the
        # dormancy pin is untouched; the general seam is routed (§15.9).
        if marker and text is not command_text and _SOVEREIGN_BODY_HAS_VERB_RE.search(text):
            return text
        return command_text
    if is_question(text):
        return command_text
    match = _SOVEREIGN_FIRST_PERSON_RE.match(text)
    if match:
        return f"{sovereign_name}, {text[match.start('verb'):]}"
    if marker and text is not command_text:
        if _SOVEREIGN_BODY_HAS_VERB_RE.search(text):
            return f"{sovereign_name}, {text}"
    return command_text


# ═══════════════════════════════════════════════════════════════════════
# CRT-2 / CQ-17 (Score Mandate Chunk 3, SR-3b, September 26, 2026) — A REWARD
# GOES TO ITS OBJECT. The three reward verbs carry their RECIPIENT in the
# `marshal` slot (the executor's own rule, `CommandExecutor.
# _MARSHAL_IS_THE_OBJECT`), but both extraction roads bound the ADDRESSEE
# there — the mock chain takes the FIRST player marshal named, the live model
# the man addressed. Measured on a fresh 1805 boot: `Davout, grant Ney a
# rente` answered "Marshal Davout's expectation is already met", `Davout,
# revoke Ney's rente` answered "Marshal Davout holds no rente", and with a
# conquered Swabia staged, `Davout, endow Ney with Swabia` ENDOWED DAVOUT for
# 200 gold and an administrative action — irreversibly, since no verb takes
# an estate back. The rule, read at the parser's shared fuzzy pass so the
# mock and the live road agree: an ADDRESSED reward goes to the first of our
# marshals named AFTER the address; the addressee is decoration (and an
# address that names nobody of ours is still CX-R1's to refuse free). A
# fallen man named there is answered as fallen (`fallen_reward_object_
# refusal`).
# ═══════════════════════════════════════════════════════════════════════
# SF-CMD-1 W1 (Oct 3, 2026): a question is never split into sequential
# orders — "how do Davout and Bernadotte get on" is one question. False
# restores the split (and the dropped tail) on questions.
A_QUESTION_IS_NEVER_SPLIT = True
# SF-CMD-1 W7 / CRT-6: a bare retreat verb with a trailing clause stays a
# retreat ("fall back - I don't like Swabia"); only "to/toward <place>"
# makes it a march. False restores the phantom-destination refusal.
A_REASON_TAIL_IS_NOT_A_DESTINATION = True
# RR2-X12 (SF-RR2's census, October 21, 2026): "Davout strikes Mack, cavalry
# to follow." — the strategic layer read the tail's "follow" as a FOLLOW of
# nobody in particular and its generic target overrode the attack: Davout
# marched to support Bernadotte. An attack the chain read on a named foe is
# never replaced by a support or follow that names no friend (the seam
# `_a_generic_follow_keeps_the_attack`).


def _a_generic_follow_keeps_the_attack(action: str, strategic, target, known_enemies) -> bool:
    """RR2-X12 (the seam): True when a strategic SUPPORT / FOLLOW with no
    named friend would override the attack the chain read on a named foe."""
    return bool(strategic and action == "attack"
                and strategic.get("strategic_type") == "SUPPORT"
                and (strategic.get("target") or "generic") == "generic"
                and (target or "") in (known_enemies or ()))


_DESTINATION_PREPOSITION_RE = re.compile(
    r"\b(?:fall\s+back|withdraw|retire|pull\s+back|retreat)\s+(?:to|towards?|into|on|upon|for)\s+\w",
    re.IGNORECASE)


def _names_a_destination_preposition(text: str) -> bool:
    return bool(_DESTINATION_PREPOSITION_RE.search(text or ""))
REWARD_VERBS = frozenset({"grant_pension", "revoke_pension", "grant_dotation"})

# IQ9-X1 (Score Mandate Chunk 3, SR-3c, September 26, 2026): THE RETRY READS
# THE MARSHAL. `hunt down Mack` — the fast pass's marshal WORD SCAN read
# "down" as a typo of Davout ("Did you mean 'Davout'? ('down' not found)");
# CR-2's one live retry answered correctly (no marshal named, pursue Mack),
# and the retry's own fuzzy pass re-ran the same word scan on the same words,
# so the live call was spent and discarded and the wrong question stood. The
# live model read the whole sentence: on the RETRY its marshal reading stands
# — the word scan is skipped, a marshal it NAMES is still validated, and the
# primary road is unchanged.

# IQ9-X3 (SR-3c): A FAILURE NAMES ITS ROAD. The parser's failure dicts
# carried no `mode`, so `main._PARSE_PROVENANCE` stamped "mock" on a request
# that DID make a live call ("flurble the wibble": one live parse, its
# response stamped as the offline road). Every failure now carries the road
# it came down — the
# live provider when a live call was made (answered, discarded or failed at
# the API), else the offline parser.


def reward_recipient_from_text(command_text: str, roster,
                               world=None) -> Optional[str]:
    """The marshal an ADDRESSED reward names as its object: the first of our
    marshals named after the address — else None (the caller keeps what the
    parse bound). `roster` is the player's marshal names; our own fallen are
    added from `world` so a fallen object is never replaced by the man
    addressed (the fallen-object refusal then answers for him). The sweep
    measured the narrower forms — "only when the addressee is ours", "never
    the addressee himself" — as unobservable on every road, so the rule is
    this one sentence."""
    text = command_text or ""
    match = ADDRESS_TOKEN_RE.match(text)
    if not match or not _leading_addressed_token(text):
        return None
    names = [str(n) for n in (roster or []) if n]
    if world is not None:
        player = getattr(world, "player_nation", None)
        for name, tomb in (getattr(world, "fallen_marshals", None) or {}).items():
            if (tomb or {}).get("nation") == player and name not in names:
                names.append(name)
    return _earliest_named(text[match.end():].lower(), names)


def _earliest_named(text_lower: str, names) -> Optional[str]:
    """The name among `names` whose earliest mention (by any of its match
    patterns, whole words, accents folded) comes first in `text_lower`."""
    from backend.ai.llm_client import fold_accents, name_match_patterns
    folded = fold_accents(text_lower)
    best = None
    for name in names:
        for pattern in name_match_patterns(name):
            found = re.search(r"\b" + re.escape(fold_accents(pattern)) + r"\b",
                              folded)
            if found and (best is None or found.start() < best[0]):
                best = (found.start(), name)
    return best[1] if best else None


def fallen_reward_object_refusal(command_text: str, bound: Optional[str],
                                 roster, world) -> Optional[Dict]:
    """CRT-2 / CQ-17 rider: the refusal when a REWARD names one of our own
    FALLEN marshals as its object — the desk's own sentence for the fallen
    (DESK-15, which keeps FA-47's rule that a dismissed man was never
    destroyed), never a did-you-mean onto a living marshal and never
    "Whose household…?". `bound` is the marshal the parse holds after the
    recipient rule; a living marshal of ours there means the sentence named
    him, so nothing is refused. None when no fallen man is the object."""
    if world is None:
        return None
    player = getattr(world, "player_nation", None)
    tombs = {name: (tomb or {})
             for name, tomb in (getattr(world, "fallen_marshals", None) or {}).items()
             if (tomb or {}).get("nation") == player}
    if not tombs:
        return None
    living = set(str(n) for n in (roster or []) if n)
    if bound and bound in living:
        return None
    if bound and bound in tombs:
        name = bound
    else:
        text = command_text or ""
        match = ADDRESS_TOKEN_RE.match(text)
        rest = text[match.end():] if match else text
        name = _earliest_named(rest.lower(), list(tombs))
    if not name:
        return None
    from backend.ai.question_desk import _answer_own_fallen
    return {
        "error": _answer_own_fallen(world, name, tombs[name]),
        "suggestion": None,
        "kind": "fallen_recipient",
        "unknown_name": name,
        "candidates": [],
    }


def _leading_addressed_token(command_text: str) -> Optional[str]:
    """The leading comma-addressed token ("Murat, charge" → "Murat"), or
    None when the command has no address prefix or it is an interjection /
    bare order verb ("No, charge!")."""
    match = ADDRESS_TOKEN_RE.match(command_text)
    if not match:
        return None
    token = match.group(1)
    if len(token) < 3 or token.lower() in ADDRESS_NON_NAME_WORDS:
        return None
    return token


def _names_the_admiral(token: str, world) -> bool:
    """FA slice 7: the player's fleet has a named admiral (Villeneuve on the
    1805 boot); an address to him on a naval verb is decoration, not a
    marshal typo to clarify.

    Row FUN, S16 (December 15, 2026): so is an address to the fleet by its
    everyday names. "Navy, blockade Britain" was answered "I do not find
    'Navy' in the order of battle, Sire. Did you mean Ney?" — the fleet has no
    marshal to name, and both callers ask this only for a naval verb."""
    if token and token.strip().lower() in FLEET_ADDRESS_WORDS:
        return True
    if not token or world is None:
        return False
    try:
        fleets = getattr(world, "fleets", None) or {}
        record = fleets.get(getattr(world, "player_nation", None)) or {}
        admiral = str(record.get("admiral") or "")
    except Exception as exc:
        report(exc, "parser._names_the_admiral: getattr")
        return False
    return bool(admiral) and token.strip().lower() == admiral.lower()


# WO-1 boundary (review round, Aug 21 2026): a lead followed by one of
# these is NARRATION, not an address — third-person inflections and
# auxiliaries cannot be imperatives, so "Mack is at Swabia, Ney attack him"
# keeps its correct parse while "Kutuzov, retreat" (imperative next word)
# still refuses. Closed-class by construction: only forms an imperative
# order can never take.
_NARRATION_NEXT_WORDS = frozenset({
    "is", "was", "are", "were", "has", "have", "had", "will", "shall",
    "would", "may", "might", "must", "can", "cannot", "seems", "appears",
    "holds", "held", "approaches", "approached", "advances", "advanced",
    "marches", "marched", "moves", "moved", "stands", "stood", "lands",
    "landed", "remains", "remained", "nears", "neared", "retreats",
    "retreated", "withdraws", "withdrew", "flees", "fled", "surrenders",
    "surrendered", "comes", "came", "waits", "waited", "camps", "camped",
    "threatens", "threatened", "sits", "still",
})


def _resolve_enemy_addressee(command_text: str, known_enemies: List[str],
                             known_regions: List[str]):
    """WO-1: the raw command's LEADING token resolved against the enemy
    roster — the addressee register the whole guard family keys on.

    An enemy name in the ADDRESSEE slot is a command TO the enemy, not a
    target reference: "Kutuzov, retreat" executed a bare army-wide retreat
    (every French corps changed province), "Mack, attack Vienna" sent the
    whole army at Swabia, "Kutuzov, scout Swabia" made Soult scout. Keyed
    on the name's leading position, never the comma — "Kutuzov retreat"
    without one behaved identically. Returns `(enemy_name, arm, token)`
    with arm in {"exact", "typo"}, or None when the lead is not an enemy
    addressee.

    Deliberate boundaries:
    * a lead that is ALSO a region name is NOT treated as an enemy
      ("Vienna, hold" stays a region address) — but the EXACT enemy roster
      is consulted first, so a real commander who shares a province name is
      still refused by name. ⚠ AMENDED by WO slice 10, September 1, 2026:
      this clause used to read "`Brunswick` … resolves as the province, the
      recorded WO-13 collision rule", and that was false in both halves.
      There is no province-addressee route at all, and the carve-out was
      letting the player COMMAND the Prussian marshal Brunswick. The rule,
      stated once in `executor._correction_survives`, is that the name means
      the MAN wherever a man can be meant; the province is reached by a
      region-only verb (`move to Brunswick`);
    * possessive leads are narration, not address ("Kutuzov's corps…"),
      and so is a lead followed by a third-person/auxiliary form
      (`_NARRATION_NEXT_WORDS` — none of them can be an imperative, so
      "Mack has surrendered, march on Vienna" keeps its pre-guard parse
      while "Mack, attack Vienna" still refuses);
    * the TYPO arm requires the explicit comma-address shape AND a token
      that is not ordinary English (`_NON_TARGET_WORDS` — "More, cavalry
      to the front" must never become Moore); the CALLER additionally
      gives the player roster right of first refusal on typo'd addresses
      ("Mark, attack" belongs to the CR-2 did-you-mean flow, not to an
      enemy refusal).
    """
    text = command_text.strip()
    honorific = re.match("^" + HONORIFIC, text, flags=re.IGNORECASE)
    if honorific:
        text = text[honorific.end():]
    words = text.split()
    if not words:
        return None

    def _narration_follows(n_words: int) -> bool:
        if len(words) <= n_words:
            return False
        next_word = words[n_words].strip(",:;.!?-—").lower()
        return next_word in _NARRATION_NEXT_WORDS

    region_forms = set()
    for region in known_regions:
        region_forms.add(region.lower())
        region_forms.add(_CAMEL_SPLIT_RE.sub(" ", region).lower())
    enemy_forms = {}
    for enemy in known_enemies:
        enemy_forms[enemy.lower()] = enemy
        enemy_forms[_CAMEL_SPLIT_RE.sub(" ", enemy).lower()] = enemy

    for n_words in (2, 1):
        if len(words) < n_words:
            continue
        token = " ".join(words[:n_words]).rstrip(",:;.!?").strip()
        token_lower = token.lower()
        if (len(token_lower) < 3
                or token_lower in ADDRESS_NON_NAME_WORDS
                or token_lower.endswith("'s") or token_lower.endswith("s'")
                or token_lower.endswith("’s")):
            continue
        # WO-13: the ENEMY roster is consulted BEFORE the region carve-out.
        # The carve-out exists so an ordinary place word is never read as an
        # address ("Vienna, hold"); it must not shelter a real enemy
        # commander who happens to share a province name. Measured: with the
        # carve-out first, `Brunswick, hold` skipped slice 2's refusal
        # entirely and the executor let FRANCE FORTIFY A PRUSSIAN MARSHAL AT
        # BERLIN — the one collision on the board punched the one hole in
        # slice 2's guard. `Mack` and `Kutuzov` were refused all along; only
        # the province-named marshal escaped.
        match = enemy_forms.get(token_lower)
        if match:
            if _narration_follows(n_words):
                return None
            return (match, "exact", token)
        if token_lower in region_forms:
            return None

    addressed = _leading_addressed_token(command_text)
    if (addressed and addressed.lower() not in region_forms
            and addressed.lower() not in _NON_TARGET_WORDS):
        for enemy in known_enemies:
            if _plausible_name_typo(addressed, enemy):
                return (enemy, "typo", addressed)
    return None


def _edit_distance_at_most(a: str, b: str, limit: int) -> bool:
    """True if Levenshtein(a, b) <= limit. Band-limited DP — strings here
    are short name candidates."""
    if abs(len(a) - len(b)) > limit:
        return False
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        row_min = i
        for j, cb in enumerate(b, 1):
            cost = min(previous[j] + 1,
                       current[j - 1] + 1,
                       previous[j - 1] + (ca != cb))
            current.append(cost)
            row_min = min(row_min, cost)
        if row_min > limit:
            return False
        previous = current
    return previous[-1] <= limit


def _attack_object_commander(command_text: str, enemy_names) -> Optional[str]:
    """UI6-X11: the foreign commander an attack's OBJECT names first, or
    None. The object is `proper_name`'s own grammar (the words after the
    battle verb up to the first comma, conjunction or preposition, a
    leading honorific or filler word aside); the name is matched EXACTLY on
    its full forms — the key and the printed name — so a surname alone, or
    a slip of a name, never binds a man (CRT-2's near-miss ask keeps those).
    PURE."""
    from backend.commands.proper_name import (_BLOCKING_PREFIXES, _FILLER,
                                              attack_tail, object_words)
    tail = attack_tail(command_text or "")
    if tail is None:
        return None
    words = object_words(tail)
    while words and words[0].lower() in _FILLER:
        words = words[1:]
    if not words or words[0].lower() in _BLOCKING_PREFIXES:
        return None
    forms = {}
    for name in enemy_names or ():
        for form in (str(name), humanize_entity_name(str(name))):
            forms.setdefault(form.lower(), str(name))
    for k in range(len(words), 0, -1):
        hit = forms.get(" ".join(words[:k]).lower())
        if hit:
            return hit
    return None


def _closest_by_edit_distance(word: str, names, limit: int = 1):
    """The unique name within `limit` edits of `word` (case-insensitive),
    or None when zero or multiple qualify. Used to keep an edit-distance-1
    enemy-name typo ('Mach') from fuzzy-drifting into a region whose
    partial-ratio score happens to be higher ('La Mancha')."""
    word_lower = word.lower()
    hits = [n for n in names if _edit_distance_at_most(word_lower, n.lower(), limit)]
    return hits[0] if len(hits) == 1 else None


# PARSE-NEG evaluation: ordinary English words the free-text target scan below
# used to fuzzy-match into real provinces. The loose partial-ratio scorer is
# what made the corpus of victims so strange — "not" became Brabant, "how"
# Buxhowden, "able" Naples, "happens" White Russia, "lost" Ulster, "thinking"
# Wales, "square" Normandy, "rente" Crete — and every one of them rode out at
# confidence 0.9, above the LLM-fallback gate, as the province a marshal was
# ordered to attack. This list is the first of two independent gates; the
# second (`_plausible_name_typo`) catches the ones no stopword list can, such
# as "relieved" -> Rhineland.
_NON_TARGET_WORDS = frozenset({
    # determiners / quantifiers / degree
    "all", "any", "both", "each", "every", "few", "many", "more", "most",
    "much", "less", "least", "no", "none", "some", "such", "own", "same",
    "other", "another", "enough", "very", "too", "quite", "rather", "just",
    "only", "even", "still", "again", "also", "once", "twice",
    # pronouns / possessives beyond the existing deixis list
    "his", "hers", "its", "ours", "yours", "theirs", "who", "whom", "whose",
    "what", "which", "why", "how", "when", "where", "whether",
    "myself", "ourselves", "himself", "herself", "themselves", "itself",
    # auxiliaries / modals / common verbs that are never place names
    "are", "was", "were", "been", "being", "has", "have", "had", "does",
    "did", "done", "will", "would", "shall", "should", "can", "could",
    "may", "might", "must", "let", "get", "got", "put", "keep", "kept",
    "make", "made", "take", "took", "give", "gave", "come", "came", "went",
    "know", "knew", "think", "thought", "thinking", "want", "wanted",
    "need", "needed", "like", "liked", "seem", "look", "looking", "tell",
    "told", "say", "said", "ask", "asked", "able", "unable", "happens",
    "happen", "happened", "lost", "lose", "win", "won", "sure", "please",
    "possible", "impossible", "ready", "relieved", "relief",
    # prepositions / conjunctions / connectives
    "about", "above", "across", "after", "against", "along", "among",
    "around", "away", "back", "because", "before", "behind", "below",
    "beneath", "beside", "between", "beyond", "but", "down", "during",
    "except", "from", "into", "near", "off", "onto", "out", "over",
    "past", "since", "than", "through", "toward", "towards", "under",
    "until", "unless", "upon", "with", "within", "without", "while",
    "whilst", "however", "instead", "therefore", "though", "although",
    # military prose nouns that are not places
    "attacking", "attacked", "defending", "defended", "moving", "moved",
    "holding", "held", "advance", "advancing", "retreating", "retreated",
    "position", "positions", "ground", "line", "lines", "flank", "flanks",
    "front", "rear", "centre", "center", "wing", "wings", "square",
    "formation", "column", "columns", "corps", "division", "brigade",
    "regiment", "battalion", "battery", "guns", "gun", "cannon", "sabre",
    "bridge", "river", "road", "roads", "hill", "hills", "ridge", "wood",
    "woods", "village", "town", "city", "fort", "forts", "pass", "passes",
    "field", "fields", "supply", "supplies", "orders", "order", "command",
    "battle", "war", "campaign", "victory", "defeat", "casualties",
    "morale", "strength", "men", "soldier", "soldiers", "prisoners",
    "rente", "pension", "estate", "duchy", "treasury", "gold",
    # CX-R2: the common nouns for a place. "this province" was one letter
    # from Provence, so `Ney, scout this province` answered "Provence is too
    # far to scout (distance: 5)", and `Ney, garrison this province` named a
    # province the executor now (rightly) refuses to garrison from Rhineland.
    "province", "provinces", "region", "regions", "territory", "territories",
})

# Words shorter than this can only bind as an EXACT name — a three-letter
# fuzzy hit is noise, not a typo.
_MIN_FUZZY_TARGET_LEN = 4


# Aug 30, 2026 review: a word that an article or a locative preposition
# introduces is a common noun, not a commander — "across the moor" is not a
# typo for Moore. Used by the free-text enemy scan, which had no shape gate at
# all where its siblings gate on `_plausible_name_typo`.
_NAME_BLOCKING_PREFIXES = frozenset({
    "the", "a", "an", "this", "that", "these", "those",
    "across", "over", "through", "along", "behind", "beyond", "near",
    "past", "around", "beside", "below", "above", "under", "onto", "upon",
})


def _introduced_by_article(command_text: str, token: str) -> bool:
    """True when `token` appears in `command_text` behind an article or a
    locative preposition — "attack across the moor", "hold the pass".

    Companion to `_NAME_BLOCKING_PREFIXES` for the arm that has already
    extracted a target PHRASE and so cannot look at the previous word itself.
    """
    if not command_text or not token:
        return False
    words = [w.strip(",.!?;:").lower() for w in command_text.split()]
    head = token.strip().split()[0].strip(",.!?;:").lower()
    for i, w in enumerate(words):
        if w == head and i and words[i - 1] in _NAME_BLOCKING_PREFIXES:
            return True
    return False


def _is_targetable_enemy(name: str, world) -> bool:
    """False for a prisoner or a spent corps.

    A captured marshal stays in `world.marshals` at strength 0 sitting at his
    captor's capital, so the omniscient roster the free-text scan reads still
    offers him as an attack target. PC15-4 refuses him by name one layer down;
    this stops a stray sentence word from ever nominating him.
    """
    if world is None:
        return True
    try:
        marshal = world.get_marshal(name)
    except Exception as exc:
        report(exc, "parser._is_targetable_enemy: world.get_marshal")
        return True
    if marshal is None:
        return True
    return not getattr(marshal, "captured_by", None) and getattr(
        marshal, "strength", 0) > 0


def _plausible_name_typo(word: str, candidate: str) -> bool:
    """True when `word` is close enough to `candidate` to be a typed mistake.

    The fuzzy matcher scores by partial ratio, which rewards a short word for
    being contained in a long name — that is how "relieved" scored high enough
    against "Rhineland" (shared 'r', similar length, almost no letters in
    common) to become a marshal's destination. Real typos stay within a couple
    of edits AND keep their first letter, which is the same shape the CR-1
    marshal-scan guard uses; this is its target-side twin.
    """
    if len(word) < _MIN_FUZZY_TARGET_LEN:
        return False
    if word[:1].lower() != candidate[:1].lower():
        return False
    limit = 2 if len(word) >= 6 else 1
    return _edit_distance_at_most(word.lower(), candidate.lower(), limit)


# PT-H3: promoted from a method local so the demonym-hint stamp at the
# end of `parse` reads the SAME set the drop rules read, rather than a
# second copy that could drift.
VASSAL_FAMILY_ACTIONS = ("invest_vassal", "release_vassal",
                         "make_vassal", "change_autonomy",
                         "grant_region_to_vassal",
                         # AI-2b: instrument targets are nations too
                         "sponsor_design", "buy_off_design",
                         "guarantee_nation",
                         # PC-R7 (ii) part 3: the bond binds a nation
                         "bind_to_war")


def _is_nation_demonym(target: Optional[str], world) -> bool:
    """True if `target` names a NATION's army by demonym ("the Austrians",
    "Prussians", "Austrian") rather than a province.

    Demonyms must NEVER be fuzzy-rewritten into a region: "Austrians" fuzz-
    matched the Spanish province "Asturias" (playtest finding). Word-boundary
    matched against the live roster's demonyms, so a place name that merely
    contains a demonym substring is not caught. Returns False with no world
    (tests) — same as the pre-fix behavior."""
    if not target or world is None:
        return False
    try:
        demonyms = set(_nation_demonyms(world))
    except Exception as exc:
        report(exc, "parser._is_nation_demonym: set / _nation_demonyms")
        return False
    if not demonyms:
        return False
    tokens = re.findall(r"[A-Za-z]+", target.lower())
    return any(tok in demonyms for tok in tokens)


def _build_fallback_known_enemies() -> List[str]:
    """
    Build the fallback enemy marshal roster by inspecting the canonical
    marshal factory rather than hardcoding names (SCALE_READINESS_PLAN §3.4).

    This is only used when no live world state is provided to the parser.
    """
    try:
        from backend.models.marshal import create_enemy_marshals
        return list(create_enemy_marshals().keys())
    except Exception as exc:
        report(exc, "parser._build_fallback_known_enemies: import backend.models.marshal")
        return []


def _extract_enemy_marshal_names(world, player_nation: Optional[str]) -> List[str]:
    """Return all marshal names in `world` that do NOT belong to player_nation."""
    marshals = getattr(world, "marshals", None) or {}
    names: List[str] = []
    for name, marshal in marshals.items():
        if player_nation and getattr(marshal, "nation", None) == player_nation:
            continue
        names.append(name)
    return names


def _extract_player_marshal_names(world, player_nation: Optional[str]) -> List[str]:
    """Return all marshal names in `world` that DO belong to player_nation."""
    marshals = getattr(world, "marshals", None) or {}
    names: List[str] = []
    for name, marshal in marshals.items():
        if player_nation and getattr(marshal, "nation", None) != player_nation:
            continue
        names.append(name)
    return names


_BECAUSE_ORDER_RE = re.compile(
    r"^(?P<head>.*?\b(?:attack|march|move|go|advance|proceed|hold|pursue|chase|follow|support|"
    r"scout|fortify|defend|drill|retreat|charge|bombard|garrison|recruit)\b[^,;.!?]*?)\s+"
    r"(?:because|since)\s+(?P<tail>(?:attack|march|move|go|advance|proceed|hold|pursue|chase|"
    r"follow|support|scout|fortify|defend|drill|retreat|charge|bombard|garrison)\s+"
    r"(?:to\s+|on\s+|at\s+)?[A-Z][^,;.!?]*)$")


def _because_joins_two_orders(text: str):
    """UI6-X65: the refusal text when a reason word joins two ORDERS (the second an
    imperative verb with a capitalised object: "move to Lorraine because attack
    Mack"), else None. A reason clause with its own subject ("because Mack is
    coming") is a reason, read elsewhere, never this."""
    found = _BECAUSE_ORDER_RE.match(str(text or "").strip())
    if found is None:
        return None
    head = found.group("head").strip()
    if "," in head:
        head = head.split(",", 1)[1].strip()
    tail = found.group("tail").strip()
    return (f"Two orders, Sire: '{head}' and '{tail}' - one at a time; give the second "
            f"with 'then', or as its own line. Nothing has been relayed.")


class CommandParser:
    """
    Parses player commands and validates them against game state.
    Uses LLM client to interpret natural language.
    """

    def __init__(self, use_real_llm: bool = None):
        """
        Initialize the parser with an LLM client.

        Args:
            use_real_llm: If True, use real Claude API. If False, use mock.
                         If None (default), read from LLM_MODE environment variable.
        """
        # Pass None to let LLMClient read from environment
        self.llm = LLMClient(use_real_api=use_real_llm)
        self.fuzzy_matcher = FuzzyMatcher()

        # Fallback player-marshal roster (CR-0) — matches the legacy
        # create_starting_marshals() factory. Only used when no live world
        # is passed to parse() (cold command parsing in unit tests); normal
        # gameplay reads live names via `_get_player_marshals(world)`.
        self.valid_marshals = ["Ney", "Davout", "Grouchy", "Drouot"]

        # Valid actions
        # NOTE: When adding new actions, update ALL of these locations:
        # 1. validation.py: Add to VALID_ACTIONS set (single source of truth for LLM)
        # 2. executor.py: Add _execute_* method
        # 3. executor.py: Update help_text in _execute_help()
        # 4. executor.py: Add to objection_actions if personality can object
        # 5. llm_client.py: Add keyword detection for mock parser (~line 416+)
        # 6. prompt_builder.py: Add few-shot example if action is complex/ambiguous
        # 7. personality.py: Add triggers if marshals can object to it
        # 8. world_state.py: Add cost to _action_costs dict
        # 9. CLAUDE.md: Update documentation
        self.valid_actions = [
            "attack", "defend", "retreat", "move", "scout",
            "recruit", "help", "end_turn",
            # CR-1: typed "status" was the ONLY leg missing — VALID_ACTIONS
            # (validation.py:92), the mock parser, and the executor
            # (free_actions + _execute_status) all already supported it,
            # but this list's omission sent it to Berthier recovery.
            "status",
            # Tactical state actions (Phase 2.6)
            "drill", "fortify", "unfortify",
            # Stance system (Phase 2.7)
            "stance_change",
            # Hold/Wait actions
            "hold",  # Alias for defend - same mechanics
            "wait",  # Free action (0 cost) - pass turn for this marshal
            # Debug commands (Phase 2.8)
            "debug",  # For testing abilities: /debug counter_punch Davout
            # Cavalry recklessness (Phase 3)
            "charge",    # Glorious Charge - available at recklessness >= 1
            "restrain",  # Restrain marshal - normal attack instead of charge
            # Strategic cancel (Phase E)
            "cancel",    # Cancel active strategic order
            # Economy actions (Phase 6.2.E)
            "build",     # Build a building at a region
            "repair",    # Repair war damage or damaged building
            # Economy info command (Phase 6.2.G)
            "economy",   # Display treasury/income/upkeep (free action)
            # Garrison command (Session 31)
            "garrison",  # Detach troops to garrison a region
            # Square formation (Session 67) — Tactical Triangle Part A
            "form_square",   # Infantry anti-cavalry formation (1 AP)
            "break_square",  # Return to line formation (free)
            # Vassal System (Phase 8 Session 5)
            "invest_vassal",    # Invest in vassal (+10 loyalty)
            "change_autonomy",  # Change vassal autonomy level
            "make_vassal",      # Create a vassal
            "release_vassal",   # Release a vassal nation (P8-4 sync)
            "grant_region_to_vassal",  # VS-3: cede a province to a vassal
            # AI-2b D5 counter-instruments (AI_INTENT_SPEC §6 D5)
            "sponsor_design",    # Directed sponsorship / licence
            "buy_off_design",    # Compensation — buy off a design
            "guarantee_nation",  # Pledge to defend a nation
            "bind_to_war",       # PC-R7 (ii) part 3: the no-separate-peace bond
            # Strategic actions (LLM may return these directly) — P8-4 sync
            "pursue",           # Strategic PURSUE - chasing enemy marshal
            "support",          # Strategic SUPPORT - marching to ally
            "reinforce",        # Alias for support
            "march",            # Strategic MOVE_TO - multi-turn movement
            # Diplomatic meta-actions — P8-4 sync
            "diplomatic_proposal",     # Start diplomatic proposal dialogue
            "diplomatic_mission",      # Start diplomatic mission
            "diplomatic_feasibility",  # Request feasibility check
            "diplomatic_advisory",     # Request advisory conversation
            "diplomatic_error",        # Diplomatic error fallback
            # Diplomatic actions — break/downgrade (Phase 8 wiring)
            "diplomatic_break",      # Break an active treaty
            "diplomatic_downgrade",  # Voluntarily downgrade diplomatic state
            # Diplomatic actions — Phase 4 (war declaration, ultimatum)
            "diplomatic_declare_war",  # Declare war on a nation
            "diplomatic_ultimatum",    # Issue ultimatum to a nation
            # DD-1 S8 Step 3 — the verbs (October 12, 2026)
            "diplomatic_ask_return",   # Ask an ally for a home province back
            "diplomatic_bid",          # Bid for a court whose allegiance is in play
            # Memory and Pressure v2.4.3 — B-B7 Make Amends (spec §8.6.1)
            "make_amends",
            # WPS-A: Set war purpose for defensive wars
            "set_war_purpose",
            # WB-C: Repudiate a live war bargain
            "repudiate_bargain",
            # Imperial Settlement (WAR_SETTLEMENT_ALLY_PARTICIPATION_SPEC §11)
            "propose_common_peace",  # Open the C2 settlement_confirm dialogue
            # SETTLEMENT_UI_CLEANUP_SPEC v0.28 G2-Slice-W1: distinct white
            # peace action — surfaced only via the wizard's structured
            # payload, but valid_actions still names it so action-id
            # validation accepts it.
            "propose_white_peace",
            # SC-30 / Slice G1: Request Terms lifecycle
            "request_terms",
            # ES-7 Estate Endowment (Economy Revisit S7)
            "grant_dotation",   # "endow Ney with Swabia" — 1 admin AP + fee
            # ES-7 second pass (§0.6.8): the rente
            "grant_pension",    # "grant Ney a rente" — 1 admin AP, no fee
            "revoke_pension",   # "revoke Ney's rente"
            # Marshal Recruitment (Jealousy v3.2 final phase)
            "recruit_marshal",  # "commission Grouchy" — 1 admin AP + gold
            # IQ-1 SW-1: "buy substitutes for Ney" — 1 admin AP, gold only
            "purchase_levy",
            "recall_marshal",   # FA-S9-D1: "recall Murat" — 1 admin AP
            # DEF-5 naval — "The Wooden Wall" (NAVAL_SPEC §9)
            "build_fleet",       # "build ships" — 1 admin AP + 400g
            "set_fleet_posture",  # "blockade the enemy" / "guard home waters"
            "naval_expedition",  # "land Soult in Munster" — the H4 gamble
            "naval_diversion",   # "order the diversion" — §5.3
            # GE-3 "The Congress of Paris" (ENDGAME_PLAN §2.3–§2.4)
            "summon_congress",        # "summon the congress" — 2 DP + 1 admin
            "recognition_sweetener",  # "offer Prussia 1000 gold for recognition"
            # SR-5r "The Laws" (REFORMS_SPEC §2)
            "enact_law",    # "enact the Staff" — price + 1 admin
            "repeal_law",   # "repeal the Staff" — 1 admin
            # VP-1 (S14b part 2): the road page's Proclaim — 2 DP + 1 admin
            "proclaim_design",
            # VP-1 (S14b part 3): the road page's Decree — gold + 1 admin
            "decree_act",
            # Row IC, directives: the staff's two free books — no marshal
            "army",          # "form the Army of Italy with Ney and Lannes"
            "set_war_goal",  # "the war goal is Vienna" / "clear the war goal"
        ]

        # Valid stances for stance_change command (Phase 2.7)
        self.valid_stances = ["neutral", "defensive", "aggressive"]

        # Fallback region roster (CR-0) — legacy REGIONS_DATA fixture names.
        # Only used when no live world is passed; normal gameplay reads the
        # live 126-province names via `_get_known_regions(world)`.
        from backend.models.region import REGIONS_DATA
        self.known_regions = list(REGIONS_DATA.keys())

        # Fallback enemy marshal roster — derived from the canonical marshal
        # factory instead of a hardcoded string list (§3.4). This is only
        # used when no world state is available (e.g. cold command parsing
        # in unit tests); normal gameplay reads live names via
        # `_get_known_enemies(world)`.
        self._fallback_known_enemies = _build_fallback_known_enemies()

        # Show actual mode from LLMClient (which reads from env if use_real_llm=None)
        mode = self.llm.provider_name.upper()
        key_source = self.llm.key_source
        print(f"Command Parser initialized: mode={mode}, key_source={key_source}")

    def _get_known_enemies(self, world=None) -> List[str]:
        """
        Return the current enemy marshal roster for fuzzy matching.

        Prefers live world state so mid-game-spawned marshals are recognised
        and emergent nation rosters work without editing this file. Falls
        back to the factory-derived seed roster otherwise (§3.4).
        """
        if world is not None:
            player_nation = getattr(world, "player_nation", None)
            names = _extract_enemy_marshal_names(world, player_nation)
            if names:
                return names
        return list(self._fallback_known_enemies)

    def _get_player_marshals(self, world=None, game_state=None) -> List[str]:
        """
        Return the current PLAYER marshal roster for fuzzy matching (CR-0).

        Prefers live world state so scenario rosters (e.g. the 7-marshal
        1805 campaign) are commandable without editing this file. Second
        choice: the LLM game_state's player-only "marshals" dict — so a
        parse called with game_state but no world validates against the
        SAME roster the mock extracted from. Falls back to the legacy
        4-name seed roster otherwise (cold parses in unit tests keep
        their historical behavior).
        """
        if world is not None:
            player_nation = getattr(world, "player_nation", None)
            names = _extract_player_marshal_names(world, player_nation)
            if names:
                return names
        if isinstance(game_state, dict):
            marshals = game_state.get("marshals")
            if isinstance(marshals, dict) and marshals:
                return list(marshals)
        return list(self.valid_marshals)

    def _names_a_known_region(self, name, world=None) -> bool:
        """S4 part 3: whether `name` is a province the map knows (any case)."""
        if not name:
            return False
        want = str(name).strip().lower()
        return any(str(r).lower() == want for r in self._get_known_regions(world))

    def _get_known_regions(self, world=None) -> List[str]:
        """
        Return the current region roster for fuzzy matching (CR-0).

        Prefers live world state (126 provinces on the shipped 1805 boot);
        falls back to the legacy REGIONS_DATA seed when no world is
        available. Runs once per typed command — not a hot path.
        """
        regions = getattr(world, "regions", None) if world is not None else None
        if regions:
            return list(regions.keys())
        return list(self.known_regions)

    def _enemy_addressee_refusal(self, command_text: str, world=None,
                                 game_state=None) -> Optional[Dict]:
        """WO-1: build the by-name refusal for an enemy-addressed command,
        or None. ONE builder for both parse routes (the fuzzy pass and the
        diplomatic early-return) so the register can never fork."""
        resolved = _resolve_enemy_addressee(
            command_text, self._get_known_enemies(world),
            self._get_known_regions(world))
        if resolved is None:
            return None
        enemy_addressee, arm, token = resolved
        # Review round (Aug 21): the PLAYER roster gets right of first
        # refusal on a TYPO'D address — "Mark, attack Vienna" belongs to
        # the CR-2 did-you-mean flow (Murat), not to an enemy refusal
        # (Mack). Exact enemy names are never deferred.
        if arm == "typo":
            player_result = self.fuzzy_matcher.match_with_context(
                token, self._get_player_marshals(world, game_state))
            if player_result.get("action") in ("exact", "auto_correct",
                                               "suggest"):
                return None
        enemy_nation = ""
        if world is not None:
            enemy_obj = getattr(world, "marshals", {}).get(enemy_addressee)
            if enemy_obj is not None:
                from backend.game_logic.formations import (
                    formed_display_name,
                )
                enemy_nation = formed_display_name(
                    world, getattr(enemy_obj, "nation", ""))
        side = enemy_nation or "the enemy"
        # UI6-X12's sibling (R7): the orders it teaches name him as the map
        # prints him — "attack Archduke Charles", never the raw key — and the
        # parser reads the printed form as it reads the key.
        shown = humanize_entity_name(enemy_addressee)
        # UI6-X19's sweep (Session UI-6, November 13, 2026): the roads it
        # teaches are roads the board takes. "Hohenlohe" (France at PEACE with
        # Prussia) was taught "'attack Hohenlohe' or 'pursue Hohenlohe'" — both
        # refused at peace; a man no report of ours places is taught the intel
        # road alone (his attack and his pursuit answer "No intelligence on
        # his position"). His name and side stay public — the doctrine.
        teach = f"To move against him: 'attack {shown}' or 'pursue {shown}'; "
        if world is not None:
            enemy_obj = getattr(world, "marshals", {}).get(enemy_addressee)
            player = getattr(world, "player_nation", None)
            if enemy_obj is not None and player and enemy_obj.nation != player:
                try:
                    at_war = bool(world.is_at_war(player, enemy_obj.nation))
                except Exception as exc:
                    report(exc, "parser._enemy_addressee_refusal: world.is_at_war")
                    at_war = True
                from backend.game_logic.intel_surfaces import last_seen
                if not at_war:
                    teach = f"We are not at war with {side}; "
                elif not last_seen(world, player, enemy_obj.name):
                    teach = "No report of ours places him; "
        return {
            "error": (f"{marshal_title(world, enemy_addressee, start=True)} commands for {side}, "
                      f"Sire — he does not answer to us."),
            # Review round: an enemy-name lead can be an intel ask, not an
            # attempted order — name the intel road beside the sword.
            "suggestion": (f"{teach}for word of him, ask "
                           f"'where is {shown}'."),
            "kind": "enemy_addressee",
            "unknown_name": enemy_addressee,
            "candidates": [],
        }

    def _failure_road(self, llm_result: Optional[Dict],
                      consulted: Optional[str] = None) -> str:
        """IQ9-X3: the road a parse failure came down — the live provider
        when a live call was made (a retry consulted, the result's own live
        mode, or a live call that failed at the API), else "mock"."""
        if consulted and consulted != "mock":
            return consulted
        mode = (llm_result or {}).get("mode") or "mock"
        if mode == "mock" and ((llm_result or {}).get("llm_error")
                               or (llm_result or {}).get("live_consulted")):
            return getattr(self.llm, "provider_name", None) or "mock"
        return mode

    _CHARGE_ARRIVAL_TAIL_RE = re.compile(
        r"(?:[,;]?\s+(?:and\s+)?then\s+|\s+and\s+|\s*[;,]\s*)(?=charg(?:e|es|ed|ing)\b)",
        re.IGNORECASE)

    def _charge_on_arrival_refusal(self, command_text: str, game_state, world) -> Optional[Dict]:
        """UI6-X56: "Murat, march to Swabia then charge Mack" - the arrival
        road carries a plain ATTACK, never a charge, so the charge's own gate
        (and its name) can neither be asked nor kept there. Refused free,
        naming both orders: unarmed, by the charge's own gate; armed, by
        saying the charge is given when he stands before the foe."""
        tail = self._CHARGE_ARRIVAL_TAIL_RE.search(command_text or "")
        if tail is None or world is None:
            return None
        address = ADDRESS_TOKEN_RE.match(command_text)
        if address is None:
            return None
        spoken = address.group(1).lower()
        marshal = next((m for n, m in world.marshals.items()
                        if n.lower() == spoken and m.nation == world.player_nation), None)
        head = command_text[address.end():tail.start()].strip()
        if marshal is None or not head or not _head_can_carry_arrival(command_text[:tail.start()]):
            return None
        if re.search(r"[,;]|\s(?:and|then)\s", head):
            return None       # a THIRD clause: the charge is the relay's, not the arrival's
        from backend.commands.parse_preview import _charge_gate
        who = humanize_entity_name(marshal.name)
        gate = _charge_gate(marshal)
        order = command_text[tail.end():].strip().rstrip(".!")
        if gate.startswith("one victory"):
            error = (f"{who} needs one victory first, Sire — a charge cannot be armed "
                     f"for his arrival ('{head}' then '{order}'). Nothing has been relayed.")
        elif gate:
            error = (f"{who}: {gate}, Sire — a charge cannot be armed for his arrival "
                     f"('{head}' then '{order}'). Nothing has been relayed.")
        else:
            error = (f"A charge is given when {who} stands before the foe, Sire — the "
                     f"arrival road carries an attack, not a charge. Give '{who}, {head}' "
                     f"now and '{who}, {order}' when he arrives. Nothing has been relayed.")
        return {"error": error, "suggestion": None, "kind": "arrival_charge",
                "unknown_name": None, "candidates": []}

    def _with_if_thens(self, result: Dict, exact: Dict, world, typed_text: str) -> Dict:
        """Row IC (IC-9): `result` with its if-thens (`if_thens`), or — when a
        line of the typed order cannot be carried — the free refusal that
        names each such line and carries the line as understood."""
        from backend.commands import if_thens as IT
        command = result.get("command") if isinstance(result.get("command"), dict) else {}
        marshal = world.get_marshal(str(command.get("marshal") or "")) if world is not None else None
        order_type = result.get("strategic_type") if result.get("is_strategic") else None
        kept, refused = IT.settle(world, marshal, order_type, exact.get("lines") or [])
        not_taken = [{"clause": clause, "why": why} for clause, why in exact.get("unread") or []]
        not_taken += [{"clause": str(line.get("clause") or IT.describe(line, humanize_entity_name)),
                       "why": why} for line, why in refused]
        if not not_taken:
            if kept:
                result["if_thens"] = kept
            return result
        understood = IT.restate(exact["address"], exact["order"], kept, humanize_entity_name)
        named = "; ".join(f"'{row['clause']}' — {row['why']}" for row in not_taken)
        part = "part" if len(not_taken) == 1 else "parts"
        return {
            "success": False,
            "error": (f"Not sent, Sire — {'one' if len(not_taken) == 1 else len(not_taken)} "
                      f"{part} of that order {'was' if len(not_taken) == 1 else 'were'} not "
                      f"taken: {named}. What I understood is: '{understood}' — send that, "
                      f"or change the line. Nothing was spent."),
            "suggestion": None,
            "kind": "if_then",
            "unknown_name": None,
            "candidates": [],
            "raw_input": typed_text,
            "understood": understood,
            "not_taken": not_taken,
            "partial_marshal": command.get("marshal"),
        }

    @staticmethod
    def _compound_pronoun_refusal(command_text: str, game_state) -> Optional[Dict]:
        """UI6-X43 / X54: the free refusal for a pronoun behind a COMPOUND
        subject ("Ney, Mack and Kutuzov are attacking so attack him"): it
        names every man it read and the verb, spends nothing and relays
        nothing. None when the line has no such subject."""
        _foes = foe_names_for_guards(game_state, text=command_text)
        _ours = _player_marshal_names(game_state)
        _compound = compound_pronoun_reading(command_text, _foes, _ours)
        if _compound is None:
            # UI6-X74 (row IC, IC-8): a list of OUR men alone ("Ney, Davout and
            # Soult are marching so attack him") - the pronoun stands for no
            # enemy; the line was read as Ney's march and asked "Where shall
            # Ney march?". Refused free, naming what was read.
            _mine = compound_pronoun_reading(command_text, _foes, _ours, ours_only=True)
            if _mine is None:
                return None
            _shown, _pron, _verb = _mine
            _listed = (", ".join(_shown[:-1]) + " and " + _shown[-1])
            return {
                "error": (f"'{_pron}' names no enemy, Sire — {_listed} are our own. "
                          f"Name the enemy to {_verb}. Nothing has been relayed."),
                "suggestion": None,
                "kind": "compound_pronoun",
                "unknown_name": None,
                "candidates": [],
            }
        _shown, _pron, _verb = _compound
        _both = " and ".join(_shown) if _pron == "them" else (
            ", ".join(_shown[:-1]) + " or " + _shown[-1])
        _say = (f"'{_pron}' is {_both}, Sire, and one order falls on one commander"
                if _pron == "them" else f"'{_pron}' could be {_both}, Sire")
        return {
            "error": f"{_say} — name the one to {_verb}. Nothing has been relayed.",
            "suggestion": None,
            "kind": "compound_pronoun",
            "unknown_name": None,
            "candidates": [],
        }

    def _apply_fuzzy_matching(self, llm_result: Dict, command_text: str, world=None,
                              game_state=None,
                              trust_marshal_reading: bool = False) -> tuple:
        """
        Apply fuzzy matching to correct typos in marshal and target names.

        Args:
            llm_result: The result from LLM parsing
            command_text: Original command text
            world: Optional live WorldState — used to derive the current
                enemy marshal roster instead of the factory fallback.
            game_state: Optional LLM game_state dict — roster fallback when
                world is absent (keeps fuzzy validation consistent with
                what the mock parser extracted).

        Returns:
            Tuple of (updated llm_result, error_dict or None)
            error_dict is set if an invalid marshal name was detected
        """
        # PARSE-NEG: a refusal is a finished verdict — the parser read the
        # sentence and there is no order in it. Fuzzy matching has nothing to
        # correct here, and letting it run REPLACED the verdict: the addressed
        # name of "Talleyrand, do not propose peace with Austria" was fuzzed
        # into "Did you mean 'Ney'?", which lost the refusal and told the
        # player something false about what went wrong.
        if llm_result.get("refusal"):
            return (llm_result, None)
        known_enemies = self._get_known_enemies(world)
        # CR-0: rosters come from the live world when available — the
        # hardcoded legacy lists are only the no-world/no-game_state fallback.
        valid_marshals = self._get_player_marshals(world, game_state)
        known_regions = self._get_known_regions(world)

        # ══════════════════════════════════════════════════════════════
        # WO-1: an ENEMY name in the addressee slot refuses by name, for
        # every verb, BEFORE any family early-return or extraction can
        # strip it. Both extraction layers lost the addressee: the mock
        # never binds an enemy lead as marshal (it is in
        # known_target_words), so "Kutuzov, retreat" degraded to the bare
        # army-wide form with target=Kutuzov; the live layer binds it as
        # marshal and the CR-1 demotion below then strips it. And the
        # recruit/vassal early-returns below discard the addressee
        # outright — "Kutuzov, grant Holland more autonomy" EXECUTED the
        # grant (review finding, Aug 21). Either way the player named the
        # man the game printed and the game acted on somebody else. Third
        # member of the family PC15-4 opened: invented names guarded,
        # fallen names guarded, enemy names now too.
        # ══════════════════════════════════════════════════════════════
        enemy_refusal = self._enemy_addressee_refusal(
            command_text, world, game_state)
        if enemy_refusal is not None:
            return (llm_result, enemy_refusal)
        # UI6-X43: a pronoun behind a COMPOUND subject ("Kutuzov and Mack are
        # coming so attack him") has no single referent - refused free by
        # name, never bound to the man in sight.
        _compound = self._compound_pronoun_refusal(command_text, game_state)
        if _compound is not None:
            return (llm_result, _compound)
        # UI6-X45: "Ney, Brunswick is marching so scout him" - a man's name
        # that is ALSO a province: the pronoun is the commander, and the
        # province verb is refused as it is for Mack (never a scout of the
        # province the sentence did not name).
        if (llm_result.get("action") == "scout" and llm_result.get("marshal")
                and re.search(r"\bscout\s+(?:him|them|her)\b", command_text, re.IGNORECASE)):
            from backend.ai.reading import foe_named_in as _foe_in
            _subject = _foe_in(command_text, self._get_known_enemies(world))
            _who = world.get_marshal(llm_result["marshal"]) if world is not None else None
            _man = world.get_marshal(_subject) if (world is not None and _subject) else None
            if (_who is not None and _man is not None
                    and self._names_a_known_region(_subject, world)):
                from backend.commands.movement_executor import commander_not_a_province
                return (llm_result, {
                    "error": commander_not_a_province(world, _who, _man, "scout")["message"],
                    "suggestion": None,
                    "kind": "compound_pronoun",
                    "unknown_name": None,
                    "candidates": [],
                })
        # CRT-2 / CQ-17: a reward goes to its OBJECT, on both roads — the
        # recipient named after the address replaces the addressee the
        # extraction bound (see `reward_recipient_from_text`).
        if (llm_result.get("action") in REWARD_VERBS):
            _recipient = reward_recipient_from_text(
                command_text, valid_marshals, world)
            if _recipient:
                llm_result["marshal"] = _recipient
            _fallen = fallen_reward_object_refusal(
                command_text, llm_result.get("marshal"), valid_marshals, world)
            if _fallen is not None:
                return (llm_result, _fallen)
        # Marshal Recruitment (Jealousy v3.2): a recruit_marshal "marshal"
        # is a POOL CANDIDATE, not a roster marshal — "recruit marshal
        # Suchet" must not die in the roster validation below. Move the
        # name into target (the executor resolves it against the pool)
        # and skip marshal matching entirely.
        # FA-S9-D1 (slice 14): a `recall_marshal` name is a man AT THE DESK,
        # and an administrative marshal has `strength = 0` and
        # `location = None` — so he is absent from the live-derived roster
        # the validation below uses, and from every marshal pre-gate in the
        # executor. Measured before this arm: `recall Murat` parsed
        # correctly at the mock chain (action + target + confidence 0.9) and
        # then came out of `CommandParser.parse` as action None, because the
        # generic ladder had ALSO filled `marshals` and the roster step
        # dropped the whole command. Same treatment as the pool candidate
        # above, and for the same reason.
        if llm_result.get("action") in ("recruit_marshal", "recall_marshal"):
            if llm_result.get("marshal") and not llm_result.get("target"):
                # S14E-X181: the man the line is ADDRESSED to ("Ney, recruit a
                # marshal") is no candidate - it answered "No candidate named
                # 'Ney' awaits a commission."; the executor asks whom instead.
                _named = str(llm_result["marshal"])
                if not re.match(r"^\s*(?:" + HONORIFIC + r")?" + re.escape(_named) + r"\b\s*[,:]",
                                command_text or "", flags=re.IGNORECASE):
                    llm_result["target"] = _named
            llm_result["marshal"] = None
            return (llm_result, None)
        # Vassal-family actions target a NATION, not a marshal — the executor
        # resolves the nation (and the more/less/grant direction) from
        # raw_command (F6). A stray direction word must NOT be fuzzy-matched to
        # a marshal: "grant Holland MORE autonomy" was matching "more" -> "Murat"
        # and failing the whole command (Sweep 4 finding), while "grant Holland
        # autonomy" (no direction word) parsed. Skip marshal matching here, same
        # as recruit_marshal; move any extracted name into target so an explicit
        # nation survives for the executor.
        if llm_result.get("action") in (
                "change_autonomy", "invest_vassal", "release_vassal",
                "make_vassal", "grant_region_to_vassal",
                "sponsor_design", "buy_off_design", "guarantee_nation",
                "bind_to_war"):
            if llm_result.get("marshal") and not llm_result.get("target"):
                llm_result["target"] = llm_result["marshal"]
            llm_result["marshal"] = None
            return (llm_result, None)

        # Fuzzy match marshal name if LLM extracted one
        if llm_result.get("marshal"):
            # CR-1: an extracted "marshal" that IS a known enemy commander
            # is a target reference, not an executing marshal — the fogged
            # honorific form ("Attack Marshal Kutuzov" while Kutuzov is
            # outside the fog-filtered game_state) reaches here.
            extracted = llm_result["marshal"]
            enemy_match = next(
                (e for e in known_enemies if e.lower() == extracted.lower()),
                None)
            if enemy_match is None and len(extracted) >= 3:
                enemy_match = _closest_by_edit_distance(extracted, known_enemies)
            if enemy_match is not None:
                llm_result["marshal"] = None
                if not llm_result.get("target"):
                    llm_result["target"] = enemy_match
        if llm_result.get("marshal"):
            marshal_result = self.fuzzy_matcher.match_with_context(
                llm_result["marshal"],
                valid_marshals
            )
            # WO-13, September 1, 2026: gated like its five siblings in this
            # file. UPSTREAM of the executor's three seams and invisible to
            # their census, which is scoped to `executor.py` by construction
            # — measured, this arm rewrote SEVEN province names to "Ney"
            # (Brittany, Champagne, Gascony, Guyenne, Lorraine, Maine,
            # Ukraine). The CR-0 guard below is written for exactly this
            # ("'Hold Bern!' must not hijack Bernadotte") and cannot cover
            # this arm, because it filters the ADDRESSEE scan, not the
            # LLM-supplied marshal slot.
            if (marshal_result["action"] == "exact"
                    or (marshal_result["action"] == "auto_correct"
                        and _plausible_name_typo(
                            llm_result["marshal"],
                            marshal_result.get("match") or ""))):
                llm_result["marshal"] = marshal_result["match"]
            elif marshal_result["action"] == "suggest":
                # Medium confidence match - suggest to user
                # CR-2: structured fields let main.py raise a clarification
                # question instead of dropping the suggestion text
                return (llm_result, {
                    "error": f"Did you mean '{marshal_result['match']}'? ('{llm_result['marshal']}' not found)",
                    "suggestion": f"Try: '{marshal_result['match']}' or one of: {', '.join(valid_marshals)}",
                    "kind": "marshal_suggest",
                    "unknown_name": llm_result["marshal"],
                    "candidates": [marshal_result["match"]],
                })
            else:  # action == "error"
                # No good match - return error with suggestions
                suggestions = marshal_result.get("suggestions", valid_marshals[:3])
                return (llm_result, {
                    "error": f"Marshal '{llm_result['marshal']}' not found",
                    "suggestion": f"Available marshals: {', '.join(suggestions)}",
                    "kind": "marshal_not_found",
                    "unknown_name": llm_result["marshal"],
                    "candidates": list(suggestions[:3]),
                })
        # If marshal is None, try to extract from command text with fuzzy matching
        elif not llm_result.get("marshal"):
            # Skip fuzzy marshal matching if target already identified
            existing_target = (llm_result.get("target") or "").lower()
            # CR-0: multiword/camelCase targets must skip word-by-word —
            # "attack East Prussia" scans "East" and "Prussia" separately
            existing_target_words = set(existing_target.split())
            existing_target_words.update(
                _CAMEL_SPLIT_RE.sub(' ', llm_result.get("target") or "")
                .lower().replace('-', ' ').split())
            # CR-0: words that exactly name a known region/enemy are targets,
            # never marshal-name candidates ("Hold Bern!" must not hijack
            # Bernadotte via fuzzy auto-correct)
            known_target_words = {n.lower() for n in known_regions}
            known_target_words.update(n.lower() for n in known_enemies)

            # BUG-002 FIX: Skip fuzzy marshal matching for meta/help commands
            # Actions that don't require a marshal (meta commands + pending charge responses)
            # FA slice 7 (FA-N9): ONE list, DERIVED — validation.META_ACTIONS
            # (the declared source of truth) plus the seven parser-only
            # entries; the three naval verbs join by construction.
            meta_actions = META_ACTIONS | PARSER_ONLY_META
            if llm_result.get("action") in meta_actions:
                # CR-2 (silent-marshal-drop fix): an EXPLICITLY-addressed name
                # must bind or clarify, never drop — "Murat, charge" used to
                # execute with marshal=None, silently discarding the
                # addressee. Only the leading comma-address form is checked;
                # bare meta commands ("charge", "recruit infantry") keep
                # their marshal-less fast path.
                addressed = _leading_addressed_token(command_text)
                # CRT-3 (CXR1-N3, SR-3a September 26, 2026): a question
                # routes to a META action (`status` / `help`), so this arm
                # read the hesitation before it — `hmm, why not defend` —
                # as an officer's name and answered "There is no Marshal
                # 'hmm' in the order of battle". The ONE rule for what can
                # never be an address (`clause_guards.never_an_address`:
                # the interjections, the collectives, the adverbs) is
                # consulted here as it is at every other addressee seam.
                if addressed:
                    from backend.ai.clause_guards import never_an_address
                    if never_an_address(addressed):
                        addressed = None
                # FA slice 7: the fleet's own admiral is a legitimate
                # addressee of a naval verb ("Villeneuve, order the
                # diversion"), not a marshal typo — accepted as decoration.
                if (addressed and llm_result.get("action") in _NAVAL_META_VERBS and _names_the_admiral(addressed, world)):
                    addressed = None
                # GE-3: a question about the Congress of Paris put to the
                # foreign minister ("Talleyrand, can we summon the
                # congress?") is answered at the desk like any other —
                # the minister is its addressee, never a marshal typo to
                # clarify ("Did you mean 'Ney'?"). Scoped to that one
                # answer: every other addressed `help` keeps CR-2.
                # SR-5r RF-1: a law is the Emperor's act of state. Put to the
                # foreign minister or to the Emperor himself ("Talleyrand,
                # enact the Staff" / "Sire, repeal the staff" / "Napoleon,
                # enact …"), the address is decoration — never a marshal
                # typo to clarify ("Did you mean 'Ney'?"). A question about
                # the laws put to the minister is answered at the desk — and,
                # since the session exit of September 28, 2026, so is his
                # count of the points ("Talleyrand, how many points do we
                # have?" had been refused as a marshal typo).
                # SF-RR2 (SFR-D16 / D26, RR2-X7): and the desk's own answers
                # to the questions put to him — his mission, a peace's
                # chances, the rest of the desk's diplomacy.
                from backend.ai.state_desk import TALLEYRANDS_DESK_KINDS
                if (addressed
                        and (llm_result.get("action") in ("enact_law", "repeal_law",
                                                          "proclaim_design", "decree_act")
                             or (llm_result.get("question") or {}).get("kind")
                             in ({"laws", "points"} | TALLEYRANDS_DESK_KINDS))
                        and (any(name in addressed.lower()
                                 for name in DIPLOMAT_ADDRESS_NAMES)
                             or addressed.lower().strip() in (
                                 "sire", "emperor", "napoleon", "majesty",
                                 "your majesty", "the emperor"))):
                    addressed = None
                if (addressed
                        and (llm_result.get("question") or {}).get("kind")
                        == "congress"
                        and any(name in addressed.lower()
                                for name in DIPLOMAT_ADDRESS_NAMES)):
                    addressed = None
                # Row FUN, S16 (December 15, 2026): the sea desk's answer to
                # an order put to the fleet itself ("Navy, move to the Strait
                # of Messina" — no order moves a fleet). The fleet is its
                # addressee, never a marshal typo ("Did you mean Ney?").
                if (addressed
                        and (llm_result.get("question") or {}).get("kind") == "the_sea"
                        and addressed.lower().strip() in FLEET_ADDRESS_WORDS):
                    addressed = None
                if (addressed
                        and addressed.lower() not in known_target_words
                        and addressed.lower() != existing_target
                        and addressed.lower() not in existing_target_words):
                    marshal_result = self.fuzzy_matcher.match_with_context(
                        addressed, valid_marshals)
                    # WO-13: gated. The CR-0 filter above reads
                    # `_get_known_regions(world)`, which falls back to the
                    # 19-region LEGACY map whenever the world does not
                    # arrive — so on the 126-province board "Gascony, charge"
                    # passed the filter and this arm bound marshal "Ney" at
                    # 0.55 confidence. Gating here fixes the consequence
                    # world-or-no-world; the plumbing question is recorded
                    # rather than papered over, and no consequence could be
                    # exhibited downstream (the marshal is discarded for all
                    # four reachable verbs and `command_history` records
                    # `marshal: null`, so CR-4 focus is not poisoned).
                    if (marshal_result["action"] == "exact"
                            or (marshal_result["action"] == "auto_correct"
                                and _plausible_name_typo(
                                    addressed,
                                    marshal_result.get("match") or ""))):
                        llm_result["marshal"] = marshal_result["match"]
                    elif marshal_result["action"] == "suggest":
                        return (llm_result, {
                            "error": f"Did you mean '{marshal_result['match']}'? ('{addressed}' not found)",
                            "suggestion": f"Try: '{marshal_result['match']}' or one of: {', '.join(valid_marshals)}",
                            "kind": "marshal_suggest",
                            "unknown_name": addressed,
                            "candidates": [marshal_result["match"]],
                        })
                    else:
                        suggestions = marshal_result.get("suggestions", valid_marshals[:3])
                        return (llm_result, {
                            "error": f"Marshal '{addressed}' not found",
                            "suggestion": f"Available marshals: {', '.join(suggestions)}",
                            "kind": "marshal_not_found",
                            "unknown_name": addressed,
                            "candidates": list(suggestions[:3]),
                        })
                return (llm_result, None)  # Don't try to find a marshal

            # CR-2: same executor-eligibility rules as the mock extraction —
            # a name inside a condition clause ("until Ney arrives") or in
            # support-object position ("support Ney") must not be re-bound
            # as the executor here (this scan used to undo the mock layer's
            # demotion and make marshals support themselves).
            condition_match = CONDITION_CLAUSE_RE.search(command_text)
            condition_start = (condition_match.start() if condition_match
                               else len(command_text) + 1)

            # IQ9-X1: on the CR-2 retry the live model's "no marshal named"
            # stands — its reading of the sentence is not re-scanned word by
            # word (see "the retry reads the marshal", IQ9-X1, above).
            words = ([] if (trust_marshal_reading)
                     else [(w.group(0), w.start())
                           for w in re.finditer(r'\S+', command_text)])
            for word_index, (word, word_pos) in enumerate(words):
                if word_pos >= condition_start:
                    continue
                if SUPPORT_OBJECT_PREFIX_RE.search(command_text[:word_pos]):
                    continue
                # Address syntax ("Wittgenstein, attack") — a trailing comma
                # marks an explicitly-addressed name; such words keep the
                # helpful not-found error even in first position (CR-1)
                was_addressed = word.rstrip(".!?;:").endswith(",")
                # CR-0: strip punctuation FIRST — "Mack!" must be recognized
                # as the already-parsed target / a known name before any
                # marshal fuzzy-matching sees it
                word = word.strip(",.!?;:")
                word_lower = word.lower()
                # Skip words that match the already-parsed target (e.g., "Rhineland" in "bombard Rhineland")
                if existing_target and (word_lower == existing_target
                                        or word_lower in existing_target_words):
                    continue
                if word_lower in known_target_words:
                    continue

                # Skip very short words, common words, and action keywords
                # BUG-002 FIX: Added help, wait, hold, retreat, fortify, drill, etc.
                skip_words = [
                    "to", "the", "at", "in", "on", "and", "or",
                    "attack", "defend", "move", "scout", "retreat",
                    "help", "wait", "hold", "fortify", "drill", "recruit",
                    "reinforce", "unfortify", "stance", "aggressive", "defensive", "neutral",
                    "go", "take", "be", "switch", "adopt", "return",  # Stance command verbs
                    "debug", "/debug", "set_location", "set_retreat", "set_recovery",  # Debug commands
                    "set_strength", "set_morale", "set_fortified", "ai_turn", "ai_state",
                    "charge", "restrain", "glorious",  # Cavalry recklessness commands
                    # Generic/ambiguous terms — don't try to match as marshal names
                    "general", "marshal", "commander", "enemy", "enemies",
                    "someone", "somebody", "anyone", "whoever",
                    "support", "pursue", "chase", "hunt", "intercept",
                    "cancel", "halt", "abort", "stop",
                    "bombard", "barrage", "shell", "cannonade", "garrison",
                    # Troop type keywords — not marshal names (M2 parse fix)
                    "infantry", "cavalry", "artillery", "troops", "soldiers",
                    "horsemen", "riders", "foot", "guns",
                    # Vassal command verbs — not marshal names (CR-0; typed
                    # "invest in saxony" died here in every world)
                    "invest", "release", "vassal", "vassalize", "subjugate",
                    "autonomy", "puppet", "satellite", "make",
                    # Strategic-order verbs/phrasing words — not marshal
                    # names (CR-1; "march to vienna" hard-errored with
                    # "Marshal 'march' not found" on the legacy world)
                    "march", "advance", "head", "deploy", "campaign",
                    "press", "push", "sweep", "drive", "guard", "protect",
                    "secure", "maintain", "rally", "link", "combine",
                    "bolster", "shore", "track", "follow", "shadow",
                    "harry", "hound", "assist", "aid", "stand", "withdraw",
                ]
                if len(word) < 2 or word_lower in skip_words:
                    continue
                # SF-V8 (Oct 3, 2026), CRT-2's naval twin: a word the parser
                # ROUTES an order on is never read as a marshal's name. "land
                # Oudinot in Munster" bound LANNES — fuzz.partial_ratio("land",
                # "lannes") is 75, over the 70 a four-letter query needs — and
                # the expedition quoted Lannes' 18,000 for a man the player
                # never named, four turns running. The hand list above went
                # stale exactly here; the generated set (CX-R1) is the one
                # source, and no roster name is in it.
                if (A_ROUTED_WORD_IS_NEVER_A_NAME
                        and word_lower in ROUTED_ORDER_WORDS
                        and word_lower not in {v.lower() for v in valid_marshals}):
                    continue

                marshal_result = self.fuzzy_matcher.match_with_context(
                    word,
                    valid_marshals
                )
                # CR-1: partial-ratio scoring rewards substrings — 'journey'
                # scored a perfect auto-correct against 'Ney' and 'rhine'
                # scored 80 against it too. A real marshal typo stays within
                # a couple of characters of the name AND keeps its first
                # letter; anything else is a sentence word, not a name.
                _match = marshal_result.get("match") or ""
                if (marshal_result["action"] in ("auto_correct", "suggest")
                        and (abs(len(word) - len(_match)) > 2
                             or word_lower[:1] != _match[:1].lower())):
                    marshal_result = dict(marshal_result)
                    marshal_result["action"] = "error"
                if marshal_result["action"] in ["exact", "auto_correct"]:
                    llm_result["marshal"] = marshal_result["match"]
                    break
                elif marshal_result["action"] == "suggest":
                    # Found a word that looks like a marshal but medium confidence
                    # Suggest to user instead of auto-assigning
                    return (llm_result, {
                        "error": f"Did you mean '{marshal_result['match']}'? ('{word}' not found)",
                        "suggestion": f"Try: '{marshal_result['match']}' or one of: {', '.join(valid_marshals)}",
                        "kind": "marshal_suggest",
                        "unknown_name": word,
                        "candidates": [marshal_result["match"]],
                    })
                elif marshal_result["action"] == "error":
                    # Word doesn't match any marshal well. Check if it's a valid target.
                    # If it's not a target either, it's probably a bad marshal name.
                    all_targets = known_regions + known_enemies
                    target_check = self.fuzzy_matcher.match_with_context(word, all_targets)

                    # If this word also doesn't match any target, it's likely a bad marshal attempt
                    if target_check["action"] == "error":
                        # DEF-14: a word right after "of" is the territory of
                        # a TITLE ("the Prince of Moskowa", "the Duke of
                        # Elchingen"), never a marshal's name. The executor's
                        # unbound-addressee rule refuses the whole address and
                        # names what the player typed (CX-R1, L2-3). Until
                        # DEF-14 "Moskowa" reached that refusal only by
                        # accident: it fuzzy-matched the province "Oslo" (75).
                        if (word_index > 0 and words[word_index - 1][0]
                                .strip(",.!?;:").lower() == "of"):
                            continue
                        # SF-V4 (Oct 3, 2026): a word in the OBJECT position
                        # of an attack verb is the order's target, never its
                        # executor — bare "attack Zorglub" asked "There is no
                        # Marshal 'Zorglub' in the order of battle", and its
                        # answer "1" sent Soult against Mack. The executor's
                        # proper-name ask answers the target question.
                        import backend.commands.proper_name as _pn
                        if (_pn.A_PROPER_NAME_ASKS and word_index > 0
                                and _OBJECT_OF_ATTACK_RE.fullmatch(
                                    words[word_index - 1][0].strip(",.!?;:"))):
                            continue
                        # CR-1: only a CAPITALIZED unknown word reads as a
                        # name attempt worth a hard error — lowercase
                        # sentence words ("costs", "positions", "all") were
                        # hard-failing whole commands. The FIRST token is
                        # exempt too (English sentence case capitalizes it —
                        # "Withdraw to Vienna" is not a name attempt) UNLESS
                        # it carries address syntax ("Wittgenstein, attack"
                        # must keep its helpful suggestions error).
                        if not word[:1].isupper() or (word_index == 0
                                                      and not was_addressed):
                            continue
                        suggestions = marshal_result.get("suggestions", valid_marshals[:3])
                        return (llm_result, {
                            "error": f"Marshal '{word}' not found",
                            "suggestion": f"Available marshals: {', '.join(suggestions)}",
                            "kind": "marshal_not_found",
                            "unknown_name": word,
                            "candidates": list(suggestions[:3]),
                        })
                    # Otherwise, skip this word - it might be a target, not a marshal

        # Fuzzy match target name
        # CR-0: vassal-family targets are NATION names — never rewrite them
        # to regions/enemies ("invest in Austria" must not become the
        # Spanish region Asturias)
        _VASSAL_ACTIONS = VASSAL_FAMILY_ACTIONS
        # UI6-X11 (Session UI-6, November 13, 2026): THE NAME THE SENTENCE
        # GIVES IS THE ONE ACTED ON (CRT-2). The mock chain reads only the foes
        # in SIGHT (R5), so "Ney, attack Kutuzov and Mack" — Kutuzov in fog —
        # bound Mack and FOUGHT him, the name the sentence gave first dropped
        # in silence (a name on no roster in that place gets the proper-name
        # ask). The attack's object names its man first: a commander on the
        # roster there is the target, and the executor answers for him exactly
        # as for "Ney, attack Kutuzov" ("No intelligence on Kutuzov's
        # position", free) — his name is no fog secret, his place is.
        # UI6-X16: and the charge ("Murat, charge Kutuzov and Mack" charged
        # MACK) — the bombard verbs ride the attack action and `attack_tail`
        # now reads them ("Lannes, bombard Kutuzov and Mack" shelled Mack).
        if llm_result.get("action") in ("attack", "charge") and world is not None:
            _named_first = _attack_object_commander(command_text, known_enemies)
            if _named_first and _named_first != llm_result.get("target"):
                llm_result["target"] = _named_first
        # IGR-A3: a bare NATION name ("move to Austria") is neither a province
        # nor a demonym. It must not be fuzzy-rewritten — that marched Ney to
        # Asturias, and "Britain" to Brittany — and it must NOT be nulled
        # either: nulling discards the word the player typed and answers
        # "Where shall Ney march, Sire?", which is the Sweep-5 defect. Carry
        # the name through unchanged; the executor's region chokepoint names
        # the nation and lists its provinces.
        #
        # Checked BEFORE the demonym rule so "Ottoman" / "Papal States" (whose
        # tags collide with their own demonym overrides) get the helpful
        # answer instead of the dead-end ask. `resolve_typed_nation` returns
        # None for a word that is also an exact region (Hanover, Naples,
        # Normandy), so those keep resolving to the province.
        _typed_nation = None
        if (llm_result.get("target")
                and llm_result.get("action") not in _VASSAL_ACTIONS):
            _typed_nation = resolve_typed_nation(llm_result["target"], world)

        # A nation demonym ("the Austrians", "Prussians") names an ARMY, not a
        # province — drop it to None so neither the fuzzy ladder below nor the
        # command-text fallback rewrites it into a region ("the Austrians" →
        # the Spanish province "Asturias", playtest finding). None lets the
        # executor auto-target the nearest enemy, mirroring the mock parser's
        # deliberate demonym omission.
        if (llm_result.get("target")
                and not _typed_nation
                and llm_result.get("action") not in _VASSAL_ACTIONS
                and _is_nation_demonym(llm_result["target"], world)):
            # ══════════════════════════════════════════════════════════
            # PT-H3. ⚠ The DROP is correct and stays — it is the fix for
            # "the Austrians" -> the Spanish province Asturias. What was
            # missing is that the nation the player NAMED was discarded
            # with it and never re-applied, so `Murat, attack the
            # Austrians` sent him at Shrapnel (British) one turn after an
            # armistice with Austria, and said nothing about it.
            #
            # The nation he named is stamped ONCE at the end of `parse`,
            # from the raw sentence — not here. Two drop sites plus a mock
            # parser that never produces a demonym at all is three places
            # to keep in step; the tail stamp is path-independent.
            # ══════════════════════════════════════════════════════════
            llm_result["target"] = None
        if (llm_result.get("target")
                and not _typed_nation
                and llm_result.get("action") not in _VASSAL_ACTIONS):
            # CR-0 precedence ladder: exact enemy > exact region >
            # enemy auto-correct > region auto-correct. With 126 live
            # provinces, region fuzzy rewrote exact/typo'd enemy names
            # ("Mack" → "La Mancha", "Mach" → "La Mancha").
            enemy_result = self.fuzzy_matcher.match_with_context(
                llm_result["target"],
                known_enemies
            )
            region_result = self.fuzzy_matcher.match_with_context(
                llm_result["target"],
                known_regions
            )
            # Aug 30, 2026 review: the WO-2 comment below records the shape
            # gate being added to the two auto_correct arms — and this
            # edit-distance arm, which OUTRANKS both, was left ungated, so the
            # very family WO-2 names ("Moon->Moore") still binds one rung up:
            # measured, "Ney, attack across the moor" -> Moore. A proper name
            # does not take an article, and a prisoner is not a target.
            near_enemy = (_closest_by_edit_distance(llm_result["target"], known_enemies)
                          if (len(llm_result["target"]) >= 3
                              and not _introduced_by_article(
                                  command_text, llm_result["target"]))
                          else None)
            if near_enemy is not None and not _is_targetable_enemy(near_enemy, world):
                near_enemy = None
            if enemy_result["action"] == "exact":
                llm_result["target"] = enemy_result["match"]
            elif region_result["action"] == "exact":
                llm_result["target"] = region_result["match"]
            elif near_enemy is not None:
                # An edit-distance-1 enemy typo beats any region fuzz —
                # partial-ratio scoring rewards long containing names
                # ("Mach" scored higher against "La Mancha" than "Mack")
                llm_result["target"] = near_enemy
            # WO-2: both auto-correct arms gated with the typo-shape test
            # their four siblings already carry (the tactical scan, the
            # strategic-region scan, and the two strategic_executor sites).
            # Ungated, partial-ratio junk marched: Avalon→Leon (a 2-AP
            # standing order eight provinces into Spain), Moon→Moore,
            # Troy→Deroy, Hell→Hohenlohe, Eden→Buxhowden.
            elif (enemy_result["action"] == "auto_correct"
                    and _plausible_name_typo(
                        llm_result["target"], enemy_result.get("match") or "")):
                llm_result["target"] = enemy_result["match"]
            elif (region_result["action"] == "auto_correct"
                    and _plausible_name_typo(
                        llm_result["target"], region_result.get("match") or "")):
                llm_result["target"] = region_result["match"]
            # suggest/error on both sides: leave the typed target unchanged
            # (pre-CR-0 behavior — the executor reports it helpfully)

        # If target is still None, try to extract it from command text.
        #
        # July 18, 2026 playtest sweep: gated on the action being RESOLVABLE. A
        # failed parse has no action to hang a target on, and scanning anyway
        # fuzzy-matched arbitrary sentence words into real provinces ("hell" →
        # Algiers, "deal" → Bordelais). That fabricated province then rode into
        # `partial_target` and was fed to Berthier's live recovery prompt as a
        # fact the Emperor had stated, so his suggested rephrasing could name a
        # province 1,500km from the marshal. The marshal-less path already
        # skips this via the meta_actions early return; this restores the
        # symmetry when a marshal binds.
        elif not llm_result.get("target") and llm_result.get("action") != "unknown":
            # Build skip list: common words + action words + marshal name
            skip_words = [
                "to", "the", "at", "in", "on", "and", "or", "a", "an",
                # Action words - don't match these to targets
                "attack", "defend", "move", "scout", "retreat", "recruit",
                "reinforce", "help", "wait", "hold", "fortify", "drill",
                "unfortify", "stance", "aggressive", "defensive", "neutral",
                "charge", "restrain", "glorious",  # Cavalry recklessness commands
                # Pronouns / deixis / collective references — never fuzzy-match
                # these into a province. Unresolved by carryover, they otherwise
                # short-name auto-correct to a random region ("them" -> "Bohemia",
                # "here" -> "Bergen"). Leaving target None routes to auto-target /
                # the "which enemy?" clarification instead of a silent mis-order.
                "them", "they", "him", "her", "it", "us", "me", "you",
                "here", "there", "this", "that", "those", "these",
                "someone", "somebody", "anyone", "anybody", "whoever",
                "enemy", "enemies", "foe", "foes", "target", "yourself",
                # NP-1: the sovereign self-marker ("march to Ulm myself")
                # was fuzzy-matchable into a province — the PARSE-NEG
                # phantom family. Closed regardless of the sovereign gate.
                "myself", "ourselves", "person",
            ]
            # July 18, 2026: the same rule for combat-idiom filler. "Ney, give
            # them hell" now parses as an attack, so the gate above no longer
            # protects it — and "hell" auto-corrects into the province Algiers.
            # Single-sourced with the vocabulary that introduced the idioms.
            skip_words.extend(IDIOM_FILLER_WORDS)
            # PARSE-NEG evaluation: and the same rule for ordinary English. The
            # two lists above were assembled defect-by-defect from whatever
            # playtest had just produced a phantom province; _NON_TARGET_WORDS
            # is the general case, so "Ney, form square" stops marching on
            # Normandy and "Ney, hold the pass" stops holding Nassau.
            skip_words.extend(_NON_TARGET_WORDS)
            # First contact (Sept 23, 2026): every attack verb the game
            # accepts, with its inflections. The six verbs above were
            # assembled defect-by-defect; `destroy Austria` fuzzy-matched
            # its own VERB into the Bavarian marshal Deroy ("Bernadotte
            # cannot attack Bavaria — they are our ally"). ONE source
            # with the attack vocabulary the mock chain reads.
            skip_words.extend(guard_attack_verb_forms())
            # Also skip the marshal name if identified
            if llm_result.get("marshal"):
                skip_words.append(llm_result["marshal"].lower())

            # Extract potential target words from command (words after action)
            #
            # CRT-1 (CQ-32): the THIRD reader of the raw utterance. The
            # mock chain and the strategic layer both read the sentence
            # with the third-party reason clause blanked, and this scan
            # did not — so `Ney, retreat, Mack is attacking` retreated
            # correctly and then bound Mack as the retreat's DESTINATION
            # ("Mack cannot be reached, Sire — no such province"). The
            # blank is same-length, and `split()` drops it.
            _scan_text, _ = strip_reason_clauses(
                command_text, foes=foe_names_for_guards(
                    game_state, names=known_enemies, text=command_text),   # UI6-X10
                friends=_player_marshal_names(game_state))                # UI6-X70
            # SF7-X10 (Score Finish Step 7 slice 5b): the CONDITION clause
            # too — `Ney, fall back while Mack advances` (and `before …`,
            # and the trailing `in case …` precaution) retreated correctly
            # and then bound Mack as the retreat's destination ("Mack
            # cannot be reached, Sire — no such province"). A condition's
            # foe is never the order's target; the blank is same-length.
            if A_BLANKED_CLAUSE_NAMES_NO_TARGET:
                _scan_text, _ = strip_condition_clauses(_scan_text)
            words = _scan_text.split()
            for _wi, word in enumerate(words):
                # Aug 30, 2026 review: the word BEFORE matters (see the
                # near-enemy arm below), so the raw previous token is kept.
                _prev_word = words[_wi - 1].strip(",.!?;:").lower() if _wi else ""
                # CR-0: strip trailing punctuation so "Bernadotte," is
                # recognized as the (skipped) marshal name, not fuzzy-matched
                # into a region ("Bern")
                word = word.strip(",.!?;:")
                # Skip common/action words and marshal name
                if word.lower() in skip_words:
                    continue
                # Skip very short words (likely not valid targets)
                if len(word) < 3:
                    continue
                # IGR-A3: a bare nation name scanned out of the command text
                # gets the same treatment as one the parser resolved — keep it
                # verbatim so the executor can name the nation, rather than
                # letting the combined fuzzy pass auto-correct it into a
                # province. Checked before the demonym rule for the same
                # reason as above.
                _word_nation = resolve_typed_nation(word, world)
                if _word_nation:
                    # The canonical tag, not the raw casing — "austria" is not
                    # in the validator's target set and would be silently
                    # nulled back to None.
                    llm_result["target"] = _word_nation
                    break

                # A nation demonym ("Austrians") is a generic army reference,
                # not a province — never fuzzy-match it into a region here
                # (it drifted to "Asturias"). Leave target None → auto-target.
                if _is_nation_demonym(word, world):
                    continue

                # CR-0: an exact or edit-distance-1 enemy name wins before
                # the combined fuzzy pass (partial-ratio scoring rewarded
                # "La Mancha" over "Mack" for the typo "Mach")
                #
                # Aug 30, 2026 review: this arm carried NONE of the shape gates
                # its two sibling auto-correct arms below carry, so any
                # sentence word within one edit of a commander's name became
                # the attack target — measured, "Ney, attack across the moor"
                # resolved target=Moore, a fogged British marshal in London,
                # and the refusal ("No intelligence on Moore's position")
                # confirmed a hidden commander's existence from a landscape
                # noun. Two rules, both stating something true about names:
                # a proper name does not take an article or sit behind a
                # locative preposition ("the moor", "across the moor"), and a
                # PRISONER is not a target — he is at his captor's capital at
                # strength 0, and PC15-4 already refuses him by name.
                _articled = _prev_word in _NAME_BLOCKING_PREFIXES
                near_enemy = (_closest_by_edit_distance(word, known_enemies)
                              if len(word) >= 3 and not _articled else None)
                if near_enemy is not None and _is_targetable_enemy(near_enemy, world):
                    llm_result["target"] = near_enemy
                    break

                # Try matching against all targets
                all_targets = known_regions + known_enemies
                target_result = self.fuzzy_matcher.match_with_context(
                    word,
                    all_targets
                )

                # PARSE-NEG evaluation: an EXACT name still binds outright, but
                # an auto-correct must now look like a typed mistake. Without
                # this second gate the partial-ratio scorer kept promoting
                # sentence words no stopword list would ever catch — "relieved"
                # became Rhineland, and "Ney, hold until relieved" issued a HOLD
                # on a province 400km away, at confidence 0.9.
                # Aug 30, 2026 review: `_plausible_name_typo` cannot separate a
                # real typo from an ordinary English word that happens to sit
                # one edit from a name — "moor" and "Moore" share a first
                # letter and one edit, so "Ney, attack across the moor" bound
                # a fogged British marshal in London and the refusal ("No
                # intelligence on Moore's position") disclosed him. Grammar
                # separates them where spelling cannot: a proper NAME does not
                # take an article. Applied to commander names ONLY — plenty of
                # provinces are spoken with one ("the Rhineland", "the Tyrol"),
                # so gating regions here would break ordinary orders.
                _match_name = target_result.get("match") or ""
                if _articled and _match_name in known_enemies:
                    continue
                if target_result["action"] == "exact":
                    llm_result["target"] = target_result["match"]
                    break
                if (target_result["action"] == "auto_correct"
                        and _plausible_name_typo(word, _match_name)):
                    llm_result["target"] = target_result["match"]
                    break

        return (llm_result, None)

    def _and_clause_is_a_second_order(self, command_text: str, game_state):
        """FA-50: the bare `and <verb>` arm, decided by evidence.

        "Ney, attack Mack and hold Rhineland" is two orders; "Ney, defend
        and hold" and "secure and hold vienna" are one, and both are pinned.
        The discriminator is evidence, not style: SPLIT only when clause 1
        parses to a real action on its own AND clause 2 carries its OWN
        object. A bare second verb names no object, so "Ney, defend and
        hold" stays one order — and the three hold IDIOMS are exempted
        outright, because `defend and hold belgium` DOES name an object and
        is still one order.

        Returns (first, tail) or None. Never splits when both clauses name
        the same object — "attack Mack and destroy Mack" is one order said
        twice.
        """
        if _HOLD_IDIOM_RE.search(command_text):
            return None
        match = _AND_VERB_SPLIT_RE.search(command_text)
        if not match:
            return None
        first = command_text[:match.start()].strip().rstrip(',;')
        tail = command_text[match.end():].strip()
        if not first or not tail:
            return None
        # CR-7-1: the SAME rule as `_split_sequential_orders`. "march to
        # Swabia and attack Mack" is the arrival idiom — `_detect_attack_on_
        # arrival`'s own "and attack" hint — and FA-50's arm had no
        # exemption, so the `and` form of the engine's one two-step order was
        # split into a march plus a "One order at a time" note while the
        # `then` form fused. A head that cannot carry an arrival ("fortify
        # and attack Mack") still splits, as before.
        if _tail_fuses_onto_head(first, tail):   # CR-7-1 + CC-4 / D7
            # UI6-X73 (row IC, IC-8): the fusion is judged against a head that
            # may ALREADY carry its arrival. "march to Lorraine then attack
            # Mack and charge Mack" / "... and fortify" read the third order as
            # the arrival's a second time and dropped it without a word. One
            # arrival a march: what lies behind a fused arrival is a THIRD
            # order — the relay's, named in its note, never dropped.
            third = _third_order_behind_the_arrival(command_text, match)
            if third is not None:
                # The evidence rule above, for the third clause: it must be an
                # order the fast layer reads, and never the arrival's own
                # attack said twice ("... then attack Mack and destroy him").
                # A CHARGE is its own gated order (UI6-X41 / X56), never emphasis.
                third_parse = self.llm.fast_parse(third[1], game_state)
                if third_parse.action == "unknown":
                    return None
                if third_parse.action == "attack":
                    said = str(third_parse.target or "").strip().lower()
                    if not said or said in third[0].lower():
                        return None
                return third
            return None
        # DD0-18 (a) (S4 part 4, October 11, 2026): "break camp and march to
        # Bohemia" / "strike camp and march" is ONE order — the march (D10's
        # pin, attack_vocabulary's note). The camp struck is the unfortify
        # only when nothing marches after it.
        if re.search(r"\b(?:strike|break)s?\s+camp\s*$", first, flags=re.IGNORECASE):
            return None
        head_parse = self.llm.fast_parse(first, game_state)
        if head_parse.action == "unknown":
            return None
        # UI6-X58: a bare RETREAT behind another order ("defend and retreat",
        # "hold Lorraine and retreat") is a second order the head must not eat:
        # the tail is relayed with its note, never dropped, never the verb that
        # replaces the head's.
        if (head_parse.action != "retreat" and _BARE_RETREAT_TAIL_RE.fullmatch(tail.strip(" .!"))):
            return (first, tail)
        tail_parse = self.llm.fast_parse(tail, game_state)
        if tail_parse.action == "unknown":
            return None
        if not tail_parse.target:
            # UI6-X41: an enemy commander's NAME is public (the doctrine), so a
            # tail that names one carries its own object even where the fast
            # layer binds nothing for a man out of sight - "charge Mack and
            # attack Kutuzov" was one muster attack on Mack, the charge's
            # arming gate bypassed and the charge silently rewritten.
            if not _tail_names_a_foe(tail, game_state):
                return None
        if head_parse.target and tail_parse.target and str(
                tail_parse.target).strip().lower() == str(
                head_parse.target).strip().lower():
            # UI6-X41: a CHARGE is gated (one victory arms it) - "charge Mack
            # and attack Mack" is not one order said twice; folded, the line
            # ran as a plain muster attack and the charge was silently dropped.
            if not (head_parse.action == "charge" and tail_parse.action != "charge"):
                return None
        return (first, tail)

    # The verb FAMILIES a bare second verb repeats rather than adds to:
    # "attack Mack, charge!" is one order said with emphasis, not an attack
    # followed by a cavalry charge for the player's seal.
    _SAME_FAMILY = (
        frozenset({"attack", "charge", "bombard"}),
        frozenset({"move", "retreat"}),
        frozenset({"defend", "fortify", "hold", "wait"}),
    )

    def _comma_clause_is_a_second_order(self, command_text: str, game_state):
        """CR-7-3 (CQ-10): the BARE-COMMA arm, decided by evidence.

        `Ney, fortify, attack Mack` was the fifth tail form on which the
        swallow CR-7-1 closed survived — a comma is the address separator,
        so `_SEMICOLON_SPLIT_RE` deliberately never matched it. The rule is
        FA-50's shape: try each comma that precedes an order verb, LEFT to
        RIGHT, and split at the first whose head fast-parses to a real
        action on its own (a bare name — "Ney" — parses to `unknown`, which
        is what keeps every address form whole) and whose tail parses to a
        real action too. A tail that names no object and merely repeats the
        head's verb family ("attack Mack, charge!") is emphasis, not a
        second order, and stays one order.

        An attack tail behind a head that can carry an arrival is the
        arrival idiom and is not split here either (`_head_can_carry_
        arrival`); its third clause, if any, is found by the sequel scan.
        """
        # SF-CMD-1 W5 / CRT-11 (Oct 3, 2026): ", Davout support him" — a
        # comma followed by a MARSHAL OF OURS and an order verb is the second
        # order's boundary too (the static rule wanted the verb right after
        # the comma, so "Ney attack Mack, Davout support him" was one order
        # and the support's object "him" was looked up as a marshal).
        _named_split = _comma_name_verb_split_re(game_state)
        if not _COMMA_VERB_SPLIT_RE.search(command_text) and not (
                _named_split and _named_split.search(command_text)):
            return None
        # WO-6's leading FILLER ("Ney, wait, march to Lorraine" — the `wait,`
        # is an interjection, and FA-R3 pins the sentence as a 2-AP march):
        # a comma inside the filler span is never a boundary. `strip_
        # leading_filler` blanks the filler same-length, so its span is the
        # run of blanks after the address.
        filler_end = 0
        _addr = ADDRESS_TOKEN_RE.match(command_text)
        _after = _addr.end() if _addr else 0
        _blanked = strip_leading_filler(command_text[_after:].lower())
        if _blanked != command_text[_after:].lower():
            filler_end = _after + (len(_blanked) - len(_blanked.lstrip(" ")))
        _boundaries = list(_COMMA_VERB_SPLIT_RE.finditer(command_text))
        if _named_split:
            _boundaries += list(_named_split.finditer(command_text))
        _boundaries.sort(key=lambda mm: mm.start())
        for match in _boundaries:
            if match.start() < filler_end:
                continue
            first = command_text[:match.start()].strip().rstrip(',;')
            tail = command_text[match.end():].strip()
            if not first or not tail:
                continue
            # The ADDRESS comma and every other non-head: the head must OPEN
            # with an order verb once its address is stripped. A bare name
            # ("Talleyrand" alone opens the Cabinet's nation picker, so
            # `fast_parse` is not `unknown` for him — the FA-50 gate alone
            # would have split "Talleyrand, build rapport with Saxony" into
            # a picker and a dropped mission, measured on the corpus), a
            # unit named like a verb ("the Guard"), an inversion ("should
            # Mack advance") are all refused here. The mutation sweep found a
            # separate bare-address guard and a whole-sentence refusal guard
            # INERT beside this one — both were deleted rather than kept as
            # unpinnable belt (September 22, 2026).
            # DD-0 S4: a TELEGRAPH head ("ney frankfurt", "Marshal Ney: Brabant",
            # "Ney to Swabia") opens with no verb and is a head all the same —
            # without this, "ney frankfurt with Lannes in support" handed the
            # whole line to the strategic layer, which read the SUPPORT.
            if (not _HEAD_OPENS_WITH_A_VERB_RE.match(first)
                    and not _is_telegraph_head(first, game_state)):
                continue
            head_parse = self.llm.fast_parse(first, game_state)
            if (head_parse.action == "unknown" or head_parse.action in NON_ORDER_ACTIONS
                    or getattr(head_parse, "refusal", None)):
                continue
            if _tail_fuses_onto_head(first, tail):   # CR-7-1 + CC-4 / D7
                return None
            tail_parse = self.llm.fast_parse(tail, game_state)
            if tail_parse.action == "unknown":
                return None
            if not tail_parse.target and not _tail_names_a_foe(tail, game_state) and any(
                    head_parse.action in fam and tail_parse.action in fam
                    for fam in self._SAME_FAMILY):
                return None
            if (head_parse.target and tail_parse.target
                    and str(tail_parse.target).strip().lower()
                    == str(head_parse.target).strip().lower()):
                return None
            return (first, tail)
        return None

    # S4 part 3 (DD0-17): the pre-parse rewrites whose match CONSUMES the
    # head of the line — a building, a man's merit, a law's name, a court's
    # name, a landing's place — so the executor's addressee gate must not
    # read that head as a name.
    _HEAD_RESTATING_RULES = frozenset({
        "rewrite_build_idiom", "rewrite_reward_idiom", "rewrite_pass_a_law",
        "rewrite_invest_gold", "rewrite_naval_landing", "rewrite_trailing_end_turn",
        # DD0-20 (S5, October 11, 2026): the seventh set's head shapes — "Talk
        # to Spain …", "The Emperor commands a levy in …", "Have the Cabinet
        # …", "Everybody on Mack …", "Sortez — Soult …", "Hit John … — Massena,
        # …", "Where Mack is, there Ney goes …", "Mack is at Swabia, so …".
        "rewrite_talk_to", "rewrite_levy", "rewrite_cabinet_delegation",
        "rewrite_everybody_on", "strip_head_word_before_dash",
        "strip_aim_before_addressed_order", "rewrite_where_foe_is_there_goes",
        "strip_foe_premise_so", "rewrite_mend_walls", "rewrite_sound_out",
    })

    def parse(self, command_text: str, game_state: Optional[Dict] = None, world=None) -> Dict:
        """FA slice 7 review round (R1-1): the verb-typo repair is applied
        HERE, before any reader sees the sentence — the first cut rewrote
        only the mock chain's own text, so "Davout, hodl Lorraine" parsed as
        `hold` while the strategic layer read "hodl" and produced a stance
        change at Rhineland, and "hodl Lorraine, then attack Mack" FOUGHT
        (the split gate never saw a halt). The typed text stays the record
        (`raw_input` / `raw_command`, R1-11); the note rides the `warning`
        seam on success and `typo_note` on a refusal.
        """
        import backend.ai.llm_client as _lc
        typed_text = command_text
        typo_note = None
        _friends = _player_marshal_names(game_state)
        _foes = list(_game_state_dict_p(game_state, "enemies"))
        _places = list(_game_state_dict_p(game_state, "map_data"))
        _sovereign = _find_player_sovereign(world if world is not None
                                            else (game_state or {}).get("world")
                                            if isinstance(game_state, dict) else None)
        # Row IC, Session 3 (IC-10, §8.6): a QUESTION to a man ("Ney, what
        # will you do?") and the words that change the task of a man on his
        # own ("Ney, more risk", "stand down", "carry on") are read first, as
        # their own parse; then the marks of judgement ("on your own", "as you
        # see fit") and a hold's second province are set aside before any
        # reader can make them part of a place (`backend/ai/own_words.py`).
        from backend.ai import own_words as _own_words
        _own_world = world if world is not None else (
            game_state.get("world") if isinstance(game_state, dict) else None)
        _own_regions = list(getattr(_own_world, "regions", {}) or {})
        _own_line = _own_words.read_line(command_text, _friends, _own_regions,
                                         _own_names(_own_world))
        if _own_line is not None:
            _ptrace.decide("parser", "own_words", str(_own_line.get("own") or
                                                      (_own_line.get("command") or {}).get("question")))
            return _own_line
        _b = command_text
        command_text, _own_marks = _own_words.set_aside_marks(command_text)
        # Row IC, Session 4b (IC4-D3): "Ney, act on your own" — a mark of
        # judgement with no task beside it sets him on his own with NO task
        # (`own_order` "free": he makes war as he sees fit).
        if _own_marks:
            _free = _own_words.free_task(command_text, _friends)
            if _free is not None:
                _ptrace.decide("parser", "own_words", "free")
                return {"success": True, "raw_input": typed_text, "mode": "mock",
                        "own": {"kind": "give", "task": "free", "target": "", "risk": int(_free[1]),
                                "second": "", "marks": list(_own_marks), "words": []},
                        "command": {"marshal": _free[0], "action": "own_task", "type": "specific",
                                    "raw_command": typed_text, "mode": "mock"}}
        # Row IC, Session 3b (§9): "Ney, take the war goal" — the task that
        # follows the goal of the war. The phrase is restated as what it means
        # on the board today ("take Vienna" / "pursue Mack") before any reader
        # sees it, and the parse carries the court the goal was named against
        # (`own["goal"]`); with nothing to take it is refused FREE, with why.
        _own_goal = ""
        _goal_hit = _own_words.the_war_goal(command_text, _friends) if _own_world is not None else None
        if _goal_hit is not None:
            from backend.game_logic import war_goals as _war_goals
            _goal_task = _war_goals.task_for(_own_world, _own_world.get_marshal(_goal_hit[0]))
            if _goal_task["refusal"]:
                _ptrace.decide("parser", "war_goal_task", _goal_task["refusal"][:120])
                return {"success": False, "error": _goal_task["refusal"] + " Nothing has been relayed.",
                        "suggestion": None, "raw_input": typed_text, "kind": "task_line",
                        "unknown_name": None, "candidates": [],
                        "short": _goal_task["short"], "offers": list(_goal_task["offers"]),
                        "mode": self._failure_road(None)}
            command_text = (command_text[:_goal_hit[1]] + _goal_task["words"]
                            + command_text[_goal_hit[2]:])
            _own_goal = _goal_task["court"]
            if not _own_marks:
                _own_marks = ["the war goal"]      # a task by its nature: always his own
        command_text, _own_second = _own_words.two_provinces(command_text, _own_regions,
                                                             marked=bool(_own_marks))
        _ptrace.note("parser", "own_words_set_aside", _b, command_text)
        # UI6-X54: a pronoun behind a COMPOUND subject has no single referent
        # whatever the joiner or the verb - read on the typed line BEFORE any
        # split, rewrite or binding can carry the man in sight in its place.
        _compound = self._compound_pronoun_refusal(command_text, game_state)
        if _compound is not None:
            _ptrace.decide("parser", "compound_pronoun", _compound["error"][:120])
            return {"success": False, "error": _compound["error"], "suggestion": None,
                    "raw_input": typed_text, "kind": "compound_pronoun",
                    "unknown_name": None, "candidates": [], "mode": self._failure_road(None)}
        # UI6-X65: "<an order> because|since <an order verb> <Name>" - two orders
        # joined by a reason word; the second replaced the first ("Ney, move to
        # Lorraine because attack Mack" fought Mack). Refused free, both named.
        _two = _because_joins_two_orders(command_text)
        if _two is not None:
            _ptrace.decide("parser", "two_orders", _two[:120])
            return {"success": False, "error": _two, "suggestion": None,
                    "raw_input": typed_text, "kind": "two_orders",
                    "unknown_name": None, "candidates": [], "mode": self._failure_road(None)}
        # UI6-X41 / X55: "<an order> so|therefore|thus|hence <an order verb>" is
        # two orders joined as "then" joins them - rewritten HERE, before the
        # promotion of a tactical "move to" into the march idiom and every
        # other reader of a typed "then", so the two roads are one.
        _b = command_text
        command_text = consequence_as_then(
            command_text, foes=foe_names_for_guards(game_state, text=command_text))
        _ptrace.note("parser", "consequence_as_then", _b, command_text)
        # DD-0 S4 (October 10, 2026): THE READING — one tokenised reading of
        # the typed line, peeled from the outside in (the support suffix, the
        # precaution, the reason tail, the trailing vocative, the address, the
        # comma aside, the rhetoric), so no tail can become a province and no
        # trailing name the man the order is about. The typed text is never
        # spliced: the line below is COMPOSED from the Reading's spans. Rules
        # SYSTEMS_REFERENCE.md §104; the stages ride the trace as `reading`.
        # Row IC, Session 2 (IC-9) — EXACT ORDERS, read FIRST. CC-4 / D8's
        # standing contingency ("Ney, if Mack advances fall back to Bohemia"
        # is a HOLD where he stands that watches and fires) grown into a LIST
        # of if-thens: "Soult, hold Lorraine. If attacked, dig in. If
        # outnumbered, fall back on Champagne." The if-thens are read off the
        # line (`if_thens.read` — the word table's eight ifs and five thens)
        # and the ORDER's own words are what every reader below sees ("Soult,
        # hold Lorraine"; "Ney, hold" when the line is only if-thens), so the
        # clause guard never meets an `if` this grammar took — and still
        # refuses every other conditional shape. It runs before THE READING
        # peels asides and rhetoric: a line's own words ("attack whatever the
        # odds") are part of the if-then, not an aside. (A second read below
        # catches a line whose ADDRESS the peelers had to restate first.)
        from backend.commands import if_thens as _if_thens
        _enemies = ([m.name for m in world.marshals.values()
                     if m.nation != world.player_nation]
                    if world is not None else [])
        _regions = list(getattr(world, "regions", {}) or {})
        _b = command_text
        # IC-8: the NEW task words ("keep Lorraine", "stay with Ney") and a
        # march's "then dig in", restated as the table words they mean.
        command_text = _if_thens.restate_task_words(
            command_text, _player_marshal_names(game_state), _regions)
        _ptrace.note("parser", "restate_task_words", _b, command_text)
        # IC-8 (§8.3, "what the line refuses"): a leading "first" is dropped
        # so the relay gives the first order and offers the second ("Murat,
        # first take Swabia then support Soult" gave the SECOND); a stretch of
        # country and "their main army" are refused free, with the nearest
        # real sentences offered ("hold between Munich and Vienna" marched him
        # to hold "Between Munich"; "attack their main army" attacked Maine).
        from backend.commands import task_line as _task_line
        command_text = _task_line.drop_leading_first(
            command_text, _player_marshal_names(game_state))
        _task_words_restated = command_text != _b
        _no_task = _task_line.refusal(world, command_text,
                                      _player_marshal_names(game_state), _regions)
        if _no_task is not None:
            _ptrace.decide("parser", "task_line", _no_task["error"][:120])
            return {"success": False, "error": _no_task["error"], "suggestion": None,
                    "raw_input": typed_text, "kind": "task_line",
                    "unknown_name": None, "candidates": [],
                    "short": _no_task["short"], "offers": list(_no_task["offers"]),
                    "mode": self._failure_road(None)}
        _b = command_text
        _exact = _if_thens.read(
            command_text, _player_marshal_names(game_state), _enemies, _regions)
        if _exact is not None:
            command_text = f"{_exact['address']}, {_exact['order']}"
        _ptrace.note("parser", "read_if_thens", _b, command_text)
        from backend.ai import reading as _reading
        _read = _reading.read(command_text, _friends, _foes, _places,
                              list(_lc._extract_known_nations(game_state).values()))
        _reading_fired = bool(_read.rows)
        for _rule, _before, _after in _read.rows:
            _ptrace.note("reading", _rule, _before, _after)
        if _reading_fired:
            command_text = _read.text()
        _precaution_note = ("in case" in _read.notes)
        # DD-0 S3b (October 10, 2026): the instrument's own rewrites — the
        # please, the urgency, the aside, the self-correction, the arrival
        # wait, the second man in support, the sent marshal, the field's
        # idioms, the reward and the invest — FIRST, before even the typo
        # repair (which keys on the verb's position after the address):
        # rules SYSTEMS_REFERENCE.md §103. S4 adds its vocabulary here too.
        from backend.ai import dd0_rewrites as _dd0
        _dd0_rows = _dd0.apply_all(command_text, _friends, _foes, _places, _sovereign)
        _dd0_fired = bool(_dd0_rows) or _reading_fired
        for _rule, _before, _after in _dd0_rows:
            _ptrace.note("parser", _rule, _before, _after)
            command_text = _after
        repaired, typo_note = repair_leading_verb_typo(command_text, game_state)
        if repaired and repaired != command_text:
            _ptrace.note("parser", "repair_leading_verb_typo", command_text, repaired)
            command_text = repaired
        else:
            typo_note = None
        # CR-7-1 rider (CQ-9): a tactical "move to" / "go to" head with an
        # attack-on-arrival tail is the march idiom — promoted here, after
        # the typo repair and before any reader, so every downstream layer
        # sees `march to` by construction. The typed text stays the record
        # (R1-11): `raw_input` / `raw_command` carry what the player wrote,
        # and none of their readers re-derive the march from them.
        # SF5-RV13 (Step 7): the Emperor's impatience is taken out before any
        # reader sees the line — "Ney, do as I say and attack Mack" is
        # `Ney, attack Mack` (the question tests read the same residue, so a
        # line that is only the rhetoric is left whole and stays a question).
        from backend.ai.clause_guards import strip_emphasis
        _emphatic = strip_emphasis(command_text)
        _emphasis_stripped = _emphatic != command_text
        if _emphasis_stripped:
            _ptrace.note("parser", "strip_emphasis", command_text, _emphatic)
            command_text = _emphatic
        promoted = False
        promoted_text = promote_tactical_move_with_arrival_tail(command_text)
        if promoted_text != command_text:
            _ptrace.note("parser", "promote_tactical_move_with_arrival_tail",
                         command_text, promoted_text)
            command_text = promoted_text
            promoted = True
        # SF-CMD-1 W2 (Oct 3, 2026): the contingency phrasings the engine can
        # hold, said in its own words BEFORE any reader sees the line — the
        # arrival idiom ("… when you get there" is the tail), the engagement
        # clause ("once Ney engages Mack, hit his flank" is SUPPORT Ney) and
        # the halt tail ("but stop if Mack turns on you" is the contact
        # interrupt's own rule, dropped with a note on the `warning` seam).
        # The premise ("if Mack is still in Swabia, …") is read in main.py,
        # which holds the world to check it against.
        from backend.ai.condition_grammar import (
            HALT_TAIL_NOTE, rewrite_engagement_support,
            strip_arrival_idiom, strip_halt_tail)
        _rewritten = False
        # Row IC (IC-9): the exact order's SECOND read — a line whose
        # address the peelers above had to restate first ("Tell Soult to hold
        # Lorraine. If attacked, dig in.") — where CC-4 / D8's extractor
        # stood. A line the first read took is already its own order.
        if _exact is None:
            _b = command_text
            _exact = _if_thens.read(
                command_text, _player_marshal_names(game_state), _enemies, _regions)
            if _exact is not None:
                command_text = f"{_exact['address']}, {_exact['order']}"
            _ptrace.note("parser", "read_if_thens_again", _b, command_text)
        _contingency = _exact is not None or _task_words_restated
        # IC-8 (§8.3 "How bold"): the how-bold words are READ and SET ASIDE —
        # one that trails a name is taken out of the order's own words before
        # any reader ("hold Rhineland carefully" held the province "Rhineland
        # Carefully"), and every one found is recorded for the read-back's
        # "Not taken" row. An if-then's own "whatever the odds" was read above
        # and is no longer in these words.
        _b = command_text
        command_text, _risk_words = _if_thens.set_aside_risk_words(
            command_text, list(_player_marshal_names(game_state)) + _enemies + _regions)
        _risk_set_aside = command_text != _b
        _ptrace.note("parser", "set_aside_risk_words", _b, command_text)
        # … and a LOOSE TIME ("through the winter", "for two weeks", "as long
        # as it takes") the same way: the words were dropped and the order
        # given with no limit; the read-back names them and offers "for 3 turns".
        _b = command_text
        command_text, _loose_time = _task_line.set_aside_loose_time(command_text)
        _risk_set_aside = _risk_set_aside or command_text != _b
        _ptrace.note("parser", "set_aside_loose_time", _b, command_text)
        # the fresh census (Oct 3, 2026): "hit Mack" is an attack when Mack is
        # a foe the parser knows; "send Murat after Mack" is Murat's pursuit.
        _b = command_text
        command_text, _plain = rewrite_plain_attack_forms(command_text, game_state)
        _ptrace.note("parser", "rewrite_plain_attack_forms", _b, command_text)
        _b = command_text
        command_text, _arr = strip_arrival_idiom(command_text)
        _ptrace.note("parser", "strip_arrival_idiom", _b, command_text)
        _b = command_text
        command_text, _friend = rewrite_engagement_support(
            command_text, _player_marshal_names(game_state))
        _ptrace.note("parser", "rewrite_engagement_support", _b, command_text)
        # CRT-11 (Oct 3, 2026): a second name is a ROLE — "march in support
        # of Ney", "come to Ney's support", "follow Ney in and back him up"
        # are the engine's SUPPORT order, restated before any reader.
        from backend.ai.second_name import rewrite_support_role
        _b = command_text
        command_text, _role = rewrite_support_role(
            command_text, _player_marshal_names(game_state))
        _ptrace.note("parser", "rewrite_support_role", _b, command_text)
        _friend = _friend or _role
        # RS-11 (Oct 3, 2026): "take <province>" — the objective resolved to
        # a marshal and a road the march law allows (see the rule's header).
        _before_take = command_text
        command_text, _take_note = rewrite_take_objective(command_text, game_state, world)
        _ptrace.note("parser", "rewrite_take_objective", _before_take, command_text)
        _friend = _friend or (command_text != _before_take)
        _b = command_text
        command_text, _halt_tail = strip_halt_tail(command_text)
        _ptrace.note("parser", "strip_halt_tail", _b, command_text, tail=_halt_tail)
        # SF-CMD-2's head (Step 7): "with the Guard" is company, not an order.
        _b = command_text
        command_text, _guard_note, _guard_changed = rewrite_guard_company(
            command_text, game_state, world)
        _ptrace.note("parser", "rewrite_guard_company", _b, command_text)
        # (`_plain` is NOT restored: the pledge/hit forms rewrite the record
        # too, as NP-1's normalisation does — the executor's addressee gate
        # reads `raw_command`, and 'Pledge France' is no officer of ours.)
        _rewritten = bool(_arr or _friend or _halt_tail or _guard_changed
                          or _emphasis_stripped or _dd0_fired or _contingency
                          or _risk_set_aside)
        result = self._parse_text(command_text, game_state, world)
        # Row IC (IC-9): the if-thens ride the standing order they were typed
        # with — settled against the man and the order (three lines for a
        # marshal who follows orders to the letter, one on a hold for anyone
        # else; one attack line; no repeats). A line this order cannot carry
        # is NEVER dropped in silence: the whole line is refused free, naming
        # it, with the line as understood offered back (`understood`).
        if _exact is not None and isinstance(result, dict) and result.get("success"):
            result = self._with_if_thens(result, _exact, world, typed_text)
        # IC-8: the how-bold words the order carried ride the parse for the
        # read-back to name — never on a posture order, whose own word it is.
        if (_risk_words and isinstance(result, dict) and result.get("success")
                and isinstance(result.get("command"), dict)
                and result["command"].get("marshal")
                and result["command"].get("action") != "stance_change"):
            result["risk_words"] = list(_risk_words)
        # Row IC, Session 3: a task ON HIS OWN — the line said so, or it
        # carries a how-bold word to a bold or careful man who may be set on
        # his own (`_attach_own`); its how-bold words are then TAKEN.
        result = _attach_own(result, _own_world, _own_marks, _risk_words, _own_second)
        if _own_goal and isinstance(result, dict) and isinstance(result.get("own"), dict):
            result["own"]["goal"] = _own_goal      # (Session 3b) the task serves that war's goal
        # IC-7: "attack <him>, held back" — the attack, without the glorious
        # charge (`combat_executor._execute_attack` reads the flag; the words
        # are the word table's).
        if (isinstance(result, dict) and result.get("success")
                and isinstance(result.get("command"), dict)
                and result["command"].get("action") == "attack"
                and result["command"].get("marshal") and result["command"].get("target")
                and not result.get("is_strategic")
                and _if_thens.held_back_in(typed_text, _enemies)):
            result["command"]["held_back"] = True
        if (_loose_time and isinstance(result, dict) and result.get("success")
                and isinstance(result.get("command"), dict)
                and result["command"].get("marshal")):
            result["loose_time"] = list(_loose_time)
        # DD0-19 (S4 part 4, October 11, 2026): a bare Cabinet verb at the
        # head of a DIPLOMATIC parse ("Approach Bavaria about tightening our
        # alliance") is the order's own head, never an addressee the gate may
        # take for a name nobody has; 'Pledge France' is no Cabinet verb and
        # stays no officer of ours (CX-R1). Read whether or not a rewrite ran.
        if isinstance(result, dict):
            _cmd = result.get("command")
            if (isinstance(_cmd, dict) and _cmd.get("type") == "diplomatic"
                    and _lc._bare_cabinet_verb(str(typed_text or "").lower())):
                _cmd["_head_restated"] = True
        if _rewritten and isinstance(result, dict):
            result["raw_input"] = typed_text
            command = result.get("command")
            if isinstance(command, dict):
                command["raw_command"] = typed_text
                # S4 part 3 (DD0-17): a rewrite that restated the HEAD of
                # the line as the order — the executor's addressee gate
                # (`_unbound_addressee`) reads the typed line and must not
                # take that head for a name nobody has.
                if any(rule in self._HEAD_RESTATING_RULES for rule, _, _ in _dd0_rows):
                    command["_head_restated"] = True
                # DD0-19 (S4 part 4, October 11, 2026): the Reading that set
                # aside the HEAD of the line — a leading rhetoric sentence
                # ("More men. Recruit in Orleanais.") or a foe statement — has
                # consumed what the gate would take for an addressee ("More").
                if any(rule in ("peel_rhetoric", "peel_foe_statement") for rule, _, _ in _read.rows):
                    command["_head_restated"] = True
            if _halt_tail and result.get("success"):
                note = HALT_TAIL_NOTE.format(tail=_halt_tail)
                result["warning"] = (f"{result['warning']} {note}"
                                     if result.get("warning") else note)
            if _take_note and result.get("success"):
                result["warning"] = (f"{result['warning']} {_take_note}"
                                     if result.get("warning") else _take_note)
            if _guard_note and result.get("success"):
                result["warning"] = (f"{result['warning']} {_guard_note}"
                                     if result.get("warning") else _guard_note)
            if _precaution_note and result.get("success"):
                from backend.ai.reading import PRECAUTION_NOTE
                result["warning"] = (f"{result['warning']} {PRECAUTION_NOTE}"
                                     if result.get("warning") else PRECAUTION_NOTE)
        if (typo_note or promoted) and isinstance(result, dict):
            result["raw_input"] = typed_text
            command = result.get("command")
            if isinstance(command, dict):
                command["raw_command"] = typed_text
        if typo_note and isinstance(result, dict):
            result["typo_note"] = typo_note
            if result.get("success"):
                result["warning"] = (f"{result['warning']} {typo_note}"
                                     if result.get("warning") else typo_note)
        return result

    def _parse_text(self, command_text: str, game_state: Optional[Dict] = None, world=None) -> Dict:
        """
        Parse a command from the player.

        Args:
            command_text: Natural language command
            game_state: Current game state (for validation)

        Returns:
            Dict with the following structure on success:
            {
                "success": True,
                "command": {
                    "marshal": str | None,
                    "action": str,
                    "target": str | None,
                    "confidence": float,
                    "type": str | None,
                    "target_stance": str | None  # For stance_change
                },
                "raw_input": str,
                # Phase 5 - REQUIRED by main.py for feedback generation:
                "strategic_score": int,  # 0-100, from LLM or default 10
                "ambiguity": int,        # 0-100, from LLM or default 5
                "mode": str,             # "mock" or "live"
                "warning": str | None    # Optional validation warning
            }

            On failure:
            {
                "success": False,
                "error": str,
                "suggestion": str | None,
                "raw_input": str
            }

        IMPORTANT: main.py reads strategic_score, ambiguity, and mode from
        the TOP LEVEL of this return dict for feedback generation. If these
        fields are missing, feedback will silently fail to generate.
        """
        try:
            # NP-1: sovereign address normalization — "(the) Emperor, ...",
            # leading first person ("I will march to Ulm") and the trailing
            # self-marker ("... myself") rewrite to a canonical address
            # BEFORE every downstream stage, so the fast parser, LLM,
            # fuzzy matching and strategic detection agree by construction.
            # Dormant unless the player roster holds a sovereign.
            _sovereign = _find_player_sovereign(world)
            # NPC-10 (Score Finish Step 7 slice 5a): "hold talks with Prussia"
            # is diplomacy — never the HOLD order on a province "Talks".
            _b = command_text
            command_text = rewrite_hold_talks(command_text)
            _ptrace.note("parser", "rewrite_hold_talks", _b, command_text)
            # NP-X9: "Ney moves to Lorraine" / "the Emperor marches to Swabia"
            # — the inflected order is the order, restated in the imperative.
            _b = command_text
            command_text = rewrite_inflected_order(command_text, game_state,
                                                   _sovereign)
            _ptrace.note("parser", "rewrite_inflected_order", _b, command_text)
            # SF-CMD-1 W6 (Oct 3, 2026): an EPITHET is a name the game itself
            # printed — "Iron Marshal, dig in", "the Bravest of the Brave,
            # attack Mack". Rewritten to the man's roster name before every
            # downstream stage, from the scenario's own authored ability names
            # plus the two famous nicknames; a title the board does not carry
            # ("Prince of Moskowa") stays refused.
            _b = command_text
            command_text = rewrite_epithets(command_text, game_state, world)
            _ptrace.note("parser", "rewrite_epithets", _b, command_text)
            # SF-CMD-1 W7 (Oct 3, 2026): "Emperor to Rhineland" / "Ney to
            # Swabia" — the telegraphic march. Only a roster name (or the
            # sovereign's title) at the head and a province the map knows at
            # the end; everything else is left alone.
            _b = command_text
            command_text = rewrite_telegraphic_march(command_text, game_state, world,
                                                     _sovereign)
            _ptrace.note("parser", "rewrite_telegraphic_march", _b, command_text)
            if _sovereign:
                _b = command_text
                command_text = normalize_sovereign_address(
                    command_text, _sovereign)
                _ptrace.note("parser", "normalize_sovereign_address", _b, command_text)
            # SF-CMD-2's head: on every board, the reflexive never reaches a
            # destination (NP-X1 — the sovereign-free arm).
            _b = command_text
            command_text = strip_self_markers(command_text)
            _ptrace.note("parser", "strip_self_markers", _b, command_text)
            # UI6-X41: "<order> so|therefore|thus|hence <order verb> ..." takes
            # the `then` road (the one proven sequel relay), never its own path.
            _b = command_text
            command_text = consequence_as_then(
                command_text, foes=foe_names_for_guards(game_state, text=command_text))
            _ptrace.note("parser", "consequence_as_then", _b, command_text)

            # CR-2: sequential compound orders — parse the FIRST clause and
            # report the dropped tail instead of letting the second clause
            # leak into target extraction / strategic detection ("attack
            # Bern, then hold your positions" fabricated a phantom region
            # "Your Positions" with a stray HOLD upgrade). The trial parse
            # is the deterministic fast layer only; when the first clause
            # alone is unparseable ("if attacked, then retreat"), the full
            # text keeps its historical behavior.
            effective_text = command_text
            dropped_sequel = None
            # SF-CMD-1 W1 (Oct 3, 2026): A QUESTION IS NEVER SPLIT. "how do
            # Davout and Bernadotte get on" was cut at "and Bernadotte" into a
            # first clause "how do Davout" — the relationship question never
            # reached the desk and the tail was reported dropped. The shared
            # question verdict (CRT-3's) is read before any sequel split.
            from backend.ai.clause_guards import is_question as _is_q
            from backend.ai.llm_client import _question_subjects as _q_subjects
            _asks = A_QUESTION_IS_NEVER_SPLIT and _is_q(
                command_text, _q_subjects(game_state))
            if _asks:
                _ptrace.decide("parser", "is_question", "a question is never split")
            if not _asks:
                _arrival_charge = self._charge_on_arrival_refusal(
                    command_text, game_state, world)
                if _arrival_charge is not None:
                    _ptrace.decide("parser", "arrival_charge", _arrival_charge["error"][:120])
                    return {"success": False, "error": _arrival_charge["error"],
                            "suggestion": None, "raw_input": command_text,
                            "kind": "arrival_charge", "unknown_name": None,
                            "candidates": [], "mode": self._failure_road(None)}
            sequel_split = (None if _asks
                            else _split_sequential_orders(command_text, game_state))
            # DD0-5 (October 10, 2026): "what's in Tyrol? Massena, find out" —
            # a question with an ADDRESSED order behind it is the question
            # and a relay tail, never a question that eats the order.
            if _asks and sequel_split is None:
                from backend.ai.dd0_rewrites import split_question_and_order
                _qo = split_question_and_order(command_text, _player_marshal_names(game_state),
                                               list(_game_state_dict_p(game_state, "enemies")))
                if _qo is not None:
                    effective_text, dropped_sequel = _qo
                    _ptrace.note("parser", "split_question_and_order", command_text,
                                 effective_text, dropped_sequel=dropped_sequel)
            if sequel_split is None and not _asks:
                sequel_split = self._and_clause_is_a_second_order(
                    command_text, game_state)
            if sequel_split is None and not _asks:
                sequel_split = self._comma_clause_is_a_second_order(
                    command_text, game_state)
            if sequel_split is not None:
                first_clause, sequel_tail = sequel_split
                # FA-50: this gate is what stops the ADDRESS form
                # "Ney and Davout, attack Mack" from splitting into
                # ("Ney", "Davout, attack Mack") — `fast_parse("Ney")`
                # returns `unknown`. That protection was incidental and
                # unasserted; it is pinned now, because the muster surface
                # depends on it.
                if self.llm.fast_parse(first_clause, game_state).action != "unknown":
                    effective_text = first_clause
                    dropped_sequel = sequel_tail
                elif _is_telegraph_head(first_clause, game_state):
                    # DD-0 S4: the telegraph head ("ney frankfurt, then Lannes,
                    # support Ney") is read by the parser's own rewrite, not
                    # the fast layer — it is a head all the same.
                    effective_text = rewrite_telegraphic_march(
                        first_clause, game_state, world, _sovereign)
                    _ptrace.note("parser", "rewrite_telegraphic_march", first_clause,
                                 effective_text)
                    dropped_sequel = sequel_tail

            # SF-CMD-1 W3 (Oct 3, 2026): the COLLECTIVE address — "Ney,
            # Davout, Soult: everyone converge on Swabia". FA-50's rule stands
            # (one order at a time): the first man takes the order and the
            # rest ride the relay as "<Davout, Soult>: <the same order>", so
            # the next seal issues it to the next man.
            if sequel_split is None and not _asks:
                sequel_split = _split_collective_address(command_text, game_state)
                if sequel_split is not None:
                    effective_text, dropped_sequel = sequel_split
                    sequel_split = None

            # CQ-8 / CQ-38 (Score Finish Step 7 slice 5a): THE SECOND NAME IS
            # HEARD. "Ney and Soult, attack Mack" ran Ney's attack and named
            # Soult nowhere but the muster's own line telling the player to
            # type the order his sentence had already given; "grant Ney and
            # Murat a rente" paid Ney and said nothing of Murat. The first man
            # takes the order as today; the second man's OWN order rides the
            # relay (CR-7-3) for the player's seal — never spent by the game.
            _second = None
            if dropped_sequel is None and not _asks and THE_SECOND_NAME_IS_HEARD:
                _second = _split_second_name(command_text, game_state)
                if _second is not None:
                    effective_text = _second["first_text"]
                    dropped_sequel = _second["order"]

            _ptrace.note("parser", "split", command_text, effective_text,
                         dropped_sequel=dropped_sequel)

            # Step 1: Use LLM to parse natural language
            llm_result = self.llm.parse_command(effective_text, game_state)

            # ════════════════════════════════════════════════════════════
            # DIPLOMATIC COMMAND ROUTING (Phase 8 Session 3)
            # If the parser detected a Talleyrand command, route to
            # diplomatic processing — skip marshal fuzzy matching entirely.
            # ════════════════════════════════════════════════════════════
            if llm_result.get("diplomatic_data"):
                # WO-1 (review finding, Aug 21 2026): this early-return ran
                # BEFORE the enemy-addressee guard, so "Mack, declare war
                # on Prussia" staged the whole ceremony with the addressee
                # silently discarded, and "Kutuzov, improve relations with
                # Prussia" started a standing mission. Same refusal, same
                # register, same builder as the fuzzy pass.
                enemy_refusal = self._enemy_addressee_refusal(
                    effective_text, world, game_state)
                if enemy_refusal is not None:
                    _refused = {
                        "success": False,
                        "error": enemy_refusal["error"],
                        "suggestion": enemy_refusal.get("suggestion"),
                        "raw_input": command_text,
                        "kind": enemy_refusal["kind"],
                        "unknown_name": enemy_refusal["unknown_name"],
                        "candidates": [],
                    }
                    _refused["mode"] = self._failure_road(llm_result)
                    return _refused
                diplomatic_data = llm_result["diplomatic_data"]
                action = diplomatic_data.get("action", "diplomatic_proposal")

                # Error case: military command to Talleyrand
                if action == "diplomatic_error":
                    diplomatic_result = {
                        "success": True,
                        "command": {
                            "marshal": None,
                            "action": action,
                            "target": None,
                            "confidence": 1.0,
                            "type": "diplomatic",
                            "raw_command": command_text,
                            "diplomatic_data": diplomatic_data,
                        },
                        "raw_input": command_text,
                        "strategic_score": 0,
                        "ambiguity": 0,
                        "mode": llm_result.get("mode", "mock"),
                    }
                else:
                    diplomatic_result = {
                        "success": True,
                        "command": {
                            "marshal": None,
                            "action": action,
                            "target": diplomatic_data.get("target_nation"),
                            "confidence": llm_result.get("confidence", 0.95),
                            "type": "diplomatic",
                            "raw_command": command_text,
                            "diplomatic_data": diplomatic_data,
                        },
                        "raw_input": command_text,
                        "strategic_score": 0,
                        "ambiguity": 5,
                        "mode": llm_result.get("mode", "mock"),
                    }
                # Adversarial-review fix: a diplomatic FIRST clause must
                # report a dropped sequel exactly like the military path —
                # "Talleyrand, propose peace with Austria, then attack
                # Bern" silently discarded the second order.
                if dropped_sequel:
                    diplomatic_result["warning"] = sequel_note(dropped_sequel)
                    diplomatic_result["dropped_sequel"] = dropped_sequel
                return diplomatic_result

            # Step 2: Apply fuzzy matching to correct typos
            _pre_fuzzy = _ptrace.command_summary(llm_result)
            llm_result, fuzzy_error = self._apply_fuzzy_matching(
                llm_result, effective_text, world=world, game_state=game_state)
            _ptrace.note("parser", "fuzzy_matching", _pre_fuzzy,
                         _ptrace.command_summary(llm_result))
            if fuzzy_error:
                _ptrace.decide("parser", "fuzzy_error",
                               {k: fuzzy_error.get(k) for k in ("kind", "unknown_name", "error")
                                if fuzzy_error.get(k) is not None})

            # CR-2: the fast parser cleared the 0.7 confidence gate, so the
            # live LLM never saw this command — and the fuzzy pass just
            # proved the fast parse wrong. One deliberate LLM retry before
            # surfacing the error (no-op in mock mode).
            _consulted_mode = None  # IQ9-X3: the road the retry took, if any
            if fuzzy_error and llm_result.get("mode", "mock") == "mock":
                retried, retry_llm_error = self.llm.reparse_with_llm(
                    effective_text, game_state, llm_result)
                # Carry the RETRY's own API-failure signal onto the result
                # dict, so the failure branch below can stamp it and Berthier
                # recovery does not stack a third blocking call.
                if retry_llm_error:
                    llm_result["llm_error"] = True
                if retried is not None:
                    _consulted_mode = retried.get("mode") or None
                    retried, retry_error = self._apply_fuzzy_matching(
                        retried, effective_text, world=world,
                        game_state=game_state, trust_marshal_reading=True)
                    if retry_error is None:
                        llm_result, fuzzy_error = retried, None

            # If fuzzy matching found an invalid marshal/target, return error immediately
            if fuzzy_error:
                failure = {
                    "success": False,
                    "error": fuzzy_error["error"],
                    "suggestion": fuzzy_error.get("suggestion"),
                    "raw_input": command_text,
                    # The action the fast layer recognized — lets the
                    # clarification builder cost the would-be reissue
                    "partial_action": llm_result.get("action"),
                }
                failure["mode"] = self._failure_road(
                    llm_result, _consulted_mode)
                # CR-3(c): main.py's Berthier recovery must not fire a second
                # blocking LLM call when this request's parse call already
                # failed at the API layer.
                if llm_result.get("llm_error"):
                    failure["llm_error"] = True
                # CR-2: structured candidate fields (when present) let
                # main.py raise a clarification question with reissue
                # options instead of a dead-end error string
                for key in ("kind", "unknown_name", "candidates"):
                    if fuzzy_error.get(key) is not None:
                        failure[key] = fuzzy_error[key]
                # CR-7-3: the did-you-mean question this failure becomes
                # must still name the tail it carried ("Grouchy, scout
                # Swabia, then fortify" asked "Whom did you intend?" with
                # the fortify lost in silence).
                if dropped_sequel:
                    failure["dropped_sequel"] = dropped_sequel
                return failure

            # Step 3: Validate the parsed command
            validation_result = self._validate_command(
                llm_result, game_state,
                player_roster=self._get_player_marshals(world, game_state))
            if not validation_result.get("valid"):
                _ptrace.decide("parser", "validation_failed",
                               str(validation_result.get("error") or "")[:120])

            # Step 4: Return complete result
            if validation_result.get("valid"):
                # Classify command type
                command_type = self._classify_command(llm_result, command_text)

                command_dict = {
                    "marshal": llm_result.get("marshal"),  # Can be None for general orders
                    "action": llm_result["action"],
                    # July 19, 2026: collapse the "no specific target" sentinels
                    # to None. The prompt INSTRUCTS the model to answer a vague
                    # order with target="generic", PARSE_TOOL advertises it and
                    # validation blesses it — but the tactical executor rejected
                    # it outright ("Unknown target: generic" / "Region 'generic'
                    # not found"), so every vague command that reached the LLM
                    # died on arrival. With None, the executor's existing
                    # auto-resolve path handles it, which is what the strategic
                    # path has always done with the very same sentinel set.
                    "target": normalize_target(llm_result.get("target")),
                    "confidence": llm_result.get("confidence", 0.9),
                    "type": command_type,
                    "raw_command": llm_result.get("raw_command", command_text),
                    # CR-3(d): actual client state for this parse — the cheat
                    # gate keys off key_source ("none" = no live key armed)
                    # instead of the LLM_MODE env var, which BYOK bypasses.
                    "mode": llm_result.get("mode", "mock"),
                    "key_source": llm_result.get("key_source", "none"),
                }

                # BUG-005 FIX: Preserve target_stance for stance_change action
                if llm_result["action"] == "stance_change" and llm_result.get("target_stance"):
                    command_dict["target_stance"] = llm_result["target_stance"]

                # M2 FIX: Propagate requested recruit type for soft correction message
                # FA slice 7: the question desk's classified question rides
                # `status` into the executor.
                if llm_result.get("question"):
                    command_dict["question"] = llm_result["question"]
                if llm_result.get("requested_type"):
                    command_dict["requested_type"] = llm_result["requested_type"]
                elif llm_result.get("action") == "recruit":
                    # July 18, 2026: derive it from the player's own words when
                    # the upstream parse carries none. PARSE_TOOL has no
                    # `requested_type` property and the prompt never asks for
                    # one, so on the LIVE path this was always None — a recruit
                    # phrasing the fast parser could not classify silently lost
                    # the arm and the soft-correction message never fired.
                    # Deterministic, so it is GR6-safe and also repairs the
                    # case where a live re-parse discarded a fast-parsed arm.
                    _arm = extract_requested_arm(command_text)
                    if _arm:
                        command_dict["requested_type"] = _arm
                if llm_result.get("action") == "build_fleet":
                    # S14E-33: "lay down TWO ships" — the count is read from
                    # the player's own words (deterministic, GR6), whichever
                    # parser produced the action; none named = one keel.
                    from backend.commands.naval_executor import ship_count_in
                    _keels = ship_count_in(command_text)
                    if _keels:
                        command_dict["count"] = _keels

                # CR-5b Flavor Echoing: carry the LLM's delegation flavor line to
                # the RESPONSE seam. command_dict is hand-built from named .get()s,
                # so without this lift the field is silently dropped end-to-end.
                # COSMETIC ONLY — read at main.py's delegation attach seam, never
                # consulted by CR-5 routing (Golden Rule 6).
                if llm_result.get("flavor"):
                    command_dict["flavor"] = llm_result["flavor"]

                # Phase 8 Session 8A: Preserve cheat data
                if llm_result["action"] == "cheat":
                    command_dict["cheat_type"] = llm_result.get("cheat_type")
                    command_dict["cheat_args"] = llm_result.get("cheat_args", [])

                result = {
                    "success": True,
                    "command": command_dict,
                    "raw_input": command_text,
                    # Phase 5: Include scores for feedback generation
                    "strategic_score": llm_result.get("strategic_score", 10),
                    "ambiguity": llm_result.get("ambiguity", 5),
                    "mode": llm_result.get("mode", "mock"),
                }
                # WS-12 (row IC, IC-8): a live answer carries the FAST parser's
                # own numbers beside the model's; the executor reads only these.
                for _fast in ("fast_ambiguity", "fast_strategic_score"):
                    if _fast in llm_result:
                        result[_fast] = llm_result[_fast]
                # IC-V1 (row IC, IC-8): the clauses the condition guard blanked
                # without refusing — the read-back names each before the order
                # goes (`parse_preview`); nothing here reads them to act.
                if llm_result.get("blanked_clauses"):
                    result["blanked_clauses"] = [dict(b) for b in llm_result["blanked_clauses"]]
                if llm_result.get("llm_error"):
                    result["llm_error"] = True  # CR-3(c)

                # Add warning if present
                if validation_result.get("warning"):
                    result["warning"] = validation_result["warning"]

                # ════════════════════════════════════════════════════════════
                # STRATEGIC COMMAND DETECTION (Phase 5.2)
                # Check if this is a multi-turn strategic order
                # ════════════════════════════════════════════════════════════
                # Aug 30, 2026 review: this block used to be gated on `world`
                # ALONE, so it re-read the utterance no matter WHAT the action
                # chain had resolved — and stamped is_strategic on a parse the
                # chain had already ruled was not an order. The executor
                # intercepts on is_strategic + strategic_type alone, so:
                #
                #   "Davout, can you support Ney?"  ->  action=help (llm_client
                #   routes every interrogative there, PARSE-NEG "a question is
                #   not an order"), marshal bound by the CR-2 address fix,
                #   is_strategic=SUPPORT stamped here -> a REAL standing SUPPORT
                #   order created and begun.
                #
                # And because "help" is in the executor's `free_actions`, the
                # 2-AP strategic pre-gate AND the charge were both skipped:
                # measured on the 1805 boot, "march to Frankfurt" cost 4->3 AP
                # while "can you march to Frankfurt?" produced the identical
                # order for free, at 0 AP, while the reply still printed
                # "(2 AP — a standing strategic order…)".
                #
                # Two gates, both stating a rule rather than patching a symptom:
                # a pure-read/meta action is not an order, and a QUESTION is not
                # an order — the same doctrine the action chain already applies.
                _resolved_action = (command_dict.get("action") or "").lower()
                # FA slice 7: an ADMINISTRATIVE verb is not an order either.
                # Measured: `withdraw Ney's rente` parsed as revoke_pension
                # and the strategic table's bare "withdraw" then upgraded it
                # into a 2-AP MOVE_TO toward the phantom province
                # "Ney'S Rente".
                _never_strategic = (NEVER_STRATEGIC_ACTIONS)
                _is_order = (_resolved_action not in _never_strategic
                             and not is_question(command_text))
                if world is not None and _is_order:
                    marshal_name = command_dict.get("marshal")
                    # PARSE-NEG: the strategic layer reads the raw utterance
                    # too, so it needs the same negation guard the action chain
                    # got — "Ney, march to Vienna, do not attack Mack" would
                    # otherwise still trip _detect_attack_on_arrival and arrive
                    # swinging. Only the NEGATION half is applied: blanking
                    # condition clauses here would destroy the `until …` that
                    # StrategicCondition exists to parse.
                    #
                    # FA-7, the same rule for the same reason: a DEFERRED
                    # clause must not reach the strategic layer either.
                    # Measured before this line existed — and identical at the
                    # pre-slice commit, so it is not a regression but a
                    # residue the deferral guard should have closed:
                    # `Ney, attack Mack, and hold Rhineland later` created a
                    # 2 AP STANDING HOLD on the phantom province "Rhineland
                    # Later" while the action chain had correctly read
                    # `attack`. `strip_deferred_clauses` never touches
                    # `until`, so StrategicCondition's one supported condition
                    # is safe here in a way `strip_condition_clauses` is not.
                    strategic_text, _ = strip_negated_clauses(effective_text)
                    # CRT-1 (CQ-32 / CX5-L5-F1): the strategic layer is the
                    # SECOND producer that reads the raw utterance, so the
                    # third-party reason clause is blanked for it too —
                    # measured, `Ney, hold the line as they fall back` had
                    # read "fall back" as a march toward Mack here while
                    # the action chain read a HOLD.
                    strategic_text, _ = strip_reason_clauses(
                        strategic_text, foes=foe_names_for_guards(
                            game_state, text=strategic_text),   # UI6-X10
                        friends=_player_marshal_names(game_state))   # UI6-X70
                    strategic_text, _ = strip_deferred_clauses(strategic_text)
                    # CR-7-5: the clause guard's HAND-OFF. The handed-off
                    # span is blanked SAME-LENGTH for the strategic layer
                    # (so "when Ney arrives" is never read as a province)
                    # and its condition is applied in place of the
                    # sentence's own `until` read.
                    _handoff = llm_result.get("condition_handoff")
                    _condition_override = None
                    if isinstance(_handoff, dict) and _handoff.get("until_marshal_arrives"):
                        _s, _e = _handoff.get("span") or (0, 0)
                        if 0 <= _s < _e <= len(strategic_text):
                            strategic_text = (strategic_text[:_s]
                                              + " " * (_e - _s)
                                              + strategic_text[_e:])
                        _condition_override = {
                            "until_marshal_arrives": _handoff["until_marshal_arrives"],
                            "_clause": _handoff.get("clause", ""),
                        }
                    _ptrace.note("strategic", "guarded_text", effective_text, strategic_text)
                    strategic = detect_strategic_command(
                        strategic_text, marshal_name, world,
                        condition_override=_condition_override)
                    if strategic:
                        _ptrace.decide("strategic", "detected", {
                            k: strategic.get(k) for k in (
                                "strategic_type", "target", "target_type", "condition",
                                "attack_on_arrival", "arrival_target", "arrival_verb",
                                "condition_refusal")
                            if strategic.get(k) not in (None, False)})
                    # CR-7-4: a condition the engine READ and must REFUSE — an
                    # unmet referent ("until Godot arrives"), `for 0 turns`, a
                    # turn behind us — is answered at 0 AP with its cause,
                    # never minted into an order that can never complete.
                    if strategic and strategic.get("condition_refusal"):
                        _refused = {
                            "success": False,
                            "error": "That condition is not one I can hold, Sire.",
                            "raw_input": command_text,
                            "refusal": "condition",
                            "refusal_phrase": "a condition the engine cannot meet",
                            "refusal_detail": dict(strategic["condition_refusal"]),
                            "partial_marshal": marshal_name,
                            "partial_target": strategic.get("target"),
                            "dropped_sequel": dropped_sequel,
                        }
                        _refused["mode"] = self._failure_road(llm_result)
                        return _refused
                    # FA slice 7: a BARE retreat verb is a retreat. "Ney, fall
                    # back" / "Ney, withdraw" parsed as `retreat` and were then
                    # upgraded by the strategic table's bare "fall back" /
                    # "withdraw" into a MOVE_TO with a GENERIC target — which
                    # the resolver reads as the nearest ENEMY's province
                    # (measured: "Mack blocks the path at Swabia", a retreat
                    # plotted toward the guns). "fall back to X" keeps its
                    # march; "Ney, retreat" was never upgraded.
                    # SF-CMD-1 W7 / CRT-6 (Oct 3, 2026): "Ney, fall back - I
                    # don't like Swabia" — the mock read a RETREAT (no
                    # destination preposition) and the strategic table's bare
                    # "fall back" minted a MOVE_TO to the province "- I Don't
                    # Like Swabia", refused for want of a destination. When the
                    # mock has already read a bare retreat, the strategic
                    # upgrade is dropped whatever the tail says.
                    if (strategic and A_REASON_TAIL_IS_NOT_A_DESTINATION and str(llm_result.get("action") or "") == "retreat" and strategic.get("strategic_type") == "MOVE_TO" and not _names_a_destination_preposition(effective_text)):
                        strategic = None
                    if (strategic and _resolved_action == "retreat" and strategic.get("strategic_type") == "MOVE_TO" and (strategic.get("target") or "generic") == "generic"):
                        strategic = None
                    # UI6-X42: "fall back Kutuzov" / "withdraw from Mack" - a
                    # commander (or a title two share) is no destination; the
                    # strategic table read him as a PURSUE quarry ("scout for
                    # him before Ney can give chase"). The retreat stays a
                    # retreat and meets X39's refusal in the executor.
                    if strategic and strategic.get("strategic_type") in ("MOVE_TO", "PURSUE"):
                        from backend.commands.exit_predicate import retreat_destination_commander
                        if retreat_destination_commander(
                                effective_text, world, marshal_name) is not None:
                            # "fall back to Mack" read as a PURSUIT of Mack (a
                            # retreat that fights him): it is a retreat, and
                            # the executor refuses its commander-object.
                            strategic = None
                            result["command"]["action"] = "retreat"
                            _resolved_action = "retreat"
                    if (strategic and _resolved_action == "attack"
                            and _a_generic_follow_keeps_the_attack(
                                _resolved_action, strategic, command_dict.get("target"),
                                self._get_known_enemies(world))):
                        _ptrace.note("strategic", "generic_follow_kept_the_attack",
                                     "SUPPORT", command_dict.get("target"))
                        strategic = None
                    if strategic:
                        result["is_strategic"] = True
                        result["strategic_type"] = strategic["strategic_type"]
                        result["target_snapshot_location"] = strategic.get("target_snapshot_location")
                        # AO (October 17, 2026): "follow <friend>" — the
                        # SUPPORT that stands; the executor stamps the order.
                        result["standing_follow"] = bool(strategic.get("standing_follow", False))
                        # CRT-2 (SR-3b): a hold the game placed reads no name.
                        result["target_placed_by_the_game"] = bool(
                            strategic.get("target_placed_by_the_game"))
                        result["strategic_condition"] = strategic.get("condition")
                        result["attack_on_arrival"] = strategic.get("attack_on_arrival", False)
                        # CR-7-6: the arrival order's OBJECT; CR-7-4: how the
                        # conditions were read (the echo's second half).
                        result["arrival_target"] = strategic.get("arrival_target")
                        # CC-4 / D7: what the march does on arrival.
                        result["arrival_verb"] = strategic.get("arrival_verb")
                        result["condition_notes"] = list(strategic.get("condition_notes") or [])
                        # SF-V4 §6.3 item 4: the dropped arrival name, named.
                        if strategic.get("dropped_arrival_note"):
                            result["dropped_arrival_note"] = strategic["dropped_arrival_note"]
                        # Override target with canonical name from strategic parser
                        strategic_target = strategic["target"]
                        # Apply fuzzy matching to strategic target (strategic parser
                        # only does exact match — typos like "bordeuex" slip through)
                        if strategic.get("target_type") == "region":
                            # IGR-A3: the SAME nation guard as the tactical
                            # ladder. Without it this fuzzy pass reopened the
                            # whole defect on the strategic verbs — "Ney,
                            # march/advance/head/proceed/make for/travel/push/
                            # deploy/relocate/journey to Austria" all created a
                            # real MOVE_TO order to Asturias, because only the
                            # bare "move to" phrasing reaches the guarded path.
                            _strategic_nation = resolve_typed_nation(
                                strategic_target, world)
                            if _strategic_nation:
                                # Keep the NATION, but in its canonical casing —
                                # the tactical ladder above already does this,
                                # and the bare `pass` here shipped the player's
                                # own lowercase ("Ney, proceed to Bavaria to
                                # support Davout" ordered a march to "bavaria").
                                strategic_target = _strategic_nation
                            else:
                                fuzzy_result = self.fuzzy_matcher.match_with_context(
                                    strategic_target, self._get_known_regions(world))
                                # PARSE-NEG evaluation: the same typo-shape gate
                                # the tactical scan got. Ungated, this promoted
                                # any leftover noun into a province — "Ney, hold
                                # the pass" became a standing HOLD on Nassau.
                                if fuzzy_result["action"] == "exact" or (
                                        fuzzy_result["action"] == "auto_correct"
                                        and _plausible_name_typo(
                                            strategic_target,
                                            fuzzy_result.get("match") or "")):
                                    strategic_target = fuzzy_result["match"]
                        elif strategic.get("target_type") == "marshal":
                            all_marshals = self._get_player_marshals(world) + self._get_known_enemies(world)
                            fuzzy_result = self.fuzzy_matcher.match_with_context(
                                strategic_target, all_marshals)
                            # WO-2: the strategic-marshal sibling of the two
                            # arms gated above — same typo-shape gate, same
                            # reason (partial-ratio junk bound sentence words
                            # to real commanders).
                            if fuzzy_result["action"] == "exact" or (
                                    fuzzy_result["action"] == "auto_correct"
                                    and _plausible_name_typo(
                                        strategic_target,
                                        fuzzy_result.get("match") or "")):
                                strategic_target = fuzzy_result["match"]
                            # DD0-16 (S4 part 3): "pursue john massena" — the
                            # chain read Archduke John by his surname; the
                            # strategic layer re-scanned "john" and found
                            # nobody. The chain's known commander is kept.
                            _tactical_target = result["command"].get("target")
                            if (_tactical_target
                                    and strategic_target not in all_marshals
                                    and _tactical_target in all_marshals):
                                _ptrace.note("strategic", "tactical_target_kept",
                                             strategic_target, _tactical_target)
                                strategic_target = _tactical_target
                        # DD0-16 (S4 part 3, October 10, 2026): THE CHAIN'S
                        # KNOWN COMMANDER OUTRANKS A RE-SCAN. "pursue john
                        # massena" — the chain read Archduke John by his
                        # surname; the strategic layer re-scanned the composed
                        # string and minted a region "John". (The region half
                        # — "march his corps to Franconia" minting "His Corps"
                        # — is the MOVE_TO extractor's own fix, so a phantom
                        # province a lever-down arm reproduces on purpose
                        # stays reproducible.)
                        # Only a foe the TYPED line names by a form the roster
                        # knows (the surname "john"): a typo the fuzzy pass
                        # corrected ("pursue Macck") keeps its did-you-mean.
                        from backend.ai.reading import foe_named_in as _foe_named_in
                        _tactical_target = result["command"].get("target")
                        # UI6-X45: a PRONOUN object ("pursue him") after a clause
                        # whose subject is a commander stands for that commander
                        # even where his name is also a province (Brunswick) -
                        # the chain bound him; the strategic scan read "him" as
                        # a place ("Cannot find 'Him' to pursue").
                        _pronoun_object = (str(strategic_target or "").strip().lower()
                                           in ("him", "them", "her", "it"))
                        if (strategic.get("target_type") == "region"
                                and _tactical_target
                                and not self._names_a_known_region(strategic_target, world)
                                and (_pronoun_object or not self._names_a_known_region(_tactical_target, world))
                                and _tactical_target in self._get_known_enemies(world)
                                and (_foe_named_in(effective_text, self._get_known_enemies(world))
                                     == _tactical_target
                                     or (_pronoun_object and _tactical_target.lower() in effective_text.lower()))):
                            _ptrace.note("strategic", "tactical_target_kept",
                                         strategic_target, _tactical_target)
                            strategic_target = _tactical_target
                            strategic["target_type"] = "marshal"
                        _ptrace.note("strategic", "target_resolved",
                                     strategic["target"], strategic_target)
                        _ptrace.note("strategic", "target_overrides_tactical",
                                     result["command"].get("target"), strategic_target)
                        result["command"]["target"] = strategic_target
                        result["command"]["target_type"] = strategic["target_type"]
                        # CR-2: an order can never target its own executor —
                        # "support Ney" means SOMEONE supports Ney. The mock
                        # layer demotes these, but a live-LLM parse can still
                        # return marshal == target; unbinding here lets the
                        # marshal-choice clarification fire instead of the
                        # executor rejecting a self-targeted order.
                        if (strategic["target_type"] == "marshal"
                                and result["command"].get("marshal") == strategic_target):
                            if strategic.get("strategic_type") == "HOLD":
                                # T0-C (CMDFEEL-5, GR-25): "hold ney" — a HOLD
                                # whose object is the man himself is HIS hold
                                # where he stands, not an order to somebody to
                                # hold a province called "Ney" ("Which marshal
                                # shall hold Ney, Sire?").
                                _ptrace.note("strategic", "self_hold_in_place",
                                             strategic_target, None)
                                result["command"]["target"] = None
                                result["command"]["target_type"] = "generic"
                                result["command"]["target_placed_by_the_game"] = True
                                strategic["target"] = None
                                strategic["target_type"] = "generic"
                            else:
                                _ptrace.note("strategic", "self_target_unbound",
                                             result["command"].get("marshal"), None)
                                result["command"]["marshal"] = None

                # CR-2: tell the player the sequel clause was not relayed —
                # design pillar: every input gets a response, nothing is
                # silently dropped.
                # CQ-8: a second name that arrived with the live reading.
                if (_second is None and dropped_sequel is None
                        and THE_SECOND_NAME_IS_HEARD
                        and llm_result.get("second_marshals")
                        and result["command"].get("marshal")):
                    _second = _second_from_live(result["command"],
                                                llm_result["second_marshals"])
                    if _second is not None:
                        dropped_sequel = _second["order"]
                if dropped_sequel:
                    if _second is not None:
                        # The order the second man takes BESIDE an attack is
                        # his support of the first — the order the muster
                        # itself names ("order 'Soult, support Ney' and he
                        # will march"); any other order is the same order,
                        # re-addressed (the collective rule's).
                        _head = (result.get("command") or {}).get("action")
                        if (_second["kind"] == "address"
                                and _head in SECOND_NAME_SUPPORT_ACTIONS):
                            dropped_sequel = (f"{_second['second']}, support "
                                              f"{_second['first']}")
                        _note = second_name_note(_second)
                        result["dropped_sequel_kind"] = "second_name"
                        result["second_marshal"] = _second["second"]
                        result["second_marshal_lead"] = _second["first"]
                        result["second_marshal_others"] = list(_second.get("others") or [])
                        # His support of the first is tied to the first's
                        # order; any other order of his stands on its own
                        # (the relay's `independent` reading).
                        result["second_marshal_supports"] = (
                            dropped_sequel.lower().startswith(
                                f"{_second['second'].lower()}, support "))
                    else:
                        _note = sequel_note(dropped_sequel)
                    result["warning"] = (f"{result['warning']} {_note}"
                                         if result.get("warning") else _note)
                    result["dropped_sequel"] = dropped_sequel

                # ══════════════════════════════════════════════════════
                # PT-H3: stamp the court the player NAMED, from the raw
                # sentence, once — here rather than beside either drop
                # site, because the two paths drop a demonym in different
                # ways and the MOCK parser never produces one at all
                # (it omits the target deliberately, mirroring the LLM
                # rule). A stamp beside the drops covers the live path
                # only, which is exactly what the mutation sweep caught.
                #
                # The DROP itself is untouched — it is the fix for
                # "the Austrians" -> the Spanish province Asturias.
                # ══════════════════════════════════════════════════════
                # NPC-26 (Score Finish Step 7 slice 5a): the court named
                # BESIDE a province too ("ride down the Austrians at
                # Swabia") — read only by the attack's named-nation arm
                # (`combat_executor.A_NAMED_NATION_IS_ANSWERED`); the
                # targetless reader never sees a targeted order.
                _cmd_d = result.get("command")
                _named_beside_province = (
                    isinstance(_cmd_d, dict) and world is not None
                    and _cmd_d.get("target")
                    and _cmd_d.get("action") in ("attack", "charge", "bombard")
                    and world.get_region(_cmd_d.get("target")) is not None)
                if (world is not None
                        and isinstance(result.get("command"), dict)
                        and (not result["command"].get("target")
                             or _named_beside_province)
                        and result["command"].get("action")
                        not in VASSAL_FAMILY_ACTIONS):
                    _hint = demonym_to_nation(command_text, world)
                    if _hint:
                        result["command"]["target_nation_hint"] = _hint

                return result
            else:
                failure = {
                    "success": False,
                    "error": validation_result.get("error", "Unknown validation error"),
                    "suggestion": validation_result.get("suggestion"),
                    "raw_input": command_text,
                    "partial_marshal": llm_result.get("marshal"),
                    "partial_target": llm_result.get("target"),
                }
                failure["mode"] = self._failure_road(llm_result)
                # PARSE-NEG: this is not a failure to understand — the parser
                # read the sentence exactly and there is no order in it. main.py
                # answers with a specific Berthier line instead of the generic
                # recovery shrug.
                if llm_result.get("refusal"):
                    failure["refusal"] = llm_result["refusal"]
                    failure["refusal_phrase"] = llm_result.get("refusal_phrase")
                    if llm_result.get("refusal_detail"):
                        failure["refusal_detail"] = llm_result["refusal_detail"]
                # CR-7-3: a refused HEAD still names the tail it carried, so
                # the reply can say the tail is not relayed instead of losing
                # it in silence.
                if dropped_sequel:
                    failure["dropped_sequel"] = dropped_sequel
                if llm_result.get("llm_error"):
                    failure["llm_error"] = True  # CR-3(c)
                return failure
        except Exception as e:
            # Safety net - should never happen but prevents crashes
            report(e, "parser.CommandParser._parse_text: _find_player_sovereign")
            return {
                "success": False,
                "error": f"Parser error: {str(e)}",
                "raw_input": command_text
            }

    def _validate_command(self, parsed_command: Dict, game_state: Optional[Dict],
                          player_roster: Optional[List[str]] = None) -> Dict:
        """
        Validate that the parsed command makes sense.
        Now handles None marshal (for general orders).

        player_roster: live player-marshal names (CR-0); defaults to the
        legacy fallback seed when not supplied (direct/cold callers).
        """
        marshal = parsed_command.get("marshal")
        action = parsed_command.get("action")
        roster = player_roster if player_roster else self.valid_marshals

        # Meta commands (save/load) and cheat commands bypass all validation
        if action in ("meta_command", "cheat"):
            return {"valid": True, "warning": None}

        # Validation 1: Check action is valid
        if action not in self.valid_actions:
            return {
                "valid": False,
                "error": f"Unknown action: {action}",
                "suggestion": f"Valid actions: {', '.join(self.valid_actions)}"
            }

        # Validation 2: Marshal can be None for general orders - that's OK!
        # Only validate if a marshal was specified
        warning = None
        if marshal is not None and marshal not in roster:
            warning = f"Note: '{marshal}' is not a standard marshal. Standard marshals: {', '.join(roster)}"

        # Validation 3: Attack with no marshal and no target is ambiguous
        # (Let this through - executor will handle "find nearest enemy")
        # if action == "attack" and not parsed_command.get("target") and marshal is None:
        #     return {
        #         "valid": False,
        #         "error": "Attack command needs either a target or a marshal",
        #         "suggestion": "Try: 'attack Wellington' or 'Ney, attack'"
        #     }

        # All validations passed
        return {
            "valid": True,
            "warning": warning
        }

    # Bombardment keywords for auto-assign routing (checked against raw input)
    BOMBARD_KEYWORDS = ["bombard", "barrage", "shell", "cannonade"]

    def _classify_command(self, parsed_command: Dict, raw_input: str) -> str:
        """
        Classify the type of command.

        Args:
            parsed_command: The parsed command dict from LLM (AFTER fuzzy matching)
            raw_input: The original command text

        Returns:
            Command type string
        """
        action = parsed_command.get("action", "")
        target = parsed_command.get("target")
        marshal = parsed_command.get("marshal")

        # If a marshal is set (after fuzzy matching), it's a specific order
        if marshal is not None:
            return "specific"

        # No marshal specified - classify as general order based on action
        # Check raw input for bombardment keywords (routes to artillery auto-assign)
        raw_lower = raw_input.lower()
        is_bombardment = any(kw in raw_lower for kw in self.BOMBARD_KEYWORDS)

        if action == "attack":
            if is_bombardment:
                return "auto_assign_bombardment"  # "bombard Rhineland" - find nearest artillery
            elif not target:
                return "general_attack"  # "attack" alone - find nearest enemy
            else:
                return "auto_assign_attack"  # "attack Wellington" - find closest marshal to target
        elif action == "retreat":
            return "general_retreat"  # All forces retreat
        elif action == "defend":
            return "general_defensive"  # All forces defend
        elif action == "scout":
            if target:
                return "auto_assign_scout"  # "scout Rhineland" - find nearest marshal in range
            # "scout" alone with no target or marshal → fall through to specific (will error helpfully)

        # Default fallback
        return "specific"
    def get_help(self) -> str:
        """
        Return help text for players.
        """
        return f"""
COMMAND HELP:

Valid Marshals:
{chr(10).join(f'  • {m}' for m in self.valid_marshals)}

Valid Actions:
{chr(10).join(f'  • {a}' for a in self.valid_actions)}

Example Commands:
  • "Ney, attack Wellington"
  • "Marshal Davout, defend the ridge"
  • "Grouchy, scout the area"
  • "Retreat to Paris"
  • "Ney and Davout, attack"

Tips:
  • You can be casual: "attack!" works
  • Commands are case-insensitive
  • Multiple marshals: Use "and" between names
"""


# Test code
if __name__ == "__main__":
    """
    Test the command parser with various inputs.
    """
    print("=" * 60)
    print("COMMAND PARSER TEST")
    print("=" * 60)

    # Create parser in mock mode
    parser = CommandParser(use_real_llm=False)

    print("\n" + "=" * 60)
    print("TEST 1: Valid Commands")
    print("=" * 60)

    valid_commands = [
        "Ney, attack Wellington",
        "Marshal Davout, defend",
        "Grouchy, scout the area",
        "Retreat!",
    ]

    for cmd in valid_commands:
        print(f"\nCommand: '{cmd}'")
        result = parser.parse(cmd)
        if result["success"]:
            print(f"✓ SUCCESS: {result['command']}")
        else:
            print(f"✗ FAILED: {result['error']}")

    print("\n" + "=" * 60)
    print("TEST 2: Invalid Commands (Should Fail)")
    print("=" * 60)

    invalid_commands = [
        "Murat, attack Wellington",  # Invalid marshal
        "Ney, dance",  # Invalid action
        "attack",  # Attack without target
    ]

    for cmd in invalid_commands:
        print(f"\nCommand: '{cmd}'")
        result = parser.parse(cmd)
        if result["success"]:
            print(f"✓ SUCCESS: {result['command']}")
        else:
            print(f"✗ FAILED (expected): {result['error']}")
            if result.get("suggestion"):
                print(f"  Suggestion: {result['suggestion']}")

    print("\n" + "=" * 60)
    print("TEST 5: General Orders (No Marshal Specified)")
    print("=" * 60)

    general_commands = [
        ("attack", "Should find nearest enemy"),
        ("attack Wellington", "Should assign closest marshal to Wellington"),
        ("retreat", "Should retreat all forces"),
        ("defend", "Should put all forces on defensive"),
    ]

    for cmd, description in general_commands:
        print(f"\nCommand: '{cmd}'")
        print(f"Expected: {description}")
        result = parser.parse(cmd)
        if result["success"]:
            cmd_type = result["command"].get("type", "unknown")
            print(f"✓ Type: {cmd_type}")
            print(f"  Command: {result['command']}")
        else:
            print(f"✗ FAILED: {result['error']}")
    print("\n" + "=" * 60)
    print("TEST 4: Help Text")
    print("=" * 60)
    print(parser.get_help())

    print("=" * 60)
    print("ALL TESTS COMPLETE!")
    print("=" * 60)

