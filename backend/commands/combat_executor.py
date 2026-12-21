"""
Combat Executor for Project Sovereign
Handles all combat-related execution: attack, charge, bombardment, garrison.

Extracted from executor.py in R10A (Architecture Refactoring Session 10A).
"""
import contextlib
import functools
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple
from backend.models.world_state import (
    PLUNDER_INCOME_MULTIPLIER as WS_PLUNDER_INCOME_MULTIPLIER,
    WorldState,
)
# WO-24 (slice 17): the frontier-halt predicate lives in world_state so
# the reckless auto-charge (a WorldState method) and the glorious charge
# (here) read ONE source. Module alias, not a from-import.
from backend.models import world_state as _ws_mod
from backend.models.marshal import Marshal
from backend.models.region import CHARGE_BLOCKED_TERRAIN, TERRAIN_DEFENSE_BONUS
from backend.game_logic.combat import FORCED_RETREAT_THRESHOLD, say_who_gave_way
from backend.game_logic.battle_scale import counts_as_a_corps  # WS-R7: a remnant is not a corps
from backend.game_logic.formations import formed_display_name
from backend.display_names import humanize_entity_name, plural  # LV-2 (row EP F2); S14E-5's sweep: the plural
from backend.display_names import marshal_honorific  # NPC-17 (SR-6 reserve)
from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend.commands.strategic import clear_order_bound_interrupt  # NPC-2
# Slice-8 review [B-F4]: the region-fortification defense bonus was six
# scattered inline copies while the build chip quoted the named constant
# — a combat retune would have left the chip lying with the suite green.
# One name now; objection_v2 has no imports back into commands (safe).
from backend.commands.objection_v2 import REGION_FORTIFICATION_DEFENSE_BONUS
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose
from backend.display_names import terrain_where  # FUN-5 (FUN4-60): the ground in plain words
from backend.game_logic.intel_surfaces import whither as _whither  # UI6-X35: a foreign commander's place is the fog's
from backend.display_names import humanize_entity_name as _shown_name  # NPC-12: an enemy marshal's display name in prose
from backend import errors as _errors
# Row BA, BA-2: the tableau of a garrison assault and of a standalone
# bombardment rides the result it describes (display only; no import back).
from backend.game_logic.siege_diorama import (
    with_assault_tableau as _with_assault_tableau,
    with_bombardment_tableau as _with_bombardment_tableau,
)


# ════════════════════════════════════════════════════════════════════════════
# IQ-5 R7 (PR-X3): ONE source for a reinforcer's contribution and its CAUSE.
#
# `_pair_contribution_scale` multiplied three causes into one number — the
# relationship, a live grievance, and (FA-D23) a Broken marshal's trust —
# and every surface that spoke of the number could only guess which cause
# was at work. Measured: the muster row printed "he and Ney are at odds;
# expect about half his weight" for SEVEN states, including devoted friends
# at trust 20, and "half" where the truth was a quarter.
#
# The factors are returned WITH the product, so a sentence cannot drift
# from the arithmetic. Module level so `jealousy._standing_cost_detail`
# reads the real figure without an executor instance.
# ════════════════════════════════════════════════════════════════════════════

def _war_purpose_prompt(world, target: str) -> str:
    """SFR-B13: the War Purpose card's question (`diplomacy.war_purpose_prompt`)."""
    from backend.game_logic import diplomacy as _diplomacy
    return _diplomacy.war_purpose_prompt(world, target)


def a_pursuit_is_any_corps_that_fought() -> bool:
    """§15.5.7 (row BA, BA-4; the user's tick — widened to every corps that
    FOUGHT by the answer recorded at BA-2's hand-over, spec §15.13) seam: when
    the lead has no pursuit ability, the
    highest among the victor's corps that FOUGHT on the field fires it —
    whether the corps marched in or stood there, never one that brought
    nothing to the fighting; the highest only; the Old Fox still halves it.
    This reverses MC-1's "he must LEAD the killing blow": a reinforcing Murat
    earned nothing. Down (False): the lead's ability alone."""
    return True


def pursuit_bonus(marshal) -> int:
    """The pursuit casualties a corps commander's ability adds on a rout he
    helped win: the First Horseman and the Pursuit Master 5,000 (a cavalry
    corps), "Vorwärts!" 3,000; 0 for every other man. ONE table for the lead
    and, since BA-4, for a corps that fought beside him."""
    name = (getattr(marshal, "ability", None) or {}).get("name", "")
    if name in ("First Horseman of Europe", "Pursuit Master"):
        return 5000 if getattr(marshal, "cavalry", False) else 0
    if name == "Vorwärts!":
        return 3000
    return 0


def the_last_hour_brings_three_quarters() -> bool:
    """§15.5.7 (row BA, BA-4; the user's tick) seam: an arrival won by 5
    points or fewer (`battle_script.LAST_HOUR_MARGIN` — the roll the table
    already tells as "comes up at the last hour") brings THREE QUARTERS of its
    weight, on either side, through the one function that halves a faithless
    man's (`pair_contribution_breakdown`); the muster's forecast counts the
    same roll the same way (`CombatExecutor._expected_arrival_weight`). Down
    (False): a corps that arrives brings all the weight it has."""
    return True


LAST_HOUR_MUSTER_LINE = ("At the last hour a corps brings three-quarters of "
                         "its weight — counted in the figures above.")


def last_hour_names(rows) -> frozenset:
    """The corps of one side that arrived at the last hour — read off the
    arrival rolls the attack already holds (`ctx.attacker_reinforcements`,
    `ctx.defender_reinforcements`). Empty with the seam down."""
    if not the_last_hour_brings_three_quarters():
        return frozenset()
    from backend.game_logic.battle_script import arrived_at_the_last_hour
    return frozenset(str(row.get("marshal") or "") for row in (rows or [])
                     if arrived_at_the_last_hour(row))


def pair_contribution_breakdown(lead, ally, owner=None, *,
                                without_grievance=False, last_hour=False) -> dict:
    """How much of `ally`'s weight reaches a battle `lead` leads, and why.

    Returns ``{scale, relationship_scale, trust_factor, grievance,
    relationship, trust}``:

    - ``scale`` — the product every mechanical reader multiplies by
      (arithmetic-identical to the pre-IQ-5 `_pair_contribution_scale`);
    - ``relationship_scale`` — the scale before trust (the MC-3 relationship,
      or the grievance override);
    - ``trust_factor`` — ``BROKEN_TRUST_CONTRIBUTION`` when FA-D23 applied,
      else ``1.0``;
    - ``grievance`` — ``""`` none, ``"aggressive"`` (a hard zero),
      ``"withheld"`` (the worse direction of the pair);
    - ``relationship`` — the relationship value the scale was read off;
    - ``trust`` — the ally's trust value (int) or None.

    `owner` carries the levers (`_RELATIONSHIP_SCALING`,
    `TRUST_REACHES_THE_FIELD`, `BROKEN_TRUST_CONTRIBUTION`); None = the
    `CombatExecutor` class. Pure read — no RNG, no state written.

    IQ-5 review (J, finding #5): `without_grievance=True` skips the
    jealousy block, so the COUNTERFACTUAL — this pair with the grievance
    lifted, everything else (the trust factor, a lead's own derived −1)
    exactly as it stands — is read off the same single source, and the
    jealousy card prices the grievance's INCREMENT as the difference.
    Keyword-only, default False: the default path is byte-identical and
    no mechanical reader passes it (pinned by census).

    Row BA, BA-4 (§15.5.7): `last_hour=True` — the RESOLVER's word for a
    corps whose arrival roll was won by 5 points or fewer — multiplies the
    product by `LAST_HOUR_CONTRIBUTION` (three quarters) and adds
    ``last_hour_factor`` to the dict. Keyword-only, default False: every
    other reader's dict and product are as they were.
    """
    if owner is None:
        owner = CombatExecutor
    scaling = owner._RELATIONSHIP_SCALING
    _trust = getattr(getattr(ally, "trust", None), "value", None)
    trust = int(_trust) if _trust is not None else None
    relationship = lead.get_relationship(ally.name)
    scale = scaling.get(relationship, 1.0)
    grievance = ""
    lead_jealous = getattr(lead, "jealous_of", None) == ally.name
    ally_jealous = getattr(ally, "jealous_of", None) == lead.name
    if (lead_jealous or ally_jealous) and not without_grievance:
        jealous_one = lead if lead_jealous else ally
        if jealous_one.personality == "aggressive":
            return {"scale": 0.0, "relationship_scale": 0.0,
                    "trust_factor": 1.0, "grievance": "aggressive",
                    "relationship": relationship, "trust": trust}
        pair_rel = min(lead.get_relationship(ally.name),
                       ally.get_relationship(lead.name))
        relationship = pair_rel
        scale = scaling.get(pair_rel, 1.0)
        grievance = "withheld"
    relationship_scale = scale
    trust_factor = 1.0
    if owner.TRUST_REACHES_THE_FIELD and scale > 0.0:
        # FA-D23: a Broken marshal brings less — the AI's rentes buy
        # something real, and the player can read enemy disaffection
        # off the same rule.
        from backend.commands.objection_v2 import TrustTier, get_trust_tier
        if _trust is not None and get_trust_tier(int(_trust)) == TrustTier.HOSTILE:
            trust_factor = owner.BROKEN_TRUST_CONTRIBUTION
            scale *= owner.BROKEN_TRUST_CONTRIBUTION
    out = {"scale": scale, "relationship_scale": relationship_scale,
           "trust_factor": trust_factor, "grievance": grievance,
           "relationship": relationship, "trust": trust}
    if last_hour:
        # §15.5.7: he came up at the last hour — three quarters of his weight.
        factor = (float(owner.LAST_HOUR_CONTRIBUTION)
                  if the_last_hour_brings_three_quarters() and scale > 0.0 else 1.0)
        out["scale"] = scale * factor
        out["last_hour_factor"] = factor
    return out


def weight_phrase(fraction: float) -> str:
    """IQ-5 R8: a fraction of a man's weight, in words that are TRUE.

    "a quarter of" / "half" / "three-quarters of", else "about N% of" — the
    muster row used to say "half" for 0.25, 0.625 and 0.75 alike. Each form
    reads before "his weight" / "the weight …"."""
    f = float(fraction)
    if abs(f - 0.25) < 1e-9:
        return "a quarter of"
    if abs(f - 0.5) < 1e-9:
        return "half"
    if abs(f - 0.75) < 1e-9:
        return "three-quarters of"
    return f"about {int(round(f * 100))}% of"


def _faith_share_clause(trust_factor: float) -> str:
    """IQ-5 review (A): trust's share of a man's weight — RELATIVE, never
    absolute.

    The first cut captioned "half his weight reached the field" off the
    trust factor alone, which is false the moment the relationship or a
    grievance also scales him (Ney–Bernadotte, Rival: the engine applies a
    QUARTER while the caption said half; Charles–John, +1: 62.5% reached
    while the enemy note said half never did). The factor is the ratio of
    what he committed to what he would have committed with his faith
    intact, so "he brought half what he otherwise would" is true for every
    relationship and grievance state, blames trust for trust's own share
    only, and reveals no number the player cannot already read.

    ONE source for the three sentences that quote it: both arms of
    `_faith_captions` and the enemy arm of `_compose_trust_note`. (The
    player's own note is already relative — "committed X where he would
    have brought Y" — and is left alone.)"""
    return f"he brought {weight_phrase(trust_factor)} what he otherwise would"


# IQ-5 review (#21): the co-located stack line used a SECOND `_join_names`,
# a duplicate of `battle_report._join_names` (which the muster preview
# already imports), so a pin on one could never see a regression in the
# other. There is one now: `backend.game_logic.battle_report._join_names`.


# ════════════════════════════════════════════════════════════════════════════
# ESP-EV-4 guessed-target guard (July 11, 2026; hoisted + re-surfaced July 18,
# 2026)
#
# A LETHAL order never fires at a parser-GUESSED target. Live-LLM parses can
# substitute a real enemy or region for a name the player wrote that our maps
# do not know ("attack Venetia" -> Archduke John at Tyrol, live). When the raw
# text is available (direct typed player attacks only — AI, strategic execution
# and muster re-issues carry no raw text) and it names NEITHER the parsed target
# NOR anything the resolution produced, the target is a guess: ask, never
# default-scan (the BUG-CA-3 / W6-1 rule, applied to the attack path).
#
# July 18, 2026 — WHY THIS IS A FUNCTION NOW. It used to be an inline block
# sitting AFTER the range-check / PURSUE-upgrade block, which returns early. So
# a guessed target that happened to be out of range was silently converted into
# a strategic PURSUE and marched off before the guard ever ran — the playtest
# report ("Ney, give Charles hell" opened a bad-odds popup over Mack, an enemy
# the player never named") is exactly that hole. Extracting it lets the SAME
# implementation run at both lethal seams (the cavalry-recklessness early
# return and the main resolution path) without a second copy drifting.
# ════════════════════════════════════════════════════════════════════════════

_GUARD_FILLER_WORDS = frozenset({
    "the", "a", "an", "at", "on", "to", "of", "and", "with", "his",
    "her", "their", "them", "him", "near", "nearest", "closest",
    "nearby", "enemy", "enemies", "foe", "foes", "force", "forces",
    "army", "armies", "troops", "whoever", "whatever", "that",
    "is", "in", "range", "guns", "sound", "adjacent", "position",
    "garrison", "defenders", "defender", "corps", "sire", "please",
    "go", "now", "immediately", "there", "yonder",
    # Quantifiers / collectives: these name no FOE, so an order carrying only
    # these is still a delegation ("attack them all" — pinned by CR-6).
    #
    # Kept deliberately SHORT. Words like "any"/"both"/"each"/"one"/"rest"/
    # "else" were tried and removed: the parser fuzzy-matches several of them
    # into real map entities, so listing them here disarms the guard on exactly
    # the inputs where a province was fabricated from them.
    "all", "every", "everyone", "them", "anything", "everything",
})


# CRT-2's first pin, CQ-30 (SR-3a, September 26, 2026). ESP-EV-4's
# `auto_resolved` arm DISCLOSES AND PROCEEDS when the parse handed down no
# target — right for a DESCRIPTION the guard cannot enumerate ("the weakest
# enemy", "give them hell") and wrong for a near miss of a NAME on the roster:
# measured at `POST /command`, `Ney, attack Archduke Charls` and `Ney, attack
# Kutusof` each said "Your words named no foe our maps know, Sire — Ney marches
# on Mack at Swabia, the nearest in sight" and FOUGHT MACK, while the exact
# name refused honestly ("No intelligence on Kutuzov's position"). A one-letter
# slip turned an honest refusal into a battle against a different army — the
# NPC-1 class, disclosed after the fact. A target run that is a near miss of
# ANY enemy on the roster — matched omnisciently, answered fog-honestly — takes
# the ASK arm instead, naming no hidden man and no hidden province.


def _near_miss_of_a_roster_name(raw_words, world, marshal, shared_words=()) -> bool:
    """CQ-30: does one of the player's OWN target words sit one typed
    mistake from a foreign commander's name? `_plausible_name_typo` is the
    parser's own rule (same first letter, an edit or two); a word two
    commanders share ("archduke") identifies neither and is skipped. Reads
    every foreign marshal — the ANSWER is fog-honest, the match need not be:
    a boolean prints nothing."""
    from backend.commands.parser import _plausible_name_typo
    words = [w for w in (raw_words or []) if len(w) >= 4]
    if not words:
        return False
    for other in getattr(world, "marshals", {}).values():
        if getattr(other, "nation", None) == getattr(marshal, "nation", None):
            continue
        shown = humanize_entity_name(other.name).lower()
        tokens = [t for t in re.findall(r"[a-z']+", shown)
                  if len(t) >= 4 and t not in shared_words]
        for word in words:
            for token in tokens:
                if word == token or _plausible_name_typo(word, token):
                    return True
    return False


def shared_name_word_in(raw, world, marshal) -> str:
    """UI6-X37: the first word of the player's OWN target words that PARTLY
    names a foreign commander though it fits more than one man on the roster
    ("Archduke" — John in sight, Charles out of it), or "". PURE; reads the
    roster omnisciently and prints nothing of any man."""
    from backend.ai.attack_vocabulary import (
        guard_attack_verbs, IDIOM_FILLER_WORDS)
    raw = str(raw or "").lower()
    skip = (guard_attack_verbs() | _GUARD_FILLER_WORDS | IDIOM_FILLER_WORDS
            | {str(getattr(marshal, "name", "")).lower()})
    words = [w for w in re.findall(r"[a-z']+", raw) if w not in skip and len(w) >= 3]
    tokens: Dict[str, int] = {}
    foreign = set()
    for m in getattr(world, "marshals", {}).values():
        for w in set(re.findall(r"[a-z']+", humanize_entity_name(m.name).lower())):
            tokens[w] = tokens.get(w, 0) + 1
            if getattr(m, "nation", None) != getattr(marshal, "nation", None):
                foreign.add(w)
    for w in words:
        if tokens.get(w, 0) > 1 and w in foreign:
            return w
    return ""


# Row FUN, FUN-6 (S16-8, December 19, 2026): ONE word that names nobody —
# "retreat", "fall back", "defend" — pulled every corps in danger back (or set
# every corps' stance) at once, with nothing to answer first. A BARE general
# order now asks before any corps moves; the army named in words ("everyone
# retreat", "general retreat", "defend all") still goes at once.
_BARE_GENERAL_ORDER_RE = re.compile(
    r"^\s*(?:(?:ok|okay|now|then|right|quick(?:ly)?)[,\s]+)?"
    r"(?P<verb>retreat|fall\s+back|withdraw|pull\s+back|pull\s+out|retire|back\s+off|defend)"
    r"(?:[,\s]+(?:now|please|at\s+once|immediately|quickly|sire|berthier))*\s*[.!]*\s*$",
    re.IGNORECASE)


def bare_general_order(raw: str) -> str:
    """"retreat" / "defend" when `raw` is a general order said in ONE word
    that names nobody — the order that asks first — else ''."""
    m = _BARE_GENERAL_ORDER_RE.match(str(raw or ""))
    if not m:
        return ""
    return "defend" if m.group("verb").lower() == "defend" else "retreat"


def _ask_before_the_whole_army(world, raw: str, kind: str, corps, notes: str = "") -> Dict:
    """The one question a bare general order asks (S16-8): which corps it
    would move, the price, how to name one man — and a button that sends
    the order in words that name the army. The popup adds Cancel."""
    from backend.commands.clarification import _clarification_response
    names = [humanize_entity_name(m.name) for m in corps]
    shown = (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else names[0]
    n = len(names)
    if kind == "defend":
        cost = int(world.get_action_cost("defend") or 0)
        each = "free" if cost <= 0 else f"{cost} action{'s' if cost != 1 else ''} each"
        in_hand = int(getattr(world, "actions_remaining", 0) or 0)
        question = (f"Put the whole army on the defensive, Sire? {shown} would each be told to "
                    f"defend in turn — {n} corps, {each}, {in_hand} in hand; a marshal who "
                    f"objects says so first. To set one corps, name him: '{names[0]}, defend'.")
        label, command = f"All {n} defend", "everyone defend"
        aliases = ["yes", "all", "everyone", "everyone defend", "all defend"]
    else:
        question = (f"Pull back the whole army, Sire? A general retreat would pull back "
                    f"{shown} — {n} corps, free. To pull back one corps, name him: "
                    f"'{names[0]}, retreat'.")
        label = f"Pull back all {n}" if n > 1 else f"Pull back {names[0]}"
        command = "everyone retreat"
        aliases = ["yes", "all", "everyone", "pull back all", "everyone retreat",
                   "general retreat", "retreat all", "all retreat"]
    if notes:
        question += f" {notes}"
    return _clarification_response(
        world, question=question,
        options=[{"label": label, "value": f"general_{kind}", "target": "",
                  "command": command, "aliases": aliases}],
        clarification_kind="general_order", strategic_type=None, raw_input=raw)


def unique_bearer_in_sight(world, marshal, word):
    """UI6-X61: the ONE foreign commander IN SIGHT whose printed name carries
    `word` (a title or name two commanders share - "Archduke"), else None
    (none in sight, or several). Fog-honest: only men in sight are counted, so
    nothing is revealed of a bearer out of it."""
    word = str(word or "").lower()
    if not word:
        return None
    bearers = [e for e in world.get_visible_enemies(marshal.nation)
               if int(getattr(e, "strength", 0) or 0) > 0
               and word in set(re.findall(r"[a-z']+", humanize_entity_name(e.name).lower()))]
    return bearers[0] if len(bearers) == 1 else None


def guessed_target_refusal(world, marshal, command, target,
                           resolved_target=None, enemy_candidates=(),
                           auto_resolved: bool = False) -> Optional[Dict]:
    """Decide what to do when the player's own words ground NOTHING the
    resolution produced.

    Returns a clarification/refusal response to return instead of attacking,
    or None to proceed. When it proceeds after an ungrounded ENGINE pick it
    stamps ``command["_target_disclosure"]`` so the caller can tell the player
    which foe was chosen.

    ``enemy_candidates`` are the marshals resolution produced (any may be
    None); their name/location/nation all count as grounding.

    ``auto_resolved`` is the load-bearing distinction, and the July 18, 2026
    adversarial review is why it is back after a first cut deleted it:

      auto_resolved=False — the PARSER produced a concrete target and the
        player's words ground none of it ("attack Venetia" -> Archduke John).
        A silent substitution of one real foe for another. ASK. This is the
        original ESP-EV-4 case and it is unchanged.

      auto_resolved=True — the parse handed down target=None and the ENGINE
        picked the nearest visible enemy. Refusing here was a REGRESSION the
        review caught before it shipped: "Ney, attack the weakest enemy",
        "attack the enemy vanguard" and "attack the British army" are ordinary
        delegations whose descriptive words happen not to be on any filler
        list, and they would all have been bounced to a popup. The set of
        words a player might use to describe a foe is not enumerable, so the
        guard must not depend on enumerating it. Instead the order PROCEEDS
        and the choice is DISCLOSED — which also covers the live-probe case
        that prompted the change ("give Charles hell" mustering against Mack):
        the attack is no longer silent, so the player is never misled, and no
        legitimate order is ever blocked.
    """
    raw = str((command or {}).get("_raw_input") or "").lower()
    if not raw or not target:
        return None
    if (command or {}).get("_auto_assigned"):
        return None

    from backend.ai.attack_vocabulary import (
        guard_attack_verbs, IDIOM_FILLER_WORDS)

    # The player's OWN target words: the raw order stripped of the marshal's
    # name, attack verbs and generic filler. If nothing specific remains
    # ("Ney, attack the nearest enemy"), the player DELEGATED the choice —
    # never a guess. The guard only defends against a SPECIFIC name the player
    # typed that resolution silently overrode.
    #
    # IDIOM_FILLER_WORDS is included so the colloquial attack idioms landed
    # July 18, 2026 read as delegation rather than as a named target: in
    # "Ney, give them hell" the words "give"/"hell" name no foe, so the order
    # is a delegated attack, not a guess at a province called Hell.
    skip = (guard_attack_verbs() | _GUARD_FILLER_WORDS | IDIOM_FILLER_WORDS
            | {marshal.name.lower()})
    raw_target_words = [
        w for w in re.findall(r"[a-z']+", raw)
        if w not in skip and len(w) >= 3
    ]

    # NPC-3: a word the player typed may only GROUND a resolved name if it
    # identifies that name uniquely. "Archduke" belongs to Charles AND John,
    # so word-level grounding accepted "Archduke John" as evidence for
    # "ArchdukeCharles" and the guard waved through a silent substitution —
    # the muster header named Charles, the battle was fought against Charles,
    # and the word "John" never appeared. Titles identify a rank, not a man;
    # this is the same rule `llm_client.unique_name_tokens` already states in
    # its docstring, applied to the guard that is supposed to catch the
    # substitution rather than to the parser that made it.
    _shared_words = set()
    _seen_words = set()
    for _m in getattr(world, "marshals", {}).values():
        for _w in set(re.findall(
                r"[a-z']+", humanize_entity_name(_m.name).lower())):
            if _w in _seen_words:
                _shared_words.add(_w)
            _seen_words.add(_w)

    def _named_in_raw(token) -> bool:
        token = str(token or "")
        if not token:
            return False
        tl = token.lower()
        hum = humanize_entity_name(token).lower()
        if tl in raw or hum in raw:
            return True
        # Word-level grounding: a partial name the player DID type stands in
        # for the resolved token ("John" grounds "Archduke John") — but a full
        # substitution ("Venetia") grounds none of Archduke John / Tyrol /
        # Austria, and a word SHARED by two commanders grounds neither.
        for w in raw_target_words:
            if w in _shared_words:
                # UI6-X61: a shared word names its UNIQUE bearer in sight.
                _bearer = unique_bearer_in_sight(world, marshal, w)
                if (_bearer is not None and (tl == _bearer.name.lower()
                                             or hum == humanize_entity_name(_bearer.name).lower())):
                    return True
                continue
            if len(w) >= 4 and (w in tl or w in hum):
                return True
        return False

    # No specific words at all => a plain delegation ("Ney, attack", "attack
    # them all", "give them hell") => let it fly, silently. CR-6 / S5-D1.
    if not raw_target_words or _named_in_raw(target):
        return None

    resolved_tokens = []
    if resolved_target and resolved_target != target:
        resolved_tokens.append(resolved_target)
    for enemy in enemy_candidates:
        if enemy is not None:
            resolved_tokens += [enemy.name, enemy.location, enemy.nation]
    if any(_named_in_raw(t) for t in resolved_tokens):
        return None

    # The player said something specific and it grounds nothing.
    near_miss = False
    # UI6-X37: a word that PARTLY names a commander — a title or name two of
    # them share ("Archduke": John in sight, Charles out of it) — is no
    # description either; the engine's nearest-foe pick behind a disclosure
    # would be a substitution said after the battle. Ask, free.
    _partly_names_a_man = bool(shared_name_word_in(raw, world, marshal))
    if auto_resolved and (_partly_names_a_man or _near_miss_of_a_roster_name(
            raw_target_words, world, marshal, _shared_words)):
        # CQ-30: the words are a NEAR MISS of a commander's name — the player
        # named Charles and slipped a letter. Not a description; never a
        # different army. The ASK arm below, fog-honest.
        near_miss = True
        auto_resolved = False
    if auto_resolved:
        # The ENGINE picked. Proceed, but say so — see the docstring for why
        # refusing here is wrong. Disclosure is stamped on the command so the
        # attack path can prepend it to whatever it produces (muster preview,
        # battle report, block message), rather than manufacturing a second
        # response shape here.
        chosen = None
        for enemy in enemy_candidates:
            if enemy is not None:
                chosen = enemy
                break
        if command is not None and chosen is not None:
            command["_target_disclosure"] = (
                f"Your words named no foe our maps know, Sire — "
                f"{marshal.name} marches on "
                f"{humanize_entity_name(chosen.name)} at "
                f"{humanize_entity_name(chosen.location)}, the nearest in "
                f"sight. Name another and he will turn."
            )
            # CX5-L5-N5 (Score Finish Step 7 slice 5a): on the branch that
            # FIGHTS, "he will turn" is false — the battle has been fought.
            command["_target_disclosure_fought"] = (
                f"Your words named no foe our maps know, Sire — "
                f"{marshal.name} engaged "
                f"{humanize_entity_name(chosen.name)} at "
                f"{humanize_entity_name(chosen.location)}, the nearest in "
                f"sight."
            )
        return None

    # The PARSER substituted one real foe for the name the player typed. Ask.
    visible = world.get_visible_enemies(marshal.nation)
    # Prefer the answerable clarification (options the player can click OR type
    # back). It reissues a fully-formed named attack, so the answer runs the
    # ordinary pipeline instead of re-entering the guess just refused.
    from backend.commands.clarification import build_attack_target_clarification
    # CQ-30: the near miss is answered fog-honestly — no hidden man, no hidden
    # province — with the visible foes offered.
    _question = (
        f"No foe of that name is in sight, Sire — whom shall "
        f"{marshal.name} engage?" if near_miss else None)
    ask = build_attack_target_clarification(world, marshal, visible,
                                            (command or {}).get("_raw_input") or "",
                                            question=_question)
    if ask is not None:
        return ask

    # Nothing visible to offer (or the answer is unaffordable) — keep the
    # honest refusal rather than an empty question.
    # R7: humanized for player copy — no raw camelCase key reaches the terminal.
    seen = ", ".join(
        f"{humanize_entity_name(e.name)} at {humanize_entity_name(e.location)}"
        for e in visible[:6]) or "none in sight"
    return {
        "success": False,
        "message": (
            f"Your order names no foe or province our maps know, Sire — "
            f"{marshal.name} will not charge at a guess. "
            f"Visible enemies: {seen}."
        ),
    }


def friendly_fire_refusal(world, marshal, target_nation: str) -> Optional[Dict]:
    """A blocked-attack result when the target is our OWN nation, an ally, or a
    vassal — else None (the target is a valid enemy / attackable neutral, so the
    caller proceeds, declaring war on a neutral as before).

    Closes the friendly-fire hole (playtest finding): ordering an attack on an
    allied marshal used to reach the war-declaration seam and stage a war
    against our own ally. Shared by the executor pre-validation (before the
    marshal's objection can fire) and the combat war-declaration backstop.
    """
    if world.can_attack_nation(marshal.nation, target_nation):
        return None
    if marshal.nation == target_nation:
        message = f"{marshal.name} cannot attack our own forces, Sire."
    else:
        relation = ("vassal"
                    if world.get_diplomatic_state(marshal.nation, target_nation) == "VASSAL"
                    else "ally")
        message = (f"{marshal.name} cannot attack {target_nation} — they are our "
                   f"{relation}, Sire, and we are not at war with them.")
    return {"success": False, "message": message}


# NPC-26 (Score Finish Step 7 slice 5a): a named court beside a province is
# answered about that court (see `_named_nation_not_at_province`). Flip
# lever: False = the province's own refusal, the court never named.
A_NAMED_NATION_IS_ANSWERED = True


def _named_nation_not_at_province(world, marshal, named_nation: str,
                                  province: str, region) -> Optional[Dict]:
    """The free refusal for "attack the <demonym> at <province>" when no
    corps of the NAMED court is in sight in that province — else None (the
    order proceeds as today). Never for a court that IS the province's
    holder (its own refusal names it already), never for the AI."""
    if (not A_NAMED_NATION_IS_ANSWERED or not named_nation
            or marshal.nation != world.player_nation
            or named_nation == getattr(region, "controller", None)):
        return None
    from backend.display_names import display_nation, nation_adjective
    from backend.models.intel import FULL as _FULL, PARTIAL as _PARTIAL

    def _in_sight(m) -> bool:
        return (m.nation == named_nation and m.strength > 0
                and not getattr(m, "captured_by", "")
                and world.get_region_intel(m.location).visibility
                in (_FULL, _PARTIAL))

    if any(_in_sight(m) for m in world.get_marshals_in_region(province)):
        return None
    court = nation_adjective(named_nation)
    holder = getattr(region, "controller", None)
    soil = (f" — {province} is {display_nation(holder)}'s soil" if holder
            and holder != marshal.nation else "")
    # The nearest of the NAMED court in sight — any court, at war or not
    # (`find_nearest_enemy` reads only the hostile roster).
    nearest = None
    for _m in world.marshals.values():
        if _in_sight(_m):
            _d = world.get_distance(marshal.location, _m.location)
            if nearest is None or _d < nearest[1]:
                nearest = (_m, _d)
    if nearest:
        foe = nearest[0]
        tail = (f" The nearest {court} force in sight is "
                f"{humanize_entity_name(foe.name)}, at "
                f"{humanize_entity_name(foe.location)}.")
        from backend.commands.movement_executor import attack_preview_hint_for
        suggestion = (f"Order '{marshal.name}, attack {humanize_entity_name(foe.name)}'. "
                      # S14E-X144: the quoted attack is taught with its free preview.
                      + attack_preview_hint_for(marshal.name, humanize_entity_name(foe.name))
                      if world.is_at_war(marshal.nation, named_nation)
                      else f"We are not at war with {display_nation(named_nation)}, Sire.")
    else:
        tail = f" No {court} force is in sight anywhere, Sire."
        suggestion = "Scout for them first, or name the corps you mean."
    return {
        "success": False,
        "message": (f"No {court} force is in sight at {province}, "
                    f"Sire{soil}.{tail}"),
        "suggestion": suggestion,
        "variable_action_cost": 0,
    }


# SF-MD-1 "Every man his own voice" (RS-24, Oct 2 2026): the voice banks
# rotate on the SPEAKER's own battles, not the province's count — Ney kept
# fighting the "Second Battle of X" (key 1) and Davout the first (key 0),
# so each man said one line five times in six. False = the province key.
THE_VOICE_ROTATES_ON_HIS_OWN_RECORD = True

# NPC-11 (Score Finish Step 2 reserve, Oct 2 2026): the literal marshal's
# "verbatim" quote on an auto-upgraded pursuit was FABRICATED from internal
# keys (`"Soult attack ArchdukeJohn." Understood to the letter.`); the
# typed text now rides the upgrade. False = the synthetic line, as shipped.
THE_LITERAL_QUOTES_THE_TYPED_ORDER = True

# NPC-17 (the same reserve): the muster hedged "if he marches" when the
# Emperor IS the attacker, and the hostile-refusal row called the lead
# "this marshal". False = both, as shipped.
THE_MUSTER_NAMES_THE_LEAD = True

# NPC-25 (the same reserve): the charge refusal names its threshold — one
# victory. False = "build momentum", as shipped.
THE_CHARGE_NAMES_ITS_THRESHOLD = True


def _voice_rotation_key_for(world, marshal, region_name: str,
                            situation: str = "") -> int:
    """A 0-BASED index of the battles THIS man has fought before today's.

    `resolve_combat` has already counted a decided battle on both records
    (combat.py's win/loss increments precede the voice sites), so a decided
    battle subtracts itself back out; a draw counts on neither record and
    is read from the log instead (today's draw is not yet logged). Every
    battle therefore advances the key by exactly one, draws included.
    """
    if not THE_VOICE_ROTATES_ON_HIS_OWN_RECORD:
        return _voice_rotation_key(world, region_name)
    won = int(getattr(marshal, "battles_won", 0) or 0)
    lost = int(getattr(marshal, "battles_lost", 0) or 0)
    counted_now = 0 if situation == "stalemate" else 1
    name = getattr(marshal, "name", "")
    draws = 0
    for e in (getattr(world, "event_log", None) or []):
        if e.get("type") != "battle" or e.get("outcome") != "stalemate":
            continue
        sides = []
        for side in (e.get("attacker"), e.get("defender")):
            sides.append(side.get("name") if isinstance(side, dict) else side)
        if name in sides:
            draws += 1
    return max(0, won + lost - counted_now + draws)


def _voice_rotation_key(world, region_name: str) -> int:
    """PT-G1: a 0-BASED battle index for the voice banks.

    `world.battle_counts[region]` is incremented by `compose_battle_name`
    before either voice site reads it, so the raw value is 1 on a
    province's first battle. Both voice callers use this, so the two
    sides stay in phase with each other as they always did — they simply
    start at the line the banks were authored to open with.
    """
    return max(0, int(getattr(world, "battle_counts", {}).get(region_name, 1)) - 1)


# NP-2 The Presence (NAPOLEON_SPEC §5.1): the sovereign's aura is stamped
# on every participant in _calculate_coordination_context (and on the two
# paths that never reach it — the garrison assault and the cavalry charge);
# the modifier reads see 0.0 when nothing was stamped.

# ═══════ Row WO slice 17 — "The Frontier Halts the Charge" ═══════
#
# WO-25: an attack the player never ordered must never stage a war
# decision. PC15-D1(c) wrote that rule for the two battle-advance staging
# sites in `_execute_attack` and keyed it on the `_jealousy_autonomous`
# command flag — but the flag reached only those two. The glorious charge
# took no command at all, and an autonomous attack on a reckless-3
# cavalryman returned the CHARGE/RESTRAIN popup instead of fighting, so the
# answered popup re-entered `_execute_glorious_charge` with the provenance
# gone and staged `war_purpose_selection` — a HARD STOP mounted with
# `replace()`, able to destroy whatever dialogue was live. Measured: the
# autonomous attack returned `pending_glorious_charge`; the "charge"
# answer relocated Ney onto Prussian PEACE soil AND staged the war modal.
#
# Closed at the source rather than by threading a flag through a popup
# round-trip (which would need a serialized field to survive a save): an
# autonomous attack takes the STRATEGIC-SALLY road the reckless block
# already has — "Ney on HOLD sallies autonomously; he wouldn't stop
# mid-charge to ask permission" — so it never mounts either charge popup,
# the glorious charge receives the command and guards its own staging
# site, and `respond_to_glorious_charge` is reachable only from a
# player-ordered attack, by construction. The redirect popup (blocked
# terrain, alternatives in range) is covered by the same predicate: a
# strategic sally used to return that popup from INSIDE end-turn
# processing, invisible to the client, leaving `pending_glorious_charge`
# armed for the next bare "charge".
#
# WO-31: a HOLD sortie suppresses the ADVANCE (`_current_sortie`) but not
# the CAPTURE, so a sally that "returns to hold position" flipped a
# province the marshal never stood on — and mounted the plunder/secure
# question for it. DECIDED at build (spec slice 17 item 4, the rules call):
# a province is taken by the army that STANDS on it. The artillery arm at
# the same seam already says so ("Region must be secured by infantry to
# complete the capture"), the charge path already gates its capture on
# `marshal.location == charge_battle_region`, and the alternative — the
# flip as the spoils of a won sally — would let a fortified holder strip
# every adjacent province in turn without ever leaving his works. So the
# sally clears the field and the copy says the ground is not held.
#
# Landing record: docs/WEIRD_OUTCOMES_SPEC.md §3 slice 17.

# ═══════ VP-R1 (a) — "The Road to Forty-Five": THE MUSTER ROWS NAME THEIR ODDS ═══════
#
# GE-V read the muster as "a lottery the preview overstates by about a third".
# The P1 probe (`docs/audits/VP_R1_PROBES_2026_09_25.md`) measured 74 supported
# strikes on the GE-V boards and found the committed figure is an honest
# EXPECTATION — within 20% of the Monte-Carlo mean on 74 of 74 — and that two
# things around it lie: the label ("X if all march" is neither the ceiling
# nor a promise; it is the arrival-weighted mean, and the memo compared the
# CEILING to the field) and the rows — 35 of 100 strikes printed "WILL JOIN —
# will march to the sound of the guns" for a corps the same arithmetic priced
# at ZERO (46 of 248 candidates, every one departing from mountains: Ney and
# Murat at logistics 3–4 score 55 and 50 against a 65 threshold, ±8).
#
# So the RULE is untouched (`_calculate_reinforcements`, the spec's §7
# departing-terrain penalty, M1/M1b/M4, the series) and the PREVIEW says what
# its own arithmetic knows: the headline names the figure as the expected
# arrival and keeps "if all march" for the ceiling, and every WILL JOIN row
# off the field carries its odds in words and — at nothing — the lever the
# game already has (a written SUPPORT order is +10 to the score and a 60
# threshold; 40 of the 46 zero-odds corps become reachable under it).
#
# Display only — `committed_strength` / `ceiling_strength` and the odds band
# are unchanged, so nothing that reads the band can move.
# SF-CL-1 "The forecast keeps its word" (October 3, 2026): the attack result
# carries `massed_strength` {lead, committed, total} — the CO-6 figures as a
# structured key, read by the playtest driver's forecast ledger. Display
# only. False = the key is absent, byte for byte.
THE_REPORT_NAMES_THE_MASSED_STRENGTH = True
# SF-CL-1 fix 1 (October 3, 2026): THE MUSTER PRICES THE COORDINATION. The
# resolver stamps a coordination attack bonus (combined arms + per-ally +
# dedicated + adjacent, capped +25%) on every participant BEFORE it sums the
# committed strength, and `get_attack_modifier` carries it — so the resolver's
# massed strength ran up to a quarter above the muster's own ceiling
# (measured FLD t1: "up to 112,775 if all march" against 138,604 fought;
# every reinforcer's modifier 1.1 → 1.375). The preview now computes its
# expected figure, its ceiling, the defender's committed term and the odds
# band under the SAME context, stamped for the hypothetical "every WILL JOIN
# present" set and restored afterwards (`_priced_coordination`). Player-only
# by construction (the preview is built for the player's marshal alone), so
# the AI's series cannot move. False = the pre-SF-CL-1 preview byte for byte.
THE_MUSTER_PRICES_THE_COORDINATION = True
# §6 row 16 (SF-CL-1-D1): the lead's coordination context is read on the
# FIELD (see `_calculate_coordination_context`). Lever down: his own province.
THE_COORDINATION_IS_READ_ON_THE_FIELD = True
# §6 row 16's lockstep, the gate's half: `muster_odds` (the band the jealousy
# glory gate reads, both boards) reads under the SAME priced context the
# preview prints its band from. Lever down: it reads whatever transient
# coordination stamps the last battle left (the pre-slice drift).
THE_GATE_READS_THE_PREVIEWS_CONTEXT = True
# SF7-X2 (Score Finish Step 7 slice 3b): an arriving gun is weighed by his
# own arrival roll in the muster's expected figure (`_expected_arrival_weight`)
# and his row states his odds. The resolver's Gate-4 block appends every gun
# that answered to the participants and the committed term sums him whole;
# the expectation had priced him at nothing. Lever down: 0.0, as before.
AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL = True
# S14E-2 (S14f part 1): THE MUSTER PRICES THE CAMPAIGN PAY. A corps drawn onto
# allied or neutral soil is fed by contract (EAD-1, `WorldState.campaign_pay_at`
# — the ONE predicate the upkeep bill reads); the muster quotes the rise beside
# its materiel note (`campaign_note`). Display only. False = no note.
# S14E-12 (S14f part 1): THE MUSTER STATES ITS SPREAD, AND A CORPS THAT CANNOT
# ARRIVE IS NOT PRESENT. "Expect about N" is a probability-weighted mean (PT-A2)
# of a lumpy outcome; the header now also prints the floor ("certain") and a
# bad day (1 in 10), exactly, from the same per-corps arrival odds, each
# outcome priced under its own coordination. A WILL JOIN corps whose arrival
# odds are exactly nothing is labelled apart ("CANNOT ARRIVE"), stands nowhere
# after the battle, eats nothing at the field, is named by nobody as answering
# the guns, and is NOT stamped present in the coordination the muster prices
# (`_reachable_joiners`) - where the resolver stamps only the corps that
# arrive. The player's lead only (the AI's `muster_odds` reads are untouched,
# GR5's named difference). False = the pre-S14E-12 muster, byte for byte.
#
# S14E-D11 / S14E-X68 (S14f part 2): the SAME outcome set now gives the mean
# ("expect about N", `committed_strength`, the band and the gate) - the
# probability-weighted mean of the outcomes, each under its own coordination,
# where the mean priced every corps under the stamp of them all arriving
# (`_muster_mean_exact`, the seam; this lever down restores the one-stamp mean
# too). Player-only; more uncertain corps than the cap below keeps the old mean.
THE_MUSTER_STATES_ITS_SPREAD = True
A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT = True
# The exact enumeration is over the joiners' outcome set, 2^N: capped at the
# six highest-odds uncertain corps (a bad day is then not claimed - see
# `_muster_spread`).
MUSTER_SPREAD_MAX_UNCERTAIN = 6
MUSTER_BAD_DAY_CHANCE = 0.10


def _the_committed_men(ctx) -> Tuple[int, int]:
    from backend.game_logic import battle_telling as _telling
    return _telling.committed_men(ctx)


def _attack_is_unordered(command) -> bool:
    """An attack the player did not order THIS INSTANT: a jealousy-
    autonomous glory attack (`_jealousy_autonomous`) or a DEFIANCE — the
    marshal answering an order with an attack of his own (`_defiance`,
    stamped by the two defiance sites in strategic_executor / meta_executor).

    Slice-17 review round: the defiance callers passed NO command, so
    `_no_charge_popup` read `(None or {})` and an aggressive reckless-3
    cavalryman defying a defend order armed the CHARGE/RESTRAIN popup, the
    caller discarded the question (reported a wait), and the serialized
    flag stayed armed for the next bare `charge` — which then fired a 2x
    charge and the war-purpose HARD STOP from an attack nobody ordered.
    ONE predicate now, read by both charge popups, all three war-purpose
    staging sites and the muster gate; a fresh `command` flag needs one
    line here, not five.
    """
    cmd = command or {}
    return bool(cmd.get("_jealousy_autonomous") or cmd.get("_defiance"))


# FA slice 4 REVIEW ROUND (R1-6, Sept 4 2026, GR5): the banked counter-punch
# is consumed at the head of `_execute_attack`; the undefended-capture exits
# returned without `free_action`, so the AI paid an AP for its free blow and
# lost it (the player's route stamps the credit on that very exit).

# AAR10-X1 (Score Mandate Chunk 4 reserve, Sept 26 2026): Rule 12 is the
# GUNS' rule, decided — a battery that limbered and marched this turn
# cannot unlimber to join a battle, and the muster row says so in its own
# words (`guns_limbered`) instead of the reinforcement cooldown's shared
# "has already marched this turn" row. Display only.

# SRX-10 (the session exit of September 27, 2026): the muster's CO-LOCATED
# arm returned "shares the field" for every corps standing on the battle
# province, while the resolver's casualty participants
# (`_get_casualty_participants`) drop one that is broken, retreated this turn
# or still recovering. Measured on the Chunk 4 evidence arm, turn 7: Archduke
# John stood at Carniola in retreat recovery; the band for "Murat, attack
# Mack" priced him ("even — a hard fight that may go against us", "Mack
# does not stand alone") and the resolver fought Mack alone — Murat broke
# him, 6,247 to 594. The co-located arm now reads the resolver's own
# exclusions, for both sides of the muster (the defender's term feeds
# `muster_odds`, the glory gate on both boards).

# AAR24-X2 (Score Mandate Chunk 4 reserve, Sept 26 2026): the banked
# counter-punch is consumed at the head of `_execute_attack`, and the
# GARRISON exit — the one R1-6 did not reach — returned without the blow's
# line or its credit: Davout stormed Vienna on his free blow, the blow was
# spent, one action was charged and nothing said so. The exit now carries
# the COUNTER-PUNCH line and `free_action`, as the field and capture exits
# do — for every nation (GR5): the AI's cautious marshals get back the
# action they were silently charged.

# RS-3 (Score Finish Step 3, October 2, 2026): A FIELD WIN HALTS BEFORE THE
# WORKS. Played, turn 4 of the retest: the scout read "Garrison: 25,000 — it
# must be assaulted — a march halts before it"; Davout then broke Charles
# INSIDE Vienna and "advanced into Vienna" beside that garrison, Ney broke
# John's last 1,024, and "Vienna has been captured by France!" — the
# garrison never fought and the capture seam erased it (25,000 -> 0). GR5
# read it the other way too: a French corps standing in Paris made Paris
# EASIER to take, not harder. The rule, ONE predicate shared with the
# order's own garrison branch and the desk's forecast
# (`garrison_report.garrison_fights`): a victory over the corps standing in
# a province whose garrison still fights ends at the works — the victor
# does not advance and the province is not taken; the loser flees or
# falls, the garrison stands and must be assaulted (the assault resolver's
# own idiom — the attacker stays outside until the walls give way). All
# three post-battle advance seams read it: the field win, the
# auto-bombardment kill and the charge. False = the shipped advance, byte
# for byte (the flip arm of tools/_step3_series_arms.py).
A_FIELD_WIN_HALTS_BEFORE_THE_WORKS = True
# SF-LB-2 (October 3, 2026): a province outranks a friendly namesake at the
# attack arm's 4D-4 refusal — `attack Brunswick` from a Prussian corps names
# Hanover's province, never Prussia's own marshal. False = the refusal, byte
# for byte (and the shipped board's Prussia never marches on Hanover).
A_PROVINCE_OUTRANKS_A_FRIENDLY_NAMESAKE = True

# XR-3 (Score Finish Step 3 / SR-7a, the remaining half): an in-place capture
# marches nowhere. AAR-22 stopped the sentence saying "marches from Bohemia
# into Bohemia"; the bill still charged the road — measured, "Ney takes
# Bohemia where he stands! (900 lost to march)". False = the charge.
AN_IN_PLACE_CAPTURE_MARCHES_NOWHERE = True

# Row PW "Plain Words" (November 18, 2026 — the first playtest: "i had 3 people
# in colinia and no one could take it"). An attack on an undefended province
# with works starts the occupation timer — and its reply read "Massena takes
# Carniola where he stands! Carniola is fortified! Massena must hold for 1 turn
# to capture.": taken, and in the next breath not taken. The head of that
# reply says what happened — "lays siege to Carniola." The rule and every
# figure are untouched (a message only). The seam (one line to reverse):
# down (False) = the old head.
def a_siege_is_said_as_a_siege() -> bool:
    return True

# IQ5-R1 (Score Finish Step 3 / SR-7a): THE POOL SPLITS BY THE MEN COMMITTED.
# FA-D29 sized each side's casualty pool by its ENGAGED bodies — the lead's
# whole corps plus COMMITTED_ALPHA × strength × the pair scale of each
# reinforcer — and `_distribute_casualties` then split that pool by FULL
# strength, so a half-committed man bled a full share of a pool he had
# half-filled (IQ-5: Davout lost 3,547 at scale 0.5 against 3,533 at 1.0 on
# the same seed). The split now weighs each participant by the same bodies
# the pool was sized by — the ONE arithmetic of `_committed_bodies`, applied
# per man — so a corps that commits six-tenths of itself bleeds six-tenths
# of a share, and a hostile reinforcer who commits nothing bleeds nothing.
# Both boards (the resolver's two call sites pass each side's lead). False =
# the full-strength split, byte for byte.
BLEED_BY_THE_MEN_COMMITTED = True


def works_halt_line(world, marshal, region) -> str:
    """RS-3: '' when the victor may advance, else the one sentence every
    advance seam prints when a hostile garrison still fights in the
    province the battle was over. Pure (reads the ONE predicate)."""
    if not A_FIELD_WIN_HALTS_BEFORE_THE_WORKS or region is None:
        return ""
    holder = getattr(region, "controller", None)
    if not holder or holder == marshal.nation:
        return ""
    if not world.is_at_war(marshal.nation, holder):
        return ""
    from backend.game_logic.garrison_report import garrison_fights
    if not garrison_fights(region):
        return ""
    garrison = int(getattr(region, "garrison_strength", 0) or 0)
    # DDB-X2: the thresholds, said — a detachment's floor and its 4:1, a
    # garrison's collapse line.
    from backend.commands.movement_executor import MARCH_HALTS_AT_GARRISON
    from backend.game_logic.garrison_report import (
        DETACHMENT_CAPITULATES_AT_ODDS, SMALL_GARRISON_SURRENDER_FLOOR)
    if getattr(region, "garrison_detachment", False):
        return (f" {marshal.name} halts before {region.name}'s works — a "
                f"detachment of {garrison:,} still stands and must be "
                f"assaulted (it capitulates whole to a storm at "
                f"{DETACHMENT_CAPITULATES_AT_ODDS}:1, and lays down its arms "
                f"below {SMALL_GARRISON_SURRENDER_FLOOR:,}).")
    return (f" {marshal.name} halts before {region.name}'s works — the "
            f"garrison of {garrison:,} still stands and must be assaulted "
            f"(it breaks below {MARCH_HALTS_AT_GARRISON:,}).")


# CODE-2a (October 2026): what the stages of `CombatExecutor._execute_attack`
# share. Built once at the driver's head, never on the wire. The parameters
# are init fields; every other field is set by the stage that first assigns
# it — `slots` with no default, so a read before any assignment raises as
# the local it replaced did, and `getattr(ctx, name, default)` /
# `hasattr(ctx, name)` keep the old `locals()` reads exact.
_NEXT_STAGE = object()


def outnumbered_is_read_on_the_field() -> bool:
    """WS-13 (the weak-spot review, November 14, 2026; fixed in row BA's
    session BA-6, the battle's finishing pass, November 17): "outnumbered"
    and "outnumbering" - the +5 / -5 of authority, the glory point won against
    the odds, and the aggressive marshal's no-stomp win (EC-K) - read the men
    each side put on the field: the lead and every corps that fought beside
    him, at the muster (`battle_telling.committed_men`, the very figures the
    verdict's "numbers told" reads). The war-damage and war-score readers keep
    the two leads' figures. Down (False): the two leads alone, so a 4,000-man
    lead on a 60,000-man stack that beat 20,000 men had won against the odds."""
    return True


def _the_odds_of_the_field(ctx: dict, pre_atk, pre_def) -> Tuple[int, int]:
    """(attacker, defender) men for the odds of a battle: the field's
    committed men when the caller gave them (the field battle does), else the
    leads' pre-battle figures (a garrison, a charge, a bombardment)."""
    if outnumbered_is_read_on_the_field():
        atk = int(ctx.get('field_attacker_strength') or 0)
        dfd = int(ctx.get('field_defender_strength') or 0)
        if atk > 0 and dfd > 0:
            return atk, dfd
    return int(pre_atk or 0), int(pre_def or 0)


def a_refused_attack_spends_nothing() -> bool:
    """WS-15 (the weak-spot review; fixed in session BA-6): the attack road's
    first stage breaks a square, disperses a first-turn drill and spends the
    counter-punch BEFORE the stages that can refuse the order at no cost (a
    man out of sight, a field on peace soil, a name that guesses, a war still
    to declare, the muster's confirm). On every road - typed, post-objection,
    strategic, the courts' - an attack that certainly struck no blow
    (`attack_struck_no_blow`, the typed road's own fail-closed list) puts them
    back as they stood, and the square's notice with them; a march into an
    undefended province is a move and keeps the square broken and the drill
    dispersed (the drill's own line rides that result). Down (False): only
    the typed road gives back the counter-punch, as before."""
    return True


def attack_struck_no_blow(result) -> bool:
    """The outcomes of the attack road that certainly struck NO blow -
    FAIL-CLOSED: anything not listed is taken to have fought (a missing entry
    spends, it never mints a repeatable free attack). The typed road's
    counter-punch belt reads this list too (`CommandExecutor`)."""
    res = result if isinstance(result, dict) else {}
    if a_refused_attack_spends_nothing() and _a_blow_was_struck(res):
        # BA6-R3 (BA-6's review): a garrison stormed into an occupation, or any
        # exit carrying a fight, struck a blow whatever its other flags say
        return False
    return bool(
        not res.get("success", False)
        or res.get("requires_input")            # muster confirm
        or res.get("pending_interrupt")
        or res.get("awaiting_diplomatic_response")
        or res.get("war_purpose_popup")         # war purpose staged
        or res.get("opening_attack_guidance")   # a briefing, not a blow
        or res.get("occupation_started")        # walked in unopposed
        or res.get("strategic_order")           # a standing order written
        or res.get("state") == "awaiting_clarification")


def _gives_back_what_no_blow_spent(execute_attack):
    """WS-15 on every road: `_execute_attack` - the one door of the typed,
    insist, strategic and the courts' attacks - is wrapped, so what its first
    stage spends (the square and what breaking it clears, a first-turn drill,
    the counter-punch) comes back when the attack struck no blow. A decorator,
    so the driver stays a driver (CODE-2a: its body is the context, the loop
    and the last stage)."""
    @functools.wraps(execute_attack)
    def wrapper(self, *args, **kwargs):
        marshal = args[0] if args else kwargs.get("marshal")
        before = _what_the_open_may_spend(marshal) if marshal is not None else {}
        result = execute_attack(self, *args, **kwargs)
        if marshal is None:
            return result
        return _give_back_what_no_blow_spent(marshal, before, result, getattr(self, "_executor", None))
    return wrapper


def _waits_for_the_hand(execute_attack):
    """Row FUN, FUN-B2 ("the order of battle and the hand"): a KEY battle the
    player himself orders waits for his card and his words (`battle_hand`) -
    the attack is fought AHEAD on a copy of the world and nothing is applied
    until his last word. A decorator, under WS-15's (which stays the door's
    first: a card struck no blow, and what it gives back is what stood), so
    the driver stays a driver (CODE-2a) and a look-ahead runs the whole road,
    both wrappers with it. None from the hook: the attack runs now, as it
    always did."""
    @functools.wraps(execute_attack)
    def wrapper(self, marshal, target, world, game_state, skip_reckless_popup=False, command=None):
        from backend.game_logic import battle_hand as _battle_hand
        held = _battle_hand.before_the_attack(
            self, marshal, target, world, game_state, skip_reckless_popup, command)
        if held is not None:
            return held
        # Row FUN, FUN-B4: inside a turn every outermost attack is a DOOR — it may
        # stop the turn fought ahead (a key battle the player's marshal leads),
        # and a hand filed for it rides the side channel while it is fought
        door = _battle_hand.at_the_door(
            self, marshal, target, world, game_state, skip_reckless_popup, command)
        if door is None:
            return execute_attack(self, marshal, target, world, game_state,
                                  skip_reckless_popup=skip_reckless_popup, command=command)
        token, result = _battle_hand.enter_door(door), None
        try:
            result = execute_attack(self, marshal, target, world, game_state,
                                    skip_reckless_popup=skip_reckless_popup, command=command)
        finally:
            _battle_hand.leave_door(token, door, result)
        return result
    return wrapper


_A_FIGHTS_EVENTS = frozenset({"garrison_destroyed", "garrison_assault", "battle", "conquest"})


def _a_blow_was_struck(res: dict) -> bool:
    """The evidence a result carries that a fight happened: the strike's own
    credit, a tableau, a battle's result, or an assault's or battle's event
    (BA6-R3: a fortified garrison stormed ends in `occupation_started`, which
    the no-blow list reads as a walk-in)."""
    if res.get("counter_punch_used") or res.get("battle_diorama") or res.get("battle_result"):
        return True
    return any(isinstance(e, dict) and e.get("type") in _A_FIGHTS_EVENTS
               for e in (res.get("events") or []))


# What the attack road's first stage may spend before a free refusal: the
# square (and what breaking it clears), the drill, the counter-punch.
_SQUARE_KEYS = ("square_formation", "ai_square_cooldown", "strategic_order",
                "holding_position", "hold_region", "pending_interrupt")
_SPENT_BY_THE_OPEN = _SQUARE_KEYS + ("drilling", "drill_complete_turn",
                                     "counter_punch_available", "counter_punch_turns")


def _what_the_open_may_spend(marshal) -> Dict[str, Any]:
    kept = {k: getattr(marshal, k) for k in _SPENT_BY_THE_OPEN if hasattr(marshal, k)}
    kept["_location"] = getattr(marshal, "location", None)
    return kept


def _give_back_what_no_blow_spent(m, before: Dict[str, Any], result, executor=None):
    """WS-15: an attack that struck no blow puts back what its first stage
    spent - the square and what breaking it cleared (and its notice), the
    drill, the counter-punch. A march into an undefended province is a move:
    the square stays broken and the drill dispersed."""
    if not (a_refused_attack_spends_nothing() and before and attack_struck_no_blow(result)):
        return result
    said = str(result.get("message") or "") if isinstance(result, dict) else ""
    # a corps that marched - into an undefended province, or the first step
    # of the pursuit an attack out of reach becomes - has moved: its square
    # stays broken and its drill dispersed (the counter-punch is no blow's)
    marched = bool((isinstance(result, dict) and result.get("occupation_started"))
                   or getattr(m, "location", None) != before.get("_location"))
    if before.get("square_formation") and not getattr(m, "square_formation", False) and not marched:
        m.square_formation = True
        if "ai_square_cooldown" in before:
            m.ai_square_cooldown = before["ai_square_cooldown"]
        # what breaking the square cleared comes back only where nothing new
        # stands: an order or a question the attack itself wrote is kept
        if before.get("strategic_order") is not None and getattr(m, "strategic_order", None) is None:
            m.strategic_order = before["strategic_order"]
            for key in ("holding_position", "hold_region"):
                if key in before:
                    setattr(m, key, before[key])
            if (before.get("pending_interrupt") is not None
                    and getattr(m, "pending_interrupt", None) is None):
                m.pending_interrupt = before["pending_interrupt"]
        pending = getattr(executor, "_pending_square_break", None)
        if isinstance(pending, dict) and pending.get("marshal") == m.name:
            executor._pending_square_break = None
            executor._pending_square_break_msg = ""
    # the drill's own line rides an exit that dispersed it (`_attack_open`'s
    # DRILL CANCELLED) - such an exit fought or marched
    drill_line = f"DRILL CANCELLED: {getattr(m, 'name', '')}'s drill was interrupted"
    if (before.get("drilling") and not getattr(m, "drilling", False) and not marched
            and drill_line not in said):
        m.drilling = True
        m.drill_complete_turn = before.get("drill_complete_turn", -1)
    if before.get("counter_punch_available") and not getattr(m, "counter_punch_available", False):
        m.counter_punch_available = True
        m.counter_punch_turns = before.get("counter_punch_turns", 0)
    return result


def charge_has_a_man(target_marshal) -> bool:
    """OCT27-44 (the October 27, 2026 sweep): the glorious-charge road
    is mounted only when a HOSTILE CORPS stands at the resolved target -
    an empty enemy province takes the ordinary attack and is captured.
    Down (`lambda *a, **k: True`): the pre-sweep road, which sent a
    region name to the charge and failed "Cannot find target"."""
    return target_marshal is not None


# ── UI6-X15 / UI6-X16 (Session UI-6, November 13, 2026): THE DOCTRINE on the
# battle roads the named attack does not run through. A foreign commander's
# NAME and SIDE are public; his POSITION — his province, his distance,
# whether he is in range — is the fogged half (`llm_client._askable_enemy_
# names`). Measured on the 1805 boot (Kutuzov in fog): "Attack Marshal
# Kutuzov" answered "No marshals in range of Kutuzov", "Murat, charge
# Kutuzov" "Kutuzov is too far for Glorious Charge! Distance: 4, Range: 2",
# "Lannes, bombard Kutuzov" (guns) "Target out of range … adjacent regions",
# and the bare "bombard Kutuzov" "No artillery in bombardment range of
# Kutuzov" — each a verdict read off his LIVE province. Each now answers as
# the named road does ("No intelligence on Kutuzov's position"), free.

def _sighted_by_the_player(world, enemy) -> bool:
    """THE one sighting rule (`intel_surfaces.in_sight`) for the player."""
    from backend.game_logic.intel_surfaces import in_sight
    return in_sight(world, getattr(world, "player_nation", None), enemy)


def where_the_player_places(world, enemy):
    """`(province, "live" | "last")` — where the PLAYER places a foreign
    commander by THE one sighting rule (`intel_surfaces`: in sight, where he
    stands; out of sight, his newest sighting) — or `(None, "")` when no
    report places him. Our own corps and a court with no fog (an AI reading
    its own board never comes here) read live."""
    player = getattr(world, "player_nation", None)
    if enemy is None:
        return None, ""
    if getattr(enemy, "nation", None) == player or getattr(enemy, "captured_by", ""):
        # ours; or a prisoner — the prisoner road answers for a captive
        return enemy.location, "live"
    from backend.game_logic.intel_surfaces import in_sight, last_seen
    if in_sight(world, player, enemy):
        return enemy.location, "live"
    seen = last_seen(world, player, enemy.name)
    if seen and seen.get("location"):
        return str(seen["location"]), "last"
    return None, ""


def no_guns_refusal(marshal, command) -> Optional[Dict]:
    """PF-7 / UI6-X46: a "bombard" verb typed to a marshal with NO guns is
    refused - the ONE answer, given FIRST (before the range check, the
    sighting rule and every side effect of the attack road), so a man with no
    guns is never told how far a target is or where it stands. Player-issued
    only: the AI, strategic execution and auto-dispatch pass `command=None`."""
    if not command or getattr(marshal, "artillery", False):
        return None
    raw = str(command.get("raw_command") or "").lower()
    if not any(v in raw for v in ("bombard", "barrage", "shell", "cannonade")):
        return None
    return {
        "success": False,
        "message": (f"Berthier shakes his head. \"{marshal.name} commands "
                    f"no guns, Sire — he cannot bombard. Order a direct "
                    f"assault, or bring an artillery corps within range.\""),
        "free_action": True,
        "variable_action_cost": 0,
    }


def unseen_target_refusal(world, enemy, actor: str,
                          verb: str = "give chase") -> Optional[Dict]:
    """The free answer to a battle order on a foreign commander OUT of the
    player's sight (`intel_surfaces.in_sight`), or None for one in sight, one
    of ours, or no man at all. Named — his name is public — with nothing of
    where he stands: the strategic pursuit's own words ("No intelligence on
    Kutuzov's position, Sire. Scout for him before Ney can give chase.").
    A prisoner is answered by the prisoner road, never here."""
    player = getattr(world, "player_nation", None)
    if (enemy is None or getattr(enemy, "nation", None) == player
            or getattr(enemy, "captured_by", "")):
        return None
    from backend.game_logic.intel_surfaces import in_sight, last_seen_phrase
    if in_sight(world, player, enemy):
        return None
    # WS-R10 (row FR, Session FR-2 — the weak-spot readers' find 10): the one
    # sighting rule (RR6-X3) places an unseen man where he was last seen, and
    # the pursuit road accepts his chase from there ("pursues Kutuzov (at
    # Silesia)"). "No intelligence on his position" was false for a player
    # who holds a sighting — so it is said only when there is none; with one,
    # the answer names the sighting the player already holds, and nothing
    # more of where he stands now.
    _seen = last_seen_phrase(world, player, enemy.name)
    if _seen:
        message = (f"{humanize_entity_name(enemy.name)} is out of sight, Sire — he "
                   f"{_seen}. Scout for him before {actor} can {verb}, or pursue him "
                   f"from there.")
    else:
        message = (f"No intelligence on {humanize_entity_name(enemy.name)}'s "
                   f"position, Sire. Scout for him before {actor} can {verb}.")
    return {
        "success": False,
        "message": message,
        "variable_action_cost": 0,
        "fogged": True,
    }


def the_guns_kill_outright() -> bool:
    """WS-R5 (row FR, Session FR-2 — the weak-spot readers' find 5): a corps
    a bombardment shells to nothing — the target, or a corps its stray shells
    catch — is destroyed at once, at the field, by the ONE removal seam
    (`destroy_marshal(cause="bombardment")`, the cause the auto-kill road
    already used): the tombstone and the fall event name the field, the kill
    is counted for the battery's court, and a sovereign meets the
    battlefield's fate (the death roll or capture). Before, it went down the
    forced-retreat road — `_check_marshal_fate` returns None at strength 0 —
    and routed with 0 men, standing on the map until the next night's
    supply sweep removed it as "attrition". One line to reverse: return False."""
    return True


def shelled_morale(before, after):
    """m3, corrected (WS-3, the weak-spot review, November 14, 2026): guns
    alone never break a corps — a bombardment takes morale no lower than the
    forced-retreat threshold — and they never RALLY one. The floor was written
    `if morale < threshold: morale = threshold`, which lifted a corps that was
    already under it: a beaten corps at 12 was shelled UP to 25. A corps
    already under the threshold stays where it stood."""
    return max(after, min(before, FORCED_RETREAT_THRESHOLD))


def battle_dice(world, attacker, defender, region, kind: str = "battle", salvo=None):
    """WS-11 (row BA): the battle's own dice, or None.

    ONE identity for every caller on the battle road — the kind of fight, the
    two leads, the province and the province's battle count (`world.
    battle_counts`, saved; bumped when a battle is named, after its dice), and
    for a bombardment the battery's salvo of the turn, so a second salvo
    draws different dice. `campaign_variance.battle_rng` adds the campaign
    seed, the turn and the battles already fought this turn, and returns None
    on the `historical` seed: the caller then draws from the module `random`
    and passes no `rng` on (today's calls, byte for byte)."""
    from backend.game_logic.campaign_variance import battle_rng
    counts = getattr(world, "battle_counts", None) or {}
    parts = [kind, getattr(attacker, "name", attacker),
             getattr(defender, "name", defender), region,
             int(counts.get(region, 0) or 0)]
    if salvo is not None:
        parts.append(int(salvo))
    return battle_rng(world, *parts)


def battle_script_facts(ctx) -> dict:
    """Row BA (BA-1): what the attack knows that the tableau's builder is not
    handed — for the battle in acts (`battle_script.build_battle_script`).
    Plain data, display only: where each reinforcer marched from, the
    provinces the attack came in from and their +N on the dice, the
    supporting batteries' results, the guns on overwatch, the advance."""
    info = getattr(ctx, "flanking_info", None) or {}
    return {
        "reinforcer_origin": dict(getattr(ctx, "reinforcer_origin", None) or {}),
        "flanking_origins": sorted(str(o) for o in (info.get("unique_origins") or [])),
        "flanking_bonus": int(getattr(ctx, "flanking_bonus", 0) or 0),
        "auto_bombardment_results": list(getattr(ctx, "auto_bombardment_results", None) or []),
        "overwatch_count": int(getattr(ctx, "overwatch_count", 0) or 0),
        "advanced_to": getattr(ctx, "advanced_to", None),
        # Row BA, BA-5 (the review): the corps that had retreated earlier in the
        # turn, noted at the muster — the script tells a rout only where this
        # battle made it (`battle_script.a_rout_is_one_this_battle_made`)
        "retreated_before": sorted(getattr(ctx, "_bd_pre_retreated", None) or ()),
        # Row BA (BA-3): the word this clash is, when it is a word of an open
        # day of battle — absent for an opening clash and every ordinary one.
        **_the_days_word_fact(ctx),
    }


def _the_days_word_fact(ctx) -> dict:
    from backend.game_logic import battle_day as _battle_day
    said = _battle_day.word_line(ctx)
    return {"day_word": said} if said else {}


@dataclass(slots=True, repr=False, eq=False)
class AttackContext:
    marshal: Any
    target: Any
    world: Any
    game_state: Any
    skip_reckless_popup: Any
    command: Any
    staged_war_purpose: Any = field(init=False)
    counter_punch_message: Any = field(init=False)
    is_counter_punch: Any = field(init=False)
    drill_cancelled_message: Any = field(init=False)
    resolved_target: Any = field(init=False)
    nearest: Any = field(init=False)
    enemy: Any = field(init=False)
    m: Any = field(init=False)
    _target_auto_resolved: Any = field(init=False)
    _nation_hint: Any = field(init=False)
    result: Any = field(init=False)
    distance: Any = field(init=False)
    current_region: Any = field(init=False)
    _cross: Any = field(init=False)
    old_location: Any = field(init=False)
    attrition_info: Any = field(init=False)
    enemy_by_name: Any = field(init=False)
    target_location: Any = field(init=False)
    target_region: Any = field(init=False)
    _refusal: Any = field(init=False)
    enemy_marshal: Any = field(init=False)
    _stage_war_purpose_for_attack: Any = field(init=False)
    capture_result: Any = field(init=False)
    bombard_result: Any = field(init=False)
    muster_preview: Any = field(init=False)
    # S14D-X30: the foe the muster was read against, AS ORDERED — before the
    # cover swap and the battle; `what_if_line` on the resolved road names him.
    muster_foe: Any = field(init=False)
    covering_message: Any = field(init=False)
    flanking_info: Any = field(init=False)
    flanking_bonus: Any = field(init=False)
    flanking_message: Any = field(init=False)
    cavalry_charge_message: Any = field(init=False)
    battle_terrain: Any = field(init=False)
    fort_bonus: Any = field(init=False)
    pre_battle_attacker_strength: Any = field(init=False)
    pre_battle_defender_strength: Any = field(init=False)
    battle_region_name: Any = field(init=False)
    attacker_reinforcements: Any = field(init=False)
    defender_reinforcements: Any = field(init=False)
    arrived_names: Any = field(init=False)
    artillery_reinforced_adjacent: Any = field(init=False)
    # Row FUN, FUN-B5 (law 14): the gun corps that answered the call and are
    # KEPT NEXT DOOR on the field (`_field_guns`) — no corps of this battle
    guns_next_door: Any = field(init=False)
    reinforcer_origin: Any = field(init=False)
    side_primary: Any = field(init=False)
    results_list: Any = field(init=False)
    arriving: Any = field(init=False)
    order: Any = field(init=False)
    total_engaged_strength: Any = field(init=False)
    _side_results: Any = field(init=False)
    _r: Any = field(init=False)
    attacker_coord: Any = field(init=False)
    defender_coord: Any = field(init=False)
    atk_participants: Any = field(init=False)
    def_participants: Any = field(init=False)
    _atk_sovereign: Any = field(init=False)
    _def_sovereign: Any = field(init=False)
    p: Any = field(init=False)
    is_coordinated_battle: Any = field(init=False)
    _bd_pre_strengths: Any = field(init=False)
    # Row BA, BA-5 (the review): the participants already flagged as retreated
    # this turn when the battle mustered (display only: the script's rout)
    _bd_pre_retreated: Any = field(init=False)
    # WS-11 (row BA): the battle's own dice — a private `random.Random` on a
    # rolled campaign seed, None on `historical` (every draw then stays on the
    # module `random`). Set at the head of stage 10, before the first draw.
    battle_rng: Any = field(init=False)
    # Row FUN, FUN-B1: the field this battle is fought on (`battle_field.setup`)
    # or None for the one throw — set at the head of stage 13; what was fought
    # is left on it (`["fought"]`) for the split and the tableau's payload.
    field_setup: Any = field(init=False)
    # Row BA, BA-5 (BA5-X1): the enemy lead of the day OUR lead of this battle
    # held when it began ("" = none) - `battle_day.note_the_day_he_holds`, set
    # at the head of stage 10 on a served campaign, before anyone advances.
    _bd_day_held: Any = field(init=False)
    overwatch_count: Any = field(init=False)
    auto_bombardment_messages: Any = field(init=False)
    auto_bombardment_results: Any = field(init=False)
    support_bombardment_total_damage: Any = field(init=False)
    pursuit_block: Any = field(init=False)
    conquest_msg: Any = field(init=False)
    remaining_defenders: Any = field(init=False)
    pipeline_out: Any = field(init=False)
    atk_distribution: Any = field(init=False)
    def_distribution: Any = field(init=False)
    _iq5_atk_contrib: Any = field(init=False)
    _iq5_def_contrib: Any = field(init=False)
    _iq5_faith: Any = field(init=False)
    _iq5_atk_rubble: Any = field(init=False)
    _iq5_def_rubble: Any = field(init=False)
    _iq5_solo_applied: Any = field(init=False)
    _p: Any = field(init=False)
    _co6_lead_pre_strength: Any = field(init=False)
    _co6_committed_attacker: Any = field(init=False)
    _co6_lead_pre_strength_def: Any = field(init=False)
    _co6_committed_defender: Any = field(init=False)
    battle_result: Any = field(init=False)
    outcome: Any = field(init=False)
    atk_won: Any = field(init=False)
    def_won: Any = field(init=False)
    _n: Any = field(init=False)
    coord_context: Any = field(init=False)
    rel: Any = field(init=False)
    battle_name: Any = field(init=False)
    _jl_resolutions: Any = field(init=False)
    _kept_order_names: Any = field(init=False)
    enemy_destroyed: Any = field(init=False)
    destroyed_msg: Any = field(init=False)
    _was_free: Any = field(init=False)
    _removed: Any = field(init=False)
    forced_retreat_msg: Any = field(init=False)
    # FUN-B5 (the review, R2-4): where each lead stood before any retreat of the
    # battle — set at the head of stage 16, read by `_guns_wait_on_their_line`.
    _guns_stood: Any = field(init=False)
    conquered: Any = field(init=False)
    # EG-X5 (SF-RR4): the works a field win walked into, for the report.
    capture_note: Any = field(init=False)
    advance_losses: Any = field(init=False)
    # DDB-37 (Pre-Deploy S13b part 2): the province the victor advanced
    # into, on the battle event — the enemy phase said so only in prose.
    advanced_to: Any = field(init=False)
    # DDB-42: where this attack's alarm rows begin.
    _threat_rows_before: Any = field(init=False)


# ── Pre-Deploy S13b part 2: the field's behaviour seams (one function per
#    change, so the BASELINE_SERIES attribution can hold each one down —
#    `tools/_ddb_s13b_series_arms.py`; the code-health ratchet forbids a
#    module lever). ──

def a_battery_is_spared_its_own_shells() -> bool:
    """BA2-X12 (row BA, BA-4) seam: a battery is no victim of its own
    collateral roll. `_execute_bombardment` rolls stray shells for every corps
    in the target's province but the target — the firing battery included when
    it stands there (a marshal's objection or defiance turns an order into a
    bombardment of the nearest enemy within two provinces, and a gun ordered
    in support fires from inside the battle's own province): "FRIENDLY FIRE:
    Marmont — 636 casualties from stray shells!", a trust penalty and a
    relationship penalty against himself. Up: the battery is left out of the
    roll, on every road. Down (False): it is rolled for like any other corps
    there — the draw it took is part of the battle's stream on that road."""
    return True


def no_guns_from_a_sanctuary() -> bool:
    """Session G4 (DYNAMISM_SPEC.md §7d, November 11, 2026): no battery
    bombards OUT of a province whose owner is a third court not at war with
    the target's nation — for every court, the player's guns included (GR5).
    The bombardment seam asked nothing of the ground it fired from: on the
    played board a British gun park stood on Austrian soil after France's
    peace with Austria and shelled seven French corps for twenty turns,
    where `field_on_peace_soil` forbids those corps the field. A field
    fought out of such ground stays lawful — the attacker risks his army;
    a battery risked nothing. Down: session G3's tree."""
    return True


def fires_from_a_sanctuary(world, marshal, target_nation: str) -> str:
    """The court whose soil `marshal`'s guns would fire from, where that
    soil is a SANCTUARY against `target_nation`: owned by neither the
    firer's house nor the target's, and not at war with the target. ''
    otherwise, and with the seam down."""
    if not no_guns_from_a_sanctuary() or not target_nation:
        return ""
    region = world.get_region(getattr(marshal, "location", "") or "")
    owner = str(getattr(region, "controller", "") or "") if region is not None else ""
    if not owner:
        return ""
    house = str(world._top_overlord(owner) or owner)
    firer = str(getattr(marshal, "nation", "") or "")
    if house in (str(world._top_overlord(firer) or firer),
                 str(world._top_overlord(target_nation) or target_nation)):
        return ""
    if world.is_at_war(owner, target_nation):
        return ""
    return owner


def field_on_peace_soil(executor, marshal, enemy_location, world, enemy_nation=None):
    """DDB-14: the frontier guard's NEUTRAL arm for the LEAD's field — the
    same predicate the muster (`neutral_soil`) and the reinforcement
    relocation read. Returns the guard's dict, or None when the field is
    open to him. A gun firing from his own province does not march. An
    army standing on its OWN court's soil is not a third party's field: an
    attack on it is a declaration of war, and the war-purpose road owns it
    (`enemy_nation`).

    S14E-4: the peace preview ANNOUNCES this refusal before the peace is
    signed (`peace_sanctuary`), from `world_state.sheltering_court` — this
    guard's neutral arm, asked of the board the treaty would leave; the two
    are drift-pinned on every diplomatic state
    (`tests/test_s14f_row04.py::TestS14E4`). Change one, change both.

    The PLAYER's lead (GR5's named difference, recorded in
    SYSTEMS_REFERENCE §117): the ruling reads "a field on soil France is at
    peace with". The AI's lead keeps PT-F1's rule — an attack on an army
    standing on a third party's soil is legal, the pursuit halts at its
    frontier — so the School of War's counter-blow (Charles on Senarmont in
    Bavaria, at peace with Austria) still lands and no court shelters an
    army behind a neutral's border from the AI."""
    if marshal.nation != getattr(world, "player_nation", None):
        return None
    if (not enemy_location or enemy_location == marshal.location
            or getattr(marshal, "artillery", False)):
        return None
    # T0-C (CMDFEEL-3, GR-23): the objection's alternative builder asks this
    # same predicate with no executor in hand — the guard is the module-level
    # `pursuit_capture_block`, the method its delegate.
    block = (executor._pursuit_capture_guard(marshal, enemy_location, world)
             if executor is not None
             else pursuit_capture_block(marshal, enemy_location, world))
    if block is not None and block.get("arm") == "neutral":
        if enemy_nation and block.get("owner") == enemy_nation:
            return None
        return block
    return None


def pursuit_capture_block(marshal, region_name: str, world) -> Optional[dict]:
    """PT-F1's frontier guard, module-level (T0-C): the body of
    `CombatExecutor._pursuit_capture_guard`, which delegates here so a caller
    without an executor — the objection's alternative builder
    (`disobedience.get_enemies_in_range`) — reads the ONE predicate behind
    "no corps of ours may take the field there". None when the capture may
    proceed, else ``{"arm": "ally"|"neutral", "owner", "message"}``."""
    region = world.get_region(region_name)
    owner = getattr(region, "controller", None) if region else None
    if not owner or owner == marshal.nation:
        return None
    if world.is_at_war(marshal.nation, owner):
        return None
    if not world.can_attack_nation(marshal.nation, owner):
        rel = ("vassal" if world.get_diplomatic_state(
            marshal.nation, owner) == "VASSAL" else "ally")
        return {
            "arm": "ally",
            "owner": owner,
            "message": (
                f" {region_name} remains {owner}'s soil — we drove the "
                f"enemy from our {rel}'s province; it is not ours to take."),
        }
    return {
        "arm": "neutral",
        "owner": owner,
        "message": (
            f" {region_name} is {owner}'s soil, and we are not at war "
            f"with {owner}. {marshal.name} halts at the edge of conquest."),
    }


def war_purpose_bar(world, attacker_nation: str, target_nation: str) -> str:
    """T0-C (CMDFEEL-9, GR-28): the sentence that bars a declaration of war on
    `target_nation` today — the pair cooldown's own words (`pair_cooldown_words`:
    a settlement's fresh-peace floor, a truce's cooldown, an armistice that
    holds), the reading the declaration flow refuses on
    (`diplomatic_executor`, "§4e") — or '' when nothing bars it. Read BEFORE
    a War Purpose card is staged, so an attack the declaration would refuse
    is refused once, here, naming the turns left, instead of two modal cards
    and a refusal after the player has chosen a purpose."""
    if world is None or not attacker_nation or not target_nation:
        return ""
    if attacker_nation == target_nation:
        return ""
    from backend.game_logic.diplomacy import pair_cooldown_words
    words = pair_cooldown_words(world, attacker_nation, target_nation)
    if int(words.get("turns") or 0) <= 0:
        return ""
    return str(words.get("display") or "")


def peace_soil_refusal(marshal, enemy_marshal, block, world=None) -> dict:
    """DDB-14 / DDB-X17: the refusal of a field on peace soil, in ONE set of
    words for the attack and the charge — at no cost, naming the court.

    WS-2 (the weak-spot review, November 14, 2026): UI6-X35 names a man out
    of sight by his court ("<he> serves <court>, and we are at peace with
    <court>") — true when the soil is his own court's. But every caller's
    guard (`field_on_peace_soil`) returns NO block for a man on his own
    court's soil, so on every real road the court was a THIRD one: a Russian
    on Prussian soil "served Prussia" — false, and it told whose ground he
    stood on. A man out of sight on a third court's soil gets the one unseen
    answer every other battle order on him gets (`unseen_target_refusal`)."""
    from backend.display_names import display_nation as _dn, humanize_entity_name as _hn
    owner = _dn(block["owner"])
    # UI6-X35: where a foreign commander stands is the fog's — a man out of
    # sight is named by his court, never by the ground under him.
    _seen = world is None or bool(_whither(world, enemy_marshal, "x"))
    if not _seen and block["owner"] != getattr(enemy_marshal, "nation", None):
        return unseen_target_refusal(world, enemy_marshal, marshal.name) or {
            "success": False,
            "message": (f"No intelligence on {_hn(enemy_marshal.name)}'s position, "
                        f"Sire. Scout for him before {marshal.name} can give chase."),
            "variable_action_cost": 0,
            "fogged": True,
        }
    _ground = (f"{enemy_marshal.location} is {owner}'s soil" if _seen
               else f"{_hn(enemy_marshal.name)} serves {owner}")
    return {
        "success": False,
        "peace_soil": block["owner"],
        "message": (
            # S14E-X74: the roster key ("ArchdukeCharles") is never printed.
            f"{_hn(marshal.name)} cannot march on {_hn(enemy_marshal.name)}: "
            f"{_ground}, and we are at peace "
            f"with {owner} — no corps of ours may take the field "
            f"{'there' if _seen else 'against him'}."),
    }


def charge_on_peace_soil(executor, marshal, enemy_marshal, world):
    """DDB-X17 (Pre-Deploy S13b part 3): the player's glorious charge reads
    the lead's rule before it rides — typed, answered from the popup, or
    fired by the reckless stage of an attack. The guard's dict, or None.
    The AI keeps PT-F1 (`field_on_peace_soil` is the player's alone)."""
    return field_on_peace_soil(executor, marshal, enemy_marshal.location, world,
                               enemy_nation=enemy_marshal.nation)


def pending_glorious_charge_marshal(world):
    """The player's marshal whose CHARGE / RESTRAIN question stands, or None —
    the one lookup the answer, the typed `charge` / `restrain` and the
    popup's price gate read (ACH-F2)."""
    for m in world.marshals.values():
        if getattr(m, 'pending_glorious_charge', False) and m.nation == world.player_nation:
            return m
    return None


def player_muster_gate_arms(marshal, odds_band: str) -> bool:
    """DDB-R2 (Pre-Deploy S13b part 3; `DESIGN_REFINEMENT.md` DDB-D2 — WIDEN
    THE GATE TO "POTENTIAL DISASTER"): the PLAYER's attack pauses on its
    muster at an unfavourable band whatever the lead's personality — the
    user's own CA9-D2 test ("entering potential disaster") kept, its "and
    cautious" clause dropped on its own stated condition (DD-B's play: three
    non-cautious leads walked into unfavourable odds unwarned). A favourable
    attack fires at once (CR-6 (b)/(d)); the sovereign never pauses
    (NAPOLEON_SPEC §15.9a). `objection_v2.MUSTER_GATE_BAND` /
    `MUSTER_GATE_PERSONALITIES` and `muster_gate_arms` are untouched — the
    AI's gate and the glory hunt read them, so every series holds; that
    predicate still decides whose voice halts (a cautious marshal's own, or
    Berthier's)."""
    from backend.commands.objection_v2 import MUSTER_GATE_BAND
    if (getattr(marshal, "is_sovereign", False)
            or getattr(marshal, "personality", None) == "sovereign"):
        return False
    return odds_band == MUSTER_GATE_BAND


def covering_ally(world, enemy):
    """The ALLY COVERS RETREAT rule (`_attack_cover_flank_charge`): a
    target that retreated this turn is covered by the strongest corps of his
    line in his province that did not retreat too (FUN-B6 SCREEN, below; with
    it down, by the strongest man of his nation there) — None when he stands
    exposed, or did not retreat. ONE source: the swap reads it, and so does
    every quote of the battle (`answering_defender`) and, with SCREEN up, the
    courts' own reckoning of an exposed target
    (`EnemyAI._evaluate_target_ratio`, FUNB6-24).

    FUN-B5 (the guns on the map): a gun corps is covered besides by the line
    it stands behind, retreat or none (`line_before_the_guns`) — read here,
    after the old rule, so the swap, the quotes and the courts' odds
    (`enemy_ai.priced_defender`) all follow the one source.

    FUN-B6 SCREEN (`world_state.only_a_corps_covers_a_retreat`): only a corps
    of the line covers a retreat — never a gun corps, a remnant, a broken or
    taken corps (`line_beside_the_guns`). Down: any man of his nation."""
    cover = None
    if getattr(enemy, 'retreated_this_turn', False):
        from backend.models.world_state import only_a_corps_covers_a_retreat
        if only_a_corps_covers_a_retreat():
            standing = line_beside_the_guns(world, enemy)
        else:
            standing = [
                m for m in world.marshals.values()
                if m.location == enemy.location
                and m.nation == enemy.nation
                and m.name != enemy.name
                and m.strength > 0
            ]
        candidates = [m for m in standing if not getattr(m, 'retreated_this_turn', False)]
        cover = max(candidates, key=lambda m: m.strength) if candidates else None
    if cover is None:
        cover = line_before_the_guns(world, enemy)
    return cover


def line_beside_the_guns(world, gun) -> list:
    """FUN-B5, the guns on the map: the corps of a gun corps' own nation that
    stand in its province and are no gun corps themselves — its LINE. A corps
    that is broken, taken or destroyed is no line, and neither is a remnant
    (WS-R7's `counts_as_a_corps`: the review, R2-2 — fifty men left beside
    the guns took every attack on them and lost it, and the guns stood
    untouched). Plain reads; the one notion COVER (`line_before_the_guns`)
    and FOLLOW (`_the_guns_go_with_their_line`) both read."""
    from backend.game_logic.battle_scale import counts_as_a_corps
    return [m for m in world.marshals.values()
            if m.location == gun.location and m.nation == gun.nation and m.name != gun.name
            and m.strength > 0 and counts_as_a_corps(m) and not getattr(m, 'artillery', False)
            and not getattr(m, 'broken', False) and not getattr(m, 'captured_by', '')]


def line_before_the_guns(world, enemy):
    """FUN-B5 COVER (December 5, 2026 — the cheap trick the trials found): an
    attacker named the enemy's 3,000-man gun corps as his target while a whole
    army of its nation stood in the same province, and the guns fought alone
    as a line of foot — beaten every time, and taken 4 times in 10 (Bavaria's
    Deroy on Smola at Munich beside Mack, turn 1). The guns stand behind their
    line: the attack falls on the strongest corps of the line — one that has
    not been driven back today if there is one, else the strongest that has
    (a beaten army's guns are no softer a target than the army). The same
    rule covers them from a salvo named at them (the review, R2-1) and from the
    stray shells of one aimed at their line, which find them by their own men
    (`_execute_bombardment`'s collateral roll). None for a target that is no
    gun corps, one with no line beside it, and with the seam down
    (`world_state.the_line_covers_its_guns`)."""
    if not getattr(enemy, 'artillery', False):
        return None
    from backend.models.world_state import the_line_covers_its_guns
    if not the_line_covers_its_guns():
        return None
    line = line_beside_the_guns(world, enemy)
    if not line:
        return None
    stood = [m for m in line if not getattr(m, 'retreated_this_turn', False)]
    return max(stood or line, key=lambda m: (m.strength, m.name))


def answering_defender(world, enemy):
    """SFR-D6 (SF-RR4, October 21, 2026): the man who will stand in the
    battle. `Massena, fortify` → "(Trust him and he will attack Mack at
    Tyrol instead.)", the muster "vs Mack (small force) — favorable", and
    the battle was fought against the Archduke Charles, stepping in to
    cover Mack's retreat (Massena lost 9,127 to his 1,659): every quote
    read the named target, the swap ran after them. The muster and the
    Trust arm's words read the man the swap will put in the field."""
    return covering_ally(world, enemy) or enemy


def why_another_stands(world, enemy):
    """Row FUN, Session FUN-B6 (December 7, 2026 — the sibling sweep of
    SCREEN): the man who will stand in the battle in place of the one an order
    named, and WHY, read as the battle's own stage 9 reads it
    (`_attack_cover_flank_charge`): `(answering_defender, why)`, `why` one of
      ""        the named man stands himself;
      "guns"    the attack falls on the line in front of his guns (FUN-B5
                COVER: he is a gun corps that did not fall back today, or
                whose line fell back too);
      "retreat" a corps steps forward to cover a man who fell back today (the
                ALLY COVERS RETREAT rule).
    ONE reading for every surface that names the man before the battle — the
    read-back's muster, the Trust arm's words and the battle card. The muster
    and the Trust arm read "covering Smola's retreat" for an attack named at
    Smola's guns, which had fallen back from nothing; the card spoke of Smola's
    line, and said nothing of who would stand."""
    stands = answering_defender(world, enemy)
    if stands is enemy:
        return stands, ""
    if (not getattr(enemy, 'retreated_this_turn', False)
            or getattr(stands, 'retreated_this_turn', False)):
        return stands, "guns"
    return stands, "retreat"


def holds_a_post(marshal) -> bool:
    """SFR-D5 (SF-RR4, October 21, 2026): a marshal standing on the post a
    HOLD order gave him does not march to another man's battle —
    MULTI_MARSHAL_SPEC §Reinforcement rule 8 ("HOLD order blocks
    reinforcement. Player uses HOLD to prevent unwanted relocation"). The
    rule read only `holding_position`, which a LITERAL marshal's hold sets
    alone, so `Massena, hold Milan` — an aggressive man's hold — left him
    free to be drawn: the Emperor's muster named Massena and Teulie, Milan
    stood bare, and fell on turn 5. A hold not yet reached is a march, and
    marches as before."""
    if getattr(marshal, 'holding_position', False):
        return True
    order = getattr(marshal, 'strategic_order', None)
    return bool(order is not None
                and getattr(order, 'command_type', '') == "HOLD"
                and getattr(order, 'target', None) == getattr(marshal, 'location', None))


def the_muster_names_only_an_order_that_brings() -> bool:
    """BA2-X7 (row BA, BA-4): Berthier's two lever sentences — the muster
    row's hint and the arrival note's "order '…' and it rises to about N%" —
    name the order only where sending it BRINGS the corps, read from where
    the order's first march leaves him (`order_quotes.what_the_order_delivers`,
    the chips' own reading). They read every corps from where he STOOD: on
    the opening battle "a written order ('Bernadotte, support Ney') would
    likely bring him" — and the order marched him at once to Munich, from
    whose mountains he cannot reach the field. Display only: it moves no
    number. Down (False): the sentences as they were."""
    return True


def _order_would_not_bring(m, lead, lever) -> str:
    """BA2-X7: what the muster says where the order would NOT bring him —
    where it would march him instead, or nothing. Never the order's own
    words in quotes: a sentence that names the order is a promise."""
    why = str((lever or {}).get("why_not") or "")
    if why == "marches_away":
        return (f"— an order to support {lead.name} would march him to "
                f"{lever.get('stop')}, out of reach of this field")
    if why == "no_odds" and lever.get("stop") and lever.get("stop") != m.location:
        return (f"— an order to support {lead.name} would march him to "
                f"{lever.get('stop')}, and from there he cannot reach this field in time")
    if why == "asks":
        return (f"— an order to support {lead.name} would stop him at a "
                f"question of his own: a corps stands on his road")
    if why == "asks_first":
        return f"— an order to support {lead.name} would first ask you about his road"
    return ""


def muster_row_hint(m, lead, code: str, will_join: bool, battle_region, lever=None) -> str:
    """The muster row's road for the player, or "": the standing order that
    would bring a man who will not come (§6.3, MC-1), the HOLD he keeps
    (SFR-D5 — and the order that moves him off it), and the march a joiner
    sets aside for the day (RR4-X11: said at the muster, not only at the
    next tick's "answered the guns … resumes next turn").

    BA2-X7: `lever` is what the order would DELIVER
    (`CombatExecutor._order_lever`); with it in hand the order is named only
    where it brings him — else the hint says where it would march him
    instead, or nothing. None: the sentences as they were."""
    if (lever is not None and not lever.get("brings")
            and code in ("literal_awaits_orders", "eyes_on_a_crown", "holding_position")):
        return _order_would_not_bring(m, lead, lever)
    if code == "literal_awaits_orders":
        return f"— order '{m.name}, support {lead.name}' and he will march"
    if code == "eyes_on_a_crown":
        # MC-1: the counter-lever must be discoverable — put the order in
        # writing and he mostly comes.
        return (f"— a written order ('{m.name}, support {lead.name}') "
                f"would likely bring him")
    if code == "holding_position" and m.location:
        return (f"at {m.location} — order '{m.name}, support {lead.name}' "
                f"and he leaves it to march")
    standing = getattr(m, "strategic_order", None)
    if (will_join and standing is not None
            and getattr(standing, "command_type", "") in ("MOVE_TO", "PURSUE", "SUPPORT")
            and getattr(standing, "target", None) not in (lead.name, battle_region)):
        from backend.commands.executor import set_aside_clause
        what = set_aside_clause(m, standing).split("'s ", 1)[-1].replace(" is set aside.", "")
        return f"— his {what} waits a day"
    return ""


def staff_muster_reading(combat, marshal, enemy, world) -> dict:
    """SFR-D4 (SF-RR4, October 21, 2026): the contact interrupt's staff note
    reads the muster's own figure and band. It summed the joiners without
    the coordination the muster prices (`_priced_coordination`), so one
    corps read "35,833 with the muster committed … Odds unfavorable" at the
    interrupt and "expect about 42,734 … favorable" at the muster a click
    later. `{"committed": float, "band": str | None}` — `muster_odds`, the
    reading the preview prints and the gates read."""
    odds = combat.muster_odds(marshal, enemy, world)
    return {"committed": float(odds.get("committed_attacker", 0.0) or 0.0),
            "band": odds.get("band")}


def what_if_line(marshal, enemy) -> str:
    """DDB-R2 (2): the free preview, taught where the muster rides a result."""
    from backend.display_names import humanize_entity_name
    return (f"Ask 'what if {humanize_entity_name(marshal.name)} attacks "
            f"{humanize_entity_name(enemy.name)}' to read the muster before you "
            f"commit — it costs nothing.")


_MARCH_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
                6: "six", 7: "seven", 8: "eight", 9: "nine"}


def pursuit_ask(ctx, cost):
    """DDB-R1 (Pre-Deploy S13b part 3; `DESIGN_REFINEMENT.md` DDB-D1 — ASK
    FIRST): a typed attack on a marshal out of reach no longer becomes a
    2-AP pursuit that marches at once. It asks, at no cost, naming the
    pursuit's price and its first march; yes / pursue re-issue the attack
    with `_pursuit_confirmed` (today's upgrade, NPC-D4's terms), no /
    cancel spend nothing (CR-2's grammar, `clarification`).

    Typed player orders only (the command carries the typed line,
    `_raw_input`): the post-objection road, `take <foe>`, strategic
    execution, an unordered attack and the answered ask keep today's
    upgrade; the AI never reaches the range check's player arm. Asks only
    an answer that can be carried out — a marshal the pursuit would refuse
    (broken, recovering, fortified, drilling, engaged, already on that
    pursuit, the quarry unseen, no road) falls through to the upgrade's own
    free refusal. Returns the clarification response, or None."""
    cmd = ctx.command
    if not isinstance(cmd, dict) or "_raw_input" not in cmd:
        return None
    if (cmd.get("_pursuit_confirmed") or cmd.get("_muster_confirmed")
            or cmd.get("_strategic_execution") or cmd.get("_autonomous_execution")
            or _attack_is_unordered(cmd)):
        return None
    world, marshal, enemy = ctx.world, ctx.marshal, ctx.enemy_by_name
    # UI6-X38: a court we are at peace with is no pursuit to offer — the
    # upgrade's own free refusal ("We are not at war with …") answers it, as
    # it answers a man within reach (and as the readback reads it).
    if not world.is_at_war(marshal.nation, enemy.nation):
        return None
    raw = str(cmd.get("_raw_input") or "")
    from backend.commands.parser import rewrite_take_objective
    if raw and rewrite_take_objective(raw, None, world)[0] != raw:
        return None
    if (marshal.in_retreat_recovery() or getattr(marshal, "broken", False)
            or getattr(marshal, "fortified", False)
            or getattr(marshal, "drilling", False)
            or getattr(marshal, "drilling_locked", False)):
        return None
    order = getattr(marshal, "strategic_order", None)
    if (order is not None and getattr(order, "command_type", "") == "PURSUE"
            and str(getattr(order, "target", "")).lower() == enemy.name.lower()):
        return None
    if any(m.nation != marshal.nation and m.strength > 0
           and world.is_at_war(marshal.nation, m.nation)
           for m in world.get_marshals_in_region(marshal.location)):
        return None
    from backend.commands.strategic import march_road, pursue_known_location
    where = pursue_known_location(world, marshal, enemy)
    if not where:
        return None
    road, refusal, _kind = march_road(world, marshal, where, "PURSUE")
    if refusal is not None or not road:
        return None
    from backend.commands.clarification import strategic_reissue_command
    from backend.display_names import display_nation, humanize_entity_name
    first = road[0]
    owner = getattr(world.get_region(first), "controller", None)
    soil = (f", {display_nation(owner)}'s soil"
            if owner and owner != marshal.nation else "")
    steps = len(road)
    marches = f"{_MARCH_WORDS.get(steps, str(steps))} march{'es' if steps != 1 else ''}"
    quarry = humanize_entity_name(enemy.name)
    # A foe we can see across the first march is met there, not passed.
    blocker = next((m for m in world.get_visible_enemies(marshal.nation)
                    if m.location == first and m.strength > 0
                    and m.name != enemy.name), None)
    first_march = (f"the first march meets {humanize_entity_name(blocker.name)} "
                   f"at {first}{soil}" if blocker is not None else
                   f"the first march takes {marshal.name} to {first}{soil}")
    # RR6-X5 (RR6-X3's sweep): a man out of sight is where he was LAST SEEN —
    # the ask said "stands at" over a sighting turns old, as the desk never did.
    from backend.game_logic.intel_surfaces import last_seen
    _seen = last_seen(world, marshal.nation, enemy.name) or {}
    if _seen.get("source") == "live":
        placed = f"{quarry} stands at {where}"
    else:
        _ago = int(getattr(world, "current_turn", 0) or 0) - int(_seen.get("intel_turn") or 0)
        _when = ("this turn" if _ago <= 0
                 else f"{_ago} turn{'s' if _ago != 1 else ''} ago")
        placed = f"{quarry} was last seen at {where} {_when}"
    # S14E-X131 / S14E-X86: what the road and its first march also cost, said
    # before the question - the shut direct road this road goes round (the
    # detour ask's own sentence, `march_detour_reading`) and the campaign pay
    # the first march's soil draws (the march card's own sentence,
    # `campaign_pay_line`). Both are '' on an open road over soil that draws
    # nothing, so the ask is the DDB-R1 sentence byte for byte.
    from backend.commands.movement_executor import campaign_pay_line, front_line
    from backend.commands.strategic import march_detour_reading, march_detour_sentence
    riders = ""
    _detour = march_detour_reading(world, marshal, where, road, "PURSUE")
    if _detour is not None:
        riders += " " + march_detour_sentence(where, _detour)
    _pay = campaign_pay_line(world, marshal, first)
    if _pay:
        riders += " " + _pay
    # S14G-X29 (Pre-Deploy S14h part 1, October 26, 2026): and the front the
    # first march is, if a truce of ours leaves the ally's war on that soil.
    _front = front_line(world, marshal, first)
    if _front:
        riders += " " + _front
    # S14G-X51 (Pre-Deploy S14h part 1, October 26, 2026): and the guarded
    # ground the pursuit's road crosses, if an active guard_neutrality design
    # guards any of it (S14G-11's reading, `strategic.march_guard_reading` -
    # the pursuit ask is this road's ONE question, the answered order never asks
    # again, so the sentence must be here: "... costs -25 with Prussia").
    from backend.commands.strategic import march_guard_reading, march_guard_sentence
    _guard = march_guard_reading(world, marshal, where, road, "PURSUE")
    if _guard is not None:
        riders += " " + march_guard_sentence(_guard)
    question = (f"{placed}, {marches} off.{riders} Pursue him "
                f"({plural(cost, 'action')} — a standing order; {first_march}), or cancel?")
    reissue = f"{humanize_entity_name(marshal.name)}, attack {quarry}"   # UI6-X27 (R7)
    return {
        "success": True,
        "free_action": True,
        "state": "awaiting_clarification",
        "type": "clarification",
        "clarification_kind": "pursuit_ask",
        "strategic_type": "PURSUE",
        "marshal": marshal.name,
        "message": question,
        "original_command": raw,
        "interpreted_target": enemy.name,
        "interpretation_reason": "out_of_reach",
        "options": [{
            "label": f"Pursue {quarry} ({plural(cost, 'action')})",
            "value": "specify",
            "target": enemy.name,
            "command": reissue,
            "aliases": ["pursue", "pursue him", f"pursue {enemy.name.lower()}",
                        strategic_reissue_command(marshal.name, "PURSUE", enemy.name).lower(),
                        f"{marshal.name} pursue {enemy.name}".lower()],
            # The answer re-issues the attack as asked: the range check's
            # upgrade runs, with the player's own words (NPC-11).
            "flags": {"_pursuit_confirmed": True, "_raw_input": raw},
        }],
        "action_summary": world.get_action_summary(),
        "game_state": world.get_filtered_game_state_summary(),
    }


def returns_reinforcers_from_works(ctx) -> str:
    """DDB-14: when the lead halts before a province's works, the corps that
    marched to his guns return to their origins (Gate 4's return), and say
    so. Returns the sentences ('' when none)."""
    msg = ""
    for p in ctx.atk_participants:
        origin = ctx.reinforcer_origin.get(p.name)
        if (origin and p.name != ctx.marshal.name and p.strength > 0
                and p.location == ctx.target_location):
            p.location = origin
            p.clear_iron_resolve()
            msg += f" {p.name} returns to {origin} — the works still hold."
    return msg


def forced_retreat_clears_counter_punch(marshal, world) -> None:
    """DDB-38: a corps driven from the field has no free strike to make —
    the counter-punch a stalemate earned is cleared, with its rail row."""
    if not getattr(marshal, "counter_punch_available", False):
        return
    marshal.counter_punch_available = False
    marshal.counter_punch_turns = 0
    try:
        from backend.notifications import COUNTER_PUNCH_EARNED
        world.notifications.dismiss_by_type(
            COUNTER_PUNCH_EARNED,
            lambda n: (n.get("details") or {}).get("marshal") == marshal.name)
    except Exception as exc:
        _errors.report(exc, "combat_executor.forced_retreat_clears_counter_punch: dismiss_by_type")


# S14G-M3 (Pre-Deploy S14h part 2, October 26, 2026): the alarm a won battle
# adds to Europe's, as the pipeline applies it - ONE definition, read by the
# post-combat pipeline (`add_threat`, both combat copies and the autonomous
# attack's in `world_state`) AND by the muster's "A win here adds +3 ..." line,
# so the figure the player is told before the attack is the figure the
# battle's own "[Alarm]" line then prints. The values are the pipeline's own,
# unchanged (the series is byte-identical).
BATTLE_WIN_ALARM = 3
DECISIVE_VICTORY_ALARM = 5


def battle_win_on_own_soil(world, region_name, nation, conquered=False) -> bool:
    """DDB-42: a win in a province the victor owns — driving an invader from
    its own soil — is no conquest (EB-4.3's rule, applied to the province).
    Owned BEFORE the battle: a field the win itself conquered reads as the
    victor's by the time the pipeline asks, so ``conquered`` rules it out."""
    if conquered:
        return False
    field_region = world.get_region(region_name) if region_name else None
    return bool(field_region is not None and nation
                and getattr(field_region, "controller", None) == nation)


def _bare_battle_line(formatted: str) -> str:
    """Row IC, Session 4 (IC-13): `Name: "line"` (the battle pickers' form) ->
    the bare line."""
    text = str(formatted or "")
    if ': "' in text:
        text = text.split(': "', 1)[1]
        if text.endswith('"'):
            text = text[:-1]
    return text


class CombatExecutor:
    """Handles all combat-related execution: attack, charge, bombardment, garrison."""

    def __init__(self, parent_executor):
        """Initialize with reference to parent CommandExecutor for shared state access."""
        self._executor = parent_executor
        self.combat_resolver = parent_executor.combat_resolver

    # ════════════════════════════════════════════════════════════════════════════════
    # MULTI-MARSHAL COORDINATION (Phase 7, Session 57+)
    # Combined arms detection, coordination bonuses, dedicated support, adjacent support.
    # Extracted from executor.py in R10B (Architecture Refactoring Session 10B).
    # ════════════════════════════════════════════════════════════════════════════════

    def _count_unit_types(self, region: str, nation: str, world: WorldState,
                          assume_present=None, assume_absent=None) -> int:
        """
        Count distinct unit types among eligible same-nation marshals in a region.

        Eligible: alive (strength > 0), not broken, not retreating, not recovering.
        Garrison detachments do NOT count (region property, not marshal).
        Fortified marshals DO count — their presence matters.

        Returns 1-3 (infantry, cavalry, artillery).
        """
        types_seen = set()
        # SF-CL-1: `assume_present` — marshals priced AS IF standing in the
        # region (the muster's WILL JOIN set, before they march). Same
        # eligibility filters as the men who are there.
        gone = set(assume_absent or [])
        candidates = [m for m in world.marshals.values()
                      if m.location == region and m.nation == nation
                      and m.name not in gone]
        for extra in (assume_present or []):
            if extra.nation == nation and all(extra.name != c.name for c in candidates):
                candidates.append(extra)
        for m in candidates:
            if not counts_as_a_corps(m):          # WS-R7: a remnant adds no arm
                continue
            if getattr(m, 'broken', False):
                continue
            if getattr(m, 'retreated_this_turn', False):
                continue
            if getattr(m, 'retreat_recovery', 0) > 0:
                continue
            # Determine unit type
            if getattr(m, 'artillery', False):
                types_seen.add('artillery')
            elif getattr(m, 'cavalry', False):
                types_seen.add('cavalry')
            else:
                types_seen.add('infantry')
        return len(types_seen)

    def _get_combined_arms_bonus(self, type_count: int) -> tuple:
        """
        Get combined arms attack/defense bonus from unit type diversity.

        Returns (attack_bonus, defense_bonus) as floats.
        1 type = (0.0, 0.0), 2 types = (0.10, 0.05), 3 types = (0.20, 0.10)
        — `Marshal.COMBINED_ARMS_BONUS` (GRD-34: the magnitudes' one home).
        """
        if type_count >= 3:
            return Marshal.COMBINED_ARMS_BONUS[3]
        elif type_count >= 2:
            return Marshal.COMBINED_ARMS_BONUS[2]
        return (0.0, 0.0)

    # Relationship → coordination scaling factors (§3 of MULTI_MARSHAL_SPEC)
    # — GRD-34: the same dict as `Marshal.RELATIONSHIP_SCALING` (one home).
    _RELATIONSHIP_SCALING = Marshal.RELATIONSHIP_SCALING

    # CO-1 (Combat Overhaul Phase 1, spec §0.3 G-1): committed reinforcing
    # corps add STRENGTH to the clash, not just a capped coordination %.
    # Each reinforcer's contribution is α · strength · effectiveness ·
    # attack_modifier · relationship_factor (CO-1b). α is the sweep-tuned
    # discount (Sweep 1a; a reinforcer is worth ~α·attack_mult of its raw
    # strength relative to leading its own corps). Single source, read by
    # both the resolution path and the muster odds band (CO-2).
    COMMITTED_ALPHA = 0.6
    # FA-D23 (slice 17, Phase 2): trust's ONE consequence both sides share — a
    # reinforcer at the HOSTILE tier (trust < 30, objection_v2's own line)
    # brings this fraction of his weight to a colleague's field, on either
    # side. Blessed, in-band tunable. False = trust reaches no field.
    TRUST_REACHES_THE_FIELD = True
    BROKEN_TRUST_CONTRIBUTION = 0.5
    # §15.5.7 (row BA, BA-4; the user's tick): the fraction of his weight a
    # corps brings when its arrival roll was won by 5 points or fewer — the
    # last hour. The seam is `the_last_hour_brings_three_quarters`.
    LAST_HOUR_CONTRIBUTION = 0.75
    # IQ-5 "Both Sides of the Butcher's Bill" (PR-X2): every surface that
    # shows a REINFORCED side's losses says whose losses they are — the
    # defender's report scope, the event side's `casualties_scope` /
    # `lead_remaining`, the co-located stack's mass and loss lines, the
    # campaign log bounded by the whole field, and the dispatch's per-man
    # "mauled" beat. Display only (GR6): no mechanical figure moves.
    # False = the pre-IQ-5 surfaces, byte for byte.
    BOTH_SIDES_NAME_THEIR_SCOPE = True
    # IQ-5 (PR-X3): trust's price is named where it is paid — the muster
    # row branched on cause, `battle_report["trust_note"]`, the jealousy
    # card's true fraction, the diorama's `faith` caption. Display only;
    # keys off the trust factor actually APPLIED, so TRUST_REACHES_THE_FIELD
    # False yields no copy either. False = the pre-IQ-5 strings.
    TRUST_NAMES_ITS_PRICE = True

    def _pair_contribution_breakdown(self, lead, ally) -> dict:
        """IQ-5 R7: the ONE source for the contribution arithmetic AND the
        copy that names its cause — see module `pair_contribution_breakdown`.
        `self` is the lever owner, so an instance-level flip still reaches."""
        return pair_contribution_breakdown(lead, ally, owner=self)

    def _pursuer(self, ctx):
        """§15.5.7 (row BA, BA-4): who pursues, and with what — `(corps,
        bonus)`. The lead, when his own ability pursues (as it always did).
        Else the highest bonus among the victor's corps that FOUGHT: the
        attack's participants (the corps that marched in and those that stood
        on the field) who committed something to it — a man who withheld
        everything pursues nothing. The first in the field's order on a tie."""
        lead = ctx.marshal
        bonus = pursuit_bonus(lead)
        if bonus > 0 or not a_pursuit_is_any_corps_that_fought():
            return lead, bonus
        best, most = lead, 0
        for corps in getattr(ctx, "atk_participants", None) or []:
            if corps is lead or corps.name == lead.name:
                continue
            if int(getattr(corps, "strength", 0) or 0) <= 0:
                continue
            if self._pair_contribution_scale(lead, corps) <= 0.0:
                continue
            got = pursuit_bonus(corps)
            if got > most:
                best, most = corps, got
        return best, most

    def _cut_by_the_last_hour(self, ctx, late_atk, late_def) -> list:
        """§15.5.7 (row BA, BA-4): the corps whose weight the last hour
        actually CUT — named late by their arrival rolls and bringing
        something to cut (a man who withholds everything brings three
        quarters of nothing, and his row says so already). In the field's
        order, the attacker's side first; for `battle_result["last_hour"]`,
        which the battle in acts tells from."""
        cut = []
        for lead, corps, late in (
                (ctx.marshal, ctx.atk_participants, late_atk),
                (ctx.enemy_marshal, ctx.def_participants, late_def)):
            for p in corps if late else ():
                if p.name in late and self._pair_contribution_scale(lead, p) > 0.0:
                    cut.append(str(p.name))
        return cut

    def _weight_scale(self, lead, ally, late=()) -> float:
        """§15.5.7 (row BA, BA-4): `_pair_contribution_scale` for the
        RESOLVER, which knows who arrived at the last hour (`late`: the names
        `last_hour_names` read off the arrival rolls). A corps not among them —
        every corps, for the forecast and with the seam down — reads the
        scale every other reader does, through the very same call."""
        if late and ally.name in late:
            return float(pair_contribution_breakdown(
                lead, ally, owner=self, last_hour=True)["scale"])
        return self._pair_contribution_scale(lead, ally)

    def _pair_contribution_scale(self, lead, ally) -> float:
        """How much of `ally`'s weight actually reaches a battle `lead` leads.

        A5 (CA9 row 3): EXTRACTED, not new. This body was inline in
        `_committed_reinforcement_strength` and nowhere else, so the muster
        preview — the screen the player reads immediately before committing —
        had no way to know that an aggressive marshal nursing a grievance
        brings a hard ZERO. Measured in the audit: committed strength
        24,840 -> 0, win rate 7/8 -> 1/8, and the row still read "will march
        to the sound of the guns".
        There is now ONE source, and the preview calls it rather than keeping
        a second opinion (the house pattern: the advisory surface calls the
        executor's own predicate).

        ×0.0 hostile … ×1.5 devoted on the MC-3 scale, then the Jealousy v3.2
        withholding, which mirrors `_calculate_per_ally_coordination`: an
        aggressive grievance is a hard 0.0, a non-aggressive one reads the
        worse direction of the pair.

        IQ-5 R7: the body moved into `pair_contribution_breakdown`, which
        returns the same product together with its factors, so the copy that
        names the cause (trust vs the relationship) reads the very numbers
        the arithmetic multiplied. This returns its `["scale"]` — the
        arithmetic is identical, pinned by a drift census.
        """
        return self._pair_contribution_breakdown(lead, ally)["scale"]

    def _committed_share(self, lead, r, scale: float) -> float:
        """IQ-5 R7: one reinforcer's committed term at `scale` — the per-man
        body of `_committed_reinforcement_strength`, extracted so the trust
        note can quote "committed N where he would have brought M" off the
        SAME arithmetic (evaluated in the same order, so the sum is
        float-identical). Reads only: `consume=False` spends nothing."""
        eff = r.get_combat_effectiveness()
        atk_mult = r.get_attack_modifier(1.0, consume=False)
        return self.COMMITTED_ALPHA * r.strength * eff * atk_mult * scale

    def _half_weight_clause(self, lead, ally) -> str:
        """IQ-5 R8: the muster row's `0 < scale < 1` arm, branched on CAUSE.

        One sentence used to cover seven states — "he and {lead} are at
        odds; expect about half his weight" — including friendly and devoted
        pairs whose only trouble was the ally's broken faith in the Emperor,
        and 0.25 printed as "half". Now:

        - relationship only: the old string, verbatim;
        - trust only: his faith is spent (the trust NUMBER — never the word
          "Broken": the card's label says "Strained" from 21 to 29 while
          the halving applies below 30), and the fraction is of the weight
          he would OTHERWISE bring — i.e. the trust factor itself, so a
          +1 friend reads "half" of his (larger) weight, which is true,
          rather than "about 62%" of it, which is not;
        - both: at odds AND faith spent, the true total fraction.

        `will_join` is untouched — it feeds the odds band."""
        old = (f"— but he and {lead.name} are at odds; expect "
               f"about half his weight")
        if not self.TRUST_NAMES_ITS_PRICE:
            return old
        bd = self._pair_contribution_breakdown(lead, ally)
        if bd["trust_factor"] >= 1.0 or bd["trust"] is None:
            return old
        t = int(bd["trust"])
        if bd["relationship_scale"] >= 1.0:
            return (f"— but his faith in you is spent (trust {t}); expect "
                    f"{weight_phrase(bd['trust_factor'])} the weight he "
                    f"would otherwise bring")
        return (f"— but he and {lead.name} are at odds, and his faith in "
                f"you is spent (trust {t}); expect "
                f"{weight_phrase(bd['scale'])} his weight")

    def _faith_records(self, attacker, defender, atk_participants,
                       def_participants, late=()) -> list:
        """IQ-5 R9: every non-lead participant whose trust factor APPLIED,
        with what he committed and what he would have brought — read BEFORE
        resolve_battle, off the same `_committed_share` the resolver sums
        (strength, morale and modifiers are the resolve-time ones). Pure
        reads; empty when the lever is down or FA-D23 never fired."""
        records = []
        if not self.TRUST_NAMES_ITS_PRICE:
            return records
        for lead, parts, side in ((attacker, atk_participants, "attacker"),
                                  (defender, def_participants, "defender")):
            for p in parts:
                if p is lead or p.name == lead.name:
                    continue
                if getattr(p, "strength", 0) <= 0:
                    continue
                bd = self._pair_contribution_breakdown(lead, p)
                if bd["scale"] <= 0.0 or bd["trust_factor"] >= 1.0:
                    continue
                # §15.5.7: a faithless man who also came up at the last hour —
                # both figures carry the hour, so the note prices trust alone.
                _hour = (float(self.LAST_HOUR_CONTRIBUTION)
                         if late and p.name in late else 1.0)
                records.append({
                    "marshal": p,
                    "side": side,
                    "trust": bd["trust"],
                    "trust_factor": float(bd["trust_factor"]),
                    "committed": int(self._committed_share(lead, p, bd["scale"] * _hour)),
                    "full": int(self._committed_share(
                        lead, p, bd["relationship_scale"] * _hour)),
                })
        return records

    @staticmethod
    def _faith_visible(world, attacker, defender, record) -> Optional[str]:
        """Whose copy a faith record gets: "player" for the player's own
        marshal, "enemy" for a foreign one ONLY when the player fought (the
        diorama's fog contract — the battle is the intel), else None."""
        player_nation = getattr(world, "player_nation", "France")
        p = record["marshal"]
        if getattr(p, "nation", None) == player_nation:
            return "player"
        if (getattr(attacker, "nation", None) == player_nation
                or getattr(defender, "nation", None) == player_nation):
            return "enemy"
        return None

    def _doctrine_lines(self, world, marshal, enemy_marshal,
                        attacker_reinforcements, defender_reinforcements) -> list:
        """SR-7d DC-3b: the battle report's doctrine lines — a doctrine-decided
        arrival or no-show on either side (the enemy's only where the player
        can SEE the man, the report's own fog), and the Berthier line when the
        player's lead was joined by corps from two or more provinces."""
        from backend.game_logic.doctrines import arrival_copy
        player = getattr(world, "player_nation", None)
        visible = set()
        if hasattr(world, "get_visible_enemies") and player:
            visible = {m.name for m in world.get_visible_enemies(player)}
        lines = []
        for lead, rows in ((marshal, attacker_reinforcements or []),
                           (enemy_marshal, defender_reinforcements or [])):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                who = world.marshals.get(row.get("marshal"))
                if who is not None and who.nation != player and who.name not in visible:
                    continue
                line = arrival_copy(row, getattr(lead, "name", ""))
                if line:
                    lines.append(line)
        for lead, rows in ((marshal, attacker_reinforcements or []),
                           (enemy_marshal, defender_reinforcements or [])):
            if getattr(lead, "nation", None) != player:
                continue
            origins = {row.get("origin") for row in rows
                       if isinstance(row, dict) and row.get("arrived") and row.get("origin")}
            if len(origins) >= 2:
                lines.append("Berthier: the corps marched apart and arrived together.")
        return lines

    def _compose_trust_note(self, world, attacker, defender, records) -> str:
        """IQ-5 R9 — `battle_report["trust_note"]`, display-only (GR6).

        FA-D23 halves a Broken marshal's weight on BOTH sides of the field
        and no surface after any battle named it: the massed line printed
        "+ 11,700 committed (Davout)" where 23,400 had been, identical to a
        relationship halving, and a co-located man printed nothing at all.
        One sentence per man. The player's own marshal gets his trust
        NUMBER and both figures; an enemy's disaffection reads without a
        number (the ruling's own promise: the player can read it off the
        same rule). Not a `reinforcement_messages` line (both clients
        colour those by the word "arrived") and not an observation rung
        (the rotation would move unrelated battles)."""
        lines = []
        for rec in records:
            who = self._faith_visible(world, attacker, defender, rec)
            if who is None:
                continue
            p = rec["marshal"]
            name = humanize_entity_name(p.name)
            if who == "player":
                lines.append(
                    f"{name}'s faith in you is spent (trust {int(rec['trust'])})"
                    f" — he committed {int(rec['committed']):,} to the fight "
                    f"where he would have brought {int(rec['full']):,}.")
            else:
                # IQ-5 review (A): relative, like the player's note — the
                # absolute "half his weight never reached the field" was
                # false for every non-neutral pair (Kutuzov–Buxhowden, Rival:
                # three-quarters never reached). The court takes its article
                # ("fought for the Ottoman Empire", never "for Ottoman
                # Empire"); a plain-named court is unchanged.
                from backend.display_names import with_definite_article
                court = with_definite_article(formed_display_name(world, p.nation))
                lines.append(
                    f"{name} fought for {court} without conviction — "
                    f"{_faith_share_clause(rec['trust_factor'])}.")
        return " ".join(lines)

    def _faith_captions(self, world, attacker, defender, records) -> dict:
        """IQ-5 R11: the diorama's optional `faith` caption per contingent
        name (rendered like `grudge`). The contingent's `committed` figure is
        left alone — `total_engaged` and the significance predicates read
        its neighbours.

        IQ-5 review (A): both arms read `_faith_share_clause` — relative to
        what he would otherwise have brought, so the caption agrees with the
        muster row and the massed line on a Rival or Friendly pair. Short,
        too: the diorama draws it on one line (review B)."""
        captions = {}
        for rec in records:
            who = self._faith_visible(world, attacker, defender, rec)
            if who is None:
                continue
            tf = float(rec["trust_factor"])
            if who == "player":
                captions[rec["marshal"].name] = (
                    f"Faith spent (trust {int(rec['trust'])}): "
                    f"{_faith_share_clause(tf)}.")
            else:
                captions[rec["marshal"].name] = (
                    f"Without conviction: {_faith_share_clause(tf)}.")
        return captions

    def _reinf_name(self, name) -> str:
        """IQ-5 review (C): the ONE display function for every marshal name
        interpolated into `reinforcement_messages` — the arrival line, every
        no-show reason, the massed parentheses, the "was reinforced" /
        "fought with" leads and the ally-loss leads, on both sides.

        With BOTH_SIDES_NAME_THEIR_SCOPE up it humanises the roster key
        ("ArchdukeJohn" -> "Archduke John"; a one-word name is unchanged);
        down, it is the identity, so the block is 720597da's byte for byte.
        Display only: the raw lists that key the distribution lookups and
        the dedupes are never passed through it."""
        if not self.BOTH_SIDES_NAME_THEIR_SCOPE:
            return name
        return humanize_entity_name(name)

    def _committed_bodies(self, lead, participants, late=()) -> int:
        """FA-D29 (slice 17, Phase 2): the men actually ENGAGED on a side —
        the lead's whole corps plus each reinforcer's committed share
        (COMMITTED_ALPHA × strength × the same relationship/personality scale
        `_committed_reinforcement_strength` applies), i.e. the QUANTITY half
        of that term without the quality multipliers (effectiveness, the
        attack modifier). The resolver's casualty pool and morale rate read
        this, so a corps that commits six-tenths of itself bleeds six-tenths
        of itself — and a hostile reinforcer who commits nothing bleeds
        nothing. A lead alone returns his own strength (pre-FA-D29 pool)."""
        total = float(getattr(lead, "strength", 0) or 0)
        for r in participants:
            if r is lead or r.name == lead.name:
                continue
            if getattr(r, "strength", 0) <= 0:
                continue
            scale = self._weight_scale(lead, r, late)
            if scale <= 0.0:
                continue
            total += self.COMMITTED_ALPHA * float(r.strength) * scale
        return int(total)

    def _committed_reinforcement_strength(self, lead, participants, world,
                                          expected_at=None, late=()) -> float:
        """CO-1/CO-1b: additive committed strength a lead's reinforcers bring
        to the clash (everyone in `participants` except the lead).

        Each reinforcer's contribution (spec §0.3 G-1b):

            α · r.strength · r.get_combat_effectiveness()
              · r.get_attack_modifier(1.0, consume=False) · rel_factor

        where get_attack_modifier is READ (consume=False — no one-time bonus is
        spent; GR1 single source, never recomputed here) and rel_factor is the
        MC-3 relationship scale toward the lead (_RELATIONSHIP_SCALING: ×0.0
        hostile … ×1.5 devoted), matching the live-grievance withholding the
        coordination path uses (_calculate_per_ally_coordination): an aggressive
        grievance is a hard 0.0, a non-aggressive one reads the worse direction.

        An aggressive/high-shock reinforcer pushes harder than a cautious one of
        equal size; a marshal who resents the lead contributes ≈0. Returns a
        float (0.0 when the lead fights alone).

        ══════════════════════════════════════════════════════════════════
        PT-A2 — `expected_at`: THE PREVIEW COUNTS ARRIVALS, NOT ELIGIBILITY.

        Called with `expected_at=None` (the RESOLVER) this sums a list of
        marshals who have already arrived and relocated — every one of them
        is a certainty, and weighting them would be wrong.

        Called with `expected_at=<battle region>` (the three PREVIEW
        surfaces) it sums a list of marshals who merely COULD come:
        `_muster_reason` is a pure eligibility ladder — broken, fortified,
        literal, hostile, grievance — with no arrival term anywhere in it,
        while arrival is a separate roll in the resolver. So the preview
        was pricing a die at its maximum. Measured live: `39,240 if all
        march` against 31,680 real, a 24% over-promise, and it is what
        defeated CA9 row 2 — the cautious-marshal gate reads the band this
        number produces and never armed once in 19 turns.

        Each contribution is scaled by the probability of the roll the
        resolver will actually make.
        ══════════════════════════════════════════════════════════════════
        """
        total = 0.0
        for r in participants:
            if r is lead or r.name == lead.name:
                continue
            if getattr(r, "strength", 0) <= 0:
                continue

            # §15.5.7: the resolver names who came up at the last hour
            # (`late`); the forecast weighs that roll in `expected_at`'s term.
            scale = self._weight_scale(lead, r, late)

            if scale <= 0.0:
                continue

            if expected_at is not None:
                scale *= self._expected_arrival_weight(lead, r, world,
                                                       expected_at)
                if scale <= 0.0:
                    continue

            total += self._committed_share(lead, r, scale)

        return total

    def _calculate_per_ally_coordination(self, marshal, allies) -> tuple:
        """
        Calculate per-ally relationship-scaled coordination bonus.

        Each eligible ally contributes:
        - Attack: +3% × relationship_scaling (0.0 to 1.5)
        - Defense: +5% × relationship_scaling (0.0 to 1.5)

        Fortification rule:
        - Fortified non-artillery: defense coordination ONLY (no attack contribution)
        - Fortified artillery: BOTH attack and defense

        Returns:
            (total_atk, total_def) as floats (e.g. 0.03 = 3%)
        """
        total_atk = 0.0
        total_def = 0.0

        for ally in allies:
            rel = marshal.get_relationship(ally.name)
            scale = self._RELATIONSHIP_SCALING.get(rel, 1.0)

            # Jealousy v3.2 (spec §0.2 item 3): while either marshal of the
            # pair is jealous of the other, the pair's coordination reads
            # through the WORSE direction (the jealous one withholds his
            # commitment) — and an AGGRESSIVE grievance is a hard 0.0
            # ("refuses to cooperate", spec §3). Authored MC-3 values are
            # symmetric, so nothing changes outside a live grievance.
            marshal_jealous = getattr(marshal, 'jealous_of', None) == ally.name
            ally_jealous = getattr(ally, 'jealous_of', None) == marshal.name
            if marshal_jealous or ally_jealous:
                jealous_one = marshal if marshal_jealous else ally
                if jealous_one.personality == "aggressive":
                    scale = 0.0
                else:
                    pair_rel = min(marshal.get_relationship(ally.name),
                                   ally.get_relationship(marshal.name))
                    scale = self._RELATIONSHIP_SCALING.get(pair_rel, 1.0)

            is_fortified_non_artillery = (
                getattr(ally, 'fortified', False)
                and not getattr(ally, 'artillery', False)
            )
            # Attack coordination: skip fortified non-artillery
            if not is_fortified_non_artillery:
                total_atk += Marshal.COORDINATION_ALLY_ATTACK * scale

            # Defense coordination: all eligible allies contribute
            total_def += Marshal.COORDINATION_ALLY_DEFENSE * scale

        return (total_atk, total_def)

    def _count_adjacent_allies(self, region_name, nation, world, exclude_names=None):
        """Count eligible same-nation marshals in regions adjacent to the battle region.

        Adjacent support is ATTACK-ONLY (A-M2). +2% per adjacent ally.
        Fortified and HOLD marshals count (physically present).
        NOT relationship-scaled (purely positional).

        Args:
            region_name: The battle region
            nation: The nation to filter for
            world: WorldState
            exclude_names: Set of marshal names to exclude (used by S61 reinforcement)

        Returns:
            tuple: (count of adjacent allies, list of adjacent ally names)
        """
        if exclude_names is None:
            exclude_names = set()

        region = world.get_region(region_name)
        if not region:
            return (0, [])

        adjacent_allies = []
        for m in world.marshals.values():
            if (m.nation == nation
                    and m.name not in exclude_names
                    and m.location in region.adjacent_regions
                    and m.location != region_name
                    and counts_as_a_corps(m)      # WS-R7: no next-door bonus from a remnant
                    and not getattr(m, 'broken', False)
                    and not getattr(m, 'retreated_this_turn', False)
                    and getattr(m, 'retreat_recovery', 0) == 0):
                adjacent_allies.append(m.name)

        return (len(adjacent_allies), adjacent_allies)

    def _calculate_coordination_context(self, primary, world: WorldState,
                                         reinforcement_results=None,
                                         exclude_from_adjacent=None,
                                         assume_present=None,
                                         assume_absent=None,
                                         field=None) -> dict:
        """
        Calculate coordination bonuses for primary marshal and same-nation allies.

        Session 57: Combined arms detection.
        Session 58: Per-ally relationship-scaled coordination bonuses.
        Session 59: Dedicated coordination bonus.
        Session 60: Adjacent support bonus (attack-only per A-M2).
        Session 61a: reinforcement_results parameter for A-C2 SUPPORT timing.

        Each eligible marshal gets their OWN coordination total based on their
        individual relationships (asymmetric — A→B may differ from B→A).

        Sets transient fields on each eligible marshal:
        - total_coordination_attack_bonus / total_coordination_defense_bonus (capped)
        - _display_combined_arms_atk / _display_combined_arms_def (for battle report)
        - _display_coordination_atk / _display_coordination_def (for battle report)
        - _display_adjacent_atk (for battle report, attack-only)

        Returns context dict for debugging/display.
        """
        region = primary.location
        nation = primary.nation
        # §6 row 16 (SF-CL-1-D1, ruled October 3, 2026 by the user; built at
        # Score Finish Step 7): the lead's context is read on the FIELD — the
        # battle province, where every corps that answers him stands once
        # the resolver has relocated it. Before this, an attack from next
        # door read the lead's OWN province: the arrivals at the field
        # counted for nothing, and corps beside him that never marched were
        # credited instead (Ney at Rhineland on Mack at Swabia: Davout,
        # Lannes, Murat and the Emperor all marched to Swabia and none
        # counted). On the field the lead stands among the arrivals: he is
        # counted present, and so — like every assumed-present corps below —
        # he is no ally of himself next door (kept out of the adjacent count,
        # which now reads the province the adjacent-support docstring always
        # named: the battle's). A field that IS the lead's province changes
        # nothing. Lever down: the lead's own province, as before.
        if (field and field != region
                and THE_COORDINATION_IS_READ_ON_THE_FIELD):
            region = field
            assume_present = list(assume_present or []) + [primary]

        # Count distinct unit types among eligible same-nation marshals in region
        # SF-CL-1: `assume_present` prices the muster's WILL JOIN set as if
        # they already stood here (the resolver relocates arrivals before it
        # calls this) and keeps them out of the adjacent count, exactly as
        # the resolver's `exclude_from_adjacent=arrived_names` does.
        # `assume_absent` is the mirror: the muster's joiners who stand in
        # the LEAD's region today but relocate into the battle province at
        # resolve (an attack from next door) leave his context behind.
        assumed = [m for m in (assume_present or []) if m.nation == nation]
        gone = set(assume_absent or [])
        if assumed:
            exclude_from_adjacent = (list(exclude_from_adjacent or [])
                                     + [m.name for m in assumed])
        type_count = self._count_unit_types(region, nation, world,
                                            assume_present=assumed or None,
                                            assume_absent=gone or None)
        combined_arms_atk, combined_arms_def = self._get_combined_arms_bonus(type_count)

        # Adjacent support (S60) — ATTACK ONLY per A-M2, calculated ONCE (shared value)
        adj_count, adj_names = self._count_adjacent_allies(
            region, nation, world, exclude_names=exclude_from_adjacent)
        adjacent_atk = adj_count * Marshal.COORDINATION_ADJACENT_ATTACK  # +2% per adjacent ally, no defense component

        # Find all eligible same-nation marshals in region
        eligible = [m for m in world.marshals.values()
                    if m.location == region and m.nation == nation
                    and m.name not in gone
                    and m.strength > 0
                    and not getattr(m, 'broken', False)
                    and not getattr(m, 'retreated_this_turn', False)
                    and getattr(m, 'retreat_recovery', 0) == 0]
        for extra in assumed:
            if (all(extra.name != e.name for e in eligible)
                    and extra.strength > 0
                    and not getattr(extra, 'broken', False)
                    and not getattr(extra, 'retreated_this_turn', False)
                    and getattr(extra, 'retreat_recovery', 0) == 0):
                eligible.append(extra)

        # NP-2 The Presence (NAPOLEON_SPEC §5.1): a sovereign among the
        # eligible set (himself included — he carries his own presence)
        # stamps every member. Both call sites compute both sides
        # independently, so an enemy-authored sovereign works identically
        # (GR5 by construction). The stamp inherits coordination's exact
        # behavior at every seam — incl. the enemy-phase auto-charge's
        # deliberate clear (that path fights without transients BY DESIGN,
        # pinned) and the field's registration in
        # COORDINATION_TRANSIENT_FIELDS for every clear path.
        #
        # ⚠ NP promise audit (Aug 15, 2026): the stamp is the aura's
        # STRENGTH, not a flag. §15.4 made
        # `authority.sovereign_aura_strength` the single source for the
        # aura and the fear alike, and moved the ordinary attack path's
        # stamp to `_get_casualty_participants` — but THIS producer kept
        # the old flat 1.0, and it is the last word on the two paths that
        # never reach the participant stamp: the GARRISON ASSAULT
        # (`_resolve_garrison_combat`) and the CAVALRY CHARGE. Measured at
        # `sovereign_aura_strength == 0.0` the Emperor still stormed a
        # capital at the full +10%: the myth that was supposed to die with
        # his defeats did not. The main attack path is unchanged — its
        # participant stamp overwrites this one unconditionally.
        _aura_strength = 0.0
        from backend.models.authority import sovereign_aura_strength
        for m in eligible:
            if getattr(m, 'is_sovereign', False):
                _aura_strength = sovereign_aura_strength(world, m.nation)
                break

        # Each marshal gets their OWN coordination based on their relationships
        for m in eligible:
            m.sovereign_presence = _aura_strength
            # WS-R7: a remnant still RECEIVES what the corps around him give,
            # and the Emperor's presence is a man's, not a strength — but a
            # remnant gives no ally's coordination to anyone (`counts_as_a_corps`).
            allies_for_m = [a for a in eligible if a.name != m.name and counts_as_a_corps(a)]
            coord_atk, coord_def = self._calculate_per_ally_coordination(m, allies_for_m)

            # Dedicated coordination bonus (S59): +5%/+5% flat if qualified
            dedicated_atk = 0.0
            dedicated_def = 0.0
            if allies_for_m and self._has_dedicated_support(m, allies_for_m, world, reinforcement_results):
                dedicated_atk = Marshal.COORDINATION_DEDICATED_ATTACK
                dedicated_def = Marshal.COORDINATION_DEDICATED_DEFENSE

            # Sum all coordination sources — adjacent is attack-only (A-M2)
            raw_atk = combined_arms_atk + coord_atk + dedicated_atk + adjacent_atk
            raw_def = combined_arms_def + coord_def + dedicated_def  # NO adjacent_def

            # Hard cap
            capped_atk = min(raw_atk, Marshal.COORDINATION_ATTACK_CAP)
            capped_def = min(raw_def, Marshal.COORDINATION_DEFENSE_CAP)

            m.total_coordination_attack_bonus = capped_atk
            m.total_coordination_defense_bonus = capped_def
            m._display_combined_arms_atk = combined_arms_atk
            m._display_combined_arms_def = combined_arms_def
            m._display_coordination_atk = coord_atk
            m._display_coordination_def = coord_def
            m._display_dedicated_atk = dedicated_atk
            m._display_dedicated_def = dedicated_def
            m._display_adjacent_atk = adjacent_atk

        return {
            "type_count": type_count,
            "combined_arms_atk": combined_arms_atk,
            "combined_arms_def": combined_arms_def,
            "adjacent_count": adj_count,
            "adjacent_names": adj_names,
            "adjacent_atk": adjacent_atk,
            "capped_atk": min(combined_arms_atk, Marshal.COORDINATION_ATTACK_CAP) if not eligible else getattr(primary, 'total_coordination_attack_bonus', 0.0),
            "capped_def": min(combined_arms_def, Marshal.COORDINATION_DEFENSE_CAP) if not eligible else getattr(primary, 'total_coordination_defense_bonus', 0.0),
            "eligible_marshals": [m.name for m in eligible],
        }

    def _has_dedicated_support(self, marshal, same_region_allies, world,
                               reinforcement_results=None) -> bool:
        """Check if marshal qualifies for +5%/+5% dedicated coordination bonus.

        Path A: Co-location with any ally for 2+ consecutive turns (both player and AI).
        Path B: An ally has an active SUPPORT order targeting this marshal (immediate, one-directional per A-D3).
        Path B2: An ally arrived via SUPPORT this battle (A-C2 safety net — order not yet cleared).
        """
        # Path A: Co-location duration (2+ turns with any ally here)
        for ally in same_region_allies:
            start_turn = marshal.co_location_turns.get(ally.name)
            if start_turn is not None and world.current_turn - start_turn >= 2:
                return True

        # Path B: Active SUPPORT order from an ally targeting THIS marshal (A-D3: one-directional)
        for ally in same_region_allies:
            order = getattr(ally, 'strategic_order', None)
            if (order
                    and order.command_type == "SUPPORT"
                    and order.target == marshal.name):
                return True

        # Path B2: Arrived via SUPPORT this battle (A-C2 safety net)
        if reinforcement_results:
            ally_names = {a.name for a in same_region_allies}
            for result in reinforcement_results:
                if (result.get("arrived_via_support")
                        and result["marshal"] in ally_names):
                    return True

        return False

    # ════════════════════════════════════════════════════════════════════════════════
    # REINFORCEMENT SYSTEM (Phase 7, Session 61a)
    # Adjacent marshals physically relocate to the battle region before combat.
    # ════════════════════════════════════════════════════════════════════════════════

    def _is_reinforcement_eligible(self, marshal, primary, battle_region, nation, world,
                                   written_join: bool = False):
        """Check all 11 eligibility rules for adjacent reinforcement.

        A marshal can reinforce if ALL conditions are met.
        Rules are from MULTI_MARSHAL_SPEC §7 + amendments.

        Row IC, Session 2 (IC-9): `written_join` — he carries the exact order
        "if <primary> is attacked next to him, join his battle" and it is live
        (`if_thens.join_line`). The two rules that keep a man on his post
        (Rule 7 fortified, Rule 8 on HOLD) do not hold him then: the Emperor
        wrote that he should go, and a hold is where such a line is written.
        """
        region = world.get_region(battle_region)
        if not region:
            return False

        # Not the primary combatant
        if marshal.name == primary.name:
            return False
        # Rule 1: Same nation
        if marshal.nation != nation:
            return False
        # Rule 1b (VS-4, VASSAL_DEEPENING_SPEC §5): an assimilated ex-vassal
        # contingent whose homeland wavers (loyalty < 60) is withheld from
        # AUTO-reinforcement — loyalty has military teeth. Mirrors the A-D4
        # hostile pattern: an explicit SUPPORT order for the primary (a
        # direct player order) still brings him — refusal is about the
        # call-to-arms, never command defiance.
        origin = getattr(marshal, 'original_nation', None)
        if origin:
            vassals = getattr(world, 'vassals', {})
            if origin in vassals and vassals[origin].get("lord") == nation:
                from backend.game_logic.vassal import vassal_military_contribution
                if vassal_military_contribution(world, origin) != "loyal":
                    # Post-build review C4: "the written word" is EITHER an
                    # explicit SUPPORT for the primary OR a PURSUE whose
                    # quarry stands in the battle region — byte-mirroring
                    # the Grouchy-rule predicate the muster preview uses,
                    # so shown always equals applied (refusal is about the
                    # call-to-arms, never command defiance).
                    order = getattr(marshal, 'strategic_order', None)
                    has_written_word = False
                    if order is not None:
                        if (order.command_type == "SUPPORT"
                                and order.target == primary.name):
                            has_written_word = True
                        elif order.command_type == "PURSUE":
                            pursue_target = world.marshals.get(order.target)
                            if (pursue_target is not None
                                    and pursue_target.location == battle_region):
                                has_written_word = True
                    if not has_written_word:
                        return False
        # Rule 2: Adjacent region (not same region, not distant)
        if marshal.location not in region.adjacent_regions:
            return False
        # Rule 2b (DEF-5 naval §4.1): a reinforcing corps cannot cross a
        # sea link a hostile fleet covers — the RN interdicts the muster.
        if getattr(world, "fleets", None):
            from backend.game_logic.naval import crossing_allowed
            if not crossing_allowed(world, marshal.nation,
                                    marshal.location, region.name):
                return False
        # Rule 3: strength > 0 — WS-R7: a corps that counts (a remnant of a
        # few hundred men does not march to the guns, nor answers for failing to)
        if not counts_as_a_corps(marshal):
            return False
        # Rule 4: NOT broken
        if getattr(marshal, 'broken', False):
            return False
        # Rule 5: NOT retreated_this_turn
        if getattr(marshal, 'retreated_this_turn', False):
            return False
        # Rule 6: retreat_recovery == 0
        if getattr(marshal, 'retreat_recovery', 0) != 0:
            return False
        # Rule 7: NOT fortified
        if getattr(marshal, 'fortified', False) and not written_join:
            return False
        # Rule 8: NOT on HOLD (SFR-D5: any man on his hold's post)
        if holds_a_post(marshal) and not written_join:
            return False
        # Rule 9: NOT engaged (no enemy in their region)
        marshal_region_enemies = [
            m for m in world.marshals.values()
            if m.location == marshal.location
            and m.nation != nation
            and m.strength > 0
            and world.is_at_war(nation, m.nation)
        ]
        if marshal_region_enemies:
            return False
        # Rule 10: NOT drilling
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return False
        # Rule 11: NOT already reinforced this turn
        if getattr(marshal, 'reinforced_this_turn', False):
            return False
        # Rule 12: NOT moved_this_turn — the GUNS' rule (AAR10-X1, decided
        # Sept 26 2026): a battery that limbered and marched this turn cannot
        # unlimber to join a battle (A-D2); `moved_this_turn` is set for guns
        # (and a pursuer halted by a last stand) — a foot or horse corps that
        # marched may still answer the guns.
        if getattr(marshal, 'moved_this_turn', False):
            return False
        # Rule 15: NOT in square formation (can't march while formed square)
        if getattr(marshal, 'square_formation', False):
            return False
        # Rule 13: Hostile without SUPPORT cannot auto-reinforce (A-D4)
        # Hostile auto-reinforcement is net-negative: converts +2% adjacent to 0% coordination
        rel = marshal.get_relationship(primary.name)
        if rel == -2:  # Hostile
            order = getattr(marshal, 'strategic_order', None)
            has_support_for_primary = (
                order is not None
                and order.command_type == "SUPPORT"
                and order.target == primary.name
            )
            if not has_support_for_primary:
                return False

        return True

    # ════════════════════════════════════════════════════════════════════
    # W6-4 MUSTER PREVIEW (EXP-C1 + E-CA-4)
    # ════════════════════════════════════════════════════════════════════

    def _muster_reason(self, candidate, primary, battle_region, nation, world):
        """W6-4: derive (will_join, reason_code) for a nearby friendly.

        Mirrors _is_reinforcement_eligible + the Grouchy Rule as a REASON
        ladder — display only, the mechanics stay in their own functions.
        """
        # ══════════════════════════════════════════════════════════════
        # A5 (CA9 row 3): the co-located hole, and it was the worst one.
        #
        # This arm returned True/"shares_the_field" BEFORE any hostility
        # check, and `_build_muster_preview` then stamped
        # `shared_casualty_note` — "his men will absorb part of any losses"
        # — while `_get_casualty_participants` DROPS a derived-hostile
        # marshal without a SUPPORT order outright. So the screen the
        # player reads before committing promised help from a man standing
        # right there who would neither fight nor bleed.
        #
        # The same exclusion is applied here, with the SAME SUPPORT
        # exemption `_get_casualty_participants` uses, so the two cannot
        # disagree. Band-safe by construction: a derived-hostile ally
        # scales to ×0.0 in `_pair_contribution_scale`, so he contributed
        # nothing to `committed_attacker` before this change either —
        # `TestBandInvariance` proves it rather than asserting it.
        # ══════════════════════════════════════════════════════════════
        if candidate.location == battle_region:
            if candidate.get_relationship(primary.name) == -2:
                _order = getattr(candidate, 'strategic_order', None)
                _has_support = (
                    _order is not None
                    and getattr(_order, 'command_type', None) == "SUPPORT"
                    and getattr(_order, 'target', None) == primary.name
                )
                if not _has_support:
                    return False, "shares_the_field_apart"
            # SRX-10: the resolver's own exclusions (`_get_casualty_
            # participants`) — a corps broken, retreated this turn or still
            # recovering stands on the field and does not fight.
            if (
                    getattr(candidate, 'broken', False)
                    or getattr(candidate, 'retreated_this_turn', False)
                    or getattr(candidate, 'retreat_recovery', 0) > 0):
                return False, "broken_recovering"
            return True, "shares_the_field"
        # NV-9 (shown = applied): reinforcement Rule 2b refuses a corps
        # across a covered sea link, but this ladder had no naval arm —
        # so the muster preview listed a corps as ANSWERING THE GUNS that
        # the crossing gate then silently withheld. Newly common because
        # NV-5's expedition puts armies on the far side of water: a corps
        # landed at Normandy fights while London's garrison is "coming".
        # Sited above every will-join arm, including has_support_order,
        # because a SUPPORT order does not override Rule 2b either.
        if getattr(world, "fleets", None):
            from backend.game_logic.naval import crossing_allowed
            if not crossing_allowed(world, nation, candidate.location,
                                    battle_region):
                return False, "sea_barred"
        if getattr(candidate, 'broken', False) \
                or getattr(candidate, 'retreat_recovery', 0) != 0 \
                or getattr(candidate, 'retreated_this_turn', False):
            return False, "broken_recovering"
        # Row IC, Session 3 (R-FRIENDS — shown = applied with
        # `_is_reinforcement_eligible`): a man ON HIS OWN is not kept at his
        # post by his works or his hold.
        from backend.game_logic import own_order as _own_guns
        _answers = _own_guns.answers_the_guns(candidate)
        if getattr(candidate, 'fortified', False) and not _answers:
            return False, "fortified_static"
        if holds_a_post(candidate) and not _answers:
            return False, "holding_position"
        if getattr(candidate, 'drilling', False) \
                or getattr(candidate, 'drilling_locked', False):
            return False, "drilling"
        if getattr(candidate, 'square_formation', False):
            return False, "square_formation"
        # CA9-F13 (review round): the relocation guard will turn him back
        # at the frontier, so promising a march here — and pricing him
        # into `committed_attacker` — is the preview lying about the very
        # thing it exists to show. Same predicate as the guard.
        _frontier = self._pursuit_capture_guard(candidate, battle_region, world)
        if _frontier is not None and _frontier["arm"] == "neutral":
            return False, "neutral_soil"
        # AAR10-X1 (Chunk 4 reserve, Sept 26 2026) — DECIDED: Rule 12 is
        # the GUNS' rule. `moved_this_turn` is set when a battery limbers and
        # marches (and on a pursuer halted by a last stand); a foot or horse
        # corps that marched a day may still answer the guns — the
        # reinforcement is itself a same-day march to an adjacent field,
        # priced by its arrival roll. A gun that limbered this turn cannot
        # unlimber in time, and now says so in its own words.
        if getattr(candidate, 'reinforced_this_turn', False):
            return False, "cooldown_spent"
        if getattr(candidate, 'moved_this_turn', False):
            return False, ("guns_limbered"
                           if getattr(candidate, 'artillery', False) else "cooldown_spent")
        # Engaged: enemies stand in the candidate's own region.
        engaged = any(
            m.location == candidate.location and m.nation != nation
            and m.strength > 0 and world.is_at_war(nation, m.nation)
            for m in world.marshals.values()
        )
        if engaged:
            return False, "engaged"
        # Relevant standing order (SUPPORT for the primary / PURSUE into
        # the battle region) authorizes anyone — including a literal.
        order = getattr(candidate, 'strategic_order', None)
        has_relevant_order = False
        if order is not None:
            if order.command_type == "SUPPORT" and order.target == primary.name:
                has_relevant_order = True
            elif order.command_type == "PURSUE":
                pursue_target = world.marshals.get(order.target)
                if pursue_target and pursue_target.location == battle_region:
                    has_relevant_order = True
        if has_relevant_order:
            return True, "has_support_order"
        # VS-4 (paired with reinforcement Rule 1b — shown = applied): an
        # assimilated ex-vassal contingent whose homeland wavers will not
        # answer the muster without the written word.
        origin = getattr(candidate, 'original_nation', None)
        if origin:
            vassals = getattr(world, 'vassals', {})
            if origin in vassals and vassals[origin].get("lord") == nation:
                from backend.game_logic.vassal import vassal_military_contribution
                if vassal_military_contribution(world, origin) != "loyal":
                    return False, "vassal_wavering"
        # The Grouchy Rule: a literal marshal without the written word
        # does not march to the sound of the guns.
        if getattr(candidate, 'personality', '') == "literal":
            return False, "literal_awaits_orders"
        # Hostile without SUPPORT refuses (A-D4).
        if candidate.get_relationship(primary.name) == -2:
            return False, "hostile_refuses"
        # MC-1 honest muster arms (W6-4 — the preview must never lie):
        # Roland's +15 makes his arrival near-certain; Eyes on a Crown's -15
        # means Bernadotte usually does NOT come without the written word.
        # Review fix: the hard "WILL NOT" holds only while his relationship
        # with the primary is <= 0 (at +1 friendship the arrival roll turns
        # genuinely winnable, so he falls through to the hedged generic arm
        # — mirrors how the ladder already consults hostility above).
        _ability_name = (candidate.ability.get("name", "")
                         if hasattr(candidate, 'ability') else "")
        if _ability_name == "Roland of the Army":
            return True, "roland_marches"
        if (_ability_name == "Eyes on a Crown"
                and candidate.get_relationship(primary.name) <= 0):
            return False, "eyes_on_a_crown"
        if getattr(candidate, 'personality', '') == "aggressive":
            return True, "aggressive_marches"
        return True, "answers_the_guns"

    def _posture_note(self, marshal, enemy_marshal, world,
                      band_hurts: bool = True) -> str:
        """SR-4a (AAR-32): the standing modifiers the muster band weighs,
        named when they HURT the attack — the attacker's own posture (its
        stance named when it is the defensive one), the ground (public), and
        the defender's stack only where we see him at FULL. Every figure is
        the single source's own (`get_attack_modifier` /
        `get_defense_modifier`, consume=False). '' when nothing hurts."""
        from backend.display_names import humanize_entity_name
        from backend.models.intel import FULL
        from backend.models.marshal import Stance
        from backend.models.region import TERRAIN_DEFENSE_BONUS
        parts = []
        name = humanize_entity_name(marshal.name)
        lead_a = max(1, int(getattr(marshal, "strength", 0) or 0))
        lead_d = max(1, int(getattr(enemy_marshal, "strength", 0) or 0))
        # The stance is named whenever it costs him — his character may make
        # up the difference, but the stance itself still bleeds the attack
        # (the AAR's Massena, left DEFENSIVE, read "even" in silence). Iron
        # Resolve's release cancels the fortify-mandated penalty (CO-7).
        if (marshal.stance == Stance.DEFENSIVE
                and not int(getattr(marshal, "iron_resolve_stacks", 0) or 0)):
            cost = int(round((1.0 - Marshal.STANCE_ATTACK_FACTOR["defensive"]) * 100))
            parts.append(f"{name} attacks from a defensive stance (−{cost}%)")
        region = world.get_region(enemy_marshal.location)
        # GRD-34 (row OC, the review's sibling): the lead's own modifier on the
        # field's ground — what the resolver applies (shown = applied).
        attack_mod = float(marshal.get_attack_modifier(
            lead_a / lead_d, consume=False, terrain=getattr(region, "terrain", None)))
        if attack_mod < 0.995:
            parts.append(f"all told, {name}'s own modifiers weigh "
                         f"{int(round((1.0 - attack_mod) * 100))}% against the attack")
        terrain = (TERRAIN_DEFENSE_BONUS.get(getattr(region, "terrain", None), 0.0)
                   if region is not None else 0.0)
        if terrain > 0:
            ground = str(region.terrain).replace("_", " ")
            parts.append(f"the ground favors the defender (+{int(round(terrain * 100))}%, {ground})")
        if world.get_region_intel(enemy_marshal.location).visibility == FULL:
            defense_mod = float(enemy_marshal.get_defense_modifier(
                lead_d < lead_a, consume=False))
            if defense_mod > 1.005:
                parts.append(f"{humanize_entity_name(enemy_marshal.name)} stands "
                             f"+{int(round((defense_mod - 1.0) * 100))}% on the defense "
                             f"(his stance, his character and his works)")
        if not parts:
            return ""
        # DDB-36 (Pre-Deploy S13b part 2): the header claims the band reads
        # WORSE than the men only when it does — beside a favourable band it
        # read as a contradiction (conquest #3).
        # Row FUN, FUN-5 (FUN5-41): in plain words — "the band" and "standing
        # modifiers" were the odds engine's words, not a reader's.
        lead = ("The odds read worse than the numbers, because: " if band_hurts
                else "Already counted in these odds: ")
        return lead + "; ".join(parts) + "."

    def muster_odds(self, marshal, enemy_marshal, world) -> dict:
        """VP-R1 (c): the odds band `_build_muster_preview` would print for
        this attack, without building the preview — the same ladder
        (`_muster_reason`), the same two committed terms (ours arrival-
        weighted, theirs through `_defender_muster`) and the same band
        function, so a gate that reads it cannot disagree with the screen.
        Returns {"band", "ratio", "committed_attacker", "committed_defender",
        "joining"}; drift against the preview is pinned."""
        # SFR-D6: the man who will stand in the battle, as the preview reads.
        enemy_marshal = answering_defender(world, enemy_marshal)
        battle_region = enemy_marshal.location
        nation = marshal.nation
        region = world.get_region(battle_region)
        adjacent = set(region.adjacent_regions) if region else set()
        joining = []
        for m in world.marshals.values():
            if m.nation != nation or m.name == marshal.name or m.strength <= 0:
                continue
            if m.location != battle_region and m.location not in adjacent:
                continue
            will_join, _code = self._muster_reason(
                m, marshal, battle_region, nation, world)
            if will_join:
                joining.append(m)
        # §6 row 16 (Score Finish Step 7): the preview prints its band under
        # the coordination context the resolver will stamp
        # (`_priced_coordination`, SF-CL-1) — read on the FIELD now — so the
        # gate's reading follows it there. Read outside that context, the
        # gate weighed whatever transient stamps the last battle left and
        # parted from the screen (measured on the boot board: Murat on Mack,
        # 'even' here against 'favorable' on the preview — and with the field
        # read down too, a 25,000-man John read 'even' here while 20,000 and
        # 30,000 read 'unfavorable', the preview 'unfavorable' on all three).
        # Lever `THE_GATE_READS_THE_PREVIEWS_CONTEXT` down: as before.
        # S14E-D11 / S14E-X68: and the same EXACT mean the screen prints -
        # the player's lead only (`_muster_outcome_set` is None for the AI's,
        # whose reads stay the one-stamp mean, byte for byte).
        # S14E-D12 / S14E-X76 / S14E-X77 (S14f p3): and the DEFENDER's term
        # on the same exact footing, the band read from the exact ratio -
        # all of it in `_muster_band`, the one pricing the screen reads too.
        terms = self._muster_band(
            marshal, enemy_marshal, world, {"world": world}, joining,
            battle_region, priced=THE_GATE_READS_THE_PREVIEWS_CONTEXT)
        return {"band": terms["band"], "ratio": float(terms["ratio"]),
                "committed_attacker": float(terms["committed_attacker"]),
                "committed_defender": float(terms["committed_defender"]),
                "joining": [m.name for m in joining]}

    def _defender_muster(self, enemy_marshal, world, marchers_only: bool = False,
                         term: bool = True):
        """CA9-F1: the DEFENDER's muster, read off the same ladder as ours.

        Returns ``(joining_marshals, committed_strength)``.

        S14E-D12 / S14E-X76 (S14f p3): the committed term is the EXACT
        per-outcome expectation (`_defender_outcome_set` /
        `_defender_mean_exact`, the defender's twin of the attacker's
        D11 mean) wherever the set exists - each arrival outcome priced under
        its own coordination - else the one-stamp mean below, byte for byte.
        `marchers_only` leaves the corps already ON the field out of the
        term (the AI's price: they are in the field sum the caller adds);
        `term=False` returns the roster alone, for the readers that need
        only who would answer (no enumeration).

        CO-2 landed only the attacker's half of the committed term, so the
        preview committed OUR muster and modelled THEIRS as a single man —
        and the resulting error always pointed at "favorable", which is the
        direction that makes the player commit. The resolver has taken both
        terms since CO-1 and its call site says so in a comment
        ("Symmetric for a reinforced defender (GR5)").

        Same predicate (`_muster_reason`), same summer
        (`_committed_reinforcement_strength`), same adjacency rule — the
        function, not a copy of it. `_muster_reason` is already
        nation-parameterised, so it reads the enemy's board unchanged.
        """
        battle_region = getattr(enemy_marshal, "location", None)
        region = world.get_region(battle_region) if battle_region else None
        adjacent = set(region.adjacent_regions) if region else set()
        nation = enemy_marshal.nation
        joining = []
        for m in world.marshals.values():
            if (m.nation != nation or m.name == enemy_marshal.name
                    or m.strength <= 0):
                continue
            if m.location != battle_region and m.location not in adjacent:
                continue
            will_join, _code = self._muster_reason(
                m, enemy_marshal, battle_region, nation, world)
            if will_join:
                joining.append(m)
        if not joining:
            return [], 0.0
        if not term:
            return joining, 0.0
        # S14E-D12 / S14E-X76: the exact mean where the outcome set exists.
        exact = self._defender_mean_exact(self._defender_outcome_set(
            enemy_marshal, joining, world, battle_region,
            marchers_only=marchers_only))
        if exact is not None:
            return joining, exact
        counted = ([m for m in joining if m.location != battle_region]
                   if marchers_only else joining)
        # PT-A2: the defender's muster is a forecast too — same weight, same
        # reason. Leaving this side unweighted would re-open exactly the
        # asymmetry CA9-F1 landed to close.
        return joining, self._committed_reinforcement_strength(
            enemy_marshal, counted, world, expected_at=battle_region)

    def _cannot_arrive(self, lead, m, world, battle_region) -> bool:
        """S14E-12: True for a corps that stands OFF the field and whose
        arrival roll can never clear its bar - `_expected_arrival_weight` is
        exactly 0.0, the same number that prices him into the committed term
        (and states his odds on his row). A corps on the field makes no roll
        and is never "unable to arrive".

        Read off the arrival PROBABILITY itself, not the muster's weight: a
        gun priced at 0.0 only because `AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL`
        is down still rolls the die, and the ceiling has always counted him
        (SF7-X2's pin: "the ceiling never read the weight")."""
        if getattr(m, "location", None) == battle_region:
            return False
        return self._arrival_probability(
            self._arrival_deterministic(m, lead, world),
            self._arrival_threshold(m, lead, battle_region, world)) <= 0.0

    def _reachable_joiners(self, lead, joiners, world, battle_region,
                           active=None) -> list:
        """S14E-12: the WILL JOIN corps the resolver can actually find on the
        field - everyone but the ones that cannot arrive. The resolver
        stamps coordination on the corps that ARRIVE; the muster used to
        stamp it on every WILL JOIN corps, a 0%-odds one included
        (`_priced_coordination`). `active` defaults to the player's lead
        with the lever up: an AI marshal's reads (`muster_odds` on the
        jealousy P3.9 rung) keep the shipped arithmetic, byte for byte."""
        if active is None:
            active = (A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT
                      and lead.nation == getattr(world, "player_nation", None))
        if not active:
            return list(joiners)
        return [m for m in joiners
                if not self._cannot_arrive(lead, m, world, battle_region)]

    @contextlib.contextmanager
    def _priced_coordination(self, marshal, joiners, enemy_marshal, enemy_joiners,
                             world, battle_region):
        """SF-CL-1 fix 1: stamp the coordination context the resolver will
        stamp — for the attacker, with every WILL JOIN corps that would
        relocate into his region counted as present; for the defender, with
        his own joiners likewise — then restore every transient field. The
        resolver reads `primary.location` for the context, so a joiner is
        assumed present only where the resolver would find him: in the
        attacker's own region when that is the field (adjacent guns never
        relocate and stay out of the adjacent count, as an arrival does).
        Lever down: a no-op.

        S14E-12: a joiner who CANNOT arrive (arrival odds exactly 0) is not
        assumed present - the resolver stamps only the corps that arrive, so
        a 0%-odds corps' type, relationships and dedicated support inflated
        the price of everyone else's modifier. He stays out of the stamp (and
        so counts where he truly stands, as an adjacent ally if he is next
        door). The player's lead only; both sides of his muster.

        S14E-D12 (S14f p3): `enemy_marshal=None` stamps the LEAD's side
        alone - a nation's coordination reads only its own nation's corps, so
        one side's stamp cannot depend on the other's team, and the exact
        per-outcome pricing (`_defender_outcome_set`) stamps the side it
        prices without inventing an opponent."""
        if not THE_MUSTER_PRICES_THE_COORDINATION:
            yield
            return
        _active = (A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT
                   and marshal.nation == getattr(world, "player_nation", None))
        if _active:
            joiners = self._reachable_joiners(
                marshal, joiners, world, battle_region, active=True)
            if enemy_marshal is not None:
                enemy_joiners = self._reachable_joiners(
                    enemy_marshal, enemy_joiners, world, battle_region,
                    active=True)
        fields = tuple(Marshal.COORDINATION_TRANSIENT_FIELDS) + ("sovereign_presence",)
        nations = {marshal.nation}
        if enemy_marshal is not None:
            nations.add(enemy_marshal.nation)
        touched = [m for m in world.marshals.values() if m.nation in nations]
        saved = {m.name: {f: (hasattr(m, f), getattr(m, f, None)) for f in fields}
                 for m in touched}

        def _assumed(lead, team):
            """(present, away, gone): the joiners the resolver will find in
            the lead's region, the names it keeps out of the adjacent count
            (every arrival), and the joiners who LEAVE the lead's region —
            when the field is next door, every joiner relocates into it,
            including the ones standing beside the lead today.

            §6 row 16: with the context read on the FIELD, a lead attacking
            from next door is priced where the resolver now reads him —
            every marching joiner is present on the field (the context call
            below is given `field=` and counts the lead there itself)."""
            present, away, gone = [], [], []
            field_is_here = lead.location == battle_region
            on_the_field = (THE_COORDINATION_IS_READ_ON_THE_FIELD
                            and not field_is_here)
            for j in team:
                if j.name == lead.name:
                    continue
                if getattr(j, "artillery", False) and j.location != battle_region:
                    # Guns fire from where they stand. The resolver keeps an
                    # arriving gun OUT of `arrived_names`, so he stays in
                    # the adjacent count (+2%); keeping him out of it here
                    # under-priced every gun next to the field — the common
                    # case once the context is read there (§6 row 16).
                    # Lever down: as before.
                    if not THE_COORDINATION_IS_READ_ON_THE_FIELD:
                        away.append(j.name)
                    continue
                if on_the_field:
                    present.append(j)        # he relocates into the field
                    away.append(j.name)
                    continue
                if j.location == lead.location:
                    if not field_is_here:
                        gone.append(j.name)  # he marches off to the field
                        away.append(j.name)
                    continue
                away.append(j.name)
                if field_is_here:
                    present.append(j)
            return present, away, gone

        try:
            atk_present, atk_away, atk_gone = _assumed(marshal, joiners)
            self._calculate_coordination_context(
                marshal, world, exclude_from_adjacent=atk_away,
                assume_present=atk_present, assume_absent=atk_gone,
                field=battle_region)
            if enemy_marshal is not None:
                def_present, def_away, def_gone = _assumed(enemy_marshal, enemy_joiners)
                self._calculate_coordination_context(
                    enemy_marshal, world, exclude_from_adjacent=def_away,
                    assume_present=def_present, assume_absent=def_gone,
                    field=battle_region)
            yield
        finally:
            for m in touched:
                for f, (had, value) in saved[m.name].items():
                    if had:
                        setattr(m, f, value)
                    elif hasattr(m, f):
                        delattr(m, f)

    def _muster_supply_quote(self, preview, marshal, enemy_marshal, world,
                             region, battle_region, nation, standing_bodies) -> None:
        """The muster's supply quote (`preview["supply"]`, `preview["supply_note"]`)
        — the province AS IT STANDS, the whole muster standing there; lifted
        whole out of `_build_muster_preview` at S14f part 1 (CODE-2's ratchet:
        the builder had grown past 500 lines), behaviour byte-identical."""
        if region is not None and hasattr(world, "region_econ_visible"):
            total_bodies = sum(standing_bodies)
            n_corps = len(standing_bodies)
            if world.region_econ_visible(battle_region):
                # Slice-8 review [B-F3]: the quote prices the province AS
                # IT STANDS — current controller, muster-alone. Two
                # recorded conservatisms, both in the player's favor and
                # both covered by the sentence's conditional mood: a
                # capturing victory flips the controller and RAISES the
                # fed cap to 1.5× (the quoted cost is then never billed),
                # and any survivor standing in the province (the engine
                # pools nation-blind) would raise the real bill above a
                # muster-alone quote. Exact-parity arms pinned: own soil,
                # enemy soil uncaptured, stacking-under-cap.
                # SR-7d RV-5 / §3: the muster's own battle adds war damage
                # (0.10, or 0.20 when the two leads number 50,000 or more),
                # and the forecast reads the damage the next pass will read.
                from backend.game_logic.doctrines import supply_ground as _dc_ground_fn
                _battle_damage = (0.20 if int(marshal.strength) + int(enemy_marshal.strength)
                                  >= 50000 else 0.10)
                _dc_ground = _dc_ground_fn(world, nation, region,
                                           extra_damage=_battle_damage)
                fed = int(world.get_effective_supply_cap(
                    nation, region, extra_war_damage=_battle_damage))
                # AAR-D4: the free allowance the engine grants this
                # province (a capital feeds one more corps free); the
                # muster's own corps are the press the quote prices.
                _press, _free = world.crowding_press(region, [])
                rate = world.supply_attrition_rate(
                    total_bodies, fed, n_corps, free_corps=_free)
                per_turn = sum(int(s * rate) for s in standing_bodies)
                preview["supply"] = {
                    "fed": fed,
                    "bodies": int(total_bodies),
                    "corps": int(n_corps),
                    "attrition_per_turn": int(per_turn),
                }
                if per_turn > 0:
                    preview["supply_note"] = (
                        f"{battle_region} feeds {fed:,} — the whole muster "
                        f"standing there would lose ~{per_turn:,} men a "
                        f"turn to short supply."
                    )
                else:
                    preview["supply_note"] = (
                        f"{battle_region} feeds {fed:,} — the whole muster "
                        f"can stand there fed."
                    )
                if _dc_ground and _dc_ground["applies"]:
                    _pct = int(round(_dc_ground["factor"] * 100))
                    _kind = "poor country" if _dc_ground["poor"] else "stripped country"
                    preview["supply_note"] += (
                        f" {_dc_ground['name']}: this {_kind} feeds our army "
                        f"{_pct}% of what it would otherwise draw.")
            else:
                preview["supply"] = {
                    "fed": -1,
                    "bodies": int(total_bodies),
                    "corps": int(n_corps),
                    "attrition_per_turn": -1,
                }
                preview["supply_note"] = (
                    f"What {battle_region} can feed is not known — the "
                    f"province is unscouted."
                )

    def _build_muster_preview(self, marshal, enemy_marshal, world, game_state,
                              with_spread: bool = True):
        """W6-4 §6.1: who will fight, who won't, and why — before the shot.

        Fog-legal target strength (exact only at FULL visibility, else the
        band — R5); odds band via the CR-5 single source (GR1 spirit); one
        row per adjacent/co-located friendly with a display reason.

        `with_spread=False` (S14E-12) leaves the floor / bad-day keys off for
        the readers that take only the totals
        (`objection_v2.muster_expected_totals`). The outcome set still serves
        the mean (S14E-D11) - the totals are the screen's own figures.
        """
        from backend.commands.objection_v2 import inferred_attack_odds_band
        from backend.display_names import MUSTER_REASON_DISPLAY
        from backend.models.intel import FULL

        # SFR-D6: the muster prices the man who will stand in the battle.
        covered = enemy_marshal
        enemy_marshal = answering_defender(world, enemy_marshal)
        battle_region = enemy_marshal.location
        nation = marshal.nation

        # Fog-banded target strength (player's own intel of that region).
        target_strength_display = self._fog_banded_strength(enemy_marshal, world)

        rows = []
        shared_casualty_note = ""
        will_join_marshals = []
        # WO slice 8: the supply price bills BODIES standing in the
        # province — joiners, plus same-province corps that stand there
        # whether they fight or not (shares_the_field_apart). Adjacent
        # non-joiners stay home and eat at home.
        standing_bodies = [int(marshal.strength)]
        region = world.get_region(battle_region)
        adjacent = set(region.adjacent_regions) if region else set()
        for m in world.marshals.values():
            if m.nation != nation or m.name == marshal.name or m.strength <= 0:
                continue
            if m.location != battle_region and m.location not in adjacent:
                continue
            will_join, code = self._muster_reason(
                m, marshal, battle_region, nation, world)
            # S14E-12: a WILL JOIN corps whose arrival odds are exactly
            # nothing never stands in the battle province - the supply and
            # materiel quotes bill the bodies that can be there.
            _cannot = bool(
                will_join and A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT
                and nation == getattr(world, "player_nation", None)
                and self._cannot_arrive(marshal, m, world, battle_region))
            # Slice-8 review [B-F2]: an ADJACENT artillery joiner never
            # stands in the battle province — the resolver keeps guns
            # adjacent as fire support (never relocated), and an
            # artillery LEAD attacking from adjacent is routed to
            # bombardment before this preview exists. Counting his
            # bodies overstated the bill ~9× in the probe. Co-located
            # guns DO stand there and eat.
            if (m.location == battle_region
                    or (will_join and not getattr(m, "artillery", False)
                        and not _cannot)):
                standing_bodies.append(int(m.strength))
            if will_join:
                will_join_marshals.append(m)
            row = {
                "marshal": m.name,
                "location": m.location,
                "will_join": bool(will_join),
                "reason": code,
                "reason_display": (
                    MUSTER_REASON_DISPLAY.get(code, code).replace(
                        "this marshal", marshal_honorific(world, marshal.name))
                    if THE_MUSTER_NAMES_THE_LEAD
                    else MUSTER_REASON_DISPLAY.get(code, code)),
            }
            # BA2-X7: what the order the hint would name actually DELIVERS.
            _lever = self._order_lever(marshal, m, battle_region, adjacent, world, will_join, code)
            _hint = muster_row_hint(m, marshal, code, will_join, battle_region, lever=_lever)
            if _hint:
                row["standing_order_hint"] = _hint
            if code == "shares_the_field":
                shared_casualty_note = (
                    f"{m.name} shares the field at {battle_region} — his men "
                    f"{self._shared_losses_words(world)}"
                )
            # ══════════════════════════════════════════════════════════
            # A5, the second half: a marshal who marches but WITHHOLDS.
            #
            # `will_join` is deliberately NOT flipped here — it feeds
            # `committed_attacker` and therefore the odds band, and this
            # must not move row 2's arithmetic. What was missing was any
            # word at all: the audit measured an aggressive marshal with a
            # grievance bringing a hard ZERO (24,840 -> 0, win rate 7/8 ->
            # 1/8) while his row read "will march to the sound of the
            # guns". Read off the SAME predicate the combat math uses, so
            # the sentence cannot drift from the number.
            #
            # A separate `withholds` field, not a `{placeholder}` in
            # MUSTER_REASON_DISPLAY — that map is consumed as
            # `.get(code, code)` and would render the braces raw.
            # ══════════════════════════════════════════════════════════
            if will_join:
                _scale = self._pair_contribution_scale(marshal, m)
                if _scale <= 0.0:
                    # ══════════════════════════════════════════════════
                    # PT-D2: the 0.0 arm renders a PAIR property as the
                    # joiner's personal state.
                    #
                    # `_pair_contribution_scale` is symmetric — it fires
                    # on `lead_jealous or ally_jealous` — while "he is
                    # nursing a grievance" is always about `m`. Measured
                    # turn 7: the row on NEY read "but he is nursing a
                    # grievance and will bring NOTHING"; Ney held no
                    # grievance. Bernadotte, the LEAD, was
                    # `jealous_of: Ney`.
                    #
                    # And the arm fires with no jealousy at all: a −2
                    # hostile pair scales to 0.0, and such a marshal is
                    # eligible on two paths (co-located with a SUPPORT
                    # order, or any candidate holding SUPPORT/PURSUE,
                    # which returns BEFORE the hostile check). So a man
                    # marching under the player's own written order was
                    # narrated as nursing a grievance he did not have.
                    #
                    # Three states, three sentences, read off the same
                    # predicate the arithmetic uses.
                    # ══════════════════════════════════════════════════
                    _lead_jealous = (
                        getattr(marshal, "jealous_of", None) == m.name)
                    _ally_jealous = (
                        getattr(m, "jealous_of", None) == marshal.name)
                    if _ally_jealous:
                        row["withholds"] = (
                            f"— but he is nursing a grievance and will "
                            f"bring NOTHING to the fighting")
                    elif _lead_jealous:
                        row["withholds"] = (
                            f"— but {marshal.name} resents him, and will "
                            f"make no use of him: NOTHING of his weight "
                            f"reaches the fighting")
                    else:
                        row["withholds"] = (
                            f"— but he and {marshal.name} are openly at "
                            f"odds; he will bring NOTHING to the fighting")
                elif _scale < 1.0:
                    row["withholds"] = self._half_weight_clause(marshal, m)
            # VP-R1 (a): the row says what the arithmetic below already
            # priced him at. Off the field only — a co-located corps makes
            # no march and no roll. A gun never relocates, but he rolls the
            # same die and is priced at it (SF7-X2), so his row states it
            # too; with that lever down he is priced at 0 and says nothing.
            if (will_join and m.location != battle_region and (not getattr(m, "artillery", False)
                         or AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL)):
                row.update(self._arrival_odds_row(marshal, m, battle_region,
                                                  world, code, lever=_lever))
            # S14E-12: odds of exactly nothing - the row is labelled apart
            # from WILL JOIN (`will_join` itself is untouched: it feeds the
            # band, the relay and the diorama's promise parity).
            if _cannot and row.get("arrival_odds") == 0:
                row["cannot_arrive"] = True
            # DDB-14 (Pre-Deploy S13b part 2): a corps that marches to the
            # guns stands in the battle's province afterwards — said here
            # (conquest #7: Bohemia left empty, unannounced). Where the
            # province's works would halt the lead, he returns to his post.
            # S14E-12: a corps that cannot arrive stands nowhere new.
            if (will_join and m.location != battle_region
                    and not getattr(m, "artillery", False)
                    and not row.get("cannot_arrive")):
                if works_halt_line(world, marshal, region):
                    row["stands_after"] = f"— and returns to {m.location} if the works hold"
                else:
                    row["stands_after"] = f"— and will stand at {battle_region}"
            rows.append(row)

        # SF-CL-1 fix 1 / S14E-D11 / S14E-D12 / S14E-X77: the expected figure,
        # the defender's committed term and the odds band are the exact
        # per-outcome readings of `_muster_band` - the ONE pricing the CA9 gate
        # (`muster_odds`) reads too - under the coordination the resolver will
        # stamp; the ceiling ("if all march") rides beside them.
        # CO-2 / PT-A2 / CA9-F1: both terms are the TOTAL committed force,
        # arrival-weighted. The RATIO reads ground truth for the defender's
        # muster, as the fort/terrain terms do (a safety gate on the player's
        # own marshal, not enemy intel surfaced - the PRINTED figures stay
        # fog-legal below).
        from backend.commands.objection_v2 import odds_band_note
        terms = self._muster_band(marshal, enemy_marshal, world, game_state,
                                  will_join_marshals, battle_region)
        committed_attacker = terms["committed_attacker"]
        committed_defender = terms["committed_defender"]
        defender_joining = terms["defender_joining"]
        odds_band, _weighed = terms["band"], terms["weighed"]
        _outcome_set = terms["attacker_set"]
        ceiling_attacker = self._muster_ceiling(
            marshal, will_join_marshals, enemy_marshal, defender_joining,
            world, battle_region, committed_attacker)
        # AAR32-D1: what the word promises ("even" — a hard fight that may
        # well decide nothing), printed after it on the band line.
        odds_note = odds_band_note(odds_band, _weighed)

        # The hedge row (fog-honest, lifted whole to
        # `_defender_reinforcement_notes` at S14f part 2 - the builder's
        # 500-line ratchet) and S14E-17's line for the force the band weighs
        # that the player has not scouted.
        defender_note, unscouted_note = self._defender_reinforcement_notes(
            enemy_marshal, defender_joining, committed_defender, battle_region,
            world, nation)

        # S14E-12: the mean's spread - the floor and a bad day, exact over the
        # joiners' outcome set (the one S14E-D11's mean is read from), each
        # outcome under its own coordination. The player's lead only (the
        # muster is a player surface; S14E-X215: an AI lead's set exists now,
        # for its mean, but its floor and bad day are never printed).
        _spread = None
        if with_spread and nation == getattr(world, "player_nation", None):
            _spread = (self._spread_of_outcome_set(_outcome_set)
                       or self._spread_of_the_certain(
                           marshal, will_join_marshals, enemy_marshal,
                           defender_joining, world, battle_region))

        preview = {
            "attacker": {"name": marshal.name,
                         "strength": int(marshal.strength),
                         "committed_strength": int(marshal.strength + committed_attacker),
                         "ceiling_strength": int(marshal.strength + ceiling_attacker)},
            "target": {"name": enemy_marshal.name,
                       "location": battle_region,
                       "strength_display": target_strength_display,
                       "reinforcement_note": defender_note,
                       # DDB-19: the defender's side as the band reads it
                       # (the ratio's own ground truth; never printed).
                       "committed_strength": int(enemy_marshal.strength + committed_defender)},
            "odds_band": odds_band,
            "odds_note": odds_note,
            "rows": rows,
            "shared_casualty_note": shared_casualty_note,
        }
        if enemy_marshal is not covered:
            preview["target"]["covering"] = humanize_entity_name(covered.name)
            # FUN-B6 (the sibling sweep): an attack named at a gun corps falls on
            # the line in front of it (FUN-B5 COVER) — no retreat is covered
            if why_another_stands(world, covered)[1] == "guns":
                preview["target"]["cover"] = "guns"
        if unscouted_note:
            preview["target"]["unscouted_note"] = unscouted_note
            # S14G-14 (Pre-Deploy S14h part 2, October 26, 2026) / S14G-D4:
            # the second line - the odds on the men in view alone (the
            # readers that take only the totals skip it).
            _in_view = (self._in_view_reading(
                marshal, enemy_marshal, world, will_join_marshals)
                if with_spread else "")
            if _in_view:
                preview["target"]["in_view_note"] = _in_view
        if _spread is not None:
            preview["attacker"]["floor_strength"] = int(
                marshal.strength + _spread["floor"])
            if _spread["bad_day"] is not None:
                preview["attacker"]["bad_day_strength"] = int(
                    marshal.strength + _spread["bad_day"])

        # ══════════════════════════════════════════════════════════════
        # WO slice 8 — "The Panel States Its Terms" (G3 + the price).
        #
        # G3 (gate ruling, carried in the spec's §1): every corps in the
        # battle province fights BY DESIGN, and the game says so HERE,
        # on the screen the player commits from. The only lever that
        # keeps a corps out is fortifying him while he is still
        # ADJACENT (1 AP, stands until moved — `fortified_static` in
        # `_muster_reason`, Rule 7 in `_is_reinforcement_eligible`).
        # `restrain` is a charge-response verb and excludes nothing;
        # HOLD's flag is literal-only. Verified at aafbecb.
        #
        # The price: BODIES (never `committed_strength`, which is
        # α-scaled arrival-priced combat weight — pricing it as mouths
        # would misquote the bill), against the player's effective cap,
        # through the engine's own `supply_attrition_rate` — shown =
        # applied by construction. The spec's illustrative "11,340 a
        # turn" is unreachable (the engine caps the rate at 6%); the
        # engine's real number is what prints.
        #
        # Fog: the quote gates on the SAME `region_econ_visible`
        # predicate the map payload uses — the preview prices a
        # province exactly when the panel would print its figure, and
        # says "unscouted" exactly when the panel says Unknown (the
        # PC15-16 sentinel discipline on a new surface).
        # ══════════════════════════════════════════════════════════════
        # Slice-8 review [C-F1]: the A5 quarrel arm
        # (`shares_the_field_apart` — a co-located −2 pair without a
        # SUPPORT order) is the ONE state where a corps stands in the
        # province and does not fight. Stamping the design sentence
        # unconditionally put "every corps in the province shares the
        # field" on the same screen as a row reading "will do NOTHING"
        # — the sentence now names the exception when the exception is
        # on the page.
        _apart = any(r.get("reason") == "shares_the_field_apart"
                     for r in rows)
        # Row FUN, FUN-5 (FUN5-41): what the rule does, in plain words — "that
        # is the design" was a builder's note.
        _design_clause = (
            "all of them fight, save for the quarrel above, its one "
            "exception: no order holds a corps out of its own province, "
            "but a feud does"
            if _apart else "all of them fight"
        )
        # DDB-40 (Pre-Deploy S13b part 2): fortify priced from the stance,
        # as the counsel prices it — from NEUTRAL it shifts to DEFENSIVE
        # first (1 AP more; conquest #16 spent both actions on "1 AP").
        _adj_corps = [world.marshals.get(r.get("marshal")) for r in rows]
        _adj_corps = [c for c in _adj_corps
                      if c is not None and c.location != battle_region]
        _neutral = [c.name for c in _adj_corps
                    if getattr(getattr(c, "stance", None), "name", "") == "NEUTRAL"]
        if _adj_corps and len(_neutral) == len(_adj_corps):
            _fortify_price = "2 actions from a neutral stance — 1 to stand defensive, 1 to fortify"
        elif _neutral:
            _fortify_price = (f"1 action; 2 for {', '.join(_neutral)}, who "
                              f"{'stands' if len(_neutral) == 1 else 'stand'} neutral")
        else:
            _fortify_price = "1 action"
        preview["province_fights_note"] = (
            f"Every corps in the province shares the field — "
            f"{_design_clause}. Only a corps still adjacent can be held "
            f"out: fortify him ({_fortify_price}) and he stands apart until "
            f"you move him."
        )
        # DDB-13 (Pre-Deploy S13b part 2): the battle's materiel bill, quoted
        # beside its supply cost — the Butcher's Bill (EC-W3) is charged at
        # the battle, outside Net, at MATERIEL_RATE a man lost.
        if getattr(world, "sovereign_map", "legacy") == "europe":
            from backend.models.world_state import MATERIEL_RATE
            _mustered = int(sum(standing_bodies))
            _per_thousand = int(round(1000 * MATERIEL_RATE))
            _hard_day = int(round(_mustered * 0.15 * MATERIEL_RATE))
            preview["materiel_note"] = (
                f"Materiel: every 1,000 men we lose costs {_per_thousand}g in "
                f"guns, horses and stores, charged at the battle — a hard day "
                f"(15% of the {_mustered:,} we muster) would cost ~{_hard_day:,}g.")
        # S14G-M3 (Pre-Deploy S14h part 2, October 26, 2026): and what a win
        # adds to Europe's alarm, said BEFORE the attack - the +8 of each win
        # was noticed only in the Threat figure afterwards.
        _alarm_note = self._muster_alarm_note(world, marshal, battle_region)
        if _alarm_note:
            preview["alarm_note"] = _alarm_note
        # S14E-2: and the campaign pay the corps standing there will draw on
        # allied or neutral soil - read off the upkeep bill's own predicate.
        _campaign = self._campaign_pay_quote(
            marshal, will_join_marshals, battle_region, world, region)
        if _campaign:
            preview["campaign_note"] = _campaign["note"]
            preview["campaign_pay_more"] = int(_campaign["more"])
        self._muster_supply_quote(preview, marshal, enemy_marshal, world,
                                  region, battle_region, nation, standing_bodies)

        # NP-2 §5.1 shown=applied: the muster names the Presence when a
        # sovereign stands with the assault (computed live — the transient
        # is only stamped at battle time). Percentage derives from the
        # consumed constant.
        # ⚠ NP promise audit (Aug 15, 2026) — TWO defects, one comment.
        #
        # (1) The PERCENTAGE must be the applied one. §15.4 scaled the
        #     modifier and the battle-report row by
        #     `sovereign_aura_strength` and left this producer reading the
        #     bare constant, so the muster promised "+10% harder" and the
        #     report that followed said "+6%".
        #
        # (2) The PREDICATE scanned the ATTACKER'S ORIGIN — it mirrored
        #     `_calculate_coordination_context`'s `eligible` set, which
        #     NP-V had already stopped being the applied set on this path.
        #     The aura is stamped from `_get_casualty_participants` at the
        #     BATTLE REGION, after relocation and after the A-D4 hostile
        #     filter. Reproduced end to end: with the Emperor fortified,
        #     or having moved this turn, or on HOLD, or at −2 with the
        #     attacker, the SAME SCREEN printed
        #         "WILL NOT — Napoleon: [fortified / has already marched]"
        #     two lines above
        #         "The Emperor commands in person — +10% harder"
        #     and the battle that followed carried no Emperor row at all.
        #     It was silent in the other direction too: an adjacent
        #     Emperor who marches IS stamped and the note said nothing.
        #
        # The honest roster is the one this function already computed —
        # `will_join_marshals` (built off `_muster_reason`, which mirrors
        # `_get_casualty_participants` in both directions), plus the
        # attacker himself, who is always a participant.
        _sov_present = next(
            (m for m in [marshal] + will_join_marshals
             if getattr(m, "is_sovereign", False) and m.strength > 0
             and not getattr(m, "broken", False)), None)
        if _sov_present is not None:
            from backend.models.authority import sovereign_aura_strength
            _aura = sovereign_aura_strength(world, _sov_present.nation)
            _pct = int(round(Marshal.SOVEREIGN_PRESENCE_ATTACK * _aura * 100))
            if _pct > 0:
                _dims = "" if _aura >= 0.999 else " — though his star dims"
                # Arrival is a roll (PT-A2), so hedge exactly as the
                # muster's own "if all march" idiom does when he is not
                # already standing on the field.
                _hedge = ("" if (_sov_present.location == battle_region
                                 or (THE_MUSTER_NAMES_THE_LEAD
                                     and _sov_present is marshal))
                          else ", if he marches")
                preview["presence_note"] = (
                    f"The Emperor commands in person{_dims} — every corps "
                    f"on this field fights +{_pct}% harder{_hedge}.")

        # SR-4a (AAR-32): the standing modifiers the band now weighs, named
        # when they hurt — ours always, the ground always (public), the
        # enemy's stack only at FULL visibility.
        # DDB-36: the raw numbers' band (no modifiers folded) — the header
        # names the modifiers as the band's burden only when the folded band
        # reads worse than it.
        from backend.commands.objection_v2 import inferred_attack_odds_reading as _reading
        _raw_band = _reading(marshal, enemy_marshal, game_state,
                             committed_attacker=committed_attacker,
                             committed_defender=committed_defender,
                             fold_modifiers=False)[0]
        _rank = {"unfavorable": 0, "even": 1, "favorable": 2}
        _band_hurts = _rank.get(odds_band, 1) < _rank.get(_raw_band, 1)
        _posture = self._posture_note(marshal, enemy_marshal, world,
                                      band_hurts=_band_hurts)
        if _posture:
            preview["posture_note"] = _posture

        # First-use tutorial line about standing orders — latch-on-surface
        # (shown once per campaign, even if this attack is then cancelled).
        if not getattr(world, 'muster_hint_shown', False):
            world.muster_hint_shown = True
            preview["hint"] = (
                "Standing orders decide who marches: 'Soult, support Ney' "
                "authorizes even a marshal who goes to the letter to move to his guns."
            )
        return preview

    def _campaign_pay_quote(self, marshal, joiners, battle_region, world,
                            region) -> Optional[Dict]:
        """S14E-2: what the muster adds to next turn's campaign pay (EAD-1),
        or None when it adds nothing.

        The corps that will stand at the battle province after the battle -
        the lead (the victor advances there) and every joiner who marches to
        the guns and can arrive (adjacent guns fire from where they stand;
        DDB-14's `stands_after` rule) - are priced at the province, less what
        each draws where he stands today, through `WorldState.campaign_pay_at`:
        the SAME predicate `calculate_turn_upkeep` bills by, so the figure
        shown is the figure applied. A court's own soil, an enemy's (the corps
        lives off the land) and a vassal's draw nothing and print nothing.
        The bankruptcy mercy halves the bill and the quote alike. Recorded
        conservatism: the lead is counted standing there (a victory), and a
        lost battle's retreat is not.
        """
        if region is None or not hasattr(world, "campaign_pay_homeland"):
            return None
        nation = marshal.nation
        homeland = world.campaign_pay_homeland(nation)
        if homeland is None:
            return None
        standing = [marshal]
        for m in joiners:
            if getattr(m, "artillery", False) and m.location != battle_region:
                continue
            if self._cannot_arrive(marshal, m, world, battle_region):
                continue
            standing.append(m)
        more = 0
        for m in standing:
            after = world.campaign_pay_at(nation, battle_region, m.strength,
                                          homeland)
            if after is None:
                continue
            before = world.campaign_pay_at(nation, m.location, m.strength,
                                           homeland)
            more += after["pay"] - (before["pay"] if before else 0)
        if more <= 0:
            return None
        if (getattr(world, "nation_bankruptcy_turns", None) or {}).get(nation, 0) >= 1:
            more //= 2
        if more <= 0:
            return None
        # S14E-X67: the sentence is the march quote's too (one wording).
        from backend.commands.movement_executor import campaign_pay_sentence
        return {
            "more": int(more),
            "note": campaign_pay_sentence(battle_region, region.controller, more),
        }

    @staticmethod
    def _outcome_spread(outcomes, chance: float):
        """S14E-12: (floor, bad_day) of a discrete outcome set.

        `outcomes` is [(probability, value)]; the floor is the least value
        any outcome of non-zero probability reaches; the bad day is the
        smallest value v with P(X <= v) >= `chance` - one day in ten fights
        with no more than that."""
        live = sorted((float(v), float(p)) for p, v in outcomes if p > 0.0)
        floor = live[0][0]
        cumulative = 0.0
        bad_day = live[-1][0]
        for value, p in live:
            cumulative += p
            if cumulative >= chance - 1e-9:
                bad_day = value
                break
        return floor, bad_day

    def _muster_outcome_set(self, marshal, joiners, enemy_marshal, enemy_joiners,
                            world, battle_region) -> Optional[Dict]:
        """S14E-12 / S14E-D11: the attacker's committed-strength OUTCOME SET,
        exact - the one enumeration the floor, the bad day and the mean are
        all read from.

        The mean the header prints ("expect about N") is a probability-
        weighted sum of independent arrival rolls (PT-A2); the same per-corps
        odds (`_expected_arrival_weight`) give the whole distribution:

        * a corps on the field makes no roll - he is in every outcome;
        * a corps that cannot arrive is in none (`_reachable_joiners`);
        * every other corps is a Bernoulli trial, and the outcomes are the
          2^N subsets - capped at `MUSTER_SPREAD_MAX_UNCERTAIN` (the highest
          odds enumerated; the rest are taken as not arriving, which keeps
          the FLOOR exact and makes the bad day unclaimable, so it is
          withheld - nothing is said that is worse than the truth).

        Each outcome is priced under ITS OWN coordination
        (`_priced_coordination` over the corps that arrive in it), because
        the resolver stamps the coordination bonus on the arrivals only - a
        floor priced under the full roster's stamp would promise bonuses
        from men who never came. Returns {"outcomes": [(probability,
        committed strength)], "withheld": bool} (the lead's own men
        excluded; `withheld` when more corps are uncertain than the cap, the
        rest taken as not arriving - so neither the bad day nor the mean may
        be read from such a set), or None when there is no set to read: the
        muster has no spread (nobody uncertain) or the lever is down.

        S14E-X215 (S14f p3): NO nation gate. D11 gave the set to the player's
        lead only, which left an AI lead's own attacker mean and ratio on the
        one-stamp arithmetic while its defender side was exact (D12) - the
        cautious kit's gate (`glory_attack_odds` -> `muster_odds`) read two
        arithmetics. The seam `_muster_mean_exact` is the one switch: its
        down value restores the one-stamp mean for every lead. The floor and
        the bad day stay a player surface (`_build_muster_preview`).
        """
        if not THE_MUSTER_STATES_ITS_SPREAD or not joiners:
            return None
        certain, uncertain = self._arrival_roster(marshal, joiners, world,
                                                  battle_region)
        if not uncertain:
            return None
        enumerated = uncertain[:MUSTER_SPREAD_MAX_UNCERTAIN]
        withheld = len(uncertain) > len(enumerated)
        enemy_team = self._reachable_joiners(
            enemy_marshal, enemy_joiners, world, battle_region, active=True)
        last_hour = self._last_hour_chances(
            marshal, certain + [m for _p, m in enumerated], world, battle_region)
        outcomes, lead_mods, hours = [], [], []
        for team, probability in self._arrival_subsets(certain, enumerated):
            with self._priced_coordination(marshal, team, enemy_marshal,
                                           enemy_team, world, battle_region):
                committed, hour = self._outcome_committed(
                    marshal, team, world, last_hour)
                # S14E-X77: and the lead's own attack modifier under THIS
                # outcome's stamp (the ratio's other nonlinear term).
                from backend.commands.objection_v2 import lead_modifiers
                lead_mod = lead_modifiers(marshal, enemy_marshal)[0]
            outcomes.append((probability, committed))
            lead_mods.append(lead_mod)
            hours.append(hour)
        return self._with_the_hours({"outcomes": outcomes, "withheld": withheld,
                                     "lead_mods": lead_mods}, hours)

    def _arrival_roster(self, lead, joiners, world, battle_region) -> tuple:
        """S14E-12 / S14E-D12: ([certain corps], [(odds, corps)] uncertain,
        highest odds first) - the corps the resolver can find on the field,
        split by the arrival roll each makes. A corps on the field makes no
        roll (certain); one that cannot arrive is in neither list
        (`_reachable_joiners`); the rest are Bernoulli trials at
        `_arrival_chance` — the chance he ARRIVES, which until row BA's BA-4
        was also the weight the forecast gave him (`_expected_arrival_weight`;
        §15.5.7 parted the two: what an arrival is WORTH is the outcome's
        own term, `_outcome_committed`). The ONE split the attacker's
        (`_muster_outcome_set`) and the defender's (`_defender_outcome_set`)
        outcome sets enumerate."""
        certain, uncertain = [], []
        for m in self._reachable_joiners(lead, joiners, world, battle_region,
                                         active=True):
            p = self._arrival_chance(lead, m, world, battle_region)
            if p >= 1.0:
                certain.append(m)
            elif p > 0.0:
                uncertain.append((p, m))
        uncertain.sort(key=lambda pm: (-pm[0], pm[1].name))
        return certain, uncertain

    @staticmethod
    def _arrival_subsets(certain, enumerated):
        """S14E-12 / S14E-D12: the 2^N arrival outcomes of `enumerated`
        ([(odds, corps)]) on top of the `certain` corps, as (team,
        probability) - a zero-probability subset is not an outcome."""
        for mask in range(1 << len(enumerated)):
            team = list(certain)
            probability = 1.0
            for i, (p, m) in enumerate(enumerated):
                if mask >> i & 1:
                    team.append(m)
                    probability *= p
                else:
                    probability *= 1.0 - p
            if probability > 0.0:
                yield team, probability

    def _last_hour_chances(self, lead, corps, world, battle_region) -> dict:
        """§15.5.7 (row BA, BA-4): {name: the chance that corps' arrival is a
        last-hour one}, for the corps of an outcome set that can come late at
        all — read ONCE a set (the roll reads no coordination stamp). Empty
        with the seam down and where nobody can: the set is then built by the
        arithmetic it always was."""
        if not the_last_hour_brings_three_quarters():
            return {}
        chances = {}
        for m in corps:
            chance = self._last_hour_chance(lead, m, world, battle_region)
            if chance > 0.0:
                chances[m.name] = chance
        return chances

    def _outcome_committed(self, lead, team, world, last_hour) -> tuple:
        """§15.5.7 (row BA, BA-4): one arrival outcome's committed strength,
        read under that outcome's own stamp — `(committed, hour)`.

        Where no corps of the team can come up at the last hour (`last_hour`,
        `_last_hour_chances`), `committed` is `_committed_reinforcement_
        strength(lead, team, world)` itself and `hour` is None. Otherwise a
        corps that MARCHED to this outcome is worth all his weight or three
        quarters of it, by the roll that brought him: `committed` is the mean
        over that (exact for the mean the header prints and for the band's
        ratio, both linear in each corps' term) and `hour` is the per-corps
        `(all his weight, his weight at the last hour, the chance his arrival
        is a last-hour one)` the floor and the bad day are read from
        (`_hour_states`) — each term the resolver's own (`_weight_scale` with
        him named late), summed in the resolver's order."""
        if not last_hour or not any(r.name in last_hour for r in team):
            return self._committed_reinforcement_strength(lead, team, world), None
        total, hour = 0.0, []
        for r in team:
            if r is lead or r.name == lead.name:
                continue
            if getattr(r, "strength", 0) <= 0:
                continue
            scale = self._pair_contribution_scale(lead, r)
            if scale <= 0.0:
                continue
            full = self._committed_share(lead, r, scale)
            chance = float(last_hour.get(r.name, 0.0))
            if chance <= 0.0:
                hour.append((full, full, 0.0))
                total += full
                continue
            late = self._committed_share(
                lead, r, self._weight_scale(lead, r, (r.name,)))
            hour.append((full, late, chance))
            total += (1.0 - chance) * full + chance * late
        return total, hour

    @staticmethod
    def _with_the_hours(outcome_set: dict, hours: list) -> dict:
        """§15.5.7: the outcome set with its last-hour terms beside it
        (`hours`, parallel to `outcomes`) — only where some outcome has one,
        so a set nobody can be late in is the set as it always was."""
        if any(hour is not None for hour in hours):
            outcome_set["hours"] = hours
        return outcome_set

    @staticmethod
    def _hour_states(probability: float, committed: float, hour) -> list:
        """§15.5.7: one arrival outcome opened into its last-hour states —
        [(probability, committed strength)], every corps that may come late
        taken both ways. Summed in the team's order from zero, as the
        resolver sums the corps that came (`_committed_reinforcement_
        strength(..., late=)`), so a state IS the figure the battle masses."""
        if hour is None:
            return [(probability, committed)]
        states = [(probability, 0.0)]
        for full, late, chance in hour:
            if chance <= 0.0:
                states = [(p, v + full) for p, v in states]
            elif chance >= 1.0:
                states = [(p, v + late) for p, v in states]
            else:
                states = ([(p * (1.0 - chance), v + full) for p, v in states]
                          + [(p * chance, v + late) for p, v in states])
        return states

    def _muster_mean_exact(self, outcome_set) -> Optional[float]:
        """S14E-D11 / S14E-X68 - THE SEAM. The header's "expect about N" (and
        `committed_strength`, which the band, the CA9 muster gate and the
        objection's totals read) on the EXACT per-outcome expectation: the
        probability-weighted mean over the outcome set, each outcome priced
        under its own coordination, where the one-stamp mean priced every
        corps that can arrive under the stamp of them ALL arriving (the 1805
        boot, Davout on Mack: 109,122 against an exact 107,570).

        None means "keep the one-stamp mean" (`_committed_reinforcement_
        strength(..., expected_at=)` under the all-present `_priced_
        coordination`): nobody uncertain (the one stamp IS the exact mean),
        the AI's lead, and more uncertain corps than `MUSTER_SPREAD_MAX_
        UNCERTAIN` - the set is then a truncation and its mean would be worse
        than the truth, so the one-stamp mean stands - and
        `A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT` down, whose pre-S14E-12
        muster stamps a corps that cannot arrive. To restore the old mean
        everywhere, make this return None."""
        if (outcome_set is None or outcome_set["withheld"]
                or not A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT):
            return None
        return float(sum(p * v for p, v in outcome_set["outcomes"]))

    def _defender_outcome_set(self, enemy_marshal, enemy_joiners, world,
                              battle_region, marchers_only: bool = False,
                              attacker=None) -> Optional[Dict]:
        """S14E-D12 / S14E-X76 (S14f p3): the DEFENDER's committed-strength
        OUTCOME SET, exact - the twin of `_muster_outcome_set` by the same
        rules: a corps on the field is in every outcome, one that cannot
        arrive in none (`_reachable_joiners(active=True)`), every other a
        Bernoulli trial on `_expected_arrival_weight`, the 2^N subsets capped
        at `MUSTER_SPREAD_MAX_UNCERTAIN` (beyond it the set is `withheld` and
        EMPTY: a truncation is never read, so none is built), and each
        outcome priced under ITS OWN coordination - the resolver stamps the
        defender's bonus on the corps that stand with him, not on every
        corps that could.

        NO nation gate: the player's preview AND the AI's price
        (`enemy_ai._muster_price`) read the defender through it, which is the
        ruling's point. One difference from the attacker's set: with nobody
        uncertain this still returns the one outcome (the certain team under
        its own stamp), because the AI prices with no ambient stamp at all
        and "the one stamp IS the exact mean" holds only where the caller
        stands inside the all-present context. None when there is nothing to
        price: no joiner can arrive, or `THE_MUSTER_STATES_ITS_SPREAD` is
        down.

        The stamp is the defender's side alone (`_priced_coordination` with
        no opponent): a nation's coordination reads only its own corps, so
        the attacker's team cannot move it - pinned. `marchers_only` counts
        the committed term of the corps OFF the field only while the stamp
        still includes everyone (the AI adds the corps already standing there
        to its field sum). With `attacker` given, each outcome also carries
        the defender's own defense modifier under that stamp
        (`lead_mods`), the other nonlinear term of the ratio (S14E-X77).
        Returns {"outcomes": [(probability, committed)], "withheld": bool,
        "lead_mods": [...]}."""
        if not THE_MUSTER_STATES_ITS_SPREAD or not enemy_joiners:
            return None
        certain, uncertain = self._arrival_roster(
            enemy_marshal, enemy_joiners, world, battle_region)
        if not certain and not uncertain:
            return None
        enumerated = uncertain[:MUSTER_SPREAD_MAX_UNCERTAIN]
        withheld = len(uncertain) > len(enumerated)
        if withheld:
            # a truncation is never read (the seam answers None): no 2^N
            # stamps spent on it - the AI prices this on every rung.
            return {"outcomes": [], "withheld": True, "lead_mods": []}
        last_hour = self._last_hour_chances(
            enemy_marshal, certain + [m for _p, m in enumerated], world,
            battle_region)
        outcomes, lead_mods, hours = [], [], []
        for team, probability in self._arrival_subsets(certain, enumerated):
            with self._priced_coordination(enemy_marshal, team, None, None,
                                           world, battle_region):
                counted = ([m for m in team if m.location != battle_region]
                           if marchers_only else team)
                committed, hour = self._outcome_committed(
                    enemy_marshal, counted, world, last_hour)
                if attacker is not None:
                    from backend.commands.objection_v2 import lead_modifiers
                    lead_mods.append(lead_modifiers(attacker, enemy_marshal)[1])
            outcomes.append((probability, committed))
            hours.append(hour)
        return self._with_the_hours({"outcomes": outcomes, "withheld": withheld,
                                     "lead_mods": lead_mods}, hours)

    def _defender_mean_exact(self, outcome_set) -> Optional[float]:
        """S14E-D12 / S14E-X76 - THE SEAM (the defender's twin of
        `_muster_mean_exact`, the attacker's D11 seam). The defender's
        committed term on the EXACT per-outcome expectation: the
        probability-weighted mean over his outcome set, each outcome priced
        under its own coordination, where the one-stamp mean priced every
        corps that can arrive under the stamp of them ALL arriving (or, on
        the AI's side, under no stamp at all).

        None means "keep the one-stamp mean" (`_committed_reinforcement_
        strength(..., expected_at=)`): no set (nothing can arrive), more
        uncertain corps than `MUSTER_SPREAD_MAX_UNCERTAIN` - the set is then
        a truncation and its mean would be worse than the truth - and
        `A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT` down. The series arm
        swaps this for a function returning None: the defender's term, the
        band it feeds, and `enemy_ai._muster_price` are then the pre-D12
        arithmetic, byte for byte."""
        if (outcome_set is None or outcome_set["withheld"]
                or not A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT):
            return None
        return float(sum(p * v for p, v in outcome_set["outcomes"]))

    def _muster_ratio_exact(self, marshal, enemy_marshal, game_state,
                            committed_attacker, committed_defender,
                            attacker_set, defender_set) -> Optional[float]:
        """S14E-X77 / S14E-D12 - THE SECOND SEAM. The band's RATIO on the exact
        expectation of each side. The ratio is nonlinear in the two leads'
        standing modifiers - each carries the coordination bonus of the corps
        that stand with it, and which corps stand with it is a die - so the
        band, which read the lead's modifier under the stamp of ALL the corps
        arriving, now reads the quotient of the two sides' EXPECTED
        effective strengths: E[(lead + committed) x attack modifier] over the
        attacker's arrival outcomes against E[(lead + committed) x ground x
        defense modifier] over the defender's, each outcome priced under its
        own stamp (the printed "expect about N" figures, with the modifiers
        they carry).

        A ratio of EXPECTATIONS, deliberately not an expectation of the
        ratio. The mean of the pairs' ratios is dominated by the rare outcome
        in which the defender's reinforcement does not come (Jensen: a
        quotient is convex in its denominator) - measured on the S14E-X74
        board, a 3.8% absence lifts the mean of ratios from 0.696 to 0.763
        and flips the band "unfavorable" to "even" with the ordinary fight
        unchanged, the optimistic drift CA9-F1 closed. The ratio of
        expectations (0.6960) moves only the term the row names (0.6956).

        The formula is `attack_effective_sides` itself - the single odds
        formula divided at its quotient - read once per outcome with the
        lead's modifier PRE-READ under that outcome's stamp
        (`lead_modifiers`); the band's lines are `odds_reading_of_ratio`'s.
        Arrival rolls are independent and a nation's stamp reads only its own
        corps, so the attacker's half depends on the attacker's outcome alone
        and the defender's half on the defender's alone (pinned against a
        joint stamp). A side without a usable exact set - the caller passes
        None for it when `_muster_mean_exact` / `_defender_mean_exact`
        returned None (the AI's lead, a truncated set, a seam swapped out) -
        is one outcome at the caller's own term and the live all-present
        stamp: today's reading.

        None = "keep today's single ratio" (neither side has an exact set, or
        the series arm swapped this seam out). Called inside the all-present
        `_priced_coordination` the term it degenerates to was read under."""
        from backend.commands.objection_v2 import (
            attack_effective_sides, lead_modifiers)
        a_ok = (attacker_set is not None
                and len(attacker_set.get("lead_mods") or ())
                == len(attacker_set["outcomes"]))
        d_ok = (defender_set is not None
                and len(defender_set.get("lead_mods") or ())
                == len(defender_set["outcomes"]))
        if not (a_ok or d_ok):
            return None
        live_attack, live_defense = lead_modifiers(marshal, enemy_marshal)
        attackers = ([(p, c, m) for (p, c), m in zip(
            attacker_set["outcomes"], attacker_set["lead_mods"])]
            if a_ok else [(1.0, committed_attacker, live_attack)])
        defenders = ([(p, c, m) for (p, c), m in zip(
            defender_set["outcomes"], defender_set["lead_mods"])]
            if d_ok else [(1.0, committed_defender, live_defense)])
        attacking = sum(p * attack_effective_sides(
            marshal, enemy_marshal, game_state, committed_attacker=c,
            fold_modifiers=True, attack_mod=m, defense_mod=1.0)[0]
            for p, c, m in attackers)
        defending = sum(p * attack_effective_sides(
            marshal, enemy_marshal, game_state, committed_defender=c,
            fold_modifiers=True, attack_mod=1.0, defense_mod=m)[1]
            for p, c, m in defenders)
        return attacking / defending

    def _muster_band(self, marshal, enemy_marshal, world, game_state, joining,
                     battle_region, priced: bool = True,
                     seen_only=None) -> Dict:
        """S14E-D12 / S14E-X76 / S14E-X77 (S14f p3): THE band's terms - what
        `muster_odds` (the gate) and `_build_muster_preview` (the screen)
        both read, so they cannot disagree (the pin the gate's docstring
        names). `joining` is the attacker's WILL JOIN list.

        Both committed terms are the exact per-outcome means where the
        outcome sets exist (the attacker's D11 mean, the defender's D12 mean)
        and the band is read from the EXACT ratio (`_muster_ratio_exact`, a
        mean of ratios), all under the all-present coordination the one-stamp
        readings stand in. `priced=False` is the gate's pre-SF-CL-1 reading
        (`THE_GATE_READS_THE_PREVIEWS_CONTEXT` down): no stamp, no exact term.

        `seen_only` (S14G-14, Pre-Deploy S14h part 2, October 26, 2026; None =
        today's band, every line untouched): the NAMES of the defender's
        joiners the player can see - the band is then read on the men in
        view alone (`_in_view_reading`), through this very arithmetic with
        the unscouted joiners dropped from the defender's roster. Only the
        player's note passes it; the gate, the screen's band and the AI's
        reads never do.

        Returns {"committed_attacker", "committed_defender",
        "defender_joining", "ratio", "band", "weighed", "attacker_set"}."""
        from backend.commands.objection_v2 import (
            inferred_attack_effective_ratio, odds_reading_of_ratio)
        defender_joining, _ = self._defender_muster(
            enemy_marshal, world, term=False)
        if seen_only is not None:
            defender_joining = [m for m in defender_joining
                                if m.name in seen_only]
        attacker_set = defender_set = None
        a_exact = d_exact = None
        if priced:
            # S14E-D11 / S14E-X68: the attacker's exact mean (the player's
            # lead only); S14E-D12: the defender's (no nation gate).
            attacker_set = self._muster_outcome_set(
                marshal, joining, enemy_marshal, defender_joining, world,
                battle_region)
            defender_set = self._defender_outcome_set(
                enemy_marshal, defender_joining, world, battle_region,
                attacker=marshal)
            a_exact = self._muster_mean_exact(attacker_set)
            d_exact = self._defender_mean_exact(defender_set)
            context = self._priced_coordination(
                marshal, joining, enemy_marshal, defender_joining, world,
                battle_region)
        else:
            context = contextlib.nullcontext()
        with context:
            committed = (a_exact if a_exact is not None
                         else self._committed_reinforcement_strength(
                             marshal, joining, world, expected_at=battle_region))
            committed_defender = (
                d_exact if d_exact is not None
                else self._committed_reinforcement_strength(
                    enemy_marshal, defender_joining, world,
                    expected_at=battle_region) if defender_joining else 0.0)
            # a side whose mean seam answered None (the AI's lead, a truncated
            # set, a seam swapped out) is one outcome in the ratio too.
            ratio = (self._muster_ratio_exact(
                marshal, enemy_marshal, game_state, committed,
                committed_defender,
                attacker_set if a_exact is not None else None,
                defender_set if d_exact is not None else None)
                if priced else None)
            if ratio is None:
                ratio = inferred_attack_effective_ratio(
                    marshal, enemy_marshal, game_state,
                    committed_attacker=committed,
                    committed_defender=committed_defender,
                    fold_modifiers=True)
        band, weighed = odds_reading_of_ratio(marshal, enemy_marshal, ratio, True)
        return {"committed_attacker": committed,
                "committed_defender": committed_defender,
                "defender_joining": defender_joining, "ratio": ratio,
                "band": band, "weighed": weighed, "attacker_set": attacker_set}

    def defence_reading(self, attacker, lead, world) -> tuple:
        """S14E-X217 / S14E-D12 (S14f p3): the DEFENCE desk's band - "were
        `attacker` to attack `lead`, the odds read ..." - with the player's own
        defender term priced through the one summer. It had priced the corps
        standing in the province at their raw strength (every man at full
        weight, where the resolver commits `COMMITTED_ALPHA` of him under his
        coordination and arrival odds), and none of the friends a march away.

        The defender's side is `_defender_muster`'s exact mean (the lead's
        corps and the friends who would march, each arrival outcome under its
        own stamp - the lead's defense modifier read per outcome, as the band
        reads it); it reads only the lead's own nation, so there is no fog
        question on this side. The ATTACKER's side is today's reading, whole:
        his visible lead alone, his muster not read (that would leak what the
        player has not scouted), his modifier at the ambient stamp.
        Returns (band, weighed_ratio, committed_defender)."""
        from backend.commands.objection_v2 import (
            inferred_attack_effective_ratio, odds_reading_of_ratio)
        battle_region = lead.location
        game_state = {"world": world}
        joining, _ = self._defender_muster(lead, world, term=False)
        d_set = self._defender_outcome_set(lead, joining, world, battle_region,
                                           attacker=attacker)
        d_exact = self._defender_mean_exact(d_set)
        committed = (d_exact if d_exact is not None
                     else self._committed_reinforcement_strength(
                         lead, joining, world, expected_at=battle_region)
                     if joining else 0.0)
        ratio = self._muster_ratio_exact(
            attacker, lead, game_state, 0.0, committed, None,
            d_set if d_exact is not None else None)
        if ratio is None:
            ratio = inferred_attack_effective_ratio(
                attacker, lead, game_state, committed_defender=committed,
                fold_modifiers=True)
        band, weighed = odds_reading_of_ratio(attacker, lead, ratio, True)
        return band, weighed, committed

    def _muster_ceiling(self, marshal, will_join_marshals, enemy_marshal,
                        defender_joining, world, battle_region,
                        committed_attacker) -> float:
        """FA-61: the CEILING, on the resolver's own basis - lifted whole out
        of `_build_muster_preview` at S14f p3 (its 500-line ratchet), read
        under the all-present coordination as it was.

        `committed_attacker` is arrival-WEIGHTED - a probability-weighted
        mean, not a bound - and the label above it read "if all march".
        Measured on the shipped board: the panel printed "78,676 if all
        march" and the resolver reached 84,266 with one of the four
        candidates ABSENT.

        Two causes, and the row names only the first. The second is the
        sovereign aura: `sovereign_presence` is stamped on every participant
        at RESOLVE time only, so at preview time every joiner is under-priced
        by the Emperor's +10% - in the same panel that already prints "every
        corps on this field fights +10% harder, if he marches". The row's own
        prescribed fix (`expected_at=None` alone) prints 90,172 against a
        reachable 96,789, which is the same defect one layer up.

        A NEW KEY. `committed_strength` is NOT display-only -
        `objection_v2.muster_gate_arms` reads the `odds_band` derived from it,
        which is the CA9-row-2 attack-confirm gate - so the figure must not
        move. The ceiling rides beside it. S14E-12: "if all march" is the
        most the resolver can reach - a corps that cannot arrive is not in
        it."""
        _reachable = self._reachable_joiners(
            marshal, will_join_marshals, world, battle_region)
        ceiling_attacker = committed_attacker
        if not _reachable:
            return ceiling_attacker
        with self._priced_coordination(marshal, will_join_marshals,
                                       enemy_marshal, defender_joining, world,
                                       battle_region):
            _saved = {m.name: getattr(m, "sovereign_presence", 0.0)
                      for m in [marshal] + _reachable}
            try:
                _aura = 0.0
                from backend.models.authority import sovereign_aura_strength
                for m in [marshal] + _reachable:
                    if getattr(m, "is_sovereign", False):
                        _aura = sovereign_aura_strength(world, m.nation)
                        break
                for m in [marshal] + _reachable:
                    m.sovereign_presence = _aura
                ceiling_attacker = self._committed_reinforcement_strength(
                    marshal, _reachable, world)
            finally:
                for m in [marshal] + _reachable:
                    if m.name in _saved:
                        m.sovereign_presence = _saved[m.name]
        return ceiling_attacker

    def _spread_of_outcome_set(self, outcome_set) -> Optional[Dict]:
        """S14E-12: {"floor", "bad_day"} (committed strength, the lead's own
        men excluded; `bad_day` None when withheld) read off the outcome set,
        or None when there is none."""
        if outcome_set is None:
            return None
        outcomes = outcome_set["outcomes"]
        if outcome_set.get("hours"):
            # §15.5.7: the least and the bad day are days, not means — each
            # arrival outcome opened into its last-hour states.
            outcomes = [state for (p, v), hour in zip(outcomes,
                                                      outcome_set["hours"])
                        for state in self._hour_states(p, v, hour)]
        floor, bad_day = self._outcome_spread(outcomes,
                                              MUSTER_BAD_DAY_CHANCE)
        return {"floor": floor,
                "bad_day": None if outcome_set["withheld"] else bad_day}

    def _spread_of_the_certain(self, marshal, joiners, enemy_marshal, enemy_joiners,
                               world, battle_region) -> Optional[Dict]:
        """§15.5.7, the review (lane 2): the least and the bad day of a
        muster in which nobody's ARRIVAL is in doubt. Such a muster has no
        outcome set (`_muster_outcome_set` is None: the one stamp is its exact
        mean, for a court's lead as for the player's) — and yet a corps sure
        to come may come at the last hour with three quarters of his weight,
        so the header's "expect about N" stood over no least. Read off the
        hour states of the ONE outcome there is, under its own stamp. A
        player surface only (the caller's gate): no price a court reads
        passes through here. None with the seam down, where nobody can be
        late, or where a corps' arrival IS in doubt (the outcome set's own
        spread tells that muster)."""
        if not (THE_MUSTER_STATES_ITS_SPREAD and joiners
                and the_last_hour_brings_three_quarters()):
            return None
        certain, uncertain = self._arrival_roster(marshal, joiners, world, battle_region)
        if uncertain or not certain:
            return None
        last_hour = self._last_hour_chances(marshal, certain, world, battle_region)
        if not last_hour:
            return None
        enemy_team = self._reachable_joiners(
            enemy_marshal, enemy_joiners, world, battle_region, active=True)
        with self._priced_coordination(marshal, certain, enemy_marshal, enemy_team,
                                       world, battle_region):
            committed, hour = self._outcome_committed(marshal, certain, world, last_hour)
        if hour is None:
            return None
        floor, bad_day = self._outcome_spread(
            self._hour_states(1.0, committed, hour), MUSTER_BAD_DAY_CHANCE)
        return {"floor": floor, "bad_day": bad_day}

    def _muster_spread(self, marshal, joiners, enemy_marshal, enemy_joiners,
                       world, battle_region) -> Optional[Dict]:
        """S14E-12: the floor and a bad day, exact over the joiners' outcome
        set (`_muster_outcome_set`)."""
        return self._spread_of_outcome_set(self._muster_outcome_set(
            marshal, joiners, enemy_marshal, enemy_joiners, world, battle_region))

    def _defender_reinforcement_notes(self, enemy_marshal, defender_joining,
                                      committed_defender, battle_region, world,
                                      nation) -> tuple:
        """(reinforcement_note, unscouted_note) - the defender's side as the
        player may be told it. Lifted whole from `_build_muster_preview` at
        S14f part 2 (its 500-line ratchet).

        The hedge row, fog-honest: it names only corps the player can
        already SEE, and says "at least", because the band may be counting
        more than that. A subset of the truth is never a leak and never a
        lie.

        S14E-17: the band folds the defender's muster as GROUND TRUTH
        (CA9-F1: a safety gate on the player's own marshal, not intel
        surfaced), so when it weighs a force (`committed_defender > 0`) and
        not one of his joiners is in view, the hedge row is silent while the
        verdict still leans on men the player has not seen - he read
        'unfavorable' beside a defender he had scouted at 2.5 to 1. The
        second note names the GAP, never who or how many. Player-only."""
        visible_names = {
            m.name for m in world.get_visible_enemies(nation)
        } if hasattr(world, "get_visible_enemies") else set()
        seen_joining = [m for m in defender_joining if m.name in visible_names]
        defender_note = ""
        if seen_joining:
            corps = "corps" if len(seen_joining) == 1 else "corps"
            # RS-26 (SR-6b, Oct 2 2026): "ArchdukeCharles does not stand
            # alone" — the display name, never the roster key.
            defender_note = (
                f"{humanize_entity_name(enemy_marshal.name)} does not stand alone: at least "
                f"{len(seen_joining)} enemy {corps} within reach of "
                f"{battle_region} would march to him."
            )
            # SR-7d DC-3b (DOCTRINES_SPEC §4): the enemy's arrival flaw on his
            # reinforcement line — "slow to concentrate" / "the Hofkriegsrat".
            from backend.game_logic.doctrines import active_clause as _dc_active
            _enemy_flaw = _dc_active(world, enemy_marshal.nation, "arrival_bar")
            if _enemy_flaw and int(_enemy_flaw[1].get("value", 0) or 0) > 0:
                defender_note += (
                    f" Their columns gather slowly — {_enemy_flaw[1].get('name')}: "
                    f"the bar {int(_enemy_flaw[1]['value'])} higher.")
        return defender_note, self._unscouted_force_note(
            defender_joining, committed_defender, seen_joining, battle_region,
            world, nation)

    @staticmethod
    def _unscouted_provinces_round(battle_region, world) -> list:
        """S14G-14 (Pre-Deploy S14h part 2, October 26, 2026): the provinces
        round the battle (the field itself, and every province the defender's
        muster is drawn from - `_defender_muster`'s own adjacency) whose
        intel the player holds below PARTIAL, in map order (the codebase's
        "MAP order" is the sorted order, `get_live_visible_enemies`). Public
        map adjacency and the player's own intel, so it is fog-legal: it names
        no army, no size and not the province that holds one."""
        from backend.models.intel import PARTIAL
        if not battle_region:
            return []
        region = world.get_region(battle_region)
        ring = set(region.adjacent_regions) if region else set()
        ring.add(battle_region)
        return sorted(r for r in ring if r
                      and not world.get_region_intel(r).visibility_at_least(PARTIAL))

    @staticmethod
    def _unscouted_force_note(defender_joining, committed_defender, seen_joining,
                              battle_region, world, nation) -> str:
        """S14E-17: the one line for a band that weighs a force the player has
        not scouted - '' when the band weighs no joiner, when any joiner of
        the defender's is in view (the hedge row speaks then), or when the
        lead is not the player's. `seen_joining=None` reads the player's view
        here (the callers that did not already).

        S14G-14 (the ruling S14G-D4, October 26, 2026): the line NAMES the
        unscouted provinces round the battle - "scout Carniola and Styria" -
        where it said "scout the provinces round it" and left the player to
        guess which; the old words stand only where no province can be named.
        The second line (the odds on the men in view) is
        `_in_view_reading`'s."""
        if (not defender_joining or committed_defender <= 0
                or nation != getattr(world, "player_nation", None)):
            return ""
        if seen_joining is None:
            visible = {m.name for m in world.get_visible_enemies(nation)}
            seen_joining = [m for m in defender_joining if m.name in visible]
        if seen_joining:
            return ""
        named = CombatExecutor._unscouted_provinces_round(battle_region, world)
        if not named:
            return (f"The band weighs a force of his you have not scouted "
                    f"within reach of {battle_region} — scout the provinces "
                    f"round it.")
        from backend.game_logic.battle_report import _join_names
        return (f"The band weighs a force of his you have not scouted — "
                f"scout {_join_names(named)}.")

    def _muster_joiners(self, marshal, battle_region, world) -> list:
        """S14G-14: the attacker's WILL JOIN list for a reading made without
        the preview - `muster_odds`'s own loop (the same ladder, the same
        adjacency), for the callers that hold no preview."""
        region = world.get_region(battle_region)
        adjacent = set(region.adjacent_regions) if region else set()
        joining = []
        for m in world.marshals.values():
            if (m.nation != marshal.nation or m.name == marshal.name
                    or m.strength <= 0):
                continue
            if m.location != battle_region and m.location not in adjacent:
                continue
            will_join, _code = self._muster_reason(
                m, marshal, battle_region, marshal.nation, world)
            if will_join:
                joining.append(m)
        return joining

    def _in_view_reading(self, marshal, enemy_marshal, world, joining=None) -> str:
        """S14G-14 with its ruling S14G-D4 (Pre-Deploy S14h part 2, October 26,
        2026): the SECOND line of the fog-honest note - the band on the men IN
        VIEW alone. "what if Massena attacks Archduke John" read
        'unfavorable' for 42,000 against 20,000 because `_muster_band` folds
        the defender's committed term from ground truth (Archduke Charles at
        unscouted Carniola) and the note said only that a force was weighed:
        no province, no figure, and no way to check the verdict. The cure for
        a verdict the player cannot check is to let him check it - "On the men
        in view alone the odds read 'favorable' (42,000 against 20,000 men)."

        It is `_muster_band`'s own arithmetic (`seen_only`: the defender's
        joiners the player can see, the unscouted dropped) read through
        `odds_reading_of_ratio`'s words, so the two readings cannot drift;
        the gate keeps the TRUE reading (`muster_odds` is untouched). The
        figures are the player's own: his lead's committed strength ("about"
        where joiners lift it) and the foe through `_fog_banded_strength` -
        exact at FULL, his band at PARTIAL. '' when the lead is not the
        player's or the foe is not in his view (a reading on men he cannot
        see would leak the foe's strength). `enemy_marshal` is the man who
        will stand in the battle (`answering_defender`); `joining` None reads
        the attacker's muster here."""
        from backend.game_logic.intel_surfaces import in_sight
        nation = marshal.nation
        if (nation != getattr(world, "player_nation", None)
                or not in_sight(world, nation, enemy_marshal)):
            return ""
        foe = self._fog_banded_strength(enemy_marshal, world)
        if foe == "strength unknown":
            return ""
        battle_region = enemy_marshal.location
        if joining is None:
            joining = self._muster_joiners(marshal, battle_region, world)
        seen = {m.name for m in world.get_visible_enemies(nation)}
        terms = self._muster_band(marshal, enemy_marshal, world,
                                  {"world": world}, joining, battle_region,
                                  seen_only=seen)
        committed = float(terms["committed_attacker"])
        ours = f"{'about ' if committed > 0 else ''}{int(marshal.strength + committed):,}"
        theirs = foe if foe.endswith(" men") else f"a {foe}"
        return (f"On the men in view alone the odds read '{terms['band']}' "
                f"({ours} against {theirs}).")

    def _unscouted_note_for(self, marshal, enemy, world) -> str:
        """S14E-17's line for a reading made WITHOUT the muster preview (the
        staff's bad-odds addendum; any surface that speaks `muster_odds`'s
        band): the defender who would stand in the battle, his muster read
        off the same ladder, the player's view the same.

        S14G-14 / S14G-D4: and the second line behind it - the odds on the
        men in view alone (`_in_view_reading`) - so every prose carrier (the
        bad-odds modal, the contact ask, the autonomous-attack refusal and
        the petition ask in `jealousy.py`) speaks both readings from this one
        door (S14G-X57: the staff's addendum, the contact ask and the
        order quote; S14G-X58: the autonomous-attack refusal beat). '' where
        the note is: the AI's marshals never reach the reading."""
        foe = answering_defender(world, enemy)
        joining, committed = self._defender_muster(foe, world)
        note = self._unscouted_force_note(joining, committed, None, foe.location,
                                          world, marshal.nation)
        if not note:
            return ""
        in_view = self._in_view_reading(marshal, foe, world)
        return f"{note} {in_view}" if in_view else note

    def _bad_odds_muster_note(self, marshal, enemy, world) -> str:
        """PC-8 (quiet-France played campaign, Aug 3 2026): the staff's
        addendum to a delegation-inferred bad-odds warning.

        The CR-5 gate prices the acting marshal's SOLO strength, and that is
        correct and stays: it is *his* reading of *his* corps against a dug-in
        enemy, and re-pricing it on the joint force flips the canonical case
        from unfavorable to favorable (solo ratio 0.6705 → joint 1.0297) and
        breaks the pin that makes the gate reachable at all. What was wrong is
        that the modal then said "in greater strength" and stopped — while on
        `press on` the muster committed two more corps and the battle was
        fought at ~68k against 52k. The player was deciding without the one
        fact that decided it.

        So the marshal's read is left alone and Berthier appends what the
        marshal cannot see: who will march, and the figure they make together.
        Reads the SAME muster ladder the attack path's preview does
        (`_muster_reason` → `_committed_reinforcement_strength`), so the two
        surfaces cannot drift. Returns "" when nobody would answer.

        Player-nation only — the muster preview's own call site carries the
        same guard (`marshal.nation == world.player_nation`), and this is
        copy on a modal only the player ever sees.
        """
        if world is None:
            return ""
        if marshal.nation != getattr(world, "player_nation", "France"):
            return ""
        battle_region = enemy.location
        region = world.get_region(battle_region)
        adjacent = set(region.adjacent_regions) if region else set()
        will_join = []
        for m in world.marshals.values():
            if (m.nation != marshal.nation or m.name == marshal.name
                    or m.strength <= 0):
                continue
            if m.location != battle_region and m.location not in adjacent:
                continue
            joins, _code = self._muster_reason(
                m, marshal, battle_region, marshal.nation, world)
            # A5, the third caller. This note NAMES the men who "would
            # answer the guns" and then prints a joint figure that already
            # excludes anyone contributing zero — so a marshal withholding
            # over a grievance was named in the promise and absent from the
            # arithmetic, on the CR-5 bad-odds modal. Names and figure now
            # come from the same predicate.
            # S14E-12 (the sweep of the muster's WILL JOIN): a corps whose
            # arrival odds are exactly nothing does not "answer the guns".
            if (joins and self._pair_contribution_scale(marshal, m) > 0.0
                    and not (A_CORPS_THAT_CANNOT_ARRIVE_IS_NOT_PRESENT
                             and self._cannot_arrive(marshal, m, world,
                                                     battle_region))):
                will_join.append(m)
        if not will_join:
            return ""
        # PT-A2: the third preview surface, weighted like the other two —
        # SFR-D4: and priced like them, off the muster's own reading.
        reading = staff_muster_reading(self, marshal, enemy, world)
        committed = reading["committed"]
        if committed <= 0:
            return ""
        # Same prose form the coordination observations use — one source for
        # "A", "A and B", "A, B and C". RR4-X3: by the men's printed names.
        from backend.game_logic.battle_report import _join_names
        names = _join_names([humanize_entity_name(m.name) for m in will_join])
        joint = int(marshal.strength + committed)
        # ════════════════════════════════════════════════════════════════
        # CA8-4 (creative audit, Aug 4 2026): this is the game's FIRST
        # modal, and it inverted its own meaning. It read
        #   "...would answer the guns — 82,072 in all, against 24,000 of
        #    Ney's own."
        # Read cold, "against" says the ENEMY has 82,072 — and the
        # preceding clause, the marshal's own "Mack stands dug in and in
        # greater strength", confirms the misreading. Both numbers were
        # French, and Mack's was never printed at all.
        #
        # The readable form already existed one surface away — the muster
        # preview's "Massena (21,606; 48,765 with the muster committed) vs
        # ArchdukeJohn (16,543 men)". This now uses it, and takes the
        # enemy figure through the SAME fog-banded helper the preview does,
        # so a fogged enemy reads as its band and never as a leak.
        # ════════════════════════════════════════════════════════════════
        target_display = self._fog_banded_strength(enemy, world)
        band = reading.get("band")
        weighed = (f" — weighed together, the balance of force looks {band}"
                   if band else "")
        # S14E-X-B1 (the sweep of S14E-17): this word on the band folds the
        # defender's muster as ground truth too - when he has men the player
        # has not scouted, the same gap-naming line follows it.
        unscouted = self._unscouted_note_for(marshal, enemy, world) if band else ""
        unscouted = f" {unscouted}" if unscouted else ""
        return (f" Berthier adds: {names} would answer the guns — "
                f"{humanize_entity_name(marshal.name)} {int(marshal.strength):,}, "
                f"{joint:,} with the muster committed, against "
                f"{humanize_entity_name(enemy.name)} ({target_display}){weighed}."
                f"{unscouted}")

    def _contact_muster_note(self, marshal, enemy, world) -> str:
        """S14E-1 / S14E-X2 (Pre-Deploy S14f part 1, October 24, 2026): the
        muster SHOWN on a first-step contact ask — `_bad_odds_muster_note`
        when anyone would answer the guns, else Berthier's solo figure, so
        the ask never stands on the marshal's word alone ("I can take him"
        with no number beside it). Player-nation only, like its source;
        the enemy's figure through the one fog-banded helper."""
        note = self._bad_odds_muster_note(marshal, enemy, world)
        if note:
            return note
        if world is None or marshal.nation != getattr(world, "player_nation", "France"):
            return ""
        return (f" Berthier adds: {humanize_entity_name(marshal.name)} "
                f"{int(marshal.strength):,} against "
                f"{humanize_entity_name(enemy.name)} "
                f"({self._fog_banded_strength(enemy, world)}) — no other corps "
                f"stands within reach.")

    @staticmethod
    def _fog_banded_strength(enemy_marshal, world) -> str:
        """Player-honest strength display for an enemy marshal.

        FULL visibility gives the exact count; anything less gives the
        intel band ("substantial force"), and no intel at all gives
        "strength unknown". Single source (CA8-4) so the bad-odds
        interrupt and the muster preview cannot drift or leak.

        RR6-X10 (RR6-X3's sweep): a man IN SIGHT below FULL carries his own
        band — the desk's and the map's figure under the one sighting rule —
        where the province's snapshot predates him (it read "strength unknown"
        over a corps the map drew and the desk banded).
        """
        from backend.models.intel import FULL, get_strength_band
        intel = world.intel.get(enemy_marshal.location) if world else None
        if intel is None:
            return "strength unknown"
        if intel.visibility == FULL:
            return f"{int(enemy_marshal.strength):,} men"
        from backend.game_logic.intel_surfaces import in_sight
        if in_sight(world, getattr(world, "player_nation", ""), enemy_marshal):
            return get_strength_band(int(enemy_marshal.strength))
        for km in intel.known_marshals:
            if km.get("name") == enemy_marshal.name and km.get("band"):
                return km["band"]
        if intel.strength_band and intel.strength_band != "no forces":
            return intel.strength_band
        return "strength unknown"

    @staticmethod
    def _muster_alarm_note(world, marshal, battle_region) -> str:
        """S14G-M3 (Pre-Deploy S14h part 2, October 26, 2026): `A win here adds
        +3 to Europe's alarm (+5 more if decisive; none on your own soil) -
        now 84/100.` The two figures are the post-combat pipeline's own
        constants (`BATTLE_WIN_ALARM`, `DECISIVE_VICTORY_ALARM` - the
        pipeline's `add_threat` calls read them), the field's rule is the
        pipeline's own predicate (`battle_win_on_own_soil`: a win on ground
        the victor holds adds nothing), the standing is the figure the top
        bar shows (`coalition.displayed_threat`). "" for the Europe board
        alone, for the player's own attack alone (the AI's muster is no
        surface), and for a field that is our own soil (no alarm to name).
        PURE."""
        if getattr(world, "sovereign_map", "legacy") != "europe":
            return ""
        if marshal is None or marshal.nation != getattr(world, "player_nation", None):
            return ""
        if battle_win_on_own_soil(world, battle_region, marshal.nation):
            return ""
        from backend.game_logic.coalition import displayed_threat
        return (f"A win here adds +{BATTLE_WIN_ALARM} to Europe's alarm "
                f"(+{DECISIVE_VICTORY_ALARM} more if decisive; none on your own "
                f"soil) — now {int(displayed_threat(world))}/100.")

    def _format_muster_lines(self, preview) -> str:
        """Compact text render of the muster block (1 line per marshal)."""
        # PT-D1: the odds band is priced on the COMMITTED joint force
        # (CO-2), so when reinforcers commit, the header must name that
        # figure — otherwise "looks favorable" beside a weaker solo count
        # reads as a contradiction with the personality line's solo frame.
        attacker_display = f"{preview['attacker']['strength']:,}"
        committed = int(preview['attacker'].get(
            'committed_strength', preview['attacker']['strength']))
        if committed > preview['attacker']['strength']:
            # CA9-F1: "if all march" — the committed figure is what the
            # muster ladder says WILL happen, not what has happened. The
            # unqualified number read as a promise; the played campaign
            # fought Franconia at 18,101 under a preview of 54,408.
            # VP-R1 (a): the figure is the arrival-WEIGHTED expectation
            # (PT-A2), so say so — "if all march" is the CEILING's label
            # now, below. The P1 probe: 74 of 74 within 20% of the mean.
            attacker_display += (
                f"; expect about {committed:,} with the corps likely "
                f"to arrive")
            # FA-61: and what it is NOT. The figure above is
            # arrival-weighted and omits the sovereign aura, so the resolver
            # can exceed it — measured, 84,266 resolved against 78,676
            # printed, with a candidate absent. The ceiling is appended only
            # when the key is present and higher: the three pins on this
            # phrase hand-build a preview without it, and an additive clause
            # is what keeps them green.
            ceiling = int(preview['attacker'].get('ceiling_strength', 0))
            if ceiling > committed:
                attacker_display += f", up to {ceiling:,} if all march"
            # S14E-12: the mean of a lumpy outcome, with its floor and a bad
            # day - exact over the same per-corps odds. Appended after the
            # ceiling clause, so every pinned phrase above is untouched.
            floor = preview['attacker'].get('floor_strength')
            if floor is not None and int(floor) < committed:
                floor = int(floor)
                attacker_display += f"; certain {floor:,}"
                bad_day = preview['attacker'].get('bad_day_strength')
                if bad_day is not None:
                    bad_day = int(bad_day)
                    if bad_day <= floor:
                        attacker_display += (
                            ", and a bad day (1 in 10) is no better")
                    elif bad_day < committed:
                        attacker_display += (
                            f"; a bad day (1 in 10) {bad_day:,}")
        # LV-2 (row EP F2): the header names the men, not their roster keys
        # ("vs ArchdukeJohn (substantial force)" was the muster's own leak;
        # the same NPC-12 class the scout report and the covering lines had).
        lines = [
            f"MUSTER — {humanize_entity_name(preview['attacker']['name'])} "
            f"({attacker_display}) vs "
            f"{humanize_entity_name(preview['target']['name'])} "
            f"({preview['target']['strength_display']})"
            + ((f", the line in front of {preview['target']['covering']}'s guns,"
                if preview['target'].get('cover') == "guns" else
                f", covering {preview['target']['covering']}'s retreat,")
               if preview['target'].get('covering') else "")
            + f" at {preview['target']['location']} — the balance of force looks "
            f"{preview['odds_band']}"
            + (f" — {preview['odds_note']}" if preview.get("odds_note") else "")
            + "."
        ]
        for row in preview["rows"]:
            verdict = "WILL JOIN" if row["will_join"] else "WILL NOT"
            # S14E-12: odds of exactly nothing are not a promise to join.
            if row["will_join"] and row.get("cannot_arrive"):
                verdict = "CANNOT ARRIVE"
            line = f"  {verdict} — {row['marshal']}: {row['reason_display']}"
            if row.get("standing_order_hint"):
                line += f" {row['standing_order_hint']}"
            # A5: the quarrel that is deleting a corps from the odds gets
            # named on the one screen the player reads before committing.
            if row.get("withholds"):
                line += f" {row['withholds']}"
            # VP-R1 (a): and his odds of getting there at all.
            if row.get("arrival_note"):
                line += f" {row['arrival_note']}"
            # DDB-14: and where he stands when it is over.
            if row.get("stands_after"):
                line += f" {row['stands_after']}"
            lines.append(line)
        # §15.5.7 (row BA, BA-4): the last hour, said once where a corps of
        # the muster may come up at it (the player's own rows only — the
        # line's presence says nothing of the enemy's).
        if any(row.get("will_join") and int(row.get("last_hour_odds", 0) or 0) > 0
               for row in preview["rows"]):
            lines.append(f"  {LAST_HOUR_MUSTER_LINE}")
        if preview["target"].get("reinforcement_note"):
            lines.append(f"  {preview['target']['reinforcement_note']}")
        # S14E-17: and where the band weighs a force the player has not
        # scouted, the line that names the gap (never who or how many).
        if preview["target"].get("unscouted_note"):
            lines.append(f"  {preview['target']['unscouted_note']}")
            # S14G-14 (Pre-Deploy S14h part 2, October 26, 2026) / S14G-D4:
            # and, on the next line, the band on the men in view alone - the
            # verdict the player can check.
            if preview["target"].get("in_view_note"):
                lines.append(f"  {preview['target']['in_view_note']}")
        # NP-V (adversarial review): `presence_note` was written under a
        # comment reading "shown = applied" and pinned by a test that
        # asserted the PRODUCER'S DICT — and no formatter and no `.gd`
        # ever read it, so the one surface the player commits from never
        # said the Emperor was on the field. This is the render.
        if preview.get("presence_note"):
            lines.append(f"  {preview['presence_note']}")
        # SR-4a (AAR-32): what weighs on the band besides the men.
        if preview.get("posture_note"):
            lines.append(f"  {preview['posture_note']}")
        # WO slice 8: the price and the G3 design sentence — rendered, not
        # just produced (the NP-V lesson three comments up). `.get()`
        # because two test fixtures build literal preview dicts without
        # these keys, and older callers may too.
        if preview.get("supply_note"):
            lines.append(f"  {preview['supply_note']}")
        if preview.get("materiel_note"):
            lines.append(f"  {preview['materiel_note']}")
        # S14E-2: and the campaign pay the corps standing there will draw.
        if preview.get("campaign_note"):
            lines.append(f"  {preview['campaign_note']}")
        # S14G-M3: and the alarm a win adds to Europe's (after the campaign
        # note - S14E-2 pins that note on the line right after Materiel).
        if preview.get("alarm_note"):
            lines.append(f"  {preview['alarm_note']}")
        if preview.get("province_fights_note"):
            lines.append(f"  {preview['province_fights_note']}")
        if preview.get("shared_casualty_note"):
            lines.append(f"  {preview['shared_casualty_note']}")
        if preview.get("hint"):
            lines.append(f"  ({preview['hint']})")
        return "\n".join(lines)

    # ══════════════════════════════════════════════════════════════════
    # PT-A2 — arrival is a ROLL, and the preview must price it as one.
    #
    # `_ARRIVAL_VARIANCE` is the half-width of the uniform jitter added to
    # every arrival score. Naming it is what lets the preview compute the
    # probability of the roll the resolver will make, from the SAME
    # deterministic sum — shown equals applied by construction.
    # ══════════════════════════════════════════════════════════════════
    _ARRIVAL_VARIANCE = 8          # random.randint(-8, +8): 17 outcomes
    _ARRIVAL_FUMBLE_ABOVE = 80     # scores above this carry the 5% fumble
    _ARRIVAL_FUMBLE_CHANCE = 0.05
    # VP-R1 (a): the DEPARTING-terrain penalty (MULTI_MARSHAL_SPEC §7) as ONE
    # table, read by the score and by the row that explains it. Values
    # unchanged from the local dict `_arrival_deterministic` used to hold.
    _ARRIVAL_TERRAIN_PENALTY = {
        "plains": 0, "forest": -10, "hills": -5,
        "mountains": -20, "urban": 0, "river_crossing": -5,
    }

    def _arrival_threshold(self, reinforcing_marshal, primary_combatant,
                           battle_region, world, assume_order=None,
                           with_doctrine: bool = True) -> int:
        """The A-I4 variable threshold, as ONE source.

        A written order is worth +15 effective: +10 on the score (the
        SUPPORT bonus) and −5 here. Extracted so the muster preview reads
        the same number the resolver compares against.

        SR-7d DC-0 (DOCTRINES_SPEC RV-1): the resolver's inline bar and the
        odds row's hard-coded 60 both call THIS now — `assume_order` forces
        the written-order bar (the with-support odds), None derives it. The
        court's arrival clause moves the BAR, never the score, so the 5%
        fumble is judged on the unmodified roll and a strength can never
        lower the odds it names (T7). RV-2's exemption lives in
        `doctrines.arrival_bar_shift`, so every reader inherits it;
        `with_doctrine=False` is the unshifted bar the resolver compares
        against to name a doctrine-decided arrival or no-show (RV-16).
        """
        if assume_order is None:
            order = getattr(reinforcing_marshal, 'strategic_order', None)
            has_explicit_order = False
            if order is not None:
                if (order.command_type == "SUPPORT"
                        and order.target == primary_combatant.name):
                    has_explicit_order = True
                elif order.command_type == "PURSUE":
                    pursue_tgt = world.marshals.get(order.target)
                    if pursue_tgt and pursue_tgt.location == battle_region:
                        has_explicit_order = True
        else:
            has_explicit_order = bool(assume_order)
        base = 60 if has_explicit_order else 65
        if not with_doctrine or world is None:
            return base
        from backend.game_logic.doctrines import arrival_bar_shift
        shift, _name = arrival_bar_shift(world, reinforcing_marshal, primary_combatant)
        return int(base + shift)

    def _order_lever(self, lead, m, battle_region, beside, world, will_join, code):
        """BA2-X7: what `'<m>, support <lead>'` would DELIVER to this battle —
        `order_quotes.what_the_order_delivers`, the reading the plan's chips
        are held to — for the two sentences that name that order. None where
        no such sentence is said (a corps on the field, one already ordered,
        a reason no order answers), for a court's own muster, and with the
        rule off: the sentences then read as they did. PURE."""
        if not the_muster_names_only_an_order_that_brings():
            return None
        if lead.nation != getattr(world, "player_nation", None):
            return None
        if code == "has_support_order" or m.location == battle_region:
            return None
        from backend.commands import order_quotes as _quotes
        if not will_join and code not in _quotes.BROUGHT_BY_AN_ORDER:
            return None
        try:
            odds_now = (int(self._arrival_odds_row(lead, m, battle_region, world, code)
                            .get("arrival_odds", 0)) if will_join else -1)
            return _quotes.what_the_order_delivers(
                world, lead, m, battle_region, set(beside or ()), self,
                bool(will_join), odds_now)
        except Exception as exc:
            _errors.report(exc, "combat_executor._order_lever: order_quotes.what_the_order_delivers")
            return None

    def _arrival_odds_row(self, lead, m, battle_region, world, code, lever=None) -> dict:
        """VP-R1 (a): one WILL JOIN row's arrival odds, in the words the
        player reads and the numbers the resolver rolls.

        BA2-X7: `lever` (`_order_lever`) is what the order the note would name
        actually delivers; with it in hand "order '…' and it rises to about
        N%" is said only where the order brings him, and N is his odds from
        where its first march leaves him. None: the note as it was. The
        NUMBERS returned never read it.

        `arrival_odds` is P(arrive) × 100 off the SAME deterministic sum,
        threshold and jitter as `_calculate_reinforcements` (shown = applied by
        construction — `_expected_arrival_weight` is what prices him into
        `committed_strength`). `arrival_odds_with_support` is the same roll
        under a written SUPPORT order (+10, threshold 60); the note names
        that lever only when it would help and he is not already under one.
        The departing terrain is named when it is the thing dragging him
        down, because "he will not make it" without a cause reads as a
        slur on the man."""
        det = self._arrival_deterministic(m, lead, world)
        thr = self._arrival_threshold(m, lead, battle_region, world)
        p = self._arrival_probability(det, thr)
        # SR-7d RV-1: the with-support odds read the SAME bar source
        # (assume_order=True) — byte-identical 60 with the lever down.
        p_support = self._arrival_probability(
            det + 10, self._arrival_threshold(m, lead, battle_region, world,
                                              assume_order=True))
        pct = int(round(p * 100))
        pct_support = int(round(p_support * 100))
        dep = world.get_region(m.location) if world else None
        terrain = getattr(dep, "terrain", "plains") if dep else "plains"
        cause = ""
        if self._ARRIVAL_TERRAIN_PENALTY.get(terrain, 0) < 0:
            cause = f" from the {terrain} at {m.location}"
        if pct <= 0:
            note = f"— he will NOT make it{cause} in time"
        elif p < 0.35:
            note = f"— unlikely to make it{cause} in time (about {pct}%)"
        elif p < 0.7:
            note = f"— may make it{cause} in time (about {pct}%)"
        else:
            note = f"— likely to make it in time (about {pct}%)"
        if lever is not None:
            # BA2-X7: only an order that BRINGS him is named, at the odds its
            # first march leaves him with; else where it would march him.
            if lever.get("brings") and int(lever.get("odds_with", 0)) >= pct + 15:
                note += (f"; order '{m.name}, support {lead.name}' and it "
                         f"rises to about {int(lever['odds_with'])}%")
            elif not lever.get("brings") and pct_support >= pct + 15:
                _instead = _order_would_not_bring(m, lead, lever)
                note += ("; " + _instead[2:]) if _instead else ""
        elif (code != "has_support_order" and pct_support >= pct + 15):
            note += (f"; order '{m.name}, support {lead.name}' and it "
                     f"rises to about {pct_support}%")
        # SR-7d DC-3b (DOCTRINES_SPEC §4): the muster row names the doctrine
        # that moved his bar — "the corps system lowers the bar".
        from backend.game_logic.doctrines import arrival_bar_shift
        _shift, _dname = arrival_bar_shift(world, m, lead)
        if _shift < 0:
            note += f" ({_dname} lowers the bar by {-_shift})"
        elif _shift > 0:
            note += f" ({_dname} raises the bar by {_shift})"
        row = {"arrival_odds": pct,
               "arrival_odds_with_support": pct_support,
               "arrival_note": note}
        # §15.5.7 (row BA, BA-4): how much of that chance is an arrival at
        # the last hour, when he brings three quarters of his weight — the
        # formatter says the rule once, under the rows it bears on.
        late = int(round(p * self._last_hour_chance(lead, m, world,
                                                    battle_region) * 100))
        # The review, lane 2: not for a corps that brings NOTHING (a grievance,
        # a hostile pair) — three-quarters of no weight is in no figure, and
        # the resolver's own telling skips him (`_cut_by_the_last_hour`).
        if late > 0 and self._pair_contribution_scale(lead, m) > 0:
            row["last_hour_odds"] = late
        return row

    def _arrival_probability(self, deterministic: int, threshold: int) -> float:
        """P(this reinforcer actually arrives), over the jitter alone.

        The resolver arrives on ``score > threshold`` with
        ``score = deterministic + randint(-v, +v)``, then fumbles 5% of the
        time when ``score > 80``. Both are folded in here, exactly, rather
        than approximated — the whole point of PT-A2 is that the preview
        stops rounding a roll up to a certainty.
        """
        v = self._ARRIVAL_VARIANCE
        outcomes = 2 * v + 1
        total = 0.0
        for jitter in range(-v, v + 1):
            score = deterministic + jitter
            if score <= threshold:
                continue
            total += (1.0 - self._ARRIVAL_FUMBLE_CHANCE
                      if score > self._ARRIVAL_FUMBLE_ABOVE else 1.0)
        return total / outcomes

    def _expected_arrival_weight(self, lead, reinforcer, world,
                                 battle_region) -> float:
        """How much of a reinforcer's weight the PREVIEW should promise.

        Three cases, each read off what the resolver actually does:

        * already on the field -> 1.0. He makes no march and no roll.
        * otherwise -> the probability of his arrival roll — a gun too
          (SF7-X2). An arriving gun is appended to
          `artillery_reinforced_adjacent` and never relocates, so he never
          enters `_get_casualty_participants`; but the resolver's Gate-4
          block then appends him to the participants, and the committed
          term sums him WHOLE. The old branch here priced him at 0.0 on the
          claim that he contributed nothing — measured false (Lannes as a
          gun corps, every promised corps arriving: expected 54,544 against
          84,266 massed). He rolls the same die as any reinforcer. No
          artillery marshal is authored on the 1805 board, but six sit in
          `marshal_pool`, so this is reachable in a real campaign. Lever
          `AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL` down: 0.0, as before.

        §15.5.7 (row BA, BA-4): the WEIGHT, which is no longer the chance. A
        roll won by five points or fewer brings three quarters of his weight,
        so the one-stamp mean (`_committed_reinforcement_strength(...,
        expected_at=)`) reads `_arrival_weight` here; the CHANCE he arrives —
        what the row prints and the outcome sets roll — is `_arrival_chance`.
        With the seam down the two are one number.
        """
        return self._arrival_term(lead, reinforcer, world, battle_region,
                                  self._arrival_weight)

    def _arrival_chance(self, lead, reinforcer, world, battle_region) -> float:
        """§15.5.7 (row BA, BA-4): the chance this corps is on the field —
        `_expected_arrival_weight`'s three cases with the roll read as a
        CHANCE (`_arrival_probability`), not weighed by the hour he comes at.
        What the muster's row prints and what the outcome sets roll; with the
        seam down the two are one number, as they were."""
        return self._arrival_term(lead, reinforcer, world, battle_region,
                                  self._arrival_probability)

    def _last_hour_chance(self, lead, reinforcer, world, battle_region) -> float:
        """§15.5.7: GIVEN that he arrives, the chance it is at the last hour
        (his roll won by `LAST_HOUR_MARGIN` points or fewer). 0.0 for a corps
        on the field (he makes no roll), a gun the lever leaves out, a corps
        that cannot arrive, and with the seam down; exactly 1.0 where every
        roll that brings him is a last-hour one."""
        if (not the_last_hour_brings_three_quarters()
                or getattr(reinforcer, "location", None) == battle_region
                or (getattr(reinforcer, "artillery", False)
                    and not AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL)):
            return 0.0
        arrives, late = self._arrival_walk(
            self._arrival_deterministic(reinforcer, lead, world),
            self._arrival_threshold(reinforcer, lead, battle_region, world))
        return late / arrives if arrives > 0.0 else 0.0

    def _arrival_term(self, lead, reinforcer, world, battle_region, of) -> float:
        """The three cases of `_expected_arrival_weight`, the roll itself
        read by `of(deterministic, threshold)`."""
        if getattr(reinforcer, "location", None) == battle_region:
            return 1.0
        if (getattr(reinforcer, "artillery", False)
                and not AN_ARRIVING_GUN_IS_WEIGHED_BY_HIS_ROLL):
            return 0.0
        deterministic = self._arrival_deterministic(reinforcer, lead, world)
        threshold = self._arrival_threshold(reinforcer, lead, battle_region,
                                            world)
        return of(deterministic, threshold)

    def _arrival_walk(self, deterministic: int, threshold: int) -> tuple:
        """§15.5.7 (row BA, BA-4): `_arrival_probability`'s walk over the
        jitter, keeping the last hour apart — `(P(he arrives), P(he arrives
        at the last hour))`, the second a part of the first: the rolls won by
        `battle_script.LAST_HOUR_MARGIN` points or fewer."""
        from backend.game_logic.battle_script import LAST_HOUR_MARGIN
        v = self._ARRIVAL_VARIANCE
        outcomes = 2 * v + 1
        arrives = late = 0.0
        for jitter in range(-v, v + 1):
            score = deterministic + jitter
            if score <= threshold:
                continue
            p = (1.0 - self._ARRIVAL_FUMBLE_CHANCE
                 if score > self._ARRIVAL_FUMBLE_ABOVE else 1.0)
            arrives += p
            if score - threshold <= LAST_HOUR_MARGIN:
                late += p
        return arrives / outcomes, late / outcomes

    def _arrival_weight(self, deterministic: int, threshold: int) -> float:
        """§15.5.7 (row BA, BA-4): the WEIGHT the forecast promises of a
        corps that must march — his chance of arriving, less the quarter a
        last-hour arrival leaves behind (`_arrival_walk`): each arriving roll
        weighed as the resolver weighs it. With the seam down every arriving
        roll weighs 1 and this IS `_arrival_probability`."""
        if not the_last_hour_brings_three_quarters():
            return self._arrival_probability(deterministic, threshold)
        arrives, late = self._arrival_walk(deterministic, threshold)
        if late <= 0.0:
            return self._arrival_probability(deterministic, threshold)
        return arrives - (1.0 - float(self.LAST_HOUR_CONTRIBUTION)) * late

    def _arrival_deterministic(self, reinforcing_marshal, primary_combatant,
                               world) -> int:
        """Everything in the arrival score EXCEPT the jitter.

        PT-A2 extraction. `_calculate_arrival_score` is now this plus one
        `randint`, which is what makes the preview's probability and the
        resolver's roll provably the same distribution.
        """
        base = 50

        logistics = reinforcing_marshal.skills.get("logistics", 5)
        logistics_bonus = logistics * 5

        rel = reinforcing_marshal.get_relationship(primary_combatant.name)
        RELATIONSHIP_MOD = {-2: -20, -1: -10, 0: 0, 1: +10, 2: +20}
        rel_mod = RELATIONSHIP_MOD.get(rel, 0)

        departing_region = world.get_region(reinforcing_marshal.location)
        terrain = departing_region.terrain if departing_region else "plains"
        terrain_mod = self._ARRIVAL_TERRAIN_PENALTY.get(terrain, 0)

        PERSONALITY_MOD = {
            "aggressive": +5, "cautious": -5, "literal": 0,
            "balanced": 0, "loyal": +3,
        }
        personality_mod = PERSONALITY_MOD.get(
            getattr(reinforcing_marshal, 'personality', 'balanced'), 0
        )

        # SUPPORT order targeting combatant: +10
        support_bonus = 0
        order = getattr(reinforcing_marshal, 'strategic_order', None)
        if (order
                and order.command_type == "SUPPORT"
                and order.target == primary_combatant.name):
            support_bonus = 10

        # MC-1 signature abilities: the Lannes/Bernadotte arrival mirror.
        # Roland of the Army +15 ("marches to the sound of the guns");
        # Eyes on a Crown -15 (the I Corps does not always march — the
        # SUPPORT +10 above is the built-in counter-lever).
        ability_mod = 0
        ability_name = ""
        if hasattr(reinforcing_marshal, 'ability'):
            ability_name = reinforcing_marshal.ability.get("name", "")
        if ability_name == "Roland of the Army":
            ability_mod = 15
        elif ability_name == "Eyes on a Crown":
            ability_mod = -15

        return (base + logistics_bonus + rel_mod + terrain_mod
                + personality_mod + support_bonus + ability_mod)

    def _calculate_arrival_score(self, reinforcing_marshal, primary_combatant,
                                 world, rng=None):
        """Deterministic base + components + random variance.

        Formula from MULTI_MARSHAL_SPEC §7:
        score = 50 + logistics*5 + relationship_mod + terrain_mod
                + personality_mod + support_bonus + variance

        WS-11: `rng` is the battle's own stream on a rolled campaign seed;
        None draws from the module `random`, as before.
        """
        import random

        _dice = rng if rng is not None else random
        return (self._arrival_deterministic(
                    reinforcing_marshal, primary_combatant, world)
                + _dice.randint(-self._ARRIVAL_VARIANCE,
                                self._ARRIVAL_VARIANCE))

    def _calculate_reinforcements(self, primary, defender, battle_region, nation, world,
                                  rng=None, attacked: bool = False):
        """Check adjacent marshals for reinforcement arrival.

        Returns list of result dicts with arrival/failure info.
        Handles: Grouchy Rule, arrival score, variable threshold (A-I4),
        fumble roll (I3), near-miss tracking (N3).

        WS-11: `rng` — the battle's own stream — feeds the arrival roll and
        the fumble on a rolled campaign seed; None keeps both on the module
        `random` and the calls below in their old shape.

        Row IC, Session 2 (IC-9): `attacked` — `primary` is the side that was
        ATTACKED. A friend next to him who carries the exact order "if
        <primary> is attacked next to him, join his battle" (`if_thens.
        join_line`) answers the guns by that written word: he rolls as a man
        with a support order does (the Grouchy rule lets a literal man march,
        +10 on the score, the lower bar), a man on his post or in his works is
        not held back, and the line is USED whether he arrives or not.
        """
        import random
        from backend.commands import if_thens as _if_thens

        attacked = bool(attacked or getattr(self, "_reinforcing_the_attacked", False))
        _dice = rng if rng is not None else random
        _rng_kw = {"rng": rng} if rng is not None else {}

        reinforcement_results = []
        region = world.get_region(battle_region)
        if not region:
            return reinforcement_results

        # Find eligible adjacent marshals
        candidates = []
        join_lines: Dict[str, Dict] = {}
        for m in world.marshals.values():
            _join = _if_thens.join_line(world, m, primary) if attacked else None
            # Row IC, Session 3 (R-FRIENDS, D36): a man ON HIS OWN answers a
            # friend's battle next to him dug in or on his hold's post — the
            # two rules that keep a man at his post do not hold him; the
            # rule against a man he hates still does.
            from backend.game_logic import own_order as _own_guns
            if not self._is_reinforcement_eligible(m, primary, battle_region, nation, world,
                                                   written_join=(_join is not None
                                                                 or _own_guns.answers_the_guns(m))):
                continue
            candidates.append(m)
            if _join is not None:
                join_lines[m.name] = _join

        for candidate in candidates:
            _join = join_lines.get(candidate.name)
            if _join is not None:
                _join["used"] = True      # used is used, whether he arrives or not (§12)
            # ═══ THE GROUCHY RULE ═══
            # Check personality BEFORE calculating arrival score
            if candidate.personality == "literal":
                has_relevant_order = _join is not None
                order = getattr(candidate, 'strategic_order', None)
                if order:
                    if (order.command_type == "SUPPORT"
                            and order.target == primary.name):
                        has_relevant_order = True
                    elif order.command_type == "PURSUE":
                        # A-D1: Region-match — if pursue target is in battle region, it counts
                        pursue_target = world.marshals.get(order.target)
                        if pursue_target and pursue_target.location == battle_region:
                            has_relevant_order = True

                if not has_relevant_order:
                    # W6-5: the no-march line lives in the literal voice
                    # bank so all literal copy shares one register.
                    from backend.game_logic.marshal_voice import literal_no_march
                    reinforcement_results.append({
                        "marshal": candidate.name,
                        "arrived": False,
                        "score": None,
                        "threshold": None,
                        "reason": "literal_personality",
                        "near_miss": False,
                        "near_miss_reason": "",
                        "has_explicit_order": False,
                        "message": literal_no_march(
                            candidate.name, int(world.current_turn)),
                    })
                    continue

            # ═══ ARRIVAL SCORE ═══
            score = self._calculate_arrival_score(candidate, primary, world, **_rng_kw)
            if _join is not None:
                score += 10      # the written word's own weight (the SUPPORT bonus)

            # ═══ VARIABLE THRESHOLD (A-I4) ═══
            order = getattr(candidate, 'strategic_order', None)
            has_explicit_order = _join is not None
            if order is not None:
                if order.command_type == "SUPPORT" and order.target == primary.name:
                    has_explicit_order = True
                elif order.command_type == "PURSUE":
                    # A-D1: Region-match for PURSUE threshold too
                    pursue_tgt = world.marshals.get(order.target)
                    if pursue_tgt and pursue_tgt.location == battle_region:
                        has_explicit_order = True
            # SR-7d DC-0 (RV-1): the ONE bar source; `base_threshold` is
            # the unshifted bar, read only to NAME a doctrine-decided roll.
            base_threshold = self._arrival_threshold(
                candidate, primary, battle_region, world,
                assume_order=has_explicit_order, with_doctrine=False)
            threshold = self._arrival_threshold(
                candidate, primary, battle_region, world,
                assume_order=has_explicit_order)
            arrived = score > threshold
            _doctrine_shift = int(threshold - base_threshold)
            _doctrine_name = ""
            if _doctrine_shift:
                from backend.game_logic.doctrines import arrival_bar_shift
                _doctrine_name = arrival_bar_shift(world, candidate, primary)[1]
            # a strength decided it: he arrived on a roll the unshifted bar refused
            _doctrine_arrived = bool(_doctrine_shift < 0 and arrived
                                     and score <= base_threshold)

            # ═══ FUMBLE ROLL (I3) ═══
            near_miss = False
            near_miss_reason = ""
            if arrived and score > 80:
                if _dice.randint(1, 20) == 1:  # 5% chance
                    arrived = False
                    near_miss = True
                    near_miss_reason = "Even the best-laid plans can go awry at the crucial moment."

            if arrived:
                reason = "arrived"
            elif near_miss:
                reason = "fate_intervened"
            else:
                reason = "low_score"
                # SR-7d RV-16: a roll between the unshifted bar and the
                # shifted one is the court's flaw, not the man's — its own
                # reason, named ("the Hofkriegsrat's orders reached him too
                # late") and exempt from the trust dock below. Checked FIRST:
                # without the flaw he would have arrived, whatever else is
                # true of him.
                if (_doctrine_shift > 0
                        and base_threshold < score <= threshold):
                    reason = "doctrine_delayed"
                # MC-1 review fix: Bernadotte's ability-driven no-show is
                # by-design character (like the literal no-march), not a
                # logistics failure — classify it honestly so the failure
                # copy and the Session-61a trust seam treat it as such.
                # A failed arrival UNDER a written SUPPORT order stays
                # "low_score" (the player ordered him and was stood up).
                elif (not has_explicit_order and hasattr(candidate, 'ability')
                        and candidate.ability.get("name") == "Eyes on a Crown"):
                    reason = "eyes_on_a_crown"
                # ══════════════════════════════════════════════════════
                # A6 (CA9 row 3): stop narrating character as weather.
                #
                # A grievance depresses the arrival score, so a marshal who
                # did not march BECAUSE he resents the man he was marching
                # to was reported as "could not reach the battlefield in
                # time" — the roads. The audit's through-line exactly: the
                # engine knows and tells the player something else.
                #
                # Sited beside its two siblings and gated the same way (a
                # written SUPPORT order means the player DID order him, so
                # a miss stays a logistics failure he can be docked for).
                #
                # DELIBERATELY left out of the Session-61a trust-dock
                # exempt tuple: this reclassification is copy only, and
                # adding it there would silently change trust arithmetic.
                # The dock stays byte-identical — see the guard's own note
                # and `TestA6TrustDockUnchanged`.
                # ══════════════════════════════════════════════════════
                elif (not has_explicit_order
                        and getattr(candidate, "jealous_of", None)
                        == primary.name):
                    reason = "grievance_withheld"
                # ══════════════════════════════════════════════════════
                # PT-D3. The audit asked for this arm to be made
                # symmetric; the verification fleet REFUTED that and it is
                # not done — the arrival score reads
                # `candidate.get_relationship(primary)`, and the derived
                # −1 applies only when the CANDIDATE is the jealous one,
                # so a jealous LEAD cannot depress the candidate's score
                # and there is nothing to misclassify.
                #
                # What survives is the same class of defect one band over:
                # an openly hostile marshal carries a −20 relationship
                # modifier — the largest single term in the whole score —
                # and is eligible ONLY under a written SUPPORT order,
                # which forces `has_explicit_order` and so skips both
                # overrides above. His failure always rendered as "could
                # not reach the battlefield in time". The roads were fine.
                # ══════════════════════════════════════════════════════
                elif candidate.get_relationship(primary.name) <= -2:
                    reason = "hostility_withheld"

            reinforcement_results.append({
                "marshal": candidate.name,
                "arrived": arrived,
                "score": int(score),
                "threshold": int(threshold),
                "reason": reason,
                "near_miss": near_miss,
                "near_miss_reason": near_miss_reason,
                "has_explicit_order": has_explicit_order,
                # which written order it was, in its own name ("SUPPORT" or
                # "PURSUE"; "" for none): Act I's plan names it (BA2-X13)
                "order_type": ("IF_THEN" if _join is not None else
                               str(getattr(order, "command_type", "") or "")
                               if has_explicit_order else ""),
                # Row IC (IC-9): he came (or tried) by his exact order
                "joined_by_line": _join is not None,
                # SR-7d: the doctrine that moved his bar (RV-16 copy), the
                # unshifted bar, and whether the strength decided his arrival
                "doctrine": _doctrine_name,
                "doctrine_arrived": _doctrine_arrived,
                "base_threshold": int(base_threshold),
                "origin": candidate.location,
            })

        return reinforcement_results

    # Transient coordination field names for cleanup after combat (D5 + X1).
    # CA8-19(i): the names now live on Marshal — the object that carries the
    # fields — so this list and Marshal.clear_combat_transient_state cannot
    # drift. Kept as a class attribute because it is pinned by name
    # (tests/test_auto_bombardment_overwatch.py).
    _COORDINATION_FIELDS = list(Marshal.COORDINATION_TRANSIENT_FIELDS)

    def _clear_coordination_fields(self, regions: set, world: WorldState) -> None:
        """Clear all transient coordination fields from marshals in the given regions."""
        for m in world.marshals.values():
            if m.location in regions:
                m.clear_coordination_transients()

    def _naval_advance_allowed(self, marshal, destination: str, world) -> bool:
        """NV-9 — may this marshal ADVANCE onto `destination` after a
        battle? One seam for every post-combat move (the attack advance,
        the charge advance, the pursuit), so no victory can carry an army
        over water its enemy commands. Reads the host rule too: a beaten
        garrison does not make a defended shore friendly."""
        if not getattr(world, "fleets", None):
            return True
        if marshal.location == destination:
            return True
        from backend.game_logic.naval import crossing_check_reach
        # Boolean-only today (this seam reads no message), but threaded for
        # the same reason as its five siblings: a uniform rule is easier to
        # keep true than an exception list, and my own census test found
        # this one after the review fleet had named the other four.
        return crossing_check_reach(
            world, marshal.nation, marshal.location, destination,
            int(marshal.strength))["allowed"]

    def _calculate_overwatch(self, attacker, atk_participants, defender_region_name: str,
                             world: WorldState, defender_name: str = None) -> int:
        """Count enemy artillery in defender's region, apply overwatch penalty to all attackers.

        Session 68: Artillery Overwatch — enemy artillery passively debuffs attackers
        by -3% per gun (capped at 3 guns = -9% max).

        V2-24: defender_name excludes the defending marshal from counting as its own
        overwatch (a marshal can't provide overwatch to itself when it IS the target).

        Sets transient `overwatch_penalty` on each attacking participant.
        Returns the count of eligible overwatch artillery (for reporting).
        """
        enemy_artillery_count = 0
        overwatch_artillery_names = []
        for m in world.marshals.values():
            if (m.location == defender_region_name
                    and m.nation != attacker.nation
                    and world.is_at_war(attacker.nation, m.nation)
                    and getattr(m, 'artillery', False)
                    and counts_as_a_corps(m)      # WS-R7: no overwatch from a remnant's guns
                    and not getattr(m, 'broken', False)
                    and not getattr(m, 'retreated_this_turn', False)
                    and getattr(m, 'retreat_recovery', 0) == 0
                    and not getattr(m, 'moved_this_turn', False)
                    and (defender_name is None or m.name != defender_name)):
                enemy_artillery_count += 1
                overwatch_artillery_names.append(m.name)

        capped = min(enemy_artillery_count, 3)  # -9% max
        penalty = capped * 0.03

        if penalty > 0:
            # Apply to ALL attacking participants — the guns suppress the entire assault
            all_attackers = [attacker] + [p for p in (atk_participants or []) if p.name != attacker.name]
            for combatant in all_attackers:
                combatant.overwatch_penalty = penalty
            print(f"  [OVERWATCH] {capped} enemy artillery in {defender_region_name}: "
                  f"-{int(penalty * 100)}% attack ({', '.join(overwatch_artillery_names[:3])})")

        return capped

    # ════════════════════════════════════════════════════════════════════════════
    # CASUALTY DISTRIBUTION (Phase 7, Session 62)
    # Distributes raw casualties proportionally among participating marshals.
    # ════════════════════════════════════════════════════════════════════════════

    # ── Row FUN, Session FUN-B1: the field (`battle_field`) ─────────────────
    def _field_for(self, ctx):
        """The field this attack is fought on, or None (the one throw). Each
        side's corps with the men it ENGAGED — the lead's whole corps, a
        reinforcer's committed share (`_committed_weight`, the split's own
        arithmetic) — read before the resolver moves a strength."""
        from backend.game_logic import battle_field as _battle_field
        ctx.guns_next_door = []                # FUN-B5: none until the field says so (`_field_guns`)
        if getattr(ctx.world, "_roads_closed", None):
            ctx.world._roads_closed = []       # FUN-B3: a closed road is its own battle's (`_roads_closed`)
        if not _battle_field.fights(ctx.world):
            return None
        coordinated = bool(ctx.is_coordinated_battle)
        roads = self._field_roads(ctx) if coordinated else None       # FUN-B3 (law 12)
        sides = []
        for defending, (lead, parts, rows) in enumerate((
                (ctx.marshal, ctx.atk_participants, ctx.attacker_reinforcements),
                (ctx.enemy_marshal, ctx.def_participants, ctx.defender_reinforcements))):
            late = last_hour_names(rows) if coordinated else frozenset()
            marched = {str(row.get("marshal") or ""): row for row in (rows or []) if row.get("arrived")}
            corps = []
            for p in (parts or [lead]):
                is_lead = p is lead or p.name == lead.name
                men = (float(p.strength) if (is_lead or not coordinated)
                       else self._committed_weight(lead, p, late))
                if men >= 1:
                    more = self._field_row_more(
                        ctx, p, men, None if is_lead else marched.get(p.name), roads, bool(defending))
                    more.update(self._field_gift(ctx, p, is_lead, bool(defending),
                                                 (not is_lead) and p.name in marched))
                    if _battle_field.the_horse_charges() and getattr(p, "square_formation", False):
                        more["square"] = 1          # (FUN-B3) men in square are not broken by a charge
                    corps.append(_battle_field.corps_row(
                        p, men, is_lead, p.name in late, ctx.world, FORCED_RETREAT_THRESHOLD, more))
            sides.append(corps)
        setup = _battle_field.setup(ctx.world, ctx.battle_region_name, ctx.battle_terrain,
                                    sides[0], sides[1])
        # FUN-B2: in a key battle both commanders hold the battle's points, and
        # the player's own order brings his card and his words (`battle_hand.lay`)
        from backend.game_logic import battle_hand as _battle_hand
        _battle_hand.lay(ctx, setup)
        # FUN-B5 (law 14): which gun corps is THERE and which is NEXT DOOR — read
        # after the hand is laid (the card's choice rides it)
        self._field_guns(ctx, setup)
        return setup

    # ── Row FUN, Session FUN-B5: the guns (`battle_field` law 14) ───────────
    def _field_guns(self, ctx, setup) -> None:
        """Law 14, the executor's half: which gun corps of each side is THERE
        (a battery on the field) and which is NEXT DOOR (it fires in from its
        own side's edge) — plain reads, before the resolver moves a strength.

          * A gun corps standing in the battle's province is there. Its row
            gains its number of guns (the whole corps'), and the part the card
            puts it behind (`post`; with none the field posts it as its lead
            would, the man he is — `battle_field._gun_post`).
          * One that ANSWERED THE CALL from a province beside the battle's
            (`ctx.artillery_reinforced_adjacent`, Gate 4's own muster) is brought
            up or kept next door: by the card where the player holds one (the
            user's answer: "I choose on the card"), else by its lead as the man
            he is — bold: brought up, behind the part he means to strike;
            careful: kept next door; to the letter: brought up behind the centre.
          * One that did not answer but is fit to fire (`_fires_from_next_door`)
            fires from next door.

        A gun corps kept next door leaves the field's rows for
        `setup["edge_guns"]` and is named in `ctx.guns_next_door`: the attack
        then leaves it out of the committed strength, the bodies and the split
        of the losses (`_guns_next_door_stand_out`) — it adds no weight to the
        throw and loses nobody (the user's answer: "Frighten, not kill").
        NOTHING is written on a marshal here (a state written before the fight
        is a promise): a look ahead and the real attack read the same board.
        With `the_guns_stand_back` down nothing is read at all."""
        from backend.game_logic import battle_field as _battle_field
        from backend.game_logic import battle_roads as _battle_roads
        ctx.guns_next_door = []
        if not _battle_field.the_guns_stand_back():
            return
        world = ctx.world
        battle = str(getattr(ctx, "battle_region_name", "") or "")
        region = world.get_region(battle) if battle else None
        if region is None:
            return
        next_door_fires = _battle_field.the_guns_fire_from_next_door()
        place_chosen = _battle_field.the_guns_place_is_chosen()
        answered = {str(a.name) for a in (getattr(ctx, "artillery_reinforced_adjacent", None) or [])}
        hand = setup.get("hand") if isinstance(setup.get("hand"), dict) else {}
        player = getattr(world, "player_nation", None)
        seen_enemies = None                    # the fog's list, read once and only if asked
        lead_from = str(getattr(ctx.marshal, "location", "") or "")
        beside = set(region.adjacent_regions or ())
        every_gun = sorted((m for m in world.marshals.values()
                            if getattr(m, "artillery", False) and m.location in beside),
                           key=lambda m: str(m.name))
        # the map's anchors for the battle, the province the attack comes from and
        # every province beside the battle's that a gun corps stands in (ONE
        # source for one battle: `battle_roads.anchors_for`)
        anchors = _battle_roads.anchors_for(
            world, [battle, lead_from] + sorted({str(m.location) for m in every_gun}))

        def edge_of(gun, defending: bool) -> str:
            """The edge of the field a gun corps next door fires in from, in its
            own side's frame: its own edge where its province lies behind its
            line (or the map cannot say), else the flank it lies on — a province
            behind the enemy folds to the nearer flank."""
            a, b, c = anchors.get(battle), anchors.get(lead_from), anchors.get(str(gun.location))
            if not a or not b or not c or battle == lead_from:
                return "own"
            angle = _battle_roads.bearing(a, b, c, defending)
            if angle is None or abs(angle) < _battle_roads.FLANK_FROM:
                return "own"
            return "right" if angle > 0 else "left"

        def seen(gun) -> bool:
            nonlocal seen_enemies
            if not player or gun.nation == player:
                return True
            if seen_enemies is None:
                seen_enemies = {str(m.name) for m in world.get_visible_enemies(player)}
            return str(gun.name) in seen_enemies

        edge_guns: dict = {}
        for index, (side, lead) in enumerate(zip(_battle_field.SIDES, (ctx.marshal, ctx.enemy_marshal))):
            rows = setup.get(side)
            if not isinstance(rows, list) or lead is None:
                continue
            mine = hand.get(side) if isinstance(hand.get(side), dict) else {}
            card = mine.get("guns") if (place_chosen and isinstance(mine.get("guns"), dict)) else {}
            lead_row = next((row for row in rows if row.get("lead")), None) or {}
            nature = str(lead_row.get("nature") or "")
            own = bool(player) and getattr(lead, "nation", None) == player
            kept = []
            for row in list(rows):
                if row.get("arm") != "artillery":
                    continue
                gun = world.marshals.get(str(row.get("name") or ""))
                if gun is None:
                    continue
                name = str(gun.name)
                row["guns"] = max(1, int(getattr(gun, "strength", 0) or 0) // _battle_field.MEN_A_GUN)
                choice = str(card.get(name) or "")
                if name not in answered or row.get("lead"):
                    if choice in _battle_field.PARTS:
                        row["post"] = choice                 # a battery in the province: its part alone
                    continue
                edge = edge_of(gun, bool(index))
                if next_door_fires:
                    row["next_door"], row["edge"] = 1, edge  # (the card: it can be kept next door)
                if own and not row.get("from"):
                    row["from"] = str(gun.location or "")    # our own corps alone (the fog law)
                if not choice and place_chosen and nature == "cautious":
                    choice = _battle_field.NEXT_DOOR         # a careful man keeps his guns next door
                if choice == _battle_field.NEXT_DOOR and next_door_fires:
                    kept.append((row, gun, edge))
                elif choice in _battle_field.PARTS:
                    row["post"] = choice
            for row, gun, edge in kept:
                rows.remove(row)
                ctx.guns_next_door.append(str(gun.name))
                edge_guns.setdefault(side, []).append(_battle_field.gun_row(
                    gun.name, gun.nation, int(getattr(gun, "strength", 0) or 0), edge, seen(gun),
                    {"answered": 1, "hour": row.get("hour"), "road": row.get("road"),
                     "from": str(gun.location or "") if own else "",
                     "nature_shown": row.get("nature_shown")}))
            if not next_door_fires:
                continue
            here = {str(row.get("name") or "") for row in rows} | answered
            for gun in every_gun:
                if str(gun.name) in here or not self._fires_from_next_door(gun, lead, region, world):
                    continue
                edge_guns.setdefault(side, []).append(_battle_field.gun_row(
                    gun.name, gun.nation, int(getattr(gun, "strength", 0) or 0),
                    edge_of(gun, bool(index)), seen(gun),
                    {"from": str(gun.location or "") if own else ""}))
        if edge_guns:
            setup["edge_guns"] = edge_guns

    @staticmethod
    def _fires_from_next_door(gun, lead, region, world) -> bool:
        """Law 14: may this gun corps fire into `lead`'s battle from the
        province it stands in — WITHOUT having answered the call? The muster's
        own rules (`_is_reinforcement_eligible`) for what a gun corps can do
        from where it stands, less the ones that are about MARCHING there (a
        battery in its works or on its post fires from them; one that already
        answered a call today still has its guns): its lead's own nation; a
        province beside the battle's BY LAND (never across the sea); a corps
        that counts; not broken, not driven back today, not recovering; no
        enemy in its own province; not at drill; not limbered and marched this
        turn (the guns' rule, Rule 12); not in square; not hostile to the lead
        without his written word; and neither it nor the battle on a peaceful
        court's soil (PT-F1's neutral arm)."""
        if gun is None or lead is None or not getattr(gun, "artillery", False):
            return False
        if gun.name == lead.name or gun.nation != lead.nation:
            return False
        here = str(getattr(gun, "location", "") or "")
        if not here or here == region.name or here not in (region.adjacent_regions or ()):
            return False
        from backend.game_logic.naval import is_sea_link
        if is_sea_link(world, here, region.name):
            return False
        if not counts_as_a_corps(gun) or getattr(gun, "broken", False):
            return False
        if getattr(gun, "retreated_this_turn", False) or getattr(gun, "retreat_recovery", 0) != 0:
            return False
        if getattr(gun, "drilling", False) or getattr(gun, "drilling_locked", False):
            return False
        if getattr(gun, "moved_this_turn", False) or getattr(gun, "square_formation", False):
            return False
        if getattr(gun, "captured_by", ""):
            return False
        for other in world.marshals.values():
            if (other.location == here and other.nation != gun.nation and other.strength > 0
                    and world.is_at_war(gun.nation, other.nation)):
                return False                         # itself engaged: its guns are needed at home
        order = getattr(gun, "strategic_order", None)
        written = (order is not None and getattr(order, "command_type", "") == "SUPPORT"
                   and getattr(order, "target", "") == lead.name)
        if gun.get_relationship(lead.name) == -2 and not written:
            return False                             # Rule 13: a hostile man without the written word
        origin = getattr(gun, "original_nation", None)
        vassals = getattr(world, "vassals", None) or {}
        if origin and origin in vassals and vassals[origin].get("lord") == gun.nation and not written:
            from backend.game_logic.vassal import vassal_military_contribution
            if vassal_military_contribution(world, origin) != "loyal":
                return False                         # Rule 1b: a wavering contingent is withheld
        for soil in (region.name, here):
            block = pursuit_capture_block(gun, soil, world)
            if block is not None and block.get("arm") == "neutral":
                return False
        return True

    @staticmethod
    def _guns_next_door_stand_out(ctx) -> None:
        """Law 14: a gun corps kept NEXT DOOR is no corps of this battle — out
        of both participant lists before the committed sums, the bodies and
        the split of the losses are read (stage 13). It fired from its own
        province: no weight in the throw, no share of the dead, no morale won
        or lost on this field. What the battle stamped on it before
        (`overwatch_penalty`, the presence) is still cleared with the rest
        (`involved_regions` reads `artillery_reinforced_adjacent`), and the
        record of the day and the men's regard for one another still count it
        (W6-1's arrivals; `process_battle_relationships`' artillery)."""
        names = set(getattr(ctx, "guns_next_door", None) or ())
        if not names:
            return
        ctx.atk_participants = [p for p in ctx.atk_participants if p.name not in names]
        ctx.def_participants = [p for p in ctx.def_participants if p.name not in names]

    # ── Row FUN, Session FUN-B3: the roads onto the field (`battle_roads`) ──
    @staticmethod
    def _field_roads(ctx):
        """The map this battle's roads are read off, or None: the anchors of
        the battle's province, of the province the attacking lead comes from,
        and of every province a corps marched to the guns from. None with the
        seam down, where the lead stands in the battle's own province (no road
        to read a hand off), and where the map has no anchor for either."""
        from backend.game_logic import battle_field as _battle_field
        from backend.game_logic import battle_roads as _battle_roads
        if not _battle_field.a_corps_comes_by_its_road():
            return None
        battle = str(getattr(ctx, "battle_region_name", "") or "")
        lead_from = str(getattr(ctx.marshal, "location", "") or "")
        if not battle or not lead_from or battle == lead_from:
            return None
        origins = sorted({str(row.get("origin") or "")
                          for rows in (ctx.attacker_reinforcements, ctx.defender_reinforcements)
                          for row in (rows or []) if row.get("arrived") and row.get("origin")})
        anchors = _battle_roads.anchors_for(ctx.world, [battle, lead_from] + origins)
        if battle not in anchors or lead_from not in anchors:
            return None
        return {"battle": anchors[battle], "lead": anchors[lead_from], "anchors": anchors}

    @staticmethod
    def _field_row_more(ctx, p, men, row, roads, defending: bool) -> dict:
        """What law 12 reads of one corps, beyond FUN-B2's row — plain reads:
        the road it came by and its hour (a corps that marched to the guns,
        `row` its arrival roll), the province it marched from (the PLAYER's own
        corps only: the fog law — an enemy corps' province is never written),
        and its whole men where only a share of them fights. {} for the lead,
        for a corps that stood in the battle's province, and with the seams
        down: the row is then FUN-B2's."""
        from backend.game_logic import battle_field as _battle_field
        from backend.game_logic import battle_roads as _battle_roads
        from backend.game_logic.battle_script import LAST_HOUR_MARGIN
        more: dict = {}
        whole = int(getattr(p, "strength", 0) or 0)
        if _battle_field.the_men_shown_are_the_men_who_fought() and whole > int(men):
            more["whole"] = whole
        if roads is None or not isinstance(row, dict):
            return more
        origin = str(row.get("origin") or "")
        road = _battle_roads.road_of(roads["battle"], roads["lead"],
                                     roads["anchors"].get(origin), defending)
        if not road:
            return more
        try:
            margin = int(row.get("score")) - int(row.get("threshold"))
        except (TypeError, ValueError):
            return more
        more["road"] = road
        more["hour"] = _battle_roads.hour_of(margin, LAST_HOUR_MARGIN)
        if origin and getattr(p, "nation", None) == getattr(ctx.world, "player_nation", None):
            more["from"] = origin
        if (road == _battle_roads.BEHIND and _battle_field.a_corps_behind_closes_the_road()
                and not getattr(p, "artillery", False)):
            # Row FUN, FUN-B3 (the user's answer: "Yes, the road is closed"): a
            # corps that comes up behind the enemy from a province beside the one
            # his army would leave closes that road WHILE IT STANDS behind his
            # line — said on the card and the field off this mark; ruled after
            # the fight, from who stood there (`_roads_closed`).
            stands = str((ctx.marshal.location if defending else ctx.battle_region_name) or "")
            region = ctx.world.get_region(stands) if stands else None
            if region is not None and origin in (getattr(region, "adjacent_regions", None) or ()):
                more["closes"] = 1
        return more

    @staticmethod
    def _field_gift(ctx, p, is_lead: bool, defending: bool, marched: bool) -> dict:
        """Each marshal's gift and title where it tells in THIS battle (FUN-B3)
        — plain reads of what the game already has; nothing is invented about
        a man, and a gift that does nothing here is not shown here. `at`: when
        the field shows it — "arrive" (as he comes up), "pursuit" (as a beaten
        army is chased), "beaten" (as HIS army is chased), "day" (all day)."""
        from backend.game_logic import battle_field as _battle_field
        if not _battle_field.a_gift_is_shown_where_it_tells():
            return {}
        out: dict = {}
        try:
            from backend.game_logic import precedence as _precedence
            title = str(_precedence.style_of(p) or "")
            if title:
                out["title"] = title
        except Exception as exc:
            _errors.report(exc, "combat_executor._field_gift: precedence.style_of")
        from backend.game_logic.marshal_overview import _WIRED_ABILITY_MARSHALS
        name = str((getattr(p, "ability", None) or {}).get("name") or "")
        if not name or name == "None" or p.name not in _WIRED_ABILITY_MARSHALS:
            return out
        says, at = "", ""
        if name == "Roland of the Army" and marched:
            says, at = "he marches to the sound of the guns, and comes up sooner.", "arrive"
        elif name == "Eyes on a Crown" and marched:
            says, at = "he weighs every order against his own ambitions, and comes up later.", "arrive"
        elif pursuit_bonus(p) > 0:
            says, at = (f"his men chase a beaten army — up to {pursuit_bonus(p):,} more of its "
                        f"men are lost."), "pursuit"
        elif name == "The Presence" and getattr(p, "is_sovereign", False):
            from backend.models.authority import sovereign_aura_strength
            pct = int(round(10 * float(sovereign_aura_strength(ctx.world, p.nation))))
            if pct > 0:
                says, at = f"every corps of his fights harder where he stands (+{pct}%).", "day"
        elif name == "Bravest of the Brave" and is_lead and not defending:
            says, at = "he leads the attack from the front, and his blow lands harder.", "day"
        elif name == "Iron Resolve" and is_lead and not defending and int(
                getattr(p, "iron_resolve_stacks", 0) or 0) > 0:
            says, at = (f"he attacks out of his defences: +{8 * int(p.iron_resolve_stacks)}% on "
                        f"this attack."), "day"
        elif (name == "Child of Victory" and is_lead and defending
              and int(p.strength) < int(ctx.marshal.strength)):
            says, at = "outnumbered is where he fights best: his line is harder to hurt.", "day"
        elif name == "Habsburg Resolve":
            says, at = "his regiments stand steady, and hold longer before they give way.", "day"
        elif name == "The Old Fox" and is_lead and defending:
            says, at = "beaten and chased, he loses half as many men.", "beaten"
        elif name == "Reverse Slope Defense" and is_lead and defending:
            says, at = "he keeps his line behind the crest, where it is harder to hurt.", "day"
        if says:
            out["gift"] = {"name": name, "says": says, "at": at}
        return out

    @staticmethod
    def _roads_closed(ctx) -> None:
        """Row FUN, FUN-B3 (the user's answer in Plan Mode: "Yes, the road is
        closed"): a beaten army may not retreat into the province an enemy
        corps came from to stand BEHIND its line on this battle's field. Read
        AFTER the field is fought, from the corps that stood there as the day
        ended (`battle_field`'s `across`) — the review found the road closed
        from the order of battle, for a corps that never reached the field and
        so captured an army without a shot. Noted beside the world (in memory
        only, like `_pending_battle`; never saved) and read by the one retreat
        scan (`WorldState.get_safe_retreat_destination`), so the forced
        retreat, the marshal's fate and a last stand answered later all see
        the same closed road; the next battle's field clears it (`_field_for`).
        The corps marched to the guns and stands in the battle's province, so
        the scan's own "no retreat into enemies" does not bar the road it left."""
        from backend.game_logic import battle_field as _battle_field
        world = ctx.world
        fought = (getattr(ctx, "field_setup", None) or {}).get("fought")
        if not fought or not _battle_field.a_corps_behind_closes_the_road():
            return
        across = fought.get("across") or {}
        marches = (ctx.attacker_reinforcements, ctx.defender_reinforcements)
        notes = []
        for index, side in enumerate(_battle_field.SIDES):
            # (a row's own `from` is written for the player's corps alone — the
            # fog law — so the province is read off the march itself)
            came_from = {str(row.get("marshal") or ""): str(row.get("origin") or "")
                         for row in (marches[index] or []) if row.get("arrived")}
            closed = sorted({came_from.get(str(name), "") for name in across.get(side) or ()} - {""})
            if not closed:
                continue
            beaten = ctx.enemy_marshal if index == 0 else ctx.marshal
            notes.append({"turn": int(getattr(world, "current_turn", 0) or 0),
                          "nation": str(getattr(beaten, "nation", "") or ""),
                          "at": sorted({str(getattr(beaten, "location", "") or "")} - {""}),
                          "closed": closed, "battle": str(ctx.battle_region_name or "")})
        if notes:
            world._roads_closed = notes

    @staticmethod
    def _day_ended_before_they_came(ctx) -> None:
        """Row FUN, FUN-B5 (the press, Dec 6): a corps that marched to the
        battle and whose hour came after the day ended (the field's `off`)
        never stood on the field, and the end screen says so ("Did not come:
        … the day ended before he came up"). Its march row keeps `arrived` —
        he did march: his province, his order's tail and the battle's tally
        are the map's — and is marked `day_ended`, so the two claims that he
        CAME UP read the field: Berthier's arrival line (`battle_report`) and
        the rescue in the book of incidents (row MC, `_came`). Only a day
        fought to its end is read (a look ahead stopped for a word has not
        reached the hours still to come)."""
        from backend.game_logic import battle_field as _battle_field
        if not _battle_field.a_corps_the_day_ended_before_never_came():
            return
        fought = (getattr(ctx, "field_setup", None) or {}).get("fought")
        if not fought or fought.get("halted"):
            return
        sides = (fought.get("record") or {}).get("sides") or {}
        marches = (ctx.attacker_reinforcements, ctx.defender_reinforcements)
        for index, side in enumerate(_battle_field.SIDES):
            off = {str(row.get("name") or "") for row in (sides.get(side) or {}).get("corps") or []
                   if row.get("off")}
            for row in marches[index] or []:
                if isinstance(row, dict) and row.get("arrived") and str(row.get("marshal") or "") in off:
                    row["day_ended"] = True

    def _field_split(self, ctx) -> None:
        """Where the field fought, each corps' losses are its own blocks'
        (`battle_field`'s split, which sums to the side's figure), capped at
        the corps as `_distribute_casualties` caps its shares."""
        fought = (ctx.field_setup or {}).get("fought")
        if not fought:
            return
        for side, parts, attr in (("attacker", ctx.atk_participants, "atk_distribution"),
                                  ("defender", ctx.def_participants, "def_distribution")):
            split = fought["split"][side]
            setattr(ctx, attr, {p.name: min(int(split.get(p.name, 0)), int(p.strength))
                                for p in parts if p.strength > 0})

    @staticmethod
    def _shared_losses_words(world) -> str:
        """What the muster says of a corps standing on the field. Under the one
        throw every participant takes a share of the losses; on the field a
        corps bleeds where its own blocks stand — a corps held in reserve and
        never sent in loses nobody (FUNB1-19: the promise shown before the
        click is the promise kept)."""
        from backend.game_logic import battle_field as _battle_field
        if _battle_field.fights(world):
            return ("fight there too: in the line they take losses; held in reserve, "
                    "only if they are sent in.")
        return "will absorb part of any losses."

    @staticmethod
    def _field_on_the_table(ctx) -> dict:
        """The field's hour-by-hour record for the tableau's payload ({} for
        the one throw). The payload itself is the fog gate: it exists only
        where the player fought or sees the province in full."""
        fought = (getattr(ctx, "field_setup", None) or {}).get("fought")
        return {"battlefield": fought["record"]} if fought else {}

    @staticmethod
    def _field_says(ctx, payload: dict) -> None:
        """Row FUN, FUN-B3 — what a field battle's table SAYS, set right once
        the game has classed the battle (the two answers the user gave in Plan
        Mode; neither edits the table's own files, which are fingerprinted, and
        neither changes a ruling):
          * "Keep the banner, fix the line" — a day on which no army gave way
            and the game still names a winner says how it went, in the field's
            own line (`battle_field.say_how_the_day_went`);
          * "The men who fought" — each side's figure by its flag, and the
            "Why:" clause that counts the men, are the men who stood on the
            field (the lead's corps whole, a corps that marched to the guns
            the share it brought); every corps whole stays beside it as
            `marched_total` where that is more."""
        from backend.game_logic import battle_field as _battle_field
        from backend.game_logic.battle_telling import BETTER_MARGIN
        fought = (getattr(ctx, "field_setup", None) or {}).get("fought")
        if not fought or not isinstance(payload, dict):
            return
        record = fought["record"]
        if not fought.get("halted"):
            # (the review) only a day fought to its end says how it went: a look
            # ahead stopped for a word would name a winner off a battle half fought
            _battle_field.say_how_the_day_went(
                record, str((getattr(ctx, "battle_result", None) or {}).get("outcome") or ""))
        if not _battle_field.the_men_shown_are_the_men_who_fought():
            return
        men = {}
        for side in _battle_field.SIDES:
            # (the review) a corps the day ended before its hour never stood on
            # the field (`off`): it is in neither figure
            rows = [row for row in ((record.get("sides") or {}).get(side) or {}).get("corps") or []
                    if not row.get("off")]
            men[side] = sum(int(row.get("men") or 0) for row in rows)
            block = payload.get(side)
            if isinstance(block, dict) and men[side] > 0:
                whole = sum(int(row.get("whole") or row.get("men") or 0) for row in rows)
                block["committed_total"] = int(men[side])
                if whole > men[side]:
                    block["marched_total"] = int(whole)
        ours = str(payload.get("player_side") or "")
        if ours in _battle_field.SIDES:
            his = "defender" if ours == "attacker" else "attacker"
            was = payload.get("why")
            payload["why"] = _battle_field.the_men_said(was, men[ours], men[his], BETTER_MARGIN)
            # the headline under the banner leads with the first cause ("You won.
            # Why: you had more men — …"): the same clause, the same figure
            told = payload.get("verdict_told")
            if (isinstance(told, str) and isinstance(was, list) and was and payload["why"]
                    and was[0] != payload["why"][0] and str(was[0]) in told):
                payload["verdict_told"] = told.replace(str(was[0]), str(payload["why"][0]))

    # ── Row FUN, Session FUN-B2: the hand on the field (`battle_hand`) ──────
    @staticmethod
    def _after_the_battle_no_day_on_the_field(ctx):
        """`battle_day.after_the_battle` — and, for a battle fought on the
        field, with NO day opened: the field's eight hours ARE the day, and its
        points were spent on it (`battle_field` law 9). The hook is asked as
        for a battle under the key bar, so everything it does for a battle that
        opens no day is still done (the marshal's own record of his battles; a
        clash counted into a day he already holds), and a day an old save left
        open is carried on as before. The old table's files are not edited
        (their fingerprint pins its walk of record)."""
        from backend.game_logic import battle_day as _battle_day
        from backend.game_logic import battle_field as _battle_field
        if not (getattr(ctx, "field_setup", None) or {}).get("fought") \
                or not _battle_field.a_field_battle_opens_no_day():
            return _battle_day.after_the_battle(ctx)
        kept, ctx.total_engaged_strength = ctx.total_engaged_strength, 0
        try:
            return _battle_day.after_the_battle(ctx)
        finally:
            ctx.total_engaged_strength = kept

    @staticmethod
    def _field_guard_recoil(ctx) -> None:
        """NP-D1's second write, for the Guard sent in ON THE FIELD and thrown
        back: every corps of its own side that fought, still under arms, loses
        heart — `battle_day`'s own rule and its own number, either side (golden
        rule 5). The first write (the lead it fell on) is the resolver's, as the
        Guard goes in (`combat.resolve_battle`)."""
        fought = (getattr(ctx, "field_setup", None) or {}).get("fought") or {}
        went_in = fought.get("guard") or [0, 0]
        if not any(went_in):
            return
        from backend.game_logic import battle_day as _battle_day
        if not _battle_day.the_guards_numbers_bite():
            return
        result = getattr(ctx, "battle_result", None) or {}
        outcome = str(result.get("outcome") or "")
        for hour, lead, parts, lost, side in (
                (went_in[0], ctx.marshal, ctx.atk_participants,
                 ("defender_victory", "defender_tactical_victory"), "attacker"),
                (went_in[1], ctx.enemy_marshal, ctx.def_participants,
                 ("attacker_victory", "attacker_tactical_victory"), "defender")):
            if not hour:
                continue
            if not (outcome in lost or bool((result.get(side) or {}).get("forced_retreat"))):
                continue
            seen = set()
            for corps in [lead] + list(parts or []):
                name = getattr(corps, "name", None)
                if not name or name in seen or int(getattr(corps, "strength", 0) or 0) <= 0:
                    continue
                seen.add(name)
                corps.adjust_morale(-_battle_day.GUARD_RECOIL)

    def _get_casualty_participants(self, primary, battle_region: str, nation: str,
                                    world: WorldState) -> list:
        """Get participating marshals for casualty distribution.

        Includes:
        - Primary combatant (always)
        - Same-nation allies in region: alive, not broken/retreating/recovering
        - Hostile+SUPPORT marshals (D3: participating for casualties, 0% coordination)

        Excludes:
        - Hostile marshals WITHOUT active SUPPORT order targeting primary (Non-Participating)

        Must be called BEFORE strategic orders are cleared so SUPPORT detection works.
        """
        participants = [primary]

        for m in world.marshals.values():
            if m.name == primary.name:
                continue
            if m.location != battle_region or m.nation != nation:
                continue
            if m.strength <= 0:
                continue
            if getattr(m, 'broken', False):
                continue
            if getattr(m, 'retreated_this_turn', False):
                continue
            if getattr(m, 'retreat_recovery', 0) > 0:
                continue

            # Hostile without SUPPORT = Non-Participating (D3/X4)
            rel = m.get_relationship(primary.name)
            if rel == -2:
                order = getattr(m, 'strategic_order', None)
                has_support = (
                    order is not None
                    and getattr(order, 'command_type', None) == "SUPPORT"
                    and getattr(order, 'target', None) == primary.name
                )
                if not has_support:
                    continue

            participants.append(m)

        return participants

    # Artillery takes 50% of proportional casualties when fighting
    # alongside non-artillery units (positioned behind front lines).
    ARTILLERY_CASUALTY_FACTOR = 0.5

    def _committed_weight(self, lead, p, late=()) -> float:
        """IQ5-R1: the men `p` actually ENGAGED on `lead`'s side — the lead's
        whole corps, a reinforcer's COMMITTED_ALPHA × strength × pair scale
        (the per-man term of `_committed_bodies`, so the split and the pool
        read ONE arithmetic). A participant who committed nothing weighs 0."""
        if lead is None or p is lead or p.name == lead.name:
            return float(p.strength)
        scale = self._weight_scale(lead, p, late)
        if scale <= 0.0:
            return 0.0
        return self.COMMITTED_ALPHA * float(p.strength) * scale

    def _distribute_casualties(self, raw_casualties: int, participants: list,
                               lead=None, late=()) -> dict:
        """Distribute casualties proportionally among participating marshals.

        Returns: dict of marshal_name -> int(casualties)

        Rules:
        - Proportional by strength fraction: marshal_strength / total_strength * raw_casualties
          IQ5-R1 (`BLEED_BY_THE_MEN_COMMITTED`, `lead` given): by the COMMITTED
          bodies instead — the lead's whole corps, each reinforcer's
          COMMITTED_ALPHA × strength × pair scale (the pool's own sizing).
        - Round DOWN each marshal's share (int())
        - Artillery rear-position advantage: when fighting alongside non-artillery
          units, artillery takes 50% of proportional share (the saved casualties
          are redistributed to front-line troops via the remainder mechanism)
        - Assign remainder to strongest non-artillery marshal (or strongest overall)
        - Share capped at marshal's current strength (can't go below 0)
        """
        if not participants:
            return {}

        # Filter out dead participants
        active = [p for p in participants if p.strength > 0]
        if not active:
            return {}

        by_committed = bool(BLEED_BY_THE_MEN_COMMITTED and lead is not None)
        if by_committed:
            weights = {p.name: self._committed_weight(lead, p, late) for p in active}
            total_strength = sum(weights.values())
            if total_strength <= 0:
                # Nobody committed a man (a lone lead at 0 cannot be here);
                # fall back to the full-strength split rather than divide by 0.
                by_committed = False
        if not by_committed:
            weights = {p.name: float(p.strength) for p in active}
            total_strength = sum(p.strength for p in active)
        if total_strength <= 0:
            return {}

        # Sort by weight descending (strongest first for remainder assignment)
        sorted_active = sorted(active, key=lambda p: weights[p.name], reverse=True)

        # Artillery casualty reduction: only when fighting with non-artillery allies
        has_non_artillery = any(not getattr(p, 'artillery', False) for p in active)

        # Compute proportional shares (round down)
        shares = {}
        for p in sorted_active:
            fraction = weights[p.name] / total_strength
            raw_share = int(raw_casualties * fraction)
            # Artillery positioned behind lines takes fewer casualties
            if getattr(p, 'artillery', False) and has_non_artillery:
                raw_share = int(raw_share * self.ARTILLERY_CASUALTY_FACTOR)
            shares[p.name] = raw_share

        # Assign remainder to strongest non-artillery marshal (artillery is
        # behind the lines so excess casualties fall on front-line troops).
        # Fall back to strongest overall if all participants are artillery.
        assigned = sum(shares.values())
        remainder = raw_casualties - assigned
        if remainder > 0:
            non_artillery = [p for p in sorted_active if not getattr(p, 'artillery', False)]
            remainder_target = non_artillery[0] if non_artillery else sorted_active[0]
            shares[remainder_target.name] += remainder

        # Cap each share at marshal's current strength.
        # NOTE (W-2): If capping reduces a share, the excess is NOT redistributed.
        # This means sum(shares) may be < raw_casualties in edge cases where a
        # small marshal would be killed multiple times over.  Acceptable: the
        # "lost" casualties represent overkill on a destroyed unit.
        for p in sorted_active:
            shares[p.name] = min(shares[p.name], p.strength)

        return shares

    @staticmethod
    def _side_fought_as_army(distribution, lead, raw: int, share: int) -> bool:
        """IQ-5 R1: is this side's casualty figure an ARMY's, not one man's?

        The predicate is the DISTRIBUTION, not the arithmetic: the side is
        an army when any OTHER participant bore casualties above 0. The old
        `raw != share` test labelled a LONE corps whenever the overkill cap
        (`_distribute_casualties` capping 1,534 at 1,500) or the `< 50 → 0`
        rubble rule in `take_casualties` separated the two numbers —
        measured 2 of 6 seeds on a lone Mack. `distribution is None` (the
        legacy 3-argument callers) falls back to the arithmetic."""
        if distribution is None:
            return int(raw) != int(share)
        lead_name = getattr(lead, "name", None)
        return any(int(v or 0) > 0 for name, v in distribution.items()
                   if name != lead_name)

    @staticmethod
    def _reconcile_report_survivors(battle_result, lead, defender,
                                    atk_distribution=None,
                                    def_distribution=None) -> None:
        """CO-5 (Combat Overhaul Phase 1): single-source the survivor count.

        In a coordinated battle resolve_battle builds the battle report from the
        LEAD-vs-lead casualties (battle_report derives attacker_remaining =
        original − whole-corps casualties), while the caller sets the event's
        `remaining` to the lead's strength AFTER distributing the total across
        all participants — so the report and the event disagreed in every
        multi-marshal battle (the "two-truths" bug, spec §3.1 / metric M4).

        Call this AFTER casualties have been distributed and applied (lead and
        defender strengths are final for the clash, before pursuit): both the
        report's casualty_summary and the event now read ONE canonical value —
        the lead's / defender-primary's actual post-battle strength. Reinforcer
        losses continue to be reported separately (reinforcement_messages).
        """
        report = battle_result.get("battle_report")
        if not isinstance(report, dict):
            return
        cs = report.get("casualty_summary")
        if not isinstance(cs, dict):
            return
        a_orig = int(cs.get("attacker_original", getattr(lead, "strength", 0)))
        d_orig = int(cs.get("defender_original", getattr(defender, "strength", 0)))
        a_remaining = int(getattr(lead, "strength", 0))
        d_remaining = int(getattr(defender, "strength", 0))
        cs["attacker_remaining"] = a_remaining
        cs["attacker_casualties"] = max(0, a_orig - a_remaining)
        cs["defender_remaining"] = d_remaining
        cs["defender_casualties"] = max(0, d_orig - d_remaining)
        # ══════════════════════════════════════════════════════════════
        # PT-D5 — TWO FIGURES, ONE LABEL.
        #
        # This function makes the report honest about the LEAD's own
        # corps. CA8-1 made the terminal line honest about the WHOLE
        # ARMY ("Ney's army 8,141"). Both are correct, and they printed
        # on consecutive lines under the identical word `Casualties:` —
        # "Ney's army 8,141" then "Casualties: Ney 2,171". A player who
        # sees two casualty figures for one battle stops trusting every
        # number in the game, which is CA8-1's own argument.
        #
        # The number stays. The label says whose losses it is — only
        # when it actually differs from the whole-army total, so a solo
        # battle's line is byte-identical.
        # ══════════════════════════════════════════════════════════════
        _raw_atk = int((battle_result.get("attacker") or {}).get(
            "casualties", cs["attacker_casualties"]))
        if not CombatExecutor.BOTH_SIDES_NAME_THEIR_SCOPE:
            cs["attacker_casualties_scope"] = (
                "own corps" if _raw_atk != cs["attacker_casualties"] else "")
            return
        # ══════════════════════════════════════════════════════════════
        # IQ-5 R1 (PR-X2) — BOTH SIDES, AND ONLY ARMIES.
        #
        # PT-D5 labelled the ATTACKER alone; the defender — the side the
        # player is on in every enemy-phase battle — printed "Casualties:
        # Ney 132" two lines below "Ney's army 12,866" (a 97x disagreement
        # under one word). The mirror is keyed on the distribution, not
        # `raw != share`, so a corps that fought alone is never labelled.
        #
        # The same predicate stamps `casualties_scope: "army"` on the event
        # side dicts — the SAME objects the enemy-phase event carries — so
        # the dialog can say whose losses it prints. Keys added only; the
        # mechanical `casualties` figure is untouched (R2).
        # ══════════════════════════════════════════════════════════════
        _raw_def = int((battle_result.get("defender") or {}).get(
            "casualties", cs["defender_casualties"]))
        _atk_army = CombatExecutor._side_fought_as_army(
            atk_distribution, lead, _raw_atk, cs["attacker_casualties"])
        _def_army = CombatExecutor._side_fought_as_army(
            def_distribution, defender, _raw_def, cs["defender_casualties"])
        cs["attacker_casualties_scope"] = "own corps" if _atk_army else ""
        cs["defender_casualties_scope"] = "own corps" if _def_army else ""
        for _side, _army in (("attacker", _atk_army), ("defender", _def_army)):
            _side_dict = battle_result.get(_side)
            if _army and isinstance(_side_dict, dict):
                _side_dict["casualties_scope"] = "army"

    @staticmethod
    def _rewrite_primary_casualties(description, atk_name, atk_raw, atk_share,
                                    def_name, def_raw, def_share):
        """Attribute a coordinated battle's casualties to the ARMY, not the man.

        resolve_battle formats the casualty line before the caller distributes
        casualties across participants, so it names the primary marshal with
        the entire corps' losses. This corrects the printed line for both the
        "Casualties: <name> <n>" (tactical/stalemate) and "suffered <n>
        casualties" (decisive-victory) templates.

        ────────────────────────────────────────────────────────────────────
        CA8-1 (creative audit, Aug 4 2026) — CONSCIOUS FLIP of the F1a fix
        (playtest bug audit, Jul 6 2026).

        F1a saw `Casualties: Ney 8,141` when Ney personally lost 2,171 and
        rewrote the figure DOWN to the primary's distributed share. That
        fixed the false personal attribution by breaking something worse:
        the terminal and the campaign log then reported the same battle's
        French casualties as `Ney 13` and `197` — a 15x disagreement,
        reproduced on every coordinated battle of the played campaign
        (`13,255/113` vs `13,255/514`; `Davout 56` vs `280`). A player who
        notices two casualty figures for one battle stops trusting every
        number in the game, including the true ones.

        Both readings were right about the defect and wrong about the fix:
        the number was never the problem, the possessive was. So the figure
        goes back to the whole-army total the log already prints, and the
        line names the army that took it. The per-marshal breakdown is
        carried by reinforcement_messages ("his supporting allies lost N"),
        now emitted for BOTH sides, so the parts still sum to the whole and
        nothing is double-counted.

        A side that fielded one corps has raw == share and is untouched —
        a solo battle still reads as the man.
        ────────────────────────────────────────────────────────────────────
        """
        if not description:
            return description
        for name, raw, share in ((atk_name, atk_raw, atk_share),
                                 (def_name, def_raw, def_share)):
            if raw == share:
                continue
            description = description.replace(
                f"{name} {raw:,}", f"{name}'s army {raw:,}")
            description = description.replace(
                f"{name} suffered {raw:,} casualties",
                f"{name}'s army suffered {raw:,} casualties")
        return description

    @staticmethod
    def _rewrite_lone_casualties(description, name, raw, applied):
        """IQ-5 review (F): a LONE side's printed figure, raw -> applied.

        The casualty phrases resolve_battle composes — "{name} suffered N
        casualties" and "{name} N" (the tactical / stalemate lists) — carry
        the raw figure. Bounded on both sides so "Ney 25" never rewrites
        "Ney 250" or "Ney 25,000", and a name that ends another name is not
        matched inside it."""
        if not description:
            return description
        old = re.escape(f"{int(raw):,}")
        new = f"{int(applied):,}"
        who = re.escape(str(name))
        description = re.sub(
            rf"(?<![A-Za-z]){who} suffered {old} casualties",
            lambda _m: f"{name} suffered {new} casualties", description)
        description = re.sub(
            rf"(?<![A-Za-z]){who} {old}(?!\d)(?!,\d)",
            lambda _m: f"{name} {new}", description)
        return description

    def _stamp_lone_applied(self, battle_result, side, name, raw, applied,
                            remaining) -> None:
        """IQ-5 review (F): one figure for a LONE side the rubble rule or
        the overkill cap destroyed — on every surface that prints it.

        R1 made the scope predicate the distribution, so a corps that fought
        alone is never labelled. But the raw figure resolve_battle computed
        (a 60-man corps "lost 28") still reached the event, the description
        and the log, while the report printed the applied loss (60) and the
        strength went to 0 — two figures under one bare name. This stamps
        the applied loss as DISPLAY keys (`applied_casualties` on the event
        side dict, `<side>_applied_casualties` on the log event), rewrites
        the description's casualty phrase, and makes the report agree (the
        coordinated reconcile already did; the solo report derived "60 ->
        31" for a destroyed corps). The mechanical `casualties` and the
        log's `<side>_casualties` are never touched (R2)."""
        applied = int(applied)
        sd = battle_result.get(side)
        if isinstance(sd, dict):
            sd["applied_casualties"] = applied
        log = battle_result.get("log_battle_event")
        if isinstance(log, dict):
            log[f"{side}_applied_casualties"] = applied
        battle_result["description"] = self._rewrite_lone_casualties(
            battle_result.get("description", ""), name, raw, applied)
        cs = (battle_result.get("battle_report") or {}).get("casualty_summary")
        if isinstance(cs, dict):
            cs[f"{side}_casualties"] = applied
            cs[f"{side}_remaining"] = int(remaining)

    def _apply_battle_effects_to_region(
        self,
        region_name: str,
        attacker_strength: int,
        defender_strength: int,
        world: 'WorldState',
        rng=None,
    ) -> None:
        """Apply war damage, stability hit, and building damage to a region after battle.

        Uses pre-battle troop counts for the 50k major battle threshold.
        Civilian buildings (markets, depots, training grounds) damaged by battle.
        Fortifications are immune — they're built to withstand combat and provide
        contested capture holdout value even after the defending army retreats.

        WS-11: `rng` — the battle's own stream — decides the 25% building rolls
        on a rolled campaign seed; None keeps them on the module `random`.
        """
        import random
        _dice = rng if rng is not None else random
        region = world.get_region(region_name)
        if not region:
            return
        combined = attacker_strength + defender_strength
        is_major = combined >= 50000
        region.apply_war_damage(0.20 if is_major else 0.10)
        region.stability = max(0, region.stability - 10)

        # Battle damages civilian buildings (not fortifications — forts are built to withstand combat
        # and their value is delaying capture via contested capture mechanic in 6.2.F)
        # Major battles (50k+ troops) always damage; normal battles 25% chance
        _wrecked = []
        for building in region.buildings:
            if building["type"] != "fortification" and not building.get("damaged", False):
                if is_major or _dice.random() < 0.25:
                    building["damaged"] = True
                    _wrecked.append(building["type"])
                    world.log_event({
                        "type": "building_damaged",
                        "region": region_name,
                        "building": building["type"],
                        "cause": "battle",
                    })

        # Watchtower battle damage (Phase 6 Fog - Session 35)
        # Active → damaged. Under construction → destroyed (none).
        wt = getattr(region, 'watchtower', 'none')
        if wt == "active":
            if is_major or _dice.random() < 0.25:
                region.watchtower = "damaged"
                _wrecked.append("watchtower")
                world.log_event({
                    "type": "building_damaged",
                    "region": region_name,
                    "building": "watchtower",
                    "cause": "battle",
                })
        elif wt == "under_construction":
            # Under construction + battle → destroyed
            region.watchtower = "none"
            region.watchtower_turns_remaining = 0
            _wrecked.append("watchtower")
            world.log_event({
                "type": "building_damaged",
                "region": region_name,
                "building": "watchtower",
                "cause": "battle",
            })

        # ══════════════════════════════════════════════════════════════
        # The damage announces itself (user-directed follow-up to the WO
        # slice 8 in-game pass).
        #
        # `building_damaged` was logged five times over and notified ZERO
        # times: the campaign log kept a row, the map tooltip and the
        # ledger marked it if you went looking, and the region panel —
        # the surface carrying the Repair chip — said nothing at all. So
        # a battle wrecked your market and you found out by accident.
        #
        # ONE notification per region per pass, carrying the count, never
        # one per building: a major battle marks every civilian work plus
        # the watchtower, and a per-building title would both defeat the
        # collector's repeat-collapse and spray the 50-row cap.
        #
        # Scoped to a battle in a province WE STILL HOLD. Control does not
        # change here (capture is resolved elsewhere), so `region.controller`
        # is the honest owner at the moment of damage — unlike the plunder
        # path, where the province has ALREADY flipped to the sacker and
        # this same check would be inverted. A sack is deliberately NOT
        # notified: losing the province already announces itself, while a
        # battle in a province you keep is the silent case.
        # ══════════════════════════════════════════════════════════════
        if _wrecked and region.controller == world.player_nation:
            from backend.notifications import (
                BUILDINGS_DAMAGED, NotificationPriority, create_notification,
            )
            _names = [humanize_entity_name(w).lower() for w in _wrecked]
            _list = (_names[0] if len(_names) == 1
                     else ", ".join(_names[:-1]) + f" and {_names[-1]}")
            world.notifications.add(create_notification(
                notification_type=BUILDINGS_DAMAGED,
                priority=NotificationPriority.NORMAL,
                title=(f"{'Works' if len(_names) > 1 else 'A work'} "
                       f"damaged at {region_name}"),
                message=(
                    f"The fighting at {region_name} has wrecked our "
                    f"{_list}. Damaged works pay nothing and cost nothing "
                    f"to keep until they are repaired."),
                turn_created=int(world.current_turn),
                details={"region": region_name,
                         "count": int(len(_wrecked)),
                         "cause": "battle"},
            ))

    def _log_battle_event(self, battle_result: Dict, location: str, world) -> None:
        """Extract and log the battle event from a combat result dict."""
        event = battle_result.get("log_battle_event")
        if event:
            event = event.copy()
            event["location"] = location
            world.log_event(event)

    def _process_combat_notifications(self, battle_result: Dict, attacker, defender, world) -> None:
        """Create notifications for combat side effects (counter-punch earned, drill cancelled)."""
        from backend.notifications import (
            create_notification, NotificationPriority,
            COUNTER_PUNCH_EARNED, DRILL_CANCELLED,
        )
        player_nation = getattr(world, 'player_nation', 'France')

        # Counter-punch earned: defender earned a free attack
        # PL-2: Dedup across turns — only one counter-punch notification per marshal at a time
        if battle_result.get("counter_punch_earned"):
            if getattr(defender, 'nation', '') == player_nation:
                already_has = any(
                    n.get("type") == COUNTER_PUNCH_EARNED
                    and n.get("details", {}).get("marshal") == defender.name
                    for n in world.notifications.get_pending()
                )
                if not already_has:
                    # Chunk 9 (Step 7 slice 8): the row's message and its
                    # button come from the ONE reader the dispatch uses.
                    from backend.game_logic.dispatch import counter_punch_notice
                    # S14E-X147: the button's tooltip carries the muster, built
                    # once here (the restate on every rail read only carries it).
                    _cp = counter_punch_notice(defender, world, with_muster=True)
                    world.notifications.add(create_notification(
                        notification_type=COUNTER_PUNCH_EARNED,
                        priority=NotificationPriority.HIGH,
                        title=f"{defender.name} — free attack!",
                        # PT-H6: ONE usable turn, not two. The notification
                        # fires on an ENEMY-PHASE defensive win, and
                        # `_process_tactical_states` ticks the counter
                        # inside the same `advance_turn` — so `turns` is
                        # already 1 when the player regains control and
                        # 0 at his next end turn. `combat.py:701`'s own
                        # comment says "Survives one turn transition"; the
                        # copy said two.
                        message=_cp["message"],
                        turn_created=int(world.current_turn),
                        details=_cp["details"],
                    ))

        # Drill cancelled: defender's drill training destroyed
        if battle_result.get("drill_cancelled"):
            if getattr(defender, 'nation', '') == player_nation:
                world.notifications.add(create_notification(
                    notification_type=DRILL_CANCELLED,
                    priority=NotificationPriority.HIGH,
                    title=f"{defender.name} drill lost",
                    message=f"{defender.name}'s drill training was destroyed by the enemy attack. All progress lost — must restart from scratch.",
                    turn_created=int(world.current_turn),
                    details={"marshal": defender.name},
                ))

    def _handle_forced_retreat(
        self,
        battle_result: Dict,
        attacker,
        defender,
        world: 'WorldState',
        rng=None,
    ) -> str:
        """
        Handle forced retreat for broken armies after combat.

        WS-11: `rng` — the battle's own stream — rides on to the rout and the
        fate rolls when the campaign's seed is rolled.

        When morale drops below 25%, the army is forced to retreat.
        - If safe retreat exists: normal retreat to that location
        - If SURROUNDED (no safe retreat): Army is BROKEN
          - Teleports to spawn_location (capital) with 3-10% of forces
          - Takes 4 turns to recover
          - Can ONLY recruit during recovery

        Returns message describing any forced retreats or broken armies.
        """
        retreat_messages = []
        # FA-S17-11: who was free when the guns fell silent — so the pass can
        # tell whether IT took him, rather than reporting a captivity that
        # began somewhere else.
        _free_before = {m.name for m in (attacker, defender)
                        if m is not None and not getattr(m, "captured_by", "")}

        _rng_kw = {"rng": rng} if rng is not None else {}

        # Check attacker forced retreat
        if battle_result.get("attacker", {}).get("forced_retreat"):
            if attacker and attacker.strength > 0:
                msg = self._apply_forced_retreat_or_break(attacker, defender, world, **_rng_kw)
                if msg:
                    retreat_messages.append(msg)
                _baggage = self._tell_orders_taken(world)
                if _baggage:
                    retreat_messages.append(_baggage)

        # Check defender forced retreat
        if battle_result.get("defender", {}).get("forced_retreat"):
            if defender and defender.strength > 0:
                msg = self._apply_forced_retreat_or_break(defender, attacker, world, **_rng_kw)
                if msg:
                    retreat_messages.append(msg)
                _baggage = self._tell_orders_taken(world)
                if _baggage:
                    retreat_messages.append(_baggage)

        self._stamp_capture_on_report(battle_result, attacker, defender,
                                      _free_before)

        # VP-M1 "The Fortunes of War" (GE-D1, Sept 25, 2026): the ONE roll
        # for the losing side's lead, at the seam both combat copies share
        # (the attack and the glorious charge both come through here), AFTER
        # the rout and the capture have had their say — a man taken or
        # rubbled on the field never rolls; a man who walked off it beaten
        # may be carried off it wounded, or not at all.
        try:
            from backend.game_logic import fortunes_of_war
            fate = fortunes_of_war.roll(
                world, battle_result, attacker, defender,
                field=str(getattr(defender, "location", "") or ""))
        except Exception as exc:
            _errors.report(exc, "combat_executor.CombatExecutor._handle_forced_retreat: import backend.game_logic")
            fate = None
        if fate and fate.get("message"):
            battle_result["fortunes_of_war"] = dict(fate)
            retreat_messages.append(str(fate["message"]))

        if retreat_messages:
            return "\n" + "\n".join(retreat_messages)
        return ""

    @staticmethod
    def _stamp_battle_clock(world, attacker_nation, defender_nation) -> None:
        """S14E-X118: both courts of a battle fought this turn, on the WORLD's
        own record (`stamp_battle_turn`, the armed peace's clock — S14E-35).
        Called from `_post_combat_pipeline` step 6.5 and nowhere else for the
        pair, so every path that records a battle restarts the fuse alike."""
        battle_turn = int(world.current_turn)
        world.stamp_battle_turn(attacker_nation, battle_turn)
        world.stamp_battle_turn(defender_nation, battle_turn)

    def _post_combat_pipeline(self, ctx: dict, world: 'WorldState') -> dict:
        """
        Centralized post-combat state recording and tracking.

        Called by all 5 combat paths after path-specific resolution.
        Ensures every combat path runs every recording step, preventing
        the "path X missing step Y" bugs found in every audit.

        Args:
            ctx: Combat context with keys:
                attacker (Marshal): attacking marshal
                defender (Marshal or None): defending marshal (None for garrison)
                defender_nation (str): nation of the defender
                battle_region (str): region name where battle occurred
                outcome (str): e.g. 'attacker_victory', 'defender_victory'
                attacker_won (bool)
                defender_won (bool)
                attacker_casualties (int)
                defender_casualties (int)
                pre_battle_attacker_strength (int)
                pre_battle_defender_strength (int)
                battle_result (dict or None): from resolve_battle()
                conquered (bool): whether territory was captured

                # Path flags
                is_bombardment (bool): ranged bombardment (limited recording)
                is_garrison (bool): garrison assault (custom authority)
                is_glorious_charge (bool): cavalry charge
                is_auto_bombardment_kill (bool): defender killed by prep fire

                # Optional
                attacker_artillery (list): for relationship processing
                defender_artillery (list): for relationship processing
                skip_log_battle_event (bool): caller handles its own event log
                skip_idle_reset (bool): caller already reset idle
                skip_exhaustion (bool): caller handles exhaustion
                skip_cannon_fire_record (bool): caller already recorded
                skip_war_damage (bool): caller already applied war damage
                skip_intel_update (bool): caller already updated intel
                skip_coordination_clear (bool): caller already cleared
                coordination_regions (iterable): extra regions the
                    coordination stamp was computed over — required when the
                    attacker has already advanced before this call

        Returns:
            dict with:
                vindication_msg (str): vindication message for display
                relationship_changes (list): relationship change records
        """
        attacker = ctx['attacker']
        defender = ctx.get('defender')
        defender_nation = ctx.get('defender_nation', defender.nation if defender else '')
        battle_region = ctx['battle_region']
        outcome = ctx.get('outcome', '')
        attacker_won = ctx.get('attacker_won', False)
        defender_won = ctx.get('defender_won', False)
        atk_casualties = ctx.get('attacker_casualties', 0)
        def_casualties = ctx.get('defender_casualties', 0)
        pre_atk = ctx.get('pre_battle_attacker_strength', 0)
        pre_def = ctx.get('pre_battle_defender_strength', 0)
        # WS-13: the odds of the field - the men each side put on it - for
        # "outnumbered" / "outnumbering" (authority, the glory point, the
        # no-stomp win); the war-damage and war-score readers keep pre_*.
        odds_atk, odds_def = _the_odds_of_the_field(ctx, pre_atk, pre_def)
        battle_result = ctx.get('battle_result')
        conquered = ctx.get('conquered', False)

        is_bombardment = ctx.get('is_bombardment', False)
        is_garrison = ctx.get('is_garrison', False)
        is_auto_kill = ctx.get('is_auto_bombardment_kill', False)

        pipeline_out = {
            'vindication_msg': '',
            'relationship_changes': [],
        }

        # ── 1. Clear coordination fields ──
        # CA8-19(i): `attacker.location` is only the stamped region while the
        # attacker has not moved yet. Paths that advance BEFORE calling the
        # pipeline (the auto-bombardment-kill exit) must name the region the
        # stamp was computed over via `coordination_regions`, or the origin's
        # allies keep a bonus nothing will ever clear.
        if not ctx.get('skip_coordination_clear'):
            involved = {attacker.location, battle_region}
            involved.update(ctx.get('coordination_regions') or ())
            if defender and getattr(defender, 'strength', 0) > 0:
                involved.add(defender.location)
            self._clear_coordination_fields(involved, world)

        # ── 2. Log battle event ──
        if (battle_result and not is_bombardment and not is_garrison
                and not is_auto_kill and not ctx.get('skip_log_battle_event')):
            self._log_battle_event(battle_result, battle_region, world)

        # ── 3. Combat notifications ──
        if (battle_result and not is_bombardment and not is_garrison
                and not is_auto_kill and not ctx.get('skip_combat_notifications')):
            if defender:
                self._process_combat_notifications(battle_result, attacker, defender, world)

        # ── 4. Fog of War intel update ──
        # BA2-X20: for those who fought in it (`intel_surfaces.battle_lights_field`);
        # for the rest of Europe a great battle, or an ally's in a shared war,
        # is news (`battle_news` — the review, lane 4: this road told nobody).
        from backend.game_logic import intel_surfaces as _surf
        if not ctx.get('skip_intel_update'):
            if _surf.battle_lights_field(world, battle_region, attacker, defender):
                world.update_intel_from_battle(battle_region, world.current_turn)
            elif (battle_result and defender is not None
                  and not is_bombardment and not is_garrison):
                from backend.game_logic import battle_news as _news
                _news.of_a_battle(world, battle_region, attacker, defender,
                                  {"outcome": outcome},
                                  int(pre_atk or 0) + int(pre_def or 0),
                                  road="guns" if is_auto_kill else "charge")

        # ── 5. War damage to region ──
        if not is_bombardment and not ctx.get('skip_war_damage'):
            self._apply_battle_effects_to_region(
                battle_region, pre_atk, pre_def, world,
                # WS-11: the caller's battle stream, when it has one
                **({"rng": ctx['rng']} if ctx.get('rng') is not None else {}))

        # ── 6. Idle reset ──
        if not ctx.get('skip_idle_reset'):
            attacker.idle_turns = 0
            attacker.acted_this_turn = True

        # ── 6.5 S14E-X118: the battle-record step for the armed peace's clock ──
        # Every non-bombardment battle — the main attack, a garrison assault
        # that falls or holds, a charge, a preparatory barrage that destroys
        # its man — stamps BOTH courts once, here. Only the main attack path
        # used to (its W6-1 block), so a France that fought nothing else read
        # "quiet". Never skipped by a `skip_*` flag: those name steps a caller
        # already ran, and no caller runs this one.
        if not is_bombardment:
            self._stamp_battle_clock(world, attacker.nation, defender_nation)

        # ── 7. Record battle for cannon fire detection ──
        if not ctx.get('skip_cannon_fire_record'):
            def_name = defender.name if defender else f"{battle_region}_garrison"
            world.record_battle(battle_region, attacker.name, def_name, outcome)

        # ── 8. Record battle for diplomacy war score ──
        if not ctx.get('skip_diplo_record'):
            from backend.game_logic.diplomacy import record_battle as record_diplo_battle
            from backend.game_logic.war_contribution import detect_battle_theater
            diplo_winner = None
            if attacker_won:
                diplo_winner = attacker.nation
            elif defender_won:
                diplo_winner = defender_nation
            if diplo_winner:
                # Imperial Settlement B2: theater-aware emitter — pass one-hop
                # adjacency participants + theater strength so allies near the
                # battle receive battle-bucket credit (spec §9.4 line 717).
                theater = detect_battle_theater(
                    world,
                    battle_region=battle_region,
                    attacker_nation=attacker.nation,
                    defender_nation=defender_nation,
                    attacker_marshal_name=getattr(attacker, "name", None),
                    defender_marshal_name=getattr(defender, "name", None),
                    attacker_pre_battle_strength=int(pre_atk),
                    defender_pre_battle_strength=int(pre_def),
                )
                record_diplo_battle(
                    world,
                    attacker_nation=attacker.nation,
                    defender_nation=defender_nation,
                    winner_nation=diplo_winner,
                    attacker_casualties=int(atk_casualties),
                    defender_casualties=int(def_casualties),
                    location=battle_region,
                    war_id=(theater or {}).get("war_id"),
                    attacker_participants=(theater or {}).get("attacker_participants"),
                    defender_participants=(theater or {}).get("defender_participants"),
                    nation_theater_strength=(theater or {}).get("nation_theater_strength"),
                    cannonade=bool(ctx.get('is_bombardment')),   # WS-R12
                )
                # S14E-D14 / S14E-X98 / S14E-X101 (S14f p3): the pair's STORED
                # score follows its battle - the dead (a sub-floor skirmish
                # moves the blood) and the record - not End Turn alone.
                # S14E-X248: and the THIRD pairs the battle's province stands
                # in (the war score's capital component reads who stands in a
                # capital: a besieger of a third court's capital beaten here
                # moved THAT pair, stale until End Turn).
                world.recalculate_battle_war_scores(
                    battle_region, attacker.nation, defender_nation)
            else:
                # PT-J2 review round [P2-3]: a DRAWN battle
                # (mutual_destruction / stalemate) never reaches
                # record_battle — no winner, no row — but its dead are
                # the bloodiest the war produces, and the out-bled 2:1
                # stalemate is the blood component's own founding case
                # (DR-1). The ledger accrues directly; battle_records
                # stays winner-only (its counts and decay must not see
                # a winnerless row). S14E-X201: the drawn battle is also
                # COUNTED as a battle fought (`record_drawn_battle`).
                # S14E-X244 / S14E-D21: and credits the settlement buckets
                # on blood (the theater of the battle's province, the
                # principals' pre-battle strengths); S14E-X248: the third
                # pairs the province stands in are stamped.
                world.record_drawn_battle(
                    attacker.nation, defender_nation,
                    int(atk_casualties), int(def_casualties),
                    battle_region,
                    a_marshal=getattr(attacker, "name", None),
                    b_marshal=getattr(defender, "name", None),
                    a_pre=int(pre_atk), b_pre=int(pre_def))

        # ── 8.5 GE-1: the campaign's own record (display only, GR6) ──
        # One battle, once, for the player's side — every combat path passes
        # this pipeline exactly once (the world_state auto-charge, the one
        # path outside it, mirrors the call). A ranged bombardment is not a
        # battle (it passes `attacker_won=True` to the war-score record, the
        # reason `diplomacy.record_battle` is the wrong counting seam).
        if not is_bombardment:
            _ge_player = getattr(world, 'player_nation', '')
            _ge_side = ('attacker' if attacker.nation == _ge_player else
                        'defender' if defender_nation == _ge_player else '')
            if _ge_side:
                from backend.game_logic import game_end as _ge
                _ge_br = battle_result if isinstance(battle_result, dict) else {}
                if _ge_side == 'attacker':
                    _ge_won, _ge_lost = attacker_won, defender_won
                    _ge_inf, _ge_suf = def_casualties, atk_casualties
                    _ge_enemy, _ge_lead = defender_nation, attacker
                else:
                    _ge_won, _ge_lost = defender_won, attacker_won
                    _ge_inf, _ge_suf = atk_casualties, def_casualties
                    _ge_enemy, _ge_lead = attacker.nation, defender
                _ge.count_battle(
                    world, player_side=_ge_side,
                    won=bool(_ge_won), lost=bool(_ge_lost),
                    inflicted=int(_ge_inf or 0), suffered=int(_ge_suf or 0),
                    name=str(_ge_br.get('battle_name') or (
                        f"the assault on {battle_region}" if is_garrison
                        else f"the fighting at {battle_region}")),
                    region=battle_region, enemy=_ge_enemy,
                    in_person=bool(_ge_lead is not None
                                   and getattr(_ge_lead, 'is_sovereign', False)))

        # ── 9. Set last_combat_result ──
        if not is_bombardment and not ctx.get('skip_last_combat_result'):
            # CR-7-4 item 5: stamp the TURN beside the result, both sides,
            # so `until the battle is won` can tell this order's battle
            # from one fought before the order was issued. `Marshal.
            # last_combat_turn` had no reader anywhere in the backend.
            attacker.last_combat_turn = int(world.current_turn)
            if defender and defender.name in world.marshals:
                defender.last_combat_turn = int(world.current_turn)
            if attacker_won:
                attacker.last_combat_result = "victory"
                if defender and defender.name in world.marshals:
                    defender.last_combat_result = "defeat"
            elif defender_won:
                attacker.last_combat_result = "defeat"
                if defender and defender.name in world.marshals:
                    defender.last_combat_result = "victory"
            elif 'mutual_destruction' in outcome:
                attacker.last_combat_result = "defeat"
                if defender and defender.name in world.marshals:
                    defender.last_combat_result = "defeat"
            else:
                attacker.last_combat_result = "stalemate"
                if defender and defender.name in world.marshals:
                    defender.last_combat_result = "stalemate"

        # ── 9.5 Jealousy battle resolution (v3.2, EC-F) ──
        # A grievance this battle satisfies clears BEFORE the Win/Loss
        # relationship step so the derived -1 restores first. Participant
        # sets mirror step 10's (relationship.get_battle_participants).
        jealousy_atk_parts = None
        jealousy_def_parts = None
        if (not is_bombardment and not is_auto_kill and not is_garrison
                and battle_result and not ctx.get('skip_jealousy')):
            from backend.game_logic import jealousy as _jealousy
            from backend.game_logic.relationship import get_battle_participants
            jealousy_atk_parts = get_battle_participants(
                attacker, battle_region, attacker.nation, world)
            jealousy_def_parts = get_battle_participants(
                defender, battle_region, defender_nation, world) if defender else []
            _jl_pipe_res = _jealousy.check_battle_resolution(
                world, attacker, defender, attacker_won, defender_won,
                int(odds_atk), int(odds_def),
                attacker_participants=jealousy_atk_parts,
                defender_participants=jealousy_def_parts,
                defender_broken=bool(defender and getattr(defender, 'broken', False)),
                defer_dispatch=True,
                # F6 (row EP, LV-17): where it was settled, for the card
                # that may reopen it next turn.
                battle_region=battle_region)
            # A7 (CA9 row 3): the shared seam finally reports itself. This
            # is the ONLY composer for the glorious charge (`:_glorious`),
            # which resolves grievances and ships a battle_report and has
            # never carried a note. At the `_execute_attack` caller the
            # resolutions are already spent, so this writes at most the
            # still-aggrieved arm and `_execute_attack`'s own richer note
            # overwrites it a few hundred lines later — hence `not in`,
            # never an unconditional assignment.
            _jl_pipe_note, _jl_pipe_named = \
                _jealousy.compose_battle_jealousy_note(
                    world, (attacker, defender), _jl_pipe_res)
            _jl_pipe_report = (battle_result or {}).get("battle_report")
            if _jl_pipe_note:
                pipeline_out['jealousy_note'] = _jl_pipe_note
                if isinstance(_jl_pipe_report, dict) \
                        and "jealousy_note" not in _jl_pipe_report:
                    _jl_pipe_report["jealousy_note"] = _jl_pipe_note
            if not isinstance(_jl_pipe_report, dict):
                _jl_pipe_named = []   # nothing delivered — the bullet is owed
            _jealousy.emit_unreported_resolutions(
                world, _jl_pipe_res, _jl_pipe_named)

        # ── 10. Win/Loss Relationships ──
        if (not is_bombardment and not is_garrison and battle_result
                and defender and not ctx.get('skip_relationships')):
            from backend.game_logic.relationship import process_battle_relationships
            kwargs = {}
            if ctx.get('attacker_artillery'):
                kwargs['attacker_artillery'] = ctx['attacker_artillery']
            if ctx.get('defender_artillery'):
                kwargs['defender_artillery'] = ctx['defender_artillery']
            if ctx.get('rng') is not None:
                kwargs['rng'] = ctx['rng']  # WS-11
            relationship_changes = process_battle_relationships(
                attacker, defender, battle_result, battle_region, world, **kwargs
            )
            for rc in relationship_changes:
                world.log_event({
                    "type": "relationship_change",
                    "marshal": rc["marshal"],
                    "toward": rc["toward"],
                    "change": rc["change"],
                    "new_value": rc["new_value"],
                    "new_label": rc["new_label"],
                    "direction": rc["direction"],
                    "nation": rc["nation"],
                    "location": battle_region,
                })
            pipeline_out['relationship_changes'] = relationship_changes

        # ── 10.5 Glory recording + §6b rivalry transitions (v3.2) ──
        # AFTER relationships (spec §0.2 item 4). Primaries score the full
        # formula, participants base ±1. NOTE: the main attack path runs its
        # relationship processing inline BEFORE this pipeline call
        # (skip_relationships=True) — glory here is still strictly after it.
        #
        # CA8-19(ii): `not is_garrison` is now STATED, and it replaces a
        # discriminator that could never be true. Spec §1 authors "Garrison
        # stomp: +0 (defeating a garrison — no glory in that)", and §0.2 item 4
        # implemented that as an `is_garrison` argument to record_battle_glory.
        # No production call site could ever supply it: both garrison ctxs pass
        # `battle_result: None` (the path never calls resolve_battle), so this
        # guard's `battle_result` term already excluded them — the exemption
        # was satisfied by accident, and the argument was dead from the commit
        # that introduced it. A garrison assault is outside the glory ladder in
        # BOTH directions, which is a stronger rule than a caller-supplied flag
        # and cannot be defeated by a caller forgetting to pass it.
        # DIVERGENCE ON RECORD, owner = the CA8-19 parity gate: spec §1's
        # DEFEATS block exempts only "Garrison defense", so a marshal REPULSED
        # from a garrison should read "Base: −1 per defeat". He scores 0 here.
        # Wiring that arm means ungating step 9.5 too, which mutates
        # `jealous_of` — drama-system behaviour with M7 exposure that belongs
        # with the parity work, not in a copy sweep.
        if (not is_bombardment and not is_auto_kill and not is_garrison
                and battle_result and not ctx.get('skip_jealousy')):
            from backend.game_logic import jealousy as _jealousy
            _jealousy.record_battle_glory(
                world, attacker, defender, attacker_won, defender_won,
                int(atk_casualties), int(def_casualties),
                conquered=bool(conquered),
                pre_attacker_strength=int(odds_atk),
                pre_defender_strength=int(odds_def),
                attacker_participants=jealousy_atk_parts,
                defender_participants=jealousy_def_parts,
                # NP-V: the Shadow reads the verdict computed where the
                # AURA was stamped — the true battle sides, before the
                # victor advanced and before the A-D4 hostile filter.
                # Absent (garrison/charge paths that set no key) it falls
                # back to the participant scan, byte-identically.
                attacker_shadow=ctx.get('attacker_sovereign_present'),
                defender_shadow=ctx.get('defender_sovereign_present'),
                place=str(battle_region or ""))       # row MC: the field
            _jealousy.check_rivalry_transitions(
                world, pipeline_out.get('relationship_changes'))

        # ── 11. Vindication ──
        if not is_bombardment:
            if world.vindication_tracker.has_pending(attacker.name):
                if attacker_won:
                    vind_outcome = "victory"
                elif defender_won:
                    vind_outcome = "defeat"
                else:
                    vind_outcome = "draw"
                # SR-2e AAR-11: only this battle's own order is judged.
                vindication_result = world.vindication_tracker.resolve_battle(
                    marshal_name=attacker.name,
                    result=vind_outcome,
                    game_state=world,
                    defender_name=getattr(defender, 'name', None),
                    battle_region=battle_region,
                )
                if vindication_result:
                    pipeline_out['vindication_msg'] = f"\n\n{vindication_result['message']}"
                    pipeline_out['vindication_result'] = vindication_result

        # ── 12. Authority: major victory / defeat ──
        if not is_bombardment and not is_garrison:
            player_nation = world.player_nation
            player_is_attacker = attacker.nation == player_nation
            player_is_defender = defender_nation == player_nation

            if player_is_attacker or player_is_defender:
                atk_won_auth = attacker_won
                def_won_auth = defender_won
                player_won = (player_is_attacker and atk_won_auth) or (player_is_defender and def_won_auth)
                player_lost = (player_is_attacker and def_won_auth) or (player_is_defender and atk_won_auth)

                # NP-2 §5.4: the Emperor's prestige rides his own battles.
                # A battle the sovereign PERSONALLY commanded (battle lead)
                # moves the throne: +2 on victory, -5 on defeat (N4/N5) —
                # alongside the existing outnumbered/capital arms, and the
                # cascade (defiance floors, trust rates, vassal drift,
                # jealousy acceleration) rides existing derivations free.
                _player_lead = attacker if player_is_attacker else defender
                _emperor_led = bool(
                    _player_lead is not None
                    and getattr(_player_lead, 'is_sovereign', False))
                # GE-1 review round: a sovereign killed in this battle has no
                # court to hear of it — no prestige moves and no note is
                # addressed to a living Emperor on a war that is over.
                if _emperor_led and _player_lead.name not in world.marshals:
                    _emperor_led = False

                if player_won:
                    outnumbered = odds_atk < odds_def
                    if player_is_defender:
                        outnumbered = odds_def < odds_atk
                    capital_captured = False
                    if conquered:
                        cap_reg = world.get_region(battle_region)
                        if cap_reg and getattr(cap_reg, 'is_capital', False):
                            capital_captured = True
                    # AU-1: through the one writer, the field named as the cause
                    from backend.game_logic import standing as _standing
                    if outnumbered or capital_captured:
                        _standing.move(world, player_nation, +5,
                                       "capital_taken" if capital_captured else "field_won",
                                       battle=battle_region)
                    if _emperor_led:
                        _standing.move(world, player_nation, +2, "own_hand_won", battle=battle_region)
                        # NP-V: the prestige was moving silently. A
                        # battle under the Emperor's own hand read
                        # exactly like one of Ney's — "mechanically yes,
                        # experientially no" (review lens 7).
                        pipeline_out['sovereign_prestige_msg'] = (
                            "\n\nThe Emperor commanded in person, "
                            "and Europe saw it: Authority +2.")
                    # AU-2b (§5.5): a laurel victory's Bulletin and the honour's
                    # payback (inert until AU-3a writes the mark), on the throne's line
                    _ours, _theirs = ((atk_casualties, def_casualties) if player_is_attacker
                                      else (def_casualties, atk_casualties))
                    _base, _repaid = _standing.bulletin(world, player_nation, battle_region, _ours, _theirs)
                    if _base:
                        pipeline_out['sovereign_prestige_msg'] = (
                            pipeline_out.get('sovereign_prestige_msg', '')
                            + _standing.bulletin_line(_base, _repaid, battle_region))
                    if _player_lead is not None:
                        _standing.honour_repaid(world, player_nation, str(getattr(_player_lead, 'name', '') or ''))
                elif player_lost:
                    outnumbering = odds_atk > odds_def
                    if player_is_defender:
                        outnumbering = odds_def > odds_atk
                    # AU-19 (BUG_FIXES.md §AU): a capital is lost only by its
                    # defender, when it falls in this battle (`standing.capital_lost_by`)
                    from backend.game_logic import standing as _standing
                    capital_lost = _standing.capital_lost_by(world, player_nation, battle_region,
                                                             player_is_defender, bool(conquered))
                    if outnumbering or capital_lost:
                        _standing.move(world, player_nation, -5,
                                       "capital_lost" if capital_lost else "field_lost",
                                       battle=battle_region)
                    if _emperor_led:
                        _standing.move(world, player_nation, -5, "own_hand_lost", battle=battle_region)
                        # NP-V: and the defeat is the half that had to be
                        # felt — this is the sentence that makes the
                        # cracking aura legible as a CONSEQUENCE.
                        from backend.models.authority import (
                            sovereign_aura_strength,
                        )
                        _aura = sovereign_aura_strength(world, player_nation)
                        _tail = ("" if _aura >= 0.999 else
                                 " Europe has begun to notice that he can "
                                 "be beaten.")
                        pipeline_out['sovereign_prestige_msg'] = (
                            "\n\nThe Emperor commanded in person, "
                            "and the field was lost. The court will hear "
                            f"of it: Authority −5.{_tail}")
            # AU-4 (§5.7): each court's side of the field — the player's rules, AI
            # against AI included; behind `standing.courts_move()` (arm AUC)
            from backend.game_logic import standing as _court_standing
            # BA6-R4 (BA-6's review): WS-13's sibling - the courts' "outnumbered"
            # reads the men each side put on the field, as the player's does
            _court_standing.courts_battle(
                world, battle_region, attacker.nation, defender_nation, attacker_won, defender_won,
                odds_atk, odds_def, bool(conquered), attacker, defender, atk_casualties, def_casualties)

        # ── 13. Coalition: threat + war exhaustion ──
        if not is_bombardment:
            from backend.game_logic.coalition import (
                add_threat, add_war_exhaustion_from_battle, add_coalition_shock,
                add_war_exhaustion_from_draw,
            )
            france = world.player_nation
            total_cas = int(atk_casualties) + int(def_casualties)

            # AI-4a step 5 (Stage D): threat's target is the ACTOR — the
            # winner whose deed scares Europe. France's own slot is written
            # by exactly the same events as before (pin 16a byte-identical);
            # a non-player victor now accrues into its own slot instead of
            # nothing. Coalition shock keeps its France-arm gating verbatim
            # (members' WE feeds separate-peace acceptance — widening it is
            # a behaviour change this migration must not smuggle in).
            _third_party_battle = (
                getattr(world, "sovereign_map", "legacy") == "europe"
                and france not in (attacker.nation, defender_nation)
            )
            # DDB-42 (Pre-Deploy S13b part 2): a win in a province the victor
            # owns — driving an invader from its own soil — is no conquest
            # (EB-4.3's rule, applied to the province, not only the role): it
            # adds no alarm. The war exhaustion and the coalition shock it
            # deals stand (the ruling is "no threat", nothing more).
            _own_soil = battle_win_on_own_soil(world, battle_region, attacker.nation,
                                               conquered=bool(conquered))
            if attacker_won and attacker.nation:
                if not _own_soil:
                    add_threat(world, BATTLE_WIN_ALARM, "battle_win", target=attacker.nation)
                # Decisive: ratio > 2:1 AND total > 10,000
                if int(def_casualties) > 0 and int(atk_casualties) > 0:
                    ratio = int(def_casualties) / int(atk_casualties)
                elif int(def_casualties) > 0:
                    ratio = 999
                else:
                    ratio = 0
                if ratio > 2 and total_cas > 10000:
                    if not _own_soil:
                        add_threat(world, DECISIVE_VICTORY_ALARM, "decisive_victory", target=attacker.nation)
                    if defender and attacker.nation == france:
                        add_coalition_shock(defender_nation, world)
                if conquered:
                    cap_reg = world.get_region(battle_region)
                    # S14G-1 / S14G-D1 (Pre-Deploy S14h part 1): the +15 read
                    # "conquered AND a capital" with no check of whose capital
                    # or whose hand it ended in — retaking an ALLY's capital
                    # from the enemy scored as the conquest of an enemy
                    # capital (Munich: 84 -> 100 in one turn). A liberation
                    # hands the capital back: no alarm.
                    if (cap_reg and getattr(cap_reg, 'is_capital', False)
                            and not ctx.get('liberated')):
                        add_threat(world, 15, "capital_capture", target=attacker.nation)
                if attacker.nation == france:
                    add_war_exhaustion_from_battle(defender_nation, int(def_casualties), world)
                elif (defender_nation == france
                        and getattr(world, "sovereign_map", "legacy") == "europe"):
                    # EC-W2: France mauled as DEFENDER — the loser-accrues
                    # arm (memo ECON_WAR_COUPLING_RESEARCH_2026_07_17 §3).
                    add_war_exhaustion_from_battle(france, int(def_casualties), world)
                elif _third_party_battle and defender_nation:
                    # AI-4c pin 17a: a third-party loser bears its own dead —
                    # the explicit arm both combat copies gain (a trailing
                    # else could not work; the France arms above swallow it).
                    add_war_exhaustion_from_battle(
                        defender_nation, int(def_casualties), world)

            elif defender_won:
                if attacker.nation == france:
                    add_war_exhaustion_from_battle(attacker.nation, int(atk_casualties), world)
                if defender_nation:
                    # EB-4.3 (Econ Balance gate Aug 7 2026): a DEFENSIVE
                    # battle win no longer feeds the coalition alarm —
                    # Europe fears the conqueror, not the defender. This is
                    # what let a quiet France's bar re-pin to 91–97 during
                    # a war it did not start (+3/defensive win vs decay cap
                    # 3). decisive_victory below keeps BOTH arms: a
                    # crushing field victory alarms Europe whoever started
                    # it. Conscious flip of the old defender-side
                    # `add_threat(3, "battle_win")` (both combat copies).
                    if int(atk_casualties) > 0 and int(def_casualties) > 0:
                        ratio = int(atk_casualties) / int(def_casualties)
                    elif int(atk_casualties) > 0:
                        ratio = 999
                    else:
                        ratio = 0
                    if ratio > 2 and total_cas > 10000:
                        add_threat(world, DECISIVE_VICTORY_ALARM, "decisive_victory", target=defender_nation)
                        if defender_nation == france:
                            add_coalition_shock(attacker.nation, world)
                    if defender_nation == france:
                        add_war_exhaustion_from_battle(
                            attacker.nation, int(atk_casualties), world)
                if _third_party_battle:
                    add_war_exhaustion_from_battle(
                        attacker.nation, int(atk_casualties), world)

            elif not attacker_won:
                # S14E-X245 / S14E-D22 (S14f p3): a DRAWN battle (stalemate /
                # mutual destruction) has no loser to pay its dead and left
                # both courts' war exhaustion where it stood; each side now
                # bears its OWN dead through the loser's one formula
                # (`coalition.add_war_exhaustion_from_draw`, THE SEAM - down:
                # a no-op). Reached by every combat path's pipeline, the
                # main attack's included.
                add_war_exhaustion_from_draw(
                    world, attacker.nation, defender_nation,
                    int(atk_casualties), int(def_casualties))

            # CA8-19(iii): there used to be a fourth arm here —
            #   elif not attacker_won and not defender_won and is_garrison:
            #       add_war_exhaustion_from_battle(attacker.nation, atk_cas)
            # — "garrison hold: war exhaustion for the attacking nation". It was
            # unreachable from the day it was written (be596fd): a garrison hold
            # is a DEFENDER VICTORY and its ctx says so (`defender_won: True`),
            # so `elif defender_won:` above always claims it first. Deleted, not
            # repaired, because the arm above already does the job on every cell
            # of the running board — France repulsed pays via the
            # `attacker.nation == france` arm, an AI repulsed from a French
            # garrison pays via `defender_nation == france`, and AI-vs-AI pays
            # via `_third_party_battle`. (The filed claim that "an AI army
            # repulsed from a French garrison accrues no war exhaustion at all"
            # is FALSE; measured Austria +6.) Repairing it by flipping the hold
            # ctx would be strictly worse: as an elif it SUPPRESSES the
            # defender's battle_win threat, decisive_victory, coalition shock
            # and the war-score battle record that the live arm grants.

            # ── 13b. EC-W3: The Butcher's Bill ──
            # Each side pays at once for the guns, horses and stores lost
            # with its men (memo ECON_WAR_COUPLING_RESEARCH_2026_07_17 §3).
            # One-time flow OUTSIDE Net (plunder-gold precedent); rate sits
            # below the war recruit price so men still cost more than kit.
            # Europe-scoped (N1: legacy combat gold pins stand); bombardment
            # excluded with the whole step-13 block (ammunition expenditure
            # is not field-army materiel loss).
            if getattr(world, "sovereign_map", "legacy") == "europe":
                from backend.models.world_state import MATERIEL_RATE
                materiel_parts = []
                for m_nation, m_cas in ((attacker.nation, int(atk_casualties)),
                                        (defender_nation, int(def_casualties))):
                    bill = int(m_cas * MATERIEL_RATE)
                    if bill > 0 and m_nation:
                        # IQ1-2 (3): NOT in `Spent`, permanently. The Butcher's
                        # Bill (EC-W3) is charged at the battle and is documented
                        # OUTSIDE Net; it already renders as its own `materiel`
                        # row and on the same end-turn banner line as `Spent`, so
                        # recording it here would name one bill twice.
                        world.nation_gold[m_nation] = int(
                            world.nation_gold.get(m_nation, 0) - bill)
                        # PT-C4: and TALLY it, so the end-turn banner can
                        # name a charge it was previously hiding in `Other`.
                        _tally = getattr(world, "materiel_spent_this_turn", None)
                        if _tally is None:
                            _tally = world.materiel_spent_this_turn = {}
                        _tally[m_nation] = int(_tally.get(m_nation, 0)) + bill
                        # NA-6 §11.8-3: a FORMED nation must not be
                        # billed under its dead name (and the camelCase
                        # split also mangles it to "Kingdom Of Italy").
                        materiel_parts.append(
                            f"{formed_display_name(world, m_nation)} -{bill}g")
                if materiel_parts:
                    pipeline_out['materiel_msg'] = (
                        "\nGuns, horses and stores lost with the "
                        "fallen: " + ", ".join(materiel_parts) + ".")
                    # DDB-13: the player's own chest after the bill, said
                    # where the bill is charged.
                    _player = getattr(world, "player_nation", None)
                    if _player in (attacker.nation, defender_nation):
                        pipeline_out['materiel_msg'] += (
                            f" Our treasury stands at "
                            f"{int(getattr(world, 'gold', 0) or 0):,} gold.")

        # ── 14. Exhaustion tracking ──
        if not ctx.get('skip_exhaustion'):
            attacker.increment_attacks_this_turn()

        return pipeline_out

    def _resolve_garrison_combat(self, marshal, target_region, world, game_state) -> dict:
        """
        Resolve combat between an attacking marshal and a capital garrison.

        ── CA8-19 GATE RULING (close-out gate 10.5, Aug 7 2026) ──────────
        Garrison assault is a SEPARATE resolver BY DESIGN, not by neglect.
        An escalade against a static garrison is not a field battle: there
        is no opposing commander to out-general, no morale to break (the
        5,000-collapse threshold IS the garrison's morale model), and no
        maneuver to flank. Full `resolve_battle` parity was REJECTED at the
        gate — it would re-record M1-M7 and BASELINE_SERIES (enemy P4.25
        takes this path every campaign), require a defender object that
        does not exist, and consume battle-name ordinals whose contract
        excludes garrison assaults (PC-4). The repulsed attacker's glory
        reads 0, canonized: the ladder prices reputation between
        COMMANDERS, and an escalade has no opposing commander to lose face
        against (JEALOUSY_SPEC §1 DEFEATS exemption). A future combat gate
        that wants garrison texture starts from the §10.5 record.
        ──────────────────────────────────────────────────────────────────

        Garrison fights with simplified combat: no morale, no retreat, no flanking.
        Attacker stays in their original region until garrison falls below 5,000.
        Garrison gets terrain defense bonus and fortification building bonus.

        Args:
            marshal: Attacking marshal
            target_region: Region with garrison
            world: Current world state
            game_state: Game state dict

        Returns:
            Result dict with success, message, events
        """
        # S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): where this
        # assault's alarm rows begin - only the main attack printed the
        # `[Alarm]` line; the assault's own rows (the win, the +15 of a
        # capital, the +2 of the capture) rode in silence.
        _alarm_from = self._alarm_mark(world)
        # Calculate garrison effective defense — SR-4a: ONE formula
        # (`garrison_report.garrison_effective`), the one the assault line says.
        from backend.game_logic import garrison_report as _garrison_report
        garrison_effective = _garrison_report.garrison_effective(target_region)

        # Recompute coordination for the attacker's current region before reading
        # the modifier — unlike the marshal-vs-marshal paths, garrison assault has
        # no coordination recompute, so a stale bonus left on an ally (e.g. by a
        # glorious charge out of a shared region) would otherwise be applied here.
        #
        # CA8-19(i): the recompute STAMPS every eligible marshal in this region
        # (combat_executor.py:498-506), and until Aug 2026 both pipeline calls
        # below suppressed the clear — a flag written in be596fd, when this path
        # computed no coordination at all, and left untouched by b2de36d, which
        # added the recompute. So every garrison assault dressed its whole
        # origin garrison in a permanent attack bonus. `stamp_region` is the
        # region that stamp covered; the attacker leaves it on the capture path.
        stamp_region = marshal.location
        self._calculate_coordination_context(marshal, world)
        # MC-1c: a garrison assault IS an attack — get_attack_modifier below
        # consumes Iron Resolve stacks (anti-banking rule). Save the count
        # pre-consumption so the message can name it (shown = applied).
        iron_stacks_fired = (marshal.iron_resolve_stacks
                             if (hasattr(marshal, 'has_iron_resolve')
                                 and marshal.has_iron_resolve()) else 0)
        iron_note = ""
        if iron_stacks_fired > 0:
            _iron_pct = int(round(iron_stacks_fired
                                  * marshal.IRON_RESOLVE_BONUS_PER_STACK * 100))
            iron_note = (f" (Iron Resolve: {iron_stacks_fired} coiled "
                         f"stack{'s' if iron_stacks_fired != 1 else ''} released — "
                         f"+{_iron_pct}% attack)")
        # SR-4a (AAR-24): the coordination share the corps at his side lend —
        # read BEFORE the modifier is taken, from the stamp just computed.
        _assault_coordination = float(
            getattr(marshal, "total_coordination_attack_bonus", 0.0) or 0.0)
        # Attacker effective strength (uses single-source modifier from marshal.py)
        attacker_modifier = marshal.get_attack_modifier()
        attacker_effective = int(marshal.strength * attacker_modifier)
        # COMBAT-1 (T0-B, November 6, 2026; GR-56, the review's filed P1): the
        # drill is SPENT by the assault as by a field battle — read by the
        # modifier above, cleared here (Golden Rule 4). A drilled corps had kept
        # its +20% (and the +5% personality synergy) through every garrison
        # assault until a marshal-vs-marshal battle spent it, and the AI's
        # P4.25 took this path every campaign.
        _drill_spent = marshal.consume_drill()
        drill_note = (f" (drilled troops: +{int(_drill_spent) * 10}% — the drill is spent)"
                      if _drill_spent > 0 else "")
        # SR-4a (AAR-24): the assault's one-line muster — the resolver's own
        # terms, prepended at both exits; the player's assaults only (GR5:
        # the AI reads no message).
        assault_line = ""
        if (self.AN_ASSAULT_NAMES_ITS_TERMS
                and marshal.nation == world.player_nation):
            assault_line = _garrison_report.assault_muster_line(
                world, marshal, target_region, attacker_effective,
                garrison_effective, _assault_coordination) + "\n"

        # Calculate losses — proportional exchange
        # Garrison damage to attacker: ratio of garrison_effective to attacker_effective
        # Attacker damage to garrison: ratio of attacker_effective to garrison_effective
        if attacker_effective <= 0:
            # CA8-19(i): this exit runs after the stamp and before either
            # pipeline call, so it must clear for itself.
            self._clear_coordination_fields({stamp_region}, world)
            return {
                "success": False,
                "message": f"{marshal.name} has no combat strength to assault the garrison."
            }

        # Damage ratios (capped to prevent absurd results) and the floors
        # below are ONE method, `garrison_exchange` (SR session-exit residue,
        # Sept 26 2026): the desk's assault forecast reads it too, so "what
        # are Ney's odds against Vienna" quotes the exchange this resolver
        # applies (shown = applied).
        #
        # Ensure minimum losses on both sides (no zero-damage stalemates)
        #
        # ── FA-D28 RULING (slice 14, Sept 5 2026) ─────────────────────────
        # The floor reads the GARRISON's strength, not the attacker's own.
        # Reading his own made it a pure OVER-MATCH TAX: it binds if and only
        # if the attacker's effective strength exceeds ~12.5x the garrison's,
        # so the bigger the corps the more it paid for the same works.
        # Measured — and the FIXTURE is part of the figure, because two
        # correct tables that name no fixture read as a contradiction.
        # These are COMBAT-ONLY losses (they exclude the march attrition the
        # capture path adds) for a 40,000-man CAUTIOUS marshal on the Europe
        # board, assaulting Lorraine: PLAINS, no fort, detachment garrison
        # fought to destruction.
        #
        #     garrison   assaults   attacker lost (before -> after)
        #        3,000       13        9,233  ->  1,496
        #       12,000       15       12,727  ->  5,996
        #       25,000       16       17,803  -> 12,496
        #
        # (The slice's own pins quote a DIFFERENT fixture on purpose — the
        # legacy world's Paris, which is URBAN (+0.20), and TOTAL strength
        # deltas: 10,234 / 14,156 / 20,184 -> 2,942 / 8,180 / 15,962. Both
        # reproduce to the digit on their own board.)
        #
        # The row's complaint was that a corps outnumbering the garrison 13:1
        # "loses more men than the garrison had"; after the swap it never
        # does. The ASSAULT COUNT is deliberately untouched — the ruling took
        # the loss half of FA-D28's fix shape and not the odds-scaling half,
        # which stays open on the row (see the landing record). One
        # consequence of taking only that half, stated because it is not
        # obviously good: late in a long grind the assaults now cost the
        # attacker almost nothing (11 and 12 of 13 cost a 38,674-man corps
        # ZERO men each). The grind is still 13 AP and 13 marshal-actions;
        # what it no longer is, is a blood price.
        #
        # The anti-stalemate promise this line was written for is kept by the
        # DEFENDER's floor below, not by this one: `garrison_losses` carries
        # WO-3's `+1`, so every landed assault kills at least one defender and
        # the fight always terminates. A 40,000-man corps taking literally no
        # casualties from a one-man garrison is the correct answer, not a
        # stalemate.
        #
        # GR5 is true of the ARITHMETIC and not of the reachability, and the
        # difference matters here. This resolver is the single source for both
        # boards — `combat_executor`'s attack path (player and enemy P4.25
        # alike) and `naval_executor`'s landing against a defended capital are
        # its only two callers — so neither side can be priced differently.
        # But the AI reaches it only through `_find_garrison_attack`'s
        # `strength / garrison_effective >= threshold` gate, whose thresholds
        # bottom out near 0.6, while the player's typed attack and the naval
        # landing have no ratio gate at all. So the regime in which the NEW
        # floor binds — a weak attacker, `garrison / strength > 17.5`, where
        # the proportional term is capped at 0.35 — is reachable only by the
        # player and by a small landing force put ashore against a capital.
        # It is the same rule for everyone; only one side can get into that
        # corner.
        # (The floor itself is applied in `garrison_exchange`, the one copy
        # of this arithmetic, called below.)
        # WO-3: the 10% floor TRUNCATES to 0 below ten men while the
        # attacker keeps paying his 2% floor — a detachment garrison
        # stalled at ONE man forever (measured: 40 assaults, "Garrison:
        # 1 → 1 (-0)", attacker 40,000 → 17,843; a Bavarian marshal spent
        # 21 assaults and 10,152 men on a garrison that could never fall).
        # A landed assault always kills at least one defender; the +1 term
        # cannot bind at garrison ≥ 10, so major-capital arithmetic is
        # byte-identical. The P4.25 futility guard is consciously NOT
        # built (spec slice 3): with the floor fixed every assault
        # progresses, so unbounded futility cannot recur.
        # DDB-R3: read BEFORE the blow lands — the detachment at these odds.
        capitulated = _garrison_report.detachment_capitulates(
            target_region, attacker_effective, garrison_effective)
        attacker_losses, garrison_losses = self.garrison_exchange(
            marshal.strength, attacker_effective,
            target_region.garrison_strength, garrison_effective,
            region=target_region)

        # Apply losses
        marshal.strength = max(0, marshal.strength - attacker_losses)
        # FA-N59 (slice 4): both pipeline contexts pass `skip_exhaustion`,
        # so the attacker's exhaustion counter was never written by an
        # assault — three assaults on Vienna all fought at the full modifier,
        # and the jealousy `_engaged` read saw no combat. Counted here, after
        # the blow lands and before the collapse split, as the bombardment
        # path counts at its own seam.
        if self.GARRISON_ASSAULT_COUNTS:
            marshal.increment_attacks_this_turn()
            marshal.in_combat_this_turn = True
        old_garrison = target_region.garrison_strength
        target_region.garrison_strength = max(0, target_region.garrison_strength - garrison_losses)

        # [5C-11] War damage to battle region (pre-battle strengths)
        pre_battle_atk_strength = marshal.strength + attacker_losses
        self._apply_battle_effects_to_region(
            target_region.name, pre_battle_atk_strength, old_garrison, world)

        # [5C-6] Fog/intel update after garrison battle — BA2-X20: for the
        # crown that stormed and the crown whose walls they are.
        from backend.game_logic import intel_surfaces as _surf
        _walls_crown = str(getattr(target_region, "controller", "") or "")
        _assault_lit = _surf.battle_lights_field(world, target_region.name, marshal, _walls_crown)
        if _assault_lit:
            world.update_intel_from_battle(target_region.name, world.current_turn)
        # BA-2: what the assault's tableau is built from (`siege_diorama`) —
        # the walls' owner read BEFORE any capture below flips it.
        _tableau = dict(
            attacker_before=pre_battle_atk_strength, attacker_losses=attacker_losses,
            garrison_before=old_garrison, garrison_losses=garrison_losses, capitulated=capitulated,
            defender_nation=target_region.controller, drilled=_drill_spent, iron=iron_stacks_fired,
            fortified=target_region.has_building("fortification"),
            # BA-5 (the review): the strengths the fight was FOUGHT on, for what told at the wall
            attacker_effective=int(attacker_effective), garrison_effective=int(garrison_effective))

        # Check if garrison collapsed
        # Capital garrisons collapse below 5k threshold; detachment garrisons fight to destruction
        # The collapse rule is ONE predicate the desk's forecast reads too.
        garrison_collapsed = _garrison_report.garrison_breaks(
            target_region, target_region.garrison_strength)
        if not _assault_lit:     # the review, lane 4: the dark side of this road is news too
            from backend.game_logic import battle_news as _news
            _news.of_an_assault(world, target_region.name, marshal, _walls_crown, bool(garrison_collapsed),
                                int(pre_battle_atk_strength) + int(old_garrison))

        # ── FA-R5 (slice 14): the assault goes ON THE RECORD ───────────────
        # Until now this resolver contained ZERO `log_event` calls, so two of
        # its three exits were invisible on every persistent surface: the HOLD
        # path and the FALL-INTO-OCCUPATION path wrote nothing to the campaign
        # log and produced no headline. Measured on the shipped board: Austria
        # batters the Paris garrison 25,000 -> 12,500 and loses 6,250 doing it,
        # and next morning the briefing's `headline` is None and its note reads
        # "Your armies stand ready, Sire. The initiative is ours." The word
        # "Paris" appears in the whole dispatch zero times. (The third exit,
        # fall-to-CAPTURE, was already covered by the `region_captured` written
        # downstream — so the row's "reaches neither" over-reaches by one path.)
        #
        # ONE emit site, ABOVE the branch, so log and dialog cannot drift and
        # the three exits cannot disagree. `target_region.controller` is still
        # the DEFENDER here — the capture below is what flips it — so the fog
        # filter's `_is_player_event` sees the right side from either
        # direction. The type is the one the client already renders
        # (slice 11's structured `garrison_assault` arm).
        if self.THE_GARRISON_ASSAULT_IS_RECORDED:
            world.log_event({
                "type": "garrison_assault",
                "marshal": marshal.name,
                "attacker_nation": marshal.nation,
                "defender_nation": target_region.controller,
                "region": target_region.name,
                "garrison_before": int(old_garrison),
                "garrison_losses": int(garrison_losses),
                "garrison_remaining": int(target_region.garrison_strength),
                "attacker_losses": int(attacker_losses),
                "held": not garrison_collapsed,
            })

        if garrison_collapsed:
            # Garrison collapses — capture proceeds
            target_region.garrison_strength = 0
            target_region.garrison_detachment = False
            old_controller = target_region.controller
            # R1 Pipeline: centralized post-combat recording
            garrison_pipeline_out = self._post_combat_pipeline({
                'attacker': marshal,
                'defender': None,
                # WS-11: the assault's own dice (the building rolls)
                'rng': battle_dice(world, marshal, "garrison", target_region.name,
                                   kind="assault"),
                'defender_nation': old_controller,
                'battle_region': target_region.name,
                'outcome': 'attacker_victory',
                'attacker_won': True,
                'defender_won': False,
                'attacker_casualties': int(attacker_losses),
                'defender_casualties': int(garrison_losses),
                'pre_battle_attacker_strength': pre_battle_atk_strength,
                'pre_battle_defender_strength': old_garrison,
                'battle_result': None,
                'conquered': True,
                # S14G-1: this pipeline runs BEFORE the capture below, so the
                # liberation is read off the board as it stands (the
                # controller is still the enemy) — a liberation scores no
                # "captured an enemy capital" alarm.
                'liberated': bool(_ws_mod.liberates_ally_ground(
                    world, target_region.name, marshal.nation)),
                'is_garrison': True,
                # CA8-19(i): the clear runs. It happens BEFORE move_to below,
                # so attacker.location is still the origin; stamp_region is
                # named anyway so the fix survives a reordering.
                'coordination_regions': (stamp_region,),
                'skip_log_battle_event': True,
                'skip_intel_update': True,
                'skip_war_damage': True,
                'skip_exhaustion': True,
            }, world)

            # Custom garrison authority (uses garrison_effective, not standard outnumbered check)
            if marshal.nation == world.player_nation:
                garrison_effective = _garrison_report.garrison_effective(
                    target_region, old_garrison)
                from backend.game_logic import standing as _standing
                if pre_battle_atk_strength < garrison_effective:
                    _standing.move(world, marshal.nation, +5, "garrison_stormed", region=target_region.name)
                if getattr(target_region, 'is_capital', False):
                    _standing.move(world, marshal.nation, +5, "capital_stormed", region=target_region.name)
            else:                                    # AU-4: a court's storm (the courts' writes, arm AUC)
                from backend.game_logic import standing as _standing
                if _standing.courts_move():
                    _standing.courts_garrison(world, marshal.nation, target_region, pre_battle_atk_strength,
                                              _garrison_report.garrison_effective(target_region, old_garrison), True)

            # Move attacker into region
            marshal.move_to(target_region.name)

            # Movement attrition
            attrition_info = self._executor._calculate_movement_attrition(marshal, target_region.name, world)

            # Attempt capture
            capture_result = self._attempt_region_capture(
                marshal, target_region.name, world, game_state, had_garrison=False)

            # DDB-R3: a detachment taken whole at the odds is said so.
            _collapse = (f"The detachment capitulates to odds of "
                         f"{_garrison_report.DETACHMENT_CAPITULATES_AT_ODDS}:1 or "
                         f"better ({old_garrison:,} -> 0)."
                         if capitulated else
                         f"Garrison collapses ({old_garrison:,} -> 0).")
            msg = assault_line + (
                f"{marshal.name} assaults the {target_region.name} garrison!{iron_note}{drill_note} "
                f"{_collapse} "
                f"{marshal.name} loses {attacker_losses:,} troops in the assault. "
                f"{marshal.name} marches into {target_region.name}!"
            )
            # DDB-R3's seam fix (repro K2): EVERY collapse exit emits its
            # garrison event — the capture exit carried only the conquest.
            garrison_event = {
                "type": "garrison_destroyed",
                "marshal": marshal.name,
                "region": target_region.name,
                "garrison_losses": int(garrison_losses),
                "attacker_losses": int(attacker_losses),
                "capitulated": bool(capitulated),
            }
            if attrition_info["total_losses"] > 0:
                msg += f" ({attrition_info['total_losses']:,} lost to march)"
            # EC-W3 (review finding #4): the materiel bill was applied by the
            # pipeline but never SHOWN on garrison assaults — shown = applied.
            if garrison_pipeline_out.get('materiel_msg'):
                msg += garrison_pipeline_out['materiel_msg']

            if capture_result["occupation_started"]:
                msg += f" {capture_result['message']}"
                # S14G-X12: the alarm the assault's win wrote, said.
                msg += self._alarm_rider(world, marshal, _alarm_from)
                return _with_assault_tableau(world, {
                    "success": True,
                    "message": msg,
                    "occupation_started": True,
                    "events": [garrison_event, {
                        "type": "occupation_started",
                        "marshal": marshal.name,
                        "region": target_region.name,
                        "turns_required": capture_result["turns_required"],
                    }],
                    "new_state": game_state
                }, marshal, target_region, _tableau)

            # S14G-1: a liberation says whose ground it is and that it went back.
            msg += self._capture_words(
                capture_result,
                f" Captured: {old_controller} → {marshal.nation}")  # LV-19: one arrow
            # S14G-X12: ... and the alarm it raised (the win, the capital's
            # +15, the capture's +2), the main attack's own line.
            msg += self._alarm_rider(world, marshal, _alarm_from)

            conquest_event = {
                "type": "conquest",
                "marshal": marshal.name,
                "region": target_region.name,
                "garrison_destroyed": True,
                # WO-9 (slice 12): PT-E5's own-soil carve-out in the
                # enemy-phase filter keys on `captured_from`, which only
                # the MOVE producer stamped — an AI taking the player's
                # province by ATTACK vanished from the report.
                "captured_by": marshal.nation,
                "captured_from": old_controller,
            }
            if capture_result.get("capture_choice"):
                conquest_event["capture_choice"] = capture_result["capture_choice"]
            if capture_result.get("liberated_to"):
                # S14G-1: the surfaces that rebuild the line from the event.
                conquest_event["liberated_to"] = capture_result["liberated_to"]
                # S14G-X10: ... and the court's printed name (the client's
                # "handed back to Bavaria", article and all).
                conquest_event["liberated_to_name"] = capture_result.get("liberated_to_name", "")

            result = {
                "success": True,
                "message": msg,
                "events": [garrison_event, conquest_event],
                "new_state": game_state
            }

            if marshal.nation == world.player_nation and world.pending_capture_choice:
                from backend.models.world_state import capture_choice_prompt
                result["message"] += capture_choice_prompt(
                    world.pending_capture_choice)
                result["pending_capture_choice"] = True
                result["capture_data"] = world.pending_capture_choice

            return _with_assault_tableau(world, result, marshal, target_region, _tableau)
        else:
            # Garrison holds — attacker stays in place
            msg = assault_line + (
                f"{marshal.name} assaults the {target_region.name} garrison!{iron_note}{drill_note} "
                f"Garrison: {old_garrison:,} -> {target_region.garrison_strength:,} "
                f"(-{garrison_losses:,}). "
                f"{marshal.name} loses {attacker_losses:,} troops. "
                f"Garrison holds — {target_region.garrison_strength:,} defenders remain."
            )
            if assault_line:
                msg += _garrison_report.assault_regen_clause(world, target_region)
            if target_region.has_building("fortification"):
                msg += " Fortifications bolster the defense."

            # R1 Pipeline: centralized post-combat recording
            hold_pipeline_out = self._post_combat_pipeline({
                'attacker': marshal,
                'defender': None,
                # WS-11: the assault's own dice (the building rolls)
                'rng': battle_dice(world, marshal, "garrison", target_region.name,
                                   kind="assault"),
                'defender_nation': target_region.controller,
                'battle_region': target_region.name,
                'outcome': 'defender_victory',
                'attacker_won': False,
                'defender_won': True,
                'attacker_casualties': int(attacker_losses),
                'defender_casualties': int(garrison_losses),
                'pre_battle_attacker_strength': pre_battle_atk_strength,
                'pre_battle_defender_strength': old_garrison,
                'battle_result': None,
                'conquered': False,
                'is_garrison': True,
                # CA8-19(i): the attacker never moves on a hold, but name the
                # stamped region explicitly for the same reason.
                'coordination_regions': (stamp_region,),
                'skip_log_battle_event': True,
                'skip_intel_update': True,
                'skip_war_damage': True,
                'skip_exhaustion': True,
            }, world)
            # EC-W3 (review finding #4): shown = applied on the hold path too.
            if hold_pipeline_out.get('materiel_msg'):
                msg += hold_pipeline_out['materiel_msg']
            # S14G-X12: and any alarm a repulse wrote for the player's slot.
            msg += self._alarm_rider(world, marshal, _alarm_from)

            # Custom garrison authority (uses garrison_effective)
            if marshal.nation == world.player_nation:
                garrison_effective = _garrison_report.garrison_effective(
                    target_region, old_garrison)
                if pre_battle_atk_strength > garrison_effective:
                    from backend.game_logic import standing as _standing
                    _standing.move(world, marshal.nation, -5, "assault_repulsed", region=target_region.name)
            else:                                    # AU-4: a court's assault repulsed (arm AUC)
                from backend.game_logic import standing as _standing
                if _standing.courts_move():
                    _standing.courts_garrison(world, marshal.nation, target_region, pre_battle_atk_strength,
                                              _garrison_report.garrison_effective(target_region, old_garrison), False)

            return _with_assault_tableau(world, {
                "success": True,
                "message": msg,
                "events": [{
                    "type": "garrison_assault",
                    "marshal": marshal.name,
                    "region": target_region.name,
                    "garrison_losses": int(garrison_losses),
                    "attacker_losses": int(attacker_losses),
                    "garrison_remaining": int(target_region.garrison_strength),
                }],
            }, marshal, target_region, _tableau, held=True)

    @staticmethod
    def _fall_clause(world, marshal, removed: bool) -> str:
        """The battle sentence for a corps reduced to nothing.

        NP promise audit (Aug 15, 2026): `WorldState.destroy_marshal`
        returns False when it converts a SOVEREIGN to capture instead of
        removing him (NAPOLEON_SPEC §7.1 — a sovereign never dies in v1).
        The CHARGE copy already gated its message on that return; the
        battle and auto-bombardment copies did not, so the two loudest
        moments in the game could tell the player the Emperor had been
        destroyed when he had in fact been taken alive. One clause for all
        three, so a fourth copy cannot drift again.
        """
        if removed:
            # GE-1 "The Eagle Falls": the one removal that is a man, not a
            # corps — the sovereign killed with his army (the ONE death roll
            # in `destroy_marshal`). Branch on the OBJECT: the honorific
            # looks him up in `marshals`, which he has just left.
            if getattr(marshal, "is_sovereign", False):
                return (f" THE EMPEROR {marshal.name.upper()} HAS FALLEN — "
                        f"killed at the head of his corps.")
            return f" {marshal.name}'s army is destroyed!"
        captor = getattr(marshal, "captured_by", "")
        if captor and getattr(marshal, "is_sovereign", False):
            from backend.display_names import (
                humanize_entity_name, marshal_honorific)
            return (f" {marshal_honorific(world, marshal.name)} is taken — "
                    f"{humanize_entity_name(captor)} holds him prisoner.")
        return ""

    # ════════════════════════════════════════════════════════════════════
    # W6-7 MARSHAL FATES (EXP-M1) — capture, ransom, the last stand.
    # Blessed defaults (band notes in WAVE6_FUN_FACTOR_SPEC §9/§14).
    # ════════════════════════════════════════════════════════════════════
    MARSHAL_FATE_STRENGTH_FLOOR = 5000   # band 3k-8k
    MARSHAL_FATE_ESCAPE_CHANCE = 0.60    # captured 40%; band ±15
    LAST_STAND_BONUS = 0.25              # band 15-35%
    LAST_STAND_BREAKOUT_PENALTY = 0.10   # breakout escape = 60% - 10%
    # NP-4 (NAPOLEON_SPEC §7.0, N15): the Guard covers the Emperor's
    # escape — a cornered-but-not-encircled sovereign NEVER rolls the
    # escape coin; he gets out, and the extraction burns this fraction of
    # his corps' remaining strength (the squares die so the berline gets
    # out). Only true encirclement can take him.
    GUARD_ESCAPE_TOLL = 0.30
    # FA-S17-7 (slice 17, Phase 3, September 11 2026) flip lever: the Guard's
    # toll was paid even when it left the Emperor under the rubble floor
    # (`take_casualties` zeroes a corps below 50 men) — the report said "the
    # Guard bought the road", the next morning said "the Emperor himself is
    # TAKEN" by a court that never fought him (emperor/historical turn 28:
    # beaten by Britain's Moore, held by Russia). A road the Guard cannot pay
    # for is no road: the toll that would spend him is treated as the
    # encirclement it is, and the player is ASKED (fight / cut our way out)
    # or the AI sovereign takes his deterministic last stand — captured by
    # the army that beat him. False = the prior toll.
    THE_GUARD_CANNOT_BUY_A_ROAD_IT_CANNOT_PAY = True
    GUARD_RUBBLE_FLOOR = 50
    # GE-D2 "The Guard is Spent" (GE-V, September 25, 2026 — RULED under the
    # user's delegated grant: build the floor). Measured on 80 sovereign fate
    # checks: the toll paid the Guard down 30% at a time to a 55–255-man
    # remnant and the NEXT defeat annihilated it before this function could
    # ask anything — the question fired 0 times, and since GE-1 that
    # annihilation is where the Emperor may DIE (15%). The floor the toll
    # respects is now a corps that can still fight: when paying the toll
    # would leave the Guard under GUARD_SPENT_FLOOR men, the toll is refused
    # and the player is ASKED (fight to the last / cut our way out), so the
    # death roll only ever meets a corps the player chose to keep in the
    # field. `rout_survivors`' own floor; in-band tunable. GUARD_RUBBLE_FLOOR
    # stays the annihilation line `take_casualties` reads.
    GUARD_SPENT_FLOOR = 1000
    # FA-S17-11 (slice 17, Phase 4, September 12 2026) flip lever: the battle
    # report of an engagement that CAPTURED a commander says so, whatever its
    # scale. ⚠ The row's own evidence was half wrong and is corrected on it:
    # in ambient-marengo the captured man was Soult, not the Emperor. The real
    # case is tyrant-austerlitz turn 38 — Moore lost 3 men, Napoleon 57,
    # Berthier said "Scarcely an action, Sire … too small a scale to signify",
    # and the SAME turn's dispatch said "the Emperor himself is TAKEN". The
    # skirmish verdict was TRUE about the scale (FA-S16-D3's gate is not the
    # defect) — it was the last word on a day that ended the campaign. The
    # report is generated inside `combat.py` BEFORE this fate pass runs, so
    # the clause is APPENDED here rather than picked there. False = the
    # observation exactly as generated.
    THE_CAPTURE_IS_ON_THE_REPORT = True

    # FA-S17-D5 (ruling, Phase 4) flip lever: the Guard's last road is NAMED
    # before it is spent. The Peril had a capture and no approach — the toll
    # was silent until the turn it could no longer be paid. One clause on the
    # toll note when the NEXT toll would spend him. False = the prior note.
    THE_GUARD_COUNTS_ITS_ROADS = True
    # FA-1 (slice 2, Sept 4 2026) flip lever — the HOST_RULE_ACTIVE idiom.
    # False reproduces the pre-slice behaviour byte-for-byte: a second defeat
    # with a last-stand question standing RE-ASKS it and suppresses the
    # retreat again, so the cornered marshal is shot until nothing is left.
    LAST_STAND_UNANSWERED_RESOLVES = True
    # FA-N59 (slice 4, Sept 4 2026) flip lever: a garrison assault counts as
    # the attack it is (exhaustion schedule, in_combat_this_turn).
    GARRISON_ASSAULT_COUNTS = True
    # FA-D28 (slice 14, Sept 5 2026) flip lever — the HOST_RULE_ACTIVE idiom.
    # False restores the pre-slice floor, which read the ATTACKER's own
    # strength and so taxed him for being large. See the ruling at the
    # constant below and the arithmetic in `_resolve_garrison_combat`.
    GARRISON_LOSS_FLOOR_READS_THE_GARRISON = True
    # The minimum-loss floor, as a fraction of the DEFENDING garrison's
    # remaining strength (was the same 0.02 against the attacker's own).
    # Blessed at the FA-D28 ruling, in-band tunable; the SHAPE — whose
    # strength it reads — is the ruling and is not tunable.
    GARRISON_ASSAULT_LOSS_FLOOR = 0.02
    # FA-R5 (slice 14, Sept 5 2026) flip lever: the assault reaches the
    # campaign log and the morning briefing. False writes no `event_log` row
    # on any of the three exits, which is the pre-slice behaviour.
    THE_GARRISON_ASSAULT_IS_RECORDED = True
    # SR-4a (Score Mandate Chunk 4, AAR-24): a player's assault is
    # prefixed with its one-line muster — alone, the corps beside him not
    # joining, the garrison's line of collapse, and (on the hold) what
    # the works regain by morning. False reproduces the bare message.
    AN_ASSAULT_NAMES_ITS_TERMS = True
    # SF7-X31 (Score Finish Step 7, the frames, Oct 5 2026): a capital's
    # garrison below the collapse line was cleared in silence by the next
    # attack — the enemy phase read "Garrison: ... 5,000 still under arms"
    # and then "Region captured: Milan" with no word of what became of the
    # men (only a DETACHMENT under the surrender floor was said to lay down
    # its arms). The capture now says the garrison gave way, and the
    # conquest event carries `garrison_gave_way` (the men who did). False =
    # the silent clear.
    A_GARRISON_THAT_GIVES_WAY_IS_SAID = True
    # SF7-X33 (Score Finish Step 7 slice 10, Oct 5 2026): the unopposed
    # branch cleared a garrison under the collapse line (or a detachment
    # under the surrender floor) BEFORE it asked VP-R1 (b)'s raiding-party
    # question, so a corps under the floor emptied a garrison it could not
    # take and was then refused — the province untaken, the garrison gone,
    # the next corps walking in. The refusal now comes first and the
    # garrison stands. False = the old order (clear, then refuse).
    A_REFUSED_RAID_LEAVES_THE_GARRISON = True

    def garrison_exchange(self, attacker_strength: int, attacker_effective: int,
                          garrison_strength: int,
                          garrison_effective: int, region=None) -> tuple:
        """The garrison assault's loss arithmetic — ONE copy (SR session-exit
        residue, Sept 26 2026), read by `_resolve_garrison_combat` and by the
        desk's assault forecast. Proportional exchange, capped; then the
        floors — the attacker's reads the GARRISON (FA-D28, the ruling above
        the call site), the defender's carries WO-3's `+1`. DDB-R3: a
        DETACHMENT stormed at ≥ 4:1 effective odds capitulates whole
        (`garrison_report.detachment_capitulates`, read when the caller names
        the `region`; both boards pass it)."""
        attacker_damage_ratio = min(
            0.35, garrison_effective / max(attacker_effective, 1) * 0.25)
        garrison_damage_ratio = min(
            0.50, attacker_effective / max(garrison_effective, 1) * 0.35)
        attacker_losses = int(attacker_strength * attacker_damage_ratio)
        garrison_losses = int(garrison_strength * garrison_damage_ratio)
        _floor_base = (garrison_strength
                       if self.GARRISON_LOSS_FLOOR_READS_THE_GARRISON
                       else attacker_strength)
        attacker_losses = max(
            attacker_losses,
            int(_floor_base * self.GARRISON_ASSAULT_LOSS_FLOOR))
        # WS-8 (the weak-spot review, November 14, 2026): a corps loses no more
        # men than it brought — the floor reads the GARRISON, so a remnant
        # under it "lost" more than its strength.
        attacker_losses = min(attacker_losses, max(int(attacker_strength), 0))
        garrison_losses = max(
            garrison_losses, int(garrison_strength * 0.10), 1)
        if region is not None:
            from backend.game_logic import garrison_report as _gr
            if _gr.detachment_capitulates(region, attacker_effective,
                                          garrison_effective):
                garrison_losses = int(garrison_strength)
        return attacker_losses, garrison_losses

    def _check_marshal_fate(self, marshal, enemy, world: 'WorldState', rng=None):
        """W6-7 §9.1: when a forced retreat fires on a cornered marshal,
        the man himself is at stake.

        WS-11: `rng` — the battle's own stream — rolls the escape on a rolled
        campaign seed; None keeps the roll on the module `random`.

        Trigger: post-battle strength < MARSHAL_FATE_STRENGTH_FLOOR, OR the
        only retreat is encirclement (None) / at-war desperation soil
        (the W6-1 tier 5). Then:
          - pure encirclement = captured outright (replaces the old silent
            shatter),
          - an AGGRESSIVE marshal gets the last stand — player-owned as a
            pending_interrupt choice, AI by deterministic rule (fights when
            defending home/capital-adjacent ground, else breaks out),
          - everyone else rolls escape/capture (combat's RNG — seedable).

        Returns a message when the fate machinery consumed the retreat,
        None when the normal forced-retreat flow should proceed.
        """
        import random

        if marshal.strength <= 0 or getattr(marshal, "captured_by", ""):
            return None
        # W6-11 review hardening: an annihilated enemy takes no prisoners —
        # the fate machinery needs a LIVE captor army (belt-and-braces with
        # the victor forced-retreat guard in combat.py/the S62 loop).
        if enemy is None or getattr(enemy, "strength", 0) <= 0:
            return None
        captor_nation = getattr(enemy, "nation", "") if enemy else ""
        if not captor_nation or captor_nation == marshal.nation:
            return None

        attacker_location = getattr(enemy, 'location', None) if enemy else None
        retreat_to = world.get_safe_retreat_destination(
            marshal.name, attacker_location)
        encircled = retreat_to is None
        desperation_only = False
        if retreat_to is not None:
            dest = world.get_region(retreat_to)
            dest_controller = getattr(dest, "controller", None) if dest else None
            desperation_only = (
                dest_controller is not None
                and dest_controller != marshal.nation
                and world.is_at_war(marshal.nation, dest_controller)
            )
        low_strength = marshal.strength < self.MARSHAL_FATE_STRENGTH_FLOOR
        if low_strength and getattr(marshal, "artillery", False):
            # FUN-B5 FLOOR: "under 5,000 men" is every gun corps there is,
            # whole (3,000) — it met the fate of a broken remnant on every
            # field it was driven from, and was taken 4 times in 10.
            from backend.models.world_state import GUN_CORPS_REMNANT_MEN, a_gun_corps_is_no_remnant
            if a_gun_corps_is_no_remnant():
                low_strength = marshal.strength < GUN_CORPS_REMNANT_MEN

        standing_ask = self._standing_last_stand(marshal, world)

        if not (low_strength or encircled or desperation_only):
            if standing_ask is not None and self.LAST_STAND_UNANSWERED_RESOLVES:
                # The road opened by itself since he was asked (an ally
                # arrived, the enemy drew off): the normal retreat below
                # IS his answer, and the question is retired with it.
                self._retire_standing_ask(marshal, world)
                marshal._fate_note = (
                    f"The question of {marshal.name}'s last stand is "
                    f"overtaken — the road has opened.")
            return None

        # ══════════════════════════════════════════════════════════════
        # FA-1 (slice 2, Sept 4 2026): NO WORD CAME.
        #
        # The ask parks `pending_interrupt` and suppresses the retreat so
        # the player can choose — but the enemy phase does not wait for
        # the player. Every FURTHER attack in the same phase re-entered
        # this function, found no guard, re-asked the same question and
        # shot him again. Measured on the shipped 1805 board: Austria's six
        # actions were six `[P0 ENGAGEMENT] -> ATTACK Massena`, 8,000 ->
        # 4,129 -> 2,349 -> 1,379 -> 694 -> 416 -> 259, still standing,
        # still "asked". He got neither the last stand nor the capture the
        # W6-7 promise names — and an enemy annihilated corps takes no
        # prisoners, so 50% of his men never filtered home either.
        #
        # A second defeat with the question standing is answered the way
        # the marshal's own character answers it — the deterministic rule
        # the AI's aggressive marshals have always used, and the same two
        # arms `handle_response` runs for the player's own word: fight to
        # the last on home or capital-adjacent ground, else the breakout
        # roll. The question is retired either way (rail row included), and
        # the report says out loud that no word came.
        # ══════════════════════════════════════════════════════════════
        if standing_ask is not None and self.LAST_STAND_UNANSWERED_RESOLVES:
            resolved = self._resolve_unanswered_last_stand(
                marshal, enemy, world, encircled=encircled,
                **({"rng": rng} if rng is not None else {}))
            if resolved is not None:
                return resolved
            # A sovereign who is no longer encircled: the question is
            # retired and the Guard's toll arm below buys the road.

        # ══════════════════════════════════════════════════════════════
        # NP-4 THE PERIL (NAPOLEON_SPEC §7.0/§7.1): the sovereign's fate
        # is never a coin. Cornered but NOT encircled -> the Guard buys
        # the road at GUARD_ESCAPE_TOLL and the normal retreat proceeds.
        # TRUE encirclement -> the last-stand interrupt fires for him with
        # its own copy (player), or the deterministic last stand (AI) —
        # capture is always legible as an operational failure the player
        # authored: he was surrounded.
        # ══════════════════════════════════════════════════════════════
        if getattr(marshal, "is_sovereign", False):
            _guard_spent = False
            if not encircled and self.THE_GUARD_CANNOT_BUY_A_ROAD_IT_CANNOT_PAY:
                _toll = int(marshal.strength * self.GUARD_ESCAPE_TOLL)
                # GE-D2: spent when the toll would leave him under the
                # SPENT floor (a corps that can still fight), not the
                # 50-man rubble line — see GUARD_SPENT_FLOOR.
                _guard_spent = (int(marshal.strength) - _toll) < self.GUARD_SPENT_FLOOR
            if not encircled and not _guard_spent:
                toll = int(marshal.strength * self.GUARD_ESCAPE_TOLL)
                if toll > 0:
                    marshal.take_casualties(toll)
                # Read by _apply_forced_retreat_or_break (the only caller)
                # and cleared there — golden rule 4.
                marshal._sovereign_toll_note = (
                    f"The Guard bought the road with its own ranks — "
                    f"{toll:,} men fall covering the withdrawal.")
                # FA-S17-D5: one more road, or none? Say it while he still
                # has the choice — the toll is 30% of what remains, so the
                # next one is unaffordable when what is left after it would
                # fall under the rubble floor.
                _left = int(marshal.strength)
                if (self.THE_GUARD_COUNTS_ITS_ROADS
                        and _left - int(_left * self.GUARD_ESCAPE_TOLL)
                        < self.GUARD_SPENT_FLOOR):
                    marshal._sovereign_toll_note += (
                        f" {marshal.name} has {_left:,} men about him now, "
                        f"Sire — the Guard cannot buy another road. Bring "
                        f"him out, or reinforce him where he stands.")
                return None
            if marshal.nation == world.player_nation:
                interrupt = {
                    "interrupt_type": "last_stand",
                    "marshal": marshal.name,
                    "enemy": getattr(enemy, "name", ""),
                    "enemy_nation": captor_nation,
                    # FA-16: where he was asked — a question answered
                    # somewhere else is a different question.
                    "location": marshal.location,
                    # FA-S2-D1: when and by whom the question was raised —
                    # "by the AI" = during an AI phase (the marker
                    # `EnemyAI.process_nation_turn` sets), the one moment the
                    # player cannot answer before the enemy's next action.
                    "raised_turn": int(getattr(world, "current_turn", 0)),
                    "raised_by_ai": bool(getattr(world, "_ai_phase_nation", "")),
                    "options": ["fight_to_the_last", "attempt_breakout"],
                    "sovereign": True,
                    "message": (
                        (f"{marshal.name}'s Guard is SPENT at {marshal.location} — "
                         f"{int(marshal.strength):,} men cannot buy another road, "
                         f"Sire. Fight to the last, or cut our way out.")
                        if _guard_spent else
                        (f"{marshal.name} is ENCIRCLED at {marshal.location} "
                         f"with {int(marshal.strength):,} men, Sire — the "
                         f"Guard dies; it does not surrender. Fight to the "
                         f"last, or cut our way out.")
                    ),
                }
                marshal.pending_interrupt = interrupt
                try:
                    from backend.notifications import (
                        MARSHAL_LAST_STAND, NotificationPriority,
                        create_notification,
                    )
                    # GE-D2: the rail row and the report line say WHICH
                    # question it is — a spent Guard is not a surrounded one.
                    world.notifications.add(create_notification(
                        notification_type=MARSHAL_LAST_STAND,
                        priority=NotificationPriority.CRITICAL,
                        title=(f"{marshal.name}'s Guard is spent" if _guard_spent
                               else f"{marshal.name} is encircled"),
                        message=(
                            (f"The Guard cannot buy another road at "
                             f"{marshal.location} — type 'fight to the "
                             f"last' or 'attempt breakout' before the next "
                             f"battle decides it.")
                            if _guard_spent else
                            (f"The Emperor is surrounded at "
                             f"{marshal.location} — type 'fight to the "
                             f"last' or 'attempt breakout' before he is "
                             f"taken.")
                        ),
                        turn_created=int(getattr(world, "current_turn", 0)),
                        details={"marshal": marshal.name, "region": str(marshal.location or "")},
                    ))
                except Exception as exc:
                    _errors.report(exc, "combat_executor.CombatExecutor._check_marshal_fate: import backend.notifications")
                if _guard_spent:
                    return (f"Urgent: {marshal.name}'s Guard is SPENT at "
                            f"{marshal.location} — awaiting your word: fight "
                            f"to the last, or cut our way out.")
                return (f"Urgent: {marshal.name} is ENCIRCLED at "
                        f"{marshal.location} — awaiting your word: fight "
                        f"to the last, or cut our way out.")
            # An AI sovereign encircled fights the last stand — the
            # deterministic read of a monarch with no road home (and the
            # capture consequences fire inside capture_marshal).
            return self._resolve_last_stand_fight(marshal, enemy, world)

        # Pure encirclement: nowhere to run — captured outright.
        if encircled:
            return self._capture_marshal(marshal, captor_nation, world,
                                         context="encircled")

        is_aggressive = getattr(marshal, "personality", "") == "aggressive"
        if is_aggressive and marshal.nation == world.player_nation:
            # The player chooses: die on his feet or run for it.
            interrupt = {
                "interrupt_type": "last_stand",
                "marshal": marshal.name,
                "enemy": getattr(enemy, "name", ""),
                "enemy_nation": captor_nation,
                # FA-16: where he was asked — a question answered somewhere
                # else is a different question.
                "location": marshal.location,
                # FA-S2-D1: when and by whom the question was raised —
                # "by the AI" = during an AI phase (the marker
                # `EnemyAI.process_nation_turn` sets), the one moment the
                # player cannot answer before the enemy's next action.
                "raised_turn": int(getattr(world, "current_turn", 0)),
                "raised_by_ai": bool(getattr(world, "_ai_phase_nation", "")),
                "options": ["fight_to_the_last", "attempt_breakout"],
                "message": (
                    f"{marshal.name} is cornered at {marshal.location} with "
                    f"{int(marshal.strength):,} men, Sire — capture looms. "
                    f"He asks leave to fight to the last, or he can attempt "
                    f"a breakout. {self.last_stand_odds_line()}"
                ),
            }
            marshal.pending_interrupt = interrupt
            # This interrupt is raised DURING the enemy phase, where choice
            # popups are deferred — so without a persistent notice the player
            # would have to blind-type the answer. Surface it on the rail so
            # the decision is visible and actionable after the turn report.
            try:
                from backend.notifications import (
                    MARSHAL_LAST_STAND, NotificationPriority,
                    create_notification,
                )
                world.notifications.add(create_notification(
                    notification_type=MARSHAL_LAST_STAND,
                    priority=NotificationPriority.CRITICAL,
                    title=f"{marshal.name} is cornered",
                    message=(
                        f"{marshal.name} is surrounded at {marshal.location} "
                        f"— type 'fight to the last' or 'attempt breakout' to "
                        f"decide his fate before he is taken."
                    ),
                    turn_created=int(getattr(world, "current_turn", 0)),
                    details={"marshal": marshal.name, "region": str(marshal.location or "")},
                ))
            except Exception as exc:
                _errors.report(exc, "combat_executor.CombatExecutor._check_marshal_fate: import backend.notifications #2")
            return (f"Urgent: {marshal.name} is CORNERED at {marshal.location} "
                    f"— awaiting your word: fight to the last, or attempt "
                    f"a breakout.")

        if is_aggressive:
            # AI rule (GR5, deterministic — no roll for the decision):
            # fight the last stand when defending homeland or
            # capital-adjacent ground, else break out.
            home = set(world.nation_starting_regions.get(marshal.nation, []) or [])
            capital = world.get_nation_capital(marshal.nation)
            capital_adjacent = False
            if capital:
                cap_region = world.get_region(capital)
                capital_adjacent = bool(
                    cap_region and (marshal.location == capital
                                    or marshal.location in cap_region.adjacent_regions))
            if marshal.location in home or capital_adjacent:
                return self._resolve_last_stand_fight(marshal, enemy, world)
            escape_chance = (self.MARSHAL_FATE_ESCAPE_CHANCE
                             - self.LAST_STAND_BREAKOUT_PENALTY)
        else:
            escape_chance = self.MARSHAL_FATE_ESCAPE_CHANCE

        if (rng if rng is not None else random).random() < escape_chance:
            return None  # He slips the net — the normal retreat proceeds.
        return self._capture_marshal(marshal, captor_nation, world,
                                     context="overrun")

    @staticmethod
    def _alarm_line(world, rows_before) -> str:
        """DDB-42: '\n[Alarm] Europe's alarm rises +5 — Won a battle +3,
        Conquered territory +2.' for the player's own rows written since
        `rows_before`; '' when none (or when the count is unknown)."""
        if rows_before is None:
            return ""
        player = getattr(world, "player_nation", None)
        rows = [r for r in (getattr(world, "threat_sources_this_turn", None) or [])[rows_before:]
                if isinstance(r, dict) and r.get("target") == player
                and int(r.get("amount", 0) or 0) > 0]
        if not rows:
            return ""
        # S14C-X4: the ONE resolver (its dynamic arms included), never the
        # raw table with a raw-key fallback.
        from backend.game_logic.diplomatic_ledger import _threat_source_label
        # S14G-1 (Pre-Deploy S14h part 1, October 26, 2026): the line printed
        # the APPLIED total ("+8") beside RAW parts that did not add up to it
        # (+2 +3 +5 +15 = 25) whenever the cap at 100 clipped a row — the
        # player could not reconcile the figures. Each clipped row now shows
        # its applied share beside its raw part, and the line says the cap
        # clipped it (shown = applied, row by row).
        parts = []
        capped = False
        for r in rows:
            raw = int(r.get("amount", 0) or 0)
            text = f"{_threat_source_label(world, str(r.get('source') or ''))} +{raw}"
            if "applied" in r and int(r["applied"] or 0) != raw:
                text += f" (+{int(r['applied'] or 0)} counted)"
                capped = True
            parts.append(text)
        total = sum(int(r.get("applied", r.get("amount", 0)) or 0) for r in rows)
        head = f"rises +{total}" if total > 0 else "holds at 100"
        return (f"\nEurope's alarm {head} — {', '.join(parts)}"
                f"{' (capped at 100)' if capped else ''}.")

    @staticmethod
    def _alarm_mark(world) -> int:
        """S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): where an
        act's alarm rows begin - the `rows_before` the main attack takes at
        its open (`_attack_open`), for every other site that writes alarm
        rows for the player (the garrison assault, the charge, the unopposed
        march, the landing, the reckless auto-charge). No new seam: it only
        counts the book."""
        return len(getattr(world, "threat_sources_this_turn", None) or [])

    @classmethod
    def _alarm_rider(cls, world, marshal, rows_before) -> str:
        """S14G-X12: the ONE `[Alarm]` line (`_alarm_line`) at a site that is
        not the main attack - the player's own corps only (an AI corps' reply
        prints nothing: the alarm is the player's ledger, Golden Rule 5 keeps
        the AI on the same rows)."""
        if getattr(marshal, "nation", None) != getattr(world, "player_nation", None):
            return ""
        return cls._alarm_line(world, rows_before)

    def last_stand_odds_line(self) -> str:
        """DDB-16 (Pre-Deploy S13b part 2): each road's chance, named on the
        card — the constants the answer rolls (`MARSHAL_FATE_ESCAPE_CHANCE`
        less `LAST_STAND_BREAKOUT_PENALTY`; the last stand's +25% and its
        certain capture)."""
        breakout = int(round((self.MARSHAL_FATE_ESCAPE_CHANCE
                              - self.LAST_STAND_BREAKOUT_PENALTY) * 100))
        bonus = int(round(self.LAST_STAND_BONUS * 100))
        return (f"Fight to the last: one final defense at +{bonus}% that bleeds "
                f"the enemy and halts his pursuit — then the survivors are taken, "
                f"certainly. Attempt a breakout: {breakout}% he cuts his way out, "
                f"{100 - breakout}% he is taken.")

    @staticmethod
    def _standing_last_stand(marshal, world: 'WorldState'):
        """The player's unanswered last-stand question on `marshal`, or None."""
        pending = getattr(marshal, "pending_interrupt", None)
        if (isinstance(pending, dict)
                and pending.get("interrupt_type") == "last_stand"
                and marshal.nation == world.player_nation):
            return pending
        return None

    @staticmethod
    def _retire_standing_ask(marshal, world: 'WorldState') -> None:
        """Clear the question and its rail row together (FA-N68's helper)."""
        from backend.notifications import dismiss_marshal_ask
        marshal.pending_interrupt = None
        dismiss_marshal_ask(world, marshal.name)

    def _resolve_unanswered_last_stand(self, marshal, enemy,
                                       world: 'WorldState', *,
                                       encircled: bool, rng=None):
        """FA-1: a second defeat with the question standing.

        Returns the fate message, or None for the one case that falls back
        to the caller's own arm (a sovereign who is no longer encircled —
        the Guard's toll buys the road as it always has).

        WS-11: `rng` (the battle's own stream) rolls the breakout on a rolled
        campaign seed.
        """
        import random

        self._retire_standing_ask(marshal, world)
        no_word = (f"No word came for {marshal.name}, cornered at "
                   f"{marshal.location} — the enemy did not wait. ")
        if getattr(marshal, "is_sovereign", False):
            if not encircled:
                return None
            # The Guard dies; it does not surrender (the AI sovereign rule).
            return no_word + self._resolve_last_stand_fight(marshal, enemy, world)

        # The aggressive rule, exactly as the AI's own marshals answer it:
        # fight the last stand on home or capital-adjacent ground, else
        # break out.
        home = set(world.nation_starting_regions.get(marshal.nation, []) or [])
        capital = world.get_nation_capital(marshal.nation)
        capital_adjacent = False
        if capital:
            cap_region = world.get_region(capital)
            capital_adjacent = bool(
                cap_region and (marshal.location == capital
                                or marshal.location in cap_region.adjacent_regions))
        if marshal.location in home or capital_adjacent:
            return no_word + self._resolve_last_stand_fight(marshal, enemy, world)
        escape_chance = (self.MARSHAL_FATE_ESCAPE_CHANCE
                         - self.LAST_STAND_BREAKOUT_PENALTY)
        if (rng if rng is not None else random).random() < escape_chance:
            return (no_word + f"{marshal.name} cuts his way out! "
                    + self.apply_successful_breakout(marshal, enemy, world))
        captor = getattr(enemy, "nation", "") or ""
        return no_word + self._capture_marshal(
            marshal, captor, world, context="overrun_unanswered")

    def _resolve_last_stand_fight(self, marshal, enemy, world: 'WorldState') -> str:
        """One final defense at +LAST_STAND_BONUS: the attacker is bled and
        halted for the turn; the survivors are captured after."""
        damage = int(marshal.strength * 0.25 * (1.0 + self.LAST_STAND_BONUS))
        enemy_name = getattr(enemy, "name", "")
        # NP-V (live-drive finding, PRE-EXISTING — it has always affected
        # every marshal's last stand, and row NP only made it loud by
        # giving the moment to the Emperor): the return line below reads
        # `marshal.location`, but `_capture_marshal` moves him to the
        # CAPTOR'S CAPITAL first — so the field he died on was reported as
        # the enemy's capital ("turns at bay at Vienna" for a stand made at
        # Swabia). Capture the field BEFORE the fate machinery moves him.
        field = marshal.location
        if enemy is not None and damage > 0:
            enemy.take_casualties(damage)
            enemy.adjust_morale(-5)
            # Halted this turn: the pursuit stops at the hill he died on.
            enemy.moved_this_turn = True
        world.log_event({
            "type": "last_stand",
            "marshal": marshal.name,
            "nation": marshal.nation,
            "location": marshal.location,
            "enemy": enemy_name,
            "casualties_inflicted": int(damage),
            "message": (
                f"{_shown_name(marshal.name)} makes his last stand at {marshal.location} "
                f"— {damage:,} of {_shown_name(enemy_name)}'s men fall before the end."
            ),
        })
        capture_msg = self._capture_marshal(
            marshal, getattr(enemy, "nation", ""), world,
            context="last_stand")
        return (f"LAST STAND — {_shown_name(marshal.name)} turns at bay at "
                f"{field}! {damage:,} enemy casualties; the "
                f"pursuit is halted. {capture_msg}")

    def _capture_marshal(self, marshal, captor_nation: str,
                         world: 'WorldState', context: str = "") -> str:
        """W6-7 §9.1: the marshal is taken. NP-4 moved the body to
        WorldState.capture_marshal so the destroy_marshal death-guard and
        this fate path share ONE capture seam (the sovereign consequences
        fire there for every road into captivity)."""
        return world.capture_marshal(marshal, captor_nation, context=context)

    def apply_successful_breakout(self, marshal, enemy, world: 'WorldState') -> str:
        """A marshal who WINS the breakout roll gets out — he is not routed.

        Aug 30, 2026 review. The success arm paid the escape price and then
        called `_apply_forced_retreat_or_break`, which shattered the army to
        3-10% — so a won roll cost the toll AND the rout, and the sovereign's
        arm charged the 30% Guard toll on top of that. "He cuts his way out!"
        was printed over a broken army fleeing to the capital.

        FA-N25 (slice 2, Sept 4 2026). That review wrote "the last-stand
        interrupt is only ever raised when `get_safe_retreat_destination` has
        already returned None, i.e. the marshal is encircled" — and it is
        false for the arm that raises it most: `_check_marshal_fate` handles
        encirclement FIRST (captured outright), so the aggressive player's
        ask can only be raised when a retreat destination EXISTS (the
        low-strength and desperation-only arms). Acting on the false premise
        this relocated him to `find_safe_spawn` — measured, Massena at Milan
        with Piedmont one hop away "fell back on Paris", four provinces, at
        no cost — while the AI's identical decision is a one-province
        withdrawal. Now the producer's own question is asked again: the
        adjacent retreat first (with a retreat's march attrition, exactly as
        the forced-retreat branch charges it), the spawn only for the truly
        encircled.

        The escape is a fighting withdrawal: he loses his standing order and
        takes a retreat's disorder, but the army that got out is the army that
        got out.
        """
        old_loc = marshal.location
        attacker_location = getattr(enemy, "location", None) if enemy else None
        destination = world.get_safe_retreat_destination(
            marshal.name, attacker_location)
        encircled = destination is None
        if encircled:
            destination = world.find_safe_spawn(marshal, exclude=marshal.location)
        marshal.occupation_region = None
        marshal.occupation_turns_held = 0
        marshal.occupation_turns_required = 0
        from backend.game_logic import own_order as _own_order
        _keeps_task = _own_order.keeps_task(marshal)    # Row IC, Session 4b: a man on his own keeps it
        if marshal.strategic_order and not _keeps_task:
            marshal.strategic_order = None
            clear_order_bound_interrupt(marshal)  # NPC-2
        marshal.move_to(destination)
        if _keeps_task:
            _own_order.after_retreat(world, marshal)
        attrition_note = ""
        if not encircled:
            attrition = self._executor._calculate_movement_attrition(
                marshal, destination, world, is_retreat=True)
            if attrition.get("total_losses", 0) > 0:
                attrition_note = f" ({attrition['total_losses']:,} lost to the march)"
        marshal.retreating = True
        marshal.retreat_recovery = 0
        marshal.retreated_this_turn = True
        marshal.clear_combat_transient_state()
        world.log_event({
            "type": "retreat",
            "marshal": marshal.name,
            "nation": getattr(marshal, "nation", ""),
            "from": old_loc,
            "to": destination,
            # CA8-5: a breakout under fire is a forced movement, and the
            # dispatch's own_broken/rout classes read this flag.
            "forced": True,
        })
        # S14E-X153 (XD7's sweep): a breakout onto allied or neutral soil puts the
        # corps on campaign pay from the next bill - said after the step, '' for
        # the AI and for home soil.
        from backend.commands.movement_executor import campaign_pay_note, front_note
        # S14G-X29 (Pre-Deploy S14h part 1, October 26, 2026): and the front
        # the step is, if a truce of ours leaves the ally's war on it running.
        return (f"{marshal.name} falls back on {destination}, his corps "
                f"disordered but in the field.{attrition_note}"
                f"{campaign_pay_note(world, marshal, destination, old_loc)}"
                f"{front_note(world, marshal, destination)}")

    @classmethod
    def _stamp_capture_on_report(cls, battle_result, attacker, defender,
                                 free_before) -> None:
        """FA-S17-11: name a capture on the battle report, at any scale.

        `generate_battle_report` runs inside `combat.py`, before the fate
        pass, and the report carries no capture signal — so a 60-casualty
        engagement that took the Emperor closed on "Scarcely an action, Sire
        … too small a scale to signify" and nothing else. Berthier's verdict
        about SCALE is kept (it was true); the capture is appended to it, so
        the gravest mechanical outcome the game has cannot be the one thing
        the report omits. Idempotent: the clause is added once.
        """
        if not cls.THE_CAPTURE_IS_ON_THE_REPORT:
            return
        report = battle_result.get("battle_report")
        if not isinstance(report, dict):
            return
        taken = [m for m in (attacker, defender)
                 if m is not None and getattr(m, "captured_by", "")
                 and m.name in (free_before or set())]
        if not taken:
            return
        clauses = []
        sovereign_clause = ""
        for m in taken:
            who = humanize_entity_name(m.name)
            captor = humanize_entity_name(str(getattr(m, "captured_by", "")))
            if getattr(m, "is_sovereign", False):
                sovereign_clause = cls._sovereign_taken_clause(m)
            else:
                clauses.append(f"And {who} was taken on that field — "
                               f"{captor} holds him.")
        observation = str(report.get("observation") or "")
        # GE-1 verification round: the Emperor's fate LEADS and replaces the
        # verdict about scale — every skirmish verdict denies the day
        # mattered ("the day moved on"), which is false of the one field
        # that took the Emperor. An ordinary marshal's capture is appended
        # to the verdict, as FA-S17-11 ruled.
        if sovereign_clause and not observation.startswith(sovereign_clause):
            observation = sovereign_clause
        for clause in clauses:
            if clause not in observation:
                observation = (observation + " " + clause).strip()
        report["observation"] = observation

    @staticmethod
    def _sovereign_taken_clause(marshal) -> str:
        captor = humanize_entity_name(str(getattr(marshal, "captured_by", "")))
        return f"The Emperor himself was taken on that field — {captor} holds him."

    SOVEREIGN_FELL_CLAUSE = "The Emperor himself fell on that field."


    @classmethod
    def _stamp_death_on_report(cls, battle_result, world, fighters) -> None:
        """GE-1 review round: the death arm FA-S17-11's capture stamp never
        had. The Emperor killed on this field is named on Berthier's report
        (and so on the diorama built from it) — a corps annihilated is small
        by the time it dies, so the report otherwise read "Hardly an
        engagement, Sire … and the day moved on". Idempotent."""
        if not cls.THE_CAPTURE_IS_ON_THE_REPORT or not isinstance(battle_result, dict):
            return
        report = battle_result.get("battle_report")
        if not isinstance(report, dict):
            return
        tombs = getattr(world, "fallen_marshals", {}) or {}
        turn = int(getattr(world, "current_turn", 0) or 0)
        fell = [m for m in fighters
                if m is not None and getattr(m, "is_sovereign", False)
                and m.name not in (getattr(world, "marshals", {}) or {})
                and (tombs.get(m.name) or {}).get("sovereign")
                and int((tombs.get(m.name) or {}).get("turn", -1)) == turn]
        # Verification round: TAKEN on this field too — annihilated and
        # converted to capture at `destroy_marshal`, which runs BEFORE the
        # forced-retreat pass that holds FA-S17-11's stamp, so that stamp's
        # "free before" snapshot already saw him a prisoner.
        taken = [m for m in fighters
                 if m is not None and getattr(m, "is_sovereign", False)
                 and m.name in (getattr(world, "marshals", {}) or {})
                 and getattr(m, "captured_by", "")
                 and int(getattr(m, "captured_turn", -1) or -1) == turn]
        if fell:
            clause = cls.SOVEREIGN_FELL_CLAUSE
        elif taken:
            clause = cls._sovereign_taken_clause(taken[0])
        else:
            return
        # The Emperor's fate replaces the verdict about scale (see
        # `_stamp_capture_on_report`): "Hardly an engagement … and the day
        # moved on" was false of the field that ended the Empire.
        observation = str(report.get("observation") or "")
        if not observation.startswith(clause):
            report["observation"] = clause

    @staticmethod
    def _tell_orders_taken(world) -> str:
        """Row IC, Session 4b (IC4-D2): the captured orders the rout just took,
        told in plain words ("Among the baggage: ..."). Read, then cleared
        (golden rule 4) — a second call, or a re-entry that wrote nothing,
        tells nothing. "" when nothing was taken."""
        taken = getattr(world, "_orders_taken", None)
        world._orders_taken = None
        if not taken:
            return ""
        try:
            from backend.game_logic import learned as _learned
            return _learned.taken_words(world, taken) or ""
        except Exception as exc:
            from backend.errors import report
            report(exc, "combat_executor._tell_orders_taken")
            return ""

    def _apply_forced_retreat_or_break(self, marshal, enemy, world: 'WorldState',
                                       skip_fate: bool = False, rng=None) -> str:
        """
        Apply forced retreat or break the army if surrounded.

        Uses get_safe_retreat_destination (BUG-009 fix) which properly checks
        threat zones. If no safe retreat exists, army is BROKEN.

        W6-7: the marshal-fate check runs FIRST — a cornered marshal
        (strength < 5,000 or desperation-only/encircled retreat) may be
        captured, offered a last stand, or slip away into the normal flow.

        WS-11: `rng` — the battle's own stream — rolls the fate and a broken
        army's survivors on a rolled campaign seed; None keeps both on the
        module `random`.

        Returns message describing what happened.
        """
        import random
        _dice = rng if rng is not None else random

        # DDB-38 (Pre-Deploy S13b part 2): a corps driven from the field has
        # no free strike to make — a forced retreat clears the counter-punch
        # a stalemate earned (conquest #6: "free attack!" offered to a
        # routed Bernadotte). Every road out of a lost field passes here.
        forced_retreat_clears_counter_punch(marshal, world)

        # Row IC, Session 4 (IC-15; INDEPENDENT_COMMAND_SPEC §10.2, §10.3): the
        # one road out of every lost field is where orders are TAKEN — before
        # anything below wipes the routed man's order. A corps of a court at
        # war with France, routed by a French corps: its court's written
        # orders (`learned.from_rout`). A French marshal ON HIS OWN, routed:
        # the court learns his task (`war_plans.learns_of`). Never on the fate
        # re-entry (`skip_fate`: the same rout, answered).
        if not skip_fate:
            from backend.game_logic import learned as _learned
            _taken = _learned.a_rout(world, marshal, enemy)
            if _taken:
                world._orders_taken = _taken     # read once by the battle's telling

        if not skip_fate:
            fate_msg = self._check_marshal_fate(
                marshal, enemy, world, **({"rng": rng} if rng is not None else {}))
            if fate_msg is not None:
                return fate_msg

        # NP-4: the Guard's toll note (stamped by the sovereign escape arm
        # in _check_marshal_fate; read once, then cleared — golden rule 4).
        # Prefixed onto whatever retreat message the flow below builds.
        _toll_note = getattr(marshal, "_sovereign_toll_note", "")
        if _toll_note:
            marshal._sovereign_toll_note = ""
        # FA-1: a standing question retired because the road opened (read
        # once, then cleared — golden rule 4).
        _fate_note = getattr(marshal, "_fate_note", "")
        if _fate_note:
            marshal._fate_note = ""

        # Try to find safe retreat location using threat-aware pathfinding
        # Pass attacker location to prioritize retreating AWAY from the threat
        attacker_location = getattr(enemy, 'location', None) if enemy else None
        retreat_to = world.get_safe_retreat_destination(marshal.name, attacker_location)

        if retreat_to:
            # ════════════════════════════════════════════════════════════
            # NORMAL FORCED RETREAT: Safe location found
            # ════════════════════════════════════════════════════════════
            old_loc = marshal.location
            # Clear occupation state (Phase 6.2.F) — forced retreat breaks occupation
            marshal.occupation_region = None
            marshal.occupation_turns_held = 0
            marshal.occupation_turns_required = 0
            # Clear strategic order before moving (forced retreat breaks all orders)
            # — but Row IC, Session 4b (IC4-D3, the user's "beaten, he keeps his
            # autonomy"): a man on his own keeps his task; his post is broken
            # and he rallies (`own_order.after_retreat`, after the move below).
            strategic_msg = ""
            from backend.game_logic import own_order as _own_order
            _keeps_task = _own_order.keeps_task(marshal)
            if _keeps_task:
                strategic_msg = (f" {_shown_name(marshal.name)} keeps his task — "
                                 "he will rally and carry on.")
            elif marshal.strategic_order:
                cmd_type = marshal.strategic_order.command_type
                # IC4b-33: the sentence names HIS ORDER — the player's own man
                # only. An enemy's letter-following marshal carries his court's
                # written orders since the war plans; what France knows of them
                # is the spy's to tell (the order is still broken either way).
                _ours = getattr(marshal, 'nation', '') == getattr(world, 'player_nation', 'France')
                if cmd_type == "HOLD":
                    if _ours:
                        strategic_msg = f" {_shown_name(marshal.name)}'s HOLD order at {old_loc} is broken!"
                    marshal.holding_position = False
                    marshal.hold_region = ""
                elif _ours:
                    strategic_msg = f" {_shown_name(marshal.name)}'s {cmd_type} order is cancelled!"
                # Notification: forced retreat voided strategic order (player only)
                if getattr(marshal, 'nation', '') == getattr(world, 'player_nation', 'France'):
                    from backend.notifications import (
                        create_notification, NotificationPriority, FORCED_RETREAT_ORDER_VOIDED,
                    )
                    world.notifications.add(create_notification(
                        notification_type=FORCED_RETREAT_ORDER_VOIDED,
                        priority=NotificationPriority.HIGH,  # DDB-46: an event
                        title=f"{_shown_name(marshal.name)} orders lost",
                        message=f"{_shown_name(marshal.name)} was forced to retreat to {retreat_to}. Their {cmd_type} order has been cancelled.",
                        turn_created=int(world.current_turn),
                        details={"marshal": marshal.name, "order_type": cmd_type, "retreat_to": retreat_to},
                    ))
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2
            marshal.move_to(retreat_to)  # Use move_to() for proper state clearing
            if _keeps_task:
                _own_order.after_retreat(world, marshal)
            # S14E-X251 (S14f p3, October 25, 2026): a rout out of (or into) a
            # capital moves the pair's siege component AFTER the battle's
            # stamp (step 8 reads the corps still standing in the capital).
            from backend.game_logic.diplomacy import recalculate_war_scores_for_march
            recalculate_war_scores_for_march(world, marshal, old_loc, retreat_to)
            # Movement attrition on forced retreat (Phase 6.2.F) — halved rate
            forced_retreat_attrition = self._executor._calculate_movement_attrition(marshal, retreat_to, world, is_retreat=True)
            marshal.retreating = True
            marshal.retreat_recovery = 0  # Start recovery at stage 0
            marshal.retreated_this_turn = True  # Mark for ally covering system
            attrition_note = ""
            if forced_retreat_attrition["total_losses"] > 0:
                attrition_note = f" ({forced_retreat_attrition['total_losses']:,} lost to march)"
            # Log retreat event
            world.log_event({
                "type": "retreat",
                "marshal": marshal.name,
                "nation": getattr(marshal, "nation", ""),
                "from": old_loc,
                "to": retreat_to,
                # CA8-5: this is a ROUT, not an ordered withdrawal. The
                # dispatch's `own_broken` headline reads this flag; without
                # it the class was unreachable in ordinary play (see
                # dispatch.py). Voluntary retreats never carry it.
                "forced": True,
            })
            # Recovery duration is command-aware (MC gate Q3): 3 turns baseline,
            # 2 for a high-command marshal who rallies 2 stages/turn.
            recovery_turns = -(-3 // marshal.get_rally_stages_per_turn())
            # NP-4: the Guard's blood price leads the sentence — the toll
            # note only ever rides THIS branch (the sovereign escape arm
            # fires only when a retreat destination exists).
            _toll_prefix = f"{_toll_note} " if _toll_note else ""
            _fate_prefix = f"{_fate_note} " if _fate_note else ""
            # S14E-X89: a rout onto allied or neutral soil puts the corps on
            # campaign pay from the next bill - said after the step (the
            # plain move's own line), '' for the AI and for home soil.
            from backend.commands.movement_executor import campaign_pay_note, front_note
            _pay_note = campaign_pay_note(world, marshal, retreat_to, old_loc)
            # S14G-X29: ... and the front the rout lands on (the pay's sibling).
            _pay_note += front_note(world, marshal, retreat_to)
            return f"{_fate_prefix}{_toll_prefix}{_shown_name(marshal.name)}'s broken army flees{_whither(world, marshal, retreat_to)}!{strategic_msg}{attrition_note} (recovering for {recovery_turns} turns){_pay_note}"
        else:
            # ════════════════════════════════════════════════════════════
            # SURROUNDED - ARMY BROKEN: No safe retreat possible
            # Army shatters, survivors flee to capital with 3-10% strength
            # ════════════════════════════════════════════════════════════
            old_loc = marshal.location
            old_strength = marshal.strength

            # Calculate survivors (3-10% of current strength)
            survival_rate = _dice.uniform(0.03, 0.10)
            # Minimum 1000 survivors, but a rout can never leave MORE troops than
            # the army had when it broke: for a sub-1000 army the flat floor would
            # otherwise be a net gain (an 800-man corps "shatters" to 1000).
            # FA-N32 (slice 17): ONE helper, shared with the two auto-charge
            # "surrounded" arms in world_state that never got this clamp.
            from backend.game_logic.combat import rout_survivors
            survivors = rout_survivors(old_strength, survival_rate)

            # V2-65: Find safe spawn (capital may be enemy-occupied)
            # V2-93: Exclude battle location so broken marshal doesn't stay in place
            spawn_loc = world.find_safe_spawn(marshal, exclude=marshal.location)

            # Apply broken state
            # NOTE: Broken armies do NOT set retreated_this_turn because:
            # 1. They flee to capital (not adjacent region) - no ally cover possible
            # 2. They're in BROKEN state with 3-10% strength - not a normal retreat
            marshal.move_to(spawn_loc)  # Use move_to() for proper state clearing
            # S14E-X251: ... and a shattered army fleeing to its spawn the same.
            from backend.game_logic.diplomacy import recalculate_war_scores_for_march
            recalculate_war_scores_for_march(world, marshal, old_loc, spawn_loc)
            marshal.strength = survivors
            marshal.morale = 20  # Shattered morale
            marshal.broken = True
            marshal.broken_recovery = 0  # Start at stage 0 (4 turns to recover)

            # Clear all combat transient state (single source of truth)
            marshal.retreating = False
            marshal.retreat_recovery = 0
            marshal.clear_combat_transient_state()

            # Clear strategic order (army shattered, all orders void) — but a
            # man on his own keeps his task (Row IC, Session 4b): broken, he
            # recovers, then carries on.
            strategic_msg = ""
            from backend.game_logic import own_order as _own_order
            if _own_order.keeps_task(marshal):
                _own_order.after_retreat(world, marshal)
                strategic_msg = (f" {_shown_name(marshal.name)} keeps his task — "
                                 "he will recover and carry on.")
            elif marshal.strategic_order:
                cmd_type = marshal.strategic_order.command_type
                # IC4b-33: the player's own man only (see the forced retreat's arm)
                if getattr(marshal, 'nation', '') == getattr(world, 'player_nation', 'France'):
                    if cmd_type == "HOLD":
                        strategic_msg = f" {_shown_name(marshal.name)}'s HOLD position at {old_loc} is lost!"
                    else:
                        strategic_msg = f" {_shown_name(marshal.name)}'s {cmd_type} order is void!"
                # Notification: broken army voided strategic order (player only)
                if getattr(marshal, 'nation', '') == getattr(world, 'player_nation', 'France'):
                    from backend.notifications import (
                        create_notification, NotificationPriority, FORCED_RETREAT_ORDER_VOIDED,
                    )
                    world.notifications.add(create_notification(
                        notification_type=FORCED_RETREAT_ORDER_VOIDED,
                        priority=NotificationPriority.HIGH,  # DDB-46: an event
                        title=f"{_shown_name(marshal.name)} orders lost",
                        message=f"{_shown_name(marshal.name)}'s army was shattered at {old_loc}. Their {cmd_type} order is void.",
                        turn_created=int(world.current_turn),
                        details={"marshal": marshal.name, "order_type": cmd_type, "location": old_loc},
                    ))
                marshal.strategic_order = None
                clear_order_bound_interrupt(marshal)  # NPC-2

            # Slice 17 review round (L2-2): the sentence quotes what was APPLIED,
            # not the dice — `rout_survivors` floors and clamps the count, and
            # "Only 900 survivors (5%)" was printed for a 900-man corps that
            # kept every man.
            survival_percent = int(survivors * 100 // max(1, int(old_strength)))
            # Log marshal_broken event
            world.log_event({
                "type": "marshal_broken",
                "marshal": marshal.name,
                "nation": getattr(marshal, "nation", ""),
                "location": old_loc,
            })
            # Command-aware duration (MC gate Q3): 4 turns baseline, 2 for a
            # high-command marshal who rallies 2 stages/turn.
            broken_turns = -(-4 // marshal.get_rally_stages_per_turn())
            return (
                f"{_shown_name(marshal.name)}'s army is surrounded and shattered at {old_loc}. "
                f"Only {survivors:,} survivors ({survival_percent}%) escape to {spawn_loc}.{strategic_msg} "
                f"The army is Broken: for {broken_turns} turns it can only recruit."
            )

    def _execute_bombardment(self, marshal, defender, world: WorldState, game_state,
                             rng=None) -> Dict:
        """
        Execute ranged bombardment: artillery fires from adjacent region.

        This is NOT a battle — no winner/loser, no counter-punch, no morale swing
        on attacker. Bombardment grinds the target from range at low risk.

        Routing: Called from _execute_attack when artillery attacks a target
        in a different (adjacent) region. Same-region artillery attacks use
        the normal resolve_battle() path.

        Spec reference: BOMBARDMENT_SPEC.md §4

        WS-11: `rng` is the stream of the battle these guns support. A
        bombardment ordered on its own makes its own (keyed on the battery's
        salvo of the turn, so a second salvo draws different dice); on the
        `historical` seed both are None and every draw stays on the module
        `random`.
        """
        import random
        from backend.models.region import TERRAIN_BOMBARDMENT_MODIFIER

        # ════════════════════════════════════════════════════════════
        # S5-5: NO-GUNS GUARD (single source). Every bombardment caller —
        # the normal attack route, the strategic/defiant re-exec, and the
        # meta post-objection route — funnels through here, so a marshal
        # with no artillery can never open a bombardment. Previously the
        # post-objection path (meta_executor) re-ran this unguarded.
        # ════════════════════════════════════════════════════════════
        if not getattr(marshal, 'artillery', False):
            return {
                "success": False,
                "message": (
                    f"{marshal.name} commands no artillery — there are no guns "
                    f"to open a bombardment. Order an assault to close with the "
                    f"enemy instead."
                ),
            }

        # ════════════════════════════════════════════════════════════
        # NV-4 review (Aug 2, 2026): GUNS DO NOT CARRY ACROSS A STRAIT.
        # A PHYSICAL rule, not a naval-control one — which is why it lives
        # here at the single bombardment seam and not in crossing_check.
        # The attack-arm crossing gate already refuses a COVERED link, but
        # once the covering fleet was sunk the water read "open" and a
        # London battery could shell Flanders across 30km of sea (measured:
        # success=True with both fleets at 0). Range across water is an
        # expedition's problem; a battery's is powder and ballistics.
        # Same seam both call sites (normal route + SUPPORT auto-bombard),
        # both sides (GR5). Dormant in one read on fleet-less worlds —
        # legacy maps have no sea links, so is_sea_link is always False.
        # ════════════════════════════════════════════════════════════
        from backend.game_logic.naval import is_sea_link
        if is_sea_link(world, marshal.location, defender.location):
            return {
                "success": False,
                "message": (
                    f"{_shown_name(marshal.name)}'s guns cannot reach "
                    f"{defender.location if _whither(world, defender, 'x') else 'him'} — "
                    f"no battery carries across open water, Sire. The sea is "
                    f"the fleet's business."
                ),
            }

        # Session G4: no guns from a sanctuary — the ground the battery
        # stands on belongs to a court at peace with its target.
        sanctuary = fires_from_a_sanctuary(world, marshal, getattr(defender, "nation", ""))
        if sanctuary:
            return {
                "success": False,
                "message": (
                    f"{marshal.name}'s guns stand on the soil of "
                    f"{formed_display_name(world, sanctuary)}, which is at peace with "
                    f"{formed_display_name(world, defender.nation)} — no battery opens "
                    f"fire from neutral ground."
                ),
            }

        # ════════════════════════════════════════════════════════════
        # BOMBARDMENT LIMIT CHECK: max 2 per turn
        # ════════════════════════════════════════════════════════════
        if getattr(marshal, 'bombardments_this_turn', 0) >= 2:
            return {
                "success": False,
                "message": (
                    f"{marshal.name}'s guns have expended their ammunition for today. "
                    f"The battery needs time to resupply. (Max 2 bombardments per turn)"
                )
            }

        # ════════════════════════════════════════════════════════════
        # DAMAGE CALCULATION (§4.2)
        # ════════════════════════════════════════════════════════════
        defender_region = world.get_region(defender.location)
        terrain = defender_region.terrain if defender_region else "plains"
        terrain_mod = TERRAIN_BOMBARDMENT_MODIFIER.get(terrain, 1.0)

        base_rate = 0.04  # 4% of defender's strength
        shock_skill = marshal.get_effective_skill("shock")
        damage_multiplier = 1.0 + (shock_skill / 15.0)

        # SQUARE FORMATION (Session 67): +50% bombardment damage vs packed square
        square_bombardment_bonus = 1.0
        if getattr(defender, 'square_formation', False):
            square_bombardment_bonus = 1.50

        raw_damage = defender.strength * base_rate * damage_multiplier * terrain_mod * square_bombardment_bonus
        if rng is None:
            rng = battle_dice(world, marshal, defender, getattr(defender, "location", ""),
                              kind="bombard",
                              salvo=getattr(marshal, 'bombardments_this_turn', 0))
        _dice = rng if rng is not None else random
        variance = _dice.uniform(0.80, 1.20)
        defender_casualties = int(raw_damage * variance)

        # ════════════════════════════════════════════════════════════
        # RETURN CASUALTIES (§4.3) — counter-battery / wear
        # ════════════════════════════════════════════════════════════
        return_rate = 0.015  # 1.5% of own strength
        return_variance = _dice.uniform(0.80, 1.20)
        attacker_casualties = max(1, int(marshal.strength * return_rate * return_variance))

        # ════════════════════════════════════════════════════════════
        # FORT DEGRADATION (§5)
        # ════════════════════════════════════════════════════════════
        fortification_degraded = False
        fortification_old = 0.0
        fortification_new = 0.0
        if getattr(defender, 'defense_bonus', 0) > 0:
            fortification_old = defender.defense_bonus
            degradation_amount = 0.10  # Always artillery rate for bombardment
            defender.defense_bonus = max(0, round(defender.defense_bonus - degradation_amount, 2))
            fortification_new = defender.defense_bonus
            fortification_degraded = True

        # ════════════════════════════════════════════════════════════
        # APPLY CASUALTIES
        # ════════════════════════════════════════════════════════════
        pre_defender_strength = defender.strength
        defender.take_casualties(defender_casualties)
        marshal.take_casualties(attacker_casualties)

        # ════════════════════════════════════════════════════════════
        # MORALE EFFECTS (§4.7)
        # Defender: -3 per bombardment. Attacker: None.
        # SQUARE FORMATION (Session 67): Extra -15 morale (packed troops panic under shells)
        # ════════════════════════════════════════════════════════════
        bombardment_morale = -3
        if getattr(defender, 'square_formation', False):
            bombardment_morale -= 15
        _morale_before = defender.morale
        defender.adjust_morale(bombardment_morale)
        # m3: guns alone never break a corps — nor rally one (`shelled_morale`, WS-3)
        defender.morale = shelled_morale(_morale_before, defender.morale)

        # Capture target location before defender might be broken/moved
        target_location = defender.location

        # ════════════════════════════════════════════════════════════
        # COLLATERAL DAMAGE (§4.4): Shells hit other forces in target region
        # 40% chance per non-primary marshal, 25% of primary raw damage
        # Affects marshals only — not capital garrisons or detachments
        # ════════════════════════════════════════════════════════════
        collateral_results = []
        collateral_messages = []
        friendly_fire_redemption = None

        all_in_region = [
            m for m in world.get_marshals_in_region(target_location)
            if m.name != defender.name and m.strength > 0
            and not getattr(m, 'broken', False)
            and not getattr(m, 'retreating', False)
            # BA2-X12: never the battery itself (it took its own stray shells)
            and (m.name != marshal.name or not a_battery_is_spared_its_own_shells())
        ]

        for force in all_in_region:
            if _dice.random() < 0.40:
                collateral_raw = raw_damage * 0.25  # 25% of primary raw damage
                # FUN-B5 COVER (December 6, found while testing the review's fix):
                # a salvo on Mack (52,000) took 750 of the 3,000 men of Smola's gun
                # corps standing behind him — a quarter of the guns, where Mack lost
                # a twentieth — because a stray hit is a share of the TARGET's raw
                # damage, whatever the size of the corps it falls on. Guns that stand
                # behind their line (`line_before_the_guns`, the one rule) are found
                # by stray shells by their own men, never by more than before.
                if line_before_the_guns(world, force) is not None:
                    collateral_raw = min(collateral_raw, force.strength * base_rate * damage_multiplier
                                         * terrain_mod * 0.25)
                collateral_variance = _dice.uniform(0.80, 1.20)
                collateral_casualties = int(collateral_raw * collateral_variance)

                if collateral_casualties > 0:
                    force.take_casualties(collateral_casualties)
                    _force_morale_before = force.morale
                    force.adjust_morale(-1)
                    # m3: the same floor for collateral, and never a rally (WS-3)
                    force.morale = shelled_morale(_force_morale_before, force.morale)

                    is_friendly = (force.nation == marshal.nation)

                    collateral_entry = {
                        "name": force.name,
                        "nation": force.nation,
                        "casualties": int(collateral_casualties),
                        "friendly_fire": is_friendly,
                    }
                    collateral_results.append(collateral_entry)

                    if is_friendly:
                        collateral_messages.append(
                            f"  FRIENDLY FIRE: {force.name} ({marshal.nation}) "
                            f"— {collateral_casualties:,} casualties from stray shells!"
                        )
                        # Trust penalty: -5 (§4.4)
                        force.trust.modify(-5)
                        # Relationship penalty: -1 with artillery marshal
                        force.modify_relationship(marshal.name, -1)
                        # Notification: friendly fire trust penalty (player only)
                        if force.nation == getattr(world, 'player_nation', 'France'):
                            from backend.notifications import (
                                create_notification, NotificationPriority, FRIENDLY_FIRE_TRUST,
                            )
                            trust_val = int(force.trust.value)
                            world.notifications.add(create_notification(
                                notification_type=FRIENDLY_FIRE_TRUST,
                                priority=NotificationPriority.HIGH,
                                title=f"Friendly fire — {force.name}",
                                message=f"{force.name} caught in {marshal.name}'s bombardment. Trust dropped to {trust_val}.",
                                turn_created=int(world.current_turn),
                                details={"victim": force.name, "bombarder": marshal.name, "trust": trust_val},
                            ))

                        # Redemption threshold check (§4.4)
                        # Only trigger for first victim — game handles one
                        # redemption at a time; others fire on next action.
                        if not friendly_fire_redemption:
                            friendly_fire_redemption = (
                                world.disobedience_system.check_redemption_threshold(force, world))
                    else:
                        collateral_messages.append(
                            f"  Collateral: {force.name} ({force.nation}) "
                            f"— {collateral_casualties:,} casualties from stray shells"
                        )

                    # Collateral target destroyed
                    if force.strength <= 0 and force.name in world.marshals:
                        if the_guns_kill_outright():
                            # WS-R5: shelled to nothing is destroyed at the field.
                            # FR2-3 (the session's review): a corps of the battery's
                            # OWN court is credited to nobody, and its own guns are
                            # no battlefield fate — no death roll for a sovereign.
                            _fall = self._fall_clause(world, force, world.destroy_marshal(
                                force, cause="friendly_fire" if is_friendly else "bombardment",
                                victor="" if is_friendly else marshal.nation,
                                location=target_location)).strip()
                            if _fall:
                                collateral_messages.append("  " + _fall)
                        else:
                            self._apply_forced_retreat_or_break(
                                force, marshal, world,
                                **({"rng": rng} if rng is not None else {}))  # WS-11
                        _baggage = self._tell_orders_taken(world)
                        if _baggage:
                            collateral_messages.append("  " + _baggage)

        # ════════════════════════════════════════════════════════════
        # INCREMENT COUNTERS
        # ════════════════════════════════════════════════════════════
        marshal.bombardments_this_turn += 1
        marshal.increment_attacks_this_turn()  # Shares exhaustion counter
        marshal.in_combat_this_turn = True  # For cannon fire interrupt detection
        marshal.idle_turns = 0
        marshal.acted_this_turn = True  # Prevents idle increment at turn end

        # Record attack for flanking system (bombardment counts)
        world.record_attack(marshal.name, marshal.location, target_location,
                            marshal.nation)

        # Record battle for cannon fire detection (hearing the guns)
        world.record_battle(target_location, marshal.name, defender.name, "bombardment")

        # R1 Pipeline: centralized diplo recording (Bug 5 fix — bombardment was missing this)
        self._post_combat_pipeline({
            'attacker': marshal,
            'defender': defender,
            'battle_region': target_location,
            'outcome': 'bombardment',
            'attacker_won': True,
            'defender_won': False,
            'attacker_casualties': int(attacker_casualties),
            'defender_casualties': int(defender_casualties),
            'pre_battle_attacker_strength': int(marshal.strength + attacker_casualties),
            'pre_battle_defender_strength': int(pre_defender_strength),
            'battle_result': None,
            'conquered': False,
            'is_bombardment': True,
            'skip_coordination_clear': True,
            'skip_log_battle_event': True,
            'skip_intel_update': True,
            'skip_idle_reset': True,
            'skip_exhaustion': True,
            'skip_cannon_fire_record': True,
            'skip_war_damage': True,
        }, world)

        # ════════════════════════════════════════════════════════════
        # CHECK IF DEFENDER DESTROYED (§4.8)
        # Reuses _apply_forced_retreat_or_break for consistent state clearing.
        # Region NOT captured — artillery doesn't advance.
        # ════════════════════════════════════════════════════════════
        enemy_destroyed = defender.strength <= 0
        destroyed_msg = ""
        if enemy_destroyed and defender.name in world.marshals:
            if the_guns_kill_outright():
                # WS-R5: shelled to nothing is destroyed at once, at the field
                # (the tombstone, the fall event, the kill counted, a
                # sovereign's battlefield fate) — never routed with 0 men.
                _fall = self._fall_clause(world, defender, world.destroy_marshal(
                    defender, cause="bombardment", victor=marshal.nation,
                    location=target_location)).strip()
                destroyed_msg = f"\n{_fall}" if _fall else ""
            else:
                # Use the existing break system for proper state clearing
                break_msg = self._apply_forced_retreat_or_break(
                    defender, marshal, world,
                    **({"rng": rng} if rng is not None else {}))  # WS-11
                destroyed_msg = f"\n{break_msg}"
            _baggage = self._tell_orders_taken(world)
            if _baggage:
                destroyed_msg += f"\n{_baggage}"

        # ════════════════════════════════════════════════════════════
        # BUILD NARRATIVE MESSAGE
        # ════════════════════════════════════════════════════════════
        terrain_display = terrain.replace("_", " ").title()
        if terrain_mod > 1.0:
            terrain_note = f" Open {terrain_display} terrain offers no cover from the shells."
        elif terrain_mod < 0.80:
            terrain_note = f" The {terrain_display} terrain provides significant cover, reducing effectiveness."
        elif terrain_mod < 1.0:
            terrain_note = f" The {terrain_display} terrain provides some cover."
        else:
            terrain_note = ""

        fort_note = ""
        if fortification_degraded:
            if fortification_new <= 0:
                fort_note = " The enemy fortifications have been completely destroyed!"
            else:
                fort_note = f" Enemy fortifications degraded ({int(fortification_old * 100)}% → {int(fortification_new * 100)}%)."

        destroyed_note = ""
        if enemy_destroyed:
            destroyed_note = destroyed_msg  # Contains break/shatter message from existing system

        collateral_note = ""
        if collateral_messages:
            collateral_note = "\n\n  -- Collateral Damage --\n" + "\n".join(collateral_messages)

        message = (
            f"{'=' * 40}\n"
            f"  BOMBARDMENT: {marshal.name} → {defender.name}\n"
            f"{'=' * 40}\n"
            f"{marshal.name}'s guns thunder from {marshal.location}, "
            f"raining shells on {defender.name}'s position at {target_location}.\n"
            f"{terrain_note}\n"
            f"  Enemy casualties: {defender_casualties:,} "
            f"({defender.name}: {pre_defender_strength:,} → {int(defender.strength):,})\n"
            f"  Return fire/wear: {attacker_casualties:,} "
            f"({marshal.name}: {int(marshal.strength + attacker_casualties):,} → {int(marshal.strength):,})\n"
            f"  Defender morale: {int(defender.morale)}%"
            f"{fort_note}{destroyed_note}{collateral_note}"
        )

        # ════════════════════════════════════════════════════════════
        # BOMBARDMENT ADVISORY (carry forward from old system)
        # ════════════════════════════════════════════════════════════
        bombardment_advisory = None
        if not enemy_destroyed:
            defender_fort = getattr(defender, 'defense_bonus', 0)
            target_reg = world.get_region(target_location)
            has_fort_building = (target_reg.has_building("fortification")
                                if target_reg and hasattr(target_reg, 'has_building') else False)
            if defender_fort <= 0 and not has_fort_building:
                bombardment_advisory = (
                    f"Sire, the enemy fortifications at {target_location} are crumbling. "
                    f"An infantry assault would now have favorable odds."
                )

        # ════════════════════════════════════════════════════════════
        # EVENT LOG (§8)
        # ════════════════════════════════════════════════════════════
        bombardment_event = {
            "type": "bombardment",
            "attacker": marshal.name,
            "attacker_nation": marshal.nation,
            "defender": defender.name,
            "defender_nation": defender.nation,
            "attacker_location": marshal.location,
            "defender_location": target_location,
            "attacker_casualties": int(attacker_casualties),
            "defender_casualties": int(defender_casualties),
            "terrain": terrain,
            "terrain_modifier": int(terrain_mod * 100),
            "fort_degraded": fortification_degraded,
            "fort_old": int(fortification_old * 100),
            "fort_new": int(fortification_new * 100),
            "collateral": collateral_results,
        }
        world.log_event(bombardment_event)

        # Fog of War: Bombardment grants visibility on target region — BA2-X20:
        # to the crown whose guns fired, the crowns of the corps they struck
        # and the crown on whose soil it was.
        from backend.game_logic import intel_surfaces as _surf
        if _surf.battle_lights_field(world, target_location, marshal, defender, all_in_region):
            world.update_intel_from_battle(target_location, world.current_turn)
        else:
            # The review, lane 4: an ally's guns in a shared war are news.
            from backend.game_logic import battle_news as _news
            _news.of_a_cannonade(world, target_location, marshal, defender)

        # ════════════════════════════════════════════════════════════
        # BERTHIER OBSERVATION (§11)
        # ════════════════════════════════════════════════════════════
        from backend.game_logic.battle_report import generate_bombardment_report

        berthier_observation = generate_bombardment_report({
            "attacker_name": marshal.name,
            "defender_name": defender.name,
            "attacker_casualties": int(attacker_casualties),
            "defender_casualties": int(defender_casualties),
            "defender_remaining": int(defender.strength),
            "defender_original": int(pre_defender_strength),
            "terrain": terrain,
            "terrain_modifier": terrain_mod,
            "fort_degraded": fortification_degraded,
            "fort_old": fortification_old,
            "fort_new": fortification_new,
            "collateral": collateral_results,
            "attacker_nation": marshal.nation,
        }, player_nation=str(getattr(world, "player_nation", "France") or "France"))

        # ════════════════════════════════════════════════════════════
        # BUILD RESULT DICT
        # ════════════════════════════════════════════════════════════
        bombardments_remaining = max(0, 2 - marshal.bombardments_this_turn)

        result = {
            "success": True,
            "action": "bombardment",
            "message": message,
            "bombardment_result": {
                "attacker": {
                    "name": marshal.name,
                    "casualties": int(attacker_casualties),
                    "remaining": int(marshal.strength),
                },
                "defender": {
                    "name": defender.name,
                    "casualties": int(defender_casualties),
                    "remaining": int(defender.strength),
                    "morale": int(defender.morale),
                },
                "terrain": terrain,
                "terrain_modifier": int(terrain_mod * 100),
                "fort_degraded": fortification_degraded,
                "fort_old": int(fortification_old * 100),
                "fort_new": int(fortification_new * 100),
                "bombardments_remaining": int(bombardments_remaining),
                "collateral": collateral_results,
                "berthier_observation": str(berthier_observation),
            },
            "events": [bombardment_event],
            "new_state": game_state,
        }

        if bombardment_advisory:
            result["bombardment_advisory"] = bombardment_advisory

        # Friendly fire redemption event (§4.4)
        if friendly_fire_redemption:
            result["redemption_event"] = friendly_fire_redemption

        return result

    def _build_opening_attack_guidance(self, world: WorldState) -> Dict:
        """Build first-hour guidance for the naive Ney-vs-Wellington opener."""
        drouot = world.get_marshal("Drouot")
        davout = world.get_marshal("Davout")

        preparation_steps = []
        if drouot and drouot.nation == world.player_nation and drouot.strength > 0:
            preparation_steps.append(
                "Move Drouot to Belgium first so he can bombard Waterloo before Ney commits."
            )
        if davout and davout.nation == world.player_nation and davout.strength > 0:
            preparation_steps.append(
                "Bring Davout forward before committing Ney alone so Wellington does not meet a single unsupported thrust."
            )
        if not preparation_steps:
            preparation_steps.append(
                "Bring another French marshal forward before committing Ney alone."
            )

        return {
            "title": "BERTHIER'S WARNING",
            "message": (
                '"Sire, a lone rush at Wellington from Belgium teaches the wrong lesson. '
                'Waterloo is ready for him, and Ney will spend men before you have shown the counterplay."'
            ),
            "tip": "Better line: " + " ".join(preparation_steps),
            "warning": (
                "The direct unsupported assault is still risky. "
                "Soften Waterloo or add support before asking Ney to force the issue."
            ),
            "summary": (
                "Berthier halts the direct Ney assault long enough to point out a better opening."
            ),
        }

    def _should_surface_opening_attack_guidance(
        self,
        marshal,
        enemy_marshal,
        world: WorldState,
        command: Optional[dict] = None,
    ) -> bool:
        """Intercept the common first-hour bad opener once per campaign.

        S14D-X1 (October 23, 2026): only a DIRECT player order may surface the
        card — a standing PURSUE run by `process_strategic_orders` on turn 1
        flipped the latch, reported the order `completed` with no battle and
        carried no `opening_attack_guidance` key, so the lesson was lost for
        the campaign."""
        if command and (command.get("_strategic_execution")
                        or command.get("_autonomous_execution")):
            return False
        if world.current_turn != 1:
            return False
        if getattr(world, "opening_attack_guidance_shown", False):
            return False
        if marshal.nation != world.player_nation:
            return False
        if marshal.name != "Ney" or enemy_marshal.name != "Wellington":
            return False
        if marshal.location != "Belgium" or enemy_marshal.location != "Waterloo":
            return False

        # If the player has already staged support into Belgium, let the attack proceed.
        has_setup_support = any(
            ally.nation == marshal.nation
            and ally.name != marshal.name
            and ally.location == marshal.location
            and ally.strength > 0
            for ally in world.marshals.values()
        )
        return not has_setup_support

    @_gives_back_what_no_blow_spent          # WS-15, every road (the driver stays a driver)
    @_waits_for_the_hand                     # FUN-B2: a key battle the player orders waits for his card
    def _execute_attack(self, marshal, target, world: WorldState, game_state,
                        skip_reckless_popup: bool = False,
                        command: Dict = None) -> Dict:
        """
        Execute an attack order with combat and region conquest.

        If attacking a region, will capture it after defeated all defenders.
        Handles undefended regions with instant capture.

        Args:
            skip_reckless_popup: If True, skip the recklessness popup check.
                                 Used when called from respond_to_glorious_charge.
            command: W6-4 — the parsed command dict, passed ONLY by the
                direct player dispatch. Its presence (minus the AI /
                strategic / muster-confirmed flags) arms the muster-preview
                gate; every other caller (strategic execution, auto-dispatch,
                defiance, post-objection) leaves it None and bypasses.

        CODE-2a (October 2026): a driver of named stages behind one
        `AttackContext`. A stage returns `_NEXT_STAGE` to continue or the
        result to stop; nothing on the context reaches the wire.

         1. `_attack_open` — Square break, the war-purpose stager, counter-punch, drill and moved-artillery gates.
         2. `_attack_reckless_cavalry` — Phase 3 recklessness: the glorious-charge popup or the AI auto-charge.
         3. `_attack_nearest_target` — PT-H3 / ESP-EV-4: a target left open (or a named nation) resolved to the nearest foe.
         4. `_attack_resolve_target` — Fuzzy-match the named target; EC-9 coalition guard; ESP-EV-4 guessed-target guard.
         5. `_attack_range_check` — The target's location and the attack-range check.
         6. `_attack_engagement_and_crossing` — Engagement lock, the DEF-5 crossing gate (attack arm), NV-9 guns over a strait.
         7. `_attack_war_and_bombard_target` — Auto war declaration; region-name bombardment targeting, garrisons and raids.
         8. `_attack_routing_and_muster` — Opening guidance, bombardment routing, PF-7, the W6-4 muster preview and gate.
         9. `_attack_cover_flank_charge` — An ally covers a retreated target; flanking origin; Ney's two-region charge.
        10. `_attack_reinforce_and_coordinate` — Reinforcement arrivals, coordination context, casualty participants, NP-V presence.
        11. `_attack_overwatch_and_auto_bombard` — Enemy overwatch count; SUPPORT auto-bombardment before the battle.
        12. `_attack_dead_defender` — An auto-bombardment that killed the defender: the win without a battle.
        13. `_attack_resolve_combat` — resolve_battle, solo or coordinated, and the casualty distribution.
        14. `_attack_battle_record` — Coordination context, W6-1 participation counts, W6-2 battle name, W6-6 voices.
        15. `_attack_relationships_and_report` — Win/loss relationships, the observation re-pick, kept orders, destruction.
        16. `_attack_forced_retreat` — Broken armies retreat or break before the advance.
        17. `_attack_advance_and_capture` — The advance, the capture, the R1 pipeline and the result dict.
        18. `_attack_compose_result` — The battle diorama and the result's riders (muster, last stand, overwatch).
        19. `_attack_tutorial_and_casualty_lines` — The coordination tutorial, IQ-5 / CA8-1 / CO-6 casualty lines, the capture choice.
        20. `_attack_trust_and_exhaustion` — Reinforcement trust penalties, SR-7d doctrine, exhaustion, Berthier's advisory.
        """
        ctx = AttackContext(
            marshal=marshal,
            target=target,
            world=world,
            game_state=game_state,
            skip_reckless_popup=skip_reckless_popup,
            command=command,
        )
        for stage in (
                self._attack_open,
                self._attack_reckless_cavalry,
                self._attack_nearest_target,
                self._attack_resolve_target,
                self._attack_range_check,
                self._attack_engagement_and_crossing,
                self._attack_war_and_bombard_target,
                self._attack_routing_and_muster,
                self._attack_cover_flank_charge,
                self._attack_reinforce_and_coordinate,
                self._attack_overwatch_and_auto_bombard,
                self._attack_dead_defender,
                self._attack_resolve_combat,
                self._attack_battle_record,
                self._attack_relationships_and_report,
                self._attack_forced_retreat,
                self._attack_advance_and_capture,
                self._attack_compose_result,
                self._attack_tutorial_and_casualty_lines,
        ):
            result = stage(ctx)
            if result is not _NEXT_STAGE:
                return result
        return self._attack_trust_and_exhaustion(ctx)

    def _attack_open(self, ctx: AttackContext):
        """Stage 1 of `_execute_attack`: Square break, the war-purpose stager, counter-punch, drill and moved-artillery gates."""
        # UI6-X46: a marshal with no guns cannot bombard - the first refusal, free.
        _no_guns = no_guns_refusal(ctx.marshal, ctx.command)
        if _no_guns is not None:
            return _no_guns
        # Auto-break square formation (Session 67)
        self._executor._auto_break_square(ctx.marshal, "attack")
        # DDB-42: where this attack's alarm rows begin (the result names them).
        ctx._threat_rows_before = len(
            getattr(ctx.world, "threat_sources_this_turn", None) or [])

        # CA9-F6: set by the two PT-F1 pursuit-capture gates below, and
        # delivered on whichever result this call returns. Never None on a
        # path that staged the hard stop — that was the lockout.
        ctx.staged_war_purpose = None

        def _stage_war_purpose_for_attack(target_nation: str) -> Dict:
            """Stage WPS-A purpose selection instead of auto-declaring by attack."""
            # T0-C (CMDFEEL-9, GR-28): the bar the declaration would refuse
            # on is read first — one free refusal naming the turns left,
            # never a purpose card the answer cannot honour.
            _bar = war_purpose_bar(ctx.world, ctx.marshal.nation, target_nation)
            if _bar:
                return {
                    "success": False,
                    "message": (f"{ctx.marshal.name} cannot attack — "
                                f"{_bar[0].lower()}{_bar[1:]} Nothing spent."),
                    "war_purpose_barred": target_nation,
                    "variable_action_cost": 0,
                }
            popup = self._stage_war_purpose_selection(
                ctx.world, ctx.marshal.nation, target_nation)
            return {
                "success": True,
                "message": (
                    _war_purpose_prompt(ctx.world, target_nation) + " "
                    "Issue the attack again after the declaration is settled."
                ),
                "war_purpose_popup": popup,
                "diplomatic_dialogue": ctx.world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
            }
        ctx._stage_war_purpose_for_attack = _stage_war_purpose_for_attack

        # ════════════════════════════════════════════════════════════
        # COUNTER-PUNCH CHECK (Phase 2.8): Davout's free attack after defending
        # If Davout has counter_punch_available, this attack costs 0 actions
        # ════════════════════════════════════════════════════════════
        ctx.counter_punch_message = ""
        ctx.is_counter_punch = False
        if ctx.marshal.has_counter_punch():
            ctx.is_counter_punch = True
            ctx.marshal.counter_punch_available = False  # Consume the counter-punch
            ctx.marshal.counter_punch_turns = 0  # Clear the turns counter
            ctx.counter_punch_message = (
                f"Counter-punch: {ctx.marshal.name} strikes back after holding his ground. "
                f"This attack costs no actions.\n\n"
            )
            print(f"  [COUNTER-PUNCH] {ctx.marshal.name} uses counter-punch (free attack)")

        # ════════════════════════════════════════════════════════════
        # DRILL STATE CHECK: Handle drilling marshal trying to attack
        # ════════════════════════════════════════════════════════════
        ctx.drill_cancelled_message = ""
        if getattr(ctx.marshal, 'drilling', False):
            if getattr(ctx.marshal, 'drilling_locked', False):
                # Turn 2: Locked in drill, cannot attack
                return {
                    "success": False,
                    "message": f"{ctx.marshal.name} is locked in drill formation and cannot attack. Only RETREAT is allowed.",
                    "drilling_locked": True
                }
            else:
                # Turn 1: Can attack but drill is cancelled
                ctx.marshal.drilling = False
                ctx.marshal.drill_complete_turn = -1
                ctx.drill_cancelled_message = (f"Drill broken off: {ctx.marshal.name}'s men scattered "
                                               f"before the drill was done.\n\n")

        # ════════════════════════════════════════════════════════════
        # ARTILLERY MOVEMENT CHECK: Can't attack on the turn artillery moved
        # ════════════════════════════════════════════════════════════
        if getattr(ctx.marshal, 'artillery', False) and getattr(ctx.marshal, 'moved_this_turn', False):
            return {
                "success": False,
                "message": f"{ctx.marshal.name}'s artillery is still setting up after repositioning. "
                           f"Available to fire next turn."
            }
        return _NEXT_STAGE

    def _attack_reckless_cavalry(self, ctx: AttackContext):
        # the sweep's seam `charge_has_a_man` (module level) gates the charge road
        """Stage 2 of `_execute_attack`: Phase 3 recklessness: the glorious-charge popup or the AI auto-charge."""
        # ════════════════════════════════════════════════════════════
        # CAVALRY RECKLESSNESS CHECK (Phase 3)
        # At recklessness 3+, trigger popup for player choice
        # At recklessness 4+, auto-charge (handled in turn start, not here)
        # AI (non-player nation) auto-charges at 3+ without popup
        # Skip if called from restrain response (skip_reckless_popup=True)
        # ════════════════════════════════════════════════════════════
        # Row IC, Session 2 (IC-7): "attack <him>, held back" — the restraint
        # the player STARTS: the answer "restrain" to the question this attack
        # would ask, given beforehand. It stands only where that question
        # would be asked (`tactical_executor.restrain_refusal`); anywhere else
        # the flag changes nothing and the attack goes as an attack.
        if (not ctx.skip_reckless_popup and isinstance(ctx.command, dict)
                and ctx.command.get("held_back")):
            from backend.commands.tactical_executor import restrain_refusal
            _foe = ctx.target if isinstance(ctx.target, str) else getattr(ctx.target, "name", "")
            if not restrain_refusal(ctx.world, ctx.marshal, _foe)[0]:
                ctx.skip_reckless_popup = True
        if ctx.marshal.is_reckless_cavalry and not ctx.skip_reckless_popup:
            recklessness = getattr(ctx.marshal, 'recklessness', 0)
            is_player = ctx.marshal.nation == ctx.world.player_nation
            # WO-25 (slice 17): neither charge popup is ever mounted by an
            # attack the player did not order this instant. A HOLD sally
            # never asked (the strategic-sally arm below); a jealousy-
            # autonomous attack now takes the same road, so the glorious
            # charge fires at once with its provenance intact and
            # `pending_glorious_charge` — the only door into
            # `respond_to_glorious_charge` — is never armed by it.
            _no_charge_popup = bool(
                ctx.marshal.in_strategic_mode
                or (_attack_is_unordered(ctx.command)))

            # At recklessness 3, player gets popup choice
            # AI at 3+ auto-charges
            if recklessness >= 3:
                # Resolve target if empty (find nearest enemy) BEFORE proceeding
                # This ensures we have a valid target for the popup or auto-charge
                ctx.resolved_target = ctx.target
                if not ctx.resolved_target:
                    ctx.nearest = ctx.world.find_nearest_enemy(ctx.marshal.location)
                    if ctx.nearest:
                        ctx.enemy, dist = ctx.nearest
                        if dist <= ctx.marshal.movement_range:
                            ctx.resolved_target = ctx.enemy.name

                # ESP-EV-4: this block returns early (charge popup / auto-
                # charge), so it is a lethal seam of its own and must consult
                # the SAME guessed-target guard the main path uses — otherwise
                # a reckless cavalry marshal charges a target the player never
                # named. The guard decides delegation-vs-guess from the raw
                # words alone, so a target the engine picked just above (for an
                # order that named no foe) correctly stands it down.
                _charge_guess = guessed_target_refusal(
                    ctx.world, ctx.marshal, ctx.command, ctx.target,
                    resolved_target=ctx.resolved_target,
                    enemy_candidates=(
                        ctx.world.get_enemy_by_name_for_nation(
                            ctx.resolved_target, ctx.marshal.nation),
                    ),
                    auto_resolved=not ctx.target,
                ) if ctx.resolved_target else None
                if _charge_guess is not None:
                    return _charge_guess

                # Only trigger recklessness popup/auto-charge if we have a valid target
                # If no target in range, let normal attack flow handle it (move toward enemy)
                if ctx.resolved_target:
                    # ════════════════════════════════════════════════════════════
                    # TERRAIN CHARGE BLOCKING (Phase 6.1): mountains/forest/urban
                    # block cavalry charges. Check the DEFENDER's region terrain.
                    # If blocked, look for alternative chargeable enemies in range
                    # on allowed terrain. If alternatives exist, offer popup to
                    # redirect the charge. Otherwise show terrain-blocked message
                    # and fall through to normal attack.
                    # ════════════════════════════════════════════════════════════
                    charge_terrain_blocked = False
                    blocked_terrain_name = None
                    charge_target_marshal = None
                    for ctx.m in ctx.world.marshals.values():
                        if (ctx.m.name.lower() == ctx.resolved_target.lower()
                                and ctx.m.nation != ctx.marshal.nation
                                and ctx.world.is_at_war(ctx.marshal.nation, ctx.m.nation)):
                            charge_target_marshal = ctx.m
                            break
                    # UI6-X16: the player's blood-up charge rides only at a man
                    # IN SIGHT — the terrain arm below printed his province
                    # ("Mountains terrain at Carniola blocks the cavalry
                    # charge!") and the auto-charge his distance. A man out of
                    # sight takes the ordinary attack road, which answers him
                    # as the named road does (the pursuit, or no intelligence).
                    _sighted_only = is_player and not _no_charge_popup
                    if (_sighted_only and charge_target_marshal is not None
                            and unseen_target_refusal(ctx.world, charge_target_marshal,
                                                      ctx.marshal.name) is not None):
                        charge_target_marshal = None
                    if charge_target_marshal:
                        # DDB-X17: a charge onto soil we are at peace with is
                        # refused before either popup is mounted — "charge"
                        # and "restrain" would both be refused after it.
                        _peace_charge = charge_on_peace_soil(
                            self, ctx.marshal, charge_target_marshal, ctx.world)
                        if _peace_charge is not None:
                            return peace_soil_refusal(
                                ctx.marshal, charge_target_marshal, _peace_charge, ctx.world)
                        # Check terrain at DEFENDER's location (not attacker's)
                        charge_target_region = ctx.world.get_region(charge_target_marshal.location)
                        if charge_target_region and charge_target_region.terrain in CHARGE_BLOCKED_TERRAIN:
                            charge_terrain_blocked = True
                            blocked_terrain_name = charge_target_region.terrain.replace("_", " ").title()

                    if charge_terrain_blocked:
                        # ── Terrain blocks charge on this target. Check for ──
                        # ── alternative enemies in range on allowed terrain.  ──
                        # Sort by: nearest first, then weakest (reckless cavalry
                        # charges the closest easy prey on open ground).
                        chargeable_alternatives = []
                        for ctx.m in ctx.world.marshals.values():
                            if ctx.m.nation == ctx.marshal.nation or ctx.m.strength <= 0:
                                continue
                            if not ctx.world.is_at_war(ctx.marshal.nation, ctx.m.nation):
                                continue
                            if ctx.m.name == (charge_target_marshal.name if charge_target_marshal else ""):
                                continue  # Skip the blocked target
                            # DDB-X17: no alternative on peace soil is offered.
                            if charge_on_peace_soil(self, ctx.marshal, ctx.m, ctx.world) is not None:
                                continue
                            # UI6-X16: nor, to the player, a man out of sight
                            # (the line prints his province and distance).
                            if _sighted_only and unseen_target_refusal(
                                    ctx.world, ctx.m, ctx.marshal.name) is not None:
                                continue
                            dist = ctx.world.get_distance(ctx.marshal.location, ctx.m.location)
                            if dist <= ctx.marshal.movement_range:
                                alt_region = ctx.world.get_region(ctx.m.location)
                                if alt_region and alt_region.terrain not in CHARGE_BLOCKED_TERRAIN:
                                    alt_terrain = alt_region.terrain.replace("_", " ").title()
                                    chargeable_alternatives.append({
                                        "name": ctx.m.name,
                                        "location": ctx.m.location,
                                        "terrain": alt_terrain,
                                        "distance": dist,
                                        "strength": ctx.m.strength,
                                    })
                        # Nearest first, weakest as tiebreaker
                        chargeable_alternatives.sort(key=lambda a: (a["distance"], a["strength"]))

                        if (chargeable_alternatives and is_player and recklessness < 4
                                and not _no_charge_popup):
                            # Offer popup to redirect charge to an alternative target
                            alt_lines = []
                            for alt in chargeable_alternatives:
                                alt_lines.append(f"• CHARGE {alt['name'].upper()}: "
                                                f"at {alt['location']} ({alt['terrain']}, {alt['distance']} away)")
                            alt_text = "\n".join(alt_lines)

                            ctx.marshal.pending_glorious_charge = True
                            ctx.marshal.pending_charge_target = chargeable_alternatives[0]["name"]
                            # Review round: RESTRAIN promises a normal attack
                            # on the BLOCKED original, so remember him — the
                            # answer used to attack the alternative instead.
                            ctx.marshal.pending_charge_restrain_target = ctx.resolved_target

                            return {
                                "success": False,
                                "pending_glorious_charge": True,
                                "marshal": ctx.marshal.name,
                                "target": chargeable_alternatives[0]["name"],
                                "recklessness": recklessness,
                                "charge_redirected": True,
                                "blocked_target": ctx.resolved_target,
                                "blocked_terrain": blocked_terrain_name,
                                "message": (
                                    f"{ctx.marshal.name}'s blood is up (recklessness {recklessness}) "
                                    f"but {blocked_terrain_name} terrain at {charge_target_marshal.location} "
                                    f"blocks the cavalry charge!\n\n"
                                    f"Alternative targets on open ground:\n{alt_text}\n\n"
                                    f"• CHARGE: Redirect charge to {chargeable_alternatives[0]['name']}\n"
                                    f"• RESTRAIN: Normal attack on {ctx.resolved_target} (no charge bonus)"
                                ),
                                "options": ["charge", "restrain"]
                            }
                        else:
                            # No alternatives (or AI/4+) — tell player terrain blocks,
                            # fall through to normal attack below
                            print(f"  [CHARGE BLOCKED] {blocked_terrain_name} terrain blocks "
                                  f"{ctx.marshal.name}'s charge on {ctx.resolved_target} — normal attack")

                    elif charge_has_a_man(charge_target_marshal):
                        # Terrain allows charge and a hostile corps stands
                        # there — show popup or auto-charge. A resolved
                        # target that names no hostile marshal (an EMPTY
                        # enemy province) takes the ordinary road below: the
                        # charge went looking for "Maine" as a man and
                        # failed, seven times in one run (the October 27,
                        # 2026 sweep).
                        # Strategic execution (sally, etc.) auto-charges — no popup.
                        # Ney on HOLD sallies autonomously; he wouldn't stop mid-charge
                        # to ask permission. Result shows in strategic report.
                        if is_player and recklessness < 4 and not _no_charge_popup:  # Player at exactly 3 - popup
                            # Set pending state for popup
                            ctx.marshal.pending_glorious_charge = True
                            ctx.marshal.pending_charge_target = ctx.resolved_target
                            ctx.marshal.pending_charge_restrain_target = ctx.resolved_target

                            return {
                                "success": False,  # Not executed yet - waiting for response
                                "pending_glorious_charge": True,
                                "marshal": ctx.marshal.name,
                                "target": ctx.resolved_target,
                                "recklessness": recklessness,
                                "message": f"{ctx.marshal.name}'s blood is up! (recklessness {recklessness})\n\n"
                                          f"Choose:\n"
                                          f"• CHARGE: Execute Glorious Charge (2x damage dealt AND taken, resets recklessness)\n"
                                          f"• RESTRAIN: Normal attack (marshal may object next time)",
                                "options": ["charge", "restrain"]
                            }
                        else:
                            # AI at 3+ or Player at 4+ - auto-charge
                            # WO-25: the command rides along so the charge's
                            # own staging site can read the autonomous flag.
                            return self._execute_glorious_charge(
                                ctx.marshal, ctx.resolved_target, ctx.world, ctx.game_state,
                                command=ctx.command)
        return _NEXT_STAGE

    def _attack_nearest_target(self, ctx: AttackContext):
        """Stage 3 of `_execute_attack`: PT-H3 / ESP-EV-4: a target left open (or a named nation) resolved to the nearest foe."""
        # ESP-EV-4 fix (July 12, 2026): remember when the ENGINE chose the
        # target because the player left it open (bare "Ney, attack"). The
        # guessed-target guard below must never fire on a delegated target —
        # only on a SPECIFIC name the player typed that resolution overrode.
        ctx._target_auto_resolved = False

        # PT-H3: the nation the player NAMED. `parser.py` drops a demonym
        # target to None by design (the "Austrians" -> Asturias fix) and
        # nothing ever re-applied the nation, so `Murat, attack the
        # Austrians` sent him at Shrapnel — BRITISH — one turn after
        # signing an armistice with Austria, and never said so.
        # `find_nearest_enemy` has no nation parameter on either side.
        ctx._nation_hint = str((ctx.command or {}).get("target_nation_hint", "") or "")

        # UI6-X61: a title or name two commanders share ("Archduke") acts on its
        # UNIQUE bearer in sight - the reply names him, nothing is revealed of the
        # bearers out of sight. None in sight, or several, opens the free ask
        # (`guessed_target_refusal`); never a non-bearer.
        if not ctx.target and ctx.marshal.nation == ctx.world.player_nation:
            _shared = shared_name_word_in(
                (ctx.command or {}).get("_raw_input") or "", ctx.world, ctx.marshal)
            _bearer = unique_bearer_in_sight(ctx.world, ctx.marshal, _shared) if _shared else None
            if _bearer is not None:
                ctx.target = _bearer.name
        # Handle None target - find nearest enemy for this marshal
        if not ctx.target:
            # Find the nearest enemy to this specific marshal
            # FOG-AWARE (Session 37): Player marshals only auto-target visible enemies
            if ctx.marshal.nation == ctx.world.player_nation and hasattr(ctx.world, 'get_region_intel'):
                from backend.models.intel import FULL as _FULL, PARTIAL as _PARTIAL

                def _visible_and_named(enemy) -> bool:
                    if ctx.world.get_region_intel(enemy.location).visibility \
                            not in (_FULL, _PARTIAL):
                        return False
                    if ctx._nation_hint and enemy.nation != ctx._nation_hint:
                        return False
                    return True

                ctx.result = ctx.world.find_nearest_enemy(
                    ctx.marshal.location, filter_fn=_visible_and_named)
                if ctx.result is None and ctx._nation_hint:
                    # He named a court with nobody in reach. Say THAT,
                    # rather than silently attacking somebody else.
                    from backend.display_names import display_nation, nation_adjective

                    # SF7-X8 (Score Finish Step 7 slice 5a): "No Prussia force"
                    # — the court as an adjective, like its NPC-26 sibling.
                    _court = (nation_adjective(ctx._nation_hint)
                              if A_NAMED_NATION_IS_ANSWERED
                              else display_nation(ctx._nation_hint))
                    return {
                        "success": False,
                        "message": (
                            f"No {_court} force is "
                            f"within {ctx.marshal.name}'s reach, Sire."),
                        "suggestion": (
                            "Name the marshal you mean, or move him closer "
                            "first."),
                    }
            else:
                # C2 fix: Use nation-aware lookup for AI marshals to prevent same-nation targeting
                ctx.result = ctx.world._find_nearest_enemy_for_nation(ctx.marshal.location, ctx.marshal.nation)

            if ctx.result:
                nearest_enemy, ctx.distance = ctx.result
                # Check if in range (distance already returned by find_nearest_enemy)
                if ctx.distance <= ctx.marshal.movement_range:
                    # Auto-target the nearest enemy
                    ctx.target = nearest_enemy.name
                    ctx._target_auto_resolved = True
                else:
                    # Out of range — literal marshals ask for clarification instead of guessing
                    if getattr(ctx.marshal, 'personality', '') == 'literal':
                        # R5: Fog-filtered for player, omniscient for AI
                        if ctx.marshal.nation == ctx.world.player_nation:
                            enemies = [e for e in ctx.world.get_visible_enemies(ctx.marshal.nation) if e.strength > 0]
                        else:
                            enemies = [e for e in ctx.world.get_enemies_of_nation(ctx.marshal.nation) if e.strength > 0]
                        # CR-2: options carry the full reissue command so the
                        # popup and typed answers resolve identically.
                        # Adversarial-review fix: sort by distance so the
                        # FIRST option is the nearest enemy the question
                        # names — dict-insertion order let a typed "yes"
                        # pursue a different enemy than the one asked about.
                        from backend.commands.clarification import strategic_reissue_command

                        enemies.sort(
                            key=lambda e: ctx.world.get_distance(ctx.marshal.location, e.location))
                        options = []
                        for e in enemies[:3]:
                            e_dist = ctx.world.get_distance(ctx.marshal.location, e.location)
                            options.append({
                                "label": f"Pursue {e.name} ({e.location}, {e_dist} away)",
                                "value": "specify",
                                "target": e.name,
                                "command": strategic_reissue_command(
                                    ctx.marshal.name, "PURSUE", e.name),
                            })
                        # Note: popup adds its own "Cancel Order" button — don't duplicate
                        return {
                            "success": True,
                            "free_action": True,
                            "state": "awaiting_clarification",
                            "type": "clarification",
                            "strategic_type": "PURSUE",
                            "marshal": ctx.marshal.name,
                            "message": f"{nearest_enemy.name} is {plural(ctx.distance, 'region')} away, Sire. Shall I pursue?",
                            "interpreted_target": nearest_enemy.name,
                            "interpretation_reason": "nearest",
                            "alternatives": [e.name for e in enemies if e.name != nearest_enemy.name][:2],
                            "options": options,
                            "action_summary": ctx.world.get_action_summary(),
                            "game_state": ctx.world.get_filtered_game_state_summary()
                        }

                    # DDB-X24 (Pre-Deploy S13b part 3, found by DDB-R1's
                    # sweep): the player's typed bare attack with nobody in
                    # reach marched a step at once — R1's class. It asks
                    # first, in R1's words, when the pursuit could be paid;
                    # otherwise (and for every other road) the step below.
                    if ctx.marshal.nation == ctx.world.player_nation:
                        _cost = ctx.marshal.strategic_order_ap(
                            auto_upgrade=False, order_type="PURSUE")
                        if ctx.world.actions_remaining >= _cost:
                            from types import SimpleNamespace
                            _ask = pursuit_ask(SimpleNamespace(
                                command=ctx.command, world=ctx.world,
                                marshal=ctx.marshal, enemy_by_name=nearest_enemy), _cost)
                            if _ask is not None:
                                return _ask
                    # Non-literal marshals: move toward the enemy
                    ctx.current_region = ctx.world.get_region(ctx.marshal.location)
                    best_next = None
                    best_distance = ctx.distance  # Current distance

                    for adjacent_name in ctx.current_region.adjacent_regions:
                        adj_distance = ctx.world.get_distance(adjacent_name, nearest_enemy.location)
                        if adj_distance < best_distance:
                            best_distance = adj_distance
                            best_next = adjacent_name

                    if best_next:
                        # [4A-1] Break square formation before auto-move
                        self._executor._auto_break_square(ctx.marshal, "attack")

                        # [4A-1] Diplomatic territory check
                        from backend.game_logic.diplomacy import can_enter_territory
                        best_region = ctx.world.get_region(best_next)
                        if best_region and best_region.controller and best_region.controller != ctx.marshal.nation:
                            if not can_enter_territory(
                                    ctx.world, ctx.marshal.nation,
                                    best_region.controller,
                                    mover_location=ctx.marshal.location):
                                return {
                                    "success": False,
                                    "message": f"{ctx.marshal.name} cannot enter {best_next} — diplomatic restrictions."
                                }
                        # DEF-5 naval §4.1: the approach may not walk a covered strait
                        if getattr(ctx.world, "fleets", None):
                            from backend.game_logic.naval import crossing_check
                            ctx._cross = crossing_check(
                                ctx.world, ctx.marshal.nation, ctx.marshal.location,
                                best_next,
                                mover_strength=int(ctx.marshal.strength))
                            if not ctx._cross["allowed"]:
                                return {
                                    "success": False,
                                    "message": ctx._cross["message"],
                                    "blocked_naval": ctx._cross["coverer"],
                                }

                        ctx.old_location = ctx.marshal.location
                        ctx.marshal.move_to(best_next)

                        # [4A-1] Artillery: mark as moved (blocks attacking this turn)
                        if getattr(ctx.marshal, 'artillery', False):
                            ctx.marshal.moved_this_turn = True

                        # [4A-1] Reset idle tracking
                        ctx.marshal.idle_turns = 0
                        ctx.marshal.acted_this_turn = True

                        # [4A-1] Refresh fog of war
                        if ctx.marshal.nation == ctx.world.player_nation:
                            ctx.world.calculate_visibility()

                        # [4A-1] Movement attrition
                        ctx.attrition_info = self._executor._calculate_movement_attrition(ctx.marshal, best_next, ctx.world)
                        attrition_msg = f" ({ctx.attrition_info['total_losses']:,} lost to march)" if ctx.attrition_info["total_losses"] > 0 else ""
                        # S14E-X150 (XR3a's sweep): the step onto allied soil says the pay it now draws.
                        from backend.commands.movement_executor import campaign_pay_clause, front_clause
                        attrition_msg += campaign_pay_clause(ctx.world, ctx.marshal, best_next, ctx.old_location)
                        # S14G-X29: ... and the front the step is.
                        attrition_msg += front_clause(ctx.world, ctx.marshal, best_next)

                        return {
                            "success": True,
                            "message": f"{ctx.marshal.name} advances from {ctx.old_location} to {best_next}, moving toward {nearest_enemy.name} at {nearest_enemy.location}! (Now {best_distance} region{'s' if best_distance != 1 else ''} away){attrition_msg}"
                        }
                    else:
                        return {
                            "success": False,
                            "message": f"{ctx.marshal.name} cannot get closer to any enemy from {ctx.marshal.location}."
                        }
            else:
                return {
                    "success": False,
                    "message": "No enemies found to attack!"
                }
        return _NEXT_STAGE

    def _attack_resolve_target(self, ctx: AttackContext):
        """Stage 4 of `_execute_attack`: Fuzzy-match the named target; EC-9 coalition guard; ESP-EV-4 guessed-target guard."""
        # ============================================================
        # FUZZY MATCHING: Resolve target name first
        # ============================================================

        # Try fuzzy matching for enemy marshal name first
        # Pass attacker's nation for nation-aware enemy lookup (required for enemy AI)
        ctx.enemy_by_name, enemy_error = self._executor._fuzzy_match_enemy(ctx.target, ctx.world, ctx.marshal.nation)
        ctx.resolved_target = ctx.target

        if not ctx.enemy_by_name:
            # PT-4 FIX: If fuzzy match returned a diplomatic block (armistice/etc),
            # return it immediately instead of falling through to "Unknown target"
            if enemy_error and enemy_error.get("diplomatic_block"):
                return enemy_error
            # FA slice 7 (NPC-7's worst case): a PRISONER whose name is also a
            # province — `attack Brunswick` with Brunswick in Austrian hands —
            # must not fall through to a march on the province. WO-13's
            # documented order stands: target -> marshal first.
            if enemy_error and enemy_error.get("prisoner"):
                return enemy_error

            # 4D-4: Check if target is a friendly marshal name
            friendly_match = None
            target_lower = ctx.target.lower()
            for ctx.m in ctx.world.marshals.values():
                if ctx.m.nation == ctx.marshal.nation and ctx.m.name.lower() == target_lower:
                    friendly_match = ctx.m
                    break
            # SF-LB-2 (SCORE_FINISH_SPEC §6.4, October 3, 2026): a PROVINCE
            # outranks a friendly namesake. Measured on the shipped board:
            # Prussia's own marshal is named Brunswick and so is Hanover's
            # province beside Berlin, so the undefended-capture rung's
            # `attack Brunswick` was refused here as an attack on a friend
            # — twelve turns of "No valid actions remaining" after the war
            # the council declared, and the Prussian army never left Berlin.
            # No order to attack one's own man is ever meant; where the
            # name is also a province on the map, the province is the only
            # reading. WO-13's order (target -> ENEMY marshal first) is
            # untouched — this arm runs only after no enemy answered.
            namesake_region = None
            if A_PROVINCE_OUTRANKS_A_FRIENDLY_NAMESAKE and friendly_match:
                for region_name in ctx.world.regions:
                    if region_name.lower() == target_lower:
                        namesake_region = region_name
                        break
            if friendly_match and namesake_region is None:
                return {
                    "success": False,
                    "message": f"Cannot attack friendly marshal {friendly_match.name}!"
                }

            # Not an enemy - try fuzzy matching for region names
            target_region_fuzzy, region_error = self._executor._fuzzy_match_region(ctx.target, ctx.world)

            # If region has a suggestion, ask for confirmation — unless the
            # ENEMY seam refused an implausible marshal correction, in which
            # case the player was speaking the marshal register and must be
            # answered there. WO-13: `Ney, attack Kutz` used to auto-correct
            # to Kutuzov; gated, and without this clause, it answered
            # "Region 'Kutz' not found. Did you mean 'Frankfurt'?" — a guess
            # in the wrong register, which is CA8-28's rule one seam over.
            if (region_error and "Did you mean" in region_error.get("message", "")
                    and not (enemy_error or {}).get(
                        "refused_marshal_correction")):
                return region_error

            # IGR-A3: "Ney, attack Austria" names a COUNTRY. Say so and list
            # its provinces rather than falling through to the bare
            # "Unknown target: Austria" — and never let the old fuzzy pass
            # stage a muster in Asturias.
            if region_error and region_error.get("nation_named"):
                return region_error

            if target_region_fuzzy:
                ctx.resolved_target = target_region_fuzzy.name
            elif enemy_error and (
                    "Did you mean" in enemy_error.get("message", "")
                    or enemy_error.get("refused_marshal_correction")):
                # Enemy suggestion, or a WO-13 refusal that named the real
                # (visible) enemies instead of guessing.
                return enemy_error

        # ============================================================
        # EC-9: COALITION MEMBER ATTACK PREVENTION (COALITION_SPEC §11.9)
        # During coalition war, members cannot attack each other.
        # ============================================================
        if ctx.enemy_by_name:
            from backend.game_logic.coalition import is_coalition_member, is_coalition_active
            if is_coalition_active(ctx.world) and \
               is_coalition_member(ctx.marshal.nation, ctx.world) and \
               is_coalition_member(ctx.enemy_by_name.nation, ctx.world):
                return {
                    "success": False,
                    "message": f"Cannot attack {ctx.enemy_by_name.name} — {ctx.enemy_by_name.nation} is a coalition ally."
                }

        # ════════════════════════════════════════════════════════════
        # ESP-EV-4 guessed-target guard — see guessed_target_refusal().
        #
        # Runs HERE, immediately after resolution and BEFORE the range check,
        # because the range check returns early with a strategic PURSUE. Until
        # July 18, 2026 the guard sat after that block, so a guessed target
        # that happened to be out of range marched off unguarded. Placed before
        # auto-war-declaration too, so a guess can never drag France into a war.
        # ════════════════════════════════════════════════════════════
        _guess_refusal = guessed_target_refusal(
            ctx.world, ctx.marshal, ctx.command, ctx.target,
            resolved_target=ctx.resolved_target,
            enemy_candidates=(
                ctx.enemy_by_name,
                ctx.world.get_enemy_by_name_for_nation(ctx.target, ctx.marshal.nation),
                ctx.world.get_enemy_at_location_for_nation(ctx.resolved_target,
                                                       ctx.marshal.nation),
            ),
            auto_resolved=ctx._target_auto_resolved,
        )
        if _guess_refusal is not None:
            return _guess_refusal
        return _NEXT_STAGE

    def _attack_range_check(self, ctx: AttackContext):
        """Stage 5 of `_execute_attack`: The target's location and the attack-range check."""
        # ============================================================
        # RANGE CHECK: Verify target is within marshal's attack range
        # ============================================================

        # First, determine target location
        ctx.target_location = None

        # Check if target is an enemy marshal name
        if ctx.enemy_by_name:
            ctx.target_location = ctx.enemy_by_name.location
        else:
            # Use resolved target name for region lookup
            ctx.target_region = ctx.world.get_region(ctx.resolved_target)
            if ctx.target_region:
                ctx.target_location = ctx.resolved_target
                # NPC-26 (Score Finish Step 7 slice 5a): "Murat, ride down
                # the Austrians at Swabia" with no Austrian at Swabia was
                # answered "cannot attack Bavaria — they are our ally" (Swabia
                # is Bavaria's soil) and the word Austria never appeared. A
                # named court and a province are answered about THAT court:
                # no force of it in sight there is a free refusal that says
                # so, whose soil the province is, and where the nearest of
                # them stands in sight. Fog-honest ("in sight"); the
                # player's orders only (the AI names no courts in words).
                ctx._refusal = _named_nation_not_at_province(
                    ctx.world, ctx.marshal, ctx._nation_hint, ctx.resolved_target, ctx.target_region)
                if ctx._refusal is not None:
                    return ctx._refusal

        # If we found a valid target location, check range
        if ctx.target_location:
            ctx.distance = ctx.world.get_distance(ctx.marshal.location, ctx.target_location)

            if ctx.distance > ctx.marshal.movement_range:
                # ARTILLERY: Block PURSUE auto-promotion — artillery can't chase
                if getattr(ctx.marshal, 'artillery', False):
                    # UI6-X16: to the player, a man OUT of sight is no range
                    # verdict ("Target out of range … adjacent regions" said
                    # where he is not) — answered by name, free.
                    if (ctx.enemy_by_name is not None
                            and ctx.marshal.nation == ctx.world.player_nation
                            and not _attack_is_unordered(ctx.command)
                            and not (ctx.command or {}).get("_strategic_execution")):
                        _unseen = unseen_target_refusal(
                            ctx.world, ctx.enemy_by_name, ctx.marshal.name, "open fire")
                        if _unseen is not None:
                            return _unseen
                    return {
                        "success": False,
                        "message": f"Target out of range. {ctx.marshal.name}'s artillery can only engage adjacent regions."
                    }

                # OUT OF RANGE — auto-upgrade to strategic PURSUE if targeting enemy marshal
                is_player_nation = ctx.marshal.nation == ctx.world.player_nation
                # FA slice 3 review round (R1-F3): NEVER under
                # `_strategic_execution`. The answer to a stale contact
                # reached this arm, minted a PURSUE, marched a province at
                # 0 AP, logged the order and then deleted it as "Assault
                # failed". An order-driven attack that finds its man out of
                # reach is a refusal, in the refusal's own shape.
                if (ctx.enemy_by_name and (ctx.command or {}).get("_strategic_execution")):
                    return {
                        "success": False,
                        "out_of_reach": True,
                        "message": (f"{ctx.enemy_by_name.name} is no longer within "
                                    f"reach of {ctx.marshal.name}."),
                    }
                if ctx.enemy_by_name and is_player_nation:
                    # Pre-check: strategic commands cost 2 AP (1 for the
                    # literal / the sovereign). NP-V: single source on the
                    # marshal (GR1).
                    #
                    # Aug 30, 2026 review: the pre-check priced this as an
                    # AUTO-UPGRADE (1 AP for anyone) while the dict below
                    # declares `auto_upgrade: False`, so the CHARGE priced it
                    # at 2 — and the stale comment here asserted the opposite
                    # of what the code did. At exactly 1 AP the pre-check
                    # passed, `_execute_strategic_command` created the PURSUE
                    # order and marched the marshal, and only then did the
                    # action-economy "safety net" (executor.py, whose own
                    # comment says it "should be caught by pre-checks above")
                    # answer "Not enough actions! Need 2, have 1" with
                    # success:False. The player saw a refusal and a moved army.
                    #
                    # One local now feeds BOTH the price and the flag, so the
                    # gate and the charge cannot disagree again.
                    priced_as_auto_upgrade = False
                    strategic_cost = ctx.marshal.strategic_order_ap(
                        auto_upgrade=priced_as_auto_upgrade,
                        order_type="PURSUE")
                    if ctx.world.actions_remaining < strategic_cost:
                        return {
                            "success": False,
                            "message": f"Not enough actions for a strategic pursuit! Need {strategic_cost}, have {ctx.world.actions_remaining}.",
                            "actions_remaining": int(ctx.world.actions_remaining),
                            "action_summary": ctx.world.get_action_summary()
                        }
                    # DDB-R1: a typed attack out of reach asks first.
                    _ask = pursuit_ask(ctx, strategic_cost)
                    if _ask is not None:
                        return _ask
                    print(f"[ATTACK->PURSUE] {ctx.marshal.name}: {ctx.target} out of range (distance {ctx.distance}), auto-upgrading to PURSUE")
                    pursue_parsed = {
                        "success": True,
                        "command": {
                            "marshal": ctx.marshal.name,
                            "action": "attack",
                            "target": ctx.enemy_by_name.name,
                            "target_type": "marshal",
                        },
                        "is_strategic": True,
                        "strategic_type": "PURSUE",
                        # S14E-X131: the pursuit ask (DDB-R1, above) was this
                        # road's one question; the road stage's detour ask
                        # (`march_detour_ask`) never asks a second.
                        "_attack_upgrade": True,
                        "attack_on_arrival": True,  # Player said "attack", not "pursue"
                        # Same cost as an explicit strategic command — and the
                        # pre-check above is priced off this very local, so the
                        # gate and the charge move together.
                        "auto_upgrade": priced_as_auto_upgrade,
                        # NPC-11: the player's own words, where the command
                        # carries them; the synthetic line only as a fallback.
                        "raw_input": ((str((ctx.command or {}).get("_raw_input") or "").strip()
                                       if THE_LITERAL_QUOTES_THE_TYPED_ORDER else "")
                                      or f"{ctx.marshal.name} attack {ctx.target}"),
                        "strategic_score": 60,
                        "ambiguity": 15,
                    }
                    return self._executor._execute_strategic_command(pursue_parsed, pursue_parsed["command"], ctx.game_state)

                # Non-enemy or AI marshal — provide helpful error
                # Find closer targets within range
                # R5: Fog-filtered for player, omniscient for AI
                nearby_targets = []
                if ctx.marshal.nation == ctx.world.player_nation:
                    candidate_enemies = ctx.world.get_visible_enemies(ctx.marshal.nation)
                else:
                    candidate_enemies = ctx.world.get_enemies_of_nation(ctx.marshal.nation)
                for ctx.enemy in candidate_enemies:
                    if ctx.enemy.strength > 0:
                        enemy_distance = ctx.world.get_distance(ctx.marshal.location, ctx.enemy.location)
                        if enemy_distance <= ctx.marshal.movement_range:
                            nearby_targets.append(f"{ctx.enemy.name} at {ctx.enemy.location} ({enemy_distance} region{'s' if enemy_distance != 1 else ''} away)")

                # WIN-3: name the PLACE, not just a bare distance. The old
                # line ("cannot reach Mack from Swabia! Range: 1, Distance:
                # 8") gave the player nothing to act on — and, because a
                # name that is not a live enemy falls through to region
                # fuzzy-matching, the distance was sometimes measured to a
                # province the player never named. Saying where the game
                # actually looked makes that misresolution visible instead
                # of silent (the NPC-7 family). Fog-safe: this branch is
                # only reached for a region target or a non-player marshal.
                where = (f" ({ctx.target_location})"
                         if str(ctx.target_location) != str(ctx.target) else "")
                error_msg = (f"{ctx.marshal.name} cannot reach {ctx.target}{where} "
                             f"from {ctx.marshal.location}! ")
                error_msg += f"Range: {ctx.marshal.movement_range}, Distance: {ctx.distance}"

                suggestion = None
                if nearby_targets:
                    suggestion = f"Targets in range: {', '.join(nearby_targets)}"
                else:
                    suggestion = f"No enemies within range. Try 'move to {ctx.target_location}' to get closer first"

                return {
                    "success": False,
                    "message": error_msg,
                    "suggestion": suggestion
                }
        return _NEXT_STAGE

    def _chase_a_man_last_seen(self, ctx: AttackContext):
        """WS-R10 (row FR, Session FR-2 — the weak-spot readers' find 10): the
        player's typed attack on a man OUT of sight whose true ground is a
        third court's peace soil. WS-2 answered "No intelligence on his
        position" — false for a player who holds a sighting, which the one
        sighting rule (RR6-X3) treats as where he is, while "pursue" accepted
        his chase from there; and the answer was decided on his true ground.
        With a sighting on the record it is now RR6-X3's own answer to an
        attack on a man out of sight: the chase, asked first at its price
        (`pursuit_ask`, the yes is the pursuit "pursue" gives) — what the
        read-back always read. With no sighting (or a pursuit that cannot be
        asked) None: WS-2's words stand."""
        enemy = ctx.enemy_marshal
        if (enemy is None or ctx.enemy_by_name is None
                or ctx.marshal.nation != getattr(ctx.world, "player_nation", None)):
            return None
        from backend.game_logic.intel_surfaces import in_sight, last_seen_phrase
        if in_sight(ctx.world, ctx.marshal.nation, enemy):
            return None
        if not last_seen_phrase(ctx.world, ctx.marshal.nation, enemy.name):
            return None
        cost = ctx.marshal.strategic_order_ap(auto_upgrade=False, order_type="PURSUE")
        if ctx.world.actions_remaining < cost:
            return None
        return pursuit_ask(ctx, cost)

    @staticmethod
    def _found_by_province(ctx: AttackContext) -> bool:
        """UI6-X28's rule on the attack road (row FR, Session FR-2's review):
        the player typed a PROVINCE and the lookup found the man standing in it
        (`get_enemy_at_location_for_nation`), not a man he named. A province
        answers alike whether or not a commander out of sight stands in it, so
        no free refusal may turn on such a man or name him — else typing
        provinces finds which hold a man unseen, and who."""
        enemy = ctx.enemy_marshal
        if enemy is None or ctx.enemy_by_name is not None:
            return False
        if enemy.name.lower() == str(ctx.target or "").lower():
            return False
        return ctx.world.get_region(ctx.resolved_target) is not None

    def _peace_soil_as_an_empty_province(self, ctx: AttackContext):
        """The peace-soil half of `_found_by_province` (FR-2's review; the
        sibling of WS-R1's crossing gate): a province typed on a third court's
        soil, at peace with us, where a man OUT of sight stands. The empty
        province asks the declaration on that court (the War Purpose card) or
        refuses a friend; the held one now answers the same, never "<he> is
        out of sight". None when the man is in sight, named, or not ours to
        answer for."""
        if (not self._found_by_province(ctx)
                or ctx.marshal.nation != getattr(ctx.world, "player_nation", None)
                or _whither(ctx.world, ctx.enemy_marshal, "x")):
            return None
        region = ctx.world.get_region(ctx.resolved_target)
        owner = getattr(region, "controller", None)
        if (not owner or owner == ctx.marshal.nation
                or ctx.world.is_at_war(ctx.marshal.nation, owner)):
            return None
        refusal = friendly_fire_refusal(ctx.world, ctx.marshal, owner)
        if refusal is not None:
            return refusal
        return ctx._stage_war_purpose_for_attack(owner)

    def _attack_engagement_and_crossing(self, ctx: AttackContext):
        """Stage 6 of `_execute_attack`: Engagement lock, the DEF-5 crossing gate (attack arm), NV-9 guns over a strait."""
        # ============================================================
        # NORMAL ATTACK LOGIC (Range check passed)
        # ============================================================

        # ════════════════════════════════════════════════════════════
        # ENGAGEMENT CHECK: Cannot attack elsewhere if enemy in your region
        # Same rule as movement - must deal with engaged enemies first
        # ════════════════════════════════════════════════════════════
        marshals_here = ctx.world.get_marshals_in_region(ctx.marshal.location)
        enemies_here = [m for m in marshals_here if m.nation != ctx.marshal.nation and m.strength > 0 and ctx.world.is_at_war(ctx.marshal.nation, m.nation)]

        if enemies_here:
            # Check if target is in a DIFFERENT region
            # (Attacking enemy in same region is allowed - that's fighting them!)
            target_in_same_region = False
            for ctx.enemy in enemies_here:
                if ctx.enemy.name.lower() == ctx.target.lower() or ctx.enemy.location == ctx.resolved_target:
                    target_in_same_region = True
                    break

            if not target_in_same_region:
                # S5-2: humanize marshal keys for the player-facing copy so a
                # camelCase name ("ArchdukeCharles") never leaks into prose.
                # LV-2 (row EP F2): the humaniser is the MODULE-level import
                # now. A function-local import here made the name local to
                # the whole of `_execute_attack`, so the covering-retreat
                # lines above it raised UnboundLocalError on every AI attack
                # against a corps that had just retreated — measured as a
                # moved BASELINE_SERIES with every F5 lever down (the NPC-12
                # shadow, one seam over). Never re-add a local import of it
                # inside this function.
                enemy_names = [e.name for e in enemies_here]
                enemy_display = [humanize_entity_name(n) for n in enemy_names]
                from backend.commands.movement_executor import attack_preview_hint_for
                # S14E-X178: the hint follows a sentence that ends "first." and
                # drops its own "first" (one word, once).
                _lead = f"Attack {humanize_entity_name(enemies_here[0].name)} in {ctx.marshal.location} first. "
                return {
                    "success": False,
                    "message": f"Cannot attack elsewhere while engaged with enemy forces! {', '.join(enemy_display)} must be dealt with first.",
                    "engaged_with": enemy_names,
                    # S14E-X144: the quoted attack is taught with its free preview.
                    "suggestion": (_lead + attack_preview_hint_for(
                        ctx.marshal.name, humanize_entity_name(enemies_here[0].name), after=_lead))
                }

        # Find enemy marshal - either by name or at target location
        # Use nation-aware lookups (required for enemy AI to attack player marshals)
        ctx.enemy_marshal = None

        # Check if target is an enemy marshal name (use original target for enemy names)
        ctx.enemy_marshal = ctx.world.get_enemy_by_name_for_nation(ctx.target, ctx.marshal.nation)
        if not ctx.enemy_marshal and ctx.enemy_by_name and ctx.enemy_by_name.nation != ctx.marshal.nation:
            ctx.enemy_marshal = ctx.enemy_by_name

        if not ctx.enemy_marshal:
            # Check if target is a region with enemies (use resolved_target for regions)
            ctx.enemy_marshal = ctx.world.get_enemy_at_location_for_nation(ctx.resolved_target, ctx.marshal.nation)

        # ════════════════════════════════════════════════════════════
        # THE CROSSING GATE — attack arm (DEF-5 naval §4.1). An assault
        # whose battle stands ACROSS a covered sea link is an amphibious
        # attack the hostile fleet interdicts: "a blockade that stops
        # MOVE but not ATTACK is not a blockade." Same predicate as the
        # movement seam, both sides (GR5); one truthiness read dormant.
        # ════════════════════════════════════════════════════════════
        if getattr(ctx.world, "fleets", None):
            _battle_region_name = None
            if ctx.enemy_marshal and ctx.enemy_marshal.location != ctx.marshal.location:
                _battle_region_name = ctx.enemy_marshal.location
            elif not ctx.enemy_marshal and ctx.resolved_target != ctx.marshal.location:
                _battle_region_name = ctx.resolved_target
            if _battle_region_name:
                # NV-9: the REACH gate, not the direct pair. A cavalry
                # strike at range 2 may put the water on its MIDDLE leg —
                # measured on master, Murat charged Paris→(Normandy)→
                # London and ended the turn standing in London.
                from backend.game_logic.naval import crossing_check_reach
                # WO slice 6 review [F1]: this is the seam an ordinary
                # `attack` hits, and it was one of four left unthreaded —
                # so the refusal kept advertising an expedition that could
                # not lift the corps standing right there.
                ctx._cross = crossing_check_reach(ctx.world, ctx.marshal.nation,
                                              ctx.marshal.location,
                                              _battle_region_name,
                                              int(ctx.marshal.strength))
                if not ctx._cross["allowed"]:
                    # WS-R1 (row FR, Session FR-2): the refusal names the province
                    # of the man it bars the road to — the player's own ordered
                    # attack on a man OUT of sight is answered as every other
                    # verdict about his place (`unseen_target_refusal`); a man
                    # in sight, an unordered attack and the AI keep the words;
                    # a man found by a typed PROVINCE keeps them too (the
                    # province answers alike, held or empty — FR-2's review).
                    if (ctx.enemy_marshal is not None
                            and not self._found_by_province(ctx)
                            and ctx.marshal.nation == getattr(ctx.world, "player_nation", None)
                            and not _attack_is_unordered(ctx.command)
                            and not (ctx.command or {}).get("_strategic_execution")
                            and not (ctx.command or {}).get("_autonomous_execution")):
                        _unseen = unseen_target_refusal(ctx.world, ctx.enemy_marshal,
                                                        ctx.marshal.name, "attack")
                        if _unseen is not None:
                            return _unseen
                    return {
                        "success": False,
                        "message": ctx._cross["message"],
                        "blocked_naval": ctx._cross["coverer"],
                        "naval_ratio": ctx._cross["ratio"],
                    }

        # ════════════════════════════════════════════════════════════
        # NV-9: GUNS DO NOT CARRY ACROSS A STRAIT — checked HERE, above
        # the declaration, not only at the bombardment seam far below.
        # The crossing gate is deliberately sited before the declaration
        # ("the water is the first reality"), and at PEACE nothing covers
        # a strait, so a peacetime bombardment order sailed through the
        # gate, bought a war at the war-purpose card, and only THEN met
        # the physical refusal. A player must never pay for a war to be
        # told the order was impossible all along.
        # ════════════════════════════════════════════════════════════
        if (getattr(ctx.marshal, "artillery", False) and ctx.enemy_marshal
                and ctx.marshal.location != ctx.enemy_marshal.location):
            from backend.game_logic.naval import is_sea_link
            if is_sea_link(ctx.world, ctx.marshal.location, ctx.enemy_marshal.location):
                return {
                    "success": False,
                    "message": (
                        f"{ctx.marshal.name}'s guns cannot reach "
                        f"{ctx.enemy_marshal.location} — no battery carries "
                        f"across open water, Sire. The sea is the fleet's "
                        f"business."),
                }
        return _NEXT_STAGE

    def _attack_war_and_bombard_target(self, ctx: AttackContext):
        """Stage 7 of `_execute_attack`: Auto war declaration; region-name bombardment targeting, garrisons and raids."""
        # ════════════════════════════════════════════════════════════
        # AUTO WAR DECLARATION (Phase 8 Session 2)
        # If attacking a nation we're not at WAR with, auto-declare war
        # before proceeding. Costs 1 DP, applies relation penalties.
        # ════════════════════════════════════════════════════════════
        if ctx.enemy_marshal and not ctx.world.is_at_war(ctx.marshal.nation, ctx.enemy_marshal.nation):
            # Never turn an attack into a war declaration against our own ally
            # or vassal (friendly-fire backstop).
            ctx._refusal = friendly_fire_refusal(ctx.world, ctx.marshal, ctx.enemy_marshal.nation)
            if ctx._refusal is not None:
                return ctx._refusal
            if ctx.marshal.nation == ctx.world.player_nation:
                return ctx._stage_war_purpose_for_attack(ctx.enemy_marshal.nation)
            from backend.game_logic.diplomacy import declare_war
            war_result = declare_war(ctx.world, ctx.marshal.nation, ctx.enemy_marshal.nation)
            if not war_result.get("success"):
                # §4.3a-3 (pin 15): the declaration is the GATE, not a side
                # effect — a refused declaration (armistice cooldown, side
                # conflict, unavailable objective) aborts the attack instead
                # of proceeding against a nation still at peace.
                return {
                    "success": False,
                    "message": (f"{ctx.marshal.name} cannot open hostilities with "
                                f"{ctx.enemy_marshal.nation}: "
                                f"{war_result.get('message', 'the declaration was refused.')}"),
                }
            # OCT27-D7 (S14i): the target's guarantors answer on this road too.
            from backend.game_logic.instruments import honour_on_road
            honour_on_road(ctx.world, ctx.marshal.nation, ctx.enemy_marshal.nation)
            # Deduct DP for player
            if ctx.marshal.nation == ctx.world.player_nation:
                dp = getattr(ctx.world, 'diplomatic_points', 0)
                ctx.world.diplomatic_points = max(0, dp - war_result.get("dp_cost", 1))
            # War declared — continue with attack

        # DDB-14 (Pre-Deploy S13b part 2): a field on soil we are at peace
        # with is refused to the lead as it is to his supporters (the
        # muster's `neutral_soil`, the reinforcement relocation guard) —
        # conquest #15: Massena alone was let into Austrian Moravia while
        # the corps beside him were turned back at the frontier. The
        # player's lead (`field_on_peace_soil` says why); a gun firing
        # from his own province does not march.
        if ctx.enemy_marshal:
            _peace_soil = field_on_peace_soil(
                self, ctx.marshal, ctx.enemy_marshal.location, ctx.world,
                enemy_nation=ctx.enemy_marshal.nation)
            if _peace_soil is not None:
                _ask = self._chase_a_man_last_seen(ctx)
                if _ask is not None:
                    return _ask
                _as_empty = self._peace_soil_as_an_empty_province(ctx)
                if _as_empty is not None:
                    return _as_empty
                return peace_soil_refusal(ctx.marshal, ctx.enemy_marshal, _peace_soil, ctx.world)

        # ════════════════════════════════════════════════════════════
        # BOMBARDMENT: Region-name targeting selects strongest enemy (§4.4)
        # When artillery bombards a region name, pick the strongest enemy
        # marshal as the primary target. Other marshals take collateral.
        # ════════════════════════════════════════════════════════════
        if (ctx.enemy_marshal and not ctx.enemy_by_name
                and getattr(ctx.marshal, 'artillery', False)
                and ctx.marshal.location != (ctx.enemy_marshal.location or "")):
            all_enemies_at_target = [
                m for m in ctx.world.marshals.values()
                if m.location == ctx.resolved_target
                and m.nation != ctx.marshal.nation
                and m.strength > 0
                and not getattr(m, 'broken', False)
                and ctx.world.is_at_war(ctx.marshal.nation, m.nation)
            ]
            if len(all_enemies_at_target) > 1:
                ctx.enemy_marshal = max(all_enemies_at_target, key=lambda m: m.strength)

        if not ctx.enemy_marshal:
            # No enemy found - target should already be resolved, get the region
            ctx.target_region = ctx.world.get_region(ctx.resolved_target)

            if ctx.target_region:
                # Check if already controlled
                # ENEMY AI FIX: Use attacker's nation, not hardcoded player_nation
                if ctx.target_region.controller == ctx.marshal.nation:
                    return {
                        "success": False,
                        "message": f"{ctx.resolved_target} is already controlled by {ctx.marshal.nation}"
                    }

                # Auto-war-declaration for undefended territory (Phase 8 Session 2)
                # §4.3a / pin 15: an ATTACK on a peace-nation's province
                # always requires a successful declaration — the old
                # can_enter_territory shortcut let an OPEN_MOVEMENT
                # treaty-holder march in and capture with no war, no
                # objective and no reason to render ("no unannounced
                # conquest"). Plain movement under those treaties is
                # untouched (movement_executor); this is the CAPTURE path.
                if ctx.target_region.controller and not ctx.world.is_at_war(ctx.marshal.nation, ctx.target_region.controller):
                    # Don't declare war on our own ally/vassal to seize their land.
                    ctx._refusal = friendly_fire_refusal(ctx.world, ctx.marshal, ctx.target_region.controller)
                    if ctx._refusal is not None:
                        return ctx._refusal
                    from backend.game_logic.diplomacy import declare_war
                    if ctx.marshal.nation == ctx.world.player_nation:
                        return ctx._stage_war_purpose_for_attack(ctx.target_region.controller)
                    war_result = declare_war(ctx.world, ctx.marshal.nation, ctx.target_region.controller)
                    if not war_result.get("success"):
                        # §4.3a-3: refused declaration aborts the capture —
                        # region.controller, marshals and strengths stay
                        # byte-identical, no war_instance, no conquest event.
                        return {
                            "success": False,
                            "message": (f"{ctx.marshal.name} cannot seize "
                                        f"{ctx.resolved_target}: "
                                        f"{war_result.get('message', 'the declaration was refused.')}"),
                        }
                    # OCT27-D7 (S14i): the target's guarantors answer on this road too.
                    from backend.game_logic.instruments import honour_on_road
                    honour_on_road(ctx.world, ctx.marshal.nation, ctx.target_region.controller)

                # Check for any defenders (marshals from nations other than attacker)
                defenders = [m for m in ctx.world.marshals.values()
                            if m.location == ctx.resolved_target and m.strength > 0 and m.nation != ctx.marshal.nation
                            and ctx.world.is_at_war(ctx.marshal.nation, m.nation)]

                if not defenders:
                    # ════════════════════════════════════════════════════════════
                    # GARRISON DEFENSE: Garrison fights attackers when no marshal
                    # is present. Capital garrisons collapse below 5k. Detachment
                    # garrisons (garrison_detachment) fight to destruction.
                    # ════════════════════════════════════════════════════════════
                    # Detachment garrisons always fight (no collapse
                    # threshold); capital garrisons fight at or above the
                    # collapse line (SR-4a: `MARCH_HALTS_AT_GARRISON`). ONE
                    # predicate the desk's forecast reads too (SR
                    # session-exit residue, Sept 26 2026).
                    from backend.game_logic.garrison_report import (
                        garrison_fights as _garrison_stands)
                    garrison_fights = (
                        ctx.target_region.controller != ctx.marshal.nation
                        and _garrison_stands(ctx.target_region))

                    if garrison_fights:
                        garrison_result = self._resolve_garrison_combat(
                            ctx.marshal, ctx.target_region, ctx.world, ctx.game_state)
                        if ctx.drill_cancelled_message:
                            garrison_result["message"] = ctx.drill_cancelled_message + garrison_result["message"]
                        # AAR24-X2: the blow consumed at the head of this
                        # method rides the exit it took — the assault's too
                        # (the field and capture exits already credit it).
                        if (ctx.is_counter_punch and garrison_result.get("success")):
                            garrison_result["message"] = (
                                ctx.counter_punch_message + garrison_result["message"])
                            garrison_result["free_action"] = True
                            garrison_result["counter_punch_used"] = True
                        return garrison_result

                    # VP-R1 (b): a raiding party takes no homeland by an
                    # unopposed "attack" either — the same predicate the
                    # MOVE walk-in reads, refused BEFORE the march so the
                    # corps is not stood on ground it cannot hold by a
                    # verb that promised conquest. The remedy is named.
                    # SF7-X33: asked BEFORE the garrison is touched (below).
                    from backend.commands.movement_executor import (
                        raiding_party_holds_no_ground, raiding_party_refusal,
                        RAIDING_PARTY_FLOOR)
                    _raid_refused = raiding_party_holds_no_ground(
                        ctx.marshal, ctx.target_region, ctx.world)

                    def _refuse_the_raid():
                        return {
                            "success": False,
                            "capture_refused_raiding_party": True,
                            "message": (
                                raiding_party_refusal(ctx.marshal, ctx.resolved_target)
                                + f" March him in with 'move to {ctx.resolved_target}' "
                                  f"to stand there, or bring {RAIDING_PARTY_FLOOR:,}."),
                        }

                    if _raid_refused and self.A_REFUSED_RAID_LEAVES_THE_GARRISON:
                        return _refuse_the_raid()

                    # If garrison exists but below collapse threshold, it collapses — clear it.
                    # AAR-D8 (SR-7a): a detachment under the surrender floor
                    # lays down its arms — said, so the player learns the floor.
                    surrender_note = ""
                    garrison_gave_way = 0
                    if ctx.target_region.garrison_strength > 0 and ctx.target_region.controller != ctx.marshal.nation:
                        from backend.game_logic.garrison_report import (
                            detachment_surrenders as _detachment_surrenders)
                        if _detachment_surrenders(ctx.target_region):
                            surrender_note = (
                                f" The detachment of {int(ctx.target_region.garrison_strength):,} "
                                f"at {ctx.resolved_target} lays down its arms.")
                        elif self.A_GARRISON_THAT_GIVES_WAY_IS_SAID:
                            # SF7-X31: under the collapse line the garrison
                            # does not fight — and the player is told so.
                            surrender_note = (
                                f" The last {int(ctx.target_region.garrison_strength):,} "
                                f"of the garrison at {ctx.resolved_target} give way.")
                        if self.A_GARRISON_THAT_GIVES_WAY_IS_SAID:
                            garrison_gave_way = int(ctx.target_region.garrison_strength)
                        ctx.target_region.garrison_strength = 0
                        ctx.target_region.garrison_detachment = False

                    # The lever-down arm (SF7-X33): the old order — the
                    # garrison above is already gone when the raid is refused.
                    if _raid_refused:
                        return _refuse_the_raid()

                    # UNDEFENDED - Capture attempt (may start occupation if fortified)
                    old_controller = ctx.target_region.controller
                    ctx.old_location = ctx.marshal.location

                    # Move attacker to captured region
                    ctx.marshal.move_to(ctx.resolved_target)
                    # ══════════════════════════════════════════════════
                    # PT-F2: taking a province is not idling.
                    #
                    # This arm calls `move_to` and never touched the
                    # counter, while `movement_executor.py:497` does it
                    # for a plain march and the "march one step closer"
                    # arm of THIS function does it at `:3712`. So the
                    # counter carried the entire PRE-capture history
                    # across the conquest. Measured: Massena took
                    # Provence on turn 5, the truthful values at turns
                    # 6/7/8 are 0/1/2 — all below the `idle_restless`
                    # gate of >= 3 — so all three renders were spurious.
                    # `idle_turns` feeds two jealousy gates as well as
                    # the dispatch and the marshal card.
                    # ══════════════════════════════════════════════════
                    ctx.marshal.idle_turns = 0
                    ctx.marshal.acted_this_turn = True

                    # Movement attrition (Phase 6.2.F). XR-3 (SR-7a, the
                    # remaining half): a corps already standing on the
                    # province marched nowhere and bleeds nothing to the road
                    # — AAR-22 fixed the sentence, this fixes the bill.
                    if (AN_IN_PLACE_CAPTURE_MARCHES_NOWHERE
                            and ctx.old_location == ctx.resolved_target):
                        ctx.attrition_info = {"march_losses": 0, "harassment_losses": 0,
                                          "total_losses": 0, "depot_bonus": False}
                    else:
                        ctx.attrition_info = self._executor._calculate_movement_attrition(ctx.marshal, ctx.resolved_target, ctx.world)

                    # Attempt capture (Phase 6.2.F: contested capture)
                    ctx.capture_result = self._attempt_region_capture(
                        ctx.marshal, ctx.resolved_target, ctx.world, ctx.game_state, had_garrison=False)

                    # Row PW: works that must be held are a SIEGE begun, never a
                    # province taken (the reply said both in two sentences).
                    _besieges = bool(a_siege_is_said_as_a_siege()
                                     and ctx.capture_result["occupation_started"])
                    if ctx.old_location == ctx.resolved_target:
                        # AAR-22 (SR Chunk 2 reserve): a corps already
                        # standing on the province does not march
                        # "from Bohemia into Bohemia".
                        capture_message = (
                            f"{ctx.marshal.name} lays siege to {ctx.resolved_target}." if _besieges
                            else f"{ctx.marshal.name} takes {ctx.resolved_target} where he stands!")
                    else:
                        capture_message = (
                            f"{ctx.marshal.name} marches from {ctx.old_location} into "
                            f"{ctx.resolved_target} and lays siege." if _besieges
                            else f"{ctx.marshal.name} marches from {ctx.old_location} into {ctx.resolved_target} unopposed!")
                    if surrender_note:
                        capture_message = surrender_note.strip() + " " + capture_message
                    if ctx.attrition_info["total_losses"] > 0:
                        capture_message += f" ({ctx.attrition_info['march_losses']:,} lost to march"
                        if ctx.attrition_info.get("depot_bonus"):
                            capture_message += " — forward supply lines reduce losses"
                        if ctx.attrition_info["harassment_losses"] > 0:
                            capture_message += f", {ctx.attrition_info['harassment_losses']:,} to enemy harassment"
                        capture_message += ")"

                    if ctx.capture_result["occupation_started"]:
                        capture_message += f" {ctx.capture_result['message']}"
                        if ctx.drill_cancelled_message:
                            capture_message = ctx.drill_cancelled_message + capture_message
                        _occ = {
                            "success": True,
                            "message": capture_message,
                            "occupation_started": True,
                            "events": [{
                                "type": "occupation_started",
                                "marshal": ctx.marshal.name,
                                "region": ctx.resolved_target,
                                "turns_required": ctx.capture_result["turns_required"],
                                # SF7-X31: the garrison that gave way (0 = none).
                                **({"garrison_gave_way": garrison_gave_way}
                                   if garrison_gave_way else {}),
                            }],
                            "new_state": ctx.game_state
                        }
                        if ctx.is_counter_punch:
                            _occ["free_action"] = True   # R1-6
                            _occ["counter_punch_used"] = True
                        return _occ

                    # Instant capture
                    # S14G-1: ... and so does the unopposed march.
                    capture_message += self._capture_words(
                        ctx.capture_result,
                        f" Captured: {old_controller} → {ctx.marshal.nation}")
                    # S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): the
                    # +2 the capture wrote, said - the unopposed march's own
                    # line, from where this attack's alarm rows begin.
                    capture_message += self._alarm_rider(
                        ctx.world, ctx.marshal, getattr(ctx, "_threat_rows_before", None))
                    if ctx.drill_cancelled_message:
                        capture_message = ctx.drill_cancelled_message + capture_message

                    conquest_event = {
                        "type": "conquest",
                        "marshal": ctx.marshal.name,
                        "region": ctx.resolved_target,
                        "unopposed": True,
                        # WO-9 (slice 12): the second conquest producer —
                        # same carve-out, same missing stamp.
                        "captured_by": ctx.marshal.nation,
                        "captured_from": old_controller,
                    }
                    if garrison_gave_way:
                        # SF7-X31: the men who gave way, for the surfaces
                        # that rebuild the line from the event.
                        conquest_event["garrison_gave_way"] = garrison_gave_way
                    if ctx.capture_result.get("capture_choice"):
                        conquest_event["capture_choice"] = ctx.capture_result["capture_choice"]
                    if ctx.capture_result.get("liberated_to"):
                        conquest_event["liberated_to"] = ctx.capture_result["liberated_to"]
                        conquest_event["liberated_to_name"] = ctx.capture_result.get("liberated_to_name", "")  # S14G-X10
                    ctx.result = {
                        "success": True,
                        "message": capture_message,
                        "events": [conquest_event],
                        "new_state": ctx.game_state
                    }
                    if ctx.is_counter_punch:
                        # R1-6: the blow was consumed at the head of this method;
                        # the credit rides the exit the blow actually took.
                        ctx.result["free_action"] = True
                        ctx.result["counter_punch_used"] = True

                    if ctx.marshal.nation == ctx.world.player_nation and ctx.world.pending_capture_choice:
                        from backend.models.world_state import capture_choice_prompt
                        ctx.result["message"] += capture_choice_prompt(
                            ctx.world.pending_capture_choice)
                        ctx.result["pending_capture_choice"] = True
                        ctx.result["capture_data"] = ctx.world.pending_capture_choice

                    return ctx.result

            # If region not found, return error
            if not ctx.target_region:
                return {
                    "success": False,
                    "message": f"Unknown target: {ctx.target}"
                }

            # Try to find nearest enemy as last resort
            ctx.nearest = ctx.world.find_nearest_enemy(ctx.marshal.location)
            if ctx.nearest:
                ctx.enemy_marshal, ctx.distance = ctx.nearest
                if ctx.distance > 2:
                    from backend.commands.movement_executor import attack_preview_hint_for
                    # S14E-X178: ends "first." - the hint drops its own "first".
                    _lead = f"Try: 'Attack {ctx.enemy_marshal.name}' or move closer first. "
                    return {
                        "success": False,
                        "message": f"No enemy found at {ctx.target}. Nearest enemy is {ctx.enemy_marshal.name} at {ctx.enemy_marshal.location} ({plural(ctx.distance, 'region')} away).",
                        # S14E-X144: the quoted attack is taught with its free preview.
                        "suggestion": (_lead + attack_preview_hint_for(
                            ctx.marshal.name, ctx.enemy_marshal.name, after=_lead))
                    }
            else:
                return {
                    "success": False,
                    "message": "No enemies found! You may have won the campaign.",
                }

        if not ctx.enemy_marshal or ctx.enemy_marshal.strength <= 0:
            return {
                "success": False,
                "message": f"Cannot find living enemy: {ctx.resolved_target}"
            }
        return _NEXT_STAGE

    def _attack_routing_and_muster(self, ctx: AttackContext):
        """Stage 8 of `_execute_attack`: Opening guidance, bombardment routing, PF-7, the W6-4 muster preview and gate."""
        # ════════════════════════════════════════════════════════════
        # BOMBARDMENT ROUTING (§3): Artillery in different region → bombardment
        # Same-region artillery combat still uses full resolve_battle().
        # ════════════════════════════════════════════════════════════
        if self._should_surface_opening_attack_guidance(ctx.marshal, ctx.enemy_marshal, ctx.world,
                                                        ctx.command):
            ctx.world.opening_attack_guidance_shown = True
            guidance = self._build_opening_attack_guidance(ctx.world)
            return {
                "success": True,
                "message": guidance["summary"],
                "opening_attack_guidance": guidance,
                "free_action": True,
                "action_summary": ctx.world.get_action_summary(),
                "game_state": ctx.world.get_filtered_game_state_summary(),
            }

        # PF-7: a "bombard" verb issued to a marshal with NO guns previously
        # fell straight through to a melee assault (no artillery -> the routing
        # below is skipped and resolve_battle runs). Reject it clearly BEFORE
        # the muster gate / AP spend / resolve_battle. Player-issued only:
        # command carries raw_command; AI / strategic-execution / auto-dispatch
        # / defiance callers pass command=None and are unaffected. Same-region
        # artillery "bombard" -> full battle is intended (BOMBARDMENT_SPEC §3)
        # and handled by the routing below, so this only fires with no guns.
        _no_guns = no_guns_refusal(ctx.marshal, ctx.command)
        if _no_guns is not None:
            return _no_guns

        if (getattr(ctx.marshal, 'artillery', False)
                and ctx.marshal.location != ctx.enemy_marshal.location):
            # FUN-B5 COVER (the review, R2-1): guns that stand behind their
            # line are covered from a bombardment as from an assault — the
            # salvo falls on the line (`line_before_the_guns`, the one rule;
            # the swap of stage 9 runs after this routing, so it is read here)
            _covered_by = line_before_the_guns(ctx.world, ctx.enemy_marshal)
            _covered_words = ""
            if _covered_by is not None:
                _covered_words = (
                    f"{humanize_entity_name(ctx.enemy_marshal.name)}'s guns stand behind "
                    f"{humanize_entity_name(_covered_by.name)}'s line: the salvo falls on "
                    f"{humanize_entity_name(_covered_by.name)}.\n\n")
                ctx.enemy_marshal = _covered_by
            # BA-2: a STANDALONE bombardment carries its tableau (the cannonade
            # alone); the supporting salvo before an assault never does.
            ctx.bombard_result = _with_bombardment_tableau(ctx.world, self._execute_bombardment(
                ctx.marshal, ctx.enemy_marshal, ctx.world, ctx.game_state),
                ctx.marshal, ctx.enemy_marshal)
            if _covered_words and ctx.bombard_result.get("success"):
                ctx.bombard_result["message"] = _covered_words + str(ctx.bombard_result.get("message") or "")
            if ctx.drill_cancelled_message:
                ctx.bombard_result["message"] = ctx.drill_cancelled_message + ctx.bombard_result["message"]
            if ctx.counter_punch_message:
                ctx.bombard_result["message"] = ctx.counter_punch_message + ctx.bombard_result["message"]
            if ctx.is_counter_punch:
                ctx.bombard_result["free_action"] = True
                ctx.bombard_result["counter_punch_used"] = True
            return ctx.bombard_result

        # ════════════════════════════════════════════════════════════
        # W6-4 MUSTER PREVIEW + GATE (EXP-C1 + E-CA-4). Player-issued
        # field attacks only: the direct dispatch passes `command`; AI /
        # strategic-execution / auto-dispatch / post-objection callers pass
        # None and bypass entirely (GR5 — the AI has its own scoring; this
        # is a player legibility surface). Counter-punch attacks skip the
        # gate too (the free attack was already earned and consumed).
        # ════════════════════════════════════════════════════════════
        ctx.muster_preview = None
        ctx.muster_foe = None
        # Step 3 (combat C1): a strategic re-issue the player CONFIRMED
        # (the answered contact question, `_muster_confirmed`) still builds
        # its muster — the block rides the battle with the gate off.
        if (ctx.command is not None
                and (not ctx.command.get("_strategic_execution")
                     or ctx.command.get("_muster_confirmed"))
                and not ctx.command.get("_autonomous_execution")
                and not _attack_is_unordered(ctx.command)
                and ctx.marshal.nation == ctx.world.player_nation):
            ctx.muster_preview = self._build_muster_preview(
                ctx.marshal, ctx.enemy_marshal, ctx.world, ctx.game_state)
            # S14D-X30 (October 23, 2026): the free preview is taught against
            # the foe the player ORDERED — the cover swap below may put another
            # defender in his place, and the battle may destroy him.
            ctx.muster_foe = ctx.enemy_marshal
            gate_armed = (not ctx.command.get("_muster_confirmed")
                          and not ctx.is_counter_punch)
            # CA9 row 2: the blocking confirm is armed by CHARACTER, not by
            # odds alone — `unfavorable` AND a cautious marshal. ONE source
            # (objection_v2.muster_gate_arms) decides this and the copy
            # below; the band itself still rides every resolved attack, so
            # narrowing the gate removes the interruption, not the numbers.
            # DDB-R2 (Pre-Deploy S13b part 3): the player's gate arms on the
            # band alone (`player_muster_gate_arms`); the CA9 predicate still
            # chooses the voice — a cautious marshal halts in his own words,
            # any other lead is stayed by Berthier, who names the band.
            from backend.commands.objection_v2 import muster_gate_arms
            if gate_armed and player_muster_gate_arms(
                    ctx.marshal, ctx.muster_preview["odds_band"]):
                # E-CA-4: the attack does NOT resolve on the first call —
                # the muster block IS the odds warning. The interrupt
                # carries `marshal` (the July-7 L1 lesson) and resolves
                # via /strategic_response.
                muster_text = self._format_muster_lines(ctx.muster_preview)
                # CA9-F1 (found by the F1 landing): the executor's ESP-EV-4
                # disclosure prepend is suppressed on `requires_input`,
                # because "an interrupt already owns its copy" — and this
                # interrupt did not. So an engine-picked target that ALSO
                # armed the muster gate had its substitution silently
                # dropped, on the one surface where the player is being
                # asked to commit. (F1's own rationale here was "the gate
                # now arms far more often"; row 2 narrows it again, but the
                # carry is still required — the surviving cautious case is
                # exactly the one where the player is asked to commit.)
                _disclosure = (ctx.command or {}).get("_target_disclosure")
                from backend.game_logic.marshal_voice import (
                    cautious_muster_halt,
                )
                _halt = (cautious_muster_halt(
                            ctx.marshal.name, int(ctx.world.current_turn),
                            marshal=ctx.marshal)
                         if muster_gate_arms(ctx.marshal, ctx.muster_preview["odds_band"])
                         else (f"Berthier stays the order a moment, Sire: before "
                               f"{humanize_entity_name(ctx.marshal.name)} marches on "
                               f"{humanize_entity_name(ctx.enemy_marshal.name)}, "
                               f"read the muster."))
                interrupt = {
                    "interrupt_type": "muster_confirm",
                    "marshal": ctx.marshal.name,
                    "target": ctx.enemy_marshal.name,
                    "options": ["attack_anyway", "cancel_order"],
                    "message": (
                        (f"{_disclosure}\n\n" if _disclosure else "")
                        + _halt
                        + f"\n\nThe muster reads "
                        f"{ctx.muster_preview['odds_band']}. "
                        # WO slice 8 in-game pass [V-3]: this message is
                        # rendered by `interrupt_popup.gd`'s MessageLabel,
                        # a PLAIN Label — it cannot parse BBCode, so the
                        # markup reached the player as literal "[b]" and
                        # "[/b]" around the one phrase naming the button.
                        # The producer stops emitting markup this consumer
                        # cannot render; the quotes carry the emphasis and
                        # match the button's own label exactly.
                        f"'Commit the Attack' to send him in "
                        f"regardless — or Cancel to hold him "
                        f"back.\n"
                        # S14D-X4 (October 23, 2026): the gate road names the
                        # free preview too — the resolved road already does.
                        # At the HEAD of the message, before the muster's
                        # lines: the muster names every corps, and the re-shot
                        # frame (S14D-X47) showed its last line scrolled out of
                        # view at both scales — the one line that teaches.
                        + what_if_line(ctx.marshal, ctx.enemy_marshal)
                        + f"\n{muster_text}"
                    ),
                    "muster_preview": ctx.muster_preview,
                }
                ctx.marshal.pending_interrupt = interrupt
                return {
                    "success": True,
                    "requires_input": True,
                    "no_action_cost": True,
                    "pending_interrupt": interrupt,
                    "muster_preview": ctx.muster_preview,
                    "message": interrupt["message"],
                }
        return _NEXT_STAGE

    def _attack_cover_flank_charge(self, ctx: AttackContext):
        """Stage 9 of `_execute_attack`: An ally covers a retreated target; flanking origin; Ney's two-region charge."""
        # ============================================================
        # ALLY COVERS RETREAT SYSTEM: If target retreated this turn,
        # an ally in the same region can step in to defend
        # ============================================================
        ctx.covering_message = ""
        original_target = None  # Track original target for messaging

        _retreated = bool(getattr(ctx.enemy_marshal, 'retreated_this_turn', False))
        # FUN-B5 COVER: a gun corps is covered by its line, retreat or none —
        # the same ONE rule (`covering_ally`); the old arm's two sentences are
        # a retreat's alone.
        _cover = (covering_ally(ctx.world, ctx.enemy_marshal)
                  if _retreated or getattr(ctx.enemy_marshal, 'artillery', False) else None)
        if _cover is not None and (not _retreated or getattr(_cover, 'retreated_this_turn', False)):
            # The guns stand behind their line (`line_before_the_guns`): the
            # old arm never names a man who retreated too, nor covers a man who
            # did not retreat — so this cover is the line's.
            original_target = ctx.enemy_marshal
            ctx.enemy_marshal = _cover
            ctx.covering_message = (
                f"{humanize_entity_name(original_target.name)}'s guns stand behind "
                f"{humanize_entity_name(_cover.name)}'s line: the attack falls on "
                f"{humanize_entity_name(_cover.name)}.\n\n"
            )
        elif _retreated:
            # Target retreated this turn - check for covering allies
            # (SFR-D6: the rule is `covering_ally`, which the quotes read too).
            if _cover is not None:
                original_target = ctx.enemy_marshal
                ctx.enemy_marshal = _cover  # Swap defender

                # LV-2 (row EP F2, Sept 25 2026): these two lines rode
                # `covering_message` into the strategic dialog with the
                # roster KEY ("ArchdukeCharles is EXPOSED"). The humaniser
                # is the one source for a man's printed name (R7).
                _cover_name = humanize_entity_name(_cover.name)
                _covered_name = humanize_entity_name(original_target.name)
                ctx.covering_message = (
                    f"{_cover_name} steps forward to cover {_covered_name}'s retreat. "
                    f"\"{_covered_name} is in no condition to fight - I'll handle this!\"\n\n"
                )
                print(f"  [ALLY COVER] {_cover.name} covers for retreating {original_target.name}")
            else:
                # No covering ally - target is EXPOSED
                ctx.covering_message = (
                    f"{humanize_entity_name(ctx.enemy_marshal.name)} is exposed: he has just "
                    f"fallen back and no friend covers him.\n\n"
                )
                print(f"  [EXPOSED] {ctx.enemy_marshal.name} retreated and has no cover!")

        # §0.6.8 item 4c: snapshot both principals' battles_won BEFORE any
        # resolve path runs. The increment seams differ (combat.py bumps on
        # decisive outcomes only; the coordination caller bumps on tactical
        # wins too; the destruction sweep can turn a tactical outcome into a
        # kill) — the DELTA is the single truth the expectation note reads.
        _exp_wins_before = {
            m_.name: int(getattr(m_, "battles_won", 0))
            for m_ in (ctx.marshal, ctx.enemy_marshal) if m_ is not None
        }

        # ============================================================
        # FLANKING SYSTEM (Phase 2.5): Record attack origin BEFORE combat
        # ============================================================
        origin_region = ctx.marshal.location  # Capture origin BEFORE any movement
        ctx.target_location = ctx.enemy_marshal.location

        # Record this attack for flanking calculation.
        # PC-6: the pincer is counted among the ATTACKER'S OWN columns. Two
        # armies contesting one province used to pool their approaches, so
        # each side was handed a flanking bonus for the other side's march —
        # and the message named the enemy's start line as a friendly one.
        ctx.world.record_attack(ctx.marshal.name, origin_region, ctx.target_location,
                            ctx.marshal.nation)

        # Calculate flanking bonus based on all attacks this turn
        ctx.flanking_info = ctx.world.calculate_flanking_bonus(ctx.target_location,
                                                       ctx.marshal.nation)
        ctx.flanking_bonus = ctx.flanking_info["bonus"]

        # Generate flanking message if applicable
        ctx.flanking_message = ctx.world.get_flanking_message(
            ctx.marshal.name, origin_region, ctx.target_location, ctx.marshal.nation)

        # ════════════════════════════════════════════════════════════
        # CAVALRY CHARGE (Phase 2.8): Ney can attack from 2 regions away
        # Cannot leapfrog over enemies - must engage them first
        # ════════════════════════════════════════════════════════════
        ctx.cavalry_charge_message = ""
        attack_distance = ctx.world.get_distance(origin_region, ctx.target_location)
        is_cavalry = getattr(ctx.marshal, 'cavalry', False)

        if is_cavalry and attack_distance == 2:
            # Find the middle region for the charge
            middle_regions = []
            ctx.current_region = ctx.world.get_region(origin_region)
            for adj in ctx.current_region.adjacent_regions:
                if ctx.world.get_distance(adj, ctx.target_location) == 1:
                    middle_regions.append(adj)

            # CHECK FOR ENEMIES IN MIDDLE REGION - Cannot leapfrog!
            if middle_regions:
                for middle in middle_regions:
                    enemies_in_middle = [
                        m for m in ctx.world.get_marshals_in_region(middle)
                        if m.nation != ctx.marshal.nation and m.strength > 0
                        and ctx.world.is_at_war(ctx.marshal.nation, m.nation)
                    ]
                    if enemies_in_middle:
                        blocking_enemy = enemies_in_middle[0]
                        # BA3-X1 (R7): the corps is named as the player reads
                        # him ("Archduke John", never the roster key) — the
                        # line reaches the reader whole through an autonomous
                        # charge's report (`jealousy_attacks[].message`).
                        _blocker = humanize_entity_name(blocking_enemy.name)
                        return {
                            "success": False,
                            "message": f"Cannot charge through {middle} - {_blocker} blocks the path! Engage them first.",
                            "blocked_by": blocking_enemy.name,
                            "blocking_region": middle,
                            "suggestion": f"Attack {_blocker} at {middle} first"
                        }

                middle = middle_regions[0]
                # Transit intel: cavalry charging through middle region gets PARTIAL snapshot
                if ctx.marshal.nation == ctx.world.player_nation:
                    ctx.world.update_intel_from_transit(middle, ctx.world.current_turn)
                ctx.cavalry_charge_message = (f"{ctx.marshal.name}'s cavalry rides through {middle} to strike "
                                              f"two provinces away (a cavalry charge).\n")
            else:
                ctx.cavalry_charge_message = (f"{ctx.marshal.name}'s cavalry charges two provinces "
                                              f"to strike (a cavalry charge).\n")

        # Read terrain from defender's region (defender chose this ground)
        defender_region = ctx.world.get_region(ctx.enemy_marshal.location)
        ctx.battle_terrain = defender_region.terrain if defender_region else "plains"

        # Fortification bonus (Phase 6.2.E): defender gets +25% if region has functional fortification
        ctx.fort_bonus = 0.0
        if defender_region and defender_region.has_building("fortification"):
            ctx.fort_bonus = REGION_FORTIFICATION_DEFENSE_BONUS

        # Capture pre-battle strengths for war damage threshold (Phase 6.2.C)
        ctx.pre_battle_attacker_strength = ctx.marshal.strength
        ctx.pre_battle_defender_strength = ctx.enemy_marshal.strength
        ctx.battle_region_name = ctx.enemy_marshal.location
        return _NEXT_STAGE

    def _attack_reinforce_and_coordinate(self, ctx: AttackContext):
        """Stage 10 of `_execute_attack`: Reinforcement arrivals, coordination context, casualty participants, NP-V presence."""
        # ════════════════════════════════════════════════════════════
        # REINFORCEMENT (Phase 7, Session 61a): Adjacent marshals
        # physically relocate to battle region before combat.
        # Must run BEFORE coordination context (A-C2 ordering).
        # ════════════════════════════════════════════════════════════
        # WS-11 (row BA; the user's "Seed them here, first", November 14,
        # 2026): the battle's own dice, made here — before the first draw of
        # the battle road (stages 1-9 draw nothing; a muster-gated attack
        # returned at stage 8 and makes the same stream when it is re-issued).
        # None on the `historical` seed: every call below keeps its old shape.
        ctx.battle_rng = battle_dice(
            ctx.world, ctx.marshal, ctx.enemy_marshal, ctx.battle_region_name)
        _rng_kw = {"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}
        ctx.attacker_reinforcements = self._calculate_reinforcements(
            ctx.marshal, ctx.enemy_marshal, ctx.battle_region_name, ctx.marshal.nation, ctx.world,
            **_rng_kw
        )
        # Row IC (IC-9): the defender is the side that was ATTACKED — a friend
        # next to him who carries "if <he> is attacked next to him, join his
        # battle" answers by that written word. Said through a flag on the
        # executor, not a new argument at this call: the doctrine census and
        # the suite's stand-ins wrap this method with its five-argument shape.
        self._reinforcing_the_attacked = True
        try:
            ctx.defender_reinforcements = self._calculate_reinforcements(
                ctx.enemy_marshal, ctx.marshal, ctx.battle_region_name, ctx.enemy_marshal.nation,
                ctx.world, **_rng_kw
            )
        finally:
            self._reinforcing_the_attacked = False

        # Process arrivals — BEFORE coordination context (A-C2)
        ctx.arrived_names = set()
        # Artillery that reinforced but stayed in adjacent position (Gate 4 fix)
        ctx.artillery_reinforced_adjacent = []
        # Track pre-arrival locations for retreat-on-loss (Gate 4: spec says
        # "reinforcer retreats with primary if battle lost")
        ctx.reinforcer_origin = {}  # marshal_name -> original_location
        for ctx.side_primary, ctx.results_list in [(ctx.marshal, ctx.attacker_reinforcements),
                                           (ctx.enemy_marshal, ctx.defender_reinforcements)]:
            for ctx.result in ctx.results_list:
                if ctx.result["arrived"]:
                    ctx.arriving = ctx.world.marshals.get(ctx.result["marshal"])
                    # ── CA9-F13: no reinforcement TELEPORTS onto soil it
                    # could not legally march to.
                    #
                    # The relocation below is a bare assignment with no
                    # diplomatic guard, so a jealousy-driven autonomous
                    # attack that chased a beaten officer into neutral
                    # OTTOMAN ALBANIA carried the whole muster with it:
                    # Davout, Murat and Massena stood nine provinces from
                    # their war, on ground no legal order could have sent
                    # them to, and starved there for two turns.
                    #
                    # Gated with the PT-F1 predicate, which is the same
                    # rule the movement seam and the battle-advance already
                    # use — its NEUTRAL arm is precisely "an uninvited army
                    # may not stand on a peaceful court's soil". The ALLY
                    # arm still marches (driving the enemy off an ally's
                    # province is what the alliance is for), so this only
                    # bites the case that had no legal route.
                    if ctx.arriving is not None:
                        _block = self._pursuit_capture_guard(
                            ctx.arriving, ctx.battle_region_name, ctx.world)
                        if _block is not None and _block["arm"] == "neutral":
                            ctx.result["arrived"] = False
                            ctx.result["reason"] = "neutral_soil"
                            ctx.arriving = None
                    if ctx.arriving:
                        # Record arrived_via_support BEFORE any changes (A-C2)
                        ctx.order = getattr(ctx.arriving, 'strategic_order', None)
                        ctx.result["arrived_via_support"] = (
                            ctx.order is not None
                            and ctx.order.command_type == "SUPPORT"
                            and ctx.order.target == ctx.side_primary.name
                        )
                        # Save origin for retreat-on-loss BEFORE relocation
                        ctx.reinforcer_origin[ctx.arriving.name] = ctx.arriving.location
                        # Physical relocation — artillery stays in adjacent position
                        # (Gate 4: artillery reinforces via fire support, not advance)
                        if getattr(ctx.arriving, 'artillery', False):
                            # Artillery provides coordination bonus from adjacent
                            # position but does NOT advance to front line.
                            # NOT added to arrived_names — artillery remains
                            # countable as an adjacent ally for +2% attack bonus.
                            ctx.artillery_reinforced_adjacent.append(ctx.arriving)
                        else:
                            if ctx.result.get("joined_by_line"):
                                # Row IC (IC-9): he leaves his post by his
                                # exact order — out of his works, no longer
                                # "immovable"; his hold stands, and walks him
                                # back to his post when the battle is done.
                                ctx.arriving.fortified = False
                                ctx.arriving.defense_bonus = 0
                                ctx.arriving.turns_fortified = 0
                                ctx.arriving.holding_position = False
                                ctx.arriving.hold_region = ""
                                # (the review, S1) joining is his ONE thing
                                # this turn: his other lines sleep until the
                                # next — he joined and was then marched off
                                # by "if outnumbered" the same end of turn.
                                ctx.arriving.last_ordered_turn = int(ctx.world.current_turn)
                            ctx.arriving.location = ctx.battle_region_name
                            # MC-1c: direct assignment bypasses move_to —
                            # marching to the guns uncoils Iron Resolve.
                            ctx.arriving.clear_iron_resolve()
                            ctx.arrived_names.add(ctx.arriving.name)
                        ctx.arriving.reinforced_this_turn = True
                        # Clear path (now invalid) but DO NOT clear strategic_order yet (A-C2)
                        if ctx.arriving.strategic_order:
                            ctx.arriving.strategic_order.path = []

        # W6-2 Dynamic Battle Naming: total engaged for the Great tier —
        # both primaries + every arrived reinforcer, PRE-battle strengths
        # (captured here, before combat consumes anyone).
        ctx.total_engaged_strength = int(ctx.pre_battle_attacker_strength) + int(ctx.pre_battle_defender_strength)
        for ctx._side_results in (ctx.attacker_reinforcements, ctx.defender_reinforcements):
            for ctx._r in ctx._side_results:
                if ctx._r.get("arrived"):
                    _arr = ctx.world.marshals.get(ctx._r.get("marshal", ""))
                    if _arr:
                        ctx.total_engaged_strength += int(_arr.strength)

        # ════════════════════════════════════════════════════════════
        # COORDINATION (Phase 7, Session 57): Combined arms detection
        # Calculate for BOTH sides independently (A-C3)
        # S61a: Pass reinforcement_results for A-C2 dedicated support,
        # exclude arrived names from adjacent count.
        # ════════════════════════════════════════════════════════════
        ctx.attacker_coord = self._calculate_coordination_context(
            ctx.marshal, ctx.world,
            reinforcement_results=ctx.attacker_reinforcements,
            exclude_from_adjacent=ctx.arrived_names,
            field=ctx.battle_region_name)
        ctx.defender_coord = self._calculate_coordination_context(
            ctx.enemy_marshal, ctx.world,
            reinforcement_results=ctx.defender_reinforcements,
            exclude_from_adjacent=ctx.arrived_names,
            field=ctx.battle_region_name)

        # ════════════════════════════════════════════════════════════
        # [S62] CASUALTY DISTRIBUTION: Build participant lists BEFORE
        # clearing strategic orders (so SUPPORT detection works for D3).
        # ════════════════════════════════════════════════════════════
        ctx.atk_participants = self._get_casualty_participants(
            ctx.marshal, ctx.battle_region_name, ctx.marshal.nation, ctx.world)
        ctx.def_participants = self._get_casualty_participants(
            ctx.enemy_marshal, ctx.battle_region_name, ctx.enemy_marshal.nation, ctx.world)

        # Gate 4: Artillery that reinforced from adjacent (didn't relocate)
        # must still participate in casualty distribution
        for art in ctx.artillery_reinforced_adjacent:
            if art.nation == ctx.marshal.nation and art not in ctx.atk_participants:
                ctx.atk_participants.append(art)
            elif art.nation == ctx.enemy_marshal.nation and art not in ctx.def_participants:
                ctx.def_participants.append(art)

        # ════════════════════════════════════════════════════════════
        # NP-V — THE PRESENCE REACHES THE ARMY THAT MARCHES.
        #
        # Adversarial review P1 (confirmed by two independent refuters,
        # reproduced at runtime): the aura was stamped ONLY by
        # `_calculate_coordination_context`, which scans the primary's
        # OWN province. Attacker-side reinforcements are physically
        # relocated to the battle region before that runs, so an arriving
        # corps was in NEITHER eligible set — and the Emperor himself is
        # an ordinary reinforcement candidate who joins ~95% of the time.
        # Measured: the aura fired only when the Emperor FAILED to march.
        # The authored ability — "Every French corps fighting in the
        # Emperor's province" — was false at the exact moment the battle
        # WAS in his province.
        #
        # `_get_casualty_participants` is the true per-side roster of this
        # battle, built at the BATTLE REGION and BEFORE the victor
        # advances, so it is the honest audience for both halves of the
        # mechanic. Stamping here is additive: the coordination pass has
        # already written 0.0 across every eligible marshal, and every
        # name stamped here is inside `involved_regions`, so the existing
        # clear still covers it.
        #
        # Artillery that reinforced from ADJACENT (never relocated) is in
        # these lists by the Gate-4 append above and is deliberately
        # included: it is firing into the Emperor's battle.
        # NP-V: the stamp is the aura's STRENGTH (0.0-1.0), not a flag —
        # it decays with the sovereign's imperial grip, so his defeats
        # visibly erode the Presence they were supposed to cost him.
        from backend.models.authority import sovereign_aura_strength

        def _side_sovereign(participants):
            """The sovereign standing with THIS side of THIS battle, or None.

            An identity question — WHERE HE IS — deliberately separate
            from how strong his myth is. See `_side_presence` below.
            """
            for p in participants:
                if (getattr(p, 'is_sovereign', False) and p.strength > 0
                        and not getattr(p, 'broken', False)):
                    return p
            return None

        def _side_presence(participants) -> float:
            """The aura's STRENGTH for this side — a magnitude (§15.4)."""
            sov = _side_sovereign(participants)
            return sovereign_aura_strength(ctx.world, sov.nation) if sov else 0.0

        _atk_presence = _side_presence(ctx.atk_participants)
        _def_presence = _side_presence(ctx.def_participants)
        # ⚠ NP promise audit (Aug 15, 2026): these two were
        # `_atk_presence > 0.0`, which routed a MAGNITUDE change into a
        # BOOLEAN IDENTITY. §15.4 made the aura decay with imperial grip
        # and floors it at 0.0 below AURA_GRIP_BROKEN — so in a
        # collapsing empire the §6.2 SHADOW switched off entirely and
        # marshals fighting at the Emperor's side banked FULL glory
        # again. §15.4 changed the aura's size; it never said the Shadow
        # lifts. The Shadow is about whose field it is, and that does not
        # depend on whether Europe still fears him.
        ctx._atk_sovereign = _side_sovereign(ctx.atk_participants) is not None
        ctx._def_sovereign = _side_sovereign(ctx.def_participants) is not None
        # The assignment is UNCONDITIONAL, and that closes the mirror
        # defect: `_calculate_coordination_context` stamps co-location at
        # the primary's ORIGIN, so a marshal who mustered in the Emperor's
        # province and then marched away carried the aura into a battle
        # the Emperor never joined (measured on the A-D4 hostile pair —
        # Napoleon refuses to reinforce Bernadotte, stays home, and
        # Bernadotte fought at +10% anyway). Presence now states exactly
        # who is in THIS battle with him, in both directions.
        for ctx.p in ctx.atk_participants:
            ctx.p.sovereign_presence = _atk_presence
        for ctx.p in ctx.def_participants:
            ctx.p.sovereign_presence = _def_presence

        ctx.is_coordinated_battle = (len(ctx.atk_participants) >= 2 or len(ctx.def_participants) >= 2)

        # BD (Battle Diorama): every participant's strength at muster,
        # captured BEFORE support bombardment / resolve_battle /
        # take_casualties mutate anyone — the contingents' committed
        # figures (display-only, GR6).
        from backend.game_logic.battle_diorama import (
            build_battle_diorama, snapshot_pre_battle_strengths,
        )
        ctx._bd_pre_strengths = snapshot_pre_battle_strengths(
            ctx.atk_participants, ctx.def_participants)
        ctx._bd_pre_retreated = sorted(
            {str(m.name) for m in [ctx.marshal, ctx.enemy_marshal]
             + list(ctx.atk_participants or []) + list(ctx.def_participants or [])
             if m is not None and getattr(m, "retreated_this_turn", False)})

        # Jealousy v3.2 (spec §3): the grievance as fuel — a jealous marshal
        # attacking ALONE (no same-side participants) fights at +15%.
        # Transient stamp consumed by get_attack_modifier; cleared with the
        # other coordination transients (GR4: read, use, clear).
        if getattr(ctx.marshal, 'jealous_of', None) and len(ctx.atk_participants) <= 1:
            ctx.marshal._jealousy_solo_attack = True

        # NOTE: Strategic order clearing for arrived reinforcements is DEFERRED
        # until after process_battle_relationships() so Hostile+SUPPORT marshals
        # are correctly detected as Participating in relationship checks (W-1 fix).

        # Coordination preview removed — Berthier's narrative observation
        # handles coordination storytelling; detailed numbers deferred to
        # Battle History screen (Phase 8.5).
        return _NEXT_STAGE

    def _attack_overwatch_and_auto_bombard(self, ctx: AttackContext):
        """Stage 11 of `_execute_attack`: Enemy overwatch count; SUPPORT auto-bombardment before the battle."""
        # ════════════════════════════════════════════════════════════
        # ARTILLERY OVERWATCH (Session 68): Enemy artillery in defender's
        # region passively debuffs all attackers by -3% per gun.
        # Must run BEFORE resolve_battle so penalty applies to combat.
        # Overwatch is NOT coordination — does not count toward cap.
        # Does NOT apply to bombardment (ranged fire, separate path).
        # ════════════════════════════════════════════════════════════
        ctx.overwatch_count = self._calculate_overwatch(
            ctx.marshal, ctx.atk_participants, ctx.battle_region_name, ctx.world,
            defender_name=ctx.enemy_marshal.name)

        # ════════════════════════════════════════════════════════════
        # SUPPORT AUTO-BOMBARDMENT (Session 68): Artillery on SUPPORT
        # targeting the attacker fires preparatory bombardment BEFORE
        # resolve_battle(). Defender takes damage first.
        # Does NOT fire on defensive battles (only when supported
        # marshal is the ATTACKER). Does NOT consume player AP.
        # ════════════════════════════════════════════════════════════
        ctx.auto_bombardment_messages = []
        ctx.auto_bombardment_results = []
        ctx.support_bombardment_total_damage = 0

        for ctx.m in list(ctx.world.marshals.values()):
            if ctx.m.nation != ctx.marshal.nation:
                continue
            if not getattr(ctx.m, 'artillery', False):
                continue
            ctx.order = getattr(ctx.m, 'strategic_order', None)
            if ctx.order is None or ctx.order.command_type != "SUPPORT" or ctx.order.target != ctx.marshal.name:
                continue
            # Eligibility checks
            if getattr(ctx.m, 'moved_this_turn', False):
                continue
            if getattr(ctx.m, 'bombardments_this_turn', 0) >= 2:
                continue
            if ctx.m.strength <= 0:
                continue
            if getattr(ctx.m, 'broken', False):
                continue
            if getattr(ctx.m, 'retreated_this_turn', False):
                continue
            if getattr(ctx.m, 'retreat_recovery', 0) > 0:
                continue
            # Must be adjacent to or co-located with battle region
            m_region = ctx.world.get_region(ctx.m.location)
            if ctx.m.location != ctx.battle_region_name:
                if not m_region or ctx.battle_region_name not in m_region.adjacent_regions:
                    continue

            # Fire auto-bombardment against defender
            print(f"  [AUTO-BOMBARD] {ctx.m.name} (SUPPORT {ctx.marshal.name}) fires on {ctx.enemy_marshal.name}")
            # WS-11: the guns fire off the battle's own stream when it has one.
            ctx.bombard_result = self._execute_bombardment(
                ctx.m, ctx.enemy_marshal, ctx.world, ctx.game_state,
                **({"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}))

            if ctx.bombard_result.get("success"):
                ctx.auto_bombardment_results.append(ctx.bombard_result)
                br = ctx.bombard_result.get("bombardment_result", {})
                def_cas = br.get("defender", {}).get("casualties", 0)
                ctx.support_bombardment_total_damage += def_cas
                ctx.auto_bombardment_messages.append(
                    f"Artillery support: {ctx.m.name}'s guns bombard {ctx.enemy_marshal.name}'s position! "
                    f"({def_cas:,} casualties)"
                )

                # Fog of war: auto-bombardment from adjacent region gives
                # defender PARTIAL intel on artillery's source region
                if (ctx.m.location != ctx.battle_region_name
                        and ctx.enemy_marshal.nation == getattr(ctx.world, 'player_nation', 'France')):
                    ctx.world.update_intel_from_transit(ctx.m.location, ctx.world.current_turn)

                # Early exit: defender destroyed by bombardment
                if ctx.enemy_marshal.strength <= 0:
                    print(f"  [AUTO-BOMBARD] Defender {ctx.enemy_marshal.name} destroyed by bombardment!")
                    break
        return _NEXT_STAGE

    def _attack_dead_defender(self, ctx: AttackContext):
        """Stage 12 of `_execute_attack`: An auto-bombardment that killed the defender: the win without a battle."""
        # ════════════════════════════════════════════════════════════
        # DEAD-DEFENDER CHECK: If auto-bombardment killed the defender,
        # skip resolve_battle entirely. Attacker wins with 0 casualties.
        # ════════════════════════════════════════════════════════════
        if ctx.enemy_marshal.strength <= 0 and ctx.auto_bombardment_results:
            # CA8-19(i): this exit ADVANCES the attacker (below) before it
            # calls the pipeline, and the defender is popped from world.marshals
            # a line from here — so by clear time `{attacker.location,
            # battle_region}` has collapsed to the destination alone and the
            # origin's allies (an artillery marshal on SUPPORT, typically)
            # keep the stamp forever. Name the origin now, while it is still
            # the attacker's location.
            auto_kill_stamp_region = ctx.marshal.location
            # Remove destroyed defender (PC15-1: tombstone + event)
            # ⚠ NP promise audit (Aug 15, 2026): keep the return — a
            # SOVEREIGN is CAPTURED here, not removed, and the message
            # below said "the preparatory bombardment destroyed him".
            if (the_guns_kill_outright()
                    and ctx.enemy_marshal.name not in ctx.world.marshals
                    and not getattr(ctx.enemy_marshal, "captured_by", "")):
                # WS-R5: the guns' own salvo destroyed him already, at the
                # field (his grave there, not where a rout would have sent him).
                auto_kill_removed = True
            else:
                auto_kill_removed = ctx.world.destroy_marshal(
                    ctx.enemy_marshal, cause="bombardment", victor=ctx.marshal.nation,
                    **({"location": ctx.battle_region_name} if the_guns_kill_outright() else {}))

            # PT-F1: same guard as the main battle-advance — the soil of a
            # court we are not at war with never transfers by pursuit.
            ctx.pursuit_block = self._pursuit_capture_guard(ctx.marshal, ctx.battle_region_name, ctx.world)

            # Advance attacker if not artillery
            advance_msg = ""
            # RS-3: the works halt reads the same predicate on this exit.
            auto_works_line = works_halt_line(
                ctx.world, ctx.marshal, ctx.world.get_region(ctx.battle_region_name))
            if not getattr(ctx.marshal, 'artillery', False) and ctx.marshal.location != ctx.battle_region_name:
                if auto_works_line:
                    advance_msg = auto_works_line
                elif ctx.pursuit_block and ctx.pursuit_block["arm"] == "neutral":
                    advance_msg = (
                        f" {ctx.marshal.name} halts at the frontier of "
                        f"{ctx.battle_region_name} — {ctx.pursuit_block['owner']}'s soil, "
                        f"and we are not at war with {ctx.pursuit_block['owner']}.")
                else:
                    # S14E-X133: the pay an advance onto allied soil draws is read off the province left.
                    from backend.commands.movement_executor import campaign_pay_clause, front_clause
                    _advance_from = ctx.marshal.location
                    ctx.marshal.move_to(ctx.battle_region_name)
                    advance_msg = f" {ctx.marshal.name} advances into {ctx.battle_region_name}."
                    advance_msg += campaign_pay_clause(
                        ctx.world, ctx.marshal, ctx.battle_region_name, _advance_from)
                    # S14G-X29: ... and the front the advance is.
                    advance_msg += front_clause(ctx.world, ctx.marshal, ctx.battle_region_name)

            # Attempt capture
            ctx.conquest_msg = ""
            # S14E-X149: set on every road - the event-parity block below read it
            # unset when the ally arm or the works line spoke (an AttributeError).
            ctx.capture_result = None
            ctx.target_region = ctx.world.get_region(ctx.battle_region_name)
            if (ctx.target_region and ctx.target_region.controller != ctx.marshal.nation
                    and not getattr(ctx.marshal, 'artillery', False)):
                ctx.remaining_defenders = [
                    m for m in ctx.world.marshals.values()
                    if m.location == ctx.battle_region_name and m.strength > 0 and m.nation != ctx.marshal.nation
                    and ctx.world.is_at_war(ctx.marshal.nation, m.nation)
                ]
                if not ctx.remaining_defenders and auto_works_line:
                    # RS-3: the garrison still fights — nothing is taken.
                    if auto_works_line not in advance_msg:
                        ctx.conquest_msg = auto_works_line
                elif ctx.pursuit_block is not None and not ctx.remaining_defenders:
                    if ctx.pursuit_block["arm"] == "ally":
                        ctx.conquest_msg = ctx.pursuit_block["message"]
                    # PC15-D1(c): a JEALOUSY-AUTONOMOUS attack never stages
                    # the war-purpose dialogue — the marshal went on his
                    # own initiative, so a war-declaration modal the player
                    # never asked for is pure theater (PT-F1's own
                    # principle: war decisions never ride a pursuit's
                    # momentum). The frontier line still prints; the
                    # province stands.
                    if (ctx.pursuit_block["arm"] == "neutral"
                            and ctx.marshal.nation == ctx.world.player_nation
                            and not _attack_is_unordered(ctx.command)):
                        # T0-C (CMDFEEL-9): no card while a bar stands.
                        ctx.staged_war_purpose, ctx.conquest_msg = self._stage_or_bar_war_purpose(
                            ctx.world, ctx.marshal.nation, ctx.pursuit_block,
                            ctx.battle_region_name)
                elif not ctx.remaining_defenders:
                    _bomb_region = ctx.world.get_region(ctx.battle_region_name)
                    _bomb_from = getattr(_bomb_region, "controller", "") or ""
                    _bomb_garrison = int(getattr(_bomb_region, "garrison_strength", 0) or 0)
                    ctx.capture_result = self._attempt_region_capture(
                        ctx.marshal, ctx.battle_region_name, ctx.world, ctx.game_state, had_garrison=True)
                    if ctx.capture_result.get("captured"):
                        ctx.conquest_msg = self._capture_words(
                            ctx.capture_result,
                            f" {ctx.battle_region_name} captured by {ctx.marshal.nation}!")
                        # RR4-X10 (EG-X5's sibling): the works, named.
                        from backend.game_logic.garrison_report import capture_garrison_line
                        _bomb_line = capture_garrison_line(
                            ctx.world, ctx.battle_region_name, _bomb_garrison, _bomb_from)
                        if _bomb_line:
                            ctx.conquest_msg += f" {_bomb_line}"

            preamble = "\n".join(ctx.auto_bombardment_messages)
            if auto_kill_removed:
                main_msg = (
                    f"The preparatory bombardment destroyed "
                    f"{ctx.enemy_marshal.name}. "
                    f"{ctx.marshal.name} advances unopposed."
                )
                # GE-1: a sovereign the barrage KILLED is not "destroyed" —
                # the fall clause says who fell (the one-literal pin holds).
                if getattr(ctx.enemy_marshal, "is_sovereign", False):
                    main_msg = (self._fall_clause(ctx.world, ctx.enemy_marshal, True).strip()
                                + f" {ctx.marshal.name} advances unopposed.")
            else:
                from backend.display_names import marshal_honorific
                main_msg = (
                    f"The preparatory bombardment broke "
                    f"{marshal_honorific(ctx.world, ctx.enemy_marshal.name)}'s "
                    f"escort, and he was taken on the field. "
                    f"{ctx.marshal.name} advances unopposed."
                )

            # R1 Pipeline: centralized post-combat recording
            # Actual bombardment damage is the defender's pre-battle strength
            # (they were destroyed), but we use support_bombardment_total_damage
            # as the actual casualties for correct war score (Bug 2 fix).
            auto_kill_battle_result = {
                "outcome": "attacker_wins",
                "victor": ctx.marshal.name,
                "attacker_casualties": 0,
                "defender_casualties": int(ctx.support_bombardment_total_damage),
            }
            ctx.pipeline_out = self._post_combat_pipeline({
                'attacker': ctx.marshal,
                'defender': ctx.enemy_marshal,
                'rng': ctx.battle_rng,  # WS-11
                'defender_nation': ctx.enemy_marshal.nation,
                'battle_region': ctx.battle_region_name,
                'outcome': 'attacker_victory',
                'attacker_won': True,
                'defender_won': False,
                'attacker_casualties': 0,
                'defender_casualties': int(ctx.support_bombardment_total_damage),
                'pre_battle_attacker_strength': ctx.pre_battle_attacker_strength,
                'pre_battle_defender_strength': ctx.pre_battle_defender_strength,
                'battle_result': auto_kill_battle_result,
                'conquered': bool(ctx.conquest_msg),
                # S14G-1: the capture ran above; its result says whether it
                # handed the ground back.
                'liberated': bool((getattr(ctx, 'capture_result', None) or {})
                                  .get('liberated_to')),
                'is_auto_bombardment_kill': True,
                'coordination_regions': (
                    auto_kill_stamp_region,
                    # ... and the adjacent guns that overwatch stamped but
                    # that never move (review finding, same class).
                    *(a.location for a in ctx.artillery_reinforced_adjacent),
                ),
            }, ctx.world)

            # EC-W3 (review finding #4): shown = applied on the auto-kill path.
            auto_kill_materiel = ctx.pipeline_out.get('materiel_msg', '')
            # S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): the
            # barrage's win and the capture it carried wrote alarm rows (the
            # win, the capital's +15, the +2) and the reply printed none -
            # the main attack's `[Alarm]` line, from this attack's own mark.
            auto_kill_materiel += self._alarm_rider(
                ctx.world, ctx.marshal, getattr(ctx, "_threat_rows_before", None))
            # NP promise audit (Aug 15, 2026): §15.4's "the battle says it
            # out loud" was wired into the ORDINARY attack message only, so
            # an emperor-led auto-kill moved his prestige +-2/-5 in silence
            # — the exact "mechanically yes, experientially no" defect that
            # amendment landed to fix, still live on the path it missed.
            auto_kill_materiel += ctx.pipeline_out.get('sovereign_prestige_msg', '')

            auto_kill_event = {
                "type": "battle",
                "attacker": {"name": ctx.marshal.name},
                "defender": {"name": ctx.enemy_marshal.name},
                "attacker_nation": getattr(ctx.marshal, "nation", ""),
                "defender_nation": getattr(ctx.enemy_marshal, "nation", ""),
                "location": ctx.battle_region_name,
                "outcome": "attacker_victory",
                "auto_bombardment_kill": True,
            }
            # IGR-X8: parity with the garrison/unopposed routes — the AI's
            # decided choice rides the event (enemy_phase_dialog renders
            # "(plundered)"/"(secured)"), and the region flag tells the bare
            # " CAPTURED!" arm which province fell.
            if ctx.conquest_msg:
                auto_kill_event["region_conquered"] = True
                auto_kill_event["region_name"] = ctx.battle_region_name
                if ctx.capture_result and ctx.capture_result.get("capture_choice"):
                    auto_kill_event["capture_choice"] = (
                        ctx.capture_result["capture_choice"])
                if ctx.capture_result and ctx.capture_result.get("liberated_to"):
                    auto_kill_event["liberated_to"] = ctx.capture_result["liberated_to"]  # S14G-1
                    auto_kill_event["liberated_to_name"] = ctx.capture_result.get("liberated_to_name", "")  # S14G-X10

            ctx.result = {
                "success": True,
                "action": "attack",
                "message": f"{preamble}\n\n{main_msg}{advance_msg}{ctx.conquest_msg}{auto_kill_materiel}",
                "auto_bombardment": True,
                "auto_bombardment_results": [
                    r.get("bombardment_result", {}) for r in ctx.auto_bombardment_results
                ],
                "events": [auto_kill_event],
                "new_state": ctx.game_state,
            }
            # IGR-X8: this route SET the world-side pending choice but never
            # told the response — the player got an invisible question that
            # only surfaced as a block on their next command. Same
            # prompt+flags block as the garrison route.
            if (ctx.conquest_msg and ctx.marshal.nation == ctx.world.player_nation
                    and ctx.world.pending_capture_choice):
                from backend.models.world_state import capture_choice_prompt
                ctx.result["message"] += capture_choice_prompt(
                    ctx.world.pending_capture_choice)
                ctx.result["pending_capture_choice"] = True
                ctx.result["capture_data"] = ctx.world.pending_capture_choice
            if ctx.counter_punch_message:
                ctx.result["message"] = ctx.counter_punch_message + ctx.result["message"]
            if ctx.drill_cancelled_message:
                ctx.result["message"] = ctx.drill_cancelled_message + ctx.result["message"]
            if ctx.covering_message:
                ctx.result["message"] = ctx.covering_message + ctx.result["message"]
            if ctx.cavalry_charge_message:
                ctx.result["message"] = ctx.cavalry_charge_message + ctx.result["message"]
            return self._attach_staged_war_purpose(
                ctx.result, ctx.world, ctx.staged_war_purpose)
        return _NEXT_STAGE

    def _attack_resolve_combat(self, ctx: AttackContext):
        """Stage 13 of `_execute_attack`: resolve_battle, solo or coordinated, and the casualty distribution."""
        # ════════════════════════════════════════════════════════════
        # RESOLVE COMBAT
        # Solo battles (1v1): apply_casualties=True — zero behavior change.
        # Coordinated battles (2+ on either side): apply_casualties=False,
        # caller distributes among participants (Session 62).
        # ════════════════════════════════════════════════════════════
        ctx.atk_distribution = {}  # Per-marshal casualty map (populated in coordinated path)
        ctx.def_distribution = {}  # BD: initialized both paths — the diorama builder reads it
        # Row BA (BA-3) / NP-D1: the Guard going in as a word of an open day —
        # his lead's morale falls before either side's dice (a no-op for every
        # other attack: `battle_day.guard_shock` reads the day's own word).
        from backend.game_logic import battle_day as _battle_day
        _battle_day.guard_shock(ctx)
        # FUN-B1: the field, or None (the one throw) — read AFTER the Guard's
        # shock, so the blocks' nerve is the morale the battle is fought at (FUNB1-15)
        ctx.field_setup = self._field_for(ctx)
        # FUN-B5 (law 14): a gun corps kept NEXT DOOR fires in from the edge of
        # the field and is no corps of this battle — out of the participants
        # before anything below weighs, counts or bleeds them
        self._guns_next_door_stand_out(ctx)
        # Row BA, BA-5: ...and what each side would still hold with this word
        # paid for — the reserve that pursues if the clash decides the day
        _battle_day.count_the_reserve(ctx)
        # BA5-X1: ...and the day our lead holds NOW, before anyone advances
        # ("one day a lead" is read as he stood when the battle began)
        _battle_day.note_the_day_he_holds(ctx)
        # IQ-5 (display only, both paths): the co-located contributors each
        # side's mass line names (R3), every participant's resolve-time
        # strength for the log's field bound and the dispatch's per-man
        # beat (R4/R5), and the Broken-faith records (R9/R11). Empty on the
        # solo path and with the levers down.
        ctx._iq5_atk_contrib = []
        ctx._iq5_def_contrib = []
        _iq5_atk_pre = []
        _iq5_def_pre = []
        ctx._iq5_faith = []
        # IQ-5 review (E): the rubble `take_casualties` zeroed per man (his
        # realised battle loss = share + this), read before pursuit, capture
        # or retreat. (F): a LONE side's applied loss on the solo path, for
        # the diorama. Display only; empty with the lever down.
        ctx._iq5_atk_rubble = {}
        ctx._iq5_def_rubble = {}
        ctx._iq5_solo_applied = {}
        if ctx.is_coordinated_battle:
            # CO-1/CO-1b: committed reinforcement strength adds to the clash,
            # personality- & relationship-scaled (single source, GR1-safe read).
            # Symmetric for a reinforced defender (GR5).
            # §15.5.7 (row BA, BA-4): who came up at the last hour, read off
            # the arrival rolls the attack holds — three quarters of his weight
            # in the committed sum, the men engaged and the split of the losses.
            # Passed only where there is one (fixed-arity doubles stand).
            _late_atk = last_hour_names(ctx.attacker_reinforcements)
            _late_def = last_hour_names(ctx.defender_reinforcements)
            _hour_atk = {"late": _late_atk} if _late_atk else {}
            _hour_def = {"late": _late_def} if _late_def else {}
            _hour_cut = self._cut_by_the_last_hour(ctx, _late_atk, _late_def)
            committed_attacker = self._committed_reinforcement_strength(
                ctx.marshal, ctx.atk_participants, ctx.world, **_hour_atk)
            committed_defender = self._committed_reinforcement_strength(
                ctx.enemy_marshal, ctx.def_participants, ctx.world, **_hour_def)
            # IQ-5: snapshots taken with the same reads the committed sums
            # just made, BEFORE resolve_battle mutates anyone. Pure reads —
            # no RNG, no state (the BASELINE_SERIES board runs this path).
            if self.BOTH_SIDES_NAME_THEIR_SCOPE:
                for _lead, _parts, _contrib, _pre in (
                        (ctx.marshal, ctx.atk_participants, ctx._iq5_atk_contrib, _iq5_atk_pre),
                        (ctx.enemy_marshal, ctx.def_participants, ctx._iq5_def_contrib,
                         _iq5_def_pre)):
                    for ctx._p in _parts:
                        _pre.append((ctx._p.name, int(getattr(ctx._p, "strength", 0))))
                        if ctx._p is _lead or ctx._p.name == _lead.name:
                            continue
                        if getattr(ctx._p, "strength", 0) <= 0:
                            continue
                        if self._pair_contribution_scale(_lead, ctx._p) > 0.0:
                            _contrib.append(ctx._p.name)
            ctx._iq5_faith = self._faith_records(
                ctx.marshal, ctx.enemy_marshal, ctx.atk_participants, ctx.def_participants,
                **({"late": _late_atk | _late_def} if (_late_atk or _late_def) else {}))
            # CO-6 (Combat Overhaul Phase 2): capture the pre-battle lead
            # strength and the committed sum for the reinforcement legibility
            # line (built with reinforcement_messages below). marshal.strength
            # here is still pre-distribution (casualties applied later).
            ctx._co6_lead_pre_strength = int(ctx.marshal.strength)
            ctx._co6_committed_attacker = committed_attacker
            # CA8-1 (creative audit, Aug 4 2026): the SAME two numbers for the
            # defending side. `combat.py:1098` puts the whole friendly stack
            # into the defensive ratio — committed mass is the variable that
            # decided every battle of the played campaign — and it was
            # printed only for the attacker, i.e. only for the side that does
            # not need it. When the player is attacked he was told
            # "+25% mountains" and shown a 567:1 exchange.
            ctx._co6_lead_pre_strength_def = int(ctx.enemy_marshal.strength)
            ctx._co6_committed_defender = committed_defender
            ctx.battle_result = self.combat_resolver.resolve_battle(
                attacker=ctx.marshal,
                defender=ctx.enemy_marshal,
                terrain=ctx.battle_terrain,
                flanking_bonus=ctx.flanking_bonus,
                flanking_message=ctx.flanking_message,
                fortification_bonus=ctx.fort_bonus,
                apply_casualties=False,
                committed_attacker=committed_attacker,
                committed_defender=committed_defender,
                # FA-D29: the loss pool is the ENGAGED bodies of each side — the
                # lead's whole corps plus each reinforcer's committed share —
                # over the same two participant lists the distribution below
                # spreads the losses across.
                attacker_bodies=self._committed_bodies(
                    ctx.marshal, ctx.atk_participants, **_hour_atk),
                defender_bodies=self._committed_bodies(
                    ctx.enemy_marshal, ctx.def_participants, **_hour_def),
                **({"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}),  # WS-11
                **({"field": ctx.field_setup} if ctx.field_setup else {}),  # FUN-B1
            )
            if _hour_cut:
                ctx.battle_result["last_hour"] = _hour_cut      # §15.5.7: told as applied

            # Distribute raw casualties proportionally among participants —
            # IQ5-R1: by the men each committed (the pool's own sizing).
            ctx.atk_distribution = self._distribute_casualties(
                ctx.battle_result["attacker_raw_casualties"], ctx.atk_participants,
                lead=ctx.marshal, **_hour_atk)
            ctx.def_distribution = self._distribute_casualties(
                ctx.battle_result["defender_raw_casualties"], ctx.def_participants,
                lead=ctx.enemy_marshal, **_hour_def)
            self._field_split(ctx)   # FUN-B1: on the field each corps bleeds its own blocks
            self._roads_closed(ctx)  # FUN-B3: a corps that stood behind his line closes his road
            self._day_ended_before_they_came(ctx)  # FUN-B5: no "he came up" for a corps that never did

            # F1a fix: resolve_battle builds the outcome description BEFORE the
            # caller distributes casualties, so it bakes the WHOLE-CORPS raw total
            # in under the primary marshal's name ("Casualties: Ney 8,141" when Ney
            # personally lost 2,171 and reinforcers took the rest). Rewrite the line
            # to the primary's ACTUAL distributed share; the reinforcers' share is
            # reported separately via reinforcement_messages ("supporting allies lost
            # N combined") so there is no double-count.
            ctx.battle_result["description"] = self._rewrite_primary_casualties(
                ctx.battle_result.get("description", ""),
                ctx.marshal.name, ctx.battle_result["attacker_raw_casualties"],
                ctx.atk_distribution.get(ctx.marshal.name, ctx.battle_result["attacker_raw_casualties"]),
                ctx.enemy_marshal.name, ctx.battle_result["defender_raw_casualties"],
                ctx.def_distribution.get(ctx.enemy_marshal.name, ctx.battle_result["defender_raw_casualties"]),
            )

            ctx.outcome = ctx.battle_result["raw_outcome"]
            ctx.atk_won = ctx.outcome in ("attacker_victory", "attacker_tactical_victory")
            atk_lost = ctx.outcome in ("defender_victory", "defender_tactical_victory", "mutual_destruction")
            ctx.def_won = ctx.outcome in ("defender_victory", "defender_tactical_victory")

            # ── Apply per-participant effects (C1 caller responsibilities) ──

            # ATTACKER SIDE
            for ctx.p in ctx.atk_participants:
                ctx.p.take_casualties(ctx.atk_distribution.get(ctx.p.name, 0))
                ctx.p.adjust_morale(ctx.battle_result["attacker_morale_delta"])  # UNIFORM morale
                if ctx.atk_won:
                    ctx.p.battles_won += 1
                elif atk_lost:
                    ctx.p.battles_lost += 1

            # DEFENDER SIDE
            for ctx.p in ctx.def_participants:
                ctx.p.take_casualties(ctx.def_distribution.get(ctx.p.name, 0))
                ctx.p.adjust_morale(ctx.battle_result["defender_morale_delta"])  # UNIFORM morale
                if ctx.def_won:
                    ctx.p.battles_won += 1
                elif ctx.atk_won or ctx.outcome == "mutual_destruction":
                    ctx.p.battles_lost += 1

            # IQ-5 review (E): each man's REALISED battle loss is his share
            # plus the rubble `take_casualties` zeroed (the `< 50 -> 0` rule):
            # a 90-man co-located Davout was reported "lost 48 men" while he
            # was gone. Read HERE — right after the loops and before pursuit,
            # capture or retreat move anyone (a man captured later with 52
            # men is not "lost 90" in battle). Display only: the event's and
            # the log's `casualties` stay the mechanical figure they feed
            # (record_battle, the war score, the decisive test, the ledger).
            if self.BOTH_SIDES_NAME_THEIR_SCOPE:
                for _pre, _dist, _rub, _parts in (
                        (_iq5_atk_pre, ctx.atk_distribution, ctx._iq5_atk_rubble,
                         ctx.atk_participants),
                        (_iq5_def_pre, ctx.def_distribution, ctx._iq5_def_rubble,
                         ctx.def_participants)):
                    _now = {_p.name: int(getattr(_p, "strength", 0) or 0)
                            for _p in _parts}
                    for ctx._n, _s in _pre:
                        if int(_s) > 0 and _now.get(ctx._n, -1) == 0:
                            _extra = int(_s) - int(_dist.get(ctx._n, 0) or 0)
                            if _extra > 0:
                                _rub[ctx._n] = _extra

            # ── PRIMARY-ONLY EFFECTS ──

            # Recklessness: primary attacker only (N1)
            # Note: glorious_charge paths redirect to _execute_glorious_charge before
            # reaching this code, so recklessness always applies here.
            if hasattr(ctx.marshal, 'is_reckless_cavalry') and ctx.marshal.is_reckless_cavalry:
                if ctx.atk_won:
                    ctx.marshal._increment_recklessness()
                elif atk_lost:
                    ctx.marshal.reset_recklessness()

            # Counter-punch: primary defender only (N1)
            if ctx.outcome in ("defender_victory", "defender_tactical_victory", "stalemate"):
                if getattr(ctx.enemy_marshal, 'personality', '') == 'cautious':
                    ctx.enemy_marshal.counter_punch_available = True
                    ctx.enemy_marshal.counter_punch_turns = 2

            # Counter-Punch Mastery (Davout ability): primary defender only
            if (ctx.enemy_marshal.strength > 0
                    and hasattr(ctx.enemy_marshal, 'ability')
                    and ctx.enemy_marshal.ability.get("name") == "Counter-Punch Mastery"):
                ctx.enemy_marshal.counter_punch_ready = True

            # ── Update battle_result with post-distribution state ──
            # Downstream code reads these fields for movement, conquest, retreat.
            ctx.battle_result["attacker"]["remaining"] = int(ctx.marshal.strength)
            ctx.battle_result["attacker"]["morale"] = int(ctx.marshal.morale)
            ctx.battle_result["defender"]["remaining"] = int(ctx.enemy_marshal.strength)
            ctx.battle_result["defender"]["morale"] = int(ctx.enemy_marshal.morale)

            # CO-5: single-source the survivor count — reconcile the battle
            # report's casualty_summary to the SAME post-distribution strengths
            # the event carries (the "two-truths" fix, M4). Runs before the
            # pursuit block, which then adds pursuit to BOTH surfaces.
            self._reconcile_report_survivors(
                ctx.battle_result, ctx.marshal, ctx.enemy_marshal,
                ctx.atk_distribution, ctx.def_distribution)

            # Set forced_retreat flags per-primary for _handle_forced_retreat
            # Uses module-level FORCED_RETREAT_THRESHOLD from combat.py (Bug 7 fix)
            # W6-11 review guard (mirrors resolve_battle): the VICTOR of
            # this battle is never routed BY it — the symmetric morale cost
            # weakens his next fight instead.
            # MC-1: rout thresholds are per-marshal (Habsburg Resolve holds
            # to 15) — MUST mirror resolve_battle's get_rout_threshold call.
            _atk_victor = ctx.outcome in ("attacker_victory", "attacker_tactical_victory")
            _def_victor = ctx.outcome in ("defender_victory", "defender_tactical_victory")
            ctx.battle_result["attacker"]["forced_retreat"] = (
                ctx.marshal.strength > 0
                and ctx.marshal.morale <= ctx.marshal.get_rout_threshold(FORCED_RETREAT_THRESHOLD)
                and not _atk_victor
            )
            ctx.battle_result["defender"]["forced_retreat"] = (
                ctx.enemy_marshal.strength > 0
                and ctx.enemy_marshal.morale <= ctx.enemy_marshal.get_rout_threshold(FORCED_RETREAT_THRESHOLD)
                and not _def_victor
            )
            # FUN-B6 GAVEWAY (mirrors resolve_battle): a tactical day whose
            # loser the morale rule drives off says so — words only; the
            # description already speaks display names here.
            ctx.battle_result["description"] = say_who_gave_way(
                ctx.battle_result.get("description", ""), ctx.outcome,
                ctx.marshal, ctx.enemy_marshal,
                ctx.battle_result["attacker"]["forced_retreat"],
                ctx.battle_result["defender"]["forced_retreat"], shown=True)

            # MC-1 legibility rider (mirrors resolve_battle): when Habsburg
            # Resolve is the ONLY reason a beaten primary has not routed,
            # the battle description says so.
            for combatant, is_victor in ((ctx.marshal, _atk_victor), (ctx.enemy_marshal, _def_victor)):
                _personal = combatant.get_rout_threshold(FORCED_RETREAT_THRESHOLD)
                if (combatant.strength > 0 and not is_victor
                        and _personal < FORCED_RETREAT_THRESHOLD
                        and _personal < combatant.morale <= FORCED_RETREAT_THRESHOLD):
                    ctx.battle_result["description"] = ctx.battle_result.get("description", "") + (
                        f"\n\n{humanize_entity_name(combatant.name)}'s regiments close ranks — they will not break. "
                        f"(Habsburg Resolve: holds to {int(_personal)}% morale)"
                    )

            # Set notification flags for _process_combat_notifications
            ctx.battle_result["counter_punch_earned"] = bool(
                getattr(ctx.enemy_marshal, 'counter_punch_available', False)
                and getattr(ctx.enemy_marshal, 'personality', '') == 'cautious'
                and ctx.outcome in ("defender_victory", "defender_tactical_victory", "stalemate")
            )
            ctx.battle_result["counter_punch_mastery_earned"] = bool(
                getattr(ctx.enemy_marshal, 'counter_punch_ready', False)
                and hasattr(ctx.enemy_marshal, 'ability')
                and ctx.enemy_marshal.ability.get("name") == "Counter-Punch Mastery"
            )

            # Pursuit damage, on the primary defender only. The pursuer is the
            # lead when his own ability pursues (MUST mirror resolve_battle's
            # pursuit block, which is the solo copy) — and, since row BA's
            # BA-4 (§15.5.7, the user's tick), the best among the corps that
            # FOUGHT beside him when he has none: MC-1's "a reinforcing Murat
            # earns nothing; he must LEAD the killing blow" is reversed
            # (`a_pursuit_is_any_corps_that_fought`).
            if ctx.battle_result["defender"]["forced_retreat"] and ctx.atk_won:
                _pursuer, pursuit_damage = self._pursuer(ctx)
                attacker_ability_name = ""
                if hasattr(_pursuer, 'ability'):
                    attacker_ability_name = _pursuer.ability.get("name", "")
                pursuit_message = None

                # The Old Fox: halve AFTER the attacker's bonus (5,000 -> 2,500)
                old_fox_screens = (pursuit_damage > 0 and hasattr(ctx.enemy_marshal, 'ability')
                                   and ctx.enemy_marshal.ability.get("name") == "The Old Fox")
                if old_fox_screens:
                    pursuit_damage = int(pursuit_damage * 0.5)

                # Fire only above the 1,000-survivor floor (mirrors the solo
                # copy's P1-5 guard — the old `> 0` guard let max() RAISE a
                # sub-1,000 defender back up to the floor).
                if pursuit_damage > 0 and ctx.enemy_marshal.strength > 1000:
                    # Clamp BEFORE composing the copy (shown = applied — the
                    # message and every casualty total carry the ACTUAL figure).
                    pursuit_damage = min(pursuit_damage, ctx.enemy_marshal.strength - 1000)
                    ctx.enemy_marshal.strength -= pursuit_damage
                    if attacker_ability_name == "First Horseman of Europe":  # FUN5-57: the beaten man's men, by name
                        pursuit_message = (
                            f"{_pursuer.name}'s {_pursuer.ability['name']}: his cavalry turns the rout into a "
                            f"massacre — {pursuit_damage:,} more of {ctx.enemy_marshal.name}'s men fall in the chase."
                        )
                    elif attacker_ability_name == "Pursuit Master":
                        pursuit_message = (
                            f"{_pursuer.name}'s {_pursuer.ability['name']}: his cavalry runs down "
                            f"{ctx.enemy_marshal.name}'s retreating men — {pursuit_damage:,} more fall in the chase."
                        )
                    else:  # Vorwärts! (its "!" takes no colon after it)
                        pursuit_message = (
                            f"{_pursuer.name}'s {_pursuer.ability['name']} — a relentless chase: "
                            f"{pursuit_damage:,} more of {ctx.enemy_marshal.name}'s men fall."
                        )
                    if old_fox_screens:
                        pursuit_message += (
                            f" But {ctx.enemy_marshal.name}'s rearguard screens the retreat — "
                            f"The Old Fox halves the harvest."
                        )
                    ctx.battle_result["pursuit_damage"] = int(pursuit_damage)
                    ctx.battle_result["pursuit_message"] = pursuit_message
                    if _pursuer is not ctx.marshal:
                        # the corps that pursued when it is not the lead — for
                        # the battle in acts (`battle_script._pursuit`)
                        ctx.battle_result["pursuer"] = str(_pursuer.name)
                        ctx.battle_result["pursuer_ability"] = str(attacker_ability_name)
                    # MC-1 legibility fix: this message was stored but
                    # never surfaced (resolve_battle folds its copy into
                    # the description; the coordinated copy must too).
                    ctx.battle_result["description"] = (
                        ctx.battle_result.get("description", "") + f"\n\n{pursuit_message}"
                    )
                    # Review fix (mirror the solo copy's accounting — solo
                    # folds pursuit into defender_casualties BEFORE its
                    # result dict/report/log are built; the coordinated copy
                    # builds them pre-pursuit, so every frozen number surface
                    # must be patched or the report contradicts the prose):
                    ctx.battle_result["defender"]["remaining"] = int(ctx.enemy_marshal.strength)
                    ctx.battle_result["defender"]["casualties"] = (
                        int(ctx.battle_result["defender"].get("casualties", 0)) + int(pursuit_damage))
                    # Pursuit is primary-defender-only: his distributed share
                    # carries it (stored below for event logging).
                    ctx.def_distribution[ctx.enemy_marshal.name] = (
                        ctx.def_distribution.get(ctx.enemy_marshal.name, 0) + int(pursuit_damage))
                    log_event = ctx.battle_result.get("log_battle_event")
                    if isinstance(log_event, dict):
                        log_event["defender_casualties"] = (
                            int(log_event.get("defender_casualties", 0)) + int(pursuit_damage))
                    report = ctx.battle_result.get("battle_report")
                    if isinstance(report, dict) and isinstance(report.get("casualty_summary"), dict):
                        cs = report["casualty_summary"]
                        cs["defender_casualties"] = int(cs.get("defender_casualties", 0)) + int(pursuit_damage)
                        cs["defender_remaining"] = max(
                            0, int(cs.get("defender_remaining", 0)) - int(pursuit_damage))

            # Row BA, BA-5 — the reserve pursues a beaten enemy: the mirror of
            # `resolve_battle`'s block (the solo copy), with the coordinated
            # road's frozen surfaces patched as the pursuit block above patches
            # them. Either side; after the ability's own pursuit.
            _broke_him = bool(ctx.battle_result["defender"]["forced_retreat"] and ctx.atk_won)
            _thrown_back = bool(ctx.battle_result["attacker"]["forced_retreat"]
                                and ctx.outcome in ("defender_victory", "defender_tactical_victory"))
            if _broke_him or _thrown_back:
                from backend.game_logic import battle_day as _battle_day
                _side = "defender" if _broke_him else "attacker"
                _beaten = ctx.enemy_marshal if _broke_him else ctx.marshal
                _men, _points = _battle_day.reserve_pursuit_men(attacker_wins=_broke_him, loser=_beaten)
                if _men > 0:
                    _beaten.strength -= _men
                    ctx.battle_result["reserve_pursuit"] = {
                        "side": _side, "men": int(_men), "points": int(_points)}
                    ctx.battle_result["description"] = (
                        ctx.battle_result.get("description", "")
                        + f"\n\nThe reserve chases {_beaten.name}: {_men:,} more of his men fall.")
                    ctx.battle_result[_side]["remaining"] = int(_beaten.strength)
                    ctx.battle_result[_side]["casualties"] = (
                        int(ctx.battle_result[_side].get("casualties", 0)) + int(_men))
                    _shares = ctx.def_distribution if _broke_him else ctx.atk_distribution
                    _shares[_beaten.name] = _shares.get(_beaten.name, 0) + int(_men)
                    log_event = ctx.battle_result.get("log_battle_event")
                    if isinstance(log_event, dict):
                        log_event[f"{_side}_casualties"] = (
                            int(log_event.get(f"{_side}_casualties", 0)) + int(_men))
                    report = ctx.battle_result.get("battle_report")
                    if isinstance(report, dict) and isinstance(report.get("casualty_summary"), dict):
                        cs = report["casualty_summary"]
                        cs[f"{_side}_casualties"] = int(cs.get(f"{_side}_casualties", 0)) + int(_men)
                        cs[f"{_side}_remaining"] = max(
                            0, int(cs.get(f"{_side}_remaining", 0)) - int(_men))

            # ════════════════════════════════════════════════════════════
            # IQ-5 (PR-X2) R1 + R4 + R5 — display-only keys, added AFTER the
            # pursuit block so every figure is final. Nothing mechanical is
            # rewritten (R2): `casualties` and the log's `*_casualties`
            # stand as they were.
            #
            # `lead_remaining` — the lead corps' own survivors, beside the
            #   event's `remaining`, so the enemy-phase dialog never pairs
            #   the army's losses with the lead's remainder unlabelled.
            # `*_field_before` — the side's participant strength at resolve:
            #   the campaign log's PT-D6 clamp was bounding a 12,866-man
            #   army loss by the 500-man lead ("3,191 / 500 casualties").
            # `*_participant_losses` — per man, so the dispatch mauls the man
            #   who bled (it called the army's losses "his corps" and named a
            #   stub who lost 132 while the reinforcer who lost 12,734 was
            #   named nowhere).
            # ════════════════════════════════════════════════════════════
            if self.BOTH_SIDES_NAME_THEIR_SCOPE:
                ctx.battle_result["attacker"]["lead_remaining"] = int(ctx.marshal.strength)
                ctx.battle_result["defender"]["lead_remaining"] = int(ctx.enemy_marshal.strength)
                _iq5_log = ctx.battle_result.get("log_battle_event")
                if isinstance(_iq5_log, dict):
                    for _side, _pre, _dist, _rub in (
                            ("attacker", _iq5_atk_pre, ctx.atk_distribution,
                             ctx._iq5_atk_rubble),
                            ("defender", _iq5_def_pre, ctx.def_distribution,
                             ctx._iq5_def_rubble)):
                        _iq5_log[f"{_side}_field_before"] = int(
                            sum(_s for _n, _s in _pre))
                        # Review (E): the realised loss — share + rubble —
                        # the same figure the ally-loss line and the
                        # diorama read, so no two surfaces disagree.
                        _iq5_log[f"{_side}_participant_losses"] = [
                            {"marshal": _n,
                             "casualties": (int(_dist.get(_n, 0) or 0)
                                            + int(_rub.get(_n, 0))),
                             "strength_before": int(_s)}
                            for _n, _s in _pre]
                # IQ-5 review (F): a LONE side destroyed by the rubble rule
                # or the overkill cap carries its applied loss beside the
                # raw figure (the report already prints the applied one).
                _iq5_cs = ((ctx.battle_result.get("battle_report") or {})
                           .get("casualty_summary") or {})
                for _side, _lead in (("attacker", ctx.marshal),
                                     ("defender", ctx.enemy_marshal)):
                    _sd = ctx.battle_result.get(_side)
                    if (not isinstance(_sd, dict)
                            or _sd.get("casualties_scope") == "army"
                            or int(getattr(_lead, "strength", 0) or 0) != 0):
                        continue
                    _raw = int(_sd.get("casualties", 0) or 0)
                    _applied = int(_iq5_cs.get(f"{_side}_casualties", _raw) or 0)
                    if _applied != _raw:
                        self._stamp_lone_applied(
                            ctx.battle_result, _side, _lead.name, _raw, _applied, 0)

            # Store distribution info for event logging
            ctx.battle_result["casualty_distribution"] = {
                "attacker_side": ctx.atk_distribution,
                "defender_side": ctx.def_distribution,
            }

        else:
            # Solo battle — existing behavior unchanged (apply_casualties=True default)
            ctx.battle_result = self.combat_resolver.resolve_battle(
                attacker=ctx.marshal,
                defender=ctx.enemy_marshal,
                terrain=ctx.battle_terrain,
                flanking_bonus=ctx.flanking_bonus,
                flanking_message=ctx.flanking_message,
                fortification_bonus=ctx.fort_bonus,
                **({"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}),  # WS-11
                **({"field": ctx.field_setup} if ctx.field_setup else {}),  # FUN-B1
            )
            # IQ-5 review (F), the solo path: both sides fought alone, and a
            # corps the rubble rule (or the overkill cap) destroyed had its
            # RAW figure printed everywhere — "Casualties: Ney 29" and a
            # report "60 -> 31" for a corps that went to 0. Read at the seam,
            # before anything else moves a strength: when the lead stands at
            # 0 and the raw figure is not his whole corps, stamp the applied
            # loss (display only — the mechanical figures stand).
            if self.BOTH_SIDES_NAME_THEIR_SCOPE:
                for _side, _lead in (("attacker", ctx.marshal),
                                     ("defender", ctx.enemy_marshal)):
                    _sd = ctx.battle_result.get(_side)
                    if not isinstance(_sd, dict):
                        continue
                    _raw = int(_sd.get("casualties", 0) or 0)
                    _orig = int(ctx.battle_result.get(
                        f"{_side}_original_strength", 0) or 0)
                    if (_orig > 0 and _raw != _orig
                            and int(getattr(_lead, "strength", 0) or 0) == 0):
                        self._stamp_lone_applied(
                            ctx.battle_result, _side, _lead.name, _raw, _orig, 0)
                        ctx._iq5_solo_applied[_lead.name] = _orig
        return _NEXT_STAGE

    def _attack_battle_record(self, ctx: AttackContext):
        """Stage 14 of `_execute_attack`: Coordination context, W6-1 participation counts, W6-2 battle name, W6-6 voices."""
        # ════════════════════════════════════════════════════════════
        # COORDINATION CONTEXT FOR BATTLE REPORT (Session 65)
        # Inject data before clearing transient fields so
        # _pick_observation() can use coordination-specific priorities.
        # ════════════════════════════════════════════════════════════
        ctx.coord_context = {
            # Legacy keys carry the ATTACKER side (existing readers + test
            # fixtures depend on this shape).
            "type_count": ctx.attacker_coord.get("type_count", 0),
            "hostile_forced_participants": [],
            "hostile_refused": [],
            "devoted_allies": [],
            # Side-tagged copies so _pick_observation can read the PLAYER'S
            # side when the player is the defender — the legacy attacker-only
            # data credited an enemy combined-arms triangle to "our side"
            # (audit 2026-07-09 fix 2.2).
            "attacker_type_count": ctx.attacker_coord.get("type_count", 0),
            "defender_type_count": ctx.defender_coord.get("type_count", 0),
            "defender_hostile_forced_participants": [],
            "defender_hostile_refused": [],
            "defender_devoted_allies": [],
            # PC-5 (quiet-France played campaign, Aug 3 2026): who actually
            # STOOD on the field, per side — the same lists the diorama's
            # fought line is built from. The Berthier observation could say
            # "held the field alone" over a tableau showing three engaged
            # corps because the failed-reinforcement branch never had a way
            # to ask whether anyone else was there. Display-only; the primary
            # is always element one (_get_casualty_participants).
            "attacker_participants": [p.name for p in ctx.atk_participants],
            "defender_participants": [p.name for p in ctx.def_participants],
        }
        # Classify each side's participants by relationship toward that
        # side's primary combatant.
        if ctx.is_coordinated_battle:
            for ctx.side_primary, participants, forced_key, refused_key, devoted_key in (
                (ctx.marshal, ctx.atk_participants,
                 "hostile_forced_participants", "hostile_refused", "devoted_allies"),
                (ctx.enemy_marshal, ctx.def_participants,
                 "defender_hostile_forced_participants", "defender_hostile_refused",
                 "defender_devoted_allies"),
            ):
                for ctx.p in participants:
                    if ctx.p.name == ctx.side_primary.name:
                        continue
                    ctx.rel = ctx.p.get_relationship(ctx.side_primary.name)
                    if ctx.rel == -2:
                        # Hostile — check for SUPPORT order
                        ctx.order = getattr(ctx.p, 'strategic_order', None)
                        has_support = (
                            ctx.order is not None
                            and ctx.order.command_type == "SUPPORT"
                            and ctx.order.target == ctx.side_primary.name
                        )
                        if has_support:
                            ctx.coord_context[forced_key].append(ctx.p.name)
                        else:
                            ctx.coord_context[refused_key].append(ctx.p.name)
                    elif ctx.rel == 2:
                        ctx.coord_context[devoted_key].append(ctx.p.name)
        ctx.battle_result["coordination_context"] = ctx.coord_context
        ctx.battle_result["reinforcement_results_for_report"] = {
            "attacker": ctx.attacker_reinforcements,
            "defender": ctx.defender_reinforcements,
        }
        # Session 68: Inject auto-bombardment and overwatch data for observation re-pick
        ctx.battle_result["support_bombardment_total_damage"] = ctx.support_bombardment_total_damage
        ctx.battle_result["overwatch_count"] = ctx.overwatch_count

        # ════════════════════════════════════════════════════════════
        # W6-1 (BUG-CA-9): PARTICIPATION COUNTS. Every ARRIVED
        # reinforcement participant records the battle like the primary
        # pair does (the blessed ES-7 model already assumes "every
        # coordination participant increments battles_won"); anyone who
        # fought is no longer idle; last_battle_turn feeds W6-3 arc memory.
        # Stalemates count for no one — mirroring the primary pair.
        # ════════════════════════════════════════════════════════════
        _w6_outcome = ctx.battle_result.get("outcome", "")
        _atk_won = _w6_outcome in ("attacker_victory", "attacker_tactical_victory")
        _def_won = _w6_outcome in ("defender_victory", "defender_tactical_victory")
        _w6_turn = int(ctx.world.current_turn)
        ctx.marshal.last_battle_turn = _w6_turn
        ctx.marshal.idle_turns = 0
        ctx.enemy_marshal.last_battle_turn = _w6_turn
        ctx.enemy_marshal.idle_turns = 0
        # S14E-35 / S14E-X118: the courts' own record of the pair's battle (on
        # the WORLD — a marshal who stands down or falls takes his stamp with
        # him) is written by `_post_combat_pipeline` step 6.5, the ONE stamp
        # site for the pair on every path. Only the arrived reinforcers, whom
        # the pipeline cannot see, are stamped here (below).
        # ── CA9-N1: dedupe against the coordinated tally above ──────────
        # The coordinated branch has ALREADY tallied every element of
        # `atk_participants` / `def_participants`, and an arrived
        # reinforcement is one of them BY CONSTRUCTION: the arrival loop
        # relocates him into the battle region (and appends artillery that
        # stayed adjacent) BEFORE `_get_casualty_participants` runs, and
        # `_is_reinforcement_eligible` applies the same alive / not-broken
        # / not-retreating / hostile-needs-SUPPORT filters that list does.
        # `is_coordinated_battle` is therefore always True whenever this
        # loop has an arrival, so seam A always fired first.
        #
        # So this banked TWO wins per reinforcement for one battle while
        # the lead banked one — measured 2 vs 1 on the attacker side, on
        # the defender side, and for an enemy-nation reinforcer (GR5). It
        # is not cosmetic: `get_expectation` is `40 × battles_won`, so the
        # ENTIRE ES-7 reward economy — the endowment the player is asked
        # for, the rente face the treasury actually pays, the trust
        # erosion when it goes unpaid, and the AI's own grant rung — was
        # priced off a doubled number.
        #
        # Deduped rather than deleted, so that if the two filters ever
        # diverge the record is lost rather than silently doubled; a pin
        # asserts they cannot drift unnoticed. The `idle_turns` /
        # `last_battle_turn` writes below are NOT duplicated by seam A and
        # stay exactly as they are.
        _already_tallied = set()
        _reinforcer_courts = set()
        if ctx.is_coordinated_battle:
            _already_tallied = {p.name for p in ctx.atk_participants}
            _already_tallied.update(p.name for p in ctx.def_participants)
        for ctx._side_results, _side_won, _side_lost in (
            (ctx.attacker_reinforcements, _atk_won,
             _def_won or _w6_outcome == "mutual_destruction"),
            (ctx.defender_reinforcements, _def_won,
             _atk_won or _w6_outcome == "mutual_destruction"),
        ):
            for ctx._r in ctx._side_results:
                if not ctx._r.get("arrived"):
                    continue
                _fighter = ctx.world.get_marshal(ctx._r.get("marshal", ""))
                if _fighter is None:
                    continue
                if _fighter.name not in _already_tallied:
                    if _side_won:
                        _fighter.battles_won += 1
                    elif _side_lost:
                        _fighter.battles_lost += 1
                _fighter.idle_turns = 0
                _fighter.last_battle_turn = _w6_turn
                _reinforcer_courts.add(_fighter.nation)
        # S14E-X118: a reinforcer's court fought too; the pair's two courts are
        # stamped (once) by the pipeline, so only a THIRD court stamps here.
        # (Rule 1 of `_is_reinforcement_eligible` keeps a reinforcer to his
        # side's own court today; the set difference means nothing breaks on
        # that assumption, and no court is ever stamped twice.)
        for _court in sorted(_reinforcer_courts - {ctx.marshal.nation, ctx.enemy_marshal.nation}):
            ctx.world.stamp_battle_turn(_court, _w6_turn)

        # ════════════════════════════════════════════════════════════
        # W6-2 DYNAMIC BATTLE NAMING: composed ONCE per battle (this
        # increments the region's named-battle count) and stamped BEFORE
        # the event-log write so the campaign log, the diplo record, the
        # war HUD, and the result/report all carry the same name.
        # ════════════════════════════════════════════════════════════
        ctx.battle_name = ctx.world.compose_battle_name(
            ctx.target_location, ctx.total_engaged_strength)
        # Row BA, BA-4: a further clash of an open day keeps the day's name.
        from backend.game_logic import battle_day as _battle_day
        ctx.battle_name = _battle_day.the_clashs_name(ctx, ctx.battle_name)
        ctx.battle_result["battle_name"] = ctx.battle_name
        if isinstance(ctx.battle_result.get("log_battle_event"), dict):
            ctx.battle_result["log_battle_event"]["battle_name"] = ctx.battle_name

        # ════════════════════════════════════════════════════════════
        # W6-6 ENEMY VOICE (EXP-M2): after a battle that involves the
        # player, the enemy commander gets one line in his register —
        # display-only (GR6), deterministic rotation via battle_counts.
        #
        # PT-G1: the key is `count - 1`. `compose_battle_name` is called
        # twenty lines above and is the counter's sole writer, so a bare
        # read here is POST-increment — the first battle in a province
        # passed key 1, and on a 126-province map most provinces only ever
        # see one battle. For a 2-line bank index 1 IS the line and index 0
        # is decoration: Archduke Charles said "Even the Grande Armée
        # bleeds when pressed at the right hour" in FOUR of his five
        # attacks. Doubling the banks would not have fixed it.
        #
        # It also contradicted `enemy_voice.py:24-29`, whose XR-5 comment
        # states index 0 is pinned "by the deterministic rotation" — every
        # marquee enemy's authored OPENING line was structurally
        # unreachable as an opening.
        # ════════════════════════════════════════════════════════════
        _player_nation = ctx.world.player_nation
        _enemy_side = None
        if ctx.marshal.nation != _player_nation and ctx.enemy_marshal.nation == _player_nation:
            _enemy_side = (ctx.marshal, True)   # the enemy attacked us
        elif ctx.marshal.nation == _player_nation and ctx.enemy_marshal.nation != _player_nation:
            _enemy_side = (ctx.enemy_marshal, False)  # we attacked the enemy
        if _enemy_side is not None:
            from backend.game_logic.enemy_voice import (
                derive_enemy_situation, pick_enemy_voice,
            )
            _enemy_m, _enemy_attacked = _enemy_side
            _side_key = "attacker" if _enemy_attacked else "defender"
            _situation = derive_enemy_situation(
                ctx.battle_result.get("outcome", ""), _enemy_attacked,
                bool(ctx.battle_result.get(_side_key, {}).get("forced_retreat")))
            if _situation and _enemy_m.strength > 0:
                _voice = pick_enemy_voice(
                    _enemy_m.name,
                    getattr(_enemy_m, "personality", "cautious"),
                    _situation,
                    _voice_rotation_key_for(ctx.world, _enemy_m, ctx.target_location,
                                            _situation), marshal=_enemy_m)
                if _voice:
                    ctx.battle_result["enemy_voice"] = _voice
                    # Row IC, Session 4 (IC-13): who said it, and the bare
                    # line — so the screens can stand his portrait beside it.
                    ctx.battle_result["enemy_voice_by"] = {
                        "speaker": _enemy_m.name, "says": _bare_battle_line(_voice)}
                    if isinstance(ctx.battle_result.get("log_battle_event"), dict):
                        ctx.battle_result["log_battle_event"]["enemy_voice"] = _voice

            # ════════════════════════════════════════════════════════
            # MARSHAL VOICE TIER 1 (position 9): the player's OWN
            # commander speaks too — the enemy_voice mirror, same
            # deterministic rotation, same GR6 display-only contract.
            # `_enemy_side` already proved exactly one side is the
            # player's, so the other marshal of the pair is his.
            # ════════════════════════════════════════════════════════
            from backend.game_logic.marshal_voice import (
                derive_own_situation, pick_marshal_voice,
            )
            _own_m = ctx.enemy_marshal if _enemy_attacked else ctx.marshal
            _own_attacked = not _enemy_attacked
            _own_key = "attacker" if _own_attacked else "defender"
            _own_situation = derive_own_situation(
                ctx.battle_result.get("outcome", ""), _own_attacked,
                bool(ctx.battle_result.get(_own_key, {}).get("forced_retreat")))
            if _own_situation and _own_m.strength > 0:
                _own_voice = pick_marshal_voice(
                    _own_m.name,
                    getattr(_own_m, "personality", "cautious"),
                    _own_situation,
                    _voice_rotation_key_for(ctx.world, _own_m, ctx.target_location,
                                            _own_situation), marshal=_own_m)
                if _own_voice:
                    ctx.battle_result["marshal_voice"] = _own_voice
                    ctx.battle_result["marshal_voice_by"] = {
                        "speaker": _own_m.name, "says": _bare_battle_line(_own_voice)}

        # Clear coordination transient fields (D5 + X1)
        # CA8 sweep 4 review: three regions cannot cover every stamped
        # marshal. `_calculate_overwatch` stamps `overwatch_penalty` on every
        # attack participant, and artillery that reinforces from an ADJACENT
        # province deliberately never relocates — so the gun stayed home
        # carrying a permanent −3%..−9% attack that nothing ever cleared.
        # Seed the set from the participants, which is the general form: the
        # bug is not a missing name, it is a missing REGION.
        involved_regions = {ctx.marshal.location}
        if ctx.enemy_marshal.strength > 0:
            involved_regions.add(ctx.enemy_marshal.location)
        involved_regions.add(ctx.battle_region_name)
        involved_regions.update(p.location for p in ctx.atk_participants)
        # Aug 30, 2026 review: and the DEFENDER's side, for the very reason the
        # comment above gives. The seed was attacker-only, so a defending gun
        # firing in support from an adjacent province — which deliberately
        # never relocates — kept whatever this battle stamped on it, including
        # `sovereign_presence`. A stale aura then rode into later muster
        # previews and odds bands as a strength the army does not have. The
        # bug is a missing REGION, and half the regions were missing.
        involved_regions.update(p.location for p in ctx.def_participants)
        # FUN-B5 (law 14): a gun corps kept NEXT DOOR left the participants at
        # stage 13 — after overwatch and the presence had stamped it. The bug
        # was a missing REGION twice already: its province is named here.
        involved_regions.update(a.location for a in (ctx.artillery_reinforced_adjacent or ()))
        self._clear_coordination_fields(involved_regions, ctx.world)

        # Log battle event
        self._log_battle_event(ctx.battle_result, ctx.battle_region_name, ctx.world)

        # Combat notifications (counter-punch earned, drill cancelled)
        self._process_combat_notifications(ctx.battle_result, ctx.marshal, ctx.enemy_marshal, ctx.world)
        return _NEXT_STAGE

    def _attack_relationships_and_report(self, ctx: AttackContext):
        """Stage 15 of `_execute_attack`: Win/loss relationships, the observation re-pick, kept orders, destruction."""
        # ════════════════════════════════════════════════════════════
        # WIN/LOSS RELATIONSHIP FORMULA (Session 64)
        # Fires after resolve_battle with 2+ same-nation participants.
        # Ordered pairs per D4, strict >50 threshold per M2.
        # Must run BEFORE destruction check so all participants
        # are still in world.marshals.
        # ════════════════════════════════════════════════════════════
        from backend.game_logic.relationship import process_battle_relationships
        # Jealousy v3.2 (EC-F): resolution runs BEFORE this inline
        # relationship pass — a grievance the battle satisfied restores
        # its derived -1 first. The pipeline's own 9.5 hook no-ops after
        # this (already cleared). Participants mirror step-10 semantics.
        from backend.game_logic import jealousy as _jealousy
        from backend.game_logic.relationship import get_battle_participants
        _jl_outcome = ctx.battle_result.get("outcome", "")
        _jl_atk_won = "attacker" in _jl_outcome and "victory" in _jl_outcome
        _jl_def_won = "defender" in _jl_outcome and "victory" in _jl_outcome
        # A7: the records feed the battle note below (`_jl_resolutions`), and
        # `defer_dispatch` withholds the next-morning bullet for exactly the
        # men that note names — the battle surface owns what happened at the
        # battle. Anything it cannot carry is re-emitted at `:_jl_report`.
        ctx._jl_resolutions = _jealousy.check_battle_resolution(
            ctx.world, ctx.marshal, ctx.enemy_marshal, _jl_atk_won, _jl_def_won,
            int(ctx.pre_battle_attacker_strength), int(ctx.pre_battle_defender_strength),
            attacker_participants=get_battle_participants(
                ctx.marshal, ctx.battle_region_name, ctx.marshal.nation, ctx.world),
            defender_participants=get_battle_participants(
                ctx.enemy_marshal, ctx.battle_region_name, ctx.enemy_marshal.nation, ctx.world),
            defender_broken=bool(getattr(ctx.enemy_marshal, 'broken', False)),
            defer_dispatch=True,
            # F6 (row EP, LV-17): the field, for the card that may reopen it.
            battle_region=ctx.battle_region_name)
        # [7B-1] Split artillery reinforcements by nation for relationship processing
        atk_artillery = [a for a in ctx.artillery_reinforced_adjacent if a.nation == ctx.marshal.nation]
        def_artillery = [a for a in ctx.artillery_reinforced_adjacent if a.nation == ctx.enemy_marshal.nation]
        # Row MC: the corps that came up (the rescue rule reads them)
        # (FUN-B5: not a corps the day ended before — `_day_ended_before_they_came`)
        _came = {side: [ctx.world.marshals[r["marshal"]] for r in (getattr(ctx, attr, None) or [])
                        if isinstance(r, dict) and r.get("arrived") and not r.get("day_ended")
                        and r.get("marshal") in ctx.world.marshals]
                 for side, attr in (("atk", "attacker_reinforcements"), ("def", "defender_reinforcements"))}
        relationship_changes = process_battle_relationships(
            ctx.marshal, ctx.enemy_marshal, ctx.battle_result, ctx.battle_region_name, ctx.world,
            attacker_artillery=atk_artillery, defender_artillery=def_artillery,
            **({"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}),  # WS-11
            attacker_arrivals=_came["atk"], defender_arrivals=_came["def"],
        )
        for rc in relationship_changes:
            ctx.world.log_event({
                "type": "relationship_change",
                "marshal": rc["marshal"],
                "toward": rc["toward"],
                "change": rc["change"],
                "new_value": rc["new_value"],
                "new_label": rc["new_label"],
                "direction": rc["direction"],
                "nation": rc["nation"],
                "location": ctx.battle_region_name,
            })

        # ════════════════════════════════════════════════════════════
        # RE-PICK OBSERVATION WITH COORDINATION DATA (Session 65)
        # Now that coordination_context, reinforcement data, and
        # relationship_changes are all available, re-evaluate the
        # Berthier observation. Coordination priorities (P0.5-P15)
        # may override the initial observation from resolve_battle().
        # ════════════════════════════════════════════════════════════
        ctx.battle_result["relationship_changes"] = relationship_changes
        # Session 68: inject auto-bombardment results for observation re-pick
        if ctx.auto_bombardment_results:
            ctx.battle_result["auto_bombardment_results"] = [
                r.get("bombardment_result", {}) for r in ctx.auto_bombardment_results
            ]
        if (ctx.coord_context.get("type_count", 0) >= 3
                or ctx.coord_context.get("defender_type_count", 0) >= 3
                or ctx.coord_context.get("hostile_forced_participants")
                or ctx.coord_context.get("hostile_refused")
                or ctx.coord_context.get("devoted_allies")
                or ctx.coord_context.get("defender_hostile_forced_participants")
                or ctx.coord_context.get("defender_hostile_refused")
                or ctx.coord_context.get("defender_devoted_allies")
                or ctx.attacker_reinforcements or ctx.defender_reinforcements
                or relationship_changes
                or ctx.support_bombardment_total_damage > 0
                or ctx.overwatch_count > 0):
            from backend.game_logic.battle_report import _pick_observation
            new_observation = _pick_observation(ctx.battle_result, ctx.world.player_nation)
            if "battle_report" in ctx.battle_result:
                ctx.battle_result["battle_report"]["observation"] = new_observation
            # Also update the log event's embedded report
            if "log_battle_event" in ctx.battle_result:
                log_report = ctx.battle_result["log_battle_event"].get("battle_report")
                if log_report:
                    log_report["observation"] = new_observation

        # NOW clear strategic orders for arrived reinforcements (A-C2 step 5).
        # Deferred to here so Hostile+SUPPORT marshals participate in
        # relationship checks above (W-1 fix, Session 62 post-review).
        ctx._kept_order_names = []   # SR-2e AAR-10: the player's, for the reply
        for _side_idx, ctx.results_list in enumerate(
                [ctx.attacker_reinforcements, ctx.defender_reinforcements]):
            for ctx.result in ctx.results_list:
                if ctx.result["arrived"]:
                    ctx.arriving = ctx.world.marshals.get(ctx.result["marshal"])
                    if (ctx.arriving
                            and ctx.arriving.strategic_order is not None):
                        # SR-2e AAR-10: a march keeps its tail. The path was
                        # emptied at arrival and is re-plotted from wherever
                        # he stands; his order-bound QUESTION is spent (he
                        # has just fought at or beside the ground it asked
                        # about). A pursuit that fought its own quarry here
                        # takes the pursuit's own one-turn pause.
                        clear_order_bound_interrupt(ctx.arriving)  # NPC-2
                        _kept = ctx.arriving.strategic_order
                        _foe = ctx.enemy_marshal if _side_idx == 0 else ctx.marshal
                        if (_kept.command_type == "PURSUE" and _foe is not None
                                and _kept.target == getattr(_foe, "name", None)):
                            _kept.last_combat_enemy = _foe.name
                            _kept.last_combat_turn = ctx.world.current_turn
                        if ctx.arriving.nation == ctx.world.player_nation:
                            ctx._kept_order_names.append(ctx.arriving.name)
                        continue
                    if ctx.arriving:
                        # CA9-F13, second half: a standing order died here
                        # SILENTLY. Murat's MOVE_TO Vienna was cancelled by
                        # answering a battle he never chose to join, and no
                        # event, message or log line ever said so — the
                        # player found out by giving him an order two turns
                        # later. Say what was voided, and by what.
                        _voided = ctx.arriving.strategic_order
                        ctx.arriving.strategic_order = None
                        clear_order_bound_interrupt(ctx.arriving)  # NPC-2
                        if (_voided is not None
                                and ctx.arriving.nation == ctx.world.player_nation):
                            from backend.display_names import (
                                humanize_entity_name as _hum,
                            )
                            _verb = str(
                                getattr(_voided, "command_type", "")
                                or "march").replace("_", " ").lower()
                            _obj = _hum(str(
                                getattr(_voided, "target", "") or ""))
                            ctx.world.log_event({
                                "type": "order_voided_by_battle",
                                "marshal": ctx.arriving.name,
                                "nation": ctx.arriving.nation,
                                "order": str(getattr(
                                    _voided, "command_type", "") or ""),
                                "order_target": str(getattr(
                                    _voided, "target", "") or ""),
                                "region": ctx.battle_region_name,
                                "message": (
                                    f"{ctx.arriving.name} marched to the guns at "
                                    f"{ctx.battle_region_name}; his standing "
                                    f"order to {_verb} {_obj} is void. He "
                                    f"awaits fresh orders."),
                            })

        # Fog of War (Session 34A): Battle grants FULL visibility on battle region —
        # BA2-X20: for those who fought in it; for the rest of Europe a great
        # battle, or an ally's in a shared war, is news (`battle_news`).
        from backend.game_logic import battle_news as _news
        from backend.game_logic import intel_surfaces as _surf
        if _surf.battle_lights_field(
                ctx.world, ctx.battle_region_name, ctx.marshal, ctx.enemy_marshal,
                list(ctx.atk_participants or ()), list(ctx.def_participants or ())):
            ctx.world.update_intel_from_battle(ctx.battle_region_name, ctx.world.current_turn)
        else:
            _news.of_a_battle(ctx.world, ctx.battle_region_name, ctx.marshal, ctx.enemy_marshal,
                              ctx.battle_result, ctx.total_engaged_strength)

        # Apply war damage + stability hit to battle region (Phase 6.2.C)
        self._apply_battle_effects_to_region(
            ctx.battle_region_name, ctx.pre_battle_attacker_strength,
            ctx.pre_battle_defender_strength, ctx.world,
            **({"rng": ctx.battle_rng} if ctx.battle_rng is not None else {})  # WS-11
        )

        # V2a: Reset idle tracking on attack
        ctx.marshal.idle_turns = 0
        ctx.marshal.acted_this_turn = True

        # Record battle for cannon fire detection (hearing the guns)
        ctx.world.record_battle(ctx.target_location, ctx.marshal.name, ctx.enemy_marshal.name,
                            ctx.battle_result.get("outcome", "unknown"))

        # Record battle for diplomatic war score (Phase 8 Session 2)
        from backend.game_logic.diplomacy import record_battle as record_diplo_battle
        from backend.game_logic.war_contribution import detect_battle_theater
        ctx.outcome = ctx.battle_result.get("outcome", "")
        ctx.atk_won = "attacker" in ctx.outcome and "victory" in ctx.outcome
        ctx.def_won = "defender" in ctx.outcome and "victory" in ctx.outcome
        diplo_winner = ctx.marshal.nation if ctx.atk_won else (ctx.enemy_marshal.nation if ctx.def_won else None)
        if diplo_winner:
            # Imperial Settlement B2: theater-aware emitter — pass one-hop
            # adjacency participants + theater strength so allies near the
            # battle receive battle-bucket credit (spec §9.4 line 717).
            theater = detect_battle_theater(
                ctx.world,
                battle_region=ctx.target_location,
                attacker_nation=ctx.marshal.nation,
                defender_nation=ctx.enemy_marshal.nation,
                attacker_marshal_name=getattr(ctx.marshal, "name", None),
                defender_marshal_name=getattr(ctx.enemy_marshal, "name", None),
                attacker_pre_battle_strength=int(ctx.pre_battle_attacker_strength),
                defender_pre_battle_strength=int(ctx.pre_battle_defender_strength),
            )
            record_diplo_battle(
                ctx.world,
                attacker_nation=ctx.marshal.nation,
                defender_nation=ctx.enemy_marshal.nation,
                winner_nation=diplo_winner,
                attacker_casualties=int(ctx.battle_result.get("attacker", {}).get("casualties", 0)),
                defender_casualties=int(ctx.battle_result.get("defender", {}).get("casualties", 0)),
                location=ctx.target_location,
                war_id=(theater or {}).get("war_id"),
                attacker_participants=(theater or {}).get("attacker_participants"),
                defender_participants=(theater or {}).get("defender_participants"),
                nation_theater_strength=(theater or {}).get("nation_theater_strength"),
                battle_name=ctx.battle_name,
            )
            # S14E-D14 / S14E-X98 / S14E-X101 (S14f p3): the pair's STORED
            # score follows its battle (the main attack's copy of step 8).
            # S14E-X248: and the THIRD pairs the battle's province stands in.
            ctx.world.recalculate_battle_war_scores(
                ctx.target_location, ctx.marshal.nation,
                ctx.enemy_marshal.nation)
        else:
            # PT-J2 review round [P2-3]: the drawn battle's dead still
            # accrue to the campaign ledger (this copy skips the
            # pipeline's step 8 via skip_diplo_record, so it needs its
            # own arm, mirrored). S14E-X201: and counted as a battle fought.
            # S14E-X244 / S14E-D21: and the settlement buckets credited on
            # blood (the battle's theater, the principals' pre-battle
            # strengths); S14E-X248: the third pairs stamped.
            ctx.world.record_drawn_battle(
                ctx.marshal.nation, ctx.enemy_marshal.nation,
                int(ctx.battle_result.get("attacker", {}).get("casualties", 0)),
                int(ctx.battle_result.get("defender", {}).get("casualties", 0)),
                ctx.target_location,
                a_marshal=getattr(ctx.marshal, "name", None),
                b_marshal=getattr(ctx.enemy_marshal, "name", None),
                a_pre=int(ctx.pre_battle_attacker_strength),
                b_pre=int(ctx.pre_battle_defender_strength))

        # [7A-3] Set last_combat_result for strategic condition checking (until_battle_won)
        ctx.marshal.last_combat_turn = int(ctx.world.current_turn)  # CR-7-4 item 5
        ctx.enemy_marshal.last_combat_turn = int(ctx.world.current_turn)
        if ctx.atk_won:
            ctx.marshal.last_combat_result = "victory"
            ctx.enemy_marshal.last_combat_result = "defeat"
        elif ctx.def_won:
            ctx.marshal.last_combat_result = "defeat"
            ctx.enemy_marshal.last_combat_result = "victory"
        elif "mutual_destruction" in ctx.outcome:
            ctx.marshal.last_combat_result = "defeat"
            ctx.enemy_marshal.last_combat_result = "defeat"
        else:
            ctx.marshal.last_combat_result = "stalemate"
            ctx.enemy_marshal.last_combat_result = "stalemate"

        # Check if enemy was destroyed (PC15-1: tombstone + event — this
        # site runs BEFORE the forced-retreat/fate arm, so no capture can
        # have happened yet; the guard inside destroy_marshal is belt.)
        #
        # ⚠ NP promise audit (Aug 15, 2026): the belt FIRES for a
        # sovereign — destroy_marshal converts him to CAPTURE and returns
        # False — and this copy composed its sentence BEFORE the call and
        # printed it regardless, so the player was told the Emperor had
        # been destroyed. §7.1 says a sovereign cannot die in v1.
        ctx.enemy_destroyed = ctx.enemy_marshal.strength <= 0
        if ctx.enemy_destroyed:
            ctx.destroyed_msg = self._fall_clause(
                ctx.world, ctx.enemy_marshal,
                ctx.world.destroy_marshal(ctx.enemy_marshal, cause="battle",
                                      victor=ctx.marshal.nation))
        else:
            ctx.destroyed_msg = ""

        # ALSO check if attacker was destroyed
        if ctx.marshal.strength <= 0:
            # GE-1: an attacking sovereign killed with his corps is named
            # (the removal of any other attacker stays silent, as before).
            # Review round: he fell on the FIELD — `location` names it (an
            # attacker is destroyed before he advances, so his own location
            # is still the province he marched from).
            # Verification round: TAKEN is named too — the death roll's 85%
            # branch (the corps annihilated, the Emperor a prisoner) was the
            # silent one on every battle surface.
            ctx._was_free = not getattr(ctx.marshal, "captured_by", "")
            ctx._removed = ctx.world.destroy_marshal(ctx.marshal, cause="battle",
                                             victor=ctx.enemy_marshal.nation,
                                             location=ctx.battle_region_name)
            if getattr(ctx.marshal, "is_sovereign", False) and ctx._was_free:
                ctx.destroyed_msg += self._fall_clause(ctx.world, ctx.marshal, ctx._removed)
        return _NEXT_STAGE

    def _attack_forced_retreat(self, ctx: AttackContext):
        """Stage 16 of `_execute_attack`: Broken armies retreat or break before the advance."""
        # ============================================================
        # FORCED RETREAT: Handle broken armies (morale <= 25%)
        # MUST happen BEFORE movement/conquest check so retreating
        # defenders don't block territory capture!
        # ============================================================
        # WS-11: the rout and the fate rolls come off the battle's own stream.
        _rng_kw = {"rng": ctx.battle_rng} if ctx.battle_rng is not None else {}
        # FUN-B5 FOLLOW: where each lead stood before any retreat of this battle.
        _stood = {m.name: str(m.location) for m in (ctx.marshal, ctx.enemy_marshal) if m is not None}
        ctx._guns_stood = _stood
        ctx.forced_retreat_msg = self._handle_forced_retreat(
            ctx.battle_result, ctx.marshal, ctx.enemy_marshal, ctx.world, **_rng_kw
        )

        # [S62] Handle forced retreat for non-primary participants in coordinated battles
        # W6-11 review guard: participants on the WINNING side are never
        # routed by the battle they just won (mirrors resolve_battle).
        # MC-1 review fix: this is the THIRD rout-decision copy — it must
        # consult get_rout_threshold like the two primary copies (Habsburg
        # Resolve holds a non-primary Charles to 15, and the close-ranks
        # line names the hold when the ability is the only reason he stands).
        if ctx.is_coordinated_battle:
            if not ctx.atk_won:
                for ctx.p in ctx.atk_participants:
                    if (ctx.p.name != ctx.marshal.name and ctx.p.strength > 0
                            and not self._guns_wait_on_their_line(ctx, ctx.p)):
                        _p_threshold = ctx.p.get_rout_threshold(FORCED_RETREAT_THRESHOLD)
                        if ctx.p.morale <= _p_threshold:
                            msg = self._apply_forced_retreat_or_break(
                                ctx.p, ctx.enemy_marshal, ctx.world, **_rng_kw)
                            if msg:
                                ctx.forced_retreat_msg += "\n" + msg
                            _baggage = self._tell_orders_taken(ctx.world)
                            if _baggage:
                                ctx.forced_retreat_msg += "\n" + _baggage
                        elif ctx.p.morale <= FORCED_RETREAT_THRESHOLD:
                            ctx.forced_retreat_msg += (
                                f"\n{humanize_entity_name(ctx.p.name)}'s regiments close ranks — they will not break. "
                                f"(Habsburg Resolve: holds to {int(_p_threshold)}% morale)")
            if not ctx.def_won:
                for ctx.p in ctx.def_participants:
                    if (ctx.p.name != ctx.enemy_marshal.name and ctx.p.strength > 0
                            and not self._guns_wait_on_their_line(ctx, ctx.p)):
                        _p_threshold = ctx.p.get_rout_threshold(FORCED_RETREAT_THRESHOLD)
                        if ctx.p.morale <= _p_threshold:
                            msg = self._apply_forced_retreat_or_break(
                                ctx.p, ctx.marshal, ctx.world, **_rng_kw)
                            if msg:
                                ctx.forced_retreat_msg += "\n" + msg
                            _baggage = self._tell_orders_taken(ctx.world)
                            if _baggage:
                                ctx.forced_retreat_msg += "\n" + _baggage
                        elif ctx.p.morale <= FORCED_RETREAT_THRESHOLD:
                            ctx.forced_retreat_msg += (
                                f"\n{humanize_entity_name(ctx.p.name)}'s regiments close ranks — they will not break. "
                                f"(Habsburg Resolve: holds to {int(_p_threshold)}% morale)")

            # ── Gate 4: Reinforcer retreat on non-win ──
            # Reinforcers who relocated to battle region must return to
            # their origin if their side didn't win (loss OR stalemate).
            # (Morale-based retreat above handles the broken case;
            # this handles the "orderly withdrawal" case.)
            if not ctx.atk_won:
                for ctx.p in ctx.atk_participants:
                    origin = ctx.reinforcer_origin.get(ctx.p.name)
                    if (origin and ctx.p.name != ctx.marshal.name
                            and ctx.p.strength > 0
                            and not getattr(ctx.p, 'broken', False)
                            and not getattr(ctx.p, 'retreated_this_turn', False)
                            and ctx.p.location == ctx.battle_region_name):
                        ctx.p.location = origin
                        ctx.p.clear_iron_resolve()  # MC-1c: a move (direct assignment)
                        ctx.forced_retreat_msg += (
                            f"\n{_shown_name(ctx.p.name)} withdraws"
                            f"{_whither(ctx.world, ctx.p, origin)} after the battle.")
            if not ctx.def_won:
                for ctx.p in ctx.def_participants:
                    origin = ctx.reinforcer_origin.get(ctx.p.name)
                    if (origin and ctx.p.name != ctx.enemy_marshal.name
                            and ctx.p.strength > 0
                            and not getattr(ctx.p, 'broken', False)
                            and not getattr(ctx.p, 'retreated_this_turn', False)
                            and ctx.p.location == ctx.battle_region_name):
                        ctx.p.location = origin
                        ctx.p.clear_iron_resolve()  # MC-1c: a move (direct assignment)
                        ctx.forced_retreat_msg += (
                            f"\n{_shown_name(ctx.p.name)} withdraws"
                            f"{_whither(ctx.world, ctx.p, origin)} after the battle.")

        # FUN-B5 FOLLOW: the guns go where their line goes — after every
        # retreat of the battle, before the dead are struck off.
        ctx.forced_retreat_msg += self._the_guns_go_with_their_line(ctx, _stood, _rng_kw)

        if ctx.is_coordinated_battle:
            # Clean up destroyed non-primary participants
            # PC15-1 sibling seam: the [S62] rout loop above can CAPTURE a
            # participant (capture sets strength=0 by design), and this pop
            # then deleted the prisoner the same tick his capture event was
            # written. destroy_marshal skips prisoners and tombstones the
            # truly destroyed.
            for ctx.p in ctx.atk_participants + ctx.def_participants:
                if ctx.p.name not in (ctx.marshal.name, ctx.enemy_marshal.name) and ctx.p.strength <= 0:
                    p_victor = (ctx.enemy_marshal.nation if ctx.p in ctx.atk_participants
                                else ctx.marshal.nation)
                    # GE-1: a sovereign killed as a PARTICIPANT in another
                    # commander's battle is named like one killed leading it.
                    # (A participant the rout loop above already TOOK is
                    # named by that loop — only a fate decided HERE is.)
                    ctx._was_free = not getattr(ctx.p, "captured_by", "")
                    ctx._removed = ctx.world.destroy_marshal(ctx.p, cause="battle", victor=p_victor,
                                                     location=ctx.battle_region_name)
                    if getattr(ctx.p, "is_sovereign", False) and ctx._was_free:
                        ctx.destroyed_msg += self._fall_clause(ctx.world, ctx.p, ctx._removed)
        self._stamp_death_on_report(
            ctx.battle_result, ctx.world,
            [ctx.marshal, ctx.enemy_marshal] + list(ctx.atk_participants) + list(ctx.def_participants))
        return _NEXT_STAGE

    @staticmethod
    def _guns_wait_on_their_line(ctx, p) -> bool:
        """FUN-B5 (the guns on the map): is this corps of the battle a gun
        corps the [S62] rout loop leaves alone?

          * HOME (`guns_next_door_keep_their_ground`): one that does not stand
            in the battle's province came to it from next door and never left
            its own (Gate 4) — the battle does not drive it out of it.
          * FOLLOW (`the_guns_go_with_their_line`): one that stands where its
            lead stood is settled after every retreat, with its line
            (`_the_guns_go_with_their_line`) — never by itself.

        False for every other corps, and with both seams down. "Beside its
        lead" reads where the lead stood before the battle's retreats (the
        review, R2-4: this runs after the lead's own retreat has moved him)."""
        if not getattr(p, "artillery", False):
            return False
        from backend.models.world_state import (
            guns_next_door_keep_their_ground, the_guns_go_with_their_line)
        if str(p.location) != str(ctx.battle_region_name):
            lead = ctx.marshal if p.nation == ctx.marshal.nation else ctx.enemy_marshal
            stood = getattr(ctx, "_guns_stood", None) or {}
            lead_was = (stood.get(lead.name) or str(lead.location)) if lead is not None else ""
            beside_lead = lead is not None and str(p.location) == str(lead_was)
            if beside_lead:                       # an attack from next door: it stands with its lead
                return the_guns_go_with_their_line()
            return guns_next_door_keep_their_ground()
        return the_guns_go_with_their_line()

    def _the_guns_go_with_their_line(self, ctx, stood: dict, rng_kw: dict) -> str:
        """FUN-B5 FOLLOW (December 5, 2026): what becomes of each gun corps of
        a side that did not win, once every retreat of the battle is made.

        Read for every gun corps of a lead's nation standing where that lead
        stood before the battle (a corps of the battle or not — one driven
        back earlier today stands there too):

          * a corps of its line still stands there (`line_beside_the_guns`):
            it stays behind it — nothing is said;
          * its lead was driven from that province and none of its line is
            left: it limbers up and goes with him to where he went. A march,
            not a rout: no fate roll, no attrition; but a beaten army's march
            (`_a_beaten_armys_march`: out of its works, its order broken as a
            rout breaks it — the review, R2-3); it has moved and been driven
            back today (it joins no other battle);
          * its lead did not leave (he was taken, destroyed, or stands) but a
            corps of the battle's line was driven from the province and none
            is left: it goes with the strongest of those, the same march
            (December 6: "with their line", not only with their lead);
          * its lead did not leave and no corps of its line marches anywhere:
            it is alone, and is driven off on its own morale as any corps of
            the battle is (the [S62] rule, which passed it by to wait for
            this).

        Returns the lines to add to the battle's telling ("" for none). With
        the seam down nothing is read."""
        from backend.models.world_state import the_guns_go_with_their_line
        if not the_guns_go_with_their_line():
            return ""
        world = ctx.world
        said = ""
        battle = str(ctx.battle_region_name)
        sides = ((ctx.marshal, ctx.enemy_marshal, ctx.atk_participants, ctx.atk_won),
                 (ctx.enemy_marshal, ctx.marshal, ctx.def_participants, ctx.def_won))
        for lead, victor, participants, won in sides:
            if lead is None or won:
                continue
            was = stood.get(lead.name)
            if not was:
                continue
            fought = {p.name for p in (participants or [])}
            guns = sorted((m for m in world.marshals.values()
                           if getattr(m, "artillery", False) and m.nation == lead.nation
                           and m.name != lead.name and m.strength > 0
                           and not getattr(m, "captured_by", "")
                           and (str(m.location) == was
                                or (m.name in fought and str(m.location) == battle))),
                          key=lambda m: str(m.name))
            if not guns:
                continue
            went = str(lead.location)
            lead_left = (lead.strength > 0 and not getattr(lead, "captured_by", "")
                         and bool(getattr(lead, "retreated_this_turn", False)) and went != was)
            if not lead_left:
                # (December 6, the fresh campaigns: Mack destroyed at Tyrol, the
                # Archduke John driven to Bohemia, and Smola - recovering, no
                # corps of the battle - left on the field to be fallen on alone
                # the same turn.) The guns go with their LINE, not only with
                # their lead: the strongest corps of the battle's line that was
                # driven from the province and still marches.
                driven = [p for p in (participants or [])
                          if p.name != lead.name and not getattr(p, "artillery", False)
                          and p.strength > 0 and not getattr(p, "captured_by", "")
                          and not getattr(p, "broken", False)
                          and bool(getattr(p, "retreated_this_turn", False))
                          and str(p.location) not in (was, battle)]
                if driven:
                    went = str(max(driven, key=lambda p: (p.strength, str(p.name))).location)
                    lead_left = True
            for gun in guns:
                if line_beside_the_guns(world, gun):
                    continue
                if lead_left and str(gun.location) == was:
                    gun.occupation_region = None
                    gun.occupation_turns_held = 0
                    gun.occupation_turns_required = 0
                    order_words = self._a_beaten_armys_march(world, gun, went)
                    gun.retreated_this_turn = True
                    gun.moved_this_turn = True
                    from backend.game_logic.diplomacy import recalculate_war_scores_for_march
                    recalculate_war_scores_for_march(world, gun, was, went)
                    world.log_event({"type": "retreat", "marshal": gun.name,
                                     "nation": getattr(gun, "nation", ""), "from": was, "to": went})
                    said += (f"\n{_shown_name(gun.name)}'s guns limber up and go with the army"
                             f"{_whither(world, gun, went)}.{order_words}")
                elif (gun.name in fought
                        and gun.morale <= gun.get_rout_threshold(FORCED_RETREAT_THRESHOLD)):
                    msg = self._apply_forced_retreat_or_break(gun, victor, world, **rng_kw)
                    if msg:
                        said += "\n" + msg
                    baggage = self._tell_orders_taken(world)
                    if baggage:
                        said += "\n" + baggage
        return said

    @staticmethod
    def _a_beaten_armys_march(world, gun, went: str) -> str:
        """FUN-B5 FOLLOW, the march itself (the review, R2-3): the guns go with
        a beaten army, and what a beaten army's march breaks breaks for them
        too — out of their works (a fortified park carried its works to the
        next province), their drill and stance gone (a retreat's own resets,
        `movement_executor._execute_retreat`), and their order broken as a rout
        breaks it (`_apply_forced_retreat_or_break`: a hold on the province
        they left walked them back to it alone the next turn) — but a man on
        his own keeps his task (`own_order.keeps_task`). No fate roll and no
        attrition: a march, not a rout. Returns the words for the player's own
        broken order ("" for none)."""
        from backend.game_logic import own_order as _own_order
        from backend.models.marshal import Stance
        keeps_task = _own_order.keeps_task(gun)
        words = ""
        if not keeps_task and gun.strategic_order is not None:
            cmd_type = gun.strategic_order.command_type
            if cmd_type == "HOLD":
                gun.holding_position = False
                gun.hold_region = ""
            if getattr(gun, "nation", "") == getattr(world, "player_nation", "France"):
                words = f" {_shown_name(gun.name)}'s {cmd_type} order is cancelled."
                from backend.notifications import (
                    create_notification, NotificationPriority, FORCED_RETREAT_ORDER_VOIDED,
                )
                world.notifications.add(create_notification(
                    notification_type=FORCED_RETREAT_ORDER_VOIDED,
                    priority=NotificationPriority.HIGH,
                    title=f"{_shown_name(gun.name)} orders lost",
                    message=(f"{_shown_name(gun.name)}'s guns went with the beaten army to {went}. "
                             f"Their {cmd_type} order has been cancelled."),
                    turn_created=int(world.current_turn),
                    details={"marshal": gun.name, "order_type": cmd_type, "retreat_to": went},
                ))
            gun.strategic_order = None
            clear_order_bound_interrupt(gun)
        gun.consume_drill()
        gun.fortified = False
        gun.defense_bonus = 0
        gun.turns_fortified = 0
        gun.stance = Stance.NEUTRAL
        gun.square_formation = False
        gun.move_to(went)
        if keeps_task:
            _own_order.after_retreat(world, gun)
        return words

    def _refresh_sight_after_attack(self, ctx: AttackContext) -> None:
        """S14G-20 (Pre-Deploy S14h part 2, October 26, 2026): refresh the
        PLAYER'S fog once the attack's retreat and advance have moved men.

        `update_intel_from_battle` (stage 15) records the defender at the
        field while he still stands on it; the forced retreat (stage 16) and
        the victor's advance (stage 17) then move him and the victor without
        rewriting the snapshot, so every mid-turn reader of the frozen
        `known_marshals` (the End Turn gate's peril clause, the Berthier
        report, the Ledger's intel tab, the desk's strength figure) carried
        yesterday's man until the turn ended - Mack, retreated to Munich,
        "~29,126 shares the field" at Swabia. The player's march already
        refreshes (`movement_executor._execute_move`); an attack's advance is
        a march too.

        PLAYER-ONLY by its guard: an enemy AI's attack gains no visibility
        call, so its reads (and BASELINE_SERIES) are exactly as they were.
        The one patch point for a 'down' arm."""
        if ctx.marshal.nation == ctx.world.player_nation:
            ctx.world.calculate_visibility()

    def _attack_advance_and_capture(self, ctx: AttackContext):
        """Stage 17 of `_execute_attack`: The advance, the capture, the R1 pipeline and the result dict."""
        # ===== ATTACKER MOVEMENT & REGION CONQUEST LOGIC =====
        ctx.conquered = False
        ctx.conquest_msg = ""
        ctx.capture_note = ""
        movement_msg = ""
        ctx.capture_result = None  # IGR-X8: read by the event-parity block below
        # IQ-2: who held the field before the capture — the battle event
        # stamps it so the enemy-phase dialog can read a French province
        # lost in a field battle as a LOSS (it rendered in victory green;
        # WO-9 stamped the other two conquest producers, not this one).
        conquest_from = ""

        # Check if defender retreated/fled (even in stalemate, empty territory = advance)
        defender_fled = (
            ctx.enemy_marshal.strength > 0 and  # Defender survived
            ctx.enemy_marshal.location != ctx.target_location  # But no longer in target territory
        )

        # Move attacker to target location if:
        # 1. They won the battle (victor = attacker), OR
        # 2. Defender fled (even in stalemate, pursue into empty territory)
        victor = ctx.battle_result.get('victor')
        can_advance = (victor == ctx.marshal.name) or defender_fled

        print(f"[ATTACK MOVEMENT] Checking: victor={victor}, marshal={ctx.marshal.name}, strength={ctx.marshal.strength}")
        print(f"[ATTACK MOVEMENT] defender_fled={defender_fled}, enemy_location={ctx.enemy_marshal.location if ctx.enemy_marshal.strength > 0 else 'DESTROYED'}")
        print(f"[ATTACK MOVEMENT] marshal.location={ctx.marshal.location}, target_location={ctx.target_location}")

        # PT-F1: classify the region's OWNER before any advance — a pursuit
        # may only transfer soil of a court we are AT WAR with.
        ctx.pursuit_block = self._pursuit_capture_guard(ctx.marshal, ctx.target_location, ctx.world)

        # ARTILLERY: No advance on win — positional platform stays in place
        pursuit_halted = False
        ctx.advance_losses = 0  # LV-11: the advance's own toll, shown beside the locked figure
        ctx.advanced_to = None  # DDB-37
        # RS-3: the works halt — read once, before the advance and again at
        # the capture (a co-located victor never moved, but takes nothing
        # from a province whose garrison still fights either).
        works_line = works_halt_line(ctx.world, ctx.marshal, ctx.world.get_region(ctx.target_location))
        is_artillery_no_advance = getattr(ctx.marshal, 'artillery', False) and ctx.marshal.location != ctx.target_location
        if is_artillery_no_advance:
            if can_advance:
                movement_msg = (f" {ctx.marshal.name}'s bombardment forces the enemy to retreat from {ctx.target_location}. "
                                f"Region must be secured by infantry to complete the capture.")
            print(f"[ATTACK MOVEMENT] Artillery {ctx.marshal.name} stays at {ctx.marshal.location} (no advance on win)")
        elif can_advance and ctx.marshal.strength > 0 and not getattr(self._executor, '_current_sortie', False):
            if ctx.marshal.location != ctx.target_location:
                if works_line:
                    # RS-3: the victor halts before the works — the garrison
                    # inside still fights (the assault resolver's own rule:
                    # the attacker stays outside until the walls give way).
                    pursuit_halted = True
                    movement_msg = works_line
                    print(f"[ATTACK MOVEMENT] RS-3 works halt: {ctx.marshal.name} stays at {ctx.marshal.location}")
                    # DDB-14 (Pre-Deploy S13b part 2): the corps that marched
                    # to his guns do not stand inside the works he halted
                    # before — they return to their origins, as Gate 4
                    # returns them on a non-win (conquest #19: Ney, Lannes,
                    # Massena and the Emperor stood AT Posen beside the
                    # unbroken garrison, Davout still outside).
                    movement_msg += returns_reinforcers_from_works(ctx)
                elif ctx.pursuit_block and ctx.pursuit_block["arm"] == "neutral":
                    # The frontier halt: no uninvited army on a peaceful
                    # court's soil — the movement rule this seam mirrors.
                    pursuit_halted = True
                    movement_msg = (
                        f" {ctx.marshal.name} halts at the frontier of "
                        f"{ctx.target_location} — {ctx.pursuit_block['owner']}'s soil, "
                        f"and we are not at war with {ctx.pursuit_block['owner']}.")
                    print(f"[ATTACK MOVEMENT] PT-F1 frontier halt: {ctx.marshal.name} stays at {ctx.marshal.location}")
                elif (getattr(ctx.world, "fleets", None)
                      and not self._naval_advance_allowed(
                          ctx.marshal, ctx.target_location, ctx.world)):
                    # NV-9: the ADVANCE is a move, and a move across water
                    # the enemy commands is the one thing the whole naval
                    # phase exists to refuse. The victor holds the field
                    # and halts at the water's edge — the same shape as the
                    # PT-F1 frontier halt directly above.
                    pursuit_halted = True
                    # FUN5-61: the closed crossing in the map's words
                    movement_msg = (
                        f" {ctx.marshal.name} halts at the water's edge — an "
                        f"enemy fleet holds the water between him and "
                        f"{ctx.target_location}, and no victory ashore puts "
                        f"boats under an army.")
                    print(f"[ATTACK MOVEMENT] NV-9 naval halt: {ctx.marshal.name} stays at {ctx.marshal.location}")
                else:
                    print(f"[ATTACK MOVEMENT] MOVING {ctx.marshal.name}: {ctx.marshal.location} -> {ctx.target_location}")
                    _advance_from = ctx.marshal.location  # S14E-X133: the pay is read off the province left
                    ctx.marshal.move_to(ctx.target_location)
                    # S14E-X225 (S14f p3): an advance into a capital (or out of
                    # one) moves the pair's STORED score - the siege component.
                    # The main attack records its battle (and stamps) BEFORE
                    # this advance; the charge's and the auto-kill's advances
                    # come before their pipeline's step 8, which stamps after.
                    from backend.game_logic.diplomacy import recalculate_war_scores_for_march
                    recalculate_war_scores_for_march(
                        ctx.world, ctx.marshal, _advance_from, ctx.target_location)
                    ctx.advanced_to = ctx.target_location  # DDB-37
                    # Movement attrition on post-battle advance (Phase 6.2.F)
                    ctx.attrition_info = self._executor._calculate_movement_attrition(ctx.marshal, ctx.target_location, ctx.world)
                    # LV-11 (row EP F2): the report's strength line and the
                    # diorama's lead card are LOCKED at the battle figure
                    # (CO-5 — the war score reads it). The advance bleeds
                    # a further slice, mentioned only inside the prose, so
                    # the next diorama opened him ~300 men lighter than the
                    # last one closed. Recorded here, shown beside the
                    # locked figure below; the lock point does not move.
                    ctx.advance_losses = int(ctx.attrition_info.get("total_losses", 0) or 0)
                    if defender_fled and victor != ctx.marshal.name:
                        movement_msg = f" {ctx.enemy_marshal.name} retreats! {ctx.marshal.name} pursues into {ctx.target_location}."
                    else:
                        movement_msg = f" {ctx.marshal.name} advances into {ctx.target_location}."
                    if ctx.attrition_info["total_losses"] > 0:
                        march_note = f" ({ctx.attrition_info['total_losses']:,} lost to march"
                        if ctx.attrition_info.get("depot_bonus"):
                            march_note += " — forward supply lines reduce losses"
                        march_note += ")"
                        movement_msg += march_note
                    # S14E-X133: an advance onto allied soil says the campaign pay now drawn ('' for the AI and home soil).
                    from backend.commands.movement_executor import campaign_pay_clause, front_clause
                    movement_msg += campaign_pay_clause(ctx.world, ctx.marshal, ctx.target_location, _advance_from)
                    # S14G-X29: ... and the front the advance is.
                    movement_msg += front_clause(ctx.world, ctx.marshal, ctx.target_location)
            else:
                print("[ATTACK MOVEMENT] Already at target location, no move needed")
        else:
            print(f"[ATTACK MOVEMENT] NOT moving: can_advance={can_advance}, strength={ctx.marshal.strength}")

        # Check if territory can be captured
        # Use target_location (the region) not resolved_target (which might be marshal name)
        # ARTILLERY: Skip capture for artillery attacking from adjacent (no advance = no capture)
        ctx.target_region = ctx.world.get_region(ctx.target_location)
        # WO-31 (slice 17): a HOLD sortie fights from its own position and
        # never advances (`_current_sortie` above) — so, like the artillery
        # arm beside it, it does not TAKE the ground either. A province is
        # taken by the army that stands on it. Decided at build; the
        # alternative (the flip as the spoils of a won sally) is recorded
        # and rejected in the module-level "Frontier Halts the Charge" block.
        sortie_stands_off = bool(
            getattr(self._executor, '_current_sortie', False) and ctx.marshal.location != ctx.target_location)
        if (ctx.target_region and ctx.target_region.controller != ctx.marshal.nation
                and not is_artillery_no_advance and not sortie_stands_off):
            # Find all remaining defenders (marshals from nations other than attacker)
            # NOTE: This check happens AFTER forced retreats, so fled defenders aren't counted
            ctx.remaining_defenders = [
                m for m in ctx.world.marshals.values()
                if m.location == ctx.target_location and m.strength > 0 and m.nation != ctx.marshal.nation
                and ctx.world.is_at_war(ctx.marshal.nation, m.nation)
            ]

            print(f"[CONQUEST CHECK] target_location={ctx.target_location}, controller={ctx.target_region.controller}")
            print(f"[CONQUEST CHECK] remaining_defenders={[m.name for m in ctx.remaining_defenders]}")

            if ctx.pursuit_block is not None and not ctx.remaining_defenders:
                # PT-F1: no transfer. The ally arm advanced as liberator;
                # the neutral arm halted at the frontier above. The player
                # may still choose the war — the pin-15 dialogue, never a
                # silent annexation.
                if not pursuit_halted:
                    ctx.conquest_msg = ctx.pursuit_block["message"]
                # PC15-D1(c): never staged for a jealousy-autonomous attack
                # (see the auto-bombardment site above — same rule).
                if (ctx.pursuit_block["arm"] == "neutral"
                        and ctx.marshal.nation == ctx.world.player_nation
                        and can_advance and ctx.marshal.strength > 0
                        and not _attack_is_unordered(ctx.command)):
                    # T0-C (CMDFEEL-9): no card while a bar stands.
                    ctx.staged_war_purpose, _clause = self._stage_or_bar_war_purpose(
                        ctx.world, ctx.marshal.nation, ctx.pursuit_block)
                    ctx.conquest_msg += _clause
            # RS-3: the garrison still fights — the province is not taken by
            # a field win (the works line already printed if the victor was
            # halted outside; a co-located victor hears it here).
            elif not ctx.remaining_defenders and works_line:
                if works_line not in movement_msg:
                    ctx.conquest_msg = works_line
            # If no defenders left, attempt capture (may start occupation if fortified)
            elif not ctx.remaining_defenders:
                conquest_from = ctx.target_region.controller or ""
                _garrison_before = int(ctx.target_region.garrison_strength or 0)
                ctx.capture_result = self._attempt_region_capture(
                    ctx.marshal, ctx.target_location, ctx.world, ctx.game_state, had_garrison=True)
                if ctx.capture_result["captured"]:
                    ctx.conquered = True
                    # S14G-1: a liberation is said as one (the line names whose
                    # capital it is and that it went back; no question follows).
                    ctx.conquest_msg = self._capture_words(
                        ctx.capture_result,
                        f" {ctx.target_location} has been captured by {ctx.marshal.nation}!")
                    # EG-X5: the works the field win walked into, named.
                    from backend.game_logic.garrison_report import capture_garrison_line
                    ctx.capture_note = capture_garrison_line(
                        ctx.world, ctx.target_location, _garrison_before, conquest_from)
                    if ctx.capture_note:
                        ctx.conquest_msg += f" {ctx.capture_note}"
                elif ctx.capture_result["occupation_started"]:
                    ctx.conquest_msg = f" {ctx.capture_result['message']}"
        elif (sortie_stands_off and ctx.target_region
              and ctx.target_region.controller != ctx.marshal.nation
              and can_advance and ctx.marshal.strength > 0):
            # WO-31: the sally won the field. Say what that does and does
            # not buy — shown = applied.
            _sortie_remaining = [
                m for m in ctx.world.marshals.values()
                if m.location == ctx.target_location and m.strength > 0
                and m.nation != ctx.marshal.nation
                and ctx.world.is_at_war(ctx.marshal.nation, m.nation)
            ]
            if not _sortie_remaining and ctx.pursuit_block is not None:
                # Review round: on a third party's soil "the army that
                # stands on it" would take nothing either (PT-F1) — say
                # the true reason, in the reckless copy's own words.
                ctx.conquest_msg = (
                    f" {ctx.target_location} remains {ctx.pursuit_block['owner']}'s "
                    f"soil — the sally was against the enemy standing on "
                    f"it, not the province.")
            elif not _sortie_remaining:
                ctx.conquest_msg = (
                    f" {ctx.marshal.name}'s sally clears {ctx.target_location} but "
                    f"does not hold it — a province is taken by the army "
                    f"that stands on it.")

        # S14G-20: the retreat and the advance have moved men - the player's
        # own fog follows them (the march's own refresh, below the battle's).
        self._refresh_sight_after_attack(ctx)

        # Build message with flanking info if applicable
        flanking_prefix = ""
        if ctx.flanking_message:
            flanking_prefix = f"\n{ctx.flanking_message}\n"

        # R1 Pipeline: centralized vindication + authority + coalition
        atk_pip_outcome = ctx.battle_result.get("outcome", "")
        atk_pip_won = "attacker" in atk_pip_outcome and "victory" in atk_pip_outcome
        def_pip_won = "defender" in atk_pip_outcome and "victory" in atk_pip_outcome
        atk_pip_cas = int(ctx.battle_result.get("attacker", {}).get("casualties", 0))
        def_pip_cas = int(ctx.battle_result.get("defender", {}).get("casualties", 0))

        ctx.pipeline_out = self._post_combat_pipeline({
            'attacker': ctx.marshal,
            'defender': ctx.enemy_marshal,
            'rng': ctx.battle_rng,  # WS-11
            'defender_nation': ctx.enemy_marshal.nation,
            'battle_region': ctx.target_location,
            'outcome': atk_pip_outcome,
            'attacker_won': atk_pip_won,
            'defender_won': def_pip_won,
            'attacker_casualties': atk_pip_cas,
            'defender_casualties': def_pip_cas,
            'pre_battle_attacker_strength': ctx.pre_battle_attacker_strength,
            'pre_battle_defender_strength': ctx.pre_battle_defender_strength,
            # WS-13: the men each side put on the field, at the muster
            **dict(zip(('field_attacker_strength', 'field_defender_strength'),
                       _the_committed_men(ctx))),
            'battle_result': ctx.battle_result,
            'conquered': ctx.conquered,
            # S14G-1: the capture ran above; its result says whether it
            # handed the ground back (no "captured an enemy capital" alarm).
            'liberated': bool((ctx.capture_result or {}).get('liberated_to')),
            # NP-V: the per-side Presence verdict, computed above on the
            # true battle rosters BEFORE the victor advances (the Shadow
            # and the aura must share one audience).
            'attacker_sovereign_present': ctx._atk_sovereign,
            'defender_sovereign_present': ctx._def_sovereign,
            # Skip steps already handled inline by _execute_attack
            'skip_coordination_clear': True,
            'skip_log_battle_event': True,
            'skip_combat_notifications': True,
            'skip_intel_update': True,
            'skip_war_damage': True,
            'skip_idle_reset': True,
            'skip_cannon_fire_record': True,
            'skip_diplo_record': True,
            'skip_last_combat_result': True,
            'skip_relationships': True,
            'skip_exhaustion': True,
        }, ctx.world)

        vindication_msg = ctx.pipeline_out.get('vindication_msg', '')
        vindication_result = ctx.pipeline_out.get('vindication_result')
        # EC-W3: the materiel bill line (both sides' losses named)
        materiel_msg = ctx.pipeline_out.get('materiel_msg', '')
        # DDB-42 (Pre-Deploy S13b part 2): the alarm this battle added to
        # OUR slot, named with its reasons (the threat rows it wrote).
        alarm_msg = self._alarm_line(ctx.world, getattr(ctx, "_threat_rows_before", None))
        # NP-V: the Emperor's own prestige, said out loud (review lens 7:
        # an emperor-led defeat moved authority silently and read exactly
        # like one of Ney's).
        sovereign_prestige_msg = ctx.pipeline_out.get('sovereign_prestige_msg', '')

        # Build auto-bombardment preamble (Session 68) — prepended before combat description
        auto_bombard_preamble = ""
        if ctx.auto_bombardment_messages:
            auto_bombard_preamble = "\n".join(ctx.auto_bombardment_messages) + "\n\n"

        # Build final message with optional drill cancellation prefix, counter-punch, cavalry charge, and covering
        # SR-2e AAR-10: a reinforcer whose order stood through the battle
        # (and the withdrawal and rout blocks above) is told what resumes.
        kept_order_msg = ""
        for _kept_name in ctx._kept_order_names:
            _km = ctx.world.marshals.get(_kept_name)
            _ko = getattr(_km, "strategic_order", None) if _km else None
            if _km is None or _ko is None or getattr(_km, "strength", 0) <= 0:
                continue
            from backend.commands.strategic import kept_order_line
            kept_order_msg += "\n" + kept_order_line(_km, _ko)
        # DDB-13 (Pre-Deploy S13b part 2): the materiel bill rides directly
        # under the battle's own lines, first among the riders (it was said
        # last, below the conquest and the retreats — the sea #7 read the
        # treasury fall from 169 to -256 only at turn end).
        battle_message = ctx.counter_punch_message + ctx.cavalry_charge_message + ctx.covering_message + flanking_prefix + auto_bombard_preamble + ctx.battle_result["description"] + materiel_msg + ctx.destroyed_msg + movement_msg + ctx.conquest_msg + vindication_msg + alarm_msg + sovereign_prestige_msg + ctx.forced_retreat_msg + kept_order_msg
        if ctx.drill_cancelled_message:
            battle_message = ctx.drill_cancelled_message + battle_message
        # W6-4: the muster block rides every resolved player attack —
        # prepended compact (favorable odds resolve straight through; a
        # confirmed re-issue still shows who mustered and why).
        if ctx.muster_preview is not None:
            # DDB-R2 (2): the muster riding a result teaches the free preview.
            battle_message = (self._format_muster_lines(ctx.muster_preview)
                              + "\n" + what_if_line(ctx.marshal, ctx.muster_foe or ctx.enemy_marshal)
                              + "\n\n" + battle_message)

        # W6-2 Dynamic Battle Naming: battle_name was composed once above
        # (right before the diplo record) — reused here for the result/event.

        ctx.result = {
            "success": True,
            "message": battle_message,
            "battle_name": ctx.battle_name,
            "events": [{
                "type": "battle",
                "battle_name": ctx.battle_name,
                # Session UI-5: where it was fought — the enemy phase's
                # "⌖ <place>" link pans the map there (display only; the
                # auto-kill event above has carried it since ER-1).
                "location": getattr(ctx, "battle_region_name", "") or "",
                "attacker": ctx.battle_result["attacker"],
                "defender": ctx.battle_result["defender"],
                # Side nations so the enemy-phase dialog can color the outcome
                # by WHO WON (the victor's side), not a hardcoded roster guess.
                "attacker_nation": ctx.battle_result.get("attacker_nation", ""),
                "defender_nation": ctx.battle_result.get("defender_nation", ""),
                "outcome": ctx.battle_result["outcome"],
                "victor": ctx.battle_result["victor"],
                "enemy_destroyed": ctx.enemy_destroyed,
                "region_conquered": ctx.conquered,
                # IQ-2: present only for a real transfer (the client's
                # `_taken_from_player` reads it; absent = the old render).
                **({"captured_from": conquest_from}
                   if ctx.conquered and conquest_from else {}),
                # S14G-1: a liberation names the court it was handed to.
                **({"liberated_to": ctx.capture_result["liberated_to"],
                    # S14G-X10: the court's printed name beside the key.
                    "liberated_to_name": ctx.capture_result.get("liberated_to_name", "")}
                   if ctx.conquered and (ctx.capture_result or {}).get("liberated_to") else {}),
                # PC-1 (quiet-France played campaign, Aug 3 2026): this was
                # `resolved_target`, which is only a REGION when the attacker
                # named a region. `resolved_target` is reassigned to a region
                # solely in the fuzzy-region branch (~:3374); when the target
                # is a marshal, the `enemy_by_name` branch takes
                # `target_location = enemy_by_name.location` (~:3425) and
                # leaves `resolved_target` holding the MAN's name. The enemy
                # AI always targets marshals by name, so every AI conquest
                # shipped the wrong noun: measured 8 of 8 conquest events in
                # a 42-turn campaign carried "Ney" / "Deroy" / "Massena" /
                # "Paget" here, and both clients render it as a capture —
                # `enemy_phase_dialog.gd:291` and `main.gd:1977-1978` print
                # "⚑ Ney captured! ⚑" when a PROVINCE fell. The comment at
                # ~:5114 already warned against exactly this substitution.
                "region_name": ctx.target_location if ctx.conquered else None,
                # DDB-37: the victor's advance, as a field.
                "advanced_to": getattr(ctx, "advanced_to", None),
                "flanking_bonus": ctx.flanking_bonus,
                "flanking_origins": list(ctx.flanking_info["unique_origins"]) if ctx.flanking_info["unique_origins"] else [],
                "vindication": vindication_result,
                "attacker_forced_retreat": ctx.battle_result.get("attacker", {}).get("forced_retreat", False),
                "defender_forced_retreat": ctx.battle_result.get("defender", {}).get("forced_retreat", False),
                "cavalry_terrain_message": ctx.battle_result.get("cavalry_terrain_message"),
                # Fort degradation (for enemy phase dialog display)
                "fortification_degraded": ctx.battle_result.get("fortification_degraded", False),
                "fortification_old": ctx.battle_result.get("fortification_old", 0),
                "fortification_new": ctx.battle_result.get("fortification_new", 0),
            }],
            "new_state": ctx.game_state
        }
        return _NEXT_STAGE

    def _attack_compose_result(self, ctx: AttackContext):
        """Stage 18 of `_execute_attack`: The battle diorama and the result's riders (muster, last stand, overwatch)."""
        from backend.game_logic import jealousy as _jealousy
        from backend.game_logic import battle_day as _battle_day
        from backend.game_logic.battle_diorama import build_battle_diorama
        # Row BA (BA-3): a great battle the player is party to that does not
        # decide the day opens one (or carries an open one on, or closes it);
        # None for every other battle — the tableau then carries no `day`.
        # FUN-B2: a battle fought on the field is the whole day — it opens none.
        self._field_guard_recoil(ctx)
        _day_block = self._after_the_battle_no_day_on_the_field(ctx)
        # BA5-X1: our lead held a day when this battle began and has advanced
        # off its ground — that day ends now, and this battle's message says so.
        _left_day = _battle_day.his_first_day_ends(ctx)
        if _left_day and isinstance(ctx.result, dict):
            ctx.result["message"] = f"{ctx.result.get('message', '')}\n{_left_day}"
        # ════════════════════════════════════════════════════════════
        # BD (Battle Diorama): the self-contained tableau payload — one
        # builder for the solo and coordinated paths, fog-gated inside.
        # Rides BOTH surfaces: the top-level result field (the player's
        # own command response, whitelisted in main.py) and the battle
        # event (the enemy-phase transport, filtered with the action).
        # ════════════════════════════════════════════════════════════
        _iq5_faith_captions = (
            self._faith_captions(ctx.world, ctx.marshal, ctx.enemy_marshal, ctx._iq5_faith)
            if (ctx._iq5_faith and self.TRUST_NAMES_ITS_PRICE) else None)
        # IQ-5 review (E + F): the diorama's contingents read each man's
        # REALISED loss — share + rubble on the coordinated path, a lone
        # destroyed corps' applied loss on the solo path — the figures the
        # ally-loss line, the participant rows and the report print. Copies:
        # `atk_distribution` / `def_distribution` themselves are not touched.
        _bd_atk_dist, _bd_def_dist = ctx.atk_distribution, ctx.def_distribution
        if self.BOTH_SIDES_NAME_THEIR_SCOPE:
            if ctx._iq5_atk_rubble:
                _bd_atk_dist = dict(ctx.atk_distribution)
                for ctx._n, _x in ctx._iq5_atk_rubble.items():
                    _bd_atk_dist[ctx._n] = int(_bd_atk_dist.get(ctx._n, 0) or 0) + int(_x)
            if ctx._iq5_def_rubble:
                _bd_def_dist = dict(ctx.def_distribution)
                for ctx._n, _x in ctx._iq5_def_rubble.items():
                    _bd_def_dist[ctx._n] = int(_bd_def_dist.get(ctx._n, 0) or 0) + int(_x)
            if not ctx.atk_distribution and ctx.marshal.name in ctx._iq5_solo_applied:
                _bd_atk_dist = {ctx.marshal.name: int(ctx._iq5_solo_applied[ctx.marshal.name])}
            if not ctx.def_distribution and ctx.enemy_marshal.name in ctx._iq5_solo_applied:
                _bd_def_dist = {ctx.enemy_marshal.name:
                                int(ctx._iq5_solo_applied[ctx.enemy_marshal.name])}
        _bd_payload = build_battle_diorama(
            world=ctx.world, attacker=ctx.marshal, defender=ctx.enemy_marshal,
            battle_result=ctx.battle_result, battle_region=ctx.battle_region_name,
            atk_participants=ctx.atk_participants,
            def_participants=ctx.def_participants,
            pre_strengths=ctx._bd_pre_strengths,
            atk_distribution=_bd_atk_dist,
            def_distribution=_bd_def_dist,
            attacker_reinforcements=ctx.attacker_reinforcements,
            defender_reinforcements=ctx.defender_reinforcements,
            region_conquered=ctx.conquered,
            total_engaged=ctx.total_engaged_strength,
            # PT-D2 muster-promise parity: every WILL JOIN name renders
            # with SOME status even when the resolve ladder dropped him.
            muster_rows=(ctx.muster_preview or {}).get("rows"),
            # IQ-5 R11: the optional `faith` caption — passed only when
            # there is one, so the call is unchanged otherwise.
            **({"faith": _iq5_faith_captions} if _iq5_faith_captions else {}),
            # S14G-X10: the court the capture handed the ground back to,
            # read off the battle event (passed only for a liberation).
            **({"liberated_to": ctx.result["events"][0]["liberated_to"]}
               if ctx.result["events"][0].get("liberated_to") else {}),
            # Row BA (BA-1): the executor's extras for the battle in acts.
            script_facts=battle_script_facts(ctx),
        )
        if _bd_payload:
            # LV-11 (row EP F2): the lead card shows the advance's toll
            # beside its locked figure. The payload is built BEFORE the
            # advance (its figures are the battle's), so the stamp is
            # applied here, on the lead's own contingent, once the advance
            # has run. Shape-agnostic: any contingent dict marked lead and
            # named for the attacker takes it.
            if ctx.advance_losses > 0:
                _stack = [_bd_payload]
                while _stack:
                    _node = _stack.pop()
                    if isinstance(_node, dict):
                        if (_node.get("lead") is True
                                and _node.get("name") == ctx.marshal.name
                                and "remaining" in _node):
                            _node["advance_losses"] = int(ctx.advance_losses)
                            _node["after_advance"] = int(
                                max(0, int(_node.get("remaining", 0)) - int(ctx.advance_losses)))
                        _stack.extend(_node.values())
                    elif isinstance(_node, list):
                        _stack.extend(_node)
            if _day_block is not None:
                _bd_payload["day"] = _day_block
            # BA-5: what told, under the battle's own headline ("" for a
            # battle we led no side of, and on a day's own table, whose lines
            # say it clash by clash)
            _told_line = _battle_day.the_verdicts_line(ctx, _day_block)
            if _told_line:
                _bd_payload["verdict_told"] = _told_line
            # Row PW "Plain Words": WHY the battle went as it did, with its
            # numbers (the men, the largest advantages, the dice) — a list of
            # plain clauses for the table's hover and the log's "Why:" line.
            _why = _battle_day.the_whys(ctx)
            if _why:
                _bd_payload["why"] = _why
            if _battle_day.speaks_plainly():
                _bd_payload["plain"] = True   # the table's own captions follow (the dice lines)
            _bd_payload.update(self._field_on_the_table(ctx))   # FUN-B1: the field's hours
            self._field_says(ctx, _bd_payload)                  # FUN-B3: one men figure; a day lost says how
            ctx.result["battle_diorama"] = _bd_payload
            ctx.result["events"][0]["diorama"] = _bd_payload

        # Phase 6.1: Pass cavalry terrain message through as separate field
        # so Godot can display it in structured UI (not just embedded in description text)
        if ctx.battle_result.get("cavalry_terrain_message"):
            ctx.result["cavalry_terrain_message"] = ctx.battle_result["cavalry_terrain_message"]

        # W6-4: structured muster block rides the result for UI rendering.
        if ctx.muster_preview is not None:
            ctx.result["muster_preview"] = ctx.muster_preview

        # W6-7: a cornered PLAYER marshal's last-stand choice surfaces
        # synchronously on this response (the enemy-phase path reaches the
        # player via the stored marshal.pending_interrupt + typed answers).
        for _fate_m in (ctx.marshal, ctx.enemy_marshal):
            _fate_pi = getattr(_fate_m, "pending_interrupt", None)
            if (_fate_pi
                    and _fate_pi.get("interrupt_type") == "last_stand"
                    and _fate_m.nation == ctx.world.player_nation):
                ctx.result["pending_interrupt"] = _fate_pi
                ctx.result["requires_input"] = True
                break

        # Berthier's After-Action Report
        if ctx.battle_result.get("battle_report"):
            ctx.result["battle_report"] = ctx.battle_result["battle_report"]
            # LV-11 (row EP F2): the advance's toll beside the locked figure
            # — "22,181 → 21,863 after the advance". Display only; the
            # casualty figures the war score reads are untouched.
            _cs = ctx.result["battle_report"].get("casualty_summary")
            if isinstance(_cs, dict) and ctx.advance_losses > 0:
                _cs["attacker_advance_losses"] = int(ctx.advance_losses)
                _cs["attacker_after_advance"] = int(
                    max(0, int(_cs.get("attacker_remaining", 0)) - int(ctx.advance_losses)))
            # W6-6: the enemy commander's line rides the report.
            if ctx.battle_result.get("enemy_voice"):
                ctx.result["battle_report"]["enemy_voice"] = ctx.battle_result["enemy_voice"]
            # Marshal Voice Tier 1: so does the player's own commander's.
            if ctx.battle_result.get("marshal_voice"):
                ctx.result["battle_report"]["marshal_voice"] = ctx.battle_result["marshal_voice"]
            # Row IC, Session 4 (IC-13): and who said each, for his portrait.
            for _voice_key in ("enemy_voice_by", "marshal_voice_by"):
                if isinstance(ctx.battle_result.get(_voice_key), dict):
                    ctx.result["battle_report"][_voice_key] = dict(ctx.battle_result[_voice_key])
            # §0.6.8 item 4c: a victory that raised the winner's reward
            # expectation says so in the report at the moment it happens,
            # not just in tomorrow's dispatch.
            #
            # F4 "The fuse is longer" (ENDGAME_PLAN §1 F4, Sept 24 2026):
            # the rise itself is DECIDED here — the one post-combat tail
            # every attack passes through, the player's and the AI's alike
            # (GR5). The LEAD of the winning side (never a reinforcer —
            # `marshal` / `enemy_marshal` are the principals; participants
            # have their own loop above), on a DECISIVE victory
            # (`dotation.is_decisive_victory`: the beaten corps broken,
            # destroyed or its commander taken, or the war score's own
            # decisive exchange), through `dotation.raise_expectation`,
            # which owns the first-turn floor, the cooldown and the cap.
            # Garrison assaults return before this tail, so a stomp raises
            # nothing — the exemption the glory ladder keeps (CA8-19).
            # With the lever down the pre-F4 reading stands: a battles_won
            # DELTA against the pre-combat snapshot (decisive outcomes,
            # tactical coordination wins and destruction-sweep kills all
            # land there regardless of which seam did the increment).
            # The note is player-only and display-only (Golden Rule 6).
            from backend.game_logic.dotation import (
                get_expectation, get_satisfaction, is_decisive_victory,
                is_dotation_world, raise_expectation, restate_reward_notice,
            )
            if is_dotation_world(ctx.world):
                _rise_winner = None
                _rise_prev = 0
                _f4_outcome = str(ctx.battle_result.get("raw_outcome")
                                  or ctx.battle_result.get("outcome") or "")
                _f4_atk = int(ctx.battle_result.get(
                    "attacker_raw_casualties",
                    ctx.battle_result.get("attacker_casualties", 0)) or 0)
                _f4_def = int(ctx.battle_result.get(
                    "defender_raw_casualties",
                    ctx.battle_result.get("defender_casualties", 0)) or 0)
                _f4_lead, _f4_loser = None, None
                _f4_won_cas, _f4_lost_cas = 0, 0
                if _f4_outcome in ("attacker_victory",
                                   "attacker_tactical_victory"):
                    _f4_lead, _f4_loser = ctx.marshal, ctx.enemy_marshal
                    _f4_won_cas, _f4_lost_cas = _f4_atk, _f4_def
                elif _f4_outcome in ("defender_victory",
                                     "defender_tactical_victory"):
                    _f4_lead, _f4_loser = ctx.enemy_marshal, ctx.marshal
                    _f4_won_cas, _f4_lost_cas = _f4_def, _f4_atk
                if (_f4_lead is not None
                        and is_decisive_victory(
                            _f4_outcome, _f4_won_cas, _f4_lost_cas,
                            loser=_f4_loser)):
                    _rise_prev = get_expectation(_f4_lead)
                    if raise_expectation(_f4_lead, ctx.world,
                                         "decisive victory"):
                        _rise_winner = _f4_lead
                if (_rise_winner is not None
                        and _rise_winner.nation == ctx.world.player_nation):
                    _exp_now = get_expectation(_rise_winner)
                    if _exp_now > _rise_prev:
                        ctx.result["battle_report"]["expectation_note"] = (
                            f"Victory raises {marshal_title(ctx.world, _rise_winner.name)}'s "
                            f"expectation of reward — he now looks for "
                            f"{_exp_now}g/turn (holds "
                            f"{get_satisfaction(_rise_winner, ctx.world)}g).")
                        # UX23-A: a victory is the one thing that raises an
                        # expectation MID-TURN, and the reward rail was
                        # reconciled only at the turn boundary — so a standing
                        # row went on quoting the pre-victory price. That was
                        # merely stale prose until the same figure landed on a
                        # button that spends an administrative action.
                        # Measured before this line existed: the row said
                        # "Grant rente — 120g/turn" and the treasury paid 180.
                        # Re-states an EXISTING row only; opening one belongs
                        # to the per-turn pass, which owns the grace clock.
                        restate_reward_notice(ctx.world, _rise_winner)

            # HC-2 "The Butcher's Ledger Speaks" (gate §3): past the dead
            # threshold the report closes on the war's running cost —
            # stateless, player side only, the expectation_note pattern.
            from backend.game_logic.battle_report import (
                compose_campaign_cost_note,
            )
            _hc2_own = None
            _hc2_foe = None
            if ctx.marshal is not None and ctx.marshal.nation == ctx.world.player_nation:
                _hc2_own, _hc2_foe = ctx.marshal, ctx.enemy_marshal
            elif (ctx.enemy_marshal is not None
                    and ctx.enemy_marshal.nation == ctx.world.player_nation):
                _hc2_own, _hc2_foe = ctx.enemy_marshal, ctx.marshal
            if _hc2_own is not None and _hc2_foe is not None:
                _hc2_note = compose_campaign_cost_note(
                    ctx.world, _hc2_own.nation, _hc2_foe.nation)
                if _hc2_note:
                    ctx.result["battle_report"]["campaign_cost_note"] = _hc2_note

        # Jealousy v3.2 (spec §11): Berthier notes jealous conduct on the
        # field — display-only rider on the battle report (GR6), player
        # marshals only. Mirrors the expectation_note glue above.
        #
        # A7 (CA9 row 3): the settled arm is driven by the resolver's own
        # records instead of the `jealousy_surge_turns` heuristic, and the
        # composer is shared with the two battle paths that never had a note
        # at all (the glorious charge and the reckless auto-charge).
        _jl_note, _jl_reported = _jealousy.compose_battle_jealousy_note(
            ctx.world, (ctx.marshal, ctx.enemy_marshal), ctx._jl_resolutions)
        if _jl_note and isinstance(ctx.result.get("battle_report"), dict):
            ctx.result["battle_report"]["jealousy_note"] = _jl_note
        else:
            # No battle report to write on — the note was never delivered,
            # so the men it would have named are owed their bullet.
            _jl_reported = []
        _jealousy.emit_unreported_resolutions(
            ctx.world, ctx._jl_resolutions, _jl_reported)

        # IQ-5 R9 (PR-X3): trust's price named where it is paid — composed
        # here for EVERY caller of this seam (player, AI, strategic,
        # autonomous; attacker or defender), from the resolve-time records
        # of non-lead participants whose trust factor applied. Absent when
        # empty (GR6 display-only).
        if (ctx._iq5_faith and self.TRUST_NAMES_ITS_PRICE
                and isinstance(ctx.result.get("battle_report"), dict)):
            _trust_note = self._compose_trust_note(
                ctx.world, ctx.marshal, ctx.enemy_marshal, ctx._iq5_faith)
            if _trust_note:
                ctx.result["battle_report"]["trust_note"] = _trust_note
        # EG-X5: the capture after the field win names the works it took.
        if (getattr(ctx, "capture_note", "")
                and isinstance(ctx.result.get("battle_report"), dict)):
            # S14G-1 / S14G-D1 (Pre-Deploy S14h part 1): the report said
            # "Munich falls to Lannes." over a province handed back to Bavaria
            # (the driven CMD-H arm, turn 6) - the capture's one sentence
            # leads here too (`_capture_words`).
            ctx.result["battle_report"]["capture_note"] = (
                self._capture_words(
                    ctx.capture_result,
                    f" {ctx.target_location} falls to "
                    f"{humanize_entity_name(ctx.marshal.name)}.").strip()
                + f" {ctx.capture_note}")

        # Auto-bombardment data (Session 68): pass through for Godot display
        if ctx.auto_bombardment_results:
            ctx.result["auto_bombardment"] = True
            ctx.result["auto_bombardment_results"] = [
                r.get("bombardment_result", {}) for r in ctx.auto_bombardment_results
            ]
            ctx.result["support_bombardment_total_damage"] = int(ctx.support_bombardment_total_damage)

        # Overwatch data (Session 68): pass through for battle report
        if ctx.overwatch_count > 0:
            ctx.result["overwatch_count"] = int(ctx.overwatch_count)
            ctx.result["overwatch_penalty_pct"] = int(ctx.overwatch_count * 3)

        # Coordination preview removed — narrative observation only (Gate 4).
        return _NEXT_STAGE

    def _attack_tutorial_and_casualty_lines(self, ctx: AttackContext):
        """Stage 19 of `_execute_attack`: The coordination tutorial, IQ-5 / CA8-1 / CO-6 casualty lines, the capture choice."""
        # ════════════════════════════════════════════════════════════
        # FIRST-TIME COORDINATION TUTORIAL (Session 66)
        # Fires ONCE per campaign when player's marshals achieve combined arms.
        # ════════════════════════════════════════════════════════════
        if (not ctx.world.coordination_tutorial_shown
                and ctx.attacker_coord.get("type_count", 0) >= 2
                and ctx.marshal.nation == ctx.world.player_nation):
            ctx.world.coordination_tutorial_shown = True
            ctx.result["coordination_tutorial"] = {
                "title": "BERTHIER'S REPORT",
                "message": (
                    '"Sire, our marshals fight as one corps for the first time! '
                    'The combined arms of infantry and cavalry proved decisive."'
                ),
                "tip": (
                    "Position different unit types together for combined arms bonuses. "
                    "Coordination improves with strong relationships between marshals."
                ),
                "warning": (
                    "When marshals coordinate, casualties are shared. "
                    "All friendly marshals in a battle region take proportional "
                    "damage — even those not directly targeted."
                ),
            }

        # Reinforcement notification messages (Session 65/66)
        #
        # IQ-5 review (C): every NAME in this block goes through `_rn` —
        # humanised with BOTH_SIDES_NAME_THEIR_SCOPE up, the identity with it
        # down (so the lever-down block is 720597da's, byte for byte). The
        # first cut humanised the arrival line alone, so the next line said
        # "committed (ArchdukeJohn)", every no-show arm said "ArchdukeJohn
        # could not reach…", and a co-located Archduke's loss line read
        # "ArchdukeCharles's supporting ally lost…" (R7). The RAW lists —
        # `arrived_names`, `def_arrived`, `_atk_loss_names`, `_def_loss_names`
        # — key the distribution lookups and the dedupes and never pass
        # through `_rn`; the prose lists (`_atk_named`, `_def_named`) are
        # built beside them.
        from backend.game_logic.battle_report import _join_names
        _rn = self._reinf_name
        reinf_messages = []
        ctx.arrived_names = []
        for r in ctx.attacker_reinforcements:
            if r.get("arrived"):
                if r.get("day_ended"):
                    # FUN-B5 (the press): he marched, and the field's day ended
                    # before his hour — the end screen says "Did not come"
                    reinf_messages.append(
                        f"{_rn(r['marshal'])} marched to support {_rn(ctx.marshal.name)}, "
                        f"but the day ended before he came up.")
                else:
                    reinf_messages.append(
                        f"{_rn(r['marshal'])}'s forces arrived to reinforce "
                        f"{_rn(ctx.marshal.name)}!")
                ctx.arrived_names.append(r["marshal"])
            else:
                reason = r.get("reason", "unknown")
                _who = _rn(r["marshal"])
                if reason == "literal_personality":
                    friendly_reason = f"{_who} awaits explicit orders and did not march to the sound of the guns."
                elif reason == "fate_intervened":
                    friendly_reason = f"{_who} was nearly in position, but fate intervened at the crucial moment."
                elif reason == "eyes_on_a_crown":
                    # MC-1: the post-battle copy must match the muster
                    # preview's honest arm — ambition, not the roads.
                    friendly_reason = (f"{_who} hesitated — the I Corps weighed "
                                       f"its own ambitions and did not march.")
                elif reason == "doctrine_delayed":
                    # SR-7d RV-16: the court's flaw, named — never the roads.
                    # "did not march" is both clients' failure marker (IQ-5);
                    # the doctrine's name is concatenated, not interpolated,
                    # because the IQ-5 census allows only `_who` / `_rn(...)`
                    # as a no-show line's placeholders.
                    _doctrine_name = str(r.get("doctrine") or "the court")
                    friendly_reason = (
                        f"{_who} did not march in time — " + _doctrine_name
                        + "'s orders reached him too late.")
                elif reason == "neutral_soil":
                    # CA9 review round: he did not fail to arrive — he was
                    # STOPPED, by our own peace. Saying "could not reach
                    # the battlefield in time" of a marshal the engine
                    # turned back is the CA9 through-line in new prose.
                    friendly_reason = (
                        f"{_who} halted at the frontier — the "
                        f"field lies on soil we are not at war with, and "
                        f"no order could send him there.")
                elif reason == "grievance_withheld":
                    # A6 (CA9 row 3): the roads were fine. He did not want
                    # to. Naming it is the whole point — the grievance
                    # system's largest consequence was, measurably, its
                    # least visible.
                    friendly_reason = (
                        f"{_who} did not march. His quarrel with "
                        f"{_rn(ctx.marshal.name)} kept him where he stood.")
                elif reason == "hostility_withheld":
                    # PT-D3: he was ordered, and he is openly hostile to
                    # the man he was ordered to save. That is a −20 on his
                    # arrival roll, not weather.
                    friendly_reason = (
                        f"{_who} took his time. He and "
                        f"{_rn(ctx.marshal.name)} are openly at odds, and it "
                        f"showed on the march.")
                else:
                    friendly_reason = f"{_who} could not reach the battlefield in time."
                reinf_messages.append(friendly_reason)

        # CO-6 (Combat Overhaul Phase 2): reinforcement legibility — name the
        # committed effective strength so the player SEES that massing corps
        # adds weight to the clash (the CO-1 additive model, previously
        # invisible). Only when reinforcers actually arrived and contributed.
        #
        # IQ-5 R3 (PR-X2): the names key off CONTRIBUTING participants as
        # well as arrivals. A corps standing on the field beside its lead —
        # the ordinary way to mass a defence, and the case CA8-1's own
        # comment names — never rolls for arrival, so it printed no mass
        # line and its dead appeared only in the diorama. Arrivals first
        # (byte-identical when there is no co-located man), then the
        # co-located contributors (scale > 0, the committed sum's own
        # filter); the loss line names whoever bore a share.
        # Every name in these lines is a PROSE name (`_rn`, review C): the
        # display list `_atk_named` is built beside the raw `arrived_names`,
        # never from it, so the distribution lookups below still key on the
        # roster key (a humanised "Archduke John" finds no share).
        _atk_named = [_rn(_n) for _n in ctx.arrived_names]
        _atk_loss_names = list(ctx.arrived_names)
        if self.BOTH_SIDES_NAME_THEIR_SCOPE:
            for ctx._n in ctx._iq5_atk_contrib:
                if ctx._n not in ctx.arrived_names and _rn(ctx._n) not in _atk_named:
                    _atk_named.append(_rn(ctx._n))
            for ctx._p in ctx.atk_participants:
                if (ctx._p.name != ctx.marshal.name and ctx._p.name not in _atk_loss_names
                        and int(ctx.atk_distribution.get(ctx._p.name, 0) or 0) > 0):
                    _atk_loss_names.append(ctx._p.name)
        _co6_committed = int(getattr(ctx, "_co6_committed_attacker", 0) or 0)
        if _atk_named and _co6_committed > 0:
            _co6_lead = int(getattr(ctx, "_co6_lead_pre_strength", 0) or 0)
            _co6_total = _co6_lead + _co6_committed
            joined = ", ".join(_atk_named)
            if ctx.arrived_names:
                # The arrival line above names the lead, so the CO-6 line
                # keeps its literal, subject-less form (the CA8 census pins
                # it).
                reinf_messages.append(
                    f"Massed effective strength: {_co6_lead:,} (lead) + "
                    f"{_co6_committed:,} committed ({joined}) = {_co6_total:,}.")
            else:
                # IQ-5 review (D): nobody marched in — the stack stood on
                # the field already, and nothing above names whose mass this
                # is. In the enemy phase "His supporting ally lost 1,368
                # men" sat directly above the player's own marshal's lines,
                # so "His" read as Ney while the men were Austrian. Named,
                # mirroring the defender's co-located arm. (Reachable only
                # with BOTH_SIDES_NAME_THEIR_SCOPE up: without it
                # `_atk_named` is the arrivals alone.)
                reinf_messages.append(
                    f"{_rn(ctx.marshal.name)} fought with "
                    f"{_join_names(_atk_named)} beside him — massed effective "
                    f"strength: {_co6_lead:,} (lead) + {_co6_committed:,} "
                    f"committed ({joined}) = {_co6_total:,}.")

        # Aggregate ally casualties (Session 66)
        # IQ-5 review (E): each man's realised battle loss — his distributed
        # share plus the rubble `take_casualties` zeroed (empty with the
        # lever down, so the sum is the pre-IQ-5 share sum).
        if _atk_loss_names and ctx.atk_distribution:
            ally_casualties = sum(
                int(ctx.atk_distribution.get(name, 0) or 0)
                + int(ctx._iq5_atk_rubble.get(name, 0))
                for name in _atk_loss_names)
            if ally_casualties > 0:
                if not ctx.arrived_names:
                    # IQ-5 review (D): the co-located attacker, named.
                    _atk_plural = "allies" if len(_atk_loss_names) > 1 else "ally"
                    reinf_messages.append(
                        f"{_rn(ctx.marshal.name)}'s supporting {_atk_plural} lost "
                        f"{int(ally_casualties):,} men.")
                elif len(_atk_loss_names) == 1:
                    reinf_messages.append(
                        f"His supporting ally lost {int(ally_casualties):,} men.")
                else:
                    reinf_messages.append(
                        f"His supporting allies lost {int(ally_casualties):,} men combined.")

        # ════════════════════════════════════════════════════════════════
        # CA8-1: THE DEFENDING ARMY IS AN ARMY. Mirror of the two lines
        # above, which were both attacker-only with no defender equivalent
        # anywhere in this file. Without them, a battle where the player
        # massed five corps in defence reported his losses as the lead
        # marshal's personal share — `Ney 13` against the campaign log's
        # `197` for the same battle — and never once named the mass that
        # won it. Massing was an invisible dominant strategy: the player
        # could not see it, could not price it against the starvation it
        # causes (the campaign's other headline), and on reading two
        # casualty figures for one battle learned to distrust both.
        # ════════════════════════════════════════════════════════════════
        def_arrived = [r["marshal"] for r in ctx.defender_reinforcements
                       if r.get("arrived")]
        # IQ-5 R3: the defender's co-located stack, mirrored. Review (C):
        # the prose list is built beside the raw `def_arrived`, and the lead
        # is `_rn`-named in BOTH his lines — "Archduke Charles fought with…"
        # is no longer followed by "ArchdukeCharles's supporting ally lost".
        _def_named = [_rn(_n) for _n in def_arrived]
        _def_loss_names = list(def_arrived)
        if self.BOTH_SIDES_NAME_THEIR_SCOPE:
            for ctx._n in ctx._iq5_def_contrib:
                if ctx._n not in def_arrived and _rn(ctx._n) not in _def_named:
                    _def_named.append(_rn(ctx._n))
            for ctx._p in ctx.def_participants:
                if (ctx._p.name != ctx.enemy_marshal.name
                        and ctx._p.name not in _def_loss_names
                        and int(ctx.def_distribution.get(ctx._p.name, 0) or 0) > 0):
                    _def_loss_names.append(ctx._p.name)
        _co6_committed_def = int(getattr(ctx, "_co6_committed_defender", 0) or 0)
        if _def_named and _co6_committed_def > 0:
            _co6_lead_def = int(getattr(ctx, "_co6_lead_pre_strength_def", 0) or 0)
            joined_def = ", ".join(_def_named)
            if def_arrived:
                reinf_messages.append(
                    f"{_rn(ctx.enemy_marshal.name)} was reinforced — massed effective "
                    f"strength: {_co6_lead_def:,} (lead) + {_co6_committed_def:,} "
                    f"committed ({joined_def}) = "
                    f"{_co6_lead_def + _co6_committed_def:,}.")
            else:
                # Nobody marched in: the stack stood there already. "Was
                # reinforced" would be false, so the co-located wording.
                reinf_messages.append(
                    f"{_rn(ctx.enemy_marshal.name)} fought with "
                    f"{_join_names(_def_named)} beside him — massed effective "
                    f"strength: {_co6_lead_def:,} (lead) + {_co6_committed_def:,} "
                    f"committed ({joined_def}) = "
                    f"{_co6_lead_def + _co6_committed_def:,}.")
        if _def_loss_names and ctx.def_distribution:
            # IQ-5 review (E): share + rubble, as the attacker side.
            def_ally_casualties = sum(
                int(ctx.def_distribution.get(name, 0) or 0)
                + int(ctx._iq5_def_rubble.get(name, 0))
                for name in _def_loss_names)
            if def_ally_casualties > 0:
                _plural = "allies" if len(_def_loss_names) > 1 else "ally"
                reinf_messages.append(
                    f"{_rn(ctx.enemy_marshal.name)}'s supporting {_plural} lost "
                    f"{int(def_ally_casualties):,} men.")

        if reinf_messages:
            ctx.result["reinforcement_messages"] = reinf_messages

        # SF-CL-1 "The forecast keeps its word" (October 3, 2026): the
        # resolver's massed effective strength as a STRUCTURED key beside the
        # CO-6 prose — the lead's pre-battle corps plus the committed sum the
        # resolver actually weighed (`_committed_reinforcement_strength` over
        # the men who ARRIVED) — so the forecast ledger can set the muster's
        # "expect about X … up to Y" beside what fought, on the same α-scaled
        # basis the preview priced. Display only; stamped on every coordinated
        # battle (the solo path has no committed sum: the lead IS the mass).
        if THE_REPORT_NAMES_THE_MASSED_STRENGTH and hasattr(ctx, "_co6_lead_pre_strength"):
            _ms_lead = int(getattr(ctx, "_co6_lead_pre_strength", 0) or 0)
            _ms_committed = int(getattr(ctx, "_co6_committed_attacker", 0) or 0)
            ctx.result["massed_strength"] = {
                "lead": _ms_lead,
                "committed": _ms_committed,
                "total": _ms_lead + _ms_committed,
                # The men who ARRIVED (roster keys) — the diorama's contingent
                # list is capped, so the ledger reads the arrivals here.
                "arrived": [str(_n) for _n in (getattr(ctx, "arrived_names", None) or [])],
                # The men the committed sum COUNTED: arrivals plus the corps
                # standing on the field beside the lead (IQ-5 R3's own list —
                # a co-located corps rolls no die and never "arrives").
                "contributors": [str(_n) for _n in (getattr(ctx, "_iq5_atk_contrib", None) or [])],
                # And the shelf: every reinforcer who did not, with the
                # resolver's own reason (the diorama's shelf is capped too).
                "absent": [[str(_r.get("marshal")), str(_r.get("reason") or "unknown")]
                           for _r in (getattr(ctx, "attacker_reinforcements", None) or [])
                           if isinstance(_r, dict) and not _r.get("arrived")],
            }
            # §15.5.7 (row BA, BA-4): the attacker's corps whose weight the last
            # hour cut — with one of them in it the mass sits UNDER the muster's
            # ceiling though every promised corps fought. Only where there is one.
            _ms_late = [str(_n) for _n in (ctx.battle_result.get("last_hour") or [])
                        if _n in ctx.result["massed_strength"]["arrived"]]
            if _ms_late:
                ctx.result["massed_strength"]["last_hour"] = _ms_late

        # Mark as free action for Davout's Counter-Punch
        if ctx.is_counter_punch:
            ctx.result["free_action"] = True
            ctx.result["counter_punch_used"] = True

        # Phase 6.2.E: Flag pending capture choice for popup
        if ctx.world.pending_capture_choice:
            ctx.result["pending_capture_choice"] = True
            ctx.result["capture_data"] = ctx.world.pending_capture_choice
            # IGR-X8: the field-battle conquest (the most common capture)
            # never stated the question in the message — a typed-path player
            # had strictly less information than one clicking. Same priced
            # sentence as the garrison/unopposed routes. Review fix: gated
            # on THIS attack having conquered (like the auto-kill sibling) —
            # a stale pending from an EARLIER marshal's strategic capture
            # must not append "Your forces have taken Tyrol" to an unrelated
            # battle report.
            if (ctx.conquered and ctx.marshal.nation == ctx.world.player_nation
                    and ctx.world.pending_capture_choice.get("stage") != "estate"):
                from backend.models.world_state import capture_choice_prompt
                ctx.result["message"] += capture_choice_prompt(
                    ctx.world.pending_capture_choice)

        # IGR-X8: an AI field-battle conquest rendered a bare " CAPTURED!"
        # in the enemy-phase dialog while garrison/unopposed conquests said
        # "(plundered)"/"(secured)" — the decided choice now rides the event.
        if ctx.conquered and ctx.capture_result and ctx.capture_result.get("capture_choice"):
            ctx.result["events"][0]["capture_choice"] = ctx.capture_result["capture_choice"]
        return _NEXT_STAGE

    def _attack_trust_and_exhaustion(self, ctx: AttackContext):
        """Stage 20 of `_execute_attack`: Reinforcement trust penalties, SR-7d doctrine, exhaustion, Berthier's advisory."""
        # ════════════════════════════════════════════════════════════
        # REINFORCEMENT TRUST PENALTIES (Session 61a)
        # Non-Literal, non-Hostile marshals who fail to arrive lose -3 trust.
        # MC-1 review fix: "eyes_on_a_crown" is exempt like the literal
        # no-march — a by-design character refusal, not a failure to be
        # punished (the gate priced the ability as defiance + arrival only;
        # a silent recurring trust drain was never blessed). A no-show
        # UNDER a written SUPPORT order keeps reason "low_score" and is
        # still docked.
        # ════════════════════════════════════════════════════════════
        # SR-7d DC-3b (DOCTRINES_SPEC §4, RV-7, RV-16): the doctrine-decided
        # arrivals and no-shows, named, and Berthier's "the corps marched apart
        # and arrived together" — composed for every caller of this seam.
        if isinstance(ctx.result.get("battle_report"), dict):
            _dlines = self._doctrine_lines(
                ctx.world, ctx.marshal, ctx.enemy_marshal,
                ctx.attacker_reinforcements, ctx.defender_reinforcements)
            if _dlines:
                ctx.result["battle_report"]["doctrine_lines"] = _dlines

        all_reinforcements = ctx.attacker_reinforcements + ctx.defender_reinforcements
        for reinf_result in all_reinforcements:
            # CA9 review round: `neutral_soil` added. F13 flips a
            # marshal who WAS marching to `arrived: False` because the
            # ENGINE's own diplomatic rule stopped him — docking him -3
            # trust for that is punishing a man for the Emperor's peace
            # treaty. Measured: Soult 70 -> 67 and Davout 85 -> 82 on the
            # Nassau fixture, both with arrival scores ABOVE threshold.
            # A6 (CA9 row 3): `grievance_withheld` is DELIBERATELY absent
            # from this tuple. That reclassification is copy only — before
            # it, the same marshal carried `low_score` and was docked, so
            # leaving him docked keeps the trust arithmetic byte-identical
            # and keeps A6 out of the balance. Whether a sulk should ALSO
            # be exempt is a design question, not a rename, and it belongs
            # with Q1's ratchet ruling. Pinned by
            # `TestA6TrustDockUnchanged`.
            if not reinf_result["arrived"] and reinf_result["reason"] not in (
                    "literal_personality", "fate_intervened",
                    "eyes_on_a_crown", "neutral_soil", "doctrine_delayed"):
                failing = ctx.world.marshals.get(reinf_result["marshal"])
                if failing:
                    # Determine which primary this marshal was trying to reinforce
                    primary_name = (
                        ctx.marshal.name if failing.nation == ctx.marshal.nation
                        else ctx.enemy_marshal.name
                    )
                    ctx.rel = failing.get_relationship(primary_name)
                    if ctx.rel != -2:  # Hostile gets no penalty
                        failing.trust.modify(-3)
                        # FA-N1: the friendly-fire -5 in `_execute_bombardment`
                        # asks; this write never did. The checker refuses a non-player
                        # man, so an AI-side battle stages nothing here.
                        # Slice-9 review R1-4/R2-5: the result dict is a
                        # carrier only when THIS attack is the player's own
                        # command — an enemy-phase action's dict is rendered
                        # by nothing that reads `state`/`redemption_event`,
                        # and a stamped `state` on an AI action is a stray
                        # key on the wire. Staged with no carrier, the
                        # question is latched + written to the world field
                        # and the end-turn hoist re-raises it (R3-2).
                        from backend.commands.disobedience import stage_redemption
                        stage_redemption(
                            ctx.world, failing,
                            result=(ctx.result if ctx.marshal.nation == ctx.world.player_nation
                                    else None))

        # Attach reinforcement data to result for display (N3)
        if ctx.attacker_reinforcements or ctx.defender_reinforcements:
            ctx.result["reinforcement_results"] = {
                "attacker": ctx.attacker_reinforcements,
                "defender": ctx.defender_reinforcements,
            }

        # ════════════════════════════════════════════════════════════
        # EXHAUSTION TRACKING (Phase 3 - Attack Spam Prevention)
        # Increment attack counter AFTER attack, but NOT for counter-punch
        # Counter-punch is reactive, not spam
        # ════════════════════════════════════════════════════════════
        if not ctx.is_counter_punch:
            ctx.marshal.increment_attacks_this_turn()

        # ════════════════════════════════════════════════════════════
        # BERTHIER BOMBARDMENT ADVISORY (Artillery Session 2)
        # Alert when enemy fortifications are crumbling after bombardment
        # ════════════════════════════════════════════════════════════
        if getattr(ctx.marshal, 'artillery', False) and not ctx.enemy_destroyed:
            defender_fort = getattr(ctx.enemy_marshal, 'defense_bonus', 0)
            target_reg = ctx.world.get_region(ctx.target_location)
            has_fort_building = target_reg.has_building("fortification") if target_reg and hasattr(target_reg, 'has_building') else False
            if defender_fort <= 0 and not has_fort_building:
                ctx.result["bombardment_advisory"] = (
                    f"Sire, the enemy fortifications at {ctx.target_location} are crumbling. "
                    f"An infantry assault would now have favorable odds."
                )

        # R3-1(c) (slice-9 review): the post-combat pipeline lowers the
        # ATTACKER's trust too (vindication -5/-1/-2 at step 11) and nothing
        # asked. One stage at the attack's own reply covers every in-pipeline
        # write for the player's man; the checker refuses an AI attacker.
        from backend.commands.disobedience import stage_redemption
        stage_redemption(ctx.world, ctx.marshal, result=ctx.result)

        return self._attach_staged_war_purpose(
            ctx.result, ctx.world, ctx.staged_war_purpose)

    def _execute_form_square(self, command: Dict, game_state: Dict) -> Dict:
        """
        Form square formation — infantry anti-cavalry defense.

        Costs 1 AP. Infantry only. Mutually exclusive with fortify.
        Provides +5% defense, -40% incoming cavalry damage, +50% incoming artillery damage.
        Cancels any active strategic order.
        """
        marshal_name = command.get("marshal")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # Already in square; infantry only (no cavalry, no artillery); never
        # while broken, retreating, recovering or drilling — ONE reader with
        # the executor's pre-validation and the "Form square" button (row IC,
        # IC-7: `tactical_executor.square_refusal`). Refused BEFORE the works
        # are left: a drilling man used to abandon his fortification and then
        # be refused the square.
        from backend.commands.tactical_executor import square_refusal
        _no_square = square_refusal(marshal)[0]
        if _no_square:
            return {"success": False, "message": _no_square}

        # Mutual exclusion: square ↔ fortify — forming square auto-breaks fortification
        fortify_break_msg = ""
        if getattr(marshal, 'fortified', False):
            old_bonus = int(getattr(marshal, 'defense_bonus', 0) * 100)
            marshal.fortified = False
            marshal.defense_bonus = 0.0
            fortify_break_msg = (
                f"[{marshal.name} abandons fortified position (+{old_bonus}% defense) to form square]\n"
            )

        # Form square
        marshal.square_formation = True

        # Cancel strategic order (forming square is a defensive stance commitment)
        # — except a man on his own's task: an order by your hand leaves it
        # standing (row IC, Session 3's rule; Session 4b's guard).
        strategic_cancel_msg = ""
        from backend.game_logic import own_order as _own_order
        if getattr(marshal, 'strategic_order', None) and not _own_order.keeps_task(marshal):
            old_order = marshal.strategic_order
            marshal.strategic_order = None
            clear_order_bound_interrupt(marshal)  # NPC-2
            if old_order.command_type == "HOLD":
                marshal.holding_position = False
                marshal.hold_region = ""
            # FA-N70 (slice 17): the R7 single source, not the raw enum —
            # "Strategic order (MOVE_TO) cancelled" was the one player-facing
            # site that bypassed it.
            from backend.commands.strategic_executor import order_verb_display
            # IC4b-33: the player's own man only — an enemy square's broken
            # order is his court's written orders, which France knows only by
            # the spy (the order is still cancelled either way)
            if marshal.nation == getattr(world, "player_nation", "France"):
                strategic_cancel_msg = (f" His {order_verb_display(old_order.command_type)} "
                                        f"order is cancelled.")

        # PC-9 (quiet-France played campaign, Aug 3 2026): the second line is
        # a rule addressed to the PLAYER ("any order you give…"), and it was
        # appended unconditionally — so it rode the enemy phase and appeared
        # under [Austria], instructing the player about the discipline of an
        # Austrian square. The mechanic is symmetric; the tutorial sentence is
        # not, because only one side takes orders from the reader.
        is_player = marshal.nation == getattr(world, "player_nation", "France")
        square_discipline_note = (
            "\nAny order — even one that fails — will break the discipline "
            "required to hold square." if is_player else "")
        message = fortify_break_msg + (
            f"{marshal.name} forms square at {marshal.location}! "
            f"Bayonets bristle in all directions. (+5% defense, cavalry -40%, "
            f"but artillery +50% damage vs packed ranks){strategic_cancel_msg}"
            f"{square_discipline_note}"
        )

        return {
            "success": True,
            "message": message,
            "events": [{
                "type": "form_square",
                "marshal": marshal.name,
                "location": marshal.location,
            }],
            "new_state": game_state
        }

    def _execute_break_square(self, command: Dict, game_state: Dict) -> Dict:
        """
        Break square formation — free action (0 AP).

        Returns troops to normal line formation.
        """
        marshal_name = command.get("marshal")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        if not getattr(marshal, 'square_formation', False):
            return {
                "success": False,
                "message": f"{marshal.name} is not in square formation."
            }

        marshal.square_formation = False

        message = (
            f"{marshal.name} breaks square and returns to line formation at {marshal.location}."
        )

        return {
            "success": True,
            "message": message,
            "free_action": True,
            "events": [{
                "type": "break_square",
                "marshal": marshal.name,
                "location": marshal.location,
            }],
            "new_state": game_state
        }

    def _execute_charge(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute Glorious Charge - powerful cavalry attack with 2x damage.

        Requirements:
        - Marshal must be reckless cavalry (cavalry + aggressive)
        - Recklessness must be >= 1
        - Must have valid attack target

        Effects:
        - 2x damage dealt AND taken
        - Resets recklessness to 0 after (win or lose)

        Unlike normal attacks at recklessness 3+, the explicit "charge"
        command bypasses the popup and executes immediately.

        If no marshal specified, checks for pending glorious charge and uses that.
        """
        marshal_name = command.get("marshal")
        target = command.get("target")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Game state error in _execute_charge: world state unavailable"}

        # If no marshal specified, check for pending glorious charge
        if not marshal_name:
            if pending_glorious_charge_marshal(world) is not None:
                # Found pending charge - route to respond handler
                return self.respond_to_glorious_charge("charge", world)

            # UI6-X16's sweep: the example named Wellington — on no roster of
            # the 1805 campaign — led by Ney, who is no cavalryman. It names
            # a cavalryman of ours and a foe at war IN SIGHT, or none at all.
            _cav = next((m for m in world.get_player_marshals()
                         if getattr(m, "cavalry", False) and m.strength > 0
                         and not getattr(m, "captured_by", "")), None)
            _foe = next((e for e in world.get_visible_enemies(world.player_nation)
                         if e.strength > 0), None)
            _example = (f" Try: '{_cav.name}, charge {humanize_entity_name(_foe.name)}'."
                        if _cav is not None and _foe is not None else "")
            return {"success": False,
                    "message": ("Charge requires a marshal — a Glorious Charge is "
                                f"led by a reckless cavalryman.{_example}")}

        marshal = world.get_marshal(marshal_name)
        if not marshal:
            return {"success": False, "message": f"Marshal '{marshal_name}' not found"}

        # FA-9, slice 17 review round (L1-1): the recovery predicate part 0
        # minted is read HERE too. `charge` is not in the executor's objection
        # list, so the retreat block that refuses `attack` never ran for it,
        # and a beaten reckless cavalryman charged onto a province and took
        # it. Same refusal shape as the tactical attack's; same rule (a
        # recovering corps takes no ground).
        if marshal.in_retreat_recovery():
            return {
                "success": False,
                "message": (f"{marshal.name} is recovering from retreat and cannot "
                            f"charge — his men are still rallying from the rout."),
                "retreating": True,
            }

        # Must be reckless cavalry
        if not marshal.is_reckless_cavalry:
            if not getattr(marshal, 'cavalry', False):
                return {
                    "success": False,
                    "message": f"{marshal.name} is not cavalry and cannot execute a Glorious Charge."
                }
            else:
                # (row IC, Session 4b: the nature's own word, never the raw key)
                from backend.display_names import NATURE_WORDS, nature_of
                bold = NATURE_WORDS["aggressive"][0]
                his = nature_of(marshal).get("nature") or "not " + bold
                return {
                    "success": False,
                    "message": f"{marshal.name} cannot make a Glorious Charge: only {bold} cavalry "
                              f"commanders charge, and he is {his}."
                }

        # Must have recklessness >= 1
        recklessness = getattr(marshal, 'recklessness', 0)
        if recklessness < 1:
            return {
                "success": False,
                "message": ((f"{marshal.name} needs one victory first: a single "
                             f"battle won as the attacker arms the charge "
                             f"(recklessness {recklessness} of 1).")
                            if THE_CHARGE_NAMES_ITS_THRESHOLD else
                            (f"{marshal.name} needs to build momentum first! "
                             f"Win battles as attacker to increase recklessness (currently {recklessness}).")),
                "recklessness": recklessness
            }

        # Must have target
        if not target:
            return {
                "success": False,
                "message": f"Charge requires a target! Try: '{marshal.name}, charge [enemy name]'"
            }

        # Execute as a Glorious Charge attack
        return self._execute_glorious_charge(marshal, target, world, game_state,
                                             command=command)

    @staticmethod
    def _glorious_charge_target(marshal, target: str, world: WorldState):
        """The charge's target: an enemy at war by exact name, else the first
        enemy at war standing in the named province. None when neither."""
        for m in world.marshals.values():
            if m.name.lower() == target.lower() and m.nation != marshal.nation and world.is_at_war(marshal.nation, m.nation):
                return m
        target_region = world.get_region(target)
        if target_region:
            for m in world.marshals.values():
                if m.location == target_region.name and m.nation != marshal.nation and world.is_at_war(marshal.nation, m.nation):
                    return m
        return None

    @staticmethod
    def _charge_crossing_barred(marshal, target_marshal, world) -> Optional[Dict]:
        """NV-9's crossing gate on the charge's INITIATION (the reach form, the
        range-2 middle leg too): the refusal when a hostile fleet covers the
        crossing, else None. WS-R1 (row FR, Session FR-2): the caller answers a
        man out of sight with the unseen answer instead — this refusal names
        his province or the road toward him."""
        if not getattr(world, "fleets", None):
            return None
        from backend.game_logic.naval import crossing_check_reach
        cross = crossing_check_reach(world, marshal.nation, marshal.location,
                                     target_marshal.location, int(marshal.strength))
        if cross["allowed"]:
            return None
        return {"success": False, "message": cross["message"],
                "blocked_naval": cross["coverer"], "naval_ratio": cross["ratio"]}

    @staticmethod
    def _unseen_charge_quarry(marshal, target_marshal, world, command) -> Optional[Dict]:
        """UI6-X16 (Session UI-6, November 13, 2026): the player's own ORDERED
        charge at a man OUT of sight never answers with where he stands —
        "Kutuzov is too far for Glorious Charge! Distance: 4, Range: 2" was his
        distance, the peace-soil refusal printed his province, and the
        leapfrog's "Cannot charge through <middle>" named the road toward him.
        Each such verdict is this free refusal ("No intelligence on his
        position"), as the attack road answers him; a man within the charge's
        reach is met as the attack road meets him (the battle). An unordered
        charge (a sally, a jealous glory attack) and the AI keep their road:
        None for them, for a man in sight, and for no man at all."""
        if (target_marshal is None or marshal.nation != world.player_nation
                or _attack_is_unordered(command)
                or (command or {}).get("_strategic_execution")
                or (command or {}).get("_autonomous_execution")):
            return None
        return unseen_target_refusal(world, target_marshal, marshal.name, "charge")

    @staticmethod
    def _province_hides_commander(marshal, target, target_marshal, world, command) -> bool:
        """UI6-X28 (Session UI-6, November 13, 2026): the player typed a
        PROVINCE ("Murat, charge Podolia") and the lookup resolved it to the
        commander standing there — whose fogged name then came back in the
        refusal ("No intelligence on Kutuzov's position"), so the player
        could type provinces and learn which holds a man out of sight (a
        province with none said "Cannot find target"). A province target
        answers identically whether or not a commander OUT of sight stands in
        it — as the attack and bombard roads answer it. True: treat the
        province as holding no foe. A commander IN SIGHT in it may be charged
        as before; a target typed as a NAME is the name road's (X16)."""
        if target_marshal is None or not target:
            return False
        if target_marshal.name.lower() == str(target).lower():
            return False
        if world.get_region(target) is None:
            return False
        # the one gate for "an ORDERED charge at a man out of sight" (X16)
        return CombatExecutor._unseen_charge_quarry(
            marshal, target_marshal, world, command) is not None

    @staticmethod
    def _charge_leapfrog_block(marshal, target_marshal, world) -> Optional[Dict]:
        """A two-region charge's middle province held by a foe at war: the
        refusal that names it, or None (lifted out of
        `_execute_glorious_charge` unchanged — the code-health ratchet)."""
        origin_region = world.get_region(marshal.location)
        target_location = target_marshal.location
        middle_regions = []
        for adj in origin_region.adjacent_regions:
            if world.get_distance(adj, target_location) == 1:
                middle_regions.append(adj)

        for middle in middle_regions:
            enemies_in_middle = [
                m for m in world.get_marshals_in_region(middle)
                if m.nation != marshal.nation and m.strength > 0
                and world.is_at_war(marshal.nation, m.nation)
            ]
            if enemies_in_middle:
                blocking_enemy = enemies_in_middle[0]
                return {
                    "success": False,
                    "message": f"Cannot charge through {middle} - {blocking_enemy.name} blocks the path!",
                    "blocked_by": blocking_enemy.name
                }
        return None

    def _execute_glorious_charge(self, marshal, target: str, world: WorldState,
                                 game_state: Dict, command: Dict = None) -> Dict:
        """
        Execute the actual Glorious Charge combat.

        This is the internal method that performs the 2x damage attack.
        Called by:
        - _execute_charge (explicit charge command)
        - respond_to_glorious_charge (popup response — reachable only from a
          player-ordered attack, see WO-25 at the reckless block)
        - auto-charge at recklessness 4+ / strategic sally / jealousy-
          autonomous attack (from `_execute_attack`, which passes `command`)

        `command` (WO-25, slice 17): the originating command dict when the
        caller has one. Read for exactly one thing — the
        `_jealousy_autonomous` flag that keeps this path's war-purpose
        staging site (the third of the four PC15-D1 sites) from mounting a
        war decision the player never asked for.
        """
        # S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): where this
        # charge's alarm rows begin - the charge's win, its capital and its
        # capture wrote rows and the reply printed none.
        _alarm_from = self._alarm_mark(world)
        # Find target (a pure read — DDB-X17 refuses peace soil from it
        # before the square is broken, so the refusal costs nothing)
        target_marshal = self._glorious_charge_target(marshal, target, world)
        if self._province_hides_commander(marshal, target, target_marshal, world, command):
            target_marshal = None   # UI6-X28: a province answers as an empty one
        _unseen = self._unseen_charge_quarry(marshal, target_marshal, world, command)  # UI6-X16
        if target_marshal is not None:
            _peace_charge = charge_on_peace_soil(self, marshal, target_marshal, world)
            if _peace_charge is not None:
                return _unseen or peace_soil_refusal(marshal, target_marshal, _peace_charge, world)
        if _unseen and world.get_distance(marshal.location, target_marshal.location) > marshal.movement_range:
            return _unseen

        # Auto-break square formation (Session 67) - with WS-15's seam up, below,
        # where the charge is certain to go home (BA6-R5)
        if not a_refused_attack_spends_nothing():
            self._executor._auto_break_square(marshal, "attack")

        # ARTILLERY: Guns don't charge
        if getattr(marshal, 'artillery', False):
            return {
                "success": False,
                "message": f"{marshal.name}'s artillery cannot execute a Glorious Charge. Guns don't charge."
            }

        if not target_marshal:
            # FA-S17-13: the lookup above filters on `is_at_war`, so a court
            # at PEACE produced "Cannot find target" — a false cause about a
            # marshal who is standing right there. Ask whether the name
            # resolves at all before blaming the map.
            # `get_marshal` already falls back case-insensitively, so a
            # second hand-rolled loop over `world.marshals` was redundant —
            # the Phase-4 sweep reported it INERT and it is deleted rather
            # than re-pinned.
            from backend.commands.strategic import hostile_verb_at_peace
            _known = world.get_marshal(str(target)) if target else None
            _one = hostile_verb_at_peace(world, marshal, _known, "charge") if _known else ""
            return {
                "success": False,
                "message": _one or f"Cannot find target '{target}' for Glorious Charge."
            }

        # FA slice 7 review round (R2-8): a captive is named, not "has no
        # troops to fight" (NPC-19's class on the charge road).
        from backend.commands import prisoners as _prisoners
        if (getattr(target_marshal, "captured_by", "") and not _prisoners.prisoner_is_a_province(world, target_marshal)):
            return _prisoners.prisoner_refusal(world, target_marshal, marshal.nation)
        if target_marshal.strength <= 0:
            return {
                "success": False,
                "message": f"{target_marshal.name} has no troops to fight!"
            }

        # ════════════════════════════════════════════════════════════
        # TERRAIN CHARGE BLOCKING (Phase 6.1): Safety net fallthrough
        # Mountains/forest/urban block cavalry charges — fall through
        # to normal attack so the attack still happens without bonus
        # ════════════════════════════════════════════════════════════
        charge_region = world.get_region(target_marshal.location)
        if charge_region and charge_region.terrain in CHARGE_BLOCKED_TERRAIN:
            terrain_name = charge_region.terrain.replace("_", " ").title()
            print(f"  [CHARGE BLOCKED] {terrain_name} terrain blocks charge -- falling through to normal attack")
            result = self._execute_attack(marshal, target, world, game_state, skip_reckless_popup=True)
            if result.get("success") or not _unseen:   # WS-R1: an unseen man's ground once fought
                result["charge_blocked_by_terrain"] = True
                result["terrain"] = charge_region.terrain
            if result.get("success"):
                result["message"] = (
                    f"{marshal.name}'s cavalry cannot charge {terrain_where(charge_region.terrain)}: "
                    f"it attacks without the charge's bonus.\n\n{result.get('message', '')}"
                )
            return result

        # Check range (cavalry can charge 2 regions)
        distance = world.get_distance(marshal.location, target_marshal.location)
        if distance > marshal.movement_range:
            return {
                "success": False,
                "message": f"{target_marshal.name} is too far for Glorious Charge! "
                          f"Distance: {distance}, Range: {marshal.movement_range}"
            }

        # ════════════════════════════════════════════════════════════
        # NV-9 THE CROSSING GATE — the charge's INITIATION, not just its
        # advance. Only the advance was gated, so a reckless squadron
        # could fight the full 2x-damage battle across water the Royal
        # Navy commands and simply not move — free, repeatable, and the
        # exact thing the attack arm refuses outright two thousand lines
        # up ("a blockade that stops MOVE but not ATTACK is not a
        # blockade"). The reach form covers the range-2 middle leg.
        # ════════════════════════════════════════════════════════════
        _barred = self._charge_crossing_barred(marshal, target_marshal, world)
        if _barred is not None:
            return _unseen or _barred   # WS-R1: never a crossing naming an unseen man's place

        # Check for leapfrog (same as normal attack)
        if distance == 2:
            _blocked = self._charge_leapfrog_block(marshal, target_marshal, world)
            if _blocked is not None:
                return _unseen or _blocked   # UI6-X16: no road named toward a man unseen

        # V2-2: Engagement check — skip if already fought this pair this turn
        for battle in world.battles_this_turn:
            pair = {battle.get("attacker"), battle.get("defender")}
            if marshal.name in pair and target_marshal.name in pair:
                return {
                    "success": False,
                    "message": f"{marshal.name} has already engaged {target_marshal.name} this turn!"
                }

        # BA6-R5 (BA-6's review, WS-15's sibling on the charge road): the square
        # is broken here, after every free refusal above, where the charge goes home
        if a_refused_attack_spends_nothing():
            self._executor._auto_break_square(marshal, "attack")

        # V2-51: Record attack direction for flanking bonus
        world.record_attack(marshal.name, marshal.location,
                            target_marshal.location, marshal.nation)

        # Execute combat with 2x damage multiplier
        recklessness_before = getattr(marshal, 'recklessness', 0)

        # Read terrain from defender's region
        charge_defender_region = world.get_region(target_marshal.location)
        charge_terrain = charge_defender_region.terrain if charge_defender_region else "plains"
        charge_fort_bonus = (REGION_FORTIFICATION_DEFENSE_BONUS
                             if charge_defender_region and charge_defender_region.has_building("fortification")
                             else 0.0)

        # Capture pre-battle strengths for war damage threshold (Phase 6.2.C)
        pre_battle_atk = marshal.strength
        pre_battle_def = target_marshal.strength
        charge_battle_region = target_marshal.location
        # Origin region BEFORE the charge advances — see coordination-clear below.
        charge_origin_region = marshal.location

        # [5D-3] Calculate coordination bonuses for both sides (fairness per spec)
        self._calculate_coordination_context(marshal, world)
        self._calculate_coordination_context(target_marshal, world)

        # ⚠ NP promise audit (Aug 15, 2026) — THE CHARGE WAS THE ONE
        # GLORY-PRODUCING PATH WITHOUT THE NP-V ROSTER OVERRIDE, and the
        # two halves disagreed in the exploitable direction. The aura is
        # stamped by `_calculate_coordination_context` above, which scans
        # the charger's ORIGIN (`primary.location`, before the advance),
        # while the pipeline's glory step falls back to a participant
        # scan at the TARGET province — so a cavalryman charging out of
        # the Emperor's headquarters carried the Presence into the battle
        # AND banked full glory. That is the "stacking with the Emperor is
        # strictly dominant" outcome the gate rejected option (c) to
        # avoid, and it falsifies §15.3's written claim that the NP-V fix
        # "also closed the mirror case". It runs both ways: the Emperor
        # standing on the CONTESTED province gave the charger no aura and
        # halved his glory anyway.
        #
        # Re-derive both sides on the true battle roster, exactly as
        # `_execute_attack` does, and re-stamp over the origin scan. The
        # charger has not advanced yet, so he is added explicitly.
        _charge_atk_roster = [marshal] + [
            m for m in world.marshals.values()
            if m.nation == marshal.nation and m.name != marshal.name
            and m.location == charge_battle_region and m.strength > 0]
        _charge_def_roster = self._get_casualty_participants(
            target_marshal, charge_battle_region, target_marshal.nation, world)

        def _charge_side(roster):
            sov = next((m for m in roster
                        if getattr(m, 'is_sovereign', False) and m.strength > 0
                        and not getattr(m, 'broken', False)), None)
            if sov is None:
                return 0.0, sov is not None
            from backend.models.authority import sovereign_aura_strength
            return sovereign_aura_strength(world, sov.nation), True

        _chg_atk_presence, _chg_atk_sovereign = _charge_side(_charge_atk_roster)
        _chg_def_presence, _chg_def_sovereign = _charge_side(_charge_def_roster)
        for _p in _charge_atk_roster:
            _p.sovereign_presence = _chg_atk_presence
        for _p in _charge_def_roster:
            _p.sovereign_presence = _chg_def_presence

        # WS-11: the charge's own dice (None on the `historical` seed).
        _charge_rng = battle_dice(world, marshal, target_marshal, charge_battle_region,
                                  kind="charge")
        _charge_rng_kw = {"rng": _charge_rng} if _charge_rng is not None else {}

        # Get combat result with glorious charge flag
        combat_result = self.combat_resolver.resolve_battle(
            attacker=marshal,
            defender=target_marshal,
            terrain=charge_terrain,
            glorious_charge=True,  # 2x damage multiplier
            fortification_bonus=charge_fort_bonus,
            **_charge_rng_kw
        )

        # ALWAYS reset recklessness after Glorious Charge
        marshal.reset_recklessness()
        marshal.in_combat_this_turn = True

        # ════════════════════════════════════════════════════════════
        # FORCED RETREAT: Handle broken armies (morale <= 25%)
        # Must happen BEFORE movement so retreating defenders clear
        # the territory for capture.
        # ════════════════════════════════════════════════════════════
        forced_retreat_msg = self._handle_forced_retreat(
            combat_result, marshal, target_marshal, world, **_charge_rng_kw
        )

        # Move attacker if victorious and still alive
        attacker_won = combat_result.get("attacker_won", False)
        movement_msg = ""
        # WO-24 (slice 17): classify the field's OWNER before the advance,
        # exactly as `_execute_attack` does — this path checked only the
        # water, so a victorious charge stood its cavalry on a peaceful
        # court's soil (capture refused below, the standing itself
        # illegal). `pursuit_block` is reused by the capture block, which
        # used to compute it too late to halt anything.
        pursuit_block = self._pursuit_capture_guard(
            marshal, charge_battle_region, world)
        charge_halted = False
        if attacker_won and marshal.strength > 0:
            # DEF-5 naval §4.1: cavalry does not swim — a charge's advance
            # never crosses a covered strait (the battle itself was fought
            # at range; the squadron holds the water).
            # NV-9: one advance seam for every post-combat move, reach-aware.
            _charge_cross_ok = self._naval_advance_allowed(
                marshal, charge_battle_region, world)
            # RS-3: the works halt — cavalry does not ride through a
            # garrison that still fights either.
            charge_works_line = works_halt_line(
                world, marshal, world.get_region(charge_battle_region))
            if marshal.location != charge_battle_region and charge_works_line:
                movement_msg = charge_works_line
            elif (marshal.location != charge_battle_region and pursuit_block and pursuit_block["arm"] == "neutral"):
                # The frontier halt: the cavalry stops at the border it
                # cannot legally cross (PT-F1's own vocabulary).
                charge_halted = True
                movement_msg = (
                    f" {marshal.name} halts at the frontier of "
                    f"{charge_battle_region} — {pursuit_block['owner']}'s soil, "
                    f"and we are not at war with {pursuit_block['owner']}.")
            elif marshal.location != charge_battle_region and _charge_cross_ok:
                _advance_from = marshal.location  # S14E-X133: the pay is read off the province left
                marshal.move_to(charge_battle_region)
                charge_attrition = self._executor._calculate_movement_attrition(marshal, charge_battle_region, world)
                combat_result["attacker_moved"] = True
                combat_result["attacker_new_location"] = charge_battle_region
                movement_msg = f" {marshal.name} advances into {charge_battle_region}."
                if charge_attrition["total_losses"] > 0:
                    charge_march_note = f" ({charge_attrition['total_losses']:,} lost to march"
                    if charge_attrition.get("depot_bonus"):
                        charge_march_note += " — forward supply lines reduce losses"
                    charge_march_note += ")"
                    movement_msg += charge_march_note
                from backend.commands.movement_executor import campaign_pay_clause, front_clause
                movement_msg += campaign_pay_clause(world, marshal, charge_battle_region, _advance_from)  # S14E-X133
                movement_msg += front_clause(world, marshal, charge_battle_region)  # S14G-X29

        # Check if enemy was destroyed - remove from world
        # PC15-1 sibling seam: _handle_forced_retreat above can CAPTURE
        # either primary (capture sets strength=0 by design) — the old bare
        # pops deleted the prisoner 30 lines after his capture event was
        # written. destroy_marshal skips prisoners and tombstones the dead.
        # NP promise audit: this copy already GATED on the return — it was
        # the one that got it right — but it composed the sentence itself,
        # so "one home each" was still false. Routed through the shared
        # clause, which also gives the charge path the captured-sovereign
        # line the other two now carry.
        enemy_destroyed_msg = ""
        if target_marshal.strength <= 0:
            enemy_destroyed_msg = self._fall_clause(
                world, target_marshal,
                world.destroy_marshal(target_marshal, cause="charge",
                                      victor=marshal.nation))

        # Check if attacker was destroyed
        if marshal.strength <= 0:
            # GE-1: a charging sovereign killed with his corps is named.
            _was_free = not getattr(marshal, "captured_by", "")
            _removed = world.destroy_marshal(marshal, cause="charge",
                                             victor=target_marshal.nation,
                                             location=charge_battle_region)
            if getattr(marshal, "is_sovereign", False) and _was_free:
                enemy_destroyed_msg += self._fall_clause(world, marshal, _removed)
        self._stamp_death_on_report(combat_result, world,
                                    [marshal, target_marshal])

        # ════════════════════════════════════════════════════════════
        # TERRITORY CAPTURE: Check if charge won empty territory
        # ════════════════════════════════════════════════════════════
        conquered = False
        conquest_msg = ""
        capture_result = None  # IGR-X8: read by the event-parity block below
        charge_conquest_from = ""  # IQ-2: the previous holder, for the event
        staged_war_purpose = None  # CA9-F6: delivered on charge_result below
        # WO-24: a frontier-halted charge still reaches this block so the
        # player's war choice can be staged (parity with `_execute_attack`);
        # the CAPTURE arm below additionally requires standing on the field.
        if (attacker_won and marshal.strength > 0
                and (marshal.location == charge_battle_region or charge_halted)):
            target_region = world.get_region(charge_battle_region)
            if target_region and target_region.controller != marshal.nation:
                remaining_defenders = [
                    m for m in world.marshals.values()
                    if m.location == charge_battle_region and m.strength > 0 and m.nation != marshal.nation
                    and world.is_at_war(marshal.nation, m.nation)
                ]
                # PT-F1: the charge's momentum carried the cavalry in, but a
                # third party's soil still never transfers by pursuit.
                # (`pursuit_block` was classified above, before the advance.)
                if pursuit_block is not None and not remaining_defenders:
                    if not charge_halted:
                        conquest_msg = pursuit_block["message"]
                    # PC15-D1(c) / WO-25 (slice 17): the THIRD staging site —
                    # never for a jealousy-autonomous attack, which reaches
                    # here through `_execute_attack`'s auto-charge arm with
                    # its command intact. The frontier line still prints;
                    # the province stands.
                    if (pursuit_block["arm"] == "neutral"
                            and marshal.nation == world.player_nation
                            and not (_attack_is_unordered(command))):
                        # T0-C (CMDFEEL-9): no card while a bar stands.
                        staged_war_purpose, _clause = self._stage_or_bar_war_purpose(
                            world, marshal.nation, pursuit_block)
                        conquest_msg += _clause
                elif not remaining_defenders and works_halt_line(world, marshal, target_region):
                    # RS-3: the garrison still fights — the field is won,
                    # the province is not (a co-located charge never moved,
                    # so it hears the line here).
                    _cw = works_halt_line(world, marshal, target_region)
                    if _cw not in movement_msg:
                        conquest_msg = _cw
                elif not remaining_defenders and marshal.location == charge_battle_region:
                    charge_conquest_from = target_region.controller or ""
                    _charge_garrison = int(getattr(target_region, "garrison_strength", 0) or 0)
                    capture_result = self._attempt_region_capture(
                        marshal, charge_battle_region, world, game_state, had_garrison=True
                    )
                    if capture_result["captured"]:
                        conquered = True
                        conquest_msg = self._capture_words(
                            capture_result,
                            f" {charge_battle_region} has been captured by {marshal.nation}!")
                        # RR4-X10 (EG-X5's sibling): the works, named.
                        from backend.game_logic.garrison_report import capture_garrison_line
                        _charge_line = capture_garrison_line(
                            world, charge_battle_region, _charge_garrison, charge_conquest_from)
                        if _charge_line:
                            conquest_msg += f" {_charge_line}"
                    elif capture_result.get("occupation_started"):
                        conquest_msg = f" {capture_result['message']}"

        # R1 Pipeline: centralized post-combat recording
        charge_outcome = combat_result.get("outcome", "")
        charge_atk_won = "attacker" in charge_outcome and "victory" in charge_outcome
        charge_def_won = "defender" in charge_outcome and "victory" in charge_outcome
        charge_atk_cas = int(combat_result.get("attacker", {}).get("casualties", 0))
        charge_def_cas = int(combat_result.get("defender", {}).get("casualties", 0))

        pipeline_out = self._post_combat_pipeline({
            'attacker': marshal,
            'defender': target_marshal,
            'rng': _charge_rng,  # WS-11
            'battle_region': charge_battle_region,
            'outcome': charge_outcome,
            'attacker_won': charge_atk_won,
            'defender_won': charge_def_won,
            'attacker_casualties': charge_atk_cas,
            'defender_casualties': charge_def_cas,
            'pre_battle_attacker_strength': pre_battle_atk,
            'pre_battle_defender_strength': pre_battle_def,
            'battle_result': combat_result,
            'conquered': conquered,
            # S14G-1: the charge's capture ran above (`capture_result`).
            'liberated': bool((capture_result or {}).get('liberated_to')),
            'is_glorious_charge': True,
            # NP promise audit: the Shadow reads the SAME roster the aura
            # was stamped from (above), instead of falling back to a
            # participant scan at a different province.
            'attacker_sovereign_present': _chg_atk_sovereign,
            'defender_sovereign_present': _chg_def_sovereign,
        }, world)

        # Clear the CHARGE ORIGIN's coordination too. The charge computed
        # coordination while the marshal was still in origin (stamping transient
        # bonuses on co-located allies), then advanced away — so the pipeline's
        # {attacker.location, battle_region} clear (attacker.location is now the
        # destination) would leave origin allies holding a stale bonus that a later
        # garrison assault reads without recomputing.
        if charge_origin_region not in (charge_battle_region, target_marshal.location):
            self._clear_coordination_fields({charge_origin_region}, world)

        vindication_msg = pipeline_out.get('vindication_msg', '')

        # Build charge message - use "description" key from combat resolver
        # DDB-X22 (Pre-Deploy S13b part 2, DDB-17's sibling): the banner is
        # chosen after the outcome — "a devastating cavalry assault" stood
        # over a charge that was thrown back.
        _charge_lead = ("leads a devastating cavalry assault!" if charge_atk_won
                        else "leads the cavalry in!")
        charge_message = f"GLORIOUS CHARGE! {marshal.name} {_charge_lead}\n\n"
        charge_message += combat_result.get("description", "")
        charge_message += enemy_destroyed_msg + movement_msg
        if forced_retreat_msg:
            charge_message += forced_retreat_msg
        if conquest_msg:
            charge_message += conquest_msg
        if vindication_msg:
            charge_message += vindication_msg
        # EC-W3: the materiel bill line
        if pipeline_out.get('materiel_msg'):
            charge_message += pipeline_out['materiel_msg']
        # S14G-X12: the alarm the charge raised - the main attack's line.
        charge_message += self._alarm_rider(world, marshal, _alarm_from)
        # NP promise audit: the charge is the second path §15.4's "the
        # battle says it out loud" never reached.
        if pipeline_out.get('sovereign_prestige_msg'):
            charge_message += pipeline_out['sovereign_prestige_msg']
        charge_message += f"\n\n[color=#cd6b6b]Recklessness reset: {recklessness_before} → 0[/color]"

        charge_event = {
            "type": "glorious_charge",
            "marshal": marshal.name,
            "target": target_marshal.name,
            "attacker_won": attacker_won,
            "recklessness_reset": True
        }
        # IGR-X8: parity with the other conquest events — the enemy-phase
        # dialog can attribute what became of the province.
        if conquered:
            charge_event["region_conquered"] = True
            charge_event["region_name"] = charge_battle_region
            if charge_conquest_from:
                charge_event["captured_from"] = charge_conquest_from  # IQ-2
            if capture_result and capture_result.get("capture_choice"):
                charge_event["capture_choice"] = capture_result["capture_choice"]
            if capture_result and capture_result.get("liberated_to"):
                charge_event["liberated_to"] = capture_result["liberated_to"]  # S14G-1
                charge_event["liberated_to_name"] = capture_result.get("liberated_to_name", "")  # S14G-X10

        charge_result = {
            "success": True,
            "message": charge_message,
            "glorious_charge": True,
            "damage_multiplier": 2,
            "recklessness_before": recklessness_before,
            "recklessness_after": 0,
            "combat_result": combat_result,
            "events": [charge_event],
            "new_state": game_state
        }
        # Berthier's After-Action Report
        if combat_result.get("battle_report"):
            charge_result["battle_report"] = combat_result["battle_report"]
        # Flag pending capture choice for popup
        if world.pending_capture_choice:
            charge_result["pending_capture_choice"] = True
            charge_result["capture_data"] = world.pending_capture_choice
            # IGR-X8: state the priced question here too (route parity).
            # Review fix: gated on THIS charge having conquered — never a
            # stale pending's prompt on an unrelated charge report.
            if (conquered and marshal.nation == world.player_nation
                    and world.pending_capture_choice.get("stage") != "estate"):
                from backend.models.world_state import capture_choice_prompt
                charge_result["message"] += capture_choice_prompt(
                    world.pending_capture_choice)
        return self._attach_staged_war_purpose(
            charge_result, world, staged_war_purpose)

    def respond_to_glorious_charge(self, response: str, world: WorldState) -> Dict:
        """
        Handle player response to Glorious Charge popup.

        Called when player responds to the popup that appears at recklessness 3.

        WO-25 (slice 17): the pending state this answers is armed at exactly
        two sites in `_execute_attack`, both behind `_no_charge_popup`, so an
        attack the player did not order (a strategic sally, a jealousy-
        autonomous attack) can never reach here — its provenance would be
        lost across the popup round-trip, and this method passes no command
        on either branch BY DESIGN: what it re-issues is a player decision.

        Args:
            response: "charge" or "restrain"
            world: WorldState instance

        Returns:
            Result dict
        """
        # Find marshal with pending charge
        pending_marshal = pending_glorious_charge_marshal(world)

        if not pending_marshal:
            return {
                "success": False,
                "message": "No pending Glorious Charge to respond to."
            }

        target = getattr(pending_marshal, 'pending_charge_target', '')
        # Review round: the man RESTRAIN promised (the terrain-blocked
        # original on a redirect; the same man on a plain popup). Legacy
        # saves carry no field — fall back to the charge target, as before.
        restrain_target = (getattr(pending_marshal,
                                   'pending_charge_restrain_target', '')
                           or target)
        print(f"[GLORIOUS CHARGE] Marshal: {pending_marshal.name}, stored target: '{target}'")

        # Clear pending state
        pending_marshal.pending_glorious_charge = False
        pending_marshal.pending_charge_target = ""
        pending_marshal.pending_charge_restrain_target = ""

        # Verify target still exists and is reachable
        target_marshal = world.get_marshal(target)
        print(f"[GLORIOUS CHARGE] get_marshal('{target}') returned: {target_marshal}")
        print(f"[GLORIOUS CHARGE] Available marshals: {list(world.marshals.keys())}")
        if not target_marshal:
            # Try to find by location
            for m in world.marshals.values():
                if m.location == target and m.nation != pending_marshal.nation and world.is_at_war(pending_marshal.nation, m.nation):
                    target_marshal = m
                    break

        if not target_marshal or target_marshal.strength <= 0:
            return {
                "success": False,
                "message": "Target has retreated or been destroyed! The charge cannot proceed."
            }

        # Check if target is still in range
        distance = world.get_distance(pending_marshal.location, target_marshal.location)
        if distance > pending_marshal.movement_range:
            return {
                "success": False,
                "message": f"{target_marshal.name} is no longer in range! The charge cannot proceed."
            }

        game_state = {"world": world}

        if response.lower() == "charge":
            # Execute Glorious Charge
            return self._execute_glorious_charge(pending_marshal, target_marshal.name, world, game_state)
        else:
            # Restrain - execute normal attack, recklessness continues
            # Pass skip_reckless_popup=True to avoid retriggering the popup
            # Review round: on the ORIGINAL man the popup named, not the
            # redirect's alternative (the popup said "Normal attack on
            # {original}" and fought the other one).
            restrain_marshal = target_marshal
            if restrain_target and restrain_target != target:
                _candidate = world.get_marshal(restrain_target)
                if (_candidate is not None and _candidate.strength > 0
                        and _candidate.nation != pending_marshal.nation
                        and world.is_at_war(pending_marshal.nation,
                                            _candidate.nation)):
                    restrain_marshal = _candidate
            result = self._execute_attack(pending_marshal, restrain_marshal.name, world, game_state, skip_reckless_popup=True)
            if result.get("success"):
                result["message"] = f"[{pending_marshal.name} is restrained - normal attack]\n\n" + result.get("message", "")
            return result

    # EC-W5a: single source lives in world_state.py so the AI personality
    # auto-decide path (world_state capture handling) pays the SAME rate
    # (GR5 — it silently paid ×1.0 before). Class attr kept for tests.
    PLUNDER_INCOME_MULTIPLIER = WS_PLUNDER_INCOME_MULTIPLIER

    def _apply_plunder(self, region, world, nation: str = None) -> Dict:
        """Apply plunder effects to a captured region.

        IGR-E post-landing review #5: the effects live in ONE place —
        `world_state.apply_plunder_effects` — shared with the AI
        occupation-capture branch, which used to carry a hand-inlined copy
        that silently dropped the per-building event logging.

        Args:
            nation: Nation receiving the gold. MUST be passed explicitly for AI nations.
                    Do NOT use world.gold (property targeting player_nation) for AI plunder.
                    Defaults to player_nation for backward compat only.
        """
        from backend.models.world_state import apply_plunder_effects
        receiving_nation = nation or world.player_nation
        gold_gained = apply_plunder_effects(world, region, receiving_nation)
        return {"gold_gained": int(gold_gained)}

    def _apply_secure(self, region) -> None:
        """Apply secure effects to a captured region.

        WO-26: the effects themselves live in ONE place now
        (`world_state.apply_secure_effects`, the sibling of
        `apply_plunder_effects`) so the automated auto-secure and the
        player's answered "secure" cannot drift apart. This method stays as
        the name every call site already uses."""
        from backend.models.world_state import apply_secure_effects
        apply_secure_effects(region)

    @staticmethod
    def _attach_staged_war_purpose(result: Dict, world, popup) -> Dict:
        """CA9-F6: deliver a staged WPS-A dialogue with the response that
        staged it.

        `war_purpose_selection` is a HARD STOP. If the response that pushes
        it does not carry `diplomatic_dialogue`, the client never renders
        the question (`main.gd:1617` gates the whole popup route on that
        key) — and every subsequent command, INCLUDING `end turn`, is then
        swallowed by an invisible block. Measured four times in the CA9
        campaign.

        `_execute_attack`'s undefended-territory gate (`:3176`) has always
        stamped these three keys; the three battle-advance sites did not.
        One helper now, four call sites, so the next one cannot drift.
        """
        if not popup:
            return result
        result["war_purpose_popup"] = popup
        result["diplomatic_dialogue"] = world.pending_diplomatic_dialogue
        result["awaiting_diplomatic_response"] = True
        return result

    def _stage_or_bar_war_purpose(self, world, attacker_nation: str, pursuit_block: dict,
                                  region_name: str = "") -> tuple:
        """T0-C (CMDFEEL-9, GR-28): the three pursuit-capture sites' one answer
        at the edge of conquest. Under a bar (`war_purpose_bar`: a settlement's
        fresh-peace floor, a truce's cooldown, an armistice) no card is staged
        and the clause says why the province stands; otherwise the War Purpose
        card is staged and the clause asks the purpose. Returns
        ``(staged_popup_or_None, clause)`` — the clause with its leading
        space, as the sites append it."""
        owner = pursuit_block["owner"]
        what = f"To seize {region_name}" if region_name else "To seize it"
        bar = war_purpose_bar(world, attacker_nation, owner)
        if bar:
            return None, (f" {what} is to make war on {owner} — and "
                          f"{bar[0].lower()}{bar[1:]} The province stands.")
        staged = self._stage_war_purpose_selection(world, attacker_nation, owner)
        return staged, (f" {what} is to make war on {owner} — choose our purpose, "
                        f"or let the province stand.")

    def _stage_war_purpose_selection(self, world, attacker_nation: str,
                                     target_nation: str) -> dict:
        """Push the WPS-A war-purpose selection dialogue (the pin-15
        machinery) and return the popup payload. Shared by the undefended
        -territory attack gate and the PT-F1 pursuit-capture guard."""
        from backend.game_logic.diplomacy import get_available_war_objectives

        objectives = get_available_war_objectives(
            world, attacker_nation, target_nation)
        options = []
        for obj in objectives:
            if obj.get("available"):
                options.append({
                    "label": obj.get("label", obj.get("type", "Objective")),
                    "action": "select_war_objective",
                    "objective_type": obj.get("type"),
                    "target_nation": target_nation,
                })
        options.append({"label": "Back Out", "action": "reconsider"})
        world.dialogue_manager.open_flow({
            "type": "war_purpose_selection",
            "target_nation": target_nation,
            "message": _war_purpose_prompt(world, target_nation),
            "objectives": objectives,
            "options": options,
            "blocking": True,
            "turn_created": int(world.current_turn),
        })
        return {"target_nation": target_nation, "objectives": objectives}

    def _pursuit_capture_guard(self, marshal, region_name: str, world) -> Optional[dict]:
        """PT-F1 (Aug-1 played-world re-measure): a battle-advance may only
        TRANSFER the soil of a court the victor is AT WAR with. Attacking
        the enemy army standing on a third party's province stays legal —
        the annexation is what needs a war.

        Seen live twice: Ney destroyed Mack in Nassau (Hesse, at PEACE) and
        Nassau silently became French; and the Ulm strike transferred
        Swabia — BAVARIAN soil Mack merely occupied — from a bloc ally.
        Pin-15 closed the movement-capture hole; this closes its
        battle-advance sibling at the same seam family, keyed off the
        region's controller at the moment of transfer (GR5: one predicate,
        both sides — the player chooses via the War Purpose dialogue, the
        AI restrains, since its war decisions belong to the Stage-D
        machinery, never to a pursuit's momentum).

        Returns None when capture may proceed, else:
          {"arm": "ally"|"neutral", "owner": str, "message": str}
        Neutral arm additionally means the ADVANCE halts (an uninvited army
        on a peaceful court's soil is the movement rule this mirrors);
        the ally arm advances but never transfers — pursuit is not conquest.
        """
        return pursuit_capture_block(marshal, region_name, world)

    def _get_ai_capture_choice(self, marshal, region, world) -> str:
        """AI decides plunder vs secure based on personality.

        IGR-E addendum: routed through the single source. This read
        `marshal.personality_type` — an attribute that does not exist — so
        it returned "secure" unconditionally and the AI could never plunder.
        Post-landing review P2 #1 added the own-soil guard (an AI never
        sacks its own homeland on recapture), which needs region + world —
        both live in the single source, so the signature carries them.
        """
        from backend.models.world_state import ai_prefers_plunder
        return ("plunder" if ai_prefers_plunder(marshal, world, region.name)
                else "secure")

    def _apply_ai_capture_choice(self, marshal, region, world, old_controller: str = "") -> str:
        """Apply AI's automatic capture choice (no popup). Returns the choice made."""
        choice = self._get_ai_capture_choice(marshal, region, world)
        if choice == "plunder":
            self._apply_plunder(region, world, nation=marshal.nation)
        else:
            self._apply_secure(region)
        # Log region_captured event for AI captures
        world.log_event({
            "type": "region_captured",
            "region": region.name,
            "captured_by": marshal.nation,
            "captured_from": old_controller,
            "method": choice,
        })
        # W6-8 (GR5): an enemy estate on the captured soil is resolved by
        # rule, mirroring the player's confiscate/respect choice.
        from backend.game_logic.dotation import apply_ai_estate_rule
        apply_ai_estate_rule(world, region, marshal.nation)
        return choice

    def _attempt_region_capture(self, marshal, region_name, world, game_state,
                                had_garrison=False, auto_secure=False) -> dict:
        """Handle capture attempt, respecting fortification holdout.

        Args:
            marshal: Capturing marshal
            region_name: Region being captured
            world: WorldState
            game_state: Full game state dict
            had_garrison: True if defenders were beaten this turn (2-turn occupation)
            auto_secure: WO-26 — decide this capture as "secure" without
                asking, even when the question slot is free. The PF-3
                move-capture passes it for an automated march hop; every
                other caller leaves it False and the shared guard still
                refuses to overwrite an unanswered question.

        Returns:
            {"captured": bool, "occupation_started": bool, "message": str, ...}
        """
        region = world.get_region(region_name)
        if not region:
            return {"captured": False, "occupation_started": False, "message": ""}

        # Check for functional fortification (damaged forts don't block)
        has_fort = region.has_building("fortification")

        # S14G-1 / S14G-D1 (Pre-Deploy S14h part 1, October 26, 2026): the
        # home nation this capture hands the ground back to ('' = a conquest
        # as today). Read BEFORE the controller moves. An ally's or client's
        # province retaken from an enemy was scored as the conquest of an
        # enemy capital (+2, +15), asked "plunder it for 1,200 gold" and went
        # to France; now it is a liberation, for the player and the AI alike.
        liberated_to = _ws_mod.liberates_ally_ground(world, region_name, marshal.nation)
        # The one clause when the home court is gone: nobody to hand the
        # province to, so it stays a conquest as today and the reply says so
        # (S14G-D1). The player reads it; the AI has no reply.
        _gone = ("" if liberated_to or marshal.nation != world.player_nation
                 else _ws_mod.liberation_court_gone(world, region_name, marshal.nation))

        if has_fort:
            # CONTESTED CAPTURE: Start occupation timer
            turns_required = 2 if had_garrison else 1
            marshal.occupation_region = region_name
            marshal.occupation_turns_held = 0
            marshal.occupation_turns_required = turns_required

            _siege_tail = (
                f" It will be handed back to "
                f"{_ws_mod.court_named(world, liberated_to)}." if liberated_to else
                f" {_ws_mod.liberation_gone_clause(world, region_name, _gone)}" if _gone
                else "")
            return {
                "captured": False,
                "occupation_started": True,
                "turns_required": turns_required,
                "message": f"{region_name} is fortified! {marshal.name} must hold for "
                           f"{_plural(int(turns_required), 'turn')} to capture."
                           + _siege_tail,
            }
        else:
            # INSTANT CAPTURE (existing behavior)
            old_controller = region.controller
            world.capture_region(region_name, marshal.nation)
            # Row IC, Session 2b: a DEFENDED place taken — its defenders were
            # beaten this turn — counts for a man on his task to prove
            # himself ("an empty province proves nothing"; nothing for anyone
            # else: `trial.note_taken`).
            from backend.game_logic import trial as _trial
            if had_garrison:
                _trial.note_taken(marshal)
            else:
                # ... and a place nobody defended is told in the morning's
                # line, though it earns him nothing (`trial.note_walked_in`)
                _trial.note_walked_in(marshal)

            if liberated_to:
                # The capture handed the ground back (`capture_region`):
                # hold it as the own-soil liberation does — no question, no
                # plunder, no estate rule — log it and say it, ONCE, here.
                _line = _ws_mod.complete_liberation(
                    world, region, marshal.nation, old_controller, liberated_to)
                return {
                    "captured": True,
                    "occupation_started": False,
                    "old_controller": old_controller,
                    "capture_choice": "liberated",
                    "auto_secured": False,
                    "liberated_to": liberated_to,
                    # S14G-X10 (Pre-Deploy S14h part 1, October 26, 2026): the
                    # court by its printed name (article and all) - the three
                    # client lines that echoed a liberation as a capture read it.
                    "liberated_to_name": _ws_mod.court_named(world, liberated_to),
                    "liberation_line": _line,
                    "message": _line,
                }

            if _ws_mod.capture_was_signed_home(world, region, marshal.nation):
                # T4-2 "sign at the last": this was the court's LAST province
                # and the peace signed in that hour handed it home (it lies
                # outside what the capturer may keep) — nothing to plunder or
                # secure, no estate to seize; the chronicle keeps the storm.
                _ws_mod.record_capture_signed_home(
                    world, region_name, marshal.nation, old_controller)
                return {
                    "captured": True,
                    "occupation_started": False,
                    "old_controller": old_controller,
                    "capture_choice": None,
                    "auto_secured": False,
                    "signed_home": True,
                    "message": "",
                }

            # Phase 6.2.E: Plunder/Secure choice
            ai_choice = None
            auto_secured = False
            if marshal.nation == world.player_nation:
                # ────────────────────────────────────────────────────────
                # CA8-13 (creative audit, Aug 4 2026): liberating your OWN
                # homeland province opened a mandatory modal asking whether
                # to burn it — and blocked end-turn until answered. The
                # played campaign offered 600 gold to sack Rhineland forty
                # lines after the treasury report listed Rhineland's 150g
                # among France's own income. The player could not decline
                # to have an opinion about sacking his own country.
                #
                # IGR-E's review installed exactly this guard on the AI
                # branch and recorded the player modal as a deliberate
                # choice. It is not one: there is no decision here, and the
                # prompt asserts the province is foreign.
                # ────────────────────────────────────────────────────────
                from backend.models.world_state import (
                    is_own_soil_recapture, mount_or_auto_secure_capture)
                if is_own_soil_recapture(world, region_name, marshal.nation):
                    self._apply_secure(region)
                    ai_choice = "secure"
                    # WO-42 (slice 12): the liberation is the one moment
                    # the chronicle could not see — CA8-13 removed the
                    # question and the `region_captured` row went with
                    # it, so the dispatch's "is French again" line and
                    # the campaign log had nothing to read.
                    world.log_event({
                        "type": "region_captured",
                        "region": region_name,
                        "captured_by": marshal.nation,
                        "captured_from": old_controller,
                        "method": "liberated",
                    })
                else:
                    # WO-26: through the shared guard, never a bare write —
                    # an automated capture arriving on top of an EARLIER
                    # unanswered question secures itself rather than
                    # deleting it.
                    ai_choice = mount_or_auto_secure_capture(
                        world, region, marshal.name, old_controller,
                        marshal.nation, auto_secure=auto_secure)
                    auto_secured = ai_choice == "secure"
            else:
                # AI capture — auto-decide by personality
                ai_choice = self._apply_ai_capture_choice(marshal, region, world, old_controller=old_controller)

            result = {
                "captured": True,
                "occupation_started": False,
                "old_controller": old_controller,
                "capture_choice": ai_choice,
                # WO-26: the player's question was DECIDED here rather than
                # asked — the caller reports it (the move path's " The
                # province is secured."), never re-applies it.
                "auto_secured": auto_secured,
                "message": "",
            }
            if _gone:
                # S14G-D1: the home court is gone — the capture stays a
                # conquest and the reply says why in one clause.
                result["liberation_gone_line"] = _ws_mod.liberation_gone_clause(
                    world, region_name, _gone)
            return result

    @staticmethod
    def _capture_words(capture_result, default: str) -> str:
        """S14G-1 / S14G-D1: THE sentence a capture reports at every site
        that announces one (the attack, the garrison assault, the unopposed
        march, the bombardment's advance, the charge): the liberation's own
        line when the ground was handed back to its home nation, else
        `default` — with the one clause appended when the home court is gone
        ("Bavaria's court is gone — Munich is held for the peace.")."""
        result = capture_result or {}
        if result.get("liberation_line"):
            return f" {result['liberation_line']}"
        gone = result.get("liberation_gone_line")
        return default + (f" {gone}" if gone else "")

    # ════════════════════════════════════════════════════════════════════════════════
    # AUTO-DISPATCH COMBAT METHODS (R10B)
    # General attack, auto-assign attack/bombardment, general retreat/defensive.
    # Extracted from executor.py in R10B (Architecture Refactoring Session 10B).
    # ════════════════════════════════════════════════════════════════════════════════

    def _scan_general_attack_candidates(self, world, player_marshals=None):
        """Single-source scan for a bare "attack": partition player marshals
        into ``combat_ready`` [(marshal, enemy, distance<=1)], ``out_of_range``
        [(marshal, enemy, distance)], and ``filtered_out`` (explanation
        strings for the dead/weak/fortified/drill-locked). Shared by
        ``_execute_general_attack`` AND the CR-6 dispatch resolver
        (``resolve_auto_attack``) so the two never diverge (S5-D3).
        """
        if player_marshals is None:
            player_marshals = world.get_player_marshals()
        from backend.commands.strategic import standing_last_stand_refusal
        from backend.game_logic.trial import on_trial as _on_his_task

        combat_ready = []   # [(marshal, enemy, distance)]
        out_of_range = []   # [(marshal, enemy, distance)] - for fallback move
        filtered_out = []   # Explanations for non-combat-ready

        for marshal in player_marshals:
            # Filter out dead/weak marshals
            if marshal.strength <= 0:
                filtered_out.append(f"{marshal.name} (eliminated)")
                continue
            elif marshal.strength < 1000:
                filtered_out.append(f"{marshal.name} ({marshal.strength:,} troops - too weak)")
                continue

            # Check if fortified or drilling (can't attack)
            if getattr(marshal, 'fortified', False):
                filtered_out.append(f"{marshal.name} (fortified - unfortify first)")
                continue
            if getattr(marshal, 'drilling_locked', False):
                filtered_out.append(f"{marshal.name} (locked in drill)")
                continue
            # FA-16 review round: a marshal whose last stand is unanswered
            # is nobody's instant pick — not for the strike, and not for the
            # move-toward fallback either.
            if standing_last_stand_refusal(marshal) is not None:
                filtered_out.append(f"{marshal.name} (cornered — awaits your word)")
                continue
            # Row IC, Session 2b (the review, IC2B-V2): a man on his task to
            # prove himself takes no orders — he is nobody's pick either, not
            # for the strike and not for the move-toward fallback, which
            # marched him off his task at the player's cost (an order with no
            # name on it never met the executor's refusal, which reads the name).
            if _on_his_task(marshal):
                filtered_out.append(
                    f"{marshal.name} (on his task to prove himself — he takes no orders)")
                continue

            # NOTE: Phase 5.2 strategic commands are complete, but personality-aware
            # target selection (interpret_by_personality) is not yet implemented here.
            # Future improvement: Aggressive picks strongest, Cautious picks weakest,
            # Literal picks nearest (current behavior for all).
            nearest = world.find_nearest_enemy(marshal.location)
            if nearest:
                enemy, distance = nearest
                # Skip dead enemies
                if enemy.strength <= 0:
                    continue

                if distance <= 1:  # Can attack (adjacent or same region)
                    combat_ready.append((marshal, enemy, distance))
                else:  # Out of range but can move toward
                    # UI6-X15's sweep (Session UI-6, November 13, 2026): the
                    # move-toward reads only a foe IN SIGHT. A bare "attack"
                    # with nobody in contact walked Bernadotte toward the
                    # Archduke Charles in fog ("advances toward … Distance to
                    # enemy: 1 region") — his place, read off the roster, and
                    # an action spent marching on it.
                    seen = world.find_nearest_enemy(
                        marshal.location,
                        filter_fn=lambda e: _sighted_by_the_player(world, e))
                    if seen:
                        out_of_range.append((marshal, seen[0], seen[1]))

        return combat_ready, out_of_range, filtered_out

    def _execute_general_attack(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute general attack - finds nearest enemy automatically.

        If no marshal can attack (all out of range), moves the closest
        marshal toward the nearest enemy instead.

        NOTE: for a PLAYER command this is reached only via the CR-6 resolver's
        "passthrough" verdict (nobody in contact → move-toward / no-enemies);
        the in-contact case is rewritten to a named attack upstream so it flows
        through clarification / muster / objection. Direct callers and tests
        still get the full instant-pick behavior below.
        """
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state"}

        player_marshals = world.get_player_marshals()

        if not player_marshals:
            return {"success": False, "message": "No marshals available to attack"}

        combat_ready, out_of_range, filtered_out = \
            self._scan_general_attack_candidates(world, player_marshals)

        # ════════════════════════════════════════════════════════════════
        # CASE 1: Someone can attack - execute the attack
        # ════════════════════════════════════════════════════════════════
        if combat_ready:
            # Sort by distance (prefer closer), then strength (prefer stronger)
            combat_ready.sort(key=lambda x: (x[2], -x[0].strength))
            best_marshal, best_enemy, best_distance = combat_ready[0]

            # Build explanation if others were filtered
            explanation = ""
            if filtered_out:
                explanation = f"Not sent: {', '.join(filtered_out)}.\n"
            explanation += f"{best_marshal.name} ({best_marshal.strength:,} troops) attacks!\n\n"

            # Execute the attack (rest of original logic follows below)
            return self._execute_general_attack_combat(
                best_marshal, best_enemy, world, explanation, game_state
            )

        # ════════════════════════════════════════════════════════════════
        # CASE 2: No one can attack - move closest marshal toward enemy
        # ════════════════════════════════════════════════════════════════
        # Row IC, Session 2b (the second read of the review's fixes): with
        # nobody free in contact, a man on his task who IS in contact is the
        # man the bare "attack" meant — it is refused FREE in his own words,
        # not turned into a distant corps' march at the player's cost.
        _busy = self._on_his_task_in_contact(world, player_marshals)
        if _busy is not None:
            from backend.game_logic import trial as _trial
            return {"success": False, "no_action_cost": True,
                    "message": _trial.refusal_words(_busy)}
        if out_of_range:
            # Sort by distance to enemy (closest first)
            out_of_range.sort(key=lambda x: x[2])
            closest_marshal, target_enemy, distance = out_of_range[0]

            # Find path toward enemy
            path = world.find_path(closest_marshal.location, target_enemy.location)

            if path and len(path) > 1:
                # Move to next region on path
                next_region = path[1]  # path[0] is current location

                # DEF-5 naval §4.1: the general-attack approach may not walk
                # a covered strait (the path planner is edge-blind; refuse
                # the hop here with the honest reason).
                if getattr(world, "fleets", None):
                    from backend.game_logic.naval import crossing_check
                    _cross = crossing_check(
                        world, closest_marshal.nation,
                        closest_marshal.location, next_region,
                        mover_strength=int(closest_marshal.strength))
                    if not _cross["allowed"]:
                        return {
                            "success": False,
                            "message": _cross["message"],
                            "blocked_naval": _cross["coverer"],
                        }

                # WO-17 review round: the approach obeys the MOVEMENT LAW.
                # The path above is omniscient (no passable_for), so the hop
                # itself must refuse a frontier the corps may not cross —
                # a bare `attack` was walking a fresh corps onto a truce
                # partner's sovereign soil (whereupon the corridor's own
                # stranded predicate would have granted it deeper transit).
                # Same predicate, same mover threading as the in-range
                # approach arm at `_execute_attack`.
                _next_obj = world.get_region(next_region)
                if (_next_obj and _next_obj.controller
                        and _next_obj.controller != closest_marshal.nation):
                    from backend.game_logic.diplomacy import can_enter_territory
                    if not can_enter_territory(
                            world, closest_marshal.nation,
                            _next_obj.controller,
                            mover_location=closest_marshal.location):
                        return {
                            "success": False,
                            "message": (
                                f"No marshals in attack range — and "
                                f"{closest_marshal.name} cannot advance: "
                                f"{next_region} is {_next_obj.controller} "
                                f"soil and the frontier is closed."),
                            "blocked_diplomatic": _next_obj.controller,
                        }

                # Execute the move
                old_location = closest_marshal.location
                closest_marshal.move_to(next_region)

                remaining_distance = distance - 1

                message = (
                    f"No marshals in attack range!\n\n"
                    f"{closest_marshal.name} advances toward "
                    f"{humanize_entity_name(target_enemy.name)}:\n"
                    f"  {old_location} -> {next_region}\n"
                    f"  Distance to enemy: {_plural(int(remaining_distance), 'region')}\n\n"
                )

                if remaining_distance <= 1:
                    message += f"[{closest_marshal.name} will be in attack range next action!]"
                else:
                    message += f"[{_plural(int(remaining_distance) - 1, 'more move')} needed to reach attack range]"

                # S14E-X151 (XR3a's sweep): the step onto allied soil says the pay it now draws.
                from backend.commands.movement_executor import campaign_pay_note, front_note
                message += campaign_pay_note(world, closest_marshal, next_region, old_location)
                # S14G-X29: ... and the front the step is.
                message += front_note(world, closest_marshal, next_region)

                if filtered_out:
                    message = f"Not sent: {', '.join(filtered_out)}.\n\n" + message

                return {
                    "success": True,
                    "message": message,
                    "moved": True,
                    "marshal": closest_marshal.name,
                    "from": old_location,
                    "to": next_region,
                    "target_enemy": target_enemy.name,
                    "events": [{
                        "type": "move_toward_enemy",
                        "marshal": closest_marshal.name,
                        "from": old_location,
                        "to": next_region,
                        "target": target_enemy.name,
                        "distance_remaining": remaining_distance
                    }]
                }
            else:
                return {
                    "success": False,
                    "message": f"No path found from {closest_marshal.location} to {target_enemy.location}!"
                }

        # ════════════════════════════════════════════════════════════════
        # CASE 3: No combat-ready marshals at all
        # ════════════════════════════════════════════════════════════════
        if filtered_out:
            return {
                "success": False,
                "message": f"No combat-ready marshals!\n{', '.join(filtered_out)}"
            }

        # UI6-X15's sweep: foes still in the field, none of them in sight —
        # never "you may have won", never a march on a place nobody has seen.
        if any(int(getattr(e, "strength", 0) or 0) > 0
               and not getattr(e, "captured_by", "")
               for e in world.get_hostile_marshals(world.player_nation)):
            return {
                "success": False,
                "message": ("No foe is in sight, Sire — attack whom? Name the foe, or "
                            "scout for one. Nothing has been relayed."),
                "variable_action_cost": 0,
            }

        return {
            "success": False,
            "message": "No enemies found! You may have won the campaign."
        }

    @staticmethod
    def _on_his_task_in_contact(world, player_marshals):
        """The first marshal on his task to prove himself with an enemy in
        contact — his own province or the next, the scan's own reading — or
        None."""
        from backend.game_logic import trial as _trial
        for marshal in player_marshals:
            if marshal.strength <= 0 or not _trial.on_trial(marshal):
                continue
            nearest = world.find_nearest_enemy(marshal.location)
            if nearest and nearest[0].strength > 0 and nearest[1] <= 1:
                return marshal
        return None

    @staticmethod
    def _on_his_task_nearest(world, place):
        """The nearest man to `place` when he is on his task to prove himself
        (the pick an "attack <target>" with no name would have made), else
        None — so that the refusal is his, never "no marshals in range" of a
        place a marshal stands beside."""
        from backend.game_logic import trial as _trial
        found = world.find_nearest_marshal_to_region(place)
        if found and _trial.on_trial(found[0]):
            return found[0]
        return None

    def _execute_general_attack_combat(
        self,
        best_marshal,
        best_enemy,
        world: 'WorldState',
        explanation: str,
        game_state: Dict
    ) -> Dict:
        """Helper to execute the actual combat for general attack.
        Delegates to _execute_attack() for full Phase 7 coordination,
        reinforcements, casualty distribution, relationships, and reports.
        (Gate 4 fix: same pattern as _execute_auto_assign_attack.)
        """
        # Delegate to _execute_attack with full coordination support
        attack_result = self._execute_attack(
            best_marshal, best_enemy.name, world, game_state)

        # Prepend the explanation text (marshal selection reasoning)
        if attack_result.get("message"):
            attack_result["message"] = explanation + attack_result["message"]

        # Tag as auto-assigned for UI display
        if attack_result.get("events"):
            for ev in attack_result["events"]:
                ev["auto_assigned"] = True

        return attack_result

    def _resolve_auto_assign_attacker(self, command: Dict, world) -> Dict:
        """Single-source resolution for "attack <target>" (auto_assign_attack):
        resolve the target (enemy marshal name first, then region) and pick the
        nearest player marshal. Shared by ``_execute_auto_assign_attack`` AND
        the CR-6 dispatch resolver so the two never diverge (S5-D3). Returns:
          {"kind": "named", "marshal": <name>, "target": <display>}
          {"kind": "error", "error": <response dict>}  — destroyed target / no
              marshal in range / unresolvable region (exact copy preserved).
        """
        target = command.get("target")
        if not world or not target:
            # FA-22: this leaked a raw internal string to the player.
            # Measured: `the Guard, attack Mack` — where the hold keyword
            # inside "Guard" claims the sentence and leaves the attack with
            # no target — answered "Error: No target or world state". It is
            # the ONE shape the addressee guard cannot claim, because the
            # unit's name IS an order verb.
            # S14E-X175: the example is a LIVE pair from the board (the
            # counsel's own first attack) when one is lawful today, else the
            # static one; either is taught with its free preview.
            from backend.commands.movement_executor import (
                attack_preview_hint_for, live_attack_example)
            _who, _foe = live_attack_example(world) or ("Ney", "Mack")
            return {"kind": "error", "error": {
                "success": False,
                "message": (
                    "Berthier waits, pen raised. \"Whom shall I send, Sire, "
                    "and against whom? Name the marshal and the foe — "
                    f"'{_who}, attack {_foe}'. "
                    + attack_preview_hint_for(_who, _foe) + "\"")}}

        # FIRST: Try to find target as enemy marshal name
        # WO-13: through the SAME seam as the named route. This path
        # (CR-6's bare `attack <x>` and auto-assign) used a bare
        # `get_enemy_by_name`, so it inherited neither the gate nor the
        # register fix — measured, `attack Kutz` answered honestly on the
        # named route and "Region 'Kutz' not found. Did you mean
        # 'Frankfurt'?" on this one, and `attack mack` in lowercase missed
        # the marshal entirely because that lookup has no case fallback
        # while the seam matches case-insensitively. One player sentence,
        # two routes, two answers.
        # EXACT first, because `_fuzzy_match_enemy`'s candidate list is
        # `strength > 0` and a DESTROYED enemy must still answer "already
        # been destroyed" (PC15-4's sibling, pinned by
        # `test_auto_assign_attack.py`). Fuzzy second, for the case fallback
        # and the gate.
        enemy = world.get_enemy_by_name(target)
        _auto_enemy_error = None
        if enemy is None:
            enemy, _auto_enemy_error = self._executor._fuzzy_match_enemy(
                target, world, world.player_nation)
        # FA slice 7 (NPC-19): the bare `attack Mack` said "already been
        # destroyed" of a living prisoner — the exact lookup has no strength
        # gate and the destroyed arm below reads strength alone.
        from backend.commands import prisoners as _prisoners
        if (enemy is not None and getattr(enemy, "captured_by", "")):
            if _prisoners.prisoner_is_a_province(world, enemy):
                # R2-1: the captive's name is a PROVINCE — that is the order.
                enemy = None
            else:
                return {"kind": "error", "error": _prisoners.prisoner_refusal(
                    world, enemy, world.player_nation)}
        if (_auto_enemy_error or {}).get("prisoner"):
            return {"kind": "error", "error": _auto_enemy_error}
        if not enemy:
            # PC15-4 (enemy side): a DESTROYED enemy is popped from the
            # roster entirely, so "attack Mack" after his annihilation fell
            # through to region fuzzy-matching ("Region 'Mack' not
            # found..."). The roster of the dead answers honestly.
            fallen = getattr(world, "fallen_marshals", None) or {}
            for f_name, f_tomb in fallen.items():
                if (f_tomb or {}).get("nation") == world.player_nation:
                    continue
                # FA slice 7 review round (R2-2): a tombstone in a province
                # we have never seen is not ours to read out.
                if not _prisoners.cell_in_view(
                        world, (f_tomb or {}).get("location") or "", world.player_nation):
                    continue
                if f_name.lower() == str(target).strip().lower():
                    return {"kind": "error", "error": {
                        "success": False,
                        "message": (
                            f"{f_name}'s corps no longer exists, Sire — "
                            f"it was destroyed at "
                            f"{(f_tomb or {}).get('location') or 'the field'}.")}}
        if enemy:
            if enemy.strength <= 0:
                return {"kind": "error", "error": {
                    "success": False,
                    "message": f"{target} has already been destroyed!"}}
            # UI6-X15 (Session UI-6, November 13, 2026): THE DOCTRINE on the
            # marshal-less road. "Attack Marshal Kutuzov" / "everyone attack
            # Kutuzov" (Kutuzov in fog) answered "No marshals in range of
            # Kutuzov" — a verdict read off his LIVE province — and, had a
            # corps stood near him, the pick would have named the man nearest
            # a place nobody has seen. A commander out of sight is answered
            # as the named road answers him: by name, free, nothing of where
            # he stands. One in sight keeps the pick and its answer.
            _place, _seen = where_the_player_places(world, enemy)
            if _place is None:
                return {"kind": "error", "error": unseen_target_refusal(
                    world, enemy, "our marshals")}
            # (row IC, Session 2b — the review, IC2B-V4: `for_order` passes
            # over a man on his task to prove himself, who would only refuse)
            result = world.find_nearest_marshal_to_region(_place, for_order=True)
            if not result:
                _busy = self._on_his_task_nearest(world, _place)
                if _busy is not None:
                    from backend.game_logic import trial as _trial
                    return {"kind": "error", "error": {
                        "success": False, "no_action_cost": True,
                        "message": _trial.refusal_words(_busy)}}
                if _seen == "last":
                    # his last sighting is the player's own intelligence
                    return {"kind": "error", "error": {
                        "success": False,
                        "message": (f"No marshals in range of {humanize_entity_name(_place)}, "
                                    f"where {humanize_entity_name(enemy.name)} was last "
                                    f"reported, Sire."),
                        "variable_action_cost": 0}}
                return {"kind": "error", "error": {
                    "success": False,
                    "message": f"No marshals in range of {target}"}}
            nearest_marshal, _distance = result
            return {"kind": "named", "marshal": nearest_marshal.name,
                    "target": target}

        # SECOND: Check if target is a region name with fuzzy matching
        target_region, error = self._executor._fuzzy_match_region(target, world)
        if error:
            # WO-13: a refused MARSHAL query is answered in the marshal
            # register, not with a province guess — the same rule the named
            # route follows.
            # CX3-X3 (Score Finish Step 7 slice 5b): the region seam no longer
            # prints a cross-Europe guess ("Kutz" → Frankfurt), so the plain
            # "Region 'Kutz' not found." must not outrank the marshal register
            # WO-13 decided — a nation's own answer still does.
            import backend.commands.executor as _executor_module
            _no_guess = (_executor_module.A_PRINTED_GUESS_KEEPS_THE_FIRST_LETTER
                         and not error.get("nation_named"))
            if ((_auto_enemy_error or {}).get("refused_marshal_correction")
                    and ("Did you mean" in error.get("message", "") or _no_guess)):
                return {"kind": "error", "error": _auto_enemy_error}
            return {"kind": "error", "error": error}
        target_name = target_region.name if hasattr(target_region, 'name') else target
        result = world.find_nearest_marshal_to_region(target_name, for_order=True)
        if not result:
            _busy = self._on_his_task_nearest(world, target_name)
            if _busy is not None:
                from backend.game_logic import trial as _trial
                return {"kind": "error", "error": {
                    "success": False, "no_action_cost": True,
                    "message": _trial.refusal_words(_busy)}}
            return {"kind": "error", "error": {
                "success": False,
                "message": f"No marshals in range of {target_name}"}}
        nearest_marshal, _distance = result
        return {"kind": "named", "marshal": nearest_marshal.name,
                "target": target_name}

    def _execute_auto_assign_attack(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute attack with auto-assigned marshal.
        Example: "Attack Wellington" or "Attack Rhine"
        Delegates to _execute_attack() after finding nearest marshal (Building Blocks).

        NOTE: for a PLAYER command the CR-6 resolver rewrites this to a named
        attack upstream (muster gate + objection apply); this method is reached
        directly (tests / internal callers) or via the resolver's "passthrough"
        error verdict, and keeps its full instant behavior below.
        """
        world: WorldState = game_state.get("world")
        resolution = self._resolve_auto_assign_attacker(command, world)
        if resolution["kind"] == "error":
            return resolution["error"]

        nearest_marshal = world.get_marshal(resolution["marshal"])
        target_name = resolution["target"]

        # Delegate to _execute_attack with full coordination support
        attack_result = self._execute_attack(nearest_marshal, target_name, world, game_state)
        # Tag as auto-assigned for UI display
        if attack_result.get("events"):
            for ev in attack_result["events"]:
                ev["auto_assigned"] = True
        return attack_result

    def resolve_auto_attack(self, command: Dict, world, raw_input: str = "") -> Dict:
        """CR-6 / S5-D1 dispatch resolver (blessed CR-6 mini-gate, July 16,
        2026). A player bare "attack" (general_attack) or "attack <target>"
        (auto_assign_attack) auto-picked a marshal into a real battle, skipping
        CR-2 clarification, the W6-4 muster gate, and the objection gate — the
        most ambiguous lethal order had the fewest safeguards. This resolves
        the marshal so the pick can flow through the ordinary named-attack
        pipeline. Returns one of:
          {"kind": "clarify", "response": <dict>}  — >1 commandable marshal in
              enemy contact for a bare attack; ask which one (a).
          {"kind": "named", "marshal", "target", "explanation"}  — rewrite to a
              specific named attack; muster gate (b) + objection (c) apply.
          {"kind": "passthrough"}  — nobody in contact (move-toward /
              no-enemies) or a resolution error; leave the original command for
              _execute_general_attack / _execute_auto_assign_attack.
        Caller (executor.execute) guards this to player commands only (GR5).
        """
        ctype = command.get("type")

        if ctype == "general_attack":
            combat_ready, _out, filtered_out = \
                self._scan_general_attack_candidates(world)
            if not combat_ready:
                return {"kind": "passthrough"}
            combat_ready.sort(key=lambda x: (x[2], -x[0].strength))
            # Prefer a commandable marshal — a man on his task to prove
            # himself takes no orders and would be refused downstream, so a
            # bare "attack" reaches for whoever CAN be ordered when one is in
            # contact (row IC, Session 2b: was the old `autonomous` flag).
            from backend.game_logic import trial as _trial
            pool = [c for c in combat_ready
                    if not _trial.on_trial(c[0])] or combat_ready
            if len(pool) > 1:
                from backend.commands.clarification import (
                    build_contact_attack_clarification,
                )
                resp = build_contact_attack_clarification(
                    world, [(m, e) for m, e, _ in pool], raw_input)
                if resp is not None:
                    return {"kind": "clarify", "response": resp}
                # Affordability guard failed → fall through to instant pick.
            best_marshal, best_enemy, _d = pool[0]
            explanation = ""
            if filtered_out:
                explanation = f"Not sent: {', '.join(filtered_out)}.\n"
            explanation += (f"{best_marshal.name} "
                            f"({best_marshal.strength:,} troops) attacks!\n\n")
            return {"kind": "named", "marshal": best_marshal.name,
                    "target": best_enemy.name, "explanation": explanation}

        if ctype == "auto_assign_attack":
            resolution = self._resolve_auto_assign_attacker(command, world)
            if resolution["kind"] == "named":
                return {"kind": "named", "marshal": resolution["marshal"],
                        "target": resolution["target"], "explanation": ""}
            return {"kind": "passthrough"}

        return {"kind": "passthrough"}

    def _execute_auto_assign_bombardment(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute bombardment with auto-assigned artillery marshal.
        Example: "bombard Rhineland" or "bombard Wellington" (no marshal named).
        Selects nearest artillery marshal with bombardments remaining.
        Future-proof: supports multiple artillery marshals.
        """
        target = command.get("target")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state"}

        # Find all player artillery marshals
        artillery_marshals = [
            m for m in world.get_player_marshals()
            if getattr(m, 'artillery', False)
            and m.strength > 0
        ]

        # Row IC, Session 2b (the review, IC2B-V3): a man on his task to
        # prove himself takes no orders — a "bombard" with no name on it never
        # picks his guns (it was routed to him below the executor's refusal).
        from backend.game_logic import trial as _trial
        _on_task = [m for m in artillery_marshals if _trial.on_trial(m)]
        if _on_task:
            artillery_marshals = [m for m in artillery_marshals if m not in _on_task]
            if not artillery_marshals:
                return {"success": False, "no_action_cost": True,
                        "message": _trial.refusal_words(_on_task[0])}

        if not artillery_marshals:
            return {
                "success": False,
                "message": "No artillery marshals available for bombardment."
            }

        # Filter to those with bombardments remaining this turn
        ready_artillery = [
            m for m in artillery_marshals
            if getattr(m, 'bombardments_this_turn', 0) < 2
        ]

        if not ready_artillery:
            names = ", ".join(m.name for m in artillery_marshals)
            return {
                "success": False,
                "message": f"All artillery marshals have used their bombardments this turn. ({names}: max 2 per turn)"
            }

        if not target:
            # "bombard" alone with no target — pick nearest enemy for closest artillery
            best_marshal = None
            best_enemy = None
            best_distance = 999
            # UI6-X16's sibling: the pick reads only foes IN SIGHT (the bare
            # attack's own rule, `_attack_nearest_target`) — it read the whole
            # roster and could lay the guns on a man the player cannot see.
            from backend.game_logic.intel_surfaces import in_sight as _in_sight
            _player = world.player_nation
            for m in ready_artillery:
                nearest = world.find_nearest_enemy(
                    m.location, filter_fn=lambda e: _in_sight(world, _player, e))
                if nearest:
                    enemy, dist = nearest
                    if enemy.strength > 0 and dist <= 2 and dist < best_distance:
                        best_marshal = m
                        best_enemy = enemy
                        best_distance = dist
            if not best_marshal:
                return {
                    "success": False,
                    "message": "No enemies within bombardment range of any artillery marshal.",
                    "suggestion": "Name a target: 'bombard Rhineland' or 'bombard Wellington'"
                }
            target = best_enemy.name

        # Route through the specific attack executor with auto-selected artillery marshal
        # Build a command dict as if the player named the marshal
        routed_command = dict(command)
        # Resolve target location for distance sorting
        target_location = None
        _unseen = None
        enemy = world.get_enemy_by_name(target)
        if enemy and enemy.strength > 0:
            # UI6-X16: a man OUT of the player's sight is no range verdict
            # ("No artillery in bombardment range of Kutuzov" read his live
            # province) — answered by name, free, below.
            _unseen = unseen_target_refusal(world, enemy, "our guns", "open fire")
            target_location = enemy.location
        else:
            target_region, error = self._executor._fuzzy_match_region(target, world)
            if not error and target_region:
                target_location = target_region.name if hasattr(target_region, 'name') else target

        if not target_location:
            return {
                "success": False,
                "message": f"Unknown bombardment target: {target}"
            }

        # Sort artillery by distance to target (nearest first), strength as tiebreaker
        candidates = []
        for m in ready_artillery:
            dist = world.get_distance(m.location, target_location)
            if dist is not None and dist <= 2:  # Bombardment range: adjacent (1) or same region
                candidates.append((m, dist))

        if not candidates:
            if _unseen is not None:
                return _unseen
            names = ", ".join(f"{m.name} at {m.location}" for m in ready_artillery)
            return {
                "success": False,
                "message": f"No artillery in bombardment range of {target}.",
                "suggestion": f"Available artillery: {names}"
            }

        candidates.sort(key=lambda x: (x[1], -x[0].strength))
        chosen_marshal = candidates[0][0]

        # Route to specific attack with chosen artillery marshal
        routed_command["marshal"] = chosen_marshal.name
        routed_command["type"] = "specific"
        return self._executor._execute_specific(routed_command, game_state)

    def _execute_general_retreat(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute general retreat - retreat ALL marshals that are in danger.

        BUG-003 FIX: Only retreats marshals that have enemies nearby, not all marshals.
        BUG-010 FIX: Uses is_in_danger() to check threat properly.
        Uses proper retreat action (sets retreating state with recovery).
        """
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state"}

        # UI6-X39: a commander named as the retreat's DESTINATION is no place
        # ("all corps retreat to Kutuzov" ran the general retreat and dropped
        # the name) - refused free in the single retreat's words.
        from backend.commands import exit_predicate as _xp
        _named = _xp.retreat_destination_commander(
            str((command or {}).get("_raw_input") or (command or {}).get("raw_command") or ""),
            world)
        if _named is not None:
            return _xp.retreat_commander_refusal(_named, "the army", "everyone retreat")

        player_marshals = world.get_player_marshals()

        if not player_marshals:
            return {"success": False, "message": "No marshals to retreat"}

        # BUG-010 FIX: Find marshals that are actually in danger
        marshals_in_danger = []
        capital = world.player_capital
        for marshal in player_marshals:
            if capital and marshal.location == capital:
                continue
            if getattr(marshal, 'retreating', False):
                continue  # Already retreating

            # Use the new is_in_danger() method
            if world.is_in_danger(marshal.name):
                marshals_in_danger.append(marshal)

        # FA-16 review round (Sept 4 2026, R2-F2): the un-addressed
        # `retreat` carried no marshal, so the executor's gate never saw it,
        # and it walked a cornered marshal out for free — 0 lost, 0 AP, the
        # ask and its CRITICAL rail row left standing — where the breakout
        # roll in the identical state had captured him. The aggressive ask
        # is raised precisely when a retreat destination exists, so this
        # dominated the W6-7 choice every time. He stays where he stands,
        # and the report names the word he is owed.
        from backend.commands.strategic import (
            last_stand_question_line, standing_last_stand_refusal)
        held = [m for m in marshals_in_danger
                if standing_last_stand_refusal(m) is not None]
        if held:
            marshals_in_danger = [m for m in marshals_in_danger if m not in held]
        held_note = " ".join(last_stand_question_line(m) for m in held)

        # Row IC, Session 2b (the review, IC2B-V1): a man on his task to prove
        # himself takes NO orders — and the un-addressed `retreat` carried no
        # name, so the executor's refusal never saw it and the general retreat
        # walked him off his task: the call-back the user ruled out. He stays,
        # and the report says why. (A lost battle still drives him off by the
        # battle's own rule; a last stand is still the Emperor's to answer.)
        from backend.game_logic import trial as _trial
        on_task = [m for m in marshals_in_danger if _trial.on_trial(m)]
        stays_note = ""
        if on_task:
            marshals_in_danger = [m for m in marshals_in_danger if m not in on_task]
            stays_note = " ".join(
                f"{humanize_entity_name(m.name)} keeps to his task to prove himself — "
                f"he takes no orders." for m in on_task)

        if not marshals_in_danger:
            if on_task and not held:
                return {"success": False, "no_action_cost": True, "message": stays_note}
            if held:
                return {
                    "success": False,
                    "no_action_cost": True,
                    "last_stand_pending": True,
                    "message": (f"{held_note} The general retreat leaves "
                                f"{'him' if len(held) == 1 else 'them'} where "
                                f"{'he stands' if len(held) == 1 else 'they stand'}."
                                + (f" {stays_note}" if stays_note else "")),
                }
            return {
                "success": False,
                "message": "No marshals are in danger. None need to retreat.",
                "suggestion": "Use 'move' to reposition marshals instead."
            }

        # Row FUN, FUN-6 (S16-8): a bare "retreat", naming nobody, asks first —
        # one question naming the corps it would pull back; the army named in
        # words ("everyone retreat") goes at once.
        _raw = str((command or {}).get("_raw_input") or (command or {}).get("raw_command") or "")
        if bare_general_order(_raw) == "retreat":
            return _ask_before_the_whole_army(
                world, _raw, "retreat", marshals_in_danger,
                " ".join(part for part in (held_note, stays_note) if part))

        # Execute retreat for each marshal in danger
        retreated = []
        failed = []
        for marshal in marshals_in_danger:
            result = self._executor._execute_retreat_action(marshal, world, game_state)
            if result.get("success"):
                retreated.append(f"{marshal.name} falling back!")
            else:
                # Capture failure reason (e.g., surrounded)
                failed.append(f"{marshal.name}: {result.get('message', 'failed')}")

        if not retreated:
            fail_msg = " | ".join(failed) if failed else "Could not retreat any marshals."
            return {
                "success": False,
                "message": " ".join(part for part in (fail_msg, stays_note) if part),
                "events": []
            }

        message = f"General retreat ordered! {' '.join(retreated)}"
        if failed:
            message += f" (Failed: {', '.join([f.split(':')[0] for f in failed])})"
        if held_note:
            message += f" {held_note}"
        if stays_note:
            message += f" {stays_note}"

        return {
            "success": True,
            "message": message,
            "events": [{
                "type": "general_retreat",
                "affected_marshals": len(retreated),
                "retreating": [m.name for m in marshals_in_danger if any(m.name in r for r in retreated)]
            }],
            "new_state": game_state
        }

    def _execute_general_defensive(self, command: Dict, game_state: Dict) -> Dict:
        """Execute general defensive stance (all forces defend)."""
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state"}

        player_marshals = world.get_player_marshals()

        if not player_marshals:
            return {"success": False, "message": "No marshals available"}

        marshal_names = [m.name for m in player_marshals]

        # Row FUN, FUN-6 (S16-8's sweep, FUN6-2): "defend" / "defend all"
        # spent an action and said "All forces take defensive positions" —
        # and set no corps' stance at all (this branch only ever printed).
        # It asks first now, and its button sends the army's order in words
        # ("everyone defend": the directive road, each corps its own order at
        # its own price, the list first). Nothing is spent here.
        standing = [m for m in player_marshals
                    if int(getattr(m, "strength", 0) or 0) > 0 and not getattr(m, "captured_by", "")]
        if standing:
            return _ask_before_the_whole_army(
                world, str((command or {}).get("_raw_input") or (command or {}).get("raw_command") or ""),
                "defend", standing)

        return {
            "success": True,
            "message": f"All forces take defensive positions: {', '.join(marshal_names)}",
            "events": [{
                "type": "defend",
                "marshals": marshal_names,
                "effect": "All regions get +30% defensive bonus next turn"
            }],
            "new_state": game_state
        }

