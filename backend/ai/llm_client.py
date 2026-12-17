"""
LLM Client for Project Sovereign
Handles both mock (free, instant) and real (LLM API) command parsing.

Phase 4: Provider abstraction for Anthropic/Groq swapping.

FLOW:
1. Fast parser (keyword matching) runs ALWAYS - instant, free
2. If confidence >= threshold OR mode == "mock" -> return fast result
3. If confidence < threshold AND mode == "live" AND game_state provided:
   a. Call LLM provider with prompt
   b. Validate LLM response
   c. If validation fails -> return fast result (safety net)
   d. Return validated LLM result

PHASE 5.2 STRATEGIC COMMANDS:
This file will receive STRATEGIC_KEYWORDS and CONDITION_PATTERNS dicts.
See docs/PHASE_5_2_IMPLEMENTATION_PLAN.md Section 6 for keywords to add:
- MOVE_TO: "march to", "advance to", "head to", etc.
- PURSUE: "pursue", "chase", "hunt", "follow", etc.
- HOLD: "hold", "defend", "guard", "protect", etc.
- SUPPORT: "support", "reinforce", "assist", etc.
"""

import os
import random
import re
import unicodedata

from backend.ai import parse_trace as _ptrace  # DD-0 S3: the parse trace (no-op outside a request)
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass as _dataclass, field as _field
from dotenv import load_dotenv

from .schemas import ParseResult
from .providers import get_provider, PROVIDERS
from .validation import validate_parse_result, NON_ORDER_ACTIONS
from .attack_vocabulary import mentions_attack
from .first_contact import THREE_DOORS, first_contact_route
from .recruit_arm import extract_requested_arm
from .clause_guards import HONORIFIC  # FA slice 7: ONE honorific
from .clause_guards import DESK_ADDRESS_RE as _DESK_ADDRESS_RE_SOURCE
from backend.utils.fuzzy_matcher import osa_distance_at_most
from .clause_guards import (
    address_governs_only_deferred_text,
    has_executable_residue,
    is_bare_end_turn,
    is_question,
    mentions_stand_down,
    strip_condition_clauses,
    strip_condition_clauses_with_handoff,
    strip_deferred_clauses,
    strip_negated_clauses,
    reason_clause_spans,
    strip_reason_clauses,
)
from backend.display_names import marshal_title, display_nation  # SF5-X3: the ONE style for a marshal in prose
from backend.errors import report

# Load environment variables
load_dotenv()

# =============================================================================
# CONFIGURATION
# =============================================================================

# Confidence threshold for LLM fallback.
# Below this, we try LLM (if in live mode) because fast parser isn't confident.
# 0.7 chosen because:
# - 0.9 default confidence from mock = "I matched keywords, looks good"
# - 0.7+ = "Fast parser found something reasonable"
# - <0.7 = "Fast parser is guessing, LLM might do better"
LLM_FALLBACK_CONFIDENCE_THRESHOLD = 0.7

# CR-2: an explicitly-addressed leading name that resolves to NOTHING we
# know drops the fast parse below the LLM-fallback threshold — the fast
# parser's 0.8 action-verb confidence otherwise cleared the 0.7 gate on
# "confidently wrong" parses and the LLM was never consulted (spec §1).
UNRESOLVED_ADDRESS_CONFIDENCE = 0.55

# CR-0: split camelCase scenario keys ("ArchdukeCharles") into typed forms
# ("archduke charles") for fast-parser name matching.
_CAMEL_SPLIT_RE = re.compile(r'(?<=[a-z])(?=[A-Z])')

# CR-2: leading comma-addressed token ("Murat, charge" / "Marshal Soult,
# hold") — shared with parser.py's addressed-token guard.
ADDRESS_TOKEN_RE = re.compile(
    r"^\s*(?:" + HONORIFIC + r")?([a-zA-Z][a-zA-Z'’-]*)\s*,", re.IGNORECASE)

# CR-2: leading comma-separated words that are NOT name attempts —
# interjections ("No, charge!"), collective addressees ("Cavalry,
# charge!"), and bare order verbs ("Attack, Ney!"). Kept consistent with
# the word-scan skip_words in parser.py — the two extraction layers must
# agree on what is not a name (adversarial-review fix: 'Cavalry, charge'
# and 'Marshal, charge' hard-errored while the word-scan skipped them).
ADDRESS_NON_NAME_WORDS = frozenset({
    # interjections / sentence lead-ins
    "no", "yes", "now", "well", "so", "ah", "oh", "sir", "sire", "men",
    "onward", "forward", "quick", "quickly", "hurry", "steady", "good",
    "excellent", "very", "again", "everyone", "everybody", "all",
    "anyone", "someone", "somebody", "alright", "ok",
    "okay", "right", "please", "soldiers", "troops", "army", "gentlemen",
    # collective / generic addressees — troop types and ranks, not names
    "cavalry", "infantry", "artillery", "horsemen", "riders", "foot",
    "guns", "guard", "guards", "marshal", "marshals", "general",
    "generals", "commander", "commanders",
    # FA slice 7: the chief of staff is the desk itself — "Berthier, status"
    # / "Berthier, where is Mack?" address nobody on the roster (measured:
    # "Marshal 'Berthier' not found").
    "berthier",
    # bare verbs that read as their own clause
    "attack", "move", "hold", "defend", "retreat", "scout", "charge",
    "halt", "stop", "cancel", "wait", "fire", "advance", "march",
    "fortify", "withdraw", "go", "run", "ride", "stand", "rally",
})

# The Cabinet's addressees: a sentence naming any of these is routed to the
# diplomatic parser whole (the "Route to diplomacy if addressed to
# Talleyrand" arm of the mock chain). CX-R1 reads the same tuple, so the
# executor's addressee rule accepts exactly the names the parser routes on.
DIPLOMAT_ADDRESS_NAMES = ("talleyrand", "diplomat", "envoy", "minister",
                          "foreign minister", "ambassador")

# CR-2: text immediately before a name that marks it as the OBJECT of a
# support-family verb ("support Ney", "move to reinforce Ney") — such a
# name is the supportee, never the executing marshal. Shared with
# parser.py's word-scan so the two extraction layers agree.
SUPPORT_OBJECT_PREFIX_RE = re.compile(
    r'\b(?:support|reinforce|assist|aid|bolster|join'
    r'|back\s+up|shore\s+up|rally\s+to|link\s+up\s+with|combine\s+with'
    r'|come\s+to\s+the\s+aid\s+of'
    # FA slice 7 review round (R1-7): the five plain verbs the SUPPORT arm
    # learned — without them "help Davout" bound DAVOUT as the executor.
    r'|help|go\s+help|cover|screen|shield)\s+(?:the\s+)?(?:marshals?\s+)?$',
    re.IGNORECASE)

# CR-2: start of a strategic condition clause — a name inside it is the
# condition marshal ("hold until Ney arrives"), never the executor.
CONDITION_CLAUSE_RE = re.compile(r'\buntil\b', re.IGNORECASE)

# ═══════════════════════════════════════════════════════════════════════
# FA slice 7 (Sept 4, 2026) — "the mock speaks plainly". Six rules:
#   FA-N8 / FA-N24: lay down / diversion anchor to the fleet;
#   FA-80: stay put / stand your ground / advance on / pull back / retire;
#   FA-D20: join / aid / help / protect <marshal> -> SUPPORT;
#   FA-80: one edit-distance-1 verb repair, re-entering once;
#   FA-D25: fact questions -> status, not the command reference;
#   FA-80 (c): the shrug's example enemy is at war with us.
# ═══════════════════════════════════════════════════════════════════════

_NAVAL_OBJECT_RE = re.compile(
    r"\blay down\b.{0,24}\b(?:ship|ships|keel|keels|hull|hulls|vessel|vessels"
    r"|frigate|frigates|sail|fleet)\b")
_DIVERSION_INSTRUMENT_RE = re.compile(
    r"\b(?:fleet|squadron|squadrons|navy|naval|admiralty|sail|sea|strait"
    r"|channel|blockade)\b")


def _lays_down_a_keel(command_lower: str) -> bool:
    """FA-N8: a bare `lay down` claimed ANY sentence for build_fleet — "lay
    down a pontoon bridge" spent 400g and an admin AP with no confirm. The
    verb now needs its object within 24 characters, as its sibling
    alternative ("build … ships", 20 characters) always did."""
    return bool(_NAVAL_OBJECT_RE.search(command_lower))


def _orders_the_diversion(command_lower: str) -> bool:
    """FA-N24: a bare `diversion` claimed any sentence for the once-per-war
    Grand Diversion — "Murat, mount a diversion on the left" opened the
    Admiralty quote and discarded Murat. The word now needs the instrument
    beside it, or one of the game's own two names for the errand."""
    if not re.search(r'\bdiversion\b', command_lower):
        return False
    return bool(_DIVERSION_INSTRUMENT_RE.search(command_lower)
                or "order the diversion" in command_lower
                or "grand diversion" in command_lower)


# FA slice 7: the chief of staff (or the sovereign's own title) addressed
# before a desk verb — "Berthier, status", "Sire, help". FA-R4 (slice 14)
# moved the pattern down into `clause_guards`, which the end-turn gate also
# needs and which this module already imports; the alias is kept so the
# desk routes below read the same as they always did.
_DESK_ADDRESS_RE = _DESK_ADDRESS_RE_SOURCE

# FA-S9-D1 (slice 14): "recall the fleet" / "recall the squadron to home
# waters" is a NAVAL posture order, not a marshal coming back from the
# desk. Measured before the guard: both parsed `recall_marshal`.
_RECALL_IS_NAVAL_RE = re.compile(
    r"\b(?:fleet|fleets|squadron|squadrons|ships?|navy|admiral)\b",
    re.IGNORECASE)

# S14E-X184 / S14E-X176 / S14E-X179: the PLURAL "marshals", with at most a
# count or an adjective between it and the verb, is the Marshalate's object -
# never a levy ("recruit two marshals" raised 3,000 infantry and spent 741
# gold; "recruit marshals" did the same). "recruit infantry for the marshals"
# (the marshals are a destination) and "marshals' regiments" (a possessive)
# are not matched.
_PLURAL_MARSHALS_ARE_THE_MARSHALATE_RE = re.compile(
    r"\b(?:recruit|raise|enlist|hire)\b\s+(?:(?:two|three|four|five|six|several|some|more|new|"
    r"another|additional|extra|fresh|further|other|any|good|able|capable|talented|young|"
    r"great|available|\d+)\s+){0,2}marshals\b(?!['’])", re.IGNORECASE)

# S14E-X192: "hire Grouchy as a marshal" / "recruit Grouchy as a marshal" -
# the NAME stands before "as (a) marshal", farther than the 12-character
# windows of the route (`\brecruit\b.{0,12}\bmarshal`, `\bhire\b.{0,12}...`)
# and of the `_rm` name read (`\bmarshal\s+<name>`) reach: "hire" parsed
# Unknown and "recruit / raise / enlist" raised a LEVY. The verb, the name,
# "as (a/the/our/my) (new) marshal" is the Marshalate's, read by the route
# AND the name extraction from this ONE pattern. A troop word is no candidate
# ("recruit infantry as a marshal" stays a levy) and a possessive is no title
# ("... as a marshal's escort"); the plural is X176's.
_NAME_AS_A_MARSHAL_RE = re.compile(
    r"\b(?:recruit|raise|enlist|hire)\s+(?:" + HONORIFIC + r")?"
    r"(?!(?:infantry|cavalry|artillery|men|troops|soldiers|levies|levy|reinforcements|"
    r"regiments|battalions|recruits|conscripts|horse|guns|cannon|replacements|guards)\b)"
    r"([a-z][a-z'-]+)\s+(?:as\s+(?:(?:a|an|the|our|my)\s+)?(?:new\s+)?marshal\b(?!['’])"
    # S14E-X163: the same man raised "to marshal" / "to the marshalate" / "for
    # the marshalate" (the line's END, so "to marshal Ney's corps" is no title):
    # "raise Grouchy to marshal" raised a LEVY.
    r"|(?:to|for)\s+(?:the\s+)?marshal(?:ate)?\s*[.!]*\s*$)",
    re.IGNORECASE)

# The STAND-STILL vocabulary, ONE source for the mock chain's wait arm AND
# the parser's sequential-split gate (`_STAND_FAST_FIRST_CLAUSE_RE`). R1-2:
# the slice taught "stay here" to the chain and not to the gate, so "Ney,
# stay here, then attack Mack" FOUGHT — the attack-on-arrival exemption kept
# the sentence whole and `attack` outranked the wait.
STAND_STILL_ALTERNATION = (
    r"wait|hold|halt|stand\s+fast|stand\s+(?:your\s+)?ground|stay\s+put"
    r"|stay\s+here|stay\s+where\s+you\s+are|remain"
    r"|rest\s+(?:your|the|his|our)\s+(?:men|troops|corps|army|horses)")
_STAY_PUT_RE = re.compile(
    r"\bstay\s+put\b|\bstay\s+where\s+you\s+are\b|\bstay\s+here\b"
    r"|\bstay\s+(?:in|at)\s+\w|\bremain\b"
    r"|\brest\s+(?:your|the|his|our)\s+(?:men|troops|corps|army|horses)\b"
    r"|\bstay\s*[.!]*\s*$")


def _mentions_stay_put(command_lower: str) -> bool:
    """FA-80: "stay put" / "stay where you are" / "remain in Rhineland" /
    "rest your men" — the plainest way to say WAIT, refused as Unknown."""
    return bool(_STAY_PUT_RE.search(command_lower))


_DESTINATION_PREPOSITION_RE = re.compile(r"\s+to(?:wards?)?\s+")
_TERMINAL_RETIRE_RE = re.compile(
    r"\bretire\b(?:\s+(?:now|at\s+once|immediately|in\s+good\s+order))?\s*[.!]*\s*$")


def _names_a_destination(command_lower: str) -> bool:
    """`to` / `toward` / `towards` — the review round (R1-14): "pull back
    towards Lorraine" was a −45% tactical retreat while "pull back to
    Lorraine" marched clean."""
    return bool(_DESTINATION_PREPOSITION_RE.search(command_lower))


def _mentions_plain_retreat(command_lower: str) -> bool:
    """FA-80: `pull back` / `retire` with no destination are the retreat
    verb; with a destination they are marches (the move list carries
    those). `retire` counts only in its TERMINAL form — the review round
    (R1-5) measured "retire Ney" retreating Ney at −45% for three turns,
    and "retire the guns" the same (R3-8)."""
    if _names_a_destination(command_lower):
        return False
    if "pull back" in command_lower:
        return True
    return bool(_TERMINAL_RETIRE_RE.search(command_lower)
                and not _mentions_pension(command_lower))


_PLAIN_MOVE_FORMS = [
    "advance on", "advance upon", "push on to", "push on toward",
    "push on towards", "pull back to", "pull back toward", "pull back towards",
    "retire to", "retire toward", "retire towards",
    "fall back toward", "fall back towards", "withdraw toward", "withdraw towards",
]
# "forward to" / "onward to" only where an ORDER stands — at the start, after
# the address, or after a connector (R3-8: "send the wounded forward to
# Paris" marched the corps).
_PLAIN_MOVE_LEAD_RE = re.compile(
    r"(?:^|[,;]\s*|\bthen\s+|\band\s+)"
    r"(?:(?:" + HONORIFIC + r")?[a-z][a-z'’-]*\s*,\s*)?"
    r"(?:onwards?|forward)\s+to\b")


def _plain_move_lead(command_lower: str) -> bool:
    return bool(_PLAIN_MOVE_LEAD_RE.search(command_lower))

_SUPPORT_VERBS_RE_SRC = (
    r"(?:join|link\s+up\s+with|aid|assist|bolster|come\s+to\s+the\s+aid\s+of"
    r"|go\s+help|help|back\s+up|rally\s+to|shore\s+up|combine\s+with"
    # AO (October 17, 2026): "follow <friend>" — the SUPPORT that stands.
    r"|follow)")
_GUARD_VERBS_RE_SRC = r"(?:guard|protect|cover|screen|shield)"


def _roster_alternation(player_marshals) -> str:
    patterns = sorted({p for p, _name in (player_marshals or [])},
                      key=len, reverse=True)
    return "|".join(re.escape(p) for p in patterns if p)


def _names_a_friendly_after(verbs_src: str, command_lower: str,
                            player_marshals) -> bool:
    alternation = _roster_alternation(player_marshals)
    if not alternation:
        return False
    return bool(re.search(
        r"\b" + verbs_src + r"\s+(?:" + HONORIFIC + r")?(?:" + alternation + r")\b",
        command_lower))


def _guards_a_friendly_marshal(command_lower: str, player_marshals) -> bool:
    """FA-D20: "protect Davout" / "guard Davout" name a MAN of our own army —
    that is SUPPORT (the strategic parser upgrades), not a 2-AP HOLD "at"
    him. "protect Rhineland" keeps HOLD; "cover the retreat" stays Unknown."""
    return _names_a_friendly_after(_GUARD_VERBS_RE_SRC, command_lower, player_marshals)


def _follows_an_enemy(command_lower: str, game_state) -> bool:
    """AO (October 17, 2026): "follow <enemy>" — the chase (PURSUE). The
    strategic parser converts the SUPPORT reading of `follow` to PURSUE when
    the man named is a foe; this arm gives the mock chain the base action."""
    if "follow" not in command_lower:
        return False
    names = [str(n).lower() for n in (_askable_enemy_names(game_state) or []) if n]
    if not names:
        return False
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return bool(re.search(
        r"\bfollow\s+(?:" + HONORIFIC + r")?(?:" + alternation + r")\b", command_lower))


def _supports_a_friendly_marshal(command_lower: str, player_marshals) -> bool:
    """FA-D20: the strategic parser has known join / link up with / aid /
    assist / bolster / come to the aid of as SUPPORT since Phase 5; the mock
    chain only ever fired on reinforce/support, so every one of them was
    "Unknown action". Object REQUIRED — a friendly marshal must follow — so
    "join forces with Saxony" and a bare "help" keep their own routes."""
    return _names_a_friendly_after(_SUPPORT_VERBS_RE_SRC, command_lower, player_marshals)


# DD0-15 (S4 part 3): the three-letter telegraph typos the OSA floor cannot
# reach — a closed table, each a deletion of ONE order verb and no word.
_SHORT_TYPO_TABLE = {"mve": "move", "mov": "move", "hld": "hold", "atk": "attack", "atack": "attack",
                     # row PW part 2: the first playtest's own slip, two edits from the verb
                     "tatck": "attack"}
_TYPO_VERBS = ("attack", "move", "march", "scout", "defend", "hold", "retreat",
               "fortify", "recruit", "bombard",
               # DD0-9 (October 10, 2026): "davout suport ney"
               "support", "pursue")
# Real words one slip away from a verb — never "repaired" into one. The
# review round (R1-3) measured ten more that the first list missed.
_TYPO_STOPLIST = frozenset({
    "hole", "holy", "hood", "hook", "host", "home", "hold", "mole", "mode",
    "more", "mote", "move", "scot", "scour", "scoot", "stout", "shout",
    "attach", "attic", "hoard", "board", "march", "marsh", "harsh",
    "recruits", "recruited", "defends", "defended", "moves", "moved", "holds",
    "attacks", "attacked", "scouts", "scouted", "marches", "marched",
    "held", "depend", "match", "movie", "mover", "mope", "spout", "snout",
    "hoed", "holt", "moved", "retreats", "retreated", "forty", "fortune",
    "bombast", "recount", "hound", "mount", "mould", "molt", "hilt", "halt",
    "hood", "hoot", "boot", "sold", "told", "cold", "fold", "gold",
    # Row PW part 2, the review: the first-letter rule's own real words — every
    # English word one edit ON the first letter from a verb of five letters or
    # more (the letter dropped, another in its place, one set before it).
    "arch", "larch", "parch", "mortify", "lombard", "pretreat",
})
# Where an ORDER VERB stands: the first word of the sentence, the first word
# after a leading address ("Ney, …"), and the first word after a clause
# connector. A slip anywhere else is a noun, not a verb (R1-3: "the line
# held", "we depend on you" were being read as orders).
_VERB_POSITION_RE = re.compile(
    # DD-0 S4 (the ledger's "someone attcak Mack" / "everyone reterat";
    # SFR-H3's "Tell Massena to fortfy"): the verb after a collective
    # address and after "tell / order / have / get / ask <Name> to". These
    # alternatives stand FIRST: at the head of the line the bare `^` would
    # otherwise win and read the collective word as the verb.
    r"(?:^\s*(?:someone|somebody|anyone|everyone|everybody|all\s+of\s+you|all)\s+"
    r"|^\s*(?:tell|order|have|get|ask|instruct)\s+(?:" + HONORIFIC + r")?[A-Za-z][A-Za-z'’-]*\s+to\s+"
    r"|^|,\s*then\s+|\bthen\s+|;\s*|\band\s+|\bplease\s+)"
    r"(?:(?:" + HONORIFIC + r")?[A-Za-z][A-Za-z'’-]*\s*,\s*)?"
    r"(?P<verb>[A-Za-z][A-Za-z'’-]*)", re.IGNORECASE)


def _verb_for_typo(low: str, known) -> Optional[str]:
    """The ONE order verb a mistyped token stands for, or None: the closed
    table of telegraph typos; one edit (transposition-aware) with the verb's
    own first letter; or — row PW part 2, the first playtest's "ney ttack
    vienna" — one edit that falls ON the first letter of a verb of five
    letters or more, where no same-letter verb fits. A roster, province or
    nation form, a verb already and a stoplisted real word are never read."""
    if low in _SHORT_TYPO_TABLE and low not in known:
        return _SHORT_TYPO_TABLE[low]
    if (len(low) < 4 or low in ADDRESS_NON_NAME_WORDS or low in known
            or low in _TYPO_VERBS or low in _TYPO_STOPLIST):
        return None
    hits = [v for v in _TYPO_VERBS if v[0] == low[0] and osa_distance_at_most(low, v, 1)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        slipped = [v for v in _TYPO_VERBS
                   if len(v) >= 5 and v[0] != low[0] and osa_distance_at_most(low, v, 1)]
        if len(slipped) == 1:
            return slipped[0]
    return None


def repair_leading_verb_typo(command_text: str, game_state: Optional[Dict]):
    """FA-80 (as rebuilt by the review round, R1-1): ONE edit-distance-1,
    transposition-aware repair of ONE token in ORDER-VERB position, applied
    BEFORE the parser reads the sentence — so the sequential split, the
    keyword chain, the strategic layer and the carryover all read the same
    repaired text. The token must be no roster, province or nation form, no
    verb already, and not a real word in the stoplist. Returns
    (repaired_text, note) or (None, None)."""
    text = command_text or ""
    known = set()
    for key in ("marshals", "enemies", "map_data"):
        for name in _game_state_dict(game_state, key):
            for pattern in _name_match_patterns(name):
                known.update(pattern.split())
    for nation in _extract_known_nations(game_state):
        known.update(str(nation).lower().split())
    for match in _VERB_POSITION_RE.finditer(text):
        token = match.group("verb")
        low = token.lower()
        # DD0-15 (S4 part 3): "mve murat to rhineland" — the three-letter
        # telegraph typos, a closed table under the four-letter floor.
        # (Row PW part 2: the reading is `_verb_for_typo`'s, for both arms.)
        verb = _verb_for_typo(low, known)
        if verb:
            start, end = match.span("verb")
            return text[:start] + verb + text[end:], f"(Berthier read '{token}' as '{verb}'.)"
    # SF-CMD-1 (ii), the fresh census (Oct 3, 2026): the verb after an
    # UNMARKED address — "Ney attak Mack" (CX-R1 reads the name at the head
    # as the address; the typo sits one token in).
    roster = {p.lower() for name in _game_state_dict(game_state, "marshals")
              for p in _name_match_patterns(name)} | {
        str(name).lower() for name in _game_state_dict(game_state, "marshals")}
    m = re.match(r"^\s*(?:" + HONORIFIC + r")?(?P<name>[A-Za-z][\w'’-]*)\s+(?P<verb>[A-Za-z]{4,})\b", text)
    if m and m.group("name").lower() in roster:
        verb = _verb_for_typo(m.group("verb").lower(), known)
        if verb:
            start, end = m.span("verb")
            return text[:start] + verb + text[end:], f"(Berthier read '{m.group('verb')}' as '{verb}'.)"
    return None, None


def _askable_enemy_names(game_state: Optional[Dict]):
    """Every enemy commander the player can NAME. Naming him is not a fog
    secret the game keeps — the pre-slice `pursue <unseen>` already answered
    "No intelligence on X's position" (existence inferred); his POSITION is
    the fogged half, and the desk answers it honestly ("no word of Kutuzov's
    whereabouts"). The review round (R2-10) corrected the first docstring's
    claim that the ledger prints a court's roster — it does not; the
    ledger's intel tab is fog-filtered. The fallen are askable too (a seen
    tombstone answers). Cold parses without a world keep the fog-filtered
    dict."""
    world = (game_state or {}).get("world")
    if world is None:
        return list(_game_state_dict(game_state, "enemies"))
    try:
        player = world.player_nation
        names = [m.name for m in world.marshals.values() if m.nation != player]
        names.extend(
            name for name, tomb in (getattr(world, "fallen_marshals", None) or {}).items()
            if (tomb or {}).get("nation") != player)
        return names
    except Exception as exc:
        report(exc, "llm_client._askable_enemy_names: world.player_nation")
        return list(_game_state_dict(game_state, "enemies"))


def foe_names_for_guards(game_state: Optional[Dict] = None,
                         names=None, text: Optional[str] = None) -> List[str]:
    """CRT-1: every enemy commander the sentence may name as the SUBJECT of a
    reason clause — the roster KEYS and the forms the game PRINTS.

    The roster holds `ArchdukeCharles`; the player types the name the map
    and every dispatch print, "Archduke Charles". Measured with the keys
    alone handed to `strip_reason_clauses`: `Ney, retreat, Archduke Charles
    is attacking` ATTACKED him while `Ney, retreat, Mack is attacking`
    retreated — the CX-7 through-line one guard over. Both registers go in,
    supplied by R7's own chokepoint. ``names`` overrides the roster read
    (the parser's fuzzy scan already holds one).

    UI6-X10: with ``text`` (the sentence the guard will read), the subjects
    of ITS reason clauses that no foe roster holds ride along too
    (`reason_subjects_in`) — every reader of the sentence (the mock chain,
    the parser's word scan, the strategic layer) hands the same text, so
    all three blank the same clause."""
    base = list(names) if names is not None else list(
        _askable_enemy_names(game_state) or [])
    from backend.display_names import humanize_entity_name
    out: List[str] = []
    seen = set()
    for name in base:
        for form in (str(name), humanize_entity_name(str(name)),
                     *_name_match_patterns(str(name))):
            key = form.strip().lower()
            if key and key not in seen:
                seen.add(key)
                out.append(form.strip())
    if text:
        for subject in reason_subjects_in(text, game_state, foes=out):
            key = subject.lower()
            if key not in seen:
                seen.add(key)
                out.append(subject)
    return out


# UI6-X10 (Session UI-6, November 13, 2026): "Ney, retreat, Zorglub is
# attacking" FOUGHT — a battle at Swabia, an action spent — because a reason
# clause was blanked only when its subject was a pronoun, "the <party>" or a
# foe on the roster, so a name on NO roster kept its clause and the mock
# chain read the clause's verb as OUR order. Measured on the same board: a
# friend ("Ney, retreat, Davout is attacking"), a province ("…, Swabia is
# attacked"), a thing ("…, the bridge is under attack") and the subordinate
# form ("Ney, retreat as Zorglub attacks") all fought too. CRT-1's rule is the
# reason is not the order — WHATEVER its subject. A clause is a report when
# its predicate is one: an auxiliary and a verb, or a hostile verb INFLECTED
# ("attacks", "attacked", "attacking") — never the bare imperative, which is
# an order to a man ("…, Zorglub attack Mack" stays the unbound address's).
_REASON_SUBJECT_SCAN_RE = re.compile(
    r"(?P<lead>\b(?:as|because|since|now\s+that|seeing\s+(?:that|as)"
    r"|given\s+that|considering\s+that)\s+|,\s*"
    r"|\b(?:so|for|now|seeing|given|considering)\s+(?=(?-i:[A-Z])))"   # a NAME follows ("for three turns" is no reason)
    r"(?P<article>the\s+)?(?:" + HONORIFIC + r")?"
    r"(?P<subj>[A-Za-z][\w'’-]*?)(?:['’]s\s+\w+)?\s+"
    r"(?P<pred>(?:is|are|was|were|will|shall|would|could|might|may|has|have|had)"
    r"\s+(?:not\s+|n[o']t\s+)?\w+|[A-Za-z]+)\b",
    re.IGNORECASE)
# The words that open a clause without naming anyone (a pronoun, a deictic,
# the expletive "it"/"there", "now is the time to …", a quantifier).
_NOT_A_REASON_SUBJECT = frozenset({
    "i", "me", "my", "we", "us", "our", "you", "your", "he", "him", "his",
    "she", "her", "they", "them", "their", "it", "its", "this", "that",
    "these", "those", "there", "here", "now", "then", "today", "tonight",
    "tomorrow", "time", "what", "which", "who", "whom", "whose", "where",
    "when", "why", "how", "all", "everything", "everyone", "everybody",
    "nothing", "nobody", "something", "someone", "somebody", "anything",
    "anyone", "anybody", "one", "none", "each", "both", "either", "neither",
    "sire", "please", "so", "and", "or", "but", "if", "unless", "until",
    "till", "while", "once", "as", "because", "since", "though", "although",
    "yes", "no", "not", "never", "again", "also", "just", "only", "still",
    "even", "let",
    # a preposition heads no subject ("Ney, without attacking, move …")
    "without", "with", "after", "before", "during", "despite", "against",
    "toward", "towards", "into", "onto", "upon", "over", "under", "behind",
    "beyond", "near", "from", "for", "of", "at", "in", "on", "by", "to", "via",
    "lest", "whilst", "whether", "than",
})
_ANTECEDENT_RE = re.compile(r"\b(?:him|her|it|them|there|his|its|their)\b", re.IGNORECASE)
_INFINITIVE_RE = re.compile(r"\bto\s+[a-z]", re.IGNORECASE)


def _inflected_hostile_verb(word: str) -> bool:
    """`word` is a hostile verb of the CRT-1 list INFLECTED ("attacks",
    "attacked", "attacking", "rallies") — a report, never the imperative."""
    from .clause_guards import _HOSTILE_VERB
    bare = re.sub(r"\(\?:ies\|y\|s\|es\|ed\|ing\)\?$", "", _HOSTILE_VERB)
    if bare == _HOSTILE_VERB:      # the list changed shape: claim nothing
        return False
    return bool(re.fullmatch(r"(?:" + bare + r")(?:ies|s|es|ed|ing)", word or "", re.IGNORECASE))


def reason_subjects_in(text: str, game_state: Optional[Dict] = None,
                       foes=()) -> List[str]:
    """UI6-X10 — the SUBJECTS of the third-party reason clauses in ``text``
    that the foe roster (``foes``) does not hold, for `strip_reason_clauses`
    to blank by the same rule it blanks a foe's. PURE.

    * Beside an order of ours, any subject — a name on no roster, a friend,
      a province, a court, a thing ("the bridge") — save a name the board
      knows that a pronoun behind the clause may stand for ("Davout, Ney is
      attacking Mack, support him" keeps its antecedent).
    * A line that is ONLY the report (no order of ours beside it) is refused
      by the guard, its clause quoted — unless the clause carries the order
      itself in an infinitive and its subject is no capitalised name ("Ney,
      the time has come to attack Mack", "orders are to attack Mack").
    * Never an order verb ("Lannes, keep falling back"), a pronoun or deictic
      (`_NOT_A_REASON_SUBJECT`), the addressee, or a bare imperative
      predicate ("…, Zorglub attack Mack" is an order to a man)."""
    if not text:
        return []
    from .clause_guards import REASON_END_RE as _CLAUSE_END_RE, order_verb_re
    world = (game_state or {}).get("world") if isinstance(game_state, dict) else None
    foe_forms = {str(f).strip().lower() for f in (foes or ()) if f}
    known_cache: List[set] = []

    def _known() -> set:
        """The names the board knows besides its foes (our marshals, the
        provinces, the courts) — read only when a clause needs it (once per
        typed line at most; most lines carry no reason clause)."""
        if known_cache:
            return known_cache[0]
        known = set()
        for key in ("marshals", "map_data"):
            for name in _game_state_dict(game_state, key):
                known.update(p.lower() for p in _name_match_patterns(str(name)))
                known.add(str(name).lower())
        if world is not None:
            try:
                for marshal in world.get_player_marshals():
                    known.update(p.lower() for p in _name_match_patterns(marshal.name))
                known.update(str(r).lower() for r in (getattr(world, "regions", None) or {}))
            except Exception as exc:
                report(exc, "llm_client.reason_subjects_in: the world's rosters")
        known.update(_extract_known_nations(game_state).keys())
        known_cache.append(known)
        return known

    address = ADDRESS_TOKEN_RE.match(text)
    addressee = address.group(1).lower() if address else ""
    out: List[str] = []
    pos = 0
    while pos < len(text):
        m = _REASON_SUBJECT_SCAN_RE.search(text, pos)
        if m is None:
            break
        pos = m.start() + 1        # leads may overlap ("retreat as Zorglub …")
        subj = re.sub(r"['’]s$", "", m.group("subj"))
        low = subj.lower()
        pred = m.group("pred")
        if " " not in pred.strip() and not _inflected_hostile_verb(pred):
            continue
        if (not low or low in _NOT_A_REASON_SUBJECT or low == addressee
                or low in foe_forms or subj in out
                # an order verb is the order, never the clause's subject:
                # "Lannes, keep falling back", "Ney, start attacking"
                or order_verb_re().fullmatch(subj)):
            continue
        end = _CLAUSE_END_RE.search(text, m.end("subj"))
        clause_end = end.start() if end else len(text)
        residue = text[:m.start()] + " " * (clause_end - m.start()) + text[clause_end:]
        has_order = bool(order_verb_re().search(residue))
        article = bool(m.group("article"))
        if has_order:
            # Beside an order of ours: a name the board knows may be the
            # antecedent of a pronoun behind the clause — then it stays.
            if (not article and low in _known()
                    and _ANTECEDENT_RE.search(text[clause_end:])):
                continue
        else:
            # The line was only this report: the guard refuses it, quoted —
            # unless the clause carries the order itself ("the time has come
            # to attack Mack"); a capitalised name inside the line is a man.
            proper = subj[:1].isupper() and m.start() > 0 and not article
            if not proper and _INFINITIVE_RE.search(text[m.start():clause_end]):
                continue
        out.append(subj)
    return out


_REASON_LEAD_RE = re.compile(
    r"^\s*(?:(?:as|because|since|now\s+that|seeing\s+(?:that|as)|while|when)\s+)?"
    r"(?:the\s+)?(?:" + HONORIFIC + r")?", re.IGNORECASE)
_ENEMY_PRONOUNS = frozenset({"he", "she", "they", "it", "him", "them", "enemy",
                             "enemies", "foe", "foes", "the enemy"})


def reason_clause_subject(clause: str, world) -> Tuple[str, str]:
    """UI6-X18 (Session UI-6, November 13, 2026): what a refused reason
    clause is ABOUT, as ``(kind, shown)`` — so the refusal says what is true
    of its subject. "Ney, Davout is attacking" was answered "You have told
    me what the enemy is about" of one of our own marshals; "Swabia is
    attacked" and "the bridge is under attack" were "the enemy" too.

    * ``("enemy", "")``      — a pronoun or "the enemy", a court at war with
      us (its demonym: "the Austrians"), or a commander of one (in sight or
      not — his name is public; nothing of where he stands is read);
    * ``("friend", name)``   — one of our own marshals;
    * ``("commander", name)`` — a foreign commander of a court at peace;
    * ``("court", name)``    — a court at peace with us;
    * ``("province", name)`` — a province of the map;
    * ``("thing", "")``      — anything else (an object, a name on no roster).
    PURE."""
    from backend.display_names import humanize_entity_name
    text = _REASON_LEAD_RE.sub("", str(clause or ""), count=1)
    words = re.findall(r"[A-Za-z][\w'’-]*", text)
    words = [re.sub(r"['’]s$", "", w) for w in words]
    if not words or world is None:
        return ("enemy", "") if words and words[0].lower() in _ENEMY_PRONOUNS else ("thing", "")
    if words[0].lower() in _ENEMY_PRONOUNS:
        return "enemy", ""
    player = getattr(world, "player_nation", None)

    def _at_war(nation) -> bool:
        try:
            return bool(nation and player and world.is_at_war(player, nation))
        except Exception as exc:
            report(exc, "llm_client.reason_clause_subject: world.is_at_war")
            return False

    marshal_forms: Dict[str, object] = {}
    for m in (getattr(world, "marshals", None) or {}).values():
        for form in _name_match_patterns(str(m.name)):
            marshal_forms.setdefault(form, m)
    region_forms = {}
    for r in (getattr(world, "regions", None) or {}):
        for form in _name_match_patterns(str(r)):
            region_forms.setdefault(form, r)
    from backend.ai.strategic_parser import demonym_to_nation
    from backend.ai.nation_names import resolve_typed_nation
    for k in range(min(4, len(words)), 0, -1):
        span = " ".join(words[:k]).lower()
        man = marshal_forms.get(span)
        if man is not None:
            if getattr(man, "nation", None) == player:
                return "friend", humanize_entity_name(man.name)
            if _at_war(man.nation):
                return "enemy", ""
            return "commander", humanize_entity_name(man.name)
        if span in region_forms:
            return "province", humanize_entity_name(region_forms[span])
        nation = None
        try:
            nation = resolve_typed_nation(span, world) or demonym_to_nation(span, world)
        except Exception as exc:
            report(exc, "llm_client.reason_clause_subject: the court")
        if nation and nation != player:
            if _at_war(nation):
                return "enemy", ""
            from backend.game_logic.formations import formed_display_name
            return "court", formed_display_name(world, nation)
    return "thing", ""


def _hostile_first(game_state: Optional[Dict], enemy_names):
    """FA-80 (c): the shrug proposed attacking enemies[0] — Deroy of Bavaria
    on the 1805 boot, a court France is NOT at war with (measured: 2 of 12
    shrugs). Narrowed to the AT-WAR, fog-visible roster when the world rides
    game_state; cold-parse fixtures (no world) keep the first name."""
    world = (game_state or {}).get("world")
    if world is None or not enemy_names:
        return enemy_names
    try:
        hostile = {m.name for m in world.get_hostile_marshals(world.player_nation)}
    except Exception as exc:
        report(exc, "llm_client._hostile_first: world.get_hostile_marshals")
        return enemy_names
    from backend.display_names import humanize_entity_name
    at_war = [humanize_entity_name(n) for n in enemy_names if n in hostile]
    return at_war or ["the enemy"]

# Aug 30, 2026 review: a PURPOSE infinitive is a "to" that no destination
# follows — "move to Venetia TO CUT THEM OFF". The Sweep-5 destination
# fallback keeps the LAST preposition (correct for the leading infinitive in
# "I would like TO MOVE to Alsace"), and with no arm for the purpose "to" the
# phantom "Cut Them Off" beat the province the player actually typed, so the
# reply never even named Venetia. One list serves both halves: prepositions
# introducing one of these verbs are skipped as anchors, and the same shape is
# cut off the tail of an earlier anchor's phrase.
_PURPOSE_VERBS = (
    r"cut|cover|block|secure|take|hold|support|reinforce|protect|defend|join"
    r"|help|aid|stop|prevent|relieve|screen|threaten|flank|harass|pursue"
    r"|chase|intercept|guard|watch|scout|probe|seize|capture|destroy|crush"
    r"|engage|meet|link|keep|deny|delay|draw|force|encircle|surround"
    r"|outflank|march|move|attack|advance|retreat|fall|strike|save|rescue"
    r"|close|finish|press|push|drive|clear|retake|recapture|reclaim|besiege"
    r"|storm|bombard|raid|blockade|occupy|garrison|fortify|entrench|rest"
    r"|refit|resupply|escape|evade|avoid|shield|anchor|be|make|give|open"
    r"|reach|hunt|find|catch|bring|put|set|guard"
)
PURPOSE_INFINITIVE_RE = re.compile(
    r"\bto\s+(?:" + _PURPOSE_VERBS + r")\b", re.IGNORECASE)

# Aug 30, 2026 review: "pass" is the turn-passing VERB, but a determiner or a
# modifier in front of it makes it the NOUN — a mountain pass, the Brenner
# pass. The fixed lookbehinds this replaces covered only "the/a/this/that
# pass", so "Ney, hold the mountain pass" fired WAIT (and then died as a HOLD
# on the phantom province "Mountain Pass"): a plain defensive order refused
# with a destination complaint. Any hold-family verb in the sentence is the
# second tell — an order that already says "hold"/"guard"/"defend" is not a
# request to pass the turn.
PASS_AS_NOUN_RE = re.compile(
    r"\b(?:the|a|an|this|that|these|those|his|her|its|their|our|your|every"
    r"|each|[a-z]+'s)\s+(?:[a-z'\-]+\s+){0,2}pass(?:es)?\b"
    r"|\b(?:hold|guard|defend|secure|watch|block|seize|take|storm|force"
    r"|fortify|garrison)\b[^.!?]*\bpass(?:es)?\b",
    re.IGNORECASE)


def _name_match_patterns(name: str) -> List[str]:
    """Lowercase match patterns for a roster name: a space-split alias for
    camelCase keys ('attack archduke charles' finds ArchdukeCharles) and a
    space-for-hyphen alias ('move to franche comte' finds Franche-Comte).

    Public alias `name_match_patterns` below — NPC-1 needs the same two
    registers in `main.py`'s interrupt-routing guard, and a second copy is
    exactly how that guard came to read one register while the game printed
    the other.
    """
    patterns = [name.lower()]
    spaced = _CAMEL_SPLIT_RE.sub(' ', name).lower()
    if spaced != patterns[0]:
        patterns.append(spaced)
    dehyphenated = patterns[0].replace('-', ' ')
    if dehyphenated != patterns[0]:
        patterns.append(dehyphenated)
    return patterns


# NPC-1: the public name. `delegation.py` already imports `unique_name_tokens`
# publicly for the same single-source reason.
name_match_patterns = _name_match_patterns


def unique_name_tokens(names) -> Dict[str, str]:
    """Map each single-word token that identifies EXACTLY ONE candidate to that
    candidate's canonical key. Tokens shorter than 4 characters are ignored.

    People address a general by his last name. "Ney, attack Charles" and
    "Ney, deal with Charles" both meant ArchdukeCharles, and neither resolved —
    the full-name patterns only cover "archdukecharles" / "archduke charles".

    The uniqueness gate is the whole safety argument, so it is computed over the
    candidate SET, never per name: "charles" and "john" identify exactly one
    Archduke each and are admitted, while "archduke" belongs to BOTH and is
    dropped. A shared token keeps today's behavior (no match, and the caller
    asks) rather than silently picking one of two real armies to attack.

    Only the FINAL word of a name is offered — the surname, never a leading
    title. That restriction is load-bearing, and the golden corpus caught its
    absence: ArchdukeCharles is fogged at the 1805 boot, which left "archduke"
    uniquely owned by ArchdukeJohn among the VISIBLE enemies, so
    "attack archduke charles" resolved to the wrong Archduke. Titles identify a
    rank, not a man; surnames identify a man.

    Single source: delegation._resolve_target consumes this too, so the CR-5
    delegation ASK and the fast parser cannot drift on who "Charles" is — the
    exact class of three-way divergence that made the July 18 report possible.
    """
    owners: Dict[str, set] = {}
    for name in names:
        if not name:
            continue
        spaced = _CAMEL_SPLIT_RE.sub(' ', str(name)).replace('-', ' ').lower()
        tokens = re.findall(r"[a-z']+", spaced)
        if not tokens:
            continue
        surname = tokens[-1]
        if len(surname) >= 4:
            owners.setdefault(surname, set()).add(name)
    return {token: next(iter(holders))
            for token, holders in owners.items() if len(holders) == 1}


# ═══════════════════════════════════════════════════════════════════════
# CRT-2 / CQ-29 (Score Mandate Chunk 3, SR-3b, September 26, 2026). A typed,
# accented `Franche-Comté` never matched the registry key `Franche-Comte` in
# the fast parser's name matcher, so `recruit infantry in Franche-Comté` lost
# its province and was raised at the CAPITAL (and `build … in Franche-Comté`
# answered "Specify a region"), while the march road — whose phrase reaches
# the executor's region matcher — resolved it. The name matcher reads both
# sides with their accents folded, one character for one character, so the
# position-aware scoring below is untouched. The rule: accents never hide a
# name.


def fold_accents(text: str) -> str:
    """`text` with each accented Latin letter replaced by its base letter —
    ONE character for ONE character, so every index into the folded string
    is an index into the original. Characters with no base-letter
    decomposition (ß, æ, ø, the dashes) are kept as they are."""
    if not text:
        return text
    out = []
    for ch in text:
        if ord(ch) < 128:
            out.append(ch)
            continue
        decomposed = unicodedata.normalize("NFKD", ch)
        base = decomposed[:1]
        if (base and ord(base) < 128
                and all(unicodedata.combining(c) for c in decomposed[1:])):
            out.append(base)
        else:
            out.append(ch)
    return "".join(out)


# CRT-2 / CQ-29 (b): A NAMED PROVINCE IS NEVER REPLACED. `recruit infantry in
# Swabbia` (one typed letter) and `in Atlantis` (no such place) became a bare
# `recruit infantry` and were raised AT THE CAPITAL and charged — measured with
# Soult stood at Paris and 20,000 gold: "Soult recruits 10,000 infantry
# (nearest to capital) - Cost: 654 gold" for all of them, while `recruit
# infantry in Swabia` — the province the typo meant — is refused ("We do not
# control Swabia"). The mock matched a province only by its exact name, so the
# executor's no-location branch could not tell "no province named" from "a
# province named that did not resolve". The spoken ground is now KEPT for the
# three verbs that take one (recruit / build / repair), exactly as Sweep-5 kept
# the march's destination, so the executor's region matcher owns the verdict.
# A manner or a generic place ("at once", "in haste", "in the capital") is not
# a province and is never kept. The rule: a named ground is kept.
_NAMED_GROUND_VERBS = frozenset({"recruit", "build", "repair"})
_GROUND_PLACE_AND_TAIL = (
    r"(?:the\s+)?"
    r"(?P<place>[^\W\d_][\w'\-]*(?:\s+[^\W\d_][\w'\-]*){0,2}?)"
    # A comma ends the place ("… in Swabbia, Sire"), as does a clause word —
    # including a further "in" / "at", so "in Swabbia at once" keeps Swabbia.
    r"(?:\s*,.*|\s+(?:for|with|under|by|to|and|then|using|from|so|because|if"
    r"|when|once|before|after|immediately|now|today|please|this|next"
    r"|in|at|on|near|toward|towards)\b.*)?"
    r"[.!?]?\s*$")
_NAMED_GROUND_RE = re.compile(r"(?:in|at)\s+" + _GROUND_PLACE_AND_TAIL,
                              re.IGNORECASE)
# `repair <province>` is the repair verb's own example form ("repair
# Paris"): its ground is the direct OBJECT. Read only when no "in" / "at"
# names a place, and never when the object is the thing mended.
_REPAIR_OBJECT_RE = re.compile(r"repair\s+" + _GROUND_PLACE_AND_TAIL,
                               re.IGNORECASE)
_REPAIR_OBJECT_WORDS = frozenset({
    "damage", "damages", "war", "wars", "harm", "ruin", "ruins", "works",
    "fort", "forts", "fortress", "fortification", "fortifications",
    "depot", "depots", "supply", "supplies", "wall", "walls", "market",
    "markets", "stable", "stables", "watchtower", "watchtowers", "tower",
    "towers", "training", "ground", "grounds", "building", "buildings",
    "road", "roads", "bridge", "bridges", "everything", "it", "them",
})
_NOT_A_PLACE = frozenset({
    "once", "haste", "earnest", "force", "strength", "numbers", "number",
    "bulk", "full", "total", "reserve", "reserves", "person", "time",
    "turn", "support", "addition", "return", "exchange", "kind", "secret",
    "capital", "home", "rear", "front", "here", "there", "depot", "depots",
    "field", "camp", "barracks", "garrison", "line", "lines", "place",
    "position", "north", "south", "east", "west", "centre", "center",
    "border", "frontier", "coast", "provinces", "province", "region",
    "all", "last", "least", "most", "first", "best",
    # a formation is not a place ("recruit infantry in Ney's corps")
    "corps", "army", "armies", "division", "brigade", "regiment",
    "regiments", "men", "troops", "guard",
    # a determiner or possessive opens a description, never a map name
    "our", "my", "his", "her", "their", "its", "this", "that", "these",
    "those", "each", "every", "any", "some", "a", "an",
})


def _title_place(phrase: str) -> str:
    """Each word's first letter raised, and nothing else touched — so
    "franche-comte" reads "Franche-Comte" and an apostrophe never raises the
    letter after it (str.title() gives "Ney'S")."""
    return re.sub(r"(^|[\s\-])([^\W\d_])",
                  lambda m: m.group(1) + m.group(2).upper(), phrase)


def named_ground_phrase(command_lower: str,
                        verb: Optional[str] = None) -> Optional[str]:
    """The province a recruit / build / repair line names after "in" / "at",
    with each word's first letter raised, or None when it names no place (a
    manner, a generic, a description, a formation). The LAST preposition
    that yields a place wins — the Sweep-5 destination rule — so "recruit
    at once in Swabbia" reads Swabbia. For `repair`, whose own example form
    is "repair Paris", the direct object is read when no preposition names
    a place, unless it is the thing mended ("repair the damage")."""
    if not command_lower:
        return None
    found = None
    for prep in re.finditer(r"\b(?:in|at)\b", command_lower):
        match = _NAMED_GROUND_RE.match(command_lower, prep.start())
        if not match:
            continue
        phrase = match.group("place").strip(" .!?,;:'\"")
        words = phrase.split()
        if not words or any(w in _NOT_A_PLACE for w in words):
            continue
        found = phrase
    if found is None and verb == "repair":
        for rep in re.finditer(r"\brepair\b", command_lower):
            match = _REPAIR_OBJECT_RE.match(command_lower, rep.start())
            if not match:
                continue
            phrase = match.group("place").strip(" .!?,;:'\"")
            words = phrase.split()
            if not words or any(w in _NOT_A_PLACE or w in _REPAIR_OBJECT_WORDS
                                for w in words):
                continue
            found = phrase
            break
    return _title_place(found) if found else None


# SF-V9 (Score Finish Step 7 slice 5b): "get / send / find me some cavalry"
# is a levy — the HOLD arm's blind line "murat needs more horse, get me some
# cavalry in franche-comte" shrugged. The object must be troops; "get me a
# report" is no levy. Flip lever: False restores the shrug.
A_GET_ME_TROOPS_IS_A_LEVY = True
# (row FUN, S16: the quantity words may stack — "get me some more men" read
# no levy while "get me more men" did.)
_TROOPS_QUANTITY_SRC = (
    r"(?:(?:some|more|a\s+few|fresh|extra|additional|new|a\s+couple\s+of)\s+){0,3}"
    r"(?:(?:\d[\d,]*|thousand|hundred)\s+)?")
_TROOPS_NOUN_SRC = (
    r"(?:infantry|cavalry|horse|horsemen|artillery|guns|men|troops|soldiers"
    r"|recruits|foot|battalions?|squadrons?|batteries)")
def _troops_levy_re(head: str):
    """`head` (the verb and who the troops are for), then the troops asked
    for. The two fragments are joined HERE, in locals: the addressee rule's
    word list (`tools/gen_routed_order_words`) reads the verb-position words
    of every pattern a routing branch names, and joined at the call sites it
    took "some", "more", "cavalry" and "guns" for words an order begins on —
    so "the cavalry, attack Mack" named nobody and a marshal nobody chose
    fought (S16, found by the wider run of December 16)."""
    asked = _TROOPS_QUANTITY_SRC + _TROOPS_NOUN_SRC + r"\b"
    return re.compile(head + asked, re.IGNORECASE)


_GET_ME_TROOPS_RE = _troops_levy_re(r"\b(?:get|send|find|fetch)\s+(?:me|us)\s+")


def _gets_a_marshal_troops(command_lower: str, player_marshals) -> bool:
    """Row FUN, S16 (December 16, 2026): "get Lannes some more men" — the same
    levy, asked for one of OUR marshals by name — drew "I cannot parse this
    order". The object is the man, then troops: "get Lannes to Bern" is a
    march and "send Lannes a letter" no levy."""
    alternation = _roster_alternation(player_marshals)
    if not alternation:
        return False
    return bool(_troops_levy_re(
        r"\b(?:get|send|find|fetch|give|bring)\s+(?:" + HONORIFIC + r")?(?:" + alternation + r")"
        r"(?:['’]s\s+(?:corps|men|army|command|division))?\s+").search(command_lower))


# SF-V9 (Score Finish Step 7 slice 5b): "get / have a <work> built" is the
# build order — the HOLD arm's blind line "Get a fort built at Milan in case
# the Archduke comes down out of Tyrol" read as a move. Flip lever: False.
A_WORK_GOT_BUILT_IS_BUILT = True
_GET_IT_BUILT_RE = re.compile(
    r"\b(?:get|have|see)\s+(?:a|an|the|some|another)?\s*[\w\s-]{0,30}?\b"
    r"(?:fort|fortress|fortification|depot|supply\s+depot|market|stables?"
    r"|watchtower|tower|training\s+ground|yard|naval\s+yard|works)\s+"
    r"(?:built|raised|put\s+up|erected|constructed)\b",
    re.IGNORECASE)


# CX3-R5 (Score Finish Step 7 slice 8, October 4, 2026): the drill verb is a
# WORD. The branch matched the substring, so the ability name the game
# prints, "Drillmaster of Boulogne", read as an order ("Which marshal shall
# carry out this order, Sire?") — CX-5's own shape ("the retreat is
# sometimes a noun") one verb over. False = the substring test.
THE_DRILL_IS_A_WORD = True
_DRILL_WORD_RE = re.compile(
    r"\b(?:drill(?:s|ed|ing)?|train(?:s|ed|ing)?|exercis(?:e|es|ed|ing))\b")

# DD-0 S3b (October 10, 2026): the idiom predicates the router's branches
# read — defined OUTSIDE this module on purpose (see dd0_rewrites: the
# routed-word generator harvests nouns from inline keywords).
from backend.ai import dd0_rewrites as _idioms  # noqa: E402
from backend.ai import reading as _slots  # noqa: E402  (S4 part 3: the slot reader — outside the harvest's reach)


# SF7-X9 (Score Finish Step 7 slice 5b): the place a scout names, kept for
# the executor's region matcher. Lever down: an unknown place is dropped and
# the bare scout runs (as shipped).
A_SCOUTED_PLACE_IS_KEPT = True
_SCOUT_OBJECT_RE = re.compile(
    r"\b(?:scout|reconnoit(?:re|er))\s+(?:out\s+)?" + _GROUND_PLACE_AND_TAIL,
    re.IGNORECASE)
# A scout's object is very often no place at all.
_SCOUT_GENERIC_WORDS = frozenset({
    "ahead", "around", "about", "forward", "forwards", "out", "area", "areas",
    "enemy", "enemies", "foe", "foes", "them", "him", "her", "it", "us",
    "there", "here", "north", "south", "east", "west", "position",
    "positions", "region", "regions", "province", "provinces", "line",
    "lines", "front", "road", "roads", "flank", "flanks", "rear", "terrain",
    "ground", "land", "country", "countryside", "surroundings", "approaches",
    "frontier", "frontiers", "border", "borders", "for", "everything", "all",
    "nearby", "neighbourhood", "neighborhood", "way", "route", "routes",
    "movements", "movement", "strength", "numbers", "force", "forces",
    "army", "armies", "corps", "column", "columns", "camp", "lay",
})


def scouted_place_phrase(command_lower: str) -> Optional[str]:
    """The place "scout <place>" names, title-cased, or None when the object
    is generic ("scout the area", "scout ahead", "scout for the enemy")."""
    if not command_lower:
        return None
    found = None
    for verb in re.finditer(r"\b(?:scout|reconnoit(?:re|er))\b", command_lower):
        match = _SCOUT_OBJECT_RE.match(command_lower, verb.start())
        if not match:
            continue
        phrase = match.group("place").strip(" .!?,;:'\"")
        words = phrase.split()
        if not words or any(w in _NOT_A_PLACE or w in _SCOUT_GENERIC_WORDS
                            for w in words):
            continue
        found = phrase
    return _title_place(found) if found else None


def _match_known_name(command_lower: str, names,
                      allow_last_name: bool = False) -> Optional[str]:
    """Find the best roster-name match in the command (word-boundary).

    Position-aware: a match right after a movement preposition ("to X")
    wins, then the EARLIEST match, then the longest at the same position —
    so "move to Paris via Champagne" targets Paris, not the longest name
    in the sentence. Returns the canonical roster key, or None.

    ``allow_last_name`` additionally admits uniqueness-gated single-word tokens
    (see unique_name_tokens). Opt-in, and deliberately used ONLY for the enemy
    roster: a bare surname is how players address a general, but applying the
    same rule to the province list would let "move to russia" silently resolve
    to White Russia. Full-name matches always outrank tokens, so nothing that
    resolves today can change.
    """
    return _match_known_name_at(command_lower, names, allow_last_name)[0]


def _match_known_name_at(command_lower: str, names,
                         allow_last_name: bool = False):
    """`_match_known_name` with WHERE it matched: ``(name, start)`` on the
    folded line, or ``(None, -1)``. T0-C (CMDFEEL-4, GR-24): the move and
    scout ladders read the two rosters' positions against each other."""
    best_key = None
    best_name = None
    # CRT-2 / CQ-29 (a): both sides folded, one character for one, so the
    # positions `_offer` scores are the typed line's own positions.
    _fold = fold_accents
    command_lower = _fold(command_lower)

    def _offer(name, pattern, start, is_token):
        nonlocal best_key, best_name
        after_to = bool(re.search(r'\b(?:to|at|toward|towards)\s+$',
                                  command_lower[:start]))
        # `is_token` leads the sort key, so a full-name match at ANY position
        # beats a surname token — landed resolutions are byte-unchanged.
        key = (1 if is_token else 0, 0 if after_to else 1, start, -len(pattern))
        if best_key is None or key < best_key:
            best_key = key
            best_name = name

    names = list(names)
    for name in names:
        for pattern in _name_match_patterns(name):
            pattern = _fold(pattern)
            for m in re.finditer(r'\b' + re.escape(pattern) + r'\b', command_lower):
                _offer(name, pattern, m.start(), False)
    if best_name is None and allow_last_name:
        for token, owner in unique_name_tokens(names).items():
            token = _fold(token)
            for m in re.finditer(r'\b' + re.escape(token) + r'\b', command_lower):
                _offer(owner, token, m.start(), True)
    return best_name, (best_key[2] if best_key is not None else -1)


# T0-C (CMDFEEL-4, GR-24): the destination verbs on which a PROVINCE named
# before a commander keeps the target — "ride for Swabia and find Mack's
# flank", "send patrols into Tyrol and report John's strength", "to Tyrol to
# threaten John": the ladder below read commanders FIRST, so the man in the
# purpose clause took the slot and the reply told the player to name a
# province he had named. A commander named BEFORE the province ("scout Mack
# at Swabia") keeps the slot, as before.
_A_PROVINCE_NAMED_FIRST_LEADS = frozenset({"move", "scout"})


def _game_state_dict(game_state: Optional[Dict], key: str) -> Dict:
    """Defensive accessor: game_state shapes vary across callers/tests —
    only ever treat a real dict as roster data."""
    if not isinstance(game_state, dict):
        return {}
    value = game_state.get(key)
    return value if isinstance(value, dict) else {}


_REWARD_REQUEST_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|then\s+|now\s+|please\s+|let(?:'s| us)\s+)?"
    r"(?:reward|honou?r|recompense|decorate)\s+(?:marshal\s+|general\s+)?"
    r"(?P<name>[A-Za-z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?)\s*[.!]*$", re.IGNORECASE)


def _reward_request(text: str, roster) -> Optional[str]:
    """SF-CMD-1 W3: `reward <one of our marshals>` -> his roster name, else
    None (a word after the name — "reward Ney with Swabia" — is the ES-7
    endow verb's, which the chain reads below)."""
    m = _REWARD_REQUEST_RE.match(text or "")
    if not m:
        return None
    want = m.group("name").strip().lower()
    for name in roster or []:
        if want in {p.lower() for p in _name_match_patterns(str(name))} | {str(name).lower()}:
            return str(name)
    return None


_NEGATION_MARKERS = frozenset({"do", "not", "never", "don't", "dont", "and", "also", "but",
                               "no", "then", "nor", "he", "him", "his", "the", "a", "an"})


def _blanked_words(before: str, after: str) -> set:
    """DD0-7: the content words the negation guard blanked out of `before`
    (same length, spaces where the clause was)."""
    if len(before) != len(after):
        return set()
    removed = "".join(c if g == " " and c != " " else " " for c, g in zip(before, after))
    return {w for w in re.findall(r"[a-z][a-z'’-]+", removed.lower())
            if w not in _NEGATION_MARKERS and len(w) >= 3}


def _keeps_an_eye_on_a_province(command_lower: str, game_state) -> bool:
    m = re.search(r"\bkeep\s+an?\s+eye\s+on\s+(?:the\s+)?([a-z][a-z' -]{2,30}?)\s*[.!]*$", command_lower or "")
    if not m:
        return False
    want = m.group(1).strip()
    return any(want == str(r).lower() for r in _game_state_dict(game_state, "map_data"))


def _bench_names(game_state: Optional[Dict]) -> list:
    """SF-CMD-1 W1: the men on the Marshalate bench, by name only — a roster
    like the others, so "how much is Mortier" can be classified without the
    parser touching the world's state (Golden Rule 6)."""
    world = (game_state or {}).get("world") if isinstance(game_state, dict) else None
    if world is None:
        return []
    try:
        from backend.game_logic.recruitment import get_marshal_pool
        return [str(c.get("name")) for c in (get_marshal_pool(world, world.player_nation) or [])
                if c.get("name")]
    except Exception as exc:
        report(exc, "llm_client._bench_names: import backend.game_logic.recruitment")
        return []


def _question_subjects(game_state: Optional[Dict]) -> list:
    """CX — the roster `clause_guards.is_question` reads to tell a question
    about a THIRD PARTY from a polite order to the person addressed.

    "can Ney attack Mack" asks; "can you attack Mack" commands. Both the
    player's marshals and every enemy commander the player can NAME count as
    third parties — `_askable_enemy_names`, the same list the question desk
    reads, which is deliberately omniscient about NAMES because naming a
    commander was never the fogged half (his POSITION is, and the desk
    answers that honestly: "no word of Kutuzov's whereabouts"). No fog is
    leaked: the roster only decides whether a sentence is a QUESTION, and a
    boolean prints nothing. Using the wider list is also the safer direction —
    "can Kutuzov take Vienna" reads as a question whether or not we can see
    him.
    """
    names = list(_game_state_dict(game_state, "marshals"))
    try:
        names += list(_askable_enemy_names(game_state) or [])
    except Exception as exc:
        report(exc, "llm_client._question_subjects: list / _askable_enemy_names")
    # Provinces are subjects too — "can Vienna be taken", "could Swabia hold".
    # The map already paints every province name, so this is public by the
    # same rule the question desk states for a province's holder.
    names += list(_game_state_dict(game_state, "map_data"))
    # CRT-3 (L2-7b, SR-3a September 26, 2026): a COURT is a subject too —
    # measured, `can Bavaria attack Mack` mustered and FOUGHT (6,010 French
    # lost) and `can Prussia retreat` retreated eight corps, because the
    # roster held only marshals and provinces (Hanover and Naples reached it
    # by being both). The courts the parser already knows, with the
    # adjective and its plural ("Prussian", "Prussians") so the demonym
    # reads too. Diplomacy has no fog: naming a court leaks nothing.
    try:
        from backend.display_names import nation_adjective
        for court in _known_nation_names(game_state):
            names.append(court)
            adjective = str(nation_adjective(court) or "")
            if adjective and adjective != court:
                names.append(adjective)
                names.append(adjective + "s")
    except Exception as exc:
        report(exc, "llm_client._question_subjects: import backend.display_names")
    # CX-7. The roster held the KEY and the game prints the DISPLAY form, so
    # the commanders the player can actually see named — "Archduke Charles",
    # printed everywhere, keyed `ArchdukeCharles` — were exactly the ones the
    # arm could not match. Measured before the fix: `can Archduke Charles
    # attack Mack` FOUGHT (AP 4→3, five corps moved) while `can Mack attack
    # Ney` asked. This is the NPC-cluster through-line one layer out — the
    # player names a thing the way the game printed it — so both forms go in
    # and R7's chokepoint supplies the second.
    from backend.display_names import humanize_entity_name
    shown = []
    for name in names:
        try:
            pretty = humanize_entity_name(str(name))
        except Exception as exc:
            report(exc, "llm_client._question_subjects: humanize_entity_name / str")
            continue
        if pretty and pretty != name:
            shown.append(pretty)
    return names + shown

# CX-2: the Cabinet named as a DOOR rather than as a sentence to type. Ruling
# G1 retired the typed diplomatic verbs as a player surface; the recovery copy
# had gone on teaching them for a year.
_CABINET_DOOR = "For any matter of state, press F1 for the Cabinet."


def _attack_preview_sentence(who: str, foe: str) -> str:
    """S14E-X144: " Ask 'what if Ney attacks Mack' first - ..." for a shrug
    that quotes `'<who>, attack <foe>'` as an order to try (the very sentence
    the TODAY list and the counsel lists carry - `dispatch.attack_preview_hint`,
    S14E-24 / XC3). The leading space joins it to the quoted order's sentence."""
    from backend.game_logic.dispatch import attack_preview_hint
    hint = attack_preview_hint([f"{who}, attack {foe}"])
    return f" {hint}" if hint else ""


# CX-2: "how do I attack?" is a SYNTAX question, and the command reference is
# the honest answer to it — FA slice 7 decided that and ruling R7 keeps advice
# and feasibility with CR-8. The router is for questions about the BOARD, not
# about the game's grammar, so these keep the manual.
_SYNTAX_QUESTION_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|but\s+|ok(?:ay)?\s*,?\s*|well\s*,?\s*)?"
    r"(?:how\s+(?:do|does|can|would|should)\s+(?:i|we|you|one)"
    r"|how\s+do\s+i"
    r"|what\s+(?:is|are)\s+the\s+(?:command|commands|order|orders|syntax)"
    r"|how\s+does\s+\w+\s+work)\b",
    re.IGNORECASE)


# S14E-32: "<marshal>, cancel" / "stop" / "abort" / "halt" — the verb alone
# after a one-to-three word address (never "Ney, attack Mack, stop": the
# address is the WHOLE run before the one comma). The twin of the exact-match
# arm that reads the bare verb with no address.
_BARE_CANCEL_TAIL_RE = re.compile(
    r"^\s*(?:[a-z][\w'’.-]*\s+){0,2}[a-z][\w'’.-]*\s*,\s*"
    r"(?:cancel|stop|abort|halt|cease)\s*[.!]*\s*$", re.IGNORECASE)    # S14E-X177: + cease

# S14E-X73 (the second wave): the same order with NO comma -- "Murat cancel",
# "Murat stop" -- which parsed Unknown while "Murat halt" ran (the ` halt`
# keyword reads it). The verb-first form too: the manual teaches "cancel Ney" /
# "halt Ney", and "stop Ney" / "abort Ney" were the two it did not read. The
# marshal carries no comma by construction, so this arm and the one above never
# overlap; it is the cancel only when the WHOLE other half IS a marshal of ours
# (`_bare_cancel_without_comma`), so "the army stop", "stop the war" and
# "Ney attack Mack" are untouched.
_BARE_CANCEL_NO_COMMA_RE = re.compile(
    r"^\s*(?:(?P<head>(?:[a-z][\w'’.-]*\s+){0,2}[a-z][\w'’.-]*?)\s+"
    r"(?:cancel|stop|abort|halt|cease)"
    r"|(?:cancel|stop|abort|halt|cease)\s+(?P<tail>(?:[a-z][\w'’.-]*\s+){0,2}[a-z][\w'’.-]*?))"
    r"\s*[.!]*\s*$", re.IGNORECASE)


def _bare_cancel_without_comma(command_lower: str, player_marshals) -> bool:
    """`<marshal> cancel|stop|abort|halt` or `cancel|stop|abort|halt <marshal>`
    with no comma: the whole other half is a marshal of ours (by any register
    the roster prints, an honorific allowed) and the line is the one verb.
    `player_marshals` is the chain's `(pattern, name)` pairs."""
    found = _BARE_CANCEL_NO_COMMA_RE.match(command_lower or "")
    if found is None:
        return False
    who = (found.group("head") or found.group("tail") or "").strip().lower()
    who = re.sub(r"^(?:the\s+)?(?:marshal|general|gen\.|mar[eé]chal)\s+", "", who)
    return any(who == str(pattern).lower() for pattern, _name in (player_marshals or []))


def _group_cancel_phrase(command_lower: str) -> bool:
    """S14E-X143: "everyone stop" / "stop everyone" / "all marshals cancel" -
    the whole line is the collective address (the army road's own words,
    `group_orders`) and ONE of cancel / stop / abort / halt, in either order.
    The comma forms ("everyone, stop") already read through the tail arm and
    "everyone halt" through the keyword list; these are the rest."""
    from backend.commands.group_orders import is_collective_cancel
    return is_collective_cancel(command_lower or "")


_STAND_DOWN_OR_REST_RE = re.compile(
    r"^(?:(?P<head>.+?)[\s,]+)?(?P<word>stand\s+down|stand\s+easy|at\s+ease|relax|take\s+a\s+rest|rest)$"
    r"|^stand\s+(?P<mid>.+?)\s+down$", re.IGNORECASE)


def _stand_down_or_rest(command_lower: str, player_marshals):
    """S14E-X177 / X182: (the word typed - "stand down", "rest", "stand easy",
    "at ease", "relax", "take a rest" - and the marshal to quote) when the whole
    line is one of those words - bare, with the army's own address
    ("everyone stand down", "stand everyone down", "all marshals rest"), or
    after one of OUR marshals ("Ney, rest"). None otherwise.

    The game has no order called any of them: "stand down" was removed as a
    stance word (Fix 9) and the rest never were one, so "everyone stand down"
    answered "Did you mean 'Davout'? ('down' not found)" and "everyone rest" the
    unknown-order shrug. "Ney, stand down" is the NEUTRAL stance and is left to
    its own road; so is "rest your men" (the wait). `player_marshals` is the
    chain's `(pattern, name)` pairs."""
    text = re.sub(r"^please\s+", "", (command_lower or "").strip())
    text = re.sub(r"(?:\s+(?:please|now))?\s*[.!]*$", "", text).strip()
    found = _STAND_DOWN_OR_REST_RE.match(text)
    if found is None:
        return None
    word = re.sub(r"\s+", " ", (found.group("word") or "stand down").lower())
    head = (found.group("head") or found.group("mid") or "").strip()
    quoted = next((str(name) for _pattern, name in (player_marshals or [])), "Ney")
    if not head:
        return word, quoted
    from backend.commands.group_orders import is_collective_address
    if is_collective_address(head):
        return word, quoted
    if word != "stand down":
        who = re.sub(r"^(?:the\s+)?(?:" + HONORIFIC + r")", "", head.lower())
        for pattern, name in (player_marshals or []):
            if who == str(pattern).lower():
                return word, str(name)
    return None


def _routes_to_the_desk(text: str) -> bool:
    """Whether an unanswered question should get the ROUTER rather than the
    command reference: a syntax question ("how do I …") still gets the
    reference; every other unanswered question reaches the desk."""
    return not _SYNTAX_QUESTION_RE.match((text or "").strip())


def _counsel_lines(game_state: Optional[Dict]) -> list:
    """Orders that would actually be carried out on this board, from the ONE
    source the board desk and the question router also read. Empty for a cold
    parse with no world, which is why every caller keeps a fallback."""
    world = (game_state or {}).get("world")
    if world is None:
        return []
    try:
        from backend.ai.counsel import what_can_i_do
        return what_can_i_do(world, getattr(world, "player_nation", None),
                             limit=4)
    except Exception as exc:
        report(exc, "llm_client._counsel_lines: import backend.ai.counsel")
        return []


def _home_example(game_state: Optional[Dict]) -> str:
    """First contact: the player's CAPITAL for an example order. The shrug
    hard-coded "move to Paris" — the tutorial's France and a mod's are not
    Paris, and a suggested order should be one the board can take."""
    world = (game_state or {}).get("world")
    try:
        capital = (world.get_nation_capital(world.player_nation)
                   if world is not None else None)
    except Exception as exc:
        report(exc, "llm_client._home_example: world.get_nation_capital")
        capital = None
    return str(capital or "Paris")


def _place_suggestion(game_state: Optional[Dict], target: str) -> Optional[str]:
    """First contact: the place-only shrug used to offer `'<first marshal>,
    move to <place>'` for ANY place — `send the submarines to London` was
    answered with a march to London that the Royal Navy shuts at the
    Channel (and, until the same slice, the tactical `move to` road then
    ACCEPTED that order and walked the corps to Normandy to stall). The
    suggestion now walks the road law first — `strategic.plot_route` +
    `issuance_road_refusal`, the executor's own readers — with the corps
    that has the shortest lawful road, and when nothing can march it names
    what stops it and where to look, instead of an order the game refuses.

    None when the target is not a province or the parse is cold (no world),
    so the caller keeps its old templates."""
    world = (game_state or {}).get("world")
    if world is None or not target:
        return None
    regions = getattr(world, "regions", None) or {}
    region = regions.get(target)
    if region is None:
        return None
    try:
        from backend.commands.strategic import (issuance_road_refusal,
                                                plot_route)
        from backend.display_names import humanize_entity_name
    except Exception as exc:
        report(exc, "llm_client._place_suggestion: import backend.commands.strategic")
        return None
    player = getattr(world, "player_nation", None)
    best = None
    try:
        for marshal in world.get_player_marshals():
            if getattr(marshal, "captured_by", ""):
                continue
            if int(getattr(marshal, "strength", 0) or 0) <= 0:
                continue
            if marshal.location == target:
                continue
            road, verdict = plot_route(world, marshal, target,
                                       use_weighted=True, want_verdict=True)
            if road is None:
                continue
            refusal = issuance_road_refusal(world, marshal, target,
                                            "MOVE_TO", verdict)
            rank = (0 if refusal is None else 1, len(road))
            if best is None or rank < best[0]:
                best = (rank, marshal, refusal)
    except Exception as exc:
        report(exc, "llm_client._place_suggestion: world.get_player_marshals / getattr")
        return None
    if best is None:
        return (f"Berthier studies the map. \"Sire, I note the reference to "
                f"{target}, but no road of ours reaches it. {THREE_DOORS}\"")
    _rank, marshal, refusal = best
    name = humanize_entity_name(marshal.name)
    if refusal is None:
        controller = getattr(region, "controller", None)
        hostile = False
        try:
            hostile = bool(controller and controller != player
                           and world.is_at_war(player, controller))
        except Exception as exc:
            report(exc, "llm_client._place_suggestion: bool / world.is_at_war")
            hostile = False
        orders = f"'{name}, move to {target}'"
        if hostile:
            orders += f" or '{name}, attack {target}'"
        # S14E-X144: an attack the shrug quotes is taught with its free preview.
        _hint = _attack_preview_sentence(name, target) if hostile else ""
        return (f"Berthier studies the map. \"Sire, I note the reference to "
                f"{target}, but which marshal should act? {name} has the "
                f"shortest road — try {orders}.{_hint} {THREE_DOORS}\"")
    why = str(refusal.get("message") or "").strip()
    door = ""
    if refusal.get("blocked_naval"):
        # S14G-X72 (Pre-Deploy S14h part 2, October 26, 2026): the pointer through
        # the one source - the bare "press T" typed a "t" into the command line.
        from backend.ai.counsel import surface_pointer
        door = (f" {surface_pointer('admiralty')} has the state of the fleet "
                "and of every crossing.")
    return (f"Berthier studies the map. \"Sire, I note the reference to "
            f"{target} — but no corps of ours can march there today. "
            f"{why}{door} {THREE_DOORS}\"")


def _commander_suggestion(game_state: Optional[Dict], target: str) -> Optional[str]:
    """UI6-X19 (Session UI-6, November 13, 2026): the shrug's line when the
    only name it recognised is a COMMANDER's. It offered "'Ney, move to
    Mack'" — an order the executor refuses ("Mack is a commander, Sire, not a
    province") — whoever he was. Now it offers what the board takes: for one
    of ours, the support that marches to him; for a foreign commander IN
    SIGHT, the attack (at war) and the march to the province he stands in
    when a road of ours reaches it; for one OUT of sight, no road at all (his
    position is the fogged half — the doctrine) — only the intel road.

    None when the name is no commander's (the caller keeps its templates).
    A cold parse (no world) knows only the rosters it was handed: the line
    drops the march and keeps the attack (an enemy) or the support (ours)."""
    from backend.display_names import humanize_entity_name
    key = str(target or "")
    if not key:
        return None
    world = (game_state or {}).get("world")
    marshals = _game_state_dict(game_state, "marshals")
    enemies = _game_state_dict(game_state, "enemies")
    shown = humanize_entity_name(key)
    first = humanize_entity_name(str(next(iter(marshals), "Ney")))
    if world is None:
        if key in marshals:
            other = next((humanize_entity_name(str(n)) for n in marshals if n != key), first)
            return (f"\"Regarding {shown}, Sire — I need a marshal and an action. "
                    f"To march to his side: '{other}, support {shown}'.\" "
                    f"Berthier taps the map pointedly.")
        if key in enemies:
            return (f"\"Regarding {shown}, Sire — I need a marshal and an action. "
                    f"For example: '{first}, attack {shown}'.\" Berthier taps the map "
                    f"pointedly.")
        return None
    man = world.get_marshal(key) if hasattr(world, "get_marshal") else None
    if man is None:
        return None
    shown = humanize_entity_name(man.name)
    player = getattr(world, "player_nation", None)
    field = [m for m in world.get_player_marshals()
             if int(getattr(m, "strength", 0) or 0) > 0 and not getattr(m, "captured_by", "")]
    if getattr(man, "nation", None) == player:
        other = next((m for m in field if m.name != man.name), None)
        if other is None:
            return None
        return (f"\"Regarding {shown}, Sire — I need a marshal and an action. To "
                f"march a corps to his side: '{humanize_entity_name(other.name)}, "
                f"support {shown}'; to order {shown} himself, address him: "
                f"'{shown}, hold'.\" Berthier taps the map pointedly.")
    from backend.game_logic.intel_surfaces import in_sight
    if not in_sight(world, player, man):
        return (f"\"Regarding {shown}, Sire — no report of ours places him, so I "
                f"can name no road to him. For word of him, ask 'where is "
                f"{shown}'.\" Berthier taps the map pointedly.")
    try:
        at_war = bool(world.is_at_war(player, man.nation))
    except Exception as exc:
        report(exc, "llm_client._commander_suggestion: world.is_at_war")
        at_war = False
    where = humanize_entity_name(man.location)
    def _reach(m):
        d = world.get_distance(m.location, man.location)
        return (d if isinstance(d, int) else 999, m.name)
    actor = min(field, key=_reach, default=None)
    if actor is None:
        return None
    name = humanize_entity_name(actor.name)
    orders = [f"'{name}, attack {shown}'"] if at_war else []
    try:
        from backend.commands.strategic import issuance_road_refusal, plot_route
        if actor.location != man.location:
            road, verdict = plot_route(world, actor, man.location,
                                       use_weighted=True, want_verdict=True)
            if road is not None and issuance_road_refusal(
                    world, actor, man.location, "MOVE_TO", verdict) is None:
                orders.append(f"'{name}, move to {where}'")
    except Exception as exc:
        report(exc, "llm_client._commander_suggestion: the road law")
    if not orders:
        from backend.game_logic.formations import formed_display_name
        court = formed_display_name(world, man.nation)
        return (f"\"Regarding {shown}, Sire — he serves {court}, and no order of ours "
                f"reaches him today. For word of him, ask 'where is {shown}'.\" "
                f"Berthier taps the map pointedly.")
    hint = _attack_preview_sentence(name, shown) if at_war else ""
    return (f"\"Regarding {shown}, Sire — he stands at {where}. I need a marshal and "
            f"an action — try {' or '.join(orders)}.{hint}\" Berthier taps the map "
            f"pointedly.")


def _known_nation_names(game_state: Optional[Dict]) -> list:
    """CX-2: the CANONICAL court keys the parser already knows, for the board
    desk's nation-subject kinds ("am I at war with Prussia", "what does
    Austria want").

    Derived from `_extract_known_nations`, which builds its map from the enemy
    marshals' nations plus the region controllers — the same two sources the
    nation-keyword forms read — so the desk can never name a court the rest of
    the parser does not know about.
    """
    return sorted(set(_extract_known_nations(game_state).values()))


def _extract_known_nations(game_state: Optional[Dict]) -> Dict[str, str]:
    """Map of lowercase typed forms -> canonical nation key, from the LLM
    game_state (enemy marshal nations + region controllers). Includes
    camelCase-split aliases ("papal states" -> PapalStates). Used for
    nation-keyed keyword forms ('invest in bavaria') without the false
    positives bare prefixes caused (P8-1). Empty for cold parses."""
    nations: Dict[str, str] = {}

    def _add(nation) -> None:
        if not nation:
            return
        canonical = str(nation)
        for pattern in _name_match_patterns(canonical):
            nations[pattern] = canonical

    for info in _game_state_dict(game_state, "enemies").values():
        if isinstance(info, dict):
            _add(info.get("nation"))
    for info in _game_state_dict(game_state, "map_data").values():
        if isinstance(info, dict):
            controller = info.get("controller")
            if controller and controller != "Neutral":
                _add(controller)
    # GE-V (September 25, 2026): a court the board has ELIMINATED holds no
    # province and fields no marshal, so it vanished from this map the turn
    # it fell — and `invest in Bavaria`, typed the turn after Austria
    # swallowed Bavaria, was read as an order for a marshal ("which marshal
    # should act? Try: 'Ney, attack Bavaria'"). Every court the scenario
    # authored stays a NAME the nation-keyed verbs recognise; the executor
    # then answers honestly that the court is gone. The player is never a
    # target of these verbs.
    world = game_state.get("world") if isinstance(game_state, dict) else None
    authored = getattr(world, "nation_starting_regions", None) if world is not None else None
    if isinstance(authored, dict):
        player = getattr(world, "player_nation", "")
        for nation in authored:
            if nation and nation != player:
                _add(nation)
    return nations


def _unresolved_address_token(command_text: str,
                              game_state: Optional[Dict]) -> Optional[str]:
    """Return the leading comma-addressed token when it resolves to NOTHING
    we know (player marshal, visible enemy, region, nation) and is not an
    interjection/order verb. This is the strongest "confidently wrong
    parse" signal the fast parser can emit (CR-2)."""
    match = ADDRESS_TOKEN_RE.match(command_text)
    if not match:
        return None
    token = match.group(1)
    token_lower = token.lower()
    if len(token_lower) < 3 or token_lower in ADDRESS_NON_NAME_WORDS:
        return None
    known_forms = set()
    for key in ("marshals", "enemies", "map_data"):
        for name in _game_state_dict(game_state, key):
            known_forms.update(_name_match_patterns(name))
    known_forms.update(_extract_known_nations(game_state))
    if not _game_state_dict(game_state, "marshals"):
        # Cold parses keep the legacy seed roster resolvable
        known_forms.update(("ney", "davout", "grouchy", "drouot"))
    # FA slice 7 review round (R1-16): the fleet's admiral is a known
    # addressee ("Villeneuve, order the diversion" was demoted to 0.55 and
    # sent to the paid LLM in live mode).
    _world = (game_state or {}).get("world")
    try:
        _fleet = (getattr(_world, "fleets", None) or {}).get(
            getattr(_world, "player_nation", None)) or {}
        if _fleet.get("admiral"):
            known_forms.add(str(_fleet["admiral"]).lower())
    except Exception as exc:
        report(exc, "llm_client._unresolved_address_token: getattr")
    if token_lower in known_forms:
        return None
    # A single addressed token matching the FIRST word of a multi-word
    # roster form still resolves ("Archduke, attack" → ArchdukeCharles)
    if any(form.split()[0] == token_lower for form in known_forms if " " in form):
        return None
    return token


def _mentions_pension(command_lower: str) -> bool:
    """ES-7 second pass (§0.6.8): the rente keyword family.

    Several older mock-keyword branches fire on words that also appear in
    natural rente phrasings — retreat's "withdraw", recruit's "raise", the
    economy report's "treasury", endow's "grant". Those branches carry this
    guard so every pension/rente utterance falls through to the pension
    pair near the end of the chain (CLAUDE.md: mock keyword order matters —
    the "build parsed as drill" defect class)."""
    return ("pension" in command_lower or "rente" in command_lower
            or "annuity" in command_lower)


def _mentions_screening_idiom(command_lower: str) -> bool:
    """July 18, 2026 playtest sweep: "cover the retreat" / "screen the
    withdrawal" order a marshal to SHIELD someone else's withdrawal — they do
    not order HIM to run.

    The retreat branch fired on the bare substring "retreat"/"withdraw" and
    stamped confidence 0.9, which is above the LLM-fallback gate, so live mode
    could never correct it: the player asked Ney to screen the army and Ney
    retreated, spending the AP. Falling through to unknown is the correct
    outcome (Berthier asks) — screening is not a modelled action.

    Same shape as the _mentions_pension guard above (mock keyword order rule).

    ⚠ CX-5: this is an ALLOWLIST OF FOUR VERBS, and the defect it closed has
    six more members. See `_retreat_is_a_noun` below, which generalises it;
    this function is kept because FA-73 pins its exact wording and because
    `cover the rear / army / corps / flank` is its own idiom."""
    return bool(re.search(
        r"\b(?:cover|screen|protect|shield)\s+(?:the|our|his|their|her)\s+"
        r"(?:retreat|withdrawal|rear|army|corps|flank)\b",
        command_lower))


# ───────────────────────────────────────────────────────────────────────────
# CX-5 — "THE RETREAT IS SOMETIMES A NOUN"
# ───────────────────────────────────────────────────────────────────────────
# `_mentions_screening_idiom` understood the failure mode exactly and closed
# it with four verbs. Measured on the 1805 boot through `POST /command`, SEVEN
# more phrasings are the same defect one word over, and every one marched the
# player's OWN marshal away — free, at 0 AP, with the retreat's -45%
# effectiveness penalty, at confidence 0.90, which is ABOVE the escalation
# gate, so no key in any mode could ever have corrected it:
#
#     Lannes, cut down the retreat      Lannes, exploit the retreat
#     Lannes, cut off the retreat       Lannes, punish the retreat
#     Lannes, press the retreat         Lannes, ride down the retreating Austrians
#     Lannes, block the retreat
#
# The shape, rather than the verbs: **"retreat" after a determiner is a NOUN
# — somebody else's retreat, acted upon — and not an order to run.**
#
# The allowlist is therefore INVERTED. Instead of naming the verbs that mean
# "screen a withdrawal", name the far smaller set that means "carry out the
# retreat" — and the measurement supports it: all four of `sound`, `order`,
# `begin` and `call` "the retreat" correctly retreated on the same board, and
# they are the whole set a player reaches for.
#
# Falling through to unknown is the right outcome for the rest, and it is
# FA-73's own recorded ruling for the pinned member: *"Falling through to
# unknown is the correct outcome (Berthier asks) — screening is not a
# modelled action."*
#
# ⚠ CORRECTED by SF-CMD-2's remainder (Score Finish Step 7 slice 5a,
# CX5-L5-F3 / F4 / F5): two claims above were measured FALSE. "They are the
# whole set a player reaches for" — `carry out / conduct / beat / perform /
# effect / undertake the retreat` and the CONTINUED retreat (`keep / go on /
# carry on / resume retreating`, `keep falling back`) all shrugged; they are
# `THE_RETREAT_IS_CARRIED_OUT` below. And the shrug did NOT offer an order
# that would be carried out: it suggested scout / defend, never the retreat
# and never why — `THE_SHRUG_OFFERS_THE_RETREAT` now says how the line was
# read and gives both orders (his own retreat; the attack on a foe in sight).
# The rule: a retreat can be a noun.

# CX5-L5-F5 (Step 7 slice 5a): the addressed shrug offers the retreat and
# says why when the line named one (lever down: the random scout/defend
# templates).
THE_SHRUG_OFFERS_THE_RETREAT = True
_RETREAT_WORD_RE = re.compile(
    r"\b(?:retreat\w*|withdraw\w*|fall(?:ing)?\s+back|pull(?:ing)?\s+back)\b",
    re.IGNORECASE)

# A determiner, an optional adjective, then the noun — plus the participle,
# which is always adjectival ("the retreating Austrians").
_RETREAT_NOUN_RE = re.compile(
    r"\b(?:the|our|his|her|their|its|an?|enemy|enemy['’]s)\s+(?:\w+\s+)?"
    r"(?:retreat|retreats|withdrawal|withdrawals)\b"
    r"|\bretreating\b",
    re.IGNORECASE)

# CRT-3 (CX-X1, SR-3a September 26, 2026): the Cabinet's parser reads the
# SHARED question verdict (`clause_guards.is_question` over the roster)
# instead of its own weak test — `why not declare war on Prussia` staged the
# chooser under the weak test alone. The rule: the Cabinet reads the shared
# question.

# CRT-6's first pin, CX5-L5-F2 (SR-3a, September 26, 2026): the noun rule
# above takes only a bare determiner and ONE modifier, so a proper
# possessive, a demonstrative, two adjectives, or the "line of" bridge all
# escaped it — measured at `POST /command`: `Lannes, cut off Mack's line of
# retreat` RETREATED Lannes; `Davout, cover Ney's retreat` retreated Davout;
# `Ney, block that retreat` retreated Ney (480 of 480 third-party cells). The
# wide rule takes a demonstrative, a proper possessive ("Mack's"), up to two
# modifiers and the "line / route / path / road / avenue of" bridge. The
# ORDER verbs ("sound / begin / continue the retreat") still carry it out.
# The rule: the retreat noun takes a possessive.
_RETREAT_NOUN_WIDE_RE = re.compile(
    r"\b(?:the|our|his|her|their|its|an?|enemy|enemy['’]s"
    r"|this|that|these|those|[a-z]+['’]s)\s+"
    r"(?:(?!retreat|withdrawal)\w+\s+){0,2}"
    r"(?:(?:line|lines|route|routes|path|paths|road|roads|avenue|avenues)"
    r"\s+of\s+)?"
    r"(?:retreat|retreats|withdrawal|withdrawals)\b"
    r"|\bretreating\b",
    re.IGNORECASE)

# …unless the verb in front of it means CARRY OUT the retreat.
_ORDER_THE_RETREAT_RE = re.compile(
    r"\b(?:sound|order|begin|start|commence|call|signal|blow|announce|make"
    r"|continue|resume|execute)\s+(?:the|our|an?)\s+(?:\w+\s+)?"
    r"(?:retreat|withdrawal)\b",
    re.IGNORECASE)


# SF-CMD-2's remainder (Score Finish Step 7 slice 5a; CX5-L5-F3 / F4): the
# "whole set a player reaches for" was measured short — `Lannes, carry out
# the retreat` and `Lannes, keep retreating` both shrugged (the first read as
# somebody else's retreat, the second caught by the participle rule meant
# for "the retreating Austrians"). The carrying verbs gain `carry out`,
# `conduct`, `beat` ("beat a retreat"), `perform`, `effect`, `undertake`
# (and "your retreat"); a retreat CONTINUED is his own ("keep / continue /
# go on / carry on retreating", "keep falling back"). Flip lever: False
# restores the four-verb set and the participle rule byte for byte.
THE_RETREAT_IS_CARRIED_OUT = True
_ORDER_THE_RETREAT_WIDE_RE = re.compile(
    r"\b(?:sound|order|begin|start|commence|call|signal|blow|announce|make"
    r"|continue|resume|execute|carry\s+out|conduct|beat|perform|effect"
    r"|undertake)\s+(?:the|our|your|an?)\s+(?:\w+\s+)?"
    r"(?:retreat|withdrawal)\b",
    re.IGNORECASE)
_CONTINUE_RETREATING_RE = re.compile(
    r"\b(?:keep(?:\s+on)?|continue|go\s+on|carry\s+on|resume)\s+"
    r"(?:retreating|withdrawing|falling\s+back|pulling\s+back)\b",
    re.IGNORECASE)


def _retreat_is_carried_on(command_lower: str) -> bool:
    """CX5-L5-F4: "keep retreating" is his own retreat, continued."""
    return bool(THE_RETREAT_IS_CARRIED_OUT
                and _CONTINUE_RETREATING_RE.search(command_lower))


def _retreat_is_a_noun(command_lower: str) -> bool:
    """True when the sentence acts on SOMEBODY ELSE'S retreat."""
    order_re = (_ORDER_THE_RETREAT_WIDE_RE if THE_RETREAT_IS_CARRIED_OUT
                else _ORDER_THE_RETREAT_RE)
    if order_re.search(command_lower):
        return False
    noun_re = (_RETREAT_NOUN_WIDE_RE)
    return bool(noun_re.search(command_lower))


# ═══════ Row WO slice 11 — the typed-route residue ═══════
#
# WO-6: a LEADING English filler outranked the real verb. "no wait, Ney,
# retreat" issued WAIT at 0.8 (and "hold on, Ney, retreat" issued HOLD),
# because the bare "wait"/"stand by" substring test sits above
# retreat/move/scout/build/restrain/drill in the elif chain — and moving it
# to the bottom would break "Ney, wait for reinforcements" (whose
# "reinforce" would then win as a SUPPORT order). So the chain keeps its
# order and the FILLER is removed first: a sentence that OPENS with a
# filler word followed by punctuation ("wait, …" / "no wait, …" /
# "hold on, …" / "stand by, …") has that opening stripped for the keyword
# match when something substantive follows. A bare "wait" (nothing
# follows) and "wait for Davout" (no punctuation — the filler IS the order)
# are untouched. Landing record: docs/WEIRD_OUTCOMES_SPEC.md §3 slice 11.
_LEADING_FILLER_RE = re.compile(
    r"^\s*(?:no,?\s+)?(?:wait|hold on|hang on|stand by|actually|okay|ok|"
    r"right|hmm+|um+|er+)\s*[,;:!.—–-]+\s*")


def strip_leading_filler(command_lower: str) -> str:
    """The lower-cased command with a leading filler phrase BLANKED (WO-6).

    Blanked with spaces, never spliced — the PARSE-NEG rule: every
    position-aware rule downstream indexes into the text, so the result is
    the same length as the input. Returns the input unchanged when nothing
    substantive follows the filler, so a bare 'wait.' still waits."""
    match = _LEADING_FILLER_RE.match(command_lower)
    if not match:
        return command_lower
    if not command_lower[match.end():].strip():
        return command_lower
    return " " * match.end() + command_lower[match.end():]


# WO-5/§2 H-15 at the diplomatic tier: "end the war ON any terms" contains
# the war-declaration keyword "war on " and parsed as a DECLARATION. A
# peace-intent sentence is routed to the diplomatic parser first and the
# declare-war arm there yields to it; a nation-less form then reaches the
# honest FINAL-21 target ask instead of a war. Deliberately "war |
# hostilities" and not "fighting": "Ney, stop the fighting" is an order to
# a marshal (PARSE-NEG's stand-down), not a peace overture.
_PEACE_INTENT_RE = re.compile(
    r"\b(?:end|stop|finish|cease|halt|conclude)\s+(?:the\s+|this\s+|our\s+)?"
    r"(?:war|hostilities)\b"
    r"|\b(?:sue|ask|plead|press)\s+for\s+peace\b"
    r"|\b(?:make|want|seek|negotiate|offer|propose)\s+(?:a\s+)?peace\b"
    r"|\bpeace\s+(?:with|treaty|terms)\b")


def _names_the_bond(command_lower: str) -> bool:
    """PC-R7 (ii) part 3 (Chaumont): "bind Bavaria to the war against Austria"
    is the no-separate-peace bond — not a declaration ("war against") nor a
    peace overture ("separate peace"). The action chain's `bind_to_war` arm
    reads the same gate (the word `bind` with the war or the separate peace)."""
    return bool(re.search(r"\bbind\b", command_lower)
                and re.search(r"\b(?:war|separate peace)\b", command_lower))


def _mentions_peace_intent(command_lower: str) -> bool:
    return bool(_PEACE_INTENT_RE.search(command_lower))


# SF-CMD-1 W4 / RS-7 (Oct 3, 2026): the Cabinet's verbs, read without the
# address. The verb must OPEN the sentence (after a filler), so "Ney,
# propose …" and "if we offer …" never reach it; the court is checked by the
# caller against the parser's own nation roster.
THE_CABINET_VERBS_NEED_NO_ADDRESS = True
# DD0-19 (S4 part 4): the fleet as the subject of an order — "Send the fleet
# to attack Swabia", "the navy is to attack …" — the Admiralty's, never a
# corps' attack (`_chain_read_action`).
_FLEET_SUBJECT_RE = re.compile(
    r"^\s*(?:(?:send|order|have|let|get|tell|direct|dispatch|use|command|instruct|move|sail|deploy)\s+)?"
    r"(?:the\s+|our\s+|my\s+)?"
    r"(?:fleet|navy|ships|squadron|flotilla|admiralty|men-of-war|frigates)\b", re.IGNORECASE)
# Row FUN, S16 (December 14, 2026 — DD0-19's siblings, found by FUN5-81's
# sweep): the fleet as the INSTRUMENT of an attack — "attack Swabia with the
# fleet" opened a pitched battle's card for Soult's corps, as did "use the
# fleet to attack Swabia", "have my fleet attack Swabia" and "order my navy to
# attack Mack" (the lead verbs and "my" above). One reader for the rule and
# for the sea desk that stands in front of it (`fleet_is_told_to_attack`).
_FLEET_INSTRUMENT_RE = re.compile(
    r"\b(?:with|using)\s+(?:the\s+|our\s+|my\s+)?"
    r"(?:fleet|navy|ships|squadron|flotilla|men-of-war|frigates)\b", re.IGNORECASE)


def fleet_is_told_to_attack(command_lower: str) -> bool:
    """DD0-19's rule, asked in one place: the line's subject (or the
    instrument of its attack) is the FLEET, and it carries a verb of attack.
    A fleet does not attack a province — the Admiralty's, never a corps'."""
    return bool((_FLEET_SUBJECT_RE.match(command_lower)
                 or _FLEET_INSTRUMENT_RE.search(command_lower))
                and mentions_attack(command_lower))


# Row FUN, S16 (December 15, 2026): "bring the fleet back to port" is the guard
# posture in the player's own words (SF-CMD-1 W8, October 3) — and a week later
# the march idiom "bring … back to …" (DD0-9) claimed it first: the reply was
# "Which marshal shall march to Porto, Sire?". No pin held the line. A fleet
# brought HOME or to PORT is the Admiralty's order, read before the march.
_FLEET_HOME_RE = re.compile(
    r"\b(?:fleet|navy|squadron|warships)\b.{0,24}"
    r"\b(?:home|(?:back\s+)?(?:to|into|in)\s+(?:its\s+|their\s+|our\s+)?ports?)\b")
_FLEET_OTHER_ERRAND_RE = re.compile(
    r"\b(?:diversion|expedition|embark\w*|landing|feint|sortie|blockade)\b")


def fleet_is_brought_home(command_lower: str) -> bool:
    """The line brings the FLEET home or to port ("bring the navy back to
    port", "call the fleet home") and names none of its other errands."""
    return bool(_FLEET_HOME_RE.search(command_lower)
                and not _FLEET_OTHER_ERRAND_RE.search(command_lower))


_BARE_CABINET_VERB_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|then\s+|now\s+|please\s+|let(?:'s| us)\s+)?"
    r"(?:propose|offer|suggest|negotiate|seek|request|ask|demand|insist\s+on|"
    r"improve|better|warm|mend|repair|strengthen|cultivate|open|"
    r"court|charm|woo|reassure|undermine|"
    r"make\s+(?:friends|peace|an?\s+(?:alliance|pact|treaty|truce|armistice)|amends)|"
    r"seek\s+(?:friendship|peace|an?\s+alliance)|sue\s+for|"
    r"form\s+an?\s+alliance|ally|befriend|approach|treat\s+with|open\s+talks|"
    r"send\s+(?:an?\s+)?(?:(?:diplomatic\s+)?mission|envoy|ambassador|minister|emissary|word)|"
    # DD0-18 (d) (S4 part 4): "Mission to Vienna.", "mission to hesse",
    # "Dispatch an envoy to Naples", "I want an envoy at Hanover".
    r"(?:an?\s+)?(?:diplomatic\s+)?mission\s+to|dispatch\s+(?:an?\s+)?(?:envoy|mission|ambassador|emissary)|"
    r"(?:an?\s+)?envoy\s+(?:to|at)|i\s+want\s+an?\s+(?:envoy|mission|ambassador)|"
    # DD0-9 (October 10, 2026): "alliance with the Ottomans", "I want an
    # alliance with …", "an alliance against Russia with …".
    r"(?:an?\s+)?(?:alliance|pact|treaty|truce|armistice)\s+(?:with|against)|"
    r"i\s+(?:want|would\s+like|wish\s+for|seek)\s+(?:an?\s+)?(?:alliance|peace|truce|treaty|pact))\b",
    re.IGNORECASE)
# The verbs a field order also uses ("offer", "request", "ask", "repair",
# "strengthen", "send") are the Cabinet's only beside a NOUN of state.
_CABINET_NOUN_RE = re.compile(
    r"\b(?:relations?|relationship|ties|standing|rapport|friendship|friends|alliance|"
    r"peace|treaty|armistice|truce|terms|pact|borders|non-?\s?aggression|vassal(?:age)?|"
    # DD0-19 (S4 part 4): "Ask Sardinia for passage through Piedmont"
    r"passage|transit|right\s+of\s+way|"
    r"envoy|ambassador|minister|emissary|amends|tribute|subsidy|subsidies|design|court)\b",
    re.IGNORECASE)
_UNAMBIGUOUS_CABINET_VERB_RE = re.compile(
    r"^\s*(?:so\s+|and\s+|then\s+|now\s+|please\s+|let(?:'s| us)\s+)?"
    r"(?:propose|negotiate|court|charm|woo|reassure|undermine|befriend|"
    r"make\s+(?:friends|peace|amends)|seek\s+(?:friendship|peace)|sue\s+for|"
    r"form\s+an?\s+alliance|ally|treat\s+with|open\s+talks|open\s+(?:our\s+|the\s+)?borders|"
    r"send\s+(?:an?\s+)?(?:diplomatic\s+)?mission|"
    r"(?:an?\s+)?(?:diplomatic\s+)?mission\s+to|dispatch\s+(?:an?\s+)?(?:envoy|mission|ambassador|emissary)|"
    r"(?:an?\s+)?envoy\s+(?:to|at)|i\s+want\s+an?\s+(?:envoy|mission|ambassador)|"
    r"(?:an?\s+)?(?:alliance|pact|treaty|truce|armistice)\s+(?:with|against)|"
    r"i\s+(?:want|would\s+like|wish\s+for|seek)\s+(?:an?\s+)?(?:alliance|peace|truce|treaty|pact))\b", re.IGNORECASE)
_ASKS_FOR_TERMS_RE = re.compile(
    r"\b(?:ask|request|demand|seek|invite)\s+(?:the\s+)?(?:[\w'’-]+\s+){0,3}"
    r"(?:for\s+|to\s+(?:name|state|give|send)\s+)(?:their\s+|its\s+|her\s+|his\s+|peace\s+)?terms\b",
    re.IGNORECASE)


_RELATION_PHRASINGS_RE = re.compile(
    r"\b(?:improve|better|warm|mend|repair|strengthen|build|cultivate|raise|restore)\s+"
    r"(?:up\s+)?(?:our\s+|the\s+|my\s+|france's\s+)?(?:relations?|relationship|ties|standing|rapport|friendship)"
    r"(?:\s+with)?\b|\b(?:make\s+friends|seek\s+friendship|win\s+the\s+friendship\s+of|get\s+closer\s+to"
    r"|be\s+friends|become\s+friends|work\s+on|warm\s+up)(?:\s+with)?\b",
    re.IGNORECASE)
NORMALIZE_RELATION_PHRASINGS = True


def normalize_relation_phrasings(text: str) -> str:
    """RS-7: every way of asking for warmer relations reads as the mission's
    own phrase, "improve relations with"; "open our borders to X" as the
    open-borders proposal's."""
    if not NORMALIZE_RELATION_PHRASINGS or not text:
        return text
    text = _RELATION_PHRASINGS_RE.sub("improve relations with", text)
    return re.sub(r"\bopen\s+(?:our\s+|the\s+)?borders\s+(?:to|for)\b", "open borders with", text, flags=re.I)


def _bare_cabinet_verb(command_lower: str) -> bool:
    text = command_lower or ""
    if not _BARE_CABINET_VERB_RE.match(text):
        return False
    return bool(_UNAMBIGUOUS_CABINET_VERB_RE.match(text) or _CABINET_NOUN_RE.search(text))


def _asks_a_court_for_terms(command_lower: str) -> bool:
    """"ask Austria for terms" / "request that Britain name her terms" —
    the Request Terms lifecycle in the player's words."""
    return bool(_ASKS_FOR_TERMS_RE.search(command_lower or ""))


# DD-1 S8 Step 3 (SFR-D42, October 12, 2026): the ask-back — "ask Spain to
# return Provence", "Talleyrand, ask Spain to give back Provence", "demand
# Provence back from Spain", "request the return of Provence from Spain",
# "have Spain hand Provence over". An ASK verb must open the clause (the
# bare "return to Paris" is a march, and the recall's own); the court is
# checked by the caller against the roster.
_ASKS_A_PROVINCE_BACK_RE = re.compile(
    r"\b(?:ask|asks|request|requests|demand|demands|press|have|get)\b"
    r"(?:(?!\bfor\s+terms\b).){0,60}?"
    r"\b(?:to\s+)?(?:return|give\s+(?:us\s+)?back|hand\s+(?:us\s+)?back|"
    r"hand\s+(?:\S+\s+){0,3}?over|"
    r"restore|cede\s+back|give\s+up|the\s+return\s+of|the\s+restoration\s+of)\b"
    r"|\b(?:ask|asks|request|requests|demand|demands|press)\b.{0,60}?\bback\b"
)


def _asks_a_province_back(command_lower: str) -> bool:
    return bool(_ASKS_A_PROVINCE_BACK_RE.search(command_lower or ""))


# DD-1 S8 Step 3 (SFR-D40): the bid — "bid for Sardinia", "Talleyrand, bid for
# Denmark, 200 gold", "enter the bidding for Saxony", "outbid Britain for
# Denmark", "make our bid for Sardinia".
_BIDS_FOR_A_COURT_RE = re.compile(
    r"\b(?:bid|bids|outbid)\b"
    r"|\benter\s+(?:the\s+)?(?:bidding|auction)\b"
    r"|\bmake\s+(?:a\s+|our\s+|the\s+)?bid\b"
)


def _bids_for_a_court(command_lower: str) -> bool:
    return bool(_BIDS_FOR_A_COURT_RE.search(command_lower or ""))


def _names_a_known_court(command_text: str, game_state) -> bool:
    try:
        from backend.game_logic.diplomatic_dialogue import extract_nation_from_command
        if extract_nation_from_command(command_text):
            return True
    except Exception as exc:
        report(exc, "llm_client._names_a_known_court: import backend.game_logic.diplomatic_dialogue")
    low = (command_text or "").lower()
    world = (game_state or {}).get("world") if isinstance(game_state, dict) else None
    own = str(getattr(world, "player_nation", "") or "").lower()
    for nation in _known_nation_names(game_state) or []:
        if str(nation).lower() == own:
            continue  # "Ile-de-France" names no foreign court
        for form in _name_match_patterns(str(nation)):
            # DD0-9 (October 10, 2026): the plural demonym — "alliance with
            # the Ottomans", "peace with the Prussians".
            if re.search(r"\b" + re.escape(form.lower()) + r"s?\b", low):
                return True
    return False


# WO-20: "break the alliance with Austria" PROPOSED an alliance when
# addressed to Talleyrand (the break keywords are treaty-phrasings only —
# "break treaty" — so the articled and alliance forms fell through to the
# proposal arm, where `extract_proposal_type` read "alliance" as the thing
# to CREATE) and was unparseable when bare. One predicate for the routing
# and the action chain: a break verb + an optional article + a treaty noun.
# "withdraw from" stays the DOWNGRADE family's; truce/armistice are not
# treaties a marshal's court "breaks" by this verb (they lapse or resume).
_TREATY_BREAK_RE = re.compile(
    r"\b(?:break|breaks|breaking|end|ending|cancel|renounce|dissolve|"
    r"terminate|revoke|void|abrogate|nullify|leave|quit|tear\s+up)\s+"
    r"(?:the\s+|our\s+|this\s+|my\s+|that\s+)?"
    r"(?:treaty|alliance|agreement|pact|non-?\s?aggression(?:\s+pact)?|"
    r"open\s+borders|defensive\s+alliance)\b")


def _mentions_treaty_break(command_lower: str) -> bool:
    # DD0-17 (S4 part 3, October 10, 2026): "Repudiate the peace with
    # Prussia" named a marshal called Repudiate.
    return bool(_TREATY_BREAK_RE.search(command_lower)
                or re.search(r"\brepudiate\s+(?:the\s+|our\s+)?(?:peace|treaty|alliance|pact|armistice|truce)\b",
                             command_lower))


# GE-3 "THE CONGRESS OF PARIS" (docs/ENDGAME_PLAN.md §2.3–§2.4): the victory
# arm's two typed verbs. The summons is a verb + "congress" (or the
# Moniteur's own "summon the powers"); "hold" is NEVER a keyword — it is the
# sitting's own word for keeping the provinces, and a marshal's order. The
# sweetener is a PAYMENT verb, gold (a figure or the word), and the thing it
# buys — recognition — or the word the plan gives it ("sweeten").
#
# ⚠ CX-R1: `tools/gen_routed_order_words.py` harvests the words a routing
# branch opens on from what these predicates RETURN. Each predicate therefore
# returns ONLY its verb pattern and tests the object words beforehand, so the
# addressee rule learns `summon` / `convene` / `call` / `offer` / `pay` /
# `sweeten` and never the nouns (`congress`, `recognition`, `gold`).
_CONGRESS_NOUN_RE = re.compile(r"\bcongress\b|\bpowers\b")
_CONGRESS_SUMMONS_RE = re.compile(
    r"\b(?:summon|convene|call)\s+(?:the\s+|a\s+)?(?:great\s+)?"
    r"(?:congress|powers(?:\s+of\s+europe)?)\b")
# GE-3 review #27/#32: the summons is an ORDER only at the head of the line
# — after an address (the Emperor's own, or the minister's) and a word of
# filler — never a clause that merely MENTIONS it ("Ney, attack Mack so we
# can summon the congress" had summoned and dropped the attack). Tested
# BEFORE the verb pattern so the order-word harvest learns only the verbs.
_CONGRESS_HEAD_RE = re.compile(
    r"^\s*(?:(?:sire|emperor|napoleon|your\s+majesty|majesty|talleyrand|diplomat|envoy|"
    r"foreign\s+minister|minister|ambassador)\s*,?\s+)?"
    r"(?:(?:please|now|then|very\s+well|well)\s*,?\s+)?"
    r"(?:(?:i|we)\s+(?:will\s+|shall\s+|must\s+|now\s+)?|let\s+us\s+|let's\s+)?")
# An irreversible act of state FAILS CLOSED on a hedge, a musing, a request
# for instructions or a deferral the PARSE-NEG guards do not read (review
# #32): the line is answered as a question and nothing is spent.
_CONGRESS_HEDGE_RE = re.compile(
    r"\b(?:perhaps|maybe|might|could|would|ought|wonder(?:ing)?|whether|"
    r"thinking|unsure|explain|advise|what\s+if|not\s+sure|remind\s+me|"
    r"tell\s+me|how\s+(?:do|does|to|can|would|should)|"
    r"in\s+(?:\d+|a|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|"
    r"several)\s+turns?)\b")
_EMPEROR_LEAD_RE = re.compile(
    r"^\s*(?:the\s+)?(?:emperor|napoleon|sire|your\s+majesty|majesty)\b")
_DIPLOMAT_LEAD_RE = re.compile(
    r"^\s*(?:talleyrand|diplomat|envoy|foreign\s+minister|minister|ambassador)\b")
_RECOGNITION_WORD_RE = re.compile(
    r"\brecogni(?:tion|[sz](?:e|es|ed|ing))\b|\bsweeten(?:er|ers)?\b")
# Gold named as gold, or a figure attached to it ("1000 gold", "800g") — a
# bare number is not a payment (review #29/#33: "the treaty of 1805").
_GOLD_WORD_RE = re.compile(
    r"\bgold\b|\bducats?\b|(?<![\w.])\d[\d,]*\s*g\b")
# Review #31: a line that names a TREATY is the Cabinet's — "offer Prussia an
# alliance in recognition of …" is an alliance proposal, never gold.
_TREATY_WORD_RE = re.compile(
    r"\b(?:alliance|allied|pact|non[-\s]aggression|open\s+borders|peace|"
    r"guarantee|armistice|truce|treaty|marriage|subsid(?:y|ies|ize))\b")
_SWEETENER_VERB_RE = re.compile(r"\b(?:offer|pay|sweeten)\b")


def _summons_mentioned(command_lower: str) -> bool:
    """The summons named ANYWHERE in the line (the hedge and question read)."""
    if not _CONGRESS_NOUN_RE.search(command_lower):
        return False
    return bool(_CONGRESS_SUMMONS_RE.search(command_lower))


def _summons_the_congress(command_lower: str) -> bool:
    """"summon the congress" / "convene the congress of Paris" / "call the
    congress" / "summon the great powers to Paris" — at the HEAD of the
    line (review #27)."""
    if not _CONGRESS_NOUN_RE.search(command_lower):
        return False
    head = _CONGRESS_HEAD_RE.match(command_lower)
    rest = command_lower[head.end():] if head else command_lower
    return bool(_CONGRESS_SUMMONS_RE.match(rest))


def _offers_a_recognition_sweetener(command_lower: str) -> bool:
    """"offer Prussia 1000 gold for recognition" / "pay Russia 1500 gold to
    recognize the congress" / "sweeten Prussia with 1000 gold" / "offer
    Prussia an 800g sweetener". Checked BEFORE the summons, so "pay Russia …
    to recognize the congress" is a payment and never a summons."""
    if not (_RECOGNITION_WORD_RE.search(command_lower)
            and _GOLD_WORD_RE.search(command_lower)):
        return False
    if _TREATY_WORD_RE.search(command_lower):
        return False
    return bool(_SWEETENER_VERB_RE.search(command_lower))


def _congress_hedged(command_lower: str) -> bool:
    return bool(_CONGRESS_HEDGE_RE.search(command_lower))


def _leads_with_marshal_word(command_lower: str, marshal_names) -> bool:
    """The unmarked address ("Ney attack Mack …"): the line's first word is
    a marshal's name."""
    first = re.match(r"\s*([a-z][a-z'-]*)", command_lower)
    if not first:
        return False
    word = first.group(1)
    return any(word == str(n).lower() or word == str(n).lower().split()[0]
               for n in (marshal_names or []) if n)


# A QUESTION about the Congress, beyond the two verbs ("what is the congress
# of Paris?", "how does the congress work?"). Read only after the strong
# `clause_guards.is_question` has said the line is a question.
_CONGRESS_QUESTION_RE = re.compile(r"\bcongress\b|\bimperial\s+peace\b")


def _asks_about_the_congress(command_lower: str) -> bool:
    return bool(_CONGRESS_QUESTION_RE.search(command_lower))


# SR-5r "THE LAWS" (docs/REFORMS_SPEC.md §8 "The words"): `enact <law>` /
# `repeal <law>` — the Emperor's acts of state. The verb must OPEN the line
# (after an address and a word of filler — the Congress's head rule): a
# clause that merely mentions a law never enacts one. "re-enact" folds to
# "reenact" first, so the CX-R1 order-word harvest learns whole verbs.
_LAW_VERB_RE = re.compile(r"(enact|reenact|repeal)\s+\S")
_LAW_ENACT_RE = re.compile(r"(?:enact|reenact)\s+\S")
_LAW_REPEAL_RE = re.compile(r"repeal\s+\S")
_LAW_WORDS_RE = re.compile(
    r"\b(?:re-?enact|enact|repeal)\s+(.+?)[\s.!]*$", re.IGNORECASE)
# A QUESTION about the laws ("what laws can I enact?", "should we repeal
# the staff?") — read only after `is_question` has said the line asks.
_LAW_QUESTION_RE = re.compile(
    r"\blaws?\b|\breforms?\b|\b(?:re-?)?enact(?:s|ed|ing)?\b|"
    r"\brepeal(?:s|ed|ing)?\b")


def _law_rest(command_lower: str) -> str:
    text = re.sub(r"\bre-enact", "reenact", command_lower)
    head = _CONGRESS_HEAD_RE.match(text)
    return text[head.end():] if head else text


def _enacts_or_repeals_a_law(command_lower: str) -> bool:
    """"enact the Staff" / "re-enact the Grand Quartier General" /
    "repeal the Staff" — at the HEAD of the line."""
    return bool(_LAW_VERB_RE.match(_law_rest(command_lower)))


def _enacts_a_law(command_lower: str) -> bool:
    return bool(_LAW_ENACT_RE.match(_law_rest(command_lower)))


def _repeals_a_law(command_lower: str) -> bool:
    return bool(_LAW_REPEAL_RE.match(_law_rest(command_lower)))


def _asks_about_the_laws(command_lower: str) -> bool:
    return bool(_LAW_QUESTION_RE.search(command_lower))


# VP-1 (S14b part 2, docs/VP1_DESIGNS_SPEC.md §3): `proclaim <road>` — the line
# the Cabinet's road page sends (a typed one is redirected at the client's
# door). The verb must OPEN the line (the Congress's head rule); a question
# or a hedge FAILS CLOSED — answered with the roads, nothing spent. Sited in
# the Cabinet stage, above the families that read "the Rhine" as a march or
# "the Blockade" as a fleet's posture (measured: both had executed).
_PROCLAIM_VERB_RE = re.compile(r"proclaim\s+\S")
_PROCLAIM_WORDS_RE = re.compile(r"\bproclaim\s+(.+?)[\s.!]*$", re.IGNORECASE)
# A question about the Emperor's designs — never another court's ("what are
# Austria's designs?" stays the courts' answer).
_DESIGNS_QUESTION_RE = re.compile(
    r"\b(?:emperor'?s|our|my|imperial|france'?s)\s+designs?\b|\bdesigns? of the empire\b|"
    r"\broads? of the empire\b|\bproclam(?:ation|ations)\b|\bproclaim(?:s|ed|ing)?\b|"
    r"\bacts? of the empire\b")
# VP-1 (S14b part 3, the record §5): `decree <act>` — the road page's Decree
# button (its own head, the Proclaim's guards). "enact the <act>" stays the
# Laws' parse and the executor answers it with the Act (never "no such law").
_DECREE_VERB_RE = re.compile(r"decree\s+\S")
_DECREE_WORDS_RE = re.compile(r"\bdecree\s+(.+?)[\s.!]*$", re.IGNORECASE)
# A question that asks whether to decree ("should we decree the Temple of
# Glory?") — never "what is the Berlin Decree?" (a law's name).
_DECREE_ASK_RE = re.compile(r"\b(?:should|shall|can|could|may|do|would|must)\s+(?:we|i)\s+decree\b")


def _proclaims_a_road(command_lower: str) -> bool:
    """"proclaim the Protector of the Rhine" — at the HEAD of the line."""
    return bool(_PROCLAIM_VERB_RE.match(_law_rest(command_lower)))


def _decrees_an_act(command_lower: str) -> bool:
    """"decree the Temple of Glory" — at the HEAD of the line."""
    return bool(_DECREE_VERB_RE.match(_law_rest(command_lower)))


def _asks_about_the_designs(command_lower: str) -> bool:
    return bool(_DESIGNS_QUESTION_RE.search(command_lower))


# The session exit of September 28, 2026 (its residue): the bare word —
# "laws", like "economy" and "status" — asks for the laws. The exit's laws
# arm typed it and got Berthier's shrug ("this order eludes me").
_LAWS_BARE_RE = re.compile(
    r"^(?:[a-z][\w'’-]*\s*,\s*)?(?:(?:the|our|my)\s+)?(?:laws?|reforms?)"
    r"(?:\s+of\s+(?:the\s+)?state)?[\s.!?]*$")


def _names_the_laws(command_lower: str) -> bool:
    """"laws" / "the laws" / "our laws of state" — the whole line, after an
    address and a word of filler (the Congress's head rule)."""
    return bool(_LAWS_BARE_RE.match(_law_rest(command_lower).strip()))


def _marshal_addressed_law(command_lower: str, marshal_names):
    """"Ney, enact the Staff" / "Ney enact the Staff" — a law order put to
    a marshal in the field: (action, marshal) so the executor can refuse it
    in words (the Admiralty's idiom), else None. Only a line whose order
    OPENS with the verb after the name — "Ney, attack Mack so we can enact
    the Staff" is Ney's attack."""
    match = _LEADING_ADDRESS_RE.match(command_lower)
    if match and match.group(1).strip():
        name = _match_known_name(match.group(1).strip(), marshal_names)
        rest = command_lower[match.end():]
    else:
        first = re.match(r"\s*([a-z][a-z'-]*)\s+", command_lower)
        if not first:
            return None
        name = _match_known_name(first.group(1), marshal_names)
        rest = command_lower[first.end():]
    if not name:
        return None
    rest = re.sub(r"\bre-enact", "reenact", rest).lstrip()
    if _LAW_REPEAL_RE.match(rest):
        return ("repeal_law", name)
    if _LAW_ENACT_RE.match(rest):
        return ("enact_law", name)
    return None


# Slice-11 review round: the peace-intent and treaty-break EARLY routes
# select the diplomatic parser on keyword presence alone, before marshal
# parsing — so `Ney, end the war of attrition` and `Ney, make peace
# impossible` (an aggressive "give no quarter" order) were hijacked to the
# "which court?" nation-picker, Ney dropped. A marshal-addressed sentence
# is a MARSHAL order: if the command LEADS with a player marshal's name,
# the two new routes stand down and it falls to ordinary action parsing
# (pre-slice behaviour — an unparseable one becomes Berthier's honest
# shrug). Talleyrand-addressed commands never reach here (the diplomat
# route fires first), so a legitimate `Talleyrand, end the war` is
# untouched.
_LEADING_ADDRESS_RE = re.compile(r"^\s*(?:" + HONORIFIC + r")?([^,]{1,40}?)\s*,")


def _leads_with_marshal(command_lower: str, marshal_names) -> bool:
    match = _LEADING_ADDRESS_RE.match(command_lower)
    if not match:
        return False
    head = match.group(1).strip()
    return bool(head) and _match_known_name(head, marshal_names) is not None


def _mentions_abstract_restore(command_lower: str) -> bool:
    """The abstract senses of "restore" — none of which is a repair order.

    "restore order in Vienna" / "restore discipline" / "restore morale" all
    matched the repair branch's bare "restore " substring and executed a
    masonry repair at confidence 0.9. The concrete sense ("restore the fort",
    "restore the walls at Ulm") still routes to repair."""
    return bool(re.search(
        r"\brestore\s+(?:the\s+|our\s+|his\s+|their\s+)?"
        r"(?:order|discipline|morale|calm|peace|honou?r|confidence|"
        r"the\s+line|the\s+situation)\b",
        command_lower))


# ════════════════════════════════════════════════════════════════════════════
# DD-0 S4 part 3 (October 10, 2026) — THE SPINE SPLIT. `_parse_with_mock_chain`
# was one 1,700-line, keyword-order-dependent body; it is now a chain of NAMED
# stages along the parse trace's own seams (the cheat and the first-contact
# doors, the sentence-shape guards, the Cabinet routes, the question desk, the
# marshal binding, the meta-commands, the order-verb chain, the target read,
# the finish), each a method below, reading and writing ONE `_ChainState`.
# Every line of the old body is sliced verbatim into its stage — the split is
# byte-identical in behaviour (the corpus, the metamorphic ledger and the
# series pin it). The order of the stages IS the old order of the text; a
# stage that returns a ParseResult ends the chain, as its early return did.
# `tools/gen_routed_order_words.py` walks every `_chain_*` method for the
# routed vocabulary, exactly as it walked the one body.
# ════════════════════════════════════════════════════════════════════════════
@_dataclass
class _ChainState:
    """The mock chain's locals, carried between its stages."""
    command_text: str
    game_state: Optional[Dict]
    command_lower: str = ""
    original_text: str = ""
    requested_type: Optional[str] = None
    known_nations: Dict[str, str] = _field(default_factory=dict)
    known_nations_lower: List[str] = _field(default_factory=list)
    player_roster: List[str] = _field(default_factory=list)
    addressed_marshal: bool = False
    shared_question: bool = False
    stand_down: bool = False
    negation_applied: bool = False
    guarded: Optional[str] = None
    marshal: Optional[str] = None
    player_marshals: list = _field(default_factory=list)
    action: str = "unknown"
    target: Optional[str] = None
    target_stance: Optional[str] = None


class LLMClient:
    """
    Dual-mode LLM client with provider abstraction:
    - Mock mode: Simple keyword matching (free, instant, offline)
    - Live mode: LLM API via configurable provider (Anthropic, Groq)

    Provider is selected via LLM_MODE environment variable:
    - "mock" (default): Keyword matching
    - "anthropic": Claude API
    - "groq": Groq API (fast, cheap)

    Supports BYOK (Bring Your Own Key) for users with their own API keys.
    """

    def __init__(self, use_real_api: bool = None, provider: str = None, api_key: str = None):
        """
        Initialize the LLM client.

        Args:
            use_real_api: DEPRECATED. Use provider or LLM_MODE env var instead.
                         If True, uses "anthropic". If False, uses "mock".
            provider: Override provider selection (one of: mock, anthropic, groq)
            api_key: BYOK - user-provided API key. If provided, overrides env key.
        """
        # Store BYOK key if provided
        self._byok_key = api_key

        # Determine provider from args or environment
        if provider:
            self.provider_name = provider
        elif use_real_api is not None:
            # Backward compatibility
            self.provider_name = "anthropic" if use_real_api else "mock"
        else:
            # Use environment variable
            self.provider_name = os.getenv("LLM_MODE", "mock").lower()

        # Validate provider name
        if self.provider_name not in PROVIDERS:
            print(f"Warning: Unknown LLM_MODE '{self.provider_name}', falling back to 'mock'")
            self.provider_name = "mock"

        # Get provider instance
        self.provider = get_provider(self.provider_name)

        # For backward compatibility, expose use_real_api
        self.use_real_api = self.provider_name != "mock"

        # API key handling - BYOK takes priority
        if self._byok_key:
            self.api_key = self._byok_key
            # Also set on provider for when it makes API calls
            self.provider._api_key = self._byok_key
        else:
            self.api_key = self.provider.get_api_key()

        if self.use_real_api and not self.api_key:
            print(f"Warning: API key not found for provider '{self.provider_name}'. "
                  "Parsing will fall back to mock mode if provider fails.")

        print(f"LLM Client: provider={self.provider_name.upper()}, key_source={self.key_source}")

    @classmethod
    def create(cls, user_api_key: str = None) -> "LLMClient":
        """
        Factory to create appropriate client.

        Args:
            user_api_key: If provided, use BYOK mode. If None, use env config.

        Returns:
            LLMClient configured for mock, inhouse, or byok.
        """
        mode = os.getenv("LLM_MODE", "mock").lower()

        if user_api_key:
            # BYOK - user provided their key
            return cls(use_real_api=True, api_key=user_api_key)
        elif mode in ("live", "anthropic", "groq"):
            # Inhouse - use our master key from env
            return cls(use_real_api=True, provider=mode if mode != "live" else "anthropic")
        else:
            # Mock mode
            return cls(use_real_api=False)

    @property
    def key_source(self) -> str:
        """Return 'none', 'inhouse', or 'byok' for logging/UI."""
        if not self.use_real_api or not self.api_key:
            return "none"
        if self._byok_key:
            return "byok"
        # Check if using env key (inhouse)
        master_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("GROQ_API_KEY")
        if self.api_key == master_key:
            return "inhouse"
        return "byok"

    def parse_command(self, command_text: str, game_state: Optional[Dict] = None) -> Dict:
        """
        Parse a natural language command into structured data.

        FLOW:
        1. Fast parser runs ALWAYS (instant, free, deterministic)
        2. Check if we should try LLM fallback
        3. If LLM tried, validate result before using
        4. Return best result as dict

        Args:
            command_text: The command from the player (e.g., "Ney, attack Wellington")
            game_state: Current game state (optional, for context)

        Returns:
            Dict with parsed command structure (backward compatible format)
        """
        # Step 1: ALWAYS run fast parser first - it's our baseline and safety net
        fast_result = self._parse_with_mock(command_text, game_state)
        _ptrace.decide("mock_chain", "result", _ptrace.mock_summary(fast_result))

        # Step 2: Decide if we should try LLM
        # Skip LLM if: mock mode, high confidence, no game_state, or meta command
        if not self._should_fallback_to_llm(fast_result, game_state):
            return fast_result.to_dict()

        # Step 3: Try LLM provider (only for low-confidence parses)
        print(f"LLM fallback: '{command_text[:40]}...' (confidence={fast_result.confidence})")
        _ptrace.decide("live", "consulted", {"confidence": fast_result.confidence})
        llm_result = self._parse_with_live_provider(command_text, game_state, fast_result)
        _ptrace.decide("live", "result", _ptrace.mock_summary(llm_result))

        # Step 4: Return best result
        # _parse_with_live_provider handles validation and fallback internally
        adopted = llm_result.to_dict()
        if llm_result is not fast_result:
            # WS-12 (row IC, IC-8): the fast parser's OWN numbers ride beside
            # the live answer — the executor reads these, never the figures the
            # model wrote (golden rule 6: the model never moves a number).
            adopted["fast_ambiguity"] = int(fast_result.ambiguity)
            adopted["fast_strategic_score"] = int(fast_result.strategic_score)
            # IC-V1: the guard's blanked clauses are the fast parser's reading
            # of the TEXT — the model never writes (or drops) a condition.
            if fast_result.blanked_clauses and "blanked_clauses" not in adopted:
                adopted["blanked_clauses"] = [dict(b) for b in fast_result.blanked_clauses]
        return adopted

    def _should_fallback_to_llm(self, fast_result: ParseResult, game_state: Optional[Dict]) -> bool:
        """
        Decide if we should try LLM fallback after fast parser.

        Returns False (don't try LLM) if:
        - We're in mock mode (no LLM configured)
        - Fast parser is confident (>= threshold)
        - No game_state (can't build meaningful prompt)
        - Result is a recognized meta command (help, debug, end_turn - fast parser handles these)

        Note: "unknown" action SHOULD try LLM - that's the whole point of the fallback!

        Args:
            fast_result: Result from fast parser
            game_state: Current game state

        Returns:
            True if we should try LLM, False otherwise
        """
        # Mock mode: LLM not available
        if self.provider_name == "mock":
            return False

        # No API key configured: can't call LLM
        if not self.api_key:
            return False

        # Fast parser is confident: trust it
        if fast_result.confidence >= LLM_FALLBACK_CONFIDENCE_THRESHOLD:
            return False

        # PARSE-NEG: a deliberate no-order refusal is TERMINAL, in both modes.
        # The deterministic layer did not fail to understand "Ney, never attack
        # Mack" — it understood it exactly and correctly concluded that no order
        # was given. Handing that sentence to a model under forced tool-use,
        # where every reply must name an action from the enum, is how the
        # forbidden order gets issued after all. A DEVIATION from the
        # BUG_FIXES §PARSE-NEG prescription ("demote below 0.7 so the LLM is
        # consulted"), taken because the guard now recovers the real order
        # whenever one survives the negated clause — "hold your position, do
        # not attack" parses as HOLD and never reaches here — so what remains
        # is only the case where there is nothing for a model to find. Richer
        # conversational handling is CR-6's, on its own gate.
        if fast_result.refusal:
            return False

        # No game state: can't build good prompt (marshals, positions, etc.)
        if game_state is None:
            return False

        # Known meta commands: fast parser handles these perfectly
        # (help, debug, end_turn, status don't need LLM interpretation)
        # NOTE: "unknown" is NOT included here - unknown SHOULD try LLM!
        # FA slice 7 (FA-N9): ONE list — validation.NON_ORDER_ACTIONS, the
        # same set the parser's strategic gate reads.
        if fast_result.action in NON_ORDER_ACTIONS:
            return False

        # All checks passed: try LLM
        return True

    def parse_command_structured(self, command_text: str, game_state: Optional[Dict] = None) -> ParseResult:
        """
        Parse a command and return structured ParseResult.
        Use this for new code that wants the full schema.

        Same flow as parse_command() but returns ParseResult instead of dict.

        Args:
            command_text: The command from the player
            game_state: Current game state (optional)

        Returns:
            ParseResult dataclass with full schema
        """
        # Step 1: Fast parser always runs first
        fast_result = self._parse_with_mock(command_text, game_state)

        # Step 2: Decide if we should try LLM
        if not self._should_fallback_to_llm(fast_result, game_state):
            return fast_result

        # Step 3: Try LLM
        return self._parse_with_live_provider(command_text, game_state, fast_result)

    def fast_parse(self, command_text: str, game_state: Optional[Dict] = None) -> ParseResult:
        """Deterministic keyword-parser pass only — never calls the LLM.

        Used for cheap trial parses (CR-2 sequential-clause split decides
        whether the first clause stands alone before committing to it).
        """
        return self._parse_with_mock(command_text, game_state)

    def reparse_with_llm(self, command_text: str, game_state: Optional[Dict],
                         fast_result_dict: Optional[Dict]
                         ) -> Tuple[Optional[Dict], bool]:
        """CR-2: one forced LLM re-parse after a confident fast parse
        hard-failed downstream (fuzzy-pass error).

        The normal gate short-circuits at confidence >= 0.7, so the LLM
        never saw the "confidently wrong" parse — this is the deliberate
        second consultation. Mock mode always declines (mock stays fully
        playable without an LLM).

        Returns ``(parse_dict_or_None, llm_error)``.

        The second element is why the signature widened (July 18, 2026). This
        used to return only the dict, so when the RETRY itself failed at the
        API layer that fact died here: ``_parse_with_live_provider`` stamps
        ``llm_error`` on the local ParseResult built by ``from_dict``, which is
        a fresh object the caller never sees. The caller therefore could not
        stamp ``llm_error`` onto its failure dict, and main.py's Berthier
        recovery — which reads exactly that flag to avoid stacking blocking
        calls — would fire a THIRD live call on a request whose first two had
        already timed out.

        Returned as an explicit tuple rather than mutating ``fast_result_dict``
        in place: an input argument that quietly becomes an output is the same
        implicit seam that let the signal go missing here in the first place.
        """
        if self.provider_name == "mock" or not self.api_key:
            return None, False
        if not isinstance(game_state, dict):
            return None, False
        # CR-3(c): the parse-stage LLM call for this request already failed
        # at the API layer — the forced retry would stack another blocking
        # ~5s timeout and almost certainly fail the same way.
        if (fast_result_dict or {}).get("llm_error"):
            return None, False
        fast_result = ParseResult.from_dict(fast_result_dict or {})
        retried = self._parse_with_live_provider(command_text, game_state, fast_result)
        if retried is fast_result or retried.mode == "mock":
            # Declined. `fast_result` is the local object the provider stamped,
            # so its llm_error is this retry's own API-failure signal.
            return None, bool(getattr(fast_result, "llm_error", False))
        adopted = retried.to_dict()
        # Row IC, Session 2 (the review, L3): the forced re-parse is a LIVE
        # answer too — the fast parser's own numbers and the clauses its guard
        # blanked ride beside it, as they do on `parse_command`'s road (the
        # model's own figures move nothing; nothing typed is dropped unseen).
        adopted.setdefault("fast_ambiguity", fast_result.ambiguity)
        adopted.setdefault("fast_strategic_score", fast_result.strategic_score)
        if getattr(fast_result, "blanked_clauses", None) and "blanked_clauses" not in adopted:
            adopted["blanked_clauses"] = [dict(b) for b in fast_result.blanked_clauses]
        return adopted, bool(getattr(retried, "llm_error", False))

    def _parse_with_live_provider(
        self,
        command_text: str,
        game_state: Optional[Dict],
        fast_result: ParseResult
    ) -> ParseResult:
        """
        Parse using live LLM provider (Anthropic, Groq, etc.)

        CRITICAL: fast_result is our safety net. If ANYTHING goes wrong with
        the LLM call or validation, we return fast_result. This ensures:
        - No crashes from LLM errors
        - User always gets SOME interpretation
        - Graceful degradation

        Args:
            command_text: Original command
            game_state: Game state for prompt building
            fast_result: Result from fast parser (our fallback)

        Returns:
            Validated LLM result, or fast_result if anything fails
        """
        try:
            # Call provider (may raise exceptions)
            llm_result = self.provider.parse(command_text, game_state)

            # Provider returned but couldn't parse
            if not llm_result.matched:
                print("LLM couldn't parse command, using fast parser result")
                # CR-3(c): carry the API-failure signal onto the fallback —
                # downstream recovery (Berthier, CR-2 forced retry) must not
                # stack a second blocking LLM call on a request whose first
                # LLM call already timed out or errored.
                if llm_result.llm_error:
                    fast_result.llm_error = True
                # IQ9-X3: the live road was taken and answered nothing usable.
                fast_result.live_consulted = True
                return fast_result

            # Validate LLM result against game rules
            # This catches: invalid marshals, invalid actions, hallucinated targets
            valid_marshals = self._extract_valid_marshals(game_state)
            valid_regions = self._extract_valid_regions(game_state)
            valid_targets = self._extract_valid_targets(game_state)

            validated = validate_parse_result(
                llm_result,
                valid_marshals,
                valid_regions,
                valid_targets,
                raw_text=command_text,
            )

            # Validation failed (e.g., LLM hallucinated a marshal name)
            if not validated.matched:
                print(f"LLM result failed validation: {validated.suggestion}")
                print("Falling back to fast parser result")
                # IQ9-X3: the live road was taken; its answer was discarded.
                fast_result.live_consulted = True
                return fast_result

            # Success! Return validated LLM result.
            # CR-3 review fix: providers build ParseResults without client
            # key state, so live results carried key_source="none" — wrong
            # provenance on exactly the path the cheat gate reads it from.
            validated.key_source = self.key_source
            print(f"LLM parse successful: {validated.action} by {validated.marshals}")
            return validated

        except Exception as e:
            # API error, timeout, malformed JSON, etc.
            # Log and return fast result - never crash
            report(e, "llm_client._parse_with_live_provider: the provider")  # TURN-4 (T0-A): the fast result stands in
            fast_result.llm_error = True  # CR-3(c): see matched=False branch
            return fast_result

    def _extract_valid_marshals(self, game_state: Optional[Dict]) -> List[str]:
        """Extract list of valid marshal names from game state."""
        if not game_state:
            return []
        marshals = list(game_state.get("marshals", {}).keys())
        return marshals

    def _extract_valid_regions(self, game_state: Optional[Dict]) -> List[str]:
        """Extract list of valid region names from game state."""
        if not game_state:
            return []
        map_data = game_state.get("map_data", {})
        return list(map_data.keys())

    def _extract_valid_targets(self, game_state: Optional[Dict]) -> List[str]:
        """Extract list of valid targets (regions + enemy marshals +
        friendly marshals + the 'generic' sentinel).

        July 2026 AI audit: the prompt itself instructs the LLM to return
        friendly-marshal targets for SUPPORT ('Davout, support Ney' →
        target 'Ney') and target='generic' for vague orders — the old
        regions+enemies set silently cleared those correct targets, and
        downstream fuzzy extraction could then fabricate a wrong one from
        leftover words."""
        if not game_state:
            return []
        regions = self._extract_valid_regions(game_state)
        enemies = list(game_state.get("enemies", {}).keys())
        friendly = self._extract_valid_marshals(game_state)
        return regions + enemies + friendly + ["generic"]

    # =================================================================
    # BERTHIER PARSE RECOVERY (in-character "Unknown action" replacement)
    # =================================================================

    def generate_berthier_recovery(
        self,
        raw_command: str,
        game_state: Optional[Dict] = None,
        partial_parse: Optional[Dict] = None,
        skip_llm: bool = False,
    ) -> str:
        """
        Generate an in-character Berthier response for unparseable commands.

        Mock mode: template response using real game-state names.
        Live mode: LLM call (Haiku-class), falling back to mock on failure.

        skip_llm (CR-3, audit item c): the parse-stage LLM call for THIS
        request already failed at the API layer — a second blocking call
        would stack another ~5s timeout on top (measured ~10s worst case)
        and most likely fail the same way. Use the mock template directly.

        Always returns a string, never raises.
        """
        game_state = game_state or {}
        partial_parse = partial_parse or {}

        # Mock mode (or a live mode whose LLM already errored) — use template
        if self.provider_name == "mock" or skip_llm:
            return self._berthier_mock_response(raw_command, game_state, partial_parse)

        # Live mode — try LLM, fall back to mock
        try:
            from .prompt_builder import build_berthier_recovery_prompt
            system_prompt, user_prompt = build_berthier_recovery_prompt(
                raw_command, game_state, partial_parse
            )
            response_text, error = self.provider._make_api_request(
                system_prompt, user_prompt
            )
            if error or not response_text:
                print(f"[BERTHIER] LLM call failed ({error}), using mock fallback")
                return self._berthier_mock_response(raw_command, game_state, partial_parse)
            # AAR-29 (CRT-7): the model's suggestions are read back through
            # the game's own parser before the player sees them — an
            # invented commander, an invented verb, a Cabinet sentence the
            # client redirects, is replaced by an order the board takes.
            return self.sanitise_berthier_reply(response_text, game_state)
        except Exception as e:
            report(e, "llm_client.generate_berthier_recovery: the live model")  # TURN-4 (T0-A)
            return self._berthier_mock_response(raw_command, game_state, partial_parse)

    # AAR-29 (Score Mandate Chunk 3, SR-3a part (ii), Sept 26 2026): the live
    # model's one answer in the Creative AAR proposed "Berthier, conduct a
    # diplomatic mission to Bennigsen in Hungary" and "Berthier, propose
    # white peace with Kutuzov in Bohemia" — a verb the game has not, a man
    # on no roster, and a Cabinet sentence the client redirects (ruling G1).
    # The prompt now hands the model the counsel's own lines
    # (`prompt_builder.build_berthier_recovery_prompt`); this is the belt
    # behind that brace. Lever False returns the reply untouched.
    BERTHIER_SUGGESTS_ONLY_ORDERS_THE_GAME_TAKES = True
    _QUOTED_SUGGESTION_RE = re.compile(
        r"(?P<open>[\"“”‘’'])(?P<body>[A-Za-z][^\"“”‘’']{2,90}?)(?P<close>[\"“”‘’'])")

    def _quoted_order_is_taken(self, text: str, game_state: Optional[Dict]) -> bool:
        """Whether a quoted suggestion is an order the board takes TODAY:
        the fast parser reads it (no model), it is a real order — not a
        shrug, a refusal, a question or a meta verb — and not a diplomatic
        sentence, which the client redirects to the Cabinet."""
        try:
            result = self._parse_with_mock_chain(text, game_state)
        except Exception as exc:
            report(exc, "llm_client.LLMClient._quoted_order_is_taken: self._parse_with_mock_chain")
            return False
        if result is None or not getattr(result, "matched", False):
            return False
        action = str(getattr(result, "action", "") or "")
        if action in ("", "unknown", "help", "status", "cheat", "debug"):
            return False
        if getattr(result, "refusal", None) or getattr(result, "question", None):
            return False
        if str(getattr(result, "command_type", "") or "") == "diplomatic":
            return False
        # UI6-X19's live sibling: "Ney, move to Mack" / "Ney, scout Davout"
        # read as orders here and the executor refuses them ("Mack is a
        # commander, Sire, not a province") — a commander is no destination
        # for the province verbs (a MARCH to him is the strategic road's own
        # pursuit or support, and stands).
        target = str(getattr(result, "target", "") or "")
        if (action in ("move", "scout") and target
                and not re.search(r"\bmarch", text or "", re.IGNORECASE)):
            rosters = set(_game_state_dict(game_state, "marshals")) | set(
                _game_state_dict(game_state, "enemies"))
            world = (game_state or {}).get("world")
            if world is not None:
                rosters |= set((getattr(world, "marshals", None) or {}).keys())
            if target in rosters and target not in ((getattr(world, "regions", None) or {})
                                                    if world is not None else {}):
                return False
        return True

    def sanitise_berthier_reply(self, reply: str, game_state: Optional[Dict]) -> str:
        """AAR-29: every quoted suggestion in a LIVE Berthier reply that the
        game would not take is replaced by the counsel's next order, or cut
        with its introducing clause when there is none. Deterministic,
        offline, and the reply's prose is otherwise untouched."""
        if not self.BERTHIER_SUGGESTS_ONLY_ORDERS_THE_GAME_TAKES or not reply:
            return reply
        counsel = [c for c in _counsel_lines(game_state) if c]
        used = 0
        out = []
        last = 0
        for match in self._QUOTED_SUGGESTION_RE.finditer(reply):
            body = match.group("body").strip()
            # Only a suggestion that LOOKS like an order is judged: a
            # quoted word or a quoted address (`"Sire"`) is prose.
            if " " not in body:
                continue
            if self._quoted_order_is_taken(body, game_state):
                continue
            out.append(reply[last:match.start()])
            replacement = None
            while used < len(counsel):
                candidate = counsel[used]
                used += 1
                if candidate.lower() not in reply.lower():
                    replacement = candidate
                    break
            if replacement:
                out.append(f"{match.group('open')}{replacement}{match.group('close')}")
            else:
                out.append("")
            last = match.end()
        if not out:
            return reply
        out.append(reply[last:])
        cleaned = "".join(out)
        # A cut suggestion can leave " or " / "such as " dangling; the
        # cheapest honest repair is to tidy the spacing and the doubled
        # punctuation it leaves.
        cleaned = re.sub(r"\s+(?:or|and)\s+(?=[.?!,;])", "", cleaned)
        cleaned = re.sub(r"(?:such\s+as|for\s+example|perhaps|like)\s*(?=[.?!,;])", "",
                         cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        cleaned = re.sub(r"\s+([.?!,;])", r"\1", cleaned)
        if not self._QUOTED_SUGGESTION_RE.search(cleaned) and counsel:
            cleaned = cleaned.rstrip() + f" A clear order might be '{counsel[0]}'."
        return cleaned

    def _berthier_mock_response(
        self,
        raw_command: str,
        game_state: Dict,
        partial_parse: Dict,
    ) -> str:
        """
        Template-based Berthier response for mock mode.

        Uses real marshal/enemy names from game_state for immersion.
        Three template categories: marshal recognised, target recognised, nothing recognised.
        """
        from .prompt_builder import recovery_action_vocabulary

        # Extract real names for templates
        marshal_names = list(game_state.get("marshals", {}).keys())
        enemy_names = list(game_state.get("enemies", {}).keys())
        # FA slice 7 (FA-80 c): never propose attacking a court we are at
        # peace with — see _hostile_first.
        enemy_names = _hostile_first(game_state, enemy_names)
        first_marshal = marshal_names[0] if marshal_names else "Ney"
        first_enemy = enemy_names[0] if enemy_names else "Wellington"

        # July 18, 2026: was `sorted(VALID_ACTIONS)[:6]`, which recited raw
        # internal ids to the player ("break_square, change_autonomy"). The
        # live prompt had been fixed for this in the F5 pass; the mock template
        # had not. Now both draw from one filtered, surfaced vocabulary — and
        # the sample leads with the verbs a stuck player actually needs.
        _vocab = recovery_action_vocabulary("typed")
        _lead = [a for a in ("attack", "move", "scout", "defend", "fortify",
                             "recruit") if a in _vocab]
        actions_sample = ", ".join(
            _lead + [a for a in _vocab if a not in _lead][:max(0, 6 - len(_lead))])

        recognized_marshal = partial_parse.get("recognized_marshal")
        recognized_target = partial_parse.get("recognized_target")
        # UI6-X12 (Session UI-6, November 13, 2026; R7): every name a template
        # PRINTS is the printed form. The partial parse carries roster KEYS,
        # so "Archduke Charles, status" was answered "Regarding
        # ArchdukeCharles, Sire — … 'Ney, move to ArchdukeCharles'". The keys
        # stay for the lookups (`marshal_title`, `_place_suggestion`); the
        # parser reads the printed form of a name as it reads the key.
        from backend.display_names import humanize_entity_name as _shown
        marshal_names = [_shown(str(n)) for n in marshal_names]
        first_marshal = _shown(str(first_marshal))
        first_enemy = _shown(str(first_enemy))
        _target_key = recognized_target
        recognized_target = _shown(str(recognized_target)) if recognized_target else recognized_target
        _marshal_key = recognized_marshal
        recognized_marshal = _shown(str(recognized_marshal)) if recognized_marshal else recognized_marshal

        # CX5-L5-F5 (Step 7 slice 5a): a line that mentions a retreat the
        # parser read as somebody ELSE'S (the CX-5 noun rule) was answered
        # with "scout" or "defend" — never the retreat, never why.
        if (recognized_marshal and THE_SHRUG_OFFERS_THE_RETREAT
                and _RETREAT_WORD_RE.search(raw_command or "")):
            return (f"Berthier frowns at the dispatch. \"I read the retreat "
                    f"in your words as the enemy's, Sire. To withdraw "
                    f"{recognized_marshal} himself, say '{recognized_marshal}, "
                    f"retreat'; to strike at a foe who falls back, "
                    f"'{recognized_marshal}, attack {first_enemy}'."
                    # S14E-X144: the quoted attack is taught with its free preview.
                    f"{_attack_preview_sentence(recognized_marshal, first_enemy)}\"")
        if recognized_marshal:
            # SF5-X3: the man by his title — a client's general is not a
            # Marshal of the Empire, and the Emperor is not one either.
            _who = marshal_title((game_state or {}).get("world"), _marshal_key)
            templates = [
                (f"Berthier adjusts his spectacles. \"Sire, I understand this concerns "
                 f"{_who}, but I cannot determine the order. "
                 f"Perhaps: '{recognized_marshal}, attack {first_enemy}' or "
                 f"'{recognized_marshal}, move to {_home_example(game_state)}'?"
                 # S14E-X144: the quoted attack is taught with its free preview.
                 f"{_attack_preview_sentence(recognized_marshal, first_enemy)}\""),
                (f"Berthier frowns at the dispatch. \"I see {_who}'s "
                 f"name, Sire, but the instruction is unclear. Valid orders include: "
                 f"{actions_sample}.\""),
                (f"\"Sire, {_who} awaits your command, but I cannot "
                 f"parse this order. Might you mean '{recognized_marshal}, scout' or "
                 f"'{recognized_marshal}, defend'?\" Berthier asks carefully."),
            ]
        elif recognized_target:
            # First contact (Sept 23, 2026): the road law is read before
            # a march is suggested — see `_place_suggestion`.
            _placed = _place_suggestion(game_state, _target_key)
            # UI6-X19: a commander's name is no destination — the line
            # offers the orders the board takes for HIM, never "move to Mack".
            if not _placed:
                _placed = _commander_suggestion(game_state, _target_key)
            templates = [_placed] if _placed else [
                (f"Berthier studies the map. \"Sire, I note the reference to "
                 f"{recognized_target}, but which marshal should act? "
                 f"Try: '{first_marshal}, attack {recognized_target}' or "
                 f"'{first_marshal}, move to {recognized_target}'."
                 # S14E-X144: the quoted attack is taught with its free preview.
                 f"{_attack_preview_sentence(first_marshal, recognized_target)}\""),
                (f"\"Regarding {recognized_target}, Sire — I need a marshal and an action. "
                 f"For example: '{first_marshal}, move to {recognized_target}'.\" "
                 f"Berthier taps the map pointedly."),
            ]
        else:
            # CX-2: the shrug used to name three courts BY HAND —
            # 'propose peace with Prussia', 'Talleyrand, propose alliance with
            # Austria', 'declare war on Prussia'. On the shipped 1805 boot
            # France is at PEACE with Prussia, so the game's own recovery
            # advice was an act of war against a neutral, fifty-two lines
            # below `_hostile_first`, the guard FA-80(c) added to stop exactly
            # that for the ATTACK templates and which the diplomatic ones
            # never inherited. Worse, all three name a road the shipped client
            # REDIRECTS: `main.gd::_redirect_diplomatic_command` intercepts
            # the whole diplomatic family (ruling G1), so the recovery text
            # taught a sentence that cannot be sent.
            #
            # The Cabinet is the door, and it is named as a door. The orders
            # come from `ai/counsel.what_can_i_do` — the SAME source the board
            # desk's `options` kind and the question router read — so nothing
            # is proposed here that the executor would refuse.
            _counsel = _counsel_lines(game_state)
            _offer = (_counsel[0] if _counsel
                      else f"{first_marshal}, attack {first_enemy}")
            _second = (_counsel[1] if len(_counsel) > 1 else "end turn")
            # S14E-X80: an attack the shrug OFFERS (the counsel's own line, never
            # the cold-parse fallback) is taught with its free preview.
            from backend.game_logic.dispatch import attack_preview_hint
            _hint_one = attack_preview_hint(_counsel[:1])
            _hint_two = attack_preview_hint(_counsel[:2])
            _hint_one = f"{_hint_one} " if _hint_one else ""
            _hint_two = f"{_hint_two} " if _hint_two else ""
            templates = [
                (f"Berthier clears his throat. \"Forgive me, Sire, but I cannot interpret "
                 f"that order. Our marshals ({', '.join(marshal_names[:3]) or first_marshal}) "
                 f"await clear commands — '{_offer}', perhaps? "
                 f"{_hint_one}{THREE_DOORS} {_CABINET_DOOR}\""),
                (f"\"Sire, I must confess this order eludes me,\" Berthier admits. "
                 f"\"Shall I relay an order to {first_marshal}? Valid actions include: "
                 f"{actions_sample}. {THREE_DOORS} {_CABINET_DOOR}\""),
                (f"Berthier peers at the dispatch with concern. \"I cannot make sense of "
                 f"this, Sire. A clear order might be: '{_offer}' or "
                 f"'{_second}'. {_hint_two}{THREE_DOORS} {_CABINET_DOOR}\""),
            ]

        return random.choice(templates)

    def _refusal_result(self, original_text: str, reason: str,
                        phrase: str, detail: Optional[Dict] = None) -> ParseResult:
        """PARSE-NEG: the parser understood the sentence and there is no order.

        Deliberately NOT a `matched` result — it carries action "unknown" so
        every downstream consumer (validation, the executor, the campaign log)
        treats it as "nothing was ordered", which is the truth. What makes it
        different from an ordinary shrug is `refusal`: main.py answers it with
        a specific Berthier line naming what the player forbade, instead of the
        generic "I cannot interpret that order".

        Confidence stays at the honest 0.5. It is `_should_fallback_to_llm`
        that declines to escalate (see the comment there), not a fake score.
        """
        _ptrace.decide("guards", "refusal", {"kind": reason, "why": phrase,
                                              **({"detail": detail} if detail else {})})
        return ParseResult(
            matched=False,
            command_type="tactical",
            marshals=[],
            action="unknown",
            target=None,
            ambiguity=75,
            strategic_score=0,
            interpretation=f"No order issued — {phrase}",
            confidence=0.5,
            mode="mock",
            key_source=self.key_source,
            raw_command=original_text,
            refusal=reason,
            refusal_phrase=phrase,
            refusal_detail=detail,
        )

    def _parse_with_mock(self, command_text: str, game_state: Optional[Dict] = None) -> ParseResult:
        """CR-7-5: the mock chain, plus the hand-off it decided.

        The chain below has a dozen `return ParseResult(...)` sites; the
        third verdict is stamped ONCE here rather than at each of them. A
        hand-off rides only a MATCHED, order-bearing result — a refusal, a
        question or an unknown carries none, so nothing downstream can read
        a condition off a sentence that issued no order.
        """
        self._condition_handoff = None
        self._blanked_clauses = None
        result = self._parse_with_mock_chain(command_text, game_state)
        handoff = self._condition_handoff
        self._condition_handoff = None
        blanked = self._blanked_clauses
        self._blanked_clauses = None
        if (handoff is not None and result is not None and result.matched
                and result.action not in ("unknown", None) and not result.refusal):
            result.condition_handoff = handoff
        # IC-V1 (row IC, IC-8): the clauses the guard blanked without refusing
        # ride the same matched, order-bearing result — for the read-back to
        # NAME ("Not taken: 'if outnumbered'"); the order is unchanged by them.
        if (blanked and result is not None and result.matched
                and result.action not in ("unknown", None) and not result.refusal):
            result.blanked_clauses = [
                {"clause": b["clause"], "marker": b["marker"], "kind": b["kind"]}
                for b in blanked
                if handoff is None or b.get("span") != tuple(handoff.get("span") or ())]
        return result

    def _parse_with_mock_chain(self, command_text: str, game_state: Optional[Dict] = None) -> ParseResult:
        """
        Mock parser using simple keyword matching.
        Fast, free, deterministic - perfect for development!

        CR-0: when game_state (the main.py get_llm_game_state() dict) is
        provided, marshal/target/nation extraction uses the LIVE rosters;
        the hardcoded legacy names below survive only as the cold-parse
        fallback (unit tests, no-world calls).
        """
        command_lower = command_text.lower()
        requested_type = None  # Phase 6: player-requested recruit type (for soft correction)
        # CR-0: live nation forms (lower typed form -> canonical key) for
        # the nation-keyed keyword forms below
        known_nations = _extract_known_nations(game_state)
        known_nations_lower = sorted(known_nations)
        # Slice-11 review round: a command that LEADS with a player marshal's
        # name is a marshal order, not a diplomatic overture — the two new
        # keyword routes below (peace-intent, treaty-break) stand down for it.
        _player_roster = (list(_game_state_dict(game_state, "marshals"))
                          or ["Ney", "Davout", "Grouchy", "Drouot"])
        _addressed_marshal = _leads_with_marshal(command_lower, _player_roster)
        st = _ChainState(command_text=command_text, game_state=game_state,
                         command_lower=command_lower, original_text=command_text,
                         requested_type=requested_type,
                         known_nations=known_nations,
                         known_nations_lower=known_nations_lower,
                         player_roster=_player_roster,
                         addressed_marshal=_addressed_marshal)
        for _stage in (self._chain_cheat, self._chain_first_contact,
                       self._chain_guards, self._chain_staff_books, self._chain_cabinet,
                       self._chain_question, self._chain_bind_marshal,
                       self._chain_meta, self._chain_read_action,
                       self._chain_read_target, self._chain_read_slots):
            _result = _stage(st)
            if _result is not None:
                return _result
        return self._chain_finish(st)

    def _chain_cheat(self, st: "_ChainState") -> Optional[ParseResult]:
        """The cheat door: a literal-argument command, read before any routing."""
        command_text, command_lower = st.command_text, st.command_lower

        # ════════════════════════════════════════════════════════════
        # CHEAT/DEBUG COMMANDS: Check FIRST before any keyword routing
        # (Bug 3 fix: cheat commands were caught by
        # diplomat routing because "talleyrand" is in _diplomat_names)
        # ════════════════════════════════════════════════════════════
        if command_lower.startswith("cheat "):
            cheat_parts = command_text[6:].strip().split()
            cheat_type = cheat_parts[0] if cheat_parts else ""
            cheat_args = cheat_parts[1:] if len(cheat_parts) > 1 else []
            return ParseResult(
                matched=True,
                command_type="cheat",
                marshals=[],
                action="cheat",
                target=cheat_type,
                ambiguity=0,
                strategic_score=0,
                interpretation=f"Cheat command: {cheat_type} {' '.join(cheat_args)}",
                confidence=1.0,
                mode="mock",
                key_source=self.key_source,
                raw_command=command_text,
                type="cheat",
                cheat_type=cheat_type,
                cheat_args=cheat_args,
            )
        return None

    def _chain_first_contact(self, st: "_ChainState") -> Optional[ParseResult]:
        """First contact: a greeting, the pause menu, an undo, the goal of the game."""
        command_text = st.command_text

        # ════════════════════════════════════════════════════════════
        # FIRST CONTACT (September 23, 2026): a greeting, a word for the
        # pause menu, an undo, a stuck phrasing, the goal of the game.
        # None of these is an order and none is a question about the
        # board, and every one of them used to draw the same canned
        # shrug — a reply that names neither `help`, `what can I do`
        # nor `status`, and never points `quit` at Esc. ONE source
        # (`ai/first_contact.py`) for the vocabulary and the copy.
        # Sited before the guards and the question arm on purpose —
        # `how do I win` is a syntax question to the manual otherwise
        # — and never in front of the literal-argument meta-commands
        # (the route itself declines `save …`, `load`, `debug`).
        # ════════════════════════════════════════════════════════════
        _first = first_contact_route(command_text)
        if _first is not None:
            if _first["kind"] == "options":
                return ParseResult(
                    matched=True, command_type="tactical", marshals=[],
                    action="status", target=None, ambiguity=5,
                    strategic_score=0,
                    interpretation="First contact — what can be ordered",
                    confidence=0.9, mode="mock", key_source=self.key_source,
                    raw_command=command_text,
                    question={"kind": "options", "subject": "",
                              "subject_type": "board",
                              "asked": command_text},
                )
            return ParseResult(
                matched=True, command_type="tactical", marshals=[],
                action="help", target=None, ambiguity=5, strategic_score=0,
                interpretation=f"First contact — {_first['kind']}",
                confidence=0.9, mode="mock", key_source=self.key_source,
                raw_command=command_text, question=_first,
            )
        return None

    def _chain_guards(self, st: "_ChainState") -> Optional[ParseResult]:
        """PARSE-NEG: the sentence-shape guards (negation, condition, reason, deferral, filler)."""
        command_text, command_lower, game_state = st.command_text, st.command_lower, st.game_state
        _player_roster, guarded = st.player_roster, st.guarded

        # ════════════════════════════════════════════════════════════
        # PARSE-NEG: SENTENCE-SHAPE GUARDS (backend/ai/clause_guards.py)
        #
        # Everything below this block selects an action by scanning for
        # keywords, and a negated sentence carries the SAME keywords as its
        # affirmative — so "Ney, never attack Mack" attacked at confidence
        # 0.95, above the 0.7 LLM-fallback gate, in every mode and with or
        # without a key. The only place a guard can work is here: before any
        # routing reads the text.
        #
        # Clauses are blanked with SPACES, never spliced, so every
        # position-aware rule further down (CR-2 executor eligibility, the
        # "Marshal <Name>" capture, the unresolved-address demotion) keeps its
        # indices. `original_text` stays the record of what the player typed.
        #
        # Runs AFTER the cheat block so a cheat argument is never blanked, and
        # BEFORE diplomatic routing so "don't declare war on Austria" cannot
        # declare one. Debug/save/load are literal-argument commands and are
        # exempted for the same reason as cheat.
        # ════════════════════════════════════════════════════════════
        original_text = command_text
        stand_down = False
        negation_applied = False
        # CRT-3 (CX-X1): the ONE question verdict — computed here and handed
        # to every Cabinet route below, which used to keep a weaker test of
        # its own (a trailing "?" or four openers) and let a question declare
        # war, downgrade an alliance or send a mission.
        _shared_question = is_question(original_text,
                                       _question_subjects(game_state))
        # A QUESTION is exempt from every guard below. The guards exist to stop
        # an ORDER being mis-issued; blanking a question's clauses only destroys
        # the words the routes downstream need — it took
        # "Talleyrand, should we declare war on Prussia?" (a working advisory
        # request) down to a bare address and a marshal-typo error.
        if not (command_lower.startswith(("/debug", "debug ", "save"))
                or command_lower.strip() == "load"
                or is_question(command_text,
                               _question_subjects(game_state))):
            stand_down = mentions_stand_down(command_lower)
            # CR-7-5 (CQ-7): the condition verdict is ALSO taken on the
            # PRE-negation text. `attack Mack if he is not fortified` had its
            # negation blanked first, which shrank the `if` clause under the
            # two-word floor — so the negated twin FOUGHT (measured: muster +
            # battle, 1 AP) while `attack Mack if he is fortified` was refused.
            # Re-asking the floor against the untouched sentence flips 0 of
            # 449 corpus rows (the memo's counterfactual, carried here).
            _all_roster = _player_roster + list(_game_state_dict(game_state, "enemies"))
            _pre_verdict = strip_condition_clauses_with_handoff(
                command_text, friendly_names=_player_roster,
                roster_names=_all_roster)
            guarded, negation_applied = strip_negated_clauses(command_text)
            _ptrace.note("guards", "strip_negated_clauses", command_text, guarded)
            # DD0-7 (October 10, 2026): "attack Mack and also do not attack
            # Mack" — the forbidden clause names the SAME order the residue
            # gives. A contradiction is a question, never the attack.
            if negation_applied:
                _forbidden = _blanked_words(command_text, guarded)
                _residue = set(re.findall(r"[a-z][a-z'’-]+", guarded.lower()))
                if len(_forbidden) >= 2 and _forbidden <= _residue:
                    return self._refusal_result(
                        original_text, "contradiction",
                        "an order and its prohibition in one breath",
                        detail={"clause": " ".join(sorted(_forbidden))})
            _verdict = strip_condition_clauses_with_handoff(
                guarded, friendly_names=_player_roster, roster_names=_all_roster)
            _ptrace.note("guards", "strip_condition_clauses", guarded, _verdict.text,
                         refuse=_verdict.refuse, handoff=bool(_verdict.handoff))
            guarded, condition_refuses = _verdict.text, _verdict.refuse
            condition_refuses = condition_refuses or _pre_verdict.refuse
            _refusing_clause = (_verdict.refusing_clause
                                or _pre_verdict.refusing_clause)
            # CR-7-5 — THE THIRD VERDICT, and it fails closed: the hand-off
            # rides only when the residue is a HOLD. "when Davout arrives,
            # attack" is PARSE-NEG's own pinned refusal and stays one; a
            # hold NOW until he arrives is the honest reading of "hold
            # Lorraine when Ney arrives", and the echo says so.
            condition_handoff = _verdict.handoff
            if condition_handoff is not None:
                from backend.ai.strategic_parser import clause_is_a_hold_order
                if condition_refuses or not clause_is_a_hold_order(guarded):
                    condition_handoff = None
                    condition_refuses = True
                    _refusing_clause = _refusing_clause or _verdict.handoff["clause"]
            self._condition_handoff = condition_handoff
            self._blanked_clauses = list(_verdict.blanked)   # IC-V1
            # CRT-1 (CQ-32 / CX5-L5-F1): THE REASON IS NOT THE ORDER. A
            # third-party reason clause — "as they attack", ", Mack is
            # attacking", "because the Austrians are storming the bridge"
            # — is blanked AFTER the question and condition guards, so a
            # condition keeps its refusal or hand-off and only the enemy's
            # verb is removed from what the chain below may read. Measured
            # before this line: `Ney, retreat as they attack` FOUGHT.
            _foes = foe_names_for_guards(game_state, text=guarded)   # UI6-X10
            _reason_spans = reason_clause_spans(guarded, foes=_foes,
                                                friends=_player_roster)   # UI6-X70
            _reason_clause = (guarded[_reason_spans[0][0]:_reason_spans[0][1]]
                              .strip(" ,") if _reason_spans else "")
            _b = guarded
            guarded, reason_applied = strip_reason_clauses(
                guarded, foes=_foes, friends=_player_roster)
            _ptrace.note("guards", "strip_reason_clauses", _b, guarded)
            # FA-7: "not YET" is not "not that". The guards above knew every
            # way to forbid an order and none to postpone one, so "Ney, delay
            # the attack" fought a real battle at 0.95 confidence — above the
            # escalation gate, so no key in any mode could have corrected it.
            _b = guarded
            guarded, deferral_applied = strip_deferred_clauses(guarded)
            _ptrace.note("guards", "strip_deferred_clauses", _b, guarded)
            # ⛔ TWO MARSHALS, ONE DEFERRED — REFUSE, never re-address.
            #
            # "Ney, hold your position for now, Davout attack Mack" blanked
            # the clause `Ney,` governed and left `Davout attack Mack`
            # standing under his address, so NEY marched into Swabia and
            # lost 1,164 men on a sentence that ordered him to STAND STILL.
            # FA-7's own headline defect, re-created by FA-7's own fix, and
            # the same shape as the P1 the preceding slice shipped.
            #
            # Blanking the address is NOT enough: `CommandParser.parse` runs
            # its own word scan over the raw utterance, so it re-binds Ney
            # anyway (measured — the two-producers-in-series pattern this
            # slice met three times). The honest answer is FA-50's own rule:
            # one order at a time. A residue that names NO other marshal is
            # still the addressee's, and stands — "Ney, delay the attack and
            # move to Swabia" moves Ney, which is what he was told to do.
            if deferral_applied:
                _addr = ADDRESS_TOKEN_RE.match(original_text)
                if _addr and address_governs_only_deferred_text(
                        original_text, guarded, _addr.end()):
                    # A SECOND ORDER NAMES ITS MARSHAL FIRST. Testing merely
                    # for another marshal ANYWHERE in the residue was found
                    # inert by the sweep, and chasing that showed it was also
                    # wrong: "Ney, delay the attack and support Davout" names
                    # Davout as the OBJECT of Ney's own order, and would have
                    # been refused. Subject position is the discriminator.
                    _addressee = _addr.group(1).strip().lower()
                    _residue = re.sub(r"^[\s,;.!?]*(?:and|then|but)?\s*", "",
                                      guarded[_addr.end():], flags=re.I)
                    if any(re.match(re.escape(name.lower()) + r"\b",
                                    _residue.lower())
                           for name in _player_roster
                           if name.lower() != _addressee):
                        return self._refusal_result(
                            original_text, "deferral",
                            "two orders, one of them for a later turn")

            # A condition the engine cannot hold open. Issuing the order NOW is
            # the defect: "if Mack advances fall back to Alsace" marched on the
            # turn it was typed, at the highest confidence in the whole set.
            if condition_refuses:
                # CR-7-4: the refusing CLAUSE rides with the verdict, and
                # whether it names one of our own marshals arriving — so the
                # reply can stop blaming the enemy for a friendly arrival.
                _detail = {"clause": _refusing_clause or ""}
                _arrival = re.search(
                    r"\b(?:" + HONORIFIC + r")?([A-Za-z][A-Za-z'’-]*)\s+arrives?\b",
                    _refusing_clause or "", re.IGNORECASE)
                if _arrival and any(_arrival.group(1).lower() == n.lower()
                                    for n in _player_roster):
                    _detail["friendly_arrival"] = _arrival.group(1)
                return self._refusal_result(
                    original_text, "conditional",
                    "a conditional order (the engine holds no 'if')",
                    detail=_detail)

            # The negation consumed every word that could have named an order.
            # Checked here because the diplomatic routes below return EARLY —
            # without it, "Talleyrand, do not propose peace with Austria" fell
            # through on the bare-address rule and opened the nation picker.
            if negation_applied or deferral_applied or reason_applied:
                address = ADDRESS_TOKEN_RE.match(original_text)
                if not has_executable_residue(
                        guarded, address.group(1) if address else None):
                    # FA-7: a deferral is not a prohibition and must not be
                    # answered as one — the player did not forbid the order,
                    # they named a time the engine cannot hold. Negation wins
                    # the label when both fired ("never attack, delay it" is
                    # a refusal first).
                    if negation_applied:
                        return self._refusal_result(
                            original_text, "negation", "an order NOT to act")
                    if deferral_applied:
                        return self._refusal_result(
                            original_text, "deferral",
                            "an order for a later turn")
                    # CRT-1: the sentence was ONLY the enemy's movements —
                    # "as they attack", "they are storming the bridge" —
                    # and named nothing of ours to do. Refused with the
                    # clause quoted, never shrugged at as unparseable.
                    return self._refusal_result(
                        original_text, "reason",
                        "the enemy's movements, not an order of ours",
                        detail={"clause": _reason_clause})

            command_text = guarded
            command_lower = guarded.lower()
            # WO-6 (slice 11): a leading filler ("no wait, …", "hold on, …")
            # is blanked for the keyword match — same-length, so the
            # position-aware rules below still index into `command_text`.
            _b = command_lower
            command_lower = strip_leading_filler(command_lower)
            _ptrace.note("guards", "strip_leading_filler", _b, command_lower)

        st.command_text, st.command_lower = command_text, command_lower
        st.original_text, st.stand_down, st.negation_applied = original_text, stand_down, negation_applied
        st.shared_question, st.guarded = _shared_question, guarded
        return None

    def _chain_staff_books(self, st: "_ChainState") -> Optional[ParseResult]:
        """Row IC, directives: the staff's two free books — a named army (form · add · remove · disband) and the goal of a war."""
        # Read BEFORE the Cabinet's routes: an army's name may hold a court's
        # or a province's ("Army of Italy"), and "war goal" stood among the war
        # PURPOSE's keywords. Each reader is anchored on the whole line and is
        # the one its executor fills the order from
        # (`armies.read_order` / `war_goals.read_order`), so the words that
        # choose the action are the words that carry it. A question and a
        # negated line are never these.
        if st.shared_question or st.negation_applied or st.stand_down:
            return None
        world = (st.game_state or {}).get("world") if isinstance(st.game_state, dict) else None
        text = st.original_text or st.command_text
        from backend.game_logic import armies as _armies
        from backend.game_logic import war_goals as _war_goals
        roll = _armies.read_order(world, text) if world is not None else None
        if roll is not None:
            action = "army"
            return ParseResult(
                matched=True, command_type="tactical", marshals=[], action=action,
                target=str(roll.get("name") or "") or None, ambiguity=5, strategic_score=0,
                interpretation=f"The roll of an army: {roll['op']} {roll.get('name') or ''}".strip(),
                confidence=0.95, mode="mock", key_source=self.key_source, raw_command=text)
        goal = _war_goals.read_order(text) if _war_goals.a_war_has_a_goal() else None
        if goal is not None:
            action = "set_war_goal"
            return ParseResult(
                matched=True, command_type="tactical", marshals=[], action=action,
                target=str(goal.get("what") or goal.get("court") or "") or None,
                ambiguity=5, strategic_score=0,
                interpretation=f"The goal of a war: {goal['op']}",
                confidence=0.95, mode="mock", key_source=self.key_source, raw_command=text)
        return None

    def _chain_cabinet(self, st: "_ChainState") -> Optional[ParseResult]:
        """The Cabinet routes: the war purpose, the bargain, the settlement, the Congress, the laws, the desks, Talleyrand and the state verbs."""
        command_text, command_lower, game_state = st.command_text, st.command_lower, st.game_state
        original_text, _shared_question = st.original_text, st.shared_question
        _addressed_marshal, _player_roster = st.addressed_marshal, st.player_roster
        known_nations = st.known_nations

        # ════════════════════════════════════════════════════════════
        # DIPLOMAT ROUTING (Phase 8 Session 3): Check for Talleyrand
        # BEFORE marshal parsing. Diplomatic commands route to
        # _parse_diplomatic_command() and return early.
        # ════════════════════════════════════════════════════════════
        # WPS-A: Set war purpose keywords. Check before the generic diplomat
        # route so "Talleyrand, set war purpose..." keeps the objective fields.
        # (Row IC, directives: "set war goal" left this list — the war GOAL is
        # the army's aim, the staff's own book, read above; the PURPOSE keeps
        # its four spellings.)
        _war_purpose_keywords = [
            "set war purpose", "war purpose", "set objective",
            "declare purpose",
        ]
        if any(kw in command_lower for kw in _war_purpose_keywords):
            return self._parse_set_war_purpose(command_text, command_lower)

        # WB-C: Repudiate bargain keywords
        _repudiate_keywords = [
            "repudiate bargain", "break bargain", "renounce bargain",
            "cancel bargain", "void bargain", "repudiate the bargain",
        ]
        if any(kw in command_lower for kw in _repudiate_keywords):
            return self._parse_repudiate_bargain(command_text, command_lower)

        # Imperial Settlement common-peace keywords route to diplomacy
        # (`propose_common_peace` action). Distinct from bilateral
        # `propose peace` so the parser routes to the C2 settlement
        # pipeline instead of the bilateral proposal flow. The "common
        # peace" / "general peace" / "settlement with" wording is the
        # spec §11 contract.
        _common_peace_keywords = [
            "common peace", "general peace", "settle the war with",
            "open settlement with", "settle with",
        ]
        if any(kw in command_lower for kw in _common_peace_keywords):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # SC-30 / Slice G1: Request Terms lifecycle keywords route to
        # diplomacy without requiring "Talleyrand".
        _request_terms_keywords = ["request terms", "request their terms"]
        if (any(kw in command_lower for kw in _request_terms_keywords)
                or _asks_a_court_for_terms(command_lower)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # ════════════════════════════════════════════════════════════
        # GE-3 "THE CONGRESS OF PARIS" (docs/ENDGAME_PLAN.md §2.3–§2.4) —
        # the summons and the sweetener, the Emperor's own acts of state.
        #
        # Sited ABOVE the Talleyrand route, which swallowed "Talleyrand,
        # summon the congress" whole and opened a nation-less PROPOSAL
        # (measured before this block), and above every family that reads
        # "peace" — FINAL-21's which-nation ask would otherwise answer
        # "summon the Congress for the Imperial Peace" with a court picker.
        # The sweetener is read FIRST: "pay Russia 1500 gold to recognize the
        # congress" names the Congress and is a payment, never a summons.
        #
        # A QUESTION FAILS CLOSED. The strong `clause_guards.is_question` is
        # read on what the player TYPED (the Cabinet's own weak test lets
        # "can we request terms from Austria" execute) — "can we summon the
        # congress" is answered with the gate terms and never summons. A
        # negated summons never reaches here: PARSE-NEG refused it above.
        # ════════════════════════════════════════════════════════════
        # Review round (#27): a line LED by a marshal is a marshal order —
        # the Congress route stands down for it, as the peace-intent and
        # treaty-break routes do (a reason clause that MENTIONS the summons
        # had summoned and dropped the order). Review #28: a line put to
        # the minister and ending in "?" is a question, as it is for every
        # other Cabinet verb. Review #32: a hedge fails closed.
        # The Emperor is the one marshal who IS the summoner — "Emperor,
        # summon the congress" / "Napoleon, summon …" is the act itself.
        _congress_marshal_led = ((_addressed_marshal
                                  or _leads_with_marshal_word(command_lower, _player_roster))
                                 and not _EMPEROR_LEAD_RE.match(command_lower))
        _congress_named = (_summons_mentioned(command_lower)
                           or _offers_a_recognition_sweetener(command_lower))
        if not _congress_marshal_led and (
                (_congress_named or _asks_about_the_congress(command_lower))
                and (is_question(original_text, _question_subjects(game_state))
                     or (_DIPLOMAT_LEAD_RE.match(command_lower)
                         and original_text.rstrip().endswith("?")))):
            return self._congress_question(original_text)
        if not _congress_marshal_led and _congress_named and _congress_hedged(command_lower):
            return self._congress_question(original_text)
        if not _congress_marshal_led and _offers_a_recognition_sweetener(command_lower):
            action = "recognition_sweetener"
            return self._parse_congress_command(
                action, command_text, command_lower, known_nations,
                game_state)
        if not _congress_marshal_led and _summons_the_congress(command_lower):
            action = "summon_congress"
            return self._parse_congress_command(
                action, command_text, command_lower, known_nations,
                game_state)

        # ════════════════════════════════════════════════════════════
        # SR-5r "THE LAWS" (docs/REFORMS_SPEC.md §8) — `enact <law>` /
        # `repeal <law>`. Sited ABOVE every family that reads a law's NAME
        # as its own order word (the recon measured: "the Military
        # Reorganisation Commission" is recruit_marshal's noun, "the Train
        # des Équipages" drill's verb, "the Horse Guards Reforms" hold's).
        # The Congress's three guards, read the same way: a line LED by a
        # marshal stands down; a question or a hedge FAILS CLOSED — it is
        # answered with the court's laws and nothing is spent.
        # ════════════════════════════════════════════════════════════
        _law_order = _enacts_or_repeals_a_law(command_lower)
        _misaddressed_law = (_marshal_addressed_law(command_lower, _player_roster)
                             if _congress_marshal_led else None)
        if _misaddressed_law:
            return self._parse_law_command(
                _misaddressed_law[0], command_text, marshal=_misaddressed_law[1])
        if not _congress_marshal_led and (
                (_law_order or _asks_about_the_laws(command_lower))
                and is_question(original_text, _question_subjects(game_state))):
            return self._laws_question(original_text)
        if not _congress_marshal_led and _law_order and _congress_hedged(command_lower):
            return self._laws_question(original_text)
        if not _congress_marshal_led and _names_the_laws(command_lower):
            return self._laws_question(original_text)
        if not _congress_marshal_led and _repeals_a_law(command_lower):
            action = "repeal_law"
            return self._parse_law_command(action, command_text)
        if not _congress_marshal_led and _enacts_a_law(command_lower):
            action = "enact_law"
            return self._parse_law_command(action, command_text)
        # VP-1 (S14b part 2): the road page's Proclaim — the Laws' guards.
        _proclaim_order = _proclaims_a_road(command_lower)
        if not _congress_marshal_led and (
                (_proclaim_order or _asks_about_the_designs(command_lower))
                and is_question(original_text, _question_subjects(game_state))):
            return self._designs_question(original_text)
        if not _congress_marshal_led and _proclaim_order and _congress_hedged(command_lower):
            return self._designs_question(original_text)
        if not _congress_marshal_led and _proclaims_a_road(command_lower):
            action = "proclaim_design"
            return self._parse_proclaim_command(action, command_text)
        # VP-1 (S14b part 3): the road page's Decree — the Proclaim's guards.
        _decree_order = _decrees_an_act(command_lower)
        if not _congress_marshal_led and (_decree_order or _DECREE_ASK_RE.search(command_lower)) \
                and is_question(original_text, _question_subjects(game_state)):
            return self._designs_question(original_text)
        if not _congress_marshal_led and _decree_order and _congress_hedged(command_lower):
            return self._designs_question(original_text)
        if not _congress_marshal_led and _decrees_an_act(command_lower):
            action = "decree_act"
            return self._parse_decree_command(action, command_text)

        # The session exit of September 28, 2026 (its residue): "how many
        # diplomatic points do I have?" — "diplomatic" holds "diplomat", one
        # of the diplomat's address names below, so the count opened
        # Talleyrand's assessment (and, answered with its first options, a
        # peace proposal). A count of the Emperor's own points and orders is
        # the desk's (`question_desk` kind "points").
        from .question_desk import classify_points_question
        _points_question = classify_points_question(original_text)
        if _points_question:
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="status",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation="Question — points",
                confidence=0.9,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question=_points_question,
            )
        # Row FUN, S16 (December 16, 2026): the same trap, one question on.
        # "what are diplomatic points" — the bare name, no count asked —
        # opened Talleyrand's assessment and moved the board. The glossary's
        # (`state_desk`, the rule "dp"; "what is AP" is its twin).
        from .state_desk import _norm as _desk_norm, _short_name_key
        _short_name = _short_name_key(_desk_norm(original_text))
        if _short_name:
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="status",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation=f"Question — what {_short_name.upper()} is",
                confidence=0.9,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question={"kind": "rule", "subject": _short_name,
                          "subject_type": "rule", "named": True},
            )

        # SF-CMD-1 W3 (Oct 3, 2026): "reward Lannes" / "reward Marshal Ney"
        # — the Reward desk: the man's expectation and each instrument's
        # terms, and the client opens his Reward dialog (`open_reward_for`).
        _reward_ask = _reward_request(original_text, _player_roster)
        if _reward_ask:
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="status",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation=f"Reward desk — {_reward_ask}",
                confidence=0.9,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question={"kind": "reward", "subject": _reward_ask,
                          "subject_type": "marshal"},
            )

        # Route to diplomacy if addressed to Talleyrand (or diplomat synonyms)
        # DD0-19 (S4 part 4): the gold INVESTED in a vassal is the vassal
        # desk's even when the minister is addressed — "Talleyrand, invest in
        # the Kingdom of Italy, 200" had fallen to the proposal arm's bare
        # card ("I await your instructions").
        if (any(name in command_lower for name in DIPLOMAT_ADDRESS_NAMES)
                and not _idioms.invest_gold(
                    command_lower,
                    st.known_nations_lower + [display_nation(n).lower() for n in set(known_nations.values())])):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Break/downgrade treaty commands route to diplomacy even without "Talleyrand"
        _break_keywords = [
            "cancel treaty", "break treaty", "renounce treaty", "end treaty",
            "tear up treaty", "abrogate", "dissolve treaty", "terminate treaty",
            "nullify treaty", "revoke treaty", "cancel agreement",
            "end agreement", "void treaty",
        ]
        _downgrade_keywords = ["downgrade", "reduce commitment", "step down relations",
                               "lower relations", "cool relations"]
        if (any(kw in command_lower for kw in _break_keywords + _downgrade_keywords)
                or (_mentions_treaty_break(command_lower) and not _addressed_marshal)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # WO slice 11 (§2 H-15): a peace overture routes to diplomacy BEFORE
        # the war keywords below can read "end the war ON any terms" as a
        # declaration; `_parse_diplomatic_command` finishes the job. Review
        # round: never for a marshal-addressed order (`Ney, end the war of
        # attrition` is Ney's business, not Talleyrand's).
        if (_mentions_peace_intent(command_lower) and not _addressed_marshal
                and not _names_the_bond(command_lower)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # War declaration commands route to diplomacy (R10)
        _war_keywords = [
            "declare war on", "declare war against",
            "go to war with", "go to war against",
            "war on ", "war against ",  # trailing space prevents "warden"/"warning"
            "open hostilities", "declare hostilities",
            "invade ", "launch war",
        ]
        # DD0-6 (October 10, 2026): "War with Portugal. Inform their
        # ambassador." — the declaration phrased as a fact, at the head.
        if (not _names_the_bond(command_lower)) and (
                any(kw in command_lower for kw in _war_keywords)
                or re.match(r"^\s*war\s+(?:with|on|against)\s+[a-z]", command_lower)
                # DD0-17 (S4 part 3): the terse "declare war saxony".
                or re.search(r"\bdeclare\s+war\b", command_lower)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Ultimatum commands route to diplomacy (R21)
        _ultimatum_keywords = [
            "ultimatum to", "give ultimatum", "issue ultimatum",
            "final offer to", "demand surrender",
            "submit or face", "accept or face war",
            "send ultimatum", "deliver ultimatum",
            "surrender or", "submit or",
        ]
        if any(kw in command_lower for kw in _ultimatum_keywords):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Memory and Pressure v2.4.3 — B-B7 Make Amends keywords route to
        # diplomacy without requiring "Talleyrand" (spec §8.6.1).
        _amends_keywords = [
            "make amends", "offer amends", "amends with", "amends to",
            "repair relations", "offer reparations", "send reparations",
        ]
        if any(kw in command_lower for kw in _amends_keywords):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # DD-1 S8 Step 3 (October 12, 2026): the ask-back and the bid route to
        # the Cabinet without the address when they name a court — never for
        # a marshal-addressed order ("Ney, get Provence back" is Ney's).
        if (not _addressed_marshal
                and (_asks_a_province_back(command_lower) or _bids_for_a_court(command_lower))
                and any(re.search(r"(?<![a-z])" + re.escape(n), command_lower)
                        for n in st.known_nations_lower)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Alliance keywords route to diplomacy (R137)
        _ally_keywords = [
            "ally with", "ally against", "become allies", "form alliance",
            "form an alliance", "make alliance", "join forces with",
            "unite with", "unite against",
        ]
        if any(kw in command_lower for kw in _ally_keywords):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Proposal keywords route to diplomacy (without Talleyrand)
        _proposal_keywords = [
            "propose peace", "propose alliance", "propose armistice",
            "propose treaty", "propose vassalization", "propose vassal",
            "offer peace", "offer alliance", "offer armistice",
            "negotiate peace", "negotiate alliance", "negotiate with",
            "sue for peace", "seek peace", "make peace",
            "sign treaty", "sign peace", "peace with",
            "open borders with", "non-aggression with", "non aggression with",
            "defensive alliance", "pact with",
        ]
        # Review round: the same marshal-address guard the peace-intent route
        # carries, applied to this PRE-EXISTING proposal route — `make peace`
        # / `sue for peace` have always been proposal keywords, so
        # `Ney, make peace impossible` (an aggressive order) was hijacked to
        # the "which court?" picker long before slice 11. No pin addresses a
        # proposal to a marshal (proposals go to Talleyrand, who routes
        # first), so guarding it is safe.
        if (any(kw in command_lower for kw in _proposal_keywords)
                and not _addressed_marshal):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)

        # Mission keywords route to diplomacy (without Talleyrand)
        # V2-62: "court" uses word boundary to prevent matching "court martial"
        _mission_keywords = [
            "improve relations with", "charm ",
            # IQ-10 (Sept 19, 2026): the game says "gather intelligence on" in its
            # own voice — `diplomatic_dialogue.MISSION_DESCRIPTIONS["GATHER_INTEL"]`,
            # which is the sentence the confirmation prints — while only the
            # abbreviation parsed, so a player who echoed the game got Berthier's
            # shrug (found by the IQ-10 payload capture, whose own staging used the
            # long form).
            "gather intel on", "gather intelligence on", "spy on ", "undermine ",
            "reassure ", "send envoy to", "send diplomat to",
        ]
        if any(kw in command_lower for kw in _mission_keywords):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)
        if re.search(r'\bcourt\b(?!\s+martial)', command_lower):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)
        # SF-CMD-1 W4 / RS-7 (Oct 3, 2026): A BARE CABINET VERB NAMING A
        # COURT IS THE CABINET'S. "propose an alliance to Prussia", "offer
        # Austria an armistice", "improve our relations with Prussia", "make
        # friends with Saxony" shrugged without "Talleyrand," in front (the
        # proposal list matched only the article-less "propose alliance").
        # Gated: no marshal addressed or at the head (CX-R1's rule), a verb of
        # state at the head of the sentence, and a court the parser knows.
        if (THE_CABINET_VERBS_NEED_NO_ADDRESS and not _addressed_marshal
                and not _leads_with_marshal_word(command_lower, _player_roster)
                and _bare_cabinet_verb(command_lower)
                and _names_a_known_court(command_text, game_state)):
            return self._parse_diplomatic_command(
                command_text, command_lower, question=_shared_question)
        return None

    def _chain_question(self, st: "_ChainState") -> Optional[ParseResult]:
        """PARSE-NEG: a question is not an order — the question desk."""
        original_text, game_state = st.original_text, st.game_state

        # ════════════════════════════════════════════════════════════
        # PARSE-NEG: A QUESTION IS NOT AN ORDER.
        # "how do I attack?" issued the attack at confidence 0.80 and "can I
        # attack Mack?" at 0.90 — a player asking how the game works lost a
        # corps for it. Two other question forms were WORSE than wrong: the
        # marshal fuzzy scan turned "should I attack?" into "Did you mean
        # 'Soult'?" and "does fortify help?" into "Did you mean 'Davout'?".
        #
        # Sited AFTER diplomatic routing on purpose: Talleyrand's desk has its
        # own, better answer for a question ("Talleyrand, should we declare war
        # on Prussia?" -> diplomatic_advisory), and the feasibility/advisory
        # arms already read the question mark themselves.
        #
        # `help` rather than a refusal because it is the honest answer to
        # "how do I ..." — it costs no AP and it is what a bare "?" already
        # does. A question-answering Berthier belongs to CR-6.
        # ════════════════════════════════════════════════════════════
        # Read the ORIGINAL: the clause guards above may have blanked the very
        # question mark or subject the test keys on ("why can't I move?").
        if is_question(original_text, _question_subjects(game_state)):
            # FA slice 7 (FA-D25's cheap join): a FACT question the intel
            # report already answers ("where is Mack?", "who holds Swabia?",
            # "what is Davout doing?", "how many men does Ney have?") routes
            # to `status` carrying the classified question; the executor's
            # desk answers fog-honestly. Everything else — feasibility,
            # advice, "how do I…" — keeps the COMMAND REFERENCE, which stays
            # CR-8's advisory desk to replace on its own gate. (S14E-D17: a
            # "how do I…" that names no section now gets the SECTION INDEX,
            # `help_topics.section_index`, from the help executor.)
            from .question_desk import (classify_board_question,
                                         classify_compound_question,
                                         classify_question)
            _marshals = list(_game_state_dict(game_state, "marshals"))
            # CRT-7 / DESK-15: our own FALLEN marshals are askable —
            # the roster above holds only marshals with strength > 0,
            # so "where is Ney" after his corps was destroyed fell to
            # the shrug. No fog on our own dead.
            try:
                from .question_desk import own_fallen_names, own_prisoner_names
                _marshals += [n for n in own_fallen_names(
                    (game_state or {}).get("world")) if n not in _marshals]
                # DDB-16: and our own prisoners.
                _marshals += [n for n in own_prisoner_names(
                    (game_state or {}).get("world")) if n not in _marshals]
            except Exception as exc:
                report(exc, "llm_client.LLMClient._chain_question: import question_desk")
            _enemies = _askable_enemy_names(game_state)
            _regions = list(_game_state_dict(game_state, "map_data"))
            # DDB-45: a line joining two questions is answered part by part —
            # never read whole (the how-many pattern swallowed "Mack and
            # where is Vienna" and the state desk answered a third question).
            from .question_desk import split_compound_question
            _compound = len(split_compound_question(original_text)) > 1
            _question = classify_compound_question(
                original_text,
                marshals=_marshals,
                enemies=_enemies,
                regions=_regions,
                nations=_known_nation_names(game_state),
                bench=_bench_names(game_state))
            if _question is None and not _compound:
                _question = classify_question(
                    original_text,
                    marshals=_marshals,
                    enemies=_enemies,
                    regions=_regions)
            if _question is None and not _compound:
                # CX-2: the BOARD questions — the treasury, the war score,
                # a court's design, whether a corps can reach a province,
                # what an attack would look like, what may be built and
                # what it costs. Sited AFTER the five fact kinds so those
                # keep precedence on every phrasing they already own.
                _question = classify_board_question(
                    original_text,
                    marshals=_marshals,
                    enemies=_enemies,
                    regions=_regions,
                    nations=_known_nation_names(game_state),
                    bench=_bench_names(game_state))
            if _question:
                return ParseResult(
                    matched=True,
                    command_type="tactical",
                    marshals=[],
                    action="status",
                    target=None,
                    ambiguity=5,
                    strategic_score=0,
                    interpretation=(f"Question — {_question['kind']} "
                                    f"{_question['subject']}"),
                    confidence=0.9,
                    mode="mock",
                    key_source=self.key_source,
                    raw_command=original_text,
                    question=_question,
                )
            # CX-2: the question the desk cannot answer. The ACTION stays
            # `help` — four corpus rows pin it and ruling R7 says a question
            # routes there — but it carries a marker so the help executor can
            # answer in a sentence and NAME the surface that holds the answer,
            # instead of printing a 12,717-character manual that (measured)
            # contains the words `status`, `where is`, `who holds` and `how
            # many men` exactly zero times.
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="help",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation="Question — the desk has no answer",
                confidence=0.8,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question=({"kind": "unanswered", "subject": "",
                           "subject_type": "none", "asked": original_text}
                          if _routes_to_the_desk(original_text) else None),
            )
        return None

    def _chain_bind_marshal(self, st: "_ChainState") -> Optional[ParseResult]:
        """The executor binding: the first eligible player marshal the line names."""
        command_text, command_lower, game_state = st.command_text, st.command_lower, st.game_state

        # Extract marshal name - find the FIRST mentioned marshal
        marshal = None  # Start with None for general orders

        # 6D-1: Split into player vs enemy marshals.
        # Only player marshals can be the executing marshal.
        # Enemy names are targets only.
        # CR-0: live player roster from game_state (get_llm_game_state()
        # builds "marshals" player-only); legacy 4 only for cold parses.
        live_roster = list(_game_state_dict(game_state, "marshals"))
        if live_roster:
            player_marshals = [
                (pattern, name)
                for name in live_roster
                for pattern in _name_match_patterns(name)
            ]
        else:
            player_marshals = [
                ("ney", "Ney"),
                ("davout", "Davout"),
                ("grouchy", "Grouchy"),
                ("drouot", "Drouot"),
            ]
        # CR-2: executor binding is position-aware. A name that only appears
        # (a) inside a condition clause ("hold until Ney arrives" — Ney is
        # the condition marshal) or (b) as the object of a support-family
        # verb ("support Ney" — Ney is the supportee) must NOT bind as the
        # executing marshal: binding it made marshals support themselves and
        # condition marshals hijack the order (spec §2 CR-2 pinned cases).
        condition_match = CONDITION_CLAUSE_RE.search(command_lower)
        condition_start = (condition_match.start() if condition_match
                           else len(command_lower) + 1)

        def _executor_eligible(match_start: int) -> bool:
            if match_start >= condition_start:
                return False
            return not SUPPORT_OBJECT_PREFIX_RE.search(command_lower[:match_start])

        # Find which PLAYER marshal appears FIRST in the command
        # V2-55: Use word-boundary regex to prevent substring matches
        # (e.g. "ney" matching inside "journey", "money")
        first_position = len(command_lower) + 1
        for pattern, name in player_marshals:
            for name_match in re.finditer(r'\b' + re.escape(pattern) + r'\b',
                                          command_lower):
                if not _executor_eligible(name_match.start()):
                    continue
                if name_match.start() < first_position:
                    first_position = name_match.start()
                    marshal = name
                break  # earliest eligible occurrence of this name decides

        # Also check for "Marshal [Name]" pattern
        # CR-0: accept both "Marshal Soult" and "marshal Soult" — the old
        # lowercase-only literal never matched the standard typed form.
        # The capture must NOT be a known ENEMY commander: "Attack Marshal
        # Mack" names a target, not the executing marshal (enemy roster
        # from game_state when live; the legacy six for cold parses).
        match = re.search(r'[Mm]arshal\s+([A-Z][a-zA-Z-]+)', command_text)
        if match:
            captured = match.group(1)
            # Fog-visible enemies when live; the legacy six only for cold
            # parses. Deliberately NOT a union — grafting the retired
            # Waterloo names into every world let phantom commanders parse
            # on the 1805 campaign. Fogged enemies are covered downstream
            # by parser.py's omniscient world-side demotion.
            enemy_names = list(_game_state_dict(game_state, "enemies")) or [
                "Wellington", "Blucher", "Gneisenau",
                "ArchdukeCharles", "Schwarzenberg", "Uxbridge",
            ]
            enemy_patterns = {
                pattern
                for enemy in enemy_names
                for pattern in _name_match_patterns(enemy)
            }
            is_enemy_name = any(
                re.fullmatch(re.escape(pattern), captured.lower())
                or re.search(r'\b' + re.escape(captured.lower()) + r'\b', pattern)
                for pattern in enemy_patterns
            )
            if not is_enemy_name:
                # CR-2: same position-aware eligibility as the roster scan —
                # "hold until Marshal Ney arrives" / "support Marshal Ney"
                # name a condition/target marshal, not the executor.
                match_pos = match.start()
                if match_pos < first_position and _executor_eligible(match_pos):
                    marshal = captured

        # If still None, that's OK - means general order

        st.marshal, st.player_marshals = marshal, player_marshals
        return None

    def _chain_meta(self, st: "_ChainState") -> Optional[ParseResult]:
        """The meta-commands: debug, save, load."""
        command_text, command_lower = st.command_text, st.command_lower

        # (Cheat commands handled at top of function — before diplomat routing)

        # DEBUG COMMANDS: /debug or debug at start of command
        if command_lower.startswith("/debug") or command_lower.startswith("debug "):
            action = "debug"
            # Extract everything after "debug " as the target
            if command_lower.startswith("/debug"):
                debug_args = command_text[6:].strip()  # Skip "/debug"
            else:
                debug_args = command_text[5:].strip()  # Skip "debug"
            # Return early with debug command structure
            return ParseResult(
                matched=True,
                command_type="debug",
                marshals=[],
                action="debug",
                target=debug_args,
                ambiguity=0,
                strategic_score=0,
                interpretation=f"Debug command: {debug_args}",
                confidence=1.0,
                mode="mock",
                key_source=self.key_source,
                raw_command=command_text,
                type="debug",
            )

        # Meta-commands: save/load — return raw command so executor handles it directly.
        # Must be checked BEFORE normal keyword matching to prevent false parses.
        if command_lower.startswith("save") or command_lower == "load":
            return ParseResult(
                matched=True,
                action="meta_command",
                raw_command=command_text,
                mode="mock",
                interpretation="Save/Load command",
                confidence=1.0,
                key_source=self.key_source,
            )
        return None

    def _chain_read_action(self, st: "_ChainState") -> Optional[ParseResult]:
        """The order-verb chain (keyword-ordered; the ADD NEW ACTION KEYWORDS marker is at its foot)."""
        command_text, command_lower, game_state = st.command_text, st.command_lower, st.game_state
        original_text, guarded = st.original_text, st.guarded
        negation_applied, stand_down = st.negation_applied, st.stand_down
        player_marshals, known_nations_lower = st.player_marshals, st.known_nations_lower
        requested_type = st.requested_type

        # Extract action (ALWAYS set a value)
        action = "unknown"  # Default

        # DD0-19 (S4 part 4, October 11, 2026): "Send the fleet to attack
        # Swabia." — the attack family read the battle verb, no marshal was
        # bound, and the bare attack's guessed-target road FOUGHT with
        # Soult's corps (the sixth blind set's real execution). A line whose
        # subject is the FLEET is the Admiralty's; a fleet does not attack a
        # province. Refused in words, nothing relayed.
        if not st.marshal and fleet_is_told_to_attack(command_lower):
            return self._refusal_result(
                original_text, "fleet_is_no_corps", "the fleet is not a corps",
                detail={"clause": original_text.strip()})

        # S14E-X177: "everyone stand down" answered "Did you mean 'Davout'?
        # ('down' not found)" and "everyone rest" the unknown-order shrug -
        # neither is an order the game carries. Berthier says so and points at
        # the two the game does ('Ney, hold' / 'everyone stop'); 0 AP.
        _sd = _stand_down_or_rest(command_lower, player_marshals)
        if _sd is not None:
            return self._refusal_result(
                original_text, "stand_down_is_no_order", f"'{_sd[0]}' is no order",
                detail={"word": _sd[0], "marshal": _sd[1]})

        # BUG-002 FIX: Added "commands" and "what can i do" as help aliases
        # P8-2 FIX: Use exact match whitelist — "help" in command_lower matched "help Davout"
        # V2-59: "commands" uses exact match to prevent false positives (e.g. "Ney commands his troops")
        # FA slice 7: "Berthier, status" / "Berthier, help" address the desk
        # itself — the exact-match routes read past a non-name address.
        _desk_text = (_DESK_ADDRESS_RE.sub("", command_lower).strip())
        # SF-CMD-1 W3 (Oct 3, 2026): "don't move anyone this turn, just end
        # the turn" — the negation guard blanks the forbidden clause and what
        # survives is a bare end-turn phrasing. It is NOT ended here: the
        # client's lapse-confirm gate reads the RAW line and cannot see past
        # the negation, so ending the turn on this road would advance it
        # behind the unanswered-envoys confirm (the UX23 class). The desk
        # says what it heard and asks for the two words.
        if (negation_applied
                and is_bare_end_turn(re.sub(r"^[\s,;]+", "", guarded or ""))):
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="status",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation="The desk — an end turn behind a negation",
                confidence=0.9,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question={"kind": "end_turn_asked", "subject": "", "subject_type": "board"},
            )
        # DD0-17 (S4 part 3): "Let the turn end." / "Close the day." — the
        # end turn in other words. NOT ended here (the client's lapse-confirm
        # gate mirrors the two-word vocabulary; the W3 rule above): the desk
        # says what it heard and asks for the two words.
        if _idioms.end_turn_in_other_words(command_lower):
            return ParseResult(
                matched=True,
                command_type="tactical",
                marshals=[],
                action="status",
                target=None,
                ambiguity=5,
                strategic_score=0,
                interpretation="The desk — an end turn in other words",
                confidence=0.9,
                mode="mock",
                key_source=self.key_source,
                raw_command=original_text,
                question={"kind": "end_turn_asked", "subject": "", "subject_type": "board"},
            )
        from .help_topics import asks_for_the_whole_reference, help_request_section
        if _desk_text in ("help", "help me", "i need help", "commands", "what can i do") or _desk_text == "?":
            action = "help"
        # S14E-X233: "list commands" / "the manual" / "command list" — the whole
        # reference asked for in other nouns (each was "I cannot interpret").
        elif asks_for_the_whole_reference(_desk_text):
            action = "help"
        # DDB-48: "help navy" / "help with the fleet" — one section of the
        # reference (a topic word after `help`; "help Davout" stays an order).
        elif help_request_section(_desk_text):
            action = "help"
        # FA-6: the BARE form only. This arm sits above every order verb,
        # so a substring test made any sentence mentioning one of the three
        # words the end-turn command itself — `what happens next turn`
        # advanced the turn and ran the enemy phase. The vocabulary is
        # unchanged and single-sourced in `clause_guards` so the client
        # gate (`main.gd::_is_end_turn_phrasing`) cannot drift from it.
        elif is_bare_end_turn(command_lower):
            action = "end_turn"
        # SF-CMD-1 W3 (Oct 3, 2026): "don't move anyone this turn, just end
        # the turn" — the negation guard blanks the forbidden clause and
        # what survives is a bare end-turn phrasing. It is NOT ended here:
        # the client's lapse-confirm gate reads the RAW line and cannot see
        # past the negation, so ending the turn on this road would advance
        # it behind the unanswered-envoys confirm (the UX23 class). The
        # desk says what it heard and asks for the two words.
        # PT-2 FIX: "status" keyword — exact match to prevent false positives
        elif _desk_text == "status":
            action = "status"
        # Cancel strategic order keywords (Phase E) — must be before attack/stance
        # Fix 9: Removed "stand down" — semantically a stance change, not cancel
        elif any(kw in command_lower for kw in [
            "cancel order", "cancel orders", "cancel ", "halt order", "halt orders",
            "abort order", "abort orders", "abort mission",
            "belay that", "belay",
            " halt", ", halt",
            # CX-3: `halt Ney` — the help text's OWN example for cancel
            # ("cancel Ney" / "halt Ney") and the one phrasing of the fifty it
            # quotes that the parser could not read. `cancel ` was here and
            # its documented twin was not: the list held "halt order", "halt
            # orders", " halt" and ", halt", every form EXCEPT the one the
            # manual prints. The IQ10-6 rule — the game must not print a
            # sentence it cannot read — now has a drift pin over every quoted
            # phrasing in that body (`tests/test_cx3_the_predictor.py`).
            "halt ",
        ]):
            action = "cancel"
        elif command_lower.strip() in ("halt", "stop", "cancel", "abort", "cease"):
            action = "cancel"       # S14E-X177: + cease
        # S14E-32: the BARE TAIL after the address — "Murat, cancel". The
        # list above holds "cancel " with its trailing space and ", halt"
        # without, so the sentence the game itself prints ("'Ney, cancel'
        # recalls him") fell to unknown while "Murat, halt" parsed.
        elif _BARE_CANCEL_TAIL_RE.match(command_lower.strip()):
            action = "cancel"
        # S14E-X73: and the same with no comma ("Murat stop").
        elif _bare_cancel_without_comma(command_lower.strip(), player_marshals):
            action = "cancel"
        # S14E-X143: and the collective ("everyone stop", "stop everyone").
        elif _group_cancel_phrase(command_lower.strip()):
            action = "cancel"
        # PARSE-NEG: "Ney, stop attacking" and "Ney, attack no more" both
        # ordered the attack, because the cancel keywords above only cover
        # "cancel order"-shaped phrasings and "attack" won the chain. Standing
        # an order down IS cancel — a better answer than a refusal, since the
        # player's intent is unambiguous. The predicate is narrow enough that
        # "Talleyrand, stop the war with Britain" (a peace proposal) and
        # "stop Davout's pension" (a revoke) keep their own routes; both are
        # pinned in the golden corpus.
        elif stand_down:
            action = "cancel"
        # DD0-18 (a) (S4 part 4, October 11, 2026): "Ney, strike camp, abandon
        # the works." FOUGHT — `strike` is CRT-11's battle verb and the attack
        # family sits above the tactical states, so the unfortify idiom never
        # got to read the line; the bare attack then fought the nearest foe
        # behind a disclosure (the fifth set's one real execution). THE ORDER
        # is the fix: an unfortify idiom in a line that names NO foe outranks
        # a bare battle verb. A line that names a foe keeps the battle
        # ("Ney, strike Mack").
        elif (_idioms.unfortify_idiom(command_lower)
              and not _slots.foe_named_in(
                  command_text, list(_game_state_dict(game_state, "enemies")))):
            action = "unfortify"
        # Cavalry recklessness (Phase 3) — must check BEFORE "attack" to avoid "charge" being eaten.
        # ORDERING RULE: More-specific keywords must come BEFORE generic ones.
        # Use \b word boundaries to prevent substring false positives (e.g. "bypass" matching "pass").
        elif "glorious charge" in command_lower or (re.search(r'\bcharge\b', command_lower) and "attack" not in command_lower):
            action = "charge"
        elif "attack" in command_lower or re.search(r'\bcharge\b', command_lower) or re.search(r'\boccupy\b', command_lower):
            action = "attack"
        # Artillery keywords → attack action
        elif any(kw in command_lower for kw in ["bombard", "barrage", "shell", "cannonade"]):
            action = "attack"
        # Strategic PURSUE keywords → base action "attack" (strategic parser upgrades)
        #
        # IQ-1 SW-1 fixed a PRE-EXISTING substring false positive here, of
        # exactly the class the charge branch above warns about in writing
        # ("Use \b word boundaries … e.g. 'bypass' matching 'pass'"): this
        # list was matched with bare `in`, so **"chase" matched
        # "pur-CHASE"** and every sentence containing the word `purchase`
        # was parsed as an attack. Measured: `purchase a levy for Ney` ->
        # attack. The single words now carry word boundaries; the
        # multi-word idioms stay substring checks, which is safe because a
        # phrase cannot hide inside another word.
        elif (re.search(r'\b(pursue|chase|hunt|intercept|harry|hound|shadow)\b',
                        command_lower)
              or any(kw in command_lower for kw in [
                  "hunt down", "track down", "give chase", "go after"])
              # AO (October 17, 2026): "follow <enemy>" is the chase; a
              # friend followed is the SUPPORT that stands (below).
              or _follows_an_enemy(command_lower, game_state)):
            action = "attack"
        # Colloquial battle vocabulary (July 18, 2026 playtest fix). Everything
        # a player types that MEANS "give battle" but carries none of the four
        # keywords above: crush/smash/destroy/engage/assault/storm/rout/defeat,
        # the capture verbs (capture/seize — "occupy" is already handled), and
        # the whole-phrase idioms ("give them hell", "give battle", "no
        # quarter", "put them to the sword"). Vocabulary is single-sourced in
        # backend/ai/attack_vocabulary.py; see that module for the deliberate
        # exclusions ("take", "secure", "march"/"advance").
        #
        # ORDERING RULE (see the comment at the charge branch above): this sits
        # AFTER the pursue block so "pursue Wellington until destroyed" is still
        # claimed by the pursue family and keeps its strategic PURSUE upgrade,
        # and AFTER the artillery block so "bombard" keeps its own branch.
        elif mentions_attack(command_lower):
            action = "attack"
        # PARSE-NEG evaluation: "pass" is the turn-passing verb, never the
        # noun. "Ney, hold the pass" — a plain order — was answered with WAIT
        # (and a HOLD on the fuzzy-matched province Nassau). The article
        # lookbehinds keep the bare verb working.
        elif "wait" in command_lower or "stand by" in command_lower or (
                re.search(r'\bpass(?:es)?\b', command_lower)
                and not PASS_AS_NOUN_RE.search(command_lower)):
            action = "wait"  # Free action - marshal passes turn
        # DEF-5 naval ordering guard: "guard home waters" is the fleet
        # posture phrase, not a land HOLD — it must claim the words before
        # the hold family's bare "guard" keyword eats them.
        elif "home waters" in command_lower:
            action = "set_fleet_posture"
        # FA slice 7 (FA-D20): "protect Davout" / "guard Davout" name a MAN
        # of our own army — SUPPORT (the strategic parser upgrades), not a
        # 2-AP HOLD "at" him. Sited ABOVE the hold family so its bare
        # "guard"/"protect" keywords cannot claim the sentence first.
        elif (_guards_a_friendly_marshal(command_lower, player_marshals)):
            action = "move"  # Strategic parser upgrades to SUPPORT
        # DD0-4 (October 10, 2026): "drop off a few battalions to hold
        # Franconia" — the garrison idiom, sited ABOVE the hold family so
        # the `hold` inside its purpose clause cannot take the line as a
        # 2-AP standing order.
        elif _idioms.garrison_idiom(command_lower):
            action = "garrison"
        elif any(kw in command_lower for kw in [
            "hold at all costs", "hold your ground", "hold position",
            "hold the line", "stand fast", "stand firm",
            "defend and hold", "fortify and hold", "secure and hold",
            "anchor at", "guard", "protect",
        ] + (["stand your ground", "stand ground"])):
            action = "hold"
        elif "hold" in command_lower:
            action = "hold"  # Alias for defend - will be converted in executor
        elif "defend" in command_lower:
            action = "defend"
        # ES-7 second pass (§0.6.8) review fix: "withdraw Ney's rente" is a
        # pension verb, not an army order — the rente family yields to the
        # pension branches further down the chain (mock keyword order rule).
        elif (("retreat" in command_lower
               and not _mentions_screening_idiom(command_lower)
               # CX-5: …and not somebody ELSE'S retreat, acted upon.
               and not _retreat_is_a_noun(command_lower))
              or ("fall back" in command_lower and not _names_a_destination(command_lower))
              or ("withdraw" in command_lower and not _names_a_destination(command_lower)
                  and not _mentions_pension(command_lower)
                  and not _mentions_screening_idiom(command_lower)
                  and not _retreat_is_a_noun(command_lower))
              # FA slice 7 (FA-80): "pull back" / "retire" without a
              # destination are the retreat verb.
              or (_mentions_plain_retreat(command_lower))
              # CX5-L5-F4: "keep falling back" — the retreat continued (the
              # plain-retreat rule reads only the bare "fall back").
              or _retreat_is_carried_on(command_lower)):
            action = "retreat"
        # Strategic MOVE_TO keywords → base action "move" (strategic parser upgrades)
        # S16: a fleet brought home or to port is the Admiralty's order — read
        # BEFORE the march, whose idiom "bring … back to …" took it for a
        # march to Porto (`fleet_is_brought_home`).
        elif fleet_is_brought_home(command_lower):
            action = "set_fleet_posture"
        elif any(kw in command_lower for kw in [
            "fall back to",  # 6D-2: "fall back to Paris" is a move, not retreat
            "withdraw to",  # P8-3 FIX: "withdraw to Paris" is a move, not retreat
            "move ", "march", "advance towards", "advance toward", "advance to",
            "head towards", "head toward", "head to", "proceed to",
            "push towards", "push toward", "push to",
            "make for", "travel to", "campaign to", "campaign toward",
            "sweep toward", "press toward", "drive toward",
            "journey to", "relocate to", "deploy to",
            # July 18, 2026 playtest sweep: destination-bearing forms whose
            # only difference from a working phrasing is a preposition the
            # player cannot see is significant ("head FOR Vienna" shrugged
            # while "head TO Vienna" marched).
            "head for", "ride for", "ride to", "set off for", "set out for",
            "set off to", "set out to", "make haste to", "make haste for",
        ] + (_PLAIN_MOVE_FORMS)) or (
            _plain_move_lead(command_lower)
        ) or (
            # PARSE-NEG evaluation: "Ney, go to Alsace" — about as plain as an
            # order gets — was UNPARSEABLE. The list carried "head to",
            # "proceed to", "travel to" and "ride to" but never the commonest
            # verb of all. Guarded against "go to war", which the diplomatic
            # war-declaration route above claims when it names a nation, and
            # which must not become a march on the province "war".
            # DD0-19 (S4 part 4): "go UP to Rhineland by the northern road"
            re.search(r'\bgo(?:es)?\s+(?:up\s+|down\s+|over\s+|on\s+|back\s+|across\s+)?(?:to|into|towards?|for)\b', command_lower)
            and "go to war" not in command_lower
        ) or (
            # SF-CMD-1 W3 (Oct 3, 2026): "Ney, go" / "Ney, go now" — a march
            # with no destination; the movement executor asks where.
            re.search(r'^\s*(?:(?:marshal\s+|general\s+)?[a-z][\w\'’-]*\s*[,:]\s*)?go(?:\s+(?:now|forth|on|then))?\s*[.!]*$', command_lower)
        ) or (
            # SF-CMD-1 W3: "everyone converge on Swabia" — the collective march.
            re.search(r'\bconverge\s+(?:on|upon|at|toward|towards)\b', command_lower)
        ) or re.search(r'\bmove\b', command_lower) or _idioms.march_idiom(
            # DD0-9 (October 10, 2026): "relocate his corps to Nivernais";
            # "bring the corps back to Lorraine"; "get to Munich".
            command_lower) or re.search(
            # Possessive-object forms: "take your corps to Ulm", "bring your
            # men to Vienna". Anchored on the corps noun + a destination
            # preposition so they cannot shadow the reinforce/SUPPORT family
            # below ("send reinforcements to Davout" must stay SUPPORT).
            # DD0-18 (c) (S4 part 4): "kindly take your corps DOWN to
            # Nassau", "bring the corps UP to Rhineland alongside Davout" —
            # the adverb before the preposition.
            r'\b(?:take|bring|lead|march)\s+(?:your|the|his|our)\s+'
            r'(?:corps|men|army|troops|division|command|column|horse|cavalry)(?:\s+of\s+\w+)?\s+'
            r'(?:up\s+|down\s+|over\s+|across\s+|back\s+)?(?:to|toward|towards|for)\b',
            command_lower):
            action = "move"
        # July 18, 2026 playtest sweep: the delegation ASK the game itself
        # prints offers "observe {target}" as a choice, but typing it back on a
        # later turn shrugged. A bare "watch" is deliberately NOT added — it
        # would swallow "build a watchtower" and the corpus's negative pin
        # "the warden watches" (which must stay Unknown action).
        elif ("scout" in command_lower or "reconnaissance" in command_lower
              or "recon" in command_lower or "acout" in command_lower
              or "scou" in command_lower
              # T0-C (CMDFEEL-15, GR-32): "probe Piedmont for any Austrian
              # movement" — the blind sets' word for a reconnaissance.
              or re.search(r'\bprobes?\b', command_lower)
              or re.search(r'\bobserv(?:e|es|ing)\b', command_lower)
              or re.search(r'\bkeep\s+watch\b', command_lower)
              # SF-CMD-1 W3 (Oct 3, 2026): "keep an eye on Berlin" — the
              # PROVINCE form only; "keep an eye on Mack" stays below the gate
              # (the IQ-9 cassette: the model reads the man's province).
              or _keeps_an_eye_on_a_province(command_lower, game_state)
              # the fresh census: "have a look at Swabia" / "take a look at".
              or re.search(r'\b(?:have|take)\s+a\s+look\s+at\b', command_lower)
              # DD0-9 (October 10, 2026): "I need eyes on Nassau", "Massena,
              # find out", "send riders towards Bern and report back".
              or _idioms.scout_idiom(command_lower)):
            action = "scout"
        # F4 fix: recruit MUST be checked before reinforce/support — the noun
        # "reinforcements" contains the substring "reinforce", so "recruit
        # reinforcements" (and "raise conscripts to reinforce our lines") would
        # otherwise misroute to a destination-less move/SUPPORT order.
        # ES-7 second pass review fix: "raise Ney's pension" is the top-up
        # verb, not a levy — the rente family passes through to the pension
        # branches below.
        # DEF-5 naval (NAVAL_SPEC §9 typed grammar). ORDERING RULES: the
        # build_fleet branch must run BEFORE troop-recruit ("raise a fleet"
        # contains "raise") and BEFORE the generic build branch ("build
        # ships" contains "build"); the expedition's \bland\b never matches
        # "landing"/"Holland" (word boundaries) and excludes "land to"
        # (the VS-3 grant phrasing).
        # FA slice 7 (FA-N8 / FA-N24): both verbs anchor to the fleet — see
        # _lays_down_a_keel / _orders_the_diversion.
        elif (_lays_down_a_keel(command_lower)
              # S16 (December 15, 2026): "build some warships" was answered
              # "Specify a region. Example: 'build supply depot at Paris'" —
              # the everyday words for a ship were not on the list.
              # (S16, the yard: "build a navy yard in Corsica" and "a ship
              # yard" laid a keel at Bordelais — a yard is a work, not a ship.)
              or re.search(r'\b(build|raise|construct|launch|expand)\b.{0,20}\b(ship|ships|warship|warships|frigate|frigates|fleet|navy|sail|keel|keels)\b(?!\s*(?:yards?|base)\b)', command_lower)
              or "build the fleet" in command_lower):
            action = "build_fleet"
        elif (_orders_the_diversion(command_lower)
              or "draw off the fleet" in command_lower
              or "draw them off" in command_lower
              # DD0-9: "have the fleet make a feint to pull the British away",
              # "Draw Nelson off, Villeneuve".
              or _idioms.fleet_feint(command_lower)
              or re.search(r"\b(?:launch|begin|start|make|order|try)\s+(?:the\s+|a\s+)?(?:grand\s+)?diversion\b", command_lower)):
            action = "naval_diversion"
        elif ("expedition" in command_lower
              or re.search(r'\bembark\b', command_lower)
              or re.search(r"\bland\b\s+(?!to\b)(?:[\w']+\s+){0,2}(?:in|at|on)\b",
                           command_lower)
              # DD0-9: "Land 10,000 men in Ireland" (the comma in the number),
              # "Mount a landing on the English coast".
              or _idioms.landing_order(command_lower)
              # SF-CMD-1 W8 (Oct 3, 2026): "ship Davout to London" / "transport
              # the corps to Munster" / "ferry Lannes over to Naples" / "send
              # Davout by sea to London" — the landing verb in the player's
              # words. "ship of the line" and "build ships" never reach it
              # (the keel branch runs first; the verb needs a destination).
              or re.search(r"\b(?:ship|transport|ferry|carry)\s+(?!of\b)(?:[\w']+\s+){1,3}(?:to|into|over\s+to|across\s+to)\b",
                           command_lower)
              or re.search(r"\bby\s+sea\b", command_lower)
              or re.search(r"\bashore\b", command_lower)):
            # "land Soult in Munster" / "land the corps at Ulster" — the
            # two-word window keeps "hold the land between the rivers"
            # (and every "land to" VS-3 grant phrasing) on their own paths.
            action = "naval_expedition"
        # FA-11 ORDERING RULE: the posture branch runs BELOW diversion and
        # expedition. Above them it claimed every sentence containing the
        # word — measured, `send an expedition to Ireland to break the
        # blockade` and `a diversion against the blockade` both stood the
        # fleet out on blockade and spent the AP, eating the Free Ireland
        # and Grand Diversion arcs. The executor's own rule
        # (`naval.derive_posture`) yields to those errands too, so the two
        # halves agree by construction.
        elif (re.search(r'\bblockade\b', command_lower)
              or "home waters" in command_lower
              # DD0-9: "the navy should sortie"
              or _idioms.fleet_sortie(command_lower)
              # S16 (December 15, 2026): the same order with the fleet's other
              # everyday names. "bring the navy home" was not understood, and
              # "Bring the navy back to port" asked "Which marshal shall march
              # to Porto, Sire?".
              or (re.search(r'\b(?:fleet|navy|squadron|warships)\b', command_lower)
                  # SF-CMD-1 W8 (Oct 3, 2026): "bring the fleet home" /
                  # "bring the fleet back to port" — the guard posture.
                  and re.search(r'\b(guard|recall|port|station|home|back)\b', command_lower))):
            action = "set_fleet_posture"
        # Marshal Recruitment (Jealousy v3.2): "commission Grouchy" /
        # "recruit (a new) marshal Grouchy" / "appoint Grouchy to the
        # marshalate". ORDERING RULE: must run BEFORE the troop-recruit
        # branch ("recruit marshal X" contains "recruit") and never fire
        # on pension verbs.
        # FA-S9-D1 (slice 14): "recall Murat" / "bring Murat back".
        # Sited ABOVE recruit_marshal AND above the naval arms would be
        # wrong — "recall the fleet" is a posture order — so the guard
        # is explicit rather than positional.
        elif (re.search(r"\brecall\b", command_lower)
              and not _RECALL_IS_NAVAL_RE.search(command_lower)):
            action = "recall_marshal"
        elif (("commission" in command_lower and not _mentions_pension(command_lower))
              or re.search(r'\brecruit\b.{0,12}\bmarshal\b', command_lower)
              # S14E-X184: "recruit two marshals" / "recruit new marshals" -
              # the plural with a count or quantity word is the Marshalate's,
              # not a levy (it raised 3,000 infantry and spent 741 gold).
              # S14E-X176: and the bare plural, "recruit marshals", is too.
              or (_PLURAL_MARSHALS_ARE_THE_MARSHALATE_RE.search(command_lower)
                  and not _mentions_pension(command_lower))
              # S14E-X179: "hire a marshal" - the singular of the verb the
              # plural arm above reads (it parsed Unknown).
              or (re.search(r"\bhire\b.{0,12}\bmarshal\b(?!['’])", command_lower)
                  and not _mentions_pension(command_lower))
              # S14E-X192: "hire / recruit Grouchy as a marshal" - the name
              # before "as a marshal" is past the 12-character windows.
              or (_NAME_AS_A_MARSHAL_RE.search(command_lower)
                  and not _mentions_pension(command_lower))
              # T0-C (CMDFEEL-15, GR-32): "appoint Mortier" — the bare verb
              # is the Marshalate's (it has no other object in this game);
              # the pension guard the sibling branches carry.
              or (re.search(r'\bappoint\b', command_lower)
                  and not _mentions_pension(command_lower))
              # DD-0 S4 (the bench question): "promote Grouchy to marshal".
              or re.search(r'\bpromote\b.*\bmarshal', command_lower)
              or "marshalate" in command_lower
              # the fresh census: "give Grouchy a command" / "call up Suchet
              # from the bench" / "bring Suchet off the bench".
              or re.search(r'\bgive\s+\w+\s+a\s+(?:command|corps)\b', command_lower)
              or re.search(r'\b(?:call|bring)\s+(?:up\s+)?\w+\s+(?:up\s+)?(?:from|off)\s+the\s+bench\b', command_lower)
              or re.search(r'\bcall\s+up\s+[a-z]+\s*[.!]?$', command_lower)
              # DD0-17 (S4 part 3): "Give Oudinot a baton".
              or re.search(r'\bgive\s+[a-z]+\s+(?:a|the|his)\s+baton\b', command_lower)
              # DD0-18 (c) (S4 part 4): "Make Suchet a marshal", "oudinot to
              # marshal", "I want Suchet brought from the bench", "a baton
              # and a corps".
              or re.search(r'\bmake\s+[a-z]+\s+(?:a\s+)?marshal\b', command_lower)
              or re.search(r'^\s*[a-z]+\s+to\s+(?:the\s+)?marshal(?:ate)?\s*[.!]?$', command_lower)
              or re.search(r'\bbrought\s+(?:up\s+)?(?:from|off)\s+the\s+bench\b', command_lower)
              or re.search(r'\ba\s+baton\b', command_lower)):
            action = "recruit_marshal"
        # IQ-1 SW-1 "The Substitute Market". ORDERING RULE: above the troop
        # recruit branch, because "purchase a levy" and "hire replacements"
        # must not be read as a draft, and below recruit_marshal so
        # "commission" keeps its own branch. The pension guard is the same
        # one the four older administrative branches carry — the ESP review
        # measured "raise X's pension" recruiting infantry, and `buy` is a
        # live collision with buy_off_design, so that is guarded too.
        elif (not _mentions_pension(command_lower)
              and "buy off" not in command_lower
              and (re.search(r'\bsubstitutes?\b', command_lower)
                   or re.search(r'\bremplacants?\b', command_lower)
                   or re.search(r'\bpurchase\b.{0,14}\blev(y|ies)\b', command_lower)
                   # DD0-19 (S4 part 4): "Pay for replacements for Napoleon's corps."
                   or re.search(r'\b(buy|hire|purchase|pay\s+for)\b.{0,20}\breplacements?\b',
                                command_lower))):
            action = "purchase_levy"
        elif ("recruit" in command_lower
              or (re.search(r'\brais(?:e|ed|ing)\b', command_lower) and not _mentions_pension(command_lower))
              or "conscript" in command_lower
              # DD0-19 (S4 part 4): "Enlist 3,000 infantry at Rhineland"; "levy
              # troops in Burgundy" (the bare "levy <place>" stays unrouted —
              # CX-R1's hand-list pin).
              or re.search(r'\benlist\b', command_lower)
              or re.search(r'\blev(?:y|ies)\s+(?:\d[\d,]*\s+)?(?:troops|men|soldiers|infantry|cavalry|horse|foot|conscripts|recruits)\b',
                           command_lower)
              # SF-V9 (Score Finish Step 7 slice 5b): "get me some cavalry in
              # franche-comte" — the levy asked for in plain words.
              or (A_GET_ME_TROOPS_IS_A_LEVY and _GET_ME_TROOPS_RE.search(command_lower))
              # Row FUN, S16: "get Lannes some more men" — the levy for a named man.
              or (A_GET_ME_TROOPS_IS_A_LEVY and _gets_a_marshal_troops(command_lower, player_marshals))):
            action = "recruit"
            # What arm the player ASKED for (feeds the soft-correction message
            # in _execute_recruit). Single-sourced in backend/ai/recruit_arm.py
            # since July 18, 2026 so the LIVE path can derive it too — it has
            # no PARSE_TOOL field and was structurally unreachable there.
            requested_type = extract_requested_arm(command_lower)
        elif ("reinforce" in command_lower or re.search(r'\bsupport\b', command_lower)
              # FA slice 7 (FA-D20): join / link up with / aid / assist /
              # bolster / come to the aid of / help <friendly marshal>.
              or (_supports_a_friendly_marshal(command_lower, player_marshals))):
            action = "move"  # Strategic parser upgrades to SUPPORT
        # Tactical state actions (Phase 2.6)
        elif ("unfortify" in command_lower or "abandon fortif" in command_lower or "leave fortif" in command_lower
              # S3b (October 10, 2026): "abandon the entrenchments" — the
              # works given up, not dug.
              or _idioms.unfortify_idiom(command_lower)):
            action = "unfortify"  # Must check before fortify to avoid false positives
        elif ("fortify" in command_lower or "dig in" in command_lower or "entrench" in command_lower
              # DD0-9: "throw up earthworks around Milan"
              or _idioms.earthworks_order(command_lower)):
            action = "fortify"
        # Economy actions (Phase 6.2.E) — must check BEFORE drill ("build training ground" contains "train").
        # ORDERING RULE: "build " (with space) before "train" keyword in drill block.
        elif (any(kw in command_lower for kw in ["build ", "construct ", "bould ", "biuld ", "buld ", "buid ",
                                                 "put up ", "erect ", "raise a fort", "raise a depot"])
              # SF-V9 (Score Finish Step 7 slice 5b): the passive — "get a
              # fort built at Milan", "have a supply depot built at Lorraine".
              or (A_WORK_GOT_BUILT_IS_BUILT and _GET_IT_BUILT_RE.search(command_lower))):
            action = "build"
        # Restrain must be checked BEFORE drill (restrain contains "train")
        elif "restrain" in command_lower:
            action = "restrain"
        elif ((THE_DRILL_IS_A_WORD and (_DRILL_WORD_RE.search(command_lower)
                                        # DD0-9: "through its paces", "musketry"
                                        or _idioms.drill_idiom(command_lower)))
              or (not THE_DRILL_IS_A_WORD and ("drill" in command_lower or "train" in command_lower
                                               or "exercise" in command_lower))):
            action = "drill"
        # Stance system (Phase 2.7) - Check for stance-related commands
        # Supports: "Ney aggressive", "go aggressive", "aggressive stance", "be aggressive", etc.
        elif any(kw in command_lower for kw in ["aggressive stance", "stance aggressive", "go aggressive",
                                                  "adopt aggressive", "be aggressive", "attack stance",
                                                  "offensive stance", "take aggressive",
                                                  "switch to aggressive"]):
            action = "stance_change"
        elif any(kw in command_lower for kw in ["defensive stance", "stance defensive", "go defensive",
                                                  "adopt defensive", "be defensive", "defense stance",
                                                  "take defensive", "switch to defensive"]):
            action = "stance_change"
        elif any(kw in command_lower for kw in ["neutral stance", "stance neutral", "go neutral",
                                                  "adopt neutral", "return to neutral", "take neutral",
                                                  "switch to neutral", "stand down"]):
            action = "stance_change"
        # Simple stance words - "Ney aggressive", "aggressive", "Davout defensive"
        # Must check these AFTER compound phrases to avoid partial matches
        elif re.search(r'\baggressive\b', command_lower) and "attack" not in command_lower:
            action = "stance_change"
        elif re.search(r'\bdefensive\b', command_lower):
            action = "stance_change"
        elif re.search(r'\bneutral\b', command_lower):
            # "neutral" alone or "stance neutral" (compound phrases already caught above)
            action = "stance_change"
        # July 18, 2026 playtest sweep: "fix " and a bare "restore " were
        # silently WRONG at confidence 0.9 — above the LLM-fallback gate, so
        # live mode could never correct them. "Ney, fix bayonets" is not a
        # repair order and "restore order in Vienna" is not masonry. "fix" is
        # dropped outright (zero corpus rows, no legitimate game phrasing);
        # "restore" keeps its concrete-object sense and yields the abstract
        # ones, which now fall through to unknown → Berthier asks. Mirrors the
        # _mentions_pension guard idiom on the retreat/recruit branches.
        elif "repair " in command_lower or (
                "restore " in command_lower
                and not _mentions_abstract_restore(command_lower)):
            action = "repair"
        # Economy info command (Phase 6.2.G)
        # ES-7 second pass review fix: "grant Ney a pension from the
        # treasury" is a rente command, not a report request — the pension
        # family passes through (the pension executor's polite refusal beats
        # silently opening the books).
        elif any(kw in command_lower for kw in ["economy", "treasury", "finances", "financial"]) and not _mentions_pension(command_lower):
            action = "economy"
        # Garrison command (Session 31) — detach troops to defend a region
        elif re.search(r'\bgarrison\b', command_lower) or any(kw in command_lower for kw in [
            "leave troops", "detach troops", "leave behind", "detach garrison",
            "leave a garrison", "station troops",
        ]):
            action = "garrison"
        # Square formation (Session 67) — Tactical Triangle Part A
        elif any(kw in command_lower for kw in [
            "form square", "form a square", "square formation", "into square",
            "form up square",
        ]) or _idioms.squares_order(command_lower):
            # DD0-9: "Soult, squares — Austrian cavalry coming" / "Soult, squares"
            action = "form_square"
        elif any(kw in command_lower for kw in [
            "break square", "leave square", "exit square", "break formation",
            "return to line", "line formation",
        ]):
            action = "break_square"
        # Vassal System (Phase 8 Session 5)
        # P8-1 FIX: Nation-specific keywords instead of bare "invest in " / "release "
        # which falsely matched "invest in defenses", "release prisoners", etc.
        # CR-0: live nation names extend the legacy literals so 1805 nations
        # ("invest in bavaria") parse; precision-by-nation-name is preserved.
        # VS-3 land grant: "cede Tyrol to Bavaria" / "grant Tyrol to Bavaria".
        # \bcede\b is the primary verb; the "grant … to <nation>" form is
        # gated on a KNOWN NATION after "to" so it can never shadow
        # grant_dotation ("grant Ney the duchy of Swabia" has no "to <nation>")
        # or change_autonomy ("grant Holland autonomy" carries "autonomy").
        # Post-build review C10: abstract-object idioms are excluded —
        # "grant independence to Holland" is a release phrasing, not a cede.
        elif (re.search(r'\bcede\b', command_lower)
              or (re.search(r'\bgrant\b', command_lower)
                  and "autonomy" not in command_lower
                  and not _mentions_pension(command_lower)
                  and not any(kw in command_lower for kw in (
                      "independence", "freedom", "passage", "access",
                      "amnesty", "clemency", "pardon"))
                  and any(f" to {n}" in command_lower
                          for n in known_nations_lower))):
            action = "grant_region_to_vassal"
        elif any(kw in command_lower for kw in (
            [
                "invest in vassal", "invest vassal",
                "invest in saxony", "invest in prussia", "invest in austria", "invest in britain",
            ]
            + [f"invest in {n}" for n in known_nations_lower]
            # IQ-7 review round (Sept 18, 2026): a court that takes the article
            # ("invest in the Kingdom of Italy") got Berthier's shrug while the
            # article-less form executed; `cede ... to the ...` already parsed.
            + [f"invest in the {n}" for n in known_nations_lower]
        )) or _idioms.invest_gold(
            command_lower,
            # DD0-19 (S4 part 4): the court by its spoken name too — "invest
            # in the Kingdom of Italy, 200" (the key is KingdomOfItaly).
            known_nations_lower + [display_nation(n).lower() for n in set(st.known_nations.values())]):
            # DD0-9 (October 10, 2026): "invest 100 gold in switzerland",
            # "put some gold into the Kingdom of Italy".
            # S4 part 3: the `or` used to sit INSIDE the `any(...)` call, so
            # the non-empty keyword list short-circuited it and the idiom was
            # never consulted (the parser's `rewrite_invest_gold` carried
            # DD0-9 alone). "invest holland 50" reaches it now (DD0-17).
            action = "invest_vassal"
        elif (
            # F6 (playtest): the old list required CONTIGUOUS phrases
            # ("change autonomy"), so "change Holland autonomy to autonomous"
            # or "grant Holland autonomy" — the literal phrasing of VS-1's own
            # hint — fell through to Unknown. Match on the specific word
            # "autonomy", or a "make/set/turn <vassal> <level>" pattern.
            "autonomy" in command_lower
            or (any(v in command_lower for v in ("make", "set", "turn"))
                and any(lv in command_lower for lv in ("puppet", "satellite", "autonomous")))
            # DD0-17 (S4 part 3): "Tighten the leash on Holland".
            or re.search(r"\b(?:tighten|loosen|slacken)\s+(?:the\s+|our\s+)?(?:leash|reins|grip|hold)\b", command_lower)
        ):
            action = "change_autonomy"
        elif any(kw in command_lower for kw in (
            [
                "release vassal",
                "release saxony", "release prussia", "release austria", "release britain",
            ]
            + [f"release {n}" for n in known_nations_lower]
            + [f"release the {n}" for n in known_nations_lower]
        )):
            action = "release_vassal"
        elif (any(kw in command_lower for kw in [
                "make vassal", "vassalize", "subjugate",
              ])
              # SF-CMD-1 W7 (Oct 3, 2026): "make Bavaria a vassal" / "make
              # Saxony our vassal" / "take Bavaria as a vassal". The executor's
              # CRT-8 gate decides whether the court is beaten (CX-X3).
              or re.search(r"\b(?:make|take)\s+(?:the\s+)?[\w'’ -]{2,30}?\s+(?:a|an|our|as\s+a|as\s+our|into\s+a)\s+(?:vassal|satellite|client\s+state|puppet)\b",
                           command_lower)):
            action = "make_vassal"
        # ES-7 Estate Endowment (Economy Revisit S7): "endow Ney with Swabia" /
        # "grant Swabia to Ney" (debug-tier typed forms). Bare "grant" is
        # deliberately NOT matched — too collision-prone ("grant autonomy").
        elif (re.search(r'\bendow\b', command_lower)
              or "dotation" in command_lower
              or ("grant" in command_lower
                  and any(kw in command_lower for kw in [
                      "estate", "duchy", "domain",
                  ])
                  and not _mentions_pension(command_lower))):
            action = "grant_dotation"
        # ES-7 second pass (§0.6.8): the rente — "grant Ney a rente" /
        # "pension Davout" / "revoke Ney's rente". Revoke checked FIRST
        # (substring rule) on WORD-BOUNDARY verbs (\bend\b must not fire on
        # "extend"/"spend"). Earlier branches that shared these words
        # (retreat's "withdraw", recruit's "raise", the economy report's
        # "treasury", endow's "grant") carry _mentions_pension guards so
        # every rente phrasing actually reaches this pair (review fix —
        # mock keyword order matters).
        elif (_mentions_pension(command_lower)
              and re.search(r'\b(revoke|withdraw|rescind|stop|end|terminate|cancel)\b',
                            command_lower)):
            action = "revoke_pension"
        elif _mentions_pension(command_lower):
            action = "grant_pension"
        # AI-2b D5 counter-instruments (AI_INTENT_SPEC §6 D5). Verbs are
        # clean words unused by earlier arms; guarantee is gated on a
        # known nation in text (the grant-gate idiom) so prose like
        # "guarantee our supply lines" never fires it.
        elif re.search(r'\b(sponsor|subsidi[sz]e|bankroll|licen[cs]e)\b',
                       command_lower):
            action = "sponsor_design"
        elif re.search(r'\b(buy|pay|bought)\s+(off|out)\b', command_lower):
            action = "buy_off_design"
        elif (re.search(r'\bguarantee\b', command_lower)
              and any(n in command_lower for n in known_nations_lower)):
            action = "guarantee_nation"
        # PC-R7 (ii) part 3 (Chaumont): the no-separate-peace bond — "bind
        # Bavaria to the war against Austria". Gated on a known nation and
        # the war (or the separate peace) in the line, so prose never fires it.
        elif (_names_the_bond(command_lower)
              and any(n in command_lower for n in known_nations_lower)):
            action = "bind_to_war"
        # FA slice 7 (FA-80), sited LAST by the review round (R1-4 / R3-1):
        # "stay put" / "remain in Rhineland" / "rest your men" are the plain
        # WAIT only when no order verb above claimed the sentence — above the
        # order verbs, "scout Swabia and remain there" WAITED and "remain at
        # Rhineland and fortify" dropped the fortify.
        elif _mentions_stay_put(command_lower):
            action = "wait"
        # ═══════ ADD NEW ACTION KEYWORDS HERE ═══════
        # When adding a new action, add an elif block above this comment.
        # Also update: validation.py VALID_ACTIONS, parser.py valid_actions,
        # executor.py _execute_*, world_state.py _action_costs

        st.action, st.requested_type = action, requested_type
        return None

    def _chain_read_target(self, st: "_ChainState") -> Optional[ParseResult]:
        """The target read: the stance, the candidate, the court, the foe, the province, the spoken ground."""
        command_text, command_lower, game_state = st.command_text, st.command_lower, st.game_state
        action, known_nations = st.action, st.known_nations

        # Extract target (can be None)
        target = None

        # STANCE TARGET (Phase 2.7) - Extract target stance for stance_change action
        target_stance = None
        if action == "stance_change":
            if any(kw in command_lower for kw in ["aggressive", "attack", "offensive"]):
                target_stance = "aggressive"
            elif any(kw in command_lower for kw in ["defensive", "defense"]):
                target_stance = "defensive"
            elif any(kw in command_lower for kw in ["neutral", "stand down"]):
                target_stance = "neutral"

        # Marshal Recruitment (Jealousy v3.2): the candidate is NOT a live
        # marshal or region, so the generic ladders below can't find him —
        # pull the name token directly ("commission Grouchy", "recruit
        # marshal Grouchy", "appoint Mortier to the marshalate"). A miss
        # leaves target=None; the executor answers with the candidate list.
        # FA-S9-D1 (slice 14): the man at the desk has `location = None`,
        # so the generic marshal ladder below cannot place him — pull the
        # name the same way `recruit_marshal` does.
        if action == "recall_marshal":
            _rc = re.search(
                r"\brecall\s+(?:marshal\s+)?([a-z][a-z'-]+)",
                command_lower)
            if _rc and _rc.group(1) not in (
                    "a", "an", "the", "him", "her", "them", "to", "from"):
                target = _rc.group(1).capitalize()

        if action == "recruit_marshal":
            _rm = re.search(
                r'\b(?:commission|appoint|promote)\s+(?:marshal\s+)?([a-z][a-z\'-]+)',
                command_lower)
            if not _rm:
                _rm = re.search(r'\bgive\s+([a-z][a-z\'-]+)\s+(?:a|the|his)\s+baton\b', command_lower)
            # DD0-18 (c) (S4 part 4): "Make Suchet a marshal", "oudinot to
            # marshal", "I want Suchet brought from the bench".
            if not _rm:
                _rm = re.search(r'\bmake\s+([a-z][a-z\'-]+)\s+(?:a\s+)?marshal\b', command_lower)
            if not _rm:
                _rm = re.search(r'^\s*([a-z][a-z\'-]+)\s+to\s+(?:the\s+)?marshal(?:ate)?\s*[.!]?$', command_lower)
            if not _rm:
                _rm = re.search(r'\b([a-z][a-z\'-]+)\s+brought\s+(?:up\s+)?(?:from|off)\s+the\s+bench\b', command_lower)
            # S14E-X192: "hire / recruit Grouchy as a marshal" - the name
            # BEFORE "as (a) marshal" (the `\bmarshal\s+<name>` read below
            # finds nothing after the word).
            if not _rm:
                _rm = _NAME_AS_A_MARSHAL_RE.search(command_lower)
            if not _rm:
                _rm = re.search(r'\bmarshal\s+([a-z][a-z\'-]+)', command_lower)
            # DD-0 S4 (SFR-H6): a placeholder is the bench, never a candidate
            # named "Another".
            # S14E-X184: nor a COUNT - "commission two marshals" asked for a
            # candidate named "Two".
            if _rm and _rm.group(1) not in (
                    "a", "an", "the", "new", "to", "him", "her", "them",
                    "another", "someone", "somebody", "anyone", "one", "some",
                    "two", "three", "four", "five", "six", "seven", "eight", "nine",
                    "ten", "both", "several", "couple", "few", "more"):
                target = _rm.group(1).capitalize()

        # CR-0: vassal-family actions target a NATION — resolve it from the
        # live nation forms so "invest in austria" carries target=Austria
        # (generic region/enemy extraction would fuzzy-drift nation names,
        # e.g. Austria → the Spanish region Asturias).
        if action in ("invest_vassal", "release_vassal", "make_vassal",
                      "change_autonomy", "grant_region_to_vassal",
                      "sponsor_design", "buy_off_design",
                      "guarantee_nation", "bind_to_war") and known_nations:
            matched_form = _match_known_name(
                command_lower, known_nations.keys())
            if matched_form:
                target = known_nations[matched_form]
            # AI-2b: "sponsor X against Y" — the RECIPIENT is the nation
            # before the against-clause; generic first-match could return
            # the aim. Cut the clause and re-match (the VS-3 C6 idiom);
            # the executor extracts the aim from the raw text itself.
            if action in ("sponsor_design", "bind_to_war") and " against " in command_lower:
                head = command_lower.split(" against ", 1)[0]
                head_form = _match_known_name(head, known_nations.keys())
                if head_form:
                    target = known_nations[head_form]

        # CR-0: dynamic target extraction from the live game_state — enemy
        # commanders first (mirrors the legacy ladder's precedence), then
        # regions. game_state["enemies"] is already fog-filtered (R5);
        # undiscovered enemies fall through to parser.py's world-side pass.
        if target is None and game_state:
            # allow_last_name: "attack Charles" must find ArchdukeCharles. The
            # enemy roster only — see _match_known_name for why regions are not
            # given the same latitude. game_state["enemies"] is already
            # fog-filtered (R5), so a surname can never name a general the
            # player cannot see.
            _foe, _foe_at = _match_known_name_at(
                command_lower, _game_state_dict(game_state, "enemies").keys(),
                allow_last_name=True)
            if _foe is not None and action in _A_PROVINCE_NAMED_FIRST_LEADS:
                # T0-C (CMDFEEL-4): a province named EARLIER than the
                # commander is the destination; the man is context.
                _place, _place_at = _match_known_name_at(
                    command_lower, _game_state_dict(game_state, "map_data").keys())
                if _place is not None and 0 <= _place_at < _foe_at:
                    from backend.ai import parse_trace as _ptrace
                    _ptrace.note("mock_chain", "province_named_first_leads", _foe, _place)
                    _foe = None
                    target = _place
            if target is None:
                target = _foe
            if target is None:
                target = _match_known_name(
                    command_lower, _game_state_dict(game_state, "map_data").keys())

        # Legacy hardcoded ladder — cold-parse fallback + alias forms the
        # dynamic pass can't derive ("rhine" → Rhineland).
        # NPC-3 (Aug 16, 2026): the bare "archduke" alias this comment used
        # to cite as the second example is GONE, and must not come back —
        # it was world-blind, ran before every guard, and resolved any
        # sentence containing the word to Charles. A title is a rank, not a
        # man. Anything ambiguous on the shipped roster belongs to the
        # dynamic pass's uniqueness rule, not here.
        if target is None:
            # Enemy commanders
            if "wellington" in command_lower:
                target = "Wellington"
            elif "blucher" in command_lower or "blücher" in command_lower:
                target = "Blucher"
            elif "gneisenau" in command_lower:
                target = "Gneisenau"
            # NPC-3: the bare `or "archduke" in command_lower` arm is GONE.
            # It was world-blind and ran at PARSE time, before either PC15-4
            # guard, so ANY sentence containing the word resolved to Charles:
            # "attack Archduke John" fought Charles, and so did "attack
            # Archduke Ferdinand" — a man who does not exist. It also
            # contradicted the rule the dynamic pass beside it already states,
            # `unique_name_tokens`: a title identifies a rank, not a man, and
            # a token owned by two candidates is dropped so the parser can
            # never silently pick one of two real armies. The two explicit
            # full-name forms stay; they are unambiguous.
            elif ("archduke charles" in command_lower
                  or "archdukecharles" in command_lower):
                target = "ArchdukeCharles"
            elif ("archduke john" in command_lower
                  or "archdukejohn" in command_lower):
                target = "ArchdukeJohn"
            elif "schwarzenberg" in command_lower:
                target = "Schwarzenberg"
            elif "uxbridge" in command_lower:
                target = "Uxbridge"
            # P8-7 FIX: Nationality words ("Prussians", "British") deliberately omitted.
            # They produced targets like "Prussians" that fuzzy matching couldn't resolve
            # to a valid region/enemy. Leaving target=None lets executor auto-target correctly.

            # Regions
            elif "belgium" in command_lower:
                target = "Belgium"
            elif "waterloo" in command_lower:
                target = "Waterloo"
            elif "paris" in command_lower:
                target = "Paris"
            elif "lyon" in command_lower:
                target = "Lyon"
            elif "brittany" in command_lower:
                target = "Brittany"
            elif "bordeaux" in command_lower:
                target = "Bordeaux"
            elif "rhineland" in command_lower or "rhine" in command_lower:
                target = "Rhineland"
            elif "bavaria" in command_lower:
                target = "Bavaria"
            elif "vienna" in command_lower:
                target = "Vienna"
            elif "milan" in command_lower:
                target = "Milan"
            elif "marseille" in command_lower:
                target = "Marseille"
            elif "normandy" in command_lower:
                target = "Normandy"
            elif "hanover" in command_lower:
                target = "Hanover"
            elif "berlin" in command_lower:
                target = "Berlin"
            elif "saxony" in command_lower:
                target = "Saxony"
            elif "dresden" in command_lower:
                target = "Dresden"
            elif "bohemia" in command_lower:
                target = "Bohemia"
            elif "tyrol" in command_lower:
                target = "Tyrol"
            elif "netherlands" in command_lower:
                target = "Netherlands"

        # Sweep-5: a MOVE order naming a place NO pass above could match must
        # KEEP the spoken destination, so the executor's fuzzy matcher owns
        # the verdict ("Region 'Venetia' not found. Nearby: ...") instead of
        # the misleading "Move order requires a destination". Deliberately
        # last (every known-name pass already had its chance), move-only
        # (scout objects are often generic: "scout the area"), and guarded
        # against the support family ("move to reinforce Ney") and bare
        # directional/generic words.
        if target is None and action == "move" and not re.search(
                r"\b(?:support|reinforce|join|help|aid)\b", command_lower):
            # PARSE-NEG evaluation: the destination is what follows the LAST
            # preposition, not the first. Anchored on the first, "I would like
            # to move to Alsace" produced the phantom province "Move To Alsace"
            # and "Ney, I want you to move to Alsace" did the same — both at
            # confidence 0.9+, so the executor was handed a destination no map
            # contains. `finditer` + last-match fixes the head; the widened
            # tail-cutter fixes "move to Alsace after Davout arrives", which
            # had been marching to "Alsace After Davout Arrives".
            # Aug 30, 2026: the tail-cutter gains the PURPOSE infinitive
            # ("... to cut them off"), which had no arm at all — so an earlier
            # anchor's phrase now ends at the purpose clause instead of
            # swallowing it.
            _dest_re = re.compile(
                r"\b(?:to|towards?|into)\s+(?:the\s+)?"
                r"([A-Za-z][A-Za-z '\-]{2,40}?)"
                r"(?:\s+(?:via|until|then|and|after|once|when|while|before"
                r"|if|unless|so|because|in\s+order)\s.*"
                r"|\s+to\s+(?:" + _PURPOSE_VERBS + r")\b.*)?[.!?]?\s*$",
                re.IGNORECASE)
            # finditer alone is not enough: the first match already runs to
            # end-of-string, so the later preposition falls inside it and is
            # never offered. Anchor a fresh attempt at each preposition and
            # keep the LAST that succeeds.
            #
            # Aug 30, 2026 review: "keep the last" is right for the LEADING
            # infinitive ("I would like TO MOVE to Alsace") and wrong for the
            # TRAILING purpose ("move to Venetia TO CUT them off") — measured,
            # the latter shipped target "Cut Them Off" and the executor's
            # refusal never mentioned Venetia, defeating the Sweep-5 fix this
            # passthrough exists for. One rule covers both: a preposition that
            # introduces a verb is not introducing a destination, so it is
            # never an anchor.
            dest = None
            for _prep in re.finditer(r"\b(?:to|towards?|into)\b", command_lower):
                if PURPOSE_INFINITIVE_RE.match(command_lower, _prep.start()):
                    continue
                _m = _dest_re.match(command_lower, _prep.start())
                if _m:
                    dest = _m
            if dest:
                phrase = dest.group(1).strip()
                generic = {"north", "south", "east", "west", "front", "rear",
                           "enemy", "enemies", "him", "her", "them", "there",
                           "battle", "guns", "sound of the guns", "capital",
                           "coast", "border", "position", "positions"}
                if phrase not in generic:
                    target = phrase.title()

        # CRT-2 / CQ-29 (b): the spoken ground of a recruit / build / repair
        # is kept when no known name matched it, so the executor's region
        # matcher answers — never the capital (see `named_ground_phrase`).
        if (target is None and action in _NAMED_GROUND_VERBS):
            _ground = named_ground_phrase(command_lower, action)
            if _ground:
                target = _ground

        # SF7-X9 (Score Finish Step 7 slice 5b): the place a scout NAMES is
        # kept when no known name matched it — "Ney, scout Alsace" dropped
        # the unknown province and ran the bare scout of every neighbour for
        # an action. Generic objects ("scout the area", "scout ahead") keep
        # the bare scout (`scouted_place_phrase`).
        if A_SCOUTED_PLACE_IS_KEPT and target is None and action == "scout":
            _place = scouted_place_phrase(command_lower)
            if _place:
                target = _place

        st.target, st.target_stance = target, target_stance
        return None

    def _chain_read_slots(self, st: "_ChainState") -> Optional[ParseResult]:
        """S4 part 3 (October 10, 2026) — THE SLOT READER, the spine split's
        second half. Only when the verb chain found NOTHING: the Reading's
        slots (the addressee, the places, the foes, what is left) are read
        instead of re-scanning the composed string. A man and a destination
        in the words of a march and nothing else IS the march ("take your
        horse to Rhineland", "Murat — rhineland — go.", "ney franconia pls",
        "Shift Bernadotte west to Rhineland"); a man, ONE foe and a trigger
        word in the words of an attack IS the attack ("I want Ney on Mack
        this turn", "ney go get mack"). The vocabulary lives in
        `backend/ai/reading.py` (DD0-15 / DD0-16); a negated or a
        questioned line never reaches here."""
        if st.action != "unknown" or st.negation_applied or st.shared_question:
            return None
        # The slot reader IS the mock speaking plainly (FA slice 7).
        game_state = st.game_state
        friends = list(_game_state_dict(game_state, "marshals"))
        places = list(_game_state_dict(game_state, "map_data"))
        if not friends or not places:
            return None
        foes = list(_game_state_dict(game_state, "enemies"))
        nations = list(_extract_known_nations(game_state).values())
        s = _slots.slots_of(st.command_text, friends, foes, places, nations)
        marshal = st.marshal or s.address
        if not marshal:
            return None
        if _slots.march_by_slots(s):
            st.action, st.target, st.marshal = "move", s.destination(), marshal
            _ptrace.decide("mock_chain", "slots_march",
                           {"marshal": marshal, "destination": st.target, "residue": s.residue})
        elif _slots.attack_by_slots(s, nations):
            st.action, st.target, st.marshal = "attack", s.foes[0], marshal
            _ptrace.decide("mock_chain", "slots_attack",
                           {"marshal": marshal, "foe": st.target, "residue": s.residue})
        return None

    def _chain_finish(self, st: "_ChainState") -> ParseResult:
        """The finish: the interpretation, the confidence, the ParseResult."""
        command_text, game_state = st.command_text, st.game_state
        original_text, marshal, action, target = st.original_text, st.marshal, st.action, st.target
        negation_applied, target_stance, requested_type = st.negation_applied, st.target_stance, st.requested_type

        # Build interpretation string
        if marshal and action != "unknown":
            interpretation = f"Order {marshal} to {action}"
            if target:
                interpretation += f" {target}"
        elif action != "unknown":
            interpretation = f"General order: {action}"
            if target:
                interpretation += f" {target}"
        else:
            interpretation = "Could not parse command"

        # Build marshals list
        marshals = [marshal] if marshal else []

        # Calculate confidence based on how well we matched
        # High confidence: recognized action + marshal or target
        # Medium confidence: recognized action only
        # Low confidence: unknown action (triggers LLM fallback in live mode)
        matched = (action != "unknown")

        # PARSE-NEG: the negation removed every word that could have named an
        # order and the keyword chain found nothing in what was left. Answer
        # with the refusal rather than a generic shrug — the parser knows
        # exactly what the player said and that they forbade it.
        # FA slice 7 (FA-80) — as rebuilt by the review round (R1-1): the
        # verb-typo repair is a PRE-PARSE rewrite in `CommandParser.parse`,
        # so every reader of the sentence sees the same repaired text; the
        # chain itself no longer re-enters.
        if negation_applied and not matched:
            return self._refusal_result(
                original_text, "negation", "an order NOT to act")

        if matched:
            if marshal and target:
                confidence = 0.95  # Very confident: action + marshal + target
            elif marshal or target:
                confidence = 0.9   # Confident: action + one identifier
            else:
                confidence = 0.8   # Moderate: action only, no context
        else:
            confidence = 0.5  # Low: couldn't parse, LLM might help

        # CR-2: marshal-aware confidence — an explicitly-addressed leading
        # name that resolved to NOTHING means the parse is likely wrong no
        # matter how confident the action-verb match was. Dropping below
        # the 0.7 gate lets live mode consult the LLM BEFORE the fuzzy pass
        # hard-errors. Mock behavior is unchanged (nothing in mock mode
        # branches on confidence).
        if matched and _unresolved_address_token(command_text, game_state):
            confidence = min(confidence, UNRESOLVED_ADDRESS_CONFIDENCE)

        # Return ParseResult
        return ParseResult(
            matched=matched,
            command_type="tactical",
            marshals=marshals,
            action=action,
            target=target,
            ambiguity=5 if matched else 75,  # High ambiguity for unmatched
            strategic_score=10,
            interpretation=interpretation,
            confidence=confidence,
            mode="mock",
            key_source=self.key_source,
            target_stance=target_stance,
            # PARSE-NEG: the RECORD is always what the player typed, never the
            # clause-guarded working copy — downstream consumers (CR-5
            # delegation attribution, the campaign-log quote, the recruit-arm
            # re-derivation) quote raw_command back to the player.
            raw_command=original_text,
            requested_type=requested_type,
        )


    def _parse_set_war_purpose(self, command_text: str, command_lower: str) -> ParseResult:
        """Parse a set war purpose command (WPS-A)."""
        from backend.game_logic.diplomatic_dialogue import extract_nation_from_command

        nation = extract_nation_from_command(command_text)

        objective_type = None
        for kw, obj in [
            ("conquest", "conquest"),
            ("subjugation", "subjugation"),
            ("subjugate", "subjugation"),
            ("forced alliance", "forced_alliance"),
            ("force alliance", "forced_alliance"),
        ]:
            if kw in command_lower:
                objective_type = obj
                break

        diplomatic_data = {
            "action": "set_war_purpose",
            "target_nation": nation,
            "objective_type": objective_type,
        }
        return ParseResult(
            matched=True,
            command_type="diplomatic",
            marshals=[],
            action="set_war_purpose",
            target=nation,
            ambiguity=5 if nation else 20,
            strategic_score=0,
            interpretation=f"Set war purpose {objective_type or 'unspecified'} against {nation or 'unspecified nation'}",
            confidence=0.95 if nation and objective_type else 0.75,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
            diplomatic_data=diplomatic_data,
        )

    def _parse_repudiate_bargain(self, command_text: str, command_lower: str) -> ParseResult:
        """Parse a repudiate bargain command (WB-C)."""
        from backend.game_logic.diplomatic_dialogue import extract_nation_from_command
        nation = extract_nation_from_command(command_text)
        diplomatic_data = {
            "action": "repudiate_bargain",
            "target_nation": nation,
        }
        return ParseResult(
            matched=True,
            command_type="diplomatic",
            marshals=[],
            action="repudiate_bargain",
            target=nation,
            ambiguity=5 if nation else 15,
            strategic_score=0,
            interpretation=f"Repudiate bargain with {nation or 'unspecified nation'}",
            confidence=0.9 if nation else 0.8,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
            diplomatic_data=diplomatic_data,
        )

    def _parse_congress_command(self, action: str, command_text: str,
                                command_lower: str,
                                known_nations: Dict[str, str],
                                game_state: Optional[Dict] = None) -> ParseResult:
        """GE-3: the summons or the sweetener, in the Cabinet's own idiom
        (command_type "diplomatic" + an allowlisted diplomatic_data), so it
        rides the parser's diplomatic early return — no marshal scan, no
        strategic upgrade, and "of Paris" can never become a march target.

        The sweetener's COURT rides `target`; its GOLD stays in the raw text,
        where the executor scans it (`_scan_amount`, the buy-off idiom) —
        a figure the parser never re-writes is a figure it can never alter.
        """
        target = None
        if action == "recognition_sweetener":
            world = (game_state or {}).get("world") if isinstance(
                game_state, dict) else None
            player = str(getattr(world, "player_nation", "") or "").lower()
            courts = {form: key for form, key in (known_nations or {}).items()
                      if key.lower() != player}
            if courts:
                form = _match_known_name(command_lower, courts.keys())
                if form:
                    target = courts[form]
            if target is None:
                # Review #33: the surfaces name a court by its SEAT ("laid
                # before Berlin", "Open the Cabinet at Vienna").
                from backend.game_logic.congress import COURT_SEATS
                for court, seat_name in COURT_SEATS.items():
                    forms = {seat_name.lower()}
                    if seat_name == "St Petersburg":
                        forms |= {"st. petersburg", "saint petersburg", "petersburg"}
                    if any(re.search(r"\b" + re.escape(f) + r"\b", command_lower)
                           for f in forms):
                        target = court
                        break
            if target is None:
                from backend.game_logic.diplomatic_dialogue import (
                    extract_nation_from_command,
                )
                target = extract_nation_from_command(command_text)
            if target is None and player and re.search(
                    r"\b" + re.escape(player) + r"\b", command_lower):
                # The player's own court: the executor refuses it in its own
                # words ("cannot treat with itself"), never "name the court".
                target = str(getattr(world, "player_nation", "") or "") or None
        if action == "summon_congress":
            interpretation = "The Congress of Paris — the summons"
        else:
            interpretation = (f"The Congress of Paris — a sweetener for "
                              f"{target or 'an unnamed court'}")
        diplomatic_data = {
            "action": action,
            "diplomat": "Talleyrand",
            "target_nation": target,
            "proposal_type": None,
            "clauses": [],
            "mission_type": None,
            "is_question": False,
            "has_diplomatic_keywords": True,
            "tone": "propose",
            "raw_text": command_text,
        }
        named = action == "summon_congress" or bool(target)
        return ParseResult(
            matched=True,
            command_type="diplomatic",
            marshals=[],
            action=action,
            target=target,
            ambiguity=5 if named else 15,
            strategic_score=0,
            interpretation=interpretation,
            confidence=0.95 if named else 0.8,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
            diplomatic_data=diplomatic_data,
        )

    def _parse_law_command(self, action: str, command_text: str,
                           marshal: Optional[str] = None) -> ParseResult:
        """SR-5r RF-1: `enact <law>` / `repeal <law>` — a nation-level act of
        state, no marshal. The target is the words as TYPED (the executor
        resolves them accent- and case-insensitively against the court's
        own deck, and quotes them back if they name none)."""
        words = _LAW_WORDS_RE.search(command_text)
        target = words.group(1).strip() if words else None
        # RF-4a: "enact the Staff confirmed" — the confirm's marker is read
        # by the executor off the raw words; the law's name never carries it.
        if target:
            target = re.sub(r"\s*\bconfirm(?:ed)?\b\s*$", "", target,
                            flags=re.IGNORECASE).strip() or None
        return ParseResult(
            matched=True,
            command_type="specific",
            marshals=[marshal] if marshal else [],
            action=action,
            target=target,
            ambiguity=5,
            strategic_score=0,
            interpretation=(f"The laws — {'repeal' if action == 'repeal_law' else 'enact'} "
                            f"{target or 'a law'}"),
            confidence=0.95 if target else 0.8,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
        )

    def _parse_proclaim_command(self, action: str, command_text: str) -> ParseResult:
        """VP-1: `proclaim <road>` — the Emperor's act of state, no marshal.
        The target is the road as named (the executor resolves it; the
        confirm's marker is read off the raw words)."""
        words = _PROCLAIM_WORDS_RE.search(command_text)
        target = words.group(1).strip() if words else None
        return ParseResult(
            matched=True,
            command_type="specific",
            marshals=[],
            action=action,
            target=target,
            ambiguity=5,
            strategic_score=0,
            interpretation=f"The Emperor's designs — proclaim {target or 'a road'}",
            confidence=0.95 if target else 0.8,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
        )

    def _parse_decree_command(self, action: str, command_text: str) -> ParseResult:
        """VP-1 part 3: `decree <act>` — an Act of the Empire, no marshal. The
        target is the Act as named (the executor resolves it; the confirm's
        marker is read off the raw words)."""
        words = _DECREE_WORDS_RE.search(command_text)
        target = words.group(1).strip() if words else None
        if target:
            target = re.sub(r"\s*\bconfirm(?:ed)?\b\s*$", "", target,
                            flags=re.IGNORECASE).strip() or None
        return ParseResult(
            matched=True,
            command_type="specific",
            marshals=[],
            action=action,
            target=target,
            ambiguity=5,
            strategic_score=0,
            interpretation=f"The Acts of the Empire — decree {target or 'an Act'}",
            confidence=0.95 if target else 0.8,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
        )

    def _designs_question(self, original_text: str) -> ParseResult:
        """VP-1: a question about the Emperor's designs FAILS CLOSED —
        answered (`first_contact.answer_first_contact("designs", …)`: each
        design ✓ / ✗ off the one payload) and nothing is proclaimed."""
        return ParseResult(
            matched=True,
            command_type="tactical",
            marshals=[],
            action="help",
            target=None,
            ambiguity=5,
            strategic_score=0,
            interpretation="Question — the Emperor's designs",
            confidence=0.9,
            mode="mock",
            key_source=self.key_source,
            raw_command=original_text,
            question={"kind": "designs", "asked": original_text},
        )

    def _laws_question(self, original_text: str) -> ParseResult:
        """SR-5r RF-1: a question about the laws FAILS CLOSED — answered
        (`first_contact.answer_first_contact("laws", …)`: the court's deck,
        each law's price read off the executor's own predicate) and nothing
        is enacted."""
        return ParseResult(
            matched=True,
            command_type="tactical",
            marshals=[],
            action="help",
            target=None,
            ambiguity=5,
            strategic_score=0,
            interpretation="Question — the laws of state",
            confidence=0.9,
            mode="mock",
            key_source=self.key_source,
            raw_command=original_text,
            question={"kind": "laws", "asked": original_text},
        )

    def _congress_question(self, original_text: str) -> ParseResult:
        """GE-3: a question about the Congress FAILS CLOSED — it is answered
        (`first_contact.answer_first_contact("congress", …)`: the gate terms
        before a summons, the table while it sits) and nothing executes.
        `help` is free and is what every question the order chain declines
        already routes to.

        One answer for every addressee: a question put to the foreign
        minister ("Talleyrand, can we summon the congress?") gets the same
        gate terms — `parser.py` reads the minister as the addressee of the
        desk, not as a marshal typo to clarify — where the Cabinet's weaker
        test had read the unpunctuated form as a nation-less PROPOSAL."""
        return ParseResult(
            matched=True,
            command_type="tactical",
            marshals=[],
            action="help",
            target=None,
            ambiguity=5,
            strategic_score=0,
            interpretation="Question — the Congress of Paris",
            confidence=0.9,
            mode="mock",
            key_source=self.key_source,
            raw_command=original_text,
            question={"kind": "congress", "asked": original_text},
        )

    def _parse_diplomatic_command(self, command_text: str, command_lower: str,
                                  question: Optional[bool] = None) -> ParseResult:
        """Parse a diplomatic command addressed to Talleyrand.

        Returns a ParseResult with diplomatic action type and metadata.
        Called when "talleyrand" is detected in the command text.

        ``question`` (CRT-3 / CX-X1, SR-3a September 26, 2026): the SHARED
        verdict — `clause_guards.is_question` over the roster — computed once
        by the mock chain and handed down. This parser used to keep its own
        weak test (a trailing "?" or four fixed openers), so `why not declare
        war on Prussia` staged the war-purpose chooser against a court at
        PEACE, `why not downgrade relations with Spain` downgraded a real
        alliance for 1 DP with no confirm, and `should we court Bavaria?`
        staged a courting mission, question mark and all. A question reaches
        the ADVISORY and never the chooser, a downgrade or a mission.
        ``None`` (the direct callers) keeps the weak test alone.
        """
        from backend.game_logic.diplomatic_dialogue import (
            extract_nation_from_command, extract_proposal_type,
            extract_mission_type, FEASIBILITY_KEYWORDS,
        )

        # RS-7 / CRT-8 (SF-CMD-1 part (ii), Oct 3, 2026): "improve OUR
        # relations with Prussia", "mend relations", "make friends with
        # Saxony", "warm our ties" — the IMPROVE_RELATIONS mission in the
        # player's words. Normalised ONCE here, so the mission extractor and
        # the keyword list read the canonical phrase.
        command_text = normalize_relation_phrasings(command_text)
        command_lower = command_text.lower()
        # Extract components
        target_nation = extract_nation_from_command(command_text)
        proposal_type = extract_proposal_type(command_text)
        mission_type = extract_mission_type(command_text)
        # DD0-18 (d) (S4 part 4, October 11, 2026): THE CABINET'S BARE DESK —
        # "Send a mission to Saxony", "Talleyrand, send a mission to Prussia",
        # "Mission to Vienna" fell to the proposal arm's ultimate fallback
        # ("I await your instructions regarding Saxony", a card with only
        # Dismiss). A mission named with no purpose is the envoy sent to
        # warm the court: the IMPROVE_RELATIONS mission.
        if (mission_type is None and target_nation and proposal_type is None
                and not question and not command_text.strip().endswith("?")
                and re.search(r"\b(?:mission|envoy|emissary|embassy|legation|ambassador|diplomat)\b", command_lower)
                # never a declaration ("War with Portugal. Inform their
                # ambassador." is DD0-6's declaration), a recall, a break
                and not re.search(r"\b(?:recall|cancel|halt|stop|abort|war|hostilities|treaty|alliance|peace|"
                                  r"terms|ultimatum|demand|break|downgrade)\b", command_lower)):
            mission_type = "IMPROVE_RELATIONS"
        # DD0-20 (S5, October 11, 2026): "talleyrand ask bavaria for more
        # troops" — no letter asks a court for its men (a loyal satellite's
        # contingent takes the field of its own accord in a shared war,
        # VD-C); the bare card ("I await your instructions") said nothing.
        # Refused in words that name the one road, nothing relayed.
        if (target_nation and not question and not command_text.strip().endswith("?")
                and re.search(r"\b(?:ask|asks|request|requests|beg|demand|call\s+on|press|get)\b.{0,40}\bfor\s+"
                              r"(?:more\s+|some\s+|additional\s+|its\s+|their\s+|his\s+|fresh\s+)?"
                              r"(?:troops|men|soldiers|reinforcements|a\s+corps|regiments|levies|an\s+army|battalions)\b",
                              command_lower)):
            return self._refusal_result(
                command_text, "no_letter_asks_for_men", "no letter asks a court for its men",
                detail={"court": target_nation})
        is_question = command_text.strip().endswith("?") or any(
            kw in command_lower for kw in ["what about", "who", "how is", "status of"])
        shared_question = bool(
            question)
        if shared_question:
            is_question = True
        # SFR-D16 / SFR-D26 (SF-RR2, Oct 21, 2026): the desk answers the
        # questions put to Talleyrand that it owns — his mission's progress
        # and a peace's chances — which the advisory answered with a generic
        # brief of the court. Every other question keeps the advisory.
        if is_question:
            from .state_desk import classify_talleyrand_question
            _desk_question = classify_talleyrand_question(command_text, target_nation)
            if _desk_question:
                return ParseResult(
                    matched=True,
                    command_type="tactical",
                    marshals=[],
                    action="status",
                    target=None,
                    ambiguity=5,
                    strategic_score=0,
                    interpretation=f"Question — {_desk_question['kind']} {_desk_question['subject']}",
                    confidence=0.9,
                    mode="mock",
                    key_source=self.key_source,
                    raw_command=command_text,
                    question=_desk_question,
                )

        # Check for military keywords directed at Talleyrand (error case)
        military_keywords = ["attack", "charge", "move to", "march to", "defend",
                             "fortify", "retreat", "scout", "recruit", "drill"]
        has_military = any(kw in command_lower for kw in military_keywords)

        # Check for diplomatic keywords
        diplomatic_keywords = [
            "propose", "offer", "suggest", "negotiate", "demand", "insist",
            "require", "ultimatum", "improve relations", "court", "charm",
            "gather intel", "undermine", "reassure", "cancel mission", "halt",
            "what would it take", "can we", "is it possible", "how hard",
            "feasibility", "realistic", "peace", "alliance", "treaty",
            "armistice", "vassalage", "open borders", "non-aggression",
            "deal with", "talk to", "speak to", "negotiate with",
            "diplomacy", "diplomatic",
            "break treaty", "cancel treaty", "renounce treaty", "end treaty",
            "downgrade", "reduce commitment", "abrogate",
            "ally with", "ally against", "become allies", "form alliance",
            "dissolve treaty", "terminate treaty", "nullify", "revoke",
            "invade", "launch war", "declare war",
            "send ultimatum", "deliver ultimatum", "surrender or",
            "join forces", "unite with", "unite against",
            "sue for peace", "make peace", "sign treaty", "sign peace",
            "spy on", "investigate", "sow discord",
            "pact with", "truce", "ceasefire",
            "envoy", "ambassador", "minister",
            # B-B7 Make Amends — spec §8.6.1
            "make amends", "offer amends", "amends with", "amends to",
            "repair relations", "offer reparations", "send reparations",
            # WB-C: Repudiate bargain
            "repudiate bargain", "break bargain", "renounce bargain",
            # SC-30 / Slice G1: Request Terms lifecycle
            "request terms", "request their terms",
        ]
        has_diplomatic = any(kw in command_lower for kw in diplomatic_keywords)

        # Also treat questions as diplomatic
        has_diplomatic = has_diplomatic or is_question

        # If military command to Talleyrand with no diplomatic keywords
        if has_military and not has_diplomatic and not mission_type:
            return ParseResult(
                matched=True,
                command_type="diplomatic",
                marshals=[],
                action="diplomatic_error",
                target=None,
                ambiguity=0,
                strategic_score=0,
                interpretation="Military command directed at diplomat",
                confidence=1.0,
                mode="mock",
                key_source=self.key_source,
                raw_command=command_text,
                diplomatic_data={
                    "action": "diplomatic_error",
                    "diplomat": "Talleyrand",
                    "error": "military_to_diplomat",
                    "message": "Sire, I am a diplomat, not a general. Perhaps you meant to address one of your marshals?",
                },
            )

        # FINAL-21: Commands requiring a target nation must specify one
        _target_required_actions = {"propose", "offer", "suggest", "negotiate", "demand",
                                     "insist", "require", "ultimatum", "peace", "alliance",
                                     "treaty", "armistice", "vassalage", "open borders",
                                     "non-aggression", "declare war", "invade", "launch war",
                                     "break treaty", "cancel treaty", "downgrade",
                                     # B-B7: Make Amends — spec §8.6.1 requires explicit target
                                     "make amends", "offer amends", "repair relations",
                                     "offer reparations"}
        if not target_nation and not mission_type and not is_question:
            # WO slice 11: a nation-less peace overture ("end the war",
            # "I want peace") asks which court, as its keyword siblings do.
            has_target_required = (
                any(kw in command_lower for kw in _target_required_actions)
                or _mentions_peace_intent(command_lower))
            if has_target_required:
                return ParseResult(
                    matched=True,
                    command_type="diplomatic",
                    marshals=[],
                    action="error",
                    target=None,
                    ambiguity=0,
                    strategic_score=0,
                    interpretation="Diplomatic command missing target nation",
                    confidence=1.0,
                    mode="mock",
                    key_source=self.key_source,
                    raw_command=command_text,
                    diplomatic_data={
                        "action": "diplomatic_error",
                        "diplomat": "Talleyrand",
                        "error": "missing_target_nation",
                        # Row PW part 2: "end the war" names no court — the answer
                        # is the BUTTON that ends one (diplomacy is never typed).
                        "message": (
                            "To end a war, Sire, press Make peace on the war's card at the top right of the "
                            "map — or open the Cabinet (F1) and choose the court: its page begins with the "
                            "ways to end the war."
                            if _mentions_peace_intent(command_lower) else
                            "Sire, which nation should I direct this proposal to? Please specify a nation."),
                    },
                )

        # Determine diplomatic action type
        # CRT-3 (CX-X1): under the shared verdict a QUESTION outranks the
        # mission words — "should we court Bavaria?" is asked, not sent.
        # DD0-12 (S4 part 3, October 10, 2026): "Berthier, inform the courts:
        # France declares war on Sweden." became a charm mission — "courts"
        # held the COURT_NATION keyword and the mission arm outranked the
        # declaration. A line that DECLARES war is the declaration, whatever
        # mission word rides beside it (never a question, never a peace).
        if (not is_question and not _mentions_peace_intent(command_lower)
                and re.search(r"\bdeclar(?:e|es|ed|ing|ation\s+of)\s+war\b", command_lower)):
            action = "diplomatic_declare_war"
        # DD-1 S8 Step 3 (October 12, 2026): the ask-back (SFR-D42) and the
        # bid (SFR-D40) — read before the mission and proposal arms, which
        # used to swallow "ask Spain to give back Provence" into the bare
        # proposal card and "bid for Sardinia" into a shrug.
        elif not is_question and _asks_a_province_back(command_lower):
            action = "diplomatic_ask_return"
        elif not is_question and _bids_for_a_court(command_lower):
            action = "diplomatic_bid"
        elif mission_type and not shared_question:
            action = "diplomatic_mission"
        elif is_question and any(kw in command_lower for kw in FEASIBILITY_KEYWORDS):
            action = "diplomatic_feasibility"
        elif is_question:
            action = "diplomatic_advisory"
        # B-B7 Make Amends — check BEFORE the generic "offer"/"demand"/"propose"
        # branches below, since "offer amends" / "amends" overlap with the
        # proposal-fallback verbs. Spec §8.6.1 (standard) + §8.6.1a (grievance).
        elif any(kw in command_lower for kw in [
            "make amends", "offer amends", "amends with", "amends to",
            "repair relations", "offer reparations", "send reparations",
        ]):
            action = "make_amends"
        # Break treaty (must come before general proposal fallback)
        elif any(kw in command_lower for kw in [
            "cancel treaty", "break treaty", "renounce treaty", "end treaty",
            "tear up treaty", "abrogate", "dissolve treaty", "terminate treaty",
            "nullify treaty", "revoke treaty", "cancel agreement",
            "end agreement", "void treaty",
        ]) or _mentions_treaty_break(command_lower):
            # WO-20: the articled/alliance forms ("break the alliance with
            # Austria") used to fall through to the proposal arm below.
            action = "diplomatic_break"
        # Voluntary downgrade (must come before general proposal fallback)
        elif any(kw in command_lower for kw in [
            "downgrade", "reduce commitment", "step down", "withdraw from",
            "lower relations", "cool relations",
        ]):
            action = "diplomatic_downgrade"
        # War declaration (R10) — must come before demand/ultimatum catch.
        # WO slice 11 (§2 H-15): never for a peace overture — "end the war
        # on any terms" carries "war on " and was a DECLARATION.
        elif not _mentions_peace_intent(command_lower) and (
                # DD0-6 (October 10, 2026): "War with Portugal." at the head
                re.match(r"^\s*war\s+with\s+[a-z]", command_lower)
                or any(
                kw in command_lower for kw in [
                    "declare war", "go to war", "war on ", "war against ",
                    "open hostilities", "declare hostilities",
                    "invade ", "launch war",
                ])):
            action = "diplomatic_declare_war"
        # Ultimatum (R21) — distinct from demand/proposal
        elif any(kw in command_lower for kw in [
            "ultimatum", "submit or", "final offer", "accept or face war",
            "send ultimatum", "deliver ultimatum", "surrender or",
        ]):
            action = "diplomatic_ultimatum"
        elif any(kw in command_lower for kw in [
            "common peace", "general peace", "settle the war with",
            "open settlement with", "settle with",
        ]):
            action = "propose_common_peace"
        # SC-30 / Slice G1 — Request Terms lifecycle (ask the enemy war
        # leader to name settlement terms). Checked before the generic
        # demand branch ("request" alone is not a demand keyword).
        elif (any(kw in command_lower for kw in [
                "request terms", "request their terms", "ask them to name terms",
              ]) or _asks_a_court_for_terms(command_lower)):
            action = "request_terms"
        # W6-9 (EXP-D1) — the strategic assessment verb. "Talleyrand,
        # assess our situation" dead-ended in the proposal nation-picker
        # (live audit); these phrasings route to the advisory desk, whose
        # keyword map decides the arm (war room vs nation assessment).
        elif any(kw in command_lower for kw in [
            "assess", "our situation", "state of europe",
            "where do we stand", "how do we stand", "situation report",
            "what does europe intend",
        ]):
            action = "diplomatic_advisory"
        elif any(kw in command_lower for kw in ["demand", "insist", "require"]):
            action = "diplomatic_proposal"
            tone = "demand"
        else:
            action = "diplomatic_proposal"
            tone = "propose"

        # B-B4 §8.6.1a — grievance-variant disambiguation. When both a
        # standalone strike AND one or more grievance flags exist against
        # the same target, the parser must surface the two verbs as
        # distinct actions. All keys are explicit `for …` prefixes (or
        # the literal opt-in `grievance variant`) so stray prose like
        # "make amends, Russia abandoned alliance obligations first"
        # cannot false-positive into the grievance path. Default remains
        # the standard variant.
        amends_variant = "standard"
        if action == "make_amends" and any(kw in command_lower for kw in [
            "for the abandoned alliance",
            "for abandoning the alliance",
            "for the abandoned call",
            "for refusing the defensive call",
            "grievance variant",
        ]):
            amends_variant = "grievance"

        # Build diplomatic data
        diplomatic_data = {
            "action": action,
            "diplomat": "Talleyrand",
            "target_nation": target_nation,
            "proposal_type": proposal_type,
            "clauses": [],  # TODO: Parse specific clauses from text
            "mission_type": mission_type,
            "is_question": is_question,
            "has_diplomatic_keywords": has_diplomatic,
            "tone": tone if action == "diplomatic_proposal" else "propose",
            "raw_text": command_text,
            # B-B4: stable pass-through for Make Amends variant. Default is
            # `"standard"` for every non-make_amends path so downstream
            # tests can rely on the key being present.
            "amends_variant": amends_variant if action == "make_amends" else "standard",
        }

        return ParseResult(
            matched=True,
            command_type="diplomatic",
            marshals=[],
            action=action,
            target=target_nation,
            ambiguity=5,
            strategic_score=0,
            interpretation=f"Diplomatic command: {action} targeting {target_nation or 'unspecified'}",
            confidence=0.95,
            mode="mock",
            key_source=self.key_source,
            raw_command=command_text,
            diplomatic_data=diplomatic_data,
        )


# Test function
if __name__ == "__main__":
    """
    Quick test to verify the client works.
    Run this file directly: python backend/ai/llm_client.py
    """
    print("=" * 50)
    print("LLM CLIENT TEST")
    print("=" * 50)

    # Test 1: Mock client via factory
    print("\n--- Test 1: LLMClient.create() (mock mode) ---")
    client = LLMClient.create()
    print(f"key_source: {client.key_source}")
    result = client.parse_command("Ney attack Wellington")
    print(f"Result key_source: {result.get('key_source')}")

    # Test 2: BYOK client via factory
    print("\n--- Test 2: LLMClient.create(user_api_key='sk-xxx') (byok mode) ---")
    byok_client = LLMClient.create(user_api_key="sk-test-user-key")
    print(f"key_source: {byok_client.key_source}")
    result = byok_client.parse_command("Davout defend")
    print(f"Result key_source: {result.get('key_source')}")

    # Test 3: Direct instantiation (backward compat)
    print("\n--- Test 3: LLMClient(use_real_api=False) (backward compat) ---")
    legacy_client = LLMClient(use_real_api=False)
    print(f"key_source: {legacy_client.key_source}")

    # Test commands
    test_commands = [
        "Ney, attack Wellington",
        "Marshal Davout, defend the ridge",
        "Move to Belgium",
        "Ney aggressive",
        "/debug counter_punch Davout",
    ]

    print("\n--- Parsing tests ---\n")
    for cmd in test_commands:
        print(f"Command: '{cmd}'")
        result = client.parse_command(cmd)
        print(f"Parsed:  marshal={result.get('marshal')}, action={result.get('action')}, key_source={result.get('key_source')}")
        print()

    # Test structured result
    print("--- Structured result test ---\n")
    result = client.parse_command_structured("Ney, attack Wellington")
    print(f"ParseResult.key_source: {result.key_source}")
    print(f"As dict key_source: {result.to_dict().get('key_source')}")

    print("\n" + "=" * 50)
    print("TEST COMPLETE!")
    print("=" * 50)
