"""PARSE-NEG: sentence-shape guards for the deterministic fast parser.

WHY THIS MODULE EXISTS
======================
The fast parser picks an action by scanning for keywords, and its confidence
score is computed from how many identifiers it matched — never from whether
the sentence actually MEANT the keyword it found. A negated sentence contains
the *same keywords* as its affirmative, so "Ney, never attack Mack" scored
0.95 and issued the attack, while `should_use_llm` short-circuits at
`LLM_FALLBACK_CONFIDENCE_THRESHOLD = 0.7` — the LLM was never consulted, in
any mode, with or without a key (`BUG_FIXES.md` §PARSE-NEG).

The fix therefore cannot live downstream of action selection: it has to change
what text action selection *sees*. Every helper here is a pure function over
the raw utterance, so the executor stays deterministic (Golden Rule 6) and
mock mode — the shipped EA default — gets the corrected behaviour without an
API key.

THE INDEX-PRESERVING BLANK
--------------------------
Clauses are removed by overwriting their characters with SPACES rather than by
splicing the string. Every position-aware rule already in the parser (the CR-2
executor-eligibility scan, the "Marshal <Name>" capture, the unresolved-address
confidence demotion) indexes into the command text, so a length-changing edit
would silently move all of them. Blanking keeps `len(effective) == len(raw)`.

WHAT EACH GUARD DOES
--------------------
`strip_negated_clauses`  — blanks "never attack Mack", "do not attack",
    "instead of attacking", "without attacking". What survives is the order
    the player actually gave: "hold your position, do not attack" keeps
    "hold your position". When nothing survives, the caller refuses rather
    than executing the affirmative.

`strip_condition_clauses` — blanks "until Davout arrives then attack" so the
    keyword inside a subordinate clause stops outranking the main verb, and
    reports whether the clause was a REAL condition the engine cannot honour
    ("if Mack advances ...") so the caller can refuse instead of executing it
    immediately.

`mentions_stand_down` — "stop attacking" / "attack no more" mean CANCEL, not
    attack. Routing them to the existing cancel action is both correct and
    kinder than a refusal.

`is_question` — "how do I attack?" is a request for help, not an assault.

None of these guards ever *choose* an action; they only decide what text the
existing keyword chain reads, and whether the caller should refuse.
"""

import re
from typing import Iterable, List, Optional, Tuple

from backend.ai.routed_order_words import ROUTED_ORDER_WORDS

# FA slice 7 (FA-N39): ONE honorific for every ADDRESS regex in the parse
# pipeline. ADDRESS_TOKEN_RE admitted `marshal` alone while parser.py's WO-1
# copy admitted `general` too — so "General Ney, attack Mack" made every
# address guard blind: measured Sept 4, 2026, a CAPTURED Ney marched out of
# Vienna on that spelling (the prisoner refusal never saw a token) and a
# FALLEN Ney's order was refused in the wrong register. Composed into each
# regex, never copied: the census in tests/test_fa_slice7_* fails on any
# surviving `(?:marshal\s+)?` literal in address position. An import-time
# constant rather than a flip lever on purpose — the ten address regexes that
# read it are compiled at import, and the parser has no series exposure (the
# ambient harness types nothing). The two CAPTURE regexes ("Marshal X" as a
# name pull) stay marshal-only by design.
HONORIFIC = r"(?:marshal|general|gen\.|mar[eé]chal)\s+"

# ---------------------------------------------------------------------------
# Clause terminators
# ---------------------------------------------------------------------------
# A negated / conditional clause ends at sentence punctuation or at a
# contrastive connector. `and` is deliberately NOT a terminator: "don't attack
# and hold" reads as two negated verbs at least as often as one, and refusing
# an ambiguous order is the safe half of the trade.
# SF-CMD-1 (ii), the fresh census (Oct 3, 2026): a DASH ends a clause too —
# "I'd rather you didn't move — hold Rhineland" had its hold eaten by the
# negation guard, which ran the blanked clause through the dash.
_CLAUSE_END_RE = re.compile(r"[,;.!?]|\s+then\s+|\s+but\s+|\s*[—–]\s*|\s+-\s+", re.IGNORECASE)

# `until` is the ONE condition the engine actually implements (StrategicCondition
# until_marshal_arrives / until_destroyed / until_relieved), so its clause runs
# to the end of the utterance exactly as strategic_parser._strip_conditions has
# always treated it. Terminating it at `then` would re-open the headline bug:
# "hold until Davout arrives then attack" would leave "attack" standing.
_UNTIL_CLAUSE_END_RE = re.compile(r"[.!?]")


# ---------------------------------------------------------------------------
# Negation
# ---------------------------------------------------------------------------
# Markers are precise phrases, never a bare "no" — `attack_vocabulary` ships
# "no quarter" as an ATTACK idiom, and a bare "not" collides with the CR-4
# "not you, Davout" rewrite that context_carryover resolves upstream.
_NEGATION_MARKER_SRC = (
    r"never"
    r"|do(?:es)?\s*n[o']t|do(?:es)?\s+not|dont|doesnt"
    r"|did\s*n[o']t|did\s+not|didnt"
    r"|wo\s*n[o']t|will\s+not|shall\s+not|sha\s*n[o']t"
    r"|must\s*n[o']t|must\s+not"
    r"|should\s*n[o']t|should\s+not"
    r"|ca\s*n[o']t|cannot|can\s+not"
    r"|is\s*n[o']t|is\s+not|are\s*n[o']t|are\s+not"
    r"|refrain\s+from|refuse[sd]?\s+to|decline[sd]?\s+to"
    r"|rather\s+than|instead\s+of|without"
    r"|avoid(?:s|ing)?"
    r"|no\s+(?:attack|advance|assault|charge|retreat|move|movement|march"
    r"|bombardment|pursuit|offensive)\b"
    # DD0-11 (S4 part 3, October 10, 2026): "eyes only, no fighting" FOUGHT —
    # the bare "no <battle noun>" is a prohibition on the battle itself.
    r"|no\s+(?:fighting|battles?|engagements?|combat|contact|shooting|skirmish(?:ing|es)?"
    r"|bloodshed|heroics|action)\b"
    # Aug 30, 2026 review: the two most idiomatic English prohibitives carried
    # NO marker at all, because the bare-"no" arm above demands an order-NOUN
    # straight after "no" and here the noun is "circumstances"/"account".
    # Measured on the 1805 boot: "Ney, under no circumstances attack Mack"
    # marched Rhineland->Swabia and FOUGHT him at confidence 0.95 — above the
    # 0.7 gate, so the LLM was never consulted in any mode. The §PARSE-NEG
    # headline shape, recurring for the phrasings its table never sampled.
    # These are whole prepositional phrases, so they are matched in full and
    # the clause is blanked from "under"/"on"/"by"/"in" onward.
    # One arm, not six. The mutation sweep found the first draft's specific
    # phrase arms ("under no circumstances", "on no account") INERT: a general
    # `no (circumstances|account)` arm sat below them and matched the same
    # text, so deleting a specific arm changed nothing and its pin proved
    # nothing. The general form is also the correct one — the prohibitive is
    # "no <abstract noun>" whatever preposition introduces it.
    r"|no\s+(?:circumstances?|account|means|case|event|time|point)\b"
)

# ═══════════════════════════════════════════════════════════════════════════
# CRT-1 — WHAT THE SENTENCE FORBIDS IS NEVER THE ORDER (the CR-6 triage,
# September 23, 2026; `COMMAND_ROBUSTNESS_SPEC.md` §12.3 slice 1).
# ═══════════════════════════════════════════════════════════════════════════
# Four P1s on this one seam, each carrying out the OPPOSITE of what the
# player typed, silently, at confidence 0.8–0.9 — above the 0.70 gate, so no
# key in any mode corrected it. Measured on the shipped 1805 boot at
# `POST /command` before a line here changed:
#
#   `couldn't we attack Mack`       → a muster and a battle, −6,010 men  (CXR1-3)
#   `wouldn't we do better to retreat` → a GENERAL RETREAT of eight corps
#   `Nobody retreat` / `Let no one retreat` → a general retreat, −2,270 men (CQ-34)
#   `No one attack Mack`            → a battle at Swabia
#   `I would not accept` (a letter current) → "Treaty signed"           (CQ-35)
#
# The vocabulary above knew `don't`, `won't`, `can't`, `shouldn't`, `isn't`
# and `mustn't` and stopped there. The MODAL negatives (`would/could/might/
# may/ought/need/dare + not`), the PERFECT ones (`have/has/had + not`), the
# past copula (`was/were + not`), the contracted auxiliaries (`I'd not`,
# `we'll not`) and the idioms of reluctance (`'d rather not`, `had better
# not`) were all missing — so `I wouldn't accept` carried the same words as
# `accept` and matched it. `dialogue_routing.text_the_player_still_means`
# reads THIS vocabulary for every dialogue family, which is why one list
# closes CQ-35 and CXR1-3 together.
#
# THE NEGATIVE INDEFINITES are a prohibition on everybody: `nobody`, `no
# one`, `none (of you)`, `not one`, `not a man`. CX-7 (`3ccf6b69`) had put
# `nobody noone none` into `_COLLECTIVE` — "served, never refused" — so the
# army's auto-assign arm carried them out as orders to whoever was nearest.
# They are markers here and leave `_COLLECTIVE` (they stay in
# `_NEVER_AN_ADDRESS`: nobody is called Nobody). A vocative comma after one
# is consumed with it — `Nobody, retreat` is `Nobody retreat` — because
# otherwise the comma would end the clause and the order would stand.
#
# THE DELIBERATIVE OPENERS `ought we` / `have we` cannot begin an
# imperative and are not question leads (`have Ney attack Mack` is the
# causative ORDER, which is why `have` was kept out of `is_question` — and
# stays out: the ruling is "do NOT widen `is_question`'s lead", because a
# contraction as a lead would read `Davout, don't advance on our left,
# fortify` as a question and leave him unfortified). Blanked as markers,
# `ought we to attack Mack` and `have we attacked Mack` leave nothing to
# execute and refuse, which is the non-executing answer they need.
# (CRT-1: what the sentence forbids is never the order — pinned by
# `tests/test_crt1_what_the_sentence_forbids.py`.)

_CRT1_NEGATION_ARMS = (
    # the modal negatives
    r"|would\s*n[o']t|would\s+not|could\s*n[o']t|could\s+not"
    r"|might\s*n[o']t|might\s+not|may\s+not|mayn[o']t"
    r"|ought\s*n[o']t|ought\s+not(?:\s+to)?"
    r"|need\s*n[o']t|need\s+not|dare\s*n[o']t|dare\s+not"
    # the perfect, and the past copula
    r"|ha(?:ve|s|d)\s*n[o']t|ha(?:ve|s|d)\s+not"
    r"|was\s*n[o']t|was\s+not|were\s*n[o']t|were\s+not"
    # the idioms of reluctance
    r"|had\s+better\s+not|['’]d\s+better\s+not|['’]d\s+rather\s+not"
    r"|would\s+rather\s+not|would\s+sooner\s+not"
    # the contracted auxiliaries + not: I'd not, we'll not, we're not, it's
    # not, we've not. `'d not` closes the one CQ-35 case the row itself
    # wrote off as FA-N2's bare-`not` limit — it is a contraction, not a
    # bare `not`.
    r"|['’](?:d|ll|re|ve|s)\s+not"
    # the deliberative openers no imperative can begin with
    r"|ought\s+(?:we|i)\b|have\s+(?:we|i)\b"
    # the negative indefinites — a prohibition on everybody
    r"|no\s*-?\s*(?:body|one)\b|noone\b|none\b"
    r"|not\s+(?:one|a\s+(?:single\s+)?(?:man|soul|corps|marshal|general"
    r"|regiment|division|battalion|unit)|a\s+single\s+one)\b"
    r"|no\s+(?:man|men|marshals?|generals?|corps|soldiers?|officers?"
    r"|regiments?|divisions?|battalions?|units?|army|armies|troops|forces?)\b"
)

_NEGATION_MARKER_RE = re.compile(
    r"\b(?:" + _NEGATION_MARKER_SRC + _CRT1_NEGATION_ARMS + r")\b",
    re.IGNORECASE,
)
_NEGATION_MARKER_RE_LEGACY = re.compile(
    r"\b(?:" + _NEGATION_MARKER_SRC + r")\b",
    re.IGNORECASE,
)
# The SUBJECT markers: a negative indefinite is the subject of its clause,
# so a vocative comma right after it belongs to the clause too.
_SUBJECT_NEGATION_RE = re.compile(
    r"^(?:no\s*-?\s*(?:body|one)|noone|none"
    r"|not\s+(?:one|a\s+(?:single\s+)?(?:man|soul|corps|marshal|general"
    r"|regiment|division|battalion|unit)|a\s+single\s+one)"
    r"|no\s+(?:man|men|marshals?|generals?|corps|soldiers?|officers?"
    r"|regiments?|divisions?|battalions?|units?|army|armies|troops|forces?))$",
    re.IGNORECASE,
)
_VOCATIVE_COMMA_RE = re.compile(r"\s*,\s*")


def _negation_re() -> "re.Pattern":
    """The ONE negation vocabulary (CRT-1's widened one)."""
    return (_NEGATION_MARKER_RE)


# ---------------------------------------------------------------------------
# The end-turn vocabulary (FA-6 / FA-N22)
# ---------------------------------------------------------------------------
# The mock chain read end_turn from a bare SUBSTRING test over these three
# words, sitting ABOVE every order verb — so a sentence that merely mentioned
# one became the end-turn command itself. Measured on the shipped 1805 boot:
# `what happens next turn` advanced the turn and ran the enemy phase, and so
# did `we will decide next turn` and `Ney, hold here and attack next turn`,
# while `what should we do next turn?` held it. A non-command advanced the
# turn irreversibly, and inconsistently — a question mark saved you and the
# same sentence without one did not.
#
# The vocabulary is UNCHANGED and lives here so the backend and the client's
# `_is_end_turn_phrasing` cannot drift; what changed is that it must be the
# WHOLE command. `end the turn` is deliberately still not a phrasing — it
# shrugs today, and adding it would be a widening rather than this fix.
# SF-CMD-1 W3 (Oct 3, 2026): "end the turn" — the blind census's own
# headline shrug — joins the vocabulary with its siblings, in BOTH gates
# (main.gd's `_is_end_turn_phrasing` mirrors this tuple word for word; the
# parity pin in test_fa_slice1 evaluates both). A leading filler word
# ("just end the turn", "now end turn") is stripped by `is_bare_end_turn`
# and by the client the same way. The FA-6 rule is unchanged: it must still
# be the WHOLE command.
END_TURN_PHRASINGS = ("end turn", "end_turn", "next turn", "end the turn",
                      "end my turn", "end this turn", "finish the turn",
                      "pass the turn", "end of turn")
END_TURN_LEADING_FILLER = ("just", "now", "then", "so", "and", "please",
                           "ok", "okay", "right")

# FA slice 7: the chief of staff (or the sovereign's own title) addressed
# before a desk verb — "Berthier, status", "Sire, help". FA-R4 (slice 14)
# moved it DOWN here from `llm_client`, because the end-turn gate needs the
# same vocabulary and `llm_client` imports this module rather than the other
# way round. It is the whole desk-address vocabulary, in one place, for the
# backend and — mirrored, with a parity pin — for the client.
#
# CX-R1: the addressees are named once, because the executor's addressee
# rule needs them as NAMES too — the desk is somebody the game knows, so an
# order of state addressed to Berthier is bound, not an unknown officer.
DESK_ADDRESSEES = ("berthier", "sire")
DESK_ADDRESS_RE = re.compile(
    r"^\s*(?:" + "|".join(DESK_ADDRESSEES) + r")\s*[,:]\s*", re.IGNORECASE)


def strip_desk_address(text: str) -> str:
    """`"Berthier, end turn"` -> `"end turn"`. Idempotent on an unaddressed
    line, and it removes at most ONE address so `"Berthier, Ney, attack"`
    still reads as an order to Ney rather than to the desk."""
    return DESK_ADDRESS_RE.sub("", text or "", count=1)


def is_bare_end_turn(text: str) -> bool:
    """True only when the command IS an end-turn phrasing and nothing else.

    Trailing punctuation is allowed, and so is an address to the DESK —
    anything else (an order verb, a question) is not an end-turn command and
    falls through to the keyword chain, where the deferral guard and the
    ordinary verbs decide.

    FA-R4 (slice 14). Slice 7 taught the two exact-match desk routes to read
    past "Berthier," and deliberately did NOT teach this one, because the
    client's lapse-confirm gate mirrors this vocabulary word for word and
    widening only the backend would advance the turn behind the confirm that
    warns about unanswered envoys — the UX23 soft-lock class. Both gates are
    widened together here, so measured on the shipped board:

        "Berthier, status"      worked        "Berthier, end turn"   SHRUGGED
        "Berthier, help"        worked        "Sire, end turn"       SHRUGGED
                                              "Berthier, next turn"  SHRUGGED
                                              "Berthier: end turn"   SHRUGGED

    The last two are wider than the row filed, and fall out of the same rule.
    The PHRASING vocabulary itself is untouched: `end the turn` still shrugs,
    and adding it would be a widening rather than this fix.
    """
    stripped = (text or "").strip().lower().rstrip(".!? \t")
    stripped = strip_desk_address(stripped).strip().rstrip(".!? \t")
    stripped = stripped.strip()
    # SF-CMD-1 W3: one leading filler word ("just end the turn") — mirrored
    # in main.gd. A trailing word is NOT stripped: "end turn now" stays
    # outside the vocabulary (FA-6's whole-command rule, pinned).
    for filler in END_TURN_LEADING_FILLER:
        if stripped.startswith(filler + " "):
            stripped = stripped[len(filler):].strip(" ,")
            break
    return stripped in END_TURN_PHRASINGS


def negation_marker_spans(text: str) -> List[Tuple[int, int]]:
    """Where the negation markers are, as ``(start, end)`` character spans.

    FA-N2: `dialogue_routing` needs to know not merely THAT a line was
    negated but WHERE, so it can tell an answer that contains a negation
    ("Proceed Without Allies", "never mind") from a negation OF an answer
    ("never proceed without allies"). Exposing the spans keeps that one
    rule in one place; the alternative was a second copy of the marker
    vocabulary in the router, which is the drift this codebase keeps
    finding and re-fixing.

    Returns spans in left-to-right order over the ORIGINAL string, so
    callers may index into the text they passed in.
    """
    if not text:
        return []
    return [(m.start(), m.end()) for m in _negation_re().finditer(text)]


def strip_negated_clauses(text: str) -> Tuple[str, bool]:
    """Blank every negated clause, preserving character positions.

    Returns ``(effective_text, negation_applied)``.

    "Ney, hold your position, do not attack" -> "Ney, hold your position,     "
    "Ney, never attack Mack"                 -> "Ney,                        "

    The second shape leaves nothing to execute, which is the point: the caller
    refuses instead of issuing the very order the player forbade.
    """
    if not text:
        return text, False
    chars = list(text)
    applied = False
    pos = 0
    negation = _negation_re()
    while pos < len(text):
        marker = negation.search(text, pos)
        if not marker:
            break
        scan_from = marker.end()
        # CRT-1: a negative indefinite is its clause's SUBJECT, so the
        # vocative comma a player types after it ("Nobody, retreat") is
        # part of the same clause — read past it, or the comma ends the
        # clause at the marker and the retreat stands.
        if (_SUBJECT_NEGATION_RE.match(marker.group(0))):
            comma = _VOCATIVE_COMMA_RE.match(text, scan_from)
            if comma and comma.end() > scan_from and "," in comma.group(0):
                scan_from = comma.end()
        end_match = _CLAUSE_END_RE.search(text, scan_from)
        clause_end = end_match.start() if end_match else len(text)
        for i in range(marker.start(), clause_end):
            chars[i] = " "
        applied = True
        pos = max(clause_end, marker.end())
    return ("".join(chars), applied) if applied else (text, False)


# ---------------------------------------------------------------------------
# Deferral (FA-7)
# ---------------------------------------------------------------------------
# The guards above knew every way to say "not that" and no way at all to say
# "not YET" — so "Ney, delay the attack" scored `attack` at 0.95, above the
# 0.7 escalation gate, and fought a real battle on the turn it was typed.
# Measured on the shipped 1805 boot: Ney marched Rhineland -> Swabia and lost
# 1,172 men to a battle the player had explicitly postponed. `postpone`,
# `defer`, `put off`, `attack Mack later`, `attack Mack tomorrow` and
# `attack Mack for now` all did the same; the row filed five phrasings and
# nine reproduce.
#
# Two shapes, because English defers in two directions.
_DEFERRAL_VERB_RE = re.compile(
    r"\b(?:"
    r"delay(?:s|ed|ing)?"
    r"|postpone[sd]?|postponing"
    r"|defer(?:s|red|ring)?"
    r"|put\s+(?:it\s+|that\s+|them\s+)?off"
    # `hold off ON <doing something>` postpones it. Bare `hold off <foe>`
    # is the opposite — an order to REPEL him, now. Measured: without the
    # `on`, `Davout, hold off the Austrians` and `Davout, hold off Mack`
    # were refused as deferrals, and so was `Ney, hold back from Swabia`,
    # which orders him to stay clear of it THIS turn. The `on` is what
    # makes it a deferral, so the `on` is required.
    r"|hold\s+off\s+on"
    r")\b",
    re.IGNORECASE,
)
# An adverb of time defers the CLAUSE it sits in, from either end — "attack
# Mack later" and "next turn Ney attacks Mack" are the same instruction.
# NOT `for now`. FA-7's own fix_shape lists it, and it is the opposite of a
# deferral: "for now" means AT PRESENT — do it, provisionally, this turn.
# Measured with it in the list: `Ney, hold your position for now`,
# `Ney, fortify for now`, `Soult, defend Alsace for now` and
# `Murat, scout Swabia for now` were all refused, and answered with copy
# insisting Berthier keeps "no drawer for tomorrow's orders" — telling the
# player their order was about tomorrow when it was about today.
_DEFERRAL_ADVERB_RE = re.compile(
    r"\b(?:later|next\s+turn|tomorrow|next\s+time"
    r"|another\s+time|some\s+other\s+time|in\s+due\s+course|in\s+a\s+while)\b",
    re.IGNORECASE,
)
# Clause boundaries for the deferral scope. `and` counts here even though
# `_CLAUSE_END_RE` deliberately excludes it: "hold here and attack next turn"
# defers only the attack, and the hold is a real order for THIS turn. That is
# the same scoping rule negation already uses — "hold your position, do not
# attack" keeps the hold.
_DEFERRAL_CLAUSE_BOUNDARY_RE = re.compile(
    r"[,;.!?]|\s+then\s+|\s+but\s+|\s+and\s+", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z']")


def strip_deferred_clauses(text: str) -> Tuple[str, bool]:
    """Blank a DEFERRED order, preserving character positions.

    Returns ``(effective_text, deferred)``.

    "Ney, delay the attack"            -> "Ney,                 "
    "Ney, attack Mack later"           -> "Ney,                  "
    "Ney, hold here and attack next turn" -> "Ney, hold here     …"

    The third shape is the point: a deferral scopes to its own clause, so a
    co-ordinate order for THIS turn survives. When nothing survives, the
    caller refuses — which is the honest answer, because the engine holds no
    order until a later turn and inventing one would hand out free actions.

    **The bare end-turn synonyms are not deferrals** (FA-N23). `next turn`
    typed alone IS the command; the adverb arm therefore fires only when the
    clause carries a word BEFORE the adverb. Without that guard this guard
    runs ~350 lines above the end_turn keyword and would refuse the most
    common command in the game.
    """
    if not text:
        return text, False
    chars = list(text)
    applied = False

    pos = 0
    while pos < len(text):
        marker = _DEFERRAL_VERB_RE.search(text, pos)
        if not marker:
            break
        # The DEFERRAL boundary, not the negation one: `and` ends a deferred
        # clause here. Negation excludes it on purpose ("don't attack and
        # hold" reads as two negated verbs at least as often as one), but a
        # deferral is not ambiguous that way, and the adverb arm below has
        # scoped on `and` since it was written. Measured with the negation
        # boundary: `Ney, delay the attack and move to Swabia` blanked the
        # MOVE as well and refused the whole sentence — the two arms of one
        # function disagreeing about their own documented rule.
        end_match = _DEFERRAL_CLAUSE_BOUNDARY_RE.search(text, marker.end())
        clause_end = end_match.start() if end_match else len(text)
        for i in range(marker.start(), clause_end):
            chars[i] = " "
        applied = True
        pos = max(clause_end, marker.end())

    for adverb in _DEFERRAL_ADVERB_RE.finditer(text):
        start = 0
        for boundary in _DEFERRAL_CLAUSE_BOUNDARY_RE.finditer(
                text, 0, adverb.start()):
            # A WORD connector belongs to the clause it introduces and must be
            # blanked with it; a punctuation separator does not and must be
            # kept. Measured: blanking after the connector left a dangling
            # "and", and the strategic target extractor read "Ney, hold here
            # and" as the province HERE AND — the phantom-province shape this
            # guard exists to prevent, re-created by the guard itself.
            start = (boundary.start()
                     if _WORD_RE.search(boundary.group(0))
                     else boundary.end())
        end_match = _DEFERRAL_CLAUSE_BOUNDARY_RE.search(text, adverb.end())
        end = end_match.start() if end_match else len(text)
        # FA-N23. A clause that is NOTHING but the adverb, and is the whole
        # command, is not a deferral — it IS the order: bare `next turn` is
        # an end-turn synonym, and this guard runs some 350 lines above the
        # arm that reads it, so a refusal here would pre-empt the most
        # common command in the game.
        outside = text[start:adverb.start()] + text[adverb.end():end]
        if not _WORD_RE.search(outside):
            continue
        for i in range(start, end):
            chars[i] = " "
        applied = True

    return ("".join(chars) if applied else text), applied


def address_governs_only_deferred_text(original: str, guarded: str,
                                       address_end: int) -> bool:
    """True when the leading addressee's OWN clause was the deferred one.

    ⛔ THE REGRESSION THIS EXISTS TO CLOSE, and it is FA-7's own headline
    defect re-created by FA-7's own fix. Measured on the shipped 1805 boot:

        "Ney, hold your position for now, Davout attack Mack"
            -> "Ney,                           , Davout attack Mack"

    `has_executable_residue` sees `attack`, so no refusal fires — and the
    leading address token is still `Ney,`, so the surviving verb, which
    names its OWN marshal, is re-addressed to HIM. NEY marched into Swabia
    and lost 1,164 men on a sentence that ordered him to STAND STILL. One
    command, no confirm modal, irreversible. Reachable with `later`,
    `tomorrow` and `delay` too, so it is not an artefact of one adverb.

    That is the same shape as the P1 the PRECEDING slice shipped — blanked
    text handed to a consumer that reads what is left as the player's
    intent — one word further along the sentence.

    The answer is not to refuse: the player gave two orders and only one is
    deferred, so Davout's attack is real and should stand. The address is
    what must go, because it governed the clause that was blanked.
    """
    if not original or address_end <= 0 or address_end > len(guarded):
        return False
    end_match = _DEFERRAL_CLAUSE_BOUNDARY_RE.search(original, address_end)
    clause_end = end_match.start() if end_match else len(original)
    if clause_end <= address_end:
        return False
    # The addressee's own clause is gone, and something else survived.
    return (not guarded[address_end:clause_end].strip()
            and bool(original[address_end:clause_end].strip())
            and bool(guarded[clause_end:].strip()))


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------
# REFUSING markers introduce a condition the engine has no way to hold open —
# executing the order NOW is the defect ("if Mack advances fall back to Alsace"
# marched immediately at confidence 0.95).
_REFUSING_CONDITION_WORDS = (
    "as soon as", "in case", "provided that", "provided",
    "if", "unless", "when", "once", "after",
)
# BLANK-ONLY markers keep their historical behaviour: the main clause's order
# stands, and only the subordinate clause is kept out of action selection.
# `until` is engine-supported; `while`/`before` describe an order that is
# correct to issue right now.
_BLANK_ONLY_CONDITION_WORDS = ("until", "while", "before")

# Longest-first so "as soon as" is not shadowed by a shorter alternative, and
# multi-word markers tolerate any run of whitespace.
_CONDITION_MARKER_RE = re.compile(
    r"\b(?:" + "|".join(
        w.replace(" ", r"\s+")
        for w in sorted(_REFUSING_CONDITION_WORDS + _BLANK_ONLY_CONDITION_WORDS,
                        key=len, reverse=True)
    ) + r")\b",
    re.IGNORECASE,
)
# "go after Blucher" is the PURSUE idiom, not a temporal condition.
_PURSUE_AFTER_RE = re.compile(r"\b(?:go(?:es|ing)?|went|came|come|run|ran|chase[sd]?)\s+$",
                              re.IGNORECASE)
# "once more" / "once again" mean "repeat", not "at the moment when".
_ONCE_ADVERB_RE = re.compile(r"^\s*(?:more|again)\b", re.IGNORECASE)
# CQ-37 (Score Mandate Chunk 3 reserve, September 26, 2026): "at once" is the
# adverb — immediately — never the conditional "once <X>". Measured: `recruit
# infantry at once in Lorrain` was refused as a contingency ("I have no way to
# hold a dispatch until 'once in Lorrain' comes to pass"); a trailing "at once"
# passed only because nothing followed it. The exemption reads the PRECEDING
# word (the `_PURSUE_AFTER_RE` idiom). The rule: "at once" is never a
# condition.
# SF-V9 (Score Finish Step 7 slice 5b): a trailing "in case …" is a
# precaution, never a contingency (see the classifier). False restores the
# refusal ("that is a contingency, not an order").
AN_IN_CASE_IS_A_PRECAUTION = True
_AT_ONCE_RE = re.compile(r"\bat\s+$", re.IGNORECASE)
# A `should` that is not clause-initial is a plain modal in an order the player
# is giving ("Ney, you should attack Mack"), never a conditional inversion
# ("Ney, should Mack advance, fortify"). A first- or second-person subject is
# excluded too: "Talleyrand, should we declare war on Prussia?" is the player
# asking for counsel — it has always routed to the advisory desk and must keep
# doing so — while a THIRD party as the subject is the real inversion.
_SHOULD_INVERSION_RE = re.compile(
    r"(?:^|[,;.!?]\s*)should\s+(?!(?:i|we|you|us|me)\b)\w+\s+\w+",
    re.IGNORECASE)
# CR-7-5 (CQ-7): the TRAILING inversion. `attack Mack should the enemy advance`
# fought, because the arm above is clause-initial only. Mid-sentence, a
# `should` followed by a DETERMINER ("should the enemy…", "should his corps…")
# or by a marshal's name (the roster the chain hands in) is the inversion;
# followed by a verb ("you should attack") it is the plain modal and stays.
_SHOULD_TRAILING_DETERMINER_RE = re.compile(
    r"\sshould\s+(?:the|a|an|any|our|their|his|her|its|this|that|these|those|no"
    r"|enemy|hostile)\s+\w+",
    re.IGNORECASE)

# CR-7-5 — THE THIRD VERDICT. A REFUSING marker whose clause is exactly
# `<friendly marshal> arrives` (with or without the honorific, with or without
# a leading comma) is HANDED OFF to the strategic layer as the engine's one
# implemented condition, `until_marshal_arrives`, instead of refused. It is a
# CLOSED grammar over a CLOSED roster and fails closed: any other clause on
# the same marker takes the ordinary REFUSE road, `_REFUSING_CONDITION_WORDS`
# is not widened, and the two-word floor is untouched. The residue must be a
# HOLD — the chain checks that, because "when Davout arrives, attack" must
# stay refused (PARSE-NEG's own pinned row).
_HANDOFF_MARKERS = frozenset({"when", "if", "once", "as soon as"})
_HANDOFF_ARRIVAL_RE = re.compile(
    r"^\s*(?:" + HONORIFIC + r")?(?P<name>[A-Za-z][A-Za-z'’-]*)\s+arrives?\s*$",
    re.IGNORECASE)
_COMMA_RE = re.compile(r",")
# A LEADING clause: nothing before the marker but whitespace and, at most,
# the addressee ("Davout, until Ney arrives, hold Lorraine").
_LEADING_ADDRESS_RE = re.compile(
    r"\s*(?:(?:" + HONORIFIC + r")?[A-Za-z][A-Za-z'’-]*\s*,\s*)?", re.IGNORECASE)
# The comma leak (CQ-7's third member): `attack if, Bavaria is threatened`
# measured the clause as the word "if" alone, below the floor, and the noun
# after the comma was read as the province to attack. Punctuation immediately
# after a marker is skipped before the clause is measured.
_MARKER_PUNCT_RE = re.compile(r"\s*[,;:]\s*")


def _clause_word_count(text: str, start: int, end: int) -> int:
    return len(re.findall(r"[A-Za-z']+", text[start:end]))


def condition_marker_spans(text: str) -> List[Tuple[int, int]]:
    """Where the condition markers are, as ``(start, end)`` spans over the
    ORIGINAL string — the `negation_marker_spans` idiom, exposed so the
    condition grammar (`condition_grammar.unread_condition_clauses`) reads
    the ONE marker vocabulary instead of copying it."""
    if not text:
        return []
    out: List[Tuple[int, int]] = []
    pos = 0
    while pos < len(text):
        marker = _CONDITION_MARKER_RE.search(text, pos)
        if not marker:
            break
        collapsed = re.sub(r"\s+", " ", marker.group(0).lower())
        pos = marker.end()
        if collapsed == "after" and _PURSUE_AFTER_RE.search(text[:marker.start()]):
            continue
        if collapsed == "once" and _ONCE_ADVERB_RE.match(text[marker.end():]):
            continue
        if (collapsed == "once" and _AT_ONCE_RE.search(text[:marker.start()])):
            continue
        out.append((marker.start(), marker.end()))
    return out


class ConditionGuardVerdict:
    """What `strip_condition_clauses_with_handoff` decided, in full.

    IC-V1 (row IC, IC-8): ``blanked`` lists every clause the guard blanked
    WITHOUT refusing or handing off — ``{"clause", "marker", "kind"}``, kind
    one of ``one_word`` (an elliptical clause under the two-word floor: "if
    outnumbered", "unless attacked"), ``blank_only`` (`until` / `while` /
    `before`) or ``precaution`` (a trailing "in case …"). The floor itself is
    untouched: the order still stands without the clause — but the clause is no
    longer dropped unseen; the read-back names it before anything is sent."""
    __slots__ = ("text", "refuse", "handoff", "refusing_clause", "blanked")

    def __init__(self, text: str, refuse: bool, handoff: Optional[dict],
                 refusing_clause: Optional[str], blanked: Optional[list] = None):
        self.text = text
        self.refuse = refuse
        self.handoff = handoff
        self.refusing_clause = refusing_clause
        self.blanked = list(blanked or [])

    def __iter__(self):
        yield self.text
        yield self.refuse
        yield self.handoff


def strip_condition_clauses_with_handoff(
        text: str, friendly_names: Iterable[str] = (),
        roster_names: Iterable[str] = ()) -> ConditionGuardVerdict:
    """Blank subordinate condition clauses, preserving character positions,
    and decide among THREE verdicts per clause:

    * REFUSE   — a real (two-word) clause on a REFUSING marker the engine
                 cannot hold ("if Mack advances …").
    * BLANK    — `until` / `while` / `before`, or an elliptical adverbial.
    * HAND-OFF — CR-7-5: `when|if|once|as soon as <friendly marshal> arrives`,
                 returned as ``handoff = {"until_marshal_arrives": Name,
                 "span": (start, end), "clause": "…"}`` for the strategic
                 layer to apply as the engine's own `until` condition. At most
                 one per sentence; any second condition marker refuses.

    ``friendly_names`` is the roster the hand-off may name (the player's own
    marshals); an empty roster means no hand-off is possible and the
    function is the pre-CR-7-5 guard plus the comma-leak and trailing-
    `should` fixes. ``roster_names`` (every marshal on the board) feeds the
    trailing-`should` inversion arm.
    """
    if not text:
        return ConditionGuardVerdict(text, False, None, None)
    friendly = {n.lower(): n for n in friendly_names if n}
    roster = sorted({n for n in roster_names if n}, key=len, reverse=True)
    chars = list(text)
    refuse = False
    applied = False
    handoff: Optional[dict] = None
    refusing_clause: Optional[str] = None
    blanked: List[dict] = []
    marker_count = 0
    pos = 0
    while pos < len(text):
        marker = _CONDITION_MARKER_RE.search(text, pos)
        if not marker:
            break
        word = marker.group(0).lower()
        collapsed = re.sub(r"\s+", " ", word)
        pos = marker.end()

        if collapsed == "after" and _PURSUE_AFTER_RE.search(text[:marker.start()]):
            continue
        if collapsed == "once" and _ONCE_ADVERB_RE.match(text[marker.end():]):
            continue
        if (collapsed == "once" and _AT_ONCE_RE.search(text[:marker.start()])):
            continue
        marker_count += 1

        # CR-7-5: skip punctuation glued to the marker before measuring.
        clause_start = marker.end()
        punct = _MARKER_PUNCT_RE.match(text, clause_start)
        if punct and punct.end() > clause_start:
            clause_start = punct.end()

        if collapsed == "until":
            end_match = _UNTIL_CLAUSE_END_RE.search(text, clause_start)
        else:
            end_match = _CLAUSE_END_RE.search(text, clause_start)
        clause_end = end_match.start() if end_match else len(text)

        # CR-7-5: a LEADING `until <friendly marshal> arrives,` — the one
        # `until` shape the engine's own read could never reach, because the
        # clause runs to the sentence end and took the order with it
        # ("until Ney arrives, hold Lorraine" was refused as unparseable).
        # Handed off exactly like `when …`: the clause ends at its comma,
        # names one of our own, is the sole condition, and the chain still
        # demands a HOLD residue (fails closed on "until Ney arrives, attack").
        if (collapsed == "until" and friendly and handoff is None
                and marker_count == 1
                and _LEADING_ADDRESS_RE.fullmatch(text[:marker.start()] or "")):
            comma = _COMMA_RE.search(text, clause_start)
            if comma:
                arrival = _HANDOFF_ARRIVAL_RE.match(text[clause_start:comma.start()])
                canonical = (friendly.get(arrival.group("name").lower())
                             if arrival else None)
                if canonical:
                    clause_end = comma.start()
                    handoff = {
                        "until_marshal_arrives": canonical,
                        "span": (marker.start(), clause_end),
                        "clause": text[marker.start():clause_end].strip(),
                    }

        # SF-V9 (Score Finish Step 7 slice 5b): a TRAILING "in case …" is a
        # precaution — "Get a fort built at Milan in case the Archduke comes
        # down out of Tyrol" builds the fort NOW — so its clause is blanked
        # like `while` and the order stands. A LEADING one ("In case Mack
        # comes, fall back") is the contingency and keeps the refusal.
        precaution = (collapsed == "in case" and AN_IN_CASE_IS_A_PRECAUTION
                      and not _LEADING_ADDRESS_RE.fullmatch(text[:marker.start()] or ""))
        if collapsed in _REFUSING_CONDITION_WORDS and not precaution:
            arrival = (_HANDOFF_ARRIVAL_RE.match(text[clause_start:clause_end])
                       if collapsed in _HANDOFF_MARKERS and friendly else None)
            canonical = (friendly.get(arrival.group("name").lower())
                         if arrival else None)
            if canonical and handoff is None and marker_count == 1:
                handoff = {
                    "until_marshal_arrives": canonical,
                    "span": (marker.start(), clause_end),
                    "clause": text[marker.start():clause_end].strip(),
                }
            elif _clause_word_count(text, clause_start, clause_end) >= 2:
                refuse = True
                if refusing_clause is None:
                    refusing_clause = text[marker.start():clause_end].strip()
            elif _clause_word_count(text, clause_start, clause_end) >= 1:
                # IC-V1: under the floor — blanked, the order stands — and SAID
                blanked.append({"clause": text[marker.start():clause_end].strip(),
                                "marker": collapsed, "kind": "one_word",
                                "span": (marker.start(), clause_end)})
        elif _clause_word_count(text, clause_start, clause_end) >= 1 and not (
                handoff is not None and handoff.get("span") == (marker.start(), clause_end)):
            blanked.append({"clause": text[marker.start():clause_end].strip(),
                            "marker": collapsed,
                            "kind": "precaution" if precaution else "blank_only",
                            "span": (marker.start(), clause_end)})

        for i in range(marker.start(), clause_end):
            chars[i] = " "
        applied = True
        pos = max(clause_end, marker.end())

    # A hand-off is only ever the SOLE condition in the sentence.
    if handoff is not None and marker_count > 1:
        refuse = True
        if refusing_clause is None:
            refusing_clause = handoff["clause"]
        handoff = None
    if handoff is not None:
        # (the handed-off clause is TAKEN: it is no blanked one)
        blanked = [b for b in blanked if b["span"] != tuple(handoff.get("span") or ())]

    inversion = _SHOULD_INVERSION_RE.search(text)
    if not inversion:
        inversion = _SHOULD_TRAILING_DETERMINER_RE.search(text)
    if not inversion and roster:
        roster_re = re.compile(
            r"\sshould\s+(?:" + HONORIFIC + r")?(?:"
            + "|".join(re.escape(n) for n in roster) + r")\s+\w+",
            re.IGNORECASE)
        inversion = roster_re.search(text)
    if inversion:
        refuse = True
        end_match = _CLAUSE_END_RE.search(text, inversion.end())
        clause_end = end_match.start() if end_match else len(text)
        start = inversion.start()
        while start < len(text) and text[start] in ",;.!? ":
            start += 1
        if refusing_clause is None:
            refusing_clause = text[start:clause_end].strip()
        for i in range(start, clause_end):
            chars[i] = " "
        applied = True
        handoff = None

    return ConditionGuardVerdict(
        ("".join(chars) if applied else text), refuse, handoff, refusing_clause,
        [] if refuse else blanked)


def strip_condition_clauses(text: str) -> Tuple[str, bool]:
    """Blank subordinate condition clauses, preserving character positions.

    Returns ``(effective_text, refuse)``.

    ``refuse`` is True when the utterance carries a condition the engine cannot
    honour AND that condition is a real clause — at least two words. The
    two-word floor is what keeps an elliptical adverbial ("when ready then
    retreat", pinned in the golden corpus) executing as it always has, while
    "when Davout arrives, attack" stops attacking on the turn it is typed.

    CR-7-5: the two-tuple face of `strip_condition_clauses_with_handoff`
    with NO roster — so no hand-off can fire through it, and every caller
    that never learned the third verdict keeps the two it knows.
    """
    verdict = strip_condition_clauses_with_handoff(text)
    return verdict.text, verdict.refuse


# ---------------------------------------------------------------------------
# CRT-1 — THE REASON IS NOT THE ORDER (CQ-32, P1 · CX5-L5-F1, P2)
# ---------------------------------------------------------------------------
# A player who explains an order gives the enemy's verb as well as his own,
# and the mock chain's attack branch is a bare `"attack" in command_lower`.
# Measured on the shipped 1805 boot at `POST /command`, every one of
#
#   `Ney, retreat as they attack`
#   `Ney, pull back, they are attacking`
#   `Ney, retreat, Mack is attacking`
#   `Ney, retreat because they are attacking`
#   `Ney, retreat, they will attack us`
#   `Ney, retreat, the Austrians are storming the bridge`
#
# FOUGHT AT SWABIA — four corps marched onto Mack, a battle report, the
# Butcher's Bill — under "Your words named no foe our maps know, Sire — Ney
# marches on Mack at Swabia, the nearest in sight". The control `Ney,
# retreat` retreats to Lorraine at 0 actions. The same mechanism the other
# way round (CX5-L5-F1): `Ney, cover the retreat as they fall back`, `Ney,
# hold the line as they fall back` and `Ney, fortify as they pull back` all
# RETREATED, the third party's `fall back` read as the marshal's.
#
# This guard is SUBTRACTIVE (the PARSE-NEG shape): it blanks a THIRD-PARTY
# reason clause with spaces, never splices, and never picks an action. A
# reason clause is a subordinator (`as`, `because`, `since`, `now that`,
# `seeing that`) or a bare comma, then a third party — `they`, `he`, `she`,
# `the enemy` / `the Austrians` / any `the <demonym>`, or a foe on the
# roster handed in — then a predicate: an auxiliary and a verb (`is
# attacking`, `will attack`, `has broken through`) or a hostile verb in the
# third person (`attacks`, `falls back`). Wh-words and the condition
# words can never be its subject, so `if they attack, retreat` keeps the
# condition guard's refusal and `when Davout arrives` keeps CR-7's hand-off
# — the guard is sited AFTER both (the agent's first draft, sited before
# them, cost five corpus rows). Friendly names are never a subject: `as
# Davout arrives` is a TIMING clause and belongs to CR-7, not here. `it`
# is deliberately absent — `Ney, it is time to attack Mack` is an order.
#
# What survives is the player's own verb, exactly as PARSE-NEG leaves the
# order standing when only the negation is removed. `Ney, attack Mack as he
# retreats` still fights, `Lannes, pursue the retreating enemy` (no clause)
# still pursues, and a sentence that was ONLY a reason — `as they attack` —
# leaves nothing and is refused with its clause quoted, not shrugged at.
# The rule: the reason is not the order.

# UI6-X30 sweep: "so" / "for" / "given" / "considering" / "seeing" / "now" lead a
# reason as "as" does ("Ney, retreat for Mack is attacking" FOUGHT).
_REASON_SUBORDINATOR = (r"(?:as|because|since|so|for|now(?:\s+that)?|seeing(?:\s+(?:that|as))?"
                        r"|given(?:\s+that)?|considering(?:\s+that)?)")
_REASON_PRONOUN = r"(?:they|he|she)"
# A hostile party named by class. The demonym arm is morphological
# (`Austrians`, `Bavarians`, `Prussians`, `British`, `Portuguese`) so the
# list does not have to know every court on the map.
_REASON_THE_PARTY = (
    r"the\s+(?:enemy|enemies|foe|foes|coalition|allies|column|columns|host"
    r"|swedes|danes|turks|ottomans|saxons|hessians|dutch|french"
    r"|[a-z]+(?:ians|ans|ish|ese))")
_REASON_AUX = (
    r"(?:is|are|was|were|will|shall|would|could|might|may|has|have|had"
    r"|['’]s|['’]re|['’]ll|['’]ve|['’]d)")
_HOSTILE_VERB = (
    r"(?:attack|advance|approach|come|arrive|appear|close|press|push|strike"
    r"|hit|engage|storm|assault|charge|march|move|threaten|cross|land|mass"
    r"|gather|form|hold|dig|fortif|entrench|besiege|invest|surround|outflank"
    r"|turn|waver|rout|yield|surrender|regroup|rall|reinforce|bring|bear"
    r"|fall|pull|give|break|flee|run|retire|withdraw|retreat|open|fire|shell"
    r"|bombard|cannonade|pursue|chase|follow|harass|raid|plunder|sack|burn"
    r"|loot|escape|slip|disperse|scatter|halt|stop|wait|stand|hesitate"
    r"|falter|crumble|collapse|melt|dissolve|recoil)"
    r"(?:ies|y|s|es|ed|ing)?")
_REASON_PRED = (
    r"(?:" + _REASON_AUX + r"\s+(?:not\s+|n[o']t\s+)?\w+|" + _HOSTILE_VERB + r")")


# UI6-X30 (Session UI-6, November 13, 2026): a REASON clause also ends where
# a consequence is joined to it — "Ney, Mack is attacking Swabia so attack
# him" / "…, Kutuzov is attacking so retreat" were refused as reports (the
# clause ran on over its own "so attack him"); with a comma they were read.
# "so" / "therefore" / "thus" / "hence" end a reason clause as "then" does;
# "so that" / "so much" do not (they stay inside it). The reason's own verb is
# still blanked, never the order (UI6-X10).
REASON_END_RE = re.compile(
    _CLAUSE_END_RE.pattern
    + r"|\s+(?:so(?!\s+(?:that|much|many|far|long|as)\b)|therefore|thus|hence)\s+",
    re.IGNORECASE)


_REASON_PRONOUN_RE = re.compile(_REASON_PRONOUN, re.IGNORECASE)
_ORDER_PRONOUN_RE = re.compile(r"\b(?:him|them|her)\b", re.IGNORECASE)


def _name_in_foes(subject: str, foes) -> bool:
    """`subject` (lower-cased, an honorific allowed, a possessive tail
    allowed) is one of the roster ``foes``."""
    low = re.sub(r"['’]s\s+\w+$", "", subject.strip())
    low = re.sub(r"^(?:" + HONORIFIC + r")", "", low, flags=re.IGNORECASE).strip()
    return any(low == str(f).strip().lower() for f in (foes or ()) if f)


def _compound_members(foe_names, friends) -> Tuple[List[str], List[str]]:
    """UI6-X70: the names a COMPOUND report subject may join besides the foes
    - a marshal of ours ("Mack and Davout are marching") and a bare title a foe
    bears ("Mack and the Archduke ...") - as ``(ours, titles)``, longest first,
    none of them a foe's own form."""
    foe_forms = {n.lower() for n in foe_names}
    titles = sorted({n.split()[0] for n in foe_names
                     if len(n.split()) > 1 and len(n.split()[0]) > 3
                     and n.split()[0].lower() not in foe_forms}, key=len, reverse=True)
    ours = sorted({str(n).strip() for n in (friends or ()) if n and str(n).strip()
                   and str(n).strip().lower() not in foe_forms}, key=len, reverse=True)
    return ours, titles


def _reason_pattern(foes, friends=()) -> "re.Pattern":
    names = sorted({str(n).strip() for n in (foes or ()) if n and str(n).strip()},
                   key=len, reverse=True)
    subjects = [_REASON_PRONOUN, _REASON_THE_PARTY]
    ours, titles = _compound_members(names, friends)
    if names:
        _one = (r"(?:the\s+)?(?:" + HONORIFIC + r")?(?:"
                + "|".join(re.escape(n) for n in names) + r")\b")
        # UI6-X54: a COMPOUND subject ("Mack and Kutuzov are marching so ...") is
        # one report clause too - read whole, never "Mack ... marching" with the
        # report's first name left on the line as the order's own.
        # UI6-X70 (row IC, IC-8): and so is one that joins a FRIEND or a bare
        # TITLE to a foe ("Mack and Davout are marching", "Mack and the
        # Archduke ...") - any member may be one of ours or a title, so long as
        # a foe stands in the list (the lookahead); a list of foes alone reads
        # exactly as it did.
        _any = (r"(?:the\s+)?(?:" + HONORIFIC + r")?(?:"
                + "|".join(re.escape(n) for n in sorted(
                    set(names) | set(ours) | set(titles), key=len, reverse=True)) + r")\b")
        subjects.append(r"(?=(?:" + _any + _COMPOUND_JOIN + r")*" + _one + r")"
                        + _any + r"(?:" + _COMPOUND_JOIN + _any + r")+")
        subjects.append(
            r"(?:the\s+)?(?:" + HONORIFIC + r")?(?:"
            + "|".join(re.escape(n) for n in names)
            + r")(?:['’]s\s+\w+)?")
    if len(ours) >= 2:
        # UI6-X74's sibling: a list of OUR men alone is a report only with an
        # auxiliary behind it ("Davout and Soult ARE marching so attack Mack").
        # The bare verb stays what it is - an order to the men it lists ("Ney,
        # Davout and Soult march to Lorraine" is the directive's) - and so does
        # the infinitive of an order ("... are TO march to Lorraine").
        _mine = r"(?:" + HONORIFIC + r")?(?:" + "|".join(re.escape(n) for n in ours) + r")\b"
        subjects.append(_mine + r"(?:" + _COMPOUND_JOIN + _mine + r")+"
                        + r"(?=\s+" + _REASON_AUX + r"\s+(?!to\b))")
    return re.compile(
        r"(?P<lead>\b" + _REASON_SUBORDINATOR + r"\s+|,\s*)"
        r"(?P<subj>" + "|".join(subjects) + r")\s+"
        r"(?P<pred>" + _REASON_PRED + r")\b",
        re.IGNORECASE)


def reason_clause_spans(text: str, foes: Iterable[str] = (),
                        friends: Iterable[str] = ()) -> List[Tuple[int, int]]:
    """Where the third-party reason clauses are, as ``(start, end)`` spans
    over the ORIGINAL string, each running from its lead to the clause end
    (`negation_marker_spans`'s idiom). ``friends`` (UI6-X70) is the roster of
    OUR marshals: a compound subject may join one of them to a foe."""
    if not text:
        return []
    pattern = _reason_pattern(foes, friends)
    spans: List[Tuple[int, int]] = []
    pos = 0
    while pos < len(text):
        found = pattern.search(text, pos)
        if not found:
            break
        # The clause runs from the SUBJECT to the clause end; the comma or
        # subordinator that introduced it goes too.
        end_match = REASON_END_RE.search(text, found.end("subj"))
        clause_end = end_match.start() if end_match else len(text)
        start = found.start()
        # UI6-X36: a PRONOUN behind the clause ("Kutuzov is attacking Swabia
        # so attack HIM") stands for the clause's subject when the subject is
        # a man on the roster — the sentence gave his name, and the order is
        # about him (acted on, or refused for want of a sighting) — never the
        # nearest man in sight. The name stays; only the report is blanked.
        subject = found.group("subj").strip().lower()
        if (_REASON_PRONOUN_RE.fullmatch(subject) is None
                and not subject.startswith("the ")
                and _ORDER_PRONOUN_RE.search(text, clause_end)
                and _name_in_foes(subject, foes)):
            start = found.end("subj")
        spans.append((start, clause_end))
        pos = max(clause_end, found.end())
    spans.extend(purpose_tail_spans(text, spans))
    spans.sort()
    return spans


# UI6-X33 (Session UI-6, November 13, 2026): X30 let "so" END a reason clause,
# which is right when an ORDER follows it ("Mack is attacking Swabia so attack
# him") and wrong after an order's OWN object: "Ney, hold Lorraine so Mack
# can't pass" is a hold of Lorraine with a PURPOSE tail, and the tail's name
# (Mack, Kutuzov) replaced the object or fused into it ("Lorraine So Mack").
# A connective ("so", "therefore", "thus", "hence") behind an order, followed
# by anything that is not itself an order verb, is a tail: blanked, it
# supplies no name and no verb. Followed by an order verb it is a second
# order ("fortify Kutuzov so attack Mack") — the parser's one-order-at-a-time
# split reads the connective like "and".
_PURPOSE_LEAD_RE = re.compile(
    r"\s+(?:so(?!\s+(?:that|much|many|far|long|as)\b)|therefore|thus|hence"
    r"|in\s+order\s+that|lest)\s+",
    re.IGNORECASE)
PURPOSE_LEAD_RE = _PURPOSE_LEAD_RE    # UI6-X44: proper_name cuts its list at a purpose tail


# UI6-X39: behind a RETREAT, "for" / "considering" / "given" / "seeing" + a
# name is the reason he falls back, never where to ("retreat for Moore").
_RETREAT_VERB_RE = re.compile(r"\b(?:retreat|fall\s+back|withdraw|retire|pull\s+back)\b",
                              re.IGNORECASE)
_RETREAT_REASON_LEAD_RE = re.compile(
    r"\s+(?:for|considering|given|seeing)\s+(?=(?-i:[A-Z]))", re.IGNORECASE)


def purpose_tail_spans(text: str,
                       taken: Iterable[Tuple[int, int]] = ()) -> List[Tuple[int, int]]:
    """Where the PURPOSE tails are: from the connective to the clause end,
    for a connective that follows an order of ours (`taken` — the reason
    spans already found — is blanked first so a reason's own verb is never
    "the order before the tail") and is not followed by an order verb."""
    if not text:
        return []
    probe = list(text)
    for start, end in taken:
        for i in range(start, min(end, len(probe))):
            probe[i] = " "
    probe_text = "".join(probe)
    from .llm_client import ADDRESS_TOKEN_RE    # lazy: llm_client imports this module
    address = ADDRESS_TOKEN_RE.match(probe_text)
    head_from = address.end() if address else 0
    out: List[Tuple[int, int]] = []
    pos = 0
    while pos < len(text):
        m = _PURPOSE_LEAD_RE.search(text, pos)
        r = _RETREAT_REASON_LEAD_RE.search(text, pos)
        reason_lead = r is not None and (m is None or r.start() < m.start())
        if reason_lead:
            m = r
        if m is None:
            break
        pos = m.end()
        if any(s <= m.start() < e for s, e in taken):
            continue
        if m.start() < head_from or not _ROUTED_ORDER_VERB_RE.search(
                probe_text[head_from:m.start()]):
            continue
        if reason_lead:
            if not _RETREAT_VERB_RE.search(probe_text[head_from:m.start()]):
                continue
        elif _ROUTED_ORDER_VERB_RE.match(text, m.end()):
            continue          # two orders: the split reads it, not this cut
        end_match = _CLAUSE_END_RE.search(text, m.end())
        end = end_match.start() if end_match else len(text)
        if end <= m.end():
            continue
        out.append((m.start(), end))
        pos = max(pos, end)
    return out


_CONSEQUENCE_LEAD_RE = re.compile(
    r"\s+(?:so(?!\s+(?:that|much|many|far|long|as)\b)|therefore|thus|hence)\s+",
    re.IGNORECASE)


# UI6-X57: the trailing retreat may carry its own "to / from <name>" ("hold
# Lorraine retreat to Mack") - it is the same second order.
_BARE_TRAILING_RETREAT_RE = re.compile(
    r"(?<=[A-Za-z])\s+(retreat|fall\s+back|withdraw)"
    r"(?:\s+(?:to|toward|towards|from)\s+[^,;.!?]+?)?(?=\s*[.!]*\s*$)", re.IGNORECASE)
_NOT_A_CLAUSE_END = frozenset({
    "and", "then", "to", "or", "not", "never", "dont", "don't", "must", "should", "will",
    "please", "can", "could", "would", "may", "might", "shall", "let", "lets", "let's",
    "now", "also", "just", "again", "immediately", "quickly", "slowly", "at", "he",
    "you", "we", "they", "gradually", "orderly", "begin", "start", "keep", "stop"})


def consequence_as_then(text: str, foes: Iterable[str] = ()) -> str:
    """UI6-X41: "<an order> so|therefore|thus|hence <an order verb> ..." is two
    orders joined as "then" joins them, and takes EXACTLY that road (the one
    sequel relay the parser already proves and pins) - the connective is
    rewritten to " then " before any reader sees the line. Never a reason
    clause's consequence ("Mack is attacking Swabia so attack him": once the
    reason is blanked no order of ours stands before the connective, so the
    line is left to X30), never a purpose tail (no order verb follows it)."""
    if not text:
        return text
    if not _CONSEQUENCE_LEAD_RE.search(text):
        # no connective at all: "hold Lorraine retreat" - a bare retreat verb
        # ENDING behind an order's object is a second order, joined as "then"
        bare = _BARE_TRAILING_RETREAT_RE.search(text)
        if bare is None:
            return text
        head = text[:bare.start()]
        from .llm_client import ADDRESS_TOKEN_RE    # lazy: llm_client imports this module
        address = ADDRESS_TOKEN_RE.match(head)
        ordered = head[address.end():] if address else head
        # the word before it must be a NAME as typed ("hold Lorraine retreat");
        # "guard the retreat" / "cut off his line of retreat" are nouns
        _typed = re.findall(r"[A-Za-z']+", ordered)[-1:] or [""]
        last_word = [_typed[0].lower()]
        # UI6-X58: or a BARE ORDER VERB ("march retreat", "hold retreat"): two
        # orders with no object between them, joined as "then" joins them
        _bare_verb = (_ROUTED_ORDER_VERB_RE.fullmatch(_typed[0]) is not None
                      and len(re.findall(r"[A-Za-z']+", ordered)) <= 2)
        if ((not _typed[0][:1].isupper() and not _bare_verb) or last_word[0] in _NOT_A_CLAUSE_END
                or _RETREAT_VERB_RE.search(ordered)
                or not _ROUTED_ORDER_VERB_RE.search(ordered)):
            return text
        return head + " then " + bare.group(1) + text[bare.end(1):]
    probe = list(text)
    for start, end in reason_clause_spans(text, foes):
        for i in range(start, min(end, len(probe))):
            probe[i] = " "
    probe_text = "".join(probe)
    from .llm_client import ADDRESS_TOKEN_RE    # lazy: llm_client imports this module
    address = ADDRESS_TOKEN_RE.match(probe_text)
    head_from = address.end() if address else 0
    out, pos = [], 0
    for m in _CONSEQUENCE_LEAD_RE.finditer(text):
        if m.start() < pos or m.start() < head_from:
            continue
        if not _ROUTED_ORDER_VERB_RE.match(text, m.end()):
            continue
        if not _ROUTED_ORDER_VERB_RE.search(probe_text[head_from:m.start()]):
            continue
        out.append(text[pos:m.start()])
        out.append(" then ")
        pos = m.end()
    if not out:
        return text
    return "".join(out) + text[pos:]


_COMPOUND_JOIN = (r"(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*"
                  r"|\s+(?:with|plus|along\s+with|together\s+with|as\s+well\s+as)\s+)")
_AUXILIARY_SUBJECT_WORDS = frozenset({"are", "is", "was", "were", "have", "has", "had", "will"})
_COMPOUND_BOUNDARY_RE = re.compile(
    r"\s+(?:so|therefore|thus|hence|then|and)\s+|[;,.]\s*", re.IGNORECASE)


def compound_pronoun_reading(text: str, foes: Iterable[str] = (), friends: Iterable[str] = (),
                             ours_only: bool = False):
    """UI6-X43 / UI6-X54: "Ney, Kutuzov and Mack are coming so attack him" - a
    pronoun behind a COMPOUND subject has no single referent. Returns
    ``(names, pronoun, verb)`` - the names as typed, the pronoun (him / them)
    and the order verb it follows - or None. The parser refuses it free, by
    name (the one-commander-per-order rule); never binds the man in sight.

    Read on the typed line BEFORE any split or rewrite, so every joiner (so,
    therefore, thus, hence, then, ";", "and", a comma, a period, nothing) and
    every predicate ("are attacking", "have attacked Swabia", "are in ...")
    reaches the same refusal. The subject may join with and / & / with / plus,
    may carry a title alone ("the Archduke"), and may mix a friend with a foe
    (`friends` - the roster of ours - joins the list; a list with no foe in it
    is not this rule's). A leading ADDRESS ("Ney,") is not a subject.

    UI6-X74 (row IC, IC-8): ``ours_only`` is the OTHER reading - a list of OUR
    men alone behind an auxiliary ("Ney, Davout and Soult are marching so
    attack him"): the pronoun stands for no enemy at all. The same triple, for
    the same free refusal; never the bare verb (a list of ours before a bare
    verb is an order to the men it names)."""
    foe_names = sorted({str(n).strip() for n in (foes or ()) if n and str(n).strip()},
                       key=len, reverse=True)
    if not text or (not foe_names and not ours_only):
        return None
    titles = {n.split()[0] for n in foe_names if len(n.split()) > 1 and len(n.split()[0]) > 3}
    foe_set = {n.lower() for n in foe_names} | {t.lower() for t in titles}
    friend_names = {str(n).strip() for n in (friends or ()) if n and str(n).strip()}
    names = sorted(set(foe_names) | titles | friend_names, key=len, reverse=True)
    if len(names) < 2:
        return None
    start = 0
    from .llm_client import ADDRESS_TOKEN_RE    # lazy: llm_client imports this module
    address = ADDRESS_TOKEN_RE.match(text)
    if address is not None and address.group(1).lower() not in foe_set:
        start = address.end()
    one = (r"(?:the\s+)?(?:" + HONORIFIC + r")?(?:" + "|".join(re.escape(n) for n in names) + r")\b")
    # (ours alone: an auxiliary, and never the infinitive of an order - "are to attack")
    pred = (_REASON_AUX + r"\s+(?!to\b)(?:not\s+|n[o']t\s+)?\w+") if ours_only else _REASON_PRED
    found = re.search(
        r"(?P<list>" + one + r"(?:" + _COMPOUND_JOIN + one + r")+)\s+(?P<pred>" + pred + r")\b",
        text[start:], re.IGNORECASE)
    if found is None:
        return None
    listed = [p.strip() for p in re.split(_COMPOUND_JOIN, found.group("list"), flags=re.IGNORECASE)
              if p and p.strip()]
    shown = []
    for p in listed:
        p = re.sub(r"^(?:the\s+)?(?:" + HONORIFIC + r")?", "", p.strip(), flags=re.IGNORECASE).strip()
        if p.lower() in _AUXILIARY_SUBJECT_WORDS:
            continue      # "Mack and Kutuzov, are attacking": the comma's "are" is no name
        if p and p.lower() not in {s.lower() for s in shown}:
            shown.append(" ".join(w[:1].upper() + w[1:] for w in p.split()))
    if len(shown) < 2:
        return None
    if ours_only == any(s.lower() in foe_set for s in shown):
        return None       # a foe in the list is the first reading's; none is the second's
    rest = text[start + found.end():]
    boundary = _COMPOUND_BOUNDARY_RE.search(rest)
    scope = rest[boundary.end():] if boundary else rest
    verb = _ROUTED_ORDER_VERB_RE.search(scope) or _ROUTED_ORDER_VERB_RE.search(rest)
    if verb is None:
        return None
    after = scope if _ROUTED_ORDER_VERB_RE.search(scope) else rest
    pronoun = re.search(r"\b(him|them)\b", after[verb.end():], re.IGNORECASE)
    if pronoun is None:
        return None
    return shown, pronoun.group(1).lower(), verb.group(0).lower()


def strip_reason_clauses(text: str, foes: Iterable[str] = (),
                         friends: Iterable[str] = ()) -> Tuple[str, bool]:
    """Blank every third-party reason clause, preserving character positions.

    Returns ``(effective_text, reason_applied)``.

    "Ney, retreat as they attack"          -> "Ney, retreat               "
    "Ney, retreat, Mack is attacking"      -> "Ney, retreat                "
    "Ney, attack Mack as he retreats"      -> "Ney, attack Mack               "

    ``foes`` is the roster of enemy commanders the sentence may name as its
    subject (their NAMES are not a fog secret — see `_askable_enemy_names`);
    with none handed in, only the pronoun and `the <party>` arms fire.
    """
    if not text:
        return text, False
    spans = reason_clause_spans(text, foes, friends)
    if not spans:
        return text, False
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            chars[i] = " "
    return "".join(chars), True


# ---------------------------------------------------------------------------
# Stand-down ("stop attacking" is a CANCEL, not an attack)
# ---------------------------------------------------------------------------
_ORDER_NOUNS = (
    r"attack(?:s|ing)?|advance[sd]?|advancing|assault(?:s|ing)?|charge[sd]?"
    r"|charging|march(?:es|ing)?|move[sd]?|moving|movement|pursuit|pursuing"
    r"|chase|bombard(?:ment|ing|s)?|retreat(?:s|ing)?|drill(?:s|ing)?"
    r"|siege|operations?|orders?|offensive|push|manoeuvres?|maneuvers?"
)
_STAND_DOWN_RE = re.compile(
    # "stop attacking", "call off the assault", "break off his pursuit"
    r"\b(?:stop|cease|halt|abandon|discontinue|break\s+off|call\s+off)\s+"
    r"(?:the\s+|your\s+|his\s+|her\s+|their\s+|our\s+|this\s+|that\s+)?"
    r"(?:" + _ORDER_NOUNS + r")\b"
    # "attack no more" / "no longer advance"
    r"|\b(?:" + _ORDER_NOUNS + r")\s+no\s+(?:more|longer)\b"
    r"|\bno\s+(?:more|longer)\s+(?:" + _ORDER_NOUNS + r")\b",
    re.IGNORECASE,
)


def mentions_stand_down(command_lower: str) -> bool:
    """True for "Ney, stop attacking" / "Ney, attack no more".

    Deliberately narrow: it requires an ORDER noun, so "Talleyrand, stop the
    war with Britain" (a peace proposal) and "stop Davout's pension" (a revoke)
    keep their own routes — both are pinned in the golden corpus.
    """
    return bool(_STAND_DOWN_RE.search(command_lower or ""))


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------

# FA slice 7 (FA-D25's executing half): `will Ney attack Mack?` FOUGHT A
# BATTLE on the boot board (measured: gold -128, four corps to Swabia).
# `will` / `would` / `shall` join the modal leads. The "?"-or-first-person
# requirement in is_question() still keeps the polite, unpunctuated ORDER
# "would you have Ney attack Mack" an order — which was the only reason the
# three were excluded. The rule: modal leads are questions.

_INTERROGATIVE_LEAD_SRC = (
    r"^\s*(?:so\s+|and\s+|but\s+|ok(?:ay)?\s*,?\s*|well\s*,?\s*)?"
    # A question may be addressed — "Talleyrand, what about Prussia?",
    # "Ney, can I attack?". The address is consumed so the interrogative word
    # still counts as the LEAD.
    r"(?P<addr>(?:" + HONORIFIC + r")?[A-Za-z][\w'’-]*\s*,\s*)?"
    r"(?P<lead>how|what|why|who|whom|whose|where|when|which|"
    # CX: `has`/`had` join the leads — "has Ney taken Vienna" asks, and no
    # English imperative can open with either. `have` is DELIBERATELY absent:
    # "have Ney attack Mack" is the causative imperative and a real order.
    r"can|could|should|is|are|was|were|do|does|did|am|may|might|has|had%s)\b"
)
_MODAL_LEADS = frozenset({"will", "would", "shall"})
_SECOND_PERSON_AFTER_LEAD_RE = re.compile(r"\s*you\b", re.IGNORECASE)
_INTERROGATIVE_LEAD_RE = re.compile(
    _INTERROGATIVE_LEAD_SRC % "|will|would|shall", re.IGNORECASE)
_INTERROGATIVE_LEAD_RE_LEGACY = re.compile(
    _INTERROGATIVE_LEAD_SRC % "", re.IGNORECASE)
_FIRST_PERSON_RE = re.compile(r"\b(?:i|we|me|us|my|our|ours)\b", re.IGNORECASE)
# A WH-word cannot begin an imperative, so "how does recruiting work" needs no
# punctuation to be a question. The modal leads (can/should/is/do…) DO begin
# imperative-ish orders in practice ("can you attack Mack"), which is why they
# require a question mark or a first-person subject.
_WH_WORDS = frozenset({"how", "what", "why", "who", "whom", "whose",
                       "where", "when", "which"})
_AUXILIARY_RE = re.compile(
    r"\b(?:do|does|did|is|are|was|were|am|can|could|should|would|will|shall"
    r"|may|might|must|have|has|had)\b", re.IGNORECASE)

# ───────────────────────────────────────────────────────────────────────────
# CX slice 1 — "A QUESTION NEVER ORDERS"
# ───────────────────────────────────────────────────────────────────────────
# The auxiliary requirement above is what a WH-lead needed to count as a
# question without a "?" — and it left two holes that EXECUTED. Measured on
# the 1805 boot board through `POST /command`:
#
#   "why not attack Mack"  → AP 4→3 and a REAL BATTLE. Six French corps bled
#                            (Ney −946, Davout −1,025, Soult −1,980, Lannes
#                            −709, Murat −867, and the Emperor's Guard −394).
#   "why not retreat"      → a GENERAL RETREAT of the whole army: all eight
#                            marshals fell back, Massena losing 2,100 men to
#                            movement attrition.
#   "who holds Swabia"     → "Which marshal shall hold Swabia, Sire?" — the
#                            question desk's OWN advertised kind, shadowed by
#                            the HOLD verb and one answer from an order.
#
# Neither sentence carries an auxiliary, so `is_question` returned False and
# the verb chain read the imperative inside the question. The narrow, provable
# rule: **no English imperative begins with `who`, `whom`, `whose` or `why`**,
# so those four leads are a question on their own.
#
# It is exactly four words and not "every WH-lead", because the corpus itself
# refutes the wider rule: `cr2-when-ready-then-retreat-not-split` pins
# "when ready then retreat" as a RETREAT, and "what"/"where"/"how"/"which"
# all begin real phrasings the game already accepts. Measured against all 447
# corpus entries, the four-word rule moves 0 rows. The rule: a question
# never orders.

# The four leads that cannot open an imperative.
_SUBJECT_WH_WORDS = frozenset({"who", "whom", "whose", "why"})

# "where's Ney" is "where is Ney" with the auxiliary contracted onto the lead,
# so the auxiliary scan could never see it: measured, `where is Ney` answered
# from the desk while `where's Ney` fell through to Berthier's shrug.
_CONTRACTED_AUX_RE = re.compile(r"^\s*['’]s\b", re.IGNORECASE)

# THE DELIBERATIVE OPENERS. A 373-case sweep of (question lead x order verb)
# through `POST /command` on a fresh 1805 board found thirteen more that
# EXECUTED, and they are three phrasings, not thirteen:
#
#   "what about attack Mack"          → a real battle, AP 4→3, seven corps moved
#   "how about retreat"               → a GENERAL RETREAT of the whole army
#   "is it time to build a depot in Paris" → 300 gold and an admin AP spent
#
# Each carries a WH or `is` lead whose extra-signal test fails: "about" is not
# an auxiliary, and "it" is not a first person. They are the way a person MUSES
# — the single most natural thing to type at a war table — and every one of
# them committed the deed.
_DELIBERATIVE_OPENER_RE = re.compile(
    r"^(?:what|how)\s+about\b"
    r"|^is\s+it\s+(?:time|wise|worth|right|prudent|safe|sensible|best)\b"
    r"|^(?:what|how)\s+say\b",
    re.IGNORECASE)

# THE SUBJECT DECIDES — the rule FA slice 7's review round already wrote for
# will/would/shall, extended to the rest of the modal leads.
#
# The modal leads require a "?" or a first person because "can you attack
# Mack" is a polite ORDER. But `can NEY attack Mack` names a THIRD PARTY, and
# nobody orders Ney by asking whether Ney can. Measured on the 1805 boot, all
# four fought a real battle and spent an action point:
#
#     can Ney attack Mack · may Ney attack Mack
#     does Ney attack Mack · is Ney attacking Mack
#
# The lead cannot tell them apart from "can you attack Mack" on its own — only
# the SUBJECT can — so `is_question` takes an optional roster and asks whether
# the word after the lead names somebody other than the person addressed.
# Omitted (the default, and every caller outside the parse chain) the arm is
# dormant and the function is byte-identical to before.
_SUBJECT_AFTER_LEAD_RE = re.compile(
    r"\s*(?:the\s+)?(?:" + HONORIFIC + r")?(?P<subj>[A-Za-z][\w'’-]*)",
    re.IGNORECASE)
# Third-person SUBJECT pronouns need no roster: "is he attacking", "do they
# hold".
#
# ⚠ THE OBJECT PRONOUNS ARE DELIBERATELY ABSENT, and the first draft had them.
# `it`, `him`, `her` and `them` follow an imperative as its OBJECT far more
# often than they follow a modal as its subject — measured, including `it`
# turned **`do it`** and **`Ney, do it`** into questions, which is a plain
# affirmative and a plain order. The whole suite was green about it, because
# nothing pinned either. `is it done` and `does it matter` are unaffected:
# `is` and `does` have no imperative form at all and are questions by arm (c)
# whatever follows. The case this loses is `can it be done` without a question
# mark, which shrugs either way.
_THIRD_PERSON_SUBJECTS = frozenset({"he", "she", "they"})

# ⚠ The subject rule is only NEEDED where the lead has an imperative form.
# `can/could/may/might/will/would/shall/do/should` all do — "can you attack
# Mack" is a polite order, "do attack Mack" an emphatic one — so for those the
# subject decides. The copular and perfect leads have NO imperative form in
# English at all: there is no order that begins "is …", "was …", "does …" or
# "had …". Those are a question whatever follows, and that is what closes the
# case the fast parser was measured executing at confidence 0.90 with a
# PROVINCE as its subject, which no roster of commanders could have reached:
#
#     "is Swabia defended"  → a whole-army DEFEND, 1 AP spent.
_NEVER_IMPERATIVE_LEADS = frozenset({
    "is", "are", "was", "were", "am", "does", "did", "has", "had"})

# A BARE ORDER THAT ASKS. `retreat?` ordered a GENERAL RETREAT of all eight
# corps and `attack?` armed the bare-attack clarification — neither carries an
# interrogative lead, so the lead rule above can never see them. An order
# addressed to a marshal keeps its question mark by design ("Ney, attack
# Mack?" is a hesitant order, and the docstring has said so since FA slice 7);
# an UNADDRESSED line that ends in a question mark is a question.
#
# `end turn?` is NOT in this family: `is_bare_end_turn` strips trailing "?" on
# purpose (FA-R4), because the old behaviour — where a question mark saved you
# from an accidental turn advance and its absence did not — was itself the
# defect that rule was written to kill. It is left exactly as it is.
# ─────────────────────────────────────────────────────────────────────
# CX-7 — THE NAME LOOKS LIKE A NAME
# ─────────────────────────────────────────────────────────────────────
# CX slice 1 decided whether a comma-less leading run was somebody's name
# by asking whether it was NOT grammar, against a hand-written blocklist.
# English has more adverbs than that list will ever hold, and the review
# round measured the cost on a 261-cell grid (9 marshal-less doors × 29
# natural leading runs): 256 ordinary orders newly refused as unknown
# officers — `quickly attack Mack`, `cavalry attack Mack`, `ok retreat`,
# `tonight retreat` — and the sharpest family of all, the indefinite
# pronouns (`someone attack Mack`, `whoever is closest attack Mack`),
# which are the plain English for the very thing `auto_assign_attack`
# exists to do, and whose own clarification asks "Which marshal shall
# lead the attack, Sire?".
#
# The root is the DIRECTION of the question. Asked as "is this run NOT a
# name?" the rule fails OPEN into a refusal on everything unlisted; asked
# as "does this run LOOK LIKE a name?" it fails CLOSED, and its residue is
# the pre-CX reading — which is what the player had the day before.
# This is IQ-7's own review-round lesson arriving one row later — *a rule
# built by stripping what you recognise is only as safe as the list it
# strips* — and the answer is the same one: write the allowlist out.
#
# A run is an address when, after the article and the HONORIFIC come off,
# it is one to three tokens, none of them a word that cannot be a name,
# and EITHER
#   * a token is capitalised as the player typed it (`Nay`, `Zorglub`), or
#   * a token is within one keystroke of a name on the roster handed in
#     (`nay` → Ney), so an all-lowercase typist still gets the guard on a
#     real near-miss.
#
# The words that cannot be a name are CLOSED classes, not a sample: the
# collectives and grammar CX-1's blocklist already held, the indefinite
# pronouns, assent, time — plus the one PRODUCTIVE class, the `-ly`
# adverb, closed by morphology instead of by enumeration. No marshal on
# any roster in this game ends in `-ly`.
#
# Honest residue, measured and accepted: an all-lowercase INVENTED name
# (`zorglub attack mack`) is no longer claimed, so it reaches the
# marshal-less arm exactly as it did before row CX. That is the pre-row
# behaviour, not a new loss, and the near-miss that matters (`nay`) is
# still caught at any case by the keystroke arm. The rule: the address
# looks like a name (CX-7).

# TWO lists, because the comma means something. A player who writes a comma
# has MARKED a run as an address — "the reserve, attack Mack" — and FA-22's
# whole point is that the game must then answer for that run rather than send
# somebody else. A player who writes no comma has marked nothing, so the run
# is claimed only if it LOOKS like a name. Which is why these two differ:
#
#   _COLLECTIVE   stands down on BOTH arms. These address the army as a whole
#                 or ask for whoever is nearest, and the game HAS a right
#                 answer for them — the marshal-less arm exists for exactly
#                 this — so refusing them is strictly worse than serving them.
#                 (CX-7 correction: the collective test used to live inside
#                 the comma-LESS branch, so "all marshals attack" fell through
#                 and "all marshals, attack" — the same address, one keystroke
#                 over — was refused as an officer of that name.)
#
#   _NOT_A_NAME   stands down on the BARE arm only. Grammar, assent, time and
#                 the -ly adverb are not names, but they are not addresses
#                 the game can serve either; with a comma in front of them the
#                 player has still named something, and FA-22's refusal is the
#                 honest answer.
#
# Arms of service — "cavalry attack Mack", "the reserve, attack Mack" — are
# deliberately in NEITHER. Bare and lowercase they are not name-shaped, so
# they fall through; marked with a comma they are claimed and refused, which
# is FA-22's own ruling and the right one: auto-assigning an infantry marshal
# to an order addressed to the cavalry is worse than asking whom.
_COLLECTIVE = frozenset((
    "all every everyone everybody each both any army armies corps troops "
    "marshals generals commanders men soldiers forces everything "
    # the indefinite pronouns — "someone attack Mack" IS the auto-assign, and
    # the game's own clarification answers it with "Which marshal shall lead
    # the attack, Sire?"
    #
    # ⛔ CRT-1 (CQ-34): the NEGATIVE indefinites are NOT here any more.
    # `nobody noone none` were added by CX-7 and "served" by the
    # auto-assign arm — `Nobody retreat` became a general retreat of eight
    # corps (−2,270 men) and `No one attack Mack` a battle. A negative
    # indefinite is a PROHIBITION on everybody; it is a negation marker now
    # (`_CRT1_NEGATION_ARMS`) and it stays in `_NEVER_AN_ADDRESS` below.
    "someone somebody anyone anybody whoever whomever"
).split())

# Not a name, by class — the BARE arm's guard. Every group is CLOSED in
# English, which is the whole difference between this list and the one it
# replaces. It is cheap insurance for the player who capitalises the first
# word of a sentence; lowercase runs fail the name test on their own.
# Never an address, comma or no comma. None of these can head a NOUN PHRASE
# in English, so a comma after one is ordinary punctuation and not a mark of
# address: "Well, attack Mack" and "Ok, retreat" are a player clearing his
# throat, and nobody commands an officer called Well. (Found by driving the
# capitalised forms — the first cut applied this list to the bare arm only
# and refused "Well, attack Mack" as an unknown officer.)
_NEVER_AN_ADDRESS = frozenset((
    # the polite imperative ("can you attack"), the emphatic one ("do
    # attack"), and the pronouns that go with them
    "can could may might will would shall should must do does did done "
    "let lets please kindly you your we our us i my me "
    # assent, hesitation, emphasis
    "ok okay yes yeah yep no nope alright right well sure fine very "
    "quick hurry urgent finally "
    # time and sequence
    "now then today tonight tomorrow morning evening soon later first "
    "next also just still again immediate once "
    # CRT-1: the negative indefinites — nobody is called Nobody, with or
    # without a comma. (They left `_COLLECTIVE`; see the note there.)
    "nobody noone none no-one "
    # CRT-3 (CXR1-N3, SR-3a September 26, 2026): the interjections. `hmm,
    # why not defend` was answered "There is no 'hmm' in the order of
    # battle, Sire. Whom did you intend?" — the unknown-officer clarification
    # claimed the hesitation before the question guard could read the
    # question behind it. Nobody is called Hmm. (`hey` is deliberately NOT
    # here: it is one keystroke from Ney, and the typo repair owns it.)
    "hmm hm hmmm um umm er erm uh ah oh eh huh"
).split()) | _COLLECTIVE

# ... and the BARE arm's list adds what may legitimately appear INSIDE an
# addressed noun phrase — "Prince of Moskowa", "the Bravest of the Brave" —
# so these disqualify a run only when nothing marked it as an address.
_NOT_A_NAME = _NEVER_AN_ADDRESS | frozenset((
    "he she they them his her their it its and but so if when while "
    "the a an of to for"
).split())

# SF-V9 (Score Finish Step 7 slice 5b): a pronoun CONTRACTION is never a
# name — "We're short of guns - raise some artillery at Paris." was answered
# "There is no 'We're' in the order of battle". A closed class: a subject
# pronoun (or that / there / here / what / let) with its clitic, in both
# apostrophes. Flip lever: False restores the address claim.
A_CONTRACTION_IS_NEVER_A_NAME = True
_PRONOUN_CONTRACTIONS = frozenset(
    form.replace("'", apostrophe)
    for form in (
        "we're we've we'll we'd i'm i've i'll i'd you're you've you'll "
        "you'd they're they've they'll they'd he's he'll he'd she's she'll "
        "she'd it's it'll that's there's here's what's let's"
    ).split()
    for apostrophe in ("'", "’"))


def _is_contraction(token: str) -> bool:
    return A_CONTRACTION_IS_NEVER_A_NAME and token.lower() in _PRONOUN_CONTRACTIONS


# The one PRODUCTIVE class, closed by morphology rather than by listing:
# `quickly`, `urgently`, `promptly`, `instantly`, `swiftly`, `hastily`.
_ADVERB_LY_RE = re.compile(r"^\w{3,}ly$", re.IGNORECASE)
_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)
# Composed from HONORIFIC, never copied (FA slice 7's census), with the
# trailing space made optional so a BARE title — "Marshal attack Mack",
# "the Marshal" — is stripped to nothing and names nobody, while an epithet
# that ENDS in a title ("the Iron Marshal") keeps it and stays a name.
# Getting this wrong sent Soult in for Davout: FA-22's pin.
_HONORIFIC_ONLY_RE = re.compile(
    r"^(?:" + HONORIFIC.replace(r"\s+", r"(?:\s+|$)") + r")+",
    re.IGNORECASE)
_NAME_TOKEN_RE = re.compile(r"[A-Za-z\u00c0-\u00ff'\u2019-]+")


def _strip_titles(run: str) -> str:
    """The article first, then the honorific — in that order, or "the
    Marshal" keeps a title the bare "Marshal" loses."""
    phrase = (run or "").strip().strip("'\"").strip()
    phrase = _LEADING_ARTICLE_RE.sub("", phrase).strip()
    return _HONORIFIC_ONLY_RE.sub("", phrase).strip()


def addresses_the_army(run: str) -> bool:
    """The army as a whole, or whoever is nearest — served, never refused."""
    tokens = _NAME_TOKEN_RE.findall(_strip_titles(run))
    return any(tok.lower() in _COLLECTIVE for tok in tokens)


def never_an_address(run: str) -> bool:
    """A run no comma can turn into somebody's name."""
    tokens = _NAME_TOKEN_RE.findall(_strip_titles(run))
    if not tokens:
        return True
    return any(tok.lower() in _NEVER_AN_ADDRESS or _ADVERB_LY_RE.match(tok)
               or _is_contraction(tok)
               for tok in tokens)


def looks_like_an_address(run: str,
                          roster: Optional[Iterable[str]] = None) -> bool:
    """True when `run` is plausibly the name of somebody being addressed.

    Fails CLOSED: anything it cannot positively recognise as a name is not
    an address, and the sentence keeps whatever reading it already had.
    `roster` is any collection of known names — marshals, commanders — and
    is consulted only for the one-keystroke arm, so the predicate is pure
    and works with nothing handed in at all.
    """
    phrase = _strip_titles(run)
    if not phrase or len(phrase) > 40:
        return False
    tokens = _NAME_TOKEN_RE.findall(phrase)
    # CX-R1: a connective INSIDE a name is part of the name, not grammar
    # around it — "Prince of Moskowa", "Bravest of the Brave". Only
    # between two other tokens: a run that opens or closes on "of" is
    # not a name.
    tokens = [tok for i, tok in enumerate(tokens)
              if not (0 < i < len(tokens) - 1
                      and tok.lower() in _NAME_CONNECTIVES)]
    if not tokens or len(tokens) > 3:
        return False
    for tok in tokens:
        low = tok.lower()
        if low in _NOT_A_NAME or _ADVERB_LY_RE.match(tok) or _is_contraction(tok):
            return False
    if any(tok[0].isupper() for tok in tokens):
        return True
    from backend.utils.fuzzy_matcher import osa_distance_at_most
    for name in (roster or ()):
        for part in _NAME_TOKEN_RE.findall(str(name)):
            if len(part) < 3:
                continue
            for tok in tokens:
                if osa_distance_at_most(tok.lower(), part.lower(), 1):
                    return True
    return False


# The verbs a leading run is measured AGAINST. It lived in `executor.py` as
# `_ADDRESSEE_IS_AN_ORDER_RE` and was hand-maintained there, which left two
# holes the review round measured on the shipped board: `pull back` and
# `recon` are routed by the mock parser into the marshal-less family and were
# absent from the list, so `Zorglub pull back` ran a WHOLE-ARMY RETREAT and
# `Zorglub recon Swabia` sent Soult — FA-22's own defect, still live. It is a
# sentence-SHAPE question, so it belongs here beside the other four, read by
# the executor and by is_question() alike rather than copied into each.
_ORDER_VERB_RE = re.compile(
    r"\b(?:attack|assault|engage|storm|charge|bombard|shell|retreat|withdraw"
    r"|fall\s+back|pull\s+back|fall\s+in|move|march|advance|go|proceed"
    r"|scout|reconnoitre|reconnoiter|recon|probe|observe|watch"
    r"|hold|defend|fortify|entrench|dig\s+in|drill|train|wait|stand"
    r"|halt|stop|cancel|abort|recruit|raise|levy|build|repair|garrison"
    r"|blockade|guard|secure|pursue|chase|hunt|follow"
    r"|support|reinforce|assist|help|cover|screen|declare|propose|demand"
    r"|end|status|sortie|sally|rally|regroup|form)\b",
    re.IGNORECASE,
)


# ───────────────────────────────────────────────────────────────────────────
# CX-R1 (September 22, 2026) — THE VERB SET IS DERIVED, NOT WRITTEN.
# ───────────────────────────────────────────────────────────────────────────
# The list above was widened twice and was still 27 of 40 routed verbs short
# (row L2-1), so `Zorglub crush Mack` fought a battle and `Zorglub retire`
# marched the whole army back for a name nobody has — and, one word over,
# `crush Mack, then hold your positions` was refused as an officer called
# "crush Mack" (the mirror, L2-1 §6). The words the rule measures against are
# now the words the fast parser ROUTES on, generated from its own branches by
# `tools/gen_routed_order_words.py` into `routed_order_words.py`; a census in
# `tests/test_cx_r1_the_unbound_name_spends_nothing.py` re-derives them from
# the live parser and fails on drift, so a keyword added to the chain cannot
# ship without this rule learning it.
#
# How a word matches. The chain routes most keywords by SUBSTRING (`"recon"
# in command_lower` reads "reconnoitre"), so a word of five letters or more
# matches as a word PREFIX — the router's own reach — while a short word
# ("go", "dig", "pay", "lay") matches whole, with its inflections, because
# "be" as a prefix would read Bernadotte and Berthier as orders. The rule:
# the order words are derived (the hand-written `_ORDER_VERB_RE` above is
# the list they replaced).


def compile_routed_order_words(words) -> "re.Pattern":
    """One regex over the routed order words (the rule above)."""
    long_words = sorted((w for w in words if len(w) >= 5),
                        key=lambda w: (-len(w), w))
    short_words = sorted((w for w in words if len(w) < 5),
                         key=lambda w: (-len(w), w))
    parts = []
    if long_words:
        parts.append(r"(?:" + "|".join(map(re.escape, long_words))
                     + r")\w*")
    if short_words:
        parts.append(r"(?:" + "|".join(map(re.escape, short_words))
                     + r")(?:s|es|ed|d|ing)?")
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b", re.IGNORECASE)


_ROUTED_ORDER_VERB_RE = compile_routed_order_words(ROUTED_ORDER_WORDS)


def order_verb_re() -> "re.Pattern":
    """The verbs a leading run is measured against — derived from the
    router's own branches (CX-R1)."""
    return _ROUTED_ORDER_VERB_RE


# ───────────────────────────────────────────────────────────────────────────
# CX-R1 — AN UNMARKED ADDRESS IS THE NAME AT ITS HEAD.
# ───────────────────────────────────────────────────────────────────────────
# With no comma, the address was "every word before the first order verb",
# judged WHOLE — so one word of filler after the name made the whole run
# grammar and the name vanished: `Zorglub just attack Mack`, `Zorglub please
# attack Mack`, `Zorglub's corps attack Mack` all fought for a name nobody
# has (row L2-4), and `the Prince of Moskowa attack Mack` fought because "of"
# is a closed-class word (L2-3, the epithet half). The address is now the
# NAME the run opens with — the article and the honorific in front of it,
# then name-shaped tokens, a connective allowed only between two of them —
# and whatever follows it is filler. The run's FIRST word still decides:
# "quickly attack Mack" and "can you attack Mack" name nobody, exactly as
# CX-7 pins them. Unmarked arms of service ("cavalry attack Mack") stay
# CX-7's deliberate ruling — lowercase and not a name, they are not claimed.

_NAME_CONNECTIVES = frozenset(
    "of de du des la le von van der den di da the".split())
_TITLE_WORDS = frozenset(("marshal", "general", "gen.", "marechal",
                          "maréchal"))
_POSSESSIVE_RE = re.compile(r"['’]s$", re.IGNORECASE)


def _bare_token(word: str) -> str:
    return word.strip(".,;:!?\"()[]")


def _leading_name_run(head: str,
                      roster: Optional[Iterable[str]] = None) -> str:
    """The name an unmarked address OPENS with, or "" when it opens with
    none. Keeps the article and the honorific in front ("the Iron Marshal",
    "Marshal Zorglub") and a title that closes an epithet."""
    # Bare tokens throughout, so the refusal names "Zorglub" and not the
    # "Zorglub!" the player typed.
    words = [_bare_token(word) for word in head.split()]
    prefix: List[str] = []
    i = 0
    while i < len(words) and (
            words[i].lower() in ("the", "a", "an")
            or words[i].lower() in _TITLE_WORDS):
        prefix.append(words[i])
        i += 1
    name: List[str] = []
    while i < len(words):
        bare = words[i]
        if not bare:
            break
        if looks_like_an_address(bare, roster) or (
                name and bare.lower() in _TITLE_WORDS):
            name.append(bare)
            i += 1
            continue
        if name and bare.lower() in _NAME_CONNECTIVES:
            j = i
            while j < len(words) and words[j].lower() in _NAME_CONNECTIVES:
                j += 1
            if j < len(words) and looks_like_an_address(words[j], roster):
                name.extend(words[i:j])
                i = j
                continue
        break
    if not name:
        return ""
    return " ".join(prefix + name)


def address_of(text: str,
               roster: Optional[Iterable[str]] = None,
               *, require_separator: bool = False) -> Optional[str]:
    """The run the player ADDRESSED, comma or no comma — or None.

    One source for the two rules row CX shipped in disagreement with each
    other. CX slice 1's second half exists *because a player does not type
    the comma*, and its first half then required one before it would read a
    line as addressed — so `Ney, attack Mack?` fought and `Ney attack Mack?`
    was swallowed as a question, on 86 of 128 ordinary orders measured.
    Whatever answers one must answer the other.

    `require_separator` carries the executor's older, still-live
    `AN_ADDRESS_NEEDS_NO_COMMA` down into the shared body, so CX-1's lever
    keeps meaning what it says instead of being swallowed by CX-7's.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    head, sep, _tail = raw.partition(",")
    if not sep:
        head, sep, _tail = raw.partition(":")
    verbs = order_verb_re()
    scan = raw
    if sep and verbs.search(head):
        # CX-R1: a comma AFTER an order closes a clause, not an address —
        # `Zorglub attack Mack, then hold` read "Zorglub attack Mack" as the
        # addressed run, found a verb in it, and let the name go. The head is
        # read as an unmarked line instead; `attack Bern, then hold your
        # positions` still opens with its order and names nobody.
        sep = ""
        scan = head
    if not sep:
        if require_separator:
            return None      # the executor's own AN_ADDRESS_NEEDS_NO_COMMA
        verb = verbs.search(scan)
        if not verb:
            return None
        head = raw[:verb.start()]
        head = _leading_name_run(head, roster)
        if not head:
            return None  # the run opens with grammar, not a name
    phrase = head.strip().strip("'\"").strip()
    if phrase.lower().startswith(("the ", "a ", "an ")):
        # the refusal names what the player typed, minus the article —
        # "no 'Iron Marshal' in the order of battle" (FA-22's own pin)
        phrase = phrase.split(None, 1)[1].strip() if " " in phrase else phrase
    if not phrase or verbs.search(phrase):
        return None
    if never_an_address(phrase):
        return None          # a collective, an interjection, an adverb
    if not sep and not looks_like_an_address(phrase, roster):
        return None          # nothing marked it, and it is not name-shaped
    if not sep:
        # "Zorglub's corps attack Mack" names Zorglub
        phrase = _POSSESSIVE_RE.sub("", phrase).strip()
    return phrase


def order_after_address(text: str) -> str:
    """CX-R1: the order the player gave, with the address taken off —
    `Zorglub build ships` -> `build ships`, `Zorglub, vassalize Austria` ->
    `vassalize Austria`. What a refusal hands back so the player can give an
    order of state without the name. "" when there is nothing to hand back."""
    raw = (text or "").strip()
    verbs = order_verb_re()
    for sep in (",", ":"):
        head, found, tail = raw.partition(sep)
        if found:
            if verbs.search(head):
                break        # the comma closes a clause (`address_of`)
            return tail.strip()
    verb = verbs.search(raw)
    return raw[verb.start():].strip() if verb else ""


_ADDRESSED_LINE_RE = re.compile(
    r"^\s*(?:" + HONORIFIC + r")?[A-Za-z][\w'’-]*\s*[,:]", re.IGNORECASE)
# ", <at least one more word>" — the tail of an inverted conditional.
_TRAILING_CLAUSE_RE = re.compile(r",\s*\S")

# ───────────────────────────────────────────────────────────────────────────
# CRT-3 (SR-3a, September 26, 2026) — the residue of the question arms.
# Re-measured at `POST /command` on a fresh 1805 boot before a line was
# written: `can Ney attack Mack, Berthier` FOUGHT (a vocative tail stood the
# subject arm down as if it were the inverted conditional); `perhaps build
# ships` laid a 400-gold keel; `hmm why not defend` DEFENDED the whole army
# and `Ney why not attack Mack` fought (a leading run hid the deliberative
# opener); `can Bavaria attack Mack` fought (no court was a subject). Four
# rules, each closing its row.
# ───────────────────────────────────────────────────────────────────────────
# CXR1-2: the subject arms stand down before a trailing clause ONLY when the
# clause opens with an order verb — that is the inverted conditional ("Ney,
# should Mack advance, fortify"); a vocative ("…, Berthier") or an aside
# ("…, tell me") is not an order and the question stands. Measured shape:
# 18/18 closed, 0 of 22 controls moved. (The filed "tail contains a verb"
# shape closed 7/10 and is NOT built.)
# CXR1-4: a HEDGE is a question, not an order. `time to …` is deliberately
# not a hedge (the triage's ruling: it would make "time to march on Vienna"
# a question).
# CXR1-5 / CXR1-N2: a leading run of up to three words that are not order
# verbs — an interjection, a filler, "just wondering", "tell me", or a name
# without its comma — hides no DELIBERATIVE question (arms (a)/(b) only;
# without that condition the shape turns comma-free relative-clause orders
# into questions, measured).
# L2-7b: a COURT is a subject — "can Bavaria attack Mack" asks about
# Bavaria, exactly as "can Ney attack Mack" asks about Ney; and the subject
# may take its article ("could the Prussians attack").

_HEDGE_LEAD_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|but\s+|ok(?:ay)?\s*,?\s*|well\s*,?\s*)?"
    r"(?:(?:" + HONORIFIC + r")?[A-Za-z][\w'’-]*\s*,\s*)?"
    r"(?:perhaps|maybe|possibly|worth\s+\w+ing|it\s+(?:might|may|could)\s+be\s+worth"
    r"|might\s+as\s+well|i\s+suppose|i\s+guess|i\s+wonder\s+(?:if|whether))\b",
    re.IGNORECASE)
_TRAILING_TAIL_RE = re.compile(r",\s*(\S.*)$")
# Only the DELIBERATIVE forms are read behind a run — `why not …` here, the
# `what about / how about / is it time to` openers through
# `_DELIBERATIVE_OPENER_RE`. The bare subject-WH leads (`who`, `why`) are
# deliberately NOT: "Davout who is at Paris attack Mack" is a comma-free
# relative clause, and the row measured that shape being turned into a
# question when the condition is loosened.
_DELIBERATIVE_AFTER_RUN_RE = re.compile(r"^why\s+not\b", re.IGNORECASE)
# The run's ceiling. The row measured one to three words; "I was just
# wondering why not retreat" (four) ordered a GENERAL RETREAT at the wire
# with a cap of three, so the ceiling is six — the no-order-verb condition,
# not the count, is what keeps an order an order.
_LEADING_RUN_MAX = 6


def _trailing_clause_stands_the_arm_down(rest: str) -> bool:
    """CXR1-2: whether the text after the lead carries a trailing clause that
    stands the subject arms down: only a clause that OPENS with an order
    verb — the inverted conditional's second half (the pre-CRT-3 read let
    any comma-and-clause do it)."""
    match = _TRAILING_TAIL_RE.search(rest)
    if not match:
        return False
    tail = match.group(1).strip().strip("'\"")
    return bool(order_verb_re().match(tail))


def _leading_run_hides_a_question(text: str) -> bool:
    """CXR1-5 / CXR1-N2: after up to three leading words that are not order
    verbs (and carry no negation marker), the sentence opens with a
    deliberative opener or a subject-WH lead — a question."""
    words = (text or "").split()
    if len(words) < 2:
        return False
    verbs = order_verb_re()
    for count in range(1, _LEADING_RUN_MAX + 1):
        if len(words) <= count:
            break
        run = [w.strip(",.;:!?\"'") for w in words[:count]]
        if any(not w or verbs.match(w) for w in run):
            break
        if negation_marker_spans(" ".join(run)):
            break
        rest = " ".join(words[count:])
        if (_DELIBERATIVE_OPENER_RE.match(rest)
                or _DELIBERATIVE_AFTER_RUN_RE.match(rest)):
            return True
    return False



# CX-7. The roster arm read ONE token after the lead, so a MULTI-WORD name
# could not reach it: measured, `can Archduke Charles attack Mack` FOUGHT —
# AP 4→3 — while `can Mack attack Ney`, one word shorter, asked. The roster
# holds the printed form ("Archduke Charles", "Prince Bagration"), so the
# names the game shows are exactly the ones the arm could not see. It reads
# the whole opening run now.
#
# ⚠ There is deliberately NO longest-first ordering here. The first draft
# sorted by length "so a name that contains another cannot be shadowed", and
# the mutation sweep showed the sort INERT: the test is `startswith` on the
# OPENING of the run and the answer is a boolean, so a shorter name matching
# first returns the same True. A guard no mutation can kill is a guard no pin
# can be about, so it is gone.


def _names_a_subject(rest: str, subjects) -> bool:
    """Whether the run after the lead OPENS with a name on the roster."""
    opening = rest.strip().lower()
    # CRT-3 (L2-7b): a subject may take its article — "could the Prussians
    # attack", "can the Austrian army retreat".
    if opening.startswith("the "):
        opening = opening[4:].lstrip()
    for name in subjects:
        low = name.strip().lower()
        if not low:
            continue
        if opening == low or opening.startswith(low + " "):
            return True
    return False


def _line_is_addressed(text: str,
                       roster: "Optional[Iterable[str]]" = None) -> bool:
    """Arm (e)'s reader — CX-7.

    CX-1 asked `_ADDRESSED_LINE_RE`, which requires a comma or a colon, so a
    hesitant order typed the way people type (`Ney attack Mack?`) was read as
    a question and silently dropped — while `Ney, attack Mack?`, one keystroke
    away, fought. Measured on the shipped board: 86 of 128 comma-free
    addressed orders inert, 58 of them state-changing. The comma requirement
    was never stated as deliberate anywhere, and the same commit's other half
    is titled AN ADDRESS NEEDS NO COMMA. The rule: the address looks like a
    name, comma or no comma.
    """
    return (bool(_ADDRESSED_LINE_RE.match(text))
            or address_of(text, roster) is not None)

# SRX-5 (SR-6a): "tell me what …" / "remind me where …" asks. False = the
# pre-slice gate (the desk never saw the line).
TELL_ME_IS_A_QUESTION = True
_TELL_ME_RE = re.compile(
    r"^\s*(?:(?:marshal\s+|general\s+|sire\s+)?[A-Za-z][\w'’-]*\s*,\s*)?"
    r"(?:please\s+)?(?:remind|tell)\s+me\s+(?:of\s+|about\s+|please\s+)?"
    r"(?:what|where|who|whom|how|why|which|whether|when)\b",
    re.IGNORECASE)
# Row FUN, S16 (December 16, 2026): "tell me about Ney" — the same imperative
# with a NAME for its complement drew "Marshal Ney awaits your command, but I
# cannot parse this order". Nobody is ordered by "tell me". The line must END
# at a name on the roster: "tell me about Ney and attack Mack" still carries
# an order, and "tell Ney to attack Mack" has no "me".
_TELL_ME_ABOUT_RE = re.compile(
    r"^\s*(?:please\s+)?(?:tell\s+me\s+(?:more\s+)?(?:about|of)|describe)\s+"
    r"(?:the\s+)?(?:" + HONORIFIC + r")?"
    r"(?P<who>[A-Za-z][\w'’-]*(?:\s+[A-Za-z][\w'’-]*){0,2})\s*[.!?]*\s*$",
    re.IGNORECASE)


def _tell_me_about_a_subject(text: str, subjects) -> bool:
    """Whether `text` is "tell me about <a name on the roster>" and no more."""
    about = _TELL_ME_ABOUT_RE.match(text or "")
    if not about or not subjects:
        return False
    who = about.group("who").strip().lower()
    return any(who == str(name).strip().lower() for name in subjects if name)


# ───────────────────────────────────────────────────────────────────────────
# SF5-RV13 (Score Finish Step 7, SF-CMD-2's head, October 4, 2026) — AN
# EMPHATIC ORDER IS AN ORDER. The Emperor's impatience is not a question:
# "attack, what are you waiting for", "hold, do as I say", "do what I say:
# attack". Measured on the shipped board with Ney's bad-odds interrupt
# pending, all four phrasings (with and without the "?") were answered "A
# question is not an answer" — SF5-X1's guard read the TAIL's mood — and on
# the general road "Ney, do as I say and attack Mack" got the desk's shrug.
# A CLOSED list of emphatic clauses, each a whole clause between separators,
# is removed before the question tests run — and only when what remains still
# carries an order verb, so a line that is ONLY the rhetoric ("what are you
# waiting for?") stays a question. The residue is then put through every
# question test: "should we attack, what are you waiting for" is still a
# question (CRT-3's rule — a real question never orders — is untouched).
# Lever down: the question tests read the whole line, as before.
# ───────────────────────────────────────────────────────────────────────────
AN_EMPHATIC_ORDER_IS_AN_ORDER = True
EMPHATIC_CLAUSES = (
    "what are you waiting for", "what're you waiting for",
    "what are we waiting for", "what're we waiting for",
    "do as i say", "do as i tell you", "do as you are told",
    "do as you're told", "do as you are bid", "do as you're bid",
    "do what i say", "do what i tell you",
    "that is an order", "that's an order", "this is an order",
    "i command it", "i order it",
)


def _emphasis_alternation() -> str:
    parts = []
    for phrase in sorted(EMPHATIC_CLAUSES, key=len, reverse=True):
        words = [re.escape(w).replace("'", "['’]") for w in phrase.split()]
        parts.append(r"\s+".join(words))
    return "|".join(parts)


_EMPHASIS_RE = re.compile(
    r"(?:^|[,;:.!?—–]|\band\b|(?<=\s)-+)\s*(?:" + _emphasis_alternation()
    + r")\s*(?:[,;:.!?—–]+|\band\b|-+|$)",
    re.IGNORECASE)


def strip_emphasis(text: str) -> str:
    """SF5-RV13: the line with its emphatic clauses removed, or the line
    unchanged when none is present or nothing ordered would remain."""
    raw = str(text or "")
    if not AN_EMPHATIC_ORDER_IS_AN_ORDER or not raw.strip():
        return raw
    residue, count = _EMPHASIS_RE.subn(", ", raw)
    if not count:
        return raw
    residue = re.sub(r"\s+", " ", residue)
    residue = re.sub(r"\s*(?:,\s*){2,}", ", ", residue)
    residue = re.sub(r"\s+([,;:.!?])", r"\1", residue)
    residue = residue.strip(" ,;:")
    if not residue or not order_after_address(residue):
        return raw
    return residue


# SF-CMD-1 W1 / CRT-9 (Oct 3, 2026): the natural leads — see `is_question`.
NATURAL_QUESTION_LEADS = True
# SF-CMD-1 W3: "could Ney please fortify" is an order (the subject arm).
A_PLEASE_IS_AN_ORDER = True
_PLEASE_AFTER_SUBJECT_RE = re.compile(
    r"^\s*(?:the\s+)?(?:" + HONORIFIC + r")?[A-Za-z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?\s+"
    r"(?:please|kindly)\b", re.IGNORECASE)
_BARE_CONTRACTION_LEAD_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|but\s+|ok(?:ay)?\s*,?\s*|well\s*,?\s*)?"
    r"(?:whats|wheres|whos|hows|whens|whys|whichs)\b", re.IGNORECASE)
_ANY_NEWS_LEAD_RE = re.compile(
    r"^\s*(?:is\s+there\s+)?any(?:thing)?\s+(?:new|news|word|letters?|envoys?|"
    r"messages?|dispatches?|developments?|reports?"
    # Row FUN, FUN-6 (S16-15, S16-16): "any forts in rhineland", "any threats"
    r"|forts?|fortress(?:es)?|fortifications?|threats?|dangers?)\b", re.IGNORECASE)
_CONDITIONAL_QUESTION_RE = re.compile(
    r"^\s*(?:if|when|once|should|suppose|supposing|say)\b[^,;]{2,80}[,;]\s*"
    r"(?:what|how|who|whom|where|which|why|would|will|can|could|should|is|are|do|does|"
    r"am|might|may)\b", re.IGNORECASE)


def is_question(command_text: str,
                subjects: Optional[Iterable[str]] = None) -> bool:
    """True for "how do I attack?" — a request for guidance, not an order.

    Requires an interrogative LEAD, so an order ADDRESSED to a marshal that
    merely ends in a question mark ("Ney, attack Mack?") stays an order.
    Beyond the lead it needs one more signal — a question mark, a first-person
    subject, or (for a WH-lead only) an auxiliary verb — so that "can you
    attack Mack", a polite order typed without punctuation, still marches.

    `subjects` (CX) is the live roster — marshals and known commanders. When
    it is given, a modal lead followed by one of those names is a question
    about a third party rather than an order to the person addressed:
    "can Ney attack Mack" asks; "can you attack Mack" commands. Omitted, the
    arm is dormant.

    ⚠ The arm read ONE token after the lead until CX-7, so a MULTI-WORD
    name could not reach it and "can Archduke Charles attack Mack" FOUGHT
    (measured, AP 4→3) while "can Mack attack Ney" asked — the names the
    game PRINTS being exactly the ones it could not see. It reads the whole
    opening run now.
    """
    text = (command_text or "").strip()
    # SF5-RV13: an emphatic clause is not the line's mood (see
    # `strip_emphasis`); the residue still passes every test below.
    if AN_EMPHATIC_ORDER_IS_AN_ORDER and text:
        text = strip_emphasis(text).strip()
    # CX: an UNADDRESSED line ending in a question mark is a question.
    # `retreat?` marched eight corps; `Ney, attack Mack?` keeps its order.
    if (text.endswith("?") and not _line_is_addressed(text, subjects) and not is_bare_end_turn(text)):
        return True
    # SF-CMD-1 W1 / CRT-9 (Oct 3, 2026): three leads the census found
    # falling to the order parser. (i) the contraction typed without its
    # apostrophe — "whats mack doing", "whats the best move" (read as a
    # MOVE and asked "which marshal?"); (ii) "any news from the courts" —
    # no lead, no auxiliary; (iii) a conditional whose MAIN clause is a
    # question — "if Ney attacks Mack, what are his chances" was refused as
    # a contingency. Each on the one lever.
    if NATURAL_QUESTION_LEADS and text:
        if _BARE_CONTRACTION_LEAD_RE.match(text):
            return True
        if _ANY_NEWS_LEAD_RE.match(text) and not _line_is_addressed(text, subjects):
            return True
        if _CONDITIONAL_QUESTION_RE.match(text):
            return True
    # CRT-3 (CXR1-4): a hedge is a question — "perhaps build ships" laid a
    # keel. Read before the lead: a hedge has none.
    if text and _HEDGE_LEAD_RE.match(text):
        return True
    # SRX-5 (SR-6a, Oct 2 2026): "remind me what the Russians demanded at
    # the table" / "tell me where Ney is" — an imperative whose object is
    # the SPEAKER and whose complement is a WH-clause asks a question; no
    # marshal is ordered by "tell me". Read before the lead (it has none).
    if TELL_ME_IS_A_QUESTION and text and _TELL_ME_RE.match(text):
        return True
    # Row FUN, S16: "tell me about Ney" — the same imperative, a name for its
    # complement (see `_TELL_ME_ABOUT_RE`).
    if TELL_ME_IS_A_QUESTION and text and _tell_me_about_a_subject(text, subjects):
        return True
    _lead_re = (_INTERROGATIVE_LEAD_RE)
    lead = _lead_re.match(text)
    if not text:
        return False
    if not lead:
        # CRT-3 (CXR1-5 / CXR1-N2): "hmm why not defend", "just wondering
        # why not retreat", "Ney why not attack Mack" — a leading run of up
        # to three non-order words hides the deliberative opener.
        return _leading_run_hides_a_question(text)
    lead_word = lead.group("lead").lower()
    if lead_word in _MODAL_LEADS:
        # FA slice 7 review round (R1-8 / R2-9): an English sentence that
        # OPENS with will/would/shall is a question — "will Ney attack
        # Mack", "shall we march", "would Davout hold?" — with ONE
        # exception, the polite imperative to the person addressed: "would
        # you march to Lorraine for me", "will you hold the line", "would
        # you have Ney attack Mack". The subject decides, not the
        # punctuation: measured, the "?"-or-first-person rule sent "Ney,
        # would you scout Swabia?" to the COMMAND REFERENCE and let "would
        # Ney attack Mack" (no "?") fight.
        return not _SECOND_PERSON_AFTER_LEAD_RE.match(text[lead.end("lead"):])
    # CX: the four leads no imperative can open are a question on their own.
    if lead_word in _SUBJECT_WH_WORDS:
        return True
    # CX: "what about …", "how about …", "is it time to …" — the deliberative
    # openers, read from the LEAD onward so an address never hides them.
    if _DELIBERATIVE_OPENER_RE.match(
            text[lead.start("lead"):]):
        return True
    if text.endswith("?") or _FIRST_PERSON_RE.search(text):
        return True
    rest = text[lead.end("lead"):]
    # CX: the subject decides. A modal lead naming a THIRD PARTY asks about
    # him; only the second person is a polite imperative.
    #
    # ⚠ The arm stands down when a COMMA and a further clause follow, because
    # that is the INVERTED CONDITIONAL and not a question: "Ney, should Mack
    # advance, fortify" means "if Mack advances, fortify" and must reach the
    # condition guard's refusal, which `test_parse_negation` pins. A question
    # of this shape does not carry a trailing main clause.
    # CRT-3 (CXR1-2): the arms stand down only before a clause that OPENS
    # with an order verb — the inverted conditional — never before a
    # vocative ("…, Berthier") or an aside ("…, tell me").
    if (lead_word in _NEVER_IMPERATIVE_LEADS and not _trailing_clause_stands_the_arm_down(rest)):
        return True
    if (lead_word not in _WH_WORDS and not _trailing_clause_stands_the_arm_down(rest)):
        subj = _SUBJECT_AFTER_LEAD_RE.match(rest)
        if subj:
            word = subj.group("subj").lower()
            if word in _THIRD_PERSON_SUBJECTS:
                return True
            if subjects and _names_a_subject(rest, subjects):
                # SF-CMD-1 W3 (Oct 3, 2026): "could Ney please fortify" —
                # a request made of a man by name with the word PLEASE
                # (or KINDLY) is a polite order, not a question about him;
                # "can Ney attack Mack" stays a question. No "?" either way.
                if (A_PLEASE_IS_AN_ORDER and not text.endswith("?")
                        and _PLEASE_AFTER_SUBJECT_RE.search(rest)):
                    return False
                return True
    if lead_word in _WH_WORDS:
        # "where's Ney" — the auxiliary is contracted onto the lead.
        if _CONTRACTED_AUX_RE.match(rest):
            return True
        # CRT-7 / DESK-14 (SR-3a part (ii), Sept 26 2026): "what happened
        # last turn" — a WH lead followed by a PAST-TENSE verb has no
        # auxiliary to find, and fell through to Berthier's raw shrug while
        # "what is the news" was routed. No imperative opens this way.
        if _PAST_TENSE_AFTER_WH_RE.match(rest):
            return True
    # SR session-exit residue F3 (Sept 26, 2026): "how long until the
    # armistice with Russia expires" and "what if Ney attacks Vienna". A
    # quantity "how" and a conjecture "what if" open no imperative and carry
    # no auxiliary: typed without the mark, the first fell to the order
    # parser's shrug and the second to the contingency refusal, while the same
    # line with a "?" reached the desk. Its own rule, deliberately outside
    # CX-1's block: this rule is not CX-1's.
    if (lead_word == "how" and _QUANTITY_AFTER_HOW_RE.match(rest)):
        return True
    if (lead_word == "what" and _CONJECTURE_AFTER_WHAT_RE.match(rest)):
        return True
    return lead_word in _WH_WORDS and bool(_AUXILIARY_RE.search(rest))


# CRT-7 / DESK-14: the past-tense verbs a WH-word question opens with and no
# auxiliary follows — "what happened", "what became of Ney", "what went
# wrong". A closed list: "what took Vienna" is an order-shaped sentence
# ("take Vienna") one word over and stays out.
_PAST_TENSE_AFTER_WH_RE = re.compile(
    r"^\s+(?:happened|occurred|became|befell|transpired|changed"
    r"|went\s+wrong|came\s+of)\b", re.IGNORECASE)

# SR session-exit residue F3: the quantity "how" ("how long", "how many",
# "how much", "how far", "how soon", "how often") and the conjecture "what
# if". A closed list, measured against the whole golden corpus: no row opens
# with either and expects an order.
_QUANTITY_AFTER_HOW_RE = re.compile(
    r"^\s+(?:long|many|much|far|soon|often)\b", re.IGNORECASE)
_CONJECTURE_AFTER_WHAT_RE = re.compile(r"^\s+if\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# "Did the guard leave anything to execute?"
# ---------------------------------------------------------------------------
# Words that cannot carry an order on their own. A residue of only these means
# the whole instruction lived inside the clause we just blanked.
_EMPTY_RESIDUE_WORDS = frozenset({
    "the", "and", "but", "for", "with", "your", "his", "her", "our", "their",
    "them", "they", "him", "she", "you", "sir", "sire", "please", "now",
    "then", "that", "this", "these", "those", "any", "all", "men", "troops",
    "marshal", "marshals", "general", "generals", "commander", "corps",
    "army", "not", "own", "are", "was", "were", "has", "have", "had",
    # every diplomat synonym that can route a command on its own
    "talleyrand", "diplomat", "envoy", "minister", "ambassador", "foreign",
})


def has_executable_residue(effective_text: str,
                           address_token: Optional[str] = None) -> bool:
    """True when blanked text still holds a word that could name an order.

    The address itself never counts — "Talleyrand," alone is not an
    instruction, which is why "Talleyrand, do not propose peace with Austria"
    must refuse rather than fall through to the bare-diplomat route and open
    the proposal nation-picker.
    """
    residue = (effective_text or "").lower()
    if address_token:
        residue = residue.replace(address_token.lower(), " ", 1)
    for word in re.findall(r"[a-z']{2,}", residue):
        if word not in _EMPTY_RESIDUE_WORDS:
            return True
    return False
